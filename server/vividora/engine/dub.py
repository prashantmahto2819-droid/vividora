"""AI voice-over / dubbing — the server-side plan for a `dub` job.

Three modes:
  revoice  "आवाज़ बदलें / साफ़ AI आवाज़" — the creator's own words (after cuts), same language,
           spoken by an AI voice, each line fitted into the slot where it was said.
  dub      translate hi→en / en→hi (ONE LLM call for all lines, cached on disk) and voice it,
           fitted the same way.
  script   the creator types a script (faceless / montage videos) → a voice track whose
           timing doubles as a transcript for captions.

The plan (text + output-timeline slots) is built here, where the transcript, cuts and the
LLM key live; the worker (GPU PC, or CPU with TTS_LOCAL=1) only synthesises — see engine/tts.py.
Autopilot never calls this: dubbing is always the creator's own click.
"""

from __future__ import annotations

import hashlib
import json
import os
import re

from . import llm
from .autocut import keep_segments, norm
from .render import out_timeline
from .tts import LANGS, VOICE_PRESETS, available_voices, speakers_in, voice_preset

MODES = {"revoice": "आवाज़ बदलें / साफ़ AI आवाज़", "dub": "Dub (दूसरी भाषा)", "script": "Script से voice-over"}
_DEVA = re.compile(r"[ऀ-ॿ]")


def presets_json() -> dict:
    return {"voices": available_voices(), "langs": LANGS, "modes": MODES}


def detect_lang(text: str, hint: str | None = None) -> str:
    if hint in LANGS:
        return hint
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return "hi"
    deva = sum(1 for ch in letters if _DEVA.match(ch))
    return "hi" if deva / len(letters) > 0.3 else "en"


def timeline_sig(edl: dict | None, effects: dict | None) -> str:
    """Changes when cuts / speed ramps / clip transitions change → the dub's timing is stale."""
    edl = edl or {}
    e = effects or {}
    keep = [(round(a, 2), round(b, 2)) for a, b in keep_segments(edl)] if edl.get("duration") else []
    tr = e.get("transition") or "none"
    data = {"keep": keep, "speed": e.get("speed") or edl.get("speed") or [], "xfade": tr if tr.startswith("x_") else "",
            "cut_tr": sorted(str(c.get("transition")) for c in (edl.get("cuts") or []) if str(c.get("transition") or "").startswith("x_"))}
    return hashlib.sha1(json.dumps(data, sort_keys=True).encode()).hexdigest()[:12]


def resolve_voice(voice_id: str | None, description: str | None, lang: str, emotion: str | None = None) -> dict:
    """Preset id (or a custom Parler description) → the voice block of the job payload."""
    v = voice_preset(voice_id)
    desc = (description or "").strip()[:600]
    if v and v["lang"] != lang and v["engine"] == "kokoro":
        raise ValueError("Kokoro आवाज़ सिर्फ़ English के लिए है — हिन्दी के लिए रोहित/दिव्या/अमन/रानी चुनें")
    if v is None:
        v = next(x for x in VOICE_PRESETS if x["lang"] == lang)
    _VOICE_KEYS = ("id", "label", "engine", "gender", "description", "kokoro_voice", "kokoro_lang",
                    "elevenlabs_voice_id", "elevenlabs_settings", "google_voice_name", "google_language_code",
                    "fal_model", "fal_voice", "fal_exaggeration", "fal_clone", "rp_model", "rp_voice", "rp_emotion")
    out = {k: v.get(k) for k in _VOICE_KEYS if v.get(k)}
    if desc and v.get("engine") not in ("elevenlabs", "google_cloud", "fal", "runpod"):
        # a custom description always goes to Parler (Kokoro/cloud have fixed voices)
        out.update(engine="parler", description=desc, id="custom", label="अपनी आवाज़ (description)")
        out.pop("kokoro_voice", None)
        out.pop("kokoro_lang", None)
    from .tts import emotion_id
    if emotion and emotion_id(emotion) != "neutral":
        out["emotion"] = emotion_id(emotion)
    return out


