"""Video / photo enhance: Real-ESRGAN upscale (BSD-3) and RIFE frame interpolation (MIT) through their ncnn-Vulkan
builds — these run on ANY Vulkan GPU (the Z440's AMD RX 580 on Windows included, no CUDA needed) — with ffmpeg
fallbacks so every server can do it:

  upscale  2× / 4×   realesrgan-ncnn-vulkan (realesr-animevideov3 for video, realesrgan-x4plus for photos)
                     fallback: Lanczos + gentle sharpen + light denoise (ffmpeg)
  smooth   → 60 fps  rife-ncnn-vulkan          fallback: ffmpeg minterpolate (motion compensated)
  slowmo   2× / 4×   RIFE in-between frames, played at the original fps (no audio)

Stand-alone on purpose (stdlib + ffmpeg): the Windows GPU worker copies this file as lib/vividora_enhance.py.
Binaries: REALESRGAN_BIN / RIFE_BIN or on PATH. A software Vulkan (llvmpipe) counts as "no GPU" for videos —
far too slow there — unless ENHANCE_FORCE_AI=1.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from functools import lru_cache
from pathlib import Path

OPS = {"upscale": "HD बनाओ (upscale)", "smooth": "Smooth 60fps", "slowmo": "Slow-motion", "gif": "GIF बनाओ"}


def make_gif(src: Path, out: Path, *, start: float = 0.0, seconds: float = 4.0, width: int = 480, fps: int = 12) -> Path:
    """Video → a small, good-looking GIF: one palette made for this clip (palettegen), light dithering, loops forever."""
    vf = f"fps={fps},scale={width}:-2:flags=lanczos"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.3f}", "-t", f"{seconds:.3f}", "-i", str(src), "-filter_complex",
                    f"[0:v]{vf},split[a][b];[a]palettegen=max_colors=192:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
                    "-loop", "0", str(out)], check=True)
    if not out.exists() or out.stat().st_size < 100:
        raise ValueError("GIF नहीं बना")
    return out


def _bin(env: str, name: str) -> str | None:
    b = os.getenv(env) or name
    if os.path.isfile(b) and os.access(b, os.X_OK):
        return b
    return shutil.which(b) or shutil.which(name + ".exe")


def esrgan_bin() -> str | None:
    return _bin("REALESRGAN_BIN", "realesrgan-ncnn-vulkan")


def rife_bin() -> str | None:
    return _bin("RIFE_BIN", "rife-ncnn-vulkan")


@lru_cache(maxsize=4)
def vulkan_device(b: str) -> str:
    """The GPU name ncnn sees ('' = none). Runs the tool once on a tiny picture."""
    import tempfile
    try:
        with tempfile.TemporaryDirectory() as td:
            src, dst = Path(td) / "a.png", Path(td) / "b.png"
            src.write_bytes(_TINY_PNG)
            r = subprocess.run([b, "-i", str(src), "-o", str(dst), *(["-s", "2"] if "esrgan" in b.lower() else [])],
                               capture_output=True, text=True, timeout=120, cwd=str(Path(b).resolve().parent))
            m = re.search(r"\[0 ([^\]]+)\]", r.stderr + r.stdout)
            return (m.group(1).strip() if m else "vulkan") if dst.exists() else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def ai_ok(kind: str = "esrgan", for_video: bool = True) -> bool:
    b = esrgan_bin() if kind == "esrgan" else rife_bin()
    if not b:
        return False
    dev = vulkan_device(b)
    if not dev:
        return False
    soft = "llvmpipe" in dev.lower() or "lavapipe" in dev.lower() or "swiftshader" in dev.lower()
    return not (soft and for_video and os.getenv("ENHANCE_FORCE_AI") != "1")


def status() -> dict:
    out = {}
    for k, b in (("realesrgan", esrgan_bin()), ("rife", rife_bin())):
        out[k] = {"bin": bool(b), "device": vulkan_device(b) if b else ""}
    out["video_ai"] = {"upscale": ai_ok("esrgan"), "smooth": ai_ok("rife")}
    return out


def _run(cmd: list[str], label: str, cwd: str | None = None, timeout: float = 6 * 3600) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd)
    if r.returncode != 0:
        raise RuntimeError(f"{label}: {(r.stderr or r.stdout)[-500:]}")


def probe(src: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate,nb_frames:format=duration",
                        "-of", "json", str(src)], capture_output=True, text=True)
    d = json.loads(r.stdout or "{}")
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    num, den = (v.get("r_frame_rate") or "30/1").split("/")
    fps = float(num) / max(1.0, float(den or 1))
    return {"w": int(v.get("width") or 0), "h": int(v.get("height") or 0), "fps": round(fps, 3) or 30.0,
            "dur": float((d.get("format") or {}).get("duration") or 0), "audio": any(s.get("codec_type") == "audio" for s in d.get("streams", []))}


def esrgan_image(src: Path, out: Path, scale: int = 4) -> Path:
    b = esrgan_bin()
    if not b:
        raise RuntimeError("realesrgan-ncnn-vulkan नहीं मिला")
    model = "realesrgan-x4plus" if scale >= 4 else "realesr-animevideov3"
    tmp = out.with_suffix(".tmp.png")
    _run([b, "-i", str(src), "-o", str(tmp), "-s", str(4 if model == "realesrgan-x4plus" else scale), "-n", model], "realesrgan", cwd=str(Path(b).resolve().parent))
    if model == "realesrgan-x4plus" and scale != 4:
        from PIL import Image
        im = Image.open(tmp)
        im.resize((im.width * scale // 4, im.height * scale // 4), Image.LANCZOS).save(out)
        tmp.unlink()
    else:
        tmp.replace(out)
    return out


def _encode(frames: str, fps: float, src: Path | None, out: Path, *, audio: bool, crf: int = 18) -> None:
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", f"{fps:g}", "-i", frames]
    if audio and src is not None:
        cmd += ["-i", str(src), "-map", "0:v", "-map", "1:a?", "-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", os.getenv("X264_PRESET") or "medium", "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    _run(cmd, "encode")


def process(src: Path, work: Path, op: str, *, scale: int = 2, factor: int = 2, on_progress=None, gif: dict | None = None) -> dict:
    """op: upscale | smooth | slowmo → {"file", "engine", "width", "height", "fps"}"""
    prog = on_progress or (lambda f, m: None)
    work.mkdir(parents=True, exist_ok=True)
    info = probe(src)
    if not info["w"]:
        raise ValueError("यह video नहीं पढ़ा गया")
    if op == "gif":
        o = make_gif(src, work / f"{src.stem[:50]}.gif", start=float(gif.get("gif_start") or 0), seconds=float(gif.get("gif_seconds") or 4),
                     width=int(gif.get("gif_width") or 480), fps=int(gif.get("gif_fps") or 12))
        from PIL import Image
        with Image.open(o) as im:
            gw, gh = im.size
        return {"file": o, "engine": "ffmpeg palette", "width": gw, "height": gh, "fps": int(gif.get("gif_fps") or 12)}
    out = work / f"{src.stem[:50]}_{op}.mp4"
    use_ai = ai_ok("esrgan" if op == "upscale" else "rife")
    scale = 4 if scale >= 4 else 2
    factor = 4 if factor >= 4 else 2
    if op == "upscale":
        tw, th = info["w"] * scale, info["h"] * scale
        if max(tw, th) > 3840:  # never beyond 4K
            k = 3840 / max(tw, th)
            tw, th = int(tw * k) // 2 * 2, int(th * k) // 2 * 2
        if use_ai:
            fin, fout = work / "in", work / "out"
            for d in (fin, fout):
                shutil.rmtree(d, ignore_errors=True)
                d.mkdir()
            prog(0.03, "frames निकाल रहे हैं")
            _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vsync", "0", str(fin / "%07d.png")], "frames")
            n = len(list(fin.glob("*.png")))
            b = esrgan_bin()
            p = subprocess.Popen([b, "-i", str(fin), "-o", str(fout), "-n", "realesr-animevideov3", "-s", str(scale), "-f", "png"],
                                 cwd=str(Path(b).resolve().parent), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            while p.poll() is None:
                done = len(list(fout.glob("*.png")))
                prog(0.05 + 0.8 * done / max(1, n), f"AI upscale {done}/{n} frames")
                time.sleep(2)
            if p.returncode != 0:
                raise RuntimeError("realesrgan रुक गया")
            prog(0.88, "video जोड़ रहे हैं")
            frames = str(fout / "%07d.png")
            if (tw, th) != (info["w"] * scale, info["h"] * scale):
                tmp = work / "tmp_up.mp4"
                _encode(frames, info["fps"], src, tmp, audio=info["audio"])
                _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp), "-vf", f"scale={tw}:{th}:flags=lanczos", "-c:a", "copy", "-crf", "18", str(out)], "scale")
            else:
                _encode(frames, info["fps"], src, out, audio=info["audio"])
            engine = "realesrgan"
        else:
            prog(0.05, "upscale (Lanczos + sharpen)")
            vf = f"hqdn3d=1.2:1.2:4:4,scale={tw}:{th}:flags=lanczos,unsharp=5:5:0.7:5:5:0.0"
            _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf", vf, "-c:v", "libx264", "-preset", os.getenv("X264_PRESET") or "medium",
                  "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(out)], "upscale")
            engine = "lanczos"
        prog(0.98, "तैयार")
        return {"file": out, "engine": engine, "width": tw, "height": th, "fps": info["fps"]}

    # smooth / slowmo — more frames in between
    mult = factor if op == "slowmo" else max(2, int(round(60 / max(1.0, info["fps"]))))
    target_fps = info["fps"] * mult if op == "smooth" else info["fps"]
    if op == "smooth" and info["fps"] >= 50:
        raise ValueError(f"video पहले से {info['fps']:g} fps है — smooth की ज़रूरत नहीं")
    if use_ai:
        fin, fout = work / "in", work / "out"
        for d in (fin, fout):
            shutil.rmtree(d, ignore_errors=True)
            d.mkdir()
        prog(0.03, "frames निकाल रहे हैं")
        _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vsync", "0", str(fin / "%08d.png")], "frames")
        n = len(list(fin.glob("*.png")))
        b = rife_bin()
        p = subprocess.Popen([b, "-i", str(fin), "-o", str(fout), "-n", str(n * mult), "-m", "rife-v4.6"], cwd=str(Path(b).resolve().parent),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        while p.poll() is None:
            done = len(list(fout.glob("*.png")))
            prog(0.05 + 0.8 * done / max(1, n * mult), f"AI frames {done}/{n * mult}")
            time.sleep(2)
        if p.returncode != 0:
            raise RuntimeError("rife रुक गया")
        prog(0.88, "video जोड़ रहे हैं")
        _encode(str(fout / "%08d.png"), info["fps"] * mult if op == "smooth" else info["fps"], src, out, audio=op == "smooth" and info["audio"])
        engine = "rife"
    else:
        prog(0.05, "बीच के frames बना रहे हैं (minterpolate — धीमा)")
        to = 60 if op == "smooth" else info["fps"] * mult
        target_fps = to if op == "smooth" else target_fps
        mi = f"minterpolate=fps={to:g}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"
        vf = mi if op == "smooth" else f"{mi},setpts={mult}*PTS,fps={info['fps']:g}"
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf", vf, "-c:v", "libx264", "-preset", os.getenv("X264_PRESET") or "medium",
               "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
        cmd += ["-c:a", "aac", "-b:a", "192k"] if op == "smooth" and info["audio"] else ["-an"]
        _run(cmd + [str(out)], "minterpolate")
        engine = "minterpolate"
    prog(0.98, "तैयार")
    return {"file": out, "engine": engine, "width": info["w"], "height": info["h"], "fps": target_fps}


def handle_job(client, job: dict, tmp: Path, on_progress=None) -> dict:
    """Worker side (Linux CPU worker and the Windows GPU worker)."""
    pl = job.get("payload") or {}
    prog = on_progress or (lambda f, m: None)
    prog(0.01, "file ला रहे हैं")
    src = client.download_library(pl["library_id"], tmp / "src" / ("in" + (pl.get("ext") or ".mp4")))
    t0 = time.time()
    r = process(src, tmp / "enh", pl.get("op") or "upscale", scale=int(pl.get("scale") or 2), factor=int(pl.get("factor") or 2), on_progress=prog,
                gif={k: v for k, v in pl.items() if k.startswith("gif_")})
    prog(0.99, "upload")
    up = client.upload(job["id"], r["file"], "enhance", pl.get("op") or "enhance")
    return {"engine": r["engine"], "width": r["width"], "height": r["height"], "fps": r["fps"], "seconds": round(time.time() - t0),
            "files": [{"kind": "enhance", "path": up["path"], "mime": "image/gif" if pl.get("op") == "gif" else "video/mp4"}]}


# 8×8 grey PNG for the device check
_TINY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000080000000808020000004b6d29dc0000001249444154789c63646060f8cf4003"
    "8c4a0c0c00f4e40f01a1d1e0cc0000000049454e44ae426082")
