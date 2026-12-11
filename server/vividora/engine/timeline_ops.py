"""Edit a project's timeline with plain operations — what the /api/v1 editing API and the MCP server use.

The data is the same the editor writes (settings.render.effects + edl.cuts), so an agent's edit opens in the editor
exactly as if a person had made it. Times:
  * titles / clips / sounds / music: OUTPUT seconds (after cuts) — like the editor's timeline;
  * cuts: SOURCE seconds (the recording) — a cut removes source time.

view(project, lib) → a compact timeline;  apply(project, ops, lib) → (render settings, edl, results)  (nothing is saved here).
"""

from __future__ import annotations

import copy
import secrets

from . import effects as fx
from .autocut import keep_segments

TITLE_FIELDS = {"text": str, "subtitle": str, "pos": str, "x": float, "y": float, "size": float, "color": str, "font": str,
                "outline": str, "outline_w": float, "bg": str, "anim_in": str, "anim_out": str, "anim_loop": str, "track": int,
                "rotate": float, "bold": bool}
CLIP_FIELDS = {"fit": str, "pos": str, "x": float, "y": float, "scale": float, "rotate": float, "opacity": float, "anim": str,
               "anim_out": str, "anim_loop": str, "loop_speed": float, "volume": float, "track": int, "fade": bool, "speed": float,
               "trim_in": float, "blend_mode": str, "kb": str}
SOUND_FIELDS = {"volume": float, "speed": float, "track": int, "fade_in": float, "fade_out": float, "trim": float}
SET_KEYS = {"look", "transition", "magnetic"}
RENDER_KEYS = {"caption_style", "burn_captions"}
CLIP_KINDS = {"broll", "image", "sticker", "logo", "frame"}
SOUND_KINDS = {"sfx", "music", "voice"}
MAX_OPS = 200


class OpError(ValueError):
    pass


def _id(prefix: str) -> str:
    return prefix + secrets.token_hex(4)


def out_duration(project: dict) -> float:
    edl = {"duration": float((project.get("meta") or {}).get("duration") or 0), "cuts": [], **(project.get("edl") or {})}
    return round(sum(b - a for a, b in keep_segments(edl)), 3)


def _effects(render: dict) -> dict:
    e = render.setdefault("effects", {})
    for k in ("titles", "broll", "sfx"):
        if not isinstance(e.get(k), list):
            e[k] = []
    if not isinstance(e.get("music"), dict):
        e["music"] = {}
    return e


def view(project: dict, lib=None) -> dict:
    """What is on the timeline now, short enough for an agent to read in one go."""
    render = (project.get("settings") or {}).get("render") or {}
    e = render.get("effects") or {}
    name = (lambda i: (lib(i) or {}).get("name")) if lib else (lambda i: None)
    tr = project.get("transcript") or {}
    return {
        "id": project["id"], "title": project.get("title"), "status": project.get("status"),
        "source_seconds": float((project.get("meta") or {}).get("duration") or 0), "output_seconds": out_duration(project),
        "note": "titles/clips/sounds/music use OUTPUT seconds; cuts use SOURCE seconds",
        "cuts": [{"id": c.get("id"), "start": c.get("start"), "end": c.get("end"), "enabled": c.get("enabled", True),
                  "reason": c.get("reason"), **({"transition": c["transition"]} if c.get("transition") else {}),
                  **({"transition_dur": c["transition_dur"]} if c.get("transition_dur") else {})} for c in (project.get("edl") or {}).get("cuts") or []],
        "titles": [{"id": t.get("_id"), "text": t.get("text"), "start": t.get("start"), "end": t.get("end"), "track": t.get("track", 0),
                    "anim_in": t.get("anim_in"), "anim_out": t.get("anim_out")} for t in e.get("titles") or []],
        "clips": [{"id": b.get("_id"), "library_id": b.get("id"), "name": name(b.get("id")), "start": b.get("start"), "end": b.get("end"),
                   "track": b.get("track", 0), "fit": b.get("fit", "cover"),
                   **{k: b[k] for k in ("x", "y", "scale", "anim", "anim_out", "anim_loop", "volume", "speed") if b.get(k) not in (None, "", "none")}}
                  for b in e.get("broll") or []],
        "sounds": [{"id": s.get("_id"), "library_id": s.get("id"), "name": name(s.get("id")), "at": s.get("at"), "volume": s.get("volume", 0.8),
                    "track": s.get("track", 0)} for s in e.get("sfx") or []],
        "music": ({"library_id": e["music"].get("id"), "name": name(e["music"].get("id")), "volume": e["music"].get("volume", 0.18)}
                  if (e.get("music") or {}).get("id") else None),
        "look": e.get("look") or "none", "transition": e.get("transition") or "none", "magnetic": bool(e.get("magnetic")),
        "presets": render.get("presets") or [],
        "transcript": [{"start": s.get("start"), "end": s.get("end"), "text": s.get("text")} for s in (tr.get("segments") or [])[:200]],
    }


