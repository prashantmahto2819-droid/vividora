"""Voice Studio (line cache, markers, speakers, per-line redo), music tagging and the reference analyzer.
Run: python3 tests/test_voice_music_units.py   (fake TTS backend, ffmpeg needed)"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["VIVIDORA_TTS"] = "fake"
TMP = Path(tempfile.mkdtemp(prefix="vm_units_"))
os.environ["TTS_LINE_CACHE"] = str(TMP / "cache")

from vividora.engine import dub, musictag, refanalyze, render, tts  # noqa: E402


def test_text_helpers():
    assert tts.speaker_of("रोहित: नमस्ते दोस्तों") == ("रोहित", "नमस्ते दोस्तों")
    assert tts.speaker_of("[Divya] hello there") == ("Divya", "hello there")
    assert tts.speaker_of("Note: this is not a speaker line with many words") == (None, "Note: this is not a speaker line with many words")
    assert tts.speaker_of("सिर्फ़ एक line") == (None, "सिर्फ़ एक line")
    items = tts.script_lines("रोहित: पहली बात। दूसरी बात।\n\nदिव्या: ठीक है।")
    assert [i.get("speaker") for i in items] == ["रोहित", "रोहित", "दिव्या"], items
    assert tts.speakers_in("A: x\nB: y\nA: z") == ["A", "B"]
    pieces = tts.parse_pieces("यह *बहुत* ज़रूरी है [pause 0.5] सुनो")
    assert [p.get("text", p.get("gap")) for p in pieces] == ["यह", "बहुत", "ज़रूरी है", 0.5, "सुनो"], pieces
    assert pieces[1]["emph"] is True
    assert tts.plain_text("यह *बहुत* ज़रूरी है [pause 0.5] सुनो") == "यह बहुत ज़रूरी है सुनो"
    assert tts.apply_fixes("Vividora is SEO ready", {"Vividora": "विविडोरा", "seo": "एस ई ओ"}) == "विविडोरा is एस ई ओ ready"
    assert dub.fixes_map("Vividora = विविडोरा\nbad line\n SEO=एस ई ओ ") == {"Vividora": "विविडोरा", "SEO": "एस ई ओ"}
    print("PASS text helpers")


def test_line_cache_and_track():
    work = TMP / "w1"
    payload = {"mode": "script", "language": "hi", "voice": {"id": "hi_rohit_deep", "engine": "parler", "gender": "m"},
               "segments": [{"text": "पहली line यहाँ है।", "pause": 0.3}, {"text": "दूसरी *ज़ोर* वाली line [pause 0.4] है।", "pause": 0.5, "pitch": 2},
                            {"text": "तीसरी line।", "pause": 0.3, "speaker": "दिव्या"}],
               "speakers": {"दिव्या": {"voice": {"id": "hi_divya_soft", "engine": "parler", "gender": "f"}, "pitch": -2}}}
    r1 = tts.build_track(payload, work)
    assert r1["cached"] == 0 and len(r1["segments"]) == 3
    assert r1["segments"][2]["speaker"] == "दिव्या"
    assert r1["segments"][1]["words"][1]["w"] == "ज़ोर", r1["segments"][1]["words"]
    # the same again: everything from the cache
    r2 = tts.build_track(payload, TMP / "w2")
    assert r2["cached"] == 3, r2["cached"]
    assert abs(r1["duration"] - r2["duration"]) < 0.02
    # a per-line redo: only line 1 re-made (seed bumped), 0 and 2 cached
    asset = {"id": "old", "meta": {"mode": "script", "language": "hi", "voice": payload["voice"], "speed": 1.0, "pitch": 0,
                                   "segments": r2["segments"], "speakers": payload["speakers"], "total": 0}}
    pl = dub.redo_payload(asset, [{"i": 1, "redo": True}])
    assert pl["replace"] == "old" and pl["changed"] == 1 and pl["segments"][1].get("seed") is not None
    assert pl["segments"][1]["pitch"] == 2 and pl["segments"][2]["speaker"] == "दिव्या"
    r3 = tts.build_track(pl, TMP / "w3")
    assert r3["cached"] == 2, r3["cached"]
    # text edit counts as a change; no edit → error
    pl2 = dub.redo_payload(asset, [{"i": 0, "text": "नई पहली line।"}])
    assert pl2["changed"] == 1 and pl2["segments"][0]["text"] == "नई पहली line।"
    try:
        dub.redo_payload(asset, [{"i": 0}])
        raise AssertionError("no-change should fail")
    except ValueError:
        pass
    # pitch filter: rubberband or the asetrate fallback, length kept within 3 %
    src = TMP / "w1" / "dub_hi.m4a"
    assert src.exists()
    pf = tts.pitch_filter(3)
    assert pf
    out = TMP / "p.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", pf, "-ac", "1", "-ar", "48000", str(out)], check=True)
    d0 = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)], capture_output=True, text=True).stdout)
    d1 = tts.wav_seconds(out)
    assert abs(d0 - d1) / d0 < 0.03, (d0, d1)
    print(f"PASS line cache + track + redo (pitch via {'rubberband' if 'rubberband' in pf else 'asetrate'})")


def _tone(path: Path, bpm: float, seconds: float = 20, bright: bool = False) -> Path:
    # a click track at `bpm` with a sustained tone: tempo detectable, brightness controllable
    period = 60 / bpm
    f = 2200 if bright else 160
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={f}:duration={seconds}",
                    "-f", "lavfi", "-i", f"sine=frequency=1200:duration={seconds}",
                    "-filter_complex", f"[1:a]volume='if(lt(mod(t,{period:.4f}),0.05),1,0)':eval=frame[c];[0:a]volume=0.3[t];[t][c]amix=inputs=2:normalize=0,volume=0.5",
                    "-ar", "44100", "-ac", "1", str(path)], check=True)
    return path


def test_musictag():
    fast = musictag.analyze(_tone(TMP / "fast.wav", 128, bright=True), "gym_hype", "")
    slow = musictag.analyze(_tone(TMP / "slow.wav", 70), "emotional_piano_70bpm", "")
    assert fast["analysed"] and slow["analysed"]
    assert fast["bpm"] > slow["bpm"], (fast["bpm"], slow["bpm"])
    assert fast["brightness"] > slow["brightness"]
    assert "energetic" in fast["moods"], fast
    assert "emotional" in slow["moods"] and "piano" in slow["genres"], slow
    m, g = musictag.guess_tags(72, 0.2, 0.3, 0.1, "")
    assert "calm" in m or "emotional" in m
    m, g = musictag.guess_tags(140, 0.8, 0.7, 0.3, "")
    assert "energetic" in m and "electronic" in g
    assert musictag.commercial_ok("CC0") is True and musictag.commercial_ok("CC BY-NC 4.0") is False and musictag.commercial_ok("") is None
    print("PASS musictag", fast["bpm"], fast["moods"], slow["bpm"], slow["moods"], slow["genres"])


def test_refanalyze():
    # a reference with hard cuts every 1.5 s (colour changes) + a click track
    v = TMP / "ref.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y",
                    "-f", "lavfi", "-i", "color=c=0x224466:s=320x180:r=25:d=12",
                    "-f", "lavfi", "-i", "color=c=0xcc8833:s=320x180:r=25:d=12",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=12",
                    "-filter_complex", "[0:v][1:v]blend=all_expr='if(lt(mod(T,3),1.5),A,B)'[v]",
                    "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(v)], check=True)
    res = refanalyze.analyze(v)
    m, g, t = res["measured"], res["guessed"], res["theme"]
    assert m["cuts"] >= 5, m
    assert 1.0 <= m["avg_shot"] <= 2.2, m
    assert g["pace"] == "medium", g
    assert t["montage"]["pace"] == "medium" and t["label"]
    assert "reference" in t and t["reference"]["measured"]["cuts"] == m["cuts"]
    print("PASS refanalyze", m["cuts"], m["avg_shot"], g["grade_preset"], g["music_mood"])


def test_voice_level():
    """A take recorded far too quietly must be lifted to a normal speaking level BEFORE the
    music and SFX join it — otherwise the final loudnorm raises the music over a buried voice."""
    g = render.voice_level_db
    assert g({"analysis": {"audio": {"speech_db": -30.0, "snr_db": 25}}}, {}) == 14.0   # quiet take → lifted
    assert g({"analysis": {"audio": {"speech_db": -16.0, "snr_db": 30}}}, {}) == 0.0    # already normal → untouched
    assert g({"analysis": {"audio": {"speech_db": -8.0, "snr_db": 30}}}, {}) == -6.0    # too hot → trimmed, clamped
    assert g({"analysis": {"audio": {"speech_db": -50.0, "snr_db": 8}}}, {}) == 10.0    # noisy room → small lift only
    assert g({"analysis": {"audio": {"speech_db": -45.0, "snr_db": 14}}}, {}) == 16.0
    assert g({}, {}) == 0.0 and g({"analysis": {"audio": {}}}, {}) == 0.0               # not measured → untouched
    assert g({"analysis": {"audio": {"speech_db": -30.0, "snr_db": 25}}}, {"speech_target": -20}) == 10.0
    print("PASS voice_level")


def test_music_start_and_at():
    """Background music: `start` skips into the song, `at` brings it in later in the video; the default is unchanged."""
    import numpy as np
    from vividora.engine import effects as fx
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "6", str(TMP / "sil.wav")], check=True)
    # a 4 s "song" that gets louder every second: 0.1, 0.2, 0.3, 0.4 → the part that plays is measurable
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "aevalsrc=0.1*(1+floor(t))*sin(2*PI*440*t):s=48000:d=4", str(TMP / "song.wav")], check=True)

    def levels(**kw):
        chain, lab = fx.music_chain("[0:a]", 1, volume=1.0, duck=False, duration=6.0, fade=0, **kw)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(TMP / "sil.wav"), "-stream_loop", "-1", "-i", str(TMP / "song.wav"), "-filter_complex", chain,
                              "-map", lab, "-t", "6", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
        a = np.frombuffer(raw, np.int16).astype(float)
        return [round(float(np.abs(a[i * 8000:(i + 1) * 8000]).max() / 32768), 1) for i in range(6)]

    assert "atrim=0:6.000" in fx.music_chain("[0:a]", 1, duration=6.0)[0]                      # untouched default graph
    assert levels() == [0.1, 0.2, 0.3, 0.4, 0.1, 0.2], levels()                               # from the top, looping
    assert levels(start=2) == [0.3, 0.4, 0.1, 0.2, 0.3, 0.4], levels(start=2)                 # 2 s into the song
    assert levels(at=3) == [0.0, 0.0, 0.0, 0.1, 0.2, 0.3], levels(at=3)                       # silent until second 3
    assert levels(start=1, at=2) == [0.0, 0.0, 0.2, 0.3, 0.4, 0.1], levels(start=1, at=2)


def test_volume_points_pitch_speed():
    """Volume automation, separate fade in / out for music, pitch and speed for a sound clip — measured on real audio."""
    import numpy as np
    from vividora.engine import effects as fx
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=6:r=48000", "-af", "volume=4", str(TMP / "tone.wav")], check=True)

    def lev(filters, secs=6):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(TMP / "tone.wav"), "-af", filters, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                             capture_output=True, check=True).stdout
        a = np.frombuffer(raw, np.int16).astype(float) / 32768
        return a, [round(float(np.abs(a[int(i * 4000):int((i + 1) * 4000)]).max()), 2) for i in range(int(secs * 2)) if len(a) >= (i + 1) * 4000]

    # no points / all 1.0 → nothing is added to the graph
    assert fx.vol_expr([]) == "" and fx.vol_expr([{"t": 1, "v": 1}, {"t": 3, "v": 1.0}]) == "" and fx.vol_expr([{"t": "x"}]) == ""
    # 1.0 until 1 s → down to 0.2 at 2 s → stays → back to 1.0 at 5 s
    e = fx.vol_expr([{"t": 5, "v": 1}, {"t": 1, "v": 1}, {"t": 2, "v": 0.2}, {"t": 4, "v": 0.2}])
    _, l = lev(f"volume='{e}':eval=frame")
    assert l[0] == l[1] == 0.5 and 0.09 <= l[5] <= 0.11 and 0.09 <= l[7] <= 0.11 and l[11] >= 0.45 and 0.2 < l[3] < 0.5, l
    # the same points on a clip that starts 2 s into the video (music `at`): its t = 0 is the video's t = 2
    e2 = fx.vol_expr([{"t": 2, "v": 0.2}, {"t": 3, "v": 1}], 2.0)
    _, l2 = lev(f"volume='{e2}':eval=frame")
    assert 0.09 <= l2[0] <= 0.31 and l2[3] == 0.5, l2

    # music: fade-in 0 (starts at once), fade-out 2 s — different on each side
    chain, lab = fx.music_chain("[0:a]", 1, volume=1.0, duck=False, duration=6.0, fade=1.5, fade_in=0, fade_out=2.0)
    assert "afade=t=in" not in chain and "afade=t=out:st=4.000:d=2.00" in chain, chain
    chain, _ = fx.music_chain("[0:a]", 1, volume=1.0, duck=False, duration=6.0, fade=1.5)
    assert "afade=t=in:d=1.50" in chain and "afade=t=out:st=4.500:d=1.50" in chain and "eval=frame" not in chain      # default unchanged
    chain, _ = fx.music_chain("[0:a]", 1, volume=1.0, duck=False, duration=6.0, kf=[{"t": 0, "v": 0.3}, {"t": 2, "v": 1}])
    assert "eval=frame" in chain

    # pitch +12 semitones: one octave up, same length; speed 2×: half as long, same pitch
    def freq_len(filters):
        a, _ = lev("aformat=sample_rates=48000," + filters.rstrip(","))
        z = np.sum(np.abs(np.diff(np.signbit(a[800:-800]).astype(int)))) / 2 / ((len(a) - 1600) / 8000)
        return round(float(z)), round(len(a) / 8000, 2)
    assert fx.pitch_speed(0, 1) == "" and fx.pitch_speed(None, None) == ""
    f1, n1 = freq_len(fx.pitch_speed(12, 1))
    assert 860 <= f1 <= 900 and 5.9 <= n1 <= 6.1, (f1, n1)
    f2, n2 = freq_len(fx.pitch_speed(0, 2))
    assert 430 <= f2 <= 450 and 2.9 <= n2 <= 3.1, (f2, n2)
    f3, n3 = freq_len(fx.pitch_speed(-12, 0.5))
    assert 210 <= f3 <= 230 and 11.8 <= n3 <= 12.2, (f3, n3)


def test_voice_characters():
    """Every one-pick voice character runs through ffmpeg, keeps the length and is audible."""
    import subprocess
    from vividora.engine import effects as fx
    src = TMP / "vc_src.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=180:d=2,volume=0.5", "-f", "lavfi", "-i", "anoisesrc=d=2:c=pink:a=0.08",
                    "-filter_complex", "[0][1]amix=2,tremolo=f=4:d=0.8", "-ar", "48000", "-ac", "1", str(src)], check=True)   # a tone + breath ≈ a voice
    assert fx.voice_settings({"character": "junk"})["character"] == "none"
    assert "asetrate" not in fx.voice_chain({"preset": "off"}, 2.0)
    for c in fx.VOICE_CHARACTERS:
        ch = fx.voice_chain({"preset": "off", "character": c}, 2.0)
        out = TMP / f"vc_{c}.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", ch or "anull", "-ar", "48000", "-ac", "1", str(out)], check=True)
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                                 capture_output=True, text=True).stdout)
        assert 1.9 < d < 3.0, (c, d)          # big spaces ring on a little past the end
        vd = subprocess.run(["ffmpeg", "-v", "info", "-i", str(out), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
        mean = float(vd.split("mean_volume:")[1].split("dB")[0])
        assert mean > -45, (c, mean)


if __name__ == "__main__":
    try:
        test_volume_points_pitch_speed()
        test_music_start_and_at()
        test_text_helpers()
        test_line_cache_and_track()
        test_musictag()
        test_refanalyze()
        test_voice_level()
        test_voice_characters()
        print("OK")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
