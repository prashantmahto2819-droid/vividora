"""Pattern pipeline (engine/pattern_pipeline.py + api/pattern_run_api.py): the prompt follows the pattern, LLM JSON
becomes valid scene JSON, an invalid answer is asked once more with its errors, no AI → simple heuristic scenes,
TTS word times land in kinetic_text, brand kit / music / engine rules, sidecar down → FFmpeg, and the API queues a
`pattern_video` job whose result puts the project in review_output (approval). TTS / align / render are faked
except in one end-to-end check with the real FFmpeg engine (skipped without ffmpeg).

    python3 -m pytest -q tests/test_pattern_pipeline.py
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import types
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-pattern-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"), "ADMIN_PASSWORD": "test-pass-123",
                   "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789", "WEB_DIST": str(Path(TMP) / "nope"),
                   "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij"})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vividora.engine import pattern_pipeline as pp  # noqa: E402
from vividora.engine import renderers, scenejson, tts  # noqa: E402

PATTERN = {"id": "pat_tips", "name": "3 Tips Reel", "description": "hook, तीन बातें, follow", "category": "tips",
           "engine": "revideo", "size": "9:16", "target_seconds": 25, "language": "hi",
           "voice": {"preset": "hi_kokoro_omega", "speed": 1.05},
           "structure": [{"role": "hook", "scene_type": "title_card", "max_words": 10, "duration_hint": 2.5},
                         {"role": "point", "scene_type": "kinetic_text", "max_words": 18, "duration_hint": 5},
                         {"role": "point", "scene_type": "chart", "max_words": 18},
                         {"role": "cta", "scene_type": "cta", "max_words": 10}],
           "style": {"caption_style": "hormozi", "highlight_color": "#00FF88", "font": "Poppins", "transitions": "slide", "callout_style": "box"},
           "music": {"mood": "motivational", "ducking": True}, "brand_kit": None, "prompt_hints": "हर बात में एक संख्या",
           "builtin": True, "owner_id": None, "created_at": "2026-11-01T00:00:00+00:00"}

GOOD = {"version": 1, "video": {"size": "9:16"}, "scenes": [
    {"type": "title_card", "text": "सुबह की 3 आदतें", "sub": "पूरा देखें", "say": "सुबह की तीन *आदतें* जो सब बदल दें"},
    {"type": "kinetic_text", "text": "पानी पिएँ", "say": "उठते ही दो गिलास पानी पिएँ"},
    {"type": "chart", "text": "नींद", "chart": {"kind": "bar", "labels": ["6h", "8h"], "values": [60, 90], "unit": "%"}, "say": "आठ घंटे की नींद से ध्यान नब्बे प्रतिशत"},
    {"type": "cta", "text": "Follow करें", "button": "Follow", "say": "ऐसी और बातों के लिए follow करें"}]}


class Asker:
    def __init__(self, *answers):
        self.answers, self.prompts = list(answers), []

    def __call__(self, prompt, *, system="", max_tokens=0):
        self.prompts.append(prompt)
        return self.answers.pop(0) if self.answers else None


def fake_track(payload, work, on_progress=None):
    """tts.build_track stand-in: 0.35 s lead-in, 0.4 s per word, the payload's pauses; real word_times."""
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    t, segs = 0.35, []
    for s in payload["segments"]:
        heard = tts.plain_text(s["text"])
        end = t + 0.4 * len(heard.split())
        segs.append({"text": s["text"], "start": round(t, 3), "end": round(end, 3), "words": tts.word_times(heard, t, end)})
        t = end + s.get("pause", 0.3)
    p = work / "voice.m4a"
    p.write_bytes(b"fake")
    fake_track.payload = payload
    return {"path": p, "duration": round(segs[-1]["end"] + 0.5, 3), "segments": segs}


def no_align(transcript, audio, lang):
    return transcript, 0


class FakeRender:
    """renderers.render_scene stand-in; `down` = the sidecar engines raise EngineUnavailable."""

    def __init__(self, down=False):
        self.down, self.calls = down, []

    def __call__(self, doc, out, *, user, engine, on_progress=None, fallback=None):
        self.calls.append({"doc": doc, "engine": engine})
        if engine != "ffmpeg" and self.down:
            raise renderers.EngineUnavailable("sidecar down")
        norm, warns = scenejson.prepare(doc)
        if engine == "ffmpeg":
            renderers.get("ffmpeg").require_types(norm)          # chart would raise here
        Path(out).write_bytes(b"mp4")
        return {"engine": engine, "path": str(out), "warnings": warns, "fell_back": False, "duration": norm["video"]["duration"]}


