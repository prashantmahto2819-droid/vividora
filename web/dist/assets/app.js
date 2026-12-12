// Vividora dashboard — plain JS, no build step. Served by the API from web/dist.
import * as ED from "./editor.js";
import * as REC from "./record.js";
import * as TH from "./thumbs.js";
import * as VO from "./voice.js";
import * as FT from "./fonts.js";
import * as CHS from "./chars.js";
import * as SCN from "./scenes.js";
import * as TL from "./tools.js";
import * as LRN from "./learn.js";
let B3 = null, AIT = null, TLE = null; // ./blender3d.js, ./aitools.js — loaded when their page opens
// 3D Studio (characters / scenes): lazy — three.js (~700 KB) only loads when the page opens
const C3D = { mod: null, async mount(kind, root, ctx) { const ui = await import("./chars3d-ui.js"); const sc = await import("./scenes3d.js"); this.mod = { ui, sc }; return kind === "scenes3d" ? sc.mountScenes(root, ctx) : ui.mountStudio(root, ctx); },
  unmount() { this.mod?.ui.unmountStudio(); this.mod?.sc.unmountScenes(); } };

const S = { token: null, user: null, ws: null, projects: [], project: null, presets: null, channels: [], channel: localStorage.getItem("vividora_channel") || "",
            route: parseRoute(), poll: null, upload: null, playhead: 0, status: null, users: null, activity: null,
            sel: new Set(), pview: lsGet("vividora_pview") || "grid", pq: "", pch: "", overview: null, pubs: null, calOff: 0, pubTab: "queue" };
const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (t) => { t = Math.max(0, t || 0); const m = Math.floor(t / 60), s = (t % 60); return `${m}:${s < 10 ? "0" : ""}${s.toFixed(1)}`; };
const fmtDur = (t) => { t = Math.round(t || 0); const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), s = t % 60; return `${h ? h + ":" + String(m).padStart(2, "0") : m}:${String(s).padStart(2, "0")}`; };
const gb = (b) => b >= 1024 ** 3 ? (b / 1024 ** 3).toFixed(1) + " GB" : (b / 1024 ** 2).toFixed(0) + " MB";
function lsGet(k) { try { return localStorage.getItem(k); } catch { return null; } }
function lsSet(k, v) { try { localStorage.setItem(k, v); } catch {} }
function relTime(iso) {
  if (!iso) return ""; const d = (Date.now() - new Date(iso).getTime()) / 1000;
  if (d < 60) return "अभी"; if (d < 3600) return `${Math.floor(d / 60)} मिनट पहले`; if (d < 86400) return `${Math.floor(d / 3600)} घंटे पहले`;
  if (d < 86400 * 7) return `${Math.floor(d / 86400)} दिन पहले`; return new Date(iso).toLocaleDateString("hi-IN", { day: "numeric", month: "short" });
}
const STATUS = {
  uploading: ["Upload अधूरा", ""], preparing: ["जाँच हो रही है", "working"], transcribing: ["Transcript बन रहा है", "working"],
  cutting: ["कट ढूँढे जा रहे हैं", "working"], review_cuts: ["कट जाँचें", "review"], rendering: ["Render हो रहा है", "working"],
  review_output: ["मंज़ूरी बाकी", "review"], approved: ["मंज़ूर", "approved"], failed: ["रुक गया", "failed"],
};
const WORKING = ["preparing", "transcribing", "cutting", "rendering"];
const JOBK = { prepare: "जाँच और preview", transcribe: "Transcript", autocut: "कट ढूँढना", render: "Render", shorts_plan: "Shorts ढूँढना", publish: "Publish", montage: "Montage", montage_plan: "Beat plan", matte: "Cutout", yt_shorts: "YouTube → Shorts" };

// ---------- icons (stroke, 24 grid) ----------
const IC = {
  home: '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  rec: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4" fill="currentColor"/>',
  upload: '<path d="M12 16V4m0 0-4.5 4.5M12 4l4.5 4.5"/><path d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/>',
  music: '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
  cube: '<path d="M12 3 3 7.5v9L12 21l9-4.5v-9z"/><path d="M3 7.5 12 12l9-4.5M12 12v9"/>',
  zip: '<path d="M4 20V8l4-4h12v16z"/><path d="M8 4v4H4"/><path d="M15 20v-5h-4v5"/><path d="M9 9h2M9 12h2"/>',
  person: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  clap: '<path d="M4 9h16v11H4z"/><path d="M4 9l2-5 14 2-2 3"/><path d="M8 4l2 5M13 4.5l2 4.5"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/>',
  bulb: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
  trend: '<path d="m3 17 6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  send: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/><path d="m10 15 2 2 3-4"/>',
  lib: '<path d="M4 5a1 1 0 0 1 1-1h4l2 2h8a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1z"/>',
  tv: '<rect x="2" y="6" width="20" height="14" rx="2"/><path d="m8 2 4 4 4-4"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/>',
  pulse: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7M12 17h.01"/>',
  film: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>', plus: '<path d="M12 5v14M5 12h14"/>', out: '<path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4M10 17l5-5-5-5M15 12H3"/>',
  dots: '<circle cx="5" cy="12" r="1.6" fill="currentColor"/><circle cx="12" cy="12" r="1.6" fill="currentColor"/><circle cx="19" cy="12" r="1.6" fill="currentColor"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>', search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
};
const ic = (n, cls = "") => `<svg class="ic ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${IC[n] || ""}</svg>`;

// ---------- api ----------
async function api(method, path, body, raw) {
  const h = {};
  if (S.token) h.authorization = "Bearer " + S.token;
  if (raw) h["content-type"] = "application/octet-stream"; else if (body) h["content-type"] = "application/json";
  if (raw && raw.offset != null) h["x-offset"] = raw.offset;
  if (raw && raw.sha256) h["x-sha256"] = raw.sha256;
  const r = await fetch("/api" + path, { method, headers: h, body: raw ? raw.data : body ? JSON.stringify(body) : undefined });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) { if (r.status === 401 && S.token) { logout(); } throw Object.assign(new Error(data.error || r.statusText), data); }
  return data;
}
function logout() { S.token = null; S.user = null; localStorage.removeItem("vividora_token"); go("/"); render(); }
function toast(msg, ms = 2600) {
  let c = document.getElementById("toast-container");
  if (!c) { c = document.createElement("div"); c.id = "toast-container"; c.className = "toast-container"; document.body.appendChild(c); }
  const t = document.createElement("div"); t.className = "toast";
  const span = document.createElement("span"); span.textContent = msg; t.appendChild(span);
  const x = document.createElement("span"); x.className = "toast-x"; x.textContent = "×"; t.appendChild(x);
  const dismiss = () => { if (t._dismissed) return; t._dismissed = true; t.classList.add("toast-out"); t.addEventListener("animationend", () => t.remove()); };
  t.addEventListener("click", dismiss);
  c.appendChild(t);
  if (ms > 0) setTimeout(dismiss, ms);
  // keep max 5 visible
  const all = c.querySelectorAll(".toast:not(.toast-out)");
  if (all.length > 5) { for (let i = 0; i < all.length - 5; i++) { all[i]._dismissed = true; all[i].classList.add("toast-out"); all[i].addEventListener("animationend", () => all[i].remove()); } }
}

// ---------- routing ----------
function parseRoute() {
  const full = location.hash.replace(/^#/, "") || "/"; const [p, qs] = full.split("?");
  const [, kind, id] = p.match(/^\/(projects|users|status|new|settings|plan|analytics|record|library|thumbs|templates|publish|trends|help|account|compress|billing|admin|signup|forgot|reset|characters3d|scenes3d|characters|scenes|copilot|yt-shorts|documentary|voicestudio|image3d|api|fonts|blender3d|aitools|timeline)?\/?([^/]*)/) || [];
  return { kind: kind || "home", id, q: new URLSearchParams(qs || "") };
}
function go(path) { location.hash = path; }
window.addEventListener("hashchange", () => { S.route = parseRoute(); document.body.classList.remove("nav-open"); closeMenu(); load().catch((e) => toast(e.message)).then(render); });

// ---------- data ----------
async function load() {
  if (!S.token) return;
  const r = S.route;
  if (!S.presets) { S.presets = await api("GET", "/presets").catch(() => null); FT.loadCatalog(api).catch(() => {}); } // @font-face for the whole font pack (each file downloads only when used)
  S.channels = await api("GET", "/channels").catch(() => []);
  if (!S.channels.find((c) => c.id === S.channel)) S.channel = S.channels[0]?.id || "";
  const allCh = r.kind === "projects" && !r.id && S.pch === "all";
  const chQ = S.channel && S.channels.length > 1 && !allCh ? `?channel=${S.pch && S.pch !== "all" && r.kind === "projects" ? S.pch : S.channel}` : "";
  S.projects = await api("GET", "/projects" + chQ);
  const ovQ = S.channels.length > 1 ? `?channel=${S.channel}` : "";
  if (r.kind === "home") { const [t, i, a, o] = await Promise.all([api("GET", "/trends").catch(() => ({ trends: [] })), api("GET", `/ideas?channel=${S.channel}`).catch(() => []), api("GET", `/analytics?channel=${S.channel}`).catch(() => ({ videos: [] })), api("GET", "/overview" + ovQ).catch(() => null)]); S.homeTrends = t.trends || []; S.ideas = i; S.analytics = a; S.overview = o; }
  if (r.kind === "projects" && r.id) {
    // Progressive loading: project detail parallel में लाओ, editor skeleton पहले दिखाओ
    const projPromise = api("GET", "/projects/" + r.id).catch(() => null);
    // अगर editor पहले से open नहीं है तो loading skeleton दिखाओ
    if (app.dataset.mode !== "editor:" + r.id) {
      app.dataset.mode = "editor:" + r.id; app.innerHTML = `<div id="edroot"><div style="display:flex;align-items:center;justify-content:center;height:80vh;color:var(--muted,#888);font-size:1.1rem">⏳ Project लोड हो रहा है…</div></div>`;
    }
    S.project = await projPromise;
  } else S.project = null;
  if (r.kind === "status") { S.status = await api("GET", "/status"); S.activity = await api("GET", "/activity"); }
  if (r.kind === "users" || (r.kind === "account" && S.user?.role === "admin")) S.users = await api("GET", "/users").catch(() => []);
  if (r.kind === "users" || r.kind === "library") S.teams = await api("GET", "/teams").catch(() => ({ teams: [], scopes: [{ id: "ws", label: "साझा — सबके लिए" }] }));
  if (r.kind === "users" && S.user?.role === "admin") S.invites = await api("GET", "/invites").catch(() => []);
  if (r.kind === "billing" || r.kind === "account") S.planInfo = await api("GET", "/plan").catch(() => null);
  if (r.kind === "admin" && S.user?.role === "admin") { const [w, a, b] = await Promise.all([api("GET", "/admin/workspaces").catch(() => null), api("GET", "/admin/audit?limit=150").catch(() => []), api("GET", "/admin/backups").catch(() => null)]); S.adminWs = w; S.audit = a; S.backups = b; }
  if (r.kind === "plan") { const [t, i, n, rf] = await Promise.all([api("GET", "/trends").catch(() => ({ trends: [], setup: {} })), api("GET", `/ideas?channel=${S.channel}`).catch(() => []), api("GET", "/notify").catch(() => ({})), api("GET", "/refs").catch(() => [])]); S.trends = t; S.ideas = i; S.notify = n; S.refs = rf; }
  if (r.kind === "trends") { S.trends = await api("GET", "/trends").catch(() => ({ trends: [], setup: {} })); S.radar = S.channel ? await api("GET", `/radar?channel=${S.channel}`).catch(() => null) : null; }
  if (r.kind === "publish") { const [o, p] = await Promise.all([api("GET", "/overview" + ovQ).catch(() => null), api("GET", "/publications" + ovQ).catch(() => [])]); S.overview = o; S.pubs = p; }
  if (r.kind === "library") S.lib = await api("GET", `/library?channel=${S.channel}`).catch(() => []);
  if (r.kind === "templates" && !r.id) { const q = S.tplFilter || {}; S.tpls = await api("GET", `/templates?${new URLSearchParams(Object.fromEntries(Object.entries(q).filter(([, v]) => v)))}`).catch(() => ({ templates: [], formats: {}, industries: {}, fields: {} })); if (S.tplTab === "trends") S.trendTpl = await api("GET", "/trends/templates").catch(() => null); }
  if (r.kind === "compress") { const [c, src] = await Promise.all([api("GET", "/compress").catch(() => ({ jobs: [], presets: {} })), api("GET", "/compress/sources").catch(() => [])]); S.comp = c; S.compSrc = src; }
  if (r.kind === "yt-shorts") { S.ytShorts = await api("GET", "/yt-shorts").catch(() => ({ jobs: [] })); }
  if (r.kind === "analytics") S.analytics = await api("GET", `/analytics?channel=${S.channel}`).catch(() => ({ videos: [], learn: {} }));
  if (r.kind === "dashboard") S.dash = await api("GET", `/dashboard?channel=${S.channel}`).catch(() => ({ projects: {}, publishes: {}, renders: {}, storage: {}, recent: [], weekly: [], templates: [] }));
  if (r.kind === "copilot") { const [h, a] = await Promise.all([api("GET", `/copilot/hooks?channel=${S.channel}`).catch(() => []), api("GET", `/copilot/audit?channel=${S.channel}`).catch(() => null)]); S.copilotHooks = h; S.copilotAudit = a; }
  if (r.kind === "settings") { S.conns = await api("GET", "/connections").catch(() => ({ connections: [], setup: {} })); S.brand = await api("GET", `/brand?channel=${S.channel}`).catch(() => ({})); S.lib = await api("GET", "/library").catch(() => []); const sc = S.channel ? await api("GET", `/schedule?channel=${S.channel}`).catch(() => null) : null; if (!sc || sc.channel_id !== S.sched?.channel_id) S.schedEdit = null; S.sched = sc; S.notify = await api("GET", "/notify").catch(() => null); }
  const ids = new Set(S.projects.map((p) => p.id)); for (const id of [...S.sel]) if (!ids.has(id)) S.sel.delete(id);
  schedulePoll();
}
function schedulePoll() {
  clearTimeout(S.poll);
  const busy = S.project && (WORKING.includes(S.project.status) || (S.project.jobs || []).some((j) => ["queued", "running"].includes(j.status)));
  const anyBusy = S.projects.some((p) => WORKING.includes(p.status) || (p.settings?.autopilot && p.meta?.autopilot?.stage && p.meta.autopilot.stage !== "ready")) || (S.route.kind === "home" && (S.overview?.jobs || []).length);
  const compBusy = S.route.kind === "compress" && (S.comp?.jobs || []).some((j) => ["queued", "running"].includes(j.status));
  const ytBusy = S.route.kind === "yt-shorts" && (S.ytShorts?.jobs || []).some((j) => ["queued", "running"].includes(j.status));
  if (busy || anyBusy || compBusy || ytBusy || S.route.kind === "status") S.poll = setTimeout(() => load().then(renderSoft), busy || compBusy || ytBusy ? 2500 : 6000);
}
// a background poll must never wipe a form someone is filling in: the upload/montage page keeps chosen files in memory
function renderSoft() { if ((document.activeElement && ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) || $("#pmenu") || ["thumbs", "new", "record", "templates", "characters", "scenes", "characters3d", "scenes3d", "voicestudio", "image3d", "api", "documentary", "fonts", "blender3d", "aitools", "timeline"].includes(S.route.kind) || $("[data-keep]")) { schedulePoll(); return; } render(); }

// ---------- shell: left nav, mobile top bar + tab bar ----------
// Sidebar, grouped by what you are doing. Every section folds (click its name); the one you are in is always open.
const NAV = [
  [null, [["home", "#/", "home", "Home"], ["projects", "#/projects", "grid", "Projects"]]],
  ["वीडियो बनाएँ", [["record", "#/record", "rec", "Record", 1], ["timeline", "#/timeline", "film", "Timeline Editor", 1], ["new", "#/new", "upload", "Upload", 1], ["montage", "#/new?type=montage", "music", "Montage", 1], ["yt-shorts", "#/yt-shorts", "film", "YT → Shorts", 1], ["documentary", "#/documentary", "film", "Auto Documentary", 1], ["compress", "#/compress", "zip", "Compress", 1]]],
  ["Design · आवाज़ · 3D", [["thumbs", "#/thumbs", "image", "Thumbnails"], ["fonts", "#/fonts", "image", "Font Studio (हिंदी)"], ["templates", "#/templates", "image", "Templates"], ["voicestudio", "#/voicestudio", "music", "Voice Studio (TTS)", 1], ["characters", "#/characters", "person", "Characters", 1], ["scenes", "#/scenes", "clap", "Scenes", 1], ["characters3d", "#/characters3d", "cube", "3D Studio", 1], ["image3d", "#/image3d", "cube", "Image → 3D (.glb)", 1], ["blender3d", "#/blender3d", "cube", "Blender 3D (असली 3D)", 1], ["aitools", "#/aitools", "image", "AI Tools (photo/video)", 1]]],
  ["Channel बढ़ाएँ", [["plan", "#/plan", "bulb", "Plan"], ["trends", "#/trends", "trend", "Trends"], ["analytics", "#/analytics", "chart", "Analytics"], ["dashboard", "#/dashboard", "grid", "Dashboard"], ["copilot", "#/copilot", "pulse", "Copilot"], ["publish", "#/publish", "send", "Publish"]]],
  ["Library & Brand", [["library", "#/library", "lib", "Library"], ["settings", "#/settings", "tv", "Channels & Brand"]]],
  ["Settings", [["account", "#/account", "gear", "Account & Security"], ["api", "#/api", "gear", "API & Keys", 1], ["users", "#/users", "tv", "Users", 2], ["status", "#/status", "pulse", "Status"], ["help", "#/help", "help", "सीखें (Tutorials)"]]],
];
// the pages of the "Settings" family link to each other from a strip at the top of each
function settingsHub() {
  const k = S.route.kind; const items = [["account", "#/account", "Account & Security"], ["settings", "#/settings", "Channels & Brand"], ["api", "#/api", "API & Keys"], ...(S.user?.role === "admin" ? [["users", "#/users", "Users"]] : []), ["status", "#/status", "Status"], ["library", "#/library", "Library"]];
  return `<nav class="hub" aria-label="Settings">${items.map(([id, href, l]) => `<a href="${href}" class="${k === id ? "on" : ""}">${l}</a>`).join("")}</nav>`;
}
const HUB_PAGES = ["account", "settings", "api", "users", "status"];
function navFold() { try { return JSON.parse(localStorage.getItem("vividora_navfold") || "{}"); } catch { return {}; } }
function navActive(id) {
  const k = S.route.kind; const mont = /type=montage/.test(location.hash);
  if (id === "montage") return k === "new" && mont; if (id === "edit") return k === "new" && /quick=1/.test(location.hash); if (id === "new") return k === "new" && !mont && !/quick=1/.test(location.hash);
  return k === id;
}
function shellHTML(main, wide = false) {
  const canEdit = S.user.role !== "viewer";
  const review = S.projects.filter((p) => p.status === "review_cuts" || p.status === "review_output").length;
  const badges = { projects: review || "", publish: (S.overview?.upcoming || []).length || "" };
  const chn = S.channels.find((c) => c.id === S.channel);
  const initials = (S.user.name || "?").split(/\s+/).map((x) => x[0]).slice(0, 2).join("").toUpperCase();
  return `<div class="app2">
    <aside class="nav" id="nav" aria-label="मुख्य menu">
      <div class="nav-head"><a class="brand" href="#/"><i></i>Vividora</a></div>
      ${canEdit ? `<a class="btn primary nav-new" href="#/new">${ic("plus")} नया वीडियो</a>` : ""}
      ${S.channels.length ? `<div class="chsw"><span class="chdot" style="background:${esc(chn?.color || "#F2B33D")}"></span><select id="ch-switch" title="channel">${S.channels.map((c) => `<option value="${c.id}" ${c.id === S.channel ? "selected" : ""}>${esc(c.name)}${c.handle ? " · " + esc(c.handle) : ""}</option>`).join("")}</select></div>` : ""}
      <nav class="nav-list">${(() => { const fold = navFold(); return NAV.map(([sec, items]) => { const vis = items.filter((it) => it[4] === 2 ? S.user.role === "admin" : (!it[4] || canEdit)); if (!vis.length) return "";
          const here = vis.some((it) => navActive(it[0])); const shut = sec && fold[sec] && !here;
          return `${sec ? `<button class="nav-sec ${shut ? "shut" : ""}" data-navsec="${esc(sec)}" aria-expanded="${!shut}"><span>${sec}</span><i>▾</i></button>` : ""}<div class="nav-grp" ${shut ? "hidden" : ""}>${vis.map(([id, href, icon, label]) => `<a class="nav-item ${navActive(id) ? "on" : ""}" href="${href}">${ic(icon)}<span>${label}</span>${badges[id] ? `<em>${badges[id]}</em>` : ""}</a>`).join("")}</div>`; }).join(""); })()}</nav>
      <div class="nav-foot"><span class="avatar">${esc(initials)}</span><span class="nav-user"><b>${esc(S.user.name)}</b><span class="small muted">${S.user.role}</span></span><button class="ibtn" id="logout" title="Log out करें" aria-label="Log out करें">${ic("out")}</button></div>
    </aside>
    <div class="nav-scrim" id="nav-scrim"></div>
    <header class="topbar"><button class="ibtn" id="nav-open" aria-label="Menu खोलें">${ic("menu")}</button><a class="brand" href="#/"><i></i>Vividora</a>${canEdit ? `<a class="btn primary small" href="#/new">${ic("plus")} नया</a>` : "<span></span>"}</header>
    <main class="main ${wide ? "wide" : ""}">${HUB_PAGES.includes(S.route.kind) ? settingsHub() : ""}${main}</main>
    <nav class="tabbar">${[["home", "#/", "home", "Home"], ["projects", "#/projects", "grid", "Projects"], ["record", "#/record", "rec", "Record"], ["thumbs", "#/thumbs", "image", "Thumbnail"], ["more", "", "menu", "और"]].map(([id, href, icon, label]) => id === "more" ? `<button class="tab" id="tab-more">${ic(icon)}<span>${label}</span></button>` : `<a class="tab ${navActive(id) ? "on" : ""} ${id === "record" ? "tab-rec" : ""}" href="${href}">${ic(icon)}<span>${label}</span></a>`).join("")}</nav>
  </div>`;
}
function bindShell() {
  $("#logout").onclick = logout;
  const chs = $("#ch-switch"); if (chs) chs.onchange = () => { S.channel = chs.value; lsSet("vividora_channel", S.channel); load().then(render); };
  const open = () => document.body.classList.add("nav-open"); const close = () => document.body.classList.remove("nav-open");
  $$("[data-navsec]").forEach((b) => (b.onclick = () => { const f = navFold(); const g = b.nextElementSibling; const shut = !g.hidden; g.hidden = shut; b.classList.toggle("shut", shut); b.setAttribute("aria-expanded", String(!shut)); f[b.dataset.navsec] = shut; try { localStorage.setItem("vividora_navfold", JSON.stringify(f)); } catch { /* private window */ } }));
  $("#nav-open").onclick = open; $("#tab-more").onclick = open; $("#nav-scrim").onclick = close;
}

// ---------- views ----------
const EDITOR_STATUS = ["review_cuts", "rendering", "review_output", "approved"];
// ⓘ in the corner of every page: the lesson of the page (or editor tab) you are on
function learnFab() {
  if (!$("#lrn-css")) { const st = document.createElement("style"); st.id = "lrn-css"; st.textContent = LRN.LEARN_CSS; document.head.appendChild(st); }
  let b = $("#lrn-fab");
  if (!S.token || S.route.kind === "record") { if (b) b.remove(); return; }
  if (!b) { b = document.createElement("button"); b.id = "lrn-fab"; b.className = "lrn-fab"; b.title = "यह कैसे इस्तेमाल करें"; b.setAttribute("aria-label", "इस page का तरीका"); b.textContent = "i"; document.body.appendChild(b);
    b.onclick = () => LRN.openLesson(LRN.lessonKey(S.route, location.hash, document.querySelector(".ed-tabs button.on")?.dataset.tab)); }
  b.classList.toggle("in-editor", S.route.kind === "projects" && !!S.route.id);
}
function render() {
  const app = $("#app");
  closeMenu(); learnFab();
  if (!S.token) { ED.unmount(); TH.unmount(); VO.unmount(); app.dataset.mode = "";
    if (showLanding()) { app.innerHTML = landingView(); bindLanding(); return; }
    app.innerHTML = loginView(); bindLogin(); return; }
  if (S.route.kind === "signup" || S.route.kind === "forgot" || S.route.kind === "reset") { go("/"); return; }
  const r = S.route;
  if (S.user?.role !== "viewer") VO.mount({ api, toast, reload: () => { $("#app").dataset.mode = ""; load().then(render); } });
  document.body.classList.toggle("ed-mode", r.kind === "projects" && !!r.id);
  const detail = r.kind === "projects" && r.id;
  if (r.kind === "record") {
    if (app.dataset.mode !== "record") { ED.unmount(); TH.unmount(); app.dataset.mode = "record"; app.innerHTML = `<div id="recroot"></div>`; REC.mount($("#recroot"), { S, api, esc, toast, go, uploadFile, uploadControl, uploadProgressHtml, gb }); }
    return;
  }
  if (app.dataset.mode === "record") REC.unmount();
  if (r.kind === "thumbs" && r.id) {
    const key = "thumbs:" + r.id;
    if (app.dataset.mode === key) return; // the studio keeps its own state; polling must not wipe it
    ED.unmount(); app.dataset.mode = key; app.innerHTML = shellHTML(`<div id="throot"></div>`, true); bindShell();
    TH.mount($("#throot"), r.id, { S, api, esc, toast, go });
    return;
  }
  if (r.kind === "templates" && r.id) {
    const key = "template:" + r.id;
    if (app.dataset.mode === key) return;
    ED.unmount(); app.dataset.mode = key; app.innerHTML = shellHTML(`<div id="throot"></div>`, true); bindShell();
    TH.mount($("#throot"), null, { S, api, esc, toast, go }, { template: r.id });
    return;
  }
  if ((app.dataset.mode || "").startsWith("thumbs:") || (app.dataset.mode || "").startsWith("template:")) TH.unmount();
  if (r.kind === "characters3d" || r.kind === "scenes3d") {
    // 3D Studio pages keep their own state (live three.js preview); three.js loads only here
    const key = "3d:" + r.kind;
    if (app.dataset.mode === key) return;
    ED.unmount(); C3D.unmount(); app.dataset.mode = key; app.innerHTML = shellHTML(`<div id="c3droot"></div>`, true); bindShell();
    C3D.mount(r.kind, $("#c3droot"), { S, api, esc, toast, go }).catch((e) => toast(e.message));
    return;
  }
  if ((app.dataset.mode || "").startsWith("3d:")) C3D.unmount();
  if (r.kind === "fonts") {
    // Font Studio keeps its own state (text, design, preview canvas)
    if (app.dataset.mode === "fonts") return;
    ED.unmount(); app.dataset.mode = "fonts"; app.innerHTML = shellHTML(`<h2 style="margin:.2rem 0 .3rem">🅰 Font Studio</h2><div id="fsroot"></div>`, true); bindShell();
    FT.mount($("#fsroot"), { S, api, esc, toast }).catch((e) => toast(e.message));
    return;
  }
  if (app.dataset.mode === "fonts") FT.unmount();
  if (r.kind === "blender3d") {
    // Blender 3D page keeps its own state (form, render list with live progress)
    if (app.dataset.mode === "blender3d") return;
    ED.unmount(); app.dataset.mode = "blender3d"; app.innerHTML = shellHTML(`<h2 style="margin:.2rem 0 .3rem">🧊 Blender 3D</h2><div id="b3root"></div>`, true); bindShell();
    import("./blender3d.js").then((m) => { B3 = m; return m.mount($("#b3root"), { S, api, esc, toast, libPut }); }).catch((e) => toast(e.message));
    return;
  }
  if (app.dataset.mode === "blender3d" && B3) B3.unmount();
  if (r.kind === "aitools") {
    if (app.dataset.mode === "aitools") return;
    ED.unmount(); app.dataset.mode = "aitools"; app.innerHTML = shellHTML(`<h2 style="margin:.2rem 0 .3rem">🪄 AI Tools</h2><div id="aitroot"></div>`, true); bindShell();
    import("./aitools.js").then((m) => { AIT = m; return m.mount($("#aitroot"), { S, api, esc, toast }); }).catch((e) => toast(e.message));
    return;
  }
  if (app.dataset.mode === "aitools" && AIT) AIT.unmount();
  if (r.kind === "timeline") {
    if (app.dataset.mode === "timeline") return;
    ED.unmount(); app.dataset.mode = "timeline";
    app.innerHTML = shellHTML(`<div class="pghead"><div><h1>🎞 Timeline Editor</h1><p class="muted">Normal video editor की तरह — videos/photos डालो, क्रम लगाओ, सीधे timeline पर edit। (Publish आपकी मंज़ूरी से ही)</p></div></div><div id="tleroot"></div>`, true); bindShell();
    import("./timeline.js").then((m) => { TLE = m; return m.mount($("#tleroot"), { S, api, esc, toast, go, uploadFile, uploadControl }); }).catch((e) => toast(e.message));
    return;
  }
  if (app.dataset.mode === "timeline" && TLE) TLE.unmount();
  const edKey = S.project ? "editor:" + S.project.id : "";
  // a re-transcribe / re-cut of a project that is already open keeps the editor (it shows the progress and locks editing)
  const reworking = S.project && ["transcribing", "cutting"].includes(S.project.status) && S.project.edl && app.dataset.mode === edKey;
  if (detail && S.project && (EDITOR_STATUS.includes(S.project.status) || reworking) && S.presets) {
    const key = edKey;
    if (app.dataset.mode !== key) { app.dataset.mode = key; app.innerHTML = `<div id="edroot"></div>`; }
    ED.mount($("#edroot"), S.project, { S, api, esc, fmt, toast, load, render, go, stylePreview });
    const top = $(".ed-top-right");
    if (top && !$("#ed-thumb")) top.insertAdjacentHTML("afterbegin", `<a class="btn small ed-thumb" id="ed-thumb" href="#/thumbs/${S.project.id}" title="Thumbnail studio — YouTube thumbnail / Shorts cover">🖼<span> Thumbnail</span></a>`);
    return;
  }
  app.dataset.mode = "shell"; ED.unmount();
  const views = { characters: CHS.view, scenes: SCN.view, compress: compressView, templates: templatesView, new: newView, users: usersView, status: statusView, settings: settingsView, plan: planView, analytics: analyticsView, dashboard: dashboardView, copilot: copilotView, library: libraryView,
                  thumbs: thumbsPickView, publish: publishView, trends: trendsView, help: helpView, account: accountView, billing: billingView, admin: adminView, "yt-shorts": ytShortsView, voicestudio: TL.voiceView, image3d: TL.glbView, api: TL.apiView, documentary: TL.docView };
  const main = detail ? (S.project ? projectView(S.project) : `<div class="empty"><p>यह project नहीं मिला — शायद हटा दिया गया है।</p><a class="btn" href="#/projects">सभी projects</a></div>`) : r.kind === "projects" ? projectsView() : (views[r.kind] || homeView)();
  app.innerHTML = shellHTML(main, ["home", "projects", "thumbs", "publish", "library", "help", "trends", "templates"].includes(r.kind) && !detail);
  bindShell();
  const binds = { new: bindNew, users: bindUsers, settings: bindSettings, plan: bindPlan, analytics: bindAnalytics, dashboard: bindDashboard, copilot: bindCopilot, library: bindLibrary, home: bindHome,
                  publish: bindPublish, trends: bindTrends, account: bindAccount, thumbs: bindCards, compress: bindCompress, templates: bindTemplates, billing: bindBilling, admin: bindAdmin, characters: () => CHS.bind({ S, api, toast, go }), scenes: () => SCN.bind({ S, api, toast, go }), "yt-shorts": bindYtShorts, voicestudio: () => TL.voiceBind({ S, api, toast, go }), image3d: () => TL.glbBind({ S, api, toast, go }), api: () => TL.apiBind({ S, api, toast, go }), help: () => { LRN.learnPageBind(); fetch("/api/app-links").then((r) => r.json()).then((d) => { const b = $("#help-apps"); if (!b) return;
      b.innerHTML = `<section class="card" style="margin-top:1.2rem"><div class="card-h"><h2>📱 App की तरह चलाएँ</h2></div><p class="small muted">Computer (Chrome / Edge): address bar के दाएँ कोने में ⊕ “Install”। Android: menu ⋮ → “Add to Home screen”। iPhone (Safari): Share → “Add to Home Screen”।</p>
        <div class="row" style="flex-wrap:wrap;gap:.5rem">${d.windows ? `<a class="btn small" href="${esc(d.windows)}" target="_blank" rel="noopener">🪟 Windows app download (.exe)</a>` : ""}${d.android ? `<a class="btn small" href="${esc(d.android)}" target="_blank" rel="noopener">🤖 Android app download (.apk)</a>` : ""}</div></section>`; }).catch(() => {}); }, documentary: () => TL.docBind({ S, api, toast, go }) };
  if (detail) { if (S.project) bindProject(S.project); } else if (r.kind === "projects") bindProjects(); else (binds[r.kind] || (() => {}))();
}

// ---------- project cards, ⋯ menu, bulk actions ----------
function pcard(p, opts = {}) {
  const [label, cls] = STATUS[p.status] || [p.status, ""];
  const canEdit = S.user.role !== "viewer" && opts.select !== false;
  const ch = S.channels.length > 1 ? S.channels.find((c) => c.id === p.channel_id) : null;
  const href = opts.href ? opts.href(p) : `#/projects/${p.id}`;
  return `<div class="pc ${S.sel.has(p.id) ? "picked" : ""}" data-pid="${p.id}">
    <div class="pc-thumb"><a class="pc-link" href="${href}" aria-label="${esc(p.title)}"></a>
      ${p.thumb_url ? `<img src="${p.thumb_url}" alt="" loading="lazy">` : `<div class="ph">${ic(p.kind === "montage" ? "music" : "film")}</div>`}
      <span class="pc-status ${cls}">${label}</span>${p.meta?.duration ? `<span class="pc-dur">${fmtDur(p.meta.duration)}</span>` : ""}${p.settings?.autopilot ? `<span class="pc-ap">✈ Autopilot</span>` : ""}
      ${WORKING.includes(p.status) || (p.settings?.autopilot && p.meta?.autopilot?.stage && p.meta.autopilot.stage !== "ready") ? (p.meta?.autopilot?.total && p.settings?.autopilot ? `<div class="pc-prog ap" title="${esc(p.meta.autopilot.label || "")}"><i style="width:${Math.max(4, +p.meta.autopilot.percent || 0)}%"></i><span>${p.meta.autopilot.step}/${p.meta.autopilot.total}</span></div>` : `<div class="pc-prog"><i class="indet"></i></div>`) : ""}
      ${canEdit ? `<label class="pc-check" title="चुनें"><input type="checkbox" data-sel="${p.id}" ${S.sel.has(p.id) ? "checked" : ""}></label>` : ""}
      ${opts.hover !== false ? `<div class="pc-hover"><a class="btn small" href="#/projects/${p.id}">खोलें</a>${S.user.role !== "viewer" ? `<a class="btn small quiet" href="#/thumbs/${p.id}">Thumbnail</a>` : ""}${canEdit && p.meta?.transcript_skipped && !WORKING.includes(p.status) ? `<button class="btn small quiet" data-trlater="${p.id}" title="transcript छोड़ा था — अब बनाएँ (कट/music वैसे ही रहेंगे)">🎙 Transcript</button>` : ""}</div>` : ""}</div>
    <div class="pc-body"><div class="pc-title"><a href="${href}" title="${esc(p.title)}">${esc(p.title)}</a>${opts.menu !== false ? `<button class="ibtn pc-more" data-menu="${p.id}" aria-label="और विकल्प">${ic("dots")}</button>` : ""}</div>
      <span class="small muted">${ch ? `<i class="dot" style="background:${esc(ch.color || "#F2B33D")}"></i>${esc(ch.name)} · ` : ""}${relTime(p.updated_at)}</span></div></div>`;
}
function prow(p) {
  const [label, cls] = STATUS[p.status] || [p.status, ""]; const canEdit = S.user.role !== "viewer";
  const ch = S.channels.find((c) => c.id === p.channel_id);
  return `<tr data-pid="${p.id}" class="${S.sel.has(p.id) ? "picked" : ""}">${canEdit ? `<td class="cbx"><input type="checkbox" data-sel="${p.id}" ${S.sel.has(p.id) ? "checked" : ""} aria-label="चुनें"></td>` : ""}
    <td class="th"><a href="#/projects/${p.id}">${p.thumb_url ? `<img src="${p.thumb_url}" alt="" loading="lazy">` : `<span class="ph">${ic("film")}</span>`}</a></td>
    <td class="tt"><a href="#/projects/${p.id}">${esc(p.title)}</a>${p.settings?.autopilot ? ` <span class="pill">✈</span>` : ""}<div class="small muted mob">${label} · ${relTime(p.updated_at)}</div></td>
    <td class="hide-m"><span class="status ${cls}">${label}</span></td><td class="hide-m small muted">${esc(ch?.name || "")}</td>
    <td class="hide-m small">${p.meta?.duration ? fmtDur(p.meta.duration) : "—"}</td><td class="hide-m small muted">${relTime(p.updated_at)}</td>
    <td><button class="ibtn pc-more" data-menu="${p.id}" aria-label="और विकल्प">${ic("dots")}</button></td></tr>`;
}
function closeMenu() { const m = document.getElementById("pmenu"); if (m) m.remove(); document.removeEventListener("click", menuOutside, true); }
function menuOutside(e) { if (!e.target.closest("#pmenu") && !e.target.closest("[data-menu]")) closeMenu(); }
function openMenu(id, btn) {
  const was = $("#pmenu")?.dataset.pid; closeMenu(); if (was === id) return;
  const p = S.projects.find((x) => x.id === id) || (S.project?.id === id ? S.project : null); if (!p) return;
  const canEdit = S.user.role !== "viewer";
  const items = [["open", "↗", "खोलें"], ...(canEdit ? [["rename", "✎", "नाम बदलें"], ["dup", "⧉", "कॉपी बनाएँ"], ["thumb", "🖼", "Thumbnail"]] : []),
    ["dl", "⬇", "Final video download करें"], ...(canEdit ? [["archive", "🗄", "Drive में archive करें"], ["-"], ["del", "🗑", "हटाएँ", "danger"]] : [])];
  const m = document.createElement("div"); m.className = "pmenu"; m.id = "pmenu"; m.dataset.pid = id; m.setAttribute("role", "menu");
  m.innerHTML = items.map(([a, i, l, c]) => a === "-" ? `<hr>` : `<button role="menuitem" data-act="${a}" class="${c || ""}"><i>${i}</i>${l}</button>`).join("");
  document.body.appendChild(m);
  const r = btn.getBoundingClientRect(); const mw = m.offsetWidth, mh = m.offsetHeight;
  m.style.left = Math.max(8, Math.min(r.right - mw, innerWidth - mw - 8)) + "px";
  m.style.top = (r.bottom + mh + 8 > innerHeight ? Math.max(8, r.top - mh - 4) : r.bottom + 4) + "px";
  m.onclick = (e) => { const b = e.target.closest("[data-act]"); if (!b) return; closeMenu(); projAction(b.dataset.act, p); };
  setTimeout(() => document.addEventListener("click", menuOutside, true));
}
async function deleteProject(p, after) {
  if (!confirm(`"${p.title}" और उसकी सारी फ़ाइलें server से हटाएँ?\n\nRecording, cutout, renders और thumbnails — सब हट जाएँगे। यह वापस नहीं होगा।`)) return false;
  const arc = p.meta?.archived_at ? confirm("Google Drive या archive में रखी copy भी हटाएँ?\n\nOK — हाँ, वह भी हटाएँ\nCancel — Drive वाली copy रहने दें") : false;
  try { await api("DELETE", `/projects/${p.id}${arc ? "?archive=1" : ""}`); } catch (e) { toast(e.message); return false; }
  S.sel.delete(p.id); toast("Project और उसकी फ़ाइलें हटा दी गईं"); if (after) after(); return true;
}
async function downloadFinal(p) {
  try {
    const full = await api("GET", `/projects/${p.id}`);
    const outs = full.assets.filter((a) => a.kind === "render");
    if (!outs.length) return toast("अभी कोई final video नहीं है — पहले render करें।");
    const a = outs.find((x) => x.label === "yt-long") || outs.find((x) => !String(x.label || "").startsWith("short-")) || outs[0];
    const l = document.createElement("a"); l.href = a.url + "&download=1"; l.download = ""; document.body.appendChild(l); l.click(); l.remove();
    if (outs.length > 1) toast(`इस project में ${outs.length} videos हैं — बाकी project खोलकर download करें।`);
  } catch (e) { toast(e.message); }
}
async function projAction(act, p) {
  if (act === "open") return go(`/projects/${p.id}`);
  if (act === "thumb") return go(`/thumbs/${p.id}`);
  if (act === "dl") return downloadFinal(p);
  if (act === "rename") { const t = prompt("नया नाम", p.title); if (!t || t.trim() === p.title) return; try { await api("PATCH", `/projects/${p.id}`, { title: t.trim() }); toast("नाम बदल दिया"); } catch (e) { toast(e.message); } return load().then(render); }
  if (act === "dup") { toast("कॉपी बन रही है…"); try { const n = await api("POST", `/projects/${p.id}/duplicate`, {}); toast(`“${n.title}” बन गया`); } catch (e) { toast(e.message); } return load().then(render); }
  if (act === "archive") {
    if (p.status !== "approved") return toast("सिर्फ़ मंज़ूर projects archive होते हैं — पहले मंज़ूरी दें।");
    if (!confirm("Raw recording और भारी फ़ाइलें archive (Google Drive) में भेजें? Final videos यहीं रहेंगी।")) return;
    try { const r = await api("POST", `/projects/${p.id}/archive`, {}); toast(`Archive हो गया${r.moved != null ? " — " + r.moved + " फ़ाइलें भेजी गईं" : ""}`); } catch (e) { toast(e.message); } return load().then(render);
  }
  if (act === "del") return deleteProject(p, () => { if (S.route.id === p.id) go("/projects"); else load().then(render); });
}
function bindCards(root = document) {
  $$("[data-menu]", root).forEach((b) => (b.onclick = (e) => { e.preventDefault(); e.stopPropagation(); openMenu(b.dataset.menu, b); }));
  $$("[data-trlater]", root).forEach((b) => (b.onclick = async (e) => { e.preventDefault(); e.stopPropagation(); b.disabled = true;
    try { await api("POST", `/projects/${b.dataset.trlater}/retranscribe`, { later: true }); toast("transcript पीछे बन रहा है — कट/music वैसे ही रहेंगे"); } catch (err) { toast(err.message); b.disabled = false; } }));
  $$("[data-sel]", root).forEach((cb) => (cb.onchange = () => { cb.checked ? S.sel.add(cb.dataset.sel) : S.sel.delete(cb.dataset.sel); cb.closest("[data-pid]")?.classList.toggle("picked", cb.checked); updateBulk(); }));
}
function updateBulk() {
  const bar = $("#bulk"); if (!bar) return; const n = S.sel.size;
  bar.hidden = !n; $("#bulk-n").textContent = n;
  const all = $("#sel-all"); if (all) { const vis = filteredProjects().map((p) => p.id); all.checked = vis.length > 0 && vis.every((id) => S.sel.has(id)); }
}
async function bulk(act) {
  const list = S.projects.filter((p) => S.sel.has(p.id)); if (!list.length) return;
  if (act === "del") {
    if (!confirm(`${list.length} projects और उनकी सारी फ़ाइलें हमेशा के लिए हटाएँ?`)) return;
    const anyArc = list.some((p) => p.meta?.archived_at);
    const arc = anyArc ? confirm("जिनकी Google Drive या archive में copy है, वह copy भी हटाएँ?\n\nOK — हाँ, वह भी हटाएँ\nCancel — Drive वाली copy रहने दें") : false;
    let ok = 0, fail = 0;
    for (const p of list) { try { await api("DELETE", `/projects/${p.id}${arc && p.meta?.archived_at ? "?archive=1" : ""}`); ok++; S.sel.delete(p.id); } catch { fail++; } }
    toast(`${ok} projects हटाए${fail ? ` — ${fail} नहीं हटे (मंज़ूर projects सिर्फ़ admin हटा सकता है)` : ""}`);
  } else if (act === "archive") {
    let ok = 0, skip = 0;
    for (const p of list) { if (p.status !== "approved") { skip++; continue; } try { await api("POST", `/projects/${p.id}/archive`, {}); ok++; } catch { skip++; } }
    toast(`${ok} projects archive हुए${skip ? ` — ${skip} छोड़े (सिर्फ़ मंज़ूर projects archive होते हैं)` : ""}`); S.sel.clear();
  }
  load().then(render);
}

// ---------- projects page ----------
const PFILTERS = [["all", "सब", () => true], ["review", "जाँच बाकी", (p) => ["review_cuts", "review_output"].includes(p.status)], ["working", "चल रहे", (p) => WORKING.includes(p.status)],
  ["approved", "मंज़ूर", (p) => p.status === "approved"], ["failed", "रुके", (p) => p.status === "failed"], ["draft", "Upload अधूरा", (p) => p.status === "uploading"]];
function filteredProjects() {
  const f = PFILTERS.find((x) => x[0] === (S.route.q.get("status") || "all")) || PFILTERS[0]; const q = (S.pq || "").toLowerCase().trim();
  return S.projects.filter((p) => f[2](p) && (!q || p.title.toLowerCase().includes(q)));
}
function projectsView() {
  const cur = S.route.q.get("status") || "all"; const list = filteredProjects(); const canEdit = S.user.role !== "viewer";
  const counts = Object.fromEntries(PFILTERS.map(([k, , fn]) => [k, S.projects.filter(fn).length]));
  return `<div class="pghead"><div><h1>Projects</h1><p class="muted small">${S.projects.length} projects${S.channels.length > 1 ? ` · ${S.pch === "all" ? "सभी channels" : esc(S.channels.find((c) => c.id === (S.pch || S.channel))?.name || "")}` : ""}</p></div>
      ${canEdit ? `<span class="row"><a class="btn" href="#/record">${ic("rec")} Record</a><a class="btn primary" href="#/new">${ic("upload")} Upload</a></span>` : ""}</div>
    <div class="ptools">
      <label class="search">${ic("search")}<input id="p-q" placeholder="नाम से खोजें…" value="${esc(S.pq)}"></label>
      ${S.channels.length > 1 ? `<select id="p-ch"><option value="" ${!S.pch ? "selected" : ""}>यह channel</option><option value="all" ${S.pch === "all" ? "selected" : ""}>सभी channels</option>${S.channels.map((c) => `<option value="${c.id}" ${S.pch === c.id ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select>` : ""}
      <div class="seg" role="tablist" aria-label="दिखाने का तरीका"><button data-pv="grid" class="${S.pview === "grid" ? "on" : ""}" title="grid">${ic("grid")}</button><button data-pv="list" class="${S.pview === "list" ? "on" : ""}" title="list">${ic("list")}</button></div>
    </div>
    <div class="fchips">${PFILTERS.map(([k, l]) => `<a class="fchip ${cur === k ? "on" : ""}" href="#/projects${k === "all" ? "" : "?status=" + k}">${l}<i>${counts[k]}</i></a>`).join("")}</div>
    ${canEdit ? `<div class="bulk" id="bulk" ${S.sel.size ? "" : "hidden"}><label class="chk"><input type="checkbox" id="sel-all"> सभी चुनें</label><b><span id="bulk-n">${S.sel.size}</span> चुने</b><span class="grow"></span><button class="btn small" data-bulk="archive">Archive करें</button><button class="btn small danger" data-bulk="del">हटाएँ</button><button class="btn quiet small" id="bulk-x" title="चुनाव हटाएँ" aria-label="चुनाव हटाएँ">✕</button></div>` : ""}
    <div id="plist">${projList(list)}</div>`;
}
function projList(list) {
  if (!list.length) return `<div class="empty">${S.projects.length ? `<p>इस filter में कोई project नहीं।</p>` : `<p>अभी कोई project नहीं।</p><a class="btn primary" href="#/record">पहली recording करें</a>`}</div>`;
  if (S.pview === "list") return `<div class="tablewrap"><table class="ptable"><thead><tr>${S.user.role !== "viewer" ? "<th></th>" : ""}<th></th><th>नाम</th><th class="hide-m">Status</th><th class="hide-m">Channel</th><th class="hide-m">लंबाई</th><th class="hide-m">आख़िरी बदलाव</th><th></th></tr></thead><tbody>${list.map(prow).join("")}</tbody></table></div>`;
  return `<div class="pgrid2">${list.map((p) => pcard(p)).join("")}</div>`;
}
function bindProjects() {
  const redraw = () => { $("#plist").innerHTML = projList(filteredProjects()); bindCards($("#plist")); updateBulk(); };
  const q = $("#p-q"); q.oninput = () => { S.pq = q.value; redraw(); };
  const ch = $("#p-ch"); if (ch) ch.onchange = () => { S.pch = ch.value; S.sel.clear(); load().then(render); };
  $$("[data-pv]").forEach((b) => (b.onclick = () => { S.pview = b.dataset.pv; lsSet("vividora_pview", S.pview); $$("[data-pv]").forEach((x) => x.classList.toggle("on", x === b)); redraw(); }));
  $$("[data-bulk]").forEach((b) => (b.onclick = () => bulk(b.dataset.bulk)));
  const x = $("#bulk-x"); if (x) x.onclick = () => { S.sel.clear(); redraw(); };
  const all = $("#sel-all"); if (all) all.onchange = () => { for (const p of filteredProjects()) all.checked ? S.sel.add(p.id) : S.sel.delete(p.id); redraw(); };
  bindCards($("#plist")); updateBulk();
}

// ---------- home ----------
const TIPS = [
  "Thumbnail पर 2–4 शब्द काफ़ी हैं — title दोहराएँ नहीं, उत्सुकता जगाएँ।",
  "पहले 3 सेकंड में hook बोलें — Shorts में यही तय करता है कि लोग रुकेंगे या नहीं।",
  "2–3 thumbnail variants बनाकर YouTube Studio के “Test & compare” में डालें।",
  "Autopilot चालू रखें: cuts, captions, zoom, music और 3 thumbnails अपने-आप बनते हैं।",
  "Brand kit (Channels & Brand) में logo और रंग एक बार सेट करें — हर वीडियो और thumbnail में लगेगा।",
  "Recorder में teleprompter है — script Plan से सीधे आती है।",
];
function homeView() {
  const review = S.projects.filter((p) => p.status === "review_cuts" || p.status === "review_output");
  const working = S.projects.filter((p) => WORKING.includes(p.status));
  const approved = S.projects.filter((p) => p.status === "approved");
  const canEdit = S.user.role !== "viewer";
  const vids = (S.analytics?.videos || []); const views = vids.reduce((a, v) => a + (v.views || 0), 0);
  const ideas = (S.ideas || []).filter((i) => i.status === "approved").slice(0, 5);
  const trends = (S.homeTrends || []).slice(0, 6);
  const jobs = S.overview?.jobs || []; const upcoming = S.overview?.upcoming || [];
  const hour = new Date().getHours(); const greet = hour < 12 ? "सुप्रभात" : hour < 17 ? "नमस्ते" : "शुभ संध्या";
  const HS = homeSections();
  const sec = (title, link, body, cls = "") => `<section class="card ${cls}"><div class="card-h"><h2>${title}</h2>${link || ""}</div>${body}</section>`;
  const blocks = {
    review: review.length ? sec(`मंज़ूरी बाकी <em class="cnt">${review.length}</em>`, `<a class="small muted" href="#/projects?status=review">सब देखें</a>`, `<div class="pgrid2 compact">${review.slice(0, 6).map((p) => pcard(p, { select: false })).join("")}</div>`, "wide") : "",
    working: sec("चल रहे काम", `<a class="small muted" href="#/status">Status</a>`, jobs.length || working.length ? `<ul class="jobs">${jobs.length ? jobs.map((j) => `<li><a href="#/projects/${j.project_id}"><b>${esc(j.project_title)}</b><span class="small muted">${JOBK[j.kind] || j.kind} · ${j.status === "queued" ? "कतार में" : esc(j.message || "चल रहा है")}</span></a><div class="progress"><i ${j.status === "queued" ? 'class="indet"' : `style="width:${j.progress || 0}%"`}></i></div><span class="small">${j.status === "running" ? (j.progress || 0) + "%" : ""}</span></li>`).join("")
        : working.map((p) => `<li><a href="#/projects/${p.id}"><b>${esc(p.title)}</b><span class="small muted">${(STATUS[p.status] || [])[0]}</span></a><div class="progress"><i class="indet"></i></div><span></span></li>`).join("")}</ul>` : `<p class="small muted">अभी कुछ नहीं चल रहा।</p>`),
    upcoming: sec("आने वाले posts", `<a class="small muted" href="#/publish">Calendar</a>`, upcoming.length ? `<ul class="hlist">${upcoming.slice(0, 5).map((u) => `<li><span><span class="plat ${u.platform}">${PLAT[u.platform] || u.platform}</span> ${esc(u.title)}</span><span class="small muted">${u.when ? new Date(u.when).toLocaleString("hi-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : u.status === "running" ? "Upload हो रहा है" : "कतार में"}</span></li>`).join("")}</ul>` : `<p class="small muted">कोई post scheduled नहीं। मंज़ूर वीडियो खोलकर Publish करें।</p>`),
    recent: sec("हाल के projects", `<a class="small muted" href="#/projects">सभी projects</a>`, S.projects.length ? `<div class="pgrid2">${S.projects.slice(0, 8).map((p) => pcard(p)).join("")}</div>` : `<div class="empty"><p>अभी कोई project नहीं।</p><a class="btn primary" href="#/record">पहली recording करें</a></div>`, "wide"),
    published: vids.length ? sec("हाल में published", `<a class="small muted" href="#/analytics">Analytics</a>`, `<ul class="hlist">${vids.slice(0, 5).map((v) => `<li><a href="${v.url}" target="_blank" rel="noopener">${esc(v.title)}</a><span class="small muted">${v.platform} · ${(v.views || 0).toLocaleString("en-IN")} views</span></li>`).join("")}</ul>`) : "",
    storage: S.user.role === "admin" ? sec("Storage", `<a class="small muted" href="#/account">जगह खाली करें</a>`, `<div id="home-storage"><p class="small muted">जाँच हो रही है…</p></div>`) : "",
    ideas: sec("Record करने के लिए", `<a class="small muted" href="#/plan">Plan</a>`, ideas.length ? `<ul class="hlist">${ideas.map((i) => `<li><a href="#/record"><b>${esc(i.title)}</b></a>${i.script ? `<span class="pill">script ✓</span>` : ""}</li>`).join("")}</ul>` : `<p class="small muted">Plan में ideas बनाएँ और उन्हें “बनाना है” में रखें — वे यहाँ दिखेंगे।</p>`),
    trends: sec("आज trending", `<a class="small muted" href="#/trends">Radar</a>`, trends.length ? `<ul class="hlist">${trends.map((r) => `<li>${r.url ? `<a href="${r.url}" target="_blank" rel="noopener">${esc(r.title)}</a>` : esc(r.title)}<span class="small muted">${r.meta?.traffic ? r.meta.traffic + "+" : r.meta?.channel ? esc(r.meta.channel) : ""}</span></li>`).join("")}</ul>` : `<p class="small muted">Trends पेज पर “ताज़ा करें” दबाएँ।</p>`),
    tips: sec("आज की tip", "", `<p class="tip">💡 ${TIPS[new Date().getDate() % TIPS.length]}</p><a class="small muted" href="#/help">Help में और tips</a>`),
    library: sec("Library", `<a class="small muted" href="#/library">खोलें</a>`, `<div class="hlibq"><a href="#/library" class="qtile"><i>🎵</i><b>Music & SFX</b></a><a href="#/library" class="qtile"><i>📣</i><b>Popups</b></a><a href="#/library" class="qtile"><i>😀</i><b>Stickers</b></a><a href="#/library" class="qtile"><i>🖼</i><b>Frames</b></a></div>`),
  };
  const SIDE = ["working", "upcoming", "storage", "ideas", "trends", "tips", "library"];
  const order = HS.filter((x) => x.on).map((x) => x.id);
  const main = order.filter((id) => blocks[id] !== undefined && !SIDE.includes(id)).map((id) => blocks[id]).join("");
  const side = order.filter((id) => SIDE.includes(id)).map((id) => blocks[id]).join("");
  const counters = [["review", review.length, "मंज़ूरी बाकी", "#/projects?status=review"], ["working", working.length, "चल रहे", "#/projects?status=working"], ["approved", approved.length, "मंज़ूर", "#/projects?status=approved"],
    ["pub", vids.length, "Published", "#/publish"], ["views", views.toLocaleString("en-IN"), "Views", "#/analytics"]];
  return `<div class="home2">
    ${HS.find((x) => x.id === "hero")?.on ? `<div class="hero2"><div class="hero2-t"><p class="kicker">${greet}, ${esc(S.user.name.split(" ")[0])}</p><h1>${review.length ? `${review.length} वीडियो आपकी मंज़ूरी का इंतज़ार कर रहे हैं` : working.length ? `${working.length} वीडियो पर काम चल रहा है` : "आज क्या बनाएँ?"}</h1>
      <p class="muted">Record या upload करें — Vividora cuts, captions, zoom, music, Shorts, titles और thumbnails तैयार कर देगा। आपको बस मंज़ूरी देनी है।</p></div>
      <button class="btn small quiet hcust-btn" id="home-custom" title="Sections दिखाएँ या छुपाएँ">⚙ Customize</button>
      ${canEdit ? `<div class="qacts">${[["#/record", "rec", "Record", "Camera और teleprompter", "c1"], ["#/new", "upload", "Upload", "Recording या clips", "c2"], ["#/new?type=montage", "music", "Montage", "Music और clips", "c3"], ["#/plan", "bulb", "Plan", "Trends, ideas और script", "c4"], ["#/thumbs", "image", "Thumbnail", "ज़्यादा clicks वाले thumbnails", "c5"], ["#/timeline", "film", "Timeline Editor", "Videos/photos डालो, सीधे edit", "c1"], ["#/voicestudio", "music", "Voice Studio", "Text से AI आवाज़ (TTS)", "c2"], ["#/image3d", "cube", "Image → 3D", "तस्वीर से .glb model", "c3"], ["#/blender3d", "cube", "Blender 3D", "सोने/Neon के 3D title, logo", "c4"], ["#/aitools", "image", "AI Tools", "Background हटाओ, HD, slow-mo", "c5"]].map(([h, i, b, s, c]) => `<a class="qact ${c}" href="${h}"><span class="qi">${ic(i)}</span><b>${b}</b><span>${s}</span></a>`).join("")}</div>` : ""}</div>` : `<div class="row between"><span></span><button class="btn small quiet" id="home-custom">⚙ Customize</button></div>`}
    <div id="home-cust" hidden class="box hcust"><b>Home के sections</b> <span class="small muted">— दिखाएँ या छुपाएँ, ↑↓ से क्रम बदलें। यह इसी browser में याद रहता है।</span><ul>${HS.map((x, i) => `<li><label class="chk"><input type="checkbox" data-hs="${x.id}" ${x.on ? "checked" : ""}> ${x.label}</label><span><button class="btn small quiet" data-hsu="${i}">↑</button><button class="btn small quiet" data-hsd="${i}">↓</button></span></li>`).join("")}</ul></div>
    ${HS.find((x) => x.id === "stats")?.on ? `<div class="stats2">${counters.map(([k, n, l, h]) => `<a class="stat ${k}" href="${h}"><b>${n}</b><span>${l}</span></a>`).join("")}</div>` : ""}
    <div class="hcols2"><div class="hmain">${main}</div><div class="hside2">${side}</div></div></div>`;
}
const HOME_DEFAULT = [["hero", "स्वागत और quick actions"], ["stats", "गिनती"], ["review", "मंज़ूरी बाकी"], ["working", "चल रहे काम"], ["recent", "हाल के projects"], ["upcoming", "आने वाले posts"], ["published", "हाल में published"], ["storage", "Storage (admin)"], ["ideas", "Record करने के लिए"], ["trends", "आज trending"], ["tips", "आज की tip"], ["library", "Library shortcuts"]];
function homeSections() {
  let saved = []; try { saved = JSON.parse(localStorage.getItem("vividora_home") || "[]"); } catch {}
  const known = new Map(HOME_DEFAULT.map(([id, label]) => [id, label]));
  const out = saved.filter((x) => known.has(x.id)).map((x) => ({ id: x.id, on: x.on !== false, label: known.get(x.id) }));
  for (const [id, label] of HOME_DEFAULT) if (!out.find((x) => x.id === id)) out.push({ id, on: true, label });
  return out;
}
function bindHome() {
  const save = (list) => { try { localStorage.setItem("vividora_home", JSON.stringify(list.map(({ id, on }) => ({ id, on })))); } catch {} render(); setTimeout(() => { const c = $("#home-cust"); if (c) c.hidden = false; }); };
  const b = $("#home-custom"); if (b) b.onclick = () => { const c = $("#home-cust"); c.hidden = !c.hidden; };
  document.querySelectorAll("[data-hs]").forEach((cb) => (cb.onchange = () => { const l = homeSections(); l.find((x) => x.id === cb.dataset.hs).on = cb.checked; save(l); }));
  document.querySelectorAll("[data-hsu]").forEach((x) => (x.onclick = () => { const l = homeSections(); const i = +x.dataset.hsu; if (i > 0) { [l[i - 1], l[i]] = [l[i], l[i - 1]]; save(l); } }));
  document.querySelectorAll("[data-hsd]").forEach((x) => (x.onclick = () => { const l = homeSections(); const i = +x.dataset.hsd; if (i < l.length - 1) { [l[i + 1], l[i]] = [l[i], l[i + 1]]; save(l); } }));
  bindCards();
  const hs = $("#home-storage");
  if (hs) {
    const paint = (d) => { const m = d.disk.media; const pct = Math.round(m.used / m.total * 100); hs.innerHTML = `<div class="stbar"><i style="width:${pct}%;background:${pct > 85 ? "#e5484d" : pct > 70 ? "#f2b33d" : "#46a758"}"></i></div><p class="small"><b>${fmtBytes(m.free)} खाली</b> · ${fmtBytes(m.used)} / ${fmtBytes(m.total)} (${pct}%)</p>${d.groups ? `<p class="small muted">recordings ${fmtBytes(d.groups.source || 0)} · videos ${fmtBytes(d.groups.render || 0)} · cache ${fmtBytes(d.groups.cache || 0)}</p>` : ""}`; };
    if (S.storageCache && Date.now() - S.storageCache.at < 120000) paint(S.storageCache.d);
    else api("GET", "/storage").then((d) => { S.storageCache = { at: Date.now(), d }; if (document.body.contains(hs)) paint(d); }).catch((e) => { hs.innerHTML = `<p class="small muted">${esc(e.message)}</p>`; });
  }
}
// ---------- public home page (before login) ----------
let installEvt = null;   // Chrome / Edge: "Install app" offered by the browser
window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installEvt = e; const b = document.getElementById("lp-install"); if (b) b.hidden = false; });
function showLanding() { let skip = false; try { skip = sessionStorage.getItem("vividora_skip_home") === "1"; } catch {} return !skip && ["", "#", "#/", "#/welcome"].includes(location.hash.split("?")[0]); }
const LP_FEATURES = [["🎙", "Record + teleprompter", "Browser से record करें — script सामने चलती रहती है, धीमी आवाज़ अपने-आप ऊँची।"],
  ["✂️", "अपने-आप editing", "चुप्पी, अं-आं और दोबारा बोली lines कटती हैं; हर कट आप देखकर मंज़ूर करते हैं।"],
  ["💬", "हिंदी captions", "शब्द-दर-शब्द karaoke captions; या अपनी SRT फ़ाइल दें।"],
  ["🎬", "Timeline editor", "Text, stickers, effects, transitions, रंग, cutout, music — सब एक screen पर।"],
  ["🎵", "Montage / Reels", "Clips + गाना → beat पर कटा reel; ऊपर से अपनी आवाज़ में शायरी या बात।"],
  ["🎙️", "Podcast", "बोलने वाले पर अपने-आप close-up, दो कैमरे sync, supporting clips सही जगह।"],
  ["🗣", "AI आवाज़", "Script से voice-over — तैयार आवाज़ें या आपकी अपनी आवाज़ का clone।"],
  ["📱", "Shorts + thumbnail", "लंबी वीडियो से Shorts, और एक click में thumbnail।"],
  ["🚀", "Publish", "YouTube, Instagram, Facebook — आपकी मंज़ूरी के बाद, तय समय पर।"]];
function landingView() {
  return `<div class="lp"><header class="lp-top"><div class="brand"><i></i>Vividora</div><span class="grow"></span><a class="btn small" href="#/" data-lp-login>Login</a></header>
    <section class="lp-hero"><h1>आपका अपना AI video studio</h1><p>Record करें, upload करें — कट, captions, music, Shorts और thumbnail Vividora बनाता है। हर चीज़ आप बदल सकते हैं, और आपकी मंज़ूरी के बिना कुछ publish नहीं होता।</p>
      <div class="lp-cta"><a class="btn primary" href="#/" data-lp-login>Login करके शुरू करें</a><a class="btn" href="#/signup" data-lp-signup hidden>नया account बनाएँ</a></div></section>
    <section class="lp-sec"><h2>क्या-क्या कर सकते हैं</h2><div class="lp-grid">${LP_FEATURES.map(([i, t, d]) => `<div class="lp-card"><span class="lp-ico">${i}</span><b>${t}</b><p>${d}</p></div>`).join("")}</div></section>
    <section class="lp-sec"><h2>3 कदम में वीडियो</h2><ol class="lp-steps"><li><b>Record या Upload</b> — phone या computer से।</li><li><b>जाँचें</b> — कट, captions और music देखें; जो बदलना हो बदलें।</li><li><b>Export / Publish</b> — YouTube, Reels, Shorts के लिए सही आकार में।</li></ol></section>
    <section class="lp-sec" id="lp-apps"><h2>App की तरह चलाएँ</h2><p class="lp-muted">Vividora browser में चलता है — install करने पर अलग खिड़की और icon के साथ app जैसा खुलता है। Login के बाद इस्तेमाल होता है।</p>
      <div class="lp-cta"><button class="btn primary" id="lp-install" ${installEvt ? "" : "hidden"}>📲 इस device पर install करें</button><a class="btn" id="lp-win" hidden target="_blank" rel="noopener">🪟 Windows app download (.exe)</a><a class="btn" id="lp-apk" hidden target="_blank" rel="noopener">🤖 Android app download (.apk)</a></div>
      <div class="lp-how"><div><b>Windows / Mac (Chrome या Edge)</b><p>Address bar के दाएँ कोने में ⊕ “Install” दबाएँ, या menu ⋮ → “Install Vividora”।</p></div><div><b>Android (Chrome)</b><p>Menu ⋮ → “Add to Home screen” / “Install app”।</p></div><div><b>iPhone (Safari)</b><p>Share बटन → “Add to Home Screen”।</p></div></div></section>
    <footer class="lp-foot">Login के बाद हर page पर ऊपर कोने का <b>ⓘ</b> उसी page का तरीका बताता है, और “सीखें” में सारे tutorials हैं।</footer></div>`;
}
function bindLanding() {
  if (!$("#lp-css")) { const st = document.createElement("style"); st.id = "lp-css"; st.textContent = `.lp{max-width:1080px;margin:0 auto;padding:1rem max(16px,env(safe-area-inset-right,0px)) 3rem max(16px,env(safe-area-inset-left,0px))}.lp-top{display:flex;align-items:center;gap:.6rem;padding:.4rem 0 1rem}.lp .grow{flex:1}
.lp-hero{padding:2.2rem 0 1.6rem}.lp-hero h1{font-size:clamp(1.8rem,5vw,3rem);line-height:1.15;margin:0 0 .8rem;text-wrap:balance}.lp-hero p{font-size:1.05rem;max-width:62ch;opacity:.85;margin:0 0 1.2rem;line-height:1.6}
.lp-cta{display:flex;flex-wrap:wrap;gap:.6rem}.lp-sec{padding:1.6rem 0;border-top:1px solid var(--line)}.lp-sec h2{font-size:1.25rem;margin:0 0 .9rem}
.lp-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:.7rem}.lp-card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:.9rem}.lp-card p{margin:.3rem 0 0;font-size:.88rem;opacity:.8;line-height:1.5}.lp-ico{font-size:1.4rem;display:block;margin-bottom:.3rem}
.lp-steps{margin:0;padding-left:1.3rem}.lp-steps li{margin:.5rem 0;line-height:1.5}.lp-muted{opacity:.8;max-width:65ch;line-height:1.55;margin:0 0 .9rem}
.lp-how{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:.7rem;margin-top:1rem}.lp-how>div{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:.7rem .9rem}.lp-how p{margin:.25rem 0 0;font-size:.85rem;opacity:.8;line-height:1.5}
.lp [hidden]{display:none!important}
.lp-foot{border-top:1px solid var(--line);padding-top:1rem;font-size:.85rem;opacity:.75}`; document.head.appendChild(st); }
  const toLogin = (e, hash) => { e.preventDefault(); try { sessionStorage.setItem("vividora_skip_home", "1"); } catch {} if (location.hash === hash || (hash === "#/" && ["", "#", "#/"].includes(location.hash))) render(); else location.hash = hash; };
  document.querySelectorAll("[data-lp-login]").forEach((a) => (a.onclick = (e) => toLogin(e, "#/")));
  const su = $("[data-lp-signup]"); if (su) su.onclick = (e) => toLogin(e, "#/signup");
  const ib = $("#lp-install"); if (ib) ib.onclick = async () => { if (!installEvt) return; installEvt.prompt(); try { await installEvt.userChoice; } catch {} installEvt = null; ib.hidden = true; };
  fetch("/api/app-links").then((r) => r.json()).then((d) => { const w = $("#lp-win"), a = $("#lp-apk"); if (w && d.windows) { w.href = d.windows; w.hidden = false; } if (a && d.android) { a.href = d.android; a.hidden = false; } }).catch(() => {});
  fetch("/api/health").then((r) => r.json()).then((d) => { if (d.saas && su) su.hidden = false; }).catch(() => {});
}
function loginView() {
  const q = new URLSearchParams((location.hash.split("?")[1] || "")); const signup = /^#\/signup/.test(location.hash); const invite = q.get("invite") || "";
  if (signup) return `<div class="login"><form id="signup"><div class="brand"><i></i>Vividora</div><p class="muted">${invite ? "आपको इस studio में बुलाया गया है — अपना account बनाएँ।" : "नया account — 14 दिन का free trial, card नहीं चाहिए।"}</p>
    <div class="field"><label>आपका नाम</label><input name="name" required maxlength="80" autocomplete="name" placeholder="आपका पूरा नाम"></div>
    ${invite ? "" : `<div class="field"><label>Studio / channel का नाम</label><input name="workspace" maxlength="80" placeholder="जैसे: Prashant Motivation"></div>`}
    <div class="field"><label>Email</label><input name="email" type="email" autocomplete="username" required placeholder="you@example.com"></div>
    <div class="field"><label>Password</label><input name="password" type="password" autocomplete="new-password" minlength="8" required placeholder="8+ अक्षर, अक्षर और अंक दोनों"><div id="pw-meter" class="small" style="margin-top:.3rem"></div></div>
    <input type="hidden" name="invite" value="${esc(invite)}">
    <div id="login-err"></div><button class="btn primary" style="width:100%;justify-content:center">🚀 Free Trial शुरू करें</button>
    <p class="small muted" style="margin-top:.8rem;text-align:center">पहले से account है? <a href="#/" id="to-login">Login करें</a></p></form></div>`;
  const reset = /^#\/reset/.test(location.hash);
  if (reset) { const rt = new URLSearchParams((location.hash.split("?")[1] || "")).get("t") || "";
    return `<div class="login"><form id="reset-pw"><div class="brand"><i></i>Vividora</div><p class="muted">नया password सेट करें।</p>
    <div class="field"><label>नया password (8+ अक्षर, अक्षर और अंक दोनों)</label><input name="password" type="password" autocomplete="new-password" minlength="8" required></div>
    <div class="field"><label>फिर से लिखें</label><input name="confirm" type="password" autocomplete="new-password" minlength="8" required></div>
    <input type="hidden" name="token" value="${esc(rt)}">
    <div id="login-err"></div><button class="btn primary" style="width:100%;justify-content:center">Password बदलें</button>
    <p class="small muted" style="margin-top:.8rem;text-align:center"><a href="#/">← Login पर जाएँ</a></p></form></div>`; }
  const forgot = /^#\/forgot/.test(location.hash);
  if (forgot) return `<div class="login"><form id="forgot-pw"><div class="brand"><i></i>Vividora</div><p class="muted">अपना email लिखें — reset link भेजेंगे।</p>
    <div class="field"><label>Email</label><input name="email" type="email" autocomplete="username" required></div>
    <div id="login-err"></div><button class="btn primary" style="width:100%;justify-content:center">Reset link भेजें</button>
    <p class="small muted" style="margin-top:.8rem;text-align:center"><a href="#/">← Login पर जाएँ</a></p></form></div>`;
  return `<div class="login"><form id="login"><div class="brand"><i></i>Vividora</div><p class="muted">आपका AI video studio — login करें और बनाना शुरू करें। <a href="#/" id="to-home" class="small">← Home page</a></p>
    <div class="field"><label>Email</label><input name="email" type="email" autocomplete="username" required placeholder="you@example.com"></div>
    <div class="field"><label>Password</label><input name="password" type="password" autocomplete="current-password" required></div>
    <div id="login-err"></div><button class="btn primary" style="width:100%;justify-content:center">Login करें</button>
    <p class="small muted" style="margin-top:.6rem;text-align:center"><a href="#/forgot">Password भूल गए?</a></p>
    <p class="small muted" id="signup-link" style="margin-top:.4rem;text-align:center" hidden>नया हैं? <a href="#/signup"><b>Free trial शुरू करें →</b></a></p></form></div>`;
}
function bindLogin() {
  const th = $("#to-home"); if (th) th.onclick = (e) => { e.preventDefault(); try { sessionStorage.removeItem("vividora_skip_home"); } catch {} if (["", "#", "#/"].includes(location.hash)) render(); else location.hash = "#/"; };
  // password was right but the account has 2-step verification: ask for the authenticator / recovery code
  const ask2fa = (form, r) => { const ch = r.challenge;
    form.innerHTML = `<div class="brand"><i></i>Vividora</div><p class="muted">🔐 2-step verification — authenticator app का 6 अंकों का code लिखें।<br><span class="small">phone नहीं है? 8 में से कोई एक recovery code (xxxx-xxxx) लिखें।</span></p>
      <div class="field"><label>Code</label><input name="code" inputmode="numeric" autocomplete="one-time-code" autofocus required placeholder="123456"></div>
      <div id="login-err"></div><button class="btn primary" style="width:100%;justify-content:center">Verify करें</button>
      <p class="small muted" style="margin-top:.8rem;text-align:center"><a href="#/" onclick="location.reload()">← वापस</a></p>`;
    form.onsubmit = async (e) => { e.preventDefault(); const b = form.querySelector("button"); b.disabled = true;
      try { const r2 = await api("POST", "/auth/2fa/login", { challenge: ch, code: form.code.value }); await finish(r2); }
      catch (err) { $("#login-err").innerHTML = `<div class="note err">${esc(err.message)}</div>`; b.disabled = false; } }; };
  const finish = async (r, isNewSignup) => { S.token = r.token; S.user = r.user; S.ws = r.workspace; S.saas = !!r.saas; localStorage.setItem("vividora_token", r.token); location.hash = "#/"; await load(); render();
    if (isNewSignup) { try { localStorage.setItem("vividora_onboarded", "0"); } catch {} showOnboarding(); }
    else { try { if (!localStorage.getItem("vividora_onboarded") && (S.projects || []).length === 0) showOnboarding(); } catch {} } };
  const sf = $("#signup");
  if (sf) { const pwm = sf.querySelector("#pw-meter"); const pwi = sf.querySelector("[name=password]");
    if (pwm && pwi) pwi.addEventListener("input", () => { const v = pwi.value; const has8 = v.length >= 8; const hasLetter = /[a-zA-Z]/.test(v); const hasDigit = /\d/.test(v); const hasSpecial = /[^a-zA-Z0-9]/.test(v); const score = (has8 ? 1 : 0) + (hasLetter ? 1 : 0) + (hasDigit ? 1 : 0) + (hasSpecial ? 1 : 0);
      const msgs = []; if (!has8) msgs.push("8+ अक्षर"); if (!hasLetter) msgs.push("letter"); if (!hasDigit) msgs.push("अंक");
      const colors = ["#e5484d", "#e5484d", "#f2b33d", "#46a758", "#46a758"]; const labels = ["", "कमज़ोर", "ठीक", "अच्छा", "बहुत अच्छा"];
      pwm.innerHTML = v ? `<span style="color:${colors[score]}">${labels[score]}</span>${msgs.length ? ` · <span class="muted">चाहिए: ${msgs.join(", ")}</span>` : ""}` : ""; });
    sf.onsubmit = async (e) => { e.preventDefault(); const f = e.target; const b = f.querySelector("button"); b.disabled = true;
      try { const r = await api("POST", "/auth/signup", { name: f.name.value, workspace: f.workspace?.value || "", email: f.email.value, password: f.password.value, invite: f.invite.value });
        if (r.verify_needed) { $("#login-err").innerHTML = `<div class="note">${esc(r.message)}</div>`; b.disabled = false; return; } await finish(r, true); }
      catch (err) { $("#login-err").innerHTML = `<div class="note err">${esc(err.message)}</div>`; b.disabled = false; } };
    return; }
  // reset password form
  const rpf = $("#reset-pw");
  if (rpf) { rpf.onsubmit = async (e) => { e.preventDefault(); const f = e.target; const b = f.querySelector("button"); b.disabled = true;
    if (f.password.value !== f.confirm.value) { $("#login-err").innerHTML = `<div class="note err">दोनों password एक जैसे नहीं हैं</div>`; b.disabled = false; return; }
    try { const r = await api("POST", "/auth/reset", { token: f.token.value, password: f.password.value }); if (r.need_2fa) { ask2fa(rpf, r); return; } await finish(r); toast("Password बदल गया — आप login हो गए!"); }
    catch (err) { $("#login-err").innerHTML = `<div class="note err">${esc(err.message)}</div>`; b.disabled = false; } }; return; }
  // forgot password form
  const fpf = $("#forgot-pw");
  if (fpf) { fpf.onsubmit = async (e) => { e.preventDefault(); const f = e.target; const b = f.querySelector("button"); b.disabled = true;
    try { const r = await api("POST", "/auth/forgot", { email: f.email.value });
      $("#login-err").innerHTML = `<div class="note">${esc(r.message)}${r.reset_url ? `<br><a href="${esc(r.reset_url)}" class="small">Reset link (debug mode)</a>` : ""}</div>`; }
    catch (err) { $("#login-err").innerHTML = `<div class="note err">${esc(err.message)}</div>`; b.disabled = false; } }; return; }
  // the verify link from the email lands here: #/?verify=<token>
  const vt = new URLSearchParams((location.hash.split("?")[1] || "")).get("verify");
  if (vt) api("GET", `/auth/verify?t=${encodeURIComponent(vt)}`).then(finish).catch((err) => { $("#login-err").innerHTML = `<div class="note err">${esc(err.message)}</div>`; });
  // is signup open on this server? (SAAS_MODE) — a cheap probe: /auth/signup answers 404 when closed
  fetch("/api/auth/signup", { method: "POST", headers: { "content-type": "application/json" }, body: "{}" }).then((r) => { if (r.status !== 404) $("#signup-link").hidden = false; }).catch(() => {});
  $("#login").onsubmit = async (e) => {
    e.preventDefault(); const f = e.target;
    try { const r = await api("POST", "/auth/login", { email: f.email.value, password: f.password.value }); if (r.need_2fa) { ask2fa(f, r); return; } await finish(r); }
    catch (err) { $("#login-err").innerHTML = `<div class="note err">${esc(err.message)}</div>`; }
  };
}

function newView() {
  const ideaId = (location.hash.match(/idea=([0-9a-f]+)/) || [])[1]; const idea = ideaId && (S.ideas || []).find((i) => i.id === ideaId);
  const chn = S.channels.find((c) => c.id === S.channel);
  return `<div class="pghead"><div><h1>${/quick=1/.test(location.hash) ? "🎞 Timeline Editor" : "नया वीडियो"}</h1><p class="muted">${/quick=1/.test(location.hash) ? "वीडियो चुनें — Autopilot बंद रहेगा और सीधे timeline खुलेगी, जहाँ आप खुद edit करें। (मंज़ूरी और Publish आपके हाथ में ही है)" : "पहले नाम दें, फिर फ़ाइल चुनें। Upload बीच में टूटे तो वहीं से फिर शुरू होता है।"}</p></div></div>${chn ? `<p class="small muted">Channel: <b style="color:${esc(chn.color || "#F2B33D")}">${esc(chn.name)}</b> — इसी channel का brand kit और connections लगेंगे। Channel बाएँ menu में ऊपर से बदलें।</p>` : ""}${idea ? `<div class="note">Idea: <b>${esc(idea.title)}</b> — upload के बाद यह “Record हो गया” में चला जाएगा।</div>` : ""}
    <div class="choices" style="margin-bottom:1rem"><label class="chip on"><input type="radio" name="ptype" value="talking_head" checked>Recording — मेरी आवाज़ वाला वीडियो</label><label class="chip"><input type="radio" name="ptype" value="montage">Montage — music और clips, बिना आवाज़</label></div>
    <form id="new"><div class="field"><label>वीडियो का नाम</label><input name="title" required placeholder="जैसे: 4 बजे उठने वाला लड़का" value="${idea ? esc(idea.title) : ""}"></div>
    <div class="field"><label>भाषा</label><select name="language"><option value="auto">अपने-आप पहचानें (हिंदी / English / Hinglish)</option><option value="hi">हिंदी</option><option value="en">English</option></select></div>
    <div class="drop" id="drop" data-upload="1"><input type="file" id="file" accept="video/*,audio/*,.mkv,.mts" multiple hidden><b>फ़ाइलें यहाँ खींचकर छोड़ें, या click करके चुनें</b><br><span class="muted small">MP4, MOV, MKV, WebM — 20 GB तक। कई clips चुनें तो वे क्रम से एक timeline पर जुड़ेंगी।</span><div id="fname" class="small" style="margin-top:.5rem"></div></div>
    <div id="mo-new" hidden>
      <div class="drop" id="mo-drop"><input type="file" id="mo-files" accept="video/*,image/*,.mov,.mkv" multiple hidden><b>Clips और photos यहाँ छोड़ें, या click करके चुनें</b><br><span class="muted small">छोटे-बड़े, किसी भी ratio के — best हिस्से अपने-आप चुने जाएँगे</span><div id="mo-fnames" class="small" style="margin-top:.5rem"></div></div>
      <div class="row" style="gap:1rem;flex-wrap:wrap;align-items:flex-end;margin-top:.75rem">
        <div class="field" style="flex:1;min-width:220px"><label>Song / music</label><label class="btn small" style="display:inline-flex">गाना चुनें (mp3, m4a, या reel का mp4)<input type="file" id="mo-song" accept="audio/*,video/mp4,.m4a,.mp3,.wav" hidden></label> <span id="mo-songname" class="small muted"></span>
          <select id="mo-libsong" style="margin-top:.4rem"><option value="">…या library का music</option></select>
          <div class="row" style="gap:.4rem;margin-top:.4rem;flex-wrap:nowrap"><input id="mo-reel" placeholder="…या 🔗 viral reel / Short का link — उसी का audio लगेगा" style="flex:1;min-width:0"><button type="button" class="btn small" id="mo-reel-go">🎵 Audio लें</button></div>
          <div id="mo-reel-st" class="small muted" style="margin-top:.25rem"></div></div>
        <div class="field"><label>Format</label><select id="mo-preset"><option value="ig-reel">9:16 Reel / Short</option><option value="yt-short">9:16 YouTube Short</option><option value="yt-long">16:9 YouTube</option></select></div>
        <div class="field"><label>लंबाई</label><select id="mo-len">${[[15, "15s"], [30, "30s"], [60, "60s"], [0, "पूरा song"]].map(([n, l]) => `<option value="${n}" ${n === 30 ? "selected" : ""}>${l}</option>`).join("")}</select></div>
        <div class="field"><label>🎨 Theme</label><select id="mo-theme"><option value="">Auto (song के हिसाब से)</option></select></div>
      </div>
      <label class="chk" style="margin:.5rem 0;display:flex;gap:.5rem;align-items:center"><input type="checkbox" id="mo-auto" checked> <span><b>✨ Auto beat-edit तुरंत शुरू करें</b> — beat पर cut, effects, color, auto-crop। बाद में हर cut बदल सकते हैं।</span></label>
      <label class="chk" style="margin:.5rem 0;display:flex;gap:.5rem;align-items:center"><input type="checkbox" id="mo-silent"> <span><b>🔇 Silent export</b> — trending / फ़िल्मी गाना सिर्फ़ beat के लिए; video बिना आवाज़ बनेगा और गाना आप Instagram / YouTube app में लगाएँगे (किस सेकंड से, यह editor बताएगा)।</span></label>
      <div class="field" id="mo-link-row" style="display:none"><label>गाने का app link <span class="small muted">— वैकल्पिक; Instagram audio या YouTube Shorts sound का link, बाद में एक click में खोलने के लिए</span></label><input id="mo-link" placeholder="https://www.instagram.com/reels/audio/…"></div>
    </div>
    <label class="chk" id="ap-row" style="margin:.5rem 0;display:flex;gap:.5rem;align-items:center"><input type="checkbox" name="autopilot" checked> <span><b>✈ Autopilot</b> — upload के बाद पूरा edit अपने-आप होगा (cuts, captions, zoom, music, Shorts, titles)। आपको बस देखकर मंज़ूरी देनी है।</span></label>
    <div class="field" id="tr-row"><label>Transcript (बोले शब्द)</label>
      <div class="chips" style="display:flex;gap:.5rem;flex-wrap:wrap">
        <label class="chip on" style="flex:1;min-width:240px"><input type="radio" name="transcript_mode" value="make" checked> <b>Transcript बनाएँ</b><br><span class="small muted">captions, text से edit, AI title/description, Shorts — सब इसी से बनते हैं</span></label>
        <label class="chip" style="flex:1;min-width:240px"><input type="radio" name="transcript_mode" value="skip"> <b>Transcript छोड़ें</b><br><span class="small muted">सिर्फ़ visual/beat edit — चुप्पी और scene से कट, बिना captions। बाद में एक click से transcript बन सकता है</span></label>
        <label class="chip" style="flex:1;min-width:240px"><input type="radio" name="transcript_mode" value="srt"> <b>मेरे पास SRT है</b><br><span class="small muted">वीडियो कहीं और edit हो चुकी है और उसकी subtitle फ़ाइल (.srt / .vtt) है — वही transcript बनेगी, कोई इंतज़ार या खर्च नहीं</span><br><input type="file" id="up-srt" accept=".srt,.vtt,text/plain,text/vtt" style="margin-top:.3rem;max-width:100%"></label>
      </div></div>
    <div class="field" id="theme-row"><label>🎨 Theme (optional) <span class="small muted">— रंग, captions, text, transitions, effects, music का mood एक साथ; autopilot इसे लगाएगा</span></label><select name="theme_id" id="up-theme"><option value="">— कोई theme नहीं (channel defaults) —</option></select></div>
    <div id="up-progress"></div>
    <div class="actionbar"><a class="btn quiet" href="#/">रद्द करें</a><button class="btn primary" id="start" disabled>Upload शुरू करें</button></div></form>`;
}
function bindNew() {
  if (/quick=1/.test(location.hash)) { const ap = document.querySelector("input[name=autopilot]"); if (ap) ap.checked = false; const sk = document.querySelector("input[name=transcript_mode][value=skip]"); if (sk) { sk.checked = true; document.querySelectorAll("#tr-row .chip").forEach((c) => c.classList.toggle("on", c.contains(sk))); } }
  const drop = $("#drop"), file = $("#file"); let chosen = null; let chosenAll = [];
  drop.onclick = () => file.click();
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); chosenAll = [...e.dataTransfer.files]; chosen = chosenAll[0]; pick(); };
  file.onchange = () => { chosenAll = [...file.files]; chosen = chosenAll[0]; pick(); };
  const MEDIA_EXT = /\.(mp4|mov|mkv|webm|m4v|avi|mts|m2ts|ts|3gp|3g2|wmv|flv|mpg|mpeg|mxf|ogv|wav|mp3|m4a|aac|flac|ogg|opus|wma)$/i;
  function pick() { if (!chosen) return;
    // only video/audio here: photos and other files are set aside and named, so one stray file cannot fail the whole upload
    const bad = chosenAll.filter((f) => !MEDIA_EXT.test(f.name)); chosenAll = chosenAll.filter((f) => MEDIA_EXT.test(f.name)); chosen = chosenAll[0] || null;
    const note = bad.length ? `<div class="note err" style="margin-top:.4rem">ये ${bad.length} file नहीं ली गईं (यहाँ सिर्फ़ वीडियो/ऑडियो): <b>${bad.map((f) => esc(f.name)).join(", ")}</b>${bad.some((f) => /\.(jpe?g|png|heic|heif|webp|gif)$/i.test(f.name)) ? "<br>Photos के लिए ऊपर <b>Montage</b> चुनें।" : ""}</div>` : "";
    if (!chosen) { $("#fname").innerHTML = note; $("#start").disabled = true; return; }
    $("#fname").innerHTML = (chosenAll.length > 1 ? chosenAll.map((f, i) => `${i + 1}. ${esc(f.name)} · ${gb(f.size)}`).join("<br>") : `${esc(chosen.name)} · ${gb(chosen.size)}`) + note; $("#start").disabled = false; }
  let ptype = "talking_head";
  const moBox = $("#mo-new"), moFiles = []; let moSong = null;
  api("GET", "/presets/themes").then((r) => { const opts = (r.themes || []).map((t) => `<option value="${t.id}">${t.emoji || ""} ${esc(t.label)}${t.saved ? " ⭐" : ""}</option>`).join(""); for (const id of ["#up-theme", "#mo-theme"]) { const el = $(id); if (el) el.innerHTML += opts; } }).catch(() => {});
  { const us = document.querySelector("#up-srt"); if (us) us.onchange = () => { const r = document.querySelector("input[name=transcript_mode][value=srt]"); if (r && us.files.length) { r.checked = true; r.onchange && r.onchange(); } }; }
  document.querySelectorAll("input[name=transcript_mode]").forEach((i) => (i.onchange = () => document.querySelectorAll("#tr-row .chip").forEach((c) => c.classList.toggle("on", c.contains(i) && i.checked))));
  document.querySelectorAll("input[name=ptype]").forEach((i) => (i.onchange = () => { ptype = i.value; document.querySelectorAll(".chip").forEach((c) => c.classList.toggle("on", c.contains(i))); const mont = ptype === "montage";
    drop.style.display = mont ? "none" : ""; moBox.hidden = !mont; $("#ap-row").style.display = mont ? "none" : "flex"; $("#tr-row").style.display = mont ? "none" : ""; $("#start").textContent = mont ? "Montage बनाएँ" : "Upload शुरू करें"; $("#start").disabled = mont ? false : !chosen;
    if (mont && !moBox.dataset.lib) { moBox.dataset.lib = "1"; api("GET", "/library").then((lib) => { $("#mo-libsong").innerHTML += lib.filter((x) => x.kind === "music").map((x) => `<option value="${x.id}">${esc(x.name)}</option>`).join(""); }).catch(() => {}); } }));
  const moDrop = $("#mo-drop"), moIn = $("#mo-files");
  const moShow = () => { $("#mo-fnames").innerHTML = moFiles.length ? moFiles.map((f, n) => `${n + 1}. ${esc(f.name)} · ${gb(f.size)}`).join("<br>") : ""; };
  moDrop.onclick = (e) => { if (e.target === moIn) return; moIn.click(); };
  moDrop.ondragover = (e) => { e.preventDefault(); moDrop.classList.add("over"); }; moDrop.ondragleave = () => moDrop.classList.remove("over");
  moDrop.ondrop = (e) => { e.preventDefault(); moDrop.classList.remove("over"); moFiles.push(...[...e.dataTransfer.files].filter((f) => /^(video|image)\//.test(f.type) || /\.(mov|mkv|mp4|jpe?g|png|webp)$/i.test(f.name))); moShow(); };
  moIn.onchange = () => { moFiles.push(...moIn.files); moIn.value = ""; moShow(); };
  $("#mo-silent").onchange = (e) => { $("#mo-link-row").style.display = e.target.checked ? "" : "none"; };
  $("#mo-song").onchange = (e) => { moSong = e.target.files[0] || null; $("#mo-songname").textContent = moSong ? moSong.name : ""; if (moSong) { reelSong = null; $("#mo-reel-st").textContent = ""; } };
  // a viral reel's link: its audio becomes the montage song (Instagram, YouTube Shorts, Facebook, X …)
  let reelSong = null, reelBusy = null;
  const reelFetch = () => { const u = $("#mo-reel").value.trim(); if (!u) return Promise.resolve(null); if (reelSong && reelSong.url === u) return Promise.resolve(reelSong.item); if (reelBusy) return reelBusy;
    const st = $("#mo-reel-st"), b = $("#mo-reel-go"); b.disabled = true; st.innerHTML = "⏳ link से audio निकाल रहा हूँ… (10–60 सेकंड)";
    reelBusy = api("POST", "/library/from-link", { url: u, channel_id: S.channel }).then((it) => { reelSong = { url: u, item: it };
      st.innerHTML = `✓ <b>${esc(it.name)}</b> · ${it.meta?.duration ? fmtDur(it.meta.duration) : ""} — यही गाना video में बजेगा (Library में भी रख दिया)।
        <span class="muted">Instagram पर copyright से बचना हो तो नीचे “🔇 Silent export” चुनें और गाना app में लगाएँ।</span>`;
      moSong = null; $("#mo-songname").textContent = ""; $("#mo-libsong").value = "";
      // the song plays in the video (Silent export stays the creator's own choice); keep the link for the "किस सेकंड से" helper
      if (!$("#mo-link").value) $("#mo-link").value = u;
      return it; }).catch((e) => { st.innerHTML = `<span style="color:var(--red,#e5534b)">${esc(e.message)}</span>`; throw e; }).finally(() => { reelBusy = null; b.disabled = false; });
    return reelBusy; };
  $("#mo-reel-go").onclick = () => reelFetch().catch(() => {});
  $("#mo-libsong").addEventListener("change", (e) => { if (e.target.value && reelSong) { reelSong = null; $("#mo-reel").value = ""; $("#mo-reel-st").textContent = "Library वाला गाना लगेगा (link वाला हटाया)"; } });
  $("#mo-reel").onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); reelFetch().catch(() => {}); } };
  if (/type=montage/.test(location.hash)) { const r = document.querySelector('input[name=ptype][value=montage]'); if (r) { r.checked = true; r.onchange(); } }
  $("#new").onsubmit = async (e) => {
    e.preventDefault();
    const f = e.target;
    if (ptype === "montage") {
      const auto = $("#mo-auto").checked; const libSong = $("#mo-libsong").value;
      if (auto && !moFiles.length) return toast("पहले clips/photos चुनें");
      let reelItem = null;
      if (!moSong && !libSong && $("#mo-reel").value.trim()) { try { reelItem = await reelFetch(); } catch { return; } }
      if (auto && !moSong && !libSong && !reelItem) return toast("गाना चुनें — file, library का music या reel का link");
      $("#start").disabled = true; const prog = $("#up-progress");
      try {
        const p = await api("POST", "/projects", { title: f.title.value, language: f.language.value, kind: "montage", channel_id: S.channel });
        const ids = [];
        for (let n = 0; n < moFiles.length; n++) { const fl = moFiles[n]; const kind = fl.type.startsWith("image/") || /\.(jpe?g|png|webp)$/i.test(fl.name) ? "image" : "broll";
          const d = await libPut(kind, fl, (pc) => { prog.innerHTML = `<p class="small muted">Clip ${n + 1}/${moFiles.length} upload — ${pc}%</p><div class="progress"><i style="width:${pc}%"></i></div>`; }); ids.push({ id: d.id, duration: d.meta?.duration }); }
        let music = libSong || reelItem?.id;
        if (moSong) { const d = await libPut("music", moSong, (pc) => { prog.innerHTML = `<p class="small muted">गाना upload — ${pc}%</p><div class="progress"><i style="width:${pc}%"></i></div>`; }); music = d.id; }
        if (auto) { await api("POST", `/projects/${p.id}/montage`, { mode: "auto", replan: true, auto_render: true, plan: null, clips: ids, music, preset: $("#mo-preset").value, max_seconds: +$("#mo-len").value, look: "auto", pace: "auto", effects_level: "auto", reframe: "smart", slowmo: true, texts: [], theme: $("#mo-theme").value || "", intro: !!$("#mo-theme").value, outro: false, beat_only: $("#mo-silent").checked, song_link: $("#mo-silent").checked ? $("#mo-link").value.trim() : "" }); toast("Clips देखे जा रहे हैं → beat plan → video ⏳"); }
        go("/projects/" + p.id);
      } catch (err) { prog.innerHTML = `<div class="note err">${esc(err.message)}</div>`; $("#start").disabled = false; }
      return;
    }
    if (!chosen) return;
    $("#start").disabled = true;
    try {
      const srtFile = f.transcript_mode.value === "srt" ? $("#up-srt")?.files?.[0] : null;
      if (f.transcript_mode.value === "srt" && !srtFile) { toast("पहले SRT / VTT फ़ाइल चुनें (या “Transcript बनाएँ” चुनें)"); $("#start").disabled = false; return; }
      const srtText = srtFile ? await srtFile.text() : "";
      const p = await api("POST", "/projects", { title: f.title.value, language: f.language.value, autopilot: f.autopilot.checked, skip_transcript: f.transcript_mode.value !== "make", theme_id: $("#up-theme")?.value || "", channel_id: S.channel });
      if (srtText) { try { const r = await api("POST", `/projects/${p.id}/transcript/import`, { text: srtText, language: f.language.value }); toast(`SRT पढ़ ली ✓ ${r.words} शब्द — upload पूरा होते ही captions तैयार`); } catch (e) { toast("SRT नहीं पढ़ी जा सकी: " + e.message + " — वीडियो बिना transcript के खुलेगी, editor के Captions tab से दोबारा डाल सकते हैं", 8000); } }
      const ideaId = (location.hash.match(/idea=([0-9a-f]+)/) || [])[1]; if (ideaId) api("PATCH", `/ideas/${ideaId}`, { project_id: p.id, status: "recorded" }).catch(() => {});
      const ctl = uploadControl();
      const prog = (label) => (done, total, info) => { const box = $("#up-progress"); if (!box) return;
        box.innerHTML = uploadProgressHtml(label, done, total, info, ctl); const pb = $("#up-pause", box); if (pb) pb.onclick = () => { if (ctl.paused) ctl.resume(); else ctl.pause(); pb.textContent = ctl.paused ? "▶ जारी रखें" : "⏸ रोकें"; $("#up-state", box).textContent = ctl.paused ? "रुका हुआ" : ""; }; };
      if (chosenAll.length > 1) {
        for (let i = 0; i < chosenAll.length; i++) { const f = chosenAll[i]; await uploadFile(p.id, f, prog(`Clip ${i + 1}/${chosenAll.length}`), { clip: true, start: i === chosenAll.length - 1, ctl }); }
      } else
      await uploadFile(p.id, chosen, prog(""), { ctl });
      toast("Upload पूरा हुआ — जाँच शुरू हो गई"); go("/projects/" + p.id);
    } catch (err) { $("#up-progress").innerHTML = `<div class="note err">${esc(err.message)} — फिर से कोशिश करें, upload वहीं से आगे चलेगा।</div>`; $("#start").disabled = false; }
  };
}
function libPut(kind, file, onPct, extra = {}) {
  // big files go in 8 MB pieces (Cloudflare cuts a single request above 100 MB); small ones in one request with progress
  if (file.size > 8 * 1024 * 1024) return libPutChunked(kind, file, onPct, extra);
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("PUT", `/api/library?kind=${kind}&filename=${encodeURIComponent(file.name)}${S.channel ? "&channel=" + S.channel : ""}`);
    x.setRequestHeader("authorization", "Bearer " + S.token); x.setRequestHeader("content-type", "application/octet-stream");
    x.upload.onprogress = (e) => { if (e.lengthComputable) onPct(Math.round(e.loaded / e.total * 100)); };
    x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText); } catch {} if (x.status < 300) resolve(d); else reject(new Error(d.error || `upload ${x.status}`)); };
    x.onerror = () => reject(new Error("network — upload टूट गया, फिर कोशिश करें"));
    x.send(file);
  });
}
async function libPutChunked(kind, file, onPct, extra = {}) {
  const up = await api("POST", "/library/uploads", { kind, filename: file.name, size: file.size, channel: S.channel || null, scope: extra.scope, tags: extra.tags });
  let off = up.received, tries = 0;
  while (off < file.size) {
    const part = file.slice(off, Math.min(file.size, off + up.chunk)); const hash = await sha256Hex(part);
    try { const r = await api("PUT", `/library/uploads/${up.upload_id}/chunk`, null, { data: part, offset: off, sha256: hash }); off = r.received; tries = 0; onPct(Math.round(off / file.size * 100)); }
    catch (err) {
      if (err.received != null) { off = err.received; if (err.code === "hash" && ++tries > 3) throw new Error("upload में data ख़राब हो रहा है — network बदलकर फिर कोशिश करें"); continue; }
      if (++tries > 3) throw new Error("network — upload रुका; फिर से दबाएँ, वहीं से आगे चलेगा");
      await new Promise((res) => setTimeout(res, 1000 * 2 ** (tries - 1)));
      try { off = (await api("GET", `/library/uploads/${up.upload_id}`)).received; } catch { /* still offline */ }
    }
  }
  return api("POST", `/library/uploads/${up.upload_id}/finish`, {});
}
// Resumable upload: 8 MB chunks, each with its SHA-256 so a damaged chunk is re-sent; a dropped connection retries
// with backoff and continues from the byte the server has (also after a page reload — the server remembers).
// opts.ctl = uploadControl() gives pause/resume/cancel; onProgress(done, total, info).
function uploadProgressHtml(label, done, total, info, ctl) {
  const pc = (done / total * 100).toFixed(1);
  const note = info?.retry ? `network टूटा — ${info.retry}/3 कोशिश…` : info?.resumed ? "वहीं से आगे" : "";
  return `<p class="small muted row between"><span>${label ? label + " — " : ""}${gb(done)} / ${gb(total)} <span id="up-state" class="muted">${ctl?.paused ? "रुका हुआ" : note}</span></span>${ctl ? `<button type="button" class="btn small quiet" id="up-pause">${ctl.paused ? "▶ जारी रखें" : "⏸ रोकें"}</button>` : ""}</p><div class="progress"><i style="width:${pc}%"></i></div>`;
}
function uploadControl() {
  const c = { paused: false, cancelled: false, _wake: null };
  c.pause = () => { c.paused = true; };
  c.resume = () => { c.paused = false; if (c._wake) { c._wake(); c._wake = null; } };
  c.cancel = () => { c.cancelled = true; c.resume(); };
  c.wait = () => (c.paused ? new Promise((res) => (c._wake = res)) : Promise.resolve());
  return c;
}
async function sha256Hex(blob) {
  if (!window.crypto?.subtle) return "";  // http:// on the LAN has no WebCrypto — the server then skips the check
  try { const d = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer()); return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join(""); } catch { return ""; }
}
async function uploadFile(pid, file, onProgress, opts = {}) {
  const ctl = opts.ctl || uploadControl();
  const up = await api("POST", `/projects/${pid}/uploads`, { filename: file.name, size: file.size, clip: !!opts.clip });
  let off = up.received; const chunk = up.chunk; let tries = 0;
  if (off) onProgress(off, file.size, { resumed: true });
  while (off < file.size) {
    await ctl.wait(); if (ctl.cancelled) throw new Error("upload रद्द");
    const part = file.slice(off, Math.min(file.size, off + chunk));
    const hash = await sha256Hex(part);
    let r;
    try { r = await api("PUT", `/projects/${pid}/uploads/${up.upload_id}/chunk`, null, { data: part, offset: off, sha256: hash }); tries = 0; }
    catch (err) {
      if (err.received != null) { off = err.received; if (err.code === "hash" && ++tries > 3) throw new Error("upload में data ख़राब हो रहा है — network बदलकर फिर कोशिश करें"); continue; }
      if (++tries > 3) throw new Error((err.message || "network") + " — upload रुका; बाद में फिर शुरू करें, वहीं से चलेगा");
      onProgress(off, file.size, { retry: tries });
      await new Promise((res) => setTimeout(res, 1000 * 2 ** (tries - 1)));
      try { const st = await api("GET", `/projects/${pid}/uploads/${up.upload_id}`); off = st.received; } catch {}
      continue;
    }
    off = r.received; onProgress(off, file.size);
  }
  return api("POST", `/projects/${pid}/uploads/${up.upload_id}/finish`, { start: opts.start !== false });
}

function hasOverrides(c) { return c && (c.position || c.primary || c.font || (c.size_scale && c.size_scale != 1)); }
function stylePreview(cs, on) {
  const words = ["मेहनत", "कभी", "बेकार", "नहीं"];
  const hiIdx = cs.mode === "line" ? -1 : 2;
  const box = cs.box === "line" ? `background:${cs.box_color || "#000"}CC;padding:.15em .4em;border-radius:4px;` : "";
  const glow = cs.glow ? `text-shadow:0 0 6px ${cs.outline_color}, 0 0 12px ${cs.outline_color};` : "";
  const stroke = cs.outline ? `-webkit-text-stroke:${Math.max(0.5, cs.outline * 160)}px ${cs.outline_color || "#000"};paint-order:stroke fill;` : "";
  const size = Math.round(10 + (cs.size || 0.06) * 120);
  const n = Math.min(words.length, cs.max_words || 4);
  const txt = words.slice(0, n).map((w, i) => {
    const t = cs.uppercase ? w : w;
    if (i === hiIdx || (hiIdx >= n && i === n - 1)) {
      if (cs.box === "word") return `<span style="background:${cs.box_color};color:${cs.highlight};padding:0 .2em;border-radius:.2em;${stroke}">${t}</span>`;
      return `<span style="color:${cs.highlight};${cs.mode === "pop" ? "transform:scale(1.15);display:inline-block;" : ""}${stroke}">${t}</span>`;
    }
    return `<span style="${stroke}">${t}</span>`;
  }).join(" ");
  const pos = cs.position === "center" ? "center" : cs.position === "top" ? "flex-start" : "flex-end";
  return `<label class="stylecard ${on ? "on" : ""}" title="${esc(cs.description || "")}"><input type="radio" name="cstyle" value="${cs.id}" ${on ? "checked" : ""}>
    <div class="scr" style="justify-content:${pos}"><div style="font-family:'${cs.font}',var(--font);font-weight:${cs.bold === false ? 400 : 800};font-size:${size}px;color:${cs.primary};line-height:1.15;${box}${glow}text-align:center">${txt}</div></div>
    <b>${esc(cs.label)}</b></label>`;
}

// ---------- project ----------
function projectView(p) {
  const [label, cls] = STATUS[p.status] || [p.status, ""];
  const proxy = p.assets.find((a) => a.kind === "proxy");
  const job = p.jobs.find((j) => ["running", "queued"].includes(j.status));
  const canEdit = S.user.role !== "viewer";
  let body = "";
  if (p.status === "uploading") body = `<div class="note">Upload पूरा नहीं हुआ। <a href="#/new">नया वीडियो</a> से फ़ाइल फिर से डालें।</div>`;
  else if (["preparing", "transcribing", "cutting"].includes(p.status)) body = workingView(p, job);
  else if (p.status === "failed") body = `<div class="note err"><b>रुक गया:</b> ${esc(p.status_note)}</div>${canEdit ? `<button class="btn" id="retry-cuts">कट दोबारा ढूँढें</button>` : ""}`;
  else body = reviewView(p, proxy, canEdit) + renderSection(p, canEdit) + outputsSection(p, canEdit);
  return `<div class="row between"><div><a class="btn quiet" href="#/projects" style="padding-left:0">← सभी projects</a><h1 id="title" ${canEdit ? 'contenteditable="true" spellcheck="false"' : ""}>${esc(p.title)}</h1>
      <span class="status ${cls}">${label}</span> <span class="muted small">${esc(p.status_note || "")}</span></div>
      ${canEdit ? `<span class="row"><a class="btn" href="#/thumbs/${p.id}">Thumbnail</a><button class="btn danger quiet" id="del">हटाएँ</button></span>` : ""}</div>
    ${p.meta.duration ? `<p class="muted small">${fmt(p.meta.duration)} · ${p.meta.width}×${p.meta.height} · ${p.meta.fps} fps · भाषा ${{hi:"हिंदी",en:"English",auto:"पहचान बाकी"}[p.language] || p.language} · आवाज़ ${p.meta.denoise === "deepfilternet" ? "DeepFilterNet से साफ़" : p.meta.denoise === "ffmpeg" ? "साफ़ की गई" : "जैसी थी"}</p>` : ""}
    ${body}`;
}
// the 11-step autopilot strip as the dashboard draws it (the editor has its own in pro.js)
function apStrip(p) {
  const st = p.meta?.autopilot; if (!p.settings?.autopilot || !st?.stage || !st.total) return "";
  const total = +st.total || 11; const step = +st.step || 1; const failed = !!st.failed;
  return `<div class="apstrip ${failed ? "fail" : ""}"><div class="row between"><b class="small">✈ Autopilot · ${step}/${total}</b>${failed && S.user.role !== "viewer" ? `<button class="btn small primary" id="ap-resume">↻ Autopilot फिर चलाएँ</button>` : ""}</div>
    <div class="apsteps">${Array.from({ length: total }, (_, i) => `<i class="${i + 1 < step ? "done" : i + 1 === step ? (failed ? "failed" : "cur") : ""}"></i>`).join("")}</div>
    <div class="small muted">${esc(failed ? (p.status_note || "").slice(0, 160) : st.label || "")}</div></div>`;
}
function jobSub(j) {
  if (!j) return "";
  if (j.status === "queued") return j.queue_pos ? `कतार में ${j.queue_pos}/${Math.max(j.queue_len || 0, j.queue_pos)}` : "कतार में";
  return [(+j.attempts || 0) > 1 ? `कोशिश ${j.attempts}/3` : "", j.message || ""].filter(Boolean).join(" · ");
}
function cancelBtn(j) { return j && S.user.role !== "viewer" ? `<button class="btn small quiet" data-jcancel="${j.id}" title="यह काम रोकें">✕ रद्द करें</button>` : ""; }
function workingView(p, job) {
  const act = (p.jobs || []).find((j) => ["queued", "running"].includes(j.status)) || job;
  return `<div class="section"><h2>${(STATUS[p.status] || [])[0]}</h2>${apStrip(p)}
    <div class="progress"><i style="width:${act ? act.progress : 0}%"></i></div>
    <p class="muted small row between" style="margin-top:.5rem"><span>${esc(jobSub(act))}${p.status === "transcribing" ? " — इसके लिए GPU worker चाहिए (Status पेज देखें)" : ""}</span><span class="row" style="gap:.4rem">${S.user.role !== "viewer" ? `<button class="btn small" id="wk-restart" title="अटका हो तो यह काम दोबारा शुरू करें">🔄 फिर से चालू करें</button>` : ""}${cancelBtn(act)}</span></p></div>`;
}
function reviewView(p, proxy, canEdit) {
  const edl = p.edl || { cuts: [], duration: p.meta.duration || 0, stats: {} };
  const dur = edl.duration || 1;
  const cuts = edl.cuts || [];
  const words = (p.transcript?.segments || []).flatMap((s) => s.words || []);
  return `<div class="section"><div class="row between"><h2>कट की जाँच</h2>
      <span class="muted small">${edl.stats.cuts || 0} कट · ${(edl.stats.removed_seconds || 0).toFixed(1)}s हटेंगे · अंतिम ${fmt(edl.stats.final_seconds ?? dur)}</span></div>
    ${proxy ? `<video class="preview" id="preview" src="${proxy.url}" controls playsinline preload="metadata"></video>` : ""}
    <div class="timeline"><div class="track" id="track">
      <div class="keep" style="left:0;width:100%"></div>
      ${cuts.map((c) => `<div class="cut ${c.enabled ? "" : "off"}" data-id="${c.id}" style="left:${(c.start / dur * 100).toFixed(2)}%;width:${Math.max(0.3, (c.end - c.start) / dur * 100).toFixed(2)}%" title="${c.reason} ${fmt(c.start)}–${fmt(c.end)}"></div>`).join("")}
      <div class="play" id="play" style="left:0"></div></div>
      <div class="ticks"><span>0:00</span><span>${fmt(dur / 2)}</span><span>${fmt(dur)}</span></div></div>
    ${cuts.length ? `<ul class="cutlist">${cuts.map((c) => `<li class="${c.enabled ? "" : "off"}" data-id="${c.id}">
        <label><input type="checkbox" class="cut-on" data-id="${c.id}" ${c.enabled ? "checked" : ""} ${canEdit ? "" : "disabled"}></label>
        <div><span class="reason ${c.reason}">${{ silence: "चुप्पी", filler: "अं-आं", retake: "दोबारा बोला" }[c.reason] || c.reason}</span> ${c.text ? `<span class="small muted">“${esc(c.text)}”</span>` : ""}</div>
        <button class="btn quiet small seek" data-t="${c.start}"><span class="t">${fmt(c.start)}</span> → ${fmt(c.end)}</button></li>`).join("")}</ul>`
      : `<p class="muted">कोई कट नहीं सुझाया गया — recording पहले से साफ़ है।</p>`}
    ${canEdit ? `<div class="row" style="margin-top:.75rem"><button class="btn" id="save-cuts">कट सेव करें</button>
      <label class="small muted">रुकावट की सीमा <input type="number" id="max-pause" step="0.1" min="0.2" max="3" value="${edl.options?.max_pause ?? 0.55}" style="width:70px;background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:.2rem .4rem"> s</label>
      <button class="btn quiet" id="recut">दोबारा ढूँढें</button></div>` : ""}
    ${words.length ? `<details style="margin-top:1rem"><summary class="muted">Transcript (${words.length} शब्द) — किसी शब्द पर click करके वहाँ जाएँ</summary>
      <p class="words" id="words">${words.map((w, i) => `<span data-i="${i}" data-s="${w.start}" data-e="${w.end}">${esc(w.w)}</span>`).join(" ")}</p></details>` : ""}
  </div>`;
}
function renderSection(p, canEdit) {
  if (!canEdit || !S.presets) return "";
  const d = p.render_defaults;
  return `<div class="section"><h2>Render</h2>
    <div class="field"><label>कहाँ के लिए</label><div class="choices">${S.presets.platforms.map((pl) => `<label class="chip ${d.presets.includes(pl.id) ? "on" : ""}"><input type="checkbox" name="preset" value="${pl.id}" ${d.presets.includes(pl.id) ? "checked" : ""}>${esc(pl.label)}</label>`).join("")}</div></div>
    <div class="field"><label>Caption style</label><div class="styles">${S.presets.caption_styles.map((cs) => stylePreview(cs, d.caption_style === cs.id)).join("")}</div></div>
    <details class="capopts" ${hasOverrides(d.captions) ? "open" : ""}><summary class="muted">Caption अपने हिसाब से बदलें — आकार, जगह, रंग, font</summary>
      <div class="row" style="margin-top:.6rem">
        <div class="field"><label>आकार</label><input type="range" id="cap-size" min="0.6" max="1.8" step="0.05" value="${d.captions?.size_scale ?? 1}"></div>
        <div class="field"><label>जगह</label><select id="cap-pos"><option value="">style जैसी</option><option value="bottom" ${d.captions?.position === "bottom" ? "selected" : ""}>नीचे</option><option value="center" ${d.captions?.position === "center" ? "selected" : ""}>बीच में</option><option value="top" ${d.captions?.position === "top" ? "selected" : ""}>ऊपर</option></select></div>
        <div class="field"><label>अक्षर का रंग</label><input type="color" id="cap-primary" value="${d.captions?.primary || "#ffffff"}"></div>
        <div class="field"><label>Highlight रंग</label><input type="color" id="cap-highlight" value="${d.captions?.highlight || "#ffd400"}"></div>
        <div class="field"><label>Font</label><select id="cap-font"><option value="">style जैसा</option>${(S.presets.fonts || []).map((f) => `<option ${d.captions?.font === f ? "selected" : ""}>${f}</option>`).join("")}</select></div>
        <label class="small muted" style="align-self:end;padding-bottom:1rem"><input type="checkbox" id="cap-usecolors" ${d.captions?.primary ? "checked" : ""}> ऊपर के रंग लागू करें</label>
      </div></details>
    <div class="row"><div class="field" style="flex:1;min-width:200px"><label>शुरुआत का hook (3 सेकंड; खाली छोड़ें तो नहीं लगेगा)</label><input id="hook" value="${esc(d.hook?.text || "")}" placeholder="4 बजे उठने वाला लड़का"></div>
      <div class="field"><label>9:16 में चेहरा कहाँ</label><select id="focus"><option value="0.5" ${d.focus_x == 0.5 ? "selected" : ""}>बीच</option><option value="0.25" ${d.focus_x == 0.25 ? "selected" : ""}>बाएँ</option><option value="0.75" ${d.focus_x == 0.75 ? "selected" : ""}>दाएँ</option></select></div></div>
    <div class="actionbar"><button class="btn primary" id="render" ${p.status === "rendering" ? "disabled" : ""}>${p.status === "rendering" ? "Render हो रहा है…" : "Render करें"}</button></div></div>`;
}
function outputsSection(p, canEdit) {
  const outs = p.assets.filter((a) => a.kind === "render");
  if (!outs.length && p.status !== "rendering") return "";
  const job = p.jobs.find((j) => j.kind === "render" && ["running", "queued"].includes(j.status));
  return `<div class="section"><div class="row between"><h2>तैयार वीडियो</h2>
      ${p.status === "review_output" && S.user.role === "admin" ? `<button class="btn primary" id="approve">मंज़ूरी दें</button>` : p.status === "approved" ? `<span class="status approved">मंज़ूर</span>` : ""}</div>
    ${p.status === "rendering" ? `${apStrip(p)}<div class="progress"><i style="width:${job ? job.progress : 0}%"></i></div><p class="muted small row between" style="margin-top:.4rem"><span>${esc(jobSub(job))}</span>${cancelBtn(job)}</p>` : ""}
    <div class="outputs">${outs.map((a) => { const pl = S.presets?.platforms.find((x) => x.id === a.label); const srt = p.assets.find((s) => s.kind === "subtitle" && s.label === a.label); const stale = a.meta?.edit_sig && p.edit_sig && a.meta.edit_sig !== p.edit_sig;
      return `<div class="output ${a.meta.height > a.meta.width ? "vertical" : ""} ${stale ? "stale" : ""}"><video src="${a.url}" controls playsinline preload="metadata"></video>
        <div class="row between" style="margin-top:.4rem"><b>${esc(pl ? pl.label : a.label)}</b><span class="muted small">${fmt(a.meta.duration)} · ${gb(a.size)}</span></div>${stale ? `<div class="small stalebadge">⚠ पुराना — बदलाव के बाद दोबारा render करें</div>` : ""}
        <div class="row"><a class="btn small" href="${a.url}&download=1">Download</a>${srt ? `<a class="btn quiet small" href="${srt.url}&download=1">SRT</a>` : ""}${canEdit ? `<button class="btn quiet small" data-review="${a.id}" title="client को link भेजें — बिना login देखे और समय पर comment करे">🔗 Review link</button>` : ""}</div></div>`; }).join("")}</div>
    ${p.status === "review_output" && S.user.role !== "admin" ? `<p class="muted small" style="margin-top:.75rem">मंज़ूरी admin देंगे।</p>` : ""}</div>`;
}

function bindProject(p) {
  const title = $("#title");
  if (title && title.isContentEditable) title.onblur = async () => { const t = title.textContent.trim(); if (t && t !== p.title) { await api("PATCH", `/projects/${p.id}`, { title: t }); toast("नाम बदल दिया"); load().then(render); } };
  const del = $("#del"); if (del) del.onclick = () => deleteProject(p, () => go("/projects"));
  document.querySelectorAll("[data-review]").forEach((b) => (b.onclick = async () => { b.disabled = true;
    try { const d = await api("POST", `/projects/${p.id}/reviews`, { asset_id: b.dataset.review, days: 14 });
      let copied = false; try { await navigator.clipboard.writeText(d.review.url); copied = true; } catch {}
      if (copied) toast("🔗 Review link copy हो गया — client को भेजें। Comments editor के Export में दिखेंगे।", 6000); else prompt("यह link client को भेजें", d.review.url); }
    catch (e) { toast(e.message); } b.disabled = false; }));
  document.querySelectorAll("[data-jcancel]").forEach((b) => (b.onclick = async () => { if (!confirm("यह काम रद्द करें?")) return; b.disabled = true;
    try { await api("POST", `/projects/${p.id}/jobs/${b.dataset.jcancel}/cancel`); toast("रद्द किया"); load().then(render); } catch (e) { toast(e.message); b.disabled = false; } }));
  const apr = $("#ap-resume"); if (apr) apr.onclick = async () => { apr.disabled = true; try { const r = await api("POST", `/projects/${p.id}/autopilot/resume`); toast(`✈ Autopilot step ${r.step || ""} से फिर चला`); load().then(render); } catch (e) { toast(e.message); apr.disabled = false; } };
  const wkr = $("#wk-restart"); if (wkr) wkr.onclick = async () => { if (!confirm("यह काम दोबारा शुरू करें?")) return; wkr.disabled = true;
    try { const path = p.status === "preparing" ? "restart" : p.status === "transcribing" ? "retranscribe" : "recut"; await api("POST", `/projects/${p.id}/${path}`, {}); toast("दोबारा शुरू किया"); load().then(render); } catch (e) { toast(e.message); wkr.disabled = false; } };
  const retry = $("#retry-cuts"); if (retry) retry.onclick = () => api("POST", `/projects/${p.id}/recut`, {}).then(() => load().then(render));
  const video = $("#preview"), track = $("#track"), play = $("#play");
  const dur = p.edl?.duration || p.meta.duration || 1;
  if (video && track) {
    video.ontimeupdate = () => { play.style.left = (video.currentTime / dur * 100) + "%"; const now = $("#words span.now"); if (now) now.classList.remove("now");
      const w = [...document.querySelectorAll("#words span")].find((s) => +s.dataset.s <= video.currentTime && +s.dataset.e >= video.currentTime); if (w) w.classList.add("now"); };
    track.onclick = (e) => { const r = track.getBoundingClientRect(); video.currentTime = (e.clientX - r.left) / r.width * dur; video.play(); };
    document.querySelectorAll(".seek").forEach((b) => (b.onclick = () => { video.currentTime = Math.max(0, +b.dataset.t - 0.6); video.play(); }));
    document.querySelectorAll("#words span").forEach((s) => (s.onclick = () => { video.currentTime = +s.dataset.s; video.play(); }));
  }
  document.querySelectorAll(".cut-on").forEach((cb) => (cb.onchange = () => {
    const id = cb.dataset.id; const c = p.edl.cuts.find((x) => x.id === id); c.enabled = cb.checked;
    $(`.track .cut[data-id="${id}"]`)?.classList.toggle("off", !cb.checked); $(`.cutlist li[data-id="${id}"]`)?.classList.toggle("off", !cb.checked);
    document.querySelectorAll("#words span").forEach((s) => { const mid = (+s.dataset.s + +s.dataset.e) / 2; s.classList.toggle("cut", p.edl.cuts.some((x) => x.enabled && x.start <= mid && mid <= x.end)); });
  }));
  const save = $("#save-cuts"); if (save) save.onclick = async () => { await api("PATCH", `/projects/${p.id}`, { edl: { cuts: p.edl.cuts } }); toast("कट सेव हो गए"); load().then(render); };
  const recut = $("#recut"); if (recut) recut.onclick = async () => { await api("POST", `/projects/${p.id}/recut`, { options: { max_pause: +$("#max-pause").value } }); load().then(render); };
  document.querySelectorAll(".stylecard input").forEach((i) => (i.onchange = () => { document.querySelectorAll(".stylecard").forEach((c) => c.classList.remove("on")); i.closest(".stylecard").classList.add("on"); }));
  document.querySelectorAll(".chip input").forEach((i) => (i.onchange = () => { if (i.type === "radio") i.closest(".choices").querySelectorAll(".chip").forEach((c) => c.classList.remove("on")); i.closest(".chip").classList.toggle("on", i.checked); }));
  const rb = $("#render"); if (rb) rb.onclick = async () => {
    const presets = [...document.querySelectorAll('input[name=preset]:checked')].map((i) => i.value);
    const caption_style = $('input[name=cstyle]:checked')?.value;
    const useColors = $("#cap-usecolors")?.checked;
    const captions = { size_scale: +($("#cap-size")?.value || 1), position: $("#cap-pos")?.value || "", font: $("#cap-font")?.value || "",
      primary: useColors ? $("#cap-primary").value : "", highlight: useColors ? $("#cap-highlight").value : "" };
    try { await api("POST", `/projects/${p.id}/render`, { presets, caption_style, captions, hook: { text: $("#hook").value.trim(), seconds: 3 }, focus_x: +$("#focus").value }); toast("Render शुरू हो गया"); load().then(render); }
    catch (err) { toast(err.message); }
  };
  const ap = $("#approve"); if (ap) ap.onclick = async () => { if (confirm("यह वीडियो मंज़ूर करें? इसके बाद download/publish किया जा सकेगा।")) { await api("POST", `/projects/${p.id}/approve`); toast("मंज़ूरी दे दी"); load().then(render); } };
}

// ---------- users / status ----------
function usersView() {
  return `<h1>Users</h1><p class="muted">Admin सब कुछ कर सकता है और आख़िरी मंज़ूरी देता है। Editor upload, कट और render कर सकता है। Viewer सिर्फ़ देख सकता है।</p>
    <div class="tablewrap"><table><tr><th>नाम</th><th>Email</th><th>Role</th><th>आख़िरी login</th><th></th></tr>${(S.users || []).map((u) => `<tr class="${u.active ? "" : "muted"}"><td>${esc(u.name)}</td><td>${esc(u.email)}</td>
      <td><select data-id="${u.id}" class="role" ${u.id === S.user.id ? "disabled" : ""}>${["admin", "editor", "viewer"].map((r) => `<option ${u.role === r ? "selected" : ""}>${r}</option>`).join("")}</select></td>
      <td class="small">${u.last_login_at ? new Date(u.last_login_at).toLocaleString("hi-IN") : "कभी नहीं"}</td>
      <td>${u.twofa ? `<span class="pill" title="2-step verification चालू">🔐</span> ` : ""}${u.twofa && u.id !== S.user.id ? `<button class="btn quiet small tf-reset" data-id="${u.id}" title="user का phone और recovery codes दोनों खो गए हों तब">2FA बंद</button> ` : ""}${u.id !== S.user.id ? `<button class="btn quiet small toggle" data-id="${u.id}" data-active="${u.active}">${u.active ? "बंद करें" : "चालू करें"}</button>` : ""}</td></tr>`).join("")}</table></div>
    <div class="section" id="teams-sec"><h2>👥 Teams</h2><p class="muted small">Team = users का समूह, जिसका Library में अपना folder होता है: उसमें रखी चीज़ें सिर्फ़ team के लोगों (और leader, admin) को दिखती हैं। हर user का “🔒 मेरा folder” अलग रहता है; “साझा” सबको दिखता है।</p>
      ${(S.teams?.teams || []).map((t) => `<div class="tl-team" data-team="${t.id}" style="border:1px solid var(--line);border-radius:10px;padding:.7rem .9rem;margin-bottom:.5rem"><div class="row between" style="flex-wrap:wrap;gap:.4rem"><b>${esc(t.name)}</b><span class="small muted">leader: ${esc(t.leader || "—")} · ${t.members.length} लोग · ${t.items} items</span>${S.teams?.can_manage ? `<button class="btn quiet small team-del">हटाएँ</button>` : ""}</div>
        <div class="row" style="flex-wrap:wrap;gap:.3rem .9rem;margin-top:.4rem">${(S.users || []).filter((u) => u.active !== false).map((u) => `<label class="small" style="display:flex;gap:.3rem;align-items:center"><input type="checkbox" class="team-mem" value="${u.id}" ${t.members.some((m) => m.id === u.id) ? "checked" : ""}> ${esc(u.name)}</label>`).join("")}</div>
        ${S.teams?.can_manage ? `<div class="row" style="gap:.5rem;margin-top:.4rem;align-items:center"><span class="small muted">leader</span><select class="team-leader small"><option value="">—</option>${(S.users || []).map((u) => `<option value="${u.id}" ${t.leader_id === u.id ? "selected" : ""}>${esc(u.name)}</option>`).join("")}</select></div>` : ""}</div>`).join("") || `<p class="small muted">अभी कोई team नहीं।</p>`}
      ${S.teams?.can_manage ? `<form id="addteam" class="row"><div class="field"><label>नई team का नाम</label><input name="name" required maxlength="60" placeholder="जैसे: Editing team"></div><div class="field"><label>Leader</label><select name="leader"><option value="">—</option>${(S.users || []).map((u) => `<option value="${u.id}">${esc(u.name)}</option>`).join("")}</select></div><button class="btn primary">Team बनाएँ</button></form>` : ""}</div>
    <div class="section"><h2>नया user</h2><form id="adduser" class="row">
      <div class="field"><label>नाम</label><input name="name" required></div><div class="field"><label>Email</label><input name="email" type="email" required></div>
      <div class="field"><label>Password (कम से कम 8 अक्षर)</label><input name="password" type="password" minlength="8" required></div>
      <div class="field"><label>Role</label><select name="role"><option>editor</option><option>viewer</option><option>admin</option></select></div>
      <button class="btn primary">User जोड़ें</button></form>
      ${S.planInfo?.saas || (S.invites || []).length ? `<h3 class="small" style="margin-top:1rem">Invite link (user खुद signup करे)</h3><form id="mkinv" class="row"><div class="field"><label>Role</label><select name="role"><option>editor</option><option>viewer</option><option>admin</option></select></div><div class="field"><label>सिर्फ़ इस email के लिए (खाली = कोई भी)</label><input name="email" type="email"></div><button class="btn small">Link बनाएँ</button></form>
      <ul class="hlist">${(S.invites || []).map((i) => `<li><code class="small">${esc(i.url || i.code)}</code> <span class="small muted">${esc(i.role)} · ${i.uses_left} बाक़ी</span></li>`).join("") || `<li class="small muted">अभी कोई invite नहीं</li>`}</ul>` : ""}</div>
    <div class="section"><h2>अपना password</h2><form id="pw" class="row"><div class="field"><label>मौजूदा password</label><input name="current" type="password" required></div><div class="field"><label>नया password</label><input name="new" type="password" minlength="8" required></div><button class="btn">Password बदलें</button></form></div>`;
}
function bindUsers() {
  const at = $("#addteam"); if (at) at.onsubmit = async (e) => { e.preventDefault(); try { await api("POST", "/teams", { name: at.name.value, leader_id: at.leader.value || null, members: [] }); toast("Team बन गई — अब नीचे लोगों पर tick लगाएँ"); load().then(render); } catch (err) { toast(err.message); } };
  document.querySelectorAll("[data-team]").forEach((box) => { const id = box.dataset.team; const save = (d) => api("PATCH", `/teams/${id}`, d).then(() => toast("Team बदल दी")).catch((e) => { toast(e.message); load().then(render); });
    box.querySelectorAll(".team-mem").forEach((cb) => (cb.onchange = () => save({ members: [...box.querySelectorAll(".team-mem:checked")].map((x) => x.value) })));
    const ld = box.querySelector(".team-leader"); if (ld) ld.onchange = () => save({ leader_id: ld.value || null });
    const dl = box.querySelector(".team-del"); if (dl) dl.onclick = async () => { if (dl.dataset.sure !== "1") { dl.dataset.sure = "1"; dl.textContent = "पक्का? (items साझा हो जाएँगे)"; return; } await api("DELETE", `/teams/${id}`).catch((e) => toast(e.message)); load().then(render); }; });
  document.querySelectorAll(".role").forEach((s) => (s.onchange = () => api("PATCH", `/users/${s.dataset.id}`, { role: s.value }).then(() => toast("Role बदल दिया")).catch((e) => toast(e.message))));
  document.querySelectorAll(".tf-reset").forEach((b) => (b.onclick = () => { if (!confirm("इस user का 2-step verification बंद करें? उसे दोबारा setup करना होगा।")) return; api("POST", `/users/${b.dataset.id}/2fa-reset`).then(() => { toast("2FA बंद कर दिया"); return load().then(render); }).catch((e) => toast(e.message)); }));
  document.querySelectorAll(".toggle").forEach((b) => (b.onclick = () => api("PATCH", `/users/${b.dataset.id}`, { active: b.dataset.active !== "true" }).then(() => load().then(render))));
  const mk = $("#mkinv"); if (mk) mk.onsubmit = async (e) => { e.preventDefault(); const f = e.target; try { const r = await api("POST", "/invites", { role: f.role.value, email: f.email.value }); try { await navigator.clipboard.writeText(r.url); toast("Invite link copy हो गया"); } catch { toast("Invite link बना"); } await load(); render(); } catch (err) { toast(err.message); } };
  $("#adduser").onsubmit = async (e) => { e.preventDefault(); const f = e.target; try { await api("POST", "/users", { name: f.name.value, email: f.email.value, password: f.password.value, role: f.role.value }); toast("User जोड़ दिया"); load().then(render); } catch (err) { toast(err.message); } };
  $("#pw").onsubmit = async (e) => { e.preventDefault(); const f = e.target; try { await api("POST", "/auth/password", { current: f.current.value, new: f.new.value }); toast("Password बदल दिया"); f.reset(); } catch (err) { toast(err.message); } };
}
function statusView() {
  const st = S.status || { workers: [], jobs: {}, disk: {} };
  const online = (w) => Date.now() - new Date(w.last_seen_at).getTime() < 90000;
  return `<h1>Status</h1>
    <div class="section"><h2>Workers</h2>${st.workers.length ? `<div class="tablewrap"><table><tr><th>नाम</th><th>काम</th><th>हालत</th><th>जानकारी</th></tr>${st.workers.map((w) => `<tr><td>${esc(w.name)}${w.info?.lane && w.info.lane !== "all" ? ` <span class="tag">${w.info.lane === "quick" ? "quick lane" : "heavy lane"}</span>` : ""}</td><td class="small">${w.kinds.join(", ")}</td><td><span class="status ${online(w) ? "approved" : "failed"}">${online(w) ? "online" : "offline · " + new Date(w.last_seen_at).toLocaleTimeString("hi-IN")}</span></td><td class="small muted">${esc(Object.entries(w.info || {}).map(([k, v]) => `${k}: ${v}`).join(" · "))}</td></tr>`).join("")}</table></div>` : `<p class="muted">अभी कोई worker नहीं जुड़ा है। Docker वाला worker और Windows PC का GPU worker चालू करें।</p>`}
      ${!st.workers.some((w) => w.kinds.includes("transcribe") && online(w)) ? `<div class="note">Transcript बनाने वाला worker online नहीं है — नए वीडियो “Transcript बन रहा है” पर रुके रहेंगे। Windows PC पर GPU worker चलाएँ।</div>` : ""}</div>
    <div class="section"><h2>Queue</h2><p>${Object.entries(st.jobs).map(([k, v]) => `${k}: <b>${v}</b>`).join(" · ") || "खाली"}</p></div>
    <div class="section"><h2>Archive</h2><p class="small muted">${st.archive?.backend ? `Backend: <b>${esc(st.archive.backend)}</b>${st.archive.remote ? ` · ${esc(st.archive.remote)}` : ""} · मंज़ूरी के ${st.archive.after_days} दिन बाद raw files अपने-आप archive` : ".env में ARCHIVE_RCLONE_REMOTE (Google Drive) या ARCHIVE_ROOT सेट करें — docs/google-drive.md"}</p></div>
    <div class="section"><h2>Disk</h2>${Object.entries(st.disk).map(([k, d]) => `<p>${k === "raw" ? `D: drive (originals) · ${d.active ? "✓ चालू" : "✗ बंद — share mount नहीं, files VM disk पर जा रही हैं"}` : k === "media" ? "VM disk (proxy, renders)" : k}: ${gb(d.used)} / ${gb(d.total)} <span class="muted">(${gb(d.free)} खाली)</span></p><div class="progress"><i style="width:${(d.used / d.total * 100).toFixed(0)}%"></i></div>`).join("")}</div>
    <div class="section"><h2>हाल की गतिविधि</h2><div class="tablewrap"><table>${(S.activity || []).slice(0, 40).map((a) => `<tr><td class="small muted">${new Date(a.created_at).toLocaleString("hi-IN")}</td><td class="small">${esc(a.user_name || "system")}</td><td class="small">${esc(a.action)} ${esc(a.detail?.title || a.detail?.email || a.detail?.file || (a.detail?.presets || []).join(",") || "")}</td></tr>`).join("")}</table></div></div>`;
}

// ---------- settings / connections ----------
const PLAT = { youtube: "YouTube", instagram: "Instagram", facebook: "Facebook", tiktok: "TikTok" };
function settingsView() {
  const c = S.conns || { connections: [], setup: {} }; const st = c.setup || {}; const admin = S.user.role === "admin";
  const chn = S.channels.find((c) => c.id === S.channel);
  return `<div class="pghead"><div><h1>Channels & Brand</h1><p class="muted small">Channels, brand kit और YouTube, Instagram, Facebook, TikTok connections</p></div></div>
    <div class="section" style="margin-top:0;border:0;padding-top:0"><div class="row between"><h2>आपके channels <em class="cnt">${S.channels.length}</em></h2>${admin ? `<button class="btn small" id="ch-add">+ नया channel</button>` : ""}</div>
      <div class="chgrid">${S.channels.map((c) => `<div class="chcard ${c.id === S.channel ? "on" : ""}" data-ch="${c.id}" style="--c:${esc(c.color || "#F2B33D")}"><b>${esc(c.name)}</b><span class="small muted">${[c.handle, c.niche || "niche तय नहीं", `${c.projects} projects`, (c.platforms || []).join(", ") || "कोई account नहीं जुड़ा"].filter(Boolean).map(esc).join(" · ")}</span></div>`).join("")}</div>
      ${chn && admin ? `<form id="ch-edit" class="row" style="align-items:flex-end;margin-top:.75rem"><input type="hidden" name="id" value="${chn.id}">
        <div class="field"><label>नाम</label><input name="name" value="${esc(chn.name)}" required></div><div class="field"><label>Handle</label><input name="handle" value="${esc(chn.handle || "")}" placeholder="@theprashantmahto"></div>
        <div class="field" style="flex:1;min-width:220px"><label>Niche — ideas, trends और titles इसी से बनते हैं</label><input name="niche" value="${esc(chn.niche || "")}" placeholder="Hindi motivation, success stories, self-improvement"></div>
        <div class="field"><label>भाषा</label><select name="language"><option value="hi" ${chn.language === "hi" ? "selected" : ""}>हिंदी</option><option value="en" ${chn.language === "en" ? "selected" : ""}>English</option><option value="auto" ${chn.language === "auto" ? "selected" : ""}>अपने-आप</option></select></div>
        <div class="field"><label>रंग</label><input type="color" name="color" value="${esc(chn.color || "#F2B33D")}"></div>
        <div class="field" style="flex:1;min-width:200px"><label>Trend keywords (comma से अलग करें)</label><input name="keywords" value="${esc((chn.keywords || []).join(", "))}" placeholder="motivation, success, hindi story"></div>
        <button class="btn primary">Channel सेव करें</button>${S.channels.length > 1 ? `<button type="button" class="btn quiet danger" id="ch-del">हटाएँ</button>` : ""}</form>` : ""}</div>
    <p class="muted">नीचे की settings (connections, brand kit) <b>${esc(chn?.name || "")}</b> channel की हैं। हर upload से पहले आपकी मंज़ूरी ज़रूरी है — connection सिर्फ़ रास्ता खोलता है।</p>
    ${st.dry_run ? `<div class="note">Test mode: PUBLISH_DRY_RUN चालू है, इसलिए कुछ भी असल में publish नहीं होगा।</div>` : ""}
    ${!st.public_url ? `<div class="note err"><b>PUBLIC_URL</b> (site का पता) नहीं डाला है — जैसे https://studio.yourdomain.com। <a href="#/api">API & Keys → “Site का पता” में अभी जोड़ें</a> (या .env में)। बिना इसके Google/Meta login वापस नहीं आ सकता और Instagram/Facebook वीडियो नहीं ले पाएँगे।</div>` : ""}
    <div class="section"><div class="row between"><h2>जुड़े हुए accounts</h2>${admin ? `<span class="row"><button class="btn" id="c-yt" ${st.youtube ? "" : "disabled"} title="${st.youtube ? "" : "API & Keys page में YT_CLIENT_ID / YT_CLIENT_SECRET डालें"}">+ YouTube</button><button class="btn" id="c-meta" ${st.meta ? "" : "disabled"} title="${st.meta ? "" : "API & Keys page में META_APP_ID / META_APP_SECRET डालें"}">+ Instagram / Facebook</button><button class="btn" id="c-tt" ${st.tiktok ? "" : "disabled"} title="${st.tiktok ? "" : "API & Keys page में TIKTOK_CLIENT_KEY / TIKTOK_CLIENT_SECRET डालें"}">+ TikTok</button></span>` : ""}</div>
      ${c.connections.length ? `<div class="tablewrap"><table><tr><th>Platform</th><th>नाम</th><th>Channel</th><th>कब जुड़ा</th><th></th></tr>${c.connections.map((x) => `<tr><td>${PLAT[x.platform] || x.platform}</td><td>${esc(x.name)}${x.meta?.subscribers ? ` <span class="muted small">· ${x.meta.subscribers} subs</span>` : ""}${x.meta?.page ? ` <span class="muted small">· page: ${esc(x.meta.page)}</span>` : ""}</td><td>${admin ? `<select class="c-move small" data-id="${x.id}">${S.channels.map((ch) => `<option value="${ch.id}" ${x.channel_id === ch.id ? "selected" : ""}>${esc(ch.name)}</option>`).join("")}</select>` : esc(S.channels.find((ch) => ch.id === x.channel_id)?.name || "")}</td><td class="small muted">${new Date(x.created_at).toLocaleDateString("hi-IN")}</td><td>${admin ? `<button class="btn quiet small danger c-del" data-id="${x.id}">हटाएँ</button>` : ""}</td></tr>`).join("")}</table></div>` : `<p class="muted">अभी कोई account नहीं जुड़ा। ऊपर के button से YouTube, Instagram / Facebook या TikTok जोड़ें।</p>`}</div>
    ${S.user.role === "admin" ? `<p class="small muted">Storage और disk की सफ़ाई <a href="#/account">Settings</a> में है।</p>` : ""}
    <div class="section"><h2>Brand kit</h2><p class="muted small">हर नए project और autopilot में यही default लगेगा।</p>
      <form id="brand" class="row" style="align-items:flex-end">
        <div class="field"><label>Channel का नाम</label><input name="name" value="${esc(S.brand?.name || "")}" placeholder="@theprashantmahto"></div>
        <div class="field"><label>Logo (Library से)</label><select name="logo_id"><option value="">नहीं</option>${(S.lib || []).filter((x) => x.kind === "logo").map((x) => `<option value="${x.id}" ${S.brand?.logo_id === x.id ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select></div>
        <div class="field"><label>Caption style</label><select name="caption_style"><option value="">Default</option>${(S.presets?.caption_styles || []).map((c) => `<option value="${c.id}" ${S.brand?.caption_style === c.id ? "selected" : ""}>${esc(c.label)}</option>`).join("")}</select></div>
        <div class="field"><label>Font</label><select name="font"><option value="">style जैसा</option>${(S.presets?.fonts || []).map((f) => `<option ${S.brand?.font === f ? "selected" : ""}>${f}</option>`).join("")}</select></div>
        <div class="field"><label>अक्षर का रंग</label><input type="color" name="primary" value="${S.brand?.primary || "#ffffff"}"></div>
        <div class="field"><label>Highlight रंग</label><input type="color" name="highlight" value="${S.brand?.highlight || "#ffd400"}"></div>
        <div class="field"><label>Color grade</label><select name="grade_preset"><option value="">नहीं</option>${Object.entries(S.presets?.catalog?.grade_presets || {}).map(([k, v]) => `<option value="${k}" ${S.brand?.grade_preset === k ? "selected" : ""}>${esc(v.label)}</option>`).join("")}</select></div>
        <div class="field"><label>Logo किस कोने में</label><select name="watermark_pos">${[["tr", "ऊपर दाएँ"], ["tl", "ऊपर बाएँ"], ["br", "नीचे दाएँ"], ["bl", "नीचे बाएँ"]].map(([v, l]) => `<option value="${v}" ${(S.brand?.watermark_pos || "tr") === v ? "selected" : ""}>${l}</option>`).join("")}</select></div>
        <div class="field" style="flex:1;min-width:220px"><label>CTA line (description में जुड़ेगी)</label><input name="cta" value="${esc(S.brand?.cta || "")}" placeholder="ऐसी कहानियों के लिए follow करें"></div>
        <div class="field" style="flex:1;min-width:220px"><label>Hashtags</label><input name="hashtags" value="${esc(S.brand?.hashtags || "")}" placeholder="#motivation #hindi"></div>
        <div class="field" style="flex:1;min-width:220px"><label>शब्दावली (नाम/खास शब्द — transcript इन्हें सही लिखेगा)</label><input name="vocab_words" value="${esc(S.brand?.vocab_words || "")}" placeholder="Prashant Mahto, UPSC, सफलता, मोटिवेशन"></div>
        <div class="field"><label>आवाज़ सुधार</label><select name="voice_preset">${[["studio", "Studio"], ["soft", "Soft / warm"], ["podcast", "Podcast"], ["bright", "Clear / bright"], ["phone", "Phone mic fix"], ["clean", "हल्का"], ["off", "बंद"]].map(([k, l]) => `<option value="${k}" ${(S.brand?.voice_preset || "studio") === k ? "selected" : ""}>${l}</option>`).join("")}</select></div>
        ${S.user.role === "admin" ? `<button class="btn primary">Brand kit सेव करें</button>` : ""}</form></div>
    <div class="section"><div class="row between"><h2>WhatsApp (Vivid Relay)</h2>${S.user.role === "admin" ? `<button class="btn" id="wa-test" ${S.notify?.enabled ? "" : "disabled"}>Test message भेजें</button>` : ""}</div>
      <p class="small muted">${S.notify?.enabled ? `Alerts भेजना: चालू (नंबर …${esc(S.notify.to || "")})` : "Alerts भेजना: बंद — .env में NOTIFY_URL, NOTIFY_TOKEN और NOTIFY_TO डालें"}<br>${S.notify?.inbound ? "WhatsApp से commands: चालू" : "WhatsApp से commands: बंद — .env में NOTIFY_INBOUND_SECRET डालें"}</p></div>
    ${autopilotSection()}
    <div id="sched-wrap">${scheduleSection()}</div>
    <div class="section"><h2>एक बार का setup</h2>
      <p class="small">नीचे के steps में जो client ID / secret / app ID मिलें, उन्हें <a href="#/api"><b>API & Keys</b></a> page में चिपकाएँ — <code>.env</code> खोलने या server restart की ज़रूरत नहीं।</p>
      <details><summary><b>YouTube</b> (free, 10 मिनट)</summary><ol class="small muted"><li>console.cloud.google.com → नया project → "YouTube Data API v3" enable करें</li><li>OAuth consent screen → External → अपना Gmail test user में जोड़ें</li><li>Credentials → OAuth client ID → Web application → Authorized redirect URI: <code>${esc(st.public_url || "https://<PUBLIC_URL>")}/api/connect/youtube/callback</code></li><li>client id/secret को .env में <code>YT_CLIENT_ID</code> / <code>YT_CLIENT_SECRET</code> में डालें, <code>docker compose up -d</code>, फिर यहाँ "+ YouTube"</li></ol><p class="small muted">quota: ~6 upload/दिन (10,000 units, upload 1,600)।</p></details>
      <details><summary><b>Instagram / Facebook</b> (free, Business account चाहिए)</summary><ol class="small muted"><li>Instagram को Professional (Creator/Business) बनाएँ और एक Facebook Page से link करें</li><li>developers.facebook.com → Create App (Business) → products: Facebook Login for Business + Instagram Graph API</li><li>Facebook Login → Settings → Valid OAuth Redirect URIs: <code>${esc(st.public_url || "https://<PUBLIC_URL>")}/api/connect/meta/callback</code></li><li>App ID/Secret को .env में <code>META_APP_ID</code> / <code>META_APP_SECRET</code>; फिर "+ Instagram / Facebook"</li><li>Cloudflare Access में <code>/pub/*</code> path को bypass करें (Meta वहीं से वीडियो उठाता है)</li></ol><p class="small muted">limit: Instagram 100 post/24h, Facebook Reels ~30/24h।</p></details>
      <details><summary><b>TikTok</b> (free, Content Posting API)</summary><ol class="small muted"><li>developers.tiktok.com → Create App → "Content Posting API" और "Login Kit" products add करें</li><li>Redirect URI: <code>${esc(st.public_url || "https://<PUBLIC_URL>")}/api/connect/tiktok/callback</code></li><li>Client Key/Secret को .env में <code>TIKTOK_CLIENT_KEY</code> / <code>TIKTOK_CLIENT_SECRET</code> में डालें</li><li><code>docker compose up -d</code>, फिर यहाँ "+ TikTok"</li></ol><p class="small muted">limit: 20 post/दिन per user। Video: 3s–10min, H.264, max 4GB।</p></details></div>`;
}
// ---------- autopilot switches + posting schedule (per channel) ----------
function autopilotSection() {
  const ap = S.presets?.autopilot; if (!ap) return "";
  const cur = { ...ap.defaults, ...(S.brand?.autopilot || {}) }; const admin = S.user.role === "admin";
  return `<div class="section"><h2>Autopilot क्या-क्या करे</h2><p class="muted small">Autopilot वाला हर नया वीडियो इन्हीं से edit होगा। Publish फिर भी आपकी मंज़ूरी से ही होगा।</p>
    <form id="ap-form" class="apgrid">${Object.entries(ap.labels).filter(([k]) => k !== "shorts").map(([k, l]) => `<label class="chk"><input type="checkbox" name="${k}" ${cur[k] ? "checked" : ""} ${admin ? "" : "disabled"}> ${esc(l)}</label>`).join("")}
      <label class="field" style="margin:0"><span class="small">${esc(ap.labels.shorts || "Shorts")}</span><select name="shorts" ${admin ? "" : "disabled"}>${[0, 1, 2, 3, 4, 5, 6, 8].map((n) => `<option ${+cur.shorts === n ? "selected" : ""}>${n}</option>`).join("")}</select></label>
      ${admin ? `<div><button class="btn primary">Autopilot सेव करें</button></div>` : ""}</form></div>`;
}
const LANES = [["youtube_long", "YouTube — लंबा वीडियो"], ["youtube_short", "YouTube Shorts"], ["instagram", "Instagram Reels"], ["facebook", "Facebook Reels"], ["tiktok", "TikTok"]];
const DAYH = { mon: "सो", tue: "मं", wed: "बु", thu: "गु", fri: "शु", sat: "श", sun: "र" };
function scheduleSection() {
  const d = S.sched; if (!d) return "";
  const sc = S.schedEdit || (S.schedEdit = JSON.parse(JSON.stringify(d.schedule))); const admin = S.user.role === "admin"; const dis = admin ? "" : "disabled";
  return `<div class="section"><div class="row between"><h2>Posting schedule</h2><label class="chk"><input type="checkbox" id="sc-auto" ${sc.auto ? "checked" : ""} ${dis}> तैयार वीडियो को अगले खाली slot में अपने-आप रखें</label></div>
    <p class="muted small">हर platform के लिए हफ़्ते के समय (${esc(sc.timezone || "Asia/Kolkata")})। मंज़ूरी देने पर वीडियो इन्हीं समय पर जाएगा — YouTube/Facebook खुद schedule करते हैं, Instagram हमारी queue से उसी समय।${d.suggested?.length ? ` <b>आपके पुराने videos के हिसाब से अच्छा समय: ${d.suggested.map((x) => x.time).join(", ")}</b>` : ""}</p>
    <div class="schgrid">${LANES.map(([k, l]) => `<div class="schlane"><div class="row between"><b>${l}</b><span class="small muted">रोज़ अधिकतम <input type="number" min="0" max="10" data-scmax="${k}" value="${sc.max_per_day?.[k] ?? 1}" style="width:3.2rem" ${dis}></span></div>
      ${(sc.slots?.[k] || []).map((sl, i) => `<div class="schslot"><input type="time" data-sctime="${k}:${i}" value="${esc(sl.time)}" ${dis}><span class="days">${(d.days || Object.keys(DAYH)).map((dy) => `<button type="button" class="dchip ${(sl.days || []).includes(dy) ? "on" : ""}" data-scday="${k}:${i}:${dy}" ${dis}>${DAYH[dy] || dy}</button>`).join("")}</span><button type="button" class="ibtn" data-scdel="${k}:${i}" title="हटाएँ" ${dis}>✕</button></div>`).join("") || `<p class="small muted">कोई समय तय नहीं — इस platform पर अपने-आप schedule नहीं होगा।</p>`}
      ${admin ? `<button type="button" class="btn quiet small" data-scadd="${k}">+ समय जोड़ें</button>` : ""}</div>`).join("")}</div>
    <div class="row" style="flex-wrap:wrap;gap:.75rem;margin-top:.5rem"><label class="small">दो Shorts के बीच <input type="number" id="sc-sgap" min="1" max="48" value="${sc.short_gap_hours}" style="width:3.5rem" ${dis}> घंटे</label>
      <label class="small">YouTube Short → Insta/FB <input type="number" id="sc-cgap" min="0" max="24" value="${sc.cross_gap_hours}" style="width:3.5rem" ${dis}> घंटे बाद</label>
      ${admin ? `<button class="btn primary" id="sc-save">Schedule सेव करें</button>${d.suggested?.length ? `<button class="btn quiet" id="sc-sugg">सुझाया समय लगाएँ</button>` : ""}<button class="btn quiet" id="sc-reset">Default पर लौटें</button>` : ""}</div></div>`;
}
function bindSchedule() {
  const sc = S.schedEdit; if (!sc) return;
  const redraw = () => { const el = $("#sched-wrap"); if (el) { el.innerHTML = scheduleSection(); bindSchedule(); } };
  $$("[data-sctime]").forEach((el) => (el.onchange = () => { const [k, i] = el.dataset.sctime.split(":"); sc.slots[k][+i].time = el.value; }));
  $$("[data-scday]").forEach((b) => (b.onclick = () => { const [k, i, dy] = b.dataset.scday.split(":"); const sl = sc.slots[k][+i]; sl.days = sl.days.includes(dy) ? sl.days.filter((x) => x !== dy) : [...sl.days, dy]; redraw(); }));
  $$("[data-scdel]").forEach((b) => (b.onclick = () => { const [k, i] = b.dataset.scdel.split(":"); sc.slots[k].splice(+i, 1); redraw(); }));
  $$("[data-scadd]").forEach((b) => (b.onclick = () => { const k = b.dataset.scadd; (sc.slots[k] = sc.slots[k] || []).push({ days: ["mon", "tue", "wed", "thu", "fri", "sat", "sun"], time: "19:00" }); redraw(); }));
  $$("[data-scmax]").forEach((el) => (el.onchange = () => { sc.max_per_day = { ...(sc.max_per_day || {}), [el.dataset.scmax]: +el.value }; }));
  const g = (id, f) => { const el = $(id); if (el) el.onchange = () => f(el); };
  g("#sc-auto", (el) => (sc.auto = el.checked)); g("#sc-sgap", (el) => (sc.short_gap_hours = +el.value)); g("#sc-cgap", (el) => (sc.cross_gap_hours = +el.value));
  const sv = $("#sc-save"); if (sv) sv.onclick = async () => { try { const r = await api("PUT", "/schedule", { channel_id: S.channel, schedule: sc }); S.sched.schedule = r.schedule; S.schedEdit = JSON.parse(JSON.stringify(r.schedule)); toast("Schedule सेव हो गया"); redraw(); } catch (e) { toast(e.message); } };
  const sg = $("#sc-sugg"); if (sg) sg.onclick = () => { S.sched.suggested.forEach((x, n) => { const lane = n === 0 ? "youtube_long" : "youtube_short"; sc.slots[lane] = [{ days: ["mon", "tue", "wed", "thu", "fri", "sat", "sun"], time: x.time }, ...(sc.slots[lane] || []).slice(1)]; }); redraw(); toast("सुझाया समय लग गया — अब “Schedule सेव करें” दबाएँ"); };
  const rs = $("#sc-reset"); if (rs) rs.onclick = () => { S.schedEdit = JSON.parse(JSON.stringify(S.sched.defaults)); redraw(); };
}
function bindSettings() {
  bindSchedule();
  const wt = $("#wa-test"); if (wt) wt.onclick = async () => { wt.disabled = true; wt.textContent = "भेज रहे हैं…"; try { await api("POST", "/notify/test"); toast("Test message भेज दिया — WhatsApp देखें"); } catch (e) { toast(e.message, 7000); } wt.disabled = false; wt.textContent = "Test message भेजें"; };
  const apf = $("#ap-form"); if (apf) apf.onsubmit = async (e) => { e.preventDefault(); const ap = {}; for (const el of apf.elements) if (el.name) ap[el.name] = el.type === "checkbox" ? el.checked : +el.value;
    try { await api("PUT", `/brand?channel=${S.channel}`, { autopilot: ap }); S.brand = { ...(S.brand || {}), autopilot: ap }; toast("Autopilot settings सेव हो गईं"); } catch (err) { toast(err.message); } };
  const stl = $("#st-load"); if (stl) stl.onclick = () => loadStorage();
  const bf = $("#brand"); if (bf) bf.onsubmit = async (e) => { e.preventDefault(); const f = e.target; const body = {}; for (const el of f.elements) if (el.name) body[el.name] = el.type === "color" ? (el.value === "#ffffff" && el.name === "primary" ? "" : el.value) : el.value; try { await api("PUT", `/brand?channel=${S.channel}`, body); toast("Brand kit सेव हो गया"); } catch (err) { toast(err.message); } };
  const start = async (pl) => { try { const r = await api("POST", `/connect/${pl}/start?channel=${S.channel}`); location.href = r.url; } catch (e) { toast(e.message); } };
  document.querySelectorAll(".c-move").forEach((sel) => (sel.onchange = async () => { await api("PATCH", `/connections/${sel.dataset.id}`, { channel_id: sel.value }); toast("Channel बदल दिया"); load().then(render); }));
  const add = $("#ch-add"); if (add) add.onclick = async () => { const name = prompt("नए channel का नाम"); if (!name) return; const niche = prompt("niche (जैसे: Hindi motivation, success stories)") || ""; const r = await api("POST", "/channels", { name, niche }); S.channel = r.id; localStorage.setItem("vividora_channel", r.id); load().then(render); };
  const ce = $("#ch-edit"); if (ce) ce.onsubmit = async (e) => { e.preventDefault(); const f = e.target; await api("PATCH", `/channels/${f.id.value}`, { name: f.name.value, handle: f.handle.value, niche: f.niche.value, language: f.language.value, color: f.color.value, keywords: f.keywords.value.split(",").map((x) => x.trim()).filter(Boolean) }); toast("Channel सेव हो गया"); load().then(render); };
  const cd = $("#ch-del"); if (cd) cd.onclick = async () => { if (!confirm("यह channel हटाएँ? इसके projects पहले channel में चले जाएँगे।")) return; await api("DELETE", `/channels/${S.channel}`); S.channel = ""; load().then(render); };
  document.querySelectorAll("[data-ch]").forEach((el) => (el.onclick = () => { S.channel = el.dataset.ch; localStorage.setItem("vividora_channel", S.channel); load().then(render); }));
  const yt = $("#c-yt"); if (yt) yt.onclick = () => start("youtube");
  const mt = $("#c-meta"); if (mt) mt.onclick = () => start("meta");
  const tt = $("#c-tt"); if (tt) tt.onclick = () => start("tiktok");
  document.querySelectorAll(".c-del").forEach((b) => (b.onclick = async () => { if (confirm("यह connection हटाएँ?")) { await api("DELETE", `/connections/${b.dataset.id}`); load().then(render); } }));
}

// ---------- plan: trends + ideas + scripts ----------
const ISTAT = { new: "नया", approved: "बनाना है", recorded: "Record हो गया", done: "पूरा" };
const FMT = { short: "Short / Reel", long: "लंबा वीडियो", montage: "Montage" };
function planView() {
  const t = S.trends || { trends: [], setup: {} }; const ideas = S.ideas || []; const st = t.setup || {}; const canEdit = S.user.role !== "viewer";
  const src = { google_trends: "Google Trends", yt_popular: "YouTube Top", yt_channel: "Channels" };
  const bySrc = {}; for (const r of t.trends) (bySrc[r.source] = bySrc[r.source] || []).push(r);
  const open = S.ideaOpen && ideas.find((i) => i.id === S.ideaOpen);
  return `<div class="pghead"><h1>Plan</h1><span class="small muted" title="${st.llm ? "" : "AI के लिए API & Keys page में GEMINI_API_KEY या ANTHROPIC_API_KEY डालें"}">${st.llm ? "AI चालू" : "AI बंद — ideas और script template से बनेंगे"}${S.notify?.enabled ? " · WhatsApp चालू" : ""}</span></div>
    <p class="muted">Trend देखें, idea चुनें, script लिखें और record करें — बाकी काम Vividora कर देगा।</p>
    <div class="plan">
      <div class="section" style="margin-top:0;border:0;padding-top:0"><div class="row between"><h2>Trend radar</h2>${canEdit ? `<button class="btn small" id="tr-refresh">ताज़ा करें</button>` : ""}</div>
        <p class="small muted">${t.fetched_at ? `आख़िरी बार: ${new Date(t.fetched_at).toLocaleString("hi-IN")}` : "अभी trends नहीं लाए गए"}${!st.yt_api_key ? " · YouTube Top के लिए <a href='#/api'>API & Keys</a> में YT_API_KEY डालें" : ""}${!(st.watch_channels || []).length ? " · WATCH_CHANNELS=UC… से पसंदीदा channels देखें" : ""}</p>
        ${Object.keys(bySrc).length ? Object.entries(bySrc).map(([k, rows]) => `<h3 class="small muted" style="margin:.75rem 0 .3rem">${src[k] || k}</h3><ul class="trlist">${rows.slice(0, 15).map((r) => `<li>${r.url ? `<a href="${r.url}" target="_blank" rel="noopener">${esc(r.title)}</a>` : esc(r.title)}<span class="muted small">${r.meta?.traffic ? r.meta.traffic + "+" : r.meta?.views_per_day ? r.meta.views_per_day.toLocaleString("en-IN") + "/day" : r.meta?.views ? r.meta.views.toLocaleString("en-IN") : ""}${r.meta?.channel ? " · " + esc(r.meta.channel) : ""}</span></li>`).join("")}</ul>`).join("") : `<p class="muted small">“ताज़ा करें” दबाएँ — Google Trends बिना किसी key के आ जाते हैं।</p>`}</div>
      <div class="section" style="margin-top:0;border:0;padding-top:0"><div class="row between"><h2>Ideas</h2></div>
        ${canEdit ? `<form id="idea-gen" class="row" style="margin-bottom:.75rem"><input name="topic" placeholder="विषय (खाली छोड़ें तो trends से)" style="flex:1;min-width:160px"><select name="format">${Object.entries(FMT).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select><select name="count">${[4, 6, 8, 12].map((n) => `<option ${n === 6 ? "selected" : ""}>${n}</option>`).join("")}</select><button class="btn primary small">✨ Ideas बनाएँ</button></form>
        <form id="idea-add" class="row" style="margin-bottom:.75rem"><input name="title" placeholder="अपना idea लिखें…" style="flex:1;min-width:160px" required><button class="btn small">+ Idea जोड़ें</button></form>` : ""}
        ${["new", "approved", "recorded", "done"].map((stt) => { const list = ideas.filter((i) => i.status === stt); return list.length ? `<h3 class="small muted" style="margin:.75rem 0 .3rem">${ISTAT[stt]} · ${list.length}</h3><ul class="ideas">${list.map((i) => `<li class="${open && open.id === i.id ? "sel" : ""}" data-idea="${i.id}"><b>${esc(i.title)}</b><span class="small muted">${FMT[i.format] || i.format}${i.script ? " · script ✓" : ""}${i.source ? " · " + esc(i.source.slice(0, 40)) : ""}</span></li>`).join("")}</ul>` : ""; }).join("") || `<p class="muted small">अभी कोई idea नहीं — ऊपर से बनाएँ या अपना लिखें।</p>`}</div>
    </div>
    <div class="section"><div class="row between"><h2>Swipe file — references</h2></div><p class="small muted">जो trend audio, video या effect आपको बनाना है, उसका link और note यहाँ रखें। Project के अंदर Refs tab से भी जोड़ सकते हैं।</p>
      ${canEdit ? `<form id="ref-form" class="row" style="margin-bottom:.75rem"><select name="kind"><option value="audio">Audio</option><option value="video">Video</option><option value="effect">Effect</option><option value="caption">Caption</option><option value="hook">Hook</option><option value="other">अन्य</option></select><input name="url" placeholder="https://…" style="flex:1;min-width:160px"><input name="note" placeholder="Note: क्या बनाना है" style="flex:2;min-width:200px"><button class="btn small">+ Reference जोड़ें</button></form>` : ""}
      ${(S.refs || []).length ? `<ul class="trlist">${S.refs.map((r) => `<li><span>${{ audio: "🎵", video: "🎬", effect: "✨", caption: "💬", hook: "🪝" }[r.kind] || "📌"} ${r.url ? `<a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.url.replace(/^https?:\/\//, "").slice(0, 60))}</a>` : ""} ${r.note ? `<span class="muted">— ${esc(r.note)}</span>` : ""}${r.project_id ? ` <a class="small" href="#/projects/${r.project_id}">Project</a>` : ""}</span>${canEdit ? `<button class="btn quiet small ref-del" data-id="${r.id}" title="हटाएँ" aria-label="हटाएँ">✕</button>` : ""}</li>`).join("")}</ul>` : `<p class="muted small">अभी कोई reference नहीं।</p>`}</div>
    ${open ? ideaPanel(open, canEdit) : ""}`;
}
function ideaPanel(i, canEdit) {
  const m = i.meta || {};
  return `<div class="ed-modal idea-modal" id="idea-modal"><div class="modal idea-sheet" role="dialog" aria-modal="true" aria-label="Idea"><div class="row between idea-head"><h2 class="idea-title" ${canEdit ? 'contenteditable="true" spellcheck="false" id="idea-title" title="नाम बदलने के लिए click करें"' : ""}>${esc(i.title)}</h2><button class="ibtn" id="idea-close" title="बंद करें" aria-label="बंद करें">✕</button></div>
    <div class="row idea-meta"><select id="idea-status" ${canEdit ? "" : "disabled"}>${Object.entries(ISTAT).map(([k, v]) => `<option value="${k}" ${i.status === k ? "selected" : ""}>${v}</option>`).join("")}</select>
      <select id="idea-format" ${canEdit ? "" : "disabled"}>${Object.entries(FMT).map(([k, v]) => `<option value="${k}" ${i.format === k ? "selected" : ""}>${v}</option>`).join("")}</select>
      <input type="date" id="idea-due" value="${(i.due_at || "").slice(0, 10)}" title="कब तक बनाना है" ${canEdit ? "" : "disabled"}><span class="grow"></span>${canEdit ? `<button class="btn small quiet danger" id="idea-drop">Idea हटाएँ</button>` : ""}</div>
    <div class="field"><label for="idea-hook">Hook <span>— camera पर बोली जाने वाली पहली लाइन</span></label><textarea id="idea-hook" rows="2" ${canEdit ? "" : "disabled"}>${esc(i.hook || "")}</textarea></div>
    <div class="field"><label for="idea-angle">Angle <span>— कहानी किस नज़रिए से कहेंगे</span></label><input id="idea-angle" value="${esc(i.angle || "")}" ${canEdit ? "" : "disabled"}></div>
    <div class="field"><label for="idea-outline">Outline <span>— मुख्य बातें, क्रम से</span></label><textarea id="idea-outline" rows="4" ${canEdit ? "" : "disabled"}>${esc(i.outline || "")}</textarea></div>
    <div class="row between idea-scripthead"><label for="idea-scripttext">Script${m.script_source === "llm" ? ` <span class="pill ok">AI से लिखी</span>` : m.script_source ? ` <span class="pill warn" title="AI key नहीं थी, इसलिए यह खाका template से बना है">खाका (template)</span>` : ""}</label>${canEdit ? `<span class="row"><select id="script-secs" aria-label="Script की लंबाई"><option value="">लंबाई: अपने-आप</option><option value="30">30 सेकंड</option><option value="45">45 सेकंड</option><option value="60">1 मिनट</option><option value="180">3 मिनट</option><option value="480">8 मिनट</option></select><button class="btn small" id="idea-script">✨ Script लिखें</button></span>` : ""}</div>
    <textarea id="idea-scripttext" class="idea-script" rows="12" ${canEdit ? "" : "disabled"}>${esc(i.script || "")}</textarea>
    ${m.shotlist?.length ? `<p class="small muted" style="margin-top:.5rem"><b>Shots:</b> ${m.shotlist.map(esc).join(" · ")}</p>` : ""}${m.overlays?.length ? `<p class="small muted"><b>On-screen text:</b> ${m.overlays.map(esc).join(" · ")}</p>` : ""}${m.title_options?.length ? `<p class="small muted"><b>Title options:</b> ${m.title_options.map(esc).join(" / ")}</p>` : ""}
    <div class="row between idea-foot"><span class="small muted">Record करने के बाद यहीं से upload करें — वीडियो इस idea से जुड़ जाएगा।</span>${canEdit ? `<span class="row"><a class="btn small" href="#/new?idea=${i.id}">Recording upload करें</a><button class="btn primary small" id="idea-save">सेव करें</button></span>` : ""}</div></div></div>`;
}
function bindPlan() {
  const rf0 = $("#ref-form"); if (rf0) rf0.onsubmit = async (e) => { e.preventDefault(); const f = e.target; try { await api("POST", "/refs", { kind: f.kind.value, url: f.url.value.trim(), note: f.note.value.trim(), channel_id: S.channel }); load().then(render); } catch (err) { toast(err.message); } };
  document.querySelectorAll(".ref-del").forEach((b) => (b.onclick = async () => { await api("DELETE", `/refs/${b.dataset.id}`); load().then(render); }));
  const rf = $("#tr-refresh"); if (rf) rf.onclick = async () => { rf.disabled = true; rf.textContent = "ला रहे हैं…"; try { const r = await api("POST", "/trends/refresh"); toast(`${r.count} trends मिले`); } catch (e) { toast(e.message); } load().then(render); };
  const gen = $("#idea-gen"); if (gen) gen.onsubmit = async (e) => { e.preventDefault(); const f = e.target; const b = f.querySelector("button"); b.disabled = true; b.textContent = "Ideas बन रहे हैं…";
    try { await api("POST", "/ideas/generate", { topic: f.topic.value, format: f.format.value, count: +f.count.value, channel_id: S.channel }); toast("नए ideas जुड़ गए"); } catch (err) { toast(err.message); } load().then(render); };
  const add = $("#idea-add"); if (add) add.onsubmit = async (e) => { e.preventDefault(); const f = e.target; const r = await api("POST", "/ideas", { title: f.title.value, format: "short", channel_id: S.channel }); S.ideaOpen = r.id; load().then(render); };
  document.querySelectorAll("[data-idea]").forEach((li) => (li.onclick = () => { S.ideaOpen = li.dataset.idea; render(); }));
  const close = $("#idea-close"); if (close) close.onclick = () => { S.ideaOpen = null; render(); };
  const modal = $("#idea-modal"); if (modal) modal.onclick = (e) => { if (e.target === modal) { S.ideaOpen = null; render(); } };
  const id = S.ideaOpen; if (!id) return;
  const collect = () => ({ title: $("#idea-title")?.textContent.trim(), status: $("#idea-status").value, format: $("#idea-format").value, due_at: $("#idea-due").value || null, hook: $("#idea-hook").value, angle: $("#idea-angle").value, outline: $("#idea-outline").value, script: $("#idea-scripttext").value });
  const save = $("#idea-save"); if (save) save.onclick = async () => { await api("PATCH", `/ideas/${id}`, collect()); toast("Idea सेव हो गया"); load().then(render); };
  const drop = $("#idea-drop"); if (drop) drop.onclick = async () => { if (confirm("यह idea हटाएँ?")) { await api("PATCH", `/ideas/${id}`, { status: "dropped" }); S.ideaOpen = null; load().then(render); } };
  const sc = $("#idea-script"); if (sc) sc.onclick = async () => { sc.disabled = true; sc.textContent = "Script लिख रहे हैं…"; await api("PATCH", `/ideas/${id}`, collect()); try { const r = await api("POST", `/ideas/${id}/script`, { seconds: $("#script-secs").value || null }); toast(r.source === "llm" ? "Script तैयार है" : r.ai_error ? "AI से script नहीं बन पाई, इसलिए खाका (template) लगाया। वजह: " + r.ai_error : "AI key नहीं मिली, इसलिए script का खाका (template) बना है। पूरी AI script के लिए API & Keys page में GEMINI_API_KEY या ANTHROPIC_API_KEY जोड़ें।", r.source === "llm" ? 2600 : 9000); } catch (e) { toast(e.message); } load().then(render); };
  $("#idea-status").onchange = async () => { await api("PATCH", `/ideas/${id}`, { status: $("#idea-status").value }); load().then(render); };
}

// ---------- library ----------
const LIBCATS = [
  ["all", "सब", null], ["music", "Music", { kind: "music" }], ["sfx", "SFX", { kind: "sfx" }], ["popup", "Popups और CTA", { tag: "popup" }],
  ["emoji", "Emoji", { tag: "emoji" }], ["social", "Social icons", { tag: "social" }], ["shape", "Arrows और shapes", { tag: "shape" }],
  ["frame", "Frames", { kind: "frame" }], ["broll", "B-roll और backgrounds", { kind: "broll" }], ["image", "Images", { kind: "image" }],
  ["lut", "LUTs", { kind: "lut" }], ["logo", "Logos", { kind: "logo" }], ["lottie", "Lottie", { kind: "lottie" }], ["mine", "मेरे uploads", { source: "upload" }],
];
const MOODS = ["motivational", "emotional", "lofi", "upbeat", "cinematic", "story", "energetic", "news"];
function libFilter(x) {
  if (S.libScope && (x.scope || "ws") !== S.libScope) return false;
  const c = LIBCATS.find((k) => k[0] === (S.libCat || "all"))?.[2]; const q = (S.libQ || "").toLowerCase();
  if (c?.kind && x.kind !== c.kind) return false; if (c?.tag && !(`,${x.tags},`).includes(`,${c.tag},`)) return false; if (c?.source && x.source !== c.source) return false;
  if (S.libMood && !(x.tags || "").includes(S.libMood)) return false;
  return !q || x.name.toLowerCase().includes(q) || (x.tags || "").toLowerCase().includes(q);
}
// Library folders: साझा (everyone) · मेरा (only me) · team folders — api/teams_api.py
function libScopes() { return S.teams?.scopes || [{ id: "ws", label: "साझा — सबके लिए" }]; }
function libScopeLabel(sc) { return (libScopes().find((x) => x.id === (sc || "ws"))?.label || "साझा").replace(" — सबके लिए", ""); }
function libUpScope() { const sc = S.libScope || lsGet("vividora_lib_scope") || "ws"; return libScopes().some((x) => x.id === sc) ? sc : "ws"; }
function libCard(x) {
  const img = ["sticker", "image", "logo", "frame"].includes(x.kind); const vid = x.kind === "broll"; const aud = ["music", "sfx", "voice"].includes(x.kind);
  return `<div class="lcard" data-id="${x.id}">${img ? `<div class="lprev chk"><img src="${x.url}" loading="lazy" alt=""></div>` : vid ? `<div class="lprev"><video src="${x.url}#t=0.5" muted preload="metadata" loop></video></div>` : aud ? `<div class="lprev aud"><button class="btn small" data-play="${x.id}">▶</button><span class="small muted">${x.meta?.duration ? fmt(x.meta.duration) : ""}</span></div>` : `<div class="lprev aud">🎨 .cube</div>`}
    <div class="lbody"><b title="${esc(x.name)}">${esc(x.name)}</b><span class="small muted" title="${esc(x.license || "")}">${esc((x.tags || "").split(",").filter((t) => t && t !== "starter").slice(0, 3).join(" · "))}</span></div>
    ${(x.scope || "ws") !== "ws" ? `<span class="lscope" title="यह किसे दिखता है">${esc(libScopeLabel(x.scope))}</span>` : ""}
    ${S.user.role !== "viewer" && x.source !== "starter" && libScopes().length > 1 && (S.user.role === "admin" || x.created_by === S.user.id) ? `<select class="lmove small" data-move="${x.id}" title="दूसरे folder में रखें">${libScopes().map((sc) => `<option value="${esc(sc.id)}" ${(x.scope || "ws") === sc.id ? "selected" : ""}>${esc(sc.label)}</option>`).join("")}</select>` : ""}
    ${S.user.role !== "viewer" ? `<button class="ibtn ldel" data-del="${x.id}" title="हटाएँ">✕</button>` : ""}
    ${S.user.role !== "viewer" && ["music", "sfx", "voice", "broll"].includes(x.kind) && x.source !== "stems" ? `<button class="ibtn lstem" data-stem="${x.id}" title="आवाज़ और music अलग करें — दो नई files बनेंगी">🎚</button>` : ""}</div>`;
}
// ---------- video compressor (standalone tool) ----------
const COMP_TARGETS = [10, 20, 25, 50];
function fmtMB(b) { return b >= 1e9 ? (b / 1e9).toFixed(2) + " GB" : (b / 1e6).toFixed(b < 1e7 ? 1 : 0) + " MB"; }
// ---------- YouTube → Shorts/Reels ----------
function ytShortsView() {
  const d = S.ytShorts || { jobs: [] }; const canEdit = S.user.role !== "viewer";
  const f = S.ytForm || (S.ytForm = { url: "", format: "shorts", auto_edit: true, count: 5, min_len: 25, max_len: 58 });
  const jobs = d.jobs || [];
  return `<div class="pghead"><h1>YouTube → Shorts / Reels</h1></div>
    <p class="muted small">अपनी YouTube video का link डालें — Vividora download करके सबसे दमदार 30–60 सेकंड के हिस्से ढूँढेगा और 9:16 vertical Shorts/Reels बनाने के लिए project बनाएगा।</p>
    <div class="box" style="border-left:3px solid var(--amber);padding-left:1rem;margin-bottom:1rem">
      <p class="small"><b>⚠ Copyright:</b> सिर्फ़ अपनी video इस्तेमाल करें। दूसरों की video download करना YouTube की नियमों के ख़िलाफ़ है और copyright claim आ सकता है।</p></div>
    ${canEdit ? `<div class="box">
      <div class="ifield"><label>YouTube URL</label><input type="url" id="yt-url" placeholder="https://youtube.com/watch?v=… या youtu.be/…" value="${esc(f.url)}" style="font-size:1rem"></div>
      <div class="irow">
        <div class="ifield"><label>Format</label><div class="choices">
          <label class="chip ${f.format === "shorts" ? "on" : ""}"><input type="radio" name="yt-fmt" value="shorts" ${f.format === "shorts" ? "checked" : ""}>9:16 Shorts</label>
          <label class="chip ${f.format === "reels" ? "on" : ""}"><input type="radio" name="yt-fmt" value="reels" ${f.format === "reels" ? "checked" : ""}>9:16 Reels</label>
          <label class="chip ${f.format === "square" ? "on" : ""}"><input type="radio" name="yt-fmt" value="square" ${f.format === "square" ? "checked" : ""}>1:1 Square</label>
        </div></div>
        <div class="ifield"><label>Highlights</label><div class="choices">
          <label class="chip ${f.auto_edit ? "on" : ""}"><input type="checkbox" id="yt-auto" ${f.auto_edit ? "checked" : ""}>Highlights ढूँढें (AI)</label>
        </div></div>
      </div>
      ${f.auto_edit ? `<div class="irow">
        <div class="ifield"><label>कितने highlights</label><input type="number" id="yt-count" value="${f.count}" min="1" max="10" style="width:70px"></div>
        <div class="ifield"><label>कम से कम (सेकंड)</label><input type="number" id="yt-min" value="${f.min_len}" min="10" max="60" style="width:70px"></div>
        <div class="ifield"><label>ज़्यादा से ज़्यादा (सेकंड)</label><input type="number" id="yt-max" value="${f.max_len}" min="20" max="90" style="width:70px"></div>
      </div>` : ""}
      <div class="irow" style="justify-content:flex-end;margin-top:.5rem"><button class="btn primary" id="yt-go">${ic("film")} Highlights ढूंढें</button></div>
    </div>` : ""}
    <h3>काम</h3>
    ${jobs.length ? `<ul class="jobs cplist">${jobs.map((j) => { const r = j.result || {};
      const head = `<b>${esc(r.title || j.url || "YouTube video")}</b> <span class="small muted">${j.format || "shorts"}</span>`;
      if (j.status === "done") { const hl = (r.highlights || []).length;
        return `<li class="done"><div>${head}<div class="small">${fmtDur(r.duration || 0)} · ${hl ? hl + " highlights" : "no highlights"}</div>
          ${r.project ? `<div class="row" style="margin-top:.3rem"><a class="btn small primary" href="#/projects/${r.project.id}">Editor में खोलें</a><span class="small muted">${esc(r.project.title)}</span></div>` : ""}</div></li>`; }
      if (j.status === "failed") return `<li class="failed"><div>${head}<div class="small" style="color:var(--rose)">असफल — ${esc(((j.error || "").trim().split("\\n").filter(Boolean).slice(-1)[0] || "error").slice(0, 200))}</div></div></li>`;
      if (j.status === "cancelled") return `<li><div>${head}<div class="small muted">रद्द</div></div></li>`;
      return `<li><div>${head}<div class="small muted">${j.status === "queued" ? "कतार में" : esc(j.message || "चल रहा है")}</div><div class="progress"><i ${j.status === "queued" ? 'class="indet"' : `style="width:${j.progress || 0}%"`}></i></div></div><span class="small">${j.status === "running" ? (j.progress || 0) + "%" : ""}</span>${canEdit ? `<button class="ibtn" data-ytx="${j.id}" title="रद्द">✕</button>` : ""}</li>`; }).join("")}</ul>` : `<p class="muted small">अभी कोई YouTube import नहीं।</p>`}`;
}
function bindYtShorts() {
  const f = S.ytForm || (S.ytForm = { url: "", format: "shorts", auto_edit: true, count: 5, min_len: 25, max_len: 58 });
  const canEdit = S.user.role !== "viewer"; if (!canEdit) return;
  const urlIn = $("#yt-url"); if (urlIn) urlIn.oninput = () => { f.url = urlIn.value; };
  document.querySelectorAll("input[name=yt-fmt]").forEach((i) => (i.onchange = () => { f.format = i.value; }));
  const autoChk = $("#yt-auto"); if (autoChk) autoChk.onchange = () => { f.auto_edit = autoChk.checked; render(); };
  const countIn = $("#yt-count"); if (countIn) countIn.onchange = () => { f.count = +countIn.value || 5; };
  const minIn = $("#yt-min"); if (minIn) minIn.onchange = () => { f.min_len = +minIn.value || 25; };
  const maxIn = $("#yt-max"); if (maxIn) maxIn.onchange = () => { f.max_len = +maxIn.value || 58; };
  document.querySelectorAll("[data-ytx]").forEach((b) => (b.onclick = async () => { if (!confirm("यह import रद्द करें?")) return; try { await api("POST", `/yt-shorts/${b.dataset.ytx}/cancel`); await load(); render(); } catch (e) { toast(e.message); } }));
  const go = $("#yt-go"); if (go) go.onclick = async () => {
    const url = ($("#yt-url")?.value || "").trim();
    if (!url) return toast("YouTube URL डालें");
    if (!/^https?:\/\/(www\.)?(youtube\.com|youtu\.be|m\.youtube\.com)/.test(url)) return toast("सही YouTube URL डालें");
    go.disabled = true; go.textContent = "शुरू हो रहा है…";
    try {
      await api("POST", "/yt-shorts", { url, format: f.format, auto_edit: f.auto_edit, count: f.count, min_len: f.min_len, max_len: f.max_len });
      toast("YouTube import शुरू — download और analysis हो रहा है");
      f.url = ""; await load(); render();
    } catch (e) { toast(e.message); go.disabled = false; go.textContent = "Highlights ढूंढें"; }
  };
}

function compressView() {
  const c = S.comp || { jobs: [], presets: {} }; const f = S.compForm || (S.compForm = { preset: "whatsapp", target: 16, custom: true, max_h: 720, fps: 30, src: "" });
  const canEdit = S.user.role !== "viewer"; const presets = c.presets || {};
  const srcs = S.compSrc || [];
  const jobs = c.jobs || [];
  return `<div class="pghead"><h1>Video Compress</h1></div>
    <p class="muted small">बड़ी video (200–300 MB) को WhatsApp, email या social के लिए छोटी file बनाएँ। Original वैसी ही रहती है — नई file Library (B-roll) में आती है।</p>
    ${canEdit ? `<div class="box">
      <div class="irow"><div class="ifield"><label>Video</label><div class="row"><input type="file" id="cp-file" accept="video/*"><span class="small muted" id="cp-up"></span></div></div>
        ${srcs.length ? `<div class="ifield"><label>या कोई render चुनें</label><select id="cp-src"><option value="">— upload की हुई file —</option>${srcs.map((x) => `<option value="${x.id}" ${f.src === x.id ? "selected" : ""}>${esc(x.title)} · ${esc(x.label || "")} · ${fmtMB(x.size || 0)}</option>`).join("")}</select></div>` : ""}</div>
      <div class="ifield"><label>किसके लिए</label><div class="choices">${Object.entries(presets).map(([k, v]) => `<label class="chip ${f.preset === k ? "on" : ""}"><input type="radio" name="cp-preset" value="${k}" ${f.preset === k ? "checked" : ""}>${esc(v.label)}${v.target_mb ? ` · ${v.target_mb} MB` : ""}</label>`).join("")}</div></div>
      ${f.preset !== "high" ? `<div class="ifield"><label>Target size</label><div class="choices">${COMP_TARGETS.map((t) => `<label class="chip ${!f.custom && f.target === t ? "on" : ""}"><input type="radio" name="cp-t" value="${t}" ${!f.custom && f.target === t ? "checked" : ""}>${t} MB</label>`).join("")}<label class="chip ${f.custom ? "on" : ""}"><input type="radio" name="cp-t" value="custom" ${f.custom ? "checked" : ""}>custom <input type="number" id="cp-custom" value="${f.custom ? f.target : ""}" min="1" max="20000" style="width:70px" placeholder="MB"></label></div></div>` : ""}
      <div class="irow"><div class="ifield"><label>ज़्यादा से ज़्यादा resolution</label><select id="cp-h">${[2160, 1440, 1080, 720, 540, 480, 360].map((h) => `<option value="${h}" ${f.max_h === h ? "selected" : ""}>${h}p</option>`).join("")}</select></div>
        <div class="ifield"><label>Frame rate</label><select id="cp-fps"><option value="0" ${!f.fps ? "selected" : ""}>जैसी है</option>${[24, 25, 30].map((x) => `<option value="${x}" ${f.fps === x ? "selected" : ""}>${x} fps तक</option>`).join("")}</select></div>
        <div class="ifield" style="justify-content:flex-end"><button class="btn primary" id="cp-go">Compress करें</button></div></div>
      <p class="small muted">बहुत छोटा target (लंबी video पर) quality साफ़ गिरा देता है — ऐसा होने पर नीचे चेतावनी दिखेगी, फिर भी बना सकते हैं।</p></div>` : ""}
    <h3>काम</h3>
    ${jobs.length ? `<ul class="jobs cplist">${jobs.map((j) => { const r = j.result || {}; const pl = j.payload || {}; const it = j.item;
      const head = `<b>${esc(pl.name || "video")}</b> <span class="small muted">→ ${pl.target_mb ? pl.target_mb + " MB" : "high quality"} · ${pl.max_h}p${pl.fps ? " · " + pl.fps + " fps" : ""}</span>`;
      if (j.status === "done") return `<li class="done"><div>${head}<div class="small">${r.source_size ? fmtMB(r.source_size) + " → " : ""}<b>${fmtMB(r.size || 0)}</b> · ${r.width}×${r.height} @ ${r.fps} fps · ${r.video_kbps ? r.video_kbps + " kbps" : "CRF"}${r.attempts > 1 ? ` · ${r.attempts} कोशिश` : ""}${r.hit_target === false ? ` · <span style="color:var(--amber)">target से बड़ी रही</span>` : ""}</div>
        ${(r.warnings || []).map((w) => `<div class="small" style="color:var(--amber)">⚠ ${esc(w)}</div>`).join("")}
        ${it ? `<div class="row" style="margin-top:.3rem"><a class="btn small" href="${it.url}&download=1" download>⬇ download</a><a class="btn small quiet" href="#/library">Library में</a><span class="small muted">WhatsApp पर भेजने के लिए download करके share करें</span></div>` : ""}</div></li>`;
      if (j.status === "failed") return `<li class="failed"><div>${head}<div class="small" style="color:var(--rose)">असफल — ${esc(((j.error || "").trim().split("\n").filter(Boolean).slice(-1)[0] || "error").slice(0, 200))}</div></div></li>`;
      if (j.status === "cancelled") return `<li><div>${head}<div class="small muted">रद्द</div></div></li>`;
      return `<li><div>${head}<div class="small muted">${j.status === "queued" ? `कतार में${j.queue_position ? " · " + j.queue_position + " आगे" : ""}` : esc(j.message || "चल रहा है")}</div><div class="progress"><i ${j.status === "queued" ? 'class="indet"' : `style="width:${j.progress || 0}%"`}></i></div></div><span class="small">${j.status === "running" ? (j.progress || 0) + "%" : ""}</span>${canEdit ? `<button class="ibtn" data-cpx="${j.id}" title="रद्द">✕</button>` : ""}</li>`; }).join("")}</ul>` : `<p class="muted small">अभी कोई compress job नहीं।</p>`}`;
}
function bindCompress() {
  const f = S.compForm; const canEdit = S.user.role !== "viewer"; if (!canEdit) return;
  document.querySelectorAll("input[name=cp-preset]").forEach((i) => (i.onchange = () => { f.preset = i.value; const p = S.comp?.presets?.[f.preset]; if (p) { if (p.target_mb) { f.target = p.target_mb; f.custom = !COMP_TARGETS.includes(p.target_mb); } f.max_h = p.max_h; f.fps = p.fps || 0; } render(); }));
  document.querySelectorAll("input[name=cp-t]").forEach((i) => (i.onchange = () => { if (i.value === "custom") { f.custom = true; f.target = +($("#cp-custom")?.value) || f.target; } else { f.custom = false; f.target = +i.value; } f.preset = "custom"; render(); }));
  const cu = $("#cp-custom"); if (cu) { cu.onclick = (e) => e.stopPropagation(); cu.onchange = () => { f.custom = true; f.target = +cu.value || f.target; f.preset = "custom"; document.querySelectorAll("input[name=cp-t]").forEach((x) => (x.checked = x.value === "custom")); }; }
  $("#cp-h").onchange = (e) => { f.max_h = +e.target.value; }; $("#cp-fps").onchange = (e) => { f.fps = +e.target.value; };
  const sel = $("#cp-src"); if (sel) sel.onchange = () => { f.src = sel.value; };
  document.querySelectorAll("[data-cpx]").forEach((b) => (b.onclick = async () => { if (!confirm("यह compress रद्द करें?")) return; try { await api("POST", `/compress/${b.dataset.cpx}/cancel`); await load(); render(); } catch (e) { toast(e.message); } }));
  $("#cp-go").onclick = async () => {
    const go = $("#cp-go"); const file = $("#cp-file").files[0]; const src = $("#cp-src")?.value || "";
    if (!file && !src) return toast("पहले video चुनें या upload करें");
    const target = f.preset === "high" ? 0 : (f.custom ? +($("#cp-custom").value) : f.target);
    if (f.preset !== "high" && !(target > 0)) return toast("target MB लिखें");
    go.disabled = true;
    try {
      const body = { preset: f.preset, target_mb: target, max_h: f.max_h, fps: f.fps };
      if (file) { go.textContent = "upload 0%"; const up = $("#cp-up"); const item = await libPut("broll", file, (pct) => { go.textContent = `upload ${pct}%`; up.textContent = pct < 100 ? "" : "server पर आ गई, queue में…"; }); body.library_id = item.id; }
      else body.asset_id = src;
      await api("POST", "/compress", body); toast("compress शुरू"); await load(); render();
    } catch (e) { toast(e.message); go.disabled = false; go.textContent = "Compress करें"; }
  };
}

function libraryView() {
  const all = S.lib || []; const items = all.filter(libFilter); const canEdit = S.user.role !== "viewer";
  const counts = Object.fromEntries(LIBCATS.map(([k, , c]) => [k, all.filter((x) => !c || ((!c.kind || x.kind === c.kind) && (!c.tag || (`,${x.tags},`).includes(`,${c.tag},`)) && (!c.source || x.source === c.source))).length]));
  return `<div class="pghead"><h1>Library</h1><span class="row">${S.user.role === "admin" ? `<button class="btn small quiet" id="lib-starter" title="Starter pack के जो items नहीं हैं, उन्हें फिर से जोड़ें">Starter pack फिर जोड़ें</button>` : ""}${canEdit ? `<label class="btn small primary">Upload करें<input type="file" id="lib-up" multiple hidden></label>` : ""}</span></div>
    <p class="muted small">हर project और Autopilot यहीं से music, SFX, stickers, frames और LUTs लेता है। सब free और licence-safe है — हर item पर उसका licence लिखा है। Starter pack Vividora का अपना है (CC0), साथ में Noto Emoji (Apache) और Simple Icons (CC0)।</p>
    <div class="libtabs"><button class="${!["web", "trending", "shapes", "ai"].includes(S.libMode) ? "on" : ""}" data-lm="mine">मेरी library (${all.length})</button><button class="${S.libMode === "web" ? "on" : ""}" data-lm="web">Free online खोजें</button><button class="${S.libMode === "trending" ? "on" : ""}" data-lm="trending">Trending Music</button>${canEdit ? `<button class="${S.libMode === "ai" ? "on" : ""}" data-lm="ai">🤖 AI music · SFX</button><button class="${S.libMode === "shapes" ? "on" : ""}" data-lm="shapes">◆ Shapes बनाएँ</button>` : ""}</div>
    ${S.libMode === "web" ? libWebView() : S.libMode === "trending" ? libTrendingView() : S.libMode === "shapes" ? libShapesView() : S.libMode === "ai" ? libAiView() : `<div class="libbar"><input id="lib-q" placeholder="खोजें — जैसे fire, subscribe, whoosh, frame" value="${esc(S.libQ || "")}">
      ${canEdit ? `<select id="lib-upkind" title="Upload किस category में हो">${["music", "sfx", "sticker", "image", "broll", "frame", "logo", "lut", "voice", "lottie"].map((k) => `<option ${S.libUpKind === k ? "selected" : ""}>${k}</option>`).join("")}</select>` : ""}</div>
    <div class="libcats libscopes"><button class="${!S.libScope ? "on" : ""}" data-lscope="">📚 सब folders</button>${libScopes().map((sc) => `<button class="${S.libScope === sc.id ? "on" : ""}" data-lscope="${esc(sc.id)}">${esc(sc.label)} <i>${all.filter((x) => (x.scope || "ws") === sc.id).length}</i></button>`).join("")}
      ${canEdit ? `<span class="small muted" style="align-self:center;margin-left:.4rem">Upload जाएगा: <b>${esc(libScopeLabel(libUpScope()))}</b></span>` : ""}</div>
    <div class="libcats">${LIBCATS.map(([k, l]) => `<button class="${(S.libCat || "all") === k ? "on" : ""}" data-cat="${k}">${l} <i>${counts[k]}</i></button>`).join("")}</div>
    ${(S.libCat === "music") ? `<div class="libcats moods">${["", ...MOODS].map((m) => `<button class="${(S.libMood || "") === m ? "on" : ""}" data-mood="${m}">${m || "सभी moods"}</button>`).join("")}</div>` : ""}
    <div class="lgrid">${items.map(libCard).join("") || `<p class="muted">इस खोज से कुछ नहीं मिला।</p>`}</div>`}`;
}
function libWebView() {
  const r = S.libWeb || [];
  return `<div class="libbar"><select id="lw-src"><option value="openverse-audio" ${S.lwSrc === "openverse-audio" ? "selected" : ""}>Music — Openverse (CC, key नहीं चाहिए)</option><option value="ccmixter" ${S.lwSrc === "ccmixter" ? "selected" : ""}>Music — ccMixter instrumentals (CC BY, monetised-safe, credit ज़रूरी · key नहीं चाहिए)</option><option value="openverse-sfx" ${S.lwSrc === "openverse-sfx" ? "selected" : ""}>Sound effects — Openverse (CC, key नहीं चाहिए)</option><option value="openverse-image" ${S.lwSrc === "openverse-image" ? "selected" : ""}>Images — Openverse (CC, key नहीं चाहिए)</option><option value="pixabay-video" ${S.lwSrc === "pixabay-video" ? "selected" : ""}>B-roll videos — Pixabay (key चाहिए)</option><option value="pixabay-image" ${S.lwSrc === "pixabay-image" ? "selected" : ""}>Images / PNG — Pixabay (key चाहिए)</option><option value="jamendo" ${S.lwSrc === "jamendo" ? "selected" : ""}>Music — Jamendo (monetised-safe, credit ज़रूरी · key चाहिए)</option><option value="jamendo-nc" ${S.lwSrc === "jamendo-nc" ? "selected" : ""}>Music — Jamendo + non-commercial ⚠ (सिर्फ़ non-monetised channel)</option><option value="youtube-audio" ${S.lwSrc === "youtube-audio" ? "selected" : ""}>Music — YouTube (royalty-free)</option><option value="freesound" ${S.lwSrc === "freesound" ? "selected" : ""}>SFX — Freesound.org (CC0, key चाहिए)</option><option value="tenor" ${S.lwSrc === "tenor" ? "selected" : ""}>Stickers / GIFs — Tenor (free, key चाहिए)</option><option value="tenor-gif" ${S.lwSrc === "tenor-gif" ? "selected" : ""}>GIFs — Tenor animated (free)</option></select>
    <input id="lw-q" placeholder="जैसे: motivational piano, sunrise, city timelapse" value="${esc(S.lwQ || "")}"><button class="btn primary small" id="lw-go">खोजें</button></div>
    <p class=”small muted”>सिर्फ़ commercial-safe licences दिखते हैं (CC0, CC-BY, CC-BY-SA, Pixabay licence)। CC-BY वाले items का credit description में देना ज़रूरी है — import के समय credit उसी item पर save हो जाता है। YouTube source से audio extract होकर library में आता है।</p>
    <div class="lgrid">${r.map((x, i) => `<div class="lcard">${x.kind === "image" || x.kind === "sticker" ? `<div class="lprev chk"><img src="${esc(x.preview)}" loading="lazy" alt="" style="${x.kind === "sticker" ? "object-fit:contain;background:repeating-conic-gradient(#1a2130 0 25%,#222b3b 0 50%) 50%/10px 10px" : ""}"></div>` : x.kind === "broll" ? `<div class="lprev"><img src="${esc(x.preview)}" alt=""></div>` : `<div class="lprev aud"><button class="btn small" data-wplay="${i}">▶</button><span class="small muted">${x.duration ? fmt(x.duration) : ""}</span></div>`}
      <div class="lbody"><b title="${esc(x.title)}">${esc(x.title)}</b><span class="small muted">${esc(x.license || x.source || "")} · ${esc(x.creator || "")}</span></div>
      <select class="lw-kind small" data-i="${i}">${(x.kind === "music" ? ["music", "sfx"] : x.kind === "broll" ? ["broll"] : x.kind === "sticker" ? ["sticker", "image"] : ["image", "sticker", "frame"]).map((k) => `<option>${k}</option>`).join("")}</select><button class="btn small" data-wimp="${i}">+ Library</button></div>`).join("") || `<p class="muted small">ऊपर source चुनें और खोजें।</p>`}</div>`;
}
function libTrendingView() {
  const r = S.libTrending || [];
  return `<div class="libbar"><button class="btn primary small" id="lt-load">Trending लोड करें</button><span class="small muted" style="margin-left:8px">YouTube Music Charts (India) — सिर्फ़ metadata, download नहीं होता</span></div>
    <div class="libbar" style="margin-top:8px"><input id="lt-pl" placeholder="YouTube playlist URL डालें (bulk import)" value="${esc(S.ltPl || "")}" style="flex:1"><button class="btn small" id="lt-plimp">Playlist Import</button></div>
    <div class="libbar" style="margin-top:8px"><input id="lt-reel" placeholder="🔗 किसी viral reel / Short / video का link — उसका audio Library में आएगा" style="flex:1"><button class="btn small" id="lt-reelgo">Audio लें</button></div>
    <div class="lgrid">${r.map((x, i) => `<div class="lcard"><div class="lprev chk"><img src="${esc(x.thumbnail)}" loading="lazy" alt=""></div>
      <div class="lbody"><b title="${esc(x.title)}">${esc(x.title)}</b><span class="small muted">${esc(x.artist || "")} · ${x.duration ? fmt(x.duration) : ""}</span></div>
      <button class="btn small" data-text="${i}">Extract Audio</button></div>`).join("") || `<p class="muted small">"Trending लोड करें" दबाएँ।</p>`}</div>`;
}
const SHAPE_KINDS = [["rect", "▭", "Box"], ["rounded", "▢", "Rounded"], ["pill", "⬭", "Pill"], ["circle", "●", "Circle"], ["ring", "◯", "Ring"], ["triangle", "▲", "Triangle"],
  ["star", "★", "Star"], ["polygon", "⬢", "Polygon"], ["heart", "♥", "Heart"], ["arrow", "➜", "Arrow"], ["bubble", "💬", "Bubble"], ["burst", "✸", "Burst"]];
const SHAPE_PRESETS = {
  "Subscribe बटन": { shape: "pill", w: 640, h: 170, fill: "solid", color1: "#e53935", text: "SUBSCRIBE", shadow: 0.5 },
  "Sale burst": { shape: "burst", w: 420, h: 420, fill: "radial", color1: "#ffea00", color2: "#ff3d00", text: "SALE", points: 8, outline: 0.02, outline_color: "#ffffff" },
  "Speech bubble": { shape: "bubble", w: 520, h: 330, fill: "solid", color1: "#ffffff", outline: 0.02, outline_color: "#111111", text: "Wow!", text_color: "#111111" },
  "Like ♥": { shape: "heart", w: 400, h: 380, fill: "linear", color1: "#ff1744", color2: "#ff80ab", glow: 0.5, glow_color: "#ff4081" },
  "Lower third": { shape: "rounded", w: 900, h: 160, fill: "linear", angle: 0, color1: "#1e88e5", color2: "#7c4dff", radius: 0.3, text: "आपका नाम", text_size: 0.42, shadow: 0.4 },
  "Neon ring": { shape: "ring", w: 400, h: 400, fill: "solid", color1: "#00e5ff", inner: 0.4, glow: 0.8, glow_color: "#00e5ff" },
  "Gold star": { shape: "star", w: 400, h: 400, fill: "linear", color1: "#ffd54f", color2: "#ff8f00", outline: 0.025, outline_color: "#3e2723", shadow: 0.5 },
  "Arrow": { shape: "arrow", w: 500, h: 220, fill: "linear", color1: "#00c853", color2: "#64dd17", shadow: 0.5 },
};
function shapeSpec() { return S.shape || (S.shape = { shape: "rounded", w: 600, h: 400, fill: "linear", color1: "#ff3d71", color2: "#ffb300", angle: 45, radius: 0.18, points: 5, inner: 0.45, sides: 6, outline: 0, outline_color: "#ffffff", shadow: 0.4, shadow_color: "#000000", glow: 0, glow_color: "#ffffff", rotate: 0, text: "", text_color: "#ffffff", text_size: 0.28 }); }
function libShapesView() {
  const sp = shapeSpec();
  const rng = (k, l, min, max, step) => `<label class="shpm-f"><span>${l} <i data-shv="${k}">${sp[k]}</i></span><input type="range" data-shp="${k}" min="${min}" max="${max}" step="${step}" value="${sp[k]}"></label>`;
  const col = (k, l) => `<label class="shpm-f shpm-c"><span>${l}</span><input type="color" data-shp="${k}" value="${esc(sp[k])}"></label>`;
  const has = (...k) => k.includes(sp.shape);
  return `<style>.shpm{display:grid;grid-template-columns:minmax(0,1fr) minmax(260px,380px);gap:1rem;align-items:start}@media(max-width:760px){.shpm{grid-template-columns:1fr}}
    .shpm-prev{position:sticky;top:.5rem;border-radius:12px;min-height:280px;display:grid;place-items:center;background:repeating-conic-gradient(#1a2130 0 25%,#222b3b 0 50%) 50%/16px 16px;padding:1rem}.shpm-prev img{max-width:100%;max-height:340px}
    .shpm-kinds{display:grid;grid-template-columns:repeat(auto-fill,minmax(74px,1fr));gap:.4rem}.shpm-kinds button{display:flex;flex-direction:column;align-items:center;gap:.15rem;padding:.45rem .2rem;border-radius:10px;border:1px solid var(--line,#2a3345);background:transparent;color:inherit;cursor:pointer;font-size:.72rem}.shpm-kinds button b{font-size:1.4rem;line-height:1}.shpm-kinds button.on{border-color:var(--accent,#7c5cff);background:color-mix(in srgb,var(--accent,#7c5cff) 18%,transparent)}
    .shpm-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:.55rem .9rem;margin-top:.8rem}.shpm-f{display:flex;flex-direction:column;gap:.2rem;font-size:.78rem}.shpm-f i{font-style:normal;opacity:.7}.shpm-c{flex-direction:row;align-items:center;justify-content:space-between}.shpm-c input{width:46px;height:28px;padding:0;border:0;background:none}
    .shpm-pre{display:flex;flex-wrap:wrap;gap:.35rem;margin:.2rem 0 .8rem}</style>
  <p class="small muted">अपने shapes बनाइए — gradient, outline, shadow, glow, text के साथ। बना shape <b>sticker</b> बनकर Library में आता है और editor में किसी भी sticker की तरह लग जाता है (animation, mask, keyframes सब चलते हैं)।</p>
  <div class="shpm-pre">${Object.keys(SHAPE_PRESETS).map((k) => `<button class="btn small quiet" data-shpre="${esc(k)}">${esc(k)}</button>`).join("")}</div>
  <div class="shpm"><div>
    <div class="shpm-kinds">${SHAPE_KINDS.map(([k, ic, l]) => `<button class="${sp.shape === k ? "on" : ""}" data-shk="${k}"><b>${ic}</b>${l}</button>`).join("")}</div>
    <div class="shpm-grid">
      <label class="shpm-f"><span>Fill</span><select data-shp="fill">${[["solid", "एक रंग"], ["linear", "Gradient — सीधा"], ["radial", "Gradient — गोल"], ["none", "सिर्फ़ outline"]].map(([v, l]) => `<option value="${v}" ${sp.fill === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
      ${col("color1", "रंग 1")}${sp.fill === "linear" || sp.fill === "radial" ? col("color2", "रंग 2") : ""}
      ${sp.fill === "linear" ? rng("angle", "Gradient angle °", 0, 360, 5) : ""}
      ${rng("w", "चौड़ाई px", 40, 1024, 10)}${rng("h", "ऊँचाई px", 40, 1024, 10)}
      ${has("rounded", "bubble") ? rng("radius", "कोने गोल", 0, 0.5, 0.01) : ""}
      ${has("star", "burst") ? rng("points", "नोक", 3, 16, 1) : ""}${has("star", "ring") ? rng("inner", has("ring") ? "छल्ले की मोटाई" : "अंदर का घेरा", 0.1, 0.9, 0.01) : ""}
      ${has("polygon") ? rng("sides", "भुजाएँ", 3, 12, 1) : ""}
      ${rng("outline", "Outline मोटाई", 0, 0.08, 0.005)}${col("outline_color", "Outline रंग")}
      ${rng("shadow", "Shadow", 0, 1, 0.05)}${col("shadow_color", "Shadow रंग")}
      ${rng("glow", "Glow", 0, 1, 0.05)}${col("glow_color", "Glow रंग")}
      ${rng("rotate", "घुमाएँ °", -180, 180, 1)}
      <label class="shpm-f"><span>Text (ख़ाली भी चलेगा)</span><input data-shp="text" value="${esc(sp.text || "")}" maxlength="40" placeholder="जैसे SUBSCRIBE"></label>
      ${col("text_color", "Text रंग")}${rng("text_size", "Text size", 0.05, 0.8, 0.01)}
    </div></div>
    <div><div class="shpm-prev"><img id="shp-img" alt="shape preview"></div>
      <div class="row" style="margin-top:.6rem;gap:.4rem"><input id="shp-name" placeholder="नाम — जैसे Red subscribe" value="${esc(S.shapeName || "")}" style="flex:1;min-width:0"><button class="btn primary small" id="shp-save">+ Library में sticker</button></div>
      <p class="small muted">Folder: <b>${esc(libScopeLabel(libUpScope()))}</b> · असली file 1024px तक, transparent PNG</p></div></div>`;
}
let shpTimer = 0, shpUrl = "";
function shapePreview() {
  clearTimeout(shpTimer);
  shpTimer = setTimeout(async () => {
    const img = $("#shp-img"); if (!img) return;
    try { const r = await fetch("/api/library/shape/preview", { method: "POST", headers: { authorization: "Bearer " + S.token, "content-type": "application/json" }, body: JSON.stringify(shapeSpec()) });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "preview नहीं बना");
      const u = URL.createObjectURL(await r.blob()); img.src = u; if (shpUrl) URL.revokeObjectURL(shpUrl); shpUrl = u; } catch (e) { toast(e.message); }
  }, 120);
}
function bindShapes() {
  if (!$("#shp-img")) return;
  const sp = shapeSpec();
  document.querySelectorAll("[data-shk]").forEach((b) => (b.onclick = () => { sp.shape = b.dataset.shk; render(); }));
  document.querySelectorAll("[data-shpre]").forEach((b) => (b.onclick = () => { const pre = SHAPE_PRESETS[b.dataset.shpre]; S.shape = null; Object.assign(shapeSpec(), { shadow: 0, glow: 0, outline: 0, text: "", text_color: "#ffffff", rotate: 0, angle: 45 }, pre); S.shapeName = b.dataset.shpre; render(); }));
  document.querySelectorAll("[data-shp]").forEach((el) => {
    const k = el.dataset.shp;
    el.oninput = () => { sp[k] = el.type === "range" ? +el.value : el.value; const v = document.querySelector(`[data-shv="${k}"]`); if (v) v.textContent = el.value; shapePreview(); };
    if (el.tagName === "SELECT") el.onchange = () => { sp[k] = el.value; render(); };
  });
  const nm = $("#shp-name"); if (nm) nm.oninput = () => (S.shapeName = nm.value);
  const sv = $("#shp-save"); if (sv) sv.onclick = async () => { sv.disabled = true; sv.textContent = "बन रहा है…";
    try { await api("POST", "/library/shape", { spec: sp, name: S.shapeName || "", scope: libUpScope() }); toast("Shape sticker Library में जुड़ गया ✓"); load(); } catch (e) { toast(e.message); }
    sv.disabled = false; sv.textContent = "+ Library में sticker"; };
  shapePreview();
}
const LAI_MOODS = [["calm", "शांत"], ["motivational", "Motivational"], ["corporate", "Corporate"], ["lofi", "Lo-fi"], ["emotional", "भावुक"], ["energetic", "तेज़"], ["suspense", "Suspense"], ["indian", "भारतीय"], ["devotional", "भक्ति"], ["podcast", "Podcast के नीचे"]];
const LAI_GENRES = [["", "Genre —"], ["bollywood", "Bollywood"], ["punjabi", "Punjabi"], ["sufi", "Sufi"], ["rap", "Desi rap"], ["edm", "EDM"], ["acoustic", "Acoustic"], ["phonk", "Phonk"], ["devotional", "भजन"]];
const LAI_LANGS = [["hi", "हिंदी"], ["en", "English"], ["pa", "Punjabi"], ["ur", "Urdu"], ["bn", "Bengali"], ["mr", "Marathi"], ["ta", "Tamil"], ["te", "Telugu"]];
function laiState() { if (!S.lai) { S.lai = { sfx: "", sfxSecs: "", loop: false, sfxBusy: false, sfxItems: [], m: { engine: "", song: false, mood: "motivational", genre: "", secs: 60, text: "", lang: "hi", lyrics: "", busy: false, msg: "", items: [] }, info: null, sfxInfo: null };
    api("GET", "/music/moods").then((r) => { S.lai.info = r; S.lai.m.engine = S.lai.m.engine || r.engine; if (S.libMode === "ai") render(); }).catch(() => {});
    api("GET", "/library/sfx-ai").then((r) => { S.lai.sfxInfo = r; if (S.libMode === "ai") render(); }).catch(() => {}); }
  return S.lai; }
function laiCard(it) { return `<div class="row" style="gap:.5rem;align-items:center;margin-top:.35rem"><button class="btn small" data-laiplay="${esc(it.url)}">▶</button><span class="small"><b>${esc(it.name)}</b> ${it.meta?.duration ? "· " + fmtDur(it.meta.duration) : ""} — Library में जुड़ गया ✓</span></div>`; }
function libAiView() {
  const L = laiState(), M = L.m; const engs = L.info?.engines || []; const eng = engs.find((e) => e.id === M.engine) || engs[0]; const songs = eng ? eng.songs : true;
  const usd = eng ? eng.usd_min * M.secs / 60 : 0; const sel = (id, list, v) => `<select id="${id}">${list.map(([k, l]) => `<option value="${k}" ${v === k ? "selected" : ""}>${l}</option>`).join("")}</select>`;
  return `<p class="small muted">यहाँ बना हर music, गाना और sound effect <b>नया</b> होता है — किसी और का नहीं, इसलिए copyright claim का डर नहीं। सब Library में जाता है और montage, editor, Autopilot सब में चलता है।</p>
  <div class="grid2" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:1rem;align-items:start">
    <div class="card" style="padding:1rem"><h3 style="margin:0 0 .3rem">🎼 AI music / 🎤 गाना</h3>
      <p class="small muted" style="margin:.2rem 0 .6rem">ACE-Step 1.5 (open-source, MIT) — instrumental या lyrics और आवाज़ वाला पूरा गाना, 4 मिनट तक। ${usd ? `लगभग $${usd.toFixed(3)}` : eng ? "free (अपना server)" : ""}</p>
      ${engs.length ? `<select id="lai-eng" style="width:100%">${engs.map((e) => `<option value="${e.id}" ${e.id === M.engine ? "selected" : ""} ${e.ready ? "" : "disabled"}>${esc(e.label)}${e.ready ? "" : " — सेट नहीं"}</option>`).join("")}</select>` : ""}
      <div class="row" style="gap:.8rem;margin:.5rem 0"><label class="small"><input type="radio" name="lai-kind" value="0" ${M.song ? "" : "checked"}> Instrumental</label><label class="small" ${songs ? "" : 'style="opacity:.45"'}><input type="radio" name="lai-kind" value="1" ${M.song && songs ? "checked" : ""} ${songs ? "" : "disabled"}> 🎤 गाना</label></div>
      <div class="row" style="gap:.4rem;flex-wrap:wrap">${sel("lai-mood", LAI_MOODS, M.mood)}${sel("lai-genre", LAI_GENRES, M.genre)}<label class="small"><input type="number" id="lai-secs" min="10" max="${eng?.id === "cassette" ? 180 : 240}" step="5" value="${M.secs}" style="width:70px"> s</label></div>
      <input id="lai-text" value="${esc(M.text)}" placeholder="${M.song ? "गाना किस बारे में — जैसे “माँ का प्यार”" : "कैसा music — जैसे “बाँसुरी, धीमी ताल” (ज़रूरी नहीं)"}" style="width:100%;margin-top:.45rem">
      ${M.song && songs ? `<div class="row" style="gap:.4rem;margin-top:.45rem">${sel("lai-lang", LAI_LANGS, M.lang)}<span class="small muted">आवाज़ की भाषा</span></div>
        <textarea id="lai-lyrics" rows="5" style="width:100%;margin-top:.45rem" placeholder="Lyrics — [Verse] / [Chorus] टैग अलग line में। ख़ाली छोड़ें तो AI नए lyrics लिखेगा.">${esc(M.lyrics)}</textarea>` : ""}
      <button class="btn primary small" id="lai-go" style="margin-top:.55rem" ${M.busy ? "disabled" : ""}>${M.busy ? "⏳ " + esc(M.msg || "बन रहा है…") : M.song && songs ? "🎤 गाना बनाओ" : "🎼 music बनाओ"}</button>
      ${M.items.map(laiCard).join("")}</div>
    <div class="card" style="padding:1rem"><h3 style="margin:0 0 .3rem">💥 AI sound effect</h3>
      <p class="small muted" style="margin:.2rem 0 .6rem">लिखें कैसी आवाज़ चाहिए — नई SFX बनकर Library में आ जाएगी (ElevenLabs SFX via fal.ai · लगभग $${(L.sfxInfo?.usd_5s || 0.01).toFixed(3)} / 5 सेकंड)।${L.sfxInfo && !L.sfxInfo.ready ? ` <b>FAL_KEY चाहिए</b> — <a href="#/api">API & Keys</a>` : ""}</p>
      <input id="lai-sfx" value="${esc(L.sfx)}" placeholder="जैसे: cinematic boom hit, crowd cheering, dhol drum hit" style="width:100%">
      <div class="shpm-pre" style="display:flex;flex-wrap:wrap;gap:.3rem;margin:.45rem 0">${(L.sfxInfo?.ideas || []).slice(0, 10).map((x) => `<button class="btn small quiet" data-laiidea="${esc(x)}">${esc(x)}</button>`).join("")}</div>
      <div class="row" style="gap:.8rem;align-items:center"><label class="small">लंबाई <select id="lai-sfxs">${[["", "अपने-आप"], ["1", "1s"], ["2", "2s"], ["4", "4s"], ["8", "8s"], ["15", "15s"], ["22", "22s"]].map(([k, l]) => `<option value="${k}" ${L.sfxSecs === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <label class="small"><input type="checkbox" id="lai-loop" ${L.loop ? "checked" : ""}> Loop (बार-बार बजने लायक)</label></div>
      <button class="btn primary small" id="lai-sfxgo" style="margin-top:.55rem" ${L.sfxBusy ? "disabled" : ""}>${L.sfxBusy ? "⏳ बन रही है…" : "💥 SFX बनाओ"}</button>
      ${L.sfxItems.map(laiCard).join("")}</div></div>`;
}
let laiAudio = null;
function bindLibAi() {
  if (!$("#lai-go")) return; const L = laiState(), M = L.m;
  const keep = () => { M.text = $("#lai-text")?.value ?? M.text; if ($("#lai-lyrics")) M.lyrics = $("#lai-lyrics").value; L.sfx = $("#lai-sfx")?.value ?? L.sfx; };
  const on = (id, fn) => { const el = $(id); if (el) el.onchange = () => { keep(); fn(el); render(); }; };
  on("#lai-eng", (el) => (M.engine = el.value)); on("#lai-mood", (el) => (M.mood = el.value)); on("#lai-genre", (el) => (M.genre = el.value)); on("#lai-lang", (el) => (M.lang = el.value));
  on("#lai-secs", (el) => (M.secs = Math.max(10, Math.min(+el.max || 240, Math.round(+el.value || 60)))));
  on("#lai-sfxs", (el) => (L.sfxSecs = el.value)); on("#lai-loop", (el) => (L.loop = el.checked));
  document.querySelectorAll("input[name=lai-kind]").forEach((r) => (r.onchange = () => { keep(); M.song = r.value === "1"; render(); }));
  document.querySelectorAll("[data-laiidea]").forEach((b) => (b.onclick = () => { keep(); L.sfx = b.dataset.laiidea; render(); }));
  document.querySelectorAll("[data-laiplay]").forEach((b) => (b.onclick = () => { if (laiAudio) { laiAudio.pause(); if (laiAudio.dataset.u === b.dataset.laiplay) { laiAudio = null; return; } } laiAudio = new Audio(b.dataset.laiplay); laiAudio.dataset.u = b.dataset.laiplay; laiAudio.play().catch(() => {}); }));
  $("#lai-sfxgo").onclick = async () => { keep(); if (!L.sfx.trim()) return toast("लिखें कैसी आवाज़ चाहिए"); L.sfxBusy = true; render();
    try { const it = await api("POST", "/library/sfx-ai", { text: L.sfx, seconds: L.sfxSecs ? +L.sfxSecs : null, loop: L.loop, scope: libUpScope() }); L.sfxItems.unshift(it); toast("💥 SFX बन गई — Library के SFX में"); load(); } catch (e) { toast(e.message, 8000); }
    L.sfxBusy = false; if (S.libMode === "ai") render(); };
  $("#lai-go").onclick = async () => { keep(); M.busy = true; M.msg = "शुरू…"; render();
    try { const { job } = await api("POST", "/music/generate", { engine: M.engine || undefined, song: M.song, mood: M.mood, genre: M.genre, seconds: M.secs, text: M.text, language: M.lang, lyrics: M.song ? M.lyrics : "" });
      for (;;) { await new Promise((r) => setTimeout(r, 2500)); const j = await api("GET", `/visuals/jobs/${job}`); if (j.lyrics && !M.lyrics) M.lyrics = j.lyrics;
        if (j.status === "running") { M.msg = j.message; const b = $("#lai-go"); if (b) b.textContent = "⏳ " + M.msg; continue; }
        if (j.status === "error") throw new Error(j.error || "नहीं हो पाया");
        if (j.item?.meta?.lyrics) M.lyrics = j.item.meta.lyrics; M.items.unshift(j.item); toast(`🎼 “${j.item.name}” बन गया — Library के Music में`, 6000); load(); break; }
    } catch (e) { toast(e.message, 8000); }
    M.busy = false; if (S.libMode === "ai") render(); };
}
let libAudio = null;
function bindLibrary() {
  document.querySelectorAll("[data-lm]").forEach((b) => (b.onclick = () => { S.libMode = b.dataset.lm; render(); }));
  document.querySelectorAll("[data-cat]").forEach((b) => (b.onclick = () => { S.libCat = b.dataset.cat; S.libMood = ""; render(); }));
  document.querySelectorAll("[data-mood]").forEach((b) => (b.onclick = () => { S.libMood = b.dataset.mood; render(); }));
  document.querySelectorAll("[data-lscope]").forEach((b) => (b.onclick = () => { S.libScope = b.dataset.lscope; if (S.libScope) lsSet("vividora_lib_scope", S.libScope); render(); }));
  const q = $("#lib-q"); if (q) q.oninput = () => { S.libQ = q.value; const grid = document.querySelector(".lgrid"); grid.innerHTML = (S.lib || []).filter(libFilter).map(libCard).join("") || `<p class="muted">इस खोज से कुछ नहीं मिला।</p>`; bindLibCards(); };
  const uk = $("#lib-upkind"); if (uk) uk.onchange = () => (S.libUpKind = uk.value);
  const up = $("#lib-up"); if (up) up.onchange = async () => { const kind = $("#lib-upkind")?.value || "sticker"; for (const f of up.files) { try {
      if (f.size > 8 * 1024 * 1024) { const chan = S.channel; S.channel = null; try { await libPut(kind, f, (pc) => toast(`${f.name} — ${pc}%`, 1500), { scope: libUpScope() }); } finally { S.channel = chan; } }
      else { const r = await fetch(`/api/library?kind=${kind}&filename=${encodeURIComponent(f.name)}&scope=${encodeURIComponent(libUpScope())}&channel=`, { method: "PUT", headers: { authorization: "Bearer " + S.token, "content-type": "application/octet-stream" }, body: f }); const d = await r.json(); if (!r.ok) throw new Error(d.error); }
      toast(`${f.name} जुड़ गया`); } catch (e) { toast(e.message); } } load().then(render); };
  const st = $("#lib-starter"); if (st) st.onclick = async () => { st.disabled = true; const r = await api("POST", "/library/starter"); toast(`${r.added} नए items जुड़े`); load().then(render); };
  const go = $("#lw-go"); if (go) { const run = async () => { S.lwSrc = $("#lw-src").value; S.lwQ = $("#lw-q").value; go.disabled = true; go.textContent = "खोज रहे हैं…"; try { S.libWeb = await api("GET", `/library/search?source=${S.lwSrc}&q=${encodeURIComponent(S.lwQ)}`); } catch (e) { toast(e.message); S.libWeb = []; } render(); }; go.onclick = run; $("#lw-q").onkeydown = (e) => { if (e.key === "Enter") run(); }; }
  document.querySelectorAll("[data-wplay]").forEach((b) => (b.onclick = () => { const x = S.libWeb[+b.dataset.wplay]; if (libAudio) { libAudio.pause(); if (libAudio.dataset.u === x.url) { libAudio = null; return; } } libAudio = new Audio(x.preview || x.url); libAudio.dataset.u = x.url; libAudio.play(); }));
  document.querySelectorAll("[data-wimp]").forEach((b) => (b.onclick = async () => { const i = +b.dataset.wimp; const x = S.libWeb[i]; const kind = document.querySelector(`.lw-kind[data-i="${i}"]`).value; b.disabled = true; b.textContent = "…"; try { await api("POST", "/library/import", { ...x, kind, channel_id: null }); b.textContent = "✓ जुड़ा"; } catch (e) { toast(e.message); b.disabled = false; b.textContent = "+ Library"; } }));
  // Trending tab bindings
  const tl = $("#lt-load"); if (tl) tl.onclick = async () => { tl.disabled = true; tl.textContent = "लोड हो रहा है…"; try { S.libTrending = await api("GET", "/library/trending"); } catch (e) { toast(e.message); } render(); };
  document.querySelectorAll("[data-text]").forEach((b) => (b.onclick = async () => { const x = S.libTrending[+b.dataset.text]; if (!x) return; b.disabled = true; b.textContent = "extracting…"; try { await api("POST", "/library/import", { url: x.url, title: x.title, creator: x.artist, kind: "music", source: "youtube-audio", license: "YouTube", page: x.url }); b.textContent = "✓ जुड़ा"; } catch (e) { toast(e.message); b.disabled = false; b.textContent = "Extract Audio"; } }));
  const rg = $("#lt-reelgo"); if (rg) rg.onclick = async () => { const u = $("#lt-reel").value.trim(); if (!u) return toast("link डालें"); rg.disabled = true; rg.textContent = "निकाल रहा हूँ…";
    try { const it = await api("POST", "/library/from-link", { url: u, scope: libUpScope() }); toast(`✓ ${it.name} — Library के Music में जुड़ गया`); $("#lt-reel").value = ""; load(); } catch (e) { toast(e.message, 9000); }
    rg.disabled = false; rg.textContent = "Audio लें"; };
  const plBtn = $("#lt-plimp"); if (plBtn) plBtn.onclick = async () => { const u = ($("#lt-pl") || {}).value; if (!u) { toast("playlist URL डालें"); return; } S.ltPl = u; plBtn.disabled = true; plBtn.textContent = "import हो रहा है…"; try { const r = await api("POST", "/library/import-playlist", { url: u }); toast(`${r.imported.length} tracks जुड़े${r.errors.length ? `, ${r.errors.length} failed` : ""}`); load().then(render); } catch (e) { toast(e.message); plBtn.disabled = false; plBtn.textContent = "Playlist Import"; } };
  bindShapes();
  bindLibAi();
  bindLibCards();
}
function bindLibCards() {
  document.querySelectorAll("[data-play]").forEach((b) => (b.onclick = () => { const x = S.lib.find((y) => y.id === b.dataset.play); if (libAudio) { libAudio.pause(); if (libAudio.dataset.u === x.url) { libAudio = null; b.textContent = "▶"; return; } } libAudio = new Audio(x.url); libAudio.dataset.u = x.url; libAudio.play(); b.textContent = "⏸"; libAudio.onended = () => (b.textContent = "▶"); }));
  document.querySelectorAll("[data-move]").forEach((sel) => (sel.onchange = async () => { try { const r = await api("PATCH", `/library/${sel.dataset.move}`, { scope: sel.value }); const it = S.lib.find((x) => x.id === sel.dataset.move); if (it) it.scope = r.scope; toast(`“${libScopeLabel(r.scope)}” में रख दिया`); render(); } catch (e) { toast(e.message); render(); } }));
  document.querySelectorAll(".lcard video").forEach((v) => { v.onmouseenter = () => v.play().catch(() => {}); v.onmouseleave = () => v.pause(); });
  document.querySelectorAll("[data-stem]").forEach((b) => (b.onclick = async (e) => { e.stopPropagation(); const id = b.dataset.stem;
    const it = (S.lib || []).find((x) => x.id === id); if (!confirm(`«${it?.name || "यह file"}» से आवाज़ और music अलग करें?\nदो नई files बनेंगी: «… — सिर्फ़ आवाज़» और «… — सिर्फ़ music»। original वैसी ही रहेगी।`)) return;
    b.disabled = true; b.textContent = "⏳";
    try { await api("POST", `/library/${id}/stems`, { method: "auto" }); toast("अलग हो रहा है — बनते ही Library में दो नई files आएँगी");
      for (let i = 0; i < 400; i++) { await new Promise((r) => setTimeout(r, 3000)); const st = await api("GET", `/library/${id}/stems`); const j = st.job;
        if (!j || ["queued", "running"].includes(j.status)) { b.title = `${j?.message || "कतार में"} ${j?.progress ? Math.round(j.progress) + "%" : ""}`; continue; }
        if (j.status === "done") { toast(`✓ अलग हो गया (${j.method === "basic" ? "basic" : "Demucs"}) — Library में «सिर्फ़ आवाज़» और «सिर्फ़ music»${j.note ? " · " + j.note : ""}`); S.lib = await api("GET", `/library?channel=${S.channel}`).catch(() => S.lib); if (parseRoute().kind === "library") render(); break; }
        throw new Error(j.error || "नहीं हो पाया"); } }
    catch (er) { toast(er.message); } finally { b.disabled = false; b.textContent = "🎚"; } }));
  document.querySelectorAll("[data-del]").forEach((b) => (b.onclick = async (e) => { e.stopPropagation(); if (!confirm("Library से हटाएँ?")) return; await api("DELETE", `/library/${b.dataset.del}`); S.lib = S.lib.filter((x) => x.id !== b.dataset.del); b.closest(".lcard").remove(); }));
}

// ---------- analytics ----------
// ---------- Channel Copilot ----------
function copilotView() {
  const hooks = S.copilotHooks || []; const audit = S.copilotAudit || {}; const canEdit = S.user.role !== "viewer";
  const n = (x) => (x || 0).toLocaleString("en-IN");
  const hookBadge = (s) => s >= 70 ? `<span class="pill" style="background:#22c55e;color:#fff">${s}</span>` : s >= 40 ? `<span class="pill" style="background:#eab308;color:#000">${s}</span>` : `<span class="pill" style="background:#ef4444;color:#fff">${s}</span>`;
  const dist = audit.hook_distribution || {};
  const posting = audit.posting || {};
  // Audit card
  const auditCard = audit.videos ? `<div class="section"><h2>Weekly Audit</h2>
    <div class="stats2"><div class="stat"><b>${audit.videos}</b><span>videos</span></div><div class="stat"><b>${dist.avg || 0}</b><span>avg hook score</span></div><div class="stat"><b style="color:#22c55e">${dist.green || 0}</b><span>अच्छे (70+)</span></div><div class="stat"><b style="color:#eab308">${dist.yellow || 0}</b><span>ठीक (40-69)</span></div><div class="stat"><b style="color:#ef4444">${dist.red || 0}</b><span>कमज़ोर (&lt;40)</span></div></div>
    ${posting.best_day || posting.best_hour ? `<p class="small">सबसे अच्छा समय: <b>${esc(posting.best_day || "")}</b> ${posting.best_hour ? `<b>${esc(posting.best_hour)}</b>` : ""}</p>` : ""}
    ${(audit.suggestions || []).length ? `<div class="note"><b>सुझाव:</b><ul style="margin:.4rem 0 0;padding-left:1.2rem">${audit.suggestions.map((s) => `<li>${esc(s)}</li>`).join("")}</ul></div>` : ""}
    ${(audit.retention_notes || []).length ? `<div class="note">${audit.retention_notes.map((t) => `<span class="small">• ${esc(t)}</span>`).join("<br>")}</div>` : ""}
    ${(audit.best || []).length ? `<div style="margin-top:.75rem"><b class="small">Best performers:</b><div class="tablewrap"><table><tr><th>Video</th><th>Views</th><th>Hook</th></tr>${audit.best.map((v) => `<tr><td><a href="${esc(v.url)}" target="_blank" rel="noopener">${esc(v.title)}</a></td><td>${n(v.views)}</td><td>${hookBadge(v.hook_score)} <span class="small muted">${esc(v.hook_verdict)}</span></td></tr>`).join("")}</table></div></div>` : ""}
    ${(audit.worst || []).length ? `<div style="margin-top:.5rem"><b class="small">ध्यान दें:</b><div class="tablewrap"><table><tr><th>Video</th><th>Views</th><th>Hook</th></tr>${audit.worst.map((v) => `<tr><td><a href="${esc(v.url)}" target="_blank" rel="noopener">${esc(v.title)}</a></td><td>${n(v.views)}</td><td>${hookBadge(v.hook_score)} <span class="small muted">${esc(v.hook_verdict)}</span></td></tr>`).join("")}</table></div></div>` : ""}
    </div>` : `<div class="section"><p class="muted">Audit के लिए published videos चाहिए।</p></div>`;
  // Posting analysis
  const postingCard = posting.by_day && Object.keys(posting.by_day).length ? `<div class="section"><h2>Posting Time Analysis</h2>
    <div class="tablewrap"><table><tr><th>दिन</th><th>Videos</th><th>औसत Views</th></tr>${Object.entries(posting.by_day).map(([d, v]) => `<tr><td>${esc(d)}</td><td>${v.count}</td><td>${n(v.avg_views)}</td></tr>`).join("")}</table></div>
    ${posting.by_hour && Object.keys(posting.by_hour).length ? `<div class="tablewrap" style="margin-top:.5rem"><table><tr><th>घंटा</th><th>Videos</th><th>औसत Views</th></tr>${Object.entries(posting.by_hour).map(([h, v]) => `<tr><td>${esc(h)}</td><td>${v.count}</td><td>${n(v.avg_views)}</td></tr>`).join("")}</table></div>` : ""}</div>` : "";
  // Hook scores table
  const hooksTable = hooks.length ? `<div class="section"><h2>Hook Scores <em class="cnt">${hooks.length}</em></h2><p class="small muted">पहले 3 सेकंड की retention vs overall — hook ने दर्शक पकड़ा या नहीं।</p>
    <div class="tablewrap"><table><tr><th>Video</th><th>Score</th><th>Retention</th><th>CTR</th><th>Velocity</th><th>Verdict</th></tr>${hooks.map((v) => { const h = v.hook || {}; const b = h.breakdown || {};
      return `<tr><td><a href="${esc(v.url)}" target="_blank" rel="noopener">${esc(v.title)}</a><div class="small muted">${n(v.views)} views · ${v.published_at ? new Date(v.published_at).toLocaleDateString("hi-IN") : ""}</div></td><td>${hookBadge(h.score)}</td><td class="small">${b.retention}/40 <span class="muted">(ratio ${b.hook_ratio})</span></td><td class="small">${b.ctr}/30 <span class="muted">(${b.ctr_pct}%)</span></td><td class="small">${b.velocity}/30 <span class="muted">(${n(b.views_per_day)}/day)</span></td><td class="small">${esc(h.verdict)}</td></tr>`; }).join("")}</table></div></div>` : "";
  // Comment queue
  const commentSec = canEdit ? `<div class="section"><h2>Comment Reply Queue</h2><p class="small muted">Video का URL डालें — top comments लाकर AI reply draft बनाएँगे।</p>
    <div class="row" style="gap:.5rem"><input id="cp-vid-title" placeholder="Video title" style="flex:1"><button class="btn primary" id="cp-comment-btn">Comments लाएँ</button></div>
    <div class="small muted" style="margin-top:.3rem">नीचे comments paste करें (एक per line: author | comment text)</div>
    <textarea id="cp-comments" rows="4" placeholder="राहुल | बहुत अच्छा video&#10;प्रिया | कब आएगा अगला part?" style="width:100%;margin-top:.4rem"></textarea>
    <button class="btn small" id="cp-draft-btn" style="margin-top:.4rem">AI Reply Drafts बनाएँ</button>
    <div id="cp-drafts"></div></div>` : "";
  return `<div class="pghead"><div><h1>Channel Copilot</h1><p class="muted">Hook score analysis, weekly audit और comment reply queue — channel growth का AI साथी।</p></div>
    ${canEdit ? `<button class="btn primary" id="cp-audit-btn">Audit चलाएँ</button>` : ""}</div>
    ${auditCard}${postingCard}${hooksTable}${commentSec}`;
}
function bindCopilot() {
  const ab = $("#cp-audit-btn"); if (ab) ab.onclick = async () => { ab.disabled = true; ab.textContent = "Audit चल रहा है…"; try { S.copilotAudit = await api("GET", `/copilot/audit?channel=${S.channel}`); S.copilotHooks = await api("GET", `/copilot/hooks?channel=${S.channel}`); } catch (e) { toast(e.message); } render(); };
  const db2 = $("#cp-draft-btn"); if (db2) db2.onclick = async () => {
    const title = ($("#cp-vid-title") || {}).value || ""; const raw = ($("#cp-comments") || {}).value || "";
    const comments = raw.split("\n").filter(Boolean).map((l, i) => { const [a, ...t] = l.split("|"); return { id: "c" + i, author: (a || "").trim(), text: (t.join("|") || "").trim(), likes: 0 }; }).filter((c) => c.text);
    if (!comments.length) { toast("कम से कम एक comment डालें"); return; }
    db2.disabled = true; db2.textContent = "AI सोच रहा है…";
    try { const r = await api("POST", "/copilot/comment-drafts", { video_title: title, comments, channel_id: S.channel });
      const el = $("#cp-drafts"); if (el) el.innerHTML = `<div class="tablewrap" style="margin-top:.5rem"><table><tr><th>Comment</th><th>Draft Reply</th><th></th></tr>${(r.drafts || []).map((d) => { const c = comments.find((x) => x.id === d.comment_id) || {}; return `<tr><td><b>${esc(c.author)}</b>: ${esc(c.text)}</td><td><textarea class="cp-reply" data-cid="${esc(d.comment_id)}" rows="2" style="width:100%;min-width:200px">${esc(d.draft)}</textarea></td><td><button class="btn small cp-copy" data-cid="${esc(d.comment_id)}">Copy</button></td></tr>`; }).join("")}</table></div>`;
      $$(".cp-copy").forEach((b) => (b.onclick = () => { const ta = $(`.cp-reply[data-cid="${b.dataset.cid}"]`); if (ta) { navigator.clipboard.writeText(ta.value).then(() => toast("Reply copy हो गया")).catch(() => toast("Copy नहीं हुआ")); } }));
    } catch (e) { toast(e.message); } db2.disabled = false; db2.textContent = "AI Reply Drafts बनाएँ";
  };
}

function dashboardView() {
  const d = S.dash || {}; const p = d.projects || {}; const pub = d.publishes || {}; const ren = d.renders || {}; const st = d.storage || {};
  const n = (x) => (x || 0).toLocaleString("en-IN");
  const gb = (b) => b >= 1073741824 ? (b / 1073741824).toFixed(1) + " GB" : b >= 1048576 ? (b / 1048576).toFixed(1) + " MB" : b >= 1024 ? (b / 1024).toFixed(0) + " KB" : (b || 0) + " B";
  const statusCards = Object.entries(p.by_status || {}).map(([s, c]) => `<span class="pill">${esc(s)} <b>${c}</b></span>`).join(" ");
  const platCards = Object.entries(pub.by_platform || {}).map(([pl, c]) => `<span class="pill">${esc(pl)} <b>${c}</b></span>`).join(" ");
  // weekly publish trend — inline SVG bar chart
  const wk = d.weekly || []; const wMax = Math.max(1, ...wk.map((w) => w.count));
  const weekChart = wk.length > 1 ? `<div class="section"><h2>Weekly Publish Trend</h2><div class="dash-bars">${wk.map((w) => `<div class="dash-bar" title="${esc(w.week)}: ${w.count}"><div class="dash-bar-fill" style="height:${Math.max(4, w.count / wMax * 100).toFixed(0)}%"></div><span class="small muted">${esc((w.week || "").replace(/^\d{4}-W/, "W"))}</span></div>`).join("")}</div></div>` : "";
  // top templates
  const tpls = d.templates || [];
  const tplSec = tpls.length ? `<div class="section"><h2>Top Templates</h2><div class="tablewrap"><table><tr><th>Template</th><th>Uses</th></tr>${tpls.map((t) => `<tr><td>${esc(t.template_id)}</td><td><b>${t.count}</b></td></tr>`).join("")}</table></div></div>` : "";
  // recent activity
  const recent = d.recent || [];
  const recentSec = recent.length ? `<div class="section"><h2>Recent Activity</h2><div class="tablewrap"><table><tr><th>Project</th><th>Kind</th><th>Status</th><th>Finished</th></tr>${recent.map((r) => `<tr><td>${esc(r.title)}</td><td>${esc(r.kind)}</td><td><span class="pill ${r.status === "done" ? "" : "err"}">${esc(r.status)}</span></td><td class="small muted">${r.finished_at ? relTime(r.finished_at) : ""}</td></tr>`).join("")}</table></div></div>` : "";
  return `<div class="pghead"><div><h1>Dashboard</h1><p class="muted">Workspace performance at a glance — projects, publishes, renders, storage।</p></div><button class="btn small" id="dash-refresh">Refresh</button></div>
    <div class="stats2"><div class="stat"><b>${n(p.total)}</b><span>Projects</span></div><div class="stat"><b>${n(pub.total)}</b><span>Published</span></div><div class="stat"><b>${n(ren.done)}</b><span>Renders Done</span></div><div class="stat"><b style="color:#ef4444">${n(ren.failed)}</b><span>Failed</span></div><div class="stat"><b>${gb(st.total_bytes)}</b><span>Storage</span></div></div>
    ${statusCards ? `<div class="section"><h2>Projects by Status</h2><div style="display:flex;flex-wrap:wrap;gap:.4rem">${statusCards}</div></div>` : ""}
    ${platCards ? `<div class="section"><h2>Publishes by Platform</h2><div style="display:flex;flex-wrap:wrap;gap:.4rem">${platCards}</div></div>` : ""}
    ${weekChart}${tplSec}
    <div class="section"><h2>Storage Breakdown</h2><div class="stats2"><div class="stat"><b>${gb(st.assets_bytes)}</b><span>Assets</span></div><div class="stat"><b>${gb(st.library_bytes)}</b><span>Library</span></div></div></div>
    ${recentSec}`;
}
function bindDashboard() {
  const r = $("#dash-refresh"); if (r) r.onclick = async () => { r.disabled = true; r.textContent = "ला रहे हैं…"; try { S.dash = await api("GET", `/dashboard?channel=${S.channel}`); } catch (e) { toast(e.message); } render(); };
}

function analyticsView() {
  const a = S.analytics || { videos: [], learn: {} }; const L = a.learn || {}; const canEdit = S.user.role !== "viewer";
  const n = (x) => (x || 0).toLocaleString("en-IN");
  const rec = L.recommend || {}; const recLabels = { caption_style: "caption style", hook: "hook", zoom: "auto zoom", look: "look", length: "लंबाई", music: "music", weekday: "दिन", hour: "समय" };
  // retention (YouTube Analytics): inline SVG curve + marker at the biggest drop
  const ret = a.videos.filter((v) => v.platform === "youtube" && v.yta);
  const pctf = (x, d = 0) => (x == null || x === "" ? "—" : (+x).toFixed(d) + "%");
  const curve = (y) => { const pts = (y.retention || []).filter((p) => p && p[1] != null); if (pts.length < 2) return `<span class="small muted">Curve अभी नहीं</span>`;
    const top = Math.max(1, Math.min(1.5, Math.max(...pts.map((p) => +p[1])))); const Y = (v) => (36 - Math.min(+v, top) / top * 32).toFixed(1);
    const line = pts.map((p) => `${(p[0] * 100).toFixed(1)},${Y(p[1])}`).join(" "); const d = y.drop;
    const near = d ? pts.reduce((b, p) => (Math.abs(p[0] - d.at) < Math.abs(b[0] - d.at) ? p : b), pts[0]) : null;
    return `<svg viewBox="0 0 100 40" preserveAspectRatio="none" width="180" height="44" role="img" aria-label="audience retention" style="display:block;overflow:visible"><line x1="0" x2="100" y1="${Y(Math.min(1, top))}" y2="${Y(Math.min(1, top))}" stroke="var(--line)" stroke-width=".6" vector-effect="non-scaling-stroke"/><polyline points="${line}" fill="none" stroke="var(--amber)" stroke-width="1.6" vector-effect="non-scaling-stroke"/>${near ? `<line x1="${(d.at * 100).toFixed(1)}" x2="${(d.at * 100).toFixed(1)}" y1="2" y2="38" stroke="var(--rose)" stroke-width="1" stroke-dasharray="2 2" vector-effect="non-scaling-stroke"/><circle cx="${(near[0] * 100).toFixed(1)}" cy="${Y(near[1])}" r="2.4" fill="var(--rose)"><title>${esc(d.hint || "")}</title></circle>` : ""}</svg>`; };
  const retSec = ret.length ? `<div class="section"><h2>Retention — लोग कहाँ छोड़ते हैं</h2><p class="small muted">YouTube Analytics से (हर 6 घंटे में अधिकतम एक बार, रोज़ अपने-आप)। लाल निशान = सबसे बड़ी गिरावट।</p>
    ${(L.notes || []).length ? `<div class="note">${L.notes.map((t) => `• ${esc(t)}`).join("<br>")}</div>` : ""}
    <div class="tablewrap"><table><tr><th>Video</th><th>औसत % देखा</th><th>औसत समय</th><th>CTR</th><th>retention</th></tr>${ret.map((v) => { const y = v.yta; const m = y.metrics || {}; const avd = m.averageViewDuration;
      return `<tr><td><a href="${v.url}" target="_blank" rel="noopener">${esc(v.title)}</a>${y.error ? `<br><span class="small err">${esc(y.error)}</span>` : ""}</td><td><b>${pctf(m.averageViewPercentage)}</b></td><td class="small">${avd != null ? `${Math.floor(avd / 60)}:${String(Math.round(avd % 60)).padStart(2, "0")}` : "—"}</td><td class="small">${m.impressionClickThroughRate != null ? pctf(m.impressionClickThroughRate, 1) : `<span class="muted" title="API ने CTR नहीं दिया — Studio में देखें">—</span>`}</td><td>${curve(y)}${y.drop ? `<div class="small">${esc(y.drop.hint)}</div>` : ""}</td></tr>`; }).join("")}</table></div></div>` : "";
  // platform filter
  const plats = [...new Set(a.videos.map((v) => v.platform))].sort();
  const fPlat = S.anFilter || "all";
  const filtered = fPlat === "all" ? a.videos : a.videos.filter((v) => v.platform === fPlat);
  const platFilter = plats.length > 1 ? `<div style="display:flex;gap:.4rem;flex-wrap:wrap;margin-bottom:.6rem"><button class="btn small ${fPlat === "all" ? "primary" : ""}" data-anf="all">सभी</button>${plats.map((p) => `<button class="btn small ${fPlat === p ? "primary" : ""}" data-anf="${esc(p)}">${esc(p)}</button>`).join("")}</div>` : "";
  // date range
  const dates = filtered.filter((v) => v.published_at).map((v) => v.published_at).sort();
  const dateRange = dates.length >= 2 ? `<span class="small muted" style="margin-left:.5rem">${new Date(dates[0]).toLocaleDateString("hi-IN")} — ${new Date(dates[dates.length - 1]).toLocaleDateString("hi-IN")}</span>` : "";
  // summary stats
  const tv = filtered.reduce((s, v) => s + (v.views || 0), 0); const tl = filtered.reduce((s, v) => s + (v.likes || 0), 0);
  const tc = filtered.reduce((s, v) => s + (v.comments || 0), 0); const ts = filtered.reduce((s, v) => s + (v.shares || 0), 0);
  const eng = tv > 0 ? ((tl + tc + ts) / tv * 100).toFixed(1) : "0.0";
  const sumCards = filtered.length ? `<div class="stats2"><div class="stat"><b>${n(filtered.length)}</b><span>Videos</span></div><div class="stat"><b>${n(tv)}</b><span>Views</span></div><div class="stat"><b>${n(tl)}</b><span>Likes</span></div><div class="stat"><b>${n(tc)}</b><span>Comments</span></div><div class="stat"><b>${n(ts)}</b><span>Shares</span></div><div class="stat"><b>${eng}%</b><span>Engagement</span></div></div>` : "";
  return `<div class="pghead"><div><h1>Analytics</h1><p class="muted">Published videos का हाल और उनसे सीख: कौन-सा style, hook और लंबाई ज़्यादा चलती है (index 1.0 = औसत)।</p></div><div style="display:flex;gap:.5rem">${canEdit ? `<button class="btn small" id="an-refresh">Stats ताज़ा करें</button>` : ""}<button class="btn small" id="an-csv" title="CSV Export">⬇ CSV</button></div></div>
    ${sumCards}
    ${Object.keys(rec).length ? `<div class="note"><b>सीख:</b> ${Object.entries(rec).map(([k, v]) => `${recLabels[k] || k} → <b>${esc(v)}</b>`).join(" · ")}
      ${S.user.role === "admin" ? `<br><button class="btn small primary" id="an-apply" style="margin-top:.5rem">नए projects के लिए यही default बनाएँ</button>` : ""}
      ${a.defaults && Object.keys(a.defaults).length ? `<span class="small muted" style="margin-left:.5rem">अभी default: ${esc(JSON.stringify(a.defaults))}</span>` : ""}</div>` : `<p class="small muted">${L.note || "अभी सीखने के लिए data कम है।"}</p>`}
    ${Object.keys(L.dimensions || {}).length ? `<div class="section"><h2>क्या काम कर रहा है</h2><div class="dims">${Object.entries(L.dimensions).map(([k, d]) => `<div class="dim"><b>${esc(d.label)}</b>${Object.entries(d.groups).sort((x, y) => y[1].index - x[1].index).map(([g, v]) => `<div class="bar"><span>${esc(g)} <i class="muted">(${v.n})</i></span><div class="progress"><i style="width:${Math.min(100, v.index * 50).toFixed(0)}%"></i></div><b>${v.index.toFixed(2)}</b></div>`).join("")}</div>`).join("")}</div></div>` : ""}
    ${retSec}
    <div class="section"><h2>Published videos <em class="cnt">${filtered.length}</em>${dateRange}</h2>${platFilter}${filtered.length ? `<div class="tablewrap"><table><tr><th>Video</th><th>Platform</th><th>Views</th><th>Likes</th><th>Comments</th><th>Shares</th><th>Style</th><th>Published</th></tr>${filtered.map((v) => `<tr><td><a href="${v.url}" target="_blank" rel="noopener">${esc(v.title)}</a> <span class="small muted">${esc(v.label || "")}</span></td><td><span class="plat ${esc(v.platform)}">${esc(v.platform)}</span></td><td>${n(v.views)}</td><td>${n(v.likes)}</td><td>${n(v.comments)}</td><td>${n(v.shares)}</td><td class="small">${esc(v.features?.caption_style || "")}${v.features?.hook === "yes" ? " · hook" : ""} · ${esc(v.features?.length || "")}</td><td class="small muted">${v.published_at ? new Date(v.published_at).toLocaleDateString("hi-IN") : ""}${v.fetched_at ? "" : " · stats बाकी"}</td></tr>`).join("")}</table></div>` : `<p class="muted">अभी कुछ publish नहीं हुआ। मंज़ूर वीडियो Publish पेज से डालें।</p>`}</div>`;
}
function bindAnalytics() {
  const r = $("#an-refresh"); if (r) r.onclick = async () => { r.disabled = true; r.textContent = "ला रहे हैं…"; try { const x = await api("POST", "/analytics/refresh"); toast(`${x.updated} videos के stats अपडेट हुए${(x.errors || []).length ? " — " + x.errors.join("; ") : ""}`); } catch (e) { toast(e.message); } load().then(render); };
  const ap = $("#an-apply"); if (ap) ap.onclick = async () => { const x = await api("POST", `/analytics/apply?channel=${S.channel}`); toast("नए projects के defaults बदल दिए"); load().then(render); };
  // platform filter buttons
  $$("[data-anf]").forEach((b) => (b.onclick = () => { S.anFilter = b.dataset.anf; render(); }));
  // CSV export
  const csv = $("#an-csv"); if (csv) csv.onclick = () => { const a = S.analytics || { videos: [] }; const vids = (S.anFilter && S.anFilter !== "all") ? a.videos.filter((v) => v.platform === S.anFilter) : a.videos;
    if (!vids.length) { toast("Export के लिए data नहीं है"); return; }
    const hdr = "Title,Platform,Views,Likes,Comments,Shares,Published"; const rows = vids.map((v) => [v.title, v.platform, v.views || 0, v.likes || 0, v.comments || 0, v.shares || 0, v.published_at || ""].map((c) => `"${String(c).replace(/"/g, '""')}"`).join(","));
    const blob = new Blob([hdr + "\n" + rows.join("\n")], { type: "text/csv" }); const u = URL.createObjectURL(blob); const link = document.createElement("a"); link.href = u; link.download = "vividora-analytics.csv"; link.click(); URL.revokeObjectURL(u); toast("CSV download हो गया"); };
}

// ---------- thumbnails: pick a project ----------
// ---------- Template studio: gallery, fill form, bulk, trend research ----------
const TPL_FMT_ICON = { yt: "▭", vertical: "▯", story: "▯", wa: "▯", square: "▢", portrait: "▯", fb: "▭", custom: "⬚" };
function templatesView() {
  const d = S.tpls || { templates: [], formats: {}, industries: {}, fields: {} }; const f = S.tplFilter || (S.tplFilter = {}); const canEdit = S.user.role !== "viewer";
  const tab = S.tplTab || "gallery";
  const list = d.templates.filter((t) => !f.q || (t.name + " " + (t.tags || []).join(" ")).toLowerCase().includes(f.q.toLowerCase()));
  const card = (t) => `<div class="tplcard" data-tid="${esc(t.id)}">
      <a class="tplpv ${t.format}" href="#/templates/${esc(t.id)}" title="खोलें">${t.preview_url ? `<img src="${t.preview_url}" loading="lazy" alt="">` : `<i class="tplph" style="background:${tplSwatch(t)}"><b>${esc((t.settings?.text || "").replace(/[*_{}]/g, "").slice(0, 28) || t.name)}</b></i>`}</a>
      <div class="tplmeta"><b>${esc(t.name)}</b><span class="small muted">${TPL_FMT_ICON[t.format] || ""} ${esc(d.formats[t.format]?.label || t.format)}${t.industry ? ` · ${esc(d.industries[t.industry] || t.industry)}` : ""}${t.builtin ? " · built-in" : ""}</span></div>
      <div class="row tplacts"><a class="btn small" href="#/templates/${esc(t.id)}">✎ खोलें</a>${(t.fields || []).length ? `<button class="btn small primary" data-tfill="${esc(t.id)}">✍ भरें</button>` : ""}${canEdit ? `<button class="btn small quiet" data-tcopy="${esc(t.id)}" title="copy बनाएँ">⧉</button>${t.builtin ? "" : `<button class="btn small quiet danger" data-tdel="${esc(t.id)}" title="हटाएँ">🗑</button>`}` : ""}</div></div>`;
  return `<div class="pghead"><div><h1>Templates</h1><p class="muted small">Thumbnails, posts, stories, ads — एक design हर format में। Built-in industry ad templates को form से भरें, 3 variations लें या CSV से bulk बनाएँ।</p></div>
      ${canEdit ? `<span class="row"><select id="tpl-newfmt" class="small">${Object.entries(d.formats).map(([k, v]) => `<option value="${k}" ${k === "square" ? "selected" : ""}>${esc(v.label)}</option>`).join("")}</select><button class="btn primary" id="tpl-new">+ नया template</button></span>` : ""}</div>
    <div class="libtabs"><button class="${tab === "gallery" ? "on" : ""}" data-ttab="gallery">Gallery (${d.templates.length})</button><button class="${tab === "trends" ? "on" : ""}" data-ttab="trends">📈 Trend research</button></div>
    ${tab === "trends" ? trendTplView() : `<div class="libbar"><input id="tpl-q" placeholder="खोजें — clinic, sale, admission…" value="${esc(f.q || "")}">
      <select id="tpl-fmt"><option value="">सभी formats</option>${Object.entries(d.formats).map(([k, v]) => `<option value="${k}" ${f.format === k ? "selected" : ""}>${esc(v.label)}</option>`).join("")}</select>
      <select id="tpl-ind"><option value="">सभी industries</option>${Object.entries(d.industries).map(([k, v]) => `<option value="${k}" ${f.industry === k ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>
      <label class="chk small"><input type="checkbox" id="tpl-mine" ${f.mine ? "checked" : ""}> सिर्फ़ मेरे</label></div>
    <div class="tplgrid2">${list.map(card).join("") || `<p class="muted">कुछ नहीं मिला — filter बदलें या “+ नया template”।</p>`}</div>
    <div id="tpl-modal"></div>`}`;
}
function tplSwatch(t) { const bg = t.settings?.bg || {}; return bg.type === "gradient" ? `linear-gradient(${(bg.angle ?? 90) + 90}deg, ${bg.color || "#223"}, ${bg.color2 || "#446"})` : bg.type === "solid" ? (bg.color || "#223") : "linear-gradient(135deg,#1f2633,#3b4660)"; }
function trendTplView() {
  const tr = S.trendTpl; const canEdit = S.user.role !== "viewer";
  if (!tr) return `<p class="muted small">लोड हो रहा…</p>`;
  const rp = tr.report || {};
  return `<div class="box"><div class="row between"><div><b>Niche के winning thumbnails का अध्ययन</b><p class="small muted">YouTube Data API से आपके niche की top videos के thumbnails नापे जाते हैं (text कहाँ, चेहरा, रंग, contrast)। Image copy नहीं होती — सिर्फ़ नाप और link। “original template बनाओ” उसी style का नया design बनाता है।</p></div>
      ${canEdit ? `<span class="row"><input id="tr-q" placeholder="queries (comma से अलग) — खाली = channel radar की" style="min-width:260px"><button class="btn primary" id="tr-refresh">⟳ Refresh</button></span>` : ""}</div>
      ${rp.count ? `<div class="stats2 small"><div class="stat"><b>${rp.count}</b><span>thumbnails</span></div><div class="stat"><b>${Math.round(rp.face_share * 100)}%</b><span>चेहरे के साथ</span></div><div class="stat"><b>${Math.round(rp.text_area_avg * 100)}%</b><span>text/busy area</span></div><div class="stat"><b>${rp.text_side}/${rp.text_band}</b><span>text कहाँ</span></div><div class="stat"><b>${Math.round(rp.warm_share * 100)}%</b><span>warm रंग</span></div><div class="stat"><span class="row">${(rp.top_colors || []).map((c) => `<i style="display:inline-block;width:18px;height:18px;border-radius:4px;background:${c}" title="${c}"></i>`).join("")}</span><span>top रंग</span></div></div>` : `<p class="small muted">अभी कोई entry नहीं — Refresh दबाएँ (YT_API_KEY चाहिए)।</p>`}
      <p class="small muted">${esc(tr.licence || "")}</p></div>
    ${(tr.entries || []).length ? `<table class="tbl small trtbl"><thead><tr><th>Video</th><th>नाप</th><th>Status</th><th>Note</th><th></th></tr></thead><tbody>${tr.entries.map((e) => { const st = e.stats || {}; return `<tr>
      <td><a href="${esc(e.source_url)}" target="_blank" rel="noopener">${esc(e.title || e.video_id)}</a><div class="muted">${esc(e.channel || "")} · ${esc((e.fetched_at || "").slice(0, 10))}${st.views_per_day ? ` · ${st.views_per_day}/दिन` : ""}</div></td>
      <td>${st.face ? "🙂 चेहरा" : "— चेहरा नहीं"} · text ${esc(st.text_side || "")}/${esc(st.text_band || "")} · ${Math.round((st.text_area || 0) * 100)}% busy · contrast ${st.contrast}<div class="row">${(st.colors || []).map((c) => `<i style="display:inline-block;width:14px;height:14px;border-radius:3px;background:${c}"></i>`).join("")}</div></td>
      <td><select data-trst="${e.id}" ${canEdit ? "" : "disabled"}>${tr.statuses.map((x) => `<option ${e.status === x ? "selected" : ""}>${x}</option>`).join("")}</select></td>
      <td><input data-trnote="${e.id}" value="${esc(e.note || "")}" placeholder="note" ${canEdit ? "" : "disabled"}></td>
      <td>${e.template_id ? `<a class="btn small" href="#/templates/${e.template_id}">template खोलें</a>` : canEdit ? `<button class="btn small primary" data-trmake="${e.id}">✨ original template बनाओ</button>` : ""}</td></tr>`; }).join("")}</tbody></table>` : ""}`;
}
function bindTemplates() {
  const f = S.tplFilter || (S.tplFilter = {}); const canEdit = S.user.role !== "viewer";
  $$("[data-ttab]").forEach((b) => (b.onclick = () => { S.tplTab = b.dataset.ttab; load().then(render); }));
  const q = $("#tpl-q"); if (q) q.oninput = () => { f.q = q.value; $(".tplgrid2").innerHTML = ""; render(); const q2 = $("#tpl-q"); if (q2) { q2.focus(); q2.setSelectionRange(q2.value.length, q2.value.length); } };
  const fm = $("#tpl-fmt"); if (fm) fm.onchange = () => { f.format = fm.value; load().then(render); };
  const ind = $("#tpl-ind"); if (ind) ind.onchange = () => { f.industry = ind.value; load().then(render); };
  const mine = $("#tpl-mine"); if (mine) mine.onchange = () => { f.mine = mine.checked ? "1" : ""; load().then(render); };
  const nw = $("#tpl-new"); if (nw) nw.onclick = async () => { const size = $("#tpl-newfmt").value; try { const r = await api("POST", "/templates", { name: "नया template", settings: { template: "headline", size, no_person: true, text: "आपका *text* यहाँ", bg: { type: "gradient", color: "#1F2633", color2: "#3B4660", angle: 120 }, cutout: false, stickers: [] } }); go(`/templates/${r.id}`); } catch (e) { toast(e.message); } };
  $$("[data-tcopy]").forEach((b) => (b.onclick = async () => { try { const r = await api("POST", `/templates/${b.dataset.tcopy}/duplicate`, {}); toast("copy बनी"); go(`/templates/${r.id}`); } catch (e) { toast(e.message); } }));
  $$("[data-tdel]").forEach((b) => (b.onclick = async () => { if (!confirm("यह template हटाएँ?")) return; try { await api("DELETE", `/templates/${b.dataset.tdel}`); await load(); render(); } catch (e) { toast(e.message); } }));
  $$("[data-tfill]").forEach((b) => (b.onclick = () => openFill(b.dataset.tfill)));
  // trend research
  const tr = $("#tr-refresh"); if (tr) tr.onclick = async () => { tr.disabled = true; tr.textContent = "ढूँढ रहा…"; try { const qs = ($("#tr-q").value || "").split(",").map((x) => x.trim()).filter(Boolean); const r = await api("POST", "/trends/templates/refresh", { queries: qs, channel_id: S.channel }); toast(r.error ? r.error : `${r.added} नई entries (${r.seen} देखीं, ${r.duplicates || 0} duplicate)`); await load(); render(); } catch (e) { toast(e.message); tr.disabled = false; tr.textContent = "⟳ Refresh"; } };
  $$("[data-trst]").forEach((sel) => (sel.onchange = () => api("PATCH", `/trends/templates/${sel.dataset.trst}`, { status: sel.value }).then(() => toast("status: " + sel.value)).catch((e) => toast(e.message))));
  $$("[data-trnote]").forEach((i) => (i.onchange = () => api("PATCH", `/trends/templates/${i.dataset.trnote}`, { note: i.value }).catch((e) => toast(e.message))));
  $$("[data-trmake]").forEach((b) => (b.onclick = async () => { b.disabled = true; try { const r = await api("POST", `/trends/templates/${b.dataset.trmake}/make`, {}); toast("original template बना"); go(`/templates/${r.id}`); } catch (e) { toast(e.message); b.disabled = false; } }));
  if (!canEdit) return;
}
async function openFill(tid) {
  const d = S.tpls; const t = d.templates.find((x) => x.id === tid); if (!t) return;
  const host = $("#tpl-modal"); const lib = (S.lib && S.lib.length ? S.lib : await api("GET", "/library").catch(() => [])); S.lib = lib;
  const imgs = lib.filter((x) => ["image", "logo", "sticker", "frame"].includes(x.kind) && (x.mime || "").startsWith("image/"));
  const fields = (t.fields || []).filter((k) => k !== "product"); const hasProduct = (t.fields || []).includes("product");
  const st = { fields: Object.fromEntries(fields.map((k) => [k, (t.defaults || {})[k] || ""])), product: "", results: [], to: "" };
  const paint = () => {
    host.innerHTML = `<div class="ed-modal" id="fill-modal"><div class="modal"><div class="row between"><h2>${esc(t.name)} — भरें</h2><button class="ibtn" id="fill-x">✕</button></div>
      <div class="irow fillform">${fields.map((k) => `<div class="ifield"><label>${esc(d.fields[k] || k)}</label>${k === "offer" || k === "address" ? `<textarea data-ff="${k}" rows="2">${esc(st.fields[k])}</textarea>` : `<input data-ff="${k}" value="${esc(st.fields[k])}">`}</div>`).join("")}
        ${hasProduct ? `<div class="ifield"><label>Product / logo image (library)</label><select data-ff="product"><option value="">— कोई नहीं —</option>${imgs.map((x) => `<option value="${x.id}" ${st.product === x.id ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select></div>` : ""}
        <div class="ifield"><label>Format</label><select id="fill-to"><option value="">template जैसा (${esc(d.formats[t.format]?.label || t.format)})</option>${Object.entries(d.formats).filter(([k]) => k !== "custom").map(([k, v]) => `<option value="${k}" ${st.to === k ? "selected" : ""}>${esc(v.label)}</option>`).join("")}</select></div></div>
      <p class="small muted">*शब्द* = highlight रंग। Offer में Enter = नई लाइन।</p>
      <div class="row"><button class="btn primary" id="fill-prev">👁 Preview</button><button class="btn" id="fill-var">✨ 3 variations</button><button class="btn quiet" id="fill-edit">✎ Studio में खोलें</button></div>
      <div class="fillres" id="fill-res">${st.results.map((r, i) => `<div class="fillcard"><img src="${r.url}" alt=""><div class="row"><a class="btn small" href="${r.url}" download="${esc(t.id)}-${i + 1}.png">⬇ PNG</a><button class="btn small quiet" data-fsave="${i}">💾 मेरा template</button></div></div>`).join("")}</div>
      <h3>Bulk (CSV)</h3><p class="small muted">पहली पंक्ति column नाम: ${fields.map((k) => `<code>${k}</code>`).join(", ")} — हर पंक्ति से एक PNG, सब एक zip में।</p>
      <div class="row"><textarea id="fill-csv" rows="4" style="flex:1" placeholder="business,offer,phone\nराम किराना,20% छूट,9000000001"></textarea></div>
      <div class="row" style="margin-top:.4rem"><label class="btn small">⬆ CSV file<input type="file" id="fill-csvf" accept=".csv,text/csv" hidden></label><button class="btn small primary" id="fill-bulk">⬇ Zip बनाएँ</button><span class="small muted" id="fill-bulkmsg"></span></div></div></div>`;
    $("#fill-x").onclick = () => { host.innerHTML = ""; st.results.forEach((r) => URL.revokeObjectURL(r.url)); };
    $$("[data-ff]", host).forEach((i) => (i.oninput = i.onchange = () => { if (i.dataset.ff === "product") st.product = i.value; else st.fields[i.dataset.ff] = i.value; }));
    $("#fill-to").onchange = (e) => { st.to = e.target.value; };
    const filled = async (n) => { const r = await api("POST", `/templates/${t.id}/fill`, { fields: { ...st.fields, product: st.product }, variations: n }); let out = r.settings; if (st.to) out = await Promise.all(out.map((x) => api("POST", "/templates/adapt", { settings: x, to: st.to }).then((a) => a.settings))); return out; };
    const renderAll = async (n) => { const b = n ? $("#fill-var") : $("#fill-prev"); b.disabled = true; const old = b.textContent; b.textContent = "बन रहा…";
      try { const sets = await filled(n); st.results.forEach((r) => URL.revokeObjectURL(r.url)); st.results = [];
        for (const sset of sets) { const res = await fetch("/api/templates/render", { method: "POST", headers: { authorization: "Bearer " + S.token, "content-type": "application/json" }, body: JSON.stringify({ settings: sset, fmt: "png" }) }); if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || res.statusText); st.results.push({ url: URL.createObjectURL(await res.blob()), settings: sset }); }
        paint(); } catch (e) { toast(e.message); b.disabled = false; b.textContent = old; } };
    $("#fill-prev").onclick = () => renderAll(0); $("#fill-var").onclick = () => renderAll(3);
    $("#fill-edit").onclick = async () => { try { const sets = await filled(0); const r = await api("POST", "/templates", { name: `${t.name} — ${st.fields.business || "भरा हुआ"}`, settings: sets[0], industry: t.industry, tags: t.tags, source: "fill:" + t.id }); go(`/templates/${r.id}`); } catch (e) { toast(e.message); } };
    $$("[data-fsave]", host).forEach((b) => (b.onclick = async () => { const r = st.results[+b.dataset.fsave]; try { const x = await api("POST", "/templates", { name: `${t.name} — ${st.fields.business || "variant"} ${+b.dataset.fsave + 1}`, settings: r.settings, industry: t.industry, tags: t.tags, source: "fill:" + t.id }); toast("template save हुआ"); go(`/templates/${x.id}`); } catch (e) { toast(e.message); } }));
    $("#fill-csvf").onchange = async (e) => { const f = e.target.files[0]; if (f) $("#fill-csv").value = await f.text(); };
    $("#fill-bulk").onclick = async () => { const csv = $("#fill-csv").value.trim(); if (!csv) return toast("CSV लिखें या file चुनें"); const m = $("#fill-bulkmsg"); m.textContent = "बन रहा… (हर पंक्ति ~1 s)";
      try { const res = await fetch(`/api/templates/${t.id}/bulk`, { method: "POST", headers: { authorization: "Bearer " + S.token, "content-type": "application/json" }, body: JSON.stringify({ csv, fmt: "png", to: st.to || null }) }); if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || res.statusText);
        const u = URL.createObjectURL(await res.blob()); const a = document.createElement("a"); a.href = u; a.download = `${t.id}_bulk.zip`; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 5000); m.textContent = "zip download हुआ ✓"; }
      catch (e) { m.textContent = ""; toast(e.message); } };
  };
  paint();
}

function thumbsPickView() {
  const list = S.projects.filter((p) => p.status !== "uploading");
  return `<div class="pghead"><div><h1>Thumbnails</h1><p class="muted small">किस वीडियो का thumbnail बनाएँ? Publish के समय ★ वाला thumbnail लगता है।</p></div></div>
    <div class="thfeat">${[["◎", "Best frame", "20 frames में से सबसे साफ़ — चेहरा और खुली आँखें"], ["✂", "Person cutout", "Background हटाकर border या glow"], ["अ", "हिंदी text", "सही shaping, *शब्द* लिखकर highlight"], ["AB", "A/B variants", "एक click में 3 अलग thumbnails"]].map(([i, b, s]) => `<div><i>${i}</i><b>${b}</b><span class="small muted">${s}</span></div>`).join("")}</div>
    ${list.length ? `<div class="pgrid2">${list.map((p) => pcard(p, { href: (x) => `#/thumbs/${x.id}`, select: false, hover: false })).join("")}</div>` : `<div class="empty"><p>Thumbnail बनाने के लिए पहले कोई वीडियो upload करें।</p><a class="btn primary" href="#/new">वीडियो upload करें</a></div>`}`;
}

// ---------- publish queue + calendar ----------
function publishView() {
  const pubs = S.pubs || []; const now = new Date().toISOString();
  const upcoming = pubs.filter((p) => ["queued", "running"].includes(p.status) || (p.when && p.when > now));
  const done = pubs.filter((p) => p.status === "done" && !(p.when && p.when > now)); const failed = pubs.filter((p) => p.status === "failed");
  const approved = S.projects.filter((p) => p.status === "approved");
  const tab = S.pubTab;
  const row = (u) => `<li class="pubi"><span class="plat ${u.platform}">${PLAT[u.platform] || u.platform}</span><span class="grow"><a href="#/projects/${u.project_id}"><b>${esc(u.title)}</b></a><span class="small muted">${esc(u.connection_name || "")}${u.privacy ? " · " + esc(u.privacy) : ""}${u.error && u.status === "failed" ? " · " + esc(u.error.slice(0, 120)) : ""}</span></span>
    <span class="small ${u.status === "failed" ? "err" : "muted"}">${u.when ? new Date(u.when).toLocaleString("hi-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : u.status === "done" ? "✓ " + relTime(u.finished_at) : u.status === "failed" ? "✕ असफल" : u.status === "running" ? "Upload हो रहा है…" : "कतार में"}</span>${u.url ? `<a class="btn quiet small" href="${esc(u.url)}" target="_blank" rel="noopener">↗</a>` : ""}</li>`;
  return `<div class="pghead"><div><h1>Publish</h1><p class="muted small">हर upload आपकी मंज़ूरी के बाद ही जाता है। YouTube पर ★ चुना हुआ thumbnail अपने-आप लगता है।</p></div></div>
    <div class="stats2 small4"><div class="stat"><b>${upcoming.length}</b><span>Scheduled या कतार में</span></div><div class="stat"><b>${done.length}</b><span>Published</span></div><div class="stat"><b>${failed.length}</b><span>असफल</span></div><a class="stat" href="#/projects?status=approved"><b>${approved.length}</b><span>मंज़ूर, publish बाकी</span></a></div>
    <div class="libtabs">${[["queue", `कतार (${upcoming.length})`], ["done", `Published (${done.length})`], ["failed", `असफल (${failed.length})`], ["cal", "Calendar"]].map(([k, l]) => `<button data-ptab="${k}" class="${tab === k ? "on" : ""}">${l}</button>`).join("")}</div>
    ${tab === "cal" ? calendarView(pubs) : `<ul class="publist">${(tab === "queue" ? upcoming : tab === "done" ? done : failed).map(row).join("") || `<li class="empty small">यहाँ अभी कुछ नहीं।${tab === "queue" && approved.length ? " नीचे मंज़ूर वीडियो खोलकर Publish करें।" : ""}</li>`}</ul>`}
    ${approved.length ? `<section class="card" style="margin-top:1rem"><div class="card-h"><h2>मंज़ूर — publish के लिए तैयार</h2></div><div class="pgrid2 compact">${approved.slice(0, 8).map((p) => pcard(p, { select: false })).join("")}</div></section>` : ""}`;
}
function calendarView(pubs) {
  const base = new Date(); base.setDate(1); base.setMonth(base.getMonth() + S.calOff);
  const y = base.getFullYear(), m = base.getMonth(); const first = (new Date(y, m, 1).getDay() + 6) % 7; const days = new Date(y, m + 1, 0).getDate();
  const byDay = {};
  for (const p of pubs) { const d = new Date(p.when || p.finished_at || p.created_at); if (d.getFullYear() === y && d.getMonth() === m) (byDay[d.getDate()] = byDay[d.getDate()] || []).push(p); }
  const today = new Date(); const cells = [];
  for (let i = 0; i < first; i++) cells.push(`<div class="cal-c off"></div>`);
  for (let d = 1; d <= days; d++) {
    const isT = today.getFullYear() === y && today.getMonth() === m && today.getDate() === d;
    cells.push(`<div class="cal-c ${isT ? "today" : ""}"><span class="cal-d">${d}</span>${(byDay[d] || []).slice(0, 3).map((p) => `<a class="cal-e ${p.platform} ${p.status}" href="#/projects/${p.project_id}" title="${esc(p.title)}">${esc(p.title)}</a>`).join("")}${(byDay[d] || []).length > 3 ? `<span class="small muted">+${byDay[d].length - 3}</span>` : ""}</div>`);
  }
  return `<div class="cal"><div class="row between"><button class="btn small quiet" data-cal="-1" title="पिछला महीना" aria-label="पिछला महीना">‹</button><b>${base.toLocaleDateString("hi-IN", { month: "long", year: "numeric" })}</b><button class="btn small quiet" data-cal="1" title="अगला महीना" aria-label="अगला महीना">›</button></div>
    <div class="cal-g">${["सोम", "मंगल", "बुध", "गुरु", "शुक्र", "शनि", "रवि"].map((d) => `<div class="cal-h">${d}</div>`).join("")}${cells.join("")}</div>
    <p class="small muted"><span class="plat youtube">YouTube</span> <span class="plat instagram">Instagram</span> <span class="plat facebook">Facebook</span> <span class="plat tiktok">TikTok</span> — scheduled समय, या publish होने का दिन</p></div>`;
}
function bindPublish() {
  $$("[data-ptab]").forEach((b) => (b.onclick = () => { S.pubTab = b.dataset.ptab; render(); }));
  $$("[data-cal]").forEach((b) => (b.onclick = () => { S.calOff += +b.dataset.cal; render(); }));
  bindCards();
}

// ---------- trends ----------
function trendsView() {
  const t = S.trends || { trends: [], setup: {} }; const st = t.setup || {}; const canEdit = S.user.role !== "viewer";
  const src = { google_trends: "Google Trends", yt_popular: "YouTube Top", yt_channel: "आपके देखे channels" };
  const bySrc = {}; for (const r of t.trends) (bySrc[r.source] = bySrc[r.source] || []).push(r);
  return `<div class="pghead"><div><h1>Trends</h1><p class="muted small">${t.fetched_at ? `आख़िरी बार: ${new Date(t.fetched_at).toLocaleString("hi-IN")}` : "अभी trends नहीं लाए गए"} — किसी trend पर “+ Idea” दबाएँ, वह Plan में जुड़ जाएगा।</p></div>${canEdit ? `<button class="btn primary" id="tr-refresh">ताज़ा करें</button>` : ""}</div>
    ${!st.yt_api_key ? `<div class="note small">YouTube Top के लिए <a href="#/api">API & Keys</a> में YT_API_KEY डालें। पसंदीदा channels देखने के लिए WATCH_CHANNELS=UC… सेट करें।</div>` : ""}
    ${radarSection(canEdit)}
    <div class="trcols">${Object.keys(bySrc).length ? Object.entries(bySrc).map(([k, rows]) => `<section class="card"><div class="card-h"><h2>${src[k] || esc(k)}</h2><span class="small muted">${rows.length}</span></div><ul class="trlist2">${rows.slice(0, 25).map((r) => `<li><span class="grow">${r.url ? `<a href="${r.url}" target="_blank" rel="noopener">${esc(r.title)}</a>` : esc(r.title)}<span class="small muted">${r.meta?.traffic ? r.meta.traffic + "+ searches" : r.meta?.views_per_day ? r.meta.views_per_day.toLocaleString("en-IN") + "/day" : r.meta?.views ? r.meta.views.toLocaleString("en-IN") + " views" : ""}${r.meta?.channel ? " · " + esc(r.meta.channel) : ""}</span></span>${canEdit ? `<button class="btn quiet small" data-tidea="${esc(r.title)}">+ Idea</button>` : ""}</li>`).join("")}</ul></section>`).join("") : `<div class="empty"><p>“ताज़ा करें” दबाएँ — Google Trends बिना किसी key के आ जाते हैं।</p></div>`}</div>`;
}
function radarSection(canEdit) {
  const R = S.radar; if (!R) return "";
  const st = R.settings || {}; const admin = S.user.role === "admin"; const dis = admin ? "" : "disabled";
  return `<section class="card radar"><div class="card-h"><h2>Daily radar — आपकी niche में क्या चल रहा है</h2><span class="small muted">${R.last ? "आख़िरी बार: " + relTime(R.last) : "अभी तक नहीं चला"}</span></div>
    <p class="small muted">हर दिन चुने समय पर: आपकी niche की search + पसंदीदा channels → जो वीडियो अपने channel के normal से ${st.outlier_x || 2}× ज़्यादा चल रहे हैं (outliers) → ${st.ideas || 5} ideas → WhatsApp पर छोटा digest। सिर्फ़ सुझाव — बनाना/डालना आपके हाथ में।</p>
    ${!R.has_yt_key ? `<div class="note small">Niche search के लिए <a href="#/api">API & Keys</a> में <b>YT_API_KEY</b> चाहिए (free, Google Cloud)। बिना key के सिर्फ़ Google Trends आएँगे।</div>` : ""}
    <details ${admin && !R.last ? "open" : ""}><summary class="small"><b>Radar settings</b></summary><form id="rd-form" class="row" style="align-items:flex-end;flex-wrap:wrap">
      <label class="chk"><input type="checkbox" name="daily" ${st.daily ? "checked" : ""} ${dis}> रोज़ चलाएँ</label>
      <div class="field"><label>किस समय</label><select name="hour" ${dis}>${Array.from({ length: 24 }, (_, h) => `<option value="${h}" ${+st.hour === h ? "selected" : ""}>${String(h).padStart(2, "0")}:00</option>`).join("")}</select></div>
      <div class="field"><label>Outlier मतलब normal से</label><select name="outlier_x" ${dis}>${[1.5, 2, 3, 5].map((x) => `<option value="${x}" ${+st.outlier_x === x ? "selected" : ""}>${x}×</option>`).join("")}</select></div>
      <div class="field"><label>Ideas</label><select name="ideas" ${dis}>${[3, 5, 8, 10].map((x) => `<option ${+st.ideas === x ? "selected" : ""}>${x}</option>`).join("")}</select></div>
      <div class="field" style="flex:1;min-width:240px"><label>Niche searches (हर line में एक search)</label><textarea name="queries" rows="3" ${dis}>${esc((st.queries || []).join("\n"))}</textarea></div>
      <div class="field" style="flex:1;min-width:240px"><label>नज़र रखने वाले channels (UC… id या @handle, हर line में एक)</label><textarea name="watch" rows="3" ${dis}>${esc((st.watch || []).join("\n"))}</textarea></div>
      ${admin ? `<button class="btn primary">Radar सेव करें</button>` : ""}</form></details>
    ${canEdit ? `<div class="row" style="gap:.5rem;margin:.5rem 0"><button class="btn" id="rd-run">Radar अभी चलाएँ</button><label class="chk small"><input type="checkbox" id="rd-send"> WhatsApp पर भी भेजें</label></div>` : ""}
    <ul class="trlist2">${(R.outliers || []).map((r) => `<li><span class="grow">${r.url ? `<a href="${r.url}" target="_blank" rel="noopener">${esc(r.title)}</a>` : esc(r.title)}<span class="small muted">${r.meta?.views_per_day ? (+r.meta.views_per_day).toLocaleString("en-IN") + "/दिन" : ""}${r.meta?.outlier_x ? ` · <b style="color:var(--amber)">${r.meta.outlier_x}×</b> normal से` : ""}${r.meta?.channel ? " · " + esc(r.meta.channel) : ""}</span></span>${canEdit ? `<button class="btn quiet small" data-tidea="${esc(r.title)}">+ Idea</button>` : ""}</li>`).join("") || `<li class="small muted">अभी कोई outlier नहीं — “Radar अभी चलाएँ” दबाएँ।</li>`}</ul></section>`;
}
function bindTrends() {
  const rdf = $("#rd-form"); if (rdf) rdf.onsubmit = async (e) => { e.preventDefault(); const f = rdf.elements; const lines = (v) => v.split("\n").map((x) => x.trim()).filter(Boolean);
    const body = { channel_id: S.channel, settings: { daily: f.daily.checked, hour: +f.hour.value, outlier_x: +f.outlier_x.value, ideas: +f.ideas.value, queries: lines(f.queries.value), watch: lines(f.watch.value) } };
    try { const r = await api("PUT", "/radar", body); S.radar.settings = r.settings; toast("Radar settings सेव हो गईं"); } catch (err) { toast(err.message); } };
  const rr = $("#rd-run"); if (rr) rr.onclick = async () => { rr.disabled = true; rr.textContent = "Radar चल रहा है… (1–2 मिनट)"; try { const r = await api("POST", "/radar/run", { channel_id: S.channel, send: $("#rd-send")?.checked }); toast(`${(r.outliers || []).length} outliers मिले, ${(r.ideas || []).length} ideas Plan में जुड़े`); } catch (e) { toast(e.message); } load().then(render); };
  const rf = $("#tr-refresh"); if (rf) rf.onclick = async () => { rf.disabled = true; rf.textContent = "ला रहे हैं…"; try { const r = await api("POST", "/trends/refresh"); toast(`${r.count} trends मिले`); } catch (e) { toast(e.message); } load().then(render); };
  $$("[data-tidea]").forEach((b) => (b.onclick = async () => { b.disabled = true; try { await api("POST", "/ideas", { title: b.dataset.tidea, format: "short", source: "trend", channel_id: S.channel }); b.textContent = "✓ Plan में"; toast("Idea जुड़ गया — Plan में उसकी script लिखें"); } catch (e) { toast(e.message); b.disabled = false; } }));
}

// ---------- help ----------
function helpView() {
  const mods = [["rec", "Record", "#/record", "Camera और teleprompter के साथ सीधे browser में record करें; upload अपने-आप होता है।"], ["upload", "Upload", "#/new", "एक या कई clips डालें — टूटे upload वहीं से आगे चलते हैं।"],
    ["music", "Montage", "#/new?type=montage", "बिना आवाज़ वाले clips और music से beat पर कटा reel।"], ["image", "Thumbnails", "#/thumbs", "Best frame, cutout, बड़ा हिंदी text, 13 layouts और A/B variants।"],
    ["film", "Editor", "#/projects", "कट, captions, text, B-roll, music, effects और Shorts — एक जगह।"], ["bulb", "Plan", "#/plan", "Trends से ideas, ideas से script, फिर record।"],
    ["trend", "Trends", "#/trends", "Google Trends, YouTube Top और आपके पसंदीदा channels।"], ["send", "Publish", "#/publish", "YouTube, Instagram, Facebook और TikTok पर — मंज़ूरी के बाद, तय समय पर।"],
    ["chart", "Analytics", "#/analytics", "क्या चल रहा है — style, hook और लंबाई से सीख।"], ["grid", "Dashboard", "#/dashboard", "Projects, publishes, renders, storage — सब stats एक नज़र में।"], ["lib", "Library", "#/library", "Music, SFX, stickers, frames और LUTs — सब licence-safe।"],
    ["tv", "Channels & Brand", "#/settings", "कई channels, brand kit और connections।"], ["gear", "Settings", "#/account", "Password, users और storage की सफ़ाई।"]];
  return `<div class="pghead"><div><h1>📚 सीखें</h1><p class="muted small">हर page और editor के हर tab का तरीका — छोटे कदमों में। किसी भी page पर ऊपर कोने का <b>ⓘ</b> दबाएँ तो उसी page का तरीका खुलता है।</p></div></div>
    ${LRN.learnPageHtml()}
    <div id="help-apps"></div>
    <h2 style="margin:1.6rem 0 .6rem;font-size:1rem;opacity:.8">सारे modules</h2>
    <div class="helpgrid">${mods.map(([i, t, h, d]) => `<a class="hcard" href="${h}">${ic(i)}<b>${t}</b><span class="small muted">${d}</span></a>`).join("")}</div>
    <div class="hcols2"><section class="card"><div class="card-h"><h2>वीडियो कैसे बनता है</h2></div><ol class="steps"><li><b>Record / Upload</b> — Autopilot चालू रखें</li><li><b>जाँच</b> — preview, आवाज़ साफ़, चेहरा tracking</li><li><b>Transcript</b> — हिंदी शब्द-दर-शब्द timing</li><li><b>कट</b> — चुप्पी, अं-आं, दोबारा बोला हुआ</li><li><b>Render</b> — captions, zoom, music, Shorts + 3 thumbnails</li><li><b>मंज़ूरी</b> → <b>Publish</b> (★ thumbnail के साथ)</li></ol></section>
      <section class="card"><div class="card-h"><h2>Tips</h2></div><ul class="hlist">${TIPS.map((t) => `<li>${t}</li>`).join("")}</ul>
        <h3 class="small" style="margin-top:1rem">Editor shortcuts</h3><p class="small muted"><kbd>Space</kbd> play · <kbd>I</kbd> / <kbd>O</kbd> हिस्सा चुनें · <kbd>X</kbd> काटें · <kbd>Ctrl+Z</kbd> undo</p>
        <p class="small muted">Setup guides: <code>docs/first-video.md</code>, <code>docs/cloudflare-tunnel.md</code>, <code>docs/google-drive.md</code></p></section></div>`;
}

// ---------- settings (account, users, storage) ----------
function accountView() {
  const admin = S.user.role === "admin";
  return `<div class="pghead"><div><h1>Settings</h1><p class="muted small">आपका account, team और server की जगह।</p></div></div>
    <div class="setgrid">
      <section class="card"><div class="card-h"><h2>आपका account</h2></div><p><b>${esc(S.user.name)}</b> <span class="pill">${S.user.role}</span><br><span class="small muted">${esc(S.user.email || "")}</span></p>
        <form id="pw" class="row" style="align-items:flex-end"><div class="field"><label>मौजूदा password</label><input name="current" type="password" required autocomplete="current-password"></div><div class="field"><label>नया password</label><input name="new" type="password" minlength="8" required autocomplete="new-password"></div><button class="btn">बदलें</button></form>
        <div class="row" style="gap:.5rem;flex-wrap:wrap"><button class="btn quiet danger" id="logout2">${ic("out")} बाहर निकलें</button><button class="btn quiet small" id="logout-all" title="हर phone/laptop से logout — token बदल जाते हैं">सब devices से बाहर</button></div></section>
      <section class="card" id="twofa-card"><div class="card-h"><h2>🔐 2-step verification</h2></div><div id="twofa-box" class="small muted">देख रहे हैं…</div></section>
      ${S.planInfo?.saas ? `<section class="card"><div class="card-h"><h2>Plan</h2><a class="btn small" href="#/billing">देखें / बदलें</a></div>${planMini(S.planInfo)}</section>` : ""}
      <section class="card"><div class="card-h"><h2>Workspace</h2></div><ul class="hlist">
        <li><a href="#/settings">Channels & Brand kit, YouTube / Instagram / TikTok connections</a></li>${admin ? `<li><a href="#/users">Users और roles (${(S.users || []).length})</a></li><li><a href="#/admin">Admin — workspaces, audit log, backups</a></li>` : ""}<li><a href="#/status">Workers, queue और archive की स्थिति</a></li>
        <li><span>Home के sections</span><button class="btn small quiet" id="home-reset">Default पर लौटें</button></li></ul></section>
    </div>
    ${admin ? `<section class="card" id="storage"><div class="card-h"><h2>Storage</h2><button class="btn small" id="st-load">फिर जाँचें</button></div>
      <p class="muted small">server की disk कितनी भरी है, किस project ने कितनी जगह ली — और सुरक्षित तरीके से साफ़ करें। project हटाने पर उसकी सारी फ़ाइलें अपने-आप हट जाती हैं।</p><div id="st-body"></div></section>` : ""}`;
}
// ---- 2-step verification (authenticator app) ----
async function bindTwofa() {
  const box = $("#twofa-box"); if (!box) return;
  const adopt = (r) => { if (r.token) { S.token = r.token; localStorage.setItem("vividora_token", r.token); } if (r.user) S.user = r.user; };
  const showCodes = (codes) => `<div class="note"><b>Recovery codes — अभी कहीं सुरक्षित लिख/सेव कर लें, ये दोबारा नहीं दिखेंगे।</b><br>phone खो जाए तो हर code एक बार login करा देगा।<pre style="user-select:all;margin:.5rem 0">${codes.map(esc).join("\n")}</pre><button class="btn small" id="tf-copy">Copy</button></div>`;
  const draw = async (extra = "") => {
    let st; try { st = await api("GET", "/auth/2fa"); } catch (e) { box.textContent = e.message; return; }
    if (!st.enabled) {
      box.innerHTML = `${extra}<p class="small muted">Login पर password के साथ authenticator app (Google Authenticator, Microsoft Authenticator, Authy…) का code भी माँगा जाएगा। चाहें तो चालू करें — ज़रूरी नहीं।</p>
        <form id="tf-start" class="row" style="align-items:flex-end"><div class="field"><label>अपना password</label><input name="password" type="password" required autocomplete="current-password"></div><button class="btn primary">चालू करें</button></form>`;
      $("#tf-start").onsubmit = async (e) => { e.preventDefault(); try { const r = await api("POST", "/auth/2fa/setup", { password: e.target.password.value });
        box.innerHTML = `<ol class="small" style="padding-left:1.1rem;margin:.2rem 0 .6rem"><li>Phone में authenticator app खोलें → <b>+</b> → <b>Enter a setup key</b>।</li><li>नीचे की key डालें (या इसी phone पर हैं तो "App में खोलें" दबाएँ)।</li><li>app में जो 6 अंकों का code दिखे वो यहाँ लिखकर Verify दबाएँ।</li></ol>
          <p><code style="user-select:all;word-break:break-all">${esc(r.secret)}</code> <button class="btn small quiet" id="tf-cs">Copy key</button> <a class="btn small quiet" href="${esc(r.uri)}">App में खोलें</a></p>
          <form id="tf-on" class="row" style="align-items:flex-end"><div class="field"><label>6 अंकों का code</label><input name="code" inputmode="numeric" autocomplete="one-time-code" required></div><button class="btn primary">Verify और चालू करें</button><button type="button" class="btn quiet" id="tf-cancel">रद्द</button></form>`;
        $("#tf-cs").onclick = () => { navigator.clipboard?.writeText(r.secret).then(() => toast("Key copy हो गई")).catch(() => {}); };
        $("#tf-cancel").onclick = () => draw();
        $("#tf-on").onsubmit = async (e2) => { e2.preventDefault(); try { const r2 = await api("POST", "/auth/2fa/enable", { code: e2.target.code.value }); adopt(r2); draw(showCodes(r2.recovery_codes)).then(() => { const c = $("#tf-copy"); if (c) c.onclick = () => navigator.clipboard?.writeText(r2.recovery_codes.join("\n")).then(() => toast("Codes copy हो गए")).catch(() => {}); }); } catch (er) { toast(er.message); } };
      } catch (er) { toast(er.message); } };
      return;
    }
    box.innerHTML = `${extra}<p class="small">✅ चालू है · बचे recovery codes: <b>${st.recovery_left}</b></p>
      <form id="tf-mng" class="row" style="align-items:flex-end;flex-wrap:wrap"><div class="field"><label>Password</label><input name="password" type="password" required autocomplete="current-password"></div><div class="field"><label>अभी का code</label><input name="code" inputmode="numeric" autocomplete="one-time-code" required></div>
      <button class="btn" data-a="regen" type="submit">नए recovery codes</button><button class="btn quiet danger" data-a="off" type="submit">बंद करें</button></form>`;
    let act = "regen"; box.querySelectorAll("#tf-mng button").forEach((b) => (b.onclick = () => { act = b.dataset.a; }));
    $("#tf-mng").onsubmit = async (e) => { e.preventDefault(); const f = e.target; const body = { password: f.password.value, code: f.code.value };
      try { if (act === "off") { if (!confirm("2-step verification बंद करें? इससे account कम सुरक्षित होगा।")) return; const r = await api("POST", "/auth/2fa/disable", body); adopt(r); toast("2-step verification बंद"); draw(); }
        else { const r = await api("POST", "/auth/2fa/recovery", body); draw(showCodes(r.recovery_codes)).then(() => { const c = $("#tf-copy"); if (c) c.onclick = () => navigator.clipboard?.writeText(r.recovery_codes.join("\n")).then(() => toast("Codes copy हो गए")).catch(() => {}); }); } }
      catch (er) { toast(er.message); } };
  };
  draw();
}
function bindAccount() {
  $("#pw").onsubmit = async (e) => { e.preventDefault(); const f = e.target; try { await api("POST", "/auth/password", { current: f.current.value, new: f.new.value }); toast("Password बदल दिया"); f.reset(); } catch (err) { toast(err.message); } };
  $("#logout2").onclick = logout;
  bindTwofa();
  const la = $("#logout-all"); if (la) la.onclick = async () => { if (!confirm("हर device से logout हो जाएगा — ठीक है?")) return; try { await api("POST", "/auth/logout-all"); } catch {} logout(); };
  $("#home-reset").onclick = () => { try { localStorage.removeItem("vividora_home"); } catch {} toast("Home के sections default पर लौट आए"); };
  const stl = $("#st-load"); if (stl) { stl.onclick = () => loadStorage(); loadStorage(); }
}

// ---------- SaaS: plan / billing / admin ----------
function planMini(pi) {
  const l = pi.limits || {}, u = pi.usage || {}, left = pi.left || {};
  const bar = (used, cap, label, icon) => { const pct = cap ? Math.min(100, Math.round(used / cap * 100)) : 0; return `<div class="small" style="display:flex;justify-content:space-between;align-items:center"><span>${icon} ${label}</span><span style="font-weight:600;color:${pct > 90 ? "#e5484d" : pct > 70 ? "#f2b33d" : "inherit"}">${used} / ${cap}</span></div><div class="stbar"><i style="width:${pct}%;background:${pct > 90 ? "#e5484d" : pct > 70 ? "#f2b33d" : "#46a758"}"></i></div>`; };
  const statusLabel = { active: "चालू", trialing: "trial", past_due: "भुगतान बाकी", cancelled: "बंद" };
  return `<div style="display:flex;align-items:center;gap:.6rem;margin-bottom:.5rem"><b style="font-size:1.1rem">${esc(pi.plan?.name || "—")}</b><span class="pill ${pi.status === "active" || pi.status === "trialing" ? "ok" : "warn"}">${esc(statusLabel[pi.status] || pi.status || "")}</span></div>
    ${pi.period_end ? `<p class="small muted" style="margin:0 0 .5rem">${pi.status === "trialing" ? "⏱ Trial खत्म" : "🔄 अगला renewal"}: <b>${new Date(pi.period_end).toLocaleDateString("hi-IN")}</b></p>` : ""}
    ${bar(u.ai_calls || 0, l.ai_credits || 0, "AI credits", "🤖")}${bar(Math.round((u.render_seconds || 0) / 60), l.render_minutes || 0, "Render minutes", "🎬")}${bar(((u.storage_bytes || 0) / 1024 ** 3).toFixed(1), l.storage_gb || 0, "Storage GB", "💾")}
    <p class="small muted" style="margin-top:.4rem">Export ${l.max_export_height || 1080}p तक · एक साथ ${l.concurrent_jobs || 1} काम · premium आवाज़ें ${l.premium_voices ? "✓" : "✗"}</p>`;
}
function billingView() {
  const pi = S.planInfo; if (!pi) return `<h1>Plan</h1><p class="muted">जानकारी नहीं मिली।</p>`;
  if (!pi.saas) return `<div class="pghead"><div><h1>Plan & billing</h1></div></div><div class="note" style="border-radius:12px;padding:1.25rem;text-align:center"><p style="font-size:1.1rem;margin:0 0 .3rem">🏠 Self-hosted mode</p><p class="muted" style="margin:0">सारी features unlimited हैं — कोई plan/limit नहीं।<br><span class="small">SaaS plans चालू करने के लिए <code>SAAS_MODE=1</code> .env में जोड़ें।</span></p></div>`;
  const admin = S.user.role === "admin"; const cyc = S.billCycle || "monthly";
  const price = (p) => { const v = (p.price_inr || {})[cyc]; return v ? `₹${v.toLocaleString("en-IN")} / ${{ monthly: "महीना", quarterly: "3 महीने", annual: "साल" }[cyc]}` : (p.id === "free" ? "₹0" : "कीमत जल्द"); };
  return `<div class="pghead"><div><h1>Plan & billing</h1><p class="muted small">आपका plan, उपयोग, और receipts — सब एक जगह।</p></div></div>
    <div class="setgrid"><section class="card"><div class="card-h"><h2>📊 मौजूदा plan</h2></div>${planMini(pi)}${admin && pi.plan && pi.plan.id !== "free" && pi.status === "active" ? `<button class="btn quiet small danger" id="bill-cancel" style="margin-top:.5rem">⏹ Period के अंत में बंद करें</button>` : ""}</section>
    <section class="card"><div class="card-h"><h2>Plans</h2><div class="seg" id="bill-cycle">${["monthly", "quarterly", "annual"].map((c) => `<button data-c="${c}" class="${c === cyc ? "on" : ""}">${{ monthly: "महीना", quarterly: "तिमाही", annual: "साल" }[c]}</button>`).join("")}</div></div>
      <div class="plans">${(pi.plans || []).map((p) => { const rec = p.id === "creator"; return `<div class="plan ${pi.plan?.id === p.id ? "on" : ""} ${rec ? "recommended" : ""}"><h3>${esc(p.name)}</h3><p class="price">${price(p)}</p><ul><li>${p.limits.ai_credits} AI credits</li><li>${p.limits.render_minutes} render min</li><li>${p.limits.storage_gb} GB storage</li><li>${p.limits.max_export_height}p export</li><li>${p.limits.concurrent_jobs} साथ-साथ काम</li>${p.limits.premium_voices ? `<li>premium आवाज़ें</li>` : ""}</ul>
        ${pi.plan?.id === p.id ? `<span class="pill">मौजूदा</span>` : admin && p.id !== "free" ? `<button class="btn primary small" data-buy="${p.id}" ${pi.billing ? "" : "disabled title='payment अभी चालू नहीं'"}>${pi.billing ? "यह लें" : "जल्द"}</button>` : ""}</div>`; }).join("")}</div>
      ${pi.billing ? `<p class="small muted">Payment Razorpay पर होता है (UPI, card, netbanking) — card की जानकारी यहाँ नहीं आती।</p>` : `<p class="small muted">Online payment अभी चालू नहीं — admin से बात करें।</p>`}</section></div>
    <section class="card"><div class="card-h"><h2>Receipts</h2></div>${(pi.invoices || []).length ? `<div class="tablewrap"><table><tr><th>तारीख़</th><th>Plan</th><th>राशि</th><th>Period</th><th></th></tr>${pi.invoices.map((i) => `<tr><td>${new Date(i.created_at).toLocaleDateString("hi-IN")}</td><td>${esc(i.plan_id)}</td><td>₹${(+i.amount_inr).toLocaleString("en-IN")}</td><td class="small muted">${(i.period_start || "").slice(0, 10)} → ${(i.period_end || "").slice(0, 10)}</td><td><a class="btn small" target="_blank" rel="noopener" href="/api/billing/invoices/${i.id}">receipt</a></td></tr>`).join("")}</table></div>` : `<p class="small muted">अभी कोई payment नहीं।</p>`}</section>`;
}
function bindBilling() {
  $$("#bill-cycle button").forEach((b) => (b.onclick = () => { S.billCycle = b.dataset.c; render(); }));
  $$("[data-buy]").forEach((b) => (b.onclick = async () => { b.disabled = true; try { const r = await api("POST", "/billing/checkout", { plan: b.dataset.buy, cycle: S.billCycle || "monthly" }); if (r.url) location.href = r.url; else toast("checkout link नहीं मिला"); } catch (e) { toast(e.message); b.disabled = false; } }));
  const bc = $("#bill-cancel"); if (bc) bc.onclick = async () => { if (!confirm("period खत्म होने पर plan बंद हो जाएगा — ठीक है?")) return; try { await api("POST", "/billing/cancel", { at_cycle_end: true }); toast("बंद होने का निर्देश दे दिया"); await load(); render(); } catch (e) { toast(e.message); } };
}
function adminView() {
  const w = S.adminWs; const bk = S.backups;
  return `<div class="pghead"><div><h1>Admin</h1><p class="muted small">Workspaces, audit log और database backups।</p></div></div>
    <section class="card"><div class="card-h"><h2>Workspaces${w?.operator ? " (सब)" : ""}</h2></div>${w ? `<div class="tablewrap"><table><tr><th>नाम</th><th>Owner</th><th>Users</th><th>Projects</th><th>Plan</th><th>AI</th><th>Render min</th><th>Storage</th>${w.operator ? "<th></th>" : ""}</tr>${w.workspaces.map((x) => `<tr><td>${esc(x.name)}</td><td class="small muted">${esc(x.owner || "")}</td><td>${x.users}</td><td>${x.projects}</td><td>${esc(x.plan?.name || x.status || "")}${x.period_end ? `<br><span class="small muted">→ ${x.period_end.slice(0, 10)}</span>` : ""}</td><td>${x.usage?.ai_calls ?? 0}</td><td>${Math.round((x.usage?.render_seconds || 0) / 60)}</td><td>${fmtBytes(x.usage?.storage_bytes || 0)}</td>${w.operator ? `<td><select data-setplan="${x.id}" class="small"><option value="">plan दें…</option>${(S.planInfo?.plans || []).map((p) => `<option value="${p.id}">${esc(p.name)} (30 दिन)</option>`).join("")}</select></td>` : ""}</tr>`).join("")}</table></div>` : `<p class="small muted">नहीं मिला</p>`}</section>
    <section class="card"><div class="card-h"><h2>Database backup</h2><button class="btn small primary" id="bk-now">अभी backup लें</button></div>
      <p class="small">${bk?.latest ? `आख़िरी: <b>${esc(bk.latest.file)}</b> · ${fmtBytes(bk.latest.size)} · ${new Date(bk.latest.at).toLocaleString("hi-IN")} · कुल ${bk.latest.count} files` : "अभी तक कोई backup नहीं — रोज़ रात अपने-आप बनेगा"}</p>
      <p class="small muted">रखे जाते हैं ${bk?.keep_days ?? 7} दिन · जगह: <code>${esc(bk?.dir || "")}</code>${bk?.restore ? `<br>${esc(bk.restore)}` : ""}</p></section>
    <section class="card"><div class="card-h"><h2>Audit log</h2><input id="audit-q" class="small" placeholder="action से छानें: login, publish, user…" style="max-width:260px"></div>
      <div class="tablewrap"><table id="audit-t">${(S.audit || []).map((a) => `<tr data-a="${esc(a.action)}"><td class="small muted">${new Date(a.created_at).toLocaleString("hi-IN")}</td><td>${esc(a.user_name || a.user_email || "—")}</td><td><b>${esc(a.action)}</b></td><td class="small muted">${esc(JSON.stringify(a.detail || {})).slice(0, 140)}</td></tr>`).join("") || `<tr><td class="small muted">खाली</td></tr>`}</table></div></section>`;
}
function bindAdmin() {
  $("#bk-now").onclick = async (e) => { e.target.disabled = true; try { const r = await api("POST", "/admin/backups"); toast(`backup बना: ${r.file}`); await load(); render(); } catch (err) { toast(err.message); e.target.disabled = false; } };
  const q = $("#audit-q"); if (q) q.oninput = () => { const v = q.value.trim().toLowerCase(); $$("#audit-t tr").forEach((tr) => (tr.hidden = v && !(tr.dataset.a || "").toLowerCase().includes(v))); };
  $$("[data-setplan]").forEach((s) => (s.onchange = async () => { if (!s.value) return; try { await api("POST", `/admin/workspaces/${s.dataset.setplan}/plan`, { plan: s.value, days: 30 }); toast("plan दे दिया"); await load(); render(); } catch (e) { toast(e.message); } }));
}

// ---------- onboarding ----------
function showOnboarding() {
  const overlay = document.createElement("div");
  overlay.id = "onboard-overlay";
  const firstName = esc(S.user.name.split(" ")[0]);
  const steps = [
    { href: "#/record", icon: "🎙", title: "Record / Upload", desc: "पहला वीडियो बनाना शुरू करें", tag: "शुरू करें" },
    { href: "#/templates", icon: "📋", title: "Templates देखें", desc: `${(S.templates || []).length || 80}+ industry templates`, tag: "तैयार" },
    { href: "#/characters", icon: "👤", title: "2D / 3D Characters", desc: "200+ animated characters — Pixar quality", tag: "नया" },
    { href: "#/settings", icon: "🎨", title: "Brand Kit सेट करें", desc: "logo, रंग, font, watermark", tag: "" },
    { href: "#/help", icon: "📚", title: "सीखें — 2 मिनट में", desc: "हर page का तरीका; बाद में कभी भी ऊपर कोने का ⓘ दबाएँ", tag: "tutorial" },
  ];
  overlay.innerHTML = `<div class="onboard-card">
    <div class="onboard-header">
      <div class="onboard-logo">🎬</div>
      <h2>स्वागत है, ${firstName}!</h2>
      <p>Vividora आपका AI video studio है — record करें, AI editing करवाएँ, और YouTube / Instagram पर publish करें।</p>
    </div>
    <div class="onboard-steps">
      ${steps.map((s, i) => `<a href="${s.href}" class="onboard-step" data-close>
        <span class="onboard-num">${i + 1}</span>
        <span class="onboard-icon">${s.icon}</span>
        <span class="onboard-text"><b>${s.title}</b>${s.tag ? `<span class="onboard-tag">${s.tag}</span>` : ""}<span class="small muted">${s.desc}</span></span>
        <span class="onboard-arrow">→</span>
      </a>`).join("")}
    </div>
    <div class="onboard-foot">
      <button class="btn small quiet" id="onboard-close">बाद में देखूँगा</button>
      ${S.saas ? `<p class="small muted">✨ 14 दिन का free trial चालू है — कोई card नहीं लगा।</p>` : ""}
    </div>
  </div>`;
  // inject styles
  const style = document.createElement("style");
  style.textContent = `
    #onboard-overlay { position:fixed;inset:0;z-index:9999;background:rgba(0,0,0,.6);backdrop-filter:blur(4px);display:flex;align-items:center;justify-content:center;animation:fadeIn .3s }
    .onboard-card { background:var(--panel,#1a1f2e);border-radius:16px;max-width:460px;width:92%;box-shadow:0 12px 48px rgba(0,0,0,.35);animation:slideUp .35s ease-out;overflow:hidden }
    .onboard-header { text-align:center;padding:2rem 2rem 1rem;background:linear-gradient(135deg,rgba(242,179,61,.08),rgba(255,138,61,.05));border-bottom:1px solid var(--line,rgba(255,255,255,.08)) }
    .onboard-logo { font-size:2.5rem;margin-bottom:.4rem;filter:drop-shadow(0 2px 8px rgba(242,179,61,.3)) }
    .onboard-header h2 { margin:0 0 .3rem;font-size:1.35rem }
    .onboard-header p { margin:0;color:var(--muted);font-size:.88rem;line-height:1.45 }
    .onboard-steps { padding:.75rem 1.25rem }
    .onboard-step { display:flex;align-items:center;gap:.7rem;padding:.7rem .8rem;border-radius:10px;text-decoration:none;color:inherit;border:1px solid var(--line,rgba(255,255,255,.08));margin:.45rem 0;transition:all .15s }
    .onboard-step:hover { background:rgba(242,179,61,.08);border-color:rgba(242,179,61,.25);transform:translateX(3px) }
    .onboard-num { width:22px;height:22px;border-radius:50%;background:rgba(242,179,61,.15);color:var(--accent,#F2B33D);font-size:.75rem;font-weight:700;display:flex;align-items:center;justify-content:center;flex-shrink:0 }
    .onboard-icon { font-size:1.3rem;width:2rem;text-align:center;flex-shrink:0 }
    .onboard-text { flex:1;display:flex;flex-direction:column;gap:.1rem }
    .onboard-text b { font-size:.9rem }
    .onboard-tag { display:inline-block;font-size:.65rem;font-weight:600;padding:.1rem .4rem;border-radius:4px;background:rgba(70,167,88,.15);color:#46a758;margin-left:.35rem;vertical-align:middle }
    .onboard-arrow { color:var(--muted);font-size:1rem;opacity:.4;transition:opacity .15s }
    .onboard-step:hover .onboard-arrow { opacity:1;color:var(--accent,#F2B33D) }
    .onboard-foot { padding:.75rem 2rem 1.5rem;text-align:center }
    .onboard-foot p { margin:.5rem 0 0 }
    @keyframes slideUp { from { opacity:0;transform:translateY(20px) } to { opacity:1;transform:translateY(0) } }
    @keyframes fadeIn { from { opacity:0 } to { opacity:1 } }
  `;
  overlay.appendChild(style);
  const close = () => { try { localStorage.setItem("vividora_onboarded", "1"); } catch {} overlay.remove(); };
  overlay.querySelector("#onboard-close").onclick = close;
  overlay.querySelectorAll("[data-close]").forEach(a => a.addEventListener("click", close));
  overlay.onclick = (e) => { if (e.target === overlay) close(); };
  document.body.appendChild(overlay);
}

// ---------- boot ----------
(async function boot() {
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
  S.token = localStorage.getItem("vividora_token");
  if (S.token) { try { const me = await api("GET", "/auth/me"); S.user = me.user; S.ws = me.workspace; await load(); } catch { S.token = null; } }
  render();
})();

function fmtBytes(n) { n = +n || 0; const u = ["B", "KB", "MB", "GB", "TB"]; let i = 0; while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; } return `${n.toFixed(n >= 100 || i === 0 ? 0 : 1)} ${u[i]}`; }
async function loadStorage() {
  const box = $("#st-body"); if (!box) return; box.innerHTML = `<p class="muted small">गिनती हो रही है…</p>`;
  let d; try { d = await api("GET", "/storage"); } catch (e) { box.innerHTML = `<p class="small">${esc(e.message)}</p>`; return; }
  const m = d.disk.media; const pct = Math.round(m.used / m.total * 100); const g = d.groups || {};
  const rows = (d.projects || []).slice(0, 25).map((p) => `<tr><td>${esc(p.title)}${p.published ? ` <span class="pill small">published</span>` : ""}</td><td class="muted small">${esc(p.status)}</td><td>${fmtBytes(p.total)}</td><td class="muted small">rec ${fmtBytes(p.source || 0)} · cache ${fmtBytes(p.cache || 0)} · video ${fmtBytes(p.render || 0)}</td><td><button class="btn small danger quiet" data-stdel="${p.id}" data-t="${esc(p.title)}">हटाएँ</button></td></tr>`).join("");
  box.innerHTML = `<div class="stbar"><i style="width:${pct}%;background:${pct > 85 ? "#e5484d" : pct > 70 ? "#f2b33d" : "#46a758"}"></i></div>
    <p class="small"><b>${fmtBytes(m.used)}</b> भरा / ${fmtBytes(m.total)} · <b>${fmtBytes(m.free)} खाली</b> (${pct}%)${d.disk.archive ? ` · archive drive: ${fmtBytes(d.disk.archive.free)} खाली` : ""}</p>
    <div class="ststats"><span>recordings ${fmtBytes(g.source || 0)}</span><span>cache ${fmtBytes(g.cache || 0)}</span><span>final videos ${fmtBytes(g.render || 0)}</span><span>library ${fmtBytes(d.library)}</span><span>बेकार फ़ाइलें ${fmtBytes(d.orphans.bytes)}</span><span>अधूरे upload ${fmtBytes(d.uploads.bytes)}</span></div>
    <h3 class="small">साफ़ करें</h3>
    <label class="chk small"><input type="checkbox" data-stw="orphans" checked> बेकार फ़ाइलें (किसी project/library में नहीं — हमेशा सुरक्षित) · ${fmtBytes(d.orphans.bytes)}</label>
    <label class="chk small"><input type="checkbox" data-stw="uploads" checked> अधूरे uploads (1 दिन से पुराने) · ${fmtBytes(d.uploads.bytes)}</label>
    <label class="chk small"><input type="checkbox" data-stw="cache"> पूरे हो चुके projects का cache (preview copy, speech audio, cutout) — editor में दोबारा बन सकता है</label>
    <label class="chk small"><input type="checkbox" data-stw="sources"> पूरे हो चुके projects की original recording (final videos रहेंगे) — सबसे ज़्यादा जगह</label>
    <label class="chk small"><input type="checkbox" data-stw="renders"> publish हो चुके projects की final videos (YouTube/IG पर हैं)</label>
    <div class="row"><label class="small">कितने दिन पुराने पूरे projects <input type="number" id="st-days" value="7" min="0" max="365" style="width:5rem"></label><button class="btn primary small" id="st-clean">साफ़ करें</button></div>
    <h3 class="small">सबसे बड़े projects</h3><div class="tablewrap"><table><tr><th>Project</th><th>Status</th><th>कुल</th><th></th><th></th></tr>${rows || `<tr><td colspan="5" class="muted small">कोई project नहीं</td></tr>`}</table></div>
    <p class="muted small">Docker की पुरानी images भी जगह लेती हैं — server पर कभी-कभी चलाएँ: <code>docker image prune -f</code></p>`;
  $("#st-clean").onclick = async () => { const what = $$("[data-stw]").filter((x) => x.checked).map((x) => x.dataset.stw); if (!what.length) return toast("साफ़ करने के लिए कम से कम एक चीज़ चुनें");
    if ((what.includes("sources") || what.includes("renders")) && !confirm("चुनी हुई फ़ाइलें हमेशा के लिए हटेंगी। आगे बढ़ें?")) return;
    const r = await api("POST", "/storage/clean", { what, days: +$("#st-days").value }); toast(`${fmtBytes(r.freed)} जगह खाली हुई`); loadStorage(); };
  $$("[data-stdel]").forEach((b) => (b.onclick = async () => { if (!confirm(`"${b.dataset.t}" और उसकी सारी फ़ाइलें हटाएँ?`)) return; await api("DELETE", `/projects/${b.dataset.stdel}`); toast("Project हटा दिया"); await load(); loadStorage(); }));
}
