// 🪄 AI Tools — open-source models on the Library's photos and videos. Every run makes a NEW Library item.
// Photo: background हटाओ (IS-Net / BiRefNet), मिटाओ (LaMa), बड़ा करो (Real-ESRGAN) · Video: HD, smooth 60fps, slow-mo (Real-ESRGAN / RIFE)
// Shots: PySceneDetect · GPU (fal.ai, paid): LatentSync lip-sync, TRELLIS.2 image → 3D
import { loadCatalog } from "./fonts.js";

let A = null;
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const PHOTO = ["image", "logo", "sticker", "frame"];
const VIDEO_RE = /\.(mp4|mov|mkv|webm|m4v)(\?|$)/i;

function css() {
  if ($("#ait-css")) return;
  const s = document.createElement("style");
  s.id = "ait-css";
  s.textContent = `
.ait{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(280px,1fr);gap:1rem;align-items:start}
@media(max-width:900px){.ait{grid-template-columns:1fr}}
.ait .sec{border:1px solid var(--line);border-radius:12px;padding:.7rem .8rem;margin-bottom:.6rem;background:var(--panel);min-width:0}
.ait .sec h4{margin:0 0 .45rem;font-size:.92rem}
.ait .tabs{display:flex;gap:.4rem;flex-wrap:wrap;margin-bottom:.6rem}
.ait .tabs button{flex:1;min-width:100px}
.ait .row{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center}
.ait .pick{display:grid;grid-template-columns:repeat(auto-fill,minmax(96px,1fr));gap:.4rem;max-height:300px;overflow:auto}
.ait .pick button{border:2px solid var(--line);border-radius:8px;padding:0;background:var(--panel-2);cursor:pointer;overflow:hidden;font-size:.7rem;color:inherit;text-align:left}
.ait .pick button.on{border-color:var(--amber)}
.ait .pick img,.ait .pick video{display:block;width:100%;aspect-ratio:1;object-fit:cover;background:repeating-conic-gradient(#2a2f3a 0 25%,#353b48 0 50%) 50%/12px 12px}
.ait .pick span{display:block;padding:.15rem .3rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ait .hint{font-size:.78rem;opacity:.75;margin:.35rem 0 0}
.ait .job{border:1px solid var(--line);border-radius:12px;padding:.55rem;background:var(--panel);margin-bottom:.55rem;min-width:0}
.ait .job .meta{display:flex;justify-content:space-between;gap:.4rem;font-size:.78rem;flex-wrap:wrap}
.ait .bar{height:6px;border-radius:4px;background:var(--panel-2);overflow:hidden;margin:.35rem 0}
.ait .bar i{display:block;height:100%;background:var(--amber)}
.ait .res{display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:.4rem;margin-top:.35rem}
.ait .res img,.ait .res video{width:100%;border-radius:8px;display:block;background:repeating-conic-gradient(#2a2f3a 0 25%,#353b48 0 50%) 50%/14px 14px}
.ait .badge{display:inline-block;font-size:.72rem;padding:.05rem .45rem;border-radius:999px;border:1px solid var(--line)}
.ait-brush{position:fixed;inset:0;z-index:80;background:rgba(0,0,0,.82);display:grid;place-items:center;padding:12px}
.ait-brush .box{background:var(--panel);border-radius:12px;padding:.7rem;max-width:min(980px,100%);width:100%}
.ait-brush .stage{position:relative;display:grid;place-items:center;max-height:70vh;overflow:auto}
.ait-brush canvas{max-width:100%;max-height:68vh;touch-action:none;cursor:crosshair}`;
  document.head.appendChild(s);
}

const esc = (s) => A.ctx.esc(s);
const isVideo = (it) => it.kind === "broll" || (it.kind === "music" && VIDEO_RE.test(it.name || ""));

function pick(items, key, empty) {
  if (!items.length) return `<p class="hint">${empty}</p>`;
  return `<div class="pick">${items.map((it) => `<button type="button" data-pick="${key}" data-id="${it.id}" class="${A.s[key] === it.id ? "on" : ""}" title="${esc(it.name)}">${
    isVideo(it) ? `<video src="${it.url}#t=0.5" muted preload="metadata"></video>` : PHOTO.includes(it.kind) ? `<img loading="lazy" src="${it.url}" alt="">` : `<div style="aspect-ratio:1;display:grid;place-items:center;font-size:1.6rem">🎵</div>`}<span>${esc(it.name)}</span></button>`).join("")}</div>`;
}
const chips = (key, opts) => `<div class="row">${opts.map(([v, l]) => `<button type="button" class="chip${String(A.s[key]) === String(v) ? " on" : ""}" data-set="${key}" data-v="${v}">${esc(l)}</button>`).join("")}</div>`;

