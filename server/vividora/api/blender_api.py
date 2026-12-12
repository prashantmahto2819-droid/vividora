"""Blender 3D (🧊): real ray-traced 3D titles (Hindi + English, any font incl. Kalakar), logos and model showcases.

GET  /blender                → is Blender installed here, the choices (materials, animations, backgrounds …), recent jobs
POST /blender/estimate       → rough render time for these settings on this server
POST /blender                → queue a render (the worker runs Blender) → the video / photo lands in the Library
GET  /blender/jobs/{id}      → progress + the finished Library item
"""
from __future__ import annotations

import re

from starlette.requests import Request
from starlette.routing import Route

from .. import db, queue, service
from ..engine import blender3d as b3
from .deps import ApiError, body, ok, rate_limit, require

MAX_FRAMES = 30 * 20
_MARKS = re.compile("[\u1CD0-\u1CFF\uA8E0-\uA8F1\uFE00-\uFE0F]")  # Kalakar's invisible style markers


def _job_view(j: dict | None) -> dict | None:
    if not j:
        return None
    pl, res = j.get("payload") or {}, j.get("result") or {}
    item = None
    if res.get("library_id"):
        it = db.get("library", res["library_id"])
        if it:
            from .library import _view
            item = _view(it)
    return {"id": j["id"], "status": j["status"], "progress": j.get("progress"), "message": j.get("message"),
            "error": (j.get("error") or "").strip().splitlines()[-1][:300] if j.get("error") else None,
            "name": pl.get("name"), "mode": pl.get("mode"), "still": bool(pl.get("still")), "engine": res.get("engine") or pl.get("engine"),
            "created_at": j.get("created_at"), "seconds": res.get("seconds"), "item": item}


def _spec(b: dict, user: dict) -> dict:
    mode = b.get("mode") if b.get("mode") in ("text", "logo", "model") else "text"
    size = b.get("size") if b.get("size") in b3.SIZES else "16:9"
    w, h = b3.SIZES[size]
    scale = {"720": 2 / 3, "1080": 1.0, "480": 4 / 9}.get(str(b.get("res") or "720"), 2 / 3)
    w, h = int(round(w * scale / 2) * 2), int(round(h * scale / 2) * 2)
    fps = int(b.get("fps") or 24)
    fps = fps if fps in (24, 25, 30) else 24
    dur = min(20.0, max(1.0, float(b.get("duration") or 4)))
    if fps * dur > MAX_FRAMES:
        dur = MAX_FRAMES / fps

    def col(k):
        v = str(b.get(k) or "")
        return v if len(v) in (4, 7) and v.startswith("#") and all(ch in "0123456789abcdefABCDEF" for ch in v[1:]) else ""

    s = {"mode": mode, "material": b.get("material") if b.get("material") in {*b3.MATERIALS, "keep"} else "gold",
         "color1": col("color1"), "color2": col("color2"),
         "depth": min(0.6, max(0.02, float(b.get("depth") or 0.16))), "bevel": min(0.04, max(0.0, float(b.get("bevel") if b.get("bevel") is not None else 0.01))),
         "anim": b.get("anim") if b.get("anim") in b3.ANIMS else "spin_in",
         "bg": b.get("bg") if b.get("bg") in b3.BACKGROUNDS else "transparent", "bg_color": col("bg_color"), "bg_color2": col("bg_color2"),
         "engine": b.get("engine") if b.get("engine") in b3.ENGINES else "cycles", "quality": b.get("quality") if b.get("quality") in b3.QUALITY else "good",
         "w": w, "h": h, "fps": fps, "duration": round(dur, 2), "still": bool(b.get("still")), "glow": b.get("glow") if isinstance(b.get("glow"), bool) else None,
         "user_id": user["id"]}
    if s["material"] == "keep" and mode != "model":
        s["material"] = "gold"
    if mode == "text":
        text = str(b.get("text") or "").strip()
        if not text:
            raise ApiError(422, "text लिखें")
        if len(text) > 160 or text.count("\n") > 3:
            raise ApiError(422, "3D text छोटा रखें — 160 अक्षर / 4 लाइन तक")
        s["text"] = text
        if b.get("font_library_id"):
            it = db.get("library", str(b["font_library_id"]))
            if not it or it["workspace_id"] != user["workspace_id"] or it["kind"] != "font":
                raise ApiError(404, "font नहीं मिला")
            s["font_library_id"] = it["id"]
        else:
            from . import fonts_api
            fam = str(b.get("font") or "Vividora Shahi")
            entry = next((c for c in [*fonts_api.gen_catalog(), *fonts_api.catalog()] if c["family"] == fam), None)
            if not entry:
                raise ApiError(404, f"font '{fam}' नहीं मिला")
            files = entry.get("files") or {}
            s["font_file"] = files.get("bold" if b.get("bold") else "regular") or files.get("regular") or next(iter(files.values()))
            s["font"] = fam
        s["name"] = _MARKS.sub("", str(b.get("name") or "") or text.replace("\n", " "))[:60]
    else:
        key = "logo_library_id" if mode == "logo" else "model_library_id"
        it = db.get("library", str(b.get(key) or ""))
        if not it or it["workspace_id"] != user["workspace_id"]:
            raise ApiError(404, "Library item नहीं मिला")
        name = (it.get("name") or "").lower()
        ext = "." + (it.get("path") or "").rsplit(".", 1)[-1].lower()
        if mode == "logo" and (it["kind"] not in ("image", "logo", "sticker") or ext == ".svg"):
            raise ApiError(422, "logo के लिए Library की कोई photo (PNG — transparent हो तो सबसे अच्छा) चुनें")
        if mode == "model" and it["kind"] != "3d_model" and ext not in (".glb", ".gltf", ".obj", ".stl", ".fbx"):
            raise ApiError(422, "3D model (.glb / .obj / .stl / .fbx) चुनें")
        s[key] = it["id"]
        s["model_ext"] = ext if ext in (".glb", ".gltf", ".obj", ".stl", ".fbx") else ".glb"
        s["own_colors"] = b.get("own_colors", True) is not False
        s["name"] = (str(b.get("name") or "") or (it.get("name") or mode).rsplit(".", 1)[0])[:60]
    if s["bg"] == "image":
        it = db.get("library", str(b.get("bg_library_id") or ""))
        if not it or it["workspace_id"] != user["workspace_id"] or it["kind"] not in ("image", "frame"):
            raise ApiError(422, "background के लिए Library की photo चुनें")
        s["bg_library_id"] = it["id"]
    return s


