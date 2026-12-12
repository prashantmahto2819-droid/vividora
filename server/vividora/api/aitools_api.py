"""🪄 AI Tools: open-source models for photos and videos already in the Library. Each run makes a NEW Library item.

GET  /aitools                   → what can run here (models present, Vulkan GPU for Real-ESRGAN / RIFE, fal key) + recent jobs
POST /aitools/photo             → {library_id, op: cutout|erase|upscale, model?, mask? (PNG data URL), scale?, bg?}
POST /aitools/video             → {library_id, op: upscale|smooth|slowmo, scale?, factor?}
POST /aitools/scenes            → {library_id, split?: bool, only?: [index]}   shots of a long video (PySceneDetect)
POST /aitools/lipsync           → {library_id (video), audio_id}               LatentSync on fal.ai (paid)
POST /aitools/image3d           → {library_id (image), resolution?}            TRELLIS.2 on fal.ai (paid)
GET  /aitools/lottie            → our starter pack + the user's Lottie files;  GET /aitools/lottie/starter/{key} → its JSON
POST /aitools/lottie            → {source: "starter:key" | library_id, texts, font, tint, size, loops, speed} → transparent webm
GET  /aitools/jobs/{id}         → progress + the new Library item(s)
"""
from __future__ import annotations

import re

from starlette.requests import Request
from starlette.routing import Route

from .. import db, queue, service
from ..engine import cloudgpu, enhance, photoai
from .deps import ApiError, body, ok, rate_limit, require

KINDS = ("photoai", "enhance", "scenes", "cloudai", "lottie", "manim", "audiogram", "multicam")
VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".m4v")


def _item(user: dict, item_id: str, kinds: tuple[str, ...], what: str) -> dict:
    from .teams_api import visible_scopes
    it = db.get("library", str(item_id or ""))
    if not it or it["workspace_id"] != user["workspace_id"] or (it.get("scope") or "ws") not in visible_scopes(user):
        raise ApiError(404, "Library item नहीं मिला")
    if it["kind"] not in kinds:
        raise ApiError(422, what)
    return it


def _ext(it: dict) -> str:
    p = str(it.get("path") or "")
    return "." + p.rsplit(".", 1)[-1].lower() if "." in p else ""


def _view(j: dict | None) -> dict | None:
    if not j:
        return None
    pl, res = j.get("payload") or {}, j.get("result") or {}
    from .library import _view as lview
    ids = [res["library_id"]] if res.get("library_id") else list(res.get("library_ids") or [])
    items = [lview(it) for it in (db.get("library", i) for i in ids[:40]) if it]
    src = db.get("library", pl.get("library_id") or "")
    return {"id": j["id"], "kind": j["kind"], "op": pl.get("op") or j["kind"], "status": j["status"], "progress": j.get("progress"),
            "message": j.get("message"), "error": (j.get("error") or "").strip().splitlines()[-1][:300] if j.get("error") else None,
            "engine": res.get("engine"), "source": {"id": src["id"], "name": src["name"]} if src else ({"id": "", "name": pl["name"]} if pl.get("name") else None),
            "scenes": len(res.get("scenes") or []) if j["kind"] == "scenes" else None, "items": items, "created_at": j.get("created_at")}


def _manim_ok() -> bool:
    from ..engine import manimgen
    return manimgen.available()["ok"]


def _queue(user: dict, kind: str, payload: dict) -> dict:
    with db.tx() as c:
        tp = service.tools_project(c, user["workspace_id"])
        busy = c.execute(f"SELECT COUNT(*) FROM jobs WHERE project_id = ? AND kind IN ({','.join('?' * len(KINDS))}) AND status IN ('queued','running')",
                         (tp["id"], *KINDS)).fetchone()[0]
        if busy >= 24:
            raise ApiError(409, "पहले के काम पूरे होने दें (24 से ज़्यादा line में नहीं)")
        job = queue.enqueue(c, tp["id"], kind, {**payload, "user_id": user["id"]})
        service.log(c, user["workspace_id"], f"aitools.{kind}", user_id=user["id"], project_id=tp["id"],
                    detail={k: v for k, v in payload.items() if k != "mask"})
    return ok({"job": _view(job)}, 201)


