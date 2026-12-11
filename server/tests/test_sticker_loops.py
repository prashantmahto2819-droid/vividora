"""Exit (anim_out) and loop (anim_loop) animations of a free picture: the render moves it the way the preview maths says.
Run: python3 tests/test_sticker_loops.py"""
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vividora.engine import compose, effects as fx, render  # noqa: E402

T = Path(tempfile.mkdtemp(prefix="vividora-loops-"))
W, H = 640, 360


def ff(*a):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *a], check=True)


def frames(effects: dict, name: str, times) -> list[np.ndarray]:
    meta = {"width": W, "height": H, "fps": 25, "duration": 4.0, "has_audio": True}
    pre = {"id": "t", "label": "t", "width": W, "height": H, "fit": "crop", "burn_captions": False,
           "video": {"crf": 18, "preset": "ultrafast", "fps_max": 60}, "audio": {"loudness": -14, "true_peak": -1.5}}
    r = render.render(video=T / "main.mp4", audio=None, meta=meta, edl={"duration": 4.0, "cuts": []}, transcript=None, preset=pre, style=None,
                      out_dir=T / name, name=name, effects=effects, face_track="off", encoder_preset="ultrafast", burn_captions=False)
    f = r["files"][0]["path"]
    out = []
    for t in times:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(f), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True).stdout
        out.append(np.frombuffer(raw, np.uint8).reshape(H, W, 3).astype(np.float32))
    return out


def box(im):
    m = (im[..., 0] > 150) & (im[..., 1] < 90) & (im[..., 2] < 90)
    if m.sum() < 30:
        return None
    ys, xs = np.where(m)
    return float(xs.mean()) / W, float(ys.mean()) / H, float(xs.max() - xs.min()) / W, int(m.sum())


def main():
    ff("-f", "lavfi", "-i", f"color=c=0x303030:s={W}x{H}:d=4:r=25", "-f", "lavfi", "-i", "sine=f=300:d=4", "-c:v", "libx264", "-preset", "ultrafast",
       "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(T / "main.mp4"))
    ff("-f", "lavfi", "-i", "color=c=red:s=200x120", "-frames:v", "1", str(T / "s.png"))
    base = {"type": "image", "path": str(T / "s.png"), "start": 0.2, "end": 3.8, "fit": "free", "x": 0.5, "y": 0.5, "scale": 0.3, "_id": "a"}
    assert not compose.is_pro(base) and not compose.is_pro({**base, "anim_out": "none", "anim_loop": "none"})
    assert compose.is_pro({**base, "anim_loop": "float"}) and compose.is_pro({**base, "anim_out": "fade"})

    # loops: the centre / size / turn at each moment follows loop_anim (measured from where the still sticker sits — pixel rounding)
    times = [1.0, 1.25, 1.5, 1.75, 2.0, 2.4]
    rest = box(frames({"broll": [{**base, "crop": {"x": 0, "y": 0, "w": 1, "h": 1}}]}, "rest", [1.5])[0])
    for loop, key in (("sway", "dx"), ("float", "dy"), ("pulse", "k"), ("orbit", "dx"), ("bob", "dy")):
        fr = frames({"broll": [{**base, "anim_loop": loop, "loop_speed": 1.5}]}, "loop_" + loop, times)
        got, want = [], []
        for t, im in zip(times, fr):
            b = box(im)
            assert b, (loop, t)
            a = fx.loop_anim(loop, t - base["start"], 1.5)
            if key == "dx":
                got.append(b[0] - rest[0]); want.append(a["dx"])
            elif key == "dy":
                got.append(b[1] - rest[1]); want.append(a["dy"])
            else:
                got.append(b[2] / rest[2]); want.append(a["k"])
        err = max(abs(g - w) for g, w in zip(got, want))
        spread = max(want) - min(want)
        assert spread > 0.004 and err < max(0.004, spread * 0.35), (loop, [round(x, 4) for x in got], [round(x, 4) for x in want])
        print(f"PASS loop {loop}: moves {spread:.3f}, off by at most {err:.4f}")
    # spin: the box keeps turning (its width as seen changes)
    fr = frames({"broll": [{**base, "anim_loop": "spin"}]}, "loop_spin", [1.2, 1.7, 2.2])
    widths = [box(im)[2] for im in fr]
    assert max(widths) - min(widths) > 0.02, widths
    print("PASS loop spin: turns", [round(w, 3) for w in widths])

    # exits: present before the exit, gone / moved at the very end
    for out, check in (("fade", "gone"), ("shrink", "small"), ("slide_down", "lower"), ("fall", "lower"), ("spin_out", "small")):
        fr = frames({"broll": [{**base, "anim_out": out}]}, "out_" + out, [2.5, 3.7])
        before, near_end = box(fr[0]), box(fr[1])
        assert before and abs(before[2] - 0.3) < 0.03, (out, before)
        if check == "gone":
            px = fr[1][int(H * 0.5), int(W * 0.5)]
            assert px[0] < 200, (out, px)                           # faded towards the background
        elif check == "small":
            assert near_end is None or near_end[2] < before[2] * 0.8, (out, before, near_end)
        else:
            assert near_end is None or near_end[1] > before[1] + 0.03, (out, before, near_end)
        print(f"PASS out {out}: {check} at the end")
    # entrance + exit + loop together still render
    fr = frames({"broll": [{**base, "anim": "pop", "anim_out": "shrink", "anim_loop": "wiggle"}]}, "all3", [0.25, 1.5, 3.75])
    assert box(fr[1]) is not None
    print("ALL PASS")


if __name__ == "__main__":
    main()
