// Content Calendar — regular automatic videos from a pattern: series = pattern + channel + समय (IST) + topics की queue + platforms.
// #/calendar = सभी series + आने वाले runs, #/calendar/<id> = एक series: settings, topic queue (कई lines चिपकाएँ), ideas, upcoming, history.
// API: /api/calendar… (pattern_calendar_api.py). कोई भी video मंज़ूरी के बिना publish नहीं होती — History से project खोलकर Approve करें।
let ctx = null;
const CL = { data: null, cur: null, form: null, dirty: false, ideas: [], busy: false };

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const DAY = { mon: "सोम", tue: "मंगल", wed: "बुध", thu: "गुरु", fri: "शुक्र", sat: "शनि", sun: "रवि" };
const ST = { queued: ["queue में", ""], producing: ["⏳ बन रही है", "run"], awaiting_approval: ["👀 मंज़ूरी का इंतज़ार", "wait"], approved: ["✅ मंज़ूर · publish plan", "ok"],
  published: ["🚀 publish हो गई", "ok"], failed: ["⚠ नहीं बनी", "err"], skipped: ["⏭ छोड़ा", ""] };
const SRC = { queue: "सिर्फ़ मेरी queue", radar: "Trend radar के ideas", ai: "AI ideas (niche से)" };
const PLAT = { youtube: "▶ YouTube", facebook: "f Facebook", instagram: "◎ Instagram" };

const css = `
.cl-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:.8rem}
.cl-card,.cl-box{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:.85rem;min-width:0}
.cl-box{margin-bottom:1rem}.cl-box h2{font-size:.95rem;margin:0 0 .6rem;display:flex;gap:.5rem;align-items:center;flex-wrap:wrap}
.cl-card h3{margin:0 0 .3rem;font-size:1rem}.cl-card h3 a{color:var(--text);text-decoration:none}
.cl-tags{display:flex;flex-wrap:wrap;gap:.3rem;margin:.3rem 0}.cl-tags span{font-size:.7rem;border:1px solid var(--line);border-radius:999px;padding:.1rem .5rem;color:var(--muted)}
.cl-tags span.on{border-color:var(--amber);color:var(--amber)}
.cl-wrap{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:1rem;align-items:start}
@media(max-width:960px){.cl-wrap{grid-template-columns:1fr}}
.cl-f{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:.6rem}
.cl-f label,.cl-col label{font-size:.72rem;color:var(--muted);display:flex;flex-direction:column;gap:.2rem;min-width:0}
.cl-f .wide{grid-column:1/-1}
.cl-box input,.cl-box select,.cl-box textarea{background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:.45rem .55rem;font-size:.88rem;color:var(--text);min-width:0;font-family:inherit;width:100%;box-sizing:border-box}
.cl-box textarea{resize:vertical;min-height:90px}
.cl-box input[type=checkbox]{width:auto}
.cl-chk{flex-direction:row!important;align-items:center;gap:.4rem;font-size:.85rem!important;color:var(--text)!important}
.cl-days{display:flex;flex-wrap:wrap;gap:.3rem}.cl-days button{padding:.35rem .6rem;border-radius:999px;border:1px solid var(--line);background:var(--bg);color:var(--muted);font:inherit;font-size:.8rem;cursor:pointer}
.cl-days button.on{border-color:var(--amber);color:var(--amber);background:transparent}
.cl-list{display:flex;flex-direction:column;gap:.35rem;margin-top:.5rem}
.cl-row{display:flex;gap:.4rem;align-items:center;border-bottom:1px solid var(--line);padding:.35rem 0;min-width:0}
.cl-row .t{flex:1;min-width:0;font-size:.86rem;word-break:break-word}.cl-row .t small{display:block;color:var(--muted);font-size:.72rem}
.cl-row .n{font-size:.72rem;color:var(--muted);width:1.6rem;text-align:center;flex:none}
.cl-row .b{display:flex;gap:.2rem;flex:none}.cl-row .b button{padding:.25rem .45rem}
@media(max-width:640px){.cl-row{flex-wrap:wrap}.cl-row .b{width:100%;justify-content:flex-end}}
.cl-st{font-size:.72rem;border-radius:999px;padding:.1rem .5rem;border:1px solid var(--line);white-space:nowrap}
.cl-st.run{border-color:#1FA8C9;color:#7fd8ee}.cl-st.wait{border-color:var(--amber);color:var(--amber)}.cl-st.ok{border-color:#2FBF71;color:#7ee2a8}.cl-st.err{border-color:#e5484d;color:#ff9a9a}
.cl-note{font-size:.76rem;border-left:3px solid var(--amber);padding:.4rem .6rem;background:var(--bg);border-radius:6px;margin:.4rem 0;color:var(--muted)}
.cl-note.err{border-color:#e5484d;color:#ff9a9a}
.cl-up{font-size:.82rem}.cl-up b{color:var(--text)}
.cl-acts{display:flex;gap:.4rem;flex-wrap:wrap;align-items:center}
.cl-log{font-size:.74rem;color:var(--muted);max-height:220px;overflow:auto}.cl-log div{padding:.2rem 0;border-bottom:1px dashed var(--line)}
`;

