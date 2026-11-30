"""The admin guide of API & Keys: what every key and switch does, which job runs where, what it costs, how to test it.

One source for three places: the "📖 Guide" tab, the "ℹ️ इससे क्या होगा" note under each row (provkeys.status adds `help`),
and docs/admin-guide.md (written by `python -m vividora.adminguide`; tests/test_adminguide.py keeps the file in step).
Prices are the estimates of engine/meter.py — the real bill is on each service's own site.
"""

from __future__ import annotations

# env → [(state, what happens)] — shown under the row, and in the guide's switch list
HELP: dict[str, list[tuple[str, str]]] = {
    "PUBLIC_URL": [("भरा हो", "share links, webhook और social login के लिंक इसी पते से बनते हैं (जैसे https://studio.vividbrandify.com)"),
                   ("खाली हो", "लिंक में server का अंदरूनी पता आ सकता है — बाहर से नहीं खुलेंगे; Settings में चेतावनी दिखती है")],
    "APP_WINDOWS_URL": [("भरा हो", "Home page (login से पहले) और “सीखें” page पर “Windows app download” बटन दिखता है"), ("खाली हो", "बटन नहीं दिखता; लोग फिर भी browser से “Install app” कर सकते हैं")],
    "APP_ANDROID_URL": [("भरा हो", "“Android APK download” बटन दिखता है"), ("खाली हो", "बटन नहीं दिखता; phone पर “Add to Home screen” से app जैसा चलता है")],
    "GEMINI_API_KEY": [("डाली हो", "AI title / description / hashtags, script, Shorts के title, transcript की spelling सुधार, supporting clips को “खोलकर देखना”, visuals के सुझाव — सब चालू। "
                                  "क्रम में IOCP के बाद (IOCP न हो या fail हो तो Gemini)"),
                       ("न हो", "ये सब सादे नियमों से चलते हैं (कम समझदार) — या chain का अगला AI (Claude / Ollama) जवाब देता है; कोई काम रुकता नहीं"),
                       ("⚠️ free tier", "Google की free key पर भेजा गया text / तस्वीरें Google अपने सुधार के लिए देख / इस्तेमाल कर सकता है — client का निजी data "
                                        "(नाम, phone, अंदरूनी बातें) Gemini free से न भेजें। ऐसे काम के लिए Gemini बंद करें और IOCP / Ollama चलाएँ")],
    "ANTHROPIC_API_KEY": [("डाली हो", "chain में IOCP और Gemini के बाद — वे न हों या fail हों तो वही काम Claude से (paid, खर्च-सीमा लागू)"),
                          ("न हो", "कुछ नहीं बदलता; chain में Claude छूट जाता है")],
    "IOCP_URL": [("भरा हो", "आपका अपना AI studio (IOCP) सबसे पहले पूछा जाता है — मुफ़्त (अपना server), data बाहर नहीं जाता। "
                            "जवाब ठीक न आए / studio बंद हो / “बहुत ज़्यादा requests” (429) आए तो अपने-आप Gemini → Claude → Ollama"),
                 ("खाली हो", "IOCP chain में नहीं — पहले जैसा Gemini से शुरू")],
    "IOCP_API_KEY": [("डाली हो", "हर request के साथ यह key जाती है (studio ने key माँगी हो तो ज़रूरी)"),
                     ("न हो", "बिना key के request जाती है — studio key माँगे तो IOCP fail होगा और अगला AI जवाब देगा")],
    "IOCP_MODEL": [("भरा हो (जैसे llama-3.3-70b)", "studio से यही model माँगा जाता है"),
                   ("खाली", "“auto” — studio खुद सबसे अच्छा / खाली model चुनता है (सलाह यही)")],
    "LLM_ORDER": [("भरा हो (जैसे gemini,iocp)", "AI से इसी क्रम में पूछा जाता है; पहला fail हो तो दूसरा। जो नाम list में नहीं लिखा वह इस्तेमाल ही नहीं होता"),
                  ("खाली", "क्रम: iocp → gemini → claude → ollama (जिनकी key / पता भरा हो सिर्फ़ वे)"),
                  ("ध्यान दें", "server की .env में LLM_PROVIDER=… लिखा हो तो सिर्फ़ वही एक provider चलता है — यह क्रम और नीचे के switch नहीं माने जाते")],
    "LLM_IOCP": [("चालू", "IOCP का पता भरा हो तो chain में (default)"), ("बंद", "पता भरा होने पर भी IOCP से नहीं पूछा जाता — बाकी chain चलती है")],
    "LLM_GEMINI": [("चालू", "Gemini key हो तो chain में (default)"),
                   ("बंद", "key रहते हुए भी Gemini से कुछ नहीं जाता — निजी data वाले काम में यही रखें। clips को “खोलकर देखना” तब Claude से (हो तो), नहीं तो बंद")],
    "LLM_CLAUDE": [("चालू", "Anthropic key हो तो chain में (default) — paid, खर्च-सीमा के अंदर"), ("बंद", "Claude से कभी नहीं पूछा जाता — Claude का कोई खर्च नहीं")],
    "LLM_OLLAMA": [("चालू", "OLLAMA_URL (.env) भरा हो तो chain में आख़िर में (default) — अपने computer पर, मुफ़्त, धीमा"),
                   ("बंद", "Ollama से नहीं पूछा जाता")],
    "GEMINI_BILLING": [("नहीं — free tier", "Gemini मुफ़्त गिना जाता है, खर्च-सीमा लागू नहीं। ⚠️ free tier में Google भेजा गया data देख सकता है — निजी data न भेजें"),
                       ("हाँ — billing चालू", "Gemini paid गिना जाता है: हर call का अंदाज़न खर्च 💰 खर्च में जुड़ता है और खर्च-सीमा पूरी होने पर Gemini छोड़कर अगला (मुफ़्त) AI")],
    "CLOUDFLARE_ACCOUNT_ID": [("token के साथ डाली हो", "AI तस्वीरें Cloudflare Workers AI से (रोज़ की मुफ़्त सीमा के अंदर)"), ("न हो", "AI तस्वीरें मुफ़्त सार्वजनिक service से (धीमी, कभी-कभी fail)")],
    "CLOUDFLARE_API_TOKEN": [("Account ID के साथ डाली हो", "ऊपर जैसा — दोनों साथ चाहिए"), ("न हो", "ऊपर जैसा")],
    "FAL_KEY": [("डाली हो", "चार चीज़ें खुलती हैं: (1) तेज़ cloud transcript — अगर नीचे “Transcript कहाँ बने” fal.ai / Auto पर हो, (2) fal.ai की आवाज़ें voice list में — Chatterbox, Kokoro, “मेरी अपनी आवाज़”, "
                             "(3) AI से background music (Sound tab), (4) AI video clips। हर एक सिर्फ़ इस्तेमाल पर पैसा लेता है"),
                ("न हो", "ये चारों दिखते / चलते नहीं; बाकी सब पहले जैसा")],
    "ELEVENLABS_API_KEY": [("डाली हो", "ElevenLabs की आवाज़ें voice list में (महँगी, ~$0.20 / 1000 अक्षर)"), ("न हो", "वे आवाज़ें list में नहीं दिखतीं")],
    "PIXABAY_API_KEY": [("डाली हो", "“आवाज़ से visuals” और Library में stock video / photo खोज"), ("न हो", "stock खोज बंद; अपनी clips और AI तस्वीरें चलती हैं")],
    "JAMENDO_CLIENT_ID": [("डाली हो", "Library → music में Jamendo के गाने खोजकर जोड़ना"), ("न हो", "वह खोज बंद")],
    "FREESOUND_API_KEY": [("डाली हो", "sound effects की खोज (Freesound)"), ("न हो", "वह खोज बंद; starter sounds रहते हैं")],
    "TENOR_API_KEY": [("डाली हो", "GIF / sticker की खोज"), ("न हो", "वह खोज बंद")],
    "YT_API_KEY": [("डाली हो", "YouTube trends, दूसरे channels के आँकड़े, ideas"), ("न हो", "ये आँकड़े नहीं आते")],
    "YT_CLIENT_ID": [("secret के साथ डाली हो", "YouTube channel जोड़ना और वहाँ upload / schedule (auto-upload आपने बंद रखा है — हर upload आपकी मंज़ूरी से)"), ("न हो", "YouTube जोड़ने का बटन काम नहीं करता")],
    "YT_CLIENT_SECRET": [("client ID के साथ", "ऊपर जैसा — दोनों साथ चाहिए"), ("न हो", "ऊपर जैसा")],
    "META_APP_ID": [("secret के साथ डाली हो", "Instagram / Facebook page जोड़ना और post करना"), ("न हो", "वे जुड़ते नहीं")],
    "META_APP_SECRET": [("app ID के साथ", "ऊपर जैसा"), ("न हो", "ऊपर जैसा")],
    "TIKTOK_CLIENT_KEY": [("secret के साथ डाली हो", "TikTok जोड़ना"), ("न हो", "नहीं जुड़ता")],
    "TIKTOK_CLIENT_SECRET": [("client key के साथ", "ऊपर जैसा"), ("न हो", "ऊपर जैसा")],
    "TRANSCRIBE_ENGINE": [("यह server (Z440)", "transcript यहीं Whisper से — मुफ़्त, पर CPU पर धीमा (लंबी recording में कई मिनट)"),
                          ("fal.ai Whisper", "हर transcript fal.ai पर — तेज़, ~$0.006 / मिनट (अंदाज़ा)। FAL_KEY चाहिए; fal fail हो तो यहीं बनता है"),
                          ("RunPod serverless", "आपके अपने RunPod Whisper endpoint पर। RunPod key + endpoint ID चाहिए; fail हो तो यहीं बनता है"),
                          ("Auto", "छोटी recording यहीं (मुफ़्त), “Auto: कितने मिनट” से लंबी cloud पर। रोज़ के काम के लिए सबसे अच्छा"),
                          ("SRT दी हो", "यह switch लागू ही नहीं होता — transcript फ़ाइल से बनता है, कोई खर्च नहीं")],
    "TRANSCRIBE_AUTO_MIN": [("जैसे 8", "8 मिनट तक की recording यहीं, उससे लंबी cloud पर (सिर्फ़ Auto में)"), ("खाली", "8 मिनट माना जाता है")],
    "SPEND_CAP_USD": [("जैसे 5", "महीने में $5 का अंदाज़न खर्च होते ही सारे paid काम रुक जाते हैं (cloud transcript, fal / RunPod / ElevenLabs की आवाज़ें, AI music, AI video)। मुफ़्त काम चलते रहते हैं"),
                      ("0", "सारे paid काम बंद"), ("खाली", "कोई सीमा नहीं — सलाह नहीं")],
    "RUNPOD_API_KEY": [("डाली हो", "RunPod की आवाज़ें voice list में (MiniMax HD, Chatterbox Turbo), AI video के लिए RunPod चुन सकते हैं, और अपना Whisper endpoint इस्तेमाल हो सकता है"),
                       ("न हो", "RunPod की कोई चीज़ नहीं दिखती / चलती")],
    "AI_VIDEO_PROVIDER": [("Auto", "fal.ai की key हो तो fal.ai, नहीं तो RunPod"), ("fal.ai", "AI तस्वीर बनती है, फिर fal.ai उसे हिलाकर clip बनाता है"),
                          ("RunPod p-video", "बात के वर्णन से सीधा clip (~$0.02 / सेकंड, 720p)। चुनी हुई service की key न हो तो AI video बंद रहता है — चुपचाप दूसरी पर नहीं जाता")],
    "SILENCE_ENGINE": [("आवाज़ की ऊँचाई से", "पहले जैसा: जो हिस्सा धीमा है वह चुप्पी। शांत कमरे में ठीक; पंखे / traffic / music में चुप्पी छूट जाती है"),
                       ("Silero", "इंसानी आवाज़ पहचानकर: शोर में भी चुप्पी कटती है, धीमे शब्द नहीं कटते। नई upload और “transcript दोबारा बनाएँ” पर लागू। model न चले तो अपने-आप पहले वाला तरीका")],
    "WORD_ALIGN": [("बंद", "शब्दों का समय Whisper का अपना (कभी-कभी 0.1–0.3 s आगे-पीछे)"),
                   ("WhisperX", "हर शब्द आवाज़ से दोबारा मिलाया जाता है — karaoke captions और text से कट ज़्यादा सटीक। तभी चलता है जब server WITH_WHISPERX=1 से बना हो (docs/whisperx.md); नहीं तो कुछ नहीं बदलता")],
    "CLIP_MATCH": [("बंद", "supporting clips: आपका लिखा समय → Gemini → बोले गए शब्द → नाम का क्रम"),
                   ("चालू", "शब्दों के बाद एक कदम और: इसी server पर clip को देखकर सबसे मिलती line पर लगाना (बाहर कुछ नहीं जाता)। तभी चलता है जब server WITH_OPENCLIP=1 से बना हो (docs/openclip.md)")],
    "RUNPOD_WHISPER_ENDPOINT": [("भरा हो", "“Transcript कहाँ बने” में RunPod चुनने पर यही endpoint इस्तेमाल होता है (RunPod → Serverless → Faster Whisper, Min workers = 0)"), ("खाली", "RunPod transcript नहीं चल सकता")],
}

