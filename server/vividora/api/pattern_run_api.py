"""Pattern run: topic + pattern → a finished video waiting for approval (engine/pattern_pipeline.py).

POST /api/patterns/{id}/run      {topic, notes?, script?, channel_id?, engine_override?, assets?[library ids]}
                                 → 202 {job_id, project_id, engine, warnings}
GET  /api/patterns/runs/{job_id} → {job: {id, status, progress, message, error}, project: {id, title, status, status_note}}

A new project (kind "pattern") is made in the caller's workspace; the `pattern_video` job runs on the CPU worker
like every render (queue priority "heavy", per-user round-robin), so one person's videos never block the others.
When the job is done (`on_done`, called by service.after_job) the video is the project's render and the project is
in review_output — the same "देखें और मंज़ूरी दें" state (dashboard approve / WhatsApp "ok CODE") as autopilot.
"""

from __future__ import annotations


from starlette.requests import Request
from starlette.routing import Route

from .. import db, notify, queue, service
from ..engine import renderers
from .deps import ApiError, body, ok, require

KIND = "pattern_video"
LABEL = "pattern"


def _get_pattern(pattern_id: str, user: dict) -> dict | None:
    """engine/patterns.get_pattern(id, user): built-ins, or a pattern of the user's own workspace."""
    from ..engine.patterns import get_pattern
    return get_pattern(pattern_id, user)


def _can_use(pattern: dict, user: dict) -> bool:
    if pattern.get("builtin"):
        return True
    owner = pattern.get("owner_id")
    ws = pattern.get("workspace_id")
    return owner in (user["id"], user["workspace_id"]) or ws == user["workspace_id"]


def _engine(pattern: dict, override: str | None, user: dict) -> tuple[str | None, list[str]]:
    """The engine this run asks for. Remotion: only the owner (renderers.allowed). An explicit override that is not
    allowed is refused; a pattern that names Remotion falls back to Revideo for everyone else, with a warning."""
    warnings: list[str] = []
    want = (override or "").strip().lower() or (str(pattern.get("engine") or "").strip().lower() or None)
    if want and want not in renderers.ENGINES and want != "auto":
        raise ApiError(422, f"engine '{want}' नहीं है — revideo / remotion / ffmpeg में से चुनें")
    if want == "remotion":
        allowed, why = renderers.allowed("remotion", user)
        if not allowed:
            if override:
                raise ApiError(403, why)
            warnings.append("pattern में Remotion है, पर Remotion सिर्फ़ owner के लिए — Revideo से बनेगा")
            want = "revideo"
    return want, warnings


def _library_file(item_id: str | None, workspace_id: str) -> dict | None:
    if not item_id:
        return None
    row = db.get("library", item_id)
    if not row or (row["workspace_id"] != workspace_id and row.get("source") != "starter"):
        return None
    return {"id": row["id"], "path": row["path"]}


def build_payload(c, project: dict, pattern: dict, user: dict, data: dict, engine: str | None) -> dict:
    """Everything the worker needs (it has no database): pattern, text, brand kit, logo/music files, engine, user."""
    from ..autopilot_flow import channel_and_library
    from ..engine import themes
    ch_settings, lib = channel_and_library(project, c)
    brand = dict(ch_settings.get("brand") or {})        # the project's channel (request → pattern.brand_kit → first)
    logo = _library_file(brand.get("logo_id"), project["workspace_id"])
    music = None
    mood = (pattern.get("music") or {}).get("mood")
    if mood != "none" and (pattern.get("music") or {}).get("enabled", True):
        mid = themes.pick_music(lib, mood or brand.get("music_mood"), seed=project["id"])
        music = _library_file(mid, project["workspace_id"])
    assets = []
    for aid in data.get("assets") or []:
        f = _library_file(str(aid), project["workspace_id"])
        if f:
            assets.append(f["path"])
    out = {"pattern": pattern, "topic": str(data.get("topic") or "").strip()[:300], "notes": str(data.get("notes") or "")[:4000],
            "script": str(data.get("script") or "")[:8000], "assets": assets,
            "brand": {k: brand[k] for k in ("primary", "highlight", "secondary", "accent", "font", "name", "handle", "watermark_pos")
                      if brand.get(k)},
            "logo": logo, "music": music, "engine": engine, "label": LABEL,
            "reach_hint": _reach_hint(project, pattern),
            **({"hook_variants_n": int(data["hook_variants"])} if str(data.get("hook_variants") or "").isdigit() else {}),
            "user": {"id": user["id"], "role": user.get("role"), "workspace_id": user["workspace_id"],
                     **({"_api_key": user["_api_key"]} if user.get("_api_key") else {})}}
    if data.get("rig_id"):        # 3D product explainer: the parts rig of a 3d_model (api/product3d_api.py)
        from .product3d_api import payload_rig
        out["rig"] = payload_rig(str(data["rig_id"]), project["workspace_id"])
    return out