function formHtml() {
  const s = A.s, st = A.st, lib = A.lib;
  const photos = lib.filter((x) => PHOTO.includes(x.kind));
  const videos = lib.filter(isVideo);
  const audios = lib.filter((x) => ["voice", "sfx", "music"].includes(x.kind) && !VIDEO_RE.test(x.name || ""));
  const vid = st.video || {}, ai = vid.video_ai || {};
  const tab = s.tab;
  const tabs = `<div class="tabs">${[["photo", "📷 Photo"], ["video", "🎬 Video"], ["shots", "✂ Shots"], ["lottie", "✨ Lottie"], ["chart", "📊 Charts"], ["audiogram", "🎧 Audiogram"], ["multicam", "🎥 Multicam"], ["tr", "🔤 अनुवाद"], ["gpu", "☁ GPU models"]].map(([t, l]) => `<button type="button" class="btn${tab === t ? "" : " quiet"}" data-tab="${t}">${l}</button>`).join("")}</div>`;
  if (tab === "photo") return tabs + `
    <div class="sec"><h4>Photo चुनें</h4>${pick(photos, "photo_id", "Library में photo नहीं — Library में upload करें")}</div>
    <div class="sec"><h4>क्या करना है</h4>${chips("pop", [["cutout", "✂ Background हटाओ"], ["erase", "🩹 कुछ मिटाओ"], ["upscale", "🔍 बड़ा / HD करो"]])}
      ${s.pop === "cutout" ? `<div style="margin-top:.45rem">${chips("model", Object.entries(st.photo?.labels || {}))}</div>
        <div class="row" style="margin-top:.4rem;font-size:.85rem"><label class="row"><input type="checkbox" id="ait-bgon" ${s.bgOn ? "checked" : ""}> रंग वाला background</label>${s.bgOn ? `<input type="color" id="ait-bg" value="${s.bg}">` : ""}</div>
        <p class="hint">IS-Net तेज़ है। बालों तक बारीक किनारे चाहिए तो BiRefNet (server पर 8 GB RAM चाहिए)।</p>` : ""}
      ${s.pop === "erase" ? `<p class="hint">"🖌 Brush" दबाकर photo पर जो मिटाना है उस पर रंग भरें — LaMa AI उस जगह को आस-पास से भर देगा (watermark, तार, आदमी, text)।</p>` : ""}
      ${s.pop === "upscale" ? `<div style="margin-top:.45rem">${chips("scale", [[2, "2×"], [4, "4×"]])}</div><p class="hint">Real-ESRGAN (GPU/Vulkan हो तो), वरना Lanczos + sharpen।</p>` : ""}
    </div>
    <div class="row">${s.pop === "erase" ? `<button class="btn" id="ait-brush">🖌 Brush</button>` : ""}<button class="btn primary" id="ait-go">▶ चलाओ</button>${s.mask ? `<span class="badge">✓ mask तैयार</span>` : ""}</div>`;
  if (tab === "video") return tabs + `
    <div class="sec"><h4>Video चुनें</h4>${pick(videos, "video_id", "Library में video नहीं")}</div>
    <div class="sec"><h4>क्या करना है</h4>${chips("vop", Object.entries(st.ops || {}))}
      ${s.vop === "upscale" ? `<div style="margin-top:.45rem">${chips("scale", [[2, "2×"], [4, "4× (4K तक)"]])}</div>` : ""}
      ${s.vop === "slowmo" ? `<div style="margin-top:.45rem">${chips("factor", [[2, "2× धीमा"], [4, "4× धीमा"]])}</div>` : ""}
      ${s.vop === "gif" ? `<div class="row" style="margin-top:.45rem;gap:.6rem;flex-wrap:wrap"><label class="small">कहाँ से (सेकंड) <input type="number" id="ait-gs" min="0" step="0.5" value="${s.gifStart}" style="width:6em"></label><label class="small">कितना लंबा <input type="number" id="ait-gd" min="0.5" max="15" step="0.5" value="${s.gifDur}" style="width:5em"> s (15 तक)</label></div>
        <div style="margin-top:.45rem">${chips("gifW", [[320, "320px (छोटी)"], [480, "480px"], [640, "640px"], [800, "800px"]])}</div><div style="margin-top:.45rem">${chips("gifFps", [[10, "10 fps"], [12, "12 fps"], [15, "15 fps"], [20, "20 fps (smooth, बड़ी file)"]])}</div>
        <p class="hint">WhatsApp / comments / website के लिए हल्की GIF — इसी clip के रंगों का palette बनता है, इसलिए साफ़ दिखती है। Library में Sticker बनकर आएगी।</p>` : `<p class="hint">${(s.vop === "upscale" ? ai.upscale : ai.smooth) ? `✓ AI (${s.vop === "upscale" ? "Real-ESRGAN" : "RIFE"}) GPU पर चलेगा` : `इस server पर GPU (Vulkan) नहीं — ffmpeg का अच्छा तरीका चलेगा (${s.vop === "upscale" ? "Lanczos + sharpen" : "motion-interpolation"})। Windows वाले RX 580 worker पर AI चलता है — docs/ai-tools.md`}</p>`}</div>
    <div class="row"><button class="btn primary" id="ait-go">▶ चलाओ</button></div>`;
  if (tab === "audiogram") { const ag = st.audiogram || { sizes: ["9:16", "1:1", "16:9", "4:5"], styles: {} };
    const src = [...audios, ...videos];
    return tabs + `<div class="sec"><h4>आवाज़ चुनें <span class="small muted">(podcast, voice-over, गाना — या किसी video की आवाज़)</span></h4>${pick(src, "audio_id", "Library में audio नहीं — Library में upload करें या Voice Studio से बनाएँ")}</div>
    <div class="sec"><h4>Cover photo <span class="small muted">(न चुनें = रंग + ♪)</span></h4>${pick(photos, "agImg", "Library में photo नहीं")}${s.agImg ? `<button class="btn small quiet" id="ait-agnoimg" style="margin-top:.3rem">photo हटाओ</button>` : ""}</div>
    <div class="sec"><h4>Text</h4><input id="ait-agt" value="${esc(s.agTitle)}" placeholder="Title — जैसे: मेरा Podcast | Episode 12  (| = नई line)" style="width:100%">
      <input id="ait-ags" value="${esc(s.agSub)}" placeholder="छोटी line — जैसे: प्रशांत महतो के साथ" style="width:100%;margin-top:.4rem"></div>
    <div class="sec"><h4>Size</h4>${chips("agSize", ag.sizes.map((x) => [x, { "9:16": "9:16 Reel/Short", "1:1": "1:1 Post", "16:9": "16:9 YouTube", "4:5": "4:5 Feed" }[x] || x]))}
      <h4 style="margin-top:.6rem">लहर का style</h4>${chips("agStyle", Object.entries(ag.styles))}
      <div class="row" style="margin-top:.6rem;gap:.8rem;flex-wrap:wrap"><label class="small">लहर का रंग <input type="color" id="ait-agc" value="${s.agColor}"></label>${s.agImg ? "" : `<label class="small">background <input type="color" id="ait-agbg" value="${s.agBg}"></label>`}
        <label class="small">कहाँ से (सेकंड) <input type="number" id="ait-agst" min="0" step="1" value="${s.agStart}" style="width:6em"></label><label class="small">कितना लंबा <input type="number" id="ait-agd" min="0" step="1" value="${s.agDur}" style="width:6em" placeholder="पूरा"> s</label></div>
      <label class="chk small" style="margin-top:.5rem"><input type="checkbox" id="ait-agcap" ${s.agCap ? "checked" : ""}> बोले गए शब्द captions में दिखाओ (Whisper — थोड़ा समय ज़्यादा)</label></div>
    <div class="row"><button class="btn primary" id="ait-go">▶ Audiogram बनाओ</button><span class="small muted">10 मिनट तक · बिना पैसे, इसी server पर</span></div>`; }
  if (tab === "multicam") { const sel = s.mcIds;
    return tabs + `<div class="sec"><h4>Cameras चुनें <span class="small muted">(2–4, एक ही बातचीत / podcast के — क्रम = Camera 1, 2…)</span></h4>
      ${videos.filter((x) => x.kind === "broll").length ? `<div class="pick">${videos.filter((x) => x.kind === "broll").map((it) => { const k = sel.indexOf(it.id); return `<button type="button" data-mc="${it.id}" class="${k >= 0 ? "on" : ""}" title="${esc(it.name)}"><video src="${it.url}#t=0.5" muted preload="metadata"></video><span>${k >= 0 ? `<b>Cam ${k + 1}</b> · ` : ""}${esc(it.name)}</span></button>`; }).join("")}</div>` : `<p class="hint">Library में video नहीं — हर camera की file Library में upload करें</p>`}
      <p class="hint">हर camera की अपनी आवाज़ से सब अपने-आप मिल जाते हैं (clap / बोलना काफ़ी है)। जो बोल रहा है, उसी का camera दिखेगा।</p></div>
    ${sel.length >= 2 ? `<div class="sec"><h4>Settings</h4><div class="row" style="gap:.8rem;flex-wrap:wrap">
      <label class="small">Wide camera (दोनों दिखें) <select id="ait-mcw"><option value="">कोई नहीं</option>${sel.map((_, i) => `<option value="${i}" ${String(s.mcWide) === String(i) ? "selected" : ""}>Cam ${i + 1}</option>`).join("")}</select></label>
      <label class="small">आवाज़ <select id="ait-mca"><option value="mix" ${s.mcAudio === "mix" ? "selected" : ""}>सब mics मिलाकर</option>${sel.map((_, i) => `<option value="${i}" ${String(s.mcAudio) === String(i) ? "selected" : ""}>Cam ${i + 1} का mic</option>`).join("")}</select></label>
      <label class="small">कम से कम shot <input type="number" id="ait-mcm" min="1" max="10" step="0.5" value="${s.mcMin}" style="width:4.5em"> s</label>
      ${s.mcWide !== "" ? `<label class="small">हर <input type="number" id="ait-mce" min="0" max="60" step="1" value="${s.mcEvery}" style="width:4em"> s पर wide (0 = नहीं)</label>` : ""}
      <label class="small">Size <select id="ait-mcs">${[["auto", "Cam 1 जैसा"], ["1080p", "1080p"], ["720p", "720p"], ["vertical", "9:16 (बीच से)"]].map(([v, l]) => `<option value="${v}" ${s.mcSize === v ? "selected" : ""}>${l}</option>`).join("")}</select></label></div></div>` : ""}
    <div class="row"><button class="btn primary" id="ait-go" ${sel.length >= 2 ? "" : "disabled"}>▶ Multicam edit बनाओ</button><span class="small muted">30 मिनट तक · बिना पैसे, इसी server पर · फिर Timeline Editor में खोलकर और सुधारें</span></div>`; }
  if (tab === "shots") return tabs + `
    <div class="sec"><h4>लंबा video / reel चुनें</h4>${pick(videos, "video_id", "Library में video नहीं")}</div>
    <div class="sec"><h4>Shots</h4><label class="row" style="font-size:.88rem"><input type="checkbox" id="ait-split" ${s.split ? "checked" : ""}> हर shot को अलग B-roll clip बनाओ</label>
      <p class="hint">PySceneDetect हर camera-cut ढूँढता है। Montage भी अब clips को shot के बीच से नहीं काटता।</p></div>
    <div class="row"><button class="btn primary" id="ait-go">▶ Shots ढूँढो</button></div>`;
  if (tab === "lottie") return tabs + lottieHtml();
  if (tab === "chart") return tabs + chartHtml();
  if (tab === "tr") return tabs + (st.translate?.indictrans
    ? `<div class="sec"><h4>IndicTrans2 — इसी server पर, मुफ़्त</h4>${chips("trDir", [["en-hi", "English → हिंदी"], ["hi-en", "हिंदी → English"]])}
      <textarea id="tr-in" rows="6" style="width:100%;margin-top:.5rem" placeholder="यहाँ text लिखें या paste करें">${esc(s.trIn || "")}</textarea>
      <div class="row" style="margin-top:.4rem"><button class="btn primary" id="tr-go">🔤 अनुवाद करो</button><button class="btn small quiet" id="tr-copy" ${s.trOut ? "" : "disabled"}>Copy</button></div>
      ${s.trOut ? `<div class="sec" style="margin-top:.5rem;white-space:pre-wrap" id="tr-out">${esc(s.trOut)}</div>` : ""}
      <p class="hint">AI4Bharat का IndicTrans2 (MIT)। पहली बार model load होने में 1–2 मिनट।</p></div>`
    : `<div class="sec" style="border-color:var(--amber-line);background:var(--amber-soft)">IndicTrans2 (हिंदी↔English अनुवाद, इसी server पर मुफ़्त) अभी install नहीं है। Server की <code>.env</code> में <b>WITH_INDICTRANS=1</b> लिखकर update करें (image ~2–3 GB बड़ी होगी)। Dubbing में Gemini key न हो तो यही इस्तेमाल होगा।</div>`);
  const cl = st.cloud || {};
  return tabs + `${cl.ready ? "" : `<div class="sec" style="border-color:var(--amber-line);background:var(--amber-soft)">fal.ai key नहीं है — <a href="#/api">API & Keys</a> में <b>FAL_KEY</b> डालें। ये models GPU पर चलते हैं (इस server में GPU नहीं), हर बार थोड़ा पैसा लगता है।</div>`}
    <div class="sec"><h4>${chips("gop", [["sam3", "🎯 Object cutout (SAM 3)"], ["lipsync", "👄 Lip-sync (LatentSync)"], ["extend", "⏩ AI Extend (Wan 2.2)"], ["image3d", "🧊 Image → 3D (TRELLIS.2)"]])}</h4>
    ${s.gop === "lipsync" ? `<p class="hint" style="margin-top:0">चेहरे वाला video + नई आवाज़ → होंठ नई आवाज़ से मिलते हैं (dubbing असली लगे)। ~$${cl.lipsync_usd ?? 0.2} प्रति clip (40 s तक)।</p>
      <h4>Video</h4>${pick(videos.filter((x) => x.kind === "broll"), "video_id", "Library में video नहीं")}<h4 style="margin-top:.6rem">नई आवाज़</h4>${pick(audios, "audio_id", "Library में आवाज़ नहीं — Voice Studio से बनाएँ")}`
    : s.gop === "sam3" ? `<p class="hint" style="margin-top:0">Video में जो चीज़ चाहिए उसका नाम लिखें — SAM 3 (Meta) हर frame में उसे ढूँढकर बाकी सब हटा देता है। नतीजा पारदर्शी clip — editor में किसी भी video के ऊपर रखें (आदमी / गाड़ी / product अलग)। Green screen की ज़रूरत नहीं। ~$${cl.sam3_usd_30s ?? 0.23} प्रति 30 s।</p>
      <h4>Video</h4>${pick(videos.filter((x) => x.kind === "broll"), "video_id", "Library में video नहीं")}
      <h4 style="margin-top:.6rem">क्या काटना है? <span class="small muted">(English में बेहतर; कई हों तो comma)</span></h4>
      <input id="ait-samp" value="${esc(s.samPrompt || "")}" placeholder="जैसे: person   ·   red car   ·   dog, ball   ·   coffee cup" style="width:100%">
      <div class="row" style="margin-top:.5rem;gap:.8rem;flex-wrap:wrap"><label class="small">कहाँ से (s) <input type="number" id="ait-samst" min="0" step="1" value="${s.samStart}" style="width:5em"></label><label class="small">कितना (s, 30 तक) <input type="number" id="ait-samd" min="1" max="30" step="1" value="${s.samDur}" style="width:5em"></label>
        <label class="small">पकड़ <select id="ait-samthr"><option value="0.25" ${s.samThr == 0.25 ? "selected" : ""}>ढीली (ज़्यादा मिले)</option><option value="0.4" ${s.samThr == 0.4 ? "selected" : ""}>सामान्य</option><option value="0.6" ${s.samThr == 0.6 ? "selected" : ""}>सख़्त</option></select></label></div>
      <label class="chk small" style="margin-top:.4rem"><input type="checkbox" id="ait-sambgon" ${s.samBgOn ? "checked" : ""}> पारदर्शी नहीं — पीछे रंग ${s.samBgOn ? `<input type="color" id="ait-sambg" value="${s.samBg}">` : ""}</label>`
    : s.gop === "extend" ? `<p class="hint" style="margin-top:0">Clip जल्दी ख़त्म हो रहा है? उसका आख़िरी frame लेकर AI वही shot ~5 सेकंड और आगे चला देता है (Premiere के “Generative Extend” जैसा) — B-roll या transition के लिए जगह बन जाती है। ~$${cl.extend_usd ?? 0.2} प्रति बार।</p>
      <h4>Video</h4>${pick(videos.filter((x) => x.kind === "broll"), "video_id", "Library में video नहीं")}
      <h4 style="margin-top:.6rem">आगे क्या हो? <span class="small muted">(ख़ाली छोड़ें = वही scene धीरे-धीरे चलता रहे)</span></h4>
      <input id="ait-extp" value="${esc(s.extPrompt || "")}" placeholder="जैसे: camera slowly pushes in, leaves move in the wind" style="width:100%">
      <label class="chk small" style="margin-top:.4rem"><input type="checkbox" id="ait-extjoin" ${s.extJoin !== false ? "checked" : ""}> पूरे clip के साथ जोड़कर दो (नहीं तो सिर्फ़ नया हिस्सा)</label>`
    : `<p class="hint" style="margin-top:0">एक photo से textured 3D model (.glb) — TripoSR से कहीं बेहतर। फिर Blender 3D या 3D Studio में इस्तेमाल करें। ~$${cl.image3d_usd ?? 0.25} प्रति model।</p>${pick(photos, "photo_id", "Library में photo नहीं")}`}</div>
    <div class="row"><button class="btn primary" id="ait-go" ${cl.ready ? "" : "disabled"}>▶ चलाओ</button></div>`;
}

