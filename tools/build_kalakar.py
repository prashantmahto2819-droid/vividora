"""Vividora Kalakar — calligraphic Hindi font families with swash letters, built from free (OFL) Devanagari fonts.

  python3 tools/build_kalakar.py            (reads server/fonts/*.ttf, writes server/fonts/Vividora*.ttf + catalog entries)

What it adds to every base font (renamed — OFL allows modified versions under a new name):
  • For every letter / matra / conjunct with a standing stem (प त म न स ा ी क्ष …): 4 swash forms of that letter —
      .t1 पूँछ  (tail curling back under the word)   .t2 loop   .t3 swash to the right   .t4 short hook with a drop
  • For every letter whose head line starts at its left edge: .i1 — the head line runs out to the left and curls.
  • Automatic (OpenType 'calt', works in browsers, the canvas and the video renderer):
      the last letter of every word gets the .t3 swash, the first letter of every word gets the .i1 curl.
  • By hand: a variation selector after a letter picks its form (Unicode variation sequences, cmap 14):
      VS1 (U+FE00) .t1 · VS2 .t2 · VS3 .t3 · VS4 .t4 · VS5 .i1 · VS15 plain (no automatic swash).
The swash is a real outline in the font, joined to the letter's own stem, so it scales, outlines and fills like the letter.
"""
from __future__ import annotations

import io
import json
import math
import re
import sys
from copy import deepcopy
from pathlib import Path

import numpy as np
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.basePen import BasePen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables import otTables as ot
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "server" / "fonts"
FAMILIES = [  # base file, new family, Hindi name, style note
    ("Tillana-Regular.ttf", "Vividora Mayur", "मयूर", "calligraphy"),
    ("Tillana-Bold.ttf", "Vividora Mayur", "मयूर", "calligraphy"),
    ("Amita-Regular.ttf", "Vividora Rekha", "रेखा", "calligraphy"),
    ("Amita-Bold.ttf", "Vividora Rekha", "रेखा", "calligraphy"),
    ("Kalam-Regular.ttf", "Vividora Lekhni", "लेखनी", "handwriting"),
    ("Kalam-Bold.ttf", "Vividora Lekhni", "लेखनी", "handwriting"),
    ("RozhaOne-Regular.ttf", "Vividora Shahi", "शाही", "display"),
    ("YatraOne-Regular.ttf", "Vividora Toofan", "तूफ़ान", "display"),
]
# invisible markers that pick a letter's form: Vedic signs (never used in Hindi text) drawn as nothing in these fonts.
# The marker goes at the END of the letter cluster (प्र॒…), so conjuncts and matras keep shaping normally.
MARK = {"t1": 0x1CD0, "t2": 0x1CD1, "t3": 0x1CD2, "t4": 0x1CD4, "i1": 0x1CD5, "plain": 0x1CD6}
S = 0.3  # raster scale px / font unit (analysis only)


# ---------------- geometry helpers ----------------
class FlatPen(BasePen):
    """Outline → list of polygons (font units)."""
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
            a = (1 - t) ** 3; b = 3 * (1 - t) ** 2 * t; c = 3 * (1 - t) * t * t; d = t ** 3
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
    """A glyph as a boolean array; row 0 = y TOP, col 0 = x X0 (font units)."""
    TOP, BOT, X0 = 1300, -700, -600

    def __init__(self, gs, name, adv):
        pen = FlatPen(gs)
        gs[name].draw(pen)
        w = int((adv + 1200) * S) + 4
        h = int((self.TOP - self.BOT) * S) + 4
        fill = Image.new("1", (w, h), 0)
        holes = Image.new("1", (w, h), 0)
        for poly in pen.polys:
            pts = [((x - self.X0) * S, (self.TOP - y) * S) for x, y in poly]
            (ImageDraw.Draw(fill) if area(poly) < 0 else ImageDraw.Draw(holes)).polygon(pts, fill=1)
        a = np.array(fill, dtype=bool) & ~np.array(holes, dtype=bool)
        if not a.any() and pen.polys:  # font with counter-clockwise outer contours
            a = np.array(holes, dtype=bool)
        self.a = a

    def row(self, y):
        return self.a[int(round((self.TOP - y) * S))]

    def col(self, x):
        return self.a[:, int(round((x - self.X0) * S))]

    def xs(self, idx):
        return idx / S + self.X0

    def ys(self, idx):
        return self.TOP - idx / S


