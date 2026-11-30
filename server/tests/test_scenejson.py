"""Scene JSON v1: parse, validate (Hindi + English messages), normalize, and the JSON Schema staying in step.
Pure functions — no server, no media. Run: python3 tests/test_scenejson.py"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
_tmp = tempfile.mkdtemp(prefix="vividora-scenejson-")
os.environ.setdefault("DATA_ROOT", _tmp)
os.environ.setdefault("MEDIA_ROOT", _tmp)
os.environ.setdefault("DATABASE_PATH", str(Path(_tmp) / "v.db"))

from vividora.engine import scenejson as S  # noqa: E402

REPO = ROOT.parent
SCHEMA = REPO / "docs" / "scene-json.schema.json"
SAMPLE = REPO / "render-service" / "samples" / "hindi-motivation-reel.json"


def doc(*scenes, **top):
    return {"version": 1, "scenes": list(scenes) or [{"type": "title_card", "text": "नमस्ते"}], **top}


class ParseTests(unittest.TestCase):
    def test_fenced_llm_output(self):
        d = S.parse('यह रहा:\n```json\n{"version": 1, "scenes": [{"type": "cta", "text": "Follow"}]}\n```\nधन्यवाद')
        self.assertEqual(d["scenes"][0]["type"], "cta")

    def test_bad_json_message(self):
        with self.assertRaises(S.SceneError) as cm:
            S.parse('{"version": 1, "scenes": [}')
        self.assertIn("invalid JSON", str(cm.exception))
        self.assertIn("JSON पढ़ा नहीं गया", str(cm.exception))
        with self.assertRaises(S.SceneError):
            S.parse("no json here")


class ValidateTests(unittest.TestCase):
    def errs(self, d):
        return S.validate(d)[0]

    def test_minimal_ok(self):
        self.assertEqual(self.errs(doc()), [])

    def test_sample_is_valid(self):
        d = json.loads(SAMPLE.read_text(encoding="utf-8"))
        errors, warnings = S.validate(d)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        n = S.normalize(d)
        self.assertTrue(20 <= n["video"]["duration"] <= 30, n["video"]["duration"])
        self.assertEqual((n["video"]["w"], n["video"]["h"]), (1080, 1920))
        self.assertGreaterEqual(sum(s["type"] == "kinetic_text" for s in n["scenes"]), 3)

    def test_messages_are_bilingual_with_paths(self):
        e = self.errs(doc({"type": "kinetic_text"}))
        self.assertTrue(any(x.startswith("scenes[0].text: ") and "ज़रूरी" in x and "required" in x for x in e), e)

    def test_bad_values(self):
        d = doc({"type": "title_card", "text": "x", "duration": "3", "style": {"anim": "explode", "color": "red"}},
                {"type": "image_kenburns"}, {"type": "video_clip", "video": "../etc/passwd"},
                {"type": "chart", "chart": {"values": [1, 2], "labels": ["a"]}}, {"type": "nope"},
                video={"size": "720x1280", "fps": 29})
        e = "\n".join(self.errs(d))
        for frag in ("scenes[0].duration", "scenes[0].style.anim", "scenes[0].style.color", "scenes[1].image",
                     "scenes[2].video", "scenes[3].chart.labels", "scenes[4].type", "video.size", "video.fps"):
            self.assertIn(frag, e)

    def test_version_and_scenes_required(self):
        self.assertTrue(any("version" in x for x in self.errs({"version": 2, "scenes": [{"type": "cta", "text": "x"}]})))
        self.assertTrue(any(x.startswith("scenes:") for x in self.errs({"version": 1})))
        self.assertTrue(any(x.startswith("scenes:") for x in self.errs({"version": 1, "scenes": []})))
        self.assertTrue(self.errs("not a dict"))

    def test_unknown_keys_warn_only(self):
        errors, warnings = S.validate(doc({"type": "cta", "text": "x", "colour": "#fff"}, mood="happy"))
        self.assertEqual(errors, [])
        self.assertTrue(any("scenes[0].colour" in w for w in warnings))
        self.assertTrue(any(w.startswith("mood") for w in warnings))

    def test_words(self):
        bad = doc({"type": "kinetic_text", "text": "a b", "words": [{"w": "a"}, {"t": 1}, "x"]})
        e = "\n".join(self.errs(bad))
        self.assertIn("words[0].t", e)
        self.assertIn("words[1].w", e)
        self.assertIn("words[2]", e)

    def test_assets(self):
        ok = doc({"type": "image_kenburns", "image": "https://x.test/a.jpg"}, {"type": "image_kenburns", "image": "lib/a.jpg"},
                 {"type": "image_kenburns", "image": "/media/a.jpg"})
        self.assertEqual(self.errs(ok), [])
        self.assertTrue(self.errs(doc({"type": "image_kenburns", "image": "file:///etc/passwd"})))
        self.assertTrue(self.errs(doc({"type": "image_kenburns", "image": "ftp://x/a.jpg"})))

    def test_check_raises(self):
        with self.assertRaises(S.SceneError) as cm:
            S.check(doc({"type": "cta"}))
        self.assertIn("Scene JSON में गलती", str(cm.exception))
        self.assertEqual(len(cm.exception.errors), 1)


class NormalizeTests(unittest.TestCase):
    def test_defaults(self):
        n = S.normalize(doc({"type": "kinetic_text", "text": "सपने वो नहीं जो हम सोते हुए देखते हैं"},
                            {"type": "cta", "text": "Follow", "button": "Follow"}))
        v = n["video"]
        self.assertEqual((v["w"], v["h"], v["fps"]), (1080, 1920, 30))
        self.assertEqual(v["brand"]["colors"]["primary"], "#FFD400")
        a, b = n["scenes"]
        self.assertEqual((a["id"], a["at"], a["transition"]), ("s1", 0.0, "cut"))
        self.assertEqual((b["at"], b["transition"]), (a["duration"], "fade"))
        self.assertEqual(v["duration"], round(a["duration"] + b["duration"], 3))
        self.assertEqual(a["style"]["font"], "Mukta")
        self.assertEqual(a["style"]["font_px"], round(0.09 * 1080))
        self.assertEqual(len(a["words"]), 9)
        self.assertEqual([w["p"] for w in a["words"]], [0, 0, 0, 1, 1, 1, 2, 2, 2])
        ts = [w["t"] for w in a["words"]]
        self.assertEqual(ts, sorted(ts))
        self.assertTrue(all(0 <= t < a["duration"] for t in ts))
        self.assertNotIn("words", b)

    def test_aliases_and_colours(self):
        n = S.normalize(doc({"type": "title_card", "text": "x", "style": {"color": "#fff"}, "bg": {"gradient": ["#000", "#123456"]}},
                            video={"size": "16:9", "brand": {"colors": {"primary": "#abc"}, "fonts": {"heading": "Comic Sans"}}}))
        self.assertEqual((n["video"]["w"], n["video"]["h"]), (1920, 1080))
        sc = n["scenes"][0]
        self.assertEqual(sc["style"]["color"], "#FFFFFF")
        self.assertEqual(sc["style"]["highlight"], "#AABBCC")
        self.assertEqual(sc["bg"]["gradient"], ["#000000", "#123456"])
        self.assertEqual(n["video"]["brand"]["fonts"]["heading"], "Mukta")   # unknown family → default
        self.assertEqual(sc["style"]["per_page"], 5)                          # wider frame, more words per page

    def test_clamps(self):
        n = S.normalize(doc({"type": "title_card", "text": "x", "duration": 0.1}, {"type": "title_card", "text": "y", "duration": 99}))
        self.assertEqual([s["duration"] for s in n["scenes"]], [S.MIN_SCENE, S.MAX_SCENE])

    def test_total_cap(self):
        n = S.normalize(doc(*[{"type": "title_card", "text": str(i), "duration": 25} for i in range(10)]))
        self.assertLessEqual(n["video"]["duration"], S.MAX_TOTAL)
        self.assertEqual(n["video"]["duration"], S.MAX_TOTAL)
        self.assertEqual(len(n["scenes"]), 8)          # 7 × 25 = 175, the 8th is cut to 5 s

    def test_words_extend_scene_and_sorted(self):
        n = S.normalize(doc({"type": "kinetic_text", "text": "a b c", "duration": 2,
                             "words": [{"w": "c", "t": 3.0}, {"w": "a", "t": 0.1, "e": True}, {"w": "b", "t": 1}]}))
        sc = n["scenes"][0]
        self.assertEqual([w["w"] for w in sc["words"]], ["a", "b", "c"])
        self.assertGreaterEqual(sc["duration"], 3.5)
        self.assertTrue(sc["words"][0]["e"])
        self.assertTrue(all(w["d"] > 0 for w in sc["words"]))

    def test_fit_to_voice(self):
        n = S.normalize(doc({"type": "title_card", "text": "x", "duration": 3}), voice_duration=6.0)
        self.assertAlmostEqual(n["video"]["duration"], 6.3, places=3)
        n2 = S.normalize(doc({"type": "title_card", "text": "x", "duration": 3}, audio={"fit_to_voice": False}), voice_duration=6.0)
        self.assertEqual(n2["video"]["duration"], 3.0)

    def test_idempotent(self):
        d = json.loads(SAMPLE.read_text(encoding="utf-8"))
        once = S.normalize(d)
        self.assertEqual(S.validate(once)[0], [])
        self.assertEqual(S.validate(once)[1], [])
        self.assertEqual(S.normalize(once), once)

    def test_does_not_mutate_input(self):
        d = doc({"type": "kinetic_text", "text": "a b"})
        before = json.dumps(d, sort_keys=True)
        S.normalize(d)
        self.assertEqual(json.dumps(d, sort_keys=True), before)

    def test_assets_list(self):
        n = S.normalize(doc({"type": "image_kenburns", "image": "a.jpg", "bg": {"video": "b.mp4"}},
                            video={"brand": {"logo": "logo.png", "fonts": {"heading": "brand.ttf"}}},
                            audio={"voice": "v.wav", "music": "m.mp3"}))
        self.assertEqual(set(S.assets(n)), {"a.jpg", "b.mp4", "logo.png", "brand.ttf", "v.wav", "m.mp3"})


class SchemaTests(unittest.TestCase):
    """docs/scene-json.schema.json must say the same as scenejson.py."""

    def test_enums_match(self):
        sch = json.loads(SCHEMA.read_text(encoding="utf-8"))
        d = sch["$defs"]
        self.assertEqual(tuple(d["scene"]["properties"]["type"]["enum"]), S.SCENE_TYPES)
        self.assertEqual(tuple(d["style"]["properties"]["anim"]["enum"]), S.ANIMS)
        self.assertEqual(tuple(d["style"]["properties"]["position"]["enum"]), S.POSITIONS)
        self.assertEqual(tuple(d["style"]["properties"]["size"]["enum"]), tuple(S.FONT_SIZES))
        self.assertEqual(tuple(d["scene"]["properties"]["transition"]["enum"]), S.TRANSITIONS)
        self.assertEqual(tuple(sch["properties"]["video"]["properties"]["fps"]["enum"]), S.FPS)
        self.assertEqual(set(sch["properties"]["video"]["properties"]["size"]["enum"]), set(S.SIZES) | set(S.SIZE_ALIASES))
        self.assertEqual(set(d["scene"]["properties"]), S.SCENE_KEYS)
        self.assertEqual(set(d["style"]["properties"]), S.STYLE_KEYS)
        self.assertEqual(set(sch["properties"]["audio"]["properties"]), S.AUDIO_KEYS)
        self.assertEqual(d["scene"]["properties"]["duration"]["minimum"], 0.1)
        req = [c["then"]["required"] for c in d["scene"]["allOf"]]
        self.assertIn(["text"], req)


if __name__ == "__main__":
    unittest.main(verbosity=2)
