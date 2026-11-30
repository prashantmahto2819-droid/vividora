"""3D product explainer — model intake, parts ("product rig"), model3d scenes and the snapshot fallback.

    info = product3d.glb_info(path_or_bytes)        # nodes (names, mesh, parent, world bbox), model bbox
    glb  = product3d.to_glb(data, "crane.obj")      # .glb / .gltf (embedded buffers) / .obj / .stl → GLB bytes
    errors, rig = product3d.validate_rig(raw, info) # product rig JSON (parts editor, web/dist/assets/product3d.js)
    pat  = product3d.prepare_pattern(pattern, rig)  # pattern slots → one model3d scene per named part
    doc  = product3d.fill_scenes(doc, pat, rig)     # LLM scene JSON + rig → asset, shots, callouts, snapshots
    doc  = product3d.expand_for_ffmpeg(doc, size_of)# normalized model3d → kinetic_text scenes over snapshot PNGs

How a model3d scene is drawn (docs/product-3d.md):
    1. Node sidecar with headless three.js (MODEL3D_SIDECAR=1, render-service/lib/model3d.mjs) — real 3D motion
    2. Blender headless (BLENDER_BIN, engine/blender3d.py) — EEVEE, on the Z440 / a cloud GPU
    3. FFmpeg (always): the snapshot PNG of every shot (parts editor → «📸 सभी shots») with a slow zoom around the
       part's callout anchor, a leader line + label, and the word-timed captions at the bottom.

Camera moves are the same everywhere (product3d.js, render-service/model3d/player.mjs, server/tools/
blender_model3d.py — keep the four in step): orbit, push_in, slide, top_down, static. Standard library only.
"""

from __future__ import annotations

import base64
import copy
import itertools
import json
import math
import re
import struct
from pathlib import Path
from typing import Any, Callable

from . import scenejson

RIG_VERSION = 1
MAX_PARTS = 12
MAX_NODES = 4000
MAX_GLB = 150 * 1024 * 1024
SHOTS = scenejson.SHOTS
HERO_T = {"orbit": 0.5, "push_in": 1.0, "slide": 0.5, "top_down": 1.0, "static": 0.0}   # snapshot moment of a shot
OVERVIEW_ROLES = ("hook", "reveal", "overview", "product_reveal", "intro")
SHOT_LABEL = {"orbit": "चारों ओर घूमे (orbit)", "push_in": "पास जाए (push-in)", "slide": "girder के साथ चले (slide)",
              "top_down": "ऊपर से (top-down)", "static": "ठहरा (static)"}
# FFmpeg fallback: zoom from → to (around the callout anchor) per shot type
FALLBACK_ZOOM = {"orbit": (1.05, 1.14), "push_in": (1.0, 1.28), "slide": (1.08, 1.18), "top_down": (1.22, 1.04),
                 "static": (1.02, 1.06)}
BACKDROP_COLORS = {"studio_dark": ("#1A1F27", "#07090C"), "industrial": ("#2A2620", "#0C0B09"), "plain": ("#101215", "#101215")}

_CT = {5120: ("b", 1), 5121: ("B", 1), 5122: ("h", 2), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
_NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class ModelError(ValueError):
    """The file is not a usable 3D model. Message: Hindi + English."""


# ================================================================ glTF / GLB reading
def read_gltf(data: bytes) -> tuple[dict, bytes | None]:
    """GLB (binary) or .gltf (JSON) bytes → (json, BIN chunk or None)."""
    if data[:4] == b"glTF":
        if len(data) < 20:
            raise ModelError("GLB फ़ाइल अधूरी है (truncated GLB)")
        _, version, length = struct.unpack_from("<4sII", data, 0)
        if version != 2:
            raise ModelError(f"glTF version {version} नहीं चलेगा, 2 चाहिए (only glTF 2.0)")
        off, js, binc = 12, None, None
        while off + 8 <= min(length, len(data)):
            clen, ctype = struct.unpack_from("<II", data, off)
            chunk = data[off + 8: off + 8 + clen]
            if ctype == 0x4E4F534A:
                js = chunk
            elif ctype == 0x004E4942 and binc is None:
                binc = chunk
            off += 8 + clen + (-clen % 4)
        if js is None:
            raise ModelError("GLB में JSON chunk नहीं (no JSON chunk in GLB)")
        try:
            return json.loads(js.decode("utf-8").rstrip(" \x00")), binc
        except ValueError:
            raise ModelError("GLB का JSON पढ़ा नहीं गया (bad JSON chunk)") from None
    try:
        doc = json.loads(data.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError):
        raise ModelError("यह .glb / .gltf फ़ाइल नहीं लगती (not a glTF file)") from None
    if not isinstance(doc, dict) or "asset" not in doc:
        raise ModelError("glTF JSON में 'asset' नहीं (not a glTF document)")
    return doc, None


def _identity() -> list[float]:
    return [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]


def _mul(a: list[float], b: list[float]) -> list[float]:
    """Column-major 4×4: a · b."""
    out = [0.0] * 16
    for c in range(4):
        for r in range(4):
            out[c * 4 + r] = sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4))
    return out


def _trs(node: dict) -> list[float]:
    if isinstance(node.get("matrix"), list) and len(node["matrix"]) == 16:
        return [float(x) for x in node["matrix"]]
    tx, ty, tz = (node.get("translation") or [0, 0, 0])[:3]
    qx, qy, qz, qw = (node.get("rotation") or [0, 0, 0, 1])[:4]
    sx, sy, sz = (node.get("scale") or [1, 1, 1])[:3]
    xx, yy, zz, xy, xz, yz, wx, wy, wz = qx * qx, qy * qy, qz * qz, qx * qy, qx * qz, qy * qz, qw * qx, qw * qy, qw * qz
    return [(1 - 2 * (yy + zz)) * sx, 2 * (xy + wz) * sx, 2 * (xz - wy) * sx, 0,
            2 * (xy - wz) * sy, (1 - 2 * (xx + zz)) * sy, 2 * (yz + wx) * sy, 0,
            2 * (xz + wy) * sz, 2 * (yz - wx) * sz, (1 - 2 * (xx + yy)) * sz, 0,
            tx, ty, tz, 1.0]


