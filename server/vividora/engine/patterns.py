"""Pattern Library — reusable recipes for whole videos (structure + style + voice + music + brand kit).

A pattern says *how* a kind of video is built: which scene types come in which order (hook → points → cta), how
long each part is, which caption / font / transition look it uses, which voice and music mood, and which render
engine draws it. A topic + the pattern → an LLM writes scene JSON v1 (engine/scenejson.py) → a render engine
(engine/renderers) makes the video. The run itself lives in api/pattern_run_api.py; this module only stores patterns.

PATTERN CONTRACT (other modules code against it):
    {id, name, description, category, engine: "revideo"|"remotion"|"ffmpeg", size: "9:16"|"16:9",
     target_seconds:int, language, voice:{preset, speed},
     structure:[{role, scene_type, max_words, duration_hint}],
     style:{caption_style, highlight_color, font, transitions, callout_style},
     music:{mood, ducking:bool}, brand_kit: channel_id|null, prompt_hints:str,
     hook_variants:int 1–3 (optional, default 1 — alternative opening hooks per run, see engine/pattern_pipeline),
     builtin:bool, owner_id, created_at}

Built-ins: server/presets/patterns/*.json (read-only, every workspace sees them). Saved patterns: the `patterns`
table, one row per pattern, scoped to a workspace (like templates / themes). Remotion may only be chosen by the
server's owner (licence — see engine/renderers).

    from vividora.engine import patterns
    p = patterns.get_pattern("news_reel", user)           # built-in or the user's workspace → dict | None
    patterns.list_patterns(user)                           # built-ins + the workspace's own
    saved = patterns.save_pattern({...}, user)             # validates, assigns id → dict (raises PatternError)
    ok, errors = patterns.validate_pattern({...})
"""

from __future__ import annotations

import copy
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from .. import db
from ..config import settings
from . import scenejson
from .presets import caption_styles

ENGINES = ("revideo", "remotion", "ffmpeg")
SIZES = ("9:16", "16:9")
LANGUAGES = ("hi", "en", "hinglish", "auto")
CATEGORIES = {"motivation": "Motivation / Shayari", "news": "News", "explainer": "Explainer", "product": "Product",
              "listicle": "Top-N / Listicle", "education": "Education", "story": "Story", "other": "Other"}
CALLOUT_STYLES = ("box", "arrow", "circle", "pill", "underline", "none")
TRANSITIONS = scenejson.TRANSITIONS          # cut / fade / slide — what every engine can draw
FONTS = scenejson.FONTS
SCENE_TYPES = scenejson.SCENE_TYPES
MIN_SECONDS, MAX_SECONDS = 5, int(scenejson.MAX_TOTAL)
MAX_ROWS = 30
MAX_NAME, MAX_DESC, MAX_HINTS, MAX_ROLE = 80, 600, 2000, 40
SPEED = (0.5, 2.0)
_HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
KEYS = ("id", "name", "description", "category", "engine", "size", "target_seconds", "language", "voice", "structure",
        "style", "music", "brand_kit", "prompt_hints", "hook_variants", "builtin", "owner_id", "created_at")
HOOK_VARIANTS = (1, 3)       # optional: how many opening hooks a run writes (1 = just one; 2–3 = pick at approval)

DEFAULT_STYLE = {"caption_style": "hormozi", "highlight_color": "#FFD400", "font": "Mukta", "transitions": "fade",
                 "callout_style": "box"}
DEFAULT_VOICE = {"preset": "", "speed": 1.0}
DEFAULT_MUSIC = {"mood": "", "ducking": True}


class PatternError(ValueError):
    """Validation / permission problem. `.errors` lists every problem (Hindi + English, for the UI)."""

    def __init__(self, errors: list[str] | str, status: int = 422):
        self.errors = [errors] if isinstance(errors, str) else list(errors)
        self.status = status
        super().__init__("; ".join(self.errors))


# ---------------------------------------------------------------- built-ins
def _presets() -> Path:
    return Path(settings.presets_dir) / "patterns"