def _reach_hint(project: dict, pattern: dict) -> str:
    """'What worked on this channel' from published pattern videos (engine/pattern_stats) → a line for the prompt."""
    try:
        from ..engine import pattern_stats
        return pattern_stats.prompt_hint(project["workspace_id"], project.get("channel_id"), pattern.get("id"))
    except Exception:  # noqa: BLE001 — a hint is optional; never block a run
        return ""


def start_run(user: dict, pattern_id: str, topic: str, *, notes: str | None = None, script: str | None = None,
              channel_id: str | None = None, engine_override: str | None = None, assets: list | None = None,
              meta: dict | None = None, hook_variants: int | str | None = None, rig_id: str | None = None) -> dict:
    """Start one pattern video (the route below and the content calendar both call this). Raises ApiError.
    → {job_id, project_id, engine, warnings}. `meta` is merged into the project's meta (e.g. {"calendar": {...}})."""
    topic = str(topic or "").strip()
    if not topic:
        raise ApiError(422, "topic लिखें")
    try:
        pattern = _get_pattern(pattern_id, user)
    except LookupError:
        pattern = None
    if not pattern or not _can_use(pattern, user):
        raise ApiError(404, "pattern नहीं मिला")
    engine, warnings = _engine(pattern, engine_override, user)
    channel_id = channel_id or pattern.get("brand_kit") or None
    data = {"topic": topic, "notes": notes, "script": script, "assets": assets or [], "hook_variants": hook_variants, "rig_id": rig_id}
    from .projects import new_project_row
    with db.tx() as c:
        p = new_project_row(user, {"title": topic[:200], "language": pattern.get("language") or "hi", "kind": "pattern",
                                   "channel_id": channel_id})
        p["status"], p["status_note"] = "rendering", f"pattern «{pattern.get('name') or pattern.get('id')}» से video बन रही है"
        p["meta"] = {**(meta or {}), "pattern_run": {"pattern_id": pattern.get("id"), "pattern_name": pattern.get("name"), "topic": topic,
                                                     "stage": "queued", "engine": engine, "warnings": warnings}}
        db.insert(c, "projects", p)
        payload = build_payload(c, p, pattern, user, data, engine)
        payload["warnings"] = warnings
        job = queue.enqueue(c, p["id"], KIND, payload)
        service.log(c, user["workspace_id"], "pattern.run", user_id=user["id"], project_id=p["id"],
                    detail={"pattern_id": pattern.get("id"), "topic": topic[:120], **({"via": "calendar"} if meta and meta.get("calendar") else {})})
    return {"job_id": job["id"], "project_id": p["id"], "engine": engine or "default", "warnings": warnings}


@require("editor")
async def run(request: Request, user: dict):
    data = await body(request)
    out = start_run(user, request.path_params["pattern_id"], data.get("topic"), notes=data.get("notes"), script=data.get("script"),
                    channel_id=data.get("channel_id"), engine_override=data.get("engine_override"), assets=data.get("assets"),
                    hook_variants=data.get("hook_variants"), rig_id=data.get("rig_id"))
    return ok(out, 202)


