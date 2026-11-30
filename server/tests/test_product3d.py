"""3D product explainer (engine/product3d.py, engine/blender3d.py, api/product3d_api.py): GLB node names + world
bboxes from a GLB built here byte by byte, OBJ / STL / embedded .gltf → GLB, shot suggestions + camera maths,
product rig validation, scene JSON `model3d` validation / normalization, the FFmpeg snapshot fallback (real mp4,
callout dot checked in a frame), the Blender overlay encode (fake Blender), the pattern pipeline filling shots from
a rig with a fake LLM, and the API (import → nodes → rig → snapshot → pattern run payload).

    python3 -m pytest -q tests/test_product3d.py
"""
from __future__ import annotations

import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-p3d-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"),
                   "ADMIN_PASSWORD": "test-pass-123", "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789",
                   "WEB_DIST": str(Path(TMP) / "nope"), "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij",
                   "SCENE_X264_PRESET": "ultrafast"})
for k in ("MODEL3D_SIDECAR", "BLENDER_BIN", "RENDER_SERVICE_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vividora.engine import blender3d, product3d, scenejson  # noqa: E402
from vividora.engine import pattern_pipeline as pp  # noqa: E402

HAVE_FFMPEG = bool(shutil.which("ffmpeg"))
PRESETS = Path(__file__).resolve().parent.parent / "presets" / "patterns"


# ---------------------------------------------------------------- a tiny GLB, by hand
def cube_glb() -> bytes:
    """Root «Crane» (translation y=1) → «Bridge Girder» (unit cube scaled x8) and «End Carriage» (cube at x=4).
    One shared cube mesh; POSITION accessor with min/max as the spec requires."""
    pos = []
    for x, y, z in [(-.5, -.5, -.5), (.5, -.5, -.5), (.5, .5, -.5)]:
        pos += [x, y, z]
    pos += [-.5, .5, .5]          # 4 vertices: min -.5, max .5 on every axis
    binc = struct.pack("<12f", *pos)
    doc = {"asset": {"version": "2.0", "generator": "test"}, "scene": 0, "scenes": [{"nodes": [0]}],
           "nodes": [{"name": "Crane", "translation": [0, 1, 0], "children": [1, 2]},
                     {"name": "Bridge Girder", "mesh": 0, "scale": [8, 1, 1]},
                     {"name": "End Carriage", "mesh": 0, "translation": [4, 0, 0]}],
           "meshes": [{"name": "cube", "primitives": [{"attributes": {"POSITION": 0}}]}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": 4, "type": "VEC3",
                          "min": [-.5, -.5, -.5], "max": [.5, .5, .5]}],
           "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(binc)}],
           "buffers": [{"byteLength": len(binc)}]}
    js = json.dumps(doc).encode()
    js += b" " * (-len(js) % 4)
    body = struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(binc), 0x004E4942) + binc
    return struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body


def _png(path: Path, color: str = "0x334455", size: str = "1080x1920") -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s={size}", "-vf",
                    "drawbox=x=300:y=700:w=480:h=300:color=0xd8a020:t=fill", "-frames:v", "1", str(path)], check=True)
    return path


# ---------------------------------------------------------------- GLB reading / conversion
def test_glb_nodes_and_world_bboxes() -> None:
    info = product3d.glb_info(cube_glb())
    names = [n["name"] for n in info["nodes"]]
    assert names == ["Crane", "Bridge Girder", "End Carriage"], names
    by = {n["name"]: n for n in info["nodes"]}
    assert by["Bridge Girder"]["parent"] == 0 and by["Crane"]["parent"] is None and by["End Carriage"]["depth"] == 1
    assert by["Bridge Girder"]["mesh_name"] == "cube" and by["Crane"]["mesh"] is None
    g = by["Bridge Girder"]["bbox"]
    assert g["min"] == [-4.0, 0.5, -0.5] and g["max"] == [4.0, 1.5, 0.5], g            # scale x8, parent y+1
    ec = by["End Carriage"]["bbox"]
    assert ec["center"] == [4.0, 1.0, 0.0] and ec["size"] == [1.0, 1.0, 1.0], ec
    assert by["Crane"]["bbox"]["max"][0] == 4.5 and info["bbox"]["min"][0] == -4.0       # parent = union of children
    assert info["counts"] == {"nodes": 3, "meshes": 1, "materials": 0, "animations": 0}
    for bad in (b"glTF\x01\x00\x00\x00\x14\x00\x00\x00" + b"\x00" * 8, b"not a model", b'{"x": 1}'):
        try:
            product3d.glb_info(bad)
            raise AssertionError("bad file accepted")
        except product3d.ModelError:
            pass
    print("PASS GLB: node names, parents, world bboxes (TRS + hierarchy), bad files refused")


