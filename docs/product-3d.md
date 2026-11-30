# 3D Product Explainer — crane / gumti जैसे product का 3D video

Reference: CRANOIST की "Double Girder EOT crane" reel — 3D model पर धीमा camera (चारों ओर घूमना, पास जाना, girder
के साथ चलना), हर हिस्से पर line + label ("END CARRIAGE", "BRIDGE GIRDERS"), नीचे voice-over के साथ चलते captions,
ऊपर कोने में logo, गहरा industrial background। Vividora में यही अब एक pattern से बनता है:

```
CAD / 3D फ़ाइल → .glb → library (3D model) → 🏷 Parts editor (हिस्सों के नाम, anchor, shot, 📸 snapshots)
   → product rig → «Product Explainer» pattern + rig → AI voice-over + callout text → model3d scenes → video
```

| हिस्सा | कहाँ |
|---|---|
| GLB पढ़ना, OBJ/STL → GLB, rig, shots, FFmpeg fallback | `server/vividora/engine/product3d.py` |
| Blender headless (optional) | `server/vividora/engine/blender3d.py` + `server/tools/blender_model3d.py` |
| API `/api/product3d/*` | `server/vividora/api/product3d_api.py` |
| Parts editor (browser) | `web/dist/assets/product3d.js` («मेरे 3D models» → 🏷 Parts · 3D video) |
| Sidecar 3D (headless three.js) | `render-service/lib/model3d.mjs`, `render-service/model3d/` |
| Scene type | `model3d` — [scene-json.md](scene-json.md#model3d) |
| Tests | `server/tests/test_product3d.py` |

## 1. CAD से .glb बनाना (मुफ़्त tools)

Vividora सीधे `.glb` (सबसे अच्छा), `.gltf` (buffers embedded), `.obj` और `.stl` लेता है। `.obj`/`.stl` अपने-आप `.glb`
में बदलते हैं (`.obj` के `o` / `g` नाम = हिस्से; `.stl` में नाम नहीं होते, इसलिए assembly के लिए `.glb` ही लें)।
STEP / SolidWorks / IGES सीधे नहीं चलते — पहले export करें:

**A. FreeCAD से (STEP, IGES; सबसे आसान)**
1. FreeCAD डाउनलोड करें: https://www.freecad.org/downloads.php (Windows / Linux, मुफ़्त)।
2. SolidWorks में: File → Save As → **STEP AP214 (*.step)** — assembly के हिस्सों के नाम इसी में आते हैं।
3. FreeCAD में File → Open → `.step` फ़ाइल (हर component Model tree में अपने नाम से दिखेगा)।
4. Model tree में सारे हिस्से चुनें (Ctrl+A) → File → Export → type **glTF (*.glb)** → सेव।
5. फ़ाइल 50 MB से बड़ी हो तो पहले Mesh Design → Mesh from shape में "Standard" deviation 0.5–1 mm रखें (कम triangles)।

**B. Mayo (STEP → glTF, हल्का viewer/converter)**: https://github.com/fougue/mayo/releases → Open `.step` →
File → Export → glTF (`.glb`)।

**C. Blender से (OBJ/FBX/STL को साफ़ करना, नाम बदलना, हल्का करना)**
1. Blender: https://www.blender.org/download/ (मुफ़्त)।
2. File → Import → (FBX / OBJ / STL / glTF)।
3. Outliner में हर object को सही नाम दें (double-click) — जैसे `End Carriage`, `Bridge Girder`, `Hoist`। यही नाम
   Parts editor में दिखेंगे।
4. बहुत भारी model: object चुनें → Modifier → Decimate → Ratio 0.3–0.5 → Apply।
5. File → Export → **glTF 2.0** → Format: **glTF Binary (.glb)** → Export।

जाँच: https://gltf-viewer.donmccurdy.com/ पर `.glb` खींचकर डालें — model दिखे तो Vividora में भी चलेगा।

## 2. Upload और हिस्सों के नाम (Parts editor)

1. Characters / 3D Studio / Image → 3D page पर «🧊 मेरे 3D models» → **⬆ .glb / .obj / .stl import**।
   (API: `POST /api/product3d/import`, multipart `file`, `name`, `up=z` अगर `.obj` CAD से Z-up आया हो।)
2. Model के card पर **🏷 Parts · 3D video** → editor खुलेगा: बाएँ node tree, बीच में 3D model, दाएँ हिस्से।
3. Model पर किसी हिस्से को **click** करें (या बाएँ list में) → नीला box दिखेगा → **＋ चुना हुआ हिस्सा जोड़ें**।
   जिस जगह click किया वहीं callout का anchor लगता है।
4. हिस्से का **नाम** लिखें (screen पर label यही/AI का दिया label) और **"यह क्या करता है?"** — AI voice-over इसी
   जानकारी से लिखता है (जैसे "पहिए जो rail पर पूरा bridge चलाते हैं")। कोई झूठा दावा न लिखें।
5. **Shot**: «अपने-आप» रहने दें — हिस्से के आकार से चुनता है: पूरा model → orbit, लंबा-पतला (girder, rail) →
   slide, चपटा और ऊपर (trolley, छत) → top-down, छोटा हिस्सा → push-in। चाहें तो बदलें, सेकंड भी।
6. **📍 anchor** → model पर वह जगह click करें जहाँ label की line लगनी चाहिए। **▶** दबाकर shot देखें।
7. ऊपर: product का नाम, 9:16 / 16:9, background (`studio_dark`, `industrial`, `plain`), lighting।
   «पूरा product (overview)» = video की शुरुआत का orbit shot।
8. **💾 सेव** → फिर **📸 सभी shots** — हर shot की video-size तस्वीर (1080×1920 या 1920×1080) बनकर library में
   जाती है, साथ में anchor की screen position। 3D renderer न हो तो video इन्हीं तस्वीरों से बनती है, इसलिए
   हिस्से/shot बदलने के बाद दोबारा 📸 करें।
9. **⬇ rig JSON** — rig की copy (backup / दूसरे server पर)।

Rig model के library item में रहता है (`meta.rig`, एक model = एक rig; rig id = model का library id)।

## 3. Video बनाना

- Editor में **🎬 Video बनाएँ** → विषय + product की जानकारी (capacity, span, फ़ायदे, कीमत/contact) → built-in
  «Product Explainer» pattern rig के साथ चलता है → project «मंज़ूरी» (review) में आता है।
- या API: `POST /api/patterns/product_explainer/run` `{"topic": "...", "notes": "...", "rig_id": "<model id>"}`।
  अपना pattern भी चलेगा: structure में `scene_type: "model3d"` — role `hook`/`reveal` = पूरा model, role
  `parts` = हर हिस्से का एक scene, `part_1`, `part_2` … = एक-एक हिस्सा। Rig न हो तो ये scenes callout/title बन जाते हैं।
- Product Explainer + rig: `product_reveal` → 3D overview, `part_N` / `part_N_visual` → हर हिस्से का एक 3D scene
  (rig में जितने हिस्से, उतने scenes, max 12), फिर benefits, कीमत, CTA। AI हर हिस्से के लिए voice-over (`say`),
  नीचे का caption (`text`) और label (`callout`, जैसे `END CARRIAGE`) लिखता है; AI न हो तो हिस्से की जानकारी ही
  बोली जाती है। Logo/रंग/font channel के Brand kit से (logo कोना: Brand kit → watermark position `tl`)।

## 4. model3d किससे render होता है (और GPU कब चाहिए)

| तरीका | कब | GPU? | क्या मिलता है |
|---|---|---|---|
| **FFmpeg + snapshots** (हमेशा) | कोई 3D renderer चालू नहीं | नहीं | हर shot की snapshot पर धीमा zoom (anchor के चारों ओर, ताकि line हिस्से पर टिकी रहे), dot + leader line + label, नीचे captions। असली camera घूमना नहीं |
| **Sidecar 3D** (headless three.js) | `MODEL3D_SIDECAR=1` (API + worker env) और sidecar नया build | नहीं (SwiftShader, CPU) — धीमा: ~0.1–0.4 s/frame | असली orbit / push-in / slide / top-down, label हिस्से के साथ चलता है |
| **Blender EEVEE** | `BLENDER_BIN=/snap/bin/blender` (worker env) | हाँ, अच्छा रहेगा (EEVEE को OpenGL/EGL चाहिए); CPU-only पर `BLENDER_ENGINE=CYCLES` (बहुत धीमा) | सबसे अच्छी lighting/छाया; label FFmpeg से हिस्से के साथ चलता है |

क्रम: Blender (सेट हो तो) → Sidecar 3D → snapshots। जो न चले वह अगला लेता है, warning project में दिखती है।
`GET /api/product3d/status` बताता है कि इस server पर क्या चालू है।

**Sidecar 3D चालू करना (Z440 / VPS)**
1. Repo root से: `docker compose --profile render up -d --build` (Dockerfile अब `web/dist/assets` से three.js
   `render-service/model3d/vendor/` में copy करता है)।
2. API और worker के env में `MODEL3D_SIDECAR=1` → restart।
3. Sidecar में `puppeteer` (Revideo के साथ आता है) न मिले तो `npm i puppeteer-core` (Chromium image में पहले से है)।
4. एक छोटा rig (1–2 हिस्से) से video बनाकर देखें; sidecar log में `[model3d …]` errors दिखते हैं।

**Blender चालू करना (Z440 या cloud GPU)**
1. Ubuntu: `sudo snap install blender --classic` (या https://www.blender.org/download/ से Linux tar खोलें)।
2. Worker के env में `BLENDER_BIN=/snap/bin/blender` (और चाहें तो `BLENDER_ENGINE=CYCLES`, `BLENDER_GPU=1`,
   `BLENDER_SAMPLES=16`, `BLENDER_TIMEOUT_S=1800`) → worker restart।
3. जाँच: `blender -b --factory-startup --python-expr "import bpy; print(bpy.app.version_string)"`।
4. Cloud GPU (RunPod आदि): वही worker image + Blender + NVIDIA driver; `BLENDER_ENGINE=CYCLES BLENDER_GPU=1`।

Camera की चाल चारों जगह एक ही गणित से चलती है (`product3d.camera_at`, `product3d.js`, `model3d/player.mjs`,
`tools/blender_model3d.py`) — बदलें तो चारों में।

## 5. Tips

- हिस्से 6–8 से ज़्यादा न रखें — reel 45–60 s में अच्छी लगती है। हर shot 3–5 s।
- Label छोटे और साफ़: `END CARRIAGE`, `HOIST`, `HEAT SHIELD`। Gumti जैसे shelter में: `LIFTING HOOKS`,
  `INSULATED ROOF`, `DOOR`, `AC UNIT`।
- Model का "ऊपर" गलत दिखे (लेटा हुआ) तो `.obj` import में `up=z` दें, या Blender में घुमाकर Apply → Rotation।
- बहुत छोटे हिस्से (bolt) की जगह उनका group (assembly) चुनें — बाएँ tree में parent node।