# .env switches with more than one state (not in API & Keys) — render engines + the pattern pipeline.
# Shown in docs/admin-guide.md section 3 under the table; set them in the server's .env, then restart api + worker.
SERVER_HELP: dict[str, list[tuple[str, str]]] = {
    "RENDER_SERVICE_URL": [("भरा हो (default http://render:4100)", "Scene JSON वाली videos (AI reels, kinetic text, pattern videos) render sidecar में Revideo से बनती हैं — सारे 8 scene types, chart भी"),
                           ("खाली हो / sidecar बंद", "chart छोड़कर बाकी scenes FFmpeg से बनते हैं (थोड़े सादे animation); chart वाली video पर साफ़ error — pattern video में chart अपने-आप callout बन जाता है")],
    "RENDER_SERVICE_TOKEN": [("भरा हो", "sidecar सिर्फ़ उसी token वाले jobs लेता है — api, worker और render तीनों में एक जैसा रखें"),
                             ("खाली हो", "docker network के अंदर कोई भी job भेज सकता है (बाहर port खुला नहीं है, इसलिए आम तौर पर ठीक)")],
    "RENDER_ENGINE_DEFAULT": [("revideo", "default — MIT licence, सबके लिए"), ("ffmpeg", "sidecar के बिना हमेशा FFmpeg (तेज़, सादा, chart नहीं)"),
                              ("auto", "sidecar मिले तो Revideo, वरना FFmpeg")],
    "RENDER_FALLBACK_FFMPEG": [("1 (default)", "sidecar न मिले तो FFmpeg से बन जाती है, job fail नहीं होता"), ("0", "sidecar न मिले तो job fail — साफ़ पता चलता है कि sidecar बंद है")],
    "REMOTION_ENABLED": [("1", "सिर्फ़ server का owner (पहले workspace का admin, dashboard login) Remotion चुन सकता है। Licence: 4+ लोगों की company को Remotion Company License चाहिए — बिना licence सिर्फ़ owner के personal channel के लिए"),
                         ("0 (default)", "Remotion किसी के लिए नहीं; सब Revideo (MIT) से। जिस pattern में Remotion लिखा हो वह भी Revideo से बनता है (चेतावनी के साथ)")],
    "WITH_REMOTION": [("1", "render image में Remotion install होता है (rebuild: docker compose --profile render up -d --build)"), ("0 (default)", "Remotion install नहीं — image छोटी")],
    "RENDER_CONCURRENCY": [("1 (default)", "एक बार में एक render (Chrome भारी है)"), ("2+", "ज़्यादा एक साथ, पर हर एक धीमा और RAM ज़्यादा")],
    "SYSGUARD_MAX_HEAVY": [("जैसे 3 (default)", "एक साथ ज़्यादा से ज़्यादा 3 भारी काम (render, pattern video, montage, dub …) — बाकी queue में इंतज़ार करते हैं, छोटे काम नहीं रुकते"),
                           ("कम करें (1–2)", "server हल्का रहता है, पर pattern videos एक-एक करके बनती हैं")],
    "CALENDAR_ENABLED": [("1 (default)", "Content Calendar हर मिनट देखता है: जिस series का समय आया उसकी अगली topics से pattern video बनना शुरू; "
                                         "मंज़ूर हुई video series के platform plan से publish queue में (मंज़ूरी के बिना कभी नहीं)"),
                         ("0", "समय पर अपने-आप कुछ शुरू नहीं होता (series और queue बनी रहती हैं, “▶ अभी चलाएँ” चलता है); "
                               "मंज़ूर videos का publish plan फिर भी बनता है")],
    "MODEL3D_SIDECAR": [("1", "3D Product Explainer के model3d scenes render sidecar में headless three.js से बनते हैं (असली 3D camera चाल) — sidecar image इसी code से दोबारा build करें"),
                        ("0 (default)", "model3d scenes Parts editor के snapshots से FFmpeg से बनते हैं (zoom + callout line + label) — GPU नहीं चाहिए")],
    "BLENDER_BIN": [("भरा हो (जैसे /snap/bin/blender)", "model3d scenes Blender से render होते हैं (सबसे सुंदर) — GPU हो तो BLENDER_ENGINE=BLENDER_EEVEE_NEXT, सिर्फ़ CPU हो तो CYCLES (धीमा)"),
                    ("खाली (default)", "Blender इस्तेमाल नहीं होता — ऊपर वाला sidecar या snapshots वाला तरीका चलता है")],
    "BLENDER_ENGINE": [("BLENDER_EEVEE_NEXT (default)", "तेज़, GPU चाहिए"), ("CYCLES", "CPU पर भी चलता है, पर बहुत धीमा")],
    "BLENDER_SAMPLES": [("16 (default)", "quality और समय का संतुलन"), ("ज़्यादा (32–64)", "साफ़ picture, पर render लंबा")],
    "BLENDER_TIMEOUT_S": [("1800 (default)", "एक 3D clip 30 मिनट से ज़्यादा ले तो रोक दिया जाता है और snapshots वाला तरीका चलता है")],
    "CALENDAR_MAX_OPEN_PER_USER": [("जैसे 5 (default)", "एक व्यक्ति की ज़्यादा से ज़्यादा 5 pattern videos queue में / बनती हुई — उससे ऊपर calendar का run "
                                                       "छूटता है और series के log में कारण लिखा जाता है"),
                                   ("कम करें (1–2)", "एक की वजह से बाकी लोगों की videos नहीं रुकतीं; series की अपनी सीमाएँ (हर दिन, खुली videos, खर्च) अलग से लागू")],
}

