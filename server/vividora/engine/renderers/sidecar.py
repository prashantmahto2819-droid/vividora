"""HTTP client for the Node render sidecar (render-service/, docker compose service `render`).

    POST {RENDER_SERVICE_URL}/render     {engine, scene}      → 202 {id, status}
    GET  {RENDER_SERVICE_URL}/jobs/{id}                       → {id, status: queued|running|done|failed|cancelled,
                                                                 progress 0..1, message, output, error}
    GET  {RENDER_SERVICE_URL}/jobs/{id}/file                  → the mp4
    DELETE {RENDER_SERVICE_URL}/jobs/{id}                     → cancel
    GET  {RENDER_SERVICE_URL}/health                          → {ok, engines: {revideo: bool, remotion: bool}}

Standard library only (urllib). Same habits as the worker: progress callback (0..1, label), a cancel from the
editor (engine/ffmpeg.CANCEL) stops the wait and cancels the sidecar job, a hard timeout, and a few network
blips are tolerated while polling (the sidecar may restart).
"""

from __future__ import annotations

import json
import os
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path

from .. import ffmpeg
from .base import EngineUnavailable, ProgressFn, RenderError, env_float

DONE, FAILED, CANCELLED = "done", "failed", "cancelled"


def service_url() -> str:
    return (os.getenv("RENDER_SERVICE_URL") or "").strip().rstrip("/")


class SidecarClient:
    def __init__(self, url: str | None = None, token: str | None = None, *, timeout_s: float | None = None,
                 poll_s: float | None = None, http_timeout_s: float = 20.0, max_blips: int = 5):
        self.url = (url if url is not None else service_url()).rstrip("/")
        self.token = token if token is not None else (os.getenv("RENDER_SERVICE_TOKEN") or "")
        self.timeout_s = timeout_s if timeout_s is not None else env_float("RENDER_TIMEOUT_S", 1800.0)
        self.poll_s = poll_s if poll_s is not None else env_float("RENDER_POLL_S", 2.0)
        self.http_timeout_s = http_timeout_s
        self.max_blips = max_blips

    # ---- low level
    def _req(self, method: str, path: str, data: dict | None = None, timeout: float | None = None):
        if not self.url:
            raise EngineUnavailable("RENDER_SERVICE_URL सेट नहीं है — render sidecar चालू नहीं "
                                    "(render sidecar is not configured)")
        body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
        req = urllib.request.Request(self.url + path, data=body, method=method)
        req.add_header("Accept", "application/json")
        if body is not None:
            req.add_header("Content-Type", "application/json; charset=utf-8")
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        return urllib.request.urlopen(req, timeout=timeout or self.http_timeout_s)  # noqa: S310 — our own sidecar

    def _json(self, method: str, path: str, data: dict | None = None, timeout: float | None = None) -> dict:
        try:
            with self._req(method, path, data, timeout) as r:
                return json.loads(r.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read().decode("utf-8") or "{}").get("error") or e.reason
            except (ValueError, OSError):
                detail = e.reason
            err = RenderError(f"render sidecar ने मना किया (HTTP {e.code}): {detail}")
            err.status = e.code
            raise err from None
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
            raise EngineUnavailable(f"render sidecar से जुड़ नहीं पाए ({self.url}): {getattr(e, 'reason', e)} "
                                    "(render sidecar not reachable)") from None

    # ---- API
    def health(self) -> dict:
        return self._json("GET", "/health", timeout=4)

    def submit(self, engine: str, doc: dict) -> str:
        res = self._json("POST", "/render", {"engine": engine, "scene": doc})
        jid = res.get("id")
        if not jid:
            raise RenderError("render sidecar ने job id नहीं दी (no job id from sidecar)")
        return str(jid)

    def status(self, job_id: str) -> dict:
        return self._json("GET", f"/jobs/{job_id}")

    def cancel(self, job_id: str) -> None:
        try:
            self._json("DELETE", f"/jobs/{job_id}", timeout=5)
        except RenderError:
            pass

    def download(self, job_id: str, out: Path) -> Path:
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(out.suffix + ".part")
        try:
            with self._req("GET", f"/jobs/{job_id}/file", timeout=120) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
        except urllib.error.HTTPError as e:
            raise RenderError(f"बनी हुई video download नहीं हुई (HTTP {e.code}) (download failed)") from None
        except (urllib.error.URLError, OSError) as e:
            raise RenderError(f"बनी हुई video download नहीं हुई: {e} (download failed)") from None
        tmp.replace(out)
        return out

    def wait(self, job_id: str, on_progress: ProgressFn | None = None, label: str = "render") -> dict:
        start, blips = time.monotonic(), 0
        last = -1.0
        while True:
            try:
                ffmpeg.check_cancel()
            except ffmpeg.Cancelled:
                self.cancel(job_id)
                raise
            if time.monotonic() - start > self.timeout_s:
                self.cancel(job_id)
                raise RenderError(f"render {int(self.timeout_s)} सेकंड में पूरा नहीं हुआ — रोक दिया "
                                  f"(render timed out after {int(self.timeout_s)}s)")
            try:
                st = self.status(job_id)
                blips = 0
            except EngineUnavailable:
                blips += 1
                if blips > self.max_blips:
                    raise RenderError("render sidecar बीच में बंद हो गया (render sidecar went away)") from None
                time.sleep(self.poll_s)
                continue
            s = st.get("status")
            p = float(st.get("progress") or 0)
            if on_progress and p - last >= 0.01:
                last = p
                on_progress(min(0.97, p * 0.97), st.get("message") or label)
            if s == DONE:
                return st
            if s == FAILED:
                raise RenderError(f"{label} fail हुआ: {st.get('error') or 'unknown error'}")
            if s == CANCELLED:
                raise ffmpeg.Cancelled("रद्द किया")
            time.sleep(self.poll_s)

    def run(self, engine: str, doc: dict, out: Path, on_progress: ProgressFn | None = None) -> Path:
        """Submit, wait, then bring the mp4 to `out` (copied when the shared volume is visible here, else downloaded)."""
        job_id = self.submit(engine, doc)
        st = self.wait(job_id, on_progress, label=f"{engine} render")
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        src = Path(st.get("output") or "")
        if st.get("output") and src.is_file():
            if src.resolve() != out.resolve():
                shutil.copy2(src, out)
        else:
            self.download(job_id, out)
        if on_progress:
            on_progress(1.0, f"{engine} render")
        return out
