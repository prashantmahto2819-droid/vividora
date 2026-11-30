"""Tiny LLM client (stdlib only) with an ordered fallback chain of providers.

Providers (only those configured take part):
  iocp   — the owner's own AI studio, OpenAI-compatible: IOCP_URL (+ IOCP_API_KEY, IOCP_MODEL default "auto")
  gemini — GEMINI_API_KEY (GEMINI_MODEL optional). Free tier unless GEMINI_BILLING=on (then counted as paid)
  claude — ANTHROPIC_API_KEY (ANTHROPIC_MODEL) — paid
  ollama — OLLAMA_URL (e.g. http://host.docker.internal:11434), OLLAMA_MODEL (default qwen2.5:7b) — free, own machine

Default order iocp → gemini → claude → ollama; LLM_ORDER="gemini,iocp" picks the order (and only those listed);
LLM_IOCP / LLM_GEMINI / LLM_CLAUDE / LLM_OLLAMA = off switch one off (dashboard: API & Keys). LLM_PROVIDER=<name>
forces one (old behaviour, wins over order and switches when that provider is configured).

Each call asks for JSON. A provider that answers with broken JSON is asked once more; an error / timeout / 429 moves
on to the next one at once. Paid providers respect the month's spending limit (spend.py via engine/meter.py).
Returns the parsed object, or None when nothing is configured or every provider failed — callers always have a
heuristic fallback, so the product works offline too. stats() tells the dashboard who answered and what failed.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

PROVIDERS = ("iocp", "gemini", "claude", "ollama")
SWITCH_ENV = {p: f"LLM_{p.upper()}" for p in PROVIDERS}
VISION = ("gemini", "claude")       # providers that can look at pictures (ask_json_images)


def configured(which: str) -> bool:
    if which == "iocp":
        return bool((os.getenv("IOCP_URL") or "").strip())
    if which == "gemini":
        return bool(os.getenv("GEMINI_API_KEY"))
    if which == "claude":
        return bool(os.getenv("ANTHROPIC_API_KEY"))
    if which == "ollama":
        return bool((os.getenv("OLLAMA_URL") or "").strip())
    return False


def enabled(which: str) -> bool:
    """The dashboard switch LLM_<NAME>: anything but off / 0 / no / false counts as on (default on)."""
    return (os.getenv(SWITCH_ENV.get(which, "")) or "on").strip().lower() not in ("off", "0", "no", "false")


def paid(which: str) -> bool:
    if which == "claude":
        return True
    if which == "gemini":
        return (os.getenv("GEMINI_BILLING") or "off").strip().lower() in ("on", "1", "yes", "true")
    return False     # iocp (own studio), gemini free tier, ollama (own machine)


def order() -> list[str]:
    """LLM_ORDER (unknown names ignored, duplicates dropped); empty → the default order."""
    raw = [x.strip().lower() for x in (os.getenv("LLM_ORDER") or "").split(",")]
    out: list[str] = []
    for x in raw:
        if x in PROVIDERS and x not in out:
            out.append(x)
    return out or list(PROVIDERS)


def forced() -> str | None:
    f = (os.getenv("LLM_PROVIDER") or "").strip().lower()
    return f if f in PROVIDERS and configured(f) else None


def chain() -> list[str]:
    """The providers ask_json tries, in order."""
    f = forced()
    if f:
        return [f]
    return [p for p in order() if configured(p) and enabled(p)]


def available() -> str | None:
    c = chain()
    return c[0] if c else None


def vision_available() -> str | None:
    """First provider in the chain that can see pictures."""
    return next((p for p in chain() if p in VISION), None)


def _extract_json(text: str):
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0] or [0])
    try:
        return json.loads(text[start:])
    except json.JSONDecodeError:
        return None


def _cache_dir() -> Path:
    d = Path(os.getenv("DATA_ROOT", "./data")).resolve() / "cache" / "llm"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _model(which: str) -> str:
    if which == "ollama":
        return os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
    if which == "iocp":
        return (os.getenv("IOCP_MODEL") or "").strip() or "auto"
    return _gemini_model() if which == "gemini" else os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5")


def _load_stats() -> dict:
    f = _cache_dir() / "_stats.json"
    try:
        st = json.loads(f.read_text()) if f.exists() else {}
    except (ValueError, OSError):
        st = {}
    return st if isinstance(st, dict) else {}


def _save_stats(st: dict) -> None:
    try:
        (_cache_dir() / "_stats.json").write_text(json.dumps(st, ensure_ascii=False))
    except OSError:
        pass


def _stat(key: str) -> None:
    st = _load_stats()
    st[key] = st.get(key, 0) + 1
    _save_stats(st)


def _note(which: str, ok: bool, error: str = "") -> None:
    """Per provider: answers, failures, the last error; the provider that answered last; the last 10 errors."""
    st = _load_stats()
    bp = st.setdefault("by_provider", {})
    p = bp.setdefault(which, {"ok": 0, "fail": 0, "last_error": "", "last_ok": None, "last_fail": None})
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if ok:
        p["ok"] = p.get("ok", 0) + 1
        p["last_ok"] = now
        st["last_provider"] = which
        st["last_provider_at"] = now
    else:
        p["fail"] = p.get("fail", 0) + 1
        p["last_error"] = error[:200]
        p["last_fail"] = now
        st["errors"] = ([{"provider": which, "error": error[:200], "at": now}] + list(st.get("errors") or []))[:10]
    _save_stats(st)


def stats() -> dict:
    st = _load_stats()
    return {"provider": available(), "chain": chain(), "order": order(), "forced": forced(),
            "calls": st.get("calls", 0), "saved": st.get("hits", 0), "last_error": LAST_ERROR,
            "last_provider": st.get("last_provider"), "last_provider_at": st.get("last_provider_at"),
            "by_provider": st.get("by_provider") or {}, "errors": st.get("errors") or [],
            "providers": [{"name": p, "configured": configured(p), "enabled": enabled(p), "paid": paid(p),
                           "switch": SWITCH_ENV[p], "in_chain": p in chain(), "model": _model_shown(p)} for p in PROVIDERS]}


def _model_shown(which: str) -> str:
    """The model name for the dashboard — never makes a network call."""
    if not configured(which):
        return ""
    if which != "gemini":
        return _model(which)
    env = os.getenv("GEMINI_MODEL", "").strip()
    if env:
        return env
    try:
        f = _cache_dir() / "_gemini_model.txt"
        return (f.read_text().strip() if f.exists() else "") or "auto"
    except OSError:
        return "auto"


def _meter_service(which: str) -> str:
    return f"llm_{which}"


def _spend_ok(which: str) -> bool:
    """Paid provider: is the month's limit still open? Free ones always are."""
    if not paid(which):
        return True
    try:
        from . import meter
        meter.check(_meter_service(which))
        return True
    except Exception as e:  # noqa: BLE001 — SpendCap
        _note(which, False, str(e))
        return False


