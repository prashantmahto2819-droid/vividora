"""Kalakar — turns any TrueType Devanagari font into an AMS-style calligraphy font.

Everything decorative is an ornament glyph joined to the letter by the font's own anchor machinery (GPOS mark-to-base),
so one ornament serves every letter: the tail hangs from each letter's real stem, the head-line swash continues each
letter's real head line. Matras and bindu get their own decorated copies. Text picks forms with invisible markers
(Vedic combining signs, never used in Hindi) placed at the END of a letter cluster, so conjuncts keep shaping.

STYLES (id → group, label, marker):
  पूँछ (from the stem's foot)        t1…t8    · ऊपर (आ/ई की पाई का सिर)  a1…a6
  शुरू की शिरोरेखा (Alom)            h1…h4    · आख़िर की शिरोरेखा (Wilom)  r1…r4
  ि की मात्रा  m1 m2 · ी  n1 · े ै (ो ौ)  e1 e2 · ु ू  u1 · बिंदी  b1…b4 · plain (no automatic swash)
Automatic (calt): the last letter of every word gets t3 unless the word ends in a marker that says otherwise.
"""
from __future__ import annotations

import io
import math
import re
from copy import deepcopy
from pathlib import Path

import numpy as np
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.basePen import BasePen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot
from PIL import Image, ImageDraw

STYLES = {
    # tails, hanging from the stem's foot
    "t1": ("tail", "लंबी पूँछ", 0x1CD0), "t2": ("tail", "Loop", 0x1CD1), "t3": ("tail", "दाएँ swash", 0x1CD2),
    "t4": ("tail", "लटकन", 0x1CD4), "t5": ("tail", "S लहर", 0x1CD7), "t6": ("tail", "कुंडल", 0x1CD8),
    "t7": ("tail", "पत्ती", 0x1CD9), "t8": ("tail", "तलवार", 0x1CDA),
    # rising from the top of a stem (आ / ई की मात्रा)
    "a1": ("top", "बायाँ झंडा", 0x1CDB), "a2": ("top", "दायाँ झंडा", 0x1CDC), "a3": ("top", "ऊपर spiral", 0x1CDD),
    "a4": ("top", "ऊपर बूँद", 0x1CDE), "a5": ("top", "ऊपर पत्ती", 0x1CDF), "a6": ("top", "मोर पंख", 0x1CE0),
    # head line out to the left of the first letter (Alom) / to the right of the last (Wilom)
    "h1": ("hstart", "ब्रश घुमाव", 0x1CD5), "h2": ("hstart", "Spiral", 0x1CE2), "h3": ("hstart", "पत्ती", 0x1CE3), "h4": ("hstart", "लंबी लहर", 0x1CE4),
    "r1": ("hend", "ब्रश घुमाव", 0x1CE5), "r2": ("hend", "Spiral", 0x1CE6), "r3": ("hend", "पत्ती", 0x1CE7), "r4": ("hend", "लंबी लहर", 0x1CE8),
    # decorated matras and bindu
    "e1": ("e", "घुमावदार े", 0x1CED), "e2": ("e", "लंबी े", 0x1CF4),
    "m1": ("i", "ि कलगी", 0x1CF8), "m2": ("i", "ि पूँछ", 0x1CF9),
    "n1": ("ii", "ी कलगी", 0xA8E0), "u1": ("u", "ु swash", 0xA8E1),
    "b1": ("bindu", "हीरा", 0xA8E2), "b2": ("bindu", "तारा", 0xA8E3), "b3": ("bindu", "फूल", 0xA8E4), "b4": ("bindu", "दिल", 0xA8E5),
    "plain": ("plain", "सादा", 0x1CD6),
}
GROUPS = {"tail": "पूँछ", "top": "आ/ई ऊपर", "hstart": "शुरू की शिरोरेखा", "hend": "आख़िर की शिरोरेखा", "e": "े ै मात्रा",
          "i": "ि मात्रा", "ii": "ी मात्रा", "u": "ु ू मात्रा", "bindu": "बिंदी", "plain": "सादा"}
STEM_YES = set("खगघचजझञणतथधनऩपबभमयलळऴवशषसाीॻॼॾॿ")
STEM_NO = set("कङछटठडढदफरऱहऽ")


# ---------------- geometry ----------------
class FlatPen(BasePen):
    def __init__(self, gs):
        super().__init__(gs)
        self.polys, self.cur = [], []

    def _moveTo(self, p):
        self.cur = [p]

    def _lineTo(self, p):
        self.cur.append(p)

    def _curveToOne(self, p1, p2, p3):
        p0 = self.cur[-1]
        for i in range(1, 9):
            t = i / 8
            a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
            self.cur.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))

    def _qCurveToOne(self, p1, p2):
        p0 = self.cur[-1]
        for i in range(1, 7):
            t = i / 6
            self.cur.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0], (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]))

    def _closePath(self):
        if len(self.cur) > 2:
            self.polys.append(self.cur)
        self.cur = []

    _endPath = _closePath


def area(poly):
    return 0.5 * sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly)))


class Raster:
    """A glyph as a boolean array (scaled for any units-per-em); row 0 = top."""

    def __init__(self, gs, name, adv, k=1.0):
        self.S, self.TOP, self.BOT, self.X0 = 0.3 / k, 1300 * k, -700 * k, -600 * k
        pen = FlatPen(gs)
        gs[name].draw(pen)
        w = int((adv + 1200 * k) * self.S) + 4
        h = int((self.TOP - self.BOT) * self.S) + 4
        fill, holes = Image.new("1", (w, h), 0), Image.new("1", (w, h), 0)
        for poly in pen.polys:
            pts = [((x - self.X0) * self.S, (self.TOP - y) * self.S) for x, y in poly]
            (ImageDraw.Draw(fill) if area(poly) < 0 else ImageDraw.Draw(holes)).polygon(pts, fill=1)
        a = np.array(fill, dtype=bool) & ~np.array(holes, dtype=bool)
        if not a.any() and pen.polys:  # counter-clockwise outer contours
            a = np.array(holes, dtype=bool)
        self.a = a

    def yi(self, y):
        return int(round((self.TOP - y) * self.S))

    def xi(self, x):
        return int(round((x - self.X0) * self.S))

    def xs(self, i):
        return i / self.S + self.X0

    def ys(self, i):
        return self.TOP - i / self.S


def bez(p0, p1, p2, p3, n=24):
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def spiral(cx, cy, r, a0, turns, sign, shrink=0.55, n=40):
    return [(cx + r * (1 - shrink * i / n) * math.cos(a0 + sign * i / n * turns * 2 * math.pi),
             cy + r * (1 - shrink * i / n) * math.sin(a0 + sign * i / n * turns * 2 * math.pi)) for i in range(n + 1)]


