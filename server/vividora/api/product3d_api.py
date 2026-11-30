"""3D product explainer API — model intake, node list, product rig (parts editor), shot snapshots.

GET    /product3d/status                     which model3d renderers this server has (sidecar 3D / Blender / snapshots)
POST   /product3d/import                     multipart file=.glb|.gltf|.obj|.stl, name?, up=y|z → library 3d_model
GET    /product3d/models/{item_id}/nodes     node tree of a 3d_model (names, mesh, bbox) + shot suggestions
GET    /product3d/rigs                       the workspace's product rigs
GET    /product3d/rigs/{item_id}             one rig (rig id = the 3d_model's library id; one rig per model)
PUT    /product3d/rigs/{item_id}             save {name, size, background, lighting, overview, parts[]} → validated rig
DELETE /product3d/rigs/{item_id}             forget the rig (the model and its snapshots stay in the library)
POST   /product3d/rigs/{item_id}/snapshot    multipart file=PNG, part=<index>|overview, ax?, ay? → rig snapshot

The rig lives in the model's library meta (`meta.rig`); snapshots are library images (tags product3d,snapshot).
A pattern run with {"rig_id": …} (api/pattern_run_api.py) gets payload_rig(): the rig + every file's path.
"""

from __future__ import annotations

import copy
import logging
import tempfile
from pathlib import Path

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.routing import Route

from .. import db, service, storage
from ..engine import product3d
from .deps import ApiError, body, ok, require
from .library import _add_file, _url, _view

log = logging.getLogger("vividora.api.product3d")
MAX_UPLOAD = product3d.MAX_GLB
MAX_SNAPSHOT = 15 * 1024 * 1024
EXTS = (".glb", ".gltf", ".obj", ".stl")


def _model(item_id: str, workspace_id: str) -> dict:
    it = db.get("library", item_id)
    if not it or it["kind"] != "3d_model" or it["workspace_id"] != workspace_id:
        raise ApiError(404, "3D model नहीं मिला")
    return it


def _info(it: dict) -> dict:
    try:
        return product3d.glb_info(storage.abs_path(it["path"]))
    except product3d.ModelError as e:
        raise ApiError(422, str(e))
    except (OSError, ValueError) as e:
        raise ApiError(422, f"model पढ़ा नहीं गया: {e}")


def _rig_view(it: dict) -> dict | None:
    rig = (it.get("meta") or {}).get("rig")
    if not rig:
        return None
    rig = {**copy.deepcopy(rig), "id": it["id"], "model_id": it["id"], "model_name": it["name"], "model_url": _url(it)}
    for ref in [rig.get("overview") or {}] + list(rig.get("parts") or []):
        snap = ref.get("snapshot")
        if snap:
            row = db.get("library", snap["id"])
            snap["url"] = _url(row) if row else None
            snap.pop("path", None)
    return rig


@require("viewer")
async def status(request: Request, user: dict):
    return ok(product3d.status())


@require("editor")
async def import_model(request: Request, user: dict):
    form = await request.form()
    up = form.get("file")
    if not up or not hasattr(up, "read"):
        raise ApiError(422, ".glb / .gltf / .obj / .stl फ़ाइल चुनें")
    data = await up.read()
    if len(data) > MAX_UPLOAD:
        raise ApiError(413, f"फ़ाइल बहुत बड़ी (max {MAX_UPLOAD // 1048576} MB)")
    fname = str(getattr(up, "filename", "") or "model.glb")
    name = str(form.get("name") or Path(fname).stem or "3D model")[:120]
    upv = str(form.get("up") or "").lower()
    z_up = True if upv == "z" else False if upv == "y" else None
    try:
        glb = await run_in_threadpool(product3d.to_glb, data, fname, z_up=z_up)
        info = await run_in_threadpool(product3d.glb_info, glb)
    except product3d.ModelError as e:
        raise ApiError(422, str(e))
    with tempfile.TemporaryDirectory(prefix="p3d_") as td:
        src = Path(td) / f"{storage.safe_name(Path(fname).stem, 'model')}.glb"
        src.write_bytes(glb)
        item = _add_file(user["workspace_id"], user["id"], "3d_model", src, name=name, tags="3d,glb,product",
                         source="import", license="", analyse=False)
    with db.tx() as c:
        service.log(c, user["workspace_id"], "product3d.import", user_id=user["id"],
                    detail={"item_id": item["id"], "name": name, "from": Path(fname).suffix.lower(), "nodes": info["counts"]["nodes"]})
    return ok({"item": _view(item), "converted": data[:4] != b"glTF", "counts": info["counts"]}, 201)


