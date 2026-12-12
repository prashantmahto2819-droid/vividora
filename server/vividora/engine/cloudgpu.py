"""Open-source GPU models, run on a rented GPU (fal.ai) because this server has none — paid per use, always opt-in,
counted in API & Keys → 💰 खर्च (engine/meter.py). When a local NVIDIA GPU arrives these same models can run there.

  lipsync(video, audio)  LatentSync (ByteDance, Apache-2.0) — the mouth follows a new voice (dubbing, voice-over)
                         fal-ai/latentsync · $0.20 per clip up to 40 s
  image_to_3d(image)     TRELLIS.2 (Microsoft) — image → textured .glb, much better than TripoSR
                         fal-ai/trellis-2
  extend(video, prompt)  "Generative Extend" — the clip's last frame → Wan 2.2 image-to-video (engine/aivideo) → the
                         same shot keeps going ~5 s longer; joined to the clip (same size / fps, silence under the new part)

Files go up as data URIs (like the other fal calls in this app); `call` / `download` are injectable for tests.
"""
from __future__ import annotations

import base64
import mimetypes
import os
import subprocess
from pathlib import Path

LIPSYNC_MODEL = "fal-ai/latentsync"
TRELLIS_MODEL = "fal-ai/trellis-2"
MAX_LIPSYNC_S = 120


def ready() -> bool:
    return bool(os.getenv("FAL_KEY"))


def _uri(p: Path, mime: str | None = None) -> str:
    mime = mime or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    return f"data:{mime};base64,{base64.b64encode(p.read_bytes()).decode()}"


def _fal(model: str, body: dict, call=None, max_wait: float = 1200) -> dict:
    from .cloudasr import fal_run
    return fal_run(model, body, call=call, poll_s=3.0, max_wait=max_wait)


def _get(url: str, dest: Path, download=None, max_bytes: int = 400 * 1024 * 1024) -> Path:
    if download:
        return download(url, dest)
    from .runpod import download as dl
    return dl(url, dest, max_bytes=max_bytes)


def lipsync(video: Path, audio: Path, work: Path, *, call=None, download=None, on_progress=None) -> Path:
    """→ an MP4 whose lips follow `audio`. The video is sent at ≤720p to keep the upload small."""
    from . import meter
    if not ready():
        raise RuntimeError("FAL_KEY नहीं है — API & Keys में fal.ai key डालें")
    meter.check("lipsync")
    prog = on_progress or (lambda f, m: None)
    work.mkdir(parents=True, exist_ok=True)
    v = work / "v.mp4"
    a = work / "a.mp3"
    prog(0.05, "video छोटा कर रहे हैं (upload के लिए)")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-t", str(MAX_LIPSYNC_S), "-vf", "scale='min(1280,iw)':-2",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-an", str(v)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(audio), "-t", str(MAX_LIPSYNC_S), "-vn", "-c:a", "libmp3lame", "-b:a", "128k", str(a)], check=True)
    prog(0.15, "GPU पर होंठ मिला रहे हैं (LatentSync)")
    out = _fal(LIPSYNC_MODEL, {"video_url": _uri(v, "video/mp4"), "audio_url": _uri(a, "audio/mpeg"), "loop_mode": "pingpong"}, call)
    url = ((out.get("video") or {}).get("url")) or ""
    dest = work / "lipsync.mp4"
    _get(url, dest, download)
    dur = _dur(dest)
    meter.add("lipsync", video.name, 1, usd=0.20 if dur <= 40 else round(0.005 * dur, 3))
    prog(0.95, "तैयार")
    return dest


def image_to_3d(image: Path, work: Path, *, resolution: int = 1024, call=None, download=None, on_progress=None) -> Path:
    from . import meter
    if not ready():
        raise RuntimeError("FAL_KEY नहीं है — API & Keys में fal.ai key डालें")
    meter.check("image3d_cloud")
    prog = on_progress or (lambda f, m: None)
    work.mkdir(parents=True, exist_ok=True)
    prog(0.1, "GPU पर 3D बना रहे हैं (TRELLIS.2)")
    out = _fal(TRELLIS_MODEL, {"image_url": _uri(image), "resolution": resolution if resolution in (512, 1024, 1536) else 1024,
                               "texture_size": 2048, "decimation_target": 300000}, call)
    url = ((out.get("model_glb") or {}).get("url")) or ""
    dest = work / "model.glb"
    _get(url, dest, download)
    if dest.read_bytes()[:4] != b"glTF":
        raise RuntimeError("TRELLIS: .glb नहीं मिला")
    meter.add("image3d_cloud", image.name, 1)
    prog(0.95, "तैयार")
    return dest


