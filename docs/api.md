# Vividora API — दूसरे software से जोड़ना

n8n, Zapier, Make, अपनी app या script से Vividora के 3 काम चलाइए: **Image → 3D (.glb)**, **Text → Voice**, **3D character talking video**.

- Dashboard → **API & Integrations** (`#/api`) में key बनाइए (`vk_…`). Key सिर्फ़ एक बार दिखती है।
- Live docs: `https://<आपका-domain>/api/v1/docs` · OpenAPI: `/api/v1/openapi.json` (Postman / n8n / Swagger में import)
- Auth: `Authorization: Bearer vk_…` **या** header `X-API-Key: vk_…`
- Limit: 120 requests/min per key. एक समय में 1 image→3D और 1 voice job (CPU server).

## Keys
| | |
|---|---|
| Role `editor` | बना सकती है (voice, 3D, video) + देख/download |
| Role `viewer` | सिर्फ़ देख/download |
| Key बनाना/हटाना | सिर्फ़ dashboard login से (key से नहीं) |
| Key leak | Dashboard → API & Integrations → 🗑 हटाएँ (तुरंत बंद) |

## Endpoints (`/api/v1`)
| Method | Path | काम |
|---|---|---|
| GET | `/me` | key जाँचें (user, role, workspace) |
| GET | `/voices` | इस्तेमाल हो सकने वाली voices |
| POST | `/text-to-speech` | JSON `{text, voice?, lang?, speed?, name?, callback_url?}` → `202 {job_id}` |
| POST | `/image-to-3d` | multipart `file`, `name?`, `callback_url?` → `202 {job_id}` (1–3 मिनट) |
| GET / POST | `/models3d` | 3D models की list / तैयार `.glb` upload (multipart `file`, `name`) |
| POST | `/character-video` | JSON `{glb \| profile, lines:[{text,voice?}], animation?, camera?, seconds?, width?, height?, scene?, lighting?}` → `202 {job_id}` |
| POST | `/auto-sfx` | JSON `{project_id \| (effects + duration), cut_times?, density?: low/normal/high, level?: 0.3–1.5}` → `200 {sfx:[…], added}` — timeline (title / B-roll / sticker / cut) देखकर whoosh, pop, tick अपने-आप; सेव नहीं करता, editor `effects.sfx` में डालना आपके हाथ में |
| POST | `/documentary/plan` | `{topic, minutes?, language?}` या `{script}` → `{title, scenes[]}` (topic के लिए GEMINI/ANTHROPIC key) — देखें [documentary.md](documentary.md) |
| POST | `/documentary/build` | `{scenes[], title?, voice?, lang?, orientation?, music_id?, stock?, callback_url?}` → `202 {job_id}` — narrated MP4 Library में |
| GET | `/jobs/{job_id}` | `status`: `queued/running/done/failed` (+ `file` जब done) |
| GET | `/files/{file_id}` | नतीजा download (key चाहिए, link expire नहीं होता) |

## Flow (हर लंबे काम में एक जैसा)
1. POST → `{ "job_id": "…" }`
2. हर 3–5 सेकंड `GET /jobs/{job_id}` → `done` होने पर `file.download` (जैसे `/api/v1/files/abc…`)
3. `GET /files/{id}` से फ़ाइल लें (`.wav`, `.glb`, `.webm`)

`callback_url` (text-to-speech और image-to-3d) देने पर काम खत्म होते ही Vividora आपके URL पर POST करता है:
`{"event":"job.finished","job_id","kind","status","item_id","error"}`. असली details के लिए `GET /jobs/{id}` करें (इसी से पता चलता है call असली थी)। Private/local address (127.x, 192.168.x, 10.x…) मना है।

