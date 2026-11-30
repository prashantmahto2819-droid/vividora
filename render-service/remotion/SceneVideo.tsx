// Remotion composition for scene JSON v1 — the same scene types and timing as the Revideo project
// (shared/scene.ts holds the shared maths). Every scene is a <Sequence>; a fade/slide transition starts the next
// scene TRANSITION_S early on top of the previous one.
import React, { useEffect, useState } from 'react';
import {
  AbsoluteFill, continueRender, delayRender, Easing, Img, interpolate, OffthreadVideo, Sequence, spring,
  useCurrentFrame, useVideoConfig,
} from 'remotion';
import {
  activeWord, chartNorm, clamp, cover, formatValue, kenburns, pageAt, pages, TRANSITION_S, yFrac,
} from '../shared/scene';
import type { Brand, SceneDoc, SceneItem } from '../shared/scene';

type P = { sc: SceneItem; brand: Brand };

const useT = () => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  return { frame, fps, t: frame / fps, W: width, H: height };
};

const fadeIO = (t: number, dur: number, inS = 0.3, outS = 0.25) =>
  Math.min(clamp(t / inS, 0, 1), clamp((dur - t) / outS, 0, 1));

const textStyle = (sc: SceneItem, extra: React.CSSProperties = {}): React.CSSProperties => ({
  fontFamily: `'${sc.style.font}', 'Mukta', sans-serif`,
  fontWeight: 800,
  fontSize: sc.style.font_px,
  color: sc.style.color,
  lineHeight: 1.2,
  textAlign: 'center',
  textShadow: `0 ${sc.style.font_px * 0.04}px ${sc.style.font_px * 0.15}px rgba(0,0,0,0.55)`,
  ...extra,
});

const Block: React.FC<{ y: number; children: React.ReactNode; style?: React.CSSProperties }> = ({ y, children, style }) => (
  <AbsoluteFill style={{ justifyContent: 'flex-start', alignItems: 'center' }}>
    <div style={{ position: 'absolute', top: `${y * 100}%`, transform: 'translateY(-50%)', width: '100%',
      display: 'flex', flexDirection: 'column', alignItems: 'center', ...style }}>
      {children}
    </div>
  </AbsoluteFill>
);

const Background: React.FC<{ sc: SceneItem }> = ({ sc }) => {
  const bg = sc.bg || { dim: 0 };
  const { W, H } = useT();
  const fill = bg.gradient ? `linear-gradient(180deg, ${bg.gradient[0]}, ${bg.gradient[1]})` : bg.color || '#000000';
  return (
    <AbsoluteFill style={{ background: fill }}>
      {bg.image && sc.type !== 'image_kenburns' ? (
        <Img src={bg.image} style={{ width: W, height: H, objectFit: 'cover' }} />
      ) : null}
      {bg.video && sc.type !== 'video_clip' ? (
        <OffthreadVideo src={bg.video} muted style={{ width: W, height: H, objectFit: 'cover' }} />
      ) : null}
    </AbsoluteFill>
  );
};

const Dim: React.FC<{ sc: SceneItem }> = ({ sc }) =>
  sc.bg?.dim ? <AbsoluteFill style={{ background: '#000', opacity: sc.bg.dim }} /> : null;

