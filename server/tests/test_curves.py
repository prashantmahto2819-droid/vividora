"""Keyframe eases "back" and "bezier" (your own curve) — engine/keyframes.py. Run: python3 tests/test_curves.py"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vividora.engine import keyframes as K  # noqa: E402


def ev(e: str, t: float) -> float:
    e = e.replace("clip(", "_clip(").replace("pow(", "_pow(").replace("gte(", "_gte(")
    return eval(e, {"_clip": lambda x, a, b: max(a, min(b, x)), "_pow": lambda a, b: a ** b, "_gte": lambda a, b: float(a >= b), "t": t})


def main():
    # CSS cubic-bezier: (0.25,0.25,0.75,0.75) is a straight line; ends are fixed; "ease-out" style is ahead of linear at the start
    assert abs(K.bezier_y(0.5, [0.25, 0.25, 0.75, 0.75]) - 0.5) < 1e-3
    assert abs(K.bezier_y(0, [0.1, 0.8, 0.3, 1])) < 1e-6 and abs(K.bezier_y(1, [0.1, 0.8, 0.3, 1]) - 1) < 1e-6
    assert K.bezier_y(0.25, [0.1, 0.8, 0.3, 1]) > 0.6
    # an overshooting curve goes past the target before settling
    assert max(K.bezier_y(u / 20, [0.3, 0, 0.2, 1.4]) for u in range(21)) > 1.05
    pts = K.normalize([{"t": 0, "v": 0, "ease": "bezier", "bz": [0.1, 0.8, 0.3, 1]}, {"t": 2, "v": 10}])
    assert pts[0]["bz"] == [0.1, 0.8, 0.3, 1.0]
    assert K.normalize([{"t": 0, "v": 0, "ease": "bezier", "bz": "junk"}, {"t": 1, "v": 1}])[0]["bz"] == K.BZ_DEFAULT
    assert K.normalize([{"t": 0, "v": 0, "ease": "bezier", "bz": [5, 9, -3, -9]}, {"t": 1, "v": 1}])[0]["bz"] == [1.0, 2.0, 0.0, -1.0]
    # the render (expression, 12 straight pieces) and sample() agree with the exact curve within a small error
    e = K.expr(pts, "t")
    for t in (0, 0.2, 0.5, 1.0, 1.5, 2.0):
        exact = 10 * K.bezier_y(t / 2, [0.1, 0.8, 0.3, 1])
        assert abs(ev(e, t) - exact) < 0.25 and abs(K.sample(pts, t) - exact) < 0.25, (t, ev(e, t), exact)
    # back: past the target, then exactly on it
    b = K.normalize([{"t": 0, "v": 0, "ease": "back"}, {"t": 1, "v": 10}])
    assert K.sample(b, 0.6) > 10 and abs(K.sample(b, 1) - 10) < 1e-6 and abs(K.sample(b, 0)) < 1e-6
    eb = K.expr(b, "t")
    for t in (0, 0.3, 0.6, 1):
        assert abs(ev(eb, t) - K.sample(b, t)) < 1e-6
    # other eases are untouched by the expansion
    lin = K.normalize([{"t": 0, "v": 0, "ease": "inout"}, {"t": 1, "v": 1}])
    assert K.expand(lin) is lin
    print("ALL PASS")


if __name__ == "__main__":
    main()