@lru_cache(maxsize=1)
def _builtin() -> dict[str, dict]:
    out: dict[str, dict] = {}
    d = _presets()
    if not d.exists():
        return out
    for f in sorted(d.glob("*.json")):
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        p.setdefault("id", f.stem)
        p = normalize(p)
        p.update(builtin=True, owner_id=None, brand_kit=None)
        p.setdefault("created_at", None)
        out[p["id"]] = p
    return out


def builtin() -> dict[str, dict]:
    """id → built-in pattern (deep copies, safe to change)."""
    return copy.deepcopy(_builtin())


def is_builtin(pattern_id: str) -> bool:
    return pattern_id in _builtin()


@lru_cache(maxsize=1)
def voice_ids() -> frozenset[str]:
    """Voice preset ids a pattern may name (engine/tts.VOICE_PRESETS)."""
    from .tts import VOICE_PRESETS
    return frozenset(v["id"] for v in VOICE_PRESETS)


# ---------------------------------------------------------------- normalize / validate
def _num(v: Any, default: float) -> Any:
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v
    try:
        return float(v)
    except (TypeError, ValueError):
        return default if v in (None, "") else v


def normalize(p: dict) -> dict:
    """Fill missing optional keys with defaults and coerce numbers from form strings. Never drops bad values —
    validate_pattern reports them."""
    p = copy.deepcopy(p if isinstance(p, dict) else {})
    out: dict[str, Any] = {k: p.get(k) for k in KEYS}
    out["name"] = str(p.get("name") or "").strip()
    out["description"] = str(p.get("description") or "").strip()
    out["category"] = p.get("category") or "other"
    out["engine"] = (str(p.get("engine") or "revideo")).strip().lower()
    out["size"] = scenejson_size_alias(p.get("size"))
    ts = _num(p.get("target_seconds"), 30)
    out["target_seconds"] = int(round(ts)) if isinstance(ts, (int, float)) and not isinstance(ts, bool) else ts
    out["language"] = p.get("language") or "hi"
    out["voice"] = {**DEFAULT_VOICE, **(p.get("voice") if isinstance(p.get("voice"), dict) else {})}
    out["voice"]["preset"] = str(out["voice"].get("preset") or "")
    out["voice"]["speed"] = _num(out["voice"].get("speed"), 1.0)
    rows = p.get("structure") if isinstance(p.get("structure"), list) else p.get("structure")
    if isinstance(rows, list):
        norm_rows = []
        for r in rows:
            if not isinstance(r, dict):
                norm_rows.append(r)
                continue
            st = r.get("scene_type") or ""
            mw = _num(r.get("max_words"), 12)
            dh = _num(r.get("duration_hint"), scenejson.DEFAULT_DUR.get(st, 3.0))
            norm_rows.append({"role": str(r.get("role") or "").strip(), "scene_type": st,
                              "max_words": int(mw) if isinstance(mw, (int, float)) and not isinstance(mw, bool) else mw,
                              "duration_hint": round(float(dh), 2) if isinstance(dh, (int, float)) and not isinstance(dh, bool) else dh})
        out["structure"] = norm_rows
    else:
        out["structure"] = rows
    out["style"] = {**DEFAULT_STYLE, **(p.get("style") if isinstance(p.get("style"), dict) else {})}
    out["music"] = {**DEFAULT_MUSIC, **(p.get("music") if isinstance(p.get("music"), dict) else {})}
    out["music"]["mood"] = str(out["music"].get("mood") or "")
    if isinstance(out["music"].get("ducking"), str):
        out["music"]["ducking"] = out["music"]["ducking"].lower() in ("1", "true", "yes", "on")
    out["brand_kit"] = p.get("brand_kit") or None
    out["prompt_hints"] = str(p.get("prompt_hints") or "")
    hv = _num(p.get("hook_variants"), 1)
    out["hook_variants"] = int(hv) if isinstance(hv, (int, float)) and not isinstance(hv, bool) and float(hv).is_integer() else hv
    out["builtin"] = bool(p.get("builtin"))
    return out


