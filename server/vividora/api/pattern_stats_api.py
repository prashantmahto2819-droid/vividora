"""Reach loop API: pattern performance per channel (engine/pattern_stats.py) + hook variants at approval.

GET  /pattern-stats?channel=&pattern=         → {channel, leaderboard, hooks, videos, hint, channels}
GET  /pattern-stats/patterns/{pattern_id}     → {pattern_id, summary, hooks, videos, hint}       (?channel=)
GET  /pattern-stats/channels                  → {channels: [{channel_id, name, tracked, best, patterns}]}
POST /pattern-stats/refresh                   → sync published pattern videos + pull due numbers (editor)
POST /pattern-stats/track                     {project_id, platform, video_id?, published_at?, url?} → row (editor)
POST /pattern-stats/rows/{row_id}/numbers     {checkpoint?: 24h|72h|7d|manual, views, avg_view_pct, ctr, …} (editor)

GET  /pattern-reach/review                    → pattern projects waiting for approval that have hook variants
GET  /pattern-reach/projects/{project_id}     → {variants, hook_variant, platform_meta, rerender}
POST /pattern-reach/projects/{project_id}/hook {variant} → same hook: nothing to do; another: re-render with that
                                               hook (new pattern_video job, scene_override — no new AI call) (editor)

Everything is scoped to the caller's workspace; another workspace's ids answer 404.
"""

from __future__ import annotations

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.routing import Route

from .. import db, queue, service
from ..engine import pattern_stats as PS
from .deps import ApiError, body, ok, require


def _channel(user: dict, cid: str | None) -> str | None:
    if not cid:
        return None
    ch = db.get("channels", cid)
    if not ch or ch["workspace_id"] != user["workspace_id"]:
        raise ApiError(404, "channel नहीं मिला")
    return ch["id"]


def _fail(e: PS.StatsError):
    raise ApiError(e.status, str(e))


@require("viewer")
async def overview(request: Request, user: dict):
    ws = user["workspace_id"]
    ch = _channel(user, request.query_params.get("channel"))
    pid = request.query_params.get("pattern") or None
    return ok({"channel": ch, "leaderboard": PS.rank_patterns(ws, ch), "hooks": PS.rank_hooks(ws, ch, pid),
               "videos": PS.videos(ws, ch, pid)[:200], "hint": PS.prompt_hint(ws, ch, pid), "channels": PS.channels_board(ws),
               "weights": PS.WEIGHTS, "checkpoints": list(PS.CHECKPOINTS)})


@require("viewer")
async def per_pattern(request: Request, user: dict):
    ws = user["workspace_id"]
    ch = _channel(user, request.query_params.get("channel"))
    pid = request.path_params["pattern_id"]
    board = PS.rank_patterns(ws, ch)
    return ok({"pattern_id": pid, "summary": next((r for r in board if r["pattern_id"] == pid), None),
               "rank": next((i + 1 for i, r in enumerate(board) if r["pattern_id"] == pid), None), "of": len(board),
               "hooks": PS.rank_hooks(ws, ch, pid), "videos": PS.videos(ws, ch, pid)[:100], "hint": PS.prompt_hint(ws, ch, pid)})


@require("viewer")
async def channels(request: Request, user: dict):
    return ok({"channels": PS.channels_board(user["workspace_id"])})


@require("editor")
async def refresh(request: Request, user: dict):
    ws = user["workspace_id"]
    r = await run_in_threadpool(lambda: PS.pull(ws))
    with db.tx() as c:
        service.log(c, ws, "pattern_stats.refresh", user_id=user["id"], detail={k: r[k] for k in ("tracked_new", "updated")})
    return ok({**r, "errors": r["errors"][:10]})


@require("editor")
async def track(request: Request, user: dict):
    d = await body(request)
    try:
        row = PS.track(user["workspace_id"], str(d.get("project_id") or ""), str(d.get("platform") or ""),
                       video_id=d.get("video_id"), published_at=d.get("published_at"), url=d.get("url"))
    except PS.StatsError as e:
        _fail(e)
    return ok(PS.video_view(row), 201)


@require("editor")
async def numbers(request: Request, user: dict):
    d = await body(request)
    nums = d.get("numbers") if isinstance(d.get("numbers"), dict) else {k: v for k, v in d.items() if k in PS.METRICS}
    try:
        row = PS.set_numbers(user["workspace_id"], request.path_params["row_id"], nums, str(d.get("checkpoint") or "manual"))
    except PS.StatsError as e:
        _fail(e)
    return ok(PS.video_view(row))


# ---------------------------------------------------------------- hook variants at approval
def _project(user: dict, pid: str) -> dict:
    p = db.get("projects", pid)
    if not p or p["workspace_id"] != user["workspace_id"]:
        raise ApiError(404, "project नहीं मिला")
    return p


