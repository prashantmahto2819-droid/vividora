"""Content Calendar API (engine/pattern_calendar.py): series = pattern + channel + cadence + topic queue + platform plan.

GET    /api/calendar                          → {series:[…+counts,next_run], patterns:[{id,name,size}], days, platforms, sources, enabled}
POST   /api/calendar/series                   {name?, pattern_id, channel_id?, cadence:{days,times,timezone}, per_run, max_per_day,
                                               max_open, topic_source, auto_refill, niche, language, notes, platforms, publish_timing,
                                               spend:{max_usd_month,min_left_usd}, active, topics?:"many lines"} → series
GET    /api/calendar/series/{id}              → {series, queue, upcoming, history, spend_month}
PUT    /api/calendar/series/{id}              (same fields as POST)
DELETE /api/calendar/series/{id}
POST   /api/calendar/series/{id}/topics       {text?, format?: "csv"|"lines", topics?:[{topic,notes}]} → {added}
POST   /api/calendar/series/{id}/reorder      {ids:[topic ids in the new order]}
POST   /api/calendar/series/{id}/ideas        {source: "ai"|"radar", count?, add?: bool} → {ideas, added}
POST   /api/calendar/series/{id}/run-now      {topic_id?} → {started, skipped}
PUT    /api/calendar/topics/{id}              {topic?, notes?}
POST   /api/calendar/topics/{id}/skip         {undo?: bool}   (undo = back into the queue, also for failed ones)
DELETE /api/calendar/topics/{id}
GET    /api/calendar/upcoming                 → every active series' next slots
GET    /api/calendar/history?series=          → started topics with their projects (links for approval)

Viewers read; editors change and run; everything is scoped to the caller's workspace.
"""

from __future__ import annotations

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.routing import Route

from ..engine import pattern_calendar as PC
from .deps import ApiError, body, ok, require


def _series(user: dict, sid: str) -> dict:
    s = PC.get_series(user["workspace_id"], sid)
    if not s:
        raise ApiError(404, "series नहीं मिली")
    return s


def _err(e: Exception) -> ApiError:
    if isinstance(e, LookupError):
        return ApiError(404, "नहीं मिला")
    return ApiError(422, str(e))


@require("viewer")
async def overview(request: Request, user: dict):
    pats = []
    try:
        from ..engine.patterns import list_patterns
        pats = [{"id": p["id"], "name": p.get("name"), "size": p.get("size"), "category": p.get("category"), "builtin": bool(p.get("builtin"))}
                for p in list_patterns(user)]
    except Exception:  # noqa: BLE001
        pass
    return ok({"series": PC.list_series(user["workspace_id"]), "patterns": pats, "days": PC.DAYS, "platforms": list(PC.PLATFORMS),
               "sources": list(PC.SOURCES), "statuses": list(PC.STATUSES), "enabled": PC.enabled(), "defaults": PC.DEFAULT_SERIES})


@require("editor")
async def create(request: Request, user: dict):
    data = await body(request)
    try:
        s = PC.create_series(user, data)
    except PC.CalendarError as e:
        raise _err(e)
    if data.get("topics"):
        PC.add_topics(user["workspace_id"], s["id"], PC.parse_paste(str(data["topics"]), data.get("format")))
    return ok(PC.get_series(user["workspace_id"], s["id"]), 201)


@require("viewer")
async def detail(request: Request, user: dict):
    s = _series(user, request.path_params["series_id"])
    queue = [PC.topic_view(t) for t in PC.topics_of(s["id"], ("queued",))]
    skipped = [PC.topic_view(t) for t in PC.topics_of(s["id"], ("skipped",), limit=100)]
    return ok({"series": s, "queue": queue, "skipped": skipped, "upcoming": PC.upcoming(s),
               "history": PC.history(user["workspace_id"], s["id"]), "spend_month": PC.series_spend(s["id"])})


@require("editor")
async def update(request: Request, user: dict):
    data = await body(request)
    try:
        return ok(PC.update_series(user, request.path_params["series_id"], data))
    except (PC.CalendarError, LookupError) as e:
        raise _err(e)


@require("editor")
async def remove(request: Request, user: dict):
    if not PC.delete_series(user["workspace_id"], request.path_params["series_id"]):
        raise ApiError(404, "series नहीं मिली")
    return ok()


