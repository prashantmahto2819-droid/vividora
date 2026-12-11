"""Several timelines (cuts / versions) in one project — e.g. a long YouTube cut and a 60-second version of the same recording.

The ACTIVE timeline is what it always was: settings.render + edl (so the editor, render, API and autopilot need no change).
The others wait in meta.timelines = {"active": id, "list": [{id, name, render, edl, updated_at}]}; switching saves the
active one into its slot and loads the chosen one. The active slot keeps only its name (its data is in settings / edl).

GET    /projects/{id}/timelines
POST   /projects/{id}/timelines                 {"name", "from": "current" | "blank" | <timeline id>, "switch": bool}
POST   /projects/{id}/timelines/{tid}/switch
PATCH  /projects/{id}/timelines/{tid}           {"name"}
DELETE /projects/{id}/timelines/{tid}           (not the active one)
"""

from __future__ import annotations

import copy
import secrets

from starlette.requests import Request
from starlette.routing import Route

from .. import db, service
from ..engine import timeline_ops
from .deps import ApiError, body, ok, own_project, require

MAX_TIMELINES = 12
# what makes up a timeline: the editing (render settings) and the cut list
EDL_KEYS = ("cuts", "speed", "splits")


def _store(p: dict) -> dict:
    st = copy.deepcopy((p.get("meta") or {}).get("timelines") or {})
    if not st.get("list"):
        st = {"active": "main", "list": [{"id": "main", "name": "मुख्य", "updated_at": p.get("updated_at")}]}
    if not any(t["id"] == st.get("active") for t in st["list"]):
        st["active"] = st["list"][0]["id"]
    return st


def _summary(p: dict, t: dict, active: bool) -> dict:
    if active:
        render, edl = (p.get("settings") or {}).get("render") or {}, p.get("edl") or {}
    else:
        render, edl = t.get("render") or {}, {**(p.get("edl") or {}), **{k: (t.get("edl") or {}).get(k, [] if k != "speed" else []) for k in EDL_KEYS}}
    e = render.get("effects") or {}
    return {"id": t["id"], "name": t["name"], "active": active, "updated_at": t.get("updated_at"),
            "output_seconds": timeline_ops.out_duration({**p, "edl": edl}),
            "items": len(e.get("titles") or []) + len(e.get("broll") or []) + len(e.get("sfx") or []),
            "cuts": sum(1 for c in edl.get("cuts") or [] if c.get("enabled", True)), "presets": render.get("presets") or []}


def _view(p: dict) -> dict:
    st = _store(p)
    return {"active": st["active"], "timelines": [_summary(p, t, t["id"] == st["active"]) for t in st["list"]]}


def _snapshot(p: dict) -> tuple[dict, dict]:
    return copy.deepcopy((p.get("settings") or {}).get("render") or {}), {k: copy.deepcopy((p.get("edl") or {}).get(k)) for k in EDL_KEYS
                                                                          if (p.get("edl") or {}).get(k) is not None}


def _save(c, p: dict, st: dict, settings: dict | None = None, edl: dict | None = None) -> None:
    ch = {"meta": {**(p.get("meta") or {}), "timelines": st}, "updated_at": db.now()}
    if settings is not None:
        ch["settings"] = settings
    if edl is not None:
        ch["edl"] = edl
    db.update(c, "projects", p["id"], ch)


@require("viewer")
async def list_tl(request: Request, user: dict):
    return ok(_view(own_project(request, user)))


@require("editor")
async def create(request: Request, user: dict):
    p = own_project(request, user)
    data = await body(request)
    st = _store(p)
    if len(st["list"]) >= MAX_TIMELINES:
        raise ApiError(422, f"एक project में {MAX_TIMELINES} से ज़्यादा timelines नहीं")
    name = str(data.get("name") or "").strip()[:60] or f"Timeline {len(st['list']) + 1}"
    src = str(data.get("from") or "current")
    if src == "blank":
        render = {**service.DEFAULT_RENDER, "effects": {"titles": [], "broll": [], "sfx": []}}
        edl = {"cuts": [], "speed": [], "splits": []}
    elif src == "current" or src == st["active"]:
        render, edl = _snapshot(p)
    else:
        t = next((x for x in st["list"] if x["id"] == src), None)
        if not t:
            raise ApiError(404, "timeline नहीं मिली")
        render, edl = copy.deepcopy(t.get("render") or {}), copy.deepcopy(t.get("edl") or {})
    new = {"id": "tl_" + secrets.token_hex(4), "name": name, "render": render, "edl": edl, "updated_at": db.now()}
    st["list"].append(new)
    with db.tx() as c:
        _save(c, p, st)
        service.log(c, user["workspace_id"], "timeline.create", user_id=user["id"], project_id=p["id"], detail={"name": name, "from": src})
    if data.get("switch"):
        return await _switch(user, db.get("projects", p["id"]), new["id"])
    return ok(_view(db.get("projects", p["id"])), 201)


