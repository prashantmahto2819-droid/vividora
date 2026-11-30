"""Pattern performance: which pattern (and which kind of opening hook) brings reach on which channel.

    published pattern video ──sync()──▶ pattern_stats row (platform video id, pattern id, hook variant + style,
                                        publish time, channel)
    hourly scheduler ─────────tick()──▶ pull(): YouTube Analytics (the channel's existing OAuth connection, same
                                        calls as engine/analytics.yt_video_analytics) at 24 h / 72 h / 7 d after
                                        publishing — views, avg view duration, avg % viewed, first-3 s retention
                                        (from the retention curve), CTR (when the API offers it), subs gained.
                                        Instagram / Facebook: the numbers the existing page token already gives
                                        (analytics.ig_stats / fb_stats) or what the creator types in (set_numbers).
    score_rows() / rank_patterns() / rank_hooks() ──▶ "best patterns for this channel", "hooks of type X work here"
    prompt_hint() ──▶ one line for the pipeline prompt (api/pattern_run_api.build_payload → reach_hint)

Score of one video = weighted retention (avg % viewed, first-3 s kept) + CTR + views, each as an index against the
same channel + platform average (1.0 = the channel's usual; 1.3 = 30 % better). Views are taken per day
(views / √days, like engine/analytics.learn) so a 7-day number and a 24-hour number compare fairly. A missing
metric (no CTR from the API, a manual Instagram row) is left out and the other weights count more.

    from vividora.engine import pattern_stats
    pattern_stats.rank_patterns(workspace_id, channel_id)   # → [{pattern_id, name, n, score, …}] best first
    pattern_stats.prompt_hint(workspace_id, channel_id, pattern_id)  # → "" or a short English line for the LLM
"""

from __future__ import annotations

import json
import logging
import math
from datetime import datetime, timezone
from typing import Any

from .. import db

log = logging.getLogger("vividora.pattern_stats")

CHECKPOINTS = {"24h": 24, "72h": 72, "7d": 168}
PREFER = ("7d", "72h", "24h", "latest", "manual")
METRICS = ("views", "avg_view_duration", "avg_view_pct", "first3s_retention", "ctr", "subs_gained", "impressions",
           "likes", "comments", "shares", "saves")
PERCENT = ("avg_view_pct", "first3s_retention", "ctr")
WEIGHTS = {"retention": 0.45, "ctr": 0.25, "views": 0.30}
TRACK_DAYS = 30          # stop asking Google about a video after this
LATEST_EVERY_H = 23      # "latest" numbers refresh at most once a day
PLATFORMS = ("youtube", "instagram", "facebook")