# job → where it can run. `need` = key, `switch` = what to set, `cost` = estimate
TASKS: list[dict] = [
    {"task": "Transcript (बोली हुई बात → शब्द)", "options": [
        {"where": "यह server (Whisper)", "need": "—", "switch": "Transcript कहाँ बने = यह server", "cost": "मुफ़्त"},
        {"where": "fal.ai Whisper", "need": "fal.ai key", "switch": "Transcript कहाँ बने = fal.ai या Auto", "cost": "~$0.006 / मिनट"},
        {"where": "RunPod (अपना endpoint)", "need": "RunPod key + Whisper endpoint ID", "switch": "Transcript कहाँ बने = RunPod", "cost": "GPU के सेकंड (~$0.0004 / s)"},
        {"where": "SRT / VTT फ़ाइल", "need": "—", "switch": "upload पर “मेरे पास SRT है”, या Captions tab → SRT से transcript", "cost": "मुफ़्त"}]},
    {"task": "AI voice-over (text → आवाज़)", "options": [
        {"where": "यह server (Kokoro / Parler / VoiceStudio)", "need": "—", "switch": "voice list में चुनें", "cost": "मुफ़्त (धीमा)"},
        {"where": "fal.ai — Chatterbox हिन्दी, Kokoro, “मेरी अपनी आवाज़”", "need": "fal.ai key", "switch": "voice list में “(fal.ai)” वाली आवाज़", "cost": "~$0.02–0.025 / 1000 अक्षर"},
        {"where": "RunPod — MiniMax HD, Chatterbox Turbo (English)", "need": "RunPod key", "switch": "voice list में “(RunPod)” वाली आवाज़", "cost": "$0.05 / 1000 अक्षर · $0.001 / audio सेकंड"},
        {"where": "ElevenLabs", "need": "ElevenLabs key", "switch": "voice list में ElevenLabs वाली आवाज़", "cost": "~$0.20 / 1000 अक्षर"}]},
    {"task": "Background music", "options": [
        {"where": "Library / Jamendo", "need": "Jamendo client id (खोज के लिए)", "switch": "Sound tab → music", "cost": "मुफ़्त"},
        {"where": "AI से नया music (fal.ai)", "need": "fal.ai key", "switch": "Sound tab → “AI से नया music बनाओ”", "cost": "~$0.02 / मिनट"}]},
    {"task": "AI video clip", "options": [
        {"where": "fal.ai (तस्वीर को हिलाना)", "need": "fal.ai key", "switch": "AI video clips कहाँ बनें = Auto / fal.ai", "cost": "~$0.03 / सेकंड (अंदाज़ा)"},
        {"where": "RunPod p-video", "need": "RunPod key", "switch": "AI video clips कहाँ बनें = RunPod", "cost": "$0.02 / सेकंड (720p)"}]},
    {"task": "AI तस्वीर", "options": [
        {"where": "Cloudflare Workers AI", "need": "Cloudflare Account ID + token", "switch": "—", "cost": "रोज़ की मुफ़्त सीमा"},
        {"where": "मुफ़्त सार्वजनिक service", "need": "—", "switch": "—", "cost": "मुफ़्त (धीमी)"}]},
    {"task": "लिखना / सोचना (title, description, script, clips को देखना)", "options": [
        {"where": "IOCP (आपका अपना AI studio)", "need": "IOCP का पता (+ key)", "switch": "IOCP चालू / बंद = चालू", "cost": "मुफ़्त (अपना server)"},
        {"where": "Google Gemini", "need": "Gemini key", "switch": "Gemini चालू / बंद = चालू", "cost": "मुफ़्त सीमा के अंदर (free tier में निजी data न भेजें)"},
        {"where": "Claude", "need": "Anthropic key", "switch": "Claude चालू / बंद = चालू", "cost": "paid (खर्च-सीमा लागू)"},
        {"where": "Ollama (अपना computer)", "need": "OLLAMA_URL (.env)", "switch": "Ollama चालू / बंद = चालू", "cost": "मुफ़्त (धीमा)"},
        {"where": "बिना AI", "need": "—", "switch": "—", "cost": "मुफ़्त (सादे नियम)"}]},
    {"task": "चुप्पी / filler काटना (auto-cut)", "options": [
        {"where": "यह server — आवाज़ की ऊँचाई", "need": "—", "switch": "चुप्पी कैसे पहचानें = आवाज़ की ऊँचाई से", "cost": "मुफ़्त"},
        {"where": "यह server — Silero", "need": "—", "switch": "चुप्पी कैसे पहचानें = Silero", "cost": "मुफ़्त"}]},
    {"task": "Supporting clips को सही जगह लगाना", "options": [
        {"where": "Gemini (clip खोलकर देखता है)", "need": "Gemini key", "switch": "—", "cost": "मुफ़्त सीमा के अंदर"},
        {"where": "यह server — OpenCLIP", "need": "server WITH_OPENCLIP=1 से बना हो", "switch": "Clips को तस्वीर देखकर मिलाना = चालू", "cost": "मुफ़्त"},
        {"where": "सिर्फ़ शब्द / नाम", "need": "—", "switch": "—", "cost": "मुफ़्त"}]},
    {"task": "Scene JSON render (AI reel / kinetic text)", "options": [
        {"where": "render sidecar — Revideo (MIT, default)", "need": "docker compose --profile render", "switch": "RENDER_ENGINE_DEFAULT (.env)", "cost": "मुफ़्त — server का CPU (25 s की 1080×1920 reel ≈ 1–3 मिनट, अंदाज़ा)"},
        {"where": "worker में FFmpeg (sidecar बंद हो तो अपने-आप)", "need": "—", "switch": "RENDER_FALLBACK_FFMPEG=1 (.env, default)", "cost": "मुफ़्त (सादे animation, chart नहीं)"},
        {"where": "Remotion (सिर्फ़ owner)", "need": "WITH_REMOTION=1 + REMOTION_ENABLED=1 (.env)", "switch": "pattern / engine में “remotion”", "cost": "4+ लोगों की company: Remotion Company License"}]},
    {"task": "Pattern से पूरी video (topic → script → आवाज़ → render → मंज़ूरी)", "options": [
        {"where": "AI chain (IOCP → Gemini → Claude → Ollama)", "need": "कोई एक AI", "switch": "IOCP / Gemini / Claude / Ollama चालू", "cost": "1–2 AI calls प्रति video (गलत JSON पर एक बार दोबारा पूछता है)"},
        {"where": "बिना AI (सादे नियम)", "need": "—", "switch": "—", "cost": "मुफ़्त — topic / script की lines से सीधे scenes"},
        {"where": "आवाज़: pattern की voice (VoiceStudio / Kokoro / Parler / cloud)", "need": "जो voice चुनी हो उसकी key / service", "switch": "pattern → voice", "cost": "voice-over जैसा (ऊपर देखें)"},
        {"where": "render: CPU worker, queue में “भारी काम”", "need": "CPU worker चालू", "switch": "SYSGUARD_MAX_HEAVY (.env)", "cost": "मुफ़्त — server का CPU"}]},
    {"task": "Content Calendar (series: pattern + समय + topics की queue → अपने-आप videos → मंज़ूरी → publish)", "options": [
        {"where": "यह server — हर मिनट का scheduler (IST default)", "need": "कोई pattern + CPU worker चालू", "switch": "CALENDAR_ENABLED (.env)", "cost": "हर video = एक pattern run (ऊपर देखें)"},
        {"where": "topics: अपनी queue (लिखें / कई lines / CSV चिपकाएँ)", "need": "—", "switch": "series → Topics कहाँ से", "cost": "मुफ़्त"},
        {"where": "topics: Trend radar के ideas / trends", "need": "channel का radar चालू (Trends page)", "switch": "series → auto-refill", "cost": "मुफ़्त (radar अपना काम रोज़ करता है)"},
        {"where": "topics: AI ideas (niche लिखकर)", "need": "कोई एक AI (IOCP / Gemini / Claude / Ollama)", "switch": "series → niche + auto-refill", "cost": "1 AI call प्रति refill / “💡 ideas”"},
        {"where": "publish: YouTube / Facebook / Instagram (मंज़ूरी के बाद)", "need": "Channels → Connections में platform जुड़ा हो", "switch": "series → Platforms + समय (channel slots / तुरंत)", "cost": "मुफ़्त (platform की API)"},
        {"where": "रोक: हर दिन की सीमा, खुली videos, खर्च", "need": "—", "switch": "series → सीमाएँ, SPEND_CAP_USD, CALENDAR_MAX_OPEN_PER_USER (.env)", "cost": "सीमा पूरी हो तो run छूटता है — कारण series के log में"}]},
    {"task": "Podcast: बोलने वाले पर कैमरा, render, captions, effects", "options": [
        {"where": "यह server", "need": "—", "switch": "—", "cost": "मुफ़्त"}]},
]