# ---------------------------------------------------------------- prompt + scene JSON
def test_prompt_follows_pattern() -> None:
    system, prompt = pp.build_prompt(PATTERN, "सुबह जल्दी उठना", notes="students के लिए", script="", assets=["library/img/a.jpg"])
    assert "JSON" in system and "same number of scenes" in system
    for want in ("सुबह जल्दी उठना", "students के लिए", "Hindi", "1080x1920", "about 25 s", "1. role=hook → type title_card, at most 10 spoken words",
                 "3. role=point → type chart", "4. role=cta", "हर बात में एक संख्या", "library/img/a.jpg", "kinetic_text", '"version": 1', "hormozi"):
        assert want in prompt, want
    _, again = pp.build_prompt(PATTERN, "x", errors=["scenes[1].type: wrong"], previous={"scenes": []})
    assert "previous answer had these errors" in again and "scenes[1].type: wrong" in again and "Previous answer" in again
    _, noassets = pp.build_prompt(PATTERN, "x")
    assert "do not use image_kenburns or video_clip" in noassets
    print("PASS prompt: topic, notes, language, size, target, structure + limits, hints, assets, schema, re-ask errors")


def test_llm_json_to_valid_scene() -> None:
    ask = Asker(json.loads(json.dumps(GOOD)))
    r = pp.make_scene(PATTERN, "सुबह की आदतें", ask=ask)
    assert r["source"] == "llm" and len(ask.prompts) == 1 and not r["errors"], r
    assert scenejson.validate(r["doc"])[0] == [] and all("say" not in s for s in r["doc"]["scenes"])
    assert r["narration"][0] == "सुबह की तीन *आदतें* जो सब बदल दें" and len(r["narration"]) == 4
    assert r["doc"]["video"]["size"] == "1080x1920"
    # a model that wraps the answer / answers with text around the JSON
    r2 = pp.make_scene(PATTERN, "x", ask=Asker({"scene": json.loads(json.dumps(GOOD))}))
    assert r2["source"] == "llm"
    r3 = pp.make_scene(PATTERN, "x", ask=Asker("यह रहा:\n```json\n" + json.dumps(GOOD, ensure_ascii=False) + "\n```"))
    assert r3["source"] == "llm"
    print("PASS LLM answer → valid scene JSON v1 + narration from `say` (wrapped / fenced answers too)")


def test_reask_once_with_errors() -> None:
    bad = json.loads(json.dumps(GOOD))
    bad["scenes"][1]["type"] = "spinning_cube"
    bad["scenes"].pop()                                       # 3 scenes instead of 4
    ask = Asker(bad, json.loads(json.dumps(GOOD)))
    r = pp.make_scene(PATTERN, "x", ask=ask)
    assert r["source"] == "llm_retry" and len(ask.prompts) == 2, r
    assert "spinning_cube" in ask.prompts[1] or "scenes[1].type" in ask.prompts[1]
    assert "exactly 4 scenes" in ask.prompts[1]
    # too many words for the hook slot is a pattern error too
    long_hook = json.loads(json.dumps(GOOD))
    long_hook["scenes"][0]["say"] = " ".join(["शब्द"] * 30)
    lh_doc, lh_say = pp.split_say(long_hook)
    errs = pp.check(lh_doc, PATTERN, lh_say, [])
    assert any("at most 10 spoken words" in e for e in errs), errs
    # an image path that was not offered
    img = json.loads(json.dumps(GOOD))
    img["scenes"][1] = {"type": "image_kenburns", "image": "/etc/passwd.jpg", "say": "देखो"}
    assert any("not in the asset list" in e for e in pp.check(pp.split_say(img)[0], PATTERN, pp.split_say(img)[1], []))
    # still invalid after the second try → heuristic, with a warning that names the errors
    ask = Asker(bad, bad)
    r = pp.make_scene(PATTERN, "सुबह की आदतें", ask=ask)
    assert r["source"] == "heuristic" and len(ask.prompts) == 2 and r["warnings"] and "सादे नियम" in r["warnings"][0]
    assert scenejson.validate(r["doc"])[0] == []
    print("PASS invalid answer → asked once more with the error list; still invalid → heuristic + warning")


