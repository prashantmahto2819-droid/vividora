# 🪄 AI Tools + open-source upgrades (Dec 2026)

Menu → Design · आवाज़ · 3D → **AI Tools** (`#/aitools`). Library की किसी photo / video पर open-source AI चलता है;
नतीजा **नया Library item** बनता है (original वैसा ही रहता है) — editor, thumbnail, montage, Blender 3D सब में मिलता है।

| Tab | काम | Model (license) | कहाँ चलता है |
|---|---|---|---|
| 📷 Photo | ✂ Background हटाओ | IS-Net (Apache-2.0) — तेज़, ~1 GB RAM · BiRefNet (MIT) — बालों तक बारीक, ~8 GB RAM | इसी server का CPU, मुफ़्त |
| 📷 Photo | 🩹 कुछ मिटाओ (brush से) | LaMa (Apache-2.0, ONNX) — model न मिले तो OpenCV inpaint | CPU, मुफ़्त |
| 📷 Photo | 🔍 2× / 4× बड़ा | Real-ESRGAN (BSD-3) — Vulkan न हो तो Lanczos + sharpen | CPU / GPU |
| 🎬 Video | HD (2× / 4×, 4K तक) | Real-ESRGAN ncnn-Vulkan — नहीं तो ffmpeg (denoise + Lanczos + sharpen) | GPU (RX 580 भी) / CPU |
| 🎬 Video | Smooth 60fps, Slow-motion 2×/4× | RIFE v4.6 ncnn-Vulkan (MIT) — नहीं तो ffmpeg motion-interpolation | GPU / CPU |
| 🎬 Video | 🎞 GIF बनाओ — clip का कोई भी हिस्सा (15 s तक), 320–800 px, 10–20 fps; इसी clip का palette, Library में Sticker | ffmpeg palettegen | CPU |
| 🎧 Audiogram | Podcast / voice-over / गाना → video: cover photo (गोल कोने, पीछे blur), title + छोटी line (हिंदी भी), चलती लहर (bar / wave / पतली / pixel), progress bar, चाहें तो बोले गए शब्दों के captions; 9:16 · 1:1 · 16:9 · 4:5, 10 मिनट तक | ffmpeg + libass (+ Whisper captions) | CPU, मुफ़्त |
| 🎥 Multicam | 2–4 cameras (podcast / interview) → आवाज़ से अपने-आप sync, जो बोल रहा है उसी का camera; wide camera (दोनों साथ बोलें / चुप हों / हर N सेकंड), कम से कम shot, mic चुनें या सब मिलाएँ; 30 मिनट तक | numpy (PHAT cross-correlation) + ffmpeg | CPU, मुफ़्त |
| ✂ Shots | लंबे video / reel के हर camera-cut को अलग B-roll clip | PySceneDetect (BSD-3) | CPU |
| ✨ Lottie | Animated stickers / buttons / नाम पट्टी → पारदर्शी video (webm); text (हिंदी भी), font, रंग, size, कितनी बार, speed बदलें | lottie-web (MIT) + हमारा अपना 14 animations का pack; अपनी .json / .lottie भी upload | CPU |
| 📊 Charts | Animated bar / line chart, बड़ी संख्या (counter), timeline, A vs B, donut, steps — हिंदी/English, भारतीय गिनती (1,00,000), 16:9 / 9:16 / 1:1, dark / light / पारदर्शी | Manim Community (MIT) | CPU |
| 🔤 अनुवाद | हिंदी ↔ English (dubbing में भी, जब Gemini key न हो या `TRANSLATE_ENGINE=indictrans`) | IndicTrans2 (AI4Bharat, MIT) — optional: `.env` में `WITH_INDICTRANS=1` | CPU |
| ☁ GPU | 🎯 Object cutout — नाम लिखो ("person", "red car", "dog, ball") → बस वही चीज़, पारदर्शी clip (green screen नहीं चाहिए) | SAM 3 (Meta) on fal.ai, $0.005 / 16 frames (30 s ≈ $0.23) | rented GPU |
| ☁ GPU | 👄 Lip-sync — होंठ नई आवाज़ से मिलें (dubbing) | LatentSync (Apache-2.0) on fal.ai, ~$0.20 / clip (40 s तक) | rented GPU |
| ☁ GPU | ⏩ AI Extend — clip जल्दी ख़त्म हो रहा हो तो वही shot ~5 s और (Premiere के "Generative Extend" जैसा) | आख़िरी frame → Wan 2.2 image-to-video on fal.ai, ~$0.20 | rented GPU |
| ☁ GPU | 🧊 Image → 3D (.glb) | TRELLIS.2 (Microsoft) on fal.ai | rented GPU |

Models पहली बार इस्तेमाल पर अपने-आप download होते हैं (IS-Net/BiRefNet: GitHub, LaMa: Hugging Face) और worker के
`/models/vividora` volume में रहते हैं। ☁ वाले काम API & Keys की **FAL_KEY** से चलते हैं और 💰 खर्च में गिने जाते हैं।

**✨ Lottie pack** (`tools/build_lottie_pack.py`, हमारा बनाया — free): Subscribe बटन (click के साथ), Like ❤, घंटी, तीर ↓ →,
✓ हो गया, Confetti, नाम पट्टी (lower-third), Location 📍, Underline, चमक, LIVE, 3-2-1 countdown, हिंदी badge.
LottieFiles से free animation (.json / .lottie) download करके "अपना Lottie" से upload करें — उसका भी text / रंग बदलता है।

