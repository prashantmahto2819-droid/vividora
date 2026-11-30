"""Reference video → Pattern (draft): measure a creator's video here, then let a vision AI name its *editing pattern*.

Only the style is taken — pace, shot length, how much text is on screen, caption / callout look, transitions, colours,
voice tone and music mood — mapped to our own scene types (engine/scenejson.py). The creator's logo, brand text,
footage and script are never copied: the AI is told to describe style only, and its answer is cleaned of handles,
links and long quotes before it becomes a pattern.

    res = analyze(path, transcript=None, name="", on_progress=None)
    res = {"pattern": {...draft, contract of engine/patterns.py...}, "summary": "हिंदी सार", "note": "...",
           "measured": {...}, "by": "ai" | "heuristic", "warnings": [...], "llm_calls": n}

Works without any AI key (heuristic pattern from the measurements). Local measurements reuse the Theme Analyzer
(refanalyze.analyze: cuts, motion, colour, music tempo/energy) plus aspect, keyframes, a text-density guess (no OCR
here: dense sharp edges in horizontal bands), speech (Silero VAD when available, else the loudness rule) and loudness.
"""

from __future__ import annotations

import logging
import re
import subprocess
from pathlib import Path
from typing import Callable

import numpy as np

from . import ffmpeg, refanalyze, scenejson

log = logging.getLogger("vividora.refpattern")

ENGINES = ("revideo", "remotion", "ffmpeg")
SIZES = ("9:16", "16:9")
# Same value lists as engine/patterns.py, so a draft always passes validate_pattern (kept local so this module still loads alone).
CATEGORIES = ("motivation", "news", "explainer", "product", "listicle", "education", "story", "other")
CALLOUT_STYLES = ("box", "arrow", "circle", "pill", "underline", "none")
TRANSITIONS = scenejson.TRANSITIONS          # cut | fade | slide
FONTS = scenejson.FONTS
SCENE_TYPES = scenejson.SCENE_TYPES
NOTE = ("⚠ यह pattern सिर्फ़ editing का तरीका (pace, captions, callouts, transitions, रंग, music mood) बताता है। "
        "Reference video का logo, brand नाम, footage, music या script copy न करें — अपना content, अपनी आवाज़ और अपना brand kit लगाएँ।")
N_FRAMES = (8, 12)
ProgressFn = Callable[[float, str], None]

# scene types an AI (or a human) might call by another name
_SCENE_ALIASES = {
    "text": "kinetic_text", "kinetic": "kinetic_text", "kinetic_typography": "kinetic_text", "caption": "kinetic_text",
    "captions": "kinetic_text", "words": "kinetic_text", "hook": "kinetic_text", "title": "title_card", "intro": "title_card",
    "heading": "title_card", "image": "image_kenburns", "photo": "image_kenburns", "still": "image_kenburns",
    "kenburns": "image_kenburns", "video": "video_clip", "broll": "video_clip", "b-roll": "video_clip", "b_roll": "video_clip",
    "clip": "video_clip", "footage": "video_clip", "talking_head": "video_clip", "facecam": "video_clip", "arrow": "callout",
    "highlight": "callout", "popup": "callout", "graph": "chart", "stats": "chart", "data": "chart", "name": "lower_third",
    "lowerthird": "lower_third", "subscribe": "cta", "outro": "cta", "follow": "cta", "end_card": "cta", "endcard": "cta",
}


# ------------------------------------------------------------------ local measurements
def _keyframe_times(duration: float, cut_times: list[float], n_min: int = N_FRAMES[0], n_max: int = N_FRAMES[1]) -> list[float]:
    """~8–12 moments: the middle of shots (one picture per shot), spread evenly; filled with even times when there are few cuts."""
    edges = [0.0] + [t for t in sorted(cut_times) if 0 < t < duration] + [duration]
    mids = [(a + b) / 2 for a, b in zip(edges, edges[1:]) if b - a > 0.2]
    if len(mids) > n_max:
        idx = np.linspace(0, len(mids) - 1, n_max).round().astype(int)
        mids = [mids[i] for i in sorted(set(idx.tolist()))]
    if len(mids) < n_min:
        lo, hi = duration * 0.03, duration * 0.97
        even = [lo + (hi - lo) * (i + 0.5) / n_min for i in range(n_min)]
        for t in even:
            if all(abs(t - m) > duration / (n_min * 3) for m in mids):
                mids.append(t)
        mids = sorted(mids)[:n_max]
    return [round(max(0.0, min(duration - 0.05, t)), 2) for t in sorted(mids)]


