"""Runs INSIDE Blender (blender -b --factory-startup --python scene.py -- spec.json).

The host side (blender3d/__init__.py) already turned the text / logo into outlines, so this file only builds the
scene: extruded + bevelled meshes with a face material and a side material, a studio (lights, soft boxes for
reflections, optional floor), a camera that frames the object, an animation, and renders PNG frames.
Progress lines on stdout: "VDFRAME <done> <total>".
Only the Blender API and the standard library — the same file works with the Blender app and with the bpy module.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

A = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
SPEC = json.load(open(A[0], encoding="utf-8"))


def hexc(h, a=1.0):
    h = (h or "#ffffff").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]
    return (*lin, a)


def shade(h, f):
    """lighter (f>1) / darker (f<1) version of a hex colour"""
    h = (h or "#ffffff").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    c = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    c = [min(255, int(v * f)) if f <= 1 else int(v + (255 - v) * (f - 1)) for v in c]
    return "#%02x%02x%02x" % tuple(max(0, min(255, v)) for v in c)


# ---------------------------------------------------------------- materials
def _bsdf(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    return m, nt, b


def _set(b, key, val):
    if key in b.inputs:
        b.inputs[key].default_value = val


def mat_basic(name, color, metal=0.0, rough=0.4, coat=0.0, trans=0.0, ior=1.45, emit=None, emit_s=0.0, spec=0.5):
    m, nt, b = _bsdf(name)
    _set(b, "Base Color", hexc(color))
    _set(b, "Metallic", metal)
    _set(b, "Roughness", rough)
    _set(b, "Coat Weight", coat)
    _set(b, "Coat Roughness", 0.05)
    _set(b, "Transmission Weight", trans)
    _set(b, "IOR", ior)
    _set(b, "Specular IOR Level", spec)
    if emit:
        _set(b, "Emission Color", hexc(emit))
        _set(b, "Emission Strength", emit_s)
    if trans > 0:
        m.blend_method = "HASHED" if hasattr(m, "blend_method") else None
        try:
            m.surface_render_method = "DITHERED"
            m.use_raytrace_refraction = True
        except AttributeError:
            pass
    return m


def mat_marble(name, base="#f4f1ec", vein="#8a8478"):
    m, nt, b = _bsdf(name)
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 3.2
    n.inputs["Detail"].default_value = 12.0
    if "Distortion" in n.inputs:
        n.inputs["Distortion"].default_value = 6.0
    w = nt.nodes.new("ShaderNodeTexWave")
    w.inputs["Scale"].default_value = 1.6
    w.inputs["Distortion"].default_value = 9.0
    w.inputs["Detail"].default_value = 6.0
    mix = nt.nodes.new("ShaderNodeMath")
    mix.operation = "MULTIPLY"
    nt.links.new(n.outputs["Fac"], mix.inputs[0])
    nt.links.new(w.outputs["Fac"], mix.inputs[1])
    r = nt.nodes.new("ShaderNodeValToRGB")
    r.color_ramp.elements[0].position = 0.18
    r.color_ramp.elements[0].color = hexc(vein)
    r.color_ramp.elements[1].position = 0.32
    r.color_ramp.elements[1].color = hexc(base)
    nt.links.new(mix.outputs[0], r.inputs["Fac"])
    nt.links.new(r.outputs["Color"], b.inputs["Base Color"])
    _set(b, "Roughness", 0.12)
    _set(b, "Coat Weight", 0.4)
    return m


def mat_wood(name, c1="#a0643a", c2="#5a3418"):
    m, nt, b = _bsdf(name)
    w = nt.nodes.new("ShaderNodeTexWave")
    w.wave_type = "RINGS"
    w.inputs["Scale"].default_value = 2.4
    w.inputs["Distortion"].default_value = 7.0
    w.inputs["Detail"].default_value = 4.0
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 6.0, 1.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], w.inputs["Vector"])
    r = nt.nodes.new("ShaderNodeValToRGB")
    r.color_ramp.elements[0].color = hexc(c2)
    r.color_ramp.elements[1].color = hexc(c1)
    nt.links.new(w.outputs["Fac"], r.inputs["Fac"])
    nt.links.new(r.outputs["Color"], b.inputs["Base Color"])
    _set(b, "Roughness", 0.45)
    _set(b, "Coat Weight", 0.25)
    return m


GOLD, GOLD_D = "#f2c14e", "#c08a2a"
PRESETS = {
    # id: (face, side) — each a callable(color1, color2) → material
    "gold": (lambda a, b: mat_basic("gold", GOLD, 1, 0.22), lambda a, b: mat_basic("gold_side", GOLD_D, 1, 0.3)),
    "chrome": (lambda a, b: mat_basic("chrome", "#e8ecf0", 1, 0.04), lambda a, b: mat_basic("chrome_side", "#c9cfd6", 1, 0.08)),
    "rose": (lambda a, b: mat_basic("rose", "#f0b49c", 1, 0.2), lambda a, b: mat_basic("rose_side", "#c9806a", 1, 0.28)),
    "copper": (lambda a, b: mat_basic("copper", "#e08a55", 1, 0.25), lambda a, b: mat_basic("copper_side", "#a85a30", 1, 0.32)),
    "glass": (lambda a, b: mat_basic("glass", a or "#cfe8ff", 0, 0.02, trans=1, ior=1.45),
              lambda a, b: mat_basic("glass_side", a or "#cfe8ff", 0, 0.02, trans=1, ior=1.45)),
    "neon": (lambda a, b: mat_basic("neon", "#111111", 0, 0.3, emit=a or "#ff2bd6", emit_s=7),
             lambda a, b: mat_basic("neon_side", b or "#1a1a1a", 0, 0.25, emit=a or "#ff2bd6", emit_s=1.6)),
    "marble": (lambda a, b: mat_marble("marble"), lambda a, b: mat_basic("marble_side", GOLD, 1, 0.22)),
    "wood": (lambda a, b: mat_wood("wood"), lambda a, b: mat_wood("wood_side", "#8a5230", "#4a2a12")),
    "plastic": (lambda a, b: mat_basic("plastic", a or "#e8322f", 0, 0.28, coat=0.6),
                lambda a, b: mat_basic("plastic_side", b or shade(a or "#e8322f", 0.62), 0, 0.35, coat=0.3)),
    "clay": (lambda a, b: mat_basic("clay", a or "#e9d7c4", 0, 0.75, spec=0.3), lambda a, b: mat_basic("clay_side", b or shade(a or "#e9d7c4", 0.8), 0, 0.8, spec=0.3)),
    "royal": (lambda a, b: mat_basic("royal", a or "#5c0a14", 0, 0.4, coat=0.25, spec=0.3), lambda a, b: mat_basic("royal_side", GOLD, 1, 0.2)),
    "candy": (lambda a, b: mat_basic("candy", a or "#ff5fa2", 0.2, 0.12, coat=1.0), lambda a, b: mat_basic("candy_side", b or "#ffffff", 0, 0.2, coat=1.0)),
}
METAL_SIDES = {"gold", "chrome", "rose", "copper", "marble", "royal"}


# ---------------------------------------------------------------- geometry
def curve_from(name, contours, kind, depth, bevel):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "2D"
    cu.fill_mode = "BOTH"
    cu.extrude = depth
    cu.bevel_depth = bevel
    cu.bevel_resolution = 4 if bevel > 0 else 0
    cu.resolution_u = 10
    for c in contours:
        if len(c) < 3:
            continue
        if kind == "poly":
            sp = cu.splines.new("POLY")
            sp.points.add(len(c) - 1)
            for p, (x, y) in zip(sp.points, c):
                p.co = (x, y, 0.0, 1.0)
        else:
            sp = cu.splines.new("BEZIER")
            sp.bezier_points.add(len(c) - 1)
            for p, (x, y, lx, ly, rx, ry) in zip(sp.bezier_points, c):
                p.handle_left_type = p.handle_right_type = "FREE"
                p.co = (x, y, 0.0)
                p.handle_left = (lx, ly, 0.0)
                p.handle_right = (rx, ry, 0.0)
        sp.use_cyclic_u = True
    return cu


def mesh_from(name, contours, kind, depth, bevel, face, side):
    """extruded outline → a mesh whose flat front/back faces use `face` and the rest (walls, bevel) `side`"""
    cu = curve_from(name, contours, kind, depth, bevel)
    tmp = bpy.data.objects.new(name + "_c", cu)
    bpy.context.scene.collection.objects.link(tmp)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp)
    bpy.data.curves.remove(cu)
    me.name = name
    me.materials.append(face)
    me.materials.append(side)
    for p in me.polygons:
        flat = abs(p.normal.z) > 0.985
        p.material_index = 0 if flat else 1
        p.use_smooth = not flat
    # centre the mesh on its own middle so each letter can turn / drop around itself
    if len(me.vertices):
        xs = [v.co.x for v in me.vertices]
        ys = [v.co.y for v in me.vertices]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        me.transform(Matrix.Translation((-cx, -cy, 0)))
    else:
        cx = cy = 0.0
    ob = bpy.data.objects.new(name, me)
    ob.location = (cx, cy, 0)
    es = ob.modifiers.new("edges", "EDGE_SPLIT")
    es.split_angle = math.radians(32)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def empty(name, loc=(0, 0, 0)):
    e = bpy.data.objects.new(name, None)
    e.location = loc
    bpy.context.scene.collection.objects.link(e)
    return e


def world_bbox(objs):
    bpy.context.view_layer.update()
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    for o in objs:
        if o.type != "MESH":
            continue
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
    if lo.x > hi.x:
        return Vector((-1, -1, -1)), Vector((1, 1, 1))
    return lo, hi


# ---------------------------------------------------------------- build
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
S = SPEC
W, H, FPS = int(S.get("w", 1280)), int(S.get("h", 720)), int(S.get("fps", 24))
STILL = bool(S.get("still"))
N = 1 if STILL else max(2, int(round(float(S.get("duration", 4)) * FPS)))
anim = S.get("anim") or "spin_in"
preset = S.get("material") or "gold"
c1, c2 = S.get("color1") or "", S.get("color2") or ""
depth = float(S.get("depth", 0.16))
bevel = float(S.get("bevel", 0.01))

root = empty("ROOT")
root.rotation_euler = (math.radians(90), 0, 0)  # the outline lies in XY: stand it up, facing −Y (the camera)
parts = []
mode = S.get("mode") or "text"
if mode in ("text", "logo"):
    fp = PRESETS.get(preset) or PRESETS["gold"]
    face, side = fp[0](c1, c2), fp[1](c1, c2)
    for i, part in enumerate(S.get("parts") or []):
        f, s2 = face, side
        if part.get("color"):  # logo in its own colours: each colour layer gets its own face colour
            f = mat_basic(f"layer{i}", part["color"], 0, 0.3, coat=0.5)
            s2 = side if preset in METAL_SIDES else mat_basic(f"layer{i}_side", shade(part["color"], 0.6), 0, 0.35, coat=0.3)
        z = part.get("z") or 0
        step = 0.05 if part.get("color") else 0.35  # one material: stack the colour layers as a relief so the design shows
        ob = mesh_from(f"part{i}", part["contours"], part.get("kind") or "bezier", depth * (1 + step * z), bevel, f, s2)
        ob.parent = root
        ob.location.z += 0.004 * z
        parts.append(ob)
else:  # a 3D model (.glb / .gltf / .obj / .fbx / .stl)
    path = S["model"]
    ext = os.path.splitext(path)[1].lower()
    before = set(bpy.data.objects)
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    elif ext == ".stl":
        bpy.ops.wm.stl_import(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    for o in new:
        if o.parent is None:
            o.parent = root
            o.matrix_parent_inverse = Matrix()
    root.rotation_euler = (0, 0, 0)
    lo, hi = world_bbox(meshes)
    size = max(hi - lo) or 1
    k = 2.0 / size
    holder = empty("HOLD")
    for o in new:
        if o.parent == root:
            o.parent = holder
    holder.scale = (k, k, k)
    ctr = (lo + hi) / 2
    holder.location = (-ctr.x * k, -ctr.y * k, -lo.z * k - (hi.z - lo.z) * k / 2)
    holder.parent = root
    if preset != "keep":  # paint the model with the chosen look
        fp = PRESETS.get(preset) or PRESETS["clay"]
        face = fp[0](c1, c2)
        for o in meshes:
            o.data.materials.clear()
            o.data.materials.append(face)
    for o in meshes:
        for p in o.data.polygons:
            p.use_smooth = True
    parts = meshes

# rest pose: a slight turn so the depth shows
REST_YAW = math.radians(float(S.get("yaw", -14)))
lo, hi = world_bbox(parts)
size = hi - lo
centre = (lo + hi) / 2
radius = max(0.5, (size / 2).length)

# ---------------------------------------------------------------- camera
cam_d = bpy.data.cameras.new("cam")
cam_d.lens = 50
cam = bpy.data.objects.new("cam", cam_d)
sc.collection.objects.link(cam)
sc.camera = cam
target = empty("TARGET", centre)
rig = empty("RIG", centre)
cam.parent = rig
tr = cam.constraints.new("TRACK_TO")
tr.target = target
tr.track_axis = "TRACK_NEGATIVE_Z"
tr.up_axis = "UP_Y"
aspect = W / H
hfov = 2 * math.atan(18 / 50)
vfov = 2 * math.atan(math.tan(hfov / 2) / aspect) if aspect >= 1 else hfov
if aspect < 1:  # portrait: the sensor fits the height
    cam_d.sensor_fit = "VERTICAL"
    vfov = 2 * math.atan(18 / 50)
    hfov = 2 * math.atan(math.tan(vfov / 2) * aspect)
margin = float(S.get("margin", 1.22))
turning = anim in ("turntable", "orbit", "swing")
if turning:
    span_w, span_h = math.hypot(size.x, size.y), size.z
else:
    yaw_w = abs(math.cos(REST_YAW)) * size.x + abs(math.sin(REST_YAW)) * size.y
    span_w, span_h = yaw_w, size.z
dist = max(span_w / 2 * margin / math.tan(hfov / 2), span_h / 2 * margin / math.tan(vfov / 2)) + size.y / 2
dist = max(dist, radius * 1.15)
ELEV = math.radians(float(S.get("elev", 7)))
cam.location = (0, -dist * math.cos(ELEV), dist * math.sin(ELEV))

# ---------------------------------------------------------------- world, lights, soft boxes
world = bpy.data.worlds.new("world")
sc.world = world
world.use_nodes = True
wn = world.node_tree
bg = wn.nodes.get("Background")
tc = wn.nodes.new("ShaderNodeTexCoord")
sep = wn.nodes.new("ShaderNodeSeparateXYZ")
ramp = wn.nodes.new("ShaderNodeValToRGB")
wn.links.new(tc.outputs["Generated"], sep.inputs[0])
wn.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
ramp.color_ramp.elements[0].position = 0.45
ramp.color_ramp.elements[0].color = hexc("#1b1d22")
ramp.color_ramp.elements[1].position = 0.75
ramp.color_ramp.elements[1].color = hexc("#e9edf3")
wn.links.new(ramp.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 0.55 if preset != "neon" else 0.18


def area(name, loc, energy, size, color="#ffffff", aim=None):
    d = bpy.data.lights.new(name, "AREA")
    d.energy = energy * radius * radius
    d.size = size * radius
    d.color = hexc(color)[:3]
    o = bpy.data.objects.new(name, d)
    o.location = Vector(loc) * radius + centre
    sc.collection.objects.link(o)
    t = o.constraints.new("TRACK_TO")
    t.target = aim or target
    t.track_axis = "TRACK_NEGATIVE_Z"
    t.up_axis = "UP_Y"
    return o


lk = 0.35 if preset == "neon" else 1.0
area("key", (-2.2, -2.6, 2.4), 420 * lk, 2.2, "#fff4e6")
area("fill", (2.6, -2.2, 0.8), 160 * lk, 2.6, "#e6f0ff")
area("rim", (0.6, 2.8, 2.6), 380 * lk, 2.0)


def softbox(name, loc, rot, w, h, strength):
    """a long glowing strip outside the frame: it shows up only in reflections (what makes metal look like metal)"""
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-w / 2, 0, -h / 2), (w / 2, 0, -h / 2), (w / 2, 0, h / 2), (-w / 2, 0, h / 2)], [], [(0, 1, 2, 3)])
    o = bpy.data.objects.new(name, me)
    o.location = Vector(loc) * radius + centre
    o.rotation_euler = rot
    o.scale = (radius, radius, radius)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes.get("Principled BSDF"))
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs[0], nt.nodes.get("Material Output").inputs["Surface"])
    me.materials.append(m)
    o.visible_camera = False
    o.visible_shadow = False
    sc.collection.objects.link(o)
    return o


if preset != "neon":
    softbox("strip_l", (-2.4, -1.6, 0.4), (0, 0, math.radians(-50)), 0.5, 4.5, 6)
    softbox("strip_r", (2.4, -1.4, 0.6), (0, 0, math.radians(55)), 0.5, 4.5, 5)
    softbox("top", (0, -0.6, 3.2), (math.radians(80), 0, 0), 4.0, 1.0, 3)
sweep = None
if anim == "shine":
    sweep = softbox("sweep", (-4, -2.2, 0), (0, 0, math.radians(-15)), 0.25, 5, 40)

# ---------------------------------------------------------------- background
bgm = S.get("bg") or "transparent"
floor_z = lo.z - 0.02 * radius
if anim in ("rise", "drop_letters"):
    floor_z = lo.z - 0.02 * radius


def cyclorama(color, rough, metal=0.0):
    """a photo-studio backdrop: floor that bends up into a back wall"""
    r, wid, back, deep = 1.2 * radius, 14 * radius, 4.5 * radius, 6 * radius
    prof = [(-deep, floor_z)]
    for i in range(13):
        a = -math.pi / 2 + i * (math.pi / 2) / 12
        prof.append((back - r + r * math.cos(a) + r * 0, floor_z + r + r * math.sin(a)))
    prof.append((back, floor_z + 8 * radius))
    verts, faces = [], []
    for x in (-wid / 2, wid / 2):
        for (y, z) in prof:
            verts.append((x, y, z))
    n = len(prof)
    for i in range(n - 1):
        faces.append((i, i + 1, n + i + 1, n + i))
    me = bpy.data.meshes.new("cyc")
    me.from_pydata(verts, [], faces)
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new("cyc", me)
    sc.collection.objects.link(o)
    me.materials.append(mat_basic("cyc", color, metal, rough, spec=0.4))
    me.materials.append(mat_basic("cyc_wall", color, 0, max(rough, 0.6), spec=0.2))
    for p in me.polygons:  # only the floor is shiny (reflections); the wall stays soft
        p.material_index = 0 if p.normal.z > 0.9 else 1
    return o


if bgm == "studio":
    cyclorama(S.get("bg_color") or "#b9bec7", 0.55)
elif bgm == "dark":
    cyclorama(S.get("bg_color") or "#0d0f14", 0.18)
    world.node_tree.nodes.get("Background").inputs["Strength"].default_value *= 0.5
else:
    sc.render.film_transparent = True
    if S.get("shadow", True) and S.get("engine", "cycles") == "cycles":
        me = bpy.data.meshes.new("catcher")
        s = 12 * radius
        me.from_pydata([(-s, -s, floor_z), (s, -s, floor_z), (s, s, floor_z), (-s, s, floor_z)], [], [(0, 1, 2, 3)])
        o = bpy.data.objects.new("catcher", me)
        sc.collection.objects.link(o)
        o.is_shadow_catcher = True

# ---------------------------------------------------------------- animation
sc.frame_start, sc.frame_end = 1, N
sc.render.fps = FPS


def key(obj, path, frame, value, interp="BEZIER", easing="AUTO"):
    setattr(obj, path, value) if not isinstance(path, tuple) else None
    obj.keyframe_insert(data_path=path, frame=frame)
    ad = obj.animation_data
    if ad and ad.action:
        for fc in ad.action.fcurves:
            if fc.data_path == path:
                for kp in fc.keyframe_points:
                    if abs(kp.co.x - frame) < 0.01:
                        kp.interpolation = interp
                        kp.easing = easing


def rot(x=90, y=0, z=0):
    return (math.radians(x), math.radians(y), z)


def F(t):  # 0..1 → frame
    return 1 + t * (N - 1)


bx = 0 if mode == "model" else 90  # outlines are stood up; models already stand
rest_frame = N
if STILL:
    root.rotation_euler = rot(bx, 0, REST_YAW)
elif anim == "spin_in":
    key(root, "rotation_euler", 1, rot(bx, 0, REST_YAW - 2 * math.pi), "CUBIC", "EASE_OUT")
    key(root, "scale", 1, (0.05, 0.05, 0.05), "BACK", "EASE_OUT")
    key(root, "rotation_euler", F(0.5), rot(bx, 0, REST_YAW))
    key(root, "scale", F(0.45), (1, 1, 1))
    key(root, "rotation_euler", N, rot(bx, 0, REST_YAW + math.radians(8)), "SINE", "EASE_IN_OUT")
elif anim == "rise":
    root.location = (0, 0, 0)
    key(root, "location", 1, (0, 0, -(size.z + 0.6 * radius)), "CUBIC", "EASE_OUT")
    key(root, "rotation_euler", 1, rot(bx - 70, 0, REST_YAW), "CUBIC", "EASE_OUT")
    key(root, "location", F(0.45), (0, 0, 0))
    key(root, "rotation_euler", F(0.45), rot(bx, 0, REST_YAW))
    key(root, "rotation_euler", N, rot(bx, 0, REST_YAW + math.radians(10)), "SINE", "EASE_IN_OUT")
elif anim in ("drop_letters", "flip_letters") and len(parts) > 1:
    root.rotation_euler = rot(bx, 0, REST_YAW)
    order = sorted(parts, key=lambda o: o.location.x)
    each = max(4, int(0.55 * FPS))
    gap = max(1, min(int(0.09 * FPS), int((N * 0.55 - each) / max(1, len(order) - 1))))
    for i, o in enumerate(order):
        f0 = 1 + i * gap
        if anim == "drop_letters":
            home = o.location.copy()
            key(o, "location", 1, (home.x, home.y + 3.0 * radius, home.z), "CONSTANT")
            key(o, "location", f0, (home.x, home.y + 3.0 * radius, home.z), "BOUNCE", "EASE_OUT")
            key(o, "location", f0 + each, home)
        else:
            key(o, "rotation_euler", 1, (0, math.radians(-100), 0), "CONSTANT")
            key(o, "scale", 1, (0.01, 0.01, 0.01), "CONSTANT")
            key(o, "rotation_euler", f0, (0, math.radians(-100), 0), "BACK", "EASE_OUT")
            key(o, "scale", f0, (0.01, 0.01, 0.01), "BACK", "EASE_OUT")
            key(o, "rotation_euler", f0 + each, (0, 0, 0))
            key(o, "scale", f0 + each, (1, 1, 1))
elif anim == "turntable":
    key(root, "rotation_euler", 1, rot(bx, 0, REST_YAW), "LINEAR")
    key(root, "rotation_euler", N + 1, rot(bx, 0, REST_YAW + 2 * math.pi), "LINEAR")
elif anim == "swing":
    for t, a in ((0, -24), (0.5, 24), (1, -24)):
        key(root, "rotation_euler", F(t), rot(bx, 0, math.radians(a)), "SINE", "EASE_IN_OUT")
elif anim == "orbit":
    root.rotation_euler = rot(bx, 0, 0)
    key(rig, "rotation_euler", 1, (0, 0, math.radians(-38)), "SINE", "EASE_IN_OUT")
    key(rig, "rotation_euler", N, (0, 0, math.radians(38)), "SINE", "EASE_IN_OUT")
elif anim == "zoom":
    root.rotation_euler = rot(bx, 0, REST_YAW)
    home = cam.location.copy()
    key(cam, "location", 1, home * 2.6, "EXPO", "EASE_OUT")
    key(cam, "location", F(0.6), home)
    key(cam, "location", N, home * 0.94, "SINE", "EASE_IN_OUT")
elif anim == "shine":
    root.rotation_euler = rot(bx, 0, REST_YAW)
    s0 = sweep.location.copy()
    key(sweep, "location", 1, s0, "SINE", "EASE_IN_OUT")
    key(sweep, "location", F(0.75), s0 + Vector((8 * radius, 0, 0)))
    key(root, "scale", 1, (0.92, 0.92, 0.92), "SINE", "EASE_OUT")
    key(root, "scale", F(0.4), (1, 1, 1))
else:  # static
    root.rotation_euler = rot(bx, 0, REST_YAW)

# ---------------------------------------------------------------- render settings
eng = S.get("engine") or "cycles"
q = S.get("quality") or "good"
r = sc.render
r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, 100
if eng == "eevee":
    r.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] else "BLENDER_EEVEE"
    ee = sc.eevee
    ee.taa_render_samples = {"draft": 16, "good": 48, "best": 128}.get(q, 48)
    for k, v in (("use_raytracing", True), ("use_shadows", True), ("use_gtao", True), ("use_bloom", True)):
        if hasattr(ee, k):
            setattr(ee, k, v)
elif eng == "workbench":
    r.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sh.light = "STUDIO"
    sh.color_type = "MATERIAL"
    sh.show_specular_highlight = True
    sh.show_shadows = True
    sh.show_cavity = True
else:
    r.engine = "CYCLES"
    cy = sc.cycles
    cy.device = "CPU"
    cy.samples = {"draft": 12, "good": 48, "best": 160}.get(q, 48)
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.02
    cy.use_denoising = True
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
    except TypeError:
        pass
    cy.max_bounces = 10 if preset == "glass" else 6
    cy.glossy_bounces = 4
    cy.transmission_bounces = 10 if preset == "glass" else 2
    cy.diffuse_bounces = 2
    cy.caustics_reflective = cy.caustics_refractive = False
    r.use_persistent_data = True
# AgX keeps metal / neon highlights soft; brand colours (logos, plastic, clay) stay truer with Standard
true_colour = preset in ("plastic", "clay", "candy", "royal") or any(p.get("color") for p in S.get("parts") or [])
try:
    sc.view_settings.view_transform = "Standard" if true_colour else "AgX"
    sc.view_settings.look = "None" if true_colour else "AgX - Punchy"
    sc.view_settings.exposure = -0.7 if true_colour else 0.0
except TypeError:
    pass

# bloom / glow (neon, and a soft glint on metal) in the compositor — works for every engine
glow = S.get("glow")
if glow is None:
    glow = preset == "neon"
if glow and eng != "workbench":
    sc.use_nodes = True
    nt = sc.node_tree
    rl = nt.nodes.get("Render Layers")
    comp = nt.nodes.get("Composite")
    gl = nt.nodes.new("CompositorNodeGlare")
    gl.glare_type = "FOG_GLOW"
    gl.quality = "MEDIUM"
    gl.threshold = 0.9 if preset == "neon" else 1.6
    gl.size = 8
    nt.links.new(rl.outputs["Image"], gl.inputs["Image"])
    nt.links.new(gl.outputs["Image"], comp.inputs["Image"])
    if "Alpha" in comp.inputs and "Alpha" in rl.outputs:
        nt.links.new(rl.outputs["Alpha"], comp.inputs["Alpha"])

r.image_settings.file_format = "PNG"
r.image_settings.color_mode = "RGBA" if r.film_transparent else "RGB"
r.image_settings.compression = 15
out = S["out"]
os.makedirs(out, exist_ok=True)
done = [0]


def _post(scene, *a):
    done[0] += 1
    print(f"VDFRAME {done[0]} {N}", flush=True)


bpy.app.handlers.render_post.append(_post)
if STILL:
    sc.frame_set(rest_frame)
    r.filepath = os.path.join(out, "still.png")
    bpy.ops.render.render(write_still=True)
else:
    r.filepath = os.path.join(out, "f_")
    bpy.ops.render.render(animation=True)
print("VDDONE", r.engine, flush=True)
