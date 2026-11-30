/** @jsxImportSource @revideo/2d/lib */
// Revideo scene: plays every scene of the (normalized, prepared) scene JSON in order.
// Coordinates: (0,0) is the centre of the frame. Each scene lives in its own container; a "fade"/"slide"
// transition brings the next container in over the previous one for TRANSITION_S seconds.
import { Gradient, Img, Layout, Line, makeScene2D, Rect, Txt, Video } from '@revideo/2d';
import {
  all, chain, createRef, createRefArray, easeInCubic, easeOutBack, easeOutCubic, linear, useScene, useThread, waitFor,
} from '@revideo/core';
import type { ThreadGenerator } from '@revideo/core';
import {
  chartNorm, cover, formatValue, kenburns, pageAt, pages, TRANSITION_S, yFrac,
} from '../../shared/scene';
import type { Brand, SceneDoc, SceneItem } from '../../shared/scene';

type Built = { node: Rect; play: () => ThreadGenerator };

const DARK = (b: Brand) => b.colors.bg;

/** Wait until scene-local time t (seconds since `t0`). */
function* until(t0: number, t: number): ThreadGenerator {
  const now = useThread().time() - t0;
  if (t > now) yield* waitFor(t - now);
}

function background(sc: SceneItem, W: number, H: number): Rect {
  const bg = sc.bg || ({ dim: 0 } as SceneItem['bg']);
  const fill = bg.gradient
    ? new Gradient({ type: 'linear', from: [0, -H / 2], to: [0, H / 2], stops: [{ offset: 0, color: bg.gradient[0] }, { offset: 1, color: bg.gradient[1] }] })
    : bg.color || '#000000';
  const box = (<Rect width={W} height={H} fill={fill as any} clip />) as Rect;
  if (bg.image && sc.type !== 'image_kenburns') {
    const c = cover(sc._img, W, H);
    box.add(<Img src={bg.image} width={c.w} height={c.h} />);
  }
  if (bg.video && sc.type !== 'video_clip') {
    const c = cover(sc._vid, W, H);
    const v = createRef<Video>();
    box.add(<Video ref={v} src={bg.video} width={c.w} height={c.h} volume={0} />);
    v().play();
  }
  if (bg.dim) box.add(<Rect width={W} height={H} fill={'#000000'} opacity={bg.dim} />);
  return box;
}

function txt(sc: SceneItem, text: string, extra: Record<string, unknown> = {}) {
  const st = sc.style;
  return (
    <Txt
      text={text}
      fontFamily={st.font}
      fontWeight={800}
      fontSize={st.font_px}
      fill={st.color}
      textAlign={'center'}
      shadowColor={'rgba(0,0,0,0.55)'}
      shadowBlur={st.font_px * 0.15}
      shadowOffset={[0, st.font_px * 0.04]}
      {...extra}
    />
  ) as Txt;
}

// ---- kinetic_text: words pop in at their time, the spoken word in the highlight colour, `per_page` words per page
function kinetic(sc: SceneItem, W: number, H: number): Built {
  const node = background(sc, W, H);
  const st = sc.style;
  const groups = pages(sc.words);
  const rows: Layout[] = [];
  const words = createRefArray<Txt>();
  groups.forEach((ws) => {
    const row = (
      <Layout layout direction={'row'} wrap={'wrap'} justifyContent={'center'} alignItems={'center'}
        gap={st.font_px * 0.28} width={W * 0.86} y={(yFrac(st.position) - 0.5) * H} opacity={0}>
        {ws.map((w) => txt(sc, w.w, { ref: words, opacity: 0, scale: 0.6, fill: w.e ? st.highlight : st.color }))}
      </Layout>
    ) as Layout;
    rows.push(row);
    node.add(row);
  });
  const flat = sc.words || [];
  return {
    node,
    *play() {
      const t0 = useThread().time();
      let shown = -1;
      for (let i = 0; i < flat.length; i++) {
        const w = flat[i];
        yield* until(t0, w.t);
        const page = pageAt(flat, w.t);
        if (page !== shown) {
          if (shown >= 0) rows[shown].opacity(0);
          rows[page].opacity(1);
          shown = page;
        }
        if (i > 0 && !flat[i - 1].e) words[i - 1].fill(st.color, 0.12);
        const cur = words[i];
        cur.fill(st.highlight);
        if (st.anim === 'none') {
          cur.opacity(1).scale(1);
        } else if (st.anim === 'fade' || st.anim === 'typewriter') {
          cur.scale(1);
          yield cur.opacity(1, 0.18);            // `yield` (no star) runs the tween in the background
        } else if (st.anim === 'slide_up') {
          cur.scale(1).y(st.font_px * 0.5);
          yield all(cur.opacity(1, 0.16), cur.y(0, 0.22, easeOutCubic));
        } else {
          yield all(cur.opacity(1, 0.1), cur.scale(1, 0.22, easeOutBack));
        }
      }
      yield* until(t0, sc.duration - 0.25);
      if (shown >= 0) yield* rows[shown].opacity(0, 0.2);
    },
  };
}