def keyframes(path: Path, times: list[float], width: int = 512) -> list[bytes]:
    """JPEG bytes of each moment (512 px wide) — what the vision AI looks at."""
    out = []
    for t in times:
        try:
            r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1",
                                "-vf", f"scale={width}:-2", "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "5", "-"],
                               capture_output=True, timeout=60)
            if r.returncode == 0 and len(r.stdout) > 200:
                out.append(r.stdout)
        except (OSError, subprocess.SubprocessError):
            continue
    return out


def _rgb_frames(path: Path, times: list[float], w: int = 240) -> list[np.ndarray]:
    info = ffmpeg.probe(path)
    w0, h0 = int(info.get("width") or 0), int(info.get("height") or 0)
    if not w0 or not h0:
        return []
    h = max(2, int(round(h0 * w / w0 / 2)) * 2)
    out = []
    for t in times:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1", "-vf", f"scale={w}:{h}",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, timeout=60).stdout
        if len(raw) == w * h * 3:
            out.append(np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3).astype(np.float32) / 255.0)
    return out


def text_density(frames: list[np.ndarray]) -> dict:
    """A guess (no OCR): letters are dense, sharp, high-contrast edges packed in horizontal bands. Per frame, the
    busiest of 12 bands; the share of frames where such a band exists → none / low / medium / high."""
    if not frames:
        return {"level": "unknown", "score": None, "frames_with_text": None, "by": "guess"}
    hits, scores, where = 0, [], {"top": 0, "center": 0, "bottom": 0}
    for f in frames:
        g = f.mean(axis=-1)
        dx = np.abs(np.diff(g, axis=1))
        strong = (dx > 0.28).astype(np.float32)
        bands = np.array_split(strong, 12, axis=0)
        dens = np.array([float(b.mean()) for b in bands])
        # natural detail (leaves, crowds) is busy everywhere; text is a band much busier than the frame's median
        best = int(dens.argmax())
        lead = float(dens[best] - np.median(dens))
        scores.append(lead)
        if dens[best] > 0.06 and lead > 0.04:
            hits += 1
            where["top" if best < 4 else "center" if best < 8 else "bottom"] += 1
    share = hits / len(frames)
    level = "high" if share >= 0.7 else "medium" if share >= 0.35 else "low" if share > 0 else "none"
    pos = max(where, key=where.get) if hits else None
    return {"level": level, "score": round(float(np.mean(scores)), 3), "frames_with_text": round(share, 2), "position": pos, "by": "guess"}


def accent_color(frames: list[np.ndarray]) -> str | None:
    """The most common strongly saturated, bright colour in the frames (caption highlight / callout colour, usually)."""
    if not frames:
        return None
    sels, keys_all, flat = [], [], set()
    for f in frames:
        px = f.reshape(-1, 3)
        mx, mn = px.max(axis=1), px.min(axis=1)
        sat = np.where(mx > 1e-3, (mx - mn) / np.maximum(mx, 1e-3), 0)
        sel = px[(sat > 0.6) & (mx > 0.6)]
        if not len(sel):
            continue
        q = (sel * 7.999).astype(int)                   # 8 levels per channel
        keys = q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2]
        cnt = np.bincount(keys, minlength=512)
        flat |= {int(k) for k in np.nonzero(cnt > len(px) * 0.35)[0]}   # a background colour, not an accent
        sels.append(sel)
        keys_all.append(keys)
    if not sels:
        return None
    sel, keys = np.concatenate(sels), np.concatenate(keys_all)
    keep = ~np.isin(keys, list(flat)) if flat else np.ones(len(keys), bool)
    total = sum(f.shape[0] * f.shape[1] for f in frames)
    if keep.sum() < max(30, total * 0.001):
        return None
    sel, keys = sel[keep], keys[keep]
    k = int(np.bincount(keys).argmax())
    c = sel[keys == k].mean(axis=0)
    return "#" + "".join(f"{int(round(v * 255)):02X}" for v in c)


