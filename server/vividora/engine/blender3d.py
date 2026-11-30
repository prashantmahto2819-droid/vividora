"""Optional Blender headless renderer for model3d scenes (BLENDER_BIN) — EEVEE, real 3D camera moves.

Switch: BLENDER_BIN=/path/to/blender (Z440: `sudo snap install blender --classic` → /snap/bin/blender, or the
portable tar from blender.org). Off when unset / missing — then the sidecar (MODEL3D_SIDECAR=1) or the FFmpeg
snapshot fallback draws model3d. Env: BLENDER_ENGINE (BLENDER_EEVEE_NEXT | BLENDER_EEVEE | CYCLES, default EEVEE),
BLENDER_SAMPLES (16), BLENDER_TIMEOUT_S (1800), BLENDER_GPU (1 = Cycles on CUDA/OptiX when CYCLES).

    clips = blender3d.prerender(norm_doc, work)            # scene id → mp4 (callouts burned in by FFmpeg)
    doc2  = blender3d.swap_clips(norm_doc, clips)          # model3d scenes → kinetic_text over the clip

The bpy script is server/tools/blender_model3d.py (stand-alone; same camera maths as engine/product3d.camera_at).
It writes PNG frames + anchors.json (the callout anchor projected on screen every few frames); FFmpeg then makes
the clip and draws the leader line + label following the anchor (engine/product3d.lerp_expr).
"""

from __future__ import annotations

import copy
import json
import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from . import product3d

log = logging.getLogger("vividora.blender3d")
SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "blender_model3d.py"
LIGHT_RIGS = ("studio", "soft", "dramatic", "industrial")


def blender_bin() -> str | None:
    b = (os.getenv("BLENDER_BIN") or "").strip()
    if not b:
        return None
    if os.path.isfile(b) and os.access(b, os.X_OK):
        return b
    return shutil.which(b)


def ready() -> bool:
    return bool(blender_bin()) and SCRIPT.is_file()