def _spend_add(which: str, what: str) -> None:
    if not paid(which):
        return
    try:
        from . import meter
        meter.add(_meter_service(which), what, 1)
    except Exception:  # noqa: BLE001
        pass


def _cache_key(which: str, system: str, max_tokens: int, prompt: str) -> str:
    return hashlib.sha256(f"{which}|{_model(which)}|{system}|{max_tokens}|{prompt}".encode()).hexdigest()[:32]


def ask_json(prompt: str, *, system: str = "", max_tokens: int = 2048, timeout: float = 90, cache: bool = True):
    """Same question twice → answered from disk, no new credit spent (set LLM_CACHE=0 to disable).
    Tries the chain in order; see the module docstring for retry / fallback rules."""
    global LAST_ERROR, _FAIL
    providers = chain()
    if not providers:
        return None
    use_cache = cache and os.getenv("LLM_CACHE", "1") != "0"
    if use_cache:
        for which in providers:
            cf = _cache_dir() / f"{_cache_key(which, system, max_tokens, prompt)}.json"
            if cf.exists():
                try:
                    res = json.loads(cf.read_text())
                    _stat("hits")
                    return res
                except (ValueError, OSError):
                    pass
    if not _gate():
        return None
    errors: list[str] = []
    res = None
    for which in providers:
        if not _spend_ok(which):
            errors.append(f"{which}: खर्च-सीमा")
            continue
        for attempt in (1, 2):
            _FAIL = ""
            res = _ask(which, prompt, system=system, max_tokens=max_tokens, timeout=timeout)
            _stat("attempts")
            if _FAIL in ("", "json"):
                _spend_add(which, f"AI ({which})")       # the provider answered (maybe badly) → it was billed
            if res is not None:
                break
            err = LAST_ERROR or f"AI ({which}): जवाब JSON नहीं था"
            _note(which, False, err)
            errors.append(err)
            if not (_FAIL == "json" and attempt == 1):
                break                                     # error / timeout / 429 → next provider; bad JSON → once more
        if res is not None:
            _note(which, True)
            LAST_ERROR = ""
            break
    _stat("calls")
    _count()
    if res is None:
        LAST_ERROR = " · ".join(errors[-3:])[:300] or LAST_ERROR
        return None
    if use_cache:
        try:
            (_cache_dir() / f"{_cache_key(which, system, max_tokens, prompt)}.json").write_text(json.dumps(res, ensure_ascii=False))
        except OSError:
            pass
    return res