def bez(p0, p1, p2, p3, n=24):
    out = []
    for i in range(n + 1):
        t = i / n
        a = (1 - t) ** 3; b = 3 * (1 - t) ** 2 * t; c = 3 * (1 - t) * t * t; d = t ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def spiral(cx, cy, r, a0, turns, sign, shrink=0.55, n=40):
    out = []
    for i in range(n + 1):
        t = i / n
        a = a0 + sign * t * turns * 2 * math.pi
        rr = r * (1 - shrink * t)
        out.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return out


def stroke(center, widths):
    """Centre line + width at each point → one closed outline (clockwise, TrueType outer)."""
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
        h = ws[i] / 2
        L.append((pts[i][0] + nx * h, pts[i][1] + ny * h))
        R.append((pts[i][0] - nx * h, pts[i][1] - ny * h))
    poly = L + R[::-1]
    return poly if area(poly) < 0 else poly[::-1]


def blob(cx, cy, r, n=20):
    poly = [(cx + r * math.cos(-2 * math.pi * i / n), cy + r * math.sin(-2 * math.pi * i / n)) for i in range(n)]
    return poly if area(poly) < 0 else poly[::-1]


def taper(n, w0, w_mid, w_end, hold=0.35):
    return [w0 if t < 0.05 else (w_mid + (w0 - w_mid) * max(0, 1 - (t - 0.05) / hold) if t < hold else w_end + (w_mid - w_end) * (1 - (t - hold) / (1 - hold)))
            for t in np.linspace(0, 1, n)]


# swash shapes: (stem centre x, stem width, U = head-line height, head-line thickness) → list of polygons
def swash(kind, sx, sw, U, ht, xt=None):
    """sx = stem centre on the base line, xt = stem centre a little higher (stems slant / curve in calligraphy)."""
    w0 = sw * 0.92
    y0 = U * 0.18  # start inside the stem so the join is invisible
    xt = sx if xt is None else xt
    if kind == "t1":  # लंबी पूँछ: drops deep below the line first, then runs far back left under the word and curls up
        c = [(xt, y0), ((xt + sx) / 2, U * 0.08)] + bez((sx, -U * 0.04), (sx, -U * 0.42), (sx - U * 0.14, -U * 0.56), (sx - U * 0.55, -U * 0.56))[1:]
        c += bez(c[-1], (sx - U * 1.05, -U * 0.56), (sx - U * 1.55, -U * 0.50), (sx - U * 1.70, -U * 0.30))[1:]
        c += spiral(sx - U * 1.56, -U * 0.24, U * 0.14, math.pi - 0.4, 0.85, -1)[1:]
        return [stroke(c, taper(len(c), w0, w0 * 0.75, sw * 0.16, 0.35)), blob(*c[-1], sw * 0.3)]
    if kind == "t2":  # सीधी लकीर नीचे, फिर गहरा loop, फिर लंबा swash बाईं ओर (deep enough never to read as ु)
        c = [(xt, y0), ((xt + sx) / 2, U * 0.08)] + bez((sx, -U * 0.04), (sx, -U * 0.22), (sx + U * 0.01, -U * 0.38), (sx + U * 0.02, -U * 0.48))[1:]
        c += bez(c[-1], (sx + U * 0.04, -U * 0.70), (sx + U * 0.36, -U * 0.78), (sx + U * 0.28, -U * 0.98))[1:]
        c += bez(c[-1], (sx + U * 0.20, -U * 1.16), (sx - U * 0.24, -U * 1.10), (sx - U * 0.12, -U * 0.84))[1:]
        c += bez(c[-1], (sx - U * 0.02, -U * 0.64), (sx - U * 0.30, -U * 0.96), (sx - U * 1.15, -U * 0.86))[1:]
        return [stroke(c, taper(len(c), w0, w0 * 0.8, sw * 0.18, 0.5)), blob(*c[-1], sw * 0.3)]
    if kind == "t3":  # swash to the right and up (word end)
        c = [(xt, y0), ((xt + sx) / 2, U * 0.08)] + bez((sx, -U * 0.04), (sx - U * 0.04, -U * 0.50), (sx + U * 0.50, -U * 0.56), (sx + U * 1.00, -U * 0.28))[1:]
        c += spiral(sx + U * 0.92, -U * 0.10, U * 0.16, -math.pi / 2 + 0.5, 0.9, 1)[1:]
        return [stroke(c, taper(len(c), w0, w0 * 0.62, sw * 0.18)), blob(*c[-1], sw * 0.28)]
    if kind == "t4":  # लटकन: straight down well below the line, small flick, big drop
        c = [(xt, y0), ((xt + sx) / 2, U * 0.08)] + bez((sx, -U * 0.04), (sx + U * 0.02, -U * 0.40), (sx + U * 0.06, -U * 0.55), (sx + U * 0.16, -U * 0.66))[1:]
        return [stroke(c, taper(len(c), w0, w0 * 0.7, sw * 0.35, 0.45)), blob(*c[-1], sw * 0.55)]
    raise ValueError(kind)