def _rms_db(path: Path, spans: list[tuple[float, float]], total: float = 60.0) -> float | None:
    """Mean level (dBFS) of the audio inside the given stretches (the pauses between spoken lines) — music under the
    voice keeps the pauses loud, a plain voice track goes quiet there."""
    from . import vad
    try:
        a = vad._load(path)
    except Exception:  # noqa: BLE001
        return None
    if not len(a):
        return None
    chunks, used = [], 0.0
    for s, e in spans:
        if used >= total:
            break
        seg = a[int(s * vad.SR):int(e * vad.SR)]
        if len(seg) > vad.SR // 10:
            chunks.append(seg)
            used += len(seg) / vad.SR
    if not chunks:
        return None
    x = np.concatenate(chunks)
    rms = float(np.sqrt(np.mean(x ** 2)))
    return round(20 * np.log10(max(rms, 1e-6)), 1)


def audio_profile(path: Path, duration: float, has_audio: bool, music: dict | None, transcript: dict | None = None) -> dict:
    """speech present? how much of the time? speaking pace (words/min, from a transcript when there is one),
    music bed likely?, loudness (LUFS)."""
    out: dict = {"has_audio": bool(has_audio), "speech": None, "speech_ratio": None, "speech_by": None, "words_per_minute": None,
                 "music_bed": None, "pause_level_db": None, "loudness_lufs": (music or {}).get("loudness")}
    if not has_audio:
        out["speech"], out["music_bed"] = False, False
        return out
    from . import vad
    reg = vad.speech(path, min_silence=0.35)
    if reg is not None:
        talk = sum(b - a for a, b in reg)
        out.update(speech=talk > max(1.0, duration * 0.08), speech_ratio=round(min(1.0, talk / max(duration, 0.1)), 2), speech_by="silero")
        pauses = vad.gaps(reg, duration, 0.3)
        lvl = _rms_db(path, pauses) if pauses else None
        out["pause_level_db"] = lvl
        out["music_bed"] = bool(lvl is not None and lvl > -38) if pauses else bool((music or {}).get("energy", 0) > 0.2 and out["speech_ratio"] < 0.6)
    else:
        sil = ffmpeg.silences(path, noise_db=-35, min_dur=0.35)
        quiet = sum(b - a for a, b in sil)
        sound = max(0.0, duration - quiet)
        out.update(speech_by="loudness", speech_ratio=None)
        # no voice model: pauses that fall silent point to plain speech; a track with no pauses at all is a music bed (or wall-to-wall talk over it)
        out["music_bed"] = bool(sound > duration * 0.9 and (music or {}).get("energy", 0) > 0.12)
        out["speech"] = None if out["music_bed"] else bool(sil) and sound > duration * 0.2
    segs = (transcript or {}).get("segments") or []
    words = sum(len(str(s.get("text") or "").split()) for s in segs)
    if words:
        spoken = sum(max(0.0, float(s.get("end", 0)) - float(s.get("start", 0))) for s in segs) or duration
        out["words_per_minute"] = round(words / max(spoken, 1.0) * 60, 1)
        out["speech"] = True
    if out["loudness_lufs"] is None:
        try:
            from .musictag import _loudness
            out["loudness_lufs"] = _loudness(path)
        except Exception:  # noqa: BLE001
            pass
    return out


