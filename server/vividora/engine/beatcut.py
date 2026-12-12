"""Auto beat-edit (CapCut-style "AutoCut") for many clips + one song.

music()   beats, downbeats (bar starts), loudness per beat, drops, and the best
          section of the song when it is longer than the reel
clip()    for every clip: where the good moments are (motion, sharpness, light,
          faces) and where the subject is in each moment (face → else motion/
          edge centroid) — used for auto-reframe to 9:16 / 1:1 / 16:9
plan()    cut lengths follow the song (loud part → ½–1 beat cuts, calm part →
          2–4 beats, always 0.4–2.2 s), each cut gets the best unused moment of
          some clip, an effect on strong beats (flash, zoom punch, shake, RGB
          split, blur-in, glitch) and zoom pulses on the beats inside it.
          Moments that were not used are kept as `alts`, so the creator can put
          any of them back. Every segment can be switched off / changed.
render()  the plan → one video: reframed clips, effects, colour grade, text
          lines on bar starts, the song under it.
"""

from __future__ import annotations

import os
import math
import random
import subprocess
from pathlib import Path

import numpy as np

from . import ffmpeg
from .montage import SR, HOP, _decode, onset_envelope, tempo

FX_STRONG = ["zoom_punch", "flash", "shake", "rgb", "glitch", "blur_punch", "strobe", "bounce", "invert_flash", "vhs", "pixel_in"]
FX_SOFT = ["zoom_punch", "blur_in", "flash", "hue_pop", "gold_flash", "slide_left", "slide_up", "tilt_in"]
FX_REVEAL = ["bw_reveal", "spot_reveal"]          # how the very first cut can open
FX_ALL = ["cut", "zoom_punch", "flash", "shake", "rgb", "glitch", "blur_in", "zoom_in", "zoom_out", "white_fade", "black_fade",
          "bw_reveal", "spot_reveal", "slide_left", "slide_up", "tilt_in", "bounce", "blur_punch", "pixel_in", "strobe",
          "hue_pop", "invert_flash", "gold_flash", "vhs"]
FX_LABELS = {"cut": "सीधा cut", "zoom_punch": "Zoom punch", "flash": "Flash", "shake": "Shake", "rgb": "RGB split",
             "glitch": "Glitch", "blur_in": "Blur in", "zoom_in": "धीरे zoom in", "zoom_out": "धीरे zoom out",
             "white_fade": "White fade", "black_fade": "Black fade",
             "bw_reveal": "B&W से रंग (reveal)", "spot_reveal": "Spotlight reveal", "slide_left": "Slide (बाएँ से)", "slide_up": "Slide (नीचे से)",
             "tilt_in": "Tilt in", "bounce": "Bounce", "blur_punch": "Blur punch", "pixel_in": "Pixel in", "strobe": "Strobe",
             "hue_pop": "Colour pop", "invert_flash": "Negative flash", "gold_flash": "Gold flash", "vhs": "VHS"}


# ------------------------------------------------------------------ music
ANALYSIS_CAP = 240.0   # seconds of the song that are analysed (beats past this follow the grid)