# set on the server (file .env), not in the dashboard — they change what is installed or which machine does heavy work
SERVER_SWITCHES: list[tuple[str, str, str]] = [
    ("TRANSCRIBE_LOCAL=1", "यह server खुद transcript बना सकता है (default चालू)", "0 करने पर transcript सिर्फ़ cloud या GPU worker से बनेगा"),
    ("TTS_LOCAL=1", "यह server खुद AI आवाज़ (Kokoro / Parler) बना सकता है — CPU पर धीमा", "खाली हो तो local आवाज़ें GPU worker का इंतज़ार करती हैं; cloud आवाज़ें (fal / RunPod / ElevenLabs) फिर भी चलती हैं"),
    ("WITH_WHISPERX=1", "image में WhisperX install होता है (+2 GB) — तभी “शब्दों का सटीक समय” काम करता है", "docs/whisperx.md; गड़बड़ी पर यह line हटाकर दोबारा build"),
    ("WITH_OPENCLIP=1", "image में OpenCLIP install होता है (+2 GB, model +1.5 GB) — तभी “Clips को तस्वीर देखकर मिलाना” काम करता है", "docs/openclip.md"),
    ("(GitHub) Apps workflow", "Windows .exe और Android .apk बनाता है — फिर API & Keys → “App की फ़ाइलें” में upload करें", "docs/apps.md"),
    ("LLM_PROVIDER=gemini", "सिर्फ़ यही एक AI चलेगा (iocp / gemini / claude / ollama) — dashboard का क्रम और चालू / बंद switch नहीं माने जाते", "पुराना तरीका; आम तौर पर खाली रखें और dashboard से क्रम चुनें"),
    ("OLLAMA_URL=http://host.docker.internal:11434", "अपने computer के Ollama model को chain में जोड़ता है (OLLAMA_MODEL, default qwen2.5:7b)", "मुफ़्त पर CPU पर धीमा; chain में सबसे आख़िर"),
    ("PRICE_…", "खर्च के अंदाज़े की दरें (जैसे PRICE_FAL_WHISPER_MIN=0.004, PRICE_LLM_CLAUDE_CALL=0.005)", "असली bill से मिलाकर ठीक करें; नाम 💰 खर्च tab में लिखे हैं"),
]