def head_curl(x_left, hy, ht, U, sw):
    """.i1: the head line runs out to the left, swells like a brush stroke, rises and rolls back over the letter."""
    c = [(x_left + U * 0.12, hy)] + bez((x_left - U * 0.10, hy), (x_left - U * 0.45, hy - ht * 0.2), (x_left - U * 0.80, hy + U * 0.02), (x_left - U * 0.86, hy + U * 0.30))[1:]
    c += bez(c[-1], (x_left - U * 0.90, hy + U * 0.62), (x_left - U * 0.30, hy + U * 0.70), (x_left - U * 0.22, hy + U * 0.44))[1:]
    c += spiral(x_left - U * 0.40, hy + U * 0.40, U * 0.17, 0.2, 0.75, -1, shrink=0.5)[1:]
    wmax = max(ht * 1.9, sw * 0.95)
    n = len(c)
    ws = [ht * 1.05 + (wmax - ht * 1.05) * math.sin(min(1, t / 0.45) * math.pi / 2) if t < 0.45 else wmax * (1 - (t - 0.45) / 0.55) + ht * 0.3 * ((t - 0.45) / 0.55)
          for t in np.linspace(0, 1, n)]
    return [stroke(c, ws), blob(*c[-1], max(ht * 0.55, sw * 0.3))]


# ---------------- analysis ----------------
def deva_glyphs(f):
    """Every glyph the Devanagari letters can turn into (closure over GSUB)."""
    cm = f.getBestCmap()
    have = {cm[u] for u in cm if 0x900 <= u <= 0x97F or 0xA8E0 <= u <= 0xA8FF}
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


def metrics(f, gs):
    cm = f.getBestCmap()
    ka, pa = cm[0x915], cm[0x92A]
    r = Raster(gs, ka, f["hmtx"][ka][0])
    counts = r.a.sum(axis=1)
    top = int(np.argmax(counts))
    rows = np.where(counts > counts[top] * 0.75)[0]
    near = int(60 * S)  # the head line is one band around the widest row, not the letter body below it
    rows = rows[(rows >= top - near) & (rows <= top + near)]
    keep = [top]
    for i in range(top + 1, top + near + 1):        # grow the band from the widest row, stop at the first gap
        if i in rows:
            keep.append(i)
        else:
            break
    for i in range(top - 1, top - near - 1, -1):
        if i in rows:
            keep.append(i)
        else:
            break
    rows = np.array(sorted(keep))
    hy = r.ys((rows.min() + rows.max()) / 2)
    ht = (rows.max() - rows.min() + 1) / S
    st = stem(f, gs, pa, hy, ht, None)
    sw = st[1] if st else ht * 1.2
    return hy, ht, sw