def _num(v, lo: float, hi: float, what: str) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise OpError(f"{what}: संख्या चाहिए")
    if x != x:
        raise OpError(f"{what}: संख्या चाहिए")
    return round(max(lo, min(hi, x)), 3)


def _fields(item: dict, fields: dict, allowed: dict) -> list[str]:
    bad = []
    for k, v in (fields or {}).items():
        typ = allowed.get(k)
        if typ is None:
            bad.append(k)
            continue
        try:
            item[k] = bool(v) if typ is bool else typ(v)
        except (TypeError, ValueError):
            raise OpError(f"{k}: गलत value")
    if bad:
        raise OpError("ये बदल नहीं सकते: " + ", ".join(sorted(bad)))
    return list(fields or {})


def _find(e: dict, cuts: list[dict], item_id: str):
    for kind, key in (("title", "titles"), ("clip", "broll"), ("sound", "sfx")):
        for it in e.get(key) or []:
            if it.get("_id") == item_id:
                return kind, e[key], it
    for c in cuts:
        if c.get("id") == item_id:
            return "cut", cuts, c
    raise OpError(f"id {item_id!r} timeline पर नहीं है")


def _pack(e: dict) -> None:
    """Magnetic timeline: items on each track end to end (same rule as the editor's magnetize())."""
    for key, at in (("broll", "start"), ("titles", "start"), ("sfx", "at")):
        lanes: dict = {}
        for it in e.get(key) or []:
            lanes.setdefault(int(it.get("track", 0) or 0), []).append(it)
        for items in lanes.values():
            items.sort(key=lambda x: (float(x.get(at) or 0), str(x.get("_id"))))
            if key == "sfx" or len(items) < 2:
                continue
            t = float(items[0]["end"])
            for it in items[1:]:
                ln = float(it["end"]) - float(it["start"])
                it["start"], it["end"] = round(t, 3), round(t + ln, 3)
                t = it["end"]


def apply(project: dict, ops: list[dict], lib=None) -> tuple[dict, dict, list[dict]]:
    """Run ops in order on a copy; any error stops everything (nothing half-done). lib(id) → library item or None."""
    if not isinstance(ops, list) or not ops:
        raise OpError("ops की list चाहिए")
    if len(ops) > MAX_OPS:
        raise OpError(f"एक बार में {MAX_OPS} से ज़्यादा ops नहीं")
    render = copy.deepcopy((project.get("settings") or {}).get("render") or {})
    edl = copy.deepcopy(project.get("edl") or {})
    edl.setdefault("cuts", [])
    e = _effects(render)
    src_dur = float((project.get("meta") or {}).get("duration") or 0)
    results: list[dict] = []
    for n, op in enumerate(ops, 1):
        if not isinstance(op, dict) or not op.get("op"):
            raise OpError(f"op #{n}: {{'op': …}} चाहिए")
        try:
            results.append(_one(op, e, render, edl, project, src_dur, lib))
        except OpError as ex:
            raise OpError(f"op #{n} ({op.get('op')}): {ex}")
    if e.get("magnetic"):
        _pack(e)
    return render, edl, results


def _out_dur_now(project: dict, edl: dict) -> float:
    return out_duration({**project, "edl": edl}) or float((project.get("meta") or {}).get("duration") or 0) or 3600.0