def cw(poly):
    return poly if area(poly) < 0 else poly[::-1]


def stroke(center, widths):
    """Centre line + widths → one closed outline (clockwise, TrueType outer)."""
    pts = []
    for p in center:
        if not pts or math.dist(p, pts[-1]) > 1.5:
            pts.append(p)
    n = len(pts)
    ws = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(widths)), widths)
    L, R = [], []
    for i in range(n):
        a, b = pts[max(0, i - 1)], pts[min(n - 1, i + 1)]
        tx, ty = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(tx, ty) or 1
        nx, ny = -ty / ln, tx / ln
        L.append((pts[i][0] + nx * ws[i] / 2, pts[i][1] + ny * ws[i] / 2))
        R.append((pts[i][0] - nx * ws[i] / 2, pts[i][1] - ny * ws[i] / 2))
    return cw(L + R[::-1])


def blob(cx, cy, r, n=22):
    return cw([(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)])


def leaf(x, y, ang, length, width):
    """A pointed leaf starting at (x, y), pointing along ang."""
    pts = []
    for i in range(25):
        t = i / 24
        pts.append((t * length, math.sin(t * math.pi) * width / 2 * (1.15 - 0.3 * t)))
    for i in range(24, -1, -1):
        t = i / 24
        pts.append((t * length, -math.sin(t * math.pi) * width / 2 * (1.15 - 0.3 * t)))
    ca, sa = math.cos(ang), math.sin(ang)
    return cw([(x + px * ca - py * sa, y + px * sa + py * ca) for px, py in pts])


def taper(n, w0, w_mid, w_end, hold=0.35):
    return [w0 if t < 0.05 else (w_mid + (w0 - w_mid) * max(0, 1 - (t - 0.05) / hold) if t < hold else w_end + (w_mid - w_end) * (1 - (t - hold) / (1 - hold)))
            for t in np.linspace(0, 1, n)]


def swell(n, w0, wmax, w_end, peak=0.45):
    return [w0 + (wmax - w0) * math.sin(min(1, t / peak) * math.pi / 2) if t < peak else wmax + (w_end - wmax) * ((t - peak) / (1 - peak))
            for t in np.linspace(0, 1, n)]


def flipx(polys):
    return [cw([(-x, y) for x, y in p]) for p in polys]


def flipy(polys):
    return [cw([(x, -y) for x, y in p]) for p in polys]


# ---------------- the ornaments (local coordinates: anchor at 0,0) ----------------
def tail(kind, U, sw):
    """Hangs from the foot of a stem; starts a little inside the stem so the join never shows."""
    w0, y0 = sw * 0.92, U * 0.16
    c = [(0, y0), (0, U * 0.06)]
    if kind == "t1":
        c += bez((0, -U * 0.04), (0, -U * 0.42), (-U * 0.14, -U * 0.56), (-U * 0.55, -U * 0.56))[1:]
        c += bez(c[-1], (-U * 1.05, -U * 0.56), (-U * 1.55, -U * 0.50), (-U * 1.70, -U * 0.30))[1:]
        c += spiral(-U * 1.56, -U * 0.24, U * 0.14, math.pi - 0.4, 0.85, -1)[1:]
        return [stroke(c, taper(len(c), w0, w0 * 0.75, sw * 0.16, 0.35)), blob(*c[-1], sw * 0.3)]
    if kind == "t2":
        c += bez((0, -U * 0.04), (0, -U * 0.22), (U * 0.01, -U * 0.38), (U * 0.02, -U * 0.48))[1:]
        c += bez(c[-1], (U * 0.04, -U * 0.70), (U * 0.36, -U * 0.78), (U * 0.28, -U * 0.98))[1:]
        c += bez(c[-1], (U * 0.20, -U * 1.16), (-U * 0.24, -U * 1.10), (-U * 0.12, -U * 0.84))[1:]
        c += bez(c[-1], (-U * 0.02, -U * 0.64), (-U * 0.30, -U * 0.96), (-U * 1.15, -U * 0.86))[1:]
        return [stroke(c, taper(len(c), w0, w0 * 0.8, sw * 0.18, 0.5)), blob(*c[-1], sw * 0.3)]
    if kind == "t3":
        c += bez((0, -U * 0.04), (-U * 0.04, -U * 0.50), (U * 0.50, -U * 0.56), (U * 1.00, -U * 0.28))[1:]
        c += spiral(U * 0.92, -U * 0.10, U * 0.16, -math.pi / 2 + 0.5, 0.9, 1)[1:]
        return [stroke(c, taper(len(c), w0, w0 * 0.62, sw * 0.18)), blob(*c[-1], sw * 0.28)]
    if kind == "t4":
        c += bez((0, -U * 0.04), (U * 0.02, -U * 0.40), (U * 0.06, -U * 0.55), (U * 0.16, -U * 0.66))[1:]
        return [stroke(c, taper(len(c), w0, w0 * 0.7, sw * 0.35, 0.45)), blob(*c[-1], sw * 0.55)]
    if kind == "t5":  # S लहर: down, sweeps right, back left, ends in a curl
        c += bez((0, -U * 0.04), (0, -U * 0.36), (U * 0.42, -U * 0.36), (U * 0.42, -U * 0.62))[1:]
        c += bez(c[-1], (U * 0.42, -U * 0.92), (-U * 0.30, -U * 0.86), (-U * 0.62, -U * 0.70))[1:]
        c += spiral(-U * 0.62, -U * 0.56, U * 0.14, -math.pi / 2, 0.9, -1)[1:]
        return [stroke(c, taper(len(c), w0, w0 * 0.72, sw * 0.16, 0.4)), blob(*c[-1], sw * 0.28)]
    if kind == "t6":  # कुंडल: down into a big spiral
        c += bez((0, -U * 0.04), (0, -U * 0.30), (-U * 0.02, -U * 0.36), (-U * 0.06, -U * 0.44))[1:]
        c += spiral(-U * 0.30, -U * 0.48, U * 0.26, -0.15, 1.6, -1, shrink=0.7, n=70)[1:]
        return [stroke(c, taper(len(c), w0, w0 * 0.7, sw * 0.18, 0.3)), blob(*c[-1], sw * 0.26)]
    if kind == "t7":  # पत्ती: curves down-left, opens into a leaf
        c += bez((0, -U * 0.04), (0, -U * 0.40), (-U * 0.18, -U * 0.52), (-U * 0.50, -U * 0.52))[1:]
        end = c[-1]
        return [stroke(c, taper(len(c), w0, w0 * 0.65, sw * 0.35, 0.4)), leaf(end[0] + sw * 0.1, end[1], math.pi + 0.25, U * 0.55, U * 0.24)]
    if kind == "t8":  # तलवार: a long blade to a point, with a small guard
        c += bez((0, -U * 0.04), (U * 0.02, -U * 0.50), (-U * 0.04, -U * 0.90), (-U * 0.16, -U * 1.22))[1:]
        ws = [w0 * (1.0 - 0.15 * t) if t < 0.7 else w0 * 0.85 * (1 - (t - 0.7) / 0.3) + 1 for t in np.linspace(0, 1, len(c))]
        guard = stroke([(-U * 0.22, -U * 0.10), (U * 0.22, -U * 0.10)], [sw * 0.45, sw * 0.45])
        return [stroke(c, ws), guard, blob(-U * 0.22, -U * 0.10, sw * 0.3), blob(U * 0.22, -U * 0.10, sw * 0.3)]
    raise ValueError(kind)