@require("viewer")
async def nodes(request: Request, user: dict):
    it = _model(request.path_params["item_id"], user["workspace_id"])
    info = await run_in_threadpool(_info, it)
    for n in info["nodes"]:
        n["suggest"] = product3d.suggest_shot(n.get("bbox"), info.get("bbox")) if n.get("bbox") else None
    return ok({**info, "model_id": it["id"], "name": it["name"], "url": _url(it)})


@require("viewer")
async def list_rigs(request: Request, user: dict):
    rows = db.rows(db.conn().execute("SELECT * FROM library WHERE workspace_id = ? AND kind = '3d_model' ORDER BY created_at DESC LIMIT 200",
                                     (user["workspace_id"],)))
    out = []
    for r in rows:
        rig = (r.get("meta") or {}).get("rig")
        if rig:
            out.append({"id": r["id"], "name": rig.get("name") or r["name"], "model_name": r["name"], "parts": len(rig.get("parts") or []),
                        "snapshots": len(product3d.rig_files(rig)), "size": rig.get("size"), "updated_at": rig.get("updated_at")})
    return ok({"rigs": out})


@require("viewer")
async def get_rig(request: Request, user: dict):
    it = _model(request.path_params["item_id"], user["workspace_id"])
    return ok({"rig": _rig_view(it)})


def _keep_snapshots(new: dict, old: dict | None) -> None:
    """The editor sends snapshots as {id} (+url); paths come from the stored rig / library, never from the browser."""
    old_by = {}
    for ref in [((old or {}).get("overview") or {})] + list((old or {}).get("parts") or []):
        if ref.get("snapshot"):
            old_by[ref["snapshot"]["id"]] = ref["snapshot"]
    for ref in [new.get("overview") or {}] + list(new.get("parts") or []):
        snap = ref.get("snapshot")
        if not snap:
            continue
        keep = old_by.get(snap["id"])
        if keep and keep.get("path"):
            ref["snapshot"] = {"id": keep["id"], "path": keep["path"]}
        else:
            ref.pop("snapshot", None)


def save_rig(it: dict, raw: dict, info: dict) -> dict:
    old = (it.get("meta") or {}).get("rig")
    errors, rig = product3d.validate_rig({**raw, "model_id": it["id"], "asset": it["path"]}, info)
    if errors:
        raise ApiError(422, "; ".join(errors[:8]), errors=errors)
    _keep_snapshots(rig, old)
    rig["updated_at"] = db.now()
    meta = dict(it.get("meta") or {})
    meta["rig"] = rig
    with db.tx() as c:
        db.update(c, "library", it["id"], {"meta": meta})
    it["meta"] = meta
    return rig


@require("editor")
async def put_rig(request: Request, user: dict):
    it = _model(request.path_params["item_id"], user["workspace_id"])
    data = await body(request)
    raw = data.get("rig") if isinstance(data.get("rig"), dict) else data
    info = await run_in_threadpool(_info, it)
    save_rig(it, raw, info)
    with db.tx() as c:
        service.log(c, user["workspace_id"], "product3d.rig", user_id=user["id"],
                    detail={"item_id": it["id"], "parts": len(raw.get("parts") or [])})
    return ok({"rig": _rig_view(it)})


@require("editor")
async def delete_rig(request: Request, user: dict):
    it = _model(request.path_params["item_id"], user["workspace_id"])
    meta = dict(it.get("meta") or {})
    meta.pop("rig", None)
    with db.tx() as c:
        db.update(c, "library", it["id"], {"meta": meta})
    return ok()


def _drop_item(item_id: str, workspace_id: str) -> None:
    row = db.get("library", item_id)
    if not row or row["workspace_id"] != workspace_id or "snapshot" not in (row.get("tags") or ""):
        return
    with db.tx() as c:
        c.execute("DELETE FROM library WHERE id = ?", (row["id"],))
    try:
        storage.abs_path(row["path"]).unlink(missing_ok=True)
    except (ValueError, OSError):
        pass


