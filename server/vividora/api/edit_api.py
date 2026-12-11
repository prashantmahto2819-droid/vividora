"""Editing over the public API (/api/v1) — for scripts, n8n and AI agents (tools/vividora_mcp.py).

GET  /v1/projects                         your projects (newest first; ?q= ?limit=)
GET  /v1/projects/{id}                    the timeline: cuts, titles, clips, sounds, music, look, transcript lines
POST /v1/projects/{id}/edit               {"ops": [...]} — engine/timeline_ops.py; all or nothing; returns the new timeline
POST /v1/projects/{id}/frame              {"out_t": seconds} → JPEG of the finished frame there (look at the edit)
POST /v1/projects/{id}/render             same body as the editor's render → {"jobs": [...]}; poll /v1/jobs/{job_id}
GET  /v1/library                          files to use (?kind=broll|image|sticker|music|sfx|voice …  ?q=  ?limit=)
PUT  /v1/library?kind=…&filename=…        upload a file (raw bytes)

An agent's edit is saved like the editor's (with version history). Close the project in the editor while an agent
edits it, or reload the editor afterwards — an open editor saves its own copy over it.
"""

from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from .. import db, service
from ..engine import timeline_ops as T
from . import library as lib_api
from . import projects as proj_api
from .deps import ApiError, body, ok, own_project, require


def _lib(ws: str):
    def get(item_id: str):
        it = db.get("library", item_id or "")
        return it if it and it["workspace_id"] == ws else None
    return get


@require("viewer")
async def list_projects(request: Request, user: dict):
    q = (request.query_params.get("q") or "").strip().lower()
    lim = max(1, min(200, int(request.query_params.get("limit") or 50)))
    rows = db.rows(db.conn().execute("SELECT id, title, status, kind, meta, updated_at FROM projects WHERE workspace_id = ? AND kind != 'tools' "
                                     "ORDER BY updated_at DESC LIMIT 500", (user["workspace_id"],)))
    out = [{"id": r["id"], "title": r["title"], "status": r["status"], "kind": r["kind"],
            "seconds": float((r.get("meta") or {}).get("duration") or 0), "updated_at": r["updated_at"]}
           for r in rows if not q or q in (r["title"] or "").lower()]
    return ok({"projects": out[:lim]})


@require("viewer")
async def timeline(request: Request, user: dict):
    p = own_project(request, user)
    return ok(T.view(p, _lib(user["workspace_id"])))


@require("editor")
async def edit(request: Request, user: dict):
    p = own_project(request, user)
    if p["status"] in ("uploading", "preparing"):
        raise ApiError(409, "project अभी तैयार हो रहा है — थोड़ी देर बाद")
    data = await body(request)
    try:
        render, edl, results = T.apply(p, data.get("ops"), _lib(user["workspace_id"]))
    except T.OpError as e:
        raise ApiError(422, str(e))
    if data.get("dry_run"):
        return ok({"dry_run": True, "results": results, "timeline": T.view({**p, "settings": {**p["settings"], "render": render}, "edl": edl},
                                                                             _lib(user["workspace_id"]))})
    with db.tx() as c:
        db.insert(c, "history", {"project_id": p["id"], "user_id": user["id"], "note": "API: " + ", ".join(sorted({r["op"] for r in results}))[:120],
                                 "settings": p["settings"], "edl": p.get("edl"), "meta": {"shorts": (p.get("meta") or {}).get("shorts")},
                                 "created_at": db.now()})
        c.execute("DELETE FROM history WHERE project_id = ? AND id NOT IN (SELECT id FROM history WHERE project_id = ? ORDER BY id DESC LIMIT 40)",
                  (p["id"], p["id"]))
        db.update(c, "projects", p["id"], {"settings": {**p["settings"], "render": render}, "edl": edl, "updated_at": db.now()})
        service.log(c, user["workspace_id"], "project.api_edit", user_id=user["id"], project_id=p["id"],
                    detail={"ops": [r["op"] for r in results][:50], "via_api_key": bool(user.get("_api_key"))})
    return ok({"results": results, "timeline": T.view(db.get("projects", p["id"]), _lib(user["workspace_id"]))})


@require("viewer")
async def library_list(request: Request, user: dict):
    from .teams_api import visible_scopes
    kind = request.query_params.get("kind") or ""
    q = (request.query_params.get("q") or "").strip().lower()
    lim = max(1, min(500, int(request.query_params.get("limit") or 100)))
    scopes = visible_scopes(user)
    sql, args = "SELECT * FROM library WHERE workspace_id = ?", [user["workspace_id"]]
    if kind:
        sql += " AND kind = ?"
        args.append(kind)
    rows = [r for r in db.rows(db.conn().execute(sql + " ORDER BY created_at DESC LIMIT 3000", args)) if (r.get("scope") or "ws") in scopes]
    if q:
        rows = [r for r in rows if q in (r["name"] or "").lower() or q in (r.get("tags") or "").lower()]
    return ok({"items": [{"id": r["id"], "name": r["name"], "kind": r["kind"], "tags": r.get("tags") or "",
                          "seconds": (r.get("meta") or {}).get("duration"), "download": f"/api/v1/files/{r['id']}"} for r in rows[:lim]]})


@require("viewer")
async def asset_file(request: Request, user: dict):
    """Download a project's file (a finished render, a stem …) with the API key."""
    from starlette.responses import FileResponse
    from .. import storage
    a = db.get("assets", request.path_params["asset_id"])
    pr = db.get("projects", a["project_id"]) if a else None
    if not a or not pr or pr["workspace_id"] != user["workspace_id"] or a.get("archived"):
        raise ApiError(404, "file नहीं मिली")
    path = storage.abs_path(a["path"])
    if not path.exists():
        raise ApiError(404, "file disk पर नहीं है")
    return FileResponse(path, media_type=a.get("mime") or "application/octet-stream", filename=f"{(pr['title'] or 'video')[:60]}-{a.get('label') or a['kind']}{path.suffix}")


routes = [
    Route("/v1/assets/{asset_id}", asset_file),
    Route("/v1/projects", list_projects),
    Route("/v1/projects/{project_id}", timeline),
    Route("/v1/projects/{project_id}/edit", edit, methods=["POST"]),
    Route("/v1/projects/{project_id}/frame", proj_api.preview_frame, methods=["POST"]),
    Route("/v1/projects/{project_id}/render", proj_api.render, methods=["POST"]),
    Route("/v1/library", library_list),
    Route("/v1/library", lib_api.upload, methods=["PUT"]),
]