def job_spec(scene: dict, glb: str | Path, out_dir: str | Path, *, w: int, h: int, fps: int) -> dict:
    """One normalized model3d scene → the JSON the bpy script reads."""
    frame = scene.get("frame") or {}
    shots = []
    for sh in scene.get("shots") or []:
        co = sh.get("callout") or {}
        shots.append({"part": sh.get("part"), "shot": sh.get("shot", "orbit"), "duration": float(sh["duration"]),
                      "focus": sh.get("focus") or frame.get("center") or [0, 0, 0],
                      "radius": sh.get("radius") or frame.get("radius") or 1.0, "extent": sh.get("extent"),
                      "anchor": co.get("anchor"), "label": co.get("text") or ""})
    bgd = scene.get("background") or "studio_dark"
    return {"glb": str(glb), "out_dir": str(out_dir), "w": int(w), "h": int(h), "fps": int(fps),
            "frame": {"center": frame.get("center") or [0, 0, 0], "radius": frame.get("radius") or 1.0},
            "background": product3d.BACKDROP_COLORS.get(bgd, (bgd, bgd))[0], "lighting": scene.get("lighting") or "studio",
            "engine": os.getenv("BLENDER_ENGINE") or "BLENDER_EEVEE_NEXT", "samples": int(os.getenv("BLENDER_SAMPLES") or 16),
            "gpu": os.getenv("BLENDER_GPU", "1") == "1", "anchor_every": max(1, fps // 6), "shots": shots}


def command(spec_path: str | Path) -> list[str]:
    return [blender_bin() or "blender", "-b", "--factory-startup", "-noaudio", "--python", str(SCRIPT), "--", str(spec_path)]


def overlay_args(frames_glob: str, tracks: list[dict], out: Path, *, w: int, h: int, fps: int, color: str,
                 font: str | None = None) -> list[str]:
    """PNG frames + anchor tracks → mp4 with the callout (dot, horizontal leader, label) following the part.
    tracks: [{start, end, label, keys: [[t, x, y], …] (pixels, scene time)}]."""
    col = "0x" + color.lstrip("#")
    th, dot = max(3, round(min(w, h) * 0.004)), max(10, round(min(w, h) * 0.014))
    length = round((0.15 if w < h else 0.10) * w)
    chain = []
    for tr in tracks:
        if not tr.get("keys") or not tr.get("label"):
            continue
        a, b = float(tr["start"]) + 0.3, float(tr["end"])
        en = f"between(t,{a:.3f},{b:.3f})"
        x = product3d.lerp_expr([(k[0], k[1]) for k in tr["keys"]])
        y = product3d.lerp_expr([(k[0], k[2]) for k in tr["keys"]])
        right = sum(k[1] for k in tr["keys"]) / len(tr["keys"]) < 0.55 * w
        lx = f"({x})" if right else f"({x})-{length}"
        chain.append(f"drawbox=x='({x})-{dot // 2}':y='({y})-{dot // 2}':w={dot}:h={dot}:color={col}:t=fill:enable='{en}'")
        chain.append(f"drawbox=x='{lx}':y='({y})-{th // 2}':w={length}:h={th}:color={col}:t=fill:enable='{en}'")
        txt = str(tr["label"]).replace("\\", "\\\\").replace(":", "\\:").replace("'", "’")
        fx = f"({x})+{length}+{round(w * 0.012)}" if right else f"({x})-{length}-{round(w * 0.012)}-tw"
        fnt = f"fontfile='{font}':" if font else ""
        chain.append(f"drawtext={fnt}text='{txt}':fontsize={round(min(w, h) * 0.042)}:fontcolor=white:box=1:"
                     f"boxcolor=black@0.45:boxborderw={round(min(w, h) * 0.012)}:x='{fx}':y='({y})-th/2':"
                     f"enable='between(t,{a + 0.15:.3f},{b:.3f})'")
    vf = ",".join(chain + ["format=yuv420p"])
    return ["-framerate", str(fps), "-i", frames_glob, "-vf", vf, "-c:v", "libx264", "-preset",
            os.getenv("SCENE_X264_PRESET", "veryfast"), "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(fps), str(out)]


def render_scene_clip(scene: dict, glb: Path, out: Path, *, w: int, h: int, fps: int, color: str,
                      run: Callable | None = None, font: str | None = None) -> Path:
    """Blender renders the frames, FFmpeg encodes them with the callouts. `run` = subprocess.run stand-in (tests)."""
    from . import ffmpeg
    run = run or subprocess.run
    work = out.parent / f"{out.stem}_frames"
    work.mkdir(parents=True, exist_ok=True)
    spec = job_spec(scene, glb, work, w=w, h=h, fps=fps)
    sp = work / "job.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    r = run(command(sp), capture_output=True, text=True, timeout=float(os.getenv("BLENDER_TIMEOUT_S") or 1800))
    if getattr(r, "returncode", 1) != 0:
        raise RuntimeError(f"Blender render नहीं हुआ (Blender failed): {(getattr(r, 'stderr', '') or '')[-600:]}")
    tracks = json.loads((work / "anchors.json").read_text(encoding="utf-8")) if (work / "anchors.json").exists() else []
    ffmpeg.run(overlay_args(str(work / "f_%05d.png"), tracks, out, w=w, h=h, fps=fps, color=color, font=font),
               duration=float(scene["duration"]), label="blender model3d encode")
    return out


def prerender(doc: dict, work: Path, *, glb_for: Callable[[str], Path | None], run: Callable | None = None,
              on_progress: Callable[[float, str], None] | None = None) -> dict[str, str]:
    """Normalized doc → {scene id: mp4} for every model3d scene (glb_for(asset) gives the local .glb)."""
    out: dict[str, str] = {}
    video = doc["video"]
    color = video["brand"]["colors"]["primary"]
    scenes = [s for s in doc["scenes"] if s.get("type") == "model3d"]
    for k, sc in enumerate(scenes):
        glb = glb_for(sc["asset"])
        if not glb:
            log.warning("model3d %s: model file missing, skipped", sc["id"])
            continue
        if on_progress:
            on_progress(k / max(1, len(scenes)), f"Blender: 3D shot {k + 1}/{len(scenes)}")
        clip = Path(work) / f"m3d_{sc['id']}.mp4"
        render_scene_clip(sc, Path(glb), clip, w=video["w"], h=video["h"], fps=video["fps"], color=color, run=run)
        out[sc["id"]] = str(clip)
    return out


def swap_clips(doc: dict, clips: dict[str, str]) -> dict:
    """model3d scenes that have a rendered clip → kinetic_text over the clip (captions stay word-timed) or, without
    caption words, a muted video_clip. The callouts are already in the clip."""
    d = copy.deepcopy(doc)
    for i, sc in enumerate(d["scenes"]):
        if sc.get("type") != "model3d" or sc.get("id") not in clips:
            continue
        keep = {k: sc[k] for k in ("id", "duration", "transition", "style", "at") if k in sc}
        if sc.get("words"):
            d["scenes"][i] = {**keep, "type": "kinetic_text", "text": sc.get("text") or " ".join(x["w"] for x in sc["words"]),
                              "words": sc["words"], "bg": {"video": clips[sc["id"]], "dim": 0.0}}
        else:
            d["scenes"][i] = {**keep, "type": "video_clip", "video": clips[sc["id"]], "mute": True,
                              "bg": {"color": (sc.get("bg") or {}).get("color") or "#000000", "dim": 0.0}}
    return d
