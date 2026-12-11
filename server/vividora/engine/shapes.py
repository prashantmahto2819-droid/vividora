"""Shapes maker: draws a shape sticker (PNG with alpha) from a small spec.

Shapes: rect, rounded, circle, triangle, star, polygon, heart, arrow, bubble, burst, ring, pill.
Fill: solid / linear gradient / radial gradient / none (outline only).
Extras: outline (outer stroke), drop shadow, glow, rotation, optional centred text.
Everything is drawn 2x and scaled down, so edges are smooth.
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

SHAPES = ["rect", "rounded", "circle", "pill", "triangle", "star", "polygon", "heart", "arrow", "bubble", "burst", "ring"]
FILLS = ["solid", "linear", "radial", "none"]
ASSETS = Path(__file__).resolve().parents[3] / "web" / "dist" / "assets"
SS = 2  # supersample

DEFAULT = {"shape": "rounded", "w": 600, "h": 400, "fill": "linear", "color1": "#ff3d71", "color2": "#ffb300", "angle": 45,
           "radius": 0.18, "points": 5, "inner": 0.45, "sides": 6, "outline": 0, "outline_color": "#ffffff",
           "shadow": 0, "shadow_color": "#000000", "shadow_x": 0.03, "shadow_y": 0.05, "glow": 0, "glow_color": "#ffffff",
           "rotate": 0, "text": "", "text_color": "#ffffff", "text_size": 0.28, "opacity": 1.0}


def _hex(c, fallback="#ffffff") -> tuple[int, int, int]:
    s = str(c or fallback).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except (ValueError, IndexError):
        return _hex(fallback) if c != fallback else (255, 255, 255)


def _num(v, default, lo, hi):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    if math.isnan(x):
        return default
    return max(lo, min(hi, x))


def clean(spec: dict | None, max_side: int = 1024) -> dict:
    s = {**DEFAULT, **(spec or {})}
    out = dict(DEFAULT)
    out["shape"] = s["shape"] if s["shape"] in SHAPES else "rounded"
    out["fill"] = s["fill"] if s["fill"] in FILLS else "solid"
    out["w"] = int(_num(s["w"], 600, 16, 4096))
    out["h"] = int(_num(s["h"], 400, 16, 4096))
    k = min(1.0, max_side / max(out["w"], out["h"]))
    out["w"], out["h"] = max(8, round(out["w"] * k)), max(8, round(out["h"] * k))
    for key in ("color1", "color2", "outline_color", "shadow_color", "glow_color", "text_color"):
        out[key] = "#%02x%02x%02x" % _hex(s[key], DEFAULT[key])
    out["angle"] = _num(s["angle"], 45, -360, 360)
    out["radius"] = _num(s["radius"], 0.18, 0, 0.5)
    out["points"] = int(_num(s["points"], 5, 3, 24))
    out["inner"] = _num(s["inner"], 0.45, 0.1, 0.95)
    out["sides"] = int(_num(s["sides"], 6, 3, 12))
    out["outline"] = _num(s["outline"], 0, 0, 0.1)        # fraction of the short side
    out["shadow"] = _num(s["shadow"], 0, 0, 1)            # strength 0..1
    out["shadow_x"] = _num(s["shadow_x"], 0.03, -0.2, 0.2)
    out["shadow_y"] = _num(s["shadow_y"], 0.05, -0.2, 0.2)
    out["glow"] = _num(s["glow"], 0, 0, 1)
    out["rotate"] = _num(s["rotate"], 0, -180, 180)
    out["text"] = str(s.get("text") or "")[:40]
    out["text_size"] = _num(s["text_size"], 0.28, 0.05, 0.8)
    out["opacity"] = _num(s["opacity"], 1, 0.05, 1)
    return out


def _star(cx, cy, rx, ry, n, inner, rot=-math.pi / 2):
    pts = []
    for i in range(n * 2):
        r = 1 if i % 2 == 0 else inner
        a = rot + i * math.pi / n
        pts.append((cx + rx * r * math.cos(a), cy + ry * r * math.sin(a)))
    return pts


def _shape_mask(s: dict, W: int, H: int) -> Image.Image:
    """White-on-black mask of the shape, W×H (already supersampled)."""
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    sh, short = s["shape"], min(W, H)
    box = (0, 0, W - 1, H - 1)
    cx, cy, rx, ry = W / 2, H / 2, W / 2, H / 2
    if sh == "rect":
        d.rectangle(box, fill=255)
    elif sh == "rounded":
        d.rounded_rectangle(box, radius=int(s["radius"] * short), fill=255)
    elif sh == "pill":
        d.rounded_rectangle(box, radius=short // 2, fill=255)
    elif sh == "circle":
        d.ellipse(box, fill=255)
    elif sh == "ring":
        d.ellipse(box, fill=255)
        t = max(0.08, min(0.45, s["inner"] / 2 if s["inner"] < 0.9 else 0.12))
        d.ellipse((W * t, H * t, W * (1 - t), H * (1 - t)), fill=0)
    elif sh == "triangle":
        d.polygon([(cx, 0), (W - 1, H - 1), (0, H - 1)], fill=255)
    elif sh == "star":
        d.polygon(_star(cx, cy, rx, ry, s["points"], s["inner"]), fill=255)
    elif sh == "burst":
        d.polygon(_star(cx, cy, rx, ry, max(12, s["points"] * 3), 0.84), fill=255)
    elif sh == "polygon":
        n = s["sides"]
        d.polygon([(cx + rx * math.cos(-math.pi / 2 + i * 2 * math.pi / n), cy + ry * math.sin(-math.pi / 2 + i * 2 * math.pi / n)) for i in range(n)], fill=255)
    elif sh == "heart":
        pts = []
        for i in range(240):
            t = i / 240 * 2 * math.pi
            x = 16 * math.sin(t) ** 3
            y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
            pts.append((cx + x / 17 * rx, H * 0.43 - y / 17 * ry * 1.06))
        d.polygon(pts, fill=255)
    elif sh == "arrow":
        shaft = H * 0.36
        head = min(W * 0.45, H * 0.9)
        d.polygon([(0, cy - shaft / 2), (W - head, cy - shaft / 2), (W - head, 0), (W - 1, cy), (W - head, H - 1),
                   (W - head, cy + shaft / 2), (0, cy + shaft / 2)], fill=255)
    elif sh == "bubble":
        bh = H * 0.78
        d.rounded_rectangle((0, 0, W - 1, bh), radius=int(min(W, bh) * max(0.12, s["radius"])), fill=255)
        d.polygon([(W * 0.22, bh - 2), (W * 0.42, bh - 2), (W * 0.16, H - 1)], fill=255)
    return m


def _fill(s: dict, W: int, H: int) -> Image.Image:
    c1, c2 = _hex(s["color1"]), _hex(s["color2"])
    if s["fill"] in ("solid", "none"):
        return Image.new("RGB", (W, H), c1)
    if s["fill"] == "radial":
        g = Image.radial_gradient("L")                         # 256×256, 0 centre → 255 edge
        g = g.resize((W, H), Image.BILINEAR).point(lambda v: min(255, int(v * 1.42)))
    else:
        g = Image.linear_gradient("L").rotate(-(s["angle"] - 90), resample=Image.BILINEAR, expand=False)
        side = int(math.hypot(W, H)) + 2
        g = g.resize((side, side), Image.BILINEAR)
        g = g.crop(((side - W) // 2, (side - H) // 2, (side - W) // 2 + W, (side - H) // 2 + H))
    return Image.composite(Image.new("RGB", (W, H), c2), Image.new("RGB", (W, H), c1), g)


def _grow(mask: Image.Image, px: float) -> Image.Image:
    """Outer dilation of a mask by about px pixels (soft edge)."""
    if px <= 0:
        return mask
    b = mask.filter(ImageFilter.GaussianBlur(px / 2.2))
    return b.point(lambda v: 255 if v > 24 else int(v * 255 / 24))


def _font(size: int, text: str):
    hindi = any("ऀ" <= ch <= "ॿ" for ch in text)
    for name in (["Mukta-ExtraBold.ttf", "NotoSansDevanagari.ttf"] if hindi else ["Poppins-ExtraBold.ttf", "Inter-Black.otf"]):
        p = ASSETS / name
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size)
            except OSError:
                continue
    return ImageFont.load_default()


def render(spec: dict | None, max_side: int = 1024) -> Image.Image:
    s = clean(spec, max_side)
    w, h = s["w"] * SS, s["h"] * SS
    short = min(w, h)
    ow = s["outline"] * short
    blur = (0.02 + 0.06 * s["shadow"]) * short if s["shadow"] else 0
    glow = s["glow"] * 0.08 * short
    pad = int(ow + max(abs(s["shadow_x"]), abs(s["shadow_y"])) * short * (1 if s["shadow"] else 0) + blur * 2.5 + glow * 2.5 + 4 * SS)
    W, H = w + 2 * pad, h + 2 * pad

    mask = Image.new("L", (W, H), 0)
    mask.paste(_shape_mask(s, w, h), (pad, pad))
    body = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if s["fill"] != "none":
        fill = Image.new("RGB", (W, H), _hex(s["color1"]))
        fill.paste(_fill(s, w, h), (pad, pad))
        body = Image.merge("RGBA", (*fill.split(), mask))
    if ow > 0 or s["fill"] == "none":
        width = ow if ow > 0 else max(2 * SS, 0.02 * short)
        outer = _grow(mask, width)
        ring = outer if s["fill"] != "none" else ImageChops.subtract(outer, mask)
        if s["fill"] == "none" and ow <= 0:     # outline-only with no width set: draw it in colour 1
            col = _hex(s["color1"])
        else:
            col = _hex(s["outline_color"])
        stroke = Image.new("RGBA", (W, H), (*col, 0))
        stroke.putalpha(ring)
        stroke.alpha_composite(body)
        body = stroke

    if s["text"]:
        d = ImageDraw.Draw(body)
        size = max(8, int(short * s["text_size"]))
        fit = w * (0.62 if s["shape"] in ("circle", "burst", "star", "heart", "polygon", "triangle", "ring") else 0.86)
        while True:                                  # shrink until the text fits inside the shape
            font = _font(size, s["text"])
            tb = d.textbbox((0, 0), s["text"], font=font)
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            if tw <= fit or size <= 8:
                break
            size = max(8, int(size * 0.9))
        cy = pad + (h * 0.39 if s["shape"] == "bubble" else h / 2)
        d.text((pad + w / 2 - tw / 2 - tb[0], cy - th / 2 - tb[1]), s["text"], font=font, fill=_hex(s["text_color"]))

    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    alpha = body.getchannel("A")
    if glow > 0:
        g = Image.new("RGBA", (W, H), (*_hex(s["glow_color"]), 0))
        g.putalpha(alpha.filter(ImageFilter.GaussianBlur(glow)).point(lambda v: min(255, int(v * 1.6))))
        out.alpha_composite(g)
    if s["shadow"] > 0:
        sa = alpha.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(v * (0.35 + 0.5 * s["shadow"])))
        shadow = Image.new("RGBA", (W, H), (*_hex(s["shadow_color"]), 0))
        shadow.putalpha(sa)
        out.alpha_composite(shadow, (int(s["shadow_x"] * short), int(s["shadow_y"] * short)))
    out.alpha_composite(body)
    if s["rotate"]:
        out = out.rotate(-s["rotate"], resample=Image.BICUBIC, expand=True)
    if s["opacity"] < 1:
        out.putalpha(out.getchannel("A").point(lambda v: int(v * s["opacity"])))
    out = out.resize((max(1, out.width // SS), max(1, out.height // SS)), Image.LANCZOS)
    bb = out.getchannel("A").point(lambda v: 255 if v > 2 else 0).getbbox()
    if bb:
        m = 2
        out = out.crop((max(0, bb[0] - m), max(0, bb[1] - m), min(out.width, bb[2] + m), min(out.height, bb[3] + m)))
    return out


def save(spec: dict | None, path: Path, max_side: int = 1024) -> Path:
    img = render(spec, max_side)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "PNG", optimize=True)
    return path
