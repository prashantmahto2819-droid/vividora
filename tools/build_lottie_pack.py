"""Vividora's own Lottie starter pack (our work, free to use): animated stickers, buttons and lower-thirds written as
Lottie JSON by this script. Text layers are editable in AI Tools → ✨ Lottie (Hindi too); colours can be re-tinted.

    python3 tools/build_lottie_pack.py      → server/starter/lottie/*.json + index.json
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "server" / "starter" / "lottie"
FR = 30


# ---------------------------------------------------------------- helpers
def P(v):
    return {"a": 0, "k": v}


def A(keys, ease="out"):
    """keys: [(frame, value), …] — value may be a number or a list"""
    E = {"out": ([0.2], [1], [0.6], [0]), "inout": ([0.45], [1], [0.55], [0]), "lin": ([1], [1], [0], [0]),
         "back": ([0.3], [1.35], [0.6], [0])}[ease]
    k = []
    for i, (t, v) in enumerate(keys):
        s = v if isinstance(v, list) else [v]
        kf = {"t": t, "s": s}
        if i < len(keys) - 1:
            kf["i"] = {"x": E[0], "y": E[1]}
            kf["o"] = {"x": E[2], "y": E[3]}
        k.append(kf)
    return {"a": 1, "k": k}


def rgb(h, a=1):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)] + [a]


def tr(p=(0, 0), s=(100, 100), r=0, o=100, a=(0, 0)):
    return {"ty": "tr", "p": p if isinstance(p, dict) else P(list(p)), "a": P(list(a)), "s": s if isinstance(s, dict) else P(list(s)),
            "r": r if isinstance(r, dict) else P(r), "o": o if isinstance(o, dict) else P(o), "sk": P(0), "sa": P(0)}


def fill(c, o=100):
    return {"ty": "fl", "c": P(rgb(c)) if isinstance(c, str) else c, "o": P(o) if not isinstance(o, dict) else o, "r": 1, "nm": "Fill"}


def stroke(c, w, o=100):
    return {"ty": "st", "c": P(rgb(c)), "o": P(o) if not isinstance(o, dict) else o, "w": P(w) if not isinstance(w, dict) else w, "lc": 2, "lj": 2, "nm": "Stroke"}


def ellipse(w, h=None, p=(0, 0)):
    return {"ty": "el", "p": P(list(p)), "s": P([w, h or w]) if not isinstance(w, dict) else w, "d": 1}


def rect(w, h, r=0, p=(0, 0)):
    return {"ty": "rc", "p": P(list(p)), "s": P([w, h]) if not isinstance(w, dict) else w, "r": P(r), "d": 1}


def path(pts, closed=True, ins=None, outs=None):
    n = len(pts)
    return {"ty": "sh", "ks": P({"i": ins or [[0, 0]] * n, "o": outs or [[0, 0]] * n, "v": [list(p) for p in pts], "c": closed}), "d": 1}


def trim(e, s=None):
    return {"ty": "tm", "s": s or P(0), "e": e, "o": P(0), "m": 1, "nm": "Trim"}


def group(*items, t=None, nm="g"):
    return {"ty": "gr", "nm": nm, "it": [*items, t or tr()]}


def layer(nm, shapes, *, op, p=(256, 256), s=None, r=None, o=None, ind=1, ip=0, a=(0, 0)):
    return {"ddd": 0, "ind": ind, "ty": 4, "nm": nm, "sr": 1, "ao": 0, "bm": 0, "ip": ip, "op": op, "st": 0,
            "ks": {"o": o or P(100), "r": r or P(0), "p": p if isinstance(p, dict) else P([*p, 0]), "a": P([*a, 0]),
                   "s": s or P([100, 100, 100])}, "shapes": shapes}


def text_layer(nm, txt, *, size, font, color, op, p, j=2, ind=1, o=None, s=None, ip=0):
    return {"ddd": 0, "ind": ind, "ty": 5, "nm": nm, "sr": 1, "ao": 0, "bm": 0, "ip": ip, "op": op, "st": 0,
            "ks": {"o": o or P(100), "r": P(0), "p": p if isinstance(p, dict) else P([*p, 0]), "a": P([0, 0, 0]), "s": s or P([100, 100, 100])},
            "t": {"d": {"k": [{"s": {"s": size, "f": font, "t": txt, "j": j, "tr": 0, "lh": size * 1.2, "ls": 0, "fc": rgb(color)[:3]}, "t": 0}]},
                  "p": {}, "m": {"g": 1, "a": P([0, 0])}, "a": []}}


FONTS = {"Poppins-Bold": {"fName": "Poppins-Bold", "fFamily": "Poppins", "fStyle": "Bold", "ascent": 74},
         "Mukta-Bold": {"fName": "Mukta-Bold", "fFamily": "Mukta", "fStyle": "Bold", "ascent": 74}}


def comp(nm, w, h, op, layers, fonts=()):
    # Lottie draws the first layer on top: callers list layers top → bottom
    for i, l in enumerate(layers):
        l["ind"] = i + 1
    d = {"v": "5.7.4", "fr": FR, "ip": 0, "op": op, "w": w, "h": h, "nm": nm, "ddd": 0, "assets": [], "layers": layers}
    if fonts:
        d["fonts"] = {"list": [FONTS[f] for f in fonts]}
    return d


def pop(t0=0, over=12, to=100):
    return A([(t0, [0, 0, 100]), (t0 + over, [to, to, 100])], "back")


# ---------------------------------------------------------------- the pack
def subscribe():
    op = 90
    btn = layer("button", [group(rect(380, 110, 22), fill("#e62117"))], op=op, p=(256, 256),
                s=A([(0, [0, 0, 100]), (12, [100, 100, 100]), (40, [100, 100, 100]), (46, [90, 90, 100]), (52, [100, 100, 100])], "back"))
    btn2 = layer("button-pressed", [group(rect(380, 110, 22), fill("#5c5c5c"))], op=op, ip=48, p=(256, 256),
                 s=A([(48, [90, 90, 100]), (54, [100, 100, 100])], "back"))
    txt = text_layer("TEXT 1", "SUBSCRIBE", size=44, font="Poppins-Bold", color="#ffffff", op=48, p=(256, 271), s=pop(4))
    txt2 = text_layer("TEXT 2", "SUBSCRIBED", size=40, font="Poppins-Bold", color="#ffffff", op=op, ip=48, p=(256, 270))
    # a hand cursor clicks
    hand = layer("cursor", [group(path([(0, 0), (0, 46), (12, 36), (22, 58), (31, 54), (21, 33), (37, 33)]), fill("#ffffff"), stroke("#111111", 3))],
                 op=op, p=A([(14, [470, 420, 0]), (40, [330, 280, 0]), (46, [326, 276, 0]), (52, [330, 280, 0]), (80, [470, 420, 0])], "inout"))
    ring = layer("click-ring", [group(ellipse(40), stroke("#ffffff", 4))], op=op, ip=44, p=(330, 280),
                 s=A([(44, [20, 20, 100]), (60, [220, 220, 100])]), o=A([(44, 100), (60, 0)]))
    return comp("subscribe", 512, 512, op, [hand, ring, txt, txt2, btn2, btn], ("Poppins-Bold",))


def like():
    op = 60
    heart = [(0, 30), (-52, -18), (-30, -52), (0, -32), (30, -52), (52, -18)]
    ins = [[0, 0], [0, 24], [-18, 0], [-6, -14], [-18, 0], [0, -24]]
    outs = [[0, 0], [0, -24], [18, 0], [6, -14], [18, 0], [0, 24]]
    # smooth heart built from 6 points: tip, left lobe, top-left, dip, top-right, right lobe
    hp = {"ty": "sh", "ks": P({"v": [[0, 60], [-80, -10], [-42, -62], [0, -38], [42, -62], [80, -10]],
                               "i": [[30, 26], [0, 30], [-26, 0], [-8, -16], [-22, 0], [0, -30]],
                               "o": [[-30, 26], [0, -30], [22, 0], [8, -16], [26, 0], [0, 30]], "c": True}), "d": 1}
    del heart, ins, outs
    h = layer("heart", [group(hp, fill("#ff2d55"))], op=op,
              s=A([(0, [0, 0, 100]), (10, [125, 125, 100]), (16, [92, 92, 100]), (22, [100, 100, 100])], "inout"))
    burst = []
    for i in range(8):
        ang = i * math.pi / 4
        x, y = 150 * math.cos(ang), 150 * math.sin(ang)
        burst.append(group(ellipse(A([(6, [18, 18]), (28, [0, 0])])), fill("#ff9f0a" if i % 2 else "#ff2d55"),
                           t=tr(p=A([(6, [0, 0]), (24, [x, y])]))))
    ring = layer("ring", [group(ellipse(A([(2, [60, 60]), (20, [300, 300])])), stroke("#ff2d55", A([(2, 18), (20, 0)])))], op=op)
    return comp("like", 512, 512, op, [h, layer("burst", burst, op=op), ring])


def arrow(direction="down"):
    op = 45
    pts = [(-40, -70), (40, -70), (40, 10), (80, 10), (0, 90), (-80, 10), (-40, 10)]
    rot = {"down": 0, "right": -90, "up": 180, "left": 90}[direction]
    bounce = A([(0, [256, 236, 0]), (15, [256, 276, 0]), (30, [256, 236, 0]), (45, [256, 276, 0])], "inout") if direction in ("down", "up") else \
        A([(0, [236, 256, 0]), (15, [276, 256, 0]), (30, [236, 256, 0]), (45, [276, 256, 0])], "inout")
    return comp(f"arrow-{direction}", 512, 512, op, [layer("arrow", [group(path(pts), fill("#ffcc00"), stroke("#111111", 8))], op=op, p=bounce, r=P(rot))])


def check():
    op = 60
    circle = layer("circle", [group(ellipse(260), stroke("#22c55e", 18), trim(A([(0, 0), (22, 100)])), t=tr(r=-90))], op=op)
    disc = layer("disc", [group(ellipse(A([(18, [0, 0]), (30, [260, 260])], "back")), fill("#22c55e"))], op=op)
    tick = layer("tick", [group(path([(-60, 4), (-18, 46), (66, -44)], closed=False), stroke("#ffffff", 26), trim(A([(28, 0), (44, 100)])))], op=op)
    return comp("check", 512, 512, op, [tick, disc, circle])


def bell():
    op = 60
    body = {"ty": "sh", "ks": P({"v": [[-70, 50], [-56, -20], [0, -80], [56, -20], [70, 50]],
                                 "i": [[0, 0], [0, 20], [-34, 0], [0, -40], [0, 0]],
                                 "o": [[0, 0], [0, -40], [34, 0], [0, 20], [0, 0]], "c": True}), "d": 1}
    wob = A([(0, 0), (6, 18), (12, -16), (18, 12), (24, -8), (30, 4), (36, 0)], "inout")
    b = layer("bell", [group(body, fill("#ffcc00"), stroke("#111111", 6)), group(rect(160, 16, 8, p=(0, 56)), fill("#ffcc00"), stroke("#111111", 6)),
                       group(ellipse(28, p=(0, 82)), fill("#111111"))], op=op, r=wob, p=(256, 250), a=(0, -80))
    badge = layer("badge", [group(ellipse(56), fill("#ff2d55"))], op=op, p=(320, 170), s=pop(8))
    return comp("bell", 512, 512, op, [badge, b])


def confetti():
    op = 75
    rnd = random.Random(7)
    cols = ["#ff2d55", "#ffcc00", "#22c55e", "#0a84ff", "#bf5af2", "#ff9f0a"]
    items = []
    for i in range(46):
        ang = rnd.uniform(-math.pi * 0.95, -math.pi * 0.05)
        sp = rnd.uniform(140, 260)
        x1, y1 = sp * math.cos(ang), sp * math.sin(ang)
        x2, y2 = x1 * 1.4, y1 + rnd.uniform(260, 380)
        t0 = rnd.randint(0, 6)
        w, h = rnd.choice([(10, 22), (14, 14), (8, 26)])
        items.append(group(rect(w, h, 2), fill(rnd.choice(cols)),
                           t=tr(p=A([(t0, [0, 40]), (t0 + 18, [x1, y1]), (op, [x2, y2])], "out"), r=A([(t0, 0), (op, rnd.choice([-1, 1]) * rnd.randint(300, 900))], "lin"),
                                o=A([(op - 20, 100), (op, 0)], "lin"))))
    return comp("confetti", 512, 512, op, [layer("confetti", items, op=op, p=(256, 330))])


def lower_third():
    op = 120
    w = 1280
    bar = layer("bar", [group(rect(A([(4, [0, 96]), (22, [760, 96])]), 96, 0, p=(380, 0)), fill("#111827", 92))], op=op, p=(60, 560), a=(0, 0))
    # the rect grows from its centre — keep its left edge pinned with a moving centre
    bar["shapes"][0]["it"][0] = {"ty": "rc", "p": A([(4, [0, 0]), (22, [380, 0])]), "s": A([(4, [0, 96]), (22, [760, 96])]), "r": P(0), "d": 1}
    accent = layer("accent", [group({"ty": "rc", "p": P([5, 0]), "s": A([(0, [10, 0]), (10, [10, 96])]), "r": P(0), "d": 1}, fill("#f5a524"))], op=op, p=(60, 560))
    sub = layer("sub", [group({"ty": "rc", "p": A([(18, [0, 0]), (34, [260, 0])]), "s": A([(18, [0, 44]), (34, [520, 44])]), "r": P(0), "d": 1}, fill("#f5a524"))],
                op=op, p=(60, 632))
    t1 = text_layer("TEXT 1", "Prashant Mahto", size=54, font="Poppins-Bold", color="#ffffff", op=op, j=0,
                    p=A([(12, [70, 580, 0]), (26, [92, 580, 0])]), o=A([(12, 0), (24, 100)]))
    t2 = text_layer("TEXT 2", "Founder · Vivid Brandify", size=26, font="Poppins-Bold", color="#111827", op=op, j=0,
                    p=A([(24, [76, 641, 0]), (36, [92, 641, 0])]), o=A([(24, 0), (34, 100)]))
    out_o = A([(op - 14, 100), (op - 1, 0)])
    for l in (bar, accent, sub, t1, t2):
        l["ks"]["o"] = out_o if l in (bar, accent, sub) else l["ks"]["o"]
    return comp("lower-third", w, 720, op, [t1, t2, accent, sub, bar], ("Poppins-Bold",))


def pin():
    op = 60
    body = {"ty": "sh", "ks": P({"v": [[0, 70], [-50, -10], [0, -70], [50, -10]], "i": [[0, 0], [0, 40], [-30, 0], [0, -34]],
                                 "o": [[0, 0], [0, -34], [30, 0], [0, 40]], "c": True}), "d": 1}
    p_ = layer("pin", [group(ellipse(34, p=(0, -16)), fill("#ffffff")), group(body, fill("#ff2d55"))], op=op,
               p=A([(0, [256, 120, 0]), (14, [256, 230, 0]), (20, [256, 214, 0]), (26, [256, 230, 0])], "inout"))
    rings = [layer(f"ring{i}", [group(ellipse(A([(14 + i * 12, [10, 4]), (40 + i * 12, [220, 70])])), stroke("#ff2d55", 6),
                                      t=tr(o=A([(14 + i * 12, 100), (40 + i * 12, 0)])))], op=op, p=(256, 302)) for i in range(2)]
    return comp("pin", 512, 512, op, [p_, *rings])


def underline():
    op = 50
    sw = layer("swoosh", [group(path([(-200, 10), (0, -14), (200, 6)], closed=False, ins=[[0, 0], [-90, 0], [-60, -18]], outs=[[60, -14], [90, 0], [0, 0]]),
                                stroke("#f5a524", 18), trim(A([(0, 0), (18, 100)]), s=A([(30, 0), (48, 100)])))], op=op)
    return comp("underline", 512, 160, op, [sw])


def sparkle():
    op = 48
    star = {"ty": "sh", "ks": P({"v": [[0, -60], [12, -12], [60, 0], [12, 12], [0, 60], [-12, 12], [-60, 0], [-12, -12]],
                                 "i": [[0, 0]] * 8, "o": [[0, 0]] * 8, "c": True}), "d": 1}
    out = []
    for i, (x, y, d, sc) in enumerate([(256, 256, 0, 100), (170, 180, 8, 55), (350, 200, 14, 45), (330, 340, 20, 60)]):
        out.append(layer(f"star{i}", [group(star, fill("#ffd60a"))], op=op, p=(x, y),
                         s=A([(d, [0, 0, 100]), (d + 10, [sc, sc, 100]), (d + 20, [0, 0, 100])], "inout"), r=A([(d, 0), (d + 20, 90)], "lin")))
    return comp("sparkle", 512, 512, op, out)


def live():
    op = 60
    box = layer("box", [group(rect(220, 80, 14), fill("#e62117"))], op=op, s=pop(0))
    dot = layer("dot", [group(ellipse(24), fill("#ffffff"))], op=op, p=(194, 256), o=A([(0, 100), (15, 20), (30, 100), (45, 20), (59, 100)], "inout"))
    t = text_layer("TEXT 1", "LIVE", size=40, font="Poppins-Bold", color="#ffffff", op=op, p=(272, 270), s=pop(4))
    return comp("live", 512, 512, op, [t, dot, box], ("Poppins-Bold",))


def countdown():
    op = 3 * FR
    layers = []
    for i, n in enumerate(("3", "2", "1")):
        t0 = i * FR
        layers.append(text_layer(f"TEXT {i + 1}", n, size=220, font="Poppins-Bold", color="#ffffff", op=t0 + FR, ip=t0, p=(256, 330),
                                 s=A([(t0, [40, 40, 100]), (t0 + 10, [100, 100, 100]), (t0 + FR - 1, [112, 112, 100])], "back"),
                                 o=A([(t0, 0), (t0 + 6, 100), (t0 + FR - 6, 100), (t0 + FR - 1, 0)])))
    ring = layer("ring", [group(ellipse(380), stroke("#f5a524", 16), trim(A([(0, 100), (FR, 0)], "lin")), t=tr(r=-90))], op=FR)
    ring2 = layer("ring2", [group(ellipse(380), stroke("#f5a524", 16), trim(A([(FR, 100), (2 * FR, 0)], "lin")), t=tr(r=-90))], op=2 * FR, ip=FR)
    ring3 = layer("ring3", [group(ellipse(380), stroke("#f5a524", 16), trim(A([(2 * FR, 100), (3 * FR, 0)], "lin")), t=tr(r=-90))], op=op, ip=2 * FR)
    return comp("countdown", 512, 512, op, [*layers, ring, ring2, ring3], ("Poppins-Bold",))


def hindi_badge():
    op = 90
    box = layer("box", [group(rect(420, 120, 60), fill("#f5a524"))], op=op, s=A([(0, [0, 0, 100]), (14, [100, 100, 100])], "back"))
    t = text_layer("TEXT 1", "नया वीडियो", size=60, font="Mukta-Bold", color="#111827", op=op, p=(256, 276), s=pop(6))
    shine = layer("shine", [group(rect(40, 160, 0), fill("#ffffff", 55), t=tr(p=A([(20, [-260, 0]), (44, [260, 0])], "inout"), r=20))], op=op)
    return comp("hindi-badge", 512, 512, op, [shine, t, box], ("Mukta-Bold",))


PACK = [
    ("subscribe", "Subscribe बटन (click)", subscribe), ("like", "Like ❤ pop", like), ("bell", "घंटी 🔔", bell),
    ("arrow-down", "तीर ↓", lambda: arrow("down")), ("arrow-right", "तीर →", lambda: arrow("right")), ("check", "✓ हो गया", check),
    ("confetti", "Confetti 🎉", confetti), ("lower-third", "नाम पट्टी (lower-third)", lower_third), ("pin", "Location 📍", pin),
    ("underline", "Underline swoosh", underline), ("sparkle", "चमक ✨", sparkle), ("live", "LIVE badge", live),
    ("countdown", "3-2-1 countdown", countdown), ("hindi-badge", "हिंदी badge", hindi_badge),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    idx = []
    for key, label, fn in PACK:
        d = fn()
        (OUT / f"{key}.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
        texts = [l["t"]["d"]["k"][0]["s"]["t"] for l in d["layers"] if l.get("ty") == 5]
        idx.append({"key": key, "label": label, "w": d["w"], "h": d["h"], "fps": d["fr"], "frames": d["op"], "texts": texts})
    (OUT / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1))
    print(len(idx), "animations →", OUT)


if __name__ == "__main__":
    main()