@require("viewer")
async def state(request: Request, user: dict):
    row = db.conn().execute("SELECT id FROM projects WHERE workspace_id = ? AND kind = 'tools' LIMIT 1", (user["workspace_id"],)).fetchone()
    jobs = db.rows(db.conn().execute(
        f"SELECT * FROM jobs WHERE project_id = ? AND kind IN ({','.join('?' * len(KINDS))}) ORDER BY created_at DESC LIMIT 30",
        (row[0], *KINDS))) if row else []
    from ..engine import meter
    return ok({"photo": {"models": photoai.status(), "labels": photoai.LABELS},
               "video": enhance.status(), "ops": enhance.OPS,
               "cloud": {"ready": cloudgpu.ready(), "lipsync_usd": meter.price("lipsync"), "image3d_usd": meter.price("image3d_cloud"),
                         "extend_usd": round((meter.price("ai_video") or 0.04) * 5, 2),
                         "sam3_usd_30s": round(meter.price("sam3") * (30 * 24 / 16), 2)},
               "audiogram": {"sizes": list(__import__("vividora.engine.audiogram", fromlist=["x"]).SIZES),
                             "styles": __import__("vividora.engine.audiogram", fromlist=["x"]).STYLES},
               "translate": {"indictrans": __import__("vividora.engine.indictrans", fromlist=["x"]).available()},
               "charts": {"ok": _manim_ok(), "templates": __import__("vividora.engine.manimgen", fromlist=["x"]).TEMPLATES},
               "jobs": [_view(j) for j in jobs]})


@require("editor")
async def photo(request: Request, user: dict):
    rate_limit(request, "aitools", 30, 15)
    b = await body(request)
    it = _item(user, b.get("library_id"), ("image", "logo", "sticker", "frame"), "कोई photo चुनें")
    op = b.get("op") if b.get("op") in ("cutout", "erase", "upscale") else "cutout"
    pl = {"library_id": it["id"], "op": op, "ext": _ext(it)}
    if op == "cutout":
        pl["model"] = b.get("model") if b.get("model") in photoai.MATTE else "fast"
        bg = str(b.get("bg") or "")
        pl["bg"] = bg if len(bg) == 7 and bg.startswith("#") else ""
    elif op == "erase":
        m = str(b.get("mask") or "")
        if not m.startswith("data:image/png;base64,") or len(m) > 3_000_000:
            raise ApiError(422, "जो मिटाना है उस पर brush चलाएँ")
        pl["mask"] = m
    else:
        pl["scale"] = 4 if int(b.get("scale") or 2) >= 4 else 2
    return _queue(user, "photoai", pl)


@require("editor")
async def video(request: Request, user: dict):
    rate_limit(request, "aitools", 30, 15)
    b = await body(request)
    it = _item(user, b.get("library_id"), ("broll", "music"), "कोई video चुनें")
    if _ext(it) not in VIDEO_EXT:
        raise ApiError(422, "कोई video चुनें")
    op = b.get("op") if b.get("op") in enhance.OPS else "upscale"
    dur = float((it.get("meta") or {}).get("duration") or 0)
    if dur > 600:
        raise ApiError(422, "10 मिनट तक के video — पहले ✂ Scenes से छोटा करें")
    gif = {}
    if op == "gif":
        try:
            gif = {"gif_start": max(0.0, float(b.get("gif_start") or 0)), "gif_seconds": max(0.5, min(15.0, float(b.get("gif_seconds") or 4))),
                   "gif_width": int(b.get("gif_width") or 480) if int(b.get("gif_width") or 480) in (320, 480, 640, 800) else 480,
                   "gif_fps": int(b.get("gif_fps") or 12) if int(b.get("gif_fps") or 12) in (8, 10, 12, 15, 20) else 12}
        except (TypeError, ValueError):
            raise ApiError(422, "GIF की settings सही नहीं") from None
    return _queue(user, "enhance", {"library_id": it["id"], "op": op, "ext": _ext(it), "scale": 4 if int(b.get("scale") or 2) >= 4 else 2,
                                    "factor": 4 if int(b.get("factor") or 2) >= 4 else 2, **gif})


