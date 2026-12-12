"""Multicam: two cameras that started at different moments are synced by their sound, and the cut follows whoever talks.
Run: python3 tests/test_multicam.py"""
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vividora.engine import multicam  # noqa: E402

T = Path(tempfile.mkdtemp(prefix="vividora-mc-"))
SR = 16000


def wav(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32000).astype(np.int16).tobytes())


def cam(name, color, audio, start, dur):
    a = T / f"{name}.wav"
    wav(a, audio[int(start * SR):int((start + dur) * SR)])
    out = T / f"{name}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s=320x180:r=25:d={dur}", "-i", str(a),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out)], check=True)
    return out


def main():
    rng = np.random.default_rng(1)
    total = 16.0
    t = np.arange(int(total * SR)) / SR
    # two people take turns: A 0–5 s, B 5–10 s, A 10–16 s (speech-like: noise with a syllable rhythm)
    syll = (0.5 + 0.5 * np.sin(2 * np.pi * 4 * t)) ** 2
    a_on = ((t < 5) | (t >= 10)).astype(float)
    b_on = ((t >= 5) & (t < 10)).astype(float)
    va = rng.normal(0, 0.25, len(t)) * syll * a_on
    vb = rng.normal(0, 0.25, len(t)) * syll * b_on
    room = rng.normal(0, 0.003, len(t))
    mic1 = va + 0.25 * vb + room          # camera 1 is next to A
    mic2 = 0.25 * va + vb + room * 1.3    # camera 2 is next to B
    c1 = cam("cam1", "red", mic1, 0.0, 15.0)
    c2 = cam("cam2", "blue", mic2, 1.5, 14.5)   # camera 2 was switched on 1.5 s later
    sy = multicam.sync([c1, c2])
    assert abs(sy[1]["offset"] + 1.5) < 0.02 and sy[1]["confidence"] > 6, sy
    print("sync ok", sy)
    r = multicam.render([c1, c2], T / "out", min_shot=1.5)
    segs = r["segments"]
    assert r["shots"] >= 3 and segs[0][2] == 0, segs
    # common timeline starts at master 1.5 s → B speaks 3.5–8.5 there
    mid = [c for a, b, c in segs if a <= 6.0 < b]
    assert mid == [1], segs
    late = [c for a, b, c in segs if a <= 10.5 < b]
    assert late == [0], segs

    def color_at(sec):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(sec), "-i", str(r["file"]), "-frames:v", "1", "-vf", "scale=1:1",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        return tuple(raw[:3])
    red, blue = color_at(1.0), color_at(6.0)
    assert red[0] > 150 and red[2] < 80 and blue[2] > 150 and blue[0] < 80, (red, blue)
    info = multicam.probe(r["file"])
    assert info["audio"] and abs(info["dur"] - r["duration"]) < 0.3, (info, r["duration"])
    print("cut ok", segs, r["seconds_per_camera"])
    # a wide camera: used when both talk / nobody talks
    lv = [np.array([-10.0] * 20 + [-60.0] * 20), np.array([-60.0] * 20 + [-60.0] * 20), np.array([-30.0] * 40)]
    pl = multicam.plan(lv, min_shot=1.0, wide=2)
    assert pl[0][2] == 0 and pl[-1][2] == 2, pl
    print("ALL PASS")


if __name__ == "__main__":
    main()