// ---------------------------------------------------------------- ✨ Lottie
const DEVA = /[\u0900-\u097F]/;
let lotLib = null;
function lottieLib() {
  if (window.lottie) return Promise.resolve(window.lottie);
  if (!lotLib) lotLib = new Promise((res, rej) => { const sc = document.createElement("script"); sc.src = "/assets/vendor/lottie.min.js"; sc.onload = () => res(window.lottie); sc.onerror = rej; document.head.appendChild(sc); });
  return lotLib;
}
async function lotData(src) {
  A.lotCache = A.lotCache || {};
  if (!A.lotCache[src]) {
    const url = src.startsWith("starter:") ? `/api/aitools/lottie/starter/${src.slice(8)}` : (A.lot.mine.find((x) => x.id === src) || {}).url;
    const r = await fetch(url, { headers: { authorization: "Bearer " + A.ctx.S.token } });
    if (!r.ok) throw new Error("animation नहीं खुली");
    const buf = await r.arrayBuffer();
    const b = new Uint8Array(buf);
    if (b[0] === 0x50 && b[1] === 0x4b) throw new Error(".lottie (zip) का preview यहाँ नहीं — render करने पर बनेगा");
    A.lotCache[src] = JSON.parse(new TextDecoder().decode(buf));
  }
  return A.lotCache[src];
}
function hsv(r, g, b) { const mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn; let h = 0; if (d) h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4; return [((h * 60) + 360) % 360 / 360, mx ? d / mx : 0, mx]; }
function rgbOf(h, s, v) { const f = (n) => { const k = (n + h * 6) % 6; return v - v * s * Math.max(0, Math.min(k, 4 - k, 1)); }; return [f(5), f(3), f(1)]; }
function customizeJS(anim, o) {
  const a = JSON.parse(JSON.stringify(anim));
  const tls = (a.layers || []).filter((l) => l.ty === 5);
  a.fonts = a.fonts || { list: [] }; a.fonts.list = a.fonts.list || [];
  tls.forEach((l, i) => {
    const doc = l.t.d.k, nw = o.texts?.[i];
    let fam = o.font || (DEVA.test(nw ?? doc[0].s.t) ? "Mukta" : "");
    doc.forEach((kf) => {
      if (nw != null) kf.s.t = String(nw).replace(/\n/g, "\r");
      if (fam) { const nm = "VD-" + fam.replace(/[^A-Za-z0-9]/g, ""); kf.s.f = nm; if (!a.fonts.list.some((f) => f.fName === nm)) a.fonts.list.push({ fName: nm, fFamily: fam, fStyle: "Regular", ascent: 75 }); }
    });
  });
  if (o.tint) {
    const t = o.tint, [th, ts] = hsv(parseInt(t.slice(1, 3), 16) / 255, parseInt(t.slice(3, 5), 16) / 255, parseInt(t.slice(5, 7), 16) / 255);
    const fix = (c) => { const [h, sat, v] = hsv(c[0], c[1], c[2]); if (sat < 0.22) return c; return [...rgbOf(th, Math.min(1, sat * 0.35 + ts * 0.65), v), ...c.slice(3)]; };
    const walk = (n) => { if (Array.isArray(n)) return n.forEach(walk); if (!n || typeof n !== "object") return; if ((n.ty === "fl" || n.ty === "st") && n.c) { if (n.c.a === 1) (n.c.k || []).forEach((kf) => { for (const key of ["s", "e"]) if (Array.isArray(kf[key])) kf[key] = fix(kf[key]); }); else if (Array.isArray(n.c.k)) n.c.k = fix(n.c.k); } Object.values(n).forEach(walk); };
    walk(a.layers); (a.assets || []).forEach((x) => walk(x.layers || []));
  }
  return a;
}
function lottieHtml() {
  const L = A.lot, s = A.s;
  if (!L) return `<p class="hint">लोड हो रहा है…</p>`;
  const tiles = [...L.starter.map((x) => ({ src: "starter:" + x.key, name: x.label })), ...L.mine.map((x) => ({ src: x.id, name: x.name }))];
  const cur = s.lot;
  const fonts = (A.cat?.fonts || []).map((f) => f.family);
  return `<div class="sec"><h4>Animation चुनें <span class="hint">(${L.starter.length} हमारे अपने + आपके uploads)</span></h4>
    <div class="pick ait-lots">${tiles.map((t) => `<button type="button" data-lot="${esc(t.src)}" class="${cur === t.src ? "on" : ""}" title="${esc(t.name)}"><div class="lotp" data-lsrc="${esc(t.src)}" style="aspect-ratio:1;background:repeating-conic-gradient(#2a2f3a 0 25%,#353b48 0 50%) 50%/12px 12px"></div><span>${esc(t.name)}</span></button>`).join("")}</div>
    <div class="row" style="margin-top:.45rem"><label class="btn small">⬆ अपना Lottie (.json / .lottie)<input type="file" accept=".json,.lottie,application/json" id="ait-uplot" hidden></label>
    <a class="small" href="https://lottiefiles.com/free-animations" target="_blank" rel="noopener">LottieFiles पर free animations ↗</a></div></div>
  ${cur ? `<div class="sec"><h4>Preview</h4><div id="ait-lotbig" style="max-width:420px;margin:auto;background:repeating-conic-gradient(#2a2f3a 0 25%,#353b48 0 50%) 50%/16px 16px;border-radius:10px"></div>
    <div id="ait-lottexts" style="margin-top:.5rem;display:grid;gap:.35rem"></div>
    <div class="row" style="margin-top:.45rem;font-size:.85rem">Font <select id="ait-lotfont" style="max-width:220px"><option value="">(जैसा है / हिंदी हो तो Mukta)</option>${fonts.map((f) => `<option ${s.lotFont === f ? "selected" : ""}>${esc(f)}</option>`).join("")}</select>
      <label class="row"><input type="checkbox" id="ait-lottint" ${s.lotTintOn ? "checked" : ""}> रंग बदलो</label>${s.lotTintOn ? `<input type="color" id="ait-lotcol" value="${s.lotTint}">` : ""}</div>
    <div style="margin-top:.45rem">${chips("lotSize", [[512, "512px"], [1080, "1080px"], [1920, "1920px"]])}</div>
    <div style="margin-top:.35rem">${chips("lotLoops", [[1, "1 बार"], [2, "2 बार"], [3, "3 बार"], [5, "5 बार"]])}</div>
    <div style="margin-top:.35rem">${chips("lotSpeed", [[0.5, "धीमा"], [1, "normal"], [1.5, "तेज़"]])}</div>
    <p class="hint">पारदर्शी video (webm) बनकर Library → B-roll में आएगा — editor में किसी भी video के ऊपर लगाएँ।</p></div>
  <div class="row"><button class="btn primary" id="ait-go">▶ Video बनाओ</button></div>` : ""}`;
}
const players = [];
function killPlayers() { while (players.length) { try { players.pop().destroy(); } catch {} } }
async function mountLottie() {
  killPlayers();
  const lottie = await lottieLib().catch(() => null);
  if (!lottie || !A || A.s.tab !== "lottie") return;
  const io = new IntersectionObserver((es) => es.forEach(async (e) => {
    if (!e.isIntersecting || e.target.dataset.on) return;
    e.target.dataset.on = "1";
    try { const d = await lotData(e.target.dataset.lsrc); players.push(lottie.loadAnimation({ container: e.target, renderer: "svg", loop: true, autoplay: true, animationData: customizeJS(d, {}) })); } catch { e.target.textContent = "✨"; }
  }), { root: null });
  $$(".lotp", A.root).forEach((el) => io.observe(el));
  A.lotIO = io;
  const big = $("#ait-lotbig", A.root);
  if (!big || !A.s.lot) return;
  let d;
  try { d = await lotData(A.s.lot); } catch (e) { big.innerHTML = `<p class="hint" style="padding:1rem">${esc(e.message)}</p>`; return; }
  const tl = (d.layers || []).filter((l) => l.ty === 5);
  const box = $("#ait-lottexts", A.root);
  if (box && !box.dataset.done) {
    box.dataset.done = "1";
    box.innerHTML = tl.map((l, i) => `<label class="row" style="font-size:.85rem">${esc(l.nm || "TEXT " + (i + 1))} <input data-lt="${i}" value="${esc(A.s.lotTexts[i] ?? String(l.t.d.k[0].s.t).replace(/\r/g, "\n"))}" style="flex:1;min-width:0"></label>`).join("") || `<p class="hint">इस animation में बदलने वाला text नहीं है।</p>`;
    $$("[data-lt]", box).forEach((inp) => (inp.oninput = () => { A.s.lotTexts[inp.dataset.lt] = inp.value; clearTimeout(A.lotT); A.lotT = setTimeout(bigPreview, 250); }));
  }
  bigPreview();
}
async function bigPreview() {
  const big = $("#ait-lotbig", A?.root || document); if (!big) return;
  const lottie = await lottieLib(), d = await lotData(A.s.lot);
  const o = { texts: A.s.lotTexts, font: A.s.lotFont, tint: A.s.lotTintOn ? A.s.lotTint : "" };
  const fam = [o.font, "Mukta", ...((d.fonts?.list || []).map((f) => f.fFamily))].filter(Boolean);
  await Promise.all(fam.map((f) => document.fonts.load(`40px "${f}"`, "अA").catch(() => {})));
  if (A.big) { try { A.big.destroy(); } catch {} }
  big.innerHTML = "";
  A.big = lottie.loadAnimation({ container: big, renderer: "svg", loop: true, autoplay: true, animationData: customizeJS(d, o) });
}

