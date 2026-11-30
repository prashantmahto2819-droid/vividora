"""Reference video → Pattern (draft). Runs as a queue job "ref_pattern" on the workspace's hidden tools project.

POST /api/patterns/from-video             {library_id | asset_id | upload_id | path, name?, language?} → 201 {job}
GET  /api/patterns/from-video             recent jobs of this workspace
GET  /api/patterns/from-video/{job_id}    {status, progress, message, error, result: {pattern, summary, note, measured, by, warnings}}
POST /api/patterns/from-video/{job_id}/save   {pattern?: edited draft, name?} → patterns.save_pattern → {pattern}

Only the editing style is read from the reference; the result says so (`note`) and the UI repeats it.
"""

from __future__ import annotations

from pathlib import PurePosixPath

from starlette.requests import Request
from starlette.routing import Route

from .. import db, queue, service
from .deps import ApiError, body, ok, require

KIND = "ref_pattern"
VIDEO_LIB_KINDS = ("broll", "music")      # a video clip, or a reel saved as "music" (mp4/mov/webm) — checked for a picture by the job
VIDEO_ASSET_KINDS = ("raw", "proxy", "render", "clip")


def _transcript_of(project: dict | None) -> dict | None:
    tr = (project or {}).get("transcript") or {}
    segs = [{"start": s.get("start"), "end": s.get("end"), "text": str(s.get("text") or "")[:300]}
            for s in (tr.get("segments") or [])[:400]]
    return {"segments": segs, "language": tr.get("language") or (project or {}).get("language")} if segs else None


def resolve_source(data: dict, ws: str) -> dict:
    """The request's video → what the worker downloads: {library_id} or {asset_id}, plus a transcript when the video
    belongs to a project that has one. Everything is checked against the user's workspace."""
    if data.get("library_id"):
        it = db.get("library", str(data["library_id"]))
        if not it or it["workspace_id"] != ws or it["kind"] not in VIDEO_LIB_KINDS:
            raise ApiError(404, "library की video नहीं मिली")
        return {"library_id": it["id"], "source_name": it.get("name") or ""}
    asset = None
    if data.get("asset_id"):
        asset = db.get("assets", str(data["asset_id"]))
    elif data.get("upload_id"):
        up = db.get("uploads", str(data["upload_id"]))
        if not up:
            raise ApiError(404, "upload नहीं मिला")
        if not up.get("done"):
            raise ApiError(409, "upload अभी पूरा नहीं हुआ")
        asset = db.row(db.conn().execute("SELECT * FROM assets WHERE project_id = ? AND path = ? LIMIT 1",
                                         (up["project_id"], up["path"])).fetchone())
    elif data.get("path"):
        rel = str(data["path"]).strip().lstrip("/")
        if ".." in PurePosixPath(rel).parts or not rel.startswith(f"ws_{ws}/"):
            raise ApiError(404, "video नहीं मिली")
        it = db.row(db.conn().execute("SELECT * FROM library WHERE workspace_id = ? AND path = ? LIMIT 1", (ws, rel)).fetchone())
        if it and it["kind"] in VIDEO_LIB_KINDS:
            return {"library_id": it["id"], "source_name": it.get("name") or ""}
        asset = db.row(db.conn().execute("SELECT * FROM assets WHERE path = ? LIMIT 1", (rel,)).fetchone())
    else:
        raise ApiError(422, "reference video चुनें (library की video, upload या project की video)")
    p = db.get("projects", asset["project_id"]) if asset else None
    if not asset or not p or p["workspace_id"] != ws or asset["kind"] not in VIDEO_ASSET_KINDS:
        raise ApiError(404, "video नहीं मिली")
    out = {"asset_id": asset["id"], "source_name": asset.get("label") or PurePosixPath(asset["path"]).name}
    if asset["kind"] in ("raw", "proxy"):
        tr = _transcript_of(p)
        if tr:
            out["transcript"] = tr
    return out


def _job_of(request: Request, user: dict) -> dict:
    job = db.get("jobs", request.path_params["job_id"])
    pr = db.get("projects", job["project_id"]) if job else None
    if not job or not pr or pr["workspace_id"] != user["workspace_id"] or job["kind"] != KIND:
        raise ApiError(404, "job नहीं मिला")
    return job


