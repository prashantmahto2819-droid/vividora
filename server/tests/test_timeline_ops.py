"""Timeline edit operations (engine/timeline_ops.py) — what /api/v1 editing and the MCP server use. Run: python3 tests/test_timeline_ops.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vividora.engine import timeline_ops as T  # noqa: E402

LIB = {"v1": {"id": "v1", "kind": "broll", "name": "beach.mp4", "meta": {"duration": 6}}, "st": {"id": "st", "kind": "sticker", "name": "fire.png"},
       "sfx": {"id": "sfx", "kind": "sfx", "name": "whoosh.mp3"}, "song": {"id": "song", "kind": "music", "name": "song.mp3"},
       "font": {"id": "font", "kind": "font", "name": "a.ttf"}}
P = {"id": "p1", "title": "talk", "status": "review_cuts", "meta": {"duration": 30.0},
     "edl": {"duration": 30.0, "cuts": [{"id": "k1", "start": 10, "end": 12, "enabled": True, "reason": "silence"}]},
     "settings": {"render": {"effects": {"titles": [], "broll": [], "sfx": []}}}, "transcript": {"segments": [{"start": 0, "end": 2, "text": "नमस्ते"}]}}
lib = LIB.get


def err(ops, has):
    try:
        T.apply(P, ops, lib)
    except T.OpError as e:
        assert has in str(e), (has, str(e))
        return
    raise AssertionError(f"expected error {has!r}")


def main():
    assert T.out_duration(P) == 28.0
    render, edl, res = T.apply(P, [
        {"op": "add_title", "text": "पहला point", "start": 1, "anim_in": "slide_up"},
        {"op": "add_clip", "library_id": "v1", "start": 3},
        {"op": "add_clip", "library_id": "st", "start": 5, "end": 7, "anim_loop": "float"},
        {"op": "add_sound", "library_id": "sfx", "at": 3, "volume": 0.5},
        {"op": "set_music", "library_id": "song", "volume": 0.2},
        {"op": "cut", "start": 20, "end": 21.5, "transition": "x_dissolve", "transition_dur": 0.7},
        {"op": "set_cut", "id": "k1", "transition": "flash"},
        {"op": "set", "key": "look", "value": "warm"},
        {"op": "set", "key": "caption_style", "value": "karaoke"},
    ], lib)
    e = render["effects"]
    t, (c1, c2), s = e["titles"][0], e["broll"], e["sfx"][0]
    assert t["text"] == "पहला point" and t["start"] == 1 and t["end"] == 4 and t["anim_in"] == "slide_up"
    assert c1["id"] == "v1" and c1["fit"] == "cover" and c1["end"] == 9                     # a video clip's own length
    assert c2["fit"] == "free" and c2["scale"] == 0.4 and c2["anim_loop"] == "float" and c2["end"] == 7
    assert s["at"] == 3 and s["volume"] == 0.5 and e["music"] == {"id": "song", "volume": 0.2}
    cut = next(c for c in edl["cuts"] if c["reason"] == "manual")
    assert cut["start"] == 20 and cut["transition"] == "x_dissolve" and cut["transition_dur"] == 0.7
    assert next(c for c in edl["cuts"] if c["id"] == "k1")["transition"] == "flash"
    assert e["look"] == "warm" and render["caption_style"] == "karaoke"
    assert P["settings"]["render"]["effects"]["titles"] == [], "the project itself is not changed"
    ids = [r["id"] for r in res[:4]]

    # second round on the result: move, trim, split, update, delete
    P2 = {**P, "settings": {"render": render}, "edl": edl}
    r2, e2, res2 = T.apply(P2, [
        {"op": "move", "id": ids[0], "start": 2},
        {"op": "trim", "id": ids[1], "start": 4, "end": 8},
        {"op": "split", "id": ids[1], "at": 6},
        {"op": "update", "id": ids[2], "fields": {"scale": 0.6, "anim": "pop"}},
        {"op": "move", "id": ids[3], "at": 4.5},
        {"op": "delete", "id": ids[2]},
        {"op": "remove_cut", "id": "k1"},
    ], lib)
    ee = r2["effects"]
    t = ee["titles"][0]
    assert (t["start"], t["end"]) == (2, 5)
    a, b = sorted((x for x in ee["broll"] if x["id"] == "v1"), key=lambda x: x["start"])
    assert (a["start"], a["end"], a["trim_in"]) == (4, 6, 1.0) and (b["start"], b["end"], b["trim_in"]) == (6, 8, 3.0), (a, b)
    assert not any(x["id"] == "st" for x in ee["broll"]) and ee["sfx"][0]["at"] == 4.5
    assert not any(c["id"] == "k1" for c in e2["cuts"]) and res2[2]["new_id"] == b["_id"]

    # magnetic packs each track
    r3, _, _ = T.apply(P2, [{"op": "set", "key": "magnetic", "value": True}, {"op": "add_clip", "library_id": "v1", "start": 20}], lib)
    cl = sorted(r3["effects"]["broll"], key=lambda x: x["start"])
    assert all(abs(cl[i]["end"] - cl[i + 1]["start"]) < 1e-6 for i in range(len(cl) - 1)), [(x["start"], x["end"]) for x in cl]

    # every mistake stops everything, with the op number
    err([{"op": "add_title"}], "text")
    err([{"op": "add_clip", "library_id": "nope", "start": 1}], "Library")
    err([{"op": "add_clip", "library_id": "font", "start": 1}], "font")
    err([{"op": "add_sound", "library_id": "st", "at": 1}], "sticker")
    err([{"op": "update", "id": "zzz", "fields": {}}], "नहीं है")
    err([{"op": "add_title", "text": "x"}, {"op": "update", "id": "k1", "fields": {}}], "op #2")
    err([{"op": "cut", "start": 5, "end": 4}], "end")
    err([{"op": "set", "key": "look", "value": "nope"}], "look")
    err([{"op": "set", "key": "admin", "value": 1}], "key")
    err([{"op": "add_title", "text": "x", "evil": 1, "start": 1}, {"op": "boom"}], "op #2")
    err([{"op": "add_title", "text": "x", "start": "abc"}], "संख्या")
    err([], "ops")
    try:
        T.apply(P, [{"op": "add_clip", "library_id": "v1", "start": 1}, {"op": "update", "id": "x", "fields": {}}], lib)
    except T.OpError:
        pass
    assert P["settings"]["render"]["effects"]["broll"] == []
    # a field that is not allowed is refused, not silently dropped
    _, _, r = T.apply(P, [{"op": "add_title", "text": "x", "start": 1}], lib)
    err([{"op": "add_title", "text": "x", "start": 1}, {"op": "update", "id": "t_zz", "fields": {"_id": "hack"}}], "नहीं है")

    v = T.view(P2, lambda i: LIB.get(i))
    assert v["output_seconds"] == 26.5 and len(v["cuts"]) == 2 and v["clips"][0]["name"] == "beach.mp4" and v["music"]["name"] == "song.mp3"
    assert v["transcript"][0]["text"] == "नमस्ते"
    print("ALL PASS")


if __name__ == "__main__":
    main()
