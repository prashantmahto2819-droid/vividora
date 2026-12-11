# AI music, गाने और sound effects

सब **नया बनता है** — किसी और का गाना नहीं, इसलिए copyright claim नहीं आता। Library → **🤖 AI music · SFX**, या editor → Audio tab।

## 1. AI music / गाना — ACE-Step 1.5

ACE-Step 1.5 open-source model है (MIT licence, commercial use ठीक): https://github.com/ACE-Step/ACE-Step-1.5

- **Instrumental** — बिना आवाज़ का background music.
- **🎤 गाना** — lyrics और आवाज़ के साथ, 4 मिनट तक. Lyrics खुद लिखें (`[Verse]`, `[Chorus]` टैग अलग line में) या ख़ाली छोड़ें — AI (Gemini/Claude key) topic पर नए lyrics लिख देगा. भाषा चुनें: हिंदी, English, Punjabi, Urdu…
  हिंदी आवाज़ की quality model पर निर्भर है — पहले 30 सेकंड का छोटा गाना बनाकर सुनें.
- **Genre**: Bollywood, Punjabi, Sufi, Desi rap, EDM, Acoustic, Phonk, भजन — mood के साथ मिलकर.

### तीन engine

| Engine | कहाँ चलता है | खर्च | क्या चाहिए |
|---|---|---|---|
| ACE-Step 1.5 (fal.ai) — default | fal.ai | लगभग $0.036 / मिनट | `FAL_KEY` |
| ACE-Step 1.5 — अपना GPU server | आपकी NVIDIA मशीन | free | `ACESTEP_URL` |
| Cassette (पुराना) | fal.ai | $0.02 / मिनट, सिर्फ़ instrumental | `FAL_KEY` |

HP Z440 का RX 580 (AMD) Docker/VM के अंदर ACE-Step नहीं चला पाएगा, इसलिए default fal.ai है. कभी NVIDIA GPU वाली मशीन (8 GB+ VRAM) हो तो:

1. उस मशीन पर: `git clone https://github.com/ACE-Step/ACE-Step-1.5 && cd ACE-Step-1.5` — फिर उसकी README के हिसाब से install करें.
2. API server चलाएँ: `ACESTEP_API_HOST=0.0.0.0 ACESTEP_API_KEY=कोई-लंबा-password` के साथ उसका api server (default port 8001).
3. Vividora की `.env` में: `ACESTEP_URL=http://<उस-मशीन-का-IP>:8001` और `ACESTEP_API_KEY=वही-password`.
4. `docker compose --profile tunnel up -d` — अब engine list में "अपना GPU server (free)" चालू दिखेगा और default वही होगा.

## 2. AI sound effects

लिखें कैसी आवाज़ चाहिए ("cinematic boom hit", "crowd cheering", "dhol drum hit") → नई SFX Library में. ElevenLabs Sound Effects v2 (fal.ai), लगभग $0.002 / सेकंड. **Loop** चुनें तो ऐसी आवाज़ बनेगी जो बार-बार बज सके (बारिश, भीड़, हवा).

## 3. Free music (बिना AI)

Library → Free online खोजें → **ccMixter instrumentals** (CC BY — monetised video में चल सकता है, description में credit ज़रूरी; credit import के साथ item पर save होता है). पहले से: Openverse, Jamendo, Freesound, YouTube Audio Library.
