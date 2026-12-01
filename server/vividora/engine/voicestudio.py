"""VoiceStudio (OmniVoice) proxy — 41 TTS models, 646 languages, running on localhost:3900.

This module proxies TTS requests to the self-hosted VoiceStudio API.  It plugs into
Vividora's existing TTS pipeline as another backend alongside Parler / Kokoro / ElevenLabs.

VoiceStudio API endpoints (localhost:3900):
  GET  /api/health            → {"status":"ok","device":"cpu","version":"0.5.7"}
  GET  /api/models            → list of loaded TTS models
  GET  /api/voices?model=...  → voices for a model
  POST /api/tts               → synthesise (returns audio file)
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from pathlib import Path

from ..config import settings

log = logging.getLogger("vividora.voicestudio")

_TIMEOUT = 600  # seconds — one line on a CPU-only server can take minutes (120 was too short: "timed out")
BUSY_WAIT = 240.0  # seconds to keep retrying while VoiceStudio answers 429 (busy with an earlier line)


def _url(path: str) -> str:
    return f"{settings.voicestudio_url.rstrip('/')}{path}"


def _get(path: str, timeout: int = 10):
    with urllib.request.urlopen(_url(path), timeout=timeout) as r:
        return json.loads(r.read())


def health() -> dict:
    """Check if VoiceStudio is reachable and its models are loaded."""
    try:
        h = _get("/health", 5)
    except urllib.error.HTTPError as e:  # 503 while the ML runtime is still loading
        try:
            d = json.loads(e.read())
        except Exception:  # noqa: BLE001
            d = {}
        return {"status": "error", "error": str(d.get("detail") or f"HTTP {e.code}")[:200]}
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "error": str(e)}
    return h if isinstance(h, dict) and h.get("status") else {"status": "ok", **(h if isinstance(h, dict) else {})}


TTS_ENGINES = {"omnivoice", "cosyvoice", "kittentts", "mlx-audio", "voxcpm2", "moss-tts-nano", "gpt-sovits", "sherpa-onnx", "indextts2"}


# Which languages a model can speak (None = many: let it try). A model asked for a language it does not know either fails
# after a long wait or reads nonsense — the Voice Studio page and the API refuse such a pair at once.
MODEL_LANGS: dict[str, set[str] | None] = {
    "omnivoice": None, "sherpa-onnx": None,
    "kittentts": {"en"}, "indextts2": {"en", "zh"}, "voxcpm2": {"en", "zh"}, "moss-tts-nano": {"en", "zh"},
    "cosyvoice": {"en", "zh", "ja", "ko"}, "gpt-sovits": {"en", "zh", "ja", "ko"}, "mlx-audio": {"en"},
}


def speaks(model: str | None, lang: str) -> bool:
    langs = MODEL_LANGS.get(model or "omnivoice")
    return langs is None or (lang or "hi")[:2].lower() in langs


def lang_hint(model: str, lang: str) -> str:
    langs = sorted(MODEL_LANGS.get(model) or [])
    return (f"“{model}” यह भाषा ({lang}) नहीं बोलता — यह सिर्फ़ {', '.join(langs)} के लिए है। "
            "हिंदी और दूसरी भारतीय भाषाओं के लिए Model में “omnivoice” (या Default) चुनें।")


def models() -> list[dict]:
    """TTS models (OpenAI-style /v1/models)."""
    try:
        data = _get("/v1/models")
        items = data.get("data", data) if isinstance(data, dict) else data
        ids = [(m.get("id") if isinstance(m, dict) else m) for m in items]
        ids = [i for i in ids if i in TTS_ENGINES]  # /v1/models also lists speech-to-text models (whisperx…) that cannot speak
        ids.sort(key=lambda i: (i != "omnivoice", i))
        return [{"id": i, "name": i, "langs": sorted(MODEL_LANGS[i]) if MODEL_LANGS.get(i) else None} for i in ids]
    except Exception as e:  # noqa: BLE001
        log.warning("VoiceStudio models list failed: %s", e)
        return []


def voices(model: str | None = None) -> list[dict]:
    """Voice profiles (OpenAI-style /v1/audio/voices)."""
    try:
        data = _get("/v1/audio/voices")
        items = data.get("voices", data.get("data", data)) if isinstance(data, dict) else data
        out = []
        for v in items:
            if isinstance(v, dict):
                vid = v.get("id") or v.get("name")
                out.append({"id": vid, "name": v.get("name") or vid})
            else:
                out.append({"id": v, "name": v})
        return out
    except Exception as e:  # noqa: BLE001
        log.warning("VoiceStudio voices list failed: %s", e)
        return []


def synthesise(text: str, model: str | None = None, voice: str | None = None,
               language: str = "hi", speed: float = 1.0, out: Path | None = None) -> Path:
    """Text → WAV via VoiceStudio's OpenAI-compatible POST /v1/audio/speech."""
    if out is None:
        raise ValueError("out path is required")
    payload: dict = {"model": model or "omnivoice", "input": text, "voice": voice or "default",
                     "response_format": "wav"}
    if speed and abs(speed - 1.0) > 0.01:
        payload["speed"] = round(max(0.25, min(4.0, speed)), 2)

    def _post(pl: dict) -> bytes:
        req = urllib.request.Request(_url("/v1/audio/speech"), data=json.dumps(pl).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:
            return r.read()

    import re
    import time

    def _once() -> bytes:
        try:
            return _post({**payload, "language": language})
        except urllib.error.HTTPError as e:
            if e.code not in (400, 422):  # this build rejects the extra "language" field
                raise
            return _post(payload)

    try:
        waited, audio = 0.0, b""
        while True:
            try:
                audio = _once()
                break
            except urllib.error.HTTPError as e:
                # 429 = VoiceStudio is still busy with an earlier line (it runs one at a time on the CPU). It says nothing was
                # started and when to come back — wait and send the same request again instead of failing.
                if e.code != 429 or waited >= BUSY_WAIT:
                    raise
                body_ = e.read().decode(errors="replace")
                m = re.search(r"retry[^0-9]{0,40}(\d+(?:\.\d+)?)\s*s", body_, re.I)
                try:
                    pause = float(e.headers.get("Retry-After") or (m.group(1) if m else 10))
                except (TypeError, ValueError):
                    pause = 10.0
                pause = max(3.0, min(30.0, pause + 1))
                log.info("VoiceStudio busy — retrying in %.0fs (waited %.0fs)", pause, waited)
                time.sleep(pause)
                waited += pause
    except urllib.error.HTTPError as e:
        err = e.read().decode(errors="replace")[:500]
        if e.code == 429:
            raise RuntimeError(f"VoiceStudio अभी पिछली आवाज़ बनाने में व्यस्त है ({int(BUSY_WAIT // 60)} मिनट इंतज़ार के बाद भी खाली नहीं हुआ) — 1–2 मिनट बाद दोबारा "
                               "कोशिश करें। बार-बार हो तो server पर VoiceStudio को restart करें (अटकी हुई पुरानी request हट जाएगी)।") from e
        raise RuntimeError(f"VoiceStudio TTS error ({e.code}): {err}") from e
    except TimeoutError as e:
        raise RuntimeError(f"VoiceStudio ने {_TIMEOUT // 60} मिनट में भी आवाज़ नहीं लौटाई — वह CPU पर अटका या बहुत धीमा है। server पर VoiceStudio को restart करें "
                           "या ऊपर “आवाज़ कहाँ से बने” में दूसरी (fal.ai) आवाज़ चुनें।") from e
    except urllib.error.URLError as e:
        if isinstance(e.reason, TimeoutError):
            raise RuntimeError(f"VoiceStudio ने {_TIMEOUT // 60} मिनट में भी आवाज़ नहीं लौटाई — वह CPU पर अटका या बहुत धीमा है। server पर VoiceStudio को restart करें "
                               "या ऊपर “आवाज़ कहाँ से बने” में दूसरी (fal.ai) आवाज़ चुनें।") from e
        raise RuntimeError(f"VoiceStudio unreachable: {e.reason}") from e
    if not audio:
        raise RuntimeError("VoiceStudio returned empty audio")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(audio)
    return out


def is_available() -> bool:
    """Quick check: is the VoiceStudio service running?"""
    h = health()
    return h.get("status") == "ok"