export function view() {
  return `<div id="cl-root" data-keep><div class="muted" style="padding:2rem">⏳ Content Calendar लोड हो रहा है…</div></div>`;
}

export function bind(c) {
  ctx = c;
  if (!$("#cl-css")) { const st = document.createElement("style"); st.id = "cl-css"; st.textContent = css; document.head.appendChild(st); }
  load();
}

const canEdit = () => ctx.S.user?.role !== "viewer";
const sid = () => ctx.S.route.id ? decodeURIComponent(ctx.S.route.id) : "";
const root = () => $("#cl-root") || document.createElement("div");
const chName = (id) => (ctx.S.channels || []).find((c) => c.id === id)?.name || "";
const patName = (id) => (CL.data?.patterns || []).find((p) => p.id === id)?.name || id;
const when = (iso) => { try { return new Date(iso).toLocaleString("hi-IN", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }); } catch { return iso || ""; } };
const cadText = (c) => `${c.days.length === 7 ? "रोज़" : c.days.map((d) => DAY[d]).join(", ")} · ${c.times.join(", ")}${c.timezone !== "Asia/Kolkata" ? " (" + c.timezone + ")" : " IST"}`;
const stChip = (s) => { const [l, k] = ST[s] || [s, ""]; return `<span class="cl-st ${k}">${esc(l)}</span>`; };

async function load() {
  try { CL.data = await ctx.api("GET", "/calendar"); } catch (e) { root().innerHTML = `<div class="cl-note err">${esc(e.message)}</div>`; return; }
  if (sid() === "new") { CL.cur = null; CL.form = blank(); drawDetail(); return; }
  if (sid()) {
    try { CL.cur = await ctx.api("GET", `/calendar/series/${encodeURIComponent(sid())}`); } catch (e) { root().innerHTML = `<div class="empty"><p>${esc(e.message)}</p><a class="btn" href="#/calendar">सभी series</a></div>`; return; }
    CL.form = JSON.parse(JSON.stringify(CL.cur.series)); CL.dirty = false; drawDetail();
  } else drawList();
}
function blank() {
  const d = JSON.parse(JSON.stringify(CL.data.defaults));
  const p = ctx.S.route.q?.get("pattern");
  d.pattern_id = p || (CL.data.patterns[0] || {}).id || ""; d.channel_id = ctx.S.channel || (ctx.S.channels || [])[0]?.id || null;
  return d;
}

