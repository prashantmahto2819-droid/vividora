"""Render engine registry — one scene JSON (engine/scenejson.py), several engines.

    revideo   DEFAULT. Node sidecar (render-service/), MIT licence — for every user.
    remotion  OFF by default. Only when REMOTION_ENABLED=1 AND the requesting user is the server's owner
              (admin of the operator workspace, dashboard login). Remotion's licence is free only for individuals /
              companies of up to 3 people; a company of 4+ needs a Company License, however many users touch it.
    ffmpeg    Fallback in this process (FFmpeg + libass) for the simple scene types, so something always renders.

    from vividora.engine import renderers
    res = renderers.render_scene(doc_or_llm_text, out_path, user=user, engine=None, on_progress=cb)
    # → {"engine": "revideo", "path": ..., "warnings": [...], "fell_back": False, "duration": 24.0}

Env: RENDER_SERVICE_URL, RENDER_SERVICE_TOKEN, RENDER_TIMEOUT_S (1800), RENDER_POLL_S (2),
RENDER_ENGINE_DEFAULT (revideo), RENDER_FALLBACK_FFMPEG (1), REMOTION_ENABLED (0), OPERATOR_WORKSPACE.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from .. import scenejson
from .base import (Engine, EngineNotAllowed, EngineUnavailable, ProgressFn, RenderError, UnsupportedScenes,
                   env_bool)
from .ffmpeg_scenes import FFmpegSceneEngine
from .node_engines import RemotionEngine, RevideoEngine
from .sidecar import SidecarClient

__all__ = ["Engine", "EngineNotAllowed", "EngineUnavailable", "RenderError", "UnsupportedScenes", "SidecarClient",
           "DEFAULT", "ENGINES", "get", "choose", "allowed", "is_owner", "listing", "render_scene"]

log = logging.getLogger("vividora.renderers")
DEFAULT = "revideo"
ENGINES: dict[str, type[Engine]] = {"revideo": RevideoEngine, "remotion": RemotionEngine, "ffmpeg": FFmpegSceneEngine}

REMOTION_LICENCE_MSG = (
    "Remotion सिर्फ़ server के owner के personal channel के लिए चालू है। Remotion अकेले व्यक्ति (या 3 लोगों तक की company) "
    "के लिए मुफ़्त है; 4 या ज़्यादा लोगों की company को Company License खरीदना पड़ता है — चाहे कितने भी लोग इसे इस्तेमाल करें। "
    "Revideo (MIT, default) चुनें। "
    "(Remotion is enabled only for the server owner's personal channel. It is free for individuals and companies of up "
    "to 3 people; a company of 4+ people needs a Remotion Company License regardless of how many people use it. "
    "Use Revideo, the MIT-licensed default.)")
REMOTION_OFF_MSG = (
    "Remotion बंद है (REMOTION_ENABLED=1 नहीं)। Licence की वजह से default में बंद रहता है — Revideo इस्तेमाल करें। "
    "(Remotion is switched off — REMOTION_ENABLED is not 1. It is off by default because of its licence; use Revideo.)")


MODEL3D_FALLBACK_MSG = ("3D renderer चालू नहीं (MODEL3D_SIDECAR / BLENDER_BIN) — model3d को parts editor की snapshots से "
                        "FFmpeg ने बनाया (no 3D renderer: model3d drawn from the editor's snapshots with FFmpeg)")


def get(name: str) -> Engine:
    cls = ENGINES.get((name or "").strip().lower())
    if not cls:
        raise RenderError(f"'{name}' नाम का render engine नहीं है; इनमें से चुनें: {', '.join(ENGINES)} "
                          f"(unknown render engine)")
    return cls()


def _operator_workspace() -> str | None:
    op = os.getenv("OPERATOR_WORKSPACE") or ""
    if op:
        return op
    try:
        from ...config import settings
        if settings.operator_workspace:
            return settings.operator_workspace
        from ... import db
        row = db.conn().execute("SELECT id FROM workspaces ORDER BY created_at LIMIT 1").fetchone()
        return row[0] if row else None
    except Exception:  # noqa: BLE001 — no database here (tests, scripts): nobody is the owner
        return None


def is_owner(user: dict | None) -> bool:
    """The server's owner = admin of the operator workspace, logged in on the dashboard (never through an API key).
    Same rule as api/providers_api._operator."""
    if not user or user.get("_api_key") or user.get("role") != "admin":
        return False
    op = _operator_workspace()
    return bool(op) and user.get("workspace_id") == op


def allowed(name: str, user: dict | None) -> tuple[bool, str]:
    """May this user pick this engine? → (yes?, reason when not)."""
    if name == "remotion":
        if not env_bool("REMOTION_ENABLED"):
            return False, REMOTION_OFF_MSG
        if not is_owner(user):
            return False, REMOTION_LICENCE_MSG
    return True, ""


def _default_name(user: dict | None) -> str:
    name = (os.getenv("RENDER_ENGINE_DEFAULT") or DEFAULT).strip().lower()
    if name not in ENGINES or name == "auto" or not allowed(name, user)[0]:
        return DEFAULT       # a remotion default never leaks to other users
    return name


def choose(name: str | None, user: dict | None, doc: dict | None = None) -> Engine:
    """Pick the engine. None/"" → RENDER_ENGINE_DEFAULT (revideo). "auto" → revideo when the sidecar is configured,
    else ffmpeg. Remotion is refused (EngineNotAllowed) unless REMOTION_ENABLED=1 and the user is the owner."""
    n = (name or "").strip().lower() or _default_name(user)
    if n == "auto":
        rv = RevideoEngine()
        n = "revideo" if rv.available()[0] else "ffmpeg"
    ok, why = allowed(n, user)
    if not ok:
        raise EngineNotAllowed(why)
    eng = get(n)
    if doc is not None:
        eng.require_types(doc)
    return eng


def listing(user: dict | None) -> list[dict]:
    """Engines for a picker in the UI / API: name, label, licence, types, ready, allowed, reason, default."""
    out = []
    default = _default_name(user)
    for n in ENGINES:
        info = get(n).info()
        ok, why = allowed(n, user)
        info.update(allowed=ok, reason=why or info["reason"], default=n == default)
        out.append(info)
    return out


def render_scene(doc: Any, out: str | Path, *, user: dict | None, engine: str | None = None,
                 on_progress: ProgressFn | None = None, fallback: bool | None = None,
                 voice_duration: float | None = None) -> dict:
    """Parse → validate → normalize → render with the chosen engine. When a sidecar engine is not reachable and
    every scene type is one FFmpeg can draw, the FFmpeg engine takes over (RENDER_FALLBACK_FFMPEG=0 turns it off)."""
    norm, warnings = scenejson.prepare(doc, voice_duration=voice_duration)
    try:
        eng = choose(engine, user, norm)
    except UnsupportedScenes:
        ff = FFmpegSceneEngine()          # model3d without a 3D renderer: the snapshot fallback (docs/product-3d.md)
        if "model3d" not in scenejson.types_used(norm) or ff.unsupported(norm) or not ff.available()[0]:
            raise
        warnings.append(MODEL3D_FALLBACK_MSG)
        eng = ff
    if eng.name == "revideo" and norm["video"]["fps"] != 30:
        warnings.append(f"video.fps: Revideo project 30 fps पर बनता है, {norm['video']['fps']} नहीं "
                        "(Revideo renders at 30 fps)")
        norm["video"]["fps"] = 30
    fb = env_bool("RENDER_FALLBACK_FFMPEG", True) if fallback is None else fallback
    out = Path(out)
    try:
        path = eng.render(norm, out, on_progress)
        return {"engine": eng.name, "path": str(path), "warnings": warnings, "fell_back": False,
                "duration": norm["video"]["duration"]}
    except EngineUnavailable as e:
        ff = FFmpegSceneEngine()
        if not fb or eng.name == "ffmpeg" or ff.unsupported(norm) or not ff.available()[0]:
            raise
        log.warning("%s engine unavailable (%s) — falling back to ffmpeg", eng.name, e)
        warnings.append(f"{eng.name} उपलब्ध नहीं था, FFmpeg से बनाया ({eng.name} unavailable, rendered with FFmpeg): {e}")
        path = ff.render(norm, out, on_progress)
        return {"engine": "ffmpeg", "path": str(path), "warnings": warnings, "fell_back": True,
                "duration": norm["video"]["duration"]}