def scenejson_size_alias(v: Any) -> Any:
    s = str(v or "9:16").strip().lower()
    if s in SIZES:
        return s
    full = scenejson.SIZE_ALIASES.get(s, s)
    return {"1080x1920": "9:16", "1920x1080": "16:9"}.get(full, v)


def validate_pattern(p: Any) -> tuple[bool, list[str]]:
    """→ (ok, errors). Missing optional keys are filled with defaults first (normalize); `name` and at least one
    structure row are required. Every scene_type must be a scene JSON v1 type."""
    if not isinstance(p, dict):
        return False, ["pattern एक JSON object होना चाहिए (pattern must be an object)"]
    n = normalize(p)
    e: list[str] = []
    if not n["name"]:
        e.append("name: नाम लिखें (name is required)")
    elif len(n["name"]) > MAX_NAME:
        e.append(f"name: {MAX_NAME} अक्षर तक (name too long)")
    if len(n["description"]) > MAX_DESC:
        e.append(f"description: {MAX_DESC} अक्षर तक (description too long)")
    if n["category"] not in CATEGORIES:
        e.append(f"category: इनमें से चुनें {', '.join(CATEGORIES)} (unknown category)")
    if n["engine"] not in ENGINES:
        e.append(f"engine: इनमें से चुनें {', '.join(ENGINES)} (unknown engine)")
    if n["size"] not in SIZES:
        e.append("size: 9:16 या 16:9 (size must be 9:16 or 16:9)")
    ts = n["target_seconds"]
    if not isinstance(ts, int) or isinstance(ts, bool) or not MIN_SECONDS <= ts <= MAX_SECONDS:
        e.append(f"target_seconds: {MIN_SECONDS}–{MAX_SECONDS} सेकंड (target_seconds out of range)")
    if n["language"] not in LANGUAGES:
        e.append(f"language: इनमें से चुनें {', '.join(LANGUAGES)} (unknown language)")
    if p.get("voice") is not None and not isinstance(p.get("voice"), dict):
        e.append("voice: object चाहिए {preset, speed} (voice must be an object)")
    sp = n["voice"]["speed"]
    if not isinstance(sp, (int, float)) or isinstance(sp, bool) or not SPEED[0] <= sp <= SPEED[1]:
        e.append(f"voice.speed: {SPEED[0]}–{SPEED[1]} (voice speed out of range)")
    if n["voice"]["preset"] and n["voice"]["preset"] not in voice_ids():
        e.append(f"voice.preset: '{n['voice']['preset'][:60]}' नाम की आवाज़ नहीं (unknown voice preset)")
    rows = n["structure"]
    if not isinstance(rows, list) or not rows:
        e.append("structure: कम से कम एक हिस्सा (row) चाहिए (structure needs at least one row)")
    elif len(rows) > MAX_ROWS:
        e.append(f"structure: {MAX_ROWS} हिस्सों तक (too many rows)")
    else:
        total = 0.0
        for i, r in enumerate(rows):
            at = f"structure[{i}]"
            if not isinstance(r, dict):
                e.append(f"{at}: object चाहिए (row must be an object)")
                continue
            if not r["role"]:
                e.append(f"{at}.role: हिस्से का नाम लिखें, जैसे hook / point / cta (role is required)")
            elif len(r["role"]) > MAX_ROLE:
                e.append(f"{at}.role: {MAX_ROLE} अक्षर तक (role too long)")
            if r["scene_type"] not in SCENE_TYPES:
                e.append(f"{at}.scene_type: '{r['scene_type']}' scene JSON का type नहीं; इनमें से चुनें "
                         f"{', '.join(SCENE_TYPES)} (unknown scene type)")
            mw = r["max_words"]
            if not isinstance(mw, int) or isinstance(mw, bool) or not 0 <= mw <= scenejson.MAX_WORDS:
                e.append(f"{at}.max_words: 0–{scenejson.MAX_WORDS} (max_words out of range)")
            dh = r["duration_hint"]
            if not isinstance(dh, (int, float)) or isinstance(dh, bool) or not scenejson.MIN_SCENE <= dh <= scenejson.MAX_SCENE:
                e.append(f"{at}.duration_hint: {scenejson.MIN_SCENE}–{scenejson.MAX_SCENE} सेकंड (duration_hint out of range)")
            else:
                total += dh
        if total > scenejson.MAX_TOTAL:
            e.append(f"structure: कुल लंबाई {total:.0f}s — {scenejson.MAX_TOTAL:.0f}s तक (structure too long)")
    st = n["style"]
    if st.get("caption_style") and st["caption_style"] not in caption_styles():
        e.append(f"style.caption_style: इनमें से चुनें {', '.join(caption_styles())} (unknown caption style)")
    if st.get("highlight_color") and not _HEX.match(str(st["highlight_color"])):
        e.append("style.highlight_color: #RRGGBB रंग (highlight colour must be a hex colour)")
    if st.get("font") and st["font"] not in FONTS:
        e.append(f"style.font: इनमें से चुनें {', '.join(FONTS)} (unknown font)")
    if st.get("transitions") and st["transitions"] not in TRANSITIONS:
        e.append(f"style.transitions: इनमें से चुनें {', '.join(TRANSITIONS)} (unknown transition)")
    if st.get("callout_style") and st["callout_style"] not in CALLOUT_STYLES:
        e.append(f"style.callout_style: इनमें से चुनें {', '.join(CALLOUT_STYLES)} (unknown callout style)")
    if len(n["music"]["mood"]) > 40:
        e.append("music.mood: 40 अक्षर तक (music mood too long)")
    if not isinstance(n["music"].get("ducking"), bool):
        e.append("music.ducking: true/false")
    if n["brand_kit"] is not None and not isinstance(n["brand_kit"], str):
        e.append("brand_kit: channel id या null (brand_kit must be a channel id)")
    if len(n["prompt_hints"]) > MAX_HINTS:
        e.append(f"prompt_hints: {MAX_HINTS} अक्षर तक (prompt hints too long)")
    hv = n["hook_variants"]
    if not isinstance(hv, int) or isinstance(hv, bool) or not HOOK_VARIANTS[0] <= hv <= HOOK_VARIANTS[1]:
        e.append(f"hook_variants: {HOOK_VARIANTS[0]}–{HOOK_VARIANTS[1]} (how many opening hooks to write)")
    return (not e), e


