// Video से Pattern बनाएँ — a reference video → an editable pattern draft (only the editing style; nothing is copied).
// API: POST /patterns/from-video → job · GET /patterns/from-video/{job} · POST /patterns/from-video/{job}/save
let ctx = null;
let R = { job: null, draft: null, timer: null, lib: [], jobs: [], upPct: null };
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const SCENES = ["kinetic_text", "title_card", "image_kenburns", "video_clip", "callout", "chart", "lower_third", "cta"];
const SCENE_HI = { kinetic_text: "चलते शब्द", title_card: "title card", image_kenburns: "photo (zoom)", video_clip: "video clip", callout: "callout", chart: "chart", lower_third: "lower third", cta: "CTA (subscribe)" };
const ENGINES = ["revideo", "ffmpeg", "remotion"];
const SIZES = ["9:16", "16:9"];
const CATS = ["explainer", "facts", "news", "motivational", "story", "listicle", "tutorial", "promo", "podcast", "vlog", "other"];
const CAPS = ["boxed", "center-big", "classic", "hormozi", "karaoke", "minimal", "neon", "pop", "story", "typewriter", "wordbox-green", "wordbox"];
const FONTS = ["Mukta", "Hind", "Baloo2", "Poppins", "NotoSansDevanagari", "Inter", "Lora"];
const TRANS = ["cut", "fade", "slide"];
const CALLOUTS = ["none", "box", "arrow", "circle", "highlight", "sticker"];
const MOODS = ["motivational", "emotional", "romantic", "energetic", "cinematic", "calm", "happy", "devotional", "story", "news"];
const VOICES = ["studio", "clean", "soft", "podcast", "bright", "phone", "off"];

function css() {
  if ($("#rp-css")) return;
  const st = document.createElement("style"); st.id = "rp-css";
  st.textContent = `.rp-wrap{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr);gap:1rem}@media(max-width:900px){.rp-wrap{grid-template-columns:1fr}}
.rp-box{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:1rem;min-width:0}
.rp-row{display:flex;gap:.6rem;flex-wrap:wrap;align-items:flex-end;margin:.5rem 0}.rp-row .field{flex:1;min-width:130px}
.rp-row input,.rp-row select,.rp-box textarea{width:100%}.rp-box textarea{min-height:5rem;resize:vertical}
.rp-bar{height:8px;border-radius:99px;background:var(--bg);overflow:hidden;margin:.5rem 0}.rp-bar i{display:block;height:100%;background:var(--amber);transition:width .4s}
.rp-sum{white-space:pre-wrap;font-size:.88rem;line-height:1.5;background:var(--bg);border-radius:10px;padding:.7rem;margin:.5rem 0}
.rp-note{border:1px solid rgba(255,176,32,.5);background:rgba(255,176,32,.08);border-radius:10px;padding:.6rem .7rem;font-size:.85rem;margin:.5rem 0}
.rp-warn{font-size:.78rem;opacity:.8;margin:.2rem 0 0 1rem}.rp-err{color:#ff6b5e;font-size:.88rem}
.rp-st{display:flex;flex-direction:column;gap:.4rem;margin:.4rem 0}
.rp-sr{display:grid;grid-template-columns:minmax(80px,1fr) minmax(120px,1.3fr) 70px 76px 34px;gap:.35rem;align-items:center}
.rp-sr input,.rp-sr select{width:100%;min-width:0}
@media(max-width:560px){.rp-sr{grid-template-columns:1fr 1fr;background:var(--bg);padding:.45rem;border-radius:8px}.rp-sr .rp-h{display:none}}
.rp-jobs{display:flex;flex-direction:column;gap:.35rem;margin-top:.5rem}.rp-jobs button{text-align:left}
.rp-src{display:flex;gap:.4rem;flex-wrap:wrap}.rp-src>*{flex:1;min-width:160px}`;
  document.head.appendChild(st);
}