def top(kind, U, sw):
    """Rises from the top of a stem (आ / ई) above the head line."""
    w0, y0 = sw * 0.9, -U * 0.14
    c = [(0, y0), (0, -U * 0.04)]
    if kind == "a1":  # झंडा बाएँ
        c += bez((0, U * 0.02), (0, U * 0.36), (-U * 0.06, U * 0.52), (-U * 0.30, U * 0.52))[1:]
        c += spiral(-U * 0.30, U * 0.38, U * 0.14, math.pi / 2, 0.9, 1)[1:]
        return [stroke(c, taper(len(c), w0, w0 * 0.7, sw * 0.2, 0.4)), blob(*c[-1], sw * 0.3)]
    if kind == "a2":  # झंडा दाएँ
        return flipx(top("a1", U, sw))
    if kind == "a3":  # spiral
        c += bez((0, U * 0.02), (0, U * 0.30), (U * 0.05, U * 0.40), (U * 0.18, U * 0.46))[1:]
        c += spiral(U * 0.20, U * 0.62, U * 0.16, -math.pi / 2, 1.5, 1, shrink=0.7, n=60)[1:]
        return [stroke(c, taper(len(c), w0, w0 * 0.7, sw * 0.2, 0.35)), blob(*c[-1], sw * 0.24)]
    if kind == "a4":  # बूँद
        c += [(0, U * 0.18), (0, U * 0.26)]
        return [stroke(c, [w0, w0 * 0.8, w0 * 0.45, w0 * 0.4]), blob(0, U * 0.36, sw * 0.62)]
    if kind == "a5":  # पत्ती
        c += bez((0, U * 0.02), (0, U * 0.18), (U * 0.02, U * 0.24), (U * 0.05, U * 0.30))[1:]
        return [stroke(c, taper(len(c), w0, w0 * 0.75, sw * 0.4, 0.5)), leaf(U * 0.04, U * 0.28, math.pi / 2 + 0.35, U * 0.55, U * 0.26)]
    if kind == "a6":  # मोर पंख: a feather — stalk, eye, dot
        c += bez((0, U * 0.02), (U * 0.02, U * 0.30), (U * 0.12, U * 0.48), (U * 0.20, U * 0.60))[1:]
        ell = lambda rx, ry: [(U * 0.22 + rx * math.cos(a) * math.cos(0.5) - ry * math.sin(a) * math.sin(0.5),
                               U * 0.80 + rx * math.cos(a) * math.sin(0.5) + ry * math.sin(a) * math.cos(0.5)) for a in np.linspace(0, 2 * math.pi, 44, endpoint=False)]
        outer = cw(ell(U * 0.19, U * 0.28))
        inner = cw(ell(U * 0.11, U * 0.18))[::-1]               # counter-clockwise = hole
        return [stroke(c, taper(len(c), w0, w0 * 0.6, sw * 0.3, 0.5)), outer, inner, blob(U * 0.22, U * 0.80, U * 0.06)]
    raise ValueError(kind)


def hstart(kind, U, ht, sw):
    """Continues the head line out to the LEFT of the first letter (anchor = head line's left end)."""
    wmax = max(ht * 1.9, sw * 0.95)
    if kind == "h1":  # ब्रश घुमाव ऊपर
        c = [(U * 0.12, 0)] + bez((-U * 0.10, 0), (-U * 0.45, -ht * 0.2), (-U * 0.80, U * 0.02), (-U * 0.86, U * 0.30))[1:]
        c += bez(c[-1], (-U * 0.90, U * 0.62), (-U * 0.30, U * 0.70), (-U * 0.22, U * 0.44))[1:]
        c += spiral(-U * 0.40, U * 0.40, U * 0.17, 0.2, 0.75, -1, shrink=0.5)[1:]
        return [stroke(c, swell(len(c), ht * 1.05, wmax, ht * 0.3)), blob(*c[-1], max(ht * 0.55, sw * 0.3))]
    if kind == "h2":  # spiral नीचे
        c = [(U * 0.12, 0)] + bez((-U * 0.10, 0), (-U * 0.40, 0), (-U * 0.70, -U * 0.02), (-U * 0.80, -U * 0.22))[1:]
        c += spiral(-U * 0.62, -U * 0.24, U * 0.18, math.pi, 1.3, 1, shrink=0.65, n=50)[1:]
        return [stroke(c, swell(len(c), ht * 1.05, wmax * 0.9, ht * 0.3, 0.35)), blob(*c[-1], max(ht * 0.5, sw * 0.26))]
    if kind == "h3":  # पत्ती
        c = [(U * 0.12, 0)] + bez((-U * 0.10, 0), (-U * 0.30, 0), (-U * 0.45, U * 0.02), (-U * 0.55, U * 0.06))[1:]
        return [stroke(c, swell(len(c), ht * 1.05, ht * 1.3, ht * 0.7, 0.5)), leaf(-U * 0.52, U * 0.06, math.pi + 0.3, U * 0.62, U * 0.28)]
    if kind == "h4":  # लंबी लहर + बूँद
        c = [(U * 0.12, 0)] + [(-U * 1.4 * t, math.sin(t * math.pi * 2) * U * 0.10 * t) for t in np.linspace(0.01, 1, 60)]
        c += bez(c[-1], (-U * 1.5, U * 0.12), (-U * 1.5, U * 0.30), (-U * 1.36, U * 0.34))[1:]
        return [stroke(c, taper(len(c), ht * 1.05, ht * 0.9, ht * 0.25, 0.5)), blob(*c[-1], max(ht * 0.55, sw * 0.28))]
    raise ValueError(kind)