@require("viewer")
async def state(request: Request, user: dict):
    row = db.conn().execute("SELECT id FROM projects WHERE workspace_id = ? AND kind = 'tools' LIMIT 1", (user["workspace_id"],)).fetchone()
    jobs = db.rows(db.conn().execute("SELECT * FROM jobs WHERE project_id = ? AND kind = 'blender3d' ORDER BY created_at DESC LIMIT 24",
                                     (row[0],))) if row else []
    return ok({"blender": b3.available(), "materials": b3.MATERIALS, "anims": b3.ANIMS, "backgrounds": b3.BACKGROUNDS,
               "engines": b3.ENGINES, "quality": b3.QUALITY, "sizes": list(b3.SIZES), "jobs": [_job_view(j) for j in jobs]})


@require("viewer")
async def estimate(request: Request, user: dict):
    b = await body(request)
    try:
        s = _spec({**b, "text": b.get("text") or "x", "mode": "text"}, user)
    except ApiError:
        s = {"w": 1280, "h": 720, "fps": 24, "duration": 4}
    s.update({k: b.get(k) for k in ("engine", "quality", "material") if b.get(k)})
    s["still"] = bool(b.get("still"))
    sec = b3.estimate(s, cores=int(__import__("os").getenv("WORKER_CPUS") or 12))
    return ok({"seconds": round(sec), "frames": b3.frames(s)})


@require("editor")
async def start(request: Request, user: dict):
    rate_limit(request, "blender3d", 10)
    s = _spec(await body(request), user)
    with db.tx() as c:
        tp = service.tools_project(c, user["workspace_id"])
        busy = c.execute("SELECT COUNT(*) FROM jobs WHERE project_id = ? AND kind = 'blender3d' AND status IN ('queued','running')",
                         (tp["id"],)).fetchone()[0]
        if busy >= 4:
            raise ApiError(409, "पहले के 3D render पूरे होने दें (4 से ज़्यादा line में नहीं)")
        job = queue.enqueue(c, tp["id"], "blender3d", s)
        service.log(c, user["workspace_id"], "blender3d.start", user_id=user["id"], project_id=tp["id"],
                    detail={k: s.get(k) for k in ("mode", "material", "anim", "engine", "still", "name")})
    return ok({"job": _job_view(job), "available": b3.available()["ok"]}, 201)


@require("viewer")
async def job_state(request: Request, user: dict):
    j = db.get("jobs", request.path_params["job_id"])
    p = db.get("projects", j["project_id"]) if j else None
    if not j or j["kind"] != "blender3d" or not p or p["workspace_id"] != user["workspace_id"]:
        raise ApiError(404, "job नहीं मिला")
    return ok({"job": _job_view(j)})


routes = [
    Route("/blender", state, methods=["GET"]),
    Route("/blender", start, methods=["POST"]),
    Route("/blender/estimate", estimate, methods=["POST"]),
    Route("/blender/jobs/{job_id}", job_state),
]
