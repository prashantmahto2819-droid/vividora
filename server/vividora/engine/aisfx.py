"""AI sound effects from a description — "dhamaka", "crowd cheering", "door creak" → a new SFX file, made for you.

Default: ElevenLabs Sound Effects v2 on fal.ai (fal-ai/elevenlabs/sound-effects/v2: {text, duration_seconds 0.5–22,
prompt_influence, loop} → {audio: {url}}), $0.002 per second (PRICE_AI_SFX_SEC). Paid output may be used commercially.
Another fal model with the same inputs can be named in FAL_SFX_MODEL.
"""

from __future__ import annotations

import base64
import os
import subprocess
import urllib.request
from pathlib import Path

from . import cloudasr, meter

IDEAS = ["whoosh transition", "cinematic boom hit", "riser build-up 4 seconds", "crowd cheering and clapping", "camera shutter click",
         "cartoon pop", "glitch digital stutter", "heartbeat thump", "thunder rumble", "notification ding", "typing on keyboard",
         "record scratch", "magic sparkle shimmer", "explosion with debris", "temple bell ring", "dhol drum hit"]


def ready() -> bool:
    return bool(os.getenv("FAL_KEY"))


def model() -> str:
    return (os.getenv("FAL_SFX_MODEL") or "fal-ai/elevenlabs/sound-effects/v2").strip("/")


def estimate_usd(seconds: float | None) -> float:
    return round(meter.price("ai_sfx") * float(seconds or 5), 4)


def generate(text: str, out: Path, *, seconds: float | None = None, loop: bool = False, influence: float = 0.4, fal=None, fetch=None) -> Path:
    """→ an MP3 at `out`. `seconds` None lets the model pick the length."""
    if not ready():
        raise ValueError("fal.ai की key नहीं है — Settings → API & Keys में FAL_KEY डालें")
    text = " ".join(str(text or "").split())[:300]
    if not text:
        raise ValueError("लिखें कि कैसी आवाज़ चाहिए — जैसे “whoosh transition”")
    body = {"text": text, "prompt_influence": max(0.0, min(1.0, float(influence))), "loop": bool(loop)}
    if seconds:
        body["duration_seconds"] = max(0.5, min(22.0, float(seconds)))
    meter.check("ai_sfx")
    res = (fal or cloudasr.fal_run)(model(), body, max_wait=300)
    f = res.get("audio") or res.get("audio_file") or {}
    url = f.get("url") if isinstance(f, dict) else None
    if not url:
        raise RuntimeError("fal.ai ने आवाज़ नहीं लौटाई: " + str(res)[:160])
    raw = out.with_suffix(".bin")
    if url.startswith("data:"):
        raw.write_bytes(base64.b64decode(url.split(",", 1)[1]))
    elif fetch:
        raw.write_bytes(fetch(url))
    else:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Vividora/1.0"}), timeout=120) as r:
            raw.write_bytes(r.read())
    try:
        p = subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-i", str(raw), "-vn", "-ac", "2", "-ar", "44100",
                            "-c:a", "libmp3lame", "-b:a", "192k", str(out)], capture_output=True, text=True)
        if p.returncode != 0 or not out.exists():
            raise RuntimeError("आवाज़ की फ़ाइल नहीं खुली: " + (p.stderr or "")[-200:])
    finally:
        raw.unlink(missing_ok=True)
    d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)], capture_output=True, text=True)
    try:
        meter.add("ai_sfx", text[:60], float(d.stdout.strip()))
    except ValueError:
        meter.add("ai_sfx", text[:60], float(seconds or 5))
    return out