def transcript_lines(project: dict, effects: dict | None) -> tuple[list[dict], float]:
    """Transcript segments → [{text, start, end}] on the OUTPUT timeline (cut words dropped), output duration."""
    tr = project.get("transcript") or {}
    meta = project.get("meta") or {}
    dur = float(meta.get("duration") or 0)
    edl = {"duration": dur, "cuts": [], **(project.get("edl") or {})}
    to_out, out_dur = out_timeline(edl, float(meta.get("fps") or 30), effects)
    lines: list[dict] = []
    for seg in tr.get("segments") or []:
        words = [w for w in (seg.get("words") or []) if w.get("start") is not None and w.get("end") is not None]
        kept = []
        for w in words:
            t = to_out(float(w["start"]))
            text = (w.get("w") or w.get("word") or "").strip()
            if t is None or not text or not norm(text):
                continue
            kept.append((t, t + max(0.05, min(3.0, float(w["end"]) - float(w["start"]))), text))
        if not words:  # transcript without word timing
            a, b = to_out(float(seg.get("start", 0))), to_out(max(float(seg.get("start", 0)), float(seg.get("end", 0)) - 0.02))
            if a is not None and b is not None and (seg.get("text") or "").strip():
                lines.append({"text": seg["text"].strip(), "start": round(a, 3), "end": round(max(b, a + 0.3), 3)})
            continue
        if not kept:
            continue
        # a jump cut inside a segment that skips > 1.2 s of output → two lines
        group = [kept[0]]
        for k in kept[1:]:
            if k[0] - group[-1][1] > 1.2:
                lines.append(_line(group))
                group = []
            group.append(k)
        lines.append(_line(group))
    return [ln for ln in lines if ln["text"]], out_dur


def _line(group: list[tuple[float, float, str]]) -> dict:
    return {"text": " ".join(g[2] for g in group).strip(), "start": round(group[0][0], 3), "end": round(group[-1][1], 3)}


def translate(lines: list[dict], src: str, dst: str) -> list[dict]:
    """ONE JSON call for all lines (llm.ask_json caches on disk — the same dub twice costs nothing).
    TRANSLATE_ENGINE=indictrans (or no LLM key but IndicTrans2 installed) → IndicTrans2 on this CPU, free."""
    from . import indictrans
    eng = (os.getenv("TRANSLATE_ENGINE") or "auto").lower()
    if (eng == "indictrans" or (eng == "auto" and not llm.available())) and indictrans.available():
        got = indictrans.translate([ln["text"] for ln in lines], src, dst)
        return [{**ln, "text": t, "source": ln["text"]} for ln, t in zip(lines, got) if t]
    if not llm.available():
        raise ValueError("Dub के लिए translation चाहिए — server .env में GEMINI_API_KEY (या ANTHROPIC_API_KEY) डालें")
    names = {"hi": "Hindi (Devanagari script, natural spoken Hindi; common English words may stay as they are)",
             "en": "English (natural, simple spoken Indian English)"}
    items = [{"i": i, "t": ln["text"], "sec": round(ln["end"] - ln["start"], 1)} for i, ln in enumerate(lines)]
    prompt = (f"Translate these lines of a motivational YouTube video from {names[src]} to {names[dst]} for a voice-over dub.\n"
              "Rules: keep the meaning and emotion; each line must be speakable in about the same seconds (`sec`) — "
              "short, natural, no explanations; keep names; do not merge or split lines; keep every `i`.\n"
              'Reply as JSON: {"items": [{"i": 0, "t": "..."}]}\n\n' + json.dumps(items, ensure_ascii=False))
    chars = sum(len(x["t"]) for x in items)
    res = llm.ask_json(prompt, system="You are a professional dubbing translator. Reply with JSON only.",
                       max_tokens=min(16000, 600 + chars * 4), timeout=180)
    got = {}
    for it in (res or {}).get("items", []) if isinstance(res, dict) else (res or []):
        try:
            if str(it.get("t") or "").strip():
                got[int(it["i"])] = str(it["t"]).strip()
        except (TypeError, ValueError, KeyError, AttributeError):
            continue
    if not got or len(got) < 0.9 * len(lines):
        raise ValueError("AI translation पूरा नहीं आया — थोड़ी देर बाद फिर कोशिश करें")
    out = []
    for i, ln in enumerate(lines):
        if i in got:
            out.append({**ln, "text": got[i], "source": ln["text"]})
    return out