def test_obj_stl_gltf_to_glb() -> None:
    obj = "# crane\nv 0 0 0\nv 10 0 0\nv 10 1 0\nv 0 1 0\nv 0 0 2\no Bridge Girder\nf 1 2 3 4\ng Hoist\nf 1/1 2/2 5/5\n"
    glb = product3d.to_glb(obj.encode(), "crane.obj")
    info = product3d.glb_info(glb)
    assert [n["name"] for n in info["nodes"]] == ["crane", "Bridge Girder", "Hoist"]
    assert info["nodes"][1]["bbox"]["size"] == [10.0, 1.0, 0.0]
    tri = struct.pack("<12f", 0, 1, 0, 0, 0, 0, 5, 0, 0, 0, 0, 3) + b"\x00\x00"      # standing up in Z (CAD)
    stl = b"\x00" * 80 + struct.pack("<I", 1) + tri
    info = product3d.glb_info(product3d.to_glb(stl, "hook.stl"))           # Z-up CAD → Y-up
    hook = info["nodes"][0]
    assert hook["name"] == "hook" and abs(hook["bbox"]["size"][1] - 3.0) < 1e-4 and abs(hook["bbox"]["size"][2]) < 1e-4, hook
    ascii_stl = "solid gumti\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 1 0 0\nvertex 0 1 0\nendloop\nendfacet\nendsolid gumti\n"
    assert product3d.glb_info(product3d.to_glb(ascii_stl.encode(), "g.stl", z_up=False))["nodes"][1]["name"] == "gumti"
    import base64
    binc = cube_glb()
    doc, b = product3d.read_gltf(binc)
    doc["buffers"] = [{"byteLength": len(b), "uri": "data:application/octet-stream;base64," + base64.b64encode(b).decode()}]
    info = product3d.glb_info(product3d.to_glb(json.dumps(doc).encode(), "crane.gltf"))
    assert info["nodes"][2]["bbox"]["center"] == [4.0, 1.0, 0.0]
    doc["buffers"] = [{"byteLength": 48, "uri": "crane.bin"}]
    for data, name, needle in ((json.dumps(doc).encode(), "c.gltf", ".glb"), (b"ISO-10303-21;", "crane.step", "FreeCAD"),
                               (b"xx", "a.fbx", ".glb")):
        try:
            product3d.to_glb(data, name)
            raise AssertionError(name)
        except product3d.ModelError as e:
            assert needle in str(e), e
    print("PASS OBJ (o/g parts) / STL (binary + ASCII, Z-up) / embedded .gltf → GLB; CAD + external buffers refused with steps")


def test_shot_suggestion_and_camera() -> None:
    info = product3d.glb_info(cube_glb())
    by = {n["name"]: n for n in info["nodes"]}
    assert product3d.suggest_shot(by["Bridge Girder"]["bbox"], info["bbox"])["type"] in ("slide", "orbit")
    assert product3d.suggest_shot(by["Crane"]["bbox"], info["bbox"])["type"] == "orbit"
    assert product3d.suggest_shot(by["End Carriage"]["bbox"], info["bbox"])["type"] == "push_in"
    big = {"center": [0, 0, 0], "size": [10, 10, 10], "radius": 8.66}
    roof = {"center": [0, 4.8, 0], "size": [4, 0.2, 4], "radius": 2.83}
    assert product3d.suggest_shot(roof, big)["type"] == "top_down"
    rail = {"center": [0, 0, 0], "size": [9, .4, .4], "radius": 4.5}
    assert product3d.suggest_shot(rail, big)["type"] == "slide"
    frame = {"center": [0, 1, 0], "radius": 4.6}
    shot = {"shot": "push_in", "focus": [4, 1, 0], "radius": 0.87}
    d = [math.dist(product3d.camera_at(shot, frame, t)["pos"], shot["focus"]) for t in (0, 0.5, 1)]
    assert d[0] > d[1] > d[2] > 0, d
    sl = {"shot": "slide", "focus": [0, 1, 0], "radius": 4, "extent": [8, 1, 1]}
    a, b = product3d.camera_at(sl, frame, 0)["target"], product3d.camera_at(sl, frame, 1)["target"]
    assert a[0] < -2 and b[0] > 2 and a[1] == b[1] == 1, (a, b)
    td = {"shot": "top_down", "focus": [0, 1, 0], "radius": 1}
    assert product3d.camera_at(td, frame, 1)["pos"][1] > product3d.camera_at(td, frame, 0)["pos"][1]
    print("PASS shot suggestion (orbit / slide / top_down / push_in) and camera paths")