@require("viewer")
async def run_status(request: Request, user: dict):
    job = db.get("jobs", request.path_params["job_id"])
    p = db.get("projects", job["project_id"]) if job else None
    if not job or not p or p["workspace_id"] != user["workspace_id"] or job["kind"] != KIND:
        raise ApiError(404, "job नहीं मिला")
    return ok({"job": {k: job.get(k) for k in ("id", "kind", "status", "progress", "message", "error", "created_at", "finished_at")},
               "project": {k: p.get(k) for k in ("id", "title", "status", "status_note")},
               "pattern_run": (p.get("meta") or {}).get("pattern_run")})


def on_done(c, job: dict, result: dict) -> None:
    """service.after_job for `pattern_video`: the video becomes the project's render → review_output (approval)."""
    pid = job["project_id"]
    p = db.get("projects", pid)
    if p is None:
        return
    for f in result.get("files") or []:
        service.replace_assets(c, pid, f["kind"], f.get("label"), keep_path=f["path"])
        service.add_asset(c, pid, f["kind"], f["path"], label=f.get("label"), mime=f.get("mime"), meta=f.get("meta"))
    from .. import saas
    saas.add_usage(c, p["workspace_id"], render_seconds=float(result.get("duration") or 0), ai_calls=int(result.get("llm_calls") or 0))
    warns = [w for w in result.get("warnings") or [] if w]
    run_meta = {**((p.get("meta") or {}).get("pattern_run") or {}), "stage": "ready", "scene": result.get("scene"),
                "narration": result.get("narration"), "source": result.get("source"), "engine": result.get("engine"),
                "fell_back": bool(result.get("fell_back")), "warnings": warns, "finished_at": db.now(),
                # reach loop (engine/pattern_stats): hook variants to pick from at approval + which one is rendered
                "base": result.get("base"), "hook_variants": result.get("hook_variants") or [],
                "hook_variant": int(result.get("hook_variant") or 0), "rerender": None}
    upd = {"meta": {**(p.get("meta") or {}), "pattern_run": run_meta, "duration": result.get("duration")}, "updated_at": db.now()}
    if (result.get("transcript") or {}).get("segments"):
        upd["transcript"] = result["transcript"]
    try:   # per-platform title / description / hashtags (offline helpers — no AI call inside the transaction)
        from ..engine import pattern_pipeline
        hv = run_meta["hook_variants"]
        hook = next((str(v.get("scene", {}).get("text") or "") for v in hv if v.get("id") == run_meta["hook_variant"]), "")
        run_meta["platform_meta"] = pattern_pipeline.platform_metadata(
            {**p, "meta": upd["meta"], "transcript": upd.get("transcript") or p.get("transcript")},
            {"size": "16:9" if str(((result.get("scene") or {}).get("video") or {}).get("size")) == "1920x1080" else "9:16"},
            hook=hook)
    except Exception:  # noqa: BLE001
        run_meta["platform_meta"] = {}
    db.update(c, "projects", pid, upd)
    src = {"llm": "AI", "llm_retry": "AI (दूसरी कोशिश)", "heuristic": "सादे नियम"}.get(result.get("source") or "", "")
    note = f"✅ pattern video तैयार ({result.get('engine') or ''}{', ' + src if src else ''}) — देखें और मंज़ूरी दें (code {notify.code_for(pid)})"
    if warns:
        note += " · ⚠ " + "; ".join(warns[:2])
    service.set_status(c, pid, "review_output", note[:480])
    notify.on_event("review_output", db.get("projects", pid), "pattern video" + (f" · ⚠ {warns[0][:120]}" if warns else ""))


routes = [
    Route("/patterns/{pattern_id}/run", run, methods=["POST"]),
    Route("/patterns/runs/{job_id}", run_status),
]
