"""Render engine registry + adapters: who may use which engine (Remotion = switch + owner only), the sidecar
client against a fake sidecar (stdlib http.server), the FFmpeg fallback, and — when Node is installed — the real
render-service in dry-run mode. Run: python3 tests/test_renderers.py"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
_tmp = tempfile.mkdtemp(prefix="vividora-renderers-")
os.environ.setdefault("DATA_ROOT", _tmp)
os.environ.setdefault("MEDIA_ROOT", _tmp)
os.environ.setdefault("DATABASE_PATH", str(Path(_tmp) / "v.db"))

from vividora.engine import ffmpeg, scenejson  # noqa: E402
from vividora.engine import renderers as R  # noqa: E402
from vividora.engine.renderers.ffmpeg_scenes import FFmpegSceneEngine  # noqa: E402
from vividora.engine.renderers.sidecar import SidecarClient  # noqa: E402

REPO = ROOT.parent
OWNER = {"id": "u1", "role": "admin", "workspace_id": "ws-owner"}
OTHER_ADMIN = {"id": "u2", "role": "admin", "workspace_id": "ws-other"}
EDITOR_IN_OWNER_WS = {"id": "u3", "role": "editor", "workspace_id": "ws-owner"}
OWNER_VIA_KEY = {**OWNER, "_api_key": "k1"}
SIMPLE = {"version": 1, "video": {"size": "1080x1920"},
          "scenes": [{"type": "title_card", "text": "नमस्ते", "duration": 1}, {"type": "cta", "text": "Follow", "duration": 1}]}
CHART = {"version": 1, "scenes": [{"type": "chart", "duration": 1, "chart": {"values": [1, 2, 3]}}]}
BASE_ENV = {"OPERATOR_WORKSPACE": "ws-owner", "REMOTION_ENABLED": "0", "RENDER_SERVICE_URL": "",
            "RENDER_ENGINE_DEFAULT": "", "RENDER_SERVICE_TOKEN": "", "RENDER_FALLBACK_FFMPEG": "1"}


def env(**kw):
    return mock.patch.dict(os.environ, {**BASE_ENV, **kw})


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def make_mp4(path: Path, seconds: float = 0.5) -> Path:
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    f"color=c=red:s=64x64:r=10:d={seconds}", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


# ------------------------------------------------------------------ fake sidecar
class FakeSidecar:
    """POST /render → id; GET /jobs/id walks queued → running → `final` after `steps` polls."""

    def __init__(self, *, final="done", steps=2, output_visible=True, token="", error="boom"):
        self.final, self.steps, self.output_visible, self.token, self.error = final, steps, output_visible, token, error
        self.jobs: dict[str, dict] = {}
        self.requests: list[tuple[str, str, dict]] = []
        self.deleted: list[str] = []
        self.dir = Path(tempfile.mkdtemp(prefix="fake-sidecar-"))
        self.mp4 = make_mp4(self.dir / "result.mp4")
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, data):
                body = json.dumps(data).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _auth(self):
                if fake.token and self.headers.get("Authorization") != f"Bearer {fake.token}":
                    self._send(401, {"error": "bad token"})
                    return False
                return True

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                data = json.loads(self.rfile.read(n) or b"{}")
                fake.requests.append(("POST", self.path, data))
                if not self._auth():
                    return
                jid = f"job{len(fake.jobs) + 1}"
                fake.jobs[jid] = {"polls": 0, "engine": data.get("engine")}
                self._send(202, {"id": jid, "status": "queued"})

            def do_GET(self):
                fake.requests.append(("GET", self.path, {}))
                if not self._auth():
                    return
                parts = self.path.strip("/").split("/")
                if parts[:1] == ["health"]:
                    return self._send(200, {"ok": True, "engines": {"revideo": True, "remotion": False}})
                job = fake.jobs.get(parts[1]) if len(parts) > 1 else None
                if not job:
                    return self._send(404, {"error": "no job"})
                if len(parts) == 3 and parts[2] == "file":
                    body = fake.mp4.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "video/mp4")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                job["polls"] += 1
                st = "queued" if job["polls"] == 1 else "running"
                prog = min(0.9, job["polls"] / (fake.steps + 1))
                res = {"id": parts[1], "status": st, "progress": prog, "message": "render"}
                if job["polls"] > fake.steps and fake.final != "never":
                    res["status"] = fake.final
                    if fake.final == "done":
                        res["progress"] = 1
                        res["output"] = str(fake.mp4) if fake.output_visible else "/nowhere/on/this/box.mp4"
                    if fake.final == "failed":
                        res["error"] = fake.error
                self._send(200, res)

            def do_DELETE(self):
                fake.deleted.append(self.path.rsplit("/", 1)[-1])
                self._send(200, {"status": "cancelled"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *a):
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.dir, ignore_errors=True)


# ------------------------------------------------------------------ registry rules
class RegistryTests(unittest.TestCase):
    def test_default_is_revideo(self):
        with env():
            self.assertEqual(R.choose(None, OTHER_ADMIN).name, "revideo")
            self.assertEqual(R.choose("", None).name, "revideo")
            self.assertEqual(R.DEFAULT, "revideo")

    def test_owner_rule(self):
        with env():
            self.assertTrue(R.is_owner(OWNER))
            for u in (OTHER_ADMIN, EDITOR_IN_OWNER_WS, OWNER_VIA_KEY, None, {}):
                self.assertFalse(R.is_owner(u), u)
        with env(OPERATOR_WORKSPACE=""), mock.patch.object(R, "_operator_workspace", return_value=None):
            self.assertFalse(R.is_owner(OWNER))        # no operator workspace known → nobody

    def test_remotion_blocked_when_switch_off_even_for_owner(self):
        with env(REMOTION_ENABLED="0"):
            with self.assertRaises(R.EngineNotAllowed) as cm:
                R.choose("remotion", OWNER)
            self.assertIn("REMOTION_ENABLED", str(cm.exception))
            self.assertEqual(cm.exception.status, 403)

    def test_remotion_blocked_for_non_owner_with_licence_message(self):
        with env(REMOTION_ENABLED="1"):
            for u in (OTHER_ADMIN, EDITOR_IN_OWNER_WS, OWNER_VIA_KEY, None):
                with self.assertRaises(R.EngineNotAllowed) as cm:
                    R.choose("remotion", u)
                msg = str(cm.exception)
                self.assertIn("Company License", msg)
                self.assertIn("4", msg)
                self.assertIn("Revideo", msg)

    def test_remotion_allowed_for_owner_with_switch(self):
        with env(REMOTION_ENABLED="1"):
            self.assertEqual(R.choose("remotion", OWNER).name, "remotion")
            self.assertEqual(R.choose("REMOTION", OWNER).name, "remotion")

    def test_remotion_default_never_leaks(self):
        with env(REMOTION_ENABLED="1", RENDER_ENGINE_DEFAULT="remotion"):
            self.assertEqual(R.choose(None, OWNER).name, "remotion")
            self.assertEqual(R.choose(None, OTHER_ADMIN).name, "revideo")
        with env(RENDER_ENGINE_DEFAULT="nonsense"):
            self.assertEqual(R.choose(None, OWNER).name, "revideo")
        with env(RENDER_ENGINE_DEFAULT="ffmpeg"):
            self.assertEqual(R.choose(None, OTHER_ADMIN).name, "ffmpeg")

    def test_auto(self):
        with env():
            self.assertEqual(R.choose("auto", None).name, "ffmpeg")
        with env(RENDER_SERVICE_URL="http://render:4100"):
            self.assertEqual(R.choose("auto", None).name, "revideo")

    def test_unknown_and_unsupported(self):
        with env():
            with self.assertRaises(R.RenderError):
                R.choose("blender", OWNER)
            chart = scenejson.normalize(CHART)
            with self.assertRaises(R.UnsupportedScenes) as cm:
                R.choose("ffmpeg", None, chart)
            self.assertIn("chart", str(cm.exception))
            self.assertEqual(R.choose("revideo", None, chart).name, "revideo")

    def test_listing(self):
        with env(REMOTION_ENABLED="1"):
            rows = {r["name"]: r for r in R.listing(OTHER_ADMIN)}
            self.assertTrue(rows["revideo"]["allowed"] and rows["revideo"]["default"])
            self.assertFalse(rows["remotion"]["allowed"])
            self.assertIn("Company License", rows["remotion"]["reason"])
            self.assertTrue(rows["remotion"]["owner_only"])
            self.assertTrue({r["name"]: r for r in R.listing(OWNER)}["remotion"]["allowed"])
            self.assertNotIn("chart", rows["ffmpeg"]["types"])
            self.assertIn("MIT", rows["revideo"]["licence"])


# ------------------------------------------------------------------ sidecar adapters
class SidecarAdapterTests(unittest.TestCase):
    def setUp(self):
        ffmpeg.reset_cancel()
        self.out = Path(tempfile.mkdtemp(prefix="vividora-out-")) / "scene.mp4"

    def tearDown(self):
        ffmpeg.reset_cancel()

    def test_revideo_render_copies_visible_output(self):
        prog = []
        with FakeSidecar() as fs, env(RENDER_SERVICE_URL=fs.url, RENDER_POLL_S="0.01"):
            res = R.render_scene(SIMPLE, self.out, user=OTHER_ADMIN, on_progress=lambda p, m: prog.append(p))
            self.assertEqual(res["engine"], "revideo")
            self.assertFalse(res["fell_back"])
            self.assertTrue(self.out.is_file() and self.out.stat().st_size > 0)
            post = next(r for r in fs.requests if r[0] == "POST")
            self.assertEqual(post[2]["engine"], "revideo")
            sent = post[2]["scene"]
            self.assertEqual(sent["video"]["w"], 1080)              # normalized before sending
            self.assertIn("at", sent["scenes"][1])
            self.assertFalse(any(r[1].endswith("/file") for r in fs.requests))
        self.assertEqual(prog[-1], 1.0)
        self.assertEqual(prog, sorted(prog))

    def test_download_when_output_not_on_this_box(self):
        with FakeSidecar(output_visible=False, token="s3cret") as fs, \
                env(RENDER_SERVICE_URL=fs.url, RENDER_POLL_S="0.01", RENDER_SERVICE_TOKEN="s3cret"):
            R.render_scene(SIMPLE, self.out, user=None, engine="revideo")
            self.assertTrue(any(r[1].endswith("/file") for r in fs.requests))
            self.assertEqual(self.out.read_bytes(), fs.mp4.read_bytes())

    def test_bad_token_is_a_clear_error(self):
        with FakeSidecar(token="right") as fs, env(RENDER_SERVICE_URL=fs.url, RENDER_SERVICE_TOKEN="wrong"):
            with self.assertRaises(R.RenderError) as cm:
                R.render_scene(SIMPLE, self.out, user=None)
            self.assertIn("401", str(cm.exception))

    def test_remotion_owner_goes_to_sidecar(self):
        with FakeSidecar() as fs, env(RENDER_SERVICE_URL=fs.url, RENDER_POLL_S="0.01", REMOTION_ENABLED="1"):
            res = R.render_scene(SIMPLE, self.out, user=OWNER, engine="remotion")
            self.assertEqual(res["engine"], "remotion")
            self.assertEqual(next(r for r in fs.requests if r[0] == "POST")[2]["engine"], "remotion")

    def test_remotion_non_owner_never_reaches_sidecar(self):
        with FakeSidecar() as fs, env(RENDER_SERVICE_URL=fs.url, REMOTION_ENABLED="1"):
            with self.assertRaises(R.EngineNotAllowed):
                R.render_scene(SIMPLE, self.out, user=OTHER_ADMIN, engine="remotion")
            self.assertEqual(fs.requests, [])

    def test_failed_job(self):
        with FakeSidecar(final="failed", error="Chrome crashed") as fs, env(RENDER_SERVICE_URL=fs.url, RENDER_POLL_S="0.01"):
            with self.assertRaises(R.RenderError) as cm:
                R.render_scene(SIMPLE, self.out, user=None)
            self.assertIn("Chrome crashed", str(cm.exception))
            self.assertNotIsInstance(cm.exception, R.EngineUnavailable)   # a real failure is not hidden by the fallback

    def test_timeout_cancels_sidecar_job(self):
        with FakeSidecar(final="never") as fs, env(RENDER_SERVICE_URL=fs.url):
            c = SidecarClient(timeout_s=0.3, poll_s=0.02)
            with self.assertRaises(R.RenderError) as cm:
                c.run("revideo", scenejson.normalize(SIMPLE), self.out)
            self.assertIn("timed out", str(cm.exception))
            self.assertEqual(fs.deleted, ["job1"])

    def test_cancel_from_editor(self):
        with FakeSidecar(final="never") as fs, env(RENDER_SERVICE_URL=fs.url):
            c = SidecarClient(timeout_s=10, poll_s=0.02)
            threading.Timer(0.15, ffmpeg.CANCEL.set).start()
            with self.assertRaises(ffmpeg.Cancelled):
                c.run("revideo", scenejson.normalize(SIMPLE), self.out)
            self.assertEqual(fs.deleted, ["job1"])

    def test_sidecar_cancelled_job(self):
        with FakeSidecar(final="cancelled") as fs, env(RENDER_SERVICE_URL=fs.url, RENDER_POLL_S="0.01"):
            with self.assertRaises(ffmpeg.Cancelled):
                R.render_scene(SIMPLE, self.out, user=None)

    def test_poll_tolerates_blips_then_gives_up(self):
        c = SidecarClient(url=f"http://127.0.0.1:{free_port()}", timeout_s=5, poll_s=0.01, max_blips=2)
        with self.assertRaises(R.RenderError) as cm:
            c.wait("job1")
        self.assertIn("went away", str(cm.exception))

    def test_unreachable_falls_back_to_ffmpeg(self):
        with env(RENDER_SERVICE_URL=f"http://127.0.0.1:{free_port()}"):
            res = R.render_scene(SIMPLE, self.out, user=None)
        self.assertEqual(res["engine"], "ffmpeg")
        self.assertTrue(res["fell_back"])
        self.assertTrue(any("FFmpeg" in w for w in res["warnings"]))
        info = ffmpeg.probe(self.out)
        self.assertEqual((info["width"], info["height"]), (1080, 1920))
        self.assertAlmostEqual(info["duration"], 2.0, delta=0.15)
        self.assertTrue(info["has_audio"])

    def test_not_configured_falls_back_and_fallback_can_be_off(self):
        with env():
            self.assertEqual(R.render_scene(SIMPLE, self.out, user=None)["engine"], "ffmpeg")
        with env(RENDER_FALLBACK_FFMPEG="0"):
            with self.assertRaises(R.EngineUnavailable):
                R.render_scene(SIMPLE, self.out, user=None)
        with env():
            with self.assertRaises(R.EngineUnavailable):     # chart: ffmpeg cannot draw it, so no fallback
                R.render_scene(CHART, self.out, user=None)

    def test_revideo_fps_warning(self):
        with FakeSidecar() as fs, env(RENDER_SERVICE_URL=fs.url, RENDER_POLL_S="0.01"):
            d = {**SIMPLE, "video": {"fps": 60}}
            res = R.render_scene(d, self.out, user=None)
            self.assertTrue(any("30 fps" in w for w in res["warnings"]))
            self.assertEqual(next(r for r in fs.requests if r[0] == "POST")[2]["scene"]["video"]["fps"], 30)


# ------------------------------------------------------------------ ffmpeg engine
class FFmpegEngineTests(unittest.TestCase):
    def test_graph_and_render_every_type(self):
        media = Path(tempfile.mkdtemp(prefix="vividora-media-"))
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360",
                        "-frames:v", "1", str(media / "img.png")], check=True)
        make_mp4(media / "clip.mp4", 2)
        for name, f in (("voice.wav", 300), ("music.wav", 600)):
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                            f"sine=f={f}:d=2", str(media / name)], check=True)
        d = scenejson.normalize({
            "version": 1,
            "video": {"brand": {"handle": "@vividora", "logo": "img.png"}},
            "audio": {"voice": "voice.wav", "music": "music.wav"},
            "scenes": [
                {"type": "kinetic_text", "text": "सपने वो नहीं", "duration": 0.8},
                {"type": "title_card", "text": "मेहनत", "sub": "हर दिन", "duration": 0.6, "bg": {"gradient": ["#000", "#530"]}},
                {"type": "image_kenburns", "image": "img.png", "text": "चलो", "duration": 0.6, "pan": "left"},
                {"type": "video_clip", "video": str(media / "clip.mp4"), "start": 0.5, "duration": 0.6},
                {"type": "callout", "text": "याद रखो", "duration": 0.6},
                {"type": "lower_third", "text": "Prashant", "sub": "Creator", "duration": 0.6},
                {"type": "cta", "text": "Follow", "button": "Follow", "duration": 0.6},
            ]})
        eng = FFmpegSceneEngine(media_root=media)
        work = Path(tempfile.mkdtemp(prefix="vividora-work-"))
        out = media / "out.mp4"
        args, total = eng.build(d, out, work)
        graph = (work / "graph.txt").read_text(encoding="utf-8")
        for frag in ("zoompan", "concat=n=7", "ass=filename=", "shaping=complex", "sidechaincompress", "overlay="):
            self.assertIn(frag, graph)
        self.assertEqual(total, d["video"]["duration"])
        ass = (work / "scene.ass").read_text(encoding="utf-8")
        for txt in ("मेहनत", "याद रखो", "Prashant", "@vividora"):
            self.assertIn(txt, ass)
        eng.render(d, out)
        info = ffmpeg.probe(out)
        self.assertEqual((info["width"], info["height"]), (1080, 1920))
        self.assertAlmostEqual(info["duration"], total, delta=0.15)
        self.assertTrue(info["has_audio"])

    def test_missing_asset_message(self):
        d = scenejson.normalize({"version": 1, "scenes": [{"type": "image_kenburns", "image": "nope/missing.png"}]})
        with self.assertRaises(R.RenderError) as cm:
            FFmpegSceneEngine(media_root=Path(_tmp)).render(d, Path(_tmp) / "x.mp4")
        self.assertIn("asset not found", str(cm.exception))


# ------------------------------------------------------------------ the real Node sidecar (dry run)
@unittest.skipUnless(shutil.which("node"), "node not installed")
class NodeSidecarDryRunTests(unittest.TestCase):
    """Starts render-service/server.mjs with RENDER_DRY_RUN=1 (a colour clip instead of Revideo/Remotion — those
    need npm packages + Chrome) and drives it through the Python adapter: HTTP API, job store, asset checks, audio mix."""

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="vividora-sidecar-"))
        cls.media = cls.dir / "media"
        cls.media.mkdir()
        for name, f in (("voice.wav", 300), ("music.wav", 600)):
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                            f"sine=f={f}:d=1.5", str(cls.media / name)], check=True)
        cls.port = free_port()
        cls.env = {**os.environ, "PORT": str(cls.port), "HOST": "127.0.0.1", "RENDER_DRY_RUN": "1",
                   "OUT_DIR": str(cls.dir / "out"), "ASSET_ROOTS": str(cls.media), "ASSET_BASE": str(cls.media),
                   "FONTS_DIR": str(ROOT / "fonts"), "RENDER_SERVICE_TOKEN": "tok", "REMOTION_ENABLED": "0"}
        cls.proc = subprocess.Popen(["node", str(REPO / "render-service" / "server.mjs")], env=cls.env,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        cls.url = f"http://127.0.0.1:{cls.port}"
        for _ in range(100):
            try:
                urllib.request.urlopen(cls.url + "/health", timeout=1).read()
                break
            except OSError:
                time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=10)
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_render_with_audio_mix(self):
        out = self.dir / "res.mp4"
        doc = {**SIMPLE, "audio": {"voice": "voice.wav", "music": str(self.media / "music.wav")}}
        with env(RENDER_SERVICE_URL=self.url, RENDER_SERVICE_TOKEN="tok", RENDER_POLL_S="0.1"):
            res = R.render_scene(doc, out, user=None)
        self.assertEqual(res["engine"], "revideo")
        info = ffmpeg.probe(out)
        self.assertEqual((info["width"], info["height"]), (1080, 1920))
        self.assertTrue(info["has_audio"])
        self.assertAlmostEqual(info["duration"], 2.0, delta=0.2)

    def test_health_and_remotion_refused_by_sidecar(self):
        c = SidecarClient(url=self.url, token="tok")
        h = c.health()
        self.assertTrue(h["ok"])
        self.assertFalse(h["engines"]["remotion"])
        with self.assertRaises(R.RenderError) as cm:
            c.submit("remotion", scenejson.normalize(SIMPLE))
        self.assertEqual(cm.exception.status, 403)

    def test_missing_asset_fails_job_clearly(self):
        doc = scenejson.normalize({"version": 1, "scenes": [{"type": "image_kenburns", "image": "/etc/hostname"}]})
        c = SidecarClient(url=self.url, token="tok", poll_s=0.1, timeout_s=30)
        with self.assertRaises(R.RenderError) as cm:
            c.run("revideo", doc, self.dir / "x.mp4")
        self.assertIn("allowed folder", str(cm.exception))

    def test_token_and_unnormalized_scene(self):
        with self.assertRaises(R.RenderError) as cm:
            SidecarClient(url=self.url, token="nope").submit("revideo", scenejson.normalize(SIMPLE))
        self.assertEqual(cm.exception.status, 401)
        with self.assertRaises(R.RenderError) as cm:
            SidecarClient(url=self.url, token="tok").submit("revideo", SIMPLE)
        self.assertEqual(cm.exception.status, 422)


if __name__ == "__main__":
    unittest.main(verbosity=2)