# ---------------------------------------------------------------- rig
def rig_raw() -> dict:
    return {"name": "Double Girder EOT Crane", "size": "9:16", "background": "industrial",
            "overview": {"shot": {"type": "orbit", "duration": 4}},
            "parts": [{"node": 1, "name": "Bridge Girders", "description": "दो मज़बूत girder पूरा भार उठाते हैं",
                       "anchor": [0, 1.5, 0], "shot": {"type": "auto"}},
                      {"node_name": "End Carriage", "name": "End Carriage", "description": "पहिए जो rail पर चलते हैं",
                       "anchor": [4, 1.2, 0], "shot": {"type": "push_in", "duration": 3}, "anchor2d": [0.4, 0.45],
                       "snapshot": {"id": "img1", "path": "ws_x/library/image/ec.png"}}]}


def test_rig_validation() -> None:
    info = product3d.glb_info(cube_glb())
    errs, rig = product3d.validate_rig(rig_raw(), info)
    assert not errs, errs
    p0, p1 = rig["parts"]
    assert p0["node"] == 1 and p0["node_name"] == "Bridge Girder" and p0["shot"]["auto"] and p0["shot"]["type"] in product3d.SHOTS
    assert p1["node"] == 2 and p1["shot"] == {"type": "push_in", "duration": 3.0, "auto": False}
    assert p1["focus"] == [4.0, 1.0, 0.0] and p1["radius"] > 0 and p1["snapshot"]["path"].endswith("ec.png")
    assert rig["frame"]["radius"] > 4 and rig["background"] == "industrial" and rig["version"] == 1
    assert product3d.rig_files(rig) == [{"id": "img1", "path": "ws_x/library/image/ec.png", "part": "End Carriage"}]
    bad = rig_raw()
    bad["name"] = ""
    bad["parts"][0].update(node=9)
    bad["parts"][1].update(name="bridge girders", shot={"type": "spin"}, anchor=[1, 2], anchor2d=[2, 0])
    bad["background"] = "neon"
    errs, _ = product3d.validate_rig(bad, info)
    for needle in ("name:", "parts[0].node", "duplicate", "unknown shot", "anchor must", "anchor2d", "background"):
        assert any(needle in e for e in errs), (needle, errs)
    assert product3d.validate_rig("x")[0] and product3d.validate_rig({"name": "a", "parts": "x"})[0]
    errs, r2 = product3d.validate_rig({"name": "no model info", "parts": [{"name": "Hoist", "node": 3}]})
    assert not errs and r2["parts"][0]["shot"]["type"] == "orbit"
    print("PASS product rig: nodes by index / name, bbox focus, auto shot, snapshots, every error reported")


# ---------------------------------------------------------------- scene JSON model3d
def m3d_doc(img: str | None = None) -> dict:
    return {"version": 1, "video": {"size": "9:16"}, "scenes": [
        {"type": "model3d", "asset": "crane.glb", "text": "दो girder पूरा भार उठाते हैं", "lighting": "dramatic",
         "frame": {"center": [0, 1, 0], "radius": 4.6},
         "shots": [{"part": "Bridge Girders", "shot": "slide", "duration": 2, "focus": [0, 1, 0], "extent": [8, 1, 1],
                    "callout": {"text": "Bridge Girders", "anchor": [0, 1.5, 0], "anchor2d": [0.5, 0.42]},
                    **({"image": img} if img else {})},
                   {"part": "End Carriage", "shot": "push_in", "duration": 1, "callout": {"text": "End Carriage"}}]},
        {"type": "cta", "text": "Call करें", "duration": 1.2}]}


