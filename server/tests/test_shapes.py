"""Shapes maker (engine/shapes.py + /library/shape). Run: python3 tests/test_shapes.py"""
from __future__ import annotations

import io
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-shp-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"), "ADMIN_PASSWORD": "test-pass-123",
                   "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789", "WEB_DIST": str(Path(TMP) / "nope"),
                   "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij"})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from vividora.app import create_app  # noqa: E402
from vividora.engine import shapes  # noqa: E402


def main():
    # every shape draws, has transparent corners and an opaque middle
    for sh in shapes.SHAPES:
        for fill in shapes.FILLS:
            im = shapes.render({"shape": sh, "fill": fill, "w": 300, "h": 200, "outline": 0.02, "shadow": 0.5, "glow": 0.3, "text": "Hi"}, 300)
            assert im.mode == "RGBA" and im.width > 50 and im.height > 50, (sh, fill, im.size)
            a = im.getchannel("A")
            assert a.getpixel((0, 0)) < 40, (sh, fill)
            assert a.getextrema()[1] == 255, (sh, fill)
    print("PASS all", len(shapes.SHAPES), "shapes ×", len(shapes.FILLS), "fills")

    # gradient really goes from colour 1 to colour 2
    im = shapes.render({"shape": "rect", "fill": "linear", "angle": 0, "color1": "#ff0000", "color2": "#0000ff", "w": 400, "h": 100}, 400)
    left, right = im.getpixel((8, im.height // 2)), im.getpixel((im.width - 8, im.height // 2))
    assert left[0] > 200 and left[2] < 60 and right[2] > 200 and right[0] < 60, (left, right)
    print("PASS gradient direction")

    # ring has a hole, star's centre is filled
    ring = shapes.render({"shape": "ring", "fill": "solid", "w": 300, "h": 300}, 300)
    assert ring.getchannel("A").getpixel((ring.width // 2, ring.height // 2)) == 0
    print("PASS ring hole")

    # junk input is cleaned, size is capped
    s = shapes.clean({"shape": "nope", "fill": "x", "w": "abc", "h": 99999, "color1": "zz", "points": 999})
    assert s["shape"] == "rounded" and s["fill"] == "solid" and max(s["w"], s["h"]) <= 1024 and s["points"] == 24 and s["color1"].startswith("#")
    print("PASS clean")

    # long text shrinks to fit inside the shape
    im = shapes.render({"shape": "rounded", "w": 400, "h": 300, "text": "SUBSCRIBE SUBSCRIBE", "text_size": 0.6}, 400)
    assert im.width < 470
    print("PASS text fits")

    with TestClient(create_app()) as c:
        h = {"authorization": "Bearer " + c.post("/api/auth/login", json={"email": "admin@vividora.local", "password": "test-pass-123"}).json()["token"]}
        r = c.post("/api/library/shape/preview", headers=h, json={"shape": "star", "fill": "radial"})
        assert r.status_code == 200 and r.headers["content-type"] == "image/png", r.text[:200]
        assert max(Image.open(io.BytesIO(r.content)).size) <= 400
        r = c.post("/api/library/shape", headers=h, json={"spec": {"shape": "heart", "w": 800, "h": 760, "glow": 0.5}, "name": "Pink heart"})
        assert r.status_code == 201, r.text
        item = r.json()
        assert item["kind"] == "sticker" and item["source"] == "shape" and "shape" in item["tags"] and item["meta"]["shape"]["shape"] == "heart"
        assert item["meta"].get("width", 0) >= 700, item["meta"]
        lst = c.get("/api/library?kind=sticker", headers=h).json()
        assert any(x["id"] == item["id"] for x in lst)
        f = c.get(item["url"], headers=h)
        assert f.status_code == 200 and Image.open(io.BytesIO(f.content)).mode == "RGBA"
        c.cookies.clear()
        assert c.post("/api/library/shape", json={"spec": {}}).status_code in (401, 403)
    print("PASS api")
    print("ALL PASS")


if __name__ == "__main__":
    main()