// ---- kinetic_text
const Kinetic: React.FC<P> = ({ sc }) => {
  const { frame, fps, t } = useT();
  const st = sc.style;
  const words = sc.words || [];
  const page = pageAt(words, t);
  const active = activeWord(words, t);
  if (page < 0) return null;
  const group = pages(words)[page] || [];
  const end = clamp((sc.duration - t) / 0.2, 0, 1);
  return (
    <Block y={yFrac(st.position)} style={{ opacity: end }}>
      <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'center', alignItems: 'center',
        gap: `0 ${st.font_px * 0.28}px`, width: '86%' }}>
        {group.map((w) => {
          const k = words.indexOf(w);
          const local = t - w.t;
          const on = local >= 0;
          const s = spring({ frame: frame - Math.round(w.t * fps), fps, config: { damping: 12, stiffness: 180 } });
          let scale = 1;
          let dy = 0;
          let opacity = on ? 1 : 0;
          if (on && (st.anim === 'pop' || st.anim === 'zoom')) { scale = 0.6 + 0.4 * s; opacity = clamp(local / 0.1, 0, 1); }
          if (on && (st.anim === 'fade' || st.anim === 'typewriter')) opacity = clamp(local / 0.18, 0, 1);
          if (on && st.anim === 'slide_up') { opacity = clamp(local / 0.16, 0, 1); dy = (1 - s) * st.font_px * 0.5; }
          const hl = k === active || w.e;
          return (
            <span key={k} style={{ ...textStyle(sc), color: hl ? st.highlight : st.color, opacity,
              transform: `translateY(${dy}px) scale(${scale})`, display: 'inline-block' }}>{w.w}</span>
          );
        })}
      </div>
    </Block>
  );
};

