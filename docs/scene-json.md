# Scene JSON v1 — एक video, एक JSON

Scene JSON एक छोटी, versioned JSON है जो पूरी video बताती है: size, brand, आवाज़/music और scenes की ordered list.
हर render engine (Revideo, Remotion, FFmpeg — देखें [render-engines.md](render-engines.md)) यही JSON पढ़ता है. Phase 2 में
LLM यही JSON लिखेगा, इसलिए keys छोटी और साफ़ रखी गई हैं.

- JSON Schema: [`docs/scene-json.schema.json`](scene-json.schema.json) (draft 2020-12)
- Python: `server/vividora/engine/scenejson.py` — `parse()` → `validate()` → `normalize()` (सिर्फ़ standard library)
- Sample: [`render-service/samples/hindi-motivation-reel.json`](../render-service/samples/hindi-motivation-reel.json) (25 s, 9:16, Hindi kinetic text)

## छोटा उदाहरण

```json
{
  "version": 1,
  "video": { "size": "1080x1920", "fps": 30,
             "brand": { "handle": "@theprashantmahto", "logo": "brand/logo.png",
                        "colors": { "primary": "#FFD400", "bg": "#0B0B0F" },
                        "fonts": { "heading": "Mukta", "body": "Hind" } } },
  "audio": { "voice": "tts/reel-12.wav", "music": "library/music/calm.mp3", "music_volume": 0.25, "duck": true },
  "scenes": [
    { "type": "title_card", "duration": 2.5, "text": "आज की बात", "sub": "पूरा देखना" },
    { "type": "kinetic_text", "duration": 4, "text": "सपने वो नहीं जो हम सोते हुए देखते हैं",
      "words": [{ "w": "सपने", "t": 0.15, "e": true }, { "w": "वो", "t": 0.6 }] },
    { "type": "cta", "duration": 3, "text": "Follow करें", "button": "Follow" }
  ]
}
```

## सबसे ऊपर

| key | ज़रूरी | मतलब |
|---|---|---|
| `version` | हाँ | अभी सिर्फ़ `1` |
| `video` | नहीं | size, fps, brand |
| `audio` | नहीं | voice-over, music, ducking |
| `scenes` | हाँ | 1–60 scenes, इसी क्रम में चलेंगे |

### `video`

| key | default | मान |
|---|---|---|
| `size` | `1080x1920` | `1080x1920` (9:16) या `1920x1080` (16:9). Aliases: `9:16`, `16:9`, `vertical`, `horizontal`, `reel`, `short`, `landscape` |
| `fps` | `30` | 24, 25, 30, 60 (Revideo हमेशा 30 पर बनाता है — warning आती है) |
| `bg` | brand `bg` | पूरे video का पीछे का रंग |
| `brand.name`, `brand.handle` | — | handle नीचे छोटे अक्षरों में पूरी video पर दिखता है |
| `brand.logo` | — | logo file; `brand.logo_pos`: `tl` `tr` (default) `bl` `br` |
| `brand.colors` | `primary #FFD400`, `secondary #FFFFFF`, `accent #FF3B30`, `bg #0B0B0F`, `text #FFFFFF` | `#RGB` या `#RRGGBB` |
| `brand.fonts` | `heading: Mukta`, `body: Hind` | server पर मौजूद: Mukta, Hind, Baloo2, Poppins, NotoSansDevanagari, Inter, Lora — या `.ttf`/`.otf` file |

### `audio`

| key | default | मतलब |
|---|---|---|
| `voice` | — | TTS (VoiceStudio आदि) से बनी voice-over file |
| `voice_volume` | 1.0 | 0–2 |
| `voice_duration` | — | voice की लंबाई (सेकंड). TTS step भरता है; `fit_to_voice` में काम आती है |
| `music` | — | background music (छोटी हो तो loop होती है) |
| `music_volume` | 0.25 | 0–1 |
| `duck` | true | आवाज़ आते ही music दबे (sidechain compressor) |
| `duck_db` | 10 | कितना दबे (0–30) |
| `music_fade_out` | 1.5 | आख़िर में music fade (सेकंड) |
| `fit_to_voice` | true | voice scenes से लंबी हो तो आख़िरी scene बढ़ा दो, ताकि आवाज़ न कटे |

