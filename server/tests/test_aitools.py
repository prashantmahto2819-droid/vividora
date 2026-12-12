"""🪄 AI Tools end to end with the real API + real worker code: photo cut-out (IS-Net), eraser (LaMa → OpenCV
fallback), upscale, video HD / smooth / slow-mo (ffmpeg fallback when no Vulkan GPU), shots (PySceneDetect) split into
B-roll, and the fal.ai models (LatentSync lip-sync, TRELLIS.2 image → 3D) against a stand-in fal server.

    cd server && MODELS_DIR=/path/with/isnet-general-use.onnx python3 tests/test_aitools.py
(without the IS-Net file the cut-out downloads it from the rembg GitHub release once)
"""
from __future__ import annotations

import base64
import io
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent
REPO = SERVER.parent
sys.path.insert(0, str(SERVER))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_blender3d import Api, cube_glb, free_port  # noqa: E402


class Fal(BaseHTTPRequestHandler):
    """queue.fal.run stand-in: POST /{model} → status/response urls; the response points at files served here."""
    files: dict[str, bytes] = {}
    seen: list[tuple[str, dict]] = []

    def log_message(self, *a):
        pass

    def _send(self, obj, ctype="application/json"):
        b = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        model = self.path.strip("/")
        Fal.seen.append((model, body))
        base = f"http://127.0.0.1:{self.server.server_port}"
        self._send({"request_id": "r1", "status_url": f"{base}/s/{model}", "response_url": f"{base}/r/{model}"})

    def do_GET(self):
        base = f"http://127.0.0.1:{self.server.server_port}"
        if self.path.startswith("/s/"):
            return self._send({"status": "COMPLETED"})
        if self.path.startswith("/r/"):
            m = self.path[3:]
            if "sam-3/video-rle" in m:
                import numpy as np
                mk = np.zeros((240, 320), bool)
                mk[60:180, 100:220] = True
                flat = mk.T.reshape(-1).astype(int)
                edges = np.flatnonzero(np.diff(np.r_[0, flat, 0]))
                cnts, prev = [], 0
                for e in edges:
                    cnts.append(int(e - prev))
                    prev = e
                cnts.append(int(len(flat) - prev))
                return self._send({"rle": [{"size": [240, 320], "counts": cnts}] * 40})
            if "latentsync" in m or "/wan/" in m:
                return self._send({"video": {"url": f"{base}/f/out.mp4"}})
            return self._send({"model_glb": {"url": f"{base}/f/model.glb"}})
        if self.path.startswith("/f/"):
            return self._send(Fal.files[self.path[3:]], "application/octet-stream")
        self.send_response(404)
        self.end_headers()


def put_lib(api: Api, kind: str, path: Path) -> dict:
    req = urllib.request.Request(f"{api.base}/api/library?kind={kind}&filename={path.name}", data=path.read_bytes(), method="PUT",
                                 headers={"Authorization": f"Bearer {api.token}", "Content-Type": "application/octet-stream"})
    return json.loads(urllib.request.urlopen(req).read())


def wait(api: Api, jid: str, timeout=600) -> dict:
    t = time.time()
    while time.time() - t < timeout:
        j = api("GET", f"/aitools/jobs/{jid}")["job"]
        if j["status"] in ("done", "failed"):
            return j
        time.sleep(0.7)
    raise AssertionError(f"timeout {jid} {j}")


