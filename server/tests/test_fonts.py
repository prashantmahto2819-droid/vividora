"""Font Studio: bundled font pack, font files, Hinglish → हिंदी, editor font list. Run: python3 tests/test_fonts.py"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-fonts-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"), "ADMIN_PASSWORD": "test-pass-123",
                   "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789", "WEB_DIST": str(Path(TMP) / "nope"),
                   "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij"})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fontTools.ttLib import TTFont  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from vividora.api import fonts_api  # noqa: E402
from vividora.app import create_app  # noqa: E402

FONTS = Path(__file__).resolve().parent.parent / "fonts"


def main():
    cat = fonts_api.catalog()
    hi = [c for c in cat if c["script"] == "hi"]
    en = [c for c in cat if c["script"] == "en"]
    assert len(hi) >= 55 and len(en) >= 90, (len(hi), len(en))
    # every file exists, names match the catalog family, Hindi fonts really carry Devanagari
    for c in cat:
        for kind, f in c["files"].items():
            t = TTFont(FONTS / f, lazy=True)
            fam = t["name"].getDebugName(1)
            if not c.get("bundled"):
                assert fam == c["family"], (f, fam, c["family"])
                assert (t["OS/2"].usWeightClass >= 600) == (kind == "bold"), f
            cmap = t.getBestCmap()
            assert (ord("A") in cmap) == c.get("latin", True) or kind == "bold", f
            if c["script"] == "hi":
                assert 0x915 in cmap and 0x94d in cmap, f"{f} has no Devanagari"
    lic = list((FONTS / "licenses").glob("*"))
    assert len(lic) >= len([c for c in cat if not c.get("bundled")]) - 3
    print("PASS font pack:", len(hi), "Hindi,", len(en), "English")

    # libass finds them by family name (Hindi conjuncts shaped)
    ass = Path(TMP) / "t.ass"
    ass.write_text("[Script Info]\nScriptType: v4.00+\nPlayResX: 640\nPlayResY: 360\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
                   "Style: A,Rozha One,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,5,0,0,0,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
                   "Dialogue: 0,0:00:00.00,0:00:02.00,A,,0,0,0,,प्रशांत\n", encoding="utf-8")
    p = subprocess.run(["ffmpeg", "-v", "verbose", "-y", "-f", "lavfi", "-i", "color=s=640x360:d=1", "-vf", f"ass={ass}:fontsdir={FONTS}:shaping=complex",
                        "-frames:v", "1", str(Path(TMP) / "o.png")], capture_output=True, text=True)
    assert p.returncode == 0 and "RozhaOne" in p.stderr.replace(" ", ""), p.stderr[-600:]
    print("PASS libass picks the bundled font")

    # translit: online stand-in, offline fallback, non-Latin untouched
    r = fonts_api.translit("namaste दोस्त, kaise ho!", fetch=lambda w, lang: {"namaste": ["नमस्ते", "नमस्त"], "kaise": ["कैसे"], "ho": ["हो"]}[w.lower()])
    assert r["text"] == "नमस्ते दोस्त, कैसे हो!" and r["words"][0]["options"][1] == "नमस्त" and r["online"], r

    def boom(w, lang):
        raise OSError("offline")
    r = fonts_api.translit("namaste dosto", fetch=boom)
    assert not r["online"] and r["text"].startswith("नमस्ते") and "द" in r["text"], r
    print("PASS translit")

    with TestClient(create_app()) as c:
        h = {"authorization": "Bearer " + c.post("/api/auth/login", json={"email": "admin@vividora.local", "password": "test-pass-123"}).json()["token"]}
        d = c.get("/api/fonts/catalog", headers=h).json()
        assert len(d["fonts"]) == len(cat) and d["fonts"][0]["urls"]["regular"].startswith("/api/fonts/f/") and "calligraphy" in d["cats"]
        c.cookies.clear()
        f = c.get(d["fonts"][0]["urls"]["regular"])                     # public, cached
        assert f.status_code == 200 and f.content[:4] in (b"\x00\x01\x00\x00", b"OTTO", b"true") and "immutable" in f.headers["cache-control"]
        for bad in ("..%2Fcatalog.json", "catalog.json", "x.ttf", "%2Fetc%2Fpasswd"):
            assert c.get("/api/fonts/f/" + bad).status_code == 404, bad
        assert c.get("/api/fonts/catalog").status_code in (401, 403)
        pr = c.get("/api/presets", headers=h).json()
        assert "Rozha One" in pr["fonts"] and "Pacifico" in pr["fonts"] and pr["fonts"].index("Rozha One") < pr["fonts"].index("Pacifico")
        assert c.get("/api/fonts/translit?text=", headers=h).json()["text"] == ""
        assert c.get("/api/fonts/translit?text=" + "+".join(["a"] * 61), headers=h).status_code == 422
        # AI text writer
        from vividora.engine import llm
        orig = (llm.available, llm.ask_json)
        llm.available = lambda: None
        assert c.post("/api/fonts/write", headers=h, json={"kind": "shayari"}).status_code == 409
        seen = {}
        llm.available = lambda: "gemini"
        def fake(prompt, **kw):
            seen["p"] = prompt
            return {"items": ["दोस्ती का रिश्ता\n  सबसे प्यारा  ", "दोस्ती का रिश्ता\nसबसे प्यारा", "", "यारी है ईमान"]}
        llm.ask_json = fake
        r = c.post("/api/fonts/write", headers=h, json={"kind": "shayari", "topic": "दोस्ती", "lang": "hi"})
        assert r.status_code == 200 and r.json()["items"] == ["दोस्ती का रिश्ता\nसबसे प्यारा", "यारी है ईमान"], r.text
        assert "दोस्ती" in seen["p"] and "Devanagari" in seen["p"]
        llm.available, llm.ask_json = orig
    print("PASS api")
    print("ALL PASS")


if __name__ == "__main__":
    main()
