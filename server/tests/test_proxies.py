"""Preview proxies for heavy Library videos (engine/proxies.py + api/library.py). Run: python3 tests/test_proxies.py"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

TMP = tempfile.mkdtemp(prefix="vividora-px-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"), "ADMIN_PASSWORD": "test-pass-123",
                   "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789", "WEB_DIST": str(Path(TMP) / "nope"),
                   "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij"})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from starlette.testclient import TestClient  # noqa: E402

from vividora import db, storage  # noqa: E402
from vividora.app import create_app  # noqa: E402
from vividora.engine import proxies  # noqa: E402


def clip(name, size):
    p = Path(TMP) / name
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={size}:r=30:d=2", "-f", "lavfi", "-i", "sine=d=2",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(p)], check=True)
    return p.read_bytes()


def main():
    assert proxies.needs_proxy("broll", {"width": 3840, "height": 2160}) and proxies.needs_proxy("broll", {"width": 1280, "height": 720, "codec": "hevc"})
    assert not proxies.needs_proxy("broll", {"width": 1280, "height": 720, "codec": "h264", "duration": 10, "size": 4_000_000})
    assert not proxies.needs_proxy("image", {"width": 4000, "height": 3000})
    with TestClient(create_app()) as c:
        h = {"authorization": "Bearer " + c.post("/api/auth/login", json={"email": "admin@vividora.local", "password": "test-pass-123"}).json()["token"]}
        big = c.put("/api/library?kind=broll&filename=big.mp4", headers={**h, "content-type": "application/octet-stream"}, content=clip("big.mp4", "1920x1080")).json()
        small = c.put("/api/library?kind=broll&filename=small.mp4", headers={**h, "content-type": "application/octet-stream"}, content=clip("small.mp4", "640x360")).json()
        assert big["meta"].get("codec") == "h264"
        proxies.wait_idle(300)
        items = {x["id"]: x for x in c.get("/api/library?kind=broll", headers=h).json()}
        b, s = items[big["id"]], items[small["id"]]
        assert b.get("proxy_url") and not s.get("proxy_url"), (b.get("proxy_url"), s.get("proxy_url"))
        u = urlparse(b["proxy_url"])
        r = c.get(u.path + "?" + u.query)
        assert r.status_code == 200 and r.headers["content-type"] == "video/mp4" and len(r.content) > 1000
        out = Path(TMP) / "got.mp4"
        out.write_bytes(r.content)
        wh = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(out)],
                            capture_output=True, text=True).stdout.strip()
        assert wh == "960,540", wh
        assert c.get(u.path + "?t=bad").status_code == 401
        rel = db.get("library", big["id"])["meta"]["proxy"]
        assert storage.abs_path(rel).exists()
        assert c.delete(f"/api/library/{big['id']}", headers=h).status_code < 300
        assert not storage.abs_path(rel).exists(), "the proxy goes with the item"
    print("ALL PASS")


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
