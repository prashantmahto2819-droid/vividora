"""Pattern pipeline: topic + pattern → finished video waiting for approval.

    1 scene        LLM (engine/llm.py chain) writes scene JSON v1 following the pattern's structure and limits;
                   invalid → asked once more with the error list; no AI / still invalid → simple heuristic scenes
    2 voice        narration of every scene → one TTS track (engine/tts.py, voice from the pattern)
    3 timings      word times from TTS (or WhisperX via engine/align.py when switched on) → scene durations and
                   kinetic_text words
    4 look         pattern style (highlight, font, transitions, caption page size) + the channel's brand kit
                   (logo, colours, font, handle) + background music picked by mood (API side, themes.pick_music)
    5 render       renderers.render_scene with the pattern's engine (Remotion only for the owner); sidecar down →
                   FFmpeg engine in this worker
The API side (api/pattern_run_api.py) creates the project and queues the `pattern_video` job; the CPU worker runs
`handle_job` here; service.after_job hands the result to api/pattern_run_api.on_done, which saves the video as the
project's render and sets status review_output (the same approval state as autopilot / every render).

Pure parts (prompt, validation, heuristic, timings, brand) take plain dicts so tests need no server, no AI, no TTS.
"""

from __future__ import annotations

import copy
import json
import logging
import re
from pathlib import Path
from typing import Any, Callable

from . import scenejson

log = logging.getLogger("vividora.pattern")
ProgressFn = Callable[[float, str], None]

MAX_ASK_TOKENS = 4096
GAP = 0.25                      # silence between two spoken scenes (s)
PER_PAGE = {"word": 1, "one_word": 1, "hormozi": 2, "bold": 2, "karaoke": 3, "classic": 4, "subtitle": 5}
CTA_TEXT = {"hi": ("Follow करें", "ऐसी और videos के लिए", "Follow"), "en": ("Follow for more", "New videos every week", "Follow")}
_EMPH = re.compile(r"\*([^*\s][^*]*?)\*")

# compact contract for the LLM — the full spec is docs/scene-json.md / docs/scene-json.schema.json
SCHEMA_HINT = """Scene JSON v1 (return ONLY this JSON object, no prose, no markdown fences):
{"version": 1,
 "video": {"size": "1080x1920" | "1920x1080"},
 "scenes": [ {"type": <scene type>, "duration": <seconds 0.5-30>, "text": <on-screen text, max 400 chars>,
              "sub": <optional second line>, "say": <what the voice-over says in this scene>,
              "style": {"anim": "pop|fade|slide_up|typewriter|zoom|none", "position": "top|center|bottom", "size": "s|m|l|xl"},
              "transition": "cut|fade|slide"} ]}
Scene types: kinetic_text (words pop in as spoken), title_card (big heading + sub), callout (coloured box),
lower_third (name + title), cta (heading + sub + "button"), chart ({"chart": {"kind": "bar|line", "labels": [..],
"values": [numbers], "unit": "", "title": ""}}), image_kenburns ("image": path), video_clip ("video": path).
Rules: "say" is plain speech (mark at most 1-2 key words like *this*); "text" is short (it is read on screen);
use image/video paths ONLY from the asset list given; colours as #RRGGBB; no other keys."""

EXAMPLE = {"version": 1, "video": {"size": "1080x1920"}, "scenes": [
    {"type": "title_card", "duration": 2.5, "text": "सुबह 5 बजे उठने का राज़", "sub": "पूरा देखें", "say": "सुबह पाँच बजे उठने का *राज़* जानिए"},
    {"type": "kinetic_text", "duration": 4, "text": "पहला: रात को फ़ोन दूर रखें", "say": "पहला, रात को फ़ोन दूर रखें"},
    {"type": "cta", "duration": 3, "text": "Follow करें", "sub": "रोज़ नई आदत", "button": "Follow", "say": "ऐसी और बातों के लिए follow करें"}]}


# ---------------------------------------------------------------- prompt
def _size(pattern: dict) -> str:
    return scenejson.SIZE_ALIASES.get(str(pattern.get("size") or "9:16"), "1080x1920")


def _scene_type(t: Any) -> str:
    return t if t in scenejson.SCENE_TYPES else "kinetic_text"


def structure(pattern: dict) -> list[dict]:
    """The pattern's slots, cleaned: role, scene_type, max_words, duration_hint. Empty pattern → hook, 3 points, cta."""
    out = []
    for s in pattern.get("structure") or []:
        if not isinstance(s, dict):
            continue
        out.append({"role": str(s.get("role") or "point"), "scene_type": _scene_type(s.get("scene_type")),
                    "max_words": max(1, int(s.get("max_words") or 25)),
                    "duration_hint": float(s["duration_hint"]) if isinstance(s.get("duration_hint"), (int, float)) else None})
    if not out:
        out = [{"role": "hook", "scene_type": "title_card", "max_words": 12, "duration_hint": 3.0}] + \
              [{"role": "point", "scene_type": "kinetic_text", "max_words": 25, "duration_hint": 5.0} for _ in range(3)] + \
              [{"role": "cta", "scene_type": "cta", "max_words": 10, "duration_hint": 3.0}]
    return out[:scenejson.MAX_SCENES]


