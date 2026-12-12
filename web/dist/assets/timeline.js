// 🎞 Timeline Editor — open straight into editing, like a normal video editor: drop videos / photos (or pick them
// from the Library), set their order, and the editor opens with every frame kept (no auto-cut, no transcript).
// Inside the editor, more files can be dropped any time (editor.js → file drop).
let T = null;
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const VID = /\.(mp4|mov|mkv|webm|m4v|avi|mts|m2ts|3gp|wmv|mpg|mpeg)$/i;
const IMG = /\.(jpe?g|png|webp|bmp)$/i;
const fmtSize = (b) => (b > 1e9 ? (b / 1e9).toFixed(1) + " GB" : (b / 1e6).toFixed(b > 1e7 ? 0 : 1) + " MB");

function css() {
  if ($("#tle-css")) return;
  const s = document.createElement("style");
  s.id = "tle-css";
  s.textContent = `
.tle{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(260px,1fr);gap:1rem;align-items:start}
@media(max-width:900px){.tle{grid-template-columns:1fr}}
.tle .sec{border:1px solid var(--line);border-radius:12px;padding:.8rem;background:var(--panel);margin-bottom:.7rem;min-width:0}
.tle .sec h4{margin:0 0 .5rem;font-size:.95rem}
.tle .drop{border:2px dashed var(--line);border-radius:14px;padding:2rem 1rem;text-align:center;cursor:pointer;background:var(--panel-2)}
.tle .drop.over{border-color:var(--amber);background:var(--amber-soft)}
.tle .drop b{display:block;font-size:1.05rem;margin-bottom:.3rem}
.tle .seq{display:grid;gap:.4rem}
.tle .it{display:grid;grid-template-columns:28px 64px minmax(0,1fr) auto;gap:.5rem;align-items:center;border:1px solid var(--line);border-radius:10px;padding:.35rem .5rem;background:var(--panel-2)}
.tle .it .n{font-weight:700;text-align:center;opacity:.7}
.tle .it .th{width:64px;height:40px;border-radius:6px;object-fit:cover;background:#000;display:block}
.tle .it .nm{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:.88rem}
.tle .it .nm small{display:block;opacity:.65}
.tle .it .bt{display:flex;gap:.2rem}
.tle .it .bt button{padding:.2rem .45rem;font-size:.8rem}
.tle .pick{display:grid;grid-template-columns:repeat(auto-fill,minmax(96px,1fr));gap:.4rem;max-height:320px;overflow:auto}
.tle .pick button{border:2px solid var(--line);border-radius:8px;padding:0;background:var(--panel-2);cursor:pointer;overflow:hidden;font-size:.7rem;color:inherit;text-align:left}
.tle .pick img,.tle .pick video{display:block;width:100%;aspect-ratio:16/10;object-fit:cover;background:#000}
.tle .pick span{display:block;padding:.15rem .3rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tle .recent a{display:flex;justify-content:space-between;gap:.5rem;padding:.4rem .2rem;border-bottom:1px solid var(--line);text-decoration:none;color:inherit}
.tle .hint{font-size:.8rem;opacity:.75;margin:.35rem 0 0}`;
  document.head.appendChild(s);
}

const esc = (s) => T.ctx.esc(s);

function seqHtml() {
  if (!T.seq.length) return `<p class="hint">अभी कुछ नहीं — ऊपर फ़ाइलें छोड़ें या Library से चुनें। जिस क्रम में यहाँ हैं, उसी क्रम में timeline पर आएँगी।</p>`;
  return `<div class="seq">${T.seq.map((x, i) => `<div class="it"><span class="n">${i + 1}</span>${x.thumb ? (x.isImg ? `<img class="th" src="${x.thumb}" alt="">` : `<video class="th" src="${x.thumb}#t=0.5" muted preload="metadata"></video>`) : `<span class="th"></span>`}
    <div class="nm">${esc(x.name)}<small>${x.lib ? "📚 Library" : fmtSize(x.file.size)} · ${x.isImg ? "photo (4 सेकंड)" : "video"}</small></div>
    <div class="bt"><button class="btn small quiet" data-mv="${i}:-1" ${i ? "" : "disabled"} title="ऊपर">↑</button><button class="btn small quiet" data-mv="${i}:1" ${i < T.seq.length - 1 ? "" : "disabled"} title="नीचे">↓</button><button class="btn small quiet" data-rm="${i}" title="हटाएँ">✕</button></div></div>`).join("")}</div>`;
}

