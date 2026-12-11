"""Voice isolation (engine/stems.py, api/stems_api.py). Run: python3 tests/test_stems.py

1. Basic: a cleaned voice subtracted from the mix takes the voice out of the music (time + level matched).
2. fal.ai Demucs with a stand-in server: pieces, four stems → voice + music, cost counted.
3. premix: each part at its own level.
4. API: start / busy / state for a project; a library sound → two new library items in the same folder; folders respected.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-stems-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"), "ADMIN_PASSWORD": "test-pass-123",
                   "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789", "WEB_DIST": str(Path(TMP) / "nope"),
                   "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij"})
os.environ.pop("FAL_KEY", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402

from vividora.engine import stems  # noqa: E402

D = Path(TMP) / "audio"
D.mkdir()


def ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)


def db_of(x) -> float:
    return float(10 * np.log10((x * x).mean() + 1e-12))


def make_inputs():
    ff("-f", "lavfi", "-i", "sine=f=220:d=8,volume=0.4,tremolo=f=3:d=1", "-f", "lavfi", "-i", "anoisesrc=d=8:c=pink:a=0.05",
       "-filter_complex", "[0][1]amix=2:normalize=0,aformat=sample_rates=48000:channel_layouts=mono", str(D / "voice.wav"))
    ff("-f", "lavfi", "-i", "sine=f=523:d=8,volume=0.15", "-f", "lavfi", "-i", "sine=f=659:d=8,volume=0.15",
       "-filter_complex", "[0][1]amix=2:normalize=0,aformat=sample_rates=48000:channel_layouts=stereo", str(D / "music.wav"))
    ff("-i", str(D / "voice.wav"), "-i", str(D / "music.wav"), "-filter_complex", "[0]aformat=channel_layouts=stereo[v];[v][1]amix=2:normalize=0",
       str(D / "mix.wav"))
    # what a denoiser hands back: the voice, a few ms late and a little quieter
    ff("-i", str(D / "voice.wav"), "-af", "adelay=6,volume=0.8", str(D / "clean.wav"))


def test_basic():
    r = stems.separate(D / "mix.wav", D / "w", method="basic", clean=D / "clean.wav")
    assert r["method"] == "basic" and r["cost"] == 0 and abs(r["duration"] - 8) < 0.05, r
    assert abs(stems._duration(r["voice"]) - 8) < 0.02 and abs(stems._duration(r["music"]) - 8) < 0.02
    v, m, mu = stems._read(D / "voice.wav").mean(1), stems._read(D / "music.wav").mean(1), stems._read(r["music"]).mean(1)
    n = min(len(v), len(mu))
    before, after = db_of(v[:n]), db_of(mu[:n] - m[:n])
    assert after < before - 20, (before, after)                       # the voice is (nearly) gone from the music
    assert abs(db_of(mu[:n]) - db_of(m[:n])) < 1.5                     # and the music itself stays
    print(f"PASS basic: voice in the music {before:.1f} dB → {after:.1f} dB")


class _Fal(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        p = D / self.path.lstrip("/")
        data = p.read_bytes()
        self.send_response(200)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def test_fal():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Fal)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    for k, src in (("vocals", "voice.wav"), ("drums", "music.wav")):
        ff("-i", str(D / src), "-t", "3", str(D / f"fal_{k}.wav"))
    ff("-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "3", str(D / "fal_bass.wav"))
    ff("-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "3", str(D / "fal_other.wav"))
    calls = []

    def call(method, url, body, headers, timeout=120):
        assert url.endswith("fal-ai/demucs") and body["audio_url"].startswith("data:audio/mpeg;base64,")
        assert body["stems"] == ["vocals", "drums", "bass", "other"] and body["output_format"] == "wav"
        calls.append(body["model"])
        return {k: {"url": f"{base}/fal_{k}.wav", "content_type": "audio/wav"} for k in ("vocals", "drums", "bass", "other")}

    os.environ["FAL_KEY"] = "test"
    old = stems.FAL_PIECE
    stems.FAL_PIECE = 3.0        # 8 s → 3 pieces
    try:
        assert stems.choose("auto") == "fal" and stems.choose("local") == "fal"   # no Demucs here → the next possible way
        r = stems.separate(D / "mix.wav", D / "wf", method="fal", call=call)
    finally:
        stems.FAL_PIECE = old
        os.environ.pop("FAL_KEY", None)
        srv.shutdown()
    assert r["method"] == "fal" and len(calls) == 3 and calls[0] == "htdemucs", (r, calls)
    assert abs(stems._duration(r["voice"]) - 8) < 0.02 and abs(stems._duration(r["music"]) - 8) < 0.02
    assert abs(r["cost"] - round(8 * 0.0007, 4)) < 1e-6, r["cost"]
    print("PASS fal: 3 pieces, four stems → voice + music, cost", r["cost"])


def test_premix():
    vo, mu = D / "voice.wav", D / "music.wav"
    only_v = stems._read(stems.premix(vo, mu, D / "pv.wav", voice_vol=1, music_vol=0)).mean(1)
    only_m = stems._read(stems.premix(vo, mu, D / "pm.wav", voice_vol=0, music_vol=1)).mean(1)
    v, m = stems._read(vo).mean(1), stems._read(mu).mean(1)
    n = min(len(v), len(only_v))
    assert db_of(only_v[:n] - v[:n]) < db_of(v[:n]) - 30 and db_of(only_m[:n] - m[:n]) < db_of(m[:n]) - 30
    loud = stems._read(stems.premix(vo, mu, D / "pl.wav", voice_vol=2, music_vol=0)).mean(1)
    assert 5 < db_of(loud[:n]) - db_of(only_v[:n]) < 7
    tel = stems._read(stems.premix(vo, mu, D / "pt.wav", voice_vol=1, music_vol=0, voice_filters="highpass=f=300,lowpass=f=3000")).mean(1)
    assert db_of(tel[:n]) < db_of(only_v[:n]) - 3, "the voice filters reach the voice"
    print("PASS premix: levels per part, filters on the voice only")


def test_api():
    from starlette.testclient import TestClient
    from vividora import db, service, storage
    from vividora.app import create_app
    with TestClient(create_app()) as c:
        def login(email, pw):
            return {"authorization": "Bearer " + c.post("/api/auth/login", json={"email": email, "password": pw}).json()["token"]}
        admin = login("admin@vividora.local", "test-pass-123")
        me = db.row(db.conn().execute("SELECT * FROM users WHERE email = 'admin@vividora.local'").fetchone())
        ws = me["workspace_id"]
        pid = db.new_id()
        with db.tx() as cx:
            db.insert(cx, "projects", {"id": pid, "workspace_id": ws, "title": "talk", "status": "review_cuts", "meta": {"has_audio": True, "duration": 8.0},
                                       "settings": {}, "created_at": db.now(), "updated_at": db.now()})
        st = c.get(f"/api/projects/{pid}/stems", headers=admin).json()
        assert st["ready"] is False and st["ways"]["chosen"] == "basic" and st["ways"]["available"]["basic"], st
        assert c.post(f"/api/projects/{pid}/stems", headers=admin, json={"method": "fal"}).status_code == 422   # no key
        assert c.post(f"/api/projects/{pid}/stems", headers=admin, json={"method": "nope"}).status_code == 422
        r = c.post(f"/api/projects/{pid}/stems", headers=admin, json={"method": "basic"})
        assert r.status_code == 201, r.text
        assert c.post(f"/api/projects/{pid}/stems", headers=admin, json={}).status_code == 409             # one at a time
        job = db.get("jobs", r.json()["job"]["id"])
        assert job["kind"] == "stems" and job["payload"]["method"] == "basic"
        # the worker's answer: two files → two assets, the project remembers how
        files = []
        for part in ("voice", "music"):
            rel = str(storage.project_dir(ws, pid) / "work" / f"{part}.m4a")
            ff("-i", str(D / f"{part}.wav"), "-c:a", "aac", str(storage.ensure_parent(rel)))
            files.append({"kind": f"stem_{part}", "path": rel, "mime": "audio/mp4"})
        with db.tx() as cx:
            db.update(cx, "jobs", job["id"], {"status": "done"})
            service.after_job(cx, db.get("jobs", job["id"]), {"files": files, "method": "basic", "duration": 8.0, "cost": 0})
        st = c.get(f"/api/projects/{pid}/stems", headers=admin).json()
        assert st["ready"] and st["info"]["method"] == "basic" and st["job"]["status"] == "done", st
        assert c.post(f"/api/projects/{pid}/stems", headers=admin, json={}).status_code == 201             # again → allowed
        # a failure leaves the project where it was
        j2 = db.rows(db.conn().execute("SELECT * FROM jobs WHERE project_id = ? AND status = 'queued' AND kind = 'stems'", (pid,)))[0]
        with db.tx() as cx:
            service.fail_job(cx, j2, "boom")
        assert db.get("projects", pid)["status"] == "review_cuts"

        # library: a song → «… — सिर्फ़ आवाज़» (sound) and «… — सिर्फ़ music», in the same folder
        song = c.put("/api/library?kind=music&filename=song.wav&scope=me", headers={**admin, "content-type": "application/octet-stream"},
                     content=(D / "mix.wav").read_bytes())
        assert song.status_code < 300, song.text
        sid = song.json()["id"]
        r = c.post(f"/api/library/{sid}/stems", headers=admin, json={"method": "basic"})
        assert r.status_code == 201, r.text
        lj = db.get("jobs", r.json()["job"]["id"])
        assert lj["payload"]["library_id"] == sid and db.get("projects", lj["project_id"])["kind"] == "tools"
        tp = lj["project_id"]
        lfiles = []
        for part in ("voice", "music"):
            rel = str(storage.project_dir(ws, tp) / "work" / f"l_{part}.m4a")
            ff("-i", str(D / f"{part}.wav"), "-c:a", "aac", str(storage.ensure_parent(rel)))
            lfiles.append({"kind": f"stem_{part}", "path": rel, "mime": "audio/mp4"})
        with db.tx() as cx:
            db.update(cx, "jobs", lj["id"], {"status": "done"})
            service.after_job(cx, db.get("jobs", lj["id"]), {"files": lfiles, "method": "basic", "duration": 8.0, "cost": 0})
        ls = c.get(f"/api/library/{sid}/stems", headers=admin).json()
        assert ls["job"]["status"] == "done" and set(ls["job"]["library_ids"]) == {"voice", "music"}, ls
        made = {k: db.get("library", v) for k, v in ls["job"]["library_ids"].items()}
        assert made["voice"]["kind"] == "sfx" and made["music"]["kind"] == "music"
        assert made["voice"]["name"] == "song — सिर्फ़ आवाज़" and made["music"]["name"] == "song — सिर्फ़ music", [m["name"] for m in made.values()]
        assert made["voice"]["scope"] == db.get("library", sid)["scope"] == f"user:{me['id']}"
        assert storage.abs_path(made["music"]["path"]).exists() and made["music"]["meta"]["stems"]["part"] == "music"
        # another person cannot start it on my personal file
        c.post("/api/users", headers=admin, json={"name": "Ravi", "email": "ravi@example.com", "password": "Pass-word-123", "role": "editor"})
        ravi = login("ravi@example.com", "Pass-word-123")
        assert c.post(f"/api/library/{sid}/stems", headers=ravi, json={}).status_code == 404
        img = c.put("/api/library?kind=image&filename=a.png", headers={**admin, "content-type": "application/octet-stream"},
                    content=b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa75\x81\x84\x00\x00\x00\x00IEND\xaeB`\x82")
        assert c.post(f"/api/library/{img.json()['id']}/stems", headers=admin, json={}).status_code == 422
    print("PASS api: project start / busy / ready / failure, library → two items in the same folder, folders respected")


if __name__ == "__main__":
    try:
        make_inputs()
        test_basic()
        test_fal()
        test_premix()
        test_api()
        print("ALL PASS")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
