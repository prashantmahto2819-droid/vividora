"""Render-time effects: zoom, looks, transitions, music ducking, overlays.

Every function returns ffmpeg filter fragments; render.py composes them.
Times are on the OUTPUT timeline (after cuts), in seconds.
"""

from __future__ import annotations

import math

from pathlib import Path

from .ffmpeg import escape_filter_path, still as _ff_still

# Colour "looks" — pick by name; a LUT file (.cube) from the library can be used instead.
LOOKS: dict[str, dict] = {
    "none": {"label": "जैसा है", "filter": ""},
    "warm": {"label": "गर्म", "filter": "colorbalance=rs=.06:gs=.01:bs=-.06,eq=saturation=1.08:contrast=1.03"},
    "cinematic": {"label": "सिनेमैटिक", "filter": "eq=contrast=1.1:saturation=0.9:brightness=-0.02,colorbalance=rs=-.03:bs=.07:rm=-.02:bm=.04"},
    "vivid": {"label": "चटख", "filter": "eq=saturation=1.3:contrast=1.06,unsharp=5:5:0.5:5:5:0"},
    "soft": {"label": "सॉफ़्ट", "filter": "eq=contrast=0.95:saturation=0.95,gblur=sigma=0.6"},
    "bw": {"label": "ब्लैक & व्हाइट", "filter": "hue=s=0,eq=contrast=1.12"},
    "cool": {"label": "ठंडा", "filter": "colorbalance=rs=-.05:bs=.06,eq=saturation=1.02"},
    "vintage": {"label": "विंटेज", "filter": "curves=vintage,eq=saturation=0.85,vignette=PI/5"},
    "teal_orange": {"label": "Teal-Orange", "filter": "colorbalance=rs=.08:gs=-.02:bs=-.10:rh=-.06:bh=.10,eq=saturation=1.12:contrast=1.06"},
    "matte": {"label": "Matte", "filter": "curves=m='0/0.06 0.25/0.26 0.75/0.74 1/0.94',eq=saturation=0.92"},
    "moody": {"label": "Moody", "filter": "eq=brightness=-0.06:contrast=1.15:saturation=0.8,colorbalance=bs=.06:bm=.03,vignette=PI/4.5"},
    "golden": {"label": "Golden hour", "filter": "colorbalance=rs=.1:gs=.04:bs=-.08:rm=.05:gm=.02,eq=saturation=1.1:brightness=0.02"},
    "bright": {"label": "Bright & clean", "filter": "eq=brightness=0.05:contrast=1.04:saturation=1.08,unsharp=3:3:0.4"},
    "retro": {"label": "Retro VHS", "filter": "eq=saturation=1.2:contrast=0.95,noise=alls=10:allf=t,colorbalance=rs=.05:bs=.05"},
    "noir": {"label": "Noir", "filter": "hue=s=0,eq=contrast=1.3:brightness=-0.05,vignette=PI/4"},
}

# Global extras stacked after the look (ids → ffmpeg filter)
EXTRAS: dict[str, dict] = {
    "vignette": {"label": "Vignette", "filter": "vignette=PI/4.5"},
    "grain": {"label": "Film grain", "filter": "noise=alls=9:allf=t+u"},
    "sharpen": {"label": "Sharpen", "filter": "unsharp=5:5:0.8:5:5:0"},
    "mirror": {"label": "Mirror (flip)", "filter": "hflip"},
    "letterbox": {"label": "Cinematic bars", "filter": "drawbox=x=0:y=0:w=iw:h=ih*0.07:color=black:t=fill,drawbox=x=0:y=ih*0.93:w=iw:h=ih*0.07:color=black:t=fill"},
    "shake": {"label": "Handheld shake", "filter": "crop=iw-24:ih-24:'12+7*sin(t*37)':'12+7*cos(t*29)',scale=iw+24:ih+24:flags=bicubic"},
    "soft_glow": {"label": "Soft glow", "filter": "split[gl1][gl2];[gl2]gblur=sigma=14[glb];[gl1][glb]blend=all_mode=screen:all_opacity=0.25"},
    "fade_in": {"label": "Fade in", "filter": "fade=t=in:d=0.6"},
}

TRANSITIONS = {
    "none": "कोई नहीं", "flash": "Flash", "dip": "Dip to black", "punch": "Zoom punch", "whip": "Whip blur",
    "glitch": "Glitch", "flashpunch": "Flash + punch",
    # real two-clip transitions (ffmpeg xfade) — these overlap the clips by XFADE_SECONDS
    "x_dissolve": "Dissolve", "x_fade": "Cross fade", "x_fadeblack": "Fade black", "x_fadewhite": "Fade white",
    "x_wipeleft": "Wipe ←", "x_wiperight": "Wipe →", "x_wipeup": "Wipe ↑", "x_wipedown": "Wipe ↓",
    "x_slideleft": "Slide ←", "x_slideright": "Slide →", "x_slideup": "Slide ↑", "x_slidedown": "Slide ↓",
    "x_smoothleft": "Smooth ←", "x_smoothright": "Smooth →", "x_circleopen": "Circle open", "x_circleclose": "Circle close",
    "x_circlecrop": "Circle crop", "x_radial": "Radial", "x_pixelize": "Pixelize", "x_hblur": "Blur",
    "x_zoomin": "Zoom in", "x_squeezeh": "Squeeze", "x_diagtl": "Diagonal", "x_hlslice": "Slices", "x_coverleft": "Cover ←", "x_revealright": "Reveal →",
    "x_fadegrays": "Fade grays", "x_hlwind": "Wind",
    # more ffmpeg built-ins
    "x_vertopen": "Doors खुलें ↔", "x_horzopen": "Doors खुलें ↕", "x_vertclose": "Doors बंद ↔", "x_horzclose": "Doors बंद ↕",
    "x_wipetl": "Wipe ↖", "x_wipetr": "Wipe ↗", "x_wipebl": "Wipe ↙", "x_wipebr": "Wipe ↘",
    "x_smoothup": "Smooth ↑", "x_smoothdown": "Smooth ↓", "x_rectcrop": "Box", "x_distance": "Dream (distance)",
    "x_vuslice": "Slices ↑", "x_vdslice": "Slices ↓", "x_hrslice": "Slices →", "x_fadefast": "Quick fade", "x_fadeslow": "Slow fade",
    "x_revealleft": "Reveal ←", "x_revealup": "Reveal ↑", "x_revealdown": "Reveal ↓", "x_coverright": "Cover →", "x_coverup": "Cover ↑",
    "x_coverdown": "Cover ↓", "x_squeezev": "Squeeze ↕", "x_diagtr": "Diagonal ↗", "x_diagbl": "Diagonal ↙", "x_diagbr": "Diagonal ↘",
    "x_hrwind": "Wind →", "x_vuwind": "Wind ↑", "x_vdwind": "Wind ↓",
    # our own (ffmpeg xfade custom expressions — see XFADE_CUSTOM)
    "x_blinds": "Blinds (पट्टियाँ)", "x_lumawipe": "Luma wipe (रोशनी पहले)", "x_ripple": "Ripple (पानी की लहर)",
    "x_rgbsplit": "RGB split wipe", "x_swirl": "Swirl (भँवर)", "x_heart": "Heart wipe ❤",
    # cut-style (on the cut, no overlap)
    "burn": "Film burn flash", "rgbflash": "RGB flash",
}
XFADE_SECONDS = 0.4
# xfade custom expressions. P runs 1 → 0 through the transition (1 = all first shot A, 0 = all next shot B);
# X/Y/W/H are the current plane's (chroma planes are half size in yuv420p); PLANE 0 = luma.
_S = "if(eq(PLANE\\,0)\\,{f}0({x}\\,{y})\\,if(eq(PLANE\\,1)\\,{f}1({x}\\,{y})\\,{f}2({x}\\,{y})))"   # sample this plane of A/B at (x, y)
XFADE_CUSTOM = {
    "blinds": "if(lt(mod(X\\,W/10)/(W/10)\\,1-P)\\,B\\,A)",
    "lumawipe": "if(gt(if(eq(PLANE\\,0)\\,a0(X\\,Y)\\,a0(X*2\\,Y*2))/255\\,P)\\,B\\,A)",
    "rgbsplit": "if(lt(X/W\\,(1-P)*1.3-PLANE*0.15)\\,B\\,A)",
    "heart": ("if(lte(pow(pow((X/W-0.5)*2.6/max(0.001\\,1-P)\\,2)+pow((0.5-Y/H)*2.6/max(0.001\\,1-P)+0.25\\,2)-1\\,3)"
              "-pow((X/W-0.5)*2.6/max(0.001\\,1-P)\\,2)*pow((0.5-Y/H)*2.6/max(0.001\\,1-P)+0.25\\,3)\\,0)\\,B\\,A)"),
    "ripple": ("if(lt(hypot(X/W-0.5\\,Y/H-0.5)\\,(1-P)*0.75)\\,B\\,"
               + _S.format(f="a", x="X+W*0.012*(1-P)*sin(hypot(X/W-0.5\\,Y/H-0.5)*60-(1-P)*25)", y="Y") + ")"),
    "swirl": ("(" + _S.format(f="a", x="W/2+(X-W/2)*cos(4*P*(1-P)*(1-hypot(X/W-0.5\\,Y/H-0.5)))-(Y-H/2)*sin(4*P*(1-P)*(1-hypot(X/W-0.5\\,Y/H-0.5)))",
                               y="H/2+(X-W/2)*sin(4*P*(1-P)*(1-hypot(X/W-0.5\\,Y/H-0.5)))+(Y-H/2)*cos(4*P*(1-P)*(1-hypot(X/W-0.5\\,Y/H-0.5)))")
              + ")*P+(" + _S.format(f="b", x="W/2+(X-W/2)*cos(4*P*(1-P)*(1-hypot(X/W-0.5\\,Y/H-0.5)))-(Y-H/2)*sin(4*P*(1-P)*(1-hypot(X/W-0.5\\,Y/H-0.5)))",
                                      y="H/2+(X-W/2)*sin(4*P*(1-P)*(1-hypot(X/W-0.5\\,Y/H-0.5)))+(Y-H/2)*cos(4*P*(1-P)*(1-hypot(X/W-0.5\\,Y/H-0.5)))")
              + ")*(1-P)"),
}


def xfade_args(kind: str) -> str:
    """'x_<name>' → the xfade options that draw it."""
    name = kind[2:]
    if name in XFADE_CUSTOM:
        return f"transition=custom:expr='{XFADE_CUSTOM[name]}'"
    return f"transition={name}"


def is_xfade(kind: str | None) -> bool:
    return bool(kind) and kind.startswith("x_")


def extras_filter(ids: list[str]) -> str:
    return ",".join(EXTRAS[i]["filter"] for i in ids if i in EXTRAS)


