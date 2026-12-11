"""A cut's own transition length (edl cut.transition_dur): the two clips overlap exactly that long. Run: python3 tests/test_transition_dur.py"""
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vividora.engine import render  # noqa: E402

T = Path(tempfile.mkdtemp(prefix="vividora-trd-"))
W, H = 320, 180


def dur(p) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True).stdout)


def run(cut: dict, name: str) -> float:
    meta = {"width": W, "height": H, "fps": 25, "duration": 6.0, "has_audio": True}
    pre = {"id": "t", "label": "t", "width": W, "height": H, "fit": "crop", "burn_captions": False,
           "video": {"crf": 30, "preset": "ultrafast", "fps_max": 60}, "audio": {"loudness": -14, "true_peak": -1.5}}
    r = render.render(video=T / "main.mp4", audio=None, meta=meta, edl={"duration": 6.0, "cuts": [cut]}, transcript=None, preset=pre, style=None,
                      out_dir=T / name, name=name, effects={}, face_track="off", encoder_preset="ultrafast", burn_captions=False)
    return dur(r["files"][0]["path"])


def main():
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={W}x{H}:r=25:d=6", "-f", "lavfi", "-i", "sine=f=300:d=6",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(T / "main.mp4")], check=True)
    base = {"id": "c1", "start": 2.6, "end": 3.0, "enabled": True}
    plain = run({**base}, "plain")                                            # 6 − 0.4 s cut
    d04 = run({**base, "transition": "x_dissolve"}, "d04")                    # − 0.4 s overlap (default)
    d12 = run({**base, "transition": "x_dissolve", "transition_dur": 1.2}, "d12")
    d_bad = run({**base, "transition": "x_dissolve", "transition_dur": "junk"}, "dbad")
    print("lengths:", round(plain, 2), round(d04, 2), round(d12, 2), round(d_bad, 2))
    assert abs(plain - 5.6) < 0.1
    assert abs((plain - d04) - 0.4) < 0.1, (plain, d04)
    assert abs((plain - d12) - 1.2) < 0.1, (plain, d12)
    assert abs(d_bad - d04) < 0.05
    print("ALL PASS")


if __name__ == "__main__":
    main()