## Examples
### curl
```bash
KEY=vk_xxx; BASE=https://studio.vividbrandify.com
curl -X POST $BASE/api/v1/text-to-speech -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
     -d '{"text":"नमस्ते दोस्तों","lang":"hi"}'
curl $BASE/api/v1/jobs/JOB_ID -H "Authorization: Bearer $KEY"
curl -o voice.wav $BASE/api/v1/files/FILE_ID -H "Authorization: Bearer $KEY"
curl -X POST $BASE/api/v1/image-to-3d -H "Authorization: Bearer $KEY" -F file=@object.png -F name=chair
```

### Python
```python
import time, requests
BASE, H = "https://studio.vividbrandify.com/api/v1", {"Authorization": "Bearer vk_xxx"}
job = requests.post(f"{BASE}/text-to-speech", headers=H, json={"text": "Hello", "lang": "en"}).json()["job_id"]
while (j := requests.get(f"{BASE}/jobs/{job}", headers=H).json())["status"] == "running":
    time.sleep(4)
open("voice.wav", "wb").write(requests.get(f"{BASE}/files/{j['file']['id']}", headers=H).content)
```

### JavaScript (Node 18+)
```js
const BASE = "https://studio.vividbrandify.com/api/v1", H = { Authorization: "Bearer vk_xxx" };
const { job_id } = await (await fetch(`${BASE}/text-to-speech`, { method: "POST", headers: { ...H, "Content-Type": "application/json" }, body: JSON.stringify({ text: "Hello", lang: "en" }) })).json();
let j; do { await new Promise(r => setTimeout(r, 4000)); j = await (await fetch(`${BASE}/jobs/${job_id}`, { headers: H })).json(); } while (j.status === "running");
```

### n8n
1. **HTTP Request** node → Method `POST`, URL `…/api/v1/text-to-speech`, Authentication: *Generic → Header Auth* (Name `Authorization`, Value `Bearer vk_xxx`), Body JSON.
2. **Wait** node 10 s → **HTTP Request** `GET …/api/v1/jobs/{{$json.job_id}}` → **IF** `status = done` (नहीं तो Wait पर वापस)।
3. **HTTP Request** `GET …/api/v1/files/{{$json.file.id}}` → *Response Format: File*.
(या `callback_url` में n8n का **Webhook** node URL दें — पर वह public होना चाहिए।)

### Zapier / Make
*Webhooks by Zapier → Custom Request* (Zapier) / *HTTP → Make a request* (Make): वही URL, header `Authorization: Bearer vk_xxx`, JSON body।

## Errors
`401` key गलत/हटाई गई · `403` role कम · `422` input गलत · `429` एक काम पहले से चल रहा / बहुत requests · `503` TripoSR/VoiceStudio service बंद।

## Cloudflare Access लगा हो तो
अगर `studio…` पर Cloudflare Access (login wall) है, तो बाहर के software की request वहीं रुक जाएगी। Zero Trust → Access → Applications में एक **Bypass** policy जोड़ें (Everyone, path `/api/v1/*`) — वहाँ सुरक्षा Vividora की अपनी API key से होती है। (Docs page `/api/v1/docs` भी इसी path में है, चाहें तो उसे बंद रखें।)

## सुरक्षा
- Key सिर्फ़ SHA-256 hash के रूप में सेव होती है; दोबारा नहीं देखी जा सकती — खो जाए तो नई बनाएँ।
- हर key अपने workspace तक सीमित; दूसरी workspace का data नहीं दिखता।
- Key को code repo, screenshot या chat में न डालें।