@require("editor")
async def snapshot(request: Request, user: dict):
    """One shot's still from the parts editor (PNG at video size) + where the callout anchor landed (ax, ay as
    0–1 fractions of the image). Replaces that part's older snapshot."""
    it = _model(request.path_params["item_id"], user["workspace_id"])
    rig = (it.get("meta") or {}).get("rig")
    if not rig:
        raise ApiError(409, "पहले parts सेव करें (save the rig first)")
    form = await request.form()
    up = form.get("file")
    if not up or not hasattr(up, "read"):
        raise ApiError(422, "PNG फ़ाइल नहीं मिली")
    data = await up.read()
    if len(data) > MAX_SNAPSHOT or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ApiError(422, "snapshot PNG होना चाहिए (max 15 MB)")
    which = str(form.get("part") or "")
    if which == "overview":
        ref = rig.setdefault("overview", {})
        label = "overview"
    else:
        try:
            k = int(which)
            ref = rig["parts"][k]
        except (ValueError, IndexError, KeyError):
            raise ApiError(422, "part नंबर ग़लत")
        label = ref["name"]
    with tempfile.TemporaryDirectory(prefix="p3dsnap_") as td:
        src = Path(td) / f"{storage.safe_name(label, 'shot')}.png"
        src.write_bytes(data)
        img = _add_file(user["workspace_id"], user["id"], "image", src, name=f"{rig.get('name') or it['name']} · {label}"[:120],
                        tags="product3d,snapshot", source="product3d", license="", analyse=False)
    if (ref.get("snapshot") or {}).get("id"):
        _drop_item(ref["snapshot"]["id"], user["workspace_id"])
    ref["snapshot"] = {"id": img["id"], "path": img["path"]}
    try:
        ax, ay = float(form.get("ax")), float(form.get("ay"))
        if which != "overview" and 0 <= ax <= 1 and 0 <= ay <= 1:
            ref["anchor2d"] = [round(ax, 4), round(ay, 4)]
    except (TypeError, ValueError):
        pass
    meta = dict(it.get("meta") or {})
    meta["rig"] = rig
    with db.tx() as c:
        db.update(c, "library", it["id"], {"meta": meta})
    it["meta"] = meta
    return ok({"snapshot": {"id": img["id"], "url": _url(img)}, "rig": _rig_view(it)}, 201)


def payload_rig(rig_id: str, workspace_id: str) -> dict:
    """The rig for a pattern_video job (the worker has no database): rig + model {id, path} + snapshot paths.
    Raises ApiError 404 / 409 for the API to show."""
    it = db.get("library", rig_id)
    if not it or it["kind"] != "3d_model" or it["workspace_id"] != workspace_id:
        raise ApiError(404, "product rig / 3D model नहीं मिला")
    rig = (it.get("meta") or {}).get("rig")
    if not rig or not rig.get("parts"):
        raise ApiError(409, "इस model के parts अभी नाम नहीं किए — 3D Product editor में parts बनाकर सेव करें")
    out = {k: v for k, v in rig.items() if k != "updated_at"}
    out["id"], out["asset"], out["model"] = it["id"], it["path"], {"id": it["id"], "path": it["path"]}
    for ref in [out.get("overview") or {}] + list(out.get("parts") or []):
        snap = ref.get("snapshot")
        if snap:
            row = db.get("library", snap["id"])
            if row and row["workspace_id"] == workspace_id:
                ref["snapshot"] = {"id": row["id"], "path": row["path"]}
            else:
                ref.pop("snapshot", None)
    return out


routes = [
    Route("/product3d/status", status),
    Route("/product3d/import", import_model, methods=["POST"]),
    Route("/product3d/models/{item_id}/nodes", nodes),
    Route("/product3d/rigs", list_rigs),
    Route("/product3d/rigs/{item_id}", get_rig),
    Route("/product3d/rigs/{item_id}", put_rig, methods=["PUT"]),
    Route("/product3d/rigs/{item_id}", delete_rig, methods=["DELETE"]),
    Route("/product3d/rigs/{item_id}/snapshot", snapshot, methods=["POST"]),
]
