"""SAM 3 (Meta, open weights) on fal.ai: "cut this object out of the video" by just naming it — "person", "red car",
"dog, ball" — or by a box. → a transparent VP9 webm of only that object (an overlay clip for the editor / montage).

Two fal endpoints, tried in this order:
  fal-ai/sam-3/video-rle   per-frame masks as RLE strings → we build the alpha ourselves (best edges, cheapest)
  fal-ai/sam-3/video       a video with the mask applied → used when the RLE answer can't be read: alpha if the file
                           has it, otherwise the mask is recovered from what changed between the answer and the input.
fal does not document the RLE layout, so the reader accepts COCO compressed strings, COCO count lists and
"start length" pairs, picks the orientation that gives compact shapes, and lines frames up by count. The job result
says which path was used ("engine"), so the first real run tells us what fal sends.
Price (fal): $0.005 per 16 frames → 30 s at 24 fps ≈ $0.23.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
from pathlib import Path

import numpy as np

RLE_MODEL = "fal-ai/sam-3/video-rle"
VIDEO_MODEL = "fal-ai/sam-3/video"
MAX_SECONDS = 30
FPS_MAX = 24
MAX_SIDE = 1280


def ready() -> bool:
    return bool(os.getenv("FAL_KEY"))


def usd(frames: int) -> float:
    return round(0.005 * ((max(1, frames) + 15) // 16), 3)


# ---------------------------------------------------------------- RLE readers
def coco_counts_from_string(s: str) -> list[int]:
    """pycocotools' compressed RLE string → run lengths (LEB128-like, 5 bits per char, deltas from m-2)."""
    cnts: list[int] = []
    p = 0
    while p < len(s):
        x, k, more = 0, 0, True
        while more:
            if p >= len(s):
                raise ValueError("truncated RLE")
            c = ord(s[p]) - 48
            x |= (c & 0x1F) << (5 * k)
            more = bool(c & 0x20)
            p += 1
            k += 1
            if not more and (c & 0x10):
                x |= -1 << (5 * k)
        if len(cnts) > 2:
            x += cnts[-2]
        cnts.append(x)
    return cnts


def counts_to_flat(cnts: list[int], n: int) -> np.ndarray:
    flat = np.zeros(n, dtype=np.uint8)
    pos, val = 0, 0
    for c in cnts:
        if c < 0:
            raise ValueError("negative run")
        if val:
            flat[pos:pos + c] = 1
        pos += c
        val ^= 1
    if pos != n:
        raise ValueError(f"RLE covers {pos} pixels, frame has {n}")
    return flat


def pairs_to_flat(s: str, n: int) -> np.ndarray:
    """'start length start length …' (1-based starts, Kaggle style)."""
    nums = [int(x) for x in s.split()]
    if len(nums) % 2:
        raise ValueError("odd pair list")
    flat = np.zeros(n, dtype=np.uint8)
    for st, ln in zip(nums[0::2], nums[1::2]):
        if st < 1 or st - 1 + ln > n:
            raise ValueError("pair outside frame")
        flat[st - 1:st - 1 + ln] = 1
    return flat


def _raw_flat(item, h: int, w: int) -> np.ndarray:
    n = h * w
    if item is None or item == "" or item == []:
        return np.zeros(n, dtype=np.uint8)
    if isinstance(item, dict):
        size = item.get("size")
        if isinstance(size, (list, tuple)) and len(size) == 2 and int(size[0]) * int(size[1]) != n:
            raise ValueError(f"mask size {size} ≠ video {h}x{w}")
        cnt = item.get("counts")
        if isinstance(cnt, str):
            return counts_to_flat(coco_counts_from_string(cnt), n)
        if isinstance(cnt, list):
            return counts_to_flat([int(x) for x in cnt], n)
        raise ValueError("dict without counts")
    if isinstance(item, list):
        return counts_to_flat([int(x) for x in item], n)
    s = str(item).strip()
    if s.startswith("{"):
        return _raw_flat(json.loads(s), h, w)
    if s.replace(" ", "").isdigit() and " " in s:
        return pairs_to_flat(s, n)
    return counts_to_flat(coco_counts_from_string(s), n)