def _variants_view(p: dict) -> dict:
    from ..engine.pattern_pipeline import HOOK_STYLES
    run = (p.get("meta") or {}).get("pattern_run") or {}
    vs = [{"id": v.get("id"), "style": v.get("style"), "label": HOOK_STYLES.get(v.get("style") or "", v.get("style")),
           "text": (v.get("scene") or {}).get("text"), "sub": (v.get("scene") or {}).get("sub"), "say": v.get("say"),
           "source": v.get("source")} for v in run.get("hook_variants") or [] if isinstance(v, dict)]
    return {"project_id": p["id"], "title": p["title"], "status": p["status"], "pattern_id": run.get("pattern_id"),
            "pattern_name": run.get("pattern_name"), "hook_variant": int(run.get("hook_variant") or 0), "variants": vs,
            "platform_meta": run.get("platform_meta") or {}, "rerender": run.get("rerender")}


@require("viewer")
async def review(request: Request, user: dict):
    rows = db.rows(db.conn().execute(
        "SELECT * FROM projects WHERE workspace_id = ? AND kind = 'pattern' AND status IN ('review_output', 'rendering') "
        "ORDER BY updated_at DESC LIMIT 30", (user["workspace_id"],)))
    out = [_variants_view(p) for p in rows]
    return ok({"projects": [v for v in out if len(v["variants"]) > 1 or v["rerender"]]})


@require("viewer")
async def project_variants(request: Request, user: dict):
    return ok(_variants_view(_project(user, request.path_params["project_id"])))


@require("editor")
async def pick_hook(request: Request, user: dict):
    from ..engine.pattern_pipeline import apply_hook
    from .pattern_run_api import KIND
    p = _project(user, request.path_params["project_id"])
    d = await body(request)
    run = (p.get("meta") or {}).get("pattern_run") or {}
    try:
        want = int(d.get("variant"))
    except (TypeError, ValueError):
        raise ApiError(422, "variant: hook का नंबर चाहिए") from None
    var = next((v for v in run.get("hook_variants") or [] if isinstance(v, dict) and v.get("id") == want), None)
    if var is None:
        raise ApiError(404, "यह hook variant नहीं है")
    if p["status"] != "review_output":
        raise ApiError(409, "hook सिर्फ़ मंज़ूरी से पहले बदलता है (only while the video waits for approval)")
    if want == int(run.get("hook_variant") or 0):
        return ok({"changed": False, **_variants_view(p)})
    base = run.get("base") or {}
    if not isinstance(base.get("doc"), dict):
        raise ApiError(409, "इस video के scenes save नहीं हैं — नया run चलाएँ")
    job_row = db.row(db.conn().execute("SELECT * FROM jobs WHERE project_id = ? AND kind = ? ORDER BY created_at DESC LIMIT 1",
                                       (p["id"], KIND)).fetchone())
    if not job_row:
        raise ApiError(409, "पिछला pattern job नहीं मिला — नया run चलाएँ")
    doc, nar = apply_hook(base["doc"], base.get("narration") or [], var)
    payload = {**(job_row.get("payload") or {}),
               "scene_override": {"doc": doc, "narration": nar, "source": base.get("source") or "llm"},
               "hook_variants": run.get("hook_variants"), "hook_variant": want,
               "user": {"id": user["id"], "role": user.get("role"), "workspace_id": user["workspace_id"]}}
    with db.tx() as c:
        job = queue.enqueue(c, p["id"], KIND, payload)
        meta = {**(p.get("meta") or {}), "pattern_run": {**run, "stage": "queued", "rerender": {"job_id": job["id"], "variant": want,
                                                                                               "at": db.now()}}}
        db.update(c, "projects", p["id"], {"meta": meta, "updated_at": db.now()})
        service.set_status(c, p["id"], "rendering", f"hook {want + 1} ({var.get('style')}) के साथ video फिर से बन रही है")
        service.log(c, user["workspace_id"], "pattern.hook_pick", user_id=user["id"], project_id=p["id"],
                    detail={"variant": want, "style": var.get("style")})
    return ok({"changed": True, "job_id": job["id"], "variant": want}, 202)


routes = [
    Route("/pattern-stats", overview),
    Route("/pattern-stats/channels", channels),
    Route("/pattern-stats/patterns/{pattern_id}", per_pattern),
    Route("/pattern-stats/refresh", refresh, methods=["POST"]),
    Route("/pattern-stats/track", track, methods=["POST"]),
    Route("/pattern-stats/rows/{row_id}/numbers", numbers, methods=["POST"]),
    Route("/pattern-reach/review", review),
    Route("/pattern-reach/projects/{project_id}", project_variants),
    Route("/pattern-reach/projects/{project_id}/hook", pick_hook, methods=["POST"]),
]