def hend(kind, U, ht, sw):
    """Continues the head line out to the RIGHT of the last letter (anchor = head line's right end)."""
    return flipx(hstart("h" + kind[1], U, ht, sw))


def tip_curl(tip, direction, U, w, sign, size=1.0, drop=True):
    """From a matra's tip, carry on along `direction` and roll into a spiral."""
    dx, dy = direction
    ln = math.hypot(dx, dy) or 1
    dx, dy = dx / ln, dy / ln
    L = U * 0.32 * size
    p1 = (tip[0] + dx * L, tip[1] + dy * L)
    c = [(tip[0] - dx * w * 0.8, tip[1] - dy * w * 0.8), tip, p1]
    ang = math.atan2(dy, dx) - sign * math.pi / 2
    r = U * 0.13 * size
    cx, cy = p1[0] - math.cos(ang) * r, p1[1] - math.sin(ang) * r
    c += spiral(cx, cy, r, ang, 0.95, sign, shrink=0.6, n=36)[1:]
    out = [stroke(c, taper(len(c), w, w * 0.8, max(2, w * 0.2), 0.35))]
    if drop:
        out.append(blob(*c[-1], w * 0.4))
    return out


def bindu_shape(kind, cx, cy, r):
    if kind == "b1":  # हीरा
        return [cw([(cx, cy + r * 1.35), (cx + r, cy), (cx, cy - r * 1.35), (cx - r, cy)])]
    if kind == "b2":  # तारा
        pts = []
        for i in range(10):
            rr = r * 1.35 if i % 2 == 0 else r * 0.58
            a = math.pi / 2 + i * math.pi / 5
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        return [cw(pts)]
    if kind == "b3":  # फूल
        return [blob(cx + r * 0.62 * math.cos(a), cy + r * 0.62 * math.sin(a), r * 0.5) for a in np.linspace(0, 2 * math.pi, 5, endpoint=False)] + [blob(cx, cy, r * 0.42)]
    if kind == "b4":  # दिल
        pts = []
        for t in np.linspace(0, 2 * math.pi, 60, endpoint=False):
            x = 16 * math.sin(t) ** 3
            y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
            pts.append((cx + x / 16 * r * 1.15, cy + y / 16 * r * 1.15))
        return [cw(pts)]
    raise ValueError(kind)


# ---------------- analysis ----------------
def closure(f, seeds):
    """Every glyph the seed glyphs can become through GSUB."""
    have = set(seeds)
    subs = []
    for lk in f["GSUB"].table.LookupList.Lookup:
        for st in lk.SubTable:
            t = lk.LookupType
            if t == 7:
                t, st = st.ExtensionLookupType, st.ExtSubTable
            subs.append((t, st))
    while True:
        n = len(have)
        for t, st in subs:
            if t == 1:
                have |= {v for k, v in st.mapping.items() if k in have}
            elif t == 2:
                for k, v in st.mapping.items():
                    if k in have:
                        have |= set(v)
            elif t == 3:
                for k, v in st.alternates.items():
                    if k in have:
                        have |= set(v)
            elif t == 4:
                for first, ligs in st.ligatures.items():
                    if first in have:
                        for lg in ligs:
                            if all(c in have for c in lg.Component):
                                have.add(lg.LigGlyph)
        if len(have) == n:
            return have


def _run_at(row, x):
    on = np.where(row)[0]
    if len(on) == 0:
        return None
    j = on[np.argmin(np.abs(on - x))]
    x0 = x1 = j
    while x0 - 1 >= 0 and row[x0 - 1]:
        x0 -= 1
    while x1 + 1 < len(row) and row[x1 + 1]:
        x1 += 1
    return x0, x1


class Font:
    def __init__(self, path: Path):
        self.f = TTFont(path)
        if "glyf" not in self.f:
            raise ValueError("सिर्फ़ TrueType (.ttf, glyf) fonts से कलाकार version बनता है — यह CFF/OTF font है")
        self.cm = self.f.getBestCmap()
        if 0x915 not in self.cm or 0x92A not in self.cm:
            raise ValueError("इस font में हिंदी (देवनागरी) अक्षर नहीं हैं")
        self.k = self.f["head"].unitsPerEm / 1000
        self.gs = self.f.getGlyphSet()
        self.gdef = self.f["GDEF"].table.GlyphClassDef.classDefs if "GDEF" in self.f and self.f["GDEF"].table.GlyphClassDef else {}
        if "GDEF" not in self.f or not self.f["GDEF"].table.GlyphClassDef:
            raise ValueError("इस font में GDEF table नहीं है")
        self._r = {}
        self.metrics()

    def raster(self, g):
        if g not in self._r:
            self._r[g] = Raster(self.gs, g, self.f["hmtx"][g][0], self.k)
        return self._r[g]

    def metrics(self):
        r = self.raster(self.cm[0x915])
        counts = r.a.sum(axis=1)
        top = int(np.argmax(counts))
        near = int(60 * self.k * r.S)
        keep = [top]
        for i in range(top + 1, top + near + 1):
            if counts[i] > counts[top] * 0.75:
                keep.append(i)
            else:
                break
        for i in range(top - 1, top - near - 1, -1):
            if counts[i] > counts[top] * 0.75:
                keep.append(i)
            else:
                break
        self.hy = r.ys((min(keep) + max(keep)) / 2)
        self.ht = max(20 * self.k, (max(keep) - min(keep) + 1) / r.S)
        self.sw = None
        st = self.stem(self.cm[0x92A])
        self.sw = st[1] if st else self.ht * 1.2
        self.U = self.hy

    def stem(self, g, loose=False):
        """Right-hand stem standing on the base line → (x at the foot, width) or None."""
        r = self.raster(g)
        a, hy, ht, sw = r.a, self.hy, self.ht, self.sw
        body = a[r.yi(hy - ht * 2): r.yi(hy * 0.03)]
        ink = np.where(body.any(axis=0))[0]
        if len(ink) == 0:
            return None
        xmin, xmax = ink.min(), ink.max()
        base_row = a[r.yi(hy * 0.05)]
        on = np.where(base_row[: xmax + 1])[0]
        if len(on) == 0:
            return None
        x0, x1 = _run_at(base_row, on.max())
        w_base = (x1 - x0 + 1) / r.S
        if loose:
            if sw and w_base > 2.8 * sw:
                x0, w_base = x1 - int(sw * r.S), sw
            return (r.xs((x0 + x1) / 2), max(w_base, (sw or w_base) * 0.5))
        if (x0 + x1) / 2 < xmin + (xmax - xmin) * 0.5 and (xmax - xmin) / r.S > hy * 0.5:
            return None
        if w_base > hy * 0.45 or (sw and not (0.3 * sw <= w_base <= 2.8 * sw)):
            return None
        if a[r.yi(-hy * 0.08), x0: x1 + 1].mean() > 0.3:
            return None
        cx, start, drift = (x0 + x1) / 2, (x0 + x1) / 2, 0.0
        for y in np.arange(hy * 0.05, hy - ht * 1.2, hy * 0.03):
            run = _run_at(a[r.yi(y)], cx)
            if run is None:
                return None
            c2 = (run[0] + run[1]) / 2
            if abs(c2 - cx) / r.S > hy * 0.12 or (run[1] - run[0] + 1) / r.S > hy * 0.6:
                return None
            cx = c2
            drift = max(drift, abs(cx - start) / r.S)
        if drift > hy * 0.45:
            return None
        return (r.xs((x0 + x1) / 2), w_base)

    def stem_top(self, g, foot_x):
        r = self.raster(g)
        run = _run_at(r.a[r.yi(self.hy - self.ht * 1.6)], r.xi(foot_x))
        return r.xs((run[0] + run[1]) / 2) if run else foot_x

    def head_ends(self, g):
        """(x of the head line's left end, x of its right end) — each None when the head line doesn't reach that edge."""
        r = self.raster(g)
        row = r.a[r.yi(self.hy)]
        ink = np.where(r.a.any(axis=0))[0]
        on = np.where(row)[0]
        if len(ink) == 0 or len(on) == 0:
            return None, None
        span = ink.max() - ink.min() + 1
        if (on.max() - on.min()) < 0.4 * span or row[on.min(): on.max() + 1].mean() < 0.7:
            return None, None
        left = r.xs(on.min()) if on.min() - ink.min() <= 0.08 * span else None
        right = r.xs(on.max()) if ink.max() - on.max() <= 0.08 * span else None
        return left, right

    def ink_points(self, g):
        r = self.raster(g)
        ys, xs = np.nonzero(r.a)
        return r, xs, ys


