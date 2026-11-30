"""Content calendar: regular automatic production from a pattern (Phase 9).

A *series* = one pattern + one channel + a cadence ("every day 10:00 and 19:00 IST", or only Mon/Wed/Fri) + how many
videos per run + where topics come from + where the approved videos go (YouTube / Facebook / Instagram).
Every series has a *topic queue*: one row per topic, in order, with a status:

    queued → producing → awaiting_approval → approved → published
                 ↘ failed            (skipped = taken out by the user)

The scheduler (`tick`, called every minute by app.py) does two things:
  1. due slots → `start_run` (the same function as POST /api/patterns/{id}/run) for the next queued topics, after the
     limits: series max per day, the owner's open runs, the plan's render minutes (saas), the month's spend cap
     (spend.py) and the series' own spend guard. A limit that is hit skips the slot with a reason in the series log.
  2. `sync` follows each topic's project: review_output → awaiting_approval; approved (by a person — dashboard button or
     WhatsApp "ok CODE") → publish jobs are queued per the series' platform plan (captions per platform from
     engine/autopilot.draft, posting times from the channel's slots — engine/schedule); all publications done → published.
     Nothing is ever published before a person approves the project.

Topics come from: the manual queue (typed, or many lines / CSV pasted), the channel's radar ideas / trends
(radar_job.py fills them daily), or AI ideas from a niche description (llm.ask_json). With source radar / ai and
"auto_refill", an empty queue refills itself before a run.

Tables (created on first use, workspace-scoped): pattern_series, pattern_topics.
"""

from __future__ import annotations

import csv
import io
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from .. import db

log = logging.getLogger("vividora.calendar")

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
PLATFORMS = ("youtube", "facebook", "instagram")
SOURCES = ("queue", "radar", "ai")
STATUSES = ("queued", "producing", "awaiting_approval", "approved", "published", "failed", "skipped")
OPEN = ("producing", "awaiting_approval", "approved")
TIMING = ("slots", "asap")            # after approval: channel posting slots, or as soon as possible
DEFAULT_TZ = "Asia/Kolkata"
MAX_TOPIC, MAX_NOTES, MAX_TOPICS_PER_ADD, MAX_TIMES = 300, 2000, 500, 8
CATCHUP_HOURS = 3                     # a slot missed longer than this (server was off) is skipped, not run late
LOG_KEEP = 40

