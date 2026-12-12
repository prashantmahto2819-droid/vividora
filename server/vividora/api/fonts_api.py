"""Font Studio backend: the bundled font pack, font files for the browser, and Hinglish → Hindi typing.

GET /fonts/catalog          → every bundled family (Hindi + English, OFL/Apache) + the workspace's uploaded fonts
GET /fonts/f/{file}         → the font file itself (public: CSS @font-face can't send a login header; all are free fonts)
GET /fonts/translit?text=   → "namaste dosto" → ["नमस्ते दोस्तों", …] (Google Input Tools, offline fallback)
GET /fonts/kalakar/styles   → the calligraphy styles (पूँछ, शिरोरेखा, मात्रा, बिंदी …) and their invisible marker characters
POST /fonts/kalakar         → {family | library_id} → builds that font's Kalakar (calligraphy) version in the background
GET /fonts/kalakar/{job}    → build progress
"""
from __future__ import annotations

import json
import re
import threading
import urllib.parse
import urllib.request
from functools import lru_cache
from pathlib import Path

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse
from starlette.routing import Route

from .. import db
from .deps import ApiError, ok, rate_limit, require, require_worker

FONTS_DIR = Path(__file__).resolve().parents[2] / "fonts"
_FILE_RE = re.compile(r"^[A-Za-z0-9._-]+\.(ttf|otf)$")
CATS = {"kalakar": "✒ कलाकार (swash वाले)", "clean": "Simple", "display": "Display / Bold", "elegant": "Elegant / Serif", "handwriting": "हाथ की लिखावट",
        "script": "Script", "calligraphy": "Calligraphy", "bold": "Heavy / Bold", "comic": "Comic", "cute": "Cute / गोल",
        "retro": "Retro", "tech": "Tech / Gaming", "army": "Stencil / Army", "horror": "Horror", "gothic": "Gothic"}


@lru_cache(maxsize=1)
def catalog() -> list[dict]:
    try:
        cat = json.loads((FONTS_DIR / "catalog.json").read_text())
    except (OSError, ValueError):
        cat = []
    return [c for c in cat if all((FONTS_DIR / f).exists() for f in c.get("files", {}).values())]


def gen_dir() -> Path:
    from ..config import settings
    return Path(settings.media_root) / "fonts_kalakar"


def gen_catalog() -> list[dict]:
    """Kalakar versions built on demand (any font the creator asked for)."""
    try:
        cat = json.loads((gen_dir() / "catalog.json").read_text())
    except (OSError, ValueError):
        return []
    return [c for c in cat if all((gen_dir() / f).exists() for f in c.get("files", {}).values())]


def font_path(name: str) -> Path | None:
    if not _FILE_RE.match(name or ""):
        return None
    for d in (FONTS_DIR, gen_dir()):
        if (d / name).is_file():
            return d / name
    return None


def families() -> list[str]:
    """Hindi families first (Kalakar ones on top), then English — the editor's font list."""
    base = [c["family"] for c in catalog()] or ["Noto Sans Devanagari", "Poppins", "Baloo 2", "Mukta", "Hind", "Lora"]
    return [c["family"] for c in gen_catalog()] + base


@require("viewer")
async def font_catalog(request: Request, user: dict):
    with db.tx() as c:
        rows = c.execute("SELECT id, name, meta FROM library WHERE workspace_id = ? AND kind = 'font' ORDER BY created_at DESC",
                         (user["workspace_id"],)).fetchall()
    own = []
    for r in rows:
        meta = json.loads(r["meta"] or "{}") if isinstance(r["meta"], str) else (r["meta"] or {})
        own.append({"family": meta.get("family") or r["name"], "script": "own", "cat": "own", "url": f"/api/library/{r['id']}/file", "id": r["id"]})
    # ?v= changes whenever a font file is rebuilt, so the long browser cache never keeps an old version
    fonts = [{**c, "urls": {k: f"/api/fonts/f/{v}?v={int(font_path(v).stat().st_mtime)}" for k, v in c["files"].items()}}
             for c in [*gen_catalog(), *catalog()] if all(font_path(v) for v in c["files"].values())]
    return ok({"fonts": fonts, "own": own, "cats": CATS})