def ask_json_images(prompt: str, images: list[bytes], *, system: str = "", max_tokens: int = 1500, timeout: float = 90, cache: bool = True, http=None):
    """A question about pictures (JPEG bytes, in order) → JSON. Gemini and Anthropic can see; with Ollama / no key → None.
    Cached like ask_json (the pictures are part of the key). `http(url, body, headers) -> dict` is for tests."""
    global LAST_ERROR
    which = vision_available()
    if which is None or not images:
        return None
    import base64
    h = hashlib.sha256()
    for im in images:
        h.update(hashlib.sha256(im).digest())
    key = hashlib.sha256(f"img|{which}|{_model(which)}|{system}|{max_tokens}|{prompt}|{h.hexdigest()}".encode()).hexdigest()[:32]
    cf = _cache_dir() / f"{key}.json"
    use_cache = cache and os.getenv("LLM_CACHE", "1") != "0"
    if use_cache and cf.exists():
        try:
            _stat("hits")
            return json.loads(cf.read_text())
        except ValueError:
            pass
    if not _gate() or not _spend_ok(which):
        return None

    def post(url: str, body: dict, headers: dict) -> dict:
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json", **headers})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    post = http or post
    b64 = [base64.b64encode(im).decode() for im in images]
    try:
        if which == "gemini":
            parts = [{"text": prompt}] + [{"inline_data": {"mime_type": "image/jpeg", "data": x}} for x in b64]
            body = {"contents": [{"role": "user", "parts": parts}],
                    "generationConfig": {"temperature": 0.2, "maxOutputTokens": max_tokens, "responseMimeType": "application/json"}}
            if system:
                body["systemInstruction"] = {"parts": [{"text": system}]}
            data = post(f"https://generativelanguage.googleapis.com/v1beta/models/{_gemini_model()}:generateContent?key={os.environ['GEMINI_API_KEY']}", body, {})
            text = "".join(p_.get("text", "") for p_ in data["candidates"][0]["content"]["parts"])
        else:
            content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": x}} for x in b64] + [{"type": "text", "text": prompt}]
            data = post("https://api.anthropic.com/v1/messages",
                        {"model": os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5"), "max_tokens": max_tokens, "system": system or "Reply with JSON only.",
                         "messages": [{"role": "user", "content": content}]},
                        {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
            text = "".join(p_.get("text", "") for p_ in data.get("content", []))
        res = _extract_json(text)
        LAST_ERROR = ""
    except urllib.error.HTTPError as e:
        LAST_ERROR = f"AI ({which}) HTTP {e.code}"
        _note(which, False, LAST_ERROR)
        return None
    except Exception as e:  # noqa: BLE001
        LAST_ERROR = f"AI ({which}): {str(e)[:160]}"
        _note(which, False, LAST_ERROR)
        return None
    _stat("calls")
    _count()
    _spend_add(which, f"AI ({which}) — तस्वीरें")
    _note(which, res is not None, "" if res is not None else f"AI ({which}): जवाब JSON नहीं था")
    if use_cache and res is not None:
        try:
            cf.write_text(json.dumps(res, ensure_ascii=False))
        except OSError:
            pass
    return res


LAST_ERROR = ""   # shown in the UI when AI falls back to templates
_FAIL = ""        # why the last _ask returned None: "json" (answer was not JSON), "http", "network"
BUDGET = 10**9    # worker: AI calls allowed for the current job's workspace (set from the claim); API: via saas


def _gate() -> bool:
    global LAST_ERROR
    try:
        from .. import saas
        if not saas.llm_gate():
            LAST_ERROR = "AI credits इस महीने के पूरे हो गए — plan बढ़ाएँ"
            return False
    except Exception:  # noqa: BLE001 — worker process without DB access: use the claim-time budget
        pass
    if BUDGET <= 0:
        LAST_ERROR = "AI credits इस महीने के पूरे हो गए — plan बढ़ाएँ"
        return False
    return True


def _count() -> None:
    global BUDGET
    BUDGET -= 1
    try:
        from .. import saas
        saas.llm_count(1)
    except Exception:  # noqa: BLE001
        pass


def _gemini_models_auto() -> str | None:
    """Google retires models regularly ("no longer available to new users"). Ask the API which
    models this key can use and pick the newest stable Flash; remembered on disk."""
    f = _cache_dir() / "_gemini_model.txt"
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key={os.environ['GEMINI_API_KEY']}"
        with urllib.request.urlopen(url, timeout=20) as r:
            data = json.loads(r.read().decode())
    except Exception:  # noqa: BLE001
        return None
    best, best_key = None, None
    for m in data.get("models") or []:
        name = str(m.get("name", "")).split("/")[-1]
        if "generateContent" not in (m.get("supportedGenerationMethods") or []) or "flash" not in name:
            continue
        if any(x in name for x in ("image", "tts", "audio", "live", "thinking", "embed", "8b")):
            continue
        ver = re.findall(r"gemini-(\d+(?:\.\d+)?)", name)
        v = float(ver[0]) if ver else 0.0
        key = (v, "lite" not in name, "preview" not in name and "exp" not in name, -len(name))
        if best_key is None or key > best_key:
            best, best_key = name, key
    if best:
        try:
            f.write_text(best)
        except OSError:
            pass
    return best


def _gemini_model() -> str:
    env = os.getenv("GEMINI_MODEL", "").strip()
    if env:
        return env
    f = _cache_dir() / "_gemini_model.txt"
    try:
        if f.exists() and f.read_text().strip():
            return f.read_text().strip()
    except OSError:
        pass
    return _gemini_models_auto() or "gemini-flash-latest"


def _gemini_call(model: str, prompt: str, system: str, max_tokens: int, timeout: float) -> str:
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
           f"?key={os.environ['GEMINI_API_KEY']}")
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.4, "maxOutputTokens": max_tokens,
                                 "responseMimeType": "application/json"}}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode())
    return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])