// ---- title_card: big heading, accent line, optional sub
function titleCard(sc: SceneItem, W: number, H: number, brand: Brand): Built {
  const node = background(sc, W, H);
  const st = sc.style;
  const y = (yFrac(st.position) - 0.5) * H;
  const head = txt(sc, sc.text || '', { y, opacity: 0, scale: st.anim === 'zoom' || st.anim === 'pop' ? 0.7 : 1, textWrap: true, width: W * 0.86 });
  const line = (<Rect width={0} height={Math.max(6, st.font_px * 0.08)} radius={4} fill={st.highlight} y={y + st.font_px * 0.85} />) as Rect;
  const sub = sc.sub ? txt(sc, sc.sub, { y: y + st.font_px * 1.45, fontSize: st.font_px * 0.42, fontWeight: 600, fill: brand.colors.secondary, opacity: 0, textWrap: true, width: W * 0.8 }) : null;
  node.add(head);
  node.add(line);
  if (sub) node.add(sub);
  return {
    node,
    *play() {
      const t0 = useThread().time();
      yield* all(head.opacity(1, 0.35), head.scale(1, 0.5, easeOutBack), line.width(W * 0.28, 0.6, easeOutCubic));
      if (sub) yield* sub.opacity(1, 0.3);
      yield* until(t0, sc.duration - 0.3);
      yield* all(head.opacity(0, 0.25), line.opacity(0, 0.25), ...(sub ? [sub.opacity(0, 0.25)] : []));
    },
  };
}

// ---- image_kenburns: slow zoom + pan over a photo, optional caption
function imageKenburns(sc: SceneItem, W: number, H: number): Built {
  const node = background(sc, W, H);
  const c = cover(sc._img, W, H);
  const k = kenburns(sc);
  const img = (<Img src={sc.image!} width={c.w} height={c.h} scale={k.s0} x={k.x0 * W} y={k.y0 * H} />) as Img;
  node.insert(img, 1);       // above the background colour, below dim + text
  if (sc.bg?.dim) node.add(<Rect width={W} height={H} fill={'#000000'} opacity={sc.bg.dim} />);
  const cap = sc.text ? caption(sc, W, H) : null;
  if (cap) node.add(cap);
  return {
    node,
    *play() {
      yield* all(
        img.scale(k.s1, sc.duration, linear),
        img.position([k.x1 * W, k.y1 * H], sc.duration, linear),
        ...(cap ? [chain(waitFor(0.25), cap.opacity(1, 0.35))] : []),
      );
    },
  };
}

function caption(sc: SceneItem, W: number, H: number): Rect {
  const st = sc.style;
  return (
    <Rect layout padding={[st.font_px * 0.25, st.font_px * 0.45]} radius={st.font_px * 0.2} fill={'rgba(0,0,0,0.55)'}
      y={(yFrac(st.position) - 0.5) * H} opacity={0}>
      {txt(sc, sc.text || '', { textWrap: true, maxWidth: W * 0.84 })}
    </Rect>
  ) as Rect;
}