def _run_at(row, x):
    """The ink run of `row` that contains or is nearest to column x → (x0, x1) or None."""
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


def stem(f, gs, g, hy, ht, sw, r=None):
    """A stroke that stands on the base line at the right side of the letter and runs up into the head line
    (followed row by row, so slanted, tapered and brush stems count) → (x at the base, width) or None."""
    adv = f["hmtx"][g][0]
    r = r or Raster(gs, g, adv)
    a = r.a
    yi = lambda y: int(round((r.TOP - y) * S))
    body = a[yi(hy - ht * 2): yi(hy * 0.03)]
    ink = np.where(body.any(axis=0))[0]
    if len(ink) == 0:
        return None
    xmin, xmax = ink.min(), ink.max()
    base_row = a[yi(hy * 0.05)]
    on = np.where(base_row[: xmax + 1])[0]
    if len(on) == 0:
        return None
    x0, x1 = _run_at(base_row, on.max())
    if (x0 + x1) / 2 < xmin + (xmax - xmin) * 0.5 and (xmax - xmin) / S > hy * 0.5:
        return None                                    # what stands on the base line at the right isn't the right edge
    w_base = (x1 - x0 + 1) / S
    if w_base > hy * 0.45 or (sw and not (0.3 * sw <= w_base <= 2.8 * sw)):
        return None
    if a[yi(-hy * 0.08), x0: x1 + 1].mean() > 0.3:   # already hangs below the line
        return None
    # follow it up to the head line
    cx, drift = (x0 + x1) / 2, 0.0
    start = cx
    for y in np.arange(hy * 0.05, hy - ht * 1.2, hy * 0.03):
        run = _run_at(a[yi(y)], cx)
        if run is None:
            return None
        rx0, rx1 = run
        c2 = (rx0 + rx1) / 2
        if abs(c2 - cx) / S > hy * 0.12 or (rx1 - rx0 + 1) / S > hy * 0.6:
            return None                                # lost the stroke, or ran into a bowl / bar
        cx = c2
        drift = max(drift, abs(cx - start) / S)
    if drift > hy * 0.45:
        return None
    return (r.xs((x0 + x1) / 2), w_base)


# letters that always / never have a standing right stem (पूर्ण पाई) in Devanagari
STEM_YES = set("खगघचजझञणतथधनऩपबभमयलळऴवशषसाीॻॼॾॿ") | set("ख़ग़ज़य़")
STEM_NO = set("कङछटठडढदफरऱहऽ")


def stem_at_base(f, gs, g, hy, ht, sw):
    """Where the right-most stroke stands on the base line → (x, width) — for letters known to have a stem."""
    adv = f["hmtx"][g][0]
    r = Raster(gs, g, adv)
    row = r.a[int(round((r.TOP - hy * 0.06) * S))]
    on = np.where(row)[0]
    if len(on) == 0:
        return None
    x0, x1 = _run_at(row, on.max())
    w = (x1 - x0 + 1) / S
    if w > 2.8 * sw:
        x0 = x1 - int(sw * S)
        w = sw
    return (r.xs((x0 + x1) / 2), max(w, sw * 0.5))


def head_left(f, gs, g, hy, ht):
    adv = f["hmtx"][g][0]
    r = Raster(gs, g, adv)
    row = r.row(hy)
    ink = np.where(r.a.any(axis=0))[0]
    on = np.where(row)[0]
    if len(ink) == 0 or len(on) == 0:
        return None
    if on.min() - ink.min() > 0.08 * (ink.max() - ink.min() + 1):
        return None
    if (on.max() - on.min()) < 0.4 * (ink.max() - ink.min() + 1) or row[on.min():on.max() + 1].mean() < 0.7:
        return None
    return r.xs(on.min())