def test_scenejson_model3d() -> None:
    errors, warnings = scenejson.validate(m3d_doc("snap.png"))
    assert not errors and not warnings, (errors, warnings)
    n = scenejson.normalize(m3d_doc("snap.png"), voice_duration=None)
    sc = n["scenes"][0]
    assert sc["duration"] == 3.0 and sc["background"] == "studio_dark" and sc["lighting"] == "dramatic"
    assert [s["at"] for s in sc["shots"]] == [0.0, 2.0] and sum(s["duration"] for s in sc["shots"]) == sc["duration"]
    assert sc["words"] and sc["style"]["position"] == "bottom" and sc["shots"][1]["callout"]["side"] == "auto"
    assert set(scenejson.assets(n)) >= {"crane.glb", "snap.png"}
    again = scenejson.normalize(n)                                         # idempotent
    assert again["scenes"][0]["shots"] == sc["shots"] and again["video"]["duration"] == n["video"]["duration"]
    d = m3d_doc()
    d["scenes"][0]["duration"] = 6
    sc6 = scenejson.normalize(d)["scenes"][0]
    assert sc6["shots"][0]["duration"] == 4.0 and sc6["shots"][1]["duration"] == 2.0           # stretched 2:1
    bad = m3d_doc()
    s0 = bad["scenes"][0]
    s0.pop("asset")
    s0["shots"][0].update(shot="spin", callout={"anchor2d": [1.5, 0], "anchor": [1, 2]}, focus="x")
    s0["background"] = "neon"
    errors, _ = scenejson.validate(bad)
    for needle in ("scenes[0].asset", "shots[0].shot", "anchor2d[0]", "callout.anchor", "shots[0].focus", "background"):
        assert any(e.startswith(needle) or needle in e for e in errors), (needle, errors)
    errors, _ = scenejson.validate({"version": 1, "scenes": [{"type": "model3d", "asset": "a.glb", "shots": []}]})
    assert any("shots" in e for e in errors)
    print("PASS scene JSON model3d: validate, normalize (shots fill the scene, captions), idempotent, errors")


# ---------------------------------------------------------------- FFmpeg snapshot fallback
def test_ffmpeg_expand_geometry() -> None:
    n = scenejson.normalize(m3d_doc("snap.png"))
    ex = product3d.expand_for_ffmpeg(n, lambda ref: (540, 960))
    kinds = [s["type"] for s in ex["scenes"]]
    assert kinds == ["kinetic_text", "kinetic_text", "cta"], kinds
    a, b = ex["scenes"][:2]
    assert a["bg"]["image"] == "snap.png" and a["_m3d"]["center"] == [0.5, 0.42] and a["_m3d"]["callout"]["text"] == "BRIDGE GIRDERS"
    assert b["_m3d"]["label"] == "END CARRIAGE" and b["bg"]["gradient"] and a["at"] == 0 and b["at"] == 2.0
    assert sum(len(s["words"]) for s in (a, b)) == len(n["scenes"][0]["words"])         # captions split, none lost
    assert all(w["t"] < s["duration"] for s in (a, b) for w in s["words"])
    co = a["_m3d"]["callout"]
    assert co["ax"] == 540 and co["ay"] == round(0.42 * 1920) and co["side"] == "right" and co["ex"] > co["ax"]
    assert product3d.cover_point(0.5, 0.5, (1920, 1080), 1080, 1920) == (0.5, 0.5)
    x, _ = product3d.cover_point(0.75, 0.5, (1920, 1080), 1080, 1920)        # landscape snapshot in a 9:16 frame
    assert x > 0.9, x
    low = product3d.callout_geometry(0.8, 0.9, 1080, 1920)                    # anchor in the caption zone → label moves up
    assert low["side"] == "left" and low["ly"] < low["ay"] and low["align"] == "right"
    print("PASS FFmpeg fallback plan: one scene per shot, zoom around the anchor, leader line geometry, captions split")


def test_ffmpeg_fallback_render() -> None:
    if not HAVE_FFMPEG:
        print("SKIP ffmpeg not installed")
        return
    from vividora.engine import renderers
    work = Path(tempfile.mkdtemp(dir=TMP))
    snap = _png(work / "girder.png", size="540x960")
    out = work / "m3d.mp4"
    doc = m3d_doc(str(snap))
    doc["video"]["brand"] = {"colors": {"primary": "#00E5FF"}}
    r = renderers.render_scene(doc, out, user=None, engine="revideo")         # no sidecar 3D → snapshots + FFmpeg
    assert r["engine"] == "ffmpeg" and out.stat().st_size > 5000, r
    assert any("snapshots" in w for w in r["warnings"]), r["warnings"]
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                               capture_output=True, text=True).stdout)
    assert abs(dur - r["duration"]) < 0.3, (dur, r["duration"])
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1.2", "-i", str(out), "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    x, y = 540, round(0.42 * 1920)
    px = raw[(y * 1080 + x) * 3:(y * 1080 + x) * 3 + 3]
    assert px[1] > 170 and px[2] > 170 and px[0] < 90, tuple(px)              # the cyan callout dot on the part
    print(f"PASS FFmpeg fallback render: snapshot PNG → zoom + callout + captions → mp4 ({dur:.2f}s), dot at the anchor")