// ---- video_clip: a clip from `start`, cover-fitted, optional caption
function videoClip(sc: SceneItem, W: number, H: number): Built {
  const node = background(sc, W, H);
  const c = cover(sc._vid, W, H);
  const v = createRef<Video>();
  node.insert(<Video ref={v} src={sc.video!} width={c.w} height={c.h} volume={sc.mute === false ? 1 : 0} />, 1);
  if (sc.bg?.dim) node.add(<Rect width={W} height={H} fill={'#000000'} opacity={sc.bg.dim} />);
  const cap = sc.text ? caption(sc, W, H) : null;
  if (cap) node.add(cap);
  return {
    node,
    *play() {
      v().seek(sc.start || 0);
      v().play();
      yield* all(waitFor(sc.duration), ...(cap ? [chain(waitFor(0.25), cap.opacity(1, 0.35))] : []));
      v().pause();
    },
  };
}

// ---- callout: a coloured box that pops in, optional sub line
function callout(sc: SceneItem, W: number, H: number, brand: Brand): Built {
  const node = background(sc, W, H);
  const st = sc.style;
  const box = (
    <Rect layout direction={'column'} alignItems={'center'} gap={st.font_px * 0.15}
      padding={[st.font_px * 0.35, st.font_px * 0.6]} radius={st.font_px * 0.3}
      fill={st.box ? st.highlight : 'rgba(0,0,0,0)'} y={(yFrac(st.position) - 0.5) * H} scale={0} rotation={-3}>
      {txt(sc, sc.text || '', { fill: st.box ? DARK(brand) : st.color, shadowBlur: 0, textWrap: true, maxWidth: W * 0.8 })}
      {sc.sub ? txt(sc, sc.sub, { fontSize: st.font_px * 0.45, fontWeight: 600, fill: st.box ? DARK(brand) : brand.colors.secondary, shadowBlur: 0, textWrap: true, maxWidth: W * 0.8 }) : null}
    </Rect>
  ) as Rect;
  node.add(box);
  return {
    node,
    *play() {
      const t0 = useThread().time();
      yield* all(box.scale(1, 0.4, easeOutBack), box.rotation(0, 0.4, easeOutCubic));
      yield* until(t0, sc.duration - 0.25);
      yield* box.scale(0, 0.22, easeInCubic);
    },
  };
}

// ---- lower_third: bar slides in from the side with name + title
function lowerThird(sc: SceneItem, W: number, H: number, brand: Brand): Built {
  const node = background(sc, W, H);
  const st = sc.style;
  const left = st.align !== 'right';
  const margin = W * 0.06;
  const group = (
    <Rect layout direction={'row'} gap={st.font_px * 0.3} y={(yFrac(st.position) - 0.5) * H} opacity={0}>
      <Rect width={Math.max(8, st.font_px * 0.12)} radius={4} fill={st.highlight} />
      <Rect layout direction={'column'} gap={st.font_px * 0.1} padding={[st.font_px * 0.2, st.font_px * 0.4]}
        radius={st.font_px * 0.15} fill={st.box ? 'rgba(0,0,0,0.6)' : 'rgba(0,0,0,0)'}>
        {txt(sc, sc.text || '', { textAlign: left ? 'left' : 'right', shadowBlur: 0 })}
        {sc.sub ? txt(sc, sc.sub, { fontSize: st.font_px * 0.55, fontWeight: 600, fill: brand.colors.secondary, textAlign: left ? 'left' : 'right', shadowBlur: 0 }) : null}
      </Rect>
    </Rect>
  ) as Rect;
  node.add(group);
  return {
    node,
    *play() {
      const t0 = useThread().time();
      const w = group.width();
      const xIn = left ? -W / 2 + margin + w / 2 : W / 2 - margin - w / 2;
      const xOut = left ? -W / 2 - w : W / 2 + w;
      group.x(xOut);
      yield* all(group.opacity(1, 0.2), group.x(xIn, 0.5, easeOutCubic));
      yield* until(t0, sc.duration - 0.4);
      yield* all(group.x(xOut, 0.35, easeInCubic), group.opacity(0, 0.35));
    },
  };
}

