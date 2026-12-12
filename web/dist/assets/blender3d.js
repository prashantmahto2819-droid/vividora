// 🧊 Blender 3D — ray-traced 3D titles (Hindi + English, any font incl. Kalakar), logos and model showcases.
// The worker runs Blender on the server (engine/blender3d); the finished video / photo lands in the Library.
import { loadCatalog, quickCalligraphy, stripMarks } from "./fonts.js";

let B = null;
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const COLOR_MATS = new Set(["plastic", "clay", "candy", "royal", "glass", "neon"]);
const ANIM_IC = { spin_in: "🌀", rise: "⬆", drop_letters: "⬇", flip_letters: "🔄", shine: "✨", zoom: "🔍", orbit: "🎥", swing: "〰", turntable: "♻", static: "⏸" };
const BG_IC = { transparent: "▦", studio: "⬜", dark: "⬛", color: "🎨", gradient: "🌈", image: "🖼" };
const SIZE_LBL = { "16:9": "16:9 YouTube", "9:16": "9:16 Reel/Short", "1:1": "1:1 Post", "4:5": "4:5 Feed" };
const RES = { 480: "480p (जल्दी)", 720: "720p", 1080: "1080p" };
const LOOKS = [ // one-tap starting points
  ["शाही सोना", { material: "gold", anim: "spin_in", bg: "dark", font: "Vividora Shahi" }],
  ["Neon रात", { material: "neon", color1: "#ff2bd6", anim: "flip_letters", bg: "dark", font: "Vividora Mayur" }],
  ["शुभ विवाह", { material: "marble", anim: "rise", bg: "gradient", bg_color: "#6b1530", bg_color2: "#1a0610", font: "Vividora Rekha" }],
  ["Chrome Sale", { material: "chrome", anim: "shine", bg: "gradient", bg_color: "#1b2a6b", bg_color2: "#05070f", font: "Poppins" }],
  ["काँच", { material: "glass", color1: "#cfe8ff", anim: "turntable", bg: "studio", font: "Vividora Toofan" }],
  ["Candy", { material: "candy", color1: "#ff5fa2", color2: "#ffffff", anim: "drop_letters", bg: "color", bg_color: "#ffe1ef", font: "Vividora Lekhni" }],
];

function css() {
  if ($("#b3-css")) return;
  const s = document.createElement("style");
  s.id = "b3-css";
  s.textContent = `
.b3{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(300px,1fr);gap:1rem;align-items:start}
@media(max-width:900px){.b3{grid-template-columns:1fr}}
.b3 .sec{border:1px solid var(--line);border-radius:12px;padding:.7rem .8rem;margin-bottom:.6rem;background:var(--panel);min-width:0}
.b3 .sec h4{margin:0 0 .5rem;font-size:.92rem}
.b3 .row{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center}
.b3 .chip{font-size:.82rem}
.b3 .tabs{display:flex;gap:.4rem;margin-bottom:.6rem;flex-wrap:wrap}
.b3 .tabs button{flex:1;min-width:110px}
.b3 textarea{width:100%;min-height:64px;font-size:1.3rem;box-sizing:border-box}
.b3 .fprev{font-size:2.4rem;line-height:1.5;padding:.3rem .6rem;border-radius:10px;background:var(--panel-2);overflow:hidden;white-space:pre-wrap;word-break:break-word;min-height:3.6rem}
.b3 .mats{display:grid;grid-template-columns:repeat(auto-fill,minmax(112px,1fr));gap:.45rem}
.b3 .mat{border:2px solid transparent;border-radius:10px;overflow:hidden;cursor:pointer;background:#111;padding:0;color:#fff;text-align:left;font-size:.74rem}
.b3 .mat img{display:block;width:100%;aspect-ratio:16/9;object-fit:cover}
.b3 .mat span{display:block;padding:.2rem .35rem}
.b3 .mat.on{border-color:var(--amber)}
.b3 .pick{display:grid;grid-template-columns:repeat(auto-fill,minmax(92px,1fr));gap:.4rem;max-height:230px;overflow:auto}
.b3 .pick button{border:2px solid var(--line);border-radius:8px;padding:0;background:var(--panel-2);cursor:pointer;overflow:hidden;font-size:.7rem;color:inherit}
.b3 .pick button.on{border-color:var(--amber)}
.b3 .pick img{display:block;width:100%;aspect-ratio:1;object-fit:contain;background:repeating-conic-gradient(#2a2f3a 0 25%,#353b48 0 50%) 50%/12px 12px}
.b3 .pick span{display:block;padding:.15rem .25rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.b3 label.sl{display:grid;grid-template-columns:7.5rem 1fr 3rem;gap:.4rem;align-items:center;font-size:.82rem;margin:.2rem 0}
.b3 .go{display:flex;gap:.5rem;flex-wrap:wrap;align-items:center}
.b3 .est{font-size:.82rem;opacity:.8}
.b3 .jobs{display:grid;gap:.6rem}
.b3 .job{border:1px solid var(--line);border-radius:12px;padding:.55rem;background:var(--panel);min-width:0}
.b3 .job .bar{height:6px;border-radius:4px;background:var(--panel-2);overflow:hidden;margin:.35rem 0}
.b3 .job .bar i{display:block;height:100%;background:var(--amber)}
.b3 .job img,.b3 .job video{width:100%;border-radius:8px;background:repeating-conic-gradient(#2a2f3a 0 25%,#353b48 0 50%) 50%/16px 16px;display:block}
.b3 .job .meta{display:flex;justify-content:space-between;gap:.4rem;font-size:.78rem;opacity:.85;flex-wrap:wrap}
.b3 .warn{border:1px solid var(--amber-line);background:var(--amber-soft);border-radius:10px;padding:.6rem .8rem;margin-bottom:.6rem;font-size:.88rem}
.b3 .hint{font-size:.78rem;opacity:.75;margin:.3rem 0 0}`;
  document.head.appendChild(s);
}