async def font_file(request: Request):
    name = request.path_params["name"]
    p = font_path(name)
    if p is None:
        raise ApiError(404, "font नहीं मिला")
    return FileResponse(p, media_type="font/ttf" if name.endswith(".ttf") else "font/otf",
                        headers={"cache-control": "public, max-age=2592000, immutable", "access-control-allow-origin": "*"})


# ---------- Hinglish → Devanagari ----------
_tl_cache: dict[str, list[str]] = {}
_tl_lock = threading.Lock()

_V = [("aa", "ा", "आ"), ("ai", "ै", "ऐ"), ("au", "ौ", "औ"), ("ee", "ी", "ई"), ("ii", "ी", "ई"), ("oo", "ू", "ऊ"), ("uu", "ू", "ऊ"),
      ("ri", "ृ", "ऋ"), ("a", "", "अ"), ("i", "ि", "इ"), ("u", "ु", "उ"), ("e", "े", "ए"), ("o", "ो", "ओ")]
_C = [("ksh", "क्ष"), ("chh", "छ"), ("shh", "ष"), ("gya", "ज्ञ"), ("kh", "ख"), ("gh", "घ"), ("ch", "च"), ("jh", "झ"), ("th", "थ"), ("dh", "ध"),
      ("ph", "फ"), ("bh", "भ"), ("sh", "श"), ("ng", "ङ"), ("k", "क"), ("g", "ग"), ("c", "क"), ("j", "ज"), ("t", "त"), ("d", "द"), ("n", "न"),
      ("p", "प"), ("f", "फ़"), ("b", "ब"), ("m", "म"), ("y", "य"), ("r", "र"), ("l", "ल"), ("v", "व"), ("w", "व"), ("s", "स"), ("h", "ह"),
      ("z", "ज़"), ("q", "क़"), ("x", "क्स")]


def local_translit(word: str) -> str:
    """Rough offline phonetic scheme — only used when Google Input Tools can't be reached."""
    w, out, i, prev_cons = word.lower(), "", 0, False
    while i < len(w):
        for k, cons in _C:
            if w.startswith(k, i):
                if prev_cons:
                    out += "्"
                out += cons
                i += len(k)
                prev_cons = True
                break
        else:
            for k, matra, full in _V:
                if w.startswith(k, i):
                    if prev_cons:
                        out += matra
                    else:
                        out += full
                    i += len(k)
                    prev_cons = False
                    break
            else:
                if prev_cons and w[i] in "0123456789":
                    prev_cons = False
                out += w[i]
                i += 1
                prev_cons = False
    if out.endswith("न्") or out.endswith("म्"):
        out = out[:-2] + "ं"
    return out


def _google_word(word: str, lang: str) -> list[str]:
    key = f"{lang}:{word.lower()}"
    if key in _tl_cache:
        return _tl_cache[key]
    url = ("https://inputtools.google.com/request?" +
           urllib.parse.urlencode({"text": word, "itc": f"{lang}-t-i0-und", "num": 5, "cp": 0, "cs": 1, "ie": "utf-8", "oe": "utf-8"}))
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 Vividora"}), timeout=6) as r:
        data = json.loads(r.read())
    if not data or data[0] != "SUCCESS":
        raise ValueError("no suggestions")
    sug = [s for s in data[1][0][1]][:5]
    with _tl_lock:
        if len(_tl_cache) > 20000:
            _tl_cache.clear()
        _tl_cache[key] = sug
    return sug


def translit(text: str, lang: str = "hi", fetch=_google_word) -> dict:
    """→ {"text": best full sentence, "words": [{src, options}]}. Non-Latin pieces pass through untouched."""
    parts = re.split(r"([A-Za-z]+)", text)
    words, out, online = [], [], True
    for p in parts:
        if not re.fullmatch(r"[A-Za-z]+", p or ""):
            out.append(p)
            continue
        opts: list[str] = []
        if online:
            try:
                opts = fetch(p, lang)
            except Exception:  # noqa: BLE001 — offline, blocked, rate-limited
                online = False
        if not opts:
            opts = [local_translit(p)]
        words.append({"src": p, "options": opts})
        out.append(opts[0])
    return {"text": "".join(out), "words": words, "online": online}