// ---------------------------------------------------------------- list
async function drawList() {
  const d = CL.data;
  const card = (s) => { const c = s.counts || {};
    return `<div class="cl-card"><h3><a href="#/calendar/${encodeURIComponent(s.id)}">🗓 ${esc(s.name)}</a></h3>
      <div class="cl-tags"><span>${esc(patName(s.pattern_id))}</span>${s.channel_id ? `<span>${esc(chName(s.channel_id) || "channel")}</span>` : ""}<span class="${s.active ? "on" : ""}">${s.active ? "● चालू" : "○ बंद"}</span></div>
      <div class="small muted">${esc(cadText(s.cadence))} · हर बार ${s.per_run} · दिन में max ${s.max_per_day}</div>
      <div class="small" style="margin:.35rem 0">${s.active && s.next_run ? `अगला: <b>${esc(when(s.next_run))}</b>` : "<span class='muted'>बंद है</span>"}</div>
      <div class="cl-tags">${["queued", "producing", "awaiting_approval", "published", "failed"].filter((k) => c[k]).map((k) => `<span>${esc(ST[k][0])}: ${c[k]}</span>`).join("") || "<span>queue खाली</span>"}</div>
      <div class="cl-acts"><a class="btn small primary" href="#/calendar/${encodeURIComponent(s.id)}">खोलें</a></div></div>`; };
  root().innerHTML = `<div class="pghead"><div><h1>Content Calendar</h1><p class="muted small">एक pattern चुनें, समय तय करें (जैसे रोज़ 10:00 और 19:00), topics की list चिपकाएँ — Vividora समय पर अपने-आप video बनाता है।
      हर video पहले आपकी <b>मंज़ूरी</b> के लिए रुकती है; Approve करने के बाद ही YouTube / Facebook / Instagram पर जाती है।</p></div>
      ${canEdit() ? `<a class="btn primary" href="#/calendar/new">+ नई series</a>` : ""}</div>
    ${d.enabled ? "" : `<div class="cl-note err">Server पर CALENDAR_ENABLED=0 है — समय पर अपने-आप कुछ शुरू नहीं होगा (“▶ अभी चलाएँ” चलता है)।</div>`}
    <div class="cl-grid">${d.series.map(card).join("") || `<div class="empty"><p>अभी कोई series नहीं। “+ नई series” से शुरू करें — पहले Pattern Library में pattern देख लें।</p></div>`}</div>
    <section class="cl-box" style="margin-top:1rem"><h2>आने वाले runs</h2><div id="cl-upall" class="cl-up muted">⏳</div></section>`;
  try {
    const up = await ctx.api("GET", "/calendar/upcoming");
    const box = $("#cl-upall"); if (!box) return;
    box.classList.remove("muted");
    box.innerHTML = up.slice(0, 20).map((u) => `<div class="cl-row"><span class="t"><b>${esc(when(u.at))}</b> · ${esc(u.series_name)}<small>${u.topics.length ? u.topics.map((t) => esc(t.topic)).join(" · ") : esc(u.note || "")}</small></span></div>`).join("") || `<p class="muted small">कोई चालू series नहीं।</p>`;
  } catch { /* list stays */ }
}

// ---------------------------------------------------------------- detail
function opt(list, cur, label = (x) => x) { return list.map((v) => `<option value="${esc(v)}" ${v === cur ? "selected" : ""}>${esc(label(v))}</option>`).join(""); }

