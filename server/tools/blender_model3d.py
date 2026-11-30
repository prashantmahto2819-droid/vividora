"""Blender (bpy) script: one model3d scene → PNG frames + anchors.json. Run by engine/blender3d.py:

    blender -b --factory-startup -noaudio --python server/tools/blender_model3d.py -- job.json

job.json (engine/blender3d.job_spec): glb, out_dir, w, h, fps, frame{center, radius}, background, lighting, engine,
samples, gpu, anchor_every, shots[{part, shot, duration, focus, radius, extent, anchor, label}].
Coordinates in job.json are glTF (Y up); Blender's glTF importer turns the model Z up, so points are converted the
same way: (x, y, z)_gltf → (x, -z, y)_blender. Camera maths = engine/product3d.camera_at (keep in step).
Works on Blender 3.6 – 4.x. Test it on the Z440 / cloud GPU — it cannot run inside the Vividora server tests.
"""

import json
import math
import os
import sys

import bpy  # noqa: E402 — only inside Blender
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Vector  # noqa: E402

FOV = 35.0


def ease(t):
    t = max(0.0, min(1.0, t))
    return 2 * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 2 / 2


def camera_at(shot, frame, t, aspect):
    e = ease(t)
    c = list(shot.get("focus") or frame["center"])
    big = float(frame.get("radius") or 1.0)
    r = max(float(shot.get("radius") or big), 0.03 * big)
    kind = shot.get("shot") or "orbit"
    ext = list(shot.get("extent") or [r, r, r])
    if kind == "slide":
        r = max(sorted(ext)[1] / 2, max(ext) * 0.15, 0.03 * big)
    d = r / math.sin(math.radians(FOV) / 2) * 1.15
    if aspect < 1:
        d /= max(aspect, 0.45) ** 0.85
    fc = frame["center"]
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
    pos = [tgt[0] + dist * math.cos(el) * math.sin(az), tgt[1] + dist * math.sin(el), tgt[2] + dist * math.cos(el) * math.cos(az)]
    return pos, tgt


def zup(p):
    return Vector((p[0], -p[2], p[1]))


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def lights(kind, center, radius):
    rigs = {"studio": [(3.0, (1.0, -1.2, 1.3), 1.0), (1.2, (-1.3, -0.6, 0.6), 0.9), (2.0, (0.0, 1.5, 1.2), 1.0)],
            "soft": [(1.6, (1.0, -1.0, 1.4), 1.0), (1.2, (-1.2, -1.0, 1.0), 1.0)],
            "dramatic": [(4.0, (1.4, -0.4, 0.8), 0.95), (2.5, (-0.6, 1.5, 1.0), 0.8)],
            "industrial": [(3.0, (0.8, -1.0, 1.6), 0.92), (1.0, (-1.5, 0.2, 0.5), 0.75), (2.2, (0.0, 1.6, 0.9), 0.85)]}
    for k, (power, d, warm) in enumerate(rigs.get(kind, rigs["studio"])):
        ld = bpy.data.lights.new(f"L{k}", "AREA")
        ld.energy = power * 400 * radius * radius
        ld.size = radius * 1.5
        ld.color = (1.0, warm, warm * 0.95)
        ob = bpy.data.objects.new(f"L{k}", ld)
        ob.location = center + Vector(d) * radius * 3
        bpy.context.scene.collection.objects.link(ob)
        ob.rotation_euler = (center - ob.location).to_track_quat("-Z", "Y").to_euler()


def main():
    spec = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=spec["glb"])
    sc = bpy.context.scene
    w, h, fps = spec["w"], spec["h"], spec["fps"]
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = w, h, 100
    sc.render.fps = fps
    for eng in (spec.get("engine"), "BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            sc.render.engine = eng
            break
        except TypeError:
            continue
    if sc.render.engine == "CYCLES":
        sc.cycles.samples = spec.get("samples", 16)
        if spec.get("gpu"):
            try:
                prefs = bpy.context.preferences.addons["cycles"].preferences
                for t in ("OPTIX", "CUDA"):
                    try:
                        prefs.compute_device_type = t
                        prefs.get_devices()
                        for dv in prefs.devices:
                            dv.use = True
                        sc.cycles.device = "GPU"
                        break
                    except TypeError:
                        continue
            except KeyError:
                pass
    elif hasattr(sc, "eevee"):
        sc.eevee.taa_render_samples = spec.get("samples", 16)
    sc.render.image_settings.file_format = "PNG"
    sc.render.film_transparent = False
    world = bpy.data.worlds.new("bg")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (*hex_rgb(spec.get("background") or "#15191F"), 1.0)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    sc.world = world
    frame = spec["frame"]
    radius = float(frame.get("radius") or 1.0)
    lights(spec.get("lighting") or "studio", zup(frame["center"]), radius)
    cam_data = bpy.data.cameras.new("cam")
    cam_data.sensor_fit = "VERTICAL"
    cam_data.angle_y = math.radians(FOV)
    cam_data.clip_start, cam_data.clip_end = radius * 0.005, radius * 60
    cam = bpy.data.objects.new("cam", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam
    aspect = w / h
    tracks, f, t0 = [], 1, 0.0
    every = int(spec.get("anchor_every") or 5)
    for shot in spec["shots"]:
        n = max(1, round(float(shot["duration"]) * fps))
        tr = {"start": round(t0, 3), "end": round(t0 + n / fps, 3), "label": shot.get("label") or "", "keys": []}
        for i in range(n):
            pos, tgt = camera_at(shot, frame, i / max(1, n - 1), aspect)
            cam.location = zup(pos)
            cam.rotation_euler = (zup(tgt) - cam.location).to_track_quat("-Z", "Y").to_euler()
            sc.frame_set(f)
            bpy.context.view_layer.update()
            if shot.get("anchor") and (i % every == 0 or i == n - 1):
                v = world_to_camera_view(sc, cam, zup(shot["anchor"]))
                tr["keys"].append([round(t0 + i / fps, 3), round(v.x * w, 1), round((1 - v.y) * h, 1)])
            sc.render.filepath = os.path.join(spec["out_dir"], f"f_{f:05d}.png")
            bpy.ops.render.render(write_still=True)
            f += 1
        tracks.append(tr)
        t0 += n / fps
    json.dump(tracks, open(os.path.join(spec["out_dir"], "anchors.json"), "w", encoding="utf-8"))


main()