export function view() {
  return `<div class="pghead"><div><h1>🎞 Video से Pattern बनाएँ</h1><p class="muted">किसी reference video का <b>editing style</b> (pace, captions, callouts, transitions, रंग, music mood) पढ़कर अपना Pattern बनाएँ — फिर उसी style में अपनी videos।</p></div></div>
  <div class="rp-wrap"><div class="rp-box">
    <h3 style="margin:0 0 .4rem">1 · Reference video</h3>
    <div class="field"><label>Library से चुनें</label><select id="rp-lib"><option value="">— library की video चुनें —</option></select></div>
    <div class="field" style="margin-top:.5rem"><label>या नई video upload करें (Library → B-roll में जाएगी)</label>
      <input type="file" id="rp-file" accept="video/mp4,video/quicktime,video/webm,video/x-matroska,.mp4,.mov,.webm,.mkv,.m4v"></div>
    <div id="rp-up" class="small muted"></div>
    <div class="rp-row"><div class="field"><label>Pattern का नाम (optional)</label><input id="rp-name" maxlength="60" placeholder="जैसे: Fast facts style"></div>
      <div class="field" style="max-width:130px"><label>भाषा</label><select id="rp-lang"><option value="">अपने-आप</option><option value="hi">हिंदी</option><option value="en">English</option></select></div></div>
    <button class="btn primary" id="rp-go">🔍 Pattern निकालें</button>
    <div class="rp-note">⚠ सिर्फ़ <b>style</b> लिया जाता है। उस video का logo, brand नाम, footage, music या script copy न करें — अपना content और अपना brand kit लगाएँ।</div>
    <div id="rp-prog"></div>
    <h3 style="margin:1rem 0 .2rem">पिछली बार</h3><div class="rp-jobs" id="rp-jobs"><span class="small muted">…</span></div>
  </div><div class="rp-box" id="rp-out"><p class="muted small">Video चुनकर «Pattern निकालें» दबाएँ — यहाँ सार और बदलने लायक draft आएगा।</p></div></div>`;
}

const opts = (list, cur, label) => list.map((x) => `<option value="${esc(x)}" ${x === cur ? "selected" : ""}>${esc(label ? label(x) : x)}</option>`).join("");

function sceneRow(s, i) {
  return `<div class="rp-sr" data-i="${i}"><input data-k="role" value="${esc(s.role)}" aria-label="role" placeholder="role">
    <select data-k="scene_type" aria-label="scene type">${opts(SCENES, s.scene_type, (x) => SCENE_HI[x] || x)}</select>
    <input data-k="max_words" type="number" min="1" max="120" value="${esc(s.max_words)}" aria-label="max words" title="ज़्यादा से ज़्यादा शब्द">
    <input data-k="duration_hint" type="number" min="0.5" max="30" step="0.5" value="${esc(s.duration_hint)}" aria-label="seconds" title="कितने सेकंड">
    <button class="btn small quiet" data-del="${i}" title="हटाएँ" aria-label="हटाएँ">✕</button></div>`;
}

function draftHtml(job) {
  const r = job.result || {}; const p = R.draft; const st = p.style || {}; const v = p.voice || {}; const mu = p.music || {};
  return `<h3 style="margin:0 0 .3rem">2 · क्या मिला ${r.by === "ai" ? `<span class="small muted">(AI ने देखा)</span>` : `<span class="small muted">(सिर्फ़ measurements)</span>`}</h3>
    <div class="rp-sum">${esc(r.summary || "")}</div>
    <div class="rp-note">${esc(r.note || "")}</div>
    ${(r.warnings || []).length ? `<details><summary class="small muted">${r.warnings.length} बातें</summary>${r.warnings.map((w) => `<div class="rp-warn">• ${esc(w)}</div>`).join("")}</details>` : ""}
    <h3 style="margin:1rem 0 .3rem">3 · Draft बदलें</h3>
    <div class="rp-row"><div class="field"><label>नाम</label><input id="rpf-name" maxlength="60" value="${esc(p.name)}"></div>
      <div class="field"><label>Category</label><select id="rpf-category">${opts(CATS, p.category)}</select></div></div>
    <div class="field"><label>Description</label><input id="rpf-description" maxlength="300" value="${esc(p.description)}" style="width:100%"></div>
    <div class="rp-row"><div class="field"><label>Engine</label><select id="rpf-engine">${opts(ENGINES, p.engine)}</select></div>
      <div class="field"><label>Size</label><select id="rpf-size">${opts(SIZES, p.size)}</select></div>
      <div class="field"><label>लंबाई (सेकंड)</label><input id="rpf-target" type="number" min="5" max="600" value="${esc(p.target_seconds)}"></div>
      <div class="field"><label>भाषा</label><input id="rpf-language" maxlength="5" value="${esc(p.language)}"></div></div>
    <div class="rp-row"><div class="field"><label>Captions</label><select id="rpf-cap">${opts(CAPS, st.caption_style)}</select></div>
      <div class="field"><label>Highlight रंग</label><input id="rpf-color" type="color" value="${esc(/^#[0-9a-f]{6}$/i.test(st.highlight_color || "") ? st.highlight_color : "#FFD400")}"></div>
      <div class="field"><label>Font</label><select id="rpf-font">${opts(FONTS, st.font)}</select></div></div>
    <div class="rp-row"><div class="field"><label>Transition</label><select id="rpf-trans">${opts(TRANS, st.transitions)}</select></div>
      <div class="field"><label>Callout</label><select id="rpf-callout">${opts(CALLOUTS, st.callout_style)}</select></div>
      <div class="field"><label>Music mood</label><select id="rpf-mood">${opts(MOODS, mu.mood)}</select></div>
      <div class="field" style="max-width:150px"><label><input type="checkbox" id="rpf-duck" ${mu.ducking ? "checked" : ""}> आवाज़ पर music धीमा</label></div></div>
    <div class="rp-row"><div class="field"><label>आवाज़ preset</label><select id="rpf-voice">${opts(VOICES, v.preset)}</select></div>
      <div class="field"><label>आवाज़ speed <span class="small muted" id="rpf-spl">${(+v.speed || 1).toFixed(2)}×</span></label><input id="rpf-speed" type="range" min="0.7" max="1.5" step="0.05" value="${esc(v.speed || 1)}"></div></div>
    <label class="small">ढाँचा (हिस्से क्रम में): role · scene type · max शब्द · सेकंड</label>
    <div class="rp-st" id="rpf-st">${(p.structure || []).map(sceneRow).join("")}</div>
    <button class="btn small" id="rpf-add">+ हिस्सा जोड़ें</button>
    <div class="field" style="margin-top:.6rem"><label>Prompt hints (script/editor के लिए style की बातें)</label><textarea id="rpf-hints" maxlength="800">${esc(p.prompt_hints)}</textarea></div>
    <div class="rp-row"><button class="btn primary" id="rp-save" ${S().user?.role === "viewer" ? "disabled" : ""}>💾 Pattern save करें</button><span id="rp-saved" class="small"></span></div>
    ${r.saved?.id ? `<p class="small muted">यह draft पहले save हो चुका है (id ${esc(r.saved.id)}).</p>` : ""}`;
}