## बदले / सुधरे हिस्से
- **🔗 Client review link (Frame.io जैसा):** Editor → Export → तैयार video के नीचे "🔗 Review link" (या project page पर)। Link client को
  WhatsApp / mail करें — वह **बिना login** video देखता है, जहाँ बदलाव चाहिए वहाँ रोककर comment लिखता है (comment उसी पल पर pin)।
  Comments Export के "💬 Client review" में आते हैं: समय पर क्लिक = वहाँ जाएँ, 📍 = timeline पर to-do marker, ✓ हो गया।
  Link 14 दिन चलता है, ✕ से तुरंत बंद। Download तभी जब आप चालू करें। (public link के लिए `.env` में `PUBLIC_URL` भरा हो।)
- **Timeline Editor (`#/timeline`):** menu से सीधे खाली timeline — videos / photos (computer से या Library से) क्रम में डालो, कोई auto-cut नहीं,
  editor खुलते ही Media tab। Editor के अंदर भी computer से file खींचकर छोड़ो → मुख्य timeline या overlay (audio → music / sfx)।
- **🖥 Screen recording (Record page):** 📷 Camera · 🖥 Screen · 🖥+📷 दोनों (Loom जैसा — screen के कोने में गोल camera)।
  Mic + tab/system की आवाज़ एक साथ; recording device पर भी save होती है, फिर upload → auto edit। Computer के Chrome / Edge में।
- **🌐 दूसरी भाषा में captions (Editor → Captions):** बोली गई line के नीचे उसका अनुवाद (English, हिन्दी, বাংলা, मराठी, ગુજરાતી, ਪੰਜਾਬੀ,
  தமிழ், తెలుగు, ಕನ್ನಡ, മലയാളം, اردو, Español, العربية)। Gemini/Claude key से; हिंदी↔English IndicTrans2 से मुफ़्त भी।
  अनुवाद source timeline पर रहता है — बाद में कट बदलो तो भी सही जगह रहता है। रंग / आकार / जगह बदलें, हर line सुधारें, `.srt` download।
- **AI video (Auto Documentary के AI clips):** default अब **Wan 2.2** (Alibaba, Apache-2.0 open weights) — `fal-ai/wan/v2.2-a14b/image-to-video`,
  480p, ~5 s, $0.04/second। पुराना LTX-Video चाहिए: `.env` में `AI_VIDEO_MODEL=fal-ai/ltx-video/image-to-video`।
- **Auto Documentary:** जिस scene की narration में असली आँकड़े हों (तुलना, साल-दर-साल, हिस्सा, बड़ी संख्या, तारीख़ें), वहाँ AI script अपने-आप 📊 animated chart (Manim) रखता है — तस्वीर की जगह। Documentary page पर checkbox से बंद कर सकते हैं।
- **Montage (beat cut):** हर clip के अंदर के shot-change पहचाने जाते हैं; cut अब किसी shot के बीच में दो shots नहीं मिलाता।
- **Transcript speed:** `.env` में `WHISPER_MODEL=large-v3-turbo` — CPU पर ~5× तेज़, हिंदी थोड़ी कम सटीक। Default `large-v3` ही है।
- **कलाकार fonts worker में:** on-demand बने fonts अब captions/3D render में भी (worker API से copy करता है)।

## Windows वाले RX 580 पर AI video (HD / slow-mo)
VM को GPU नहीं मिलता, पर Windows को मिलता है — Real-ESRGAN और RIFE Vulkan पर चलते हैं (AMD पर भी):
1. Z440 के Windows में repo update करें: `cd vividora; git pull`
2. `cd gpu-worker; Set-ExecutionPolicy -Scope Process Bypass; .\install.ps1` (tools\ में Real-ESRGAN + RIFE आ जाते हैं)
3. `gpu-worker.env` में: `ENHANCE=1` (NVIDIA नहीं है तो `TRANSCRIBE=0` और `DUB=0` भी)
4. `.\run.ps1` — अब 🎬 Video के काम Windows GPU उठाएगा।

## Server (Docker)
`WITH_ENHANCE=1` (default) image में Real-ESRGAN + RIFE + mesa Vulkan (CPU) डालता है। Python packages: `scenedetect`.
Test: `cd server && python3 tests/test_aitools.py` (fal.ai के लिए नकली server; GPU tools न हों तो ffmpeg वाला रास्ता)।

## आगे (GPU आने पर)
SAM 3 (video में object पकड़ना — fal का mask format जाँचकर), FLUX.1 schnell (local images), Wan 2.2 local —
RTX 3060 / cloud GPU मिलने पर इसी AI Tools page में जुड़ेंगे।

## 🎭 आवाज़ में भाव (TTS emotions)
Voice Studio, Editor → 3D & Voice (voice-over) और AI dubbing में **भाव** चुनें: सामान्य · ख़ुश · जोश · दुखी · गुस्सा · शांत ·
धीमी/हल्की · डर · हैरान · नाटकीय/story · गंभीर/news। बीच में बदलना हो तो text में tag लिखें — `[खुश] आज बड़ी ख़ुशख़बरी है! [दुखी] पर…`
(`[normal]` से वापस; English नाम भी चलते हैं: `[happy]`, `[sad]`, `[angry]` …)। Captions में tag नहीं दिखते।
असली अभिनय: fal.ai Chatterbox (exaggeration), RunPod MiniMax (emotion), ElevenLabs (stability/style), Parler (description)।
Kokoro / VoiceStudio जैसी आवाज़ों में भाव रफ़्तार, सुर और आवाज़ के ज़ोर से आता है (हल्का)।
