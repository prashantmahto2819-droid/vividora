"""English swash for any TrueType font — the Latin side of Kalakar.

Each Latin letter gets decorated copies; text picks one with a Unicode variation selector right after the letter
(cmap format 14, which HarfBuzz — so Chrome, the editor and the video renderer — follows natively). Without a
selector, or in a font without that copy, the letter stays as it was.

  l1 FE00  Entry घुमाव   — a stroke sweeping in from the lower left (word starts)
  l2 FE01  Exit swash    — the last stroke runs out to the right and curls up (word ends)
  l3 FE02  नीचे loop      — descenders (g j p q y) loop back under the word
  l4 FE03  ऊपर घुमाव      — ascenders (b d f h k l t) curl over at the top
  l5 FE04  बड़ा loop      — capitals open with a big loop
  l6 FE05  Underline     — a long wave from the last letter back under the word

add_latin(font) works on an open fontTools TTFont (Kalakar fonts call it too); build(src, family, out) makes a
"<name> Swash" font from any English font.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

from .kalakar import Raster, bez, blob, cw, spiral, stroke, taper

STYLES = {
    "l1": ("Entry घुमाव", 0xFE00), "l2": ("Exit swash", 0xFE01), "l3": ("नीचे loop", 0xFE02),
    "l4": ("ऊपर घुमाव", 0xFE03), "l5": ("बड़ा loop", 0xFE04), "l6": ("Underline", 0xFE05),
}
DESC = set("gjpqy")
ASC = set("bdfhklt")


def _ink(gs, name, adv, k):
    r = Raster(gs, name, adv, k)
    ys, xs = np.nonzero(r.a)
    return r, xs, ys


def _pt(r, xs, ys, j):
    return (r.xs(xs[j]), r.ys(ys[j]))


def entry(anchor, X, w):
    """From the letter's lower-left: dip down-left, then curl up."""
    x, y = anchor
    c = [(x + w * 0.6, y)] + bez((x, y), (x - X * 0.25, y - X * 0.28), (x - X * 0.75, y - X * 0.30), (x - X * 0.95, y - X * 0.02))[1:]
    c += spiral(x - X * 0.80, y + X * 0.02, X * 0.15, math.pi, 0.85, -1, shrink=0.55, n=34)[1:]
    return [stroke(c, taper(len(c), w, w * 0.7, max(2, w * 0.18), 0.35)), blob(*c[-1], w * 0.32)]


def exit_(anchor, X, w):
    """From the letter's lower-right: out to the right and up into a curl."""
    x, y = anchor
    c = [(x - w * 0.6, y)] + bez((x, y), (x + X * 0.30, y - X * 0.22), (x + X * 0.80, y - X * 0.14), (x + X * 1.00, y + X * 0.22))[1:]
    c += spiral(x + X * 0.84, y + X * 0.30, X * 0.16, 0.0, 0.9, 1, shrink=0.55, n=34)[1:]
    return [stroke(c, taper(len(c), w, w * 0.72, max(2, w * 0.18), 0.4)), blob(*c[-1], w * 0.32)]


def desc_loop(anchor, X, w):
    """From the bottom of a descender: sweep left under the word and loop back."""
    x, y = anchor
    c = [(x + w * 0.2, y + w * 0.7)] + bez((x, y), (x - X * 0.10, y - X * 0.35), (x - X * 1.10, y - X * 0.40), (x - X * 1.50, y - X * 0.05))[1:]
    c += bez(c[-1], (x - X * 1.80, y + X * 0.25), (x - X * 1.30, y + X * 0.42), (x - X * 1.05, y + X * 0.12))[1:]
    return [stroke(c, taper(len(c), w, w * 0.75, max(2, w * 0.18), 0.45)), blob(*c[-1], w * 0.3)]