def build_prompt(pattern: dict, topic: str, *, notes: str = "", script: str = "", assets: list[str] | None = None,
                 errors: list[str] | None = None, previous: Any = None, hint: str = "") -> tuple[str, str]:
    """→ (system, prompt) for llm.ask_json."""
    lang = str(pattern.get("language") or "hi")
    lang_name = {"hi": "Hindi (Devanagari; common English words may stay in English — natural Hinglish)", "en": "English"}.get(lang, lang)
    slots = structure(pattern)
    lines = []
    for i, s in enumerate(slots, 1):
        about = f", about {s['duration_hint']:g} s" if s["duration_hint"] else ""
        lines.append(f"{i}. role={s['role']} → type {s['scene_type']}, at most {s['max_words']} spoken words{about}")
    style = pattern.get("style") or {}
    system = ("You write short social videos as Scene JSON v1 for a video renderer. You answer with one valid JSON object "
              "only. You follow the given structure exactly: same number of scenes, same order, same types.")
    parts = [
        f"Topic: {topic.strip()}",
        f"Pattern: {pattern.get('name') or pattern.get('id') or 'custom'} — {pattern.get('description') or ''}".strip(),
        f"Language of text and voice-over: {lang_name}",
        f"Video size: {_size(pattern)}; target length about {int(pattern.get('target_seconds') or 30)} s in total.",
        "Structure (one scene per line):", *lines,
    ]
    if style:
        parts.append("Style wishes: " + json.dumps({k: style[k] for k in style if k in ("caption_style", "transitions", "callout_style")},
                                                 ensure_ascii=False))
    if pattern.get("prompt_hints"):
        parts.append(f"Extra instructions from the creator: {str(pattern['prompt_hints']).strip()}")
    if notes:
        parts.append(f"Notes from the creator: {notes.strip()}")
    if hint:
        parts.append(f"What worked on this channel before (published videos' numbers): {hint.strip()[:600]}")
    if script:
        parts.append("Use this script as the voice-over (split it over the scenes, keep its words):\n" + script.strip())
    if assets:
        parts.append("Assets you may use (exact paths): " + ", ".join(assets[:20]))
    else:
        parts.append("No image/video assets: do not use image_kenburns or video_clip.")
    parts += [SCHEMA_HINT, "Example (shape only):", json.dumps(EXAMPLE, ensure_ascii=False)]
    if errors:
        parts += ["Your previous answer had these errors — fix all of them and return the full corrected JSON:",
                  *[f"- {e}" for e in errors[:30]]]
        if previous is not None:
            parts.append("Previous answer: " + json.dumps(previous, ensure_ascii=False)[:6000])
    return system, "\n".join(parts)


# ---------------------------------------------------------------- check against scene JSON + the pattern
def split_say(doc: dict) -> tuple[dict, list[str]]:
    """Take the voice-over lines (`say`, not a scene JSON key) out of the scenes → (pure scene JSON, narration per scene).
    A scene without `say` speaks its text (+ sub for cards); image/video without text stays silent."""
    d = copy.deepcopy(doc)
    narration = []
    for sc in d.get("scenes") or []:
        if not isinstance(sc, dict):
            narration.append("")
            continue
        say = sc.pop("say", None)
        if not isinstance(say, str) or not say.strip():
            say = " ".join(str(sc.get(k) or "") for k in ("text",) + (("sub",) if sc.get("type") in ("title_card",) else ())).strip()
        narration.append(say.strip())
    return d, narration


def _words(text: str) -> int:
    return len([w for w in _EMPH.sub(r"\1", text or "").split() if w.strip()])


def check(doc: Any, pattern: dict, narration: list[str] | None = None, assets: list[str] | None = None) -> list[str]:
    """Every problem that should go back to the LLM: scene JSON errors + the pattern's structure and word limits."""
    if not isinstance(doc, dict):
        return ["answer must be one JSON object (Scene JSON v1)"]
    errors, _ = scenejson.validate(doc)
    scenes = doc.get("scenes") if isinstance(doc.get("scenes"), list) else []
    slots = structure(pattern)
    if scenes and len(scenes) != len(slots):
        errors.append(f"scenes: pattern needs exactly {len(slots)} scenes ({', '.join(s['role'] for s in slots)}), got {len(scenes)}")
    narration = narration or []
    allowed = set(assets or [])
    for i, (sc, slot) in enumerate(zip(scenes, slots)):
        if not isinstance(sc, dict):
            continue
        said = narration[i] if i < len(narration) else str(sc.get("text") or "")
        if _words(said) > slot["max_words"] + max(2, slot["max_words"] // 5):
            errors.append(f"scenes[{i}] ({slot['role']}): at most {slot['max_words']} spoken words, got {_words(said)}")
        for k in ("image", "video"):
            if isinstance(sc.get(k), str) and sc[k] not in allowed:
                errors.append(f"scenes[{i}].{k}: '{sc[k]}' is not in the asset list")
    return errors


# ---------------------------------------------------------------- heuristic (no AI)
def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[।॥.!?])\s+|\n+", text or "")
    return [p.strip(" -•\t") for p in parts if p and p.strip(" -•\t")]


def _cut(text: str, n: int) -> str:
    w = text.split()
    return " ".join(w[:n]) if len(w) > n else text