// ---- cta: heading, sub, pulsing button
function cta(sc: SceneItem, W: number, H: number, brand: Brand): Built {
  const node = background(sc, W, H);
  const st = sc.style;
  const head = txt(sc, sc.text || '', { y: sc.button ? -H * 0.1 : 0, opacity: 0, scale: 0.7, textWrap: true, width: W * 0.86 });
  const sub = sc.sub ? txt(sc, sc.sub, { y: -H * 0.1 + st.font_px * 1.1, fontSize: st.font_px * 0.42, fontWeight: 600, fill: brand.colors.secondary, opacity: 0, textWrap: true, width: W * 0.8 }) : null;
  const btn = sc.button ? (
    <Rect layout padding={[st.font_px * 0.3, st.font_px * 0.8]} radius={st.font_px} fill={st.highlight} y={H * 0.1} scale={0}>
      {txt(sc, sc.button, { fontSize: st.font_px * 0.6, fill: DARK(brand), shadowBlur: 0 })}
    </Rect>
  ) as Rect : null;
  node.add(head);
  if (sub) node.add(sub);
  if (btn) node.add(btn);
  return {
    node,
    *play() {
      const t0 = useThread().time();
      yield* all(head.opacity(1, 0.3), head.scale(1, 0.45, easeOutBack));
      if (sub) yield* sub.opacity(1, 0.25);
      if (btn) {
        yield* btn.scale(1, 0.4, easeOutBack);
        while (useThread().time() - t0 < sc.duration - 0.9) {
          yield* btn.scale(1.08, 0.35);
          yield* btn.scale(1, 0.35);
        }
      }
      yield* until(t0, sc.duration);
    },
  };
}

// ---- chart: bars grow (or a line draws) with value labels
function chart(sc: SceneItem, W: number, H: number, brand: Brand): Built {
  const node = background(sc, W, H);
  const st = sc.style;
  const ch = sc.chart!;
  const norm = chartNorm(ch);
  const n = norm.length;
  const areaW = W * 0.84;
  const areaH = H * (W < H ? 0.36 : 0.5);
  const baseY = areaH / 2;
  const slot = areaW / n;
  const barW = slot * 0.62;
  const fs = Math.min(st.font_px * 0.5, slot * 0.35);
  if (ch.title) node.add(txt(sc, ch.title, { y: -areaH / 2 - st.font_px * 1.2, fontSize: st.font_px * 0.7, textWrap: true, width: W * 0.86 }));
  node.add(<Rect width={areaW} height={3} fill={brand.colors.secondary} opacity={0.5} y={baseY} />);
  const bars = createRefArray<Rect>();
  const vals = createRefArray<Txt>();
  const line = createRef<Line>();
  const pts = norm.map((v, i) => [-areaW / 2 + slot * (i + 0.5), baseY - v * areaH] as [number, number]);
  norm.forEach((v, i) => {
    const x = -areaW / 2 + slot * (i + 0.5);
    if (ch.kind === 'bar') {
      node.add(<Rect ref={bars} width={barW} height={0} offset={[0, 1]} x={x} y={baseY} radius={[8, 8, 0, 0]} fill={i === n - 1 ? st.highlight : brand.colors.secondary} />);
    }
    node.add(txt(sc, formatValue(ch.values[i], ch.unit), { ref: vals, x, y: baseY - v * areaH - fs * 0.9, fontSize: fs, opacity: 0, shadowBlur: 0 }));
    node.add(txt(sc, ch.labels[i], { x, y: baseY + fs * 1.1, fontSize: fs * 0.85, fontWeight: 600, fill: brand.colors.secondary, shadowBlur: 0 }));
  });
  if (ch.kind === 'line') node.add(<Line ref={line} points={pts} stroke={st.highlight} lineWidth={Math.max(6, W * 0.008)} lineCap={'round'} lineJoin={'round'} end={0} />);
  return {
    node,
    *play() {
      const t0 = useThread().time();
      const grow = Math.min(1.2, sc.duration * 0.45);
      if (ch.kind === 'bar') {
        yield* all(...norm.map((v, i) => chain(waitFor(i * 0.08), bars[i].height(Math.max(2, v * areaH), grow, easeOutCubic))));
      } else {
        yield* line().end(1, grow, easeOutCubic);
      }
      yield* all(...vals.map((t) => t.opacity(1, 0.25)));
      yield* until(t0, sc.duration);
    },
  };
}