def test_blender_path_with_fake_blender() -> None:
    if not HAVE_FFMPEG:
        print("SKIP ffmpeg not installed")
        return
    n = scenejson.normalize(m3d_doc())
    sc = n["scenes"][0]
    spec = blender3d.job_spec(sc, "/x/crane.glb", "/tmp/o", w=1080, h=1920, fps=30)
    assert spec["shots"][0]["shot"] == "slide" and spec["shots"][1]["radius"] == 4.6 and spec["background"].startswith("#")
    os.environ["BLENDER_BIN"] = "/definitely/not/blender"
    assert not blender3d.ready() and product3d.status()["mode"] == "snapshots"
    os.environ.pop("BLENDER_BIN")
    assert "--python" in blender3d.command("/tmp/job.json") and blender3d.SCRIPT.is_file()

    def fake_blender(cmd, **kw):
        spec = json.loads(Path(cmd[-1]).read_text())
        od = Path(spec["out_dir"])
        frames = round(sum(s["duration"] for s in spec["shots"]) * spec["fps"])
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x202830:s=540x960:r={spec['fps']}",
                        "-frames:v", str(frames), "-start_number", "1", str(od / "f_%05d.png")], check=True)
        tracks, t0 = [], 0.0
        for s in spec["shots"]:
            tracks.append({"start": t0, "end": t0 + s["duration"], "label": s["label"],
                           "keys": [[t0, 200, 400], [t0 + s["duration"], 260, 420]] if s["anchor"] else []})
            t0 += s["duration"]
        (od / "anchors.json").write_text(json.dumps(tracks))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    work = Path(tempfile.mkdtemp(dir=TMP))
    glb = work / "crane.glb"
    glb.write_bytes(cube_glb())
    clips = blender3d.prerender({**n, "video": {**n["video"], "w": 540, "h": 960}}, work, glb_for=lambda a: glb, run=fake_blender)
    clip = Path(clips[sc["id"]])
    assert clip.stat().st_size > 1000
    swapped = blender3d.swap_clips(n, clips)
    k = swapped["scenes"][0]
    assert k["type"] == "kinetic_text" and k["bg"]["video"] == str(clip) and k["words"] and not scenejson.validate(swapped)[0]
    assert "if(lt(t" in product3d.lerp_expr([(0, 1), (1, 3), (2, 2)]) and product3d.lerp_expr([]) == "0"
    print("PASS Blender path (fake blender): job spec, frames + anchor tracks → mp4 with moving callout, scene swap")


# ---------------------------------------------------------------- pattern pipeline
class Asker:
    def __init__(self, *answers):
        self.answers, self.prompts = list(answers), []

    def __call__(self, prompt, *, system="", max_tokens=0):
        self.prompts.append(prompt)
        return self.answers.pop(0) if self.answers else None


def fake_track(payload, work, on_progress=None):
    from vividora.engine import tts
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    t, segs = 0.3, []
    for s in payload["segments"]:
        heard = tts.plain_text(s["text"])
        end = t + 0.35 * len(heard.split())
        segs.append({"text": s["text"], "start": round(t, 3), "end": round(end, 3), "words": tts.word_times(heard, t, end)})
        t = end + s.get("pause", 0.3)
    p = work / "voice.m4a"
    p.write_bytes(b"fake")
    return {"path": p, "duration": round(segs[-1]["end"] + 0.4, 3), "segments": segs}


class FakeRender:
    def __init__(self):
        self.calls = []

    def __call__(self, doc, out, *, user=None, engine=None, on_progress=None, fallback=None):
        self.calls.append({"doc": doc, "engine": engine})
        norm, _ = scenejson.prepare(doc)
        return {"engine": engine, "path": str(out), "warnings": [], "duration": norm["video"]["duration"]}


