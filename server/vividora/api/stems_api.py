"""Voice isolation (आवाज़ और music अलग): start the job for a project's recording or a library sound, and see where it is.

GET  /projects/{id}/stems   → state of the project's separation + which ways are possible here
POST /projects/{id}/stems   → start (body: method auto|local|fal|basic)
POST /library/{id}/stems    → a library sound / video → two new library items ("… — सिर्फ़ आवाज़", "… — सिर्फ़ music")
"""

from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from .. import db, queue, service
from ..engine import stems as stm
from .deps import ApiError, body, ok, own_project, require


def _ways(seconds: float) -> dict:
    av = stm.available()
    return {"setting": stm.setting(), "chosen": stm.choose(), "available": av, "labels": stm.LABELS,
            "cost": {m: stm.cost_of(seconds, m) for m in ("local", "fal", "basic")}}


def _last_job(project_id: str, library_id: str | None = None) -> dict | None:
    rows = db.rows(db.conn().execute("SELECT * FROM jobs WHERE project_id = ? AND kind = 'stems' ORDER BY created_at DESC LIMIT 20",
                                     (project_id,)))
    for j in rows:
        if library_id is None and not (j.get("payload") or {}).get("library_id"):
            return j
        if library_id is not None and (j.get("payload") or {}).get("library_id") == library_id:
            return j
    return None


def _job_view(j: dict | None) -> dict | None:
    if not j:
        return None
    res = j.get("result") or {}
    return {"id": j["id"], "status": j["status"], "progress": j.get("progress"), "message": j.get("message"),
            "error": (j.get("error") or "").splitlines()[-1][:300] if j.get("error") else None,
            "method": res.get("method"), "cost": res.get("cost"), "note": res.get("note") or "", "library_ids": res.get("library_ids")}


@require("viewer")
async def state(request: Request, user: dict):
    p = own_project(request, user)
    have = {r[0] for r in db.conn().execute(
        "SELECT kind FROM assets WHERE project_id = ? AND kind IN ('stem_voice','stem_music') AND archived = 0", (p["id"],)).fetchall()}
    secs = float((p.get("meta") or {}).get("duration") or 0)
    return ok({"ready": {"stem_voice", "stem_music"} <= have, "info": (p.get("meta") or {}).get("stems"),
               "job": _job_view(_last_job(p["id"])), "ways": _ways(secs)})


def _method(data: dict) -> str:
    m = str(data.get("method") or "auto").lower()
    if m not in stm.METHODS:
        raise ApiError(422, "तरीका auto, local, fal या basic हो")
    if m == "local" and not stm.local_ready():
        raise ApiError(422, "Demucs इस server पर install नहीं है — admin guide में WITH_STEMS देखें, या fal / basic चुनें")
    if m == "fal" and not stm.fal_ready():
        raise ApiError(422, "fal.ai की key नहीं है — API & Keys में डालें, या basic चुनें")
    return m


def _busy(project_id: str, library_id: str | None = None) -> bool:
    j = _last_job(project_id, library_id)
    return bool(j and j["status"] in ("queued", "running"))


@require("editor")
async def start(request: Request, user: dict):
    p = own_project(request, user)
    if not (p.get("meta") or {}).get("has_audio"):
        raise ApiError(422, "इस video में आवाज़ नहीं है")
    m = _method(await body(request))
    if _busy(p["id"]):
        raise ApiError(409, "अलग करने का काम पहले से चल रहा है")
    with db.tx() as c:
        job = queue.enqueue(c, p["id"], "stems", {"method": m, "user_id": user["id"]})
        service.log(c, user["workspace_id"], "stems.start", user_id=user["id"], project_id=p["id"], detail={"method": m})
    return ok({"job": _job_view(job)}, 201)


@require("editor")
async def start_library(request: Request, user: dict):
    from .teams_api import visible_scopes
    item = db.get("library", request.path_params["item_id"])
    if not item or item["workspace_id"] != user["workspace_id"] or (item.get("scope") or "ws") not in visible_scopes(user):
        raise ApiError(404, "library item नहीं मिला")
    if item["kind"] not in ("music", "sfx", "voice", "broll"):
        raise ApiError(422, "सिर्फ़ गाना, आवाज़ या video से अलग हो सकता है")
    m = _method(await body(request))
    with db.tx() as c:
        tp = service.tools_project(c, user["workspace_id"])
        if _busy(tp["id"], item["id"]):
            raise ApiError(409, "इस file पर काम पहले से चल रहा है")
        job = queue.enqueue(c, tp["id"], "stems", {"method": m, "library_id": item["id"], "user_id": user["id"]})
        service.log(c, user["workspace_id"], "stems.start", user_id=user["id"], project_id=tp["id"], detail={"method": m, "library_id": item["id"]})
    return ok({"job": _job_view(job)}, 201)


@require("viewer")
async def library_state(request: Request, user: dict):
    item = db.get("library", request.path_params["item_id"])
    if not item or item["workspace_id"] != user["workspace_id"]:
        raise ApiError(404, "library item नहीं मिला")
    row = db.conn().execute("SELECT id FROM projects WHERE workspace_id = ? AND kind = 'tools' LIMIT 1", (user["workspace_id"],)).fetchone()
    j = _last_job(row[0], item["id"]) if row else None
    return ok({"job": _job_view(j), "ways": _ways(float((item.get("meta") or {}).get("duration") or 0))})


routes = [
    Route("/projects/{project_id}/stems", state, methods=["GET"]),
    Route("/projects/{project_id}/stems", start, methods=["POST"]),
    Route("/library/{item_id}/stems", library_state, methods=["GET"]),
    Route("/library/{item_id}/stems", start_library, methods=["POST"]),
]