@require("editor")
async def audiogram(request: Request, user: dict):
    """Podcast / voice / song (or a video's sound) → a video with a live waveform, cover photo, title and captions."""
    from ..engine import audiogram as AG
    rate_limit(request, "aitools", 30, 15)
    b = await body(request)
    a = _item(user, b.get("library_id"), ("voice", "music", "sfx", "broll"), "कोई audio (या video) चुनें")
    img = _item(user, b.get("image_id"), ("image", "logo", "sticker"), "cover के लिए photo चुनें") if b.get("image_id") else None
    dur = float((a.get("meta") or {}).get("duration") or 0)
    try:
        start = max(0.0, float(b.get("start") or 0))
        secs = float(b.get("seconds") or 0) or None
    except (TypeError, ValueError):
        raise ApiError(422, "शुरुआत / लंबाई सही नहीं") from None
    if secs is not None:
        secs = max(1.0, min(AG.MAX_SECONDS, secs))
    elif dur > AG.MAX_SECONDS:
        secs = float(AG.MAX_SECONDS)
    col = lambda v, d: v if isinstance(v, str) and len(v) == 7 and v.startswith("#") else d  # noqa: E731
    return _queue(user, "audiogram", {"library_id": a["id"], "ext": _ext(a), "image_id": img["id"] if img else None, "image_ext": _ext(img) if img else None,
                                      "title": str(b.get("title") or "")[:120], "subtitle": str(b.get("subtitle") or "")[:120],
                                      "size": b.get("size") if b.get("size") in AG.SIZES else "9:16", "style": b.get("style") if b.get("style") in AG.STYLES else "bars",
                                      "color": col(b.get("color"), "#f5b83d"), "bg": col(b.get("bg"), "#101418"), "start": start, "seconds": secs,
                                      "captions": bool(b.get("captions")), "language": b.get("language") if b.get("language") in ("hi", "en") else "hi"})


@require("editor")
async def multicam(request: Request, user: dict):
    """2–4 cameras of one talk / podcast → synced by sound, cut to whoever speaks."""
    rate_limit(request, "aitools", 30, 15)
    b = await body(request)
    ids = [str(x) for x in (b.get("library_ids") or [])][:4]
    if len(ids) < 2 or len(set(ids)) != len(ids):
        raise ApiError(422, "2 से 4 अलग-अलग camera वाले video चुनें")
    items = [_item(user, i, ("broll",), "camera वाले video चुनें") for i in ids]
    if any(_ext(it) not in VIDEO_EXT for it in items):
        raise ApiError(422, "सिर्फ़ video चुनें")
    wide = b.get("wide")
    wide = int(wide) if str(wide).isdigit() and int(wide) < len(ids) else None
    af = b.get("audio_from", 0)
    af = "mix" if af == "mix" else (int(af) if str(af).isdigit() and int(af) < len(ids) else 0)
    try:
        ms = max(1.0, min(10.0, float(b.get("min_shot") or 2.0)))
        we = max(0.0, min(60.0, float(b.get("wide_every") or 0)))
    except (TypeError, ValueError):
        raise ApiError(422, "settings सही नहीं") from None
    return _queue(user, "multicam", {"library_ids": ids, "exts": [_ext(it) for it in items], "wide": wide, "audio_from": af,
                                     "min_shot": ms, "wide_every": we, "size": b.get("size") if b.get("size") in ("auto", "1080p", "720p", "vertical") else "auto",
                                     "library_id": ids[0]})


@require("editor")
async def scenes(request: Request, user: dict):
    rate_limit(request, "aitools", 30, 15)
    b = await body(request)
    it = _item(user, b.get("library_id"), ("broll", "music"), "कोई video चुनें")
    if _ext(it) not in VIDEO_EXT:
        raise ApiError(422, "कोई video चुनें")
    only = [int(i) for i in (b.get("only") or []) if str(i).isdigit()][:60]
    return _queue(user, "scenes", {"library_id": it["id"], "ext": _ext(it), "split": bool(b.get("split")), "only": only or None,
                                   "min_len": min(5.0, max(0.3, float(b.get("min_len") or 0.8)))})


@require("editor")
async def lipsync(request: Request, user: dict):
    rate_limit(request, "aitools_gpu", 10)
    if not cloudgpu.ready():
        raise ApiError(422, "fal.ai key नहीं है — API & Keys में डालें")
    b = await body(request)
    v = _item(user, b.get("library_id"), ("broll",), "चेहरे वाला video चुनें")
    a = _item(user, b.get("audio_id"), ("voice", "sfx", "music"), "नई आवाज़ (audio) चुनें")
    return _queue(user, "cloudai", {"op": "lipsync", "library_id": v["id"], "ext": _ext(v), "audio_id": a["id"], "audio_ext": _ext(a)})


@require("editor")
async def extend(request: Request, user: dict):
    """AI Extend: a clip that ends too soon keeps going ~5 s (its last frame → Wan 2.2 image-to-video)."""
    rate_limit(request, "aitools_gpu", 10)
    if not cloudgpu.ready():
        raise ApiError(422, "fal.ai key नहीं है — API & Keys में डालें")
    b = await body(request)
    v = _item(user, b.get("library_id"), ("broll",), "कोई video चुनें")
    return _queue(user, "cloudai", {"op": "extend", "library_id": v["id"], "ext": _ext(v), "prompt": str(b.get("prompt") or "")[:400],
                                    "join": b.get("join", True) is not False})