def transition_filters(cuts: list[tuple[float, str]], duration: float) -> tuple[str, str]:
    """Per-cut transitions on the output timeline. Returns (pre_zoom_bump_expr, filters).
    cuts: [(time, kind)]. The zoom bump is added to the zoom expression (punch)."""
    pre, parts = [], []
    flash_t = [t for t, k in cuts if k in ("flash", "flashpunch")]
    if flash_t:
        parts.append(flash_filter(flash_t))
    punch_t = [t for t, k in cuts if k in ("punch", "flashpunch")]
    for t in punch_t[:80]:
        pre.append(f"0.11*exp(-max(0\\,t-{t:.3f})*9)*gte(t\\,{t:.3f})")
    dip_t = [t for t, k in cuts if k == "dip"]
    if dip_t:
        # brightness dips to black and back over ±0.14 s (fade= would blacken everything before st)
        terms = "+".join(f"max(0\\,1-abs(t-{t:.3f})/0.14)" for t in dip_t[:120])
        parts.append(f"eq=brightness='-min(1\\,{terms})':eval=frame")
    whip_t = [t for t, k in cuts if k == "whip"]
    if whip_t:
        en = "+".join(f"between(t\\,{t - 0.09:.3f}\\,{t + 0.09:.3f})" for t in whip_t[:150])
        parts.append(f"gblur=sigma=16:enable='{en}'")
    burn_t = [t for t, k in cuts if k == "burn"]
    if burn_t:
        # a warm over-exposed flash burning through the cut (±0.25 s)
        terms = "+".join(f"max(0\\,1-abs(t-{t:.3f})/0.25)" for t in burn_t[:120])
        en = "+".join(f"between(t\\,{t - 0.25:.3f}\\,{t + 0.25:.3f})" for t in burn_t[:120])
        parts.append(f"eq=brightness='0.55*min(1\\,{terms})':saturation=1.3:eval=frame,colorbalance=rs=0.35:gs=0.12:bs=-0.3:rm=0.25:bm=-0.2:enable='{en}'")
    rf_t = [t for t, k in cuts if k == "rgbflash"]
    if rf_t:
        en = "+".join(f"between(t\\,{t - 0.12:.3f}\\,{t + 0.12:.3f})" for t in rf_t[:150])
        terms = "+".join(f"max(0\\,1-abs(t-{t:.3f})/0.12)" for t in rf_t[:120])
        parts.append(f"rgbashift=rh=22:gv=-12:bh=-22:enable='{en}',eq=brightness='0.3*min(1\\,{terms})':eval=frame")
    gl_t = [t for t, k in cuts if k == "glitch"]
    if gl_t:
        en = "+".join(f"between(t\\,{t - 0.06:.3f}\\,{t + 0.1:.3f})" for t in gl_t[:150])
        parts.append(f"rgbashift=rh=14:bh=-14:enable='{en}',noise=alls=40:allf=t:enable='{en}'")
    return "+".join(pre), ",".join(p for p in parts if p)

ZOOM_LEVELS = [1.0, 1.14, 1.0, 1.08, 1.2, 1.0, 1.12]


ZOOM_MODES = {"punch": "Punch-in हर कट पर", "push": "धीरे-धीरे zoom in (Ken Burns)", "inout": "In-Out बारी-बारी",
              "beat": "हर 2 सेकंड punch", "emphasis": "ज़ोर वाले शब्दों पर"}


def zoom_plan(boundaries: list[float], duration: float, strength: float = 1.0,
              min_gap: float = 1.6, max_points: int = 80, mode: str = "punch",
              emphasis: list[float] | None = None) -> list[tuple[float, float]]:
    """Zoom targets: [(time, zoom)]. punch = alternate levels at cuts; push = slow
    continuous push per segment; inout = in on one cut, out on the next; beat = every 2 s;
    emphasis = punch on given times (loud/keyword words)."""
    k = max(0.0, min(2.0, strength))
    if mode == "push":
        pts = []
        marks = sorted(set([0.0, *[b for b in boundaries if b < duration]]))
        for i, b in enumerate(marks[:max_points]):
            end = marks[i + 1] if i + 1 < len(marks) else duration
            pts.append((round(b, 3), 1.0))
            pts.append((round(max(b + 0.05, end - 0.05), 3), round(1.0 + 0.12 * k, 4)))
        return pts or [(0.0, 1.0)]
    if mode == "beat":
        boundaries = [i * 2.0 for i in range(int(duration / 2.0) + 1)]
        min_gap = 1.9
    if mode == "emphasis" and emphasis:
        boundaries = emphasis
        min_gap = 1.2
    if mode == "inout":
        pts, last, i = [], -10.0, 0
        for b in sorted(set([0.0, *boundaries])):
            if b - last < min_gap or b >= duration:
                continue
            pts.append((round(b, 3), round(1.0 + (0.16 * k if i % 2 else 0.0), 4)))
            last, i = b, i + 1
        return pts[:max_points] or [(0.0, 1.0)]
    pts: list[tuple[float, float]] = []
    last = -10.0
    i = 0
    for b in sorted(set([0.0, *boundaries])):
        if b - last < min_gap or b >= duration:
            continue
        z = 1.0 + (ZOOM_LEVELS[i % len(ZOOM_LEVELS)] - 1.0) * k
        pts.append((round(b, 3), round(z, 4)))
        last = b
        i += 1
        if len(pts) >= max_points:
            break
    return pts or [(0.0, 1.0)]


def zoom_expr(points: list[tuple[float, float]], ease: float = 0.3) -> str:
    """Piecewise expression z(t) for ffmpeg: eases to each target over `ease` seconds."""
    if len(points) == 1:
        return f"{points[0][1]:.4f}"
    expr = f"{points[-1][1]:.4f}"
    prev_z = 1.0
    segs = []
    for i, (t0, z) in enumerate(points):
        t1 = points[i + 1][0] if i + 1 < len(points) else 1e9
        segs.append((t0, t1, prev_z, z))
        prev_z = z
    # build from the last segment backwards so nesting stays shallow at the front
    for t0, t1, z0, z1 in reversed(segs):
        ramp = f"({z0:.4f}+({z1:.4f}-{z0:.4f})*min(1\\,(t-({t0:.3f}))/{ease}))"
        expr = f"if(between(t\\,({t0:.3f})\\,{t1:.3f})\\,{ramp}\\,{expr})"
    return expr


def zoom_filter(points: list[tuple[float, float]], w: int, h: int, fx: float = 0.5, fy: float = 0.4,
                bump: str = "") -> str:
    """Scale per frame by z(t), then crop back to w×h around the focus point."""
    z = zoom_expr(points)
    if bump:
        z = f"({z})+({bump})"
    # the crop window is placed from the SAME z(t) (crop's own iw/ih are the size of its first frame, not of the
    # current one — with them the punch-in drifted towards the top-left and depended on the first frame's zoom)
    zw, zh = f"trunc({w}*({z})/2)*2", f"trunc({h}*({z})/2)*2"
    return (f"scale=w='trunc(iw*({z})/2)*2':h='trunc(ih*({z})/2)*2':eval=frame:flags=bicubic,"
            f"crop={w}:{h}:x='({zw}-{w})*{fx:.3f}':y='({zh}-{h})*{fy:.3f}'")


def look_filter(look: str | None, lut_path: Path | None = None, amount: float | None = None) -> str:
    """The colour look: a .cube LUT (with an intensity 0..1 — a partial LUT is blended over the original) or a built-in look."""
    if lut_path is not None:
        return lut_mix(f"lut3d=file='{escape_filter_path(lut_path)}':interp=tetrahedral", amount)
    return LOOKS.get(look or "none", LOOKS["none"])["filter"]


_LUTN = [0]


def lut_mix(lut: str, amount: float | None) -> str:
    """`lut` at `amount` (1 = full). Below 1 the chain splits, applies the LUT to one copy and blends it back,
    so the result still reads as ONE filter in a comma chain (it opens and closes its own labels)."""
    a = 1.0 if amount is None else max(0.0, min(1.0, float(amount)))
    if a >= 0.995:
        return lut
    if a <= 0.005:
        return "null"
    _LUTN[0] += 1
    n = _LUTN[0]
    return f"split[lo{n}][li{n}];[li{n}]{lut}[lu{n}];[lo{n}][lu{n}]blend=all_mode=normal:all_opacity={a:.3f}"


def flash_filter(cut_times: list[float], color: str = "white", alpha: float = 0.55, frames: float = 0.045) -> str:
    """A brief flash at each cut point (whip-style transition without re-encoding segments)."""
    times = [t for t in cut_times if t > 0.1 or t == 0.0]  # exactly 0.0 = a piece that starts on a cut (segrender)
    if not times:
        return ""
    enable = "+".join(f"between(t\\,{t - frames:.3f}\\,{t + frames:.3f})" for t in times[:200])
    return f"drawbox=color={color}@{alpha}:t=fill:enable='{enable}'"


def vol_expr(points, offset: float = 0.0) -> str:
    """Volume automation: [{t, v}] (seconds, multiplier 0..3) → an ffmpeg expression in `t`, straight lines between the
    points, flat before the first and after the last. `offset` is added to t (a clip that starts later on the timeline).
    '' when there is nothing to automate."""
    pts = []
    for p_ in points or []:
        try:
            t_, v_ = float(p_["t"]), float(p_["v"])
        except (TypeError, ValueError, KeyError):
            continue
        if t_ == t_ and v_ == v_:
            pts.append((max(0.0, t_), max(0.0, min(3.0, v_))))
    pts = sorted({round(t_, 3): v_ for t_, v_ in pts}.items())[:24]
    if not pts or (len(pts) == 1 and abs(pts[0][1] - 1) < 1e-3) or all(abs(v_ - 1) < 1e-3 for _, v_ in pts):
        return ""
    tt = f"(t+{offset:.3f})" if offset else "t"
    expr = f"{pts[-1][1]:.4f}"
    for (t0, v0), (t1, v1) in reversed(list(zip(pts, pts[1:]))):
        seg = f"{v0:.4f}+({v1 - v0:.4f})*({tt}-{t0:.3f})/{max(0.001, t1 - t0):.3f}"
        expr = f"if(lt({tt}\\,{t1:.3f})\\,{seg}\\,{expr})"
    return f"if(lt({tt}\\,{pts[0][0]:.3f})\\,{pts[0][1]:.4f}\\,{expr})"


def pitch_speed(pitch: float = 0.0, speed: float = 1.0) -> str:
    """Filters (with a trailing comma, or '') for a 48 kHz stream: pitch in semitones (the length stays), then speed
    0.5–2× (the pitch stays)."""
    out = ""
    try:
        pitch = max(-12.0, min(12.0, float(pitch or 0)))
        speed = max(0.5, min(2.0, float(speed or 1)))
    except (TypeError, ValueError):
        return ""
    if abs(pitch) > 0.01:
        f = 2 ** (pitch / 12)
        out += f"asetrate={48000 * f:.1f},aresample=48000,atempo={1 / f:.5f},"
    if abs(speed - 1) > 0.005:
        out += f"atempo={speed:.4f},"
    return out


