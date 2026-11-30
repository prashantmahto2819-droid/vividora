"""Pattern Library: validation, built-ins load and are valid, CRUD + workspace isolation, built-ins read-only,
clone, Remotion owner-only, API routes. Runs in-process against a temp DB (no network).

    python3 tests/test_patterns.py
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-patterns-")
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"),
                   "ADMIN_PASSWORD": "test-pass-123", "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789",
                   "WEB_DIST": str(Path(TMP) / "nope"), "SAAS_MODE": "1", "SIGNUP_OPEN": "1", "INVITE_ONLY": "0",
                   "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij"})
os.environ.pop("OPERATOR_WORKSPACE", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from starlette.testclient import TestClient  # noqa: E402

from vividora import db  # noqa: E402
from vividora.app import create_app  # noqa: E402
from vividora.engine import patterns as P  # noqa: E402
from vividora.engine import scenejson  # noqa: E402

BUILTIN_IDS = {"kinetic_text_reel", "news_reel", "explainer", "product_explainer", "top5_listicle"}


def sample(**kw) -> dict:
    p = {"name": "मेरा pattern", "category": "other", "engine": "revideo", "size": "9:16", "target_seconds": 20,
         "language": "hi", "voice": {"preset": "", "speed": 1.0},
         "structure": [{"role": "hook", "scene_type": "kinetic_text", "max_words": 8, "duration_hint": 3},
                       {"role": "cta", "scene_type": "cta", "max_words": 6, "duration_hint": 3}],
         "style": {"caption_style": "hormozi", "highlight_color": "#FFD400", "font": "Mukta", "transitions": "fade", "callout_style": "box"},
         "music": {"mood": "calm", "ducking": True}, "brand_kit": None, "prompt_hints": "छोटा रखें"}
    p.update(kw)
    return p


class ValidationTests(unittest.TestCase):
    def test_sample_valid(self):
        ok, errs = P.validate_pattern(sample())
        self.assertTrue(ok, errs)

    def test_minimal_gets_defaults(self):
        ok, errs = P.validate_pattern({"name": "x", "structure": [{"role": "a", "scene_type": "title_card"}]})
        self.assertTrue(ok, errs)
        n = P.normalize({"name": "x", "size": "vertical", "structure": [{"role": "a", "scene_type": "chart", "max_words": "10"}]})
        self.assertEqual(n["size"], "9:16")
        self.assertEqual(n["structure"][0]["duration_hint"], scenejson.DEFAULT_DUR["chart"])
        self.assertEqual(n["structure"][0]["max_words"], 10)
        self.assertEqual(n["engine"], "revideo")

    def test_bad_values(self):
        cases = [
            ({"structure": [{"role": "a", "scene_type": "explosion"}]}, "scene_type"),
            ({"engine": "blender"}, "engine"),
            ({"size": "1:1"}, "size"),
            ({"target_seconds": 2}, "target_seconds"),
            ({"target_seconds": 500}, "target_seconds"),
            ({"name": ""}, "name"),
            ({"structure": []}, "structure"),
            ({"structure": [{"role": "", "scene_type": "cta"}]}, "role"),
            ({"structure": [{"role": "a", "scene_type": "cta", "max_words": 999}]}, "max_words"),
            ({"structure": [{"role": "a", "scene_type": "cta", "duration_hint": 99}]}, "duration_hint"),
            ({"structure": [{"role": f"r{i}", "scene_type": "cta", "duration_hint": 20} for i in range(10)]}, "कुल लंबाई"),
            ({"structure": [{"role": "a", "scene_type": "cta"}] * (P.MAX_ROWS + 1)}, "structure"),
            ({"category": "weird"}, "category"),
            ({"language": "fr"}, "language"),
            ({"voice": {"speed": 5}}, "voice.speed"),
            ({"voice": {"preset": "no_such_voice"}}, "voice.preset"),
            ({"style": {"font": "Comic Sans"}}, "style.font"),
            ({"style": {"highlight_color": "yellow"}}, "highlight_color"),
            ({"style": {"transitions": "spin"}}, "transitions"),
            ({"style": {"caption_style": "nope"}}, "caption_style"),
            ({"style": {"callout_style": "star"}}, "callout_style"),
            ({"prompt_hints": "x" * (P.MAX_HINTS + 1)}, "prompt_hints"),
        ]
        for patch, needle in cases:
            ok, errs = P.validate_pattern(sample(**patch))
            self.assertFalse(ok, patch)
            self.assertTrue(any(needle in e for e in errs), (patch, errs))
        self.assertFalse(P.validate_pattern("nope")[0])

    def test_builtins_load_and_valid(self):
        b = P.builtin()
        self.assertEqual(set(b), BUILTIN_IDS)
        for pid, p in b.items():
            ok, errs = P.validate_pattern(p)
            self.assertTrue(ok, (pid, errs))
            self.assertTrue(p["builtin"])
            self.assertIsNone(p["owner_id"])
            self.assertEqual(p["engine"], "revideo", pid)            # built-ins never default to Remotion
            self.assertTrue(p["prompt_hints"].strip(), pid)
            for k in P.KEYS:
                self.assertIn(k, p, (pid, k))
            secs = P.summary(p)["structure_seconds"]
            self.assertLessEqual(secs, p["target_seconds"] + 10, pid)   # structure roughly fits the target
        self.assertEqual(b["kinetic_text_reel"]["size"], "9:16")
        self.assertTrue(20 <= b["kinetic_text_reel"]["target_seconds"] <= 30)
        self.assertEqual(b["explainer"]["size"], "16:9")
        self.assertTrue(60 <= b["explainer"]["target_seconds"] <= 90)
        ex = {r["scene_type"] for r in b["explainer"]["structure"]}
        self.assertTrue({"title_card", "chart", "callout", "cta"} <= ex)
        news = [r["scene_type"] for r in b["news_reel"]["structure"]]
        self.assertTrue(3 <= news.count("image_kenburns") <= 4 and "lower_third" in news and news[-1] == "cta")
        self.assertIn("3D", b["product_explainer"]["description"])
        lst = b["top5_listicle"]["structure"]
        self.assertEqual(sum(1 for r in lst if r["role"].startswith("item_") and not r["role"].endswith("_title")), 5)
        # builtin() hands out copies
        b["news_reel"]["name"] = "changed"
        self.assertEqual(P.builtin()["news_reel"]["name"], "News Reel")


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cm = TestClient(create_app())
        cls.c = cls.cm.__enter__()
        tok = cls.c.post("/api/auth/login", json={"email": "admin@vividora.local", "password": "test-pass-123"}).json()["token"]
        cls.h = {"authorization": f"Bearer {tok}"}
        s = cls.c.post("/api/auth/signup", json={"email": "other@example.com", "password": "another-pass-123", "name": "Other", "workspace": "Other Co"})
        assert s.status_code in (200, 201), s.text
        cls.h2 = {"authorization": f"Bearer {s.json()['token']}"}
        me = cls.c.get("/api/auth/me", headers=cls.h).json()
        cls.u1 = db.get("users", me["user"]["id"])           # the full user row, as @require hands it to the API
        me2 = cls.c.get("/api/auth/me", headers=cls.h2).json()
        cls.u2 = db.get("users", me2["user"]["id"])
        cls.c.cookies.clear()                                  # only the bearer header decides who is asking

    @classmethod
    def tearDownClass(cls):
        cls.cm.__exit__(None, None, None)

    def test_01_list_has_builtins_and_options(self):
        r = self.c.get("/api/patterns", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertTrue(BUILTIN_IDS <= {p["id"] for p in d["patterns"]})
        self.assertEqual(d["options"]["scene_types"], list(scenejson.SCENE_TYPES))
        self.assertEqual({e["name"] for e in d["engines"]}, {"revideo", "remotion", "ffmpeg"})
        self.assertIn("rows", d["patterns"][0])
        self.assertTrue(d["can_remotion"])           # the first workspace's admin = server owner
        self.assertFalse(self.c.get("/api/patterns", headers=self.h2).json()["can_remotion"])
        self.assertEqual(self.c.get("/api/patterns").status_code, 401)
        self.assertEqual(self.c.get("/api/patterns/news_reel", headers=self.h).json()["name"], "News Reel")
        self.assertEqual(self.c.get("/api/patterns/nope", headers=self.h).status_code, 404)

    def test_02_crud_and_isolation(self):
        r = self.c.post("/api/patterns", json={**sample(), "id": "news_reel"}, headers=self.h)
        self.assertEqual(r.status_code, 201, r.text)
        p = r.json()
        self.assertNotEqual(p["id"], "news_reel")
        self.assertFalse(p["builtin"])
        self.assertEqual(p["owner_id"], self.u1["id"])
        self.assertTrue(p["created_at"])
        pid = p["id"]
        # invalid → 422 with all errors
        r = self.c.post("/api/patterns", json=sample(engine="x", structure=[{"role": "a", "scene_type": "zzz"}]), headers=self.h)
        self.assertEqual(r.status_code, 422)
        self.assertGreaterEqual(len(r.json()["errors"]), 2)
        # update (partial body merges into the stored pattern)
        r = self.c.put(f"/api/patterns/{pid}", json={"name": "नया नाम", "target_seconds": 30}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["name"], "नया नाम")
        self.assertEqual(r.json()["structure"][0]["role"], "hook")
        self.assertEqual(self.c.get(f"/api/patterns/{pid}", headers=self.h).json()["target_seconds"], 30)
        self.assertEqual(self.c.put(f"/api/patterns/{pid}", json={"size": "4:3"}, headers=self.h).status_code, 422)
        # another workspace sees nothing and can change nothing
        self.assertEqual(self.c.get(f"/api/patterns/{pid}", headers=self.h2).status_code, 404)
        self.assertNotIn(pid, {x["id"] for x in self.c.get("/api/patterns", headers=self.h2).json()["patterns"]})
        self.assertEqual(self.c.put(f"/api/patterns/{pid}", json={"name": "hack"}, headers=self.h2).status_code, 404)
        self.assertEqual(self.c.delete(f"/api/patterns/{pid}", headers=self.h2).status_code, 404)
        self.assertEqual(self.c.post(f"/api/patterns/{pid}/clone", json={}, headers=self.h2).status_code, 404)
        self.assertIsNone(P.get_pattern(pid, self.u2))
        self.assertIsNotNone(P.get_pattern(pid, self.u1))
        self.assertIsNone(P.get_pattern(pid))                 # no user → built-ins only
        mine = self.c.get("/api/patterns?mine=1", headers=self.h).json()["patterns"]
        self.assertEqual([x["id"] for x in mine], [pid])
        # delete
        self.assertEqual(self.c.delete(f"/api/patterns/{pid}", headers=self.h).status_code, 200)
        self.assertEqual(self.c.get(f"/api/patterns/{pid}", headers=self.h).status_code, 404)
        self.assertEqual(self.c.delete(f"/api/patterns/{pid}", headers=self.h).status_code, 404)

    def test_03_builtin_read_only_and_clone(self):
        self.assertEqual(self.c.put("/api/patterns/explainer", json={"name": "x"}, headers=self.h).status_code, 403)
        self.assertEqual(self.c.delete("/api/patterns/explainer", headers=self.h).status_code, 403)
        with self.assertRaises(P.PatternError):
            P.save_pattern({**P.builtin()["explainer"]}, self.u1)
        with self.assertRaises(P.PatternError):
            P.delete_pattern("explainer", self.u1)
        r = self.c.post("/api/patterns/explainer/clone", json={}, headers=self.h2)
        self.assertEqual(r.status_code, 201, r.text)
        cp = r.json()
        self.assertEqual(cp["name"], "Explainer (copy)")
        self.assertFalse(cp["builtin"])
        self.assertEqual(cp["structure"], P.builtin()["explainer"]["structure"])
        r = self.c.post(f"/api/patterns/{cp['id']}/clone", json={"name": "दूसरी copy"}, headers=self.h2)
        self.assertEqual(r.json()["name"], "दूसरी copy")
        self.assertNotEqual(r.json()["id"], cp["id"])
        self.assertEqual(self.c.put(f"/api/patterns/{cp['id']}", json={"prompt_hints": "मेरे hints"}, headers=self.h2).json()["prompt_hints"], "मेरे hints")
        self.assertNotEqual(P.builtin()["explainer"]["prompt_hints"], "मेरे hints")
        self.assertEqual(self.c.post("/api/patterns/nope/clone", json={}, headers=self.h).status_code, 404)

    def test_04_remotion_owner_only_and_brand_kit(self):
        r = self.c.post("/api/patterns", json=sample(engine="remotion"), headers=self.h2)
        self.assertEqual(r.status_code, 403, r.text)
        self.assertIn("Remotion", r.json()["error"])
        r = self.c.post("/api/patterns", json=sample(engine="remotion"), headers=self.h)
        self.assertEqual(r.status_code, 201, r.text)
        rid = r.json()["id"]
        self.assertEqual(self.c.put(f"/api/patterns/{rid}", json={"name": "still remotion"}, headers=self.h).status_code, 200)
        # cloning: the owner keeps Remotion, anyone else in the workspace gets Revideo
        self.assertEqual(P.clone_pattern(rid, self.u1)["engine"], "remotion")
        editor = {**self.u1, "role": "editor"}
        self.assertEqual(P.clone_pattern(rid, editor)["engine"], "revideo")
        with self.assertRaises(P.PatternError) as cm:
            P.save_pattern(sample(engine="remotion"), editor)
        self.assertEqual(cm.exception.status, 403)
        # brand kit must be a channel of the same workspace
        ch1 = self.c.get("/api/channels", headers=self.h).json()[0]["id"]
        ch2 = db.new_id()
        with db.tx() as c:
            db.insert(c, "channels", {"id": ch2, "workspace_id": self.u2["workspace_id"], "name": "Other ch", "language": "hi",
                                      "color": "#F2B33D", "settings": {}, "created_at": db.now(), "updated_at": db.now()})
        r = self.c.post("/api/patterns", json=sample(brand_kit=ch1), headers=self.h)
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["brand_kit"], ch1)
        self.assertEqual(self.c.post("/api/patterns", json=sample(brand_kit=ch2), headers=self.h).status_code, 422)

    def test_05_viewer_role_cannot_write(self):
        r = self.c.post("/api/users", json={"email": "viewer@example.com", "password": "viewer-pass-123", "name": "V", "role": "viewer"}, headers=self.h)
        if r.status_code not in (200, 201):
            self.skipTest(f"cannot create viewer: {r.text[:120]}")
        tok = self.c.post("/api/auth/login", json={"email": "viewer@example.com", "password": "viewer-pass-123"}).json().get("token")
        hv = {"authorization": f"Bearer {tok}"}
        self.assertEqual(self.c.get("/api/patterns", headers=hv).status_code, 200)
        self.assertEqual(self.c.post("/api/patterns", json=sample(), headers=hv).status_code, 403)
        self.assertEqual(self.c.post("/api/patterns/news_reel/clone", json={}, headers=hv).status_code, 403)

    def test_06_contract_functions(self):
        lst = P.list_patterns(self.u1)
        self.assertTrue(BUILTIN_IDS <= {p["id"] for p in lst})
        self.assertEqual([p["id"] for p in lst[:5]], [p for p in P.builtin()])   # built-ins first
        self.assertEqual({p["id"] for p in P.list_patterns(None)}, BUILTIN_IDS)
        saved = P.save_pattern(sample(name="contract"), self.u1)
        self.assertTrue(saved["id"] and not saved["builtin"])
        again = P.save_pattern({**saved, "name": "contract 2"}, self.u1)
        self.assertEqual(again["id"], saved["id"])
        self.assertEqual(db.get("patterns", saved["id"])["name"], "contract 2")
        with self.assertRaises(P.PatternError) as cm:
            P.save_pattern(sample(name=""), self.u1)
        self.assertTrue(cm.exception.errors)
        self.assertTrue(P.delete_pattern(saved["id"], self.u1))


if __name__ == "__main__":
    unittest.main(verbosity=1)
