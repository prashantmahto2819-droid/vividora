"""Multicam: 2–4 cameras of the same talk / podcast / interview → one video that cuts to whoever is speaking.

  1. sync   every camera's sound is matched against camera 1 (cross-correlation) → how far each one is shifted
  2. who    each camera's own mic: the louder (relative to its own normal level) one is the speaker; short blips are
            ignored (min shot), and with a wide camera chosen it is used when nobody / everybody talks, and now and then
  3. cut    one ffmpeg pass: the chosen pieces of each camera, same size / fps, under one continuous sound track

Pure CPU (numpy + ffmpeg). sync() and plan() are separate so they can be tested and shown before rendering.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

SR = 4000            # sync / loudness analysis rate
SYNC_WINDOW = 180.0  # seconds of sound compared for sync
HOP = 0.25           # loudness step (s)
MAX_SECONDS = 1800   # 30 min


def probe(p: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration",
                        "-of", "json", str(p)], capture_output=True, text=True)
    d = json.loads(r.stdout or "{}")
    v = next((x for x in d.get("streams") or [] if x.get("codec_type") == "video"), {})
    try:
        a, b = (v.get("r_frame_rate") or "30/1").split("/")
        fps = float(a) / float(b or 1)
    except (ValueError, ZeroDivisionError):
        fps = 30.0
    return {"w": int(v.get("width") or 0), "h": int(v.get("height") or 0), "fps": fps if 5 <= fps <= 120 else 30.0,
            "audio": any(x.get("codec_type") == "audio" for x in d.get("streams") or []),
            "dur": float((d.get("format") or {}).get("duration") or 0)}


def pcm(p: Path, seconds: float | None = None) -> np.ndarray:
    args = ["ffmpeg", "-v", "error", "-i", str(p)] + (["-t", f"{seconds:.2f}"] if seconds else []) + \
           ["-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    raw = subprocess.run(args, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def offset(master: np.ndarray, other: np.ndarray) -> tuple[float, float]:
    """→ (d, confidence): `other` at time t + d shows what master shows at t (d < 0: other started later)."""
    a = master - master.mean()
    b = other - other.mean()
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    # whitened (PHAT) correlation: sharp peak even with different mics / rooms
    A, B = np.fft.rfft(a, n), np.fft.rfft(b, n)
    R = A * np.conj(B)
    R /= np.abs(R) + 1e-9
    cc = np.fft.irfft(R, n)
    k = int(np.argmax(cc))
    peak = cc[k]
    conf = float(peak / (np.std(cc) + 1e-9))
    lag = k if k < n // 2 else k - n        # master[t] ≈ other[t - lag]
    return -lag / SR, conf


def sync(videos: list[Path]) -> list[dict]:
    m = pcm(videos[0], SYNC_WINDOW)
    out = [{"offset": 0.0, "confidence": 99.0}]
    for v in videos[1:]:
        o = pcm(v, SYNC_WINDOW + 60)
        if len(o) < SR or len(m) < SR:
            raise ValueError("किसी camera में आवाज़ नहीं — sync के लिए सबमें आवाज़ चाहिए")
        d, c = offset(m, o)
        out.append({"offset": round(d, 3), "confidence": round(c, 1)})
    return out


def loudness(p: Path, d: float, t0: float, t1: float) -> np.ndarray:
    """RMS (dB) of camera audio in HOP steps over master time t0..t1 (this camera's time = master + d)."""
    a = pcm_range(p, t0 + d, t1 - t0)
    hop = int(HOP * SR)
    n = int((t1 - t0) / HOP)
    out = np.full(n, -90.0)
    for i in range(n):
        seg = a[i * hop:(i + 1) * hop]
        if len(seg):
            out[i] = 20 * np.log10(np.sqrt(np.mean(seg.astype(np.float64) ** 2)) + 1e-6)
    return out


def pcm_range(p: Path, start: float, seconds: float) -> np.ndarray:
    pad = max(0.0, -start)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, start):.3f}", "-t", f"{max(0.1, seconds - pad):.3f}", "-i", str(p),
                          "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout
    a = np.frombuffer(raw, np.float32)
    return np.concatenate([np.zeros(int(pad * SR), np.float32), a])