def music_chain(voice_label: str, music_index: int, *, volume: float = 0.18, duck: bool = True,
                duration: float, fade: float = 1.5, duck_amount: float = 0.6,
                start: float = 0.0, at: float = 0.0, fade_in: float | None = None, fade_out: float | None = None,
                kf=None) -> tuple[str, str]:
    """Mix background music under the voice. Returns (filter_text, output_label).
    duck_amount 0..1 — how much the music drops while someone speaks.
    start: skip this many seconds into the song; at: the music comes in at this second of the video."""
    at = max(0.0, min(float(at or 0), max(0.0, duration - 0.5)))
    start = max(0.0, float(start or 0))
    span = duration - at
    fade = max(0.0, min(float(fade), span / 3))
    # fade_in / fade_out (when given) replace the single "fade" on their side; kf = volume points on the video's clock
    fi = fade if fade_in is None else max(0.0, min(float(fade_in), span / 2))
    fo = fade if fade_out is None else max(0.0, min(float(fade_out), span / 2))
    auto = vol_expr(kf, at)
    m = (f"[{music_index}:a]aformat=sample_rates=48000:channel_layouts=mono,"
         + (f"atrim=start={start:.3f}:duration={span:.3f}" if (start or at) else f"atrim=0:{duration:.3f}")
         + f",asetpts=PTS-STARTPTS,volume={volume:.3f}"
         + (f",volume='{auto}':eval=frame" if auto else "")
         + (f",afade=t=in:d={fi:.2f}" if fi > 0 else "")
         + (f",afade=t=out:st={max(0.0, span - fo):.3f}:d={fo:.2f}" if fo > 0 else "")
         + (f",adelay={int(at * 1000)}:all=1" if at > 0 else "")
         + "[mus]")
    if duck:
        da = max(0.05, min(1.0, float(duck_amount)))
        ratio = round(2 + 18 * da, 1)
        chain = (f"{m};{voice_label}asplit[vmain][vside];"
                 f"[mus][vside]sidechaincompress=threshold=0.02:ratio={ratio}:attack=15:release=450:makeup=1[mduck];"
                 f"[vmain][mduck]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[amixed]")
    else:
        chain = f"{m};{voice_label}[mus]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[amixed]"
    return chain, "[amixed]"


# ---- voice enhancement ---------------------------------------------------
# Every preset is just a starting point for the sliders in the editor's Audio
# panel; any value the creator sets overrides the preset's.
VOICE_PARAMS = {
    "volume":   {"label": "आवाज़ volume", "min": 0, "max": 2.5, "step": 0.05, "default": 1.0},
    "denoise":  {"label": "noise हटाना", "choices": ["strong", "light", "off"], "default": "strong"},
    "highpass": {"label": "rumble cut (Hz)", "min": 0, "max": 200, "step": 5, "default": 80},
    "bass":     {"label": "bass / गर्माहट (dB)", "min": -12, "max": 12, "step": 0.5, "default": 0},
    "mud":      {"label": "भारीपन कम (300Hz dB)", "min": -12, "max": 6, "step": 0.5, "default": 0},
    "presence": {"label": "साफ़पन / presence (dB)", "min": -12, "max": 12, "step": 0.5, "default": 0},
    "treble":   {"label": "treble / चमक (dB)", "min": -12, "max": 12, "step": 0.5, "default": 0},
    "deess":    {"label": "स-स कम (de-ess)", "min": 0, "max": 1, "step": 0.05, "default": 0},
    "compress": {"label": "आवाज़ बराबर (compress)", "min": 0, "max": 1, "step": 0.05, "default": 0},
    "gate":     {"label": "बीच की साँस/शोर दबाएँ", "min": 0, "max": 1, "step": 0.05, "default": 0},
    "fade_in":  {"label": "fade in (s)", "min": 0, "max": 5, "step": 0.1, "default": 0},
    "fade_out": {"label": "fade out (s)", "min": 0, "max": 5, "step": 0.1, "default": 0},
    "loudness": {"label": "कुल loudness (LUFS)", "min": -24, "max": -9, "step": 0.5, "default": -14},
    # creative effects (off by default) — group "fx" in the editor
    "pitch":    {"label": "pitch (semitone)", "min": -6, "max": 6, "step": 0.5, "default": 0, "group": "fx"},
    "reverb":   {"label": "reverb / हॉल गूँज", "min": 0, "max": 1, "step": 0.05, "default": 0, "group": "fx"},
    "echo":     {"label": "echo / प्रतिध्वनि", "min": 0, "max": 1, "step": 0.05, "default": 0, "group": "fx"},
    "echo_ms":  {"label": "echo gap (ms)", "min": 80, "max": 800, "step": 10, "default": 320, "group": "fx"},
    "chorus":   {"label": "chorus / दोहरी आवाज़", "min": 0, "max": 1, "step": 0.05, "default": 0, "group": "fx"},
    "width":    {"label": "stereo फैलाव (1 = सीधा)", "min": 1, "max": 2, "step": 0.05, "default": 1, "group": "fx"},
    # a whole character in one pick (on top of everything above) — see VOICE_CHARACTERS
    "character": {"label": "आवाज़ का किरदार", "choices": ["none", "chipmunk", "deep", "robot", "telephone", "radio", "megaphone",
                                                       "underwater", "alien", "cave", "whisper", "lofi", "vinyl", "distorted",
                                                       "room", "hall", "cathedral", "stadium"], "default": "none", "group": "fx"},
}
# one-pick voice characters: plain ffmpeg audio filters, mono in → mono out, same length
VOICE_CHARACTERS = {
    "none": "",
    "chipmunk": "asetrate=48000*1.5874,aresample=48000,atempo=0.62996",          # +8 semitones, same speed
    "deep": "asetrate=48000*0.7071,aresample=48000,atempo=1.41421,bass=g=3:f=110:w=0.7",   # -6 semitones
    "robot": "afftfilt=real='hypot(re,im)*sin(0)':imag='hypot(re,im)*cos(0)':win_size=512:overlap=0.75,acompressor=threshold=-18dB:ratio=3:makeup=2,volume=3.2",
    "telephone": "highpass=f=320:p=2,lowpass=f=3300:p=2,acompressor=threshold=-22dB:ratio=6:attack=3:release=80:makeup=3,volume=1.2",
    "radio": "highpass=f=220:p=2,lowpass=f=4800:p=2,equalizer=f=1800:t=q:w=1:g=5,acompressor=threshold=-20dB:ratio=4:makeup=2,"
             "acrusher=level_in=1:level_out=1:bits=10:mode=log:aa=1",
    "megaphone": "highpass=f=500:p=2,lowpass=f=3800:p=2,equalizer=f=1600:t=q:w=0.8:g=8,acompressor=threshold=-26dB:ratio=10:attack=1:release=60:makeup=4,"
                 "alimiter=limit=0.8,aecho=in_gain=1:out_gain=0.8:delays=60:decays=0.2",
    "underwater": "lowpass=f=520:p=2,chorus=in_gain=0.6:out_gain=0.9:delays=40|62:decays=0.4|0.3:speeds=0.35|0.5:depths=3|2.5,volume=1.6",
    "alien": "asetrate=48000*1.1892,aresample=48000,atempo=0.84090,tremolo=f=28:d=0.55,chorus=in_gain=0.6:out_gain=0.8:delays=25|37:decays=0.4|0.3:speeds=0.8|1.1:depths=2|2",
    "cave": "aecho=in_gain=1:out_gain=0.85:delays=90|190|330|520:decays=0.45|0.35|0.25|0.15,lowpass=f=6500",
    # small old speaker / record player / driven hard
    "lofi": "highpass=f=250:p=2,lowpass=f=3800:p=2,acrusher=level_in=1:level_out=1.2:bits=8:mode=log:aa=1,volume=1.4",
    "vinyl": "highpass=f=80:p=2,lowpass=f=7000:p=2,bass=g=2:f=180:w=0.8,acompressor=threshold=-20dB:ratio=3:makeup=2,"
             "aecho=in_gain=1:out_gain=0.9:delays=18:decays=0.08",
    "distorted": "volume=8,alimiter=limit=0.5:level=disabled,asoftclip=type=hard:threshold=0.4,highpass=f=120,lowpass=f=6000,volume=1.2",
    # spaces: early reflections that grow from a room to a stadium
    "room": "aecho=in_gain=1:out_gain=0.9:delays=11|17|23|31:decays=0.35|0.28|0.2|0.14",
    "hall": "aecho=in_gain=1:out_gain=0.85:delays=29|47|71|103|149|211:decays=0.42|0.36|0.3|0.24|0.18|0.12",
    "cathedral": "aecho=in_gain=1:out_gain=0.8:delays=61|113|179|263|367|503|691:decays=0.5|0.45|0.4|0.34|0.28|0.21|0.15,lowpass=f=7000",
    "stadium": "aecho=in_gain=1:out_gain=0.8:delays=120|240|380|560|780:decays=0.45|0.38|0.3|0.22|0.14,highpass=f=150,lowpass=f=6500",
    "whisper": "highpass=f=900:p=2,afftfilt=real='hypot(re,im)*cos((random(0)*2-1)*2*3.14)':imag='hypot(re,im)*sin((random(1)*2-1)*2*3.14)':win_size=1024:overlap=0.75,"
               "treble=g=5:f=6000:w=0.6,volume=4",
}
VOICE_PRESETS = {
    "off":     {"label": "कुछ नहीं (original)", "denoise": "off", "highpass": 0},
    "clean":   {"label": "साफ़ (हल्का)", "highpass": 80, "compress": 0.3},
    "studio":  {"label": "Studio (recommended)", "highpass": 80, "bass": 1, "mud": -2, "presence": 3, "treble": 2, "deess": 0.4, "compress": 0.5, "gate": 0.2},
    "soft":    {"label": "Soft / warm (मुलायम)", "highpass": 70, "bass": 3, "mud": -1, "presence": 0.5, "treble": -2, "deess": 0.6, "compress": 0.4, "gate": 0.15},
    "podcast": {"label": "Podcast / radio (भरी हुई)", "highpass": 90, "bass": 2.5, "mud": -3, "presence": 4, "treble": 1, "deess": 0.5, "compress": 0.75, "gate": 0.3},
    "bright":  {"label": "Clear / bright (तेज़ साफ़)", "highpass": 100, "mud": -3, "presence": 5, "treble": 3, "deess": 0.5, "compress": 0.5, "gate": 0.2},
    "phone":   {"label": "Phone mic fix", "highpass": 120, "bass": 2, "mud": -4, "presence": 3, "treble": 1.5, "deess": 0.6, "compress": 0.6, "gate": 0.35},
}


def voice_settings(cfg: dict | None) -> dict:
    """Merge preset defaults with the creator's overrides → final numbers."""
    cfg = dict(cfg or {})
    preset = cfg.get("preset") or "studio"
    out = {k: v["default"] for k, v in VOICE_PARAMS.items()}
    out.update({k: v for k, v in VOICE_PRESETS.get(preset, {}).items() if k != "label"})
    for k, spec in VOICE_PARAMS.items():
        v = cfg.get(k)
        if v is None or v == "":
            continue
        if "choices" in spec:
            if v in spec["choices"]:
                out[k] = v
        else:
            try:
                out[k] = max(spec["min"], min(spec["max"], float(v)))
            except (TypeError, ValueError):
                pass
    out["preset"] = preset
    return out