def source_lines(transcript: dict | None) -> list[dict]:
    """Transcript segments → [{text, start, end}] on the SOURCE timeline (trimmed to the spoken words)."""
    out = []
    for seg in (transcript or {}).get("segments") or []:
        text = (seg.get("text") or "").strip()
        ws = [w for w in (seg.get("words") or []) if w.get("start") is not None and w.get("end") is not None]
        if ws and not text:
            text = " ".join((w.get("w") or w.get("word") or "").strip() for w in ws).strip()
        if not text:
            continue
        a = float(ws[0]["start"]) if ws else float(seg.get("start", 0))
        b = float(ws[-1]["end"]) if ws else float(seg.get("end", 0))
        if b > a:
            out.append({"text": text, "start": round(a, 3), "end": round(b, 3)})
    return out


def translate_captions(lines: list[dict], src: str, dst: str) -> list[dict]:
    """Caption lines → the same lines in `dst` (bilingual captions). en↔hi can run on IndicTrans2 (free, on this CPU);
    every other language (and en↔hi when an AI key is set) is one LLM call."""
    from . import indictrans
    from .captions import SUB2_LANGS
    if src == dst:
        return [dict(ln) for ln in lines]
    eng = (os.getenv("TRANSLATE_ENGINE") or "auto").lower()
    if {src, dst} == {"en", "hi"} and (eng == "indictrans" or (eng == "auto" and not llm.available())) and indictrans.available():
        got = indictrans.translate([ln["text"] for ln in lines], src, dst)
        return [{**ln, "text": t} for ln, t in zip(lines, got) if t]
    if not llm.available():
        raise ValueError("Captions के अनुवाद के लिए API & Keys में GEMINI_API_KEY (या ANTHROPIC_API_KEY) डालें"
                         + (" — या server पर IndicTrans2 (WITH_INDICTRANS=1) चालू करें" if {src, dst} == {"en", "hi"} else ""))
    names = {"en": "English", "hi": "Hindi (Devanagari script)", "bn": "Bengali", "mr": "Marathi", "gu": "Gujarati", "pa": "Punjabi (Gurmukhi)",
             "ta": "Tamil", "te": "Telugu", "kn": "Kannada", "ml": "Malayalam", "ur": "Urdu", "es": "Spanish", "ar": "Arabic"}
    if dst not in SUB2_LANGS:
        raise ValueError("यह भाषा अभी नहीं")
    items = [{"i": i, "t": ln["text"]} for i, ln in enumerate(lines)]
    out: list[dict] = []
    for k in range(0, len(items), 120):          # long videos: a few calls, not one huge one
        part = items[k:k + 120]
        prompt = (f"Translate these caption lines of a video from {names.get(src, src)} into {names[dst]} for on-screen subtitles.\n"
                  "Rules: natural and short, easy to read in 2 seconds; keep the meaning; keep names and brand words; "
                  "do not merge or split lines; keep every `i`.\n"
                  'Reply as JSON: {"items": [{"i": 0, "t": "..."}]}\n\n' + json.dumps(part, ensure_ascii=False))
        res = llm.ask_json(prompt, system="You are a professional subtitle translator. Reply with JSON only.",
                           max_tokens=min(16000, 600 + sum(len(x["t"]) for x in part) * 4), timeout=180)
        got = {}
        for it in (res or {}).get("items", []) if isinstance(res, dict) else (res or []):
            try:
                if str(it.get("t") or "").strip():
                    got[int(it["i"])] = str(it["t"]).strip()
            except (TypeError, ValueError, KeyError, AttributeError):
                continue
        if len(got) < 0.8 * len(part):
            raise ValueError("AI translation पूरा नहीं आया — थोड़ी देर बाद फिर कोशिश करें")
        out.extend({**lines[x["i"]], "text": got[x["i"]]} for x in part if x["i"] in got)
    return out