def payload_rig() -> dict:
    _, rig = product3d.validate_rig(rig_raw(), product3d.glb_info(cube_glb()))
    rig.update(asset="ws_x/library/3d_model/crane.glb", model={"id": "m1", "path": "ws_x/library/3d_model/crane.glb"})
    rig["overview"]["snapshot"] = {"id": "img0", "path": "ws_x/library/image/ov.png"}
    return rig


def builtin_product() -> dict:
    from vividora.engine import patterns
    return patterns.normalize(json.loads((PRESETS / "04_product_explainer.json").read_text(encoding="utf-8")))


def test_prepare_pattern() -> None:
    rig = payload_rig()
    p = product3d.prepare_pattern(builtin_product(), rig)
    roles = [(s["role"], s["scene_type"]) for s in p["structure"]]
    assert roles[:4] == [("hook", "kinetic_text"), ("product_reveal", "model3d"), ("part_1", "model3d"), ("part_2", "model3d")], roles
    assert ("benefits", "kinetic_text") in roles and roles[-1] == ("cta", "cta") and not any(r.endswith("_visual") for r, _ in roles)
    assert "Bridge Girders" in p["prompt_hints"] and "model3d" in p["prompt_hints"]
    assert product3d.slot_targets(p)[1:4] == ["overview", 0, 1]
    assert product3d.prepare_pattern(builtin_product(), None)["structure"] == builtin_product()["structure"]   # no rig: as is
    own = {"structure": [{"role": "hook", "scene_type": "model3d"}, {"role": "parts", "scene_type": "model3d", "max_words": 12},
                         {"role": "cta", "scene_type": "cta"}]}
    assert [s["role"] for s in product3d.prepare_pattern(own, rig)["structure"]] == ["hook", "part_1", "part_2", "cta"]
    assert [s["scene_type"] for s in product3d.prepare_pattern(own, None)["structure"]] == ["title_card", "callout", "cta"]
    from vividora.engine import patterns
    ok, errs = patterns.validate_pattern({"name": "3D", "structure": own["structure"]})
    assert ok, errs
    print("PASS prepare_pattern: product_explainer + rig → reveal + one model3d per part; `parts` slot expands; no rig → 2D")


def _llm_answer(pattern: dict) -> dict:
    scenes = []
    for s in pattern["structure"]:
        if s["scene_type"] == "model3d":
            scenes.append({"type": "model3d", "text": "मज़बूत हिस्सा", "say": "यह हिस्सा पूरा भार सँभालता है",
                           "callout": "BRIDGE GIRDERS" if s["role"] == "part_1" else ("END CARRIAGE" if s["role"] == "part_2" else None)})
        elif s["scene_type"] == "cta":
            scenes.append({"type": "cta", "text": "Call करें", "button": "WhatsApp", "say": "आज ही call करें"})
        elif s["scene_type"] in ("lower_third", "callout", "title_card", "kinetic_text"):
            scenes.append({"type": s["scene_type"], "text": "क्रेन", "say": "भारी काम आसान"})
        else:
            scenes.append({"type": "kinetic_text", "text": "x", "say": "x"})
    return {"version": 1, "scenes": scenes}