def test_heuristic_fallback() -> None:
    os.environ["LLM_PROVIDER"] = ""
    for k in ("IOCP_URL", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OLLAMA_URL"):
        os.environ.pop(k, None)
    r = pp.make_scene(PATTERN, "पैसे बचाने के 3 तरीके", script="हर महीने budget बनाएँ। बाहर खाना कम करें। SIP शुरू करें।")
    assert r["source"] == "heuristic" and "AI नहीं मिला" in r["warnings"][0]
    doc = r["doc"]
    assert scenejson.validate(doc)[0] == [] and len(doc["scenes"]) == 4
    assert [s["type"] for s in doc["scenes"]] == ["title_card", "kinetic_text", "callout", "cta"]      # chart → callout without data
    assert "budget" in r["narration"][1] and "SIP" in r["narration"][2] and doc["scenes"][3]["button"] == "Follow"
    # every scene type and an empty pattern still give valid JSON; English CTA
    odd = {"language": "en", "size": "16:9", "structure": [{"role": "hook", "scene_type": "image_kenburns"}, {"role": "x", "scene_type": "lower_third"},
                                                         {"role": "y", "scene_type": "video_clip"}, {"role": "cta", "scene_type": "nonsense"}]}
    d2, n2 = pp.heuristic(odd, "Save money")
    assert scenejson.validate(d2)[0] == [] and d2["video"]["size"] == "1920x1080" and len(n2) == 4
    d3, n3 = pp.heuristic({}, "")
    assert scenejson.validate(d3)[0] == [] and len(d3["scenes"]) == 5 and all(n3)
    print("PASS no AI → heuristic scenes from topic / script, valid for every pattern shape")


# ---------------------------------------------------------------- voice, timings, look, render
def _run(render, payload_extra=None, ask=None):
    work = Path(tempfile.mkdtemp(prefix="pp-run-", dir=TMP))
    payload = {"pattern": PATTERN, "topic": "सुबह की आदतें", "brand": {"highlight": "#FF2200", "primary": "#FFFFFF", "font": "Mukta", "handle": "@theprashantmahto"},
               "logo": {"id": "logo1", "path": "ws_1/library/logo/l.png"}, "music": {"id": "mus1", "path": "ws_1/library/music/m.mp3"},
               "user": {"id": "u1", "role": "admin", "workspace_id": "w1"}, **(payload_extra or {})}

    def fetch(item_id, dest):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"x")
        return dest
    shared = []

    def share(path, kind):
        shared.append(kind)
        return f"ws_1/p_1/work/{Path(path).name}"
    r = pp.produce(payload, work, ask=ask or Asker(json.loads(json.dumps(GOOD))), build_track=fake_track, align_fn=no_align,
                   render_fn=render, fetch_library=fetch, share=share)
    return r, shared


def test_tts_timings_brand_music_render() -> None:
    render = FakeRender()
    r, shared = _run(render)
    assert r["engine"] == "revideo" and r["source"] == "llm" and shared == ["pattern_voice"]
    tp = fake_track.payload
    assert tp["voice"]["id"] == "hi_kokoro_omega" and tp["speed"] == 1.05 and tp["language"] == "hi" and len(tp["segments"]) == 4
    doc = render.calls[0]["doc"]
    # shared paths for the sidecar; brand kit wins over the pattern highlight; pattern font / transitions / page size
    assert doc["audio"]["voice"] == "ws_1/p_1/work/voice.m4a" and doc["audio"]["music"] == "ws_1/library/music/m.mp3" and doc["audio"]["duck"] is True
    b = doc["video"]["brand"]
    assert b["logo"] == "ws_1/library/logo/l.png" and b["colors"]["primary"] == "#FF2200" and b["colors"]["text"] == "#FFFFFF"
    assert b["fonts"] == {"heading": "Mukta", "body": "Mukta"} and b["handle"] == "@theprashantmahto"
    sc = doc["scenes"]
    assert sc[1]["transition"] == "slide" and "transition" not in sc[0] and sc[1]["style"]["per_page"] == 2
    # word timings: kinetic_text gets the TTS words relative to its own start, scenes follow the voice
    words = sc[1]["words"]
    assert [w["w"] for w in words] == "उठते ही दो गिलास पानी पिएँ".split() and words[0]["t"] >= 0 and all(w["d"] > 0 for w in words)
    norm = r["scene"]
    total = round(sum(s["duration"] for s in norm["scenes"]), 2)
    assert abs(norm["video"]["duration"] - total) < 0.01 and norm["video"]["duration"] >= norm["audio"]["voice_duration"] - 0.01
    assert abs(norm["scenes"][1]["at"] - (0.35 + 0.4 * 8 + pp.GAP)) < 0.01           # scene 2 starts with its line
    assert r["transcript"]["segments"][0]["words"][0]["w"] == "सुबह" and r["narration"][0].startswith("सुबह")
    # emphasis marker *आदतें* is not a kinetic scene here; the chart stays a chart for Revideo
    assert sc[2]["type"] == "chart"
    print("PASS TTS (pattern voice) → word timings in kinetic_text, scene lengths from the voice, brand kit + music + style")