def mix_voice_over(video, voice, out, *, duck: bool = True, start: float = 0.0, volume: float = 1.0) -> list[str]:
    """Montage / finished video + a voice (AI voice-over or the creator's own recording) → same picture, voice on top,
    its music ducked under the voice, loudness -14 LUFS. `start` = where in the video the voice begins, `volume` 0.2–3. → warnings."""
    from . import ffmpeg
    info = ffmpeg.probe(video)
    dur = float(info.get("duration") or 0)
    vdur = float(ffmpeg.probe(voice).get("duration") or 0)
    start = max(0.0, min(float(start or 0), max(0.0, dur - 0.5)))
    volume = max(0.2, min(3.0, float(volume or 1)))
    ms = int(round(start * 1000))
    v = (f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo" + (f",volume={volume:.2f}" if abs(volume - 1) > 0.01 else "")
         + (f",adelay={ms}|{ms}" if ms else "") + f",apad,atrim=0:{dur:.3f}")
    vdur += start
    if info.get("has_audio"):
        m = "[0:a]aformat=sample_rates=48000:channel_layouts=stereo"
        if duck:
            fc = (f"{v},asplit[vm][vs];{m}[mus];[mus][vs]sidechaincompress=threshold=0.02:ratio=12:attack=15:release=450:makeup=1[md];"
                  f"[md][vm]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[mx]")
        else:
            fc = f"{v}[vm];{m}[mus];[mus][vm]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[mx]"
    else:
        fc = f"{v}[mx]"
    fc += ";[mx]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]"
    ffmpeg.run(["-i", str(video), "-i", str(voice), "-filter_complex", fc, "-map", "0:v", "-map", "[a]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-t", f"{dur:.3f}", str(out)],
               label="voice-over mix")
    return [f"AI voice-over {vdur:.0f}s का है, वीडियो {dur:.0f}s — बाकी आवाज़ कट गई (montage लंबा करें)"] if vdur > dur + 0.5 else []


def cast_payload(cast: dict | None, lang: str) -> dict:
    """settings.render.voice_cast {name: {voice, description, pitch}} → {name: {voice: <voice dict>, pitch}}."""
    out: dict = {}
    for name, cfg in (cast or {}).items():
        name = str(name).strip()
        if not name or not isinstance(cfg, dict):
            continue
        try:
            v = resolve_voice(cfg.get("voice"), cfg.get("description"), lang, cfg.get("emotion"))
        except ValueError:
            continue
        try:
            pitch = max(-12.0, min(12.0, float(cfg.get("pitch") or 0)))
        except (TypeError, ValueError):
            pitch = 0.0
        out[name] = {"voice": v, "pitch": pitch}
    return out


def fixes_map(raw) -> dict:
    """Pronunciation fixes from settings: a dict, or text lines `word = spelling`."""
    if isinstance(raw, dict):
        return {str(k).strip(): str(v).strip() for k, v in raw.items() if str(k).strip() and str(v).strip()}
    out: dict = {}
    for line in str(raw or "").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            if k.strip() and v.strip():
                out[k.strip()] = v.strip()
    return out


