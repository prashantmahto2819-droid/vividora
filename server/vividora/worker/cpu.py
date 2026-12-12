"""The CPU worker: prepare, autocut, render. Runs in Docker next to the API,
or anywhere with ffmpeg (`python -m vividora.worker.cpu`).

With TRANSCRIBE_LOCAL=1 it also transcribes on CPU using faster-whisper
(slow, but works when the Windows GPU worker is off). With TTS_LOCAL=1 it also
makes AI voice-overs (`dub` jobs, engine/tts.py) — slow on CPU.
"""

from __future__ import annotations

import logging
import os
import re
import socket
import tempfile
import urllib.error
from pathlib import Path

from ..engine import autocut, ffmpeg, montage, prepare, render, shorts
from ..engine.presets import caption_style, platform
from .client import ApiClient, run_loop

log = logging.getLogger("vividora.worker")


def _asset(assets: list[dict], kind: str) -> dict | None:
    return next((a for a in assets if a["kind"] == kind), None)


def _fetch(client: ApiClient, assets: list[dict], kind: str, tmp: Path, required: bool = True) -> Path | None:
    a = _asset(assets, kind)
    if a is None:
        if required:
            raise ValueError(f"project has no {kind} file")
        return None
    return client.download(a["id"], tmp / f"{kind}_{Path(a['path']).name}")


def _progress(client: ApiClient, job_id: str):
    def cb(frac: float, msg: str) -> None:
        if not client.heartbeat(job_id, frac * 100, msg):
            ffmpeg.cancel_all()  # the creator pressed ✕: stop every child process and unwind
            raise ffmpeg.Cancelled("रद्द किया")
    return cb