def test_sidecar_down_falls_back_to_ffmpeg() -> None:
    render = FakeRender(down=True)
    r, _ = _run(render)
    assert [c["engine"] for c in render.calls] == ["revideo", "ffmpeg"] and r["engine"] == "ffmpeg" and r["fell_back"]
    ff = render.calls[1]["doc"]
    assert ff["audio"]["voice"].endswith("voice.m4a") and Path(ff["audio"]["voice"]).is_absolute()            # local copies
    assert Path(ff["audio"]["music"]).exists() and Path(ff["video"]["brand"]["logo"]).exists()
    assert ff["scenes"][2]["type"] == "callout" and "chart" not in ff["scenes"][2]                           # FFmpeg has no chart
    assert any("FFmpeg" in w for w in r["warnings"])
    print("PASS sidecar down → FFmpeg with local files, chart → callout, warning")


def test_remotion_owner_rule() -> None:
    os.environ.pop("REMOTION_ENABLED", None)
    render = FakeRender()
    r, _ = _run(render, {"engine": "remotion"})
    assert render.calls[0]["engine"] == "revideo" and any("Remotion" in w for w in r["warnings"])
    os.environ["REMOTION_ENABLED"] = "1"
    os.environ["OPERATOR_WORKSPACE"] = "w1"
    try:
        render = FakeRender()
        _run(render, {"engine": "remotion"})
        assert render.calls[0]["engine"] == "remotion"                            # the owner may
        render = FakeRender()
        _run(render, {"engine": "remotion", "user": {"id": "u2", "role": "editor", "workspace_id": "w2"}})
        assert render.calls[0]["engine"] == "revideo"                             # anyone else: Revideo
    finally:
        os.environ.pop("REMOTION_ENABLED", None)
        os.environ.pop("OPERATOR_WORKSPACE", None)
    print("PASS Remotion only for the owner; everyone else Revideo with a warning")


def test_tts_failure_still_makes_a_video() -> None:
    def broken(payload, work, on_progress=None):
        raise tts.TTSMissing("VoiceStudio चालू नहीं")
    render = FakeRender()
    work = Path(tempfile.mkdtemp(dir=TMP))
    r = pp.produce({"pattern": PATTERN, "topic": "x"}, work, ask=Asker(json.loads(json.dumps(GOOD))), build_track=broken,
                   align_fn=no_align, render_fn=render)
    assert r["voice"] is None and "audio" not in render.calls[0]["doc"] and any("आवाज़ नहीं बनी" in w for w in r["warnings"])
    print("PASS no voice → video without voice-over + warning (not a failed job)")


def test_real_ffmpeg_end_to_end() -> None:
    if not shutil.which("ffmpeg"):
        print("SKIP ffmpeg not installed")
        return
    os.environ["VIVIDORA_TTS"] = "fake"
    os.environ.pop("RENDER_SERVICE_URL", None)
    try:
        work = Path(tempfile.mkdtemp(dir=TMP))
        pat = {**PATTERN, "engine": "revideo", "structure": PATTERN["structure"][:2] + PATTERN["structure"][3:]}
        r = pp.produce({"pattern": pat, "topic": "सुबह जल्दी उठें", "script": "रात को फ़ोन दूर रखें।"}, work, ask=Asker(None))
        assert r["engine"] == "ffmpeg" and Path(r["path"]).stat().st_size > 10_000 and r["voice"], r
        assert any(s.get("words") for s in r["scene"]["scenes"] if s["type"] == "kinetic_text")
    finally:
        os.environ.pop("VIVIDORA_TTS", None)
    print("PASS real run: heuristic scenes → fake TTS → FFmpeg engine (no sidecar) → mp4")