def measure(path: Path, transcript: dict | None = None, on_progress: ProgressFn | None = None) -> tuple[dict, list[bytes]]:
    """Everything this server can see in the video by itself → (measured, keyframe JPEGs)."""
    prog = on_progress or (lambda f, m: None)
    path = Path(path)
    prog(0.05, "video पढ़ रहे हैं — cuts, रंग, motion")
    if not ffmpeg.probe(path).get("has_video"):
        raise ValueError("इस file में picture नहीं है — pattern के लिए video चाहिए")
    ref = refanalyze.analyze(path)                      # ValueError when < 2 s / unreadable
    m = dict(ref["measured"])
    g = ref["guessed"]
    info = ffmpeg.probe(path)
    w, h = int(info.get("width") or 0), int(info.get("height") or 0)
    dur = float(m["duration"])
    m["aspect"] = round(w / h, 3) if w and h else None
    m["size"] = "9:16" if h >= w else "16:9"
    m["orientation"] = info.get("orientation")
    m["pace"] = g.get("pace")
    m["grade_preset"] = g.get("grade_preset")
    prog(0.35, "keyframes और on-screen text")
    times = _keyframe_times(dur, ref.get("cut_times") or [])
    frames = _rgb_frames(path, times)
    m["text"] = text_density(frames)
    m["accent_color"] = accent_color(frames)
    m["keyframe_times"] = times
    prog(0.5, "आवाज़: बोल, music, loudness")
    music = ref.get("music_raw")
    m["audio"] = audio_profile(path, dur, bool(info.get("has_audio")), music, transcript)
    m["music_mood"] = g.get("music_mood")
    m["music_genres"] = g.get("music_genres") or []
    jpegs = keyframes(path, times)
    m["keyframes"] = len(jpegs)
    return m, jpegs


# ------------------------------------------------------------------ the pattern
def heuristic(m: dict, name: str = "", language: str = "hi") -> dict:
    """A usable draft from the numbers alone (no AI): pace → scene lengths, text density → kinetic text vs. footage."""
    dur = float(m.get("duration") or 30)
    size = m.get("size") or "9:16"
    pace = m.get("pace") or "medium"
    txt = (m.get("text") or {}).get("level") or "unknown"
    au = m.get("audio") or {}
    avg = float(m.get("avg_shot") or 3.0)
    texty = txt in ("high", "medium")
    talk = bool(au.get("speech"))
    target = int(max(10, min(180, round(dur))))
    shot = max(0.8, min(6.0, avg))
    wpm = float(au.get("words_per_minute") or (150 if pace == "fast" else 130))
    words_per_shot = int(max(3, min(25, round(wpm / 60 * shot))))
    body = "kinetic_text" if texty and not talk else "video_clip" if not texty else "image_kenburns"
    structure = [{"role": "hook", "scene_type": "kinetic_text" if texty or talk else "title_card", "max_words": 8, "duration_hint": round(min(3.0, shot + 0.5), 1)}]
    n_body = int(max(2, min(8, (target - 6) / max(shot * 2, 3))))
    for i in range(n_body):
        st = body
        if texty and i % 3 == 2:
            st = "callout"
        structure.append({"role": f"point_{i + 1}", "scene_type": st, "max_words": words_per_shot, "duration_hint": round(shot * 2, 1)})
    structure.append({"role": "cta", "scene_type": "cta", "max_words": 8, "duration_hint": 2.5})
    mood = m.get("music_mood") or ("energetic" if pace == "fast" else "cinematic" if pace == "slow" else "motivational")
    cap = "hormozi" if pace == "fast" and texty else "karaoke" if talk else "minimal" if pace == "slow" else "pop"
    p = {"name": (name or "Reference pattern")[:60],
         "description": f"Reference video से बना: {pace} pace, औसत shot {avg:.1f}s, on-screen text {txt}",
         "category": "explainer" if texty else "story" if pace == "slow" else "other",
         "engine": "revideo" if texty or not talk else "ffmpeg", "size": size, "target_seconds": target, "language": language,
         "voice": {"preset": "", "speed": 1.1 if wpm > 160 else 0.95 if wpm < 110 else 1.0},
         "structure": structure,
         "style": {"caption_style": cap, "highlight_color": m.get("accent_color") or "#FFD400",
                   "font": "Poppins" if language == "en" else "Mukta", "transitions": "cut" if pace == "fast" else "fade",
                   "callout_style": "box" if texty else "none"},
         "music": {"mood": mood, "ducking": bool(talk)},
         "brand_kit": None,
         "prompt_hints": (f"{pace} pace, ~{shot:.1f}s per shot; " + ("bold on-screen text on most shots; " if texty else "")
                          + ("voice-over led; " if talk else "music led; ") + f"{mood} music"),
         "builtin": False}
    return p