## Sound effects (Auto SFX)
* Editor → inspector → **🔊 Auto SFX** (कम / सामान्य / ज़्यादा) — B-roll पर whoosh (तस्वीर से थोड़ा *पहले*), title/sticker पर pop (ठीक उसी frame), ज़्यादा density पर jump-cut पर हल्की tick। हर आवाज़ narration के नीचे अपने-आप दबती है (`duck`), अपने हाथ से रखी आवाज़ें नहीं छूती — दोबारा दबाने पर सिर्फ़ `asfx_` वाली बदलती हैं।
* Starter pack में अब 29 SFX हैं (`server/tools/make_sfx.py` से numpy में बने, CC0)। नए जोड़ने: Settings → Library → Starter pack फिर से।
* **Earshot / अपनी WAV files:** `MEDIA_ROOT/incoming/sfx/<tag>/file.wav` में डालें, फिर `POST /api/library/import-sfx-dir` (admin)। folder का नाम tag बन जाता है।
* **Openverse SFX:** Library → वेब खोज → "Sound effects — Openverse"। सिर्फ़ commercial-safe CC (CC0 / PDM / BY / BY-SA) दिखते हैं; credit/licence हर item में सेव रहता है (BY/BY-SA में video description में credit देना होगा)।

## Keys of outside services — from the dashboard

`API & Keys → Services की keys जोड़ें` (`#/api`) sets the keys Vividora itself uses, without touching `.env` or
restarting: `PUBLIC_URL`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `IOCP_URL` / `IOCP_API_KEY` / `IOCP_MODEL`, `LLM_ORDER`,
`LLM_IOCP` / `LLM_GEMINI` / `LLM_CLAUDE` / `LLM_OLLAMA`, `GEMINI_BILLING`, `CLOUDFLARE_ACCOUNT_ID` / `CLOUDFLARE_API_TOKEN`,
`FAL_KEY`, `ELEVENLABS_API_KEY`, `PIXABAY_API_KEY`, `JAMENDO_CLIENT_ID`, `FREESOUND_API_KEY`, `TENOR_API_KEY`,
`YT_API_KEY`, `YT_CLIENT_ID` / `YT_CLIENT_SECRET`, `META_APP_ID` / `META_APP_SECRET`, `TIKTOK_CLIENT_KEY` /
`TIKTOK_CLIENT_SECRET`.

* Stored encrypted (Fernet from `SECRET_KEY`) in the `provider_keys` table; the API only ever returns “set / not set”
  and the last four characters. **Changing `SECRET_KEY` makes saved keys unreadable — enter them again.**
* A dashboard value wins over `.env`; “हटाएँ” brings the `.env` value back. Everything else in `.env` works as before.
* Only the admin of the server's first (operator) workspace, with a dashboard login, can change them
  (`GET /api/providers`, `PUT|DELETE /api/providers/{ENV}`); an API key (`vk_…`) never can.
* Workers receive the keys they use themselves (Gemini / Anthropic / Cloudflare / fal / ElevenLabs) with every job they
  claim, so the worker container needs no restart either.

The other half of the page, `Vividora की API दें`, creates `vk_…` keys for your own software (described above).

## AI providers — the fallback chain (`engine/llm.py`)

Every AI text call (`ask_json`) tries the configured providers in order; the first good JSON answer wins.

| provider | configured by | counted as |
|---|---|---|
| `iocp` — your own AI studio, OpenAI-compatible `POST {IOCP_URL}/v1/chat/completions` (`Authorization: Bearer {IOCP_API_KEY}`, model `IOCP_MODEL`, default `auto`, `response_format: json_object`) | `IOCP_URL` (+ `IOCP_API_KEY`) | free |
| `gemini` | `GEMINI_API_KEY` | free; paid when `GEMINI_BILLING=on` |
| `claude` | `ANTHROPIC_API_KEY` | paid |
| `ollama` | `OLLAMA_URL` (`.env`) | free |

* Default order `iocp,gemini,claude,ollama` (only configured ones). `LLM_ORDER="gemini,iocp"` sets the order — names not
  listed are not used. `LLM_<NAME>=off` (dashboard switch) leaves one out. `LLM_PROVIDER=<name>` in `.env` still forces a
  single provider (wins over order and switches) — backward compatible.
* Answer not JSON → asked once more on the same provider, then the next. HTTP error / 429 / timeout / connection error →
  next provider at once. All fail → `None` (callers use their non-AI fallback) and `LAST_ERROR` lists the reasons.