function view() {
  const lib = (T.lib || []).filter((x) => ["broll", "image"].includes(x.kind) && (VID.test(x.name || x.path || "") || IMG.test(x.name || "") || x.kind === "image" || x.kind === "broll"));
  const recent = (T.ctx.S.projects || []).filter((p) => p.settings?.origin === "timeline").slice(0, 8);
  return `<div class="tle"><div>
    <div class="sec"><div class="drop" id="tle-drop"><input type="file" id="tle-file" accept="video/*,image/jpeg,image/png,image/webp,.mov,.mkv,.mts" multiple hidden>
      <b>🎞 Videos और photos यहाँ छोड़ें — या click करके चुनें</b><span class="small muted">कई फ़ाइलें एक साथ। Photo 4 सेकंड का clip बनती है। बड़ी फ़ाइल टूटे तो वहीं से आगे चलती है।</span></div></div>
    <div class="sec"><h4>Timeline का क्रम</h4>${seqHtml()}</div>
    <div class="sec"><div class="row" style="gap:.5rem;flex-wrap:wrap;align-items:center">
      <input id="tle-title" placeholder="Project का नाम" value="${esc(T.title)}" style="flex:1;min-width:12rem">
      <button class="btn primary" id="tle-go" ${T.seq.length && !T.busy ? "" : "disabled"}>▶ Timeline Editor खोलो</button></div>
      <div id="tle-prog" style="margin-top:.5rem"></div>
      <p class="hint">कोई auto-cut या transcript नहीं — हर frame वैसा ही रहेगा। Editor में trim, split, speed, text, sticker, music, transitions, effects सब हाथ से। बाद में और फ़ाइलें editor पर ही खींचकर डाल सकते हैं।</p></div>
  </div><div>
    <div class="sec"><h4>📚 Library से जोड़ें</h4>${lib.length ? `<div class="pick">${lib.slice(0, 120).map((x) => `<button type="button" data-lib="${x.id}" title="${esc(x.name)}">${x.kind === "image" ? `<img loading="lazy" src="${x.url}" alt="">` : `<video src="${x.url}#t=0.5" muted preload="metadata"></video>`}<span>${esc(x.name)}</span></button>`).join("")}</div><p class="hint">Click करें — क्रम में सबसे नीचे जुड़ जाएगा।</p>` : `<p class="hint">Library में अभी video/photo नहीं।</p>`}</div>
    ${recent.length ? `<div class="sec recent"><h4>पिछले Timeline edits</h4>${recent.map((p) => `<a href="#/projects/${p.id}"><span>${esc(p.title)}</span><span class="small muted">खोलें →</span></a>`).join("")}</div>` : ""}
  </div></div>`;
}

function draw() { if (T) { T.root.innerHTML = view(); bind(); } }