def _iocp_call(prompt: str, system: str, max_tokens: int, timeout: float) -> str:
    """The owner's AI studio: OpenAI-compatible POST {IOCP_URL}/v1/chat/completions."""
    base = os.environ["IOCP_URL"].strip().rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    body = {"model": _model("iocp"), "max_tokens": max_tokens, "temperature": 0.4,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system or "Reply with JSON only."}, {"role": "user", "content": prompt}]}
    headers = {"Content-Type": "application/json"}
    key = (os.getenv("IOCP_API_KEY") or "").strip()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(base + "/v1/chat/completions", data=json.dumps(body).encode(), method="POST", headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode())
    msg = (data.get("choices") or [{}])[0].get("message") or {}
    content = msg.get("content", "")
    if isinstance(content, list):          # some servers send content parts
        content = "".join(str(c.get("text", "")) for c in content if isinstance(c, dict))
    return str(content or "")


def _ask(which: str, prompt: str, *, system: str, max_tokens: int, timeout: float):
    """One attempt on one provider → parsed JSON or None (then LAST_ERROR and _FAIL say why)."""
    global LAST_ERROR, _FAIL
    _FAIL = ""
    try:
        if which == "iocp":
            text = _iocp_call(prompt, system, max_tokens, timeout)
        elif which == "gemini":
            model = _gemini_model()
            try:
                text = _gemini_call(model, prompt, system, max_tokens, timeout)
            except urllib.error.HTTPError as e:
                if e.code not in (400, 404):
                    raise
                # model retired / renamed → find a current one and retry once
                (_cache_dir() / "_gemini_model.txt").unlink(missing_ok=True)
                alt = _gemini_models_auto()
                if not alt or alt == model:
                    raise
                text = _gemini_call(alt, prompt, system, max_tokens, timeout)
        elif which == "ollama":
            body = {"model": _model("ollama"), "stream": False, "format": "json",
                    "messages": [{"role": "system", "content": system or "Reply with JSON only."}, {"role": "user", "content": prompt}],
                    "options": {"num_predict": max_tokens, "temperature": 0.7}}
            url = os.environ["OLLAMA_URL"].strip().rstrip("/") + "/api/chat"
            req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=max(timeout, 300)) as r:  # a local 7B model on CPU is slow
                data = json.loads(r.read().decode())
            text = (data.get("message") or {}).get("content", "")
        else:
            model = os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5")
            body = {"model": model, "max_tokens": max_tokens, "system": system or "Reply with JSON only.",
                    "messages": [{"role": "user", "content": prompt}]}
            req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                         method="POST", headers={"Content-Type": "application/json",
                                                                 "x-api-key": os.environ["ANTHROPIC_API_KEY"],
                                                                 "anthropic-version": "2023-06-01"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode())
            text = "".join(p.get("text", "") for p in data.get("content", []))
        res = _extract_json(text)
        if res is None:
            _FAIL = "json"
            LAST_ERROR = f"AI ({which}): जवाब JSON नहीं था"
        else:
            LAST_ERROR = ""
        return res
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode()).get("error", {})
            msg = err.get("message", "") if isinstance(err, dict) else str(err)
        except Exception:  # noqa: BLE001
            msg = ""
        _FAIL = "http"
        LAST_ERROR = f"AI ({which}) HTTP {e.code}" + (f": {msg[:160]}" if msg else "")
        return None
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        _FAIL = "network"
        LAST_ERROR = f"AI ({which}): {str(e)[:160]}"
        return None
    except (KeyError, IndexError, ValueError, TypeError, AttributeError) as e:
        _FAIL = "json"           # the reply came but was not in the expected shape
        LAST_ERROR = f"AI ({which}): {str(e)[:160]}"
        return None