# ---------------- font surgery ----------------
def set_names(font, family, bold):
    style = "Bold" if bold else "Regular"
    full, ps = (f"{family} Bold" if bold else family), f"{re.sub(r'[^A-Za-z0-9]', '', family)}-{style}"
    nt = font["name"]
    for rec in list(nt.names):
        if rec.nameID in (16, 17, 21, 22, 25):
            nt.removeNames(nameID=rec.nameID)
    for nid, val in ((1, family), (2, style), (4, full), (6, ps), (3, f"Vividora:{ps}"),
                     (0, "Swash forms © Vividora. Based on an SIL OFL 1.1 font — see licenses/."),
                     (13, "This Font Software is licensed under the SIL Open Font License, Version 1.1."), (14, "https://openfontlicense.org")):
        nt.setName(val, nid, 3, 1, 0x409)
        nt.setName(val, nid, 1, 0, 0)


def clone_gpos(f, pairs):
    """Give every clone the same mark anchors / kerning as its source glyph."""
    if "GPOS" not in f:
        return
    for lk in f["GPOS"].table.LookupList.Lookup:
        for st in lk.SubTable:
            if lk.LookupType == 9:
                t, st = st.ExtensionLookupType, st.ExtSubTable
            else:
                t = lk.LookupType
            if t == 4:  # mark to base
                cov = st.BaseCoverage.glyphs
                idx = {g: i for i, g in enumerate(cov)}
                for src, dst in pairs:
                    if src in idx:
                        cov.append(dst)
                        st.BaseArray.BaseRecord.append(deepcopy(st.BaseArray.BaseRecord[idx[src]]))
                st.BaseArray.BaseCount = len(st.BaseArray.BaseRecord)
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


def merge_gsub(f, fea):
    """Compile `fea` on a copy, then append its lookups + features to the font's own GSUB (keeps Hindi shaping)."""
    buf = io.BytesIO()
    f.save(buf)
    tmp = TTFont(io.BytesIO(buf.getvalue()))
    addOpenTypeFeaturesFromString(tmp, fea, tables=["GSUB"])
    g, t = f["GSUB"].table, tmp["GSUB"].table
    n0 = len(g.LookupList.Lookup)
    for lk in t.LookupList.Lookup:
        lk = deepcopy(lk)
        stack = [lk]
        while stack:
            o = stack.pop()
            if isinstance(o, list):
                stack.extend(o)
                continue
            if not hasattr(o, "__dict__"):
                continue
            if type(o).__name__ in ("SubstLookupRecord", "LookupRecord") and hasattr(o, "LookupListIndex"):
                o.LookupListIndex += n0
            stack.extend(v for v in o.__dict__.values() if isinstance(v, (list, ot.BaseTable)) or hasattr(v, "__dict__"))
        g.LookupList.Lookup.append(lk)
    g.LookupList.LookupCount = len(g.LookupList.Lookup)
    new_feats = []
    for fr in t.FeatureList.FeatureRecord:
        nf = ot.FeatureRecord()
        nf.FeatureTag = fr.FeatureTag
        nf.Feature = ot.Feature()
        nf.Feature.FeatureParams = None
        nf.Feature.LookupListIndex = [i + n0 for i in fr.Feature.LookupListIndex]
        nf.Feature.LookupCount = len(nf.Feature.LookupListIndex)
        new_feats.append(nf)
    old = g.FeatureList.FeatureRecord
    allf = old + new_feats
    order = sorted(range(len(allf)), key=lambda i: (allf[i].FeatureTag, i))
    remap = {old_i: new_i for new_i, old_i in enumerate(order)}
    g.FeatureList.FeatureRecord = [allf[i] for i in order]
    g.FeatureList.FeatureCount = len(allf)
    added = [remap[len(old) + k] for k in range(len(new_feats))]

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
        raise RuntimeError("FeatureVariations not handled")


