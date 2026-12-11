"""Build the Vividora Kalakar flagship families (calligraphy fonts) with server/vividora/engine/kalakar.py.

  python3 tools/build_kalakar.py [Family …]

Any other free Devanagari font gets the same treatment on demand from the Font Studio ("कलाकार version बनाओ").
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
from vividora.engine import kalakar  # noqa: E402

FONTS = ROOT / "server" / "fonts"
FAMILIES = [  # base file, new family, Hindi name
    ("Tillana-Regular.ttf", "Vividora Mayur", "मयूर"),
    ("Tillana-Bold.ttf", "Vividora Mayur", "मयूर"),
    ("Amita-Regular.ttf", "Vividora Rekha", "रेखा"),
    ("Amita-Bold.ttf", "Vividora Rekha", "रेखा"),
    ("Kalam-Regular.ttf", "Vividora Lekhni", "लेखनी"),
    ("Kalam-Bold.ttf", "Vividora Lekhni", "लेखनी"),
    ("RozhaOne-Regular.ttf", "Vividora Shahi", "शाही"),
    ("YatraOne-Regular.ttf", "Vividora Toofan", "तूफ़ान"),
]
slug = lambda s: re.sub(r"[^A-Za-z0-9]", "", s)


def main():
    only = set(sys.argv[1:])
    cat_p = FONTS / "catalog.json"
    cat = json.loads(cat_p.read_text())
    keep = [c for c in cat if not c.get("kalakar")]
    old = {c["family"]: c for c in cat if c.get("kalakar")}
    fams = {}
    for base, fam, hi in FAMILIES:
        if only and fam not in only:
            if fam in old:
                fams[fam] = old[fam]
            continue
        src = FONTS / base
        bold = "Bold" in base
        out = FONTS / f"{slug(fam)}-{'Bold' if bold else 'Regular'}.ttf"
        t0 = time.time()
        info = kalakar.build(src, fam, out)
        print(f"{out.name}: {info} {round(out.stat().st_size / 1024)} KB {time.time() - t0:.0f}s")
        e = fams.setdefault(fam, {"family": fam, "script": "hi", "cat": "kalakar", "files": {}, "license": "OFL-1.1", "kalakar": True,
                                  "hindi": hi, "base": base.split("-")[0], "latin": True})
        e["files"]["bold" if bold else "regular"] = out.name
        lic = FONTS / "licenses" / f"{base.split('-')[0]}-OFL.txt"
        if lic.exists():
            (FONTS / "licenses" / f"{slug(fam)}-OFL.txt").write_text(
                f"{fam} — calligraphy forms added by Vividora Kalakar to {base.split('-')[0]} (renamed as the OFL requires).\n"
                "Released under the same SIL Open Font License 1.1:\n\n" + lic.read_text())
    cat_p.write_text(json.dumps(list(fams.values()) + keep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
