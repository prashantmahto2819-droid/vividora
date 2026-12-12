"""Blender 3D: real ray-traced 3D titles, logos and model showcases, rendered by Blender (GPL, free) on this server.

Host side (this file): text → outlines (HarfBuzz shaping, so Hindi conjuncts and Kalakar swashes come out right),
image logo → outlines per colour (OpenCV), then `blender -b --python scene.py -- spec.json` renders PNG frames
and ffmpeg makes the video (H.264, or VP9 with alpha for a transparent background).

    available()                → {"ok", "bin", "version"}
    text_parts(text, font)     → letter clusters as bezier outlines
    logo_parts(image)          → colour layers as polygon outlines
    render(spec, work, prog)   → {"file", "poster", "alpha", "still", …}
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCENE = HERE / "scene.py"

MATERIALS = {
    "gold": "सोना", "chrome": "चाँदी / Chrome", "rose": "Rose gold", "copper": "ताँबा", "royal": "शाही (रंग + सुनहरा किनारा)",
    "marble": "संगमरमर + सोना", "glass": "काँच", "neon": "Neon", "plastic": "चमकदार रंग", "candy": "Candy",
    "wood": "लकड़ी", "clay": "मिट्टी (matte)",
}
ANIMS = {
    "spin_in": "घूमकर आना", "rise": "नीचे से उठना", "drop_letters": "अक्षर-अक्षर गिरना", "flip_letters": "अक्षर-अक्षर पलटना",
    "shine": "चमक की लकीर", "zoom": "Camera zoom-in", "orbit": "Camera घूमे", "swing": "झूलना", "turntable": "पूरा घूमना (360°)",
    "static": "स्थिर",
}
BACKGROUNDS = {"transparent": "पारदर्शी (overlay के लिए)", "studio": "Studio (हल्का)", "dark": "Dark चमकदार फर्श",
               "color": "एक रंग", "gradient": "Gradient", "image": "Library की photo"}
ENGINES = {"cycles": "Cycles — सबसे असली (धीमा)", "eevee": "Eevee — तेज़", "workbench": "Workbench — झटपट preview"}
QUALITY = {"draft": "Draft", "good": "अच्छा", "best": "बेस्ट"}
SIZES = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080), "4:5": (1080, 1350)}


def blender_bin() -> str | None:
    b = os.getenv("BLENDER_BIN") or "blender"
    return b if os.path.isfile(b) and os.access(b, os.X_OK) else shutil.which(b)


@lru_cache(maxsize=4)
def _version(b: str) -> str:
    try:
        out = subprocess.run([b, "--version"], capture_output=True, text=True, timeout=60).stdout
        m = re.search(r"Blender (\d+\.\d+(?:\.\d+)?)", out)
        return m.group(1) if m else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def available() -> dict:
    b = blender_bin()
    return {"ok": bool(b), "bin": b or "", "version": _version(b) if b else ""}


# ------------------------------------------------------------------ text → outlines
def text_parts(text: str, font: Path, *, line_gap: float = 0.18, tracking: float = 0.0) -> list[dict]:
    """Shape every line with HarfBuzz (GSUB/GPOS: conjuncts, matras, Kalakar ornaments) and return one part per
    cluster (a letter with its matras and ornaments) as cubic bezier contours, scaled so a line is ~1 unit tall."""
    import uharfbuzz as hb
    from fontTools.pens.basePen import BasePen
    from fontTools.ttLib import TTFont

    tt = TTFont(str(font), lazy=True)
    gs = tt.getGlyphSet()
    order = tt.getGlyphOrder()
    upm = tt["head"].unitsPerEm
    hbfont = hb.Font(hb.Face(hb.Blob.from_file_path(str(font))))

    class Pen(BasePen):
        def __init__(self, dx, dy):
            super().__init__(gs)
            self.dx, self.dy, self.cs, self.cur = dx, dy, [], None

        def _p(self, p):
            return (p[0] + self.dx, p[1] + self.dy)

        def _moveTo(self, p):
            p = self._p(p)
            self.cur = [[p[0], p[1], p[0], p[1], p[0], p[1]]]

        def _lineTo(self, p):
            p = self._p(p)
            a = self.cur[-1]
            a[4], a[5] = a[0] + (p[0] - a[0]) / 3, a[1] + (p[1] - a[1]) / 3
            self.cur.append([p[0], p[1], p[0] - (p[0] - a[0]) / 3, p[1] - (p[1] - a[1]) / 3, p[0], p[1]])

        def _curveToOne(self, c1, c2, p):
            c1, c2, p = self._p(c1), self._p(c2), self._p(p)
            a = self.cur[-1]
            a[4], a[5] = c1
            self.cur.append([p[0], p[1], c2[0], c2[1], p[0], p[1]])

        def _qCurveToOne(self, c, p):
            a = self.cur[-1]
            c, p = self._p(c), self._p(p)
            c1 = (a[0] + 2 / 3 * (c[0] - a[0]), a[1] + 2 / 3 * (c[1] - a[1]))
            c2 = (p[0] + 2 / 3 * (c[0] - p[0]), p[1] + 2 / 3 * (c[1] - p[1]))
            a[4], a[5] = c1
            self.cur.append([p[0], p[1], c2[0], c2[1], p[0], p[1]])

        def _closePath(self):
            c = self.cur
            if len(c) > 1 and abs(c[-1][0] - c[0][0]) < 1e-6 and abs(c[-1][1] - c[0][1]) < 1e-6:
                c[0][2], c[0][3] = c[-1][2], c[-1][3]
                c.pop()
            if len(c) >= 2:
                self.cs.append(c)
            self.cur = None

        _endPath = _closePath

    lines = [ln for ln in str(text).replace("\r", "").split("\n")]
    asc = getattr(tt.get("hhea"), "ascent", upm * 0.9) if "hhea" in tt else upm * 0.9
    lh = upm * (1 + line_gap)
    parts: list[dict] = []
    widths = []
    for li, line in enumerate(lines):
        buf = hb.Buffer()
        buf.add_str(line)
        buf.guess_segment_properties()
        hb.shape(hbfont, buf, {"kern": True, "liga": True})
        x = 0.0
        clusters: dict[int, list] = {}
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            name = order[info.codepoint] if info.codepoint < len(order) else None
            if name and name in gs:
                pen = Pen(x + pos.x_offset, pos.y_offset - li * lh)
                gs[name].draw(pen)
                if pen.cs:
                    clusters.setdefault(info.cluster, []).extend(pen.cs)
            x += pos.x_advance + tracking * upm
        widths.append(x)
        for cl in sorted(clusters):
            parts.append({"contours": clusters[cl], "kind": "bezier", "line": li})
    if not parts:
        return []
    # centre each line horizontally, then the whole block on (0, 0), and scale: one line ≈ 1 unit
    for p in parts:
        dx = -widths[p["line"]] / 2
        for c in p["contours"]:
            for n in c:
                n[0] += dx
                n[2] += dx
                n[4] += dx
    ys = [n[1] for p in parts for c in p["contours"] for n in c]
    xs = [n[0] for p in parts for c in p["contours"] for n in c]
    cy, cx = (min(ys) + max(ys)) / 2, (min(xs) + max(xs)) / 2
    k = 1.0 / asc if asc else 1.0 / upm
    for p in parts:
        for c in p["contours"]:
            for n in c:
                for i in (0, 2, 4):
                    n[i] = round((n[i] - cx) * k, 5)
                for i in (1, 3, 5):
                    n[i] = round((n[i] - cy) * k, 5)
    return parts


# ------------------------------------------------------------------ image logo → outlines
def logo_parts(image: Path, *, own_colors: bool = True, max_colors: int = 4) -> list[dict]:
    """A logo picture → outline layers. Transparent PNG: the opaque pixels; otherwise everything that differs from
    the border colour. Each main colour becomes its own layer (k-means): in its own colour, or — one material — as a relief."""
    import cv2
    import numpy as np
    from PIL import Image

    im = Image.open(image).convert("RGBA")
    s = 900 / max(im.size)
    if s < 1:
        im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32)
    rgb, alpha = a[..., :3], a[..., 3]
    if (alpha < 200).mean() > 0.02:
        mask = alpha > 128
    else:
        border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
        bgc = np.median(border, axis=0)
        mask = np.linalg.norm(rgb - bgc, axis=2) > 48
    if mask.sum() < 50:
        raise ValueError("logo में कोई आकार नहीं मिला — साफ़ background वाली (या transparent PNG) image दें")
    hgt = mask.shape[0]
    layers: list[tuple[np.ndarray, str | None]] = []
    if max_colors > 1:
        px = rgb[mask].reshape(-1, 3)
        k = min(max_colors, max(1, len(px) // 200))
        crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 1.0)
        _, lab, cen = cv2.kmeans(px.astype(np.float32), k, None, crit, 3, cv2.KMEANS_PP_CENTERS)
        lab = lab.ravel()
        # merge near-identical colours, drop specks
        keep = []
        for i, c in enumerate(cen):
            share = (lab == i).mean()
            twin = next((j for j in keep if np.linalg.norm(cen[j] - c) < 42), None)
            if twin is not None:
                lab[lab == i] = twin
            elif share > 0.015:
                keep.append(i)
            else:
                lab[lab == i] = -1
        full = np.full(mask.shape, -1, np.int32)
        full[mask] = lab
        keep.sort(key=lambda i: -(full == i).sum())  # biggest area at the back, details in front
        for i in keep:
            c = cen[i]
            layers.append((full == i, "#%02x%02x%02x" % tuple(int(v) for v in c) if own_colors else None))
    else:
        layers.append((mask, None))
    parts = []
    span = max(mask.shape)
    for z, (m, color) in enumerate(layers):
        u = (m.astype(np.uint8) * 255)
        u = cv2.resize(u, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        u = cv2.GaussianBlur(u, (5, 5), 0)
        _, u = cv2.threshold(u, 127, 255, cv2.THRESH_BINARY)
        cs, _ = cv2.findContours(u, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        out = []
        for c in cs:
            if cv2.contourArea(c) < 40:
                continue
            c = cv2.approxPolyDP(c, 1.2, True).reshape(-1, 2)
            if len(c) < 3:
                continue
            out.append([[round((x / 2 - mask.shape[1] / 2) / span * 2, 5), round((hgt / 2 - y / 2) / span * 2, 5)] for x, y in c])
        if out:
            parts.append({"contours": out, "kind": "poly", "color": color, "z": z})
    if not parts:
        raise ValueError("logo के किनारे नहीं मिले")
    return parts


# ------------------------------------------------------------------ estimate + render
def frames(spec: dict) -> int:
    return 1 if spec.get("still") else max(2, round(float(spec.get("duration", 4)) * int(spec.get("fps", 24))))


def estimate(spec: dict, cores: int | None = None) -> float:
    """rough seconds on this CPU (a 12-thread Xeon ≈ the Z440 VM)"""
    cores = cores or os.cpu_count() or 4
    w, h = int(spec.get("w", 1280)), int(spec.get("h", 720))
    mp = w * h / 1e6
    eng, q = spec.get("engine") or "cycles", spec.get("quality") or "good"
    per = {"cycles": {"draft": 2.0, "good": 5.6, "best": 15}, "eevee": {"draft": 1.2, "good": 2.5, "best": 5},
           "workbench": {"draft": 0.25, "good": 0.3, "best": 0.4}}[eng if eng in ("cycles", "eevee", "workbench") else "cycles"][q if q in QUALITY else "good"]
    if spec.get("material") == "glass":
        per *= 1.8
    return 10 + frames(spec) * (0.4 + per * mp * 12 / max(2, cores))


def _bg_image(spec: dict, w: int, h: int, path: Path, photo: Path | None) -> Path | None:
    from PIL import Image, ImageDraw
    bg = spec.get("bg")
    if bg == "color":
        Image.new("RGB", (w, h), spec.get("bg_color") or "#101418").save(path)
    elif bg == "gradient":
        c1, c2 = spec.get("bg_color") or "#1b2a6b", spec.get("bg_color2") or "#0a0d1a"
        im = Image.new("RGB", (w, h), c2)
        d = ImageDraw.Draw(im)
        a = tuple(int(c1.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        b = tuple(int(c2.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        cx, cy, rmax = w / 2, h * 0.42, (w * w + h * h) ** 0.5 * 0.6
        for i in range(60, 0, -1):  # radial: bright middle, dark edges
            t = i / 60
            col = tuple(int(b[j] + (a[j] - b[j]) * (1 - t)) for j in range(3))
            rr = rmax * t
            d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=col)
        im.save(path)
    elif bg == "image" and photo:
        from PIL import ImageOps
        ImageOps.fit(Image.open(photo).convert("RGB"), (w, h)).save(path)
    else:
        return None
    return path


def render(spec: dict, work: Path, on_progress=None, *, photo: Path | None = None, ffmpeg_bin: str = "ffmpeg") -> dict:
    """spec: mode, parts|model, material, color1/2, depth, bevel, anim, bg, bg_color(2), engine, quality, w, h, fps,
    duration, still. Returns the finished file (mp4 / alpha webm / png) and a poster."""
    b = blender_bin()
    if not b:
        raise RuntimeError("Blender इस server पर नहीं है — image दोबारा build करें (docs/blender.md)")
    prog = on_progress or (lambda f, m: None)
    work.mkdir(parents=True, exist_ok=True)
    fdir = work / "frames"
    shutil.rmtree(fdir, ignore_errors=True)
    spec = {**spec, "out": str(fdir)}
    if spec.get("bg") in ("color", "gradient", "image"):
        spec["shadow"] = spec.get("shadow", True)
    total = frames(spec)
    tried = []
    engine = spec.get("engine") or "cycles"
    log_tail = ""
    for eng in [engine] + (["cycles"] if engine == "eevee" else []):
        spec["engine"] = eng
        tried.append(eng)
        sp = work / "spec.json"
        sp.write_text(json.dumps(spec, ensure_ascii=False))
        cmd = [b, "-b", "--factory-startup", "-noaudio", "--python-exit-code", "1", "--python", str(SCENE), "--", str(sp)]
        prog(0.03, f"Blender ({eng}) scene बना रहा है")
        t0 = time.time()
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                             env={**os.environ, "PYTHONUNBUFFERED": "1"})
        tail: list[str] = []
        for line in p.stdout:  # type: ignore[union-attr]
            line = line.rstrip()
            tail = (tail + [line])[-40:]
            m = re.match(r"VDFRAME (\d+) (\d+)", line)
            if m:
                d, n = int(m.group(1)), int(m.group(2))
                left = (time.time() - t0) / d * (n - d)
                prog(0.05 + 0.85 * d / n, f"frame {d}/{n} · ~{int(left // 60)}:{int(left % 60):02d} बाकी")
        rc = p.wait()
        log_tail = "\n".join(tail[-12:])
        ok = any(  # (the bpy module may exit non-zero while tearing down after a finished render)
            l.startswith("VDDONE") for l in tail) and (
            (fdir / "still.png").exists() if spec.get("still") else len(list(fdir.glob("f_*.png"))) >= total)
        if ok:
            break
        prog(0.04, f"{eng} नहीं चला — Cycles से बना रहे हैं" if eng == "eevee" else "Blender रुक गया")
    else:
        raise RuntimeError("Blender render नहीं हुआ: " + log_tail[-600:])
    w, h, fps = int(spec.get("w", 1280)), int(spec.get("h", 720)), int(spec.get("fps", 24))
    bgp = _bg_image(spec, w, h, work / "bg.png", photo)
    alpha = spec.get("bg", "transparent") == "transparent"
    prog(0.92, "video बना रहे हैं")
    from PIL import Image
    if spec.get("still"):
        out = work / "blender3d.png"
        im = Image.open(fdir / "still.png").convert("RGBA")
        if bgp:
            base = Image.open(bgp).convert("RGBA")
            base.alpha_composite(im)
            im = base
        im.save(out)
        poster = out
        dur = 0.0
    else:
        seq = str(fdir / "f_%04d.png")
        if alpha:
            out = work / "blender3d.webm"
            args = ["-framerate", str(fps), "-i", seq, "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "28",
                    "-auto-alt-ref", "0", "-row-mt", "1", str(out)]
        elif bgp:
            out = work / "blender3d.mp4"
            args = ["-loop", "1", "-framerate", str(fps), "-i", str(bgp), "-framerate", str(fps), "-i", seq,
                    "-filter_complex", "[0][1]overlay=shortest=1:format=auto,format=yuv420p", "-c:v", "libx264", "-crf", "18",
                    "-preset", "veryfast", "-movflags", "+faststart", str(out)]
        else:
            out = work / "blender3d.mp4"
            args = ["-framerate", str(fps), "-i", seq, "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(out)]
        r = subprocess.run([ffmpeg_bin, "-y", "-loglevel", "error", *args], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("ffmpeg: " + r.stderr[-400:])
        last = sorted(fdir.glob("f_*.png"))[-1]
        poster = work / "poster.png"
        im = Image.open(last).convert("RGBA")
        if bgp:
            base = Image.open(bgp).convert("RGBA")
            base.alpha_composite(im)
            im = base
        im.thumbnail((640, 640))
        im.save(poster)
        dur = total / fps
    prog(0.98, "तैयार")
    return {"file": out, "poster": poster, "alpha": alpha and not spec.get("still"), "still": bool(spec.get("still")),
            "duration": round(dur, 3), "width": w, "height": h, "frames": total, "engine": spec["engine"], "tried": tried}
