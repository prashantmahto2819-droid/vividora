"""🎞 Timeline Editor, straight in: a blank project (origin=timeline) + clips from the computer (a photo too) and from
the Library → joined with every frame kept (no auto-cut, no transcript) → status review_cuts, so the editor opens.

    cd server && python3 tests/test_timeline_editor.py
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent
REPO = SERVER.parent
sys.path.insert(0, str(SERVER))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_aitools import put_lib  # noqa: E402
from test_blender3d import Api, free_port  # noqa: E402


def upload_clip(api: Api, pid: str, path: Path):
    up = api("POST", f"/projects/{pid}/uploads", {"filename": path.name, "size": path.stat().st_size, "clip": True}, expect=201)
    req = urllib.request.Request(f"{api.base}/api/projects/{pid}/uploads/{up['upload_id']}/chunk", data=path.read_bytes(), method="PUT",
                                 headers={"Authorization": f"Bearer {api.token}", "Content-Type": "application/octet-stream", "X-Offset": "0", "Upload-Offset": "0"})
    try:
        urllib.request.urlopen(req)
    except urllib.error.HTTPError as e:
        raise AssertionError(e.read().decode())
    return api("POST", f"/projects/{pid}/uploads/{up['upload_id']}/finish", {"start": False})


def main():
    tmp = Path(tempfile.mkdtemp(prefix="vd_tle_"))
    from PIL import Image, ImageDraw
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=2", "-f", "lavfi", "-i", "sine=f=330:duration=2",
                    "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(tmp / "talk.mp4")], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "smptebars=size=640x360:rate=25:duration=2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    str(tmp / "silent.mp4")], check=True)
    im = Image.new("RGB", (800, 600), (30, 80, 160))
    ImageDraw.Draw(im).ellipse((200, 100, 600, 500), fill=(250, 200, 40))
    im.save(tmp / "photo.jpg")
    port = free_port()
    env = {**os.environ, "DATA_ROOT": str(tmp), "MEDIA_ROOT": str(tmp / "media"), "DATABASE_PATH": str(tmp / "v.db"), "WEB_DIST": str(REPO / "web" / "dist"),
           "WORKER_TOKEN": "tle-worker-token-0123456789", "SECRET_KEY": "tle-secret-key-0123456789abcdef0123", "ADMIN_PASSWORD": "test-pass-123"}
    os.environ.update({k: env[k] for k in ("DATA_ROOT", "MEDIA_ROOT", "DATABASE_PATH", "WORKER_TOKEN", "SECRET_KEY")})
    log = open(tmp / "api.log", "w")
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "vividora.app:app", "--port", str(port)], cwd=SERVER, env=env, stdout=log, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(base + "/api/health", timeout=2)
                break
            except OSError:
                time.sleep(0.5)
        con = sqlite3.connect(tmp / "v.db")
        from vividora import security
        api = Api(base, security.access_token(con.execute("SELECT id FROM users LIMIT 1").fetchone()[0]))
        p = api("POST", "/projects", {"title": "मेरा edit", "autopilot": False, "skip_transcript": True, "origin": "timeline"}, expect=201)
        assert p["settings"].get("origin") == "timeline" and p["settings"].get("as_is") is True, p["settings"]
        # a photo is refused as a single recording, accepted as a clip
        api("POST", f"/projects/{p['id']}/uploads", {"filename": "x.jpg", "size": 10}, expect=422)
        upload_clip(api, p["id"], tmp / "talk.mp4")
        upload_clip(api, p["id"], tmp / "photo.jpg")
        lib = put_lib(api, "broll", tmp / "silent.mp4")
        api("POST", f"/projects/{p['id']}/clips/from-library", {"library_ids": []}, expect=422)
        api("POST", f"/projects/{p['id']}/clips/from-library", {"library_ids": [lib["id"]]}, expect=200)
        api("POST", f"/projects/{p['id']}/start", {}, expect=200)
        from vividora.worker import client as wclient, cpu
        cl = wclient.ApiClient(base, env["WORKER_TOKEN"], "tle")
        threading.Thread(target=wclient.run_loop, args=(cl, ["prepare", "autocut"], cpu.handle), kwargs={"poll": 0.4}, daemon=True).start()
        t0 = time.time()
        while time.time() - t0 < 300:
            pr = api("GET", f"/projects/{p['id']}")
            pr = pr.get("project", pr)
            if pr["status"] in ("review_cuts", "failed"):
                break
            time.sleep(1)
        assert pr["status"] == "review_cuts", (pr["status"], pr.get("status_note"))
        clips = pr["meta"].get("clips") or []
        assert [round(c["end"] - c["start"]) for c in clips] == [2, 4, 2], clips          # video, photo (4 s still), library video
        assert abs(float(pr["meta"]["duration"]) - 8) < 0.3 and pr["meta"].get("has_audio"), pr["meta"]
        assert not (pr.get("edl") or {}).get("cuts"), pr.get("edl")                       # every frame kept
        assert pr["meta"].get("transcript_skipped") is True
        print("PASS Timeline Editor: blank project → photo + video + Library clip → joined (sound kept), editor ready, no auto-cut")
        print("ALL PASS")
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
        if os.getenv("KEEP") != "1":
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