// ---------------------------------------------------------------- 📊 Charts (Manim)
const CH_EX = {
  BarChart: { title: "भारत के सबसे बड़े राज्य", rows: "राजस्थान, 342\nमध्य प्रदेश, 308\nमहाराष्ट्र, 307\nउत्तर प्रदेश, 240\nगुजरात, 196", suffix: "" },
  LineChart: { title: "Channel के views", rows: "2021, 12000\n2022, 45000\n2023, 38000\n2024, 120000\n2025, 260000", suffix: "" },
  Counter: { title: "हमारा परिवार", value: "100000", label: "subscribers ❤" },
  Timeline: { title: "भारत की यात्रा", rows: "1947, आज़ादी\n1950, संविधान लागू\n1969, ISRO बना\n2023, चंद्रयान-3" },
  Compare: { title: "किसकी आबादी ज़्यादा?", rows: "भारत, 1438\nचीन, 1412", suffix: " करोड़" },
  Donut: { title: "महीने का खर्च", rows: "किराया, 12000\nखाना, 8000\nTravel, 3000\nबचत, 7000", prefix: "₹" },
  Steps: { title: "Channel बढ़ाने के 4 steps", rows: "रोज़ एक Short डालें\nThumbnail पर मेहनत करें\nपहले 5 सेकंड में hook\nComments का जवाब दें" },
};
function chartHtml() {
  const c = A.st.charts || {}, s = A.s, ch = s.ch;
  if (!c.ok) return `<div class="sec" style="border-color:var(--amber-line);background:var(--amber-soft)">Manim इस server पर अभी नहीं है — एक बार update करें (Docker image में अपने-आप आता है)।</div>`;
  const tpls = Object.entries(c.templates || {});
  const fonts = (A.cat?.fonts || []).map((f) => f.family);
  const t = ch.template;
  return `<div class="sec"><h4>Chart का प्रकार</h4>${chips("chT", tpls.map(([k, v]) => [k, v.label]))}<p class="hint">${esc(c.templates?.[t]?.hint || "")}</p></div>
  <div class="sec"><h4>लिखें</h4>
    <div style="display:grid;gap:.4rem">
      <input id="ch-title" placeholder="Title" value="${esc(ch.title)}">
      <input id="ch-sub" placeholder="Subtitle (इकाई, जैसे: हज़ार वर्ग किमी)" value="${esc(ch.subtitle)}">
      ${t === "Counter" ? `<div class="row"><input id="ch-value" placeholder="संख्या" value="${esc(ch.value)}" style="flex:1"><input id="ch-label" placeholder="नीचे का text" value="${esc(ch.label)}" style="flex:2"></div>`
        : `<textarea id="ch-rows" rows="6" placeholder="${t === "Steps" ? "हर line एक step" : t === "Timeline" ? "साल, घटना — हर line" : "label, value — हर line"}">${esc(ch.rows)}</textarea>`}
      ${t !== "Timeline" && t !== "Steps" ? `<div class="row"><input id="ch-prefix" placeholder="आगे (₹)" value="${esc(ch.prefix)}" style="width:6rem"><input id="ch-suffix" placeholder="पीछे (%, करोड़)" value="${esc(ch.suffix)}" style="width:9rem"><input id="ch-source" placeholder="स्रोत (optional)" value="${esc(ch.source)}" style="flex:1;min-width:8rem"></div>` : ""}
    </div></div>
  <div class="sec"><h4>Look</h4>${chips("chTheme", [["dark", "Dark"], ["light", "Light"], ["transparent", "पारदर्शी"]])}
    <div class="row" style="margin-top:.45rem;font-size:.85rem">Accent <input type="color" id="ch-accent" value="${ch.accent}"> Font <select id="ch-font" style="max-width:200px">${fonts.map((f) => `<option ${ch.font === f ? "selected" : ""}>${esc(f)}</option>`).join("")}</select>
      ${t === "BarChart" ? `<label class="row"><input type="checkbox" id="ch-sort" ${ch.sort ? "checked" : ""}> बड़े से छोटा</label>` : ""}</div>
    <div style="margin-top:.45rem">${chips("chSize", [["16:9", "16:9"], ["9:16", "9:16 Reel"], ["1:1", "1:1"]])}</div>
    <div style="margin-top:.35rem">${chips("chDur", [[4, "4 s"], [6, "6 s"], [8, "8 s"], [12, "12 s"]])}</div>
    <p class="hint">Manim (3Blue1Brown वाला engine) — numbers 1,00,000 वाले भारतीय तरीके से। नतीजा Library → B-roll में।</p></div>
  <div class="row"><button class="btn primary" id="ait-go">▶ Chart video बनाओ</button></div>`;
}
function chartFill(tpl) {
  const ex = CH_EX[tpl] || {};
  Object.assign(A.s.ch, { template: tpl, title: ex.title || "", subtitle: "", rows: ex.rows || "", value: ex.value || "", label: ex.label || "", prefix: ex.prefix || "", suffix: ex.suffix || "", source: "" });
}
function chartRead() {
  const ch = A.s.ch, v = (id) => $("#" + id, A.root)?.value;
  for (const [k, id] of [["title", "ch-title"], ["subtitle", "ch-sub"], ["rows", "ch-rows"], ["value", "ch-value"], ["label", "ch-label"], ["prefix", "ch-prefix"], ["suffix", "ch-suffix"], ["source", "ch-source"], ["accent", "ch-accent"], ["font", "ch-font"]]) { const x = v(id); if (x != null) ch[k] = x; }
  const so = $("#ch-sort", A.root); if (so) ch.sort = so.checked;
}