function addFiles(files) {
  const ok = [...files].filter((f) => VID.test(f.name) || IMG.test(f.name) || /^video\//.test(f.type));
  const bad = [...files].length - ok.length;
  for (const f of ok) T.seq.push({ file: f, name: f.name, isImg: IMG.test(f.name), thumb: URL.createObjectURL(f) });
  if (!T.title && ok[0]) T.title = ok[0].name.replace(/\.[^.]+$/, "").slice(0, 80);
  if (bad) T.ctx.toast(`${bad} फ़ाइल छोड़ी — सिर्फ़ video और photo (गाना/आवाज़ editor के Audio tab से)`);
  draw();
}

function bind() {
  const r = T.root, ctx = T.ctx;
  const drop = $("#tle-drop", r), fi = $("#tle-file", r);
  drop.onclick = () => fi.click();
  fi.onchange = () => { addFiles(fi.files); };
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); addFiles(e.dataTransfer.files); };
  $$("[data-mv]", r).forEach((b) => (b.onclick = () => { const [i, d] = b.dataset.mv.split(":").map(Number); const s = T.seq; [s[i], s[i + d]] = [s[i + d], s[i]]; draw(); }));
  $$("[data-rm]", r).forEach((b) => (b.onclick = () => { T.seq.splice(+b.dataset.rm, 1); draw(); }));
  $$("[data-lib]", r).forEach((b) => (b.onclick = () => { const x = T.lib.find((y) => y.id === b.dataset.lib); if (!x) return;
    T.seq.push({ lib: x.id, name: x.name, isImg: x.kind === "image", thumb: x.url }); if (!T.title) T.title = x.name.replace(/\.[^.]+$/, "").slice(0, 80); draw(); }));
  const t = $("#tle-title", r); t.oninput = () => { T.title = t.value; };
  $("#tle-go", r).onclick = start;
  void ctx;
}

async function start() {
  const { api, toast, go, uploadFile, uploadControl, S } = T.ctx;
  if (!T.seq.length || T.busy) return;
  T.busy = true; $("#tle-go", T.root).disabled = true;
  const prog = $("#tle-prog", T.root);
  const say = (h) => { if (prog) prog.innerHTML = h; };
  try {
    const title = (T.title || "").trim() || `Edit ${new Date().toLocaleDateString("hi-IN")}`;
    const p = await api("POST", "/projects", { title, autopilot: false, skip_transcript: true, origin: "timeline", channel_id: S.channel });
    const ctl = uploadControl ? uploadControl() : undefined;
    for (let i = 0; i < T.seq.length; i++) {
      const x = T.seq[i];
      if (x.lib) { say(`<p class="small muted">${i + 1}/${T.seq.length}: ${esc(x.name)} (Library से)</p>`); await api("POST", `/projects/${p.id}/clips/from-library`, { library_ids: [x.lib] }); continue; }
      await uploadFile(p.id, x.file, (done, total) => say(`<p class="small muted">${i + 1}/${T.seq.length}: ${esc(x.name)} — ${Math.round((done / Math.max(1, total)) * 100)}%</p><div class="progress"><i style="width:${Math.round((done / Math.max(1, total)) * 100)}%"></i></div>`), { clip: true, start: false, ctl });
    }
    say(`<p class="small muted">clips जुड़ रहे हैं — editor अपने-आप खुलेगा…</p>`);
    await api("POST", `/projects/${p.id}/start`);
    T.seq.forEach((x) => { if (x.file && x.thumb) URL.revokeObjectURL(x.thumb); });
    T.seq = [];
    toast("🎞 Timeline तैयार हो रही है — clips जुड़ते ही editor खुलेगा");
    go("/projects/" + p.id);
  } catch (e) { say(`<div class="note err">${esc(e.message)}</div>`); T.busy = false; const b = $("#tle-go", T.root); if (b) b.disabled = false; }
}

export async function mount(root, ctx) {
  css();
  T = T && T.seq?.length ? { ...T, root, ctx, busy: false } : { root, ctx, seq: [], title: "", busy: false };
  root.innerHTML = `<p class="hint">लोड हो रहा है…</p>`;
  try { T.lib = await ctx.api("GET", "/library"); } catch { T.lib = []; }
  if (!Array.isArray(T.lib)) T.lib = T.lib.items || [];
  if (!ctx.S.projects?.length) { try { ctx.S.projects = await ctx.api("GET", "/projects"); } catch { /* */ } }
  draw();
}

export function unmount() { if (T) T.root = null; }