@require("editor")
async def sam3(request: Request, user: dict):
    """SAM 3: name an object ("person", "red car") → that object alone, as a transparent overlay clip."""
    rate_limit(request, "aitools_gpu", 10)
    if not cloudgpu.ready():
        raise ApiError(422, "fal.ai key नहीं है — API & Keys में डालें")
    b = await body(request)
    v = _item(user, b.get("library_id"), ("broll",), "कोई video चुनें")
    prompt = str(b.get("prompt") or "").strip()[:200]
    if not prompt:
        raise ApiError(422, "क्या काटना है लिखें — जैसे: person, car, dog (English में बेहतर)")
    try:
        thr = max(0.05, min(0.95, float(b.get("threshold") or 0.4)))
        start = max(0.0, float(b.get("start") or 0))
        secs = max(1.0, min(30.0, float(b.get("seconds") or 30)))
    except (TypeError, ValueError):
        raise ApiError(422, "settings सही नहीं") from None
    bg = b.get("bg") if isinstance(b.get("bg"), str) and len(b["bg"]) == 7 and b["bg"].startswith("#") else None
    return _queue(user, "cloudai", {"op": "sam3", "library_id": v["id"], "ext": _ext(v), "prompt": prompt, "threshold": thr,
                                    "start": start, "seconds": secs, "bg": bg})


@require("editor")
async def image3d(request: Request, user: dict):
    rate_limit(request, "aitools_gpu", 10)
    if not cloudgpu.ready():
        raise ApiError(422, "fal.ai key नहीं है — API & Keys में डालें")
    b = await body(request)
    it = _item(user, b.get("library_id"), ("image", "logo", "sticker"), "कोई photo चुनें")
    return _queue(user, "cloudai", {"op": "image3d", "library_id": it["id"], "ext": _ext(it), "resolution": int(b.get("resolution") or 1024)})


@require("viewer")
async def lottie_list(request: Request, user: dict):
    from ..engine import lottie as L
    from .teams_api import visible_scopes
    mine = db.rows(db.conn().execute("SELECT * FROM library WHERE workspace_id = ? AND kind = 'lottie' ORDER BY created_at DESC LIMIT 200",
                                     (user["workspace_id"],)))
    from .library import _view as lview
    return ok({"starter": L.starter_index(), "mine": [lview(it) for it in mine if (it.get("scope") or "ws") in visible_scopes(user)]})


@require("viewer")
async def lottie_starter(request: Request, user: dict):
    from starlette.responses import Response
    from ..engine import lottie as L
    key = request.path_params["key"]
    p = L.starter_dir() / f"{key}.json"
    if not key.replace("-", "").isalnum() or not p.exists():
        raise ApiError(404, "animation नहीं मिला")
    return Response(p.read_bytes(), media_type="application/json", headers={"Cache-Control": "public, max-age=3600"})


@require("editor")
async def lottie_render(request: Request, user: dict):
    rate_limit(request, "lottie", 30, 15)
    from ..engine import lottie as L
    b = await body(request)
    src = str(b.get("source") or "")
    pl: dict = {}
    if src.startswith("starter:"):
        key = src.split(":", 1)[1]
        if not key.replace("-", "").isalnum() or not (L.starter_dir() / f"{key}.json").exists():
            raise ApiError(404, "animation नहीं मिला")
        pl["starter"] = key
        name = next((x["label"] for x in L.starter_index() if x["key"] == key), key)
    else:
        it = _item(user, src, ("lottie",), "कोई Lottie (.json / .lottie) चुनें")
        pl.update(library_id=it["id"], ext=_ext(it))
        name = (it.get("name") or "lottie").rsplit(".", 1)[0]
    texts = {str(int(k)): str(v)[:200] for k, v in (b.get("texts") or {}).items() if str(k).isdigit()}
    tint = str(b.get("tint") or "")
    pl.update(texts=texts, font=str(b.get("font") or "")[:80], tint=tint if len(tint) == 7 and tint.startswith("#") else "",
              size=min(2160, max(256, int(b.get("size") or 1080))), loops=min(20, max(1, int(b.get("loops") or 1))),
              speed=min(4.0, max(0.25, float(b.get("speed") or 1))), name=str(b.get("name") or name)[:80])
    return _queue(user, "lottie", pl)


