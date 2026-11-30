# Render engines — एक Scene JSON, तीन engines

Vividora अब एक ही [Scene JSON](scene-json.md) से video बना सकता है, और “कौन बनाए” बदला जा सकता है:

| engine | कहाँ चलता है | licence | किसके लिए | scene types |
|---|---|---|---|---|
| **Revideo** (default) | `render` sidecar (Node + Chromium) | MIT — सबके लिए मुफ़्त, commercial भी | सब users | सभी 8: kinetic_text, title_card, image_kenburns, video_clip, callout, chart, lower_third, cta |
| **Remotion** | वही `render` sidecar | Remotion License (नीचे पढ़ें) | **सिर्फ़ owner**, और सिर्फ़ जब switch चालू | सभी 8 |
| **FFmpeg** (fallback) | worker / api में ही (FFmpeg + libass) | पहले से server पर | सब users | chart छोड़कर 7 |

- Sidecar बंद हो या पहुँच से बाहर हो, तो जो scenes FFmpeg बना सकता है वे अपने आप FFmpeg से बनते हैं
  (`RENDER_FALLBACK_FFMPEG=1`, default). Chart वाली JSON sidecar के बिना नहीं बनेगी — साफ़ error आएगा.
- सब engines एक जैसा समय और जगह इस्तेमाल करते हैं (`render-service/shared/scene.ts`); voice-over + music + ducking
  हर engine के बाद एक ही FFmpeg recipe से जुड़ते हैं.
- FFmpeg engine में kinetic_text पूरा page एक साथ animate होता है (शब्द-दर-शब्द highlight रंग सिर्फ़ Revideo/Remotion में).

## ⚠️ Remotion licence — ध्यान से

Remotion **मुफ़्त सिर्फ़ अकेले व्यक्ति (या 3 लोगों तक की company) के लिए** है. **4 या ज़्यादा लोगों की company को
Remotion का Company License खरीदना ज़रूरी है — चाहे कितने भी लोग Vividora में Remotion इस्तेमाल करें.** Vividora एक
company/टीम के server पर चलता है, इसलिए:

- Remotion default में **बंद** है (`REMOTION_ENABLED=0`) और image में install भी नहीं होता (`WITH_REMOTION=0`).
- चालू करने पर भी सिर्फ़ **server का owner** (पहले / operator workspace का admin, dashboard login से — API key से नहीं)
  इसे चुन सकता है. बाकी सबको licence वाला error दिखता है और Revideo से बनता है.
- इसे सिर्फ़ owner के **personal channel** के लिए रखें, जब तक Company License न खरीदा हो. Company/clients का काम
  Revideo (MIT) से करें.

Licence पढ़ें: <https://www.remotion.dev/license> · Revideo (MIT): <https://github.com/midrender/revideo>

## Sidecar चालू करें (server पर, step by step)

1. Server पर repo में जाएँ और नया code लें:
   ```bash
   cd /srv/studio/vividora && git pull
   ```
2. (मर्ज़ी से, पर अच्छा) server और sidecar के बीच secret: `nano .env` → जोड़ें
   ```
   RENDER_SERVICE_TOKEN=<openssl rand -hex 24 का output>
   ```
3. Sidecar build करके चलाएँ (पहली बार कई मिनट लगते हैं, image बड़ी है — Chromium + ffmpeg + Node packages):
   ```bash
   docker compose --profile render up -d --build
   ```
   Cloudflare tunnel / quick worker भी चलते हों तो सारे profiles साथ दें:
   `docker compose --profile tunnel --profile render up -d --build`
4. जाँचें:
   ```bash
   docker compose ps render
   docker compose exec render curl -s http://127.0.0.1:4100/health
   # {"ok":true,"engines":{"revideo":true,"remotion":false},...}
   docker compose exec worker python -c "from vividora.engine import renderers; print(renderers.SidecarClient().health())"
   ```
