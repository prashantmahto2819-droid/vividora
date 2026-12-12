"""AI voice-over / dubbing: text → speech → one timed voice track.

Self-contained on purpose (standard library + the ffmpeg binary; the TTS
packages are imported lazily), so install.ps1 can copy this file to the
Windows GPU worker as lib/vividora_tts.py.

Models (commercial-safe licences only):
  * Hindi + Indian English — ai4bharat/indic-parler-tts (Apache-2.0) via the
    `parler_tts` package + transformers. The voice is chosen by a text
    description ("Rohit speaks with a deep, confident…").
  * English (lighter) — Kokoro-82M (Apache-2.0) via the `kokoro` package.
No MusicGen, Piper hi voices, Coqui XTTS (non-commercial) or AGPL code.

Backends are pluggable: `VIVIDORA_TTS=fake` swaps every engine for a tone
generator of realistic length (tests, machines without a model).

The job payload (built by engine/dub.py on the server) already carries the
text of every segment and, for re-voice / dub, the output-timeline slot it must
fit in. This module synthesises each piece, fits it into its slot with ffmpeg
atempo (0.85–1.25×; longer → runs into the following silence and pushes the
next line; shorter → padded), joins everything into one track and
loudness-normalises it.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import wave
from pathlib import Path
from typing import Callable

ProgressFn = Callable[[float, str], None]

SR = 48000          # the assembled track
RATE_MIN, RATE_MAX = 0.85, 1.25
LOUDNESS = -16      # LUFS of the finished voice track (render normalises the mix again)

PARLER_MODEL = os.getenv("PARLER_MODEL", "ai4bharat/indic-parler-tts")
_CLEAR = "The recording is of very high quality, with very clear audio and no background noise."

# One table → the presets API → the editor's voice list.
VOICE_PRESETS: list[dict] = [
    {"id": "hi_rohit_deep", "label": "रोहित — गहरी, भरोसेमंद (पुरुष)", "lang": "hi", "gender": "m", "engine": "parler",
     "description": f"Rohit speaks with a deep, confident, warm tone at a moderate pace. {_CLEAR}"},
    {"id": "hi_rohit_energetic", "label": "रोहित — जोशीला motivational (पुरुष)", "lang": "hi", "gender": "m", "engine": "parler",
     "description": f"Rohit speaks with an energetic, powerful and highly expressive tone at a slightly fast pace, with rising intensity. {_CLEAR}"},
    {"id": "hi_aman_story", "label": "अमन — कहानी सुनाने वाला (पुरुष)", "lang": "hi", "gender": "m", "engine": "parler",
     "description": f"Aman speaks in a warm, expressive storytelling voice at a moderate pace with natural pauses and a slightly low pitch. {_CLEAR}"},
    {"id": "hi_divya_soft", "label": "दिव्या — नरम, शांत (महिला)", "lang": "hi", "gender": "f", "engine": "parler",
     "description": f"Divya speaks in a soft, calm and soothing voice at a slightly slow pace. {_CLEAR}"},
    {"id": "hi_divya_energetic", "label": "दिव्या — जोशीली (महिला)", "lang": "hi", "gender": "f", "engine": "parler",
     "description": f"Divya speaks with a bright, energetic and expressive tone at a moderate pace. {_CLEAR}"},
    {"id": "hi_rani_news", "label": "रानी — न्यूज़ एंकर (महिला)", "lang": "hi", "gender": "f", "engine": "parler",
     "description": f"Rani speaks in a clear, crisp, formal news-anchor style at a moderate pace with a neutral tone. {_CLEAR}"},
    {"id": "en_thoma_deep", "label": "Thoma — deep Indian English (पुरुष)", "lang": "en", "gender": "m", "engine": "parler",
     "description": f"Thoma speaks with a deep, confident and warm tone at a moderate pace. {_CLEAR}"},
    {"id": "en_mary_warm", "label": "Mary — warm Indian English (महिला)", "lang": "en", "gender": "f", "engine": "parler",
     "description": f"Mary speaks in a warm, friendly and expressive voice at a moderate pace. {_CLEAR}"},
    {"id": "en_kokoro_michael", "label": "Michael — American English, हल्का model (पुरुष)", "lang": "en", "gender": "m", "engine": "kokoro",
     "kokoro_voice": "am_michael", "kokoro_lang": "a"},
    {"id": "en_kokoro_heart", "label": "Heart — American English, हल्का model (महिला)", "lang": "en", "gender": "f", "engine": "kokoro",
     "kokoro_voice": "af_heart", "kokoro_lang": "a"},
    # Kokoro Hindi (Apache-2.0, commercial-safe, CPU-friendly) — lang code "h"; quality varies, listen before publishing
    {"id": "hi_kokoro_alpha", "label": "Alpha — Hindi, हल्का model, commercial-safe (महिला)", "lang": "hi", "gender": "f", "engine": "kokoro",
     "kokoro_voice": "hf_alpha", "kokoro_lang": "h"},
    {"id": "hi_kokoro_omega", "label": "Omega — Hindi, हल्का model, commercial-safe (पुरुष)", "lang": "hi", "gender": "m", "engine": "kokoro",
     "kokoro_voice": "hm_omega", "kokoro_lang": "h"},
    # ---- fal.ai voices (FAL_KEY; the GPU there is paid only for the seconds a line takes) ----
    {"id": "fal_cb_hindi", "label": "Chatterbox हिन्दी — भावपूर्ण, cloud GPU (fal.ai)", "lang": "hi", "gender": "f", "engine": "fal", "cloud": True,
     "fal_model": "fal-ai/chatterbox/text-to-speech/multilingual", "fal_voice": "hindi"},
    {"id": "fal_cb_hindi_drama", "label": "Chatterbox हिन्दी — ज़ोरदार / नाटकीय (fal.ai)", "lang": "hi", "gender": "f", "engine": "fal", "cloud": True,
     "fal_model": "fal-ai/chatterbox/text-to-speech/multilingual", "fal_voice": "hindi", "fal_exaggeration": 0.85},
    {"id": "fal_cb_english", "label": "Chatterbox English — expressive (fal.ai)", "lang": "en", "gender": "f", "engine": "fal", "cloud": True,
     "fal_model": "fal-ai/chatterbox/text-to-speech/multilingual", "fal_voice": "english"},
    {"id": "fal_cb_myvoice", "label": "🎙 मेरी अपनी आवाज़ — Library के नमूने से (fal.ai, beta)", "lang": "hi", "gender": "m", "engine": "fal", "cloud": True,
     "fal_model": "fal-ai/chatterbox/text-to-speech/multilingual", "fal_clone": True},
    {"id": "fal_kokoro_beta", "label": "Beta — Hindi, तेज़ और सस्ती (महिला, fal.ai)", "lang": "hi", "gender": "f", "engine": "fal", "cloud": True,
     "fal_model": "fal-ai/kokoro/hindi", "fal_voice": "hf_beta"},
    {"id": "fal_kokoro_psi", "label": "Psi — Hindi, तेज़ और सस्ती (पुरुष, fal.ai)", "lang": "hi", "gender": "m", "engine": "fal", "cloud": True,
     "fal_model": "fal-ai/kokoro/hindi", "fal_voice": "hm_psi"},
    {"id": "fal_kokoro_omega", "label": "Omega — Hindi, तेज़ और सस्ती (पुरुष, fal.ai)", "lang": "hi", "gender": "m", "engine": "fal", "cloud": True,
     "fal_model": "fal-ai/kokoro/hindi", "fal_voice": "hm_omega"},
    # ---- RunPod public endpoints (RUNPOD_API_KEY; paid per result, nothing to set up) ----
    {"id": "rp_mm_wise", "label": "MiniMax HD — समझदार, साफ़ (महिला, RunPod)", "lang": "hi", "gender": "f", "engine": "runpod", "cloud": True,
     "rp_model": "minimax-speech-02-hd", "rp_voice": "Wise_Woman"},
    {"id": "rp_mm_deep", "label": "MiniMax HD — गहरी आवाज़ (पुरुष, RunPod)", "lang": "hi", "gender": "m", "engine": "runpod", "cloud": True,
     "rp_model": "minimax-speech-02-hd", "rp_voice": "Deep_Voice_Man"},
    {"id": "rp_mm_calm", "label": "MiniMax HD — शांत (महिला, RunPod)", "lang": "hi", "gender": "f", "engine": "runpod", "cloud": True,
     "rp_model": "minimax-speech-02-hd", "rp_voice": "Calm_Woman"},
    {"id": "rp_mm_happy", "label": "MiniMax HD — ख़ुशमिज़ाज (RunPod)", "lang": "hi", "gender": "m", "engine": "runpod", "cloud": True,
     "rp_model": "minimax-speech-02-hd", "rp_voice": "Friendly_Person", "rp_emotion": "happy"},
    {"id": "rp_cb_lucy", "label": "Chatterbox Turbo — Lucy, English (RunPod)", "lang": "en", "gender": "f", "engine": "runpod", "cloud": True,
     "rp_model": "chatterbox-turbo", "rp_voice": "lucy"},
    {"id": "rp_cb_ethan", "label": "Chatterbox Turbo — Ethan, English (RunPod)", "lang": "en", "gender": "m", "engine": "runpod", "cloud": True,
     "rp_model": "chatterbox-turbo", "rp_voice": "ethan"},
    # ---- ElevenLabs Cloud voices (require ELEVENLABS_API_KEY) ----
    {"id": "el_rachel", "label": "Rachel — ElevenLabs, शांत professional (महिला)", "lang": "en", "gender": "f",
     "engine": "elevenlabs", "elevenlabs_voice_id": "21m00Tcm4TlvDq8ikWAM", "cloud": True,
     "elevenlabs_settings": {"stability": 0.5, "similarity_boost": 0.75}},
    {"id": "el_adam", "label": "Adam — ElevenLabs, गहरी narration (पुरुष)", "lang": "en", "gender": "m",
     "engine": "elevenlabs", "elevenlabs_voice_id": "pNInz6obpgDQGcFmaJgB", "cloud": True,
     "elevenlabs_settings": {"stability": 0.5, "similarity_boost": 0.75}},
    {"id": "el_bella", "label": "Bella — ElevenLabs, soft storytelling (महिला)", "lang": "en", "gender": "f",
     "engine": "elevenlabs", "elevenlabs_voice_id": "EXAVITQu4vr4xnSDxMaL", "cloud": True,
     "elevenlabs_settings": {"stability": 0.6, "similarity_boost": 0.8}},
    {"id": "el_josh", "label": "Josh — ElevenLabs, जोशीला energetic (पुरुष)", "lang": "en", "gender": "m",
     "engine": "elevenlabs", "elevenlabs_voice_id": "TxGEqnHWrfWFTfGW9XjX", "cloud": True,
     "elevenlabs_settings": {"stability": 0.4, "similarity_boost": 0.7, "style": 0.3}},
    {"id": "el_hindi_narrator", "label": "Hindi Narrator — ElevenLabs multilingual (पुरुष)", "lang": "hi", "gender": "m",
     "engine": "elevenlabs", "elevenlabs_voice_id": "pNInz6obpgDQGcFmaJgB", "cloud": True,
     "elevenlabs_settings": {"stability": 0.55, "similarity_boost": 0.8}},
    # ---- Google Cloud TTS voices (require GOOGLE_APPLICATION_CREDENTIALS) ----
    {"id": "gc_hi_wavenet_a", "label": "Google Hindi Wavenet — महिला", "lang": "hi", "gender": "f",
     "engine": "google_cloud", "google_voice_name": "hi-IN-Wavenet-A", "google_language_code": "hi-IN", "cloud": True},
    {"id": "gc_hi_wavenet_b", "label": "Google Hindi Wavenet — पुरुष", "lang": "hi", "gender": "m",
     "engine": "google_cloud", "google_voice_name": "hi-IN-Wavenet-B", "google_language_code": "hi-IN", "cloud": True},
    {"id": "gc_en_wavenet_d", "label": "Google English Wavenet — Indian (पुरुष)", "lang": "en", "gender": "m",
     "engine": "google_cloud", "google_voice_name": "en-IN-Wavenet-D", "google_language_code": "en-IN", "cloud": True},
    {"id": "gc_en_wavenet_a", "label": "Google English Wavenet — Indian (महिला)", "lang": "en", "gender": "f",
     "engine": "google_cloud", "google_voice_name": "en-IN-Wavenet-A", "google_language_code": "en-IN", "cloud": True},
    {"id": "gc_hi_neural_a", "label": "Google Hindi Neural2 — premium (महिला)", "lang": "hi", "gender": "f",
     "engine": "google_cloud", "google_voice_name": "hi-IN-Neural2-A", "google_language_code": "hi-IN", "cloud": True},
    {"id": "gc_hi_neural_d", "label": "Google Hindi Neural2 — premium (पुरुष)", "lang": "hi", "gender": "m",
     "engine": "google_cloud", "google_voice_name": "hi-IN-Neural2-D", "google_language_code": "hi-IN", "cloud": True},
    # ---- VoiceStudio (self-hosted OmniVoice — 41 models, 646 languages, localhost:3900) ----
    {"id": "vs_hi_default", "label": "VoiceStudio Hindi — default (self-hosted)", "lang": "hi", "gender": "m",
     "engine": "voicestudio", "vs_language": "hi", "vs_model": None, "vs_voice": None},
    {"id": "vs_en_default", "label": "VoiceStudio English — default (self-hosted)", "lang": "en", "gender": "m",
     "engine": "voicestudio", "vs_language": "en", "vs_model": None, "vs_voice": None},
    {"id": "vs_multi", "label": "VoiceStudio Multilingual — 646 भाषाएँ (self-hosted)", "lang": "hi", "gender": "m",
     "engine": "voicestudio", "vs_language": "hi", "vs_model": None, "vs_voice": None},
]
LANGS = {"hi": "हिन्दी", "en": "English"}

INSTALL_HINT = ("GPU PC पर gpu-worker फ़ोल्डर में चलाएँ: "
                ".venv\\Scripts\\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cu121 ; "
                ".venv\\Scripts\\python.exe -m pip install -r requirements-tts.txt  (देखें gpu-worker/README.md → AI voice-over)")


class TTSMissing(ValueError):
    """ValueError → the worker does not retry; the message is shown in the dashboard."""


def voice_preset(vid: str | None) -> dict | None:
    return next((v for v in VOICE_PRESETS if v["id"] == vid), None)


def is_premium(voice: dict | None) -> bool:
    """Plans can gate the heavy Parler voices (and any custom description); Kokoro voices are always allowed.
    Cloud voices (ElevenLabs, Google Cloud) are always premium — they cost money per call."""
    if not voice:
        return False
    engine = voice.get("engine", "")
    if engine in ("elevenlabs", "google_cloud", "google", "gcloud", "fal", "runpod"):
        return True
    return engine == "parler" or bool(voice.get("custom"))


def available_voices() -> list[dict]:
    """VOICE_PRESETS filtered to only include cloud voices whose API keys are configured."""
    out = []
    _vs_checked: bool | None = None
    for v in VOICE_PRESETS:
        engine = v.get("engine", "")
        if v.get("cloud"):
            if engine == "elevenlabs" and not os.getenv("ELEVENLABS_API_KEY", ""):
                continue
            if engine == "fal" and not os.getenv("FAL_KEY", ""):
                continue
            if engine == "runpod" and not os.getenv("RUNPOD_API_KEY", ""):
                continue
            if engine in ("google_cloud",) and not os.getenv("GOOGLE_APPLICATION_CREDENTIALS", ""):
                continue
        if engine == "voicestudio":
            if _vs_checked is None:
                from . import voicestudio as vs
                _vs_checked = vs.is_available()
            if not _vs_checked:
                continue
        out.append(v)
    return out


# ---------------------------------------------------------------- wav helpers
def write_wav(path: Path, pcm: bytes, sr: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm)
    return path


def read_pcm(path: Path) -> tuple[bytes, int]:
    with wave.open(str(path), "rb") as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise ValueError(f"{path.name}: mono 16-bit wav चाहिए")
        return w.readframes(w.getnframes()), w.getframerate()


def wav_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate() or 1)


def _float_to_pcm(samples) -> bytes:
    """numpy float array (−1..1) → int16 bytes."""
    import numpy as np  # present wherever a real TTS model runs
    a = np.asarray(samples, dtype=np.float32).reshape(-1)
    a = np.clip(a, -1.0, 1.0)
    return (a * 32767.0).astype("<i2").tobytes()


# ---------------------------------------------------------------- backends
class FakeBackend:
    """A soft tone as long as the text would take to say (~14 chars/s). For tests and dry runs."""
    name = "fake"
    native_speed = False

    def synth(self, text: str, voice: dict, lang: str, speed: float, out: Path) -> Path:
        sr = 24000
        n_chars = len(re.sub(r"\s+", " ", text.strip()))
        dur = max(0.35, n_chars / 14.0)
        f = 180.0 if (voice.get("gender") or "m") == "m" else 260.0
        n = int(sr * dur)
        fade = int(sr * 0.02)
        buf = bytearray()
        for i in range(n):
            env = min(1.0, i / fade, (n - i) / fade)
            buf += struct.pack("<h", int(9000 * env * math.sin(2 * math.pi * f * i / sr)))
        # Parler-like leading/trailing silence, which the trimmer has to remove
        pad = b"\x00\x00" * int(sr * 0.15)
        return write_wav(out, pad + bytes(buf) + pad, sr)


class ParlerBackend:
    name = "parler"
    native_speed = False
    _model = None

    def _load(self):
        if ParlerBackend._model is not None:
            return ParlerBackend._model
        try:
            import torch
            from parler_tts import ParlerTTSForConditionalGeneration
            from transformers import AutoTokenizer
        except ImportError as e:
            raise TTSMissing(f"AI आवाज़ (Indic Parler-TTS) का package नहीं मिला: {e.name or e}. {INSTALL_HINT}") from None
        device = "cuda:0" if torch.cuda.is_available() else "cpu"
        dtype = torch.float32
        if device != "cpu" and os.getenv("PARLER_DTYPE", "float16") == "float16":
            dtype = torch.float16
        cache = os.getenv("TTS_CACHE") or None
        model = ParlerTTSForConditionalGeneration.from_pretrained(PARLER_MODEL, torch_dtype=dtype, cache_dir=cache).to(device)
        tok = AutoTokenizer.from_pretrained(PARLER_MODEL, cache_dir=cache)
        desc_tok = AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path, cache_dir=cache)
        ParlerBackend._model = (torch, model, tok, desc_tok, device)
        return ParlerBackend._model

    def synth(self, text: str, voice: dict, lang: str, speed: float, out: Path) -> Path:
        torch, model, tok, desc_tok, device = self._load()
        desc = voice.get("description") or VOICE_PRESETS[0]["description"]
        d = desc_tok(desc, return_tensors="pt").to(device)
        p = tok(text, return_tensors="pt").to(device)
        # same seed every line → the same speaker throughout the video
        torch.manual_seed(int(voice.get("seed", 1234)))
        with torch.inference_mode():
            gen = model.generate(input_ids=d.input_ids, attention_mask=d.attention_mask,
                                 prompt_input_ids=p.input_ids, prompt_attention_mask=p.attention_mask)
        audio = gen.to(torch.float32).cpu().numpy().squeeze()
        return write_wav(out, _float_to_pcm(audio), int(model.config.sampling_rate))


class KokoroBackend:
    name = "kokoro"
    native_speed = True
    _pipes: dict = {}

    def synth(self, text: str, voice: dict, lang: str, speed: float, out: Path) -> Path:
        try:
            import numpy as np
            from kokoro import KPipeline
        except ImportError as e:
            raise TTSMissing(f"English AI आवाज़ (Kokoro) का package नहीं मिला: {e.name or e}. {INSTALL_HINT}") from None
        code = voice.get("kokoro_lang") or "a"
        if code not in KokoroBackend._pipes:
            KokoroBackend._pipes[code] = KPipeline(lang_code=code, repo_id="hexgrad/Kokoro-82M")
        parts = []
        for _gs, _ps, audio in KokoroBackend._pipes[code](text, voice=voice.get("kokoro_voice") or "am_michael",
                                                           speed=max(0.5, min(2.0, float(speed or 1.0)))):
            if audio is not None:
                parts.append(audio.detach().cpu().numpy() if hasattr(audio, "detach") else np.asarray(audio))
        if not parts:
            raise RuntimeError("Kokoro ने आवाज़ नहीं बनाई")
        return write_wav(out, _float_to_pcm(np.concatenate(parts)), 24000)


class ElevenLabsBackend:
    """Cloud TTS via ElevenLabs API — high-quality multilingual voices with emotion/mood control.
    Requires ELEVENLABS_API_KEY in env. Voice presets use `elevenlabs_voice_id` and optional
    `elevenlabs_settings` (stability, similarity_boost, style, use_speaker_boost)."""
    name = "elevenlabs"
    native_speed = False  # speed handled by atempo post-processing

    def synth(self, text: str, voice: dict, lang: str, speed: float, out: Path) -> Path:
        try:
            from elevenlabs import ElevenLabs as ELClient
        except ImportError:
            raise TTSMissing("ElevenLabs SDK नहीं मिला। pip install elevenlabs चलाएँ।") from None
        api_key = os.getenv("ELEVENLABS_API_KEY", "")
        if not api_key:
            raise TTSMissing("ELEVENLABS_API_KEY सेट नहीं है — .env में API key डालें।")
        from . import meter
        meter.check("elevenlabs")
        meter.add("elevenlabs", text[:60], len(text) / 1000.0)
        client = ELClient(api_key=api_key)
        voice_id = voice.get("elevenlabs_voice_id") or "21m00Tcm4TlvDq8ikWAM"  # default: Rachel
        model_id = os.getenv("ELEVENLABS_MODEL", "eleven_multilingual_v2")
        # Build voice settings from preset or defaults
        vs = voice.get("elevenlabs_settings") or {}
        voice_settings = {
            "stability": float(vs.get("stability", 0.5)),
            "similarity_boost": float(vs.get("similarity_boost", 0.75)),
            "style": float(vs.get("style", 0.0)),
            "use_speaker_boost": bool(vs.get("use_speaker_boost", True)),
        }
        try:
            audio_gen = client.text_to_speech.convert(
                voice_id=voice_id,
                text=text,
                model_id=model_id,
                voice_settings=voice_settings,
                output_format="pcm_24000",
            )
            # Collect all chunks
            pcm_data = b"".join(chunk for chunk in audio_gen)
        except Exception as e:
            raise RuntimeError(f"ElevenLabs API error: {e}") from e
        if not pcm_data:
            raise RuntimeError("ElevenLabs ने कोई audio नहीं दिया")
        # pcm_24000 = signed 16-bit little-endian PCM at 24 kHz mono
        # Write as WAV then ffmpeg will resample to 48 kHz in clean_piece
        write_wav(out, pcm_data, 24000)
        return out


class RunpodBackend:
    """Voices on RunPod's public endpoints (RUNPOD_API_KEY): MiniMax Speech 02 HD (many languages, emotions; priced per
    1000 characters) and Chatterbox Turbo (English; priced per second of audio). The preset says which: `rp_model`,
    `rp_voice`, optional `rp_emotion` (MiniMax: happy | sad | neutral | angry | fearful | surprised)."""
    name = "runpod"
    native_speed = False

    def synth(self, text: str, voice: dict, lang: str, speed: float, out: Path) -> Path:
        from . import meter, runpod
        if not runpod.ready():
            raise TTSMissing("RunPod की key नहीं है — Settings → API & Keys में RUNPOD_API_KEY डालें।")
        model = str(voice.get("rp_model") or "minimax-speech-02-hd")
        chatter = "chatterbox" in model
        kind = "runpod_tts_sec" if chatter else "runpod_tts"
        limit = 500 if chatter else 2000
        parts: list[str] = []
        for s_ in split_sentences(text, limit):
            if parts and len(parts[-1]) + 1 + len(s_) <= limit:
                parts[-1] += " " + s_
            else:
                parts.append(s_)
        wavs = []
        for i, part in enumerate(parts):
            meter.check(kind)
            if chatter:
                inp = {"prompt": part, "voice": voice.get("rp_voice") or "lucy", "format": "wav"}
            else:
                inp = {"prompt": part, "voice_id": voice.get("rp_voice") or "Wise_Woman", "speed": 1, "emotion": voice.get("rp_emotion") or "neutral"}
            res = runpod.run(model, inp, max_wait=300)
            url = res.get("audio_url") or res.get("result")
            raw = out.with_name(f"{out.stem}_rp{i}.bin")
            runpod.download(str(url or ""), raw)
            wav = out.with_name(f"{out.stem}_rp{i}.wav")
            _ff(["-i", str(raw), "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(wav)])
            raw.unlink(missing_ok=True)
            units = wav_seconds(wav) if chatter else len(part) / 1000.0
            meter.add(kind, part[:60], units, usd=runpod.cost_of(res))      # RunPod states the price of each answer
            wavs.append(wav)
        pcm = b"".join(read_pcm(w)[0] for w in wavs)
        for w in wavs:
            w.unlink(missing_ok=True)
        return write_wav(out, pcm, 24000)


MYVOICE_HINT = ("अपनी आवाज़ का नमूना नहीं मिला — Library → Sounds में अपनी साफ़ आवाज़ की 10–20 सेकंड की recording upload करें "
                "और उसका नाम या tag “myvoice” रखें।")


def my_voice(voice: dict, sample: Path | None, lang: str) -> dict:
    """The "my own voice" preset + the creator's sample → the voice block of a job (the sample travels inside it as a
    small MP3, so any worker can use it). Only the person's own voice: the sample comes from their own Library."""
    import base64
    import tempfile
    if not voice.get("fal_clone"):
        return voice
    if sample is None or not Path(sample).exists():
        raise ValueError(MYVOICE_HINT)
    with tempfile.TemporaryDirectory(prefix="vividora-myvoice-") as d:
        mp3 = Path(d) / "ref.mp3"
        _ff(["-i", str(sample), "-t", "20", "-vn", "-ac", "1", "-ar", "24000", "-af", "highpass=f=70,loudnorm=I=-18:TP=-2", "-c:a", "libmp3lame", "-b:a", "64k", str(mp3)])
        data = mp3.read_bytes()
    if len(data) < 8000:
        raise ValueError("आवाज़ का नमूना बहुत छोटा है — कम से कम 5 सेकंड (अच्छा: 10–20 सेकंड) की साफ़ recording चाहिए")
    return {**voice, "fal_voice": "data:audio/mpeg;base64," + base64.b64encode(data).decode(), "fal_ref_lang": "hindi" if lang == "hi" else "english"}


