"""/api/v1 editing (api/edit_api.py): read, edit (all or nothing, with history), permissions. Run: python3 tests/test_edit_api.py"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-editapi-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"), "ADMIN_PASSWORD": "test-pass-123",
                   "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789", "WEB_DIST": str(Path(TMP) / "nope"),
                   "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij"})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from starlette.testclient import TestClient  # noqa: E402

from vividora import db  # noqa: E402
from vividora.app import create_app  # noqa: E402


def main():
    with TestClient(create_app()) as c:
        def login(email, pw):
            return {"authorization": "Bearer " + c.post("/api/auth/login", json={"email": email, "password": pw}).json()["token"]}
        admin = login("admin@vividora.local", "test-pass-123")
        me = db.row(db.conn().execute("SELECT * FROM users WHERE email = 'admin@vividora.local'").fetchone())
        pid = db.new_id()
        with db.tx() as cx:
            db.insert(cx, "projects", {"id": pid, "workspace_id": me["workspace_id"], "title": "Goa trip", "status": "review_cuts",
                                       "meta": {"duration": 20.0, "has_audio": True}, "edl": {"duration": 20.0, "cuts": []},
                                       "settings": {"render": {"effects": {"titles": [], "broll": [], "sfx": []}}}, "created_at": db.now(), "updated_at": db.now()})
        key = c.post("/api/keys", headers=admin, json={"name": "agent", "role": "editor"}).json()
        vk = {"authorization": "Bearer " + (key.get("key") or key.get("token"))}
        vkey_view = c.post("/api/keys", headers=admin, json={"name": "reader", "role": "viewer"}).json()
        vv = {"authorization": "Bearer " + (vkey_view.get("key") or vkey_view.get("token"))}

        assert [p["title"] for p in c.get("/api/v1/projects?q=goa", headers=vk).json()["projects"]] == ["Goa trip"]
        tl = c.get(f"/api/v1/projects/{pid}", headers=vk).json()
        assert tl["output_seconds"] == 20.0 and tl["titles"] == []

        ops = [{"op": "add_title", "text": "Day 1", "start": 3, "end": 6}, {"op": "cut", "start": 10, "end": 12, "transition": "x_dissolve"}]
        r = c.post(f"/api/v1/projects/{pid}/edit", headers=vk, json={"ops": ops, "dry_run": True})
        assert r.status_code == 200 and r.json()["dry_run"] and r.json()["timeline"]["output_seconds"] == 18.0
        assert c.get(f"/api/v1/projects/{pid}", headers=vk).json()["titles"] == [], "dry run saves nothing"
        r = c.post(f"/api/v1/projects/{pid}/edit", headers=vk, json={"ops": ops})
        assert r.status_code == 200, r.text
        tl = r.json()["timeline"]
        assert tl["titles"][0]["text"] == "Day 1" and tl["cuts"][0]["transition"] == "x_dissolve" and tl["output_seconds"] == 18.0
        h = db.rows(db.conn().execute("SELECT note FROM history WHERE project_id = ?", (pid,)))
        assert h and h[-1]["note"].startswith("API: "), h

        # all or nothing: a bad second op leaves the first unsaved
        r = c.post(f"/api/v1/projects/{pid}/edit", headers=vk, json={"ops": [{"op": "add_title", "text": "x", "start": 1}, {"op": "nope"}]})
        assert r.status_code == 422 and "op #2" in r.json()["error"]
        assert len(c.get(f"/api/v1/projects/{pid}", headers=vk).json()["titles"]) == 1

        # a viewer key reads but cannot edit; no key → 401; another person's project id → 404
        assert c.get(f"/api/v1/projects/{pid}", headers=vv).status_code == 200
        assert c.post(f"/api/v1/projects/{pid}/edit", headers=vv, json={"ops": ops}).status_code == 403
        c.cookies.clear()
        assert c.get(f"/api/v1/projects/{pid}").status_code == 401
        assert c.get("/api/v1/projects/nope", headers=vk).status_code == 404
        # library listing and the asset download guard
        assert "items" in c.get("/api/v1/library?kind=sfx&limit=2", headers=vk).json()
        assert c.get("/api/v1/assets/nope", headers=vk).status_code == 404
    print("ALL PASS")


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