function jobsHtml() {
  const jobs = A.st.jobs || [];
  if (!jobs.length) return `<p class="hint">यहाँ आपके AI काम दिखेंगे। नतीजा Library में नए item की तरह आता है — original वैसा ही रहता है।</p>`;
  const L = { cutout: "✂ Background", erase: "🩹 मिटाया", upscale: "🔍 HD", smooth: "〰 Smooth", slowmo: "🐢 Slow-mo", scenes: "✂ Shots", audiogram: "🎧 Audiogram", multicam: "🎥 Multicam", gif: "🎞 GIF", sam3: "🎯 SAM 3", lipsync: "👄 Lip-sync", extend: "⏩ Extend", image3d: "🧊 3D", lottie: "✨ Lottie", manim: "📊 Chart" };
  return jobs.map((j) => {
    const run = j.status === "queued" || j.status === "running";
    const res = (j.items || []).map((it) => it.kind === "image" ? `<a href="${it.url}" target="_blank"><img src="${it.url}" alt=""></a>` : it.kind === "3d_model" ? `<a class="btn small" href="#/blender3d">🧊 ${esc(it.name)}</a>` : `<video src="${it.url}" controls muted playsinline preload="metadata"></video>`).join("");
    return `<div class="job"><div class="meta"><b>${L[j.op] || j.op} · ${esc(j.source?.name || "")}</b><span>${esc(j.engine || "")}</span></div>
      ${run ? `<div class="bar"><i style="width:${Math.round((j.progress || 0) * 100)}%"></i></div><div class="meta"><span>${j.status === "queued" ? "line में" : esc(j.message || "चल रहा है")}</span><span>${Math.round((j.progress || 0) * 100)}%</span></div>` : ""}
      ${j.status === "failed" ? `<div class="meta" style="color:var(--red,#e5484d)">✗ ${esc(j.error || "नहीं हुआ")}</div>` : ""}
      ${j.op === "scenes" && j.status === "done" ? `<div class="meta"><span>${j.scenes} shots मिले${(j.items || []).length ? ` · ${(j.items || []).length} clips Library में` : ""}</span></div>` : ""}
      ${res ? `<div class="res">${res}</div>` : ""}${j.status === "done" && (j.items || []).length ? `<div class="meta" style="margin-top:.3rem"><span>✓ Library में</span></div>` : ""}</div>`;
  }).join("");
}

