"""Chunked Library upload (/library/uploads …): big montage clips / songs go in pieces, resume after a drop.
Run: python3 tests/test_library_chunked.py"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-lup-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"), "ADMIN_PASSWORD": "test-pass-123",
                   "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789", "WEB_DIST": str(Path(TMP) / "nope"),
                   "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij"})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from starlette.testclient import TestClient  # noqa: E402

from vividora.app import create_app  # noqa: E402


def main():
    vid = Path(TMP) / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=4", "-f", "lavfi", "-i", "sine=f=300:d=4",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(vid)], check=True)
    data = vid.read_bytes()
    with TestClient(create_app()) as c:
        h = {"authorization": "Bearer " + c.post("/api/auth/login", json={"email": "admin@vividora.local", "password": "test-pass-123"}).json()["token"]}
        assert c.post("/api/library/uploads", headers=h, json={"kind": "broll", "filename": "x.exe", "size": 10}).status_code == 422
        assert c.post("/api/library/uploads", headers=h, json={"kind": "nope", "filename": "a.mp4", "size": 10}).status_code == 422
        st = c.post("/api/library/uploads", headers=h, json={"kind": "broll", "filename": "मेरा clip.mp4", "size": len(data), "tags": "montage"}).json()
        uid, chunk = st["upload_id"], 64 * 1024
        assert st["received"] == 0 and st["chunk"] == 8 * 1024 * 1024
        put = lambda off, b, sha=None: c.put(f"/api/library/uploads/{uid}/chunk", headers={**h, "x-offset": str(off), **({"x-sha256": sha} if sha else {})}, content=b)
        # wrong offset → 409 with where the server is
        r = put(5, data[5:10])
        assert r.status_code == 409 and r.json()["received"] == 0
        # first piece, then a "dropped connection": start again → resumes at the same byte
        assert put(0, data[:chunk], hashlib.sha256(data[:chunk]).hexdigest()).json()["received"] == chunk
        again = c.post("/api/library/uploads", headers=h, json={"kind": "broll", "filename": "मेरा clip.mp4", "size": len(data), "tags": "montage"}).json()
        assert again["upload_id"] == uid and again["received"] == chunk
        # damaged piece is refused and cut back
        r = put(chunk, data[chunk:2 * chunk], "0" * 64)
        assert r.status_code == 422 and r.json()["received"] == chunk
        # finishing early is refused
        assert c.post(f"/api/library/uploads/{uid}/finish", headers=h, json={}).status_code == 409
        off = chunk
        while off < len(data):
            off = put(off, data[off: off + chunk]).json()["received"]
        assert c.get(f"/api/library/uploads/{uid}", headers=h).json()["received"] == len(data)
        r = c.post(f"/api/library/uploads/{uid}/finish", headers=h, json={})
        assert r.status_code == 201, r.text
        it = r.json()
        assert it["kind"] == "broll" and it["size"] == len(data) and it["meta"]["duration"] > 3.5 and it["tags"] == "montage", it
        f = c.get(it["url"], headers=h)
        assert f.status_code == 200 and f.content == data
        # the partial is gone; the id can't be finished twice
        assert c.post(f"/api/library/uploads/{uid}/finish", headers=h, json={}).status_code == 404
        assert c.get("/api/library/uploads/../../etc", headers=h).status_code == 404
        # a fake video is refused at the end and leaves nothing behind
        fake = b"not a video at all" * 100
        st = c.post("/api/library/uploads", headers=h, json={"kind": "broll", "filename": "fake.mp4", "size": len(fake)}).json()
        put2 = c.put(f"/api/library/uploads/{st['upload_id']}/chunk", headers={**h, "x-offset": "0"}, content=fake)
        assert put2.status_code == 200
        assert c.post(f"/api/library/uploads/{st['upload_id']}/finish", headers=h, json={}).status_code in (415, 422)
        c.cookies.clear()
        assert c.post("/api/library/uploads", json={"kind": "broll", "filename": "a.mp4", "size": 10}).status_code in (401, 403)
    print("PASS chunked library upload (resume, hash check, fake file refused)")
    print("ALL PASS")


if __name__ == "__main__":
    main()
