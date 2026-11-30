"""FFmpeg fallback engine — renders the simple scene types with the server's own FFmpeg + libass path
(engine/textfx.title_events → captions.build_ass → `ass=…:shaping=complex`), so a scene JSON always renders
even when the Node sidecar is down. No chart (needs a real canvas). Kinetic text shows each page of words with
textfx's word-by-word animation; per-word highlight colours are a sidecar-only feature. model3d is drawn from the
snapshot PNG of each shot (engine/product3d.expand_for_ffmpeg): slow zoom around the part, leader line + label.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from .. import ffmpeg, scenejson, textfx
from ..captions import build_ass
from ..render import FONTS_DIR, fonts_with
from .base import Engine, ProgressFn, RenderError

FAMILY = {"Baloo2": "Baloo 2", "NotoSansDevanagari": "Noto Sans Devanagari"}
ANIM_IN = {"pop": "pop", "fade": "fade", "slide_up": "slide_up", "typewriter": "typewriter", "zoom": "zoom_in", "none": "none"}
WORD_ANIM = {"pop": "word_pop", "fade": "word_fade", "slide_up": "word_fade", "typewriter": "typewriter",
             "zoom": "word_pop", "none": "none"}
_FILTERS: dict[str, bool] = {}


def _has_filter(name: str) -> bool:
    if name not in _FILTERS:
        try:
            out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True, timeout=30).stdout
        except (OSError, subprocess.SubprocessError):
            out = ""
        _FILTERS[name] = f" {name} " in out
    return _FILTERS[name]


def _c(hex_color: str) -> str:
    return "0x" + hex_color.lstrip("#")


def ducking_filter(voice: str, music: str, out: str, *, voice_vol: float, music_vol: float, duck: bool,
                   duck_db: float, total: float, fade_out: float) -> list[str]:
    """voice + music → one track; music ducks under the voice (sidechaincompress) and fades out at the end. Same
    recipe as the sidecar's render-service/lib/audio.mjs (keep the two in step)."""
    fo = f",afade=t=out:st={max(0.0, total - fade_out):.3f}:d={fade_out:.3f}" if fade_out > 0 else ""
    ratio = max(2.0, min(20.0, duck_db))
    ch = [f"[{voice}]aresample=48000,aformat=channel_layouts=stereo,volume={voice_vol:.3f},apad[vo]"]
    ch.append(f"[{music}]aresample=48000,aformat=channel_layouts=stereo,volume={music_vol:.3f}[mu]")
    if duck:
        ch.append("[vo]asplit=2[vo1][vsc]")
        ch.append(f"[mu][vsc]sidechaincompress=threshold=0.02:ratio={ratio:.1f}:attack=20:release=350{fo}[mud]")
        ch.append(f"[vo1][mud]amix=inputs=2:duration=first:normalize=0[{out}]")
    else:
        ch.append(f"[mu]anull{fo}[muf]")
        ch.append(f"[vo][muf]amix=inputs=2:duration=first:normalize=0[{out}]")
    return ch


