"""AI music from a description — copyright-free, made new for you.

Engines (pick per request, or AI_MUSIC_ENGINE):
- "ace"      — ACE-Step 1.5 on fal.ai (fal-ai/ace-step-1.5, MIT-licensed open model): instrumental OR a full song with
               lyrics and vocals in many languages, 10–240 s. ~$0.036 per minute (PRICE_AI_SONG_MIN).
- "ace_self" — the same ACE-Step 1.5 on your own GPU machine: run its api_server and set ACESTEP_URL
               (+ ACESTEP_API_KEY if you set one). Free per song.
- "cassette" — cassetteai/music-generator on fal.ai: instrumental only, quick, $0.02 per minute (PRICE_AI_MUSIC_MIN).
               Another fal model with the same {prompt, duration} inputs can be named in FAL_MUSIC_MODEL.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import cloudasr, meter

MOODS = {
    "calm": ("शांत / soft", "calm soft ambient background music, warm pads, gentle piano, slow tempo 70 BPM"),
    "motivational": ("Motivational / जोश", "uplifting motivational cinematic background music, building strings, steady drums, hopeful, 110 BPM"),
    "corporate": ("Corporate / साफ़-सुथरा", "clean modern corporate background music, light guitar plucks, soft claps, positive, 105 BPM"),
    "lofi": ("Lo-fi / chill", "chill lo-fi hip-hop beat, mellow electric piano, vinyl crackle, relaxed drums, 85 BPM"),
    "emotional": ("भावुक / emotional", "emotional cinematic piano and strings, slow, touching, 65 BPM"),
    "energetic": ("तेज़ / energetic", "energetic upbeat electronic pop background music, punchy drums, bright synths, 125 BPM"),
    "suspense": ("Suspense / रहस्य", "dark suspenseful underscore, low drones, ticking percussion, tension, 90 BPM"),
    "indian": ("भारतीय / Indian", "Indian fusion background music, sitar and bansuri flute melody, tabla groove, modern soft beat, 95 BPM"),
    "devotional": ("भक्ति / peaceful", "peaceful Indian devotional instrumental, bansuri flute, tanpura drone, soft bells, slow"),
    "podcast": ("Podcast के नीचे", "very subtle minimal background bed for a talking podcast, soft warm pads, no melody on top, unobtrusive, 80 BPM"),
}


GENRES = {
    "bollywood": "Bollywood film song, romantic, strings, dholak, catchy hook",
    "punjabi": "Punjabi bhangra pop, dhol, tumbi, energetic",
    "sufi": "Sufi qawwali style, harmonium, tabla, hand claps, soulful",
    "rap": "Desi hip-hop rap, heavy 808 bass, trap hi-hats",
    "edm": "EDM festival drop, big synth lead, four-on-the-floor kick",
    "acoustic": "acoustic guitar ballad, warm, intimate",
    "phonk": "drift phonk, cowbell melody, distorted 808, aggressive",
    "devotional": "Indian devotional bhajan, harmonium, manjira, tanpura, peaceful",
}
LANGS = {"hi": "हिंदी", "en": "English", "pa": "Punjabi", "bn": "Bengali", "ta": "Tamil", "te": "Telugu", "mr": "Marathi", "ur": "Urdu"}
ENGINES = ("ace", "ace_self", "cassette")


def ready(engine: str | None = None) -> bool:
    e = engine or default_engine()
    if e == "ace_self":
        return bool(os.getenv("ACESTEP_URL"))
    return bool(os.getenv("FAL_KEY"))


def default_engine() -> str:
    e = (os.getenv("AI_MUSIC_ENGINE") or "auto").lower()
    if e in ENGINES:
        return e
    return "ace_self" if os.getenv("ACESTEP_URL") else "ace"


def engines() -> list[dict]:
    return [{"id": "ace", "label": "ACE-Step 1.5 — music या गाना (fal.ai)", "ready": bool(os.getenv("FAL_KEY")), "songs": True,
             "usd_min": round(meter.price("ai_song"), 4)},
            {"id": "ace_self", "label": "ACE-Step 1.5 — अपना GPU server (free)", "ready": bool(os.getenv("ACESTEP_URL")), "songs": True, "usd_min": 0},
            {"id": "cassette", "label": "Cassette — सिर्फ़ instrumental, तेज़ (fal.ai)", "ready": bool(os.getenv("FAL_KEY")), "songs": False,
             "usd_min": round(meter.price("ai_music"), 4)}]


def model() -> str:
    return (os.getenv("FAL_MUSIC_MODEL") or "cassetteai/music-generator").strip("/")


def clean_lyrics(text: str | None) -> str:
    """Lyrics as typed: keep [Verse] / [Chorus] tags and line breaks, drop control characters, cap the length."""
    lines = [" ".join(ln.split()) for ln in str(text or "").replace("\r", "").split("\n")]
    out = "\n".join(ln for ln in lines if ln or True).strip()
    return "".join(ch for ch in out if ch == "\n" or ch >= " ")[:3000]


def write_lyrics(topic: str, language: str = "hi", seconds: float = 60) -> str:
    """Original lyrics for a topic (LLM). Short songs get one verse + chorus."""
    from . import llm
    if not llm.available():
        raise ValueError("lyrics लिखने के लिए AI (Gemini/Claude key) नहीं है — lyrics खुद लिखें")
    lang = LANGS.get(language, "Hindi")
    parts = "[Verse 1], [Chorus]" if seconds <= 75 else "[Verse 1], [Chorus], [Verse 2], [Chorus], [Bridge], [Chorus]"
    r = llm.ask_json(f"Write ORIGINAL song lyrics (not copied from any existing song) about: {topic[:300]}\n"
                     f"Language: {lang} (write it in its own script, e.g. Devanagari for Hindi). Sections in this order: {parts}. "
                     f"4 short singable lines per section, simple rhymes, a catchy repeatable chorus. "
                     'Return JSON {"lyrics": "<the lyrics with the section tags on their own lines>"}', max_tokens=1200, cache=False)
    ly = clean_lyrics((r or {}).get("lyrics") if isinstance(r, dict) else "")
    if not ly:
        raise RuntimeError("AI से lyrics नहीं बनीं — दोबारा कोशिश करें या खुद लिखें")
    return ly


def build_prompt(mood: str | None, text: str | None, *, genre: str | None = None, vocals: bool = False, language: str = "") -> str:
    base = MOODS.get(mood or "", ("", ""))[1]
    text = " ".join(str(text or "").split())[:300]
    p = ", ".join(x for x in (text, GENRES.get(genre or "", ""), base) if x) or MOODS["calm"][1]
    if vocals:
        lang = {"hi": "Hindi", "pa": "Punjabi", "bn": "Bengali", "ta": "Tamil", "te": "Telugu", "mr": "Marathi", "ur": "Urdu", "en": "English"}.get(language, "")
        return p + (f". Sung in {lang}, clear lead vocals." if lang else ". Clear lead vocals.")
    return p + ". Instrumental only, no vocals, no singing."


def estimate_usd(seconds: float, engine: str | None = None) -> float:
    e = engine or default_engine()
    if e == "ace_self":
        return 0.0
    return round(meter.price("ai_song" if e == "ace" else "ai_music") * max(10.0, float(seconds)) / 60.0, 4)


def _download(url: str, raw: Path, headers: dict | None = None) -> None:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Vividora/1.0", **(headers or {})}), timeout=300) as r:
        raw.write_bytes(r.read())


def _find_audio_ref(obj):
    """The first '/v1/audio?path=' link (or any audio url) anywhere in an ACE-Step server answer."""
    if isinstance(obj, str):
        if obj.strip().startswith(("[", "{")):
            try:
                return _find_audio_ref(json.loads(obj))
            except ValueError:
                return None
        if "/v1/audio" in obj or obj.lower().split("?")[0].endswith((".mp3", ".wav", ".flac")):
            return obj
        return None
    if isinstance(obj, dict):
        for k in ("file", "audio_url", "url", "audio", "result", "data", "audios"):
            if k in obj:
                r = _find_audio_ref(obj[k])
                if r:
                    return r
        return None
    if isinstance(obj, list):
        for x in obj:
            r = _find_audio_ref(x)
            if r:
                return r
    return None


def _status_of(resp) -> int | None:
    items = resp.get("data") if isinstance(resp, dict) else resp
    if isinstance(items, dict):
        items = [items]
    for it in items or []:
        if isinstance(it, dict) and "status" in it:
            try:
                return int(it["status"])
            except (TypeError, ValueError):
                return None
    return None


def _ace_self(body: dict, raw: Path, *, http=None, poll_s: float = 3.0, max_wait: float = 1200) -> None:
    """ACE-Step 1.5 api_server: POST /release_task → poll POST /query_result → GET /v1/audio?path=…"""
    base = os.environ["ACESTEP_URL"].rstrip("/")
    key = os.getenv("ACESTEP_API_KEY")
    hdr = {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}

    def call(path: str, data: dict) -> dict:
        if http:
            return http(path, data)
        req = urllib.request.Request(base + path, data=json.dumps(data).encode(), headers=hdr, method="POST")
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b"{}")

    job = call("/release_task", {**body, "audio_format": "mp3"})
    tid = (job.get("data") or {}).get("task_id") if isinstance(job.get("data"), dict) else job.get("task_id")
    if not tid:
        raise RuntimeError("ACE-Step server ने task नहीं लिया: " + json.dumps(job)[:200])
    t0 = time.time()
    while True:
        res = call("/query_result", {"task_id_list": [tid]})
        st = _status_of(res)
        if st == 1:
            ref = _find_audio_ref(res)
            if not ref:
                raise RuntimeError("ACE-Step server ने audio का पता नहीं दिया")
            url = ref if ref.startswith("http") else base + (ref if ref.startswith("/") else "/v1/audio?path=" + urllib.parse.quote(ref))
            if http:
                raw.write_bytes(http("GET " + url, {}) or b"")
            else:
                _download(url, raw, {k: v for k, v in hdr.items() if k == "Authorization"})
            return
        if st == 2:
            raise RuntimeError("ACE-Step server पर गाना नहीं बना: " + json.dumps(res)[:200])
        if time.time() - t0 > max_wait:
            raise TimeoutError("ACE-Step server बहुत देर से जवाब नहीं दे रहा")
        time.sleep(poll_s)


def ace_body(prompt: str, seconds: float, lyrics: str = "", language: str = "", bpm=None) -> dict:
    b = {"prompt": prompt[:500], "lyrics": clean_lyrics(lyrics) or "[Instrumental]", "duration": float(seconds), "thinking": True}
    if lyrics and language in LANGS:
        b["vocal_language"] = language
    try:
        if bpm and 30 <= int(bpm) <= 300:
            b["bpm"] = int(bpm)
    except (TypeError, ValueError):
        pass
    return b


def generate(prompt: str, seconds: float, out: Path, *, engine: str | None = None, lyrics: str = "", language: str = "",
             bpm=None, fal=None, http=None) -> Path:
    """→ an MP3 at `out`. Raises meter.SpendCap when the month's limit is used up.
    `lyrics` empty = instrumental. `fal` / `http` are stand-ins for tests."""
    e = engine if engine in ENGINES else default_engine()
    if not ready(e):
        raise ValueError("ACE-Step server का पता नहीं है — ACESTEP_URL डालें" if e == "ace_self"
                         else "fal.ai की key नहीं है — Settings → API & Keys में FAL_KEY डालें")
    secs = int(max(10, min(240 if e != "cassette" else 180, round(float(seconds)))))
    raw = out.with_suffix(".bin")
    if e == "ace_self":
        _ace_self({**ace_body(prompt, secs, lyrics, language, bpm), "audio_duration": secs}, raw, http=http)
    else:
        key = "ai_song" if e == "ace" else "ai_music"
        meter.check(key)
        run = fal or cloudasr.fal_run
        if e == "ace":
            res = run("fal-ai/ace-step-1.5", ace_body(prompt, secs, lyrics, language, bpm), max_wait=1200)
        else:
            res = run(model(), {"prompt": prompt[:600], "duration": secs}, max_wait=900)
        f = res.get("audio_file") or res.get("audio") or ((res.get("audios") or [{}])[0] or {}).get("audio") or {}
        url = f.get("url") if isinstance(f, dict) else None
        if not url:
            raise RuntimeError("fal.ai ने music नहीं लौटाया: " + str(res)[:160])
        meter.add(key, prompt[:60], secs / 60.0)
        if url.startswith("data:") or http:
            import base64
            raw.write_bytes(base64.b64decode(url.split(",", 1)[1]) if url.startswith("data:") else (http("GET " + url, {}) or b""))
        else:
            _download(url, raw)
    try:
        p = subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-i", str(raw), "-vn", "-ac", "2", "-ar", "44100",
                            "-c:a", "libmp3lame", "-b:a", "192k", str(out)], capture_output=True, text=True)
        if p.returncode != 0 or not out.exists():
            raise RuntimeError("music फ़ाइल नहीं खुली: " + (p.stderr or "")[-200:])
    finally:
        raw.unlink(missing_ok=True)
    return out
