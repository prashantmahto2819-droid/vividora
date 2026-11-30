// In-memory job queue with a JSON file per job (OUT_DIR/jobs/<id>.json), so GET /jobs/:id survives a restart.
// A job that was queued/running when the process stopped is marked failed on start (the Python side then retries
// or falls back) — never left "running" for ever.
import { randomUUID } from 'node:crypto';
import { mkdirSync, readdirSync, readFileSync, renameSync, rmSync, writeFileSync, existsSync } from 'node:fs';
import path from 'node:path';
import { prepareScene } from './assets.mjs';
import { mixAudio } from './audio.mjs';
import { dryRun, renderWith } from './engines.mjs';
import { hasModel3d, prerenderModel3d } from './model3d.mjs';

export const OUT_DIR = process.env.OUT_DIR || '/media/scene-renders';
const JOB_DIR = path.join(OUT_DIR, 'jobs');
const WORK_DIR = path.join(OUT_DIR, 'work');
const CONCURRENCY = Math.max(1, Number(process.env.RENDER_CONCURRENCY || 1));
const JOB_TIMEOUT_S = Number(process.env.JOB_TIMEOUT_S || 1800);
const KEEP_HOURS = Number(process.env.KEEP_HOURS || 48);

const jobs = new Map();
const queue = [];
let running = 0;

export function publicJob(job) {
  return Object.fromEntries(Object.entries(job).filter(([k]) => !k.startsWith('_')));
}

function save(job) {
  const pub = publicJob(job);
  const tmp = path.join(JOB_DIR, `${job.id}.json.tmp`);
  writeFileSync(tmp, JSON.stringify(pub));
  renameSync(tmp, path.join(JOB_DIR, `${job.id}.json`));
}

export function init() {
  mkdirSync(JOB_DIR, { recursive: true });
  mkdirSync(WORK_DIR, { recursive: true });
  const cutoff = Date.now() - KEEP_HOURS * 3600e3;
  for (const f of readdirSync(JOB_DIR)) {
    if (!f.endsWith('.json')) continue;
    try {
      const job = JSON.parse(readFileSync(path.join(JOB_DIR, f), 'utf8'));
      if (Date.parse(job.created_at) < cutoff) {      // old job: forget it and its file
        rmSync(path.join(JOB_DIR, f), { force: true });
        if (job.output) rmSync(job.output, { force: true });
        continue;
      }
      if (job.status === 'queued' || job.status === 'running') {
        Object.assign(job, { status: 'failed', error: 'render sidecar दोबारा शुरू हुआ — job रुक गया (sidecar restarted)' });
        save(job);
      }
      jobs.set(job.id, job);
    } catch { /* a broken job file is skipped */ }
  }
}

export function getJob(id) {
  return jobs.get(id) || null;
}

export function submit(engine, scene, base) {
  const id = randomUUID();
  const job = {
    id, engine, status: 'queued', progress: 0, message: 'queue में', created_at: new Date().toISOString(),
    started_at: null, finished_at: null, output: null, error: null, duration: scene?.video?.duration ?? null,
  };
  job._scene = scene;
  job._base = base;
  jobs.set(id, job);
  save(job);
  queue.push(job);
  pump();
  return job;
}

export function cancel(id) {
  const job = jobs.get(id);
  if (!job) return null;
  if (job.status === 'queued') {
    const i = queue.indexOf(job);
    if (i >= 0) queue.splice(i, 1);
  }
  if (job.status === 'queued' || job.status === 'running') {
    job._abort?.abort();
    Object.assign(job, { status: 'cancelled', message: 'रद्द किया', finished_at: new Date().toISOString() });
    save(job);
  }
  return job;
}

function pump() {
  while (running < CONCURRENCY && queue.length) {
    const job = queue.shift();
    if (job.status !== 'queued') continue;
    running++;
    runJob(job).finally(() => {
      running--;
      pump();
    });
  }
}

async function runJob(job) {
  const ac = new AbortController();
  job._abort = ac;
  const timer = setTimeout(() => ac.abort(), JOB_TIMEOUT_S * 1000);
  Object.assign(job, { status: 'running', started_at: new Date().toISOString(), message: `${job.engine} तैयार हो रहा है` });
  save(job);
  const engineOut = path.join(WORK_DIR, `${job.id}.engine.mp4`);
  const finalOut = path.join(OUT_DIR, `${job.id}.mp4`);
  let lastSave = 0;
  const progress = (p, msg) => {
    job.progress = Math.max(job.progress, Math.min(0.99, p));
    if (msg) job.message = msg;
    if (Date.now() - lastSave > 1500) { lastSave = Date.now(); save(job); }
  };
  try {
    let scene = job._scene;
    const has3d = hasModel3d(scene) && !dryRun();
    if (has3d) {      // model3d → clips drawn with headless three.js first (lib/model3d.mjs)
      scene = await prerenderModel3d(scene, { workDir: WORK_DIR, jobId: job.id, signal: ac.signal,
        onProgress: (p, msg) => progress(p * 0.4, msg) });
    }
    const prepared = await prepareScene(scene, job._base);
    const produced = await renderWith(job.engine, prepared, engineOut, {
      jobId: job.id, signal: ac.signal,
      onProgress: (p) => progress((has3d ? 0.4 : 0) + p * (has3d ? 0.5 : 0.9), `${job.engine} render`),
    });
    if (ac.signal.aborted) throw new Error(job.status === 'cancelled' ? 'cancelled' : `समय सीमा ${JOB_TIMEOUT_S}s पार (timed out)`);
    progress(0.92, 'आवाज़ और music जोड़ रहा हूँ (mixing audio)');
    await mixAudio({ videoIn: produced, audio: prepared.audio || {}, total: prepared.video.duration, out: finalOut, signal: ac.signal });
    if (job.status === 'cancelled') return;
    Object.assign(job, { status: 'done', progress: 1, message: 'तैयार', output: finalOut, finished_at: new Date().toISOString() });
  } catch (e) {
    if (job.status === 'cancelled') return;
    const msg = ac.signal.aborted ? `समय सीमा ${JOB_TIMEOUT_S}s पार — रोक दिया (timed out)` : String(e?.message || e);
    Object.assign(job, { status: 'failed', error: msg.slice(0, 2000), finished_at: new Date().toISOString() });
    console.error(`[job ${job.id}] ${job.engine} failed:`, e);
  } finally {
    clearTimeout(timer);
    delete job._scene;
    delete job._abort;
    delete job._base;
    if (existsSync(engineOut) && engineOut !== job.output) rmSync(engineOut, { force: true });
    for (const f of existsSync(WORK_DIR) ? readdirSync(WORK_DIR) : []) {
      if (f.startsWith(`${job.id}.m3d.`)) rmSync(path.join(WORK_DIR, f), { force: true });
    }
    save(job);
  }
}
