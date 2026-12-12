"""Project workflow: what happens between jobs.

uploading → preparing → transcribing → cutting → review_cuts → rendering
→ review_output → approved        (any step can land in failed)
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from . import db, notify, queue, storage
from .config import settings
from .engine import autocut, autopilot
from .engine import encode
from .engine.autoedit import _to_out
from .engine.presets import caption_styles, platforms

# "Transcript छोड़ें": the transcript slot of a project whose speech was never transcribed
# (truthy so the editing flow runs; `skipped` lets the UI offer "Transcript बनाएँ")
SKIPPED_TRANSCRIPT = {"segments": [], "text": "", "skipped": True}

DEFAULT_EFFECTS = {
    "zoom": {"enabled": False, "strength": 1.0},     # auto punch-in on cuts
    "look": "none",                                   # colour look id, or lut:<library_id>
    "flash": False,                                   # (legacy) white flash at cuts
    "transition": "none",                             # default per-cut transition: none|flash|dip|punch|whip|glitch|flashpunch
    "grade": {},                                      # colour grading sliders (engine/catalog.py GRADE_PARAMS)
    "grade_preset": "",
    "stack": [],                                      # effects stack [{id, params, enabled}] from engine/catalog.py
    "extras": [],                                     # global extras: vignette, grain, sharpen, mirror, letterbox, shake, soft_glow, fade_in
    "music": {"id": "", "volume": 0.18, "duck": True, "duck_amount": 0.6, "fade": 1.5},
    "voice": {"preset": "studio"},                    # voice enhancement (engine/effects.py VOICE_PRESETS / VOICE_PARAMS)
    "broll": [],        # [{id, start, end, fit: cover|pip, pos: tl|tr|bl|br}]
    "titles": [],       # [{start, end, text, pos: top|center|bottom, size, color, bg}]
    "watermark": {"id": "", "opacity": 0.75, "size": 0.14, "pos": "tr"},
    "frame": {"id": "", "opacity": 1.0},             # full-frame PNG border/frame from the library
    "body": {"enabled": False, "bg": "blur", "bg_blur": 18, "bg_color": "#111111", "bg_color2": "#F2B33D", "bg_image": "", "bg_video": "",
             "stroke": False, "stroke_color": "#FFFFFF", "stroke_width": 8, "glow": False, "glow_color": "#F2B33D", "glow_size": 24,
             "glow_strength": 1.6, "afterimage": False, "after_decay": 0.9, "clones": 0, "anim": "none", "anim_seconds": 0.9,
             "blink_period": 0.4},
    "sfx": [],          # [{id, at, volume}]
    "voice_track": "original",       # or a `dub` asset id (AI voice-over); see engine/dub.py
    "voice_track_mode": "replace",   # replace | both (original quieter under the AI voice)
    "voice_track_under": 0.25,
    "track_audio": {},  # lane volume/mute/solo: {"audio": {vol, mute, solo}, "audio:0": {...}} (engine/effects.py track_gain)
    "pro": {},          # main-video pro tools (stabilize, denoise, sharpen, face_refine, speed_warp, color, morph_cut, mask) — docs/editor-schema.md
}

DEFAULT_RENDER = {
    "presets": ["yt-long", "yt-short"],
    "caption_style": "karaoke",
    "captions": {"size_scale": 1.0, "position": "", "primary": "", "highlight": "", "font": "", "italic": "", "uppercase": "",
                 "letter_spacing": "", "outline_scale": "", "shadow_scale": "", "outline_color": ""},
    "burn_captions": True,
    "focus_x": 0.5,
    "focus_y": 0.5,
    "hook": {"text": "", "seconds": 3},
    "effects": DEFAULT_EFFECTS,
    "markers": [],      # [{id, t, label, kind: chapter|note|todo, color}] — chapters feed YouTube (engine/markers.py)
}


def log(c, workspace_id: str, action: str, *, user_id: str | None = None,
        project_id: str | None = None, detail: dict | None = None) -> None:
    db.insert(c, "activity", {"workspace_id": workspace_id, "user_id": user_id,
                              "project_id": project_id, "action": action,
                              "detail": detail or {}, "created_at": db.now()})


def set_status(c, project_id: str, status: str, note: str | None = None) -> None:
    db.update(c, "projects", project_id, {"status": status, "status_note": note,
                                          "updated_at": db.now()})


def edit_sig(project: dict) -> str:
    """Short fingerprint of everything a render depends on (render settings + cuts). A finished render
    carries the fingerprint it was made from; when the project's differs, that output is stale."""
    body = {"render": (project.get("settings") or {}).get("render") or {}, "edl": project.get("edl") or {}}
    return hashlib.sha1(json.dumps(body, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:12]


def cancel_job(c, job: dict, by: str | None = None, note: str | None = None) -> dict:
    """Stop a job the creator no longer wants. Queued → gone at once; running → the worker sees `cancelled`
    on its next heartbeat and kills ffmpeg. The project goes back to a sane editing state."""
    pid = job["project_id"]
    if job["status"] not in ("queued", "running"):
        return job
    db.update(c, "jobs", job["id"], {"status": "cancelled", "finished_at": db.now(),
                                     "message": (note or "रद्द किया") + (f" ({by})" if by else "")})
    kind = job["kind"]
    p = db.get("projects", pid) or {}
    others = c.execute("SELECT COUNT(*) FROM jobs WHERE project_id = ? AND status IN ('queued','running') AND id != ? "
                       "AND kind NOT IN ('publish')", (pid, job["id"])).fetchone()[0]
    if kind == "publish" and (job.get("payload") or {}).get("publication_id"):
        db.update(c, "publications", job["payload"]["publication_id"],
                  {"status": "failed", "error": "रद्द किया", "finished_at": db.now()})
        return db.get("jobs", job["id"])
    if kind in ("dub", "shorts_plan", "matte_lib") or (kind == "transcribe" and (job.get("payload") or {}).get("range")):
        db.update(c, "projects", pid, {"status_note": f"{kind} रद्द किया", "updated_at": db.now()})
        return db.get("jobs", job["id"])
    if others:
        db.update(c, "projects", pid, {"status_note": f"{kind} रद्द किया — बाकी काम चल रहा है", "updated_at": db.now()})
        return db.get("jobs", job["id"])
    from . import autopilot_flow as apf
    if apf.active(p) and kind in ("prepare", "transcribe", "autocut", "render", "shorts_plan"):
        apf.fail(c, pid, apf.state(p).get("stage") or kind, "आपने रद्द किया", "“Autopilot फिर चलाएँ” दबाएँ, या खुद edit करें")
        return db.get("jobs", job["id"])
    if kind in ("render", "matte", "montage", "montage_plan") and p.get("edl"):
        set_status(c, pid, "review_cuts", note or f"{'montage' if kind.startswith('montage') else kind} रद्द किया — editing वैसी ही है")
    elif kind in ("render", "montage", "montage_plan") and (p.get("meta") or {}).get("duration"):
        set_status(c, pid, "review_cuts", f"{kind} रद्द किया")
    elif kind in ("transcribe", "autocut") and p.get("transcript") and p.get("edl"):
        set_status(c, pid, "review_cuts", f"{kind} रद्द किया — पुराना transcript रखा है")
    elif kind == "autocut" and p.get("transcript"):
        db.update(c, "projects", pid, {"edl": autocut.build_edl(p["transcript"], float((p.get("meta") or {}).get("duration") or 0)),
                                       "updated_at": db.now()})
        set_status(c, pid, "review_cuts", "autocut रद्द किया — बिना कट के editor खुला है")
    else:
        set_status(c, pid, "failed", f"{kind} रद्द किया — “फिर से चलाएँ” या दोबारा upload करें")
    return db.get("jobs", job["id"])


def queue_position(c, job: dict) -> int | None:
    """1-based place of a queued job among the jobs a worker of its kind would take before it."""
    if job.get("status") != "queued":
        return None
    mine_slow = 1 if job["kind"] in ("render", "montage", "matte", "dub") else 0
    ahead = c.execute(
        "SELECT COUNT(*) FROM jobs WHERE status = 'queued' AND id != ? AND (run_after IS NULL OR run_after <= ?) AND ("
        " (CASE WHEN kind IN ('render','montage','matte','dub') THEN 1 ELSE 0 END) < ? OR "
        " ((CASE WHEN kind IN ('render','montage','matte','dub') THEN 1 ELSE 0 END) = ? AND created_at < ?))",
        (job["id"], db.now(), mine_slow, mine_slow, job["created_at"])).fetchone()[0]
    return int(ahead) + 1


def add_asset(c, project_id: str, kind: str, rel_path: str, *, label: str | None = None,
              mime: str | None = None, meta: dict | None = None) -> dict:
    a = {"id": db.new_id(), "project_id": project_id, "kind": kind, "label": label,
         "path": rel_path, "size": storage.file_size(rel_path),
         "mime": mime or storage.guess_mime(rel_path), "meta": meta or {},
         "archived": False, "created_at": db.now()}
    db.insert(c, "assets", a)
    return a


def replace_assets(c, project_id: str, kind: str, label: str | None = None,
                   keep_path: str | None = None) -> None:
    """Drop older files of this kind (e.g. a previous render for the same preset).
    A file at `keep_path` is the one being added — never delete it from disk."""
    q = "SELECT * FROM assets WHERE project_id = ? AND kind = ?"
    args: list[Any] = [project_id, kind]
    if label:
        q += " AND label = ?"
        args.append(label)
    for a in db.rows(c.execute(q, args)):
        if a["path"] != keep_path:
            try:
                storage.abs_path(a["path"]).unlink(missing_ok=True)
            except (ValueError, OSError):
                pass
        c.execute("DELETE FROM assets WHERE id = ?", (a["id"],))


def asset_of(project_id: str, kind: str, label: str | None = None) -> dict | None:
    q = "SELECT * FROM assets WHERE project_id = ? AND kind = ?"
    args: list[Any] = [project_id, kind]
    if label:
        q += " AND label = ?"
        args.append(label)
    return db.row(db.conn().execute(q + " ORDER BY created_at DESC LIMIT 1", args).fetchone())


def start_pipeline(c, project: dict, merge: bool = False) -> dict:
    """Called when the upload finished: inspect, clean audio, make preview.
    merge=True joins the project's clips into one recording first."""
    c.execute("UPDATE jobs SET status='cancelled', finished_at=? WHERE project_id=? AND status='queued'",
              (db.now(), project["id"]))
    db.update(c, "projects", project["id"], {"transcript": None, "edl": None})
    set_status(c, project["id"], "preparing", "clips जोड़े जा रहे हैं" if merge else "फ़ाइल जाँची जा रही है")
    if (project.get("settings") or {}).get("autopilot"):
        from . import autopilot_flow
        autopilot_flow.begin(c, db.get("projects", project["id"]) or project)
        autopilot_flow.enter(c, project["id"], "prepare", "clips जोड़े जा रहे हैं" if merge else "")
    return queue.enqueue(c, project["id"], "prepare", {"merge": merge})


def project_channel(project: dict) -> dict:
    """The channel row a project belongs to (or the workspace's first channel)."""
    row = None
    if project.get("channel_id"):
        row = db.get("channels", project["channel_id"])
    if row is None:
        row = db.row(db.conn().execute("SELECT * FROM channels WHERE workspace_id = ? ORDER BY created_at LIMIT 1",
                                       (project["workspace_id"],)).fetchone())
    return row or {}


def transcribe_payload(project: dict, part: dict | None = None) -> dict:
    """Language + the channel's vocabulary (prompt + learned corrections) for the transcriber.

    part ({"start", "end"} or {"segments": [...]}, see POST /retranscribe) → a one-line job:
    payload.core = the chosen window, payload.range = core ± 0.3 s (the audio that is heard),
    payload.alternatives = other readings to offer (default 2)."""
    from .engine import retranscribe, vocab
    ch = project_channel(project)
    st = ch.get("settings") or {}
    lang = project.get("language", "hi")
    pl = {"language": lang, "prompt": vocab.prompt(lang, st), "fixes": st.get("vocab_fixes") or {},
          "context": " ".join(x for x in [ch.get("niche") or "", project.get("title") or ""] if x)[:200],
          "polish": st.get("llm_polish", True)}
    part = part or {}
    if part.get("model"):
        if str(part["model"]) not in WHISPER_MODELS:
            raise ValueError(f"model इनमें से चुनें: {', '.join(WHISPER_MODELS)}")
        pl["model"] = str(part["model"])
    win = retranscribe.part_window(project.get("transcript"), part)
    if win:
        dur = float((project.get("meta") or {}).get("duration") or 0) or win[1] + retranscribe.PAD
        pl.update(core=list(win), range=[round(max(0.0, win[0] - retranscribe.PAD), 3), round(min(dur, win[1] + retranscribe.PAD), 3)],
                  alternatives=max(0, min(3, int(part.get("alternatives", 2) or 0))), polish=False)
    else:
        pl["retranscribe"] = bool(project.get("transcript"))
    return pl


WHISPER_MODELS = ("large-v3", "large-v3-turbo", "turbo", "large-v2", "medium", "small", "base", "stub")


def finish_transcript(tr: dict, payload: dict) -> dict:
    """Server-side clean-up of a transcribe result: repaired word timings, and the channel's
    learned word fixes when the worker did not apply them (the GPU worker never does)."""
    from .engine import vocab, wordfix
    alts = tr.get("alts")
    tr = wordfix.clean_transcript(tr) or {"segments": []}
    if "fixes_applied" not in tr and payload.get("fixes"):
        tr, n = vocab.apply_fixes(tr, payload["fixes"])
        for a in alts or []:
            vocab.apply_fixes({"segments": [a]}, payload["fixes"])
            a["text"] = " ".join(w.get("w", "") for w in a.get("words") or [])
        tr["fixes_applied"] = n
    if alts is not None:
        tr["alts"] = alts
    return tr


def transcript_for_save(current: dict | None, incoming: dict) -> dict | None:
    """What to store when the editor saves a transcript (None = it is older than a re-transcribe)."""
    from .engine import retranscribe
    return retranscribe.reconcile(current, incoming)


def booked_times(workspace_id: str, channel_id: str | None) -> dict:
    """Times already taken by scheduled posts of this channel, per schedule lane."""
    from datetime import datetime, timezone
    from .engine import schedule as sch
    out: dict = {}
    rows = db.rows(db.conn().execute(
        "SELECT p.platform, p.payload, a.label FROM publications p LEFT JOIN connections cn ON cn.id = p.connection_id "
        "LEFT JOIN assets a ON a.id = p.asset_id WHERE p.workspace_id = ? AND (cn.channel_id = ? OR ? IS NULL) "
        "AND p.status IN ('queued','running','scheduled','done')", (workspace_id, channel_id, channel_id)))
    now = datetime.now(timezone.utc)
    for r in rows:
        pl = r.get("payload") or {}
        t = sch._parse(pl.get("when") or pl.get("publish_at") or pl.get("scheduled_at"))
        if t and t > now:
            out.setdefault(sch.lane(r["platform"], r.get("label") or ""), []).append(t)
    return out


def schedule_plan(project: dict, items: list[dict]) -> list[dict]:
    """Give every publish-plan item a posting time from the channel's slots (if auto scheduling is on)."""
    from .engine import schedule as sch
    ch = project_channel(project)
    s = sch.settings_of(ch.get("settings") or {})
    if not s.get("auto") or not items:
        return items
    return sch.assign(items, s, booked=booked_times(project["workspace_id"], ch.get("id")))


def autopilot_plan(project: dict, c=None) -> dict:
    """Autopilot's render settings for this project, using its channel's brand kit and library
    (only library files that really exist — a missing music/sticker file is skipped, not a crash)."""
    from .autopilot_flow import channel_and_library
    ch_settings, lib = channel_and_library(project, c)
    return autopilot.plan(project, ch_settings, lib)


def after_job(c, job: dict, result: dict) -> None:
    """Move the project to its next step once a job reports success."""
    pid = job["project_id"]
    project = db.get("projects", pid)
    if project is None:
        return
    kind = job["kind"]
    from . import autopilot_flow as apf
    ap_on = apf.active(project)

    if kind == "prepare":
        meta = {**project.get("meta", {}), **result.get("meta", {})}
        if result.get("clips") is not None:
            meta["clips"] = result["clips"]
        db.update(c, "projects", pid, {"meta": meta, "updated_at": db.now()})
        for f in result.get("files", []):
            replace_assets(c, pid, f["kind"], keep_path=f["path"])
            add_asset(c, pid, f["kind"], f["path"], mime=f.get("mime"), meta=f.get("meta"))
        skip = bool((project.get("settings") or {}).get("skip_transcript")) and meta.get("has_audio")
        preset_tr = meta.pop("transcript_preset", None)
        if preset_tr and preset_tr.get("segments"):
            # a 3D explainer / scripted video: the words are known already — captions without Whisper
            db.update(c, "projects", pid, {"meta": meta, "transcript": preset_tr,
                                           "edl": autocut.build_edl({"segments": []}, float(meta.get("duration") or 0)), "updated_at": db.now()})
            if ap_on:
                apf.enter(c, pid, "autocut", "script से transcript")
                queue.enqueue(c, pid, "autocut", {"options": project.get("settings", {}).get("autocut", {})})
            else:
                set_status(c, pid, "review_cuts", "3D explainer तैयार — captions script से; render करें")
        elif (project.get("settings") or {}).get("as_is"):
            # a finished video opened for more editing (a montage → full editor): keep every frame, no auto-cut, no Whisper
            meta["transcript_skipped"] = True
            db.update(c, "projects", pid, {"meta": meta, "transcript": dict(SKIPPED_TRANSCRIPT),
                                           "edl": autocut.build_edl({"segments": []}, float(meta.get("duration") or 0)), "updated_at": db.now()})
            set_status(c, pid, "review_cuts", "तैयार — text, sticker, sound, B-roll, effect जो चाहें जोड़ें")
        elif skip:
            # "Transcript छोड़ें": no speech-to-text — cuts from silence + scene changes, captions/AI text later on request
            meta["transcript_skipped"] = True
            db.update(c, "projects", pid, {"meta": meta, "transcript": dict(SKIPPED_TRANSCRIPT), "updated_at": db.now()})
            set_status(c, pid, "cutting", "transcript छोड़ा — चुप्पी और scene से कट ढूँढे जा रहे हैं")
            if ap_on:
                apf.warn(c, pid, "transcript नहीं है — captions, text-edit, Shorts और AI title/description बाद में «Transcript बनाएँ» से")
                apf.enter(c, pid, "autocut", "transcript छोड़ा — चुप्पी/scene से कट")
            queue.enqueue(c, pid, "autocut", {"options": project.get("settings", {}).get("autocut", {}), "visual": True})
        elif meta.get("has_audio"):
            set_status(c, pid, "transcribing", "transcript बन रहा है (GPU worker)")
            if ap_on:
                apf.enter(c, pid, "transcribe", f"{round(float(meta.get('duration') or 0) / 60, 1)} मिनट की recording")
            queue.enqueue(c, pid, "transcribe", transcribe_payload(project))
        else:
            # no speech → nothing to cut or caption; go straight to review (autopilot: straight to the edit)
            db.update(c, "projects", pid, {"transcript": {"segments": [], "text": ""},
                                           "edl": autocut.build_edl({"segments": []}, float(meta.get("duration") or 0)),
                                           "updated_at": db.now()})
            if ap_on:
                apf.no_speech(c, db.get("projects", pid))
            else:
                set_status(c, pid, "review_cuts", "कोई आवाज़ नहीं मिली — सीधे render करें")

    elif kind == "transcribe":
        from .engine import retranscribe
        pl = job.get("payload") or {}
        tr = finish_transcript(result.get("transcript") or {}, pl)
        cur = project.get("transcript") or None
        if pl.get("range"):
            # one line re-heard: replace only the words inside the chosen window
            core = pl.get("core") or pl["range"]
            merged = retranscribe.splice_window(cur, core, tr.get("segments"), tr.get("alts"))
            merged = retranscribe.bump(merged, cur, {"range": [float(core[0]), float(core[1])], "at": db.now()})
            n = sum(1 for sg in tr.get("segments") or [] for w in sg.get("words") or []
                    if float(core[0]) <= (w["start"] + w["end"]) / 2 <= float(core[1]))
            db.update(c, "projects", pid, {"transcript": merged, "updated_at": db.now(),
                                           "status_note": f"line दोबारा बनी ✓ ({n} शब्द)" if n else "line में कोई शब्द नहीं सुनाई दिया"})
            return
        tr = retranscribe.bump(tr, cur if not (cur or {}).get("skipped") else None, {"full": True, "at": db.now()})
        changes = {"transcript": tr, "updated_at": db.now()}
        if tr.get("language"):
            changes["language"] = tr["language"]  # detected when the project was set to auto
        if pl.get("later"):
            # "Transcript बाद में बनाएँ": the words arrive, everything else (cuts, overlays, music, status) stays as it is
            meta = {**(project.get("meta") or {})}
            meta.pop("transcript_skipped", None)
            nw = sum(len(s_.get("words") or []) for s_ in tr.get("segments") or [])
            changes.update(meta=meta, status_note=f"transcript बन गया ✓ ({nw} शब्द) — captions और text-edit अब उपलब्ध"
                           if nw else "transcript बना, पर कोई बोला हुआ शब्द नहीं मिला")
            db.update(c, "projects", pid, changes)
            return
        db.update(c, "projects", pid, changes)
        again = bool(pl.get("retranscribe")) and bool(project.get("edl"))
        set_status(c, pid, "cutting", "नए transcript से कट ढूँढे जा रहे हैं (आपके manual कट रहेंगे)" if again else "कट ढूँढे जा रहे हैं")
        if ap_on and not again:
            nw = sum(len(s_.get("words") or []) for s_ in tr.get("segments") or [])
            apf.enter(c, pid, "autocut", f"{nw} शब्द मिले" if nw else "कोई बोला हुआ शब्द नहीं मिला")
        queue.enqueue(c, pid, "autocut", {"options": project.get("settings", {}).get("autocut", {}),
                                          **({"retranscribe": True} if again else {})})

    elif kind == "autocut":
        edl = result.get("edl") or {}
        if (job.get("payload") or {}).get("retranscribe"):
            # transcript was rebuilt: keep the creator's manual cuts and switched-off cuts, no autopilot render
            from .engine import retranscribe
            edl = retranscribe.carry_cut_choices(project.get("edl"), edl)
            db.update(c, "projects", pid, {"edl": edl, "updated_at": db.now()})
            st = edl.get("stats", {})
            set_status(c, pid, "review_cuts", f"transcript दोबारा बना ✓ · {st.get('cuts', 0)} कट"
                       + (f" ({st['kept_manual']} manual रखे)" if st.get("kept_manual") else "") + " — जाँचें")
            return
        upd = {"edl": edl, "updated_at": db.now()}
        if result.get("scenes") is not None:
            # transcript-free cut: scene changes become timeline markers (output time) + meta.scenes (source time)
            from .engine import markers as mk
            scenes = [s for s in result["scenes"] if isinstance(s, dict)][:200]
            keep = autocut.keep_segments(edl)
            to_out = _to_out(keep)
            marks = [{"id": f"sc{i + 1}", "t": round(t, 3), "label": f"Scene {i + 1}", "kind": "note", "color": "#5FB3F2"}
                     for i, t in enumerate(t for t in (to_out(float(s["t"])) for s in scenes) if t is not None)][:60]
            settings = {**(project.get("settings") or {})}
            rs = {**(settings.get("render") or {})}
            old = [m for m in mk.clean(rs.get("markers")) if not str(m["id"]).startswith("sc")]
            rs["markers"] = old + marks
            settings["render"] = rs
            upd.update(meta={**(project.get("meta") or {}), "scenes": scenes}, settings=settings)
        db.update(c, "projects", pid, upd)
        st = edl.get("stats", {})
        if ap_on:
            apf.plan_and_render(c, db.get("projects", pid))
        else:
            set_status(c, pid, "review_cuts",
                       f"{st.get('cuts', 0)} कट सुझाए, {st.get('removed_seconds', 0)}s हटेंगे — जाँचें")
            notify.on_event("review_cuts", project)

    elif kind == "shorts_plan":
        meta = {**project.get("meta", {}), "shorts": result.get("clips") or []}
        if ap_on and (job.get("payload") or {}).get("autopilot"):
            db.update(c, "projects", pid, {"meta": meta, "updated_at": db.now()})
            apf.on_shorts_plan(c, pid, meta["shorts"])
            return
        n_auto = int(meta.pop("shorts_render_after_plan", 0) or 0)
        db.update(c, "projects", pid, {"meta": meta, "updated_at": db.now(),
                                       "status_note": f"{len(meta['shorts'])} Shorts सुझाए — Shorts tab में देखें"})
        if n_auto and meta["shorts"]:
            clips = [{k: sc.get(k) for k in ("id", "start", "end", "title", "hook")} for sc in meta["shorts"][:n_auto]]
            try:
                request_shorts_render(c, db.get("projects", pid), clips, {})
            except ValueError:
                pass
        notify.on_event("shorts", project, str(len(meta["shorts"])))

    elif kind == "publish":
        pub_id = job["payload"].get("publication_id")
        if pub_id:
            db.update(c, "publications", pub_id, {"status": "done", "remote_id": result.get("remote_id"),
                                                  "url": result.get("url"), "error": result.get("warning"),
                                                  "finished_at": db.now()})
        conn_id = db.get("publications", pub_id)["connection_id"] if pub_id else None
        if result.get("secrets") and conn_id:  # refreshed OAuth tokens
            db.update(c, "connections", conn_id, {"secrets": result["secrets"], "updated_at": db.now()})
        if conn_id and result.get("reauth") is not None:  # old grant without force-ssl/analytics → Settings shows "reconnect"
            cn = db.get("connections", conn_id)
            if cn and bool((cn.get("meta") or {}).get("needs_reauth")) != bool(result["reauth"]):
                db.update(c, "connections", conn_id, {"meta": {**(cn.get("meta") or {}), "needs_reauth": bool(result["reauth"])}})
        if pub_id and result.get("chain") is not None:  # what the after-upload steps did (shown in the UI)
            pub = db.get("publications", pub_id)
            db.update(c, "publications", pub_id, {"payload": {**(pub.get("payload") or {}), "chain": result["chain"]}})
        db.update(c, "projects", pid, {"status_note": f"{job['payload'].get('platform')} पर publish हुआ", "updated_at": db.now()})
        if job["payload"].get("platform") == "youtube" and not job["payload"].get("dry_run") and result.get("url"):
            # the API can't pin comments or add end screens → a WhatsApp checklist for the human steps
            from .publish import youtube as _yt
            pl = job["payload"].get("payload") or {}
            notify.send(_yt.checklist(result["url"], title=pl.get("title") or project.get("title", ""),
                                      chain={"done": result.get("chain") or {}}, first_comment=pl.get("first_comment"),
                                      video_id=result.get("remote_id"), warnings=result.get("warnings")))
        else:
            notify.on_event("published", project, f"{job['payload'].get('platform')}: {result.get('url') or ''}")

    elif kind == "matte":
        for f in result.get("files", []):
            replace_assets(c, pid, "alpha", keep_path=f["path"])
            add_asset(c, pid, "alpha", f["path"], mime=f.get("mime"), meta=f.get("meta"))
        db.update(c, "projects", pid, {"status_note": "cutout तैयार — Body effects लगाएँ", "updated_at": db.now()})
        # if a render is waiting on the cutout, start it now
        pend = (project.get("meta") or {}).get("render_after_matte")
        if pend:
            meta = {k: v for k, v in project["meta"].items() if k != "render_after_matte"}
            db.update(c, "projects", pid, {"meta": meta})
            try:
                request_render(c, db.get("projects", pid), pend)
            except ValueError:
                pass

    elif kind == "matte_lib":
        # cutout of a library clip ("सिर्फ़ इंसान" overlay) — see cutout.py
        from . import cutout
        cutout.after_lib(c, job, result)
        pend = ((db.get("projects", pid) or {}).get("meta") or {}).get("render_after_matte")
        if pend and not c.execute("SELECT COUNT(*) FROM jobs WHERE project_id = ? AND kind IN ('matte','matte_lib') "
                                  "AND status IN ('queued','running') AND id != ?", (pid, job["id"])).fetchone()[0]:
            p2 = db.get("projects", pid)
            db.update(c, "projects", pid, {"meta": {k: v for k, v in p2["meta"].items() if k != "render_after_matte"}})
            try:
                request_render(c, db.get("projects", pid), pend)
            except ValueError:
                pass

    elif kind == "explainer":
        # Character Studio storyboard → a normal project: the backgrounds video is the recording, the
        # dialogue is its transcript (captions work at once), every character a transparent overlay clip
        meta = {**project.get("meta", {}), **result.get("meta", {})}
        for f in result.get("files", []):
            replace_assets(c, pid, f["kind"], keep_path=f["path"])
            add_asset(c, pid, f["kind"], f["path"], mime=f.get("mime"), meta=f.get("meta"))
        from .api.library import _probe_meta
        st = project.get("settings", {})
        rs = {**DEFAULT_RENDER, **(st.get("render") or {})}
        eff = {**DEFAULT_EFFECTS, **(rs.get("effects") or {})}
        broll = [b for b in (eff.get("broll") or []) if not (isinstance(b, dict) and b.get("char"))]
        for i, ov in enumerate(result.get("overlays") or []):
            src = storage.abs_path(ov["path"])
            if not src.exists():
                continue
            item_id = db.new_id()
            rel = str(Path(f"ws_{project['workspace_id']}") / "library" / "broll" / f"{item_id[:8]}_{storage.safe_name(src.name)}")
            dst = storage.ensure_parent(rel)
            shutil.move(str(src), str(dst))
            ch = ov.get("char") or {}
            db.insert(c, "library", {"id": item_id, "workspace_id": project["workspace_id"], "kind": "broll", "name": f"{ov.get('name') or 'पात्र'} · scene {int(ch.get('scene', 0)) + 1}",
                                     "path": rel, "size": dst.stat().st_size, "mime": "video/webm",
                                     "meta": {**_probe_meta(dst, "broll"), "alpha": True, "char": ch, "project_id": pid},
                                     "created_by": project.get("created_by"), "created_at": db.now(), "tags": "character", "source": "characters", "license": "own"})
            broll.append({"_id": f"char_{i}", "id": item_id, "start": float(ov["start"]), "end": float(ov["end"]), "fit": "free",
                          "x": float(ov["x"]), "y": float(ov["y"]), "scale": float(ov["scale"]), "opacity": 1, "rotate": 0, "anim": "none",
                          "fade": False, "track": 1 + (i % 3), "char": {k: ch.get(k) for k in ("profile", "base", "scene")}, "name": ov.get("name")})
        eff["broll"] = broll
        rs["effects"] = eff
        rs["burn_captions"] = True
        presets = (meta.get("storyboard") or {}).get("preset")
        if presets:
            rs["presets"] = [presets]
        tr = result.get("transcript") or {"segments": [], "text": ""}
        db.update(c, "projects", pid, {"meta": meta, "transcript": tr,
                                       "edl": autocut.build_edl({"segments": []}, float(meta.get("duration") or result.get("duration") or 0)),
                                       "settings": {**st, "render": rs, "skip_transcript": False}, "updated_at": db.now()})
        n = len(tr.get("segments") or [])
        if (job.get("payload") or {}).get("auto_render"):
            try:
                request_render(c, db.get("projects", pid), rs)
                return
            except ValueError as e:
                set_status(c, pid, "review_cuts", f"explainer तैयार ({n} lines) — render नहीं चला: {e}")
                return
        set_status(c, pid, "review_cuts", f"explainer तैयार · {len(result.get('overlays') or [])} character clips · {n} lines — editor में देखें, फिर render")
        notify.on_event("review_cuts", project)

    elif kind == "compress":
        # the compressed file becomes a library video next to the original (which is untouched)
        f = (result.get("files") or [{}])[0]
        if f.get("path"):
            from .api.library import _probe_meta
            src = storage.abs_path(f["path"])
            pl = job.get("payload") or {}
            tag = f"{pl.get('target_mb'):g} MB" if pl.get("target_mb") else "HQ"
            base = (pl.get("name") or "video").rsplit(".", 1)[0]
            item_id = db.new_id()
            rel = str(Path(f"ws_{project['workspace_id']}") / "library" / "broll" / f"{item_id[:8]}_{storage.safe_name(src.name)}")
            dst = storage.ensure_parent(rel)
            shutil.move(str(src), str(dst))
            item = {"id": item_id, "workspace_id": project["workspace_id"], "kind": "broll", "name": f"{base} ({tag})"[:120], "path": rel,
                    "size": dst.stat().st_size, "mime": storage.guess_mime(rel),
                    "meta": {**_probe_meta(dst, "broll"), "compressed": {k: v for k, v in result.items() if k != "files"},
                             "compressed_from": pl.get("library_id") or pl.get("asset_id")},
                    "created_by": pl.get("user_id"), "created_at": db.now(), "tags": "compressed", "source": "compress", "license": "own"}
            db.insert(c, "library", item)
            db.update(c, "jobs", job["id"], {"result": {**result, "library_id": item_id}})
        return

    elif kind == "stems":
        # voice isolation finished: a project gets two files next to its recording; a library sound gets two new items
        pl = job.get("payload") or {}
        info = {"method": result.get("method"), "duration": result.get("duration"), "cost": result.get("cost"), "note": result.get("note") or "", "at": db.now()}
        if pl.get("library_id"):
            from .api.library import _probe_meta
            src_item = db.get("library", pl["library_id"]) or {}
            base = (src_item.get("name") or "audio").rsplit(".", 1)[0][:90]
            made = {}
            for f in result.get("files") or []:
                part = "voice" if f["kind"] == "stem_voice" else "music"
                lib_kind = "sfx" if part == "voice" else "music"
                src = storage.abs_path(f["path"])
                item_id = db.new_id()
                rel = str(Path(f"ws_{project['workspace_id']}") / "library" / lib_kind / f"{item_id[:8]}_{part}.m4a")
                dst = storage.ensure_parent(rel)
                shutil.move(str(src), str(dst))
                db.insert(c, "library", {"id": item_id, "workspace_id": project["workspace_id"], "kind": lib_kind,
                                         "name": f"{base} — {'सिर्फ़ आवाज़' if part == 'voice' else 'सिर्फ़ music'}"[:120], "path": rel,
                                         "size": dst.stat().st_size, "mime": "audio/mp4",
                                         "meta": {**_probe_meta(dst, lib_kind), "stems": {**info, "part": part, "from": pl["library_id"]}},
                                         "created_by": pl.get("user_id"), "created_at": db.now(), "tags": f"stems,{part}",
                                         "source": "stems", "license": src_item.get("license") or "own",
                                         "scope": src_item.get("scope") or "ws"})
                made[part] = item_id
            db.update(c, "jobs", job["id"], {"result": {**result, "library_ids": made}})
            return
        for f in result.get("files") or []:
            replace_assets(c, pid, f["kind"], keep_path=f["path"])
            add_asset(c, pid, f["kind"], f["path"], mime=f.get("mime"), meta=info)
        meta = {**(project.get("meta") or {}), "stems": info}
        db.update(c, "projects", pid, {"meta": meta, "updated_at": db.now()})
        return

    elif kind == "char3d":
        # a 3D character clip (VP9 + alpha) becomes a library B-roll — place it on any overlay track in the editor
        files = result.get("files") or []
        f = next((x for x in files if x.get("kind") == "char3d"), None)
        if f and f.get("path"):
            from .api.library import _probe_meta
            src = storage.abs_path(f["path"])
            pl = job.get("payload") or {}
            item_id = db.new_id()
            rel = str(Path(f"ws_{project['workspace_id']}") / "library" / "broll" / f"{item_id[:8]}_{storage.safe_name(src.name)}")
            dst = storage.ensure_parent(rel)
            shutil.move(str(src), str(dst))
            thumb = None
            pf = next((x for x in files if x.get("kind") == "char3d_poster"), None)
            if pf and pf.get("path"):
                trel = str(Path(f"ws_{project['workspace_id']}") / "library" / "broll" / f"{item_id[:8]}_poster.png")
                shutil.move(str(storage.abs_path(pf["path"])), str(storage.ensure_parent(trel)))
                thumb = trel
            meta = {**_probe_meta(dst, "broll"), "char3d": {k: v for k, v in pl.items() if k in ("profile", "animation", "lines", "scene", "camera")},
                    "alpha": bool(result.get("alpha")), "duration": result.get("duration"), "visemes": result.get("visemes"), **({"thumb": thumb} if thumb else {})}
            item = {"id": item_id, "workspace_id": project["workspace_id"], "kind": "broll", "name": f"3D · {pl.get('name') or 'character'}"[:120], "path": rel,
                    "size": dst.stat().st_size, "mime": storage.guess_mime(rel), "meta": meta, "created_by": pl.get("user_id"), "created_at": db.now(),
                    "tags": "3d,character" + (",lipsync" if pl.get("lines") else ""), "source": "chars3d", "license": "own"}
            db.insert(c, "library", item)
            db.update(c, "jobs", job["id"], {"result": {**result, "library_id": item_id}})
        return

    elif kind in ("lottie", "manim"):
        files = result.get("files") or []
        f = next((x for x in files if x.get("kind") == kind), None)
        if f and f.get("path"):
            from .api.library import _probe_meta
            pl = job.get("payload") or {}
            src = storage.abs_path(f["path"])
            item_id = db.new_id()
            base = Path(f"ws_{project['workspace_id']}") / "library" / "broll"
            rel = str(base / f"{item_id[:8]}_{storage.safe_name(src.name)}")
            dst = storage.ensure_parent(rel)
            shutil.move(str(src), str(dst))
            alpha = True if kind == "lottie" else bool(result.get("alpha"))
            meta = {**_probe_meta(dst, "broll"), "alpha": alpha,
                    kind: {k: pl.get(k) for k in (("starter", "library_id", "texts", "font", "tint") if kind == "lottie" else ("template", "title", "theme", "size"))}}
            pf = next((x for x in files if x.get("kind") == f"{kind}_poster"), None)
            if pf and pf.get("path"):
                trel = str(base / f"{item_id[:8]}_poster.png")
                shutil.move(str(storage.abs_path(pf["path"])), str(storage.ensure_parent(trel)))
                meta["thumb"] = trel
            name = f"✨ {pl.get('name') or 'Lottie'} (पारदर्शी)" if kind == "lottie" else f"📊 {pl.get('name') or 'Chart'}" + (" (पारदर्शी)" if alpha else "")
            db.insert(c, "library", {"id": item_id, "workspace_id": project["workspace_id"], "kind": "broll", "name": name[:120],
                                     "path": rel, "size": dst.stat().st_size, "mime": "video/webm" if alpha else "video/mp4", "meta": meta,
                                     "created_by": pl.get("user_id"), "created_at": db.now(),
                                     "tags": "lottie,overlay,sticker" if kind == "lottie" else "chart,manim,explainer", "source": kind, "license": "own", "scope": "ws"})
            db.update(c, "jobs", job["id"], {"result": {**result, "library_id": item_id}})
        return

    elif kind in ("audiogram", "multicam"):
        f = next((x for x in (result.get("files") or []) if x.get("kind") == kind), None)
        if f and f.get("path"):
            from .api.library import _probe_meta
            pl = job.get("payload") or {}
            src_item = db.get("library", pl.get("library_id") or "") or {}
            src = storage.abs_path(f["path"])
            item_id = db.new_id()
            rel = str(Path(f"ws_{project['workspace_id']}") / "library" / "broll" / f"{item_id[:8]}_{kind}.mp4")
            dst = storage.ensure_parent(rel)
            shutil.move(str(src), str(dst))
            if kind == "multicam":
                src_item = db.get("library", (pl.get("library_ids") or [""])[0]) or {}
                name = f"🎥 Multicam ({len(pl.get('library_ids') or [])} cameras) — " + (src_item.get("name") or "video").rsplit(".", 1)[0][:80]
            else:
                name = "🎧 " + (pl.get("title") or (src_item.get("name") or "audio").rsplit(".", 1)[0]).replace("|", " ")[:100]
            db.insert(c, "library", {"id": item_id, "workspace_id": project["workspace_id"], "kind": "broll", "name": name[:120], "path": rel,
                                     "size": dst.stat().st_size, "mime": "video/mp4", "meta": _probe_meta(dst, "broll"),
                                     "created_by": pl.get("user_id"), "created_at": db.now(), "tags": "audiogram,podcast" if kind == "audiogram" else "multicam,podcast", "source": kind,
                                     "license": src_item.get("license") or "own", "scope": src_item.get("scope") or "ws"})
            db.update(c, "jobs", job["id"], {"result": {**result, "library_id": item_id}})
        return

    elif kind == "cloudai":
        f = next((x for x in (result.get("files") or []) if x.get("kind") == "cloudai"), None)
        if f and f.get("path"):
            from .api.library import _probe_meta
            pl = job.get("payload") or {}
            src_item = db.get("library", pl.get("library_id") or "") or {}
            src = storage.abs_path(f["path"])
            three = result.get("op") == "image3d"
            lib_kind = "3d_model" if three else "broll"
            item_id = db.new_id()
            fname = "model.glb" if three else storage.safe_name(src.name)
            rel = str(Path(f"ws_{project['workspace_id']}") / "library" / lib_kind / f"{item_id[:8]}_{fname}")
            dst = storage.ensure_parent(rel)
            shutil.move(str(src), str(dst))
            base = (src_item.get("name") or "file").rsplit(".", 1)[0][:90]
            ext_op = result.get("op") == "extend"
            sam = result.get("op") == "sam3"
            name = f"{base} (TRELLIS 3D)" if three else (f"{base} — AI extend" if ext_op else
                                                         f"✂ {pl.get('prompt') or 'object'} — {base}" + (" (पारदर्शी)" if result.get("alpha") else "") if sam
                                                         else f"{base} — lip-sync")
            db.insert(c, "library", {"id": item_id, "workspace_id": project["workspace_id"], "kind": lib_kind, "name": name[:120], "path": rel,
                                     "size": dst.stat().st_size, "mime": "model/gltf-binary" if three else ("video/webm" if sam and result.get("alpha") else "video/mp4"),
                                     "meta": {} if three else {**_probe_meta(dst, "broll"), **({"alpha": True} if sam and result.get("alpha") else {})}, "created_by": pl.get("user_id"), "created_at": db.now(),
                                     "tags": "3d,glb,trellis" if three else ("ai-extend,wan" if ext_op else ("sam3,cutout,overlay" if sam else "lipsync,latentsync")), "source": "cloudai",
                                     "license": src_item.get("license") or "own", "scope": src_item.get("scope") or "ws"})
            db.update(c, "jobs", job["id"], {"result": {**result, "library_id": item_id}})
        return

    elif kind == "scenes":
        # shots found: remembered on the source item; with "split", every shot becomes a B-roll clip of its own
        pl = job.get("payload") or {}
        src_item = db.get("library", pl.get("library_id") or "")
        made = []
        if src_item:
            meta = {**(src_item.get("meta") or {}), "scenes": result.get("scenes") or []}
            db.update(c, "library", src_item["id"], {"meta": meta})
            from .api.library import _probe_meta
            base = (src_item.get("name") or "video").rsplit(".", 1)[0][:90]
            for i, f in enumerate(result.get("files") or []):
                src = storage.abs_path(f["path"])
                item_id = db.new_id()
                rel = str(Path(f"ws_{project['workspace_id']}") / "library" / "broll" / f"{item_id[:8]}_{storage.safe_name(src.name)}")
                dst = storage.ensure_parent(rel)
                shutil.move(str(src), str(dst))
                db.insert(c, "library", {"id": item_id, "workspace_id": project["workspace_id"], "kind": "broll", "name": f"{base} — shot {i + 1}"[:120],
                                         "path": rel, "size": dst.stat().st_size, "mime": "video/mp4",
                                         "meta": {**_probe_meta(dst, "broll"), "scene_of": src_item["id"], "scene": {"start": f.get("start"), "end": f.get("end")}},
                                         "created_by": pl.get("user_id"), "created_at": db.now(), "tags": "scene,shot", "source": "scenes",
                                         "license": src_item.get("license") or "own", "scope": src_item.get("scope") or "ws"})
                made.append(item_id)
        db.update(c, "jobs", job["id"], {"result": {**result, "library_ids": made}})
        return

    elif kind in ("photoai", "enhance"):
        # a cleaned / enlarged photo, or an enhanced video → a new Library item next to the original
        f = next((x for x in (result.get("files") or []) if x.get("kind") == kind), None)
        if f and f.get("path"):
            from .api.library import _probe_meta
            pl = job.get("payload") or {}
            src_item = db.get("library", pl.get("library_id") or "") or {}
            src = storage.abs_path(f["path"])
            lib_kind = "image" if kind == "photoai" else ("sticker" if (pl := job.get("payload") or {}).get("op") == "gif" else "broll")
            item_id = db.new_id()
            rel = str(Path(f"ws_{project['workspace_id']}") / "library" / lib_kind / f"{item_id[:8]}_{storage.safe_name(src.name)}")
            dst = storage.ensure_parent(rel)
            shutil.move(str(src), str(dst))
            op = pl.get("op") or kind
            label = {"cutout": "बिना background", "erase": "साफ़ किया", "upscale": f"{pl.get('scale') or 2}× बड़ा",
                     "smooth": "smooth 60fps", "slowmo": f"{pl.get('factor') or 2}× slow-mo", "gif": "GIF"}.get(op, op)
            if kind == "enhance" and op == "upscale":
                label = f"HD {result.get('width')}×{result.get('height')}"
            base = (src_item.get("name") or "file").rsplit(".", 1)[0][:90]
            meta = {**(_probe_meta(dst, lib_kind) if kind == "enhance" and lib_kind == "broll" else {}), kind: {"op": op, "engine": result.get("engine"), "from": pl.get("library_id")}}
            if kind == "photoai" or lib_kind == "sticker":
                try:
                    from PIL import Image
                    with Image.open(dst) as im:
                        meta.update(width=im.width, height=im.height)
                except OSError:
                    pass
            db.insert(c, "library", {"id": item_id, "workspace_id": project["workspace_id"], "kind": lib_kind, "name": f"{base} — {label}"[:120],
                                     "path": rel, "size": dst.stat().st_size, "mime": storage.guess_mime(rel), "meta": meta,
                                     "created_by": pl.get("user_id"), "created_at": db.now(), "tags": f"{kind},{op}", "source": kind,
                                     "license": src_item.get("license") or "own", "scope": src_item.get("scope") or "ws"})
            db.update(c, "jobs", job["id"], {"result": {**result, "library_id": item_id}})
        return

    elif kind == "blender3d":
        # a Blender render: the video (or photo) goes to the Library — B-roll (alpha webm overlays like the 3D characters) or image
        files = result.get("files") or []
        f = next((x for x in files if x.get("kind") == "blender3d"), None)
        if f and f.get("path"):
            from .api.library import _probe_meta
            pl = job.get("payload") or {}
            src = storage.abs_path(f["path"])
            still = bool(result.get("still"))
            lib_kind = "image" if still else "broll"
            item_id = db.new_id()
            rel = str(Path(f"ws_{project['workspace_id']}") / "library" / lib_kind / f"{item_id[:8]}_{storage.safe_name(src.name)}")
            dst = storage.ensure_parent(rel)
            shutil.move(str(src), str(dst))
            thumb = None
            pf = next((x for x in files if x.get("kind") == "blender3d_poster"), None)
            if pf and pf.get("path"):
                trel = str(Path(f"ws_{project['workspace_id']}") / "library" / lib_kind / f"{item_id[:8]}_poster.png")
                shutil.move(str(storage.abs_path(pf["path"])), str(storage.ensure_parent(trel)))
                thumb = trel
            meta = {**(_probe_meta(dst, lib_kind) if not still else {"width": result.get("width"), "height": result.get("height")}),
                    "blender3d": {k: pl.get(k) for k in ("mode", "text", "font", "material", "anim", "bg", "engine", "quality", "w", "h", "fps", "duration")},
                    "alpha": bool(result.get("alpha")), **({"thumb": thumb} if thumb else {})}
            name = ("3D · " + (pl.get("name") or "Blender")) + ("" if still else (" (पारदर्शी)" if result.get("alpha") else ""))
            item = {"id": item_id, "workspace_id": project["workspace_id"], "kind": lib_kind, "name": name[:120], "path": rel,
                    "size": dst.stat().st_size, "mime": storage.guess_mime(rel), "meta": meta, "created_by": pl.get("user_id"),
                    "created_at": db.now(), "tags": "3d,blender," + str(pl.get("mode") or "text"), "source": "blender3d", "license": "own"}
            db.insert(c, "library", item)
            db.update(c, "jobs", job["id"], {"result": {**result, "library_id": item_id}})
        return

    elif kind == "storyboard3d":
        # the rendered explainer becomes a new project: recording = the mp4, transcript = the script (no Whisper needed)
        f = next((x for x in (result.get("files") or []) if x.get("kind") == "storyboard3d"), None)
        if f and f.get("path"):
            pl = job.get("payload") or {}
            np_ = {"id": db.new_id(), "workspace_id": project["workspace_id"], "created_by": pl.get("user_id"), "channel_id": pl.get("channel_id"),
                   "title": pl.get("title") or "3D explainer", "kind": "explainer3d", "language": pl.get("language") or "hi", "status": "uploading",
                   "status_note": "3D explainer तैयार — जाँच हो रही है", "meta": {"explainer3d": {"scenes": result.get("scenes"), "duration": result.get("duration")},
                                                                            "transcript_preset": result.get("transcript")},
                   "transcript": None, "edl": None,
                   "settings": {"render": {**DEFAULT_RENDER}, "autocut": {}, "autopilot": bool(pl.get("autopilot")), "skip_transcript": False,
                                "theme_id": pl.get("theme_id") or ""},
                   "approved_by": None, "approved_at": None, "created_at": db.now(), "updated_at": db.now()}
            db.insert(c, "projects", np_)
            src = storage.abs_path(f["path"])
            rel = str(Path(f"ws_{project['workspace_id']}") / f"p_{np_['id']}" / "raw" / "explainer3d.mp4")
            dst = storage.ensure_parent(rel)
            shutil.move(str(src), str(dst))
            add_asset(c, np_["id"], "raw", rel, mime="video/mp4")
            start_pipeline(c, np_)
            db.update(c, "jobs", job["id"], {"result": {**result, "project_id": np_["id"], "transcript": None}})
        return

    elif kind == "montage_plan":
        st = project.get("settings", {})
        mo = {**(st.get("montage") or {}), "plan": result.get("plan")}
        db.update(c, "projects", pid, {"settings": {**st, "montage": mo}, "updated_at": db.now()})
        pl = result.get("plan") or {}
        n = len(pl.get("segments") or [])
        wtxt = (" · " + "; ".join(pl.get("warnings") or [])[:160]) if pl.get("warnings") else ""
        if mo.get("auto_render"):
            project = db.get("projects", pid)
            queue.enqueue(c, pid, "montage", {**{k: v for k, v in mo.items() if k != "auto_render"}, "plan": pl,
                                              **({"voice": job["payload"]["voice"]} if (job.get("payload") or {}).get("voice") else {})})
            set_status(c, pid, "rendering", f"beat edit बन रहा है · {pl.get('bpm')} BPM · {n} cuts{wtxt}")
        else:
            set_status(c, pid, "review_cuts", f"plan तैयार · {pl.get('bpm')} BPM · {n} cuts — देखें/बदलें, फिर render{wtxt}")

    elif kind == "montage":
        for f in result.get("files", []):
            replace_assets(c, pid, f["kind"], f.get("label"), keep_path=f["path"])
            add_asset(c, pid, f["kind"], f["path"], label=f.get("label"), mime=f.get("mime"), meta=f.get("meta"))
        meta = {**project.get("meta", {}), "duration": result.get("duration"), "bpm": result.get("bpm"),
                "segments": result.get("segments")}
        db.update(c, "projects", pid, {"meta": meta, "updated_at": db.now()})
        set_status(c, pid, "review_output", f"montage तैयार · {result.get('bpm')} BPM · {result.get('segments')} cuts")
        notify.on_event("review_output", project, "montage")

    elif kind == "dub":
        # a side job: adds a voice track, never changes the project's status
        upd: dict = {}
        for f in result.get("files", []):
            meta = dict(f.get("meta") or {})
            old_id = meta.pop("replace", None)
            new = add_asset(c, pid, "dub", f["path"], label=f.get("label"), mime=f.get("mime") or "audio/mp4", meta=meta)
            if old_id:
                # a per-line redo: the new track takes the old one's place (and its "use this voice" selection)
                old = db.get("assets", old_id)
                if old and old["project_id"] == pid and old["kind"] == "dub":
                    try:
                        storage.abs_path(old["path"]).unlink(missing_ok=True)
                    except (ValueError, OSError):
                        pass
                    c.execute("DELETE FROM assets WHERE id = ?", (old_id,))
                    st = (db.get("projects", pid) or {}).get("settings") or {}
                    rs = dict(st.get("render") or {})
                    eff = dict(rs.get("effects") or {})
                    if eff.get("voice_track") == old_id:
                        eff["voice_track"] = new["id"]
                        rs["effects"] = eff
                        upd["settings"] = {**st, "render": rs}
        m = (result.get("files") or [{}])[0].get("meta") or {}
        cached = int(m.get("cached") or 0)
        note = f"AI voice-over तैयार ({m.get('language', '')}, {round(float(m.get('duration') or 0))}s"
        note += f", {cached} lines cache से)" if cached else ")"
        db.update(c, "projects", pid, {**upd, "status_note": note + " — Audio tab में “इसे इस्तेमाल करें”", "updated_at": db.now()})

    elif kind == "yt_shorts":
        # YouTube → Shorts converter: the worker downloaded, prepared, and optionally transcribed.
        # Create a new project from the result and link the uploaded files to it.
        pl = job.get("payload") or {}
        title = result.get("title") or "YouTube Import"
        ws_id = pl.get("workspace_id") or project["workspace_id"]
        np_id = db.new_id()
        meta = result.get("meta") or {}
        meta["yt_import"] = {"video_id": result.get("video_id"), "channel": result.get("channel"),
                             "thumbnail": result.get("thumbnail", ""), "format": result.get("format", "shorts")}
        highlights = result.get("highlights") or []
        if highlights:
            meta["yt_highlights"] = highlights
        tr = result.get("transcript") or {}
        edl = autocut.build_edl(tr, float(meta.get("duration") or result.get("duration") or 0)) if tr.get("segments") else None
        np_ = {"id": np_id, "workspace_id": ws_id, "title": title[:120],
               "channel_id": pl.get("channel_id") or "", "kind": "video", "language": "hi",
               "status": "review_cuts" if edl else "preparing",
               "status_note": f"YouTube import तैयार — {len(highlights)} highlights मिले" if highlights else "YouTube import तैयार — editor में खोलें",
               "meta": meta, "settings": {"render": DEFAULT_RENDER},
               "transcript": tr if tr.get("segments") else None,
               "edl": edl,
               "created_by": pl.get("user_id"), "created_at": db.now(), "updated_at": db.now()}
        db.insert(c, "projects", np_)
        for f in result.get("files", []):
            add_asset(c, np_id, f["kind"], f["path"], mime=f.get("mime"), meta=f.get("meta"))
        db.update(c, "jobs", job["id"], {"result": {**result, "project_id": np_id}})
        log(c, ws_id, "ytshorts.done", user_id=pl.get("user_id"), project_id=np_id,
            detail={"title": title, "highlights": len(highlights)})
        notify.on_event("review_cuts", db.get("projects", np_id))
        return

    elif kind == "render":
        sig = (job.get("payload") or {}).get("edit_sig")
        from . import saas
        saas.add_usage(c, project["workspace_id"], render_seconds=sum(float((f.get("meta") or {}).get("duration") or 0) for f in result.get("files", [])),
                       ai_calls=int(result.get("llm_calls") or 0))
        for f in result.get("files", []):
            replace_assets(c, pid, f["kind"], f.get("label"), keep_path=f["path"])
            add_asset(c, pid, f["kind"], f["path"], label=f.get("label"), mime=f.get("mime"),
                      meta={**(f.get("meta") or {}), **({"edit_sig": sig} if sig else {})})
        # autopilot: the sequence moves on (shorts → thumbnails → metadata → publish plan) only
        # when every render of the current step is finished
        if apf.on_render_finished(c, pid, result.get("warnings") or []):
            return
        # when every render job of this round is finished, ask for review
        pending = c.execute(
            "SELECT COUNT(*) FROM jobs WHERE project_id = ? AND kind IN ('render','shorts_plan') "
            "AND status IN ('queued','running')", (pid,)).fetchone()[0]
        if pending == 0:
            warns = result.get("warnings") or []
            project = db.get("projects", pid)
            if apf.state(project).get("stage") == autopilot.READY:
                apf.refresh_plan_assets(c, pid)  # a re-render after autopilot: keep the publish plan pointing at it
            set_status(c, pid, "review_output", " · ".join(warns) if warns else "render तैयार — देखें और मंज़ूरी दें")
            notify.on_event("review_output", project, " · ".join(warns))


def fail_job(c, job: dict, error: str) -> None:
    pid = job["project_id"]
    db.update(c, "jobs", job["id"], {"status": "failed", "error": error[:4000],
                                     "finished_at": db.now()})
    if job["kind"] in ("compress", "yt_shorts"):
        return  # a tool job: the page shows the error, the hidden tools project stays as is
    if job["kind"] == "matte_lib" and not ((db.get("projects", pid) or {}).get("meta") or {}).get("render_after_matte"):
        # a library clip's cutout is a side job unless a render is waiting for it
        db.update(c, "projects", pid, {"status_note": f"cutout (B-roll) असफल: {error.splitlines()[-1][:160] if error else 'error'}",
                                       "updated_at": db.now()})
        return
    if job["kind"] == "stems":
        return  # a side job: the editor shows the error, the project stays where it was
    if job["kind"] in ("publish", "shorts_plan", "dub"):
        # side jobs never take the project out of its editing state
        if job["kind"] == "publish" and job["payload"].get("publication_id"):
            db.update(c, "publications", job["payload"]["publication_id"],
                      {"status": "failed", "error": error[-500:], "finished_at": db.now()})
            notify.on_event("publish_failed", db.get("projects", pid) or {"id": pid}, error.splitlines()[-1][:160] if error else "")
        db.update(c, "projects", pid, {"status_note": f"{job['kind']} असफल: {error.splitlines()[-1][:160] if error else 'error'}",
                                       "updated_at": db.now()})
        return
    if job["kind"] == "transcribe" and (job.get("payload") or {}).get("range"):
        # one line: the project stays in the editor; only the note says it did not work
        db.update(c, "projects", pid, {"status_note": f"line दोबारा नहीं बनी: {error.splitlines()[-1][:160] if error else 'error'}",
                                       "updated_at": db.now()})
        return
    if job["kind"] == "transcribe" and (job.get("payload") or {}).get("later"):
        # a later transcript did not work: the edit stays as it was, the note says so
        db.update(c, "projects", pid, {"status_note": f"transcript नहीं बना ({error.splitlines()[-1][:140] if error else 'error'}) — फिर कोशिश करें",
                                       "updated_at": db.now()})
        return
    if job["kind"] in ("transcribe", "autocut") and (job.get("payload") or {}).get("retranscribe"):
        p = db.get("projects", pid) or {}
        if p.get("transcript") and p.get("edl"):
            # the old transcript + cuts are still there: back to editing instead of "failed"
            set_status(c, pid, "review_cuts", f"transcript दोबारा नहीं बना ({error.splitlines()[-1][:140] if error else 'error'}) — पुराना रखा है")
            return
    from . import autopilot_flow
    if autopilot_flow.on_job_failed(c, job, error):
        return
    if job["kind"] in ("montage", "montage_plan"):
        set_status(c, pid, "review_cuts", f"{'beat plan' if job['kind'] == 'montage_plan' else 'montage'} असफल: {error.splitlines()[-1][:160] if error else 'error'} — settings बदलकर फिर कोशिश करें")
        return
    if job["kind"] in ("render", "matte", "matte_lib") and (db.get("projects", pid) or {}).get("edl"):
        # a failed export must not lock the project out of the editor: back to editing, with the reason
        set_status(c, pid, "review_cuts", f"{job['kind']} असफल: {error.splitlines()[-1][:160] if error else 'error'} — editing वैसी ही है, ठीक करके फिर render करें")
        notify.on_event("failed", db.get("projects", pid) or {"id": pid}, f"{job['kind']}: {error.splitlines()[-1][:160] if error else ''}")
        return
    set_status(c, pid, "failed", f"{job['kind']}: {error.splitlines()[-1][:200] if error else 'error'}")
    notify.on_event("failed", db.get("projects", pid) or {"id": pid}, f"{job['kind']}: {error.splitlines()[-1][:160] if error else ''}")


def request_render(c, project: dict, settings_in: dict) -> list[dict]:
    """Validate render settings, store them, queue one render job per preset."""
    # ---- sysguard: check disk space before accepting render ----
    from . import sysguard
    try:
        sysguard.check_disk()
    except sysguard.ResourceError as e:
        raise ValueError(str(e)) from None
    pid = project["id"]
    opts = {**DEFAULT_RENDER, **project.get("settings", {}).get("render", {}), **settings_in}
    unknown = [p for p in opts["presets"] if p not in platforms()]
    if unknown:
        raise ValueError(f"unknown preset: {', '.join(unknown)}")
    if not opts["presets"]:
        raise ValueError("कम से कम एक platform चुनें")
    if opts["caption_style"] not in caption_styles():
        raise ValueError("unknown caption style")
    opts["export"] = encode.normalize(opts.get("export"))
    # plan limits (SAAS_MODE): export height + render minutes of the period
    from . import saas
    out_h = max([int(platforms()[p].get("height") or 0) for p in opts["presets"]] + [int(opts["export"].get("height") or 0)])
    if opts["export"].get("resolution") not in (None, "", "source", "custom"):
        try:
            out_h = max(out_h, int(str(opts["export"]["resolution"]).rstrip("p")))
        except ValueError:
            pass
    out_sec = float(((project.get("edl") or {}).get("stats") or {}).get("output_seconds") or (project.get("meta") or {}).get("duration") or 0)
    saas.check_export(project["workspace_id"], out_h, out_sec * len(opts["presets"]))
    new_settings = {**project.get("settings", {}), "render": opts}
    db.update(c, "projects", pid, {"settings": new_settings, "updated_at": db.now()})
    body = (opts.get("effects") or {}).get("body") or {}
    # Smart Layout: behind-mode B-roll also needs the main video's person matte
    from .engine import layout as smart_layout
    _needs_alpha = body.get("enabled") or any(
        smart_layout.needs_main_alpha(it) for it in ((opts.get("effects") or {}).get("broll") or []) if isinstance(it, dict))
    if _needs_alpha and not asset_of(pid, "alpha"):
        running = c.execute("SELECT COUNT(*) FROM jobs WHERE project_id = ? AND kind = 'matte' AND status IN ('queued','running')", (pid,)).fetchone()[0]
        if not running:
            queue.enqueue(c, pid, "matte", {})
        db.update(c, "projects", pid, {"meta": {**project.get("meta", {}), "render_after_matte": settings_in}})
        set_status(c, pid, "rendering", "पहले cutout बन रहा है (CPU, कुछ मिनट) — फिर render")
        return [{"deferred": "matte"}]
    from . import cutout  # "सिर्फ़ इंसान" overlays need their library clip's matte first
    if cutout.missing(c, project, opts.get("effects")):
        db.update(c, "projects", pid, {"meta": {**(db.get("projects", pid) or project).get("meta", {}), "render_after_matte": settings_in}})
        set_status(c, pid, "rendering", "पहले overlay clip का cutout बन रहा है (CPU) — फिर render")
        return [{"deferred": "matte_lib"}]
    # cancel renders still waiting from an earlier click
    c.execute("UPDATE jobs SET status='cancelled', finished_at=? WHERE project_id=? "
              "AND kind='render' AND status='queued'", (db.now(), pid))
    set_status(c, pid, "rendering", f"{len(opts['presets'])} वीडियो render हो रहे हैं")
    fonts = [r[0] for r in c.execute("SELECT id FROM library WHERE workspace_id = ? AND kind = 'font'", (project["workspace_id"],))]
    sigs = render_sigs(db.get("projects", pid) or project)
    sig = edit_sig({**project, "settings": new_settings})
    # Smart reframing: when focus_x is "auto" (or missing), use per-preset face-aware focus;
    # otherwise honour the user's manual choice (0.25 / 0.5 / 0.75)
    raw_fx = opts.get("focus_x", 0.5)
    use_smart = raw_fx == "auto" or raw_fx == "smart"
    if use_smart:
        from .engine import multiformat
        smart_focus = multiformat.batch_focus(project.get("meta") or {}, opts["presets"])
    else:
        smart_focus = {}
    base_fx = 0.5 if use_smart else float(raw_fx)
    st_tl = (project.get("meta") or {}).get("timelines") or {}
    tl_name = next((t["name"] for t in st_tl.get("list") or [] if t.get("id") == st_tl.get("active")), None) if len(st_tl.get("list") or []) > 1 else None
    return [queue.enqueue(c, pid, "render", {"preset": p, "fonts": fonts, "signature": sigs.get(p), "edit_sig": sig, "timeline": tl_name,
                                             **{k: v for k, v in opts.items() if k not in ('presets', 'focus_x')},
                                             "focus_x": smart_focus.get(p, base_fx)})
            for p in opts["presets"]]


def tools_project(c, workspace_id: str) -> dict:
    """A hidden per-workspace project that carries tool jobs (video compressor) — jobs need a project."""
    row = c.execute("SELECT * FROM projects WHERE workspace_id = ? AND kind = 'tools' LIMIT 1", (workspace_id,)).fetchone()
    if row:
        return db.row(row)
    p = {"id": db.new_id(), "workspace_id": workspace_id, "title": "🔧 Tools", "kind": "tools", "language": "hi",
         "status": "approved", "status_note": "", "meta": {"hidden": True}, "settings": {}, "created_at": db.now(), "updated_at": db.now()}
    db.insert(c, "projects", p)
    return p


def request_compress(c, workspace_id: str, user_id: str | None, src: dict, opts: dict) -> dict:
    """Queue a compress job for a library item or a project asset of this workspace."""
    from .engine import compress as cmp
    payload: dict = {"user_id": user_id}
    if src.get("library_id"):
        item = db.get("library", src["library_id"])
        if not item or item["workspace_id"] != workspace_id:
            raise ValueError("library item नहीं मिला")
        payload.update(library_id=item["id"], name=item["name"])
    elif src.get("asset_id"):
        a = db.get("assets", src["asset_id"])
        pr = db.get("projects", a["project_id"]) if a else None
        if not a or not pr or pr["workspace_id"] != workspace_id:
            raise ValueError("file नहीं मिली")
        payload.update(asset_id=a["id"], name=f"{pr['title']} {a.get('label') or a['kind']}.mp4")
    else:
        raise ValueError("पहले video चुनें या upload करें")
    preset = opts.get("preset") if opts.get("preset") in cmp.PRESETS else "custom"
    base = cmp.PRESETS[preset]
    target = float(opts.get("target_mb") if opts.get("target_mb") not in (None, "") else base["target_mb"])
    if target < 0 or target > 20000:
        raise ValueError("target 1–20000 MB के बीच रखें")
    max_h = int(opts.get("max_h") or base["max_h"])
    if max_h not in (240, 360, 480, 540, 720, 1080, 1440, 2160):
        raise ValueError("max resolution सही नहीं")
    fps = float(opts.get("fps") or base["fps"] or 0)
    payload.update(preset=preset, target_mb=target, max_h=max_h, fps=fps, audio_kbps=int(opts.get("audio_kbps") or base["audio_kbps"]),
                   crf=int(opts.get("crf") or base.get("crf") or 0))
    tp = tools_project(c, workspace_id)
    job = queue.enqueue(c, tp["id"], "compress", payload)
    log(c, workspace_id, "compress.start", user_id=user_id, project_id=tp["id"], detail={"target_mb": target, "preset": preset})
    return job


def render_sigs(project: dict) -> dict:
    """preset id → signature of the output the CURRENT project state would produce; a finished
    render whose asset meta carries the same signature is still valid (editor: "यह render अभी भी सही है")."""
    opts = {**DEFAULT_RENDER, **project.get("settings", {}).get("render", {})}
    srcs = [a["id"] for a in db.rows(db.conn().execute(
        "SELECT id FROM assets WHERE project_id = ? AND kind IN ('raw','audio_clean','alpha','voice_track','stem_voice','stem_music') AND archived = 0",
        (project["id"],)))]
    return {p: encode.signature(opts, p, project, srcs) for p in platforms()}


def request_shorts_plan(c, project: dict, options: dict | None = None) -> dict:
    if not project.get("transcript") or not project["transcript"].get("segments"):
        raise ValueError("पहले transcript बनने दें")
    db.update(c, "projects", project["id"], {"status_note": "Shorts ढूँढे जा रहे हैं", "updated_at": db.now()})
    return queue.enqueue(c, project["id"], "shorts_plan", {"options": options or {}})


def request_shorts_render(c, project: dict, clips: list[dict], settings_in: dict) -> list[dict]:
    """One render job per chosen Short; outputs are labelled short-<id>."""
    pid = project["id"]
    opts = {**DEFAULT_RENDER, **project.get("settings", {}).get("render", {}), **settings_in}
    preset = opts.get("shorts_preset") or "yt-short"
    if preset not in platforms():
        raise ValueError(f"unknown preset: {preset}")
    if opts["caption_style"] not in caption_styles():
        raise ValueError("unknown caption style")
    good = [cl for cl in clips if float(cl.get("end", 0)) - float(cl.get("start", 0)) >= 3]
    if not good:
        raise ValueError("कम से कम एक Short चुनें")
    meta = {**project.get("meta", {})}
    chosen = {cl["id"]: cl for cl in good}
    meta["shorts"] = [{**sc, **chosen.get(sc["id"], {}), "selected": sc["id"] in chosen} for sc in meta.get("shorts", [])] \
        + [cl for cl in good if cl["id"] not in {sc["id"] for sc in meta.get("shorts", [])}]
    db.update(c, "projects", pid, {"meta": meta, "settings": {**project.get("settings", {}), "render": opts},
                                   "updated_at": db.now()})
    set_status(c, pid, "rendering", f"{len(good)} Shorts render हो रहे हैं")
    jobs = []
    for cl in good:
        payload = {k: v for k, v in opts.items() if k not in ("presets", "shorts_preset")}
        payload.update(preset=preset, label=f"short-{cl['id']}", clip={"start": float(cl["start"]), "end": float(cl["end"])},
                       hook={"text": cl.get("hook") or "", "seconds": 3}, title=cl.get("title"))
        jobs.append(queue.enqueue(c, pid, "render", payload))
    return jobs


def request_montage(c, project: dict, opts: dict) -> dict:
    clips = [cl for cl in (opts.get("clips") or []) if isinstance(cl, dict) and cl.get("id")]
    if not clips:
        raise ValueError("कम से कम एक clip/image चुनें")
    if not opts.get("music"):
        raise ValueError("music चुनें")
    preset = opts.get("preset") or "ig-reel"
    if preset not in platforms():
        raise ValueError("unknown preset")
    # library names ride along (text from clip names, "clip छोड़ी" notes) — only items of this workspace
    names = {}
    cn = db.conn()
    ids = [cl["id"] for cl in clips[:60]]
    if ids:
        for r in cn.execute(f"SELECT id, name FROM library WHERE workspace_id = ? AND id IN ({','.join('?' * len(ids))})",
                            (project["workspace_id"], *ids)).fetchall():
            names[r[0]] = r[1]
    clips = [{**cl, "name": names.get(cl["id"], cl.get("name") or "")} for cl in clips[:60]]
    max_s = float(opts.get("max_seconds", 30) or 0)
    max_s = 0.0 if max_s <= 0 or str(opts.get("max_seconds")) == "full" else max(5.0, min(600.0, max_s))   # 0 = पूरा song
    theme = None
    if opts.get("theme"):
        from .engine import themes as themes_eng
        theme = themes_eng.get(str(opts["theme"]), project["workspace_id"])
    payload = {"clips": clips, "music": opts["music"], "texts": [str(t)[:120] for t in (opts.get("texts") or [])][:40],
               "preset": preset, "look": opts.get("look") or ("auto" if theme else "none"), "every": max(1, min(8, int(opts.get("every", 2)))),
               "max_seconds": max_s, "flash": bool(opts.get("flash", True)),
               "watermark": opts.get("watermark") or None, "font": opts.get("font") or "Poppins",
               "text_color": opts.get("text_color") or "#FFFFFF", "text_size": max(0.03, min(0.2, float(opts.get("text_size", 0.07)))),
               "seed": int(opts.get("seed", 7)), "mode": opts.get("mode") or "classic",
               "pace": opts.get("pace") or "auto", "effects_level": opts.get("effects_level") or "auto",
               "reframe": opts.get("reframe") or "smart", "slowmo": bool(opts.get("slowmo", True)),
               "auto_render": bool(opts.get("auto_render", False)),
               "look_feel": opts.get("look_feel") if opts.get("look_feel") in ("light_vivid", "bright_clean", "soft_light", "punchy", "theme_lite") else "",
               "size": opts.get("size") if opts.get("size") in ("720p", "1080p", "1440p", "2160p") else "",
               "quality": opts.get("quality") if opts.get("quality") in ("draft", "standard", "high") else "standard",
               # upgrade: theme feel, pinned clips, on-beat words, intro/outro
               "theme": theme["id"] if theme else "", "theme_opts": themes_eng.montage_opts(theme) if theme else {},
               "theme_text": bool(opts.get("theme_text", True)),
               "pins": [str(x) for x in (opts.get("pins") or []) if any(cl["id"] == x for cl in clips)][:20],
               "text_mode": opts.get("text_mode") if opts.get("text_mode") in ("bars", "beats", "names") else "bars",
               "intro": bool(opts.get("intro", False)), "outro": bool(opts.get("outro", False)),
               "intro_text": str(opts.get("intro_text") or "")[:80], "outro_text": str(opts.get("outro_text") or "")[:80],
               "beat_only": bool(opts.get("beat_only", False)), "keep_clip_audio": bool(opts.get("keep_clip_audio", False)),
               # text dragged / resized by hand in the editor
               "text_pos": _pos2(opts.get("text_pos")), "title_pos": _pos2(opts.get("title_pos")),
               "text_user": [k for k in ("size", "color") if k in (opts.get("text_user") or [])],
               # silent export: where the same song lives in the Instagram / YouTube app (a note for the uploader, never fetched)
               "song_link": _song_link(opts.get("song_link")) or _music_link(project["workspace_id"], opts.get("music"))}
    # AI voice-over (Script mode) chosen in the Audio tab → mixed over the montage, music ducked under it
    r_eff = ((project.get("settings", {}).get("render") or {}).get("effects") or {})
    vt = r_eff.get("voice_track")
    if vt and vt != "original":
        mv = r_eff.get("montage_voice") if isinstance(r_eff.get("montage_voice"), dict) else {}
        try:
            place = {"start": max(0.0, float(mv.get("start") or 0)), "volume": max(0.2, min(3.0, float(mv.get("volume") or 1)))}
        except (TypeError, ValueError):
            place = {"start": 0.0, "volume": 1.0}
        duck = bool((r_eff.get("music") or {}).get("duck", True))
        if str(vt).startswith("lib:"):
            # the creator's own recording (a Library sound) spoken over the montage
            it = db.get("library", str(vt)[4:])
            if it and it["workspace_id"] == project["workspace_id"]:
                payload["voice"] = {"lib_id": it["id"], "duck": duck, **place}
        else:
            a = db.get("assets", vt)
            if a and a["project_id"] == project["id"] and a["kind"] == "dub":
                payload["voice"] = {"asset_id": vt, "duck": duck, **place}
    old = (project.get("settings", {}).get("montage") or {})
    kind = "montage"
    if payload["mode"] == "auto":
        if opts.get("replan") or not isinstance(opts.get("plan"), dict):
            kind = "montage_plan"
        else:
            payload["plan"] = _clean_plan(opts["plan"])
            # a cut may only use a clip that is part of this montage (the worker downloads exactly those)
            known = {cl["id"] for cl in clips}
            payload["plan"]["segments"] = [s for s in payload["plan"]["segments"] if s["clip"] in known]
            payload["plan"]["total"] = round(sum(s["dur"] for s in payload["plan"]["segments"] if s["keep"]), 3)
            if not any(s["keep"] for s in payload["plan"]["segments"]):
                raise ValueError("plan में कोई cut नहीं बचा — कम से कम एक cut रखें")
    if kind == "montage_plan":
        payload.pop("plan", None)
    elif payload["mode"] != "auto":
        payload.pop("plan", None)
    store = {**{k: v for k, v in payload.items() if k != "voice"}, **({"plan": old.get("plan")} if kind == "montage_plan" and old.get("plan") else {})}
    db.update(c, "projects", project["id"], {"settings": {**project.get("settings", {}), "montage": store},
                                             "updated_at": db.now()})
    c.execute("UPDATE jobs SET status='cancelled', finished_at=? WHERE project_id=? AND kind IN ('montage','montage_plan') AND status='queued'",
              (db.now(), project["id"]))
    if kind == "montage_plan":
        set_status(c, project["id"], "rendering", "clips और music देख रहे हैं — beat plan बन रहा है")
        return queue.enqueue(c, project["id"], "montage_plan", {k: v for k, v in payload.items() if k != "auto_render"})
    set_status(c, project["id"], "rendering", "montage बन रहा है")
    return queue.enqueue(c, project["id"], "montage", {k: v for k, v in payload.items() if k != "auto_render"})


def _pos2(v) -> list[float]:
    """[x, y] as fractions of the frame (centre of the text); anything odd → the middle."""
    try:
        x, y = float(v[0]), float(v[1])
        if x != x or y != y:
            raise ValueError
        return [round(min(0.98, max(0.02, x)), 4), round(min(0.98, max(0.02, y)), 4)]
    except (TypeError, ValueError, IndexError, KeyError):
        return [0.5, 0.5]


def _music_link(ws: str, music_id) -> str:
    """A song taken from a reel link remembers that link — a silent montage shows it without typing it again."""
    try:
        m = db.get("library", str(music_id or ""))
    except Exception:  # noqa: BLE001
        return ""
    return _song_link(((m or {}).get("meta") or {}).get("song_link")) if m and m.get("workspace_id") == ws else ""


def _song_link(v) -> str:
    """An https link to the song's page in an app — kept only as text for the person who uploads."""
    v = str(v or "").strip()[:300]
    return v if v.startswith("https://") and " " not in v and "<" not in v and '"' not in v else ""


def _clean_plan(pl: dict) -> dict:
    """Plan edited in the editor → only known fields, sane numbers."""
    from .engine.beatcut import FX_ALL
    segs = []
    for s in (pl.get("segments") or [])[:300]:
        if not isinstance(s, dict) or not s.get("clip"):
            continue
        fx = s.get("fx") if s.get("fx") in FX_ALL else "cut"
        foc = s.get("focus") or [.5, .5]
        segs.append({"clip": str(s["clip"]), "src_in": max(0.0, float(s.get("src_in") or 0)), "dur": max(0.1, min(10.0, float(s.get("dur") or 0.5))),
                     "speed": max(0.25, min(4.0, float(s.get("speed") or 1))), "fx": fx, "keep": bool(s.get("keep", True)),
                     "pulse": [float(x) for x in (s.get("pulse") or [])][:16], "focus": [max(0.0, min(1.0, float(foc[0]))), max(0.0, min(1.0, float(foc[1])))],
                     "energy": float(s.get("energy") or .5), "kind": s.get("kind") or "video", "highlight": bool(s.get("highlight")),
                     "score": float(s.get("score") or 0), "face": bool(s.get("face")),
                     **{k: bool(s.get(k)) for k in ("ramp", "intro", "outro", "pinned") if s.get(k)},
                     **({"beat": int(s["beat"])} if isinstance(s.get("beat"), (int, float)) else {})})
    return {**{k: pl.get(k) for k in ("bpm", "period", "music_start", "alts", "beats", "bars", "clip_info", "beat_strength", "beat_energy", "drops", "theme", "full", "warnings")},
            "segments": segs, "total": round(sum(s["dur"] for s in segs if s["keep"]), 3)}


def resolve_effects_local(project: dict, effects: dict, *, audio: bool = False) -> dict:
    """Same as the worker's _resolve_effects, but with files already on this machine.
    audio=False drops music/sfx (a frame preview has no sound)."""
    import copy
    e = copy.deepcopy(effects or {})

    def lib_path(item_id: str | None):
        it = db.get("library", item_id or "")
        if not it:
            return None
        p = storage.abs_path(it["path"])
        return p if p.exists() else None

    look = e.get("look") or "none"
    if isinstance(look, str) and look.startswith("lut:"):
        p = lib_path(look[4:]); e["lut_path"] = str(p) if p else None; e["look"] = "none"
    for key in ("music", "watermark", "frame"):
        d = e.get(key) or {}
        if isinstance(d, dict) and d.get("id"):
            p = lib_path(d["id"]); e[key] = {**d, "path": str(p) if p else None}
    for key in ("broll", "sfx"):
        out = []
        for item in e.get(key) or []:
            if isinstance(item, dict) and item.get("id"):
                p = lib_path(item["id"])
                if p:
                    kind = "image" if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif") else "video"
                    out.append({**item, "path": str(p), "type": item.get("type") or kind})
                    if key == "broll" and item.get("cutout"):
                        from . import cutout
                        ap = cutout.lib_alpha_path(db.get("library", item["id"]))
                        out[-1]["alpha_path"] = str(ap) if ap else None
        e[key] = out
    body = e.get("body") if isinstance(e.get("body"), dict) else None
    if body and body.get("enabled"):
        alpha = asset_of(project["id"], "alpha")
        if alpha and storage.abs_path(alpha["path"]).exists():
            body["alpha_path"] = str(storage.abs_path(alpha["path"]))
            for key in ("bg_image", "bg_video"):
                if body.get(key):
                    p = lib_path(body[key]); body[key + "_path"] = str(p) if p else None
        else:
            body["enabled"] = False
    tf = e.get("transform") if isinstance(e.get("transform"), dict) else None
    if tf and tf.get("bg") in ("image", "video") and tf.get("bg_" + tf["bg"]):   # own background behind a cropped / shrunk main video
        p = lib_path(tf["bg_" + tf["bg"]]); tf["bg_" + tf["bg"] + "_path"] = str(p) if p else None
    # Smart Layout: B-roll items with layout="behind" need the main video's person matte
    from .engine import layout as smart_layout
    if any(smart_layout.needs_main_alpha(it) for it in (e.get("broll") or []) if isinstance(it, dict)):
        alpha = alpha if (body and body.get("alpha_path")) else asset_of(project["id"], "alpha")
        if alpha and storage.abs_path(alpha["path"]).exists():
            e["_main_alpha_path"] = str(storage.abs_path(alpha["path"]))
    if not audio:
        e["music"] = {}  # no audio in a frame preview
        e["sfx"] = []
    return e


def delete_project(c, project: dict) -> None:
    c.execute("DELETE FROM projects WHERE id = ?", (project["id"],))
    storage.remove_project_files(project["workspace_id"], project["id"])


def archive_raw(c, project: dict) -> int:
    """Move raw + work files of an approved project to the archive drive."""
    if not settings.archive_root:
        return 0
    moved = 0
    for a in db.rows(c.execute(
            "SELECT * FROM assets WHERE project_id = ? AND archived = 0 AND kind IN "
            "('raw','audio_asr','audio_clean')", (project["id"],))):
        src = storage.abs_path(a["path"])
        if not src.exists():
            continue
        dst = settings.archive_root / a["path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        db.update(c, "assets", a["id"], {"archived": True})
        moved += 1
    return moved


def project_view(project: dict) -> dict:
    """What the dashboard sees: project + its assets + latest job per kind."""
    cn = db.conn()
    assets = db.rows(cn.execute("SELECT * FROM assets WHERE project_id = ? ORDER BY created_at",
                                (project["id"],)))
    jobs = db.rows(cn.execute("SELECT * FROM jobs WHERE project_id = ? ORDER BY created_at DESC LIMIT 20",
                              (project["id"],)))
    qlen = None
    for j in jobs:
        if j.get("status") == "queued":
            if qlen is None:
                qlen = cn.execute("SELECT COUNT(*) FROM jobs WHERE status = 'queued'").fetchone()[0]
            j["queue_pos"] = queue_position(cn, j)
            j["queue_len"] = qlen
    return {**project, "assets": [{k: v for k, v in a.items() if k != "path"} for a in assets],
            "jobs": jobs, "edit_sig": edit_sig(project), "render_defaults": {**DEFAULT_RENDER, **project.get("settings", {}).get("render", {})},
            "render_sigs": render_sigs(project)}


def request_explainer(c, project: dict, storyboard: dict, *, auto_render: bool = False) -> dict:
    """Character Studio: validate the storyboard, remember it on the project, queue the explainer job."""
    from .engine.chars import storyboard as sb
    spec = sb.normalise(storyboard)
    pid = project["id"]
    st = project.get("settings", {})
    meta = {**(project.get("meta") or {}), "storyboard": spec}
    db.update(c, "projects", pid, {"meta": meta, "settings": {**st, "theme_id": spec.get("theme_id") or st.get("theme_id", "")},
                                   "updated_at": db.now()})
    c.execute("UPDATE jobs SET status='cancelled', finished_at=? WHERE project_id=? AND kind='explainer' AND status='queued'", (db.now(), pid))
    n_lines = sum(len(s["lines"]) for s in spec["scenes"])
    set_status(c, pid, "preparing", f"explainer बन रहा है · {len(spec['scenes'])} scenes · {n_lines} lines (आवाज़ + characters)")
    return queue.enqueue(c, pid, "explainer", {"storyboard": spec, "auto_render": bool(auto_render)})