function drawDetail() {
  const f = CL.form; const isNew = !CL.cur; const ro = !canEdit(); const dis = ro ? "disabled" : "";
  const chans = ctx.S.channels || []; const pats = CL.data.patterns || [];
  const yt = f.platforms.youtube || {};
  const settings = `<section class="cl-box"><h2>⚙️ Series ${isNew ? "बनाएँ" : "की settings"}</h2><div class="cl-f">
      <label class="wide">नाम<input data-k="name" value="${esc(f.name)}" maxlength="80" placeholder="जैसे: रोज़ की News Reel" ${dis}></label>
      <label>Pattern<select data-k="pattern_id" ${dis}>${pats.map((p) => `<option value="${esc(p.id)}" ${p.id === f.pattern_id ? "selected" : ""}>${esc(p.name)} (${esc(p.size || "")})</option>`).join("")}</select></label>
      <label>Channel (brand kit)<select data-k="channel_id" ${dis}><option value="">(pattern का / default)</option>${chans.map((c) => `<option value="${esc(c.id)}" ${c.id === f.channel_id ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></label>
      <label class="wide">किन दिनों<div class="cl-days" id="cl-days">${CL.data.days.map((d) => `<button type="button" data-day="${d}" class="${f.cadence.days.includes(d) ? "on" : ""}" ${dis}>${DAY[d]}</button>`).join("")}<button type="button" data-day="all" ${dis}>रोज़</button></div></label>
      <label>समय (comma से, 24 घंटे)<input id="cl-times" value="${esc(f.cadence.times.join(", "))}" placeholder="10:00, 19:30" inputmode="numeric" ${dis}></label>
      <label>Timezone<input data-c="timezone" value="${esc(f.cadence.timezone)}" ${dis}></label>
      <label>हर बार कितनी video<input type="number" min="1" max="10" data-k="per_run" value="${f.per_run}" ${dis}></label>
      <label>दिन में ज़्यादा से ज़्यादा<input type="number" min="1" max="48" data-k="max_per_day" value="${f.max_per_day}" ${dis}></label>
      <label>एक साथ खुली (बन रही / मंज़ूरी बाकी)<input type="number" min="1" max="50" data-k="max_open" value="${f.max_open}" ${dis}></label>
      <label>Topics कहाँ से<select data-k="topic_source" ${dis}>${opt(CL.data.sources, f.topic_source, (k) => SRC[k])}</select></label>
      <label class="cl-chk"><input type="checkbox" data-k="auto_refill" ${f.auto_refill ? "checked" : ""} ${dis}> queue खाली हो तो radar / AI से अपने-आप भरें</label>
      <label class="wide">Niche (AI ideas के लिए)<input data-k="niche" value="${esc(f.niche)}" maxlength="600" placeholder="जैसे: छात्रों के लिए पढ़ाई और exam tips" ${dis}></label>
      <label class="wide">हर video के notes (तथ्य, लहजा)<textarea data-k="notes" maxlength="2000" style="min-height:60px" ${dis}>${esc(f.notes)}</textarea></label>
    </div>
    <h2 style="margin-top:.9rem">📤 मंज़ूरी के बाद कहाँ जाए</h2><div class="cl-f">
      ${CL.data.platforms.map((p) => `<label class="cl-chk"><input type="checkbox" data-plat="${p}" ${(f.platforms[p] || {}).on ? "checked" : ""} ${dis}> ${PLAT[p]}</label>`).join("")}
      <label>YouTube privacy<select data-yt="privacy" ${dis}>${opt(["public", "unlisted", "private"], yt.privacy || "public")}</select></label>
      <label>कब post हो<select data-k="publish_timing" ${dis}>${opt(["slots", "asap"], f.publish_timing, (k) => k === "slots" ? "channel के posting slots पर" : "मंज़ूरी के तुरंत बाद")}</select></label>
    </div>
    <p class="cl-note">Platform Channels → Connections में जुड़ा हो तभी post बनती है। Title / description / hashtags हर platform के लिए अलग बनते हैं।</p>
    <h2 style="margin-top:.9rem">🛑 खर्च की रोक</h2><div class="cl-f">
      <label>इस series का महीने का खर्च max ($, खाली = कोई सीमा नहीं)<input type="number" min="0" step="0.5" data-s="max_usd_month" value="${f.spend.max_usd_month ?? ""}" ${dis}></label>
      <label>कुल खर्च-सीमा में इतना बचा रहे ($)<input type="number" min="0" step="0.05" data-s="min_left_usd" value="${f.spend.min_left_usd}" ${dis}></label>
      <label class="cl-chk"><input type="checkbox" data-k="active" ${f.active ? "checked" : ""} ${dis}> <b>चालू</b> (समय पर अपने-आप बने)</label>
    </div>
    ${isNew ? `<label style="margin-top:.6rem;display:flex;flex-direction:column;gap:.2rem;font-size:.72rem;color:var(--muted)">पहले topics (हर line पर एक; TAB के बाद notes)<textarea id="cl-first" placeholder="सुबह की 3 आदतें&#10;पानी कब पिएँ&#9;खाली पेट 2 गिलास"></textarea></label>` : ""}
    ${ro ? "" : `<div class="cl-acts" style="margin-top:.7rem"><button class="btn primary" id="cl-save">${isNew ? "✓ Series बनाएँ" : "💾 Save"}</button>${isNew ? "" : `<button class="btn danger quiet" id="cl-del">🗑 Series हटाएँ</button>`}<span class="small muted" id="cl-dirty"></span></div>`}
  </section>`;
  if (isNew) {
    root().innerHTML = `<div class="pghead"><div><p class="small" style="margin:0"><a href="#/calendar">← Content Calendar</a></p><h1>नई series</h1></div></div>${settings}`;
    bindSettings(); return;
  }
  const d = CL.cur; const s = d.series;
  const q = d.queue.map((t, i) => `<div class="cl-row" data-tid="${esc(t.id)}"><span class="n">${i + 1}</span><span class="t">${esc(t.topic)}${t.notes ? `<small>${esc(t.notes)}</small>` : ""}${t.source !== "manual" ? `<small>स्रोत: ${esc(t.source)}</small>` : ""}</span>
      ${ro ? "" : `<span class="b"><button class="btn small quiet" data-up="${i}" title="ऊपर" aria-label="ऊपर">↑</button><button class="btn small quiet" data-down="${i}" title="नीचे" aria-label="नीचे">↓</button><button class="btn small quiet" data-edit="${esc(t.id)}" title="बदलें">✎</button><button class="btn small quiet" data-runt="${esc(t.id)}" title="यही अभी बनाएँ">▶</button><button class="btn small quiet" data-skip="${esc(t.id)}" title="छोड़ें">⏭</button><button class="btn small quiet danger" data-delt="${esc(t.id)}" title="हटाएँ">🗑</button></span>`}</div>`).join("");
  const sk = (d.skipped || []).map((t) => `<div class="cl-row"><span class="t">${esc(t.topic)}</span>${ro ? "" : `<span class="b"><button class="btn small quiet" data-undo="${esc(t.id)}">↩ वापस queue में</button><button class="btn small quiet danger" data-delt="${esc(t.id)}">🗑</button></span>`}</div>`).join("");
  const up = d.upcoming.map((u) => `<div class="cl-row"><span class="t"><b>${esc(when(u.at))}</b><small>${u.topics.length ? u.topics.map((t) => esc(t.topic)).join(" · ") : esc(u.note || "")}</small></span></div>`).join("") || `<p class="small muted">${s.active ? "कोई समय नहीं" : "Series बंद है — settings में “चालू” करें।"}</p>`;
  const hist = d.history.map((t) => `<div class="cl-row"><span class="t">${esc(t.topic)}<small>${t.started_at ? esc(when(t.started_at)) : ""}${t.meta?.error ? " · " + esc(t.meta.error) : ""}${t.meta?.publish_note ? " · " + esc(t.meta.publish_note) : ""}${t.meta?.publish_error ? " · ⚠ " + esc(t.meta.publish_error) : ""}${(t.meta?.plan || []).map((p) => ` · ${esc(PLAT[p.platform] || p.platform)} ${p.when ? esc(when(p.when)) : "जल्द"}`).join("")}</small></span>
      ${stChip(t.status)}${t.project ? `<a class="btn small ${t.status === "awaiting_approval" ? "primary" : "quiet"}" href="#/projects/${encodeURIComponent(t.project.id)}">${t.status === "awaiting_approval" ? "देखें और मंज़ूरी दें" : "project"}</a>` : ""}${!ro && t.status === "failed" ? `<button class="btn small quiet" data-undo="${esc(t.id)}" title="फिर से queue में">↻</button>` : ""}</div>`).join("") || `<p class="small muted">अभी कोई video नहीं बनी।</p>`;
  const logs = (s.log || []).map((l) => `<div>${esc(when(l.at))} — ${esc(l.text)}</div>`).join("") || "<div>—</div>";
  root().innerHTML = `<div class="pghead"><div><p class="small" style="margin:0"><a href="#/calendar">← Content Calendar</a></p><h1>🗓 ${esc(s.name)}</h1>
      <p class="muted small">${esc(patName(s.pattern_id))} · ${esc(cadText(s.cadence))} · ${s.active ? "● चालू" : "○ बंद"} · इस महीने का खर्च $${(d.spend_month || 0).toFixed(2)}</p></div>
      ${ro ? "" : `<div class="cl-acts"><button class="btn primary" id="cl-run">▶ अभी चलाएँ</button></div>`}</div>
    <div class="cl-wrap"><div>
      <section class="cl-box"><h2>📝 Topics की queue <span class="small muted">(${d.queue.length})</span></h2>
        ${ro ? "" : `<textarea id="cl-paste" placeholder="हर line पर एक topic — कई एक साथ चिपकाएँ&#10;notes देने हों तो topic के बाद TAB, या CSV: topic,notes"></textarea>
        <div class="cl-acts" style="margin-top:.4rem"><select id="cl-fmt" style="width:auto"><option value="lines">हर line = topic</option><option value="csv">CSV (topic,notes)</option></select><button class="btn" id="cl-add">+ queue में जोड़ें</button></div>`}
        <div class="cl-list">${q || `<p class="small muted">queue खाली है।</p>`}</div>
        ${sk ? `<details style="margin-top:.6rem"><summary class="small muted">छोड़े हुए (${d.skipped.length})</summary><div class="cl-list">${sk}</div></details>` : ""}
      </section>
      ${ro ? "" : `<section class="cl-box"><h2>💡 Topic ideas</h2>
        <div class="cl-acts"><select id="cl-isrc" style="width:auto"><option value="ai">AI (niche से)</option><option value="radar">Trend radar</option></select><input id="cl-in" type="number" min="1" max="20" value="5" style="width:5rem"><button class="btn" id="cl-ideas">ideas लाएँ</button></div>
        <div id="cl-ilist" class="cl-list"></div></section>`}
      ${settings}
    </div><div>
      <section class="cl-box"><h2>⏰ आने वाले runs</h2><div class="cl-up">${up}</div></section>
      <section class="cl-box"><h2>📚 History</h2><p class="small muted" style="margin:0 0 .3rem">“देखें और मंज़ूरी दें” → project में video देखें → Approve। उसके बाद ही post queue में जाती है।</p><div class="cl-list">${hist}</div></section>
      <section class="cl-box"><h2>🧾 Log</h2><div class="cl-log">${logs}</div></section>
    </div></div>`;
  bindSettings(); bindQueue();
}

function readForm() {
  const f = CL.form;
  $$("[data-k]", root()).forEach((el) => {
    const k = el.dataset.k;
    if (el.type === "checkbox") f[k] = el.checked; else if (el.type === "number") f[k] = +el.value; else f[k] = el.value;
  });
  if (!f.channel_id) f.channel_id = null;
  const tz = $("[data-c=timezone]", root()); if (tz) f.cadence.timezone = tz.value.trim() || "Asia/Kolkata";
  const tm = $("#cl-times", root()); if (tm) f.cadence.times = tm.value.split(/[,\s]+/).filter(Boolean);
  $$("[data-plat]", root()).forEach((el) => { f.platforms[el.dataset.plat] = { ...(f.platforms[el.dataset.plat] || {}), on: el.checked }; });
  const pv = $("[data-yt=privacy]", root()); if (pv) f.platforms.youtube = { ...(f.platforms.youtube || {}), privacy: pv.value };
  $$("[data-s]", root()).forEach((el) => { f.spend[el.dataset.s] = el.value === "" ? null : +el.value; });
  return f;
}

function bindSettings() {
  const mark = () => { CL.dirty = true; const m = $("#cl-dirty"); if (m) m.textContent = "बदलाव save नहीं हुए"; };
  $$(".cl-box input, .cl-box select, .cl-box textarea", root()).forEach((el) => { if (!["cl-paste", "cl-fmt", "cl-isrc", "cl-in", "cl-first"].includes(el.id) && !el.closest("#cl-ilist")) el.addEventListener("input", mark); });
  $$("#cl-days button").forEach((b) => (b.onclick = () => {
    readForm(); const d = b.dataset.day; const days = CL.form.cadence.days;
    CL.form.cadence.days = d === "all" ? [...CL.data.days] : days.includes(d) ? days.filter((x) => x !== d) : CL.data.days.filter((x) => x === d || days.includes(x));
    if (!CL.form.cadence.days.length) CL.form.cadence.days = [d === "all" ? "mon" : d];
    $$("#cl-days button").forEach((x) => x.classList.toggle("on", CL.form.cadence.days.includes(x.dataset.day)));
    mark();
  }));
  const sv = $("#cl-save"); if (sv) sv.onclick = save;
  const del = $("#cl-del"); if (del) del.onclick = async () => {
    if (!confirm("यह series और इसकी topic queue हटाएँ? बनी हुई videos (projects) बनी रहेंगी।")) return;
    try { await ctx.api("DELETE", `/calendar/series/${encodeURIComponent(CL.cur.series.id)}`); ctx.toast("series हटाई"); ctx.go("/calendar"); } catch (e) { ctx.toast(e.message); }
  };
}

async function save() {
  const f = readForm(); const b = $("#cl-save"); if (b) b.disabled = true;
  const body = { name: f.name, pattern_id: f.pattern_id, channel_id: f.channel_id, active: f.active, cadence: f.cadence, per_run: f.per_run, max_per_day: f.max_per_day,
    max_open: f.max_open, topic_source: f.topic_source, auto_refill: f.auto_refill, niche: f.niche, notes: f.notes, platforms: f.platforms,
    publish_timing: f.publish_timing, spend: f.spend };
  try {
    if (!CL.cur) {
      const first = $("#cl-first")?.value || "";
      const s = await ctx.api("POST", "/calendar/series", { ...body, topics: first });
      ctx.toast("Series बनी ✓"); ctx.go(`/calendar/${encodeURIComponent(s.id)}`);
    } else {
      await ctx.api("PUT", `/calendar/series/${encodeURIComponent(CL.cur.series.id)}`, body);
      ctx.toast("Save हुआ ✓"); load();
    }
  } catch (e) { ctx.toast(e.message); if (b) b.disabled = false; }
}

function bindQueue() {
  const id = CL.cur.series.id; const api = ctx.api;
  const act = async (fn, okMsg) => { try { const r = await fn(); if (okMsg) ctx.toast(typeof okMsg === "function" ? okMsg(r) : okMsg); } catch (e) { ctx.toast(e.message); } load(); };
  const add = $("#cl-add"); if (add) add.onclick = () => { const text = $("#cl-paste").value; if (!text.trim()) { ctx.toast("पहले topics लिखें"); return; }
    act(() => api("POST", `/calendar/series/${encodeURIComponent(id)}/topics`, { text, format: $("#cl-fmt").value }), (r) => `${r.added} topic जुड़े`); };
  const run = $("#cl-run"); if (run) run.onclick = () => { run.disabled = true; act(() => api("POST", `/calendar/series/${encodeURIComponent(id)}/run-now`, {}), (r) => `${r.started.length} video बनना शुरू — History में देखें`); };
  const ids = CL.cur.queue.map((t) => t.id);
  const move = (i, j) => { if (j < 0 || j >= ids.length) return; const o = [...ids]; [o[i], o[j]] = [o[j], o[i]]; act(() => api("POST", `/calendar/series/${encodeURIComponent(id)}/reorder`, { ids: o })); };
  $$("[data-up]").forEach((b) => (b.onclick = () => move(+b.dataset.up, +b.dataset.up - 1)));
  $$("[data-down]").forEach((b) => (b.onclick = () => move(+b.dataset.down, +b.dataset.down + 1)));
  $$("[data-edit]").forEach((b) => (b.onclick = () => { const t = CL.cur.queue.find((x) => x.id === b.dataset.edit); const v = prompt("Topic बदलें", t.topic); if (v == null || !v.trim()) return;
    const n = prompt("Notes (खाली छोड़ सकते हैं)", t.notes || ""); act(() => api("PUT", `/calendar/topics/${encodeURIComponent(t.id)}`, { topic: v, notes: n ?? t.notes }), "बदला ✓"); }));
  $$("[data-skip]").forEach((b) => (b.onclick = () => act(() => api("POST", `/calendar/topics/${encodeURIComponent(b.dataset.skip)}/skip`, {}), "छोड़ा")));
  $$("[data-undo]").forEach((b) => (b.onclick = () => act(() => api("POST", `/calendar/topics/${encodeURIComponent(b.dataset.undo)}/skip`, { undo: true }), "queue के आख़िर में")));
  $$("[data-delt]").forEach((b) => (b.onclick = () => { if (confirm("यह topic हटाएँ?")) act(() => api("DELETE", `/calendar/topics/${encodeURIComponent(b.dataset.delt)}`), "हटाया"); }));
  $$("[data-runt]").forEach((b) => (b.onclick = () => act(() => api("POST", `/calendar/series/${encodeURIComponent(id)}/run-now`, { topic_id: b.dataset.runt }), "video बनना शुरू")));
  const ib = $("#cl-ideas"); if (ib) ib.onclick = async () => {
    ib.disabled = true; ib.textContent = "⏳ ढूँढ रहे हैं…";
    try {
      const r = await api("POST", `/calendar/series/${encodeURIComponent(id)}/ideas`, { source: $("#cl-isrc").value, count: +$("#cl-in").value || 5 });
      CL.ideas = r.ideas || [];
      $("#cl-ilist").innerHTML = CL.ideas.length ? CL.ideas.map((t, i) => `<label class="cl-row cl-chk"><input type="checkbox" data-idea="${i}" checked><span class="t">${esc(t.topic)}${t.notes ? `<small>${esc(t.notes)}</small>` : ""}</span></label>`).join("") +
        `<div class="cl-acts"><button class="btn primary small" id="cl-iadd">✓ चुने हुए queue में जोड़ें</button></div>` : `<p class="cl-note">${esc(r.note || "कुछ नहीं मिला")}</p>`;
      const ia = $("#cl-iadd"); if (ia) ia.onclick = () => { const pick = $$("[data-idea]").filter((x) => x.checked).map((x) => CL.ideas[+x.dataset.idea]);
        if (!pick.length) return; act(() => api("POST", `/calendar/series/${encodeURIComponent(id)}/topics`, { topics: pick, source: $("#cl-isrc").value }), (x) => `${x.added} topic जुड़े`); };
    } catch (e) { ctx.toast(e.message); }
    ib.disabled = false; ib.textContent = "ideas लाएँ";
  };
}
