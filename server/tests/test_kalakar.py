"""Vividora Kalakar calligraphy fonts: ornaments joined by anchors, markers pick forms, word ends get a swash,
conjuncts keep shaping, any Devanagari font can be turned Kalakar on demand. Run: python3 tests/test_kalakar.py"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-kal-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"), "ADMIN_PASSWORD": "test-pass-123",
                   "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789", "WEB_DIST": str(Path(TMP) / "nope"),
                   "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij"})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fontTools.ttLib import TTFont  # noqa: E402
from PIL import Image, ImageDraw, ImageFont, features  # noqa: E402

from vividora.engine import kalakar  # noqa: E402

FONTS = Path(__file__).resolve().parent.parent / "fonts"
M = {k: chr(v[2]) for k, v in kalakar.STYLES.items()}


def ink(font, text):
    im = Image.new("L", (1600, 600), 0)
    ImageDraw.Draw(im).text((400, 200), text, font=font, fill=255)
    return im.getbbox(), sum(1 for p in im.getdata() if p > 128)


def main():
    cat = [c for c in json.loads((FONTS / "catalog.json").read_text()) if c.get("kalakar")]
    assert {c["family"] for c in cat} >= {"Vividora Mayur", "Vividora Rekha", "Vividora Lekhni", "Vividora Shahi", "Vividora Toofan"}, cat
    for c in cat:
        for f in c["files"].values():
            t = TTFont(FONTS / f)
            cm = t.getBestCmap()
            assert t["name"].getDebugName(1) == c["family"]
            assert all(cm.get(cp) == f"vd.{k}" for k, (_, _, cp) in kalakar.STYLES.items()), f
            gsub = [fr.FeatureTag for fr in t["GSUB"].table.FeatureList.FeatureRecord]
            gpos = [fr.FeatureTag for fr in t["GPOS"].table.FeatureList.FeatureRecord]
            assert "calt" in gsub and gsub == sorted(gsub) and "mark" in gpos, f
            assert t["GDEF"].table.GlyphClassDef.classDefs["vd.t1"] == 3
            assert t["glyf"]["vd.t1"].numberOfContours >= 2 and t["glyf"]["vd.orn.h1"].numberOfContours >= 2
            assert os.path.getsize(FONTS / f) < 800_000, f
    print("PASS", len(cat), "families: ornaments, markers, calt, anchors")

    if features.check("raqm"):
        fnt = ImageFont.truetype(str(FONTS / "VividoraMayur-Regular.ttf"), 90, layout_engine=ImageFont.Layout.RAQM)
        src = ImageFont.truetype(str(FONTS / "Tillana-Regular.ttf"), 90, layout_engine=ImageFont.Layout.RAQM)
        # word end: automatic swash below the line, switched off by "plain"
        (_, _, _, auto_b), _ = ink(fnt, "राम")
        (_, _, _, plain_b), _ = ink(fnt, "राम" + M["plain"])
        (_, _, _, base_b), _ = ink(src, "राम")
        assert auto_b > plain_b + 15 and abs(plain_b - base_b) <= 3, (auto_b, plain_b, base_b)
        # every tail form changes the letter, on a conjunct too; the conjunct itself stays one shape
        _, n0 = ink(fnt, "प्र" + M["plain"] + "म" + M["plain"])
        for t in ("t1", "t2", "t4", "t5", "t6", "t7", "t8"):
            _, n = ink(fnt, "प्र" + M[t] + "म" + M["plain"])
            assert n > n0 * 1.04, (t, n0, n)
        bb_k, _ = ink(fnt, "प्र" + M["plain"])
        bb_s, _ = ink(src, "प्र")
        assert abs((bb_k[2] - bb_k[0]) - (bb_s[2] - bb_s[0])) <= 3, (bb_k, bb_s)
        # Alom (left) and Wilom (right) head-line swashes
        (l0, *_), _ = ink(fnt, "जय" + M["plain"])
        (l1, *_), _ = ink(fnt, "ज" + M["h1"] + "य" + M["plain"])
        assert l1 < l0 - 30, (l0, l1)
        (_, _, r0, _), _ = ink(fnt, "जय" + M["plain"])
        (_, _, r1, _), _ = ink(fnt, "जय" + M["r4"])
        assert r1 > r0 + 30, (r0, r1)
        # आ की मात्रा above, decorated matras, decorated bindu — each changes the drawing
        for txt, k in (("रा", "a1"), ("रा", "a6"), ("से", "e1"), ("कि", "m2"), ("की", "n1"), ("कु", "u1"), ("हं", "b2"), ("हं", "b3")):
            _, a = ink(fnt, txt + M["plain"])
            _, b = ink(fnt, txt + M[k] + M["plain"])
            assert b != a, (txt, k)
        # an ornament on a letter with no place for it is dropped, not drawn loose
        _, nr = ink(fnt, "र" + M["plain"])
        _, nt = ink(fnt, "र" + M["t1"])
        assert nr == nt, (nr, nt)
        (_, _, _, by0), _ = ink(fnt, "Joy")
        (_, _, _, by1), _ = ink(fnt, "Joy\uFE02")
        assert by1 > by0 + 10, (by0, by1)
        print("PASS shaping: auto swash, 8 tails, Alom-Wilom, matras, bindu, safe on र, English swash in the same font")
    else:
        print("SKIP shaping checks (no raqm)")

    # on demand: any Devanagari font → Kalakar version, via the API
    from starlette.testclient import TestClient
    from vividora.app import create_app
    with TestClient(create_app()) as c:
        h = {"authorization": "Bearer " + c.post("/api/auth/login", json={"email": "admin@vividora.local", "password": "test-pass-123"}).json()["token"]}
        st = c.get("/api/fonts/kalakar/styles", headers=h).json()
        from vividora.engine import swash
        assert len(st["styles"]) == len(kalakar.STYLES) + len(swash.STYLES) and st["styles"]["t1"]["char"] == M["t1"]
        assert c.post("/api/fonts/kalakar", headers=h, json={"family": "Vividora Mayur"}).status_code in (404, 422)
        # an English font → its Swash version
        r = c.post("/api/fonts/kalakar", headers=h, json={"family": "Pacifico"})
        assert r.status_code == 202 and r.json()["family"] == "Pacifico Swash", r.text
        for _ in range(120):
            s2 = c.get(f"/api/fonts/kalakar/{r.json()['job']}", headers=h).json()
            if s2["status"] != "running":
                break
            time.sleep(0.5)
        assert s2["status"] == "done", s2
        if features.check("raqm"):
            from vividora.api import fonts_api
            pf = next(fonts_api.gen_dir().glob("PacificoSwash-*.ttf"))
            fs = ImageFont.truetype(str(pf), 90, layout_engine=ImageFont.Layout.RAQM)
            (l0, _, r0, b0), _ = ink(fs, "hello")
            (l1, _, _, _), _ = ink(fs, "h\uFE00ello")          # entry swash reaches out to the left
            (_, _, _, b3), _ = ink(fs, "jo\uFE02y")            # no 'o' loop: plain
            (_, _, _, b4), _ = ink(fs, "joy\uFE02")            # y loops under the word
            assert l1 < l0 - 20 and b4 > b3 + 10, (l0, l1, b3, b4)
            print("PASS English swash (Pacifico Swash): entry, descender loop")
        assert c.post("/api/fonts/kalakar", headers=h, json={"family": "Nope"}).status_code == 404
        r = c.post("/api/fonts/kalakar", headers=h, json={"family": "Sura"})
        assert r.status_code == 202, r.text
        job = r.json()["job"]
        for _ in range(120):
            s = c.get(f"/api/fonts/kalakar/{job}", headers=h).json()
            if s["status"] != "running":
                break
            time.sleep(0.5)
        assert s["status"] == "done", s
        fonts = c.get("/api/fonts/catalog", headers=h).json()["fonts"]
        sk = next(x for x in fonts if x["family"] == "Sura Kalakar")
        assert sk["kalakar"] and sk["generated"] and sk["urls"]["regular"].startswith("/api/fonts/f/")
        assert c.get(sk["urls"]["regular"]).status_code == 200
        assert "Sura Kalakar" in c.get("/api/presets", headers=h).json()["fonts"]
        # the renderer sees it
        from vividora.engine.render import fonts_with
        d = fonts_with(None, Path(TMP) / "w")
        assert any(p.name.startswith("SuraKalakar") for p in d.iterdir()), list(d.iterdir())[:5]
        # asking again returns the ready font
        assert c.post("/api/fonts/kalakar", headers=h, json={"family": "Sura"}).json()["status"] == "done"
    print("PASS on-demand Kalakar (API, catalog, presets, renderer)")
    print("ALL PASS")


if __name__ == "__main__":
    main()
