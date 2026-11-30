"""Content calendar (engine/pattern_calendar.py + api/pattern_calendar_api.py): cadence math in IST, topic paste,
the tick starts due runs (fake start_run) once per slot, limits skip with a reason, nothing is published before approval,
approval → publish jobs per platform (fake publish) with captions + slot times, publications done → published,
API CRUD + workspace isolation, and one real run through pattern_run_api.start_run (queue job pattern_video).

    python3 -m pytest -q tests/test_pattern_calendar.py     (or: python3 tests/test_pattern_calendar.py)
"""
from __future__ import annotations

import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-calendar-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"), "ADMIN_PASSWORD": "test-pass-123",
                   "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789", "WEB_DIST": str(Path(TMP) / "nope"),
                   "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij", "LLM_CACHE": "0",
                   "SAAS_MODE": "1", "SIGNUP_OPEN": "1", "INVITE_ONLY": "0"})
os.environ.pop("OPERATOR_WORKSPACE", None)
for k in ("SPEND_CAP_USD", "CALENDAR_ENABLED", "CALENDAR_MAX_OPEN_PER_USER", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "IOCP_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vividora.engine import pattern_calendar as PC  # noqa: E402

UTC = timezone.utc
_APP: dict = {}


def app():
    """One app + logged-in clients for the whole file (admin of the first workspace, and a second workspace)."""
    if _APP:
        return _APP
    from starlette.testclient import TestClient

    from vividora import db
    from vividora.app import create_app
    cm = TestClient(create_app())
    c = cm.__enter__()
    tok = c.post("/api/auth/login", json={"email": "admin@vividora.local", "password": "test-pass-123"}).json()["token"]
    s = c.post("/api/auth/signup", json={"email": "other@example.com", "password": "another-pass-123", "name": "Other", "workspace": "Other Co"})
    assert s.status_code in (200, 201), s.text
    h, h2 = {"authorization": f"Bearer {tok}"}, {"authorization": f"Bearer {s.json()['token']}"}
    u1 = db.get("users", c.get("/api/auth/me", headers=h).json()["user"]["id"])
    c.cookies.clear()
    ch = db.row(db.conn().execute("SELECT * FROM channels WHERE workspace_id = ? ORDER BY created_at LIMIT 1", (u1["workspace_id"],)).fetchone())
    _APP.update(cm=cm, c=c, h=h, h2=h2, u1=u1, ch=ch)
    import atexit
    atexit.register(lambda: _APP.pop("cm", None) and cm.__exit__(None, None, None))
    return _APP


class FakeStart:
    """pattern_run_api.start_run stand-in: makes a real project row (status rendering) like the real one."""

    def __init__(self):
        self.calls = []

    def __call__(self, user, pattern_id, topic, **kw):
        from vividora import db
        self.calls.append({"user": user["id"], "pattern_id": pattern_id, "topic": topic, **kw})
        pid = db.new_id()
        with db.tx() as c:
            db.insert(c, "projects", {"id": pid, "workspace_id": user["workspace_id"], "created_by": user["id"], "title": topic[:200],
                                      "kind": "pattern", "language": "hi", "status": "rendering", "status_note": "", "meta": kw.get("meta") or {},
                                      "settings": {}, "channel_id": kw.get("channel_id"), "created_at": db.now(), "updated_at": db.now()})
        return {"job_id": "job-" + pid[:6], "project_id": pid, "engine": "revideo", "warnings": []}


def _series(u, **kw):
    data = {"pattern_id": "news_reel", "channel_id": app()["ch"]["id"], "cadence": {"days": PC.DAYS, "times": ["10:00"], "timezone": "Asia/Kolkata"},
            "per_run": 1, "max_per_day": 5, "max_open": 10, **kw}
    return PC.create_series(u, data)


def _set_last(s, t):
    from vividora import db
    with db.tx() as c:
        c.execute("UPDATE pattern_series SET last_slot = ? WHERE id = ?", (PC.iso(t), s["id"]))


def _status(pid, st):
    from vividora import db
    with db.tx() as c:
        db.update(c, "projects", pid, {"status": st, "updated_at": db.now(), **({"approved_at": db.now()} if st == "approved" else {})})


# ---------------------------------------------------------------- cadence math
def test_cadence_ist() -> None:
    cad = PC.normalize_cadence({"days": ["Mon", "wed"], "times": ["19:30", "9:05", "bad", "25:00"], "timezone": "Asia/Kolkata"})
    assert cad == {"days": ["mon", "wed"], "times": ["09:05", "19:30"], "timezone": "Asia/Kolkata"}, cad
    # Monday 2026-11-30 (IST) → 09:05 IST = 03:35 UTC, 19:30 IST = 14:00 UTC
    mon = datetime(2026, 11, 29, 18, 30, tzinfo=UTC)          # = Mon 00:00 IST
    got = PC.slots_between(cad, mon, mon + timedelta(days=1))
    assert got == [datetime(2026, 11, 30, 3, 35, tzinfo=UTC), datetime(2026, 11, 30, 14, 0, tzinfo=UTC)], got
    # after Monday 19:30 IST the next slot is Wednesday 09:05 IST (Tuesday is not a posting day)
    nxt = PC.next_slots(cad, datetime(2026, 11, 30, 14, 0, tzinfo=UTC), 3)
    assert nxt[0] == datetime(2026, 12, 2, 3, 35, tzinfo=UTC) and nxt[2] == datetime(2026, 12, 7, 3, 35, tzinfo=UTC), nxt
    # 00:30 IST belongs to the IST day, not the UTC one
    late = PC.normalize_cadence({"kind": "daily", "times": ["00:30"]})
    s = PC.slots_between(late, datetime(2026, 11, 30, 0, 0, tzinfo=UTC), datetime(2026, 12, 1, 0, 0, tzinfo=UTC))
    assert s == [datetime(2026, 11, 30, 19, 0, tzinfo=UTC)] and PC.local_day(s[0], "Asia/Kolkata") == "2026-12-01"
    assert late["days"] == PC.DAYS
    for bad in ({"times": []}, {"times": ["10:00"], "timezone": "Mars/Base"}, {"times": [f"{h:02d}:00" for h in range(10)]}):
        try:
            PC.normalize_cadence(bad)
            raise AssertionError(bad)
        except PC.CalendarError:
            pass
    print("PASS cadence: weekdays + times in IST → UTC slots, next slots skip off days, IST day boundary, bad input refused")


def test_parse_paste() -> None:
    got = PC.parse_paste("1. सुबह की आदतें\n\n2) पानी कब पिएँ\t2 गिलास, खाली पेट\n- सुबह की आदतें\n• Exam tips  ")
    assert [g["topic"] for g in got] == ["सुबह की आदतें", "पानी कब पिएँ", "Exam tips"], got
    assert got[1]["notes"] == "2 गिलास, खाली पेट"
    csvd = PC.parse_paste('topic,notes\n"Budget 2027, क्या बदला",सिर्फ़ पक्के आँकड़े\nRBI rate,repo 6%')
    assert csvd == [{"topic": "Budget 2027, क्या बदला", "notes": "सिर्फ़ पक्के आँकड़े"}, {"topic": "RBI rate", "notes": "repo 6%"}], csvd
    assert PC.parse_paste("") == []
    print("PASS paste: one per line, numbering / bullets / duplicates dropped, TAB notes, CSV with header")


# ---------------------------------------------------------------- tick
def test_tick_starts_due_runs_once() -> None:
    a = app()
    fake = PC.START = FakeStart()
    try:
        s = _series(a["u1"], per_run=3, max_per_day=2, notes="हमेशा स्रोत बताएँ")
        PC.add_topics(a["u1"]["workspace_id"], s["id"], PC.parse_paste("पहला\tतथ्य 1\nदूसरा\nतीसरा"))
        slot = PC.next_slots(s["cadence"], datetime.now(UTC), 1)[0]
        _set_last(s, slot - timedelta(minutes=5))
        assert PC.tick(slot - timedelta(minutes=1))["ran"] == []                 # not yet
        out = PC.tick(slot + timedelta(minutes=1))
        assert len(out["ran"]) == 2 and len(fake.calls) == 2, out              # per_run 3, but max 2 per day
        assert fake.calls[0]["topic"] == "पहला" and fake.calls[0]["notes"] == "तथ्य 1\nहमेशा स्रोत बताएँ"
        assert fake.calls[0]["pattern_id"] == "news_reel" and fake.calls[0]["channel_id"] == a["ch"]["id"]
        assert fake.calls[0]["meta"]["calendar"]["series_id"] == s["id"]
        assert any("आज की सीमा" in x["reason"] for x in out["skipped"]), out
        assert PC.tick(slot + timedelta(minutes=2))["ran"] == []                 # the same slot never runs twice
        q = PC.topics_of(s["id"])
        assert [t["status"] for t in q] == ["producing", "producing", "queued"] and all(t["project_id"] for t in q[:2])
        log = PC.get_series(a["u1"]["workspace_id"], s["id"])["log"]
        assert log[0]["kind"] == "skip" and "आज की सीमा" in log[0]["text"], log[:2]
        # a slot missed for hours (server off) is not run late
        _set_last(s, slot + timedelta(days=1) - timedelta(minutes=5))
        assert PC.tick(slot + timedelta(days=1, hours=5))["ran"] == []
        assert PC.get_series(a["u1"]["workspace_id"], s["id"])["log"][0]["kind"] == "missed"
        # switched off → nothing
        PC.update_series(a["u1"], s["id"], {"active": False})
        _set_last(s, slot + timedelta(days=2) - timedelta(minutes=5))
        assert PC.tick(slot + timedelta(days=2, minutes=1))["ran"] == []
        PC.delete_series(a["u1"]["workspace_id"], s["id"])
    finally:
        PC.START = None
    print("PASS tick: due slot → start_run for the next topics (notes + channel + calendar meta), per-day cap, once per slot, missed / off skipped")


def test_limits_skip_with_reason() -> None:
    a = app()
    fake = PC.START = FakeStart()
    try:
        s = _series(a["u1"])
        PC.add_topics(a["u1"]["workspace_id"], s["id"], [{"topic": "A"}, {"topic": "B"}])
        now = datetime.now(UTC)
        os.environ["SPEND_CAP_USD"] = "0"                                           # paid services off → guard
        r = PC.run_slot(s, now)
        assert not r["started"] and "खर्च-सीमा" in r["skipped"], r
        os.environ.pop("SPEND_CAP_USD")
        s2 = PC.update_series(a["u1"], s["id"], {"spend": {"max_usd_month": 0.5}})
        assert PC.run_slot(s2, now)["started"]                                     # nothing spent yet
        from vividora import db, spend
        pid = PC.topics_of(s["id"], ("producing",))[0]["project_id"]
        with db.tx() as c:
            c.execute("INSERT INTO spend_log (id, ts, period, service, what, units, unit, usd, workspace_id, project_id, worker) "
                      "VALUES (?,?,?,?,?,?,?,?,?,?,?)", (db.new_id(), db.now(), spend.period(), "fal_tts", "x", 1, "call", 0.75, None, pid, None))
        r = PC.run_slot(s2, now)
        assert not r["started"] and "इस series का महीने का खर्च $0.75" in r["skipped"], r
        s3 = PC.update_series(a["u1"], s["id"], {"spend": {"max_usd_month": None}, "max_open": 1})
        r = PC.run_slot(s3, now)
        assert not r["started"] and "मंज़ूरी का इंतज़ार" in r["skipped"], r       # one still open, cap 1
        PC.update_series(a["u1"], s["id"], {"max_open": 10})
        os.environ["CALENDAR_MAX_OPEN_PER_USER"] = "1"                              # the owner's own queued pattern jobs
        with db.tx() as c:
            from vividora import queue
            queue.enqueue(c, pid, "pattern_video", {})
        r = PC.run_slot(PC.get_series(a["u1"]["workspace_id"], s["id"]), now, via="now")
        assert not r["started"] and "CALENDAR_MAX_OPEN_PER_USER" in r["skipped"], r
        os.environ.pop("CALENDAR_MAX_OPEN_PER_USER")
        with db.tx() as c:
            c.execute("UPDATE jobs SET status = 'cancelled' WHERE project_id = ?", (pid,))
        # empty queue (source queue) → reason; source radar + auto_refill → the channel's radar ideas fill it
        PC.set_skipped(a["u1"]["workspace_id"], PC.topics_of(s["id"], ("queued",))[0]["id"])
        r = PC.run_slot(PC.get_series(a["u1"]["workspace_id"], s["id"]), now)
        assert not r["started"] and "queue खाली" in r["skipped"], r
        with db.tx() as c:
            db.insert(c, "ideas", {"id": "idea1", "workspace_id": a["u1"]["workspace_id"], "title": "Radar वाला topic", "hook": "h", "angle": "a",
                                   "outline": "", "script": None, "format": "short", "status": "new", "source": "radar", "project_id": None,
                                   "due_at": None, "meta": {}, "created_by": None, "channel_id": a["ch"]["id"], "created_at": db.now(), "updated_at": db.now()})
        s4 = PC.update_series(a["u1"], s["id"], {"topic_source": "radar", "auto_refill": True})
        r = PC.run_slot(s4, now)
        assert r["started"] and r["started"][0]["topic"] == "Radar वाला topic" and r["started"][0]["source"] == "radar", r
        assert db.get("ideas", "idea1")["status"] == "approved" and db.get("ideas", "idea1")["project_id"] == r["started"][0]["project_id"]
        # a start that fails → topic failed with the reason (never stuck in producing)
        PC.START = lambda *a_, **k: (_ for _ in ()).throw(RuntimeError("pattern नहीं मिला"))
        t = PC.add_topics(a["u1"]["workspace_id"], s["id"], [{"topic": "टूटा"}])[0]
        PC.run_slot(PC.get_series(a["u1"]["workspace_id"], s["id"]), now, via="now", topic_id=t["id"])
        tt = PC.get_topic(a["u1"]["workspace_id"], t["id"])
        assert tt["status"] == "failed" and "pattern नहीं मिला" in tt["meta"]["error"], tt
        PC.delete_series(a["u1"]["workspace_id"], s["id"])
    finally:
        PC.START = None
        for k in ("SPEND_CAP_USD", "CALENDAR_MAX_OPEN_PER_USER"):
            os.environ.pop(k, None)
    assert fake.calls
    print("PASS limits: spend cap, series spend guard, max open, per-user queued jobs, empty queue → skip with reason; radar refill; failed start")


# ---------------------------------------------------------------- approval → publish
def test_approval_gates_publishing() -> None:
    a = app()
    from vividora import db, storage
    fake = PC.START = FakeStart()
    published = []

    def fake_publish(project, items, user):
        assert project["status"] == "approved"
        published.append({"project": project["id"], "items": items, "user": user})
        ids = []
        with db.tx() as c:
            for it in items:
                pid = db.new_id()
                db.insert(c, "publications", {"id": pid, "workspace_id": project["workspace_id"], "project_id": project["id"], "asset_id": it["asset_id"],
                                              "connection_id": it["connection_id"], "platform": it["platform"], "status": "queued",
                                              "payload": {"when": it.get("when")}, "created_at": db.now()})
                ids.append(pid)
        return ids
    PC.PUBLISH = fake_publish
    try:
        ws = a["u1"]["workspace_id"]
        with db.tx() as c:
            for plat in ("youtube", "instagram"):
                db.insert(c, "connections", {"id": "conn-" + plat, "workspace_id": ws, "platform": plat, "name": plat, "secrets": {},
                                             "meta": {}, "channel_id": a["ch"]["id"], "created_at": db.now(), "updated_at": db.now()})
        s = _series(a["u1"], platforms={"youtube": {"on": True, "privacy": "unlisted"}, "instagram": {"on": True}, "facebook": {"on": True}})
        t = PC.add_topics(ws, s["id"], [{"topic": "सुबह की 3 आदतें"}])[0]
        PC.run_now(a["u1"], s["id"])
        t = PC.get_topic(ws, t["id"])
        pid = t["project_id"]
        assert t["status"] == "producing" and pid
        PC.sync()
        assert PC.get_topic(ws, t["id"])["status"] == "producing" and not published
        rel = str(storage.project_dir(ws, pid) / "out" / "pattern.mp4")
        storage.ensure_parent(rel).write_bytes(b"mp4")
        with db.tx() as c:
            db.insert(c, "assets", {"id": "asset-1", "project_id": pid, "kind": "render", "label": "pattern", "path": rel, "size": 3,
                                    "mime": "video/mp4", "meta": {"width": 1080, "height": 1920}, "created_at": db.now()})
        _status(pid, "review_output")
        PC.sync()
        assert PC.get_topic(ws, t["id"])["status"] == "awaiting_approval" and not published     # waiting for a person
        for _ in range(3):
            PC.tick()
        assert not published, "published before approval!"
        # the real publish helper refuses an unapproved project too
        from vividora.api.deps import ApiError
        from vividora.api.publish import queue_plan_items
        try:
            queue_plan_items(db.get("projects", pid), [{"asset_id": "asset-1", "connection_id": "conn-youtube"}], a["u1"])
            raise AssertionError("queued without approval")
        except ApiError:
            pass
        r = a["c"].post(f"/api/projects/{pid}/approve", headers=a["h"])
        assert r.status_code == 200, r.text
        PC.sync()
        assert len(published) == 1, published
        items = published[0]["items"]
        assert [i["platform"] for i in items] == ["youtube", "instagram"], items         # facebook on but not connected
        yt, ig = items
        assert yt["label"] == "yt-short" and yt["title"].endswith("#Shorts") and yt["privacy"] == "unlisted" and yt["connection_id"] == "conn-youtube"
        assert ig["label"] == "ig-reel" and ig["connection_id"] == "conn-instagram" and ig["asset_id"] == "asset-1"
        assert yt.get("when") and ig.get("when") and yt["when"] < ig["when"], items     # channel slots: YT Short, IG after it
        t2 = PC.get_topic(ws, t["id"])
        assert t2["status"] == "approved" and "facebook जुड़ा नहीं" in t2["meta"]["publish_note"] and len(t2["meta"]["pub_ids"]) == 2
        assert db.get("projects", pid)["meta"]["publish_plan"][0]["platform"] == "youtube"
        PC.sync()
        assert len(published) == 1                                                      # queued once only
        with db.tx() as c:
            c.execute("UPDATE publications SET status = 'done' WHERE project_id = ?", (pid,))
        PC.sync()
        assert PC.get_topic(ws, t["id"])["status"] == "published"
        hist = PC.history(ws, s["id"])
        assert hist[0]["project"]["id"] == pid and hist[0]["status"] == "published"
        # a failed render → failed topic with the project's note
        t3 = PC.add_topics(ws, s["id"], [{"topic": "दूसरी"}])[0]
        PC.run_now(a["u1"], s["id"])
        p3 = PC.get_topic(ws, t3["id"])["project_id"]
        with db.tx() as c:
            db.update(c, "projects", p3, {"status": "failed", "status_note": "render टूटा"})
        PC.sync()
        assert PC.get_topic(ws, t3["id"])["status"] == "failed" and PC.get_topic(ws, t3["id"])["meta"]["error"] == "render टूटा"
        PC.delete_series(ws, s["id"])
    finally:
        PC.START = None
        PC.PUBLISH = None
    assert len(fake.calls) == 2
    print("PASS approval: producing → awaiting_approval, no publish until a person approves, then YT + IG queued once with captions + slot times; done → published")


# ---------------------------------------------------------------- AI ideas
def test_ai_topic_ideas() -> None:
    seen = {}

    def ask(prompt, *, system="", max_tokens=0):
        seen["prompt"] = prompt
        return {"topics": [{"topic": "Exam से पहले की रात", "notes": "नींद 7 घंटे"}, {"topic": "पुराना"}, {"topic": "Exam से पहले की रात"}, "Revision 3 बार"]}
    got = PC.ai_topics("छात्रों के लिए पढ़ाई", 5, avoid=["पुराना"], pattern_name="News Reel", ask=ask)
    assert [g["topic"] for g in got] == ["Exam से पहले की रात", "Revision 3 बार"] and got[0]["notes"] == "नींद 7 घंटे", got
    assert "छात्रों के लिए पढ़ाई" in seen["prompt"] and "पुराना" in seen["prompt"] and "News Reel" in seen["prompt"]
    assert PC.ai_topics("x", 3, ask=lambda *a, **k: None) == []
    try:
        PC.ai_topics(" ", 3, ask=ask)
        raise AssertionError("empty niche")
    except PC.CalendarError:
        pass
    print("PASS AI ideas: niche + pattern + avoid list in the prompt, duplicates dropped, no answer → []")


# ---------------------------------------------------------------- API
def test_api_crud_and_isolation() -> None:
    a = app()
    c, h, h2 = a["c"], a["h"], a["h2"]
    fake = PC.START = FakeStart()
    try:
        assert c.get("/api/calendar").status_code == 401
        d = c.get("/api/calendar", headers=h).json()
        assert any(p["id"] == "news_reel" for p in d["patterns"]) and d["days"] == PC.DAYS and d["enabled"]
        assert c.post("/api/calendar/series", json={"pattern_id": "nope", "cadence": {"times": ["10:00"]}}, headers=h).status_code == 422
        assert c.post("/api/calendar/series", json={"pattern_id": "news_reel", "cadence": {"times": []}}, headers=h).status_code == 422
        r = c.post("/api/calendar/series", json={"name": "Daily news", "pattern_id": "news_reel", "channel_id": a["ch"]["id"],
                                                 "cadence": {"days": ["mon", "fri"], "times": ["10:00", "18:30"]}, "per_run": 2,
                                                 "topics": "एक\nदो\nतीन"}, headers=h)
        assert r.status_code == 201, r.text
        sid = r.json()["id"]
        assert r.json()["cadence"]["timezone"] == "Asia/Kolkata" and r.json()["per_run"] == 2
        r = c.post(f"/api/calendar/series/{sid}/topics", json={"text": "topic,notes\nचार,तथ्य", "format": "csv"}, headers=h)
        assert r.status_code == 201 and r.json()["added"] == 1, r.text
        assert c.post(f"/api/calendar/series/{sid}/topics", json={"text": "  "}, headers=h).status_code == 422
        det = c.get(f"/api/calendar/series/{sid}", headers=h).json()
        ids = [t["id"] for t in det["queue"]]
        assert [t["topic"] for t in det["queue"]] == ["एक", "दो", "तीन", "चार"] and det["queue"][3]["notes"] == "तथ्य"
        assert len(det["upcoming"]) == 8 and len(det["upcoming"][0]["topics"]) == 2 and det["upcoming"][0]["topics"][0]["topic"] == "एक"
        assert c.post(f"/api/calendar/series/{sid}/reorder", json={"ids": [ids[3], ids[1]]}, headers=h).json()["moved"] == 2
        det = c.get(f"/api/calendar/series/{sid}", headers=h).json()
        assert [t["topic"] for t in det["queue"]] == ["चार", "दो", "एक", "तीन"], det["queue"]
        assert c.put(f"/api/calendar/topics/{ids[0]}", json={"topic": "एक (बदला)"}, headers=h).json()["topic"] == "एक (बदला)"
        assert c.post(f"/api/calendar/topics/{ids[2]}/skip", json={}, headers=h).json()["status"] == "skipped"
        assert c.post(f"/api/calendar/topics/{ids[2]}/skip", json={}, headers=h).status_code == 422
        assert c.post(f"/api/calendar/topics/{ids[2]}/skip", json={"undo": True}, headers=h).json()["status"] == "queued"
        assert c.delete(f"/api/calendar/topics/{ids[2]}", headers=h).status_code == 200
        r = c.put(f"/api/calendar/series/{sid}", json={"max_per_day": 4, "platforms": {"youtube": {"on": True}, "facebook": {"on": True}}}, headers=h)
        assert r.status_code == 200 and r.json()["max_per_day"] == 4 and r.json()["platforms"]["facebook"]["on"] and r.json()["name"] == "Daily news"
        ide = c.post(f"/api/calendar/series/{sid}/ideas", json={"source": "ai"}, headers=h)
        assert ide.status_code == 422                                                   # no niche yet
        c.put(f"/api/calendar/series/{sid}", json={"niche": "देश की ख़बरें"}, headers=h)
        ide = c.post(f"/api/calendar/series/{sid}/ideas", json={"source": "ai"}, headers=h).json()
        assert ide["ideas"] == [] and "AI" in ide["note"]                               # no AI key in tests
        r = c.post(f"/api/calendar/series/{sid}/run-now", json={}, headers=h)
        assert r.status_code == 202 and [t["topic"] for t in r.json()["started"]] == ["चार", "दो"], r.text   # run now = one run (per_run 2)
        hist = c.get(f"/api/calendar/history?series={sid}", headers=h).json()
        assert hist[0]["status"] == "producing" and hist[0]["project"]["status"] == "rendering"
        assert c.get("/api/calendar/upcoming", headers=h).json()[0]["series_id"] == sid
        # another workspace sees nothing and can change nothing
        assert c.get("/api/calendar", headers=h2).json()["series"] == []
        assert c.get(f"/api/calendar/series/{sid}", headers=h2).status_code == 404
        assert c.put(f"/api/calendar/series/{sid}", json={"active": False}, headers=h2).status_code == 404
        assert c.post(f"/api/calendar/series/{sid}/topics", json={"text": "x"}, headers=h2).status_code == 404
        assert c.post(f"/api/calendar/series/{sid}/run-now", json={}, headers=h2).status_code == 404
        assert c.put(f"/api/calendar/topics/{ids[1]}", json={"topic": "hack"}, headers=h2).status_code == 404
        assert c.post(f"/api/calendar/topics/{ids[1]}/skip", json={}, headers=h2).status_code == 404
        assert c.delete(f"/api/calendar/topics/{ids[1]}", headers=h2).status_code == 404
        assert c.get(f"/api/calendar/history?series={sid}", headers=h2).status_code == 404
        assert c.get("/api/calendar/history", headers=h2).json() == []
        # a channel of another workspace cannot be used
        assert c.post("/api/calendar/series", json={"pattern_id": "news_reel", "channel_id": a["ch"]["id"], "cadence": {"times": ["10:00"]}},
                      headers=h2).status_code == 422
        # viewers read but cannot change
        r = c.post("/api/users", json={"email": "viewer@example.com", "password": "viewer-pass-123", "name": "V", "role": "viewer"}, headers=h)
        assert r.status_code in (200, 201), r.text
        vt = c.post("/api/auth/login", json={"email": "viewer@example.com", "password": "viewer-pass-123"}).json()["token"]
        c.cookies.clear()
        hv = {"authorization": f"Bearer {vt}"}
        assert c.get(f"/api/calendar/series/{sid}", headers=hv).status_code == 200
        assert c.post(f"/api/calendar/series/{sid}/run-now", json={}, headers=hv).status_code == 403
        assert c.delete(f"/api/calendar/series/{sid}", headers=hv).status_code == 403
        assert c.delete(f"/api/calendar/series/{sid}", headers=h).status_code == 200
        assert c.get(f"/api/calendar/series/{sid}", headers=h).status_code == 404
    finally:
        PC.START = None
    assert len(fake.calls) == 2, fake.calls
    print("PASS API: CRUD, paste / CSV, reorder, edit, skip / undo, delete, ideas, run now, history, upcoming; other workspace 404; viewer read-only")


def test_real_start_run_queues_pattern_job() -> None:
    """No fakes: the calendar calls pattern_run_api.start_run → project (kind pattern) + queued `pattern_video` job."""
    a = app()
    from vividora import db
    s = _series(a["u1"])
    t = PC.add_topics(a["u1"]["workspace_id"], s["id"], [{"topic": "आज की बड़ी ख़बर", "notes": "सिर्फ़ तथ्य"}])[0]
    res = PC.run_now(a["u1"], s["id"])
    assert res["started"], res
    t = PC.get_topic(a["u1"]["workspace_id"], t["id"])
    job = db.get("jobs", t["job_id"])
    p = db.get("projects", t["project_id"])
    assert job["kind"] == "pattern_video" and job["status"] == "queued" and job["payload"]["topic"] == "आज की बड़ी ख़बर"
    assert job["payload"]["notes"] == "सिर्फ़ तथ्य" and job["payload"]["pattern"]["id"] == "news_reel"
    assert p["kind"] == "pattern" and p["status"] == "rendering" and p["meta"]["calendar"]["topic_id"] == t["id"]
    assert p["channel_id"] == a["ch"]["id"]
    PC.sync()
    assert PC.get_topic(a["u1"]["workspace_id"], t["id"])["status"] == "producing"
    PC.delete_series(a["u1"]["workspace_id"], s["id"])
    print("PASS real start_run: calendar → pattern_run_api.start_run → pattern_video job queued, project linked to the topic")


if __name__ == "__main__":
    try:
        for name, fn in list(globals().items()):
            if name.startswith("test_") and callable(fn):
                fn()
    finally:
        if _APP.get("cm"):
            _APP.pop("cm").__exit__(None, None, None)
    print("ALL PASS")