def _edges(m: np.ndarray) -> float:
    """Boundary length per mask pixel — small for real shapes, large when a mask is read in the wrong order."""
    a = int(m.sum())
    if a == 0:
        return 0.0
    return float(np.count_nonzero(m[1:, :] != m[:-1, :]) + np.count_nonzero(m[:, 1:] != m[:, :-1])) / a


def decode_masks(items: list, h: int, w: int) -> tuple[list[np.ndarray], str]:
    """→ per-item boolean masks (h, w) and the order used ("F" = column-major like COCO, "C" = row-major)."""
    flats = [_raw_flat(it, h, w) for it in items]
    sample = [f for f in flats if f.any()][:8]
    if not sample:
        return [np.zeros((h, w), bool) for _ in flats], "F"
    col = sum(_edges(f.reshape((w, h)).T) for f in sample)
    row = sum(_edges(f.reshape((h, w))) for f in sample)
    order = "F" if col <= row else "C"
    if order == "F":
        return [f.reshape((w, h)).T.astype(bool) for f in flats], order
    return [f.reshape((h, w)).astype(bool) for f in flats], order


def _iou(a: np.ndarray, b: np.ndarray) -> float:
    u = np.count_nonzero(a | b)
    return np.count_nonzero(a & b) / u if u else 1.0


def frames_from_masks(masks: list[np.ndarray], n_frames: int) -> list[np.ndarray]:
    """One list entry per frame, or k objects × frames (either order) → one union mask per frame."""
    m = len(masks)
    if m == 0:
        raise ValueError("कोई mask नहीं")
    if m % n_frames == 0 and m > n_frames:
        k = m // n_frames
        obj_major = [[masks[o * n_frames + t] for t in range(n_frames)] for o in range(k)]
        frm_major = [[masks[t * k + o] for t in range(n_frames)] for o in range(k)]
        score = lambda objs: np.mean([_iou(o[t], o[t + 1]) for o in objs for t in range(min(n_frames - 1, 30))])  # noqa: E731
        objs = obj_major if score(obj_major) >= score(frm_major) else frm_major
        return [np.logical_or.reduce([o[t] for o in objs]) for t in range(n_frames)]
    if m == n_frames:
        return masks
    # different count (e.g. fal sampled another fps): nearest mask in time
    return [masks[min(m - 1, round(t * m / n_frames))] for t in range(n_frames)]


# ---------------------------------------------------------------- video helpers
def probe(p: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-show_entries",
                        "stream=codec_type,width,height,r_frame_rate,nb_read_packets,pix_fmt:stream_tags=alpha_mode:format=duration",
                        "-of", "json", str(p)], capture_output=True, text=True)
    d = json.loads(r.stdout or "{}")
    v = next((x for x in d.get("streams") or [] if x.get("codec_type") == "video"), {})
    try:
        a, b = (v.get("r_frame_rate") or "24/1").split("/")
        fps = float(a) / float(b or 1)
    except (ValueError, ZeroDivisionError):
        fps = 24.0
    return {"w": int(v.get("width") or 0), "h": int(v.get("height") or 0), "fps": fps, "frames": int(v.get("nb_read_packets") or 0),
            "alpha": (v.get("tags") or {}).get("alpha_mode") == "1" or "a" in str(v.get("pix_fmt") or "").replace("yuv", ""),
            "dur": float((d.get("format") or {}).get("duration") or 0)}


def read_gray_frames(p: Path, w: int, h: int, alpha: bool = False) -> np.ndarray:
    args = ["ffmpeg", "-v", "error"] + (["-c:v", "libvpx-vp9"] if alpha else []) + ["-i", str(p), "-vf", f"scale={w}:{h}",
                                                                                     "-pix_fmt", "gray" if not alpha else "rgba", "-f", "rawvideo", "-"]
    raw = subprocess.run(args, capture_output=True, check=True).stdout
    if alpha:
        a = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 4)
        return a[..., 3]
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w)


