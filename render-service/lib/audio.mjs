// Final step for every engine: engine video (+ its own clip audio, if any) + voice-over + music with ducking → mp4.
// Same recipe as server/vividora/engine/renderers/ffmpeg_scenes.ducking_filter (keep the two in step).
import { spawn } from 'node:child_process';

const FFMPEG = process.env.FFMPEG_PATH || 'ffmpeg';

export function hasAudioStream(file) {
  return new Promise((resolve) => {
    const p = spawn('ffprobe', ['-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index', '-of', 'csv=p=0', file]);
    let out = '';
    p.stdout.on('data', (d) => { out += d; });
    p.on('close', () => resolve(out.trim().length > 0));
    p.on('error', () => resolve(false));
  });
}

export function runFfmpeg(args, { onProgress, duration, signal } = {}) {
  return new Promise((resolve, reject) => {
    const p = spawn(FFMPEG, ['-hide_banner', '-y', '-nostats', '-progress', 'pipe:1', ...args]);
    let err = '';
    const onAbort = () => p.kill('SIGKILL');
    signal?.addEventListener('abort', onAbort, { once: true });
    p.stdout.on('data', (d) => {
      const m = /out_time_ms=(\d+)/.exec(String(d));
      if (m && onProgress && duration) onProgress(Math.min(1, Number(m[1]) / 1e6 / duration));
    });
    p.stderr.on('data', (d) => { err = (err + d).slice(-4000); });
    p.on('error', reject);
    p.on('close', (code) => {
      signal?.removeEventListener('abort', onAbort);
      if (code === 0) resolve();
      else reject(new Error(`ffmpeg failed (${code}): ${err.split('\n').slice(-8).join('\n')}`));
    });
  });
}

const f3 = (x) => Number(x).toFixed(3);

/** Build the ffmpeg args for the mix. Exported for tests. */
export function mixArgs({ videoIn, videoHasAudio, audio = {}, total, out }) {
  const inputs = ['-i', videoIn];
  const chains = [];
  let n = 1;
  let voice = null;
  let music = null;
  if (audio.voice) { voice = n++; inputs.push('-i', audio.voice); }
  if (audio.music) { music = n++; inputs.push('-stream_loop', '-1', '-i', audio.music); }
  const vv = audio.voice_volume ?? 1;
  const mv = audio.music_volume ?? 0.25;
  const fade = audio.music_fade_out ?? 1.5;
  const fo = fade > 0 ? `,afade=t=out:st=${f3(Math.max(0, total - fade))}:d=${f3(fade)}` : '';
  const ratio = Math.max(2, Math.min(20, audio.duck_db ?? 10)).toFixed(1);
  const fmt = 'aresample=48000,aformat=channel_layouts=stereo';
  const parts = [];
  if (voice !== null) {
    chains.push(`[${voice}:a]${fmt},volume=${f3(vv)},apad[vo]`);
    if (music !== null && audio.duck !== false) {
      chains.push('[vo]asplit=2[vo1][vsc]');
      chains.push(`[${music}:a]${fmt},volume=${f3(mv)}[mu]`);
      chains.push(`[mu][vsc]sidechaincompress=threshold=0.02:ratio=${ratio}:attack=20:release=350${fo}[mud]`);
      parts.push('[vo1]', '[mud]');
    } else {
      parts.push('[vo]');
      if (music !== null) { chains.push(`[${music}:a]${fmt},volume=${f3(mv)}${fo}[mu]`); parts.push('[mu]'); }
    }
  } else if (music !== null) {
    chains.push(`[${music}:a]${fmt},volume=${f3(mv)}${fo}[mu]`);
    parts.push('[mu]');
  }
  if (videoHasAudio) { chains.push(`[0:a]${fmt},apad[clip]`); parts.push('[clip]'); }
  if (!parts.length) chains.push('anullsrc=r=48000:cl=stereo[aout]');
  else if (parts.length === 1) chains.push(`${parts[0]}anull[aout]`);
  else chains.push(`${parts.join('')}amix=inputs=${parts.length}:duration=first:normalize=0[aout]`);
  return [...inputs, '-filter_complex', chains.join(';'), '-map', '0:v', '-map', '[aout]', '-t', f3(total),
    '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-movflags', '+faststart', out];
}

export async function mixAudio({ videoIn, audio, total, out, signal }) {
  const videoHasAudio = await hasAudioStream(videoIn);
  await runFfmpeg(mixArgs({ videoIn, videoHasAudio, audio, total, out }), { signal });
  return out;
}
