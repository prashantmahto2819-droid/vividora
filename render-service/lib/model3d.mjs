// model3d scenes in the sidecar (MODEL3D_SIDECAR=1 on the Python side): every model3d scene is drawn with headless
// three.js in the same Chromium the engines use (puppeteer, already pulled in by @revideo/renderer), frame by
// frame, piped into ffmpeg → a clip in WORK_DIR. The scene then becomes kinetic_text over that clip (captions stay
// word-timed) or a muted video_clip — so Revideo and Remotion draw it without knowing about 3D.
// Page: render-service/model3d/index.html + player.mjs; three.js in render-service/model3d/vendor (Dockerfile
// copies web/dist/assets/three.module.min.js, gltf-loader.js, bgu.js). UNTESTED in CI (needs Chromium + WebGL via
// SwiftShader) — try it on the server: docs/product-3d.md → "Sidecar 3D".
import { spawn } from 'node:child_process';
import { createReadStream, existsSync, statSync } from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { localPath } from './assets.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const PAGE_DIR = path.resolve(HERE, '..', 'model3d');
const CHROME = process.env.CHROME_PATH || process.env.PUPPETEER_EXECUTABLE_PATH || undefined;
const FFMPEG = process.env.FFMPEG_PATH || 'ffmpeg';
const TYPES = { '.html': 'text/html', '.mjs': 'text/javascript', '.js': 'text/javascript', '.glb': 'model/gltf-binary' };

export const hasModel3d = (doc) => (doc?.scenes || []).some((s) => s && s.type === 'model3d');

async function puppeteer() {
  for (const name of ['puppeteer', 'puppeteer-core']) {
    try { return (await import(name)).default; } catch { /* next */ }
  }
  throw new Error('puppeteer नहीं मिला — model3d के लिए sidecar में puppeteer चाहिए (npm i puppeteer-core) (puppeteer missing)');
}

// tiny static server: the page, three.js vendor files and the scene's .glb (Chromium blocks ES modules on file://)
function serve(glbFiles) {
  const srv = http.createServer((req, res) => {
    const u = new URL(req.url, 'http://x');
    let file = null;
    if (u.pathname.startsWith('/glb/')) file = glbFiles.get(u.pathname.slice(5));
    else {
      const p = path.normalize(path.join(PAGE_DIR, decodeURIComponent(u.pathname)));
      if (p.startsWith(PAGE_DIR + path.sep) && existsSync(p) && statSync(p).isFile()) file = p;
    }
    if (!file) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { 'content-type': TYPES[path.extname(file)] || 'application/octet-stream' });
    createReadStream(file).pipe(res);
  });
  return new Promise((resolve) => srv.listen(0, '127.0.0.1', () => resolve(srv)));
}

function encoder(out, fps, signal) {
  const p = spawn(FFMPEG, ['-hide_banner', '-v', 'error', '-y', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', String(fps), '-i', '-',
    '-c:v', 'libx264', '-preset', process.env.MODEL3D_X264_PRESET || 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p', out]);
  let err = '';
  p.stderr.on('data', (d) => { err = (err + d).slice(-3000); });
  const done = new Promise((resolve, reject) => {
    p.on('error', reject);
    p.on('close', (code) => (code === 0 ? resolve(out) : reject(new Error(`ffmpeg (model3d) code ${code}: ${err}`))));
  });
  signal?.addEventListener('abort', () => p.kill('SIGKILL'), { once: true });
  const write = (buf) => new Promise((resolve) => (p.stdin.write(buf) ? resolve() : p.stdin.once('drain', resolve)));
  return { write, end: () => { p.stdin.end(); return done; } };
}

function swap(sc, clip) {
  const keep = Object.fromEntries(['id', 'duration', 'transition', 'style', 'at'].filter((k) => k in sc).map((k) => [k, sc[k]]));
  if (sc.words && sc.words.length) {
    return { ...keep, type: 'kinetic_text', text: sc.text || sc.words.map((w) => w.w).join(' '), words: sc.words, bg: { video: clip, dim: 0 } };
  }
  return { ...keep, type: 'video_clip', video: clip, mute: true, start: 0, bg: { color: sc.bg?.color || '#000000', dim: 0 } };
}

/** Normalized scene JSON (asset paths, not URLs yet) → same doc with every model3d scene pre-rendered. */
export async function prerenderModel3d(doc, { workDir, jobId, signal, onProgress } = {}) {
  const scenes = doc.scenes.filter((s) => s.type === 'model3d');
  if (!scenes.length) return doc;
  const glbFiles = new Map();
  for (const sc of scenes) {
    const p = localPath(sc.asset);
    if (!p) throw new Error(`3D model फ़ाइल नहीं मिली: ${sc.asset} (model3d asset missing)`);
    glbFiles.set(`${sc.id}.glb`, p);
  }
  const srv = await serve(glbFiles);
  const base = `http://127.0.0.1:${srv.address().port}`;
  const { w, h, fps } = doc.video;
  const color = doc.video?.brand?.colors?.primary || '#00E5FF';
  const total = scenes.reduce((a, s) => a + Math.round(s.duration * fps), 0) || 1;
  let doneFrames = 0;
  const pp = await puppeteer();
  const browser = await pp.launch({
    headless: true, ...(CHROME ? { executablePath: CHROME } : {}),
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--enable-webgl'],
  });
  const clips = new Map();
  try {
    for (const sc of scenes) {
      if (signal?.aborted) throw new Error('cancelled');
      const page = await browser.newPage();
      page.on('pageerror', (e) => console.error(`[model3d ${sc.id}]`, e?.message || e));
      await page.setViewport({ width: Math.min(w, 1920), height: Math.min(h, 1920), deviceScaleFactor: 1 });
      await page.goto(`${base}/index.html`, { waitUntil: 'load' });
      await page.waitForFunction('window.M3D_READY === true', { timeout: 60000 });
      await page.evaluate((cfg) => window.M3D.load(cfg), { glbUrl: `${base}/glb/${sc.id}.glb`, w, h, scene: sc, color });
      const clip = path.join(workDir, `${jobId}.m3d.${sc.id}.mp4`);
      const enc = encoder(clip, fps, signal);
      const n = Math.max(1, Math.round(sc.duration * fps));
      for (let i = 0; i < n; i++) {
        if (signal?.aborted) throw new Error('cancelled');
        const url = await page.evaluate((t) => window.M3D.frame(t), i / fps);
        await enc.write(Buffer.from(url.slice(url.indexOf(',') + 1), 'base64'));
        doneFrames++;
        if (i % 15 === 0) onProgress?.(doneFrames / total, `3D shot ${sc.id}: ${i}/${n}`);
      }
      await enc.end();
      await page.close();
      clips.set(sc.id, clip);
    }
  } finally {
    await browser.close().catch(() => {});
    srv.close();
  }
  return { ...doc, scenes: doc.scenes.map((s) => (s.type === 'model3d' && clips.has(s.id) ? swap(s, clips.get(s.id)) : s)) };
}
