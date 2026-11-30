// Pattern Library — reusable video recipes: structure (scene types in order), style, voice, music, brand kit, engine.
// #/patterns = grid, #/patterns/<id> = detail / edit form + "बनाएँ" (run) box. Built-ins are read-only: clone to edit.
// API: /api/patterns (patterns_api.py); run: POST /api/patterns/<id>/run (pattern_run_api.py, another module).
import * as PST from "./pattern-stats.js";
let ctx = null;
const PT = { data: null, cur: null, dirty: false, q: "", cat: "", run: { topic: "", notes: "", channel: "" }, last: null, busy: false };

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const ENG = { revideo: "Revideo (default)", ffmpeg: "FFmpeg (सादा, हमेशा चलता)", remotion: "Remotion (सिर्फ़ owner)" };
const ST_LABEL = { kinetic_text: "Kinetic text (उछलते शब्द)", title_card: "Title card", image_kenburns: "Photo (Ken Burns zoom)", video_clip: "Video clip",
  callout: "Callout (बात / तीर)", chart: "Chart (आँकड़े)", lower_third: "Lower third (नीचे की पट्टी)", cta: "CTA (follow / buy)" };
const LANG = { hi: "हिंदी", en: "English", hinglish: "Hinglish", auto: "Auto" };
const CAT_ICON = { motivation: "🔥", news: "📰", explainer: "📊", product: "📦", listicle: "🔢", education: "🎓", story: "📖", other: "✨" };

const css = `
.pt-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:.8rem}
.pt-card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:.8rem;display:flex;flex-direction:column;gap:.45rem;min-width:0}
.pt-card h3{margin:0;font-size:1rem;display:flex;gap:.4rem;align-items:center}.pt-card h3 a{color:var(--text);text-decoration:none}
.pt-card p{margin:0;font-size:.78rem;color:var(--muted);display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.pt-tags{display:flex;flex-wrap:wrap;gap:.3rem}.pt-tags span{font-size:.7rem;border:1px solid var(--line);border-radius:999px;padding:.1rem .5rem;color:var(--muted)}
.pt-tags span.on{border-color:var(--amber);color:var(--amber)}
.pt-strip{display:flex;gap:2px;height:8px;border-radius:4px;overflow:hidden;background:var(--bg)}.pt-strip i{display:block;height:100%}
.pt-acts{display:flex;gap:.35rem;flex-wrap:wrap;margin-top:auto}
.pt-bar{display:flex;gap:.5rem;flex-wrap:wrap;margin:.2rem 0 .8rem}.pt-bar input,.pt-bar select{background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:.4rem .6rem;color:var(--text);min-width:0}
.pt-bar input{flex:1;min-width:160px}
.pt-wrap{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:1rem;align-items:start}
@media(max-width:960px){.pt-wrap{grid-template-columns:1fr}}
.pt-box{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:.9rem;margin-bottom:1rem}
.pt-box h2{font-size:.95rem;margin:0 0 .6rem}
.pt-f{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:.6rem}
.pt-f label,.pt-run label{font-size:.72rem;color:var(--muted);display:flex;flex-direction:column;gap:.2rem;min-width:0}
.pt-f input,.pt-f select,.pt-f textarea,.pt-rows input,.pt-rows select,.pt-run input,.pt-run textarea,.pt-run select{background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:.4rem .5rem;font-size:.85rem;color:var(--text);min-width:0;font-family:inherit;width:100%;box-sizing:border-box}
.pt-f textarea,.pt-run textarea{resize:vertical;min-height:60px}
.pt-f .wide{grid-column:1/-1}
.pt-f input[type=color]{padding:.1rem;height:34px}
.pt-f .chk{flex-direction:row;align-items:center;gap:.4rem;font-size:.82rem;color:var(--text)}.pt-f .chk input{width:auto}
.pt-rows{display:flex;flex-direction:column;gap:.4rem}
.pt-row{display:grid;grid-template-columns:24px minmax(0,1fr) minmax(0,1.3fr) 78px 78px auto;gap:.35rem;align-items:center}
.pt-row.head{font-size:.68rem;color:var(--muted)}
.pt-row .n{font-size:.75rem;color:var(--muted);text-align:center}
.pt-row .b{display:flex;gap:.2rem}.pt-row .b button{padding:.25rem .4rem}
@media(max-width:640px){.pt-row{grid-template-columns:24px 1fr 1fr;}.pt-row .st{grid-column:2/-1}.pt-row .b{grid-column:2/-1;justify-content:flex-end}.pt-row.head{display:none}
  .pt-row{border-bottom:1px solid var(--line);padding-bottom:.4rem}}
.pt-note{font-size:.75rem;border-left:3px solid var(--amber);padding:.4rem .6rem;background:var(--bg);border-radius:6px;margin:.4rem 0;color:var(--muted)}
.pt-note.err{border-color:#e5484d;color:#ff9a9a}
.pt-run{display:flex;flex-direction:column;gap:.55rem}
.pt-res{font-size:.82rem;background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:.6rem;word-break:break-word}
.pt-sticky{position:sticky;top:1rem}
@media(max-width:960px){.pt-sticky{position:static}}
.pt-save{display:flex;gap:.5rem;align-items:center;flex-wrap:wrap}
`;
const COLORS = { kinetic_text: "#F2B33D", title_card: "#7C8CFF", image_kenburns: "#2FBF71", video_clip: "#1FA8C9", callout: "#FF8A3D", chart: "#C774E8", lower_third: "#9AA4B2", cta: "#E5484D" };