CHECKLIST: list[str] = [
    "PUBLIC_URL भरें → Settings की चेतावनी हटनी चाहिए।",
    "खर्च-सीमा $5 रखें (पहले यही — फिर कोई key डालें)।",
    "IOCP का पता + key डालें (हो तो) → AI title बनवाएँ → API & Keys में “आख़िरी जवाब: iocp” दिखे; studio बंद करके दोबारा — अब Gemini जवाब दे।",
    "Gemini key डालें → किसी project में AI title बनवाकर देखें (free tier: client का निजी data न भेजें)।",
    "fal.ai key डालें → voice list में “(fal.ai)” आवाज़ें दिखें; एक line की voice-over बनाएँ; 💰 खर्च में entry आए।",
    "“Transcript कहाँ बने” = Auto → 1 छोटी और 1 लंबी (8 मिनट से ऊपर) recording upload करें; लंबी वाली का खर्च दिखे।",
    "SRT के साथ एक वीडियो upload करें → कोई transcribe काम न बने, captions तुरंत आएँ।",
    "Sound tab → “AI से नया music” 20 सेकंड का बनाएँ।",
    "Silero चालू करें → शोर वाली recording upload करें → Cuts tab देखें; पसंद न आए तो वापस।",
    "RunPod key (ज़रूरत हो तब) → “(RunPod)” आवाज़ से एक हिन्दी line सुनें।",
    "WhisperX / OpenCLIP सबसे आख़िर में, एक-एक करके (docs/whisperx.md, docs/openclip.md)।",
    "Pattern चलाएँ (topic लिखकर) → project “rendering” में दिखे → कुछ मिनट बाद “देखें और मंज़ूरी दें”; video देखें, Approve दबाएँ। "
    "AI बंद करके दोबारा — अब भी video बने (सादे नियम), note में चेतावनी हो।",
    "Content Calendar में series बनाएँ (pattern, आज से 5 मिनट बाद का समय, 2 topics चिपकाएँ) → समय पर project “rendering” में दिखे; "
    "बनने पर History में “मंज़ूरी का इंतज़ार” → project खोलकर Approve → History में “मंज़ूर” और Publish calendar में post का समय दिखे।",
    "Series की “महीने का खर्च” सीमा $0 रखें और “▶ अभी चलाएँ” दबाएँ → run न चले और log में खर्च वाला कारण लिखा हो; सीमा वापस हटाएँ।",
    "Pattern editor → 📈 Performance → hook variants 3 रखें → video बनने पर “✅ Hook चुनें” में 3 hooks दिखें; एक चुनें → video उसी hook से दोबारा बने (AI का नया खर्च नहीं), फिर Approve करें।",
    "Publish के 24 घंटे बाद Pattern Library → 📈 Performance में YouTube के numbers दिखें (YouTube analytics permission के साथ जुड़ा हो); Instagram/Facebook के numbers “नंबर भरें” से भरें।",
    "3D: एक .glb model upload करें → “🏷 Parts · 3D video” → 2–3 parts के नाम + label point + shot → Save → “सबके snapshot लें” → Product Explainer pattern इसी model से चलाएँ → हर part का callout वाला video बने।",
    "`docker compose stop render` करके एक pattern video चलाएँ → FFmpeg से बने और note में “FFmpeg से बनाया” लिखा हो; फिर `docker compose --profile render up -d`।",
]