@require("viewer")
async def font_translit(request: Request, user: dict):
    rate_limit(request, "translit", 240)
    text = str(request.query_params.get("text") or "")[:400]
    lang = request.query_params.get("lang") or "hi"
    if lang not in ("hi", "mr", "ne", "sa", "gu", "pa", "bn"):
        lang = "hi"
    if not text.strip():
        return ok({"text": "", "words": [], "online": True})
    if len(re.findall(r"[A-Za-z]+", text)) > 60:
        raise ApiError(422, "एक बार में 60 शब्द तक")
    return ok(await run_in_threadpool(translit, text, lang))


WRITE_KINDS = {"shayari": "a 2–4 line Hindi shayari (Urdu-Hindi poetic couplet style)", "quote": "a short motivational quote",
               "title": "a catchy short title / heading for a video or poster (2–5 words)", "name": "a stylish way to write a name with a short tagline",
               "caption": "a short Instagram caption", "wish": "a short wish / greeting (birthday, festival, anniversary)",
               "bhakti": "a short devotional line (bhakti)", "attitude": "a short attitude / status line"}


def write_texts(kind: str, topic: str, lang: str = "hi", n: int = 6) -> list[str]:
    from ..engine import llm
    if not llm.available():
        raise ApiError(409, "AI से लिखवाने के लिए Gemini / Claude key चाहिए — Settings → API & Keys")
    want = WRITE_KINDS.get(kind, WRITE_KINDS["shayari"])
    language = {"hi": "Hindi in Devanagari script", "en": "English", "hinglish": "Hinglish (Hindi in Latin letters)"}.get(lang, "Hindi in Devanagari script")
    r = llm.ask_json(f"Write {n} different ORIGINAL options of {want}" + (f" about: {topic[:200]}" if topic.strip() else "") +
                     f". Language: {language}. Each option must be short enough to look good as stylish text on an image "
                     "(max 4 lines, max 70 characters per line, use line breaks between lines). No hashtags, no emojis, nothing copied from famous songs. "
                     'Return JSON {"items": ["…", "…"]}', max_tokens=900, cache=False)
    items = (r or {}).get("items") if isinstance(r, dict) else None
    out = []
    for it in items or []:
        t = "\n".join(ln.strip() for ln in str(it).replace("\r", "").split("\n") if ln.strip())[:300]
        if t and t not in out:
            out.append(t)
    if not out:
        raise ApiError(502, "AI से text नहीं आया — दोबारा कोशिश करें")
    return out[:n]


@require("editor")
async def font_write(request: Request, user: dict):
    """POST {kind, topic, lang} → {"items": [6 short texts]} for the Font Studio."""
    rate_limit(request, "fontwrite", 30)
    d = json.loads(await request.body() or b"{}")
    items = await run_in_threadpool(write_texts, str(d.get("kind") or "shayari"), str(d.get("topic") or ""), str(d.get("lang") or "hi"))
    return ok({"items": items})


# ---------- Kalakar: any Devanagari font → its calligraphy version ----------
_kjobs: dict[str, dict] = {}
_klock = threading.Lock()


@require("viewer")
async def kalakar_styles(request: Request, user: dict):
    from ..engine import kalakar, swash
    return ok({"styles": {**kalakar.markers(), **swash.markers()}, "groups": {**kalakar.GROUPS, "latin": "English swash"}})


def _kslug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", s)[:60] or "Font"


def _kbuild(job: dict, sources: list[tuple[str, Path]], family: str, base: str, latin_only: bool = False):
    from ..engine import kalakar, swash
    d = gen_dir()
    d.mkdir(parents=True, exist_ok=True)
    files = {}
    try:
        for kind, src in sources:
            out = d / f"{_kslug(family)}-{'Bold' if kind == 'bold' else 'Regular'}.ttf"
            job["message"] = f"{'Bold' if kind == 'bold' else 'Regular'}: शुरू…"
            (swash.build if latin_only else kalakar.build)(src, family, out, progress=lambda m: job.update(message=m))
            files[kind] = out.name
        with _klock:
            cat = [c for c in gen_catalog() if c["family"] != family]
            cat.insert(0, {"family": family, "script": "en" if latin_only else "hi", "cat": "kalakar", "files": files, "license": "OFL-1.1",
                           "kalakar": True, "generated": True, "base": base, "latin": True, "swash": True})
            (d / "catalog.json").write_text(json.dumps(cat, ensure_ascii=False, indent=1))
        job.update(status="done", message="तैयार ✓", family=family)
    except Exception as e:  # noqa: BLE001 — shown to the creator
        job.update(status="error", error=str(e)[:300])