def voice_chain(cfg: dict | None, duration: float) -> str:
    """ffmpeg filters (comma-joined, no labels) that polish a spoken voice track."""
    v = voice_settings(cfg)
    f: list[str] = []
    if v["highpass"] > 0:
        f.append(f"highpass=f={v['highpass']:.0f}:p=2")
    if v["denoise"] == "light":
        f.append("afftdn=nf=-24:tn=1")
    if v["gate"] > 0:
        # gentle expander: quiet breaths/room noise between words go down, never to silence
        f.append(f"agate=threshold={0.004 + 0.02 * v['gate']:.4f}:ratio={1.5 + 3 * v['gate']:.2f}:range={10 ** (-(4 + 14 * v['gate']) / 20):.3f}:attack=5:release=180")
    if v["bass"]:
        f.append(f"bass=g={v['bass']:.1f}:f=120:w=0.7")
    if v["mud"]:
        f.append(f"equalizer=f=300:t=q:w=1.1:g={v['mud']:.1f}")
    if v["presence"]:
        f.append(f"equalizer=f=3500:t=q:w=1.2:g={v['presence']:.1f}")
    if v["treble"]:
        f.append(f"treble=g={v['treble']:.1f}:f=9000:w=0.6")
    if v["deess"] > 0:
        f.append(f"deesser=i={0.15 + 0.6 * v['deess']:.2f}:m=0.5:f=0.5:s=o")
    if v["compress"] > 0:
        c = v["compress"]
        f.append(f"acompressor=threshold={-14 - 12 * c:.1f}dB:ratio={1.5 + 4.5 * c:.2f}:attack=6:release=140:makeup={1 + 3 * c:.2f}:knee=4")
    if abs(v["pitch"]) >= 0.25:
        k = 2 ** (v["pitch"] / 12)
        f.append(f"asetrate=48000*{k:.5f},aresample=48000,atempo={1 / k:.5f}")
    if VOICE_CHARACTERS.get(v.get("character") or "none"):
        f.append(VOICE_CHARACTERS[v["character"]])
    if v["chorus"] > 0:
        c = v["chorus"]
        f.append(f"chorus=in_gain=0.6:out_gain={0.35 + 0.55 * c:.2f}:delays=55|68:decays={0.25 + 0.3 * c:.2f}|{0.2 + 0.25 * c:.2f}:speeds=0.25|0.4:depths=2|1.5")
    if v["echo"] > 0:
        e, ms = v["echo"], int(v["echo_ms"])
        f.append(f"aecho=in_gain=1:out_gain=0.95:delays={ms}|{2 * ms}:decays={0.55 * e:.2f}|{0.25 * e:.2f}")
    if v["reverb"] > 0:
        r = v["reverb"]
        f.append(f"aecho=in_gain=1:out_gain=0.9:delays=31|53|79|113|151:decays={0.3 * r:.2f}|{0.25 * r:.2f}|{0.2 * r:.2f}|{0.15 * r:.2f}|{0.1 * r:.2f}")
    if abs(v["volume"] - 1.0) > 1e-3:
        f.append(f"volume={v['volume']:.3f}")
    if v["fade_in"] > 0:
        f.append(f"afade=t=in:d={min(v['fade_in'], duration / 2):.2f}")
    if v["fade_out"] > 0:
        d = min(v["fade_out"], duration / 2)
        f.append(f"afade=t=out:st={max(0.0, duration - d):.3f}:d={d:.2f}")
    return ",".join(f)


def voice_tail(cfg: dict | None) -> str:
    """Filters that go on the FINAL mix (after loudnorm): stereo width needs a stereo signal, the
    voice itself is mixed in mono. Empty when nothing is set."""
    v = voice_settings(cfg)
    if v["width"] > 1.001:
        w = v["width"] - 1.0
        # a Haas widener: a few ms of delay between the channels, scaled by the width slider
        return (f"aformat=channel_layouts=stereo,haas=level_in=1:level_out=1:side_gain={0.3 + 0.7 * w:.2f}"
                f":left_delay={2 + 8 * w:.2f}:right_delay={2.1 + 11 * w:.2f}:left_gain=1:right_gain=1")
    return ""


# ---- track-level audio (timeline lane headers: volume / mute / solo) ----
# effects.track_audio = {"audio": {"vol": 1, "mute": false, "solo": false}, "audio:0": {...}, ...}
# "audio" is lane A1 (the recording's voice + AI voice-over + music); "audio:k" are the SFX lanes A2+.
def track_gain(e: dict, lane: str) -> float:
    """Final gain of a lane after volume, mute and solo (solo on any lane mutes the others)."""
    ta = e.get("track_audio") or {}
    if not isinstance(ta, dict):
        return 1.0
    solo = {k for k, v in ta.items() if isinstance(v, dict) and v.get("solo")}
    cfg = ta.get(lane) if isinstance(ta.get(lane), dict) else {}
    if cfg.get("mute") or (solo and lane not in solo):
        return 0.0
    try:
        return max(0.0, min(2.0, float(cfg.get("vol", 1) if cfg.get("vol") is not None else 1)))
    except (TypeError, ValueError):
        return 1.0


def overlay_input_args(item: dict, path: Path) -> list[str]:
    """ffmpeg input args for a B-roll clip or image overlay item."""
    dur = max(0.2, float(item["end"]) - float(item["start"]))
    if item.get("type") == "image":
        return ["-loop", "1", "-t", f"{dur:.3f}", "-i", str(_ff_still(path))]
    return [*alpha_decoder(path), "-t", f"{dur + 0.5:.3f}", "-i", str(path)]


def alpha_decoder(path: Path | str) -> list[str]:
    """A transparent VP9 webm (character clips, stickers with alpha, 3D Studio renders) only keeps its alpha
    through the libvpx decoder — ffmpeg's native vp9 decoder drops it. Must go before that input's -i."""
    return ["-c:v", "libvpx-vp9"] if is_webm(path) else []


def is_webm(path: Path | str) -> bool:
    """By extension, or by the EBML magic for worker downloads that carry no extension."""
    p = Path(path)
    if p.suffix.lower() == ".webm":
        return True
    if p.suffix:
        return False
    try:
        with p.open("rb") as f:
            return f.read(4) == b"\x1a\x45\xdf\xa3"
    except OSError:
        return False


BLENDS = {"normal": "Normal", "screen": "Screen (काला हटे — light leak, particles)", "black": "काला background हटाएँ",
          "white": "सफ़ेद background हटाएँ", "green": "Green screen हटाएँ", "blue": "Blue screen हटाएँ"}


def _key(item: dict) -> str:
    """Make part of an overlay transparent (green screen, black/white background, screen-like glow)."""
    b = item.get("blend") or "normal"
    sim = float(item.get("key_sim", .25) or .25)
    if b == "green":
        return f",format=rgba,colorkey=0x00FF00:{sim:.2f}:0.15"
    if b == "blue":
        return f",format=rgba,colorkey=0x0000FF:{sim:.2f}:0.15"
    if b == "black":
        return f",format=rgba,colorkey=0x000000:{min(sim, .2):.2f}:0.1"
    if b == "white":
        return f",format=rgba,colorkey=0xFFFFFF:{min(sim, .2):.2f}:0.1"
    if b == "screen":
        return ",format=rgba,lumakey=threshold=0:tolerance=0.08:softness=0.35"
    return ""


ALPHA_RANGE = "lut=y='if(lt(val\\,22)\\,0\\,clip((val-16)*255/219\\,0\\,255))'"


_CPN = [0]


def color_pop_filter(alpha_label: str, video_label: str, out_label: str,
                     bg_saturation: float = 0.0, bg_brightness: float = -0.02,
                     bg_contrast: float = 1.05) -> list[str]:
    """Color Pop: person stays in full color, background is desaturated (B&W by default).
    Uses the person matte (alpha) to composite: colored person over desaturated background.
    Returns a list of ffmpeg filter chain strings."""
    _CPN[0] += 1
    n = _CPN[0]
    sat = max(0.0, min(1.0, float(bg_saturation)))
    bri = max(-0.3, min(0.3, float(bg_brightness)))
    con = max(0.5, min(2.0, float(bg_contrast)))
    return [
        # extract and clean alpha matte
        f"{alpha_label}format=gray,{ALPHA_RANGE}[cpa{n}]",
        # split video into person foreground and background
        f"{video_label}split[cpfg{n}][cpbg{n}]",
        # desaturate background
        f"[cpbg{n}]eq=saturation={sat}:brightness={bri}:contrast={con}[cpbw{n}]",
        # scale alpha to match foreground
        f"[cpa{n}][cpfg{n}]scale2ref=flags=bicubic[cpam{n}][cpfgr{n}]",
        # composite: coloured person over B&W background
        f"[cpbw{n}][cpfgr{n}][cpam{n}]maskedmerge{out_label}",
    ]


def edge_filter(shrink: float, feather: float, short_side: int) -> str:
    """Edge refinement of a gray alpha: shrink (erode) the matte by `shrink` px and soften it by
    `feather` px. Values are in pixels of a 720p picture and scale with the real size."""
    k = max(0.5, short_side / 720)
    f = []
    n = int(round(max(0.0, min(8.0, float(shrink or 0))) * k))
    f += ["erosion"] * n
    fe = max(0.0, min(8.0, float(feather or 0))) * k
    if fe >= 0.3:
        f.append(f"gblur=sigma={fe:.2f}")
    return ",".join(f)


def _cut_src(item: dict, input_index: int, alpha_index: int | None, idx: int, h: int) -> tuple[str, str, str]:
    """Source picture of an overlay: the clip itself, or — for a "सिर्फ़ इंसान" (cutout) clip — the
    clip with its cached person matte as alpha. → (pre-chain;, source label, key filter)."""
    if alpha_index is None:
        return "", f"[{input_index}:v]", _key(item)
    edge = edge_filter(item.get("edge_shrink", 0), item.get("edge_feather", 0), h)
    pre = (f"[{alpha_index}:v]extractplanes=y,{ALPHA_RANGE}{',' + edge if edge else ''}[oa{idx}];"
           f"[oa{idx}][{input_index}:v]scale2ref=flags=bicubic[oas{idx}][ovs{idx}];"
           f"[ovs{idx}]format=rgba[ovr{idx}];[ovr{idx}][oas{idx}]alphamerge[ocut{idx}];")
    return pre, f"[ocut{idx}]", ""  # the person matte replaces colour keying


def cover_fill(item: dict, w: int, h: int) -> str:
    """Fill the frame with the clip. `focus_x` / `focus_y` (0 … 1: where the subject is in the clip) keep that point in
    the picture when the sides or top are cut off — a second camera's face in a vertical video. Default = the middle."""
    def at(k: str) -> float | None:
        try:
            v = item.get(k)
            return None if v in (None, "") else max(0.0, min(1.0, float(v)))
        except (TypeError, ValueError):
            return None
    fx_, fy_ = at("focus_x"), at("focus_y")
    crop = f"crop={w}:{h}"
    if fx_ is not None or fy_ is not None:
        cx = f"max(0\\,min(iw-{w}\\,iw*{fx_ if fx_ is not None else 0.5:.4f}-{w}/2))"
        cy = f"max(0\\,min(ih-{h}\\,ih*{fy_ if fy_ is not None else 0.5:.4f}-{h}/2))"
        crop += f":{cx}:{cy}"
    return f"scale={w}:{h}:force_original_aspect_ratio=increase,{crop}"


