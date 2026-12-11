"""Montage song from a reel link (/library/from-link), AI music with ACE-Step 1.5 (fal + self-hosted), AI SFX, ccMixter.
Run: python3 tests/test_music_link_ai.py"""
from __future__ import annotations

import base64
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vividora-mla-")
BIN = Path(TMP) / "bin"
BIN.mkdir()
os.environ.update({"DATA_ROOT": TMP, "DATABASE_PATH": str(Path(TMP) / "t.db"), "MEDIA_ROOT": str(Path(TMP) / "m"), "ADMIN_PASSWORD": "test-pass-123",
                   "SECRET_KEY": "unit-test-secret-key-that-is-long-enough-0123456789", "WEB_DIST": str(Path(TMP) / "nope"),
                   "WORKER_TOKEN": "unit-test-worker-token-0123456789-abcdefghij", "PATH": f"{BIN}:{os.environ['PATH']}"})
for k in ("FAL_KEY", "ACESTEP_URL", "AI_MUSIC_ENGINE", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# a stand-in yt-dlp: writes a 6 s mp3 where -o points and prints "title\tuploader\tduration" like --print does
(BIN / "yt-dlp").write_text("""#!/usr/bin/env python3
import subprocess, sys
a = sys.argv[1:]
url = a[-1]
if "private" in url:
    sys.stderr.write("ERROR: [Instagram] This content is private; login required. Use --cookies"); sys.exit(1)
out = a[a.index("-o") + 1].replace("%(ext)s", "mp3")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=6", "-c:a", "libmp3lame", out], check=True)
print("Viral Reel Song\\tsome_creator\\t6.0")
""")
(BIN / "yt-dlp").chmod((BIN / "yt-dlp").stat().st_mode | stat.S_IEXEC)

from starlette.testclient import TestClient  # noqa: E402

from vividora import service  # noqa: E402
from vividora.api import library  # noqa: E402
from vividora.app import create_app  # noqa: E402
from vividora.engine import aimusic, aisfx  # noqa: E402


def mp3_bytes(d=3.0) -> bytes:
    p = Path(TMP) / f"s{d}.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f=300:d={d}", "-c:a", "libmp3lame", str(p)], check=True)
    return p.read_bytes()


def dur(p) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout)