@require("editor")
async def kalakar_make(request: Request, user: dict):
    """POST {family} (a bundled Devanagari font) or {library_id} (an uploaded .ttf) → background build, returns {job}."""
    data = json.loads(await request.body() or b"{}")
    sources: list[tuple[str, Path]] = []
    if data.get("library_id"):
        item = db.get("library", str(data["library_id"]))
        if not item or item["workspace_id"] != user["workspace_id"] or item["kind"] != "font":
            raise ApiError(404, "font नहीं मिला")
        from .. import storage
        p = storage.abs_path(item["path"])
        if p.suffix.lower() != ".ttf":
            raise ApiError(422, "कलाकार version सिर्फ़ .ttf (TrueType) font से बनता है")
        base = (item.get("meta") or {}).get("family") or item["name"].rsplit(".", 1)[0]
        sources = [("regular", p)]
        try:
            from fontTools.ttLib import TTFont
            latin_only = 0x915 not in (TTFont(p, lazy=True).getBestCmap() or {})
        except Exception:  # noqa: BLE001
            raise ApiError(422, "यह font file पढ़ी नहीं जा सकी")
    else:
        fam = str(data.get("family") or "")
        c = next((x for x in catalog() if x["family"] == fam), None)
        if not c or c.get("kalakar"):
            raise ApiError(404, "यह font नहीं मिला (या पहले से कलाकार है)")
        if c.get("cat") == "kalakar":
            raise ApiError(422, "यह पहले से कलाकार font है")
        base = fam
        sources = [(k, FONTS_DIR / v) for k, v in c["files"].items()]
        latin_only = c.get("script") != "hi"   # English fonts get the English swash version
        if any(not str(v).lower().endswith(".ttf") for _, v in sources):
            raise ApiError(422, "swash version सिर्फ़ .ttf (TrueType) font से बनता है")
    family = f"{base} {'Swash' if latin_only else 'Kalakar'}"[:60]
    if any(c["family"] == family for c in gen_catalog()) and not data.get("rebuild"):
        return ok({"status": "done", "family": family})
    jid = db.new_id()
    job = {"id": jid, "status": "running", "message": "शुरू…", "family": family, "user": user["id"]}
    _kjobs[jid] = job
    threading.Thread(target=_kbuild, args=(job, sources, family, base, latin_only), daemon=True).start()
    return ok({"job": jid, "status": "running", "family": family}, 202)


@require("viewer")
async def kalakar_job(request: Request, user: dict):
    job = _kjobs.get(request.path_params["job"])
    if not job:
        raise ApiError(404, "job नहीं मिला")
    return ok({k: v for k, v in job.items() if k != "user"})


@require_worker
async def worker_kalakar_files(request: Request):
    """The worker container has no /media: it copies the on-demand Kalakar fonts it needs (libass, Blender)."""
    d = gen_dir()
    return ok({"files": [{"name": f.name, "size": f.stat().st_size} for f in sorted(d.glob("*.ttf"))] if d.is_dir() else [],
               "catalog": gen_catalog()})


routes = [
    Route("/worker/fonts/kalakar", worker_kalakar_files),
    Route("/fonts/catalog", font_catalog),
    Route("/fonts/f/{name}", font_file),
    Route("/fonts/translit", font_translit),
    Route("/fonts/write", font_write, methods=["POST"]),
    Route("/fonts/kalakar/styles", kalakar_styles),
    Route("/fonts/kalakar", kalakar_make, methods=["POST"]),
    Route("/fonts/kalakar/{job}", kalakar_job),
]