def data() -> dict:
    from . import provkeys
    rows = [{"env": c["env"], "label": c["label"], "group": provkeys.GROUPS[c["group"]], "kind": "switch" if c.get("choices") else "number" if c.get("number") else "key",
             "states": [{"state": s, "effect": e} for s, e in HELP.get(c["env"], [])]} for c in provkeys.CATALOG]
    server_rows = [{"env": e, "states": [{"state": s, "effect": x} for s, x in st]} for e, st in SERVER_HELP.items()]
    return {"tasks": TASKS, "rows": rows, "server": [{"name": n, "does": d, "note": x} for n, d, x in SERVER_SWITCHES],
            "server_rows": server_rows, "checklist": CHECKLIST}


def markdown() -> str:
    d = data()
    out = ["# Vividora — Admin guide: keys, switches, where each job runs", "",
           "यह फ़ाइल `server/vividora/adminguide.py` से बनती है (dashboard → Settings → API & Keys → 📖 Guide में यही दिखता है)।",
           "दाम अंदाज़े हैं; असली bill हर service की अपनी site पर देखें। कोई भी cloud service तभी पैसा लेती है जब कोई काम उसे बुलाए।", "",
           "## 1. कौन सा काम कहाँ चलता है", ""]
    for t in d["tasks"]:
        out += [f"### {t['task']}", "", "| कहाँ | क्या चाहिए | कौन सा switch / कहाँ चुनें | दाम |", "|---|---|---|---|"]
        out += [f"| {o['where']} | {o['need']} | {o['switch']} | {o['cost']} |" for o in t["options"]] + [""]
    out += ["## 2. हर key और switch — क्या करने से क्या होगा", ""]
    grp = None
    for r in d["rows"]:
        if r["group"] != grp:
            grp = r["group"]
            out += [f"### {grp}", ""]
        kind = {"switch": "switch", "number": "संख्या", "key": "key"}[r["kind"]]
        out += [f"**{r['label']}** — {kind} · `{r['env']}`", ""] + [f"- **{s['state']}:** {s['effect']}" for s in r["states"]] + [""]
    out += ["## 3. Server की फ़ाइल `.env` वाले switch (dashboard में नहीं)", "",
            "बदलने के बाद: `cd /srv/studio/vividora && docker compose --profile tunnel up -d --build`", "", "| line | क्या करता है | ध्यान दें |", "|---|---|---|"]
    out += [f"| `{s['name']}` | {s['does']} | {s['note']} |" for s in d["server"]]
    out += ["", "### Render engines और भारी काम (`.env`) — क्या करने से क्या होगा", ""]
    for r in d["server_rows"]:
        out += [f"**`{r['env']}`**", ""] + [f"- **{s['state']}:** {s['effect']}" for s in r["states"]] + [""]
    out += ["", "## 4. पहली बार जाँचने का क्रम", ""] + [f"{i}. {c}" for i, c in enumerate(d["checklist"], 1)] + [""]
    return "\n".join(out)


if __name__ == "__main__":
    from pathlib import Path
    p = Path(__file__).resolve().parents[2] / "docs" / "admin-guide.md"
    p.write_text(markdown(), encoding="utf-8")
    print("wrote", p)