def music(path: Path, max_seconds: float = 30.0) -> dict:
    y = _decode(path, ANALYSIS_CAP)
    dur = len(y) / SR
    if dur < 2.0:
        raise ValueError("song में आवाज़ नहीं मिली (या 2 s से छोटा है)")
    try:
        full = float(ffmpeg.probe(path).get("duration") or dur)
    except Exception:  # noqa: BLE001
        full = dur
    env = onset_envelope(y)
    bpm = tempo(env)
    fps = SR / HOP
    period = 60 / bpm
    step = period * fps
    best, phase = -1.0, 0.0
    for ph in np.linspace(0, step, 24, endpoint=False):
        idx = np.arange(ph, len(env), step).astype(int)
        s = float(env[idx].sum()) if len(idx) else 0.0
        if s > best:
            best, phase = s, ph
    beats = np.arange(phase / fps, max(min(full, dur + 600) - 0.05, 0), period)   # the grid continues past the analysed part
    if len(beats) < 4:
        beats = np.arange(0, max(dur, 4), 0.5)
    # strength (onset at the beat) and loudness (RMS of the beat)
    strength, energy = [], []
    for i, b in enumerate(beats):
        k = int(b * fps)
        strength.append(float(env[max(0, k - 2):k + 3].max()) if k < len(env) else 0.0)
        a, z = int(b * SR), int((beats[i + 1] if i + 1 < len(beats) else b + period) * SR)
        seg = y[a:z]
        energy.append(float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0)
    energy = np.array(energy)
    if energy.max() > 0:
        lo, hi = np.percentile(energy, 10), np.percentile(energy, 95)
        energy = np.clip((energy - lo) / ((hi - lo) or 1), 0, 1)
    strength = np.array(strength)
    # bar starts: the 4-beat phase with the strongest beats
    bar0 = int(np.argmax([strength[p::4].sum() for p in range(4)])) if len(strength) >= 8 else 0
    # drops: loudness jumps well above the last two bars
    drops = []
    for i in range(8, len(energy)):
        if energy[i] - energy[i - 8:i].mean() > 0.35 and energy[i] > 0.6 and (not drops or i - drops[-1] > 8):
            drops.append(i)
    # best section: loudest window of max_seconds, starting on a bar
    n = len(beats)
    win = max(1, int(round(max_seconds / period)))
    start_i = 0
    if beats[-1] > max_seconds + 2 and n > win:
        best_v = -1.0
        for i in range(bar0, n - win, 4):
            v = float(energy[i:i + win].mean()) + (0.15 if any(i <= d < i + win // 3 for d in drops) else 0)
            if v > best_v:
                best_v, start_i = v, i
    return {"bpm": round(bpm, 1), "period": period, "duration": round(full, 2), "analysed": round(dur, 2), "beats": [round(float(b), 3) for b in beats],
            "strength": [round(float(s), 3) for s in strength], "energy": [round(float(e), 3) for e in energy],
            "bar0": bar0, "drops": drops, "start_i": start_i}


# ------------------------------------------------------------------ clips
def _detector():
    try:
        import cv2
    except ImportError:
        return None, None
    if not hasattr(cv2, "CascadeClassifier"):
        return cv2, None
    p = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    return cv2, (cv2.CascadeClassifier(str(p)) if p.exists() else None)


def _focus(frame: np.ndarray, prev: np.ndarray | None, det) -> tuple[float, float, bool]:
    h, w = frame.shape
    if det is not None:
        faces = det.detectMultiScale(frame, scaleFactor=1.15, minNeighbors=4, minSize=(max(14, w // 20),) * 2)
        if len(faces):
            x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
            return (x + fw / 2) / w, (y + fh * 0.6) / h, True   # a bit below the face centre keeps head-room
    if prev is not None:
        m = np.abs(frame.astype(np.int16) - prev.astype(np.int16)).astype(np.float32)
    else:  # edges: where the detail is
        f = frame.astype(np.float32)
        m = np.abs(np.diff(f, axis=0, prepend=f[:1])) + np.abs(np.diff(f, axis=1, prepend=f[:, :1]))
    m[m < np.percentile(m, 80)] = 0
    tot = float(m.sum())
    if tot <= 0:
        return 0.5, 0.5, False
    ys, xs = np.indices(m.shape)
    cx, cy = float((m * xs).sum() / tot / w), float((m * ys).sum() / tot / h)
    # pull toward centre — saliency guesses are less certain than faces
    return 0.5 + (cx - 0.5) * 0.7, 0.5 + (cy - 0.5) * 0.7, False


def clip(path: Path, kind: str = "video", fps: float = 4.0, max_seconds: float = 300) -> dict:
    info = ffmpeg.probe(path)
    w, h = int(info.get("width") or 1080), int(info.get("height") or 1920)
    dur = float(info.get("duration") or 0) if kind == "video" else 0.0
    sw = 256
    sh = max(2, int(round(h * sw / max(w, 1) / 2)) * 2)
    cv2, det = _detector()
    if kind == "image" or dur <= 0:
        out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-frames:v", "1", "-vf", f"scale={sw}:{sh}",
                              "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True).stdout
        fr = np.frombuffer(out[:sw * sh], dtype=np.uint8).reshape(sh, sw) if len(out) >= sw * sh else np.zeros((sh, sw), np.uint8)
        fx, fy, face = _focus(fr, None, det)
        return {"kind": "image", "duration": 0, "w": w, "h": h, "t": [0.0], "score": [0.6], "motion": [0.0],
                "fx": [round(fx, 3)], "fy": [round(fy, 3)], "face": [face]}
    cmd = ["ffmpeg", "-v", "error", "-t", f"{min(dur, max_seconds):.2f}", "-i", str(path), "-vf", f"fps={fps},scale={sw}:{sh}",
           "-pix_fmt", "gray", "-f", "rawvideo", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    ffmpeg.track(proc)
    ts, mot, sharp, bright, fxs, fys, faces, thumbs = [], [], [], [], [], [], [], []
    prev = None
    n = 0
    assert proc.stdout is not None
    try:
        while True:
            ffmpeg.check_cancel()
            buf = proc.stdout.read(sw * sh)
            if len(buf) < sw * sh:
                break
            fr = np.frombuffer(buf, dtype=np.uint8).reshape(sh, sw)
            f = fr.astype(np.float32)
            ts.append(n / fps)
            thumbs.append(_thumb(f))
            mot.append(float(np.abs(f - prev.astype(np.float32)).mean() / 255) if prev is not None else 0.0)
            lap = f[1:-1, 1:-1] * 4 - f[:-2, 1:-1] - f[2:, 1:-1] - f[1:-1, :-2] - f[1:-1, 2:]
            sharp.append(float(lap.var()))
            bright.append(float(f.mean() / 255))
            # faces every 2nd sample (cheap enough at 256 px)
            if n % 2 == 0 or not fxs:
                fx, fy, face = _focus(fr, prev, det)
            else:
                fx, fy, face = fxs[-1], fys[-1], faces[-1]
            fxs.append(round(fx, 3)); fys.append(round(fy, 3)); faces.append(face)
            prev = fr
            n += 1
    finally:
        proc.stdout.close()
        proc.wait()
        ffmpeg.untrack(proc)
    if not ts:
        return {"kind": "video", "duration": dur, "w": w, "h": h, "t": [0.0], "score": [0.3], "motion": [0.0], "fx": [.5], "fy": [.5], "face": [False]}
    m = np.array(mot)
    if len(m) > 1:
        m[0] = m[1]
    # shot changes inside the clip (a big jump between two samples): a cut window should not straddle one
    med = float(np.median(m)) if len(m) else 0.0
    cuts = [round(ts[i], 2) for i in range(1, len(m)) if m[i] > max(0.16, 5 * med) and m[i] >= m[max(0, i - 1)] and m[i] >= m[min(len(m) - 1, i + 1)]]
    s = np.array(sharp)
    b = np.array(bright)
    mn = m / (np.percentile(m, 90) or 1)
    sn = s / (np.percentile(s, 90) or 1)
    shake = (m > max(0.12, float(np.percentile(m, 97)))) & (sn < 0.5)       # whip / blur from camera shake
    score = 0.4 * np.clip(mn, 0, 1.3) + 0.4 * np.clip(sn, 0, 1.2) + 0.25 * np.array(faces, float)
    score -= 0.5 * ((b < 0.1) | (b > 0.96)) + 0.4 * shake
    # the first/last half-second of phone clips is usually the hand on the button
    edge = int(fps * 0.5)
    score[:edge] -= 0.25
    if len(score) > edge:
        score[-edge:] -= 0.25
    # the clip's own sound: a laugh, a cheer, a bike revving — louder moments are better moments
    aud = _audio_energy(path, fps, len(ts), min(dur, max_seconds))
    score += 0.2 * aud
    return {"kind": "video", "duration": round(dur, 2), "w": w, "h": h, "t": [round(x, 2) for x in ts],
            "score": [round(float(x), 3) for x in score], "motion": [round(float(x), 4) for x in mn],
            "fx": fxs, "fy": fys, "face": faces, "audio": [round(float(x), 3) for x in aud], "cuts": cuts,
            "thumbs": [t.tolist() for t in thumbs]}


def _thumb(f: np.ndarray) -> np.ndarray:
    """6×6 average-pooled grey thumbnail of a 256-px frame — enough to tell two moments apart."""
    h, w = f.shape
    th = np.zeros(36, np.uint8)
    for j in range(6):
        for i in range(6):
            th[j * 6 + i] = int(f[j * h // 6:(j + 1) * h // 6, i * w // 6:(i + 1) * w // 6].mean())
    return th


def _audio_energy(path: Path, fps: float, n: int, seconds: float) -> np.ndarray:
    """RMS loudness of the clip's own audio per analysis sample, 0..1 (zeros when silent / no audio)."""
    if n <= 0:
        return np.zeros(max(n, 0))
    try:
        y = _decode(path, seconds + 0.5)
    except Exception:  # noqa: BLE001
        return np.zeros(n)
    if len(y) < SR * 0.2:
        return np.zeros(n)
    win = int(SR / fps)
    e = np.array([float(np.sqrt(np.mean(y[i * win:(i + 1) * win] ** 2))) if i * win < len(y) else 0.0 for i in range(n)])
    hi = float(np.percentile(e, 95)) if e.max() > 0 else 0.0
    if hi <= 0.01:   # effectively silent
        return np.zeros(n)
    return np.clip(e / hi, 0, 1)


def _sim(a, b) -> float:
    """0 = same picture, 1 = very different (mean abs grey difference / 255)."""
    if a is None or b is None:
        return 1.0
    return float(np.abs(np.asarray(a, np.int16) - np.asarray(b, np.int16)).mean() / 255)


def _thumb_at(c: dict, a: float):
    th = c.get("thumbs") or []
    if not th:
        return None
    t = c["t"]
    step = t[1] - t[0] if len(t) > 1 else 0.25
    return th[min(len(th) - 1, int(a / step))]


def _window(c: dict, a: float, d: float) -> tuple[float, float, float, float, bool]:
    """mean score, mean motion, focus x, focus y, has face for [a, a+d]."""
    t = c["t"]
    if c["kind"] == "image" or len(t) == 1:
        return c["score"][0], 0.0, c["fx"][0], c["fy"][0], bool(c["face"][0])
    step = t[1] - t[0] if len(t) > 1 else 0.25
    i0, i1 = int(a / step), max(int(a / step) + 1, int(math.ceil((a + d) / step)))
    sc = c["score"][i0:i1] or [0.0]
    mo = c["motion"][i0:i1] or [0.0]
    fx = c["fx"][i0:i1] or [.5]
    fy = c["fy"][i0:i1] or [.5]
    fc = c["face"][i0:i1] or [False]
    score = float(np.mean(sc))
    if any(a + 0.15 < k < a + d - 0.15 for k in c.get("cuts") or []):
        score -= 0.35  # this window would show the end of one shot and the start of another
    return score, float(np.mean(mo)), float(np.median(fx)), float(np.median(fy)), any(fc)


# ------------------------------------------------------------------ plan
def plan(mu: dict, clips: list[dict], *, max_seconds: float = 30, pace: str = "auto", effects: str = "auto",
         min_cut: float = 0.4, max_cut: float = 2.2, slowmo: bool = True, seed: int = 7,
         fx_strong: list[str] | None = None, fx_soft: list[str] | None = None, speed_ramp: bool = True,
         pins: list[str] | None = None, intro: bool = False, outro: bool = False) -> dict:
    """clips: [{id, ...clip() result}]. fx_strong/fx_soft: the theme's effect pools; pins: clips that must appear;
    intro/outro: hold the first/last cut for a whole bar (title / CTA go there)."""
    rnd = random.Random(seed)
    beats, energy, strength = mu["beats"], mu["energy"], mu["strength"]
    period = mu["period"]
    n = len(beats)
    full = max_seconds <= 0 or max_seconds >= float(mu.get("duration") or 0) - 1
    if full:
        max_seconds = max(4.0, float(mu.get("duration") or beats[-1]) - 0.3)
    start_i = 0 if full else mu.get("start_i", 0)
    t0 = beats[start_i]
    limit = t0 + max_seconds
    drops = set(mu.get("drops") or [])
    bar0 = mu.get("bar0", 0)
    strong_pool = [f for f in (fx_strong or []) if f in FX_ALL and f not in FX_REVEAL] or FX_STRONG
    soft_pool = [f for f in (fx_soft or []) if f in FX_ALL and f not in FX_REVEAL] or FX_SOFT
    min_cut, max_cut = max(0.2, float(min_cut)), max(0.5, float(max_cut))
    bar = 4 * period
    # 1) cut points on the beat grid
    cuts: list[tuple[float, float, int, float]] = []   # (a, b, beat index, energy)
    i = start_i
    while i < n - 1 and beats[i] < limit - min_cut:
        e = energy[i]
        if pace == "fast":
            nb = 1 if e > 0.3 else 2
        elif pace == "slow":
            nb = 2 if e > 0.7 else 4
        elif pace == "medium":
            nb = 1 if e > 0.75 else 2
        else:
            nb = 1 if e > 0.66 else 2 if e > 0.33 else 4
        # stay inside min_cut–max_cut
        while nb > 1 and nb * period > max_cut:
            nb //= 2
        while nb * period < min_cut and nb < 8:
            nb *= 2
        # land long cuts on bar starts
        if nb >= 2 and (i - bar0) % 2:
            nb = 1 if period >= min_cut else 2
        # never jump over a drop or a beat that is clearly louder than this one — the cut must land ON it
        while nb > 1 and any((i + x) in drops or energy[min(n - 1, i + x)] > max(0.6, e + 0.4) for x in range(1, nb)) \
                and (nb // 2) * period >= min_cut:
            nb //= 2
        # intro: the first cut holds for a bar (title); outro: the last one too
        if intro and not cuts:
            nb = max(nb, min(4, max(2, int(round(min(2.6, bar) / period)))))
        j = min(n - 1, i + nb)
        a, b = beats[i], beats[j]
        if b > limit:
            b = limit
            if b - a < min_cut:
                break
        # stutter on a drop: two half-beat cuts of the same moment
        if i in drops and effects != "none" and period / 2 >= 0.22 and nb == 1 and not (intro and not cuts):
            cuts.append((a, a + period / 2, i, e))
            cuts.append((a + period / 2, b, i, e))
        else:
            cuts.append((a, b, i, e))
        i = j
    if not cuts:
        raise ValueError("music बहुत छोटा है")
    if outro and len(cuts) > 2:
        # merge the tail into one bar-long closing cut
        want = min(2.6, bar)
        acc, k = 0.0, len(cuts)
        while k > 1 and acc < want:
            k -= 1
            acc += cuts[k][1] - cuts[k][0]
        a0 = cuts[k][0]
        cuts = cuts[:k] + [(a0, cuts[-1][1], cuts[k][2], cuts[k][3])]
    # 2) best unused moment for each cut
    used: dict[str, list[tuple[float, float]]] = {c["id"]: [] for c in clips}
    count: dict[str, int] = {c["id"]: 0 for c in clips}
    segs = []
    last = None
    prev_window = None
    recent_thumbs: list = []
    few = len(clips) <= 3
    for k, (a, b, bi, e) in enumerate(cuts):
        d = b - a
        stutter_repeat = k > 0 and cuts[k - 1][2] == bi and prev_window is not None and not (outro and k == len(cuts) - 1)
        next_drop = speed_ramp and k + 1 < len(cuts) and cuts[k + 1][2] in drops and d >= 0.6 and effects != "none"
        is_intro, is_outro = intro and k == 0, outro and k == len(cuts) - 1
        best = None
        for c in clips:
            cid = c["id"]
            if c["kind"] == "image":
                sc = c["score"][0] - 0.2 * count[cid] - (0.6 if cid == last else 0)
                cand = [(sc, 0.0, 1.0)]
            else:
                if next_drop and c["duration"] > d + 0.5:
                    speed = 0.75   # speed ramp: normal → slow-mo into the drop (needs ~¾ of the cut as footage)
                elif slowmo and e < 0.3 and pace != "fast" and c["duration"] > d * 0.6 + 1:
                    speed = 0.5
                elif is_intro and c["duration"] > d * 0.5 + 0.5:
                    speed = 0.5
                else:
                    speed = 1.0
                need = d * speed
                if c["duration"] < need + 0.1:
                    continue
                cand = []
                st = 0.0
                while st + need <= c["duration"] - 0.05:
                    if not any(st < y and st + need > x for x, y in used[cid]):
                        sc, mo, *_ = _window(c, st, need)
                        sc += (0.25 * min(mo, 1.5) if e > 0.6 else -0.1 * max(0, mo - 1))   # loud → movement
                        sc -= (0.08 if few else 0.14) * count[cid] + (0.6 if cid == last and len(clips) > 1 else 0)
                        # near-duplicate of something just used (same framing / same moment in another take)
                        th = _thumb_at(c, st)
                        if th is not None and recent_thumbs:
                            dup = min(_sim(th, r) for r in recent_thumbs)
                            if dup < 0.045:
                                sc -= 0.7
                            elif dup < 0.09:
                                sc -= 0.25
                        if is_intro or is_outro:
                            sc += 0.3 * float(any(c["face"][max(0, int(st * 4)):int(st * 4) + 4] or [False])) if c.get("face") else 0
                        cand.append((sc, st, speed))
                    st += 0.25
            for sc, st, speed in cand:
                if best is None or sc > best[0]:
                    best = (sc, cid, st, speed)
        if best is None:   # every moment used — allow re-use
            c = max(clips, key=lambda c: c.get("duration", 0))
            best = (0.0, c["id"], rnd.uniform(0, max(0, c["duration"] - d)) if c["kind"] != "image" else 0.0, 1.0)
        sc, cid, st, speed = best
        if stutter_repeat:
            cid, st, speed = prev_window
        c = next(x for x in clips if x["id"] == cid)
        _, _, fx, fy, face = _window(c, st, d * speed)
        if not stutter_repeat:
            used[cid].append((st, st + d * speed))
            count[cid] += 1
            th = _thumb_at(c, st)
            if th is not None:
                recent_thumbs = (recent_thumbs + [th])[-4:]
        prev_window = (cid, st, speed)
        last = cid
        # effect at the start of this cut
        if is_intro or k == 0:
            fxn = "zoom_in" if (is_intro or c["kind"] == "image") else "zoom_out"
            # the opening: black & white → colour, a spotlight, or the classic push-in. A theme opts in by listing a reveal.
            themed = fx_strong is not None or fx_soft is not None
            reveals = [f for f in FX_REVEAL if not themed or f in (fx_strong or []) + (fx_soft or [])]
            if is_intro and reveals and effects in ("medium", "strong", "auto") and d >= 1.0:
                fxn = rnd.choice(reveals + ([] if themed else ["zoom_in"]))
        elif is_outro:
            fxn = "zoom_out"
        elif effects == "none":
            fxn = "cut"
        elif bi in drops or (strength[bi] > 0.75 and e > 0.6):
            fxn = rnd.choice(strong_pool if effects != "subtle" else soft_pool)
        elif (bi - bar0) % 4 == 0 and e > 0.35:
            fxn = rnd.choice(soft_pool if effects != "strong" else strong_pool)
        elif c["kind"] == "image":
            fxn = rnd.choice(["zoom_in", "zoom_out"])
        else:
            fxn = "cut"
        pulses = [round(beats[x] - a, 3) for x in range(bi + 1, n) if a < beats[x] < b - 0.08] if effects != "none" and e > 0.45 and not (is_intro or is_outro) else []
        seg = {"i": k, "clip": cid, "src_in": round(st, 2), "dur": round(d, 3), "speed": speed, "fx": fxn,
               "pulse": pulses, "focus": [round(fx, 3), round(fy, 3)], "face": face, "score": round(sc, 2),
               "energy": round(e, 2), "keep": True, "kind": c["kind"], "beat": bi - start_i}
        if speed == 0.75 and next_drop:
            seg["ramp"] = True
        if is_intro:
            seg["intro"] = True
        if is_outro:
            seg["outro"] = True
        segs.append(seg)
    # 2b) pinned clips ("ज़रूरी") that never got picked take the weakest ordinary cut
    for pid in (pins or []):
        c = next((x for x in clips if x["id"] == pid), None)
        if not c or count.get(pid):
            continue
        victims = [s for s in segs if not s.get("intro") and not s.get("outro") and s["clip"] != pid and s["kind"] == "video"]
        if not victims:
            continue
        v = min(victims, key=lambda s: s["score"])
        d = v["dur"]
        if c["kind"] == "image":
            v.update(clip=pid, src_in=0.0, speed=1.0, kind="image", focus=[c["fx"][0], c["fy"][0]], face=bool(c["face"][0]), pinned=True)
        elif c["duration"] >= d + 0.1:
            bestw = max(((_window(c, st, d)[0], st) for st in np.arange(0, c["duration"] - d, 0.25)), default=(0, 0.0))
            _, _, fx, fy, face = _window(c, bestw[1], d)
            v.update(clip=pid, src_in=round(float(bestw[1]), 2), speed=1.0, kind="video", focus=[round(fx, 3), round(fy, 3)], face=face,
                     score=round(float(bestw[0]), 2), pinned=True)
            v.pop("ramp", None)
        count[pid] = 1
    # highlights = best quarter of the chosen moments
    if segs:
        thr = float(np.percentile([s["score"] for s in segs], 75))
        for s in segs:
            s["highlight"] = s["score"] >= thr
    # 3) good moments that were not used → alts (put back by the creator)
    alts = []
    for c in clips:
        if c["kind"] == "image":
            continue
        cands = []
        st = 0.0
        while st + 1.0 <= c["duration"]:
            if not any(st < y and st + 1.0 > x for x, y in used[c["id"]]):
                sc, _, fx, fy, face = _window(c, st, 1.0)
                cands.append((sc, st, fx, fy, face))
            st += 0.5
        cands.sort(reverse=True)
        took: list[float] = []
        for sc, st, fx, fy, face in cands:
            if all(abs(st - x) >= 1.0 for x in took):
                took.append(st)
                alts.append({"clip": c["id"], "src_in": round(st, 2), "score": round(sc, 2), "focus": [round(fx, 3), round(fy, 3)], "face": face})
            if len(took) >= 4:
                break
    alts.sort(key=lambda x: -x["score"])
    span = max_seconds + 1
    return {"bpm": mu["bpm"], "period": round(period, 4), "music_start": round(t0, 3), "segments": segs, "alts": alts[:40],
            "beats": [round(b - t0, 3) for b in beats[start_i:] if b - t0 <= span],
            "beat_strength": [round(float(strength[x]), 3) for x in range(start_i, n) if beats[x] - t0 <= span],
            "beat_energy": [round(float(energy[x]), 3) for x in range(start_i, n) if beats[x] - t0 <= span],
            "drops": [round(beats[x] - t0, 3) for x in sorted(drops) if start_i <= x < n and beats[x] - t0 <= span],
            "bars": [round(beats[x] - t0, 3) for x in range(start_i, n) if (x - bar0) % 4 == 0 and beats[x] - t0 <= span],
            "total": round(sum(s["dur"] for s in segs), 3), "full": full}


# ------------------------------------------------------------------ render
def _reframe(W: int, H: int, fx: float, fy: float, mode: str, src_w: int, src_h: int, margin: float = 1.0, n: int = 0) -> str:
    """Scale/crop one clip to W×H keeping the subject in frame."""
    if mode == "fit" and abs(src_w / max(src_h, 1) - W / H) > 0.15:
        return (f"split[bg{n}][fg{n}];[bg{n}]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=24:2,eq=brightness=-0.08[bgb{n}];"
                f"[fg{n}]scale={W}:{H}:force_original_aspect_ratio=decrease[fgs{n}];[bgb{n}][fgs{n}]overlay=(W-w)/2:(H-h)/2")
    MW, MH = int(W * margin) // 2 * 2, int(H * margin) // 2 * 2
    if mode == "center":
        fx, fy = 0.5, 0.5
    return (f"scale={MW}:{MH}:force_original_aspect_ratio=increase,"
            f"crop={MW}:{MH}:x='min(max(0\\,{fx:.3f}*iw-{MW}/2)\\,iw-{MW})':y='min(max(0\\,{fy:.3f}*ih-{MH}/2)\\,ih-{MH})'")


_FILTERS: set[str] = set()


def _has_filter(name: str) -> bool:
    """Is this filter in the installed ffmpeg? (asked once; newer effects fall back to an older one when it is missing)"""
    if not _FILTERS:
        import subprocess
        try:
            out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True, timeout=30).stdout
            _FILTERS.update(line.split()[1] for line in out.splitlines() if len(line.split()) > 2)
        except (OSError, subprocess.SubprocessError):
            pass
        _FILTERS.add("")
    return name in _FILTERS


def _fx_chain(s: dict, W: int, H: int, fps: int) -> str:
    """Effect + beat pulses for one segment (input already W×H, or W*1.1 for shake)."""
    d = s["dur"]
    fx = s.get("fx") or "cut"
    z = "1"
    if fx == "zoom_punch":
        z = "1+0.22*max(0\\,1-in_time/0.28)"
    elif fx == "zoom_in":
        z = f"1+0.10*in_time/{d:.3f}"
    elif fx == "zoom_out":
        z = f"1.12-0.12*in_time/{d:.3f}"
    elif fx == "bounce":
        z = "1+0.14*exp(-7*in_time)*abs(cos(20*in_time))*lt(in_time\\,0.6)"
    elif fx in ("blur_punch", "tilt_in"):
        z = "1+0.16*max(0\\,1-in_time/0.25)"
    pul = s.get("pulse") or []
    if pul:
        z += "+" + "+".join(f"0.05*exp(-pow((in_time-{p:.3f})/0.07\\,2))" for p in pul[:8])
    out = []
    if fx == "shake":
        out.append(f"crop={W}:{H}:x='(iw-ow)/2+if(lt(t\\,0.35)\\,{W * 0.018:.0f}*sin(t*95)\\,0)':y='(ih-oh)/2+if(lt(t\\,0.35)\\,{H * 0.012:.0f}*cos(t*80)\\,0)'")
    if fx == "tilt_in":      # a small rotation that settles; the zoom above hides the corners
        out.append("rotate=a='0.10*max(0\\,1-t/0.25)':c=black:ow=iw:oh=ih")
    if z != "1":
        out.append(f"zoompan=z='{z}':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={fps}")
    if fx == "flash":
        out.append("fade=t=in:st=0:d=0.16:color=white")
    elif fx == "white_fade":
        out.append("fade=t=in:st=0:d=0.3:color=white")
    elif fx == "black_fade":
        out.append("fade=t=in:st=0:d=0.3:color=black")
    elif fx == "rgb":
        out.append(f"rgbashift=rh=-{W // 70}:bh={W // 70}:enable='lt(t\\,0.18)'")
    elif fx == "glitch":
        out.append(f"rgbashift=rh={W // 50}:gv=-{H // 120}:bh=-{W // 50}:enable='lt(t\\,0.14)',noise=alls=45:allf=t:enable='lt(t\\,0.14)'")
    elif fx == "blur_in":
        out.append("gblur=sigma=22:steps=2:enable='lt(t\\,0.12)'")
    elif fx == "blur_punch":
        out.append("gblur=sigma=30:steps=2:enable='lt(t\\,0.07)',gblur=sigma=12:steps=1:enable='between(t\\,0.07\\,0.16)'")
    elif fx == "pixel_in":
        out.append("pixelize=w=48:h=48:enable='lt(t\\,0.08)',pixelize=w=20:h=20:enable='between(t\\,0.08\\,0.16)'"
                   if _has_filter("pixelize") else "gblur=sigma=22:steps=2:enable='lt(t\\,0.12)'")
    elif fx == "bw_reveal":
        out.append("hue=s='min(1\\,t/0.45)'")
    elif fx == "spot_reveal":
        out.append("vignette=a='max(0.001\\,1.5*max(0\\,1-t/0.45))':eval=frame")
    elif fx == "hue_pop":
        out.append("hue=h='140*max(0\\,1-t/0.3)'")
    elif fx == "invert_flash":
        out.append("negate=enable='lt(t\\,0.07)'")
    elif fx == "strobe":
        out.append("eq=brightness='0.22*lt(mod(t\\,0.1)\\,0.05)*lt(t\\,0.4)':eval=frame")
    elif fx == "gold_flash":
        out.append("fade=t=in:st=0:d=0.22:color=0xFFC46B")
    elif fx == "vhs":
        out.append(f"rgbashift=rh={max(2, W // 180)}:bh=-{max(2, W // 180)}:enable='lt(t\\,0.35)',noise=alls=22:allf=t:enable='lt(t\\,0.35)',"
                   "eq=saturation=1.25:enable='lt(t\\,0.35)'")
    elif fx in ("slide_left", "slide_up"):     # the cut slides in over black
        pos = "x='-W*max(0\\,1-t/0.22)':y=0" if fx == "slide_left" else "x=0:y='H*max(0\\,1-t/0.22)'"
        out.append(f"split[sla][slb];[sla]drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill[slk];[slk][slb]overlay={pos}")
    return ",".join(out)


def _grade(look: str | None, mean_energy: float) -> str:
    from .catalog import GRADE_PRESETS, grade_filter
    from .effects import LOOKS
    look, _, feel = str(look or "").partition("@")      # "grade:teal_orange@light_vivid" — the colour feel rides along
    if feel:
        from .themes import colour_feel
        if look in ("", "none"):
            return grade_filter(colour_feel({}, feel))
        if look == "auto":
            look = "grade:" + ("punchy" if mean_energy > 0.55 else "teal_orange" if mean_energy > 0.35 else "warm_film")
        if look.startswith("grade:") and look[6:] in GRADE_PRESETS:
            return grade_filter(colour_feel({k: v for k, v in GRADE_PRESETS[look[6:]].items() if k not in ("label", "cat")}, feel))
    if not look or look == "none":
        return ""
    if look == "auto":
        look = "grade:" + ("punchy" if mean_energy > 0.55 else "teal_orange" if mean_energy > 0.35 else "warm_film")
    if look.startswith("grade:") and look[6:] in GRADE_PRESETS:
        return grade_filter({k: v for k, v in GRADE_PRESETS[look[6:]].items() if k not in ("label", "cat")})
    return LOOKS.get(look, LOOKS["none"])["filter"]


def render(*, pl: dict, clips: dict[str, dict], music_path: Path, out_dir: Path, name: str, preset: dict,
           texts: list[str] | None = None, look: str = "auto", reframe: str = "smart", font: str = "Poppins",
           text_color: str = "#FFFFFF", text_size: float = 0.07, watermark: Path | None = None,
           fonts_dir: Path | None = None, encoder_preset: str | None = None, on_progress=None,
           text_style: dict | None = None, text_mode: str = "bars", intro_text: str = "", outro_text: str = "",
           text_pos: tuple[float, float] | None = None, title_pos: tuple[float, float] | None = None, text_user: tuple[str, ...] = (),
           beat_only: bool = False, keep_clip_audio: bool = False) -> dict:
    """clips: id → {path, kind, w, h}. text_style: a textfx style (font/color/outline/box…) — the theme's text look;
    text_mode: "bars" (one line per bar) or "beats" (one word on every strong-beat cut); intro_text / outro_text sit on
    the intro / outro cuts of the plan."""
    from .captions import _esc, _t, ass_color
    segs = [s for s in pl["segments"] if s.get("keep", True) and s.get("clip") in clips]
    if not segs:
        raise ValueError("कोई segment चालू नहीं है")
    out_dir.mkdir(parents=True, exist_ok=True)
    work = out_dir / f".{name}"
    work.mkdir(exist_ok=True)
    W, H = int(preset["width"]), int(preset["height"])
    fps = 30
    total = sum(float(s["dur"]) for s in segs)
    # Stage 1 — every segment is rendered on its own (a few at a time) into a small intermediate file at the output
    # size. One ffmpeg with 60 4K inputs opened at once used 16 GB and one core; this keeps memory at a few hundred MB
    # per decoder and uses all cores.
    import concurrent.futures as _cf
    seg_files: list[Path] = [work / f"seg{n:03d}.mp4" for n in range(len(segs))]
    done_segs = [0]

    sdr = {cid: ffmpeg.hdr_to_sdr(c["path"]) for cid, c in clips.items() if c.get("kind") != "image"}

    def _one(n: int) -> None:
        s = segs[n]
        c = clips[s["clip"]]
        d = float(s["dur"])
        speed = float(s.get("speed") or 1)
        fx, fy = (s.get("focus") or [.5, .5])[:2]
        margin = 1.1 if s.get("fx") == "shake" else 1.0
        if c["kind"] == "image":
            inp = ["-loop", "1", "-framerate", str(fps), "-t", f"{d + 0.1:.3f}", "-i", str(ffmpeg.still(c["path"]))]
            pre = f"[0:v]fps={fps},"
        else:
            src = d * speed
            inp = ["-ss", f"{float(s['src_in']):.3f}", "-t", f"{src + 0.25:.3f}", "-i", str(c["path"])]
            if s.get("ramp") and speed < 1:
                # speed ramp into the drop: normal speed at the start, half speed by the end (out = t + t²/2d)
                pre = f"[0:v]setpts='(PTS-STARTPTS)+pow(T-STARTT\\,2)/{2 * d:.4f}/TB',fps={fps},"
            else:
                pre = f"[0:v]setpts=(PTS-STARTPTS)/{speed},fps={fps},"
        rf = _reframe(W, H, fx, fy, "smart" if margin != 1.0 and reframe == "fit" else reframe,
                      int(c.get("w") or W), int(c.get("h") or H), margin, 0)
        fxc = _fx_chain(s, W, H, fps)
        if s.get("outro"):
            fxc = (fxc + "," if fxc else "") + "eq=brightness=-0.22:saturation=0.85"
        # every piece identical for the join (see ffmpeg.UNIFORM_VF); HDR phone video is converted to SDR first
        tm = "" if c["kind"] == "image" else sdr.get(s["clip"], "")

        def _graph(tonemap: str) -> str:
            return (f"{pre}{rf}[r0];[r0]{tonemap + ',' if tonemap else ''}{fxc + ',' if fxc else ''}scale={W}:{H},"
                    f"trim=duration={d:.3f},setpts=PTS-STARTPTS,setsar=1,{ffmpeg.UNIFORM_VF}[v]")
        enc = ["-map", "[v]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-g", str(fps), "-r", str(fps),
               *ffmpeg.UNIFORM_ENC, "-t", f"{d:.3f}", str(seg_files[n])]
        ffmpeg.check_cancel()
        try:
            ffmpeg.run([*inp, "-filter_complex", _graph(tm), *enc], label=f"segment {n + 1}")
        except ffmpeg.FFmpegError:
            if not tm:
                raise
            ffmpeg.check_cancel()   # an odd HDR file the converter cannot read: keep the piece, just without the conversion
            ffmpeg.run([*inp, "-filter_complex", _graph(""), *enc], label=f"segment {n + 1}")
        done_segs[0] += 1
        if on_progress:
            on_progress(0.75 * done_segs[0] / len(segs), f"clip {done_segs[0]}/{len(segs)}")

    workers = max(1, min(3, (os.cpu_count() or 4) // 4))
    with _cf.ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(_one, range(len(segs))))  # re-raises the first failure
    # Stage 2 — join the pieces (same size/fps/codec → concat demuxer), then look, text, watermark, music.
    lst = work / "segs.txt"
    lst.write_text("".join(f"file '{f.as_posix()}'\n" for f in seg_files), encoding="utf-8")
    inputs: list[str] = ["-f", "concat", "-safe", "0", "-i", str(lst)]
    chains: list[str] = ["[0:v]setpts=PTS-STARTPTS[vcat]"]
    tail = ""
    g = _grade(look, float(np.mean([s.get("energy", .5) for s in segs])))
    if g:
        tail += g + ","
    lines = [x.strip() for x in (texts or []) if x and x.strip()][:40 if text_mode == "beats" else 12]
    events: list[tuple[float, float, str, str]] = []   # (start, end, style, text)
    acc = 0.0
    starts_all = []
    for s in segs:
        starts_all.append((acc, s))
        acc += float(s["dur"])
    if intro_text and segs and segs[0].get("intro"):
        events.append((0.0, float(segs[0]["dur"]), "T", intro_text))
    if outro_text and segs and segs[-1].get("outro"):
        a = total - float(segs[-1]["dur"])
        events.append((a, total, "T", outro_text))
    body = [(a, s) for a, s in starts_all if not s.get("intro") and not s.get("outro")] or starts_all
    if lines:
        if text_mode == "beats":
            # one word per strong-beat cut (effects other than a plain cut), in order, each for its cut
            slots = [(a, s) for a, s in body if s.get("fx") not in ("cut", None)] or body
            step = max(1, len(slots) // len(lines))
            for k, line in enumerate(lines):
                if k * step >= len(slots):
                    break
                a, s = slots[k * step]
                events.append((a, min(total, a + float(s["dur"])), "M", line))
        else:
            # each line starts on a bar start of the edited timeline
            starts = []
            for a, s in body:
                if s.get("fx") not in ("cut",) or not starts:
                    starts.append(a)
            per = max(1, len(starts) // len(lines))
            for k, line in enumerate(lines):
                a = starts[min(len(starts) - 1, k * per)]
                b = starts[min(len(starts) - 1, (k + 1) * per)] if k < len(lines) - 1 and (k + 1) * per < len(starts) else total
                if b <= a:
                    b = min(total, a + 2)
                events.append((a, b, "M", line))
    if events:
        base = min(W, H)
        ts = dict(text_style or {})
        font = ts.get("font") or font
        # what the creator set by hand (size / colour) wins over the theme's text look
        text_color = text_color if "color" in text_user else (ts.get("color") or text_color)
        size = round(float(text_size if "size" in text_user else (ts.get("size") or text_size)) * base)
        outline_c = ass_color(ts.get("outline") or "#000000")
        outline_w = round(float(ts.get("outline_w") or 0.006) * base, 1)
        if ts.get("box"):
            # BorderStyle 3 = opaque box behind the text (box colour in BackColour)
            box_alpha = float(ts.get("box_alpha") or 0)
            style_tail = f"3,{max(2, round(float(ts.get('box_pad') or 0.016) * base))},0"
            back = ass_color(ts.get("box_color") or "#000000", box_alpha)
        else:
            style_tail = f"1,{outline_w},{round(float(ts.get('shadow_d') or 0.004) * base, 1)}"
            back = ass_color(ts.get("shadow") or "#000000", 0.5)
        common = f"{ass_color(text_color)},&H00FFFFFF,{outline_c},{back},-1,0,0,0,100,100,0,0,{style_tail}"
        ass = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
               "[V4+ Styles]",
               "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
               "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
               f"Style: M,{font},{size},{common},5,{round(0.08 * W)},{round(0.08 * W)},0,1",
               f"Style: T,{font},{round(size * 1.25)},{common},5,{round(0.08 * W)},{round(0.08 * W)},0,1",
               "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
        for a, b, st, line in events:
            anim = "\\fad(90,140)\\fscx80\\fscy80\\t(0,180,\\fscx100\\fscy100)" if st == "M" else "\\fad(200,300)\\fscx92\\fscy92\\t(0,600,\\fscx100\\fscy100)"
            at = title_pos if st == "T" else text_pos        # dragged in the editor → \\pos (centre of the text), else the middle
            if at and (abs(at[0] - 0.5) > 0.004 or abs(at[1] - 0.5) > 0.004):
                anim = f"\\an5\\pos({round(min(0.98, max(0.02, at[0])) * W)},{round(min(0.98, max(0.02, at[1])) * H)})" + anim
            ass.append(f"Dialogue: 0,{_t(a)},{_t(b)},{st},,0,0,0,,{{{anim}}}{_esc(line).replace('|', chr(92) + 'N')}")
        f = work / "beat.ass"
        f.write_text("\n".join(ass) + "\n", encoding="utf-8")
        from .render import fonts_with  # bundled + on-demand Kalakar fonts
        fonts = fonts_dir or fonts_with(None, work)
        tail += f"ass=filename='{ffmpeg.escape_filter_path(f)}':fontsdir='{ffmpeg.escape_filter_path(fonts)}':shaping=complex,"
    # beat_only: song is used only for beat detection — output has no song audio
    if beat_only and not keep_clip_audio:
        # silent output: no audio inputs, video only
        if watermark is not None:
            inputs += ["-i", str(watermark)]
            chains.append(f"[1:v]scale={int(W * 0.14)}:-1,format=rgba,colorchannelmixer=aa=0.75[wm]")
            chains.append(f"[vcat]{tail}format=yuv420p[vt];[vt][wm]overlay=W-w-{int(min(W, H) * 0.035)}:{int(min(W, H) * 0.035)}[v]")
        else:
            chains.append(f"[vcat]{tail}format=yuv420p[v]")
        script = work / "filter.txt"
        script.write_text(";\n".join(chains), encoding="utf-8")
        out = out_dir / f"{name}.mp4"
        vcfg = preset.get("video", {})
        ffmpeg.run([*inputs, "-filter_complex_script", str(script), "-map", "[v]", "-an",
                    "-c:v", "libx264", "-preset", encoder_preset or vcfg.get("preset", "medium"), "-crf", str(vcfg.get("crf", 20)),
                    "-g", str(fps * 2), "-profile:v", "high",
                    "-movflags", "+faststart", "-t", f"{total:.3f}", str(out)],
                   duration=total, on_progress=(lambda f, l: on_progress(0.75 + 0.25 * f, l)) if on_progress else None, label="beat edit रेंडर (beat-only, silent)")
    elif beat_only and keep_clip_audio:
        # beat-only with original clip audio: concat the clip audio from the segment files, skip the song
        # re-render segment files with audio retained
        seg_a_files: list[Path] = [work / f"sega{n:03d}.ts" for n in range(len(segs))]
        for n, s in enumerate(segs):
            c = clips[s["clip"]]
            d = float(s["dur"])
            speed = float(s.get("speed") or 1)
            if c["kind"] == "image" or c.get("kind") == "image":
                # images have no audio — generate silence
                ffmpeg.run(["-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo", "-t", f"{d:.3f}",
                            "-c:a", "aac", "-b:a", "128k", str(seg_a_files[n])], label=f"clip audio (silent) {n + 1}")
            else:
                # extract and speed-match the clip's own audio
                a_in = ["-ss", f"{float(s['src_in']):.3f}", "-t", f"{d * speed + 0.25:.3f}", "-i", str(c["path"])]
                atempo = f"atempo={1 / speed}" if speed != 1 else ""
                af = f"[0:a]{atempo + ',' if atempo else ''}atrim=0:{d:.3f},asetpts=PTS-STARTPTS,aresample=48000[a]"
                try:
                    ffmpeg.run([*a_in, "-filter_complex", af, "-map", "[a]", "-c:a", "aac", "-b:a", "128k",
                                "-t", f"{d:.3f}", str(seg_a_files[n])], label=f"clip audio {n + 1}")
                except Exception:  # noqa: BLE001 — no audio track in this clip
                    ffmpeg.run(["-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo", "-t", f"{d:.3f}",
                                "-c:a", "aac", "-b:a", "128k", str(seg_a_files[n])], label=f"clip audio (fallback silent) {n + 1}")
        alst = work / "segs_a.txt"
        alst.write_text("".join(f"file '{f.as_posix()}'\n" for f in seg_a_files), encoding="utf-8")
        mi = 1
        inputs += ["-f", "concat", "-safe", "0", "-i", str(alst)]
        if watermark is not None:
            inputs += ["-i", str(watermark)]
            chains.append(f"[{mi + 1}:v]scale={int(W * 0.14)}:-1,format=rgba,colorchannelmixer=aa=0.75[wm]")
            chains.append(f"[vcat]{tail}format=yuv420p[vt];[vt][wm]overlay=W-w-{int(min(W, H) * 0.035)}:{int(min(W, H) * 0.035)}[v]")
        else:
            chains.append(f"[vcat]{tail}format=yuv420p[v]")
        a_cfg = preset.get("audio", {})
        chains.append(f"[{mi}:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,afade=t=out:st={max(0.0, total - 1.0):.3f}:d=1.0,"
                      f"loudnorm=I={a_cfg.get('loudness', -14)}:TP={a_cfg.get('true_peak', -1.5)}:LRA=11,aresample=48000[a]")
        script = work / "filter.txt"
        script.write_text(";\n".join(chains), encoding="utf-8")
        out = out_dir / f"{name}.mp4"
        vcfg = preset.get("video", {})
        ffmpeg.run([*inputs, "-filter_complex_script", str(script), "-map", "[v]", "-map", "[a]",
                    "-c:v", "libx264", "-preset", encoder_preset or vcfg.get("preset", "medium"), "-crf", str(vcfg.get("crf", 20)),
                    "-g", str(fps * 2), "-profile:v", "high", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    "-movflags", "+faststart", "-t", f"{total:.3f}", str(out)],
                   duration=total, on_progress=(lambda f, l: on_progress(0.75 + 0.25 * f, l)) if on_progress else None, label="beat edit रेंडर (beat-only, clip audio)")
    else:
        # normal mode: song audio mixed in
        mi = 1
        inputs += ["-ss", f"{float(pl.get('music_start', 0)):.3f}", "-t", f"{total + 0.5:.3f}", "-i", str(music_path)]
        if watermark is not None:
            inputs += ["-i", str(watermark)]
            chains.append(f"[{mi + 1}:v]scale={int(W * 0.14)}:-1,format=rgba,colorchannelmixer=aa=0.75[wm]")
            chains.append(f"[vcat]{tail}format=yuv420p[vt];[vt][wm]overlay=W-w-{int(min(W, H) * 0.035)}:{int(min(W, H) * 0.035)}[v]")
        else:
            chains.append(f"[vcat]{tail}format=yuv420p[v]")
        a_cfg = preset.get("audio", {})
        chains.append(f"[{mi}:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,afade=t=out:st={max(0.0, total - 1.0):.3f}:d=1.0,"
                      f"loudnorm=I={a_cfg.get('loudness', -14)}:TP={a_cfg.get('true_peak', -1.5)}:LRA=11,aresample=48000[a]")
        script = work / "filter.txt"
        script.write_text(";\n".join(chains), encoding="utf-8")
        out = out_dir / f"{name}.mp4"
        vcfg = preset.get("video", {})
        ffmpeg.run([*inputs, "-filter_complex_script", str(script), "-map", "[v]", "-map", "[a]",
                    "-c:v", "libx264", "-preset", encoder_preset or vcfg.get("preset", "medium"), "-crf", str(vcfg.get("crf", 20)),
                    "-g", str(fps * 2), "-profile:v", "high", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    "-movflags", "+faststart", "-t", f"{total:.3f}", str(out)],
                   duration=total, on_progress=(lambda f, l: on_progress(0.75 + 0.25 * f, l)) if on_progress else None, label="beat edit रेंडर")
    import shutil
    shutil.rmtree(work, ignore_errors=True)
    return {"files": [{"kind": "render", "path": out, "mime": "video/mp4", "label": preset["id"],
                       "meta": {"preset": preset["id"], "width": W, "height": H, "duration": round(total, 2), "fps": fps,
                                "montage": True, "bpm": pl.get("bpm"), "segments": len(segs),
                                "effects": {"look": look, "music": not beat_only, "beat_only": beat_only, "keep_clip_audio": keep_clip_audio}}}],
            "duration": round(total, 2), "bpm": pl.get("bpm"), "segments": len(segs), "warnings": []}