# ---------------- building ----------------
def set_names(font, family, bold):
    style = "Bold" if bold else "Regular"
    full, ps = (f"{family} Bold" if bold else family), f"{re.sub(r'[^A-Za-z0-9]', '', family)}-{style}"
    nt = font["name"]
    for rec in list(nt.names):
        if rec.nameID in (16, 17, 21, 22, 25):
            nt.removeNames(nameID=rec.nameID)
    for nid, val in ((1, family), (2, style), (4, full), (6, ps), (3, f"Vividora:{ps}"),
                     (0, "Calligraphy forms © Vividora Kalakar. Based on an SIL OFL 1.1 font — see licenses/."),
                     (13, "This Font Software is licensed under the SIL Open Font License, Version 1.1."), (14, "https://openfontlicense.org")):
        nt.setName(val, nid, 3, 1, 0x409)
        nt.setName(val, nid, 1, 0, 0)


def clone_gpos(f, pairs):
    """Clones get the same anchors / kerning as their source (bases and marks)."""
    if "GPOS" not in f:
        return
    for lk in f["GPOS"].table.LookupList.Lookup:
        for st in lk.SubTable:
            t = lk.LookupType
            if t == 9:
                t, st = st.ExtensionLookupType, st.ExtSubTable
            if t in (4, 5, 6):
                mc, ma = ("Mark1Coverage", "Mark1Array") if t == 6 else ("MarkCoverage", "MarkArray")
                cov = getattr(st, mc).glyphs
                arr = getattr(st, ma)
                idx = {g: i for i, g in enumerate(cov)}
                for src, dst in pairs:
                    if src in idx:
                        cov.append(dst)
                        arr.MarkRecord.append(deepcopy(arr.MarkRecord[idx[src]]))
                arr.MarkCount = len(arr.MarkRecord)
            if t == 4:
                cov = st.BaseCoverage.glyphs
                idx = {g: i for i, g in enumerate(cov)}
                for src, dst in pairs:
                    if src in idx:
                        cov.append(dst)
                        st.BaseArray.BaseRecord.append(deepcopy(st.BaseArray.BaseRecord[idx[src]]))
                st.BaseArray.BaseCount = len(st.BaseArray.BaseRecord)
            elif t == 6:
                cov = st.Mark2Coverage.glyphs
                idx = {g: i for i, g in enumerate(cov)}
                for src, dst in pairs:
                    if src in idx:
                        cov.append(dst)
                        st.Mark2Array.Mark2Record.append(deepcopy(st.Mark2Array.Mark2Record[idx[src]]))
                st.Mark2Array.Mark2Count = len(st.Mark2Array.Mark2Record)
            elif t == 1 and st.Format == 1:
                for src, dst in pairs:
                    if src in st.Coverage.glyphs:
                        st.Coverage.glyphs.append(dst)
            elif t == 2:
                if st.Format == 1:
                    idx = {g: i for i, g in enumerate(st.Coverage.glyphs)}
                    for src, dst in pairs:
                        if src in idx:
                            st.Coverage.glyphs.append(dst)
                            st.PairSet.append(deepcopy(st.PairSet[idx[src]]))
                    st.PairSetCount = len(st.PairSet)
                else:
                    c1, c2 = st.ClassDef1.classDefs, st.ClassDef2.classDefs
                    for src, dst in pairs:
                        if src in st.Coverage.glyphs:
                            st.Coverage.glyphs.append(dst)
                        if src in c1:
                            c1[dst] = c1[src]
                        if src in c2:
                            c2[dst] = c2[src]


def _shift_lookup_refs(obj, n0):
    stack = [obj]
    while stack:
        o = stack.pop()
        if isinstance(o, list):
            stack.extend(o)
            continue
        if not hasattr(o, "__dict__"):
            continue
        if type(o).__name__ in ("SubstLookupRecord", "PosLookupRecord", "LookupRecord") and hasattr(o, "LookupListIndex"):
            o.LookupListIndex += n0
        stack.extend(v for v in o.__dict__.values() if isinstance(v, list) or hasattr(v, "__dict__"))