def overlay_filter(item: dict, input_index: int, w: int, h: int, in_label: str, out_label: str, idx: int,
                   alpha_index: int | None = None) -> str:
    """Full-frame B-roll (fit: cover), a picture-in-picture box, or a free transform
    (fit: free → x, y, scale, opacity, rotate, optional keyframe `to` for a move/zoom).
    alpha_index: input with the clip's person matte → only the person is laid over the video."""
    s, e = float(item["start"]), float(item["end"])
    pip = item.get("fit") == "pip"
    if item.get("fit") == "free":
        return _free_overlay(item, input_index, w, h, in_label, out_label, idx, alpha_index)
    pre, src, key = _cut_src(item, input_index, alpha_index, idx, h)
    if pip:
        bw, bh = int(w * 0.42), int(h * 0.42 * (9 / 16) if w < h else h * 0.42)
        prep = (f"{pre}{src}scale={bw}:{bh}:force_original_aspect_ratio=increase,crop={bw}:{bh}{key},"
                f"setpts=PTS-STARTPTS+{s:.3f}/TB[ov{idx}]")
        pos = {"tl": "24:24", "tr": f"W-w-24:24", "bl": f"24:H-h-{int(h*0.28)}", "br": f"W-w-24:H-h-{int(h*0.28)}"}.get(item.get("pos", "tr"), "W-w-24:24")
    else:
        fill = ken_burns(item, w, h) or cover_fill(item, w, h)
        prep = (f"{pre}{src}{fill}{key},"
                f"setpts=PTS-STARTPTS+{s:.3f}/TB[ov{idx}]")
        pos = "0:0"
    fade = ""
    if item.get("fade", True) and not pip:
        fade = f",fade=t=in:st={s:.3f}:d=0.25:alpha=1,fade=t=out:st={max(s, e - 0.25):.3f}:d=0.25:alpha=1"
        prep = prep.replace(f"[ov{idx}]", f",format=yuva420p{fade}[ov{idx}]")
    return (f"{prep};{in_label}[ov{idx}]overlay={pos}:enable='between(t\\,{s:.3f}\\,{e:.3f})'"
            f":eof_action=pass{out_label}")


def _lerp(a: float, b: float, s: float, e: float) -> str:
    d = max(0.05, e - s)
    return f"({a:.4f}+({b:.4f}-{a:.4f})*min(1\\,max(0\\,(t-{s:.3f})/{d:.3f})))"


def frame_style(item: dict, ow: int, idx: int) -> str:
    """Photo-frame look of a free picture / sticker, as filters appended to its RGBA chain ('' when none is set):
    `border` (0–0.08 of its width) + `border_color`, `radius` (0–0.5: rounded corners … circle), `shadow` (0–1 strength).
    The canvas grows by the shadow's margin; the picture stays centred in it."""
    def num(k: str, hi: float) -> float:
        try:
            return max(0.0, min(hi, float(item.get(k) or 0)))
        except (TypeError, ValueError):
            return 0.0
    border, radius, shadow = num("border", 0.08), num("radius", 0.5), num("shadow", 1.0)
    out = ""
    if border > 0.001:
        bw = max(1, int(round(ow * border)))
        out += f",drawbox=x=0:y=0:w=iw:h=ih:color={_c(str(item.get('border_color') or '#FFFFFF'))}:t={bw}"
    if radius > 0.005:
        r_ = f"({radius:.4f}*min(W\\,H))"
        inside = f"lte(hypot(max(abs(X-W/2)-(W/2-{r_})\\,0)\\,max(abs(Y-H/2)-(H/2-{r_})\\,0))\\,{r_})"
        out += f",geq=r='r(X\\,Y)':g='g(X\\,Y)':b='b(X\\,Y)':a='alpha(X\\,Y)*{inside}'"
    if shadow > 0.02:
        m, o = max(8, int(ow * 0.09)), max(2, int(ow * 0.03))
        out += (f",pad=iw+{2 * m}:ih+{2 * m}:{m}:{m}:color=black@0,split[ovsa{idx}][ovsb{idx}];"
                # the shadow copy: black, soft, pushed down-right by o px (crop + pad moves it; the picture stays where it is)
                f"[ovsb{idx}]colorchannelmixer=rr=0:gg=0:bb=0:aa={0.75 * shadow:.3f},gblur=sigma={max(1.5, ow * 0.022):.1f},"
                f"crop=iw-{o}:ih-{o}:0:0,pad=iw+{o}:ih+{o}:{o}:{o}:color=black@0[ovsh{idx}];"
                f"[ovsh{idx}][ovsa{idx}]overlay=x=0:y=0:format=rgb,format=rgba")
    return out


KEN_BURNS = {"none": "नहीं", "zoom_in": "धीरे zoom in", "zoom_out": "धीरे zoom out", "pan_left": "बाएँ सरकना ←", "pan_right": "दाएँ सरकना →",
             "pan_up": "ऊपर सरकना ↑", "pan_down": "नीचे सरकना ↓"}


def frame_margin(item: dict, ow: int) -> int:
    """Pixels the shadow of `frame_style` adds on every side of the picture (0 without a shadow)."""
    try:
        sh = max(0.0, min(1.0, float(item.get("shadow") or 0)))
    except (TypeError, ValueError):
        sh = 0.0
    return max(8, int(ow * 0.09)) if sh > 0.02 else 0


def sticker_anim(anim: str, t: float, dur: float) -> dict:
    """The entrance / idle animation of a free picture at clip second t — the same maths as the legacy overlay filter and the
    editor preview (pro.js stickerAnim): {k: size ×, dx, dy: move in frame widths / heights, rot: degrees, op: opacity}."""
    import math
    u = max(0.0, min(1.0, t / 0.35))
    tp = max(0.0, t)
    o = {"k": 1.0, "dx": 0.0, "dy": 0.0, "rot": 0.0, "op": max(0.0, min(1.0, min(t / 0.15, (dur - t) / 0.2)))}
    if anim == "pop":
        o["k"] = 0.2 + u / 0.7 * 0.95 if u < 0.7 else 1.15 - 0.15 * (u - 0.7) / 0.3
    elif anim == "bounce":
        o["k"] = (u / 0.6 * 1.18 if u < 0.6 else 1.18 - 0.18 * (u - 0.6) / 0.4) + 0.04 * math.sin(10 * tp) * math.exp(-4 * tp)
    elif anim == "zoom":
        o["k"] = 1.6 - 0.6 * u
    elif anim == "slide_up":
        o["dy"] = 0.35 * max(0.0, 1 - t / 0.35) ** 2
    elif anim == "slide_left":
        o["dx"] = 0.6 * max(0.0, 1 - t / 0.35) ** 2
    elif anim == "drop":
        o["dy"] = -(max(0.0, 1 - t / 0.45) ** 2)
    elif anim == "shake":
        o["dx"] = 0.012 * math.sin(60 * t) * math.exp(-3 * tp)
    elif anim == "float":
        o["dy"] = 0.01 * math.sin(4 * t)
    elif anim == "spin":
        v = max(0.0, min(1.0, t / 0.5))
        o["rot"], o["k"] = -360 * (1 - v) ** 2, 0.3 + 0.7 * v
    elif anim == "rotate_in":
        o["rot"] = -90 * max(0.0, 1 - t / 0.4) ** 2
    elif anim == "wiggle":
        o["rot"] = 4 * math.sin(12.566 * t)
    elif anim == "elastic":
        o["k"] = max(0.05, 1 - math.exp(-6 * tp) * math.cos(18 * tp))
    elif anim == "flip":                       # the pro compositor cannot squeeze one axis: a quick grow instead
        o["k"] = max(0.04, math.sin(math.pi / 2 * max(0.0, min(1.0, t / 0.4))))
    elif anim == "glitch" and t < 0.45:
        o["dx"], o["dy"] = 0.03 * math.sin(97 * t), 0.008 * math.sin(53 * t)
    return o


# ---- exit and loop animations of a free picture / sticker (the entrance is `anim`, above)
OUT_ANIMS = {"none": "कोई नहीं", "fade": "Fade out", "shrink": "छोटा होकर गायब", "pop_out": "Pop out", "zoom_out": "Zoom out (बड़ा होकर)",
             "slide_down": "नीचे निकले", "slide_up": "ऊपर निकले", "slide_right": "दाएँ निकले", "fall": "नीचे गिरे",
             "spin_out": "घूमकर गायब", "flip_out": "पलटकर गायब"}
LOOP_ANIMS = {"none": "कोई नहीं", "float": "Float (हवा में)", "bob": "उछलना (bob)", "pulse": "Pulse (धड़कन)", "heartbeat": "Heartbeat ❤",
              "wiggle": "Wiggle", "swing": "Swing (झूला)", "spin": "लगातार घूमना", "shake": "Shake", "sway": "Sway (धीरे दाएँ-बाएँ)",
              "orbit": "Orbit (गोल घूमना)"}
_OUT_LEN = {"fall": 0.45, "spin_out": 0.5, "flip_out": 0.4}


def sticker_anim_out(anim: str, t: float, dur: float) -> dict:
    """The exit animation at clip second t: same keys as sticker_anim (u = 1 well before the end → 0 at the end)."""
    import math
    D = _OUT_LEN.get(anim, 0.35)
    u = max(0.0, min(1.0, (dur - t) / D))
    o = {"k": 1.0, "dx": 0.0, "dy": 0.0, "rot": 0.0, "op": 1.0}
    if anim == "fade":
        o["op"] = u
    elif anim == "shrink":
        o["k"] = max(0.02, 1 - (1 - u) ** 2)
    elif anim == "pop_out":
        o["k"] = max(0.02, u / 0.3 * 1.15) if u < 0.3 else 1.15 - 0.15 * (u - 0.3) / 0.7
    elif anim == "zoom_out":
        o["k"], o["op"] = 1 + 0.6 * (1 - u), u
    elif anim == "slide_down":
        o["dy"] = 0.35 * (1 - u) ** 2
    elif anim == "slide_up":
        o["dy"] = -0.35 * (1 - u) ** 2
    elif anim == "slide_right":
        o["dx"] = 0.6 * (1 - u) ** 2
    elif anim == "fall":
        o["dy"] = (1 - u) ** 2
    elif anim == "spin_out":
        o["rot"], o["k"] = 360 * (1 - u) ** 2, 0.3 + 0.7 * u
    elif anim == "flip_out":
        o["k"] = max(0.04, math.sin(math.pi / 2 * u))
    return o