def plan(levels: list[np.ndarray], *, min_shot: float = 2.0, wide: int | None = None, wide_every: float = 0.0,
         margin_db: float = 4.0) -> list[tuple[float, float, int]]:
    """Per-camera loudness → [(start, end, camera)] on the common timeline (seconds from its start)."""
    n = min(len(x) for x in levels)
    L = np.stack([x[:n] for x in levels])
    # each mic relative to its own quiet level (room noise) → a mic with more gain doesn't win by itself
    talk = np.stack([x - np.percentile(x, 15) for x in L])
    smooth = np.stack([np.convolve(x, np.ones(4) / 4, mode="same") for x in talk])
    cams = list(range(len(levels)))
    speakers = [c for c in cams if c != wide] or cams
    order = np.argsort(-smooth[speakers], axis=0)
    best = np.array(speakers)[order[0]]
    second = smooth[speakers][order[1], np.arange(n)] if len(speakers) > 1 else np.full(n, -99.0)
    top = smooth[best, np.arange(n)]
    want = best.copy()
    if wide is not None:
        silent = top < 8                                  # nobody clearly above the room
        both = (top - second) < margin_db * 0.5           # two people at once
        want[silent | both] = wide
    # min shot: hold a camera at least min_shot; switch only when the new one keeps winning for 0.75 s
    step = int(round(min_shot / HOP))
    need = max(1, int(round(0.75 / HOP)))
    cur, since, cuts = int(want[0]), 0, [(0, int(want[0]))]
    run_cam, run_len = cur, 0
    for i in range(1, n):
        w = int(want[i])
        run_len = run_len + 1 if w == run_cam else 1
        run_cam = w
        if w != cur and i - since >= step and run_len >= need:
            cur, since = w, i - run_len + 1
            cuts.append((since, cur))
        elif wide is not None and wide_every > 0 and cur != wide and (i - since) * HOP >= wide_every and run_len < need:
            cur, since = wide, i
            cuts.append((since, cur))
    segs = []
    for j, (i0, c) in enumerate(cuts):
        i1 = cuts[j + 1][0] if j + 1 < len(cuts) else n
        if segs and segs[-1][2] == c:
            segs[-1] = (segs[-1][0], i1 * HOP, c)
        elif i1 > i0:
            segs.append((i0 * HOP, i1 * HOP, c))
    return segs


def render(videos: list[Path], work: Path, *, wide: int | None = None, min_shot: float = 2.0, wide_every: float = 0.0,
           audio_from: int | str = 0, size: str = "auto", on_progress=None) -> dict:
    prog = on_progress or (lambda f, m: None)
    if not 2 <= len(videos) <= 4:
        raise ValueError("2 से 4 camera चुनें")
    work.mkdir(parents=True, exist_ok=True)
    infos = [probe(v) for v in videos]
    if any(not i["w"] for i in infos):
        raise ValueError("कोई video पढ़ा नहीं गया")
    prog(0.05, "आवाज़ से cameras मिला रहे हैं (sync)")
    sy = sync(videos)
    weak = [i + 1 for i, s in enumerate(sy) if i and s["confidence"] < 6]
    # common part: master time t is inside every camera: 0 ≤ t + d_i ≤ dur_i
    t0 = max(0.0, *[-s["offset"] for s in sy])
    t1 = min(i["dur"] - s["offset"] for i, s in zip(infos, sy))
    t1 = min(t1, t0 + MAX_SECONDS)
    if t1 - t0 < 2:
        raise ValueError("cameras का साझा हिस्सा बहुत छोटा — क्या ये एक ही recording के हैं?")
    prog(0.2, "कौन बोल रहा है — सुन रहे हैं")
    levels = [loudness(v, s["offset"], t0, t1) for v, s in zip(videos, sy)]
    segs = plan(levels, min_shot=min_shot, wide=wide, wide_every=wide_every)
    if size == "auto":
        W, H = infos[0]["w"] & ~1, infos[0]["h"] & ~1
    else:
        W, H = {"1080p": (1920, 1080), "720p": (1280, 720), "vertical": (1080, 1920)}.get(size, (infos[0]["w"] & ~1, infos[0]["h"] & ~1))
    fps = infos[0]["fps"]
    prog(0.35, f"{len(segs)} shots जोड़ रहे हैं")
    fc, labels = [], []
    for j, (a, b, c) in enumerate(segs):
        s = t0 + a + sy[c]["offset"]
        fc.append(f"[{c}:v]trim=start={s:.3f}:duration={b - a:.3f},setpts=PTS-STARTPTS,fps={fps:.3f},"
                  f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},setsar=1,format=yuv420p[s{j}]")
        labels.append(f"[s{j}]")
    fc.append(f"{''.join(labels)}concat=n={len(labels)}:v=1:a=0[v]")
    total = t1 - t0
    if audio_from == "mix":
        parts = [f"[{i}:a]atrim=start={t0 + s['offset']:.3f}:duration={total:.3f},asetpts=PTS-STARTPTS,aresample=48000[a{i}]"
                 for i, (s, inf) in enumerate(zip(sy, infos)) if inf["audio"]]
        fc += parts + [f"{''.join(f'[a{i}]' for i, inf in enumerate(infos) if inf['audio'])}amix=inputs={len(parts)}:normalize=0,"
                       f"loudnorm=I=-16:TP=-1.5[a]"]
    else:
        k = int(audio_from) if str(audio_from).isdigit() and int(audio_from) < len(videos) else 0
        fc.append(f"[{k}:a]atrim=start={t0 + sy[k]['offset']:.3f}:duration={total:.3f},asetpts=PTS-STARTPTS,aresample=48000[a]")
    script = work / "mc.filter"
    script.write_text(";\n".join(fc), encoding="utf-8")
    out = work / "multicam.mp4"
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for v in videos:
        cmd += ["-i", str(v)]
    cmd += ["-filter_complex_script", str(script), "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode or not out.exists():
        raise RuntimeError("multicam video नहीं बना: " + r.stderr[-400:])
    prog(0.98, "तैयार")
    counts = {i: round(sum(b - a for a, b, c in segs if c == i), 1) for i in range(len(videos))}
    return {"file": out, "w": W, "h": H, "duration": round(total, 2), "shots": len(segs), "sync": sy, "weak_sync": weak,
            "seconds_per_camera": counts, "segments": [[round(a, 2), round(b, 2), c] for a, b, c in segs[:400]]}