def _one(op: dict, e: dict, render: dict, edl: dict, project: dict, src_dur: float, lib) -> dict:
    kind = op["op"]
    cuts = edl["cuts"]
    total = _out_dur_now(project, edl)

    def span(start_key="start"):
        st = _num(op.get(start_key, 0), 0, total, start_key)
        en = _num(op["end"], st + 0.05, total, "end") if op.get("end") is not None else None
        return st, en

    def lib_item(kinds: set):
        lid = str(op.get("library_id") or "")
        it = lib(lid) if lib else None
        if not it:
            raise OpError("library_id Library में नहीं मिला")
        if it.get("kind") not in kinds:
            raise OpError(f"यह {it.get('kind')} है — चाहिए: {', '.join(sorted(kinds))}")
        return it

    if kind == "add_title":
        text = str(op.get("text") or "").strip()
        if not text:
            raise OpError("text चाहिए")
        st, en = span()
        t = {"_id": _id("t_"), "start": st, "end": en if en is not None else round(min(total, st + 3), 3), "track": 0,
             "pos": "center", "size": 0.075, "color": "#FFFFFF", "font": "Poppins", "outline": "#000000", "outline_w": 0.006,
             "text": text[:500], "anim_in": "pop", "anim_out": "fade", "anim_loop": "none"}
        _fields(t, {k: v for k, v in op.items() if k in TITLE_FIELDS and k != "text"}, TITLE_FIELDS)
        e["titles"].append(t)
        return {"op": kind, "id": t["_id"]}
    if kind == "add_clip":
        it = lib_item(CLIP_KINDS)
        st, en = span()
        still = it["kind"] in ("image", "sticker", "logo", "frame")
        ln = 4.0 if still else max(0.3, float((it.get("meta") or {}).get("duration") or 4))
        b = {"_id": _id("c_"), "id": it["id"], "start": st, "end": en if en is not None else round(min(total, st + ln), 3),
             "fit": "free" if it["kind"] in ("sticker", "logo") else "cover", "track": 0}
        if b["fit"] == "free":
            b.update(x=0.5, y=0.5, scale=0.4)
        _fields(b, {k: v for k, v in op.items() if k in CLIP_FIELDS}, CLIP_FIELDS)
        e["broll"].append(b)
        return {"op": kind, "id": b["_id"]}
    if kind == "add_sound":
        it = lib_item(SOUND_KINDS)
        s = {"_id": _id("s_"), "id": it["id"], "at": _num(op.get("at", 0), 0, total, "at"), "volume": 0.8}
        _fields(s, {k: v for k, v in op.items() if k in SOUND_FIELDS}, SOUND_FIELDS)
        e["sfx"].append(s)
        return {"op": kind, "id": s["_id"]}
    if kind == "set_music":
        if not op.get("library_id"):
            e["music"] = {}
            return {"op": kind, "music": None}
        it = lib_item({"music", "sfx", "voice"})
        e["music"] = {**(e.get("music") or {}), "id": it["id"], "volume": _num(op.get("volume", (e.get("music") or {}).get("volume", 0.18)), 0, 2, "volume")}
        return {"op": kind, "music": it["id"]}
    if kind in ("update", "move", "trim", "split", "delete"):
        what, lst, it = _find(e, cuts, str(op.get("id") or ""))
        if what == "cut":
            raise OpError("cut के लिए set_cut / remove_cut इस्तेमाल करें")
        if kind == "delete":
            lst.remove(it)
            return {"op": kind, "id": it["_id"]}
        if kind == "update":
            allowed = {"title": TITLE_FIELDS, "clip": CLIP_FIELDS, "sound": SOUND_FIELDS}[what]
            return {"op": kind, "id": it["_id"], "fields": _fields(it, op.get("fields") or {}, allowed)}
        if kind == "move":
            if what == "sound":
                it["at"] = _num(op.get("at", op.get("start")), 0, total, "at")
            else:
                ln = float(it["end"]) - float(it["start"])
                it["start"] = _num(op.get("start"), 0, total, "start")
                it["end"] = round(it["start"] + ln, 3)
            return {"op": kind, "id": it["_id"]}
        if kind == "trim":
            if what == "sound":
                raise OpError("sound को trim नहीं — update में trim (सेकंड) दें")
            st = _num(op.get("start", it["start"]), 0, total, "start")
            en = _num(op.get("end", it["end"]), 0, total, "end")
            if en <= st + 0.04:
                raise OpError("end, start से बाद होना चाहिए")
            if what == "clip" and op.get("start") is not None:
                it["trim_in"] = round(max(0.0, float(it.get("trim_in") or 0) + (st - float(it["start"])) * float(it.get("speed") or 1)), 3)
            it["start"], it["end"] = st, en
            return {"op": kind, "id": it["_id"]}
        # split
        if what == "sound":
            raise OpError("sound split नहीं होता")
        at = _num(op.get("at"), 0, total, "at")
        if not (float(it["start"]) + 0.04 < at < float(it["end"]) - 0.04):
            raise OpError("at उस item के बीच में होना चाहिए")
        second = copy.deepcopy(it)
        second["_id"] = _id("t_" if what == "title" else "c_")
        if what == "clip":
            second["trim_in"] = round(float(it.get("trim_in") or 0) + (at - float(it["start"])) * float(it.get("speed") or 1), 3)
        it["end"], second["start"] = at, at
        lst.append(second)
        return {"op": kind, "id": it["_id"], "new_id": second["_id"]}
    if kind == "cut":
        a = _num(op.get("start"), 0, src_dur or 1e9, "start")
        b = _num(op.get("end"), 0, src_dur or 1e9, "end")
        if b <= a + 0.02:
            raise OpError("end, start से बाद होना चाहिए (source seconds)")
        c = {"id": _id("cut_"), "start": a, "end": b, "enabled": True, "reason": "manual"}
        if op.get("transition"):
            _set_cut(c, {"transition": op["transition"], "transition_dur": op.get("transition_dur")})
        cuts.append(c)
        cuts.sort(key=lambda x: float(x.get("start") or 0))
        return {"op": kind, "id": c["id"]}
    if kind in ("set_cut", "remove_cut"):
        what, lst, c = _find(e, cuts, str(op.get("id") or ""))
        if what != "cut":
            raise OpError("यह cut नहीं है")
        if kind == "remove_cut":
            lst.remove(c)
            return {"op": kind, "id": c["id"]}
        _set_cut(c, op, src_dur)
        return {"op": kind, "id": c["id"]}
    if kind == "set":
        key, val = str(op.get("key") or ""), op.get("value")
        if key in SET_KEYS:
            if key == "look" and not (val in fx.LOOKS or str(val).startswith("lut:")):
                raise OpError(f"look इनमें से: {', '.join(list(fx.LOOKS)[:30])} …")
            if key == "transition" and val not in fx.TRANSITIONS and val != "none":
                raise OpError("transition नाम सही नहीं")
            if key == "magnetic":
                val = bool(val)
                if not val:
                    e.pop("magnetic", None)
                    return {"op": kind, "key": key}
            e[key] = val
        elif key in RENDER_KEYS:
            render[key] = val
        else:
            raise OpError(f"key इनमें से: {', '.join(sorted(SET_KEYS | RENDER_KEYS))}")
        return {"op": kind, "key": key}
    raise OpError("op नहीं पहचाना — add_title, add_clip, add_sound, set_music, update, move, trim, split, delete, cut, set_cut, remove_cut, set")


def _set_cut(c: dict, op: dict, src_dur: float = 0) -> None:
    if "enabled" in op:
        c["enabled"] = bool(op["enabled"])
    if op.get("start") is not None:
        c["start"] = _num(op["start"], 0, src_dur or 1e9, "start")
    if op.get("end") is not None:
        c["end"] = _num(op["end"], 0, src_dur or 1e9, "end")
    if float(c["end"]) <= float(c["start"]) + 0.02:
        raise OpError("cut का end, start से बाद होना चाहिए")
    if "transition" in op:
        t = op.get("transition") or "none"
        if t != "none" and t not in fx.TRANSITIONS:
            raise OpError("transition नाम सही नहीं")
        c["transition"] = t
        if not str(t).startswith("x_"):
            c.pop("transition_dur", None)
    if op.get("transition_dur") not in (None, ""):
        c["transition_dur"] = _num(op["transition_dur"], 0.1, 2.0, "transition_dur")
