"""Audiogram: a podcast clip / voice note / song → a video people stop on (Headliner / Descript style).

  cover photo (sharp, rounded card) on a blurred, darkened copy of itself · title + subtitle (Hindi shaped by libass) ·
  a live waveform that moves with the sound · a progress bar · optional captions burned from a transcript (words)

Pure ffmpeg on the CPU. render(audio, work, ...) → {"file", "w", "h", "duration"}.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from . import ffmpeg as ff
from .captions import _esc, _t, ass_color, build_ass

SIZES = {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080), "4:5": (1080, 1350)}
STYLES = {"bars": "बार (spectrum)", "wave": "लहर (wave)", "line": "पतली लहर", "dots": "पिक्सल"}
MAX_SECONDS = 600
FPS = 30


def _probe_dur(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(p)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def _wave_filter(style: str, w: int, h: int, color: str) -> str:
    c = color.lstrip("#")
    c = f"0x{c}" if len(c) == 6 else "0xffffff"
    if style == "bars":
        # low/mid frequencies only (where speech and beats live), log scale, mirrored → a centred bar spectrum
        half = max(2, w // 2)
        return (f"showfreqs=s={half}x{h}:mode=bar:ascale=log:fscale=log:win_size=1024:overlap=0.5:averaging=3:"
                f"colors={c}:rate={FPS},crop={half}:{h}:0:0,format=rgba,split[r][l];[l]hflip[lf];[lf][r]hstack=inputs=2,"
                f"colorkey=0x000000:0.05:0.0")
    if style == "line":
        return (f"showwaves=s={w // 3}x{h // 3}:mode=p2p:rate={FPS}:colors={c}:scale=sqrt:draw=full,scale={w}:{h}:flags=neighbor,"
                f"format=rgba,colorkey=0x000000:0.05:0.0")
    if style == "dots":
        return (f"showwaves=s={w // 6}x{h // 6}:mode=point:n=4:rate={FPS}:colors={c}:scale=sqrt,scale={w}:{h}:flags=neighbor,"
                f"format=rgba,colorkey=0x000000:0.05:0.0")
    return (f"showwaves=s={w // 2}x{h // 2}:mode=cline:rate={FPS}:colors={c}:scale=sqrt:draw=full,scale={w}:{h}:flags=bicubic,"
            f"format=rgba,colorkey=0x000000:0.08:0.0")


def _texts_ass(title: str, subtitle: str, W: int, H: int, *, align: int, ml: int, mr: int, top: int, font: str, color: str,
               dur: float, words: list[dict] | None, cap_margin: float) -> str:
    """Title (| = new line) + subtitle as ASS (libass shapes Hindi), plus optional captions at the bottom."""
    base = min(W, H)
    ts, ss = round(base * 0.06), round(base * 0.042)
    n_lines = 1 + title.count("|")
    styles = [f"Style: T,{font},{ts},{ass_color('#FFFFFF')},{ass_color('#FFFFFF')},{ass_color('#000000')},{ass_color('#000000', 0.6)},"
              f"-1,0,0,0,100,100,0,0,1,{round(base * 0.003, 1)},{round(base * 0.004, 1)},{align},{ml},{mr},{top},1",
              f"Style: S,{font},{ss},{ass_color(color)},{ass_color(color)},{ass_color('#000000')},{ass_color('#000000', 0.6)},"
              f"0,0,0,0,100,100,0,0,1,{round(base * 0.002, 1)},0,{align},{ml},{mr},{top + round(ts * 1.3 * n_lines) if title.strip() else top},1"]
    ev = []
    if title.strip():
        ev.append(f"Dialogue: 1,{_t(0)},{_t(dur)},T,,0,0,0,,{_esc(title.strip()).replace('|', chr(92) + 'N')}")
    if subtitle.strip():
        ev.append(f"Dialogue: 1,{_t(0)},{_t(dur)},S,,0,0,0,,{_esc(subtitle.strip())}")
    st = {"size": 0.05, "position": "bottom", "primary": "#FFFFFF", "highlight": color, "mode": "line", "max_words": 5,
          "max_lines": 2, "max_chars": 22, "font": font, "outline": 0.004}
    return build_ass(words or [], st, W, H, margin_v_ratio=cap_margin, extra_styles=styles, extra_events=ev)


def _hex(c: str, default: str) -> tuple[int, int, int]:
    c = (c or "").lstrip("#")
    c = c if len(c) == 6 else default
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _base_frame(dest: Path, W: int, H: int, image: Path | None, card: int, x: int, y: int, bg: str, color: str) -> Path:
    """The still part, made once: blurred dark copy of the cover + the cover as a rounded card with a soft shadow
    (no cover → plain colour with an accent card and a ♪)."""
    from PIL import Image, ImageDraw, ImageFilter, ImageOps
    acc = _hex(color, "f5b83d")
    if image is not None:
        src = ImageOps.exif_transpose(Image.open(image)).convert("RGB")
        back = ImageOps.fit(src, (W // 4, H // 4)).filter(ImageFilter.GaussianBlur(10)).resize((W, H), Image.BICUBIC)
        back = Image.blend(back, Image.new("RGB", (W, H), (0, 0, 0)), 0.45)
        face = ImageOps.fit(src, (card, card), Image.LANCZOS)
    else:
        back = Image.new("RGB", (W, H), _hex(bg, "101418"))
        face = Image.new("RGB", (card, card), tuple(int(v * 0.35 + b * 0.65) for v, b in zip(acc, _hex(bg, "101418"))))
        d = ImageDraw.Draw(face)
        try:
            from PIL import ImageFont
            fnt = ImageFont.truetype(str(Path(__file__).resolve().parents[2] / "fonts" / "NotoSansSymbols2-Regular.ttf"), int(card * 0.5))
        except OSError:
            fnt = None
        if fnt:
            d.text((card / 2, card / 2), "♪", font=fnt, fill=acc, anchor="mm")
        else:
            r = card * 0.16
            d.ellipse((card * 0.3, card * 0.55, card * 0.3 + 2 * r, card * 0.55 + 1.6 * r), fill=acc)
            d.rectangle((card * 0.3 + 2 * r - card * 0.04, card * 0.22, card * 0.3 + 2 * r, card * 0.6), fill=acc)
    rad = max(8, int(card * 0.06))
    mask = Image.new("L", (card, card), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, card - 1, card - 1), rad, fill=255)
    shadow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shadow).rounded_rectangle((x, y + card * 0.03, x + card, y + card * 1.03), rad, fill=150)
    shadow = shadow.filter(ImageFilter.GaussianBlur(card * 0.04))
    back.paste((0, 0, 0), (0, 0), shadow)
    back.paste(face, (x, y), mask)
    back.save(dest)
    return dest


def render(audio: Path, work: Path, *, image: Path | None = None, title: str = "", subtitle: str = "", size: str = "9:16",
           style: str = "bars", color: str = "#f5b83d", bg: str = "#101418", start: float = 0.0, seconds: float | None = None,
           words: list[dict] | None = None, font: str = "Mukta", fonts_dir: Path | None = None, on_progress=None) -> dict:
    prog = on_progress or (lambda f, m: None)
    work.mkdir(parents=True, exist_ok=True)
    W, H = SIZES.get(size, SIZES["9:16"])
    total = _probe_dur(audio)
    if total <= 0:
        raise ValueError("इस file में आवाज़ नहीं मिली")
    start = max(0.0, min(float(start or 0), max(0.0, total - 1)))
    dur = min(MAX_SECONDS, total - start, float(seconds) if seconds else MAX_SECONDS)
    if dur < 1:
        raise ValueError("कम से कम 1 सेकंड चाहिए")
    style = style if style in STYLES else "bars"
    # layout: cover card in the upper part, texts under it, waveform under those, progress bar at the bottom edge
    vertical = H >= W                      # 9:16, 4:5, 1:1 → card on top, everything stacked under it
    if vertical:
        card = round(W * (0.62 if H > W * 1.4 else 0.42))
        card_x, card_y = (W - card) // 2, round(H * (0.1 if H > W * 1.4 else 0.07))
        text_top = card_y + card + round(H * 0.03)
        wave_w, wave_h = round(W * 0.86), round(H * (0.1 if H > W * 1.4 else 0.13))
        wave_y = text_top + round(min(W, H) * 0.06 * 1.3 * (1 + title.count("|")) + min(W, H) * 0.042 * 1.6) + round(H * 0.03)
        align, ml, mr = 8, round(W * 0.07), round(W * 0.07)
    else:                                   # 16:9 → card left, texts + waveform right
        card = round(H * 0.62)
        card_x, card_y = round(W * 0.07), (H - card) // 2 - round(H * 0.04)
        text_top = card_y + round(card * 0.05)
        wave_w, wave_h = round(W * 0.5), round(H * 0.2)
        wave_y = card_y + card - wave_h
        align, ml, mr = 7, card_x + card + round(W * 0.05), round(W * 0.06)
    cap_margin = max(0.04, (H - (wave_y + wave_h) - H * 0.12) / H) if vertical else 0.045
    words = [{**w_, "start": float(w_["start"]) - start, "end": float(w_["end"]) - start} for w_ in (words or [])
             if float(w_.get("end", 0)) > start and float(w_.get("start", 0)) < start + dur]
    ass = work / "ag.ass"
    ass.write_text(_texts_ass(title, subtitle, W, H, align=align, ml=ml, mr=mr, top=text_top, font=font, color=color, dur=dur,
                              words=words, cap_margin=cap_margin), encoding="utf-8")
    wave_x = (W - wave_w) // 2 if vertical else ml
    base = _base_frame(work / "base.png", W, H, image if image and image.exists() else None, card, card_x, card_y, bg, color)
    inputs = ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(audio), "-loop", "1", "-framerate", str(FPS), "-i", str(base)]
    bgc = "[1:v]format=rgba[b1];"
    acc = color.lstrip("#") if len(color.lstrip("#")) == 6 else "f5b83d"
    fdir = fonts_dir or Path(__file__).resolve().parents[2] / "fonts"
    fc = (bgc +
          f"[0:a]aformat=channel_layouts=mono,asplit[aw][ao];[aw]{_wave_filter(style, wave_w, wave_h, color)}[wv];"
          f"[b1][wv]overlay={wave_x}:{wave_y}:shortest=1[b2];"
          f"color=c=0x{acc}:s={W}x{max(6, H // 160)}:r={FPS},format=rgba[pb];"
          f"[b2][pb]overlay=x='-{W}+{W}*t/{dur:.3f}':y={H - max(6, H // 160)}:shortest=1[b3];"
          f"[b3]ass=filename='{ff.escape_filter_path(ass)}':shaping=complex:fontsdir='{ff.escape_filter_path(fdir)}',format=yuv420p[v]")
    out = work / "audiogram.mp4"
    prog(0.1, "audiogram बना रहे हैं")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", fc, "-map", "[v]", "-map", "[ao]",
           "-t", f"{dur:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not out.exists():
        raise RuntimeError("audiogram नहीं बना: " + (r.stderr or "")[-400:])
    prog(0.98, "तैयार")
    return {"file": out, "w": W, "h": H, "duration": round(dur, 2)}
