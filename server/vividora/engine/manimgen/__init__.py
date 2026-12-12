"""📊 Animated charts & explainers with Manim (Community edition, MIT): bar / line charts, big-number counters,
timelines, A-vs-B, donut, numbered steps — Hindi or English, any bundled font, 16:9 / 9:16 / 1:1, dark / light /
transparent. Manim runs in its own process (MANIM_PYTHON, default this Python) on scenes.py.

    available()               → {"ok", "version"}
    TEMPLATES                 → id → Hindi label + what the items mean
    render(spec, work, prog)  → {"file", "poster", "alpha", "duration", "w", "h"}
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCENES = HERE / "scenes.py"
TEMPLATES = {
    "BarChart": {"label": "📊 Bar chart", "items": "label + value", "hint": "जैसे: राज्य और आबादी"},
    "LineChart": {"label": "📈 Line graph", "items": "label (साल/महीना) + value", "hint": "जैसे: साल-दर-साल कमाई"},
    "Counter": {"label": "🔢 बड़ी संख्या (counter)", "items": "value + label", "hint": "जैसे: 1,00,000 subscribers"},
    "Timeline": {"label": "🗓 Timeline", "items": "label (साल) + text", "hint": "जैसे: 1947 आज़ादी"},
    "Compare": {"label": "⚖ A vs B", "items": "2 × label + value", "hint": "जैसे: भारत vs चीन"},
    "Donut": {"label": "🍩 Donut / pie", "items": "label + value (हिस्सा)", "hint": "जैसे: खर्च का बँटवारा"},
    "Steps": {"label": "✅ Steps / list", "items": "हर line एक step", "hint": "जैसे: 5 आसान steps"},
}
SIZES = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)}


def python() -> str:
    return os.getenv("MANIM_PYTHON") or sys.executable


@lru_cache(maxsize=2)
def _version(py: str) -> str:
    try:
        r = subprocess.run([py, "-c", "import manim; print(manim.__version__)"], capture_output=True, text=True, timeout=120)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def available() -> dict:
    v = _version(python())
    return {"ok": bool(v), "version": v}


def render(spec: dict, work: Path, on_progress=None, *, font_file: Path | None = None) -> dict:
    prog = on_progress or (lambda f, m: None)
    tpl = spec.get("template") if spec.get("template") in TEMPLATES else "BarChart"
    w, h = SIZES.get(spec.get("size") or "16:9", SIZES["16:9"])
    k = {"720": 2 / 3, "1080": 1.0, "480": 4 / 9}.get(str(spec.get("res") or "1080"), 1.0)
    w, h = int(round(w * k / 2) * 2), int(round(h * k / 2) * 2)
    fps = int(spec.get("fps") or 30)
    alpha = spec.get("theme") == "transparent"
    work.mkdir(parents=True, exist_ok=True)
    sp = work / "spec.json"
    sp.write_text(json.dumps(spec, ensure_ascii=False))
    media = work / "media"
    shutil.rmtree(media, ignore_errors=True)
    # Manim's frame: height stays 8 units, width follows the aspect ratio
    fh = 8.0
    fw = fh * w / h
    code = (f"import manimpango, sys\n"
            + (f"manimpango.register_font({str(font_file)!r})\n" if font_file else "")
            + "from manim import config\n"
            + f"config.frame_height = {fh}\nconfig.frame_width = {fw}\n"
            + f"sys.argv = ['manim', 'render', {str(SCENES)!r}, {tpl!r}, '--format', {'webm' if alpha else 'mp4'!r}, "
            + ("'-t', " if alpha else "")
            + f"'-r', '{w},{h}', '--fps', '{fps}', '--media_dir', {str(media)!r}, '-o', 'chart', '--disable_caching', '--progress_bar', 'none', '-v', 'WARNING']\n"
            + "from manim.__main__ import main\nmain()\n")
    runner = work / "run_manim.py"
    runner.write_text(code)
    prog(0.05, "Manim chart बना रहा है")
    t0 = time.time()
    est = max(4.0, float(spec.get("duration") or 6) * 2.5)
    p = subprocess.Popen([python(), str(runner)], cwd=str(work), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         env={**os.environ, "VIVIDORA_SPEC": str(sp), "PYTHONPATH": str(HERE)})
    tail: list[str] = []
    while True:
        line = p.stdout.readline() if p.stdout else ""
        if not line and p.poll() is not None:
            break
        if line:
            tail = (tail + [line.rstrip()])[-30:]
        prog(min(0.9, 0.05 + 0.85 * (time.time() - t0) / est), "Manim chart बना रहा है")
    out = next((f for f in media.rglob(f"chart.{'webm' if alpha else 'mp4'}")), None) or next(media.rglob("*.mp4"), None) or next(media.rglob("*.webm"), None)
    if p.returncode != 0 or not out:
        msg = "\n".join(l for l in tail if l.strip())[-700:]
        raise RuntimeError("Manim: " + (re.sub(r"\x1b\[[0-9;]*m", "", msg) or "render नहीं हुआ"))
    final = work / f"chart.{'webm' if alpha else 'mp4'}"
    shutil.move(str(out), final)
    poster = work / "poster.png"
    dur = _duration(final)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *(["-c:v", "libvpx-vp9"] if alpha else []), "-ss", f"{max(0.0, dur - 0.3):.2f}", "-i", str(final),
                    "-frames:v", "1", "-vf", "scale=480:-2", str(poster)], capture_output=True)
    prog(0.97, "तैयार")
    return {"file": final, "poster": poster if poster.exists() else None, "alpha": alpha, "duration": dur, "w": w, "h": h, "template": tpl}


def _duration(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True)
    try:
        return round(float(r.stdout.strip() or 0), 3)
    except ValueError:
        return 0.0