def _merge_layout(f, tmp, tag, set_shift):
    if tag not in tmp:
        return
    t = tmp[tag].table
    if tag not in f:
        f[tag] = deepcopy(tmp[tag])
        return
    g = f[tag].table
    n0 = len(g.LookupList.Lookup)
    for lk in t.LookupList.Lookup:
        lk = deepcopy(lk)
        _shift_lookup_refs(lk, n0)
        if lk.LookupFlag & 0x10:
            lk.MarkFilteringSet += set_shift
        g.LookupList.Lookup.append(lk)
    g.LookupList.LookupCount = len(g.LookupList.Lookup)
    new = []
    for fr in t.FeatureList.FeatureRecord:
        nf = ot.FeatureRecord()
        nf.FeatureTag = fr.FeatureTag
        nf.Feature = ot.Feature()
        nf.Feature.FeatureParams = None
        nf.Feature.LookupListIndex = [i + n0 for i in fr.Feature.LookupListIndex]
        nf.Feature.LookupCount = len(nf.Feature.LookupListIndex)
        new.append(nf)
    old = g.FeatureList.FeatureRecord
    allf = old + new
    order = sorted(range(len(allf)), key=lambda i: (allf[i].FeatureTag, i))
    remap = {o: n for n, o in enumerate(order)}
    g.FeatureList.FeatureRecord = [allf[i] for i in order]
    g.FeatureList.FeatureCount = len(allf)
    added = [remap[len(old) + k] for k in range(len(new))]

    def fix(ls):
        if ls is None:
            return
        ls.FeatureIndex = sorted([remap[i] for i in ls.FeatureIndex] + added)
        ls.FeatureCount = len(ls.FeatureIndex)
        if ls.ReqFeatureIndex != 0xFFFF:
            ls.ReqFeatureIndex = remap[ls.ReqFeatureIndex]
    for sr in g.ScriptList.ScriptRecord:
        fix(sr.Script.DefaultLangSys)
        for lr in sr.Script.LangSysRecord:
            fix(lr.LangSys)
    if getattr(g, "FeatureVariations", None):
        raise ValueError("FeatureVariations वाले fonts अभी नहीं चलते")


def merge_features(f, fea):
    """Compile `fea` on a copy, then append its lookups / features / mark sets to the font (its own shaping stays)."""
    buf = io.BytesIO()
    f.save(buf)
    tmp = TTFont(io.BytesIO(buf.getvalue()))
    addOpenTypeFeaturesFromString(tmp, fea, tables=["GSUB", "GPOS", "GDEF"])
    gd = f["GDEF"].table
    tsets = getattr(tmp["GDEF"].table, "MarkGlyphSetsDef", None)
    shift = 0
    if tsets and tsets.Coverage:
        if not getattr(gd, "MarkGlyphSetsDef", None):
            gd.MarkGlyphSetsDef = ot.MarkGlyphSetsDef()
            gd.MarkGlyphSetsDef.MarkSetTableFormat = 1
            gd.MarkGlyphSetsDef.Coverage = []
        shift = len(gd.MarkGlyphSetsDef.Coverage)
        gd.MarkGlyphSetsDef.Coverage += deepcopy(tsets.Coverage)
        gd.MarkGlyphSetsDef.MarkSetCount = len(gd.MarkGlyphSetsDef.Coverage)
        gd.Version = max(gd.Version, 0x00010002)
    for tag in ("GSUB", "GPOS"):
        _merge_layout(f, tmp, tag, shift)


