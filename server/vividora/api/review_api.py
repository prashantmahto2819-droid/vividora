"""Client review links (like Frame.io): share a finished render with a client — no login — who watches it and leaves
comments pinned to a moment of the video. The comments come back into the editor (as to-do markers) and on the
project page. Links are signed (security.make_token, kind "review") and can be revoked; they expire on their own.

Owner (logged in):
  GET    /api/projects/{id}/reviews
  POST   /api/projects/{id}/reviews                      {"asset_id", "days": 14, "download": false}
  DELETE /api/projects/{id}/reviews/{rid}                 (revoke — the link stops working)
  PATCH  /api/projects/{id}/reviews/{rid}/comments/{cid}  {"done": bool}
Public (the client):
  GET  /review/{token}             the page
  GET  /review/{token}/info        title, video size, comments
  GET  /review/{token}/video       the render (range requests → seeking works)
  POST /review/{token}/comments    {"name", "t", "text"}
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse
from starlette.routing import Route

from .. import db, storage
from ..config import settings
from ..security import make_token, read_token
from .deps import ApiError, body, ok, own_project, rate_limit, require

MAX_LINKS = 30
MAX_COMMENTS = 500
PAGE = Path(__file__).resolve().parent / "review_page.html"


def _reviews(meta: dict | None) -> list[dict]:
    r = (meta or {}).get("reviews")
    return r if isinstance(r, list) else []


def _base(request: Request) -> str:
    return settings.public_url or str(request.base_url).rstrip("/")


def _save(pid: str, fn) -> list[dict]:
    """Read-modify-write of meta.reviews inside one write transaction (two clients commenting at once both land)."""
    with db.tx() as c:
        row = db.row(c.execute("SELECT meta FROM projects WHERE id = ?", (pid,)).fetchone()) or {}
        meta = row.get("meta") or {}
        revs = _reviews(meta)
        out = fn(revs)
        meta["reviews"] = revs
        db.update(c, "projects", pid, {"meta": meta})
    return out


def _view(r: dict, base: str) -> dict:
    tok = r.get("token")
    return {**{k: v for k, v in r.items() if k != "token"}, "url": f"{base}/review/{tok}" if tok else None,
            "open": sum(1 for c in r.get("comments") or [] if not c.get("done"))}


@require("viewer")
async def list_reviews(request: Request, user: dict):
    p = own_project(request, user)
    base = _base(request)
    return ok({"reviews": [_view(r, base) for r in _reviews(p.get("meta"))]})


@require("editor")
async def create_review(request: Request, user: dict):
    p = own_project(request, user)
    b = await body(request)
    a = db.get("assets", str(b.get("asset_id") or ""))
    if not a or a["project_id"] != p["id"] or a["kind"] != "render" or a.get("archived"):
        raise ApiError(404, "तैयार video चुनें")
    try:
        days = max(1, min(90, int(b.get("days") or 14)))
    except (TypeError, ValueError):
        days = 14
    rid = secrets.token_hex(5)
    exp = datetime.now(timezone.utc) + timedelta(days=days)
    rec = {"id": rid, "asset_id": a["id"], "label": a.get("label") or "video", "created_at": db.now(), "created_by": user["id"],
           "expires_at": exp.isoformat(timespec="seconds"), "download": bool(b.get("download")), "comments": [],
           "token": make_token(f"{p['id']}:{rid}", kind="review", hours=days * 24)}

    def add(revs):
        if len(revs) >= MAX_LINKS:
            raise ApiError(409, f"एक project में {MAX_LINKS} review links तक — पुराने हटाएँ")
        revs.append(rec)
        return rec
    _save(p["id"], add)
    return ok({"review": _view(rec, _base(request))}, status=201)


@require("editor")
async def delete_review(request: Request, user: dict):
    p = own_project(request, user)
    rid = request.path_params["rid"]

    def rm(revs):
        n = len(revs)
        revs[:] = [r for r in revs if r.get("id") != rid]
        if len(revs) == n:
            raise ApiError(404, "link नहीं मिला")
    _save(p["id"], rm)
    return ok({"deleted": rid})


@require("editor")
async def mark_comment(request: Request, user: dict):
    p = own_project(request, user)
    b = await body(request)
    rid, cid = request.path_params["rid"], request.path_params["cid"]

    def mark(revs):
        r = next((x for x in revs if x.get("id") == rid), None)
        cm = next((x for x in (r or {}).get("comments") or [] if x.get("id") == cid), None)
        if not cm:
            raise ApiError(404, "comment नहीं मिला")
        cm["done"] = bool(b.get("done", True))
        return cm
    return ok({"comment": _save(p["id"], mark)})


# ---- public side -------------------------------------------------------------------------------
def _resolve(token: str) -> tuple[dict, dict, dict]:
    data = read_token(token, kind="review")
    if not data or ":" not in str(data.get("sub")):
        raise ApiError(404, "यह review link बंद हो गया या पुराना है")
    pid, rid = data["sub"].split(":", 1)
    p = db.get("projects", pid)
    r = next((x for x in _reviews((p or {}).get("meta")) if x.get("id") == rid and x.get("token") == token), None)
    if not p or not r:
        raise ApiError(404, "यह review link बंद हो गया")
    a = db.get("assets", r["asset_id"])
    if not a or a.get("archived"):
        raise ApiError(404, "video अब नहीं है")
    return p, r, a


async def review_page(request: Request):
    _resolve(request.path_params["token"])
    return HTMLResponse(PAGE.read_text(encoding="utf-8"), headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex",
                                                                    "Referrer-Policy": "no-referrer"})


async def review_info(request: Request):
    p, r, a = _resolve(request.path_params["token"])
    m = a.get("meta") or {}
    return ok({"title": p.get("title") or "Video", "label": r.get("label"), "duration": m.get("duration"), "width": m.get("width"),
               "height": m.get("height"), "download": r.get("download"), "expires_at": r.get("expires_at"),
               "comments": [{k: c.get(k) for k in ("id", "name", "t", "text", "at", "done")} for c in r.get("comments") or []]})


async def review_video(request: Request):
    _, r, a = _resolve(request.path_params["token"])
    path = storage.abs_path(a["path"])
    if not path.exists():
        raise ApiError(404, "file disk पर नहीं है")
    dl = request.query_params.get("download") and r.get("download")
    return FileResponse(path, media_type=a.get("mime") or "video/mp4", filename=path.name if dl else None,
                        content_disposition_type="attachment" if dl else "inline",
                        headers={"Cache-Control": "private, max-age=600", "X-Robots-Tag": "noindex"})


async def review_comment(request: Request):
    rate_limit(request, "review_comment", 20, 8)
    token = request.path_params["token"]
    p, r, _ = _resolve(token)
    b = await body(request)
    text = str(b.get("text") or "").strip()[:1000]
    name = str(b.get("name") or "").strip()[:60] or "Client"
    try:
        t = max(0.0, round(float(b.get("t") or 0), 2))
    except (TypeError, ValueError):
        t = 0.0
    if not text:
        raise ApiError(422, "कुछ लिखें")
    cm = {"id": secrets.token_hex(4), "name": name, "t": t, "text": text, "at": db.now(), "done": False}

    def add(revs):
        rr = next((x for x in revs if x.get("id") == r["id"]), None)
        if not rr:
            raise ApiError(404, "यह review link बंद हो गया")
        rr.setdefault("comments", [])
        if len(rr["comments"]) >= MAX_COMMENTS:
            raise ApiError(409, "बहुत सारे comments — creator से बात करें")
        rr["comments"].append(cm)
        return cm
    _save(p["id"], add)
    return ok({"comment": cm}, status=201)


routes = [
    Route("/projects/{project_id}/reviews", list_reviews),
    Route("/projects/{project_id}/reviews", create_review, methods=["POST"]),
    Route("/projects/{project_id}/reviews/{rid}", delete_review, methods=["DELETE"]),
    Route("/projects/{project_id}/reviews/{rid}/comments/{cid}", mark_comment, methods=["PATCH"]),
]
public_routes = [
    Route("/review/{token}", review_page),
    Route("/review/{token}/info", review_info),
    Route("/review/{token}/video", review_video),
    Route("/review/{token}/comments", review_comment, methods=["POST"]),
]
