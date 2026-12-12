"""Manim (Community, MIT) scenes for Vividora's 📊 animated charts. Runs in its own process:

    python -m manim render scenes.py <Template> --format mp4|webm [-t] -r W,H --fps N --media_dir … -o out
with VIVIDORA_SPEC=<spec.json>. Text goes through Pango, so Hindi (conjuncts, matras) renders correctly.
Templates: BarChart, LineChart, Counter, Timeline, Compare, Donut, Steps.
"""
import json
import math
import os

from manim import (DOWN, LEFT, ORIGIN, RIGHT, UP, UR, AnimationGroup, Arc, Circle, Create, Dot, FadeIn, FadeOut, GrowFromEdge,
                   Line, LaggedStart, Rectangle, RoundedRectangle, Scene, Text, ValueTracker, VGroup, Write, always_redraw, config,
                   rate_functions)

SPEC = json.load(open(os.environ["VIVIDORA_SPEC"], encoding="utf-8"))
FONT = SPEC.get("font_family") or "Mukta"
THEME = SPEC.get("theme") or "dark"
INK = "#F4F1EA" if THEME in ("dark", "transparent") else "#1C2330"
MUTED = "#9AA5B5" if THEME in ("dark", "transparent") else "#5E6878"
ACCENT = SPEC.get("accent") or "#F5A524"
PALETTE = SPEC.get("palette") or ["#F5A524", "#22C55E", "#0A84FF", "#FF2D55", "#BF5AF2", "#FF9F0A", "#64D2FF", "#FFD60A"]
DUR = float(SPEC.get("duration") or 6)
if THEME == "dark":
    config.background_color = SPEC.get("bg") or "#0F141B"
elif THEME == "light":
    config.background_color = SPEC.get("bg") or "#F6F3EC"
W, H = config.frame_width, config.frame_height
PORTRAIT = W < H


def T(s, size=36, color=None, weight="BOLD"):
    t = Text(str(s), font=FONT, color=color or INK, weight=weight)
    t.scale(size / 48)
    return t


def fit(m, max_w, max_h=None):
    if m.width > max_w:
        m.scale_to_fit_width(max_w)
    if max_h and m.height > max_h:
        m.scale_to_fit_height(max_h)
    return m


def indian(n, decimals=0):
    """1,00,000 style grouping (Indian numbering)"""
    neg = n < 0
    n = abs(n)
    whole = int(round(n)) if decimals == 0 else int(n)
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    if decimals:
        s += "." + f"{n:.{decimals}f}".split(".")[1]
    return ("-" if neg else "") + s


def fmt(v):
    d = int(SPEC.get("decimals") or 0)
    return f"{SPEC.get('prefix', '')}{indian(v, d)}{SPEC.get('suffix', '')}"


class Base(Scene):
    def title(self):
        t = (SPEC.get("title") or "").strip()
        if not t:
            return None
        m = fit(T(t, 40 if not PORTRAIT else 34), W * 0.9).to_edge(UP, buff=0.45)
        sub = (SPEC.get("subtitle") or "").strip()
        g = VGroup(m)
        if sub:
            s = fit(T(sub, 24, MUTED, "NORMAL"), W * 0.85).next_to(m, DOWN, buff=0.15)
            g.add(s)
        self.play(FadeIn(g, shift=DOWN * 0.3), run_time=0.6)
        return g

    def hold(self, used):
        rest = DUR - used
        if rest > 0.05:
            self.wait(rest)

    def source(self):
        s = (SPEC.get("source") or "").strip()
        if s:
            m = fit(T("स्रोत: " + s if not s.lower().startswith(("source", "स्रोत")) else s, 18, MUTED, "NORMAL"), W * 0.9).to_edge(DOWN, buff=0.25)
            self.add(m)


def items():
    out = []
    for it in SPEC.get("items") or []:
        try:
            out.append((str(it.get("label", "")), float(it.get("value", 0))))
        except (TypeError, ValueError):
            pass
    return out[:12]