def loop_anim(anim: str, t: float, speed: float = 1.0) -> dict:
    """A movement that repeats for as long as the clip is on screen: {k, dx, dy, rot} at clip second t."""
    import math
    f = max(0.25, min(4.0, float(speed or 1)))
    w = 2 * math.pi * f
    o = {"k": 1.0, "dx": 0.0, "dy": 0.0, "rot": 0.0}
    if anim == "float":
        o["dy"] = 0.012 * math.sin(w * 0.5 * t)
    elif anim == "bob":
        o["dy"] = -0.02 * abs(math.sin(w * 0.75 * t))
    elif anim == "pulse":
        o["k"] = 1 + 0.06 * math.sin(w * t)
    elif anim == "heartbeat":
        ph = (t * f) % 1.0
        o["k"] = 1 + 0.08 * math.exp(-12 * ph) + 0.05 * math.exp(-12 * max(0.0, ph - 0.25)) * (ph >= 0.25)
    elif anim == "wiggle":
        o["rot"] = 5 * math.sin(w * 2 * t)
    elif anim == "swing":
        o["rot"] = 12 * math.sin(w * 0.6 * t)
    elif anim == "spin":
        o["rot"] = 90 * f * t
    elif anim == "shake":
        o["dx"] = 0.006 * math.sin(w * 9 * t)
    elif anim == "sway":
        o["dx"] = 0.015 * math.sin(w * 0.4 * t)
    elif anim == "orbit":
        o["dx"], o["dy"] = 0.015 * math.cos(w * 0.5 * t), 0.015 * math.sin(w * 0.5 * t)
    return o


def loop_expr(anim: str, speed: float = 1.0, var: str = "t") -> dict:
    """loop_anim as ffmpeg expressions of `var` (clip-local seconds; commas NOT escaped — keyframes.q does that):
    {"k": …, "dx": …, "dy": …, "rot": … (degrees)} — only the keys that move."""
    f = max(0.25, min(4.0, float(speed or 1)))
    w = 2 * 3.141592653589793 * f
    T = f"({var})"
    return {
        "float": {"dy": f"0.012*sin({w * 0.5:.5f}*{T})"},
        "bob": {"dy": f"-0.02*abs(sin({w * 0.75:.5f}*{T}))"},
        "pulse": {"k": f"(1+0.06*sin({w:.5f}*{T}))"},
        "heartbeat": {"k": f"(1+0.08*exp(-12*mod({T}*{f:.4f},1))+0.05*exp(-12*max(0,mod({T}*{f:.4f},1)-0.25))*gte(mod({T}*{f:.4f},1),0.25))"},
        "wiggle": {"rot": f"5*sin({w * 2:.5f}*{T})"},
        "swing": {"rot": f"12*sin({w * 0.6:.5f}*{T})"},
        "spin": {"rot": f"{90 * f:.4f}*{T}"},
        "shake": {"dx": f"0.006*sin({w * 9:.5f}*{T})"},
        "sway": {"dx": f"0.015*sin({w * 0.4:.5f}*{T})"},
        "orbit": {"dx": f"0.015*cos({w * 0.5:.5f}*{T})", "dy": f"0.015*sin({w * 0.5:.5f}*{T})"},
    }.get(anim, {})


def ken_burns(item: dict, w: int, h: int, fps: float = 25) -> str:
    """A still photo that fills the frame, slowly moving (zoompan on a 2× picture so the motion is smooth).
    '' when the item has no `kb` or is not an image."""
    kb = item.get("kb")
    if kb not in KEN_BURNS or kb == "none" or item.get("type") != "image":
        return ""
    try:
        k = max(0.05, min(0.5, float(item.get("kb_amount") or 0.18)))
    except (TypeError, ValueError):
        k = 0.18
    n = max(1, int(round((float(item["end"]) - float(item["start"])) * fps)))      # a looped picture comes in at 25 fps (legacy path)
    p_ = f"min(on/{n}\\,1)"
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    z = {"zoom_in": f"1+{k:.3f}*{p_}", "zoom_out": f"1+{k:.3f}*(1-{p_})"}.get(kb, f"{1 + k:.3f}")
    x = {"pan_left": f"(iw-iw/zoom)*(1-{p_})", "pan_right": f"(iw-iw/zoom)*{p_}"}.get(kb, cx)
    y = {"pan_up": f"(ih-ih/zoom)*(1-{p_})", "pan_down": f"(ih-ih/zoom)*{p_}"}.get(kb, cy)
    return (f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2},"
            f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={w}x{h}:fps={fps:g}")


def _free_overlay(item: dict, idx_in: int, w: int, h: int, in_label: str, out_label: str, idx: int,
                  alpha_index: int | None = None) -> str:
    s, e = float(item["start"]), float(item["end"])
    pre, src, key = _cut_src(item, idx_in, alpha_index, idx, h)
    x0, y0 = float(item.get("x", 0.5)), float(item.get("y", 0.5))          # centre, fraction of frame
    sc0 = float(item.get("scale", 0.4))                                       # width as fraction of frame width
    op = max(0.0, min(1.0, float(item.get("opacity", 1.0))))
    rot = float(item.get("rotate", 0))
    to = item.get("to") or {}
    x1, y1, sc1 = float(to.get("x", x0)), float(to.get("y", y0)), float(to.get("scale", sc0))
    ow = max(8, int(w * max(sc0, sc1)))
    prep = (f"{pre}{src}scale={ow}:-2:flags=bicubic,format=rgba{key}{frame_style(item, ow, idx)},setpts=PTS-STARTPTS+{s:.3f}/TB")
    anim = item.get("anim") or "none"
    # animated rotation (turns on the clip's own clock: t is already shifted to the output timeline)
    spin = {"spin": f"-2*PI*pow(max(0\\,1-(t-{s:.3f})/0.5)\\,2)", "rotate_in": f"-PI/2*pow(max(0\\,1-(t-{s:.3f})/0.4)\\,2)",
            "wiggle": f"0.07*sin(12.566*(t-{s:.3f}))"}.get(anim)
    if rot or spin:
        ang = f"{rot}*PI/180" + (f"+({spin})" if spin else "")
        prep += f",rotate='{ang}':c=black@0:ow='hypot(iw,ih)':oh=ow"
    if op < 1:
        prep += f",colorchannelmixer=aa={op:.3f}"
    if anim != "none":
        prep += f",fade=t=in:st={s:.3f}:d=0.15:alpha=1,fade=t=out:st={max(s, e - 0.2):.3f}:d=0.2:alpha=1"
    prep += f"[ovf{idx}]"
    zexpr = None
    if abs(sc1 - sc0) > 0.001:
        zexpr = _lerp(sc0, sc1, s, e)
    if anim in ("pop", "bounce", "zoom", "spin", "elastic"):
        # overshoot ease on the first 0.35 s: 0 → 1.15 → 1.0 (pop); bounce has a second, smaller kick
        u = f"min(1\\,max(0\\,(t-{s:.3f})/0.35))"
        if anim == "zoom":
            k = f"(1.6-0.6*{u})"
        elif anim == "spin":
            k = f"(0.3+0.7*min(1\\,max(0\\,(t-{s:.3f})/0.5)))"
        elif anim == "elastic":      # a damped spring: 0 → overshoot → settles on 1
            k = f"max(0.05\\,1-exp(-6*max(0\\,t-{s:.3f}))*cos(18*max(0\\,t-{s:.3f})))"
        elif anim == "bounce":
            k = f"(if(lt({u}\\,0.6)\\,{u}/0.6*1.18\\,1.18-0.18*({u}-0.6)/0.4)+0.04*sin(10*max(0\\,t-{s:.3f}))*exp(-4*max(0\\,t-{s:.3f})))"
        else:
            k = f"if(lt({u}\\,0.7)\\,0.2+{u}/0.7*0.95\\,1.15-0.15*({u}-0.7)/0.3)"
        base = zexpr or f"{max(sc0, sc1):.4f}"
        zexpr = f"({base})*({k})"
    if anim == "flip":
        # turns in around its vertical axis: the width opens 0 → full, the height stays
        base = zexpr or f"{max(sc0, sc1):.4f}"
        kx = f"max(0.04\\,sin(PI/2*min(1\\,max(0\\,(t-{s:.3f})/0.4))))"
        zw = f"'max(8\\,trunc(iw*({base})*{kx}*{w / ow:.6f}/2)*2)'"
        zh = f"'max(8\\,trunc(ih*({base})*{w / ow:.6f}/2)*2)'"
        prep = prep.replace(f"[ovf{idx}]", f",scale=w={zw}:h={zh}:eval=frame[ovf{idx}]")
    elif zexpr:
        # iw is the (possibly rotated → larger) canvas, ow the picture's own width: scale the canvas so the picture
        # itself gets the wanted width — a turned sticker no longer shrinks when it also animates
        zw = f"'max(8\\,trunc(iw*({zexpr})*{w / ow:.6f}/2)*2)'"
        prep = prep.replace(f"[ovf{idx}]", f",scale=w={zw}:h=-2:eval=frame[ovf{idx}]")
    px = f"'{w}*{_lerp(x0, x1, s, e)}-w/2'" if (x1 != x0) else f"'{w * x0:.1f}-w/2'"
    py = f"'{h}*{_lerp(y0, y1, s, e)}-h/2'" if (y1 != y0) else f"'{h * y0:.1f}-h/2'"
    if anim == "slide_up":
        py = f"'{h * y0:.1f}-h/2+{h * 0.35:.0f}*pow(max(0\\,1-(t-{s:.3f})/0.35)\\,2)'"
    elif anim == "slide_left":
        px = f"'{w * x0:.1f}-w/2+{w * 0.6:.0f}*pow(max(0\\,1-(t-{s:.3f})/0.35)\\,2)'"
    elif anim == "drop":
        py = f"'{h * y0:.1f}-h/2-{h:.0f}*pow(max(0\\,1-(t-{s:.3f})/0.45)\\,2)'"
    elif anim == "shake":
        px = f"'{w * x0:.1f}-w/2+{w * 0.012:.1f}*sin(60*t)*exp(-3*max(0\\,t-{s:.3f}))'"
    elif anim == "float":
        py = f"'{h * y0:.1f}-h/2+{h * 0.01:.1f}*sin(4*t)'"
    elif anim == "glitch":      # jumps sideways for the first half second, then sits still
        px = f"'{w * x0:.1f}-w/2+{w * 0.03:.1f}*sin(97*t)*lt(t-{s:.3f}\\,0.45)'"
        py = f"'{h * y0:.1f}-h/2+{h * 0.008:.1f}*sin(53*t)*lt(t-{s:.3f}\\,0.45)'"
    return (f"{prep};{in_label}[ovf{idx}]overlay=x={px}:y={py}:eval=frame:enable='between(t\\,{s:.3f}\\,{e:.3f})'"
            f":eof_action=pass{out_label}")