# ---------------------------------------------------------------- storage
def _ws(user: dict | None) -> str | None:
    return (user or {}).get("workspace_id")


def _from_row(row: dict) -> dict:
    p = normalize(row.get("settings") or {})
    p.update(id=row["id"], name=row["name"], builtin=False, owner_id=row.get("created_by"),
             created_at=row.get("created_at"), updated_at=row.get("updated_at"))
    return p


def _row(pattern_id: str, workspace_id: str) -> dict | None:
    row = db.get("patterns", pattern_id)
    return row if row and row["workspace_id"] == workspace_id else None


def get_pattern(pattern_id: str, user: dict | None = None) -> dict | None:
    """Built-in by id, else the user's workspace's own pattern. None when not found / other workspace."""
    pid = str(pattern_id or "")
    if pid in _builtin():
        return copy.deepcopy(_builtin()[pid])
    ws = _ws(user)
    if not ws or not pid:
        return None
    row = _row(pid, ws)
    return _from_row(row) if row else None


def list_patterns(user: dict | None) -> list[dict]:
    """Built-ins first (in file order), then the workspace's own (newest first)."""
    out = [copy.deepcopy(p) for p in _builtin().values()]
    ws = _ws(user)
    if ws:
        rows = db.rows(db.conn().execute("SELECT * FROM patterns WHERE workspace_id = ? ORDER BY updated_at DESC", (ws,)))
        out += [_from_row(r) for r in rows]
    return out


def _check_owner_rules(p: dict, user: dict | None, before: dict | None = None) -> None:
    if p["engine"] == "remotion" and (before or {}).get("engine") != "remotion":
        from .renderers import REMOTION_LICENCE_MSG, is_owner
        if not is_owner(user):
            raise PatternError([REMOTION_LICENCE_MSG], 403)
    if p.get("brand_kit"):
        ch = db.get("channels", p["brand_kit"])
        if not ch or ch["workspace_id"] != _ws(user):
            raise PatternError(["brand_kit: यह channel आपके workspace में नहीं है (channel not found)"])


