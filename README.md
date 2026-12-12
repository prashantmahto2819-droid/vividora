# Vividora

AI video studio for creators who record their own videos. Upload a recording;
Vividora cleans the voice, writes a Hindi transcript with word timing, finds
silences / fillers / retakes, burns stylish captions, and renders a version
for YouTube, Shorts, Instagram Reels and Facebook Reels. Nothing is published
without your approval.

Runs on your own machine — no subscriptions. Phase 1 (this repo today):
**M0 Core** (login, users, projects, resumable upload, job queue) and
**M1 Studio** (prepare → transcribe → autocut → captions → render).

```
Windows PC (NVIDIA GPU)            Ubuntu VM (Docker)
┌──────────────────┐   transcribe   ┌───────────┐  ┌────────────┐
│ gpu-worker       │ ◄────────────► │  api      │◄─│  worker    │
│ faster-whisper   │                │  :8000    │  │ ffmpeg     │
└──────────────────┘                └───────────┘  └────────────┘
                                          ▲  dashboard (PWA) · phone / laptop
```

## Modules
- **Editor** — CapCut-style workspace (below)
- **Shorts factory** — `engine/shorts.py`, face-tracking crop `engine/facetrack.py`
- **Publishing** — `publish/` YouTube (OAuth, resumable), Instagram/Facebook (Graph API); `api/publish.py`
- **Plan** — `engine/trends.py` (Google Trends RSS, YouTube top, watched channels), `engine/planner.py` (ideas → scripts), `api/plan.py`
- **Notifications** — `notify.py` WhatsApp via Vivid Relay / any webhook; reply `ok <code>` approves
- **AI** — `engine/llm.py` Gemini or Claude, optional; everything has an offline fallback
- **Channels** — multi-channel workspaces: brand kit, niche, connections, library, analytics per channel (`api/channels.py`)
- **Library** — 248-item licence-safe starter pack (`server/starter/`), free online search/import (Openverse, Pixabay, Jamendo)
- **Body effects** — RVM cutout of moving video (`engine/matting.py`; GPL-3.0 weights downloaded at runtime, never vendored), stroke/glow/afterimage/clones/drop-in/blink/text-behind (`engine/effects.py`); live WebGL preview in the editor (`web/dist/assets/cutout.js`); "सिर्फ़ इंसान" B-roll overlays with a matte cached per library item (`cutout.py`, job `matte_lib`)
- **Recorder** — camera + teleprompter (`web/dist/assets/record.js`)
- **Autopilot** — `engine/autopilot.py`
- **API for other software** — API keys + `/api/v1` (`api/keys_api.py`, `api/v1_api.py`, `apikeys.py`, `webhooks.py`); guide `docs/api.md`, full setup/update `docs/setup.md`
- Claude से जोड़ना (MCP): [docs/mcp.md](docs/mcp.md)
- Auto Documentary: [docs/documentary.md](docs/documentary.md) · Server देखभाल: [docs/ops.md](docs/ops.md)
- 🧊 Blender 3D (सोने/Neon/काँच के 3D title, logo, model — Blender से): [docs/blender.md](docs/blender.md) · 🪄 AI Tools (background हटाओ, मिटाओ, HD, slow-mo, shots, lip-sync, image→3D): [docs/ai-tools.md](docs/ai-tools.md) · Font Studio: [docs/font-studio.md](docs/font-studio.md)
- Setup guides: `docs/first-video.md`, `docs/cloudflare-tunnel.md`, `docs/google-drive.md`; research: `docs/research-editors-2026.md`

## Editor (CapCut-style)

`web/dist/assets/editor.js` — side tools (कट · Caption · Text · Media · Audio · Effects · Overlay), live preview with 9:16/16:9/1:1 frame + safe zone, inspector, multi-track timeline (Video/Caption/Text/B-roll/Audio) with drag/resize, I/O/X manual cuts, keyboard shortcuts, autosave.
Render-time effects live in `server/vividora/engine/effects.py`: auto zoom/punch-in, colour looks + LUT, cut flash, background music with side-chain ducking, B-roll (cover / PiP), logo watermark, title overlays, SFX. Workspace library (`/api/library`) stores music, SFX, B-roll, images, logos, LUTs.

## Layout

| folder | what |
| --- | --- |
| `server/vividora/engine` | the editing engine: `prepare.py` (probe, voice clean, preview), `autocut.py` (EDL), `captions.py` (ASS/SRT, Devanagari), `render.py` (ffmpeg) |
| `server/vividora/api` | HTTP API (Starlette): auth, projects, uploads, worker endpoints |
| `server/vividora/worker` | CPU worker + shared HTTP client + transcriber |
| `server/presets` | platform presets (`platforms/*.json`) and caption styles (`captions/*.json`) — add a file, no code |
| `server/fonts` | Noto Sans Devanagari (OFL) |
| `gpu-worker` | the Windows worker (`install.ps1`, `run.ps1`) |
| `web/dist` | the dashboard — plain HTML/JS, no build step |
| `docker-compose.yml`, `.env.example` | the whole server stack |

## Run on the Ubuntu VM

```bash
git clone https://github.com/prashantmahto2819-droid/vividora /srv/studio/app
cd /srv/studio/app
cp .env.example .env            # set SECRET_KEY, WORKER_TOKEN, ADMIN_* , paths
docker compose up -d --build
```

Open `http://<vm-ip>:8000`, log in with `ADMIN_EMAIL` / `ADMIN_PASSWORD`,
change the password (users page). Then set up `gpu-worker/` on the Windows PC
(see its README). The status page shows both workers.

## Run for development (no Docker)

```bash
cd server
pip install -r requirements.txt
DATA_ROOT=./data MEDIA_ROOT=./media WEB_DIST=../web/dist \
  python -m uvicorn vividora.app:app --reload
# second terminal: CPU worker, with a stub transcriber so no GPU is needed
API_URL=http://127.0.0.1:8000 TRANSCRIBE_LOCAL=1 WHISPER_MODEL=stub python -m vividora.worker.cpu
```

## How a project flows

`uploading → preparing → transcribing → cutting → review_cuts → rendering → review_output → approved`

- **prepare** (CPU): ffprobe, 720p preview, 16 kHz audio for ASR, voice cleanup (DeepFilterNet if `deep-filter` is installed, else ffmpeg filters).
- **transcribe** (GPU): faster-whisper `large-v3`, word timestamps, VAD.
- **autocut** (CPU): pauses longer than `max_pause`, isolated fillers (अं, उम…), repeated sentences (retakes). Every cut is a checkbox in the dashboard.
- **render** (CPU): frame-accurate select filter, crop/blur/pad per preset, libass captions (karaoke / pop / classic / boxed), loudness −14 LUFS, optional 3-second hook card, SRT sidecar for YouTube long.

## Roadmap (from the plan)

M2 effects library · M3 Shorts factory (face tracking) · M4 platform
publishing (YouTube / Instagram / Facebook APIs) · M5 planner & scripts ·
M6 trend radar · M7 analytics + style learning · M8 WhatsApp notifications ·
M9 asset library · M10 montage templates · M11 website.

## Website (`site/`)
Static marketing site (no build): index, features, how-it-works, pricing, about, contact, privacy, terms, refund, cookies.
Deploy free on Cloudflare Pages (upload the `site/` folder) or serve from any static host. Screenshots in `site/assets/img`.
