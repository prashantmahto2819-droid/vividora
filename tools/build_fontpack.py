"""Build Vividora's bundled font pack from a sparse checkout of github.com/google/fonts.

  python3 tools/build_fontpack.py <google-fonts-checkout> <pick.json>

pick.json: [{family, script: hi|en, cat, dir, files:[...]}]. Every font is OFL / Apache (free for commercial use).
Variable fonts become two static instances (Regular 400, Bold 700); everything is subset to Latin + Devanagari
(layout features kept, so Hindi shaping still works). Output: server/fonts/*.ttf, server/fonts/licenses/, and
server/fonts/catalog.json which the Font Studio, the editor's font list and the renderer all read.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "server" / "fonts"
UNICODES = [*range(0x20, 0x7F), *range(0xA0, 0x180), *range(0x2000, 0x2070), 0x20B9, 0x20AC, *range(0x2100, 0x2200),
            *range(0x900, 0x980), *range(0xA8E0, 0xA900), *range(0x1CD0, 0x1D00), 0x25CC, 0x200C, 0x200D]
BUNDLED = {"Mukta", "Hind", "Poppins", "Baloo 2", "Noto Sans Devanagari", "Inter", "Lora", "FreeSerif"}


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "", s)


def set_names(font: TTFont, family: str, bold: bool) -> None:
    style = "Bold" if bold else "Regular"
    full, ps = f"{family} {style}" if bold else family, f"{slug(family)}-{style}"
    nt = font["name"]
    for rec in list(nt.names):
        if rec.nameID in (16, 17, 21, 22, 25):
            nt.removeNames(nameID=rec.nameID)
    for nid, val in ((1, family), (2, style), (4, full), (6, ps), (3, f"Vividora:{ps}")):
        nt.setName(val, nid, 3, 1, 0x409)
        nt.setName(val, nid, 1, 0, 0)
    os2 = font["OS/2"]
    os2.usWeightClass = 700 if bold else 400
    os2.fsSelection = (os2.fsSelection & ~0b1100001) | (0b100000 if bold else 0b1000000)
    font["head"].macStyle = (font["head"].macStyle & ~1) | (1 if bold else 0)


def do_subset(font: TTFont) -> None:
    opt = subset.Options()
    opt.layout_features = ["*"]
    opt.name_IDs = ["*"]
    opt.name_languages = ["*"]
    opt.notdef_outline = True
    opt.glyph_names = False
    opt.hinting = False
    s = subset.Subsetter(opt)
    s.populate(unicodes=UNICODES)
    s.subset(font)


def build(src: Path, family: str, bold: bool, dst: Path) -> int:
    f = TTFont(src)
    if "fvar" in f:
        axes = {a.axisTag: a for a in f["fvar"].axes}
        loc = {}
        for tag, a in axes.items():
            if tag == "wght":
                loc[tag] = max(a.minValue, min(a.maxValue, 700 if bold else 400))
            else:
                loc[tag] = a.defaultValue
        f = instancer.instantiateVariableFont(f, loc)
    do_subset(f)
    set_names(f, family, bold)
    f.save(dst)
    return dst.stat().st_size


def main():
    gf, pick = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text())
    (OUT / "licenses").mkdir(parents=True, exist_ok=True)
    catalog = []
    total = 0
    for o in pick:
        fam = o["family"]
        d = gf / o["dir"]
        lic = next((p for p in (d / "OFL.txt", d / "LICENSE.txt") if p.exists()), None)
        if fam in BUNDLED:
            continue
        files = {}
        srcs = [d / x for x in o["files"]]
        var = len(srcs) == 1 and "[" in srcs[0].name and "wght" in srcs[0].name
        if var:
            ax = TTFont(srcs[0])["fvar"].axes
            w = next(a for a in ax if a.axisTag == "wght")
            plan = [(srcs[0], False)] + ([(srcs[0], True)] if w.maxValue >= 600 else [])
        else:
            plan = [(srcs[0], False)] + ([(srcs[1], True)] if len(srcs) > 1 else [])
        for src, bold in plan:
            name = f"{slug(fam)}-{'Bold' if bold else 'Regular'}.ttf"
            total += build(src, fam, bold, OUT / name)
            files["bold" if bold else "regular"] = name
        if lic:
            (OUT / "licenses" / f"{slug(fam)}-{lic.name}").write_text(lic.read_text(errors="ignore"))
        cm = TTFont(OUT / files["regular"], lazy=True).getBestCmap()
        catalog.append({"family": fam, "script": o["script"], "cat": o["cat"], "files": files, "latin": ord("A") in cm and ord("a") in cm,
                        "license": "Apache-2.0" if o["dir"].startswith("apache") else "OFL-1.1"})
    # fonts that already ship with Vividora
    for fam, script, cat, reg, bold in [("Noto Sans Devanagari", "hi", "clean", "NotoSansDevanagari.ttf", None),
                                         ("Mukta", "hi", "clean", "Mukta-Medium.ttf", "Mukta-ExtraBold.ttf"),
                                         ("Hind", "hi", "clean", "Hind-SemiBold.ttf", "Hind-Bold.ttf"),
                                         ("Baloo 2", "hi", "display", "Baloo2.ttf", None),
                                         ("Poppins", "hi", "clean", "Poppins-SemiBold.ttf", "Poppins-ExtraBold.ttf"),
                                         ("Lora", "en", "elegant", "Lora.ttf", None)]:
        catalog.append({"family": fam, "script": script, "cat": cat, "files": {"regular": reg, **({"bold": bold} if bold else {})},
                        "license": "OFL-1.1", "bundled": True})
    catalog.sort(key=lambda c: (c["script"] != "hi", c["family"].lower()))
    (OUT / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=1))
    print(len(catalog), "families,", round(total / 1e6, 1), "MB new")


if __name__ == "__main__":
    main()
