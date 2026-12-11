"""Preview proxies for heavy Library videos (4K, high bitrate, HEVC) — so the editor scrubs and plays smoothly.

The editor's preview uses the proxy; every render still uses the original file. One proxy is made at a time, in the
background, at low CPU priority: 540 px on the short side, H.264 with a key frame every half second (fast seeking).
The main recording of a project already has its own proxy (engine/prepare.py).
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

log = logging.getLogger("vividora.proxies")
SHORT_SIDE = 540
_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="proxy")
_PENDING: set[str] = set()
_LOCK = threading.Lock()


def needs_proxy(kind: str, meta: dict | None) -> bool:
    """A Library video that a browser would struggle with in the preview."""
    if kind != "broll":
        return False
    m = meta or {}
    w, h = int(m.get("width") or 0), int(m.get("height") or 0)
    dur = float(m.get("duration") or 0)
    size = float(m.get("size") or 0)
    kbps = (size * 8 / 1000 / dur) if (size and dur) else float(m.get("bitrate_kbps") or 0)
    codec = str(m.get("codec") or m.get("vcodec") or "").lower()
    return min(w, h) > 720 or kbps > 12000 or codec in ("hevc", "h265", "prores", "dnxhd", "vp9", "av1")


def make(src: Path, dst: Path, timeout: int = 3600) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.stem + ".part.mp4")
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-map", "0:v:0", "-map", "0:a:0?",
           # the short side becomes 540 px (never larger than the original), the other side keeps the shape
           "-vf", f"scale=w='if(gt(iw\\,ih)\\,-2\\,min({SHORT_SIDE}\\,iw))':h='if(gt(iw\\,ih)\\,min({SHORT_SIDE}\\,ih)\\,-2)'",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-g", "15", "-keyint_min", "15", "-sc_threshold", "0",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(tmp)]
    nice = ["nice", "-n", "10"] if shutil.which("nice") else []
    r = subprocess.run([*nice, *cmd], capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0 or not tmp.exists() or tmp.stat().st_size < 1000:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("proxy: " + (r.stderr or "")[-300:])
    tmp.replace(dst)
    return dst


def proxy_rel(item: dict) -> str:
    return str(Path(f"ws_{item['workspace_id']}") / "library" / "proxies" / f"{item['id']}.mp4")


def schedule(item: dict) -> bool:
    """Make the proxy for this Library item in the background (once). → True when a job was queued."""
    if not needs_proxy(item.get("kind") or "", {**(item.get("meta") or {}), "size": item.get("size")}) or (item.get("meta") or {}).get("proxy"):
        return False
    with _LOCK:
        if item["id"] in _PENDING:
            return False
        _PENDING.add(item["id"])
    _POOL.submit(_run, item["id"])
    return True


def _run(item_id: str) -> None:
    from .. import db, storage
    try:
        it = db.get("library", item_id)
        if not it or (it.get("meta") or {}).get("proxy"):
            return
        src = storage.abs_path(it["path"])
        if not src.exists():
            return
        rel = proxy_rel(it)
        make(src, storage.abs_path(rel))
        it = db.get("library", item_id)
        if it:
            with db.tx() as c:
                db.update(c, "library", item_id, {"meta": {**(it.get("meta") or {}), "proxy": rel}})
            log.info("proxy ready: %s", it.get("name"))
    except Exception as ex:  # noqa: BLE001 — a missing proxy only means the preview uses the original
        log.warning("proxy for %s failed: %s", item_id, ex)
    finally:
        with _LOCK:
            _PENDING.discard(item_id)


def wait_idle(timeout: float = 600) -> None:
    """Tests: block until the queue is empty."""
    import time
    t0 = time.time()
    while time.time() - t0 < timeout:
        with _LOCK:
            if not _PENDING:
                return
        time.sleep(0.2)