def test_pipeline_fills_shots_from_rig() -> None:
    rig = payload_rig()
    prepared = product3d.prepare_pattern(builtin_product(), rig)
    render = FakeRender()
    fetched = []

    def fetch(item_id, dest):
        fetched.append(item_id)
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_bytes(b"x")
        return Path(dest)

    work = Path(tempfile.mkdtemp(dir=TMP))
    ask = Asker(_llm_answer(prepared))
    r = pp.produce({"pattern": builtin_product(), "topic": "Double girder EOT crane", "notes": "mines के लिए 20 ton",
                    "rig": rig, "engine": "revideo"}, work, ask=ask, build_track=fake_track, align_fn=lambda t, a, l: (t, 0),
                   render_fn=render, fetch_library=fetch, share=lambda p, k: f"shared/{Path(p).name}")
    assert r["source"] == "llm", r["warnings"]
    assert "End Carriage" in ask.prompts[0] and "model3d" in ask.prompts[0]
    m3 = [s for s in r["scene"]["scenes"] if s["type"] == "model3d"]
    assert len(m3) == 3, [s["type"] for s in r["scene"]["scenes"]]
    ov, g, ec = m3
    assert ov["shots"][0]["image"] == "ws_x/library/image/ov.png" and ov["shots"][0]["shot"] == "orbit"
    assert g["shots"][0]["callout"]["text"] == "BRIDGE GIRDERS" and g["shots"][0]["callout"]["anchor"] == [0.0, 1.5, 0.0]
    assert ec["shots"][0]["callout"]["text"] == "END CARRIAGE" and ec["shots"][0]["callout"]["anchor2d"] == [0.4, 0.45]
    assert ec["shots"][0]["image"].endswith("ec.png") and ec["asset"] == rig["asset"] and ec["background"] == "industrial"
    assert all(s.get("words") for s in m3) and "callout" not in json.dumps([s.get("text") for s in m3])
    # sidecar without 3D → FFmpeg with this worker's local copies of the model + snapshots
    assert render.calls[-1]["engine"] == "ffmpeg" and any("snapshots" in w for w in r["warnings"])
    local = [s for s in render.calls[-1]["doc"]["scenes"] if s["type"] == "model3d"]
    assert all(s["asset"].startswith(str(work)) for s in local) and local[2]["shots"][0]["image"].startswith(str(work))
    assert set(fetched) == {"img0", "img1", "m1"}
    # with MODEL3D_SIDECAR=1 the sidecar gets the shared paths
    os.environ["MODEL3D_SIDECAR"] = "1"
    try:
        render2 = FakeRender()
        pp.produce({"pattern": builtin_product(), "topic": "crane", "rig": rig, "engine": "revideo"}, Path(tempfile.mkdtemp(dir=TMP)),
                   ask=Asker(_llm_answer(prepared)), build_track=fake_track, align_fn=lambda t, a, l: (t, 0), render_fn=render2)
        assert render2.calls[-1]["engine"] == "revideo"
        assert [s for s in render2.calls[-1]["doc"]["scenes"] if s["type"] == "model3d"][1]["asset"] == rig["asset"]
    finally:
        os.environ.pop("MODEL3D_SIDECAR")
    print("PASS pipeline: rig → model3d scenes (overview + parts), LLM callout labels, snapshots, local copies, engine choice")


def test_pipeline_heuristic_and_real_ffmpeg() -> None:
    rig = payload_rig()
    prepared = product3d.prepare_pattern(builtin_product(), rig)
    sc = pp.make_scene(prepared, "EOT crane", ask=Asker(None), rig=rig)           # AI down → heuristic + rig
    assert sc["source"] == "heuristic"
    t = product3d.slot_targets(prepared)
    k = t.index(1)
    assert sc["doc"]["scenes"][k]["type"] == "model3d" and "पहिए" in sc["narration"][k]
    assert not scenejson.validate(sc["doc"])[0]
    if not HAVE_FFMPEG:
        print("SKIP ffmpeg not installed")
        return
    work = Path(tempfile.mkdtemp(dir=TMP))
    snap = _png(work / "ec.png")
    rig["parts"][1]["snapshot"] = {"id": "img1", "path": str(snap)}
    rig["overview"].pop("snapshot")
    pat = {"id": "p3d", "name": "3D mini", "language": "hi", "size": "9:16", "engine": "revideo",
           "structure": [{"role": "hook", "scene_type": "model3d", "max_words": 6, "duration_hint": 1.5},
                         {"role": "parts", "scene_type": "model3d", "max_words": 6, "duration_hint": 1.5},
                         {"role": "cta", "scene_type": "cta", "max_words": 4, "duration_hint": 1.2}]}
    os.environ["VIVIDORA_TTS"] = "fake"
    try:
        r = pp.produce({"pattern": pat, "topic": "क्रेन", "rig": rig}, work, ask=Asker(None))
    finally:
        os.environ.pop("VIVIDORA_TTS", None)
    assert r["engine"] == "ffmpeg" and Path(r["path"]).stat().st_size > 10_000, r
    assert [s["type"] for s in r["scene"]["scenes"]] == ["model3d", "model3d", "model3d", "cta"]
    print("PASS no AI → part narration from the rig; real run: model3d pattern → fake TTS → FFmpeg snapshots → mp4")