def _clean_text(s, limit: int) -> str:
    """No handles, links, hashtags or long quotes from the reference."""
    s = str(s or "")
    s = re.sub(r"https?://\S+|www\.\S+", "", s)
    s = re.sub(r"[@#][\w.\-]+", "", s)
    s = re.sub(r"[\"“”«»]([^\"“”«»]{40,})[\"“”«»]", "", s)        # a long quoted line = someone's script
    return re.sub(r"\s{2,}", " ", s).strip()[:limit]


def _num(v, lo: float, hi: float, default: float) -> float:
    try:
        x = float(v)
        if x != x:
            raise ValueError
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, x))


def _hex(v, default: str) -> str:
    s = str(v or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", s):
        return s.upper()
    if re.fullmatch(r"#[0-9a-fA-F]{3}", s):
        return "#" + "".join(ch * 2 for ch in s[1:]).upper()
    return default


def _pick(v, allowed, default):
    s = str(v or "").strip()
    for a in allowed:
        if s.lower() == str(a).lower():
            return a
    return default


def _scene_type(v, default: str = "kinetic_text") -> str:
    s = str(v or "").strip().lower().replace(" ", "_").replace("-", "_")
    if s in SCENE_TYPES:
        return s
    return _SCENE_ALIASES.get(s, _SCENE_ALIASES.get(s.replace("_", ""), default))


def repair(raw: dict | None, base: dict) -> tuple[dict, list[str]]:
    """An AI answer → a pattern of our contract: unknown values replaced by the heuristic draft's, numbers clamped,
    scene types mapped to ours, brand-ish text removed. Returns (pattern, what was fixed)."""
    fixed: list[str] = []
    r = raw if isinstance(raw, dict) else {}
    if isinstance(r.get("pattern"), dict):
        r = {**r, **r["pattern"]}
    p = dict(base)
    for k, lim in (("name", 60), ("description", 300), ("prompt_hints", 800)):
        if r.get(k):
            p[k] = _clean_text(r[k], lim) or base[k]
    p["category"] = _pick(r.get("category"), CATEGORIES, base["category"])
    p["engine"] = _pick(r.get("engine"), ENGINES, base["engine"])
    p["size"] = _pick(str(r.get("size") or "").replace("x", ":").replace("/", ":"), SIZES, base["size"])
    p["target_seconds"] = int(_num(r.get("target_seconds"), 5, 600, base["target_seconds"]))
    lang = str(r.get("language") or base["language"]).strip().lower()[:5]
    p["language"] = lang if re.fullmatch(r"[a-z]{2}(-[a-z]{2})?", lang) else base["language"]
    v = r.get("voice") if isinstance(r.get("voice"), dict) else {}
    from .tts import VOICE_PRESETS as _VP
    VOICE_PRESETS = [v["id"] for v in _VP]
    p["voice"] = {"preset": _pick(v.get("preset"), list(VOICE_PRESETS), base["voice"]["preset"]),
                  "speed": round(_num(v.get("speed"), 0.7, 1.5, base["voice"]["speed"]), 2)}
    tone = _clean_text(v.get("tone"), 80)
    if tone and tone.lower() not in p["prompt_hints"].lower():
        p["prompt_hints"] = (p["prompt_hints"].rstrip(". ") + f". Voice tone: {tone}.")[:800]
    st = r.get("structure") if isinstance(r.get("structure"), list) else []
    rows = []
    for i, s in enumerate(st[:20]):
        if not isinstance(s, dict):
            continue
        typ = _scene_type(s.get("scene_type") or s.get("type"))
        if typ != str(s.get("scene_type") or s.get("type") or "").strip().lower():
            fixed.append(f"structure[{i}].scene_type → {typ}")
        rows.append({"role": _clean_text(s.get("role") or f"part_{i + 1}", 40).replace(" ", "_").lower() or f"part_{i + 1}",
                     "scene_type": typ, "max_words": int(_num(s.get("max_words"), 1, scenejson.MAX_WORDS, 12)),
                     "duration_hint": round(_num(s.get("duration_hint"), scenejson.MIN_SCENE, scenejson.MAX_SCENE, 3.0), 1)})
    if rows:
        p["structure"] = rows
    else:
        fixed.append("structure: AI ने नहीं दी — measurements से बनी")
    s_in = r.get("style") if isinstance(r.get("style"), dict) else {}
    from .presets import caption_styles
    tr = s_in.get("transitions")
    if isinstance(tr, list):
        tr = tr[0] if tr else None
    b = base["style"]
    p["style"] = {"caption_style": _pick(s_in.get("caption_style"), list(caption_styles()), b["caption_style"]),
                  "highlight_color": _hex(s_in.get("highlight_color"), b["highlight_color"]),
                  "font": _pick(s_in.get("font"), FONTS, b["font"]),
                  "transitions": _pick(tr, TRANSITIONS, b["transitions"]),
                  "callout_style": _pick(s_in.get("callout_style"), CALLOUT_STYLES, b["callout_style"])}
    mu = r.get("music") if isinstance(r.get("music"), dict) else {}
    from .musictag import MOODS
    p["music"] = {"mood": _pick(mu.get("mood"), MOODS, base["music"]["mood"]),
                  "ducking": bool(mu["ducking"]) if isinstance(mu.get("ducking"), bool) else base["music"]["ducking"]}
    p["brand_kit"] = base.get("brand_kit")          # never the reference's brand — the user's own channel, or none
    p["builtin"] = False
    for k in ("id", "owner_id", "created_at"):
        p.pop(k, None)
    return p, fixed


SYSTEM = ("You are a video editor who describes editing STYLE. Reply with JSON only. Describe style only — "
          "never copy the creator's logo, channel name, brand text, handles, watermark, people's names or any line of their script.")


def _prompt(m: dict, transcript_text: str = "") -> str:
    from .tts import VOICE_PRESETS as _VP
    VOICE_PRESETS = [v["id"] for v in _VP]
    from .musictag import MOODS
    from .presets import caption_styles
    au = m.get("audio") or {}
    meas = {"duration_s": m.get("duration"), "size": m.get("size"), "cuts_per_minute": m.get("cuts_per_minute"),
            "avg_shot_s": m.get("avg_shot"), "motion_0_1": m.get("motion"), "pace": m.get("pace"),
            "on_screen_text_guess": (m.get("text") or {}).get("level"), "accent_color": m.get("accent_color"),
            "speech": au.get("speech"), "speech_ratio": au.get("speech_ratio"), "words_per_minute": au.get("words_per_minute"),
            "music_bed": au.get("music_bed"), "music_bpm": (m.get("music") or {}).get("bpm"),
            "music_energy": (m.get("music") or {}).get("energy"), "music_mood_guess": m.get("music_mood"),
            "loudness_lufs": au.get("loudness_lufs")}
    import json as _json
    lines = [
        "These pictures are keyframes (in order, one per shot) of a reference short video. Measured on the file:",
        _json.dumps(meas, ensure_ascii=False),
    ]
    if transcript_text:
        lines += ["Transcript excerpt (ONLY to judge tone/pace/structure — do NOT copy or quote it):", transcript_text[:600]]
    lines += [
        "Describe its EDITING PATTERN so we can make NEW videos with our own content in the same style.",
        "Return one JSON object with exactly these keys:",
        '{"name": short generic style name (no brand), "description": 1-2 lines, "category": one of ' + "|".join(CATEGORIES) + ",",
        ' "engine": "revideo" (motion graphics/text) | "ffmpeg" (mostly footage cuts) | "remotion",',
        ' "size": "9:16"|"16:9", "target_seconds": int, "language": ISO code like "hi" or "en",',
        ' "voice": {"preset": one of ' + "|".join(VOICE_PRESETS) + ', "speed": 0.8-1.3, "tone": few words},',
        ' "structure": [{"role": hook|setup|point_1|…|reveal|cta, "scene_type": one of ' + "|".join(SCENE_TYPES)
        + ', "max_words": int, "duration_hint": seconds}] (4-10 rows, in order),',
        ' "style": {"caption_style": one of ' + "|".join(caption_styles()) + ', "highlight_color": "#RRGGBB", "font": one of '
        + "|".join(FONTS) + ', "transitions": one of ' + "|".join(TRANSITIONS) + ', "callout_style": one of ' + "|".join(CALLOUT_STYLES) + "},",
        ' "music": {"mood": one of ' + "|".join(MOODS) + ', "ducking": true|false},',
        ' "prompt_hints": 2-4 sentences telling a script writer + editor how to reproduce the STYLE (hook type, text density,'
        " callouts, pacing, colours, voice tone) — generic, no names, no quotes from the video,",
        ' "summary_hi": 3-5 short lines in simple Hindi: what you noticed about the editing style}',
        "Do NOT mention or copy logos, watermarks, channel/brand names, handles, people's names, or any sentence of the script.",
    ]
    return "\n".join(lines)


def summary_hi(m: dict, p: dict, by: str, ai_lines: str = "") -> str:
    au = m.get("audio") or {}
    tx = (m.get("text") or {}).get("level")
    tx_hi = {"high": "ज़्यादातर shots पर text", "medium": "कुछ shots पर text", "low": "text कम", "none": "screen पर text लगभग नहीं",
             "unknown": "text का पता नहीं चला"}.get(tx or "unknown", "text का पता नहीं चला")
    pace_hi = {"fast": "तेज़", "medium": "मध्यम", "slow": "धीमी"}.get(m.get("pace") or "", "मध्यम")
    speech = "बोलने वाली आवाज़ है" if au.get("speech") else "बोल नहीं / सिर्फ़ music" if au.get("speech") is False else "बोल है या नहीं, पक्का नहीं"
    lines = [f"• लंबाई {m.get('duration')}s, {m.get('size')} · {m.get('cuts')} cuts ({m.get('cuts_per_minute')}/min), औसत shot {m.get('avg_shot')}s → {pace_hi} pace",
             f"• On-screen text: {tx_hi} (अंदाज़ा)" + (f" · मुख्य रंग {m['accent_color']}" if m.get("accent_color") else ""),
             f"• आवाज़: {speech}" + (f", ~{au['words_per_minute']} शब्द/मिनट" if au.get("words_per_minute") else "")
             + (" · पीछे music bed" if au.get("music_bed") else "") + (f" · loudness {au['loudness_lufs']} LUFS" if au.get("loudness_lufs") is not None else ""),
             f"• Pattern: {len(p['structure'])} हिस्से ({', '.join(s['scene_type'] for s in p['structure'][:6])}{'…' if len(p['structure']) > 6 else ''}), "
             f"captions «{p['style']['caption_style']}», transition «{p['style']['transitions']}», music «{p['music']['mood']}»"]
    if ai_lines:
        lines.append("AI ने देखा:\n" + _clean_text(ai_lines, 700))
    lines.append("(AI ने keyframes देखकर बताया)" if by == "ai" else "(AI उपलब्ध नहीं — सिर्फ़ measurements से अंदाज़ा; API & Keys में Gemini/Claude key डालें)")
    return "\n".join(lines)


def _validate(p: dict) -> tuple[bool | None, list[str]]:
    """engine/patterns.validate_pattern when that module is there (None = could not check)."""
    try:
        from . import patterns
        ok, errs = patterns.validate_pattern(p)
        return bool(ok), list(errs or [])
    except ImportError:
        return None, ["validate_pattern उपलब्ध नहीं (engine/patterns.py) — जाँच save के समय होगी"]


def analyze(path: Path, transcript: dict | None = None, name: str = "", language: str | None = None,
            on_progress: ProgressFn | None = None, ask=None) -> dict:
    """The whole job: measure → (vision AI) → repair → validate → draft + Hindi summary + note.
    `ask(prompt, images, system=…)` defaults to llm.ask_json_images (tests pass a fake)."""
    from . import llm
    prog = on_progress or (lambda f, m: None)
    m, jpegs = measure(Path(path), transcript, prog)
    lang = (language or (transcript or {}).get("language") or "hi")[:5]
    base = heuristic(m, name, lang)
    warnings: list[str] = []
    by, ai_lines, calls = "heuristic", "", 0
    pat = base
    if ask is None:
        ask = llm.ask_json_images if llm.vision_available() else None
    if ask is not None and jpegs:
        prog(0.65, "AI keyframes देख रहा है")
        tx = " ".join(str(s.get("text") or "") for s in ((transcript or {}).get("segments") or []))[:600]
        raw = None
        try:
            raw = ask(_prompt(m, tx), jpegs, system=SYSTEM, max_tokens=2000)
            calls += 1
        except Exception as e:  # noqa: BLE001 — the heuristic draft still comes out
            warnings.append(f"AI नहीं चला: {str(e)[:160]}")
        if isinstance(raw, list) and raw and isinstance(raw[0], dict):
            raw = raw[0]
        if isinstance(raw, dict) and (raw.get("structure") or raw.get("style") or raw.get("pattern")):
            cand, fixes = repair(raw, base)
            if name:
                cand["name"] = name[:60]
            ok, errs = _validate(cand)
            if ok is False:
                # one more simple repair: the measured structure + the AI's style
                cand2 = {**cand, "structure": base["structure"]}
                ok2, errs2 = _validate(cand2)
                if ok2 is not False:
                    cand, ok, errs = cand2, ok2, errs2
                    fixes.append("structure: AI वाली valid नहीं थी — measurements वाली लगी")
            if ok is False:
                warnings.append("AI का pattern valid नहीं था — measurements वाला draft दिखा रहे हैं: " + "; ".join(errs[:4]))
            else:
                pat, by = cand, "ai"
                ai_lines = str(raw.get("summary_hi") or "")
                warnings += [f"ठीक किया: {f}" for f in fixes[:8]]
                if ok is None:
                    warnings += errs
        else:
            warnings.append("AI का जवाब समझ नहीं आया — measurements वाला draft" + (f" ({llm.LAST_ERROR})" if llm.LAST_ERROR else ""))
    elif ask is None:
        warnings.append("Vision AI (Gemini / Claude) set नहीं है — सिर्फ़ measurements से draft बना")
    if by == "heuristic":
        ok, errs = _validate(pat)
        if ok is False:
            warnings.append("draft में कमी: " + "; ".join(errs[:4]))
        elif ok is None:
            warnings += errs
    prog(0.95, "draft तैयार")
    return {"pattern": pat, "summary": summary_hi(m, pat, by, ai_lines), "note": NOTE, "measured": m, "by": by,
            "warnings": warnings, "llm_calls": calls}


def run_job(client, payload: dict, tmp: Path, prog: ProgressFn) -> dict:
    """Worker side of the "ref_pattern" queue job: fetch the reference (library item or project asset), analyze it."""
    prog(0.01, "reference video ला रहे हैं")
    if payload.get("library_id"):
        src = client.download_library(payload["library_id"], Path(tmp) / "ref" / "reference.mp4")
    elif payload.get("asset_id"):
        src = client.download(payload["asset_id"], Path(tmp) / "ref" / "reference.mp4")
    else:
        raise ValueError("reference video नहीं बताई गई")
    res = analyze(src, transcript=payload.get("transcript"), name=payload.get("name") or "", language=payload.get("language"),
                  on_progress=prog)
    res["source_name"] = payload.get("source_name") or ""
    return res
