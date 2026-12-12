// 🪄 AI Tools — open-source models on the Library's photos and videos. Every run makes a NEW Library item.
// Photo: background हटाओ (IS-Net / BiRefNet), मिटाओ (LaMa), बड़ा करो (Real-ESRGAN) · Video: HD, smooth 60fps, slow-mo (Real-ESRGAN / RIFE)
// Shots: PySceneDetect · GPU (fal.ai, paid): LatentSync lip-sync, TRELLIS.2 image → 3D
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
  const tabs = `<div class="tabs">${[["photo", "📷 Photo"], ["video", "🎬 Video"], ["shots", "✂ Shots"], ["gpu", "☁ GPU models"]].map(([t, l]) => `<button type="button" class="btn${tab === t ? "" : " quiet"}" data-tab="${t}">${l}</button>`).join("")}</div>`;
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
      <p class="hint">${(s.vop === "upscale" ? ai.upscale : ai.smooth) ? `✓ AI (${s.vop === "upscale" ? "Real-ESRGAN" : "RIFE"}) GPU पर चलेगा` : `इस server पर GPU (Vulkan) नहीं — ffmpeg का अच्छा तरीका चलेगा (${s.vop === "upscale" ? "Lanczos + sharpen" : "motion-interpolation"})। Windows वाले RX 580 worker पर AI चलता है — docs/ai-tools.md`}</p></div>
    <div class="row"><button class="btn primary" id="ait-go">▶ चलाओ</button></div>`;
  if (tab === "shots") return tabs + `
    <div class="sec"><h4>लंबा video / reel चुनें</h4>${pick(videos, "video_id", "Library में video नहीं")}</div>
    <div class="sec"><h4>Shots</h4><label class="row" style="font-size:.88rem"><input type="checkbox" id="ait-split" ${s.split ? "checked" : ""}> हर shot को अलग B-roll clip बनाओ</label>
      <p class="hint">PySceneDetect हर camera-cut ढूँढता है। Montage भी अब clips को shot के बीच से नहीं काटता।</p></div>
    <div class="row"><button class="btn primary" id="ait-go">▶ Shots ढूँढो</button></div>`;
  const cl = st.cloud || {};
  return tabs + `${cl.ready ? "" : `<div class="sec" style="border-color:var(--amber-line);background:var(--amber-soft)">fal.ai key नहीं है — <a href="#/api">API & Keys</a> में <b>FAL_KEY</b> डालें। ये models GPU पर चलते हैं (इस server में GPU नहीं), हर बार थोड़ा पैसा लगता है।</div>`}
    <div class="sec"><h4>${chips("gop", [["lipsync", "👄 Lip-sync (LatentSync)"], ["image3d", "🧊 Image → 3D (TRELLIS.2)"]])}</h4>
    ${s.gop === "lipsync" ? `<p class="hint" style="margin-top:0">चेहरे वाला video + नई आवाज़ → होंठ नई आवाज़ से मिलते हैं (dubbing असली लगे)। ~$${cl.lipsync_usd ?? 0.2} प्रति clip (40 s तक)।</p>
      <h4>Video</h4>${pick(videos.filter((x) => x.kind === "broll"), "video_id", "Library में video नहीं")}<h4 style="margin-top:.6rem">नई आवाज़</h4>${pick(audios, "audio_id", "Library में आवाज़ नहीं — Voice Studio से बनाएँ")}`
    : `<p class="hint" style="margin-top:0">एक photo से textured 3D model (.glb) — TripoSR से कहीं बेहतर। फिर Blender 3D या 3D Studio में इस्तेमाल करें। ~$${cl.image3d_usd ?? 0.25} प्रति model।</p>${pick(photos, "photo_id", "Library में photo नहीं")}`}</div>
    <div class="row"><button class="btn primary" id="ait-go" ${cl.ready ? "" : "disabled"}>▶ चलाओ</button></div>`;
}

function jobsHtml() {
  const jobs = A.st.jobs || [];
  if (!jobs.length) return `<p class="hint">यहाँ आपके AI काम दिखेंगे। नतीजा Library में नए item की तरह आता है — original वैसा ही रहता है।</p>`;
  const L = { cutout: "✂ Background", erase: "🩹 मिटाया", upscale: "🔍 HD", smooth: "〰 Smooth", slowmo: "🐢 Slow-mo", scenes: "✂ Shots", lipsync: "👄 Lip-sync", image3d: "🧊 3D" };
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

function draw() { const f = $("#ait-form", A.root); if (f) { f.innerHTML = formHtml(); bind(); } }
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
  $$("[data-set]", r).forEach((b) => (b.onclick = () => { s[b.dataset.set] = b.dataset.v; draw(); }));
  $$("[data-pick]", r).forEach((b) => (b.onclick = () => { s[b.dataset.pick] = b.dataset.id; if (b.dataset.pick === "photo_id") s.mask = ""; draw(); }));
  const bgon = $("#ait-bgon", r); if (bgon) bgon.onchange = () => { s.bgOn = bgon.checked; draw(); };
  const bg = $("#ait-bg", r); if (bg) bg.oninput = () => { s.bg = bg.value; };
  const sp = $("#ait-split", r); if (sp) sp.onchange = () => { s.split = sp.checked; };
  const br = $("#ait-brush", r); if (br) br.onclick = brush;
  const go = $("#ait-go", r);
  if (go) go.onclick = async () => {
    let path, body;
    if (s.tab === "photo") {
      if (!s.photo_id) return ctx.toast("photo चुनें");
      if (s.pop === "erase" && !s.mask) return ctx.toast("पहले 🖌 Brush से मिटाने की जगह भरें");
      path = "/aitools/photo"; body = { library_id: s.photo_id, op: s.pop, model: s.model, scale: +s.scale, bg: s.bgOn ? s.bg : "", mask: s.pop === "erase" ? s.mask : undefined };
    } else if (s.tab === "video") {
      if (!s.video_id) return ctx.toast("video चुनें");
      path = "/aitools/video"; body = { library_id: s.video_id, op: s.vop, scale: +s.scale, factor: +s.factor };
    } else if (s.tab === "shots") {
      if (!s.video_id) return ctx.toast("video चुनें");
      path = "/aitools/scenes"; body = { library_id: s.video_id, split: s.split };
    } else if (s.gop === "lipsync") {
      if (!s.video_id || !s.audio_id) return ctx.toast("video और आवाज़ दोनों चुनें");
      path = "/aitools/lipsync"; body = { library_id: s.video_id, audio_id: s.audio_id };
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
  A = { root, ctx, s: { tab: "photo", pop: "cutout", model: "fast", bgOn: false, bg: "#ffffff", scale: 2, factor: 2, vop: "upscale", split: true, gop: "lipsync", photo_id: "", video_id: "", audio_id: "", mask: "" } };
  root.innerHTML = `<p class="hint">लोड हो रहा है…</p>`;
  const [st, lib] = await Promise.all([ctx.api("GET", "/aitools"), ctx.api("GET", "/library").catch(() => [])]);
  if (!A) return;
  A.st = st; A.lib = Array.isArray(lib) ? lib : lib.items || [];
  root.innerHTML = `<div class="ait"><div id="ait-form"></div><div><div class="sec"><h4>🪄 नतीजे</h4><p class="hint" style="margin-top:0">सब open-source models — photo वाले इसी server के CPU पर मुफ़्त; ☁ वाले rented GPU पर।</p></div><div id="ait-jobs"></div></div></div>`;
  draw(); drawJobs(); poll();
}

export function unmount() { clearTimeout(pollT); $(".ait-brush")?.remove(); A = null; }
