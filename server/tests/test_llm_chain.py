"""AI provider chain (engine/llm.py): IOCP first, broken JSON asked once more, errors / 429 / timeouts move on to the
next provider, all failing gives None, LLM_PROVIDER still forces one, LLM_ORDER and the on/off switches, paid
providers stop at the spending limit, stats() says who answered — and the dashboard API for it.
Fake providers are local HTTP servers (stdlib http.server in a thread); nothing leaves this machine.

    python3 tests/test_llm_chain.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-llmchain-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"), "ADMIN_PASSWORD": "test-pass-123",
                   "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789", "WEB_DIST": str(Path(TMP) / "nope"),
                   "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij"})
ENVS = ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OLLAMA_URL", "OLLAMA_MODEL", "IOCP_URL", "IOCP_API_KEY", "IOCP_MODEL", "LLM_PROVIDER", "LLM_ORDER",
        "LLM_IOCP", "LLM_GEMINI", "LLM_CLAUDE", "LLM_OLLAMA", "GEMINI_BILLING", "LLM_CACHE", "SPEND_CAP_USD")
for k in ENVS:
    os.environ.pop(k, None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vividora.engine import llm, meter  # noqa: E402


class Fake:
    """A provider on 127.0.0.1. `script` = what to answer, in turn (the last one repeats):
    ("ok", obj) · ("text", raw string) · ("status", code) · ("sleep", seconds)."""

    def __init__(self, kind: str):
        self.kind, self.script, self.hits = kind, [("ok", {"from": kind})], []
        fake = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["content-length"])) or b"{}")
                fake.hits.append({"path": self.path, "body": body, "auth": self.headers.get("authorization")})
                step = fake.script[min(len(fake.hits) - 1, len(fake.script) - 1)]
                if step[0] == "status":
                    b = json.dumps({"error": {"message": "slow down"}}).encode()
                    self.send_response(step[1]); self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b)
                    return
                if step[0] == "sleep":
                    time.sleep(step[1])
                    step = ("ok", {"late": True})
                text = json.dumps(step[1], ensure_ascii=False) if step[0] == "ok" else step[1]
                reply = ({"choices": [{"message": {"role": "assistant", "content": text}}]} if fake.kind == "iocp"
                         else {"message": {"content": text}})
                b = json.dumps(reply).encode()
                try:
                    self.send_response(200); self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b)
                except OSError:
                    pass

            def log_message(self, *a):
                pass
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}"

    def reset(self, *script):
        self.script, self.hits = list(script) or [("ok", {"from": self.kind})], []


IOCP, OLLAMA = Fake("iocp"), Fake("ollama")


def setup_env(**extra) -> None:
    for k in ENVS:
        os.environ.pop(k, None)
    os.environ.update({"IOCP_URL": IOCP.url + "/", "IOCP_API_KEY": "iocp-secret-1234", "OLLAMA_URL": OLLAMA.url, "LLM_CACHE": "0", **extra})
    IOCP.reset()
    OLLAMA.reset()
    meter.configure()


def test_iocp_first_and_request_shape() -> None:
    setup_env()
    assert llm.chain() == ["iocp", "ollama"] and llm.available() == "iocp"
    assert llm.ask_json("title?", system="sys") == {"from": "iocp"}
    h = IOCP.hits[0]
    assert h["path"] == "/v1/chat/completions" and h["auth"] == "Bearer iocp-secret-1234", h
    assert h["body"]["model"] == "auto" and h["body"]["response_format"] == {"type": "json_object"}, h["body"]
    assert h["body"]["messages"][0] == {"role": "system", "content": "sys"} and h["body"]["messages"][1]["content"] == "title?"
    assert not OLLAMA.hits
    os.environ["IOCP_MODEL"] = "my-model"
    os.environ["IOCP_URL"] = IOCP.url + "/v1"                     # "/v1" written in the address is not doubled
    assert llm.ask_json("x") == {"from": "iocp"} and IOCP.hits[-1]["body"]["model"] == "my-model" and IOCP.hits[-1]["path"] == "/v1/chat/completions"
    st = llm.stats()
    assert st["last_provider"] == "iocp" and st["by_provider"]["iocp"]["ok"] >= 2 and st["chain"] == ["iocp", "ollama"]
    print("PASS iocp answers first; OpenAI-style request with Bearer key, model auto, json_object")


def test_bad_json_retry_then_fallback() -> None:
    setup_env()
    IOCP.reset(("text", "sorry, not json"), ("ok", {"second": True}))
    assert llm.ask_json("q") == {"second": True} and len(IOCP.hits) == 2 and not OLLAMA.hits      # once more on the same provider
    IOCP.reset(("text", "not json"), ("text", "still {not json"))
    assert llm.ask_json("q") == {"from": "ollama"} and len(IOCP.hits) == 2 and len(OLLAMA.hits) == 1
    st = llm.stats()
    assert st["last_provider"] == "ollama" and "JSON" in st["by_provider"]["iocp"]["last_error"], st["by_provider"]
    assert st["errors"][0]["provider"] == "iocp"
    print("PASS bad JSON: asked once more, then the next provider")


def test_429_and_timeout_fallback() -> None:
    setup_env()
    IOCP.reset(("status", 429))
    assert llm.ask_json("q") == {"from": "ollama"} and len(IOCP.hits) == 1                       # no retry on 429
    assert "429" in llm.stats()["by_provider"]["iocp"]["last_error"]
    IOCP.reset(("status", 500))
    assert llm.ask_json("q") == {"from": "ollama"} and len(IOCP.hits) == 1
    IOCP.reset(("sleep", 3))
    t0 = time.time()
    assert llm.ask_json("q", timeout=0.5) == {"from": "ollama"} and len(IOCP.hits) == 1 and time.time() - t0 < 2.9
    os.environ["IOCP_URL"] = "http://127.0.0.1:9"                                                  # nothing listening
    assert llm.ask_json("q") == {"from": "ollama"}
    print("PASS 429 / 500 / timeout / connection refused → next provider at once")


def test_all_fail_is_none() -> None:
    setup_env()
    IOCP.reset(("status", 503))
    OLLAMA.reset(("text", "nope"))
    assert llm.ask_json("q") is None
    assert len(IOCP.hits) == 1 and len(OLLAMA.hits) == 2
    assert "iocp" in llm.LAST_ERROR and "ollama" in llm.LAST_ERROR, llm.LAST_ERROR
    for k in ENVS:
        os.environ.pop(k, None)
    assert llm.chain() == [] and llm.available() is None and llm.ask_json("q") is None             # nothing configured
    print("PASS every provider failing → None with the reasons; nothing configured → None")


def test_forced_order_switches() -> None:
    setup_env(LLM_PROVIDER="ollama")
    assert llm.chain() == ["ollama"] and llm.ask_json("q") == {"from": "ollama"} and not IOCP.hits
    OLLAMA.reset(("status", 500))
    assert llm.ask_json("q") is None and not IOCP.hits                                            # forced = only that one
    setup_env(LLM_PROVIDER="claude")                                                               # forced but not configured → normal chain
    assert llm.chain() == ["iocp", "ollama"]
    setup_env(LLM_ORDER="ollama,iocp")
    assert llm.chain() == ["ollama", "iocp"] and llm.ask_json("q") == {"from": "ollama"} and not IOCP.hits
    setup_env(LLM_ORDER="ollama")
    assert llm.chain() == ["ollama"]                                                               # not listed → not used
    setup_env(LLM_IOCP="off")
    assert llm.chain() == ["ollama"] and llm.ask_json("q") == {"from": "ollama"} and not IOCP.hits
    setup_env(GEMINI_API_KEY="g", ANTHROPIC_API_KEY="a")
    assert llm.chain() == ["iocp", "gemini", "claude", "ollama"]
    os.environ["LLM_GEMINI"] = "off"
    assert llm.chain() == ["iocp", "claude", "ollama"] and llm.vision_available() == "claude"
    os.environ["LLM_PROVIDER"] = "gemini"                                                          # forcing wins over the switch (old behaviour)
    assert llm.chain() == ["gemini"]
    print("PASS LLM_PROVIDER forces one; LLM_ORDER and the on/off switches shape the chain")


def test_paid_respects_spend_limit() -> None:
    setup_env(ANTHROPIC_API_KEY="a-key", LLM_ORDER="iocp,claude,ollama")
    assert llm.paid("claude") and not llm.paid("iocp") and not llm.paid("ollama") and not llm.paid("gemini")
    os.environ["GEMINI_BILLING"] = "on"
    assert llm.paid("gemini")
    os.environ.pop("GEMINI_BILLING")
    real = llm._ask
    claude_calls = []

    def fake_ask(which, prompt, **k):
        if which == "claude":
            claude_calls.append(prompt)
            llm._FAIL = ""
            return {"from": "claude"}
        return real(which, prompt, **k)
    llm._ask = fake_ask
    try:
        IOCP.reset(("status", 429))
        sent = []
        meter.configure(sink=sent.append, left=lambda: 1.0)
        assert llm.ask_json("q") == {"from": "claude"} and len(claude_calls) == 1
        assert sent and sent[0]["service"] == "llm_claude" and sent[0]["usd"] > 0, sent           # counted as spending
        meter.configure(sink=sent.append, left=lambda: 0.0)                                       # month's limit used up
        IOCP.reset(("status", 429))
        assert llm.ask_json("q2") == {"from": "ollama"} and len(claude_calls) == 1                 # claude skipped, free one answers
        assert "खर्च" in llm.stats()["by_provider"]["claude"]["last_error"]
        n = len(sent)
        IOCP.reset()
        assert llm.ask_json("q3") == {"from": "iocp"} and len(sent) == n                           # free providers: nothing counted
    finally:
        llm._ask = real
        meter.configure()
    print("PASS Claude (paid) counted and stopped at the spending limit; IOCP / Ollama free")


def test_cache() -> None:
    setup_env()
    os.environ.pop("LLM_CACHE")
    assert llm.ask_json("cache me") == {"from": "iocp"} and len(IOCP.hits) == 1
    before = llm.stats()["saved"]
    assert llm.ask_json("cache me") == {"from": "iocp"} and len(IOCP.hits) == 1 and llm.stats()["saved"] == before + 1
    print("PASS same question twice → answered from disk")


def test_dashboard_api() -> None:
    from starlette.testclient import TestClient

    from vividora import provkeys
    from vividora.app import create_app
    setup_env()
    with TestClient(create_app()) as c:
        tok = c.post("/api/auth/login", json={"email": "admin@vividora.local", "password": "test-pass-123"}).json()["token"]
        h = {"authorization": f"Bearer {tok}"}
        r = c.get("/api/providers/llm", headers=h).json()
        assert r["chain"] == ["iocp", "ollama"] and r["can_edit"] is True and [p["name"] for p in r["providers"]] == list(llm.PROVIDERS), r
        assert "iocp-secret" not in json.dumps(r)
        r = c.post("/api/providers/llm/iocp", json={"on": False}, headers=h)
        assert r.status_code == 200 and r.json()["chain"] == ["ollama"] and os.environ["LLM_IOCP"] == "off", r.text
        assert c.post("/api/providers/llm/iocp", json={"on": "yes"}, headers=h).status_code == 422
        assert c.post("/api/providers/llm/nope", json={"on": True}, headers=h).status_code == 404
        assert c.post("/api/providers/llm/iocp", json={"on": True}, headers=h).json()["chain"] == ["iocp", "ollama"]
        assert c.put("/api/providers/LLM_ORDER", json={"value": "ollama, IOCP"}, headers=h).status_code == 200
        assert os.environ["LLM_ORDER"] == "ollama,iocp" and llm.chain() == ["ollama", "iocp"]
        assert c.put("/api/providers/LLM_ORDER", json={"value": "ollama,chatgpt"}, headers=h).status_code == 422
        assert c.put("/api/providers/LLM_ORDER", json={"value": "ollama,ollama"}, headers=h).status_code == 422
        assert c.put("/api/providers/IOCP_URL", json={"value": "iocp.example.com"}, headers=h).status_code == 422
        assert c.put("/api/providers/LLM_GEMINI", json={"value": "maybe"}, headers=h).status_code == 422
        rows = {x["env"]: x for x in c.get("/api/providers", headers=h).json()["providers"]}
        assert rows["IOCP_API_KEY"]["secret"] and rows["IOCP_API_KEY"]["shown"].endswith("1234") and "iocp-secret" not in rows["IOCP_API_KEY"]["shown"]
        assert rows["LLM_CLAUDE"]["choices"] == {"on": "चालू", "off": "बंद"} and rows["GEMINI_BILLING"]["help"]
        assert c.delete("/api/providers/LLM_ORDER", headers=h).status_code == 200 and llm.chain() == ["iocp", "ollama"]
        assert "LLM_ORDER" in provkeys.WORKER_ENVS and "IOCP_URL" in provkeys.WORKER_ENVS
    print("PASS dashboard: GET /api/providers/llm, on/off toggle, LLM_ORDER / IOCP_URL validated, key masked")


def main() -> None:
    test_iocp_first_and_request_shape()
    test_bad_json_retry_then_fallback()
    test_429_and_timeout_fallback()
    test_all_fail_is_none()
    test_forced_order_switches()
    test_paid_respects_spend_limit()
    test_cache()
    test_dashboard_api()
    print("ALL PASS")


if __name__ == "__main__":
    main()