class BarChart(Base):
    def construct(self):
        self.source()
        tg = self.title()
        data = items()
        if SPEC.get("sort"):
            data.sort(key=lambda x: -x[1])
        n = max(1, len(data))
        mx = max([v for _, v in data] + [1e-9])
        top = (tg.get_bottom()[1] - 0.4) if tg else H / 2 - 0.6
        bottom = -H / 2 + (1.15 if (SPEC.get("source") or "").strip() else 0.8)
        horizontal = PORTRAIT or n > 6 or SPEC.get("horizontal")
        bars, labels, values, trackers = VGroup(), VGroup(), VGroup(), []
        grow = min(DUR * 0.45, 2.2)
        if horizontal:
            lab_w = W * 0.28
            area_w = W * 0.9 - lab_w - 1.2
            row = (top - bottom) / n
            bh = min(0.7, row * 0.62)
            x0 = -W * 0.45 + lab_w
            for i, (lab, v) in enumerate(data):
                y = top - row * (i + 0.5)
                col = PALETTE[i % len(PALETTE)] if SPEC.get("multicolor", True) else ACCENT
                L = max(0.02, area_w * v / mx)
                r = Rectangle(width=L, height=bh, fill_color=col, fill_opacity=1, stroke_width=0)
                r.move_to([x0 + L / 2, y, 0])
                bars.add(r)
                lt = fit(T(lab, 26, INK, "NORMAL"), lab_w - 0.2, bh * 1.3).move_to([x0 - 0.15, y, 0], aligned_edge=RIGHT)
                labels.add(lt)
                vt = ValueTracker(0)
                trackers.append((vt, v))
                values.add(always_redraw(lambda vt=vt, r=r, bh=bh: fit(T(fmt(vt.get_value()), 24), 2.6, bh).next_to(r, RIGHT, buff=0.12)))
            self.play(LaggedStart(*[FadeIn(l) for l in labels], lag_ratio=0.08), run_time=0.6)
            self.add(values)
            self.play(LaggedStart(*[GrowFromEdge(b, LEFT) for b in bars], lag_ratio=0.12), *[vt.animate.set_value(v) for vt, v in trackers],
                      run_time=grow, rate_func=rate_functions.ease_out_cubic)
        else:
            area_h = top - bottom - 0.7
            col_w = W * 0.86 / n
            bw = min(1.4, col_w * 0.62)
            base = Line([-W * 0.45, bottom, 0], [W * 0.45, bottom, 0], color=MUTED, stroke_width=2)
            self.play(Create(base), run_time=0.4)
            for i, (lab, v) in enumerate(data):
                x = -W * 0.43 + col_w * (i + 0.5)
                col = PALETTE[i % len(PALETTE)] if SPEC.get("multicolor", True) else ACCENT
                hgt = max(0.02, area_h * v / mx)
                r = Rectangle(width=bw, height=hgt, fill_color=col, fill_opacity=1, stroke_width=0)
                r.move_to([x, bottom + hgt / 2, 0])
                bars.add(r)
                labels.add(fit(T(lab, 22, INK, "NORMAL"), col_w * 0.95, 0.7).next_to([x, bottom, 0], DOWN, buff=0.15))
                vt = ValueTracker(0)
                trackers.append((vt, v))
                values.add(always_redraw(lambda vt=vt, r=r, cw=col_w: fit(T(fmt(vt.get_value()), 24), cw * 0.95).next_to(r, UP, buff=0.12)))
            self.play(LaggedStart(*[FadeIn(l) for l in labels], lag_ratio=0.08), run_time=0.6)
            self.add(values)
            self.play(LaggedStart(*[GrowFromEdge(b, DOWN) for b in bars], lag_ratio=0.12), *[vt.animate.set_value(v) for vt, v in trackers],
                      run_time=grow, rate_func=rate_functions.ease_out_cubic)
        self.hold(0.6 + 0.6 + grow + (0.4 if not horizontal else 0) + (0.6 if tg else 0))