def build(base: Path, family: str, out: Path):
    f = TTFont(base)
    bold = f["OS/2"].usWeightClass >= 600
    gs = f.getGlyphSet()
    hy, ht, sw = metrics(f, gs)
    U = hy
    deva = deva_glyphs(f)
    gdef = f["GDEF"].table.GlyphClassDef.classDefs
    cm = f.getBestCmap()
    rev = {}
    for u, g in cm.items():
        rev.setdefault(g, chr(u))
    # nukta letters decompose to base + nukta in most text, keep both spellings
    tail, init = {}, {}
    for g in sorted(deva):
        if gdef.get(g) == 3 or g in (".notdef", "space"):
            continue
        adv = f["hmtx"][g][0]
        if adv < 100:
            continue
        r = Raster(gs, g, adv)
        ch = rev.get(g)
        if ch in STEM_NO:
            st = None
        elif ch in STEM_YES:
            st = stem(f, gs, g, hy, ht, sw, r) or stem_at_base(f, gs, g, hy, ht, sw)
        else:
            st = stem(f, gs, g, hy, ht, sw, r)
        if st:
            # where the stem really is a little above the line, and how wide — the tail starts inside it there
            row = r.a[int(round((r.TOP - hy * 0.18) * S))]
            run = _run_at(row, (st[0] - r.X0) * S)
            if run is not None and abs(r.xs((run[0] + run[1]) / 2) - st[0]) < hy * 0.2 and (run[1] - run[0] + 1) / S < 2.8 * sw:
                xt, wt = r.xs((run[0] + run[1]) / 2), (run[1] - run[0] + 1) / S
            else:
                xt, wt = st[0], st[1]
            tail[g] = (st[0], max(st[1], wt * 0.9), xt)
        hl = head_left(f, gs, g, hy, ht)
        if hl is not None:
            init[g] = hl
    order = f.getGlyphOrder()
    glyf, hmtx = f["glyf"], f["hmtx"]
    pairs = []

    def add(src, name, extra_polys):
        rec = DecomposingRecordingPen(gs)
        gs[src].draw(rec)
        pen = TTGlyphPen(None)
        rec.replay(pen)
        for poly in extra_polys:
            pen.moveTo(tuple(map(round, poly[0])))
            for p in poly[1:]:
                pen.lineTo(tuple(map(round, p)))
            pen.closePath()
        gl = pen.glyph()
        gl.recalcBounds(glyf)
        glyf[name] = gl
        hmtx[name] = (hmtx[src][0], getattr(gl, "xMin", 0))
        gdef[name] = gdef.get(src, 1) or 1
        pairs.append((src, name))

    for g, (sx, w, xt) in tail.items():
        for k in ("t1", "t2", "t3", "t4"):
            add(g, f"{g}.{k}", swash(k, sx, w, U, ht, xt))
    for g, xl in init.items():
        add(g, f"{g}.i1", head_curl(xl, hy, ht, U, sw))
    # the marker glyphs: empty, no advance, classed as base so mark-skipping lookups still see them
    for k, cp in MARK.items():
        name = f"vdmark.{k}"
        pen = TTGlyphPen(None)
        glyf[name] = pen.glyph()
        hmtx[name] = (0, 0)
        gdef[name] = 1
        for t in f["cmap"].tables:
            if t.isUnicode() and (t.format == 12 or (t.format == 4 and cp <= 0xFFFF)):
                t.cmap[cp] = name
    f.setGlyphOrder(list(dict.fromkeys(glyf.glyphOrder)))
    clone_gpos(f, pairs)
    post = f["post"]  # keep glyph names (the feature merge reloads the font)
    if post.formatType != 2:
        post.formatType = 2.0
        post.extraNames, post.mapping = [], {}
    f["cmap"].tables = [t for t in f["cmap"].tables if t.format != 14]

    # automatic: word end → .t3, word start → .i1
    marks = {g for g, c in gdef.items() if c == 3}
    letters = [g for g in f.getGlyphOrder() if g in deva and g not in marks and not g.endswith((".t1", ".t2", ".t4"))]
    letters += [g for g in f.getGlyphOrder() if g.endswith((".t1", ".t2", ".t3", ".t4", ".i1")) or g.startswith("vdmark.")]
    bases = [g for g in f.getGlyphOrder() if g in deva and g not in marks]
    latin = [cm[u] for u in cm if (0x30 <= u <= 0x39 or 0x41 <= u <= 0x5A or 0x61 <= u <= 0x7A)]
    T = sorted(tail, key=f.getGlyphID)
    I = sorted(init, key=f.getGlyphID)
    cls = lambda xs: "[" + " ".join("\\" + x for x in xs) + "]"
    fea = f"""languagesystem DFLT dflt; languagesystem deva dflt; languagesystem dev2 dflt;
@VDL = {cls(sorted(set(letters + latin), key=f.getGlyphID))};
@VDANY = {cls([g for g in f.getGlyphOrder() if g != ".notdef"])};
@VDB = {cls(sorted(set(bases), key=f.getGlyphID))};
lookup vdPick {{ lookupflag IgnoreMarks;
  sub {cls(T)}' \\vdmark.t1 by {cls([g + '.t1' for g in T])};\n  sub {cls(T)}' \\vdmark.t2 by {cls([g + '.t2' for g in T])};\n  sub {cls(T)}' \\vdmark.t3 by {cls([g + '.t3' for g in T])};\n  sub {cls(T)}' \\vdmark.t4 by {cls([g + '.t4' for g in T])};\n}} vdPick;
lookup vdInit {{ lookupflag IgnoreMarks; ignore sub @VDL {cls(I)}';
  sub {cls(I)}' \\vdmark.i1 by {cls([g + '.i1' for g in I])};
  sub {cls(I)}' @VDB \\vdmark.i1 by {cls([g + '.i1' for g in I])};
  sub {cls(I)}' @VDB @VDB \\vdmark.i1 by {cls([g + '.i1' for g in I])};
  sub {cls(I)}' @VDB @VDB @VDB \\vdmark.i1 by {cls([g + '.i1' for g in I])}; }} vdInit;
lookup vdFinal {{ lookupflag IgnoreMarks; ignore sub {cls(T)}' @VDL; sub {cls(T)}' by {cls([g + '.t3' for g in T])}; }} vdFinal;
feature calt {{ lookup vdPick; lookup vdInit; lookup vdFinal; }} calt;
"""
    merge_gsub(f, fea)

    # room for the swashes under the line
    desc = int(U * 1.25 + sw)
    os2, hh = f["OS/2"], f["hhea"]
    os2.usWinDescent = max(os2.usWinDescent, desc)
    asc = int(hy + U * 0.75)
    os2.usWinAscent = max(os2.usWinAscent, asc)
    hh.ascent = max(hh.ascent, asc)
    hh.descent = min(hh.descent, -desc)
    os2.sTypoDescender = min(os2.sTypoDescender, -desc)
    set_names(f, family, bold)
    f.save(out)
    return {"tail": len(tail), "init": len(init), "glyphs": len(f.getGlyphOrder())}