class StatsError(ValueError):
    def __init__(self, message: str, status: int = 422):
        self.status = status
        super().__init__(message)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _dt(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _hours(ts: str | None, now: datetime) -> float | None:
    d = _dt(ts)
    return None if d is None else (now - d).total_seconds() / 3600


def _json(v: Any) -> dict:
    if isinstance(v, dict):
        return v
    try:
        return json.loads(v or "{}")
    except (TypeError, ValueError):
        return {}


# ---------------------------------------------------------------- which video came from which pattern / hook
def _run_info(project_meta: dict, asset_meta: dict | None = None) -> dict | None:
    run = (project_meta or {}).get("pattern_run") or {}
    pid = run.get("pattern_id") or (asset_meta or {}).get("pattern_id")
    if not pid:
        return None
    hv = (asset_meta or {}).get("hook_variant")
    hv = int(hv if isinstance(hv, int) else run.get("hook_variant") or 0)
    style = None
    for v in run.get("hook_variants") or []:
        if isinstance(v, dict) and v.get("id") == hv:
            style = v.get("style")
    if not style:
        from .pattern_pipeline import classify_hook
        first = ((run.get("scene") or {}).get("scenes") or [{}])[0]
        say = (run.get("narration") or [""])[0] if run.get("narration") else ""
        style = classify_hook(f"{first.get('text') or ''} {say}")
    return {"pattern_id": str(pid), "hook_variant": hv, "hook_style": style}


def sync(workspace_id: str | None = None) -> int:
    """Start tracking every finished publication of a pattern video that is not tracked yet. → rows added."""
    q = ("SELECT p.id, p.workspace_id, p.platform, p.remote_id, p.url, p.finished_at, p.connection_id, p.project_id, "
         "pr.channel_id, pr.meta AS project_meta, a.meta AS asset_meta FROM publications p "
         "JOIN projects pr ON pr.id = p.project_id LEFT JOIN assets a ON a.id = p.asset_id "
         "WHERE p.status = 'done' AND p.remote_id IS NOT NULL AND p.remote_id != 'dry-run' "
         "AND NOT EXISTS (SELECT 1 FROM pattern_stats s WHERE s.publication_id = p.id)")
    args: list = []
    if workspace_id:
        q += " AND p.workspace_id = ?"
        args.append(workspace_id)
    n = 0
    for r in db.rows(db.conn().execute(q, args)):
        pm, am = _json(r["project_meta"]), _json(r["asset_meta"])
        info = _run_info(pm, am)
        if not info:
            continue
        now = db.now()
        with db.tx() as c:
            db.insert(c, "pattern_stats", {
                "id": db.new_id(), "workspace_id": r["workspace_id"], "channel_id": r["channel_id"], "project_id": r["project_id"],
                "publication_id": r["id"], "platform": r["platform"], "video_id": r["remote_id"], **info,
                "published_at": r["finished_at"] or now, "duration": float(am.get("duration") or pm.get("duration") or 0) or None,
                "metrics": {}, "meta": {"connection_id": r["connection_id"], "url": r["url"], "source": "publish"},
                "created_at": now, "updated_at": now})
        n += 1
    return n


def track(workspace_id: str, project_id: str, platform: str, *, video_id: str | None = None,
          published_at: str | None = None, url: str | None = None) -> dict:
    """A video posted outside Vividora (e.g. uploaded to Instagram by hand): track it so manual numbers count."""
    platform = str(platform or "").lower()
    if platform not in PLATFORMS:
        raise StatsError(f"platform: {', '.join(PLATFORMS)} में से चुनें")
    p = db.get("projects", project_id)
    if not p or p["workspace_id"] != workspace_id:
        raise StatsError("project नहीं मिला", 404)
    info = _run_info(p.get("meta") or {})
    if not info:
        raise StatsError("यह pattern से बनी video नहीं है (no pattern run on this project)")
    if published_at and not _dt(published_at):
        raise StatsError("published_at: ISO तारीख़ चाहिए, जैसे 2026-11-30T18:00:00+05:30")
    now = db.now()
    row = {"id": db.new_id(), "workspace_id": workspace_id, "channel_id": p.get("channel_id"), "project_id": project_id,
           "publication_id": None, "platform": platform, "video_id": (str(video_id).strip()[:120] or None) if video_id else None,
           **info, "published_at": published_at or now, "duration": float((p.get("meta") or {}).get("duration") or 0) or None,
           "metrics": {}, "meta": {"source": "manual", **({"url": str(url)[:500]} if url else {})},
           "created_at": now, "updated_at": now}
    with db.tx() as c:
        db.insert(c, "pattern_stats", row)
    return get_row(workspace_id, row["id"])  # type: ignore[return-value]


def get_row(workspace_id: str, row_id: str) -> dict | None:
    r = db.get("pattern_stats", row_id)
    return r if r and r["workspace_id"] == workspace_id else None


def clean_numbers(numbers: dict) -> dict:
    """Only known metrics, as non-negative numbers; percentages 0–100 (a 0–1 ratio is turned into %)."""
    out: dict[str, float] = {}
    for k in METRICS:
        v = (numbers or {}).get(k)
        if v in (None, ""):
            continue
        try:
            f = float(v)
        except (TypeError, ValueError):
            raise StatsError(f"{k}: संख्या चाहिए (must be a number)") from None
        if not math.isfinite(f) or f < 0:
            raise StatsError(f"{k}: 0 या उससे ज़्यादा (must be ≥ 0)")
        if k in PERCENT:
            if 0 < f <= 1 and k != "avg_view_pct":
                f *= 100
            if f > 150:
                raise StatsError(f"{k}: प्रतिशत 0–100 (percent)")
        out[k] = round(f, 4)
    return out


def set_numbers(workspace_id: str, row_id: str, numbers: dict, checkpoint: str = "manual") -> dict:
    """Store numbers typed by the creator (Facebook / Instagram, or YouTube without analytics access)."""
    if checkpoint not in (*CHECKPOINTS, "manual", "latest"):
        raise StatsError(f"checkpoint: {', '.join((*CHECKPOINTS, 'manual'))}")
    r = get_row(workspace_id, row_id)
    if not r:
        raise StatsError("row नहीं मिली", 404)
    vals = clean_numbers(numbers)
    if not vals:
        raise StatsError("कम से कम एक संख्या लिखें (views, avg_view_pct, ctr …)")
    m = dict(r.get("metrics") or {})
    m[checkpoint] = {**vals, "at": db.now(), "source": "manual"}
    with db.tx() as c:
        db.update(c, "pattern_stats", row_id, {"metrics": m, "updated_at": db.now()})
    return get_row(workspace_id, row_id)  # type: ignore[return-value]


# ---------------------------------------------------------------- pulling numbers
def first_seconds(curve: list, duration: float | None, sec: float = 3.0) -> float | None:
    """% of viewers still watching at `sec` from the YouTube retention curve [[ratio, audienceWatchRatio, …]]."""
    if not curve or not duration or duration <= sec:
        return None
    pts = sorted((float(p[0]), float(p[1])) for p in curve if p and len(p) > 1 and p[1] is not None)
    if not pts:
        return None
    x = sec / float(duration)
    prev = pts[0]
    for pt in pts:
        if pt[0] >= x:
            if pt[0] == prev[0]:
                y = pt[1]
            else:
                y = prev[1] + (pt[1] - prev[1]) * (x - prev[0]) / (pt[0] - prev[0])
            return round(max(0.0, min(1.5, y)) * 100, 1)
        prev = pt
    return None


def yt_numbers(data: dict, duration: float | None) -> dict:
    """engine/analytics.yt_video_analytics output → our metric names (CTR in %)."""
    m = data.get("metrics") or {}

    def f(k):
        v = m.get(k)
        try:
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None
    ctr = f("impressionClickThroughRate")
    if ctr is not None and ctr <= 1:
        ctr *= 100
    out = {"views": f("views"), "avg_view_duration": f("averageViewDuration"), "avg_view_pct": f("averageViewPercentage"),
           "subs_gained": f("subscribersGained"), "impressions": f("impressions"), "ctr": ctr,
           "first3s_retention": first_seconds(data.get("retention") or [], duration)}
    return {k: round(v, 4) for k, v in out.items() if v is not None}


def social_numbers(st: dict) -> dict:
    out = {k: st.get(k) for k in ("views", "likes", "comments", "shares", "saves") if st.get(k) is not None}
    if st.get("avg_watch_ms"):
        out["avg_view_duration"] = round(float(st["avg_watch_ms"]) / 1000, 2)
    return {k: float(v) for k, v in out.items()}


class Client:
    """The real network side. Tests pass a fake with the same three methods."""

    def yt_token(self, connection: dict) -> str:
        from ..publish import youtube
        if youtube.missing_scope(connection.get("secrets"), youtube.SCOPE_ANALYTICS):
            raise StatsError(youtube.REAUTH_NOTE, 401)
        tok, sec = youtube.access_token(connection["secrets"])
        if sec != connection["secrets"]:
            with db.tx() as c:
                db.update(c, "connections", connection["id"], {"secrets": sec, "updated_at": db.now()})
        return tok

    def yt_video(self, token: str, video_id: str, start: str, end: str) -> dict:
        from . import analytics
        return analytics.yt_video_analytics(token, video_id, start, end)

    def social(self, platform: str, video_id: str, connection: dict) -> dict | None:
        """Instagram / Facebook numbers with the page token the connection already has (no new OAuth)."""
        tok = (connection.get("secrets") or {}).get("page_token")
        if not tok:
            return None
        from . import analytics
        return (analytics.ig_stats if platform == "instagram" else analytics.fb_stats)(video_id, tok)


def due_checkpoints(row: dict, now: datetime) -> list[str]:
    age = _hours(row.get("published_at"), now)
    if age is None:
        return []
    have = row.get("metrics") or {}
    return [cp for cp, h in CHECKPOINTS.items() if age >= h and cp not in have]


def pull(workspace_id: str | None = None, *, client: Any = None, now: datetime | None = None, force: bool = False) -> dict:
    """Fetch numbers for tracked videos whose 24 h / 72 h / 7 d checkpoint is due (and a daily 'latest').
    One pull fills the largest due checkpoint; smaller ones that were missed (server was off) are marked missed."""
    client = client or Client()
    now = now or _now()
    added = sync(workspace_id)
    q = "SELECT * FROM pattern_stats WHERE video_id IS NOT NULL"
    args: list = []
    if workspace_id:
        q += " AND workspace_id = ?"
        args.append(workspace_id)
    out = {"tracked_new": added, "updated": 0, "skipped": 0, "errors": []}
    tokens: dict[str, Any] = {}
    for r in db.rows(db.conn().execute(q, args)):
        age = _hours(r.get("published_at"), now)
        latest_age = _hours(((r.get("metrics") or {}).get("latest") or {}).get("at"), now)
        due = due_checkpoints(r, now)
        if age is None or (age > TRACK_DAYS * 24 + 24 and not due and not force):
            out["skipped"] += 1
            continue
        if not due and not force and (age < CHECKPOINTS["24h"] or (latest_age is not None and latest_age < LATEST_EVERY_H)):
            out["skipped"] += 1
            continue
        conn_id = (r.get("meta") or {}).get("connection_id")
        cn = db.get("connections", conn_id) if conn_id else None
        if not cn or cn["workspace_id"] != r["workspace_id"]:
            out["skipped"] += 1           # manual row: the creator types the numbers
            continue
        try:
            if r["platform"] == "youtube":
                if conn_id not in tokens:
                    try:
                        tokens[conn_id] = client.yt_token(cn)
                    except Exception as e:  # noqa: BLE001
                        tokens[conn_id] = e
                tok = tokens[conn_id]
                if isinstance(tok, Exception):
                    raise tok
                start = (r.get("published_at") or db.now())[:10]
                end = max(start, now.date().isoformat())
                nums = yt_numbers(client.yt_video(tok, r["video_id"], start, end), r.get("duration"))
            elif r["platform"] in ("instagram", "facebook"):
                st = client.social(r["platform"], r["video_id"], cn)
                if st is None:
                    out["skipped"] += 1
                    continue
                nums = social_numbers(st)
            else:
                out["skipped"] += 1
                continue
        except Exception as e:  # noqa: BLE001 — one failing video never stops the others
            out["errors"].append(f"{r['platform']} {r['video_id']}: {str(e)[:160]}")
            m = dict(r.get("metrics") or {})
            meta = {**(r.get("meta") or {}), "error": str(e)[:300], "error_at": db.now()}
            with db.tx() as c:
                db.update(c, "pattern_stats", r["id"], {"meta": meta, "metrics": m, "updated_at": db.now()})
            continue
        m = dict(r.get("metrics") or {})
        stamp = {"at": now.isoformat(timespec="seconds"), "source": "api", "age_h": round(age, 1)}
        m["latest"] = {**nums, **stamp}
        if due:
            m[due[-1]] = {**nums, **stamp}
            for cp in due[:-1]:
                m[cp] = {"missed": True, **stamp}
        meta = {k: v for k, v in (r.get("meta") or {}).items() if k not in ("error", "error_at")}
        with db.tx() as c:
            db.update(c, "pattern_stats", r["id"], {"metrics": m, "meta": meta, "updated_at": db.now()})
        out["updated"] += 1
    return out


def tick() -> None:
    """From app._scheduler (hourly)."""
    try:
        r = pull()
        if r["updated"] or r["errors"] or r["tracked_new"]:
            log.info("pattern stats: +%s tracked, %s updated, %s", r["tracked_new"], r["updated"], "; ".join(r["errors"])[:300] or "ok")
    except Exception as e:  # noqa: BLE001
        log.warning("pattern stats tick: %s", e)


# ---------------------------------------------------------------- scoring
def best_numbers(metrics: dict) -> dict | None:
    """The most mature numbers of a video: 7 d, else 72 h, 24 h, latest, manual."""
    for cp in PREFER:
        v = (metrics or {}).get(cp)
        if isinstance(v, dict) and not v.get("missed") and any(k in v for k in METRICS):
            return {**v, "checkpoint": cp}
    return None


def _days(nums: dict, row: dict, now: datetime) -> float:
    cp = nums.get("checkpoint")
    if cp in CHECKPOINTS:
        return CHECKPOINTS[cp] / 24
    if nums.get("age_h"):
        return max(1.0, float(nums["age_h"]) / 24)
    age = _hours(row.get("published_at"), now)
    return max(1.0, (age or 168) / 24)


def score_rows(rows: list[dict], *, now: datetime | None = None) -> list[dict]:
    """rows (pattern_stats) → the rows that have numbers, each with nums, parts {retention, ctr, views} and score.
    Indices are against the average of the same channel + platform (1.0 = usual)."""
    now = now or _now()
    items = []
    for r in rows:
        nums = best_numbers(r.get("metrics") or {})
        if not nums:
            continue
        ret = None
        if nums.get("avg_view_pct") is not None:
            ret = float(nums["avg_view_pct"])
            if nums.get("first3s_retention") is not None:
                ret = 0.5 * ret + 0.5 * float(nums["first3s_retention"])
        elif nums.get("first3s_retention") is not None:
            ret = float(nums["first3s_retention"])
        elif nums.get("avg_view_duration") is not None and r.get("duration"):
            ret = min(150.0, 100 * float(nums["avg_view_duration"]) / float(r["duration"]))
        views = None
        if nums.get("views") is not None:
            views = math.log1p(float(nums["views"]) / math.sqrt(_days(nums, r, now)))
        items.append({"row": r, "nums": nums, "raw": {"retention": ret, "ctr": nums.get("ctr"), "views": views}})
    groups: dict[tuple, dict[str, list[float]]] = {}
    for it in items:
        g = groups.setdefault((it["row"].get("channel_id") or "", it["row"]["platform"]), {})
        for k, v in it["raw"].items():
            if v is not None:
                g.setdefault(k, []).append(float(v))
    out = []
    for it in items:
        g = groups[(it["row"].get("channel_id") or "", it["row"]["platform"])]
        parts, wsum, total = {}, 0.0, 0.0
        for k, w in WEIGHTS.items():
            v = it["raw"][k]
            if v is None:
                continue
            avg = sum(g[k]) / len(g[k]) if g.get(k) else 0
            idx = (float(v) / avg) if avg > 0 else 1.0
            parts[k] = round(idx, 3)
            wsum += w
            total += w * idx
        if not wsum:
            continue
        out.append({**it["row"], "nums": it["nums"], "parts": parts, "score": round(total / wsum, 3)})
    return out


def _rows(workspace_id: str, channel_id: str | None = None, pattern_id: str | None = None) -> list[dict]:
    q, args = "SELECT * FROM pattern_stats WHERE workspace_id = ?", [workspace_id]
    if channel_id:
        q += " AND channel_id = ?"
        args.append(channel_id)
    if pattern_id:
        q += " AND pattern_id = ?"
        args.append(pattern_id)
    return db.rows(db.conn().execute(q + " ORDER BY published_at DESC", args))


def _mean(xs: list) -> float | None:
    xs = [float(x) for x in xs if x is not None]
    return round(sum(xs) / len(xs), 2) if xs else None


def _confidence(n: int) -> str:
    return "high" if n >= 6 else "medium" if n >= 3 else "low"


def _pattern_name(pattern_id: str, workspace_id: str) -> str:
    try:
        from .patterns import get_pattern
        p = get_pattern(pattern_id, {"workspace_id": workspace_id})
        return (p or {}).get("name") or pattern_id
    except Exception:  # noqa: BLE001
        return pattern_id


def _group(scored: list[dict], key: str) -> dict[str, list[dict]]:
    g: dict[str, list[dict]] = {}
    for r in scored:
        g.setdefault(str(r.get(key) or "other"), []).append(r)
    return g


def _summary(items: list[dict]) -> dict:
    return {"n": len(items), "score": round(sum(r["score"] for r in items) / len(items), 3),
            "views": _mean([r["nums"].get("views") for r in items]),
            "avg_view_pct": _mean([r["nums"].get("avg_view_pct") for r in items]),
            "first3s_retention": _mean([r["nums"].get("first3s_retention") for r in items]),
            "ctr": _mean([r["nums"].get("ctr") for r in items]),
            "subs_gained": _mean([r["nums"].get("subs_gained") for r in items]),
            "confidence": _confidence(len(items))}


def rank_hooks(workspace_id: str, channel_id: str | None = None, pattern_id: str | None = None) -> list[dict]:
    """Hook styles by score on this channel (optionally within one pattern), best first."""
    from .pattern_pipeline import HOOK_STYLES
    scored = score_rows(_rows(workspace_id, channel_id, pattern_id))
    out = [{"style": k, "label": HOOK_STYLES.get(k, k), **_summary(v)} for k, v in _group(scored, "hook_style").items()]
    return sorted(out, key=lambda x: (-x["score"], -x["n"]))


def rank_patterns(workspace_id: str, channel_id: str | None = None, *, min_videos: int = 1) -> list[dict]:
    """Best patterns for this channel, best first: [{pattern_id, name, n, score, views, avg_view_pct,
    first3s_retention, ctr, subs_gained, confidence, best_hook}]. For topic / series pickers (pattern_calendar)."""
    scored = score_rows(_rows(workspace_id, channel_id))
    out = []
    for pid, items in _group(scored, "pattern_id").items():
        if len(items) < min_videos:
            continue
        hooks = sorted(((k, sum(r["score"] for r in v) / len(v), len(v)) for k, v in _group(items, "hook_style").items()),
                       key=lambda x: (-x[1], -x[2]))
        out.append({"pattern_id": pid, "name": _pattern_name(pid, workspace_id), **_summary(items),
                    "best_hook": hooks[0][0] if hooks else None})
    return sorted(out, key=lambda x: (-x["score"], -x["n"]))


def prompt_hint(workspace_id: str, channel_id: str | None, pattern_id: str | None = None) -> str:
    """A short line for the scene / hook prompt — empty when there is not enough data to say anything honest."""
    hooks = rank_hooks(workspace_id, channel_id, pattern_id) if pattern_id else []
    if len([h for h in hooks if h["n"] >= 2]) < 2:
        hooks = rank_hooks(workspace_id, channel_id)
    solid = [h for h in hooks if h["n"] >= 2]
    lines = []
    if len(solid) >= 2 and solid[0]["score"] >= 1.1 * max(0.01, solid[-1]["score"]):
        best, worst = solid[0], solid[-1]
        lines.append(f"Hooks of type '{best['style']}' worked best on this channel (score {best['score']:.2f} over "
                     f"{best['n']} videos; '{worst['style']}' scored {worst['score']:.2f}) — prefer a '{best['style']}' opening.")
    rows = score_rows(_rows(workspace_id, channel_id, pattern_id)) if pattern_id else []
    f3 = _mean([r["nums"].get("first3s_retention") for r in rows])
    if len(rows) >= 2 and f3 is not None and f3 < 65:
        lines.append(f"In this pattern's videos only ~{f3:.0f}% of viewers stay past 3 seconds — make the first line "
                     "shorter and put the strongest words first.")
    return " ".join(lines)


def video_view(r: dict) -> dict:
    nums = r.get("nums") or best_numbers(r.get("metrics") or {}) or {}
    return {k: r.get(k) for k in ("id", "project_id", "channel_id", "platform", "video_id", "pattern_id", "hook_variant",
                                  "hook_style", "published_at", "duration", "score", "parts")} | {
        "numbers": nums, "checkpoints": {k: v for k, v in (r.get("metrics") or {}).items()},
        "url": (r.get("meta") or {}).get("url"), "source": (r.get("meta") or {}).get("source"),
        "error": (r.get("meta") or {}).get("error")}


def videos(workspace_id: str, channel_id: str | None = None, pattern_id: str | None = None) -> list[dict]:
    rows = _rows(workspace_id, channel_id, pattern_id)
    scored = {r["id"]: r for r in score_rows(rows)}
    return [video_view(scored.get(r["id"], r)) for r in rows]


def channels_board(workspace_id: str) -> list[dict]:
    """Per channel of the workspace: tracked videos and the best pattern so far."""
    chans = db.rows(db.conn().execute("SELECT id, name FROM channels WHERE workspace_id = ? ORDER BY created_at", (workspace_id,)))
    out = []
    for ch in chans:
        ranked = rank_patterns(workspace_id, ch["id"])
        n = db.conn().execute("SELECT COUNT(*) FROM pattern_stats WHERE workspace_id = ? AND channel_id = ?",
                              (workspace_id, ch["id"])).fetchone()[0]
        out.append({"channel_id": ch["id"], "name": ch["name"], "tracked": n, "best": ranked[0] if ranked else None,
                    "patterns": len(ranked)})
    return out