# ---------------------------------------------------------------- API + queue + approval
def test_api_run_queue_and_approval() -> None:
    from starlette.testclient import TestClient

    from vividora import db, service, storage
    from vividora.app import create_app
    fake = types.ModuleType("vividora.engine.patterns")
    store = {"pat_tips": PATTERN, "pat_other": {**PATTERN, "id": "pat_other", "builtin": False, "owner_id": "someone-else"}}
    fake.get_pattern = lambda pattern_id, workspace_id=None: store.get(pattern_id)
    sys.modules["vividora.engine.patterns"] = fake
    os.environ.pop("REMOTION_ENABLED", None)
    try:
        with TestClient(create_app()) as c:
            assert c.post("/api/patterns/pat_tips/run", json={"topic": "x"}).status_code == 401      # not logged in
            tok = c.post("/api/auth/login", json={"email": "admin@vividora.local", "password": "test-pass-123"}).json()["token"]
            h = {"authorization": f"Bearer {tok}"}
            assert c.post("/api/patterns/nope/run", json={"topic": "x"}, headers=h).status_code == 404
            assert c.post("/api/patterns/pat_other/run", json={"topic": "x"}, headers=h).status_code == 404     # not yours
            assert c.post("/api/patterns/pat_tips/run", json={"topic": " "}, headers=h).status_code == 422
            assert c.post("/api/patterns/pat_tips/run", json={"topic": "x", "engine_override": "blender"}, headers=h).status_code == 422
            assert c.post("/api/patterns/pat_tips/run", json={"topic": "x", "engine_override": "remotion"}, headers=h).status_code == 403
            r = c.post("/api/patterns/pat_tips/run", json={"topic": "सुबह की 3 आदतें", "notes": "छात्रों के लिए"}, headers=h)
            assert r.status_code == 202, r.text
            out = r.json()
            job = db.get("jobs", out["job_id"])
            assert job["kind"] == "pattern_video" and job["status"] == "queued" and job["project_id"] == out["project_id"]
            pl = job["payload"]
            assert pl["pattern"]["id"] == "pat_tips" and pl["topic"] == "सुबह की 3 आदतें" and pl["notes"] == "छात्रों के लिए"
            assert pl["engine"] == "revideo" and pl["user"]["role"] == "admin" and "password" not in json.dumps(pl)
            p = db.get("projects", out["project_id"])
            assert p["kind"] == "pattern" and p["status"] == "rendering" and p["meta"]["pattern_run"]["stage"] == "queued"
            st = c.get(f"/api/patterns/runs/{out['job_id']}", headers=h).json()
            assert st["job"]["status"] == "queued" and st["project"]["id"] == out["project_id"]
            assert c.get("/api/patterns/runs/nope", headers=h).status_code == 404
            from vividora import queue as q
            assert "pattern_video" in q.HEAVY and q._priority("pattern_video") == 2              # waits behind quick steps

            # the worker finished: video + voice uploaded under the project; after_job → review_output
            rel = str(storage.project_dir(p["workspace_id"], p["id"]) / "out" / "pattern.mp4")
            storage.ensure_parent(rel).write_bytes(b"mp4")
            result = {"files": [{"kind": "render", "label": "pattern", "path": rel, "mime": "video/mp4", "meta": {"duration": 12.0}}],
                      "scene": {"version": 1, "scenes": []}, "narration": ["a"], "source": "llm", "engine": "revideo", "duration": 12.0,
                      "transcript": {"segments": [{"id": 0, "start": 0.35, "end": 1.0, "text": "a", "words": [{"w": "a", "start": 0.35, "end": 1.0}]}]},
                      "warnings": ["Remotion सिर्फ़ owner के लिए"]}
            with db.tx() as cn:
                db.update(cn, "jobs", job["id"], {"status": "done", "finished_at": db.now()})
                service.after_job(cn, db.get("jobs", job["id"]), result)
            p = db.get("projects", out["project_id"])
            assert p["status"] == "review_output" and "मंज़ूरी" in p["status_note"] and "⚠" in p["status_note"], p["status_note"]
            assert p["meta"]["pattern_run"]["stage"] == "ready" and p["meta"]["pattern_run"]["engine"] == "revideo"
            assert p["transcript"]["segments"][0]["words"][0]["w"] == "a"
            assets = db.rows(db.conn().execute("SELECT kind, label FROM assets WHERE project_id = ?", (p["id"],)))
            assert {"kind": "render", "label": "pattern"} in [{"kind": a["kind"], "label": a["label"]} for a in assets]
            r = c.post(f"/api/projects/{p['id']}/approve", headers=h)
            assert r.status_code == 200 and db.get("projects", p["id"])["status"] == "approved", r.text

            # a failed run: the project says so (it never hangs in "rendering")
            r = c.post("/api/patterns/pat_tips/run", json={"topic": "दूसरी"}, headers=h).json()
            with db.tx() as cn:
                service.fail_job(cn, db.get("jobs", r["job_id"]), "RuntimeError: boom")
            assert db.get("projects", r["project_id"])["status"] == "failed"
    finally:
        sys.modules.pop("vividora.engine.patterns", None)
    print("PASS API: POST /patterns/{id}/run → job id (pattern_video, heavy tier); done → render asset + review_output → approve")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("ALL PASS")
