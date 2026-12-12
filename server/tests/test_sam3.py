"""SAM 3 object cut-out: RLE answers (COCO string, count lists, row-major pairs, k objects × frames) → a transparent
webm whose alpha matches the object; when the RLE can't be read the video endpoint is used (alpha or difference).
Run: python3 tests/test_sam3.py"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["FAL_KEY"] = "test"
os.environ.setdefault("DATA_ROOT", tempfile.mkdtemp())
from vividora.engine import sam3  # noqa: E402

T = Path(tempfile.mkdtemp(prefix="vividora-sam3-"))
W, H, FPS, SECS = 160, 96, 12, 2


def enc_counts(mask):
    flat = mask.T.reshape(-1).astype(np.uint8)
    cnts, cur, run = [], 0, 0
    for v in flat:
        if v != cur:
            cnts.append(run)
            run, cur = 0, v
        run += 1
    cnts.append(run)
    return cnts


def enc_str(cnts):
    s = []
    for i, x in enumerate(cnts):
        if i > 2:
            x -= cnts[i - 2]
        more = True
        while more:
            c = x & 0x1F
            x >>= 5
            more = (x != -1) if (c & 0x10) else (x != 0)
            if more:
                c |= 0x20
            s.append(chr(c + 48))
    return "".join(s)


def box_at(t):  # the "object": a box moving right
    m = np.zeros((H, W), bool)
    x = 20 + t * 3
    m[30:70, x:x + 40] = True
    return m


def make_call(answer_rle=None, video_file=None):
    seen = []

    def call(method, url, body=None, headers=None):
        if method == "POST":
            seen.append((url.rsplit("/", 2)[-2] + "/" + url.rsplit("/", 1)[-1], body))
            if "video-rle" in url:
                if answer_rle is None:
                    return {"detail": "boom"}
                return {"rle": answer_rle}
            return {"video": {"url": "https://x/sam.webm"}}
        raise AssertionError(url)
    return call, seen


def run(answer, video_file=None, prompt="box"):
    call, seen = make_call(answer, video_file)
    dl = (lambda url, dest: Path(subprocess.run(["cp", str(video_file), str(dest)]) and dest) or dest) if video_file else None
    r = sam3.cutout(src, T / f"w{len(list(T.iterdir()))}", prompt=prompt, call=call, download=dl)
    return r, seen


def alpha_of(p):
    return sam3.read_gray_frames(p, W, H, alpha=True)


def main():
    global src
    src = T / "src.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={W}x{H}:r={FPS}:d={SECS}", "-pix_fmt", "yuv420p", str(src)], check=True)
    n = FPS * SECS
    masks = [box_at(t) for t in range(n)]
    # 1. COCO strings, one per frame
    r, seen = run([enc_str(enc_counts(m)) for m in masks])
    assert r["engine"].startswith("rle") and "order F" in r["engine"] and r["frames"] == n and r["file"].suffix == ".webm", r
    assert seen[0][0].endswith("sam-3/video-rle") and seen[0][1]["video_url"].startswith("data:video/mp4;base64,") and seen[0][1]["prompt"] == "box"
    a = alpha_of(r["file"])
    assert len(a) >= n - 1, len(a)
    t = 10
    inside, outside = a[t][50, 20 + t * 3 + 20], a[t][10, 5]
    assert inside > 200 and outside < 30, (inside, outside)
    print("COCO strings ok", r["engine"], r["coverage"])
    # 2. two objects × frames, object-major, as count lists inside dicts + a JSON file answer
    m2 = np.zeros((H, W), bool)
    m2[5:15, 120:150] = True
    items = [{"size": [H, W], "counts": enc_counts(m)} for m in masks] + [{"size": [H, W], "counts": enc_counts(m2)} for _ in masks]
    r, _ = run(items)
    a = alpha_of(r["file"])
    assert a[5][10, 135] > 200 and a[5][50, 20 + 15 + 20] > 200, "both objects"
    print("objects × frames ok", r["engine"])
    # 3. row-major "start length" pairs
    def pairs(m):
        flat = m.reshape(-1).astype(int)
        idx = np.flatnonzero(np.diff(np.r_[0, flat, 0]))
        return " ".join(f"{s + 1} {e - s}" for s, e in zip(idx[0::2], idx[1::2]))
    r, _ = run([pairs(m) for m in masks])
    assert "order C" in r["engine"], r["engine"]
    print("pairs ok", r["engine"])
    # 4. RLE unreadable → video endpoint, mask applied as a colour overlay → recovered by difference
    over = T / "overlay.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-f", "lavfi", "-i", f"color=c=0x00ff00:s=40x40:r={FPS}", "-filter_complex",
                    "[0:v][1:v]overlay=x='20+3*n':y=30:shortest=1", "-pix_fmt", "yuv420p", str(over)], check=True)
    r, seen = run(None, video_file=over)
    assert r["engine"] == "video (diff)" and "rle" in r["note"], r
    assert seen[1][0].endswith("sam-3/video") and seen[1][1]["apply_mask"] is True
    a = alpha_of(r["file"])
    assert a[10][50, 20 + 30 + 20] > 200 and a[10][10, 5] < 30
    print("fallback diff ok")
    # 5. nothing found → a clear message
    try:
        run([enc_str(enc_counts(np.zeros((H, W), bool))) for _ in masks], prompt="unicorn")
        raise AssertionError("should fail")
    except RuntimeError as e:
        assert "unicorn" in str(e)
    # 6. solid background instead of alpha
    call, _ = make_call([enc_str(enc_counts(m)) for m in masks])
    r = sam3.cutout(src, T / "bg", prompt="box", bg="#00b140", call=call)
    assert r["file"].suffix == ".mp4" and not r["alpha"]
    print("ALL PASS")


if __name__ == "__main__":
    main()