const S = () => ctx.S;

function readForm() {
  const p = JSON.parse(JSON.stringify(R.draft));
  const val = (id) => $(id)?.value;
  p.name = val("#rpf-name") || p.name; p.category = val("#rpf-category"); p.description = val("#rpf-description");
  p.engine = val("#rpf-engine"); p.size = val("#rpf-size"); p.target_seconds = parseInt(val("#rpf-target"), 10) || p.target_seconds; p.language = val("#rpf-language") || p.language;
  p.style = { caption_style: val("#rpf-cap"), highlight_color: (val("#rpf-color") || "#FFD400").toUpperCase(), font: val("#rpf-font"), transitions: val("#rpf-trans"), callout_style: val("#rpf-callout") };
  p.music = { mood: val("#rpf-mood"), ducking: !!$("#rpf-duck")?.checked };
  p.voice = { preset: val("#rpf-voice"), speed: +val("#rpf-speed") || 1 };
  p.prompt_hints = val("#rpf-hints") || "";
  p.structure = [...document.querySelectorAll("#rpf-st .rp-sr")].map((row) => {
    const g = (k) => row.querySelector(`[data-k="${k}"]`).value;
    return { role: g("role") || "part", scene_type: g("scene_type"), max_words: parseInt(g("max_words"), 10) || 10, duration_hint: +g("duration_hint") || 3 };
  });
  return p;
}

function bindDraft() {
  const sp = $("#rpf-speed"); if (sp) sp.oninput = () => { $("#rpf-spl").textContent = (+sp.value).toFixed(2) + "×"; };
  const st = $("#rpf-st");
  const redraw = (list) => { st.innerHTML = list.map(sceneRow).join(""); bindRows(); };
  const bindRows = () => st.querySelectorAll("[data-del]").forEach((b) => (b.onclick = () => { const cur = readForm().structure; if (cur.length <= 1) return ctx.toast("कम से कम एक हिस्सा रहना चाहिए"); cur.splice(+b.dataset.del, 1); redraw(cur); }));
  bindRows();
  $("#rpf-add").onclick = () => { const cur = readForm().structure; if (cur.length >= 20) return ctx.toast("20 हिस्से काफ़ी हैं"); cur.splice(Math.max(0, cur.length - 1), 0, { role: `point_${cur.length}`, scene_type: "kinetic_text", max_words: 12, duration_hint: 3 }); redraw(cur); };
  $("#rp-save").onclick = async () => {
    const b = $("#rp-save"); b.disabled = true; $("#rp-saved").textContent = "save हो रहा है…";
    try {
      const pat = readForm();
      const r = await ctx.api("POST", `/patterns/from-video/${R.job.id}/save`, { pattern: pat });
      R.draft = pat; $("#rp-saved").textContent = `✔ «${r.pattern?.name || pat.name}» save हो गया`; ctx.toast("Pattern save हो गया");
    } catch (e) { $("#rp-saved").innerHTML = `<span class="rp-err">${esc(e.message)}</span>`; }
    b.disabled = false;
  };
}