@require("editor")
async def chart(request: Request, user: dict):
    """📊 Manim animated chart / explainer → Library B-roll (mp4, or alpha webm when theme=transparent)."""
    rate_limit(request, "manim", 20, 10)
    from ..engine import manimgen
    b = await body(request)
    tpl = b.get("template") if b.get("template") in manimgen.TEMPLATES else "BarChart"
    its = []
    for it in (b.get("items") or [])[:12]:
        if not isinstance(it, dict):
            continue
        row = {"label": str(it.get("label") or "")[:60], "text": str(it.get("text") or "")[:80]}
        try:
            row["value"] = float(str(it.get("value", 0)).replace(",", "") or 0)
        except ValueError:
            row["value"] = 0.0
        its.append(row)
    if tpl == "Counter":
        try:
            float(str(b.get("value", "")).replace(",", ""))
        except ValueError:
            raise ApiError(422, "counter के लिए संख्या लिखें")
    elif len(its) < (2 if tpl in ("BarChart", "LineChart", "Compare", "Donut") else 1):
        raise ApiError(422, "कम से कम 2 lines (label, value) लिखें")

    def col(k):
        v = str(b.get(k) or "")
        return v if re.fullmatch(r"#[0-9a-fA-F]{6}", v) else ""

    spec = {"template": tpl, "title": str(b.get("title") or "")[:90], "subtitle": str(b.get("subtitle") or "")[:90], "source": str(b.get("source") or "")[:60],
            "items": its, "value": float(str(b.get("value") or 0).replace(",", "") or 0) if tpl == "Counter" else None, "label": str(b.get("label") or "")[:60],
            "prefix": str(b.get("prefix") or "")[:6], "suffix": str(b.get("suffix") or "")[:10], "decimals": min(2, max(0, int(b.get("decimals") or 0))),
            "theme": b.get("theme") if b.get("theme") in ("dark", "light", "transparent") else "dark", "accent": col("accent"), "bg": col("bg"),
            "size": b.get("size") if b.get("size") in manimgen.SIZES else "16:9", "res": str(b.get("res") or "1080") if str(b.get("res")) in ("480", "720", "1080") else "1080",
            "duration": min(20.0, max(2.0, float(b.get("duration") or 6))), "sort": bool(b.get("sort")), "font": str(b.get("font") or "Mukta")[:60],
            "name": str(b.get("name") or b.get("title") or manimgen.TEMPLATES[tpl]["label"])[:80]}
    return _queue(user, "manim", spec)


@require("editor")
async def translate(request: Request, user: dict):
    """IndicTrans2 on this CPU (optional install) — {text, src: en|hi, dst: hi|en} → {text}."""
    rate_limit(request, "translate", 20, 10)
    from starlette.concurrency import run_in_threadpool
    from ..engine import indictrans
    b = await body(request)
    src, dst = str(b.get("src") or "en"), str(b.get("dst") or "hi")
    text = str(b.get("text") or "").strip()
    if not text or len(text) > 4000:
        raise ApiError(422, "4000 अक्षर तक का text लिखें")
    if not indictrans.available():
        raise ApiError(422, "IndicTrans2 इस server पर नहीं है — .env में WITH_INDICTRANS=1 करके update करें")
    parts = [p for p in re.split(r"(?<=[.!?।])\s+|\n+", text) if p.strip()][:60]
    try:
        out = await run_in_threadpool(indictrans.translate, parts, src, dst)
    except ValueError as e:
        raise ApiError(422, str(e))
    return ok({"text": " ".join(out), "engine": "IndicTrans2"})


@require("viewer")
async def job_state(request: Request, user: dict):
    j = db.get("jobs", request.path_params["job_id"])
    p = db.get("projects", j["project_id"]) if j else None
    if not j or j["kind"] not in KINDS or not p or p["workspace_id"] != user["workspace_id"]:
        raise ApiError(404, "job नहीं मिला")
    return ok({"job": _view(j)})


routes = [
    Route("/aitools", state),
    Route("/aitools/photo", photo, methods=["POST"]),
    Route("/aitools/video", video, methods=["POST"]),
    Route("/aitools/scenes", scenes, methods=["POST"]),
    Route("/aitools/lipsync", lipsync, methods=["POST"]),
    Route("/aitools/extend", extend, methods=["POST"]),
    Route("/aitools/sam3", sam3, methods=["POST"]),
    Route("/aitools/audiogram", audiogram, methods=["POST"]),
    Route("/aitools/multicam", multicam, methods=["POST"]),
    Route("/aitools/image3d", image3d, methods=["POST"]),
    Route("/aitools/jobs/{job_id}", job_state),
    Route("/aitools/chart", chart, methods=["POST"]),
    Route("/aitools/translate", translate, methods=["POST"]),
    Route("/aitools/lottie", lottie_list),
    Route("/aitools/lottie", lottie_render, methods=["POST"]),
    Route("/aitools/lottie/starter/{key}", lottie_starter),
]
