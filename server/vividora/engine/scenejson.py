"""Scene JSON v1 — one small, versioned description of a video that every render engine reads.

An LLM (or the editor) writes it; `parse()` → `validate()` → `normalize()` turn it into the canonical form the
engines get (engine/renderers/: revideo, remotion, ffmpeg). Standard library only. Format: docs/scene-json.md,
JSON Schema: docs/scene-json.schema.json.

    doc = scenejson.parse(llm_text)            # JSON text (```json fences ok) → dict, or SceneError
    errors, warnings = scenejson.validate(doc) # human messages "path: हिंदी (English)"
    doc = scenejson.normalize(doc)             # defaults, clamps, word timings, absolute start times
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any

VERSION = 1
SCENE_TYPES = ("kinetic_text", "title_card", "image_kenburns", "video_clip", "callout", "chart", "lower_third", "cta",
               "model3d")
TEXT_TYPES = ("kinetic_text", "title_card", "callout", "lower_third", "cta")   # text is required
SIZES = {"1080x1920": (1080, 1920), "1920x1080": (1920, 1080)}
SIZE_ALIASES = {"9:16": "1080x1920", "vertical": "1080x1920", "reel": "1080x1920", "short": "1080x1920",
                "16:9": "1920x1080", "horizontal": "1920x1080", "landscape": "1920x1080"}
FPS = (24, 25, 30, 60)
ANIMS = ("pop", "fade", "slide_up", "typewriter", "zoom", "none")
POSITIONS = ("top", "center", "bottom")
ALIGNS = ("left", "center", "right")
FONT_SIZES = {"s": 0.05, "m": 0.07, "l": 0.09, "xl": 0.12}        # fraction of the frame's short side
TRANSITIONS = ("cut", "fade", "slide")
ZOOMS = ("in", "out")
PANS = ("none", "left", "right", "up", "down")
CHART_KINDS = ("bar", "line")
LOGO_POS = ("tl", "tr", "bl", "br")
SHOTS = ("orbit", "push_in", "slide", "top_down", "static")      # model3d camera moves (docs/product-3d.md)
BACKDROPS = ("studio_dark", "industrial", "plain")
LIGHTINGS = ("studio", "soft", "dramatic", "industrial")
CALLOUT_SIDES = ("auto", "left", "right")
MAX_SHOTS = 12
FONTS = ("Mukta", "Hind", "Baloo2", "Poppins", "NotoSansDevanagari", "Inter", "Lora")   # bundled in server/fonts

MIN_SCENE, MAX_SCENE = 0.5, 30.0
MAX_TOTAL = 180.0
MAX_SCENES = 60
MAX_TEXT = 400
MAX_WORDS = 120
DEFAULT_DUR = {"kinetic_text": 3.0, "title_card": 2.5, "image_kenburns": 4.0, "video_clip": 4.0, "callout": 3.0,
               "chart": 4.0, "lower_third": 3.5, "cta": 3.0, "model3d": 4.0}
DEFAULT_COLORS = {"primary": "#FFD400", "secondary": "#FFFFFF", "accent": "#FF3B30", "bg": "#0B0B0F", "text": "#FFFFFF"}
DEFAULT_FONTS = {"heading": "Mukta", "body": "Hind"}

TOP_KEYS = {"version", "video", "audio", "scenes"}
VIDEO_KEYS = {"size", "fps", "duration", "bg", "brand", "w", "h"}
BRAND_KEYS = {"name", "handle", "logo", "logo_pos", "colors", "fonts"}
AUDIO_KEYS = {"voice", "voice_volume", "voice_duration", "music", "music_volume", "duck", "duck_db", "music_fade_out",
              "fit_to_voice"}
SCENE_KEYS = {"id", "type", "duration", "text", "sub", "words", "style", "bg", "image", "zoom", "pan", "video", "start",
              "mute", "chart", "button", "transition", "at", "asset", "shots", "background", "lighting", "frame"}
STYLE_KEYS = {"anim", "position", "size", "color", "highlight", "align", "per_page", "box", "font", "font_px"}
BG_KEYS = {"color", "gradient", "image", "video", "dim"}
CHART_KEYS = {"kind", "labels", "values", "unit", "title"}
WORD_KEYS = {"w", "t", "d", "e", "p"}
SHOT_KEYS = {"part", "shot", "duration", "callout", "image", "focus", "radius", "extent", "at"}
CALLOUT_KEYS = {"text", "anchor", "anchor2d", "side"}
FRAME_KEYS = {"center", "radius"}
WORDS_TYPES = ("kinetic_text", "model3d")      # scene types that carry word-timed captions

_HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.I)


class SceneError(ValueError):
    """Scene JSON is not usable. `.errors` holds every message (Hindi + English)."""

    def __init__(self, errors: list[str]):
        self.errors = list(errors)
        head = "Scene JSON में गलती (Scene JSON is invalid)"
        super().__init__(head + ":\n- " + "\n- ".join(self.errors[:20]) + (
            f"\n- … और {len(self.errors) - 20} ({len(self.errors) - 20} more)" if len(self.errors) > 20 else ""))


# ------------------------------------------------------------------ parse
def parse(text: str | bytes | dict) -> dict:
    """JSON text from an LLM → dict. Strips ``` fences and text before the first `{` / after the last `}`."""
    if isinstance(text, dict):
        return text
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    s = _FENCE.sub("", str(text or "").strip())
    a, b = s.find("{"), s.rfind("}")
    if a < 0 or b <= a:
        raise SceneError(["JSON object नहीं मिला (no JSON object found)"])
    try:
        doc = json.loads(s[a:b + 1])
    except json.JSONDecodeError as e:
        raise SceneError([f"JSON पढ़ा नहीं गया, line {e.lineno} col {e.colno}: {e.msg} (invalid JSON)"]) from None
    if not isinstance(doc, dict):
        raise SceneError(["सबसे ऊपर JSON object चाहिए (top level must be an object)"])
    return doc


# ------------------------------------------------------------------ validate
class _V:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def err(self, path: str, hi: str, en: str) -> None:
        self.errors.append(f"{path}: {hi} ({en})")

    def warn(self, path: str, hi: str, en: str) -> None:
        self.warnings.append(f"{path}: {hi} ({en})")

    def unknown(self, path: str, obj: dict, allowed: set[str]) -> None:
        for k in obj:
            if k not in allowed:
                self.warn(f"{path}.{k}" if path else k, "यह key पहचानी नहीं गई, छोड़ दी जाएगी", "unknown key, ignored")

    def num(self, path: str, v: Any, lo: float | None = None, hi: float | None = None, required: bool = False) -> bool:
        if v is None:
            if required:
                self.err(path, "ज़रूरी है", "required")
            return False
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            self.err(path, "संख्या होनी चाहिए", "must be a number")
            return False
        if v != v or v in (float("inf"), float("-inf")):
            self.err(path, "सही संख्या नहीं है", "not a finite number")
            return False
        if lo is not None and v < lo:
            self.err(path, f"कम से कम {lo} होना चाहिए", f"must be >= {lo}")
            return False
        if hi is not None and v > hi:
            self.err(path, f"ज़्यादा से ज़्यादा {hi} हो सकता है", f"must be <= {hi}")
            return False
        return True

    def text(self, path: str, v: Any, required: bool = False, max_len: int = MAX_TEXT) -> bool:
        if v is None or (isinstance(v, str) and not v.strip()):
            if required:
                self.err(path, "text ज़रूरी है", "text is required")
            return False
        if not isinstance(v, str):
            self.err(path, "text (string) होना चाहिए", "must be a string")
            return False
        if len(v) > max_len:
            self.err(path, f"text बहुत लंबा है ({len(v)} > {max_len} अक्षर)", f"text too long, max {max_len} chars")
            return False
        return True

    def enum(self, path: str, v: Any, allowed: tuple, required: bool = False) -> bool:
        if v is None:
            if required:
                self.err(path, "ज़रूरी है", "required")
            return False
        if v not in allowed:
            self.err(path, f"'{v}' नहीं चलेगा; इनमें से एक: {', '.join(map(str, allowed))}",
                     f"must be one of {', '.join(map(str, allowed))}")
            return False
        return True

    def color(self, path: str, v: Any) -> bool:
        if v is None:
            return False
        if not isinstance(v, str) or not _HEX.match(v):
            self.err(path, "रंग #RRGGBB जैसा होना चाहिए", "colour must look like #RRGGBB")
            return False
        return True

    def asset(self, path: str, v: Any, required: bool = False) -> bool:
        if v is None or v == "":
            if required:
                self.err(path, "file (path या URL) ज़रूरी है", "asset path or URL is required")
            return False
        if not isinstance(v, str):
            self.err(path, "file का path या URL (string) होना चाहिए", "asset must be a path or URL string")
            return False
        if v.startswith(("http://", "https://")):
            return True
        if "://" in v or v.startswith("file:"):
            self.err(path, "सिर्फ़ file path या http(s) URL चलेगा", "only a file path or http(s) URL is allowed")
            return False
        if ".." in v.replace("\\", "/").split("/"):
            self.err(path, "path में '..' नहीं चलेगा", "'..' is not allowed in a path")
            return False
        return True

    def obj(self, path: str, v: Any, required: bool = False) -> bool:
        if v is None:
            if required:
                self.err(path, "ज़रूरी है", "required")
            return False
        if not isinstance(v, dict):
            self.err(path, "object ({…}) होना चाहिए", "must be an object")
            return False
        return True


def validate(doc: Any) -> tuple[list[str], list[str]]:
    """→ (errors, warnings). No errors = the engines can render it (after normalize)."""
    v = _V()
    if not isinstance(doc, dict):
        v.err("$", "JSON object चाहिए", "must be a JSON object")
        return v.errors, v.warnings
    v.unknown("", doc, TOP_KEYS)
    ver = doc.get("version", VERSION)
    if ver != VERSION:
        v.err("version", f"version {VERSION} चाहिए, मिला {ver!r}", f"unsupported version, expected {VERSION}")

    video = doc.get("video")
    if v.obj("video", video):
        v.unknown("video", video, VIDEO_KEYS)
        size = video.get("size")
        if size is not None and size not in SIZES and size not in SIZE_ALIASES:
            v.err("video.size", "1080x1920 (9:16) या 1920x1080 (16:9) होना चाहिए", "must be 1080x1920 or 1920x1080")
        v.enum("video.fps", video.get("fps"), FPS)
        v.num("video.duration", video.get("duration"), 0, MAX_TOTAL * 10)
        v.color("video.bg", video.get("bg"))
        brand = video.get("brand")
        if v.obj("video.brand", brand):
            v.unknown("video.brand", brand, BRAND_KEYS)
            v.text("video.brand.name", brand.get("name"), max_len=80)
            v.text("video.brand.handle", brand.get("handle"), max_len=60)
            v.asset("video.brand.logo", brand.get("logo"))
            v.enum("video.brand.logo_pos", brand.get("logo_pos"), LOGO_POS)
            cols = brand.get("colors")
            if v.obj("video.brand.colors", cols):
                v.unknown("video.brand.colors", cols, set(DEFAULT_COLORS))
                for k, c in cols.items():
                    if k in DEFAULT_COLORS:
                        v.color(f"video.brand.colors.{k}", c)
            fonts = brand.get("fonts")
            if v.obj("video.brand.fonts", fonts):
                v.unknown("video.brand.fonts", fonts, set(DEFAULT_FONTS))
                for k, f in fonts.items():
                    if k in DEFAULT_FONTS:
                        _font(v, f"video.brand.fonts.{k}", f)

    audio = doc.get("audio")
    if v.obj("audio", audio):
        v.unknown("audio", audio, AUDIO_KEYS)
        v.asset("audio.voice", audio.get("voice"))
        v.asset("audio.music", audio.get("music"))
        v.num("audio.voice_volume", audio.get("voice_volume"), 0, 2)
        v.num("audio.music_volume", audio.get("music_volume"), 0, 1)
        v.num("audio.voice_duration", audio.get("voice_duration"), 0, MAX_TOTAL * 10)
        v.num("audio.duck_db", audio.get("duck_db"), 0, 30)
        v.num("audio.music_fade_out", audio.get("music_fade_out"), 0, 10)
        for k in ("duck", "fit_to_voice"):
            if k in audio and not isinstance(audio[k], bool):
                v.err(f"audio.{k}", "true या false होना चाहिए", "must be true or false")

    scenes = doc.get("scenes")
    if scenes is None:
        v.err("scenes", "scenes की list ज़रूरी है", "scenes list is required")
    elif not isinstance(scenes, list):
        v.err("scenes", "list ([…]) होनी चाहिए", "must be a list")
    elif not scenes:
        v.err("scenes", "कम से कम एक scene चाहिए", "at least one scene is required")
    elif len(scenes) > MAX_SCENES:
        v.err("scenes", f"ज़्यादा से ज़्यादा {MAX_SCENES} scenes", f"at most {MAX_SCENES} scenes")
    else:
        for i, sc in enumerate(scenes):
            _scene(v, f"scenes[{i}]", sc)
    return v.errors, v.warnings


def _font(v: _V, path: str, f: Any) -> None:
    if not isinstance(f, str) or not f.strip():
        v.err(path, "font का नाम या .ttf/.otf file चाहिए", "font family name or .ttf/.otf file expected")
    elif f.lower().endswith((".ttf", ".otf")):
        v.asset(path, f)
    elif f not in FONTS:
        v.warn(path, f"'{f}' font server पर नहीं है, {DEFAULT_FONTS['heading']} लगेगा",
               f"font not bundled, falls back to {DEFAULT_FONTS['heading']}")


def _scene(v: _V, p: str, sc: Any) -> None:
    if not v.obj(p, sc, required=True):
        return
    v.unknown(p, sc, SCENE_KEYS)
    t = sc.get("type")
    if not v.enum(f"{p}.type", t, SCENE_TYPES, required=True):
        return
    if "id" in sc and not isinstance(sc["id"], (str, int)):
        v.err(f"{p}.id", "string होना चाहिए", "must be a string")
    v.num(f"{p}.duration", sc.get("duration"), 0.1, MAX_TOTAL)
    v.text(f"{p}.text", sc.get("text"), required=t in TEXT_TYPES)
    v.text(f"{p}.sub", sc.get("sub"), max_len=200)
    v.text(f"{p}.button", sc.get("button"), max_len=60)
    v.enum(f"{p}.transition", sc.get("transition"), TRANSITIONS)

    words = sc.get("words")
    if words is not None:
        if t not in WORDS_TYPES:
            v.warn(f"{p}.words", "words सिर्फ़ kinetic_text / model3d में इस्तेमाल होते हैं", "words are used only by kinetic_text")
        if not isinstance(words, list):
            v.err(f"{p}.words", "list होनी चाहिए", "must be a list")
        elif len(words) > MAX_WORDS:
            v.err(f"{p}.words", f"ज़्यादा से ज़्यादा {MAX_WORDS} शब्द", f"at most {MAX_WORDS} words")
        else:
            for j, w in enumerate(words):
                wp = f"{p}.words[{j}]"
                if not v.obj(wp, w, required=True):
                    continue
                v.unknown(wp, w, WORD_KEYS)
                v.text(f"{wp}.w", w.get("w"), required=True, max_len=60)
                v.num(f"{wp}.t", w.get("t"), 0, MAX_TOTAL, required=True)
                v.num(f"{wp}.d", w.get("d"), 0, MAX_SCENE)

    st = sc.get("style")
    if v.obj(f"{p}.style", st):
        v.unknown(f"{p}.style", st, STYLE_KEYS)
        v.enum(f"{p}.style.anim", st.get("anim"), ANIMS)
        v.enum(f"{p}.style.position", st.get("position"), POSITIONS)
        v.enum(f"{p}.style.align", st.get("align"), ALIGNS)
        v.enum(f"{p}.style.size", st.get("size"), tuple(FONT_SIZES))
        v.color(f"{p}.style.color", st.get("color"))
        v.color(f"{p}.style.highlight", st.get("highlight"))
        if st.get("per_page") is not None and v.num(f"{p}.style.per_page", st.get("per_page"), 1, 8) \
                and int(st["per_page"]) != st["per_page"]:
            v.err(f"{p}.style.per_page", "पूरी संख्या होनी चाहिए", "must be a whole number")
        if "box" in st and not isinstance(st["box"], bool):
            v.err(f"{p}.style.box", "true या false होना चाहिए", "must be true or false")
        if st.get("font") is not None:
            _font(v, f"{p}.style.font", st["font"])

    bg = sc.get("bg")
    if v.obj(f"{p}.bg", bg):
        v.unknown(f"{p}.bg", bg, BG_KEYS)
        v.color(f"{p}.bg.color", bg.get("color"))
        g = bg.get("gradient")
        if g is not None:
            if not isinstance(g, list) or len(g) != 2:
                v.err(f"{p}.bg.gradient", "दो रंगों की list चाहिए, जैसे [\"#000000\", \"#333333\"]", "must be a list of two colours")
            else:
                for k, c in enumerate(g):
                    v.color(f"{p}.bg.gradient[{k}]", c)
        v.asset(f"{p}.bg.image", bg.get("image"))
        v.asset(f"{p}.bg.video", bg.get("video"))
        v.num(f"{p}.bg.dim", bg.get("dim"), 0, 1)

    if t == "image_kenburns":
        v.asset(f"{p}.image", sc.get("image"), required=True)
        v.enum(f"{p}.zoom", sc.get("zoom"), ZOOMS)
        v.enum(f"{p}.pan", sc.get("pan"), PANS)
    if t == "video_clip":
        v.asset(f"{p}.video", sc.get("video"), required=True)
        v.num(f"{p}.start", sc.get("start"), 0)
        if "mute" in sc and not isinstance(sc["mute"], bool):
            v.err(f"{p}.mute", "true या false होना चाहिए", "must be true or false")
    if t == "chart":
        ch = sc.get("chart")
        if v.obj(f"{p}.chart", ch, required=True):
            v.unknown(f"{p}.chart", ch, CHART_KEYS)
            v.enum(f"{p}.chart.kind", ch.get("kind"), CHART_KINDS)
            labels, values = ch.get("labels"), ch.get("values")
            if not isinstance(values, list) or not values:
                v.err(f"{p}.chart.values", "संख्याओं की list ज़रूरी है", "a list of numbers is required")
            else:
                if len(values) > 12:
                    v.err(f"{p}.chart.values", "ज़्यादा से ज़्यादा 12 values", "at most 12 values")
                for k, x in enumerate(values):
                    v.num(f"{p}.chart.values[{k}]", x, required=True)
                if labels is not None and (not isinstance(labels, list) or len(labels) != len(values)):
                    v.err(f"{p}.chart.labels", "labels की गिनती values जितनी होनी चाहिए", "labels must match values in length")
                elif labels:
                    for k, lb in enumerate(labels):
                        v.text(f"{p}.chart.labels[{k}]", lb, required=True, max_len=40)
            v.text(f"{p}.chart.unit", ch.get("unit"), max_len=12)
            v.text(f"{p}.chart.title", ch.get("title"), max_len=120)
    if t == "model3d":
        _model3d(v, p, sc)


def _vec(v: _V, path: str, x: Any, n: int, lo: float | None = None, hi: float | None = None) -> bool:
    if x is None:
        return False
    if not isinstance(x, list) or len(x) != n:
        v.err(path, f"{n} संख्याओं की list चाहिए", f"must be a list of {n} numbers")
        return False
    return all([v.num(f"{path}[{k}]", c, lo, hi, required=True) for k, c in enumerate(x)])


def _model3d(v: _V, p: str, sc: dict) -> None:
    """model3d: a 3D model (.glb) with camera shots on its parts — docs/product-3d.md."""
    v.asset(f"{p}.asset", sc.get("asset"), required=True)
    bgd = sc.get("background")
    if bgd is not None and not (isinstance(bgd, str) and (bgd in BACKDROPS or _HEX.match(bgd))):
        v.err(f"{p}.background", f"इनमें से एक या #RRGGBB: {', '.join(BACKDROPS)}", f"must be one of {', '.join(BACKDROPS)} or #RRGGBB")
    v.enum(f"{p}.lighting", sc.get("lighting"), LIGHTINGS)
    fr = sc.get("frame")
    if v.obj(f"{p}.frame", fr):
        v.unknown(f"{p}.frame", fr, FRAME_KEYS)
        _vec(v, f"{p}.frame.center", fr.get("center"), 3)
        v.num(f"{p}.frame.radius", fr.get("radius"), 0)
    shots = sc.get("shots")
    if not isinstance(shots, list) or not shots:
        v.err(f"{p}.shots", "कम से कम एक shot की list ज़रूरी है", "a non-empty list of shots is required")
        return
    if len(shots) > MAX_SHOTS:
        v.err(f"{p}.shots", f"ज़्यादा से ज़्यादा {MAX_SHOTS} shots", f"at most {MAX_SHOTS} shots")
        return
    for k, sh in enumerate(shots):
        sp = f"{p}.shots[{k}]"
        if not v.obj(sp, sh, required=True):
            continue
        v.unknown(sp, sh, SHOT_KEYS)
        v.text(f"{sp}.part", sh.get("part"), max_len=80)
        v.enum(f"{sp}.shot", sh.get("shot"), SHOTS)
        v.num(f"{sp}.duration", sh.get("duration"), 0.3, MAX_SCENE)
        v.asset(f"{sp}.image", sh.get("image"))
        _vec(v, f"{sp}.focus", sh.get("focus"), 3)
        _vec(v, f"{sp}.extent", sh.get("extent"), 3, 0)
        v.num(f"{sp}.radius", sh.get("radius"), 0)
        co = sh.get("callout")
        if v.obj(f"{sp}.callout", co):
            v.unknown(f"{sp}.callout", co, CALLOUT_KEYS)
            v.text(f"{sp}.callout.text", co.get("text"), max_len=60)
            _vec(v, f"{sp}.callout.anchor", co.get("anchor"), 3)
            _vec(v, f"{sp}.callout.anchor2d", co.get("anchor2d"), 2, 0, 1)
            v.enum(f"{sp}.callout.side", co.get("side"), CALLOUT_SIDES)


def check(doc: Any) -> list[str]:
    """Raise SceneError when invalid; return the warnings otherwise."""
    errors, warnings = validate(doc)
    if errors:
        raise SceneError(errors)
    return warnings


# ------------------------------------------------------------------ normalize
def _hex6(c: str | None, default: str) -> str:
    c = c if isinstance(c, str) and _HEX.match(c) else default
    if len(c) == 4:
        c = "#" + "".join(ch * 2 for ch in c[1:])
    return c.upper()


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _font_name(f: Any, default: str) -> str:
    if isinstance(f, str) and (f in FONTS or f.lower().endswith((".ttf", ".otf"))):
        return f
    return default


def auto_words(text: str, duration: float) -> list[dict]:
    """Spread the words of `text` over the scene by length (no alignment known) — 0.15 s lead-in, 0.4 s hold."""
    words = [w for w in str(text or "").split() if w.strip()][:MAX_WORDS]
    if not words:
        return []
    a, b = 0.15, max(0.3, duration - 0.4)
    weights = [len(w) + 2 for w in words]
    total = float(sum(weights))
    out, t = [], a
    for w, k in zip(words, weights):
        out.append({"w": w, "t": round(t, 3)})
        t += (b - a) * k / total
    return out


def normalize(doc: dict, *, voice_duration: float | None = None) -> dict:
    """Validated doc → canonical doc. Fills every default, resolves brand colours/fonts into each scene's style,
    clamps durations, makes word timings (with page numbers `p`), sets each scene's absolute start `at` and the
    total `video.duration`. Raises SceneError when the doc is invalid. Idempotent."""
    check(doc)
    d = copy.deepcopy(doc)
    d["version"] = VERSION
    video = d.setdefault("video", {}) or {}
    d["video"] = video
    size = video.get("size") or "1080x1920"
    size = SIZE_ALIASES.get(size, size)
    video["size"] = size
    w, h = SIZES[size]
    video["w"], video["h"] = w, h
    video["fps"] = int(video.get("fps") or 30)
    brand = video.setdefault("brand", {}) or {}
    video["brand"] = brand
    colors = {k: _hex6((brand.get("colors") or {}).get(k), dv) for k, dv in DEFAULT_COLORS.items()}
    brand["colors"] = colors
    fonts = {k: _font_name((brand.get("fonts") or {}).get(k), dv) for k, dv in DEFAULT_FONTS.items()}
    brand["fonts"] = fonts
    brand["logo_pos"] = brand.get("logo_pos") or "tr"
    for k in ("name", "handle", "logo"):
        if not brand.get(k):
            brand.pop(k, None)
    video["bg"] = _hex6(video.get("bg"), colors["bg"])
    base = min(w, h)

    audio = d.get("audio") or {}
    d["audio"] = audio
    audio["voice_volume"] = float(audio.get("voice_volume", 1.0))
    audio["music_volume"] = float(audio.get("music_volume", 0.25))
    audio["duck"] = bool(audio.get("duck", True))
    audio["duck_db"] = float(audio.get("duck_db", 10.0))
    audio["music_fade_out"] = float(audio.get("music_fade_out", 1.5))
    audio["fit_to_voice"] = bool(audio.get("fit_to_voice", True))
    if voice_duration is not None:
        audio["voice_duration"] = float(voice_duration)
    for k in ("voice", "music"):
        if not audio.get(k):
            audio.pop(k, None)

    out_scenes = []
    for i, sc in enumerate(d["scenes"]):
        t = sc["type"]
        sc["id"] = str(sc.get("id") or f"s{i + 1}")
        dur = sc.get("duration")
        if dur is None and t == "model3d":
            dur = sum(float(x.get("duration") or DEFAULT_DUR["model3d"]) for x in sc["shots"])
        sc["duration"] = round(_clamp(float(dur if dur is not None else DEFAULT_DUR[t]), MIN_SCENE, MAX_SCENE), 3)
        sc["transition"] = sc.get("transition") or ("cut" if i == 0 else "fade")
        st = sc.get("style") or {}
        heading = t in ("title_card", "cta", "kinetic_text")
        default_size = {"kinetic_text": "l", "title_card": "xl", "cta": "l", "callout": "m", "lower_third": "m",
                        "chart": "m", "image_kenburns": "m", "video_clip": "m", "model3d": "m"}[t]
        size_key = st.get("size") or default_size
        st["size"] = size_key
        st["font_px"] = int(round(FONT_SIZES[size_key] * base))
        st["font"] = _font_name(st.get("font"), fonts["heading"] if heading else fonts["body"])
        st["color"] = _hex6(st.get("color"), colors["text"])
        st["highlight"] = _hex6(st.get("highlight"), colors["primary"])
        st["anim"] = st.get("anim") or ("pop" if t in ("kinetic_text", "cta", "callout") else "fade")
        st["position"] = st.get("position") or {"lower_third": "bottom", "callout": "top", "image_kenburns": "bottom",
                                                "video_clip": "bottom", "model3d": "bottom"}.get(t, "center")
        st["align"] = st.get("align") or ("left" if t == "lower_third" else "center")
        st["per_page"] = int(st.get("per_page") or (3 if w < h else 5))
        st["box"] = bool(st.get("box", t in ("callout", "lower_third")))
        sc["style"] = st
        bg = sc.get("bg") or {}
        if not (bg.get("image") or bg.get("video") or bg.get("gradient")):
            bg["color"] = _hex6(bg.get("color"), video["bg"])
        elif bg.get("color"):
            bg["color"] = _hex6(bg["color"], video["bg"])
        if bg.get("gradient"):
            bg["gradient"] = [_hex6(c, video["bg"]) for c in bg["gradient"]]
        bg["dim"] = float(bg.get("dim", 0.35 if (bg.get("image") or bg.get("video")) else 0.0))
        sc["bg"] = bg
        if t == "image_kenburns":
            sc["zoom"] = sc.get("zoom") or "in"
            sc["pan"] = sc.get("pan") or "none"
        if t == "video_clip":
            sc["start"] = float(sc.get("start") or 0.0)
            sc["mute"] = bool(sc.get("mute", True))
        if t == "chart":
            ch = sc["chart"]
            ch["kind"] = ch.get("kind") or "bar"
            ch["values"] = [float(x) for x in ch["values"]]
            ch["labels"] = [str(x) for x in (ch.get("labels") or [str(k + 1) for k in range(len(ch["values"]))])]
            ch["unit"] = ch.get("unit") or ""
        if t == "model3d":
            _norm_model3d(sc, video["bg"])
        if t == "kinetic_text" or (t == "model3d" and (sc.get("words") or str(sc.get("text") or "").strip())):
            _norm_words(sc)
        else:
            sc.pop("words", None)
        for k in ("text", "sub", "button"):
            if isinstance(sc.get(k), str):
                sc[k] = sc[k].strip()
                if not sc[k]:
                    sc.pop(k)
        out_scenes.append(sc)

    # voice longer than the scenes: hold the last scene so nothing is cut off (max MAX_SCENE)
    vd = audio.get("voice_duration")
    total = sum(s["duration"] for s in out_scenes)
    if audio["fit_to_voice"] and vd and vd + 0.3 > total:
        last = out_scenes[-1]
        last["duration"] = round(_clamp(last["duration"] + (vd + 0.3 - total), MIN_SCENE, MAX_SCENE), 3)

    # total length cap: drop scenes that start after MAX_TOTAL, shorten the one crossing it
    at, kept = 0.0, []
    for sc in out_scenes:
        if at >= MAX_TOTAL - MIN_SCENE / 2:
            break
        sc["duration"] = round(min(sc["duration"], MAX_TOTAL - at), 3)
        if sc.get("words"):
            sc["words"] = [x for x in sc["words"] if x["t"] < sc["duration"] - 0.05]
        sc["at"] = round(at, 3)
        at += sc["duration"]
        kept.append(sc)
    d["scenes"] = kept
    video["duration"] = round(at, 3)
    for sc in kept:
        if sc["type"] == "model3d":
            fit_shots(sc)
    return d


def _norm_model3d(sc: dict, bg: str) -> None:
    b = sc.get("background")
    sc["background"] = _hex6(b, bg) if isinstance(b, str) and _HEX.match(b) else (b or "studio_dark")
    sc["lighting"] = sc.get("lighting") or "studio"
    shots = []
    for k, sh in enumerate(sc["shots"]):
        sh = dict(sh)
        sh["part"] = str(sh.get("part") or f"shot {k + 1}").strip()[:80]
        sh["shot"] = sh.get("shot") or "orbit"
        sh["duration"] = float(sh.get("duration") or DEFAULT_DUR["model3d"])
        co = sh.get("callout")
        if isinstance(co, dict):
            co = dict(co)
            co["text"] = str(co.get("text") or "").strip()
            co["side"] = co.get("side") or "auto"
            if co.get("anchor") is not None:
                co["anchor"] = [float(x) for x in co["anchor"]]
            if co.get("anchor2d") is not None:
                co["anchor2d"] = [round(float(x), 4) for x in co["anchor2d"]]
            sh["callout"] = co
            if not co["text"] and co.get("anchor") is None and co.get("anchor2d") is None:
                sh.pop("callout")
        for key in ("focus", "extent"):
            if sh.get(key) is not None:
                sh[key] = [float(x) for x in sh[key]]
        if sh.get("radius") is not None:
            sh["radius"] = float(sh["radius"])
        if not sh.get("image"):
            sh.pop("image", None)
        shots.append(sh)
    sc["shots"] = shots


def fit_shots(sc: dict) -> None:
    """Stretch / squeeze a model3d scene's shots so they fill the scene exactly; sets each shot's `at` (s from the
    scene start). Called by normalize after the scene durations are final (voice fit, total cap)."""
    shots = sc.get("shots") or []
    if not shots:
        return
    total = sum(float(x.get("duration") or 0) for x in shots) or float(len(shots))
    k = sc["duration"] / total
    at = 0.0
    for i, sh in enumerate(shots):
        d = sc["duration"] - at if i == len(shots) - 1 else round(float(sh.get("duration") or 1.0) * k, 3)
        sh["duration"] = round(max(0.05, d), 3)
        sh["at"] = round(at, 3)
        at += sh["duration"]


def _norm_words(sc: dict) -> None:
    dur = sc["duration"]
    words = sc.get("words")
    if not words:
        words = auto_words(sc.get("text", ""), dur)
    words = sorted(({"w": str(x["w"]).strip(), "t": float(x["t"]), **({"d": float(x["d"])} if x.get("d") is not None else {}),
                     **({"e": True} if x.get("e") else {})} for x in words if str(x.get("w", "")).strip()),
                   key=lambda x: x["t"])
    # a word timed after the scene end makes the scene longer (up to MAX_SCENE) rather than vanishing
    if words and words[-1]["t"] + 0.4 > dur:
        dur = round(_clamp(words[-1]["t"] + 0.6, MIN_SCENE, MAX_SCENE), 3)
        sc["duration"] = dur
    per = sc["style"]["per_page"]
    out = []
    for k, x in enumerate(words):
        x["t"] = round(_clamp(x["t"], 0.0, max(0.0, dur - 0.1)), 3)
        nxt = words[k + 1]["t"] if k + 1 < len(words) else dur
        x["d"] = round(_clamp(x.get("d", nxt - x["t"]), 0.05, max(0.05, dur - x["t"])), 3)
        x["p"] = k // per
        out.append(x)
    sc["words"] = out
    if not sc.get("text"):
        sc["text"] = " ".join(x["w"] for x in out)


def prepare(doc_or_text: Any, *, voice_duration: float | None = None) -> tuple[dict, list[str]]:
    """parse + check + normalize in one call → (normalized doc, warnings)."""
    doc = parse(doc_or_text)
    warnings = check(doc)
    return normalize(doc, voice_duration=voice_duration), warnings


def assets(doc: dict) -> list[str]:
    """Every file / URL the doc points at (brand logo, voice, music, images, videos, font files)."""
    out: list[str] = []
    video = doc.get("video") or {}
    brand = video.get("brand") or {}
    out += [brand.get("logo")] + list((brand.get("fonts") or {}).values())
    audio = doc.get("audio") or {}
    out += [audio.get("voice"), audio.get("music")]
    for sc in doc.get("scenes") or []:
        bg = sc.get("bg") or {}
        out += [sc.get("image"), sc.get("video"), bg.get("image"), bg.get("video"), (sc.get("style") or {}).get("font")]
        if sc.get("type") == "model3d":
            out += [sc.get("asset")] + [x.get("image") for x in sc.get("shots") or [] if isinstance(x, dict)]
    seen, res = set(), []
    for a in out:
        if isinstance(a, str) and a and a not in FONTS and a not in seen:
            seen.add(a)
            res.append(a)
    return res


def types_used(doc: dict) -> set[str]:
    return {sc.get("type") for sc in doc.get("scenes") or []}