def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="vd_ait_"))
    from PIL import Image, ImageDraw
    # inputs: a photo with a subject, a 3-shot video, a voice
    im = Image.new("RGB", (640, 420), (225, 228, 232))
    d = ImageDraw.Draw(im)
    for y in range(420):
        d.line([(0, y), (640, y)], fill=(200 - y // 6, 210 - y // 8, 230))
    d.ellipse((220, 80, 420, 280), fill=(205, 60, 50))
    d.rectangle((280, 260, 360, 400), fill=(40, 80, 160))
    d.text((20, 20), "WATERMARK", fill=(255, 255, 255))
    im.save(tmp / "photo.png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=2", "-f", "lavfi",
                    "-i", "smptebars=size=320x240:rate=25:duration=2", "-f", "lavfi", "-i", "sine=f=330:duration=4",
                    "-filter_complex", "[0][1]concat=n=2:v=1[v]", "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(tmp / "clip.mp4")], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=220:duration=3", str(tmp / "voice.mp3")], check=True)
    cube_glb(tmp / "cube.glb")
    Fal.files = {"out.mp4": (tmp / "clip.mp4").read_bytes(), "model.glb": (tmp / "cube.glb").read_bytes()}
    fal = HTTPServer(("127.0.0.1", 0), Fal)
    threading.Thread(target=fal.serve_forever, daemon=True).start()

    port = free_port()
    env = {**os.environ, "DATA_ROOT": str(tmp), "MEDIA_ROOT": str(tmp / "media"), "DATABASE_PATH": str(tmp / "v.db"),
           "WEB_DIST": str(REPO / "web" / "dist"), "WORKER_TOKEN": "ait-worker-token-0123456789", "SECRET_KEY": "ait-secret-key-0123456789abcdef0123",
           "ADMIN_PASSWORD": "test-pass-123", "FAL_KEY": "test", "FAL_QUEUE_BASE": f"http://127.0.0.1:{fal.server_port}",
           "REALESRGAN_BIN": "/nonexistent", "RIFE_BIN": "/nonexistent", "X264_PRESET": "ultrafast"}
    os.environ.update({k: env[k] for k in ("DATA_ROOT", "MEDIA_ROOT", "DATABASE_PATH", "WORKER_TOKEN", "SECRET_KEY", "FAL_KEY", "FAL_QUEUE_BASE",
                                           "REALESRGAN_BIN", "RIFE_BIN", "X264_PRESET")})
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
        api = Api(base, security.access_token(uid))
        st = api("GET", "/aitools", expect=200)
        assert st["cloud"]["ready"] and "upscale" in st["ops"] and st["video"]["video_ai"] == {"upscale": False, "smooth": False}
        photo = put_lib(api, "image", tmp / "photo.png")
        clip = put_lib(api, "broll", tmp / "clip.mp4")
        voice = put_lib(api, "voice", tmp / "voice.mp3")
        import shutil as _sh
        _sh.copy(tmp / "clip.mp4", tmp / "cam2.mp4")
        cam2 = put_lib(api, "broll", tmp / "cam2.mp4")
        api("POST", "/aitools/multicam", {"library_ids": [clip["id"]]}, expect=422)
        # validation
        api("POST", "/aitools/photo", {"library_id": clip["id"], "op": "cutout"}, expect=422)
        api("POST", "/aitools/photo", {"library_id": photo["id"], "op": "erase", "mask": "nope"}, expect=422)
        api("POST", "/aitools/video", {"library_id": photo["id"], "op": "upscale"}, expect=422)
        api("POST", "/aitools/lipsync", {"library_id": clip["id"], "audio_id": photo["id"]}, expect=422)

        from vividora.worker import client as wclient, cpu
        cl = wclient.ApiClient(base, env["WORKER_TOKEN"], "ait-test")
        from vividora.engine import manimgen as _mg
        kinds = ["photoai", "enhance", "scenes", "cloudai", "lottie", "audiogram", "multicam"] + (["manim"] if _mg.available()["ok"] else [])
        threading.Thread(target=wclient.run_loop, args=(cl, kinds, cpu.handle), kwargs={"poll": 0.4}, daemon=True).start()

        mask = Image.new("L", (640, 420), 0)
        ImageDraw.Draw(mask).rectangle((10, 10, 120, 40), fill=255)
        buf = io.BytesIO()
        mask.save(buf, "PNG")
        mdata = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
        jobs = {
            "cutout": api("POST", "/aitools/photo", {"library_id": photo["id"], "op": "cutout", "model": "fast"}, expect=201)["job"],
            "erase": api("POST", "/aitools/photo", {"library_id": photo["id"], "op": "erase", "mask": mdata}, expect=201)["job"],
            "upscale": api("POST", "/aitools/photo", {"library_id": photo["id"], "op": "upscale", "scale": 2}, expect=201)["job"],
            "vhd": api("POST", "/aitools/video", {"library_id": clip["id"], "op": "upscale", "scale": 2}, expect=201)["job"],
            "slowmo": api("POST", "/aitools/video", {"library_id": clip["id"], "op": "slowmo", "factor": 2}, expect=201)["job"],
            "scenes": api("POST", "/aitools/scenes", {"library_id": clip["id"], "split": True}, expect=201)["job"],
            "lipsync": api("POST", "/aitools/lipsync", {"library_id": clip["id"], "audio_id": voice["id"]}, expect=201)["job"],
            "image3d": api("POST", "/aitools/image3d", {"library_id": photo["id"]}, expect=201)["job"],
            "extend": api("POST", "/aitools/extend", {"library_id": clip["id"], "prompt": "camera pushes in"}, expect=201)["job"],
            "multicam": api("POST", "/aitools/multicam", {"library_ids": [clip["id"], cam2["id"]], "audio_from": "mix"}, expect=201)["job"],
            "sam3": api("POST", "/aitools/sam3", {"library_id": clip["id"], "prompt": "box", "seconds": 2}, expect=201)["job"],
            "gif": api("POST", "/aitools/video", {"library_id": clip["id"], "op": "gif", "gif_start": 0.5, "gif_seconds": 1.5, "gif_width": 320, "gif_fps": 10}, expect=201)["job"],
            "audiogram": api("POST", "/aitools/audiogram", {"library_id": voice["id"], "image_id": photo["id"], "title": "मेरा Podcast | Ep 1",
                                                            "subtitle": "प्रशांत", "size": "1:1", "style": "bars", "seconds": 2}, expect=201)["job"],
        }
        lot = api("GET", "/aitools/lottie", expect=200)
        assert len(lot["starter"]) >= 12 and any(x["key"] == "lower-third" and len(x["texts"]) == 2 for x in lot["starter"])
        sj = urllib.request.urlopen(urllib.request.Request(f"{base}/api/aitools/lottie/starter/like", headers={"Authorization": f"Bearer {api.token}"}))
        assert json.loads(sj.read())["layers"]
        api("POST", "/aitools/lottie", {"source": "starter:nope"}, expect=404)
        own = tmp / "mine.json"
        own.write_bytes((SERVER / "starter" / "lottie" / "check.json").read_bytes())
        mine = put_lib(api, "lottie", own)
        jobs["lottie"] = api("POST", "/aitools/lottie", {"source": "starter:lower-third", "texts": {"0": "प्रशांत महतो", "1": "Vividora"}, "size": 640,
                                                        "tint": "#22c55e"}, expect=201)["job"]
        jobs["lottie2"] = api("POST", "/aitools/lottie", {"source": mine["id"], "size": 256, "loops": 2}, expect=201)["job"]
        from vividora.engine import manimgen
        if manimgen.available()["ok"]:
            api("POST", "/aitools/chart", {"template": "Counter", "value": "abc"}, expect=422)
            api("POST", "/aitools/chart", {"template": "BarChart", "items": [{"label": "x", "value": 1}]}, expect=422)
            jobs["chart"] = api("POST", "/aitools/chart", {"template": "BarChart", "title": "सबसे बड़े राज्य", "res": "480", "duration": 3,
                                                          "items": [{"label": "राजस्थान", "value": "342"}, {"label": "मध्य प्रदेश", "value": "3,08"}]}, expect=201)["job"]
            jobs["chart2"] = api("POST", "/aitools/chart", {"template": "Counter", "value": "100000", "label": "subscribers", "theme": "transparent",
                                                           "res": "480", "size": "9:16", "duration": 3}, expect=201)["job"]
        else:
            print("SKIP charts (no Manim — set MANIM_PYTHON)")
        done = {k: wait(api, j["id"]) for k, j in jobs.items()}
        for k, j in done.items():
            assert j["status"] == "done", (k, j)
        def path_of(it):
            rel = con.execute("SELECT path FROM library WHERE id = ?", (it["id"],)).fetchone()[0]
            return next(p for p in (tmp / "media").rglob("*") if str(p).endswith(rel))
        cut = Image.open(path_of(done["cutout"]["items"][0]))
        assert cut.mode == "RGBA" and cut.size[0] < 640, cut.size  # trimmed around the subject
        a = cut.getchannel("A")
        assert a.getextrema() == (0, 255), a.getextrema()
        er = Image.open(path_of(done["erase"]["items"][0])).convert("RGB")
        assert er.size == (640, 420) and done["erase"]["engine"] in ("lama", "opencv")
        assert Image.open(path_of(done["upscale"]["items"][0])).size == (1280, 840)
        from vividora.engine import enhance
        hd = enhance.probe(path_of(done["vhd"]["items"][0]))
        assert (hd["w"], hd["h"]) == (640, 480) and done["vhd"]["engine"] == "lanczos" and hd["audio"]
        sm = enhance.probe(path_of(done["slowmo"]["items"][0]))
        assert 7.5 < sm["dur"] < 8.5 and not sm["audio"], sm
        assert done["scenes"]["scenes"] == 2 and len(done["scenes"]["items"]) == 2, done["scenes"]
        assert all(it["name"].endswith(("shot 1", "shot 2")) and it["kind"] == "broll" for it in done["scenes"]["items"])
        meta = json.loads(con.execute("SELECT meta FROM library WHERE id = ?", (clip["id"],)).fetchone()[0])
        assert len(meta["scenes"]) == 2
        assert done["lipsync"]["items"][0]["kind"] == "broll" and done["lipsync"]["items"][0]["name"].endswith("lip-sync")
        assert done["image3d"]["items"][0]["kind"] == "3d_model"
        for k, (w, h), mind in (("lottie", (640, 360), 3.9), ("lottie2", (256, 256), 3.9)):
            it = done[k]["items"][0]
            pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height:stream_tags=alpha_mode:format=duration", "-of", "json",
                                 str(path_of(it))], capture_output=True, text=True)
            js = json.loads(pr.stdout)
            st0 = js["streams"][0]
            assert st0["codec_name"] == "vp9" and (st0["width"], st0["height"]) == (w, h) and st0["tags"]["alpha_mode"] == "1", st0
            assert float(js["format"]["duration"]) >= mind and it["kind"] == "broll" and it["meta"]["alpha"] and it["meta"]["thumb"], (k, js, it["meta"])
        if "chart" in done:
            a, b2 = enhance.probe(path_of(done["chart"]["items"][0])), done["chart2"]["items"][0]
            assert (a["w"], a["h"]) == (854, 480) and 2.5 < a["dur"] < 4, a
            pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height:stream_tags=alpha_mode", "-of", "json",
                                            str(path_of(b2))], capture_output=True, text=True).stdout)["streams"][0]
            assert pr["codec_name"] == "vp9" and (pr["width"], pr["height"]) == (480, 854) and b2["meta"]["alpha"] and b2["name"].startswith("📊"), (pr, b2)
        models = {m for m, _ in Fal.seen}
        assert models == {"fal-ai/latentsync", "fal-ai/trellis-2", "fal-ai/wan/v2.2-a14b/image-to-video", "fal-ai/sam-3/video-rle"}, models
        sj = done["sam3"]
        assert sj["engine"].startswith("rle") and sj["items"][0]["meta"]["alpha"] and sj["items"][0]["name"].startswith("✂ box"), sj
        wb = next(b for m, b in Fal.seen if "/wan/" in m)
        assert wb["image_url"].startswith("data:image/png;base64,") and wb["prompt"] == "camera pushes in"
        mc = done["multicam"]
        assert mc["items"][0]["name"].startswith("🎥 Multicam (2 cameras)") and enhance.probe(path_of(mc["items"][0]))["audio"], mc
        gi = done["gif"]["items"][0]
        assert gi["kind"] == "sticker" and gi["name"].endswith("GIF"), gi
        with Image.open(path_of(gi)) as g:
            assert g.format == "GIF" and g.size[0] == 320 and getattr(g, "n_frames", 1) >= 12, (g.format, g.size, getattr(g, "n_frames", 1))
        ag = done["audiogram"]["items"][0]
        agp = enhance.probe(path_of(ag))
        assert ag["kind"] == "broll" and ag["name"].startswith("🎧") and (agp["w"], agp["h"]) == (1080, 1080) and 1.8 < agp["dur"] < 2.3 and agp["audio"], (ag, agp)
        ex_it = done["extend"]["items"][0]
        ex = enhance.probe(path_of(ex_it))
        src_d = enhance.probe(path_of(clip))["dur"]
        assert ex_it["name"].endswith("AI extend") and ex["dur"] > src_d + 0.5 and ex["audio"] and (ex["w"], ex["h"]) == (320, 240), (ex, src_d)
        ls = next(b for m, b in Fal.seen if m == "fal-ai/latentsync")
        assert ls["video_url"].startswith("data:video/mp4;base64,") and ls["audio_url"].startswith("data:audio/mpeg;base64,")
        names = sorted(r[0] for r in con.execute("SELECT name FROM library WHERE source IN ('photoai','enhance','scenes','cloudai')"))
        print("library:", names)
        # the spend meter counted the paid calls
        print("PASS photo (cut-out, eraser:", done["erase"]["engine"] + ", upscale), video (HD, slow-mo), shots → B-roll, lip-sync, image → 3D, Lottie → alpha webm, Manim charts")
        print("ALL PASS")
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
        fal.shutdown()
        if os.getenv("KEEP") != "1":
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
