"""Photo AI on this server's CPU (no GPU, no per-image cost):

  cutout(img)          background removal: IS-Net (Apache-2.0, ~1 GB RAM, default "fast") or BiRefNet (MIT, hair-level
                       edges, ~8 GB RAM: "lite" / "portrait" / "general"). ONNX, downloaded once from the rembg GitHub release.
  erase(img, mask)     remove an object / watermark / person and fill the hole with LaMa (Apache-2.0, ONNX);
                       falls back to OpenCV inpainting when the LaMa model can't be fetched.
  upscale(img, 2|4)    Real-ESRGAN (BSD-3) through realesrgan-ncnn-vulkan when present (engine/enhance.py), else a
                       careful Lanczos + unsharp resize.

Models live in MODELS_DIR (default DATA_ROOT/models). Every function returns the path of a new PNG.
"""
from __future__ import annotations

import os
import threading
import urllib.request
from pathlib import Path

GH = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/"
MODELS = {  # key: (url, file, input size)
    "fast": (GH + "isnet-general-use.onnx", "isnet-general-use.onnx", 1024),            # IS-Net (Apache-2.0): ~1 GB RAM, 2–3 s
    "lite": (GH + "BiRefNet-general-bb_swin_v1_tiny-epoch_232.onnx", "birefnet-lite.onnx", 1024),
    "portrait": (GH + "BiRefNet-portrait-epoch_150.onnx", "birefnet-portrait.onnx", 1024),
    "general": (GH + "BiRefNet-general-epoch_244.onnx", "birefnet-general.onnx", 1024),
    "lama": ("https://huggingface.co/Carve/LaMa-ONNX/resolve/main/lama_fp32.onnx", "lama_fp32.onnx", 512),
}
MATTE = ("fast", "lite", "portrait", "general")
# BiRefNet (MIT) gives hair-level edges but its Swin backbone needs ~8 GB RAM at 1024² on a CPU
LABELS = {"fast": "तेज़ (IS-Net)", "lite": "बारीक किनारे (BiRefNet, 8 GB RAM)", "portrait": "इंसान / बाल (BiRefNet)",
          "general": "सबसे बारीक (BiRefNet, धीमा)"}
_lock = threading.Lock()
_sessions: dict[str, object] = {}


def models_dir() -> Path:
    d = os.getenv("MODELS_DIR")
    if d:
        return Path(d)
    try:
        from ..config import settings
        return Path(settings.data_root) / "models"
    except Exception:  # noqa: BLE001
        return Path("models")


