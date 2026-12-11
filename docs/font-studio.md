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
Free OFL fonts (Tillana, Amita, Kalam, Rozha One, Yatra One) में हर पाई वाले अक्षर के 4 सजावटी रूप और शिरोरेखा का घुमाव जोड़कर बने हैं (`tools/build_kalakar.py`):
- **अपने-आप:** हर शब्द का आख़िरी अक्षर (त, म, ा, ी, प्र, क्ष…) दाएँ swash के साथ; Font Studio हर line के पहले अक्षर पर शिरोरेखा घुमाव लगाता है (switch से बंद).
- **अक्षर पर सजावट:** Font Studio → Design → कलाकार font चुनें → किसी अक्षर पर tap → लंबी पूँछ / Loop / दाएँ swash / लटकन / शिरोरेखा घुमाव / सादा.
  यह अक्षर के आख़िर में एक अदृश्य निशान (Vedic चिह्न U+1CD0…1CD6) जोड़ता है; कलाकार font उसे देखकर वही रूप बनाता है — browser, editor और video render तीनों में एक जैसा.
- पाई वाले अक्षरों पर ही पूँछ बनती है; र ट ड द ह जैसे बिना पाई वाले अक्षरों पर नहीं.

## AMS fonts के बारे में
India Font ऐप के **AMS fonts** उनकी कंपनी (ArtoMania Studio) के अपने paid fonts हैं, अपनी encoding के साथ — इन्हें Vividora में नहीं डाला जा सकता. उनकी "घूमे हुए सिरे" वाली पहचान यहाँ **सजावटी सिरे** engine से free fonts पर बनती है.
आपके पास कोई खरीदा हुआ **Unicode** font हो तो Library में upload करें (kind: font) — Font Studio में "मेरे fonts" में और editor में दिखेगा.

## Font pack दोबारा बनाना
`tools/build_fontpack.py` — google/fonts के sparse checkout से fonts चुनकर static Regular/Bold बनाता है, Latin + Devanagari में subset करता है और `server/fonts/catalog.json` लिखता है.