def _public(job: dict) -> dict:
    res = job.get("result") or {}
    pl = job.get("payload") or {}
    return {"id": job["id"], "status": job["status"], "progress": job.get("progress"), "message": job.get("message"),
            "error": (job.get("error") or "").splitlines()[-1][:300] if job.get("error") and job["status"] == "failed" else None,
            "created_at": job["created_at"], "finished_at": job.get("finished_at"),
            "name": pl.get("name") or "", "source_name": pl.get("source_name") or "",
            "result": {k: res.get(k) for k in ("pattern", "summary", "note", "measured", "by", "warnings", "saved")} if res else None}


@require("editor")
async def start(request: Request, user: dict):
    data = await body(request)
    src = resolve_source(data, user["workspace_id"])
    payload = {**src, "name": str(data.get("name") or "").strip()[:60], "language": str(data.get("language") or "")[:5] or None,
               "user_id": user["id"], "workspace_id": user["workspace_id"]}
    with db.tx() as c:
        tp = service.tools_project(c, user["workspace_id"])
        job = queue.enqueue(c, tp["id"], KIND, payload)
        service.log(c, user["workspace_id"], "pattern.from_video", user_id=user["id"], project_id=tp["id"],
                    detail={k: src[k] for k in ("library_id", "asset_id") if k in src})
    return ok({"job": _public(job)}, 201)


@require("viewer")
async def list_jobs(request: Request, user: dict):
    cn = db.conn()
    tp = db.row(cn.execute("SELECT id FROM projects WHERE workspace_id = ? AND kind = 'tools' LIMIT 1", (user["workspace_id"],)).fetchone())
    if not tp:
        return ok({"jobs": []})
    jobs = db.rows(cn.execute("SELECT * FROM jobs WHERE project_id = ? AND kind = ? ORDER BY created_at DESC LIMIT 10", (tp["id"], KIND)))
    return ok({"jobs": [_public(j) for j in jobs]})


@require("viewer")
async def get_job(request: Request, user: dict):
    return ok(_public(_job_of(request, user)))


@require("editor")
async def save(request: Request, user: dict):
    job = _job_of(request, user)
    if job["status"] != "done" or not (job.get("result") or {}).get("pattern"):
        raise ApiError(409, "pattern अभी तैयार नहीं है")
    data = await body(request)
    from ..engine import refpattern
    draft = dict(job["result"]["pattern"])
    edited = data.get("pattern") if isinstance(data.get("pattern"), dict) else None
    pat, _ = refpattern.repair({**draft, **edited}, draft) if edited else (draft, [])
    if data.get("name"):
        pat["name"] = str(data["name"]).strip()[:60]
    pat["builtin"] = False
    pat.setdefault("brand_kit", None)
    if data.get("brand_kit") is not None:
        pat["brand_kit"] = str(data["brand_kit"])[:64] or None
    from ..engine import patterns
    okv, errs = patterns.validate_pattern(pat)
    if not okv:
        raise ApiError(422, "pattern में गलती: " + "; ".join(str(e) for e in (errs or [])[:6]), errors=list(errs or []))
    try:
        saved = patterns.save_pattern(pat, user)
    except ValueError as e:
        raise ApiError(422, str(e))
    with db.tx() as c:
        res = {**(job.get("result") or {}), "saved": {"id": (saved or {}).get("id") if isinstance(saved, dict) else saved}}
        db.update(c, "jobs", job["id"], {"result": res})
        service.log(c, user["workspace_id"], "pattern.save_from_video", user_id=user["id"],
                    detail={"job": job["id"], "pattern": res["saved"]["id"]})
    return ok({"pattern": saved if isinstance(saved, dict) else {**pat, "id": saved}}, 201)


routes = [
    Route("/patterns/from-video", list_jobs),
    Route("/patterns/from-video", start, methods=["POST"]),
    Route("/patterns/from-video/{job_id}", get_job),
    Route("/patterns/from-video/{job_id}/save", save, methods=["POST"]),
]