DEFAULT_SERIES: dict[str, Any] = {
    "name": "",
    "pattern_id": "",
    "channel_id": None,
    "active": True,
    "cadence": {"days": list(DAYS), "times": ["10:00"], "timezone": DEFAULT_TZ},
    "per_run": 1,
    "max_per_day": 2,
    "max_open": 3,                    # this series: at most N videos in production / waiting for approval at once
    "topic_source": "queue",
    "auto_refill": False,
    "niche": "",
    "language": "hi",
    "notes": "",                      # added to every run's notes (facts, tone)
    "platforms": {"youtube": {"on": True, "privacy": "public"}, "facebook": {"on": False}, "instagram": {"on": False}},
    "publish_timing": "slots",
    "spend": {"max_usd_month": None, "min_left_usd": 0.25},
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS pattern_series (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  name TEXT NOT NULL, pattern_id TEXT NOT NULL, channel_id TEXT, active INTEGER NOT NULL DEFAULT 1,
  settings TEXT NOT NULL DEFAULT '{}', meta TEXT NOT NULL DEFAULT '{}', last_slot TEXT,
  created_by TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS pattern_series_ws ON pattern_series(workspace_id);
CREATE TABLE IF NOT EXISTS pattern_topics (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  series_id TEXT NOT NULL REFERENCES pattern_series(id) ON DELETE CASCADE,
  topic TEXT NOT NULL, notes TEXT, status TEXT NOT NULL DEFAULT 'queued', position REAL NOT NULL DEFAULT 0,
  source TEXT NOT NULL DEFAULT 'manual', project_id TEXT, job_id TEXT, meta TEXT NOT NULL DEFAULT '{}',
  started_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS pattern_topics_series ON pattern_topics(series_id, status, position);
CREATE INDEX IF NOT EXISTS pattern_topics_ws ON pattern_topics(workspace_id, status);
"""

# hooks (tests replace them): start_run(user, pattern_id, topic, **kw) → {job_id, project_id}; publish(project, items, user) → [ids]
START: Callable[..., dict] | None = None
PUBLISH: Callable[..., list] | None = None

_ready: set[str] = set()


class CalendarError(ValueError):
    pass


def message_of(e: Exception) -> str:
    """ApiError (starlette HTTPException) keeps its text in .detail."""
    return str(getattr(e, "detail", None) or e) or e.__class__.__name__


def enabled() -> bool:
    """CALENDAR_ENABLED=0 in .env stops the scheduler (series stay; "run now" still works)."""
    return os.getenv("CALENDAR_ENABLED", "1").strip() not in ("0", "off", "false", "no")


def ensure_schema() -> None:
    key = str(db.db_path())
    if key in _ready:
        return
    with db.conn() as c:
        c.executescript(SCHEMA)
    _ready.add(key)


# ---------------------------------------------------------------- cadence math
def _tz(name: str | None):
    from .schedule import _tz as tz
    return tz(name or DEFAULT_TZ)


def tz_ok(name: str) -> bool:
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(name)
        return True
    except Exception:  # noqa: BLE001
        return name == DEFAULT_TZ


def _hhmm(v: Any) -> str | None:
    m = re.match(r"^\s*(\d{1,2})[:.](\d{2})\s*$", str(v or ""))
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def normalize_cadence(c: Any) -> dict:
    c = c if isinstance(c, dict) else {}
    kind = str(c.get("kind") or "").lower()
    days = [d for d in DAYS if d in [str(x).lower()[:3] for x in (c.get("days") or [])]]
    if kind == "daily" or not days:
        days = list(DAYS)
    times = sorted({t for t in (_hhmm(x) for x in (c.get("times") or [])) if t})
    if not times:
        raise CalendarError("कम से कम एक समय चुनें (जैसे 10:00)")
    if len(times) > MAX_TIMES:
        raise CalendarError(f"एक दिन में ज़्यादा से ज़्यादा {MAX_TIMES} समय")
    tzname = str(c.get("timezone") or DEFAULT_TZ).strip()
    if not tz_ok(tzname):
        raise CalendarError(f"timezone '{tzname}' नहीं पहचाना — जैसे Asia/Kolkata")
    return {"days": days, "times": times, "timezone": tzname}


def slots_between(cadence: dict, start: datetime, end: datetime) -> list[datetime]:
    """Slot times (UTC) with start < t <= end."""
    tz = _tz(cadence.get("timezone"))
    out = []
    d0 = start.astimezone(tz).date() - timedelta(days=1)
    d1 = end.astimezone(tz).date() + timedelta(days=1)
    day = d0
    while day <= d1:
        if DAYS[day.weekday()] in (cadence.get("days") or DAYS):
            for t in cadence.get("times") or []:
                hh, mm = (int(x) for x in t.split(":"))
                at = datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz).astimezone(timezone.utc)
                if start < at <= end:
                    out.append(at)
        day += timedelta(days=1)
    return sorted(out)


def next_slots(cadence: dict, after: datetime, n: int = 5, horizon_days: int = 60) -> list[datetime]:
    out: list[datetime] = []
    start = after
    while len(out) < n:
        chunk = slots_between(cadence, start, start + timedelta(days=7))
        out += chunk
        start += timedelta(days=7)
        if start - after > timedelta(days=horizon_days):
            break
    return out[:n]


def local_day(t: datetime, tzname: str | None) -> str:
    return t.astimezone(_tz(tzname)).date().isoformat()


def iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat(timespec="seconds")


def parse(ts: Any) -> datetime | None:
    from .schedule import _parse
    return _parse(ts)


# ---------------------------------------------------------------- series
def _num(v: Any, default: float, lo: float, hi: float, cast=int):
    try:
        return max(lo, min(hi, cast(v)))
    except (TypeError, ValueError):
        return default


def normalize_series(data: dict, before: dict | None = None) -> dict:
    """Settings of a series from user input (merged over `before`). Raises CalendarError."""
    base = {**DEFAULT_SERIES, **(before or {})}
    d = {**base, **{k: v for k, v in (data or {}).items() if k in DEFAULT_SERIES}}
    out: dict[str, Any] = {}
    out["name"] = str(d.get("name") or "").strip()[:80]
    out["pattern_id"] = str(d.get("pattern_id") or "").strip()[:80]
    if not out["pattern_id"]:
        raise CalendarError("pattern चुनें")
    out["channel_id"] = str(d.get("channel_id") or "").strip() or None
    out["active"] = bool(d.get("active"))
    out["cadence"] = normalize_cadence(d.get("cadence"))
    out["per_run"] = _num(d.get("per_run"), 1, 1, 10)
    out["max_per_day"] = _num(d.get("max_per_day"), 2, 1, 48)
    out["max_open"] = _num(d.get("max_open"), 3, 1, 50)
    src = str(d.get("topic_source") or "queue")
    out["topic_source"] = src if src in SOURCES else "queue"
    out["auto_refill"] = bool(d.get("auto_refill"))
    out["niche"] = str(d.get("niche") or "").strip()[:600]
    out["language"] = str(d.get("language") or "hi")[:12]
    out["notes"] = str(d.get("notes") or "")[:MAX_NOTES]
    pl_in = d.get("platforms") if isinstance(d.get("platforms"), dict) else {}
    pl = {}
    for k in PLATFORMS:
        v = pl_in.get(k) if isinstance(pl_in.get(k), dict) else {}
        priv = str(v.get("privacy") or "public")
        pl[k] = {"on": bool(v.get("on"))}
        if k == "youtube":
            pl[k]["privacy"] = priv if priv in ("public", "unlisted", "private") else "public"
    out["platforms"] = pl
    tm = str(d.get("publish_timing") or "slots")
    out["publish_timing"] = tm if tm in TIMING else "slots"
    sp = d.get("spend") if isinstance(d.get("spend"), dict) else {}
    mx = sp.get("max_usd_month")
    out["spend"] = {"max_usd_month": None if mx in (None, "") else _num(mx, None, 0.0, 100000.0, float),
                    "min_left_usd": _num(sp.get("min_left_usd", 0.25), 0.25, 0.0, 1000.0, float)}
    if not out["name"]:
        out["name"] = f"{out['pattern_id']} · {', '.join(out['cadence']['times'])}"
    return out


def _series_view(r: dict) -> dict:
    s = {**DEFAULT_SERIES, **(r.get("settings") or {})}
    return {"id": r["id"], "workspace_id": r["workspace_id"], "created_by": r.get("created_by"), "created_at": r["created_at"],
            "updated_at": r["updated_at"], "last_slot": r.get("last_slot"), **s, "name": r["name"], "pattern_id": r["pattern_id"],
            "channel_id": r.get("channel_id"), "active": bool(r.get("active")), "log": (r.get("meta") or {}).get("log") or []}


def _check_refs(workspace_id: str, s: dict, user: dict) -> None:
    if s.get("channel_id"):
        ch = db.get("channels", s["channel_id"])
        if not ch or ch["workspace_id"] != workspace_id:
            raise CalendarError("channel नहीं मिला")
    try:
        from .patterns import get_pattern
        p = get_pattern(s["pattern_id"], user)
    except Exception:  # noqa: BLE001
        p = None
    if not p:
        raise CalendarError("pattern नहीं मिला")


def create_series(user: dict, data: dict) -> dict:
    ensure_schema()
    s = normalize_series(data)
    _check_refs(user["workspace_id"], s, user)
    now = db.now()
    row = {"id": db.new_id(), "workspace_id": user["workspace_id"], "name": s["name"], "pattern_id": s["pattern_id"],
           "channel_id": s["channel_id"], "active": s["active"], "settings": _settings_only(s), "meta": {"log": []},
           "last_slot": iso(datetime.now(timezone.utc)), "created_by": user["id"], "created_at": now, "updated_at": now}
    with db.tx() as c:
        db.insert(c, "pattern_series", row)
        _log(c, row, "create", f"series बनी: {s['name']}", user_id=user["id"])
    return get_series(user["workspace_id"], row["id"])  # type: ignore[return-value]


def _settings_only(s: dict) -> dict:
    return {k: v for k, v in s.items() if k not in ("name", "pattern_id", "channel_id", "active")}


def get_series(workspace_id: str, series_id: str) -> dict | None:
    ensure_schema()
    r = db.row(db.conn().execute("SELECT * FROM pattern_series WHERE id = ? AND workspace_id = ?", (series_id, workspace_id)).fetchone())
    return _series_view(r) if r else None


def list_series(workspace_id: str) -> list[dict]:
    ensure_schema()
    rows = db.rows(db.conn().execute("SELECT * FROM pattern_series WHERE workspace_id = ? ORDER BY created_at", (workspace_id,)))
    counts: dict[str, dict] = {}
    for sid, st, n in db.conn().execute("SELECT series_id, status, COUNT(*) FROM pattern_topics WHERE workspace_id = ? GROUP BY series_id, status",
                                        (workspace_id,)).fetchall():
        counts.setdefault(sid, {})[st] = n
    out = []
    for r in rows:
        v = _series_view(r)
        v["counts"] = counts.get(r["id"], {})
        nxt = next_slots(v["cadence"], datetime.now(timezone.utc), 1) if v["active"] else []
        v["next_run"] = iso(nxt[0]) if nxt else None
        out.append(v)
    return out


def update_series(user: dict, series_id: str, data: dict) -> dict:
    cur = get_series(user["workspace_id"], series_id)
    if not cur:
        raise LookupError(series_id)
    s = normalize_series(data, before={k: cur.get(k) for k in DEFAULT_SERIES})
    _check_refs(user["workspace_id"], s, user)
    upd: dict[str, Any] = {"name": s["name"], "pattern_id": s["pattern_id"], "channel_id": s["channel_id"], "active": s["active"],
                           "settings": _settings_only(s), "updated_at": db.now()}
    if s["active"] and not cur["active"]:
        upd["last_slot"] = iso(datetime.now(timezone.utc))      # switching on never runs the slots it missed while off
    with db.tx() as c:
        db.update(c, "pattern_series", series_id, upd)
        _log(c, {"id": series_id, "workspace_id": user["workspace_id"]}, "update", "settings बदलीं" + ("" if s["active"] else " (बंद)"),
             user_id=user["id"])
    return get_series(user["workspace_id"], series_id)  # type: ignore[return-value]


def delete_series(workspace_id: str, series_id: str) -> bool:
    ensure_schema()
    with db.tx() as c:
        c.execute("DELETE FROM pattern_topics WHERE series_id = ? AND workspace_id = ?", (series_id, workspace_id))
        n = c.execute("DELETE FROM pattern_series WHERE id = ? AND workspace_id = ?", (series_id, workspace_id)).rowcount
    return bool(n)


def _log(c, series: dict, kind: str, text: str, *, user_id: str | None = None, topic_id: str | None = None) -> None:
    """Series log (newest first, last LOG_KEEP) + the workspace activity log."""
    r = db.row(c.execute("SELECT meta FROM pattern_series WHERE id = ?", (series["id"],)).fetchone())
    if r is not None:
        meta = r.get("meta") or {}
        entry = {"at": db.now(), "kind": kind, "text": text[:300], **({"topic_id": topic_id} if topic_id else {})}
        meta["log"] = [entry, *(meta.get("log") or [])][:LOG_KEEP]
        c.execute("UPDATE pattern_series SET meta = ? WHERE id = ?", (db.enc(meta), series["id"]))
    from .. import service
    service.log(c, series["workspace_id"], f"calendar.{kind}", user_id=user_id, detail={"series": series["id"], "text": text[:200]})


# ---------------------------------------------------------------- topics
def parse_paste(text: str, fmt: str | None = None) -> list[dict]:
    """Many topics at once. One per line; "topic<TAB>notes" or (fmt=csv / a first line "topic,notes") CSV columns.
    Empty lines, numbering ("1." "2)" "-") and duplicates are dropped."""
    text = str(text or "").replace("\r\n", "\n")
    lines = [ln for ln in text.split("\n") if ln.strip()]
    if not lines:
        return []
    first = lines[0].strip().lower()
    is_csv = fmt == "csv" or first.startswith("topic,") or first in ("topic", "topic,notes", "title,notes")
    out: list[dict] = []
    if is_csv:
        for i, row in enumerate(csv.reader(io.StringIO("\n".join(lines)))):
            if i == 0 and row and row[0].strip().lower() in ("topic", "title"):
                continue
            if row and row[0].strip():
                out.append({"topic": row[0], "notes": ",".join(row[1:]).strip()})
    else:
        for ln in lines:
            t, _, n = ln.partition("\t")
            out.append({"topic": t, "notes": n.strip()})
    seen: set[str] = set()
    clean = []
    for it in out:
        t = re.sub(r"^\s*(?:\d{1,3}[.)\]]|[-*•])\s*", "", str(it["topic"])).strip()[:MAX_TOPIC]
        if not t or t.lower() in seen:
            continue
        seen.add(t.lower())
        clean.append({"topic": t, "notes": str(it.get("notes") or "")[:MAX_NOTES]})
    return clean[:MAX_TOPICS_PER_ADD]


def add_topics(workspace_id: str, series_id: str, items: list[dict], *, source: str = "manual", meta: dict | None = None) -> list[dict]:
    ensure_schema()
    pos = db.conn().execute("SELECT COALESCE(MAX(position), 0) FROM pattern_topics WHERE series_id = ?", (series_id,)).fetchone()[0] or 0
    rows = []
    now = db.now()
    with db.tx() as c:
        for it in items[:MAX_TOPICS_PER_ADD]:
            t = str(it.get("topic") or "").strip()[:MAX_TOPIC]
            if not t:
                continue
            pos += 1
            r = {"id": db.new_id(), "workspace_id": workspace_id, "series_id": series_id, "topic": t,
                 "notes": str(it.get("notes") or "")[:MAX_NOTES] or None, "status": "queued", "position": pos,
                 "source": str(it.get("source") or source)[:20], "project_id": None, "job_id": None,
                 "meta": {**(meta or {}), **(it.get("meta") or {})}, "started_at": None, "created_at": now, "updated_at": now}
            db.insert(c, "pattern_topics", r)
            rows.append(r)
    return rows


def topics_of(series_id: str, statuses: tuple[str, ...] | None = None, limit: int = 1000) -> list[dict]:
    ensure_schema()
    q = "SELECT * FROM pattern_topics WHERE series_id = ?"
    args: list[Any] = [series_id]
    if statuses:
        q += f" AND status IN ({','.join('?' for _ in statuses)})"
        args += list(statuses)
    q += " ORDER BY position, created_at LIMIT ?"
    return db.rows(db.conn().execute(q, (*args, limit)))


def get_topic(workspace_id: str, topic_id: str) -> dict | None:
    ensure_schema()
    return db.row(db.conn().execute("SELECT * FROM pattern_topics WHERE id = ? AND workspace_id = ?", (topic_id, workspace_id)).fetchone())


def update_topic(workspace_id: str, topic_id: str, data: dict) -> dict:
    t = get_topic(workspace_id, topic_id)
    if not t:
        raise LookupError(topic_id)
    upd: dict[str, Any] = {"updated_at": db.now()}
    if "topic" in data:
        if t["status"] != "queued":
            raise CalendarError("सिर्फ़ queue वाले topic बदल सकते हैं")
        v = str(data["topic"] or "").strip()[:MAX_TOPIC]
        if not v:
            raise CalendarError("topic खाली नहीं हो सकता")
        upd["topic"] = v
    if "notes" in data and t["status"] == "queued":
        upd["notes"] = str(data["notes"] or "")[:MAX_NOTES] or None
    with db.tx() as c:
        db.update(c, "pattern_topics", topic_id, upd)
    return get_topic(workspace_id, topic_id)  # type: ignore[return-value]


def set_skipped(workspace_id: str, topic_id: str, skipped: bool = True) -> dict:
    t = get_topic(workspace_id, topic_id)
    if not t:
        raise LookupError(topic_id)
    if skipped and t["status"] != "queued":
        raise CalendarError("सिर्फ़ queue वाला topic छोड़ा जा सकता है")
    if not skipped and t["status"] not in ("skipped", "failed"):
        raise CalendarError("यह topic पहले से queue में / बन रहा है")
    upd: dict[str, Any] = {"status": "skipped" if skipped else "queued", "updated_at": db.now()}
    if not skipped:                                   # back to the end of the queue, as a fresh run
        pos = db.conn().execute("SELECT COALESCE(MAX(position), 0) FROM pattern_topics WHERE series_id = ?", (t["series_id"],)).fetchone()[0] or 0
        upd.update({"position": pos + 1, "project_id": None, "job_id": None, "started_at": None,
                    "meta": {k: v for k, v in (t.get("meta") or {}).items() if k in ("idea_id", "trend")}})
    with db.tx() as c:
        db.update(c, "pattern_topics", topic_id, upd)
    return get_topic(workspace_id, topic_id)  # type: ignore[return-value]


def delete_topic(workspace_id: str, topic_id: str) -> bool:
    t = get_topic(workspace_id, topic_id)
    if not t:
        return False
    if t["status"] in OPEN:
        raise CalendarError("बन रहे / मंज़ूरी वाले topic को नहीं हटा सकते — project से देखें")
    with db.tx() as c:
        c.execute("DELETE FROM pattern_topics WHERE id = ?", (topic_id,))
    return True


def reorder(workspace_id: str, series_id: str, ids: list[str]) -> int:
    """Queued topics in the given order first (positions 1..n), the rest keep their order after them."""
    ensure_schema()
    queued = [t["id"] for t in topics_of(series_id, ("queued",))]
    want = [i for i in ids if i in queued]
    order = want + [i for i in queued if i not in want]
    with db.tx() as c:
        for n, tid in enumerate(order):
            c.execute("UPDATE pattern_topics SET position = ?, updated_at = ? WHERE id = ? AND workspace_id = ? AND series_id = ?",
                      (n + 1, db.now(), tid, workspace_id, series_id))
    return len(want)


# ---------------------------------------------------------------- topic ideas
def _used_titles(series_id: str) -> set[str]:
    return {r[0].strip().lower() for r in db.conn().execute("SELECT topic FROM pattern_topics WHERE series_id = ?", (series_id,)).fetchall()}


def radar_topics(workspace_id: str, channel_id: str | None, series_id: str, n: int = 5) -> list[dict]:
    """The channel's radar ideas (status new, newest first), then its trends by score — never one already in the series."""
    used = _used_titles(series_id)
    out: list[dict] = []
    for r in db.rows(db.conn().execute(
            "SELECT id, title, hook, angle FROM ideas WHERE workspace_id = ? AND (channel_id = ? OR ? IS NULL) AND status = 'new' "
            "ORDER BY created_at DESC LIMIT 60", (workspace_id, channel_id, channel_id))):
        t = str(r.get("title") or "").strip()
        if t and t.lower() not in used:
            used.add(t.lower())
            out.append({"topic": t[:MAX_TOPIC], "notes": " · ".join(x for x in (r.get("hook"), r.get("angle")) if x)[:MAX_NOTES],
                        "source": "radar", "meta": {"idea_id": r["id"]}})
    if len(out) < n:
        for r in db.rows(db.conn().execute(
                "SELECT title, url, source FROM trends WHERE workspace_id = ? AND (channel_id = ? OR ? IS NULL) ORDER BY score DESC LIMIT 60",
                (workspace_id, channel_id, channel_id))):
            t = str(r.get("title") or "").strip()
            if t and t.lower() not in used:
                used.add(t.lower())
                out.append({"topic": t[:MAX_TOPIC], "notes": "", "source": "trend", "meta": {"trend": r.get("url") or r.get("source")}})
    return out[:n]


def ai_topics(niche: str, n: int = 5, *, language: str = "hi", avoid: list[str] | None = None,
              pattern_name: str = "", ask: Callable | None = None) -> list[dict]:
    """AI topic ideas for a niche (llm.ask_json). No AI / bad answer → []."""
    if not str(niche or "").strip():
        raise CalendarError("niche लिखें — जैसे “छात्रों के लिए पढ़ाई की आदतें”")
    if ask is None:
        from . import llm
        if not llm.available():
            return []
        ask = llm.ask_json
    lang = {"en": "English", "hinglish": "Hinglish (Hindi in Latin letters)"}.get(language, "Hindi (Devanagari), Hinglish words are fine")
    prompt = (f"Channel niche: {niche.strip()[:600]}\n" + (f"Video format: {pattern_name}\n" if pattern_name else "") +
              f"Language of the topics: {lang}.\n" +
              (("Already planned or made (do not repeat):\n- " + "\n- ".join(avoid[:40]) + "\n") if avoid else "") +
              f"Propose {n} distinct short-video topics for this channel. Each: topic (max 90 chars, specific, curiosity + benefit) "
              "and notes (1–2 lines: the key facts / angle to cover; no invented numbers). "
              'Reply JSON: {"topics":[{"topic":"","notes":""}]}')
    try:
        data = ask(prompt, system="You plan a content calendar for an Indian creator. JSON only.", max_tokens=1500)
    except Exception as e:  # noqa: BLE001
        log.warning("ai topics failed: %s", e)
        return []
    items = (data or {}).get("topics") if isinstance(data, dict) else data if isinstance(data, list) else None
    out = []
    seen = {a.strip().lower() for a in (avoid or [])}
    for it in items or []:
        t = str((it or {}).get("topic") if isinstance(it, dict) else it or "").strip()[:MAX_TOPIC]
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append({"topic": t, "notes": str((it or {}).get("notes") or "")[:MAX_NOTES] if isinstance(it, dict) else "", "source": "ai"})
    return out[:n]


def suggest(series: dict, source: str, n: int = 5, *, ask: Callable | None = None, user: dict | None = None) -> list[dict]:
    if source == "radar":
        return radar_topics(series["workspace_id"], series.get("channel_id"), series["id"], n)
    if source == "ai":
        pname = ""
        try:
            from .patterns import get_pattern
            pname = (get_pattern(series["pattern_id"], user) or {}).get("name") or ""
        except Exception:  # noqa: BLE001
            pass
        avoid = [t["topic"] for t in topics_of(series["id"], limit=200)][-40:]
        return ai_topics(series.get("niche") or "", n, language=series.get("language") or "hi", avoid=avoid, pattern_name=pname, ask=ask)
    raise CalendarError("source: radar या ai")


# ---------------------------------------------------------------- limits
def _today_started(series: dict, now: datetime) -> int:
    day = local_day(now, series["cadence"]["timezone"])
    n = 0
    for (st,) in db.conn().execute("SELECT started_at FROM pattern_topics WHERE series_id = ? AND started_at IS NOT NULL "
                                   "AND started_at >= ?", (series["id"], iso(now - timedelta(days=2)))).fetchall():
        t = parse(st)
        if t and local_day(t, series["cadence"]["timezone"]) == day:
            n += 1
    return n


def series_spend(series_id: str, period: str | None = None) -> float:
    from .. import spend
    try:
        r = db.conn().execute("SELECT COALESCE(SUM(usd), 0) FROM spend_log WHERE period = ? AND project_id IN "
                              "(SELECT project_id FROM pattern_topics WHERE series_id = ? AND project_id IS NOT NULL)",
                              (period or spend.period(), series_id)).fetchone()
        return round(float(r[0] or 0), 4)
    except Exception:  # noqa: BLE001 — no spend_log table yet
        return 0.0


def limit_reason(series: dict, user: dict | None, now: datetime, *, scheduled: bool = True) -> str | None:
    """Why this series may not start a video now (None = go). scheduled=False ("run now") skips the per-day cap."""
    from .. import saas, spend
    if not user or not user.get("active", True) or user.get("role") not in ("editor", "admin"):
        return "series बनाने वाले का account बंद है या उसके पास editor का हक़ नहीं"
    if scheduled and _today_started(series, now) >= int(series["max_per_day"]):
        return f"आज की सीमा ({series['max_per_day']} videos) पूरी"
    open_n = db.conn().execute("SELECT COUNT(*) FROM pattern_topics WHERE series_id = ? AND status IN ('producing','awaiting_approval')",
                               (series["id"],)).fetchone()[0]
    if open_n >= int(series["max_open"]):
        return f"{open_n} videos पहले से बन रही / मंज़ूरी का इंतज़ार कर रही हैं (सीमा {series['max_open']}) — पहले उन्हें देखें"
    env_cap = _num(os.getenv("CALENDAR_MAX_OPEN_PER_USER", "5"), 5, 1, 1000)
    mine = db.conn().execute("SELECT COUNT(*) FROM jobs j JOIN projects p ON p.id = j.project_id WHERE j.kind = 'pattern_video' "
                             "AND j.status IN ('queued','running') AND p.created_by = ?", (user["id"],)).fetchone()[0]
    if mine >= env_cap:
        return f"आपकी {mine} pattern videos queue में हैं (सीमा {env_cap}, CALENDAR_MAX_OPEN_PER_USER)"
    try:
        saas.check_export(series["workspace_id"], 1080, 60)
    except saas.QuotaError as e:
        return f"plan की सीमा: {e}"
    left = spend.left()
    min_left = float((series.get("spend") or {}).get("min_left_usd") or 0)
    if left is not None and left <= min_left:
        return f"महीने की खर्च-सीमा लगभग पूरी (बचा ${left:.2f}) — API & Keys → 💰 खर्च"
    mx = (series.get("spend") or {}).get("max_usd_month")
    if mx is not None:
        used = series_spend(series["id"])
        if used >= float(mx):
            return f"इस series का महीने का खर्च ${used:.2f} — सीमा ${float(mx):.2f}"
    return None


# ---------------------------------------------------------------- runs
def _start_fn() -> Callable[..., dict]:
    if START is not None:
        return START
    from ..api.pattern_run_api import start_run
    return start_run


def _user(user_id: str | None) -> dict | None:
    return db.get("users", user_id) if user_id else None


def next_queued(series: dict, *, refill: bool = True, user: dict | None = None) -> dict | None:
    q = topics_of(series["id"], ("queued",), limit=1)
    if q:
        return q[0]
    if refill and series.get("auto_refill") and series.get("topic_source") in ("radar", "ai"):
        try:
            items = suggest(series, series["topic_source"], max(3, int(series["per_run"]) * 3), user=user)
        except CalendarError:
            items = []
        if items:
            add_topics(series["workspace_id"], series["id"], items, source=series["topic_source"])
            with db.tx() as c:
                _log(c, series, "refill", f"queue खाली थी — {len(items)} नए topic ({series['topic_source']})")
            q = topics_of(series["id"], ("queued",), limit=1)
            return q[0] if q else None
    return None


def run_topic(series: dict, topic: dict, user: dict, *, via: str = "schedule", now: datetime | None = None) -> dict:
    """Start one video for a topic. → the updated topic (status producing, or failed with a reason).
    started_at = the tick's clock, so the per-day cap counts against the same day the slot belongs to."""
    notes = "\n".join(x for x in (topic.get("notes"), series.get("notes")) if x)
    with db.tx() as c:            # claim the topic first: two ticks never start the same one
        n = c.execute("UPDATE pattern_topics SET status = 'producing', started_at = ?, updated_at = ? WHERE id = ? AND status = 'queued'",
                      (iso(now) if now else db.now(), db.now(), topic["id"])).rowcount
    if not n:
        return get_topic(series["workspace_id"], topic["id"]) or topic
    try:
        out = _start_fn()(user, series["pattern_id"], topic["topic"], notes=notes or None, channel_id=series.get("channel_id"),
                          meta={"calendar": {"series_id": series["id"], "topic_id": topic["id"], "via": via}})
    except Exception as e:  # noqa: BLE001
        why = message_of(e)
        with db.tx() as c:
            db.update(c, "pattern_topics", topic["id"], {"status": "failed", "updated_at": db.now(),
                                                         "meta": {**(topic.get("meta") or {}), "error": why[:300]}})
            _log(c, series, "fail", f"«{topic['topic'][:60]}» शुरू नहीं हुआ: {why}", topic_id=topic["id"])
        return get_topic(series["workspace_id"], topic["id"]) or topic
    with db.tx() as c:
        db.update(c, "pattern_topics", topic["id"], {"project_id": out.get("project_id"), "job_id": out.get("job_id"), "updated_at": db.now(),
                                                     "meta": {**(topic.get("meta") or {}), "via": via, "warnings": out.get("warnings") or []}})
        _log(c, series, "start", f"«{topic['topic'][:60]}» बनना शुरू ({'अभी चलाया' if via == 'now' else 'समय पर'})", topic_id=topic["id"])
        if (topic.get("meta") or {}).get("idea_id"):
            c.execute("UPDATE ideas SET status = 'approved', project_id = ?, updated_at = ? WHERE id = ? AND workspace_id = ?",
                      (out.get("project_id"), db.now(), topic["meta"]["idea_id"], series["workspace_id"]))
    return get_topic(series["workspace_id"], topic["id"]) or topic


def run_slot(series: dict, now: datetime, *, via: str = "schedule", topic_id: str | None = None) -> dict:
    """One run of a series: up to per_run topics, each after the limits. → {started:[topic], skipped: reason|None}."""
    from .. import saas
    saas.set_workspace(series["workspace_id"])        # AI calls (auto-refill ideas) count against this workspace
    try:
        return _run_slot(series, now, via=via, topic_id=topic_id)
    finally:
        saas.set_workspace(None)


def _run_slot(series: dict, now: datetime, *, via: str, topic_id: str | None) -> dict:
    user = _user(series.get("created_by"))
    started: list[dict] = []
    reason = None
    count = 1 if topic_id else int(series["per_run"])
    for _ in range(count):
        reason = limit_reason(series, user, now, scheduled=(via == "schedule"))
        if reason:
            break
        if topic_id:
            t = get_topic(series["workspace_id"], topic_id)
            if not t or t["series_id"] != series["id"] or t["status"] != "queued":
                reason = "यह topic queue में नहीं है"
                break
        else:
            t = next_queued(series, user=user)
            if not t:
                reason = "queue खाली है — topics जोड़ें" + (" (या auto-refill चालू करें)" if series.get("topic_source") != "queue" else "")
                break
        started.append(run_topic(series, t, user, via=via, now=now))  # type: ignore[arg-type]
    if reason and (not started or via == "schedule"):
        with db.tx() as c:
            _log(c, series, "skip", f"{'run छोड़ा' if not started else 'बाकी छोड़े'}: {reason}")
    return {"started": started, "skipped": reason}


def run_now(user: dict, series_id: str, topic_id: str | None = None) -> dict:
    s = get_series(user["workspace_id"], series_id)
    if not s:
        raise LookupError(series_id)
    return run_slot(s, datetime.now(timezone.utc), via="now", topic_id=topic_id)


def due(series: dict, now: datetime) -> tuple[datetime | None, list[datetime]]:
    """(the slot to run now or None, missed older slots)."""
    last = parse(series.get("last_slot")) or parse(series.get("created_at")) or now
    slots = slots_between(series["cadence"], last, now)
    if not slots:
        return None, []
    newest = slots[-1]
    if now - newest > timedelta(hours=CATCHUP_HOURS):
        return None, slots
    return newest, slots[:-1]


def tick(now: datetime | None = None) -> dict:
    """Every minute (app.py): follow open topics, then start the series whose slot has come."""
    ensure_schema()
    now = now or datetime.now(timezone.utc)
    out = {"synced": sync(now), "ran": [], "skipped": []}
    if not enabled():
        return out
    for r in db.rows(db.conn().execute("SELECT * FROM pattern_series WHERE active = 1")):
        s = _series_view(r)
        try:
            slot, missed = due(s, now)
            if slot is None and not missed:
                continue
            claim = iso(slot or missed[-1])
            with db.tx() as c:        # one process / tick per slot
                n = c.execute("UPDATE pattern_series SET last_slot = ? WHERE id = ? AND (last_slot IS NULL OR last_slot < ?)",
                              (claim, s["id"], claim)).rowcount
                if n and missed:
                    _log(c, s, "missed", f"{len(missed)} समय छूटे (server बंद था?) — पुराने runs नहीं चलाए")
            if not n or slot is None:
                continue
            res = run_slot(s, now)
            out["ran"] += [t["id"] for t in res["started"]]
            if res["skipped"]:
                out["skipped"].append({"series": s["id"], "reason": res["skipped"]})
        except Exception as e:  # noqa: BLE001
            log.warning("calendar series %s: %s", s.get("id"), e)
    return out


# ---------------------------------------------------------------- after the video: approval → publish
def _publish_fn() -> Callable[..., list]:
    if PUBLISH is not None:
        return PUBLISH
    from ..api.publish import queue_plan_items
    return queue_plan_items


def publish_items(series: dict, project: dict, user: dict | None, now: datetime | None = None) -> tuple[list[dict], str | None]:
    """The publish plan of an approved calendar video: one item per platform of the series that is connected.
    Captions per platform (engine/autopilot.draft → metadata), times from the channel's posting slots."""
    from . import schedule as sch
    from .autopilot import draft
    pl = series.get("platforms") or {}
    want = [k for k in PLATFORMS if (pl.get(k) or {}).get("on")]
    if not want:
        return [], "series में कोई platform चालू नहीं — video सिर्फ़ project में है"
    asset = db.row(db.conn().execute("SELECT * FROM assets WHERE project_id = ? AND kind = 'render' ORDER BY created_at DESC LIMIT 1",
                                     (project["id"],)).fetchone())
    if not asset:
        return [], "project में तैयार video नहीं मिली"
    conns = db.rows(db.conn().execute(
        "SELECT id, platform FROM connections WHERE workspace_id = ? AND (channel_id = ? OR channel_id IS NULL) "
        "ORDER BY CASE WHEN channel_id = ? THEN 0 ELSE 1 END, created_at", (project["workspace_id"], project.get("channel_id"), project.get("channel_id"))))
    by_platform: dict[str, str] = {}
    for cn in conns:
        by_platform.setdefault(cn["platform"], cn["id"])
    size = "9:16"
    try:
        from .patterns import get_pattern
        size = (get_pattern(series["pattern_id"], user) or {}).get("size") or size
    except Exception:  # noqa: BLE001
        pass
    labels = {"youtube": "yt-long" if size == "16:9" else "yt-short", "instagram": "ig-reel", "facebook": "fb-reel"}
    items, missing = [], []
    for k in want:
        if k not in by_platform:
            missing.append(k)
            continue
        try:
            d = draft(project, labels[k]) or {}
        except Exception as e:  # noqa: BLE001
            log.warning("calendar draft %s: %s", k, e)
            d = {}
        items.append({"asset_id": asset["id"], "label": labels[k], "platform": k, "connection_id": by_platform[k],
                      "title": str(d.get("title") or project["title"])[:100], "description": d.get("description") or "",
                      "tags": d.get("tags") or [], "privacy": (pl.get(k) or {}).get("privacy") if k == "youtube" else None,
                      "selected": True})
    if items and series.get("publish_timing") == "slots":
        ch = db.get("channels", project.get("channel_id") or "") or {}
        from .. import service
        items = sch.assign(items, sch.settings_of(ch.get("settings") or {}), now=now,
                           booked=service.booked_times(project["workspace_id"], ch.get("id")))
    note = f"{', '.join(missing)} जुड़ा नहीं (Channels → Connections)" if missing else None
    return items, note


def schedule_publish(series: dict, topic: dict, project: dict, now: datetime | None = None) -> dict:
    """Called once a calendar video is APPROVED. Queues the publish jobs. → the topic's new meta."""
    meta = dict(topic.get("meta") or {})
    if project.get("status") != "approved":            # the one rule: never publish what a person has not approved
        return meta
    user = _user(series.get("created_by")) or {"id": project.get("approved_by"), "workspace_id": project["workspace_id"]}
    items, note = publish_items(series, project, user, now)
    meta["publish_note"] = note
    meta["publish_tries"] = int(meta.get("publish_tries") or 0) + 1
    if not items:
        meta["publish_done"] = True
        return meta
    try:
        ids = _publish_fn()(project, items, {"id": user.get("id"), "workspace_id": project["workspace_id"]})
    except Exception as e:  # noqa: BLE001
        meta["publish_error"] = message_of(e)[:300]
        if meta["publish_tries"] >= 3:
            meta["publish_done"] = True
        return meta
    meta.update({"publish_done": True, "pub_ids": list(ids or []), "publish_error": None,
                 "plan": [{"platform": it["platform"], "when": it.get("when"), "title": it["title"]} for it in items]})
    with db.tx() as c:
        cur = db.get("projects", project["id"]) or project
        db.update(c, "projects", project["id"], {"meta": {**(cur.get("meta") or {}), "publish_plan": items}})
    return meta


def sync(now: datetime | None = None) -> int:
    """Follow every open topic's project. → number of topics whose status changed."""
    ensure_schema()
    changed = 0
    series_cache: dict[str, dict | None] = {}
    for t in db.rows(db.conn().execute(f"SELECT * FROM pattern_topics WHERE status IN ({','.join('?' for _ in OPEN)})", OPEN)):
        if t["status"] == "producing" and not t.get("project_id"):
            continue                                   # being started right now
        p = db.get("projects", t["project_id"]) if t.get("project_id") else None
        meta = dict(t.get("meta") or {})
        new = t["status"]
        if p is None:
            new, meta["error"] = "failed", "project हटा दिया गया"
        elif p["status"] == "failed":
            new, meta["error"] = "failed", str(p.get("status_note") or "video नहीं बनी")[:300]
        elif p["status"] == "review_output":
            new = "awaiting_approval"
        elif p["status"] == "approved":
            new = "approved"
            if not meta.get("publish_done"):
                if t["series_id"] not in series_cache:
                    r = db.row(db.conn().execute("SELECT * FROM pattern_series WHERE id = ?", (t["series_id"],)).fetchone())
                    series_cache[t["series_id"]] = _series_view(r) if r else None
                s = series_cache[t["series_id"]]
                if s:
                    meta = schedule_publish(s, t, p, now)
            ids = meta.get("pub_ids") or []
            if ids:
                sts = [r[0] for r in db.conn().execute(f"SELECT status FROM publications WHERE id IN ({','.join('?' for _ in ids)})", ids).fetchall()]
                if sts and all(x == "done" for x in sts):
                    new = "published"
                meta["pub_status"] = sts
        elif t["status"] != "producing":
            new = "producing"                         # sent back for changes / re-rendering
        if new != t["status"] or meta != (t.get("meta") or {}):
            with db.tx() as c:
                db.update(c, "pattern_topics", t["id"], {"status": new, "meta": meta, "updated_at": db.now()})
                if new != t["status"] and new in ("awaiting_approval", "published", "failed"):
                    msg = {"awaiting_approval": "तैयार — मंज़ूरी का इंतज़ार", "published": "publish हो गई", "failed": f"नहीं बनी: {meta.get('error')}"}[new]
                    _log(c, {"id": t["series_id"], "workspace_id": t["workspace_id"]}, new, f"«{t['topic'][:60]}» {msg}", topic_id=t["id"])
            changed += new != t["status"]
    return changed


# ---------------------------------------------------------------- views
def upcoming(series: dict, n_slots: int = 8, now: datetime | None = None) -> list[dict]:
    """The next slots with the queued topics they will take (in order; per_run each, max_per_day respected)."""
    now = now or datetime.now(timezone.utc)
    if not series.get("active"):
        return []
    queue = topics_of(series["id"], ("queued",), limit=200)
    tzname = series["cadence"]["timezone"]
    tz = _tz(tzname)
    per_day: dict[str, int] = {local_day(now, tzname): _today_started(series, now)}
    out, i = [], 0
    for at in next_slots(series["cadence"], now, n_slots):
        day = local_day(at, tzname)
        room = max(0, int(series["max_per_day"]) - per_day.get(day, 0))
        take = queue[i:i + min(int(series["per_run"]), room)]
        i += len(take)
        per_day[day] = per_day.get(day, 0) + len(take)
        out.append({"at": iso(at), "local": at.astimezone(tz).strftime("%a %d %b %H:%M"),
                    "topics": [{"id": t["id"], "topic": t["topic"]} for t in take],
                    "note": None if take else ("आज की सीमा पूरी" if room == 0 else
                                               "queue खाली — auto-refill से topic आएगा" if series.get("auto_refill") and series.get("topic_source") != "queue"
                                               else "queue खाली")})
    return out


def topic_view(t: dict) -> dict:
    p = db.get("projects", t["project_id"]) if t.get("project_id") else None
    return {**{k: t.get(k) for k in ("id", "series_id", "topic", "notes", "status", "position", "source", "project_id", "job_id",
                                     "started_at", "created_at", "updated_at")},
            "meta": {k: v for k, v in (t.get("meta") or {}).items() if k in ("error", "publish_note", "publish_error", "plan", "pub_status", "via", "warnings")},
            "project": {"id": p["id"], "title": p["title"], "status": p["status"], "status_note": p.get("status_note")} if p else None}


def history(workspace_id: str, series_id: str | None = None, limit: int = 100) -> list[dict]:
    ensure_schema()
    q = "SELECT * FROM pattern_topics WHERE workspace_id = ? AND status != 'queued'"
    args: list[Any] = [workspace_id]
    if series_id:
        q += " AND series_id = ?"
        args.append(series_id)
    q += " ORDER BY COALESCE(started_at, updated_at) DESC LIMIT ?"
    return [topic_view(t) for t in db.rows(db.conn().execute(q, (*args, limit)))]