def main():
    # ---- link checks
    assert library.link_ok("https://www.instagram.com/reel/C0abc/") and library.link_ok("https://youtube.com/shorts/x") and library.link_ok("https://fb.watch/x")
    assert not library.link_ok("https://instagram.com.evil.io/r") and not library.link_ok("file:///etc/passwd") and not library.link_ok("http://127.0.0.1/x")
    print("PASS link allowlist")

    data_url = "data:audio/mpeg;base64," + base64.b64encode(mp3_bytes()).decode()

    # ---- ACE-Step on fal: instrumental vs song bodies
    os.environ["FAL_KEY"] = "test"
    seen = []

    def fal(model, body, **kw):
        seen.append((model, body))
        return {"audio": {"url": data_url}, "audios": [{"audio": {"url": data_url}, "seed": 1}]}

    out = aimusic.generate(aimusic.build_prompt("calm", "", genre="sufi"), 30, Path(TMP) / "a.mp3", engine="ace", fal=fal)
    m, b = seen[-1]
    assert m == "fal-ai/ace-step-1.5" and b["lyrics"] == "[Instrumental]" and b["duration"] == 30 and "vocal_language" not in b, b
    assert "Instrumental only" in b["prompt"] and "Sufi" in b["prompt"] and dur(out) > 2
    aimusic.generate(aimusic.build_prompt(None, "माँ", genre="bollywood", vocals=True, language="hi"), 45, Path(TMP) / "b.mp3",
                     engine="ace", lyrics="[Verse]\nमाँ तेरी ममता\n[Chorus]\nतू ही है", language="hi", bpm=96, fal=fal)
    b = seen[-1][1]
    assert b["vocal_language"] == "hi" and b["lyrics"].startswith("[Verse]") and b["bpm"] == 96 and "Sung in Hindi" in b["prompt"], b
    aimusic.generate("x", 500, Path(TMP) / "c.mp3", engine="cassette", fal=fal)
    assert seen[-1][0] == aimusic.model() and seen[-1][1]["duration"] == 180
    assert aimusic.estimate_usd(60, "ace") > aimusic.estimate_usd(60, "cassette") > 0 and aimusic.estimate_usd(60, "ace_self") == 0
    print("PASS ACE-Step on fal (instrumental / Hindi song / cassette)")

    # ---- self-hosted ACE-Step api_server
    os.environ["ACESTEP_URL"] = "http://gpu-box:8001"
    calls = []
    raw = mp3_bytes(4.0)

    def http(path, data):
        calls.append((path, data))
        if path == "/release_task":
            return {"data": {"task_id": "t1"}, "code": 200}
        if path == "/query_result":
            return {"data": [{"task_id": "t1", "status": 1, "result": json.dumps([{"file": "/v1/audio?path=%2Ftmp%2Fout.mp3"}])}]}
        if path.startswith("GET "):
            assert path == "GET http://gpu-box:8001/v1/audio?path=%2Ftmp%2Fout.mp3", path
            return raw
        raise AssertionError(path)

    assert aimusic.default_engine() == "ace_self"
    out = aimusic.generate("lofi beat", 20, Path(TMP) / "self.mp3", http=http)
    rel = calls[0][1]
    assert rel["audio_duration"] == 20 and rel["audio_format"] == "mp3" and rel["lyrics"] == "[Instrumental]" and dur(out) > 3
    assert aimusic._status_of({"data": [{"status": 0}]}) == 0 and aimusic._status_of([{"status": "2"}]) == 2
    os.environ.pop("ACESTEP_URL")
    print("PASS self-hosted ACE-Step server")

    # ---- AI SFX
    got = {}

    def sfx_fal(model, body, **kw):
        got.update(model=model, body=body)
        return {"audio": {"url": data_url}}

    out = aisfx.generate("  whoosh   transition ", Path(TMP) / "w.mp3", seconds=99, loop=True, fal=sfx_fal)
    assert got["model"] == "fal-ai/elevenlabs/sound-effects/v2" and got["body"] == {"text": "whoosh transition", "prompt_influence": 0.4, "loop": True, "duration_seconds": 22.0}
    assert out.exists()
    print("PASS AI SFX")

    # ---- ccMixter rows
    rows = [{"upload_name": "Sunny", "user_real_name": "A", "license_url": "http://creativecommons.org/licenses/by/3.0/", "license_name": "Attribution",
             "file_page_url": "https://ccmixter.org/files/a/1", "files": [{"download_url": "http://ccmixter.org/content/a/sunny.mp3", "file_format_info": {"ps": "3:05"}}]},
            {"upload_name": "NC one", "license_url": "http://creativecommons.org/licenses/by-nc/3.0/", "files": [{"download_url": "https://x/y.mp3"}]},
            {"upload_name": "zip only", "license_url": "http://creativecommons.org/licenses/by/3.0/", "files": [{"download_url": "https://x/y.zip"}]}]
    it = library.ccmixter_items(rows)
    assert len(it) == 1 and it[0]["url"] == "https://ccmixter.org/content/a/sunny.mp3" and it[0]["duration"] == 185 and "credit: A" in it[0]["license"], it
    assert library.ccmixter_items({"bad": 1}) == []
    print("PASS ccMixter parsing")

    os.environ.pop("FAL_KEY")
    with TestClient(create_app()) as c:
        h = {"authorization": "Bearer " + c.post("/api/auth/login", json={"email": "admin@vividora.local", "password": "test-pass-123"}).json()["token"]}
        # ---- reel link → library music
        r = c.post("/api/library/from-link", headers=h, json={"url": "https://www.instagram.com/reel/C0abc/?igsh=1"})
        assert r.status_code == 201, r.text
        item = r.json()
        assert item["kind"] == "music" and item["name"] == "Viral Reel Song" and item["source"] == "link"
        assert item["meta"]["song_link"] == "https://www.instagram.com/reel/C0abc/?igsh=1" and item["meta"]["duration"] > 5
        assert service._music_link(item["workspace_id"], item["id"]) == item["meta"]["song_link"]
        assert service._music_link("other-ws", item["id"]) == ""
        r = c.post("/api/library/from-link", headers=h, json={"url": "https://www.instagram.com/reel/private1/"})
        assert r.status_code == 502 and "cookies" in r.json()["error"], r.text
        assert c.post("/api/library/from-link", headers=h, json={"url": "https://evil.example/x"}).status_code == 422
        print("PASS reel link → Library music (+ song link remembered)")

        # ---- music / sfx endpoints without keys
        mo = c.get("/api/music/moods", headers=h).json()
        assert {e["id"] for e in mo["engines"]} == {"ace", "ace_self", "cassette"} and not mo["ready"] and "bollywood" in mo["genres"]
        assert c.post("/api/library/sfx-ai", headers=h, json={"text": "boom"}).status_code == 409
        assert c.post("/api/library/sfx-ai", headers=h, json={"text": "  "}).status_code == 422
        assert c.get("/api/library/sfx-ai", headers=h).json()["ideas"]
        os.environ["FAL_KEY"] = "test"
        r = c.post("/api/music/generate", headers=h, json={"engine": "ace", "song": True, "text": "दोस्ती", "seconds": 60})
        assert r.status_code == 422 and "lyrics" in r.json()["error"], r.text           # no AI key and no lyrics
        os.environ.pop("FAL_KEY")
    print("PASS api")
    print("ALL PASS")


if __name__ == "__main__":
    main()