def asc_curl(anchor, X, w):
    """From the top of an ascender: lean left and roll into a curl."""
    x, y = anchor
    c = [(x, y - w * 0.7)] + bez((x, y), (x - X * 0.02, y + X * 0.25), (x - X * 0.35, y + X * 0.42), (x - X * 0.60, y + X * 0.30))[1:]
    c += spiral(x - X * 0.52, y + X * 0.16, X * 0.14, math.pi * 0.85, 0.85, 1, shrink=0.55, n=30)[1:]
    return [stroke(c, taper(len(c), w, w * 0.7, max(2, w * 0.18), 0.4)), blob(*c[-1], w * 0.3)]


def cap_loop(anchor, X, w, cap):
    """Capitals: a big loop out to the left from the middle of the letter."""
    x, y = anchor
    c = [(x + w * 0.6, y)] + bez((x, y), (x - X * 0.40, y + cap * 0.05), (x - X * 0.95, y + cap * 0.40), (x - X * 0.70, y + cap * 0.62))[1:]
    c += bez(c[-1], (x - X * 0.45, y + cap * 0.80), (x - X * 0.05, y + cap * 0.55), (x - X * 0.35, y + cap * 0.30))[1:]
    c += bez(c[-1], (x - X * 0.60, y + cap * 0.10), (x - X * 1.10, y - cap * 0.05), (x - X * 1.30, y + cap * 0.12))[1:]
    return [stroke(c, taper(len(c), w * 1.05, w * 0.8, max(2, w * 0.18), 0.55)), blob(*c[-1], w * 0.32)]


def underline(anchor, X, w):
    """From the last letter's lower-right: drop, then a long wave back left under the word."""
    x, y = anchor
    c = [(x - w * 0.6, y)] + bez((x, y), (x + X * 0.35, y - X * 0.05), (x + X * 0.35, y - X * 0.40), (x, y - X * 0.42))[1:]
    L = X * 3.6
    c += [(x - L * t, y - X * 0.42 + math.sin(t * math.pi * 1.6) * X * 0.10) for t in np.linspace(0.02, 1, 60)]
    return [stroke(c, taper(len(c), w, w * 0.85, max(2, w * 0.15), 0.5)), blob(*c[-1], w * 0.28)]


