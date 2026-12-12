"""🧊 Blender 3D: text → outlines (HarfBuzz, Hindi + Kalakar), logo → colour layers, the API, and — when Blender is
installed (BLENDER_BIN or `blender` on PATH) — real renders through the real worker code into the Library.
Also: the worker copies on-demand Kalakar fonts from the API (the worker container has no /media).

    cd server && python3 tests/test_blender3d.py
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import sqlite3
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent
REPO = SERVER.parent
sys.path.insert(0, str(SERVER))


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def cube_glb(path: Path) -> None:
    """a tiny binary glTF (one cube) — enough to test the model import"""
    v = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]
    idx = [0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 2, 3, 7, 2, 7, 6, 1, 2, 6, 1, 6, 5, 3, 0, 4, 3, 4, 7]
    vb = b"".join(struct.pack("<3f", *p) for p in v)
    ib = b"".join(struct.pack("<H", i) for i in idx)
    ib += b"\0" * (-len(ib) % 4)
    binb = vb + ib
    gl = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
          "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
          "buffers": [{"byteLength": len(binb)}],
          "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(vb)}, {"buffer": 0, "byteOffset": len(vb), "byteLength": len(idx) * 2}],
          "accessors": [{"bufferView": 0, "componentType": 5126, "count": 8, "type": "VEC3", "min": [-1, -1, -1], "max": [1, 1, 1]},
                        {"bufferView": 1, "componentType": 5123, "count": len(idx), "type": "SCALAR"}]}
    js = json.dumps(gl).encode()
    js += b" " * (-len(js) % 4)
    body = struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(binb), 0x004E4942) + binb
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body)


def units(tmp: Path) -> None:
    from PIL import Image, ImageDraw
    from vividora.engine import blender3d as b3, kalakar
    fonts = SERVER / "fonts"
    M = {k: chr(v[2]) for k, v in kalakar.STYLES.items()}
    p = b3.text_parts("प्रेम", fonts / "VividoraMayur-Regular.ttf")
    assert len(p) == 2, len(p)  # प्र and म: a conjunct stays one letter
    plain = b3.text_parts("प्रेम" + M["plain"], fonts / "VividoraMayur-Regular.ttf")
    tail = b3.text_parts("प्र" + M["t1"] + "म" + M["plain"], fonts / "VividoraMayur-Regular.ttf")
    cnt = lambda parts: sum(len(q["contours"]) for q in parts)  # noqa: E731
    assert cnt(tail) > cnt(plain), (cnt(tail), cnt(plain))  # the Kalakar tail comes along into 3D
    assert all(len(n) == 6 for q in p for c in q["contours"] for n in c)
    two = b3.text_parts("जय\nहो", fonts / "VividoraShahi-Regular.ttf")
    assert {q["line"] for q in two} == {0, 1}
    ys = [n[1] for q in two for c in q["contours"] for n in c]
    assert abs((max(ys) + min(ys)) / 2) < 1e-3 and 1.5 < max(ys) - min(ys) < 3.2, (min(ys), max(ys))
    en = b3.text_parts("Vividora", fonts / "Pacifico-Regular.ttf")
    assert len(en) >= 7
    # logo: transparent PNG with three colours
    im = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((20, 20, 380, 380), fill=(230, 40, 60, 255))
    d.ellipse((80, 80, 320, 320), fill=(255, 255, 255, 255))
    d.rectangle((170, 120, 230, 280), fill=(30, 60, 200, 255))
    im.save(tmp / "logo.png")
    layers = b3.logo_parts(tmp / "logo.png")
    assert len(layers) == 3 and all(q["color"] for q in layers), [(q["color"], len(q["contours"])) for q in layers]
    assert any(int(q["color"][1:3], 16) > 200 and int(q["color"][5:7], 16) < 100 for q in layers)  # the red ring
    relief = b3.logo_parts(tmp / "logo.png", own_colors=False)
    assert len(relief) == 3 and not any(q["color"] for q in relief) and sorted(q["z"] for q in relief) == [0, 1, 2]
    jpg = Image.new("RGB", (300, 200), "white")
    ImageDraw.Draw(jpg).text((40, 60), "AB", fill="black", font=__import__("PIL.ImageFont", fromlist=["x"]).truetype(str(fonts / "Poppins-Bold.ttf"), 90))
    jpg.save(tmp / "logo.jpg")
    assert b3.logo_parts(tmp / "logo.jpg", own_colors=False)
    try:
        Image.new("RGB", (100, 100), "white").save(tmp / "blank.png")
        b3.logo_parts(tmp / "blank.png")
        raise AssertionError("blank logo accepted")
    except ValueError:
        pass
    e1 = b3.estimate({"still": True, "w": 1280, "h": 720}, cores=12)
    e2 = b3.estimate({"duration": 4, "fps": 24, "w": 1280, "h": 720}, cores=12)
    e3 = b3.estimate({"duration": 4, "fps": 24, "w": 1280, "h": 720, "engine": "eevee"}, cores=12)
    assert e1 < e3 < e2, (e1, e2, e3)
    print("PASS units: Hindi/Kalakar/English outlines, logo colour layers + relief, estimate")


class Api:
    def __init__(self, base, token):
        self.base, self.token = base, token

    def __call__(self, method, path, data=None, expect=None):
        h = {"Authorization": f"Bearer {self.token}"}
        body = None
        if data is not None:
            body, h["Content-Type"] = json.dumps(data).encode(), "application/json"
        req = urllib.request.Request(self.base + "/api" + path, data=body, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                t = r.read().decode()
                code, out = r.status, (json.loads(t) if t else {})
        except urllib.error.HTTPError as e:
            code, out = e.code, json.loads(e.read().decode() or "{}")
        if expect is not None:
            assert code == expect, (method, path, code, out)
        return out


def wait_job(api, jid, timeout=900):
    t = time.time()
    while time.time() - t < timeout:
        j = api("GET", f"/blender/jobs/{jid}")["job"]
        if j["status"] in ("done", "failed"):
            return j
        time.sleep(1)
    raise AssertionError("job timeout")


def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="vd_b3d_"))
    units(tmp)
    port = free_port()
    env = {**os.environ, "DATA_ROOT": str(tmp), "MEDIA_ROOT": str(tmp / "media"), "DATABASE_PATH": str(tmp / "v.db"),
           "WEB_DIST": str(REPO / "web" / "dist"), "WORKER_TOKEN": "b3d-worker-token-0123456789", "SECRET_KEY": "b3d-secret-key-0123456789abcdef0123",
           "ADMIN_PASSWORD": "test-pass-123", "PUBLIC_URL": f"http://127.0.0.1:{port}"}
    os.environ.update({k: env[k] for k in ("DATA_ROOT", "MEDIA_ROOT", "DATABASE_PATH", "WORKER_TOKEN", "SECRET_KEY")})
    log = open(tmp / "api.log", "w")
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "vividora.app:app", "--port", str(port)], cwd=SERVER, env=env,
                            stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(base + "/api/health", timeout=2)
                break
            except OSError:
                time.sleep(0.5)
        con = sqlite3.connect(tmp / "v.db")
        uid = con.execute("SELECT id FROM users LIMIT 1").fetchone()[0]
        from vividora import security
        from vividora.engine import blender3d as b3
        api = Api(base, security.access_token(uid))
        st = api("GET", "/blender", expect=200)
        have = b3.available()["ok"]
        assert st["blender"]["ok"] == have and "gold" in st["materials"] and "drop_letters" in st["anims"] and "16:9" in st["sizes"]
        est = api("POST", "/blender/estimate", {"engine": "cycles", "quality": "good", "duration": 4, "res": "720"}, expect=200)
        assert est["frames"] == 96 and est["seconds"] > 0
        api("POST", "/blender", {"mode": "text", "text": "  "}, expect=422)
        api("POST", "/blender", {"mode": "text", "text": "x", "font": "No Such Font"}, expect=404)
        api("POST", "/blender", {"mode": "logo", "logo_library_id": "nope"}, expect=404)
        api("POST", "/blender", {"mode": "text", "text": "x" * 200}, expect=422)

        # worker: on-demand Kalakar fonts come over from the API
        from vividora.worker import client as wclient, cpu
        cl = wclient.ApiClient(base, env["WORKER_TOKEN"], "b3d-test")
        r = api("POST", "/fonts/kalakar", {"family": "Sura"}, expect=202)
        for _ in range(240):
            if api("GET", f"/fonts/kalakar/{r['job']}")["status"] != "running":
                break
            time.sleep(0.5)
        wf = tmp / "worker_fonts"
        assert cl.sync_kalakar_fonts(wf) >= 1 and any(p.name.startswith("SuraKalakar") for p in wf.glob("*.ttf"))
        assert cl.sync_kalakar_fonts(wf) == 0 and json.loads((wf / "catalog.json").read_text())
        print("PASS API + worker font sync")

        if not have:
            j = api("POST", "/blender", {"mode": "text", "text": "जय हो", "font": "Vividora Shahi", "still": True}, expect=201)["job"]
            assert j["status"] == "queued"
            print("SKIP renders (no Blender here — set BLENDER_BIN)")
            print("ALL PASS")
            return
        threading.Thread(target=wclient.run_loop, args=(cl, ["blender3d"], cpu.handle), kwargs={"poll": 0.5}, daemon=True).start()
        # 1) Hindi Kalakar title, ray traced still → Library image
        j1 = api("POST", "/blender", {"mode": "text", "text": "जय श्री राम", "font": "Sura Kalakar", "material": "gold", "bg": "dark",
                                      "engine": "cycles", "quality": "draft", "res": "480", "still": True}, expect=201)["job"]
        # 2) logo in its own colours, a short transparent video (workbench: quick) → Library B-roll webm with alpha
        im = tmp / "logo.png"
        req = urllib.request.Request(f"{base}/api/library?kind=image&filename=logo.png", data=im.read_bytes(), method="PUT",
                                     headers={"Authorization": f"Bearer {api.token}", "Content-Type": "application/octet-stream"})
        logo = json.loads(urllib.request.urlopen(req).read())
        j2 = api("POST", "/blender", {"mode": "logo", "logo_library_id": logo["id"], "anim": "turntable", "bg": "transparent", "engine": "workbench",
                                      "res": "480", "size": "1:1", "duration": 1, "fps": 24}, expect=201)["job"]
        # 3) a .glb model, studio still with Eevee
        cube_glb(tmp / "cube.glb")
        import uuid
        bnd = uuid.uuid4().hex
        form = (f"--{bnd}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"cube.glb\"\r\nContent-Type: model/gltf-binary\r\n\r\n").encode() \
            + (tmp / "cube.glb").read_bytes() + f"\r\n--{bnd}--\r\n".encode()
        req = urllib.request.Request(f"{base}/api/triposr/import", data=form, method="POST",
                                     headers={"Authorization": f"Bearer {api.token}", "Content-Type": f"multipart/form-data; boundary={bnd}"})
        model = json.loads(urllib.request.urlopen(req).read())["item"]
        j3 = api("POST", "/blender", {"mode": "model", "model_library_id": model["id"], "material": "chrome", "bg": "studio",
                                      "engine": "eevee", "quality": "draft", "res": "480", "still": True}, expect=201)["job"]
        from PIL import Image
        for j, kind in ((j1, "image"), (j2, "broll"), (j3, "image")):
            d = wait_job(api, j["id"])
            assert d["status"] == "done", d
            it = d["item"]
            assert it and it["kind"] == kind and it["name"].startswith("3D · "), it
            row = con.execute("SELECT path FROM library WHERE id = ?", (it["id"],)).fetchone()
            path = next(p for p in (tmp / "media").rglob("*") if str(p).endswith(row[0]))
            if kind == "image":
                im2 = Image.open(path)
                assert im2.size == (854, 480) and im2.getextrema()[0][1] > 60, (im2.size, im2.getextrema())
            else:
                pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height:stream_tags=alpha_mode",
                                     "-of", "json", str(path)], capture_output=True, text=True)
                s = json.loads(pr.stdout)["streams"][0]
                assert s["codec_name"] == "vp9" and (s["width"], s["height"]) == (480, 480) and s.get("tags", {}).get("alpha_mode") == "1", s
                assert it["meta"].get("alpha") is True and it["meta"].get("thumb")
            print("PASS render", d["engine"], kind, it["name"], f"{d.get('seconds')}s")
        print("ALL PASS")
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
        if os.getenv("KEEP") != "1":
            shutil.rmtree(tmp, ignore_errors=True)
        else:
            print("kept", tmp)


if __name__ == "__main__":
    main()