def redo_payload(asset: dict, edits: list[dict], *, redo_all: bool = False) -> dict:
    """A finished dub + per-line edits → the payload of a new `dub` job that re-makes only what changed
    (every untouched line comes from the worker's line cache) and replaces the old track."""
    import random
    m = asset.get("meta") or {}
    segs = m.get("segments") or []
    if not segs:
        raise ValueError("इस voice track की lines नहीं मिलीं — नया voice-over बनाएँ")
    by_i = {int(e.get("i", -1)): e for e in edits if isinstance(e, dict)}
    lang = m.get("language") or "hi"
    out_segs: list[dict] = []
    changed = 0
    for seg in segs:
        i = int(seg.get("i", len(out_segs)))
        e = by_i.get(i, {})
        ns: dict = {"text": str(e.get("text") if e.get("text") is not None else seg.get("text") or "").strip()}
        if seg.get("slot_start") is not None and seg.get("slot_end") is not None:
            ns["start"], ns["end"] = float(seg["slot_start"]), float(seg["slot_end"])
        for k in ("speaker", "pause", "pitch", "voice", "seed"):
            if seg.get(k) is not None:
                ns[k] = seg[k]
        if e.get("pause") is not None:
            ns["pause"] = max(0.0, min(5.0, float(e["pause"])))
        if e.get("pitch") is not None:
            ns["pitch"] = max(-12.0, min(12.0, float(e["pitch"])))
        if e.get("voice") or e.get("description"):
            ns["voice"] = resolve_voice(e.get("voice"), e.get("description"), lang)
        if e.get("clear_voice"):
            ns.pop("voice", None)
        if e.get("redo") or redo_all or (e and ns["text"] != str(seg.get("text") or "").strip()):
            if e.get("redo") or redo_all:
                ns["seed"] = random.randint(1, 2 ** 30)
            changed += 1
        if ns["text"]:
            out_segs.append(ns)
    if not changed and not redo_all:
        raise ValueError("कोई बदलाव नहीं — text बदलें या “फिर बोलो” दबाएँ")
    return {"mode": m.get("mode") or "script", "language": lang, "source_language": m.get("source_language") or lang,
            "segments": out_segs, "total": m.get("total") or 0, "sig": m.get("sig"), "voice": m.get("voice") or {},
            "speed": m.get("speed", 1.0), "pitch": m.get("pitch", 0), "speakers": m.get("speakers") or {},
            "replace": asset["id"], "changed": changed}


def plan(project: dict, *, mode: str, language: str | None, script: str = "", effects: dict | None = None) -> dict:
    """→ {mode, language, source_language, segments, total, sig}. Raises ValueError with a Hindi message."""
    if mode not in MODES:
        raise ValueError("mode: revoice / dub / script")
    eff = effects or {}
    edl = {"duration": float((project.get("meta") or {}).get("duration") or 0), "cuts": [], **(project.get("edl") or {})}
    sig = timeline_sig(edl, eff)
    if mode == "script":
        from .tts import script_lines
        text = (script or "").strip()
        if len(text) < 3:
            raise ValueError("script लिखें या paste करें")
        if len(text) > 20000:
            raise ValueError("script बहुत लंबी है (20,000 अक्षर तक)")
        lang = language if language in LANGS else detect_lang(text)
        return {"mode": mode, "language": lang, "source_language": lang, "segments": script_lines(text), "total": 0, "sig": sig,
                "speakers_found": speakers_in(text)}
    tr = project.get("transcript") or {}
    if not (tr.get("segments") or []):
        raise ValueError("इस project में transcript नहीं है — “Script से voice-over” चुनें")
    lines, out_dur = transcript_lines(project, eff)
    if not lines:
        raise ValueError("कट के बाद बोलने को कुछ नहीं बचा")
    src = detect_lang(" ".join(ln["text"] for ln in lines[:40]), tr.get("language") or project.get("language"))
    if mode == "revoice":
        lang = src
    else:
        lang = language if language in LANGS else ("en" if src == "hi" else "hi")
        if lang == src:
            raise ValueError(f"transcript पहले से {LANGS[src]} में है — दूसरी भाषा चुनें, या “आवाज़ बदलें” mode लें")
        lines = translate(lines, src, lang)
    return {"mode": mode, "language": lang, "source_language": src, "segments": lines, "total": round(out_dur, 3), "sig": sig}
