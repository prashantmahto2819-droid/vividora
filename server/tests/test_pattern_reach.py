"""Reach loop (Phase 10): hook variants in the pattern pipeline (prompt / parse with a fake LLM, heuristic fallback,
re-render with a picked hook without a new AI call), per-platform metadata, pattern_stats (sync of published pattern
videos, YouTube Analytics pulls at 24 h / 72 h / 7 d with a fake client, manual Instagram numbers), scoring /
ranking / prompt hint, and the API (leaderboard, per pattern, hook pick at approval) with workspace isolation.

    python3 -m pytest -q tests/test_pattern_reach.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-reach-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"),
                   "ADMIN_PASSWORD": "test-pass-123", "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789",
                   "WEB_DIST": str(Path(TMP) / "nope"), "SAAS_MODE": "1", "SIGNUP_OPEN": "1", "INVITE_ONLY": "0",
                   "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij"})
os.environ.pop("OPERATOR_WORKSPACE", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vividora.engine import pattern_pipeline as pp  # noqa: E402
from vividora.engine import patterns as P  # noqa: E402
from vividora.engine import scenejson, tts  # noqa: E402

PATTERN = {"id": "pat_tips", "name": "3 Tips Reel", "description": "hook, बातें, follow", "category": "other",
           "engine": "revideo", "size": "9:16", "target_seconds": 20, "language": "hi", "hook_variants": 3,
           "voice": {"preset": "", "speed": 1.0},
           "structure": [{"role": "hook", "scene_type": "title_card", "max_words": 10, "duration_hint": 2.5},
                         {"role": "point", "scene_type": "kinetic_text", "max_words": 18, "duration_hint": 5},
                         {"role": "cta", "scene_type": "cta", "max_words": 10, "duration_hint": 3}],
           "style": {"caption_style": "hormozi", "highlight_color": "#00FF88", "font": "Mukta", "transitions": "fade", "callout_style": "box"},
           "music": {"mood": "", "ducking": True}, "brand_kit": None, "prompt_hints": ""}

GOOD = {"version": 1, "video": {"size": "9:16"}, "scenes": [
    {"type": "title_card", "text": "सुबह की 3 आदतें", "sub": "पूरा देखें", "say": "सुबह की तीन आदतें जो सब बदल दें"},
    {"type": "kinetic_text", "text": "पानी पिएँ", "say": "उठते ही दो गिलास पानी पिएँ"},
    {"type": "cta", "text": "Follow करें", "button": "Follow", "say": "ऐसी और बातों के लिए follow करें"}]}

VARIANTS = {"variants": [
    {"style": "question", "text": "क्या आप सुबह गलत शुरू करते हैं?", "say": "क्या आप भी सुबह गलत शुरू करते हैं?"},
    {"style": "curiosity", "text": "सुबह की 3 आदतें", "say": "दोहराया हुआ hook"},                       # same as original → skipped
    {"style": "story", "text": "बहुत लंबा", "say": " ".join(["शब्द"] * 30)},                            # too many words → skipped
    {"style": "pain_point", "text": "यह गलती सुबह मत करना", "sub": "नंबर 2 सबसे ज़रूरी", "say": "सुबह की यह गलती मत करना"}]}


class Asker:
    def __init__(self, *answers):
        self.answers, self.prompts = list(answers), []

    def __call__(self, prompt, *, system="", max_tokens=0):
        self.prompts.append(prompt)
        return self.answers.pop(0) if self.answers else None


def fake_track(payload, work, on_progress=None):
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    t, segs = 0.3, []
    for s in payload["segments"]:
        heard = tts.plain_text(s["text"])
        end = t + 0.4 * len(heard.split())
        segs.append({"text": s["text"], "start": round(t, 3), "end": round(end, 3), "words": tts.word_times(heard, t, end)})
        t = end + s.get("pause", 0.3)
    p = work / "voice.m4a"
    p.write_bytes(b"fake")
    fake_track.payload = payload
    return {"path": p, "duration": round(segs[-1]["end"] + 0.5, 3), "segments": segs}


def fake_render(doc, out, *, user, engine, on_progress=None, fallback=None):
    norm, warns = scenejson.prepare(doc)
    Path(out).write_bytes(b"mp4")
    fake_render.doc = doc
    return {"engine": engine, "path": str(out), "warnings": warns, "fell_back": False, "duration": norm["video"]["duration"]}


def _produce(payload, ask):
    return pp.produce({"pattern": PATTERN, "topic": "सुबह की आदतें", "user": {"id": "u", "role": "admin"}, **payload},
                      Path(TMP) / "work" / str(len(ask.prompts)), ask=ask, build_track=fake_track,
                      align_fn=lambda tr, a, l: (tr, 0), render_fn=fake_render)


# ---------------------------------------------------------------- patterns: optional hook_variants
def test_pattern_hook_variants_field() -> None:
    base = {k: v for k, v in PATTERN.items() if k not in ("id", "hook_variants")}
    assert P.normalize(base)["hook_variants"] == 1 and P.validate_pattern(base)[0]
    assert P.normalize({**base, "hook_variants": "2"})["hook_variants"] == 2 and P.validate_pattern({**base, "hook_variants": "2"})[0]
    for bad in (0, 4, "x", 1.5, True):
        ok, errs = P.validate_pattern({**base, "hook_variants": bad})
        assert not ok and any(e.startswith("hook_variants") for e in errs), (bad, errs)
    assert P.options()["hook_variants"] == [1, 2, 3]


# ---------------------------------------------------------------- hook variants: prompt + parse
def test_classify_hook() -> None:
    assert pp.classify_hook("क्या आप जानते हैं?") == "question"
    assert pp.classify_hook("5 तरीके अमीर बनने के") == "number"
    assert pp.classify_hook("यह गलती मत करना") == "pain_point"
    assert pp.classify_hook("इसका राज़ कोई नहीं बताता") == "curiosity"
    assert pp.classify_hook("एक बार एक लड़का था") == "story"
    assert pp.classify_hook("मेहनत ही सब कुछ है") == "bold_claim"
    assert pp.hook_count(PATTERN) == 3 and pp.hook_count({}) == 1 and pp.hook_count(PATTERN, "9") == 3 and pp.hook_count({}, "2") == 2


def test_hook_prompt_and_parse() -> None:
    doc, nar = pp.split_say(GOOD)
    system, prompt = pp.hook_prompt(PATTERN, "सुबह की आदतें", doc["scenes"][0], nar[0], 2, hint="Hooks of type 'question' worked best")
    assert "JSON" in system and "Write 2 DIFFERENT" in prompt and "at most 10 spoken words" in prompt
    assert "question" in prompt and "worked best" in prompt and "सुबह की 3 आदतें" in prompt
    got = pp.parse_hook_variants(VARIANTS, PATTERN, doc, nar, 2)
    assert [v["style"] for v in got] == ["question", "pain_point"] and [v["id"] for v in got] == [1, 2]
    assert got[1]["scene"]["type"] == "title_card" and got[1]["scene"]["sub"] == "नंबर 2 सबसे ज़रूरी"
    assert "sub" not in got[0]["scene"]                            # the original sub belongs to the original text
    assert pp.parse_hook_variants("not json", PATTERN, doc, nar, 2) == []
    ask = Asker(VARIANTS)
    vs = pp.make_hook_variants(PATTERN, "सुबह की आदतें", doc, nar, 3, ask=ask)
    assert len(vs) == 3 and vs[0]["source"] == "original" and vs[0]["id"] == 0 and vs[1]["source"] == "llm" and len(ask.prompts) == 1
    # the AI gives nothing → rule-made hooks fill up (different styles than the original)
    vs = pp.make_hook_variants(PATTERN, "सुबह की आदतें", doc, nar, 3, ask=Asker(None))
    assert len(vs) == 3 and all(v["source"] == "heuristic" for v in vs[1:]) and len({v["style"] for v in vs}) == 3
    assert pp.make_hook_variants(PATTERN, "x", doc, nar, 1, ask=Asker(VARIANTS)) == []
    d2, n2 = pp.apply_hook(doc, nar, vs[1])
    assert d2["scenes"][0]["text"] == vs[1]["scene"]["text"] and n2[0] == vs[1]["say"] and n2[1:] == nar[1:]
    assert doc["scenes"][0]["text"] == "सुबह की 3 आदतें"              # original untouched


def test_produce_with_variants_then_rerender_picked_hook() -> None:
    ask = Asker(GOOD, VARIANTS)
    r = _produce({"reach_hint": "Hooks of type 'question' worked best on this channel"}, ask)
    assert len(ask.prompts) == 2 and "worked best" in ask.prompts[0]          # the hint reaches the scene prompt
    assert r["hook_variant"] == 0 and len(r["hook_variants"]) == 3 and r["base"]["doc"]["scenes"][0]["text"] == "सुबह की 3 आदतें"
    assert fake_render.doc["scenes"][0]["text"] == "सुबह की 3 आदतें"
    # creator picks variant 2 at approval: no AI call, the voice starts with the new hook
    pick = r["hook_variants"][2]
    doc, nar = pp.apply_hook(r["base"]["doc"], r["base"]["narration"], pick)
    ask2 = Asker()
    r2 = _produce({"scene_override": {"doc": doc, "narration": nar, "source": "llm"}, "hook_variants": r["hook_variants"],
                   "hook_variant": 2}, ask2)
    assert ask2.prompts == [] and r2["hook_variant"] == 2 and len(r2["hook_variants"]) == 3
    assert fake_render.doc["scenes"][0]["text"] == pick["scene"]["text"]
    assert fake_track.payload["segments"][0]["text"] == pick["say"]
    # hook_variants = 1 → nothing extra is asked
    ask3 = Asker(GOOD)
    r3 = pp.produce({"pattern": {**PATTERN, "hook_variants": 1}, "topic": "x", "user": {"id": "u", "role": "admin"}}, Path(TMP) / "w3",
                    ask=ask3, build_track=fake_track, align_fn=lambda tr, a, l: (tr, 0), render_fn=fake_render)
    assert len(ask3.prompts) == 1 and r3["hook_variants"] == []


# ---------------------------------------------------------------- per-platform metadata
def test_platform_metadata() -> None:
    project = {"id": "p1", "title": "सुबह की 3 आदतें", "language": "hi", "channel_id": None, "meta": {"duration": 24},
               "transcript": {"segments": [{"start": 0, "end": 3, "text": "सुबह की तीन आदतें जो सब बदल दें।"},
                                           {"start": 3, "end": 6, "text": "उठते ही दो गिलास पानी पिएँ। फिर दस मिनट टहलें।"}]}}
    md = pp.platform_metadata(project, {"size": "9:16"}, hook="क्या आप सुबह गलत शुरू करते हैं?")
    assert set(md) == {"yt-short", "ig-reel", "fb-reel"}
    for preset, m in md.items():
        assert m["title"] and len(m["title"]) <= 100 and m["description"]
        assert len(m["hashtags"]) <= {"yt-short": 3, "ig-reel": 5, "fb-reel": 5}[preset]
        assert len([t for t in m["description"].split() if t.startswith("#")]) <= {"yt-short": 3, "ig-reel": 5, "fb-reel": 5}[preset]
    assert md["yt-short"]["platform"] == "youtube" and md["ig-reel"]["platform"] == "instagram"
    assert set(pp.platform_metadata(project, {"size": "16:9"})) == {"yt-long", "fb-reel"}


# ---------------------------------------------------------------- stats + scoring + API (one DB)
class FakeAnalytics:
    """Stands in for pattern_stats.Client: YouTube Analytics numbers per video id, IG numbers per media id."""

    def __init__(self, yt: dict, social: dict | None = None):
        self.yt, self.social_nums, self.calls = yt, social or {}, []

    def yt_token(self, connection):
        if connection["secrets"].get("broken"):
            raise RuntimeError("token expired")
        return "tok-" + connection["id"]

    def yt_video(self, token, video_id, start, end):
        self.calls.append(video_id)
        m = self.yt[video_id]
        dur = 30.0
        return {"metrics": {"views": m["views"], "averageViewDuration": m["avp"] * dur / 100, "averageViewPercentage": m["avp"],
                            "subscribersGained": m.get("subs", 0), "impressions": m["views"] * 10,
                            "impressionClickThroughRate": m.get("ctr")},
                "retention": [[0.0, 1.0, None], [0.1, m["f3"] / 100, None], [0.5, 0.4, None], [1.0, 0.1, None]], "unavailable": []}

    def social(self, platform, video_id, connection):
        return self.social_nums.get(video_id)


def _setup():
    from starlette.testclient import TestClient

    from vividora import db
    from vividora.app import create_app
    c = TestClient(create_app())
    c.__enter__()
    tok = c.post("/api/auth/login", json={"email": "admin@vividora.local", "password": "test-pass-123"}).json()["token"]
    h = {"authorization": f"Bearer {tok}"}
    s = c.post("/api/auth/signup", json={"email": "other@example.com", "password": "another-pass-123", "name": "Other", "workspace": "Other Co"})
    assert s.status_code in (200, 201), s.text
    h2 = {"authorization": f"Bearer {s.json()['token']}"}
    me = c.get("/api/auth/me", headers=h).json()["user"]
    ws = db.get("users", me["id"])["workspace_id"]
    c.cookies.clear()                       # only the bearer headers below say who is asking
    ch = db.row(db.conn().execute("SELECT * FROM channels WHERE workspace_id = ?", (ws,)).fetchone())
    return c, h, h2, ws, ch["id"]


def _video(ws, ch, conn_id, *, pattern_id, style, vid, hours_ago, platform="youtube", variants=True, status="done"):
    from vividora import db
    now = db.now()
    pid = db.new_id()
    pub_at = (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).isoformat(timespec="seconds")
    hv = [{"id": 0, "style": style, "scene": {"type": "title_card", "text": "x"}, "say": "x", "source": "original"},
          {"id": 1, "style": "story", "scene": {"type": "title_card", "text": "y"}, "say": "y", "source": "llm"}] if variants else []
    with db.tx() as c:
        db.insert(c, "projects", {"id": pid, "workspace_id": ws, "title": f"video {vid}", "kind": "pattern", "language": "hi",
                                  "status": "published", "channel_id": ch, "meta": {"duration": 30, "pattern_run": {
                                      "pattern_id": pattern_id, "hook_variants": hv, "hook_variant": 0,
                                      "scene": {"scenes": [{"type": "title_card", "text": "क्या?"}]}}},
                                  "settings": {}, "created_at": now, "updated_at": now})
        aid = db.new_id()
        db.insert(c, "assets", {"id": aid, "project_id": pid, "kind": "render", "label": "pattern", "path": "x.mp4",
                                "meta": {"duration": 30, "pattern_id": pattern_id, "hook_variant": 0}, "created_at": now})
        db.insert(c, "publications", {"id": db.new_id(), "workspace_id": ws, "project_id": pid, "asset_id": aid,
                                      "connection_id": conn_id, "platform": platform, "status": status, "payload": {},
                                      "remote_id": vid, "created_at": now, "finished_at": pub_at})
    return pid


def test_stats_scoring_and_api() -> None:
    from vividora import db, queue
    from vividora.engine import pattern_stats as PS
    c, h, h2, ws, ch = _setup()
    try:
        now = db.now()
        with db.tx() as cn:
            for cid, sec in (("yt1", {"refresh_token": "r"}), ("ig1", {"page_token": "pt"})):
                db.insert(cn, "connections", {"id": cid, "workspace_id": ws, "platform": "youtube" if cid == "yt1" else "instagram",
                                              "name": cid, "secrets": sec, "meta": {}, "created_at": now, "updated_at": now})
        # pattern A with question hooks does well, pattern B with bold claims does worse
        yt = {"a1": {"views": 9000, "avp": 70, "f3": 85, "ctr": 8.0, "subs": 30}, "a2": {"views": 7000, "avp": 65, "f3": 80, "ctr": 7.0},
              "b1": {"views": 1500, "avp": 35, "f3": 50, "ctr": 3.0}, "b2": {"views": 1200, "avp": 30, "f3": 45, "ctr": 0.025},
              "young": {"views": 10, "avp": 50, "f3": 60}}
        _video(ws, ch, "yt1", pattern_id="pat_a", style="question", vid="a1", hours_ago=200)
        _video(ws, ch, "yt1", pattern_id="pat_a", style="question", vid="a2", hours_ago=80)
        _video(ws, ch, "yt1", pattern_id="pat_b", style="bold_claim", vid="b1", hours_ago=200)
        _video(ws, ch, "yt1", pattern_id="pat_b", style="bold_claim", vid="b2", hours_ago=30)
        _video(ws, ch, "yt1", pattern_id="pat_b", style="bold_claim", vid="young", hours_ago=5)           # nothing due yet
        _video(ws, ch, "yt1", pattern_id="pat_b", style="bold_claim", vid="dry-run", hours_ago=200)       # never tracked
        _video(ws, ch, "yt1", pattern_id="pat_b", style="bold_claim", vid="failed", hours_ago=200, status="failed")
        _video(ws, ch, "ig1", pattern_id="pat_a", style="question", vid="ig_m1", hours_ago=100, platform="instagram")
        fake = FakeAnalytics(yt, {"ig_m1": {"views": 4000, "likes": 200, "shares": 40, "saves": 30, "avg_watch_ms": 12000}})

        r = PS.pull(ws, client=fake)
        assert r["tracked_new"] == 6 and r["updated"] == 5 and not r["errors"], r          # young: skipped until 24 h
        assert "young" not in fake.calls and "dry-run" not in fake.calls
        rows = {x["video_id"]: x for x in db.rows(db.conn().execute("SELECT * FROM pattern_stats WHERE workspace_id = ?", (ws,)))}
        assert set(rows) == {"a1", "a2", "b1", "b2", "young", "ig_m1"}
        a1 = rows["a1"]["metrics"]
        assert a1["7d"]["views"] == 9000 and a1["24h"]["missed"] and a1["72h"]["missed"] and a1["latest"]["views"] == 9000
        assert a1["7d"]["avg_view_pct"] == 70 and a1["7d"]["ctr"] == 8.0 and a1["7d"]["subs_gained"] == 30
        assert abs(a1["7d"]["first3s_retention"] - 85.0) < 0.1                               # 3 s of 30 s = 10 % on the curve
        assert rows["b2"]["metrics"]["24h"]["ctr"] == 2.5                                    # ratio → %
        assert "72h" in rows["a2"]["metrics"] and "7d" not in rows["a2"]["metrics"]
        assert rows["ig_m1"]["metrics"]["72h"]["avg_view_duration"] == 12.0
        assert rows["a1"]["hook_style"] == "question" and rows["a1"]["pattern_id"] == "pat_a" and rows["a1"]["channel_id"] == ch
        # second pull right away: nothing new due, "latest" is fresh → no calls
        fake.calls.clear()
        r = PS.pull(ws, client=fake)
        assert r["updated"] == 0 and fake.calls == [] and r["tracked_new"] == 0
        # later: young reaches 24 h
        r = PS.pull(ws, client=fake, now=datetime.now(timezone.utc) + timedelta(hours=20))
        assert "young" in fake.calls and "24h" in db.get("pattern_stats", rows["young"]["id"])["metrics"]
        # a broken token is an error for that connection only
        with db.tx() as cn:
            db.update(cn, "connections", "yt1", {"secrets": {"broken": True}})
        r = PS.pull(ws, client=fake, force=True)
        assert r["errors"] and all("token expired" in e for e in r["errors"])
        assert db.get("pattern_stats", rows["a1"]["id"])["metrics"]["7d"]["views"] == 9000      # last good numbers kept

        # scoring / ranking / hint
        ranked = PS.rank_patterns(ws, ch)
        assert [x["pattern_id"] for x in ranked] == ["pat_a", "pat_b"] and ranked[0]["score"] > 1 > ranked[1]["score"]
        assert ranked[0]["best_hook"] == "question" and ranked[0]["n"] == 3 and ranked[1]["n"] == 3
        hooks = PS.rank_hooks(ws, ch)
        assert hooks[0]["style"] == "question" and hooks[-1]["style"] == "bold_claim"
        hint = PS.prompt_hint(ws, ch, "pat_b")
        assert "'question' worked best" in hint and "3 seconds" in hint, hint
        assert PS.prompt_hint(ws, "no-such-channel") == ""
        scored = PS.score_rows([dict(x) for x in db.rows(db.conn().execute("SELECT * FROM pattern_stats WHERE workspace_id = ?", (ws,)))])
        assert all(set(s["parts"]) <= {"retention", "ctr", "views"} for s in scored)
        ig = next(s for s in scored if s["platform"] == "instagram")
        assert "ctr" not in ig["parts"] and ig["score"] == 1.0                        # alone on its platform = the average

        # API
        assert c.get("/api/pattern-stats").status_code == 401
        d = c.get(f"/api/pattern-stats?channel={ch}", headers=h).json()
        assert [x["pattern_id"] for x in d["leaderboard"]] == ["pat_a", "pat_b"] and d["hooks"][0]["style"] == "question"
        assert len(d["videos"]) == 6 and d["channels"][0]["best"]["pattern_id"] == "pat_a"
        one = c.get("/api/pattern-stats/patterns/pat_b", headers=h).json()
        assert one["rank"] == 2 and one["of"] == 2 and one["summary"]["n"] == 3 and "worked best" in one["hint"]
        assert c.get("/api/pattern-stats/channels", headers=h).json()["channels"][0]["tracked"] == 6
        # manual Instagram numbers for a video posted by hand
        pid = _video(ws, ch, "yt1", pattern_id="pat_a", style="question", vid="zz", hours_ago=1, status="queued")
        t = c.post("/api/pattern-stats/track", json={"project_id": pid, "platform": "instagram", "video_id": "manual1"}, headers=h)
        assert t.status_code == 201, t.text
        row_id = t.json()["id"]
        assert c.post(f"/api/pattern-stats/rows/{row_id}/numbers", json={"views": -1}, headers=h).status_code == 422
        assert c.post(f"/api/pattern-stats/rows/{row_id}/numbers", json={"views": "x"}, headers=h).status_code == 422
        n = c.post(f"/api/pattern-stats/rows/{row_id}/numbers", json={"checkpoint": "72h", "views": 3000, "avg_view_pct": 55}, headers=h)
        assert n.status_code == 200 and n.json()["numbers"]["views"] == 3000 and n.json()["numbers"]["checkpoint"] == "72h"
        assert c.post("/api/pattern-stats/track", json={"project_id": pid, "platform": "tiktok"}, headers=h).status_code == 422

        # workspace isolation
        d2 = c.get("/api/pattern-stats", headers=h2).json()
        assert d2["leaderboard"] == [] and d2["videos"] == [] and d2["hint"] == ""
        assert c.get(f"/api/pattern-stats?channel={ch}", headers=h2).status_code == 404
        assert c.post(f"/api/pattern-stats/rows/{row_id}/numbers", json={"views": 1}, headers=h2).status_code == 404
        assert c.post("/api/pattern-stats/track", json={"project_id": pid, "platform": "instagram"}, headers=h2).status_code == 404
        assert c.get(f"/api/pattern-reach/projects/{pid}", headers=h2).status_code == 404
        assert c.post(f"/api/pattern-stats/refresh", headers=h2).json()["updated"] == 0
        assert PS.rank_patterns(d2.get("channel") or "other-ws") == []

        # hook pick at approval → re-render job with scene_override
        base = pp.split_say(GOOD)
        vs = pp.make_hook_variants(PATTERN, "सुबह", base[0], base[1], 3, ask=Asker(VARIANTS))
        with db.tx() as cn:
            p = db.get("projects", pid)
            db.update(cn, "projects", pid, {"status": "review_output", "meta": {**p["meta"], "pattern_run": {
                **p["meta"]["pattern_run"], "hook_variants": vs, "hook_variant": 0,
                "base": {"doc": base[0], "narration": base[1], "source": "llm"}}}})
            queue.enqueue(cn, pid, "pattern_video", {"pattern": PATTERN, "topic": "सुबह", "engine": "revideo"})
        rv = c.get("/api/pattern-reach/review", headers=h).json()["projects"]
        assert [x["project_id"] for x in rv] == [pid] and len(rv[0]["variants"]) == 3
        assert c.get("/api/pattern-reach/review", headers=h2).json()["projects"] == []
        assert c.post(f"/api/pattern-reach/projects/{pid}/hook", json={"variant": 9}, headers=h).status_code == 404
        assert c.post(f"/api/pattern-reach/projects/{pid}/hook", json={"variant": 1}, headers=h2).status_code == 404
        same = c.post(f"/api/pattern-reach/projects/{pid}/hook", json={"variant": 0}, headers=h)
        assert same.status_code == 200 and same.json()["changed"] is False
        r = c.post(f"/api/pattern-reach/projects/{pid}/hook", json={"variant": 1}, headers=h)
        assert r.status_code == 202, r.text
        job = db.get("jobs", r.json()["job_id"])
        pl = job["payload"]
        assert job["kind"] == "pattern_video" and pl["hook_variant"] == 1 and pl["topic"] == "सुबह"
        assert pl["scene_override"]["doc"]["scenes"][0]["text"] == vs[1]["scene"]["text"] and pl["scene_override"]["narration"][0] == vs[1]["say"]
        p = db.get("projects", pid)
        assert p["status"] == "rendering" and p["meta"]["pattern_run"]["rerender"]["variant"] == 1
        assert c.post(f"/api/pattern-reach/projects/{pid}/hook", json={"variant": 2}, headers=h).status_code == 409   # already rendering

        # the worker finished the re-render → on_done keeps the variants, marks the picked one, writes platform metadata
        from vividora.api import pattern_run_api
        with db.tx() as cn:
            pattern_run_api.on_done(cn, job, {"files": [], "scene": {"version": 1, "video": {"size": "1080x1920"}, "scenes": []},
                                              "narration": [vs[1]["say"]], "source": "llm", "engine": "revideo", "duration": 12,
                                              "base": {"doc": base[0], "narration": base[1]}, "hook_variants": vs, "hook_variant": 1,
                                              "transcript": {"segments": [{"id": 0, "start": 0, "end": 2, "text": vs[1]["say"], "words": []}]},
                                              "warnings": []})
        pr = c.get(f"/api/pattern-reach/projects/{pid}", headers=h).json()
        assert pr["status"] == "review_output" and pr["hook_variant"] == 1 and pr["rerender"] is None
        assert set(pr["platform_meta"]) == {"yt-short", "ig-reel", "fb-reel"} and pr["platform_meta"]["ig-reel"]["title"]
    finally:
        c.__exit__(None, None, None)


def test_run_payload_gets_reach_hint() -> None:
    from vividora.api import pattern_run_api
    p = {"workspace_id": "nobody", "channel_id": None}
    assert pattern_run_api._reach_hint(p, {"id": "pat_a"}) == ""


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("ALL PASS")
