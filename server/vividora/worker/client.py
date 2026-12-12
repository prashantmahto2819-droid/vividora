"""HTTP client every worker uses to talk to the API. Only the standard library,
so the same file runs on the Windows GPU worker without extra packages."""

from __future__ import annotations

import json
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


class ApiClient:
    def __init__(self, base_url: str, token: str, worker: str):
        self.base = base_url.rstrip("/")
        self.token = token
        self.worker = worker

    def _req(self, method: str, path: str, data: Any = None, *, raw: bytes | Path | None = None,
             timeout: float = 60) -> Any:
        url = f"{self.base}/api{path}"
        headers = {"X-Worker-Token": self.token}
        if getattr(self, "job_id", None):
            headers["X-Job"] = self.job_id
        body: bytes | Any = None
        if raw is not None:
            headers["Content-Type"] = "application/octet-stream"
            body = raw.open("rb") if isinstance(raw, Path) else raw
        elif data is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data, ensure_ascii=False).encode()
        req = urllib.request.Request(url, data=body, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                txt = r.read().decode()
                return json.loads(txt) if txt else {}
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:500]
            raise RuntimeError(f"{method} {path} → {e.code}: {msg}") from None
        finally:
            if isinstance(raw, Path) and hasattr(body, "close"):
                body.close()

    def claim(self, kinds: list[str], info: dict | None = None) -> dict | None:
        r = self._req("POST", "/worker/claim", {"kinds": kinds, "worker": self.worker, "info": info or {}})
        _apply_env(r.get("env"))          # dashboard settings reach a waiting worker too (e.g. "transcript on fal.ai")
        return r if r.get("job") else None

    def spend(self, entry: dict) -> None:
        self._req("POST", "/worker/spend", entry)

    def heartbeat(self, job_id: str, progress: float | None = None, message: str | None = None) -> bool:
        r = self._req("POST", f"/worker/jobs/{job_id}/heartbeat",
                      {"progress": None if progress is None else int(progress), "message": message})
        return not r.get("cancelled")

    def done(self, job_id: str, result: dict) -> None:
        self._req("POST", f"/worker/jobs/{job_id}/done", {"result": result}, timeout=120)

    def failed(self, job_id: str, error: str, retry: bool = True) -> None:
        self._req("POST", f"/worker/jobs/{job_id}/failed", {"error": error, "retry": retry})

    def download(self, asset_id: str, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(f"{self.base}/api/worker/files/{asset_id}",
                                     headers={"X-Worker-Token": self.token, **({"X-Job": self.job_id} if getattr(self, "job_id", None) else {})})
        with urllib.request.urlopen(req, timeout=600) as r, dest.open("wb") as f:
            shutil.copyfileobj(r, f, 1024 * 1024)
        return dest

    def download_library(self, item_id: str, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(f"{self.base}/api/worker/library/{item_id}",
                                     headers={"X-Worker-Token": self.token, **({"X-Job": self.job_id} if getattr(self, "job_id", None) else {})})
        with urllib.request.urlopen(req, timeout=600) as r, dest.open("wb") as f:
            shutil.copyfileobj(r, f, 1024 * 1024)
        return dest

    def download_library_alpha(self, item_id: str, dest: Path) -> Path:
        """The cached person matte of a library video (cutout.py)."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(f"{self.base}/api/worker/library/{item_id}/alpha",
                                     headers={"X-Worker-Token": self.token})
        with urllib.request.urlopen(req, timeout=600) as r, dest.open("wb") as f:
            shutil.copyfileobj(r, f, 1024 * 1024)
        return dest

    def sync_kalakar_fonts(self, dest: Path) -> int:
        """Copy the Kalakar fonts built on demand (they live in the API's media folder) into this worker. Returns how many came."""
        try:
            info = self._req("GET", "/worker/fonts/kalakar", timeout=30) or {}
        except Exception:  # noqa: BLE001 — an older API: bundled fonts still work
            return 0
        dest.mkdir(parents=True, exist_ok=True)
        n = 0
        for f in info.get("files") or []:
            name = Path(str(f.get("name") or "")).name
            out = dest / name
            if not name.endswith(".ttf") or (out.exists() and out.stat().st_size == f.get("size")):
                continue
            with urllib.request.urlopen(f"{self.base}/api/fonts/f/{urllib.request.quote(name)}", timeout=120) as r, open(str(out) + ".part", "wb") as fh:
                shutil.copyfileobj(r, fh, 1024 * 1024)
            Path(str(out) + ".part").replace(out)
            n += 1
        if info.get("catalog") is not None:
            (dest / "catalog.json").write_text(json.dumps(info["catalog"], ensure_ascii=False))
        return n

    def upload(self, job_id: str, path: Path, kind: str, label: str | None = None) -> dict:
        q = f"kind={kind}&name={urllib.request.quote(path.name)}"
        if label:
            q += f"&label={urllib.request.quote(label)}"
        return self._req("PUT", f"/worker/jobs/{job_id}/upload?{q}", raw=path, timeout=3600)


_env_base: dict[str, str | None] = {}


def _apply_env(env: dict | None) -> None:
    """Service keys saved in the dashboard reach this process with every job: set them; one that was removed there goes
    back to what this worker's own .env had."""
    import os
    if not isinstance(env, dict):
        return
    for k, v in (env.get("set") or {}).items():
        if isinstance(k, str) and isinstance(v, str) and k.isupper():
            _env_base.setdefault(k, os.environ.get(k))
            os.environ[k] = v
    for k in env.get("unset") or []:
        if k in _env_base:
            old = _env_base.pop(k)
            if old is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = old


def run_loop(client: ApiClient, kinds: list[str], handler, *, poll: float = 3.0, info: dict | None = None,
             once: bool = False) -> None:
    """Claim → handle → report, forever. `handler(client, job, project, assets)` returns the result dict."""
    import logging
    log = logging.getLogger("vividora.worker")
    log.info("worker %s ready for %s", client.worker, kinds() if callable(kinds) else kinds)
    while True:
        try:
            claimed = client.claim(kinds() if callable(kinds) else kinds, info)
        except Exception as e:  # API down — wait and try again
            log.warning("API से संपर्क नहीं: %s", e)
            time.sleep(min(60, poll * 5))
            continue
        if not claimed:
            if once:
                return
            time.sleep(poll)
            continue
        job = claimed["job"]
        log.info("job %s %s (project %s)", job["id"], job["kind"], job["project_id"])
        client.job_id = job["id"]  # file downloads are scoped to this job's workspace on the server
        _apply_env(claimed.get("env"))
        try:  # paid calls made while this job runs are counted on the server, against the month's limit
            from ..engine import meter as _meter
            _budget = claimed.get("spend_left")
            _meter.configure(sink=client.spend, left=(lambda b=_budget: b))
        except Exception:  # noqa: BLE001 — a GPU-only worker has no engine package
            pass
        llm_before = 0
        try:  # plan quota: the worker's own AI calls stop when the workspace's credits are gone
            from ..engine import llm as _llm
            _llm.BUDGET = int((claimed.get("quota") or {}).get("ai_credits", 10**9))
            llm_before = _llm.stats().get("calls", 0)
        except Exception:  # noqa: BLE001
            _llm = None
        import threading
        stop = threading.Event()
        try:
            from ..engine import ffmpeg as _ff  # cancel registry (CPU worker); the GPU worker has no engine package
        except Exception:  # noqa: BLE001
            _ff = None
        if _ff:
            _ff.reset_cancel()

        def _keepalive():  # long steps (Whisper, TTS, big renders) may not report progress for minutes;
            # the heartbeat also brings back "cancelled" — then every child process is killed at once
            while not stop.wait(10 if _ff else 45):
                try:
                    alive = client.heartbeat(job["id"])
                except Exception:  # noqa: BLE001
                    continue
                if not alive and _ff and not _ff.CANCEL.is_set():
                    n = _ff.cancel_all()
                    log.info("job %s cancelled by the creator — %d process(es) stopped", job["id"], n)
        threading.Thread(target=_keepalive, daemon=True).start()
        try:
            result = handler(client, job, claimed["project"], claimed["assets"])
            if _llm is not None and isinstance(result, dict):
                try:
                    result["llm_calls"] = max(0, _llm.stats().get("calls", 0) - llm_before)
                except Exception:  # noqa: BLE001
                    pass
            if _ff and _ff.CANCEL.is_set():
                log.info("job %s was cancelled — result dropped", job["id"])
            else:
                client.done(job["id"], result)
                log.info("job %s done", job["id"])
        except Exception as e:
            if _ff and _ff.CANCEL.is_set():
                log.info("job %s cancelled (%s)", job["id"], type(e).__name__)
            else:
                import traceback
                err = f"{type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}"
                log.error("job %s failed: %s", job["id"], e)
                try:
                    client.failed(job["id"], err, retry=not isinstance(e, ValueError) and not getattr(e, "no_retry", False))
                except Exception as e2:
                    log.error("could not report failure: %s", e2)
        stop.set()
        client.job_id = None
        if _ff:
            _ff.reset_cancel()
        if once:
            return
