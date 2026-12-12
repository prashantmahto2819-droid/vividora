// Vividora editor — CapCut-style layout: side tools, preview, inspector, multi-track timeline.
// Plain JS module; mounted by app.js for projects whose transcript/cuts exist.
//
// Two clocks: the proxy video plays SOURCE time; titles / B-roll / SFX are stored in
// OUTPUT time (after cuts) because that is what the renderer needs. outOf()/srcOf() map
// between them so the timeline can show everything on one ruler.

import * as FT from "./fonts.js";
let E = null;
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const ICON = {
  media: '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 15l5-5 4 4 3-3 6 6"/></svg>',
  cuts: '<svg viewBox="0 0 24 24"><circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M8.5 7.5L20 19M8.5 16.5L20 5"/></svg>',
  captions: '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 15h6M7 11h10"/></svg>',
  text: '<svg viewBox="0 0 24 24"><path d="M5 6h14M12 6v13M9 19h6"/></svg>',
  effects: '<svg viewBox="0 0 24 24"><path d="M12 3l2 5 5 2-5 2-2 5-2-5-5-2 5-2zM19 15l1 2 2 1-2 1-1 2-1-2-2-1 2-1z"/></svg>',
  audio: '<svg viewBox="0 0 24 24"><path d="M9 18V6l10-2v12"/><circle cx="6" cy="18" r="3"/><circle cx="16" cy="16" r="3"/></svg>',
  overlay: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="12" height="12" rx="2"/><rect x="9" y="9" width="12" height="12" rx="2"/></svg>',
  montage: '<svg viewBox="0 0 24 24"><path d="M4 18V8M9 18V4M14 18v-8M19 18v-5"/><path d="M3 21h18"/></svg>',
  studio3d: '<svg viewBox="0 0 24 24"><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M12 12l8-4.5M12 12v9M12 12L4 7.5"/></svg>',
  body: '<svg viewBox="0 0 24 24"><circle cx="12" cy="7" r="4"/><path d="M4 21c0-4 4-7 8-7s8 3 8 7"/><path d="M2 12l2-2M22 12l-2-2" stroke-dasharray="2 2"/></svg>',
  color: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 010 18c-2.5 0-3-2-1.5-3.5S13 15 11 13s-4-3-2.5-5S12 3 12 3z"/></svg>',
  undo: '<svg viewBox="0 0 24 24"><path d="M9 14L4 9l5-5"/><path d="M4 9h11a5 5 0 010 10h-3"/></svg>',
  redo: '<svg viewBox="0 0 24 24"><path d="M15 14l5-5-5-5"/><path d="M20 9H9a5 5 0 000 10h3"/></svg>',
  refs: '<svg viewBox="0 0 24 24"><path d="M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 00-5.7 0l-3 3a4 4 0 005.7 5.7l1-1"/></svg>',
  shorts: '<svg viewBox="0 0 24 24"><rect x="7" y="2" width="10" height="20" rx="2"/><path d="M10 9l5 3-5 3z" fill="currentColor" stroke="none"/></svg>',
  export: '<svg viewBox="0 0 24 24"><path d="M12 16V4M6 10l6-6 6 6M4 20h16"/></svg>',
  play: '<svg viewBox="0 0 24 24"><path d="M7 4l12 8-12 8z" fill="currentColor" stroke="none"/></svg>',
  pause: '<svg viewBox="0 0 24 24"><rect x="6" y="4" width="4" height="16" fill="currentColor" stroke="none"/><rect x="14" y="4" width="4" height="16" fill="currentColor" stroke="none"/></svg>',
  prev: '<svg viewBox="0 0 24 24"><path d="M18 5v14L8 12zM6 5v14"/></svg>',
  next: '<svg viewBox="0 0 24 24"><path d="M6 5v14l10-7zM18 5v14"/></svg>',
  trash: '<svg viewBox="0 0 24 24"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg>',
  back: '<svg viewBox="0 0 24 24"><path d="M15 5l-7 7 7 7"/></svg>',
  stickers: '<svg viewBox="0 0 24 24"><path d="M5 3h10l4 4v10a4 4 0 01-4 4H7a4 4 0 01-4-4V5a2 2 0 012-2z"/><path d="M15 3v4h4M8 13c1 1.5 2.3 2 4 2s3-.5 4-2M9 9h.01M15 9h.01"/></svg>',
  transitions: '<svg viewBox="0 0 24 24"><rect x="2" y="6" width="9" height="12" rx="1"/><rect x="13" y="6" width="9" height="12" rx="1"/><path d="M9 12h6M13 9l2 3-2 3"/></svg>',
  ai: '<svg viewBox="0 0 24 24"><path d="M12 3l1.8 4.7L18.5 9.5 13.8 11.3 12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/></svg>',
  plus: '<svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>',
  pro: '<svg viewBox="0 0 24 24"><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/></svg>',
};
import * as TFX from "./textfx.js";
import * as CUT from "./cutout.js";
import * as PRO from "./pro.js";
import * as MIX from "./mix.js";
import * as LUT from "./lut.js";
const TABS_ALL = [["cuts", "कट"], ["media", "Media"], ["audio", "Audio"], ["studio3d", "3D & Voice"], ["text", "Text"], ["stickers", "Stickers"], ["effects", "Effects"], ["transitions", "Transitions"], ["color", "Filters"], ["pro", "Pro"], ["captions", "Captions"], ["body", "Cutout"], ["overlay", "Overlay"], ["shorts", "Shorts"], ["ai", "AI Studio"], ["refs", "Refs"]];
const TABS_MONTAGE = [["montage", "Montage"], ["media", "Media"], ["audio", "Audio"], ["overlay", "Overlay"], ["refs", "Refs"]];
let TABS = TABS_ALL;
const TITLE_PRESETS = [
  { id: "headline", label: "Headline", pos: "top", size: 0.08, color: "#FFFFFF", bg: "", text: "यहाँ बड़ा टाइटल" },
  { id: "lower3", label: "Lower third", pos: "bottom", size: 0.05, color: "#FFFFFF", bg: "#000000", text: "नाम | पहचान" },
  { id: "center", label: "Center punch", pos: "center", size: 0.11, color: "#FFD400", bg: "", text: "एक लाइन" },
  { id: "note", label: "Note box", pos: "top", size: 0.055, color: "#111111", bg: "#FFD400", text: "ध्यान दें" },
];
const LOOK_CSS = { none: "", warm: "sepia(.15) saturate(1.1)", cinematic: "contrast(1.1) saturate(.9) brightness(.97)", vivid: "saturate(1.35) contrast(1.05)",
  soft: "contrast(.95) saturate(.95) blur(.3px)", bw: "grayscale(1) contrast(1.12)", cool: "hue-rotate(-8deg) saturate(1.02)", vintage: "sepia(.35) contrast(.95)" };
const LIB_KINDS = [["music", "Music"], ["sfx", "SFX"], ["voice", "Voice-over"], ["broll", "B-roll"], ["image", "Image"], ["sticker", "Sticker"], ["logo", "Logo"], ["frame", "Frame"], ["lut", "LUT"]];
const uid = () => Math.random().toString(36).slice(2, 10);
// voice emotions (engine/tts.EMOTIONS)
const EMOS = [["neutral", "सामान्य"], ["happy", "😊 ख़ुश"], ["excited", "🔥 जोश / excited"], ["sad", "😢 दुखी"], ["angry", "😠 गुस्सा"], ["calm", "😌 शांत"], ["soft", "🤫 धीमी / हल्की"], ["fearful", "😨 डर"], ["surprised", "😲 हैरान"], ["dramatic", "🎭 नाटकीय / story"], ["serious", "📰 गंभीर / news"]];

// ---------- mount / state ----------
export function mount(root, project, ctx) {
  if (E && E.pid === project.id && root.contains(E.root)) { update(project); return; }
  unmount();
  const rs = JSON.parse(JSON.stringify(project.render_defaults || {}));
  rs.effects = { zoom: { enabled: false, strength: 1 }, look: "none", flash: false, transition: "none", extras: [], grade: {}, grade_preset: "", stack: [], frame: { id: "", opacity: 1 },
    body: { enabled: false, bg: "blur", bg_blur: 18, bg_color: "#111111", bg_color2: "#F2B33D", bg_image: "", bg_video: "", stroke: false, stroke_color: "#FFFFFF", stroke_width: 8, glow: false, glow_color: "#F2B33D", glow_size: 24, glow_strength: 1.6, afterimage: false, after_decay: 0.9, clones: 0, anim: "none", anim_seconds: 0.9, blink_period: 0.4 }, music: { id: "", volume: 0.18, duck: true },
    broll: [], titles: [], watermark: { id: "", opacity: 0.75, size: 0.14, pos: "tr" }, sfx: [], ...(rs.effects || {}) };
  if (rs.effects.flash && (!rs.effects.transition || rs.effects.transition === "none")) rs.effects.transition = "flash";
  rs.captions = { size_scale: 1, position: "", primary: "", highlight: "", font: "", italic: "", uppercase: "", letter_spacing: "", outline_scale: "", shadow_scale: "", outline_color: "", max_words: "", max_lines: "", max_chars: "", ...(rs.captions || {}) };
  rs.hook = { text: "", seconds: 3, ...(rs.hook || {}) };
  rs.effects.voice = { preset: "studio", ...(rs.effects.voice || {}) };
  rs.effects.music = { id: "", volume: 0.18, duck: true, duck_amount: 0.6, fade: 1.5, ...(rs.effects.music || {}) };
  rs.effects.fxclips = Array.isArray(rs.effects.fxclips) ? rs.effects.fxclips : [];
  rs.effects.track_audio = rs.effects.track_audio && typeof rs.effects.track_audio === "object" ? rs.effects.track_audio : {};
  // every timeline item needs its own id (autopilot may have written the same id twice → select/delete hit the wrong one)
  const seenIds = new Set();
  for (const k of ["titles", "broll", "sfx", "fxclips"]) for (const x of rs.effects[k]) { if (!x._id || seenIds.has(x._id)) x._id = (String(x._id || "").startsWith("ap_") ? "ap_" : "") + uid(); seenIds.add(x._id); }
  E = { pid: project.id, p: project, ctx, root: null, rs, cuts: JSON.parse(JSON.stringify(project.edl?.cuts || [])),
    tr: JSON.parse(JSON.stringify(project.transcript || { segments: [] })), trSrv: JSON.stringify(project.transcript?.segments || []), words: [],
    splits: [...(project.edl?.splits || [])], ver: 0, savedVer: 0, jobSeen: new Map((project.jobs || []).map((j) => [j.id, j.status])), capSel: new Set(),
    tab: "cuts", sel: null, pps: 40, t: 0, markIn: null, markOut: null, skipCuts: true, ratio: "9:16", dirty: false, saveT: null,
    lib: null, libKind: "music", exportOpen: false, drag: null, raf: null, canEdit: ctx.S.user.role !== "viewer" };
  if (project.settings?.origin === "timeline") {
    // opened from 🎞 Timeline Editor: no auto-cut to review — start on Media, preview in the footage's own shape
    E.tab = "media";
    const w = +project.meta?.width || 16, h = +project.meta?.height || 9;
    E.ratio = Math.abs(w / h - 1) < 0.08 ? "1:1" : w > h ? "16:9" : "9:16";
  }
  E.shorts = JSON.parse(JSON.stringify(project.meta?.shorts || []));
  E.montage = project.kind === "montage";
  TABS = E.montage ? TABS_MONTAGE : TABS_ALL;
  if (E.montage) { E.tab = "montage"; E.mo = { mode: "auto", pace: "auto", effects_level: "auto", reframe: "smart", slowmo: true, clips: [], music: "", texts: "", preset: "ig-reel", look: "none", every: 2, max_seconds: 30, flash: true, watermark: "", font: "Poppins", text_color: "#FFFFFF", text_size: 0.07, text_pos: [0.5, 0.5], title_pos: [0.5, 0.5], text_user: [],
    theme: "", theme_text: true, intro: false, outro: false, intro_text: "", outro_text: "", text_mode: "bars", pins: [], beat_only: false, keep_clip_audio: false, ...(project.settings?.montage || {}) }; if (Array.isArray(E.mo.texts)) E.mo.texts = E.mo.texts.join("\n"); if (E.mo.quality === "draft") E.mo.quality = "standard"; /* Draft is for one build only — Full HD is the default */ const sp = E.mo.plan; E.moSig = sp ? `${sp.music_start}|${(sp.segments || []).length}|${sp.total}|${sp.bpm}` : ""; }
  if (E.rs?.export && E.rs.export.quality === "draft") E.rs.export.quality = "final";   // a fast 720p draft is a one-time choice; opening the project is back to Full HD
  E.speed = JSON.parse(JSON.stringify(project.edl?.speed || []));
  E.tr.segments = E.tr.segments || []; syncWords();
  E.locked = isLocked(project); if (E.locked) E.canEdit = false;
  E.hist = []; E.redo = [];
  E.dur = project.edl?.duration || project.meta?.duration || 1;
  E.pps = clamp(Math.floor(900 / E.dur), 6, 120);
  E.rs.markers = Array.isArray(E.rs.markers) ? E.rs.markers : [];
  if (!E.rs.effects.pro || typeof E.rs.effects.pro !== "object") E.rs.effects.pro = {};
  PRO.host({ get E() { return E; }, touch, select, selItem, renderInspector, renderHandles, renderTimeline, renderOverlay, renderPanel, renderJobs, layoutFrame, applyVideoCss, seek, outOf, srcOf, outDur, keeps, cutAt, libItem, fxDef, fxParams,
    stackCss, gradeCss, scaledGrade, flush, track, field, num, fmt, ICON, brollCutoutBox, follow: CUT.follow,
    rerender: () => { renderInspector(); if (E.tab === "pro") { const pn = $("#ed-panel", E.root); const sc = pn.scrollTop; renderPanel(); pn.scrollTop = sc; } } });
  try { if (localStorage.getItem("vividora_debug") === "1") window.VV = { get E() { return E; }, PRO, touch, renderAll, select, seek, flush }; } catch { /* storage blocked */ }
  root.innerHTML = skeleton();
  E.root = root.firstElementChild;
  bindStatic();
  bindFileDrop();
  // Progressive loading: skeleton पहले दिखाओ, फिर timeline भरो — बड़े projects में editor तुरंत खुलता दिखे
  renderTop(); layoutFrame();
  requestAnimationFrame(() => {
    if (!E || E.root !== root.firstElementChild) return; // unmount हो गया
    renderTimeline(); renderOverlay(); renderPlayhead();
    renderPanel(); renderInspector();
  });
  // Library और refs बाद में — timeline data पहले दिखे
  const idleCb = typeof requestIdleCallback === "function" ? requestIdleCallback : (fn) => setTimeout(fn, 120);
  idleCb(() => { if (E && E.pid === project.id) loadLib(); });
  idleCb(() => { if (E && E.pid === project.id) loadRefs(); });
}
export function unmount() {
  if (!E) return;
  // leaving the editor (route change, reload after recut…): don't drop edits still waiting for the debounce
  if (E.dirty && E.canEdit && !E.locked) { clearTimeout(E.saveT); doSave(E, false); }
  MIX.unmount();
  document.removeEventListener("keydown", onKey);
  window.removeEventListener("resize", layoutFrame);
  cancelAnimationFrame(E.raf); cutTeardown();
  clearTimeout(E.saveT); clearTimeout(E.pubT);
  E = null;
}
function update(project) {
  const was = E.p.status;
  E.p = project;
  if (project.edl?.duration) E.dur = project.edl.duration;
  const finished = trackJobs(project);
  // transcript changed on the server (re-listen of a line, full re-transcribe) → bring it in without losing local edits
  const srv = JSON.stringify(project.transcript?.segments || []);
  E.pendRanges = [...(E.pendRanges || []), ...finished.filter((j) => j.kind === "transcribe" && j.status === "done" && jobRange(j)).map(jobRange)];
  if (srv !== E.trSrv && !E.saving) {
    const ranges = E.pendRanges; E.pendRanges = [];
    if (ranges.length && E.transcriptDirty) mergeTranscript(project.transcript, ranges);
    else if (!E.transcriptDirty || finished.some((j) => j.kind === "transcribe" && j.status === "done" && !jobRange(j))) { E.tr = JSON.parse(JSON.stringify(project.transcript || { segments: [] })); E.tr.segments = E.tr.segments || []; E.transcriptDirty = false; }
    E.trSrv = srv; syncWords(); if (E.tab === "captions") renderPanel(); renderTimeline(); renderOverlay();
  }
  // a new cut list from the server (auto-cut after a re-transcribe) replaces the local one
  if (finished.some((j) => j.kind === "autocut" && j.status === "done") && project.edl) {
    E.cuts = JSON.parse(JSON.stringify(project.edl.cuts || [])); E.speed = JSON.parse(JSON.stringify(project.edl.speed || E.speed)); E.last = snapshot(); renderTimeline(); if (E.tab === "cuts") renderPanel();
  }
  const lockedNow = isLocked(project);
  if (lockedNow !== !!E.locked) { E.locked = lockedNow; E.canEdit = !lockedNow && E.ctx.S.user.role !== "viewer"; E.root.classList.toggle("ed-locked", lockedNow); renderPanel(); renderInspector(); }
  else {
    // a line started / stopped being re-listened → lock or unlock it in the list, timeline and inspector
    const rsig = activeJobs(project).map(jobRange).filter(Boolean).map((r) => `${r.start}-${r.end}`).join(",");
    if (rsig !== (E.rangeSig || "") || finished.length) { E.rangeSig = rsig; if (E.tab === "captions") { const pn = $("#ed-panel", E.root); const sc = pn.scrollTop; renderPanel(); pn.scrollTop = sc; } renderTimeline(); if (E.sel?.type === "caption") renderInspector(); }
  }
  if (E.montage) { const sp = project.settings?.montage?.plan; const sig = sp ? `${sp.music_start}|${(sp.segments || []).length}|${sp.total}|${sp.bpm}` : ""; if (sig !== E.moSig) { E.moSig = sig; if (sp && !E.moDirty) { E.mo.plan = sp; E.moLast = ""; E.moHist = []; E.moRedo = []; if (E.moSel != null && E.moSel >= sp.segments.length) E.moSel = null; renderTimeline(); renderInspector(); } } }
  if (E.montage) { const r = project.assets.find((a) => a.kind === "render"); const v = $("#pv", E.root); if (r && v && !v.src.includes(r.id)) { v.src = r.url; E.dur = project.meta?.duration || E.dur; renderTimeline(); } if (E.tab === "montage") renderPanel(); }
  const fresh = JSON.stringify(project.meta?.shorts || []);
  if (fresh !== E.shortsSeen) { E.shortsSeen = fresh; if (!E.shortsDirty) { E.shorts = JSON.parse(fresh); if (E.tab === "shorts") renderPanel(); renderTimeline(); } }
  // voice isolation finished / failed → the Audio tab shows the sliders (or the error), the preview hears the parts
  if (finished.some((j) => j.kind === "stems")) { MIX.rebuild(); if (E.tab === "audio") { const pn = $("#ed-panel", E.root); const sc = pn?.scrollTop; renderPanel(); if (pn) pn.scrollTop = sc; } }
  else if (E.tab === "audio" && activeJobs(project).some((j) => j.kind === "stems")) { const el = $("#stm-msg", E.root); const j = activeJobs(project).find((x) => x.kind === "stems"); if (el && j) el.textContent = `⏳ ${j.message || "कतार में"} ${j.progress ? Math.round(j.progress) + "%" : ""}`; }
  // a cutout finished (main video or a library clip) → the live preview / overlay picks it up
  if (finished.some((j) => j.kind === "matte_lib" && j.status === "done")) loadLib();
  if (!E.montage) { cutSync(); lutSync(); const st = $("#bd-status", E.root); if (st) { const h2 = bodyStatus(); if (st._h !== h2) { st._h = h2; st.innerHTML = h2; bindBodyStatus(st); } } }
  if (E.sel?.type === "broll" && activeJobs(project).concat(finished).some((j) => j.kind === "matte_lib")) renderInspector();
  renderTop();
  if (E.exportOpen) renderExport(true);
  if (was !== project.status && project.status === "review_output") { E.exportOpen = true; renderExport(); }
}

// ---------- jobs (progress card + finish/fail toasts) ----------
const JOB_LABEL = { transcribe: "Transcript", autocut: "कट ढूँढना", render: "Render", shorts_plan: "Shorts ढूँढना", montage: "Montage", montage_plan: "Beat plan",
  matte: "Cutout", matte_lib: "Cutout (B-roll)", dub: "AI आवाज़", publish: "Publish", prepare: "तैयारी", thumbnail: "Thumbnail", autopilot: "Autopilot" };
function jobLabel(j) {
  if (jobRange(j)) return `Line दोबारा सुन रहे (${fmt(jobRange(j).start)}–${fmt(jobRange(j).end)})`;
  if (j.kind === "render" && j.payload?.label?.startsWith("short-")) return "Short render";
  if (j.kind === "render" && j.payload?.preset) return `Render · ${(E.ctx.S.presets?.platforms || []).find((p) => p.id === j.payload.preset)?.label || j.payload.preset}`;
  return JOB_LABEL[j.kind] || j.kind;
}
const activeJobs = (p) => (p.jobs || []).filter((j) => ["queued", "running"].includes(j.status));
// Editor को सिर्फ़ तब lock करें जब सच में कोई content edit करने को न हो
// (fresh upload: न transcript है, न edl — तो lock ज़रूरी है)
// Autopilot re-run / background transcribe / render → editing जारी रखने दें
function isLocked(p) {
  const hasContent = !!(p.transcript?.segments?.length || p.edl?.cuts?.length);
  // fresh upload (no content yet): lock during prepare/transcribe/autocut
  if (!hasContent && ["transcribing", "cutting", "preparing"].includes(p.status)) return true;
  if (!hasContent) return activeJobs(p).some((j) => (j.kind === "transcribe" && !jobRange(j)) || j.kind === "autocut" || j.kind === "prepare");
  // content exists: only lock on a user-initiated full re-transcribe (not "later" mode, not autopilot)
  return activeJobs(p).some((j) => j.kind === "transcribe" && !jobRange(j) && !j.payload?.later && !(p.settings?.autopilot && p.status !== "transcribing"));
}
function plainError(err) {
  const last = String(err || "").trim().split("\n").filter(Boolean).pop() || "";
  if (/memory|killed|oom/i.test(last)) return "मशीन की memory कम पड़ गई";
  if (/no such file|not found|404/i.test(last)) return "ज़रूरी file नहीं मिली";
  if (/timeout|timed out/i.test(last)) return "बहुत देर लगी (timeout)";
  if (/ffmpeg/i.test(last)) return "video बनाते समय ffmpeg रुक गया";
  return last.replace(/^\w+(Error|Exception):\s*/, "").slice(0, 140) || "पता नहीं चला क्यों";
}
function trackJobs(p) {
  const done = [];
  for (const j of p.jobs || []) {
    const prev = E.jobSeen.get(j.id);
    // every job that existed when the editor opened is in jobSeen → an unknown one was started (and maybe finished) since
    if ((prev === undefined || (prev !== j.status && ["queued", "running"].includes(prev))) && ["done", "failed"].includes(j.status)) {
      if (j.status === "done") { done.push(j); E.ctx.toast(`✅ ${jobLabel(j)} पूरा हुआ`, 3200); }
      else if (j.status === "failed") { done.push(j); E.ctx.toast(`⚠ ${jobLabel(j)} असफल — ${plainError(j.error)}`, 6000); }
    }
    E.jobSeen.set(j.id, j.status);
  }
  return done;
}
// what a running job says about itself: queue place, attempt number, ETA from the worker's message
function jobSub(j) {
  if (j.status === "queued") return j.queue_pos ? `कतार में ${j.queue_pos}/${Math.max(j.queue_len || 0, j.queue_pos)}` : "queue में";
  const parts = [];
  if ((+j.attempts || 0) > 1) parts.push(`कोशिश ${j.attempts}/3`);
  parts.push((j.message || E.p.status_note || "").slice(0, 60));
  return parts.filter(Boolean).join(" · ");
}
function jobsPref() { try { return JSON.parse(localStorage.getItem("vividora_jobs_ui") || "{}"); } catch { return {}; } }
function saveJobsPref(p) { try { localStorage.setItem("vividora_jobs_ui", JSON.stringify({ ...jobsPref(), ...p })); } catch { /* private mode */ } }
function renderJobs() {
  const el = $("#ed-jobs", E.root); if (!el) return; const { esc } = E.ctx;
  const act = activeJobs(E.p); const ap = PRO.autopilotStrip();
  if (!act.length && !ap) { el.hidden = true; el.innerHTML = ""; el.classList.remove("mini"); return; }
  const pref = jobsPref(); const phone = matchMedia("(max-width: 640px)").matches;
  if (E.jobsMini === undefined) E.jobsMini = pref.mini !== undefined ? !!pref.mini : phone; // phones: never cover the preview
  el.hidden = false;
  el.classList.toggle("mini", !!E.jobsMini);
  if (pref.x !== undefined && pref.y !== undefined && !phone) { el.style.left = pref.x + "px"; el.style.top = pref.y + "px"; el.style.right = "auto"; }
  if (E.jobsMini) {
    const j0 = act[0]; const pc = j0 ? Math.max(0, Math.min(100, Math.round(+j0.progress || 0))) : 0;
    el.innerHTML = `<button class="jpill" id="jobs-open" title="काम देखें">⏳ ${act.length} काम${j0 && j0.status === "running" ? ` · ${pc}%` : ""}</button>`;
    $("#jobs-open", el).onclick = () => { E.jobsMini = false; saveJobsPref({ mini: false }); renderJobs(); };
    return;
  }
  el.innerHTML = `<div class="jhead" id="jobs-grip"><span class="small muted">⠿ काम चल रहे हैं</span><button class="ibtn" id="jobs-min" title="छोटा करें">—</button></div>` + ap + act.slice(0, 4).map((j) => { const pc = Math.max(0, Math.min(100, Math.round(+j.progress || 0)));
    return `<div class="jobrow" title="${esc(j.message || E.p.status_note || "")}"><span class="spin"></span><span class="jl"><b>${esc(jobLabel(j))}</b><span class="muted">${esc(jobSub(j))}</span></span><span class="jp">${j.status === "queued" ? "…" : pc + "%"}</span>${E.canEdit || E.ctx.S.user.role !== "viewer" ? `${j.kind === "render" && j.status === "running" ? `<button class="ibtn jx" data-jpause="${j.id}" title="रोकें — बने हुए टुकड़े अगले render में काम आएँगे">⏸</button>` : ""}<button class="ibtn jx" data-jcancel="${j.id}" title="रद्द करें">✕</button>` : ""}<i style="width:${j.status === "queued" ? 0 : pc}%"></i></div>`; }).join("")
    + (act.length > 4 ? `<div class="small muted">+${act.length - 4} और</div>` : "") + (E.locked ? `<div class="small jlock">🔒 पहला transcript/कट बन रहा है — editing जल्दी खुलेगी</div>` : "");
  PRO.bindAutopilot(el);
  $("#jobs-min", el).onclick = () => { E.jobsMini = true; saveJobsPref({ mini: true }); renderJobs(); };
  $$("[data-jcancel]", el).forEach((b) => (b.onclick = () => cancelJob(b.dataset.jcancel, b)));
  $$("[data-jpause]", el).forEach((b) => (b.onclick = () => cancelJob(b.dataset.jpause, b, true)));
  // drag the card anywhere over the stage (mouse + touch); the place is remembered
  const grip = $("#jobs-grip", el);
  grip.onpointerdown = (e) => { if (e.target.closest("button")) return; e.preventDefault(); const st = $(".ed-stage", E.root).getBoundingClientRect(); const r = el.getBoundingClientRect();
    const ox = e.clientX - r.left, oy = e.clientY - r.top; grip.setPointerCapture(e.pointerId);
    const mv = (ev) => { const x = Math.max(0, Math.min(st.width - r.width, ev.clientX - st.left - ox)); const y = Math.max(0, Math.min(st.height - 40, ev.clientY - st.top - oy)); el.style.left = x + "px"; el.style.top = y + "px"; el.style.right = "auto"; };
    const up = () => { grip.onpointermove = null; grip.onpointerup = null; saveJobsPref({ x: parseFloat(el.style.left), y: parseFloat(el.style.top) }); };
    grip.onpointermove = mv; grip.onpointerup = up; };
}
async function cancelJob(id, btn, pause = false) {
  const j = (E.p.jobs || []).find((x) => x.id === id); if (!j) return;
  if (!confirm(pause ? `${jobLabel(j)} रोकें? बने हुए टुकड़े cache में रहेंगे — दोबारा render वहीं से आगे चलेगा।` : `${jobLabel(j)} रद्द करें?`)) return;
  if (btn) btn.disabled = true;
  try { const r = await E.ctx.api("POST", `/projects/${E.pid}/jobs/${id}/${pause ? "pause" : "cancel"}`); E.ctx.toast(pause ? `${jobLabel(j)} रोका` : `${jobLabel(j)} रद्द किया`); if (r.project && E) { E.ctx.S.project = r.project; update(r.project); } }
  catch (e) { E.ctx.toast(e.message); if (btn) btn.disabled = false; }
}
// a "re-listen one line" job: payload.core = [start, end] in recording seconds (older builds: payload.range)
function jobRange(j) { if (j.kind !== "transcribe") return null; const c = j.payload?.core; if (Array.isArray(c) && c.length === 2) return { start: +c[0], end: +c[1] }; const r = j.payload?.range; return r && r.end > r.start ? { start: +r.start, end: +r.end } : null; }
function rangeBusy(a, b) { return activeJobs(E.p).some((j) => j.kind === "transcribe" && jobRange(j) && jobRange(j).start < b && jobRange(j).end > a); }

// ---------- transcript (the editor owns its copy; server copy only comes in after a job changed it) ----------
function syncWords() { E.words = E.tr.segments.flatMap((s) => s.words || []).sort((a, b) => a.start - b.start); }
const trCanon = (segs) => (segs || []).map((s) => (s.words || []).map((w) => `${w.w}@${(+w.start).toFixed(3)}`).join(" ")).join("|");
// word objects held by an open text box may be from an older copy of the transcript → find the live ones by time
function liveWords(ws) {
  if (!ws?.length || E.words.includes(ws[0])) return ws || [];
  return ws.map((w) => E.words.find((x) => Math.abs(x.start - w.start) < 1e-3 && Math.abs(x.end - w.end) < 1e-3)).filter(Boolean);
}
function mergeTranscript(srvTr, ranges) {
  const inR = (s) => ranges.some((r) => s.start < r.end && s.end > r.start);
  const segs = [...E.tr.segments.filter((s) => !inR(s)), ...JSON.parse(JSON.stringify((srvTr?.segments || []).filter(inR)))].sort((a, b) => a.start - b.start);
  E.tr = { ...JSON.parse(JSON.stringify(srvTr || {})), segments: segs };
}
function segOfWord(w) { return E.tr.segments.find((s) => (s.words || []).includes(w)); }
function deleteWords(ws) {
  const del = new Set(liveWords(ws)); if (!del.size) return 0; let n = 0;
  for (const seg of E.tr.segments) { const before = (seg.words || []).length; seg.words = (seg.words || []).filter((w) => !del.has(w)); n += before - seg.words.length; seg.text = seg.words.map((w) => w.w).join(" "); if (seg.words.length) { seg.start = seg.words[0].start; seg.end = seg.words[seg.words.length - 1].end; } }
  E.tr.segments = E.tr.segments.filter((s) => (s.words || []).length || !s.words);
  syncWords(); E.transcriptDirty = true; return n;
}
function relisten(ranges) {
  const groups = [...ranges].sort((a, b) => a.start - b.start).reduce((acc, r) => { const l = acc[acc.length - 1]; if (l && r.start <= l.end + 0.3) l.end = Math.max(l.end, r.end); else acc.push({ ...r }); return acc; }, []);
  if (!groups.length) return;
  const ctx = E.ctx, pid = E.pid, dur = E.dur;
  return (async () => {
    try {
      await flush();
      for (const g of groups) await ctx.api("POST", `/projects/${pid}/retranscribe`, { start: +Math.max(0, g.start - 0.15).toFixed(2), end: +Math.min(dur, g.end + 0.15).toFixed(2) });
      ctx.toast(groups.length > 1 ? `${groups.length} हिस्से दोबारा सुने जा रहे हैं` : "यह line दोबारा सुनी जा रही है"); E?.capSel.clear();
      await ctx.load(); ctx.render();
    } catch (err) { ctx.toast(err.message || "नहीं हुआ"); }
  })();
}

// ---------- time mapping ----------
function keeps() {
  const on = E.cuts.filter((c) => c.enabled !== false && c.end > c.start).sort((a, b) => a.start - b.start);
  const out = []; let t = 0;
  for (const c of on) { if (c.start > t) out.push([t, Math.min(c.start, E.dur)]); t = Math.max(t, c.end); }
  if (t < E.dur) out.push([t, E.dur]);
  return out;
}
function outDur() { return keeps().reduce((s, [a, b]) => s + b - a, 0); }
function outOf(src) { let o = 0; for (const [a, b] of keeps()) { if (src <= a) break; o += Math.min(src, b) - a; } return o; }
function srcOf(out) { let o = 0; for (const [a, b] of keeps()) { if (out <= o + (b - a)) return a + (out - o); o += b - a; } return E.dur; }
function cutAt(t) { return E.cuts.find((c) => c.enabled !== false && c.start <= t && t < c.end); }
// a cut is morphed when it says so, or when morph cut is on for all cuts and it did not opt out (editor-schema §10)
function morphOn(c) { const g = E.rs.effects.pro?.morph_cut || {}; return c.morph === true || (c.morph !== false && !!g.enabled && !!g.all); }
const fmt = (t) => { t = Math.round(Math.max(0, t || 0) * 10) / 10; const m = Math.floor(t / 60), s = t % 60; return `${m}:${s < 10 ? "0" : ""}${s.toFixed(1)}`; };
const fmtF = (t) => { const fps = E.p.meta?.fps || 30; const f = Math.round((t % 1) * fps); return `${fmt(Math.floor(t))}`.replace(/\.\d$/, "") + `:${f < 10 ? "0" : ""}${f}`; };

// ---------- skeleton ----------
function skeleton() {
  const { esc } = E.ctx;
  return `<div class="ed">
    <header class="ed-top">
      <a class="ibtn" href="#/" title="सभी projects">${ICON.back}</a>
      <div class="ed-title"><span id="ed-name" ${E.canEdit ? 'contenteditable="true" spellcheck="false"' : ""}>${esc(E.p.title)}</span><span id="ed-status" class="small muted"></span></div>
      <div class="ed-top-right">
        <button class="ibtn" id="ed-undo" title="Undo (Ctrl+Z)" disabled>${ICON.undo}</button><button class="ibtn" id="ed-redo" title="Redo (Ctrl+Y)" disabled>${ICON.redo}</button>
        <span id="ed-save" class="small muted"></span>
        <button class="ibtn" id="ed-keys" title="Keyboard shortcuts (?)">⌨</button>
        <button class="btn small quiet" id="ed-theme" title="एक click में पूरा look: रंग, captions, text, transitions, effects, music, आवाज़">🎨 Theme</button>
        <div class="seg" id="ratio">${["9:16", "16:9", "1:1"].map((r) => `<button data-r="${r}" class="${E.ratio === r ? "on" : ""}">${r}</button>`).join("")}</div>
        <select id="pv-plat" class="small" title="किस platform का version देखें (CTA popup अलग होते हैं)"><option value="youtube">▶ YouTube</option><option value="instagram">◎ Instagram</option><option value="facebook">f Facebook</option></select>
        <button class="btn primary" id="ed-export">${ICON.export} Export</button>
      </div>
    </header>
    <nav class="ed-tabs">${TABS.map(([id, l]) => `<button data-tab="${id}" class="${id === E.tab ? "on" : ""}">${ICON[id]}<span>${l}</span></button>`).join("")}</nav>
    <section class="ed-panel" id="ed-panel"></section><div class="ed-gutter gx" id="g-panel" title="drag करके चौड़ाई बदलें"></div>
    <section class="ed-stage">
      <div class="ed-jobs" id="ed-jobs" hidden></div>
      <div class="ed-viewport" id="viewport">
        <div class="ed-frame" id="frame">
          <div class="vclip vbgclip"><canvas id="pv-bg" hidden></canvas></div><div class="vclip" id="vclip"><div class="vpost" id="vpost"><div class="vbox" id="vbox"><div class="vrot" id="vrot"><video id="pv" playsinline preload="auto" src="${(E.p.assets.find((a) => a.kind === (E.montage ? "render" : "proxy")) || {}).url || ""}" ${E.montage ? "controls" : ""}></video><canvas id="pv-cut" hidden></canvas><canvas id="pv-lut" hidden></canvas></div></div></div></div>
          <div class="ed-mask" id="mask"></div>
          <div class="ed-safe" id="safe"></div>
          <div class="ed-ovl" id="ovl"><div id="ovl-media"></div><div id="ovl-text"></div></div>
          <div class="ed-hdl" id="hdl"></div>
          <div class="ed-cutbadge" id="cutbadge" hidden></div>
          <div class="ed-cutmedia" id="cutmedia" aria-hidden="true"></div>
          <div class="ed-frameprev" id="frameprev" hidden><img alt=""><button class="ibtn" id="frameprev-x">✕</button><span class="small">rendered frame @ <b></b></span></div>
        </div>
      </div>
      <div class="ed-transport">
        <button class="ibtn" id="t-prev" title="पिछला कट">${ICON.prev}</button>
        <button class="ibtn big" id="t-play" title="चलाएँ (space)">${ICON.play}</button>
        <button class="ibtn" id="t-next" title="अगला कट">${ICON.next}</button>
        <span class="ed-time"><b id="t-now">0:00:00</b><span class="muted"> / <span id="t-dur"></span></span></span>
        <label class="small muted chk"><input type="checkbox" id="t-skip" checked> कट छोड़कर चलाएँ</label>
        <span class="grow"></span>
        <button class="btn small quiet" id="t-in" title="I">In</button><button class="btn small quiet" id="t-out" title="O">Out</button>
        <button class="btn small" id="t-cut" title="In–Out के बीच हटाएँ">${ICON.cuts} हटाएँ</button>
        <select class="btn small quiet" id="t-speed" title="In–Out की speed"><option value="">speed…</option><option value="0.5">0.5×</option><option value="0.75">0.75×</option><option value="1.25">1.25×</option><option value="1.5">1.5×</option><option value="2">2×</option><option value="3">3×</option></select>
        <span class="muted small" id="t-marks"></span>
        <button class="btn small quiet" id="t-frame" title="इस समय का असली rendered frame (effects/body/grade सहित)">🎞 Preview frame</button>
        <button class="btn small quiet" id="t-still" title="playhead वाले frame को photo बनाकर 2 सेकंड के लिए video के ऊपर रोक दो (Freeze frame) — photo Library में भी आ जाती है">📸 Freeze frame</button>
        <button class="ibtn" id="t-full" title="Full screen (F)">⛶</button>
      </div>
    </section>
    <div class="ed-gutter gx" id="g-insp"></div><aside class="ed-inspector" id="inspector"></aside>
    <div class="ed-gutter gy" id="g-tl" title="drag करके timeline की ऊँचाई बदलें"></div><section class="ed-tl">
      <div class="ed-tl-head">
        <span class="tl-tools">
          <button class="ibtn" data-tool="split" title="Split — चुने हुए text/B-roll/audio को playhead पर दो हिस्सों में (S)">✂</button>
          <button class="ibtn" data-tool="dup" title="Duplicate (Ctrl+D)">⧉</button>
          <button class="ibtn" data-tool="del" title="हटाएँ (Del)">🗑</button>
          <button class="ibtn ${E.rs?.effects?.magnetic ? "on" : ""}" data-tool="magnet" id="tl-magnet" title="🧲 Magnetic timeline — हर track पर clips बिना खाली जगह एक के बाद एक जुड़े रहें; बीच में खींचो तो वहीं घुस जाए, हटाओ/छोटा करो तो बाद वाले खिसक आएँ">🧲</button>
          <span class="tsep"></span>
          <button class="ibtn" data-tool="video" title="Main video: crop, rotate, size">▣</button>
          <button class="ibtn" data-tool="crop" title="Crop">⌗</button>
          <button class="ibtn" data-tool="rot" title="90° घुमाएँ">⟳</button>
          <button class="ibtn" data-tool="mirror" title="Mirror">⇋</button>
          <span class="tsep"></span>
          <button class="ibtn" data-tool="fit" title="पूरा timeline दिखाएँ">⤢</button>
          <button class="ibtn" data-tool="full" title="Full screen preview (F)">⛶</button>
        </span>
        ${E.montage ? "" : `<button class="btn small quiet tlsw" id="tl-switch" title="इसी recording के कई versions — जैसे लंबा YouTube cut और 60 सेकंड का Reel">🎞 <span id="tl-name">${E.ctx.esc(tlActiveName())}</span> ▾</button>`}
        <span class="small muted" id="tl-info"></span><span class="grow"></span>
        <label class="small muted">zoom <input type="range" id="tl-zoom" min="4" max="160" value="${E.pps}"></label>
      </div>
      <div class="ed-tl-scroll" id="tl-scroll">
        <div class="ed-tl-labels" id="tl-labels"></div>
        <div class="ed-tl-body" id="tl-body"></div>
      </div>
    </section>
    <div class="ed-modal" id="ed-modal" hidden></div>
  </div>`;
}

function layoutSizes() {
  if (!E.sizes) { let sz = {}; try { sz = JSON.parse(localStorage.getItem("vividora_layout") || "{}"); } catch {} E.sizes = { panel: 320, insp: 300, tl: 300, ...sz }; }
  E.root.style.setProperty("--w-panel", E.sizes.panel + "px"); E.root.style.setProperty("--w-insp", E.sizes.insp + "px"); E.root.style.setProperty("--h-tl", E.sizes.tl + "px");
}
function bindGutters() {
  const drag = (el, key, axis, min, max, invert) => {
    el.onmousedown = (e) => { e.preventDefault(); const start = axis === "x" ? e.clientX : e.clientY; const v0 = E.sizes[key]; document.body.style.cursor = axis === "x" ? "ew-resize" : "ns-resize"; document.body.style.userSelect = "none";
      const mv = (ev) => { const d = (axis === "x" ? ev.clientX : ev.clientY) - start; E.sizes[key] = clamp(v0 + (invert ? -d : d), min, max); layoutSizes(); layoutFrame(); };
      const up = () => { document.removeEventListener("mousemove", mv); document.removeEventListener("mouseup", up); document.body.style.cursor = ""; document.body.style.userSelect = ""; try { localStorage.setItem("vividora_layout", JSON.stringify(E.sizes)); } catch {} renderTimeline(); };
      document.addEventListener("mousemove", mv); document.addEventListener("mouseup", up); };
    el.ondblclick = () => { E.sizes[key] = { panel: 320, insp: 300, tl: 300 }[key]; layoutSizes(); layoutFrame(); try { localStorage.setItem("vividora_layout", JSON.stringify(E.sizes)); } catch {} };
  };
  drag($("#g-panel", E.root), "panel", "x", 220, 620, false);
  drag($("#g-insp", E.root), "insp", "x", 220, 560, true);
  drag($("#g-tl", E.root), "tl", "y", 160, 600, true);
}
function bindStatic() {
  const { api, toast, load } = E.ctx;
  layoutSizes(); bindGutters();
  $$(".ed-tabs button", E.root).forEach((b) => (b.onclick = () => {
    const pn = $("#ed-panel", E.root);
    // phones: tapping the open tab again folds the panel away so the preview gets the room back
    if (E.tab === b.dataset.tab && matchMedia("(max-width: 640px)").matches) { pn.classList.toggle("ed-panel-collapsed"); return; }
    pn.classList.remove("ed-panel-collapsed");
    E.tab = b.dataset.tab; $$(".ed-tabs button", E.root).forEach((x) => x.classList.toggle("on", x === b)); renderPanel(); }));
  const pp = $("#pv-plat", E.root); if (pp) { pp.value = E.pvPlat || "youtube"; pp.onchange = () => { E.pvPlat = pp.value; renderOverlay(); }; }
  $$("#ratio button", E.root).forEach((b) => (b.onclick = () => { E.ratio = b.dataset.r; $$("#ratio button", E.root).forEach((x) => x.classList.toggle("on", x === b)); layoutFrame(); renderOverlay(); }));
  $("#ed-export", E.root).onclick = () => { const P = E.rs.effects.speaker; if (P?.sig && P.sig !== spkSig() && ((E.rs.effects.fxclips || []).some((c) => c._spk) || (E.rs.effects.broll || []).some((c) => c._spk))) E.ctx.toast("⚠ Speaker close-up लगाने के बाद कट बदले हैं — AI Studio → “दोबारा बैठाओ” दबा लें, नहीं तो कैमरा गलत जगह बदलेगा", 8000); E.exportOpen = true; E.reviews = null; renderExport(); };
  $("#ed-undo", E.root).onclick = undo; $("#ed-redo", E.root).onclick = redo;
  $("#ed-keys", E.root).onclick = showKeys;
  $("#ed-theme", E.root).onclick = () => showThemes();
  E.last = snapshot();
  const name = $("#ed-name", E.root);
  if (name.isContentEditable) name.onblur = async () => { const t = name.textContent.trim(); if (t && t !== E.p.title) { await api("PATCH", `/projects/${E.pid}`, { title: t }); toast("नाम बदला"); E.p.title = t; } };
  const v = $("#pv", E.root);
  // timeline sound: music / SFX / voice-over play in sync with the preview (mix.js)
  MIX.mount(E, { fx: () => E.rs.effects, outOf, outDur, libItem, video: () => $("#pv", E.root), voiceVolume: () => voiceValues().volume });
  v.onloadedmetadata = () => { layoutFrame(); renderOverlay(); };
  v.onplay = () => { $("#t-play", E.root).innerHTML = ICON.pause; MIX.start(); tick(); };
  v.onpause = () => { $("#t-play", E.root).innerHTML = ICON.play; cancelAnimationFrame(E.raf); MIX.stop(); MIX.tick(E.t); renderOverlay(); };
  v.addEventListener("seeked", cutKick); v.addEventListener("loadeddata", cutKick);
  v.addEventListener("seeked", () => E && PRO.drawBg()); v.addEventListener("loadeddata", () => E && PRO.drawBg()); v.addEventListener("ratechange", cutKick); watchFrames(v);
  $("#t-play", E.root).onclick = togglePlay;
  $("#t-prev", E.root).onclick = () => { const c = [...E.cuts].filter((c) => c.start < E.t - 0.3).sort((a, b) => b.start - a.start)[0]; seek(c ? c.start - 0.5 : 0); };
  $("#t-next", E.root).onclick = () => { const c = [...E.cuts].filter((c) => c.start > E.t + 0.05).sort((a, b) => a.start - b.start)[0]; seek(c ? c.start - 0.5 : E.dur); };
  $("#t-skip", E.root).onchange = (e) => (E.skipCuts = e.target.checked);
  $("#t-in", E.root).onclick = () => mark("in");
  $("#t-out", E.root).onclick = () => mark("out");
  $("#t-cut", E.root).onclick = addCutFromMarks;
  $("#t-frame", E.root).onclick = async () => { const fp = $("#frameprev", E.root); const btn = $("#t-frame", E.root); btn.disabled = true; btn.textContent = "बन रहा…";
    try { await flush(); const rs = JSON.parse(JSON.stringify(E.rs)); const r = await fetch(`/api/projects/${E.pid}/frame`, { method: "POST", headers: { authorization: "Bearer " + E.ctx.S.token, "content-type": "application/json" }, body: JSON.stringify({ t: E.t, render: rs, preset: E.ratio === "16:9" ? "yt-long" : E.ratio === "1:1" ? "yt-short" : "yt-short" }) });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.statusText); const blob = await r.blob(); fp.querySelector("img").src = URL.createObjectURL(blob); fp.querySelector("b").textContent = fmt(E.t); fp.hidden = false; }
    catch (err) { E.ctx.toast(err.message); } btn.disabled = false; btn.textContent = "🎞 Preview frame"; };
  $("#frameprev-x", E.root).onclick = () => ($("#frameprev", E.root).hidden = true);
  const stl = $("#t-still", E.root); if (stl) stl.onclick = async () => { if (!E.canEdit) return; if (cutAt(E.t)) return E.ctx.toast("playhead कटे हुए हिस्से पर है — उसके बाहर रखें"); stl.disabled = true;
    try { const it = await E.ctx.api("POST", `/projects/${E.pid}/still`, { t: +E.t.toFixed(2) }); E.lib = E.lib || []; E.lib.unshift(it); const st = +outOf(E.t).toFixed(2); const en = +Math.min(outDur(), st + 2).toFixed(2);
      if (en - st < 0.3) { E.ctx.toast("Photo Library में आ गई (video के आख़िर में जगह नहीं थी)"); }
      else { const b = { _id: "fz_" + uid(), id: it.id, start: st, end: en, fit: "cover", fade: false, kb: "zoom_in", kb_amount: 0.08 }; E.rs.effects.broll.push(b); touch(); select({ type: "broll", id: b._id }); E.ctx.toast("📸 Frame 2 s के लिए रुका — किनारा खींचकर लंबा/छोटा करें। आवाज़ चलती रहती है।", 5000); } }
    catch (err) { E.ctx.toast(err.message); } stl.disabled = false; };
  $("#t-speed", E.root).onchange = (e) => { const r = +e.target.value; e.target.value = ""; if (!r || !E.canEdit) return; if (E.markIn == null || E.markOut == null) return E.ctx.toast("पहले I और O से हिस्सा चुनें");
    const it = { id: uid(), start: +E.markIn.toFixed(3), end: +E.markOut.toFixed(3), rate: r }; E.speed.push(it); E.markIn = E.markOut = null; $("#t-marks", E.root).textContent = ""; touch(); select({ type: "speed", id: it.id }); };
  $("#tl-zoom", E.root).oninput = (e) => { E.pps = +e.target.value; renderTimeline(); };
  $$("[data-tool]", E.root).forEach((b) => (b.onclick = () => tool(b.dataset.tool)));
  { const sw = $("#tl-switch", E.root); if (sw) sw.onclick = () => openTimelines(); }
  const tfull = $("#t-full", E.root); if (tfull) tfull.onclick = () => toggleFull();
  document.addEventListener("fullscreenchange", () => setTimeout(() => { layoutFrame(); renderOverlay(); }, 60));
  window.addEventListener("resize", layoutFrame);
  document.addEventListener("keydown", onKey);
  bindCanvas();
  $("#tl-scroll", E.root).addEventListener("wheel", (e) => { if (e.ctrlKey) { e.preventDefault(); E.pps = clamp(E.pps * (e.deltaY < 0 ? 1.15 : 0.87), 4, 160); $("#tl-zoom", E.root).value = E.pps; renderTimeline(); } }, { passive: false });
}

// ---------- 🎨 one-click themes ----------
export async function loadThemes(ctx) {
  try { const r = await ctx.api("GET", "/presets/themes"); return { themes: r.themes || [], parts: r.parts || [], feels: r.feels || [], beats: r.beat_colours || [] }; } catch { return { themes: [], parts: [], feels: [], beats: [] }; }
}
export function themeTile(t, esc, sel) {
  return `<button class="thtile ${sel ? "on" : ""}" data-theme="${t.id}" title="${esc(t.hint || "")}">
    <span class="thsw" style="background:linear-gradient(135deg,${esc((t.swatch || [])[0] || "#444")},${esc((t.swatch || [])[1] || "#111")})"><span class="thcap" style="font-family:'${esc(t.text_font || "Poppins")}';color:${esc(t.text_color || "#fff")}">${t.emoji || "🎨"} Aa</span></span>
    <b>${esc(t.label)}</b><small>${esc(t.caption_label || "")}${t.saved ? " · ⭐ saved" : ""}</small></button>`;
}
function showThemes(forMontage) {
  const m = $("#ed-modal", E.root); const { esc, api, toast } = E.ctx;
  const x = () => { m.hidden = true; m.innerHTML = ""; if (E.exportOpen) renderExport(); };
  m.hidden = false; m.innerHTML = `<div class="modal"><div class="row between"><h2>🎨 Theme</h2><button class="ibtn" data-thx>✕</button></div><p class="small muted">लोड हो रहा है…</p></div>`;
  $("[data-thx]", m).onclick = x; m.onclick = (e) => { if (e.target === m) x(); };
  loadThemes(E.ctx).then(({ themes, parts, feels, beats }) => {
    if (m.hidden) return;
    E.themes = themes;
    const cur = E.montage ? (E.mo?.theme || "") : (E.rs.theme_id || "");
    let sel = cur || (themes[0] || {}).id; const noTr = !!E.p.transcript?.skipped || !(E.p.transcript?.segments || []).length;
    const draw = () => {
      const t = themes.find((y) => y.id === sel) || {};
      m.innerHTML = `<div class="modal themes"><div class="row between"><h2>🎨 Theme — एक click में पूरा look</h2><button class="ibtn" data-thx>✕</button></div>
        <p class="small muted">theme लगाने से रंग/grade, caption style, text style, transitions, effects, music का mood और आवाज़ का preset एक साथ लगते हैं — बाद में हर चीज़ अलग से बदल सकते हैं। ${E.montage ? "Montage में cut की रफ़्तार, effects और look भी theme से आते हैं।" : ""}</p>
        <div class="thgrid">${themes.map((y) => themeTile(y, esc, y.id === sel)).join("")}</div>
        ${t.id ? `<div class="box"><b>${t.emoji || ""} ${esc(t.label)}</b> <span class="small muted">${esc(t.hint || "")}</span>
          ${E.montage ? "" : `<div class="chips" style="margin-top:.5rem">${parts.map((p) => { const dis = p.id === "captions" && noTr; return `<label class="chip ${dis ? "" : "on"}" title="${dis ? "transcript नहीं है" : ""}"><input type="checkbox" data-thpart="${p.id}" ${dis ? "disabled" : "checked"}>${esc(p.label)}</label>`; }).join("")}</div>
          ${noTr ? `<p class="small muted">captions: transcript नहीं है — «Transcript बनाएँ» के बाद लगेगा</p>` : ""}`}
          <div class="irow" style="margin-top:.6rem">${feels.length ? field("रंग का अंदाज़ (theme कोई भी हो)", `<select id="th-feel">${feels.map((f) => `<option value="${f.id}" ${(E.thFeel || "theme") === f.id ? "selected" : ""}>${esc(f.label)}</option>`).join("")}</select>`) : ""}
          ${!E.montage && beats.length ? field("Beat पर रंग", `<select id="th-beat">${beats.map((f) => `<option value="${f.id}" ${(E.thBeat || "none") === f.id ? "selected" : ""}>${esc(f.label)}</option>`).join("")}</select>`) : ""}</div>
          <p class="small muted" style="margin:.2rem 0 0">«हल्का और चटख» = video रोशन और रंगीन रहता है, shadow कम — theme का गहरा या एक-रंग वाला असर हल्का हो जाता है।</p>
          <label class="chk small" style="margin-top:.5rem;display:flex;align-items:center;gap:.4rem"><input type="checkbox" id="th-owncol" ${E.thOwn ? "checked" : ""}> text का रंग अपना रखें <input type="color" id="th-col" value="${E.thCol || t.text_color || "#FFD400"}" ${E.thOwn ? "" : "disabled"}> <span class="muted">(theme का बाकी सब वैसा ही)</span></label>
          <div class="row" style="margin-top:.6rem;flex-wrap:wrap;gap:.4rem"><button class="btn primary" data-thapply>${E.montage ? "लगाओ और दोबारा plan बनाओ" : "इस project पर लगाएँ"}</button>
          ${E.montage ? `<button class="btn" data-thapply-only>सिर्फ़ settings बदलो</button>` : ""}
          ${t.saved ? `<button class="btn quiet small" data-thdel>🗑 saved theme हटाएँ</button>` : ""}</div></div>` : ""}
        <div class="row between" style="margin-top:.8rem"><span class="small muted">अपनी settings पसंद आईं?</span><button class="btn small" data-thsave>⭐ इस project की settings को theme की तरह save करें</button></div></div>`;
      $("[data-thx]", m).onclick = x;
      $$("[data-theme]", m).forEach((b) => (b.onclick = () => { sel = b.dataset.theme; draw(); }));
      { const oc = $("#th-owncol", m), cc = $("#th-col", m); if (oc) oc.onchange = () => { E.thOwn = oc.checked; cc.disabled = !oc.checked; }; if (cc) cc.oninput = () => { E.thCol = cc.value; };
        const fs = $("#th-feel", m), bs = $("#th-beat", m); if (fs) fs.onchange = () => { E.thFeel = fs.value; }; if (bs) bs.onchange = () => { E.thBeat = bs.value; }; }
      const apply = async (replan) => {
        const partsSel = $$("[data-thpart]", m).filter((c) => c.checked && !c.disabled).map((c) => c.dataset.thpart);
        try {
          await flush();
          const r = await api("POST", `/projects/${E.pid}/theme`, { id: sel, parts: E.montage ? ["montage", "text", "look"] : partsSel, text_color: E.thOwn ? (E.thCol || $("#th-col", m)?.value) : undefined, feel: E.thFeel || "theme", beat_colour: E.montage ? undefined : (E.thBeat || "none") });
          toast(`theme «${r.theme.label}» लगा${r.skipped?.length ? " · " + r.skipped.join("; ") : ""}`);
          if (E.montage) { const ctx = E.ctx; const mo = r.settings.montage || {}; x(); unmount(); await ctx.load(); ctx.render();
            if (replan && E && E.mo) { E.mo.theme = mo.theme || sel; Object.assign(E.mo, { pace: mo.pace, effects_level: mo.effects_level, look: mo.look, look_feel: mo.look_feel === "theme" ? "" : (mo.look_feel || "") });
              if (E.mo.clips.length && E.mo.music) { await api("POST", `/projects/${E.pid}/montage`, { ...E.mo, texts: String(E.mo.texts || "").split("\n").map((s) => s.trim()).filter(Boolean), mode: "auto", replan: true, auto_render: false, plan: null, theme: E.mo.theme }); toast("नए theme से beat plan बन रहा है ⏳"); await ctx.load(); ctx.render(); } }
            return; }
          const ctx = E.ctx; x(); unmount(); await ctx.load(); ctx.render();
        } catch (e) { toast(e.message); }
      };
      on("[data-thapply]", "onclick", () => apply(true));
      on("[data-thapply-only]", "onclick", () => apply(false));
      on("[data-thdel]", "onclick", async () => { if (!confirm("यह saved theme हटाएँ?")) return; try { await api("DELETE", `/themes/${sel}`); themes.splice(themes.findIndex((y) => y.id === sel), 1); sel = themes[0]?.id; draw(); } catch (e) { toast(e.message); } });
      on("[data-thsave]", "onclick", async () => { const name = prompt("theme का नाम", E.p.title ? `${E.p.title} look` : "मेरा theme"); if (!name) return;
        try { await flush(); const r = await api("POST", "/themes", { name, project_id: E.pid }); themes.push(r.theme); sel = r.theme.id; draw(); toast("theme save हुआ — Upload/Montage में भी चुन सकेंगे"); } catch (e) { toast(e.message); } });
      function on(q, ev, fn) { const el = $(q, m); if (el) el[ev] = fn; }
    };
    draw();
  });
}

function showKeys() {
  const m = $("#ed-modal", E.root); if (!m.hidden && m.querySelector(".shortcuts")) { m.hidden = true; m.innerHTML = ""; return; }
  m.hidden = false; m.innerHTML = PRO.shortcutsHtml(); const x = () => { m.hidden = true; m.innerHTML = ""; if (E.exportOpen) renderExport(); };
  $("[data-scx]", m).onclick = x; m.onclick = (e) => { if (e.target === m) x(); };
}
function onKey(e) {
  if (!E || e.target.closest("input,textarea,select,[contenteditable=true]")) return;
  if (PRO.onKey(e)) return;
  if (E.montage && moPlan()) { const pl = moPlan(); const i = E.moSel; const mod = e.ctrlKey || e.metaKey;
    if (mod && !e.shiftKey && (e.key === "z" || e.key === "Z")) { e.preventDefault(); return moUndo(); }
    if (mod && (e.key === "y" || (e.shiftKey && (e.key === "z" || e.key === "Z")))) { e.preventDefault(); return moUndo(true); }
    if (i != null && E.canEdit && (e.key === "Delete" || e.key === "Backspace")) { e.preventDefault(); return moOp("keep", i, false); }
    if (i != null && E.canEdit && mod && (e.key === "d" || e.key === "D")) { e.preventDefault(); return moOp("dup", i); }
    if (i != null && E.canEdit && !mod && (e.key === "s" || e.key === "S" || e.key === "c" || e.key === "C")) { e.preventDefault(); return moOp("split", i); }
    if (e.altKey && (e.key === "ArrowLeft" || e.key === "ArrowRight")) { e.preventDefault(); return moSelect(clamp((i ?? -1) + (e.key === "ArrowRight" ? 1 : -1), 0, pl.segments.length - 1)); }
    if (e.key === "Escape" && i != null && !E.exportOpen) { e.preventDefault(); return moSelect(null); } }
  const v = $("#pv", E.root); const fps = E.p.meta?.fps || 30;
  if (e.key === "?" || (e.shiftKey && e.key === "/")) { e.preventDefault(); return showKeys(); }
  { const mod = e.ctrlKey || e.metaKey; const K = e.key.toLowerCase();
    if (mod && !e.shiftKey && K === "c") { e.preventDefault(); return copyItems(false); }
    if (mod && !e.shiftKey && K === "x") { e.preventDefault(); return copyItems(true); }
    if (mod && !e.shiftKey && K === "v") { e.preventDefault(); return pasteItems(); }
    if (mod && !e.shiftKey && K === "a") { e.preventDefault(); return selectAllItems(false); }
    if (!mod && e.shiftKey && K === "a") { e.preventDefault(); return selectAllItems(true); }
    if (e.shiftKey && (e.key === "Delete" || e.key === "Backspace") && selectedSet().length) { e.preventDefault(); return deleteItems(true); } }
  if (e.altKey && (e.key === "ArrowLeft" || e.key === "ArrowRight")) { if (PRO.jumpKey(e.key === "ArrowRight" ? 1 : -1)) { e.preventDefault(); return; } }
  if ((e.key === "m" || e.key === "M") && !e.ctrlKey && !e.metaKey) { e.preventDefault(); return PRO.addMarker(e.shiftKey ? "chapter" : "note"); }
  if ((e.key === "k" || e.key === "K") && !e.ctrlKey && !e.metaKey) { e.preventDefault(); if (!PRO.keyAll()) E.ctx.toast("◆ keyframe के लिए पहले overlay clip या main video चुनें"); return; }
  if (e.code === "Space") { e.preventDefault(); togglePlay(); }
  else if (e.key === "i" || e.key === "I") mark("in");
  else if (e.key === "o" || e.key === "O") mark("out");
  else if (e.key === "ArrowLeft") { e.preventDefault(); seek(E.t - (e.shiftKey ? 1 : 1 / fps)); }
  else if (e.key === "ArrowRight") { e.preventDefault(); seek(E.t + (e.shiftKey ? 1 : 1 / fps)); }
  else if (e.key === "Delete" || e.key === "Backspace") { if (E.sel) { e.preventDefault(); deleteSel(); } }
  else if (e.key === "x" || e.key === "X") addCutFromMarks();
  else if ((e.ctrlKey || e.metaKey) && e.key === "s") { e.preventDefault(); save(true); }
  else if ((e.ctrlKey || e.metaKey) && !e.shiftKey && (e.key === "z" || e.key === "Z")) { e.preventDefault(); undo(); }
  else if ((e.ctrlKey || e.metaKey) && (e.key === "y" || (e.shiftKey && (e.key === "z" || e.key === "Z")))) { e.preventDefault(); redo(); }
  else if (e.key === "Escape") { const m = $("#ed-modal", E.root); if (m.querySelector(".shortcuts")) { m.hidden = true; m.innerHTML = ""; if (E.exportOpen) renderExport(); } else if (E.exportOpen) { E.exportOpen = false; renderExport(); } else if (E.maskEdit) { E.maskEdit = false; renderInspector(); renderOverlay(); } else select(null); }
  else if (e.key === "Home") seek(0);
  else if (e.key === "f" || e.key === "F") toggleFull();
  else if ((e.key === "s" || e.key === "S") && !e.ctrlKey && !e.metaKey) tool("split");
  else if ((e.key === "c" || e.key === "C") && !e.ctrlKey && !e.metaKey) tool("split");
  else if ((e.ctrlKey || e.metaKey) && (e.key === "d" || e.key === "D")) { e.preventDefault(); tool("dup"); }
  else if (e.key === "End") seek(E.dur);
  else if (e.key === "j" || e.key === "J") { e.preventDefault(); const v = $("#pv", E.root); if (v) { E.shuttle = Math.max(-4, (E.shuttle || 0) - 1); if (E.shuttle === 0) v.pause(); else { v.playbackRate = Math.abs(E.shuttle); if (E.shuttle < 0) seek(Math.max(0, E.t - 1 / (E.p.meta?.fps || 30))); else v.play(); } } }
  else if (e.key === "l" || e.key === "L") { e.preventDefault(); const v = $("#pv", E.root); if (v) { E.shuttle = Math.min(4, (E.shuttle || 0) + 1); if (E.shuttle === 0) v.pause(); else { v.playbackRate = Math.abs(E.shuttle); v.play(); } } }
  else if (e.key === "g" || e.key === "G") { E.snap = !E.snap; E.ctx.toast(E.snap ? "Snap on ✓" : "Snap off"); }
}
function togglePlay() { const v = $("#pv", E.root); if (!v.src) return; if (v.paused) { if (E.skipCuts) { const c = cutAt(v.currentTime); if (c) v.currentTime = c.end; } v.play(); } else v.pause(); }
function seek(t) { const v = $("#pv", E.root); E.t = clamp(t, 0, E.dur); if (v) v.currentTime = E.t; MIX.tick(E.t); renderOverlay(); renderPlayhead(); }
function tick() {
  const v = $("#pv", E.root); if (!v) return;
  E.t = v.currentTime;
  if (E.skipCuts && !v.paused && !E.playCut) { const c = cutAt(E.t); if (c) { v.currentTime = Math.min(E.dur, c.end + 0.02); E.t = v.currentTime; } }
  if (E.stopAt != null && E.t >= E.stopAt) { v.pause(); E.stopAt = null; E.playCut = false; }
  MIX.tick(E.t);
  renderOverlay(); renderPlayhead(true); PRO.drawBg();
  if (!v.paused) E.raf = requestAnimationFrame(tick);
}
function mark(which) {
  if (which === "in") E.markIn = E.t; else E.markOut = E.t;
  if (E.markIn != null && E.markOut != null && E.markOut < E.markIn) [E.markIn, E.markOut] = [E.markOut, E.markIn];
  $("#t-marks", E.root).textContent = E.markIn != null || E.markOut != null ? `${E.markIn != null ? fmt(E.markIn) : "…"} → ${E.markOut != null ? fmt(E.markOut) : "…"}` : "";
  renderTimeline();
}
function addCutFromMarks() {
  if (!E.canEdit) return;
  if (E.markIn == null || E.markOut == null || E.markOut - E.markIn < 0.05) { E.ctx.toast("पहले I और O से हिस्सा चुनें"); return; }
  const c = { id: uid(), start: +E.markIn.toFixed(3), end: +E.markOut.toFixed(3), reason: "manual", enabled: true, text: "" };
  E.cuts.push(c); E.markIn = E.markOut = null; $("#t-marks", E.root).textContent = "";
  touch(); select({ type: "cut", id: c.id }); renderTimeline();
}

// ---------- preview frame ----------
// The frame IS the output picture (9:16 / 16:9 / 1:1). The main video inside it is laid out with the
// same steps as the render (engine/effects.py transform_pre → render._frame_filter → transform_post):
// crop (source) → 90° turns + mirror → fine angle (zoomed so no corners show) → fit to the frame → size / position.
function frameRatio() { const [a, b] = E.ratio.split(":").map(Number); return a / b; }
function srcSize() { const v = $("#pv", E.root); return [v?.videoWidth || E.p.meta?.width || 1280, v?.videoHeight || E.p.meta?.height || 720]; }
function cropView() { return !!E.cropMode && !E.montage && (E.sel?.type === "video" || E.sel?.type === "seg"); }
function mainGeom(W, H) {
  const [vw, vh] = srcSize(); const t = E.rs.effects.transform || {};
  const c = t.crop && (+t.crop.w < 0.999 || +t.crop.h < 0.999) ? t.crop : { x: 0, y: 0, w: 1, h: 1 };
  const rot = (((+t.rotate || 0) % 360) + 360) % 360; const side = rot === 90 || rot === 270;
  const cw = vw * c.w, ch = vh * c.h; const ew = side ? ch : cw, eh = side ? cw : ch;
  const sr = ew / eh, dr = W / H; let dw, dh, x0, y0;
  if (Math.abs(sr - dr) / dr < 0.02) { dw = W; dh = H; x0 = 0; y0 = 0; }
  else {
    // 16:9 previews the YouTube (blur-fit) preset; the vertical ones crop to fill
    // a cropped picture is shown whole ("fit": what you selected is what you get, empty space = blur/black/colour)
    // unless the user chose "fill"; old projects without crop_fit keep filling the frame
    const fitc = t.crop_fit === "fit" && (c.w < 0.999 || c.h < 0.999);
    const cover = !fitc && (E.ratio !== "16:9" || (sr > dr && dr >= 1));
    const k = cover ? Math.max(W / ew, H / eh) : Math.min(W / ew, H / eh); dw = ew * k; dh = eh * k;
    x0 = cover ? (W - dw) * (E.rs.focus_x ?? 0.5) : (W - dw) / 2; y0 = cover ? (H - dh) * (E.rs.focus_y ?? 0.5) : (H - dh) / 2;
    const sc = cover && sr > dr * 1.15 ? spkCx() : null; if (sc != null) x0 = clamp(W / 2 - sc * dw, W - dw, 0);   // vertical: the window sits on whoever speaks
  }
  return { vw, vh, c, rot, side, dw, dh, x0, y0, t };
}
function layoutFrame() {
  const vp = $("#viewport", E.root), fr = $("#frame", E.root), v = $("#pv", E.root);
  if (!vp || !v) return;
  const [vw, vh] = srcSize(); const crop = cropView();
  const r = E.montage || crop ? vw / vh : frameRatio();
  const W0 = vp.clientWidth - 24, H0 = vp.clientHeight - 24;
  let w = W0, h = W0 / r; if (h > H0) { h = H0; w = H0 * r; }
  fr.style.width = w + "px"; fr.style.height = h + "px"; fr.classList.toggle("cropview", crop);
  E.frameBox = { x: 0, y: 0, w, h, scale: w / (r >= 1 ? 1920 : 1080) };
  $("#mask", E.root).style.cssText = "display:none";
  if (E.montage) moTextOverlay();
  $("#safe", E.root).style.cssText = `left:0;top:0;width:${w}px;height:${h}px;display:${E.ratio === "9:16" && !crop && !E.montage ? "block" : "none"}`;
  $("#ovl", E.root).style.cssText = `left:0;top:0;width:${w}px;height:${h}px;${crop ? "display:none" : ""}`;
  E.vf = videoFilter(); v.style.filter = E.vf;
  applyVideoCss();
}
function applyVideoCss() {
  const v = $("#pv", E.root), post = $("#vpost", E.root), box = $("#vbox", E.root), rot = $("#vrot", E.root); const fb = E.frameBox;
  if (!v || !post || !fb) return;
  const clip = $("#vclip", E.root);
  if (E.montage || cropView()) { // plain: the whole source fills the frame
    post.style.cssText = box.style.cssText = rot.style.cssText = "left:0;top:0;width:100%;height:100%;transform:none";
    v.style.cssText = `left:0;top:0;width:100%;height:100%;filter:${E.vf || ""}`; if (clip) clip.style.webkitMaskImage = clip.style.maskImage = ""; PRO.bgFill(null); cutCss(); renderHandles(); return;
  }
  // keyframed main transform (effects.transform.kf) → the values at the playhead
  const g = mainGeom(fb.w, fb.h); const t = PRO.mainTf();
  post.style.cssText = `left:0;top:0;width:${fb.w}px;height:${fb.h}px;transform:translate(${((+t.x || 0) * fb.w).toFixed(1)}px,${((+t.y || 0) * fb.h).toFixed(1)}px) scale(${+t.scale || 1});opacity:${t.opacity ?? 1}`;
  if (clip) { const mk = PRO.mainMaskCss(); if (clip._mk !== mk) { clip._mk = mk; clip.style.webkitMaskImage = clip.style.maskImage = mk; clip.style.webkitMaskSize = clip.style.maskSize = "100% 100%"; } }
  PRO.bgFill(g, t);
  box.style.cssText = `left:${g.x0.toFixed(1)}px;top:${g.y0.toFixed(1)}px;width:${g.dw.toFixed(1)}px;height:${g.dh.toFixed(1)}px`;
  const iw = g.side ? g.dh : g.dw, ih = g.side ? g.dw : g.dh;
  const ang = +t.angle || 0; const a = ang * Math.PI / 180;
  const k2 = Math.abs(ang) > 0.05 ? Math.abs(Math.cos(a)) + Math.abs(Math.sin(a)) * Math.max(g.dw / g.dh, g.dh / g.dw) : 1;
  rot.style.cssText = `left:50%;top:50%;width:${iw.toFixed(1)}px;height:${ih.toFixed(1)}px;transform:translate(-50%,-50%) rotate(${ang}deg) scale(${k2.toFixed(4)}) scale(${t.flip_h ? -1 : 1},${t.flip_v ? -1 : 1}) rotate(${g.rot}deg)`;
  const kk = iw / (g.vw * g.c.w);
  v.style.cssText = `left:${(-g.c.x * g.vw * kk).toFixed(1)}px;top:${(-g.c.y * g.vh * kk).toFixed(1)}px;width:${(g.vw * kk).toFixed(1)}px;height:${(g.vh * kk).toFixed(1)}px;filter:${E.vf || ""}`;
  cutCss(); renderHandles();
}

// ---------- on-canvas handles: move / scale / rotate / crop the selected thing right on the preview ----------
function canvasBox() {
  const s = E.sel; const fb = E.frameBox; if (!s || !fb) return null; const fr = $("#frame", E.root); if (!fr) return null;
  if (cropView()) { const c = (E.rs.effects.transform || {}).crop || { x: 0, y: 0, w: 1, h: 1 }; return { kind: "crop", cx: (c.x + c.w / 2) * fb.w, cy: (c.y + c.h / 2) * fb.h, w: c.w * fb.w, h: c.h * fb.h, rot: 0 }; }
  if (s.type === "video" || s.type === "seg") { const t = PRO.mainTf(); const sc = +t.scale || 1; return { kind: "video", cx: fb.w / 2 + (+t.x || 0) * fb.w, cy: fb.h / 2 + (+t.y || 0) * fb.h, w: fb.w * sc, h: fb.h * sc, rot: +t.angle || 0 }; }
  // watermark: when selected, use its on-canvas element for the box
  if (s.type === "global" && s.id === "watermark") {
    const el = $(`#ovl-media .ov-wm`, E.root); const it = selItem();
    if (!el || !it || !it.id) return null;
    const fr0 = fr.getBoundingClientRect(), r = el.getBoundingClientRect();
    return { kind: "watermark", cx: r.left + r.width / 2 - fr0.left, cy: r.top + r.height / 2 - fr0.top, w: el.offsetWidth, h: el.offsetHeight, rot: -(+it.rotate || 0) };
  }
  const el = s.type === "broll" ? $(`#ovl-media .ov-broll[data-bid="${s.id}"]`, E.root) : s.type === "title" ? $(`#ovl-text .ov-title[data-id="${s.id}"]`, E.root) : null;
  if (!el) return null; const fr0 = fr.getBoundingClientRect(), r = el.getBoundingClientRect(); const it = selItem(); if (!it) return null;
  return { kind: s.type, cx: r.left + r.width / 2 - fr0.left, cy: r.top + r.height / 2 - fr0.top, w: el.offsetWidth, h: el.offsetHeight, rot: s.type === "title" ? -(+it.rotate || 0) : PRO.clipGeom(it, outOf(E.t), fb).rot };
}
function renderHandles() {
  const L = $("#hdl", E.root); if (!L) return;
  // mask editing (✎ preview पर handles): the mask's own box replaces the clip's handles
  const mh = E.canEdit ? PRO.maskHandlesHtml() : "";
  if (mh) { if (L._key === mh) return; L._key = mh; L.innerHTML = mh; PRO.bindMaskHandles(L); return; }
  const b = E.canEdit ? canvasBox() : null; const key = b ? `${b.kind}|${b.cx.toFixed(1)}|${b.cy.toFixed(1)}|${b.w.toFixed(1)}|${b.h.toFixed(1)}|${b.rot}|${E.guides || ""}` : "";
  if (key === L._key) return; L._key = key;
  if (!b) { L.innerHTML = ""; return; }
  const crop = b.kind === "crop";
  const hs = crop ? ["nw", "n", "ne", "e", "se", "s", "sw", "w"] : ["nw", "n", "ne", "e", "se", "s", "sw", "w"];
  L.innerHTML = `<div class="hbox ${b.kind}" style="left:${(b.cx - b.w / 2).toFixed(1)}px;top:${(b.cy - b.h / 2).toFixed(1)}px;width:${b.w.toFixed(1)}px;height:${b.h.toFixed(1)}px;transform:rotate(${b.rot}deg)">`
    + hs.map((h) => `<i class="hh h-${h}" data-h="${h}"></i>`).join("") + (crop ? "" : `<i class="hrot" data-h="rot" title="घुमाएँ"></i>`) + `</div>`
    + (E.guides?.includes("v") ? `<div class="guide gv"></div>` : "") + (E.guides?.includes("h") ? `<div class="guide gh"></div>` : "")
    + (E.guides?.includes("v3l") ? `<div class="guide gv3l"></div>` : "") + (E.guides?.includes("v3r") ? `<div class="guide gv3r"></div>` : "")
    + (E.guides?.includes("h3t") ? `<div class="guide gh3t"></div>` : "") + (E.guides?.includes("h3b") ? `<div class="guide gh3b"></div>` : "")
    + (crop ? `<button class="btn small primary cropdone" id="crop-done">✓ Crop पूरा</button>` : "");
  const hb = $(".hbox", L);
  hb.onpointerdown = (e) => { if (e.button > 0) return; e.preventDefault(); e.stopPropagation(); canvasDrag(e, e.target.dataset.h || "move"); };
  const cd = $("#crop-done", L); if (cd) cd.onclick = () => { E.cropMode = false; layoutFrame(); renderOverlay(); renderInspector(); };
}
// drag on the canvas: mode = move | rot | nw/ne/se/sw (scale) | n/e/s/w + corners (crop edges)
function canvasDrag(e, mode, opts = {}) {
  if (!E.canEdit) return; const fb = E.frameBox; const fr = $("#frame", E.root).getBoundingClientRect();
  const b = canvasBox(); if (!b) return; const s = E.sel; const fx = E.rs.effects;
  const P = (ev) => [ev.clientX - fr.left, ev.clientY - fr.top]; const [px0, py0] = P(e);
  const t = fx.transform = fx.transform || {}; const it = s.type === "video" || s.type === "seg" ? t : selItem();
  // keyframe-aware: start from the values at the playhead; a property with keyframes gets a key here (auto-key)
  const st = JSON.parse(JSON.stringify(b.kind === "video" ? PRO.mainTf() : it)); const SNAP = 6;
  const ko = b.kind === "video" ? PRO.mainOwner() : b.kind === "broll" ? PRO.clipOwner(it) : null;
  const sc0 = ko ? PRO.val(ko, "scale") : 1; const rot0 = b.kind === "broll" ? b.rot : null;
  const crop0 = { x: 0, y: 0, w: 1, h: 1, ...(t.crop || {}) };
  const ang = (x, y) => Math.atan2(y - b.cy, x - b.cx) * 180 / Math.PI;
  const dist = (x, y) => Math.hypot(x - b.cx, y - b.cy) || 1;
  const a0 = ang(px0, py0), d0 = dist(px0, py0);
  const apply = (ev) => {
    const [px, py] = P(ev); const dx = px - px0, dy = py - py0; let guides = "";
    if (b.kind === "crop") {
      const c = { ...crop0 }; const fx_ = dx / fb.w, fy_ = dy / fb.h; const MIN = 0.05;
      if (mode === "move") { c.x = clamp(crop0.x + fx_, 0, 1 - c.w); c.y = clamp(crop0.y + fy_, 0, 1 - c.h); }
      else {
        if (mode.includes("w")) { const x = clamp(crop0.x + fx_, 0, crop0.x + crop0.w - MIN); c.w = crop0.x + crop0.w - x; c.x = x; }
        if (mode.includes("e")) c.w = clamp(crop0.w + fx_, MIN, 1 - crop0.x);
        if (mode.includes("n")) { const y = clamp(crop0.y + fy_, 0, crop0.y + crop0.h - MIN); c.h = crop0.y + crop0.h - y; c.y = y; }
        if (mode.includes("s")) c.h = clamp(crop0.h + fy_, MIN, 1 - crop0.y);
      }
      t.crop = Object.fromEntries(Object.entries(c).map(([k, v]) => [k, +v.toFixed(4)])); if (!t.crop_fit) t.crop_fit = "fit";
    } else if (mode === "move") {
      if (b.kind === "video") { let x = (st.x || 0) + dx / fb.w, y = (st.y || 0) + dy / fb.h;
        if (Math.abs(x * fb.w) < SNAP) { x = 0; guides += "v"; } if (Math.abs(y * fb.h) < SNAP) { y = 0; guides += "h"; }
        PRO.setVal(ko, "x", +x.toFixed(4)); PRO.setVal(ko, "y", +y.toFixed(4)); }
      else { let x = (b.cx + dx) / fb.w, y = (b.cy + dy) / fb.h;
        // snap: center
        if (Math.abs(x - 0.5) * fb.w < SNAP) { x = 0.5; guides += "v"; }
        if (Math.abs(y - 0.5) * fb.h < SNAP) { y = 0.5; guides += "h"; }
        // snap: rule of thirds (1/3, 2/3)
        if (Math.abs(x - 1/3) * fb.w < SNAP) { x = 1/3; guides += "v3l"; }
        if (Math.abs(x - 2/3) * fb.w < SNAP) { x = 2/3; guides += "v3r"; }
        if (Math.abs(y - 1/3) * fb.h < SNAP) { y = 1/3; guides += "h3t"; }
        if (Math.abs(y - 2/3) * fb.h < SNAP) { y = 2/3; guides += "h3b"; }
        if (b.kind === "title") { it.pos = "free"; it.x = +clamp(x, 0.02, 0.98).toFixed(3); it.y = +clamp(y, 0.02, 0.98).toFixed(3); }
        else if (b.kind === "watermark") { it.pos = "free"; it.x = +clamp(x, 0.02, 0.98).toFixed(3); it.y = +clamp(y, 0.02, 0.98).toFixed(3); }
        else { const to = it.to; const kx = PRO.setVal(ko, "x", +clamp(x, -0.5, 1.5).toFixed(3)); PRO.setVal(ko, "y", +clamp(y, -0.5, 1.5).toFixed(3)); if (!kx && to && st.to) { to.x = +(st.to.x + (it.x - (st.x ?? 0.5))).toFixed(3); to.y = +(st.to.y + (it.y - (st.y ?? 0.5))).toFixed(3); } } }
    } else if (mode === "rot") {
      let a = (b.kind === "title" || b.kind === "watermark" ? -(+st.rotate || 0) : b.kind === "video" ? (+st.angle || 0) : rot0) + (ang(px, py) - a0);
      a = ((a + 540) % 360) - 180; for (const q of [-180, -90, 0, 90, 180]) if (Math.abs(a - q) < 3) a = q;
      if (b.kind === "video") PRO.setVal(ko, "rotation", +clamp(a, -45, 45).toFixed(1)); else if (b.kind === "title" || b.kind === "watermark") it.rotate = +(-a).toFixed(1); else PRO.setVal(ko, "rotation", +a.toFixed(1));
    } else if (["n", "s", "e", "w"].includes(mode) && b.kind !== "crop") {
      // edge handles: free resize (non-proportional not supported for overlays — use as proportional scale)
      const k = dist(px, py) / d0;
      if (b.kind === "video") PRO.setVal(ko, "scale", +clamp((+st.scale || 1) * k, 0.2, 4).toFixed(3));
      else if (b.kind === "title") it.size = +clamp((+st.size || 0.075) * k, 0.015, 0.4).toFixed(4);
      else if (b.kind === "watermark") it.size = +clamp((+st.size || 0.14) * k, 0.03, 0.5).toFixed(4);
      else if (it.kf?.scale?.length || (it.fit || "cover") !== "free") PRO.setVal(ko, "scale", +clamp(sc0 * k, 0.05, 8).toFixed(3));
      else { it.scale = +clamp((+st.scale || 0.4) * k, 0.03, 2.5).toFixed(3); if (it.to && st.to) it.to.scale = +clamp((+st.to.scale || 0.4) * k, 0.03, 2.5).toFixed(3); }
    } else { // corner: uniform scale around the centre
      const k = dist(px, py) / d0;
      if (b.kind === "video") PRO.setVal(ko, "scale", +clamp((+st.scale || 1) * k, 0.2, 4).toFixed(3));
      else if (b.kind === "title") it.size = +clamp((+st.size || 0.075) * k, 0.015, 0.4).toFixed(4);
      else if (b.kind === "watermark") it.size = +clamp((+st.size || 0.14) * k, 0.03, 0.5).toFixed(4);
      else if (it.kf?.scale?.length || (it.fit || "cover") !== "free") PRO.setVal(ko, "scale", +clamp(sc0 * k, 0.05, 8).toFixed(3));
      else { it.scale = +clamp((+st.scale || 0.4) * k, 0.03, 2.5).toFixed(3); if (it.to && st.to) it.to.scale = +clamp((+st.to.scale || 0.4) * k, 0.03, 2.5).toFixed(3); }
    }
    PRO.refreshKfUi();
    E.guides = guides; applyVideoCss(); renderOverlay();
  };
  track(e, apply, (moved) => { E.guides = ""; if (moved) { touch(); renderInspector(); } renderHandles(); opts.done?.(moved); }, 2);
}
// pointer down on the preview: pick what is under the finger (text, overlay, else the main video) and drag it
function bindCanvas() {
  const fr = $("#frame", E.root); if (!fr || fr._bound) return; fr._bound = 1;
  fr.addEventListener("pointerdown", (e) => {
    if (e.button > 0 || E.montage || e.target.closest(".hbox,#crop-done,.ed-frameprev")) return;
    const tEl = e.target.closest(".ov-title"), bEl = e.target.closest(".ov-broll"), hk = e.target.closest(".ov-hook"), wmEl = e.target.closest(".ov-wm");
    if (hk) { e.preventDefault(); select({ type: "hook", id: "h" }); setTimeout(() => $('#inspector [data-k="text"]', E.root)?.focus(), 30); return; }
    // watermark: click selects, drag moves it freely
    if (wmEl) { e.preventDefault(); if (E.sel?.type !== "global" || E.sel.id !== "watermark") select({ type: "global", id: "watermark" });
      if (E.canEdit) { const wm = E.rs.effects.watermark; if (wm.pos !== "free") { const fr0 = fr.getBoundingClientRect(), r = wmEl.getBoundingClientRect(); wm.pos = "free"; wm.x = +((r.left + r.width / 2 - fr0.left) / E.frameBox.w).toFixed(3); wm.y = +((r.top + r.height / 2 - fr0.top) / E.frameBox.h).toFixed(3); wm.rotate = 0; renderOverlay(); } canvasDrag(e, "move"); } return; }
    if (tEl) { e.preventDefault(); const id = tEl.dataset.id; if (E.sel?.type !== "title" || E.sel.id !== id) select({ type: "title", id }); if (E.canEdit) canvasDrag(e, "move"); return; }
    if (bEl) { e.preventDefault(); const id = bEl.dataset.bid; if (E.sel?.type !== "broll" || E.sel.id !== id) select({ type: "broll", id }); const b = selItem();
      if (b && E.canEdit && b.fit !== "free") { // full-frame / PiP overlay → becomes freely movable the moment you drag it
        const x0 = e.clientX, y0 = e.clientY; const mv = (ev) => { if (Math.abs(ev.clientX - x0) + Math.abs(ev.clientY - y0) < 4) return; document.removeEventListener("pointermove", mv);
          const fb = E.frameBox, r = bEl.getBoundingClientRect(), f0 = fr.getBoundingClientRect(); Object.assign(b, { fit: "free", x: +((r.left + r.width / 2 - f0.left) / fb.w).toFixed(3), y: +((r.top + r.height / 2 - f0.top) / fb.h).toFixed(3), scale: +(r.width / fb.w).toFixed(3), rotate: 0, opacity: b.opacity ?? 1 });
          E.mkey = null; renderOverlay(); renderInspector(); E.ctx.toast("overlay अब free है — खींचें, कोने से size"); };
        const up = () => { document.removeEventListener("pointermove", mv); document.removeEventListener("pointerup", up); touch(); };
        document.addEventListener("pointermove", mv); document.addEventListener("pointerup", up); return; }
      if (E.canEdit) canvasDrag(e, "move"); return; }
    if (cropView()) { e.preventDefault(); return; }
    // empty canvas = the main video
    e.preventDefault(); if (E.sel?.type !== "video" && E.sel?.type !== "seg") select({ type: "video", id: "main" }); if (E.canEdit) canvasDrag(e, "move");
  });
}
function toggleFull() {
  const st = $(".ed-stage", E.root); if (!st) return;
  if (document.fullscreenElement) document.exitFullscreen(); else st.requestFullscreen?.().catch(() => E.ctx.toast("full screen नहीं खुला"));
}
function splitItem(it, type) {
  const fx = E.rs.effects; const ot = +outOf(E.t).toFixed(2);
  if (type === "sfx") { const len = it.dur || (libItem(it.id)?.meta?.duration || 0) / clamp(+it.speed || 1, 0.5, 2); if (!len || ot <= it.at + 0.05 || ot >= it.at + len - 0.05) return null;
    const a = ot - it.at; const sp = clamp(+it.speed || 1, 0.5, 2); const b = { ...JSON.parse(JSON.stringify(it)), _id: uid(), at: ot, trim: +((it.trim || 0) + a * sp).toFixed(2), dur: +(len - a).toFixed(2) }; it.dur = +a.toFixed(2);
      if (it.vol_kf) { const k = volKfSorted(it); it.vol_kf = k.filter((q) => q.t <= a); b.vol_kf = k.filter((q) => q.t > a).map((q) => ({ t: +(q.t - a).toFixed(2), v: q.v })); if (!it.vol_kf.length) delete it.vol_kf; if (!b.vol_kf.length) delete b.vol_kf; }
      if (it.fade_out) it.fade_out = 0; if (b.fade_in) b.fade_in = 0; fx.sfx.push(b); return b; }
  if (ot <= it.start + 0.05 || ot >= it.end - 0.05) return null;
  const b = { ...JSON.parse(JSON.stringify(it)), _id: uid(), start: ot }; it.end = ot; ({ title: fx.titles, broll: fx.broll, fxclip: fx.fxclips })[type].push(b); return b;
}
function tool(name) {
  if (E.montage && ["split", "dup", "del", "video", "crop", "rot", "mirror"].includes(name)) { if (!moPlan() || E.moSel == null) return E.ctx.toast("पहले timeline में कोई cut चुनें"); if (name === "split") moOp("split", E.moSel); else if (name === "dup") moOp("dup", E.moSel); else if (name === "del") moOp("keep", E.moSel, false); return; }
  const fx = E.rs.effects; const sel = E.sel; const it = sel && selItem();
  if (name === "full") return toggleFull();
  if (name === "magnet") return toggleMagnet();
  if (name === "fit") { const sc = $("#tl-scroll", E.root); E.pps = Math.max(4, Math.min(160, (sc.clientWidth - 140) / Math.max(1, E.dur))); const z = $("#tl-zoom", E.root); if (z) z.value = E.pps; renderTimeline(); return; }
  if (!E.canEdit) return;
  if (["video", "crop", "rot", "mirror"].includes(name)) {
    const t = fx.transform = fx.transform || {};
    if (name === "rot") t.rotate = ((+t.rotate || 0) + 90) % 360;
    if (name === "mirror") t.flip_h = !t.flip_h;
    if (name === "crop") { if (!t.crop) t.crop = { x: 0, y: 0, w: 1, h: 1 }; select({ type: E.sel?.type === "seg" ? "seg" : "video", id: E.sel?.type === "seg" ? E.sel.id : "main" }); E.cropMode = !E.cropMode; renderInspector(); layoutFrame(); renderOverlay(); return; }
    if (name !== "video") touch(); applyVideoCss(); select({ type: "video", id: "main" }); return;
  }
  if (name === "split") return splitAtPlayhead();
  if (!sel || !it) return E.ctx.toast("पहले timeline पर कोई item चुनें");
  if (name === "del") return deleteSel();
  if (name === "dup") {
    const c = { ...JSON.parse(JSON.stringify(it)), _id: uid() };
    if (["title", "broll", "fxclip"].includes(sel.type)) { const len = it.end - it.start; c.start = it.end; c.end = +Math.min(outDur(), it.end + len).toFixed(2); ({ title: fx.titles, broll: fx.broll, fxclip: fx.fxclips })[sel.type].push(c); }
    else if (sel.type === "sfx") { c.at = +(it.at + sfxSpan(it)).toFixed(2); fx.sfx.push(c); } else return;
    touch(); select({ type: sel.type, id: c._id });
  }
}
const GRADE_DEF = () => Object.fromEntries((E.ctx.S.presets?.catalog?.grade_params || []).map((p) => [p.name, p.default]));
function gradeCss(g) {
  if (!g || !Object.keys(g).length) return "";
  const D = GRADE_DEF(); const v = { ...D, ...Object.fromEntries(Object.entries(g).filter(([k, x]) => k in D && x !== "" && x != null).map(([k, x]) => [k, +x])) };
  const css = [`brightness(${(1 + v.exposure * 0.35 + v.whites * 0.08 - v.blacks * 0.05).toFixed(3)})`, `contrast(${(1 + v.contrast * 0.6 - v.fade * 0.25 - v.shadows * 0.1).toFixed(3)})`, `saturate(${Math.max(0, 1 + v.saturation + v.vibrance * 0.6).toFixed(3)})`];
  if (v.hue || v.tint) css.push(`hue-rotate(${(v.hue + v.tint * 10).toFixed(1)}deg)`);
  if (v.temperature > 0) css.push(`sepia(${(v.temperature * 0.35).toFixed(3)})`); else if (v.temperature < 0) css.push(`hue-rotate(${Math.round(v.temperature * 12)}deg)`);
  return css.join(" ");
}
function fxDef(id) { return (E.ctx.S.presets?.catalog?.effects || []).find((e) => e.id === id); }
function fxParams(def, given) { const o = {}; for (const p of def.params || []) { let v = given?.[p.name] ?? p.default; if (p.type !== "color") v = Math.max(p.min, Math.min(p.max, +v || 0)); o[p.name] = v; } return o; }
function stackCss(stack) {
  return (stack || []).filter((it) => it.enabled !== false).map((it) => { const d = fxDef(it.id); if (!d || d.preview !== "css" || !d.css) return ""; const pr = fxParams(d, it.params);
    return d.css.replace(/\{(\w+)(?::([\w.]+))?\}/g, (m, k, mode) => { let v = pr[k]; if (mode && /^px/.test(mode)) return (v * +mode.slice(2)) + "px"; if (mode && /^n/.test(mode)) return v * +mode.slice(1); return v; }); }).filter(Boolean).join(" ");
}
function captionChunks() {
  const cs = styleOf(); if (!cs || !E.words.length) return [];
  const ov = E.rs.captions || {};
  const maxW = +ov.max_words || cs.max_words || 5, maxL = +ov.max_lines || cs.max_lines || 2, maxC = (cs.max_chars || 24) * maxL;
  const out = []; let cur = [], n = 0;
  E.words.forEach((w, i) => {
    const prev = E.words[i - 1];
    if (cur.length && (cur.length >= maxW || n + w.w.length > maxC || (prev && w.start - prev.end > 0.6) || /[।.?!]$/.test(prev?.w || ""))) { out.push(cur); cur = []; n = 0; }
    cur.push(w); n += w.w.length + 1;
  });
  if (cur.length) out.push(cur);
  // end at the next line's start (an overlap hid that line's first words) and never before own start
  return out.map((ws, i) => { const nx = out[i + 1]?.[0].start; let end = ws[ws.length - 1].end + 0.15; if (nx != null && nx < end) end = nx; return { start: ws[0].start, end: Math.max(end, Math.min(ws[0].start + 0.3, nx ?? Infinity)), words: ws }; });
}
function styleOf() { return (E.ctx.S.presets?.caption_styles || []).find((s) => s.id === E.rs.caption_style); }
function renderOverlay() {
  const ovl = $("#ovl", E.root); if (!ovl || !E.frameBox) return;
  const { esc } = E.ctx; const t = E.t, ot = outOf(t); const fb = E.frameBox; const base = Math.min(fb.w, fb.h);
  const cs = styleOf(); const ov = E.rs.captions; let html = "";
  // B-roll + watermark: rebuilt only when the visible set changes (so <video> keeps playing)
  const active = E.rs.effects.broll.filter((b) => ot >= b.start && ot < b.end && (!b.platforms?.length || b.platforms.includes(E.pvPlat || "youtube")) && !(E.rs.effects.hidden_tracks || []).includes(`broll:${b.track || 0}`)).sort((a, b) => (a.track || 0) - (b.track || 0));
  const wm = E.rs.effects.watermark; const wmi = wm.id && libItem(wm.id);
  // the DOM is rebuilt only when the visible set changes; position / keyframes / mask / blend / speed are applied every frame (PRO.overlayFrame)
  const mkey = active.map((b) => `${b._id}:${b.id}:${b.fit}:${cutOn(b, libItem(b.id)) ? "c" : ""}:${b.cutout ? 1 : 0}`).join("|") + `#${wm.id}:${wm.opacity}:${wm.size}:${wm.pos}:${wm.x || ""}:${wm.y || ""}:${wm.rotate || ""}#${E.rs.effects.frame?.id}:${E.rs.effects.frame?.opacity}#${(E.lib || []).length}#${E.pvPlat || ""}` + (E.sel?.type === "broll" ? E.sel.id : "") + (E.sel?.type === "global" && E.sel.id === "watermark" ? "wm" : "");
  if (mkey !== E.mkey) {
    E.mkey = mkey; let mh = "";
    for (const b of active) {
      const item = libItem(b.id); const fit = b.fit || "cover"; const crop = fit === "cover" || fit === "pip"; const img = ["image", "sticker", "frame", "logo"].includes(item?.kind);
      const media = !item ? "" : img ? `<img src="${item.url}" draggable="false" style="width:100%;height:100%;display:block;object-fit:${crop ? "cover" : "fill"}">`
        : cutOn(b, item) ? `<div class="ov-cutslot" data-cut="${b._id}" data-fit="${fit === "free" ? "free" : "cover"}"></div>`
        : `<video src="${item.proxy_url || item.url}" muted playsinline preload="auto" style="width:100%;height:100%;display:block;object-fit:${crop ? "cover" : "fill"}${b.focus_x != null && fit === "cover" ? `;object-position:${coverPos(b.focus_x, item)}% 50%` : ""}"></video>`;
      mh += `<div class="ov-broll ${E.sel?.type === "broll" && E.sel.id === b._id ? "sel" : ""}" data-bid="${b._id}" style="position:absolute;overflow:hidden;border-radius:${fit === "pip" ? 6 : 0}px">${media}${crop ? `<span class="ov-tag">${esc(item?.name || "B-roll")}${b.cutout ? (cutOn(b, item) ? " · ✂ सिर्फ़ इंसान" : " · ✂ cutout बाकी") : ""}</span>` : ""}</div>`;
    }
    const frm = E.rs.effects.frame || {}; const frmi = frm.id && libItem(frm.id);
    if (frmi) mh += `<img src="${frmi.url}" style="position:absolute;inset:0;width:100%;height:100%;opacity:${frm.opacity ?? 1};pointer-events:none">`;
    if (wmi) {
      const wmW = (wm.size * 100).toFixed(0);
      let wmStyle;
      if (wm.pos === "free") {
        // free position: x,y = center (0-1), with rotation support
        const px = ((wm.x || 0.5) * 100).toFixed(1), py = ((wm.y || 0.5) * 100).toFixed(1);
        wmStyle = `position:absolute;width:${wmW}%;opacity:${wm.opacity};left:${px}%;top:${py}%;transform:translate(-50%,-50%) rotate(${+(wm.rotate || 0)}deg)`;
      } else {
        wmStyle = `position:absolute;width:${wmW}%;opacity:${wm.opacity};${{ tl: "left:3.5%;top:3.5%", tr: "right:3.5%;top:3.5%", bl: "left:3.5%;bottom:3.5%", br: "right:3.5%;bottom:3.5%" }[wm.pos] || "right:3.5%;top:3.5%"}`;
      }
      mh += `<div class="ov-wm ${E.sel?.type === "global" && E.sel.id === "watermark" ? "sel" : ""}" style="${wmStyle}"><img src="${wmi.url}" draggable="false" style="width:100%;display:block"></div>`;
    }
    $("#ovl-media", ovl).innerHTML = mh;
  }
  PRO.overlayFrame(ot);
  if (PRO.mainAnimated()) applyVideoCss();
  // hook
  if (E.rs.hook.text && ot < (E.rs.hook.seconds || 3)) { const hk = E.rs.hook; const hpos = { top: `top:${fb.h > fb.w ? 13 : 6}%`, center: "top:50%;transform:translateY(-50%)", bottom: "bottom:22%" }[hk.position || "top"];
    html += `<div class="ov-hook ${E.sel?.type === "hook" ? "sel" : ""}" title="क्लिक करके बदलें" style="font-size:${0.085 * base * (hk.size_scale || 1)}px;${hpos};background:${hk.bg || cs?.highlight || "#FFD400"};color:${hk.color || "#111"};font-style:${hk.italic ? "italic" : "normal"};${hk.font ? `font-family:'${hk.font}',var(--font);` : ""}">${esc(hk.text).replace(/\|/g, "<br>")}</div>`; }
  // titles (same animation tables as the render — textfx.js)
  const TP = E.ctx.S.presets?.textfx;
  for (const ti of [...E.rs.effects.titles].sort((a, b) => (a.track || 0) - (b.track || 0))) if (ot >= ti.start && ot < ti.end && !(E.rs.effects.hidden_tracks || []).includes(`text:${ti.track || 0}`)) {
    html += TFX.renderText(ti, TP, ot, fb, { selected: E.sel?.type === "title" && E.sel.id === ti._id });
  }
  // captions
  const burn = E.rs.burn_captions !== false;
  if (burn && cs) {
    const ch = captionChunks().find((c) => t >= c.start && t < c.end);
    if (ch) {
      const sc = (ov.size_scale || 1) * (E.ratio === "16:9" ? 0.8 : 1);
      const size = (cs.size || 0.06) * base * sc; const pos = ov.position || cs.position || "bottom";
      const primary = spkColorAt(ch.words[0] ? (ch.words[0].start + ch.words[0].end) / 2 : ch.start) || ov.primary || cs.primary, hl = ov.highlight || cs.highlight, font = ov.font || cs.font;
      const glow = cs.glow ? `text-shadow:0 0 ${cs.glow * base * 1.5}px ${cs.outline_color},0 0 ${cs.glow * base * 3}px ${cs.outline_color};` : "";
      const stroke = cs.outline ? `-webkit-text-stroke:${cs.outline * base * 2}px ${cs.outline_color};paint-order:stroke fill;` : "";
      const box = cs.box === "line" ? `background:${cs.box_color || "#000"}${Math.round((cs.box_alpha ?? 0.6) * 255).toString(16).padStart(2, "0")};padding:.1em .35em;border-radius:.12em;` : "";
      const words = ch.words.map((w) => {
        const active = cs.mode !== "line" && t >= w.start - 0.02 && t < (ch.words[ch.words.indexOf(w) + 1]?.start ?? ch.end);
        const past = t >= w.start;
        if (cs.mode === "typewriter" && !past) return "";
        const txt = cs.uppercase && /^[\x00-ɏ]+$/.test(w.w) ? w.w.toUpperCase() : w.w;
        if (active) return cs.box === "word" ? `<span style="background:${cs.box_color};color:${hl};padding:0 .18em;border-radius:.15em;${stroke}">${esc(txt)}</span>` : `<span style="color:${hl};${cs.mode === "pop" ? "display:inline-block;transform:scale(1.15);" : ""}${stroke}">${esc(txt)}</span>`;
        return `<span style="${stroke}">${esc(txt)}</span>`;
      }).join(" ");
      const place = pos === "center" ? "top:50%;transform:translateY(-50%)" : pos === "top" ? "top:12%" : `bottom:${E.ratio === "16:9" ? 8 : 20}%`;
      const italic = ov.italic === true || (ov.italic === "" && cs.italic); const boldOn = ov.bold === false ? 400 : (cs.bold === false ? 400 : 800);
      const spacing = ov.letter_spacing ? `letter-spacing:${ov.letter_spacing * base}px;` : "";
      html += `<div class="ov-cap" style="${place};font-family:'${font}',var(--font);font-weight:${boldOn};font-style:${italic ? "italic" : "normal"};${spacing}font-size:${size}px;color:${primary};${glow}${box}">${words}</div>`;
    }
  }
  const s2 = E.rs.effects.sub2;
  if (s2 && s2.enabled !== false && Array.isArray(s2.lines)) {
    const ln = s2.lines.find((x) => t >= x.start && t < x.end);
    if (ln) { const sz = (cs?.size || 0.06) * base * (E.rs.captions.size_scale || 1) * (E.ratio === "16:9" ? 0.8 : 1) * (s2.size || 0.8);
      const mainBottom = (E.rs.captions.position || cs?.position || "bottom") === "bottom" && E.rs.burn_captions !== false;
      const place = s2.position === "top" ? "top:7%" : mainBottom ? `bottom:max(3%, calc(${E.ratio === "16:9" ? 8 : 20}% - ${sz * 1.55}px))` : "bottom:7%";
      html += `<div class="ov-cap ov-sub2" style="${place};font-family:${["en", "es"].includes(s2.lang) ? "'Poppins'," : ""}var(--font);font-weight:600;font-size:${sz}px;color:${s2.color || "#ffe27a"};-webkit-text-stroke:${Math.max(1, base * 0.008)}px #000;paint-order:stroke fill">${esc(ln.text)}</div>`; }
  }
  $("#ovl-text", ovl).innerHTML = html;
  // effect/filter clips under the playhead change the look of the video while it plays
  const vf = videoFilter(); if (vf !== E.vf) { E.vf = vf; const v = $("#pv", E.root); if (v) v.style.filter = vf; const cv = $("#pv-cut", E.root); if (cv) cv.style.filter = vf; }
  closeupSync();
  cutOverlays(); cutSync(); lutSync();
  renderHandles();
}

// ---------- live cutout (cutout.js): the person over a new background, moving, in the preview ----------
// The main <video> keeps playing (it is the clock and the picture texture); its matte plays in a hidden
// <video> that follows it (seek on jumps / cuts, playbackRate nudges while playing) and a <canvas> on
// top of it composites both every frame. B-roll "सिर्फ़ इंसान" overlays get their own small canvas.
const alphaAsset = () => E.p.assets.find((a) => a.kind === "alpha");
// localStorage vividora_cut2d = "1" → the canvas-2D compositor (old / broken GPU drivers)
function cut2d() { try { return localStorage.getItem("vividora_cut2d") === "1"; } catch { return false; } }
function cutOn(b, item) { return !!b?.cutout && item?.kind === "broll" && !!item?.meta?.alpha?.url; }
function cutLiveWanted() { return !E.montage && !!E.rs.effects.body?.enabled && !cropView(); }
function hiddenVideo(src, loop) {
  const el = document.createElement("video"); el.muted = true; el.playsInline = true; el.preload = "auto"; el.loop = !!loop; el.crossOrigin = "anonymous";
  el.addEventListener("loadeddata", cutKick); el.addEventListener("seeked", cutKick); if (src) el.src = src;
  $("#cutmedia", E.root)?.appendChild(el); watchFrames(el); return el;
}
// requestVideoFrameCallback: which frame each <video> really shows (mediaTime) → composite only matching frames
function watchFrames(el) { if (!el.requestVideoFrameCallback) return; const cb = (_now, m) => { el._vvNew = true; el._vvT = m?.mediaTime; if (E) el.requestVideoFrameCallback(cb); }; el.requestVideoFrameCallback(cb); }
// playing: the two presented frames are the same moment (±½ frame); without rVFC fall back to the clocks
// (±1 frame; after 3 mismatches in a row draw anyway — a moving preview beats a frozen one)
function sameFrame(a, b, t, fps) {
  const ok = a._vvT != null && b._vvT != null && !a.seeking && !b.seeking ? Math.abs(a._vvT - b._vvT) <= 1.01 / fps : near(b, t, 0.12);
  b._vvMiss = ok ? 0 : (b._vvMiss || 0) + ((a._vvNew || b._vvNew) ? 1 : 0); return ok || (b._vvMiss > 3 && near(b, t, 0.3));
}
function cutCss() {
  const v = $("#pv", E.root), cv = $("#pv-cut", E.root); if (!v || !cv) return;
  v.style.opacity = ""; cv.style.cssText = v.style.cssText; cv.style.position = "absolute"; cv.style.pointerEvents = "none";
  if (E.cut?.live) v.style.opacity = "0";
  const lc = $("#pv-lut", E.root); if (lc) { lc.style.cssText = v.style.cssText; lc.style.position = "absolute"; lc.style.pointerEvents = "none"; lc.style.opacity = ""; if (E.lut?.live) { v.style.opacity = "0"; cv.style.opacity = "0"; } else cv.style.opacity = ""; }
}
// LUT live preview (approximate): draws the video — or the cutout composite — through the project .cube
function lutSync() {
  const v = $("#pv", E.root), lc = $("#pv-lut", E.root); if (!v || !lc) return;
  const fx = E.rs.effects; const id = (fx.look || "").startsWith("lut:") ? fx.look.slice(4) : "";
  const want = !!(E.lutLive && id && !E.montage); const L = E.lut || (E.lut = {});
  if (want) {
    if (!L.prev) L.prev = LUT.lutPreview(lc);
    if (L.id !== id) { L.id = id; L.cube = null; const it = libItem(id); if (it) fetch(it.url).then((r) => r.text()).then((t) => { if (L.id !== id) return; L.cube = LUT.parseCube(t); if (!L.cube) E.ctx.toast("यह LUT preview में नहीं दिख सकती (1D या अधूरी)"); cutKick(); }).catch(() => {}); }
    const vw = v.videoWidth || 1280, vh = v.videoHeight || 720; const k = Math.min(1, 1280 / Math.max(vw, vh)); const W = Math.round(vw * k), H = Math.round(vh * k);
    if (lc.width !== W || lc.height !== H) { lc.width = W; lc.height = H; }
  }
  const live = want && !!L.prev; if (L.live !== live) { L.live = live; lc.hidden = !live; cutCss(); if (live) cutKick(); }
}
function lutFrame(v, playing, dirty) {
  const L = E.lut; if (!L?.live || !L.cube) return false;
  if (!(playing || dirty || L.pend)) return false;
  const lc = $("#pv-lut", E.root); const cv = $("#pv-cut", E.root); const src = E.cut?.live && cv && !cv.hidden ? cv : v;
  L.prev.setLut(L.id, L.cube); const ok = L.prev.draw(src, E.rs.effects.lut_amount ?? 1); L.pend = !ok; return playing;
}
function cutSync() {
  const v = $("#pv", E.root), cv = $("#pv-cut", E.root); if (!v || !cv) return;
  const want = cutLiveWanted(), al = alphaAsset(), b = E.rs.effects.body || {};
  const live = want && !!al;
  if (live) {
    const C = E.cut || (E.cut = {});
    if (C.alphaId !== al.id) { C.alphaId = al.id; if (C.av) C.av.src = al.url; else C.av = hiddenVideo(al.url); }
    if (!C.comp) { C.comp = CUT.compositor(cv, { force2d: cut2d() }); cv.dataset.kind = C.comp?.kind || "none"; }
    const bgId = b.bg === "image" ? b.bg_image : b.bg === "video" ? b.bg_video : "";
    if (bgId !== C.bgId) {
      C.bgId = bgId; if (C.bgEl?.tagName === "VIDEO") { C.bgEl.pause(); C.bgEl.remove(); } C.bgEl = null;
      const it = bgId && libItem(bgId);
      if (it && b.bg === "image") { C.bgEl = new Image(); C.bgEl.crossOrigin = "anonymous"; C.bgEl.onload = cutKick; C.bgEl.src = it.url; }
      else if (it) C.bgEl = hiddenVideo(it.url, true);
      if (bgId && !it) C.bgId = null; // library not loaded yet → try again next time
    }
    // canvas pixels = what is on screen (× devicePixelRatio), never more than the proxy → less GPU work on small previews
    const vw = v.videoWidth || E.p.meta?.width || 1280, vh = v.videoHeight || E.p.meta?.height || 720;
    const shown = (parseFloat(v.style.width) || vw) * (window.devicePixelRatio || 1); const k = Math.min(1, 1280 / Math.max(vw, vh), Math.max(0.25, shown / vw));
    const W = Math.round(vw * k), H = Math.round(vh * k); if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
  } else if (E.cut?.av && !E.cut.av.paused) E.cut.av.pause();
  if (E.cut) E.cut.live = live;
  if (cv.hidden === live) { cv.hidden = !live; cutCss(); }
  cutBadge(want && !al);
  E.cutDirty = true; cutLoop();
}
function cutBadge(show) {
  const el = $("#cutbadge", E.root); if (!el) return;
  if (!show) { el.hidden = true; el._k = ""; return; }
  const mj = (E.p.jobs || []).find((j) => j.kind === "matte" && ["queued", "running"].includes(j.status));
  const key = mj ? `${mj.status}|${mj.progress}|${mj.message}` : "btn";
  el.hidden = false; if (el._k === key) return; el._k = key;
  el.innerHTML = mj ? `<span class="spin"></span><span>${mj.status === "queued" ? "Cutout queue में…" : `Cutout बन रहा है ${Math.round(mj.progress || 0)}%`}<small>${E.ctx.esc(String(mj.message || "").replace(/^cutout \d+\/\d+ · /, ""))}</small></span>`
    : `<span>✂ यह preview अभी सादा है — person cutout नहीं बना</span><button class="btn small primary" id="cutbadge-go" ${E.canEdit ? "" : "disabled"}>Cutout बनाएँ</button>`;
  const go = $("#cutbadge-go", el); if (go) go.onclick = () => startMatte();
}
const MATTE_Q = [["fast", "तेज़ (512p)"], ["balanced", "बढ़िया (720p) — सुझाया"], ["hair", "बाल/बारीकी (1080p, धीमा)"]];
function bodyStatus() {
  const { esc } = E.ctx; const alpha = alphaAsset(); const mj = (E.p.jobs || []).find((j) => j.kind === "matte" && ["queued", "running"].includes(j.status));
  const q = E.rs.effects.body?.quality || "balanced"; const dis = E.canEdit ? "" : "disabled"; const m = alpha?.meta || {};
  const head = mj ? `<p class="small">⏳ cutout ${mj.status === "queued" ? "queue में" : `बन रहा है… ${Math.round(mj.progress || 0)}%`}</p><div class="progress"><i style="width:${mj.progress || 0}%"></i></div><p class="small muted">${esc(String(mj.message || "").replace(/^cutout /, ""))}</p>`
    : alpha ? `<p class="small">✅ cutout तैयार · ${m.frames || ""} frames${m.quality ? ` · ${esc(m.quality)}` : ""}${m.ms_per_frame ? ` · ${m.ms_per_frame} ms/frame` : ""}</p>`
    : `<p class="small muted">CapCut के "Auto cutout" जैसा — चलते वीडियो में इंसान को अलग करता है (CPU पर, एक बार; 1 min ≈ 1–4 min)।</p>`;
  return `${head}<div class="row"><select id="bd-q" class="small" ${dis || (mj ? "disabled" : "")} title="quality / speed">${MATTE_Q.map(([k, l]) => `<option value="${k}" ${q === k ? "selected" : ""}>${l}</option>`).join("")}</select>
    <button class="btn small ${alpha ? "quiet" : "primary"}" id="bd-matte" ${dis || (mj ? "disabled" : "")}>${alpha ? "cutout दोबारा बनाएँ" : "Cutout बनाएँ"}</button></div>`;
}
function bindBodyStatus(root) {
  const qs = $("#bd-q", root); if (qs) qs.onchange = () => { E.rs.effects.body.quality = qs.value; touch(); };
  const bt = $("#bd-matte", root); if (bt) bt.onclick = () => { bt.disabled = true; startMatte(); };
}
// B-roll / overlay clip: "सिर्फ़ इंसान" — its own matte, cached on the library item (job matte_lib)
function brollCutoutBox(it, item, dis) {
  const { esc } = E.ctx; const a = item?.meta?.alpha;
  const j = (E.p.jobs || []).find((x) => x.kind === "matte_lib" && x.payload?.library_id === item.id && ["queued", "running"].includes(x.status));
  const st = !it.cutout ? "" : a ? `<span class="small">✅ cutout तैयार${a.ms_per_frame ? ` · ${a.ms_per_frame} ms/frame` : ""}</span>`
    : j ? `<span class="small">⏳ cutout ${j.status === "queued" ? "queue में" : `${Math.round(j.progress || 0)}%`} <span class="muted">${esc(String(j.message || "").replace(/^cutout \d+\/\d+ · /, ""))}</span></span>`
    : `<button class="btn small primary" data-libmatte="${item.id}" ${dis}>Cutout बनाएँ</button>`;
  return `<div class="box"><label class="chk"><input type="checkbox" data-k="cutout" ${it.cutout ? "checked" : ""} ${dis}> <b>सिर्फ़ इंसान (cutout)</b></label> ${st}
    ${it.cutout ? `<p class="small muted">clip का background हटकर सिर्फ़ इंसान main video पर आएगा (preview में live)।</p><div class="irow">${field(`किनारा अंदर <b>${it.edge_shrink || 0}</b>`, `<input type="range" data-k="edge_shrink" min="0" max="6" step="0.5" value="${it.edge_shrink || 0}" ${dis}>`)}${field(`नरम <b>${it.edge_feather || 0}</b>`, `<input type="range" data-k="edge_feather" min="0" max="6" step="0.5" value="${it.edge_feather || 0}" ${dis}>`)}</div>` : ""}</div>`;
}
async function ensureLibMatte(libId, force) {
  const item = libItem(libId); if (!item || (item.meta?.alpha && !force)) return;
  try { const r = await E.ctx.api("POST", `/projects/${E.pid}/matte_lib`, { library_id: libId, quality: E.rs.effects.body?.quality || "balanced" });
    if (r.job) E.ctx.toast("इस clip का cutout बन रहा है — progress ऊपर दिखेगा"); await E.ctx.load(); E.ctx.render(); }
  catch (err) { E.ctx.toast(err.message); }
}
async function startMatte(quality) {
  try { await E.ctx.api("POST", `/projects/${E.pid}/matte`, { quality: quality || E.rs.effects.body?.quality || "balanced" }); E.ctx.toast("cutout बन रहा है — progress ऊपर दिखेगा"); await E.ctx.load(); E.ctx.render(); }
  catch (err) { E.ctx.toast(err.message); }
}
function cutKick() { if (!E) return; E.cutDirty = true; cutLoop(); }
function cutLoop() { if (!E || E.cutRaf) return; const ed = E; ed.cutRaf = requestAnimationFrame(() => { ed.cutRaf = 0; if (E !== ed) return; if (cutFrame()) cutLoop(); }); }
const near = (el, t, tol) => !el.seeking && el.readyState >= 2 && Math.abs(el.currentTime - Math.min(Math.max(0, t), (el.duration || Infinity) - 0.001)) <= tol;
// one animation frame: keep the followers on the main clock and redraw what changed → true = keep looping
function cutFrame() {
  const v = $("#pv", E.root); if (!v) return false;
  // main picture buffering (readyState < 3) → hold the followers too, so they do not run ahead
  const playing = !v.paused && !v.ended && v.readyState >= 3; const fps = E.p.meta?.fps || 30; const rate = v.playbackRate || 1; const ot = outOf(v.currentTime);
  let busy = playing; const dirty = E.cutDirty; E.cutDirty = false;
  const C = E.cut;
  if (C?.live && C.comp && C.av) {
    CUT.follow(C.av, v.currentTime, playing, rate, fps);
    const b = E.rs.effects.body || {};
    if (C.bgEl?.tagName === "VIDEO" && C.bgEl.duration) { const sp = Math.max(0.25, Math.min(4, +b.bg_speed || 1)); CUT.follow(C.bgEl, (ot * sp) % C.bgEl.duration, playing, rate * sp, fps); }
    const synced = playing ? sameFrame(v, C.av, v.currentTime, fps) : near(C.av, v.currentTime, 0.6 / fps);
    const fresh = v._vvNew || C.av._vvNew || C.bgEl?._vvNew || !v.requestVideoFrameCallback;
    if ((playing ? fresh : (dirty || C.pend)) && synced) {
      const ok = C.comp.draw({ vid: v, alpha: C.av, ...CUT.bodyState(b, ot, outDur(), C.bgEl) });
      v._vvNew = C.av._vvNew = false; if (C.bgEl) C.bgEl._vvNew = false;
      C.pend = !ok; if (!ok) busy = busy || C.av.readyState < 2;
      if (ok) { const cv = $("#pv-cut", E.root); cv.dataset.draws = (+cv.dataset.draws || 0) + 1; }
    } else if (!playing && (dirty || C.pend)) { C.pend = true; busy = busy || (!C.av.error && (C.av.seeking || !synced)); }
    else if (playing && fresh) { v._vvNew = C.av._vvNew = false; const cv = $("#pv-cut", E.root); cv.dataset.skips = (+cv.dataset.skips || 0) + 1; } // frames did not match → keep the last good composite
  }
  if (lutFrame(v, playing, dirty || E.lutDirty)) busy = true; E.lutDirty = false;
  for (const [id, o] of E.cutOv || []) {
    const it = E.rs.effects.broll.find((x) => x._id === id); if (!it || !o.vid) continue;
    // the clip's own clock: trim_in + speed / ramp (same mapping as the render)
    const ct = Math.max(0, ot - (+it.start || 0)); const lt = (+it.trim_in || 0) + PRO.srcOffset(it, ct); const dur = it.trim_out != null && it.trim_out !== "" ? +it.trim_out : o.vid.duration || Infinity;
    o.cv.style.visibility = lt > dur ? "hidden" : ""; const crate = rate * PRO.speedAt(it, ct);
    CUT.follow(o.vid, lt, playing, crate, fps); CUT.follow(o.av, lt, playing, crate, fps);
    const synced = playing ? sameFrame(o.vid, o.av, lt, fps) && near(o.vid, lt, 0.3) : near(o.av, lt, 0.6 / fps) && near(o.vid, lt, 0.6 / fps);
    if (synced && (playing || dirty || o.pend)) { o.pend = !o.comp.draw({ vid: o.vid, alpha: o.av, edge: { shrink: +it.edge_shrink || 0, feather: +it.edge_feather || 0 } }); if (!o.pend) o.cv.dataset.draws = (+o.cv.dataset.draws || 0) + 1; }
    else if (!playing) { o.pend = true; busy = busy || (!o.av.error && !o.vid.error && (o.av.seeking || o.vid.seeking || !synced)); }
  }
  return busy;
}
// "सिर्फ़ इंसान" B-roll: persistent canvas + picture/matte videos per timeline item, re-attached when the overlay DOM is rebuilt
function cutOverlays() {
  E.cutOv = E.cutOv || new Map(); const seen = new Set();
  for (const slot of $$("#ovl-media .ov-cutslot", E.root)) {
    const id = slot.dataset.cut; const it = E.rs.effects.broll.find((x) => x._id === id); const item = it && libItem(it.id); if (!cutOn(it, item)) continue;
    seen.add(id); let o = E.cutOv.get(id);
    if (o && (o.libId !== item.id || o.alphaUrl !== item.meta.alpha.url)) { cutOvDrop(id); o = null; }
    if (!o) {
      const cv = document.createElement("canvas"); cv.className = "ov-cut";
      const k = Math.min(1, 960 / Math.max(item.meta?.width || 960, item.meta?.height || 540)); cv.width = Math.round((item.meta?.width || 960) * k); cv.height = Math.round((item.meta?.height || 540) * k);
      o = { cv, comp: CUT.compositor(cv, { overlay: true, force2d: cut2d() }), vid: hiddenVideo(item.url), av: hiddenVideo(item.meta.alpha.url), libId: item.id, alphaUrl: item.meta.alpha.url };
      cv.dataset.kind = o.comp?.kind || "none"; E.cutOv.set(id, o);
    }
    o.cv.style.cssText = slot.dataset.fit === "free" ? "width:100%;display:block" : "width:100%;height:100%;object-fit:cover;display:block";
    if (o.cv.parentNode !== slot) slot.appendChild(o.cv);
  }
  for (const id of [...E.cutOv.keys()]) if (!seen.has(id)) cutOvDrop(id);
  if (seen.size) cutKick();
}
function cutOvDrop(id) { const o = E.cutOv.get(id); if (!o) return; for (const el of [o.vid, o.av]) { el.pause(); el.removeAttribute("src"); el.load(); el.remove(); } o.comp?.destroy(); o.cv.remove(); E.cutOv.delete(id); }
function cutTeardown() {
  cancelAnimationFrame(E.cutRaf); E.cutRaf = 0; if (E.lut?.prev) { E.lut.prev.destroy(); E.lut = null; }
  for (const id of [...(E.cutOv?.keys() || [])]) cutOvDrop(id);
  if (E.cut) { for (const el of [E.cut.av, E.cut.bgEl]) if (el?.tagName === "VIDEO") { el.pause(); el.removeAttribute("src"); el.load(); } E.cut.comp?.destroy(); E.cut = null; }
}

// ---------- selection / inspector ----------
function select(sel) {
  if (!sel) E.multi = [];
  const wasCrop = cropView(); E.sel = sel; if (!(sel?.type === "video" || sel?.type === "seg")) E.cropMode = false;
  // a platform-only item (e.g. the Instagram "Follow" popup): show the preview of that platform so it can be seen/edited
  const it0 = sel?.type === "broll" ? selItem() : null; if (it0?.platforms?.length && !it0.platforms.includes(E.pvPlat || "youtube")) { E.pvPlat = it0.platforms[0]; const pp = $("#pv-plat", E.root); if (pp) pp.value = E.pvPlat; }
  E.root.classList.toggle("has-sel", !!sel); renderInspector(); renderTimeline(); if (wasCrop !== cropView()) layoutFrame(); renderOverlay(); renderHandles();
}
function selItem() {
  if (!E.sel) return null;
  const { type, id } = E.sel; const fx = E.rs.effects;
  if (type === "cut") return E.cuts.find((c) => c.id === id);
  if (type === "trans") { const c = E.cuts.find((x) => x.id === id); return c && c.enabled !== false && trKind(c) !== "none" ? c : null; }
  if (type === "title") return fx.titles.find((t) => t._id === id);
  if (type === "broll") return fx.broll.find((t) => t._id === id);
  if (type === "sfx") return fx.sfx.find((t) => t._id === id);
  if (type === "caption") return captionAt(id);
  if (type === "fxclip") return (fx.fxclips || []).find((t) => t._id === id);
  if (type === "seg") return segAt(id);
  if (type === "fxglob") return id === "zoom" ? (fx.zoom?.enabled ? fx.zoom : null) : id === "transition" ? ((fx.transition || "none") !== "none" ? fx : null) : id === "grade" ? (Object.keys(fx.grade || {}).length ? fx : null) : id === "stack" ? ((fx.stack || []).length ? fx : null) : null;
  if (type === "hook") return E.rs.hook;
  if (type === "video") { fx.transform = fx.transform || {}; return fx.transform; }
  if (type === "music") return fx.music.id ? fx.music : null;
  if (type === "global") return id === "watermark" ? fx.watermark : id === "frame" ? fx.frame : { look: fx.look };
  if (type === "short") return E.shorts.find((t) => t.id === id);
  if (type === "speed") return E.speed.find((t) => t.id === id);
  return null;
}
function deleteSel() {
  if (E.canEdit && multiList().length > 1) return deleteItems(false);
  if (!E.canEdit || !E.sel) return;
  const { type, id } = E.sel; const fx = E.rs.effects;
  if (type === "cut") E.cuts = E.cuts.filter((c) => c.id !== id);
  else if (type === "trans") { const c = E.cuts.find((x) => x.id === id); if (c) { c.transition = "none"; delete c.transition_dur; } }
  else if (type === "title") fx.titles = fx.titles.filter((t) => t._id !== id);
  else if (type === "broll") fx.broll = fx.broll.filter((t) => t._id !== id);
  else if (type === "sfx") fx.sfx = fx.sfx.filter((t) => t._id !== id);
  else if (type === "music") fx.music.id = "";
  else if (type === "hook") E.rs.hook.text = "";
  else if (type === "global") { if (id === "watermark") fx.watermark.id = ""; else if (id === "frame") fx.frame = { id: "", opacity: 1 }; else fx.look = "none"; }
  else if (type === "short") { E.shorts = E.shorts.filter((t) => t.id !== id); E.shortsDirty = true; }
  else if (type === "speed") E.speed = E.speed.filter((t) => t.id !== id);
  else if (type === "caption") { const c = captionAt(id); if (!c) return; deleteWords(c.words); }
  else if (type === "fxclip") fx.fxclips = (fx.fxclips || []).filter((t) => t._id !== id);
  else if (type === "seg") { const s = segAt(id); if (!s) return; E.cuts.push({ id: uid(), start: +s.a.toFixed(3), end: +s.b.toFixed(3), reason: "manual", enabled: true, text: "" }); E.splits = E.splits.filter((x) => Math.abs(x - s.a) > 0.01 && Math.abs(x - s.b) > 0.01); }
  else if (type === "fxglob") { if (id === "zoom") fx.zoom.enabled = false; else if (id === "transition") { fx.transition = "none"; fx.flash = false; } else if (id === "grade") { fx.grade = {}; fx.grade_preset = ""; fx.look = "none"; delete fx.grade_strength; delete fx.lut_amount; fx.fxclips = (fx.fxclips || []).filter((c) => c.kind !== "filter"); } else if (id === "stack") fx.stack = []; layoutFrame(); }
  else return;
  touch(); select(null); if (["caption", "fxclip", "fxglob"].includes(type)) renderPanel();
}
function snapshot() { return JSON.stringify({ rs: E.rs, cuts: E.cuts, shorts: E.shorts, speed: E.speed, splits: E.splits, tr: E.tr.segments }); }
function restore(snap) { const o = JSON.parse(snap); const trChanged = JSON.stringify(o.tr) !== JSON.stringify(E.tr.segments);
  E.rs = o.rs; E.cuts = o.cuts; E.shorts = o.shorts; E.speed = o.speed || []; E.splits = o.splits || []; if (o.tr) { E.tr.segments = o.tr; syncWords(); if (trChanged) E.transcriptDirty = true; }
  E.shortsDirty = true; E.sel = null; E.last = snap; E.dirty = true; E.ver++; clearTimeout(E.saveT); E.saveT = setTimeout(() => save(false), 800); renderPanel(); renderInspector(); renderTimeline(); layoutFrame(); renderOverlay(); updateHistoryButtons(); }
function updateHistoryButtons() { const u = $("#ed-undo", E.root), r = $("#ed-redo", E.root); if (u) u.disabled = !E.hist.length; if (r) r.disabled = !E.redo.length; }
// a change made < 400 ms ago is still waiting to become a history step: settle it first (else undo/redo skip it or lose redo)
function commitHist() { clearTimeout(E.histT); if (E.histPending != null && E.histPending !== snapshot()) { E.hist.push(E.histPending); if (E.hist.length > 60) E.hist.shift(); E.redo = []; } E.histPending = null; updateHistoryButtons(); }
function undo() { commitHist(); if (!E.hist.length) return; E.redo.push(snapshot()); restore(E.hist.pop()); }
function redo() { commitHist(); if (!E.redo.length) return; E.hist.push(snapshot()); restore(E.redo.pop()); }
function touch() {
  if (E.rs?.effects?.magnetic && !E.montage && !document.body.classList.contains("dragging")) magnetize();
  const now = snapshot(); if (E.last == null) E.last = now;
  if (now !== E.last) { clearTimeout(E.histT); if (!E.histPending) { E.histPending = E.last; } E.histT = setTimeout(() => { if (E.histPending != null && E.histPending !== snapshot()) { E.hist.push(E.histPending); if (E.hist.length > 60) E.hist.shift(); E.redo = []; updateHistoryButtons(); } E.histPending = null; }, 400); E.last = now; }
  E.dirty = true; E.ver++; $("#ed-save", E.root).textContent = "बदलाव सेव हो रहे…"; clearTimeout(E.saveT); E.saveT = setTimeout(() => save(false), 1500); renderTimeline(); renderOverlay(); }
// Saves run one after another (never two PATCHes in flight — an older one finishing last would put old edits back).
// ---- 💬 client review links: the client watches a render without logging in and pins comments to moments of it
function reviewBoxHtml() {
  const { esc } = E.ctx; const rv = E.reviews;
  if (!rv) { loadReviews(); return `<div class="box rvbox" id="rvbox"><b>💬 Client review</b> <span class="small muted">…</span></div>`; }
  if (!rv.length) return "";
  const all = rv.flatMap((r) => (r.comments || []).map((c) => ({ ...c, rid: r.id, label: r.label }))).sort((a, b) => (a.done - b.done) || a.t - b.t);
  return `<div class="box rvbox" id="rvbox"><div class="row between"><b>💬 Client review</b><button class="btn small quiet" id="rv-refresh">↻ नए comments</button></div>
    ${rv.map((r) => `<div class="row small rvlink"><span class="grow" style="flex:1;min-width:0">🔗 ${esc(r.label)} · ${(r.comments || []).length} comments${r.open ? ` · <strong>${r.open} बाकी</strong>` : ""} · ${new Date(r.expires_at).toLocaleDateString()} तक</span><button class="btn small quiet" data-rvcopy="${r.id}">Copy link</button><a class="btn small quiet" href="${esc(r.url)}" target="_blank" rel="noopener">खोलें</a>${E.canEdit ? `<button class="btn small quiet danger" data-rvdel="${r.id}" title="link बंद करें">✕</button>` : ""}</div>`).join("")}
    ${all.length ? `<ul class="rvlist">${all.map((c) => `<li class="${c.done ? "done" : ""}"><button class="btn small quiet" data-rvgo="${c.t}" title="वहाँ जाएँ">${fmtT(c.t)}</button><div class="grow" style="flex:1;min-width:0"><strong class="small">${esc(c.name)}</strong> <span class="small muted">· ${esc(c.label)}</span><div class="small" style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(c.text)}</div></div>${E.canEdit ? `<button class="btn small quiet" data-rvmk="${c.rid}:${c.id}" title="timeline पर to-do marker">📍</button><button class="btn small ${c.done ? "quiet" : ""}" data-rvdone="${c.rid}:${c.id}:${c.done ? 0 : 1}">${c.done ? "↺" : "✓ हो गया"}</button>` : ""}</li>`).join("")}</ul>` : `<p class="small muted">अभी कोई comment नहीं — link client को भेजें।</p>`}</div>`;
}
async function loadReviews(force) {
  if (!E || (E.rvLoading && !force)) return; E.rvLoading = true;
  try { const d = await E.ctx.api("GET", `/projects/${E.pid}/reviews`); if (!E) return; E.reviews = d.reviews || []; if (E.exportOpen) renderExport(); }
  catch { if (E) E.reviews = []; } finally { if (E) E.rvLoading = false; }
}
async function copyText(t) { try { await navigator.clipboard.writeText(t); return true; } catch { return false; } }
function bindReview(m) {
  const { api, toast } = E.ctx;
  $$("[data-rvnew]", m).forEach((b) => (b.onclick = async () => { b.disabled = true;
    try { const d = await api("POST", `/projects/${E.pid}/reviews`, { asset_id: b.dataset.rvnew, days: 14 }); E.reviews = [...(E.reviews || []), d.review];
      const okc = await copyText(d.review.url); toast(okc ? "🔗 Review link copy हो गया — client को WhatsApp / mail करें (14 दिन चलेगा)" : "🔗 Review link बना — नीचे “Copy link” दबाएँ", 6000); renderExport(); }
    catch (e) { toast(e.message); b.disabled = false; } }));
  $$("[data-rvcopy]", m).forEach((b) => (b.onclick = async () => { const r = (E.reviews || []).find((x) => x.id === b.dataset.rvcopy); if (r && await copyText(r.url)) toast("link copy हो गया"); else if (r) prompt("यह link copy करें", r.url); }));
  $$("[data-rvdel]", m).forEach((b) => (b.onclick = async () => { if (!confirm("यह review link बंद करें? client अब नहीं खोल पाएगा (comments भी हट जाएँगे)।")) return;
    try { await api("DELETE", `/projects/${E.pid}/reviews/${b.dataset.rvdel}`); E.reviews = E.reviews.filter((x) => x.id !== b.dataset.rvdel); renderExport(); } catch (e) { toast(e.message); } }));
  $$("[data-rvgo]", m).forEach((b) => (b.onclick = () => { E.exportOpen = false; renderExport(); seek(srcOf(+b.dataset.rvgo)); }));
  $$("[data-rvdone]", m).forEach((b) => (b.onclick = async () => { const [rid, cid, d] = b.dataset.rvdone.split(":");
    try { await api("PATCH", `/projects/${E.pid}/reviews/${rid}/comments/${cid}`, { done: d === "1" }); const c = (E.reviews.find((x) => x.id === rid)?.comments || []).find((x) => x.id === cid); if (c) c.done = d === "1"; renderExport(); } catch (e) { toast(e.message); } }));
  $$("[data-rvmk]", m).forEach((b) => (b.onclick = () => { const [rid, cid] = b.dataset.rvmk.split(":"); const c = (E.reviews.find((x) => x.id === rid)?.comments || []).find((x) => x.id === cid); if (!c) return;
    E.rs.markers = Array.isArray(E.rs.markers) ? E.rs.markers : []; if (E.rs.markers.some((x) => x.rv === cid)) return toast("यह marker पहले से है");
    E.rs.markers.push({ id: "m" + uid().slice(0, 6), t: c.t, label: `💬 ${c.name}: ${c.text}`.slice(0, 120), kind: "todo", color: "#f97316", rv: cid }); touch(); renderTimeline(); toast("📍 to-do marker लगा"); }));
  const rf = $("#rv-refresh", m); if (rf) rf.onclick = () => loadReviews(true);
}

// ---- 🌐 bilingual captions: the transcript translated once (server: LLM or IndicTrans2), kept in effects.sub2 on the
// source timeline, so it follows every later cut; the render puts it under the spoken-language captions.
const SUB2_LANGS = [["en", "English"], ["hi", "हिन्दी"], ["bn", "বাংলা"], ["mr", "मराठी"], ["gu", "ગુજરાતી"], ["pa", "ਪੰਜਾਬੀ"], ["ta", "தமிழ்"], ["te", "తెలుగు"], ["kn", "ಕನ್ನಡ"], ["ml", "മലയാളം"], ["ur", "اردو"], ["es", "Español"], ["ar", "العربية"]];
function sub2Html(dis) {
  const { esc } = E.ctx; const s2 = E.rs.effects.sub2 || {}; const n = (s2.lines || []).length;
  return `<h4>🌐 दूसरी भाषा में भी captions</h4>
    <p class="small muted">बोली गई line के नीचे उसका अनुवाद — दूसरी भाषा वाले दर्शक भी समझें (YouTube / Reels पर reach बढ़ती है)।</p>
    <div class="irow">${field("भाषा", `<select id="s2-lang" ${dis}>${SUB2_LANGS.map(([k, l]) => `<option value="${k}" ${(s2.lang || "en") === k ? "selected" : ""}>${l}</option>`).join("")}</select>`)}${field("", `<button class="btn small" id="s2-go" ${dis}>${n ? "🔁 फिर से अनुवाद" : "🌐 अनुवाद करो"}</button>`)}</div>
    ${n ? `<div class="irow"><label class="chk small"><input type="checkbox" id="s2-on" ${s2.enabled !== false ? "checked" : ""} ${dis}> दिखाओ (${n} lines · ${esc((SUB2_LANGS.find((x) => x[0] === s2.lang) || [, s2.lang])[1])})</label></div><div class="irow">${field("जगह", `<select id="s2-pos" ${dis}><option value="below" ${s2.position !== "top" ? "selected" : ""}>captions के नीचे</option><option value="top" ${s2.position === "top" ? "selected" : ""}>ऊपर</option></select>`)}${field("रंग", `<input type="color" id="s2-color" value="${s2.color || "#ffe27a"}" ${dis}>`)}${field("आकार", `<input type="range" id="s2-size" min="0.5" max="1.2" step="0.02" value="${s2.size || 0.8}" ${dis}>`)}</div>
    <details class="small"><summary>अनुवाद देखें / सुधारें</summary><div class="s2-lines">${(s2.lines || []).map((ln, i) => `<div class="irow"><span class="muted" style="min-width:3.2em">${fmtT(ln.start)}</span><input data-s2i="${i}" value="${esc(ln.text)}" ${dis}></div>`).join("")}</div></details>
    <div class="irow"><button class="btn small quiet" id="s2-srt">⬇ अनुवाद .srt</button><button class="btn small quiet danger" id="s2-del" ${dis}>हटाओ</button></div>` : ""}`;
}
function fmtT(t) { t = Math.max(0, +t || 0); const m = Math.floor(t / 60), s = Math.floor(t % 60); return `${m}:${String(s).padStart(2, "0")}`; }
function bindSub2(panel) {
  const on = (sel, ev, fn) => { const el = $(sel, panel); if (el) el[ev] = fn; };
  const cfg = () => (E.rs.effects.sub2 = E.rs.effects.sub2 || {});
  on("#s2-go", "onclick", async (ev) => { const b = ev.target; const lang = $("#s2-lang", panel).value; b.disabled = true; b.textContent = "⏳ अनुवाद हो रहा है…";
    try { const r = await E.ctx.api("POST", `/projects/${E.pid}/captions/translate`, { lang });
      Object.assign(cfg(), { lang: r.lang, lines: r.lines, enabled: true }); touch(); renderPanel(); E.ctx.toast(`🌐 ${r.lines.length} lines का अनुवाद हो गया — export में captions के नीचे दिखेगा`, 5000); }
    catch (e) { b.disabled = false; b.textContent = "🌐 अनुवाद करो"; E.ctx.toast(e.message || "अनुवाद नहीं हुआ", 7000); } });
  on("#s2-on", "onchange", (ev) => { cfg().enabled = ev.target.checked; touch(); renderOverlay(); });
  on("#s2-pos", "onchange", (ev) => { cfg().position = ev.target.value; touch(); renderOverlay(); });
  on("#s2-color", "oninput", (ev) => { cfg().color = ev.target.value; touch(); renderOverlay(); });
  on("#s2-size", "oninput", (ev) => { cfg().size = +ev.target.value; touch(); renderOverlay(); });
  $$("[data-s2i]", panel).forEach((el) => { el.onchange = () => { const ln = (cfg().lines || [])[+el.dataset.s2i]; if (ln) { ln.text = el.value.trim(); touch(); renderOverlay(); } }; });
  on("#s2-del", "onclick", () => { if (!confirm("अनुवाद वाले captions हटाएँ?")) return; delete E.rs.effects.sub2; touch(); renderPanel(); renderOverlay(); });
  on("#s2-srt", "onclick", () => { const t = (x) => { const ms = Math.round(x * 1000); const p = (n, l = 2) => String(n).padStart(l, "0"); return `${p(Math.floor(ms / 3600000))}:${p(Math.floor(ms / 60000) % 60)}:${p(Math.floor(ms / 1000) % 60)},${p(ms % 1000, 3)}`; };
    const s2 = cfg(); const srt = (s2.lines || []).map((ln, i) => `${i + 1}\n${t(ln.start)} --> ${t(ln.end)}\n${ln.text}\n`).join("\n");
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([srt], { type: "text/plain" })); a.download = `captions-${s2.lang || "xx"}.srt`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); });
}

function save(loud) {
  if (!E || !E.canEdit) return Promise.resolve(true);
  const ed = E; clearTimeout(ed.saveT);
  ed.saveQ = (ed.saveQ || Promise.resolve(true)).then(() => doSave(ed, loud));
  return ed.saveQ;
}
// Everything the user did so far is on the server (used before render / shorts / AI calls).
async function flush() { if (!E) return true; const ed = E; clearTimeout(ed.saveT); if (ed.saveQ) await ed.saveQ; if (ed.dirty || ed.transcriptDirty || ed.shortsDirty) return save(false); return true; }
async function doSave(ed, loud) {
  const { api, toast } = ed.ctx; const live = () => E === ed;
  if (ed.locked) return false;
  const ver = ed.ver; const rs = JSON.parse(JSON.stringify(ed.rs));
  const body = { settings: { render: rs }, edl: { cuts: ed.cuts, speed: ed.speed, splits: ed.splits } };
  const sentShorts = ed.shortsDirty, sentTr = ed.transcriptDirty;
  if (sentShorts) body.meta = { shorts: ed.shorts };
  // rev = the transcript version these edits started from (server merges re-listened lines into it)
  if (sentTr) { body.transcript = JSON.parse(JSON.stringify(ed.tr)); if (ed.tr.rev != null) body.rev = ed.tr.rev; }
  ed.saving = true;
  try {
    const p = await api("PATCH", `/projects/${ed.pid}`, body);
    if (sentShorts) { ed.shortsSeen = JSON.stringify(p.meta?.shorts || ed.shorts); if (ed.ver === ver) ed.shortsDirty = false; }
    if (sentTr) { ed.trSrv = JSON.stringify(p.transcript?.segments || []); if (p.transcript?.rev != null) ed.tr.rev = p.transcript.rev;
      if (JSON.stringify(ed.tr.segments) === JSON.stringify(body.transcript.segments)) ed.transcriptDirty = false;
      // the server merged re-listened lines into our edit → take its result if nothing changed meanwhile
      if (!ed.transcriptDirty && trCanon(p.transcript?.segments) !== trCanon(body.transcript.segments)) { ed.tr = JSON.parse(JSON.stringify(p.transcript)); ed.tr.segments = ed.tr.segments || []; if (live()) { syncWords(); renderTimeline(); renderOverlay(); } } }
    ed.p = p;
    if (ed.ver === ver) ed.dirty = false;
    ed.savedVer = ver;
    if (live()) { $("#ed-save", ed.root).textContent = ed.dirty ? "बदलाव सेव हो रहे…" : "सेव ✓"; if (loud) toast("सेव हुआ"); }
    return true;
  } catch (err) { if (live()) { $("#ed-save", ed.root).textContent = "सेव नहीं हुआ"; toast("सेव नहीं हुआ: " + err.message); } return false; }
  finally { ed.saving = false; }
}
function field(label, inner) { return `<div class="ifield"><label>${label}</label>${inner}</div>`; }
// ── Supporting clips of a talk (podcast): upload them, Vividora finds where each one belongs ──
const SUP_HOW = { time: ["⏱ आपके लिखे समय पर", "ok"], ai: ["🤖 AI ने बात से मिलाया", "ok"], words: ["🎯 नाम / note के शब्द बोले गए", "ok"], look: ["👁 तस्वीर देखकर मिलाया (CLIP — जाँच लें)", "ok"], order: ["↔ नाम के क्रम में (अंदाज़ा — जाँच लें)", "warn"], none: ["❓ जगह नहीं मिली — note लिखें या समय डालें", "err"] };
function supState() { if (!E.sup) E.sup = { clips: [], res: null, layout: "cover", spread: true, img: 4, vid: 6, busy: false }; E.sup.clips = E.sup.clips.filter((c) => libItem(c.id)); return E.sup; }
function supHtml(dis) {
  const { esc } = E.ctx; const S = supState(); const pool = (E.lib || []).filter((x) => (x.kind === "broll" || x.kind === "image") && x.source !== "starter" && !S.clips.some((c) => c.id === x.id));
  const R = S.res; const placed = R ? R.filter((r) => r.start != null).length : 0;
  return `<div class="ph"><h3>📎 Podcast की supporting clips</h3><span class="small muted">अपने-आप सही जगह</span></div>
    <p class="small muted">मुख्य video यह रहा। अब उससे जुड़ी <b>clips और photos</b> यहाँ डालें — Vividora आपकी बात सुनकर (transcript से) हर clip को वहीं लगाता है जहाँ आप उसके बारे में बोल रहे हैं। Gemini की key हो तो Vividora हर clip को <b>खोलकर देखता</b> भी है (उसमें क्या दिख रहा है), इसलिए <code>IMG_5521.jpg</code> जैसा नाम भी चल जाता है। key न हो तो file का नाम साफ़ रखें (<code>taj mahal.jpg</code>) या नीचे एक-दो शब्द लिख दें; बिल्कुल पक्का समय चाहिए तो <code>1:23</code> लिख दें।</p>
    <div class="irow" style="flex-wrap:wrap;gap:.35rem"><label class="btn small primary ${dis ? "disabled" : ""}">＋ clips / photos upload<input type="file" id="sup-up" accept="video/*,image/*" multiple hidden ${dis}></label>
      ${pool.length ? `<select id="sup-pick" ${dis}><option value="">Library से जोड़ें…</option>${pool.slice(0, 200).map((x) => `<option value="${x.id}">${x.kind === "image" ? "🖼" : "🎞"} ${esc(x.name.slice(0, 40))}</option>`).join("")}</select>` : ""}</div>
    <div id="lib-progress"></div>
    ${S.clips.length ? `<ul class="plist suplist">${S.clips.map((c, i) => { const it = libItem(c.id); const img = it.kind === "image"; return `<li data-sup="${i}"><span class="supth" style="background-image:url('${img ? it.url : it.url.replace("/file?", "/frame?") + "&at=0.5"}')"></span><span class="grow" style="min-width:0"><span class="small" style="display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${img ? "🖼" : "🎞"} ${esc(it.name)}</span><input class="sup-note" value="${esc(c.note || "")}" placeholder="यह किस बारे में है? (या समय 1:23)" ${dis}></span><button class="ibtn sup-x" title="list से हटाएँ" ${dis}>✕</button></li>`; }).join("")}</ul>
      <div class="irow" style="flex-wrap:wrap;gap:.4rem;align-items:center"><select id="sup-layout" ${dis}><option value="cover" ${S.layout === "cover" ? "selected" : ""}>पूरी screen पर</option><option value="pip" ${S.layout === "pip" ? "selected" : ""}>छोटी खिड़की (आप दिखते रहें)</option></select>
        <label class="small">photo <input type="number" id="sup-img" min="1.5" max="15" step="0.5" value="${S.img}" style="width:58px" ${dis}> s</label><label class="small">clip <input type="number" id="sup-vid" min="1.5" max="30" step="0.5" value="${S.vid}" style="width:58px" ${dis}> s तक</label></div>
      <label class="chk small"><input type="checkbox" id="sup-spread" ${S.spread ? "checked" : ""} ${dis}> जिनकी जगह न मिले उन्हें नाम के क्रम में (1, 2, 3…) बीच-बीच में लगा दो</label>
      <div class="irow" style="margin-top:.4rem"><button class="btn primary" id="sup-go" ${dis} ${S.busy ? "disabled" : ""}>${S.busy ? "⏳ बात से मिला रहे हैं…" : "🔍 सही जगह ढूँढो"}</button>${R && placed ? `<button class="btn" id="sup-apply" ${dis}>✅ ${placed} को timeline पर लगाओ</button>` : ""}</div>` : `<p class="small muted">अभी कोई supporting clip नहीं चुनी।</p>`}
    ${R ? `<p class="small ${placed === R.length ? "muted" : ""}">${placed}/${R.length} की जगह मिली${S.ai ? " · AI ने बात समझकर मिलाया" : S.aiOn ? " · शब्दों से मिलाया" : ` · AI की key नहीं है (<a href="#/api">API & Keys</a> में Gemini डालें तो बात का मतलब समझकर मिलाएगा), अभी सिर्फ़ शब्दों से मिलाया`}। समय बदलना हो तो नीचे बदलें, फिर “लगाओ” दबाएँ।</p>
      ${[...R.keys()].sort((a, b) => (R[a].start ?? 1e9) - (R[b].start ?? 1e9)).map((i) => { const r = R[i]; const [lab, cls] = SUP_HOW[r.how] || SUP_HOW.none; return `<div class="box aicard suprow ${r.start == null ? "off" : ""}" data-supr="${i}"><div class="row between"><b class="small" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0">${r.kind === "image" ? "🖼" : "🎞"} ${esc(r.name)}</b><span class="small sup-how ${cls}">${lab}</span></div>
        ${r.seen ? `<p class="small" style="margin:.15rem 0;opacity:.85">👁 दिखता है: ${esc(r.seen.slice(0, 110))}</p>` : ""}
        ${r.line ? `<p class="small muted">“${esc(r.line.slice(0, 130))}”</p>` : ""}
        <div class="irow" style="align-items:center;gap:.35rem"><span class="small muted">कब</span><input type="number" class="supr-t" min="0" step="0.5" value="${r.start == null ? "" : (+r.start).toFixed(1)}" placeholder="—" style="width:76px" ${dis}><span class="small muted">s · ${r.start == null ? "" : fmt(r.start)}</span><span class="grow"></span>${r.start != null ? `<button class="btn small quiet supr-seek">यहाँ जाएँ</button>` : ""}</div></div>`; }).join("")}` : ""}`;
}
function supBind(panel) {
  const S = supState(); const { api, toast } = E.ctx; const re = () => { const sc = panel.scrollTop; renderPanel(); panel.scrollTop = sc; };
  const up = $("#sup-up", panel); if (up) up.onchange = async () => { const files = [...up.files]; if (!files.length) return; let n = 0;
    for (const f of files) { const isImg = f.type.startsWith("image/") || /\.(jpe?g|png|webp|heic|gif)$/i.test(f.name); if (!isImg && !f.type.startsWith("video/") && !/\.(mp4|mov|mkv|webm|m4v|avi)$/i.test(f.name)) { toast(`${f.name}: video या photo नहीं है — छोड़ दिया`); continue; }
      const d = await libUpload(isImg ? "image" : "broll", f); if (d?.id) { S.clips.push({ id: d.id, note: "" }); n++; } }
    S.res = null; if (n) toast(`${n} supporting file जुड़ी — अब “सही जगह ढूँढो” दबाएँ`); re(); };
  const pk = $("#sup-pick", panel); if (pk) pk.onchange = () => { if (!pk.value) return; S.clips.push({ id: pk.value, note: "" }); S.res = null; re(); };
  $$("[data-sup]", panel).forEach((li) => { const i = +li.dataset.sup; $(".sup-note", li).oninput = (e) => { S.clips[i].note = e.target.value; }; $(".sup-x", li).onclick = () => { S.clips.splice(i, 1); S.res = null; re(); }; });
  const bind = (q, k, num) => { const el = $(q, panel); if (el) el.onchange = () => { S[k] = el.type === "checkbox" ? el.checked : num ? clamp(+el.value || 4, 1.5, 30) : el.value; }; };
  bind("#sup-layout", "layout"); bind("#sup-img", "img", true); bind("#sup-vid", "vid", true); bind("#sup-spread", "spread");
  const go = $("#sup-go", panel); if (go) go.onclick = async () => { if (!S.clips.length) return; S.busy = true; re();
    try { const r = await api("POST", `/projects/${E.pid}/support/match`, { clips: S.clips.map((c) => ({ id: c.id, note: c.note || "" })), spread: S.spread, image_seconds: S.img, video_seconds: S.vid });
      S.res = r.placements; S.ai = r.ai; S.aiOn = r.ai_on; toast(r.placed ? `${r.placed}/${r.total} clips की जगह मिली — देखकर “लगाओ” दबाएँ` : "किसी की जगह नहीं मिली — हर clip के नीचे एक-दो शब्द लिखें", 5000); } catch (err) { toast(err.message, 6000); }
    S.busy = false; re(); };
  $$("[data-supr]", panel).forEach((row) => { const r = S.res[+row.dataset.supr];
    $(".supr-t", row).onchange = (e) => { const len = (r.end ?? 0) - (r.start ?? 0) || (r.kind === "image" ? S.img : S.vid); if (e.target.value === "") { r.start = r.end = null; r.how = "none"; } else { r.start = clamp(+e.target.value || 0, 0, Math.max(0, E.dur - 0.5)); r.end = r.start + len; r.how = "time"; r.line = ""; } re(); };
    const sk = $(".supr-seek", row); if (sk) sk.onclick = () => seek(r.start + 0.05); });
  const ap = $("#sup-apply", panel); if (ap) ap.onclick = () => { const fx = E.rs.effects; fx.broll = (fx.broll || []).filter((b) => !b._sup); let n = 0;
    // on the edited timeline (cuts removed) the clips come closer together: none may run into the next one
    const list = S.res.filter((r) => r.start != null && libItem(r.id)).map((r) => ({ r, st: +outOf(r.start).toFixed(2), len: Math.max(1, r.end - r.start) })).sort((x, y) => x.st - y.st);
    list.forEach((x, k) => { const nxt = list[k + 1]; const en = +Math.min(outDur(), x.st + x.len, nxt ? nxt.st - 0.1 : 1e9).toFixed(2); if (en - x.st < 0.6) return;
      fx.broll.push({ _id: "sup_" + uid(), _sup: x.r.id, id: x.r.id, start: x.st, end: en, fit: S.layout === "pip" ? "pip" : "cover", pos: "tr" }); n++; });
    touch(); renderTimeline(); toast(`${n} supporting clips timeline पर लग गईं — हर एक को खींचकर खिसका सकते हैं (Ctrl+Z से वापस)`, 5000); re(); };
}
// ── AI music: background music from a description (engine/aimusic.py, fal.ai — paid per minute of music) ──
const AIM_MOODS = [["podcast", "Podcast के नीचे"], ["calm", "शांत / soft"], ["motivational", "Motivational / जोश"], ["corporate", "Corporate / साफ़-सुथरा"], ["lofi", "Lo-fi / chill"], ["emotional", "भावुक / emotional"], ["energetic", "तेज़ / energetic"], ["suspense", "Suspense / रहस्य"], ["indian", "भारतीय / Indian"], ["devotional", "भक्ति / peaceful"]];
const AIM_GENRES = [["", "Genre — कोई नहीं"], ["bollywood", "Bollywood"], ["punjabi", "Punjabi / Bhangra"], ["sufi", "Sufi"], ["rap", "Desi rap"], ["edm", "EDM"], ["acoustic", "Acoustic"], ["phonk", "Phonk"], ["devotional", "भजन / Devotional"]];
const AIM_LANGS = [["hi", "हिंदी"], ["en", "English"], ["pa", "Punjabi"], ["ur", "Urdu"], ["bn", "Bengali"], ["mr", "Marathi"], ["ta", "Tamil"], ["te", "Telugu"]];
function aimState() { if (!E.aim) E.aim = { mood: "calm", text: "", secs: 0, busy: false, msg: "", err: "", engine: "", song: false, genre: "", lang: "hi", lyrics: "", info: null };
  if (!E.aim.secs) E.aim.secs = clamp(Math.round(outDur() || 60), 10, 240);
  if (!E.aim.info && !E.aim._loading) { E.aim._loading = true; E.ctx.api("GET", "/music/moods").then((r) => { E.aim.info = r; if (!E.aim.engine) E.aim.engine = r.engine; if (E.tab === "audio") { const pn = $("#ed-panel", E.root); const sc = pn?.scrollTop; renderPanel(); if (pn) pn.scrollTop = sc; } }).catch(() => {}); }
  return E.aim; }
function aimHtml(dis) {
  const { esc } = E.ctx; const A = aimState(); const engs = A.info?.engines || []; const eng = engs.find((e) => e.id === A.engine) || engs[0];
  const songs = eng ? eng.songs : true; const usd = eng ? eng.usd_min * A.secs / 60 : 0.02 * A.secs / 60;
  return `<div class="box audioctl"><b>🎼 AI से नया music या गाना बनाओ</b> <span class="small muted">${usd ? "लगभग $" + usd.toFixed(3) : "free (अपना server)"}</span>
    <p class="small muted">नया बना music copyright-free होता है। <b>Instrumental</b> = बिना आवाज़ का background; <b>गाना</b> = lyrics और आवाज़ के साथ (ACE-Step 1.5)। बनते ही Library में आता है और इस video पर लग जाता है।</p>
    ${engs.length ? `<select id="aim-eng" ${dis} style="width:100%;margin-bottom:.35rem">${engs.map((e) => `<option value="${e.id}" ${e.id === A.engine ? "selected" : ""} ${e.ready ? "" : "disabled"}>${esc(e.label)}${e.ready ? "" : " — सेट नहीं"}</option>`).join("")}</select>` : ""}
    <div class="irow" style="gap:.35rem;margin-bottom:.35rem"><label class="small"><input type="radio" name="aim-kind" value="0" ${A.song ? "" : "checked"} ${dis}> Instrumental</label>
      <label class="small" ${songs ? "" : 'style="opacity:.45" title="यह engine सिर्फ़ instrumental बनाता है"'}><input type="radio" name="aim-kind" value="1" ${A.song && songs ? "checked" : ""} ${songs ? dis : "disabled"}> 🎤 गाना (lyrics के साथ)</label></div>
    <div class="irow" style="flex-wrap:wrap;gap:.35rem;align-items:center"><select id="aim-mood" ${dis}>${AIM_MOODS.map(([k, l]) => `<option value="${k}" ${A.mood === k ? "selected" : ""}>${l}</option>`).join("")}</select>
      <select id="aim-genre" ${dis}>${AIM_GENRES.map(([k, l]) => `<option value="${k}" ${A.genre === k ? "selected" : ""}>${l}</option>`).join("")}</select>
      <label class="small"><input type="number" id="aim-secs" min="10" max="${eng && eng.id === "cassette" ? 180 : 240}" step="5" value="${A.secs}" style="width:64px" ${dis}> s</label></div>
    <input id="aim-text" value="${esc(A.text)}" placeholder="${A.song ? "गाना किस बारे में: जैसे “माँ का प्यार”, “दोस्ती”, “gym motivation”" : "और बताना हो तो: जैसे “हल्की बाँसुरी, धीमी ताल” (ज़रूरी नहीं)"}" style="width:100%;margin-top:.35rem" ${dis}>
    ${A.song && songs ? `<div class="irow" style="gap:.35rem;margin-top:.35rem"><select id="aim-lang" ${dis}>${AIM_LANGS.map(([k, l]) => `<option value="${k}" ${A.lang === k ? "selected" : ""}>${l}</option>`).join("")}</select><span class="small muted">आवाज़ की भाषा</span></div>
      <textarea id="aim-lyrics" rows="5" style="width:100%;margin-top:.35rem;font-size:.82rem" placeholder="Lyrics खुद लिखें — [Verse] [Chorus] जैसे टैग अलग line में। ख़ाली छोड़ें तो AI ऊपर के topic पर नए lyrics लिखेगा${A.info && !A.info.ai_lyrics ? " (इसके लिए Gemini/Claude key चाहिए)" : ""}." ${dis}>${esc(A.lyrics)}</textarea>` : ""}
    <div class="irow" style="margin-top:.4rem"><button class="btn" id="aim-go" ${dis} ${A.busy ? "disabled" : ""}>${A.busy ? "⏳ " + esc(A.msg || "बन रहा है…") : A.song && songs ? "🎤 गाना बनाओ" : "🎼 music बनाओ"}</button></div>
    ${A.err ? `<p class="small" style="color:var(--bad,#e66)">${A.err.includes("API & Keys") ? esc(A.err).replace("API &amp; Keys", `<a href="#/api">API &amp; Keys</a>`) : esc(A.err)}</p>` : ""}</div>`;
}
function aimBind(panel) {
  const A = aimState(); const { api, toast } = E.ctx; const fx = E.rs.effects; const re = () => { const sc = panel.scrollTop; renderPanel(); panel.scrollTop = sc; };
  const m = $("#aim-mood", panel); if (!m) return; m.onchange = () => { A.mood = m.value; };
  const eg = $("#aim-eng", panel); if (eg) eg.onchange = () => { A.engine = eg.value; re(); };
  const gn = $("#aim-genre", panel); gn.onchange = () => { A.genre = gn.value; };
  $$("input[name=aim-kind]", panel).forEach((r) => (r.onchange = () => { A.song = r.value === "1" && r.checked; re(); }));
  const lg = $("#aim-lang", panel); if (lg) lg.onchange = () => { A.lang = lg.value; };
  const ly = $("#aim-lyrics", panel); if (ly) ly.oninput = () => { A.lyrics = ly.value; };
  const sc_ = $("#aim-secs", panel); sc_.onchange = () => { A.secs = clamp(Math.round(+sc_.value || 60), 10, +sc_.max || 240); re(); };
  const tx = $("#aim-text", panel); tx.oninput = () => { A.text = tx.value; };
  $("#aim-go", panel).onclick = async () => { A.busy = true; A.err = ""; A.msg = "शुरू…"; re();
    try { const { job } = await api("POST", "/music/generate", { mood: A.mood, genre: A.genre, text: A.text, seconds: A.secs, project_id: E.pid, engine: A.engine || undefined, song: A.song, lyrics: A.song ? A.lyrics : "", language: A.lang }); const pid = E.pid;
      for (;;) { await new Promise((r) => setTimeout(r, 2000)); if (E.pid !== pid) return; const j = await api("GET", `/visuals/jobs/${job}`);
        if (j.lyrics && !A.lyrics) { A.lyrics = j.lyrics; }
        if (j.status === "running") { if (j.message !== A.msg) { A.msg = j.message; const b = $("#aim-go", E.root); if (b) b.textContent = "⏳ " + A.msg; } continue; }
        if (j.status === "error") throw new Error(j.error || "नहीं हो पाया");
        const it = j.item; E.lib = E.lib || []; if (!E.lib.some((y) => y.id === it.id)) E.lib.unshift(it);
        if (it.meta?.lyrics) A.lyrics = it.meta.lyrics;
        fx.music = { ...(fx.music || {}), id: it.id }; touch(); toast(`🎼 “${it.name}” बन गया और background music में लग गया — ▶ चलाकर सुनें (पसंद न आए तो दोबारा बनाएँ)`, 6000); break; }
    } catch (err) { A.err = err.message; }
    A.busy = false; re(); };
}
// ── podcast: the camera follows whoever speaks (engine/speakers.py) ──
// The plan lives in effects.speaker (SOURCE seconds). "लगाओ" turns it into ordinary timeline clips: a Close-up effect clip
// for every close shot, an overlay clip of the second camera for every camera-2 shot — each can be moved or deleted.
function spkState() { if (!E.spk) E.spk = { style: "mix", zoom: 1, minTurn: 1.8, cam: "", camOff: "", busy: false, msg: "" }; return E.spk; }
function spkSig() { return keeps().map(([a, b]) => a.toFixed(2) + "-" + b.toFixed(2)).join(","); }
function spkClose(f, zoom) { const z = clamp(clamp(0.36 / Math.max(0.05, f.h), 1.25, 2.4) * clamp(zoom || 1, 0.5, 2), 1.15, 3); const sl = 1 - 1 / z; const cy = f.y + 0.05 * f.h;
  return { zoom: +z.toFixed(3), x: +clamp((f.x - 0.5 / z) / sl, 0, 1).toFixed(4), y: +clamp((cy - 0.42 / z) / sl, 0, 1).toFixed(4) }; }
function spkName(P, who) { const pp = (P.people || [])[who]; if (!pp) return "?"; if (pp.cam === 2) return "कैमरा 2"; const mains = (P.people || []).filter((x) => x.cam === 1); if (mains.length < 2) return "मुख्य कैमरा"; const i = mains.indexOf(pp); return i === 0 ? "बायाँ व्यक्ति" : i === mains.length - 1 ? "दायाँ व्यक्ति" : "बीच वाला"; }
function coverPos(fx, item) { const sa = (item?.meta?.width || 16) / (item?.meta?.height || 9); const win = frameRatio() / sa; return win >= 0.99 ? 50 : +(clamp((fx - win / 2) / (1 - win), 0, 1) * 100).toFixed(1); }
// who speaks at source second t → a small name tag for the transcript list ("" when there is no speaker plan)
function spkTag(t) { const P = E.rs.effects.speaker; if (!P || !Array.isArray(P.shots) || !P.shots.length) return ""; let who = null; for (const sh of P.shots) { if (sh.start > t) break; who = sh.who; } if (who == null) return "";
  const col = (Array.isArray(P.caption_colors) && P.caption_colors[who]) || SPK_COLORS[who % 3]; return `<span class="spktag" title="${E.ctx.esc(spkName(P, who))}" style="border-color:${col};color:${col}">${E.ctx.esc(spkName(P, who).replace(" व्यक्ति", ""))}</span>`; }
// the "my own voice" preset needs a sample of the creator's voice in the Library (name / tag "myvoice")
function myVoiceBox(dis, id) { const { esc } = E.ctx; const has = (E.lib || []).find((x) => /myvoice|my voice|मेरी आवाज़/i.test(x.name + " " + (x.tags || "")));
  return `<div class="box" style="margin:.4rem 0"><b class="small">🎙 आपकी आवाज़ का नमूना</b><p class="small muted">${has ? `अभी का नमूना: <b>${esc(has.name)}</b>। नया डालेंगे तो वही इस्तेमाल होगा।` : "अभी कोई नमूना नहीं है।"} अपनी साफ़ आवाज़ की 10–20 सेकंड की recording दें (शोर और music के बिना)। सिर्फ़ अपनी ही आवाज़ डालें।</p><label class="btn small ${dis ? "disabled" : ""}">＋ नमूना upload<input type="file" id="${id}" accept=".mp3,.wav,.m4a,.ogg" hidden ${dis}></label><div id="lib-progress"></div></div>`; }
async function myVoiceUpload(inp) { const f = inp.files[0]; if (!f) return; const ext = (f.name.match(/\.[a-z0-9]+$/i) || [".m4a"])[0]; const d = await libUpload("sfx", new File([f], "myvoice" + ext, { type: f.type })); if (d?.id) E.ctx.toast("आपकी आवाज़ का नमूना जुड़ गया ✓ — अब आवाज़ बनाएँ"); renderPanel(); }
// ── montage: the creator's own voice over the video — a recording from the Library, uploaded or recorded here ──
function moVoiceClips() { const cur = String(E.rs.effects.voice_track || ""); return (E.lib || []).filter((x) => x.kind === "sfx" && x.source !== "starter" && (/voice|आवाज़|rec/i.test(x.name + " " + (x.tags || "")) || cur === "lib:" + x.id || (x.meta?.duration || 0) >= 4)).slice(0, 60); }
function moVoiceHtml(dis, cur) {
  const fx = E.rs.effects; const mv = fx.montage_voice || {}; const R = E.moRec || {};
  return `<div class="box" style="margin:.5rem 0"><b class="small">🎙 अपनी आवाज़ में बोलें (शायरी, बात, narration)</b>
    <p class="small muted">तीन तरीके: ऊपर <b>script लिखकर AI आवाज़</b> बनाएँ (“मेरी अपनी आवाज़” चुनें तो आपकी आवाज़ में), या अपनी <b>recording upload</b> करें, या यहीं <b>mic से record</b> करें। फिर ऊपर “इसे इस्तेमाल करें” में चुनें और montage दोबारा बनाएँ — music आवाज़ के नीचे अपने-आप धीमा हो जाता है।</p>
    <div class="irow" style="flex-wrap:wrap;gap:.35rem;align-items:center"><label class="btn small ${dis ? "disabled" : ""}">＋ recording upload<input type="file" id="mov-up" accept=".mp3,.wav,.m4a,.ogg,.webm,.opus,.aac,audio/*" hidden ${dis}></label>
      <button class="btn small ${R.on ? "primary" : ""}" id="mov-rec" ${dis}>${R.on ? "⏹ रोकें और लगाएँ" : "🔴 mic से record करें"}</button>${R.on ? `<span class="small" id="mov-rec-t">● recording…</span>` : ""}</div><div id="lib-progress"></div>
    ${cur !== "original" ? `<div class="irow" style="margin-top:.4rem">${field("आवाज़ कब शुरू हो (सेकंड)", `<input type="number" id="mov-start" min="0" step="0.5" value="${+mv.start || 0}" style="width:90px" ${dis}>`)}${field(`आवाज़ कितनी तेज़ <b id="mov-vol-v">${Math.round((+mv.volume || 1) * 100)}%</b>`, `<input type="range" id="mov-vol" min="0.4" max="2.5" step="0.05" value="${+mv.volume || 1}" ${dis}>`)}</div>` : ""}</div>`;
}
function moVoiceBind(panel) {
  if (!E.montage) return; const fx = E.rs.effects; const { toast } = E.ctx;
  const use = async (file) => { const d = await libUpload("sfx", file); if (d?.id) { fx.voice_track = "lib:" + d.id; fx.voice_track_mode = "replace"; touch(); toast("आपकी आवाज़ लग गई ✓ — अब montage दोबारा बनाएँ (Render)", 5000); } renderPanel(); };
  const up = $("#mov-up", panel); if (up) up.onchange = () => { const f = up.files[0]; if (f) use(new File([f], "voice_" + f.name.replace(/^voice_/i, ""), { type: f.type })); };
  const rb = $("#mov-rec", panel); if (rb) rb.onclick = async () => { const R = (E.moRec = E.moRec || {});
    if (R.on) { R.rec.stop(); return; }
    try { const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
      const mime = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4"].find((m) => window.MediaRecorder && MediaRecorder.isTypeSupported(m)) || "";
      const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined); const chunks = []; R.rec = rec; R.on = true; R.t0 = Date.now();
      rec.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
      rec.onstop = () => { stream.getTracks().forEach((t) => t.stop()); clearInterval(R.iv); R.on = false; const type = rec.mimeType || mime || "audio/webm"; const ext = type.includes("ogg") ? ".ogg" : type.includes("mp4") ? ".m4a" : ".webm";
        const blob = new Blob(chunks, { type }); if (blob.size < 2000) { toast("recording खाली रही — mic की अनुमति जाँचें"); renderPanel(); return; }
        use(new File([blob], `voice_rec_${new Date().toISOString().slice(11, 19).replace(/:/g, "")}${ext}`, { type })); };
      rec.start(500); R.iv = setInterval(() => { const el = $("#mov-rec-t", E.root); if (el) el.textContent = `● ${fmt((Date.now() - R.t0) / 1000)}`; }, 500); renderPanel();
    } catch (err) { toast("mic नहीं खुला: " + (err.message || err) + " — browser में microphone की अनुमति दें", 6000); } };
  const mvSet = (k, v) => { fx.montage_voice = { ...(fx.montage_voice || {}), [k]: v }; touch(); };
  const st = $("#mov-start", panel); if (st) st.onchange = () => mvSet("start", clamp(+st.value || 0, 0, 3600));
  const vl = $("#mov-vol", panel); if (vl) vl.oninput = () => { mvSet("volume", +vl.value); const l = $("#mov-vol-v", panel); if (l) l.textContent = Math.round(+vl.value * 100) + "%"; };
}
// ── record straight into the timeline: 🎙 voice (a sound clip at the playhead) or 🎥 camera (an overlay clip at the playhead) ──
function quickRecHtml(dis, kind) {
  const R = E.qrec || {}; const on = R.on && R.kind === kind; const other = R.on && R.kind !== kind;
  return `<div class="box" style="margin:.5rem 0"><b class="small">${kind === "mic" ? "🎙 Mic से record करके timeline में डालें" : "🎥 Camera से clip record करके timeline में डालें"}</b>
    <p class="small muted">${kind === "mic" ? "जहाँ playhead है वहीं से आपकी आवाज़ की clip लग जाती है (Audio पट्टी पर) — खींचकर खिसका सकते हैं, volume बदल सकते हैं।" : "Record होते ही clip playhead पर छोटी खिड़की में लगती है — फिर पूरी screen / जगह / size बदल लें।"}</p>
    <div class="irow" style="gap:.5rem;align-items:center;flex-wrap:wrap"><button class="btn small ${on ? "primary" : ""}" data-qrec="${kind}" ${dis || (other ? "disabled" : "")}>${on ? "⏹ रोकें और लगाएँ" : "🔴 Record शुरू करें"}</button>${on ? `<span class="small" id="qrec-t">● 0:00</span>` : ""}
      ${kind === "mic" && !on ? `<label class="chk small" title="record के दौरान वीडियो साथ में चले (headphone लगाएँ, नहीं तो उसकी आवाज़ भी record होगी)"><input type="checkbox" id="qrec-play" ${R.play ? "checked" : ""}> साथ में वीडियो चलाओ</label>` : ""}</div>
    ${on && kind === "cam" ? `<video id="qrec-pv" muted playsinline style="width:100%;max-height:180px;border-radius:8px;margin-top:.4rem;background:#000"></video>` : ""}<div id="lib-progress"></div></div>`;
}
function quickRecBind(panel) {
  const { toast } = E.ctx; const R = (E.qrec = E.qrec || {});
  const pl = $("#qrec-play", panel); if (pl) pl.onchange = () => { R.play = pl.checked; };
  const pv = $("#qrec-pv", panel); if (pv && R.stream) { pv.srcObject = R.stream; pv.play().catch(() => {}); }
  $$("[data-qrec]", panel).forEach((b) => (b.onclick = async () => { const kind = b.dataset.qrec;
    if (R.on) { R.rec.stop(); return; }
    if (!navigator.mediaDevices || !window.MediaRecorder) return toast("इस browser में recording नहीं चलती — Chrome / Edge इस्तेमाल करें");
    try { const stream = await navigator.mediaDevices.getUserMedia(kind === "mic" ? { audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } } : { audio: true, video: { width: { ideal: 1280 }, height: { ideal: 720 } } });
      const mime = (kind === "mic" ? ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4"] : ["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm", "video/mp4"]).find((m) => MediaRecorder.isTypeSupported(m)) || "";
      const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined); const chunks = []; const at = E.t; const v = $("#pv", E.root);
      Object.assign(R, { rec, on: true, kind, stream, t0: Date.now() });
      rec.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
      rec.onstop = async () => { stream.getTracks().forEach((t) => t.stop()); clearInterval(R.iv); const secs = (Date.now() - R.t0) / 1000; R.on = false; R.stream = null; if (R.play && v) v.pause();
        const type = rec.mimeType || mime || (kind === "mic" ? "audio/webm" : "video/webm"); const ext = type.includes("ogg") ? ".ogg" : type.includes("mp4") ? (kind === "mic" ? ".m4a" : ".mp4") : ".webm";
        const blob = new Blob(chunks, { type }); if (blob.size < 2000 || secs < 0.4) { toast("recording खाली रही — mic / camera की अनुमति जाँचें"); renderPanel(); return; }
        const stamp = new Date().toISOString().slice(11, 19).replace(/:/g, "");
        const d = await libUpload(kind === "mic" ? "sfx" : "broll", new File([blob], `${kind === "mic" ? "voice_rec" : "cam_rec"}_${stamp}${ext}`, { type }));
        if (d?.id) { const fx = E.rs.effects; const st = +outOf(at).toFixed(2);
          if (!d.meta) d.meta = {}; if (!d.meta.duration) d.meta.duration = +secs.toFixed(2);       // a browser recording carries no length in its header
          if (kind === "mic") { const it = { _id: "rec_" + uid(), id: d.id, at: st, volume: 1, dur: +secs.toFixed(2), track: 0 }; fx.sfx.push(it); select({ type: "sfx", id: it._id }); }
          else { const it = { _id: "rec_" + uid(), id: d.id, start: st, end: +Math.min(Math.max(outDur(), st + 1), st + secs).toFixed(2), fit: "pip", pos: "tr", volume: 1, track: 1 }; fx.broll.push(it); select({ type: "broll", id: it._id }); }
          touch(); renderTimeline(); toast(`${kind === "mic" ? "आवाज़" : "Clip"} ${fmt(secs)} की — ${fmt(st)} पर लग गई (Ctrl+Z से वापस)`, 5000); }
        renderPanel(); };
      rec.start(500); R.iv = setInterval(() => { const el = $("#qrec-t", E.root); if (el) el.textContent = `● ${fmt((Date.now() - R.t0) / 1000)}`; }, 500);
      if (kind === "mic" && R.play && v) v.play().catch(() => {});
      renderPanel();
    } catch (err) { toast((kind === "mic" ? "mic" : "camera") + " नहीं खुला: " + (err.message || err) + " — browser में अनुमति दें", 6000); } }));
}
const SPK_COLORS = ["#FFFFFF", "#FFD400", "#7CE0FF"];
// podcast captions: the text colour of whoever speaks at source second t ("" = the style's own colour)
function spkColorAt(t) { const P = E.rs.effects.speaker; if (!P || P.enabled === false || !Array.isArray(P.caption_colors) || !Array.isArray(P.shots)) return ""; let who = null; for (const sh of P.shots) { if (sh.start > t) break; who = sh.who; } return (who != null && P.caption_colors[who]) || ""; }
function spkApply(quiet) {
  const fx = E.rs.effects; const P = fx.speaker; if (!P || !Array.isArray(P.shots)) return;
  fx.fxclips = (fx.fxclips || []).filter((c) => !c._spk); fx.broll = (fx.broll || []).filter((b) => !b._spk);
  const ks = keeps(); let nc = 0, ncam = 0; let last = null;
  for (const sh of P.shots) { if (sh.shot === "wide") { last = null; continue; }
    for (const [a, b] of ks) { const p = Math.max(a, sh.start), q = Math.min(b, sh.end); if (q - p < 0.15) continue;
      const st = +outOf(p).toFixed(3), en = +(outOf(p) + (q - p)).toFixed(3);
      if (sh.shot === "cam" && P.cam && libItem(P.cam.id)) { fx.broll.push({ _id: "spk_" + uid(), _spk: true, id: P.cam.id, start: st, end: en, fit: "cover", fade: false, track: 0, trim_in: +Math.max(0, p + P.cam.offset).toFixed(3), focus_x: P.cam.focus_x, volume: 0 }); ncam++; last = null; }
      else if (sh.shot === "close" && sh.zoom) {
        if (last && last._who === sh.who && Math.abs(last.end - st) < 0.03) { last.end = en; continue; }
        last = { _id: "spk_" + uid(), _spk: true, _who: sh.who, kind: "effect", id: "closeup", params: { zoom: sh.zoom, x: sh.x, y: sh.y }, start: st, end: en, track: 0, enabled: true }; fx.fxclips.push(last); nc++; } } }
  P.sig = spkSig(); P.enabled = true; touch(); renderTimeline(); layoutFrame();
  if (!quiet) E.ctx.toast(`${nc} close-up${ncam ? ` + ${ncam} कैमरा-2 shots` : ""} timeline पर लग गए — FX track पर हर एक को खींच / काट / हटा सकते हैं (Ctrl+Z से वापस)`, 6000);
}
function spkHtml(dis) {
  const { esc } = E.ctx; const S = spkState(); const fx = E.rs.effects; const P = fx.speaker; const vids = (E.lib || []).filter((x) => x.kind === "broll" && !String(x.mime || "").startsWith("image/") && x.source !== "starter" && !x.meta?.char);
  const applied = (fx.fxclips || []).filter((c) => c._spk).length + (fx.broll || []).filter((b) => b._spk).length;
  const opt = (v, cur, lab) => `<option value="${v}" ${String(cur) === String(v) ? "selected" : ""}>${lab}</option>`;
  let res = "";
  if (P && Array.isArray(P.shots) && P.shots.length) {
    const ppl = (P.people || []).map((x) => `${spkName(P, x.who)} ${fmt(x.talk || 0)}`).join(" · ");
    const stale = applied && P.sig && P.sig !== spkSig();
    res = `<p class="small">👥 ${esc(ppl)} · ${P.shots.length} shots${P.cam ? ` · कैमरा 2 आवाज़ से ${P.cam.offset >= 0 ? "+" : ""}${(+P.cam.offset).toFixed(2)}s पर मिला${P.cam.confidence ? ` (भरोसा ${Math.round(P.cam.confidence)})` : ""}` : ""}</p>
      ${stale ? `<p class="small" style="color:var(--warn,#F2B33D)">⚠ इसके बाद कट बदले हैं — close-up पुराने समय पर हैं। <b>“दोबारा बैठाओ”</b> दबाएँ।</p>` : ""}
      <div class="irow" style="flex-wrap:wrap;gap:.35rem"><button class="btn primary" id="spk-apply" ${dis}>${applied ? "🔄 दोबारा बैठाओ" : "✅ timeline पर लगाओ"}</button>${applied ? `<button class="btn" id="spk-clear" ${dis}>✕ सब हटाओ</button>` : ""}</div>
      <label class="chk small" style="margin-top:.4rem"><input type="checkbox" id="spk-capc" ${Array.isArray(P.caption_colors) ? "checked" : ""} ${dis}> Captions में हर बोलने वाले का अलग रंग</label>
      ${Array.isArray(P.caption_colors) ? `<div class="irow" style="flex-wrap:wrap;gap:.5rem;align-items:center">${(P.people || []).map((x) => `<label class="small" style="display:flex;align-items:center;gap:.3rem"><input type="color" class="spk-col" data-who="${x.who}" value="${esc(P.caption_colors[x.who] || SPK_COLORS[x.who % 3])}" ${dis}> ${esc(spkName(P, x.who))}</label>`).join("")}</div>` : ""}
      <details class="spk-list" ${S.open ? "open" : ""}><summary class="small">हर shot देखें / बदलें (${P.shots.length})</summary>
      ${P.shots.slice(0, 400).map((sh, i) => `<div class="irow spk-row" data-spk="${i}" style="align-items:center;gap:.35rem"><button class="btn small quiet spk-seek">${fmt(sh.start)}</button><span class="small muted">${(sh.end - sh.start).toFixed(1)}s</span>
        <select class="spk-who" ${dis}>${(P.people || []).map((x) => opt(x.cam === 2 ? "cam" : "c" + x.who, sh.shot === "cam" ? "cam" : sh.shot === "close" || (P.main_close === false && sh.shot === "wide") ? "c" + sh.who : "", x.cam === 2 ? "🎥 कैमरा 2" : (P.main_close !== false ? "🔍 " + spkName(P, x.who) + " पास से" : "🎥 मुख्य कैमरा"))).join("")}${P.main_close !== false ? opt("wide", sh.shot === "wide" ? "wide" : "", "🖼 पूरा frame (wide)") : ""}</select></div>`).join("")}</details>`;
  }
  return `<div class="ph"><h3>🎙 Podcast: बोलने वाले पर कैमरा</h3><span class="small muted">अपने-आप</span></div>
    <p class="small muted">दो लोग एक ही frame में बैठे हैं? Vividora <b>होंठों की हरकत</b> देखकर पहचानता है कि कौन बोल रहा है और उसी पर close-up लगाता है — जैसे दो कैमरों से shoot हुआ हो। <b>दूसरे कैमरे की file</b> भी है तो नीचे जोड़ें: आवाज़ से अपने-आप sync होती है। 9:16 (Shorts / Reels) में खिड़की अपने-आप बोलने वाले पर चली जाती है।</p>
    <div class="irow" style="flex-wrap:wrap;gap:.4rem;align-items:center">
      <select id="spk-style" ${dis}>${opt("mix", S.style, "मिला-जुला (close-up + बीच में wide)")}${opt("close", S.style, "हमेशा बोलने वाले पर")}${opt("wide_long", S.style, "ज़्यादातर wide, लंबे जवाब पर close-up")}</select>
      <select id="spk-zoom" ${dis} title="close-up कितना पास">${opt(0.85, S.zoom, "थोड़ा पास")}${opt(1, S.zoom, "सामान्य पास")}${opt(1.2, S.zoom, "बहुत पास")}</select>
      <select id="spk-min" ${dis} title="इससे छोटी बात (हाँ, अच्छा…) पर कैमरा नहीं बदलता">${opt(1.2, S.minTurn, "तेज़ बदलाव")}${opt(1.8, S.minTurn, "सामान्य")}${opt(3, S.minTurn, "आराम से")}</select></div>
    <div class="irow" style="flex-wrap:wrap;gap:.35rem;align-items:center;margin-top:.35rem"><span class="small muted">दूसरा कैमरा:</span>
      <select id="spk-cam" ${dis}><option value="">नहीं है (एक ही कैमरा)</option>${vids.slice(0, 200).map((x) => opt(x.id, S.cam, "🎞 " + esc(x.name.slice(0, 40)))).join("")}</select>
      <label class="btn small ${dis ? "disabled" : ""}">＋ upload<input type="file" id="spk-up" accept="video/*" hidden ${dis}></label>
      ${S.cam ? `<label class="small" title="खाली = आवाज़ से अपने-आप। भरें तभी जब दूसरे कैमरे में आवाज़ न हो: उसकी recording मुख्य video से कितने सेकंड पहले शुरू हुई (+) या बाद में (−)">sync <input type="number" id="spk-off" step="0.05" value="${esc(String(S.camOff))}" placeholder="auto" style="width:72px" ${dis}> s</label>` : ""}</div>
    <div class="irow" style="margin-top:.45rem"><button class="btn ${P?.shots?.length ? "" : "primary"}" id="spk-go" ${dis} ${S.busy ? "disabled" : ""}>${S.busy ? "⏳ " + esc(S.msg || "देख रहा हूँ…") : "🔍 कौन बोल रहा है — जाँचो"}</button></div>
    ${S.err ? `<p class="small" style="color:var(--bad,#e66)">${esc(S.err)}</p>` : ""}${res}`;
}
function spkBind(panel) {
  const S = spkState(); const { api, toast } = E.ctx; const fx = E.rs.effects; const re = () => { const sc = panel.scrollTop; renderPanel(); panel.scrollTop = sc; };
  const bind = (q, k, num) => { const el = $(q, panel); if (el) el.onchange = () => { S[k] = num ? +el.value : el.value; if (k === "cam") re(); }; };
  bind("#spk-style", "style"); bind("#spk-zoom", "zoom", true); bind("#spk-min", "minTurn", true); bind("#spk-cam", "cam"); bind("#spk-off", "camOff");
  const up = $("#spk-up", panel); if (up) up.onchange = async () => { const f = up.files[0]; if (!f) return; const d = await libUpload("broll", f); if (d?.id) { S.cam = d.id; toast("दूसरा कैमरा जुड़ गया — अब “जाँचो” दबाएँ"); } re(); };
  const go = $("#spk-go", panel); if (go) go.onclick = async () => { S.busy = true; S.err = ""; S.msg = "शुरू…"; re();
    try { const body = { style: S.style, zoom: S.zoom, min_turn: S.minTurn }; if (S.cam) { body.cam = S.cam; if (String(S.camOff).trim() !== "") body.cam_offset = +S.camOff; }
      const { job } = await api("POST", `/projects/${E.pid}/speakers/plan`, body); const pid = E.pid;
      for (;;) { await new Promise((r) => setTimeout(r, 1500)); if (E.pid !== pid) return; const j = await api("GET", `/visuals/jobs/${job}`);
        if (j.status === "running") { if (j.message !== S.msg) { S.msg = j.message; const b = $("#spk-go", E.root); if (b) b.textContent = "⏳ " + S.msg; } continue; }
        if (j.status === "error") throw new Error(j.error || "नहीं हो पाया");
        const r = j.result; fx.speaker = { enabled: true, shots: r.shots, faces: r.faces, people: r.people, cam: r.cam || null, style: r.style, zoom: r.zoom, main_close: r.main_close }; touch();
        toast(`${r.turns} बार बोलने वाला बदला → ${r.shots.length} shots। देखकर “timeline पर लगाओ” दबाएँ`, 6000); break; }
    } catch (err) { S.err = err.message; }
    S.busy = false; re(); };
  const P = fx.speaker;
  const ap = $("#spk-apply", panel); if (ap) ap.onclick = () => { spkApply(); re(); };
  const cl = $("#spk-clear", panel); if (cl) cl.onclick = () => { fx.fxclips = (fx.fxclips || []).filter((c) => !c._spk); fx.broll = (fx.broll || []).filter((b) => !b._spk); if (P) P.enabled = false; touch(); renderTimeline(); layoutFrame(); toast("Speaker close-up हट गए (योजना रखी है — “लगाओ” से वापस)"); re(); };
  const dl = $(".spk-list", panel); if (dl) dl.ontoggle = () => { S.open = dl.open; };
  const cc = $("#spk-capc", panel); if (cc) cc.onchange = () => { if (cc.checked) P.caption_colors = (P.people || []).map((x) => SPK_COLORS[x.who % 3]); else delete P.caption_colors; touch(); renderOverlay(); re(); };
  $$(".spk-col", panel).forEach((el) => (el.oninput = () => { P.caption_colors[+el.dataset.who] = el.value; touch(); renderOverlay(); }));
  $$("[data-spk]", panel).forEach((row) => { const sh = P.shots[+row.dataset.spk];
    $(".spk-seek", row).onclick = () => seek(sh.start + 0.05);
    $(".spk-who", row).onchange = (e) => { const v = e.target.value; delete sh.zoom; delete sh.x; delete sh.y;
      if (v === "wide") sh.shot = "wide"; else if (v === "cam") { sh.shot = "cam"; sh.who = P.people.findIndex((x) => x.cam === 2); }
      else { const who = +v.slice(1); const pp = P.people[who]; sh.who = who; if (pp && pp.h && P.main_close !== false) { sh.shot = "close"; sh.cx = pp.x; Object.assign(sh, spkClose(pp, P.zoom)); } else { sh.shot = "wide"; if (pp) sh.cx = pp.x; } }
      touch(); if ((fx.fxclips || []).some((c) => c._spk) || (fx.broll || []).some((b) => b._spk)) spkApply(true); re(); }; });
}
// the Close-up effect clip under the playhead, as CSS for the preview (same window as the render's crop → scale)
function closeupCss() {
  if (E.bypass || E.montage) return ""; const fx = E.rs.effects; const ot = outOf(E.t); const hid = new Set(fx.hidden_tracks || []);
  const [vw, vh] = srcSize(); const tall = vw / vh > frameRatio() * 1.15;
  const c = (fx.fxclips || []).filter((x) => x.id === "closeup" && x.enabled !== false && ot >= x.start && ot < x.end && !hid.has(`fx:${x.track || 0}`) && !(tall && x._spk)).pop();
  if (!c) return ""; const z = clamp(+(c.params?.zoom ?? 1.6) || 1.6, 1.05, 3), x = clamp(+(c.params?.x ?? 0.5), 0, 1), y = clamp(+(c.params?.y ?? 0.4), 0, 1);
  return `${(x * 100).toFixed(2)}% ${(y * 100).toFixed(2)}%|scale(${z})`;
}
// vertical frame cut out of a wide video: where the active speaker is (0 … 1 of the source width) — same rule as speakers.track_points
function spkCx() { const fx = E.rs.effects; const P = fx.speaker; if (!P || P.enabled === false || !Array.isArray(P.shots) || E.rs.face_track === "off" || !(fx.fxclips || []).some((c) => c._spk)) return null;
  let cx = null; for (const sh of P.shots) { if (sh.start > E.t + 1e-6) break; if (sh.cx != null && sh.shot !== "cam") cx = sh.cx; } return cx ?? P.faces?.[0]?.x ?? null; }
function closeupSync() { const sx = spkCx(); if (sx !== E.spkCx) { E.spkCx = sx; applyVideoCss(); }
  const cu = closeupCss(); if (cu === E.cu) return; E.cu = cu; const [o, t] = cu ? cu.split("|") : ["", ""]; $$(".vclip", E.root).forEach((el) => { el.style.transformOrigin = o; el.style.transform = t; }); }
// ── sound: length of a sound clip on the timeline, and volume points (automation) ──
function sfxSpan(s) { return +s.dur || Math.min((libItem(s.id)?.meta?.duration || 0.6) / clamp(+s.speed || 1, 0.5, 2), 600); }
function volKfSorted(it) { return (it.vol_kf || []).filter((k) => k && isFinite(+k.t) && isFinite(+k.v)).map((k) => ({ t: Math.max(0, +k.t), v: clamp(+k.v, 0, 3) })).sort((a, b) => a.t - b.t); }
// the points as an SVG line inside a timeline block that is `len` seconds long
function volKfSvg(it, len) {
  const k = volKfSorted(it); if (!k.length || !(len > 0)) return ""; const Y = (v) => (100 - clamp(v, 0, 2) * 50).toFixed(1); const X = (t) => (clamp(t / len, 0, 1) * 100).toFixed(2);
  const pts = [[0, k[0].v], ...k.map((q) => [q.t, q.v]), [len, k[k.length - 1].v]];
  return `<svg class="volkf" viewBox="0 0 100 100" preserveAspectRatio="none"><polyline points="${pts.map(([t, v]) => X(t) + "," + Y(v)).join(" ")}"/>${k.map((q) => `<circle cx="${X(q.t)}" cy="${Y(q.v)}" r="1.6"/>`).join("")}</svg>`;
}
// inspector block: `now` = where the playhead is on this item's own clock, `len` = how long it is
function volKfHtml(it, now, len, dis, music) {
  const k = volKfSorted(it);
  return `<div class="box volkfbox"><b>🎚 आवाज़ कहाँ कम / ज़्यादा <span class="small muted">(volume points)</span></b>
    <p class="small muted">${music ? "जैसे: शुरू में music तेज़, बोलना शुरू होते ही धीमा, आख़िर में फिर तेज़।" : "इस clip के अंदर आवाज़ ऊपर-नीचे।"} playhead जहाँ है वहाँ point जोड़ें, फिर उसका level खिसकाएँ — दो points के बीच आवाज़ धीरे-धीरे बदलती है।</p>
    ${k.map((q, i) => `<div class="irow volkf-row" data-vk="${i}"><input type="number" class="vk-t" min="0" max="${Math.max(0, len).toFixed(1)}" step="0.1" value="${q.t.toFixed(1)}" title="कब (सेकंड)" ${dis}><input type="range" class="vk-v" min="0" max="2" step="0.05" value="${q.v}" ${dis}><span class="small vk-l">${Math.round(q.v * 100)}%</span><button class="ibtn vk-x" title="हटाएँ" ${dis}>✕</button></div>`).join("")}
    <div class="irow" style="flex-wrap:wrap;gap:.3rem"><button class="btn small" data-vkadd ${dis}>＋ playhead पर point</button>${music ? `<button class="btn small quiet" data-vkpre="intro" ${dis} title="पहले 3 सेकंड तेज़, फिर सामान्य">Intro में तेज़</button><button class="btn small quiet" data-vkpre="outro" ${dis} title="आख़िरी 4 सेकंड में तेज़">आख़िर में तेज़</button>` : ""}${k.length ? `<button class="btn small quiet" data-vkclear ${dis}>सब हटाएँ</button>` : ""}</div></div>`;
}
function volKfBind(ins, it, nowFn, len) {
  const save = (k, again = true) => { it.vol_kf = k.sort((a, b) => a.t - b.t).slice(0, 24); if (!it.vol_kf.length) delete it.vol_kf; touch(); if (again) renderInspector(); };
  $$(".volkf-row", ins).forEach((row) => { const i = +row.dataset.vk; const k = volKfSorted(it);
    $(".vk-v", row).oninput = (e) => { k[i].v = +e.target.value; $(".vk-l", row).textContent = Math.round(k[i].v * 100) + "%"; save(k, false); };
    $(".vk-t", row).onchange = (e) => { k[i].t = clamp(+e.target.value || 0, 0, Math.max(0, len)); save(k); };
    $(".vk-x", row).onclick = () => { k.splice(i, 1); save(k); }; });
  const add = $("[data-vkadd]", ins); if (add) add.onclick = () => { const k = volKfSorted(it); const now = nowFn(); if (now < -0.05 || now > len + 0.05) return E.ctx.toast("playhead इस clip के बाहर है — पहले उसे clip के अंदर ले जाएँ"); const t = +clamp(now, 0, len).toFixed(1); if (k.some((q) => Math.abs(q.t - t) < 0.05)) return E.ctx.toast("यहाँ पहले से point है — playhead थोड़ा खिसकाएँ"); if (k.length >= 24) return E.ctx.toast("24 points से ज़्यादा नहीं");
    let v = 1; if (k.length) { const b4 = k.filter((q) => q.t <= t).pop(), af = k.find((q) => q.t > t); v = b4 && af ? b4.v + (af.v - b4.v) * (t - b4.t) / Math.max(0.01, af.t - b4.t) : (b4 || af).v; } k.push({ t, v: +v.toFixed(2) }); save(k); };
  $$("[data-vkpre]", ins).forEach((b) => (b.onclick = () => { const L = Math.max(4, len); const base = volKfSorted(it).filter((q) => b.dataset.vkpre === "intro" ? q.t > 4.6 : q.t < L - 5.6);
    save(b.dataset.vkpre === "intro" ? [{ t: 0, v: 1.7 }, { t: 3, v: 1.7 }, { t: 4.5, v: 1 }, ...base] : [...base, { t: +(L - 5.5).toFixed(1), v: 1 }, { t: +(L - 4).toFixed(1), v: 1.7 }, { t: +L.toFixed(1), v: 1.7 }]); }));
  const cl = $("[data-vkclear]", ins); if (cl) cl.onclick = () => save([]);
}
function num(id, v, step = 0.1, min = 0, max = 9999) { return `<input type="number" data-k="${id}" value="${(+v).toFixed(step < 1 ? 2 : 0)}" step="${step}" min="${min}" max="${max}">`; }
function renderInspector() {
  _renderInspector();
  // phones / tablets: the inspector is a bottom sheet over the panel — it needs a way to close without a keyboard
  const ins = $("#inspector", E.root); if (ins && E.sel && selItem() && !$("#insp-x", ins)) { const x = document.createElement("button"); x.id = "insp-x"; x.className = "ibtn insp-x"; x.title = "बंद (Esc)"; x.textContent = "✕"; x.onclick = () => select(null); ins.prepend(x); }
}
function _renderInspector() {
  const ins = $("#inspector", E.root); const { esc } = E.ctx; let it = selItem(); const dis = E.canEdit ? "" : "disabled";
  if (!E.montage && multiList().length > 1) { ins.innerHTML = multiHtml(dis); multiBind(ins); return; }
  if (!E.sel || !it) {
    if (E.montage) return moInspector(ins);
    ins.innerHTML = `<h3>Project</h3><div class="ikv"><span>लंबाई</span><b>${fmt(E.dur)} → ${fmt(outDur())}</b></div><div class="ikv"><span>कट</span><b>${E.cuts.filter((c) => c.enabled !== false).length}</b></div>
      <div class="ikv"><span>भाषा</span><b>${{ hi: "हिंदी", en: "English", auto: "पहचान बाकी" }[E.p.language] || E.p.language}</b></div><div class="ikv"><span>source</span><b>${E.p.meta?.width}×${E.p.meta?.height} · ${E.p.meta?.fps} fps</b></div>
      <p class="small muted" style="margin-top:1rem">timeline पर किसी कट, caption, title या B-roll पर क्लिक करें — उसकी settings यहाँ आएँगी।<br><br><b>Keys:</b> Space चलाएँ · I/O हिस्सा चुनें · X हटाएँ · ←/→ frame · Del चुना हुआ हटाएँ · Ctrl+Z/Y undo/redo · Ctrl+S सेव · M marker · K keyframe · <b>?</b> सारे shortcuts</p>
      ${autopilotBox()}
      <div class="sugg" id="sugg"><div class="row between"><b>💡 क्या कमी है</b><button class="btn small quiet" id="sugg-load">जाँचें</button></div><div id="sugg-list" class="small muted">वीडियो की रोशनी, रंग, आवाज़ और editing जाँचकर सुझाव…</div></div>
      <details id="hist"><summary class="small muted">Version history</summary><ul class="plist" id="hist-list"><li class="small muted">लोड…</li></ul></details>`;
    $$("[data-apdel]", ins).forEach((b) => (b.onclick = () => { if (!E.canEdit) return; apRemove(b.dataset.apdel); E.ctx.toast("हटाया (Ctrl+Z से वापस)"); }));
    $$("[data-apgo]", ins).forEach((b) => (b.onclick = async () => { const mode = b.dataset.apgo;
      if (mode === "clear") { if (!E.canEdit) return; const fx = E.rs.effects; let n = 0; for (const k of ["broll", "titles", "sfx"]) { const before = fx[k].length; fx[k] = fx[k].filter((x) => !isAp(x)); n += before - fx[k].length; } if (E.sel && !selItem()) E.sel = null; touch(); renderInspector(); renderOverlay(); renderPanel(); return E.ctx.toast(`autopilot के ${n} items हटाए (Ctrl+Z से वापस)`); }
      if (mode === "all" && !confirm("Autopilot सारी settings (caption style, music, zoom, color, voice…) फिर से चुनेगा। आपके हाथ से जोड़े items रहेंगे। आगे बढ़ें?")) return;
      try { await flush(); await E.ctx.api("POST", `/projects/${E.pid}/autopilot/apply`, { mode }); const ctx = E.ctx; unmount(); await ctx.load(); ctx.render(); ctx.toast("Autopilot की editing लगी — timeline देखें"); } catch (e) { E.ctx.toast(e.message); } }));
    const asx = $("#asfx-go", ins); if (asx) asx.onclick = async () => { if (!E.canEdit) return; const fx = E.rs.effects; const d = outDur(); let acc = 0; const cut_times = keeps().slice(0, -1).map(([a, b]) => +(acc += b - a).toFixed(3));
      try { asx.disabled = true; const r = await E.ctx.api("POST", "/sfx/auto", { effects: fx, duration: +d.toFixed(2), cut_times, density: $("#asfx-d", ins).value });
        fx.sfx = r.sfx.map((x) => (x._id.startsWith("asfx_") ? { ...x, _id: "asfx_" + uid() } : x)); touch(); renderInspector(); renderPanel(); E.ctx.toast(`${r.sfx.filter((x) => x.auto).length} sound effects लगे — Ctrl+Z से वापस`); } catch (e) { E.ctx.toast(e.message); } finally { asx.disabled = false; } };
    const sl = $("#sugg-load", ins); if (sl) { sl.onclick = () => loadSuggestions(true); loadSuggestions(false); }
    const hd = $("#hist", ins); if (hd) hd.ontoggle = async () => { if (!hd.open) return; try { const rows = await E.ctx.api("GET", `/projects/${E.pid}/history`); $("#hist-list", ins).innerHTML = rows.map((r) => `<li><span class="grow small">${esc(r.note || "")}<br><span class="muted">${new Date(r.created_at).toLocaleString("hi-IN")} · ${esc(r.user_name || "")}</span></span>${E.canEdit ? `<button class="btn small quiet" data-hr="${r.id}">वापस</button>` : ""}</li>`).join("") || `<li class="small muted">अभी कोई पुराना version नहीं</li>`;
      $$("[data-hr]", ins).forEach((b) => (b.onclick = async () => { if (!confirm("इस version पर वापस जाएँ? (अभी वाला भी history में रहेगा)")) return; await E.ctx.api("POST", `/projects/${E.pid}/history/${b.dataset.hr}/restore`); const ctx = E.ctx; unmount(); await ctx.load(); ctx.render(); })); } catch (e) { $("#hist-list", ins).innerHTML = `<li class="small muted">${esc(e.message)}</li>`; } };
    return;
  }
  const { type } = E.sel; let h = "";
  const segHead = type === "seg" ? `<h3>Main video clip</h3><p class="small muted">${fmt(it.a)} – ${fmt(it.b)} · ✂ split से बना हिस्सा</p><div class="irow"><button class="btn small" data-act="seek">यहाँ जाएँ</button><button class="btn small danger quiet" data-act="del" ${dis}>${ICON.trash} यह हिस्सा हटाएँ</button></div><hr>` : "";
  const segIt = it; if (type === "seg") { E.rs.effects.transform = E.rs.effects.transform || {}; it = E.rs.effects.transform; }
  if (type === "cut") {
    h = `<h3>कट <span class="tag ${it.reason}">${{ silence: "चुप्पी", filler: "अं-आं", retake: "दोबारा बोला", manual: "आपका" }[it.reason] || it.reason}</span></h3>
      ${it.text ? `<p class="small muted">“${esc(it.text)}”</p>` : ""}
      <div class="irow">${field("से", num("start", it.start, 0.05, 0, E.dur))}${field("तक", num("end", it.end, 0.05, 0, E.dur))}</div>
      <label class="chk"><input type="checkbox" data-k="enabled" ${it.enabled !== false ? "checked" : ""} ${dis}> यह हिस्सा हटेगा</label>
      <div class="box" style="margin:.4rem 0;padding:.5rem .6rem"><div class="row between"><b class="small">कुछ हिस्सा वापस जोड़ें</b><span class="small muted">${(it.end - it.start).toFixed(2)}s कट रहा है</span></div>
        <div class="chips" style="margin-top:.3rem"><button data-cutfix="play" title="कटा हुआ हिस्सा सुनें / देखें">▶ सुनें</button><button data-cutfix="all" ${dis}>↩ पूरा वापस</button></div>
        <div class="small muted" style="margin-top:.3rem">शुरू की तरफ़ से वापस</div><div class="chips"><button data-cutfix="s+0.2" ${dis}>0.2s</button><button data-cutfix="s+0.5" ${dis}>0.5s</button><button data-cutfix="s+1" ${dis}>1s</button><button data-cutfix="h1" ${dis}>पहला आधा</button><button data-cutfix="phb" ${dis} title="playhead से पहले का हिस्सा वीडियो में रहेगा">playhead तक</button></div>
        <div class="small muted" style="margin-top:.3rem">आख़िर की तरफ़ से वापस</div><div class="chips"><button data-cutfix="e-0.2" ${dis}>0.2s</button><button data-cutfix="e-0.5" ${dis}>0.5s</button><button data-cutfix="e-1" ${dis}>1s</button><button data-cutfix="h2" ${dis}>दूसरा आधा</button><button data-cutfix="pha" ${dis} title="playhead के बाद का हिस्सा वीडियो में रहेगा">playhead से आगे</button></div>
        <div class="small muted" style="margin-top:.3rem">और</div><div class="chips"><button data-cutfix="split" ${dis} title="playhead पर इस कट के दो कट बनेंगे — हर एक को अलग से चालू/बंद करें">✂ playhead पर दो कट</button><button data-cutfix="s-0.2" ${dis} title="कट 0.2s पहले से शुरू">◀ 0.2s और काटो</button><button data-cutfix="e+0.2" ${dis} title="कट 0.2s बाद तक">0.2s और काटो ▶</button></div>
        ${(() => { const ws = (E.words || []).filter((w) => w.end > it.start + 0.01 && w.start < it.end - 0.01); return ws.length ? `<div class="small muted" style="margin-top:.4rem">कटे हुए शब्द — जिस शब्द पर click करेंगे वह वापस आ जाएगा</div><div class="chips">${ws.slice(0, 40).map((w) => `<button data-cutword="${(+w.start).toFixed(3)}|${(+w.end).toFixed(3)}" ${dis}>${esc(w.w)}</button>`).join("")}</div>` : ""; })()}
      </div>
      <label class="chk" title="jump cut को optical-flow से smooth करें (Pro → Morph cut की settings)"><input type="checkbox" data-morph ${it.morph === true || (it.morph !== false && E.rs.effects.pro?.morph_cut?.enabled && E.rs.effects.pro?.morph_cut?.all) ? "checked" : ""} ${dis}> 🌗 Morph cut (smooth jump cut)</label>
      ${field("इस कट पर transition", `<select data-k="transition" ${dis}><option value="">default (${esc((E.ctx.S.presets?.transitions || []).find((t) => t.id === (E.rs.effects.transition || "none"))?.label || "none")})</option>${(E.ctx.S.presets?.transitions || []).map((t) => `<option value="${t.id}" ${it.transition === t.id ? "selected" : ""}>${esc(t.label)}</option>`).join("")}</select>`)}
      <div class="irow"><button class="btn small" data-act="seek">यहाँ जाएँ</button><button class="btn small danger quiet" data-act="del">${ICON.trash} कट मिटाएँ</button></div>`;
  } else if (type === "trans") {
    h = transInspector(it, dis);
  } else if (type === "title") {
    h = titleInspector(it, dis);
  } else if (type === "hook") {
    h = `<h3>Heading / Hook</h3><p class="small muted">शुरू के कुछ सेकंड वीडियो पर बड़ा दिखता है।</p>${field("लिखें ( | से नई लाइन )", `<textarea data-k="text" rows="2" ${dis}>${esc(it.text || "")}</textarea>`)}
      <div class="irow">${field("कितने सेकंड", num("seconds", it.seconds || 3, 0.5, 1, 15))}${field("जगह", `<select data-k="position" ${dis}>${["top", "center", "bottom"].map((p) => `<option value="${p}" ${(it.position || "top") === p ? "selected" : ""}>${{ top: "ऊपर", center: "बीच", bottom: "नीचे" }[p]}</option>`).join("")}</select>`)}</div>
      <div class="irow">${field("आकार", `<input type="range" data-k="size_scale" min="0.5" max="1.8" step="0.05" value="${it.size_scale || 1}" ${dis}>`)}${field("font", `<select data-k="font" ${dis}><option value="">style जैसा</option>${fontOpts(it.font)}</select>`)}</div>
      <div class="irow">${field("अक्षर रंग", `<input type="color" data-k="color" value="${it.color || "#111111"}" ${dis}>`)}${field("पीछे का रंग", `<input type="color" data-k="bg" value="${it.bg || "#FFD400"}" ${dis}>`)}<label class="chk small"><input type="checkbox" data-k="italic" ${it.italic ? "checked" : ""} ${dis}> <i>italic</i></label></div>
      <div class="irow"><button class="btn small" data-act="seek0">शुरू पर जाएँ</button><button class="btn small danger quiet" data-act="del">${ICON.trash} हटाएँ</button></div>`;
  } else if (type === "video" || type === "seg") {
    const c = it.crop || { x: 0, y: 0, w: 1, h: 1 }; const rng = (k, l, min, max, step, def, path) => field(`${l} <b>${(+((path ? c[k] : it[k]) ?? def)).toFixed(2)}</b>`, `<input type="range" data-tf="${path ? "crop." : ""}${k}" min="${min}" max="${max}" step="${step}" value="${(path ? c[k] : it[k]) ?? def}" ${dis}>`);
    h = segHead + `<h3>Main video</h3><p class="small muted">पूरी recording पर लागू · preview पर सीधे: बीच से खींचें = जगह, कोने = size, ऊपर का गोला = घुमाव</p><div class="irow"><button class="btn small ${E.cropMode ? "primary" : ""}" data-act="cropmode" ${dis}>⌗ ${E.cropMode ? "Crop पूरा" : "Preview पर crop करें"}</button></div>
      <details open class="insp"><summary>Position & Size ${it.kf && Object.keys(it.kf).length ? `<span class="tag">◆ ${Object.keys(it.kf).length}</span>` : ""}</summary>${(() => { const mo = PRO.mainOwner(); return ["scale", "x", "y", "rotation", "opacity"].map((p) => PRO.kfSlider(mo, p, dis)).join(""); })()}
        <p class="small muted">◆ = keyframe (zoom-in, pan, fade)। keyframe होने पर preview पर खींचना भी keyframe बनाता है। <b>K</b> = सब एक साथ।</p>
        ${it.kf && Object.keys(it.kf).length ? `<details class="insp sub" open><summary>Keyframes</summary>${PRO.kfListHtml(E.sel, dis)}</details>` : ""}
        ${field("खाली जगह (video के पीछे)", `<select data-tf="bg" ${dis}>${[["blur", "Blur (उसी video का)"], ["black", "काला"], ["color", "एक रंग"], ["gradient", "Gradient (दो रंग)"], ["image", "Photo — library से"], ["video", "Video — library से"]].map(([v, l]) => `<option value="${v}" ${(it.bg || "blur") === v ? "selected" : ""}>${l}</option>`).join("")}</select>`)}${it.bg === "color" ? field("रंग", `<input type="color" data-tf="bg_color" value="${it.bg_color || "#000000"}" ${dis}>`) : ""}
        ${it.bg === "gradient" ? `<div class="irow">${field("रंग 1", `<input type="color" data-tf="bg_color" value="${it.bg_color || "#1b1f3a"}" ${dis}>`)}${field("रंग 2", `<input type="color" data-tf="bg_color2" value="${it.bg_color2 || "#f2b33d"}" ${dis}>`)}</div>` : ""}
        ${it.bg === "image" || it.bg === "video" ? (() => { const kind = it.bg === "image" ? "image" : "broll", key = "bg_" + it.bg; const list = (E.lib || []).filter((x) => x.kind === kind);
          return `${field(it.bg === "image" ? "Photo" : "Video", `<select data-tf="${key}" ${dis}><option value="">— चुनें —</option>${list.map((x) => `<option value="${x.id}" ${it[key] === x.id ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select>`)}
            <div class="bdthumbs">${list.slice(0, 12).map((x) => `<button class="bdth ${it[key] === x.id ? "on" : ""}" data-tfbg="${x.id}" title="${esc(x.name)}" ${dis}>${x.kind === "image" ? `<img src="${x.url}" loading="lazy">` : `<video src="${x.url}#t=0.5" muted preload="metadata"></video>`}</button>`).join("")}</div>
            <label class="btn small" style="display:inline-flex">⬆ नई ${it.bg === "image" ? "photo" : "video"} upload<input type="file" id="tf-bg-up" accept="${it.bg === "image" ? "image/*" : "video/*"}" hidden ${dis}></label>
            <p class="small muted">${it[key] ? "" : "कुछ चुनें, वरना काला दिखेगा। "}पीछे की ${it.bg === "image" ? "photo" : "video"} पूरा frame भरती है; आगे का video crop / छोटा करके, खींचकर जहाँ चाहें रखें।${it.kf && Object.keys(it.kf).length ? " <b>Keyframe animation के साथ background भी साथ हिलता है</b> (अभी की सीमा)।" : ""}</p>`; })() : ""}</details>
      <details open class="insp"><summary>Crop</summary>${field("Crop के बाद", `<select data-tf="crop_fit" ${dis}>${[["fit", "जितना चुना उतना ही दिखाओ (खाली जगह blur/काला)"], ["fill", "Frame भर दो (zoom होकर किनारे कटेंगे)"]].map(([v, l]) => `<option value="${v}" ${(it.crop_fit || "fill") === v ? "selected" : ""}>${l}</option>`).join("")}</select>`)}<div class="chips">${[["free", "Free"], ["9:16", "9:16"], ["16:9", "16:9"], ["1:1", "1:1"], ["4:5", "4:5"], ["reset", "Reset"]].map(([v, l]) => `<button data-cropr="${v}" ${dis}>${l}</button>`).join("")}</div>
        <div class="irow">${rng("x", "बाएँ", 0, 0.9, 0.01, 0, 1)}${rng("y", "ऊपर", 0, 0.9, 0.01, 0, 1)}</div><div class="irow">${rng("w", "चौड़ाई", 0.1, 1, 0.01, 1, 1)}${rng("h", "ऊँचाई", 0.1, 1, 0.01, 1, 1)}</div></details>
      <details open class="insp"><summary>Rotate & Mirror</summary><div class="irow">${[0, 90, 180, 270].map((r) => `<button class="btn small ${(+it.rotate || 0) === r ? "primary" : "quiet"}" data-rot="${r}" ${dis}>${r}°</button>`).join("")}</div>
        <div class="irow"><label class="chk small"><input type="checkbox" data-tf="flip_h" ${it.flip_h ? "checked" : ""} ${dis}> ⇋ Mirror</label><label class="chk small"><input type="checkbox" data-tf="flip_v" ${it.flip_v ? "checked" : ""} ${dis}> ⇅ Flip</label></div></details>
      <div class="irow"><button class="btn small quiet" data-act="tfreset" ${dis}>सब reset</button><button class="btn small" data-act="fxtab" data-tabto="pro" title="colour wheels, mask, stabilise, denoise, face refine, morph cut">🎛 Pro tools</button></div>`;
  } else if (type === "music") {
    h = `<h3>Background music</h3><p class="small muted">${esc(libItem(it.id)?.name || "")}</p>
      <div class="irow">${field("volume", `<input type="range" data-k="volume" min="0" max="1" step="0.01" value="${it.volume ?? 0.18}" ${dis}>`)}${field("fade (s)", `<input type="range" data-k="fade" min="0" max="6" step="0.5" value="${it.fade ?? 1.5}" ${dis}>`)}</div>
      <div class="irow"><label class="chk small"><input type="checkbox" data-k="duck" ${it.duck !== false ? "checked" : ""} ${dis}> बोलते समय धीमा</label>${field("कितना", `<input type="range" data-k="duck_amount" min="0.1" max="1" step="0.05" value="${it.duck_amount ?? 0.6}" ${dis}>`)}</div>
      <div class="irow">${field("शुरू में fade in (s)", `<input type="number" data-k="fade_in" min="0" max="20" step="0.5" value="${it.fade_in ?? ""}" placeholder="${it.fade ?? 1.5}" ${dis}>`)}${field("आख़िर में fade out (s)", `<input type="number" data-k="fade_out" min="0" max="20" step="0.5" value="${it.fade_out ?? ""}" placeholder="${it.fade ?? 1.5}" ${dis}>`)}</div>
      ${volKfHtml(it, outOf(E.t), outDur(), dis, true)}
      <div class="irow">${field("गाना कहाँ से शुरू (s)", num("start", it.start || 0, 0.5, 0, Math.max(0, (libItem(it.id)?.meta?.duration || 600) - 1)))}${field("video में कब से (s)", num("at", it.at || 0, 0.5, 0, Math.max(0, E.dur - 0.5)))}</div>
      <p class="small muted">गाने का अच्छा हिस्सा (hook/chorus) सीधे चाहिए? “कहाँ से शुरू” में उसका second लिखें। ${it.fit ? "<b>Remix (fit) चालू है — तब “कहाँ से शुरू” नहीं लगता।</b>" : ""}</p>
      <div class="irow"><button class="btn small" data-act="audiotab">🎙 आवाज़ settings</button><button class="btn small danger quiet" data-act="del">${ICON.trash} हटाएँ</button></div>`;
  } else if (type === "global") {
    const id = E.sel.id;
    if (id === "watermark") h = `<h3>Logo / Watermark</h3><p class="small muted">${esc(libItem(it.id)?.name || "")} · पूरे वीडियो पर${it.pos === "free" ? " · खींचकर रखें" : ""}</p>
      <div class="irow">${field("पारदर्शिता", `<input type="range" data-k="opacity" min="0.1" max="1" step="0.05" value="${it.opacity ?? 0.7}" ${dis}>`)}${field("आकार", `<input type="range" data-k="size" min="0.03" max="0.5" step="0.01" value="${it.size ?? 0.12}" ${dis}>`)}</div>
      ${field("जगह", `<select data-k="pos" ${dis}>${["tr", "tl", "br", "bl", "free"].map((p) => `<option value="${p}" ${it.pos === p ? "selected" : ""}>${{ tr: "ऊपर दाएँ", tl: "ऊपर बाएँ", br: "नीचे दाएँ", bl: "नीचे बाएँ", free: "🖱 Free (drag)" }[p]}</option>`).join("")}</select>`)}
      ${it.pos === "free" ? `<div class="irow">${field("X", `<input type="number" data-k="x" min="0" max="1" step="0.01" value="${(it.x ?? 0.5).toFixed(2)}" ${dis}>`)}${field("Y", `<input type="number" data-k="y" min="0" max="1" step="0.01" value="${(it.y ?? 0.5).toFixed(2)}" ${dis}>`)}${field("घुमाव °", `<input type="number" data-k="rotate" min="-180" max="180" step="1" value="${+(it.rotate || 0)}" ${dis}>`)}</div>` : ""}
      <p class="small muted">💡 preview पर logo को खींचकर कहीं भी रख सकते हैं</p>`;
    else if (id === "frame") h = `<h3>Frame / Border</h3><p class="small muted">${esc(libItem(it.id)?.name || "")} · पूरे वीडियो पर</p>${field("opacity", `<input type="range" data-k="opacity" min="0.2" max="1" step="0.05" value="${it.opacity ?? 1}" ${dis}>`)}`;
    else h = `<h3>Color look</h3><p class="small muted">${esc(it.look?.startsWith("lut:") ? libItem(it.look.slice(4))?.name || "LUT" : it.look)} · पूरे वीडियो पर। Color tab में और settings।</p>`;
    h += `<div class="irow"><button class="btn small danger quiet" data-act="del">${ICON.trash} हटाएँ</button></div>`;
  } else if (type === "broll") {
    h = PRO.brollInspector(it, dis);   // overlay clip: speed / ramps / trim / colour / effects / blend / mask / keyframes / own audio
  } else if (type === "sfx") {
    const item = libItem(it.id);
    h = `<h3>${item?.kind === "music" ? "Audio clip" : "SFX / Audio"}</h3><p class="small muted">${esc(item?.name || "?")}${item?.meta?.duration ? " · " + fmt(item.meta.duration) : ""}</p><div class="irow">${field("कब", num("at", it.at, 0.05, 0))}${field("आवाज़", `<input type="range" data-k="volume" min="0" max="2" step="0.05" value="${it.volume ?? 0.8}" ${dis}>`)}</div>
      <div class="irow">${field("कितनी देर (s, खाली = पूरा)", `<input type="number" data-k="dur" min="0" step="0.1" value="${it.dur || ""}" placeholder="पूरा" ${dis}>`)}${field("शुरू से काटें (s)", num("trim", it.trim || 0, 0.1, 0))}${field("track", num("track", it.track || 0, 1, 0, 9))}</div>
      <div class="irow">${field("fade in (s)", num("fade_in", it.fade_in || 0, 0.1, 0, 10))}${field("fade out (s)", num("fade_out", it.fade_out || 0, 0.1, 0, 10))}<label class="chk small"><input type="checkbox" data-k="duck" ${it.duck ? "checked" : ""} ${dis}> बोलते समय धीमा</label></div>
      <div class="irow">${field("Speed", `<select data-k="speed" ${dis}>${[[0.5, "0.5× धीमा"], [0.75, "0.75×"], [1, "1× सामान्य"], [1.25, "1.25×"], [1.5, "1.5×"], [2, "2× तेज़"]].map(([v, l]) => `<option value="${v}" ${(+it.speed || 1) === v ? "selected" : ""}>${l}</option>`).join("")}</select>`)}${field(`Pitch <b>${(+it.pitch || 0) > 0 ? "+" : ""}${+it.pitch || 0}</b> <span class="small muted">(सुर)</span>`, `<input type="range" data-k="pitch" min="-12" max="12" step="1" value="${+it.pitch || 0}" ${dis}>`)}</div>
      <p class="small muted">Speed से सुर नहीं बदलता; Pitch से लंबाई नहीं बदलती (−12 = भारी/मोटी, +12 = पतली)। Pitch का असर export और “🔊 बदलाव सुनें” में सुनाई देता है, timeline के preview में नहीं।</p>
      ${volKfHtml(it, outOf(E.t) - it.at, sfxSpan(it), dis, false)}
      <div class="irow"><button class="btn small" data-act="seek">यहाँ जाएँ</button><button class="btn small danger quiet" data-act="del">${ICON.trash} हटाएँ</button></div>`;
  } else if (type === "speed") {
    h = `<h3>Speed <span class="tag manual">${it.rate}×</span></h3><div class="irow">${field("से", num("start", it.start, 0.1, 0, E.dur))}${field("तक", num("end", it.end, 0.1, 0, E.dur))}</div>
      ${field("rate", `<input type="range" data-k="rate" min="0.25" max="4" step="0.05" value="${it.rate}" ${dis}>`)}<p class="small muted">आवाज़ pitch वही रहती है (atempo)। 1 से कम = slow motion।</p>
      <div class="irow"><button class="btn small" data-act="seek">यहाँ जाएँ</button><button class="btn small danger quiet" data-act="del">${ICON.trash} हटाएँ</button></div>`;
  } else if (type === "short") {
    h = `<h3>Short <span class="tag manual">${(it.end - it.start).toFixed(0)}s</span></h3>
      ${field("Title (YouTube)", `<input data-k="title" value="${esc(it.title || "")}" ${dis}>`)}
      ${field("Hook (वीडियो पर 3s)", `<input data-k="hook" value="${esc(it.hook || "")}" ${dis}>`)}
      <div class="irow">${field("से", num("start", it.start, 0.1, 0, E.dur))}${field("तक", num("end", it.end, 0.1, 0, E.dur))}</div>
      <label class="chk"><input type="checkbox" data-k="selected" ${it.selected !== false ? "checked" : ""} ${dis}> render में शामिल</label>
      ${it.text ? `<p class="small muted" style="max-height:120px;overflow:auto">${esc(it.text)}</p>` : ""}
      <div class="irow"><button class="btn small" data-act="seek">यहाँ जाएँ</button><button class="btn small quiet" data-act="playshort">यह Short चलाएँ</button><button class="btn small danger quiet" data-act="del">${ICON.trash} हटाएँ</button></div>`;
  } else if (type === "caption") {
    const busy = rangeBusy(it.start, it.end); const seg = segOfWord(it.words[0]);
    h = `<h3>Caption</h3><p class="small muted">${fmt(it.start)} – ${fmt(it.end)} (recording का समय)</p>${field("शब्द सुधारें (लिखते ही preview में)", `<textarea data-k="_captext" rows="3" ${dis} ${busy ? "disabled" : ""}>${esc(it.words.map((w) => w.w).join(" "))}</textarea>`)}
      <p class="small muted">शब्दों की गिनती वही रखें तो timing सटीक रहती है। सब मिटा दें = यह caption हटेगा।</p>
      ${busy ? `<p class="small"><span class="spin"></span> यह line दोबारा सुनी जा रही है…</p>` : ""}${altsHtml(seg, dis)}
      <div class="irow"><button class="btn small" data-act="seek">यहाँ जाएँ</button><button class="btn small" data-act="relisten" ${dis} ${busy ? "disabled" : ""}>🔄 दोबारा सुनो</button><button class="btn small danger quiet" data-act="del" ${dis}>${ICON.trash} caption हटाएँ</button></div>`;
  } else if (type === "fxclip") {
    h = fxClipInspector(it, dis);
  } else if (type === "fxglob") {
    const id = E.sel.id; const fx = E.rs.effects;
    h = `<h3>${{ zoom: "Auto zoom", transition: "Transition (हर कट पर)", grade: "Filter (पूरे वीडियो पर)", stack: "Effects (पूरे वीडियो पर)" }[id]}</h3><p class="small muted">${id === "zoom" ? `pattern: ${esc(fx.zoom.mode || "punch")} · कितना ${fx.zoom.strength}` : id === "transition" ? esc((E.ctx.S.presets?.transitions || []).find((t) => t.id === fx.transition)?.label || fx.transition) : id === "grade" ? esc(E.ctx.S.presets?.catalog?.grade_presets?.[fx.grade_preset]?.label || "custom grade") : (fx.stack || []).map((s) => esc(fxDef(s.id)?.label || s.id)).join(", ")}</p>
      <div class="irow"><button class="btn small" data-act="fxtab" data-tabto="${{ zoom: "effects", transition: "transitions", grade: "color", stack: "effects" }[id]}">बदलें</button><button class="btn small danger quiet" data-act="del" ${dis}>${ICON.trash} हटाएँ</button></div>`;
  }
  ins.innerHTML = h;
  $$("[data-k]", ins).forEach((el) => (el.oninput = el.onchange = () => {
    if (!E.canEdit) return;
    const k = el.dataset.k;
    if (k === "_bgon") { it.bg = el.checked ? ($('[data-k="bg"]', ins).value) : ""; }
    else if (k === "_bold") { it.bold = el.checked; }
    else if (k === "_outline") { it.outline_w = el.checked ? (it.outline_w || 0.006) : 0; if (el.checked && !it.outline) it.outline = "#000000"; }
    else if (k === "_shadow") { if (el.checked) { it.shadow = it.shadow || "#000000"; it.shadow_d = it.shadow_d || 0.004; } else { it.shadow = ""; it.shadow_d = 0; } }
    else if (type === "title" && ["in_ms", "out_ms", "loop_ms"].includes(k)) { it[k] = el.value ? +el.value : ""; }
    else if (k === "_kf") { if (el.checked) it.to = { x: it.x ?? 0.5, y: it.y ?? 0.5, scale: it.scale ?? 0.4 }; else delete it.to; touch(); renderInspector(); return; }
    else if (k === "_captext") { clearTimeout(E.capT); const ws = el._ws || it.words; E.capT = setTimeout(() => { if (!E) return; const nw = applyCaptionText({ words: ws }, el.value, true); el._ws = nw; if (nw.length) E.sel = { type: "caption", id: nw[0].start }; if (E.tab === "captions") renderPanel(); }, 350); return; }
    else if (k.startsWith("to.")) { it.to = it.to || {}; it.to[k.slice(3)] = +el.value; }
    else if (type === "music" && (k === "fade_in" || k === "fade_out")) { if (el.value === "") delete it[k]; else it[k] = clamp(+el.value || 0, 0, 20); }
    else if (type === "sfx" && k === "speed") { it.speed = +el.value || 1; if (it.speed === 1) delete it.speed; touch(); renderInspector(); return; }
    else if (el.type === "checkbox") it[k] = el.checked;
    else if (el.type === "number" || el.type === "range") it[k] = +el.value;
    else it[k] = el.value;
    if (k === "fit" || k === "blend" || k === "layout") { touch(); renderInspector(); return; }
    if (k === "anim" || k === "anim_out" || k === "anim_loop") { if (it[k] === "none") delete it[k]; touch(); renderInspector(); renderOverlay(); return; }
    if (k === "cutout") { touch(); if (it.cutout) ensureLibMatte(it.id); renderInspector(); return; }
    if (type === "title" && ["pos", "box", "_outline", "_shadow"].includes(k)) { touch(); renderInspector(); return; }
    if (type === "global" && k === "pos") { if (el.value === "free" && it.x == null) { it.x = 0.5; it.y = 0.5; it.rotate = 0; } touch(); renderInspector(); renderOverlay(); return; }
    if (el.type === "range") { const lb = el.closest(".ifield")?.querySelector("label b"); if (lb) lb.textContent = (+el.value).toFixed(+el.step < 0.01 ? 3 : +el.step < 1 ? 2 : 0); }
    if (k === "bg" && type !== "hook" && !$('[data-k="_bgon"]', ins).checked) it.bg = "";
    if (type === "cut" || type === "short" || type === "speed") { it.start = clamp(it.start, 0, E.dur); it.end = clamp(it.end, it.start + 0.05, E.dur); }
    if (type === "short") E.shortsDirty = true;
    touch();
  }));
  $$("[data-plat]", ins).forEach((el) => (el.onchange = () => { if (!E.canEdit) return; it.platforms = $$("[data-plat]", ins).filter((x) => x.checked).map((x) => x.dataset.plat); if (!it.platforms.length) delete it.platforms; touch(); renderOverlay(); renderTimeline(); }));
  $$("[data-tf]", ins).forEach((el) => (el.oninput = el.onchange = () => { if (!E.canEdit) return; const k = el.dataset.tf; const v = el.type === "checkbox" ? el.checked : el.type === "range" ? +el.value : el.value;
    if (k.startsWith("crop.")) { it.crop = { x: 0, y: 0, w: 1, h: 1, ...(it.crop || {}) }; it.crop[k.slice(5)] = v; it.crop.w = Math.min(it.crop.w, 1 - it.crop.x); it.crop.h = Math.min(it.crop.h, 1 - it.crop.y); if (!it.crop_fit) it.crop_fit = "fit"; } else it[k] = v;
    const lb = el.closest(".ifield")?.querySelector("label b"); if (lb && el.type === "range") lb.textContent = (+el.value).toFixed(2); applyVideoCss(); touch(); if (k === "bg") renderInspector(); if (k === "crop_fit") renderHandles(); }));
  $$("[data-tfbg]", ins).forEach((el) => (el.onclick = () => { if (!E.canEdit) return; it["bg_" + it.bg] = el.dataset.tfbg; applyVideoCss(); touch(); renderInspector(); }));
  { const up = $("#tf-bg-up", ins); if (up) up.onchange = async (e) => { const f = e.target.files[0]; if (!f || !E.canEdit) return; const d = await libUpload(it.bg === "image" ? "image" : "broll", f); if (d) { it["bg_" + it.bg] = d.id; touch(); } applyVideoCss(); renderInspector(); }; }
  $$("[data-cropr]", ins).forEach((b) => (b.onclick = () => { const r = b.dataset.cropr; const vw = E.p.meta?.width || 1280, vh = E.p.meta?.height || 720;
    if (it && !it.crop_fit && r !== "reset") it.crop_fit = "fit";
    if (r === "reset" || r === "free") { it.crop = r === "reset" ? null : { x: 0.05, y: 0.05, w: 0.9, h: 0.9 }; }
    else { const [a, c] = r.split(":").map(Number); const tr = a / c, sr = vw / vh; it.crop = tr < sr ? { w: +(tr / sr).toFixed(3), h: 1, x: +((1 - tr / sr) / 2).toFixed(3), y: 0 } : { w: 1, h: +(sr / tr).toFixed(3), x: 0, y: +((1 - sr / tr) / 2).toFixed(3) }; }
    touch(); applyVideoCss(); renderInspector(); }));
  $$("[data-rot]", ins).forEach((b) => (b.onclick = () => { it.rotate = +b.dataset.rot; touch(); applyVideoCss(); renderInspector(); }));
  bindAlts(ins);
  bindFxClipInspector(ins, it);
  if (type === "broll") PRO.bindBrollInspector(ins, it);
  if (type === "trans") bindTransInspector(ins, it);
  if (type === "video" || type === "seg") { PRO.bindKf(ins, () => applyVideoCss()); PRO.bindKfList(ins); }
  const mc = $("[data-morph]", ins); if (mc) mc.onchange = () => { if (!E.canEdit) return; const g = E.rs.effects.pro?.morph_cut || {};
    if (mc.checked) it.morph = true; else if (g.enabled && g.all) it.morph = false; else delete it.morph; touch(); renderTimeline(); if (E.tab === "cuts") renderPanel(); };
  const lm = $("[data-libmatte]", ins); if (lm) lm.onclick = () => { lm.disabled = true; ensureLibMatte(lm.dataset.libmatte, true); };
  // ---- a cut: give part of it back (or take a bit more) without touching the numbers
  const cutEdit = (parts) => {     // parts = the [start, end] pieces that stay cut; shorter than 0.08s are dropped
    const keep = parts.filter(([a, b]) => b - a >= 0.08).map(([a, b]) => [+clamp(a, 0, E.dur).toFixed(3), +clamp(b, 0, E.dur).toFixed(3)]);
    if (!keep.length) { it.enabled = false; touch(); renderTimeline(); renderPanel(); renderInspector(); return E.ctx.toast("पूरा हिस्सा वापस — कट बंद किया (Ctrl+Z से वापस)"); }
    [it.start, it.end] = keep[0];
    const extra = keep.slice(1).map(([a, b]) => ({ ...JSON.parse(JSON.stringify(it)), id: uid(), start: a, end: b }));
    E.cuts.push(...extra); touch(); renderTimeline(); renderPanel(); renderInspector();
  };
  $$("[data-cutfix]", ins).forEach((b) => (b.onclick = () => { const a = b.dataset.cutfix; const t = E.t, mid = (it.start + it.end) / 2;
    if (a === "play") { E.playCut = true; seek(Math.max(0, it.start - 0.6)); E.stopAt = Math.min(E.dur, it.end + 0.6); return $("#pv", E.root).play(); }
    if (!E.canEdit) return;
    if (a === "all") return cutEdit([]);
    if (a === "h1") return cutEdit([[mid, it.end]]);
    if (a === "h2") return cutEdit([[it.start, mid]]);
    if (a === "phb" || a === "pha" || a === "split") { if (!(t > it.start + 0.04 && t < it.end - 0.04)) return E.ctx.toast("पहले playhead को इस कट के अंदर रखें (timeline पर लाल हिस्से में click करें)");
      return cutEdit(a === "phb" ? [[t, it.end]] : a === "pha" ? [[it.start, t]] : [[it.start, t], [t, it.end]]); }
    const n = parseFloat(a.slice(1)); if (a[0] === "s") cutEdit([[it.start + n, it.end]]); else cutEdit([[it.start, it.end + n]]); }));
  $$("[data-cutword]", ins).forEach((b) => (b.onclick = () => { if (!E.canEdit) return; const [ws, we] = b.dataset.cutword.split("|").map(Number); const pad = 0.04;
    cutEdit([[it.start, ws - pad], [we + pad, it.end]]); E.ctx.toast(`“${b.textContent}” वापस जोड़ा`); }));
  if (type === "music") volKfBind(ins, it, () => outOf(E.t), outDur()); else if (type === "sfx") volKfBind(ins, it, () => outOf(E.t) - it.at, sfxSpan(it));
  $$("[data-act]", ins).forEach((b) => (b.onclick = () => {
    const a = b.dataset.act;
    if (a === "del") deleteSel();
    else if (a === "seek0") seek(0);
    else if (a === "tfreset") { E.rs.effects.transform = {}; touch(); applyVideoCss(); select({ type: "video", id: "main" }); }
    else if (a === "tplay") { seek(srcOf(it.start)); E.stopAt = srcOf(it.end); $("#pv", E.root).play(); }
    else if (a === "tdup") { const c = { ...JSON.parse(JSON.stringify(it)), _id: uid(), start: it.end, end: +Math.min(outDur(), it.end + (it.end - it.start)).toFixed(2) }; E.rs.effects.titles.push(c); touch(); select({ type: "title", id: c._id }); }
    else if (a === "audiotab") { E.tab = "audio"; renderPanel(); document.querySelectorAll?.("[data-tab]").forEach((x) => x.classList.toggle("on", x.dataset.tab === "audio")); }
    else if (a === "seek") seek(type === "seg" ? segIt.a : type === "cut" || type === "short" || type === "speed" ? it.start : type === "caption" ? it.start : srcOf(it.start ?? it.at));
    else if (a === "playshort") { seek(it.start); E.stopAt = it.end; $("#pv", E.root).play(); }
    else if (a === "captext") applyCaptionText(it, $('[data-k="_captext"]', ins).value);
    else if (a === "relisten") relisten([{ start: it.start, end: it.end }]);
    else if (a === "fxtab") { E.tab = b.dataset.tabto; $$(".ed-tabs button", E.root).forEach((x) => x.classList.toggle("on", x.dataset.tab === E.tab)); renderPanel(); }
    else if (a === "fxglobal") { fxClipToGlobal(it); }
    else if (a === "cropmode") { E.cropMode = !E.cropMode; if (E.cropMode && !E.rs.effects.transform?.crop) { E.rs.effects.transform = E.rs.effects.transform || {}; E.rs.effects.transform.crop = { x: 0, y: 0, w: 1, h: 1 }; } renderInspector(); layoutFrame(); renderOverlay(); }
  }));
}
// New wording for one caption line (its words are objects inside E.tr). Empty text = delete the line.
// Returns the line's words after the change (callers keep editing the same line with it).
function applyCaptionText(chunk, text, quiet) {
  if (!chunk || !chunk.words?.length || !E.canEdit) return chunk?.words || [];
  const parts = String(text).trim().split(/\s+/).filter(Boolean);
  const ws = liveWords(chunk.words); if (!ws.length) return [];
  if (!parts.length) { deleteWords(ws); touch(); afterTranscriptEdit(quiet, "caption हटाया"); return []; }
  if (parts.length === ws.length && parts.every((p, i) => p === ws[i].w)) return ws;
  let out = ws;
  if (parts.length === ws.length) ws.forEach((w, i) => (w.w = parts[i]));
  else {
    const s = ws[0].start, e = ws[ws.length - 1].end; const step = (e - s) / parts.length;
    out = parts.map((p, i) => ({ w: p, start: +(s + i * step).toFixed(3), end: +(s + (i + 1) * step).toFixed(3) }));
    // the line may span two transcript segments: take its words out everywhere, put the new ones where it began
    const seg0 = segOfWord(ws[0]); const at = seg0 ? seg0.words.indexOf(ws[0]) : -1; const drop = new Set(ws);
    for (const seg of E.tr.segments) if (seg !== seg0) seg.words = (seg.words || []).filter((w) => !drop.has(w));
    if (seg0) { seg0.words = seg0.words.filter((w, i) => i < at || !drop.has(w)); seg0.words.splice(at, 0, ...out); }
    E.tr.segments = E.tr.segments.filter((sg) => !sg.words || sg.words.length);
  }
  for (const seg of E.tr.segments) if (seg.words?.length) { seg.text = seg.words.map((w) => w.w).join(" "); seg.start = Math.min(seg.start ?? seg.words[0].start, seg.words[0].start); seg.end = Math.max(seg.end ?? 0, seg.words[seg.words.length - 1].end); }
  syncWords(); E.transcriptDirty = true; touch(); afterTranscriptEdit(quiet, "caption बदला");
  return out;
}
// a re-listened segment may come with 2–3 candidate texts → one click picks one
function altsHtml(seg, dis) {
  const alts = (seg?.alts || []).map((a) => (typeof a === "string" ? a : a?.text)).filter(Boolean);
  if (!alts.length) return ""; const { esc } = E.ctx; const i = E.tr.segments.indexOf(seg);
  return `<div class="alts"><span class="small muted">दूसरे विकल्प:</span>${alts.map((a, k) => `<button class="btn small quiet altbtn" data-alt="${i}:${k}" ${dis} title="ये सही है">✓ ${esc(a)}</button>`).join("")}<button class="btn small quiet" data-alt="${i}:x" ${dis} title="अभी वाला ही ठीक है">✕</button></div>`;
}
function bindAlts(root) {
  $$("[data-alt]", root).forEach((b) => (b.onclick = (e) => { e.stopPropagation(); if (!E.canEdit) return; const [i, k] = b.dataset.alt.split(":"); const seg = E.tr.segments[+i]; if (!seg) return;
    if (k !== "x") { const a = seg.alts[+k]; const text = typeof a === "string" ? a : a?.text; const parts = String(text || "").trim().split(/\s+/).filter(Boolean);
      if (Array.isArray(a?.words) && a.words.length) { seg.words = JSON.parse(JSON.stringify(a.words)); seg.text = text || seg.words.map((w) => w.w).join(" "); }
      else if (parts.length) { const s = seg.words?.[0]?.start ?? seg.start, en = seg.words?.length ? seg.words[seg.words.length - 1].end : seg.end; const st = (en - s) / parts.length;
        seg.words = parts.map((p, n) => ({ w: p, start: +(s + n * st).toFixed(3), end: +(s + (n + 1) * st).toFixed(3) })); seg.text = parts.join(" "); } }
    delete seg.alts; syncWords(); E.transcriptDirty = true; touch(); afterTranscriptEdit(false, k === "x" ? "पुराना text रखा" : "चुना हुआ text लगा"); }));
}
function afterTranscriptEdit(quiet, msg) {
  if (E.sel?.type === "caption" && !captionAt(E.sel.id)) E.sel = null;
  renderTimeline(); renderOverlay();
  if (!quiet) { renderInspector(); if (E.tab === "captions") renderPanel(); E.ctx.toast(msg); }
}
// a caption line is identified by its start time (indices shift when lines are edited)
function captionAt(id) { const cs = captionChunks(); return cs.find((c) => Math.abs(c.start - id) < 1e-4) || cs.find((c) => c.start <= id && id < c.end) || null; }

// ---------- side panel ----------
function renderPanel() {
  const panel = $("#ed-panel", E.root); const { esc, stylePreview, S } = E.ctx; const fx = E.rs.effects; const dis = E.canEdit ? "" : "disabled";
  const t = E.tab; let h = "";
  if (t === "cuts") {
    const on = E.cuts.filter((c) => c.enabled !== false);
    h = `<div class="ph"><h3>Auto-cut</h3><span class="small muted">${on.length} कट · ${on.reduce((s, c) => s + c.end - c.start, 0).toFixed(1)}s हटेंगे</span></div>
      <div class="irow"><label class="small muted grow">रुकावट की सीमा <input type="number" id="max-pause" step="0.1" min="0.2" max="3" value="${E.p.edl?.options?.max_pause ?? 0.55}"> s</label><button class="btn small" id="recut" ${dis}>दोबारा ढूँढें</button></div>
      <div class="irow"><button class="btn small quiet" id="cuts-all-on" ${dis}>सब चालू</button><button class="btn small quiet" id="cuts-all-off" ${dis}>सब बंद</button></div>
      ${(() => { const L = { silence: "चुप्पी / लंबा रुकना", filler: "अं-आं (filler)", retake: "दोबारा बोला (retake)", manual: "आपके अपने कट" }; const kinds = Object.keys(L).filter((k) => E.cuts.some((c) => c.reason === k)); if (!kinds.length) return "";
        const gone = on.reduce((x, c) => x + c.end - c.start, 0); const pct = E.dur ? Math.round(gone / E.dur * 100) : 0;
        return `<div class="box cutrep"><b>🧹 सफ़ाई का हिसाब</b><p class="small" style="margin:.2rem 0 .4rem">असली <b>${fmt(E.dur)}</b> → बचेगा <b>${fmt(Math.max(0, E.dur - gone))}</b> <span class="muted">(${pct}% हटा)</span></p>
          ${kinds.map((k) => { const all = E.cuts.filter((c) => c.reason === k); const act = all.filter((c) => c.enabled !== false); const secs = act.reduce((x, c) => x + c.end - c.start, 0);
            return `<div class="cutrep-row"><label class="chk small"><input type="checkbox" data-cutkind="${k}" ${act.length ? "checked" : ""} ${dis}> <span class="tag ${k}">${L[k]}</span></label><span class="small muted">${act.length}/${all.length} · ${secs.toFixed(1)}s</span><button class="btn small quiet ${E.cutFilter === k ? "on" : ""}" data-cutfilter="${k}">${E.cutFilter === k ? "सब दिखाओ" : "सिर्फ़ ये"}</button></div>`; }).join("")}
          <p class="small muted" style="margin:.4rem 0 0">किसी तरह के सारे कट एक साथ बंद/चालू करें। कोई एक कट वापस चाहिए तो नीचे list में उसका tick हटाएँ, या कट पर click करके “वापस” के बटन इस्तेमाल करें।</p></div>`; })()}
      <ul class="plist">${[...E.cuts].filter((c) => !E.cutFilter || c.reason === E.cutFilter).sort((a, b) => a.start - b.start).map((c) => `<li class="${c.enabled === false ? "off" : ""} ${E.sel?.type === "cut" && E.sel.id === c.id ? "sel" : ""}" data-cut="${c.id}">
        <input type="checkbox" ${c.enabled !== false ? "checked" : ""} ${dis}><span class="tag ${c.reason}">${{ silence: "चुप्पी", filler: "अं-आं", retake: "retake", manual: "आपका" }[c.reason] || c.reason}</span><span class="grow small">${esc(c.text || "")}</span><button class="ibtn mbtn ${morphOn(c) ? "on" : ""}" data-cmorph="${c.id}" title="🌗 Morph cut — इस jump cut को smooth करें" ${dis}>🌗</button><span class="small muted">${fmt(c.start)}</span></li>`).join("")}</ul>
      <p class="small muted">अपना कट: वीडियो में I दबाएँ, फिर O, फिर X (या “हटाएँ”)।</p>`;
  } else if (t === "captions" && E.capMode === "text") {
    h = `<div class="seg capmode"><button data-capmode="style">💬 Captions</button><button data-capmode="text" class="on">✂ Text से edit</button></div>${noTranscriptBox()}${PRO.textDocHtml(dis)}`;
  } else if (t === "captions") {
    const ov = E.rs.captions;
    h = `<div class="seg capmode"><button data-capmode="style" class="on">💬 Captions</button><button data-capmode="text" title="transcript को document की तरह edit करें — शब्द हटाओ, वीडियो कटे">✂ Text से edit</button></div>${noTranscriptBox()}<div class="ph"><h3>Caption style</h3><label class="chk small"><input type="checkbox" id="burn" ${E.rs.burn_captions !== false ? "checked" : ""} ${dis}> वीडियो में जलाएँ</label></div>
      <div class="styles">${(S.presets?.caption_styles || []).map((cs) => stylePreview(cs, E.rs.caption_style === cs.id)).join("")}</div>
      <h4>अपने हिसाब से</h4>
      <div class="irow">${field("आकार", `<input type="range" id="cap-size" min="0.6" max="1.8" step="0.05" value="${ov.size_scale ?? 1}" ${dis}>`)}${field("जगह", `<select id="cap-pos" ${dis}><option value="">style जैसी</option>${["bottom", "center", "top"].map((p) => `<option value="${p}" ${ov.position === p ? "selected" : ""}>${{ bottom: "नीचे", center: "बीच", top: "ऊपर" }[p]}</option>`).join("")}</select>`)}</div>
      <div class="irow">${field("शब्द / line", `<input type="number" id="cap-maxw" min="1" max="12" placeholder="${styleOf()?.max_words || 5}" value="${ov.max_words || ""}" ${dis} title="एक line में कितने शब्द (style default: ${styleOf()?.max_words || 5})">`)}${field("lines", `<select id="cap-maxl" ${dis} title="कितनी lines एक साथ दिखें"><option value="" ${!ov.max_lines ? "selected" : ""}>style (${styleOf()?.max_lines || 2})</option>${[1, 2, 3, 4].map((n) => `<option value="${n}" ${+ov.max_lines === n ? "selected" : ""}>${n} line${n > 1 ? "s" : ""}</option>`).join("")}</select>`)}</div>
      <div class="irow">${field("font", `<select id="cap-font" ${dis}><option value="">style जैसा</option>${fontOpts(ov.font)}</select>`)}</div>
      <div class="irow">${field("अक्षर", `<input type="color" id="cap-primary" value="${ov.primary || "#ffffff"}" ${dis}>`)}${field("highlight", `<input type="color" id="cap-highlight" value="${ov.highlight || "#ffd400"}" ${dis}>`)}${field("outline", `<input type="color" id="cap-outline-color" value="${ov.outline_color || "#000000"}" ${dis}>`)}${field("", `<label class="chk small"><input type="checkbox" id="cap-usecolors" ${ov.primary ? "checked" : ""} ${dis}> रंग लागू</label>`)}</div>
      <div class="irow"><label class="chk small"><input type="checkbox" id="cap-italic" ${ov.italic === true ? "checked" : ""} ${dis}> <i>तिरछा (italic)</i></label><label class="chk small"><input type="checkbox" id="cap-upper" ${ov.uppercase === true ? "checked" : ""} ${dis}> ABC uppercase</label><label class="chk small"><input type="checkbox" id="cap-bold" ${ov.bold === false ? "" : "checked"} ${dis}> <b>bold</b></label></div>
      <div class="irow">${field("अक्षरों के बीच जगह", `<input type="range" id="cap-spacing" min="-0.005" max="0.02" step="0.001" value="${ov.letter_spacing === "" || ov.letter_spacing == null ? 0 : ov.letter_spacing}" ${dis}>`)}${field("outline मोटाई", `<input type="range" id="cap-outline" min="0" max="3" step="0.1" value="${ov.outline_scale === "" || ov.outline_scale == null ? 1 : ov.outline_scale}" ${dis}>`)}${field("shadow", `<input type="range" id="cap-shadow" min="0" max="3" step="0.1" value="${ov.shadow_scale === "" || ov.shadow_scale == null ? 1 : ov.shadow_scale}" ${dis}>`)}</div>
      ${sub2Html(dis)}
      <h4>Hook (शुरू के 3 सेकंड)</h4>${field("", `<input id="hook" value="${esc(E.rs.hook.text || "")}" placeholder="4 बजे उठने वाला लड़का" ${dis}>`)}
      <h4>Caption text सुधारें · ${captionChunks().length}</h4><p class="small muted">किसी line पर क्लिक करके शब्द बदलें (गलत सुना हो तो)। Enter = सेव। आपके सुधार channel याद रखता है — अगली videos में अपने-आप ठीक होंगे।</p>
      <div class="irow"><input id="fr-find" placeholder="गलत शब्द" ${dis}><input id="fr-repl" placeholder="सही शब्द" ${dis}><button class="btn small" id="fr-go" ${dis}>सब बदलें</button></div>
      <div class="irow"><button class="btn small quiet" id="re-asr" ${dis} title="बेहतर model + आपकी शब्दावली के साथ">🔁 transcript दोबारा बनाएँ</button><label class="btn small quiet ${E.canEdit ? "" : "disabled"}" title="दूसरे software से बनी subtitle फ़ाइल (.srt / .vtt) — वही transcript बन जाएगी, बिना दोबारा सुने">📄 SRT से transcript<input type="file" class="srt-in" accept=".srt,.vtt,text/plain,text/vtt" hidden ${E.canEdit ? "" : "disabled"}></label><span class="small muted">${E.p.transcript?.model ? `model: ${esc(E.p.transcript.model)}` : ""}${E.p.transcript?.fixes_applied ? ` · ${E.p.transcript.fixes_applied} शब्द याद से सुधरे` : ""}${E.p.transcript?.polished_words ? ` · AI ने ${E.p.transcript.polished_words} सुधारे` : ""}</span></div>
      <div class="irow capbar"><button class="btn small quiet" id="cap-io-del" ${dis} title="In–Out के बीच के सारे caption शब्द हटाएँ">🗑 I–O के captions</button><button class="btn small quiet" id="cap-io-rel" ${dis} title="In–Out वाला हिस्सा दोबारा सुनें">🔄 I–O दोबारा सुनो</button>
        ${E.capSel.size ? `<button class="btn small" id="cap-sel-rel" ${dis}>🔄 चुनी ${E.capSel.size} lines दोबारा सुनो</button><button class="btn small danger quiet" id="cap-sel-del" ${dis}>🗑 चुनी lines हटाएँ</button>` : `<span class="small muted">☐ से कई lines चुनें</span>`}</div>
      <ul class="plist caps">${(() => { const cs = captionChunks(); const firstOf = new Set(); return cs.map((c) => { const seg = segOfWord(c.words[0]); const showAlts = seg && seg.alts?.length && !firstOf.has(seg) && firstOf.add(seg);
        const busy = rangeBusy(c.start, c.end); const sel = E.sel?.type === "caption" && captionAt(E.sel.id)?.start === c.start;
        return `<li data-capst="${c.start}" class="${sel ? "sel" : ""} ${busy ? "busy" : ""}"><input type="checkbox" class="capchk" data-capst="${c.start}" ${E.capSel.has(c.start) ? "checked" : ""} ${dis}><span class="small muted capt">${fmt(c.start)}</span>${spkTag(c.start + 0.05)}
          <input class="capedit" data-capst="${c.start}" value="${esc(c.words.map((w) => w.w).join(" "))}" ${dis} ${busy ? "disabled" : ""}>
          ${busy ? `<span class="spin" title="दोबारा सुन रहे…"></span>` : `<button class="ibtn" data-caprel="${c.start}" title="🔄 दोबारा सुनो — सिर्फ़ यह line फिर से transcribe" ${dis}>🔄</button>`}<button class="ibtn" data-capdel="${c.start}" title="यह caption हटाएँ" ${dis} ${busy ? "disabled" : ""}>${ICON.trash}</button>
          ${showAlts ? altsHtml(seg, dis) : ""}</li>`; }).join(""); })() || `<li class="small muted">अभी कोई caption नहीं</li>`}</ul>`;
  } else if (t === "text") {
    h = `<div class="ph"><h3>Text</h3><span class="small muted">playhead पर जुड़ेगा</span></div>
      <div class="irow" style="margin-bottom:.6rem"><button class="btn small" id="hook-edit" ${dis}>🪝 Heading / Hook ${E.rs.hook.text ? "बदलें" : "जोड़ें"}</button>${E.rs.hook.text ? `<span class="small muted grow" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(E.rs.hook.text)}</span>` : ""}</div>
      <div class="box hookbox"><div class="row between"><b>🎯 Hook studio</b><button class="btn small" id="hk-load">score + options</button></div><div id="hk-body" class="small muted">पहले 3 सेकंड कितने दमदार हैं — score, सुधार और 3 hook options।</div></div>
      <div class="box"><div class="row between"><b>🅰 Font Studio</b><button class="btn small primary" id="fs-open" ${dis}>खोलें</button></div><p class="small muted" style="margin:.3rem 0 0">हिंदी/English stylish text — gradient, 3D, outline, glow, सजावटी curl वाले सिरे। बनते ही sticker बनकर playhead पर लगता है।</p></div>
      ${textGallery(dis)}
      <div class="box"><b>अपने fonts</b><p class="small muted">Google Fonts या किसी free site से .ttf/.otf font upload करें — text, captions और heading सब में चुन सकेंगे। ${(E.lib || []).filter((x) => x.kind === "font").map((x) => `<span class="pill small" style="font-family:'${esc(x.meta?.family || x.name)}'">${esc(x.meta?.family || x.name)}</span>`).join(" ")}</p>
        <label class="btn small">⬆ Font upload<input type="file" id="font-up" accept=".ttf,.otf" multiple hidden ${dis}></label><div id="lib-progress"></div></div>
      <h4>Timeline पर</h4><ul class="plist">${fx.titles.map((ti) => `<li class="${E.sel?.type === "title" && E.sel.id === ti._id ? "sel" : ""}" data-title-id="${ti._id}"><span class="grow small">${esc(ti.text)}</span><span class="small muted">${fmt(ti.start)}</span></li>`).join("") || `<li class="muted small">अभी कोई text नहीं</li>`}</ul>`;
  } else if (t === "ai") {
    const A = E.ai; const K = { hook: "🎬 Hook video (शुरुआत)", broll: "🎞 B-roll", background: "🖼 Cutout background", thumbnail: "🏷 Thumbnail background" };
    const V = E.vz, vp = V?.providers || {}; const SRC = [["stock_video", "Stock video (Pixabay)", vp.stock], ["stock_photo", "Stock photo (Pixabay)", vp.stock], ["ai_image", "AI तस्वीर", !!vp.ai_image], ["ai_video", `AI video${vp.ai_video_usd ? " ≈ $" + vp.ai_video_usd + "/clip" : ""}`, !!vp.ai_video && !!vp.ai_image], ["library", "मेरी Library से", true]];
    h = supHtml(dis) + `<div style="margin-top:1.2rem"></div>` + spkHtml(dis) + `<div class="ph" style="margin-top:1.2rem"><h3>🎬 आवाज़ से visuals</h3><span class="small muted">अपने-आप</span></div>
      <p class="small muted">आप जो बोलते हैं उसके हिसाब से Vividora लाइनें चुनता है, हर लाइन के लिए खोज के शब्द और AI prompt पहले से तैयार करता है, और आपके चुने source से video/तस्वीर लाकर उसी जगह timeline पर लगा देता है। हर चीज़ बदली जा सकती है।</p>
      <div class="irow"><select id="vz-n" title="कितनी लाइनें">${[4, 6, 8, 12].map((n) => `<option ${n === (E.vzN || 6) ? "selected" : ""}>${n}</option>`).join("")}</select><button class="btn small primary" id="vz-go" ${dis}>✨ सुझाव बनाएँ</button>${V?.items?.length ? `<button class="btn small" id="vz-all" ${dis}>सब लगाएँ</button>` : ""}</div>
      ${V ? `<label class="chk small"><input type="checkbox" id="vz-sfx" ${E.vzSfx !== false ? "checked" : ""}> हर visual के साथ हल्की whoosh आवाज़</label>
        ${V.items.length ? "" : `<p class="note">कोई लाइन नहीं मिली — वीडियो बहुत छोटा है या transcript में बोलने वाली लाइनें नहीं हैं।</p>`}
        ${!vp.stock && !vp.ai_image ? `<p class="note">अभी सिर्फ़ “मेरी Library से” चलेगा। keys <a href="#/api">API & Keys</a> page में डालें: Stock के लिए <code>PIXABAY_API_KEY</code>, AI तस्वीर के लिए <code>CLOUDFLARE_ACCOUNT_ID</code> + <code>CLOUDFLARE_API_TOKEN</code>, AI video के लिए <code>FAL_KEY</code> डालें।</p>` : ""}
        ${V.items.some((x) => x.by === "words") ? `<p class="small muted">⚠ AI (Gemini) नहीं मिला, इसलिए खोज के शब्द आपकी लाइन से ही लिए गए हैं। Stock खोज English में बेहतर चलती है — शब्द English में बदल लें।</p>` : ""}
        ${V.items.map((x, i) => { const ai = x.src === "ai_image" || x.src === "ai_video"; return `<div class="box aicard" data-vzrow="${i}"><div class="row between"><b>⏱ ${fmt(x.start)}</b><span class="small ${x.status === "error" ? "err" : "muted"}">${esc(x.msg || "")}</span></div>
          <p class="small muted">“${esc(x.text.slice(0, 140))}”</p>
          <div class="irow"><select data-vz="src" ${dis}>${SRC.map(([v, l, ok]) => `<option value="${v}" ${x.src === v ? "selected" : ""} ${ok ? "" : "disabled"}>${esc(l)}${ok ? "" : " — set नहीं"}</option>`).join("")}</select><select data-vz="layout" ${dis}><option value="cover" ${x.layout !== "pip" ? "selected" : ""}>पूरी screen</option><option value="pip" ${x.layout === "pip" ? "selected" : ""}>छोटी window (कोने में)</option></select></div>
          ${ai ? `<textarea data-vz="image_prompt" rows="3" title="AI तस्वीर का prompt" ${dis}>${esc(x.image_prompt)}</textarea>${x.src === "ai_video" ? `<input data-vz="video_prompt" value="${esc(x.video_prompt || "")}" title="AI video में क्या हिले" ${dis}>` : ""}` : `<input data-vz="query" value="${esc(x.query)}" title="खोज के शब्द (English बेहतर)" ${dis}>`}
          <div class="irow"><button class="btn small primary" data-vzgo="${i}" ${dis} ${x.status === "busy" ? "disabled" : ""}>${x.status === "busy" ? "⏳ ला रहे हैं…" : x.status === "done" ? "✓ लगा — दोबारा" : "लगाएँ"}</button><button class="btn small quiet" data-vzseek="${i}">यहाँ जाएँ</button>${ai ? `<button class="btn small quiet" data-vzcopy="${i}">prompt copy</button>` : ""}<button class="btn small quiet" data-vzdel="${i}">हटाएँ</button></div></div>`; }).join("")}` : ""}
      <div class="ph" style="margin-top:1rem"><h3>AI Prompt Studio</h3><span class="small muted">Grok · ChatGPT · Veo</span></div>
      <p class="small muted">Transcript से prompts बनते हैं। Copy करके Grok Imagine / ChatGPT में बनाएँ, फिर बना हुआ file यहीं “लगाएँ” से upload करें — सही जगह अपने-आप लग जाएगा।</p>
      <div class="irow"><select id="ai-plat"><option value="">platform: auto</option><option value="short">9:16 Shorts/Reels</option><option value="long">16:9 YouTube</option></select><select id="ai-n">${[2, 4, 6, 8].map((n) => `<option ${n === (E.aiN || 4) ? "selected" : ""}>${n}</option>`).join("")}</select><button class="btn small primary" id="ai-go">✨ prompts बनाएँ</button></div>
      ${A?.batch ? `<div class="box"><b>⚡ सब एक बार में</b><p class="small muted">${A.batch.count} prompts एक ही message में — ChatGPT/Grok में एक बार paste करें, सारी images/clips एक ही chat में बनेंगी (बार-बार credit नहीं)।</p>
        <div class="irow"><button class="btn small primary" data-aiall="chatgpt">सब copy → ChatGPT ↗</button>${A.batch.videos ? `<button class="btn small" data-aiall="grok">${A.batch.videos} video prompts → Grok ↗</button>` : ""}</div>
        ${E.aiPack?.pack?.pinned_comment ? `<p class="small">📌 Pin comment: “${esc(E.aiPack.pack.pinned_comment)}” <button class="btn small quiet" id="ai-pin">copy</button></p>` : ""}
        ${E.aiPack?.llm?.provider ? `<p class="small muted">AI: ${E.aiPack.llm.calls} calls · ${E.aiPack.llm.saved} बार cache से (credit बचा)</p>` : ""}</div>` : ""}
      <div id="ai-list">${A ? A.items.map((x, i) => `<div class="box aicard"><div class="row between"><b>${K[x.kind] || x.kind}</b><span class="small muted">${x.at != null ? "⏱ " + fmt(x.at) : ""} ${x.seconds ? `· ${x.seconds}s video` : "· image"} · ${esc(x.aspect)}${x.source === "ai" ? " · AI" : ""}</span></div>
          ${x.line ? `<p class="small muted">“${esc(x.line.slice(0, 120))}”</p>` : ""}${x.hindi && x.hindi !== x.line ? `<p class="small">${esc(x.hindi)}</p>` : ""}
          <textarea data-aip="${i}" rows="4">${esc(x.prompt)}</textarea>
          <div class="irow"><button class="btn small" data-aicopy="${i}">Copy</button><button class="btn small" data-aiopen="grok:${i}">Grok ↗</button><button class="btn small" data-aiopen="chatgpt:${i}">ChatGPT ↗</button><button class="btn small quiet" data-aiopen="gemini:${i}">Gemini ↗</button>
          <label class="btn small primary">⬆ बना file लगाएँ<input type="file" data-aiup="${i}" accept="video/*,image/*" hidden ${dis}></label></div></div>`).join("") : `<p class="small muted">ऊपर “prompts बनाएँ” दबाएँ।</p>`}</div><div id="lib-progress"></div>`;
  } else if (t === "transitions") {
    const nCuts = E.cuts.filter((c) => c.enabled !== false).length;
    h = `<div class="ph"><h3>Transitions</h3><span class="small muted">${nCuts} कट</span></div>
      <p class="small muted">यहाँ चुना हुआ transition हर कट पर लगेगा। किसी एक कट पर अलग चाहिए तो timeline में उस कट (लाल) पर क्लिक करें → “इस कट पर transition”।</p>
      <div class="box"><b>Transition (हर कट पर)</b><p class="small muted" style="margin:.2rem 0">Effect-style (cut पर flash/blur…):</p><div class="trgrid">${(S.presets?.transitions || []).filter((t) => !t.id.startsWith("x_")).map((t) => `<button class="trbtn ${(fx.transition || "none") === t.id ? "on" : ""}" data-tr="${t.id}" ${dis}><i class="tr-${t.id}"></i>${esc(t.label)}</button>`).join("")}</div>
        <p class="small muted" style="margin:.5rem 0 .2rem">Clip transitions (दोनों clips 0.4s overlap — wipe/slide/dissolve, CapCut जैसे):</p><div class="trgrid">${(S.presets?.transitions || []).filter((t) => t.id.startsWith("x_")).map((t) => `<button class="trbtn ${(fx.transition || "none") === t.id ? "on" : ""}" data-tr="${t.id}" ${dis}><i class="tr-x"></i>${esc(t.label)}</button>`).join("")}</div><p class="small muted">एक कट के लिए अलग: timeline पर कट चुनें → inspector।</p></div>`;
  } else if (t === "media" || t === "audio" || t === "overlay" || t === "stickers") {
    const kinds = t === "media" ? ["broll", "image", "sticker"] : t === "audio" ? ["music", "sfx", "voice"] : t === "stickers" ? ["sticker"] : ["sticker", "image", "logo", "frame", "lut"];
    if (!kinds.includes(E.libKind)) E.libKind = kinds[0];
    const subTags = { sticker: ["", "popup", "emoji", "social", "shape"], music: ["", "motivational", "emotional", "lofi", "upbeat", "cinematic", "story", "energetic", "news"], frame: ["", "vertical", "horizontal"], broll: ["", "background", "overlay"] }[E.libKind] || [];
    const lq = (E.libQ || "").toLowerCase();
    const MF = (E.libMF = E.libMF || { mood: "", genre: "", bpmMin: 0, bpmMax: 0, dur: 0, comm: false, fav: false });
    const musicOk = (x) => { if (E.libKind !== "music") return true; const m = x.meta || {};
      if (MF.mood && !(m.moods || []).includes(MF.mood) && !(`,${x.tags},`).includes(`,${MF.mood},`)) return false;
      if (MF.genre && !(m.genres || []).includes(MF.genre) && !(`,${x.tags},`).includes(`,${MF.genre},`)) return false;
      if (MF.bpmMin && (m.bpm || 0) < MF.bpmMin) return false; if (MF.bpmMax && (m.bpm || 999) > MF.bpmMax) return false;
      if (MF.dur && (m.duration || 0) > MF.dur) return false; if (MF.fav && !m.fav) return false;
      if (MF.comm && E.musicComm && E.musicComm[x.id] === false) return false; return true; };
    const items = (E.lib || []).filter((x) => x.kind === E.libKind && (!E.libTag || (`,${x.tags},`).includes(`,${E.libTag},`)) && (!lq || x.name.toLowerCase().includes(lq) || (x.tags || "").includes(lq)) && musicOk(x));
    const music = fx.music, wm = fx.watermark;
    const pclips = E.p.assets.filter((a) => a.kind === "clip").sort((a, b) => (a.meta?.order || 0) - (b.meta?.order || 0));
    const clipBox = t === "media" && !E.montage ? `<div class="box"><div class="row between"><b>Project clips · ${pclips.length || 1}</b>${E.canEdit ? `<label class="btn small">+ clip जोड़ें<input type="file" id="clip-file" accept="video/*,.mkv,.mts" multiple hidden></label>` : ""}</div>
        <p class="small muted">कई recordings एक timeline पर क्रम से जुड़ती हैं। clip जोड़ने/हटाने पर transcript और कट दोबारा बनते हैं।</p>
        ${pclips.length ? `<ol class="plist" style="padding-left:1.2rem">${pclips.map((c) => `<li><span class="grow small">${esc(c.label || "clip")}</span>${E.canEdit ? `<button class="ibtn" data-clipdel="${c.id}">${ICON.trash}</button>` : ""}</li>`).join("")}</ol><div class="row"><button class="btn small" id="clip-rebuild" ${E.canEdit ? "" : "disabled"}>दोबारा जोड़ें & process</button></div>` : `<p class="small muted">यह project एक ही recording से बना है — और clips जोड़ने पर सब एक साथ जुड़ जाएँगे।</p>`}
        <div id="clip-progress"></div></div>` : "";
    h = `<div class="ph"><h3>${{ media: "Media library", audio: "Audio", overlay: "Overlay", stickers: "Stickers" }[t]}</h3><span class="small muted">खींचकर preview/timeline पर छोड़ें या “+”</span></div>${clipBox}
      <div class="seg">${kinds.map((k) => `<button data-kind="${k}" class="${E.libKind === k ? "on" : ""}">${LIB_KINDS.find((x) => x[0] === k)[1]}</button>`).join("")}</div>
      <label class="drop small ${dis ? "off" : ""}"><input type="file" id="lib-file" multiple hidden ${dis}>${ICON.plus} ${E.libKind} upload करें <span class="muted">(${{ music: "mp3/wav", sfx: "mp3/wav", voice: "mp3/wav", broll: "mp4/mov", image: "png/jpg", sticker: "png (transparent)", logo: "png", frame: "png 1080×1920/1920×1080 transparent", lut: ".cube" }[E.libKind]})</span></label>
      <div id="lib-progress"></div>
      <div class="irow"><input id="lib-q" placeholder="खोजें…" value="${esc(E.libQ || "")}" style="flex:1">${t === "stickers" ? `<button class="btn small primary" id="stk-search" title="Tenor पर खोजें">🔍 Tenor</button>` : ""}<a class="btn small quiet" href="#/library" title="पूरी library">⤢</a></div>
      ${t === "stickers" && (E.stkWeb || []).length ? `<div class="box" style="margin:.3rem 0"><b class="small">Tenor results</b> <button class="btn small quiet" id="stk-clear">✕ बंद</button><div class="lib grid" style="margin-top:.3rem">${(E.stkWeb || []).map((x, i) => `<div class="stk-web" data-stki="${i}" style="cursor:pointer" title="${esc(x.title)}"><img src="${esc(x.preview)}" alt="" loading="lazy" style="object-fit:contain;width:72px;height:72px;background:repeating-conic-gradient(#1a2130 0 25%,#222b3b 0 50%) 50%/8px 8px;border-radius:6px"></div>`).join("")}</div></div>` : ""}
      ${subTags.length ? `<div class="seg wrap" style="flex-wrap:wrap;margin:.3rem 0">${subTags.map((tg) => `<button data-ltag="${tg}" class="${(E.libTag || "") === tg ? "on" : ""}">${tg || "सब"}</button>`).join("")}</div>` : ""}
      ${E.libKind === "music" ? musicFilterHtml(MF, fx) : ""}
      ${t === "audio" && !E.montage ? quickRecHtml(dis, "mic") : ""}${t === "media" && !E.montage ? quickRecHtml(dis, "cam") : ""}
      ${t === "audio" ? audioControls(dis) + PRO.musicFitHtml(dis) + dubBox(dis) : ""}
      ${t === "overlay" && E.libKind === "logo" ? `<div class="box"><b>Watermark</b>${wm.id ? `<p class="small">${esc(libItem(wm.id)?.name || "")}</p>` : `<p class="small muted">logo चुनकर “लगाएँ”</p>`}
        <div class="irow">${field("पारदर्शिता", `<input type="range" id="wm-op" min="0.1" max="1" step="0.05" value="${wm.opacity}" ${dis}>`)}${field("आकार", `<input type="range" id="wm-size" min="0.06" max="0.3" step="0.01" value="${wm.size}" ${dis}>`)}</div>
        ${field("जगह", `<select id="wm-pos" ${dis}>${["tr", "tl", "br", "bl", "free"].map((p) => `<option value="${p}" ${wm.pos === p ? "selected" : ""}>${{ tr: "ऊपर दाएँ", tl: "ऊपर बाएँ", br: "नीचे दाएँ", bl: "नीचे बाएँ", free: "🖱 Free" }[p]}</option>`).join("")}</select>`)}
        ${wm.id ? `<button class="btn small quiet" id="wm-clear">हटाएँ</button>` : ""}</div>` : ""}
      ${t === "overlay" && E.libKind === "frame" ? `<div class="box"><b>Frame / border</b>${fx.frame?.id ? `<p class="small">${esc(libItem(fx.frame.id)?.name || "")}</p>` : `<p class="small muted">frame PNG चुनकर “लगाएँ”</p>`}
        ${field("opacity", `<input type="range" id="frm-op" min="0.2" max="1" step="0.05" value="${fx.frame?.opacity ?? 1}" ${dis}>`)}${fx.frame?.id ? `<button class="btn small quiet" id="frm-clear">हटाएँ</button>` : ""}</div>` : ""}
      ${t === "overlay" && E.libKind === "lut" ? `<p class="small muted">LUT (.cube) लगाने पर Effects का look बदल जाता है। अभी: <b>${fx.look?.startsWith("lut:") ? esc(libItem(fx.look.slice(4))?.name || "LUT") : "कोई नहीं"}</b></p>` : ""}
      <ul class="lib ${["sticker", "image", "frame", "logo"].includes(E.libKind) ? "grid" : ""}">${E.lib === null ? `<li class="muted small">लोड हो रहा…</li>` : items.map((x) => `<li data-lib="${x.id}" draggable="${E.canEdit ? "true" : "false"}" title="खींचकर preview या timeline पर छोड़ें">
        ${["image", "logo", "sticker", "frame"].includes(x.kind) ? `<img src="${x.url}" alt="" loading="lazy" style="object-fit:contain;background:repeating-conic-gradient(#1a2130 0 25%,#222b3b 0 50%) 50%/10px 10px">` : x.kind === "broll" ? `<video src="${x.url}#t=0.5" muted preload="metadata"></video>` : `<i class="libicon">${ICON.audio}</i>`}
        <div class="grow"><b class="small">${esc(x.name)}</b><span class="small muted">${x.meta?.duration ? fmt(x.meta.duration) : ""}${x.meta?.width ? ` · ${x.meta.width}×${x.meta.height}` : ""}${x.kind === "music" && x.meta?.bpm ? ` · ${Math.round(x.meta.bpm)} BPM` : ""}${x.kind === "music" && x.meta?.moods?.length ? ` · ${x.meta.moods.slice(0, 2).join(", ")}` : ""}${x.kind === "music" && E.musicComm && E.musicComm[x.id] === false ? ` · <span style="color:var(--rose)">NC</span>` : ""}</span></div>
        ${x.kind === "music" ? `<button class="ibtn" data-fav="${x.id}" title="पसंदीदा">${x.meta?.fav ? "★" : "☆"}</button>` : ""}
        ${x.kind === "music" || x.kind === "sfx" || x.kind === "voice" || x.kind === "broll" ? `<button class="ibtn" data-prev="${x.id}" title="सुनें/देखें">${ICON.play}</button>` : ""}
        ${x.kind === "music" ? `<button class="btn small" data-addclip="${x.id}" title="किसी audio track पर clip की तरह (playhead से)" ${dis}>+ clip</button>` : ""}<button class="btn small primary" data-add="${x.id}" ${dis}>${{ music: "लगाएँ", logo: "लगाएँ", lut: "लगाएँ", frame: "लगाएँ" }[x.kind] || "+ जोड़ें"}</button>
        <button class="ibtn" data-del="${x.id}" title="library से हटाएँ" ${dis}>${ICON.trash}</button></li>`).join("") || `<li class="muted small">अभी कुछ नहीं — ऊपर से upload करें।</li>`}</ul>`;
  } else if (t === "montage") {
    const mo = E.mo; const lib = E.lib || []; const clips = lib.filter((x) => x.kind === "broll" || x.kind === "image"); const musics = lib.filter((x) => x.kind === "music"); const logos = lib.filter((x) => x.kind === "logo");
    const vert = (S.presets?.platforms || []); const chosen = mo.clips.map((c) => lib.find((x) => x.id === c.id)).filter(Boolean);
    const looks = S.presets?.looks || []; const grades = Object.entries(S.presets?.catalog?.grade_presets || {}); const auto = mo.mode === "auto";
    const job = E.p.jobs?.find((j) => (j.kind === "montage" || j.kind === "montage_plan") && j.status === "running");
    const pl = mo.plan; const FXL = MOFX;
    const sel = (id, opts, v) => `<select id="${id}" ${dis}>${opts.map(([k, l]) => `<option value="${k}" ${String(v) === String(k) ? "selected" : ""}>${l}</option>`).join("")}</select>`;
    const frm = (it, at) => it?.url ? (it.kind === "image" ? it.url : it.url.replace("/file?", "/frame?") + `&at=${(+at + 0.3).toFixed(2)}`) : "";
    const segRow = (sg, i) => { const it = libItem(sg.clip); const src = frm(it, sg.src_in); const tag = sg.intro ? " 🎬intro" : sg.outro ? " 🏁outro" : sg.ramp ? " 🎢ramp" : sg.pinned ? " 📌" : "";
      return `<li class="moseg ${sg.keep === false ? "off" : ""} ${E.moSel === i ? "sel" : ""}" data-mosel="${i}">
        <span class="mothumb">${src ? `<img src="${src}" alt="" loading="lazy">` : ""}</span>
        <span class="mobody"><span class="small"><b>${i + 1}.</b> ${esc((it?.name || "clip").slice(0, 14))} ${sg.highlight ? "⭐" : ""}${sg.face ? " 🙂" : ""}${sg.speed < 1 && !sg.ramp ? " 🐢" : ""}${tag} <span class="muted">${it?.kind === "image" ? "photo" : "⏱" + fmt(sg.src_in)} · ${(+sg.dur).toFixed(2)}s</span></span>
        <span class="morow"><select data-mofx="${i}" ${dis}>${Object.entries(FXL).map(([k, l]) => `<option value="${k}" ${sg.fx === k ? "selected" : ""}>${l}</option>`).join("")}</select>
        <button class="ibtn" data-moalt="${i}" title="इसी clip का दूसरा अच्छा हिस्सा" ${dis}>↻</button><button class="ibtn" data-momv="${i}:-1" title="ऊपर" ${dis}>↑</button>
        <button class="ibtn small" data-mobd="${i}:-1" title="यह cut ¼ beat छोटा, अगला उतना लंबा" ${dis || (i >= pl.segments.length - 1 ? "disabled" : "")}>−</button><button class="ibtn small" data-mobd="${i}:1" title="यह cut ¼ beat लंबा, अगला उतना छोटा" ${dis || (i >= pl.segments.length - 1 ? "disabled" : "")}>+</button></span></span>
        <label class="chk small" title="रखें / हटाएँ"><input type="checkbox" data-mokeep="${i}" ${sg.keep !== false ? "checked" : ""} ${dis}></label></li>`; };
    const keptDur = pl ? pl.segments.filter((x) => x.keep !== false).reduce((a, x) => a + (+x.dur), 0) : 0;
    const themes = E.themes || []; const curTheme = themes.find((t) => t.id === mo.theme);
    if (!E.themes && !E.themesLoading) { E.themesLoading = true; loadThemes(E.ctx).then((r) => { E.themes = r.themes; if (E.tab === "montage") renderPanel(); }); }
    const beatBars = pl && pl.beat_strength?.length ? `<div class="mobeats" title="beat की ताक़त — ऊँची = strong beat (वहाँ effect लगते हैं) · लाल = drop">${pl.beats.slice(0, pl.beat_strength.length).map((b, k) => { const st = pl.beat_strength[k] || 0; const en = (pl.beat_energy || [])[k] || 0; const drop = (pl.drops || []).some((d) => Math.abs(d - b) < 0.02); return `<i style="height:${Math.round(14 + 70 * Math.min(1, st))}%;opacity:${0.35 + 0.65 * en}${drop ? ";background:var(--rose)" : ""}" title="${b.toFixed(2)}s"></i>`; }).join("")}</div>` : "";
    h = `<div class="ph"><h3>Montage</h3><span class="small muted">${E.p.meta?.bpm ? `${E.p.meta.bpm} BPM · ${E.p.meta.segments} cuts` : "beat-synced"}</span></div>
      <div class="seg" style="margin-bottom:.6rem"><button data-momode="auto" class="${auto ? "on" : ""}">🤖 Auto beat-edit</button><button data-momode="classic" class="${auto ? "" : "on"}">Classic</button></div>
      <p class="small muted">${auto ? "कई clips + एक song डालें → हर clip के best हिस्से (चेहरा, movement, साफ़ frame) अपने-आप चुने जाते हैं, song के beat पर 0.5–2s के cut, beat पर effects (flash, zoom punch, shake, RGB, glitch), चेहरे के हिसाब से 9:16/1:1/16:9 में auto-crop, auto color। Plan बनने के बाद हर cut बदल/हटा/वापस ला सकते हैं।" : "हर beat पर cut, clips क्रम से, ऊपर text lines।"}</p>
      <div class="box"><div class="row between"><b>Clips · ${chosen.length}</b>${E.canEdit ? `<label class="btn small primary">⬆ clips/photos upload<input type="file" id="mo-up" accept="video/*,image/*,.mov,.mkv" multiple hidden></label>` : ""}</div>
      <div id="lib-progress"></div><ul class="plist">${chosen.map((x, i) => `<li><span class="small muted">${i + 1}.</span><span class="grow small">${esc(x.name)} <span class="muted">${x.meta?.duration ? fmt(x.meta.duration) : "photo"}${x.meta?.width ? ` · ${x.meta.width}×${x.meta.height}` : ""}</span></span>${auto ? `<button class="ibtn ${(mo.pins || []).includes(x.id) ? "on" : ""}" data-mopin="${x.id}" title="ज़रूरी clip — plan में ज़रूर आए" ${dis}>${(mo.pins || []).includes(x.id) ? "📌" : "📍"}</button>` : ""}<button class="ibtn" data-moup="${i}" title="ऊपर">↑</button><button class="ibtn" data-model="${i}">${ICON.trash}</button></li>`).join("") || `<li class="muted small">ऊपर से एक साथ कई clips upload करें (अलग-अलग ratio चलेगा)।</li>`}</ul>
      ${clips.some((x) => !mo.clips.some((c) => c.id === x.id)) ? `<details><summary class="small">library से जोड़ें</summary><div class="irow" style="flex-wrap:wrap"><button class="btn small" id="mo-addall" ${dis}>+ सब</button>${clips.filter((x) => !mo.clips.some((c) => c.id === x.id)).map((x) => `<button class="btn small quiet" data-moadd="${x.id}" ${dis}>+ ${esc(x.name.slice(0, 18))}</button>`).join("")}</div></details>` : ""}</div>
      <div class="box"><div class="row between"><b>Song / music</b>${E.canEdit ? `<label class="btn small">⬆ song<input type="file" id="mo-mup" accept="audio/*,video/*" hidden></label>` : ""}</div>${field("", `<select id="mo-music" ${dis}><option value="">— चुनें —</option>${musics.map((m) => `<option value="${m.id}" ${mo.music === m.id ? "selected" : ""}>${esc(m.name)}${m.meta?.duration ? ` (${fmt(m.meta.duration)})` : ""}</option>`).join("")}</select>`)}
      <p class="small muted">${auto ? "लंबा song हो तो सबसे जोशीला हिस्सा (drop/chorus) अपने-आप चुना जाता है।" : ""}</p></div>
      ${auto ? `<div class="box"><div class="row between"><b>🎨 Theme</b><button class="btn small" id="mo-theme" ${dis}>${curTheme ? `${curTheme.emoji || ""} ${esc(curTheme.label)} · बदलें` : "theme चुनें"}</button></div>
        <p class="small muted">${curTheme ? esc(curTheme.hint || "") + " — cut की रफ़्तार, effects, रंग और text का style इसी से।" : "theme से cut की रफ़्तार, effects, रंग, text style और music का mood एक साथ तय होता है (Viral, Cinematic, Emotional, Business…)।"}</p>
        ${curTheme ? `<label class="chk small"><input type="checkbox" id="mo-themetext" ${mo.theme_text !== false ? "checked" : ""} ${dis}> text पर theme का style</label>` : ""}</div>` : ""}
      <div class="irow">${field("लंबाई", sel("mo-max", [[15, "15s"], [30, "30s"], [60, "60s"], [90, "90s"], [0, "पूरा song"]], +mo.max_seconds || 0))}${field("format", sel("mo-preset", vert.map((x) => [x.id, x.label]), mo.preset))}</div>
      ${auto ? `<div class="irow"><label class="chk small"><input type="checkbox" id="mo-intro" ${mo.intro ? "checked" : ""} ${dis}> 🎬 intro (पहला cut एक bar रुके, title के साथ)</label><label class="chk small"><input type="checkbox" id="mo-outro" ${mo.outro ? "checked" : ""} ${dis}> 🏁 outro (आख़िर में CTA)</label></div>
        <div class="irow">${field("intro title", `<input id="mo-introtext" value="${esc(mo.intro_text || "")}" placeholder="जैसे: Goa Trip 2026" ${dis}>`)}${field("outro / CTA", `<input id="mo-outrotext" value="${esc(mo.outro_text || "")}" placeholder="जैसे: Follow @theprashantmahto" ${dis}>`)}</div>` : ""}
      ${auto ? `<div class="irow">${field("cut speed", sel("mo-pace", [["auto", "Auto (song के हिसाब से)"], ["fast", "Fast · ½–1 beat"], ["medium", "Medium"], ["slow", "Slow · 2–4 beat"]], mo.pace))}${field("effects", sel("mo-fxl", [["auto", "Auto"], ["strong", "ज़्यादा (strong)"], ["subtle", "हल्के"], ["none", "बिना effect"]], mo.effects_level))}</div>
        <div class="irow">${field("frame / crop", sel("mo-reframe", [["smart", "Smart crop (चेहरा/subject)"], ["fit", "पूरा दिखाओ + blur background"], ["center", "बीच से crop"]], mo.reframe))}${field("रंग का अंदाज़", sel("mo-feel", [["", "जैसा है"], ["light_vivid", "हल्का और चटख (रोशन, रंगीन)"], ["bright_clean", "साफ़ और रोशन"], ["soft_light", "नरम हल्का (pastel)"], ["punchy", "चटख + contrast"], ["theme_lite", "रंग आधा"]], mo.look_feel || ""))}${field("Export quality", sel("mo-quality", [["draft", "Draft — 720p, जल्दी (जाँचने के लिए)"], ["standard", "Standard — platform के हिसाब से"], ["high", "High — ज़्यादा साफ़, धीमा"]], mo.quality || "standard"))}<label class="chk small"><input type="checkbox" id="mo-slow" ${mo.slowmo ? "checked" : ""} ${dis}> धीमे हिस्से में slow-mo</label></div>
        <div class="box" style="margin-top:.4rem"><label class="chk small"><input type="checkbox" id="mo-beatonly" ${mo.beat_only ? "checked" : ""} ${dis}> 🔇 Beat-only (trending sound बाद में लगाएँ)</label>${mo.beat_only ? `<p class="small muted" style="margin-top:.3rem">song सिर्फ़ beat detection के लिए — output में नहीं आएगी। IG/YT app में trending sound लगाएँ।</p><label class="chk small" style="margin-top:.3rem"><input type="checkbox" id="mo-clipaudio" ${mo.keep_clip_audio ? "checked" : ""} ${dis}> clip की आवाज़ रखें</label>${moSilentHelp(mo, dis)}` : ""}</div>`
      : `<div class="irow">${field("हर कितने beat पर", sel("mo-every", [1, 2, 4, 8].map((n) => [n, n + " beat"]), mo.every))}<label class="chk small"><input type="checkbox" id="mo-flash" ${mo.flash ? "checked" : ""} ${dis}> beat flash</label></div>`}
      <div class="irow">${field("color / filter", `<select id="mo-look" ${dis}>${auto ? `<option value="auto" ${mo.look === "auto" ? "selected" : ""}>Auto (song के mood से)</option>` : ""}${looks.map((l) => `<option value="${l.id}" ${mo.look === l.id ? "selected" : ""}>${esc(l.label)}</option>`).join("")}${auto && grades.length ? `<optgroup label="Filters (115)">${grades.map(([k, g]) => `<option value="grade:${k}" ${mo.look === "grade:" + k ? "selected" : ""}>${esc(g.label)}</option>`).join("")}</optgroup>` : ""}</select>`)}
        ${field("logo", `<select id="mo-wm" ${dis}><option value="">नहीं</option>${logos.map((l) => `<option value="${l.id}" ${mo.watermark === l.id ? "selected" : ""}>${esc(l.name)}</option>`).join("")}</select>`)}</div>
      <details ${mo.texts || mo.text_mode !== "bars" ? "open" : ""}><summary class="small">Text lines (एक line = एक message, | से line break)</summary>${field("", `<textarea id="mo-texts" rows="3" ${dis}>${esc(mo.texts)}</textarea>`)}
      ${auto ? field("कब दिखे", sel("mo-textmode", [["bars", "हर bar पर एक line (धीरे)"], ["beats", "हर strong beat पर एक word (तेज़)"], ["names", "clip के नाम से words, beat पर"]], mo.text_mode || "bars")) : ""}
      <div class="irow">${field("font", `<select id="mo-font" ${dis}>${fontOpts(mo.font)}</select>`)}${field("रंग", `<input type="color" id="mo-color" value="${mo.text_color}" ${dis}>`)}${field(`आकार <b id="mo-sizev">${Math.round(mo.text_size * 100)}</b>`, `<input type="range" id="mo-size" min="0.03" max="0.2" step="0.005" value="${mo.text_size}" ${dis}>`)}</div>
      <div class="irow" style="flex-wrap:wrap;gap:.3rem;align-items:center"><span class="small muted">जगह:</span>${[["ऊपर", 0.5, 0.14], ["बीच", 0.5, 0.5], ["नीचे", 0.5, 0.82]].map(([l, x, y]) => `<button class="btn small ${Math.abs((mo.text_pos || [.5, .5])[1] - y) < 0.01 && Math.abs((mo.text_pos || [.5, .5])[0] - x) < 0.01 ? "primary" : ""}" data-motpos="${x},${y}" ${dis}>${l}</button>`).join("")}</div>
      <p class="small muted">✥ video पर पीली dashed box को <b>खींचकर</b> text कहीं भी रखें, कोने का गोला खींचकर <b>छोटा-बड़ा</b> करें (video रुका हो तब दिखती है)। बदलने के बाद video दोबारा बनाना होता है।</p></details>
      ${auto ? `<div class="irow" style="margin-top:.6rem"><button class="btn primary" id="mo-auto" ${dis}>✨ Auto edit करो (plan + video)</button><button class="btn" id="mo-plan" ${dis}>सिर्फ़ plan</button></div>`
      : `<button class="btn primary" id="mo-render" ${dis}>Montage बनाएँ</button>`}
      ${job ? `<div class="box" style="background:var(--blue-bg,#e8f0fe);padding:0.4rem 0.8rem;border-radius:8px;margin:0.4rem 0"><p class="small">⏳ ${esc(E.p.status_note || "बन रहा है…")} — editing जारी रखें</p><div class="progress" style="margin-top:.3rem"><i style="width:${job.progress || 0}%"></i></div></div>` : ""}
      ${auto && pl ? `<div class="box" style="margin-top:.8rem"><div class="row between"><b>Plan · ${pl.segments.filter((x) => x.keep !== false).length}/${pl.segments.length} cuts · ${keptDur.toFixed(1)}s · ${pl.bpm} BPM</b>${E.moDirty ? `<span class="small" style="color:var(--accent)">बदलाव बाकी</span>` : ""}</div>
        <p class="small muted">⭐ = सबसे अच्छे हिस्से · 🙂 = चेहरा मिला · 🎢 = drop से पहले slow-mo ramp · ☐ हटाने से cut निकल जाता है (beat sync बना रहता है) · ↻ = उसी clip का दूसरा हिस्सा · − / + = cut की सीमा ¼ beat खिसकाएँ</p>
        ${beatBars}${(pl.warnings || []).map((w) => `<p class="small" style="color:var(--amber)">⚠ ${esc(w)}</p>`).join("")}
        <div class="row" style="gap:.4rem;margin:.3rem 0"><button class="btn small quiet" id="mo-retheme" ${dis}>🎨 theme बदलो → दोबारा plan</button>${pl.theme ? `<span class="small muted">theme: ${esc((themes.find((t) => t.id === pl.theme) || {}).label || pl.theme)}</span>` : ""}</div>
        <ul class="plist moplan">${pl.segments.map(segRow).join("")}</ul>
        ${(pl.alts || []).length ? `<h4>छूटे हुए अच्छे हिस्से — वापस डालें</h4><div class="moalts">${pl.alts.slice(0, 24).map((a, i) => { const it = libItem(a.clip); return `<button class="moalt" data-moins="${i}" title="चुने हुए cut के बाद डालें" ${dis}>${it?.url ? `<img src="${frm(it, a.src_in)}" alt="" loading="lazy">` : ""}<span class="small">${esc((it?.name || "").slice(0, 10))} ${fmt(a.src_in)}${a.face ? " 🙂" : ""}</span></button>`; }).join("")}</div>` : ""}
        <button class="btn primary" id="mo-rerender" style="margin-top:.6rem" ${dis}>🎬 इस plan से video बनाओ</button></div>` : ""}`;
  } else if (t === "refs") {
    const refs = E.refs || []; const RK = { audio: "🎵 audio", video: "🎬 video", effect: "✨ effect", caption: "💬 caption", hook: "🪝 hook", other: "📌" };
    h = `<div class="ph"><h3>References</h3><span class="small muted">trend audio / video / effect</span></div>
      <p class="small muted">जो trend audio, video या effect आपको बनाना है — उसका link और note यहाँ रखें। project वाले यहीं दिखते हैं, बाकी Plan page के swipe-file में।</p>
      ${E.canEdit ? `<div class="box"><div class="irow">${field("kind", `<select id="ref-kind">${Object.entries(RK).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select>`)}${field("link", `<input id="ref-url" placeholder="https://… (Instagram/YouTube/TikTok)">`)}</div>
        ${field("note", `<textarea id="ref-note" rows="2" placeholder="क्या चाहिए: 'इस audio पर 0:08 वाला beat drop', 'यह zoom effect'…"></textarea>`)}
        <div class="irow"><label class="chk small"><input type="checkbox" id="ref-global"> सब projects के लिए (swipe file)</label><span class="grow"></span><button class="btn small primary" id="ref-add">+ जोड़ें</button></div></div>` : ""}
      ${refAnalyzerHtml()}
      <ul class="plist refs">${refs.map((r) => `<li><span class="small">${RK[r.kind] || "📌"}</span><div class="grow" style="display:flex;flex-direction:column;min-width:0">${r.url ? `<a class="small" href="${esc(r.url)}" target="_blank" rel="noopener" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(r.url.replace(/^https?:\/\//, ""))}</a>` : ""}${r.note ? `<span class="small">${esc(r.note)}</span>` : ""}${!r.project_id ? `<span class="small muted">swipe file</span>` : ""}</div>${E.canEdit ? `<button class="ibtn" data-refdel="${r.id}">${ICON.trash}</button>` : ""}</li>`).join("") || `<li class="muted small">अभी कुछ नहीं</li>`}</ul>`;
  } else if (t === "shorts") {
    const planning = E.p.jobs?.some((j) => j.kind === "shorts_plan" && ["queued", "running"].includes(j.status));
    const vert = (S.presets?.platforms || []).filter((pl) => pl.height > pl.width);
    h = `<div class="ph"><h3>Shorts factory</h3><span class="small muted">${E.shorts.length} सुझाव</span></div>
      <p class="small muted">लंबी recording से 20–60s के हिस्से जो अकेले खड़े रहें — हर एक को title + hook मिलता है। चेहरा landscape से 9:16 में अपने-आप track होता है।</p>
      <div class="irow"><label class="small muted">कितने <input type="number" id="sh-count" min="1" max="12" value="5" style="width:60px"></label><button class="btn small" id="sh-plan" ${dis || (planning ? "disabled" : "")}>${planning ? "ढूँढ रहा है…" : "AI से सुझाव लें"}</button><button class="btn small quiet" id="sh-add" ${dis}>+ I–O से जोड़ें</button></div>
      <ul class="plist">${E.shorts.map((sc) => `<li class="${sc.selected === false ? "off" : ""} ${E.sel?.type === "short" && E.sel.id === sc.id ? "sel" : ""}" data-short="${sc.id}">
        <input type="checkbox" ${sc.selected !== false ? "checked" : ""} ${dis}><div class="grow" style="display:flex;flex-direction:column"><b class="small" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(sc.title || sc.id)}</b><span class="small muted">${fmt(sc.start)} → ${fmt(sc.end)} · ${(sc.end - sc.start).toFixed(0)}s${sc.hook ? ` · hook: ${esc(sc.hook)}` : ""}</span></div></li>`).join("") || `<li class="muted small">अभी कोई सुझाव नहीं — “AI से सुझाव लें” दबाएँ (बिना API key भी चलता है)।</li>`}</ul>
      ${E.shorts.length ? `<div class="box"><div class="irow">${field("format", `<select id="sh-preset" ${dis}>${vert.map((pl) => `<option value="${pl.id}" ${(E.rs.shorts_preset || "yt-short") === pl.id ? "selected" : ""}>${esc(pl.label)}</option>`).join("")}</select>`)}
        <label class="chk small"><input type="checkbox" id="sh-face" ${E.rs.face_track !== "off" ? "checked" : ""} ${dis}> चेहरा track करें</label></div>
        <button class="btn primary" id="sh-render" ${dis}>${E.shorts.filter((x) => x.selected !== false).length} Shorts render करें</button></div>` : ""}`;
  } else if (t === "effects") {
    const cat = S.presets?.catalog || { categories: {}, effects: [] }; const q = (E.fxq || "").toLowerCase(); const fc = E.fxcat || "";
    const looks = S.presets?.looks || [];
    const thumb = (E.p.assets.find((a) => a.kind === "thumb") || {}).url;
    const list = cat.effects.filter((e) => (fc ? e.cat === fc : q || e.cat !== "trending") && (!q || e.label.toLowerCase().includes(q) || (e.tags || []).some((tg) => tg.includes(q)) || e.id.includes(q)));
    const stack = fx.stack || [];
    h = `<div class="ph"><h3>Effects</h3><span class="row" style="gap:.4rem"><button class="btn small quiet" id="fx-theme" ${dis}>🎨 Theme</button><span class="small muted">${stack.length} लगे</span></span></div>
      ${!q && (!fc || fc === "trending") ? PRO.trendingHtml(dis) : ""}
      <div class="box"><label class="chk"><input type="checkbox" id="fx-zoom" ${fx.zoom.enabled ? "checked" : ""} ${dis}> <b>Auto zoom / punch-in</b></label>
        <div class="irow">${field("pattern", `<select id="fx-zoom-mode" ${dis}>${(S.presets?.zoom_modes || []).map((z) => `<option value="${z.id}" ${(fx.zoom.mode || "punch") === z.id ? "selected" : ""}>${esc(z.label)}</option>`).join("")}</select>`)}${field("कितना", `<input type="range" id="fx-zoom-str" min="0.3" max="2" step="0.1" value="${fx.zoom.strength}" ${dis}>`)}</div></div>
      <div class="box"><b>Transitions</b><p class="small muted">अब अलग <b>Transitions</b> tab में हैं (बाएँ menu)।</p></div>
      ${stack.length ? `<h4>लगे हुए effects (ऊपर से नीचे)</h4><ul class="plist fxstack">${stack.map((it, i) => { const d = fxDef(it.id); if (!d) return ""; const pr = fxParams(d, it.params);
        return `<li class="${it.enabled === false ? "off" : ""}" data-fxi="${i}"><div class="grow"><div class="row between"><label class="chk small"><input type="checkbox" data-fxon="${i}" ${it.enabled === false ? "" : "checked"} ${dis}> <b>${esc(d.label)}</b> <span class="tag">${d.preview === "css" ? "preview ≈" : "सिर्फ़ render में"}</span></label><span class="row" style="gap:0"><button class="ibtn" data-fxup="${i}" title="ऊपर">↑</button><button class="ibtn" data-fxdown="${i}" title="नीचे">↓</button><button class="ibtn" data-fxdel="${i}">${ICON.trash}</button></span></div>
        ${(d.params || []).map((p) => p.type === "color" ? `<label class="small muted">${esc(p.label)} <input type="color" data-fxp="${i}:${p.name}" value="${pr[p.name]}" ${dis}></label>` : `<label class="small muted fxp"><span>${esc(p.label)}</span><input type="range" data-fxp="${i}:${p.name}" min="${p.min}" max="${p.max}" step="${p.step || 1}" value="${pr[p.name]}" ${dis}><b>${pr[p.name]}</b></label>`).join("")}</div></li>`; }).join("")}</ul>` : ""}
      ${fx.fxclips.length ? `<h4>Timeline पर effects · ${fx.fxclips.filter((c) => c.kind !== "filter").length}</h4><ul class="plist">${fx.fxclips.filter((c) => c.kind !== "filter").map((c) => `<li class="${E.sel?.type === "fxclip" && E.sel.id === c._id ? "sel" : ""}" data-fxclip="${c._id}"><span class="grow small">✨ ${esc(fxClipLabel(c))}</span><span class="small muted">${fmt(c.start)}–${fmt(c.end)}</span></li>`).join("")}</ul>` : ""}
      <h4>Catalog</h4>${fxModeSeg()}<div class="irow"><input id="fx-q" placeholder="खोजें… glitch, blur, film" value="${esc(E.fxq || "")}" style="flex:1"></div>
      <div class="seg wrap" style="flex-wrap:wrap;margin:.4rem 0"><button data-fxcat="" class="${!fc ? "on" : ""}">सब</button>${Object.entries(cat.categories).map(([k, v]) => `<button data-fxcat="${k}" class="${fc === k ? "on" : ""}">${esc(v)}</button>`).join("")}</div>
      <div class="fxgrid">${list.map((e) => `<button class="fxcard" data-fxadd="${e.id}" draggable="${E.canEdit}" title="${esc((e.tags || []).join(", "))} · क्लिक = ${E.fxMode === "global" ? "पूरे वीडियो पर" : "playhead पर 3s"} · timeline पर खींच भी सकते हैं" ${dis}>${thumb ? `<img src="${thumb}" alt="" style="filter:${e.preview === "css" && e.css ? stackCss([{ id: e.id }]) : ""}">` : `<i></i>`}<span>${esc(e.label)}</span><small>${e.preview === "css" ? "" : "render only"}</small></button>`).join("") || `<p class="small muted">कुछ नहीं मिला</p>`}</div>
      <h4>Quick looks</h4><div class="looks">${looks.map((l) => `<button class="look ${fx.look === l.id ? "on" : ""}" data-look="${l.id}" ${dis}>${thumb ? `<img src="${thumb}" style="filter:${LOOK_CSS[l.id] || ""}" alt="">` : `<i style="filter:${LOOK_CSS[l.id] || ""}"></i>`}<small>${esc(l.label)}</small></button>`).join("")}</div>
      <div class="box"><b>Extras</b><div class="irow" style="flex-wrap:wrap">${(S.presets?.extras || []).map((x) => `<label class="chk small"><input type="checkbox" data-extra="${x.id}" ${(fx.extras || []).includes(x.id) ? "checked" : ""} ${dis}> ${esc(x.label)}</label>`).join("")}</div></div>`;
  } else if (t === "body") {
    const b = fx.body; const alpha = E.p.assets.find((a) => a.kind === "alpha"); const mj = E.p.jobs?.find((j) => j.kind === "matte" && ["queued", "running"].includes(j.status));
    const lib = E.lib || [];
    h = `<div class="ph"><h3>Body effects</h3><span class="small muted">person cutout</span></div>
      <div class="box"><div id="bd-status">${bodyStatus()}</div>
        <div class="row"><label class="chk small"><input type="checkbox" id="bd-on" ${b.enabled ? "checked" : ""} ${dis}> <b>Body effects चालू</b></label></div>
        <p class="small muted">cutout बनने के बाद preview में <b>चलते वीडियो पर live</b> दिखता है (WebGL)। बिल्कुल final जैसा एक frame: "🎞 Preview frame"।</p></div>
      <h4>किनारा (edge)</h4><div class="irow">${field(`अंदर करें <b>${b.edge_shrink || 0}</b>`, `<input type="range" data-bd="edge_shrink" min="0" max="6" step="0.5" value="${b.edge_shrink || 0}" ${dis} title="पुराने background की पतली लकीर (halo) हटाएँ">`)}${field(`नरम <b>${b.edge_feather || 0}</b>`, `<input type="range" data-bd="edge_feather" min="0" max="6" step="0.5" value="${b.edge_feather || 0}" ${dis} title="किनारे को हल्का धुँधला करें">`)}</div>
      <h4>Background</h4><div class="irow">${field("", `<select id="bd-bg" ${dis}>${(S.presets?.body_bg || []).map((o) => `<option value="${o.id}" ${b.bg === o.id ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select>`)}
        ${b.bg === "blur" ? field("blur", `<input type="range" id="bd-blur" min="4" max="40" step="1" value="${b.bg_blur}" ${dis}>`) : ""}
        ${b.bg === "bw" ? field(`रंग कितना हटे <b>${Math.round((b.pop_amt == null ? 1 : b.pop_amt) * 100)}%</b>`, `<input type="range" data-bd="pop_amt" min="0" max="1" step="0.05" value="${b.pop_amt == null ? 1 : b.pop_amt}" ${dis} title="100% = background पूरा काला-सफ़ेद, इंसान रंगीन">`) + field("tone", `<select data-bd="pop_tone" ${dis}><option value="gray" ${(b.pop_tone || "gray") === "gray" ? "selected" : ""}>काला-सफ़ेद</option><option value="sepia" ${b.pop_tone === "sepia" ? "selected" : ""}>Sepia (पुराना)</option><option value="cool" ${b.pop_tone === "cool" ? "selected" : ""}>ठंडा नीला</option></select>`) : ""}
        ${["flat", "gradient"].includes(b.bg) ? field("रंग", `<input type="color" id="bd-c1" value="${b.bg_color}" ${dis}>`) : ""}${b.bg === "gradient" ? field("रंग 2", `<input type="color" id="bd-c2" value="${b.bg_color2}" ${dis}>`) : ""}
        ${b.bg === "image" ? field("image (library)", `<select id="bd-img" ${dis}><option value="">—</option>${lib.filter((x) => x.kind === "image").map((x) => `<option value="${x.id}" ${b.bg_image === x.id ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select>`) : ""}
        ${b.bg === "video" ? field("video (library)", `<select id="bd-vid" ${dis}><option value="">—</option>${lib.filter((x) => x.kind === "broll").map((x) => `<option value="${x.id}" ${b.bg_video === x.id ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select>`) : ""}</div>
      ${["image", "video"].includes(b.bg) ? `<div class="irow"><label class="btn small">⬆ अपनी ${b.bg === "image" ? "image" : "video"} upload करें<input type="file" id="bd-up" accept="${b.bg === "image" ? "image/*" : "video/*"}" hidden ${dis}></label><div id="lib-progress" class="grow"></div></div>
        <div class="bdthumbs">${lib.filter((x) => (b.bg === "image" ? ["image"] : ["broll"]).includes(x.kind)).slice(0, 18).map((x) => `<button class="bdth ${(b.bg === "image" ? b.bg_image : b.bg_video) === x.id ? "on" : ""}" data-bdbg="${x.id}" title="${esc(x.name)}" ${dis}>${x.kind === "image" ? `<img src="${x.url}" loading="lazy">` : `<video src="${x.url}#t=0.5" muted preload="metadata"></video>`}</button>`).join("")}</div>` : ""}
      ${b.bg !== "none" ? `<details class="bdadv" ${E.bdBgOpen ? "open" : ""} id="bd-bgadv"><summary class="small">Background settings (zoom, blur, dark, tint${b.bg === "video" ? ", speed" : ""})</summary>
        <div class="irow">${["image", "video"].includes(b.bg) ? field("fit", `<select data-bd="bg_fit" ${dis}><option value="cover" ${b.bg_fit !== "contain" ? "selected" : ""}>पूरा भरें (crop)</option><option value="contain" ${b.bg_fit === "contain" ? "selected" : ""}>पूरा दिखाएँ (blur fill)</option></select>`) : ""}${b.bg === "video" ? field(`speed <b>${b.bg_speed || 1}×</b>`, `<input type="range" data-bd="bg_speed" min="0.25" max="3" step="0.25" value="${b.bg_speed || 1}" ${dis}>`) : ""}</div>
        <div class="irow">${field(`धीमा zoom-in <b>${b.bg_zoom || 0}</b>`, `<input type="range" data-bd="bg_zoom" min="0" max="0.5" step="0.05" value="${b.bg_zoom || 0}" ${dis}>`)}${b.bg !== "blur" ? field(`blur <b>${b.bg_blur2 || 0}</b>`, `<input type="range" data-bd="bg_blur2" min="0" max="30" step="1" value="${b.bg_blur2 || 0}" ${dis}>`) : ""}</div>
        <div class="irow">${field(`अंधेरा <b>${b.bg_dim || 0}</b>`, `<input type="range" data-bd="bg_dim" min="0" max="0.9" step="0.05" value="${b.bg_dim || 0}" ${dis}>`)}${field("tint रंग", `<input type="color" data-bd="bg_tint" value="${b.bg_tint || "#f2b33d"}" ${dis}>`)}${field(`tint <b>${b.bg_tint_amt || 0}</b>`, `<input type="range" data-bd="bg_tint_amt" min="0" max="0.8" step="0.05" value="${b.bg_tint_amt || 0}" ${dis}>`)}</div></details>` : ""}
      <h4>Person (cutout)</h4>
      <div class="irow">${field(`size <b>${b.subj_scale || 1}</b>`, `<input type="range" data-bd="subj_scale" min="0.4" max="1.6" step="0.05" value="${b.subj_scale || 1}" ${dis}>`)}${field(`← → <b>${b.subj_x || 0}</b>`, `<input type="range" data-bd="subj_x" min="-0.5" max="0.5" step="0.02" value="${b.subj_x || 0}" ${dis}>`)}${field(`↑ ↓ <b>${b.subj_y || 0}</b>`, `<input type="range" data-bd="subj_y" min="-0.5" max="0.5" step="0.02" value="${b.subj_y || 0}" ${dis}>`)}</div>
      <div class="irow"><label class="chk small"><input type="checkbox" data-bd="flip" ${b.flip ? "checked" : ""} ${dis}> mirror (उल्टा)</label><label class="chk small"><input type="checkbox" data-bd="shadow" ${b.shadow ? "checked" : ""} ${dis}> drop shadow</label></div><div class="irow">${b.shadow ? field("shadow गहराई", `<input type="range" data-bd="shadow_opacity" min="0.1" max="1" step="0.05" value="${b.shadow_opacity ?? 0.55}" ${dis}>`) + field("फैलाव", `<input type="range" data-bd="shadow_blur" min="2" max="60" step="2" value="${b.shadow_blur ?? 18}" ${dis}>`) : ""}</div>
      ${b.bg && ["blur", "dim", "none"].includes(b.bg) && ((b.subj_scale && b.subj_scale != 1) || b.subj_x || b.subj_y || b.flip) ? `<p class="small muted">⚠ person को हिलाने/छोटा करने पर पीछे वाला original भी दिखेगा — Background को image/video/colour पर रखें।</p>` : ""}
      <h4>Outline & glow</h4><div class="irow"><label class="chk small"><input type="checkbox" id="bd-stroke" ${b.stroke ? "checked" : ""} ${dis}> Stroke</label>${field("रंग", `<input type="color" id="bd-sc" value="${b.stroke_color}" ${dis}>`)}${field("मोटाई", `<input type="range" id="bd-sw" min="2" max="30" step="1" value="${b.stroke_width}" ${dis}>`)}</div>
      <div class="irow"><label class="chk small"><input type="checkbox" id="bd-glow" ${b.glow ? "checked" : ""} ${dis}> Glow / Neon</label>${field("रंग", `<input type="color" id="bd-gc" value="${b.glow_color}" ${dis}>`)}${field("फैलाव", `<input type="range" id="bd-gs" min="6" max="60" step="2" value="${b.glow_size}" ${dis}>`)}</div>
      <h4>Motion</h4><div class="irow">${field("entrance / blink", `<select id="bd-anim" ${dis}>${(S.presets?.body_anims || []).map((o) => `<option value="${o.id}" ${b.anim === o.id ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select>`)}${field("सेकंड", `<input type="range" id="bd-as" min="0.3" max="2" step="0.1" value="${b.anim_seconds}" ${dis}>`)}</div>
      <div class="irow"><label class="chk small"><input type="checkbox" id="bd-after" ${b.afterimage ? "checked" : ""} ${dis}> Afterimage (ghost trail)</label>${field("clones", `<select id="bd-clones" ${dis}>${[0, 1, 2, 3, 4].map((n) => `<option value="${n}" ${b.clones == n ? "selected" : ""}>${n}</option>`).join("")}</select>`)}</div>
      <p class="small muted">Text को person के पीछे रखने के लिए: Text item चुनें → "person के पीछे"।</p>
      <h4>Quick presets</h4><div class="irow" style="flex-wrap:wrap">${[["pop_white", "White stroke pop"], ["neon", "Neon glow"], ["sky", "आसमान से गिरे"], ["blink", "Blink cutout"], ["ghost", "Ghost trail"], ["flat", "Flat colour + outline"]].map(([k, l]) => `<button class="btn small quiet" data-bdp="${k}" ${dis}>${l}</button>`).join("")}</div>`;
  } else if (t === "color") {
    const cat = S.presets?.catalog || { grade_params: [], grade_presets: {} }; const g = fx.grade || {}; const def = GRADE_DEF();
    const thumb = (E.p.assets.find((a) => a.kind === "thumb") || {}).url;
    h = `<div class="ph"><h3>Color</h3><span class="row" style="gap:.3rem"><button class="btn small quiet" id="gr-ab" title="दबाए रखें = original">A/B</button><button class="btn small quiet" id="gr-copy">copy</button><button class="btn small quiet" id="gr-paste">paste</button><button class="btn small quiet" id="gr-reset">reset</button></span></div>
      <h4>Filters · ${Object.keys(cat.grade_presets).length}</h4>
      <div class="chips">${[["", "सब"], ...Object.entries(cat.grade_cats || {})].map(([k, l]) => `<button class="${(E.gCat || "") === k ? "on" : ""}" data-gcat="${k}">${esc(l)}</button>`).join("")}</div>
      <div class="irow">${field(`intensity <b id="gs-v">${Math.round((fx.grade_strength ?? 1) * 100)}%</b>`, `<input type="range" id="g-strength" min="0" max="1.5" step="0.05" value="${fx.grade_strength ?? 1}" ${dis}>`)}</div>
      ${fxModeSeg()}
      ${fx.fxclips.some((c) => c.kind === "filter") ? `<ul class="plist">${fx.fxclips.filter((c) => c.kind === "filter").map((c) => `<li class="${E.sel?.type === "fxclip" && E.sel.id === c._id ? "sel" : ""}" data-fxclip="${c._id}"><span class="grow small">🎨 ${esc(fxClipLabel(c))}</span><span class="small muted">${fmt(c.start)}–${fmt(c.end)}</span></li>`).join("")}</ul>` : ""}
      <p class="small muted">thumbnail पर mouse रखें = video पर झलक · क्लिक = ${E.fxMode === "global" ? "पूरे वीडियो पर लगाएँ" : "playhead पर 3s का filter clip (timeline पर खींच भी सकते हैं)"} · नीचे sliders = पूरे वीडियो का grade</p>
      <div class="looks">${Object.entries(cat.grade_presets).filter(([k, p]) => !E.gCat || p.cat === E.gCat).map(([k, p]) => `<button class="look ${fx.grade_preset === k ? "on" : ""}" data-gpre="${k}" draggable="${E.canEdit}" ${dis}>${thumb ? `<img src="${thumb}" style="filter:${gradeCss(p)}" alt="" loading="lazy">` : `<i></i>`}<small>${esc(p.label)}</small></button>`).join("")}</div>
      <h4>Adjust</h4>${cat.grade_params.map((p) => `<label class="small muted fxp grade"><span>${esc(p.label)}</span><input type="range" data-g="${p.name}" min="${p.min}" max="${p.max}" step="${p.step}" value="${g[p.name] ?? p.default}" ${dis}><b>${(+(g[p.name] ?? p.default)).toFixed(2).replace(/\.?0+$/, "")}</b></label>`).join("")}
      <p class="small muted">preview में अनुमान (CSS); असली grade render में ffmpeg से — exposure, curves, colortemperature, vibrance, hue, vignette, unsharp।</p>
      <h4>LUT</h4><p class="small muted">अपनी .cube LUT Overlay → LUT tab से लगाएँ; grade उसके बाद लगता है। ${fx.look?.startsWith("lut:") ? `<b>अभी: ${esc(libItem(fx.look.slice(4))?.name || "LUT")}</b>` : ""}</p>
      ${fx.look?.startsWith("lut:") ? `<div class="irow">${field(`LUT कितना <b>${Math.round((fx.lut_amount ?? 1) * 100)}%</b>`, `<input type="range" id="lut-amt" min="0" max="1" step="0.05" value="${fx.lut_amount ?? 1}" ${dis} title="100% = पूरी LUT; कम करने पर original रंग के साथ मिलती है">`)}<label class="chk small"><input type="checkbox" id="lut-live" ${E.lutLive ? "checked" : ""}> preview में LUT दिखाएँ (लगभग)</label><button class="btn small quiet" id="lut-off" ${dis}>LUT हटाएँ</button></div>` : ""}
      <div class="box"><b>🎨 Colour wheels · Curves · HSL · Colour match</b><p class="small muted">DaVinci जैसा pro colour — Pro tab में।</p><button class="btn small" data-tabgo="pro">🎛 Pro colour खोलें</button></div>`;
  } else if (t === "pro") {
    h = PRO.proPanel(dis);
  } else if (t === "studio3d") {
    h = s3Html(dis);
  }
  panel.innerHTML = h;
  bindPanel();
}
function bindPanel() {
  const panel = $("#ed-panel", E.root); const { api, toast, load, S } = E.ctx; const fx = E.rs.effects;
  const on = (sel, ev, fn) => { const el = $(sel, panel); if (el) el[ev] = fn; };
  // pro features
  if (E.tab === "pro") PRO.bindProPanel(panel);
  if (E.tab === "audio") PRO.bindMusicFit(panel);
  if (E.tab === "studio3d") s3Bind(panel);
  if (E.tab === "captions" && E.capMode === "text") PRO.bindTextDoc(panel);
  $$("[data-capmode]", panel).forEach((b) => (b.onclick = () => { E.capMode = b.dataset.capmode; renderPanel(); if (E.capMode === "text") $("[data-tdoc]", panel)?.focus(); }));
  $$("[data-tabgo]", panel).forEach((b) => (b.onclick = () => { E.tab = b.dataset.tabgo; $$(".ed-tabs button", E.root).forEach((x) => x.classList.toggle("on", x.dataset.tab === E.tab)); renderPanel(); }));
  // cuts
  $$("[data-cut]", panel).forEach((li) => {
    li.onclick = (e) => { const c = E.cuts.find((x) => x.id === li.dataset.cut); if (e.target.type === "checkbox") { c.enabled = e.target.checked; touch(); renderPanel(); }
      else if (e.target.closest("[data-cmorph]")) { if (!E.canEdit) return; const g = E.rs.effects.pro?.morph_cut || {}; if (morphOn(c)) { if (g.enabled && g.all) c.morph = false; else delete c.morph; } else c.morph = true; touch(); renderPanel(); }
      else { select({ type: "cut", id: c.id }); seek(c.start); renderPanel(); } };
  });
  on("#cuts-all-on", "onclick", () => { E.cuts.forEach((c) => (c.enabled = true)); touch(); renderPanel(); });
  $$("[data-cutkind]", panel).forEach((el) => (el.onchange = () => { if (!E.canEdit) return; const k = el.dataset.cutkind; E.cuts.forEach((c) => { if (c.reason === k) c.enabled = el.checked; }); touch(); renderPanel(); }));
  $$("[data-cutfilter]", panel).forEach((b) => (b.onclick = () => { E.cutFilter = E.cutFilter === b.dataset.cutfilter ? "" : b.dataset.cutfilter; const sc = panel.scrollTop; renderPanel(); panel.scrollTop = sc; }));
  on("#cuts-all-off", "onclick", () => { E.cuts.forEach((c) => (c.enabled = false)); touch(); renderPanel(); });
  on("#recut", "onclick", async () => { await flush(); const ctx = E.ctx; await api("POST", `/projects/${E.pid}/recut`, { options: { max_pause: +$("#max-pause", panel).value } }); toast("कट दोबारा ढूँढे जा रहे हैं"); unmount(); await ctx.load(); ctx.render(); });
  // captions
  $$(".stylecard input", panel).forEach((i) => (i.onchange = () => { E.rs.caption_style = i.value; $$(".stylecard", panel).forEach((c) => c.classList.toggle("on", c.contains(i))); touch(); }));
  on("#burn", "onchange", (e) => { E.rs.burn_captions = e.target.checked; touch(); });
  const capSync = () => { const c = E.rs.captions; c.size_scale = +$("#cap-size", panel).value; c.position = $("#cap-pos", panel).value; c.font = $("#cap-font", panel).value;
    const use = $("#cap-usecolors", panel).checked; c.primary = use ? $("#cap-primary", panel).value : ""; c.highlight = use ? $("#cap-highlight", panel).value : ""; c.outline_color = use ? $("#cap-outline-color", panel).value : "";
    c.italic = $("#cap-italic", panel).checked ? true : ""; c.uppercase = $("#cap-upper", panel).checked ? true : ""; c.bold = $("#cap-bold", panel).checked ? "" : false;
    c.letter_spacing = +$("#cap-spacing", panel).value || ""; c.outline_scale = +$("#cap-outline", panel).value === 1 ? "" : +$("#cap-outline", panel).value; c.shadow_scale = +$("#cap-shadow", panel).value === 1 ? "" : +$("#cap-shadow", panel).value;
    c.max_words = +$("#cap-maxw", panel).value || ""; c.max_lines = +$("#cap-maxl", panel).value || ""; touch(); };
  bindSub2(panel);
  ["#cap-size", "#cap-pos", "#cap-font", "#cap-primary", "#cap-highlight", "#cap-outline-color", "#cap-usecolors", "#cap-italic", "#cap-upper", "#cap-bold", "#cap-spacing", "#cap-outline", "#cap-shadow", "#cap-maxw", "#cap-maxl"].forEach((s) => on(s, "oninput", capSync));
  // caption lines: typing updates preview + timeline right away (the input keeps pointing at the same words)
  $$(".capedit", panel).forEach((inp) => { inp._ws = captionAt(+inp.dataset.capst)?.words;
    const apply = () => { clearTimeout(E.capT); if (!inp._ws) return; const nw = applyCaptionText({ words: inp._ws }, inp.value, true); inp._ws = nw; if (nw.length) { E.sel = { type: "caption", id: nw[0].start }; renderInspector(); } };
    inp.onfocus = () => { const c = inp._ws?.length ? captionAt(inp._ws[0].start) : null; if (c) { seek(c.start + Math.min(0.2, (c.end - c.start) / 3)); E.sel = { type: "caption", id: c.start }; renderInspector(); renderTimeline(); } };
    inp.oninput = () => { clearTimeout(E.capT); E.capT = setTimeout(() => { if (E && inp.isConnected) apply(); }, 350); };
    inp.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); apply(); inp.blur(); renderPanel(); } else if (e.key === "Escape") inp.blur(); };
    inp.onchange = () => { apply(); if (!inp._ws.length) renderPanel(); }; });
  $$(".capchk", panel).forEach((cb) => (cb.onchange = () => { const st = +cb.dataset.capst; cb.checked ? E.capSel.add(st) : E.capSel.delete(st); const sc = panel.scrollTop; renderPanel(); panel.scrollTop = sc; }));
  $$("[data-capdel]", panel).forEach((b) => (b.onclick = () => { const c = captionAt(+b.dataset.capdel); if (!c || !E.canEdit) return; deleteWords(c.words); touch(); const sc = panel.scrollTop; afterTranscriptEdit(false, "caption हटाया"); $("#ed-panel", E.root).scrollTop = sc; }));
  $$("[data-caprel]", panel).forEach((b) => (b.onclick = () => { const c = captionAt(+b.dataset.caprel); if (c) relisten([{ start: c.start, end: c.end }]); }));
  const selLines = () => [...E.capSel].map((st) => captionAt(st)).filter(Boolean);
  on("#cap-sel-rel", "onclick", () => relisten(selLines().map((c) => ({ start: c.start, end: c.end }))));
  on("#cap-sel-del", "onclick", () => { const ws = selLines().flatMap((c) => c.words); if (!ws.length) return; if (!confirm(`${E.capSel.size} lines हटाएँ?`)) return; deleteWords(ws); E.capSel.clear(); touch(); afterTranscriptEdit(false, "lines हटाईं"); });
  on("#cap-io-del", "onclick", () => { if (E.markIn == null || E.markOut == null) return toast("पहले I और O से हिस्सा चुनें"); const ws = E.words.filter((w) => w.start < E.markOut && w.end > E.markIn); if (!ws.length) return toast("इस हिस्से में कोई शब्द नहीं"); deleteWords(ws); touch(); afterTranscriptEdit(false, `${ws.length} शब्द हटाए`); });
  on("#cap-io-rel", "onclick", () => { if (E.markIn == null || E.markOut == null) return toast("पहले I और O से हिस्सा चुनें"); relisten([{ start: E.markIn, end: E.markOut }]); });
  bindAlts(panel);
  on("#hook", "oninput", (e) => { E.rs.hook.text = e.target.value; touch(); });
  on("#fr-go", "onclick", () => { const f = $("#fr-find", panel).value.trim(), r = $("#fr-repl", panel).value.trim(); if (!f || !r || /\s/.test(f)) return toast("एक-एक शब्द लिखें");
    const strip = (w) => w.replace(/[।॥,.!?;:"'“”‘’()\[\]…-]/g, "").toLowerCase(); let n = 0;
    for (const seg of E.tr.segments) { for (const w of seg.words || []) if (strip(w.w) === strip(f)) { w.w = w.w.replace(new RegExp(f.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "i"), r); if (strip(w.w) !== strip(r)) w.w = r; n++; } seg.text = (seg.words || []).map((w) => w.w).join(" "); }
    syncWords(); if (n) { E.transcriptDirty = true; touch(); renderPanel(); renderOverlay(); } toast(n ? `${n} जगह बदला` : "नहीं मिला"); });
  $$(".srt-in", panel).forEach((inp) => (inp.onchange = async () => { const f = inp.files[0]; if (!f) return;
    if (E.p.transcript?.segments?.length && !confirm("अभी का transcript इस फ़ाइल से बदल जाएगा (कट, overlay, music वैसे ही रहेंगे)। आगे बढ़ें?")) { inp.value = ""; return; }
    try { await flush(); const r = await E.ctx.api("POST", `/projects/${E.pid}/transcript/import`, { text: await f.text() }); toast(`SRT से transcript लग गया ✓ ${r.segments} lines, ${r.words} शब्द`, 5000); E.ctx.load().then(() => E && E.ctx.render()); } catch (e) { toast(e.message, 7000); } inp.value = ""; }));
  on("#tr-later", "onclick", async () => { try { await flush(); await E.ctx.api("POST", `/projects/${E.pid}/retranscribe`, { later: true }); toast("transcript पीछे बन रहा है — editing जारी रखें"); E.ctx.load().then(() => E && E.ctx.render()); } catch (e) { toast(e.message || "नहीं हुआ"); } });
  on("#re-asr", "onclick", async () => { if (!confirm("transcript दोबारा बनेगा और कट फिर से ढूँढे जाएँगे (आपकी editing settings रहेंगी)। आगे बढ़ें?")) return; try { await flush(); await E.ctx.api("POST", `/projects/${E.pid}/retranscribe`); E.ctx.load().then(() => E && E.ctx.render()); toast("transcript दोबारा बन रहा है — कुछ मिनट"); } catch (e) { toast(e.message || "नहीं हुआ"); } });
  on("#hook-edit", "onclick", () => { if (!E.rs.hook.text) { E.rs.hook.text = "अपनी heading लिखें"; touch(); } seek(0); select({ type: "hook", id: "h" }); setTimeout(() => { const t = $('#inspector [data-k="text"]', E.root); if (t) { t.focus(); t.select(); } }, 40); });
  // text
  $$("[data-tpl]", panel).forEach((b) => (b.onclick = () => addTemplate(b.dataset.tpl)));
  $$("[data-tcat]", panel).forEach((b) => (b.onclick = () => { E.tCat = b.dataset.tcat; renderPanel(); }));
  $$("[data-tlang]", panel).forEach((b) => (b.onclick = () => { E.tLang = b.dataset.tlang; renderPanel(); }));
  on("#t-blank", "onclick", () => addTemplate(null));
  // ---- visuals from the voice: plan → per-line source → fetch (background job) → B-roll on the timeline
  const vzVertical = () => E.ratio !== "16:9";
  const vzApply = async (i) => { const x = E.vz.items[i]; if (!x || x.status === "busy" || !E.canEdit) return;
    x.status = "busy"; x.msg = ""; renderPanel();
    try {
      const { job } = await api("POST", `/projects/${E.pid}/visuals/fetch`, { source: x.src, query: x.query, prompt: x.image_prompt, video_prompt: x.video_prompt, text: x.text, vertical: vzVertical() });
      let j; for (let k = 0; k < 260; k++) { await new Promise((r) => setTimeout(r, k < 5 ? 700 : 2000)); j = await api("GET", `/visuals/jobs/${job}`); if (j.status !== "running") break; if (j.message && j.message !== x.msg) { x.msg = j.message; if (E.tab === "ai") renderPanel(); } }
      if (!j || j.status === "running") throw new Error("बहुत देर लग रही है — थोड़ी देर बाद Library में देखें");
      if (j.status === "error") throw new Error(j.error || "नहीं हो पाया");
      const it = j.item; E.lib = E.lib || []; if (!E.lib.some((y) => y.id === it.id)) E.lib.unshift(it);
      const st = +outOf(x.start).toFixed(2); const len = Math.max(1.5, Math.min(x.end - x.start, it.kind === "image" ? 4 : (it.meta?.duration || 4.5)));
      fx.broll = fx.broll.filter((b) => b._vz !== x.id);            // "दोबारा" replaces this line's earlier visual
      fx.sfx = (fx.sfx || []).filter((q) => q._vz !== x.id);
      fx.broll.push({ _id: "vz_" + uid(), _vz: x.id, id: it.id, start: st, end: +Math.min(outDur(), st + len).toFixed(2), fit: x.layout === "pip" ? "pip" : "cover", pos: "tr" });
      const wh = E.vzSfx !== false && (E.lib || []).find((y) => y.kind === "sfx" && /^whoosh( soft)?$/i.test(y.name || ""));
      if (wh) fx.sfx.push({ _id: "vzs_" + uid(), _vz: x.id, id: wh.id, at: +Math.max(0, st - 0.12).toFixed(2), volume: 0.45, duck: true });
      x.status = "done"; x.msg = `${it.source === "pixabay" ? "Pixabay" : it.source === "ai" ? "AI" : "Library"}: ${it.name || ""}`.slice(0, 60); touch(); renderTimeline();
    } catch (er) { x.status = "error"; x.msg = er.message; }
    if (E.tab === "ai") renderPanel(); };
  if (E.tab === "ai") { supBind(panel); spkBind(panel); }
  on("#vz-go", "onclick", async (e) => { e.target.disabled = true; e.target.textContent = "सोच रहे हैं…"; E.vzN = +$("#vz-n", panel).value;
    try { await flush(); const r = await api("POST", `/projects/${E.pid}/visuals/plan`, { max_items: E.vzN }); const pv = r.providers || {};
      const def = pv.stock ? "stock_video" : pv.ai_image ? "ai_image" : "library";
      E.vz = { providers: pv, items: (r.items || []).map((x) => ({ ...x, src: def, status: "", msg: "" })) }; } catch (er) { toast(er.message); }
    renderPanel(); });
  on("#vz-sfx", "onchange", (e) => { E.vzSfx = e.target.checked; });
  on("#vz-all", "onclick", async () => { const todo = E.vz.items.map((x, i) => i).filter((i) => E.vz.items[i].status !== "done" && E.vz.items[i].status !== "busy");
    const paid = todo.filter((i) => E.vz.items[i].src === "ai_video").length; const usd = E.vz.providers?.ai_video_usd;
    if (paid && !confirm(`${paid} AI video बनेंगी${usd ? ` — लगभग $${(paid * usd).toFixed(2)}` : ""} (fal.ai का खर्च)। आगे बढ़ें?`)) return;
    for (const i of todo) await vzApply(i); toast("visuals लग गए — timeline देखें (Ctrl+Z से वापस)"); });
  $$("[data-vzrow]", panel).forEach((row) => { const i = +row.dataset.vzrow; const x = E.vz.items[i];
    $$("[data-vz]", row).forEach((el) => (el.onchange = () => { x[el.dataset.vz] = el.value; if (el.dataset.vz === "src") { x.status = ""; x.msg = ""; renderPanel(); } })); });
  $$("[data-vzgo]", panel).forEach((b) => (b.onclick = () => { const x = E.vz.items[+b.dataset.vzgo]; const usd = E.vz.providers?.ai_video_usd;
    if (x.src === "ai_video" && !confirm(`AI video बनेगी${usd ? ` — लगभग $${usd}` : ""} (fal.ai का खर्च), 1–3 मिनट लगेंगे। आगे बढ़ें?`)) return; vzApply(+b.dataset.vzgo); }));
  $$("[data-vzseek]", panel).forEach((b) => (b.onclick = () => seek(E.vz.items[+b.dataset.vzseek].start)));
  $$("[data-vzcopy]", panel).forEach((b) => (b.onclick = () => { navigator.clipboard?.writeText(E.vz.items[+b.dataset.vzcopy].image_prompt).then(() => toast("prompt copy हुआ")).catch(() => {}); }));
  $$("[data-vzdel]", panel).forEach((b) => (b.onclick = () => { E.vz.items.splice(+b.dataset.vzdel, 1); renderPanel(); }));
  on("#ai-go", "onclick", async (e) => { e.target.disabled = true; e.target.textContent = "बन रहे…"; E.aiN = +$("#ai-n", panel).value; try { await flush(); E.ai = await api("GET", `/projects/${E.pid}/prompts?broll=${E.aiN}${$("#ai-plat", panel).value ? "&platform=" + $("#ai-plat", panel).value : ""}`); E.aiPack = await api("GET", `/projects/${E.pid}/aipack`).catch(() => null); } catch (er) { toast(er.message); } renderPanel(); });
  $$("[data-aiall]", panel).forEach((b) => (b.onclick = () => { const w = b.dataset.aiall; navigator.clipboard?.writeText(E.ai.batch[w]); window.open(w === "grok" ? "https://grok.com/imagine" : "https://chatgpt.com/", "_blank", "noopener"); toast("सारे prompts copy हुए — वहाँ एक बार paste करें"); }));
  on("#ai-pin", "onclick", () => { navigator.clipboard?.writeText(E.aiPack.pack.pinned_comment); toast("copy हुआ"); });
  $$("[data-aip]", panel).forEach((el) => (el.oninput = () => { E.ai.items[+el.dataset.aip].prompt = el.value; }));
  $$("[data-aicopy]", panel).forEach((b) => (b.onclick = () => { navigator.clipboard?.writeText(E.ai.items[+b.dataset.aicopy].prompt); toast("prompt copy हुआ"); }));
  $$("[data-aiopen]", panel).forEach((b) => (b.onclick = () => { const [svc, i] = b.dataset.aiopen.split(":"); const x = E.ai.items[+i]; const txt = svc === "chatgpt" && x.chatgpt ? x.chatgpt : x.prompt;
    navigator.clipboard?.writeText(txt); window.open(x.open?.[svc] || "https://grok.com/imagine", "_blank", "noopener"); toast("prompt copy हुआ — वहाँ paste करें"); }));
  $$("[data-aiup]", panel).forEach((el) => (el.onchange = async () => { const f = el.files[0]; if (!f) return; const x = E.ai.items[+el.dataset.aiup]; const isImg = f.type.startsWith("image/");
    const d = await libUpload(isImg ? "image" : "broll", f); if (!d) return; placeAi(x, d, isImg); }));
  on("#hk-load", "onclick", async () => { const box = $("#hk-body", panel); box.textContent = "जाँच हो रही है…"; try { await flush(); E.hk = await api("GET", `/projects/${E.pid}/hooks`); showHooks(); } catch (e) { box.textContent = e.message; } });
  if (E.hk) showHooks();
  on("#font-up", "onchange", async (e) => { for (const f of e.target.files) await libUpload("font", f); });
  on("#fs-open", "onclick", () => openFontStudio());
  on("#t-q", "oninput", (e) => { E.tQ = e.target.value; clearTimeout(E.tqT); E.tqT = setTimeout(() => { renderPanel(); const q = $("#t-q", panel); if (q) { q.focus(); q.setSelectionRange(q.value.length, q.value.length); } }, 250); });
  $$("[data-title-id]", panel).forEach((li) => (li.onclick = () => { const ti = fx.titles.find((x) => x._id === li.dataset.titleId); select({ type: "title", id: ti._id }); seek(srcOf(ti.start)); }));
  // project clips
  on("#clip-file", "onchange", async (e) => { const files = [...e.target.files]; if (!files.length) return; const prog = $("#clip-progress", panel);
    const raw = E.p.assets.find((a) => a.kind === "raw"); const hasClips = E.p.assets.some((a) => a.kind === "clip");
    if (!hasClips && raw && !confirm("पहली recording को clip 1 बनाकर नई clips जोड़ें? (transcript दोबारा बनेगा)")) return;
    try {
      if (!hasClips && raw) await api("POST", `/projects/${E.pid}/clips/adopt`);
      for (let i = 0; i < files.length; i++) { const f = files[i]; await uploadClip(f, (d, tot) => { prog.innerHTML = `<p class="small muted">${esc(f.name)} ${(d / tot * 100).toFixed(0)}%</p><div class="progress"><i style="width:${(d / tot * 100).toFixed(0)}%"></i></div>`; }, i === files.length - 1); }
      toast("clips जुड़े — process शुरू"); const ctx = E.ctx; unmount(); await ctx.load(); ctx.render();
    } catch (err) { toast(err.message); prog.innerHTML = ""; } });
  $$("[data-clipdel]", panel).forEach((b) => (b.onclick = async () => { if (!confirm("clip हटाएँ? बाद में “दोबारा जोड़ें” दबाएँ।")) return; await api("DELETE", `/projects/${E.pid}/clips/${b.dataset.clipdel}`); E.p.assets = E.p.assets.filter((a) => a.id !== b.dataset.clipdel); renderPanel(); }));
  on("#clip-rebuild", "onclick", async () => { try { await api("POST", `/projects/${E.pid}/start`); toast("clips जुड़ रहे हैं"); const ctx = E.ctx; unmount(); await ctx.load(); ctx.render(); } catch (err) { toast(err.message); } });
  // library
  $$("[data-kind]", panel).forEach((b) => (b.onclick = () => { E.libKind = b.dataset.kind; E.libTag = ""; renderPanel(); }));
  $$("[data-ltag]", panel).forEach((b) => (b.onclick = () => { E.libTag = b.dataset.ltag; renderPanel(); }));
  on("#lib-q", "oninput", (e) => { E.libQ = e.target.value; const sc = panel.scrollTop; renderPanel(); panel.scrollTop = sc; const i = $("#lib-q", panel); i.focus(); i.setSelectionRange(i.value.length, i.value.length); });
  on("#lib-file", "onchange", async (e) => { for (const f of e.target.files) await libUpload(E.libKind, f); renderPanel(); });
  // Tenor sticker search
  on("#stk-search", "onclick", async () => { const q = (E.libQ || "").trim(); if (!q) { toast("खोजने के लिए कुछ लिखें"); return; } const btn = $("#stk-search", panel); if (btn) { btn.disabled = true; btn.textContent = "…"; } try { E.stkWeb = await api("GET", `/library/search?source=tenor&q=${encodeURIComponent(q)}`); } catch (e) { toast(e.message); E.stkWeb = []; } renderPanel(); });
  on("#stk-clear", "onclick", () => { E.stkWeb = []; renderPanel(); });
  $$("[data-stki]", panel).forEach((el) => (el.onclick = async () => { const x = (E.stkWeb || [])[+el.dataset.stki]; if (!x) return; el.style.opacity = "0.4"; try { await api("POST", "/library/import", { ...x, kind: "sticker" }); toast("✓ sticker library में जुड़ा"); E.lib = await api("GET", "/library"); renderPanel(); } catch (e) { toast(e.message); el.style.opacity = "1"; } }));
  musicFilterBind(panel);
  $$("[data-fav]", panel).forEach((b) => (b.onclick = async () => { const x = libItem(b.dataset.fav); if (!x) return; const fav = !x.meta?.fav; x.meta = { ...(x.meta || {}), fav };
    b.textContent = fav ? "★" : "☆"; try { await api("PATCH", `/library/${x.id}`, { meta: { fav } }); } catch (e) { toast(e.message); } }));
  $$("[data-prev]", panel).forEach((b) => (b.onclick = () => { const x = libItem(b.dataset.prev); if (E.audio) { E.audio.pause(); if (E.audio.src === x.url) { E.audio = null; return; } } E.audio = new Audio(x.url); E.audio.play(); }));
  $$("[data-add]", panel).forEach((b) => (b.onclick = () => libAdd(libItem(b.dataset.add))));
  $$("[data-addclip]", panel).forEach((b) => (b.onclick = () => addAudioClip(libItem(b.dataset.addclip), E.t, 0)));
  $$("[data-del]", panel).forEach((b) => (b.onclick = async () => { if (!confirm("library से हटाएँ?")) return; await api("DELETE", `/library/${b.dataset.del}`); E.lib = E.lib.filter((x) => x.id !== b.dataset.del); renderPanel(); }));
  on("#mus-vol", "oninput", (e) => { fx.music.volume = +e.target.value; $("#mus-vol-v", panel) && ($("#mus-vol-v", panel).textContent = Math.round(fx.music.volume * 100) + "%"); touch(); });
  on("#mus-damt", "oninput", (e) => { fx.music.duck_amount = +e.target.value; touch(); });
  on("#mus-fade", "oninput", (e) => { fx.music.fade = +e.target.value; touch(); });
  on("#vc-preset", "onchange", (e) => { fx.voice = { preset: e.target.value }; touch(); renderPanel(); toast("आवाज़ preset बदला — Preview frame/Render में सुनें"); });
  on("#ap-go", "onclick", (e) => audioPreview(e.target));
  on("#ap-ab", "onclick", audioAB);
  on("#vc-adv", "ontoggle", (e) => { E.audioOpen = e.target.open; });
  on("#vc-fx", "ontoggle", (e) => { E.audioFxOpen = e.target.open; });
  on("#vc-reset", "onclick", () => { fx.voice = { preset: fx.voice?.preset || "studio" }; touch(); renderPanel(); });
  $$("[data-vc]", panel).forEach((el) => (el.oninput = el.onchange = () => { fx.voice = fx.voice || { preset: "studio" }; const k = el.dataset.vc; fx.voice[k] = el.tagName === "SELECT" ? el.value : +el.value;
    const out = $(`[data-vcv="${k}"]`, panel); if (out) out.textContent = el.value; if (k === "volume") applyPreviewVolume(); touch(); }));
  on("#mus-duck", "onchange", (e) => { fx.music.duck = e.target.checked; touch(); });
  on("#mus-clear", "onclick", () => { fx.music.id = ""; touch(); renderPanel(); });
  aimBind(panel); stemsBind(panel);
  if (E.tab === "audio") dubBox(null, panel);
  if (E.tab === "audio" || E.tab === "media") quickRecBind(panel);
  on("#wm-op", "oninput", (e) => { fx.watermark.opacity = +e.target.value; touch(); });
  on("#wm-size", "oninput", (e) => { fx.watermark.size = +e.target.value; touch(); });
  on("#wm-pos", "onchange", (e) => { const v = e.target.value; fx.watermark.pos = v; if (v === "free" && fx.watermark.x == null) { fx.watermark.x = 0.5; fx.watermark.y = 0.5; fx.watermark.rotate = 0; } touch(); renderPanel(); });
  on("#wm-clear", "onclick", () => { fx.watermark.id = ""; touch(); renderPanel(); });
  on("#frm-op", "oninput", (e) => { fx.frame = fx.frame || {}; fx.frame.opacity = +e.target.value; touch(); });
  on("#frm-clear", "onclick", () => { fx.frame.id = ""; touch(); renderPanel(); });
  // montage
  if (E.montage && E.mo) {
    const mo = E.mo; const lib = E.lib || [];
    const sync = () => { const g = (id) => $(id, panel); mo.music = g("#mo-music")?.value ?? mo.music; mo.texts = g("#mo-texts")?.value ?? mo.texts; mo.font = g("#mo-font")?.value || mo.font; mo.text_color = g("#mo-color")?.value || mo.text_color;
      mo.text_size = +(g("#mo-size")?.value || mo.text_size); mo.every = +(g("#mo-every")?.value || mo.every); mo.max_seconds = +(g("#mo-max")?.value || mo.max_seconds); mo.preset = g("#mo-preset")?.value || mo.preset;
      mo.look = g("#mo-look")?.value || mo.look; if (g("#mo-flash")) mo.flash = g("#mo-flash").checked; mo.watermark = g("#mo-wm")?.value ?? mo.watermark;
      mo.pace = g("#mo-pace")?.value || mo.pace; mo.effects_level = g("#mo-fxl")?.value || mo.effects_level; mo.reframe = g("#mo-reframe")?.value || mo.reframe; mo.quality = g("#mo-quality")?.value || mo.quality || "standard"; if (g("#mo-feel")) mo.look_feel = g("#mo-feel").value; if (g("#mo-slow")) mo.slowmo = g("#mo-slow").checked;
      if (g("#mo-intro")) mo.intro = g("#mo-intro").checked; if (g("#mo-outro")) mo.outro = g("#mo-outro").checked; if (g("#mo-themetext")) mo.theme_text = g("#mo-themetext").checked;
      mo.intro_text = g("#mo-introtext")?.value ?? mo.intro_text; mo.outro_text = g("#mo-outrotext")?.value ?? mo.outro_text; mo.text_mode = g("#mo-textmode")?.value || mo.text_mode;
      if (g("#mo-beatonly")) mo.beat_only = g("#mo-beatonly").checked; if (g("#mo-clipaudio")) mo.keep_clip_audio = g("#mo-clipaudio").checked;
      if (g("#mo-songlink")) mo.song_link = g("#mo-songlink").value.trim(); };
    on("#mo-songlink", "onchange", () => { sync(); E.moDirty = true; renderPanel(); });
    on("#mo-songcopy", "onclick", async () => { const t = moSongNote(mo); try { await navigator.clipboard.writeText(t); toast("copy हो गया"); } catch { toast(t); } });
    ["#mo-music", "#mo-texts", "#mo-font", "#mo-color", "#mo-size", "#mo-every", "#mo-max", "#mo-preset", "#mo-look", "#mo-flash", "#mo-wm", "#mo-pace", "#mo-fxl", "#mo-reframe", "#mo-quality", "#mo-feel", "#mo-slow", "#mo-intro", "#mo-outro", "#mo-themetext", "#mo-introtext", "#mo-outrotext", "#mo-textmode", "#mo-clipaudio"].forEach((sl) => on(sl, "onchange", sync));
    const userSet = (k) => { mo.text_user = [...new Set([...(mo.text_user || []), k])]; };
    $("#mo-size", panel)?.addEventListener("input", (e) => { mo.text_size = +e.target.value; userSet("size"); const l = $("#mo-sizev", panel); if (l) l.textContent = Math.round(mo.text_size * 100); moTextOverlay(); });
    $("#mo-size", panel)?.addEventListener("change", () => moTextChanged());
    $("#mo-color", panel)?.addEventListener("input", (e) => { mo.text_color = e.target.value; userSet("color"); moTextOverlay(); });
    ["#mo-texts", "#mo-introtext", "#mo-outrotext"].forEach((q) => $(q, panel)?.addEventListener("input", () => { sync(); moTextOverlay(); }));
    ["#mo-font", "#mo-intro", "#mo-outro"].forEach((q) => $(q, panel)?.addEventListener("change", () => { sync(); moTextOverlay(); }));
    $$("[data-motpos]", panel).forEach((b2) => (b2.onclick = () => { sync(); mo.text_pos = b2.dataset.motpos.split(",").map(Number); moTextChanged(); renderPanel(); }));
    on("#mo-beatonly", "onchange", () => { sync(); renderPanel(); });
    on("#mo-theme", "onclick", () => { sync(); showThemes(true); });
    on("#mo-retheme", "onclick", () => { sync(); showThemes(true); });
    $$("[data-mopin]", panel).forEach((b) => (b.onclick = () => { sync(); const id = b.dataset.mopin; mo.pins = mo.pins || []; const k = mo.pins.indexOf(id); if (k >= 0) mo.pins.splice(k, 1); else mo.pins.push(id); renderPanel(); }));
    $$("[data-momode]", panel).forEach((b) => (b.onclick = () => { sync(); mo.mode = b.dataset.momode; if (mo.mode === "auto" && !mo.look) mo.look = "auto"; if (mo.mode !== "auto" && (mo.look === "auto" || String(mo.look).startsWith("grade:"))) mo.look = "none"; renderPanel(); }));
    $$("[data-moadd]", panel).forEach((b) => (b.onclick = () => { sync(); const x = lib.find((y) => y.id === b.dataset.moadd); mo.clips.push({ id: x.id, duration: x.meta?.duration }); renderPanel(); }));
    on("#mo-addall", "onclick", () => { sync(); lib.filter((x) => (x.kind === "broll" || x.kind === "image") && !mo.clips.some((c) => c.id === x.id)).forEach((x) => mo.clips.push({ id: x.id, duration: x.meta?.duration })); renderPanel(); });
    $$("[data-model]", panel).forEach((b) => (b.onclick = () => { sync(); mo.clips.splice(+b.dataset.model, 1); renderPanel(); }));
    $$("[data-moup]", panel).forEach((b) => (b.onclick = () => { sync(); const i = +b.dataset.moup; if (i > 0) { [mo.clips[i - 1], mo.clips[i]] = [mo.clips[i], mo.clips[i - 1]]; renderPanel(); } }));
    on("#mo-up", "onchange", async (e) => { sync(); for (const f of e.target.files) { const d = await libUpload(f.type.startsWith("image/") ? "image" : "broll", f); if (d) mo.clips.push({ id: d.id, duration: d.meta?.duration }); } renderPanel(); });
    on("#mo-mup", "onchange", async (e) => { sync(); const f = e.target.files[0]; if (!f) return; const d = await libUpload("music", f); if (d) mo.music = d.id; renderPanel(); });
    const body = (extra) => ({ ...mo, texts: String(mo.texts || "").split("\n").map((x) => x.trim()).filter(Boolean), ...extra });
    const send = async (extra, msg) => { sync(); if (!mo.clips.length) return toast("पहले clips डालें"); if (!mo.music) return toast("song/music चुनें");
      try { await api("POST", `/projects/${E.pid}/montage`, body(extra)); E.moDirty = false; toast(msg); await load(); renderPanel(); } catch (err) { toast(err.message); } };
    on("#mo-render", "onclick", () => send({ mode: "classic" }, "montage बन रहा है"));
    on("#mo-auto", "onclick", () => send({ mode: "auto", replan: true, auto_render: true, plan: null }, "clips देखे जा रहे हैं → plan → video ⏳"));
    on("#mo-plan", "onclick", () => send({ mode: "auto", replan: true, auto_render: false, plan: null }, "beat plan बन रहा है ⏳"));
    on("#mo-rerender", "onclick", () => send({ mode: "auto", replan: false, plan: mo.plan }, "आपके plan से video बन रहा है 🎬"));
    const pl = mo.plan; const dirty = () => moTouch();
    if (pl) {
      $$("[data-mosel]", panel).forEach((li) => (li.onclick = (e) => { if (e.target.closest("select,button,input")) return; moSelect(+li.dataset.mosel); }));
      $$("[data-mokeep]", panel).forEach((c) => (c.onchange = () => { pl.segments[+c.dataset.mokeep].keep = c.checked; dirty(); }));
      // move the boundary between cut i and i+1 by a quarter beat (total length and the beat grid after them stay)
      $$("[data-mobd]", panel).forEach((b) => (b.onclick = () => { const [i, d] = b.dataset.mobd.split(":").map(Number); const a = pl.segments[i], n = pl.segments[i + 1]; if (!a || !n) return;
        const q = +(Math.max(0.1, (pl.period || 0.5) / 4) * d).toFixed(3); if (a.dur + q < 0.2 || n.dur - q < 0.2) return toast("cut इससे छोटा नहीं हो सकता");
        a.dur = +(a.dur + q).toFixed(3); n.dur = +(n.dur - q).toFixed(3); if (n.kind !== "image") n.src_in = +Math.max(0, n.src_in + q * (n.speed || 1)).toFixed(2); dirty(); }));
      $$("[data-mofx]", panel).forEach((c) => (c.onchange = () => { pl.segments[+c.dataset.mofx].fx = c.value; dirty(); }));
      $$("[data-momv]", panel).forEach((b) => (b.onclick = () => { const [i, d] = b.dataset.momv.split(":").map(Number); const j = i + d; if (j < 0) return; const a = pl.segments;
        // swap the moments, keep the durations on the beat grid
        const keys = ["clip", "src_in", "speed", "focus", "face", "highlight", "kind", "score"]; const t = {}; keys.forEach((k) => (t[k] = a[i][k])); keys.forEach((k) => (a[i][k] = a[j][k])); keys.forEach((k) => (a[j][k] = t[k])); dirty(); }));
      $$("[data-moalt]", panel).forEach((b) => (b.onclick = () => { const sg = pl.segments[+b.dataset.moalt]; const k = (pl.alts || []).findIndex((a) => a.clip === sg.clip) ;
        const k2 = k >= 0 ? k : (pl.alts || []).findIndex((a) => libItem(a.clip)?.kind !== "image"); if (k2 < 0) return toast("और हिस्से नहीं बचे");
        const a = pl.alts[k2]; pl.alts.splice(k2, 1, { clip: sg.clip, src_in: sg.src_in, score: sg.score, focus: sg.focus, face: sg.face }); Object.assign(sg, { clip: a.clip, src_in: a.src_in, focus: a.focus, face: a.face, score: a.score, speed: 1, kind: "video" }); dirty(); }));
      $$("[data-moins]", panel).forEach((b) => (b.onclick = () => { const a = pl.alts[+b.dataset.moins]; const at = E.moSel != null ? E.moSel + 1 : pl.segments.length; const d = +(2 * (pl.period || 0.5)).toFixed(3);
        pl.segments.splice(at, 0, { clip: a.clip, src_in: a.src_in, dur: d < 0.4 ? d * 2 : d, speed: 1, fx: "flash", pulse: [], focus: a.focus, face: a.face, score: a.score, keep: true, kind: "video", energy: .5 }); pl.alts.splice(+b.dataset.moins, 1); E.moSel = at; dirty(); }));
    }
  }
  // refs
  on("#ref-add", "onclick", async () => { const body = { kind: $("#ref-kind", panel).value, url: $("#ref-url", panel).value.trim(), note: $("#ref-note", panel).value.trim(), project_id: $("#ref-global", panel).checked ? null : E.pid };
    try { await api("POST", "/refs", body); await loadRefs(); } catch (err) { toast(err.message); } });
  $$("[data-refdel]", panel).forEach((b) => (b.onclick = async () => { await api("DELETE", `/refs/${b.dataset.refdel}`); await loadRefs(); }));
  refAnalyzerBind(panel);
  // shorts
  on("#sh-plan", "onclick", async () => { await flush(); try { await api("POST", `/projects/${E.pid}/shorts/plan`, { options: { count: +$("#sh-count", panel).value } }); toast("Shorts ढूँढे जा रहे हैं"); E.shortsDirty = false; await load(); renderPanel(); } catch (err) { toast(err.message); } });
  on("#sh-add", "onclick", () => { if (E.markIn == null || E.markOut == null) return toast("पहले I और O से हिस्सा चुनें"); const sc = { id: "m" + uid().slice(0, 4), start: +E.markIn.toFixed(2), end: +E.markOut.toFixed(2), title: "", hook: "", selected: true }; E.shorts.push(sc); E.shortsDirty = true; E.markIn = E.markOut = null; $("#t-marks", E.root).textContent = ""; touch(); select({ type: "short", id: sc.id }); renderPanel(); });
  $$("[data-short]", panel).forEach((li) => (li.onclick = (e) => { const sc = E.shorts.find((x) => x.id === li.dataset.short); if (e.target.type === "checkbox") { sc.selected = e.target.checked; E.shortsDirty = true; touch(); renderPanel(); } else { select({ type: "short", id: sc.id }); seek(sc.start); renderPanel(); } }));
  on("#sh-preset", "onchange", (e) => { E.rs.shorts_preset = e.target.value; touch(); });
  on("#sh-face", "onchange", (e) => { E.rs.face_track = e.target.checked ? "auto" : "off"; touch(); });
  on("#sh-render", "onclick", async () => { E.rs.shorts_preset = $("#sh-preset", panel).value; E.dirty = true; if (!(await flush())) return toast("बदलाव सेव नहीं हुए — Shorts render नहीं चला");
    const clips = E.shorts.filter((x) => x.selected !== false).map(({ id, start, end, title, hook }) => ({ id, start, end, title, hook }));
    try { await api("POST", `/projects/${E.pid}/shorts/render`, { clips, render: JSON.parse(JSON.stringify(E.rs)) }); toast(`${clips.length} Shorts render शुरू`); E.shortsDirty = false; await load(); E.exportOpen = true; renderExport(); } catch (err) { toast(err.message); } });
  // effects
  on("#fx-zoom", "onchange", (e) => { fx.zoom.enabled = e.target.checked; touch(); });
  on("#fx-zoom-str", "oninput", (e) => { fx.zoom.strength = +e.target.value; touch(); });
  on("#fx-zoom-mode", "onchange", (e) => { fx.zoom.mode = e.target.value; fx.zoom.enabled = true; touch(); renderPanel(); });
  on("#fx-q", "oninput", (e) => { E.fxq = e.target.value; const sc = panel.scrollTop; renderPanel(); panel.scrollTop = sc; $("#fx-q", panel).focus(); const v = $("#fx-q", panel); v.setSelectionRange(v.value.length, v.value.length); });
  $$("[data-fxcat]", panel).forEach((b) => (b.onclick = () => { E.fxcat = b.dataset.fxcat; renderPanel(); }));
  on("#fx-theme", "onclick", () => showThemes());
  $$("[data-fxmode]", panel).forEach((b) => (b.onclick = () => { E.fxMode = b.dataset.fxmode; const sc = panel.scrollTop; renderPanel(); $("#ed-panel", E.root).scrollTop = sc; }));
  $$("[data-fxclip]", panel).forEach((li) => (li.onclick = () => { const c = fx.fxclips.find((x) => x._id === li.dataset.fxclip); if (!c) return; seek(srcOf(c.start)); select({ type: "fxclip", id: c._id }); }));
  $$("[data-fxadd]", panel).forEach((b) => (b.onclick = () => { PRO.markTrendSeen(b.dataset.fxadd); if (E.fxMode !== "global") return addFxClip("effect", b.dataset.fxadd); fx.stack = fx.stack || []; if (fx.stack.length >= 8) return toast("एक साथ 8 effects तक"); const def = fxDef(b.dataset.fxadd); if (def?.needs_matte && !fx.body?.enabled) toast("💡 Color Pop: पहले Cutout tab में person cutout बनाएँ, तो ज़्यादा अच्छा दिखेगा"); fx.stack.push({ id: b.dataset.fxadd, params: {}, enabled: true }); touch(); layoutFrame(); renderPanel(); panel.scrollTop = 0; }));
  $$("[data-fxon]", panel).forEach((cb) => (cb.onchange = () => { fx.stack[+cb.dataset.fxon].enabled = cb.checked; touch(); layoutFrame(); renderPanel(); }));
  $$("[data-fxdel]", panel).forEach((b) => (b.onclick = () => { fx.stack.splice(+b.dataset.fxdel, 1); touch(); layoutFrame(); renderPanel(); }));
  $$("[data-fxup]", panel).forEach((b) => (b.onclick = () => { const i = +b.dataset.fxup; if (i > 0) { [fx.stack[i - 1], fx.stack[i]] = [fx.stack[i], fx.stack[i - 1]]; touch(); renderPanel(); } }));
  $$("[data-fxdown]", panel).forEach((b) => (b.onclick = () => { const i = +b.dataset.fxdown; if (i < fx.stack.length - 1) { [fx.stack[i + 1], fx.stack[i]] = [fx.stack[i], fx.stack[i + 1]]; touch(); renderPanel(); } }));
  $$("[data-fxp]", panel).forEach((inp) => (inp.oninput = () => { const [i, k] = inp.dataset.fxp.split(":"); const it = fx.stack[+i]; it.params = it.params || {}; it.params[k] = inp.type === "color" ? inp.value : +inp.value; const b = inp.parentElement.querySelector("b"); if (b) b.textContent = inp.value; touch(); layoutFrame(); }));
  // body
  if (fx.body) {
    const b = fx.body; const { api: api2, load: load2 } = E.ctx;
    bindBodyStatus(panel);
    on("#bd-on", "onchange", (e) => { b.enabled = e.target.checked; touch(); });
    on("#bd-bg", "onchange", (e) => { b.bg = e.target.value; touch(); renderPanel(); });
    on("#bd-blur", "oninput", (e) => { b.bg_blur = +e.target.value; touch(); });
    on("#lut-amt", "oninput", (e) => { fx.lut_amount = +e.target.value; const lb = e.target.closest(".ifield")?.querySelector("label b"); if (lb) lb.textContent = Math.round(fx.lut_amount * 100) + "%"; touch(); E.lutDirty = true; cutKick(); });
    on("#lut-live", "onchange", (e) => { E.lutLive = e.target.checked; lutSync(); E.lutDirty = true; cutKick(); });
    on("#lut-off", "onclick", () => { fx.look = "none"; delete fx.lut_amount; touch(); renderPanel(); lutSync(); });
    on("#bd-c1", "oninput", (e) => { b.bg_color = e.target.value; touch(); }); on("#bd-c2", "oninput", (e) => { b.bg_color2 = e.target.value; touch(); });
    $$("[data-bd]", panel).forEach((el) => (el.oninput = el.onchange = () => { const k = el.dataset.bd; b[k] = el.type === "checkbox" ? el.checked : el.type === "range" ? +el.value : el.value;
      const lab = el.closest(".ifield")?.querySelector("label b"); if (lab) lab.textContent = k === "pop_amt" ? Math.round(el.value * 100) + "%" : el.value + (k === "bg_speed" ? "×" : ""); touch(); if (el.type === "checkbox") renderPanel(); }));
    $$("[data-bdbg]", panel).forEach((el) => (el.onclick = () => { if (b.bg === "image") b.bg_image = el.dataset.bdbg; else b.bg_video = el.dataset.bdbg; touch(); renderPanel(); }));
    on("#bd-bgadv", "ontoggle", (e) => { E.bdBgOpen = e.target.open; });
    on("#bd-up", "onchange", async (e) => { const f = e.target.files[0]; if (!f) return; const d = await libUpload(b.bg === "image" ? "image" : "broll", f); if (d) { if (b.bg === "image") b.bg_image = d.id; else b.bg_video = d.id; touch(); } renderPanel(); });
    on("#bd-img", "onchange", (e) => { b.bg_image = e.target.value; touch(); }); on("#bd-vid", "onchange", (e) => { b.bg_video = e.target.value; touch(); });
    on("#bd-stroke", "onchange", (e) => { b.stroke = e.target.checked; touch(); }); on("#bd-sc", "oninput", (e) => { b.stroke_color = e.target.value; touch(); }); on("#bd-sw", "oninput", (e) => { b.stroke_width = +e.target.value; touch(); });
    on("#bd-glow", "onchange", (e) => { b.glow = e.target.checked; touch(); }); on("#bd-gc", "oninput", (e) => { b.glow_color = e.target.value; touch(); }); on("#bd-gs", "oninput", (e) => { b.glow_size = +e.target.value; touch(); });
    on("#bd-anim", "onchange", (e) => { b.anim = e.target.value; touch(); }); on("#bd-as", "oninput", (e) => { b.anim_seconds = +e.target.value; touch(); });
    on("#bd-after", "onchange", (e) => { b.afterimage = e.target.checked; touch(); }); on("#bd-clones", "onchange", (e) => { b.clones = +e.target.value; touch(); });
    $$("[data-bdp]", panel).forEach((btn) => (btn.onclick = () => { const P = { pop_white: { bg: "blur", stroke: true, stroke_color: "#FFFFFF", stroke_width: 10, glow: false, anim: "pop" }, neon: { bg: "dim", stroke: true, stroke_color: "#00FFD0", stroke_width: 4, glow: true, glow_color: "#00FFD0", glow_size: 30, anim: "none" }, sky: { bg: "blur", stroke: true, stroke_color: "#FFFFFF", stroke_width: 8, anim: "drop", anim_seconds: 0.9 }, blink: { bg: "flat", bg_color: "#0b0b0b", stroke: true, stroke_color: "#F2B33D", stroke_width: 6, anim: "blink", blink_period: 0.35 }, ghost: { bg: "dim", afterimage: true, after_decay: 0.92, clones: 0, anim: "none" }, flat: { bg: "flat", bg_color: "#F2B33D", stroke: true, stroke_color: "#111111", stroke_width: 6, glow: false } }[btn.dataset.bdp]; Object.assign(b, P, { enabled: true }); touch(); renderPanel(); }));
  }
  // color
  const setGrade = (name, val) => { fx.grade = fx.grade || {}; fx.grade[name] = val; fx.grade_preset = ""; touch(); layoutFrame(); };
  $$("[data-g]", panel).forEach((inp) => (inp.oninput = () => { setGrade(inp.dataset.g, +inp.value); inp.parentElement.querySelector("b").textContent = (+inp.value).toFixed(2).replace(/\.?0+$/, ""); $$(".look", panel).forEach((x) => x.classList.remove("on")); }));
  const scaledGrade = (id, k) => { const p = S.presets.catalog.grade_presets[id]; return Object.fromEntries(Object.entries(p).filter(([n]) => n !== "label" && n !== "cat").map(([n, v]) => [n, +(v * k).toFixed(3)])); };
  $$("[data-gpre]", panel).forEach((b) => { b.onclick = () => { if (E.fxMode !== "global") return addFxClip("filter", b.dataset.gpre); fx.grade =scaledGrade(b.dataset.gpre, fx.grade_strength ?? 1); fx.grade_preset = b.dataset.gpre; touch(); layoutFrame(); renderPanel(); };
    b.onmouseenter = () => { const v = $("#pv", E.root); if (v) v.style.filter = gradeCss(scaledGrade(b.dataset.gpre, fx.grade_strength ?? 1)); };
    b.onmouseleave = () => layoutFrame(); });
  $$("[data-gcat]", panel).forEach((b) => (b.onclick = () => { E.gCat = b.dataset.gcat; renderPanel(); }));
  on("#g-strength", "oninput", (e) => { fx.grade_strength = +e.target.value; $("#gs-v", panel).textContent = Math.round(fx.grade_strength * 100) + "%"; if (fx.grade_preset && S.presets.catalog.grade_presets[fx.grade_preset]) { fx.grade = scaledGrade(fx.grade_preset, fx.grade_strength); layoutFrame(); } touch(); });
  on("#gr-reset", "onclick", () => { fx.grade = {}; fx.grade_preset = ""; fx.look = "none"; delete fx.grade_strength; delete fx.lut_amount; fx.fxclips = (fx.fxclips || []).filter((c) => c.kind !== "filter"); touch(); layoutFrame(); renderPanel(); });
  on("#gr-copy", "onclick", () => { try { localStorage.setItem("vividora_grade", JSON.stringify(fx.grade || {})); toast("grade copy हुआ"); } catch {} });
  on("#gr-paste", "onclick", () => { try { const g = JSON.parse(localStorage.getItem("vividora_grade") || "{}"); fx.grade = g; fx.grade_preset = ""; touch(); layoutFrame(); renderPanel(); } catch {} });
  const ab = $("#gr-ab", panel); if (ab) { ab.onmousedown = () => { E.bypass = true; layoutFrame(); }; ab.onmouseup = ab.onmouseleave = () => { E.bypass = false; layoutFrame(); }; }
  $$("[data-tr]", panel).forEach((b) => (b.onclick = () => { fx.transition = b.dataset.tr; fx.flash = false; $$(".trbtn", panel).forEach((x) => x.classList.toggle("on", x === b)); touch(); }));
  $$("[data-extra]", panel).forEach((cb) => (cb.onchange = () => { fx.extras = $$("[data-extra]:checked", panel).map((x) => x.dataset.extra); touch(); }));
  $$("[data-look]", panel).forEach((b) => (b.onclick = () => { fx.look = b.dataset.look; $$(".look", panel).forEach((x) => x.classList.toggle("on", x === b)); layoutFrame(); touch(); }));
}
// ---------- files dropped from the computer straight onto the editor (normal-editor style import) ----------
const VID_RE = /\.(mp4|mov|mkv|webm|m4v|avi|mts|m2ts|3gp|wmv|mpg|mpeg)$/i, IMG_RE = /\.(jpe?g|png|webp|gif)$/i, AUD_RE = /\.(mp3|wav|m4a|aac|ogg|opus|flac)$/i;
function bindFileDrop() {
  const root = E.root; if (!root || !E.canEdit) return;
  const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
  root.addEventListener("dragover", (e) => { if (!hasFiles(e)) return; e.preventDefault(); root.classList.add("ed-filedrag"); });
  root.addEventListener("dragleave", (e) => { if (e.target === root) root.classList.remove("ed-filedrag"); });
  root.addEventListener("drop", (e) => { if (!hasFiles(e)) return; e.preventDefault(); root.classList.remove("ed-filedrag"); importFiles([...e.dataTransfer.files]); });
  if (!document.getElementById("ed-filedrop-css")) { const st = document.createElement("style"); st.id = "ed-filedrop-css";
    st.textContent = `.ed-filedrag{outline:3px dashed var(--amber,#f5a524);outline-offset:-6px}.edimp{position:fixed;inset:0;z-index:320;background:rgba(5,8,15,.72);display:grid;place-items:center;padding:12px}.edimp>div{background:var(--panel,#151b27);color:inherit;border-radius:14px;padding:1rem;max-width:520px;width:100%;display:grid;gap:.5rem}.edimp button{text-align:left}`;
    document.head.appendChild(st); }
}
async function importFiles(files) {
  const { toast, esc } = E.ctx;
  const vids = files.filter((f) => VID_RE.test(f.name) || /^video\//.test(f.type)), imgs = files.filter((f) => IMG_RE.test(f.name)), auds = files.filter((f) => AUD_RE.test(f.name) || /^audio\//.test(f.type));
  if (!vids.length && !imgs.length && !auds.length) return toast("ये फ़ाइलें नहीं चलेंगी — video, photo या audio डालें");
  const ask = (title, opts) => new Promise((res) => { const w = document.createElement("div"); w.className = "edimp";
    w.innerHTML = `<div><b>${esc(title)}</b>${opts.map(([k, l, d]) => `<button class="btn" data-k="${k}">${l}<br><span class="small muted">${d}</span></button>`).join("")}<button class="btn quiet" data-k="">रद्द करें</button></div>`;
    document.body.appendChild(w); w.onclick = (e) => { const b = e.target.closest("[data-k]"); if (b || e.target === w) { w.remove(); res(b ? b.dataset.k : ""); } }; });
  if (vids.length || imgs.length) {
    const n = vids.length + imgs.length;
    const how = E.montage ? "overlay" : await ask(`${n} फ़ाइल${n > 1 ? "ें" : ""} — कहाँ लगाएँ?`, [
      ["main", "🎞 मुख्य timeline के आख़िर में जोड़ो", "clips जुड़कर एक video बनेंगी (photo = 4 सेकंड)। Editor थोड़ी देर में फिर खुलेगा।"],
      ["overlay", "🪟 Playhead पर ऊपर (B-roll / overlay)", "मुख्य video के ऊपर — खींचकर जगह और लंबाई बदलें"]]);
    if (how === "main") {
      const raw = E.p.assets.find((a) => a.kind === "raw"); const hasClips = E.p.assets.some((a) => a.kind === "clip");
      try {
        if (!hasClips && raw) await E.ctx.api("POST", `/projects/${E.pid}/clips/adopt`);
        const all = [...vids, ...imgs];
        for (let i = 0; i < all.length; i++) { const f = all[i]; await uploadClip(f, (d, tot) => toast(`${f.name} ${(d / tot * 100).toFixed(0)}%`, 1500), i === all.length - 1); }
        toast("clips जुड़ रहे हैं — editor थोड़ी देर में अपडेट होगा"); const ctx = E.ctx; unmount(); await ctx.load(); ctx.render();
      } catch (err) { toast(err.message); }
      return;
    }
    if (how === "overlay") for (const f of [...vids, ...imgs]) { const d = await libUpload(IMG_RE.test(f.name) ? "image" : "broll", f); if (d) libAdd(d); }
  }
  if (auds.length) {
    const how = await ask(`${auds.length} audio — क्या है?`, [["music", "🎵 Background music", "पूरे video के नीचे, आवाज़ आने पर धीमी"], ["sfx", "🔊 Sound effect / आवाज़", "Playhead पर audio lane में"]]);
    if (how) for (const f of auds) { const d = await libUpload(how, f); if (d) libAdd(d); }
  }
}
async function uploadClip(file, onProgress, startAfter) {
  const { api } = E.ctx; const pid = E.pid;
  const up = await api("POST", `/projects/${pid}/uploads`, { filename: file.name, size: file.size, clip: true });
  let off = up.received; const chunk = up.chunk;
  while (off < file.size) { const part = file.slice(off, Math.min(file.size, off + chunk)); let r;
    try { r = await api("PUT", `/projects/${pid}/uploads/${up.upload_id}/chunk`, null, { data: part, offset: off }); } catch (err) { if (err.received != null) { off = err.received; continue; } throw err; }
    off = r.received; onProgress(off, file.size); }
  return api("POST", `/projects/${pid}/uploads/${up.upload_id}/finish`, { start: !!startAfter });
}
function libItem(id) { return (E.lib || []).find((x) => x.id === id); }
async function loadRefs() { try { E.refs = await E.ctx.api("GET", `/refs?project_id=${E.pid}`); } catch { E.refs = []; } if (E && E.tab === "refs") renderPanel(); }
// the font pack grouped: हिंदी + English fonts first, then English-only, then the creator's uploads
function fontOpts(cur) {
  const own = new Set((E.lib || []).filter((x) => x.kind === "font").map((x) => x.meta?.family || x.name)); const cat = FT.catalogSync();
  const hi = [], en = [], mine = [], other = [];
  for (const f of fontList()) { const c = cat[f]; (own.has(f) ? mine : c === "hi" ? hi : c === "en" ? en : other).push(f); }
  const og = (l, a) => (a.length ? `<optgroup label="${l}">${a.map((f) => `<option ${cur === f ? "selected" : ""}>${f}</option>`).join("")}</optgroup>` : "");
  return og("हिंदी + English", hi) + og("English", en) + og("मेरे fonts", mine) + og("और", other);
}
function openFontStudio() {
  if (!E.canEdit) return; const wrap = document.createElement("div"); wrap.className = "fsmodal";
  wrap.innerHTML = `<style>.fsmodal{position:fixed;inset:0;z-index:300;background:rgba(5,8,15,.72);display:grid;place-items:center;padding:max(12px,env(safe-area-inset-top)) 12px 12px}.fsmodal>div{background:var(--bg,#0e1320);color:var(--text,#eee);border-radius:16px;width:min(1180px,100%);max-height:100%;overflow:auto;padding:1rem;box-shadow:0 20px 60px #0008}.fsmodal .fshd{display:flex;justify-content:space-between;align-items:center;margin-bottom:.5rem}</style>
    <div><div class="fshd"><b>🅰 Font Studio — stylish text बनाकर video में लगाएँ</b><button class="btn small" data-fsclose>✕ बंद</button></div><div id="fsm-root"></div></div>`;
  document.body.appendChild(wrap);
  const close = () => { FT.unmount(); wrap.remove(); };
  wrap.querySelector("[data-fsclose]").onclick = close; wrap.onclick = (e) => { if (e.target === wrap) close(); };
  FT.mount(wrap.querySelector("#fsm-root"), { S: E.ctx.S, api: E.ctx.api, esc: E.ctx.esc, toast: E.ctx.toast }, { inEditor: true, tab: "design",
    onUse: (it) => { E.lib = E.lib || []; if (!E.lib.some((x) => x.id === it.id)) E.lib.unshift(it); close(); libAdd(it); E.ctx.toast("📌 Stylish text playhead पर लग गया — खींचकर जगह और आकार बदलें"); } });
}
function fontList() { return [...new Set([...(E.ctx.S.presets?.fonts || []), ...(E.lib || []).filter((x) => x.kind === "font").map((x) => x.meta?.family || x.name)])]; }
function injectFonts() {
  const fonts = (E.lib || []).filter((x) => x.kind === "font"); let st = document.getElementById("vivid-user-fonts");
  if (!st) { st = document.createElement("style"); st.id = "vivid-user-fonts"; document.head.appendChild(st); }
  st.textContent = fonts.map((f) => `@font-face{font-family:"${(f.meta?.family || f.name).replace(/"/g, "")}";src:url("${f.url}");}`).join("\n");
}
async function loadLib() { try { E.lib = await E.ctx.api("GET", "/library"); } catch { E.lib = []; } injectFonts(); if (E && E.montage) { renderTimeline(); renderInspector(); } if (E && ["media", "audio", "overlay", "montage"].includes(E.tab)) renderPanel(); else renderOverlay(); }
async function libUpload(kind, file) {
  const { toast } = E.ctx; const prog = $("#lib-progress", E.root) || document.createElement("div");
  prog.innerHTML = `<p class="small muted">${file.name} upload हो रहा…</p><div class="progress"><i style="width:30%"></i></div>`;
  try {
    let sc = "ws"; try { sc = localStorage.getItem("vividora_lib_scope") || "ws"; } catch {}
    const put = (scope) => fetch(`/api/library?kind=${kind}&filename=${encodeURIComponent(file.name)}&scope=${encodeURIComponent(scope)}`, { method: "PUT", headers: { authorization: "Bearer " + E.ctx.S.token, "content-type": "application/octet-stream" }, body: file });
    let data;
    if (file.size > 8 * 1024 * 1024) {
      // big file: 8 MB pieces (Cloudflare cuts one request above 100 MB), continues where it stopped
      const { api } = E.ctx; const bar = (pc) => { prog.innerHTML = `<p class="small muted">${file.name} upload — ${pc}%</p><div class="progress"><i style="width:${pc}%"></i></div>`; };
      let up; try { up = await api("POST", "/library/uploads", { kind, filename: file.name, size: file.size, scope: sc }); } catch (e) { if (sc === "ws") throw e; up = await api("POST", "/library/uploads", { kind, filename: file.name, size: file.size, scope: "ws" }); }
      let off = up.received, tries = 0;
      while (off < file.size) {
        try { const res = await api("PUT", `/library/uploads/${up.upload_id}/chunk`, null, { data: file.slice(off, Math.min(file.size, off + up.chunk)), offset: off }); off = res.received; tries = 0; bar(Math.round(off / file.size * 100)); }
        catch (e) { if (e.received != null) { off = e.received; continue; } if (++tries > 3) throw new Error("network — upload रुका; फिर से डालें, वहीं से आगे चलेगा"); await new Promise((res) => setTimeout(res, 1000 * 2 ** (tries - 1))); }
      }
      data = await api("POST", `/library/uploads/${up.upload_id}/finish`, {});
    } else {
      let r = await put(sc); if (r.status === 403 && sc !== "ws") r = await put("ws");      // the remembered folder is gone (team removed) → shared
      data = await r.json(); if (!r.ok) throw new Error(data.error || r.statusText);
    }
    E.lib = E.lib || []; E.lib.unshift(data); toast(`${file.name} जुड़ा`); prog.innerHTML = ""; if (kind === "font") { injectFonts(); renderPanel(); } return data;
  } catch (err) { toast(err.message); }
  prog.innerHTML = "";
}
// what autopilot put on the timeline, by kind — each kind can be removed on its own (single items: click them on the timeline → Del)
const isAp = (x) => String(x?._id || "").startsWith("ap_") || !!x?.auto;
function apGroups() {
  const fx = E.rs.effects;
  return [
    ["kw", "emoji sticker", fx.broll.filter((x) => isAp(x) && (x.auto === "keyword" || String(x._id).startsWith("ap_kw")))],
    ["hl", "highlight text", fx.titles.filter(isAp)],
    ["cta", "CTA popup", fx.broll.filter((x) => isAp(x) && /^ap_(cta|bell)/.test(String(x._id)))],
    ["obr", "दूसरे overlay", fx.broll.filter((x) => isAp(x) && x.auto !== "keyword" && !/^ap_(cta|bell|kw)/.test(String(x._id)))],
    ["sfx", "sound effect", fx.sfx.filter(isAp)],
  ].filter(([, , a]) => a.length);
}
function autopilotBox() {
  const fx = E.rs.effects; const dis = E.canEdit ? "" : "disabled"; const { esc } = E.ctx;
  const groups = apGroups();
  const globals = [fx.zoom?.enabled && ["zoom", "zoom"], (fx.transition || "none") !== "none" && ["tr", "transition"], Object.keys(fx.grade || {}).length && ["grade", "filter"], fx.music?.id && ["music", "music"], E.rs.hook?.text && ["hook", "hook heading"]].filter(Boolean);
  return `<div class="sugg apbox"><b>🤖 Autopilot</b><p class="small muted">${E.p.settings?.autopilot ? "इस project पर autopilot चला था।" : "Autopilot इस recording पर अपने-आप editing कर सकता है।"} timeline पर <b class="aptag">AP</b> वाले items autopilot के हैं — क्लिक करके बदलें, Del से हटाएँ।</p>
    ${groups.length || globals.length ? `<div class="apchips">${groups.map(([k, l, a]) => `<span class="apchip">${a.length} ${esc(l)}<button class="ibtn" data-apdel="${k}" title="सारे ${esc(l)} हटाएँ" ${dis}>✕</button></span>`).join("")}${globals.map(([k, l]) => `<span class="apchip">${esc(l)}<button class="ibtn" data-apdel="${k}" title="${esc(l)} हटाएँ" ${dis}>✕</button></span>`).join("")}</div>` : `<p class="small muted">अभी autopilot का कोई item नहीं।</p>`}
    <div class="irow"><button class="btn small primary" data-apgo="items" ${dis} title="stickers, highlight text, CTA, sfx दोबारा">✨ Auto stickers/text लगाएँ</button><button class="btn small" data-apgo="all" ${dis}>पूरी autopilot editing</button><span class="irow" style="gap:.3rem"><select id="asfx-d" class="small" ${dis} title="कितनी आवाज़ें"><option value="low">कम</option><option value="normal" selected>सामान्य</option><option value="high">ज़्यादा</option></select><button class="btn small" id="asfx-go" ${dis} title="B-roll, title, sticker और कट देखकर whoosh/pop अपने-आप">🔊 Auto SFX</button></span>${groups.length ? `<button class="btn small quiet" data-apgo="clear" ${dis}>सारे autopilot items हटाएँ</button>` : ""}</div>
    <p class="small muted">क्या-क्या करे — Settings → Brand kit → Autopilot में चुनें।</p></div>`;
}
function apRemove(kind) {
  const fx = E.rs.effects; let n = 0;
  if (kind === "zoom") fx.zoom.enabled = false; else if (kind === "tr") { fx.transition = "none"; fx.flash = false; } else if (kind === "grade") { fx.grade = {}; fx.grade_preset = ""; fx.look = "none"; delete fx.grade_strength; delete fx.lut_amount; fx.fxclips = (fx.fxclips || []).filter((c) => c.kind !== "filter"); }
  else if (kind === "music") fx.music.id = ""; else if (kind === "hook") E.rs.hook.text = "";
  else { const g = apGroups().find(([k]) => k === kind); if (g) { const drop = new Set(g[2]); n = drop.size; for (const k of ["broll", "titles", "sfx"]) fx[k] = fx[k].filter((x) => !drop.has(x)); } }
  if (E.sel && !selItem()) E.sel = null;
  touch(); layoutFrame(); renderInspector(); renderPanel(); return n;
}
function toLocalInput(iso) { const d = new Date(iso); if (isNaN(d)) return ""; const z = (n) => String(n).padStart(2, "0"); return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}T${z(d.getHours())}:${z(d.getMinutes())}`; }
function fromLocalInput(v) { if (!v) return null; const d = new Date(v); return isNaN(d) ? null : d.toISOString(); }
function pfHtml() {
  const { esc } = E.ctx; if (!E.pf) return `<span class="muted">duration, hook, safe zone, hashtags — हर platform के नियम</span>`;
  if (!E.pf.items.length) return "✅ सब platforms के नियम पूरे";
  const ic = { block: "⛔", warn: "⚠️", tip: "💡" };
  return E.pf.items.map((x, i) => `<div class="pfrow">${ic[x.level]} <b>${esc(x.platform)}</b> — ${esc(x.msg)}${x.fix && E.canEdit ? ` <button class="btn small" data-pffix="${i}">ठीक करें</button>` : ""}${x.item ? ` <button class="btn small quiet" data-pfsel="${esc(x.item)}">दिखाएँ</button>` : ""}</div>`).join("");
}
function bindPf(m) {
  $$("[data-pffix]", m).forEach((b) => (b.onclick = () => { applyPatch(E.rs, E.pf.items[+b.dataset.pffix].fix); E.pf.items.splice(+b.dataset.pffix, 1); touch(); renderExport(); }));
  $$("[data-pfsel]", m).forEach((b) => (b.onclick = () => { const id = b.dataset.pfsel; const fx = E.rs.effects; const t = fx.titles.find((x) => x._id === id); E.exportOpen = false; renderExport();
    if (t) { seek(srcOf(t.start)); select({ type: "title", id }); } else if (fx.broll.find((x) => x._id === id)) { const bb = fx.broll.find((x) => x._id === id); seek(srcOf(bb.start)); select({ type: "broll", id }); } }));
}
function applyPatch(target, patch) {
  for (const [k, v] of Object.entries(patch || {})) {
    if (k === "effects" && v && typeof v === "object") { target.effects = target.effects || {}; for (const [k2, v2] of Object.entries(v)) target.effects[k2] = JSON.parse(JSON.stringify(v2)); }
    else target[k] = JSON.parse(JSON.stringify(v));
  }
}
function addCtaPopups() {
  const fx = E.rs.effects; const at = +(outDur() * 0.75).toFixed(2); const lib = E.lib || [];
  const find = (names) => { for (const n of names) { const x = lib.find((i) => i.kind === "sticker" && i.name.toLowerCase().includes(n)); if (x) return x; } return null; };
  let n = 0;
  for (const [fam, names] of [["youtube", ["subscribe red", "subscribe"]], ["instagram", ["follow insta", "follow"]], ["facebook", ["follow facebook", "follow insta", "follow"]]]) {
    const x = find(names); if (!x) continue; fx.broll = fx.broll.filter((b) => b._id !== "ap_cta_" + fam);
    fx.broll.push({ _id: "ap_cta_" + fam, id: x.id, start: at, end: +Math.min(outDur(), at + 2.8).toFixed(2), fit: "free", x: 0.5, y: 0.6, scale: 0.6, opacity: 1, rotate: 0, anim: "pop", platforms: [fam] }); n++;
  }
  return n;
}
async function loadSuggestions(force) {
  const box = $("#sugg-list", E.root); if (!box) return;
  if (E.sugg && !force) return showSuggestions();
  box.innerHTML = "जाँच हो रही है…";
  try { if (E.dirty) await flush(); } catch (_) {}
  try { E.sugg = await E.ctx.api("GET", `/projects/${E.pid}/suggest`); showSuggestions(); } catch (e) { box.textContent = e.message || "नहीं हुआ"; }
}
function showSuggestions() {
  const box = $("#sugg-list", E.root); if (!box || !E.sugg) return; const { esc } = E.ctx; const items = E.sugg.items || [];
  const a = E.sugg.analysis || {}; const v = a.video || {}; const au = a.audio || {}; const pc = E.sugg.pace || {};
  const stats = `<div class="sstats">${v.luma != null ? `<span>रोशनी ${Math.round((v.luma_center ?? v.luma) * 100)}%</span><span>contrast ${Math.round(v.contrast * 100)}</span><span>रंग ${Math.round(v.saturation * 100)}%</span>` : ""}${au.snr_db != null ? `<span>आवाज़/शोर ${au.snr_db} dB</span>` : ""}${pc.wpm ? `<span>${pc.wpm} शब्द/मिनट</span>` : ""}</div>`;
  if (!items.length) { box.innerHTML = stats + `<p>✅ सब ठीक लग रहा है।</p>`; return; }
  const dot = { high: "🔴", mid: "🟡", low: "🔵" };
  box.innerHTML = stats + `<ul class="plist">${items.map((it, i) => `<li><span class="grow"><b>${dot[it.level]} ${esc(it.title)}</b><br><span class="muted">${esc(it.detail)}</span></span>${E.canEdit && (it.fix || it.action) ? `<button class="btn small" data-sfix="${i}">${it.fix ? "ठीक करें" : "खोलें"}</button>` : ""}</li>`).join("")}</ul>
    ${E.canEdit && items.some((x) => x.fix) ? `<button class="btn small primary" id="sugg-all">सब ठीक करें (${items.filter((x) => x.fix).length})</button>` : ""}`;
  const run = (it) => {
    if (it.fix) { applyPatch(E.rs, it.fix); }
    else if (it.action === "hook") { $("#hook-edit", E.root)?.click() || (E.tab = "text", renderPanel(), setTimeout(() => $("#hook-edit", E.root)?.click(), 30)); return; }
    else if (it.action === "cta") { const n = addCtaPopups(); E.ctx.toast(n ? `${n} platform के popup जुड़े` : "library में popup नहीं मिले"); }
    else if (["media", "cuts", "shorts"].includes(it.action)) { E.tab = it.action; renderPanel(); $$("[data-tab]", E.root).forEach((x) => x.classList.toggle("on", x.dataset.tab === it.action)); return; }
    touch(); renderPanel(); renderOverlay(); renderTimeline();
  };
  $$("[data-sfix]", box).forEach((b) => (b.onclick = () => { const it = items[+b.dataset.sfix]; run(it); if (it.fix || it.action === "cta") { E.sugg.items = items.filter((x) => x !== it); showSuggestions(); E.ctx.toast("लगाया — preview/Render में देखें"); } }));
  const all = $("#sugg-all", box); if (all) all.onclick = () => { for (const it of items.filter((x) => x.fix)) applyPatch(E.rs, it.fix); E.sugg.items = items.filter((x) => !x.fix); touch(); renderPanel(); renderOverlay(); renderTimeline(); showSuggestions(); E.ctx.toast("सारे सुधार लगाए"); };
}
// 12 s of the finished sound from the playhead — processed (voice chain + music) AND the raw voice,
// so the A/B button can flip between them while it plays.
async function audioPreview(btn) {
  btn.disabled = true; const old = btn.textContent; btn.textContent = "बन रहा है…";
  const fetchOne = async (raw) => { const r = await fetch(`/api/projects/${E.pid}/audio-preview`, { method: "POST", headers: { authorization: "Bearer " + E.ctx.S.token, "content-type": "application/json" }, body: JSON.stringify({ t: E.t, seconds: 12, raw, render: JSON.parse(JSON.stringify(E.rs)) }) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "नहीं बना"); return URL.createObjectURL(await r.blob()); };
  try {
    const [proc, raw] = await Promise.all([fetchOne(false), fetchOne(true)]);
    if (E.ab?.proc) { URL.revokeObjectURL(E.ab.proc); URL.revokeObjectURL(E.ab.raw); }
    E.ab = { proc, raw, which: "proc" };
    const au = $("#ap-audio", E.root); if (!au) return E.ctx.toast("आवाज़ का preview तैयार है — Audio tab खोलकर ▶ दबाएँ");   // the tab was left while it was being made
    $("#pv", E.root)?.pause(); MIX.stop(); au.src = proc; au.hidden = false; au.play();
    const ab = $("#ap-ab", E.root); if (ab) { ab.hidden = false; ab.textContent = "A/B: सुधरी हुई"; }
  } catch (e) { E.ctx.toast(e.message); } finally { btn.disabled = false; btn.textContent = old; }
}
function audioAB() {
  const au = $("#ap-audio", E.root); const ab = $("#ap-ab", E.root); if (!E.ab || !au) return;
  const t = au.currentTime, playing = !au.paused; E.ab.which = E.ab.which === "proc" ? "raw" : "proc";
  au.src = E.ab[E.ab.which]; au.currentTime = t; if (playing) au.play();
  ab.textContent = E.ab.which === "proc" ? "A/B: सुधरी हुई" : "A/B: original"; ab.classList.toggle("primary", E.ab.which === "raw");
}
function voiceValues() {
  const S = E.ctx.S; const P = S.presets?.voice_params || {}; const PR = S.presets?.voice_presets || {}; const v = E.rs.effects.voice || { preset: "studio" };
  const out = {}; for (const [k, spec] of Object.entries(P)) out[k] = spec.default;
  Object.assign(out, Object.fromEntries(Object.entries(PR[v.preset || "studio"] || {}).filter(([k]) => k !== "label")));
  for (const [k, val] of Object.entries(v)) if (k !== "preset" && val !== "" && val != null) out[k] = val;
  return out;
}
function applyPreviewVolume() { MIX.applyVideo(); }
function audioControls(dis) {
  const { esc } = E.ctx; const S = E.ctx.S; const fx = E.rs.effects; const music = fx.music; const P = S.presets?.voice_params || {}; const PR = S.presets?.voice_presets || {};
  const v = fx.voice || { preset: "studio" }; const vals = voiceValues();
  const slider = (k) => { const sp = P[k]; if (!sp) return ""; if (sp.choices) return field(sp.label, `<select data-vc="${k}" ${dis}>${sp.choices.map((c) => `<option value="${c}" ${vals[k] === c ? "selected" : ""}>${{ strong: "तेज़ (AI)", light: "हल्का", off: "बंद", none: "कोई नहीं", chipmunk: "🐿 Chipmunk (पतली)", deep: "🗿 भारी / Giant", robot: "🤖 Robot", telephone: "📞 Telephone", radio: "📻 Radio", megaphone: "📣 Megaphone", underwater: "🌊 पानी के अंदर", alien: "👽 Alien", cave: "🕳 गुफा की गूँज", whisper: "🤫 फुसफुसाहट", lofi: "📻 Lo-fi (छोटा speaker)", vinyl: "💿 Vinyl / record", distorted: "🔊 Distorted (फटी आवाज़)", room: "🏠 कमरा", hall: "🏛 Hall", cathedral: "⛪ मंदिर / cathedral गूँज", stadium: "🏟 Stadium" }[c] || c}</option>`).join("")}</select>`);
    return field(`${sp.label} <b data-vcv="${k}">${vals[k]}</b>`, `<input type="range" data-vc="${k}" min="${sp.min}" max="${sp.max}" step="${sp.step}" value="${vals[k]}" ${dis}>`); };
  return `<div class="box audioctl"><div class="row between"><b>🎙 आवाज़ (Voice)</b><button class="btn small quiet" id="vc-reset" ${dis}>preset पर वापस</button></div>
      <div class="irow"><button class="btn small primary" id="ap-go" title="playhead से 12 सेकंड final आवाज़ (voice + music)">🔊 बदलाव सुनें (12s)</button><button class="btn small" id="ap-ab" hidden title="चलते-चलते original और सुधरी हुई आवाज़ के बीच बदलें">A/B</button><audio id="ap-audio" controls hidden style="height:30px;flex:1"></audio></div>
      ${field("preset", `<select id="vc-preset" ${dis}>${Object.entries(PR).map(([k, x]) => `<option value="${k}" ${(v.preset || "studio") === k ? "selected" : ""}>${esc(x.label)}</option>`).join("")}</select>`)}
      <div class="irow">${slider("volume")}${slider("denoise")}</div>
      <details ${E.audioOpen ? "open" : ""} id="vc-adv"><summary class="small">EQ, compressor और बाकी settings</summary>
        <div class="irow">${slider("bass")}${slider("mud")}</div><div class="irow">${slider("presence")}${slider("treble")}</div>
        <div class="irow">${slider("highpass")}${slider("deess")}</div><div class="irow">${slider("compress")}${slider("gate")}</div>
        <div class="irow">${slider("fade_in")}${slider("fade_out")}</div>${slider("loudness")}
        <p class="small muted">noise “तेज़ (AI)” upload के समय DeepFilterNet से साफ़ हुई आवाज़ लेता है। बदलाव final render/preview frame में सुनाई देंगे।</p></details>
      <details ${E.audioFxOpen ? "open" : ""} id="vc-fx"><summary class="small">🎛 Effects — किरदार (robot, chipmunk, telephone…), reverb, echo, chorus, pitch</summary>
        ${slider("character")}
        <div class="irow">${slider("reverb")}${slider("echo")}</div><div class="irow">${slider("echo_ms")}${slider("chorus")}</div>
        <div class="irow">${slider("pitch")}${slider("width")}</div>
        <p class="small muted">“बदलाव सुनें” से 12 s में सुनें, फिर A/B से original से मिलाएँ। सब 0 = कोई effect नहीं।</p></details></div>
    ${stemsHtml(dis)}
    ${aimHtml(dis)}
    <div class="box audioctl"><b>🎵 Background music</b>${music.id ? `<p class="small">${esc(libItem(music.id)?.name || music.id)}</p>` : `<p class="small muted">नीचे music में “लगाएँ” दबाएँ</p>`}
      <div class="irow">${field(`volume <b id="mus-vol-v">${Math.round((music.volume ?? 0.18) * 100)}%</b>`, `<input type="range" id="mus-vol" min="0" max="1" step="0.01" value="${music.volume ?? 0.18}" ${dis}>`)}${field("fade in/out (s)", `<input type="range" id="mus-fade" min="0" max="6" step="0.5" value="${music.fade ?? 1.5}" ${dis}>`)}</div>
      <div class="irow"><label class="chk small"><input type="checkbox" id="mus-duck" ${music.duck !== false ? "checked" : ""} ${dis}> बोलते समय धीमा (duck)</label>${field("कितना धीमा", `<input type="range" id="mus-damt" min="0.1" max="1" step="0.05" value="${music.duck_amount ?? 0.6}" ${dis}>`)}</div>
      ${music.id ? `<button class="btn small quiet" id="mus-clear">हटाएँ</button>` : ""}</div>
    <p class="small muted">SFX की volume: timeline पर SFX पर क्लिक करें।</p>`;
}
// ---------------------------------------------------------------- 3D & Voice tab: make a talking 3D character / a voice-over and drop it on the timeline in one go
const s3sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function s3State() {
  return (E.s3 = E.s3 || { cat: null, models: null, loading: false, loadErr: "", char: "", anim: "talk1", text: "", voice: "", seconds: 6, cam: "medium", busy: false, msg: "", err: false,
    vo: { text: "", voice: "", speed: 1, emotion: "neutral", busy: false, msg: "", err: false } });
}
function s3Load(force) {
  const s = s3State(); if (s.loading || (!force && s.cat && s.models)) return; s.loading = true; s.loadErr = ""; const me = E; const { api } = E.ctx;
  Promise.all([api("GET", "/chars3d").catch((e) => { s.loadErr = e.message; return null; }), api("GET", "/triposr/models").catch(() => ({ models: [] }))]).then(([cat, mm]) => {
    s.loading = false; if (E !== me) return;
    if (cat) s.cat = cat; s.models = mm?.models || [];
    const voices = s.cat?.voices || []; const pick = voices.find((v) => v.id.startsWith("vs_hi")) || voices[0];
    if (!s.voice && pick) s.voice = pick.id; if (!s.vo.voice && pick) s.vo.voice = pick.id;
    if (s.cat && !(s.cat.animations || []).some((a) => a.id === s.anim)) s.anim = s.cat.animations?.[0]?.id || "idle";
    if (!s.char || (s.char.startsWith("glb:") && !s.models.some((m) => "glb:" + m.id === s.char))) s.char = s.models[0] ? "glb:" + s.models[0].id : s.cat?.profiles?.[0] ? "p:" + s.cat.profiles[0].id : "";
    if (E.tab === "studio3d") renderPanel();
  });
}
function s3Say(box, msg, err) { // box = state object (s or s.vo); also paints the live element when the panel is open
  box.msg = msg || ""; box.err = !!err; const el = $(box === E.s3 ? "#s3-st" : "#vo-st", E.root);
  if (el) { el.textContent = box.msg; el.classList.toggle("err", box.err); }
}
function s3Html(dis) {
  const { esc } = E.ctx; const s = s3State(); s3Load(); const cat = s.cat; const vo = s.vo;
  const opt = (v, l, cur) => `<option value="${esc(v)}" ${String(cur) === String(v) ? "selected" : ""}>${esc(l)}</option>`;
  const models = s.models || []; const profs = cat?.profiles || []; const cats = cat?.categories || {};
  const charOpts = `<optgroup label="मेरे 3D models (.glb)">${models.map((m) => opt("glb:" + m.id, m.name, s.char)).join("") || `<option value="" disabled>अभी कोई .glb नहीं</option>`}</optgroup>`
    + Object.keys(cats).map((c) => { const ps = profs.filter((p) => p.category === c); return ps.length ? `<optgroup label="${esc(cats[c])}">${ps.map((p) => opt("p:" + p.id, p.name, s.char)).join("")}</optgroup>` : ""; }).join("");
  const voices = cat?.voices || [];
  const vOpts = (cur) => voices.length ? voices.map((v) => opt(v.id, v.label, cur)).join("") : `<option value="">(auto)</option>`;
  const dl = s.busy || vo.busy || !!dis;
  return `<div class="ph"><h3>3D & Voice</h3><a class="small" href="#/image3d" title="photo से .glb बनाएँ, models देखें/हटाएँ">→ पूरा 3D Studio</a></div>
    <p class="small muted">यहीं से character या आवाज़ बनाएँ — तैयार होते ही timeline पर playhead की जगह लग जाती है।</p>
    ${s.loadErr ? `<p class="small" style="color:#ff6b5e">⚠ ${esc(s.loadErr)} <button class="btn small quiet" id="s3-retry">फिर कोशिश</button></p>` : ""}
    <div class="box"><b>🧍 3D character</b>
      <div class="irow">${field("Character", `<select id="s3-char" ${dis}>${charOpts}</select>`)}</div>
      <div class="irow"><label class="btn small ${dis ? "off" : ""}">⬆ .glb import<input type="file" id="s3-glb" accept=".glb,model/gltf-binary" hidden ${dis}></label><span class="small muted">photo से बनाने के लिए ऊपर वाला link</span></div>
      <div class="irow">${field("Animation", `<select id="s3-anim" ${dis}>${(cat?.animations || [{ id: "talk1", label: "talk" }]).map((a) => opt(a.id, a.label, s.anim)).join("")}</select>`)}${field("Camera", `<select id="s3-cam" ${dis}>${(cat?.cameras || ["medium"]).map((c) => opt(c, c, s.cam)).join("")}</select>`)}</div>
      ${field("क्या बोले (हर line = एक वाक्य, खाली = बिना आवाज़)", `<textarea id="s3-text" rows="4" maxlength="1500" placeholder="नमस्ते दोस्तों!\nआज हम कुछ नया सीखेंगे।" ${dis}>${esc(s.text)}</textarea>`)}
      <div class="irow">${field("आवाज़", `<select id="s3-voice" ${dis}>${vOpts(s.voice)}</select>`)}${field("लंबाई (s) — बिना text के", `<input type="number" id="s3-sec" min="2" max="30" step="1" value="${+s.seconds || 6}" ${dis}>`)}</div>
      <button class="btn primary" id="s3-go" ${dl || !s.char ? "disabled" : ""}>🎬 बनाओ और timeline में लगाओ</button>
      <div class="small ${s.err ? "err" : "muted"}" id="s3-st" style="margin-top:.4rem;${s.err ? "color:#ff6b5e" : ""}">${esc(s.msg)}</div>
      <p class="small muted">CPU पर character बनने में कुछ मिनट लगते हैं — बनते समय editor में दूसरा काम कर सकते हैं।</p></div>
    <div class="box"><b>🎙 Voice-over (TTS)</b>
      ${field("Text (max 4000 अक्षर)", `<textarea id="vo-text" rows="5" maxlength="4000" placeholder="जो बुलवाना है यहाँ लिखें…" ${dis}>${esc(vo.text)}</textarea>`)}
      <div class="irow">${field("आवाज़", `<select id="vo-voice" ${dis}>${vOpts(vo.voice)}</select>`)}${field(`Speed <b id="vo-sp-l">${(+vo.speed).toFixed(2)}×</b>`, `<input type="range" id="vo-speed" min="0.6" max="1.6" step="0.05" value="${vo.speed}" ${dis}>`)}</div>
      <div class="irow">${field("भाव (emotion)", `<select id="vo-emo" ${dis}>${EMOS.map(([k, l]) => `<option value="${k}" ${vo.emotion === k ? "selected" : ""}>${l}</option>`).join("")}</select>`)}</div>
      <p class="small muted" style="margin:-.2rem 0 .4rem">बीच में भाव बदलना हो तो text में लिखें: <code>[खुश]</code> <code>[दुखी]</code> <code>[गुस्सा]</code> <code>[जोश]</code> <code>[शांत]</code> <code>[धीरे]</code> <code>[डर]</code> <code>[हैरान]</code> <code>[नाटकीय]</code> <code>[गंभीर]</code> · <code>[normal]</code> से वापस। Chatterbox / MiniMax / ElevenLabs आवाज़ें भाव सबसे अच्छा निभाती हैं।</p>
      ${vo.voice === "fal_cb_myvoice" ? myVoiceBox(dis, "vo-myvoice") : ""}
      <button class="btn primary" id="vo-go" ${dl ? "disabled" : ""}>🔊 आवाज़ बनाओ और timeline में लगाओ</button>
      <div class="small ${vo.err ? "err" : "muted"}" id="vo-st" style="margin-top:.4rem;${vo.err ? "color:#ff6b5e" : ""}">${esc(vo.msg)}</div>
      <p class="small muted">आवाज़ audio lane पर लगती है; Audio tab → Voice-over में सहेजी रहती है।</p></div>`;
}
function s3Bind(panel) {
  const s = s3State(); const vo = s.vo; const on = (sel, ev, fn) => { const el = $(sel, panel); if (el) el[ev] = fn; };
  on("#s3-retry", "onclick", () => { s3Load(true); renderPanel(); });
  on("#s3-char", "onchange", (e) => { s.char = e.target.value; });
  on("#s3-anim", "onchange", (e) => { s.anim = e.target.value; });
  on("#s3-cam", "onchange", (e) => { s.cam = e.target.value; });
  on("#s3-text", "oninput", (e) => { s.text = e.target.value; });
  on("#s3-voice", "onchange", (e) => { s.voice = e.target.value; });
  on("#s3-sec", "onchange", (e) => { s.seconds = clamp(+e.target.value || 6, 2, 30); e.target.value = s.seconds; });
  on("#vo-text", "oninput", (e) => { vo.text = e.target.value; });
  on("#vo-voice", "onchange", (e) => { vo.voice = e.target.value; renderPanel(); });
  on("#vo-emo", "onchange", (e) => { vo.emotion = e.target.value; });
  { const mv2 = $("#vo-myvoice", panel); if (mv2) mv2.onchange = () => myVoiceUpload(mv2); }
  on("#vo-speed", "oninput", (e) => { vo.speed = +e.target.value; const l = $("#vo-sp-l", panel); if (l) l.textContent = vo.speed.toFixed(2) + "×"; });
  on("#s3-glb", "onchange", (e) => s3Import(e.target));
  on("#s3-go", "onclick", s3Go);
  on("#vo-go", "onclick", voGo);
}
// make sure the finished library item is known to the editor (preview + timeline resolve it through E.lib)
async function s3Fresh(item) {
  await loadLib(); if (!E.lib) E.lib = [];
  if (!libItem(item.id)) E.lib.unshift(item);
  return libItem(item.id) || item;
}
async function s3Import(inp) {
  const s = s3State(); const me = E; const f = inp.files && inp.files[0]; inp.value = ""; if (!f || !E.canEdit) return;
  if (!/\.glb$/i.test(f.name)) return s3Say(s, "सिर्फ़ .glb फ़ाइल चुनें", true);
  if (f.size > 150 * 1024 * 1024) return s3Say(s, "फ़ाइल बहुत बड़ी (max 150 MB)", true);
  s3Say(s, "⬆ .glb भेज रहे हैं…");
  try {
    const fd = new FormData(); fd.append("file", f); fd.append("name", f.name.replace(/\.glb$/i, ""));
    const r = await fetch("/api/triposr/import", { method: "POST", headers: { authorization: "Bearer " + E.ctx.S.token }, body: fd });
    const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(d.error || r.statusText);
    if (E !== me) return;
    s.models = [d.item, ...(s.models || []).filter((m) => m.id !== d.item.id)]; s.char = "glb:" + d.item.id; s.msg = ""; s.err = false;
    if (E.tab === "studio3d") renderPanel(); E.ctx.toast(`${d.item.name} import हुआ`);
  } catch (e) { if (E === me) s3Say(s, "import नहीं हुआ: " + e.message, true); }
}
function s3Place(item) { // transparent character clip → bottom-right, up to 55% of width / 60% of height, own sound on
  const fx = E.rs.effects; const m = E.p.meta || {}; const W = +m.width || 1080, H = +m.height || 1920;
  const ar = item.meta?.width && item.meta?.height ? item.meta.width / item.meta.height : 2 / 3;
  const bw = Math.min(0.55 * W, 0.6 * H * ar), bh = bw / ar; const od = outDur();
  let st = +outOf(E.t).toFixed(2); if (st > od - 0.5) st = 0;
  const d = Math.max(1, Math.min(item.meta?.duration || 4, 120));
  const b = { _id: uid(), id: item.id, start: st, end: +Math.min(od || st + d, st + d).toFixed(2), fit: "free", x: +clamp(1 - bw / (2 * W) - 0.03, bw / (2 * W), 1 - bw / (2 * W)).toFixed(3),
    y: +clamp(1 - bh / (2 * H) - 0.04, bh / (2 * H), 1 - bh / (2 * H)).toFixed(3), scale: +(bw / W).toFixed(3), opacity: 1, rotate: 0, volume: 1, track: 0 };
  fx.broll.push(b); select({ type: "broll", id: b._id }); touch(); renderPanel();
}
async function s3Go() {
  const s = s3State(); const me = E; const { api, toast } = E.ctx; if (s.busy || !E.canEdit) return;
  if (!s.char) return s3Say(s, "पहले character चुनें", true);
  const lines = s.text.split("\n").map((x) => x.trim()).filter(Boolean).slice(0, 12).map((text) => ({ text, ...(s.voice ? { voice: s.voice } : {}) }));
  const isGlb = s.char.startsWith("glb:"); const cid = s.char.slice(isGlb ? 4 : 2);
  const label = isGlb ? (s.models || []).find((m) => m.id === cid)?.name : (s.cat?.profiles || []).find((p) => p.id === cid)?.name;
  const body = { [isGlb ? "glb" : "profile"]: cid, animation: s.anim, camera: s.cam, lines, name: "3D · " + (label || "character"), width: 720, height: 1080, ...(lines.length ? {} : { seconds: clamp(+s.seconds || 6, 2, 30) }) };
  s.busy = true; const go = $("#s3-go", E.root); if (go) go.disabled = true; s3Say(s, "render queue में भेज रहे हैं…");
  try {
    const r = await api("POST", "/chars3d/render", body); const jid = r.job?.id; if (!jid) throw new Error("job शुरू नहीं हो पाया");
    let item = null, miss = 0, fail = 0;
    for (let i = 0; i < 700 && !item; i++) {
      await s3sleep(3000); if (E !== me) return;
      let j = null;
      try { j = ((await api("GET", "/chars3d/jobs")).jobs || []).find((x) => x.id === jid); fail = 0; } catch (e) { if (++fail > 8) throw new Error("server से संपर्क टूट गया: " + e.message); continue; }
      if (!j) { if (++miss > 5) throw new Error("render job नहीं मिला"); continue; } miss = 0;
      if (j.status === "failed" || j.status === "cancelled") throw new Error((j.error || (j.status === "cancelled" ? "render रद्द हुआ" : "render नहीं हो पाया")).split("\n").slice(-1)[0].slice(0, 240));
      if (j.status === "done") { if (!j.item) throw new Error("render हुआ पर clip library में नहीं मिला"); item = j.item; break; }
      s3Say(s, `🎬 ${j.status === "queued" ? "queue में इंतज़ार…" : (j.progress || 0) + "% · " + (j.message || "बन रहा है…")}`);
    }
    if (!item) throw new Error("बहुत देर लग रही है — Library में बाद में देखें");
    item = await s3Fresh(item); if (E !== me) return;
    s3Place(item); s3Say(s, "✓ timeline पर लग गया"); toast(`${item.name} timeline पर जुड़ा`);
  } catch (e) { if (E === me) s3Say(s, e.message || "कुछ गड़बड़ हुई", true); }
  finally { if (E === me) { s.busy = false; const g = $("#s3-go", E.root); if (g) g.disabled = false; } }
}
async function voGo() {
  const s = s3State(); const vo = s.vo; const me = E; const { api, toast } = E.ctx; if (vo.busy || !E.canEdit) return;
  const text = vo.text.trim(); if (!text) return s3Say(vo, "पहले text लिखें", true);
  vo.busy = true; const go = $("#vo-go", E.root); if (go) go.disabled = true; s3Say(vo, "आवाज़ बन रही है… (CPU पर लंबे text में कुछ मिनट लग सकते हैं)");
  try {
    const r = await api("POST", "/voiceover", { text, speed: vo.speed, emotion: vo.emotion || "neutral", ...(vo.voice ? { voice: vo.voice } : {}) }); let item = null, fail = 0;
    for (let i = 0; i < 700 && !item; i++) {
      await s3sleep(2000); if (E !== me) return;
      let j; try { j = await api("GET", "/voiceover/" + r.job_id); fail = 0; } catch (e) { if (e.status === 404 || ++fail > 8) throw e; continue; }
      if (j.status === "failed") throw new Error(j.error || "आवाज़ नहीं बन पाई");
      if (j.status === "done") { item = j.item; break; }
      s3Say(vo, `🔊 आवाज़ बन रही है… ${j.seconds || 0}s`);
    }
    if (!item) throw new Error("बहुत देर लग रही है — Audio → Voice-over में बाद में देखें");
    item = await s3Fresh(item); if (E !== me) return;
    libAdd(item); s3Say(vo, "✓ audio lane पर लग गया"); toast("आवाज़ timeline पर जुड़ी");
  } catch (e) { if (E === me) s3Say(vo, e.message || "कुछ गड़बड़ हुई", true); }
  finally { if (E === me) { vo.busy = false; const g = $("#vo-go", E.root); if (g) g.disabled = false; } }
}
// AI voice-over / dubbing box (Audio tab). dubBox(dis) → HTML; dubBox(null, panel) → binds it.
function dubBox(dis, panel) {
  const { esc, api, toast } = E.ctx; const fx = E.rs.effects; const D = E.ctx.S.presets?.dub || { voices: [], langs: { hi: "हिन्दी", en: "English" }, modes: {} };
  const st = (E.dub = E.dub || { mode: E.montage ? "script" : "revoice", lang: E.p.language === "en" ? "en" : "hi", voice: "", speed: 1, script: "", desc: "", pitch: 0, lines: null, linesFor: "", edits: {} });
  if (E.montage) st.mode = "script";
  const tracks = E.p.assets.filter((a) => a.kind === "dub");
  const job = (E.p.jobs || []).filter((j) => j.kind === "dub").sort((a, b) => (b.created_at || "").localeCompare(a.created_at || ""))[0];
  const active = job && ["queued", "running"].includes(job.status);
  const progText = (j) => !j ? "" : j.status === "queued" ? "⏳ queue में — GPU worker (या TTS_LOCAL वाला CPU worker) का इंतज़ार" : j.status === "running" ? `🔄 ${j.progress || 0}% · ${j.message || "बन रहा है"}`
    : j.status === "failed" ? `⚠️ नहीं बना: ${(j.error || "").split("\n")[0].replace(/^[\w.]*(TTSMissing|ValueError|RuntimeError): /, "")}` : "";
  if (panel) {
    const box = $("#dub-box", panel); if (!box) return;
    const q = (s) => $(s, box);
    const keep = () => { st.mode = q("#dub-mode")?.value || st.mode; st.lang = q("#dub-lang")?.value || st.lang; st.voice = q("#dub-voice")?.value ?? st.voice; st.speed = +(q("#dub-speed")?.value || st.speed); st.script = q("#dub-script")?.value ?? st.script; st.desc = q("#dub-desc")?.value ?? st.desc; st.pitch = +(q("#dub-pitch")?.value ?? st.pitch); st.emotion = q("#dub-emo")?.value || st.emotion || "neutral";
      if (q("#el-stability")) st.el_settings = { stability: +q("#el-stability").value, similarity_boost: +q("#el-similarity").value, style: +q("#el-style").value, use_speaker_boost: q("#el-boost")?.checked !== false }; };
    const pt = q("#dub-pitch"); if (pt) pt.oninput = () => { keep(); q("#dub-pitch-v").textContent = (st.pitch > 0 ? "+" : "") + st.pitch; };
    const fxs = q("#dub-fixes"); if (fxs) fxs.onchange = () => { E.rs.tts_fixes = fxs.value; touch(); };
    const scr = q("#dub-script"); if (scr) scr.oninput = () => { keep(); const names = dubSpeakers(st.script); const box2 = q("#dub-cast"); if (box2 && names.join("|") !== (box2.dataset.names || "")) renderPanel(); };
    $$("[data-castv]", box).forEach((el) => (el.onchange = () => { const n = el.dataset.castv; E.rs.voice_cast = E.rs.voice_cast || {}; E.rs.voice_cast[n] = { ...(E.rs.voice_cast[n] || {}), voice: el.value }; touch(); }));
    $$("[data-castp]", box).forEach((el) => (el.onchange = () => { const n = el.dataset.castp; E.rs.voice_cast = E.rs.voice_cast || {}; E.rs.voice_cast[n] = { ...(E.rs.voice_cast[n] || {}), pitch: +el.value }; touch(); }));
    dubLinesBind(box, tracks);
    ["#dub-mode", "#dub-lang"].forEach((s) => { const el = q(s); if (el) el.onchange = () => { keep(); st.voice = ""; renderPanel(); }; });
    const voiceEl = q("#dub-voice"); if (voiceEl) voiceEl.onchange = () => { keep(); st.el_settings = null; renderPanel(); };
    const mv = q("#dub-myvoice"); if (mv) mv.onchange = () => { keep(); myVoiceUpload(mv); };
    ["#dub-script", "#dub-desc", "#dub-emo"].forEach((s) => { const el = q(s); if (el) el.oninput = el.onchange = keep; });
    ["#el-stability", "#el-similarity", "#el-style"].forEach((s) => { const el = q(s); if (el) el.oninput = () => { keep(); const ids = { "#el-stability": "el-stab-v", "#el-similarity": "el-sim-v", "#el-style": "el-style-v" }; const lbl = q("#" + ids[s]); if (lbl) lbl.textContent = (+el.value).toFixed(2); }; });
    const elBoost = q("#el-boost"); if (elBoost) elBoost.onchange = keep;
    const moodPresets = { "el-mood-neutral": { stability: 0.5, similarity_boost: 0.75, style: 0, use_speaker_boost: true },
      "el-mood-happy": { stability: 0.4, similarity_boost: 0.7, style: 0.5, use_speaker_boost: true },
      "el-mood-excited": { stability: 0.3, similarity_boost: 0.65, style: 0.8, use_speaker_boost: true },
      "el-mood-calm": { stability: 0.75, similarity_boost: 0.8, style: 0.1, use_speaker_boost: true },
      "el-mood-sad": { stability: 0.6, similarity_boost: 0.8, style: 0.4, use_speaker_boost: false },
      "el-mood-angry": { stability: 0.3, similarity_boost: 0.6, style: 0.9, use_speaker_boost: true },
      "el-mood-serious": { stability: 0.7, similarity_boost: 0.85, style: 0.15, use_speaker_boost: true },
      "el-mood-whisper": { stability: 0.8, similarity_boost: 0.9, style: 0.2, use_speaker_boost: false } };
    $$(".el-mood", box).forEach((b) => (b.onclick = () => { const p = moodPresets[b.id]; if (!p) return; st.el_settings = { ...p };
      const s = q("#el-stability"); if (s) { s.value = p.stability; q("#el-stab-v").textContent = p.stability.toFixed(2); }
      const sim = q("#el-similarity"); if (sim) { sim.value = p.similarity_boost; q("#el-sim-v").textContent = p.similarity_boost.toFixed(2); }
      const sty = q("#el-style"); if (sty) { sty.value = p.style; q("#el-style-v").textContent = p.style.toFixed(2); }
      const bst = q("#el-boost"); if (bst) bst.checked = p.use_speaker_boost;
      $$(".el-mood", box).forEach((x) => x.classList.toggle("primary", x === b)); }));
    // AI Script Generator: toggle forms
    const aiGen = q("#dub-ai-gen"); if (aiGen) aiGen.onclick = () => { const f = q("#dub-ai-form"); const fi = q("#dub-ai-improve-form"); if (f) { f.style.display = f.style.display === "none" ? "" : "none"; if (fi) fi.style.display = "none"; } };
    const aiImp = q("#dub-ai-improve"); if (aiImp) aiImp.onclick = () => { const f = q("#dub-ai-improve-form"); const fg = q("#dub-ai-form"); if (f) { f.style.display = f.style.display === "none" ? "" : "none"; if (fg) fg.style.display = "none"; } };
    const sgCancel = q("#sg-cancel"); if (sgCancel) sgCancel.onclick = () => { const f = q("#dub-ai-form"); if (f) f.style.display = "none"; };
    const simpCancel = q("#simp-cancel"); if (simpCancel) simpCancel.onclick = () => { const f = q("#dub-ai-improve-form"); if (f) f.style.display = "none"; };
    // Generate new script
    const sgGo = q("#sg-go"); if (sgGo) sgGo.onclick = async () => {
      const topic = q("#sg-topic")?.value?.trim(); if (!topic) return toast("पहले विषय लिखें");
      sgGo.disabled = true; sgGo.textContent = "✨ AI लिख रहा…"; const statusEl = q("#sg-status"); if (statusEl) statusEl.textContent = "AI script लिख रहा है…";
      try { const r = await api("POST", "/scriptgen/generate",
        { topic, style: q("#sg-style")?.value || "motivational", tone: q("#sg-tone")?.value || "conversational", format: q("#sg-dur")?.value || "short", seconds: q("#sg-secs")?.value ? +q("#sg-secs").value : null, audience: q("#sg-audience")?.value || "", language: st.lang || "hi" });
        const scr = r.script || r.narration || ""; if (scr) { st.script = scr; const ta = q("#dub-script"); if (ta) { ta.value = scr; ta.dispatchEvent(new Event("input")); } }
        if (r.title_options?.length) toast(`📝 titles: ${r.title_options.join(" · ")}`);
        const f = q("#dub-ai-form"); if (f) f.style.display = "none";
        if (statusEl) statusEl.textContent = "";
        toast(`✨ ${r.words || "?"} words · ${r.seconds || "?"}s · ${r.source === "llm" ? "AI" : "template"}`);
      } catch (er) { toast(er.message); if (statusEl) statusEl.textContent = ""; }
      sgGo.disabled = false; sgGo.textContent = "✨ लिखो"; };
    // Improve existing script
    const simpGo = q("#simp-go"); if (simpGo) simpGo.onclick = async () => {
      const scr = q("#dub-script")?.value || ""; if (scr.trim().length < 10) return toast("पहले script लिखें (कम से कम 10 अक्षर)");
      simpGo.disabled = true; simpGo.textContent = "सुधार रहा…";
      try { const r = await api("POST", "/scriptgen/improve", { script: scr, mode: q("#simp-mode")?.value || "improve", language: st.lang || "hi" });
        if (r.script) { const ta = q("#dub-script"); if (ta) { ta.value = r.script; ta.dispatchEvent(new Event("input")); st.script = r.script; } }
        if (r.error) toast(`⚠ ${r.error}`); else toast(`🔄 script ${q("#simp-mode")?.value || "improve"} हो गई`);
        const f = q("#dub-ai-improve-form"); if (f) f.style.display = "none";
      } catch (er) { toast(er.message); }
      simpGo.disabled = false; simpGo.textContent = "🔄 सुधारो"; };
    const sp = q("#dub-speed"); if (sp) sp.oninput = () => { keep(); q("#dub-speed-v").textContent = st.speed.toFixed(2) + "×"; };
    const go = q("#dub-go"); if (go) go.onclick = async () => {
      keep(); if (st.mode === "script" && st.script.trim().length < 3) return toast("पहले script लिखें");
      go.disabled = true; go.textContent = st.mode === "dub" ? "translate हो रहा…" : "भेज रहे…";
      try { await flush();
        const r = await api("POST", `/projects/${E.pid}/dub`, { mode: st.mode, language: st.mode === "revoice" ? null : st.lang, voice: st.voice || null, description: st.desc || null, speed: st.speed, pitch: st.pitch || 0, emotion: st.emotion || "neutral", script: st.mode === "script" ? st.script : "", ...(st.el_settings ? { elevenlabs_settings: st.el_settings } : {}) });
        if (r.missing_cast?.length) toast(`${r.missing_cast.join(", ")} के लिए आवाज़ नहीं चुनी — default आवाज़ लगेगी`);
        E.p.jobs = [{ ...r.job, status: "queued", created_at: new Date().toISOString() }, ...(E.p.jobs || [])];
        toast(`AI voice-over शुरू · ${r.lines} lines${r.translated?.length ? ` · “${r.translated[0].slice(0, 40)}…”` : ""}`); E.ctx.load().catch(() => {});
      } catch (er) { toast(er.message); }
      renderPanel(); };
    let audio = null;
    $$("[data-dubplay]", box).forEach((b) => (b.onclick = () => { const a = tracks.find((x) => x.id === b.dataset.dubplay); if (!a) return;
      if (audio && !audio.paused && audio.dataset.id === a.id) { audio.pause(); return; }
      if (audio) audio.pause(); audio = new Audio(a.url); audio.dataset.id = a.id; audio.play().catch((e) => toast(e.message)); }));
    $$("[data-dubdel]", box).forEach((b) => (b.onclick = async () => { if (!confirm("यह AI voice track हटाएँ?")) return;
      try { await api("DELETE", `/projects/${E.pid}/dub/${b.dataset.dubdel}`); E.p.assets = E.p.assets.filter((a) => a.id !== b.dataset.dubdel); if (fx.voice_track === b.dataset.dubdel) { fx.voice_track = "original"; touch(); } renderPanel(); } catch (er) { toast(er.message); } }));
    moVoiceBind(panel);
    const use = q("#dub-use"); if (use) use.onchange = () => { const v = use.value; fx.voice_track = v === "original" ? "original" : v.replace(/^both:/, ""); fx.voice_track_mode = v.startsWith("both:") ? "both" : "replace";
      touch(); renderPanel(); toast(v === "original" ? "मूल आवाज़ — render में यही" : `AI आवाज़ लगी — ${E.montage ? "Montage दोबारा बनाएँ" : "Render"} में सुनें`); };
    const un = q("#dub-under"); if (un) un.oninput = () => { fx.voice_track_under = +un.value; q("#dub-under-v").textContent = Math.round(fx.voice_track_under * 100) + "%"; touch(); };
    clearInterval(E.dubT);
    if (active) { const me = E; E.dubT = setInterval(() => { if (E !== me || E.tab !== "audio") return clearInterval(me.dubT);
      const j = (E.p.jobs || []).find((x) => x.id === job.id) || job; const el = $("#dub-prog", E.root); if (el) el.textContent = progText(j);
      if (!["queued", "running"].includes(j.status)) { clearInterval(E.dubT); if (!(document.activeElement && box.contains(document.activeElement))) renderPanel(); if (j.status === "done") toast("AI voice-over तैयार 🎙"); } }, 2000); }
    return;
  }
  const lang = st.mode === "revoice" ? (E.p.transcript?.language === "en" || E.p.language === "en" ? "en" : "hi") : st.lang;
  const voices = D.voices.filter((v) => v.lang === lang);
  const cur = fx.voice_track || "original"; const curVal = cur === "original" ? "original" : (fx.voice_track_mode === "both" && !E.montage ? "both:" : "") + cur;
  const vlabel = (a) => `${D.langs[a.label] || a.label} · ${a.meta?.voice?.label || ""} · ${fmt(a.meta?.duration || 0)}`;
  return `<div class="box audioctl" id="dub-box"><b>🗣 AI voice-over / dubbing</b>
    <p class="small muted">अपनी बात साफ़ AI आवाज़ में, हिन्दी↔English dub, या लिखी script से voice-over (faceless/montage)। Models commercial इस्तेमाल के लिए safe हैं (Indic Parler-TTS, Kokoro)।</p>
    <div class="irow">${field("क्या बनाना है", `<select id="dub-mode" ${dis}>${(E.montage ? ["script"] : ["revoice", "dub", "script"]).map((m) => `<option value="${m}" ${st.mode === m ? "selected" : ""}>${esc(D.modes[m] || m)}</option>`).join("")}</select>`)}
      ${field("भाषा", st.mode === "revoice" ? `<select disabled><option>${esc(D.langs[lang] || lang)} (transcript जैसी)</option></select>` : `<select id="dub-lang" ${dis}>${Object.entries(D.langs).map(([k, l]) => `<option value="${k}" ${st.lang === k ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`)}</div>
    ${field("आवाज़", `<select id="dub-voice" ${dis}>${voices.map((v) => `<option value="${v.id}" ${st.voice === v.id ? "selected" : ""}>${esc(v.label)}${v.cloud ? " ☁️" : ""}</option>`).join("")}</select>`)}
    ${st.voice === "fal_cb_myvoice" ? myVoiceBox(dis, "dub-myvoice") : ""}
    ${(() => { const sv = voices.find((v) => v.id === st.voice) || voices[0] || {}; if (sv.engine !== "elevenlabs") return ""; const es = st.el_settings || sv.elevenlabs_settings || {}; return `<div class="box" id="dub-el-controls" style="margin:6px 0;padding:8px 10px;border-left:3px solid var(--accent,#7c3aed)"><b class="small">⚡ ElevenLabs voice controls</b>
      <div class="irow">${field(`Stability <b id="el-stab-v">${(+(es.stability ?? 0.5)).toFixed(2)}</b>`, `<input type="range" id="el-stability" min="0" max="1" step="0.05" value="${es.stability ?? 0.5}" ${dis}>`)}</div>
      <div class="irow">${field(`Clarity + Similarity <b id="el-sim-v">${(+(es.similarity_boost ?? 0.75)).toFixed(2)}</b>`, `<input type="range" id="el-similarity" min="0" max="1" step="0.05" value="${es.similarity_boost ?? 0.75}" ${dis}>`)}</div>
      <div class="irow">${field(`Style exaggeration <b id="el-style-v">${(+(es.style ?? 0)).toFixed(2)}</b>`, `<input type="range" id="el-style" min="0" max="1" step="0.05" value="${es.style ?? 0}" ${dis}>`)}</div>
      <div class="irow">${field("Speaker boost", `<label style="display:flex;align-items:center;gap:6px"><input type="checkbox" id="el-boost" ${es.use_speaker_boost !== false ? "checked" : ""} ${dis}> On</label>`)}</div>
      <p class="small muted">Stability ↑ = consistent · Clarity ↑ = original voice जैसी · Style ↑ = expressive/emotional</p>
      <div style="margin-top:6px"><b class="small">🎭 Mood presets</b>
      <div class="irow" style="flex-wrap:wrap;gap:4px;margin-top:4px">${[["el-mood-neutral","😐 Neutral"],["el-mood-happy","😊 Happy"],["el-mood-excited","🤩 Excited"],["el-mood-calm","🧘 Calm"],["el-mood-sad","😢 Sad"],["el-mood-angry","😠 Angry"],["el-mood-serious","🎙 Serious"],["el-mood-whisper","🤫 Soft"]].map(([id,lb])=>`<button class="btn small quiet el-mood" id="${id}" ${dis}>${lb}</button>`).join("")}</div></div></div>`; })()}
    <div class="irow">${field(`speed <b id="dub-speed-v">${(+st.speed).toFixed(2)}×</b>`, `<input type="range" id="dub-speed" min="0.8" max="1.25" step="0.05" value="${st.speed}" ${dis}>`)}
      ${field(`pitch <b id="dub-pitch-v">${st.pitch > 0 ? "+" : ""}${st.pitch || 0}</b> semitone`, `<input type="range" id="dub-pitch" min="-6" max="6" step="1" value="${st.pitch || 0}" ${dis}>`)}
      ${field("भाव", `<select id="dub-emo" ${dis}>${EMOS.map(([k, l]) => `<option value="${k}" ${(st.emotion || "neutral") === k ? "selected" : ""}>${l}</option>`).join("")}</select>`)}</div>
    <p class="small muted">line में <code>*शब्द*</code> = ज़ोर (धीरे, ऊँचा) · <code>[pause 0.8]</code> = रुकना · <code>[खुश]</code> <code>[दुखी]</code> <code>[गुस्सा]</code> <code>[जोश]</code> … = भाव बदलना · script में <code>रोहित: …</code> = उस किरदार की आवाज़</p>
    ${dubCastHtml(st, voices, dis)}
    <details><summary class="small">उच्चारण सुधार (शब्द = कैसे बोले)</summary><textarea id="dub-fixes" rows="3" placeholder="Vividora = विविडोरा&#10;SEO = एस ई ओ" ${dis}>${esc(E.rs.tts_fixes || "")}</textarea></details>
    <details><summary class="small">अपनी आवाज़ का description (English में, Parler)</summary><input id="dub-desc" value="${esc(st.desc)}" placeholder="Rohit speaks with a deep, confident, warm tone at a moderate pace, very clear audio" ${dis}></details>
    ${st.mode === "script" ? `<div class="box" style="margin:6px 0;padding:8px 10px;border-left:3px solid var(--success,#22c55e)"><div class="row between"><b class="small">✨ AI Script Generator</b><div class="irow" style="gap:4px"><button class="btn small" id="dub-ai-gen" ${dis} title="AI से नई script लिखवाएँ">✨ AI Script लिखो</button><button class="btn small quiet" id="dub-ai-improve" ${dis} title="मौजूदा script सुधारें">🔄 सुधारो</button></div></div>
      <div id="dub-ai-form" style="display:none"><div class="irow" style="margin-top:4px"><input id="sg-topic" placeholder="विषय लिखें — जैसे: कम्प्यूटर कैसे काम करता है" style="flex:1" ${dis}></div>
      <div class="irow" style="gap:4px;margin-top:4px"><select id="sg-style" ${dis}><option value="motivational">मोटिवेशन</option><option value="educational">शिक्षा</option><option value="story">कहानी</option><option value="tutorial">ट्यूटोरियल</option><option value="explainer">Explainer</option><option value="listicle">Listicle</option><option value="product_review">रिव्यू</option><option value="podcast_intro">Podcast Intro</option><option value="news">समाचार</option><option value="comparison">Comparison</option></select>
      <select id="sg-tone" ${dis}><option value="conversational">बातचीत</option><option value="inspirational">प्रेरक</option><option value="professional">प्रोफ़ेशनल</option><option value="casual">कैज़ुअल</option><option value="dramatic">नाटकीय</option><option value="humorous">हँसमुख</option></select></div>
      <div class="irow" style="gap:4px;margin-top:4px"><select id="sg-dur" ${dis}><option value="short">Short (30-60s)</option><option value="long">Long (6-12 min)</option><option value="montage">Montage (20-40s)</option></select>
      <input id="sg-secs" type="number" min="15" max="900" placeholder="seconds" style="width:80px" title="कितने seconds का" ${dis}>
      <input id="sg-audience" placeholder="audience (optional)" style="flex:1" ${dis}>
      <button class="btn small primary" id="sg-go" ${dis}>✨ लिखो</button><button class="btn small quiet" id="sg-cancel" ${dis}>✕</button></div></div>
      <div id="dub-ai-improve-form" style="display:none"><div class="irow" style="gap:4px;margin-top:4px"><select id="simp-mode" ${dis}><option value="improve">✨ बेहतर बनाओ</option><option value="rewrite">🔄 पूरी तरह बदलो</option><option value="shorten">✂ छोटा करो</option><option value="expand">📝 बड़ा करो</option></select>
      <button class="btn small primary" id="simp-go" ${dis}>🔄 सुधारो</button><button class="btn small quiet" id="simp-cancel" ${dis}>✕</button></div></div>
      <p class="small muted" id="sg-status"></p></div>
    ${field("Script", `<textarea id="dub-script" rows="6" placeholder="यहाँ script लिखें या paste करें… (खाली line = नया paragraph, थोड़ा लंबा रुकना)" ${dis}>${esc(st.script)}</textarea>`)}` : ""}
    ${st.mode === "dub" ? `<p class="small muted">transcript एक ही AI call में translate होता है (server में GEMINI_API_KEY चाहिए), फिर हर line अपनी जगह fit होती है।</p>` : ""}
    <div class="irow"><button class="btn small primary" id="dub-go" ${dis || (active ? "disabled" : "")}>🎙 बनाएँ</button><span class="small muted grow" id="dub-prog">${esc(progText(job))}</span></div>
    ${tracks.length ? `<ul class="plist">${tracks.map((a) => `<li><button class="ibtn" data-dubplay="${a.id}" title="सुनें">${ICON.play}</button><span class="grow small">${esc(vlabel(a))}${a.meta?.mode ? ` <span class="muted">· ${esc(D.modes[a.meta.mode] || a.meta.mode)}</span>` : ""}</span>${E.canEdit ? `<button class="btn small quiet" data-dublines="${a.id}" title="हर line देखें, बदलें, फिर बोलें">✏ lines</button><button class="ibtn" data-dubdel="${a.id}" title="हटाएँ">${ICON.trash}</button>` : ""}</li>`).join("")}</ul>${dubLinesHtml(st, tracks, voices, active)}` : ""}
    ${field("इसे इस्तेमाल करें (render की आवाज़)", `<select id="dub-use" ${dis}><option value="original" ${curVal === "original" ? "selected" : ""}>${E.montage ? "कोई voice-over नहीं (सिर्फ़ music)" : "मूल आवाज़ (original)"}</option>${tracks.map((a) => `<option value="${a.id}" ${curVal === a.id ? "selected" : ""}>🗣 ${esc(vlabel(a))}</option>${E.montage ? "" : `<option value="both:${a.id}" ${curVal === "both:" + a.id ? "selected" : ""}>दोनों: ${esc(D.langs[a.label] || a.label)} AI + original धीमी</option>`}`).join("")}${E.montage ? moVoiceClips().map((x) => `<option value="lib:${x.id}" ${curVal === "lib:" + x.id ? "selected" : ""}>🎙 मेरी recording: ${esc(x.name.slice(0, 40))}</option>`).join("") : ""}</select>`)}
    ${E.montage ? moVoiceHtml(dis, cur) : ""}
    ${curVal.startsWith("both:") ? field(`original कितनी <b id="dub-under-v">${Math.round((fx.voice_track_under ?? 0.25) * 100)}%</b>`, `<input type="range" id="dub-under" min="0" max="0.8" step="0.05" value="${fx.voice_track_under ?? 0.25}" ${dis}>`) : ""}
    ${cur !== "original" ? `<p class="small muted">captions अब AI आवाज़ के शब्दों से बनेंगे। कट/speed बदलें तो dub दोबारा बनाएँ।</p>` : ""}</div>`;
}
// dialogue scripts: `नाम: …` lines → a voice per character (settings.render.voice_cast)
function dubSpeakers(script) {
  const seen = [];
  for (const line of String(script || "").split("\n")) {
    const m = line.match(/^\s*(?:\[([^\]\n]{1,40})\]|([^:\n\[\]]{1,40}):)\s+(?=\S)/);
    if (!m) continue; const n = (m[1] || m[2] || "").trim(); const rest = line.slice(m[0].length).trim();
    if (!rest || n.split(/\s+/).length > 3 || ["http", "https", "note", "नोट"].includes(n.toLowerCase())) continue;
    if (!seen.includes(n)) seen.push(n);
  }
  return seen;
}
function dubCastHtml(st, voices, dis) {
  const { esc } = E.ctx; if (st.mode !== "script") return "";
  const names = dubSpeakers(st.script); const cast = E.rs.voice_cast || {};
  if (!names.length) return `<div id="dub-cast" data-names=""></div>`;
  return `<div id="dub-cast" class="box" data-names="${esc(names.join("|"))}"><b>🎭 किरदार (${names.length})</b>
    ${names.map((n) => `<div class="irow"><span class="small" style="min-width:90px"><b>${esc(n)}</b></span><select data-castv="${esc(n)}" ${dis}><option value="">(मुख्य आवाज़)</option>${voices.map((v) => `<option value="${v.id}" ${cast[n]?.voice === v.id ? "selected" : ""}>${esc(v.label)}</option>`).join("")}</select>
      <select data-castp="${esc(n)}" title="pitch" ${dis}>${[-4, -2, 0, 2, 4].map((x) => `<option value="${x}" ${(cast[n]?.pitch || 0) === x ? "selected" : ""}>${x > 0 ? "+" : ""}${x} st</option>`).join("")}</select></div>`).join("")}</div>`;
}
// per-line panel of a finished voice track: edit words / pitch / pause / voice, "फिर बोलो" one line, A/B raw vs processed
function dubLinesHtml(st, tracks, voices, active) {
  const { esc } = E.ctx; const a = tracks.find((x) => x.id === st.linesFor); if (!a) return "";
  if (!st.lines || st.lines.for !== a.id) return `<div class="box" id="dub-lines"><span class="small muted">lines आ रही हैं…</span></div>`;
  const L = st.lines; const ed = st.edits; const n = Object.keys(ed).length;
  return `<div class="box" id="dub-lines"><div class="row between"><b>✏ lines · ${esc(a.meta?.voice?.label || "")}${L.cached ? ` <span class="small muted">· ${L.cached} cache से</span>` : ""}</b><button class="ibtn" id="dub-lines-x">✕</button></div>
    <p class="small muted">शब्द बदलें, pitch/रुकना चुनें, या 🔁 से वही line नई take में — बाकी lines दोबारा नहीं बनतीं (cache)। ▶ = सुनें, A/B = असली vs processed</p>
    <ul class="plist caps">${L.segments.map((sg) => { const e = ed[sg.i] || {}; return `<li data-dl="${sg.i}" style="flex-wrap:wrap"><span class="small muted" style="min-width:52px">${fmt(sg.start)}</span>
      <button class="ibtn" data-dlplay="${sg.i}" title="सुनें">${ICON.play}</button>
      <input value="${esc(e.text ?? sg.text)}" data-dltext="${sg.i}" style="flex:1 1 220px" ${E.canEdit ? "" : "disabled"}>
      ${sg.speaker ? `<span class="tag">${esc(sg.speaker)}</span>` : ""}
      <select data-dlpitch="${sg.i}" title="pitch" style="width:64px">${[-4, -2, 0, 2, 4].map((x) => `<option value="${x}" ${(e.pitch ?? sg.pitch ?? 0) === x ? "selected" : ""}>${x > 0 ? "+" : ""}${x}</option>`).join("")}</select>
      ${L.mode === "script" ? `<input type="number" data-dlpause="${sg.i}" value="${e.pause ?? sg.pause ?? 0.3}" min="0" max="5" step="0.1" title="बाद में रुकना (s)" style="width:62px">` : ""}
      <select data-dlvoice="${sg.i}" title="इस line की आवाज़" style="width:110px"><option value="">(वही)</option>${voices.map((v) => `<option value="${v.id}" ${(e.voice ?? sg.voice?.id) === v.id ? "selected" : ""}>${esc(v.label.split(" — ")[0])}</option>`).join("")}</select>
      <button class="btn small ${e.redo ? "primary" : "quiet"}" data-dlredo="${sg.i}" title="यही line नई take में">🔁</button>
      <button class="btn small quiet" data-dlab="${sg.i}" title="A/B: असली आवाज़ vs enhancement के साथ">A/B</button></li>`; }).join("")}</ul>
    <div class="row between"><span class="small muted">${n ? `${n} line बदली` : "कोई बदलाव नहीं"}</span><button class="btn small primary" id="dub-lines-go" ${E.canEdit && n && !active ? "" : "disabled"}>🎙 बदली lines फिर बनाएँ</button></div></div>`;
}
function dubLinesBind(box, tracks) {
  const st = E.dub; const { api, toast } = E.ctx; const q = (s) => $(s, box);
  $$("[data-dublines]", box).forEach((b) => (b.onclick = async () => { const id = b.dataset.dublines; st.linesFor = st.linesFor === id ? "" : id; st.edits = {}; st.lines = null; renderPanel();
    if (!st.linesFor) return; try { const r = await api("GET", `/projects/${E.pid}/dub/${id}/lines`); st.lines = { ...r, for: id }; } catch (e) { toast(e.message); st.linesFor = ""; } renderPanel(); }));
  const x = q("#dub-lines-x"); if (x) x.onclick = () => { st.linesFor = ""; st.lines = null; st.edits = {}; renderPanel(); };
  const L = st.lines; if (!L || !q("#dub-lines")) return;
  const seg = (i) => L.segments.find((s) => s.i === +i);
  const edit = (i, k, v) => { const sg = seg(i); const e = st.edits[i] || {}; const same = k === "text" ? v === sg.text : k === "pitch" ? v === (sg.pitch ?? 0) : k === "pause" ? v === (sg.pause ?? 0.3) : k === "voice" ? v === (sg.voice?.id || "") : false;
    if (same) delete e[k]; else e[k] = v; if (Object.keys(e).length) st.edits[i] = e; else delete st.edits[i];
    const n = Object.keys(st.edits).length; const go = q("#dub-lines-go"); if (go) go.disabled = !n; const lbl = go?.previousElementSibling; if (lbl) lbl.textContent = n ? `${n} line बदली` : "कोई बदलाव नहीं"; };
  $$("[data-dltext]", box).forEach((el) => (el.onchange = () => edit(el.dataset.dltext, "text", el.value.trim())));
  $$("[data-dlpitch]", box).forEach((el) => (el.onchange = () => edit(el.dataset.dlpitch, "pitch", +el.value)));
  $$("[data-dlpause]", box).forEach((el) => (el.onchange = () => edit(el.dataset.dlpause, "pause", +el.value)));
  $$("[data-dlvoice]", box).forEach((el) => (el.onchange = () => edit(el.dataset.dlvoice, "voice", el.value)));
  $$("[data-dlredo]", box).forEach((el) => (el.onclick = () => { const i = el.dataset.dlredo; const e = st.edits[i] || {}; if (e.redo) delete e.redo; else e.redo = true; if (Object.keys(e).length) st.edits[i] = e; else delete st.edits[i]; el.classList.toggle("primary", !!e.redo); el.classList.toggle("quiet", !e.redo);
    const n = Object.keys(st.edits).length; const go = q("#dub-lines-go"); if (go) go.disabled = !n; }));
  let au = null; const a = tracks.find((x) => x.id === st.linesFor);
  $$("[data-dlplay]", box).forEach((el) => (el.onclick = () => { const sg = seg(el.dataset.dlplay); if (!sg || !a) return; if (au) au.pause(); au = new Audio(a.url); au.currentTime = sg.start; au.play().catch((e) => toast(e.message));
    const stopAt = sg.end + 0.05; au.ontimeupdate = () => { if (au.currentTime >= stopAt) au.pause(); }; }));
  $$("[data-dlab]", box).forEach((el) => (el.onclick = async () => { const sg = seg(el.dataset.dlab); if (!sg || !a) return; el.disabled = true; el.textContent = "…";
    try { const secs = Math.max(3, Math.min(20, sg.end - sg.start + 0.3)); const [pr, rw] = await Promise.all([true, false].map((raw) => fetch(`/api/projects/${E.pid}/audio-preview`, { method: "POST", headers: { "content-type": "application/json", authorization: "Bearer " + E.ctx.S.token }, body: JSON.stringify({ t: sg.start, seconds: secs, raw, src: "dub:" + a.id }) }).then((r) => { if (!r.ok) throw new Error("preview नहीं बना"); return r.blob(); })));
      if (au) au.pause(); let isRaw = true; au = new Audio(URL.createObjectURL(pr)); au.play(); el.textContent = "A ↔ B"; el.disabled = false;
      el.onclick = () => { const t = au.currentTime; au.pause(); isRaw = !isRaw; au = new Audio(URL.createObjectURL(isRaw ? pr : rw)); au.currentTime = t; au.play(); el.textContent = isRaw ? "A (असली)" : "B (processed)"; };
    } catch (e) { toast(e.message); el.textContent = "A/B"; el.disabled = false; } }));
  const go = q("#dub-lines-go"); if (go) go.onclick = async () => { if (!a) return; go.disabled = true; go.textContent = "भेज रहे…";
    const edits = Object.entries(st.edits).map(([i, e]) => ({ i: +i, ...e }));
    try { await flush(); const r = await api("POST", `/projects/${E.pid}/dub/${a.id}/lines`, { edits }); E.p.jobs = [{ ...r.job, status: "queued", created_at: new Date().toISOString() }, ...(E.p.jobs || [])]; toast(`${r.changed} line फिर बन रही है — बाकी cache से`); st.edits = {}; E.ctx.load().catch(() => {}); }
    catch (e) { toast(e.message); } renderPanel(); };
}
// Audio tab: music filters (mood / genre / BPM / length / commercial / ★) — tags come from engine/musictag (guessed, editable)
function musicFilterHtml(MF, fx) {
  const { esc } = E.ctx; const V = E.musicVocab || { moods: [], genres: [] };
  const lib = (E.lib || []).filter((x) => x.kind === "music"); const un = lib.filter((x) => !x.meta?.analysed).length;
  const mood = fx.music?.mood || E.rs.theme_music_mood || "";
  return `<div class="box" id="mfilt"><div class="row between"><b>🎵 Filter</b><span class="small muted">${un ? `${un} गाने अभी tag नहीं हुए…` : "tags अनुमानित हैं — बदल सकते हैं"}</span></div>
    <div class="irow"><select data-mf="mood" title="mood"><option value="">mood: सब</option>${V.moods.map((m) => `<option value="${m}" ${MF.mood === m ? "selected" : ""}>${m}</option>`).join("")}</select>
      <select data-mf="genre" title="genre"><option value="">genre: सब</option>${V.genres.map((m) => `<option value="${m}" ${MF.genre === m ? "selected" : ""}>${m}</option>`).join("")}</select>
      <select data-mf="bpm" title="BPM"><option value="">BPM: सब</option>${[["0-85", "धीमा <85"], ["85-115", "मध्यम 85–115"], ["115-999", "तेज़ >115"]].map(([v, l]) => `<option value="${v}" ${(MF.bpmMin || MF.bpmMax) && `${MF.bpmMin}-${MF.bpmMax || 999}` === v ? "selected" : ""}>${l}</option>`).join("")}</select>
      <select data-mf="dur" title="लंबाई"><option value="0">लंबाई: सब</option>${[[35, "≤30 s"], [65, "≤60 s"], [185, "≤3 min"]].map(([v, l]) => `<option value="${v}" ${MF.dur === v ? "selected" : ""}>${l}</option>`).join("")}</select></div>
    <div class="irow"><label class="chk small"><input type="checkbox" data-mf="comm" ${MF.comm ? "checked" : ""}> सिर्फ़ commercial-safe</label><label class="chk small"><input type="checkbox" data-mf="fav" ${MF.fav ? "checked" : ""}> ★ पसंदीदा</label>
      ${mood ? `<button class="btn small quiet" id="mf-theme" title="theme / music mood: ${esc(mood)}">theme के mood से (${esc(mood)})</button>` : ""}${MF.mood || MF.genre || MF.bpmMin || MF.bpmMax || MF.dur || MF.comm || MF.fav ? `<button class="btn small quiet" id="mf-clear">✕ साफ़</button>` : ""}</div></div>`;
}
function musicFilterBind(panel) {
  const box = $("#mfilt", panel); if (!box) return; const { api } = E.ctx; const MF = E.libMF;
  if (!E.musicVocab) api("GET", "/library/music-filters").then((r) => { E.musicVocab = { moods: r.moods, genres: r.genres }; E.musicComm = r.commercial; if (E.libKind === "music") renderPanel(); }).catch(() => {});
  const lib = (E.lib || []).filter((x) => x.kind === "music");
  if (lib.some((x) => !x.meta?.analysed) && !E.musicTagging) { E.musicTagging = true;
    api("POST", "/library/analyze-music", {}).then((r) => { for (const d of r.analysed || []) { const x = libItem(d.id); if (x) x.meta = { ...(x.meta || {}), bpm: d.bpm, moods: d.moods, genres: d.genres, analysed: d.analysed }; } E.musicTagging = false; if (E.libKind === "music") renderPanel(); }).catch(() => { E.musicTagging = false; }); }
  $$("[data-mf]", box).forEach((el) => (el.onchange = () => { const k = el.dataset.mf;
    if (k === "bpm") { const [a, b] = (el.value || "0-0").split("-").map(Number); MF.bpmMin = a || 0; MF.bpmMax = b === 999 ? 0 : (b || 0); }
    else if (k === "dur") MF.dur = +el.value; else if (k === "comm" || k === "fav") MF[k] = el.checked; else MF[k] = el.value; renderPanel(); }));
  const th = $("#mf-theme", box); if (th) th.onclick = () => { MF.mood = (E.rs.effects.music?.mood || E.rs.theme_music_mood || "").split(/[ ,]/)[0]; renderPanel(); };
  const cl = $("#mf-clear", box); if (cl) cl.onclick = () => { Object.assign(MF, { mood: "", genre: "", bpmMin: 0, bpmMax: 0, dur: 0, comm: false, fav: false }); renderPanel(); };
}
// Theme Analyzer: a reference video (library clip or this project's video) → measured numbers + an editable theme "इस video जैसा"
function refAnalyzerHtml() {
  const { esc } = E.ctx; const R = E.refAn || {}; const vids = (E.lib || []).filter((x) => x.kind === "broll");
  const m = R.res?.measured, g = R.res?.guessed;
  const row = (k, v, tag) => `<div class="ikv"><span>${k}</span><b>${v ?? "—"}</b><span class="tag ${tag === "measured" ? "manual" : "filler"}" title="${tag === "measured" ? "file से मापा" : "अनुमान"}">${tag === "measured" ? "मापा" : "अनुमान"}</span></div>`;
  return `<div class="box" id="refan"><div class="row between"><b>🔍 Theme Analyzer</b><span class="small muted">reference video → उसके जैसी settings</span></div>
    <p class="small muted">सिर्फ़ numbers लिए जाते हैं (cut की रफ़्तार, रंग, motion, music का tempo) — video का कुछ copy नहीं होता। Captions/text style नहीं पढ़ी जाती (OCR नहीं है)।</p>
    <div class="irow"><select id="refan-src" style="flex:1"><option value="">इस project की video</option>${vids.map((v) => `<option value="${v.id}" ${R.src === v.id ? "selected" : ""}>library: ${esc(v.name)}</option>`).join("")}</select>
      <button class="btn small primary" id="refan-go" ${R.busy || !E.canEdit ? "disabled" : ""}>${R.busy ? "देख रहे…" : "जाँचें"}</button></div>
    ${m ? `<div style="margin-top:.4rem">${row("cuts / minute", m.cuts_per_minute, "measured")}${row("औसत shot", m.avg_shot + " s", "measured")}${row("motion", Math.round((m.motion || 0) * 100) + "%", "measured")}
      ${m.picture?.saturation != null ? row("रंग (sat / warmth)", `${Math.round(m.picture.saturation * 100)}% / ${(m.picture.warmth >= 0 ? "+" : "") + m.picture.warmth}`, "measured") : ""}
      ${m.music ? row("music", `${Math.round(m.music.bpm || 0)} BPM · energy ${Math.round((m.music.energy || 0) * 100)}%`, "measured") : row("music", "audio नहीं", "measured")}
      ${row("pace", g.pace, "guessed")}${row("look", g.grade_preset || "neutral", "guessed")}${row("music mood", g.music_mood || "—", "guessed")}${row("effects", g.effects_level, "guessed")}${row("transition", g.transition, "guessed")}
      <div class="irow" style="margin-top:.4rem"><input id="refan-name" value="${esc(R.name || "इस video जैसा")}" style="flex:1"><button class="btn small primary" id="refan-save" ${E.canEdit ? "" : "disabled"}>theme की तरह save</button><button class="btn small" id="refan-apply" ${E.canEdit ? "" : "disabled"}>अभी लगाएँ</button></div>
      <p class="small muted">save के बाद 🎨 Theme में मिलेगा — वहाँ हर हिस्सा बदल सकते हैं।</p></div>` : R.err ? `<p class="small" style="color:var(--rose)">${esc(R.err)}</p>` : ""}</div>`;
}
function refAnalyzerBind(panel) {
  const box = $("#refan", panel); if (!box) return; const { api, toast } = E.ctx; const R = (E.refAn = E.refAn || {});
  const src = $("#refan-src", box); if (src) src.onchange = () => { R.src = src.value; };
  const go = $("#refan-go", box); if (go) go.onclick = async () => { R.busy = true; R.err = ""; renderPanel();
    try { R.res = await api("POST", `/projects/${E.pid}/analyze-ref`, R.src ? { library_id: R.src } : {}); } catch (e) { R.err = e.message; R.res = null; }
    R.busy = false; renderPanel(); };
  const sv = $("#refan-save", box); if (sv) sv.onclick = async () => { const name = $("#refan-name", box).value.trim() || "इस video जैसा"; R.name = name;
    try { const r = await api("POST", "/themes", { name, theme: R.res.theme }); toast(`theme «${name}» save हुआ — 🎨 Theme में देखें`); E.themes = null; if (r.theme) R.saved = r.theme.id; } catch (e) { toast(e.message); } };
  const ap = $("#refan-apply", box); if (ap) ap.onclick = async () => { ap.disabled = true;
    try { const name = $("#refan-name", box).value.trim() || "इस video जैसा"; const r = await api("POST", "/themes", { name, theme: R.res.theme }); const tid = r.theme?.id; if (!tid) throw new Error("theme save नहीं हुआ");
      await flush(); await api("POST", `/projects/${E.pid}/theme`, { id: tid }); toast("theme लगा — settings बदल गईं"); await E.ctx.load(); E.ctx.render(); }
    catch (e) { toast(e.message); ap.disabled = false; } };
}
function showHooks() {
  const box = $("#hk-body", E.root); const h = E.hk; if (!box || !h) return; const { esc } = E.ctx; const col = h.score >= 75 ? "#46a758" : h.score >= 50 ? "#f2b33d" : "#e5484d";
  box.innerHTML = `<div class="row" style="gap:.6rem;align-items:center"><span class="hkscore" style="border-color:${col};color:${col}">${h.score}</span><span>${h.platform === "long" ? "पहले 8s (long video)" : "पहले 3s (Shorts/Reels)"} · पहला शब्द ${h.first_word_at ?? "—"}s पर</span></div>
    ${h.reasons.map((r) => `<div>✅ ${esc(r)}</div>`).join("")}${h.fixes.map((r) => `<div>⚠️ ${esc(r)}</div>`).join("")}
    <h4 style="margin:.5rem 0 .2rem">Hook options</h4>${(h.options || []).map((o, i) => `<div class="hkopt"><b>${esc(o.heading)}</b><span class="muted">बोलें: “${esc(o.say)}” · ${esc(o.type || "")}${o.source === "ai" ? " · AI" : ""}</span>
      <span class="row" style="gap:.3rem"><button class="btn small" data-hkuse="${i}" ${E.canEdit ? "" : "disabled"}>heading लगाएँ</button><button class="btn small quiet" data-hkcopy="${i}">line copy</button></span></div>`).join("") || "<div>transcript से option नहीं बने</div>"}`;
  $$("[data-hkuse]", box).forEach((b) => (b.onclick = () => { E.rs.hook.text = h.options[+b.dataset.hkuse].heading; E.rs.hook.seconds = E.rs.hook.seconds || 3; touch(); seek(0); renderOverlay(); E.ctx.toast("Hook heading लगी"); }));
  $$("[data-hkcopy]", box).forEach((b) => (b.onclick = () => { navigator.clipboard?.writeText(h.options[+b.dataset.hkcopy].say); E.ctx.toast("copy हुआ — teleprompter में paste करके दोबारा record करें"); }));
}
function textGallery(dis) {
  const { esc } = E.ctx; const T = E.ctx.S.presets?.textfx; if (!T) return `<p class="small muted">लोड हो रहा…</p>`;
  const cat = E.tCat || "", lang = E.tLang || "", q = (E.tQ || "").toLowerCase();
  const list = T.templates.filter((x) => (!cat || x.cat === cat) && (!lang || x.lang === lang) && (!q || (x.text + " " + x.label).toLowerCase().includes(q)));
  return `<div class="irow"><button class="btn small primary" id="t-blank" ${dis}>+ खाली text</button><input id="t-q" class="grow" placeholder="खोजें…" value="${esc(E.tQ || "")}"></div>
    <div class="chips"><button class="${!lang ? "on" : ""}" data-tlang="">सब</button><button class="${lang === "hi" ? "on" : ""}" data-tlang="hi">हिंदी</button><button class="${lang === "en" ? "on" : ""}" data-tlang="en">English</button></div>
    <div class="chips">${[["", "सब"], ...Object.entries(T.template_cats)].map(([k, l]) => `<button class="${cat === k ? "on" : ""}" data-tcat="${k}">${esc(l)}</button>`).join("")}</div>
    <p class="small muted">${list.length} templates · क्लिक = playhead पर जुड़ेगा · animation बाद में बदलें</p>
    <div class="tplgrid">${list.map((x) => { const st = { ...x.style, size: Math.min(0.11, Math.max(0.05, (x.style.size || 0.075) * (x.text.length > 16 ? 0.62 : x.text.length > 9 ? 0.85 : 1.1))) };
      const subLine = x.subtitle ? `<span style="display:block;font-size:${(Math.max(8, (st.size || 0.075) * 300 * (st.subtitle_size_ratio || 0.7))).toFixed(0)}px;color:${st.subtitle_color || "#BBB"};font-weight:400;margin-top:1px">${esc(x.subtitle)}</span>` : "";
      return `<button class="tpl" data-tpl="${x.id}" ${dis} title="${esc(x.label)} · ${esc(T.anim_in[x.anim_in]?.label || "")} → ${esc(T.anim_out[x.anim_out]?.label || "")}"><span class="tplv"><span style="${TFX.textStyle(st, 300)}color:${st.color || "#fff"};display:inline-block;max-width:100%;line-height:1.15;transform:rotate(${-(st.rotate || 0)}deg)">${esc(x.text.split("|")[0])}${subLine}</span></span><small>${esc(x.label)}${x.anim_loop !== "none" ? " · ∞" : ""}</small></button>`; }).join("")}</div>`;
}
function addTemplate(id) {
  if (!E.canEdit) return; const T = E.ctx.S.presets?.textfx; const fx = E.rs.effects; const st = +outOf(E.t).toFixed(2);
  const x = id ? T.templates.find((t) => t.id === id) : null;
  const ti = { _id: uid(), start: st, end: +Math.min(outDur(), st + 3).toFixed(2), track: 0,
    ...(x ? x.style : { pos: "center", size: 0.075, color: "#FFFFFF", font: "Poppins", outline: "#000000", outline_w: 0.006 }),
    text: x ? x.text : "अपना text", anim_in: x ? x.anim_in : "pop", anim_out: x ? x.anim_out : "fade", anim_loop: x ? x.anim_loop : "none", template: id || "",
    ...(x?.subtitle ? { subtitle: x.subtitle } : {}), ...(x?.cat ? { cat: x.cat } : {}) };
  fx.titles.push(ti); touch(); select({ type: "title", id: ti._id }); renderPanel();
  setTimeout(() => { const ta = $('#inspector [data-k="text"]', E.root); if (ta) { ta.focus(); ta.select(); } }, 40);
}
function animSelect(kind, value, dis) {
  const T = E.ctx.S.presets?.textfx; const table = T?.[kind] || {}; const { esc } = E.ctx; const groups = {};
  for (const [k, a] of Object.entries(table)) (groups[a.cat] = groups[a.cat] || []).push([k, a]);
  return `<select data-k="${kind}" ${dis}>${Object.entries(groups).map(([c, arr]) => `<optgroup label="${esc(T.anim_cats[c] || c)}">${arr.map(([k, a]) => `<option value="${k}" ${value === k ? "selected" : ""}>${esc(a.label)}</option>`).join("")}</optgroup>`).join("")}</select>`;
}
function titleInspector(it, dis) {
  const { esc } = E.ctx; const ti = TFX.normalize(it); Object.assign(it, { anim_in: ti.anim_in, anim_out: ti.anim_out, anim_loop: ti.anim_loop }); delete it.anim;
  const fonts = E.ctx.S.presets?.fonts || []; const on = { _outline: (it.outline_w ?? 0) > 0 && !!it.outline, _shadow: !!it.shadow }; const chk = (k, l) => `<label class="chk small"><input type="checkbox" data-k="${k}" ${(k in on ? on[k] : it[k]) ? "checked" : ""} ${dis}> ${l}</label>`;
  const rng = (k, l, min, max, step, def) => field(`${l} <b>${(+(it[k] ?? def)).toFixed(step < 0.01 ? 3 : step < 1 ? 2 : 0)}</b>`, `<input type="range" data-k="${k}" min="${min}" max="${max}" step="${step}" value="${it[k] ?? def}" ${dis}>`);
  const isLT = (it.template || "").includes("lt_") || (it.cat || "") === "lower_third";
  return `<h3>Text</h3>${field(isLT ? "नाम / Name" : "लिखें ( | से नई लाइन )", `<textarea data-k="text" rows="2" ${dis}>${esc(it.text)}</textarea>`)}
    ${isLT || it.subtitle != null ? field("पद / Title (subtitle)", `<input data-k="subtitle" value="${esc(it.subtitle || "")}" placeholder="जैसे: Director, CEO" ${dis}>`) : ""}
    <div class="irow">${field("शुरू", num("start", it.start, 0.1, 0))}${field("ख़त्म", num("end", it.end, 0.1, 0))}${field("track", num("track", it.track || 0, 1, 0, 9))}</div>
    <details open class="insp"><summary>Style</summary>
      <div class="irow">${field("font", `<select data-k="font" ${dis}><option value="">Poppins</option>${fonts.map((f) => `<option ${it.font === f ? "selected" : ""}>${f}</option>`).join("")}</select>`)}${rng("size", "आकार", 0.025, 0.25, 0.005, 0.075)}</div>
      <div class="irow">${field("रंग", `<input type="color" data-k="color" value="${it.color || "#ffffff"}" ${dis}>`)}<label class="chk small"><input type="checkbox" data-k="_bold" ${it.bold === false ? "" : "checked"} ${dis}> <b>Bold</b></label>${chk("italic", "<i>Italic</i>")}${chk("underline", "<u>U</u>")}</div>
      <div class="irow">${field("align", `<select data-k="align" ${dis}>${[["", "बीच"], ["left", "बाएँ"], ["right", "दाएँ"]].map(([v, l]) => `<option value="${v}" ${(it.align || "") === v ? "selected" : ""}>${l}</option>`).join("")}</select>`)}${rng("spacing", "अक्षर दूरी", -0.005, 0.04, 0.001, 0)}</div>
      <div class="irow">${chk("_outline", "Outline")}${field("", `<input type="color" data-k="outline" value="${it.outline || "#000000"}" ${dis}>`)}${rng("outline_w", "मोटाई", 0, 0.03, 0.001, 0.006)}</div>
      <div class="irow">${chk("_shadow", "Shadow")}${field("", `<input type="color" data-k="shadow" value="${it.shadow || "#000000"}" ${dis}>`)}${rng("shadow_d", "दूरी", 0, 0.03, 0.001, 0.004)}</div>
      <div class="irow">${chk("box", "Box / background")}${field("", `<input type="color" data-k="box_color" value="${it.box_color || "#000000"}" ${dis}>`)}${rng("box_alpha", "पारदर्शी", 0, 0.9, 0.05, 0)}${rng("box_pad", "padding", 0.004, 0.05, 0.002, 0.016)}</div>
      <div class="irow">${rng("rotate", "घुमाव°", -45, 45, 1, 0)}${rng("opacity", "opacity", 0.1, 1, 0.05, 1)}</div>
    </details>
    <details open class="insp"><summary>जगह</summary>
      <div class="irow">${field("", `<select data-k="pos" ${dis}>${[["top", "ऊपर"], ["center", "बीच"], ["bottom", "नीचे"], ["free", "free (खींचें)"]].map(([v, l]) => `<option value="${v}" ${(it.pos || "top") === v ? "selected" : ""}>${l}</option>`).join("")}</select>`)}${it.pos === "free" ? rng("x", "X", 0.02, 0.98, 0.01, 0.5) + rng("y", "Y", 0.02, 0.98, 0.01, 0.5) : ""}</div>
      <p class="small muted">preview में text को खींचकर कहीं भी रखें।</p></details>
    <details open class="insp"><summary>Animation</summary>
      <div class="irow">${field("आना (in)", animSelect("anim_in", it.anim_in, dis))}${field("ms", `<input type="number" data-k="in_ms" min="100" max="4000" step="50" value="${it.in_ms || ""}" placeholder="auto" ${dis}>`)}</div>
      <div class="irow">${field("जाना (out)", animSelect("anim_out", it.anim_out, dis))}${field("ms", `<input type="number" data-k="out_ms" min="100" max="3000" step="50" value="${it.out_ms || ""}" placeholder="auto" ${dis}>`)}</div>
      <div class="irow">${field("बीच में (loop)", animSelect("anim_loop", it.anim_loop, dis))}${field("speed ms", `<input type="number" data-k="loop_ms" min="80" max="8000" step="20" value="${it.loop_ms || ""}" placeholder="auto" ${dis}>`)}</div>
      <button class="btn small" data-act="tplay">▶ animation देखें</button></details>
    <div class="irow"><button class="btn small" data-act="seek">यहाँ जाएँ</button><button class="btn small" data-act="tdup" ${dis}>Duplicate</button><button class="btn small danger quiet" data-act="del">${ICON.trash} हटाएँ</button></div>`;
}
function placeAi(x, item, isImg) {
  const fx = E.rs.effects; const len = x.seconds || 3;
  if (x.kind === "background") { fx.body = { ...(fx.body || {}), enabled: true, bg: isImg ? "image" : "video", [isImg ? "bg_image" : "bg_video"]: item.id }; touch(); E.ctx.toast("Cutout background लगा — Cutout tab में cutout बनाएँ/देखें"); return; }
  if (x.kind === "thumbnail") { E.ctx.toast("Library में जुड़ा — Thumbnail studio में background के रूप में चुनें"); return; }
  const st = +(x.at || 0).toFixed(2); const b = { _id: uid(), id: item.id, start: st, end: +Math.min(outDur(), st + Math.min(len, item.meta?.duration || len)).toFixed(2), fit: "cover", track: 0, ai: x.kind };
  if (x.kind === "broll" && isImg) Object.assign(b, { fit: "pip", pos: "tr" });
  fx.broll.push(b); touch(); select({ type: "broll", id: b._id }); renderTimeline(); E.ctx.toast(x.kind === "hook" ? "Hook video शुरुआत में लगा" : "B-roll उस line पर लगा");
}
function addAudioClip(x, src, track) {
  if (!x || !E.canEdit) return; const s = { _id: uid(), id: x.id, at: +outOf(src).toFixed(2), volume: x.kind === "music" ? 0.5 : x.kind === "voice" ? 1 : 0.8, track: track || 0 };
  E.rs.effects.sfx.push(s); touch(); select({ type: "sfx", id: s._id }); E.ctx.toast(`${x.name} audio track पर जुड़ा`);
}
function libAdd(x, at) {
  if (!x || !E.canEdit) return; const fx = E.rs.effects; const st = +outOf(at?.src ?? E.t).toFixed(2);
  if (x.kind === "music") fx.music.id = x.id;
  else if (x.kind === "logo") fx.watermark.id = x.id;
  else if (x.kind === "lut") fx.look = "lut:" + x.id;
  else if (x.kind === "frame") fx.frame = { id: x.id, opacity: fx.frame?.opacity ?? 1 };
  else if (x.kind === "sticker" || (x.kind === "image" && at?.free)) { const b = { _id: uid(), id: x.id, start: st, end: +Math.min(outDur(), st + 3).toFixed(2), fit: "free", x: at?.x ?? 0.5, y: at?.y ?? 0.35, scale: (x.tags || "").includes("popup") ? 0.55 : 0.3, opacity: 1, rotate: 0, anim: "pop" }; fx.broll.push(b); select({ type: "broll", id: b._id }); }
  else if (x.kind === "sfx") { const s = { _id: uid(), id: x.id, at: st, volume: 0.8 }; fx.sfx.push(s); select({ type: "sfx", id: s._id }); }
  else if (x.kind === "voice") { const s = { _id: uid(), id: x.id, at: st, volume: 1 }; fx.sfx.push(s); select({ type: "sfx", id: s._id }); }
  else { const d = x.kind === "image" ? 3 : Math.min(x.meta?.duration || 4, 8); const b = { _id: uid(), id: x.id, start: st, end: +Math.min(outDur(), st + d).toFixed(2), fit: x.kind === "image" ? "pip" : "cover", pos: "tr" }; fx.broll.push(b); select({ type: "broll", id: b._id }); }
  touch(); renderPanel();
  if (["logo", "frame", "lut"].includes(x.kind)) select({ type: "global", id: { logo: "watermark", frame: "frame", lut: "lut" }[x.kind] });
  E.ctx.toast(`${x.name} जुड़ा`);
}
function bindDrops() {
  // library items, effect cards and filter thumbnails are dragged onto the preview or a timeline lane with the
  // POINTER (mouse: move 6 px; touch: hold ~350 ms) — the native HTML5 drag never worked on phones.
  const panel = $("#ed-panel", E.root); if (!panel || panel._dnd) return; panel._dnd = 1;
  panel.addEventListener("dragstart", (e) => { if (e.target.closest?.("[data-lib],[data-fxadd],[data-gpre]")) e.preventDefault(); });
  const payloadOf = (li) => li.dataset.lib ? { lib: libItem(li.dataset.lib) } : { fx: li.dataset.fxadd ? ["effect", li.dataset.fxadd] : ["filter", li.dataset.gpre] };
  const zones = () => ({ stage: $("#ovl", E.root)?.parentElement, tl: $("#tl-scroll", E.root) });
  const clearMarks = () => { const { stage, tl } = zones(); stage?.classList.remove("dropon"); tl?.classList.remove("dropon"); $$(".dropmark", E.root).forEach((m) => m.remove()); $$(".tl-track.dropon", E.root).forEach((t) => t.classList.remove("dropon")); };
  // where would a drop at (x, y) land? → {zone, lane, src, ok, why}
  const target = (x, y, pl) => {
    const { stage, tl } = zones(); const el = document.elementFromPoint(x, y); if (!el) return { ok: false };
    const kind = pl.lib?.kind;
    if (stage && stage.contains(el)) {
      if (pl.fx) return { zone: "stage", ok: true };
      if (["music", "sfx", "font", "voice"].includes(kind)) return { zone: "stage", ok: false, why: "आवाज़ वाली चीज़ें timeline की audio lane पर छोड़ें" };
      return { zone: "stage", ok: true };
    }
    if (tl && tl.contains(el)) {
      const body = $("#tl-body", E.root); if (!body) return { ok: false };
      const src = clamp((x - body.getBoundingClientRect().left) / E.pps, 0, E.dur); const laneEl = el.closest("[data-track]"); const lane = laneEl?.dataset.track || ""; const [lk, ln] = lane.split(":");
      if (pl.fx) return { zone: "tl", ok: true, src, lk, ln, laneEl };
      if (kind === "music" || kind === "sfx" || kind === "voice") return { zone: "tl", ok: lk === "audio" || !lane, src, lk, ln, laneEl, why: "music/SFX/voice सिर्फ़ audio lane (A1, A2…) पर" };
      if (lk === "audio") return { zone: "tl", ok: false, why: "video/image को audio lane पर नहीं — V lane या preview पर छोड़ें" };
      return { zone: "tl", ok: true, src, lk, ln, laneEl };
    }
    return { ok: false, why: "यहाँ नहीं छोड़ सकते — preview या timeline पर छोड़ें" };
  };
  const drop = (t, pl) => {
    if (t.zone === "stage") { if (pl.fx) return addFxClip(pl.fx[0], pl.fx[1]); const x = pl.lib; const fb = E.frameBox; if (!x || !fb) return; const r = $("#ovl", E.root).getBoundingClientRect(); libAdd(x, { free: true, x: +clamp((t.x - r.left) / fb.w, 0, 1).toFixed(3), y: +clamp((t.y - r.top) / fb.h, 0, 1).toFixed(3) }); return; }
    const { src, lk, ln } = t; if (pl.fx) { seek(src); return addFxClip(pl.fx[0], pl.fx[1], src, lk === "fx" && ln != null ? +ln : 0); }
    const x = pl.lib; if (!x) return; seek(src);
    if ((x.kind === "music" || x.kind === "sfx" || x.kind === "voice") && lk === "audio" && ln != null) return addAudioClip(x, src, +ln);
    const n0 = E.rs.effects.broll.length; libAdd(x, { src, free: x.kind === "image" && lk === "broll" });
    if (lk === "broll" && ln != null && E.rs.effects.broll.length > n0) { E.rs.effects.broll[E.rs.effects.broll.length - 1].track = +ln; touch(); renderTimeline(); }
  };
  panel.addEventListener("pointerdown", (e) => {
    if (!E.canEdit || e.button > 0) return; const li = e.target.closest?.("[data-lib],[data-fxadd],[data-gpre]"); if (!li || !panel.contains(li)) return;
    const pl = payloadOf(li); if (pl.lib === undefined && !pl.fx) return; if (pl.lib === null) return;
    const touch_ = e.pointerType === "touch"; const x0 = e.clientX, y0 = e.clientY; let started = false, ghost = null, timer = 0, last = null;
    const start = () => { if (started) return; started = true; ghost = document.createElement("div"); ghost.className = "dragghost"; ghost.textContent = pl.lib ? pl.lib.name : (pl.fx[1] || "effect"); document.body.appendChild(ghost); document.body.classList.add("dragging"); li.classList.add("lifting"); };
    const move = (ev) => {
      last = ev;
      if (!started) { if (touch_) { if (Math.hypot(ev.clientX - x0, ev.clientY - y0) > 10) { clearTimeout(timer); cleanup(); } return; } if (Math.hypot(ev.clientX - x0, ev.clientY - y0) < 6) return; start(); }
      ev.preventDefault(); ghost.style.transform = `translate(${ev.clientX + 12}px,${ev.clientY + 12}px)`;
      clearMarks(); const t = target(ev.clientX, ev.clientY, pl); ghost.classList.toggle("bad", !t.ok);
      if (t.zone === "stage" && t.ok) zones().stage.classList.add("dropon");
      if (t.zone === "tl" && t.ok) { zones().tl.classList.add("dropon"); t.laneEl?.classList.add("dropon"); const body = $("#tl-body", E.root); if (body) { const m = document.createElement("i"); m.className = "dropmark"; m.style.left = (t.src * E.pps).toFixed(1) + "px"; body.appendChild(m); } }
    };
    const cleanup = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); window.removeEventListener("pointercancel", up); clearTimeout(timer); ghost?.remove(); document.body.classList.remove("dragging"); li.classList.remove("lifting"); clearMarks(); };
    const up = (ev) => {
      const was = started; cleanup(); if (!was) return;
      // the pointerup also produces a click on the element under the finger — swallow it once
      const swallow = (ce) => { ce.stopPropagation(); ce.preventDefault(); }; window.addEventListener("click", swallow, { capture: true, once: true }); setTimeout(() => window.removeEventListener("click", swallow, true), 400);
      const t = target(ev.clientX, ev.clientY, pl); if (!t.ok) { E.ctx.toast(t.why || "यहाँ नहीं छोड़ सकते"); return; } drop({ ...t, x: ev.clientX, y: ev.clientY }, pl);
    };
    window.addEventListener("pointermove", move, { passive: false }); window.addEventListener("pointerup", up); window.addEventListener("pointercancel", up);
    if (touch_) timer = setTimeout(() => { start(); if (navigator.vibrate) navigator.vibrate(10); }, 350);
  });
}

// ---------- effect / filter clips (a time range on an FX track; render applies them only there) ----------
function scaledGrade(id, k) { const p = E.ctx.S.presets?.catalog?.grade_presets?.[id]; if (!p) return {}; return Object.fromEntries(Object.entries(p).filter(([n]) => n !== "label" && n !== "cat").map(([n, v]) => [n, +(v * k).toFixed(3)])); }
function addFxClip(kind, key, at, track) {
  if (!E.canEdit) return; const fx = E.rs.effects; const total = outDur();
  if (kind === "effect" && key === "color_pop") {   // needs the person matte of the whole video → only as a whole-video effect
    fx.stack = fx.stack || []; if (!fx.stack.some((x) => x.id === "color_pop")) fx.stack.push({ id: "color_pop", params: {}, enabled: true }); touch(); renderPanel();
    return E.ctx.toast("Color Pop पूरे video पर लगता है (इंसान की पहचान चाहिए) — “पूरे video पर” में जोड़ दिया"); }
  let st = +outOf(at ?? E.t).toFixed(2); if (total - st < 0.5) st = +Math.max(0, total - 3).toFixed(2);
  const c = { _id: uid(), kind, start: st, end: +Math.min(total, st + 3).toFixed(2), track: track || 0, enabled: true };
  if (kind === "filter") Object.assign(c, { preset: key, strength: 1, grade: scaledGrade(key, 1) }); else Object.assign(c, { id: key, params: {} });
  fx.fxclips.push(c); touch(); select({ type: "fxclip", id: c._id }); renderPanel();
  E.ctx.toast(`${fxClipLabel(c)} ${fmt(c.start)}–${fmt(c.end)} पर लगा — किनारे खींचकर समय बदलें`);
}
function fxClipToGlobal(c) {
  const fx = E.rs.effects;
  if (c.kind === "filter") { fx.grade = JSON.parse(JSON.stringify(c.grade || {})); fx.grade_preset = c.preset || ""; fx.grade_strength = c.strength ?? 1; }
  else { fx.stack = fx.stack || []; fx.stack.push({ id: c.id, params: JSON.parse(JSON.stringify(c.params || {})), enabled: true }); }
  fx.fxclips = fx.fxclips.filter((x) => x !== c); touch(); select(null); layoutFrame(); renderPanel(); E.ctx.toast("अब पूरे वीडियो पर लगा");
}
function fxClipInspector(it, dis) {
  const { esc } = E.ctx; const d = it.kind === "effect" ? fxDef(it.id) : null; const pr = d ? fxParams(d, it.params) : {};
  return `<h3>${it.kind === "filter" ? "🎨 Filter" : "✨ Effect"} <span class="tag">${esc(fxClipLabel(it))}</span></h3><p class="small muted">सिर्फ़ इस समय पर लगेगा (export में भी)। किनारे खींचकर छोटा/बड़ा, बीच से खींचकर आगे-पीछे या दूसरे FX track पर।</p>
    <div class="irow">${field("शुरू", num("start", it.start, 0.1, 0))}${field("ख़त्म", num("end", it.end, 0.1, 0))}${field("track", num("track", it.track || 0, 1, 0, 9))}</div>
    <label class="chk small"><input type="checkbox" data-k="enabled" ${it.enabled !== false ? "checked" : ""} ${dis}> चालू</label>
    ${it.kind === "filter" ? field(`intensity <b>${Math.round((it.strength ?? 1) * 100)}%</b>`, `<input type="range" data-fstr="1" min="0" max="1.5" step="0.05" value="${it.strength ?? 1}" ${dis}>`)
      : d ? PRO.fxParamsHtml(it, d, dis) : ""}
    ${d && d.preview !== "css" ? `<p class="small muted">यह effect preview में नहीं दिखता — “🎞 Preview frame” या render में देखें।</p>` : ""}
    <div class="irow"><button class="btn small" data-act="seek">यहाँ जाएँ</button><button class="btn small quiet" data-act="fxglobal" ${dis}>पूरे वीडियो पर लगाएँ</button><button class="btn small danger quiet" data-act="del" ${dis}>${ICON.trash} हटाएँ</button></div>`;
}
function bindFxClipInspector(ins, it) {
  if (E.sel?.type !== "fxclip" || !it) return;
  PRO.bindFxParams(ins);
  $$("[data-fxcp]", ins).forEach((el) => (el.oninput = () => { if (!E.canEdit) return; it.params = it.params || {}; it.params[el.dataset.fxcp] = el.type === "color" ? el.value : +el.value; const b = el.closest(".ifield")?.querySelector("label b"); if (b) b.textContent = el.value; touch(); layoutFrame(); }));
  const fs = $("[data-fstr]", ins); if (fs) fs.oninput = () => { if (!E.canEdit) return; it.strength = +fs.value; it.grade = scaledGrade(it.preset, it.strength); const b = fs.closest(".ifield")?.querySelector("label b"); if (b) b.textContent = Math.round(it.strength * 100) + "%"; touch(); layoutFrame(); };
}
function fxModeSeg() { const g = E.fxMode === "global"; return `<div class="seg fxmode"><button data-fxmode="clip" class="${g ? "" : "on"}" title="playhead से 3 सेकंड, timeline के FX track पर">⏱ playhead पर (clip)</button><button data-fxmode="global" class="${g ? "on" : ""}">▭ पूरे वीडियो पर</button></div>`; }
// what the preview <video> looks like right now: whole-video look/grade/effects + the effect/filter clips under the playhead
function videoFilter() {
  if (E.bypass) return ""; const fx = E.rs.effects; const ot = outOf(E.t); const hid = new Set(fx.hidden_tracks || []);
  const act = (fx.fxclips || []).filter((c) => c.enabled !== false && ot >= c.start && ot < c.end && !hid.has(`fx:${c.track || 0}`)).sort((a, b) => (a.track || 0) - (b.track || 0));
  return [PRO.colorFilter(fx.pro?.color, "main"), LOOK_CSS[fx.look] || "", gradeCss(fx.grade), stackCss(fx.stack), ...act.map((c) => (c.kind === "filter" ? gradeCss(c.grade) : stackCss([{ id: c.id, params: c.params }])))].filter(Boolean).join(" ");
}

// ---------- timeline ----------
// main video pieces: kept ranges, further divided by the user's split points (source time)
function segments() {
  const out = [];
  for (const [a, b] of keeps()) {
    const pts = [a, ...E.splits.filter((x) => x > a + 0.02 && x < b - 0.02).sort((x, y) => x - y), b];
    for (let i = 0; i < pts.length - 1; i++) out.push({ a: pts[i], b: pts[i + 1] });
  }
  return out;
}
function segAt(id) { const ss = segments(); return ss.find((s) => Math.abs(s.a - id) < 1e-3) || ss.find((s) => s.a <= id && id < s.b) || null; }
function laneCounts() {
  const fx = E.rs.effects; const mx = (arr) => (arr || []).reduce((m, x) => Math.max(m, (x.track || 0) + 1), 1); const t = fx.tracks || {};
  return { text: Math.max(t.text || 1, mx(fx.titles)), broll: Math.max(t.broll || 1, mx(fx.broll)), audio: Math.max(t.audio || 1, mx(fx.sfx)), fx: Math.max(t.fx || 1, mx(fx.fxclips)) };
}
// items that overlap on one lane get their own row (otherwise the top one hides the others and can't be clicked)
function rowsOf(items, span) {
  const rows = []; const at = new Map();
  for (const it of [...items].sort((a, b) => span(a)[0] - span(b)[0])) {
    const [s, e] = span(it); let r = rows.findIndex((end) => end <= s + 1e-3); if (r < 0) { r = rows.length; rows.push(0); } rows[r] = e; at.set(it, r);
  }
  return { n: Math.max(1, rows.length), at };
}
const LANE_H = 46;
function fxClipLabel(c) { return c.kind === "filter" ? (E.ctx.S.presets?.catalog?.grade_presets?.[c.preset]?.label || "Filter") : (fxDef(c.id)?.label || c.id); }
// ── Montage timeline ─────────────────────────────────────────────────────────────────────────────
// After the auto beat-edit every cut is a block: pick, drag to another place, trim on the beat grid, change the clip /
// the part / effect / speed / focus, duplicate, split, add a new cut, remove or bring back. Undo with Ctrl+Z.
const MOFX = { cut: "सीधा cut", zoom_punch: "Zoom punch", flash: "Flash", shake: "Shake", rgb: "RGB split", glitch: "Glitch", blur_in: "Blur in", zoom_in: "Zoom in", zoom_out: "Zoom out", white_fade: "White fade", black_fade: "Black fade", bw_reveal: "B&W से रंग (reveal)", spot_reveal: "Spotlight reveal", slide_left: "Slide (बाएँ से)", slide_up: "Slide (नीचे से)", tilt_in: "Tilt in", bounce: "Bounce", blur_punch: "Blur punch", pixel_in: "Pixel in", strobe: "Strobe", hue_pop: "Colour pop", invert_flash: "Negative flash", gold_flash: "Gold flash", vhs: "VHS" };
function moPlan() { const pl = E.montage && E.mo?.plan; return pl && Array.isArray(pl.segments) && pl.segments.length ? pl : null; }
function moFrame(it, at) { return it?.url ? (it.kind === "image" ? it.url : it.url.replace("/file?", "/frame?") + `&at=${(+at + 0.3).toFixed(2)}`) : ""; }
function moStarts(pl) { let t = 0; return pl.segments.map((s) => { const a = t; if (s.keep !== false) t += +s.dur; return a; }); }
function moTotal(pl) { return pl.segments.reduce((a, s) => a + (s.keep !== false ? +s.dur : 0), 0); }
function moQ(pl) { return +Math.max(0.1, (pl.period || 0.5) / 4).toFixed(3); }
function moSrcMax(sg) { const it = libItem(sg.clip); if (!it || it.kind === "image") return 0; const d = +it.meta?.duration || 0; return d ? Math.max(0, d - sg.dur * (sg.speed || 1) - 0.05) : 0; }
function moFit(sg) { const it = libItem(sg.clip); sg.kind = it?.kind === "image" ? "image" : "video"; if (sg.kind === "image") { sg.src_in = 0; sg.speed = 1; return; } const mx = moSrcMax(sg); const d = +it?.meta?.duration || 0; if (d) sg.src_in = +clamp(+sg.src_in || 0, 0, mx).toFixed(2); }
function moSnapStr() { const pl = moPlan(); return pl ? JSON.stringify({ s: pl.segments, a: pl.alts || [] }) : ""; }
function moTouch() {   // call after any change to the plan
  const now = moSnapStr(); if (E.moLast && E.moLast === now) return moRefresh();   // nothing really changed
  if (E.moLast && E.moLast !== now) { (E.moHist = E.moHist || []).push(E.moLast); if (E.moHist.length > 80) E.moHist.shift(); E.moRedo = []; }
  E.moLast = now; E.moDirty = true; const pl = moPlan(); if (pl && E.moSel != null) E.moSel = pl.segments.length ? clamp(E.moSel, 0, pl.segments.length - 1) : null;
  moRefresh();
}
function moRefresh() { renderTimeline(); renderInspector(); if (E.tab === "montage") { const pn = $("#ed-panel", E.root); const sc = pn?.scrollTop || 0; renderPanel(); if (pn) pn.scrollTop = sc; } }
function moUndo(redo) { const pl = moPlan(); const from = redo ? E.moRedo : E.moHist; if (!pl || !from?.length) return E.ctx.toast(redo ? "आगे कुछ नहीं" : "पीछे कुछ नहीं");
  const cur = moSnapStr(); const st = JSON.parse(from.pop()); (redo ? (E.moHist = E.moHist || []) : (E.moRedo = E.moRedo || [])).push(cur); pl.segments = st.s; pl.alts = st.a; E.moLast = moSnapStr(); E.moDirty = true; if (E.moSel != null) E.moSel = clamp(E.moSel, 0, pl.segments.length - 1); moRefresh(); }
function moSelect(i, doSeek = true) { const pl = moPlan(); if (!pl) return; E.moSel = i; if (i != null && doSeek && !E.moDirty && pl.segments[i]?.keep !== false) seek(moStarts(pl)[i] + 0.02); E.root.classList.toggle("has-sel", i != null); moRefresh(); }
// the boundary between cut i and the next kept cut moves by `steps` quarter-beats (the total length stays)
function moBoundary(i, steps, base) { const pl = moPlan(); const a = pl.segments[i]; let j = i + 1; while (pl.segments[j] && pl.segments[j].keep === false) j++; const n = pl.segments[j]; if (!a || !n) return false;
  const b = base || { ad: a.dur, nd: n.dur, ns: n.src_in }; const q = +(moQ(pl) * steps).toFixed(3); if (b.ad + q < 0.2 || b.nd - q < 0.2) return false;
  a.dur = +(b.ad + q).toFixed(3); n.dur = +(b.nd - q).toFixed(3); if (n.kind !== "image") n.src_in = +Math.max(0, b.ns + q * (n.speed || 1)).toFixed(2); return true; }
const MO_KEYS = ["clip", "src_in", "speed", "focus", "face", "highlight", "kind", "score", "pinned"];
// move the *moment* of cut i to position j — the lengths stay on the beat grid, the pictures shift
function moMove(i, j) { const a = moPlan().segments; if (i === j || !a[i] || !a[j]) return; const pick = (s) => Object.fromEntries(MO_KEYS.map((k) => [k, s[k]])); const c = a.map(pick); const [m] = c.splice(i, 1); c.splice(j, 0, m);
  a.forEach((s, k) => { MO_KEYS.forEach((key) => { if (c[k][key] === undefined) delete s[key]; else s[key] = c[k][key]; }); if (s.kind === "image") s.speed = 1; moFit(s); }); E.moSel = j; }
function moOp(op, i, arg) {
  const pl = moPlan(); if (!pl || !E.canEdit) return; const sg = pl.segments[i]; const beat = +(pl.period || 0.5).toFixed(3); const T = E.ctx.toast;
  if (op === "add") { const it = libItem(arg); if (!it) return T("पहले clip चुनें"); const at = i == null ? pl.segments.length : i + 1; const d = beat * 2 < 0.4 ? beat * 4 : beat * 2; const used = pl.segments.filter((x) => x.clip === it.id).map((x) => +x.src_in + x.dur * (x.speed || 1));
    const n = { clip: it.id, src_in: 0, dur: +d.toFixed(3), speed: 1, fx: "cut", pulse: [], focus: [.5, .5], face: false, score: 0, keep: true, kind: it.kind === "image" ? "image" : "video", energy: .5 };
    if (n.kind === "video" && used.length) n.src_in = Math.max(...used); moFit(n); pl.segments.splice(at, 0, n); E.moSel = at; return moTouch(); }
  if (!sg) return;
  if (op === "keep") sg.keep = arg ?? (sg.keep === false);
  else if (op === "del") { if (pl.segments.length < 2) return T("आख़िरी cut नहीं मिटा सकते"); pl.segments.splice(i, 1); }
  else if (op === "dup") { pl.segments.splice(i + 1, 0, JSON.parse(JSON.stringify({ ...sg, intro: undefined, outro: undefined, ramp: undefined }))); E.moSel = i + 1; }
  else if (op === "split") { const q = moQ(pl); const h = Math.max(q, Math.round(sg.dur / 2 / q) * q); if (sg.dur - h < 0.2 || h < 0.2) return T("यह cut बाँटने के लिए बहुत छोटा है");
    const b = JSON.parse(JSON.stringify({ ...sg, intro: undefined, ramp: undefined })); b.dur = +(sg.dur - h).toFixed(3); b.fx = "cut"; if (b.kind !== "image") b.src_in = +(sg.src_in + h * (sg.speed || 1)).toFixed(2); sg.dur = +h.toFixed(3); delete sg.outro; pl.segments.splice(i + 1, 0, b); }
  else if (op === "move") { const j = i + arg; if (j < 0 || j >= pl.segments.length) return; moMove(i, j); }
  else if (op === "bd") { if (!moBoundary(i, arg)) return T("cut इससे छोटा नहीं हो सकता / आगे कोई cut नहीं"); }
  else if (op === "len") { const d = +(sg.dur + arg * beat).toFixed(3); if (d < 0.2) return T("cut इससे छोटा नहीं हो सकता"); if (d > 10) return T("एक cut 10 सेकंड से लंबा नहीं"); sg.dur = d; moFit(sg); }
  else if (op === "fx") sg.fx = arg;
  else if (op === "speed") { sg.speed = +arg || 1; delete sg.ramp; moFit(sg); }
  else if (op === "clip") { const it = libItem(arg); if (!it) return; sg.clip = it.id; sg.src_in = 0; sg.focus = [.5, .5]; sg.face = false; sg.highlight = false; moFit(sg); }
  else if (op === "src") { sg.src_in = +(+arg).toFixed(2); moFit(sg); }
  else if (op === "focus") sg.focus = arg;
  else if (op === "alt") { const k = (pl.alts || []).findIndex((a) => a.clip === sg.clip); const k2 = k >= 0 ? k : (pl.alts || []).findIndex((a) => libItem(a.clip)?.kind !== "image"); if (k2 < 0) return T("और हिस्से नहीं बचे");
    const a = pl.alts[k2]; pl.alts.splice(k2, 1, { clip: sg.clip, src_in: sg.src_in, score: sg.score, focus: sg.focus, face: sg.face }); Object.assign(sg, { clip: a.clip, src_in: a.src_in, focus: a.focus, face: a.face, score: a.score, speed: 1, kind: "video" }); }
  moTouch();
}
async function moRender() { const mo = E.mo; const { api, toast } = E.ctx; if (!mo.clips.length) return toast("पहले clips डालें"); if (!mo.music) return toast("song/music चुनें");
  try { await api("POST", `/projects/${E.pid}/montage`, { ...mo, texts: String(mo.texts || "").split("\n").map((x) => x.trim()).filter(Boolean), mode: "auto", replan: false, plan: mo.plan }); E.moDirty = false; toast("आपके बदलावों से video बन रहा है 🎬"); await E.ctx.load(); moRefresh(); } catch (err) { toast(err.message); } }
async function moToEditor() { const { api, toast } = E.ctx; if (E.moDirty && !confirm("आपके बदलाव अभी video में नहीं बने हैं। पुराने बने हुए video को ही पूरे editor में खोलें?")) return;
  try { const r = await api("POST", `/projects/${E.pid}/montage/to-editor`, {}); toast("नया project बना — पूरे editor में खुल रहा है"); location.hash = `#/projects/${r.project.id}`; } catch (err) { toast(err.message); } }
function moHasRender() { return (E.p.assets || []).some((a) => a.kind === "render"); }
// ── Montage text on the preview: drag the box to place it, drag its corner dot to resize ──
function moTextChanged() { E.moDirty = true; moTextOverlay(); renderTimeline(); if (!moPlan()) E.ctx.toast("text बदला — “Montage बनाएँ” दबाकर video दोबारा बनाएँ"); }
function moTextOverlay() {
  if (!E.montage || !E.mo) return; const fr = $("#frame", E.root); const fb = E.frameBox; if (!fr || !fb) return; const mo = E.mo; const { esc } = E.ctx;
  let L = $("#mo-txtl", fr); if (!L) { L = document.createElement("div"); L.id = "mo-txtl"; fr.appendChild(L); const v = $("#pv", E.root); if (v) { v.addEventListener("play", () => (L.hidden = true)); v.addEventListener("pause", () => (L.hidden = false)); } }
  const first = String(mo.texts || "").split("\n").map((x) => x.trim()).find(Boolean); const title = (mo.intro && mo.intro_text) || (mo.outro && mo.outro_text) || "";
  const px = (k) => Math.max(8, (+mo.text_size || 0.07) * Math.min(fb.w, fb.h) * k);
  const box = (key, txt, pos, k, tag) => `<div class="motx" data-motx="${key}" style="left:${(pos[0] * 100).toFixed(2)}%;top:${(pos[1] * 100).toFixed(2)}%;font-size:${px(k).toFixed(1)}px;font-family:'${esc(mo.font || "Poppins")}',sans-serif;color:${esc(mo.text_color || "#fff")}"><em>${tag}</em><span>${esc(txt).replace(/\|/g, "<br>")}</span>${E.canEdit ? `<i class="rs" title="खींचकर छोटा-बड़ा"></i>` : ""}</div>`;
  L.innerHTML = (first ? box("text_pos", first, mo.text_pos || [.5, .5], 1, "✥ text") : "") + (title ? box("title_pos", title, mo.title_pos || [.5, .5], 1.25, "✥ intro/outro") : "");
  if (!E.canEdit) return;
  $$(".motx", L).forEach((el) => (el.onpointerdown = (e) => {
    if (e.button > 0) return; e.preventDefault(); e.stopPropagation(); const key = el.dataset.motx; const r = fr.getBoundingClientRect();
    if (e.target.classList.contains("rs")) { // resize: distance from the box centre
      const c = el.getBoundingClientRect(); const cx = c.left + c.width / 2, cy = c.top + c.height / 2; const d0 = Math.max(6, Math.hypot(e.clientX - cx, e.clientY - cy)); const s0 = +mo.text_size || 0.07;
      return track(e, (ev) => { mo.text_size = +clamp(s0 * Math.hypot(ev.clientX - cx, ev.clientY - cy) / d0, 0.03, 0.2).toFixed(4); mo.text_user = [...new Set([...(mo.text_user || []), "size"])];
        $$(".motx", L).forEach((x) => (x.style.fontSize = px(x.dataset.motx === "title_pos" ? 1.25 : 1).toFixed(1) + "px")); const sl = $("#mo-size", E.root); if (sl) sl.value = mo.text_size; const lv = $("#mo-sizev", E.root); if (lv) lv.textContent = Math.round(mo.text_size * 100); },
        (moved) => { if (moved) moTextChanged(); }, 1); }
    const p0 = [...(mo[key] || [.5, .5])];
    track(e, (ev, dx, dy) => { let x = clamp(p0[0] + dx / r.width, 0.02, 0.98), y = clamp(p0[1] + dy / r.height, 0.02, 0.98); if (Math.abs(x - 0.5) < 0.012) x = 0.5; if (Math.abs(y - 0.5) < 0.012) y = 0.5;   // snap to the middle
      mo[key] = [+x.toFixed(4), +y.toFixed(4)]; el.style.left = (x * 100).toFixed(2) + "%"; el.style.top = (y * 100).toFixed(2) + "%"; el.classList.toggle("mid", x === 0.5 || y === 0.5); },
      (moved) => { el.classList.remove("mid"); if (moved) { moTextChanged(); if (E.tab === "montage") { const pn = $("#ed-panel", E.root); const sc = pn?.scrollTop || 0; renderPanel(); if (pn) pn.scrollTop = sc; } } }, 2);
  }));
}
function renderMoTimeline(body, labels) {
  E.root.classList.add("is-montage");
  const { esc } = E.ctx; const pl = moPlan(); const info = $("#tl-info", E.root); const openBtn = moHasRender() && E.canEdit ? `<button class="btn small" data-mo-full title="text, sticker, photo, sound, B-roll, caption, effect — सब जोड़ने और खिसकाने के लिए">🎛 पूरे editor में खोलें</button>` : "";
  if (!pl) { labels.innerHTML = ""; body.style.width = ""; body.innerHTML = `<div class="mo-empty"><p class="small muted">यहाँ हर cut एक block बनकर दिखेगा — बाएँ panel में <b>🤖 Auto beat-edit</b> चलाएँ, फिर यहीं से कोई भी cut खिसकाएँ, बदलें, जोड़ें या हटाएँ।</p>${openBtn}</div>`;
    info.textContent = E.p.meta?.bpm ? `${E.p.meta.bpm} BPM · ${fmt(E.p.meta.duration || 0)}` : ""; const b = $("[data-mo-full]", body); if (b) b.onclick = moToEditor; return; }
  if (!E.moLast) E.moLast = moSnapStr();
  const pps = E.pps; const st = moStarts(pl); const T = moTotal(pl); const span = Math.max(T, E.moDirty ? 0 : E.dur); const W = Math.ceil(span * pps) + 120; const X = (t) => (t * pps).toFixed(1);
  const step = pps >= 80 ? 0.5 : pps >= 40 ? 1 : pps >= 16 ? 2 : pps >= 8 ? 5 : 10;
  let ruler = ""; for (let t = 0; t <= span; t += step) ruler += `<span style="left:${X(t)}px" class="${t % (step * 5) === 0 ? "maj" : ""}">${t % (step * 5) === 0 ? fmt(t).replace(/\.0$/, "") : ""}</span>`;
  const per = +pl.period || 0; let beats = ""; if (per > 0.05 && per * pps >= 5) for (let k = 0, t = 0; t <= T + 1e-6 && k < 2000; k++, t = k * per) beats += `<i class="${k % 4 === 0 ? "bar" : ""}" style="left:${X(t)}px"></i>`;
  const cuts = pl.segments.map((sg, i) => { if (sg.keep === false) return ""; const it = libItem(sg.clip); const w = Math.max(8, sg.dur * pps); const src = moFrame(it, sg.src_in);
    const tag = (sg.intro ? "🎬" : sg.outro ? "🏁" : "") + (sg.ramp ? "🎢" : sg.speed && sg.speed !== 1 ? (sg.speed < 1 ? "🐢" : "⏩") : "") + (sg.highlight ? "⭐" : "");
    return `<div class="mocut ${E.moSel === i ? "sel" : ""} ${it ? "" : "missing"}" data-moc="${i}" style="left:${X(st[i])}px;width:${w.toFixed(1)}px${src ? `;background-image:url('${src}')` : ""}" title="${i + 1}. ${esc(it?.name || "clip नहीं मिली")} · ${(+sg.dur).toFixed(2)}s · ${MOFX[sg.fx] || sg.fx}">${w >= 26 ? `<i class="h l"></i>` : ""}<span><b>${i + 1}</b>${w >= 54 ? ` ${tag}` : ""}</span>${w >= 60 && sg.fx && sg.fx !== "cut" ? `<em>${esc(MOFX[sg.fx] || sg.fx)}</em>` : ""}${w >= 26 ? `<i class="h r"></i>` : ""}</div>`; }).join("");
  let run = 0, lastX = -99; const gone = pl.segments.map((sg, i) => { if (sg.keep !== false) { run = 0; return ""; } let x = st[i] * pps + run * 30; if (x < lastX + 30) x = lastX + 30; lastX = x; run++; const it = libItem(sg.clip); const src = moFrame(it, sg.src_in);
    return `<div class="mogone ${E.moSel === i ? "sel" : ""}" data-moc="${i}" style="left:${x.toFixed(1)}px${src ? `;background-image:url('${src}')` : ""}" title="हटाया हुआ cut ${i + 1} — चुनकर “वापस लाओ” दबाएँ"><span>↩</span></div>`; }).join("");
  const nGone = pl.segments.filter((s) => s.keep === false).length; const mus = libItem(E.mo.music);
  const lanes = [["cuts", `V1 Cuts · ${pl.segments.length - nGone}`, cuts, 76], ...(nGone ? [["gone", `हटाए गए · ${nGone}`, gone, 34]] : []), ["beats", `Beat · ${pl.bpm || "—"} BPM`, `<div class="mobeatln" style="width:${X(T)}px">${beats}</div>`, 22],
    ["music", "A1 Music", mus ? `<div class="itm music" data-momusic style="left:0;width:${X(T)}px"><span>♪ ${esc(mus.name)}${pl.music_start ? ` · ${fmt(pl.music_start)} से` : ""}</span></div>` : `<span class="small muted lanehint">music बाएँ panel से चुनें</span>`, 40]];
  labels.innerHTML = `<div class="tl-ruler-l"><span class="small muted">${E.canEdit ? "खींचें = जगह बदलें" : ""}</span></div>` + lanes.map(([id, l, , hh]) => `<div class="tl-l" data-lane="${id}" style="height:${hh}px"><span class="grow">${l}</span></div>`).join("");
  body.style.width = W + "px";
  body.innerHTML = `<div class="tl-ruler" id="tl-ruler">${ruler}<div class="tl-phead" id="tl-phead" style="left:${X(E.t)}px" title="playhead — खींचें"></div></div>`
    + lanes.map(([id, , html, hh]) => `<div class="tl-track mo-${id}" data-track="${id}" style="height:${hh}px">${html}</div>`).join("")
    + `<div class="tl-play" id="tl-play" style="left:${X(E.t)}px"><b class="tl-grip" title="playhead — खींचें"></b></div>`;
  info.innerHTML = `${pl.segments.length - nGone} cuts · ${fmt(T)} · ${pl.bpm || "—"} BPM${E.moDirty ? ` · <b style="color:var(--amber)">बदलाव बाकी — ऊपर का video पुराना है</b> <button class="btn small primary" data-mo-go>🎬 video बनाओ</button>` : ""} <button class="btn small quiet" data-mo-undo title="Ctrl+Z" ${E.moHist?.length ? "" : "disabled"}>↶</button><button class="btn small quiet" data-mo-redo title="Ctrl+Y" ${E.moRedo?.length ? "" : "disabled"}>↷</button> ${openBtn}`;
  const ib = (q, fn) => { const b = $(q, info); if (b) b.onclick = fn; }; ib("[data-mo-go]", moRender); ib("[data-mo-undo]", () => moUndo()); ib("[data-mo-redo]", () => moUndo(true)); ib("[data-mo-full]", moToEditor);
  // pointer work
  const tAt = (e) => clamp((e.clientX - body.getBoundingClientRect().left) / E.pps, 0, Math.max(span, 0.1));
  const scrub = (e) => { const v = $("#pv", E.root); const was = v && !v.paused; if (was) v.pause(); seek(tAt(e)); track(e, (ev) => seek(tAt(ev)), () => { if (was) v.play(); }, 0); };
  const idxAt = (t) => { let best = null; pl.segments.forEach((s, k) => { if (s.keep === false) return; if (t >= st[k] - 1e-6) best = k; }); return best; };
  body.onpointerdown = (e) => {
    // touch: the bottom-sheet inspector opens under the finger — swallow the "ghost" click that follows the tap
    if (e.pointerType && e.pointerType !== "mouse" && E.moSel == null) { const eat = (ev) => { ev.stopPropagation(); ev.preventDefault(); }; document.addEventListener("click", eat, true); const off = () => setTimeout(() => document.removeEventListener("click", eat, true), 450); document.addEventListener("pointerup", off, { once: true }); document.addEventListener("pointercancel", off, { once: true }); }
    if (e.button > 0) return; const blk = e.target.closest("[data-moc]"); if (e.target.closest("#tl-ruler,#tl-phead,.tl-grip") || !blk) { if (!e.target.closest("[data-momusic]")) scrub(e); else { E.tab = "montage"; moSelect(null); } return; }
    const i = +blk.dataset.moc; const sg = pl.segments[i]; const hl = e.target.classList.contains("h") && e.target.classList.contains("l"), hr = e.target.classList.contains("h") && e.target.classList.contains("r");
    if (!E.canEdit || sg.keep === false) return moSelect(i);
    if (hl || hr) { // trim: the edge shared with the neighbour moves in quarter-beat steps
      let a = i; if (hl) { a = i - 1; while (a >= 0 && pl.segments[a].keep === false) a--; if (a < 0) return E.ctx.toast("पहले cut का बायाँ सिरा नहीं खिसकता — दायाँ सिरा खींचें"); }
      let j = a + 1; while (pl.segments[j] && pl.segments[j].keep === false) j++; const n = pl.segments[j];
      if (!n) { // the very last edge: the cut itself gets longer/shorter (the video length changes)
        const d0 = sg.dur; const q = moQ(pl); let last = 0; return track(e, (ev, dx) => { const k = Math.round(dx / E.pps / q); if (k === last) return; const d = +(d0 + k * q).toFixed(3); if (d < 0.2 || d > 10) return; last = k; sg.dur = d; moFit(sg); renderTimeline(); }, (moved) => { if (moved && last) moTouch(); else moSelect(i); }, 2); }
      const A = pl.segments[a]; const base = { ad: A.dur, nd: n.dur, ns: n.src_in }; const q = moQ(pl); let last = 0;
      return track(e, (ev, dx) => { const k = Math.round(dx / E.pps / q); if (k === last) return; if (moBoundary(a, k, base)) { last = k; renderTimeline(); } }, (moved) => { if (moved && last) { E.moSel = i; moTouch(); } else moSelect(i); }, 2); }
    let to = null; track(e, (ev, dx) => { const el = $(`[data-moc="${i}"]`, body); if (el) { el.style.transform = `translateX(${dx}px)`; el.classList.add("drag"); } to = idxAt(tAt(ev)); $$(".mocut.dropto", body).forEach((x) => x.classList.remove("dropto")); if (to != null && to !== i) $(`.mocut[data-moc="${to}"]`, body)?.classList.add("dropto"); },
      (moved) => { if (moved && to != null && to !== i) { moMove(i, to); moTouch(); } else moSelect(i); });
  };
}
function moInspector(ins) {
  const { esc } = E.ctx; const pl = moPlan(); const dis = E.canEdit ? "" : "disabled"; const i = E.moSel; const sg = pl && i != null ? pl.segments[i] : null;
  const full = moHasRender() && E.canEdit ? `<div class="box" style="margin-top:.8rem"><b>🎛 और जोड़ना है?</b><p class="small muted">text, sticker, photo, sound effect, B-roll, caption, effect — सब कुछ जोड़ने और स्क्रीन पर कहीं भी खिसकाने के लिए बने हुए video को पूरे editor में खोलें (यह montage जैसा है वैसा रहेगा)।</p><button class="btn" id="mo-full">पूरे editor में खोलें</button></div>` : "";
  if (!sg) { ins.innerHTML = `<h3>Montage</h3><div class="ikv"><span>लंबाई</span><b>${fmt(pl ? moTotal(pl) : E.p.meta?.duration || 0)}</b></div><div class="ikv"><span>BPM</span><b>${pl?.bpm || E.p.meta?.bpm || "—"}</b></div><div class="ikv"><span>cuts</span><b>${pl ? pl.segments.filter((x) => x.keep !== false).length : E.p.meta?.segments || "—"}</b></div>
      <p class="small muted" style="margin-top:.8rem">${pl ? "नीचे timeline में किसी cut पर click करें — यहाँ उसके सारे option खुलेंगे। block को खींचकर जगह बदलें, किनारा खींचकर छोटा/लंबा करें।" : "clips/music बाएँ panel में चुनकर “Auto beat-edit” चलाएँ।"}</p>
      ${pl && E.canEdit ? `<div class="box" style="margin-top:.6rem"><b>＋ नया cut (आख़िर में)</b><div class="irow"><select id="mo-addclip">${E.mo.clips.map((c) => `<option value="${c.id}">${esc((libItem(c.id)?.name || "clip").slice(0, 26))}</option>`).join("")}</select><button class="btn small" id="mo-addgo">जोड़ें</button></div></div>` : ""}
      ${pl && E.moDirty ? `<button class="btn primary" id="mo-go" style="margin-top:.6rem" ${dis}>🎬 बदलावों से video बनाओ</button>` : ""}${full}`;
    const g = $("#mo-addgo", ins); if (g) g.onclick = () => moOp("add", null, $("#mo-addclip", ins).value); const r = $("#mo-go", ins); if (r) r.onclick = moRender; const f = $("#mo-full", ins); if (f) f.onclick = moToEditor; return; }
  const it = libItem(sg.clip); const img = it?.kind === "image" || sg.kind === "image"; const mx = moSrcMax(sg); const off = sg.keep === false; const beat = +(pl.period || 0.5); const kept = pl.segments.filter((x) => x.keep !== false).length;
  const opt = (v, cur, l) => `<option value="${v}" ${String(cur) === String(v) ? "selected" : ""}>${l}</option>`; const foc = sg.focus || [.5, .5];
  ins.innerHTML = `<button class="ibtn insp-x" id="mo-insx" title="बंद (Esc)">✕</button><h3>Cut ${i + 1} <span class="small muted">/ ${pl.segments.length}</span>${off ? ` <span class="small" style="color:var(--rose)">हटाया हुआ</span>` : ""}</h3>
    <div class="mo-prev">${it ? (img ? `<img src="${it.url}" alt="">` : `<video id="mo-srcv" src="${it.url}" poster="${moFrame(it, sg.src_in)}" muted playsinline preload="none"></video><button class="ibtn" id="mo-srcplay" title="यह हिस्सा चलाकर देखें">▶</button>`) : `<p class="small" style="color:var(--rose);padding:.6rem">यह clip library में नहीं मिली — नीचे से दूसरी clip चुनें</p>`}</div>
    <div class="ikv"><span>${img ? "photo" : "शुरू " + fmt(sg.src_in)}</span><b>${(+sg.dur).toFixed(2)}s · ${(sg.dur / beat).toFixed(2).replace(/\.?0+$/, "")} beat</b></div>
    ${field("Clip / photo", `<select id="mo-i-clip" ${dis}>${E.mo.clips.map((c) => opt(c.id, sg.clip, esc((libItem(c.id)?.name || "clip").slice(0, 28)))).join("")}${E.mo.clips.some((c) => c.id === sg.clip) ? "" : opt(sg.clip, sg.clip, "— (हटाई गई clip)")}</select>`)}
    ${img ? "" : field(`clip का कौन-सा हिस्सा <span class="small muted" id="mo-i-srcv">${fmt(sg.src_in)}</span>`, `<div class="irow"><input type="range" id="mo-i-src" min="0" max="${Math.max(0.1, mx).toFixed(2)}" step="0.05" value="${sg.src_in}" ${dis} ${mx <= 0 ? "disabled" : ""}><button class="btn small quiet" data-moop="alt" title="AI का चुना दूसरा अच्छा हिस्सा" ${dis}>↻ दूसरा</button></div>`)}
    ${field("लंबाई", `<div class="irow" style="flex-wrap:wrap;gap:.3rem"><button class="btn small" data-moop="bd:-1" title="¼ beat छोटा — अगला cut उतना लंबा (video की लंबाई वही)" ${dis}>− ¼</button><button class="btn small" data-moop="bd:1" title="¼ beat लंबा — अगला cut उतना छोटा" ${dis}>+ ¼</button><button class="btn small quiet" data-moop="len:-1" title="1 beat छोटा — पूरा video 1 beat छोटा" ${dis}>− 1 beat</button><button class="btn small quiet" data-moop="len:1" title="1 beat लंबा — पूरा video 1 beat लंबा" ${dis}>+ 1 beat</button></div>`)}
    <div class="irow">${field("Effect", `<select id="mo-i-fx" ${dis}>${Object.entries(MOFX).map(([k, l]) => opt(k, sg.fx || "cut", l)).join("")}</select>`)}${img ? "" : field("Speed", `<select id="mo-i-speed" ${dis}>${[[0.5, "0.5× slow-mo"], [0.75, "0.75×"], [1, "1× normal"], [1.5, "1.5×"], [2, "2× fast"], [3, "3×"]].map(([v, l]) => opt(v, sg.speed || 1, l)).join("")}</select>`)}</div>
    ${field(`Frame में क्या दिखे (focus) <span class="small muted">— crop होने पर</span>`, `<div class="irow"><span class="small muted">↔</span><input type="range" id="mo-i-fx0" min="0" max="1" step="0.02" value="${foc[0]}" ${dis}><span class="small muted">↕</span><input type="range" id="mo-i-fy0" min="0" max="1" step="0.02" value="${foc[1]}" ${dis}></div>`)}
    <div class="mo-acts"><button class="btn small" data-moop="move:-1" ${dis} ${i === 0 ? "disabled" : ""}>◀ पहले</button><button class="btn small" data-moop="move:1" ${dis} ${i >= pl.segments.length - 1 ? "disabled" : ""}>बाद में ▶</button><button class="btn small" data-moop="dup" ${dis}>⧉ Duplicate</button><button class="btn small" data-moop="split" ${dis}>✂ दो हिस्से</button>
      <button class="btn small" data-moop="keep" ${dis} ${!off && kept < 2 ? "disabled" : ""}>${off ? "↩ वापस लाओ" : "🗑 हटाओ"}</button><button class="btn small quiet" data-moop="del" title="plan से पूरी तरह मिटाओ" ${dis}>✕ मिटाओ</button></div>
    ${E.canEdit ? `<div class="box" style="margin-top:.6rem"><b>＋ इसके बाद नया cut</b><div class="irow"><select id="mo-addclip">${E.mo.clips.map((c) => `<option value="${c.id}">${esc((libItem(c.id)?.name || "clip").slice(0, 26))}</option>`).join("")}</select><button class="btn small" id="mo-addgo">जोड़ें</button></div><p class="small muted">नई clip/photo चाहिए? बाएँ panel में “+ upload” से जोड़ें, वह इस list में आ जाएगी।</p></div>` : ""}
    <p class="small muted" style="margin-top:.5rem">Delete = हटाओ · Ctrl+Z = वापस · ← → = अगला/पिछला cut (Alt के साथ)</p>
    ${E.moDirty ? `<button class="btn primary" id="mo-go" style="margin-top:.4rem" ${dis}>🎬 बदलावों से video बनाओ</button>` : ""}${full}`;
  $$("[data-moop]", ins).forEach((b) => (b.onclick = () => { const [op, a] = b.dataset.moop.split(":"); moOp(op, i, a == null ? undefined : +a); }));
  const on = (q, ev, fn) => { const el = $(q, ins); if (el) el[ev] = fn; };
  on("#mo-i-clip", "onchange", (e) => moOp("clip", i, e.target.value)); on("#mo-i-fx", "onchange", (e) => moOp("fx", i, e.target.value)); on("#mo-i-speed", "onchange", (e) => moOp("speed", i, e.target.value));
  on("#mo-i-src", "oninput", (e) => { const lab = $("#mo-i-srcv", ins); if (lab) lab.textContent = fmt(+e.target.value); const v = $("#mo-srcv", ins); if (v) { v.pause(); if (v.preload === "none") { v.preload = "metadata"; v.load(); } try { v.currentTime = +e.target.value; } catch { /* not ready yet */ } v.removeAttribute("poster"); } });
  on("#mo-i-src", "onchange", (e) => moOp("src", i, +e.target.value));
  const focus = () => moOp("focus", i, [+$("#mo-i-fx0", ins).value, +$("#mo-i-fy0", ins).value]); on("#mo-i-fx0", "onchange", focus); on("#mo-i-fy0", "onchange", focus);
  on("#mo-srcplay", "onclick", () => { const v = $("#mo-srcv", ins); if (!v) return; if (!v.paused) return v.pause(); const a = +sg.src_in, b = a + sg.dur * (sg.speed || 1); v.playbackRate = clamp(sg.speed || 1, 0.25, 4); const start = () => { v.currentTime = a; v.play().catch(() => {}); }; v.ontimeupdate = () => { if (v.currentTime >= b) v.pause(); }; if (v.readyState >= 1) start(); else { v.preload = "auto"; v.onloadedmetadata = start; v.load(); } });
  on("#mo-insx", "onclick", () => moSelect(null));
  on("#mo-addgo", "onclick", () => moOp("add", i, $("#mo-addclip", ins).value)); on("#mo-go", "onclick", moRender); on("#mo-full", "onclick", moToEditor);
}
function renderTimeline() {
  const body = $("#tl-body", E.root), labels = $("#tl-labels", E.root); if (!body) return;
  if (E.montage) { renderMoTimeline(body, labels); const d = $("#t-dur", E.root); if (d) d.textContent = fmt(E.dur); return; }
  const { esc } = E.ctx; const pps = E.pps; const W = Math.ceil(E.dur * pps) + 80; const fx = E.rs.effects;
  const X = (src) => (src * pps).toFixed(1); const OX = (out) => X(srcOf(out)); const OW = (a, b) => Math.max(6, (srcOf(b) - srcOf(a)) * pps).toFixed(1);
  const step = pps >= 80 ? 0.5 : pps >= 40 ? 1 : pps >= 16 ? 2 : pps >= 8 ? 5 : 10;
  let ruler = ""; for (let t = 0; t <= E.dur; t += step) ruler += `<span style="left:${X(t)}px" class="${t % (step * 5) === 0 ? "maj" : ""}">${t % (step * 5) === 0 ? fmt(t).replace(/\.0$/, "") : ""}</span>`;
  const sel = (type, id) => (E.sel?.type === type && E.sel.id === id ? "sel" : "") + (multiHas(type, id) ? " msel" : "");
  const clipMarks = (E.p.meta?.clips || []).map((c, i) => `<div class="clipmark" style="left:${X(c.start)}px" title="${esc(c.name)}"><span>${i + 1}. ${esc(c.name.replace(/^clip\d+_/, "").slice(0, 16))}</span></div>`).join("");
  const speedRow = (E.speed || []).map((sp) => `<div class="speedblk ${sel("speed", sp.id)}" data-speed="${sp.id}" style="left:${X(sp.start)}px;width:${Math.max(6, (sp.end - sp.start) * pps).toFixed(1)}px" title="${sp.rate}×"><span>${sp.rate}×</span></div>`).join("");
  const segSel = E.sel?.type === "seg" ? segAt(E.sel.id) : null;
  const video = clipMarks + speedRow + segments().map((s) => `<div class="clip ${E.sel?.type === "video" || (segSel && Math.abs(segSel.a - s.a) < 1e-3) ? "sel" : ""}" data-mainclip="${s.a}" style="left:${X(s.a)}px;width:${((s.b - s.a) * pps).toFixed(1)}px"><span>${fmt(s.b - s.a)}</span></div>`).join("")
    + E.splits.filter((x) => !cutAt(x)).map((x) => `<div class="splitmark" style="left:${X(x)}px" title="split ${fmt(x)}"></div>`).join("")
    + E.cuts.map((c) => `<div class="cutblk ${c.enabled === false ? "off" : ""} ${sel("cut", c.id)}" data-cut="${c.id}" style="left:${X(c.start)}px;width:${Math.max(4, (c.end - c.start) * pps).toFixed(1)}px" title="${c.reason} ${fmt(c.start)}–${fmt(c.end)}${c.transition ? " · " + c.transition : ""}"><i class="h l"></i>${c.enabled !== false && morphOn(c) ? `<b class="mcb" title="🌗 morph cut">🌗</b>` : ""}<i class="h r"></i></div>`).join("")
    + E.cuts.filter((c) => c.enabled !== false && trKind(c) !== "none").map((c) => { const w = Math.max(10, trLen(c) * pps); const k = trKind(c);
      return `<div class="trblk ${k.startsWith("x_") ? "x" : "fx"} ${sel("trans", c.id)}" data-trans="${c.id}" style="left:${(c.end * pps - w / 2).toFixed(1)}px;width:${w.toFixed(1)}px" title="${esc(trLabel(k))}${k.startsWith("x_") ? " · " + trLen(c).toFixed(2) + "s" : ""} — खींचें: दूसरे कट पर · किनारे: लंबाई"><i class="h l"></i><span>${k.startsWith("x_") ? "⇄" : "✦"}</span><i class="h r"></i></div>`; }).join("")
    + (E.markIn != null && E.markOut != null ? `<div class="markrange" style="left:${X(E.markIn)}px;width:${((E.markOut - E.markIn) * pps).toFixed(1)}px"></div>` : "");
  const capSelSt = E.sel?.type === "caption" ? captionAt(E.sel.id)?.start : null;
  const caps = captionChunks().map((c) => `<div class="capblk ${capSelSt === c.start ? "sel" : ""} ${rangeBusy(c.start, c.end) ? "busy" : ""}" data-capst="${c.start}" style="left:${X(c.start)}px;width:${Math.max(6, (c.end - c.start) * pps).toFixed(1)}px" title="${esc(c.words.map((w) => w.w).join(" "))}"><span>${esc(c.words.map((w) => w.w).join(" "))}</span></div>`).join("");
  const rowCss = (R, it) => { if (R.n < 2) return ""; const r = R.at.get(it) || 0; const hh = (LANE_H * Math.max(1, R.n * 0.6) - 6) / R.n; return `top:${(3 + r * hh).toFixed(1)}px;bottom:auto;height:${(hh - 2).toFixed(1)}px;`; };
  const laneH = (R) => (R.n < 2 ? LANE_H : Math.round(LANE_H * R.n * 0.6));
  const apTag = (x) => (String(x._id || "").startsWith("ap_") ? `<b class="aptag" title="autopilot ने लगाया">AP</b>` : "");
  const titleEl = (t, R) => `<div class="itm title ${sel("title", t._id)}" data-item="title:${t._id}" style="left:${OX(t.start)}px;width:${OW(t.start, t.end)}px;${rowCss(R, t)}"><i class="h l"></i>${apTag(t)}<span>${esc(t.text)}</span><i class="h r"></i></div>`;
  const hookEl = E.rs.hook.text ? `<div class="itm hook ${sel("hook", "h")}" data-hook="1" style="left:0;width:${OW(0, Math.min(outDur(), E.rs.hook.seconds || 3))}px"><span>HOOK ${esc(E.rs.hook.text)}</span></div>` : "";
  const brollEl = (b, R) => `<div class="itm broll ${sel("broll", b._id)}" data-item="broll:${b._id}" style="left:${OX(b.start)}px;width:${OW(b.start, b.end)}px;${rowCss(R, b)}"><i class="h l"></i>${apTag(b)}<span>${esc(libItem(b.id)?.name || "B-roll")}${b.fit === "pip" ? " · PiP" : ""}${b.speed_ramp?.length > 1 ? " · ⤳" : +b.speed && +b.speed !== 1 ? ` · ${b.speed}×` : ""}${b.mask?.shape ? " · ⬭" : ""}${b.blend_mode && b.blend_mode !== "normal" ? " · " + b.blend_mode : ""}${+b.volume > 0 ? " · 🔊" : ""}${b.blend && b.blend !== "normal" ? " · " + b.blend : ""}${b.platforms?.length ? ` · ${b.platforms.map((x) => ({ youtube: "YT", instagram: "IG", facebook: "FB" }[x])).join("/")}` : ""}</span><i class="h r"></i></div>`;
  const sfxLen = sfxSpan;
  const sfxEl = (s, R) => { const it = libItem(s.id); const w = Math.max(14, sfxLen(s) * pps); return `<div class="itm sfx ${sel("sfx", s._id)}" data-item="sfx:${s._id}" style="left:${OX(s.at)}px;width:${w.toFixed(1)}px;${rowCss(R, s)}" title="${esc(it?.name || "audio")}">${w >= 28 ? `<i class="h l"></i>` : ""}${apTag(s)}${volKfSvg(s, sfxLen(s))}<span>${it?.kind === "music" ? "♪ " : ""}${esc(it?.name || "sfx")} · ${Math.round((s.volume ?? 0.8) * 100)}%${s.speed && s.speed !== 1 ? ` · ${s.speed}×` : ""}${+s.pitch ? ` · ♪${+s.pitch > 0 ? "+" : ""}${+s.pitch}` : ""}</span>${w >= 28 ? `<i class="h r"></i>` : ""}</div>`; };
  const fxEl = (c, R) => `<div class="itm fxc ${c.kind === "filter" ? "filter" : ""} ${c.enabled === false ? "off" : ""} ${sel("fxclip", c._id)}" data-item="fxclip:${c._id}" style="left:${OX(c.start)}px;width:${OW(c.start, c.end)}px;${rowCss(R, c)}"><i class="h l"></i><span>${c.kind === "filter" ? "🎨" : "✨"} ${esc(fxClipLabel(c))}</span><i class="h r"></i></div>`;
  const audio = (fx.music.id ? `<div class="itm music ${sel("music", "m")}" data-item="music:m" style="left:${(clamp(+fx.music.at || 0, 0, Math.max(0, E.dur - 0.5)) * pps).toFixed(1)}px;width:${((E.dur - clamp(+fx.music.at || 0, 0, Math.max(0, E.dur - 0.5))) * pps).toFixed(1)}px">${volKfSvg({ vol_kf: volKfSorted(fx.music).map((q) => ({ t: q.t - clamp(+fx.music.at || 0, 0, Math.max(0, E.dur - 0.5)), v: q.v })).filter((q) => q.t >= 0) }, outDur() - clamp(+fx.music.at || 0, 0, Math.max(0, E.dur - 0.5)))}<span>♪ ${esc(libItem(fx.music.id)?.name || "music")} · ${Math.round(fx.music.volume * 100)}%${fx.music.duck !== false ? " · duck" : ""}</span></div>` : "");
  const shortsRow = E.shorts.map((sc) => `<div class="itm short ${sc.selected === false ? "off" : ""} ${sel("short", sc.id)}" data-item="short:${sc.id}" style="left:${X(sc.start)}px;width:${Math.max(8, (sc.end - sc.start) * pps).toFixed(1)}px"><i class="h l"></i><span>${esc(sc.title || sc.id)} · ${(sc.end - sc.start).toFixed(0)}s</span><i class="h r"></i></div>`).join("");
  const peaks = E.p.meta?.peaks || [];
  const wave = peaks.length ? `<canvas class="wave" width="${Math.ceil(E.dur * pps)}" height="46"></canvas>` : "";
  // whole-video things (logo, frame, LUT/look, zoom, transitions, filter, effects) — each one selectable + deletable
  const gl = [];
  if (fx.watermark?.id) gl.push(["global", "watermark", `Logo · ${libItem(fx.watermark.id)?.name || ""}`]);
  if (fx.frame?.id) gl.push(["global", "frame", `Frame · ${libItem(fx.frame.id)?.name || ""}`]);
  if ((fx.look || "").startsWith("lut:")) gl.push(["global", "lut", `LUT · ${libItem(fx.look.slice(4))?.name || ""}`]);
  else if (fx.look && fx.look !== "none") gl.push(["global", "look", `Look · ${fx.look}`]);
  if (fx.zoom?.enabled) gl.push(["fxglob", "zoom", `Zoom · ${fx.zoom.mode || "punch"}`]);
  if ((fx.transition || "none") !== "none") gl.push(["fxglob", "transition", `Transition · ${(E.ctx.S.presets?.transitions || []).find((t) => t.id === fx.transition)?.label || fx.transition}`]);
  if (Object.keys(fx.grade || {}).length) gl.push(["fxglob", "grade", `Filter · ${E.ctx.S.presets?.catalog?.grade_presets?.[fx.grade_preset]?.label || "custom"}`]);
  if ((fx.stack || []).length) gl.push(["fxglob", "stack", `Effects · ${(fx.stack || []).map((s) => fxDef(s.id)?.label || s.id).join(", ")}`]);
  const gH = gl.length > 2 ? 16 * gl.length + 8 : LANE_H; const gRow = (gH - 6) / Math.max(1, gl.length);
  const ovRow = gl.map(([t, k, l], i) => `<div class="itm glob ${sel(t, k)}" ${t === "global" ? `data-glob="${k}"` : `data-fxglob="${k}"`} style="left:0;width:${(E.dur * pps).toFixed(1)}px;top:${(3 + i * gRow).toFixed(1)}px;bottom:auto;height:${Math.max(10, gRow - 2).toFixed(1)}px"><span>${esc(l)}</span></div>`).join("")
    || `<span class="small muted" style="position:absolute;left:8px;top:14px">Overlay tab से logo/frame/LUT लगाएँ या यहाँ खींचकर छोड़ें</span>`;
  const TC = laneCounts(); const hid = new Set(fx.hidden_tracks || []);
  const lanes = []; // [id, label, html, kind, height]
  const lane = (id, label, items, mk, span, kind, hint) => { const R = rowsOf(items, span); lanes.push([id, label, items.map((x) => mk(x, R)).join("") + (!items.length && hint ? `<span class="small muted lanehint">${hint}</span>` : ""), kind, laneH(R)]); return R; };
  for (let k = TC.text - 1; k >= 0; k--) { const R = lane(`text:${k}`, `T${k + 1} Text`, fx.titles.filter((t) => (t.track || 0) === k), titleEl, (t) => [t.start, t.end], "text"); if (k === 0 && hookEl) lanes[lanes.length - 1][2] += hookEl; }
  for (let k = TC.fx - 1; k >= 0; k--) lane(`fx:${k}`, `FX${k + 1} Effect`, fx.fxclips.filter((c) => (c.track || 0) === k), fxEl, (c) => [c.start, c.end], "fx", k === 0 ? "Effects / Filters यहाँ खींचें या “+ playhead पर”" : "");
  for (let k = TC.broll - 1; k >= 0; k--) lane(`broll:${k}`, `V${k + 2} Overlay`, fx.broll.filter((b) => (b.track || 0) === k), brollEl, (b) => [b.start, b.end], "broll", k === 0 ? "B-roll / sticker / video यहाँ खींचें" : "");
  lanes.push(["global", "पूरे वीडियो पर", ovRow, "global", gH]);
  lanes.push(["video", "V1 Main", video, "video", LANE_H]);
  lanes.push(["captions", "Caption", caps, "captions", LANE_H]);
  lanes.push(["audio", "A1 Voice + Music", wave + audio, "audio", LANE_H]);
  for (let k = 0; k < TC.audio; k++) lane(`audio:${k}`, `A${k + 2} Audio`, fx.sfx.filter((x) => (x.track || 0) === k), sfxEl, (s) => [s.at, s.at + sfxLen(s)], "sfx", k === 0 ? "SFX / music / voice-over यहाँ खींचें" : "");
  if (E.shorts.length) lanes.push(["shorts", "Shorts", shortsRow, "shorts", LANE_H]);
  const canHide = (id) => /^(text|broll|audio|fx):/.test(id);
  // audio lanes: mute / solo / volume — heard in the preview (mix.js) and applied in the render (effects.track_gain)
  const ta = fx.track_audio || (fx.track_audio = {});
  const audioCtl = (id) => { const c = ta[id] || {}; const muted = id === "audio" ? !!c.mute : hid.has(id);
    return `<span class="tla"><button class="lbtn ${muted ? "on" : ""}" ${id === "audio" ? `data-tmute="${id}"` : `data-hidetrack="${id}"`} title="mute">${muted ? "🔇" : "🔊"}</button><button class="lbtn ${c.solo ? "on" : ""}" data-tsolo="${id}" title="solo — सिर्फ़ यही lane सुनें">S</button><input type="range" class="tlvol" data-tvol="${id}" min="0" max="1.5" step="0.05" value="${c.vol ?? 1}" title="lane volume ${Math.round((c.vol ?? 1) * 100)}%"></span>`; };
  labels.innerHTML = `<div class="tl-ruler-l"><span class="row" style="gap:.2rem"><button class="lbtn" data-addtrack="text" title="नया text track">+T</button><button class="lbtn" data-addtrack="fx" title="नया effect track">+FX</button><button class="lbtn" data-addtrack="broll" title="नया overlay/video track">+V</button><button class="lbtn" data-addtrack="audio" title="नया audio track">+A</button></span></div>`
    + lanes.map(([id, l, , k, hh]) => `<div class="tl-l ${hid.has(id) || ta[id]?.mute ? "off" : ""}" data-lane="${id}" style="height:${hh}px"><span class="grow">${l}</span>${k === "audio" || k === "sfx" ? audioCtl(id) : canHide(id) ? `<button class="lbtn" data-hidetrack="${id}" title="छिपाएँ">${hid.has(id) ? "🙈" : "👁"}</button>` : ""}</div>`).join("");
  const tlTouch = () => { touch(); renderTimeline(); MIX.applyVideo(); };
  $$("[data-tmute]", labels).forEach((bt) => (bt.onclick = () => { const id = bt.dataset.tmute; ta[id] = { ...(ta[id] || {}), mute: !ta[id]?.mute }; tlTouch(); }));
  $$("[data-tsolo]", labels).forEach((bt) => (bt.onclick = () => { const id = bt.dataset.tsolo; ta[id] = { ...(ta[id] || {}), solo: !ta[id]?.solo }; tlTouch(); }));
  $$("[data-tvol]", labels).forEach((r) => { r.oninput = () => { const id = r.dataset.tvol; ta[id] = { ...(ta[id] || {}), vol: +r.value }; r.title = `lane volume ${Math.round(+r.value * 100)}%`; MIX.applyVideo(); E.dirty = true; }; r.onchange = () => tlTouch(); r.onpointerdown = (e) => e.stopPropagation(); });
  body.style.width = W + "px";
  body.innerHTML = `<div class="tl-ruler" id="tl-ruler">${ruler}${PRO.tlMarkers(X)}<div class="tl-phead" id="tl-phead" style="left:${X(E.t)}px" title="playhead — खींचें"></div></div>`
    + lanes.map(([id, , html, k, hh]) => `<div class="tl-track ${k} ${hid.has(id) ? "off" : ""}" data-track="${id}" style="height:${hh}px">${html}</div>`).join("")
    + `<div class="tl-play" id="tl-play" style="left:${X(E.t)}px"><b class="tl-grip" title="playhead — खींचें"></b></div>` + PRO.tlDiamonds(E.sel, X);
  $$("[data-addtrack]", labels).forEach((bt) => (bt.onclick = () => { fx.tracks = { ...laneCounts(), ...(fx.tracks || {}) }; fx.tracks[bt.dataset.addtrack] = laneCounts()[bt.dataset.addtrack] + 1; touch(); renderTimeline(); E.ctx.toast("नया track जुड़ा — item उस पर खींचें"); }));
  $$("[data-hidetrack]", labels).forEach((bt) => (bt.onclick = () => { const id = bt.dataset.hidetrack; const hs = new Set(fx.hidden_tracks || []); hs.has(id) ? hs.delete(id) : hs.add(id); fx.hidden_tracks = [...hs]; touch(); renderTimeline(); renderOverlay(); }));
  // Waveform deferred — timeline पहले दिखे, waveform बाद में draw हो
  const cv = $(".wave", body);
  if (cv) { const drawWave = () => { const ctx2 = cv.getContext("2d"); ctx2.fillStyle = "rgba(127,196,138,.45)"; const n = peaks.length; const W2 = cv.width; for (let i = 0; i < n; i++) { const x = i / n * W2, w2 = Math.max(1, W2 / n - 0.5), hh = peaks[i] / 100 * 40; ctx2.fillRect(x, 23 - hh / 2, w2, hh); } }; typeof requestIdleCallback === "function" ? requestIdleCallback(drawWave) : requestAnimationFrame(drawWave); }
  bindTimeline(); bindDrops(); PRO.bindTlMarkers(body); PRO.bindDiamonds(body);
  MIX.rebuild();
  $("#tl-info", E.root).textContent = `${fmt(E.dur)} source → ${fmt(outDur())} output · ${E.cuts.filter((c) => c.enabled !== false).length} कट · ${fx.titles.length} text · ${fx.broll.length} B-roll${fx.fxclips.length ? ` · ${fx.fxclips.length} FX` : ""}`;
  $("#t-dur", E.root).textContent = fmt(E.dur);
}
function renderPlayhead(scrollInto) {
  const x = (E.t * E.pps).toFixed(1) + "px";
  const ph = $("#tl-play", E.root); if (ph) ph.style.left = x;
  const hd = $("#tl-phead", E.root); if (hd) hd.style.left = x;
  $("#t-now", E.root).textContent = fmtF(E.t);
  PRO.refreshKfUi(); PRO.textNow();
  if (scrollInto) { const sc = $("#tl-scroll", E.root); const lw = $("#tl-labels", E.root)?.offsetWidth || 110; const px = E.t * E.pps + lw; if (px > sc.scrollLeft + sc.clientWidth - 40 || px < sc.scrollLeft + lw) sc.scrollLeft = px - lw - 90; }
}
// pointer drag helper (mouse, pen and touch): fn(ev) on every move, done(moved) at the end
function track(e, fn, done, threshold = 3) {
  const x0 = e.clientX, y0 = e.clientY; let moved = false; const id = e.pointerId;
  const mv = (ev) => { if (id != null && ev.pointerId !== id) return; if (!moved && Math.abs(ev.clientX - x0) + Math.abs(ev.clientY - y0) < threshold) return; moved = true; ev.preventDefault?.(); fn(ev, ev.clientX - x0, ev.clientY - y0); };
  const up = (ev) => { if (id != null && ev.pointerId !== id) return; document.removeEventListener("pointermove", mv); document.removeEventListener("pointerup", up); document.removeEventListener("pointercancel", up); document.body.classList.remove("dragging"); done?.(moved, ev); if (moved && E?.rs?.effects?.magnetic) touch(); };
  document.addEventListener("pointermove", mv, { passive: false }); document.addEventListener("pointerup", up); document.addEventListener("pointercancel", up);
  document.body.classList.add("dragging");
}
function bindTimeline() {
  const body = $("#tl-body", E.root); const fx = E.rs.effects;
  const srcAt = (e) => clamp((e.clientX - body.getBoundingClientRect().left) / E.pps, 0, E.dur);
  const scrub = (e) => { const v = $("#pv", E.root); const wasPlaying = v && !v.paused; if (v && wasPlaying) v.pause(); seek(srcAt(e)); track(e, (ev) => seek(srcAt(ev)), () => { if (wasPlaying) v.play(); }, 0); };
  // playhead: grab it anywhere on its line (or its head in the ruler) and drag
  const hd = $("#tl-phead", body); if (hd) hd.onpointerdown = (e) => { if (e.button > 0) return; e.preventDefault(); e.stopPropagation(); scrub(e); };
  // the line itself: dragging moves the playhead; a plain click goes to whatever is under it (an item at the playhead stays clickable)
  const grip = $("#tl-play .tl-grip", body); if (grip) grip.onpointerdown = (e) => { if (e.button > 0) return; e.preventDefault(); e.stopPropagation();
    const v = $("#pv", E.root); const wasPlaying = v && !v.paused;
    track(e, (ev) => { if (wasPlaying && !v.paused) v.pause(); seek(srcAt(ev)); }, (moved, ev) => {
      if (moved) { if (wasPlaying) v.play(); return; }
      const under = document.elementsFromPoint(e.clientX, e.clientY).find((x) => !x.closest(".tl-play") && x.closest(".ed-tl-body"));
      if (!under) return; const init = { bubbles: true, cancelable: true, clientX: e.clientX, clientY: e.clientY, button: 0, pointerId: 999, pointerType: e.pointerType };
      under.dispatchEvent(new PointerEvent("pointerdown", init)); document.dispatchEvent(new PointerEvent("pointerup", init)); }, 3); };
  // ruler + empty lane space: click / drag = move the playhead (touch: a tap, so the timeline can still be scrolled)
  body.onpointerdown = (e) => {
    if (e.button > 0 || e.target.closest(".itm,.cutblk,.capblk,.h,.clip,.speedblk,.tl-play,.tl-phead,.kfd,.tlmk")) return;
    if (e.pointerType === "touch" && !e.target.closest(".tl-ruler")) { const x0 = e.clientX, y0 = e.clientY; const up = (ev) => { document.removeEventListener("pointerup", up); if (Math.abs(ev.clientX - x0) + Math.abs(ev.clientY - y0) < 8) seek(srcAt(ev)); }; document.addEventListener("pointerup", up); return; }
    e.preventDefault(); scrub(e);
  };
  $$(".cutblk", body).forEach((el) => { el.onpointerdown = (e) => { e.stopPropagation(); const c = E.cuts.find((x) => x.id === el.dataset.cut); if (e.target.classList.contains("h")) return dragEdge(e, c, e.target.classList.contains("l") ? "start" : "end", "src"); select({ type: "cut", id: c.id }); };
    el.ondblclick = () => { const c = E.cuts.find((x) => x.id === el.dataset.cut); c.enabled = c.enabled === false; touch(); }; });
  $$(".speedblk", body).forEach((el) => (el.onpointerdown = (e) => { e.stopPropagation(); select({ type: "speed", id: el.dataset.speed }); }));
  $$(".capblk", body).forEach((el) => (el.onpointerdown = (e) => { e.stopPropagation(); const st = +el.dataset.capst; select({ type: "caption", id: st }); const c = captionAt(st); seek(c ? c.start + Math.min(0.2, (c.end - c.start) / 3) : st); }));
  // main video: click = select that piece and put the playhead there (so ✂ / S splits it right where you clicked)
  $$("[data-trans]", body).forEach((el) => (el.onpointerdown = (e) => transDown(e, el)));
  $$("[data-mainclip]", body).forEach((el) => (el.onpointerdown = (e) => { if (e.target.closest(".cutblk") || e.target.closest(".trblk")) return; e.stopPropagation(); seek(srcAt(e)); select({ type: "seg", id: +el.dataset.mainclip }); }));
  $$("[data-hook]", body).forEach((el) => (el.onpointerdown = (e) => { e.stopPropagation(); select({ type: "hook", id: "h" }); seek(0); }));
  $$("[data-glob]", body).forEach((el) => (el.onpointerdown = (e) => { e.stopPropagation(); select({ type: "global", id: el.dataset.glob }); }));
  $$("[data-fxglob]", body).forEach((el) => (el.onpointerdown = (e) => { e.stopPropagation(); select({ type: "fxglob", id: el.dataset.fxglob }); }));
  $$(".itm[data-item]", body).forEach((el) => (el.onpointerdown = (e) => {
    if (e.button > 0) return; e.stopPropagation();
    const [type, id] = el.dataset.item.split(":");
    if (type === "music") return select({ type: "music", id: "m" });
    if (type === "short") { const sc = E.shorts.find((x) => x.id === id); select({ type, id }); E.shortsDirty = true;
      if (e.target.classList.contains("h")) return dragEdge(e, sc, e.target.classList.contains("l") ? "start" : "end", "src"); return dragMove(e, sc, "short"); }
    const it = itemOf(type, id); if (!it) return;
    if ((e.shiftKey || e.ctrlKey || e.metaKey) && MULTI_TYPES.includes(type)) { multiToggle(type, id); return select(E.multi.length ? E.multi[E.multi.length - 1] : (multiHas(type, id) || !E.multi.length ? { type, id } : E.sel)); }
    if (!multiHas(type, id)) E.multi = [];                         // a plain click on something else ends the group
    if (E.sel?.type !== type || E.sel?.id !== id) select({ type, id });
    if (e.target.classList.contains("h")) return dragEdge(e, it, e.target.classList.contains("l") ? "start" : "end", "out", type);
    dragMove(e, it, type);
  }));
}
function itemOf(type, id) { const fx = E.rs.effects; return ({ title: fx.titles, broll: fx.broll, sfx: fx.sfx, fxclip: fx.fxclips }[type] || []).find((x) => x._id === id); }
// ── several items at once: Shift / Ctrl + click adds to the selection, then move / copy / delete them together ──
const MULTI_TYPES = ["title", "broll", "sfx", "fxclip"];
function multiList() { const m = (E.multi || []).filter((x) => itemOf(x.type, x.id)); E.multi = m; return m; }
function multiHas(type, id) { return (E.multi || []).some((x) => x.type === type && x.id === id); }
function multiItems() { return multiList().map((x) => ({ ...x, it: itemOf(x.type, x.id) })); }
function itemSpan(type, it) { return type === "sfx" ? [+it.at, +it.at + sfxSpan(it)] : [+it.start, +it.end]; }
function itemShift(type, it, d) { if (type === "sfx") it.at = +Math.max(0, it.at + d).toFixed(2); else { const len = it.end - it.start; it.start = +Math.max(0, it.start + d).toFixed(2); it.end = +(it.start + len).toFixed(2); } }
function arrOf(type) { const fx = E.rs.effects; if (type === "fxclip") fx.fxclips = fx.fxclips || []; return { title: fx.titles, broll: fx.broll, sfx: fx.sfx, fxclip: fx.fxclips }[type]; }
function multiToggle(type, id) { const m = multiList(); const i = m.findIndex((x) => x.type === type && x.id === id);
  if (i >= 0) m.splice(i, 1); else { if (!m.length && E.sel && MULTI_TYPES.includes(E.sel.type) && !(E.sel.type === type && E.sel.id === id)) m.push({ type: E.sel.type, id: E.sel.id }); m.push({ type, id }); }
  E.multi = m.length > 1 ? m : []; }
function selectedSet() { const m = multiList(); if (m.length > 1) return m.map((x) => ({ ...x })); return E.sel && MULTI_TYPES.includes(E.sel.type) && selItem() ? [{ type: E.sel.type, id: E.sel.id }] : []; }
function selectAllItems(fromPlayhead) { const ot = outOf(E.t); const all = [];
  for (const type of MULTI_TYPES) for (const it of arrOf(type) || []) { if (isLockedItem(type, it)) continue; if (!fromPlayhead || itemSpan(type, it)[0] >= ot - 0.01) all.push({ type, id: it._id }); }
  if (!all.length) return E.ctx.toast(fromPlayhead ? "playhead के बाद कोई item नहीं" : "timeline पर कोई item नहीं");
  E.multi = all.length > 1 ? all : []; select(all[0]); E.ctx.toast(`${all.length} items चुने — खींचकर साथ खिसकाएँ, Ctrl+C copy, Del हटाएँ`); }
function isLockedItem(type, it) { return false; }
// Ctrl+C / Ctrl+X: the chosen items, as they are (kept for this browser, so they can be pasted into another video too)
function copyItems(cut) { const set = selectedSet(); if (!set.length) return E.ctx.toast("पहले timeline पर item चुनें (Shift+click से कई)");
  const items = set.map((x) => ({ type: x.type, data: JSON.parse(JSON.stringify(itemOf(x.type, x.id))) })); const t0 = Math.min(...items.map((x) => itemSpan(x.type, x.data)[0]));
  E.clipb = { t0, items }; try { localStorage.setItem("vividora_clipb", JSON.stringify(E.clipb)); } catch { /* private window */ }
  if (cut) { if (!E.canEdit) return; for (const x of set) removeItem(x.type, x.id); E.multi = []; touch(); select(null); }
  E.ctx.toast(`${items.length} item ${cut ? "cut" : "copy"} — playhead रखकर Ctrl+V`); }
function removeItem(type, id) { const fx = E.rs.effects; const k = { title: "titles", broll: "broll", sfx: "sfx", fxclip: "fxclips" }[type]; fx[k] = (fx[k] || []).filter((t) => t._id !== id); }
// Ctrl+V: at the playhead — the earliest copied item starts there, the others keep their distance
function pasteItems() { if (!E.canEdit) return; let c = E.clipb; if (!c) { try { c = JSON.parse(localStorage.getItem("vividora_clipb") || "null"); } catch { c = null; } }
  if (!c?.items?.length) return E.ctx.toast("पहले कुछ copy करें (Ctrl+C)"); const ot = outOf(E.t); const total = outDur(); const added = []; let skipped = 0;
  for (const x of c.items) { if (!MULTI_TYPES.includes(x.type)) continue; const d = JSON.parse(JSON.stringify(x.data));
    if (d.id && ["broll", "sfx"].includes(x.type) && !libItem(d.id)) { skipped++; continue; }                    // from another workspace: the file is not here
    d._id = uid(); delete d._vz; delete d._sup; delete d.auto; const [a, b] = itemSpan(x.type, d); const st = +(ot + (a - c.t0)).toFixed(2); if (st >= total - 0.1) { skipped++; continue; }
    if (x.type === "sfx") d.at = st; else { d.start = st; d.end = +Math.min(total, st + (b - a)).toFixed(2); }
    arrOf(x.type).push(d); added.push({ type: x.type, id: d._id }); }
  if (!added.length) return E.ctx.toast(skipped ? "paste नहीं हुआ — playhead video के आख़िर में है या file इस Library में नहीं" : "कुछ paste करने को नहीं");
  touch(); E.multi = added.length > 1 ? added : []; select(added[0]); E.ctx.toast(`${added.length} item paste हुए${skipped ? ` (${skipped} छूटे)` : ""}`); }
// delete the chosen items; ripple = everything after them on the same track slides left into the gap
function deleteItems(ripple) { if (!E.canEdit) return; const set = selectedSet(); if (!set.length) return false;
  const gone = set.map((x) => { const it = itemOf(x.type, x.id); const [a, b] = itemSpan(x.type, it); return { ...x, a, b, track: it.track || 0 }; });
  for (const g of gone) removeItem(g.type, g.id);
  if (ripple) for (const g of gone.sort((p, q) => q.a - p.a)) for (const it of arrOf(g.type) || []) if ((it.track || 0) === g.track && itemSpan(g.type, it)[0] >= g.b - 0.01) itemShift(g.type, it, -(g.b - g.a));
  E.multi = []; touch(); select(null); E.ctx.toast(`${gone.length} item हटे${ripple ? " — बाद वाले आगे खिसक आए" : ""}`); return true; }
function multiHtml(dis) { const m = multiItems(); const [a, b] = [Math.min(...m.map((x) => itemSpan(x.type, x.it)[0])), Math.max(...m.map((x) => itemSpan(x.type, x.it)[1]))]; const n = (t) => m.filter((x) => x.type === t).length;
  return `<h3>${m.length} items चुने हैं</h3><div class="ikv"><span>कहाँ</span><b>${fmt(a)} – ${fmt(b)}</b></div>
    <p class="small muted">${[["title", "text"], ["broll", "clip / photo / sticker"], ["sfx", "sound"], ["fxclip", "effect"]].filter(([t]) => n(t)).map(([t, l]) => `${n(t)} ${l}`).join(" · ")}</p>
    <div class="mo-acts"><button class="btn small" data-mu="copy">📋 Copy</button><button class="btn small" data-mu="cut" ${dis}>✂ Cut</button><button class="btn small" data-mu="here" ${dis} title="पूरा group playhead पर ले आओ">⇤ playhead पर</button>
      <button class="btn small" data-mu="l" ${dis}>◀ 0.1s</button><button class="btn small" data-mu="r" ${dis}>0.1s ▶</button><button class="btn small" data-mu="del" ${dis}>🗑 हटाएँ</button><button class="btn small" data-mu="rip" ${dis} title="हटाएँ और बाद वाले items को खाली जगह में खिसका दें (Shift+Del)">🗑⇤ हटाएँ + जगह भरें</button><button class="btn small quiet" data-mu="none">चुनाव हटाएँ</button></div>
    <p class="small muted" style="margin-top:.5rem">किसी भी चुने item को खींचें — सब साथ चलेंगे। Shift+click = जोड़ें/हटाएँ · Ctrl+A = सब · Shift+A = playhead के बाद के सब · Ctrl+C / Ctrl+X / Ctrl+V · Shift+Del = जगह भरकर हटाएँ</p>`; }
function multiBind(ins) { $$("[data-mu]", ins).forEach((b) => (b.onclick = () => { const k = b.dataset.mu; const m = multiItems();
  if (k === "copy") return copyItems(false); if (k === "cut") return copyItems(true); if (k === "del") return deleteItems(false); if (k === "rip") return deleteItems(true); if (k === "none") { E.multi = []; return select(E.sel); }
  const a = Math.min(...m.map((x) => itemSpan(x.type, x.it)[0])); const d = k === "here" ? outOf(E.t) - a : k === "l" ? -0.1 : 0.1; const dd = Math.max(d, -a);
  for (const x of m) itemShift(x.type, x.it, dd); touch(); renderTimeline(); renderInspector(); })); }
// snap a time (output clock) to the playhead / other item edges when within ~7px
function snapOut(t, self) {
  const fx = E.rs.effects; const tol = 7 / E.pps; const cands = [0, outOf(E.t), outDur()];
  for (const arr of [fx.titles, fx.broll, fx.fxclips]) for (const x of arr) if (x !== self) cands.push(x.start, x.end);
  let best = t, bd = tol; for (const c of cands) { const d = Math.abs(srcOf(c) - srcOf(t)); if (d < bd) { bd = d; best = c; } } return best;
}
function dragEdge(e, it, key, clock, type) {
  if (!E.canEdit) return; const pps = E.pps; e.preventDefault();
  if (type === "sfx") { // audio clip: left edge trims the start, right edge sets the length
    const sp0 = clamp(+it.speed || 1, 0.5, 2); const len0 = it.dur || (libItem(it.id)?.meta?.duration || 1) / sp0, at0 = it.at, trim0 = it.trim || 0;
    return track(e, (ev, dx) => { const d = dx / pps;
      if (key === "start") { const dd = clamp(d, -trim0 / sp0, len0 - 0.1); it.at = +(at0 + dd).toFixed(2); it.trim = +(trim0 + dd * sp0).toFixed(2); it.dur = +(len0 - dd).toFixed(2); }
      else it.dur = +clamp(len0 + d, 0.1, 600).toFixed(2);
      renderTimeline(); renderInspector(); }, (m) => { if (m) touch(); }, 1);
  }
  const v0 = it[key];
  track(e, (ev, dx) => { let t = (clock === "src" ? v0 : srcOf(v0)) + dx / pps; t = clamp(t, 0, E.dur); if (clock === "out") t = snapOut(outOf(t), it);
    if (key === "start") it.start = +Math.min(t, it.end - 0.1).toFixed(2); else it.end = +Math.max(t, it.start + 0.1).toFixed(2); renderTimeline(); renderInspector(); },
  (m) => { if (m) { if (it.reason) { /* a cut */ } touch(); } }, 1);
}
function dragMove(e, it, type) {
  if (!E.canEdit) return; const pps = E.pps; const s0 = type === "sfx" ? it.at : it.start; const len = type === "sfx" ? 0 : it.end - it.start; let moved = false;
  if (multiList().length > 1 && multiHas(type, it._id)) { // the whole group moves by the same amount (tracks stay)
    const grp = multiItems().map((x) => ({ ...x, s0: itemSpan(x.type, x.it)[0] })); const first = Math.min(...grp.map((g) => g.s0));
    return track(e, (ev, dx) => { let s = outOf(clamp(srcOf(s0) + dx / pps, 0, E.dur)); const ss = snapOut(s, it); if (ss !== s && !grp.some((g) => g.it !== it && (Math.abs(g.it.start - ss) < 1e-6 || Math.abs(g.it.end - ss) < 1e-6))) s = ss;
      const d = Math.max(s - s0, -first); for (const g of grp) { const len2 = g.type === "sfx" ? 0 : g.it.end - g.it.start; const st = +(g.s0 + d).toFixed(2); if (g.type === "sfx") g.it.at = st; else { g.it.start = st; g.it.end = +(st + len2).toFixed(2); } }
      renderTimeline(); renderInspector(); }, (m) => { if (m) { touch(); renderOverlay(); } }); }
  const want = { title: "text", broll: "broll", sfx: "audio", fxclip: "fx" }[type];
  track(e, (ev, dx) => { moved = true;
    if (type === "short") { const st = clamp(s0 + dx / pps, 0, E.dur - len); it.start = +st.toFixed(2); it.end = +(st + len).toFixed(2); }
    else { let s = outOf(clamp(srcOf(s0) + dx / pps, 0, E.dur)); const ss = snapOut(s, it); if (ss !== s) s = ss; else if (len) { const se = snapOut(s + len, it); if (se !== s + len) s = se - len; }
      s = clamp(s, 0, Math.max(0, outDur() - len));
      if (type === "sfx") it.at = +s.toFixed(2); else { it.start = +s.toFixed(2); it.end = +(s + len).toFixed(2); } }
    // up/down: move to another track of the same kind
    if (want) { const ln = document.elementsFromPoint(ev.clientX, ev.clientY).map((x) => x.closest?.("[data-track],[data-lane]")).find(Boolean); const lane = ln?.dataset.track || ln?.dataset.lane || "";
      const [k, n] = lane.split(":"); if (k === want && n != null && +n !== (it.track || 0)) it.track = +n; }
    renderTimeline(); renderInspector(); },
  (m) => { if (m) { touch(); renderOverlay(); } });
}
// ✂ / S: split the selected item at the playhead; with nothing (or the main video) selected, split the main video there
function splitAtPlayhead() {
  if (!E.canEdit) return;
  const sel = E.sel; const it = sel && selItem(); const ot = outOf(E.t);
  if (sel && it && ["title", "broll", "sfx", "fxclip"].includes(sel.type)) {
    const b = splitItem(it, sel.type);
    if (b) { touch(); select({ type: sel.type, id: b._id }); E.ctx.toast("✂ दो हिस्से बने"); return; }
    const [a, e] = sel.type === "sfx" ? [it.at, it.at + sfxSpan(it)] : [it.start, it.end];
    E.ctx.toast(`playhead ${fmt(ot)} पर है, चुना item ${fmt(a)}–${fmt(e)} पर — playhead को उस item के ऊपर लाएँ`); return;
  }
  if (sel && it && sel.type === "short") { if (E.t <= it.start + 0.5 || E.t >= it.end - 0.5) return E.ctx.toast("playhead इस Short के बीच रखें"); const b = { ...JSON.parse(JSON.stringify(it)), id: "m" + uid().slice(0, 4), start: +E.t.toFixed(2) }; it.end = +E.t.toFixed(2); E.shorts.push(b); E.shortsDirty = true; touch(); select({ type: "short", id: b.id }); return; }
  const t = +E.t.toFixed(3);
  if (cutAt(t)) return E.ctx.toast("playhead कटे हुए (लाल) हिस्से पर है — उसके बाहर रखें");
  const s = segAt(t); if (!s || t - s.a < 0.05 || s.b - t < 0.05) return E.ctx.toast("यहाँ पहले से split है");
  E.splits.push(t); touch(); select({ type: "seg", id: t }); E.ctx.toast("✂ Main video यहाँ से दो हिस्सों में — हिस्सा चुनकर Del से हटा सकते हैं");
}
// ---------- top / export ----------
function renderTop() {
  const ST = { review_cuts: "कट जाँचें", rendering: "render हो रहा है…", review_output: "मंज़ूरी बाकी", approved: "मंज़ूर", failed: "रुक गया" };
  const el = $("#ed-status", E.root); if (el) el.textContent = ST[E.p.status] || E.p.status;
  // Export button हमेशा चालू रहे — render चल रहा हो तब भी नई settings देख सकते हैं
  const b = $("#ed-export", E.root); if (b) b.disabled = false;
  E.root.classList.toggle("ed-locked", !!E.locked);
  renderJobs();
}
async function loadPublishData() {
  const { api } = E.ctx;
  try { const [c, pubs] = await Promise.all([api("GET", "/connections"), api("GET", `/projects/${E.pid}/publications`)]); E.conns = c; E.pubs = pubs; } catch { E.conns = { connections: [], setup: {} }; E.pubs = []; }
  if (E.exportOpen) renderExport();
  clearTimeout(E.pubT);
  if (E.exportOpen && (E.pubs || []).some((x) => x.status === "queued")) E.pubT = setTimeout(loadPublishData, 4000);
}
const PLAT = { youtube: "YouTube", instagram: "Instagram", facebook: "Facebook", tiktok: "TikTok" };
// what the Export dialog shows, as a string: a background refresh (job progress polling) rebuilds the dialog only when
// this changes — otherwise the list would jump back to the top, close "Advanced" and restart a playing video every few seconds
function exportSig() {
  const p = E.p; const job = p.jobs?.find((j) => j.kind === "render" && ["running", "queued"].includes(j.status));
  return JSON.stringify([p.status, job ? [job.id, job.status] : 0, p.assets.filter((a) => ["render", "subtitle"].includes(a.kind)).map((a) => [a.id, a.meta?.signature || ""]),
    (E.pubs || []).map((x) => [x.id, x.status]), (p.meta?.publish_plan || []).length, p.meta?.archived_at || "", JSON.stringify(p.render_sigs || {}), !!E.pubFor,
    (p.jobs || []).filter((j) => ["montage", "montage_plan"].includes(j.kind) && ["running", "queued"].includes(j.status)).map((j) => j.id)]);
}
function renderExport(fromPoll) {
  const m = $("#ed-modal", E.root); const { esc, S, api, toast, load } = E.ctx; const p = E.p;
  if (!E.exportOpen) { m.hidden = true; m.innerHTML = ""; E.pubFor = null; E.expSig = ""; return; }
  const sig = exportSig(); const oldBox = m.querySelector(".modal.exportbox");
  if (fromPoll === true && oldBox && sig === E.expSig) {   // nothing new: just move the progress bar
    const job = p.jobs?.find((j) => j.kind === "render" && ["running", "queued"].includes(j.status)); const bar = $("#exp-job-bar", m), sub = $("#exp-job-sub", m);
    if (job && bar) bar.style.width = (job.progress || 0) + "%"; if (job && sub) sub.textContent = jobSub(job);
    return;
  }
  E.expSig = sig;
  // a real rebuild keeps the user's place and what they ticked but have not rendered yet
  const keepTop = oldBox ? oldBox.scrollTop : 0;
  if (oldBox && !E.montage) { const cb = $$("input[name=preset]", m); if (cb.length) E.rs.presets = cb.filter((i) => i.checked).map((i) => i.value); const fo = $("#focus", m); if (fo) E.rs.focus_x = fo.value === "auto" ? "auto" : +fo.value; }
  if (!E.conns) { E.conns = { connections: [], setup: {} }; E.pubs = []; loadPublishData(); }
  const outs = p.assets.filter((a) => a.kind === "render"); const job = p.jobs?.find((j) => j.kind === "render" && ["running", "queued"].includes(j.status));
  const fx = E.rs.effects; const summary = [E.cuts.filter((c) => c.enabled !== false).length + " कट", styleOf()?.label, fx.zoom.enabled && "zoom", fx.look !== "none" && ("look " + fx.look.replace(/^lut:.*/, "LUT")), fx.music.id && "music", fx.broll.length && fx.broll.length + " B-roll", fx.titles.length && fx.titles.length + " text", fx.watermark.id && "logo"].filter(Boolean).join(" · ");
  m.hidden = false;
  m.innerHTML = `<div class="modal exportbox"><div class="row between"><h2>Export</h2><button class="ibtn" id="mx">✕</button></div>
    <p class="small muted">${esc(summary)} · output ${fmt(outDur())}</p>
    ${E.montage ? "" : exportAdvHtml().split("\u0000")[0]}
    ${E.montage && E.mo ? (() => { const mo = E.mo; const o = (v, cur, l) => `<option value="${v}" ${String(cur || "") === String(v) ? "selected" : ""}>${l}</option>`; const dis = E.canEdit ? "" : "disabled";
      const plats = (S.presets?.platforms || []); const busy = p.jobs?.some((j) => ["montage", "montage_plan"].includes(j.kind) && ["running", "queued"].includes(j.status));
      return `<div class="box" id="mox-main" style="margin:.4rem 0"><b>Video का size और quality</b>
        <div class="irow" style="margin-top:.4rem">${field("Format (platform)", `<select id="mox-preset" ${dis}>${plats.map((x) => o(x.id, mo.preset, esc(x.label))).join("")}</select>`)}
          ${field("Size (pixel)", `<select id="mox-size" ${dis}>${o("", mo.size, "platform की (default)")}${o("720p", mo.size, "720p")}${o("1080p", mo.size, "1080p (Full HD)")}${o("1440p", mo.size, "1440p (2K)")}${o("2160p", mo.size, "2160p (4K)")}</select>`)}
          ${field("Quality", `<select id="mox-quality" ${dis}>${o("draft", mo.quality || "standard", "Draft — 720p, जल्दी")}${o("standard", mo.quality || "standard", "Standard")}${o("high", mo.quality || "standard", "High — सबसे साफ़, धीमा")}</select>`)}</div>
        <div class="row" style="margin-top:.5rem;gap:.5rem;flex-wrap:wrap"><button class="btn primary" id="mox-go" ${dis} ${busy ? "disabled" : ""}>${busy ? "बन रहा है…" : "इन settings से video बनाओ"}</button><span class="small muted">cut और effects वही रहते हैं, सिर्फ़ size / quality / format बदलता है। Draft में size हमेशा 720p रहता है।</span></div></div>`; })() : ""}
    ${E.montage ? "" : `<div class="box pfbox"><div class="row between"><b>✈ Platform check</b><button class="btn small quiet" id="pf-run">जाँचें</button></div><div id="pf-list" class="small">${pfHtml()}</div></div>`}
    ${E.montage ? "" : `<div class="ifield"><label>कहाँ के लिए <button class="btn small quiet" id="prs-all" style="margin-left:.5rem;padding:2px 8px;font-size:.75rem">सब चुनें</button><button class="btn small quiet" id="prs-none" style="padding:2px 8px;font-size:.75rem">कोई नहीं</button></label><div class="choices">${(S.presets?.platforms || []).map((pl) => `<label class="chip ${E.rs.presets.includes(pl.id) ? "on" : ""}"><input type="checkbox" name="preset" value="${pl.id}" ${E.rs.presets.includes(pl.id) ? "checked" : ""}>${esc(pl.label)}</label>`).join("")}</div></div>
    <div class="irow">${field("9:16 में चेहरा", `<select id="focus"><option value="0.5" ${E.rs.focus_x == 0.5 ? "selected" : ""}>बीच</option><option value="0.25" ${E.rs.focus_x == 0.25 ? "selected" : ""}>बाएँ</option><option value="0.75" ${E.rs.focus_x == 0.75 ? "selected" : ""}>दाएँ</option><option value="auto" ${E.rs.focus_x === "auto" ? "selected" : ""}>🎯 Auto (smart)</option></select>`)}<button class="btn small quiet" id="mf-analyze" title="AI-powered per-format smart reframing analysis">🎯 Analyze</button></div>
    <div id="mf-info" class="small muted" style="margin:-0.3rem 0 0.5rem 0">${E.mfAnalysis ? mfInfoHtml() : "Auto: हर format के लिए face-tracking से best crop लगेगा"}</div>
    ${exportAdvHtml().split("\u0000")[1]}`}
    ${job ? `<div class="box" style="background:var(--blue-bg,#e8f0fe);color:var(--blue-fg,#1a73e8);padding:0.5rem 1rem;border-radius:8px;margin:0.5rem 0"><div class="row between"><span>⏳ Render चल रहा है — editing जारी रखें</span>${E.canEdit ? `<button class="btn small quiet" data-jcancel="${job.id}">✕ रद्द</button>` : ""}</div><div class="progress" style="margin-top:0.3rem"><i id="exp-job-bar" style="width:${job.progress || 0}%"></i></div><p class="small muted" id="exp-job-sub">${esc(jobSub(job))}</p></div>` : ""}
    ${outs.length ? `<h3>तैयार वीडियो</h3><div class="outputs">${outs.map((a) => { const pl = S.presets?.platforms.find((x) => x.id === a.label); const srt = p.assets.find((s) => s.kind === "subtitle" && s.label === a.label);
      return `<div class="output ${a.meta.height > a.meta.width ? "vertical" : ""}"><video src="${a.url}" controls playsinline preload="metadata"></video><div class="row between"><b>${esc(a.label?.startsWith("short-") ? (a.meta.title || a.label) : pl ? pl.label : a.label)}</b><span class="muted small">${fmt(a.meta.duration)}${a.meta.height ? ` · ${a.meta.height > a.meta.width ? a.meta.width : a.meta.height}p` : ""}${a.meta.codec && a.meta.codec !== "h264" ? ` · ${a.meta.codec.toUpperCase()}` : ""}${a.size ? ` · ${mb(a.size)}` : ""}</span></div>${sigBadge(a)}<div class="row"><a class="btn small" href="${a.url}&download=1">download</a>${srt ? `<a class="btn quiet small" href="${srt.url}&download=1">SRT</a>` : ""}${p.status === "approved" && E.canEdit && (E.conns?.connections || []).length ? `<button class="btn small primary" data-pub="${a.id}">Publish</button>` : ""}${E.canEdit ? `<button class="btn small quiet" data-rvnew="${a.id}" title="client को link भेजें — बिना login देखे और समय पर comment करे">🔗 Review link</button>` : ""}</div>
        ${(E.pubs || []).filter((x) => x.asset_id === a.id).map((x) => `<div class="small pubrow ${x.status}">${PLAT[x.platform] || x.platform}: ${x.status === "done" ? `<a href="${x.url}" target="_blank" rel="noopener">${esc(x.url || "हो गया")}</a>` : x.status === "failed" ? `<span class="muted">असफल — ${esc((x.error || "").slice(0, 120))}</span>` : "upload हो रहा…"}</div>`).join("")}</div>`; }).join("")}</div>` : ""}
    ${reviewBoxHtml()}
    ${(p.meta?.publish_plan || []).length && !E.pubFor ? `<div class="box" id="pplan"><div class="row between"><h3 style="margin:0">✈ Autopilot publish plan</h3>${p.status === "approved" && E.canEdit ? `<button class="btn primary small" id="pplan-go">सब publish करें</button>` : `<span class="small muted">${p.status === "approved" ? "" : "मंज़ूरी के बाद"}</span>`}</div>
      <div class="irow"><button class="btn small" id="pplan-slots" ${E.canEdit ? "" : "disabled"}>⏱ posting slots से समय भरें</button><button class="btn small quiet" id="pplan-now" ${E.canEdit ? "" : "disabled"}>सब अभी</button><span class="small muted">slots: Settings → Schedule</span></div>
      <ul class="plist">${p.meta.publish_plan.map((it, i) => `<li><input type="checkbox" data-pp="${i}" ${it.selected !== false ? "checked" : ""}><div class="grow" style="min-width:0"><b class="small">${PLAT[it.platform]} · ${esc(it.label)}</b><br><input class="small" data-ppt="${i}" value="${esc(it.title)}" style="width:100%"><label class="small muted">कब: <input type="datetime-local" data-ppw="${i}" value="${it.when ? toLocalInput(it.when) : ""}"> <span>${it.when ? "" : "(अभी)"}</span></label><details class="small"><summary class="muted">description / tags बदलें</summary><textarea class="small" data-ppd="${i}" rows="4" style="width:100%">${esc(it.description || "")}</textarea><input class="small" data-ppg="${i}" value="${esc((it.tags || []).join(", "))}" placeholder="tags, comma से" style="width:100%"></details></div></li>`).join("")}</ul>
      <p class="small muted">title/description AI ने transcript से लिखे — बदलना हो तो यहीं बदलें; अलग से publish करने के लिए ऊपर हर output का Publish button।</p></div>` : ""}
    ${E.pubFor ? publishForm(E.pubFor) : ""}
    <div class="row between" style="margin-top:1rem"><span class="small muted">${p.status === "review_output" && S.user.role !== "admin" ? "मंज़ूरी admin देंगे" : p.status === "approved" ? `मंज़ूर ✓ ${p.meta?.archived_at ? `· archived (${esc(p.meta.archive || "")}) <button class="btn small quiet" id="restore">raw वापस लाएँ</button>` : E.canEdit ? `<button class="btn small quiet" id="archive" title="raw files को Drive/archive पर भेजें, server खाली">☁ archive</button>` : ""}` : ""}</span>
      <span class="row">${p.status === "review_output" && S.user.role === "admin" ? `<button class="btn" id="approve">मंज़ूरी दें</button>` : ""}${E.canEdit && !E.montage ? `<button class="btn primary" id="go-render">${allFresh(outs) ? "दोबारा render (बदलाव नहीं)" : outs.length ? "दोबारा render" : "render करें"}</button>` : ""}</span></div></div>`;
  { const nb = m.querySelector(".modal.exportbox"); if (nb && keepTop) nb.scrollTop = keepTop; }
  $("#mx", m).onclick = () => { E.exportOpen = false; renderExport(); };
  $$("[data-jcancel]", m).forEach((b) => (b.onclick = () => cancelJob(b.dataset.jcancel, b)));
  $$("[data-pub]", m).forEach((b) => (b.onclick = () => { const a = p.assets.find((x) => x.id === b.dataset.pub); E.pubFor = { asset: a, title: "", description: "", tags: "", conn: "", privacy: "private", when: "" }; renderExport(); $("#pubform", m)?.scrollIntoView({ behavior: "smooth" }); }));
  bindPublishForm(m);
  bindReview(m);
  const pfr = $("#pf-run", m); if (pfr) pfr.onclick = async () => { await flush(); try { E.pf = await api("GET", `/projects/${E.pid}/preflight?presets=${encodeURIComponent((E.rs.presets || []).join(","))}`); $("#pf-list", m).innerHTML = pfHtml(); bindPf(m); } catch (e) { toast(e.message); } };
  if (!E.pf && pfr) pfr.click(); else bindPf(m);
  for (const [id, now] of [["#pplan-slots", false], ["#pplan-now", true]]) { const b = $(id, m); if (b) b.onclick = async () => { try { const r = await api("POST", `/projects/${E.pid}/publish-plan/schedule`, { now }); p.meta.publish_plan = r.items; renderExport(); toast(now ? "सब तुरंत publish होंगे" : "समय भरे गए — बदल सकते हैं"); } catch (e) { toast(e.message); } }; }
  const pg = $("#pplan-go", m); if (pg) pg.onclick = async () => { const items = p.meta.publish_plan.map((it, i) => ({ ...it, selected: $(`[data-pp="${i}"]`, m).checked, title: $(`[data-ppt="${i}"]`, m).value, when: fromLocalInput($(`[data-ppw="${i}"]`, m).value), description: $(`[data-ppd="${i}"]`, m).value, tags: $(`[data-ppg="${i}"]`, m).value.split(",").map((t) => t.trim()).filter(Boolean) })); if (!confirm(`${items.filter((x) => x.selected).length} videos publish करें?`)) return;
    try { const r = await api("POST", `/projects/${E.pid}/publish-plan`, { items }); toast(`${r.queued.length} uploads queue में`); await loadPublishData(); } catch (e) { toast(e.message); } };
  m.onclick = (e) => { if (e.target === m) { E.exportOpen = false; renderExport(); } };
  $$(".chip input", m).forEach((i) => (i.onchange = () => { i.closest(".chip").classList.toggle("on", i.checked); exportEstimate(m); }));
  const prsAll = $("#prs-all", m); if (prsAll) prsAll.onclick = () => { $$(".chip input[name=preset]", m).forEach((i) => { i.checked = true; i.closest(".chip").classList.add("on"); }); exportEstimate(m); };
  const prsNone = $("#prs-none", m); if (prsNone) prsNone.onclick = () => { $$(".chip input[name=preset]", m).forEach((i) => { i.checked = false; i.closest(".chip").classList.remove("on"); }); exportEstimate(m); };
  bindExportAdv(m);
  { const go = $("#mox-go", m); if (go) { const mo = E.mo; const rd = () => { mo.preset = $("#mox-preset", m).value || mo.preset; mo.size = $("#mox-size", m).value; mo.quality = $("#mox-quality", m).value; };
    ["#mox-preset", "#mox-size", "#mox-quality"].forEach((q) => { const el = $(q, m); if (el) el.onchange = () => { rd(); if (E.tab === "montage") renderPanel(); }; });
    go.onclick = async () => { rd(); if (!mo.clips.length) return toast("पहले clips डालें"); if (!mo.music) return toast("song/music चुनें");
      const body = { ...mo, texts: String(mo.texts || "").split("\n").map((x) => x.trim()).filter(Boolean), ...(mo.mode === "auto" ? (mo.plan ? { mode: "auto", replan: false, plan: mo.plan } : { mode: "auto", replan: true, auto_render: true, plan: null }) : { mode: "classic" }) };
      go.disabled = true; try { await api("POST", `/projects/${E.pid}/montage`, body); E.moDirty = false; toast("video बन रहा है 🎬"); await load(); } catch (err) { toast(err.message); go.disabled = false; } }; } }
  const mfBtn = $("#mf-analyze", m); if (mfBtn) mfBtn.onclick = async () => {
    mfBtn.disabled = true; mfBtn.textContent = "analyzing…";
    try { const presets = $$("input[name=preset]:checked", m).map((i) => i.value);
      E.mfAnalysis = await api("POST", `/projects/${E.pid}/multiformat`, { presets: presets.length ? presets : undefined });
      const info = $("#mf-info", m); if (info) info.innerHTML = mfInfoHtml();
      toast("Smart reframing analysis done");
    } catch (e) { toast(e.message); } finally { mfBtn.disabled = false; mfBtn.textContent = "🎯 Analyze"; }
  };
  const gr = $("#go-render", m); if (gr) gr.onclick = async () => {
    E.rs.presets = $$("input[name=preset]:checked", m).map((i) => i.value);
    const focusVal = $("#focus", m).value; E.rs.focus_x = focusVal === "auto" ? "auto" : +focusVal;
    if (!E.rs.presets.length) return toast("कम से कम एक platform चुनें");
    gr.disabled = true; gr.textContent = "सेव हो रहा…";
    // every edit must be on the server before the job is queued: the worker reads cuts/transcript from the project
    E.dirty = true; const ok = await flush();
    if (!ok) { gr.disabled = false; gr.textContent = "render करें"; return toast("बदलाव सेव नहीं हुए — render नहीं चला, फिर कोशिश करें"); }
    try { const rs = JSON.parse(JSON.stringify(E.rs)); await api("POST", `/projects/${E.pid}/render`, rs); toast("render शुरू — आपकी अभी की editing से"); await load(); } catch (err) { toast(err.message); gr.disabled = false; }
  };
  const ar = $("#archive", m); if (ar) ar.onclick = async () => { ar.disabled = true; ar.textContent = "भेज रहा है…"; try { const r = await api("POST", `/projects/${E.pid}/archive`); toast(`${r.moved} files archive, ${r.backed_up} renders backup`); await load(); } catch (e) { toast(e.message); ar.disabled = false; ar.textContent = "☁ archive"; } };
  const rs0 = $("#restore", m); if (rs0) rs0.onclick = async () => { rs0.disabled = true; try { const r = await api("POST", `/projects/${E.pid}/restore`); toast(`${r.restored} files वापस`); await load(); } catch (e) { toast(e.message); rs0.disabled = false; } };
  const ap = $("#approve", m); if (ap) ap.onclick = async () => { if (confirm("यह वीडियो मंज़ूर करें?")) { await api("POST", `/projects/${E.pid}/approve`); toast("मंज़ूर"); await load(); } };
}

// ---- multi-format smart reframing info ----
function mfInfoHtml() {
  if (!E.mfAnalysis) return "";
  const a = E.mfAnalysis.analysis || {};
  const presets = Object.keys(a);
  if (!presets.length) return "कोई format select नहीं है";
  const icons = { "crop": "✂", "blur": "🔲", "pad": "⬛" };
  return presets.map((pid) => {
    const info = a[pid]; const conf = Math.round((info.confidence || 0) * 100);
    const confColor = conf >= 70 ? "var(--green,#34a853)" : conf >= 40 ? "var(--amber,#f9ab00)" : "var(--red,#ea4335)";
    return `<span style="display:inline-block;margin:2px 6px 2px 0;padding:1px 6px;border-radius:4px;background:var(--bg2,#f0f0f0)">${icons[info.fit] || "✂"} <b>${pid}</b> focus ${(info.focus_x * 100).toFixed(0)}% ${info.needs_tracking ? "🎬track" : ""} <span style="color:${confColor}">${conf}%</span></span>`;
  }).join("");
}

// ---- export options (resolution / fps / codec / quality / audio) — server: engine/encode.py
const EXP_DEF = { resolution: "source", width: 0, height: 0, fps: "source", container: "mp4", codec: "h264", mode: "crf", crf: 0, bitrate_kbps: 0, two_pass: false, audio_codec: "aac", audio_kbps: 192, sample_rate: 48000, mono: false, upscale: false, quality: "final" , level: "standard", ten_bit: false };
function expOpts() { if (!E.rs.export || typeof E.rs.export !== "object") E.rs.export = { ...EXP_DEF }; return E.rs.export; }
function mb(bytes) { return bytes >= 1e9 ? (bytes / 1e9).toFixed(2) + " GB" : (bytes / 1e6).toFixed(bytes < 1e7 ? 1 : 0) + " MB"; }
function sigBadge(a) { return (a.meta?.timeline ? `<div class="small muted">🎞 ${E.ctx.esc(a.meta.timeline)} timeline से</div>` : "") + sigBadge0(a); }
function sigBadge0(a) {
  if (!a.label || a.label.startsWith("short-") || !E.p.render_sigs) return "";
  const cur = E.p.render_sigs[a.label]; if (!cur || !a.meta?.signature) return "";
  return cur === a.meta.signature ? `<div class="small" style="color:var(--green)">✓ यह render अभी भी सही है (बाद में कोई बदलाव नहीं)</div>` : `<div class="small" style="color:var(--amber)">⟳ पुराना — बाद में editing बदली है, दोबारा render करें</div>`;
}
function allFresh(outs) { const main = outs.filter((a) => a.label && !a.label.startsWith("short-") && (E.rs.presets || []).includes(a.label)); return main.length > 0 && main.length >= (E.rs.presets || []).length && main.every((a) => a.meta?.signature && E.p.render_sigs?.[a.label] === a.meta.signature); }
function exportAdvHtml() {
  const { esc } = E.ctx; const x = expOpts(); const enc = E.encoders || { codecs: ["h264"], audio: ["aac"], labels: {} };
  const isCustom = x.resolution === "custom"; const opt = (v, cur, l) => `<option value="${v}" ${String(cur) === String(v) ? "selected" : ""}>${l ?? v}</option>`;
  // size / quality / mode sit in the always-visible box; "Advanced" opens by itself only for its own settings
  const open = E.expAdvOpen || Object.keys(x).some((k) => !["upscale", "resolution", "width", "height", "quality", "crf", "level"].includes(k) && JSON.stringify(x[k]) !== JSON.stringify(EXP_DEF[k]));
  const ql = x.mode === "bitrate" || x.crf ? "custom" : (x.level || "standard");
  return `<div class="box" id="exp-main" style="margin:.4rem 0"><b>Video का size और quality</b>
    <div class="irow" style="margin-top:.4rem">${field("Size (pixel)", `<select id="x-res">${["source", "360p", "480p", "720p", "1080p", "1440p", "2160p", "custom"].map((r) => opt(r, x.resolution, r === "source" ? "platform की (default)" : r === "2160p" ? "2160p (4K)" : r === "custom" ? "custom" : r)).join("")}</select>`)}
      ${isCustom ? field("W × H", `<span class="row"><input type="number" id="x-w" value="${x.width || ""}" min="64" max="7680" step="2" style="width:80px"> × <input type="number" id="x-h" value="${x.height || ""}" min="64" max="4320" step="2" style="width:80px"></span>`) : ""}
      ${field("Quality", `<select id="x-ql">${opt("high", ql, "High — सबसे साफ़, बड़ी file")}${opt("standard", ql, "Standard — platform के हिसाब से")}${opt("small", ql, "Small — छोटी file, हल्की quality")}${ql === "custom" ? opt("custom", ql, "Custom (Advanced में सेट)") : ""}</select>`)}
      ${field("Mode", `<select id="x-q">${opt("final", x.quality || "final", "Final (पूरी quality)")}${opt("draft", x.quality || "final", "Fast draft — 720p, जल्दी देखने के लिए")}</select>`)}</div>
    <p class="small muted" style="margin:.2rem 0 0">Size = कितने pixel का video बने (1080p = Full HD, 2160p = 4K)। «platform की» = हर platform का अपना सही size। source से बड़ा size तभी बनेगा जब नीचे Advanced में «upscale भी» चुनें।</p></div>\u0000<details class="insp" id="exp-adv" ${open ? "open" : ""}><summary>Advanced — fps, codec, bitrate, audio <span class="muted small" id="exp-sum">${esc(expSummary())}</span></summary>
    <div class="irow">
      ${field("Frame rate", `<select id="x-fps">${["source", "23.976", "24", "25", "29.97", "30", "50", "59.94", "60"].map((f) => opt(f, x.fps, f === "source" ? "recording की" : f)).join("")}</select>`)}
      <label class="chk small" style="align-self:end" title="source से बड़ा size चुनने पर ही लागू"><input type="checkbox" id="x-up" ${x.upscale ? "checked" : ""}> upscale भी</label></div>
    <div class="irow">${field("Codec", `<select id="x-codec">${enc.codecs.map((c) => opt(c, x.codec, enc.labels?.[c] || c)).join("")}</select>`)}
      ${field("Container", `<select id="x-cont">${["mp4", "mov", "webm"].map((c) => opt(c, x.container)).join("")}</select>`)}
      ${field("Quality", `<select id="x-mode">${opt("crf", x.mode, "quality (CRF)")}${opt("bitrate", x.mode, "target bitrate")}</select>`)}
      ${x.mode === "bitrate" ? field("kbps", `<input type="number" id="x-br" value="${x.bitrate_kbps || 6000}" min="200" max="200000" step="100" style="width:90px">`) + `<label class="chk small" style="align-self:end"><input type="checkbox" id="x-2p" ${x.two_pass ? "checked" : ""}> 2-pass</label>` : field("CRF", `<input type="number" id="x-crf" value="${x.crf || ""}" placeholder="auto" min="0" max="51" style="width:70px" title="कम = बेहतर quality, बड़ी file">`)}</div>
    <div class="irow">${field("Audio", `<select id="x-ac">${enc.audio.map((a) => opt(a, x.audio_codec, a.toUpperCase())).join("")}</select>`)}
      ${field("Audio kbps", `<select id="x-ak">${[64, 96, 128, 160, 192, 256, 320].map((k) => opt(k, x.audio_kbps)).join("")}</select>`)}
      ${field("Sample rate", `<select id="x-sr">${opt(48000, x.sample_rate, "48 kHz")}${opt(44100, x.sample_rate, "44.1 kHz")}</select>`)}
      <label class="chk small" style="align-self:end"><input type="checkbox" id="x-mono" ${x.mono ? "checked" : ""}> mono</label>
      <label class="chk small" style="align-self:end" title="सिर्फ़ H.265 / AV1 / VP9 में: आसमान और gradient में पट्टियाँ कम; H.264 हमेशा 8-bit रहता है ताकि हर फ़ोन पर चले"><input type="checkbox" id="x-10" ${x.ten_bit && ["h265", "av1", "vp9"].includes(x.codec) ? "checked" : ""} ${["h265", "av1", "vp9"].includes(x.codec) ? "" : "disabled"}> 10-bit</label>
      <button class="btn small quiet" id="x-reset" type="button">reset</button></div>
    <p class="small muted" id="x-est">अनुमानित size: …</p></details>`;
}
function expSummary() { const x = expOpts(); const parts = []; if (x.quality === "draft") parts.push("draft"); if (x.resolution !== "source") parts.push(x.resolution === "custom" ? `${x.width}×${x.height}` : x.resolution); if (x.fps !== "source") parts.push(x.fps + " fps"); if (x.codec !== "h264") parts.push(x.codec.toUpperCase()); if (x.container !== "mp4") parts.push(x.container); if (x.mode === "bitrate") parts.push(x.bitrate_kbps + " kbps" + (x.two_pass ? " 2-pass" : "")); else if (x.crf) parts.push("CRF " + x.crf); return parts.length ? "· " + parts.join(" · ") : "· default"; }
function bindExportAdv(m) {
  const d = $("#exp-adv", m); if (!d) return; const { api } = E.ctx; const x = expOpts();
  if (!E.encoders) api("GET", "/system/encoders").then((r) => { E.encoders = r; if (E.exportOpen) renderExport(); }).catch(() => {});
  d.ontoggle = () => { E.expAdvOpen = d.open; };
  const rerender = () => { E.expAdvOpen = true; E.dirty = true; renderExport(); };
  const set = (k, v) => { x[k] = v; E.dirty = true; $("#exp-sum", m).textContent = expSummary(); exportEstimate(m); };
  $("#x-q", m) && ($("#x-q", m).onchange = (e) => { x.quality = e.target.value; E.dirty = true; renderExport(); });
  $("#x-res", m).onchange = (e) => { x.resolution = e.target.value; if (x.resolution === "custom" && !x.width) { x.width = 1080; x.height = 1920; } E.dirty = true; renderExport(); };
  $("#x-w", m) && ($("#x-w", m).onchange = (e) => set("width", +e.target.value | 0)); $("#x-h", m) && ($("#x-h", m).onchange = (e) => set("height", +e.target.value | 0));
  $("#x-fps", m).onchange = (e) => set("fps", e.target.value); $("#x-up", m).onchange = (e) => set("upscale", e.target.checked);
  $("#x-codec", m).onchange = (e) => { x.codec = e.target.value; const ok = { h264: ["mp4", "mov"], h265: ["mp4", "mov"], vp9: ["webm", "mp4"], av1: ["mp4", "webm"] }[x.codec] || ["mp4"]; if (!ok.includes(x.container)) x.container = ok[0]; if (x.container === "webm") x.audio_codec = "opus"; else if (x.audio_codec === "opus" && x.container === "mov") x.audio_codec = "aac"; rerender(); };
  $("#x-cont", m).onchange = (e) => { x.container = e.target.value; if (x.container === "webm") { if (!["vp9", "av1"].includes(x.codec)) x.codec = "vp9"; x.audio_codec = "opus"; } else if (x.container === "mov") { if (!["h264", "h265"].includes(x.codec)) x.codec = "h264"; x.audio_codec = "aac"; } rerender(); };
  $("#x-mode", m).onchange = (e) => { x.mode = e.target.value; if (x.mode === "bitrate" && !x.bitrate_kbps) x.bitrate_kbps = 6000; rerender(); };
  $("#x-br", m) && ($("#x-br", m).onchange = (e) => set("bitrate_kbps", +e.target.value | 0)); $("#x-2p", m) && ($("#x-2p", m).onchange = (e) => set("two_pass", e.target.checked));
  $("#x-crf", m) && ($("#x-crf", m).onchange = (e) => set("crf", +e.target.value | 0));
  $("#x-ql", m) && ($("#x-ql", m).onchange = (e) => { if (e.target.value === "custom") return; x.mode = "crf"; x.crf = 0; x.level = e.target.value; E.dirty = true; renderExport(); });
  $("#x-10", m) && ($("#x-10", m).onchange = (e) => set("ten_bit", e.target.checked)); $("#x-ac", m).onchange = (e) => set("audio_codec", e.target.value); $("#x-ak", m).onchange = (e) => set("audio_kbps", +e.target.value); $("#x-sr", m).onchange = (e) => set("sample_rate", +e.target.value); $("#x-mono", m).onchange = (e) => set("mono", e.target.checked);
  $("#x-reset", m).onclick = () => { E.rs.export = { ...EXP_DEF }; rerender(); };
  exportEstimate(m);
}
let _estT = 0;
// "समय लगभग …" from the speed of this project's last render (render_seconds in the asset meta)
function renderTimeEstimate(nOut) {
  const last = (E.p.assets || []).filter((a) => a.kind === "render" && a.meta?.render_seconds && a.meta?.duration).sort((a, b) => (b.created_at || "").localeCompare(a.created_at || ""))[0];
  if (!last) return "";
  const rate = last.meta.render_seconds / last.meta.duration; const draft = expOpts().quality === "draft";
  const secs = outDur() * rate * (draft ? 0.45 : 1) * Math.max(1, nOut);
  const m = Math.round(secs / 60);
  return `समय लगभग <b>${m < 1 ? "1 मिनट से कम" : m + " मिनट"}</b>${draft ? " (draft)" : ""} · `;
}
function exportEstimate(m) {
  const el = $("#x-est", m); if (!el) return; const { api } = E.ctx; clearTimeout(_estT);
  _estT = setTimeout(async () => {
    const presets = $$("input[name=preset]:checked", m).map((i) => i.value); if (!presets.length) { el.textContent = "पहले platform चुनें"; return; }
    try { const r = await api("POST", `/projects/${E.pid}/export-estimate`, { export: expOpts(), presets, duration: outDur() });
      if (!$("#x-est", m)) return;
      el.innerHTML = renderTimeEstimate(presets.length) + "अनुमानित size (लगभग): " + presets.map((pid) => { const e = r.estimate[pid]; const pl = E.ctx.S.presets?.platforms.find((x) => x.id === pid); return e ? `<b>${E.ctx.esc(pl?.label || pid)}</b> ${mb(e.bytes)} <span class="muted">(${e.width}×${e.height}, ${e.fps} fps, ${e.codec.toUpperCase()} ${e.container})</span>` : ""; }).filter(Boolean).join(" · ");
    } catch (e) { el.textContent = "अनुमान नहीं मिला: " + e.message; }
  }, 250);
}

function publishForm(f) {
  const { esc } = E.ctx; const a = f.asset; const conns = E.conns?.connections || []; const vertical = a.meta.height > a.meta.width;
  const fit = conns.filter((c) => vertical ? true : c.platform !== "instagram");
  const conn = conns.find((c) => c.id === f.conn) || fit[0]; f.conn = conn?.id || "";
  const label = a.label?.startsWith("short-") ? a.meta.title || a.label : (E.ctx.S.presets?.platforms.find((x) => x.id === a.label) || {}).label || a.label;
  return `<div class="box" id="pubform"><div class="row between"><h3 style="margin:0">Publish: ${esc(label)}</h3><button class="ibtn" id="pub-close">✕</button></div>
    <div class="irow">${field("कहाँ", `<select id="pub-conn">${fit.map((c) => `<option value="${c.id}" ${c.id === f.conn ? "selected" : ""}>${PLAT[c.platform]} · ${esc(c.name)}</option>`).join("")}</select>`)}
      ${conn?.platform === "youtube" ? field("दिखे", `<select id="pub-privacy">${[["private", "Private (बाद में public करेंगे)"], ["unlisted", "Unlisted"], ["public", "Public"]].map(([v, l]) => `<option value="${v}" ${f.privacy === v ? "selected" : ""}>${l}</option>`).join("")}</select>`) : conn?.platform === "tiktok" ? field("दिखे", `<select id="pub-privacy">${[["private", "Private (सिर्फ़ मैं)"], ["friends", "Friends"], ["public", "Public"]].map(([v, l]) => `<option value="${v}" ${f.privacy === v ? "selected" : ""}>${l}</option>`).join("")}</select>`) : ""}
      ${field("schedule (खाली = अभी)", `<input type="datetime-local" id="pub-when" value="${f.when}">`)}
      <button class="btn small" id="pub-ai" title="transcript से title/description/tags">✨ AI से लिखें</button></div>
    ${field("Title", `<input id="pub-title" maxlength="100" value="${esc(f.title)}" placeholder="वीडियो का title">`)}
    ${field("Description / caption", `<textarea id="pub-desc" rows="5" placeholder="description, hashtags…">${esc(f.description)}</textarea>`)}
    ${field("Tags (comma से अलग)", `<input id="pub-tags" value="${esc(f.tags)}">`)}
    ${conn?.platform === "youtube" ? `${field("पहला comment (upload के बाद अपने-आप; pin खुद करना होगा)", `<textarea id="pub-fc" rows="2" placeholder="${f.fc === undefined ? "AI pack से ला रहा है…" : "खाली = कोई comment नहीं"}">${esc(f.fc || "")}</textarea>`)}
    <div class="irow">${field("Playlist", `<input id="pub-pl" list="pub-pl-list" value="${esc(f.pl || "")}" placeholder="${f.plDefault ? "खाली = brand playlist" : "playlist ID या link (खाली = कोई नहीं)"}"><datalist id="pub-pl-list">${(f.playlists || []).map((x) => `<option value="${esc(x.id)}">${esc(x.title)}</option>`).join("")}</datalist>`)}
      <label class="small" style="align-self:end"><input type="checkbox" id="pub-synth" ${f.synth ? "checked" : ""}> AI-generated/altered content (YouTube को बताएँ)</label></div>
    ${f.ytNote ? `<p class="small muted">⚠️ ${esc(f.ytNote)}</p>` : ""}` : ""}
    <div class="row between"><span class="small muted">${conn?.platform === "youtube" ? "YouTube quota: ~6 upload/दिन" : conn?.platform === "instagram" ? "Instagram: Reel के रूप में, caption 2200 तक" : conn?.platform === "tiktok" ? "TikTok: 20 post/दिन, caption 150 तक" : conn ? "Facebook: Page पर" : "पहले Settings → Channels में channel जोड़ें"}</span><button class="btn primary" id="pub-go" ${conn ? "" : "disabled"}>Upload करें</button></div></div>`;
}
function bindPublishForm(m) {
  const f = E.pubFor; if (!f) return; const { api, toast } = E.ctx;
  const sync = () => { f.title = $("#pub-title", m).value; f.description = $("#pub-desc", m).value; f.tags = $("#pub-tags", m).value; f.conn = $("#pub-conn", m).value; f.privacy = $("#pub-privacy", m)?.value || "private"; f.when = $("#pub-when", m).value;
    if ($("#pub-fc", m) && f.fc !== undefined) f.fc = $("#pub-fc", m).value; if ($("#pub-pl", m)) { f.pl = $("#pub-pl", m).value; f.synth = $("#pub-synth", m).checked; } };
  const yconn = (E.conns.connections || []).find((c) => c.id === f.conn);
  if (yconn?.platform === "youtube" && f.ytFor !== yconn.id) { f.ytFor = yconn.id; // prefill: AI pack's pinned comment + channel playlists
    Promise.all([f.fc === undefined ? api("GET", `/projects/${E.pid}/aipack`).catch(() => null) : null, api("GET", `/connections/${yconn.id}/playlists`).catch(() => null)]).then(([ap, pl]) => {
      if (E.pubFor !== f) return; if ($("#pub-title", m)) sync();
      if (f.fc === undefined) f.fc = $("#pub-fc", m)?.value || ap?.pack?.pinned_comment || "";
      if (pl) { f.playlists = pl.playlists || []; f.plDefault = pl.default || ""; f.ytNote = pl.note || (yconn.meta?.needs_reauth ? "YouTube दोबारा connect करें ताकि comment/playlist/analytics चलें" : ""); }
      renderExport(); }); }
  $("#pub-close", m).onclick = () => { E.pubFor = null; renderExport(); };
  $("#pub-conn", m).onchange = () => { sync(); renderExport(); };
  $("#pub-ai", m).onclick = async () => { sync(); const conn = (E.conns.connections || []).find((c) => c.id === f.conn); $("#pub-ai", m).disabled = true;
    try { const r = await api("POST", `/projects/${E.pid}/metadata`, { platform: conn?.platform || "youtube", label: f.asset.label }); f.title = r.title; f.description = r.description; f.tags = (r.tags || []).join(", "); renderExport(); toast(r.source === "llm" ? "AI ने लिखा" : "transcript से draft बना (AI key नहीं)"); } catch (e) { toast(e.message); $("#pub-ai", m).disabled = false; } };
  $("#pub-go", m).onclick = async () => { sync(); if (!f.title.trim()) return toast("title लिखें");
    const conn = (E.conns.connections || []).find((c) => c.id === f.conn); const when = f.when ? new Date(f.when) : null;
    const body = { asset_id: f.asset.id, connection_id: f.conn, title: f.title.trim(), description: f.description, tags: f.tags.split(",").map((t) => t.trim()).filter(Boolean), privacy: f.privacy };
    if (when) { if (conn?.platform === "youtube") body.publish_at = when.toISOString(); else body.scheduled_at = Math.floor(when.getTime() / 1000); }
    if (conn?.platform === "youtube") { body.ai_content = !!f.synth; body.playlist_id = (f.pl || "").trim(); if (f.fc !== undefined) body.first_comment = f.fc; }
    if (!confirm(`${PLAT[conn?.platform]} · ${conn?.name} पर upload करें?\n"${body.title}"`)) return;
    try { await api("POST", `/projects/${E.pid}/publications`, body); toast("upload queue में"); E.pubFor = null; await loadPublishData(); } catch (e) { toast(e.message); } };
}
function noTranscriptBox() {
  // "Transcript छोड़ें" project: say plainly what is missing and offer the one-click later transcript
  if (!E.p.transcript?.skipped) return "";
  const busy = (E.p.jobs || []).some((j) => j.kind === "transcribe" && ["queued", "running"].includes(j.status));
  return `<div class="box" id="no-tr"><b>📝 transcript नहीं है</b><p class="small muted">upload पर “Transcript छोड़ें” चुना था — कट चुप्पी और scene से बने हैं। captions, text से edit, Shorts और AI title/description transcript के बाद ही बनेंगे; आपके कट/overlay/music वैसे ही रहेंगे।</p>
    <button class="btn small primary" id="tr-later" ${busy || !E.canEdit ? "disabled" : ""}>${busy ? "⏳ transcript बन रहा है…" : "🎙 Transcript अब बनाएँ"}</button> <label class="btn small quiet ${E.canEdit ? "" : "disabled"}" title="दूसरे software से बनी subtitle फ़ाइल (.srt / .vtt) — वही transcript बन जाएगी, बिना दोबारा सुने">📄 SRT से transcript<input type="file" class="srt-in" accept=".srt,.vtt,text/plain,text/vtt" hidden ${E.canEdit ? "" : "disabled"}></label></div>`;
}
function renderAll() { renderTop(); renderPanel(); renderInspector(); renderTimeline(); layoutFrame(); renderOverlay(); renderPlayhead(); }

// ---- silent montage: the song is added later inside the Instagram / YouTube app; tell exactly where it must start
function moSongAt(mo) { return fmt(Math.max(0, +(mo.plan?.music_start) || 0)); }
function moSongNote(mo) { const m = libItem(mo.music); return `गाना: ${m?.name || "—"} · app में ${moSongAt(mo)} से शुरू करें${mo.song_link ? " · " + mo.song_link : ""}`; }
function moSilentHelp(mo, dis) {
  const { esc } = E.ctx; const m = libItem(mo.music), link = /^https:\/\/\S+$/.test(mo.song_link || "") ? mo.song_link : "";
  return `<div class="note" style="margin-top:.5rem"><b>📲 गाना app में ऐसे लगाएँ</b>
    <ol class="small" style="margin:.3rem 0 .3rem 1.1rem;padding:0"><li>यह silent video download करें।</li><li>Instagram / YouTube app में upload करते समय audio में यही गाना चुनें${m ? ` — <b style="display:inline">${esc(m.name)}</b>` : ""}।</li>
    <li>गाने को <b style="display:inline">${mo.plan ? moSongAt(mo) : "(plan बनने के बाद दिखेगा)"}</b> से शुरू करें — तभी cuts beat पर बैठेंगे।</li></ol>
    <div class="irow" style="align-items:center"><input id="mo-songlink" style="flex:1;min-width:0" value="${esc(mo.song_link || "")}" placeholder="गाने का app link (https://…) — वैकल्पिक" ${dis}>${link ? `<a class="btn small" href="${esc(link)}" target="_blank" rel="noopener noreferrer">खोलें</a>` : ""}<button class="btn small" id="mo-songcopy" type="button">copy</button></div>
    <p class="small muted" style="margin-top:.3rem">link अगली बार «video बनाएँ» पर save होता है। गाना सिर्फ़ beat पहचानने में लगा है; export में उसकी आवाज़ नहीं है।</p></div>`;
}

// ---- voice isolation (आवाज़ और music अलग) — server: engine/stems.py, api/stems_api.py; preview: mix.js stemsOn()
function stemsJob() { return (E.p.jobs || []).filter((j) => j.kind === "stems").sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)))[0]; }
function stemsHtml(dis) {
  const { esc } = E.ctx; const fx = E.rs.effects; const st = fx.stems || {}; const W = E.stemWays;
  const have = ["stem_voice", "stem_music"].every((k) => (E.p.assets || []).some((a) => a.kind === k)); const j = stemsJob();
  const running = j && ["queued", "running"].includes(j.status); const info = E.p.meta?.stems;
  const pct = (v) => Math.round((v ?? 1) * 100);
  const way = (m) => W ? `${W.labels?.[m] || m}${W.available?.[m] ? "" : " — उपलब्ध नहीं"}${m === "fal" && W.cost?.fal ? ` · ≈ $${W.cost.fal.toFixed(3)}` : m === "local" ? " · सबसे साफ़, धीमा" : m === "basic" ? " · मुफ़्त, कम साफ़" : ""}` : m;
  const ways = ["auto", "local", "fal", "basic"];
  return `<div class="box audioctl" id="stm-box"><div class="row between"><b>🎚 आवाज़ और music अलग करें</b>${info ? `<span class="small muted">${esc(W?.labels?.[info.method] || info.method || "")}</span>` : ""}</div>
    <p class="small muted" style="margin:.2rem 0 .4rem">recording में बोली हुई आवाज़ और पीछे का गाना / शोर दो हिस्सों में — फिर हर हिस्से की आवाज़ अलग। reel से गाना हटाना, या सिर्फ़ music रखना (karaoke)।</p>
    ${running ? `<p class="small" id="stm-msg">⏳ ${esc(j.message || "कतार में")} ${j.progress ? Math.round(j.progress) + "%" : ""}</p>`
      : `<div class="irow">${field("तरीका", `<select id="stm-way" ${dis}>${ways.map((m) => `<option value="${m}" ${(E.stemWay || "auto") === m ? "selected" : ""} ${m !== "auto" && W && !W.available?.[m] ? "disabled" : ""}>${m === "auto" ? `Auto${W ? " → " + esc(W.labels?.[W.chosen] || W.chosen) : ""}` : esc(way(m))}</option>`).join("")}</select>`)}
        <button class="btn small ${have ? "" : "primary"}" id="stm-go" style="align-self:end" ${dis}>${have ? "↻ दोबारा अलग करें" : "✂ अलग करें"}</button></div>
        ${j?.status === "failed" ? `<p class="small" style="color:var(--red)">नहीं हो पाया: ${esc(j.error || j.message || "")}</p>` : ""}
        ${info?.note ? `<p class="small" style="color:var(--amber)">${esc(info.note)}</p>` : ""}`}
    ${have ? `<label class="chk small" style="margin:.4rem 0"><input type="checkbox" id="stm-on" ${st.on ? "checked" : ""} ${dis}> <span><b>अलग किए हिस्से इस्तेमाल करें</b> <span class="muted">— preview और render दोनों में</span></span></label>
      <div class="irow" ${st.on ? "" : 'style="opacity:.5"'}>${field(`🗣 आवाज़ <b id="stm-vv">${pct(st.voice)}%</b>`, `<input type="range" id="stm-v" min="0" max="2" step="0.05" value="${st.voice ?? 1}" ${dis || (st.on ? "" : "disabled")}>`)}
        ${field(`🎵 पीछे का music / शोर <b id="stm-mv">${pct(st.music)}%</b>`, `<input type="range" id="stm-m" min="0" max="2" step="0.05" value="${st.music ?? 1}" ${dis || (st.on ? "" : "disabled")}>`)}</div>
      <div class="irow" style="gap:.3rem;flex-wrap:wrap">${[["voice", "🗣 सिर्फ़ आवाज़", 1, 0], ["music", "🎵 सिर्फ़ music (karaoke)", 0, 1], ["soft", "आवाज़ आगे, music धीमा", 1.1, 0.35], ["both", "दोनों बराबर", 1, 1]].map(([k, l, v, m]) => `<button class="btn small quiet" data-stm="${v},${m}" ${dis}>${l}</button>`).join("")}</div>
      <p class="small muted">«सिर्फ़ आवाज़» पर ऊपर का voice preset (EQ, किरदार…) सिर्फ़ आवाज़ पर लगता है, music पर नहीं। AI voice-over चालू हो तो वही चलेगी।</p>` : ""}</div>`;
}
function stemsBind(panel) {
  const box = $("#stm-box", panel); if (!box) return; const { api, toast } = E.ctx; const fx = E.rs.effects;
  if (!E.stemWays && !E.stemWaysLoading) { E.stemWaysLoading = true; api("GET", `/projects/${E.pid}/stems`).then((r) => { E.stemWays = r.ways; if (E.tab === "audio") { const sc = panel.scrollTop; renderPanel(); panel.scrollTop = sc; } }).catch(() => {}).finally(() => { E.stemWaysLoading = false; }); }
  const set = (patch, re = false) => { fx.stems = { voice: 1, music: 1, ...(fx.stems || {}), ...patch }; touch(); MIX.rebuild(); if (re) { const sc = panel.scrollTop; renderPanel(); panel.scrollTop = sc; } };
  const w = $("#stm-way", box); if (w) w.onchange = () => { E.stemWay = w.value; };
  const go = $("#stm-go", box); if (go) go.onclick = async () => { go.disabled = true;
    try { const r = await api("POST", `/projects/${E.pid}/stems`, { method: E.stemWay || "auto" }); E.p.jobs = [{ ...r.job, kind: "stems", status: "queued", created_at: new Date().toISOString() }, ...(E.p.jobs || [])];
      toast("आवाज़ और music अलग हो रहे हैं — तैयार होने पर यहीं slider आएँगे"); E.ctx.load().catch(() => {}); const sc = panel.scrollTop; renderPanel(); panel.scrollTop = sc; }
    catch (er) { toast(er.message); go.disabled = false; } };
  const on = $("#stm-on", box); if (on) on.onchange = () => { set({ on: on.checked }, true); if (on.checked) toast("▶ चलाकर सुनें — अब आवाज़ और music अलग-अलग slider से"); };
  const v = $("#stm-v", box), m = $("#stm-m", box);
  if (v) v.oninput = () => { $("#stm-vv", box).textContent = Math.round(+v.value * 100) + "%"; set({ voice: +v.value }); };
  if (m) m.oninput = () => { $("#stm-mv", box).textContent = Math.round(+m.value * 100) + "%"; set({ music: +m.value }); };
  $$("[data-stm]", box).forEach((b) => (b.onclick = () => { const [vv, mm] = b.dataset.stm.split(",").map(Number); set({ on: true, voice: vv, music: mm }, true); }));
}

// ---- magnetic timeline: on every track the items sit end to end, no gaps; order = where each one starts (so a clip
// dragged between two others goes in between). The first item of a track stays where it is. Off by default.
function magnetize() {
  const fx = E.rs.effects; let moved = 0;
  const pack = (type, list, laneOf) => {
    const lanes = new Map(); for (const it of list || []) { const k = laneOf(it); if (!lanes.has(k)) lanes.set(k, []); lanes.get(k).push(it); }
    for (const items of lanes.values()) {
      if (items.length < 2) continue;
      items.sort((p, q) => itemSpan(type, p)[0] - itemSpan(type, q)[0] || String(p._id).localeCompare(String(q._id)));
      let t = itemSpan(type, items[0])[1];
      for (const it of items.slice(1)) { const [a] = itemSpan(type, it); if (Math.abs(a - t) > 0.005) { itemShift(type, it, t - a); moved++; } t = itemSpan(type, it)[1]; }
    }
  };
  pack("broll", fx.broll, (b) => "v" + (b.track || 0));
  pack("title", fx.titles, (t) => "t" + (t.track || 0));
  pack("sfx", fx.sfx, (s) => "a" + (s.track || 0));
  pack("fxclip", fx.fxclips, (c) => "f" + (c.track || 0));
  return moved;
}
function toggleMagnet() {
  if (!E.canEdit) return; const fx = E.rs.effects; fx.magnetic = !fx.magnetic; if (!fx.magnetic) delete fx.magnetic;
  const b = $("#tl-magnet", E.root); if (b) b.classList.toggle("on", !!fx.magnetic);
  touch(); E.ctx.toast(fx.magnetic ? "🧲 Magnetic चालू — हर track पर clips बिना gap जुड़ गए (Ctrl+Z से वापस)" : "🧲 Magnetic बंद — clips जहाँ रखो वहीं रहेंगे");
}

// ---- transitions as clips: every cut that has one shows a block on the main track (render: engine/render._plan_segments)
function trKind(c) { const k = c.transition || E.rs.effects.transition || "none"; return k; }
function trLen(c) { return trKind(c).startsWith("x_") ? clamp(+(c.transition_dur || 0.4), 0.1, 2) : 0.3; }
function trLabel(k) { return (E.ctx.S.presets?.transitions || []).find((t) => t.id === k)?.label || k; }
function transInspector(c, dis) {
  const { esc } = E.ctx; const k = trKind(c); const x = k.startsWith("x_"); const all = E.ctx.S.presets?.transitions || [];
  return `<h3>Transition <span class="tag">${x ? "⇄ दो clips" : "✦ effect"}</span></h3>
    <p class="small muted">${fmt(outOf(c.end))} पर — timeline पर इस block को खींचकर दूसरे कट पर ले जाएँ, किनारे खींचकर लंबाई बदलें।</p>
    ${field("कौन-सा", `<select data-trk ${dis}>${all.map((t) => `<option value="${t.id}" ${k === t.id ? "selected" : ""}>${esc(t.label)}</option>`).join("")}</select>`)}
    ${x ? field(`लंबाई <b id="tr-lenv">${trLen(c).toFixed(2)}s</b>`, `<input type="range" data-trlen min="0.1" max="2" step="0.05" value="${trLen(c)}" ${dis}>`) : `<p class="small muted">effect-style transitions की लंबाई तय है (~0.3s)।</p>`}
    <p class="small muted">${c.transition ? "सिर्फ़ इस कट पर" : "सब कटों वाला default — बदलते ही यह कट अपना अलग रखेगा"}</p>
    <div class="irow" style="flex-wrap:wrap;gap:.3rem"><button class="btn small" data-tra="all" ${dis}>हर कट पर यही लगाएँ</button><button class="btn small" data-tra="seek">यहाँ जाएँ</button><button class="btn small" data-tra="cut">कट खोलें</button><button class="btn small danger quiet" data-tra="del" ${dis}>${ICON.trash} हटाएँ</button></div>
    <div class="irow" style="flex-wrap:wrap;gap:.3rem;margin-top:.3rem"><button class="btn small" data-tra="whoosh" ${dis} title="transition के बीच में whoosh की आवाज़ (Library → Sound)">🔊 whoosh जोड़ें</button><button class="btn small quiet" data-tra="whooshall" ${dis}>🔊 हर transition पर</button></div>`;
}
function whooshItem() { const all = (E.lib || []).filter((x) => x.kind === "sfx"); return all.find((x) => /whoosh_soft|whoosh\.|^whoosh/i.test((x.name || "") + " " + (x.path || x.url || ""))) || all.find((x) => /whoosh|swoosh/i.test(x.name || "")); }
function addWhoosh(c) { const it = whooshItem(); if (!it) return false; const at = +Math.max(0, outOf(c.end) - 0.18).toFixed(2); const fx = E.rs.effects; fx.sfx = fx.sfx || [];
  if (fx.sfx.some((x) => x.id === it.id && Math.abs(x.at - at) < 0.1)) return true; fx.sfx.push({ _id: "trw_" + uid(), id: it.id, at, volume: 0.6 }); return true; }
function bindTransInspector(ins, c) {
  const k = $("[data-trk]", ins); if (k) k.onchange = () => { if (!E.canEdit) return; c.transition = k.value; if (!k.value.startsWith("x_")) delete c.transition_dur; touch(); if (k.value === "none") select(null); else renderInspector(); };
  const l = $("[data-trlen]", ins); if (l) l.oninput = () => { if (!E.canEdit) return; if (!c.transition) c.transition = trKind(c); c.transition_dur = +(+l.value).toFixed(2); $("#tr-lenv", ins).textContent = c.transition_dur.toFixed(2) + "s"; touch(); };
  $$("[data-tra]", ins).forEach((b) => (b.onclick = () => { const a = b.dataset.tra;
    if (a === "seek") return seek(Math.max(0, c.end - 0.6));
    if (a === "cut") return select({ type: "cut", id: c.id });
    if (!E.canEdit) return;
    if (a === "del") { c.transition = "none"; delete c.transition_dur; touch(); return select(null); }
    if (a === "whoosh" || a === "whooshall") { const list = a === "whoosh" ? [c] : E.cuts.filter((x) => x.enabled !== false && trKind(x) !== "none"); let n = 0; for (const x of list) if (addWhoosh(x)) n++;
      if (!n) return E.ctx.toast("Library में whoosh की आवाज़ नहीं मिली — Audio → Sound में कोई whoosh upload करें"); touch(); return E.ctx.toast(`🔊 ${n} जगह whoosh लगा (timeline के sound track पर)`); }
    if (a === "all") { const kk = trKind(c), d = c.transition_dur; for (const x of E.cuts) { if (x.enabled === false) continue; x.transition = kk; if (d && kk.startsWith("x_")) x.transition_dur = d; else delete x.transition_dur; } touch(); E.ctx.toast(`${E.cuts.filter((x) => x.enabled !== false).length} कटों पर “${trLabel(kk)}”`); renderInspector(); }
  }));
}
// drag: the block moves to the nearest other cut on drop; its edges change the length
function transDown(e, el) {
  e.stopPropagation(); e.preventDefault(); const c = E.cuts.find((x) => x.id === el.dataset.trans); if (!c) return; select({ type: "trans", id: c.id }); if (!E.canEdit) return;
  const edge = e.target.closest(".h"); const pps = E.pps; const len0 = trLen(c); const x0 = c.end;
  if (edge) {
    if (!trKind(c).startsWith("x_")) return;
    const side = edge.classList.contains("l") ? -1 : 1;
    return track(e, (ev, dx) => { if (!c.transition) c.transition = trKind(c); c.transition_dur = +clamp(len0 + side * 2 * dx / pps, 0.1, 2).toFixed(2); renderTimeline(); },
      (moved) => { if (moved) { touch(); renderInspector(); } });
  }
  let target = null;
  track(e, (ev, dx) => { const t = x0 + dx / pps; const cands = E.cuts.filter((x) => x.enabled !== false && x !== c);
    target = cands.reduce((best, x) => (Math.abs(x.end - t) < Math.abs((best?.end ?? Infinity) - t) ? x : best), null);
    if (target && Math.abs(target.end - t) * pps > 40) target = null; el.style.transform = `translateX(${dx}px)`; el.classList.toggle("drop-ok", !!target); },
  (moved) => { el.style.transform = ""; if (!moved || !target) { renderTimeline(); return; }
    const k = trKind(c), d = c.transition_dur; if (target.transition && target.transition !== "none") { /* swap */ const tk = target.transition, td = target.transition_dur; c.transition = tk; if (td) c.transition_dur = td; else delete c.transition_dur; }
    else { c.transition = "none"; delete c.transition_dur; }
    target.transition = k; if (d) target.transition_dur = d; else delete target.transition_dur; touch(); select({ type: "trans", id: target.id }); E.ctx.toast(`transition ${fmt(outOf(target.end))} वाले कट पर गया`); });
}

// ---- several timelines (versions) in one project — server: api/timelines_api.py
function tlActiveName() { const st = E.p.meta?.timelines; const t = st?.list?.find((x) => x.id === st.active); return t?.name || "मुख्य"; }
function openTimelines() {
  const m = $("#ed-modal", E.root); const { esc, api, toast } = E.ctx; const dis = E.canEdit ? "" : "disabled";
  const close = () => { m.hidden = true; m.innerHTML = ""; };
  const draw = (v, busy = "") => {
    m.hidden = false;
    m.innerHTML = `<div class="modal tlmodal"><div class="row between"><h2>🎞 Timelines</h2><button class="ibtn" data-tlx>✕</button></div>
      <p class="small muted">एक ही recording के कई versions — हर एक के अपने कट, text, clips, music। Export उसी timeline का बनेगा जो खुली है।</p>
      <ul class="plist tllist">${v.timelines.map((t) => `<li class="${t.active ? "sel" : ""}">
        <span class="grow"><b>${esc(t.name)}</b>${t.active ? ` <span class="tag">खुली है</span>` : ""}<br><span class="small muted">${fmt(t.output_seconds)} · ${t.cuts} कट · ${t.items} items</span></span>
        ${t.active ? "" : `<button class="btn small primary" data-tlgo="${t.id}" ${dis}>खोलें</button>`}
        <button class="ibtn" data-tlren="${t.id}" title="नाम बदलें" ${dis}>✎</button>
        <button class="ibtn" data-tldup="${t.id}" title="इसकी copy बनाएँ" ${dis}>⧉</button>
        ${t.active ? "" : `<button class="ibtn" data-tldel="${t.id}" title="हटाएँ" ${dis}>🗑</button>`}</li>`).join("")}</ul>
      <div class="irow" style="flex-wrap:wrap;gap:.4rem"><button class="btn small primary" data-tlnew="current" ${dis}>＋ इसकी copy से नई</button><button class="btn small" data-tlnew="blank" ${dis}>＋ खाली नई</button></div>
      <p class="small" id="tl-msg">${esc(busy)}</p></div>`;
    $("[data-tlx]", m).onclick = close; m.onclick = (e) => { if (e.target === m) close(); };
    const run = async (fn, msg) => { const el = $("#tl-msg", m); if (el) el.textContent = msg; try { await fn(); } catch (er) { toast(er.message); if (el) el.textContent = ""; } };
    // switching: everything here is saved first, then the page opens the other timeline fresh
    const go = (id) => run(async () => { await flush(); await api("POST", `/projects/${E.pid}/timelines/${id}/switch`); toast("timeline बदली — खुल रही है…"); setTimeout(() => location.reload(), 300); }, "सेव करके बदल रहे हैं…");
    $$("[data-tlgo]", m).forEach((b) => (b.onclick = () => go(b.dataset.tlgo)));
    $$("[data-tlnew]", m).forEach((b) => (b.onclick = () => { const blank = b.dataset.tlnew === "blank"; const name = prompt("नई timeline का नाम", blank ? "नई timeline" : `${tlActiveName()} — copy`); if (name == null) return;
      run(async () => { await flush(); const r = await api("POST", `/projects/${E.pid}/timelines`, { name, from: blank ? "blank" : "current", switch: true }); toast(`“${name}” बनी — खुल रही है…`); setTimeout(() => location.reload(), 300); return r; }, "बना रहे हैं…"); }));
    $$("[data-tldup]", m).forEach((b) => (b.onclick = () => { const t = v.timelines.find((x) => x.id === b.dataset.tldup); const name = prompt("copy का नाम", `${t.name} — copy`); if (name == null) return;
      run(async () => { if (t.active) await flush(); draw(await api("POST", `/projects/${E.pid}/timelines`, { name, from: t.active ? "current" : t.id })); }, "copy बन रही है…"); }));
    $$("[data-tlren]", m).forEach((b) => (b.onclick = () => { const t = v.timelines.find((x) => x.id === b.dataset.tlren); const name = prompt("नया नाम", t.name); if (!name) return;
      run(async () => { const r = await api("PATCH", `/projects/${E.pid}/timelines/${t.id}`, { name }); E.p.meta = { ...(E.p.meta || {}), timelines: { ...(E.p.meta?.timelines || {}), active: r.active, list: r.timelines.map((x) => ({ id: x.id, name: x.name })) } }; const n = $("#tl-name", E.root); if (n) n.textContent = tlActiveName(); draw(r); }, "…"); }));
    $$("[data-tldel]", m).forEach((b) => (b.onclick = () => { const t = v.timelines.find((x) => x.id === b.dataset.tldel); if (!confirm(`«${t.name}» हमेशा के लिए हटाएँ?`)) return;
      run(async () => draw(await api("DELETE", `/projects/${E.pid}/timelines/${t.id}`)), "हटा रहे हैं…"); }));
  };
  m.hidden = false; m.innerHTML = `<div class="modal"><p class="small muted">लोड हो रहा है…</p></div>`;
  api("GET", `/projects/${E.pid}/timelines`).then((v) => draw(v)).catch((er) => { toast(er.message); close(); });
}