def watermark_filter(input_index: int, w: int, h: int, in_label: str, out_label: str,
                     opacity: float = 0.75, size: float = 0.14, pos: str = "tr",
                     x: float | None = None, y: float | None = None,
                     rotate: float = 0) -> str:
    lw = int(w * size)
    margin = int(min(w, h) * 0.035)
    # free positioning: center-based normalized coords with rotation
    if pos == "free" and x is not None and y is not None:
        prep = f"[{input_index}:v]scale={lw}:-2,format=rgba"
        if rotate:
            prep += f",rotate={rotate}*PI/180:c=black@0:ow='hypot(iw,ih)':oh=ow"
        prep += f",colorchannelmixer=aa={opacity:.2f}[wm]"
        px = f"'{w * x:.1f}-w/2'"
        py = f"'{h * y:.1f}-h/2'"
        return f"{prep};{in_label}[wm]overlay=x={px}:y={py}{out_label}"
    # backward-compatible corner positions
    place = {"tl": f"{margin}:{margin}", "tr": f"W-w-{margin}:{margin}",
             "bl": f"{margin}:H-h-{margin}", "br": f"W-w-{margin}:H-h-{margin}"}.get(pos, f"W-w-{margin}:{margin}")
    return (f"[{input_index}:v]scale={lw}:-1,format=rgba,colorchannelmixer=aa={opacity:.2f}[wm];"
            f"{in_label}[wm]overlay={place}{out_label}")


def title_events(titles: list[dict], width: int, height: int, font: str = "Poppins") -> tuple[str, list[str]]:
    """Text items → ASS (templates, in/out/loop animations): see engine/textfx.py."""
    from .textfx import title_events as _te
    return _te(titles, width, height, font)


STICKER_ANIMS = {"none": "कोई नहीं", "fade": "Fade", "pop": "Pop (bounce in)", "bounce": "Bounce", "zoom": "Zoom in",
                 "slide_up": "नीचे से", "slide_left": "दाएँ से", "drop": "ऊपर से गिरे", "shake": "Shake", "float": "Float",
                 "spin": "Spin (घूमकर आए)", "flip": "Flip (पलटकर)", "elastic": "Elastic (spring)",
                 "wiggle": "Wiggle (हिलना)", "glitch": "Glitch", "rotate_in": "Rotate in"}


TEXT_ANIMS = {"none": "कोई नहीं", "fade": "Fade", "pop": "Pop", "slide_up": "Slide up", "slide_left": "Slide in (बाएँ से)",
              "zoom_out": "Zoom out", "typewriter": "Typewriter", "bounce": "Bounce", "glow": "Glow pulse", "shake": "Shake",
              "flip": "Flip (पलटकर)", "spin": "Spin (घूमकर)", "wave": "Wave (लहर)", "elastic": "Elastic (spring)"}


