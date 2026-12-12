"""Lottie → video. Animated stickers, buttons, lower-thirds from Lottie JSON (our own starter pack in starter/lottie,
or any .json / .lottie the user uploads) rendered by lottie-web (MIT, bundled here) in headless Chromium into a
transparent VP9 webm — an overlay the editor can place over any video.

    load(path)                 → animation dict (.json, or the first animation inside a .lottie zip)
    texts(anim)                → the editable text layers [{"i", "name", "text"}]
    customize(anim, …)         → new texts / font (Hindi switches to a Devanagari font) / tint colour / speed
    render(anim, out, …)       → {"file", "poster", "w", "h", "duration", "frames"}
"""
from __future__ import annotations

import base64
import colorsys
import copy
import json
import re
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = HERE / "lottie.min.js"
DEVA = re.compile(r"[ऀ-ॿ]")


def starter_dir() -> Path:
    import os
    d = Path(os.getenv("STARTER_DIR") or Path(__file__).resolve().parents[3] / "starter") / "lottie"
    return d if d.exists() else Path("/app/starter/lottie")


def starter_index() -> list[dict]:
    p = starter_dir() / "index.json"
    return json.loads(p.read_text()) if p.exists() else []


def load(path: Path) -> dict:
    raw = path.read_bytes()
    if raw[:2] == b"PK":  # dotLottie: a zip with manifest.json + animations/*.json
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            anim = None
            if "manifest.json" in names:
                man = json.loads(z.read("manifest.json"))
                first = (man.get("animations") or [{}])[0].get("id")
                cand = f"animations/{first}.json"
                if first and cand in names:
                    anim = json.loads(z.read(cand))
            if anim is None:
                js = [n for n in names if n.startswith("animations/") and n.endswith(".json")]
                if not js:
                    raise ValueError(".lottie में animation नहीं मिला")
                anim = json.loads(z.read(js[0]))
            # images packed beside the animation → inline them as data URIs
            for a in anim.get("assets") or []:
                if a.get("p") and not str(a["p"]).startswith("data:") and a.get("e") != 1:
                    for cand in (f"images/{a['p']}", f"{a.get('u', '')}{a['p']}".lstrip("/")):
                        if cand in names:
                            mime = "image/png" if cand.endswith(".png") else "image/jpeg" if cand.endswith((".jpg", ".jpeg")) else "image/webp"
                            a.update(u="", p=f"data:{mime};base64,{base64.b64encode(z.read(cand)).decode()}", e=1)
                            break
    else:
        anim = json.loads(raw.decode("utf-8"))
    if not isinstance(anim, dict) or "layers" not in anim or not anim.get("w"):
        raise ValueError("यह Lottie animation नहीं है")
    return anim


def info(anim: dict) -> dict:
    fr = float(anim.get("fr") or 30)
    n = int(round(float(anim.get("op", 0)) - float(anim.get("ip", 0))))
    return {"w": int(anim["w"]), "h": int(anim["h"]), "fps": fr, "frames": max(1, n), "duration": round(max(1, n) / fr, 3)}


def _text_layers(layers: list) -> list[dict]:
    return [l for l in layers if l.get("ty") == 5]


def texts(anim: dict) -> list[dict]:
    out = []
    for i, l in enumerate(_text_layers(anim.get("layers") or [])):
        k = ((l.get("t") or {}).get("d") or {}).get("k") or []
        if k:
            out.append({"i": i, "name": l.get("nm") or f"TEXT {i + 1}", "text": str(k[0].get("s", {}).get("t", "")).replace("\r", "\n")})
    return out


def _hsv_tint(c: list, hue: float, sat: float) -> list:
    r, g, b = c[:3]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if s < 0.22:  # whites, greys, blacks keep their contrast role
        return c
    r2, g2, b2 = colorsys.hsv_to_rgb(hue, max(0.0, min(1.0, s * 0.35 + sat * 0.65)), v)
    return [round(r2, 4), round(g2, 4), round(b2, 4), *c[3:]]


def _walk_colours(node, fn):
    if isinstance(node, dict):
        if node.get("ty") in ("fl", "st") and isinstance(node.get("c"), dict):
            c = node["c"]
            if c.get("a") == 1:
                for kf in c.get("k") or []:
                    for key in ("s", "e"):
                        if isinstance(kf.get(key), list) and len(kf[key]) >= 3:
                            kf[key] = fn(kf[key])
            elif isinstance(c.get("k"), list) and len(c["k"]) >= 3:
                c["k"] = fn(c["k"])
        for v in node.values():
            _walk_colours(v, fn)
    elif isinstance(node, list):
        for v in node:
            _walk_colours(v, fn)