* Paid providers check the month's spending limit first (`SPEND_CAP_USD`, services `llm_claude` / `llm_gemini`,
  per-call estimate `PRICE_LLM_CLAUDE_CALL` = 0.005, `PRICE_LLM_GEMINI_CALL` = 0.001); over the limit they are skipped.
* Pictures (`ask_json_images`) use the first of `gemini` / `claude` in the chain.
* ⚠️ Gemini free tier: Google may use what is sent to improve its products — do not send private client data; switch
  Gemini off (`LLM_GEMINI=off`) for such work.

| Method | Path | |
|---|---|---|
| GET | `/providers/llm` | `{provider, chain, order, forced, providers: [{name, configured, enabled, paid, switch, in_chain, model}], last_provider, by_provider: {name: {ok, fail, last_error, …}}, errors[], calls, saved}` — counts / errors only for the server's owner |
| POST | `/providers/llm/{name}` | `{on: true\|false}` → sets `LLM_<NAME>` (owner only); same as `PUT /providers/LLM_<NAME>` `{value: "on"\|"off"}` |

## Where the transcript is made, and the spending guard

`TRANSCRIBE_ENGINE` (dashboard: API & Keys → “कहाँ चलाएँ · खर्च”) — `local` (this server's faster-whisper), `fal`
(fal.ai Whisper), `runpod` (a RunPod **serverless** endpoint running the stock Faster Whisper worker), `auto` (recordings
longer than `TRANSCRIBE_AUTO_MIN` minutes go to the cloud). `engine/cloudasr.py` cuts the audio into ~7-minute MP3s, sends
them inline, joins the word times on one clock; the result has the local transcriber's shape, so vocabulary fixes, AI
polish, auto-cut and captions work unchanged. A missing key, or a cloud failure, falls back to this server when it can
transcribe itself (`TRANSCRIBE_LOCAL=1`). The CPU worker takes `transcribe` jobs itself whenever a cloud engine is on.

`engine/meter.py` counts every paid call (`fal_whisper`, `runpod_whisper`, `ai_video`, `ai_image`, `elevenlabs`) with an
estimated unit price; `spend.py` keeps the log (`spend_log`) and the month's total. `SPEND_CAP_USD` stops paid calls
when the month's estimate reaches it (`meter.SpendCap`). Workers get the remaining budget with each claimed job and
report what they spend (`POST /api/worker/spend`). `GET /api/spend` → totals (the log only for the operator admin).
Nothing is kept running anywhere: fal.ai bills per call, RunPod serverless per second of a job.

### Speaker switch (podcast camera)

`POST /api/projects/{id}/speakers/plan` `{style?: "mix"|"close"|"wide_long", zoom?: 0.6–1.6, min_turn?: 1–6, cam?: <library video id>, cam_offset?: seconds}`
→ `202 {job}`; `GET /api/visuals/jobs/{job}` → `{status, message, result: {shots, people, faces, turns, cam, main_close}}`.
Nothing is written to the project: the editor stores the plan in `effects.speaker` and places the clips (docs/editor-schema.md).

### fal.ai voices

With `FAL_KEY` set (API & Keys) the voice list gains `fal_cb_hindi`, `fal_cb_hindi_drama`, `fal_cb_english` (Chatterbox multilingual,
300 characters per request, $0.025 / 1000 characters) and `fal_kokoro_beta|psi|omega` (Kokoro Hindi, $0.02 / 1000 characters).
`engine/tts.py FalBackend` sends each line through fal's queue (`engine/cloudasr.fal_run`); every request is checked against the
monthly spending limit and recorded as `fal_tts` (price override: `PRICE_FAL_TTS_1K`). A CPU worker takes `dub` jobs as soon as a
cloud voice key (fal.ai / ElevenLabs) is present.

### AI music

`GET /api/music/moods` → `{ready, usd_per_min, moods: [{id, label}]}`.
`POST /api/music/generate` `{mood?, text?, seconds?: 10–180, name?, project_id?}` → `202 {job, usd}`; `GET /api/visuals/jobs/{job}` →
`item` = the new Library music (`source: "ai"`, `meta.ai_prompt`). `engine/aimusic.py`: fal.ai `cassetteai/music-generator`
(`FAL_MUSIC_MODEL` to change), instrumental only, recorded as `ai_music` ($0.02 / minute, `PRICE_AI_MUSIC_MIN`), stopped by the spending limit.

Voice `fal_cb_myvoice` (beta): the creator's own voice. The newest Library sound whose name or tag contains `myvoice`
(`api/library.my_voice_sample`) is cut to 20 s, sent to Chatterbox as the reference (`voice` = data URI, `custom_audio_language`).
Without a sample the request is refused with the upload hint — it never falls back to another voice.

### Transcript from a subtitle file

`POST /api/projects/{id}/transcript/import` `{text: "<SRT or WebVTT>", language?}` → `{segments, words, when: "now" | "after_prepare"}`.
`engine/srtimport.py` turns every cue into a segment (word times share the cue by word length). Before the video is prepared the
words wait in `meta.transcript_preset` and no transcribe job is made; afterwards they replace the transcript at once (a running
transcribe job is cancelled; cuts and effects are untouched).

### RunPod public endpoints

`engine/runpod.py` (`RUNPOD_API_KEY`; `POST {base}/{model}/run`, `GET …/status/{id}`; `RUNPOD_API_BASE` to point elsewhere).
* Voices (`tts.RunpodBackend`): `rp_mm_wise|deep|calm|happy` → `minimax-speech-02-hd` `{prompt, voice_id, speed, emotion}`
  ($0.05 / 1000 characters), `rp_cb_lucy|ethan` → `chatterbox-turbo` `{prompt, voice, format}` ($0.001 / audio second).
* AI video: `AI_VIDEO_PROVIDER=auto|fal|runpod`; RunPod uses `p-video` `{prompt, duration, resolution, fps, aspect_ratio}`
  (text → video in the AI picture's shape, $0.02 / second at 720p; `RUNPOD_VIDEO_DRAFT=1` = 75 % cheaper previews).
* Every request passes the spending limit; the answer's own `output.cost` is what gets recorded (`runpod_tts`, `runpod_tts_sec`, `runpod_video`).
* Transcript on RunPod stays the creator's own "Faster Whisper" serverless endpoint (`RUNPOD_WHISPER_ENDPOINT`) — RunPod has no public Whisper endpoint.

### Smarter silence and word times (both off by default)

* `SILENCE_ENGINE=silero` (API & Keys): auto-cut silences come from Silero VAD (`engine/vad.py`, the model inside faster-whisper)
  instead of ffmpeg's loudness rule; `edl.stats.silence_engine` says which one was used. No voice heard / model missing → loudness rule.
* `WORD_ALIGN=whisperx` + image built with `WITH_WHISPERX=1`: `engine/align.py` refines word times after a transcript (docs/whisperx.md).
* `GET /api/library?q=` also searches what the AI saw inside a clip (`meta.ai_seen`).

### Library folders and teams

`library.scope`: `ws` (shared with the workspace) · `user:<id>` (personal — not even an admin sees it) · `team:<id>`.
`GET /api/library` returns what the caller may see (`?scope=ws|me|team:<id>` narrows); `PUT /api/library?...&scope=` chooses the folder
(403 for a folder that is not theirs); `PATCH /api/library/{id} {scope}` moves an item (who added it, or an admin).
`GET /api/teams` → `{teams, scopes, can_manage, users}` · `POST /api/teams {name, leader_id?, members}` (admin) ·
`PATCH /api/teams/{id}` (admin; the leader may change members) · `DELETE /api/teams/{id}` (admin; its items become shared).
Items referenced by a project keep working for everyone who opens that project — folders decide what is *listed*.