function draw() { const f = $("#ait-form", A.root); if (f) { killPlayers(); A.lotIO?.disconnect(); f.innerHTML = formHtml(); bind(); if (A.s.tab === "lottie") mountLottie(); } }
function drawJobs() { const j = $("#ait-jobs", A.root); if (j) j.innerHTML = jobsHtml(); }

function brush() {
  const it = A.lib.find((x) => x.id === A.s.photo_id);
  if (!it) return A.ctx.toast("पहले photo चुनें");
  const ov = document.createElement("div");
  ov.className = "ait-brush";
  ov.innerHTML = `<div class="box"><div class="row" style="justify-content:space-between;margin-bottom:.45rem"><b>🖌 जो मिटाना है उस पर रंग भरें</b><span class="row">Brush <input type="range" min="8" max="120" value="40" id="ait-bs"><button class="btn small quiet" id="ait-clr">साफ़</button><button class="btn small quiet" id="ait-x">✕</button><button class="btn small primary" id="ait-ok">✓ ठीक है</button></span></div><div class="stage"><canvas id="ait-cv"></canvas></div></div>`;
  document.body.appendChild(ov);
  const img = new Image();
  img.crossOrigin = "anonymous";
  img.onload = () => {
    const cv = $("#ait-cv", ov), ctx = cv.getContext("2d");
    cv.width = img.naturalWidth; cv.height = img.naturalHeight;
    const mask = document.createElement("canvas"); mask.width = cv.width; mask.height = cv.height;
    const mc = mask.getContext("2d");
    const redraw = () => { ctx.drawImage(img, 0, 0); ctx.globalAlpha = 0.55; ctx.drawImage(tint, 0, 0); ctx.globalAlpha = 1; };
    const tint = document.createElement("canvas"); tint.width = cv.width; tint.height = cv.height;
    const tc = tint.getContext("2d");
    redraw();
    let down = false;
    const pt = (e) => { const r = cv.getBoundingClientRect(); return [(e.clientX - r.left) * cv.width / r.width, (e.clientY - r.top) * cv.height / r.height]; };
    const dot = (e) => { const [x, y] = pt(e); const bs = +$("#ait-bs", ov).value * cv.width / cv.getBoundingClientRect().width; for (const [c, col] of [[mc, "#fff"], [tc, "#ff2b5e"]]) { c.fillStyle = col; c.beginPath(); c.arc(x, y, bs / 2, 0, 7); c.fill(); } redraw(); };
    cv.onpointerdown = (e) => { down = true; cv.setPointerCapture(e.pointerId); dot(e); };
    cv.onpointermove = (e) => { if (down) dot(e); };
    cv.onpointerup = () => { down = false; };
    $("#ait-clr", ov).onclick = () => { mc.clearRect(0, 0, cv.width, cv.height); tc.clearRect(0, 0, cv.width, cv.height); redraw(); };
    $("#ait-ok", ov).onclick = () => {
      const out = document.createElement("canvas"); out.width = cv.width; out.height = cv.height;
      const oc = out.getContext("2d"); oc.fillStyle = "#000"; oc.fillRect(0, 0, out.width, out.height); oc.drawImage(mask, 0, 0);
      A.s.mask = out.toDataURL("image/png"); ov.remove(); draw();
    };
  };
  img.onerror = () => { A.ctx.toast("photo नहीं खुली"); ov.remove(); };
  img.src = it.url;
  $("#ait-x", ov).onclick = () => ov.remove();
}

