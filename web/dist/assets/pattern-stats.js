// Pattern Library → "📈 Performance": which pattern / hook style brings reach on this channel (reach loop, Phase 10).
// Mounted by patterns.js (one call: PST.mount(ctx, rootEl, patternId)). Lives in its own box *after* #pt-root, so the
// grid / detail re-draws of patterns.js never wipe it.
// API: /api/pattern-stats (leaderboard, hooks, videos, manual numbers) + /api/pattern-reach (hook variants at approval).
let ctx = null;
const ST = { tab: "perf", channel: "", pattern: "", data: null, review: [], busy: false };

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (v, d = 0) => (v === null || v === undefined || v === "" ? "—" : (+v).toLocaleString("hi-IN", { maximumFractionDigits: d }));
const pct = (v) => (v === null || v === undefined ? "—" : `${(+v).toFixed(0)}%`);
const HOOK = { question: "❓ सवाल", number: "🔢 संख्या", bold_claim: "💥 दावा", curiosity: "🤫 राज़", pain_point: "⚠️ गलती / दर्द", story: "📖 कहानी", other: "✨ दूसरा" };
const PLAT = { youtube: "▶ YouTube", instagram: "◎ Instagram", facebook: "f Facebook" };
const CONF = { low: "कम data", medium: "ठीक-ठाक data", high: "भरोसेमंद" };

const css = `
.pst{margin-top:1rem}
.pst-tabs{display:flex;gap:.3rem;flex-wrap:wrap;margin-bottom:.6rem}
.pst-tabs button{border:1px solid var(--line);background:var(--bg);color:var(--muted);border-radius:999px;padding:.3rem .8rem;font-size:.8rem;cursor:pointer}
.pst-tabs button.on{border-color:var(--amber);color:var(--text)}
.pst-bar{display:flex;gap:.5rem;flex-wrap:wrap;align-items:center;margin-bottom:.6rem}
.pst-bar select{background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:.35rem .5rem;color:var(--text);min-width:0;max-width:100%}
.pst-tbl{width:100%;border-collapse:collapse;font-size:.82rem}
.pst-tbl th{font-size:.7rem;color:var(--muted);text-align:left;font-weight:500;padding:.3rem .4rem;border-bottom:1px solid var(--line)}
.pst-tbl td{padding:.4rem;border-bottom:1px solid var(--line);vertical-align:top}
.pst-score{font-weight:700}.pst-score.up{color:#2fbf71}.pst-score.down{color:#ff8a3d}
.pst-barv{height:6px;border-radius:3px;background:var(--amber);display:block;margin-top:.2rem;max-width:100%}
.pst-hint{font-size:.8rem;border-left:3px solid #2fbf71;padding:.45rem .6rem;background:var(--bg);border-radius:6px;margin:.5rem 0}
.pst-empty{font-size:.82rem;color:var(--muted);padding:.6rem 0}
.pst-var{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:.5rem;margin:.4rem 0 .8rem}
.pst-var .v{border:1px solid var(--line);border-radius:10px;padding:.55rem;background:var(--bg);display:flex;flex-direction:column;gap:.3rem;font-size:.82rem}
.pst-var .v.on{border-color:var(--amber)}
.pst-var .v b{font-size:.9rem}.pst-var .v small{color:var(--muted)}
.pst-form{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:.4rem;margin-top:.4rem}
.pst-form label{font-size:.7rem;color:var(--muted);display:flex;flex-direction:column;gap:.15rem}
.pst-form input,.pst-form select{background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:.35rem .45rem;color:var(--text);min-width:0;width:100%;box-sizing:border-box}
.pst-meta{font-size:.75rem;color:var(--muted);white-space:pre-wrap;word-break:break-word;background:var(--bg);border-radius:6px;padding:.4rem;margin:.2rem 0}
@media(max-width:640px){
  .pst-tbl thead{display:none}.pst-tbl,.pst-tbl tbody,.pst-tbl tr,.pst-tbl td{display:block;width:100%}
  .pst-tbl tr{border:1px solid var(--line);border-radius:10px;margin-bottom:.5rem;padding:.3rem}
  .pst-tbl td{border:0;padding:.2rem .4rem}.pst-tbl td[data-l]::before{content:attr(data-l) ": ";color:var(--muted);font-size:.72rem}}
`;

