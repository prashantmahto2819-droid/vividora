"""IndicTrans2 wiring (engine/indictrans, dub.translate fallback, POST /api/aitools/translate) with stand-in
torch / transformers / IndicTransToolkit modules — the real models need WITH_INDICTRANS=1 and a download.

    cd server && python3 tests/test_indictrans.py
"""
from __future__ import annotations

import os
import sys
import tempfile
import types
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-it-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"), "ADMIN_PASSWORD": "test-pass-123",
                   "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789", "WEB_DIST": str(Path(TMP) / "nope"),
                   "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij", "MODELS_DIR": str(Path(TMP) / "models"),
                   "GEMINI_API_KEY": "", "ANTHROPIC_API_KEY": ""})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

CALLS = []
DICT = {"Hello friends": "नमस्ते दोस्तों", "Hello friends.": "नमस्ते दोस्तों।", "Welcome to my channel": "मेरे चैनल में आपका स्वागत है", "नमस्ते": "Hello"}


class _NoGrad:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


torch = types.ModuleType("torch")
torch.no_grad = lambda: _NoGrad()
torch.set_num_threads = lambda n: None
tf = types.ModuleType("transformers")


class Tok:
    @classmethod
    def from_pretrained(cls, name, **kw):
        CALLS.append(("tok", name, kw.get("trust_remote_code")))
        return cls()

    def __call__(self, batch, **kw):
        return {"input_ids": list(batch)}

    def batch_decode(self, gen, **kw):
        return list(gen)


class Mdl:
    @classmethod
    def from_pretrained(cls, name, **kw):
        CALLS.append(("model", name))
        return cls()

    def eval(self):
        return self

    def generate(self, input_ids, **kw):
        return [DICT.get(s.split("|", 2)[-1], s.upper()) for s in input_ids]


tf.AutoTokenizer, tf.AutoModelForSeq2SeqLM = Tok, Mdl
itk = types.ModuleType("IndicTransToolkit")


class IP:
    def __init__(self, inference=True):
        pass

    def preprocess_batch(self, xs, src_lang, tgt_lang):
        CALLS.append(("pre", src_lang, tgt_lang))
        return [f"{src_lang}|{tgt_lang}|{x}" for x in xs]

    def postprocess_batch(self, xs, lang):
        return [x + " " for x in xs]


itk.IndicProcessor = IP
sys.modules.update({"torch": torch, "transformers": tf, "IndicTransToolkit": itk})

from vividora.engine import dub, indictrans  # noqa: E402


def main():
    assert indictrans.available()
    out = indictrans.translate(["Hello friends", "", "Welcome to my channel"], "en", "hi")
    assert out == ["नमस्ते दोस्तों", "", "मेरे चैनल में आपका स्वागत है"], out
    assert ("pre", "eng_Latn", "hin_Deva") in CALLS and ("model", "ai4bharat/indictrans2-en-indic-dist-200M") in CALLS
    assert indictrans.translate(["नमस्ते"], "hi", "en") == ["Hello"]
    try:
        indictrans.translate(["x"], "hi", "ta")
        raise AssertionError("hi→ta accepted")
    except ValueError:
        pass
    # dubbing without any LLM key falls back to IndicTrans2
    lines = [{"text": "Hello friends", "start": 0, "end": 1.5}, {"text": "Welcome to my channel", "start": 1.6, "end": 3}]
    got = dub.translate(lines, "en", "hi")
    assert [g["text"] for g in got] == ["नमस्ते दोस्तों", "मेरे चैनल में आपका स्वागत है"] and got[0]["source"] == "Hello friends"
    # the API
    from starlette.testclient import TestClient
    from vividora.app import create_app
    with TestClient(create_app()) as c:
        h = {"authorization": "Bearer " + c.post("/api/auth/login", json={"email": "admin@vividora.local", "password": "test-pass-123"}).json()["token"]}
        assert c.get("/api/aitools", headers=h).json()["translate"]["indictrans"] is True
        r = c.post("/api/aitools/translate", headers=h, json={"text": "Hello friends. Welcome to my channel", "src": "en", "dst": "hi"})
        assert r.status_code == 200 and r.json()["text"] == "नमस्ते दोस्तों। मेरे चैनल में आपका स्वागत है", r.text
        assert c.post("/api/aitools/translate", headers=h, json={"text": ""}).status_code == 422
    print("ALL PASS IndicTrans2 wiring (engine, dub fallback, API)")


if __name__ == "__main__":
    main()