def _apply(m: list[float], p: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z = p
    return (m[0] * x + m[4] * y + m[8] * z + m[12], m[1] * x + m[5] * y + m[9] * z + m[13],
            m[2] * x + m[6] * y + m[10] * z + m[14])


def _box_union(a: list | None, b: list | None) -> list | None:
    if not a:
        return copy.deepcopy(b) if b else None
    if not b:
        return a
    return [[min(a[0][i], b[0][i]) for i in range(3)], [max(a[1][i], b[1][i]) for i in range(3)]]


def _box_xf(m: list[float], lo: list, hi: list) -> list:
    pts = [_apply(m, (x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    return [[min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]]


def _mesh_box(doc: dict, mesh: dict) -> list | None:
    box = None
    for prim in mesh.get("primitives") or []:
        acc_i = (prim.get("attributes") or {}).get("POSITION")
        accs = doc.get("accessors") or []
        if not isinstance(acc_i, int) or acc_i >= len(accs):
            continue
        acc = accs[acc_i]
        lo, hi = acc.get("min"), acc.get("max")
        if isinstance(lo, list) and isinstance(hi, list) and len(lo) >= 3 and len(hi) >= 3:
            box = _box_union(box, [[float(x) for x in lo[:3]], [float(x) for x in hi[:3]]])
    return box


def box_view(box: list | None) -> dict | None:
    """[[min], [max]] → {min, max, center, size, radius} (rounded)."""
    if not box:
        return None
    lo, hi = box
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]
    s = [hi[i] - lo[i] for i in range(3)]
    r = 0.5 * math.sqrt(sum(x * x for x in s))
    rd = lambda v: [round(x, 5) for x in v]  # noqa: E731
    return {"min": rd(lo), "max": rd(hi), "center": rd(c), "size": rd(s), "radius": round(r, 5)}


def glb_info(src: str | Path | bytes) -> dict:
    """Nodes of a GLB / glTF: [{index, name, mesh, mesh_name, parent, children, depth, bbox (world, the node and
    everything under it)}], meshes, the whole model's bbox and counts. Names are the file's own (not sanitised)."""
    data = Path(src).read_bytes() if isinstance(src, (str, Path)) else bytes(src)
    doc, _ = read_gltf(data)
    nodes = doc.get("nodes") or []
    meshes = doc.get("meshes") or []
    if len(nodes) > MAX_NODES:
        raise ModelError(f"बहुत ज़्यादा nodes ({len(nodes)} > {MAX_NODES}) — CAD export में parts मिलाएँ (too many nodes)")
    parent: dict[int, int] = {}
    for i, n in enumerate(nodes):
        for ch in (n.get("children") or []) if isinstance(n, dict) else []:
            if isinstance(ch, int) and 0 <= ch < len(nodes) and ch not in parent and ch != i:
                parent[ch] = i
    scenes = doc.get("scenes") or []
    sc_i = doc.get("scene", 0) if isinstance(doc.get("scene"), int) else 0
    roots = [r for r in ((scenes[sc_i] if sc_i < len(scenes) else {}).get("nodes") or []) if isinstance(r, int) and r < len(nodes)] \
        or [i for i in range(len(nodes)) if i not in parent]
    world: dict[int, list[float]] = {}
    depth: dict[int, int] = {}
    order: list[int] = []
    stack = [(r, _identity(), 0) for r in reversed(roots)]
    seen: set[int] = set()
    while stack:
        i, pm, dp = stack.pop()
        if i in seen:
            continue
        seen.add(i)
        n = nodes[i] if isinstance(nodes[i], dict) else {}
        m = _mul(pm, _trs(n))
        world[i], depth[i] = m, dp
        order.append(i)
        for ch in reversed([c for c in n.get("children") or [] if isinstance(c, int) and 0 <= c < len(nodes)]):
            stack.append((ch, m, dp + 1))
    own: dict[int, list | None] = {}
    for i in order:
        n = nodes[i]
        mi = n.get("mesh")
        mb = _mesh_box(doc, meshes[mi]) if isinstance(mi, int) and 0 <= mi < len(meshes) else None
        own[i] = _box_xf(world[i], *mb) if mb else None
    sub: dict[int, list | None] = dict(own)
    for i in reversed(order):                       # children come after their parent in `order`
        p = parent.get(i)
        if p is not None and p in sub:
            sub[p] = _box_union(sub[p], sub[i])
    out = []
    model_box = None
    for i in order:
        n = nodes[i]
        mi = n.get("mesh") if isinstance(n.get("mesh"), int) and 0 <= n.get("mesh") < len(meshes) else None
        out.append({"index": i, "name": str(n.get("name") or "").strip() or f"node_{i}",
                    "mesh": mi, "mesh_name": (str(meshes[mi].get("name") or "") if mi is not None else None),
                    "parent": parent.get(i), "children": [c for c in n.get("children") or [] if isinstance(c, int)],
                    "depth": depth[i], "bbox": box_view(sub[i])})
        if parent.get(i) is None:
            model_box = _box_union(model_box, sub[i])
    return {"nodes": out, "meshes": [str(m.get("name") or f"mesh_{k}") for k, m in enumerate(meshes)],
            "bbox": box_view(model_box), "generator": str((doc.get("asset") or {}).get("generator") or ""),
            "counts": {"nodes": len(nodes), "meshes": len(meshes), "materials": len(doc.get("materials") or []),
                       "animations": len(doc.get("animations") or [])}}


# ================================================================ GLB writing (OBJ / STL / embedded .gltf → GLB)
def _pad(b: bytes, fill: bytes = b"\x00") -> bytes:
    return b + fill * (-len(b) % 4)


def pack_glb(doc: dict, binc: bytes | None) -> bytes:
    js = _pad(json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), b" ")
    chunks = struct.pack("<II", len(js), 0x4E4F534A) + js
    if binc:
        binc = _pad(binc)
        chunks += struct.pack("<II", len(binc), 0x004E4942) + binc
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def meshes_to_glb(parts: list[tuple[str, list[float]]], *, name: str = "model", z_up: bool = False,
                  color: tuple[float, float, float] = (0.62, 0.64, 0.68)) -> bytes:
    """[(part name, flat triangle positions [x,y,z, x,y,z, …])] → GLB with one node + mesh per part (flat normals),
    under one root node `name`. z_up=True turns a CAD Z-up model to glTF's Y-up."""
    if not parts:
        raise ModelError("model में कोई triangle नहीं मिला (no triangles)")
    buf = bytearray()
    views, accs, meshes, nodes = [], [], [], []
    for pname, pos in parts:
        n_tri = len(pos) // 9
        if not n_tri:
            continue
        pos = pos[:n_tri * 9]
        nor: list[float] = []
        for t in range(n_tri):
            ax, ay, az, bx, by, bz, cx, cy, cz = pos[t * 9:(t + 1) * 9]
            ux, uy, uz, vx, vy, vz = bx - ax, by - ay, bz - az, cx - ax, cy - ay, cz - az
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            nor += [nx / ln, ny / ln, nz / ln] * 3
        lo = [min(pos[k::3]) for k in range(3)]
        hi = [max(pos[k::3]) for k in range(3)]
        for arr, mm in ((pos, (lo, hi)), (nor, None)):
            off = len(buf)
            buf += struct.pack(f"<{len(arr)}f", *arr)
            views.append({"buffer": 0, "byteOffset": off, "byteLength": len(arr) * 4, "target": 34962})
            acc = {"bufferView": len(views) - 1, "componentType": 5126, "count": len(arr) // 3, "type": "VEC3"}
            if mm:
                acc.update(min=mm[0], max=mm[1])
            accs.append(acc)
        meshes.append({"name": pname, "primitives": [{"attributes": {"POSITION": len(accs) - 2, "NORMAL": len(accs) - 1},
                                                      "material": 0}]})
        nodes.append({"name": pname, "mesh": len(meshes) - 1})
    if not meshes:
        raise ModelError("model में कोई triangle नहीं मिला (no triangles)")
    root = {"name": name, "children": list(range(len(nodes)))}
    if z_up:
        root["rotation"] = [-math.sqrt(0.5), 0.0, 0.0, math.sqrt(0.5)]
    nodes.append(root)
    doc = {"asset": {"version": "2.0", "generator": "Vividora product3d"}, "scene": 0,
           "scenes": [{"nodes": [len(nodes) - 1]}], "nodes": nodes, "meshes": meshes,
           "materials": [{"name": "steel", "pbrMetallicRoughness": {"baseColorFactor": [*color, 1.0],
                                                                    "metallicFactor": 0.55, "roughnessFactor": 0.45},
                          "doubleSided": True}],
           "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(_pad(bytes(buf)))}]}
    return pack_glb(doc, bytes(buf))


def stl_parts(data: bytes, name: str = "part") -> list[tuple[str, list[float]]]:
    """Binary or ASCII STL → one part (STL has no part names; ASCII `solid <name>` blocks become parts)."""
    head = data[:512].lstrip().lower()
    if head.startswith(b"solid") and b"facet" in data[:4096].lower():
        parts, cur, pos = [], name, []
        for line in data.decode("utf-8", "replace").splitlines():
            w = line.strip().split()
            if not w:
                continue
            k = w[0].lower()
            if k == "solid":
                cur, pos = (" ".join(w[1:]) or name), []
            elif k == "vertex" and len(w) >= 4:
                try:
                    pos += [float(w[1]), float(w[2]), float(w[3])]
                except ValueError:
                    raise ModelError("STL की vertex line ख़राब है (bad ASCII STL)") from None
            elif k == "endsolid":
                if pos:
                    parts.append((cur, pos))
                pos = []
        if pos:
            parts.append((cur, pos))
        return parts
    if len(data) < 84:
        raise ModelError("STL फ़ाइल अधूरी है (truncated STL)")
    n = struct.unpack_from("<I", data, 80)[0]
    if 84 + n * 50 > len(data):
        raise ModelError("STL में triangles की गिनती फ़ाइल से ज़्यादा (truncated binary STL)")
    pos: list[float] = []
    for t in range(n):
        pos += struct.unpack_from("<9f", data, 84 + t * 50 + 12)
    return [(name, pos)]


def obj_parts(text: str, name: str = "part") -> list[tuple[str, list[float]]]:
    """Wavefront OBJ → parts by `o` / `g` name (faces fan-triangulated, negative indices ok)."""
    verts: list[tuple[float, float, float]] = []
    parts: dict[str, list[float]] = {}
    order: list[str] = []
    cur = name
    for line in text.splitlines():
        w = line.strip().split()
        if not w or w[0].startswith("#"):
            continue
        if w[0] == "v" and len(w) >= 4:
            try:
                verts.append((float(w[1]), float(w[2]), float(w[3])))
            except ValueError:
                raise ModelError("OBJ की 'v' line ख़राब है (bad vertex line)") from None
        elif w[0] in ("o", "g") and len(w) > 1:
            cur = " ".join(w[1:])[:80]
        elif w[0] == "f" and len(w) >= 4:
            idx = []
            for tok in w[1:]:
                try:
                    k = int(tok.split("/")[0])
                except ValueError:
                    raise ModelError("OBJ की 'f' line ख़राब है (bad face line)") from None
                k = k - 1 if k > 0 else len(verts) + k
                if not 0 <= k < len(verts):
                    raise ModelError("OBJ face किसी ग़ायब vertex को बताता है (face index out of range)")
                idx.append(k)
            if cur not in parts:
                parts[cur] = []
                order.append(cur)
            for j in range(1, len(idx) - 1):
                for k in (idx[0], idx[j], idx[j + 1]):
                    parts[cur].extend(verts[k])
    return [(n, parts[n]) for n in order if parts[n]]


def gltf_to_glb(doc: dict) -> bytes:
    """.gltf JSON whose buffers are embedded (data: URIs) → one GLB. External .bin / textures can't come along."""
    doc = copy.deepcopy(doc)
    bufs = doc.get("buffers") or []
    if not bufs:
        return pack_glb(doc, None)
    blobs = []
    for b in bufs:
        uri = str(b.get("uri") or "")
        m = re.match(r"^data:[^;,]*(;base64)?,(.*)$", uri, re.S)
        if not m:
            raise ModelError(f"'{uri[:60]}' बाहर की फ़ाइल है — Blender / FreeCAD से .glb (binary) export करें "
                             "(external buffers: export as .glb)")
        blobs.append(base64.b64decode(m.group(2)) if m.group(1) else m.group(2).encode("latin-1"))
    merged, offs = bytearray(), []
    for bl in blobs:
        offs.append(len(merged))
        merged += _pad(bl)
    for v in doc.get("bufferViews") or []:
        bi = v.get("buffer", 0)
        v["byteOffset"] = int(v.get("byteOffset", 0)) + offs[bi]
        v["buffer"] = 0
    for img in doc.get("images") or []:
        if str(img.get("uri") or "") and not str(img["uri"]).startswith("data:"):
            raise ModelError("texture बाहर की फ़ाइल है — .glb export करें (external textures: export as .glb)")
    doc["buffers"] = [{"byteLength": len(merged)}]
    return pack_glb(doc, bytes(merged))


def to_glb(data: bytes, filename: str, *, z_up: bool | None = None) -> bytes:
    """Upload → GLB bytes. .glb as is, .gltf with embedded buffers, .obj (parts from o/g), .stl. CAD (.step, .sldprt,
    .iges …) is refused with the free-tool steps (docs/product-3d.md)."""
    ext = Path(filename or "").suffix.lower()
    stem = Path(filename or "model").stem[:80] or "model"
    if len(data) > MAX_GLB:
        raise ModelError(f"फ़ाइल बहुत बड़ी (max {MAX_GLB // 1048576} MB)")
    if ext in (".step", ".stp", ".sldprt", ".sldasm", ".iges", ".igs", ".x_t", ".ipt", ".iam", ".dwg", ".f3d", ".3dm"):
        raise ModelError("CAD फ़ाइल सीधे नहीं चलती — FreeCAD (मुफ़्त) में खोलकर File → Export → glTF (.glb) करें; "
                         "तरीका docs/product-3d.md में (CAD files: export to .glb with FreeCAD / Blender first)")
    if data[:4] == b"glTF":
        read_gltf(data)
        return data
    if ext == ".gltf" or data.lstrip()[:1] == b"{":
        doc, _ = read_gltf(data)
        return gltf_to_glb(doc)
    if ext == ".stl":
        return meshes_to_glb(stl_parts(data, stem), name=stem, z_up=True if z_up is None else z_up)
    if ext == ".obj":
        return meshes_to_glb(obj_parts(data.decode("utf-8", "replace"), stem), name=stem, z_up=bool(z_up))
    raise ModelError(".glb, .gltf, .obj या .stl फ़ाइल चाहिए (upload a .glb, .gltf, .obj or .stl file)")


# ================================================================ camera shots
def suggest_shot(part_box: dict | None, model_box: dict | None) -> dict:
    """A camera move that suits a part, from its bounding box: big part → orbit, long + thin (girder, rail) → slide,
    flat and on top (trolley, roof) → top_down, small → push_in. → {type, duration, why}."""
    if not part_box or not model_box:
        return {"type": "orbit", "duration": 4.0, "why": "bbox नहीं — orbit"}
    s = sorted(part_box["size"], reverse=True)
    ratio = part_box["radius"] / max(model_box["radius"], 1e-9)
    py, my = part_box["center"][1], model_box["center"][1]
    flat = part_box["size"][1] < 0.25 * max(part_box["size"][0], part_box["size"][2], 1e-9)
    if ratio > 0.95:
        return {"type": "orbit", "duration": 4.5, "why": "पूरा model — चारों ओर घूमें"}
    if s[0] > 3.0 * max(s[1], 1e-9) and ratio > 0.25:
        return {"type": "slide", "duration": 4.5, "why": "लंबा और पतला (जैसे girder) — उसके साथ-साथ चलें"}
    if ratio > 0.7:
        return {"type": "orbit", "duration": 4.5, "why": "पूरे model जितना बड़ा हिस्सा — चारों ओर घूमें"}
    if flat and py > my + 0.15 * model_box["size"][1]:
        return {"type": "top_down", "duration": 4.0, "why": "चपटा और ऊपर — ऊपर से दिखाएँ"}
    return {"type": "push_in", "duration": 3.5, "why": "छोटा हिस्सा — पास जाएँ"}


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 2 * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 2 / 2


def camera_at(shot: dict, frame: dict, t: float, aspect: float = 9 / 16, fov_deg: float = 35.0) -> dict:
    """Camera {pos, target} for shot (focus, radius, extent, shot) at t∈[0,1] (eased). frame = whole model
    {center, radius}. The same maths as product3d.js / model3d player / Blender script."""
    e = ease(t)
    c = list(shot.get("focus") or frame.get("center") or [0, 0, 0])
    big = float(frame.get("radius") or 1.0)
    r = max(float(shot.get("radius") or big), 0.03 * big)
    kind = shot.get("shot") or "orbit"
    ext = list(shot.get("extent") or [r, r, r])
    if kind == "slide":
        r = max(sorted(ext)[1] / 2, max(ext) * 0.15, 0.03 * big)
    d = r / math.sin(math.radians(fov_deg) / 2) * 1.15
    if aspect < 1:
        d /= max(aspect, 0.45) ** 0.85
    fc = frame.get("center") or c
    dx, dz = c[0] - fc[0], c[2] - fc[2]
    az0 = math.atan2(dx, dz) if math.hypot(dx, dz) > 0.1 * big else 0.6
    tgt = list(c)
    if kind == "orbit":
        az, el, dist = az0 - 0.5 + 1.0 * e, 0.35, d
    elif kind == "push_in":
        az, el, dist = az0, 0.25, d * (1.9 - 0.9 * e)
    elif kind == "top_down":
        az, el, dist = az0 + 0.3 * e, 0.9 + 0.45 * e, d * 1.1
    elif kind == "slide":
        axis = [1.0, 0.0, 0.0] if ext[0] >= ext[2] else [0.0, 0.0, 1.0]
        span = max(ext) * 0.8 * (e - 0.5)
        tgt = [c[i] + axis[i] * span for i in range(3)]
        az, el, dist = (0.0 if axis[0] else math.pi / 2) + 0.35, 0.3, d * 0.9
    else:
        az, el, dist = az0, 0.3, d
    pos = [tgt[0] + dist * math.cos(el) * math.sin(az), tgt[1] + dist * math.sin(el),
           tgt[2] + dist * math.cos(el) * math.cos(az)]
    return {"pos": [round(x, 5) for x in pos], "target": [round(x, 5) for x in tgt]}


# ================================================================ product rig
def _num_list(v: Any, n: int) -> list[float] | None:
    if isinstance(v, list) and len(v) == n and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                                                    and math.isfinite(x) for x in v):
        return [float(x) for x in v]
    return None


def _file_ref(v: Any) -> dict | None:
    """Snapshot reference {id, path} (library image)."""
    if isinstance(v, dict) and isinstance(v.get("id"), str) and v["id"]:
        out = {"id": v["id"][:64]}
        if isinstance(v.get("path"), str) and ".." not in v["path"].replace("\\", "/").split("/"):
            out["path"] = v["path"]
        if isinstance(v.get("url"), str):
            out["url"] = v["url"][:400]
        return out
    return None


def _shot_cfg(v: Any, box: dict | None, model_box: dict | None, errs: list[str], at: str) -> dict:
    v = v if isinstance(v, dict) else {}
    kind = v.get("type") or v.get("shot")
    sug = suggest_shot(box, model_box)
    if kind in (None, "", "auto"):
        kind = sug["type"]
    if kind not in SHOTS:
        errs.append(f"{at}.shot: '{kind}' नहीं चलेगा; {', '.join(SHOTS)} (unknown shot)")
        kind = sug["type"]
    dur = v.get("duration")
    if dur is None:
        dur = sug["duration"]
    if isinstance(dur, bool) or not isinstance(dur, (int, float)) or not 0.5 <= dur <= scenejson.MAX_SCENE:
        errs.append(f"{at}.shot.duration: 0.5–{scenejson.MAX_SCENE:g} सेकंड (seconds 0.5–30)")
        dur = sug["duration"]
    return {"type": kind, "duration": round(float(dur), 2), "auto": v.get("type") in (None, "", "auto")}


def validate_rig(raw: Any, info: dict | None = None) -> tuple[list[str], dict]:
    """Product rig JSON from the parts editor → (errors, normalized rig). With `info` (glb_info of the model) every
    part's node must exist, and the bbox / shot suggestion come from the model itself.

    rig = {version, name, model_id, asset, size, background, lighting,
           overview: {shot, snapshot?, anchor2d?},
           parts: [{node, node_name, name, description, anchor[3], shot{type, duration}, snapshot{id, path}?,
                    anchor2d[2]?, focus[3], extent[3], radius}]}"""
    errs: list[str] = []
    if not isinstance(raw, dict):
        return ["rig: JSON object चाहिए (must be an object)"], {}
    by_index = {n["index"]: n for n in (info or {}).get("nodes") or []}
    by_name = {n["name"]: n for n in (info or {}).get("nodes") or []}
    model_box = (info or {}).get("bbox") or (raw.get("frame") and {"center": raw["frame"].get("center"),
                                                                   "radius": raw["frame"].get("radius"),
                                                                   "size": [raw["frame"].get("radius", 1) * 2] * 3})
    name = str(raw.get("name") or "").strip()[:120]
    if not name:
        errs.append("name: rig / product का नाम लिखें (name is required)")
    size = raw.get("size") or "9:16"
    if size not in ("9:16", "16:9"):
        errs.append("size: 9:16 या 16:9 (size must be 9:16 or 16:9)")
        size = "9:16"
    bgd = raw.get("background") or "studio_dark"
    if bgd not in scenejson.BACKDROPS and not (isinstance(bgd, str) and scenejson._HEX.match(bgd)):
        errs.append(f"background: {', '.join(scenejson.BACKDROPS)} या #RRGGBB")
        bgd = "studio_dark"
    light = raw.get("lighting") or "studio"
    if light not in scenejson.LIGHTINGS:
        errs.append(f"lighting: {', '.join(scenejson.LIGHTINGS)}")
        light = "studio"
    parts_in = raw.get("parts")
    if not isinstance(parts_in, list):
        errs.append("parts: list चाहिए (parts must be a list)")
        parts_in = []
    if len(parts_in) > MAX_PARTS:
        errs.append(f"parts: ज़्यादा से ज़्यादा {MAX_PARTS} हिस्से (at most {MAX_PARTS} parts)")
        parts_in = parts_in[:MAX_PARTS]
    parts, names = [], set()
    for k, p in enumerate(parts_in):
        at = f"parts[{k}]"
        if not isinstance(p, dict):
            errs.append(f"{at}: object चाहिए")
            continue
        pname = str(p.get("name") or "").strip()[:60]
        if not pname:
            errs.append(f"{at}.name: हिस्से का नाम लिखें, जैसे «End Carriage» (part name is required)")
        elif pname.lower() in names:
            errs.append(f"{at}.name: «{pname}» दो बार है (duplicate part name)")
        names.add(pname.lower())
        node = p.get("node")
        nd = None
        if info is not None:
            nd = by_index.get(node) if isinstance(node, int) and not isinstance(node, bool) else None
            if nd is None and isinstance(p.get("node_name"), str):
                nd = by_name.get(p["node_name"])
            if nd is None:
                errs.append(f"{at}.node: model में यह node नहीं ({node!r}) (node not found in the model)")
        elif node is not None and (isinstance(node, bool) or not isinstance(node, int) or node < 0):
            errs.append(f"{at}.node: node का नंबर (index) चाहिए")
        box = (nd or {}).get("bbox")
        anchor = _num_list(p.get("anchor"), 3)
        if p.get("anchor") is not None and anchor is None:
            errs.append(f"{at}.anchor: [x, y, z] तीन संख्याएँ (anchor must be [x, y, z])")
        a2 = _num_list(p.get("anchor2d"), 2)
        if a2 is not None and not all(0 <= x <= 1 for x in a2):
            errs.append(f"{at}.anchor2d: 0–1 के बीच (screen fraction)")
            a2 = None
        desc = str(p.get("description") or "").strip()[:400]
        focus = (box or {}).get("center") or _num_list(p.get("focus"), 3) or anchor
        extent = (box or {}).get("size") or _num_list(p.get("extent"), 3)
        radius = (box or {}).get("radius") or (p.get("radius") if isinstance(p.get("radius"), (int, float)) else None)
        bx = box or ({"center": focus, "size": extent, "radius": radius} if focus and extent and radius else None)
        part = {"node": (nd or {}).get("index", node if isinstance(node, int) else None),
                "node_name": (nd or {}).get("name") or (str(p.get("node_name"))[:120] if p.get("node_name") else None),
                "name": pname, "description": desc, "anchor": anchor or focus,
                "shot": _shot_cfg(p.get("shot"), bx, model_box, errs, at),
                "focus": focus, "extent": extent, "radius": radius}
        snap = _file_ref(p.get("snapshot"))
        if snap:
            part["snapshot"] = snap
        if a2 is not None:
            part["anchor2d"] = [round(x, 4) for x in a2]
        if p.get("side") in scenejson.CALLOUT_SIDES:
            part["side"] = p["side"]
        parts.append(part)
    ov_in = raw.get("overview") if isinstance(raw.get("overview"), dict) else {}
    overview = {"shot": _shot_cfg(ov_in.get("shot") or {"type": "orbit", "duration": 4.0}, model_box, model_box, errs, "overview")}
    snap = _file_ref(ov_in.get("snapshot"))
    if snap:
        overview["snapshot"] = snap
    frame = None
    if model_box and model_box.get("center") and model_box.get("radius"):
        frame = {"center": list(model_box["center"]), "radius": float(model_box["radius"])}
    rig = {"version": RIG_VERSION, "name": name, "model_id": str(raw.get("model_id") or "")[:64] or None,
           "asset": raw.get("asset") if isinstance(raw.get("asset"), str) else None, "size": size,
           "background": bgd, "lighting": light, "frame": frame, "overview": overview, "parts": parts}
    if raw.get("id"):
        rig["id"] = str(raw["id"])[:64]
    return errs, rig


def rig_files(rig: dict) -> list[dict]:
    """Every library file a rig points at (snapshots) → [{id, path, part}]."""
    out = []
    if (rig.get("overview") or {}).get("snapshot"):
        out.append({**rig["overview"]["snapshot"], "part": "overview"})
    for p in rig.get("parts") or []:
        if p.get("snapshot"):
            out.append({**p["snapshot"], "part": p["name"]})
    return out


def part_shot(part: dict, rig: dict, label: str | None = None) -> dict:
    """One rig part → one scene JSON shot (callout anchored on the part)."""
    sh = {"part": part["name"], "shot": part["shot"]["type"], "duration": part["shot"]["duration"]}
    for k in ("focus", "extent", "radius"):
        if part.get(k) is not None:
            sh[k] = part[k]
    co: dict = {"text": (label or part["name"]).strip()[:60]}
    if part.get("anchor"):
        co["anchor"] = part["anchor"]
    if part.get("anchor2d"):
        co["anchor2d"] = part["anchor2d"]
    if part.get("side"):
        co["side"] = part["side"]
    sh["callout"] = co
    if (part.get("snapshot") or {}).get("path"):
        sh["image"] = part["snapshot"]["path"]
    return sh


def overview_shot(rig: dict) -> dict:
    ov = rig.get("overview") or {}
    fr = rig.get("frame") or {}
    sh = {"part": rig.get("name") or "overview", "shot": (ov.get("shot") or {}).get("type", "orbit"),
          "duration": (ov.get("shot") or {}).get("duration", 4.0)}
    if fr:
        sh["focus"], sh["radius"] = fr["center"], fr["radius"]
    if (ov.get("snapshot") or {}).get("path"):
        sh["image"] = ov["snapshot"]["path"]
    return sh


def model3d_scene(rig: dict, shots: list[dict], **extra: Any) -> dict:
    sc = {"type": "model3d", "asset": rig.get("asset") or "", "shots": shots, "background": rig.get("background") or "studio_dark",
          "lighting": rig.get("lighting") or "studio"}
    if rig.get("frame"):
        sc["frame"] = rig["frame"]
    sc.update(extra)
    return sc


# ================================================================ pattern pipeline
_PART_ROLE = re.compile(r"^parts?(_\d+)?(_visual)?$|^part_\d+(_visual)?$")


def uses_model3d(pattern: dict) -> bool:
    return any(isinstance(s, dict) and s.get("scene_type") == "model3d" for s in pattern.get("structure") or [])


def prepare_pattern(pattern: dict, rig: dict | None) -> dict:
    """The pattern's structure, ready for this rig (copy):
    • model3d slots: hook / reveal / overview roles → the whole model; a `parts` slot → one model3d slot per rig
      part; `part_N` slots → the next part (extra slots dropped, a short rig fills what it has)
    • a pattern without model3d (built-in product_explainer) + a rig: `product_reveal` → model3d overview, the run
      of part_N / part_N_visual slots → one model3d slot per rig part
    • no rig: model3d slots become callout (hook: title_card) so the video still renders
    The parts list + how to write model3d scenes go into prompt_hints for the LLM."""
    p = copy.deepcopy(pattern)
    rows = [r for r in p.get("structure") or [] if isinstance(r, dict)]
    parts = list((rig or {}).get("parts") or [])
    if not rig or not parts and not uses_model3d(p):
        if not rig:
            for r in rows:
                if r.get("scene_type") == "model3d":
                    r["scene_type"] = "title_card" if r.get("role") in OVERVIEW_ROLES else "callout"
        p["structure"] = rows
        return p
    out: list[dict] = []
    used = 0
    if uses_model3d(p):
        for r in rows:
            if r.get("scene_type") != "model3d":
                out.append(r)
                continue
            role = str(r.get("role") or "")
            if role in OVERVIEW_ROLES:
                out.append({**r, "role": role})
            elif role in ("parts", "part") or role.startswith("parts"):
                for part in parts[used:]:
                    used += 1
                    out.append({**r, "role": f"part_{used}"})
            elif used < len(parts):
                used += 1
                out.append({**r, "role": f"part_{used}"})
    else:
        placed = False
        for r in rows:
            role = str(r.get("role") or "")
            if role in ("product_reveal", "reveal", "overview"):
                out.append({**r, "scene_type": "model3d"})
            elif _PART_ROLE.match(role):
                if not placed:
                    placed = True
                    hint = r.get("duration_hint") or 4.0
                    for k, part in enumerate(parts):
                        out.append({"role": f"part_{k + 1}", "scene_type": "model3d", "max_words": max(8, int(r.get("max_words") or 14)),
                                    "duration_hint": max(float(hint), float(part["shot"]["duration"]))})
                    used = len(parts)
            else:
                out.append(r)
    p["structure"] = out
    lines = [f"part_{k + 1} = «{part['name']}»" + (f": {part['description']}" if part.get("description") else "")
             for k, part in enumerate(parts[:used])]
    hint = ("3D MODEL SCENES: scenes of type \"model3d\" show the product's 3D model «" + str(rig.get("name") or "")
            + "» with a moving camera. For each model3d scene write only: \"type\": \"model3d\", \"text\" (short "
              "caption = the key words of what is said, shown at the bottom), \"say\" (the voice-over for that part: "
              "what it is and what it does, in plain words) and \"callout\" (the part's label on screen, 1–4 words, "
              "may be English UPPERCASE like \"END CARRIAGE\"). Do NOT write asset, shots, image, background or "
              "lighting — the app fills them. A role hook / reveal model3d scene shows the whole product. "
              "Parts in order (one model3d scene each):\n" + "\n".join(lines))
    p["prompt_hints"] = (str(p.get("prompt_hints") or "").strip() + "\n\n" + hint).strip()
    return p


def slot_targets(pattern: dict) -> list[Any]:
    """Per structure slot: None (not model3d), 'overview' or the rig part index — prepare_pattern's numbering."""
    out: list[Any] = []
    for r in pattern.get("structure") or []:
        if not isinstance(r, dict) or r.get("scene_type") != "model3d":
            out.append(None)
            continue
        m = re.match(r"^part_(\d+)$", str(r.get("role") or ""))
        out.append(int(m.group(1)) - 1 if m else "overview")
    return out


def fill_scenes(doc: dict, pattern: dict, rig: dict | None, narration: list[str] | None = None) -> dict:
    """LLM / heuristic scene JSON + rig → model3d scenes with asset, shots, callout (LLM's `callout` label or the
    part name), snapshot images, background, lighting. Scenes of other slots are left alone."""
    d = copy.deepcopy(doc)
    if not rig:
        for sc in d.get("scenes") or []:
            if isinstance(sc, dict):
                sc.pop("callout", None)
        return d
    targets = slot_targets(pattern)
    parts = rig.get("parts") or []
    for i, sc in enumerate(d.get("scenes") or []):
        if not isinstance(sc, dict):
            continue
        label = sc.pop("callout", None)
        if isinstance(label, dict):
            label = label.get("text")
        tgt = targets[i] if i < len(targets) else None
        if tgt is None:
            if sc.get("type") == "model3d":                  # LLM picked model3d for a plain slot: overview
                tgt = "overview"
            else:
                continue
        for k in ("asset", "shots", "background", "lighting", "frame", "image", "video", "chart", "button"):
            sc.pop(k, None)
        if tgt == "overview":
            shots = [overview_shot(rig)]
        else:
            part = parts[tgt] if tgt < len(parts) else None
            if part is None:
                shots = [overview_shot(rig)]
            else:
                shots = [part_shot(part, rig, label if isinstance(label, str) and label.strip() else None)]
                if not str(sc.get("text") or "").strip():
                    sc["text"] = part["name"]
        d["scenes"][i] = {**{k: v for k, v in sc.items() if k != "type"}, **model3d_scene(rig, shots)}
        d["scenes"][i]["type"] = "model3d"
        if narration is not None and i < len(narration) and not narration[i].strip() and tgt != "overview" and tgt < len(parts):
            narration[i] = parts[tgt].get("description") or parts[tgt]["name"]
    return d


def heuristic_narration(pattern: dict, rig: dict | None, narration: list[str]) -> list[str]:
    """No AI: a part scene says the part's name + its description (what the owner typed in the parts editor)."""
    if not rig:
        return narration
    out = list(narration)
    parts = rig.get("parts") or []
    for i, tgt in enumerate(slot_targets(pattern)):
        if isinstance(tgt, int) and tgt < len(parts) and i < len(out):
            p = parts[tgt]
            out[i] = (f"{p['name']} — {p['description']}" if p.get("description") else p["name"])[:300]
    return out


def localize(doc: dict, mapping: dict[str, str]) -> dict:
    """Swap shared paths (asset, shot images) for this worker's local copies."""
    d = copy.deepcopy(doc)
    for sc in d.get("scenes") or []:
        if not isinstance(sc, dict) or sc.get("type") != "model3d":
            continue
        if sc.get("asset") in mapping:
            sc["asset"] = mapping[sc["asset"]]
        for sh in sc.get("shots") or []:
            if isinstance(sh, dict) and sh.get("image") in mapping:
                sh["image"] = mapping[sh["image"]]
    return d


# ================================================================ FFmpeg fallback (snapshots)
def image_size(path: str | Path) -> tuple[int, int] | None:
    """PNG / JPEG / WebP pixel size from the file header (stdlib)."""
    try:
        with open(path, "rb") as f:
            head = f.read(64 * 1024)
    except OSError:
        return None
    if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
        return struct.unpack(">II", head[16:24])
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        if head[12:16] == b"VP8X":
            return 1 + int.from_bytes(head[24:27], "little"), 1 + int.from_bytes(head[27:30], "little")
        if head[12:16] == b"VP8 ":
            w, h = struct.unpack("<HH", head[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if head[12:16] == b"VP8L":
            b = int.from_bytes(head[21:25], "little")
            return (b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1
    if head[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(head):
            if head[i] != 0xFF:
                i += 1
                continue
            m = head[i + 1]
            if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", head[i + 5:i + 9])
                return w, h
            i += 2 + struct.unpack(">H", head[i + 2:i + 4])[0]
    return None


def cover_point(ax: float, ay: float, img: tuple[int, int] | None, w: int, h: int) -> tuple[float, float]:
    """A point (fractions of the snapshot) → fractions of the frame after scale-to-cover + centre crop."""
    if not img or not img[0] or not img[1]:
        return ax, ay
    iw, ih = img
    s = max(w / iw, h / ih)
    ox, oy = (iw * s - w) / 2, (ih * s - h) / 2
    return (max(0.0, min(1.0, (ax * iw * s - ox) / w)), max(0.0, min(1.0, (ay * ih * s - oy) / h)))


def callout_geometry(cx: float, cy: float, w: int, h: int, side: str = "auto") -> dict:
    """Leader line + label placement (pixels) for an anchor at (cx, cy) frame fractions: a short vertical leg when
    the anchor sits in the caption zone, then a horizontal line to the side with more room, label at its end."""
    ax, ay = cx * w, cy * h
    if side not in ("left", "right"):
        side = "right" if cx < 0.55 else "left"
    ly = max(0.10 * h, min(0.66 * h, ay))
    length = (0.15 if w < h else 0.10) * w
    ex = ax + length if side == "right" else ax - length
    ex = max(0.05 * w, min(0.95 * w, ex))
    return {"ax": round(ax), "ay": round(ay), "ly": round(ly), "ex": round(ex), "side": side,
            "label_x": round((ex + 0.012 * w) / w, 4) if side == "right" else round((ex - 0.012 * w) / w, 4),
            "label_y": round(ly / h, 4), "align": "left" if side == "right" else "right",
            "thick": max(3, round(min(w, h) * 0.004)), "dot": max(10, round(min(w, h) * 0.014))}


def expand_for_ffmpeg(doc: dict, size_of: Callable[[str], tuple[int, int] | None] | None = None) -> dict:
    """Normalized doc → every model3d scene becomes one kinetic_text scene per shot over its snapshot PNG
    (`bg.image`) with an `_m3d` block the FFmpeg engine reads: zoom from→to around the anchor, callout geometry
    and label. Word-timed captions are split over the shots. Shots without a snapshot get the backdrop colours and
    the part's name as the label."""
    d = copy.deepcopy(doc)
    w, h = d["video"]["w"], d["video"]["h"]
    out = []
    for sc in d["scenes"]:
        if sc.get("type") != "model3d":
            out.append(sc)
            continue
        if not sc.get("shots") or "at" not in sc["shots"][0]:
            scenejson.fit_shots(sc)
        words = sc.get("words") or []
        bgd = sc.get("background") or "studio_dark"
        grad = BACKDROP_COLORS.get(bgd) or (bgd, bgd)
        for k, sh in enumerate(sc["shots"]):
            s0, dur = float(sh["at"]), float(sh["duration"])
            s1 = s0 + dur
            last = k == len(sc["shots"]) - 1
            ws = []
            for x in words:
                if s0 - 1e-6 <= x["t"] < s1 or (last and x["t"] >= s1):
                    y = dict(x)
                    y["t"] = round(max(0.0, x["t"] - s0), 3)
                    y["d"] = round(max(0.05, min(x.get("d", 0.3), dur - y["t"])), 3)
                    ws.append(y)
            co = sh.get("callout") or {}
            img = sh.get("image")
            kind = sh.get("shot") or "orbit"
            z0, z1 = FALLBACK_ZOOM.get(kind, (1.03, 1.1))
            m3d: dict = {"zoom": [z0, z1], "center": [0.5, 0.5], "pan": "none", "part": sh.get("part")}
            label = str(co.get("text") or "").strip()
            if img:
                if co.get("anchor2d"):
                    size = size_of(img) if size_of else None
                    cx, cy = cover_point(co["anchor2d"][0], co["anchor2d"][1], size, w, h)
                    m3d["center"] = [round(cx, 4), round(cy, 4)]
                    if label:
                        m3d["callout"] = {"text": label.upper() if label.isascii() else label,
                                          **callout_geometry(cx, cy, w, h, co.get("side") or "auto")}
                else:
                    m3d["pan"] = {"slide": "right", "orbit": "left"}.get(kind, "none")
                    if label:
                        m3d["label"] = label.upper() if label.isascii() else label
                bg = {"image": img, "dim": 0.0}
            else:
                m3d["zoom"] = [1.0, 1.0]
                m3d["label"] = (label or str(sh.get("part") or "")).upper() if (label or str(sh.get("part") or "")).isascii() \
                    else (label or str(sh.get("part") or ""))
                bg = {"gradient": [grad[0], grad[1]], "color": grad[1], "dim": 0.0}
            new = {"id": f"{sc['id']}_{k + 1}", "type": "kinetic_text", "duration": round(dur, 3),
                   "at": round(sc["at"] + s0, 3), "transition": sc.get("transition", "cut") if k == 0 else "cut",
                   "style": copy.deepcopy(sc["style"]), "bg": bg, "words": ws, "_m3d": m3d}
            if ws:
                new["text"] = " ".join(x["w"] for x in ws)
            out.append(new)
    d["scenes"] = out
    return d


def lerp_expr(keys: list[tuple[float, float]], var: str = "t") -> str:
    """Piecewise-linear FFmpeg expression through [(time, value)] (held before the first / after the last). Put it
    in single quotes inside a filter graph (it has commas)."""
    keys = sorted(keys)
    if not keys:
        return "0"
    expr = f"{keys[-1][1]:.2f}"
    for (t0, v0), (t1, v1) in reversed(list(itertools.pairwise(keys))):
        span = max(1e-3, t1 - t0)
        expr = f"if(lt({var},{t1:.3f}),{v0:.2f}+({v1 - v0:.2f})*({var}-{t0:.3f})/{span:.3f},{expr})"
    return f"if(lt({var},{keys[0][0]:.3f}),{keys[0][1]:.2f},{expr})"


def status() -> dict:
    """Which model3d renderers this server has (for the parts editor / admin guide)."""
    import os

    from . import blender3d
    from .renderers.base import env_bool
    return {"sidecar_3d": env_bool("MODEL3D_SIDECAR"), "sidecar_url": bool(os.getenv("RENDER_SERVICE_URL")),
            "blender": blender3d.ready(), "blender_bin": blender3d.blender_bin(), "ffmpeg_snapshots": True,
            "mode": "blender" if blender3d.ready() else "sidecar" if env_bool("MODEL3D_SIDECAR") else "snapshots"}
