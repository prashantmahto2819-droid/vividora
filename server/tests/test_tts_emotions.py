"""Voice emotions: inline tags split the text, each engine gets the emotion in its own terms, the rest gets
pace / pitch / loudness, captions never show the tags, and a whole voice-over can carry one emotion.
Run: python3 tests/test_tts_emotions.py"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["VIVIDORA_TTS"] = "fake"
from vividora.engine import dub, tts  # noqa: E402


class Spy(tts.FakeBackend):
    def __init__(self):
        self.calls = []

    def synth(self, text, voice, lang, speed, out):
        self.calls.append((text, dict(voice)))
        return super().synth(text, voice, lang, speed, out)


def main():
    assert tts.split_emotions("[खुश] आज बड़ी ख़ुशख़बरी है! [दुखी] पर एक बुरी ख़बर भी। [normal] ठीक है।") == [
        ("happy", "आज बड़ी ख़ुशख़बरी है!"), ("sad", "पर एक बुरी ख़बर भी।"), ("neutral", "ठीक है।")]
    assert tts.split_emotions("[Excited] Let's go [pause 0.5] now", "calm") == [("excited", "Let's go [pause 0.5] now")]
    assert tts.split_emotions("बिना tag", "sad") == [("sad", "बिना tag")]
    assert tts.plain_text("[गुस्सा] यह *ग़लत* है [pause 1] [normal] ठीक") == "यह ग़लत है ठीक"
    assert [w["w"] for w in tts.word_times("[खुश] हाँ जी", 0, 1)] == ["हाँ", "जी"]
    assert tts.split_emotions("[Rohit] नमस्ते") == [("neutral", "[Rohit] नमस्ते")]  # a speaker tag is not an emotion
    assert tts.speaker_of("[खुश] नमस्ते")[0] is None and tts.speaker_of("[Rohit] नमस्ते")[0] == "Rohit"
    assert [it.get("speaker") for it in tts.script_lines("Rohit: [गुस्सा] चुप रहो।\n[दुखी] माफ़ करना।")] == ["Rohit", "Rohit"]
    cb = {"id": "fal_cb_hindi", "engine": "fal", "fal_model": "fal-ai/chatterbox/text-to-speech/multilingual"}
    v, acts = tts.emotional_voice(cb, "angry")
    assert acts and v["fal_exaggeration"] > 1.0 and v["emotion"] == "angry"
    assert tts.emotional_voice(cb, "calm")[0]["fal_exaggeration"] < 0.5
    mm = {"id": "rp_mm_wise", "engine": "runpod", "rp_model": "minimax-speech-02-hd"}
    assert tts.emotional_voice(mm, "fearful")[0]["rp_emotion"] == "fearful" and tts.emotional_voice(mm, "excited")[0]["rp_emotion"] == "happy"
    el = {"id": "el_rachel", "engine": "elevenlabs", "elevenlabs_settings": {"similarity_boost": 0.75}}
    es = tts.emotional_voice(el, "dramatic")[0]["elevenlabs_settings"]
    assert es["style"] >= 0.7 and es["similarity_boost"] == 0.75
    pa = {"id": "hi_rani_news", "engine": "parler", "description": "Rani speaks in a clear style at a moderate pace with a neutral tone. Very clear audio."}
    d = tts.emotional_voice(pa, "sad")[0]["description"]
    assert d.startswith("Rani speaks in a sad") and "neutral tone" not in d, d
    ko = {"id": "hi_kokoro_alpha", "engine": "kokoro"}
    v, acts = tts.emotional_voice(ko, "sad")
    assert not acts and "atempo=0.9" in tts.prosody_filter("sad", acts)
    assert tts.prosody_filter("neutral", False) == "" and tts.emotional_voice(ko, "neutral") == (ko, False)
    # synth_text: the tags reach the backend as separate calls with their emotion; the output gets longer when sad
    with tempfile.TemporaryDirectory() as td:
        sp = Spy()
        tts.synth_text(sp, "[खुश] आज ख़ुशी का दिन है। [दुखी] पर कल दुख था।", {**cb}, "hi", 1.0, Path(td), "t")
        assert [c[1].get("emotion") for c in sp.calls] == ["happy", "sad"] and all("[" not in c[0] for c in sp.calls), sp.calls
        a = tts.wav_seconds(tts.synth_text(tts.FakeBackend(), "एक दो तीन चार पाँच छह", {**ko}, "hi", 1.0, Path(td), "n"))
        b = tts.wav_seconds(tts.synth_text(tts.FakeBackend(), "[दुखी] एक दो तीन चार पाँच छह", {**ko}, "hi", 1.0, Path(td), "s"))
        assert b > a * 1.05, (a, b)
        sp2 = Spy()
        tts.synth_text(sp2, "पूरा text", {**mm, "emotion": "angry"}, "hi", 1.0, Path(td), "w")
        assert sp2.calls[0][1]["rp_emotion"] == "angry"
    # the dub job and the voice cast carry it
    assert dub.resolve_voice("fal_cb_hindi", None, "hi", "excited")["emotion"] == "excited"
    assert "emotion" not in dub.resolve_voice("fal_cb_hindi", None, "hi", "neutral")
    assert tts.line_key("x", {"id": "a", "emotion": "sad"}, "hi", 1, 0, "fal") != tts.line_key("x", {"id": "a"}, "hi", 1, 0, "fal")
    print("ALL PASS")


if __name__ == "__main__":
    main()