function bind() {
  const r = A.root, s = A.s, ctx = A.ctx;
  $$("[data-tab]", r).forEach((b) => (b.onclick = () => { s.tab = b.dataset.tab; draw(); }));
  $$("[data-set]", r).forEach((b) => (b.onclick = () => {
    const k = b.dataset.set, v = b.dataset.v;
    if (k.startsWith("ch")) { chartRead(); if (k === "chT") chartFill(v); else s.ch[{ chTheme: "theme", chSize: "size", chDur: "duration" }[k]] = v; s[k] = v; }
    else s[k] = v;
    draw();
  }));
  $$("[data-pick]", r).forEach((b) => (b.onclick = () => { s[b.dataset.pick] = b.dataset.id; if (b.dataset.pick === "photo_id") s.mask = ""; draw(); }));
  const bgon = $("#ait-bgon", r); if (bgon) bgon.onchange = () => { s.bgOn = bgon.checked; draw(); };
  const bg = $("#ait-bg", r); if (bg) bg.oninput = () => { s.bg = bg.value; };
  const sp = $("#ait-split", r); if (sp) sp.onchange = () => { s.split = sp.checked; };
  const br = $("#ait-brush", r); if (br) br.onclick = brush;
  $$("[data-lot]", r).forEach((b) => (b.onclick = () => { if (s.lot !== b.dataset.lot) { s.lot = b.dataset.lot; s.lotTexts = {}; } draw(); }));
  const lf = $("#ait-lotfont", r); if (lf) lf.onchange = () => { s.lotFont = lf.value; bigPreview(); };
  const lt = $("#ait-lottint", r); if (lt) lt.onchange = () => { s.lotTintOn = lt.checked; draw(); };
  const lc = $("#ait-lotcol", r); if (lc) lc.oninput = () => { s.lotTint = lc.value; clearTimeout(A.lotT); A.lotT = setTimeout(bigPreview, 200); };
  const ul = $("#ait-uplot", r);
  if (ul) ul.onchange = async () => {
    const file = ul.files[0]; if (!file) return;
    try {
      ctx.toast("upload हो रहा है…");
      const res = await fetch(`/api/library?kind=lottie&filename=${encodeURIComponent(file.name.replace(/[^\w.\-]+/g, "_"))}`, { method: "PUT", headers: { authorization: "Bearer " + ctx.S.token, "content-type": "application/octet-stream" }, body: file });
      const d = await res.json(); if (!res.ok) throw new Error(d.error || "upload नहीं हुआ");
      A.lot = await ctx.api("GET", "/aitools/lottie"); s.lot = d.id; s.lotTexts = {}; draw();
    } catch (e) { ctx.toast(e.message); }
  };
  const ti = $("#tr-in", r); if (ti) ti.oninput = () => { s.trIn = ti.value; };
  const bindIn = (sel, key, ev = "oninput", get = (el) => el.value) => { const el = $(sel, r); if (el) el[ev] = () => { s[key] = get(el); }; };
  bindIn("#ait-gs", "gifStart"); bindIn("#ait-gd", "gifDur"); bindIn("#ait-agt", "agTitle"); bindIn("#ait-ags", "agSub"); bindIn("#ait-agc", "agColor"); bindIn("#ait-agbg", "agBg");
  bindIn("#ait-agst", "agStart"); bindIn("#ait-agd", "agDur"); bindIn("#ait-agcap", "agCap", "onchange", (el) => el.checked);
  bindIn("#ait-samp", "samPrompt"); bindIn("#ait-samst", "samStart"); bindIn("#ait-samd", "samDur"); bindIn("#ait-samthr", "samThr", "onchange"); bindIn("#ait-sambg", "samBg");
  const sbo = $("#ait-sambgon", r); if (sbo) sbo.onchange = () => { s.samBgOn = sbo.checked; draw(); };
  $$("[data-mc]", r).forEach((btn) => (btn.onclick = () => { const id = btn.dataset.mc, k = s.mcIds.indexOf(id);
    if (k >= 0) s.mcIds.splice(k, 1); else if (s.mcIds.length < 4) s.mcIds.push(id); else return ctx.toast("4 camera तक");
    if (s.mcWide !== "" && +s.mcWide >= s.mcIds.length) s.mcWide = ""; if (s.mcAudio !== "mix" && +s.mcAudio >= s.mcIds.length) s.mcAudio = "mix"; draw(); }));
  bindIn("#ait-mcw", "mcWide", "onchange"); bindIn("#ait-mca", "mcAudio", "onchange"); bindIn("#ait-mcm", "mcMin"); bindIn("#ait-mce", "mcEvery"); bindIn("#ait-mcs", "mcSize", "onchange");
  const mw = $("#ait-mcw", r); if (mw) mw.onchange = () => { s.mcWide = mw.value; draw(); };
  const ni = $("#ait-agnoimg", r); if (ni) ni.onclick = () => { s.agImg = ""; draw(); };
  const ep = $("#ait-extp", r); if (ep) ep.oninput = () => { s.extPrompt = ep.value; };
  const ej = $("#ait-extjoin", r); if (ej) ej.onchange = () => { s.extJoin = ej.checked; };
  const tg = $("#tr-go", r);
  if (tg) tg.onclick = async () => {
    if (!String(s.trIn || "").trim()) return ctx.toast("पहले text लिखें");
    const [src, dst] = (s.trDir || "en-hi").split("-"); tg.disabled = true; tg.textContent = "⏳ अनुवाद हो रहा है…";
    try { const d = await ctx.api("POST", "/aitools/translate", { text: s.trIn, src, dst }); s.trOut = d.text; draw(); }
    catch (e) { ctx.toast(e.message); tg.disabled = false; tg.textContent = "🔤 अनुवाद करो"; }
  };
  const tc = $("#tr-copy", r); if (tc) tc.onclick = async () => { try { await navigator.clipboard.writeText(s.trOut || ""); ctx.toast("Copy हो गया"); } catch { ctx.toast("Copy नहीं हुआ — text चुनकर Ctrl+C"); } };
  const go = $("#ait-go", r);
  if (go) go.onclick = async () => {
    let path, body;
    if (s.tab === "photo") {
      if (!s.photo_id) return ctx.toast("photo चुनें");
      if (s.pop === "erase" && !s.mask) return ctx.toast("पहले 🖌 Brush से मिटाने की जगह भरें");
      path = "/aitools/photo"; body = { library_id: s.photo_id, op: s.pop, model: s.model, scale: +s.scale, bg: s.bgOn ? s.bg : "", mask: s.pop === "erase" ? s.mask : undefined };
    } else if (s.tab === "video") {
      if (!s.video_id) return ctx.toast("video चुनें");
      path = "/aitools/video"; body = { library_id: s.video_id, op: s.vop, scale: +s.scale, factor: +s.factor, gif_start: +s.gifStart || 0, gif_seconds: +s.gifDur || 4, gif_width: +s.gifW, gif_fps: +s.gifFps };
    } else if (s.tab === "multicam") {
      if (s.mcIds.length < 2) return ctx.toast("कम से कम 2 camera चुनें");
      path = "/aitools/multicam"; body = { library_ids: s.mcIds, wide: s.mcWide === "" ? null : +s.mcWide, audio_from: s.mcAudio === "mix" ? "mix" : +s.mcAudio, min_shot: +s.mcMin || 2, wide_every: +s.mcEvery || 0, size: s.mcSize };
    } else if (s.tab === "audiogram") {
      if (!s.audio_id) return ctx.toast("आवाज़ (audio) चुनें");
      path = "/aitools/audiogram"; body = { library_id: s.audio_id, image_id: s.agImg || null, title: s.agTitle, subtitle: s.agSub, size: s.agSize, style: s.agStyle, color: s.agColor, bg: s.agBg, start: +s.agStart || 0, seconds: +s.agDur || null, captions: s.agCap };
    } else if (s.tab === "shots") {
      if (!s.video_id) return ctx.toast("video चुनें");
      path = "/aitools/scenes"; body = { library_id: s.video_id, split: s.split };
    } else if (s.tab === "chart") {
      chartRead();
      const ch = s.ch;
      const items = String(ch.rows || "").split("\n").map((l) => l.trim()).filter(Boolean).map((l) => {
        const m = l.match(/^(.*?)[,،|:\t]\s*([-\d.,]+)\s*$/);
        if (ch.template === "Timeline") { const [a, ...b] = l.split(/[,|]/); return { label: a.trim(), text: b.join(",").trim() }; }
        if (ch.template === "Steps") return { label: l };
        return m ? { label: m[1].trim(), value: m[2].replace(/,/g, "") } : { label: l, value: 0 };
      });
      path = "/aitools/chart"; body = { template: ch.template, title: ch.title, subtitle: ch.subtitle, items, value: ch.value, label: ch.label, prefix: ch.prefix,
        suffix: ch.suffix, source: ch.source, theme: ch.theme, accent: ch.accent, font: ch.font, size: ch.size, duration: +ch.duration, sort: ch.sort };
    } else if (s.tab === "lottie") {
      if (!s.lot) return ctx.toast("animation चुनें");
      const nm = s.lot.startsWith("starter:") ? (A.lot.starter.find((x) => "starter:" + x.key === s.lot) || {}).label : undefined;
      path = "/aitools/lottie"; body = { source: s.lot, texts: s.lotTexts, font: s.lotFont, tint: s.lotTintOn ? s.lotTint : "", size: +s.lotSize, loops: +s.lotLoops, speed: +s.lotSpeed, name: nm };
    } else if (s.gop === "lipsync") {
      if (!s.video_id || !s.audio_id) return ctx.toast("video और आवाज़ दोनों चुनें");
      path = "/aitools/lipsync"; body = { library_id: s.video_id, audio_id: s.audio_id };
    } else if (s.gop === "sam3") {
      if (!s.video_id) return ctx.toast("video चुनें");
      if (!(s.samPrompt || "").trim()) return ctx.toast("क्या काटना है लिखें — जैसे: person");
      path = "/aitools/sam3"; body = { library_id: s.video_id, prompt: s.samPrompt, start: +s.samStart || 0, seconds: +s.samDur || 30, threshold: +s.samThr, bg: s.samBgOn ? s.samBg : null };
    } else if (s.gop === "extend") {
      if (!s.video_id) return ctx.toast("video चुनें");
      path = "/aitools/extend"; body = { library_id: s.video_id, prompt: s.extPrompt || "", join: s.extJoin !== false };
    } else {
      if (!s.photo_id) return ctx.toast("photo चुनें");
      path = "/aitools/image3d"; body = { library_id: s.photo_id };
    }
    try { const d = await ctx.api("POST", path, body); A.st.jobs = [d.job, ...(A.st.jobs || [])]; drawJobs(); poll(); ctx.toast("▶ शुरू — नतीजा Library में आएगा"); }
    catch (e) { ctx.toast(e.message); }
  };
}