const canEdit = () => ctx && ctx.S.user?.role !== "viewer";
const scoreCls = (s) => (s >= 1.1 ? "up" : s <= 0.9 ? "down" : "");
const scoreTxt = (s) => (s === null || s === undefined ? "—" : `${(+s).toFixed(2)}×`);

export function mount(c, rootEl, patternId) {
  ctx = c;
  if (!$("#pst-css")) { const st = document.createElement("style"); st.id = "pst-css"; st.textContent = css; document.head.appendChild(st); }
  if (!rootEl || !rootEl.parentNode) return;
  let box = $("#pst-root");
  if (!box) { box = document.createElement("section"); box.id = "pst-root"; box.className = "pt-box pst"; rootEl.after(box); }
  ST.pattern = patternId || "";
  if (!ST.channel) ST.channel = ctx.S.channel || "";
  load(box);
}

async function load(box) {
  box.innerHTML = `<p class="muted small">⏳ Performance लोड हो रहा है…</p>`;
  try {
    const q = new URLSearchParams(); if (ST.channel) q.set("channel", ST.channel); if (ST.pattern) q.set("pattern", ST.pattern);
    const [d, rv] = await Promise.all([ctx.api("GET", `/pattern-stats?${q}`), ctx.api("GET", "/pattern-reach/review").catch(() => ({ projects: [] }))]);
    ST.data = d; ST.review = rv.projects || [];
  } catch (e) { box.innerHTML = `<div class="pt-note err">Performance: ${esc(e.message)}</div>`; return; }
  draw(box);
}

function draw(box) {
  const d = ST.data; const chans = ctx.S.channels || [];
  const waiting = ST.review.filter((p) => p.status === "review_output" && (p.variants || []).length > 1).length;
  box.innerHTML = `<h2>📈 Performance ${ST.pattern ? "— यह pattern" : "— कौन सा pattern चलता है"}</h2>
    <p class="small muted" style="margin:.1rem 0 .5rem">Score = retention (कितना देखा, पहले 3 सेकंड) + CTR + views — उसी channel के औसत से तुलना। <b>1.00× = आम</b>, 1.30× = 30% बेहतर। नंबर publish के 24 घंटे, 3 दिन और 7 दिन बाद अपने-आप आते हैं (YouTube)।</p>
    <div class="pst-tabs"><button data-t="perf" class="${ST.tab === "perf" ? "on" : ""}">📈 Patterns</button><button data-t="hooks" class="${ST.tab === "hooks" ? "on" : ""}">🪝 Hook styles</button>
      <button data-t="pick" class="${ST.tab === "pick" ? "on" : ""}">✅ Hook चुनें${waiting ? ` (${waiting})` : ""}</button><button data-t="videos" class="${ST.tab === "videos" ? "on" : ""}">🎞 Videos / नंबर भरें</button></div>
    <div class="pst-bar"><select id="pst-ch">${chans.map((c) => `<option value="${esc(c.id)}" ${c.id === ST.channel ? "selected" : ""}>${esc(c.name)}</option>`).join("") || `<option value="">(default channel)</option>`}</select>
      ${canEdit() ? `<button class="btn small" id="pst-refresh">↻ नंबर अभी लाएँ</button>` : ""}</div>
    ${d.hint ? `<div class="pst-hint">💡 AI को यह सीख दी जाती है: <i>${esc(d.hint)}</i></div>` : ""}
    <div id="pst-body">${body()}</div>`;
  $$(".pst-tabs button", box).forEach((b) => (b.onclick = () => { ST.tab = b.dataset.t; draw(box); }));
  $("#pst-ch", box).onchange = (e) => { ST.channel = e.target.value; load(box); };
  const rf = $("#pst-refresh", box); if (rf) rf.onclick = () => refresh(box);
  bindBody(box);
}