@require("editor")
async def add(request: Request, user: dict):
    s = _series(user, request.path_params["series_id"])
    data = await body(request)
    items = PC.parse_paste(str(data.get("text") or ""), data.get("format")) if data.get("text") else []
    for it in data.get("topics") or []:
        if isinstance(it, dict) and str(it.get("topic") or "").strip():
            items.append({"topic": str(it["topic"]), "notes": str(it.get("notes") or "")})
        elif isinstance(it, str) and it.strip():
            items.append({"topic": it, "notes": ""})
    if not items:
        raise ApiError(422, "कोई topic नहीं मिला — हर line पर एक topic लिखें")
    rows = PC.add_topics(user["workspace_id"], s["id"], items, source=str(data.get("source") or "manual"))
    return ok({"added": len(rows), "topics": [PC.topic_view(r) for r in rows]}, 201)


@require("editor")
async def reorder(request: Request, user: dict):
    s = _series(user, request.path_params["series_id"])
    data = await body(request)
    ids = [str(i) for i in (data.get("ids") or [])]
    return ok({"moved": PC.reorder(user["workspace_id"], s["id"], ids)})


@require("editor")
async def ideas(request: Request, user: dict):
    s = _series(user, request.path_params["series_id"])
    data = await body(request)
    n = max(1, min(20, int(data.get("count") or 5)))
    try:
        found = await run_in_threadpool(PC.suggest, s, str(data.get("source") or "ai"), n, user=user)
    except PC.CalendarError as e:
        raise _err(e)
    added = PC.add_topics(user["workspace_id"], s["id"], found) if data.get("add") and found else []
    note = None if found else ("AI से जवाब नहीं आया (AI key / IOCP देखें)" if data.get("source", "ai") == "ai"
                               else "radar में अभी कुछ नया नहीं — Trends / Radar चलाएँ")
    return ok({"ideas": found, "added": len(added), "note": note})


@require("editor")
async def run_now(request: Request, user: dict):
    data = await body(request)
    _series(user, request.path_params["series_id"])
    try:
        res = await run_in_threadpool(PC.run_now, user, request.path_params["series_id"], data.get("topic_id") or None)
    except LookupError:
        raise ApiError(404, "series नहीं मिली")
    started = [PC.topic_view(t) for t in res["started"]]
    if not started:
        raise ApiError(409, res["skipped"] or "शुरू नहीं हुआ")
    return ok({"started": started, "skipped": res["skipped"]}, 202)


@require("editor")
async def edit_topic(request: Request, user: dict):
    data = await body(request)
    try:
        return ok(PC.topic_view(PC.update_topic(user["workspace_id"], request.path_params["topic_id"], data)))
    except (PC.CalendarError, LookupError) as e:
        raise _err(e)


@require("editor")
async def skip_topic(request: Request, user: dict):
    data = await body(request)
    try:
        return ok(PC.topic_view(PC.set_skipped(user["workspace_id"], request.path_params["topic_id"], not data.get("undo"))))
    except (PC.CalendarError, LookupError) as e:
        raise _err(e)


@require("editor")
async def delete_topic(request: Request, user: dict):
    try:
        if not PC.delete_topic(user["workspace_id"], request.path_params["topic_id"]):
            raise ApiError(404, "topic नहीं मिला")
    except PC.CalendarError as e:
        raise _err(e)
    return ok()


@require("viewer")
async def upcoming_all(request: Request, user: dict):
    out = []
    for s in PC.list_series(user["workspace_id"]):
        for u in PC.upcoming(s, 5):
            out.append({**u, "series_id": s["id"], "series_name": s["name"]})
    out.sort(key=lambda x: x["at"])
    return ok(out[:60])


@require("viewer")
async def history_all(request: Request, user: dict):
    sid = request.query_params.get("series") or None
    if sid:
        _series(user, sid)
    return ok(PC.history(user["workspace_id"], sid))


routes = [
    Route("/calendar", overview),
    Route("/calendar/series", create, methods=["POST"]),
    Route("/calendar/upcoming", upcoming_all),
    Route("/calendar/history", history_all),
    Route("/calendar/series/{series_id}", detail),
    Route("/calendar/series/{series_id}", update, methods=["PUT"]),
    Route("/calendar/series/{series_id}", remove, methods=["DELETE"]),
    Route("/calendar/series/{series_id}/topics", add, methods=["POST"]),
    Route("/calendar/series/{series_id}/reorder", reorder, methods=["POST"]),
    Route("/calendar/series/{series_id}/ideas", ideas, methods=["POST"]),
    Route("/calendar/series/{series_id}/run-now", run_now, methods=["POST"]),
    Route("/calendar/topics/{topic_id}", edit_topic, methods=["PUT"]),
    Route("/calendar/topics/{topic_id}", delete_topic, methods=["DELETE"]),
    Route("/calendar/topics/{topic_id}/skip", skip_topic, methods=["POST"]),
]