class FFmpegSceneEngine(Engine):
    name = "ffmpeg"
    label = "FFmpeg (fallback)"
    licence = "LGPL/GPL FFmpeg — server पर पहले से (already on the server)"
    types = ("kinetic_text", "title_card", "image_kenburns", "video_clip", "callout", "lower_third", "cta", "model3d")

    def __init__(self, media_root: Path | None = None):
        self._media_root = media_root

    def available(self) -> tuple[bool, str]:
        if not ffmpeg.have("ffmpeg"):
            return False, "ffmpeg नहीं मिला (ffmpeg not installed)"
        return True, ""

    # ---- assets
    def _roots(self) -> list[Path]:
        if self._media_root:
            return [self._media_root]
        from ...config import settings
        return [r for r in (settings.media_root, settings.raw_root, settings.data_root) if r]

    def resolve(self, ref: str, work: Path) -> Path:
        if ref.startswith(("http://", "https://")):
            dst = work / f"dl-{abs(hash(ref)) % 10**10}{Path(ref.split('?')[0]).suffix[:6]}"
            if not dst.exists():
                try:
                    urllib.request.urlretrieve(ref, dst)  # noqa: S310 — the creator's own asset URL
                except OSError as e:
                    raise RenderError(f"file download नहीं हुई: {ref} ({e}) (asset download failed)") from None
            return dst
        p = Path(ref)
        cands = [p] if p.is_absolute() else [r / ref for r in self._roots()]
        for c in cands:
            if c.is_file():
                return c
        raise RenderError(f"file नहीं मिली: {ref} (asset not found)")

    # ---- text items for textfx.title_events
    @staticmethod
    def _font(name: str) -> str:
        return FAMILY.get(name, name) if not name.lower().endswith((".ttf", ".otf")) else "Mukta"

    def _items(self, sc: dict, w: int, h: int, colors: dict) -> list[dict]:
        st, at, dur = sc["style"], sc["at"], sc["duration"]
        base = min(w, h)
        size = st["font_px"] / base
        font = self._font(st["font"])
        anim = ANIM_IN.get(st["anim"], "fade")
        common = {"font": font, "color": st["color"], "size": size, "bold": True, "pos": st["position"],
                  "anim_out": "fade", "out_ms": 220}
        t = sc["type"]
        end = at + dur
        items: list[dict] = []
        if t == "kinetic_text":
            pages: dict[int, list[dict]] = {}
            for wd in sc.get("words") or []:
                pages.setdefault(wd["p"], []).append(wd)
            keys = sorted(pages)
            for i, k in enumerate(keys):
                ws = pages[k]
                a = at + ws[0]["t"]
                b = at + (pages[keys[i + 1]][0]["t"] if i + 1 < len(keys) else dur)
                span = (ws[-1]["t"] - ws[0]["t"]) * 1000 + 180
                limit = 14 if w < h else 26     # two short lines per page on vertical video
                text, line = [], ""
                for wd in ws:
                    if line and len(line) + 1 + len(wd["w"]) > limit:
                        text.append(line)
                        line = wd["w"]
                    else:
                        line = f"{line} {wd['w']}".strip()
                if line:
                    text.append(line)
                emph = any(wd.get("e") for wd in ws)
                items.append({**common, "text": "|".join(x for x in text if x), "start": a, "end": b,
                              "color": st["highlight"] if emph else st["color"],
                              "anim_in": WORD_ANIM.get(st["anim"], "word_pop"), "in_ms": max(200.0, span),
                              "anim_out": "none" if i + 1 < len(keys) else "fade", "outline": "#000000",
                              "outline_w": 0.004})
        elif t == "title_card":
            items.append({**common, "text": sc["text"], "start": at, "end": end, "anim_in": anim if anim != "pop" else "zoom_in",
                          **({"subtitle": sc["sub"], "subtitle_color": colors["secondary"], "subtitle_size_ratio": 0.5}
                             if sc.get("sub") else {})})
        elif t == "callout":
            items.append({**common, "text": sc["text"], "start": at + 0.1, "end": end, "anim_in": anim, "box": True,
                          "box_color": st["highlight"], "color": colors["bg"], "box_pad": 0.02,
                          **({"subtitle": sc["sub"], "subtitle_color": colors["bg"]} if sc.get("sub") else {})})
        elif t == "lower_third":
            y = {"top": .16, "center": .5, "bottom": .80}[st["position"]]
            x = {"left": .07, "center": .5, "right": .93}[st["align"]]
            items.append({**common, "text": sc["text"], "start": at + 0.15, "end": end, "anim_in": "slide_right",
                          "anim_out": "slide_left_out", "pos": "free", "x": x, "y": y, "align": st["align"],
                          "box": True, "box_color": st["highlight"], "color": colors["bg"], "box_pad": 0.014,
                          **({"subtitle": sc["sub"], "subtitle_color": colors["bg"], "subtitle_size_ratio": 0.7}
                             if sc.get("sub") else {})})
        elif t == "cta":
            items.append({**common, "text": sc["text"], "start": at, "end": end, "anim_in": anim, "pos": "free",
                          "x": .5, "y": .40 if sc.get("button") else .5})
            if sc.get("sub"):
                items.append({**common, "text": sc["sub"], "start": at + 0.25, "end": end, "anim_in": "fade", "pos": "free",
                              "x": .5, "y": .49, "size": size * .5, "bold": False, "color": colors["secondary"]})
            if sc.get("button"):
                items.append({**common, "text": sc["button"], "start": at + 0.4, "end": end, "anim_in": "pop",
                              "anim_loop": "pulse", "pos": "free", "x": .5, "y": .60, "size": size * .7, "box": True,
                              "box_color": st["highlight"], "color": colors["bg"], "box_pad": 0.025})
        m3d = sc.get("_m3d") or {}
        co = m3d.get("callout")
        if co:      # model3d snapshot: the part's label at the end of its leader line
            items.append({**common, "text": co["text"], "start": at + 0.45, "end": end, "anim_in": "fade", "in_ms": 300,
                          "pos": "free", "x": co["label_x"], "y": co["label_y"], "align": co["align"],
                          "size": 0.042 if w < h else 0.036, "color": "#FFFFFF", "box": True, "box_color": "#000000",
                          "box_alpha": 0.45, "box_pad": 0.012})
        elif m3d.get("label"):
            items.append({**common, "text": m3d["label"], "start": at + 0.2, "end": end, "anim_in": "fade", "pos": "free",
                          "x": .5, "y": .16, "size": 0.05, "color": "#FFFFFF", "box": True, "box_color": st["highlight"],
                          "box_alpha": 0.0, "box_pad": 0.014})
        if t in ("image_kenburns", "video_clip") and sc.get("text"):
            items.append({**common, "text": sc["text"], "start": at + 0.2, "end": end, "anim_in": anim, "box": True,
                          "box_color": "#000000", "box_alpha": 0.45, "box_pad": 0.016})
        return items

    # ---- one scene's background → filter chain ending in [vN]
    def _scene_video(self, sc: dict, idx: int, w: int, h: int, fps: int, inputs: list[str], work: Path) -> str:
        dur, bg = sc["duration"], sc["bg"]
        frames = max(1, round(dur * fps))
        n = inputs.count("-i")     # index of the next input
        t = sc["type"]
        img = sc.get("image") if t == "image_kenburns" else bg.get("image")
        vid = sc.get("video") if t == "video_clip" else bg.get("video")
        if vid:
            src = self.resolve(vid, work)
            inputs += ["-ss", f"{float(sc.get('start') or 0):.3f}", "-t", f"{dur + 0.5:.3f}", "-i", str(src)]
            ch = (f"[{n}:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={fps},setsar=1,"
                  f"tpad=stop_mode=clone:stop_duration={dur:.3f}")
        elif img:
            src = self.resolve(img, work)
            inputs += ["-i", str(src)]
            z0, z1 = (1.04, 1.18) if (t != "image_kenburns" or sc.get("zoom", "in") == "in") else (1.18, 1.04)
            if t != "image_kenburns":
                z0 = z1 = 1.0
            m3d = sc.get("_m3d") or {}
            if m3d:
                z0, z1 = m3d["zoom"]
            last = max(1, frames - 1)
            z = f"{z0}+({z1 - z0:.4f})*on/{last}"
            pan = m3d.get("pan") if m3d else sc.get("pan", "none")
            cx, cy = (m3d.get("center") or (0.5, 0.5)) if m3d else (0.5, 0.5)
            fx = {"left": f"(iw-iw/zoom)*(1-on/{last})", "right": f"(iw-iw/zoom)*on/{last}"}.get(pan, f"(iw-iw/zoom)*{cx}")
            fy = {"up": f"(ih-ih/zoom)*(1-on/{last})", "down": f"(ih-ih/zoom)*on/{last}"}.get(pan, f"(ih-ih/zoom)*{cy}")
            ch = (f"[{n}:v]scale={2 * w}:{2 * h}:force_original_aspect_ratio=increase,crop={2 * w}:{2 * h},setsar=1,"
                  f"zoompan=z='{z}':x='{fx}':y='{fy}':d={frames}:s={w}x{h}:fps={fps}")
        elif bg.get("gradient") and _has_filter("gradients"):
            c0, c1 = bg["gradient"]
            ch = (f"gradients=s={w}x{h}:r={fps}:d={dur:.3f}:c0={_c(c0)}:c1={_c(c1)}:x0=0:y0=0:x1={w}:y1={h}:"
                  f"nb_colors=2:speed=0.004")
        else:
            col = bg.get("color") or (bg.get("gradient") or ["#000000"])[0]
            ch = f"color=c={_c(col)}:s={w}x{h}:r={fps}:d={dur:.3f}"
        if bg.get("dim"):
            ch += f",drawbox=x=0:y=0:w=iw:h=ih:color=black@{float(bg['dim']):.2f}:t=fill"
        co = (sc.get("_m3d") or {}).get("callout")
        if co:      # dot on the part + leader line (a short vertical leg first when the label had to move up)
            col = _c(sc["style"]["highlight"])
            th, dot = co["thick"], co["dot"]
            en = ":enable='gte(t,0.3)'"
            ch += f",drawbox=x={co['ax'] - dot // 2}:y={co['ay'] - dot // 2}:w={dot}:h={dot}:color={col}:t=fill:enable='gte(t,0.2)'"
            if abs(co["ay"] - co["ly"]) > th:
                ch += f",drawbox=x={co['ax'] - th // 2}:y={min(co['ay'], co['ly'])}:w={th}:h={abs(co['ay'] - co['ly'])}:color={col}:t=fill{en}"
            ch += f",drawbox=x={min(co['ax'], co['ex'])}:y={co['ly'] - th // 2}:w={max(1, abs(co['ex'] - co['ax']))}:h={th}:color={col}:t=fill{en}"
        if sc.get("transition") in ("fade", "slide") and idx > 0:
            ch += ",fade=t=in:st=0:d=0.3"
        ch += f",trim=duration={dur:.3f},setpts=PTS-STARTPTS,format=yuv420p[v{idx}]"
        return ch

    def build(self, doc: dict, out: Path, work: Path) -> tuple[list[str], float]:
        """→ (ffmpeg args after the global ones, total seconds). Split out so tests can look at the graph."""
        self.require_types(doc)
        if "model3d" in scenejson.types_used(doc):
            from .. import product3d
            doc = product3d.expand_for_ffmpeg(doc, lambda ref: product3d.image_size(self.resolve(ref, work)))
        video, audio = doc["video"], doc.get("audio") or {}
        w, h, fps = video["w"], video["h"], video["fps"]
        total = float(video["duration"])
        colors = video["brand"]["colors"]
        inputs: list[str] = []
        chains: list[str] = []
        scenes = doc["scenes"]
        for i, sc in enumerate(scenes):
            chains.append(self._scene_video(sc, i, w, h, fps, inputs, work))
        chains.append("".join(f"[v{i}]" for i in range(len(scenes))) + f"concat=n={len(scenes)}:v=1:a=0[base]")
        cur = "base"
        brand = video["brand"]
        if brand.get("logo"):
            n = inputs.count("-i")
            inputs += ["-i", str(self.resolve(brand["logo"], work))]
            lw, m = int(w * 0.14), int(min(w, h) * 0.04)
            pos = {"tl": (f"{m}", f"{m}"), "tr": (f"W-w-{m}", f"{m}"), "bl": (f"{m}", f"H-h-{m}"),
                   "br": (f"W-w-{m}", f"H-h-{m}")}[brand.get("logo_pos", "tr")]
            chains.append(f"[{n}:v]scale={lw}:-1,format=rgba[logo]")
            chains.append(f"[{cur}][logo]overlay=x={pos[0]}:y={pos[1]}:format=auto[lg]")
            cur = "lg"
        items = [it for sc in scenes for it in self._items(sc, w, h, colors)]
        if brand.get("handle"):
            items.append({"text": brand["handle"], "start": 0, "end": total, "pos": "free", "x": .5, "y": .955,
                          "size": 0.032, "color": colors["secondary"], "font": self._font(brand["fonts"]["body"]),
                          "anim_in": "fade", "anim_out": "fade", "opacity": 0.85, "bold": False})
        fonts = [Path(self.resolve(f, work)) for f in {*brand["fonts"].values(), *(s["style"]["font"] for s in scenes)}
                 if f.lower().endswith((".ttf", ".otf"))]
        if items:
            t_style, t_events = textfx.title_events(items, w, h, self._font(brand["fonts"]["heading"]))
            ass = work / "scene.ass"
            ass.write_text(build_ass([], {}, w, h, margin_v_ratio=0.2, extra_styles=[t_style], extra_events=t_events),
                           encoding="utf-8")
            sub = f"ass=filename='{ffmpeg.escape_filter_path(ass)}':shaping=complex"
            fdir = fonts_with(fonts, work) if fonts else FONTS_DIR
            if fdir.exists():
                sub += f":fontsdir='{ffmpeg.escape_filter_path(fdir)}'"
            chains.append(f"[{cur}]{sub},format=yuv420p[vout]")
        else:
            chains.append(f"[{cur}]format=yuv420p[vout]")

        # audio
        voice = music = None
        if audio.get("voice"):
            voice = inputs.count("-i")
            inputs += ["-i", str(self.resolve(audio["voice"], work))]
        if audio.get("music"):
            music = inputs.count("-i")
            inputs += ["-stream_loop", "-1", "-i", str(self.resolve(audio["music"], work))]
        fade = float(audio.get("music_fade_out", 1.5))
        if voice is not None and music is not None:
            chains += ducking_filter(f"{voice}:a", f"{music}:a", "aout", voice_vol=audio["voice_volume"],
                                     music_vol=audio["music_volume"], duck=audio["duck"], duck_db=audio["duck_db"],
                                     total=total, fade_out=fade)
        elif voice is not None:
            chains.append(f"[{voice}:a]aresample=48000,aformat=channel_layouts=stereo,"
                          f"volume={audio['voice_volume']:.3f},apad[aout]")
        elif music is not None:
            fo = f",afade=t=out:st={max(0.0, total - fade):.3f}:d={fade:.3f}" if fade > 0 else ""
            chains.append(f"[{music}:a]aresample=48000,aformat=channel_layouts=stereo,"
                          f"volume={audio['music_volume']:.3f}{fo}[aout]")
        else:
            chains.append("anullsrc=r=48000:cl=stereo[aout]")
        script = work / "graph.txt"
        script.write_text(";\n".join(chains), encoding="utf-8")
        args = [*inputs, "-filter_complex_script", str(script), "-map", "[vout]", "-map", "[aout]",
                "-t", f"{total:.3f}", "-r", str(fps), "-c:v", "libx264", "-preset", os.getenv("SCENE_X264_PRESET", "veryfast"),
                "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                "-movflags", "+faststart", str(out)]
        return args, total

    def render(self, doc: dict, out: Path, on_progress: ProgressFn | None = None) -> Path:
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="vividora-scene-") as td:
            args, total = self.build(doc, out, Path(td))
            ffmpeg.run(args, duration=total, on_progress=on_progress, label="ffmpeg scene render", is_heavy=True)
        if on_progress:
            on_progress(1.0, "ffmpeg scene render")
        return out