5. Sample reel बनाकर देखें (25 s की Hindi reel, `./sample.mp4` में आएगी):
   ```bash
   docker compose cp render-service/samples/hindi-motivation-reel.json worker:/tmp/sample.json
   docker compose exec worker python -c "from vividora.engine import renderers; import json; print(renderers.render_scene(json.load(open('/tmp/sample.json')), '/tmp/sample.mp4', user=None, on_progress=lambda p,m: print(round(p*100), m)))"
   docker compose cp worker:/tmp/sample.mp4 ./sample.mp4
   ```
6. Logs: `docker compose logs -f render`

Sidecar बंद करना: `docker compose stop render` (Vividora चलता रहता है; simple scenes FFmpeg से बनते हैं).

### Remotion चालू करना (सिर्फ़ owner, licence समझकर)

1. `.env` में: `WITH_REMOTION=1` और `REMOTION_ENABLED=1`
2. `docker compose --profile render up -d --build` (image दोबारा बनेगी)
3. `docker compose up -d api worker` (ताकि उन्हें भी `REMOTION_ENABLED=1` मिले)
4. Owner के login से engine में “remotion” चुनें. बंद करना: `REMOTION_ENABLED=0` करके step 2–3.

## Env vars

| var | कहाँ | default | मतलब |
|---|---|---|---|
| `RENDER_SERVICE_URL` | api, worker | `http://render:4100` (compose) | sidecar का पता; खाली = सिर्फ़ FFmpeg |
| `RENDER_SERVICE_TOKEN` | api, worker, render | खाली | दोनों तरफ़ एक जैसा; भरा हो तो sidecar बिना token के job नहीं लेता |
| `RENDER_ENGINE_DEFAULT` | api, worker | `revideo` | `revideo`, `ffmpeg`, `auto` (`remotion` default सिर्फ़ owner पर लगता है, बाकी को revideo) |
| `RENDER_FALLBACK_FFMPEG` | api, worker | `1` | sidecar न मिले तो FFmpeg से बनाओ |
| `RENDER_TIMEOUT_S` | api, worker, render | `1800` | एक render की ज़्यादा से ज़्यादा अवधि |
| `RENDER_POLL_S` | api, worker | `2` | sidecar से हालत कितनी बार पूछें |
| `REMOTION_ENABLED` | api, worker, render | `0` | `1` = owner Remotion चुन सकता है |
| `WITH_REMOTION` | build arg | `0` | `1` = Remotion packages image में |
| `RENDER_CONCURRENCY` | render | `1` | एक साथ कितने renders (Chrome भारी है; Z440 पर 1–2) |
| `REVIDEO_WORKERS` | render | `1` | एक Revideo render के parallel browsers |
| `RENDER_CPUS` / `RENDER_MEM` | compose | `6` / `8g` | sidecar की सीमा |
| `ASSET_ROOTS` | render | `/media,/data,/raw` | इन्हीं folders की files sidecar पढ़ता है |
| `OUT_DIR` | render | `/media/scene-renders` | बनी videos; 48 घंटे बाद पुरानी jobs हटती हैं (`KEEP_HOURS`) |
| `RENDER_DRY_RUN` | render | `0` | `1` = test mode (रंगीन खाली clip), Chrome के बिना API जाँचने के लिए |

## अंदर कैसे चलता है

```
LLM / editor ─► scene JSON ─► scenejson.prepare() ─► renderers.choose(engine, user)
                                                    │
          revideo / remotion ──HTTP──► render sidecar  POST /render → GET /jobs/:id (poll) → GET /jobs/:id/file
          ffmpeg (fallback)  ──────► engine/renderers/ffmpeg_scenes.py (textfx + libass, उसी worker में)
```

- Python: `server/vividora/engine/scenejson.py`, `server/vividora/engine/renderers/` (`__init__` = registry और नियम,
  `sidecar.py` = HTTP client: progress, cancel, timeout, बीच में sidecar restart हो तो 5 बार तक सहन).
- Node: `render-service/server.mjs` (HTTP + job queue, jobs `OUT_DIR/jobs/*.json` में), `lib/assets.mjs`
  (files को browser के लिए URL बनाना — सिर्फ़ `ASSET_ROOTS`, हर process की अलग secret key), `lib/audio.mjs` (voice + music
  + ducking), `revideo/src/main.tsx`, `remotion/SceneVideo.tsx`.