class FalBackend:
    """Voices on fal.ai's GPUs (FAL_KEY): Chatterbox multilingual (expressive Hindi, 300 characters per request) and
    Kokoro. Nothing runs between requests, so nothing is billed between them. The preset says which model:
    `fal_model`, `fal_voice`, optional `fal_exaggeration` (Chatterbox: 0.25 calm … 2 dramatic)."""
    name = "fal"
    native_speed = False

    def synth(self, text: str, voice: dict, lang: str, speed: float, out: Path) -> Path:
        import urllib.request

        from . import cloudasr, meter
        if not os.getenv("FAL_KEY", ""):
            raise TTSMissing("fal.ai की key नहीं है — Settings → API & Keys में FAL_KEY डालें।")
        model = str(voice.get("fal_model") or "fal-ai/kokoro/hindi")
        chatter = "chatterbox" in model
        limit = 280 if chatter else 900
        parts: list[str] = []
        for s_ in split_sentences(text, limit):          # as few requests as the limit allows
            if parts and len(parts[-1]) + 1 + len(s_) <= limit:
                parts[-1] += " " + s_
            else:
                parts.append(s_)
        wavs = []
        for i, part in enumerate(parts):
            meter.check("fal_tts")
            if chatter:
                body = {"text": part, "voice": voice.get("fal_voice") or ("hindi" if lang == "hi" else "english"),
                        "exaggeration": max(0.25, min(2.0, float(voice.get("fal_exaggeration") or 0.5)))}
                if voice.get("fal_clone"):
                    if not str(voice.get("fal_voice") or "").startswith(("data:", "http")):
                        raise TTSMissing(MYVOICE_HINT)
                    body["custom_audio_language"] = voice.get("fal_ref_lang") or ("hindi" if lang == "hi" else "english")
            else:
                body = {"prompt": part, "voice": voice.get("fal_voice") or "hf_alpha", "speed": 1.0}
            try:
                res = cloudasr.fal_run(model, body, max_wait=300)
            except Exception as e:  # noqa: BLE001
                raise RuntimeError(f"fal.ai voice: {e}") from e
            url = ((res.get("audio") or {}).get("url") if isinstance(res.get("audio"), dict) else None) or res.get("audio_url")
            if not url:
                raise RuntimeError("fal.ai ने आवाज़ नहीं लौटाई: " + str(res)[:160])
            meter.add("fal_tts", part[:60], len(part) / 1000.0)
            raw = out.with_name(f"{out.stem}_fal{i}.bin")
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Vividora/1.0"}), timeout=120) as r:
                raw.write_bytes(r.read())
            wav = out.with_name(f"{out.stem}_fal{i}.wav")
            _ff(["-i", str(raw), "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(wav)])
            raw.unlink(missing_ok=True)
            wavs.append(wav)
        pcm = b"".join(read_pcm(w)[0] for w in wavs)
        for w in wavs:
            w.unlink(missing_ok=True)
        return write_wav(out, pcm, 24000)


class VoiceStudioBackend:
    """Self-hosted TTS via VoiceStudio (OmniVoice) on localhost:3900.
    41 models, 646 languages.  No API key needed — runs locally."""
    name = "voicestudio"
    native_speed = True  # VoiceStudio supports speed natively

    def synth(self, text: str, voice: dict, lang: str, speed: float, out: Path) -> Path:
        from . import voicestudio as vs
        if not vs.is_available():
            raise TTSMissing("VoiceStudio (localhost:3900) चालू नहीं — systemctl start voicestudio चलाएँ")
        vs.synthesise(
            text,
            model=voice.get("vs_model"),
            voice=voice.get("vs_voice"),
            language=voice.get("vs_language") or lang or "hi",
            speed=max(0.5, min(2.0, float(speed or 1.0))),
            out=out,
        )
        return out


class GoogleCloudTTSBackend:
    """Cloud TTS via Google Cloud Text-to-Speech API — supports Hindi, English, 50+ languages.
    Requires GOOGLE_APPLICATION_CREDENTIALS in env pointing to a service-account JSON.
    Voice presets use `google_voice_name` (e.g. 'hi-IN-Wavenet-A') and `google_language_code`."""
    name = "google_cloud"
    native_speed = True  # Google supports speaking_rate natively

    def synth(self, text: str, voice: dict, lang: str, speed: float, out: Path) -> Path:
        try:
            from google.cloud import texttospeech
        except ImportError:
            raise TTSMissing("Google Cloud TTS SDK नहीं मिला। pip install google-cloud-texttospeech चलाएँ।") from None
        creds_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")
        if not creds_path:
            raise TTSMissing("GOOGLE_APPLICATION_CREDENTIALS सेट नहीं है — service account JSON का path .env में डालें।")
        client = texttospeech.TextToSpeechClient()
        # Map our lang codes to Google's language codes
        lang_map = {"hi": "hi-IN", "en": "en-IN"}
        language_code = voice.get("google_language_code") or lang_map.get(lang, "hi-IN")
        voice_name = voice.get("google_voice_name") or ("hi-IN-Wavenet-A" if lang == "hi" else "en-IN-Wavenet-A")
        # Build the request
        synthesis_input = texttospeech.SynthesisInput(text=text)
        voice_params = texttospeech.VoiceSelectionParams(
            language_code=language_code,
            name=voice_name,
        )
        # speaking_rate: 0.25 to 4.0 (1.0 = normal)
        audio_config = texttospeech.AudioConfig(
            audio_encoding=texttospeech.AudioEncoding.LINEAR16,
            sample_rate_hertz=24000,
            speaking_rate=max(0.5, min(2.0, float(speed or 1.0))),
            pitch=float(voice.get("google_pitch", 0.0)),
        )
        try:
            response = client.synthesize_speech(
                input=synthesis_input,
                voice=voice_params,
                audio_config=audio_config,
            )
        except Exception as e:
            raise RuntimeError(f"Google Cloud TTS API error: {e}") from e
        if not response.audio_content:
            raise RuntimeError("Google Cloud TTS ने कोई audio नहीं दिया")
        # Response is a complete WAV file
        out.write_bytes(response.audio_content)
        return out


def backend_for(engine: str):
    forced = (os.getenv("VIVIDORA_TTS") or "").strip().lower()
    if forced == "fake" or engine == "fake":
        return FakeBackend()
    if engine == "kokoro":
        return KokoroBackend()
    if engine == "elevenlabs":
        return ElevenLabsBackend()
    if engine == "fal":
        return FalBackend()
    if engine == "runpod":
        return RunpodBackend()
    if engine in ("google_cloud", "google", "gcloud"):
        return GoogleCloudTTSBackend()
    if engine == "voicestudio":
        return VoiceStudioBackend()
    return ParlerBackend()


_READY: dict[str, tuple[float, bool]] = {}


def engine_ready(engine: str) -> bool:
    """Can THIS process make a voice with this engine right now (packages installed / key set / service up)?
    Remembered for a minute: the voice lists ask for every preset."""
    import time
    now = time.time()
    hit = _READY.get(engine)
    if hit and now - hit[0] < 60:
        return hit[1]
    try:
        check_ready(engine)
        ok_ = True
    except Exception:  # noqa: BLE001 — missing package, key or service: simply not usable here
        ok_ = False
    _READY[engine] = (now, ok_)
    return ok_


def check_ready(engine: str) -> None:
    """Fail early (before any download/synthesis) with a clear Hindi message."""
    if not shutil.which("ffmpeg"):
        raise TTSMissing("ffmpeg नहीं मिला — AI voice-over के लिए ffmpeg चाहिए। Windows: winget install Gyan.FFmpeg (फिर नया PowerShell खोलें)")
    b = backend_for(engine)
    if isinstance(b, FakeBackend):
        return
    if isinstance(b, ElevenLabsBackend):
        if not os.getenv("ELEVENLABS_API_KEY", ""):
            raise TTSMissing("ELEVENLABS_API_KEY सेट नहीं है — .env में ElevenLabs API key डालें।")
        return
    if isinstance(b, RunpodBackend):
        if not os.getenv("RUNPOD_API_KEY", ""):
            raise TTSMissing("RunPod की key नहीं है — Settings → API & Keys में RUNPOD_API_KEY डालें।")
        return
    if isinstance(b, FalBackend):
        if not os.getenv("FAL_KEY", ""):
            raise TTSMissing("fal.ai की key नहीं है — Settings → API & Keys में FAL_KEY डालें।")
        return
    if isinstance(b, GoogleCloudTTSBackend):
        if not os.getenv("GOOGLE_APPLICATION_CREDENTIALS", ""):
            raise TTSMissing("GOOGLE_APPLICATION_CREDENTIALS सेट नहीं है — .env में service account JSON path डालें।")
        return
    if isinstance(b, VoiceStudioBackend):
        from . import voicestudio as vs
        if not vs.is_available():
            raise TTSMissing("VoiceStudio (localhost:3900) चालू नहीं — systemctl start voicestudio चलाएँ")
        return
    import importlib.util
    need = ["torch", "parler_tts", "transformers"] if isinstance(b, ParlerBackend) else ["torch", "kokoro"]
    missing = [m for m in need if importlib.util.find_spec(m) is None]
    if missing:
        raise TTSMissing(f"AI आवाज़ के packages नहीं मिले ({', '.join(missing)}). {INSTALL_HINT}")


# ---------------------------------------------------------------- text helpers
_SENT = re.compile(r"(?<=[।॥.!?])\s+")


def split_sentences(text: str, max_chars: int = 220) -> list[str]:
    """Sentences, long ones broken at commas/spaces (Parler drifts on very long prompts)."""
    out: list[str] = []
    for s in _SENT.split(re.sub(r"[ \t]+", " ", text.strip())):
        s = s.strip()
        while len(s) > max_chars:
            cut = max(s.rfind(",", 0, max_chars), s.rfind("،", 0, max_chars))
            if cut < max_chars // 3:
                cut = s.rfind(" ", 0, max_chars)
            if cut <= 0:
                cut = max_chars
            out.append(s[:cut + 1].strip())
            s = s[cut + 1:].strip()
        if s:
            out.append(s)
    return out


_SPEAKER = re.compile(r"^\s*(?:\[([^\]\n]{1,40})\]|([^:\n\[\]]{1,40}):)\s+(?=\S)")
_PAUSE = re.compile(r"\[\s*(?:pause|रुको|ठहरो)\s*(\d+(?:\.\d+)?)?\s*\]", re.I)
_EMPH = re.compile(r"\*([^*\n]{1,80})\*")


def speaker_of(line: str) -> tuple[str | None, str]:
    """`Rohit: text` or `[Rohit] text` → ("Rohit", "text"); anything else → (None, line)."""
    m = _SPEAKER.match(line)
    if not m:
        return None, line
    name = (m.group(1) or m.group(2) or "").strip()
    rest = line[m.end():].strip()
    # "Note: this is …" / "http: …" are not speakers — a speaker tag is a short name
    if not rest or len(name.split()) > 3 or name.lower() in ("http", "https", "note", "नोट") or name.lower() in _EMO_WORDS or name in _EMO_WORDS \
            or re.match(r"(?i)(?:pause|रुको|ठहरो)\b", name):
        return None, line
    return name, rest


def apply_fixes(text: str, fixes: dict | None) -> str:
    """Pronunciation fixes: {"Vividora": "विविडोरा", "SEO": "एस ई ओ"} — whole words, case-insensitive."""
    for k, v in (fixes or {}).items():
        k = str(k).strip()
        if not k:
            continue
        text = re.sub(r"(?<!\w)" + re.escape(k) + r"(?!\w)", str(v), text, flags=re.I)
    return text


def script_lines(script: str) -> list[dict]:
    """Script → [{text, pause, speaker?}] — a blank line is a longer pause (new paragraph);
    `Name: …` / `[Name] …` tags the speaker; `[pause 0.8]` inside a line is kept for the synthesiser."""
    items: list[dict] = []
    for para in re.split(r"\n\s*\n", script.strip()):
        cur: str | None = None
        sents: list[tuple[str | None, str]] = []
        for line in para.splitlines():
            sp, rest = speaker_of(line)
            if sp:
                cur = sp
            sents += [(cur, x) for x in split_sentences(rest)]
        for i, (sp, s) in enumerate(sents):
            it = {"text": s, "pause": 0.65 if i == len(sents) - 1 else 0.28}
            if sp:
                it["speaker"] = sp
            items.append(it)
    return items


def speakers_in(script: str) -> list[str]:
    seen: list[str] = []
    for line in script.splitlines():
        sp, _ = speaker_of(line)
        if sp and sp not in seen:
            seen.append(sp)
    return seen


# ---- emotions: one for the whole voice-over (voice["emotion"]) and/or inline tags that switch mid-text:
#   "[खुश] आज बड़ी ख़ुशख़बरी है! [दुखी] पर एक बुरी ख़बर भी…"  — a tag holds until the next one ([normal] goes back).
# Engines that can act (Chatterbox: exaggeration, MiniMax: emotion, ElevenLabs: stability/style, Parler: the voice
# description) get the emotion itself; every engine also gets a light prosody touch (pace / pitch / loudness).
EMOTIONS = {
    #            label (UI)         chatterbox  minimax     elevenlabs (stab, style)  parler words                                   pace   pitch  dB
    "neutral":   ("सामान्य",          0.5,  "neutral",   (0.50, 0.00), "",                                                      1.00,  0.0,  0.0),
    "happy":     ("ख़ुश",             0.8,  "happy",     (0.35, 0.45), "in a happy, cheerful and smiling tone",                  1.05,  0.6,  0.5),
    "excited":   ("जोश / excited",    1.2,  "happy",     (0.25, 0.70), "in a very excited, energetic and enthusiastic tone",     1.10,  1.0,  1.5),
    "sad":       ("दुखी",             0.6,  "sad",       (0.45, 0.40), "in a sad, low and emotional tone, slowly",               0.90, -0.8, -1.0),
    "angry":     ("गुस्सा",            1.3,  "angry",     (0.30, 0.65), "in an angry, intense and forceful tone",                 1.05, -0.3,  2.0),
    "calm":      ("शांत",             0.3,  "neutral",   (0.75, 0.00), "in a calm, soft and soothing tone, slowly",              0.93, -0.3, -1.0),
    "soft":      ("धीमी / हल्की",      0.3,  "neutral",   (0.70, 0.10), "softly and gently, almost whispering, close to the mic", 0.92, -0.2, -4.0),
    "fearful":   ("डर",               0.9,  "fearful",   (0.30, 0.50), "in a scared, nervous and trembling tone",                1.04,  0.8, -0.5),
    "surprised": ("हैरान",             1.0,  "surprised", (0.30, 0.55), "in a surprised, amazed tone",                            1.03,  1.2,  1.0),
    "dramatic":  ("नाटकीय / story",   1.5,  "surprised", (0.20, 0.80), "in a dramatic, theatrical storytelling tone with pauses", 0.95,  0.0,  1.0),
    "serious":   ("गंभीर / news",      0.45, "neutral",   (0.70, 0.15), "in a serious, firm and authoritative tone",              0.97, -0.5,  0.0),
}
_EMO_WORDS = {"normal": "neutral", "सामान्य": "neutral", "neutral": "neutral", "khush": "happy", "ख़ुश": "happy", "खुश": "happy",
              "happy": "happy", "joy": "happy", "जोश": "excited", "excited": "excited", "josh": "excited", "दुखी": "sad", "dukhi": "sad",
              "sad": "sad", "गुस्सा": "angry", "gussa": "angry", "angry": "angry", "शांत": "calm", "shant": "calm", "calm": "calm",
              "धीरे": "soft", "धीमी": "soft", "soft": "soft", "whisper": "soft", "डर": "fearful", "dar": "fearful", "fearful": "fearful",
              "scared": "fearful", "हैरान": "surprised", "hairan": "surprised", "surprised": "surprised", "नाटकीय": "dramatic",
              "dramatic": "dramatic", "story": "dramatic", "गंभीर": "serious", "serious": "serious", "news": "serious"}
_EMO_TAG = re.compile(r"\[\s*(" + "|".join(sorted((re.escape(k) for k in _EMO_WORDS), key=len, reverse=True)) + r")\s*\]", re.I)


def emotion_id(name: str | None) -> str:
    n = str(name or "").strip().lower()
    return n if n in EMOTIONS else _EMO_WORDS.get(n, "neutral")


def emotions_json() -> list[dict]:
    return [{"id": k, "label": v[0]} for k, v in EMOTIONS.items()]


def split_emotions(text: str, default: str = "neutral") -> list[tuple[str, str]]:
    """Text with [खुश] / [sad] … tags → [(emotion, text)]."""
    out: list[tuple[str, str]] = []
    cur, pos = emotion_id(default), 0
    for m in _EMO_TAG.finditer(text):
        if text[pos:m.start()].strip():
            out.append((cur, text[pos:m.start()].strip()))
        cur = _EMO_WORDS.get(m.group(1).lower(), _EMO_WORDS.get(m.group(1), "neutral"))
        pos = m.end()
    if text[pos:].strip():
        out.append((cur, text[pos:].strip()))
    return out


def strip_emotions(text: str) -> str:
    return re.sub(r"\s{2,}", " ", _EMO_TAG.sub(" ", text)).strip()


def emotional_voice(voice: dict, emotion: str) -> tuple[dict, bool]:
    """→ (voice adjusted for the emotion, engine_acts) — engine_acts: the model itself performs the emotion."""
    e = EMOTIONS.get(emotion_id(emotion))
    if not e or emotion_id(emotion) == "neutral" and not voice.get("emotion"):
        return voice, False
    _, cb, mm, (stab, style), words, *_ = e
    eng = voice.get("engine")
    v = {**voice, "emotion": emotion_id(emotion)}
    if eng == "fal" and "chatterbox" in str(voice.get("fal_model") or ""):
        base = float(voice.get("fal_exaggeration") or 0.5)
        v["fal_exaggeration"] = round(max(0.25, min(2.0, cb * (base / 0.5) ** 0.5)), 2)
        return v, True
    if eng == "runpod" and "minimax" in str(voice.get("rp_model") or "minimax"):
        v["rp_emotion"] = mm
        return v, True
    if eng == "elevenlabs":
        v["elevenlabs_settings"] = {**(voice.get("elevenlabs_settings") or {}), "stability": stab, "style": style}
        return v, True
    if eng in (None, "", "parler") and voice.get("description") and words:
        d = re.sub(r"\s*with an? [a-z-]+(?: [a-z-]+)? tone", "", str(voice["description"]), flags=re.I)
        v["description"] = d.replace(" speaks ", f" speaks {words}, ", 1) if " speaks " in d else f"{words[0].upper()}{words[1:]}: {d}"
        return v, True
    return v, False


def prosody_filter(emotion: str, engine_acts: bool) -> str:
    """Pace / pitch / loudness touch for the emotion (lighter when the model already acts it)."""
    e = EMOTIONS.get(emotion_id(emotion))
    if not e or emotion_id(emotion) == "neutral":
        return ""
    pace, pitch, db = e[5], e[6], e[7]
    k = 0.4 if engine_acts else 1.0
    pace = 1 + (pace - 1) * k
    pitch = pitch * k
    parts = []
    pf = pitch_filter(pitch) if abs(pitch) >= 0.15 else ""
    if pf:
        parts.append(pf)
    if abs(pace - 1) >= 0.01:
        parts.append(_atempo(pace))
    if abs(db) >= 0.3:
        parts.append(f"volume={db:.1f}dB")
    return ",".join(parts)


def parse_pieces(text: str) -> list[dict]:
    """A line → pieces: {text, emph: bool} and {gap: seconds} for `[pause 0.5]` markers; `*word*` = emphasis."""
    out: list[dict] = []
    pos = 0
    for m in _PAUSE.finditer(text):
        if m.start() > pos:
            out += _emph_pieces(text[pos:m.start()])
        out.append({"gap": max(0.1, min(5.0, float(m.group(1) or 0.6)))})
        pos = m.end()
    if pos < len(text):
        out += _emph_pieces(text[pos:])
    return [x for x in out if x.get("gap") or x.get("text", "").strip()]


def _emph_pieces(text: str) -> list[dict]:
    out: list[dict] = []
    pos = 0
    for m in _EMPH.finditer(text):
        if m.start() > pos:
            out.append({"text": text[pos:m.start()].strip(), "emph": False})
        out.append({"text": m.group(1).strip(), "emph": True})
        pos = m.end()
    if pos < len(text):
        out.append({"text": text[pos:].strip(), "emph": False})
    return out


def plain_text(text: str) -> str:
    """The line as it will be heard (markers stripped) — for captions."""
    return re.sub(r"\s{2,}", " ", _EMPH.sub(r"\1", _PAUSE.sub(" ", _EMO_TAG.sub(" ", text)))).strip()


def word_times(text: str, start: float, end: float) -> list[dict]:
    """Approximate per-word timing (TTS gives no alignment): spread by character length."""
    words = [w for w in plain_text(text).split() if w.strip()]
    if not words:
        return []
    weights = [len(w) + 1 for w in words]
    total = float(sum(weights))
    t, out = start, []
    for w, k in zip(words, weights):
        d = (end - start) * k / total
        out.append({"w": w, "start": round(t, 3), "end": round(t + d * 0.92, 3)})
        t += d
    return out


# ---------------------------------------------------------------- audio steps
def _ff(args: list[str]) -> None:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg: " + (r.stderr or "").strip()[-400:])


def _atempo(rate: float) -> str:
    parts, r = [], rate
    while r > 2.0:
        parts.append("atempo=2.0"); r /= 2.0
    while r < 0.5:
        parts.append("atempo=0.5"); r /= 0.5
    parts.append(f"atempo={r:.4f}")
    return ",".join(parts)


_TRIM = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.03,areverse,"
         "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.06,afade=t=in:d=0.02,areverse,afade=t=in:d=0.01")


def clean_piece(src: Path, dst: Path) -> float:
    """Trim the model's leading/trailing silence, mono 48 kHz → seconds."""
    _ff(["-i", str(src), "-af", f"aformat=channel_layouts=mono,aresample={SR},{_TRIM}", "-ac", "1", "-ar", str(SR),
         "-c:a", "pcm_s16le", str(dst)])
    return wav_seconds(dst)


def stretch(src: Path, dst: Path, rate: float) -> float:
    if abs(rate - 1.0) < 0.015:
        shutil.copyfile(src, dst)
    else:
        _ff(["-i", str(src), "-af", _atempo(rate), "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(dst)])
    return wav_seconds(dst)


_HAVE_RB: bool | None = None


def _have_rubberband() -> bool:
    global _HAVE_RB
    if _HAVE_RB is None:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True)
        _HAVE_RB = " rubberband " in (r.stdout or "")
    return _HAVE_RB


def pitch_filter(semitones: float) -> str:
    """Pitch shift keeping the length: rubberband when ffmpeg has it, else asetrate+atempo."""
    st = max(-12.0, min(12.0, float(semitones or 0)))
    if abs(st) < 0.05:
        return ""
    f = 2 ** (st / 12.0)
    if _have_rubberband():
        return f"rubberband=pitch={f:.5f}"
    return f"asetrate={int(SR * f)},aresample={SR},{_atempo(1 / f)}"


def cache_dir() -> Path | None:
    """Where finished lines are kept (TTS_LINE_CACHE, else under TTS_CACHE / WHISPER_CACHE / ~/.cache); None = no cache."""
    d = os.getenv("TTS_LINE_CACHE") or (os.path.join(os.getenv("TTS_CACHE"), "lines") if os.getenv("TTS_CACHE") else "")
    if not d:
        d = os.path.join(os.getenv("WHISPER_CACHE") or os.path.join(os.path.expanduser("~"), ".cache", "vividora"), "tts_lines")
    try:
        p = Path(d)
        p.mkdir(parents=True, exist_ok=True)
        return p
    except OSError:
        return None


def line_key(text: str, voice: dict, lang: str, speed: float, pitch: float, engine: str) -> str:
    vk = {k: voice.get(k) for k in ("id", "engine", "description", "kokoro_voice", "kokoro_lang", "seed", "emotion",
                                      "elevenlabs_voice_id", "google_voice_name", "google_language_code") if voice.get(k)}
    raw = json.dumps({"t": text, "v": vk, "l": lang, "s": round(speed, 3), "p": round(float(pitch or 0), 2), "e": engine},
                     sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(raw.encode()).hexdigest()


def synth_text(backend, text: str, voice: dict, lang: str, speed: float, work: Path, tag: str, pitch: float = 0.0) -> Path:
    """Long text → several model calls joined with short breaths → one clean 48 kHz wav.
    `*word*` pieces are spoken a little slower and louder (emphasis); `[pause 0.5]` inserts silence."""
    pcm = bytearray()
    k = 0
    pieces = []
    for emo, seg in split_emotions(text, voice.get("emotion") or "neutral"):
        ev, acts = emotional_voice(voice, emo)
        pieces += [{**pc, "voice": ev, "pf": prosody_filter(emo, acts)} for pc in parse_pieces(seg)]
    for piece in pieces:
        if piece.get("gap"):
            pcm += b"\x00\x00" * int(SR * piece["gap"])
            continue
        for ch in split_sentences(piece["text"]):
            raw = backend.synth(ch, piece["voice"], lang, speed, work / f"{tag}_{k}_raw.wav")
            cl = work / f"{tag}_{k}.wav"
            clean_piece(raw, cl)
            if piece.get("pf"):
                em0 = work / f"{tag}_{k}_emo.wav"
                _ff(["-i", str(cl), "-af", piece["pf"], "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(em0)])
                cl = em0
            if piece.get("emph"):
                em = work / f"{tag}_{k}_em.wav"
                _ff(["-i", str(cl), "-af", f"{_atempo(0.9)},volume=2.5dB", "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(em)])
                cl = em
            data, _ = read_pcm(cl)
            if pcm:
                pcm += b"\x00\x00" * int(SR * (0.06 if piece.get("emph") else 0.12))
            pcm += data
            k += 1
    out = work / f"{tag}.wav"
    write_wav(out, bytes(pcm), SR)
    pf = pitch_filter(pitch)
    if pf:
        shifted = work / f"{tag}_p.wav"
        _ff(["-i", str(out), "-af", pf, "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(shifted)])
        shutil.copyfile(shifted, out)
    return out


def synth_line(backend, text: str, voice: dict, lang: str, speed: float, work: Path, tag: str, pitch: float = 0.0,
               use_cache: bool = True) -> tuple[Path, bool]:
    """One line → clean wav, from the line cache when the same words/voice/pitch were made before. → (path, cached)"""
    cd = cache_dir() if use_cache else None
    key = line_key(text, voice, lang, speed, pitch, getattr(backend, "name", "parler"))
    if cd:
        hit = cd / f"{key}.wav"
        if hit.exists() and hit.stat().st_size > 1000:
            dst = work / f"{tag}.wav"
            shutil.copyfile(hit, dst)
            return dst, True
    out = synth_text(backend, text, voice, lang, speed, work, tag, pitch)
    if cd:
        try:
            tmp = cd / f"{key}.tmp"
            shutil.copyfile(out, tmp)
            tmp.replace(cd / f"{key}.wav")
        except OSError:
            pass
    return out, False


def fit_rate(natural: float, slot: float, speed: float = 1.0) -> float:
    """atempo factor that fits `natural` seconds of speech into `slot` seconds, clamped 0.85–1.25;
    `speed` is the creator's bias (1.1 = a bit faster)."""
    if slot <= 0.05:
        return RATE_MAX
    r = natural / slot
    r = max(RATE_MIN, min(RATE_MAX, r))
    if abs(speed - 1.0) > 1e-3:
        r = max(RATE_MIN, min(RATE_MAX, r * speed))
    return r


def build_track(payload: dict, work: Path, on_progress: ProgressFn | None = None) -> dict:
    """payload: {mode, language, voice{engine, description|kokoro_voice…}, speed, segments[{text, start?, end?}], total?}
    → {path (m4a), duration, segments[{text,start,end,slot_start,slot_end,rate,words}], drift_max, engine}"""
    work.mkdir(parents=True, exist_ok=True)
    voice = payload.get("voice") or {}
    engine = voice.get("engine") or "parler"
    check_ready(engine)
    backend = backend_for(engine)
    lang = payload.get("language") or "hi"
    speed = max(0.7, min(1.4, float(payload.get("speed") or 1.0)))
    pitch_all = float(payload.get("pitch") or 0)
    fixes = payload.get("fixes") or {}
    cast = payload.get("speakers") or {}      # name → {voice, pitch} for dialogue scripts
    mode = payload.get("mode") or "revoice"
    segs = [s for s in (payload.get("segments") or []) if str(s.get("text") or "").strip()]
    if not segs:
        raise ValueError("बोलने के लिए कोई text नहीं मिला")
    prog = on_progress or (lambda f, m: None)
    cached_n = 0

    placed: list[dict] = []
    pcm = bytearray()          # the assembled track, 48 kHz mono s16
    cursor = 0.0               # end of what is already placed
    drift_max = 0.0
    timed = mode != "script" and all(s.get("start") is not None and s.get("end") is not None for s in segs)
    t = 0.35 if not timed else 0.0
    for i, s in enumerate(segs):
        prog(0.05 + 0.85 * i / len(segs), f"AI आवाज़: line {i + 1}/{len(segs)}")
        text = apply_fixes(str(s["text"]).strip(), fixes)
        # this line's voice: an explicit override, else the speaker's cast voice, else the track voice
        sp_cfg = cast.get(s.get("speaker") or "") or {}
        lv = dict(s.get("voice") or sp_cfg.get("voice") or voice)
        if s.get("seed") is not None:
            lv["seed"] = int(s["seed"])            # "फिर बोलो" bumps the seed → a fresh take
        line_pitch = float(s["pitch"] if s.get("pitch") is not None else (sp_cfg.get("pitch") if sp_cfg.get("pitch") is not None else pitch_all) or 0)
        lb = backend_for(lv.get("engine") or engine)
        if lb.name != backend.name:
            check_ready(lv.get("engine") or engine)
        nat_speed = speed if lb.native_speed and not timed else 1.0
        raw, hit = synth_line(lb, text, lv, lang, nat_speed, work, f"s{i}", line_pitch, use_cache=payload.get("cache", True) is not False)
        cached_n += 1 if hit else 0
        natural = wav_seconds(raw)
        if timed:
            slot_a, slot_b = float(s["start"]), float(s["end"])
            rate = fit_rate(natural, slot_b - slot_a, speed)
            start = max(slot_a, cursor + (0.04 if placed else 0.0))
        else:
            rate = 1.0 if backend.native_speed else speed
            slot_a = slot_b = None
            start = max(t, cursor)
        fitted = work / f"s{i}_fit.wav"
        length = stretch(raw, fitted, rate)
        data, _ = read_pcm(fitted)
        # place: silence up to `start`, then the line (no overlaps — a long line pushes the next one)
        at = int(round(start * SR)) * 2
        if len(pcm) < at:
            pcm += b"\x00" * (at - len(pcm))
        else:
            del pcm[at:]
        pcm += data
        end = start + length
        cursor = end
        if timed:
            drift_max = max(drift_max, start - slot_a)
        else:
            t = end + float(s.get("pause", 0.3))
        heard = plain_text(text)
        placed.append({"i": i, "text": str(s["text"]).strip(), "start": round(start, 3), "end": round(end, 3),
                       "slot_start": slot_a, "slot_end": slot_b, "rate": round(rate, 3), "cached": hit,
                       **({"speaker": s["speaker"]} if s.get("speaker") else {}),
                       **({"pitch": s["pitch"]} if s.get("pitch") is not None else {}),
                       **({"voice": {k: lv.get(k) for k in ("id", "label", "description") if lv.get(k)}} if s.get("voice") else {}),
                       **({"seed": s["seed"]} if s.get("seed") is not None else {}),
                       **({"pause": s["pause"]} if s.get("pause") is not None else {}),
                       "words": word_times(heard, start, end)})
        for f in work.glob(f"s{i}_*"):
            f.unlink(missing_ok=True)
    total = max(cursor + (0.5 if not timed else 0.0), float(payload.get("total") or 0))
    at = int(round(total * SR)) * 2
    if len(pcm) < at:
        pcm += b"\x00" * (at - len(pcm))
    raw_track = write_wav(work / "dub_raw.wav", bytes(pcm), SR)
    prog(0.93, "आवाज़ का loudness ठीक हो रहा है")
    out = work / f"dub_{lang}.m4a"
    _ff(["-i", str(raw_track), "-af", f"highpass=f=70,loudnorm=I={LOUDNESS}:TP=-1.5:LRA=11,aresample={SR}",
         "-ac", "1", "-ar", str(SR), "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)])
    raw_track.unlink(missing_ok=True)
    return {"path": out, "duration": round(total, 3), "segments": placed, "drift_max": round(drift_max, 3),
            "engine": backend.name, "cached": cached_n}


def handle_job(client, job: dict, work: Path, on_progress: ProgressFn | None = None) -> dict:
    """The whole `dub` job for any worker (CPU with TTS_LOCAL=1, or the GPU PC)."""
    p = job["payload"]
    r = build_track(p, work, on_progress)
    lang = p.get("language") or "hi"
    name = f"dub_{lang}_{job['id'][:8]}.m4a"
    final = r["path"].with_name(name)
    r["path"].rename(final)
    up = client.upload(job["id"], final, "dub", lang)
    v = p.get("voice") or {}
    meta = {"mode": p.get("mode"), "language": lang, "source_language": p.get("source_language"),
            "voice": {k: v.get(k) for k in ("id", "label", "engine", "description", "kokoro_voice", "fal_model", "fal_voice", "rp_model", "rp_voice")
                      if v.get(k) and not str(v.get(k)).startswith("data:")},
            "engine": r["engine"], "speed": p.get("speed", 1.0), "pitch": p.get("pitch", 0), "duration": r["duration"],
            "drift_max": r["drift_max"], "cached": r.get("cached", 0), "sig": p.get("sig"), "segments": r["segments"],
            "speakers": {k: {"voice": {kk: vv for kk, vv in (v.get("voice") or {}).items()
                                       if kk in ("id", "label", "engine", "description", "kokoro_voice", "kokoro_lang")},
                             "pitch": v.get("pitch", 0)} for k, v in (p.get("speakers") or {}).items()},
            "total": p.get("total"), "replace": p.get("replace")}
    return {"files": [{"kind": "dub", "path": up["path"], "mime": "audio/mp4", "label": lang, "meta": meta}]}
