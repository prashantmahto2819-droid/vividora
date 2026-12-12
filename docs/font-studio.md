# Font Studio (🅰)

India Font जैसा stylish हिंदी + English text studio — दो जगह चलता है:

1. **अलग section:** sidebar → Design → **Font Studio (हिंदी)** (`#/fonts`) — नाम, शायरी, title लिखें, सजाएँ, PNG / Library sticker बनाएँ.
2. **Video editor के अंदर:** Text tab → **🅰 Font Studio → खोलें** — design करें, **📌 Video में लगाएँ** दबाते ही sticker playhead पर V2 overlay में लग जाता है.

## क्या-क्या है
- **165 free fonts** (62 हिंदी/Devanagari + 103 English) — Google Fonts से, OFL / Apache licence: YouTube, Instagram, commercial सब में free. Licence files `server/fonts/licenses/` में.
  ये सारे fonts editor के text, captions, heading और montage text के font list में भी हैं (render में libass इन्हें नाम से लेता है).
- **सारे fonts एक साथ:** लिखते ही हर font में preview; हिंदी / English / style (Calligraphy, Script, Bold, Horror…) / ⭐ पसंदीदा से छाँटें.
- **Hinglish typing:** "namaste dosto" + space → नमस्ते दोस्तों (Google Input Tools; internet न हो तो अंदाज़े वाला offline तरीका). आख़िरी शब्द के दूसरे विकल्प chips में.
- **Designer:** gradient (3 रंग तक), दो outline, 3D गहराई, shadow, glow, अक्षरों/lines की दूरी, arc मोड़, 14 one-click styles (सुनहरा 3D, Royal सिरे, Neon, आग, Calligraphy curl, शायरी, Wedding…).
- **✒ सजावटी सिरे:** शब्द की शिरोरेखा अपने-आप पहचानकर दोनों सिरों से curl / swirl / spiral / drop / पत्ती / लहर / hook, और नीचे swoosh / loop / पूँछ — calligraphy जैसा. किसी भी हिंदी font पर.
- **Canvas:** transparent sticker, 1:1, 9:16, 16:9, 4:5 — gradient / रंग / अपनी photo background.
- **✨ Stylish text (copy):** Instagram bio / WhatsApp के लिए Unicode — 𝓢𝓬𝓻𝓲𝓹𝓽, 𝕯𝖔𝖚𝖇𝖑𝖊, Ⓒⓘⓡⓒⓛⓔ… और ꧁༺ हिंदी ༻꧂ जैसे 30 frames.

## ✒ Vividora कलाकार fonts (AMS जैसे swash वाले)
5 families, 8 fonts — **Vividora Mayur** (Regular, Bold), **Rekha** (Regular, Bold), **Lekhni** (Regular, Bold), **Shahi**, **Toofan**.
Free OFL fonts (Tillana, Amita, Kalam, Rozha One, Yatra One) पर Kalakar engine (`server/vividora/engine/kalakar.py`, v2) से बने हैं. सजावट अलग "ornament" glyphs हैं जो anchors से अक्षर से जुड़ते हैं — इसलिए हर अक्षर/संयुक्ताक्षर पर काम करते हैं और font हल्का (~200 KB) रहता है.

**Style library (हर अक्षर पर हर group से एक, आपस में मिला सकते हैं):**
| Group | Styles |
|---|---|
| पूँछ (पाई के नीचे) | t1–t8: लंबी पूँछ, Loop, दाएँ swash, लटकन, S लहर, कुंडल, पत्ती, तलवार |
| आ/ई के ऊपर | a1–a6: बायाँ/दायाँ झंडा, ऊपर spiral, बूँद, पत्ती, मोर पंख |
| शिरोरेखा शुरू (Alom) | h1–h4: ब्रश घुमाव, Spiral, पत्ती, लंबी लहर |
| शिरोरेखा अंत (Wilom) | r1–r4: वही चार, दाईं ओर |
| सजावटी मात्राएँ | e1/e2 (े), m1/m2 (ि), n1 (ी), u1 (ु) |
| बिंदी | b1–b4: हीरा, तारा, फूल, दिल |

- **अपने-आप:** हर शब्द का आख़िरी अक्षर दाएँ swash के साथ; Studio हर line के पहले अक्षर पर Alom लगाता है (switch से बंद).
- **अक्षर पर सजावट:** Font Studio → Design → कलाकार font → अक्षर पर tap → हर group की thumbnails में से चुनें. **⚡ Quick Calligraphy** पूरे text पर सुंदर mix लगाता है, **🎲 फिर से** नया mix. **Ctrl+. / Ctrl+,** चुने अक्षर का अगला/पिछला रूप.
- तकनीक: अक्षर (cluster) के आख़िर में अदृश्य निशान (Vedic चिह्न U+1CD0…1CF9, A8E0…A8E5) — browser, editor और video render तीनों में एक जैसा. जिस अक्षर पर उस सजावट की जगह नहीं (जैसे र पर पूँछ), वहाँ वह छिप जाती है.
- **किसी भी हिंदी font का कलाकार version:** Font Studio में कोई भी Devanagari font (pack का या Library में upload किया .ttf) चुनें → "✒ … का कलाकार version बनाओ". 1–7 सेकंड में "<नाम> Kalakar" बनता है (`media/fonts_kalakar/`) और editor/render में भी मिलता है. API: `POST /api/fonts/kalakar {family | library_id}`, `GET /api/fonts/kalakar/{job}`, `GET /api/fonts/kalakar/styles`.
- दोबारा बनाना: `python3 tools/build_kalakar.py [Mayur …]`.

### ✍ English swash (`server/vividora/engine/swash.py`)
हर English अक्षर (a–z, A–Z) के सजावटी रूप — एक अक्षर पर एक: **Entry घुमाव** (शब्द की शुरुआत), **Exit swash** (आख़िरी अक्षर दाएँ घूमकर),
**नीचे loop** (g j p q y के नीचे पूरे शब्द तक), **ऊपर घुमाव** (b d f h k l), **बड़ा loop** (Capital), **Underline** (आख़िरी अक्षर से शब्द के नीचे लहर)।
- सारे कलाकार fonts (Mayur, Rekha, Lekhni, Shahi, Toofan और on-demand वाले) में English swash भी है।
- कोई भी English font (Pacifico, Great Vibes, Dancing Script, Playfair, Poppins…) चुनें → "✍ … का English Swash version बनाओ" → "<नाम> Swash"।
- ⚡ Quick Calligraphy English शब्दों पर भी चलता है; अक्षर पर tap करके रूप चुनें।
- तकनीक: अक्षर के बाद Unicode variation selector (FE00–FE05) + font की cmap 14 table — Chrome, editor और video render (HarfBuzz) सब में एक जैसा।

## AMS fonts के बारे में
India Font ऐप के **AMS fonts** उनकी कंपनी (ArtoMania Studio) के अपने paid fonts हैं, अपनी encoding के साथ — इन्हें Vividora में नहीं डाला जा सकता. उनकी "घूमे हुए सिरे" वाली पहचान यहाँ **सजावटी सिरे** engine से free fonts पर बनती है.
आपके पास कोई खरीदा हुआ **Unicode** font हो तो Library में upload करें (kind: font) — Font Studio में "मेरे fonts" में और editor में दिखेगा.

## Font pack दोबारा बनाना
`tools/build_fontpack.py` — google/fonts के sparse checkout से fonts चुनकर static Regular/Bold बनाता है, Latin + Devanagari में subset करता है और `server/fonts/catalog.json` लिखता है.
