"""Client review links: owner makes a link for a render → the client (no login) opens the page, streams the video with
seeking, leaves comments pinned to moments → the owner sees them, ticks them off, revokes the link.

    python3 tests/test_review_links.py
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-review-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"), "ADMIN_PASSWORD": "test-pass-123",
                   "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789", "WEB_DIST": str(Path(TMP) / "nope")})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from starlette.testclient import TestClient  # noqa: E402

from vividora import db, storage  # noqa: E402
from vividora.app import create_app  # noqa: E402


def main() -> None:
    with TestClient(create_app()) as client:
        tok = client.post("/api/auth/login", json={"email": "admin@vividora.local", "password": "test-pass-123"}).json()["token"]
        h = {"authorization": f"Bearer {tok}"}
        pid = client.post("/api/projects", json={"title": "Client ad"}, headers=h).json()["id"]
        rel = f"ws_x/{pid}/out.mp4"
        dst = storage.ensure_parent(rel)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=3", "-pix_fmt", "yuv420p", str(dst)], check=True)
        aid = db.new_id()
        with db.tx() as c:
            db.insert(c, "assets", {"id": aid, "project_id": pid, "kind": "render", "label": "youtube", "path": rel, "size": dst.stat().st_size,
                                    "mime": "video/mp4", "meta": {"duration": 3.0, "width": 320, "height": 240}, "created_at": db.now()})
        assert client.post(f"/api/projects/{pid}/reviews", json={"asset_id": "nope"}, headers=h).status_code == 404
        r = client.post(f"/api/projects/{pid}/reviews", json={"asset_id": aid, "days": 7}, headers=h)
        assert r.status_code == 201, r.text
        rv = r.json()["review"]
        assert rv["url"].startswith("http") and "/review/" in rv["url"] and "token" not in rv
        path = "/review/" + rv["url"].split("/review/", 1)[1]
        # client side — no login
        page = client.get(path)
        assert page.status_code == 200 and "Add comment" in page.text and page.headers.get("x-robots-tag") == "noindex"
        info = client.get(path + "/info").json()
        assert info["title"] == "Client ad" and info["comments"] == [] and info["download"] is False
        v = client.get(path + "/video", headers={"Range": "bytes=0-99"})
        assert v.status_code == 206 and len(v.content) == 100, (v.status_code, len(v.content))
        assert "attachment" not in (client.get(path + "/video?download=1").headers.get("content-disposition") or "")  # download off
        assert client.post(path + "/comments", json={"name": "Ravi", "t": 1.25, "text": "  "}).status_code == 422
        c1 = client.post(path + "/comments", json={"name": "Ravi", "t": 1.25, "text": "logo थोड़ा बड़ा करें <b>"})
        assert c1.status_code == 201, c1.text
        client.post(path + "/comments", json={"t": "x", "text": "end card पर number डालें"})
        info = client.get(path + "/info").json()
        assert [c["name"] for c in info["comments"]] == ["Ravi", "Client"] and info["comments"][0]["t"] == 1.25 and info["comments"][1]["t"] == 0
        # owner side
        lst = client.get(f"/api/projects/{pid}/reviews", headers=h).json()["reviews"]
        assert len(lst) == 1 and lst[0]["open"] == 2
        cid = lst[0]["comments"][0]["id"]
        assert client.patch(f"/api/projects/{pid}/reviews/{rv['id']}/comments/{cid}", json={"done": True}, headers=h).status_code == 200
        assert client.get(f"/api/projects/{pid}/reviews", headers=h).json()["reviews"][0]["open"] == 1
        # a forged / other-kind token is refused
        assert client.get("/review/abc.def.ghi/info").status_code == 404
        from vividora.security import make_token
        assert client.get("/review/" + make_token(f"{pid}:{rv['id']}", kind="pub", hours=1) + "/info").status_code == 404
        # revoke → the link stops working
        assert client.delete(f"/api/projects/{pid}/reviews/{rv['id']}", headers=h).status_code == 200
        assert client.get(path + "/info").status_code == 404 and client.get(path).status_code == 404
        assert client.post(path + "/comments", json={"text": "late"}).status_code == 404
        # download allowed when the owner says so
        rv2 = client.post(f"/api/projects/{pid}/reviews", json={"asset_id": aid, "download": True}, headers=h).json()["review"]
        p2 = "/review/" + rv2["url"].split("/review/", 1)[1]
        assert "attachment" in client.get(p2 + "/video?download=1").headers.get("content-disposition", "")
    print("PASS review links: create → client page, video (range), comments → owner list, ✓ done, revoke, download switch")
    print("ALL PASS")


if __name__ == "__main__":
    main()