// ---- title_card
const TitleCard: React.FC<P> = ({ sc, brand }) => {
  const { frame, fps, t, W } = useT();
  const st = sc.style;
  const s = spring({ frame, fps, config: { damping: 13 } });
  const pop = st.anim === 'zoom' || st.anim === 'pop';
  const o = fadeIO(t, sc.duration);
  const lineW = interpolate(t, [0, 0.6], [0, W * 0.28], { extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
  return (
    <Block y={yFrac(st.position)} style={{ opacity: o }}>
      <div style={{ ...textStyle(sc), width: '86%', transform: `scale(${pop ? 0.7 + 0.3 * s : 1})` }}>{sc.text}</div>
      <div style={{ width: lineW, height: Math.max(6, st.font_px * 0.08), borderRadius: 4, background: st.highlight,
        marginTop: st.font_px * 0.2 }} />
      {sc.sub ? (
        <div style={{ ...textStyle(sc), fontSize: st.font_px * 0.42, fontWeight: 600, color: brand.colors.secondary,
          marginTop: st.font_px * 0.3, width: '80%', opacity: clamp((t - 0.5) / 0.3, 0, 1) }}>{sc.sub}</div>
      ) : null}
    </Block>
  );
};

const Caption: React.FC<{ sc: SceneItem }> = ({ sc }) => {
  const { t } = useT();
  if (!sc.text) return null;
  const st = sc.style;
  return (
    <Block y={yFrac(st.position)} style={{ opacity: clamp((t - 0.25) / 0.35, 0, 1) }}>
      <div style={{ ...textStyle(sc), maxWidth: '84%', background: 'rgba(0,0,0,0.55)', borderRadius: st.font_px * 0.2,
        padding: `${st.font_px * 0.25}px ${st.font_px * 0.45}px` }}>{sc.text}</div>
    </Block>
  );
};

// ---- image_kenburns
const ImageKenburns: React.FC<P> = ({ sc }) => {
  const { t, W, H } = useT();
  const k = kenburns(sc);
  const u = clamp(t / sc.duration, 0, 1);
  const c = cover(sc._img, W, H);
  const s = k.s0 + (k.s1 - k.s0) * u;
  const x = (k.x0 + (k.x1 - k.x0) * u) * W;
  const y = (k.y0 + (k.y1 - k.y0) * u) * H;
  return (
    <>
      <AbsoluteFill style={{ justifyContent: 'center', alignItems: 'center', overflow: 'hidden' }}>
        <Img src={sc.image!} style={{ width: c.w, height: c.h, objectFit: 'cover', flexShrink: 0,
          transform: `translate(${x}px, ${y}px) scale(${s})` }} />
      </AbsoluteFill>
      <Dim sc={sc} />
      <Caption sc={sc} />
    </>
  );
};

// ---- video_clip
const VideoClip: React.FC<P> = ({ sc }) => {
  const { fps, W, H } = useT();
  return (
    <>
      <AbsoluteFill>
        <OffthreadVideo src={sc.video!} startFrom={Math.round((sc.start || 0) * fps)} muted={sc.mute !== false}
          style={{ width: W, height: H, objectFit: 'cover' }} />
      </AbsoluteFill>
      <Dim sc={sc} />
      <Caption sc={sc} />
    </>
  );
};

// ---- callout
const Callout: React.FC<P> = ({ sc, brand }) => {
  const { frame, fps, t } = useT();
  const st = sc.style;
  const s = spring({ frame, fps, config: { damping: 11 } });
  const out = clamp((sc.duration - t) / 0.22, 0, 1);
  const dark = brand.colors.bg;
  return (
    <Block y={yFrac(st.position)}>
      <div style={{ background: st.box ? st.highlight : 'transparent', borderRadius: st.font_px * 0.3,
        padding: `${st.font_px * 0.35}px ${st.font_px * 0.6}px`, maxWidth: '84%', display: 'flex', flexDirection: 'column',
        alignItems: 'center', gap: st.font_px * 0.15, transform: `scale(${s * out}) rotate(${-3 * (1 - s)}deg)` }}>
        <div style={{ ...textStyle(sc), color: st.box ? dark : st.color, textShadow: 'none' }}>{sc.text}</div>
        {sc.sub ? <div style={{ ...textStyle(sc), fontSize: st.font_px * 0.45, fontWeight: 600,
          color: st.box ? dark : brand.colors.secondary, textShadow: 'none' }}>{sc.sub}</div> : null}
      </div>
    </Block>
  );
};

// ---- lower_third
const LowerThird: React.FC<P> = ({ sc, brand }) => {
  const { t, W } = useT();
  const st = sc.style;
  const left = st.align !== 'right';
  const inU = interpolate(t, [0, 0.5], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
  const outU = interpolate(t, [sc.duration - 0.4, sc.duration - 0.05], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.in(Easing.cubic) });
  const shift = (1 - inU + outU) * W * (left ? -1 : 1);
  return (
    <Block y={yFrac(st.position)} style={{ alignItems: left ? 'flex-start' : 'flex-end', padding: `0 ${W * 0.06}px`,
      boxSizing: 'border-box' }}>
      <div style={{ display: 'flex', flexDirection: left ? 'row' : 'row-reverse', gap: st.font_px * 0.3,
        transform: `translateX(${shift}px)`, opacity: Math.min(inU * 3, 1 - outU) }}>
        <div style={{ width: Math.max(8, st.font_px * 0.12), borderRadius: 4, background: st.highlight }} />
        <div style={{ background: st.box ? 'rgba(0,0,0,0.6)' : 'transparent', borderRadius: st.font_px * 0.15,
          padding: `${st.font_px * 0.2}px ${st.font_px * 0.4}px` }}>
          <div style={{ ...textStyle(sc), textAlign: left ? 'left' : 'right', textShadow: 'none' }}>{sc.text}</div>
          {sc.sub ? <div style={{ ...textStyle(sc), fontSize: st.font_px * 0.55, fontWeight: 600, color: brand.colors.secondary,
            textAlign: left ? 'left' : 'right', textShadow: 'none' }}>{sc.sub}</div> : null}
        </div>
      </div>
    </Block>
  );
};

// ---- cta
const Cta: React.FC<P> = ({ sc, brand }) => {
  const { frame, fps, t, H } = useT();
  const st = sc.style;
  const s = spring({ frame, fps, config: { damping: 13 } });
  const btnIn = spring({ frame: frame - Math.round(0.55 * fps), fps, config: { damping: 10 } });
  const pulse = t > 0.95 && t < sc.duration - 0.9 ? 1 + 0.04 * (1 - Math.cos(((t - 0.95) / 0.7) * Math.PI * 2)) : 1;
  return (
    <AbsoluteFill>
      <Block y={sc.button ? 0.4 : 0.5}>
        <div style={{ ...textStyle(sc), width: '86%', opacity: clamp(t / 0.3, 0, 1), transform: `scale(${0.7 + 0.3 * s})` }}>{sc.text}</div>
        {sc.sub ? <div style={{ ...textStyle(sc), fontSize: st.font_px * 0.42, fontWeight: 600, color: brand.colors.secondary,
          width: '80%', marginTop: st.font_px * 0.25, opacity: clamp((t - 0.35) / 0.25, 0, 1) }}>{sc.sub}</div> : null}
      </Block>
      {sc.button ? (
        <Block y={0.6}>
          <div style={{ background: st.highlight, borderRadius: st.font_px, padding: `${st.font_px * 0.3}px ${st.font_px * 0.8}px`,
            transform: `scale(${btnIn * pulse})`, marginTop: H * 0 }}>
            <div style={{ ...textStyle(sc), fontSize: st.font_px * 0.6, color: brand.colors.bg, textShadow: 'none' }}>{sc.button}</div>
          </div>
        </Block>
      ) : null}
    </AbsoluteFill>
  );
};

// ---- chart
const Chart: React.FC<P> = ({ sc, brand }) => {
  const { t, W, H } = useT();
  const st = sc.style;
  const ch = sc.chart!;
  const norm = chartNorm(ch);
  const n = norm.length;
  const areaW = W * 0.84;
  const areaH = H * (W < H ? 0.36 : 0.5);
  const slot = areaW / n;
  const fs = Math.min(st.font_px * 0.5, slot * 0.35);
  const grow = Math.min(1.2, sc.duration * 0.45);
  const valOp = clamp((t - grow - n * 0.08) / 0.25, 0, 1);
  const top = (H - areaH) / 2;
  const u = (i: number) => Easing.out(Easing.cubic)(clamp((t - i * 0.08) / grow, 0, 1));
  const pts = norm.map((v, i) => `${slot * (i + 0.5)},${areaH - v * areaH}`);
  const lineU = Easing.out(Easing.cubic)(clamp(t / grow, 0, 1));
  return (
    <AbsoluteFill>
      {ch.title ? <Block y={(top - st.font_px * 1.2) / H}><div style={{ ...textStyle(sc), fontSize: st.font_px * 0.7, width: '86%' }}>{ch.title}</div></Block> : null}
      <div style={{ position: 'absolute', left: (W - areaW) / 2, top, width: areaW, height: areaH }}>
        <div style={{ position: 'absolute', left: 0, right: 0, bottom: 0, height: 3, background: brand.colors.secondary, opacity: 0.5 }} />
        {ch.kind === 'line' ? (
          <svg width={areaW} height={areaH} style={{ position: 'absolute', left: 0, top: 0, overflow: 'visible' }}>
            <polyline points={pts.join(' ')} fill="none" stroke={st.highlight} strokeWidth={Math.max(6, W * 0.008)}
              strokeLinecap="round" strokeLinejoin="round" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - lineU} />
          </svg>
        ) : null}
        {norm.map((v, i) => (
          <React.Fragment key={i}>
            {ch.kind === 'bar' ? (
              <div style={{ position: 'absolute', bottom: 0, left: slot * i + slot * 0.19, width: slot * 0.62,
                height: Math.max(2, v * areaH * u(i)), background: i === n - 1 ? st.highlight : brand.colors.secondary,
                borderRadius: '8px 8px 0 0' }} />
            ) : null}
            <div style={{ ...textStyle(sc), position: 'absolute', left: slot * i, width: slot, fontSize: fs, textShadow: 'none',
              top: areaH - v * areaH - fs * 1.5, opacity: valOp }}>{formatValue(ch.values[i], ch.unit)}</div>
            <div style={{ ...textStyle(sc), position: 'absolute', left: slot * i, width: slot, fontSize: fs * 0.85, fontWeight: 600,
              color: brand.colors.secondary, textShadow: 'none', top: areaH + fs * 0.5 }}>{ch.labels[i]}</div>
          </React.Fragment>
        ))}
      </div>
    </AbsoluteFill>
  );
};

const BODY: Record<SceneItem['type'], React.FC<P>> = {
  kinetic_text: Kinetic, title_card: TitleCard, image_kenburns: ImageKenburns, video_clip: VideoClip,
  callout: Callout, chart: Chart, lower_third: LowerThird, cta: Cta,
};

const SceneFrame: React.FC<P & { first: boolean }> = ({ sc, brand, first }) => {
  const { t, W } = useT();
  const Body = BODY[sc.type] || TitleCard;
  const tr = first ? 'cut' : sc.transition;
  const u = clamp(t / TRANSITION_S, 0, 1);
  const style: React.CSSProperties = tr === 'fade' ? { opacity: u }
    : tr === 'slide' ? { transform: `translateX(${(1 - Easing.out(Easing.cubic)(u)) * W}px)` } : {};
  return (
    <AbsoluteFill style={{ overflow: 'hidden', ...style }}>
      <Background sc={sc} />
      {sc.type === 'image_kenburns' || sc.type === 'video_clip' ? null : <Dim sc={sc} />}
      <Body sc={sc} brand={brand} />
    </AbsoluteFill>
  );
};

const BrandLayer: React.FC<{ brand: Brand }> = ({ brand }) => {
  const { W, H } = useT();
  const m = Math.min(W, H) * 0.04;
  const right = brand.logo_pos === 'tr' || brand.logo_pos === 'br';
  const bottom = brand.logo_pos === 'bl' || brand.logo_pos === 'br';
  return (
    <AbsoluteFill>
      {brand.logo ? (
        <Img src={brand.logo} style={{ position: 'absolute', width: W * 0.14, [right ? 'right' : 'left']: m,
          [bottom ? 'bottom' : 'top']: m }} />
      ) : null}
      {brand.handle ? (
        <div style={{ position: 'absolute', left: 0, right: 0, bottom: H * 0.03, textAlign: 'center',
          fontFamily: `'${brand.fonts.body}', 'Mukta', sans-serif`, fontWeight: 600, fontSize: Math.min(W, H) * 0.032,
          color: brand.colors.secondary, opacity: 0.85 }}>{brand.handle}</div>
      ) : null}
    </AbsoluteFill>
  );
};

function useFonts(list: SceneDoc['_fonts']) {
  const [handle] = useState(() => delayRender('vividora fonts'));
  useEffect(() => {
    const faces = (list || []).map((f) => new FontFace(f.family, `url(${f.url})`, { weight: String(f.weight) }));
    Promise.all(faces.map((f) => f.load().then((ff) => (document as any).fonts.add(ff)).catch(() => undefined)))
      .finally(() => continueRender(handle));
  }, [handle, list]);
}

export const SceneVideo: React.FC<{ scene: SceneDoc }> = ({ scene }) => {
  useFonts(scene._fonts);
  const { fps } = useVideoConfig();
  const tr = Math.round(TRANSITION_S * fps);
  const scenes = scene.scenes || [];
  return (
    <AbsoluteFill style={{ background: scene.video.bg }}>
      {scenes.map((sc, i) => {
        const next = scenes[i + 1];
        const overlap = next && next.transition !== 'cut' ? tr : 0;   // stay under the next scene while it comes in
        const from = Math.round(sc.at * fps);
        const len = Math.max(1, Math.round(sc.duration * fps) + overlap);
        return (
          <Sequence key={sc.id || i} from={from} durationInFrames={len} layout="none">
            <SceneFrame sc={sc} brand={scene.video.brand} first={i === 0} />
          </Sequence>
        );
      })}
      <BrandLayer brand={scene.video.brand} />
    </AbsoluteFill>
  );
};