class LineChart(Base):
    def construct(self):
        self.source()
        tg = self.title()
        data = items()
        n = max(2, len(data))
        vals = [v for _, v in data] or [0, 1]
        lo, hi = min(vals + [0]), max(vals + [1e-9])
        top = (tg.get_bottom()[1] - 0.6) if tg else H / 2 - 0.8
        bottom = -H / 2 + 1.0
        left, right = -W * 0.42, W * 0.42
        axis = VGroup(Line([left, bottom, 0], [right, bottom, 0], color=MUTED, stroke_width=2))
        pts = []
        for i, (lab, v) in enumerate(data):
            x = left + (right - left) * i / (n - 1)
            y = bottom + (top - bottom) * (v - lo) / ((hi - lo) or 1)
            pts.append([x, y, 0])
            if n <= 12 and (i % max(1, n // 8) == 0 or i == n - 1):
                axis.add(fit(T(lab, 20, MUTED, "NORMAL"), (right - left) / max(1, min(n, 8)) * 0.95).next_to([x, bottom, 0], DOWN, buff=0.15))
        self.play(FadeIn(axis), run_time=0.5)
        line = VGroup(*[Line(pts[i], pts[i + 1], color=ACCENT, stroke_width=7) for i in range(len(pts) - 1)])
        dots = VGroup(*[Dot(p, radius=0.07, color=ACCENT) for p in pts])
        draw = min(DUR * 0.5, 2.6)
        self.play(LaggedStart(*[Create(seg) for seg in line], lag_ratio=1.0), LaggedStart(*[FadeIn(d, scale=0.3) for d in dots], lag_ratio=1.0),
                  run_time=draw, rate_func=rate_functions.linear)
        last = fit(T(fmt(vals[-1]), 34, ACCENT), W * 0.3).next_to(pts[-1], UP, buff=0.2)
        if last.get_right()[0] > W / 2 - 0.2:
            last.shift(LEFT * (last.get_right()[0] - W / 2 + 0.3))
        self.play(FadeIn(last, scale=0.6), run_time=0.5)
        self.hold(0.5 + draw + 0.5 + (0.6 if tg else 0))


class Counter(Base):
    def construct(self):
        tg = self.title()
        target = float(SPEC.get("value") or 0)
        vt = ValueTracker(float(SPEC.get("start") or 0))
        num = always_redraw(lambda: fit(T(fmt(vt.get_value()), 120 if not PORTRAIT else 90, ACCENT), W * 0.9).move_to(UP * 0.2))
        lab = fit(T(SPEC.get("label") or "", 40, INK, "NORMAL"), W * 0.85).move_to(DOWN * 1.3)
        self.add(num)
        run = min(DUR * 0.6, 3.0)
        self.play(vt.animate.set_value(target), FadeIn(lab, shift=UP * 0.3), run_time=run, rate_func=rate_functions.ease_out_cubic)
        bar = Line(LEFT * num.width / 2, RIGHT * num.width / 2, color=ACCENT, stroke_width=10).next_to(num, DOWN, buff=0.15)
        self.play(Create(bar), run_time=0.5)
        self.play(bar.animate.set_opacity(0.35), run_time=0.4)
        self.hold(run + 0.9 + (0.6 if tg else 0))


class Timeline(Base):
    def construct(self):
        tg = self.title()
        ev = [(str(it.get("label", "")), str(it.get("text", it.get("value", "")))) for it in (SPEC.get("items") or [])][:8]
        n = max(1, len(ev))
        top = (tg.get_bottom()[1] - 0.6) if tg else H / 2 - 0.7
        bottom = -H / 2 + 0.6
        step = DUR * 0.7 / n
        if PORTRAIT or n > 5:  # vertical
            x = -W / 2 + W * 0.3
            line = Line([x, top, 0], [x, bottom, 0], color=MUTED, stroke_width=4)
            self.play(Create(line), run_time=0.5)
            row = (top - bottom) / n
            for i, (yr, txt) in enumerate(ev):
                y = top - row * (i + 0.5)
                d = Dot([x, y, 0], radius=0.14, color=PALETTE[i % len(PALETTE)])
                a = fit(T(yr, 30, PALETTE[i % len(PALETTE)]), W * 0.3 - 0.45, row * 0.6).next_to(d, LEFT, buff=0.22)
                b = fit(T(txt, 26, INK, "NORMAL"), W * 0.62, row * 0.8).next_to(d, RIGHT, buff=0.3)
                self.play(FadeIn(d, scale=0.3), FadeIn(a, shift=RIGHT * 0.2), FadeIn(b, shift=LEFT * 0.2), run_time=min(0.6, step))
                if step > 0.6:
                    self.wait(step - 0.6)
        else:
            y = -0.2
            line = Line([-W * 0.45, y, 0], [W * 0.45, y, 0], color=MUTED, stroke_width=4)
            self.play(Create(line), run_time=0.5)
            col = W * 0.9 / n
            for i, (yr, txt) in enumerate(ev):
                x = -W * 0.45 + col * (i + 0.5)
                d = Dot([x, y, 0], radius=0.14, color=PALETTE[i % len(PALETTE)])
                up = i % 2 == 0
                a = fit(T(yr, 32, PALETTE[i % len(PALETTE)]), col * 0.95).next_to(d, UP if up else DOWN, buff=0.3)
                b = fit(T(txt, 24, INK, "NORMAL"), col * 0.98, 1.4).next_to(a, UP if up else DOWN, buff=0.15)
                self.play(FadeIn(d, scale=0.3), FadeIn(VGroup(a, b), shift=(DOWN if up else UP) * 0.2), run_time=min(0.6, step))
                if step > 0.6:
                    self.wait(step - 0.6)
        self.hold(0.5 + DUR * 0.7 + (0.6 if tg else 0))


class Compare(Base):
    def construct(self):
        self.source()
        tg = self.title()
        data = items()[:2] or [("A", 1), ("B", 1)]
        mx = max(v for _, v in data) or 1
        cols = [PALETTE[0], PALETTE[2]]
        top = (tg.get_bottom()[1] - 0.5) if tg else H / 2 - 0.6
        bottom = -H / 2 + 1.0
        grp = []
        trackers = []
        for i, (lab, v) in enumerate(data):
            x = (-1 if i == 0 else 1) * (W * 0.22 if not PORTRAIT else W * 0.24)
            hgt = max(0.05, (top - bottom - 1.6) * v / mx)
            r = RoundedRectangle(width=min(2.2, W * 0.3), height=hgt, corner_radius=0.12, fill_color=cols[i], fill_opacity=1, stroke_width=0)
            r.move_to([x, bottom + hgt / 2, 0])
            name = fit(T(lab, 34, INK), W * 0.42).next_to([x, bottom, 0], DOWN, buff=0.2)
            vt = ValueTracker(0)
            trackers.append((vt, v))
            val = always_redraw(lambda vt=vt, r=r, c=cols[i]: fit(T(fmt(vt.get_value()), 40, c), W * 0.42).next_to(r, UP, buff=0.2))
            grp.append((r, name, val))
        vs = T("vs", 40, MUTED).move_to([0, bottom + 1.2, 0])
        self.play(*[FadeIn(g[1]) for g in grp], FadeIn(vs, scale=0.4), run_time=0.6)
        self.add(*[g[2] for g in grp])
        grow = min(DUR * 0.45, 2.2)
        self.play(*[GrowFromEdge(g[0], DOWN) for g in grp], *[vt.animate.set_value(v) for vt, v in trackers], run_time=grow,
                  rate_func=rate_functions.ease_out_cubic)
        win = max(range(len(data)), key=lambda i: data[i][1])
        self.play(grp[win][0].animate.set_stroke(color=INK, width=5), run_time=0.4)
        self.hold(0.6 + grow + 0.4 + (0.6 if tg else 0))


class Donut(Base):
    def construct(self):
        self.source()
        tg = self.title()
        data = [(l, v) for l, v in items() if v > 0][:8] or [("—", 1)]
        tot = sum(v for _, v in data)
        R = min(W, H) * (0.26 if not PORTRAIT else 0.3)
        cx = -W * 0.2 if not PORTRAIT else 0
        cy = -0.3 if not PORTRAIT else 0.9
        arcs = VGroup()
        a0 = math.pi / 2
        for i, (lab, v) in enumerate(data):
            ang = 2 * math.pi * v / tot
            arcs.add(Arc(radius=R, start_angle=a0, angle=-ang, stroke_width=R * 22, color=PALETTE[i % len(PALETTE)]).shift([cx, cy, 0]))
            a0 -= ang
        legend = VGroup()
        for i, (lab, v) in enumerate(data):
            row = VGroup(Dot(radius=0.11, color=PALETTE[i % len(PALETTE)]), T(f"{lab}  {round(100 * v / tot)}%", 26, INK, "NORMAL"))
            row.arrange(RIGHT, buff=0.2)
            legend.add(row)
        legend.arrange(DOWN, aligned_edge=LEFT, buff=0.22)
        fit(legend, W * 0.42 if not PORTRAIT else W * 0.85, H * 0.6 if not PORTRAIT else H * 0.3)
        legend.move_to([W * 0.24, cy, 0] if not PORTRAIT else [0, cy - R - 0.4 - legend.height / 2, 0])
        draw = min(DUR * 0.45, 2.4)
        self.play(LaggedStart(*[Create(a) for a in arcs], lag_ratio=1.0), run_time=draw, rate_func=rate_functions.linear)
        self.play(LaggedStart(*[FadeIn(r, shift=LEFT * 0.2) for r in legend], lag_ratio=0.15), run_time=0.8)
        self.hold(draw + 0.8 + (0.6 if tg else 0))


class Steps(Base):
    def construct(self):
        tg = self.title()
        ev = [str(it.get("label") or it.get("text") or "") for it in (SPEC.get("items") or [])][:8]
        n = max(1, len(ev))
        top = (tg.get_bottom()[1] - 0.5) if tg else H / 2 - 0.6
        bottom = -H / 2 + 0.5
        row = (top - bottom) / n
        step = DUR * 0.7 / n
        rows = []
        for i, txt in enumerate(ev):
            y = top - row * (i + 0.5)
            badge = VGroup(Circle(radius=min(0.32, row * 0.36), fill_color=PALETTE[i % len(PALETTE)], fill_opacity=1, stroke_width=0),
                           T(str(i + 1), 26, "#111111"))
            badge[1].move_to(badge[0])
            badge.move_to([-W * 0.4, y, 0])
            t = fit(T(txt, 30, INK, "NORMAL"), W * 0.75, row * 0.8).next_to(badge, RIGHT, buff=0.35)
            rows.append(VGroup(badge, t))
        for r in rows:
            self.play(FadeIn(r[0], scale=0.4), Write(r[1]), run_time=min(0.8, step))
            if step > 0.8:
                self.wait(step - 0.8)
        self.hold(DUR * 0.7 + (0.6 if tg else 0))


__all__ = ["BarChart", "LineChart", "Counter", "Timeline", "Compare", "Donut", "Steps"]
_ = (ORIGIN, UR, AnimationGroup)
