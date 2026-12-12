"""Open-source GPU models, run on a rented GPU (fal.ai) because this server has none — paid per use, always opt-in,
counted in API & Keys → 💰 खर्च (engine/meter.py). When a local NVIDIA GPU arrives these same models can run there.

  lipsync(video, audio)  LatentSync (ByteDance, Apache-2.0) — the mouth follows a new voice (dubbing, voice-over)
                         fal-ai/latentsync · $0.20 per clip up to 40 s
  image_to_3d(image)     TRELLIS.2 (Microsoft) — image → textured .glb, much better than TripoSR
                         fal-ai/trellis-2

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