def _dur(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True)
    try:
        return float(r.stdout.strip() or 0)
    except ValueError:
        return 0.0


def _probe(p: Path) -> dict:
    import json
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration",
                        "-of", "json", str(p)], capture_output=True, text=True)
    try:
        d = json.loads(r.stdout or "{}")
    except ValueError:
        d = {}
    v = next((x for x in d.get("streams") or [] if x.get("codec_type") == "video"), {})
    try:
        n, dd = (v.get("r_frame_rate") or "30/1").split("/")
        fps = float(n) / float(dd or 1)
    except (ValueError, ZeroDivisionError):
        fps = 30.0
    return {"w": int(v.get("width") or 0), "h": int(v.get("height") or 0), "fps": fps if 5 <= fps <= 120 else 30.0,
            "audio": any(x.get("codec_type") == "audio" for x in d.get("streams") or []),
            "dur": float((d.get("format") or {}).get("duration") or 0)}


def extend(video: Path, prompt: str, work: Path, *, join: bool = True, animate=None, on_progress=None) -> Path:
    """AI Extend: continue the shot from its last frame. `animate(image, prompt, dest)` defaults to aivideo.animate
    (Wan 2.2 on fal.ai, metered as ai_video). join=False → only the new part."""
    from . import aivideo
    prog = on_progress or (lambda f, m: None)
    animate = animate or aivideo.animate
    if animate is aivideo.animate and not aivideo.provider():
        raise RuntimeError("AI video provider नहीं है — API & Keys में FAL_KEY डालें")
    work.mkdir(parents=True, exist_ok=True)
    info = _probe(video)
    if not info["w"]:
        raise RuntimeError("video नहीं पढ़ा गया")
    last = work / "last.png"
    prog(0.05, "आख़िरी frame निकाल रहे हैं")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-0.5", "-i", str(video), "-update", "1", "-q:v", "2", str(last)], check=True)
    if not last.exists():
        raise RuntimeError("आख़िरी frame नहीं निकला")
    prog(0.15, "GPU पर shot आगे बढ़ा रहे हैं (Wan 2.2)")
    ext = animate(last, prompt or "the same scene continues naturally, same camera, same lighting, subtle natural motion", work / "ext.mp4")
    w, h, fps = info["w"] & ~1, info["h"] & ~1, info["fps"]
    # the generated clip starts ON the last frame → drop its first frame so nothing repeats
    norm = (f"trim=start_frame=1,setpts=PTS-STARTPTS,scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps:.3f},format=yuv420p")
    out = work / ("extended.mp4" if join else "extension.mp4")
    prog(0.85, "जोड़ रहे हैं")
    if not join:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(ext), "-vf", norm, "-an", "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "18", "-movflags", "+faststart", str(out)], check=True)
        return out
    vf = (f"[0:v]scale={w}:{h},setsar=1,fps={fps:.3f},format=yuv420p[a0];[1:v]{norm}[b0];")
    if info["audio"]:
        # each part's sound exactly as long as its picture: the clip's own (padded / cut), then silence under the new part
        ext_dur = max(0.2, _probe(ext)["dur"] - 1.0 / max(1.0, _probe(ext)["fps"]))
        fc = vf + (f"[0:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{info['dur']:.3f}[a1];"
                   f"[2:a]atrim=0:{ext_dur:.3f}[s1];[a0][a1][b0][s1]concat=n=2:v=1:a=1[v][a]")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(ext), "-f", "lavfi",
               "-i", "anullsrc=r=48000:cl=stereo", "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
               "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)]
    else:
        fc = vf + "[a0][b0]concat=n=2:v=1:a=0[v]"
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(ext), "-filter_complex", fc, "-map", "[v]",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    prog(0.97, "तैयार")
    return out