const chips = (key, opts, labels, icons = {}) => `<div class="row">${opts.map((o) => `<button type="button" class="chip${B.s[key] === o ? " on" : ""}" data-set="${key}" data-v="${o}">${icons[o] ? icons[o] + " " : ""}${B.ctx.esc(labels[o] || o)}</button>`).join("")}</div>`;
const slider = (key, label, min, max, step, fmt = (v) => v) => `<label class="sl">${label}<input type="range" min="${min}" max="${max}" step="${step}" value="${B.s[key]}" data-num="${key}"><b data-out="${key}">${fmt(B.s[key])}</b></label>`;

function fontOptions() {
  const cat = B.cat?.fonts || [];
  const kal = cat.filter((f) => f.kalakar), hi = cat.filter((f) => !f.kalakar && f.script === "hi"), en = cat.filter((f) => !f.kalakar && f.script !== "hi");
  const o = (f) => `<option value="${B.ctx.esc(f.family)}"${B.s.font === f.family && !B.s.font_library_id ? " selected" : ""}>${B.ctx.esc(f.family)}</option>`;
  const own = (B.cat?.own || []).map((f) => `<option value="lib:${f.id}"${B.s.font_library_id === f.id ? " selected" : ""}>${B.ctx.esc(f.family)}</option>`).join("");
  return `${kal.length ? `<optgroup label="✒ कलाकार (swash)">${kal.map(o).join("")}</optgroup>` : ""}<optgroup label="हिंदी">${hi.map(o).join("")}</optgroup><optgroup label="English">${en.map(o).join("")}</optgroup>${own ? `<optgroup label="मेरे fonts">${own}</optgroup>` : ""}`;
}

function pickGrid(items, key, empty) {
  if (!items.length) return `<p class="hint">${empty}</p>`;
  return `<div class="pick">${items.map((it) => `<button type="button" data-pick="${key}" data-id="${it.id}" class="${B.s[key] === it.id ? "on" : ""}" title="${B.ctx.esc(it.name)}">${it.thumb ? `<img loading="lazy" src="${it.thumb}" alt="">` : `<div style="aspect-ratio:1;display:grid;place-items:center;font-size:1.8rem">🧊</div>`}<span>${B.ctx.esc(it.name)}</span></button>`).join("")}</div>`;
}