def model_path(key: str, *, fetch: bool = True) -> Path | None:
    url, name, _ = MODELS[key]
    p = models_dir() / name
    if p.exists() and p.stat().st_size > 1_000_000:
        return p
    if not fetch:
        return None
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".part")
    req = urllib.request.Request(url, headers={"User-Agent": "Vividora/1.0"})
    with urllib.request.urlopen(req, timeout=600) as r, tmp.open("wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    tmp.replace(p)
    return p


def _session(key: str):
    import onnxruntime as ort
    with _lock:
        if key not in _sessions:
            so = ort.SessionOptions()
            so.intra_op_num_threads = max(1, int(os.getenv("PHOTOAI_THREADS") or min(8, os.cpu_count() or 4)))
            so.enable_cpu_mem_arena = False  # BiRefNet at 1024² peaks high; no arena keeps the API process lean
            so.enable_mem_pattern = False
            _sessions[key] = ort.InferenceSession(str(model_path(key)), so, providers=["CPUExecutionProvider"])
        return _sessions[key]


def status() -> dict:
    return {k: bool(model_path(k, fetch=False)) for k in MODELS}


# ------------------------------------------------------------------ background removal
def matte(img: Path, model: str = "fast"):
    """→ (RGB PIL image, alpha as float array 0..1)"""
    import numpy as np
    from PIL import Image
    model = model if model in MATTE else "fast"
    im = Image.open(img)
    im = im.convert("RGB")
    size = MODELS[model][2]
    x = np.asarray(im.resize((size, size), Image.BICUBIC), dtype=np.float32) / 255.0
    if model == "fast":  # IS-Net: centred, unit std
        x = x - 0.5
    else:  # BiRefNet: ImageNet statistics
        x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
    x = x.transpose(2, 0, 1)[None].astype(np.float32)
    s = _session(model)
    y = s.run(None, {s.get_inputs()[0].name: x})[0][0, 0]
    if model == "fast":
        lo, hi = float(y.min()), float(y.max())
        y = (y - lo) / (hi - lo + 1e-8)
    else:
        y = 1 / (1 + np.exp(-y))  # logits → 0..1
    a = Image.fromarray((np.clip(y, 0, 1) * 255).astype(np.uint8)).resize(im.size, Image.BICUBIC)
    alpha = np.asarray(a, dtype=np.float32) / 255.0
    return im, alpha


def cutout(img: Path, out: Path, model: str = "fast", *, bg: str | None = None, feather: float = 0.0) -> Path:
    """Background removed → transparent PNG (or on a colour when bg='#rrggbb')."""
    import numpy as np
    from PIL import Image, ImageFilter
    im, alpha = matte(img, model)
    a = Image.fromarray((alpha * 255).astype(np.uint8))
    if feather > 0:
        a = a.filter(ImageFilter.GaussianBlur(feather))
    rgba = im.convert("RGBA")
    rgba.putalpha(a)
    bbox = a.point(lambda v: 255 if v > 8 else 0).getbbox()
    if bg:
        base = Image.new("RGBA", rgba.size, bg)
        base.alpha_composite(rgba)
        rgba = base
    elif bbox:  # trim the empty border so the cut-out drops straight into a design
        pad = max(4, int(0.01 * max(rgba.size)))
        bbox = (max(0, bbox[0] - pad), max(0, bbox[1] - pad), min(rgba.width, bbox[2] + pad), min(rgba.height, bbox[3] + pad))
        rgba = rgba.crop(bbox)
    out.parent.mkdir(parents=True, exist_ok=True)
    rgba.save(out)
    return out


# ------------------------------------------------------------------ object eraser
def erase(img: Path, mask: Path, out: Path, *, engine: str = "auto") -> tuple[Path, str]:
    """Paint over what should vanish (white in `mask`) → the hole filled from its surroundings. Returns (path, engine)."""
    import cv2
    import numpy as np
    from PIL import Image
    im = Image.open(img).convert("RGB")
    m = Image.open(mask).convert("L").resize(im.size, Image.NEAREST)
    mk = (np.asarray(m) > 127).astype(np.uint8)
    if mk.sum() == 0:
        raise ValueError("मिटाने वाली जगह पर brush चलाएँ")
    mk = cv2.dilate(mk, np.ones((9, 9), np.uint8))  # a little margin so no outline is left
    arr = np.asarray(im)
    used = "opencv"
    res = None
    if engine in ("auto", "lama"):
        try:
            res = _lama(arr, mk)
            used = "lama"
        except Exception:  # noqa: BLE001 — no model / no network: still erase, with OpenCV
            if engine == "lama":
                raise
    if res is None:
        r = max(3, int(min(arr.shape[:2]) * 0.01))
        res = cv2.inpaint(arr, mk * 255, r, cv2.INPAINT_TELEA)
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(res).save(out)
    return out, used


def _lama(arr, mk):
    """LaMa works on 512×512: crop a square around the hole (with context), fill it there, paste back — big photos keep
    their sharpness outside the hole."""
    import numpy as np
    from PIL import Image
    s = _session("lama")
    h, w = mk.shape
    ys, xs = np.where(mk > 0)
    y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
    side = int(max(y1 - y0, x1 - x0) * 2.2) + 64
    side = max(256, min(max(h, w), side))
    cy, cx = (y0 + y1) // 2, (x0 + x1) // 2
    top, left = int(np.clip(cy - side // 2, 0, max(0, h - side))), int(np.clip(cx - side // 2, 0, max(0, w - side)))
    bot, right = min(h, top + side), min(w, left + side)
    crop, cm = arr[top:bot, left:right], mk[top:bot, left:right]
    ci = Image.fromarray(crop).resize((512, 512), Image.BICUBIC)
    cmi = Image.fromarray(cm * 255).resize((512, 512), Image.NEAREST)
    x = (np.asarray(ci, np.float32) / 255.0).transpose(2, 0, 1)[None]
    m = (np.asarray(cmi, np.float32) / 255.0 > 0.5).astype(np.float32)[None, None]
    names = [i.name for i in s.get_inputs()]
    feed = {names[0]: x, names[1]: m} if "mask" not in names[0] else {names[1]: x, names[0]: m}
    y = s.run(None, feed)[0][0]
    if y.max() <= 1.5:
        y = y * 255.0
    y = np.clip(y.transpose(1, 2, 0), 0, 255).astype(np.uint8)
    filled = np.asarray(Image.fromarray(y).resize((right - left, bot - top), Image.BICUBIC))
    outp = arr.copy()
    sel = cm.astype(bool)
    region = outp[top:bot, left:right]
    region[sel] = filled[sel]
    outp[top:bot, left:right] = region
    return outp


# ------------------------------------------------------------------ upscale
def upscale(img: Path, out: Path, scale: int = 2) -> tuple[Path, str]:
    from . import enhance
    scale = 4 if scale >= 4 else 2
    if enhance.esrgan_bin():
        try:
            return enhance.esrgan_image(img, out, scale), "realesrgan"
        except Exception:  # noqa: BLE001 — no Vulkan device: fall back
            pass
    from PIL import Image, ImageFilter
    im = Image.open(img)
    mode = "RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB"
    im = im.convert(mode)
    big = im.resize((im.width * scale, im.height * scale), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.6, percent=70, threshold=2))
    out.parent.mkdir(parents=True, exist_ok=True)
    big.save(out)
    return out, "lanczos"
