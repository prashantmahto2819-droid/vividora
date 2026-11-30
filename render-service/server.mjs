// Vividora render sidecar — scene JSON v1 → mp4.
//
//   POST   /render          {engine: "revideo"|"remotion", scene: <normalized scene JSON>}  → 202 {id, status}
//   GET    /jobs/:id        → {id, engine, status, progress, message, output, error, …}
//   GET    /jobs/:id/file   → the finished mp4
//   DELETE /jobs/:id        → cancel
//   GET    /health          → {ok, engines: {revideo, remotion}}
//   GET    /files?k=&p=     → asset for the headless browser (ASSET_ROOTS only, per-process key)
//   GET    /fonts/<file>    → bundled fonts
//
// Auth: when RENDER_SERVICE_TOKEN is set, every route except /health, /files and /fonts needs
// "Authorization: Bearer <token>". Remotion additionally needs REMOTION_ENABLED=1 here (licence — see
// docs/render-engines.md); the owner-only check happens in the Python server before a job is sent.
import { createServer } from 'node:http';
import { createReadStream, existsSync, statSync } from 'node:fs';
import path from 'node:path';
import { FILE_KEY, FONTS_DIR, localPath } from './lib/assets.mjs';
import { engineStatus, remotionSwitch } from './lib/engines.mjs';
import { cancel, getJob, init, publicJob, submit } from './lib/jobs.mjs';

const PORT = Number(process.env.PORT || 4100);
const HOST = process.env.HOST || '0.0.0.0';
const TOKEN = process.env.RENDER_SERVICE_TOKEN || '';
const SELF = process.env.SELF_URL || `http://127.0.0.1:${PORT}`;   // how the headless browser reaches us
const MAX_BODY = 4 * 1024 * 1024;
const MIME = { '.mp4': 'video/mp4', '.ttf': 'font/ttf', '.otf': 'font/otf', '.png': 'image/png', '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.gif': 'image/gif', '.svg': 'image/svg+xml', '.mov': 'video/quicktime',
  '.webm': 'video/webm', '.mp3': 'audio/mpeg', '.wav': 'audio/wav', '.m4a': 'audio/mp4' };

function send(res, status, data) {
  const body = JSON.stringify(data);
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Content-Length': Buffer.byteLength(body) });
  res.end(body);
}

// files are served with Range support: Chrome seeks inside videos
function sendFile(req, res, file) {
  const size = statSync(file).size;
  const type = MIME[path.extname(file).toLowerCase()] || 'application/octet-stream';
  const range = /^bytes=(\d*)-(\d*)$/.exec(req.headers.range || '');
  const head = { 'Content-Type': type, 'Accept-Ranges': 'bytes', 'Access-Control-Allow-Origin': '*' };
  if (range) {
    const start = range[1] ? Number(range[1]) : Math.max(0, size - Number(range[2]));
    const end = range[1] && range[2] ? Math.min(size - 1, Number(range[2])) : size - 1;
    if (start > end || start >= size) {
      res.writeHead(416, { 'Content-Range': `bytes */${size}` });
      return res.end();
    }
    res.writeHead(206, { ...head, 'Content-Range': `bytes ${start}-${end}/${size}`, 'Content-Length': end - start + 1 });
    return createReadStream(file, { start, end }).pipe(res);
  }
  res.writeHead(200, { ...head, 'Content-Length': size });
  return createReadStream(file).pipe(res);
}

function readJson(req) {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    req.on('data', (c) => {
      size += c.length;
      if (size > MAX_BODY) {
        reject(Object.assign(new Error('body बहुत बड़ा है (body too large)'), { status: 413 }));
        req.destroy();
      } else chunks.push(c);
    });
    req.on('end', () => {
      try {
        resolve(JSON.parse(Buffer.concat(chunks).toString('utf8') || '{}'));
      } catch {
        reject(Object.assign(new Error('invalid JSON'), { status: 400 }));
      }
    });
    req.on('error', reject);
  });
}

function authed(req) {
  if (!TOKEN) return true;
  return (req.headers.authorization || '') === `Bearer ${TOKEN}`;
}

function checkScene(scene) {
  if (!scene || typeof scene !== 'object') return 'scene (object) ज़रूरी है (scene is required)';
  if (scene.version !== 1) return 'scene.version 1 चाहिए (unsupported scene version)';
  const v = scene.video || {};
  if (!v.w || !v.h || !v.fps || !v.duration) return 'scene normalized नहीं है — पहले Python scenejson.normalize() चलाएँ (scene must be normalized)';
  if (!Array.isArray(scene.scenes) || !scene.scenes.length) return 'scenes खाली हैं (no scenes)';
  return null;
}

async function handle(req, res) {
  const url = new URL(req.url, 'http://x');
  const parts = url.pathname.split('/').filter(Boolean);

  if (req.method === 'GET' && url.pathname === '/health') {
    return send(res, 200, { ok: true, engines: await engineStatus(), remotion_switch: remotionSwitch() });
  }
  if (req.method === 'GET' && url.pathname === '/files') {
    const p = localPath(url.searchParams.get('p') || '');
    if (url.searchParams.get('k') !== FILE_KEY || !p) return send(res, 404, { error: 'not found' });
    return sendFile(req, res, p);
  }
  if (req.method === 'GET' && parts[0] === 'fonts' && parts.length === 2) {
    const f = path.join(FONTS_DIR, path.basename(parts[1]));
    if (!/\.(ttf|otf)$/i.test(f) || !existsSync(f)) return send(res, 404, { error: 'font not found' });
    return sendFile(req, res, f);
  }
  if (!authed(req)) return send(res, 401, { error: 'token गलत है (bad token)' });

  if (req.method === 'POST' && url.pathname === '/render') {
    const body = await readJson(req);
    const engine = String(body.engine || 'revideo').toLowerCase();
    if (!['revideo', 'remotion'].includes(engine)) return send(res, 400, { error: `unknown engine '${engine}' (revideo | remotion)` });
    if (engine === 'remotion' && !remotionSwitch()) {
      return send(res, 403, { error: 'Remotion बंद है (REMOTION_ENABLED=1 नहीं) — licence की वजह से; Revideo इस्तेमाल करें (Remotion is switched off)' });
    }
    const bad = checkScene(body.scene);
    if (bad) return send(res, 422, { error: bad });
    const job = submit(engine, body.scene, SELF);
    return send(res, 202, { id: job.id, status: job.status });
  }
  if (parts[0] === 'jobs' && parts[1]) {
    const job = getJob(parts[1]);
    if (!job) return send(res, 404, { error: 'job नहीं मिली (job not found)' });
    if (req.method === 'GET' && parts.length === 2) return send(res, 200, publicJob(job));
    if (req.method === 'GET' && parts[2] === 'file' && parts.length === 3) {
      if (job.status !== 'done' || !job.output || !existsSync(job.output)) return send(res, 409, { error: 'video अभी तैयार नहीं (not ready)' });
      return sendFile(req, res, job.output);
    }
    if (req.method === 'DELETE' && parts.length === 2) return send(res, 200, publicJob(cancel(job.id)));
  }
  return send(res, 404, { error: 'not found' });
}

init();
createServer((req, res) => {
  handle(req, res).catch((e) => {
    if (!res.headersSent) send(res, e.status || 500, { error: String(e.message || e) });
  });
}).listen(PORT, HOST, () => {
  console.log(`vividora render-service on ${HOST}:${PORT} (remotion switch: ${remotionSwitch() ? 'on' : 'off'})`);
});
