// Scene JSON v1 (normalized) — types and pure helpers shared by the Revideo project and the Remotion composition,
// so both engines place and time things the same way. Format: docs/scene-json.md.

export type Word = { w: string; t: number; d: number; e?: boolean; p: number };
export type Style = {
  anim: 'pop' | 'fade' | 'slide_up' | 'typewriter' | 'zoom' | 'none';
  position: 'top' | 'center' | 'bottom';
  size: 's' | 'm' | 'l' | 'xl';
  font_px: number;
  font: string;
  color: string;
  highlight: string;
  align: 'left' | 'center' | 'right';
  per_page: number;
  box: boolean;
};
export type Bg = { color?: string; gradient?: [string, string]; image?: string; video?: string; dim: number };
export type Media = { w: number; h: number; dur?: number };
export type Chart = { kind: 'bar' | 'line'; labels: string[]; values: number[]; unit: string; title?: string };
export type SceneItem = {
  id: string;
  // model3d never reaches the engines: lib/model3d.mjs turns it into kinetic_text / video_clip over a rendered clip first
  type: 'kinetic_text' | 'title_card' | 'image_kenburns' | 'video_clip' | 'callout' | 'chart' | 'lower_third' | 'cta' | 'model3d';
  at: number;
  duration: number;
  text?: string;
  sub?: string;
  button?: string;
  words?: Word[];
  style: Style;
  bg: Bg;
  image?: string;
  zoom?: 'in' | 'out';
  pan?: 'none' | 'left' | 'right' | 'up' | 'down';
  video?: string;
  start?: number;
  mute?: boolean;
  chart?: Chart;
  transition: 'cut' | 'fade' | 'slide';
  _img?: Media;
  _vid?: Media;
};
export type Brand = {
  name?: string;
  handle?: string;
  logo?: string;
  logo_pos: 'tl' | 'tr' | 'bl' | 'br';
  colors: { primary: string; secondary: string; accent: string; bg: string; text: string };
  fonts: { heading: string; body: string };
};
export type SceneDoc = {
  version: 1;
  video: { w: number; h: number; fps: number; duration: number; bg: string; brand: Brand };
  audio: Record<string, unknown>;
  scenes: SceneItem[];
  _fonts?: { family: string; url: string; weight: number }[];
};

export const TRANSITION_S = 0.3;

export const clamp = (x: number, a: number, b: number) => Math.max(a, Math.min(b, x));

/** Words grouped by page (`p`), in order. */
export function pages(words: Word[] = []): Word[][] {
  const out: Word[][] = [];
  for (const w of words) (out[w.p] ||= []).push(w);
  return out.filter(Boolean);
}

/** Page shown at scene-local time t: the page of the last word that has started (-1 before the first word). */
export function pageAt(words: Word[] = [], t: number): number {
  let p = -1;
  for (const w of words) if (w.t <= t) p = w.p;
  return p;
}

/** Index (in `words`) of the word being spoken at t, -1 when none. */
export function activeWord(words: Word[] = [], t: number): number {
  let k = -1;
  words.forEach((w, i) => { if (w.t <= t) k = i; });
  return k;
}

/** Vertical centre of a text block, as a fraction of the frame height (0 = top). */
export function yFrac(position: Style['position']): number {
  return position === 'top' ? 0.2 : position === 'bottom' ? 0.78 : 0.5;
}

/** Size that covers W×H keeping the media's aspect ratio. */
export function cover(m: Media | undefined, W: number, H: number): { w: number; h: number } {
  if (!m || !m.w || !m.h) return { w: W, h: H };
  const k = Math.max(W / m.w, H / m.h);
  return { w: m.w * k, h: m.h * k };
}

/** Ken Burns start/end: scale and offset (fraction of W/H). */
export function kenburns(sc: SceneItem): { s0: number; s1: number; x0: number; x1: number; y0: number; y1: number } {
  const [s0, s1] = sc.zoom === 'out' ? [1.18, 1.04] : [1.04, 1.18];
  const m = 0.05;
  const pan = sc.pan || 'none';
  return {
    s0, s1,
    x0: pan === 'left' ? m : pan === 'right' ? -m : 0,
    x1: pan === 'left' ? -m : pan === 'right' ? m : 0,
    y0: pan === 'up' ? m : pan === 'down' ? -m : 0,
    y1: pan === 'up' ? -m : pan === 'down' ? m : 0,
  };
}

/** Bars/points for a chart scene: value → 0..1 of the max (min 0). */
export function chartNorm(ch: Chart): number[] {
  const max = Math.max(...ch.values.map((v) => Math.max(0, v)), 1e-9);
  return ch.values.map((v) => clamp(v / max, 0, 1));
}

export function formatValue(v: number, unit: string): string {
  const s = Math.abs(v) >= 100 || Number.isInteger(v) ? Math.round(v).toLocaleString('en-IN') : v.toFixed(1);
  return unit ? `${s}${unit}` : s;
}

export const easeOutBack = (x: number) => {
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2);
};
export const easeOutCubic = (x: number) => 1 - Math.pow(1 - x, 3);