def add_latin(f: TTFont, progress=None) -> dict:
    """Add swash copies of a–z / A–Z to `f` and a cmap 14 table that selects them. Returns {style: count}."""
    if "glyf" not in f:
        raise ValueError("सिर्फ़ TrueType (.ttf, glyf) fonts")
    cm = f.getBestCmap()
    if not all(ord(c) in cm for c in "aenxl"):
        return {}
    glyf, hmtx = f["glyf"], f["hmtx"]
    gs = f.getGlyphSet()
    upm = f["head"].unitsPerEm
    k = upm / 1000
    # x-height / cap height from the letters themselves
    rx, xs, ys = _ink(gs, cm[ord("x")], hmtx[cm[ord("x")]][0], k)
    X = max(200 * k, rx.ys(ys.min()))
    capg = cm.get(ord("H")) or cm.get(ord("I"))
    cap = X * 1.4
    if capg:
        rh, hx, hy = _ink(gs, capg, hmtx[capg][0], k)
        if len(hy):
            cap = rh.ys(hy.min())
    # stroke width: the stem of 'l' at mid x-height
    rl, lx, ly = _ink(gs, cm[ord("l")], hmtx[cm[ord("l")]][0], k)
    row = rl.yi(X * 0.5)
    on = np.where(rl.a[row])[0] if 0 <= row < rl.a.shape[0] else []
    w = (len(on) / rl.S) if len(on) else 80 * k
    w = float(min(max(w * 0.85, 40 * k), 140 * k))
    made = {s: 0 for s in STYLES}
    uvs: dict[int, list] = {}
    gdef = f["GDEF"].table.GlyphClassDef.classDefs if "GDEF" in f and f["GDEF"].table.GlyphClassDef else None

    def put(src, name, extra):
        rec = DecomposingRecordingPen(gs)
        gs[src].draw(rec)
        pen = TTGlyphPen(None)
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
        if gdef is not None:
            gdef[name] = gdef.get(src, 1) or 1

    letters = [c for c in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ" if ord(c) in cm]
    for n, ch in enumerate(letters):
        g = cm[ord(ch)]
        if g not in glyf.glyphs or hmtx[g][0] <= 0:
            continue
        r, xs, ys = _ink(gs, g, hmtx[g][0], k)
        if len(xs) < 10:
            continue
        Y = np.array([r.ys(v) for v in ys])
        Xc = np.array([r.xs(v) for v in xs])
        upper = ch.isupper()
        hgt = cap if upper else X
        low = Y < hgt * 0.42
        forms = {}
        if low.any():
            sel = np.where(low)[0]
            j = sel[np.argmin(Xc[sel] + (Y[sel] * 0.3))]
            forms["l1"] = entry((Xc[j] + w * 0.2, max(0.0, Y[j])), X, w) if not upper else None
        # exit: the right-most ink in the lower half (round letters like o / e / s end there, not on the line)
        half = np.where(Y < hgt * 0.55)[0]
        if len(half):
            j = half[np.argmax(Xc[half] - (Y[half] * 0.25))]
            ex = (Xc[j] - w * 0.25, max(0.0, Y[j]))
            forms["l2"] = exit_(ex, X, w)
            forms["l6"] = underline(ex, X, w)
        if ch in DESC or (not upper and Y.min() < -X * 0.25):
            j = int(np.argmin(Y))
            forms["l3"] = desc_loop((Xc[j] + w * 0.15, Y[j] + w * 0.4), X, w)
        if (ch in ASC or (not upper and Y.max() > X * 1.25)) and ch not in "it":
            top = Y.max()
            sel = np.where(Y > top - w * 0.8)[0]
            j = sel[np.argmin(Xc[sel])]
            forms["l4"] = asc_curl((float(np.mean(Xc[sel])), top - w * 0.4), X, w)
        if upper:
            mid = np.where((Y > cap * 0.3) & (Y < cap * 0.6))[0]
            if len(mid):
                j = mid[np.argmin(Xc[mid])]
                forms["l5"] = cap_loop((Xc[j] + w * 0.3, Y[j]), X, w, cap)
        for sid, extra in forms.items():
            if not extra:
                continue
            name = f"{g}.{sid}"
            put(g, name, extra)
            uvs.setdefault(STYLES[sid][1], []).append((ord(ch), name))
            made[sid] += 1
        if progress and n % 10 == 0:
            progress(f"English swash {n}/{len(letters)}")
    f.setGlyphOrder(list(dict.fromkeys(glyf.glyphOrder)))
    if "post" in f and f["post"].formatType != 2:
        f["post"].formatType = 2.0
        f["post"].extraNames, f["post"].mapping = [], {}
    tables = [t for t in f["cmap"].tables if t.format != 14]
    t14 = CmapSubtable.newSubtable(14)
    t14.platformID, t14.platEncID, t14.language = 0, 5, 0xFF
    t14.cmap = {}
    t14.uvsDict = {vs: sorted(v) for vs, v in uvs.items()}
    f["cmap"].tables = tables + [t14]
    # room for loops below the line and curls above
    os2, hh = f["OS/2"], f["hhea"]
    desc = int(X * 0.9 + w)
    os2.usWinDescent = max(os2.usWinDescent, desc)
    hh.descent = min(hh.descent, -desc)
    os2.usWinAscent = max(os2.usWinAscent, int(cap + X * 0.6))
    hh.ascent = max(hh.ascent, int(cap + X * 0.6))
    return made


def build(src: Path, family: str, out: Path, progress=None) -> dict:
    """Any English TrueType font → "<family>" with swash copies (selected by FE00…FE05)."""
    from .kalakar import set_names
    f = TTFont(src)
    if "glyf" not in f:
        raise ValueError("सिर्फ़ TrueType (.ttf, glyf) fonts से swash version बनता है")
    made = add_latin(f, progress)
    if not made or not any(made.values()):
        raise ValueError("इस font में English अक्षर (a–z) नहीं मिले")
    bold = f["OS/2"].usWeightClass >= 600
    set_names(f, family, bold)
    f.save(out)
    return {"swash": made, "bold": bold}


def markers() -> dict:
    return {s: {"group": "latin", "label": l, "char": chr(cp)} for s, (l, cp) in STYLES.items()}
