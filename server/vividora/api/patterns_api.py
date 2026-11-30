"""Pattern Library API — reusable video recipes (engine/patterns.py).

GET    /patterns                 built-in + this workspace's own → {patterns, options, engines, voices, can_remotion}
GET    /patterns/{id}            one (built-in ids too)
POST   /patterns                 {pattern fields} → saved pattern (201)
PUT    /patterns/{id}            {pattern fields} → updated pattern (built-ins: 403, clone first)
DELETE /patterns/{id}            own patterns only (built-ins: 403)
POST   /patterns/{id}/clone      {name?} → editable copy in this workspace (201)

Running a pattern (topic → scene JSON → render) is POST /patterns/{id}/run in api/pattern_run_api.py.
"""

from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from ..engine import patterns as P
from ..engine import renderers
from .deps import ApiError, body, ok, require


def _view(p: dict) -> dict:
    return {**p, **P.summary(p)}


def _fail(e: P.PatternError):
    raise ApiError(e.status, e.errors[0] if len(e.errors) == 1 else f"{len(e.errors)} गलतियाँ: " + "; ".join(e.errors[:3]),
                   errors=e.errors)


@require("viewer")
async def list_patterns(request: Request, user: dict):
    rows = P.list_patterns(user)
    q = request.query_params
    if q.get("category"):
        rows = [r for r in rows if r.get("category") == q["category"]]
    if q.get("mine") == "1":
        rows = [r for r in rows if not r.get("builtin")]
    from ..engine import tts
    voices = [{k: v.get(k) for k in ("id", "label", "lang")} for v in tts.available_voices()]
    return ok({"patterns": [_view(r) for r in rows], "options": P.options(), "engines": renderers.listing(user), "voices": voices,
               "can_remotion": renderers.is_owner(user), "remotion_licence": renderers.REMOTION_LICENCE_MSG})


@require("viewer")
async def get_one(request: Request, user: dict):
    p = P.get_pattern(request.path_params["pid"], user)
    if not p:
        raise ApiError(404, "pattern नहीं मिला")
    return ok(_view(p))


@require("editor")
async def create(request: Request, user: dict):
    data = await body(request)
    data.pop("id", None)          # POST always makes a new pattern
    try:
        return ok(_view(P.save_pattern(data, user)), 201)
    except P.PatternError as e:
        _fail(e)


@require("editor")
async def update(request: Request, user: dict):
    pid = request.path_params["pid"]
    if P.is_builtin(pid):
        raise ApiError(403, "built-in pattern नहीं बदलता — पहले copy बनाएँ")
    before = P.get_pattern(pid, user)
    if not before:
        raise ApiError(404, "pattern नहीं मिला")
    data = await body(request)
    merged = {**{k: v for k, v in before.items() if k not in ("builtin", "owner_id", "created_at", "updated_at")}, **data, "id": pid}
    try:
        return ok(_view(P.save_pattern(merged, user)))
    except P.PatternError as e:
        _fail(e)


@require("editor")
async def delete(request: Request, user: dict):
    try:
        gone = P.delete_pattern(request.path_params["pid"], user)
    except P.PatternError as e:
        _fail(e)
    if not gone:
        raise ApiError(404, "pattern नहीं मिला")
    return ok()


@require("editor")
async def clone(request: Request, user: dict):
    data = await body(request)
    try:
        return ok(_view(P.clone_pattern(request.path_params["pid"], user, data.get("name"))), 201)
    except P.PatternError as e:
        _fail(e)


routes = [
    Route("/patterns", list_patterns),
    Route("/patterns", create, methods=["POST"]),
    Route("/patterns/{pid}", get_one),
    Route("/patterns/{pid}", update, methods=["PUT"]),
    Route("/patterns/{pid}", delete, methods=["DELETE"]),
    Route("/patterns/{pid}/clone", clone, methods=["POST"]),
]