- Worker के पास `/media` mount नहीं है, इसलिए adapter बनी video `GET /jobs/:id/file` से download करता है; api container
  में file सीधे copy होती है.
- Remotion की रोक दो जगह है: Python (switch + owner) और sidecar (`REMOTION_ENABLED` नहीं तो 403).

## Admin guide entries (to add)

> ✅ जोड़ दी गईं: `server/vividora/adminguide.py` के `SERVER_HELP` में (ये `.env` के switch हैं, API & Keys के नहीं —
> `HELP` में सिर्फ़ API & Keys वाली rows आती हैं) और “कौन सा काम कहाँ चलता है” में “Scene JSON render” वाली line;
> `docs/admin-guide.md` section 3 में दिखती हैं (`python -m vividora.adminguide` से बनती है).

```python
"RENDER_SERVICE_URL": [("भरा हो (default http://render:4100)", "Scene JSON वाली videos (AI reels, kinetic text) render sidecar में Revideo से बनती हैं — सारे 8 scene types, chart भी"),
                       ("खाली हो / sidecar बंद", "chart छोड़कर बाकी scenes FFmpeg से बनते हैं (थोड़े सादे animation); chart वाली video पर साफ़ error")],
"RENDER_SERVICE_TOKEN": [("भरा हो", "sidecar सिर्फ़ उसी token वाले jobs लेता है — api, worker और render तीनों में एक जैसा रखें"),
                         ("खाली हो", "docker network के अंदर कोई भी job भेज सकता है (बाहर port खुला नहीं है, इसलिए आम तौर पर ठीक)")],
"RENDER_ENGINE_DEFAULT": [("revideo", "default — MIT licence, सबके लिए"), ("ffmpeg", "sidecar के बिना हमेशा FFmpeg (तेज़, सादा, chart नहीं)"),
                          ("auto", "sidecar मिले तो Revideo, वरना FFmpeg")],
"RENDER_FALLBACK_FFMPEG": [("1 (default)", "sidecar न मिले तो FFmpeg से बन जाती है, job fail नहीं होता"), ("0", "sidecar न मिले तो job fail — साफ़ पता चलता है कि sidecar बंद है")],
"REMOTION_ENABLED": [("1", "सिर्फ़ server का owner (पहले workspace का admin, dashboard login) Remotion चुन सकता है। Licence: 4+ लोगों की company को Remotion Company License चाहिए — बिना licence सिर्फ़ owner के personal channel के लिए"),
                     ("0 (default)", "Remotion किसी के लिए नहीं; सब Revideo (MIT) से")],
"WITH_REMOTION": [("1", "render image में Remotion install होता है (rebuild: docker compose --profile render up -d --build)"), ("0 (default)", "Remotion install नहीं — image छोटी")],
"RENDER_CONCURRENCY": [("1 (default)", "एक बार में एक render (Chrome भारी है)"), ("2+", "ज़्यादा एक साथ, पर हर एक धीमा और RAM ज़्यादा")],
```

Guide के “कौन सा काम कहाँ चलता है” हिस्से के लिए एक line:

- **Scene JSON render (AI reel / kinetic text)** — `render` sidecar में Revideo (MIT, default); sidecar बंद हो तो worker में
  FFmpeg. Remotion सिर्फ़ owner के लिए, `REMOTION_ENABLED=1` पर. खर्च: कोई API खर्च नहीं, सिर्फ़ server का CPU
  (25 s की 1080×1920 reel ≈ 1–3 मिनट, अंदाज़ा — असली समय server पर नापें).

## Test

```bash
cd server
python3 -m pytest -q tests/test_scenejson.py tests/test_renderers.py
```

`test_renderers.py` में एक fake sidecar (Python http.server) है, और Node मौजूद हो तो असली `render-service/server.mjs`
`RENDER_DRY_RUN=1` में चलाकर पूरा रास्ता (HTTP, job store, files की जाँच, audio mix) जाँचा जाता है. Revideo / Remotion
की असली drawing सिर्फ़ server पर `npm install` के बाद जाँची जा सकती है (ऊपर step 5).