### Files (assets)

हर file एक string है: shared volume पर absolute path (`/media/…`, `/data/…`, `/raw/…`), `/media` से relative path
(`library/music/calm.mp3`), या `http(s)://` URL. `..` और `file://` मना है. Render sidecar सिर्फ़ `ASSET_ROOTS` के अंदर की files पढ़ता है.

## Scene

हर scene में:

| key | मतलब |
|---|---|
| `type` | `kinetic_text`, `title_card`, `image_kenburns`, `video_clip`, `callout`, `chart`, `lower_third`, `cta`, `model3d` |
| `duration` | सेकंड; normalizer 0.5–30 में रखता है. न दें तो type के हिसाब से 2.5–4 s |
| `text` | मुख्य text (kinetic_text, title_card, callout, lower_third, cta में ज़रूरी), max 400 अक्षर |
| `sub` | छोटी दूसरी line (title_card, callout, lower_third, cta) |
| `style` | नीचे देखें |
| `bg` | `color`, `gradient: ["#000000", "#333333"]`, `image`, `video`, `dim` (0–1 काला परदा) |
| `transition` | पिछले scene से आना: `cut`, `fade` (default, पहले scene को छोड़कर), `slide` |
| `id` | मर्ज़ी से; न दें तो `s1`, `s2` … |

Type के हिसाब से:

| type | extra keys | क्या दिखता है |
|---|---|---|
| `kinetic_text` | `words: [{w, t, d?, e?}]` | शब्द अपने समय (`t`, scene की शुरुआत से सेकंड) पर pop होते हैं, बोला जा रहा शब्द highlight रंग में, `e: true` वाला हमेशा highlight. `per_page` शब्द एक साथ. `words` न दें तो text से अपने आप (लंबाई के हिसाब से) बनते हैं |
| `title_card` | — | बड़ा heading + accent line + `sub` |
| `image_kenburns` | `image` (ज़रूरी), `zoom: in/out`, `pan: none/left/right/up/down` | photo पर धीमा zoom/pan, `text` हो तो caption |
| `video_clip` | `video` (ज़रूरी), `start` (s), `mute` (default true) | clip का हिस्सा, cover-fit, `text` हो तो caption |
| `callout` | — | रंगीन box pop होकर आता है |
| `chart` | `chart: {kind: bar/line, labels, values, unit, title}` | bars बढ़ते हैं या line बनती है (1–12 values). FFmpeg engine में नहीं |
| `lower_third` | — | नाम + पद, side से slide होकर |
| `cta` | `button` | heading, sub और धड़कता हुआ button |
| `model3d` | `asset` (.glb, ज़रूरी), `shots` (ज़रूरी, 1–12), `background`, `lighting`, `frame` | 3D model पर camera चलता है, हर shot में हिस्से पर dot + leader line + label (callout); `text`/`words` नीचे captions. पूरा guide: [product-3d.md](product-3d.md) |

#### `model3d`

```json
{"type": "model3d", "asset": "ws_x/library/3d_model/crane.glb", "text": "दो girder पूरा भार उठाते हैं",
 "background": "industrial", "lighting": "studio", "frame": {"center": [0, 3, 0], "radius": 6.2},
 "shots": [{"part": "Bridge Girders", "shot": "slide", "duration": 4.5,
            "focus": [0, 3.3, 0], "extent": [10, 0.6, 1.8], "radius": 5.1,
            "callout": {"text": "BRIDGE GIRDERS", "anchor": [2, 3.6, -0.7], "anchor2d": [0.46, 0.41], "side": "auto"},
            "image": "ws_x/library/image/girders.png"}]}
```

