"""Voice isolation: one recording → a voice track and a music / background track, each at its own level.

Three ways, picked by STEMS_ENGINE (auto | local | fal | basic):
  local  — Demucs (htdemucs) on this server. Best result; needs the image built with WITH_STEMS=1 (PyTorch, ~2 GB)
           and takes about as long as the recording on a 16-core CPU.
  fal    — the same Demucs model on fal.ai (FAL_KEY), ~$0.0007 per second of audio, a few seconds of waiting.
  basic  — no AI model: the voice is the DeepFilterNet-cleaned track from upload (or a band-limited centre of the
           original), the music is the original with that voice subtracted (time- and gain-matched). Free and quick,
           but a faint shadow of the voice can stay in the music.
auto = local if installed, else fal if a key is set, else basic.

Both files come out as 48 kHz stereo WAV, exactly as long as the source, so they line up with the original timeline.
"""

from __future__ import annotations

import base64
import importlib.util
import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

from . import meter

log = logging.getLogger("vividora.stems")
ProgressFn = Callable[[float, str], None]

METHODS = ("auto", "local", "fal", "basic")
LABELS = {"local": "Demucs (इसी server पर)", "fal": "Demucs (fal.ai)", "basic": "Basic (बिना AI model)"}
FAL_MODEL = "fal-ai/demucs"
FAL_PIECE = 240.0          # seconds per request — keeps the base64 body well under fal's limit
SR = 48000


def setting() -> str:
    v = (os.getenv("STEMS_ENGINE") or "auto").strip().lower()
    return v if v in METHODS else "auto"


def local_ready() -> bool:
    return importlib.util.find_spec("demucs") is not None


def fal_ready() -> bool:
    return bool(os.getenv("FAL_KEY"))


def available() -> dict:
    return {"local": local_ready(), "fal": fal_ready(), "basic": True}


def choose(method: str | None = None) -> str:
    m = (method or setting()).lower()
    if m == "local" and local_ready():
        return "local"
    if m == "fal" and fal_ready():
        return "fal"
    if m == "basic":
        return "basic"
    # auto, or the chosen one is not possible here
    if local_ready():
        return "local"
    if fal_ready():
        return "fal"
    return "basic"


def cost_of(seconds: float, method: str) -> float:
    return round(meter.price("stems_fal") * max(1.0, float(seconds)), 4) if method == "fal" else 0.0


# ------------------------------------------------------------------ helpers
def _ff(args: list[str], what: str) -> None:
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{what}: {r.stderr.strip()[-300:]}")


