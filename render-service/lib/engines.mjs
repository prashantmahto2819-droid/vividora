// Engine runners. Each one renders the prepared scene (assets already URLs) to a silent-or-clip-audio mp4;
// lib/audio.mjs then adds voice-over + music. Heavy packages are imported only when a job needs them, so the
// HTTP server starts (and /health answers) even when an optional engine is not installed.
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { runFfmpeg } from './audio.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');
const CHROME = process.env.CHROME_PATH || process.env.PUPPETEER_EXECUTABLE_PATH || undefined;

export const remotionSwitch = () => ['1', 'true', 'yes', 'on'].includes(String(process.env.REMOTION_ENABLED || '').toLowerCase());
export const dryRun = () => ['1', 'true', 'yes'].includes(String(process.env.RENDER_DRY_RUN || '').toLowerCase());

async function canImport(name) {
  try {
    await import(name);
    return true;
  } catch {
    return false;
  }
}

export async function engineStatus() {
  if (dryRun()) return { revideo: true, remotion: remotionSwitch(), dry_run: true };
  return {
    revideo: await canImport('@revideo/renderer'),
    remotion: remotionSwitch() && (await canImport('@remotion/renderer')),
  };
}

// ---- dry run: a plain colour clip of the right size/length (tests, CI, a box without Chrome)
async function renderDry(doc, outFile, { onProgress, signal }) {
  const v = doc.video;
  await runFfmpeg(['-f', 'lavfi', '-i', `color=c=0x${(v.bg || '#000000').slice(1)}:s=${v.w}x${v.h}:r=${v.fps}:d=${v.duration}`,
    '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-t', String(v.duration), outFile],
  { onProgress, duration: v.duration, signal });
  return outFile;
}

// ---- Revideo (MIT) — https://docs.re.video/api/renderer/renderVideo
let revideoSlot = 0;
async function renderRevideo(doc, outFile, { onProgress, jobId }) {
  const { renderVideo } = await import('@revideo/renderer');
  const slot = revideoSlot++ % 8;
  const file = await renderVideo({
    projectFile: path.join(ROOT, 'revideo', 'src', 'project.ts'),
    variables: { scene: doc },
    settings: {
      outFile: `${jobId}.engine.mp4`,
      outDir: path.dirname(outFile),
      dimensions: [doc.video.w, doc.video.h],
      workers: Number(process.env.REVIDEO_WORKERS || 1),
      logProgress: false,
      viteBasePort: Number(process.env.REVIDEO_VITE_PORT || 9000) + slot * 10,
      progressCallback: (_worker, p) => onProgress?.(p),
      ffmpeg: { ffmpegPath: process.env.FFMPEG_PATH || 'ffmpeg', ffmpegLogLevel: 'error' },
      puppeteer: {
        args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'],
        ...(CHROME ? { executablePath: CHROME } : {}),
      },
    },
  });
  return file || outFile;
}

// ---- Remotion (Remotion License — owner only, see docs/render-engines.md)
let remotionBundle = null;
async function renderRemotion(doc, outFile, { onProgress, signal }) {
  if (!remotionSwitch()) {
    throw Object.assign(new Error('Remotion बंद है (REMOTION_ENABLED=1 नहीं) — Remotion is switched off'), { status: 403 });
  }
  const { bundle } = await import('@remotion/bundler');
  const { renderMedia, selectComposition, makeCancelSignal } = await import('@remotion/renderer');
  if (!remotionBundle) {
    remotionBundle = bundle({ entryPoint: path.join(ROOT, 'remotion', 'index.ts') });
  }
  const serveUrl = await remotionBundle;
  const inputProps = { scene: doc };
  const browser = CHROME ? { browserExecutable: CHROME } : {};
  const composition = await selectComposition({ serveUrl, id: 'VividoraScene', inputProps, ...browser });
  const { cancelSignal, cancel } = makeCancelSignal();
  signal?.addEventListener('abort', () => cancel(), { once: true });
  const hasClipAudio = (doc.scenes || []).some((s) => s.type === 'video_clip' && s.mute === false);
  await renderMedia({
    composition,
    serveUrl,
    codec: 'h264',
    outputLocation: outFile,
    inputProps,
    muted: !hasClipAudio,
    cancelSignal,
    concurrency: Number(process.env.REMOTION_CONCURRENCY || 2),
    chromiumOptions: { gl: 'swangle' },
    onProgress: ({ progress }) => onProgress?.(progress),
    ...browser,
  });
  return outFile;
}

export async function renderWith(engine, doc, outFile, opts) {
  if (engine === 'remotion' && !remotionSwitch()) {
    throw Object.assign(new Error('Remotion बंद है (REMOTION_ENABLED=1 नहीं) — Remotion is switched off'), { status: 403 });
  }
  if (dryRun()) return renderDry(doc, outFile, opts);
  if (engine === 'revideo') return renderRevideo(doc, outFile, opts);
  if (engine === 'remotion') return renderRemotion(doc, outFile, opts);
  throw Object.assign(new Error(`unknown engine '${engine}' (revideo | remotion)`), { status: 400 });
}
