"""Shot / scene detection with PySceneDetect (BSD-3): where a long video changes from one shot to the next.

  detect(video)              → [{"start", "end"}] (seconds), short shots merged into neighbours
  split(video, scenes, dir)  → one MP4 per scene (frame-accurate re-encode, sound kept)
  thumbs(video, scenes, dir) → a JPEG from the middle of each scene

Used by Library → "✂ Scenes" (cut a downloaded reel / long video into its shots → B-roll), and its idea also
drives the montage engine (engine/beatcut.py avoids windows that straddle a shot change).
"""
from __future__ import annotations

import subprocess
from pathlib import Path


def detect(video: Path, *, threshold: float = 27.0, min_len: float = 0.8, adaptive: bool = True, on_progress=None) -> list[dict]:
    from scenedetect import ContentDetector, AdaptiveDetector, SceneManager, open_video
    v = open_video(str(video))
    fps = float(v.frame_rate or 30)
    sm = SceneManager()
    mf = max(1, int(round(min_len * fps)))
    sm.add_detector(AdaptiveDetector(min_scene_len=mf) if adaptive else ContentDetector(threshold=threshold, min_scene_len=mf))
    # 4K / 1080p decode is the slow part: let PySceneDetect look at a ~320 px copy
    sm.auto_downscale = True
    total = max(1, v.duration.get_frames()) if v.duration else 1

    def cb(_frame_img, frame_num):
        if on_progress and frame_num % 50 == 0:
            on_progress(min(0.95, frame_num.get_frames() / total if hasattr(frame_num, "get_frames") else 0), "shots ढूँढ रहे हैं")

    try:
        sm.detect_scenes(v, show_progress=False, callback=cb if on_progress else None)
    except TypeError:
        sm.detect_scenes(v, show_progress=False)
    sc = sm.get_scene_list()
    dur = v.duration.get_seconds() if v.duration else 0.0
    out = [{"start": round(a.get_seconds(), 3), "end": round(b.get_seconds(), 3)} for a, b in sc]
    if not out and dur:
        out = [{"start": 0.0, "end": round(dur, 3)}]
    return out


def split(video: Path, scenes: list[dict], out_dir: Path, *, stem: str = "scene", on_progress=None) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for i, s in enumerate(scenes):
        f = out_dir / f"{stem}_{i + 1:02d}.mp4"
        d = max(0.1, float(s["end"]) - float(s["start"]))
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{s['start']:.3f}", "-i", str(video), "-t", f"{d:.3f}",
                            "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(f)], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("scene cut: " + r.stderr[-300:])
        files.append(f)
        if on_progress:
            on_progress((i + 1) / len(scenes), f"scene {i + 1}/{len(scenes)}")
    return files


def thumbs(video: Path, scenes: list[dict], out_dir: Path, width: int = 240) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    res = []
    for i, s in enumerate(scenes):
        f = out_dir / f"t_{i + 1:02d}.jpg"
        mid = (float(s["start"]) + float(s["end"])) / 2
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{mid:.3f}", "-i", str(video), "-frames:v", "1",
                        "-vf", f"scale={width}:-2", "-q:v", "4", str(f)], capture_output=True)
        if f.exists():
            res.append(f)
    return res