function build(sc: SceneItem, W: number, H: number, brand: Brand): Built {
  switch (sc.type) {
    case 'kinetic_text': return kinetic(sc, W, H);
    case 'title_card': return titleCard(sc, W, H, brand);
    case 'image_kenburns': return imageKenburns(sc, W, H);
    case 'video_clip': return videoClip(sc, W, H);
    case 'callout': return callout(sc, W, H, brand);
    case 'lower_third': return lowerThird(sc, W, H, brand);
    case 'cta': return cta(sc, W, H, brand);
    case 'chart': return chart(sc, W, H, brand);
    default: return titleCard({ ...sc, text: sc.text || '' } as SceneItem, W, H, brand);
  }
}

function brandLayer(doc: SceneDoc, W: number, H: number): Rect {
  const b = doc.video.brand;
  const layer = (<Rect width={W} height={H} />) as Rect;
  const m = Math.min(W, H) * 0.04;
  if (b.logo) {
    const lw = W * 0.14;
    const right = b.logo_pos === 'tr' || b.logo_pos === 'br';
    const bottom = b.logo_pos === 'bl' || b.logo_pos === 'br';
    const logo = (<Img src={b.logo} width={lw} offset={[right ? 1 : -1, bottom ? 1 : -1]} />) as Img;
    logo.position([right ? W / 2 - m : -W / 2 + m, bottom ? H / 2 - m : -H / 2 + m]);
    layer.add(logo);
  }
  if (b.handle) {
    layer.add(<Txt text={b.handle} fontFamily={b.fonts.body} fontWeight={600} fontSize={Math.min(W, H) * 0.032}
      fill={b.colors.secondary} opacity={0.85} y={H / 2 - H * 0.045} />);
  }
  return layer;
}

function* loadFonts(list: SceneDoc['_fonts']): ThreadGenerator {
  if (!list || !list.length || typeof FontFace === 'undefined') return;
  const faces = list.map((f) => new FontFace(f.family, `url(${f.url})`, { weight: String(f.weight) }));
  // yielding a promise pauses the scene until it settles (fonts must be ready before the first frame is drawn)
  yield Promise.all(faces.map((f) => f.load().then((ff) => (document as any).fonts.add(ff)).catch(() => undefined)));
}

export default makeScene2D('main', function* (view) {
  const doc = useScene().variables.get('scene', null as unknown as SceneDoc)() as SceneDoc;
  if (!doc || !doc.scenes) {
    yield* waitFor(1);
    return;
  }
  const W = doc.video.w;
  const H = doc.video.h;
  yield* loadFonts(doc._fonts);
  view.fill(doc.video.bg);
  const stage = (<Rect width={W} height={H} clip />) as Rect;
  view.add(stage);
  view.add(brandLayer(doc, W, H));

  let prev: Rect | null = null;
  for (const sc of doc.scenes) {
    const { node, play } = build(sc, W, H, doc.video.brand);
    const tr = prev ? sc.transition : 'cut';
    if (tr === 'fade') node.opacity(0);
    if (tr === 'slide') node.x(W);
    stage.add(node);
    const old = prev;
    const enter = function* (): ThreadGenerator {
      if (tr === 'fade') yield* node.opacity(1, TRANSITION_S);
      else if (tr === 'slide') yield* node.x(0, TRANSITION_S, easeOutCubic);
      old?.remove();
    };
    yield* all(play(), enter(), waitFor(sc.duration));
    prev = node;
  }
});