def build(src: Path, family: str, out: Path, progress=None) -> dict:
    """src TrueType Devanagari font → `out`, a Kalakar font named `family` (Bold kept when the source is bold)."""
    K = Font(src)
    f, k = K.f, K.k
    bold = f["OS/2"].usWeightClass >= 600
    U, ht, sw, hy = K.U, K.ht, K.sw, K.hy
    gdef, cm = K.gdef, K.cm
    rev = {}
    for u_, g in cm.items():
        rev.setdefault(g, chr(u_))
    deva = closure(f, {cm[u_] for u_ in cm if 0x900 <= u_ <= 0x97F or 0xA8E0 <= u_ <= 0xA8FF})
    marks = {g for g, c in gdef.items() if c == 3}
    glyf, hmtx = f["glyf"], f["hmtx"]

    # 1) anchors on every letter
    tail_a, top_a, hs_a, he_a = {}, {}, {}, {}
    letters = sorted((g for g in deva if g not in marks and g not in (".notdef", "space") and hmtx[g][0] >= 80 * k), key=f.getGlyphID)
    for i, g in enumerate(letters):
        if progress and i % 80 == 0:
            progress(f"अक्षर पढ़ रहा है {i}/{len(letters)}")
        ch = rev.get(g)
        st = None if ch in STEM_NO else K.stem(g)
        if st is None and ch in STEM_YES:
            st = K.stem(g, loose=True)
        if st:
            tail_a[g] = (st[0], 0)
            if ch in ("ा", "ी") or g in (cm.get(0x93E), cm.get(0x940)):
                top_a[g] = (K.stem_top(g, st[0]), hy + ht / 2)
        left, right = K.head_ends(g)
        if left is not None:
            hs_a[g] = (left, hy)
        if right is not None:
            he_a[g] = (right, hy)

    def put(name, polys, adv=0, cls=3):
        pen = TTGlyphPen(None)
        for p in polys:
            pen.moveTo(tuple(map(round, p[0])))
            for q in p[1:]:
                pen.lineTo(tuple(map(round, q)))
            pen.closePath()
        gl = pen.glyph()
        gl.recalcBounds(glyf)
        glyf[name] = gl
        hmtx[name] = (adv, getattr(gl, "xMin", 0))
        if "vmtx" in f:
            f["vmtx"][name] = (f["head"].unitsPerEm, 0)
        gdef[name] = cls

    # 2) ornaments + markers
    for sid, (grp, _, cp) in STYLES.items():
        name = f"vd.{sid}"
        if grp == "tail":
            put(name, tail(sid, U, sw))
        elif grp == "top":
            put(name, top(sid, U, sw))
        elif grp == "hend":
            put(name, hend(sid, U, ht, sw))
        else:
            put(name, [])                                   # marker only (head start, matras, bindu, plain)
        if grp == "hstart":
            put(f"vd.orn.{sid}", hstart(sid, U, ht, sw))    # inserted after the first letter by GSUB
        for t in f["cmap"].tables:
            if t.isUnicode() and (t.format == 12 or (t.format == 4 and cp <= 0xFFFF)):
                t.cmap[cp] = name
    put("vd.null", [])

    # 3) decorated matras / bindu (copies of the matra glyphs)
    pairs = []

    def clone(src, name, extra, replace=False):
        rec = DecomposingRecordingPen(K.gs)
        K.gs[src].draw(rec)
        pen = TTGlyphPen(None)
        if not replace:
            rec.replay(pen)
        for p in extra:
            pen.moveTo(tuple(map(round, p[0])))
            for q in p[1:]:
                pen.lineTo(tuple(map(round, q)))
            pen.closePath()
        gl = pen.glyph()
        gl.recalcBounds(glyf)
        glyf[name] = gl
        hmtx[name] = (hmtx[src][0], getattr(gl, "xMin", 0))
        if "vmtx" in f:
            f["vmtx"][name] = f["vmtx"][src]
        gdef[name] = gdef.get(src, 3) or 3
        pairs.append((src, name))

    def group_of(cps):
        seeds = {cm[c] for c in cps if c in cm}
        return sorted(closure(f, seeds) & (deva | seeds), key=f.getGlyphID) if seeds else []

    def stroke_w(r, xs, ys):
        return max(sw * 0.45, min(sw, (len(xs) / max(1, (ys.max() - ys.min() + 1))) / r.S * 0.6))

    deco = {"e": {}, "i": {}, "ii": {}, "u": {}, "bindu": {}}
    for g in group_of([0x947, 0x948]):
        if g not in marks:
            continue
        r, xs, ys = K.ink_points(g)
        if len(xs) < 5:
            continue
        j = int(np.argmin(ys * 1.0 + xs * 0.6))                   # top-left tip
        tip = (r.xs(xs[j]), r.ys(ys[j]))
        w = stroke_w(r, xs, ys)
        cx = r.xs(xs.mean())
        clone(g, f"{g}.e1", tip_curl(tip, (tip[0] - cx - U * 0.05, U * 0.25), U, w * 1.15, 1, size=1.35))
        clone(g, f"{g}.e2", tip_curl(tip, (-U * 0.25, U * 0.35), U, w, -1, size=1.6))
        deco["e"][g] = ("e1", "e2")
    for g in group_of([0x93F]):
        if g in marks:
            continue
        r, xs, ys = K.ink_points(g)
        if len(xs) < 5:
            continue
        j = int(np.argmin(ys))                                      # top of the loop
        tip = (r.xs(xs[j]), r.ys(ys[j]))
        w = stroke_w(r, xs, ys)
        parts = {"m1": tip_curl(tip, (-U * 0.18, U * 0.30), U, w * 1.15, 1, size=1.5)}
        lx = r.xs(xs[ys == ys.max()].min())                          # foot of its stem (left)
        foot = K.stem(g, loose=True)
        fx = foot[0] if foot else lx
        parts["m2"] = [cw([(x + fx, y) for x, y in p]) for p in tail("t1", U, sw)]
        for sid, ex in parts.items():
            clone(g, f"{g}.{sid}", ex)
        deco["i"][g] = tuple(parts)
    for g in group_of([0x940]):
        if g in marks:
            continue
        r, xs, ys = K.ink_points(g)
        j = int(np.argmin(ys))
        tip = (r.xs(xs[j]), r.ys(ys[j]))
        clone(g, f"{g}.n1", tip_curl(tip, (U * 0.18, U * 0.30), U, stroke_w(r, xs, ys) * 1.15, -1, size=1.5))
        deco["ii"][g] = ("n1",)
    for g in group_of([0x941, 0x942]):
        if g not in marks:
            continue
        r, xs, ys = K.ink_points(g)
        if len(xs) < 5:
            continue
        j = int(np.argmax(ys * 1.0 - xs * 0.4))                    # bottom-left tip
        tip = (r.xs(xs[j]), r.ys(ys[j]))
        clone(g, f"{g}.u1", tip_curl(tip, (-U * 0.25, -U * 0.15), U, stroke_w(r, xs, ys), -1, size=1.2))
        deco["u"][g] = ("u1",)
    for g in group_of([0x902]):
        if g not in marks:
            continue
        r, xs, ys = K.ink_points(g)
        if len(xs) < 3:
            continue
        cx, cy = r.xs((xs.min() + xs.max()) / 2), r.ys((ys.min() + ys.max()) / 2)
        rad = max(max((xs.max() - xs.min()), (ys.max() - ys.min())) / r.S / 2 * 1.9, sw * 0.75)
        for sid in ("b1", "b2", "b3", "b4"):
            clone(g, f"{g}.{sid}", bindu_shape(sid, cx, cy, rad), replace=True)
        deco["bindu"][g] = ("b1", "b2", "b3", "b4")

    f.setGlyphOrder(list(dict.fromkeys(glyf.glyphOrder)))
    clone_gpos(f, pairs)
    post = f["post"]
    if post.formatType != 2:
        post.formatType = 2.0
        post.extraNames, post.mapping = [], {}
    f["cmap"].tables = [t for t in f["cmap"].tables if t.format != 14]

    # 4) features
    G = lambda xs: "[" + " ".join("\\" + x for x in xs) + "]"
    gid = f.getGlyphID
    ids = lambda grp: [s for s, v in STYLES.items() if v[0] == grp]
    MK = [f"vd.{s}" for s in STYLES]
    MKT = [f"vd.{s}" for s in STYLES if STYLES[s][0] in ("tail", "top", "hend", "plain")]
    let = sorted({g for g in deva if g not in marks} | {cm[u_] for u_ in cm if chr(u_).isalnum() and u_ < 0x250}, key=gid)
    let = [g for g in let if g in glyf.glyphs and not g.startswith("vd.")]
    T = sorted(tail_a, key=gid)
    I = sorted(hs_a, key=gid)
    fea = ["languagesystem DFLT dflt;", "languagesystem deva dflt;", "languagesystem dev2 dflt;"]
    fea.append(f"@VDLET = {G(let)};")
    fea.append(f"@VDMK = {G(MK)};")
    fea.append(f"@VDMKT = {G(MKT)};")
    fea.append(f"@VDT = {G(T)};")
    # automatic: the last letter of a word gets the right swash (an inserted t3 ornament)
    fea.append("lookup vdInsT3 { " + " ".join(f"sub \\{g} by \\{g} \\vd.t3;" for g in T) + " } vdInsT3;")
    fea.append("lookup vdFinal { lookupflag UseMarkFilteringSet @VDMKT; ignore sub @VDT' @VDLET; ignore sub @VDT' @VDMKT; sub @VDT' lookup vdInsT3; } vdFinal;")
    # head line out to the left: insert the ornament right after the word's first letter
    MKH = [f"vd.{s}" for s in ids("hstart")]
    fea.append(f"@VDMKH = {G(MKH)};")
    fea.append(f"@VDI = {G(I)};")
    fea.append("@VDB = " + G([g for g in let]) + ";")
    for s in ids("hstart"):
        fea.append(f"lookup vdIns_{s} {{ " + " ".join(f"sub \\{g} by \\{g} \\vd.orn.{s};" for g in I) + f" }} vdIns_{s};")
    rules = []
    for s in ids("hstart"):
        for nb in range(0, 4):
            rules.append(f"sub @VDI' lookup vdIns_{s} " + "@VDB " * nb + f"\\vd.{s};")
    fea.append("lookup vdHead { lookupflag UseMarkFilteringSet @VDMKH; ignore sub @VDLET @VDI'; " + " ".join(rules) + " } vdHead;")
    # decorated matras / bindu, picked by their marker
    dl = []
    for grp, table in deco.items():
        if not table:
            continue
        srcs = sorted(table, key=gid)
        for s in sorted({x for v in table.values() for x in v}):
            have = [g for g in srcs if s in table[g]]
            if not have:
                continue
            if grp in ("i", "ii"):           # base glyphs: skip marks, allow the rest of the cluster in between
                fea.append(f"@VDS_{s} = {G(have)};")
                for nb in range(0, 4):
                    dl.append(("base", f"sub @VDS_{s}' " + "@VDB " * nb + f"\\vd.{s} by {G([g + '.' + s for g in have])};"))
            else:                              # marks: allow other marks / markers in between
                fea.append(f"@VDS_{s} = {G(have)};")
                for nm in range(0, 4):
                    dl.append(("mark", f"sub @VDS_{s}' " + "@VDANYM " * nm + f"\\vd.{s} by {G([g + '.' + s for g in have])};"))
    allmarks = sorted(set(marks) | set(MK) | {n for _, n in pairs if gdef.get(n) == 3}, key=lambda x: gid(x) if x in glyf.glyphs else 0)
    allmarks = [g for g in allmarks if g in glyf.glyphs]
    fea.append(f"@VDANYM = {G(allmarks)};")
    MKM = [f"vd.{s}" for s in STYLES if STYLES[s][0] in ("e", "i", "ii", "u", "bindu")]
    fea.append(f"@VDMKM = {G(MKM)};")
    if any(k_ == "base" for k_, _ in dl):
        fea.append("lookup vdDecoB { lookupflag UseMarkFilteringSet @VDMKM; " + " ".join(r_ for k_, r_ in dl if k_ == "base") + " } vdDecoB;")
    if any(k_ == "mark" for k_, _ in dl):
        fea.append("lookup vdDecoM { " + " ".join(r_ for k_, r_ in dl if k_ == "mark") + " } vdDecoM;")
    feats = ["vdFinal", "vdHead"] + (["vdDecoB"] if any(k_ == "base" for k_, _ in dl) else []) + (["vdDecoM"] if any(k_ == "mark" for k_, _ in dl) else [])
    fea.append("feature calt { " + " ".join(f"lookup {x};" for x in feats) + " } calt;")
    # anchors (GPOS mark-to-base): ornaments hang from each letter's own stem / head line
    for s in ids("tail"):
        fea.append(f"markClass \\vd.{s} <anchor 0 0> @VDTAIL;")
    for s in ids("top"):
        fea.append(f"markClass \\vd.{s} <anchor 0 0> @VDTOP;")
    for s in ids("hstart"):
        fea.append(f"markClass \\vd.orn.{s} <anchor 0 0> @VDHS;")
    for s in ids("hend"):
        fea.append(f"markClass \\vd.{s} <anchor 0 0> @VDHE;")
    pb = []
    for g in sorted(set(tail_a) | set(top_a) | set(hs_a) | set(he_a), key=gid):
        parts = []
        for table, cls in ((tail_a, "@VDTAIL"), (top_a, "@VDTOP"), (hs_a, "@VDHS"), (he_a, "@VDHE")):
            if g in table:
                x, y = table[g]
                parts.append(f"<anchor {round(x)} {round(y)}> mark {cls}")
        pb.append(f"pos base \\{g} " + " ".join(parts) + ";")
    fea.append("lookup vdAttach { " + " ".join(pb) + " } vdAttach;")
    fea.append("feature mark { lookup vdAttach; } mark;")
    fea.append("feature blwm { lookup vdAttach; } blwm;")
    fea.append("feature abvm { lookup vdAttach; } abvm;")
    # an ornament after a letter that has no place for it disappears instead of floating
    hide, hide_cls = [], []
    for cls, table, styles in (("@VDTAIL", tail_a, ids("tail")), ("@VDTOP", top_a, ids("top")), ("@VDHE", he_a, ids("hend"))):
        no = [g for g in let if g not in table]
        if not no:
            continue
        name = cls.strip("@") + "NO"
        hide_cls.append(f"@{name} = {G(no)};")
        orn = G([f"vd.{s}" for s in styles])
        for nm in range(0, 3):
            hide.append(f"sub @{name} " + "@VDANYM " * nm + f"{orn}' by \\vd.null;")
    fea.insert(fea.index(next(x for x in fea if x.startswith("feature calt"))),
               "\n".join(hide_cls) + "\nlookup vdHide { " + " ".join(hide) + " } vdHide;")
    fea[fea.index(next(x for x in fea if x.startswith("feature calt")))] = "feature calt { " + " ".join(f"lookup {x};" for x in feats + ["vdHide"]) + " } calt;"
    if progress:
        progress("नियम जोड़ रहा है…")
    merge_features(f, "\n".join(fea))

    # room above / below for the ornaments
    os2, hh = f["OS/2"], f["hhea"]
    desc, asc = int(U * 1.3 + sw), int(hy + U * 1.0)
    os2.usWinDescent = max(os2.usWinDescent, desc)
    os2.usWinAscent = max(os2.usWinAscent, asc)
    hh.descent = min(hh.descent, -desc)
    hh.ascent = max(hh.ascent, asc)
    os2.sTypoDescender = min(os2.sTypoDescender, -desc)
    # English letters in the same font get their swash copies too (engine/swash.py, variation selectors)
    try:
        from .swash import add_latin
        latin = add_latin(f, progress)
    except Exception:  # noqa: BLE001 — a font with odd Latin glyphs still becomes a Kalakar font
        latin = {}
    set_names(f, family, bold)
    if progress:
        progress("font save हो रहा है…")
    f.save(out)
    return {"stems": len(tail_a), "heads": len(hs_a), "ends": len(he_a), "matras": {k_: len(v) for k_, v in deco.items()},
            "glyphs": len(f.getGlyphOrder()), "bold": bold, "latin": latin}


def markers() -> dict:
    """For the Studio: style id → {group, label, char}."""
    return {s: {"group": g, "label": l, "char": chr(cp)} for s, (g, l, cp) in STYLES.items()}
