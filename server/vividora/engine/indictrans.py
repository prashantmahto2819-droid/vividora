"""IndicTrans2 (AI4Bharat, MIT) — Hindi ↔ English translation on this server's CPU, no API key, no per-use cost.

Optional: the Docker image installs it only with WITH_INDICTRANS=1 (CPU PyTorch + transformers + IndicTransToolkit,
~2–3 GB with the two distilled 200M models, downloaded once from Hugging Face into MODELS_DIR/hf).

    available()                         → True when the packages are installed
    translate(texts, src="en", dst="hi") → list of translations (same order)

Used by dubbing when TRANSLATE_ENGINE=indictrans, or automatically when no Gemini / Claude key is set
(engine/dub.translate), and by POST /api/aitools/translate.
"""
from __future__ import annotations

import os
import threading
from functools import lru_cache

MODELS = {("en", "hi"): "ai4bharat/indictrans2-en-indic-dist-200M", ("hi", "en"): "ai4bharat/indictrans2-indic-en-dist-200M"}
CODES = {"en": "eng_Latn", "hi": "hin_Deva"}
_lock = threading.Lock()


@lru_cache(maxsize=1)
def available() -> bool:
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
        _processor_cls()
        return True
    except Exception:  # noqa: BLE001
        return False


def _processor_cls():
    try:
        from IndicTransToolkit.processor import IndicProcessor  # older releases
    except ImportError:
        from IndicTransToolkit import IndicProcessor
    return IndicProcessor


def _cache_dir() -> str:
    from .photoai import models_dir
    d = models_dir() / "hf"
    d.mkdir(parents=True, exist_ok=True)
    return str(d)


_loaded: dict = {}


def _model(src: str, dst: str):
    key = (src, dst)
    with _lock:
        if key not in _loaded:
            import torch
            from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
            torch.set_num_threads(max(1, int(os.getenv("INDICTRANS_THREADS") or min(8, os.cpu_count() or 4))))
            name = MODELS[key]
            tok = AutoTokenizer.from_pretrained(name, trust_remote_code=True, cache_dir=_cache_dir())
            mdl = AutoModelForSeq2SeqLM.from_pretrained(name, trust_remote_code=True, cache_dir=_cache_dir())
            mdl.eval()
            _loaded[key] = (tok, mdl, _processor_cls()(inference=True))
        return _loaded[key]


def translate(texts: list[str], src: str = "en", dst: str = "hi", *, batch: int = 8, beams: int = 4) -> list[str]:
    if (src, dst) not in MODELS:
        raise ValueError(f"IndicTrans2: {src}→{dst} नहीं (सिर्फ़ hi↔en)")
    if not available():
        raise RuntimeError("IndicTrans2 इस server पर नहीं है — .env में WITH_INDICTRANS=1 करके image दोबारा build करें (docs/ai-tools.md)")
    import torch
    tok, mdl, ip = _model(src, dst)
    out: list[str] = []
    items = [str(t or "").strip() for t in texts]
    for i in range(0, len(items), batch):
        chunk = items[i:i + batch]
        idx = [j for j, t in enumerate(chunk) if t]
        res = [""] * len(chunk)
        if idx:
            pre = ip.preprocess_batch([chunk[j] for j in idx], src_lang=CODES[src], tgt_lang=CODES[dst])
            enc = tok(pre, truncation=True, padding="longest", return_tensors="pt", return_attention_mask=True)
            with torch.no_grad():
                gen = mdl.generate(**enc, use_cache=True, min_length=0, max_length=256, num_beams=beams, num_return_sequences=1)
            dec = tok.batch_decode(gen, skip_special_tokens=True, clean_up_tokenization_spaces=True)
            post = ip.postprocess_batch(dec, lang=CODES[dst])
            for j, t in zip(idx, post):
                res[j] = t.strip()
        out += res
    return out