function formHtml() {
  const s = B.s, st = B.st || {}, esc = B.ctx.esc;
  const kal = (B.cat?.fonts || []).find((f) => f.family === s.font)?.kalakar;
  const imgs = (B.lib || []).filter((x) => ["image", "logo", "sticker"].includes(x.kind) && !/\.svg$/i.test(x.name || "")).map((x) => ({ id: x.id, name: x.name, thumb: x.url }));
  const bgImgs = (B.lib || []).filter((x) => ["image", "frame"].includes(x.kind)).map((x) => ({ id: x.id, name: x.name, thumb: x.url }));
  const models = (B.models || []).map((x) => ({ id: x.id, name: x.name, thumb: x.thumb || x.preview || "" }));
  const mats = Object.entries(st.materials || {});
  return `
  <div class="tabs">${[["text", "✍ 3D Text"], ["logo", "🏷 Logo → 3D"], ["model", "📦 3D Model"]].map(([m, l]) => `<button type="button" class="btn${s.mode === m ? "" : " quiet"}" data-mode="${m}">${l}</button>`).join("")}</div>
  ${s.mode === "text" ? `<div class="sec"><h4>Text</h4>
    <textarea id="b3-text" rows="2" placeholder="जैसे: जय श्री राम / Vividora">${esc(s.text)}</textarea>
    <div class="row" style="margin:.4rem 0"><select id="b3-font" style="flex:1;min-width:0">${fontOptions()}</select>
      ${kal ? `<button type="button" class="btn small" id="b3-kq" title="कलाकार font की पूँछ, शिरोरेखा, बिंदी — 3D में भी आती हैं">⚡ कलाकार सजावट</button><button type="button" class="btn small quiet" id="b3-kplain">सादा</button>` : ""}</div>
    <div class="fprev" id="b3-fprev" style="font-family:'${esc(s.font)}',sans-serif">${esc(s.text) || "&nbsp;"}</div>
    <p class="hint">${kal ? "Font Studio में सजाया text यहाँ paste करें — उसकी सजावट 3D में भी बनेगी." : "हिंदी के संयुक्ताक्षर और मात्राएँ सही जुड़कर 3D बनते हैं."}</p></div>`
  : s.mode === "logo" ? `<div class="sec"><h4>Logo (Library की photo)</h4>${pickGrid(imgs, "logo_library_id", "Library में अभी कोई photo नहीं — नीचे upload करें")}
    <div class="row" style="margin-top:.5rem"><label class="btn small">⬆ Logo upload<input type="file" accept="image/png,image/webp,image/jpeg" id="b3-uplogo" hidden></label>
    <label class="row" style="font-size:.85rem"><input type="checkbox" id="b3-own" ${s.own_colors ? "checked" : ""}> logo के अपने रंग</label></div>
    <p class="hint">Transparent PNG सबसे अच्छा। सादे background वाली JPG भी चलती है। "अपने रंग" बंद करें तो पूरा logo चुने हुए material (जैसे सोना) में उभरा हुआ बनता है।</p></div>`
  : `<div class="sec"><h4>3D model (.glb)</h4>${pickGrid(models, "model_library_id", "अभी कोई model नहीं — Image → 3D से बनाएँ या .glb upload करें")}
    <div class="row" style="margin-top:.5rem"><label class="btn small">⬆ .glb upload<input type="file" accept=".glb,model/gltf-binary" id="b3-upglb" hidden></label><a class="btn small quiet" href="#/image3d">🖼 Image → 3D</a></div></div>`}
  <div class="sec"><h4>Look — material</h4>
    <div class="row" style="margin-bottom:.45rem">${LOOKS.map(([n], i) => `<button type="button" class="chip" data-look="${i}">✨ ${esc(n)}</button>`).join("")}</div>
    <div class="mats">${s.mode === "model" ? `<button type="button" class="mat${s.material === "keep" ? " on" : ""}" data-mat="keep"><div style="aspect-ratio:16/9;display:grid;place-items:center;font-size:1.6rem">🎨</div><span>model के अपने रंग</span></button>` : ""}
      ${mats.map(([k, l]) => `<button type="button" class="mat${s.material === k ? " on" : ""}" data-mat="${k}"><img loading="lazy" src="/assets/blender/${k}.webp" alt=""><span>${esc(l)}</span></button>`).join("")}</div>
    ${COLOR_MATS.has(s.material) ? `<div class="row" style="margin-top:.5rem;font-size:.85rem">सामने का रंग <input type="color" data-col="color1" value="${s.color1 || "#e8322f"}">${["plastic", "clay", "candy", "neon"].includes(s.material) ? ` किनारे का रंग <input type="color" data-col="color2" value="${s.color2 || "#7a1d1c"}">` : ""}</div>` : ""}
    ${s.mode !== "model" ? `${slider("depth", "मोटाई", 0.04, 0.5, 0.01)}${slider("bevel", "किनारा गोल", 0, 0.03, 0.002)}` : ""}</div>
  <div class="sec"><h4>Animation</h4>${chips("anim", Object.keys(st.anims || {}), st.anims || {}, ANIM_IC)}</div>
  <div class="sec"><h4>Background</h4>${chips("bg", Object.keys(st.backgrounds || {}), st.backgrounds || {}, BG_IC)}
    ${["color", "gradient", "studio", "dark"].includes(s.bg) ? `<div class="row" style="margin-top:.45rem;font-size:.85rem">रंग <input type="color" data-col="bg_color" value="${s.bg_color || (s.bg === "studio" ? "#b9bec7" : s.bg === "dark" ? "#0d0f14" : "#1b2a6b")}">${s.bg === "gradient" ? ` बाहर का रंग <input type="color" data-col="bg_color2" value="${s.bg_color2 || "#0a0d1a"}">` : ""}</div>` : ""}
    ${s.bg === "image" ? pickGrid(bgImgs, "bg_library_id", "Library में photo नहीं") : ""}
    ${s.bg === "transparent" ? `<p class="hint">पारदर्शी video (webm) editor में किसी भी video के ऊपर लगता है।</p>` : ""}</div>
  <div class="sec"><h4>Output</h4>${chips("size", st.sizes || ["16:9"], SIZE_LBL)}
    <div style="margin-top:.4rem">${chips("res", ["480", "720", "1080"], RES)}</div>
    ${slider("duration", "लंबाई (सेकंड)", 1, 12, 0.5, (v) => v + "s")}
    <div style="margin-top:.4rem">${chips("engine", Object.keys(st.engines || {}), st.engines || {})}</div>
    <div style="margin-top:.4rem">${chips("quality", Object.keys(st.quality || {}), st.quality || {})}</div></div>
  <div class="go"><button class="btn" id="b3-still">📸 Photo बनाओ</button><button class="btn primary" id="b3-video">🎬 Video बनाओ</button><span class="est" id="b3-est"></span></div>`;
}

function jobsHtml() {
  const esc = B.ctx.esc, jobs = B.st?.jobs || [];
  if (!jobs.length) return `<p class="hint">यहाँ आपके 3D renders दिखेंगे — पहले 📸 Photo बनाकर look देख लें, फिर 🎬 Video.</p>`;
  return jobs.map((j) => {
    const it = j.item, run = j.status === "queued" || j.status === "running";
    const media = it ? (j.still ? `<img src="${it.url}" alt="">` : `<video src="${it.url}" controls loop muted playsinline preload="metadata"></video>`) : "";
    return `<div class="job"><div class="meta"><b>${j.still ? "📸" : "🎬"} ${esc(j.name || "3D")}</b><span>${esc(j.engine || "")}${j.seconds ? ` · ${Math.round(j.seconds / 6) / 10} min` : ""}</span></div>
      ${run ? `<div class="bar"><i style="width:${Math.round((j.progress || 0) * 100)}%"></i></div><div class="meta"><span>${j.status === "queued" ? "line में — worker उठाएगा" : esc(j.message || "चल रहा है")}</span><span>${Math.round((j.progress || 0) * 100)}%</span></div>` : ""}
      ${j.status === "failed" ? `<div class="meta" style="color:var(--red,#e5484d)">✗ ${esc(j.error || "नहीं बना")}</div>` : ""}
      ${media}${it ? `<div class="meta" style="margin-top:.3rem"><span>✓ Library में: ${esc(it.name)}</span><a href="${it.url}" download>⬇ Download</a></div>` : ""}</div>`;
  }).join("");
}

function body() {
  const st = B.st || {}, bl = st.blender || {};
  return `${bl.ok ? "" : `<div class="warn"><b>Blender अभी इस server पर नहीं है।</b> Settings सब बना सकते हैं; render के लिए server पर एक बार update करें (Blender अपने-आप install होता है):<br><code>cd /srv/studio/vividora && git pull && docker compose --profile tunnel up -d --build</code></div>`}
  <div class="b3"><div id="b3-form">${formHtml()}</div>
  <div><div class="sec"><h4>🧊 Blender ${bl.version ? "v" + B.ctx.esc(bl.version) : ""} — renders</h4><p class="hint" style="margin-top:0">Cycles असली रोशनी और परछाईं से photo जैसा बनाता है। जल्दी देखने के लिए three.js वाला <a href="#/characters3d">3D Studio</a> भी है — जिसमें बेहतर लगे वही इस्तेमाल करें।</p></div>
  <div class="jobs" id="b3-jobs">${jobsHtml()}</div></div></div>`;
}

function payload(still) {
  const s = B.s, p = { ...s, still };
  if (s.mode === "text") { if (s.font_library_id) { p.font_library_id = s.font_library_id; delete p.font; } else delete p.font_library_id; }
  return p;
}

let estT = 0;
function estimate() {
  clearTimeout(estT);
  estT = setTimeout(async () => {
    const el = $("#b3-est"); if (!el) return;
    try {
      const [a, v] = await Promise.all([B.ctx.api("POST", "/blender/estimate", payload(true)), B.ctx.api("POST", "/blender/estimate", payload(false))]);
      const m = (x) => x < 90 ? `~${x} सेकंड` : `~${Math.round(x / 60)} मिनट`;
      el.textContent = `Photo ${m(a.seconds)} · Video ${m(v.seconds)} (${v.frames} frames)`;
    } catch { el.textContent = ""; }
  }, 350);
}

function drawForm() { const f = $("#b3-form", B.root); if (!f) return; f.innerHTML = formHtml(); bindForm(); estimate(); }
function drawJobs() { const j = $("#b3-jobs", B.root); if (j) j.innerHTML = jobsHtml(); }

function bindForm() {
  const r = B.root, s = B.s, ctx = B.ctx;
  $$("[data-mode]", r).forEach((b) => (b.onclick = () => { s.mode = b.dataset.mode; if (s.mode === "model" && !["keep", ...Object.keys(B.st.materials || {})].includes(s.material)) s.material = "keep"; if (s.mode !== "model" && s.material === "keep") s.material = "gold"; drawForm(); }));
  $$("[data-set]", r).forEach((b) => (b.onclick = () => { s[b.dataset.set] = b.dataset.v; drawForm(); }));
  $$("[data-mat]", r).forEach((b) => (b.onclick = () => { s.material = b.dataset.mat; drawForm(); }));
  $$("[data-pick]", r).forEach((b) => (b.onclick = () => { s[b.dataset.pick] = b.dataset.id; drawForm(); }));
  $$("[data-col]", r).forEach((i) => (i.oninput = () => { s[i.dataset.col] = i.value; }));
  $$("[data-num]", r).forEach((i) => (i.oninput = () => { s[i.dataset.num] = +i.value; const o = $(`[data-out="${i.dataset.num}"]`, r); if (o) o.textContent = i.dataset.num === "duration" ? i.value + "s" : i.value; estimate(); }));
  $$("[data-look]", r).forEach((b) => (b.onclick = () => { const L = LOOKS[+b.dataset.look][1]; Object.assign(s, { color1: "", color2: "", bg_color: "", bg_color2: "" }, L); if (s.mode !== "text") delete s.font; if (!s.font) s.font = L.font || "Vividora Shahi"; s.font_library_id = ""; drawForm(); }));
  const t = $("#b3-text", r);
  if (t) t.oninput = () => { s.text = t.value; const p = $("#b3-fprev", r); if (p) p.textContent = t.value || " "; };
  const f = $("#b3-font", r);
  if (f) f.onchange = () => { if (f.value.startsWith("lib:")) { s.font_library_id = f.value.slice(4); } else { s.font = f.value; s.font_library_id = ""; } drawForm(); };
  const kq = $("#b3-kq", r);
  if (kq) kq.onclick = () => { B.seed = (B.seed || 0) + 1; s.text = quickCalligraphy(stripMarks(s.text || "जय श्री राम"), B.seed); drawForm(); };
  const kp = $("#b3-kplain", r);
  if (kp) kp.onclick = () => { s.text = stripMarks(s.text); drawForm(); };
  const own = $("#b3-own", r);
  if (own) own.onchange = () => { s.own_colors = own.checked; };
  const ul = $("#b3-uplogo", r);
  if (ul) ul.onchange = async () => {
    const file = ul.files[0]; if (!file) return;
    try { ctx.toast("upload हो रहा है…"); const it = await ctx.libPut("image", file, () => {}); B.lib = await ctx.api("GET", "/library"); s.logo_library_id = it.id || it.item?.id || ""; drawForm(); } catch (e) { ctx.toast(e.message); }
  };
  const ug = $("#b3-upglb", r);
  if (ug) ug.onchange = async () => {
    const file = ug.files[0]; if (!file) return;
    const fd = new FormData(); fd.append("file", file); fd.append("name", file.name);
    try {
      ctx.toast("upload हो रहा है…");
      const res = await fetch("/api/triposr/import", { method: "POST", headers: { authorization: "Bearer " + ctx.S.token }, body: fd });
      const d = await res.json(); if (!res.ok) throw new Error(d.error || "upload नहीं हुआ");
      await loadModels(); s.model_library_id = d.item?.id || d.id || s.model_library_id; drawForm();
    } catch (e) { ctx.toast(e.message); }
  };
  const go = (still) => async () => {
    if (s.mode === "text" && !stripMarks(s.text).trim()) return ctx.toast("पहले text लिखें");
    if (s.mode === "logo" && !s.logo_library_id) return ctx.toast("logo चुनें या upload करें");
    if (s.mode === "model" && !s.model_library_id) return ctx.toast("3D model चुनें");
    try {
      const d = await ctx.api("POST", "/blender", payload(still));
      B.st.jobs = [d.job, ...(B.st.jobs || [])]; drawJobs(); poll();
      ctx.toast(still ? "📸 Photo बन रही है" : "🎬 Video बन रहा है — यह page छोड़ सकते हैं, Library में आ जाएगा");
    } catch (e) { ctx.toast(e.message); }
  };
  $("#b3-still", r).onclick = go(true);
  $("#b3-video", r).onclick = go(false);
}

async function loadModels() { B.models = await B.ctx.api("GET", "/triposr/models").then((d) => d.models || d.items || d || []).catch(() => []); }

let pollT = 0;
function poll() {
  clearTimeout(pollT);
  if (!B) return;
  const live = (B.st.jobs || []).some((j) => j.status === "queued" || j.status === "running");
  if (!live) return;
  pollT = setTimeout(async () => {
    if (!B) return;
    try { const d = await B.ctx.api("GET", "/blender"); B.st.jobs = d.jobs; drawJobs(); } catch {}
    poll();
  }, 3000);
}

export async function mount(root, ctx) {
  css();
  B = { root, ctx, s: { mode: "text", text: "जय श्री राम", font: "Vividora Shahi", font_library_id: "", material: "gold", color1: "", color2: "", depth: 0.16, bevel: 0.01, anim: "spin_in", bg: "dark", bg_color: "", bg_color2: "", size: "16:9", res: "720", duration: 4, fps: 24, engine: "cycles", quality: "good", own_colors: true, logo_library_id: "", model_library_id: "", bg_library_id: "" } };
  root.innerHTML = `<p class="hint">लोड हो रहा है…</p>`;
  const [st, cat, lib] = await Promise.all([ctx.api("GET", "/blender"), loadCatalog(ctx.api).catch(() => ({ fonts: [] })), ctx.api("GET", "/library").catch(() => [])]);
  if (!B) return;
  B.st = st; B.cat = cat; B.lib = Array.isArray(lib) ? lib : lib.items || [];
  await loadModels();
  root.innerHTML = body();
  bindForm(); estimate(); poll();
}

export function unmount() { clearTimeout(pollT); clearTimeout(estT); B = null; }
