# 🧊 Blender 3D

Blender (free, GPL) अब Vividora के अंदर चलता है — **असली रोशनी, परछाईं और reflection** वाले 3D title, logo और model.
Menu → Design · आवाज़ · 3D → **Blender 3D** (`#/blender3d`). बना हुआ video / photo अपने-आप **Library** में आता है
(video = B-roll, photo = image) — वहाँ से editor, thumbnail, montage कहीं भी लगाएँ।

## क्या-क्या बनता है
| Mode | क्या | कैसे |
|---|---|---|
| ✍ 3D Text | हिंदी + English, कोई भी font (कलाकार fonts की पूँछ/शिरोरेखा/बिंदी भी 3D में) | HarfBuzz से सही संयुक्ताक्षर → outline → Blender में मोटाई + गोल किनारा |
| 🏷 Logo → 3D | Library की PNG/JPG | हर रंग अलग परत (अपने रंग) या एक material में उभरा हुआ (relief) |
| 📦 3D Model | .glb (Image → 3D वाले या upload) | Studio light, turntable, चाहें तो material बदलें |

- **Materials (12):** सोना, Chrome, Rose gold, ताँबा, शाही (रंग + सुनहरा किनारा), संगमरमर + सोना, काँच, Neon (glow), चमकदार रंग, Candy, लकड़ी, मिट्टी. सामने और किनारे का material अलग।
- **Animation (10):** घूमकर आना, नीचे से उठना, अक्षर-अक्षर गिरना, अक्षर-अक्षर पलटना, चमक की लकीर, camera zoom-in, camera घूमे, झूलना, 360° घूमना, स्थिर.
- **Background:** पारदर्शी (VP9 webm with alpha — editor में किसी भी video के ऊपर), Studio, Dark चमकदार फर्श (reflection), एक रंग, gradient, Library की photo. पारदर्शी/रंग/photo पर भी असली परछाईं (Cycles shadow catcher).
- **Engine:** Cycles (सबसे असली, CPU), Eevee (तेज़), Workbench (झटपट preview). Eevee न चले तो अपने-आप Cycles.
- **Output:** 16:9, 9:16, 1:1, 4:5 · 480p/720p/1080p · 1–12 सेकंड · 📸 Photo या 🎬 Video. Page पर अंदाज़ा समय दिखता है।

**सलाह:** पहले 📸 Photo (draft) से look देखें, फिर 🎬 Video। Z440 (12 threads) पर 720p, 4 सेकंड, Cycles "अच्छा" ≈ 6–10 मिनट;
Eevee ≈ आधा। three.js वाला 3D Studio तुरंत preview देता है, Blender photo-जैसी quality — जिसमें बेहतर लगे वही इस्तेमाल करें।

## Install / update
Docker image में Blender **4.2 LTS** अपने-आप आता है (`server/Dockerfile`, `ARG BLENDER_VERSION`), बस सामान्य update:
```
cd /srv/studio/vividora && git pull && docker compose --profile tunnel up -d --build && docker compose ps
```
पहली बार build में ~350 MB download होता है। न चाहिए तो `.env` में `WITH_BLENDER=0`।
जाँच: `docker compose exec worker blender --version`. सिर्फ़ Blender वाला worker ही `blender3d` jobs उठाता है।
GPU ज़रूरी नहीं (VM में RX 580 नहीं मिलता; वैसे भी Blender का GPU render RX 580 पर नहीं चलता) — सब CPU पर।

## तकनीक
- `server/vividora/engine/blender3d/__init__.py` — text/logo → outlines, समय का अंदाज़ा, Blender चलाना, ffmpeg encode.
- `server/vividora/engine/blender3d/scene.py` — Blender के अंदर चलता है: mesh, materials, studio lights + reflection strips, camera framing, animation, render.
- API `server/vividora/api/blender_api.py`: `GET /api/blender`, `POST /api/blender/estimate`, `POST /api/blender`, `GET /api/blender/jobs/{id}`.
- Worker job `blender3d` (`worker/cpu.py`), Library में डालना `service.after_job`.
- Worker container में `/media` नहीं होता, इसलिए on-demand बने कलाकार fonts worker `GET /api/worker/fonts/kalakar` से copy कर लेता है (captions और 3D text दोनों में काम आते हैं).
- Test: `cd server && BLENDER_BIN=/path/to/blender python3 tests/test_blender3d.py` (Blender न हो तो renders skip).