function showJob(job) {
  R.job = job;
  const pr = $("#rp-prog"); const out = $("#rp-out"); if (!pr || !out) return;
  if (job.status === "queued" || job.status === "running") {
    const pct = Math.max(3, +job.progress || 0);
    pr.innerHTML = `<div class="rp-bar"><i style="width:${pct}%"></i></div><div class="small muted">${job.status === "queued" ? "queue में — worker का इंतज़ार" : esc(job.message || "चल रहा है")} · ${pct}%</div>`;
    return;
  }
  pr.innerHTML = "";
  if (job.status === "failed" || job.status === "cancelled") { out.innerHTML = `<p class="rp-err">Pattern नहीं बना: ${esc(job.error || job.status)}</p>`; return; }
  if (job.result?.pattern) { R.draft = job.result.pattern; out.innerHTML = draftHtml(job); bindDraft(); }
}

async function poll(id) {
  clearTimeout(R.timer);
  if (!document.getElementById("rp-out")) return;           // left the page
  try {
    const j = await ctx.api("GET", `/patterns/from-video/${id}`); showJob(j);
    if (j.status === "queued" || j.status === "running") R.timer = setTimeout(() => poll(id), 2000); else loadJobs();
  } catch (e) { $("#rp-prog").innerHTML = `<p class="rp-err">${esc(e.message)}</p>`; }
}

async function loadJobs() {
  const box = $("#rp-jobs"); if (!box) return;
  try { R.jobs = (await ctx.api("GET", "/patterns/from-video")).jobs || []; } catch { R.jobs = []; }
  const lab = { done: "✔", failed: "✕", queued: "…", running: "…", cancelled: "✕" };
  box.innerHTML = R.jobs.length ? R.jobs.map((j) => `<button class="btn small quiet" data-job="${esc(j.id)}">${lab[j.status] || ""} ${esc(j.result?.pattern?.name || j.name || j.source_name || "pattern")} <span class="muted">· ${esc((j.created_at || "").slice(0, 16).replace("T", " "))}</span></button>`).join("") : `<span class="small muted">अभी कोई नहीं।</span>`;
  box.querySelectorAll("[data-job]").forEach((b) => (b.onclick = () => poll(b.dataset.job)));
}

function upload(file) {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("PUT", `/api/library?kind=broll&filename=${encodeURIComponent(file.name)}`);
    if (S().token) x.setRequestHeader("authorization", "Bearer " + S().token);
    x.setRequestHeader("content-type", "application/octet-stream");
    x.upload.onprogress = (e) => { if (e.lengthComputable) $("#rp-up").textContent = `upload ${Math.round(e.loaded / e.total * 100)}%`; };
    x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText || "{}"); } catch { /* */ }
      if (x.status >= 200 && x.status < 300) resolve(d); else reject(new Error(d.error || `upload नहीं हुआ (${x.status})`)); };
    x.onerror = () => reject(new Error("upload बीच में रुक गया — net देखें"));
    x.send(file);
  });
}

export function bind(c) {
  ctx = c; css();
  const pre = S().route?.q?.get("library") || "";
  ctx.api("GET", "/library").then((items) => {
    R.lib = (Array.isArray(items) ? items : items.items || []).filter((it) => it.kind === "broll" || (it.kind === "music" && /video|mp4|mov|webm/i.test(String(it.mime || it.path || it.name || ""))));
    const sel = $("#rp-lib"); if (!sel) return;
    sel.innerHTML = `<option value="">— library की video चुनें (${R.lib.length}) —</option>` + R.lib.map((it) => `<option value="${esc(it.id)}" ${it.id === pre ? "selected" : ""}>${esc(it.name)}${it.meta?.duration ? ` · ${Math.round(it.meta.duration)}s` : ""}</option>`).join("");
  }).catch(() => {});
  loadJobs();
  $("#rp-go").onclick = async () => {
    const b = $("#rp-go"); b.disabled = true;
    try {
      let lib = $("#rp-lib").value; const f = $("#rp-file").files?.[0];
      if (f) { if (f.size > 2 * 1024 ** 3) throw new Error("file 2 GB से बड़ी है"); $("#rp-up").textContent = "upload शुरू…"; const it = await upload(f); lib = it.id; $("#rp-up").textContent = `✔ «${it.name || f.name}» library में आ गई`; $("#rp-file").value = ""; }
      if (!lib) throw new Error("पहले video चुनें या upload करें");
      const r = await ctx.api("POST", "/patterns/from-video", { library_id: lib, name: $("#rp-name").value.trim(), language: $("#rp-lang").value || undefined });
      $("#rp-out").innerHTML = `<p class="muted small">Video देखी जा रही है — cuts, text, आवाज़, music… फिर AI style बताएगा।</p>`;
      showJob(r.job); poll(r.job.id);
    } catch (e) { ctx.toast(e.message); $("#rp-up").innerHTML = `<span class="rp-err">${esc(e.message)}</span>`; }
    b.disabled = false;
  };
}
