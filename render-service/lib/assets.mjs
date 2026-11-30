// Scene JSON assets → URLs the headless browser can load.
// Local files are only served from ASSET_ROOTS (default /media,/data,/raw) through GET /files?k=<key>&p=<path>,
// with a random per-process key so nothing else on the docker network can read the volume through us.
import { randomBytes } from 'node:crypto';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { existsSync, realpathSync, statSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const run = promisify(execFile);
const HERE = path.dirname(fileURLToPath(import.meta.url));

export const FILE_KEY = randomBytes(16).toString('hex');
export const ASSET_ROOTS = (process.env.ASSET_ROOTS || '/media,/data,/raw')
  .split(',').map((s) => s.trim()).filter(Boolean);
export const MEDIA_BASE = process.env.ASSET_BASE || ASSET_ROOTS[0] || '/media';
export const FONTS_DIR = process.env.FONTS_DIR || path.resolve(HERE, '..', 'fonts');

// bundled families (server/fonts, copied into the image) → files + CSS weight
export const FONT_FILES = {
  Mukta: [['Mukta-Bold.ttf', 700], ['Mukta-ExtraBold.ttf', 800]],
  Hind: [['Hind-SemiBold.ttf', 600], ['Hind-Bold.ttf', 700]],
  Baloo2: [['Baloo2.ttf', 700]],
  Poppins: [['Poppins-SemiBold.ttf', 600], ['Poppins-Bold.ttf', 700], ['Poppins-ExtraBold.ttf', 800]],
  NotoSansDevanagari: [['NotoSansDevanagari.ttf', 700]],
  Inter: [['Inter-Black.otf', 800]],
  Lora: [['Lora.ttf', 700]],
};

const isUrl = (s) => /^https?:\/\//i.test(s);

/** Absolute local path for an asset ref, or null when it is outside ASSET_ROOTS / missing. */
export function localPath(ref) {
  if (!ref || isUrl(ref)) return null;
  if (ref.split(/[\\/]/).includes('..')) return null;
  const abs = path.isAbsolute(ref) ? ref : path.join(MEDIA_BASE, ref);
  if (!existsSync(abs)) return null;
  const real = realpathSync(abs);
  const ok = ASSET_ROOTS.some((r) => {
    try {
      const rr = realpathSync(r);
      return real === rr || real.startsWith(rr + path.sep);
    } catch {
      return false;
    }
  });
  return ok && statSync(real).isFile() ? real : null;
}

async function probe(src) {
  try {
    const { stdout } = await run('ffprobe', ['-v', 'error', '-select_streams', 'v:0', '-show_entries',
      'stream=width,height:format=duration', '-of', 'json', src], { timeout: 30000 });
    const j = JSON.parse(stdout);
    const s = (j.streams || [])[0] || {};
    return { w: s.width || 0, h: s.height || 0, dur: parseFloat((j.format || {}).duration || '0') || 0 };
  } catch {
    return null;
  }
}

/**
 * Deep-copy the normalized scene, turn every asset into a URL, probe image/video sizes (`_img`), and list the
 * fonts the browser must load (`_fonts`). `base` is how the browser reaches this server (http://127.0.0.1:PORT).
 * Throws an Error (Hindi + English) when a local asset is missing or outside the allowed folders.
 */
export async function prepareScene(scene, base) {
  const doc = structuredClone(scene);
  const missing = [];
  const toUrl = (ref) => {
    if (!ref) return ref;
    if (isUrl(ref)) return ref;
    const p = localPath(ref);
    if (!p) {
      missing.push(ref);
      return ref;
    }
    return `${base}/files?k=${FILE_KEY}&p=${encodeURIComponent(p)}`;
  };
  const probeRef = async (ref) => probe(isUrl(ref) ? ref : localPath(ref) || ref);

  const video = doc.video || {};
  const brand = video.brand || {};
  if (brand.logo) brand.logo = toUrl(brand.logo);
  const audio = doc.audio || {};
  // audio stays a local path / URL: the post-mix (lib/audio.mjs) reads it with ffmpeg, not the browser
  for (const k of ['voice', 'music']) {
    if (audio[k] && !isUrl(audio[k])) {
      const p = localPath(audio[k]);
      if (!p) missing.push(audio[k]);
      else audio[k] = p;
    }
  }

  const families = new Map();
  const addFont = (f) => {
    if (!f) return f;
    if (/\.(ttf|otf)$/i.test(f)) {
      const fam = `VividoraCustom${families.size}`;
      families.set(fam, [[toUrl(f), 700]]);
      return fam;
    }
    const files = FONT_FILES[f] || FONT_FILES.Mukta;
    const fam = FONT_FILES[f] ? f : 'Mukta';
    families.set(fam, files.map(([file, weight]) => [`${base}/fonts/${file}`, weight]));
    return fam;
  };
  const fonts = brand.fonts || {};
  for (const k of Object.keys(fonts)) fonts[k] = addFont(fonts[k]);

  for (const sc of doc.scenes || []) {
    if (sc.style && sc.style.font) sc.style.font = addFont(sc.style.font);
    const bg = sc.bg || {};
    for (const [obj, key] of [[sc, 'image'], [sc, 'video'], [bg, 'image'], [bg, 'video']]) {
      if (!obj[key]) continue;
      const meta = await probeRef(obj[key]);
      if (meta) sc[key === 'image' ? '_img' : '_vid'] = meta;
      obj[key] = toUrl(obj[key]);
    }
  }
  if (missing.length) {
    throw new Error(`file नहीं मिली या allowed folder (${ASSET_ROOTS.join(', ')}) से बाहर है: ${missing.join(', ')} ` +
      '(asset missing or outside the allowed folders)');
  }
  doc._fonts = [...families.entries()].flatMap(([family, list]) => list.map(([url, weight]) => ({ family, url, weight })));
  return doc;
}