function body() {
  const d = ST.data;
  if (ST.tab === "hooks") return hooksTab(d.hooks || []);
  if (ST.tab === "pick") return pickTab();
  if (ST.tab === "videos") return videosTab(d.videos || []);
  return perfTab(d.leaderboard || [], d.channels || []);
}

function perfTab(rows, chans) {
  if (!rows.length) return `<p class="pst-empty">अभी कोई published pattern video नहीं — pattern से video बनाकर publish करें; 24 घंटे बाद यहाँ नंबर दिखेंगे।</p>`;
  const max = Math.max(...rows.map((r) => r.score), 1);
  const tr = rows.map((r, i) => `<tr ${ST.pattern === r.pattern_id ? `style="background:var(--bg)"` : ""}><td data-l="#">${i + 1}</td>
      <td data-l="Pattern"><a href="#/patterns/${encodeURIComponent(r.pattern_id)}">${esc(r.name)}</a><br><small class="muted">${r.n} videos · ${esc(CONF[r.confidence] || r.confidence)}${r.best_hook ? ` · best hook ${esc(HOOK[r.best_hook] || r.best_hook)}` : ""}</small></td>
      <td data-l="Score"><span class="pst-score ${scoreCls(r.score)}">${scoreTxt(r.score)}</span><span class="pst-barv" style="width:${(100 * r.score / max).toFixed(0)}%"></span></td>
      <td data-l="Views (औसत)">${num(r.views)}</td><td data-l="कितना देखा">${pct(r.avg_view_pct)}</td><td data-l="3 सेकंड तक रुके">${pct(r.first3s_retention)}</td><td data-l="CTR">${r.ctr == null ? "—" : `${(+r.ctr).toFixed(1)}%`}</td></tr>`).join("");
  const others = chans.filter((c) => c.channel_id !== (ST.data.channel || "") && c.best);
  return `<table class="pst-tbl"><thead><tr><th>#</th><th>Pattern</th><th>Score</th><th>Views</th><th>Avg % देखा</th><th>3s retention</th><th>CTR</th></tr></thead><tbody>${tr}</tbody></table>
    ${others.length ? `<p class="small muted" style="margin-top:.6rem">दूसरे channels पर सबसे अच्छा: ${others.map((c) => `${esc(c.name)} → <b>${esc(c.best.name)}</b> (${scoreTxt(c.best.score)})`).join(" · ")}</p>` : ""}`;
}

function hooksTab(rows) {
  if (!rows.length) return `<p class="pst-empty">Hook styles की तुलना के लिए कुछ published videos चाहिए। Pattern में “hook variants” 2–3 रखें — हर video के लिए अलग तरह के hook बनेंगे और आप चुनेंगे।</p>`;
  return `<table class="pst-tbl"><thead><tr><th>Hook style</th><th>Videos</th><th>Score</th><th>3s retention</th><th>Avg % देखा</th></tr></thead><tbody>${rows.map((h) => `<tr>
      <td data-l="Hook">${esc(HOOK[h.style] || h.label || h.style)}</td><td data-l="Videos">${h.n}</td>
      <td data-l="Score"><span class="pst-score ${scoreCls(h.score)}">${scoreTxt(h.score)}</span></td><td data-l="3s">${pct(h.first3s_retention)}</td><td data-l="देखा">${pct(h.avg_view_pct)}</td></tr>`).join("")}</tbody></table>
    ${variantSetting()}`;
}

function variantSetting() {
  if (!ST.pattern || !canEdit()) return "";
  return `<div class="pst-form" style="max-width:380px;margin-top:.8rem"><label>हर run में कितने hook बनें (hook variants)
      <select id="pst-hv"><option value="1">1 — बस एक</option><option value="2">2 — दो में से चुनें</option><option value="3">3 — तीन में से चुनें</option></select></label>
      <button class="btn small" id="pst-hvsave" style="align-self:end">💾 Save</button></div>
    <p class="small muted">Built-in pattern में यह नहीं बदलता — पहले copy बनाएँ।</p>`;
}