def _is_image(p: Path) -> bool:
    """Library files are downloaded without an extension — sniff the header."""
    try:
        with p.open("rb") as f:
            head = f.read(16)
    except OSError:
        return False
    return (head.startswith(b"\x89PNG") or head[:3] == b"\xff\xd8\xff" or head[:4] == b"GIF8"
            or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"))


def _font(client: ApiClient, fid: str, tmp: Path) -> Path | None:
    try:
        return client.download_library(fid, tmp / "fonts" / f"{fid}.ttf")
    except urllib.error.HTTPError as err:
        if err.code not in (404, 410):
            raise
        log.warning("font %s नहीं मिला", fid)
        return None


def _lib_alpha(client: ApiClient, item_id: str, tmp: Path, e: dict) -> str | None:
    """Person matte of a library video for a "सिर्फ़ इंसान" overlay; None (whole clip shown) if not made yet."""
    try:
        return str(client.download_library_alpha(item_id, tmp / "lib_alpha" / f"{item_id}.mp4"))
    except urllib.error.HTTPError as err:
        if err.code not in (404, 410):
            raise
        e.setdefault("_cutout_missing", []).append(item_id)
        return None


def _matte_resets(project: dict) -> list[float]:
    """Joins of merged clips: the matte's recurrent state starts fresh there (new shot, new light)."""
    clips = (project.get("meta") or {}).get("clips") or []
    return [float(c.get("start") or 0) for c in clips if isinstance(c, dict) and float(c.get("start") or 0) > 0]


def _resolve_effects(client: ApiClient, effects: dict | None, tmp: Path, assets: list[dict] | None = None) -> dict:
    """Download library items the render refers to; replace ids with local paths."""
    e = {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v)
         for k, v in (effects or {}).items()}
    cache: dict[str, Path | None] = {}
    missing: list[str] = []

    def fetch(item_id: str) -> Path | None:
        """A library item deleted / not installed on this server: render without it (and say so)
        instead of failing the whole render on a 404."""
        if not item_id:
            return None
        if item_id not in cache:
            try:
                cache[item_id] = client.download_library(item_id, tmp / "lib" / item_id)
            except Exception as ex:  # noqa: BLE001 — HTTP 404 "file missing", network
                log.warning("library item %s नहीं मिला: %s", item_id, ex)
                cache[item_id] = None
                missing.append(item_id)
        return cache[item_id]
    e["_missing"] = missing

    look = e.get("look") or "none"
    if isinstance(look, str) and look.startswith("lut:"):
        p = fetch(look[4:])
        e["lut_path"] = str(p) if p else None
        e["look"] = "none"
    body = e.get("body") if isinstance(e.get("body"), dict) else None
    if body and body.get("enabled"):
        alpha = next((a for a in (assets or []) if a["kind"] == "alpha"), None)
        if alpha:
            body["alpha_path"] = str(client.download(alpha["id"], tmp / "alpha.mp4"))
            for key in ("bg_image", "bg_video"):
                if body.get(key):
                    p = fetch(body[key])
                    body[key + "_path"] = str(p) if p else None
        else:
            body["enabled"] = False
        e["body"] = body
    tf = e.get("transform") if isinstance(e.get("transform"), dict) else None
    if tf and tf.get("bg") in ("image", "video") and tf.get("bg_" + tf["bg"]):   # own background behind a cropped / shrunk main video
        p = fetch(tf["bg_" + tf["bg"]])
        tf["bg_" + tf["bg"] + "_path"] = str(p) if p else None
    for key in ("music", "watermark", "frame"):
        d = e.get(key) or {}
        if isinstance(d, dict) and d.get("id"):
            p = fetch(d["id"])
            e[key] = {**d, "path": str(p) if p else None}
    if e.get("lut_path") is None and "lut_path" in e:
        e.pop("lut_path")
    for key in ("broll", "sfx"):
        out = []
        for item in e.get(key) or []:
            if isinstance(item, dict) and item.get("lut"):  # per-clip .cube from the library
                lp = fetch(item["lut"])
                item["lut_path"] = str(lp) if lp else None
            if isinstance(item, dict) and item.get("id"):
                p = fetch(item["id"])
                if p:
                    kind = "image" if (p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif") or _is_image(p)) else "video"
                    out.append({**item, "path": str(p), "type": kind})
                    if key == "broll" and item.get("cutout") and kind == "video":
                        out[-1]["alpha_path"] = _lib_alpha(client, item["id"], tmp, e)
        e[key] = out
    # Smart Layout: B-roll with layout="behind" needs the main video's person matte
    from ..engine import layout as smart_layout
    if any(smart_layout.needs_main_alpha(it) for it in (e.get("broll") or []) if isinstance(it, dict)):
        alpha = next((a for a in (assets or []) if a["kind"] == "alpha"), None)
        if alpha:
            alpha_path = tmp / "main_alpha.mp4"
            if not alpha_path.exists():
                alpha_path = client.download(alpha["id"], alpha_path)
            e["_main_alpha_path"] = str(alpha_path)
    # AI voice-over / dub chosen as the voice: download that project file like the other assets
    vt = e.get("voice_track")
    if vt and vt != "original":
        dub = next((a for a in (assets or []) if a["id"] == vt and a["kind"] == "dub"), None)
        if dub:
            e["voice_track_path"] = str(client.download(dub["id"], tmp / f"dub_{Path(dub['path']).name}"))
            meta = dub.get("meta") or {}
            e["voice_track_words"] = [w for s in (meta.get("segments") or []) for w in (s.get("words") or [])]
            e["voice_track_sig"] = meta.get("sig")
        else:
            log.warning("voice track %s नहीं मिला — original आवाज़ से render", vt)
            e["voice_track"] = "original"
    return e


def _montage_voice(client: ApiClient, p: dict, assets: list[dict], out: dict, tmp: Path) -> list[str]:
    """Script voice-over (dub asset) chosen for a montage → mix it over the rendered video in place."""
    v = p.get("voice") or {}
    from ..engine import dub as dub_eng
    if v.get("lib_id"):                      # the creator's own recording from the Library
        voice = client.download_library(v["lib_id"], tmp / "lib" / f"voice_{v['lib_id']}")
    else:
        dub = next((a for a in assets if a["id"] == v.get("asset_id") and a["kind"] == "dub"), None) if v else None
        if not dub:
            return []
        voice = client.download(dub["id"], tmp / f"dub_{Path(dub['path']).name}")
    warns: list[str] = []
    for f in out["files"]:
        if f.get("kind") == "render":
            src = Path(f["path"])
            mixed = src.with_name(src.stem + "_vo.mp4")
            warns += dub_eng.mix_voice_over(src, voice, mixed, duck=bool(v.get("duck", True)), start=float(v.get("start") or 0),
                                            volume=float(v.get("volume") or 1))
            mixed.replace(src)
    return warns


def _qa(project: dict, p: dict, preset: dict, vid: dict, out: dict) -> dict:
    """engine/qa.check for one finished render: the words its captions should show, the platform's
    loudness target, whether there should be sound at all."""
    from ..engine import qa
    meta = project.get("meta") or {}
    clip = p.get("clip") or {}
    words = [w for s in ((project.get("transcript") or {}).get("segments") or []) for w in (s.get("words") or [])]
    if clip:
        words = [w for w in words if float(clip.get("start", 0)) <= float(w["start"]) < float(clip.get("end", 0))]
    burn = preset.get("burn_captions", True) if p.get("burn_captions") is None else bool(p.get("burn_captions"))
    music = bool(((p.get("effects") or {}).get("music") or {}).get("id"))
    return qa.check(Path(vid["path"]), target_lufs=float((preset.get("audio") or {}).get("loudness", -14)),
                    expect_audio=bool(meta.get("has_audio")) or music,
                    expect_captions=burn and bool(meta.get("has_audio")) and bool(project.get("transcript")),
                    caption_words=len(words), duration=float(out.get("duration") or 0),
                    # a sidecar SRT is timed on the untrimmed video — then only report the black start
                    fix=not any(f.get("kind") == "subtitle" for f in out.get("files") or []),
                    encoder_preset=os.getenv("X264_PRESET") or None)


_MONTAGE_SIZES = {"720p": 720, "1080p": 1080, "1440p": 1440, "2160p": 2160}


def _montage_quality(preset: dict, quality: str | None, size: str | None = None) -> tuple[dict, str | None]:
    """Montage export quality → (platform preset to render with, x264 preset override).
    draft: 720p + fast encode (to check the cut quickly) · standard: the platform's own settings · high: sharper, slower."""
    env = os.getenv("X264_PRESET") or None
    if size in _MONTAGE_SIZES and quality != "draft":       # chosen pixel size: the short side becomes 720 / 1080 / 1440 / 2160
        w, h = int(preset["width"]), int(preset["height"])
        k = _MONTAGE_SIZES[size] / min(w, h)
        preset = {**preset, "width": int(round(w * k)) // 2 * 2, "height": int(round(h * k)) // 2 * 2}
    if quality == "draft":
        w, h = int(preset["width"]), int(preset["height"])
        k = 720 / min(w, h)
        if k < 1:
            w, h = int(w * k) // 2 * 2, int(h * k) // 2 * 2
        return {**preset, "width": w, "height": h, "video": {**preset.get("video", {}), "crf": 26, "preset": "veryfast"}}, "veryfast"
    if quality == "high":
        return {**preset, "video": {**preset.get("video", {}), "crf": 17, "preset": "slow"}}, env or "slow"
    return preset, env


HEAVY_KINDS = {"render", "montage", "matte", "dub", "transcribe", "stems", "blender3d", "enhance", "audiogram", "multicam"}


def _x264_preset(p: dict) -> str | None:
    """Export "draft" mode encodes fast; otherwise memory-aware selection.

    Priority: draft → env X264_PRESET → hwaccel.smart_preset (memory-aware).
    """
    if ((p.get("export") or {}).get("quality") == "draft"):
        return "veryfast"
    env = os.getenv("X264_PRESET")
    if env:
        return env
    # Let hwaccel decide based on available RAM
    try:
        from ..engine import hwaccel
        return hwaccel.smart_preset(None)
    except Exception:  # noqa: BLE001
        return None


def handle(client: ApiClient, job: dict, project: dict, assets: list[dict]) -> dict:
    with tempfile.TemporaryDirectory(prefix="vividora_") as td:
        tmp = Path(td)
        kind = job["kind"]
        if kind in ("render", "montage", "yt_shorts", "explainer", "blender3d"):
            # Kalakar fonts built on demand live in the API's media folder — bring them here so captions / 3D text find them
            try:
                from ..config import settings
                client.sync_kalakar_fonts(Path(settings.media_root) / "fonts_kalakar")
            except Exception as e:  # noqa: BLE001
                log.warning("kalakar font sync: %s", e)

        if kind == "prepare":
            prog = _progress(client, job["id"])
            clips_meta = None
            if job["payload"].get("merge"):
                clip_assets = sorted([a for a in assets if a["kind"] == "clip"], key=lambda a: (a.get("meta") or {}).get("order", 0))
                paths = [client.download(a["id"], tmp / "clips" / Path(a["path"]).name) for a in clip_assets]
                if len(paths) == 1 and paths[0].suffix.lower() not in prepare.IMAGE_CLIP:
                    raw = paths[0]
                    clips_meta = [{"name": paths[0].name, "start": 0.0, "end": ffmpeg.probe(raw)["duration"]}]
                else:
                    m = prepare.merge(paths, tmp / "work" / "merged.mp4", on_progress=lambda f, msg: prog(f * 0.3, msg))
                    raw = m["path"]
                    clips_meta = m["boundaries"]
                merged_up = client.upload(job["id"], raw, "raw")
                out = prepare.prepare(raw, tmp / "work", on_progress=lambda f, msg: prog(0.3 + f * 0.7, msg))
                files = [{"kind": "raw", "path": merged_up["path"], "mime": "video/mp4", "meta": {"merged": len(paths) > 1}}]
            else:
                raw = _fetch(client, assets, "raw", tmp)
                out = prepare.prepare(raw, tmp / "work", on_progress=prog)
                files = []
            for f in out["files"]:
                up = client.upload(job["id"], f["path"], f["kind"])
                files.append({"kind": f["kind"], "path": up["path"], "mime": f.get("mime"),
                              "meta": f.get("meta", {})})
            return {"meta": out["meta"], "files": files, "clips": clips_meta}

        if kind == "autocut":
            transcript = project.get("transcript") or {"segments": []}
            duration = float(project["meta"].get("duration") or 0)
            audio = _fetch(client, assets, "audio_asr", tmp, required=False)
            sil, sil_by = (ffmpeg.silences(audio) if audio else []), "loudness"
            from ..engine import vad
            if audio and vad.engine_setting() == "silero":
                smart = vad.silences(audio, duration)
                if smart is not None:
                    sil, sil_by = smart, "silero"
            edl = autocut.build_edl(transcript, duration, sil, job["payload"].get("options"))
            edl.setdefault("stats", {})["silence_engine"] = sil_by
            if not job["payload"].get("visual"):
                return {"edl": edl}
            # transcript-free cut: scene changes (on the 720p proxy) become markers; long dead air is cut by the silences above
            from ..engine import scenes as scn
            proxy = _fetch(client, assets, "proxy", tmp, required=False) or _fetch(client, assets, "raw", tmp, required=False)
            found = []
            if proxy:
                try:
                    found = scn.detect(proxy, threshold=float(job["payload"].get("scene_threshold") or 0.35), min_gap=1.0)
                except Exception as ex:  # noqa: BLE001 — markers are a help, never a reason to fail the cut
                    log.warning("scene detect failed: %s", ex)
            return {"edl": edl, "scenes": found}

        if kind == "render":
            p = job["payload"]
            raw = _fetch(client, assets, "raw", tmp)
            voice_cfg = (p.get("effects") or {}).get("voice") or {}
            # "strong" = the deep-cleaned track from prepare; "light"/"off" start from the original audio
            clean = None if voice_cfg.get("denoise") in ("light", "off") else _fetch(client, assets, "audio_clean", tmp, required=False)
            style = caption_style(p.get("caption_style", "karaoke"))
            preset = platform(p["preset"])
            effects = _resolve_effects(client, p.get("effects"), tmp, assets)
            dub_warn = []
            if effects.pop("_missing", None):
                dub_warn.append("library की कुछ फ़ाइलें (music/sticker/sfx) नहीं मिलीं — उनके बिना render हुआ")
            font_paths = []
            for fid in p.get("fonts") or []:
                try:
                    font_paths.append(str(client.download_library(fid, tmp / "fonts" / f"{fid}.ttf")))
                except Exception as ex:  # noqa: BLE001 — a missing font falls back to the bundled ones
                    log.warning("font %s नहीं मिला: %s", fid, ex)
            st_cfg = (p.get("effects") or {}).get("stems") or {}
            if st_cfg.get("on"):
                # voice isolation: the voice part (with the voice polish) and the music part at their own levels → one track
                sv = _fetch(client, assets, "stem_voice", tmp, required=False)
                sm = _fetch(client, assets, "stem_music", tmp, required=False)
                if sv and sm:
                    from ..engine import effects as fxm, stems as stm
                    vcfg = dict((p.get("effects") or {}).get("voice") or {"preset": "studio"})
                    vfil = fxm.voice_chain({**vcfg, "volume": 1, "fade_in": 0, "fade_out": 0}, float(project["meta"].get("duration") or 0))
                    clean = stm.premix(sv, sm, tmp / "stems_mix.wav", voice_vol=float(st_cfg.get("voice", 1) if st_cfg.get("voice") is not None else 1),
                                       music_vol=float(st_cfg.get("music", 1) if st_cfg.get("music") is not None else 1), voice_filters=vfil)
                    # the polish is in the mix already; the render keeps only level, fades, loudness and width
                    effects["voice"] = {"preset": "off", **{k: vcfg[k] for k in ("volume", "fade_in", "fade_out", "loudness", "width") if k in vcfg}}
                else:
                    dub_warn.append("आवाज़/music अलग वाली files नहीं मिलीं — original आवाज़ से render हुआ (Audio tab में «अलग करें» दोबारा चलाएँ)")
            if effects.get("voice_track_path") and effects.get("voice_track_sig"):
                from ..engine import dub
                edl0 = {"duration": float(project["meta"].get("duration") or 0), "cuts": [], **(project.get("edl") or {})}
                if dub.timeline_sig(edl0, p.get("effects")) != effects["voice_track_sig"]:
                    dub_warn.append("AI voice-over बनने के बाद कट/speed बदले हैं — आवाज़ खिसक सकती है, dub दोबारा बनाएँ")
            rkw = dict(
                video=raw, audio=clean, meta=project["meta"], edl=project["edl"] or
                autocut.build_edl({"segments": []}, float(project["meta"]["duration"])),
                transcript=project.get("transcript"), preset=preset, style=style,
                out_dir=tmp / "out", name=p.get("label") or preset["id"], hook=p.get("hook"),
                clip=p.get("clip"), face_track=p.get("face_track", "auto"),
                focus_x=float(p.get("focus_x", 0.5)), focus_y=float(p.get("focus_y", 0.5)),
                burn_captions=p.get("burn_captions"),
                caption_overrides=p.get("captions"),
                effects={**effects, "font_paths": font_paths},
                encoder_preset=_x264_preset(p), export=p.get("export"),
                on_progress=lambda f, m, _cb=_progress(client, job["id"]): _cb(f * 0.92, m),
            )
            out = None
            import time as _time
            _t0 = _time.time()
            if os.getenv("SEGMENT_RENDER", "1") != "0":
                # pieces cached by their inputs: after a small edit only the changed pieces render again
                from ..engine import segrender
                try:
                    segrender.prune()
                except Exception:  # noqa: BLE001
                    pass
                src_sig = "|".join(f"{a['id']}:{a.get('size')}" for a in assets if a["kind"] in ("raw", "audio_clean", "stem_voice", "stem_music"))
                try:
                    out = segrender.render_segmented(project_id=project["id"], source_sig=src_sig, **rkw)
                    seg = out.get("segmented") or {}
                    log.info("segmented render: %s pieces, %s reused", seg.get("pieces"), seg.get("reused"))
                except ValueError as ex:
                    log.info("single-pass render (%s)", ex)
                except ffmpeg.Cancelled:
                    raise
                except Exception as ex:  # noqa: BLE001 — never lose a render to the cache path
                    log.warning("segmented render failed, rendering in one go: %s", ex)
            if out is None:
                out = render.render(**rkw)
            for f in out["files"]:
                if f.get("kind") == "render":
                    f.setdefault("meta", {})["render_seconds"] = round(_time.time() - _t0, 1)
            # output QA before anyone is asked to approve: black start (cut off), loudness, captions
            qa_warn: list[str] = []
            qa_info: dict = {}
            vid = next((f for f in out["files"] if f.get("kind") == "render"), None)
            if vid is not None and os.getenv("RENDER_QA", "1") != "0":
                _progress(client, job["id"])(0.94, "quality check (काले frames, loudness, captions)")
                try:
                    qa_info = _qa(project, p, preset, vid, out)
                    qa_warn = [f"{preset.get('label')}: {w}" for w in qa_info.get("warnings", [])]
                except Exception as ex:  # noqa: BLE001 — QA must never lose a finished render
                    log.warning("render QA failed: %s", ex)
            files = []
            for f in out["files"]:
                label = p.get("label") or f.get("label")
                up = client.upload(job["id"], f["path"], f["kind"], label)
                files.append({**f, "label": label, "path": up["path"],
                              "meta": {**f.get("meta", {}), "title": p.get("title"), "signature": p.get("signature"), "timeline": p.get("timeline"),
                                       **({"qa": qa_info} if qa_info and f is vid else {})}})
            if effects.get("_cutout_missing"):
                qa_warn = qa_warn + [f"{len(effects['_cutout_missing'])} overlay का cutout अभी नहीं बना — वह पूरा clip दिखा"]
            return {"files": files, "duration": out["duration"], "warnings": out["warnings"] + dub_warn + qa_warn}

        if kind == "explainer":
            # Character Studio 2D: storyboard → voices + scene backgrounds (the main video) + lip-synced
            # character clips (overlays); then the same prepare step every upload gets
            from ..engine.chars import storyboard
            prog = _progress(client, job["id"])
            r = storyboard.build(job["payload"].get("storyboard") or {}, tmp / "story", on_progress=lambda f, m: prog(f * 0.8, m))
            raw_up = client.upload(job["id"], r["bg_video"], "raw")
            files = [{"kind": "raw", "path": raw_up["path"], "mime": "video/mp4", "meta": {"explainer": True}}]
            out = prepare.prepare(r["bg_video"], tmp / "prep", denoise=False, on_progress=lambda f, m: prog(0.8 + f * 0.15, m))
            for f in out["files"]:
                up = client.upload(job["id"], f["path"], f["kind"])
                files.append({"kind": f["kind"], "path": up["path"], "mime": f.get("mime"), "meta": f.get("meta", {})})
            overlays = []
            for i, ov in enumerate(r["overlays"]):
                prog(0.95 + 0.04 * i / max(1, len(r["overlays"])), f"upload {ov['label']}")
                up = client.upload(job["id"], Path(ov["path"]), "charclip", ov["label"])
                overlays.append({**{k: v for k, v in ov.items() if k != "path"}, "path": up["path"]})
            return {"meta": {**out["meta"], "explainer": True, "scenes": r["scenes"], "storyboard": r["spec"]}, "files": files,
                    "overlays": overlays, "transcript": r["transcript"], "duration": r["duration"]}

        if kind in ("char3d", "storyboard3d"):
            # 3D Studio: Chromium (software GL) renders the three.js shot frame by frame, ffmpeg encodes it.
            from ..engine import chars3d as c3
            pl = job["payload"] or {}
            prog = _progress(client, job["id"])
            page_url = os.getenv("CHARS3D_PAGE_URL") or f"{client.base}/assets/3d.html"
            if kind == "char3d":
                if pl.get("glb_id"):
                    prog(0.01, ".glb model ला रहे हैं")
                    pl = {**pl, "glb_path": str(client.download_library(pl["glb_id"], tmp / "glb" / "model.glb"))}
                r = c3.character_clip(pl, tmp / "c3d", page_url=page_url, on_progress=prog)
                prog(0.99, "upload")
                up = client.upload(job["id"], r["file"], "char3d", "char3d")
                poster = client.upload(job["id"], r["poster"], "char3d_poster", "poster") if r.get("poster") and Path(r["poster"]).exists() else None
                return {"duration": r["duration"], "width": r["width"], "height": r["height"], "alpha": r["alpha"], "visemes": r["visemes"], "lines": r["lines"],
                        "files": [{"kind": "char3d", "path": up["path"], "mime": "video/webm" if r["alpha"] else "video/mp4"},
                                  *([{"kind": "char3d_poster", "path": poster["path"], "mime": "image/png"}] if poster else [])]}
            r = c3.storyboard(pl, tmp / "sb3d", page_url=page_url, on_progress=prog)
            prog(0.995, "upload")
            up = client.upload(job["id"], r["file"], "storyboard3d", "explainer")
            return {"duration": r["duration"], "scenes": r["scenes"], "transcript": r["transcript"],
                    "files": [{"kind": "storyboard3d", "path": up["path"], "mime": "video/mp4"}]}

        if kind == "photoai":
            # photo AI on this CPU: background removal (IS-Net / BiRefNet), object eraser (LaMa), upscale (engine/photoai)
            import base64 as _b64
            from ..engine import photoai
            pl = job["payload"] or {}
            prog = _progress(client, job["id"])
            prog(0.05, "photo ला रहे हैं")
            src = client.download_library(pl["library_id"], tmp / "src" / ("in" + (pl.get("ext") or ".png")))
            op = pl.get("op") or "cutout"
            out = tmp / "out" / f"{op}.png"
            prog(0.2, {"cutout": "background हटा रहे हैं", "erase": "मिटा रहे हैं", "upscale": "बड़ा कर रहे हैं"}.get(op, op))
            engine = op
            if op == "cutout":
                photoai.cutout(src, out, pl.get("model") or "fast", bg=pl.get("bg") or None)
                engine = pl.get("model") or "fast"
            elif op == "erase":
                mk = tmp / "mask.png"
                mk.write_bytes(_b64.b64decode(str(pl.get("mask") or "").split(",", 1)[-1]))
                _, engine = photoai.erase(src, mk, out)
            else:
                _, engine = photoai.upscale(src, out, int(pl.get("scale") or 2))
            prog(0.95, "upload")
            up = client.upload(job["id"], out, "photoai", op)
            return {"engine": engine, "op": op, "files": [{"kind": "photoai", "path": up["path"], "mime": "image/png"}]}

        if kind == "scenes":
            # PySceneDetect: a long video / reel → its shots; optionally each shot becomes its own B-roll clip
            from ..engine import scenecut
            pl = job["payload"] or {}
            prog = _progress(client, job["id"])
            prog(0.02, "video ला रहे हैं")
            src = client.download_library(pl["library_id"], tmp / "src" / ("in" + (pl.get("ext") or ".mp4")))
            sc = scenecut.detect(src, min_len=float(pl.get("min_len") or 0.8), on_progress=lambda f, m: prog(0.05 + 0.5 * f, m))
            files = []
            if pl.get("split") and len(sc) > 1:
                chosen = [sc[i] for i in (pl.get("only") or range(len(sc))) if 0 <= int(i) < len(sc)][:60]
                for i, f in enumerate(scenecut.split(src, chosen, tmp / "scenes", on_progress=lambda f, m: prog(0.6 + 0.35 * f, m))):
                    up = client.upload(job["id"], f, "scene", f"scene {i + 1}")
                    files.append({"kind": "scene", "path": up["path"], "mime": "video/mp4", "start": chosen[i]["start"], "end": chosen[i]["end"]})
            return {"scenes": sc, "files": files}

        if kind == "cloudai":
            # open-source GPU models on a rented GPU (fal.ai): LatentSync lip-sync, TRELLIS.2 image → 3D (engine/cloudgpu)
            from ..engine import cloudgpu
            pl = job["payload"] or {}
            prog = _progress(client, job["id"])
            prog(0.02, "files ला रहे हैं")
            if pl.get("op") == "lipsync":
                v = client.download_library(pl["library_id"], tmp / "src" / ("v" + (pl.get("ext") or ".mp4")))
                a = client.download_library(pl["audio_id"], tmp / "src" / ("a" + (pl.get("audio_ext") or ".mp3")))
                out = cloudgpu.lipsync(v, a, tmp / "ls", on_progress=prog)
                up = client.upload(job["id"], out, "cloudai", "lipsync")
                return {"op": "lipsync", "files": [{"kind": "cloudai", "path": up["path"], "mime": "video/mp4"}]}
            if pl.get("op") == "sam3":
                from ..engine import sam3
                v = client.download_library(pl["library_id"], tmp / "src" / ("v" + (pl.get("ext") or ".mp4")))
                r = sam3.cutout(v, tmp / "sam3", prompt=pl.get("prompt") or "", boxes=pl.get("boxes") or None, threshold=float(pl.get("threshold") or 0.4),
                                start=float(pl.get("start") or 0), seconds=float(pl["seconds"]) if pl.get("seconds") else None, bg=pl.get("bg") or None,
                                on_progress=prog)
                up = client.upload(job["id"], r["file"], "cloudai", "sam3")
                return {"op": "sam3", "engine": r["engine"], "note": r["note"], "frames": r["frames"], "coverage": r["coverage"], "usd": r["usd"],
                        "alpha": r["alpha"], "files": [{"kind": "cloudai", "path": up["path"], "mime": "video/webm" if r["alpha"] else "video/mp4"}]}
            if pl.get("op") == "extend":
                v = client.download_library(pl["library_id"], tmp / "src" / ("v" + (pl.get("ext") or ".mp4")))
                out = cloudgpu.extend(v, pl.get("prompt") or "", tmp / "ext", join=pl.get("join", True), on_progress=prog)
                up = client.upload(job["id"], out, "cloudai", "extended")
                return {"op": "extend", "files": [{"kind": "cloudai", "path": up["path"], "mime": "video/mp4"}]}
            img = client.download_library(pl["library_id"], tmp / "src" / ("i" + (pl.get("ext") or ".png")))
            out = cloudgpu.image_to_3d(img, tmp / "t3d", resolution=int(pl.get("resolution") or 1024), on_progress=prog)
            up = client.upload(job["id"], out, "cloudai", "model")
            return {"op": "image3d", "files": [{"kind": "cloudai", "path": up["path"], "mime": "model/gltf-binary"}]}

        if kind == "multicam":
            # 2–4 cameras of one talk → synced by sound, cut to whoever speaks (engine/multicam)
            from ..engine import multicam as MC
            pl = job["payload"] or {}
            prog = _progress(client, job["id"])
            prog(0.01, "cameras ला रहे हैं")
            vids = [client.download_library(i, tmp / "src" / f"cam{n}{e or '.mp4'}") for n, (i, e) in enumerate(zip(pl["library_ids"], pl.get("exts") or []))]
            r = MC.render(vids, tmp / "mc", wide=pl.get("wide"), min_shot=float(pl.get("min_shot") or 2.0), wide_every=float(pl.get("wide_every") or 0),
                          audio_from=pl.get("audio_from", 0), size=pl.get("size") or "auto", on_progress=prog)
            up = client.upload(job["id"], r["file"], "multicam", "multicam")
            return {k: r[k] for k in ("w", "h", "duration", "shots", "sync", "weak_sync", "seconds_per_camera", "segments")} | {
                "engine": f"{r['shots']} shots", "files": [{"kind": "multicam", "path": up["path"], "mime": "video/mp4"}]}

        if kind == "audiogram":
            # podcast / voice / song → video with a live waveform, cover, title and (optional) captions (engine/audiogram)
            from ..engine import audiogram as AG
            pl = job["payload"] or {}
            prog = _progress(client, job["id"])
            prog(0.02, "files ला रहे हैं")
            aud = client.download_library(pl["library_id"], tmp / "src" / ("a" + (pl.get("ext") or ".mp3")))
            img = client.download_library(pl["image_id"], tmp / "src" / ("i" + (pl.get("image_ext") or ".jpg"))) if pl.get("image_id") else None
            words, warn = [], None
            if pl.get("captions"):
                try:
                    from .transcribe import transcribe_file
                    from ..engine.autocut import words_of
                    st = float(pl.get("start") or 0)
                    tr = transcribe_file(aud, language=pl.get("language") or "hi", window=(st, st + float(pl.get("seconds") or AG.MAX_SECONDS)),
                                         on_progress=lambda f, m: prog(0.05 + f * 0.35, "captions: " + m))
                    words = words_of(tr)
                except Exception as e:  # noqa: BLE001 — captions are a bonus; the audiogram still gets made
                    warn = f"captions नहीं बने ({str(e)[:120]})"
            r = AG.render(aud, tmp / "ag", image=img, title=pl.get("title") or "", subtitle=pl.get("subtitle") or "", size=pl.get("size") or "9:16",
                          style=pl.get("style") or "bars", color=pl.get("color") or "#f5b83d", bg=pl.get("bg") or "#101418",
                          start=float(pl.get("start") or 0), seconds=float(pl["seconds"]) if pl.get("seconds") else None, words=words,
                          on_progress=lambda f, m: prog(0.4 + f * 0.58, m))
            up = client.upload(job["id"], r["file"], "audiogram", "audiogram")
            return {"w": r["w"], "h": r["h"], "duration": r["duration"], "captions": len(words), "warning": warn,
                    "files": [{"kind": "audiogram", "path": up["path"], "mime": "video/mp4"}]}

        if kind == "lottie":
            # Lottie → transparent webm (engine/lottie: lottie-web in headless Chromium), texts / font / colour customised
            from ..api import fonts_api
            from ..engine import lottie as L
            pl = job["payload"] or {}
            prog = _progress(client, job["id"])
            if pl.get("starter"):
                anim = L.load(L.starter_dir() / f"{pl['starter']}.json")
            else:
                anim = L.load(client.download_library(pl["library_id"], tmp / "src" / ("a" + (pl.get("ext") or ".json"))))
            cat = [*fonts_api.gen_catalog(), *fonts_api.catalog()]

            def fam_file(family):
                e = next((c for c in cat if c["family"] == family), None)
                if not e:
                    return None
                f = (e.get("files") or {})
                return fonts_api.font_path(f.get("bold") or f.get("regular") or next(iter(f.values()), ""))

            font = (pl["font"], "") if pl.get("font") and fam_file(pl["font"]) else None
            anim = L.customize(anim, texts_in=pl.get("texts") or {}, font=font, tint=pl.get("tint") or None, hindi_font=("Mukta", ""))
            r = L.render(anim, tmp / "lot", size=int(pl.get("size") or 1080), loops=int(pl.get("loops") or 1), speed=float(pl.get("speed") or 1),
                         font_resolver=fam_file, on_progress=prog)
            up = client.upload(job["id"], r["file"], "lottie", pl.get("name") or "lottie")
            pu = client.upload(job["id"], r["poster"], "lottie_poster", "poster")
            return {"w": r["w"], "h": r["h"], "duration": r["duration"], "files": [{"kind": "lottie", "path": up["path"], "mime": "video/webm"},
                                                                                {"kind": "lottie_poster", "path": pu["path"], "mime": "image/png"}]}

        if kind == "manim":
            # 📊 Manim animated chart (engine/manimgen) — the font file is registered with Pango so Hindi shapes right
            from ..api import fonts_api
            from ..engine import manimgen
            pl = dict(job["payload"] or {})
            cat = [*fonts_api.gen_catalog(), *fonts_api.catalog()]
            e = next((c for c in cat if c["family"] == pl.get("font")), None) or next((c for c in cat if c["family"] == "Mukta"), None)
            ff = None
            if e:
                files = e.get("files") or {}
                ff = fonts_api.font_path(files.get("bold") or files.get("regular") or "")
                pl["font_family"] = e["family"]
            r = manimgen.render(pl, tmp / "mn", on_progress=_progress(client, job["id"]), font_file=ff)
            up = client.upload(job["id"], r["file"], "manim", pl.get("name") or "chart")
            files_out = [{"kind": "manim", "path": up["path"], "mime": "video/webm" if r["alpha"] else "video/mp4"}]
            if r.get("poster"):
                pu = client.upload(job["id"], r["poster"], "manim_poster", "poster")
                files_out.append({"kind": "manim_poster", "path": pu["path"], "mime": "image/png"})
            return {"alpha": r["alpha"], "duration": r["duration"], "w": r["w"], "h": r["h"], "files": files_out}

        if kind == "enhance":
            # video upscale / smooth / slow-motion (engine/enhance: Real-ESRGAN + RIFE on a Vulkan GPU, else ffmpeg)
            from ..engine import enhance
            return enhance.handle_job(client, job, tmp, on_progress=_progress(client, job["id"]))

        if kind == "blender3d":
            # Blender 3D: text / logo / model → ray-traced frames (engine/blender3d) → mp4, alpha webm or png
            import time as _t
            from ..engine import blender3d as b3
            pl = dict(job["payload"] or {})
            prog = _progress(client, job["id"])
            t0 = _t.time()
            prog(0.01, "आकार बना रहे हैं")
            spec = {k: v for k, v in pl.items() if k not in ("text", "font", "font_file", "font_library_id", "logo_library_id",
                                                              "model_library_id", "bg_library_id", "own_colors", "user_id", "name", "model_ext")}
            if pl.get("mode") == "text":
                if pl.get("font_library_id"):
                    font = client.download_library(pl["font_library_id"], tmp / "font" / "font.ttf")
                else:
                    from ..api import fonts_api
                    font = fonts_api.font_path(pl.get("font_file") or "")
                    if not font:
                        from ..config import settings
                        cand = Path(settings.media_root) / "fonts_kalakar" / str(pl.get("font_file") or "")
                        font = cand if cand.is_file() else fonts_api.FONTS_DIR / "VividoraShahi-Regular.ttf"
                spec["parts"] = b3.text_parts(pl["text"], font)
            elif pl.get("mode") == "logo":
                img = client.download_library(pl["logo_library_id"], tmp / "logo" / "logo.img")
                spec["parts"] = b3.logo_parts(img, own_colors=pl.get("own_colors", True))
            else:
                spec["model"] = str(client.download_library(pl["model_library_id"], tmp / "model" / ("model" + (pl.get("model_ext") or ".glb"))))
            photo = client.download_library(pl["bg_library_id"], tmp / "bg" / "bg.img") if pl.get("bg_library_id") else None
            r = b3.render(spec, tmp / "b3d", on_progress=prog, photo=photo)
            prog(0.99, "upload")
            up = client.upload(job["id"], r["file"], "blender3d", pl.get("name") or "3D")
            files = [{"kind": "blender3d", "path": up["path"], "mime": "image/png" if r["still"] else ("video/webm" if r["alpha"] else "video/mp4")}]
            if not r["still"] and r.get("poster"):
                pu = client.upload(job["id"], r["poster"], "blender3d_poster", "poster")
                files.append({"kind": "blender3d_poster", "path": pu["path"], "mime": "image/png"})
            return {k: r[k] for k in ("alpha", "still", "duration", "width", "height", "frames", "engine", "tried")} | {
                "seconds": round(_t.time() - t0), "files": files}

        if kind == "compress":
            from ..engine import compress as cmp
            pl = job["payload"] or {}
            prog = _progress(client, job["id"])
            prog(0.01, "file ला रहे हैं")
            if pl.get("library_id"):
                src = client.download_library(pl["library_id"], tmp / "src" / pl["library_id"])
            else:
                src = client.download(pl["asset_id"], tmp / "src" / "asset.bin")
            info = ffmpeg.probe(src)
            plan = cmp.plan(info, target_mb=float(pl.get("target_mb") or 0), max_h=int(pl.get("max_h") or 1080),
                            fps=float(pl.get("fps") or 0), audio_kbps=int(pl.get("audio_kbps") or 96), crf=int(pl.get("crf") or 0))
            prog(0.03, f"{plan['width']}×{plan['height']} @ {plan['fps']:g} fps, {plan['video_kbps'] or 'CRF ' + str(plan['crf'])} kbps")
            stem = Path(str(pl.get("name") or "video")).stem[:60] or "video"
            out = tmp / "out" / f"{stem}.mp4"
            r = cmp.run(src, out, plan, on_progress=lambda f, m: prog(0.03 + f * 0.95, m), label="compress")
            prog(0.99, "upload")
            up = client.upload(job["id"], out, "compress", "compress")
            return {**r, "source_size": src.stat().st_size, "plan": {k: v for k, v in plan.items() if k != "warnings"},
                    "files": [{"kind": "compress", "path": up["path"], "mime": "video/mp4"}]}

        if kind == "stems":
            # voice isolation: the recording → a voice part and a music / background part (engine/stems.py)
            from ..engine import stems as stm
            pl = job["payload"] or {}
            prog = _progress(client, job["id"])
            prog(0.01, "file ला रहे हैं")
            if pl.get("library_id"):
                src = client.download_library(pl["library_id"], tmp / "src" / pl["library_id"])
                clean = None
            else:
                src = _fetch(client, assets, "raw", tmp)
                clean = _fetch(client, assets, "audio_clean", tmp, required=False)
            r = stm.separate(src, tmp / "stems", method=pl.get("method"), clean=clean, on_progress=prog)
            prog(0.99, "upload")
            files = []
            for part in ("voice", "music"):
                out = tmp / "stems" / f"{part}.m4a"
                ffmpeg.run(["-i", str(r[part]), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], label="stems encode")
                up = client.upload(job["id"], out, f"stem_{part}", part)
                files.append({"kind": f"stem_{part}", "path": up["path"], "mime": "audio/mp4"})
            return {"files": files, "method": r["method"], "duration": r["duration"], "cost": r["cost"], "note": r.get("note") or ""}

        if kind == "dub":
            from ..engine import tts
            prog = _progress(client, job["id"])
            return tts.handle_job(client, job, tmp / "dub", on_progress=prog)

        if kind == "publish":
            from .. import publish as pubmod
            p = job["payload"]
            video = thumb = None
            if p["platform"] == "youtube" and not p.get("dry_run"):
                video = client.download(p["asset_id"], tmp / "upload.mp4")
                if p.get("thumb_asset_id"):
                    try:
                        thumb = client.download(p["thumb_asset_id"], tmp / "thumb.jpg")
                    except Exception:
                        thumb = None
            prog = _progress(client, job["id"])
            try:
                r = pubmod.run(p["platform"], p.get("secrets") or {}, p.get("payload") or {}, video=video,
                               public_url=p.get("public_url"), thumb=thumb, dry_run=bool(p.get("dry_run")),
                               on_progress=lambda f: prog(f, "upload हो रहा है"), captions_srt=p.get("captions_srt"))
            except pubmod.PublishError as e:
                err = RuntimeError(str(e))
                err.no_retry = not e.retry
                raise err from None
            return r

        if kind in ("montage_plan", "montage") and (kind == "montage_plan" or job["payload"].get("plan")):
            from ..engine import beatcut
            p = job["payload"]
            lib = tmp / "lib"
            prog = _progress(client, job["id"])
            local = {}
            missing = []
            for n, item in enumerate(p.get("clips") or []):
                prog(0.0, f"clips ला रहे हैं {n + 1}/{len(p.get('clips') or [])}")
                try:
                    path = client.download_library(item["id"], lib / item["id"])
                except urllib.error.HTTPError as e:
                    if e.code != 404:
                        raise
                    missing.append(item.get("name") or item["id"])   # file gone from the library (share dropped, deleted) — skip it
                    continue
                k = "image" if (path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") or _is_image(path)) else "video"
                local[item["id"]] = {"path": path, "kind": k}
            if not local:
                raise ValueError("कोई clip नहीं मिली — library में files जाँचें (D: drive share बंद तो नहीं?)")
            try:
                music = client.download_library(p["music"], lib / p["music"])
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    raise ValueError("song की file library में नहीं मिली — दूसरा song चुनें") from None
                raise
            th = p.get("theme_opts") or {}
            if kind == "montage_plan":
                prog(0.02, "song सुन रहे हैं — beats, drops, सबसे जोशीला हिस्सा")
                max_s = float(p.get("max_seconds", 30) or 0)
                mu = beatcut.music(music, max_s if max_s > 0 else 10_000)
                infos, bad = [], []
                names = {it["id"]: it.get("name") for it in (p.get("clips") or [])}
                for n, (cid, c) in enumerate(local.items()):
                    prog(0.05 + 0.85 * n / max(1, len(local)), f"clip {n + 1}/{len(local)} देख रहे हैं — best moments, चेहरा, आवाज़")
                    try:
                        infos.append({"id": cid, **beatcut.clip(c["path"], c["kind"])})
                    except ffmpeg.Cancelled:
                        raise
                    except Exception as e:  # noqa: BLE001 — one bad file must not sink the whole montage
                        log.warning("montage clip %s skipped: %s", cid, e)
                        bad.append(names.get(cid) or cid)
                if not infos:
                    raise ValueError("कोई clip पढ़ी नहीं जा सकी — files जाँचें")
                prog(0.92, "beat plan बन रहा है — cuts, effects, slow-mo")
                pl = beatcut.plan(mu, infos, max_seconds=max_s, pace=th.get("pace") or p.get("pace") or "auto",
                                  effects=th.get("effects_level") or p.get("effects_level") or "auto",
                                  min_cut=float(th.get("min_cut", 0.4)), max_cut=float(th.get("max_cut", 2.2)),
                                  slowmo=bool(th.get("slowmo", p.get("slowmo", True))), seed=int(p.get("seed", 7)),
                                  fx_strong=th.get("fx_strong"), fx_soft=th.get("fx_soft"), speed_ramp=bool(th.get("speed_ramp", True)),
                                  pins=[x for x in (p.get("pins") or []) if x in local],
                                  intro=bool(p.get("intro", th.get("intro", False))), outro=bool(p.get("outro", th.get("outro", False))))
                pl["clip_info"] = {i["id"]: {"kind": i["kind"], "w": i["w"], "h": i["h"], "duration": i["duration"]} for i in infos}
                pl["theme"] = th.get("theme_id") or ""
                bad = missing + bad
                if bad:
                    pl["warnings"] = [f"{len(bad)} clip छोड़ी (file नहीं मिली / पढ़ी नहीं जा सकी): {', '.join(str(b) for b in bad[:5])}"]
                return {"plan": pl}
            for cid, c in local.items():
                try:
                    pr = ffmpeg.probe(c["path"])
                    c.update(w=pr.get("width"), h=pr.get("height"))
                except Exception:  # noqa: BLE001
                    pass
            wm = client.download_library(p["watermark"], lib / p["watermark"]) if p.get("watermark") else None
            preset, enc_preset = _montage_quality(platform(p.get("preset", "ig-reel")), p.get("quality"), p.get("size"))
            texts = list(p.get("texts") or [])
            if p.get("text_mode") == "names" or (p.get("text_mode") == "beats" and not texts):
                # words from the clip names: "bike_ride.mp4" → "bike ride"
                seen = set()
                for it in p.get("clips") or []:
                    w = re.sub(r"[_\-]+", " ", re.sub(r"\.[a-z0-9]+$", "", str(it.get("name") or ""), flags=re.I)).strip()
                    w = re.sub(r"^(img|vid|mov|dsc|pxl|video|clip)[ _]*\d*$", "", w, flags=re.I).strip()
                    if w and w.lower() not in seen:
                        seen.add(w.lower())
                        texts.append(w[:24])
            look = th.get("look") if th.get("look") and p.get("look") in (None, "", "auto") else p.get("look") or "auto"
            prog(0.0, "video बन रहा है — reframe, effects, रंग, text, music")
            out = beatcut.render(pl=p["plan"], clips=local, music_path=music, out_dir=tmp / "out", name=preset["id"], preset=preset,
                                 texts=texts, look=(f"{look}@{p['look_feel']}" if p.get("look_feel") else look), reframe=p.get("reframe") or "smart",
                                 font=p.get("font") or th.get("font") or "Poppins", text_color=p.get("text_color") or th.get("text_color") or "#FFFFFF",
                                 text_size=float(p.get("text_size") or th.get("text_size") or 0.07), watermark=wm,
                                 encoder_preset=enc_preset, on_progress=prog,
                                 text_style=th.get("text_style") if p.get("theme_text", True) else None,
                                 text_mode="beats" if p.get("text_mode") in ("beats", "names") else "bars",
                                 intro_text=str(p.get("intro_text") or ""), outro_text=str(p.get("outro_text") or ""),
                                 text_pos=tuple(p["text_pos"]) if p.get("text_pos") else None, title_pos=tuple(p["title_pos"]) if p.get("title_pos") else None,
                                 text_user=tuple(p.get("text_user") or ()),
                                 beat_only=bool(p.get("beat_only", False)), keep_clip_audio=bool(p.get("keep_clip_audio", False)))
            warns = _montage_voice(client, p, assets, out, tmp)
            files = []
            for f in out["files"]:
                up = client.upload(job["id"], f["path"], f["kind"], f.get("label"))
                files.append({**f, "path": up["path"]})
            return {"files": files, "duration": out["duration"], "bpm": out["bpm"], "segments": out["segments"], "warnings": warns}

        if kind == "montage":
            p = job["payload"]
            lib = tmp / "lib"
            clips = []
            for item in p.get("clips") or []:
                path = client.download_library(item["id"], lib / item["id"])
                kind_ = "image" if (path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") or _is_image(path)) else "video"
                clips.append({"path": path, "type": kind_, "duration": item.get("duration")})
            music = client.download_library(p["music"], lib / p["music"])
            wm = client.download_library(p["watermark"], lib / p["watermark"]) if p.get("watermark") else None
            preset, enc_preset = _montage_quality(platform(p.get("preset", "ig-reel")), p.get("quality"), p.get("size"))
            out = montage.render(clips=clips, music=music, out_dir=tmp / "out", name=preset["id"], preset=preset,
                                 texts=p.get("texts") or [], look=p.get("look", "none"), every=int(p.get("every", 2)),
                                 max_seconds=float(p.get("max_seconds", 30)), flash=bool(p.get("flash", True)),
                                 font=p.get("font") or "Poppins", text_color=p.get("text_color") or "#FFFFFF",
                                 text_size=float(p.get("text_size", 0.07)), watermark=wm, seed=int(p.get("seed", 7)),
                                 text_pos=tuple(p["text_pos"]) if p.get("text_pos") else None,
                                 encoder_preset=enc_preset, on_progress=_progress(client, job["id"]))
            warns = _montage_voice(client, p, assets, out, tmp)
            files = []
            for f in out["files"]:
                up = client.upload(job["id"], f["path"], f["kind"], f.get("label"))
                files.append({**f, "path": up["path"]})
            return {"files": files, "duration": out["duration"], "bpm": out["bpm"], "segments": out["segments"], "warnings": warns}

        if kind == "matte":
            # person cutout of the main video, on the 720p proxy (same size / clock as the editor's preview)
            from ..engine import matting
            proxy = _fetch(client, assets, "proxy", tmp)
            info = ffmpeg.probe(proxy)
            out = tmp / "alpha.mp4"
            pl = job["payload"] or {}
            r = matting.matte(proxy, out, width=info["width"], height=info["height"], fps=float(info["fps"]),
                              duration=float(info["duration"]), quality=pl.get("quality") or "balanced",
                              downsample=float(pl["downsample"]) if pl.get("downsample") else None,
                              resets=_matte_resets(project), on_progress=_progress(client, job["id"]))
            up = client.upload(job["id"], out, "alpha")
            return {"files": [{"kind": "alpha", "path": up["path"], "mime": "video/mp4", "meta": r}]}

        if kind == "matte_lib":
            # person cutout of a library video ("सिर्फ़ इंसान" overlay) — stored on the library item (cutout.py)
            from ..engine import matting
            pl = job["payload"] or {}
            src = client.download_library(pl["library_id"], tmp / "lib" / pl["library_id"])
            info = ffmpeg.probe(src)
            if not info.get("width") or float(info.get("duration") or 0) <= 0:
                raise ValueError("यह library item video नहीं है")
            q = pl.get("quality") or "balanced"
            size = matting.plan(info["width"], info["height"], q, out_short=720 if q != "hair" else 1080)["out"]
            out = tmp / "alpha_lib.mp4"
            r = matting.matte(src, out, width=info["width"], height=info["height"], fps=float(info["fps"] or 30),
                              duration=float(info["duration"]), quality=q, out_size=size,
                              on_progress=_progress(client, job["id"]))
            up = client.upload(job["id"], out, "alpha_lib")
            return {"files": [{"kind": "alpha_lib", "path": up["path"], "mime": "video/mp4",
                               "meta": {**r, "library_id": pl["library_id"]}}]}

        if kind == "shorts_plan":
            o = job["payload"].get("options") or {}
            clips = shorts.plan(project.get("transcript") or {}, float(project["meta"].get("duration") or 0),
                                project.get("edl"), count=int(o.get("count", 5)), min_len=float(o.get("min_len", 22)),
                                max_len=float(o.get("max_len", 58)), language=project.get("language", "hi"))
            return {"clips": clips}

        if kind == "yt_shorts":
            from ..engine import ytshorts
            pl = job["payload"]
            prog = _progress(client, job["id"])
            prog(0.02, "YouTube से download हो रहा है")
            info = ytshorts.download_yt(pl["url"], tmp / "yt")
            raw_path = info["path"]
            # Upload the raw video
            prog(0.30, "video upload हो रहा है")
            raw_up = client.upload(job["id"], raw_path, "raw")
            # Run prepare (proxy, audio, waveform)
            prog(0.35, "video जाँच — preview, audio")
            prep_out = prepare.prepare(raw_path, tmp / "prep",
                                       on_progress=lambda f, m: prog(0.35 + f * 0.30, m))
            prep_files = [{"kind": "raw", "path": raw_up["path"], "mime": "video/mp4"}]
            for f in prep_out["files"]:
                up = client.upload(job["id"], f["path"], f["kind"])
                prep_files.append({"kind": f["kind"], "path": up["path"], "mime": f.get("mime"),
                                   "meta": f.get("meta", {})})
            # Transcribe if auto_edit
            transcript = {}
            highlights = []
            if pl.get("auto_edit"):
                audio_asr = next((Path(f["path"]) for f in prep_out["files"] if f["kind"] == "audio_asr"), None)
                if audio_asr and audio_asr.exists():
                    prog(0.68, "transcript बन रहा है")
                    try:
                        from .transcribe import transcribe_file
                        transcript = transcribe_file(audio_asr, language="hi",
                                                     on_progress=lambda f_, m: prog(0.68 + f_ * 0.20, m))
                    except Exception as e:  # noqa: BLE001
                        log.warning("yt-shorts transcribe failed: %s", e)
                if transcript.get("segments"):
                    prog(0.90, "highlights ढूँढ रहे हैं")
                    highlights = ytshorts.find_highlights(
                        transcript, info["duration"],
                        count=int(pl.get("count", 5)),
                        min_len=float(pl.get("min_len", 25)),
                        max_len=float(pl.get("max_len", 58)),
                    )
            prog(0.98, "project बन रहा है")
            return {
                "title": info["title"],
                "duration": info["duration"],
                "video_id": info["video_id"],
                "channel": info["channel"],
                "thumbnail": info.get("thumbnail", ""),
                "meta": prep_out["meta"],
                "files": prep_files,
                "transcript": transcript,
                "highlights": highlights,
                "format": pl.get("format", "shorts"),
            }

        if kind == "transcribe":
            from .transcribe import transcribe_file
            audio = _fetch(client, assets, "audio_asr", tmp)
            pl = job["payload"]
            prog = _progress(client, job["id"])
            if pl.get("align_only"):
                # a transcript that came from a subtitle file: only its word times are refined (WhisperX, when installed)
                from ..engine import align
                tr0 = project.get("transcript") or {"segments": []}
                prog(0.3, "SRT के शब्दों का समय आवाज़ से मिला रहा हूँ")
                tr1, n_al = align.refine(tr0, audio, pl.get("language", "hi"))
                log.info("srt alignment: %s words moved", n_al)
                return {"transcript": {**tr1, "fixes_applied": tr0.get("fixes_applied", 0)}}
            rng = pl.get("range")
            window = (float(rng[0]), float(rng[1])) if isinstance(rng, (list, tuple)) and len(rng) == 2 else None
            from ..engine import cloudasr, meter
            dur_a = float((project.get("meta") or {}).get("duration") or 0)
            eng = cloudasr.engine(dur_a, window=bool(window))
            can_local = os.getenv("TRANSCRIBE_LOCAL", "").lower() in ("1", "true", "yes") or os.getenv("WHISPER_MODEL") == "stub"
            if eng == "local" and not can_local:      # this worker took the job only because the cloud was switched on
                eng = cloudasr.first_cloud() or "local"
            tr = None
            if eng != "local":
                svc = "fal_whisper" if eng == "fal" else "runpod_whisper"
                try:
                    meter.check(svc)
                    tr = cloudasr.transcribe(audio, engine_name=eng, language=pl.get("language", "hi"), prompt=pl.get("prompt"), work=tmp / "asr",
                                             window=window, on_progress=lambda f, m: prog(f * 0.93, m))
                    meter.add(svc, f"{project.get('title') or 'video'} · {tr['audio_seconds'] / 60:.1f} min",
                              tr["audio_seconds"] / 60 if eng == "fal" else tr["cloud_seconds"])
                    from ..engine import wordfix
                    tr = wordfix.clean_transcript(tr) or tr
                except Exception as e:  # noqa: BLE001 — the cloud is an accelerator, never the only way
                    if not can_local:
                        raise RuntimeError(f"cloud transcript नहीं बना ({eng}): {str(e)[:200]} — और इस server पर local transcript चालू नहीं है (TRANSCRIBE_LOCAL=1)") from None
                    log.warning("cloud transcript (%s) failed, making it here: %s", eng, e)
                    prog(0.02, f"{eng} से नहीं बना — इसी server पर बना रहे हैं")
                    tr = None
            if tr is None:
                tr = transcribe_file(audio, language=pl.get("language", "hi"), prompt=pl.get("prompt"),
                                     on_progress=lambda f, m: prog(f * 0.93, m), window=window,
                                     alternatives=int(pl.get("alternatives", 0) or 0), model=pl.get("model") or None)
            if not window:
                from ..engine import align
                if align.wanted() and align.available():
                    prog(0.94, "शब्दों का समय ठीक कर रहा हूँ (WhisperX)")
                    tr, n_al = align.refine(tr, audio, pl.get("language", "hi"))
                    log.info("word alignment: %s words moved", n_al)
            from ..engine import vocab
            tr, nfix = vocab.apply_fixes(tr, pl.get("fixes"))
            for alt in tr.get("alts") or []:
                vocab.apply_fixes({"segments": [alt]}, pl.get("fixes"))
                alt["text"] = " ".join(w["w"] for w in alt.get("words") or [])
            npol = 0
            if pl.get("polish", True) and not window:  # one line: speed first, the creator picks / edits
                prog(0.95, "AI से spelling सुधार")
                try:
                    tr, npol = vocab.llm_polish(tr, tr.get("language") or pl.get("language", "hi"), pl.get("context", ""))
                except Exception as e:  # noqa: BLE001 — polishing is optional
                    log.warning("llm polish failed: %s", e)
            tr["fixes_applied"], tr["polished_words"] = nfix, npol
            return {"transcript": tr}

        raise ValueError(f"unknown job kind {kind}")


def sweep_tmp(max_age_hours: float = 6.0) -> int:
    """Delete work folders (vividora_*) left in the temp dir by a job that was killed or crashed — each can hold the
    source video and half-made renders. Only folders nobody touched for max_age_hours go. Returns how many were removed."""
    import shutil
    import time
    n = 0
    limit = time.time() - max_age_hours * 3600
    for d in Path(tempfile.gettempdir()).glob("vividora_*"):
        try:
            newest = max([d.stat().st_mtime] + [f.stat().st_mtime for f in d.rglob("*")])
            if d.is_dir() and newest < limit:
                shutil.rmtree(d, ignore_errors=True)
                n += 1
        except OSError:
            continue
    return n


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    swept = sweep_tmp()
    if swept:
        log.info("removed %s old work folder(s) from the temp dir", swept)
    base = os.getenv("API_URL", "http://127.0.0.1:8000")
    token = os.getenv("WORKER_TOKEN", "dev-worker-token")
    name = os.getenv("WORKER_NAME", f"cpu@{socket.gethostname()}")
    kinds = ["prepare", "autocut", "render", "shorts_plan", "publish", "montage", "montage_plan", "compress", "explainer", "char3d", "storyboard3d", "yt_shorts", "stems"]
    try:
        if not os.getenv("VIVIDORA_MATTE_MOCK"):
            import onnxruntime  # noqa: F401
        kinds += ["matte", "matte_lib"]
    except ImportError:
        log.warning("onnxruntime नहीं — cutout (matte) jobs इस worker पर नहीं चलेंगे")
    local_asr = os.getenv("TRANSCRIBE_LOCAL", "").lower() in ("1", "true", "yes")
    if local_asr:
        kinds.append("transcribe")
    if os.getenv("TTS_LOCAL", "").lower() in ("1", "true", "yes"):
        kinds.append("dub")  # AI voice-over on CPU — works, but slow (normally the GPU worker does it)
    from ..engine import blender3d as _b3
    if _b3.available()["ok"]:
        kinds.append("blender3d")  # only a worker that has Blender takes the 3D renders
    kinds += ["photoai", "enhance", "scenes", "lottie", "audiogram", "multicam"]
    from ..engine import manimgen as _mg
    if _mg.available()["ok"]:
        kinds.append("manim")
    if os.getenv("FAL_KEY"):
        kinds.append("cloudai")  # LatentSync / TRELLIS.2 on fal.ai
    # lanes: a "quick" worker only takes the short pipeline steps, so a new upload's transcript / cuts / plan
    # never wait behind a long render running on the "heavy" worker (docker compose --profile quick up -d)
    lane = (os.getenv("WORKER_LANE") or "all").lower()
    if lane == "quick":
        kinds = [k for k in kinds if k not in HEAVY_KINDS]
    elif lane == "heavy":
        kinds = [k for k in kinds if k in HEAVY_KINDS]
    client = ApiClient(base, token, name)

    def live_kinds() -> list[str]:
        """Transcripts are taken by this worker when it can make them itself, or when the dashboard says "on fal.ai /
        RunPod" (then this CPU worker only sends the audio out) — the setting can change while the worker runs."""
        from ..engine import cloudasr
        out = list(kinds)
        if not local_asr and lane != "heavy" and cloudasr.engine_setting() != "local" and cloudasr.first_cloud():
            out.append("transcribe")
        # AI voice-over with a cloud voice (fal.ai / ElevenLabs): this worker only sends the text out
        if "dub" not in out and lane != "quick" and (os.getenv("FAL_KEY") or os.getenv("ELEVENLABS_API_KEY") or os.getenv("RUNPOD_API_KEY")):
            out.append("dub")
        return out
    run_loop(client, live_kinds, handle, poll=float(os.getenv("POLL_SECONDS", "3")),
             info={"ffmpeg": ffmpeg.have("ffmpeg"), "deepfilter": ffmpeg.have("deep-filter"), "lane": lane},
             once=os.getenv("ONCE") == "1")


if __name__ == "__main__":
    main()