async def _switch(user: dict, p: dict, tid: str):
    st = _store(p)
    if tid == st["active"]:
        return ok(_view(p))
    target = next((x for x in st["list"] if x["id"] == tid), None)
    if not target:
        raise ApiError(404, "timeline नहीं मिली")
    if any(j["status"] in ("queued", "running") and j["kind"] in ("render", "autocut") for j in
           db.rows(db.conn().execute("SELECT kind, status FROM jobs WHERE project_id = ?", (p["id"],)))):
        raise ApiError(409, "render / कट का काम चल रहा है — पूरा होने दें, फिर timeline बदलें")
    render, edl = _snapshot(p)
    for t in st["list"]:
        if t["id"] == st["active"]:
            t.update(render=render, edl=edl, updated_at=db.now())
    settings = {**(p.get("settings") or {}), "render": copy.deepcopy(target.get("render") or {})}
    new_edl = {**(p.get("edl") or {}), **{k: copy.deepcopy((target.get("edl") or {}).get(k, [])) for k in EDL_KEYS}}
    target.pop("render", None)
    target.pop("edl", None)
    st["active"] = tid
    with db.tx() as c:
        db.insert(c, "history", {"project_id": p["id"], "user_id": user["id"], "note": f"timeline बदली → {target['name']}",
                                 "settings": p["settings"], "edl": p.get("edl"), "meta": {"shorts": (p.get("meta") or {}).get("shorts")},
                                 "created_at": db.now()})
        _save(c, p, st, settings=settings, edl=new_edl)
        service.log(c, user["workspace_id"], "timeline.switch", user_id=user["id"], project_id=p["id"], detail={"to": target["name"]})
    return ok(_view(db.get("projects", p["id"])))


@require("editor")
async def switch(request: Request, user: dict):
    return await _switch(user, own_project(request, user), request.path_params["tid"])


@require("editor")
async def rename(request: Request, user: dict):
    p = own_project(request, user)
    name = str((await body(request)).get("name") or "").strip()[:60]
    if not name:
        raise ApiError(422, "नाम चाहिए")
    st = _store(p)
    t = next((x for x in st["list"] if x["id"] == request.path_params["tid"]), None)
    if not t:
        raise ApiError(404, "timeline नहीं मिली")
    t["name"] = name
    with db.tx() as c:
        _save(c, p, st)
    return ok(_view(db.get("projects", p["id"])))


@require("editor")
async def delete(request: Request, user: dict):
    p = own_project(request, user)
    st = _store(p)
    tid = request.path_params["tid"]
    if tid == st["active"]:
        raise ApiError(422, "जो timeline खुली है उसे नहीं हटा सकते — पहले दूसरी पर जाएँ")
    if not any(x["id"] == tid for x in st["list"]):
        raise ApiError(404, "timeline नहीं मिली")
    st["list"] = [x for x in st["list"] if x["id"] != tid]
    with db.tx() as c:
        _save(c, p, st)
        service.log(c, user["workspace_id"], "timeline.delete", user_id=user["id"], project_id=p["id"], detail={"id": tid})
    return ok(_view(db.get("projects", p["id"])))


routes = [
    Route("/projects/{project_id}/timelines", list_tl),
    Route("/projects/{project_id}/timelines", create, methods=["POST"]),
    Route("/projects/{project_id}/timelines/{tid}/switch", switch, methods=["POST"]),
    Route("/projects/{project_id}/timelines/{tid}", rename, methods=["PATCH"]),
    Route("/projects/{project_id}/timelines/{tid}", delete, methods=["DELETE"]),
]