def main():
    cat_p = FONTS / "catalog.json"
    cat = [c for c in json.loads(cat_p.read_text()) if not c.get("kalakar")]
    fams = {}
    for base, fam, hi_name, kind in FAMILIES:
        src = FONTS / base
        if not src.exists():
            print("skip", base)
            continue
        bold = "Bold" in base
        out = FONTS / f"{re.sub(r'[^A-Za-z0-9]', '', fam)}-{'Bold' if bold else 'Regular'}.ttf"
        info = build(src, fam, out)
        print(out.name, info, round(out.stat().st_size / 1024), "KB")
        e = fams.setdefault(fam, {"family": fam, "script": "hi", "cat": "kalakar", "files": {}, "license": "OFL-1.1", "kalakar": True,
                                  "hindi": hi_name, "base": base.split("-")[0], "latin": True, "marks": {k: f"\\u{v:04X}" for k, v in MARK.items()}})
        e["files"]["bold" if bold else "regular"] = out.name
        lic_src = FONTS / "licenses" / f"{base.split('-')[0]}-OFL.txt"
        if lic_src.exists():
            (FONTS / "licenses" / f"{re.sub(r'[^A-Za-z0-9]', '', fam)}-OFL.txt").write_text(
                f"{fam} — swash forms added by Vividora to {base.split('-')[0]} (renamed as the OFL requires).\n"
                "Released under the same SIL Open Font License 1.1:\n\n" + lic_src.read_text())
    cat = list(fams.values()) + cat
    cat_p.write_text(json.dumps(cat, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