def text_anim_tags(anim: str, an: int, w: int, h: int, dur_ms: int) -> str:
    """ASS override tags for in/out animation of a title."""
    cx = w / 2
    cy = {8: h * 0.12, 5: h / 2, 2: h * 0.88}.get(an, h / 2)
    o = min(400, dur_ms // 3)
    if anim == "none":
        return ""
    if anim == "fade":
        return f"\\fad(200,200)"
    if anim == "pop":
        return f"\\fad(80,150)\\fscx60\\fscy60\\t(0,160,\\fscx112\\fscy112)\\t(160,260,\\fscx100\\fscy100)"
    if anim == "slide_up":
        return f"\\fad(120,150)\\move({cx:.0f},{cy + h * 0.06:.0f},{cx:.0f},{cy:.0f},0,{o})"
    if anim == "slide_left":
        return f"\\fad(100,150)\\move({cx - w * 0.25:.0f},{cy:.0f},{cx:.0f},{cy:.0f},0,{o})"
    if anim == "zoom_out":
        return f"\\fad(80,150)\\fscx160\\fscy160\\t(0,{o},\\fscx100\\fscy100)"
    if anim == "bounce":
        return (f"\\fad(60,150)\\move({cx:.0f},{cy - h * 0.08:.0f},{cx:.0f},{cy:.0f},0,{o // 2})"
                f"\\fscy80\\t({o // 2},{o // 2 + 90},\\fscy115)\\t({o // 2 + 90},{o // 2 + 200},\\fscy100)")
    if anim == "glow":
        return f"\\fad(150,150)\\blur2\\t(0,{dur_ms // 2},\\blur10)\\t({dur_ms // 2},{dur_ms},\\blur2)"
    if anim == "shake":
        return (f"\\fad(80,120)\\t(0,60,\\frz2)\\t(60,120,\\frz-2)\\t(120,180,\\frz1.5)\\t(180,240,\\frz-1)\\t(240,300,\\frz0)")
    if anim == "typewriter":
        return ""
    if anim == "flip":
        return f"\\fad(60,150)\\fscy0\\t(0,{o},\\fscy110)\\t({o},{o + 80},\\fscy100)"
    if anim == "spin":
        return f"\\fad(60,120)\\frz90\\fscx60\\fscy60\\t(0,{o},\\frz0\\fscx100\\fscy100)"
    if anim == "wave":
        half = dur_ms // 2
        return (f"\\fad(100,100)\\frz-3\\t(0,{half // 3},\\frz3)\\t({half // 3},{2 * half // 3},\\frz-2)"
                f"\\t({2 * half // 3},{half},\\frz1.5)\\t({half},{dur_ms},\\frz0)")
    if anim == "elastic":
        return (f"\\fad(60,120)\\fscx40\\fscy40\\t(0,{o // 2},\\fscx120\\fscy120)"
                f"\\t({o // 2},{o},\\fscx90\\fscy90)\\t({o},{o + 100},\\fscx105\\fscy105)"
                f"\\t({o + 100},{o + 180},\\fscx100\\fscy100)")
    return "\\fad(150,150)"


# ---------------------------------------------------------------------------
# Body effects (need the cached alpha video from engine/matting.py)
BODY_BG = {"none": "जैसा है", "blur": "Blur", "dim": "Dark", "bw": "रंग सिर्फ़ इंसान पर (बाकी B&W)", "flat": "Solid colour",
           "image": "Image (library)", "video": "Video (library)", "gradient": "Gradient"}
POP_TONES = {"gray": "काला-सफ़ेद", "sepia": "Sepia (पुराना)", "cool": "ठंडा नीला"}


def pop_filter(body: dict) -> str:
    """Colour pop: the background loses its colour (fully or by `pop_amt`), optionally toned."""
    amt = max(0.0, min(1.0, float(body.get("pop_amt", 1.0) if body.get("pop_amt") is not None else 1.0)))
    tone = body.get("pop_tone", "gray") or "gray"
    f = f"eq=saturation={1 - amt:.3f}"
    if tone == "sepia" and amt > 0:
        # sepia on the desaturated picture, faded in with the amount
        f += ",colorchannelmixer=rr=.393:rg=.769:rb=.189:gr=.349:gg=.686:gb=.168:br=.272:bg=.534:bb=.131" + (f":pa={1 - amt:.2f}" if amt < 0.99 else "")
    elif tone == "cool" and amt > 0:
        f += f",colorbalance=bs={0.25 * amt:.3f}:ms={0.12 * amt:.3f}:rs=-{0.08 * amt:.3f}"
    return f
BODY_ANIMS = {"none": "कोई नहीं", "drop": "आसमान से गिरे (drop-in)", "pop": "Pop out", "slide": "Slide in", "blink": "Blink / strobe",
              "rise": "नीचे से उठे"}


def body_chain(body: dict, w: int, h: int, v_in: str, a_in: str, out_label: str, *, extra_inputs: dict,
               ass_behind: str | None = None, fonts_dir: str | None = None, fps: float = 30.0,
               duration: float = 60.0) -> list[str]:
    """Compose: background → glow → stroke → text-behind → subject (animated) → clones.
    v_in: cut video label; a_in: cut alpha (gray, same size). extra_inputs: {'bg_image': idx, 'bg_video': idx}."""
    ch: list[str] = []
    bg_mode = body.get("bg", "blur")
    fr = f"{fps:.3f}".rstrip("0").rstrip(".")
    # --- person transform (size / position / mirror) — applied to picture and mask together
    s_ = max(0.3, min(2.0, float(body.get("subj_scale", 1.0) or 1.0)))
    dx, dy = float(body.get("subj_x", 0) or 0), float(body.get("subj_y", 0) or 0)
    flip = bool(body.get("flip"))
    moved = abs(s_ - 1) > 1e-3 or abs(dx) > 1e-3 or abs(dy) > 1e-3 or flip

    def _xf(src: str, dst: str, gray: bool) -> str:
        sw, sh = max(2, int(w * s_ / 2) * 2), max(2, int(h * s_ / 2) * 2)
        f = f"{src}" + ("format=gray," if gray else "") + ("hflip," if flip else "") + f"scale={sw}:{sh}"
        if s_ <= 1:
            ox = int(max(0, min(w - sw, (w - sw) / 2 + dx * w)))
            oy = int(max(0, min(h - sh, (h - sh) / 2 + dy * h)))
            f += f",pad={w}:{h}:{ox}:{oy}:black"
        else:
            cx = int(max(0, min(sw - w, (sw - w) / 2 - dx * w)))
            cy = int(max(0, min(sh - h, (sh - h) / 2 - dy * h)))
            f += f",crop={w}:{h}:{cx}:{cy}"
        return f + dst
    # --- background
    if bg_mode == "blur":
        ch.append(f"{v_in}split[bsrc][bsub];[bsrc]gblur=sigma={float(body.get('bg_blur', 18)):.1f},eq=brightness=-0.04[bg0]")
        v_sub = "[bsub]"
    elif bg_mode == "dim":
        ch.append(f"{v_in}split[bsrc][bsub];[bsrc]eq=brightness=-0.35:saturation=0.6[bg0]")
        v_sub = "[bsub]"
    elif bg_mode == "bw":
        ch.append(f"{v_in}split[bsrc][bsub];[bsrc]{pop_filter(body)}[bg0]")
        v_sub = "[bsub]"
    elif bg_mode == "flat":
        ch.append(f"color=c={_c(body.get('bg_color', '#111111'))}:s={w}x{h}:r={fr},format=yuv420p[bg0]")
        ch.append(f"{v_in}copy[bsub]")
        v_sub = "[bsub]"
    elif bg_mode == "gradient":
        c1, c2 = _c(body.get("bg_color", "#1b1f3a")), _c(body.get("bg_color2", "#f2b33d"))
        ch.append(f"gradients=s={w}x{h}:c0={c1}:c1={c2}:x0=0:y0=0:x1={w}:y1={h}:speed=0.02:r={fr},format=yuv420p[bg0]")
        ch.append(f"{v_in}copy[bsub]")
        v_sub = "[bsub]"
    elif bg_mode in ("image", "video") and extra_inputs.get("bg_" + bg_mode) is not None:
        idx = extra_inputs["bg_" + bg_mode]
        sp = max(0.25, min(4.0, float(body.get("bg_speed", 1.0) or 1.0)))
        pre = f"[{idx}:v]" + (f"setpts=PTS/{sp:.3f}," if bg_mode == "video" and abs(sp - 1) > 1e-3 else "") + f"fps={fr},"
        if body.get("bg_fit") == "contain":
            ch.append(f"{pre}split[bgA][bgB];[bgA]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},gblur=sigma=30[bgAb];"
                      f"[bgB]scale={w}:{h}:force_original_aspect_ratio=decrease[bgBf];[bgAb][bgBf]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[bg0]")
        else:
            ch.append(f"{pre}scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,format=yuv420p[bg0]")
        ch.append(f"{v_in}copy[bsub]")
        v_sub = "[bsub]"
    else:
        ch.append(f"{v_in}split[bg0][bsub]")
        v_sub = "[bsub]"
    # --- background adjustments: slow zoom, extra blur, darken, colour tint
    adj = []
    z = max(0.0, min(0.5, float(body.get("bg_zoom", 0) or 0)))
    if z > 0:
        n = max(1, int(duration * fps))
        adj.append(f"scale={w * 2}:{h * 2},zoompan=z='1+{z:.3f}*min(on/{n}\\,1)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fr}")
    bb = float(body.get("bg_blur2", 0) or 0)
    if bb > 0 and bg_mode not in ("blur",):
        adj.append(f"gblur=sigma={bb:.1f}")
    dim = max(0.0, min(0.9, float(body.get("bg_dim", 0) or 0)))
    if dim > 0:
        adj.append(f"eq=brightness={-0.5 * dim:.3f}:saturation={1 - 0.4 * dim:.3f}")
    if adj:
        ch.append(f"[bg0]{','.join(adj)},format=yuv420p[bg0a]")
        bg_label = "[bg0a]"
    else:
        bg_label = "[bg0]"
    ta = max(0.0, min(0.9, float(body.get("bg_tint_amt", 0) or 0)))
    if ta > 0:
        ch.append(f"color=c={_c(body.get('bg_tint', '#F2B33D'))}@{ta:.2f}:s={w}x{h}:r={fr},format=rgba[tintc];"
                  f"{bg_label}[tintc]overlay=0:0:shortest=1:format=auto[bg0t]")
        bg_label = "[bg0t]"
    if moved:
        ch.append(_xf(v_sub, "[bsubT]", False))
        v_sub = "[bsubT]"
        ch.append(_xf(a_in, "[aT]", True))
        a_in = "[aT]"
    # alpha copies
    shadow = bool(body.get("shadow"))
    n_alpha = 1 + (1 if body.get("glow") else 0) + (1 if body.get("stroke") else 0) + (1 if shadow else 0)
    labels = "".join(f"[al{i}]" for i in range(n_alpha))
    # matte videos are limited-range (black = 16): stretch to 0…255 so "empty" is really transparent
    rng = ALPHA_RANGE
    # "किनारा": shrink / soften the matte edge (halo of the old background, hard pixel edges)
    edge = edge_filter(body.get("edge_shrink", 0), body.get("edge_feather", 0), min(w, h))
    if edge:
        rng += "," + edge
    ch.append(f"{a_in}format=gray,{rng},split={n_alpha}{labels}" if n_alpha > 1 else f"{a_in}format=gray,{rng}[al0]")
    ai = 1
    base = bg_label
    # --- text behind person goes on the background
    if ass_behind:
        sub = f"ass=filename='{ass_behind}':shaping=complex" + (f":fontsdir='{fonts_dir}'" if fonts_dir else "")
        ch.append(f"{base}{sub}[bgt]")
        base = "[bgt]"
    anim = body.get("anim", "none") or "none"
    T = float(body.get("anim_seconds", 0.9))
    # an animated person moves as one layer: shadow + glow + outline + body together
    layered = anim != "none"
    of = "rgb" if layered else "auto"
    if layered:
        ch.append(f"color=c=black@0.0:s={w}x{h}:r={fr},format=rgba[lay0]")
        cur = "[lay0]"
    else:
        cur = base
    # --- drop shadow under the person
    if shadow:
        so = max(0.0, min(1.0, float(body.get("shadow_opacity", 0.55))))
        sb = max(1, int(body.get("shadow_blur", 18)))
        off = int(float(body.get("shadow_offset", 0.012)) * w)
        ch.append(f"[al{ai}]boxblur={sb}:1,lutyuv=y='val*{so:.2f}'[shda];color=c=black:s={w}x{h}:r={fr},format=rgba[shdc];"
                  f"[shdc][shda]alphamerge[shd];{cur}[shd]overlay={off}:{off}:format={of}[bgsh]")
        cur = "[bgsh]"
        ai += 1
    # --- glow (blurred, coloured alpha)
    if body.get("glow"):
        gc = _c(body.get("glow_color", "#F2B33D")); gs = float(body.get("glow_size", 24))
        ch.append(f"[al{ai}]boxblur={gs:.0f}:1,lutyuv=y='min(255\\,val*{float(body.get('glow_strength', 1.6)):.2f})'[glowa]")
        ch.append(f"color=c={gc}:s={w}x{h}:r={fr},format=rgba[glowc];[glowc][glowa]alphamerge[glow]")
        ch.append(f"{cur}[glow]overlay=0:0:format={of}[bgg]")
        cur = "[bgg]"
        ai += 1
    # --- stroke (ring = dilate(alpha) − alpha)
    if body.get("stroke"):
        sc = _c(body.get("stroke_color", "#FFFFFF")); sw = max(1, int(body.get("stroke_width", 8)))
        ch.append(f"[al{ai}]split[sa1][sa2];[sa1]boxblur={sw}:1,lutyuv=y='if(gt(val\\,24)\\,255\\,0)'[dil];"
                  f"[dil][sa2]blend=all_mode=subtract[ring]")
        ch.append(f"color=c={sc}:s={w}x{h}:r={fr},format=rgba[strc];[strc][ring]alphamerge[stroke]")
        ch.append(f"{cur}[stroke]overlay=0:0:format={of}[bgs]")
        cur = "[bgs]"
        ai += 1
    # --- subject
    ch.append(f"{v_sub}format=rgba[vsub];[vsub][al0]alphamerge[subj0]")
    subj = "[subj0]"
    if body.get("afterimage"):
        ch.append(f"{subj}split[sa][sb];[sa]lagfun=decay={float(body.get('after_decay', 0.9)):.2f},colorchannelmixer=aa=0.6[trail];"
                  f"{cur}[trail]overlay=0:0:format={of}[bga]")
        cur = "[bga]"
        subj = "[sb]"
    clones = int(body.get("clones", 0) or 0)
    if clones:
        ch.append(f"{subj}split={clones + 1}" + "".join(f"[cl{i}]" for i in range(clones + 1)))
        for i in range(clones):
            off = int(w * 0.22 * (i + 1)) * (-1 if i % 2 else 1)
            ch.append(f"[cl{i + 1}]colorchannelmixer=aa=0.45[clo{i}];{cur}[clo{i}]overlay={off}:0:format={of}[bgc{i}]")
            cur = f"[bgc{i}]"
        subj = "[cl0]"
    if not layered:
        ch.append(f"{cur}{subj}overlay=0:0:format=auto{out_label}")
        return ch
    ch.append(f"{cur}{subj}overlay=0:0:format=rgb,format=rgba[layer]")
    lay = "[layer]"
    enable = ""
    x, y = "0", "0"
    if anim == "drop":
        y = f"'if(lt(t\\,{T})\\,-{h}*(1-pow(t/{T}\\,2))\\,0)'"
    elif anim == "rise":
        y = f"'if(lt(t\\,{T})\\,{h}*(1-pow(t/{T}\\,2))\\,0)'"
    elif anim == "slide":
        x = f"'if(lt(t\\,{T})\\,-{w}*(1-pow(t/{T}\\,2))\\,0)'"
    elif anim == "blink":
        P = float(body.get("blink_period", 0.4))
        enable = f":enable='lt(mod(t\\,{P})\\,{P * 0.55:.3f})'"
    elif anim == "pop":
        ch.append(f"{lay}scale=w='trunc(iw*if(lt(t\\,{T})\\,0.6+0.5*min(1\\,t/{T})\\,1.0)/2)*2':h=-2:eval=frame[layp]")
        lay = "[layp]"
        x, y = "'(W-w)/2'", "'(H-h)/2'"
    ch.append(f"{base}{lay}overlay=x={x}:y={y}:format=auto:eval=frame{enable}{out_label}")
    return ch


def _c(hex_color: str) -> str:
    return "0x" + str(hex_color or "#000000").lstrip("#")[:6]


# ---------------------------------------------------------------------------
# Main video transform: crop / rotate / mirror (before framing) and
# position & size inside the frame (after framing)

def transform_pre(t: dict | None, src_w: int, src_h: int) -> tuple[str, int, int]:
    t = t or {}
    f: list[str] = []
    w, h = src_w, src_h
    c = t.get("crop") or None
    if c and (float(c.get("w", 1)) < .999 or float(c.get("h", 1)) < .999):
        cw = max(16, int(w * float(c.get("w", 1)) / 2) * 2)
        ch = max(16, int(h * float(c.get("h", 1)) / 2) * 2)
        cx = int(max(0, min(w - cw, w * float(c.get("x", 0)))))
        cy = int(max(0, min(h - ch, h * float(c.get("y", 0)))))
        f.append(f"crop={cw}:{ch}:{cx}:{cy}")
        w, h = cw, ch
    rot = int(t.get("rotate", 0) or 0) % 360
    if rot == 90:
        f.append("transpose=1"); w, h = h, w
    elif rot == 180:
        f.append("hflip,vflip")
    elif rot == 270:
        f.append("transpose=2"); w, h = h, w
    if t.get("flip_h"):
        f.append("hflip")
    if t.get("flip_v"):
        f.append("vflip")
    ang = float(t.get("angle", 0) or 0)
    if abs(ang) > .05:
        a = math.radians(ang)
        # rotate and zoom just enough that no empty corners show
        k = abs(math.cos(a)) + abs(math.sin(a)) * max(w / h, h / w)
        f.append(f"rotate={a:.5f}:ow=iw:oh=ih:c=black,scale=iw*{k:.4f}:ih*{k:.4f},crop={w}:{h}")
    return ",".join(f), w, h


def transform_post(t: dict | None, w: int, h: int) -> str:
    t = t or {}
    s = float(t.get("scale", 1) or 1)
    dx, dy = float(t.get("x", 0) or 0), float(t.get("y", 0) or 0)
    if abs(s - 1) < 1e-3 and abs(dx) < 1e-3 and abs(dy) < 1e-3:
        return ""
    sw, sh = max(16, int(w * s / 2) * 2), max(16, int(h * s / 2) * 2)
    bg = t.get("bg", "blur")
    if bg == "blur":
        back = f"[tpa]gblur=sigma=30,eq=brightness=-0.08[tpbg]"
    else:
        col = "black" if bg in ("black", "", None) else "0x" + str(t.get("bg_color", "#000000")).lstrip("#")[:6]
        back = f"[tpa]drawbox=x=0:y=0:w=iw:h=ih:color={col}:t=fill[tpbg]"
    x = f"(W-w)/2+{dx * w:.1f}"
    y = f"(H-h)/2+{dy * h:.1f}"
    return f"split[tpa][tpb];{back};[tpb]scale={sw}:{sh}[tpfg];[tpbg][tpfg]overlay=x='{x}':y='{y}'"