# ---------------------------------------------------------------- API
def test_api_import_rig_snapshot_and_run_payload() -> None:
    from starlette.testclient import TestClient

    from vividora import db
    from vividora.app import create_app
    with TestClient(create_app()) as c:
        tok = c.post("/api/auth/login", json={"email": "admin@vividora.local", "password": "test-pass-123"}).json()["token"]
        h = {"authorization": f"Bearer {tok}"}
        assert c.get("/api/product3d/status", headers=h).json()["ffmpeg_snapshots"] is True
        r = c.post("/api/product3d/import", files={"file": ("crane.glb", cube_glb(), "model/gltf-binary")}, data={"name": "EOT crane"}, headers=h)
        assert r.status_code == 201, r.text
        mid = r.json()["item"]["id"]
        obj = b"v 0 0 0\nv 1 0 0\nv 0 1 0\ng Gumti Roof\nf 1 2 3\n"
        r2 = c.post("/api/product3d/import", files={"file": ("gumti.obj", obj, "text/plain")}, headers=h)
        assert r2.status_code == 201 and r2.json()["converted"], r2.text
        assert c.post("/api/product3d/import", files={"file": ("a.step", b"ISO", "x")}, headers=h).status_code == 422
        nd = c.get(f"/api/product3d/models/{mid}/nodes", headers=h).json()
        assert [n["name"] for n in nd["nodes"]] == ["Crane", "Bridge Girder", "End Carriage"] and nd["nodes"][2]["suggest"]["type"]
        assert c.get("/api/product3d/rigs/" + mid, headers=h).json()["rig"] is None
        raw = rig_raw()
        raw["parts"][1].pop("snapshot")
        assert c.put(f"/api/product3d/rigs/{mid}", json={"rig": {**raw, "name": ""}}, headers=h).status_code == 422
        r = c.put(f"/api/product3d/rigs/{mid}", json={"rig": raw}, headers=h)
        assert r.status_code == 200 and len(r.json()["rig"]["parts"]) == 2, r.text
        png = Path(tempfile.mkdtemp(dir=TMP)) / "s.png"
        png.write_bytes(b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 1080, 1920) + b"\x08\x06\x00\x00\x00" + b"\x00" * 20)
        r = c.post(f"/api/product3d/rigs/{mid}/snapshot", files={"file": ("s.png", png.read_bytes(), "image/png")},
                   data={"part": "1", "ax": "0.42", "ay": "0.5"}, headers=h)
        assert r.status_code == 201, r.text
        first = r.json()["snapshot"]["id"]
        r = c.post(f"/api/product3d/rigs/{mid}/snapshot", files={"file": ("s.png", png.read_bytes(), "image/png")},
                   data={"part": "1", "ax": "0.4", "ay": "0.5"}, headers=h)
        rig = r.json()["rig"]
        assert rig["parts"][1]["anchor2d"] == [0.4, 0.5] and "path" not in rig["parts"][1]["snapshot"] and rig["parts"][1]["snapshot"]["url"]
        assert db.get("library", first) is None                                   # the older snapshot was replaced
        assert c.post(f"/api/product3d/rigs/{mid}/snapshot", files={"file": ("s.png", b"nope", "image/png")}, data={"part": "1"}, headers=h).status_code == 422
        # saving again from the editor keeps the stored snapshot path (the browser never sends paths)
        again = c.put(f"/api/product3d/rigs/{mid}", json={"rig": rig}, headers=h).json()["rig"]
        assert again["parts"][1]["snapshot"]["id"] == rig["parts"][1]["snapshot"]["id"]
        assert c.get("/api/product3d/rigs", headers=h).json()["rigs"][0]["snapshots"] == 1
        from vividora.api.product3d_api import payload_rig as pr
        ws = db.get("library", mid)["workspace_id"]
        pl = pr(mid, ws)
        assert pl["model"]["path"].endswith(".glb") and pl["parts"][1]["snapshot"]["path"].endswith(".png")
        r = c.post("/api/patterns/product_explainer/run", json={"topic": "EOT crane", "rig_id": mid}, headers=h)
        assert r.status_code == 202, r.text
        job = db.get("jobs", r.json()["job_id"])
        assert job["payload"]["rig"]["id"] == mid and job["payload"]["rig"]["parts"][0]["name"] == "Bridge Girders"
        assert c.post("/api/patterns/product_explainer/run", json={"topic": "x", "rig_id": "nope"}, headers=h).status_code == 404
        assert c.delete(f"/api/product3d/rigs/{mid}", headers=h).status_code == 200
        assert c.get(f"/api/product3d/rigs/{mid}", headers=h).json()["rig"] is None
    print("PASS API: import (glb + obj→glb), nodes, rig save / errors, snapshots (replace, path kept), run payload with rig")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("ALL PASS")