def _duration(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def _fit(src: Path, out: Path, dur: float, extra: str = "") -> Path:
    """→ 48 kHz stereo WAV, padded / trimmed to exactly `dur` seconds."""
    af = (extra + "," if extra else "") + f"aformat=sample_rates={SR}:channel_layouts=stereo,apad,atrim=0:{dur:.3f}"
    _ff(["-i", str(src), "-af", af, "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(out)], "stems: wav")
    return out


def _read(p: Path):
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()


def _write(arr, out: Path) -> Path:
    import numpy as np
    a = np.clip(arr, -1.0, 1.0)
    p = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                        "-c:a", "pcm_s16le", str(out)], input=a.astype(np.float32).tobytes(), capture_output=True)
    if p.returncode != 0:
        raise RuntimeError("stems: write " + p.stderr.decode(errors="replace")[-200:])
    return out


# ------------------------------------------------------------------ basic: subtract a cleaned voice from the original
def _basic(orig: Path, clean: Path | None, work: Path, dur: float) -> tuple[Path, Path]:
    import numpy as np
    o = _read(orig)
    if clean is None or not clean.exists():
        clean = _deepfilter_voice(orig, work)
    if clean is not None and clean.exists():
        v_src = clean
    else:
        # no DeepFilterNet track: the centre of the recording, voice band only, broadband noise reduced
        v_src = _fit(orig, work / "centre.wav", dur, "pan=mono|c0=0.5*c0+0.5*c1,highpass=f=90:p=2,lowpass=f=7500:p=2,afftdn=nf=-25")
    v = _read(v_src)
    n = min(len(o), len(v))
    o, v = o[:n], v[:n]
    # line the voice up with the original (a denoiser can add a few ms of delay): best lag within ±60 ms on mono
    om, vm = o.mean(axis=1), v.mean(axis=1)
    seg = slice(0, min(n, SR * 60))
    a, b = om[seg], vm[seg]
    size = 1 << int(np.ceil(np.log2(max(2, len(a) + len(b)))))
    corr = np.fft.irfft(np.fft.rfft(a, size) * np.conj(np.fft.rfft(b, size)), size)
    lim = int(0.06 * SR)
    cand = np.concatenate([corr[:lim + 1], corr[-lim:]])
    k = int(np.argmax(cand))
    lag = k if k <= lim else k - len(cand)          # >0: the voice is early
    if lag > 0:
        v = np.concatenate([np.zeros((lag, 2), np.float32), v[:-lag]])
    elif lag < 0:
        v = np.concatenate([v[-lag:], np.zeros((-lag, 2), np.float32)])
    # the gain that takes the most voice out, per 1-second block (loudness changes along the recording)
    music = o.copy()
    blk = SR
    for i in range(0, n, blk):
        ob, vb = o[i:i + blk], v[i:i + blk]
        den = float((vb * vb).sum())
        g = float((ob * vb).sum()) / den if den > 1e-6 else 0.0
        music[i:i + blk] = ob - max(0.0, min(1.5, g)) * vb
    vo = _write(v, work / "voice.wav")
    mu = _write(music, work / "music.wav")
    return vo, mu


def _deepfilter_voice(orig: Path, work: Path) -> Path | None:
    """DeepFilterNet with no limit on how much it takes away → the voice alone (music counts as noise to it)."""
    exe = shutil.which("deep-filter")
    if not exe:
        return None
    mono = work / "df_in.wav"
    _ff(["-i", str(orig), "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(mono)], "stems: mono")
    out = work / "df"
    out.mkdir(exist_ok=True)
    r = subprocess.run([exe, "-D", "-a", os.getenv("STEMS_DF_ATTEN", "100"), "-o", str(out), str(mono)], capture_output=True, text=True)
    got = next(out.glob("*.wav"), None)
    return got if r.returncode == 0 and got else None


# ------------------------------------------------------------------ local Demucs
def _local(orig: Path, work: Path, dur: float, on_progress: ProgressFn | None) -> tuple[Path, Path]:
    out = work / "demucs"
    jobs = str(max(1, min(4, (os.cpu_count() or 2) // 4)))
    cmd = [sys.executable, "-m", "demucs.separate", "-n", os.getenv("STEMS_MODEL") or "htdemucs", "--two-stems", "vocals",
           "-d", "cpu", "-j", jobs, "-o", str(out), str(orig)]
    if on_progress:
        on_progress(0.1, "Demucs आवाज़ और music अलग कर रहा है (CPU पर, कुछ मिनट)")
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=max(900, int(dur * 8)))
    if r.returncode != 0:
        raise RuntimeError("Demucs: " + (r.stderr or r.stdout).strip()[-400:])
    found = list(out.rglob("vocals.wav"))
    if not found:
        raise RuntimeError("Demucs: vocals.wav नहीं बना")
    d = found[0].parent
    return d / "vocals.wav", d / "no_vocals.wav"


# ------------------------------------------------------------------ fal.ai Demucs
def _fal(orig: Path, work: Path, dur: float, on_progress: ProgressFn | None, call=None) -> tuple[Path, Path]:
    from . import cloudasr, runpod
    meter.check("stems_fal")
    n = max(1, int((dur + FAL_PIECE - 0.01) // FAL_PIECE))
    voices, musics = [], []
    for i in range(n):
        t0 = i * FAL_PIECE
        ln = min(FAL_PIECE, dur - t0)
        mp3 = work / f"p{i}.mp3"
        _ff(["-ss", f"{t0:.3f}", "-t", f"{ln:.3f}", "-i", str(orig), "-ac", "2", "-ar", "44100", "-b:a", "192k", str(mp3)], "stems: piece")
        if on_progress:
            on_progress(0.05 + 0.85 * i / n, f"fal.ai पर अलग हो रहा है ({i + 1}/{n})")
        body = {"audio_url": "data:audio/mpeg;base64," + base64.b64encode(mp3.read_bytes()).decode(),
                "model": os.getenv("STEMS_MODEL") or "htdemucs", "stems": ["vocals", "drums", "bass", "other"], "output_format": "wav"}
        res = cloudasr.fal_run(FAL_MODEL, body, call=call, max_wait=1200)
        files = {}
        for k in ("vocals", "drums", "bass", "other"):
            f = res.get(k)
            url = f.get("url") if isinstance(f, dict) else (f if isinstance(f, str) else None)
            if url:
                files[k] = runpod.download(url, work / f"p{i}_{k}.wav", max_bytes=400 * 1024 * 1024)
        if "vocals" not in files:
            raise RuntimeError("fal.ai: आवाज़ वाली file नहीं लौटी — " + json.dumps(res)[:200])
        voices.append(_fit(files["vocals"], work / f"p{i}_v.wav", ln))
        rest = [files[k] for k in ("drums", "bass", "other") if k in files]
        if rest:
            mix = work / f"p{i}_mraw.wav"
            ins = [x for f in rest for x in ("-i", str(f))]
            _ff([*ins, "-filter_complex", f"amix=inputs={len(rest)}:normalize=0:duration=longest", str(mix)], "stems: music mix")
        else:
            # only a voice came back: the music is the original minus it
            mix = _basic(_fit(mp3, work / f"p{i}_o.wav", ln), files["vocals"], work, ln)[1]
        musics.append(_fit(mix, work / f"p{i}_m.wav", ln))
        meter.add("stems_fal", orig.name[:60], ln)

    def _join(parts: list[Path], out: Path) -> Path:
        if len(parts) == 1:
            shutil.copy(parts[0], out)
            return out
        lst = work / (out.stem + ".txt")
        lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts))
        _ff(["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)], "stems: join")
        return out

    return _join(voices, work / "voice_all.wav"), _join(musics, work / "music_all.wav")


# ------------------------------------------------------------------ entry point
def separate(src: Path, work: Path, *, method: str | None = None, clean: Path | None = None,
             on_progress: ProgressFn | None = None, call=None) -> dict:
    """src (any audio / video) → {"voice": Path, "music": Path, "method": str, "duration": float, "cost": float}."""
    work.mkdir(parents=True, exist_ok=True)
    dur = _duration(src)
    if dur <= 0.2:
        raise RuntimeError("इसमें आवाज़ नहीं मिली")
    orig = _fit(src, work / "orig.wav", dur)
    m = choose(method)
    note = ""
    if on_progress:
        on_progress(0.03, f"{LABELS[m]} से अलग कर रहे हैं")
    try:
        if m == "local":
            v, mu = _local(orig, work, dur, on_progress)
        elif m == "fal":
            v, mu = _fal(orig, work, dur, on_progress, call=call)
        else:
            v, mu = _basic(orig, clean, work, dur)
    except meter.SpendCap:
        raise
    except Exception as ex:  # noqa: BLE001 — an AI way that fails falls back to the free one, with a note
        if m == "basic":
            raise
        log.warning("stems %s failed, using basic: %s", m, ex)
        note = f"{LABELS[m]} नहीं चला ({str(ex).splitlines()[0][:120] if str(ex) else type(ex).__name__}) — Basic से अलग किया"
        v, mu = _basic(orig, clean, work, dur)
        m = "basic"
    voice = _fit(v, work / "stem_voice.wav", dur)
    music = _fit(mu, work / "stem_music.wav", dur)
    if on_progress:
        on_progress(0.98, "तैयार")
    return {"voice": voice, "music": music, "method": m, "duration": round(dur, 3), "cost": cost_of(dur, m), "note": note}


def premix(voice: Path, music: Path, out: Path, *, voice_vol: float, music_vol: float, voice_filters: str = "") -> Path:
    """The two parts back into one track at their own levels (`voice_filters` = the voice polish, on the voice only)."""
    vv, mv = max(0.0, min(2.0, float(voice_vol))), max(0.0, min(2.0, float(music_vol)))
    vf = (voice_filters + "," if voice_filters else "")
    fc = (f"[0:a]aformat=sample_rates={SR}:channel_layouts=mono,{vf}volume={vv:.3f},aformat=channel_layouts=stereo[v];"
          f"[1:a]aformat=sample_rates={SR}:channel_layouts=stereo,volume={mv:.3f}[m];"
          f"[v][m]amix=inputs=2:normalize=0:duration=first[a]")
    _ff(["-i", str(voice), "-i", str(music), "-filter_complex", fc, "-map", "[a]", "-ar", str(SR), "-c:a", "pcm_s16le", str(out)],
        "stems: premix")
    return out