let pollT = 0;
function poll() {
  clearTimeout(pollT);
  if (!A || !(A.st.jobs || []).some((j) => j.status === "queued" || j.status === "running")) return;
  pollT = setTimeout(async () => {
    if (!A) return;
    try {
      const d = await A.ctx.api("GET", "/aitools");
      const fresh = (d.jobs || []).some((j) => j.status === "done" && !(A.st.jobs || []).find((o) => o.id === j.id && o.status === "done"));
      A.st.jobs = d.jobs; drawJobs();
      if (fresh) { A.lib = await A.ctx.api("GET", "/library").catch(() => A.lib); }
    } catch {}
    poll();
  }, 3000);
}

export async function mount(root, ctx) {
  css();
  A = { root, ctx, s: { tab: "photo", pop: "cutout", model: "fast", bgOn: false, bg: "#ffffff", scale: 2, factor: 2, vop: "upscale", mcIds: [], mcWide: "", mcAudio: "mix", mcMin: 2, mcEvery: 0, mcSize: "auto", samPrompt: "", samStart: 0, samDur: 15, samThr: 0.4, samBgOn: false, samBg: "#00b140", gifStart: 0, gifDur: 4, gifW: 480, gifFps: 12, agImg: "", agTitle: "", agSub: "", agSize: "9:16", agStyle: "bars", agColor: "#f5b83d", agBg: "#101418", agStart: 0, agDur: "", agCap: false, split: true, gop: "sam3", photo_id: "", video_id: "", audio_id: "", mask: "", lot: "", lotTexts: {}, lotFont: "", lotTintOn: false, lotTint: "#0a84ff", lotSize: 1080, lotLoops: 1, lotSpeed: 1,
    trDir: "en-hi", trIn: "", trOut: "", chT: "BarChart", chTheme: "dark", chSize: "16:9", chDur: 6, ch: { template: "BarChart", theme: "dark", size: "16:9", duration: 6, accent: "#f5a524", font: "Mukta", sort: false } } };
  chartFill("BarChart");
  root.innerHTML = `<p class="hint">लोड हो रहा है…</p>`;
  const [st, lib, lot, cat] = await Promise.all([ctx.api("GET", "/aitools"), ctx.api("GET", "/library").catch(() => []),
    ctx.api("GET", "/aitools/lottie").catch(() => ({ starter: [], mine: [] })), loadCatalog(ctx.api).catch(() => ({ fonts: [] }))]);
  if (!A) return;
  A.st = st; A.lib = Array.isArray(lib) ? lib : lib.items || []; A.lot = lot; A.cat = cat;
  if (/#\/aitools\/lottie/.test(location.hash)) A.s.tab = "lottie";
  root.innerHTML = `<div class="ait"><div id="ait-form"></div><div><div class="sec"><h4>🪄 नतीजे</h4><p class="hint" style="margin-top:0">सब open-source models — photo वाले इसी server के CPU पर मुफ़्त; ☁ वाले rented GPU पर।</p></div><div id="ait-jobs"></div></div></div>`;
  draw(); drawJobs(); poll();
}

export function unmount() { clearTimeout(pollT); killPlayers(); A?.lotIO?.disconnect(); try { A?.big?.destroy(); } catch {} $(".ait-brush")?.remove(); A = null; }
