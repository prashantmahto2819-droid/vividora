"""Reference video → Pattern: local measurements on a tiny generated video, the vision AI faked (good JSON, bad JSON,
an answer that fails validation, an error, no AI at all), validate_pattern always consulted, the API routes and the
save path (engine/patterns.py faked — another module owns it).

    cd server && python3 tests/test_refpattern.py      (or: python3 -m pytest tests/test_refpattern.py)
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-refpattern-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"),
                   "ADMIN_PASSWORD": "test-pass-123", "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789",
                   "WEB_DIST": str(Path(TMP) / "nope"), "LLM_CACHE": "0", "WORKER_TOKEN": "test-worker-token"})
for k in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OLLAMA_URL", "IOCP_URL", "LLM_PROVIDER"):
    os.environ.pop(k, None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vividora.engine import llm, refpattern, scenejson  # noqa: E402

VIDEO = Path(TMP) / "ref.mp4"


def make_video(path: Path = VIDEO) -> Path:
    """6 s, 360x640: a red shot with a white caption band, a blue shot, a test pattern; a tone under all of it."""
    if path.exists():
        return path
    font = ""
    for f in (Path(__file__).resolve().parent.parent / "fonts").glob("*.ttf"):
        font = f":fontfile='{f}'"
        break
    vf0 = f"drawbox=x=0:y=470:w=360:h=80:color=black@0.8:t=fill,drawtext=text='BIG BOLD WORDS'{font}:fontcolor=white:fontsize=34:x=30:y=490"
    subprocess.run(["ffmpeg", "-v", "error", "-y",
                    "-f", "lavfi", "-i", "color=c=red:s=360x640:d=2:r=25",
                    "-f", "lavfi", "-i", "color=c=blue:s=360x640:d=2:r=25",
                    "-f", "lavfi", "-i", "testsrc2=s=360x640:d=2:r=25",
                    "-f", "lavfi", "-i", "sine=f=330:d=6",
                    "-filter_complex", f"[0:v]{vf0}[a];[a][1:v][2:v]concat=n=3:v=1[v]",
                    "-map", "[v]", "-map", "3:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)],
                   check=True)
    return path


def drop_patterns():
    import vividora.engine as eng
    sys.modules.pop("vividora.engine.patterns", None)
    if "patterns" in vars(eng):
        delattr(eng, "patterns")


class FakePatterns:
    """Stands in for engine/patterns.py: records every call."""

    def __init__(self):
        self.validated, self.saved = [], []
        self.reject = None          # callable(p) -> list of errors (empty = valid)

    def install(self):
        mod = types.ModuleType("vividora.engine.patterns")

        def validate_pattern(p):
            self.validated.append(json.loads(json.dumps(p)))
            errs = self.reject(p) if self.reject else []
            for k in ("name", "engine", "size", "structure", "style", "music", "voice", "target_seconds"):
                if k not in p:
                    errs.append(f"{k} missing")
            for s in p.get("structure") or []:
                if s.get("scene_type") not in scenejson.SCENE_TYPES:
                    errs.append(f"bad scene_type {s.get('scene_type')}")
            return (not errs), errs

        def save_pattern(p, user):
            self.saved.append((json.loads(json.dumps(p)), user["id"]))
            return {**p, "id": f"pat{len(self.saved)}", "owner_id": user["id"]}
        mod.validate_pattern, mod.save_pattern = validate_pattern, save_pattern
        sys.modules["vividora.engine.patterns"] = mod
        import vividora.engine as eng
        eng.patterns = mod
        return self


GOOD = {"name": "Fast facts @SomeCreator", "description": "Bold text facts, see https://example.com/x", "category": "facts",
        "engine": "revideo", "size": "9:16", "target_seconds": 30, "language": "hi",
        "voice": {"preset": "studio", "speed": 1.15, "tone": "excited, friendly"},
        "structure": [{"role": "hook", "scene_type": "kinetic_text", "max_words": 7, "duration_hint": 2},
                      {"role": "fact 1", "scene_type": "broll", "max_words": 14, "duration_hint": 4},
                      {"role": "proof", "scene_type": "graph", "max_words": 10, "duration_hint": 3},
                      {"role": "cta", "scene_type": "subscribe", "max_words": 6, "duration_hint": 2}],
        "style": {"caption_style": "hormozi", "highlight_color": "#ff0", "font": "Baloo2", "transitions": ["slide"], "callout_style": "arrow"},
        "music": {"mood": "energetic", "ducking": True},
        "prompt_hints": "Start with a shocking number #viral. Bold yellow words on every shot.",
        "summary_hi": "तेज़ cuts, हर shot पर बड़ा पीला text"}


class Measure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        make_video()
        cls.m, cls.jpegs = refpattern.measure(VIDEO)

    def test_numbers(self):
        m = self.m
        self.assertAlmostEqual(m["duration"], 6.0, delta=0.3)
        self.assertEqual(m["size"], "9:16")
        self.assertLess(m["aspect"], 1)
        self.assertGreaterEqual(m["cuts"], 2)
        self.assertAlmostEqual(m["avg_shot"], 2.0, delta=0.5)
        self.assertIn(m["pace"], ("fast", "medium", "slow"))
        self.assertTrue(m["audio"]["has_audio"])
        self.assertIsNotNone(m["audio"]["loudness_lufs"])
        self.assertIn(m["text"]["level"], ("low", "medium", "high"))       # the caption band on the first shot is seen
        self.assertEqual(m["text"]["position"], "bottom")

    def test_keyframes(self):
        self.assertTrue(8 <= len(self.jpegs) <= 12, len(self.jpegs))
        self.assertTrue(all(j[:2] == b"\xff\xd8" for j in self.jpegs))
        self.assertEqual(len(self.m["keyframe_times"]), len(self.jpegs))

    def test_keyframe_times(self):
        t = refpattern._keyframe_times(60, [i * 1.0 for i in range(1, 60)])
        self.assertEqual(len(t), 12)
        t = refpattern._keyframe_times(20, [])
        self.assertTrue(8 <= len(t) <= 12, t)
        self.assertTrue(all(0 <= x < 20 for x in t))

    def test_transcript_pace(self):
        tr = {"segments": [{"start": 0, "end": 3, "text": "एक दो तीन चार पांच छह सात आठ नौ दस"}]}
        au = refpattern.audio_profile(VIDEO, 6.0, True, {"loudness": -20, "energy": 0.3}, tr)
        self.assertEqual(au["words_per_minute"], 200.0)
        self.assertTrue(au["speech"])

    def test_voice_model_regions(self):
        from vividora.engine import vad
        keep = vad.speech
        vad.speech = lambda path, **k: [(0.0, 2.0), (3.0, 5.5)]        # Silero heard two spoken stretches
        try:
            au = refpattern.audio_profile(VIDEO, 6.0, True, {"loudness": -20, "energy": 0.3})
        finally:
            vad.speech = keep
        self.assertEqual((au["speech"], au["speech_by"], au["speech_ratio"]), (True, "silero", 0.75))
        self.assertTrue(au["music_bed"])                 # the tone keeps the pauses loud
        self.assertGreater(au["pause_level_db"], -38)

    def test_not_a_video(self):
        wav = Path(TMP) / "a.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=3", str(wav)], check=True)
        with self.assertRaises(ValueError):
            refpattern.measure(wav)


class Analyze(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        make_video()
        cls.m, cls.jpegs = refpattern.measure(VIDEO)

    def setUp(self):
        self.fp = FakePatterns().install()
        self._measure = refpattern.measure
        refpattern.measure = lambda path, transcript=None, prog=None: (json.loads(json.dumps(self.m)), list(self.jpegs))

    def tearDown(self):
        refpattern.measure = self._measure
        drop_patterns()

    def test_good_json(self):
        seen = {}

        def ask(prompt, images, system="", max_tokens=0):
            seen.update(prompt=prompt, n=len(images), system=system)
            return GOOD
        r = refpattern.analyze(VIDEO, ask=ask, name="")
        p = r["pattern"]
        self.assertEqual(r["by"], "ai")
        self.assertEqual(seen["n"], len(self.jpegs))
        self.assertIn("style only", seen["system"].lower())
        self.assertIn("do not", seen["prompt"].lower())
        self.assertEqual([s["scene_type"] for s in p["structure"]], ["kinetic_text", "video_clip", "chart", "cta"])
        self.assertEqual(p["structure"][1]["role"], "fact_1")
        self.assertEqual(p["style"], {"caption_style": "hormozi", "highlight_color": "#FFFF00", "font": "Baloo2",
                                      "transitions": "slide", "callout_style": "arrow"})
        for txt in (p["name"], p["description"], p["prompt_hints"]):
            self.assertNotIn("@", txt)
            self.assertNotIn("http", txt)
            self.assertNotIn("#viral", txt)
        self.assertIn("excited", p["prompt_hints"])          # the voice tone lives in the hints (contract has no voice.tone)
        self.assertEqual(set(p["voice"]), {"preset", "speed"})
        self.assertIsNone(p["brand_kit"])
        self.assertFalse(p["builtin"])
        self.assertTrue(self.fp.validated, "validate_pattern was not called")
        self.assertIn("तेज़ cuts", r["summary"])
        self.assertIn("copy", r["note"])
        self.assertEqual(r["llm_calls"], 1)

    def test_name_wins(self):
        r = refpattern.analyze(VIDEO, ask=lambda *a, **k: GOOD, name="मेरा style")
        self.assertEqual(r["pattern"]["name"], "मेरा style")

    def test_bad_json(self):
        for bad in (None, "not json", {"foo": 1}, [1, 2]):
            r = refpattern.analyze(VIDEO, ask=lambda *a, b=bad, **k: b)
            self.assertEqual(r["by"], "heuristic", bad)
            self.assertTrue(any("समझ नहीं" in w for w in r["warnings"]), r["warnings"])
            self.assertTrue(r["pattern"]["structure"])

    def test_garbage_values_repaired(self):
        raw = {"engine": "premiere", "size": "4:3", "target_seconds": "abc", "voice": {"preset": "robot", "speed": 9},
               "structure": [{"role": "x", "scene_type": "hologram", "max_words": 500, "duration_hint": -3}, "junk"],
               "style": {"caption_style": "comic", "highlight_color": "red", "font": "Arial", "transitions": "wipe"},
               "music": {"mood": "weird", "ducking": "yes"}}
        r = refpattern.analyze(VIDEO, ask=lambda *a, **k: raw)
        p = r["pattern"]
        self.assertEqual(r["by"], "ai")
        self.assertIn(p["engine"], refpattern.ENGINES)
        self.assertEqual(p["size"], "9:16")
        self.assertEqual(p["voice"]["speed"], 1.5)
        self.assertEqual(p["structure"], [{"role": "x", "scene_type": "kinetic_text", "max_words": 120, "duration_hint": 0.5}])
        self.assertTrue(p["style"]["highlight_color"].startswith("#"))
        self.assertIn(p["style"]["font"], scenejson.FONTS)
        self.assertIn(p["style"]["transitions"], scenejson.TRANSITIONS)
        self.assertTrue(any("ठीक किया" in w for w in r["warnings"]))

    def test_validation_fails_then_structure_repaired(self):
        self.fp.reject = lambda p: ["too many parts"] if len(p["structure"]) == 4 and p["structure"][0]["max_words"] == 7 else []
        r = refpattern.analyze(VIDEO, ask=lambda *a, **k: GOOD)
        self.assertEqual(r["by"], "ai")
        self.assertEqual(r["pattern"]["style"]["caption_style"], "hormozi")       # the AI's style stays
        self.assertNotEqual(r["pattern"]["structure"][0]["max_words"], 7)        # the measured structure came in
        self.assertGreaterEqual(len(self.fp.validated), 2)

    def test_validation_fails_always_falls_back(self):
        self.fp.reject = lambda p: ["nope"] if p["style"]["caption_style"] == "hormozi" else []
        r = refpattern.analyze(VIDEO, ask=lambda *a, **k: GOOD)
        self.assertEqual(r["by"], "heuristic")
        self.assertTrue(any("valid नहीं" in w for w in r["warnings"]))

    def test_ai_error(self):
        def boom(*a, **k):
            raise RuntimeError("HTTP 500")
        r = refpattern.analyze(VIDEO, ask=boom)
        self.assertEqual(r["by"], "heuristic")
        self.assertTrue(any("HTTP 500" in w for w in r["warnings"]))

    def test_no_llm(self):
        keep = llm.vision_available
        llm.vision_available = lambda: None
        try:
            r = refpattern.analyze(VIDEO)
        finally:
            llm.vision_available = keep
        self.assertEqual(r["by"], "heuristic")
        self.assertEqual(r["llm_calls"], 0)
        p = r["pattern"]
        ok, errs = sys.modules["vividora.engine.patterns"].validate_pattern(p)
        self.assertTrue(ok, errs)
        self.assertTrue(self.fp.validated)
        self.assertIn("AI उपलब्ध नहीं", r["summary"])
        self.assertEqual(p["size"], "9:16")
        self.assertEqual(p["structure"][-1]["scene_type"], "cta")

    def test_without_patterns_module(self):
        drop_patterns()
        sys.modules["vividora.engine.patterns"] = None      # import fails → noted, not fatal
        r = refpattern.analyze(VIDEO, ask=lambda *a, **k: GOOD)
        self.assertEqual(r["by"], "ai")
        self.assertTrue(any("validate_pattern उपलब्ध नहीं" in w for w in r["warnings"]))


# ------------------------------------------------------------------ API (ASGI called directly — no httpx needed)
def asgi(app, method: str, path: str, *, json_body=None, raw: bytes | None = None, headers: dict | None = None):
    qs = ""
    if "?" in path:
        path, qs = path.split("?", 1)
    data = raw if raw is not None else (json.dumps(json_body).encode() if json_body is not None else b"")
    hdrs = [(k.lower().encode(), str(v).encode()) for k, v in (headers or {}).items()]
    if json_body is not None:
        hdrs.append((b"content-type", b"application/json"))
    hdrs.append((b"content-length", str(len(data)).encode()))
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
             "path": path, "raw_path": path.encode(), "query_string": qs.encode(), "headers": hdrs,
             "client": ("127.0.0.1", 5000), "server": ("testserver", 80), "root_path": ""}
    out = {"status": 0, "body": b""}
    sent = {"done": False}

    async def receive():
        if not sent["done"]:
            sent["done"] = True
            return {"type": "http.request", "body": data, "more_body": False}
        await asyncio.sleep(0.01)
        return {"type": "http.disconnect"}

    async def send(msg):
        if msg["type"] == "http.response.start":
            out["status"] = msg["status"]
        elif msg["type"] == "http.response.body":
            out["body"] += msg.get("body", b"")
    asyncio.run(app(scope, receive, send))
    try:
        return out["status"], json.loads(out["body"] or b"null")
    except ValueError:
        return out["status"], out["body"]


class FakeClient:
    """What worker/cpu.py's handler needs from the API client."""

    def __init__(self, files: dict):
        self.files, self.beats = files, []

    def download_library(self, item_id, dest):
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(self.files[item_id], dest)
        return dest

    def download(self, asset_id, dest):
        return self.download_library(asset_id, dest)

    def heartbeat(self, job_id, progress=None, message=None):
        self.beats.append((progress, message))
        return True


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        make_video()
        from vividora.app import create_app
        cls.app = create_app()
        st, r = asgi(cls.app, "POST", "/api/auth/login", json_body={"email": "admin@vividora.local", "password": "test-pass-123"})
        assert st == 200, r
        cls.h = {"authorization": f"Bearer {r['token']}"}

    def setUp(self):
        self.fp = FakePatterns().install()
        self._vis = llm.vision_available
        llm.vision_available = lambda: None          # the worker runs without AI here (heuristic path)

    def tearDown(self):
        llm.vision_available = self._vis
        drop_patterns()

    def _upload(self) -> dict:
        st, it = asgi(self.app, "PUT", "/api/library?kind=broll&filename=ref.mp4", raw=VIDEO.read_bytes(), headers=self.h)
        self.assertEqual(st, 201, it)
        return it

    def _run_worker(self, item_id: str) -> dict:
        from vividora.worker import cpu
        wh = {"x-worker-token": "test-worker-token"}
        st, cl = asgi(self.app, "POST", "/api/worker/claim", json_body={"kinds": ["ref_pattern"], "worker": "t"}, headers=wh)
        self.assertEqual(st, 200, cl)
        self.assertEqual(cl["job"]["kind"], "ref_pattern")
        fc = FakeClient({item_id: VIDEO})
        res = cpu.handle(fc, cl["job"], cl["project"], cl["assets"])
        self.assertTrue(fc.beats, "no progress was reported")
        st, r = asgi(self.app, "POST", f"/api/worker/jobs/{cl['job']['id']}/done", json_body={"result": res},
                     headers={**wh, "x-job": cl["job"]["id"]})
        self.assertEqual(st, 200, r)
        return cl["job"]

    def test_flow(self):
        it = self._upload()
        st, r = asgi(self.app, "POST", "/api/patterns/from-video", json_body={"library_id": it["id"], "name": "Mera style"}, headers=self.h)
        self.assertEqual(st, 201, r)
        jid = r["job"]["id"]
        self.assertEqual(r["job"]["status"], "queued")
        st, g = asgi(self.app, "GET", f"/api/patterns/from-video/{jid}", headers=self.h)
        self.assertEqual((st, g["status"], g["result"]), (200, "queued", None))
        st, _ = asgi(self.app, "POST", f"/api/patterns/from-video/{jid}/save", json_body={}, headers=self.h)
        self.assertEqual(st, 409)                                             # not ready yet
        self._run_worker(it["id"])
        st, g = asgi(self.app, "GET", f"/api/patterns/from-video/{jid}", headers=self.h)
        self.assertEqual((st, g["status"]), (200, "done"), g)
        res = g["result"]
        self.assertEqual(res["pattern"]["name"], "Mera style")
        self.assertEqual(res["by"], "heuristic")
        self.assertIn("cuts", res["summary"])
        self.assertIn("copy", res["note"])
        self.assertGreaterEqual(res["measured"]["cuts"], 2)
        st, lst = asgi(self.app, "GET", "/api/patterns/from-video", headers=self.h)
        self.assertTrue(any(j["id"] == jid for j in lst["jobs"]))
        # save the edited draft: a name change and a scene type in other words — repaired before validate + save
        edited = {**res["pattern"], "name": "Edited", "structure": [{"role": "hook", "scene_type": "title", "max_words": 6, "duration_hint": 2}]}
        st, s = asgi(self.app, "POST", f"/api/patterns/from-video/{jid}/save", json_body={"pattern": edited}, headers=self.h)
        self.assertEqual(st, 201, s)
        self.assertEqual(s["pattern"]["id"], "pat1")
        saved, uid = self.fp.saved[0]
        self.assertEqual(saved["name"], "Edited")
        self.assertEqual(saved["structure"][0]["scene_type"], "title_card")
        self.assertFalse(saved["builtin"])
        self.assertTrue(uid)
        st, g = asgi(self.app, "GET", f"/api/patterns/from-video/{jid}", headers=self.h)
        self.assertEqual(g["result"]["saved"]["id"], "pat1")
        # invalid by patterns.validate_pattern → 422, nothing saved
        self.fp.reject = lambda p: ["name too short"] if p["name"] == "x" else []
        st, s = asgi(self.app, "POST", f"/api/patterns/from-video/{jid}/save", json_body={"pattern": {**res["pattern"], "name": "x"}}, headers=self.h)
        self.assertEqual(st, 422, s)
        self.assertEqual(len(self.fp.saved), 1)

    def test_bad_sources(self):
        st, _ = asgi(self.app, "POST", "/api/patterns/from-video", json_body={}, headers=self.h)
        self.assertEqual(st, 422)
        st, _ = asgi(self.app, "POST", "/api/patterns/from-video", json_body={"library_id": "nope"}, headers=self.h)
        self.assertEqual(st, 404)
        st, _ = asgi(self.app, "POST", "/api/patterns/from-video", json_body={"path": "../../etc/passwd"}, headers=self.h)
        self.assertEqual(st, 404)
        st, _ = asgi(self.app, "POST", "/api/patterns/from-video", json_body={"path": "ws_other/library/broll/x.mp4"}, headers=self.h)
        self.assertEqual(st, 404)
        st, _ = asgi(self.app, "GET", "/api/patterns/from-video/nojob", headers=self.h)
        self.assertEqual(st, 404)
        st, _ = asgi(self.app, "POST", "/api/patterns/from-video", json_body={"library_id": "x"})
        self.assertEqual(st, 401)

    def test_path_source(self):
        it = self._upload()
        from vividora import db
        path = db.get("library", it["id"])["path"]
        st, r = asgi(self.app, "POST", "/api/patterns/from-video", json_body={"path": path}, headers=self.h)
        self.assertEqual(st, 201, r)
        job = db.get("jobs", r["job"]["id"])
        self.assertEqual(job["payload"]["library_id"], it["id"])
        from vividora import service
        with db.tx() as c:                     # a failed tool job leaves the hidden tools project alone
            service.fail_job(c, job, "ValueError: boom")
        st, g = asgi(self.app, "GET", f"/api/patterns/from-video/{job['id']}", headers=self.h)
        self.assertEqual((g["status"], g["error"]), ("failed", "ValueError: boom"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
