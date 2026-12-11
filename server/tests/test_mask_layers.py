"""Mask layers (engine/masks.py `extra`): add / subtract / intersect / difference, in the maths and in a real render.
Run: python3 tests/test_mask_layers.py"""
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vividora.engine import masks, render  # noqa: E402

T = Path(tempfile.mkdtemp(prefix="vividora-mlayers-"))
W, H = 640, 360
BIG = {"shape": "circle", "x": 0.5, "y": 0.5, "w": 0.8, "feather": 0}
HOLE = {"shape": "circle", "x": 0.5, "y": 0.5, "w": 0.3, "feather": 0}


def ff(*a):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *a], check=True)


def maths():
    def at(m, x, y):
        return round(float(m[int(y * 200), int(x * 200)]))
    for mode, want in (("add", (1, 1, 0)), ("subtract", (0, 1, 0)), ("intersect", (1, 0, 0)), ("difference", (0, 1, 0))):
        m = masks.draw(masks.clean({**BIG, "extra": [{**HOLE, "mode": mode}]}), 200, 200)
        got = (at(m, .5, .5), at(m, .25, .5), at(m, .02, .02))
        assert got == want, (mode, got, want)
    # a third layer adds a dot outside the big circle
    m = masks.draw(masks.clean({**BIG, "extra": [{**HOLE, "mode": "subtract"}, {"shape": "circle", "x": 0.05, "y": 0.05, "w": 0.06, "feather": 0, "mode": "add"}]}), 200, 200)
    assert at(m, .05, .05) == 1 and at(m, .5, .5) == 0 and at(m, .25, .5) == 1
    # junk is dropped, an unknown mode becomes add, layers are capped, keyframes on a layer make it animated
    sp = masks.clean({**BIG, "extra": [{**HOLE, "mode": "bogus", "kf": {"x": [{"t": 0, "v": 0.3}, {"t": 1, "v": 0.7}]}}, "junk", {"shape": "nope"}]})
    assert len(sp["extra"]) == 1 and sp["extra"][0]["mode"] == "add" and masks.is_animated(sp) and not masks.is_animated(masks.clean(BIG))
    assert len(masks.clean({**BIG, "extra": [dict(HOLE, mode="add")] * 20})["extra"]) == masks.MAX_LAYERS - 1
    print("PASS maths: add / subtract / intersect / difference, three layers, cleaning")


def rendered():
    ff("-f", "lavfi", "-i", f"color=c=0x202020:s={W}x{H}:d=2:r=25", "-f", "lavfi", "-i", "sine=f=300:d=2", "-c:v", "libx264", "-preset", "ultrafast",
       "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(T / "main.mp4"))
    ff("-f", "lavfi", "-i", "color=c=red:s=400x400", "-frames:v", "1", str(T / "s.png"))
    meta = {"width": W, "height": H, "fps": 25, "duration": 2.0, "has_audio": True}
    pre = {"id": "t", "label": "t", "width": W, "height": H, "fit": "crop", "burn_captions": False,
           "video": {"crf": 18, "preset": "ultrafast", "fps_max": 60}, "audio": {"loudness": -14, "true_peak": -1.5}}
    clip = {"type": "image", "path": str(T / "s.png"), "start": 0.0, "end": 2.0, "fit": "free", "x": 0.5, "y": 0.5, "scale": 0.5, "_id": "a",
            "mask": {**BIG, "extra": [{**HOLE, "mode": "subtract"}]}}
    r = render.render(video=T / "main.mp4", audio=None, meta=meta, edl={"duration": 2.0, "cuts": []}, transcript=None, preset=pre, style=None,
                      out_dir=T / "o", name="o", effects={"broll": [clip]}, face_track="off", encoder_preset="ultrafast", burn_captions=False)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1.0", "-i", str(r["files"][0]["path"]), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout
    im = np.frombuffer(raw, np.uint8).reshape(H, W, 3).astype(int)
    red = lambda x, y: im[int(y), int(x), 0] > 150 and im[int(y), int(x), 1] < 90   # noqa: E731
    cx, cy, side = W / 2, H / 2, W * 0.5            # the picture is 320 px square, centred
    assert not red(cx, cy), "the hole in the middle shows the video behind"
    assert red(cx - side * 0.28, cy), "the ring between the two circles is the picture"
    assert not red(cx - side * 0.48, cy - side * 0.48), "outside the big circle is cut away"
    print("PASS render: big circle minus small circle → a ring on the video")


if __name__ == "__main__":
    maths()
    rendered()
    print("ALL PASS")