def customize(anim: dict, *, texts_in: dict | None = None, font: tuple[str, str] | None = None, tint: str | None = None,
              hindi_font: tuple[str, str] | None = None) -> dict:
    """texts_in: {index: text}; font: (family, file) for every text layer; hindi_font used when a text has Devanagari and
    no font was chosen; tint: '#rrggbb' re-colours the coloured shapes (whites / blacks stay)."""
    a = copy.deepcopy(anim)
    layers = a.get("layers") or []
    tls = _text_layers(layers)
    fonts = (a.setdefault("fonts", {}).setdefault("list", []))
    used: dict[str, str] = {}
    for i, l in enumerate(tls):
        doc = l["t"]["d"]["k"]
        new = (texts_in or {}).get(i, (texts_in or {}).get(str(i)))
        fam = font
        if fam is None and hindi_font and DEVA.search(str(new if new is not None else doc[0]["s"].get("t", ""))):
            fam = hindi_font
        for kf in doc:
            if new is not None:
                kf["s"]["t"] = str(new).replace("\n", "\r")[:200]
            if fam:
                name = "VD-" + re.sub(r"[^A-Za-z0-9]", "", fam[0])
                kf["s"]["f"] = name
                used[name] = fam[0]
    for name, family in used.items():
        if not any(f.get("fName") == name for f in fonts):
            fonts.append({"fName": name, "fFamily": family, "fStyle": "Regular", "ascent": 75})
    if tint and re.fullmatch(r"#[0-9a-fA-F]{6}", tint):
        r, g, b = (int(tint[i:i + 2], 16) / 255 for i in (1, 3, 5))
        h, s, _ = colorsys.rgb_to_hsv(r, g, b)
        _walk_colours(layers, lambda c: _hsv_tint(c, h, s))
        for a2 in a.get("assets") or []:
            _walk_colours(a2.get("layers") or [], lambda c: _hsv_tint(c, h, s))
    return a


def _font_faces(anim: dict, resolve) -> str:
    """@font-face rules for every font the text layers use (resolve(family) → .ttf path or None)."""
    css = []
    for f in ((anim.get("fonts") or {}).get("list") or []):
        fam = f.get("fFamily") or f.get("fName")
        p = resolve(fam)
        if p and Path(p).exists():
            b64 = base64.b64encode(Path(p).read_bytes()).decode()
            css.append(f"@font-face{{font-family:'{fam}';src:url(data:font/ttf;base64,{b64}) format('truetype');}}")
    return "\n".join(css)


PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>{css}
html,body{{margin:0;background:transparent;overflow:hidden}}#a{{width:{w}px;height:{h}px}}</style></head>
<body><div id="a"></div><script>{lib}</script><script>
window.__ready = false;
// fonts first: lottie measures every glyph of a text layer when it builds it
Promise.all({fams}.map((f) => document.fonts.load('40px "' + f + '"', 'अAa1'))).catch(() => {{}}).then(() => {{
  window.__anim = lottie.loadAnimation({{container: document.getElementById('a'), renderer: 'svg', loop: false, autoplay: false,
    animationData: {data}, rendererSettings: {{preserveAspectRatio: 'xMidYMid meet', progressiveLoad: false}}}});
  window.__anim.addEventListener('DOMLoaded', () => {{ window.__ready = true; }});
}});
</script></body></html>"""


def render(anim: dict, work: Path, *, size: int = 1080, loops: int = 1, speed: float = 1.0, font_resolver=None,
           on_progress=None) -> dict:
    """Render every frame (transparent PNG) at `size` px on the long side → VP9 webm with alpha (+ a poster PNG)."""
    from playwright.sync_api import sync_playwright
    from ..chars3d import _browser
    prog = on_progress or (lambda f, m: None)
    inf = info(anim)
    k = max(64, min(2160, int(size))) / max(inf["w"], inf["h"])
    w, h = int(round(inf["w"] * k / 2) * 2), int(round(inf["h"] * k / 2) * 2)
    fdir = work / "frames"
    fdir.mkdir(parents=True, exist_ok=True)
    for f in fdir.glob("*.png"):
        f.unlink()
    fams = sorted({f.get("fFamily") or f.get("fName") for f in ((anim.get("fonts") or {}).get("list") or [])} - {None})
    html = PAGE.format(css=_font_faces(anim, font_resolver or (lambda f: None)), w=w, h=h, lib=LIB.read_text(),
                       data=json.dumps(anim, ensure_ascii=False), fams=json.dumps(fams))
    ip = float(anim.get("ip", 0))
    n = inf["frames"]
    errors: list[str] = []
    with sync_playwright() as p:
        b = _browser(p)
        try:
            pg = b.new_page(viewport={"width": w, "height": h})
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.set_content(html, wait_until="load")
            pg.wait_for_function("window.__ready === true", timeout=60000)
            if errors:
                raise RuntimeError("Lottie: " + errors[0][:300])
            for i in range(n):
                pg.evaluate(f"window.__anim.goToAndStop({ip + i}, true)")
                pg.screenshot(path=str(fdir / f"{i + 1:05d}.png"), omit_background=True, clip={"x": 0, "y": 0, "width": w, "height": h})
                if i % 5 == 0 or i == n - 1:
                    prog(0.05 + 0.8 * (i + 1) / n, f"frame {i + 1}/{n}")
        finally:
            b.close()
    loops = max(1, min(20, int(loops)))
    fps = max(1.0, inf["fps"] * max(0.25, min(4.0, float(speed))))
    out = work / "lottie.webm"
    prog(0.88, "video बना रहे हैं")
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", str(loops - 1), "-framerate", f"{fps:g}", "-i", str(fdir / "%05d.png"),
                        "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "26", "-row-mt", "1", "-auto-alt-ref", "0",
                        "-deadline", "good", "-cpu-used", "3", str(out)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg: " + r.stderr[-300:])
    poster = work / "poster.png"
    from PIL import Image
    files = sorted(fdir.glob("*.png"))
    im = Image.open(files[min(len(files) - 1, int(len(files) * 0.6))]).convert("RGBA")
    im.thumbnail((480, 480))
    im.save(poster)
    return {"file": out, "poster": poster, "w": w, "h": h, "frames": n * loops, "duration": round(n * loops / fps, 3)}
