"""Vividora Kalakar swash fonts: forms exist, markers pick them, word ends get a swash, shaping stays intact.
Run: python3 tests/test_kalakar.py"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont, features

FONTS = Path(__file__).resolve().parent.parent / "fonts"


def ink(font, text):
    im = Image.new("L", (1400, 500), 0)
    ImageDraw.Draw(im).text((300, 150), text, font=font, fill=255)
    return im.getbbox(), sum(1 for p in im.getdata() if p > 128)


def main():
    cat = [c for c in json.loads((FONTS / "catalog.json").read_text()) if c.get("kalakar")]
    assert {c["family"] for c in cat} >= {"Vividora Mayur", "Vividora Rekha", "Vividora Lekhni", "Vividora Shahi", "Vividora Toofan"}, cat
    for c in cat:
        for f in c["files"].values():
            t = TTFont(FONTS / f)
            names = set(t.getGlyphOrder())
            cm = t.getBestCmap()
            assert t["name"].getDebugName(1) == c["family"]
            pa = cm[0x92A]
            assert all(f"{pa}.{k}" in names for k in ("t1", "t2", "t3", "t4")), f
            assert all(cm.get(cp) == f"vdmark.{k}" for k, cp in (("t1", 0x1CD0), ("t2", 0x1CD1), ("t3", 0x1CD2), ("t4", 0x1CD4), ("i1", 0x1CD5), ("plain", 0x1CD6))), f
            tags = [fr.FeatureTag for fr in t["GSUB"].table.FeatureList.FeatureRecord]
            assert "calt" in tags and tags == sorted(tags), f
            assert t["glyf"][f"{pa}.t1"].numberOfContours > t["glyf"][pa].numberOfContours
            assert t["OS/2"].usWinDescent > 600, f
    print("PASS", len(cat), "families: swash forms, markers, calt")

    if not features.check("raqm"):
        print("SKIP shaping checks (no raqm)")
        return
    fnt = ImageFont.truetype(str(FONTS / "VividoraMayur-Regular.ttf"), 90, layout_engine=ImageFont.Layout.RAQM)
    plain_src = ImageFont.truetype(str(FONTS / "Tillana-Regular.ttf"), 90, layout_engine=ImageFont.Layout.RAQM)
    # word end gets a swash below the line; the marker "plain" switches it off
    (_, _, _, auto_bottom), _ = ink(fnt, "राम")
    (_, _, _, plain_bottom), _ = ink(fnt, "राम᳖")
    (_, _, _, base_bottom), _ = ink(plain_src, "राम")
    assert auto_bottom > plain_bottom + 15 and abs(plain_bottom - base_bottom) <= 3, (auto_bottom, plain_bottom, base_bottom)
    # a picked form changes that letter; conjuncts keep their shape (प्र stays one cluster, no dotted circle)
    _, n_plain = ink(fnt, "प्र᳖शांत")
    _, n_tail = ink(fnt, "प्र᳐शांत")
    assert n_tail > n_plain * 1.05, (n_plain, n_tail)
    bb_conj, _ = ink(fnt, "प्र᳖")
    bb_base, _ = ink(plain_src, "प्र")
    assert abs((bb_conj[2] - bb_conj[0]) - (bb_base[2] - bb_base[0])) <= 3, (bb_conj, bb_base)
    # head-line curl only where asked
    (l_auto, *_), _ = ink(fnt, "जय")
    (l_curl, *_), _ = ink(fnt, "ज᳕य")
    assert l_curl < l_auto - 30, (l_auto, l_curl)
    print("PASS shaping: word-end swash, markers, conjuncts intact, head-line curl")
    print("ALL PASS")


if __name__ == "__main__":
    sys.exit(main())