export function view() {
  return `<div id="pt-root" data-keep><div class="muted" style="padding:2rem">⏳ Patterns लोड हो रहे हैं…</div></div>`;
}

export function bind(c) {
  ctx = c;
  if (!$("#pt-css")) { const st = document.createElement("style"); st.id = "pt-css"; st.textContent = css; document.head.appendChild(st); }
  load();
}

const canEdit = () => ctx.S.user?.role !== "viewer";
const pid = () => ctx.S.route.id ? decodeURIComponent(ctx.S.route.id) : "";

async function load() {
  try { PT.data = await ctx.api("GET", "/patterns"); } catch (e) { root().innerHTML = `<div class="pt-note err">${esc(e.message)}</div>`; return; }
  PST.mount(ctx, $("#pt-root"), pid());   // 📈 Performance box (pattern-stats.js), below the grid / detail
  if (pid()) {
    const p = PT.data.patterns.find((x) => x.id === pid());
    if (!p) { root().innerHTML = `<div class="empty"><p>यह pattern नहीं मिला — शायद हटा दिया गया है।</p><a class="btn" href="#/patterns">सभी patterns</a></div>`; return; }
    PT.cur = JSON.parse(JSON.stringify(p)); PT.dirty = false; PT.last = null;
    if (!PT.run.channel) PT.run.channel = p.brand_kit || ctx.S.channel || "";
    drawDetail();
  } else drawGrid();
}
function root() { return $("#pt-root") || document.createElement("div"); }
const total = (p) => (p.structure || []).reduce((a, r) => a + (+r.duration_hint || 0), 0);
const strip = (p) => { const t = total(p) || 1; return `<div class="pt-strip" title="${esc((p.structure || []).map((r) => r.role).join(" → "))}">${(p.structure || []).map((r) => `<i style="width:${(100 * (+r.duration_hint || 0) / t).toFixed(1)}%;background:${COLORS[r.scene_type] || "#888"}"></i>`).join("")}</div>`; };

// ---------------------------------------------------------------- grid
function drawGrid() {
  const d = PT.data; const cats = d.options.categories;
  const list = d.patterns.filter((p) => (!PT.cat || p.category === PT.cat) && (!PT.q || (p.name + " " + p.description + " " + p.category).toLowerCase().includes(PT.q.toLowerCase())));
  const card = (p) => `<div class="pt-card">
      <h3>${CAT_ICON[p.category] || "✨"} <a href="#/patterns/${encodeURIComponent(p.id)}">${esc(p.name)}</a></h3>
      <div class="pt-tags"><span>${esc(cats[p.category] || p.category)}</span><span>${p.size === "16:9" ? "▭ 16:9" : "▯ 9:16"}</span><span>${esc(p.engine)}</span><span>~${p.target_seconds}s</span><span>${p.rows} हिस्से</span>${p.builtin ? `<span class="on">built-in</span>` : `<span>मेरा</span>`}</div>
      ${strip(p)}
      <p>${esc(p.description || "")}</p>
      <div class="pt-acts"><a class="btn small primary" href="#/patterns/${encodeURIComponent(p.id)}">▶ खोलें / बनाएँ</a>${canEdit() ? `<button class="btn small quiet" data-ptclone="${esc(p.id)}" title="copy बनाएँ">⧉ copy</button>${p.builtin ? "" : `<button class="btn small quiet danger" data-ptdel="${esc(p.id)}" title="हटाएँ">🗑</button>`}` : ""}</div></div>`;
  root().innerHTML = `<div class="pghead"><div><h1>Pattern Library</h1><p class="muted small">एक pattern = पूरी वीडियो का नुस्खा: कौन सा हिस्सा किस क्रम में (hook → बातें → CTA), कितना लंबा, कैसी लिखावट, आवाज़ और music। Topic लिखें → “बनाएँ” — script और scenes अपने-आप बनते हैं।</p></div>
      ${canEdit() ? `<button class="btn primary" id="pt-new">+ नया pattern</button>` : ""}</div>
    <div class="pt-bar"><input id="pt-q" type="search" placeholder="खोजें — news, explainer, shayari…" value="${esc(PT.q)}">
      <select id="pt-cat"><option value="">सभी तरह के</option>${Object.entries(cats).map(([k, v]) => `<option value="${k}" ${PT.cat === k ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></div>
    <div class="pt-grid">${list.map(card).join("") || `<p class="muted">कुछ नहीं मिला — खोज बदलें।</p>`}</div>`;
  $("#pt-q").oninput = (e) => { PT.q = e.target.value; const pos = e.target.selectionStart; drawGrid(); const q = $("#pt-q"); q.focus(); q.setSelectionRange(pos, pos); };
  $("#pt-cat").onchange = (e) => { PT.cat = e.target.value; drawGrid(); };
  const nw = $("#pt-new"); if (nw) nw.onclick = newPattern;
  $$("[data-ptclone]").forEach((b) => (b.onclick = () => clone(b.dataset.ptclone)));
  $$("[data-ptdel]").forEach((b) => (b.onclick = () => del(b.dataset.ptdel)));
}

async function newPattern() {
  try {
    const p = await ctx.api("POST", "/patterns", { name: "नया pattern", category: "other", engine: "revideo", size: "9:16", target_seconds: 20, language: "hi",
      structure: [{ role: "hook", scene_type: "kinetic_text", max_words: 10, duration_hint: 3 }, { role: "point_1", scene_type: "image_kenburns", max_words: 18, duration_hint: 5 }, { role: "cta", scene_type: "cta", max_words: 8, duration_hint: 3 }],
      prompt_hints: "" });
    ctx.toast("नया pattern बना — अब हिस्से और अंदाज़ बदलें"); ctx.go(`/patterns/${encodeURIComponent(p.id)}`);
  } catch (e) { ctx.toast(e.message); }
}
async function clone(id) {
  try { const p = await ctx.api("POST", `/patterns/${encodeURIComponent(id)}/clone`, {}); ctx.toast("copy बनी — अब इसे बदल सकते हैं"); ctx.go(`/patterns/${encodeURIComponent(p.id)}`); } catch (e) { ctx.toast(e.message); }
}
async function del(id) {
  if (!confirm("यह pattern हटाएँ? यह वापस नहीं आएगा।")) return;
  try { await ctx.api("DELETE", `/patterns/${encodeURIComponent(id)}`); ctx.toast("pattern हटाया"); if (pid()) ctx.go("/patterns"); else load(); } catch (e) { ctx.toast(e.message); }
}

// ---------------------------------------------------------------- detail / edit
function opt(list, cur, label = (x) => x) { return list.map((v) => `<option value="${esc(v)}" ${v === cur ? "selected" : ""}>${esc(label(v))}</option>`).join(""); }

function drawDetail() {
  const p = PT.cur; const o = PT.data.options; const ro = p.builtin || !canEdit(); const dis = ro ? "disabled" : "";
  const canRem = !!PT.data.can_remotion;
  const voices = Array.isArray(PT.data.voices) ? PT.data.voices : [];
  const vlist = [["", "(channel / project की default आवाज़)"], ...voices.map((v) => [v.id, v.label || v.id])];
  if (p.voice.preset && !vlist.some(([id]) => id === p.voice.preset)) vlist.push([p.voice.preset, p.voice.preset]);
  const chans = ctx.S.channels || [];
  const t = total(p);
  root().innerHTML = `<div class="pghead"><div><p class="small" style="margin:0"><a href="#/patterns">← Pattern Library</a></p><h1>${CAT_ICON[p.category] || "✨"} ${esc(p.name)}</h1>
      <p class="muted small">${p.builtin ? "Built-in pattern — सिर्फ़ पढ़ने के लिए। बदलना हो तो “⧉ copy बनाएँ”।" : "आपका pattern — बदलें और “💾 Save” दबाएँ।"}</p></div>
      <div class="row">${canEdit() ? `<button class="btn" id="pt-clone">⧉ copy बनाएँ</button>${p.builtin ? "" : `<button class="btn danger" id="pt-del">🗑 हटाएँ</button>`}` : ""}</div></div>
    <div class="pt-wrap"><div>
      <section class="pt-box"><h2>पहचान</h2><div class="pt-f">
        <label class="wide">नाम<input data-k="name" value="${esc(p.name)}" maxlength="80" ${dis}></label>
        <label class="wide">विवरण<textarea data-k="description" maxlength="600" ${dis}>${esc(p.description)}</textarea></label>
        <label>तरह (category)<select data-k="category" ${dis}>${opt(Object.keys(o.categories), p.category, (k) => o.categories[k])}</select></label>
        <label>आकार<select data-k="size" ${dis}>${opt(o.sizes, p.size, (s) => s === "9:16" ? "▯ 9:16 (Reel / Short)" : "▭ 16:9 (YouTube)")}</select></label>
        <label>लंबाई (सेकंड)<input type="number" data-k="target_seconds" min="${o.limits.min_seconds}" max="${o.limits.max_seconds}" value="${p.target_seconds}" ${dis}></label>
        <label>भाषा<select data-k="language" ${dis}>${opt(o.languages, p.language, (l) => LANG[l] || l)}</select></label>
        <label>Render engine<select data-k="engine" ${dis}>${o.engines.map((e) => `<option value="${e}" ${e === p.engine ? "selected" : ""} ${e === "remotion" && !canRem && p.engine !== "remotion" ? "disabled" : ""}>${esc(ENG[e] || e)}</option>`).join("")}</select></label>
        <label>Brand kit (channel)<select data-k="brand_kit" ${dis}><option value="">(कोई नहीं — चलाते समय का channel)</option>${chans.map((c) => `<option value="${esc(c.id)}" ${c.id === p.brand_kit ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></label>
      </div>
      <div class="pt-note" id="pt-remnote" ${p.engine === "remotion" || !canRem ? "" : "hidden"}>ⓘ Remotion: ${esc(PT.data.remotion_licence || "")}${canRem ? "" : " — इसलिए यह विकल्प सिर्फ़ server के owner के लिए खुला है।"}</div></section>

      <section class="pt-box"><h2>हिस्से (structure) <span class="small muted" id="pt-total">· कुल ~${t.toFixed(1)}s / लक्ष्य ${p.target_seconds}s</span></h2>
        <div class="pt-rows"><div class="pt-row head"><span>#</span><span>हिस्सा (role)</span><span>scene type</span><span>max शब्द</span><span>सेकंड</span><span></span></div>
        ${p.structure.map((r, i) => `<div class="pt-row" data-i="${i}"><span class="n" style="border-left:3px solid ${COLORS[r.scene_type] || "#888"}">${i + 1}</span>
          <input data-r="role" value="${esc(r.role)}" maxlength="40" placeholder="hook / point / cta" ${dis}>
          <select class="st" data-r="scene_type" ${dis}>${opt(o.scene_types, r.scene_type, (s) => ST_LABEL[s] || s)}</select>
          <input type="number" data-r="max_words" min="0" max="${o.limits.max_words}" value="${r.max_words}" title="ज़्यादा से ज़्यादा शब्द" ${dis}>
          <input type="number" data-r="duration_hint" min="${o.limits.min_scene}" max="${o.limits.max_scene}" step="0.5" value="${r.duration_hint}" title="लगभग कितने सेकंड" ${dis}>
          <span class="b">${ro ? "" : `<button class="btn small quiet" data-mv="-1" title="ऊपर" ${i ? "" : "disabled"}>↑</button><button class="btn small quiet" data-mv="1" title="नीचे" ${i < p.structure.length - 1 ? "" : "disabled"}>↓</button><button class="btn small quiet" data-dup title="copy">⧉</button><button class="btn small quiet danger" data-rm title="हटाएँ" ${p.structure.length > 1 ? "" : "disabled"}>✕</button>`}</span></div>`).join("")}</div>
        ${ro ? "" : `<button class="btn small" id="pt-addrow" style="margin-top:.5rem" ${p.structure.length >= o.limits.max_rows ? "disabled" : ""}>+ हिस्सा जोड़ें</button>`}</section>

      <section class="pt-box"><h2>अंदाज़ (style)</h2><div class="pt-f">
        <label>Caption style<select data-s="caption_style" ${dis}>${opt(o.caption_styles, p.style.caption_style)}</select></label>
        <label>Highlight रंग<input type="color" data-s="highlight_color" value="${esc(/^#[0-9a-f]{6}$/i.test(p.style.highlight_color) ? p.style.highlight_color : "#FFD400")}" ${dis}></label>
        <label>Font<select data-s="font" ${dis}>${opt(o.fonts, p.style.font)}</select></label>
        <label>Transition<select data-s="transitions" ${dis}>${opt(o.transitions, p.style.transitions)}</select></label>
        <label>Callout style<select data-s="callout_style" ${dis}>${opt(o.callout_styles, p.style.callout_style)}</select></label>
      </div></section>

      <section class="pt-box"><h2>आवाज़ और music</h2><div class="pt-f">
        <label>आवाज़<select data-v="preset" ${dis}>${vlist.map(([id, l]) => `<option value="${esc(id)}" ${id === p.voice.preset ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>
        <label>बोलने की speed<input type="number" data-v="speed" min="0.5" max="2" step="0.05" value="${p.voice.speed}" ${dis}></label>
        <label>Music mood<input data-m="mood" maxlength="40" value="${esc(p.music.mood)}" placeholder="calm / news / energetic" ${dis}></label>
        <label class="chk"><input type="checkbox" data-m="ducking" ${p.music.ducking ? "checked" : ""} ${dis}> आवाज़ के नीचे music धीमा</label>
      </div></section>

      <section class="pt-box"><h2>AI के लिए निर्देश (prompt hints)</h2><div class="pt-f">
        <label class="wide">script लिखते समय AI किन बातों का ध्यान रखे<textarea data-k="prompt_hints" rows="5" maxlength="2000" ${dis}>${esc(p.prompt_hints)}</textarea></label></div></section>
      ${ro ? "" : `<div class="pt-save"><button class="btn primary" id="pt-save">💾 Save</button><span class="small muted" id="pt-dirty">${PT.dirty ? "बदलाव save नहीं हुए" : ""}</span></div><div id="pt-errs"></div>`}
    </div>
    <div class="pt-sticky"><section class="pt-box"><h2>🎬 बनाएँ</h2><div class="pt-run">
      <label>विषय (topic)<input id="pt-topic" maxlength="200" placeholder="जैसे: मेहनत का फल / आज की बड़ी ख़बर / iPhone 17 के 5 फ़ीचर" value="${esc(PT.run.topic)}"></label>
      <label>Notes (तथ्य, source, product जानकारी — ज़रूरी नहीं)<textarea id="pt-notes" rows="4" maxlength="4000">${esc(PT.run.notes)}</textarea></label>
      <label>Channel<select id="pt-ch">${chans.map((c) => `<option value="${esc(c.id)}" ${c.id === PT.run.channel ? "selected" : ""}>${esc(c.name)}</option>`).join("") || `<option value="">(default)</option>`}</select></label>
      ${canEdit() ? `<button class="btn primary" id="pt-run">🎬 बनाएँ</button>` : `<p class="small muted">Viewer role — वीडियो बनाने के लिए editor चाहिए।</p>`}
      <div id="pt-out">${PT.last || ""}</div>
      <p class="small muted" style="margin:0">${p.size} · ~${p.target_seconds}s · ${esc(ENG[p.engine] || p.engine)} · ${p.structure.length} हिस्से</p></div></section></div></div>`;
  bindDetail(ro);
}

function mark() { PT.dirty = true; const d = $("#pt-dirty"); if (d) d.textContent = "बदलाव save नहीं हुए"; const t = $("#pt-total"); if (t) t.textContent = `· कुल ~${total(PT.cur).toFixed(1)}s / लक्ष्य ${PT.cur.target_seconds}s`; }
const numOr = (v, d) => (v === "" || isNaN(+v) ? d : +v);

function bindDetail(ro) {
  const p = PT.cur;
  $("#pt-topic").oninput = (e) => (PT.run.topic = e.target.value);
  $("#pt-notes").oninput = (e) => (PT.run.notes = e.target.value);
  $("#pt-ch").onchange = (e) => (PT.run.channel = e.target.value);
  const rb = $("#pt-run"); if (rb) rb.onclick = run;
  const cl = $("#pt-clone"); if (cl) cl.onclick = () => clone(p.id);
  const dl = $("#pt-del"); if (dl) dl.onclick = () => del(p.id);
  if (ro) return;
  $$("[data-k]").forEach((el) => (el.oninput = el.onchange = () => {
    const k = el.dataset.k; p[k] = k === "target_seconds" ? Math.round(numOr(el.value, p[k])) : k === "brand_kit" ? (el.value || null) : el.value;
    if (k === "engine") { const n = $("#pt-remnote"); if (n) n.hidden = !(el.value === "remotion" || !PT.data.can_remotion); }
    mark();
  }));
  $$("[data-s]").forEach((el) => (el.oninput = el.onchange = () => { p.style[el.dataset.s] = el.value; mark(); }));
  $$("[data-v]").forEach((el) => (el.oninput = el.onchange = () => { p.voice[el.dataset.v] = el.dataset.v === "speed" ? numOr(el.value, 1) : el.value; mark(); }));
  $$("[data-m]").forEach((el) => (el.oninput = el.onchange = () => { p.music[el.dataset.m] = el.type === "checkbox" ? el.checked : el.value; mark(); }));
  $$(".pt-row[data-i]").forEach((row) => {
    const i = +row.dataset.i; const r = p.structure[i];
    $$("[data-r]", row).forEach((el) => (el.oninput = el.onchange = () => {
      const k = el.dataset.r; r[k] = k === "max_words" ? Math.round(numOr(el.value, r[k])) : k === "duration_hint" ? numOr(el.value, r[k]) : el.value;
      if (k === "scene_type") { row.querySelector(".n").style.borderLeftColor = COLORS[el.value] || "#888"; r.duration_hint = r.duration_hint || PT.data.options.default_durations[el.value] || 3; }
      mark();
    }));
    const mv = (d) => { const j = i + d; if (j < 0 || j >= p.structure.length) return; [p.structure[i], p.structure[j]] = [p.structure[j], p.structure[i]]; PT.dirty = true; drawDetail(); };
    $$("[data-mv]", row).forEach((b) => (b.onclick = () => mv(+b.dataset.mv)));
    const dup = $("[data-dup]", row); if (dup) dup.onclick = () => { if (p.structure.length >= PT.data.options.limits.max_rows) return; p.structure.splice(i + 1, 0, { ...r }); PT.dirty = true; drawDetail(); };
    const rm = $("[data-rm]", row); if (rm) rm.onclick = () => { if (p.structure.length < 2) return; p.structure.splice(i, 1); PT.dirty = true; drawDetail(); };
  });
  const add = $("#pt-addrow"); if (add) add.onclick = () => { p.structure.push({ role: `point_${p.structure.length}`, scene_type: "image_kenburns", max_words: 18, duration_hint: 5 }); PT.dirty = true; drawDetail(); };
  $("#pt-save").onclick = save;
}

function payload() {
  const p = PT.cur; const out = {};
  for (const k of ["name", "description", "category", "engine", "size", "target_seconds", "language", "voice", "structure", "style", "music", "brand_kit", "prompt_hints"]) out[k] = p[k];
  return out;
}
async function save() {
  const b = $("#pt-save"); if (b) b.disabled = true; const box = $("#pt-errs"); if (box) box.innerHTML = "";
  try {
    const r = await ctx.api("PUT", `/patterns/${encodeURIComponent(PT.cur.id)}`, payload());
    const i = PT.data.patterns.findIndex((x) => x.id === r.id); if (i >= 0) PT.data.patterns[i] = r;
    PT.cur = JSON.parse(JSON.stringify(r)); PT.dirty = false; ctx.toast("pattern save हुआ"); drawDetail();
    return true;
  } catch (e) {
    if (box) box.innerHTML = `<div class="pt-note err"><b>Save नहीं हुआ:</b><ul style="margin:.3rem 0 0 1rem;padding:0">${(e.errors || [e.message]).map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>`;
    if (b) b.disabled = false; return false;
  }
}

async function run() {
  const topic = PT.run.topic.trim(); if (!topic) { ctx.toast("पहले विषय (topic) लिखें"); $("#pt-topic").focus(); return; }
  if (PT.dirty && !PT.cur.builtin) { if (!(await save())) { ctx.toast("पहले pattern की गलतियाँ ठीक करें"); return; } }
  const b = $("#pt-run"); b.disabled = true; b.textContent = "भेज रहा…"; const out = $("#pt-out");
  let html;
  try {
    const res = await fetch(`/api/patterns/${encodeURIComponent(PT.cur.id)}/run`, { method: "POST", headers: { authorization: "Bearer " + ctx.S.token, "content-type": "application/json" },
      body: JSON.stringify({ topic, notes: PT.run.notes.trim(), channel_id: PT.run.channel || ctx.S.channel || null }) });
    const d = await res.json().catch(() => ({}));
    if ((res.status === 404 && (!d.error || d.error === "Not Found")) || res.status === 405 || res.status === 501) {
      html = `<div class="pt-note">⏳ pipeline अभी जुड़ रहा है — Pattern से सीधे वीडियो बनाने वाला हिस्सा जल्द चालू होगा। तब तक pattern save रखें; topic और notes यहीं रहेंगे।</div>`;
    } else if (!res.ok) {
      html = `<div class="pt-note err">${esc(d.error || res.statusText)}</div>`;
    } else {
      const job = d.job_id || d.job?.id || d.id || ""; const proj = d.project_id || d.project?.id || "";
      html = `<div class="pt-res">✅ काम शुरू हो गया${job ? `<br>Job: <code>${esc(job)}</code>` : ""}${d.status ? ` · ${esc(d.status)}` : ""}
        <div class="row" style="margin-top:.5rem;flex-wrap:wrap;gap:.4rem">${proj ? `<a class="btn small primary" href="#/projects/${esc(proj)}">Project खोलें →</a>` : ""}<a class="btn small" href="#/projects">सभी projects</a><a class="btn small quiet" href="#/status">Queue / Status</a></div></div>`;
      ctx.toast("वीडियो बन रही है — Projects में ⏳ दिखेगा");
    }
  } catch (e) { html = `<div class="pt-note err">${esc(e.message)}</div>`; }
  PT.last = html; if (out) out.innerHTML = html;
  b.disabled = false; b.textContent = "🎬 बनाएँ";
}