function pickTab() {
  const list = ST.review.filter((p) => (p.variants || []).length > 1 || p.rerender);
  if (!list.length) return `<p class="pst-empty">अभी कोई video मंज़ूरी के इंतज़ार में नहीं जिसके कई hook हों।</p>`;
  return list.map((p) => `<div style="margin-bottom:1rem"><b><a href="#/projects/${esc(p.project_id)}">${esc(p.title)}</a></b> <small class="muted">${esc(p.pattern_name || p.pattern_id || "")}</small>
      ${p.status === "rendering" ? `<p class="small">⏳ चुने हुए hook ${p.rerender ? (p.rerender.variant + 1) : ""} से video फिर बन रही है…</p>` : ""}
      <div class="pst-var">${(p.variants || []).map((v) => `<div class="v ${v.id === p.hook_variant ? "on" : ""}"><small>Hook ${v.id + 1} · ${esc(HOOK[v.style] || v.label || v.style)}${v.id === p.hook_variant ? " · ✅ अभी video में" : ""}</small>
        <b>${esc(v.text)}</b>${v.sub ? `<small>${esc(v.sub)}</small>` : ""}<small>🎙 “${esc(v.say)}”</small>
        ${canEdit() && p.status === "review_output" && v.id !== p.hook_variant ? `<button class="btn small" data-pick="${esc(p.project_id)}" data-v="${v.id}">इसे लें (फिर से बनेगी)</button>` : ""}</div>`).join("")}</div>
      ${metaBlock(p.platform_meta)}</div>`).join("");
}

function metaBlock(pm) {
  const ks = Object.keys(pm || {}); if (!ks.length) return "";
  return `<details><summary class="small">📝 हर platform का title / description / hashtags</summary>${ks.map((k) => `<div><small><b>${esc(pm[k].label || k)}</b></small>
    <div class="pst-meta"><b>${esc(pm[k].title)}</b>\n${esc(pm[k].description)}</div>${(pm[k].warnings || []).map((w) => `<div class="small" style="color:#ff8a3d">⚠ ${esc(w)}</div>`).join("")}</div>`).join("")}</details>`;
}

function videosTab(rows) {
  const form = canEdit() ? `<details style="margin-top:.8rem"><summary class="small">✍️ Instagram / Facebook के नंबर ख़ुद भरें</summary>
      <p class="small muted">Facebook/Instagram के नंबर अपने-आप तभी आते हैं जब page connect हो। नहीं तो Insights में देखकर यहाँ भरें — score में गिने जाएँगे।</p>
      <div class="pst-form"><label>Video<select id="pst-row">${rows.map((r) => `<option value="${esc(r.id)}">${esc(PLAT[r.platform] || r.platform)} · ${esc(r.video_id || "")} · ${esc(r.pattern_id)}</option>`).join("")}</select></label>
        <label>कब का<select id="pst-cp"><option value="manual">अभी तक</option><option value="24h">24 घंटे</option><option value="72h">3 दिन</option><option value="7d">7 दिन</option></select></label>
        <label>Views<input id="pst-views" type="number" min="0" inputmode="numeric"></label><label>Avg % देखा<input id="pst-avp" type="number" min="0" max="100"></label>
        <label>3s तक रुके %<input id="pst-f3" type="number" min="0" max="100"></label><label>CTR %<input id="pst-ctr" type="number" min="0" max="100" step="0.1"></label>
        <label>Shares<input id="pst-shares" type="number" min="0"></label><label>Saves<input id="pst-saves" type="number" min="0"></label>
        <button class="btn small primary" id="pst-save" style="align-self:end" ${rows.length ? "" : "disabled"}>💾 Save</button></div></details>` : "";
  if (!rows.length) return `<p class="pst-empty">अभी कोई tracked video नहीं।</p>${form}`;
  return `<table class="pst-tbl"><thead><tr><th>Video</th><th>Hook</th><th>Score</th><th>Views</th><th>देखा</th><th>3s</th><th>कब का</th></tr></thead><tbody>${rows.slice(0, 60).map((r) => {
    const n = r.numbers || {};
    return `<tr><td data-l="Video">${esc(PLAT[r.platform] || r.platform)} ${r.url ? `<a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.video_id)}</a>` : esc(r.video_id || "—")}<br><small class="muted">${esc(r.pattern_id)} · ${esc((r.published_at || "").slice(0, 10))}</small>${r.error ? `<br><small style="color:#ff8a3d">⚠ ${esc(r.error.slice(0, 80))}</small>` : ""}</td>
      <td data-l="Hook">${esc(HOOK[r.hook_style] || r.hook_style || "—")}</td><td data-l="Score"><span class="pst-score ${scoreCls(r.score)}">${scoreTxt(r.score)}</span></td>
      <td data-l="Views">${num(n.views)}</td><td data-l="देखा">${pct(n.avg_view_pct)}</td><td data-l="3s">${pct(n.first3s_retention)}</td><td data-l="कब का">${esc({ "24h": "24 घंटे", "72h": "3 दिन", "7d": "7 दिन", latest: "ताज़ा", manual: "हाथ से" }[n.checkpoint] || "अभी नहीं")}</td></tr>`;
  }).join("")}</tbody></table>${form}`;
}