def save_pattern(pattern: dict, user: dict) -> dict:
    """Validate and store. `pattern["id"]` of an existing pattern of this workspace → update; a built-in id → error
    (read-only, clone it first); anything else → a new pattern with a new id. Returns the stored pattern."""
    ws = _ws(user)
    if not ws:
        raise PatternError(["login चाहिए (a user with a workspace is required)"], 401)
    ok, errors = validate_pattern(pattern)
    if not ok:
        raise PatternError(errors)
    p = normalize(pattern)
    pid = str(pattern.get("id") or "")
    if pid and pid in _builtin():
        raise PatternError(["built-in pattern नहीं बदलता — पहले copy बनाएँ (built-in patterns are read-only; clone it)"], 403)
    existing = _row(pid, ws) if pid else None
    _check_owner_rules(p, user, _from_row(existing) if existing else None)
    body = {k: v for k, v in p.items() if k not in ("id", "name", "builtin", "owner_id", "created_at", "updated_at")}
    now = db.now()
    with db.tx() as c:
        if existing:
            db.update(c, "patterns", existing["id"], {"name": p["name"], "settings": body, "updated_at": now})
            new_id = existing["id"]
        else:
            new_id = db.new_id()
            db.insert(c, "patterns", {"id": new_id, "workspace_id": ws, "name": p["name"], "settings": body,
                                      "created_by": user.get("id"), "created_at": now, "updated_at": now})
    return get_pattern(new_id, user)  # type: ignore[return-value]


def clone_pattern(pattern_id: str, user: dict, name: str | None = None) -> dict:
    """Copy a built-in or own pattern into the user's workspace (always editable). The copy keeps the engine, except
    that a Remotion pattern cloned by someone who is not the owner falls back to Revideo."""
    src = get_pattern(pattern_id, user)
    if not src:
        raise PatternError(["pattern नहीं मिला (pattern not found)"], 404)
    p = {k: v for k, v in src.items() if k not in ("id", "builtin", "owner_id", "created_at", "updated_at")}
    p["name"] = (str(name).strip() if name else f"{src['name']} (copy)")[:MAX_NAME]
    if p["engine"] == "remotion":
        from .renderers import is_owner
        if not is_owner(user):
            p["engine"] = "revideo"
    return save_pattern(p, user)


def delete_pattern(pattern_id: str, user: dict) -> bool:
    """Delete an own pattern. Built-ins → PatternError (read-only). Not found → False."""
    if pattern_id in _builtin():
        raise PatternError(["built-in pattern नहीं हटता (built-in patterns cannot be deleted)"], 403)
    ws = _ws(user)
    row = _row(pattern_id, ws) if ws else None
    if not row:
        return False
    with db.tx() as c:
        c.execute("DELETE FROM patterns WHERE id = ?", (row["id"],))
    return True


def options() -> dict:
    """Choices for the editor form."""
    return {"engines": list(ENGINES), "sizes": list(SIZES), "languages": list(LANGUAGES), "categories": CATEGORIES,
            "scene_types": list(SCENE_TYPES), "caption_styles": list(caption_styles()), "fonts": list(FONTS),
            "transitions": list(TRANSITIONS), "callout_styles": list(CALLOUT_STYLES),
            "hook_variants": list(range(HOOK_VARIANTS[0], HOOK_VARIANTS[1] + 1)),
            "limits": {"min_seconds": MIN_SECONDS, "max_seconds": MAX_SECONDS, "max_rows": MAX_ROWS,
                       "max_words": scenejson.MAX_WORDS, "min_scene": scenejson.MIN_SCENE, "max_scene": scenejson.MAX_SCENE},
            "default_durations": scenejson.DEFAULT_DUR}


def summary(p: dict) -> dict:
    """Small view for grids: totals of the structure."""
    rows = p.get("structure") or []
    return {"rows": len(rows), "structure_seconds": round(sum(float(r.get("duration_hint") or 0) for r in rows if isinstance(r, dict)), 1)}