def read_rgb_frames(p: Path, w: int, h: int) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-vf", f"scale={w}:{h}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)


def diff_masks(src: Path, out: Path, w: int, h: int, n: int) -> list[np.ndarray]:
    """apply_mask answer without alpha: wherever SAM drew its mask the picture changed — that IS the mask."""
    a = read_rgb_frames(src, w, h).astype(np.int16)
    b = read_rgb_frames(out, w, h).astype(np.int16)
    k = min(len(a), len(b))
    if not k:
        raise ValueError("SAM 3 का video खाली")
    masks = []
    for t in range(k):
        d = np.abs(a[t] - b[t]).sum(axis=2)
        masks.append(d > 60)
    return frames_from_masks(masks, n)


def write_alpha(src: Path, masks: list[np.ndarray], fps: float, dest: Path, *, feather: float = 1.2, keep_bg: str | None = None) -> Path:
    """Source frames + masks → VP9 webm with alpha (or a solid colour behind, keep_bg='#rrggbb')."""
    info = probe(src)
    w, h = info["w"], info["h"]
    blur = f",gblur=sigma={feather}" if feather > 0 else ""
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{w}x{h}", "-r", f"{fps:.4f}", "-i", "-"]
    if keep_bg:
        c = keep_bg.lstrip("#")
        fc = (f"[1:v]format=gray{blur}[m];[0:v]format=rgba[s];[s][m]alphamerge[fg];color=c=0x{c}:s={w}x{h}:r={fps:.4f}[bg];"
              f"[bg][fg]overlay=shortest=1,format=yuv420p[v]")
        cmd += ["-filter_complex", fc, "-map", "[v]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-movflags", "+faststart", str(dest)]
    else:
        fc = f"[1:v]format=gray{blur}[m];[0:v]format=rgba[s];[s][m]alphamerge,format=yuva420p[v]"
        cmd += ["-filter_complex", fc, "-map", "[v]", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "30",
                "-deadline", "good", "-cpu-used", "4", "-row-mt", "1", "-auto-alt-ref", "0", "-metadata:s:v:0", "alpha_mode=1", str(dest)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for m in masks:
            proc.stdin.write((m.astype(np.uint8) * 255).tobytes())
        proc.stdin.close()
    except BrokenPipeError:
        pass
    err = proc.stderr.read().decode(errors="replace")
    if proc.wait() != 0 or not dest.exists():
        raise RuntimeError("cutout video नहीं बना: " + err[-300:])
    return dest


# ---------------------------------------------------------------- the job
def _uri(p: Path, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(p.read_bytes()).decode()}"


def _get_json(url: str, dest: Path, download) -> object:
    _dl(url, dest, download)
    return json.loads(dest.read_text(encoding="utf-8"))


def _dl(url: str, dest: Path, download=None) -> Path:
    if download:
        return download(url, dest)
    from .runpod import download as d
    return d(url, dest, max_bytes=600 * 1024 * 1024)


def cutout(video: Path, work: Path, *, prompt: str = "", boxes: list[dict] | None = None, threshold: float = 0.4,
           start: float = 0.0, seconds: float | None = None, bg: str | None = None, call=None, download=None, on_progress=None) -> dict:
    """→ {"file", "engine", "frames", "w", "h", "coverage", "usd"}"""
    from . import meter
    from .cloudasr import fal_run
    if not ready():
        raise RuntimeError("FAL_KEY नहीं है — API & Keys में fal.ai key डालें")
    if not (prompt or "").strip() and not boxes:
        raise ValueError("क्या काटना है लिखें — जैसे: person, car, dog")
    meter.check("sam3")
    prog = on_progress or (lambda f, m: None)
    work.mkdir(parents=True, exist_ok=True)
    info0 = probe(video)
    if not info0["w"]:
        raise ValueError("video नहीं पढ़ा गया")
    secs = min(MAX_SECONDS, float(seconds) if seconds else MAX_SECONDS)
    fps = min(FPS_MAX, info0["fps"] or FPS_MAX)
    k = min(1.0, MAX_SIDE / max(info0["w"], info0["h"]))
    w, h = int(info0["w"] * k) & ~1, int(info0["h"] * k) & ~1
    src = work / "in.mp4"
    prog(0.04, "video तैयार कर रहे हैं (≤30 s, ≤1280px)")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0.0, start):.3f}", "-t", f"{secs:.3f}", "-i", str(video),
                    "-vf", f"scale={w}:{h},fps={fps:.4f},setsar=1", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                    "-pix_fmt", "yuv420p", str(src)], check=True)
    info = probe(src)
    n = info["frames"] or max(1, round(info["dur"] * fps))
    body = {"video_url": _uri(src, "video/mp4"), "prompt": (prompt or "").strip()[:200],
            "detection_threshold": max(0.05, min(0.95, float(threshold or 0.4)))}
    if boxes:
        body["box_prompts"] = [{k2: int(b[k2]) for k2 in ("x_min", "y_min", "x_max", "y_max")} for b in boxes[:8]
                               if all(k2 in b for k2 in ("x_min", "y_min", "x_max", "y_max"))]
    masks, engine, note = None, "", ""
    prog(0.12, "SAM 3 (GPU, fal.ai) object ढूँढ रहा है")
    try:
        out = fal_run(RLE_MODEL, {**body, "apply_mask": False}, call=call, poll_s=2.0, max_wait=1200)
        rle = out.get("rle")
        if isinstance(rle, dict) and rle.get("url"):
            rle = _get_json(rle["url"], work / "rle.json", download)
        if isinstance(rle, dict):
            rle = rle.get("rle") or rle.get("masks") or rle.get("frames") or []
        if not isinstance(rle, list) or not rle:
            raise ValueError("RLE खाली")
        per, order = decode_masks(rle, info["h"], info["w"])
        masks = frames_from_masks(per, n)
        engine = f"rle ({len(rle)} masks, order {order})"
    except Exception as e:  # noqa: BLE001 — the second endpoint still gives a usable answer
        note = f"rle: {str(e)[:160]}"
        prog(0.4, "दूसरा तरीका: SAM 3 video")
        out = fal_run(VIDEO_MODEL, {**body, "apply_mask": True, "video_output_type": "VP9 (.webm)"}, call=call, poll_s=2.0, max_wait=1200)
        url = ((out.get("video") or {}).get("url")) or ""
        if not url:
            raise RuntimeError("SAM 3 ने video नहीं दिया" + (f" ({note})" if note else "")) from None
        got = _dl(url, work / "sam.webm", download)
        gi = probe(got)
        if gi["alpha"]:
            al = read_gray_frames(got, info["w"], info["h"], alpha=True)
            masks = frames_from_masks([a > 127 for a in al], n)
            engine = "video (alpha)"
        else:
            masks = diff_masks(src, got, info["w"], info["h"], n)
            engine = "video (diff)"
    cover = float(np.mean([m.mean() for m in masks])) if masks else 0.0
    if cover < 0.001:
        raise RuntimeError(f"“{prompt}” video में नहीं मिला — दूसरा शब्द (English में) या कम threshold आज़माएँ")
    prog(0.85, "पारदर्शी video बना रहे हैं")
    dest = work / ("sam3_cutout.mp4" if bg else "sam3_cutout.webm")
    write_alpha(src, masks, fps, dest, keep_bg=bg)
    cost = usd(n)
    meter.add("sam3", (prompt or "box")[:80], 1, usd=cost)
    prog(0.98, "तैयार")
    return {"file": dest, "engine": engine, "note": note, "frames": n, "w": info["w"], "h": info["h"], "coverage": round(cover, 3),
            "usd": cost, "alpha": not bg}