function bindBody(box) {
  $$("[data-pick]", box).forEach((b) => (b.onclick = () => pick(box, b.dataset.pick, +b.dataset.v, b)));
  const sv = $("#pst-save", box); if (sv) sv.onclick = () => saveNumbers(box);
  const hv = $("#pst-hv", box);
  if (hv) {
    ctx.api("GET", `/patterns/${encodeURIComponent(ST.pattern)}`).then((p) => { hv.value = String(p.hook_variants || 1); if (p.builtin) { hv.disabled = true; $("#pst-hvsave", box).disabled = true; } }).catch(() => {});
    $("#pst-hvsave", box).onclick = async () => {
      try { await ctx.api("PUT", `/patterns/${encodeURIComponent(ST.pattern)}`, { hook_variants: +hv.value }); ctx.toast(`अब हर run में ${hv.value} hook बनेंगे`); } catch (e) { ctx.toast(e.message); }
    };
  }
}

async function refresh(box) {
  if (ST.busy) return; ST.busy = true; const b = $("#pst-refresh", box); if (b) { b.disabled = true; b.textContent = "ला रहा…"; }
  try { const r = await ctx.api("POST", "/pattern-stats/refresh", {}); ctx.toast(`${r.updated} videos के नंबर आए${r.tracked_new ? ` · ${r.tracked_new} नई videos जुड़ीं` : ""}${r.errors?.length ? ` · ⚠ ${r.errors[0]}` : ""}`); }
  catch (e) { ctx.toast(e.message); }
  ST.busy = false; load(box);
}

async function pick(box, projectId, v, btn) {
  if (!confirm(`Hook ${v + 1} से video फिर से बनाएँ? (AI दोबारा नहीं लिखेगा — बस आवाज़ और render)`)) return;
  btn.disabled = true;
  try { const r = await ctx.api("POST", `/pattern-reach/projects/${encodeURIComponent(projectId)}/hook`, { variant: v }); ctx.toast(r.changed ? "नए hook से video बन रही है — फिर मंज़ूरी दें" : "यही hook पहले से है"); }
  catch (e) { ctx.toast(e.message); btn.disabled = false; return; }
  load(box);
}

async function saveNumbers(box) {
  const val = (id) => { const x = $(id, box); return x && x.value !== "" ? +x.value : undefined; };
  const nums = { views: val("#pst-views"), avg_view_pct: val("#pst-avp"), first3s_retention: val("#pst-f3"), ctr: val("#pst-ctr"), shares: val("#pst-shares"), saves: val("#pst-saves") };
  Object.keys(nums).forEach((k) => nums[k] === undefined && delete nums[k]);
  if (!Object.keys(nums).length) { ctx.toast("कम से कम एक नंबर भरें"); return; }
  try { await ctx.api("POST", `/pattern-stats/rows/${encodeURIComponent($("#pst-row", box).value)}/numbers`, { checkpoint: $("#pst-cp", box).value, numbers: nums }); ctx.toast("नंबर save हुए"); ST.tab = "videos"; load(box); }
  catch (e) { ctx.toast(e.message); }
}