def heuristic(pattern: dict, topic: str, *, notes: str = "", script: str = "") -> tuple[dict, list[str]]:
    """A simple valid scene JSON from the topic / script text, one scene per pattern slot → (doc, narration)."""
    lang = str(pattern.get("language") or "hi")[:2]
    cta_head, cta_sub, cta_btn = CTA_TEXT.get(lang, CTA_TEXT["en"])
    topic = (topic or "").strip() or ("आज का विषय" if lang == "hi" else "Today's topic")
    body = _sentences(script) or _sentences(notes) or [topic]
    slots = structure(pattern)
    content = [s for s in slots if s["role"] not in ("hook", "cta")]
    # spread the sentences over the content slots in order (several short sentences may share one slot)
    buckets: list[list[str]] = [[] for _ in content]
    for k, s in enumerate(body if script or notes else []):
        if buckets:
            buckets[min(len(buckets) - 1, k * len(buckets) // max(1, len(body)))].append(s)
    scenes, narration, ci = [], [], 0
    for slot in slots:
        t, n = slot["scene_type"], slot["max_words"]
        if t in ("image_kenburns", "video_clip", "chart"):
            t = "kinetic_text" if t != "chart" else "callout"
        if slot["role"] == "hook":
            say = _cut(topic, n)
            sc = {"type": t if t in ("title_card", "kinetic_text", "callout") else "title_card", "text": _cut(topic, 12)}
        elif slot["role"] == "cta":
            say = _cut(f"{cta_sub} — {cta_head}" if lang == "hi" else f"{cta_head}. {cta_sub}", n)
            sc = {"type": "cta", "text": cta_head, "sub": cta_sub, "button": cta_btn}
        else:
            txt = " ".join(buckets[ci]) if ci < len(buckets) and buckets[ci] else (body[ci % len(body)] if script or notes else topic)
            ci += 1
            say = _cut(txt, n)
            sc = {"type": t, "text": _cut(say, 40)}
            if t == "lower_third":
                sc["sub"] = _cut(topic, 8)
        if slot["duration_hint"]:
            sc["duration"] = round(max(0.5, min(30.0, slot["duration_hint"])), 2)
        scenes.append(sc)
        narration.append(say)
    return {"version": 1, "video": {"size": _size(pattern)}, "scenes": scenes}, narration


# ---------------------------------------------------------------- step 1: scene JSON
def _with_rig(doc: dict, nar: list[str], pattern: dict, rig: dict | None, heur: bool) -> tuple[dict, list[str]]:
    """Product rig given (3D product explainer): model3d slots get the model, shots, callouts, snapshots."""
    if rig is None:
        return doc, nar
    from . import product3d
    if heur:
        nar = product3d.heuristic_narration(pattern, rig, nar)
    return product3d.fill_scenes(doc, pattern, rig, nar), nar


def make_scene(pattern: dict, topic: str, *, notes: str = "", script: str = "", assets: list[str] | None = None,
               ask: Callable | None = None, hint: str = "", rig: dict | None = None) -> dict:
    """→ {doc, narration, source: llm|llm_retry|heuristic, warnings, errors}. `ask` defaults to llm.ask_json.
    `rig` (engine/product3d, pattern already prepare_pattern-ed) fills the model3d scenes before the check."""
    from . import llm
    warnings: list[str] = []
    if ask is None:
        if not llm.available():
            doc, nar = _with_rig(*heuristic(pattern, topic, notes=notes, script=script), pattern, rig, True)
            return {"doc": doc, "narration": nar, "source": "heuristic", "warnings": ["AI नहीं मिला — सादे नियम से scenes बने (no AI configured)"], "errors": []}
        ask = llm.ask_json
    errors: list[str] = []
    previous = None
    for attempt in (0, 1):
        system, prompt = build_prompt(pattern, topic, notes=notes, script=script, assets=assets,
                                      errors=errors if attempt else None, previous=previous if attempt else None, hint=hint)
        try:
            ans = ask(prompt, system=system, max_tokens=MAX_ASK_TOKENS)
        except Exception as e:  # noqa: BLE001 — an AI hiccup never stops the video
            log.warning("pattern LLM call failed: %s", e)
            ans = None
        if ans is None:
            break
        if isinstance(ans, str):
            try:
                ans = scenejson.parse(ans)
            except scenejson.SceneError as e:
                errors, previous = e.errors, ans
                continue
        if isinstance(ans, dict) and "scenes" not in ans and isinstance(ans.get("scene"), dict):
            ans = ans["scene"]                     # some models wrap the answer
        if isinstance(ans, dict):
            ans.setdefault("version", 1)
        doc, nar = split_say(ans) if isinstance(ans, dict) else (ans, [])
        if isinstance(doc, dict) and isinstance(doc.get("scenes"), list):
            doc, nar = _with_rig(doc, nar, pattern, rig, False)
        errors = check(doc, pattern, nar, assets)
        if not errors:
            doc.setdefault("video", {})["size"] = _size(pattern)
            return {"doc": doc, "narration": nar, "source": "llm_retry" if attempt else "llm", "warnings": warnings, "errors": []}
        previous = ans
        log.info("pattern scene JSON invalid (attempt %d): %s", attempt + 1, errors[:5])
    doc, nar = _with_rig(*heuristic(pattern, topic, notes=notes, script=script), pattern, rig, True)
    why = "AI ने सही scene JSON नहीं दिया" if errors else "AI जवाब नहीं दे रहा"
    warnings.append(f"{why} — सादे नियम से scenes बने ({'; '.join(errors[:3])})" if errors else f"{why} — सादे नियम से scenes बने")
    return {"doc": doc, "narration": nar, "source": "heuristic", "warnings": warnings, "errors": errors}


# ---------------------------------------------------------------- hook variants (Phase 10: reach loop)
# The first seconds decide reach. A pattern may ask for 2–3 opening hooks per run (pattern.hook_variants): the LLM
# writes alternatives of the FIRST scene (text/sub + its `say` line) in different hook styles. Variant 0 (the normal
# answer) is rendered; the others are stored as scene JSON and the creator can pick one at approval time — the API
# then re-renders with that hook (scene_override: no new LLM call, only voice + render). Which style performed best
# is learned per channel in engine/pattern_stats.py.
HOOK_STYLES = {"question": "सवाल (question)", "number": "संख्या / आँकड़ा (number)", "bold_claim": "दावा (bold claim)",
               "curiosity": "राज़ / curiosity gap", "pain_point": "दर्द / गलती (pain point)", "story": "कहानी (story)",
               "other": "दूसरा"}
_Q = ("क्या", "क्यों", "कैसे", "कौन", "कब", "कितना", "?", "why", "how", "what", "who", "did you")
_NUMW = re.compile(r"\d|\b(एक|दो|तीन|चार|पाँच|पांच|सात|दस|सौ|हज़ार|लाख|करोड़|one|two|three|five|ten)\b", re.I)
_CUR = ("राज़", "राज", "सीक्रेट", "secret", "कोई नहीं बताता", "nobody", "सच", "truth", "छुपा", "hidden")
_PAIN = ("गलती", "ग़लती", "mistake", "मत", "never", "कभी नहीं", "बर्बाद", "नुकसान", "stop", "बंद करें")
_STORY = ("एक बार", "कहानी", "story", "जब मैं", "one day", "मैंने")


def classify_hook(text: str) -> str:
    """A rough style of an opening line (rules, no AI) — used when the LLM gives no style and for old videos."""
    t = (text or "").lower()
    if not t.strip():
        return "other"
    if any(k in t for k in _STORY):
        return "story"
    if any(k in t for k in _Q):
        return "question"
    if any(k in t for k in _PAIN):
        return "pain_point"
    if any(k in t for k in _CUR):
        return "curiosity"
    if _NUMW.search(t):
        return "number"
    return "bold_claim"


def hook_count(pattern: dict, override: Any = None) -> int:
    v = override if override not in (None, "") else pattern.get("hook_variants")
    try:
        return max(1, min(3, int(v or 1)))
    except (TypeError, ValueError):
        return 1


def hook_prompt(pattern: dict, topic: str, first: dict, say: str, n: int, *, hint: str = "") -> tuple[str, str]:
    """→ (system, prompt) asking for n alternative openings of scene 1 (same type, other hook styles)."""
    slot = structure(pattern)[0]
    lang = str(pattern.get("language") or "hi")
    own = classify_hook(f"{first.get('text') or ''} {say}")
    system = "You write scroll-stopping opening hooks for short social videos. You answer with one valid JSON object only."
    parts = [f"Topic: {topic.strip()}",
             f"Language: {'Hindi (Devanagari; natural Hinglish allowed)' if lang != 'en' else 'English'}",
             f"Current opening scene (type {first.get('type')}): text={json.dumps(first.get('text') or '', ensure_ascii=False)}, "
             f"say={json.dumps(say, ensure_ascii=False)} (style: {own})",
             f"Write {n} DIFFERENT alternative openings for this same scene. Each uses another hook style from: "
             + ", ".join(k for k in HOOK_STYLES if k not in ("other", own)) + ".",
             f"Rules: \"say\" at most {slot['max_words']} spoken words, \"text\" short (max 12 words, read on screen), "
             "promise only what the video delivers, no clickbait lies.",
             'Return: {"variants": [{"style": "<style>", "text": "...", "sub": "<optional>", "say": "..."}]}']
    if hint:
        parts.append(f"What worked on this channel before: {hint.strip()[:400]}")
    return system, "\n".join(parts)


def _variant(first: dict, say: str, style: str, k: int, source: str) -> dict:
    return {"id": k, "style": style if style in HOOK_STYLES else classify_hook(f"{first.get('text') or ''} {say}"),
            "scene": first, "say": say, "source": source}


def parse_hook_variants(ans: Any, pattern: dict, doc: dict, narration: list[str], n: int) -> list[dict]:
    """LLM answer → up to n alternative variants (ids 1..), each checked like scene 1 (scene JSON + word limit)."""
    items = ans.get("variants") if isinstance(ans, dict) else ans if isinstance(ans, list) else None
    if not isinstance(items, list) or not doc.get("scenes"):
        return []
    first = doc["scenes"][0]
    slot = structure(pattern)[0]
    out, seen = [], {str(first.get("text") or "").strip()}
    for it in items:
        if not isinstance(it, dict):
            continue
        text = str(it.get("text") or "").strip()[:scenejson.MAX_TEXT]
        say = str(it.get("say") or text).strip()
        if not text or text in seen or _words(say) > slot["max_words"] + max(2, slot["max_words"] // 5):
            continue
        sc = {k: v for k, v in first.items() if k not in ("words",)}
        sc["text"] = text
        if it.get("sub"):
            sc["sub"] = str(it["sub"]).strip()[:scenejson.MAX_TEXT]
        else:
            sc.pop("sub", None)
        test = {**doc, "scenes": [sc, *doc["scenes"][1:]]}
        if scenejson.validate(test)[0]:
            continue
        seen.add(text)
        out.append(_variant(sc, say, str(it.get("style") or ""), len(out) + 1, "llm"))
        if len(out) >= n:
            break
    return out


def heuristic_hooks(pattern: dict, topic: str, doc: dict, n: int) -> list[dict]:
    """No AI: rule-made openings (question / curiosity / number) from the topic."""
    lang = str(pattern.get("language") or "hi")[:2]
    first = doc["scenes"][0]
    t = _cut((topic or "").strip(" ?।.") or "यह", 10)
    own = classify_hook(str(first.get("text") or ""))
    cands = ([("question", f"क्या आप जानते हैं {t}?", f"क्या आप जानते हैं — {t}?"),
              ("curiosity", f"{t} — इसका राज़", f"{t} का असली राज़ कोई नहीं बताता"),
              ("pain_point", f"{t}: यह गलती मत करना", f"{t} में ज़्यादातर लोग यही गलती करते हैं")] if lang == "hi" else
             [("question", f"Did you know this about {t}?", f"Did you know this about {t}?"),
              ("curiosity", f"{t}: the part nobody tells you", f"Here is what nobody tells you about {t}"),
              ("pain_point", f"Stop making this {t} mistake", f"Most people get {t} wrong")])
    out = []
    for style, text, say in cands:
        if style == own:
            continue
        sc = {k: v for k, v in first.items() if k not in ("words", "sub")}
        sc["text"] = text[:scenejson.MAX_TEXT]
        out.append(_variant(sc, _cut(say, structure(pattern)[0]["max_words"]), style, len(out) + 1, "heuristic"))
        if len(out) >= n:
            break
    return out


def make_hook_variants(pattern: dict, topic: str, doc: dict, narration: list[str], n: int, *,
                       ask: Callable | None = None, hint: str = "", use_ai: bool = True) -> list[dict]:
    """→ [variant 0 (the rendered one), alternatives…] (n in total when possible); [] when n < 2.
    variant = {id, style, scene (scene 1 as scene JSON), say, source: original|llm|heuristic}."""
    from . import llm
    if n < 2 or not doc.get("scenes"):
        return []
    first, say = doc["scenes"][0], (narration[0] if narration else "")
    base = [_variant(copy.deepcopy(first), say, "", 0, "original")]
    alts: list[dict] = []
    if ask is None and use_ai and llm.available():
        ask = llm.ask_json
    if ask is not None:
        system, prompt = hook_prompt(pattern, topic, first, say, n - 1, hint=hint)
        try:
            alts = parse_hook_variants(ask(prompt, system=system, max_tokens=1200), pattern, doc, narration, n - 1)
        except Exception as e:  # noqa: BLE001 — variants are a bonus, never a lost video
            log.warning("hook variants LLM failed: %s", e)
    if len(alts) < n - 1:
        more = heuristic_hooks(pattern, topic, doc, n - 1)
        have = {a["style"] for a in alts} | {base[0]["style"]}
        for m in more:
            if len(alts) >= n - 1:
                break
            if m["style"] not in have:
                alts.append({**m, "id": len(alts) + 1})
                have.add(m["style"])
    return base + alts


def apply_hook(doc: dict, narration: list[str], variant: dict) -> tuple[dict, list[str]]:
    """Scene 1 + its voice line replaced by the variant → (doc, narration) — the input of a re-render."""
    d = copy.deepcopy(doc)
    nar = list(narration)
    if d.get("scenes") and isinstance(variant.get("scene"), dict):
        d["scenes"][0] = copy.deepcopy(variant["scene"])
        if nar:
            nar[0] = str(variant.get("say") or variant["scene"].get("text") or "")
        else:
            nar = [str(variant.get("say") or "")]
    return d, nar


# ---------------------------------------------------------------- per-platform metadata
PLATFORM_PRESETS = {"9:16": [("youtube", "yt-short"), ("instagram", "ig-reel"), ("facebook", "fb-reel")],
                    "16:9": [("youtube", "yt-long"), ("facebook", "fb-reel")]}


def platform_metadata(project: dict, pattern: dict, *, hook: str = "") -> dict:
    """Title / description / hashtags per platform with the offline helpers (engine/metadata heuristic + finalize,
    engine/platform_rules limits). No AI call: this runs when the job finishes, inside the database transaction;
    the publish screen's ✨ button still asks the AI (metadata.suggest) when wanted. → {preset: {platform, title,
    description, tags, hashtags, warnings}}."""
    from . import metadata, platform_rules
    size = str(pattern.get("size") or "9:16")
    p = {**project, "meta": {**(project.get("meta") or {})}}
    out: dict[str, dict] = {}
    for platform, preset in PLATFORM_PRESETS.get(size, PLATFORM_PRESETS["9:16"]):
        try:
            md = metadata.finalize(metadata.heuristic(p, platform, preset), p, platform, preset)
        except Exception as e:  # noqa: BLE001
            log.warning("platform metadata %s: %s", preset, e)
            continue
        rule = platform_rules.RULES.get(preset, {})
        title = str(md.get("title") or project.get("title") or "")
        if hook and preset != "yt-long" and len(title) < 20:
            title = f"{title} — {hook}".strip(" —")
        title = title[: int(rule.get("title") or 100)]
        desc = str(md.get("description") or "")
        if rule.get("caption"):
            desc = desc[: int(rule["caption"])]
        tags = re.findall(r"#[\wऀ-ॿ]+", desc)
        warn = [f["msg"] for f in platform_rules.check({"meta": {"duration": (project.get("meta") or {}).get("duration") or 0}},
                                                       {"hook": {"text": hook or title}}, [preset],
                                                       {preset: {"title": title, "description": desc}})
                if f["level"] != "tip" and f["preset"] == preset]
        out[preset] = {"platform": platform, "label": rule.get("label", preset), "title": title, "description": desc,
                       "tags": list(md.get("tags") or [])[:25], "hashtags": tags[: int(rule.get("hashtags") or 5)],
                       "warnings": warn[:3]}
    return out


# ---------------------------------------------------------------- step 2–3: voice + timings
def voice_for(pattern: dict) -> dict:
    """The pattern's voice preset (engine/tts.VOICE_PRESETS), else a local voice of the pattern's language."""
    from . import tts
    lang = str(pattern.get("language") or "hi")[:2]
    want = (pattern.get("voice") or {}).get("preset")
    v = tts.voice_preset(want) if want else None
    if v:
        return dict(v)
    local = [x for x in tts.VOICE_PRESETS if x.get("lang") == lang and not x.get("cloud")] or \
            [x for x in tts.VOICE_PRESETS if not x.get("cloud")]
    for x in local:
        if tts.engine_ready(x.get("engine") or "parler"):
            return dict(x)
    return dict(local[0]) if local else {"engine": "kokoro"}


def tts_payload(pattern: dict, doc: dict, narration: list[str]) -> tuple[dict, list[int]]:
    """build_track payload: one segment per spoken scene; the pause after a line leaves room for the silent scenes
    that follow it. → (payload, scene index of every segment)."""
    scenes = doc.get("scenes") or []
    segs, idx = [], []
    for i, say in enumerate(narration):
        if not say.strip():
            if segs:      # silent scene: its own length is added to the pause of the line before it
                segs[-1]["pause"] += float(scenes[i].get("duration") or scenejson.DEFAULT_DUR.get(scenes[i].get("type"), 3.0))
            continue
        segs.append({"text": say, "pause": GAP})
        idx.append(i)
    v = pattern.get("voice") or {}
    return {"mode": "script", "language": str(pattern.get("language") or "hi")[:2], "voice": voice_for(pattern),
            "speed": float(v.get("speed") or 1.0), "segments": segs}, idx


def _emphasised(say: str) -> set[str]:
    return {w.strip(".,!?।") for m in _EMPH.findall(say or "") for w in m.split()}


def apply_timings(doc: dict, narration: list[str], segments: list[dict], idx: list[int], total: float) -> dict:
    """Spoken scenes last from their line's start until the next line (silent scenes keep their own length); the
    first scene starts at 0, the last one ends with the voice. kinetic_text gets the real word times."""
    d = copy.deepcopy(doc)
    scenes = d["scenes"]
    by_scene = {i: s for i, s in zip(idx, segments)}
    if not by_scene:
        return d
    starts: dict[int, float] = {}
    cursor = 0.0
    for i, sc in enumerate(scenes):
        starts[i] = cursor
        seg = by_scene.get(i)
        if seg is None:
            cursor += float(sc.get("duration") or scenejson.DEFAULT_DUR.get(sc.get("type"), 3.0))
            continue
        nxt = next((j for j in range(i + 1, len(scenes)) if j in by_scene), None)
        if nxt is None:
            # the last line: to the end of the voice track — or, when silent scenes follow, a short gap after it
            end = float(seg["end"]) + GAP if i + 1 < len(scenes) else max(total, float(seg["end"]) + 0.3)
        elif nxt == i + 1:
            end = float(by_scene[nxt]["start"])
        else:
            end = float(seg["end"]) + GAP
        sc["duration"] = round(max(scenejson.MIN_SCENE, end - cursor), 3)
        if sc.get("type") in scenejson.WORDS_TYPES:
            emph = _emphasised(narration[i])
            words = []
            for w in (seg.get("words") or [])[:scenejson.MAX_WORDS]:
                t = max(0.0, float(w["start"]) - cursor)
                word = str(w["w"])[:60]
                words.append({"w": word, "t": round(t, 3), "d": round(max(0.05, float(w["end"]) - float(w["start"])), 3),
                              **({"e": True} if word.strip(".,!?।*") in emph else {})})
            if words:
                sc["words"] = words
                if not sc.get("text"):
                    sc["text"] = " ".join(x["w"] for x in words)[:scenejson.MAX_TEXT]
        cursor += sc["duration"]
    return d


def transcript_from(segments: list[dict], language: str) -> dict:
    segs = [{"id": i, "start": s["start"], "end": s["end"], "text": s.get("text", ""),
             "words": [{"w": w["w"], "start": w["start"], "end": w["end"]} for w in s.get("words") or []]}
            for i, s in enumerate(segments)]
    return {"language": language, "segments": segs, "text": " ".join(s["text"] for s in segs), "source": "pattern_tts"}


# ---------------------------------------------------------------- step 4: look
def apply_style(doc: dict, pattern: dict) -> dict:
    """The pattern's style: highlight colour, font, transitions, caption page size (from caption_style)."""
    d = copy.deepcopy(doc)
    st = pattern.get("style") or {}
    hl = st.get("highlight_color")
    font = st.get("font")
    trans = st.get("transitions")
    per = PER_PAGE.get(str(st.get("caption_style") or "").lower())
    brand = d.setdefault("video", {}).setdefault("brand", {})
    if isinstance(hl, str) and scenejson._HEX.match(hl):
        brand.setdefault("colors", {})["primary"] = hl
    if isinstance(font, str) and font in scenejson.FONTS:
        brand["fonts"] = {"heading": font, "body": font}
    for k, sc in enumerate(d.get("scenes") or []):
        if k and trans in scenejson.TRANSITIONS and "transition" not in sc:
            sc["transition"] = trans
        if per and sc.get("type") == "kinetic_text":
            sc.setdefault("style", {})["per_page"] = per
        if st.get("callout_style") == "plain" and sc.get("type") == "callout":
            sc.setdefault("style", {})["box"] = False
    if not brand:
        d["video"].pop("brand")
    return d


def apply_brand(doc: dict, brand: dict | None, *, logo: str | None = None) -> dict:
    """The channel's brand kit (Settings → Brand kit: primary = text colour, highlight, font, name / handle, logo)
    wins over the pattern's colours — it is the channel's identity."""
    d = copy.deepcopy(doc)
    b = brand or {}
    if not b and not logo:
        return d
    out = d.setdefault("video", {}).setdefault("brand", {})
    cols = out.setdefault("colors", {})
    for src, dst in (("highlight", "primary"), ("primary", "text"), ("secondary", "secondary"), ("accent", "accent"), ("bg", "bg")):
        v = b.get(src)
        if isinstance(v, str) and scenejson._HEX.match(v):
            cols[dst] = v
    if not cols:
        out.pop("colors")
    if isinstance(b.get("font"), str) and b["font"] in scenejson.FONTS:
        out["fonts"] = {"heading": b["font"], "body": b["font"]}
    name = b.get("handle") or b.get("name")
    if isinstance(name, str) and name.strip():
        out["handle" if name.strip().startswith("@") else "name"] = name.strip()[:60]
    if logo:
        out["logo"] = logo
        if b.get("watermark_pos") in scenejson.LOGO_POS:
            out["logo_pos"] = b["watermark_pos"]
    return d


def with_audio(doc: dict, pattern: dict, *, voice: str | None, voice_duration: float | None, music: str | None) -> dict:
    d = copy.deepcopy(doc)
    a = d.setdefault("audio", {})
    if voice:
        a["voice"] = voice
        if voice_duration:
            a["voice_duration"] = round(float(voice_duration), 3)
    if music:
        a["music"] = music
        a["duck"] = bool((pattern.get("music") or {}).get("ducking", True))
        a.setdefault("music_volume", 0.22)
    if not a:
        d.pop("audio")
    return d


def ffmpeg_safe(doc: dict) -> dict:
    """FFmpeg cannot draw charts: a chart becomes a callout with its title (so the fallback still renders)."""
    d = copy.deepcopy(doc)
    for sc in d.get("scenes") or []:
        if sc.get("type") == "chart":
            ch = sc.pop("chart", {}) or {}
            sc["type"] = "callout"
            sc["text"] = str(sc.get("text") or ch.get("title") or " · ".join(f"{l} {v}" for l, v in zip(ch.get("labels") or [], ch.get("values") or [])) or "—")[:scenejson.MAX_TEXT]
            for k in ("words",):
                sc.pop(k, None)
    return d


# ---------------------------------------------------------------- step 5: render
def render(doc_shared: dict, doc_local: dict, out: Path, *, engine: str | None, user: dict | None,
           on_progress: ProgressFn | None = None, render_fn: Callable | None = None) -> dict:
    """Sidecar engines (Revideo / Remotion) read files from the shared /media volume (`doc_shared` paths); when the
    sidecar is down the FFmpeg engine renders here with this worker's local copies (`doc_local`). Remotion is only
    for the owner — anyone else (or a worker that cannot confirm it) gets Revideo, with a warning."""
    from . import renderers
    rf = render_fn or renderers.render_scene
    warnings: list[str] = []
    name = (engine or "").strip().lower() or None
    if name == "remotion" and not renderers.allowed("remotion", user)[0]:
        warnings.append("Remotion सिर्फ़ owner के लिए — Revideo से बनाया (Remotion is owner-only; used Revideo)")
        name = "revideo"
    if name in (None, "auto"):
        try:
            name = renderers.choose(name, user).name
        except renderers.RenderError:
            name = "revideo"
    if name not in (None, "ffmpeg") and "model3d" in scenejson.types_used(doc_shared) \
            and "model3d" not in renderers.get(name).types:
        warnings.append(renderers.MODEL3D_FALLBACK_MSG)
        name = "ffmpeg"
    if name != "ffmpeg":
        try:
            res = rf(doc_shared, out, user=user, engine=name, on_progress=on_progress, fallback=False)
            res["warnings"] = warnings + list(res.get("warnings") or [])
            return res
        except renderers.EngineNotAllowed as e:
            warnings.append(f"{name}: {str(e)[:160]} — FFmpeg से बनाया")
        except renderers.EngineUnavailable as e:
            warnings.append(f"{name} उपलब्ध नहीं था, FFmpeg से बनाया ({name} unavailable, rendered with FFmpeg): {str(e)[:160]}")
    res = rf(ffmpeg_safe(doc_local), out, user=user, engine="ffmpeg", on_progress=on_progress, fallback=False)
    res["warnings"] = warnings + list(res.get("warnings") or [])
    res["fell_back"] = name != "ffmpeg"
    return res


# ---------------------------------------------------------------- 3D product explainer (model3d)
def _rig_local_files(rig: dict, work: Path, fetch_library: Callable | None, warnings: list[str]) -> dict[str, str]:
    """Worker: local copies of the rig's model + snapshot PNGs → {shared path: local path}."""
    from . import product3d
    out: dict[str, str] = {}
    if not fetch_library:
        return out
    files = product3d.rig_files(rig) + ([rig["model"]] if isinstance(rig.get("model"), dict) else [])
    missing = 0
    for f in files:
        if not f.get("id") or not f.get("path"):
            continue
        try:
            local = fetch_library(f["id"], work / "lib" / f"m3d_{f['id'][:8]}{Path(str(f['path'])).suffix}")
        except Exception as e:  # noqa: BLE001
            log.warning("rig file %s missing: %s", f.get("id"), e)
            local = None
        if local:
            out[f["path"]] = str(local)
        else:
            missing += 1
    if missing:
        warnings.append(f"3D model / snapshot की {missing} फ़ाइल नहीं मिली — उन shots में सादा background")
    return out


def _blender_clips(doc_local: dict, doc_shared: dict, total: float | None, work: Path, share: Callable | None,
                   warnings: list[str], prog: ProgressFn) -> tuple[dict, dict]:
    """BLENDER_BIN set: Blender renders every model3d scene to a clip; both docs get kinetic_text over the clip."""
    from . import blender3d
    if not blender3d.ready():
        return doc_local, doc_shared
    try:
        nl = scenejson.normalize(doc_local, voice_duration=total)
        clips = blender3d.prerender(nl, work / "m3d", glb_for=lambda a: Path(a) if Path(a).is_file() else None,
                                    on_progress=lambda f, m: prog(0.6 + 0.02 * f, m))
        if not clips:
            return doc_local, doc_shared
        ns = scenejson.normalize(doc_shared, voice_duration=total)
        shared = {k: (share(Path(v), "model3d_clip") if share else v) for k, v in clips.items()}
        return blender3d.swap_clips(nl, clips), blender3d.swap_clips(ns, shared)
    except Exception as e:  # noqa: BLE001 — Blender trouble: the snapshot fallback still makes the video
        if type(e).__name__ == "Cancelled":
            raise
        log.warning("blender model3d failed: %s", e)
        warnings.append(f"Blender 3D render नहीं हुआ — snapshots से बनाया ({type(e).__name__}: {str(e)[:140]})")
        return doc_local, doc_shared


# ---------------------------------------------------------------- the whole job
def produce(payload: dict, work: Path, *, on_progress: ProgressFn | None = None,
            fetch_library: Callable[[str, Path], Path | None] | None = None,
            share: Callable[[Path, str], str | None] | None = None,
            ask: Callable | None = None, build_track: Callable | None = None, align_fn: Callable | None = None,
            render_fn: Callable | None = None) -> dict:
    """payload: {pattern, topic, notes?, script?, assets?[path], brand?{…}, logo?{id, path}, music?{id, path},
    engine?, user?, rig?{product rig + model{id, path}} (3D product explainer, engine/product3d.py)} → {path (local mp4), scene, narration, transcript, voice (local), source, engine, warnings}.

    fetch_library(item_id, dest) → local copy of a library file (worker); share(local_path, kind) → its path on the
    shared /media volume (the worker uploads it) — None means: same path for both (API process / tests)."""
    from . import align, tts
    prog = on_progress or (lambda f, m: None)
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    pattern = dict(payload.get("pattern") or {})
    lang = str(pattern.get("language") or "hi")[:2]
    topic = str(payload.get("topic") or "").strip()
    assets = [a for a in (payload.get("assets") or []) if isinstance(a, str)]
    warnings: list[str] = list(payload.get("warnings") or [])
    rig = payload.get("rig") if isinstance(payload.get("rig"), dict) else None
    if rig is not None or any(isinstance(s, dict) and s.get("scene_type") == "model3d" for s in pattern.get("structure") or []):
        from . import product3d
        pattern = product3d.prepare_pattern(pattern, rig)     # one model3d scene per named part (3D explainer)

    hint = str(payload.get("reach_hint") or "")
    override = payload.get("scene_override") if isinstance(payload.get("scene_override"), dict) else None
    variants: list[dict] = [v for v in payload.get("hook_variants") or [] if isinstance(v, dict)]
    chosen = int(payload.get("hook_variant") or 0)
    if override and isinstance(override.get("doc"), dict) and not scenejson.validate(override["doc"])[0]:
        # re-render with the hook the creator picked at approval: same scenes, no new AI call
        prog(0.03, "चुने हुए hook से फिर से बन रही है")
        sc = {"doc": copy.deepcopy(override["doc"]), "narration": [str(x) for x in override.get("narration") or []],
              "source": str(override.get("source") or "llm"), "warnings": []}
    else:
        prog(0.03, "AI से scenes लिखे जा रहे हैं")
        sc = make_scene(pattern, topic, notes=str(payload.get("notes") or ""), script=str(payload.get("script") or ""),
                        assets=assets, ask=ask, hint=hint, rig=rig)
        chosen = 0
        n = hook_count(pattern, payload.get("hook_variants_n"))
        if n > 1:
            prog(0.12, f"{n} hook बन रहे हैं")
            # the AI already failed for the scenes → rule-made hooks only (no second wasted call)
            variants = make_hook_variants(pattern, topic, sc["doc"], sc["narration"], n, ask=ask, hint=hint,
                                          use_ai=ask is not None or sc["source"] != "heuristic")
    warnings += sc["warnings"]
    doc, narration = sc["doc"], sc["narration"]
    if narration and not narration[0].strip():
        narration[0] = topic                      # the voice starts with the first scene
    base = {"doc": copy.deepcopy(doc), "narration": list(narration), "source": sc["source"]}
    doc = apply_style(doc, pattern)

    # voice-over → timings
    prog(0.2, "आवाज़ बन रही है")
    voice_local, total, transcript = None, None, None
    try:
        tp, idx = tts_payload(pattern, doc, narration)
        if tp["segments"]:
            tr = (build_track or tts.build_track)(tp, work / "tts", lambda f, m: prog(0.2 + 0.35 * f, m))
            voice_local, total = Path(tr["path"]), float(tr["duration"])
            transcript = transcript_from(tr["segments"], lang)
            refined, moved = (align_fn or align.refine)(transcript, voice_local, lang)
            if moved:
                transcript = refined
            segs = [{**s, "words": t["words"]} for s, t in zip(tr["segments"], transcript["segments"])]
            doc = apply_timings(doc, narration, segs, idx, total)
    except Exception as e:  # noqa: BLE001 — no voice is a warning, not a lost video
        if type(e).__name__ == "Cancelled":       # the creator pressed ✕ (engine/ffmpeg.Cancelled): stop, don't go on
            raise
        log.warning("pattern TTS failed: %s", e)
        warnings.append(f"आवाज़ नहीं बनी — video बिना voice-over के ({type(e).__name__}: {str(e)[:140]})")
        voice_local, total, transcript = None, None, None

    # brand kit + music: local copies for FFmpeg, shared paths for the sidecar
    prog(0.58, "brand kit और music")
    loc: dict[str, str | None] = {"logo": None, "music": None}
    shr: dict[str, str | None] = {"logo": None, "music": None}
    for key in ("logo", "music"):
        item = payload.get(key) or {}
        if not item:
            continue
        shr[key] = item.get("path")
        local = None
        if fetch_library and item.get("id"):
            try:
                local = fetch_library(item["id"], work / "lib" / f"{key}_{item['id'][:8]}{Path(str(item.get('path') or '')).suffix}")
            except Exception as e:  # noqa: BLE001
                log.warning("library %s %s missing: %s", key, item.get("id"), e)
        loc[key] = str(local) if local else (item.get("path") if not fetch_library else None)
        if not loc[key]:
            warnings.append(f"{'logo' if key == 'logo' else 'music'} की फ़ाइल नहीं मिली — उसके बिना")
    m3d_map = _rig_local_files(rig, work, fetch_library, warnings) if rig else {}
    voice_shared = None
    if voice_local is not None:
        voice_shared = share(voice_local, "pattern_voice") if share else str(voice_local)
    brand = payload.get("brand") or {}
    base_doc = doc

    def build(paths: dict, voice: str | None) -> dict:
        d = apply_brand(base_doc, brand, logo=paths["logo"])
        return with_audio(d, pattern, voice=voice, voice_duration=total, music=paths["music"])

    doc_local = build(loc, str(voice_local) if voice_local else None)
    doc_shared = build(shr, voice_shared)
    if m3d_map:
        from . import product3d
        doc_local = product3d.localize(doc_local, m3d_map)
    if rig and "model3d" in scenejson.types_used(doc_local):
        doc_local, doc_shared = _blender_clips(doc_local, doc_shared, total, work, share, warnings, prog)
    norm, _w = scenejson.prepare(doc_shared, voice_duration=total)

    prog(0.62, "video render हो रही है")
    out = work / "pattern.mp4"
    res = render(doc_shared, doc_local, out, engine=payload.get("engine") or pattern.get("engine"), user=payload.get("user"),
                 on_progress=lambda f, m: prog(0.62 + 0.36 * f, m), render_fn=render_fn)
    warnings += [w for w in res.get("warnings") or [] if w not in warnings]
    return {"path": res.get("path") or str(out), "engine": res.get("engine"), "fell_back": bool(res.get("fell_back")),
            "duration": res.get("duration") or norm["video"]["duration"], "scene": norm, "narration": narration,
            "transcript": transcript, "voice": str(voice_local) if voice_local else None, "source": sc["source"],
            "base": base, "hook_variants": variants, "hook_variant": chosen, "warnings": warnings}


def handle_job(client, job: dict, work: Path, on_progress: ProgressFn | None = None) -> dict:
    """The `pattern_video` job on the CPU worker: produce the video, upload it as the project's render."""
    pl = job.get("payload") or {}
    shared: dict[str, str] = {}

    def share(path: Path, kind: str) -> str:
        up = client.upload(job["id"], path, kind)
        shared[kind] = up["path"]
        return up["path"]

    r = produce(pl, work, on_progress=on_progress, fetch_library=client.download_library, share=share)
    mp4 = Path(r["path"])
    label = pl.get("label") or "pattern"
    up = client.upload(job["id"], mp4, "render", label)
    meta = {"duration": r["duration"], "engine": r["engine"], "pattern_id": (pl.get("pattern") or {}).get("id"),
            "title": pl.get("topic"), "source": r["source"], "hook_variant": r.get("hook_variant", 0)}
    files = [{"kind": "render", "label": label, "path": up["path"], "mime": "video/mp4", "meta": meta}]
    if shared.get("pattern_voice"):
        files.append({"kind": "pattern_voice", "label": label, "path": shared["pattern_voice"], "mime": "audio/mp4", "meta": {}})
    return {"files": files, "scene": r["scene"], "narration": r["narration"], "transcript": r["transcript"],
            "source": r["source"], "engine": r["engine"], "fell_back": r["fell_back"], "duration": r["duration"],
            "base": r.get("base"), "hook_variants": r.get("hook_variants") or [], "hook_variant": r.get("hook_variant", 0),
            "warnings": r["warnings"]}
