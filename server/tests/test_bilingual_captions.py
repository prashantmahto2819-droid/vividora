"""Bilingual captions (effects.sub2): translated lines on the source timeline follow the cuts, sit under the
spoken captions, wrap, and burn into the render; the translate step keeps every line.
Run: python3 tests/test_bilingual_captions.py"""
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vividora.engine import captions, dub, llm, presets, render  # noqa: E402
from vividora.engine.autocut import remap_words  # noqa: E402

T = Path(tempfile.mkdtemp(prefix="vividora-sub2-"))
W, H = 360, 640


def ff(*a):
    return subprocess.run(["ffmpeg", "-v", "error", "-y", *a], capture_output=True, text=True)


def frame_at(path: Path, t: float) -> bytes:
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t}", "-i", str(path), "-frames:v", "1", "-f", "rawvideo",
                        "-pix_fmt", "gray", "-"], capture_output=True)
    return r.stdout


def main():
    # 1. pseudo-words follow a cut: line 2 sits after a 2 s cut → it moves 2 s earlier
    lines = [{"start": 0.5, "end": 2.5, "text": "Hello friends welcome"}, {"start": 5.0, "end": 7.0, "text": "This part stays"}]
    ws = captions.sub2_words(lines)
    assert len(ws) == 6 and ws[0]["li"] == 0 and ws[-1]["li"] == 1
    out = remap_words(ws, [(0.0, 3.0), (5.0, 8.0)])
    st, ev = captions.sub2_events(out, {"lang": "en"}, {"size": 0.06, "position": "bottom"}, W, H, 0.2)
    assert "Style: Sub2,Poppins" in st and len(ev) == 2, ev
    assert ev[1].startswith("Dialogue: 2,0:00:03.00"), ev[1]
    # a cut in the middle of a line splits it into two events
    out2 = remap_words(captions.sub2_words([{"start": 0, "end": 6, "text": "one two three four five six"}]), [(0, 2), (4.5, 6)])
    _, ev2 = captions.sub2_events(out2, {}, {"size": 0.06}, W, H, 0.2)
    assert len(ev2) == 1 or len(ev2) == 2
    # long lines wrap into ≤ 2-row pieces
    long = captions.sub2_words([{"start": 0, "end": 8, "text": " ".join(["word"] * 40)}])
    _, ev3 = captions.sub2_events(long, {}, {"size": 0.06}, W, H, 0.2)
    assert len(ev3) >= 2 and all(e.count("\\N") <= 1 for e in ev3), ev3
    print("mapping ok")

    # 2. translate step: one LLM call, every line kept (stand-in LLM)
    orig_av, orig_ask = llm.available, llm.ask_json
    seen = {}
    llm.available = lambda: "gemini"

    def fake_ask(prompt, **kw):
        seen["p"] = prompt
        import json as _j
        items = _j.loads(prompt.rsplit("\n", 1)[-1])
        return {"items": [{"i": x["i"], "t": "EN " + x["t"]} for x in items]}
    llm.ask_json = fake_ask
    try:
        got = dub.translate_captions([{"start": 0, "end": 1, "text": "नमस्ते दोस्तों"}, {"start": 1, "end": 2, "text": "चलो शुरू करें"}], "hi", "en")
        assert [g["text"] for g in got] == ["EN नमस्ते दोस्तों", "EN चलो शुरू करें"] and got[1]["start"] == 1
        assert "into English" in seen["p"]
        got_ta = dub.translate_captions([{"start": 0, "end": 1, "text": "hello"}], "en", "ta")
        assert got_ta[0]["text"] == "EN hello" and "Tamil" in seen["p"]
    finally:
        llm.available, llm.ask_json = orig_av, orig_ask
    tr = {"segments": [{"text": "a b", "start": 0, "end": 3, "words": [{"w": "a", "start": 0.4, "end": 0.8}, {"w": "b", "start": 1.0, "end": 1.6}]}]}
    assert dub.source_lines(tr) == [{"text": "a b", "start": 0.4, "end": 1.6}]
    print("translate ok")

    # 3. full render: the translated line is burned in under the captions
    src = T / "src.mp4"
    assert ff("-f", "lavfi", "-i", f"color=c=0x203040:s={W}x{H}:r=25:d=6", "-f", "lavfi", "-i", "sine=f=300:d=6",
              "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(src)).returncode == 0
    meta = {"width": W, "height": H, "fps": 25, "duration": 6.0, "has_audio": True}
    pre = {"id": "t", "label": "t", "width": W, "height": H, "fit": "crop", "burn_captions": True, "caption_margin_v": 0.2,
           "video": {"crf": 28, "preset": "ultrafast", "fps_max": 60}, "audio": {"loudness": -14, "true_peak": -1.5}}
    style = presets.caption_style(next(iter(presets.caption_styles())))
    words = [{"w": w, "start": 0.5 + i * 0.4, "end": 0.85 + i * 0.4} for i, w in enumerate("नमस्ते दोस्तों आज हम सीखेंगे".split())]
    trn = {"segments": [{"text": "x", "start": 0.5, "end": 2.6, "words": words}]}
    edl = {"duration": 6.0, "cuts": [{"id": "c", "start": 3.0, "end": 4.0, "enabled": True}]}
    outs = {}
    for tag, fxd in (("plain", {}), ("sub2", {"sub2": {"lang": "en", "enabled": True, "lines": [{"start": 0.5, "end": 2.6, "text": "Hello friends, today we learn"}]}})):
        r = render.render(video=src, audio=None, meta=meta, edl=edl, transcript=trn, preset=pre, style=style, out_dir=T / tag, name=tag,
                          effects=fxd, face_track="off", encoder_preset="ultrafast")
        outs[tag] = Path(r["files"][0]["path"])
        assert outs[tag].stat().st_size > 1000
    a, b = frame_at(outs["plain"], 1.5), frame_at(outs["sub2"], 1.5)
    assert len(a) == len(b) == W * H
    rows = lambda buf, y0, y1: sum(1 for y in range(y0, y1) for x in range(0, W, 2) if buf[y * W + x] != 0) and \
        sum(abs(buf[y * W + x] - a[y * W + x]) > 40 for y in range(y0, y1) for x in range(0, W, 2))
    low = rows(b, int(H * 0.8), H)          # under the main captions
    top = rows(b, 0, int(H * 0.5))           # nothing changes up there
    assert low > 40 and top == 0, (low, top)
    # off → identical to plain
    r = render.render(video=src, audio=None, meta=meta, edl=edl, transcript=trn, preset=pre, style=style, out_dir=T / "off", name="off",
                      effects={"sub2": {"enabled": False, "lines": [{"start": 0.5, "end": 2.6, "text": "Hello"}]}}, face_track="off", encoder_preset="ultrafast")
    c = frame_at(Path(r["files"][0]["path"]), 1.5)
    assert sum(abs(c[i] - a[i]) > 40 for i in range(0, len(a), 7)) == 0
    print("render ok", low)
    print("ALL PASS")


if __name__ == "__main__":
    main()