| key | मतलब |
|---|---|
| `shots[].shot` | `orbit` (चारों ओर), `push_in` (पास जाना), `slide` (लंबे हिस्से के साथ चलना), `top_down` (ऊपर से), `static` |
| `shots[].duration` | सेकंड; normalizer shots को scene की लंबाई में फैला/सिकोड़ देता है और हर shot का `at` लिखता है |
| `focus` / `extent` / `radius` | हिस्से का bounding box (model के अपने units, glTF Y-up) — camera की दूरी इसी से |
| `callout.anchor` | label की line model पर कहाँ लगे (3D point); `anchor2d` = snapshot में वही जगह (0–1) |
| `image` | parts editor की snapshot PNG — 3D renderer न हो तो FFmpeg इसी पर zoom + callout बनाता है |
| `background` | `studio_dark` (default), `industrial`, `plain` या `#RRGGBB`; `lighting`: `studio`, `soft`, `dramatic`, `industrial` |

### `style`

| key | default | मान |
|---|---|---|
| `anim` | kinetic/cta/callout: `pop`, बाकी: `fade` | `pop`, `fade`, `slide_up`, `typewriter`, `zoom`, `none` |
| `position` | ज़्यादातर `center`; lower_third/caption `bottom`; callout `top` | `top`, `center`, `bottom` |
| `size` | title_card `xl`, kinetic/cta `l`, बाकी `m` | `s` `m` `l` `xl` (छोटी side का 5 / 7 / 9 / 12 %) |
| `color` | brand `text` | text का रंग |
| `highlight` | brand `primary` | highlight / box / button का रंग |
| `align` | lower_third `left`, बाकी `center` | `left`, `center`, `right` |
| `per_page` | 9:16 पर 3, 16:9 पर 5 | kinetic_text: एक बार में कितने शब्द (1–8) |
| `box` | callout/lower_third: true | text के पीछे box |
| `font` | title/cta/kinetic: brand heading, बाकी body | font family या `.ttf` |

## Normalizer क्या करता है

`scenejson.normalize(doc, voice_duration=None)` — पहले validate (गलती हो तो `SceneError`, सारी गलतियाँ हिंदी + English में,
जैसे `scenes[2].duration: संख्या होनी चाहिए (must be a number)`), फिर:

1. हर default भरता है; brand के रंग/fonts हर scene की `style` में उतार देता है (`font_px` pixel में).
2. रंग `#RRGGBB` (बड़े अक्षर) में; size aliases → `1080x1920` / `1920x1080`, साथ में `video.w`, `video.h`.
3. Scene की लंबाई 0.5–30 s; किसी शब्द का समय scene से बाहर हो तो scene उतना बढ़ता है.
4. `kinetic_text` (और text वाले `model3d` captions) के शब्द: समय के क्रम में, हर शब्द का `d` (अगले शब्द तक) और `p` (page नंबर).
5. `fit_to_voice`: voice scenes से लंबी हो तो आख़िरी scene बढ़ता है.
6. कुल लंबाई ज़्यादा से ज़्यादा 180 s — उसके बाद के scenes हटते हैं, बीच वाला छोटा होता है.
7. हर scene का absolute start `at` और कुल `video.duration`; `model3d` के shots scene भर में फैलते हैं (`shots[].at`).

Normalize दो बार करने पर वही JSON मिलता है. Unknown keys error नहीं, warning हैं (छोड़ दी जाती हैं) — LLM की छोटी-मोटी
गलती से render नहीं रुकता.

```python
from vividora.engine import scenejson, renderers
doc, warnings = scenejson.prepare(llm_text, voice_duration=24.3)    # parse + check + normalize
res = renderers.render_scene(llm_text, "/media/out/reel.mp4", user=user, on_progress=cb)
```

## LLM के लिए नियम (Phase 2 prompt में डालें)

- सिर्फ़ JSON लौटाओ, `version: 1`, ऊपर की keys के अलावा कुछ नहीं.
- 9:16 reel: 5–9 scenes, कुल 20–45 s; kinetic_text में 3 शब्द प्रति page.
- `words[].t` scene की शुरुआत से सेकंड में; जो ज़रूरी शब्द हैं उन पर `"e": true`.
- Files सिर्फ़ वही paths जो prompt में दिए गए हों; नए path मत बनाओ.
- रंग `#RRGGBB`. `chart.values` संख्याएँ, `labels` उतने ही.
