"""Several timelines in one project (api/timelines_api.py). Run: python3 tests/test_timelines.py"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-tl-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"), "ADMIN_PASSWORD": "test-pass-123",
                   "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789", "WEB_DIST": str(Path(TMP) / "nope"),
                   "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij"})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from starlette.testclient import TestClient  # noqa: E402

from vividora import db, queue, service  # noqa: E402
from vividora.app import create_app  # noqa: E402


def main():
    with TestClient(create_app()) as c:
        h = {"authorization": "Bearer " + c.post("/api/auth/login", json={"email": "admin@vividora.local", "password": "test-pass-123"}).json()["token"]}
        me = db.row(db.conn().execute("SELECT * FROM users WHERE email = 'admin@vividora.local'").fetchone())
        pid = db.new_id()
        long_cut = {"effects": {"titles": [{"_id": "t1", "text": "Long", "start": 1, "end": 3}], "broll": [], "sfx": []}, "presets": ["yt-long"]}
        with db.tx() as cx:
            db.insert(cx, "projects", {"id": pid, "workspace_id": me["workspace_id"], "title": "talk", "status": "review_cuts",
                                       "meta": {"duration": 60.0, "has_audio": True}, "edl": {"duration": 60.0, "cuts": [{"id": "k1", "start": 5, "end": 6, "enabled": True}]},
                                       "settings": {"render": long_cut, "autocut": {"x": 1}}, "created_at": db.now(), "updated_at": db.now()})
        v = c.get(f"/api/projects/{pid}/timelines", headers=h).json()
        assert v["active"] == "main" and [t["name"] for t in v["timelines"]] == ["मुख्य"] and v["timelines"][0]["output_seconds"] == 59.0

        # a 60-second version as a copy, switched to at once
        r = c.post(f"/api/projects/{pid}/timelines", headers=h, json={"name": "Reel 60s", "from": "current", "switch": True})
        assert r.status_code < 300, r.text
        v = r.json()
        reel = next(t for t in v["timelines"] if t["name"] == "Reel 60s")
        assert v["active"] == reel["id"] and reel["items"] == 1
        # edit the reel the normal way (as the editor does)
        p = db.get("projects", pid)
        r = c.patch(f"/api/projects/{pid}", headers=h, json={"settings": {"render": {"effects": {"titles": [{"_id": "t2", "text": "Reel", "start": 0, "end": 2}], "broll": [], "sfx": []},
                                                                                     "presets": ["ig-reel"]}},
                                                                 "edl": {"cuts": [{"id": "k9", "start": 10, "end": 40, "enabled": True}]}})
        assert r.status_code == 200
        # back to the long cut: its own text, presets and cuts are back; the reel kept its own
        r = c.post(f"/api/projects/{pid}/timelines/main/switch", headers=h)
        assert r.status_code == 200, r.text
        p = db.get("projects", pid)
        assert p["settings"]["render"]["effects"]["titles"][0]["text"] == "Long" and p["settings"]["render"]["presets"] == ["yt-long"]
        assert [x["id"] for x in p["edl"]["cuts"]] == ["k1"] and p["settings"]["autocut"] == {"x": 1}, "other settings stay"
        v = c.get(f"/api/projects/{pid}/timelines", headers=h).json()
        rv = next(t for t in v["timelines"] if t["name"] == "Reel 60s")
        assert rv["output_seconds"] == 30.0 and rv["presets"] == ["ig-reel"] and not rv["active"]
        c.post(f"/api/projects/{pid}/timelines/{rv['id']}/switch", headers=h)
        p = db.get("projects", pid)
        assert p["settings"]["render"]["effects"]["titles"][0]["text"] == "Reel" and [x["id"] for x in p["edl"]["cuts"]] == ["k9"]
        assert db.rows(db.conn().execute("SELECT note FROM history WHERE project_id = ? AND note LIKE 'timeline%'", (pid,))), "switching is in history"

        # rename, blank, copy of a stored one, delete rules
        assert c.patch(f"/api/projects/{pid}/timelines/{rv['id']}", headers=h, json={"name": "Reel"}).json()["timelines"][1]["name"] == "Reel"
        v = c.post(f"/api/projects/{pid}/timelines", headers=h, json={"name": "Empty", "from": "blank"}).json()
        emp = next(t for t in v["timelines"] if t["name"] == "Empty")
        assert emp["items"] == 0 and emp["output_seconds"] == 60.0
        v = c.post(f"/api/projects/{pid}/timelines", headers=h, json={"name": "Long copy", "from": "main"}).json()
        assert next(t for t in v["timelines"] if t["name"] == "Long copy")["items"] == 1
        assert c.delete(f"/api/projects/{pid}/timelines/{rv['id']}", headers=h).status_code == 422, "the open one stays"
        assert c.delete(f"/api/projects/{pid}/timelines/{emp['id']}", headers=h).status_code == 200
        assert c.post(f"/api/projects/{pid}/timelines/nope/switch", headers=h).status_code == 404
        # not while a render runs
        with db.tx() as cx:
            queue.enqueue(cx, pid, "render", {"preset": "ig-reel"})
        assert c.post(f"/api/projects/{pid}/timelines/main/switch", headers=h).status_code == 409
        # a render says which timeline it came from
        with db.tx() as cx:
            jobs = service.request_render(cx, db.get("projects", pid), {})
        assert jobs and jobs[0]["payload"].get("timeline") == "Reel"
    print("ALL PASS")


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
