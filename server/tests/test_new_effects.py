"""New catalog effects (halation … heat_haze, luma_key, remove_black) and the new cut transitions all render.
Run: python3 tests/test_new_effects.py"""
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vividora.engine import catalog, effects as fx, render  # noqa: E402

T = Path(tempfile.mkdtemp(prefix="vividora-nfx-"))
W, H = 320, 180
NEW_FX = ["halation", "corona", "bloom_pulse", "beat_pulse", "impact", "prism_shake", "rgb_flash", "heat_haze", "luma_key", "remove_black"]
NEW_TR = ["x_blinds", "x_lumawipe", "x_ripple", "x_rgbsplit", "x_swirl", "x_heart", "burn", "rgbflash", "x_vertopen", "x_hlwind"]


def ff(*a):
    return subprocess.run(["ffmpeg", "-v", "error", "-y", *a], capture_output=True, text=True)


def main():
    src = T / "src.mp4"
    assert ff("-f", "lavfi", "-i", f"testsrc2=s={W}x{H}:r=25:d=6", "-f", "lavfi", "-i", "sine=f=300:d=6", "-c:v", "libx264",
              "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(src)).returncode == 0
    ids = {e["id"] for e in catalog.catalog_json()["effects"]}
    bad = []
    for e in NEW_FX:
        assert e in ids, e
        chain = catalog.stack_filter([{"id": e}], W, H, 25, 2.0)
        assert chain, e
        r = ff("-i", str(src), "-t", "1.5", "-vf", chain + ",format=yuv420p", "-an", str(T / f"{e}.mp4"))
        if r.returncode:
            bad.append((e, r.stderr[-300:]))
    assert not bad, bad
    print("effects ok:", len(NEW_FX))

    for k in NEW_TR:
        assert k in fx.TRANSITIONS, k
    assert fx.xfade_args("x_heart").startswith("transition=custom:expr=")
    assert fx.xfade_args("x_vertopen") == "transition=vertopen"
    meta = {"width": W, "height": H, "fps": 25, "duration": 6.0, "has_audio": True}
    pre = {"id": "t", "label": "t", "width": W, "height": H, "fit": "crop", "burn_captions": False,
           "video": {"crf": 32, "preset": "ultrafast", "fps_max": 60}, "audio": {"loudness": -14, "true_peak": -1.5}}
    for k in NEW_TR:
        edl = {"duration": 6.0, "cuts": [{"id": "c", "start": 2.6, "end": 3.0, "enabled": True, "transition": k}]}
        r = render.render(video=src, audio=None, meta=meta, edl=edl, transcript=None, preset=pre, style=None, out_dir=T / k, name=k,
                          effects={}, face_track="off", encoder_preset="ultrafast", burn_captions=False)
        assert Path(r["files"][0]["path"]).stat().st_size > 1000, k
    print("transitions ok:", len(NEW_TR))

    for c in ["lofi", "vinyl", "distorted", "room", "hall", "cathedral", "stadium"]:
        assert c in fx.VOICE_CHARACTERS, c
    print("ALL PASS")


if __name__ == "__main__":
    main()
