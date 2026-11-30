// 3D Product editor — name the parts of a .glb (End Carriage, Bridge Girders, Hoist…), put a callout anchor on
// each, pick a camera shot (orbit / push-in / slide / top-down, auto-suggested from the part's size), take a
// snapshot of every shot, save the "product rig" and make a 3D product explainer video from it.
// Opened from «मेरे 3D models» (models3d.js → 🏷 Parts). API: /api/product3d/* (server/vividora/api/product3d_api.py).
// Camera maths = engine/product3d.camera_at, render-service/model3d/player.mjs, server/tools/blender_model3d.py.

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export const SHOTS = ["orbit", "push_in", "slide", "top_down", "static"];
export const SHOT_LABEL = { auto: "अपने-आप", orbit: "चारों ओर (orbit)", push_in: "पास जाए (push-in)", slide: "साथ चले (slide)", top_down: "ऊपर से (top-down)", static: "ठहरा (static)" };
export const HERO_T = { orbit: 0.5, push_in: 1, slide: 0.5, top_down: 1, static: 0 };
const BACKDROPS = { studio_dark: [0x1a1f27, 0x07090c], industrial: [0x2a2620, 0x0c0b09], plain: [0x101215, 0x101215] };
const LIGHTINGS = ["studio", "soft", "dramatic", "industrial"];
const FOV = 35;

const CSS = `.p3-modal{position:fixed;inset:0;z-index:210;background:#07090c;display:flex;flex-direction:column}
.p3-top{display:flex;gap:.5rem;align-items:center;flex-wrap:wrap;padding:.5rem .7rem;border-bottom:1px solid var(--line,#2a2f38);background:var(--panel,#12161c)}
.p3-top b{font-size:1rem;margin-right:auto}.p3-main{flex:1;display:grid;grid-template-columns:240px 1fr 340px;min-height:0}
.p3-side{overflow:auto;padding:.5rem;border-right:1px solid var(--line,#2a2f38);background:var(--panel,#12161c);font-size:.85rem}
.p3-right{border-right:0;border-left:1px solid var(--line,#2a2f38)}
.p3-node{display:flex;align-items:center;gap:.3rem;padding:.15rem .3rem;border-radius:6px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.p3-node:hover{background:rgba(255,255,255,.06)}.p3-node.sel{background:rgba(0,229,255,.18);outline:1px solid #00e5ff}
.p3-node.named{color:#00e5ff}.p3-stage{position:relative;min-width:0;min-height:0}
.p3-stage canvas{position:absolute;inset:0;width:100%;height:100%;display:block;touch-action:none}
.p3-stage .ov{pointer-events:none}.p3-hint{position:absolute;left:.6rem;bottom:.5rem;font-size:.78rem;color:#b9c2cf;background:rgba(0,0,0,.45);padding:.2rem .5rem;border-radius:6px}
.p3-part{border:1px solid var(--line,#2a2f38);border-radius:10px;padding:.45rem;margin:.4rem 0;display:flex;flex-direction:column;gap:.3rem}
.p3-part.sel{border-color:#00e5ff}.p3-part input,.p3-part select,.p3-part textarea,.p3-side select,.p3-side input{width:100%;box-sizing:border-box}
.p3-row{display:flex;gap:.3rem;align-items:center;flex-wrap:wrap}.p3-row>*{flex:1}.p3-row .btn{flex:0 0 auto}
.p3-snap{width:54px;height:54px;object-fit:cover;border-radius:6px;border:1px solid var(--line,#2a2f38);flex:0 0 auto!important}
@media (max-width:900px){.p3-main{grid-template-columns:1fr;grid-template-rows:38vh 1fr auto}.p3-side{max-height:30vh}}`;
function css() { if (!document.getElementById("p3-css")) { const s = document.createElement("style"); s.id = "p3-css"; s.textContent = CSS; document.head.appendChild(s); } }

// ---------------------------------------------------------------- camera maths (same as engine/product3d.camera_at)
export const ease = (t) => { t = Math.max(0, Math.min(1, t)); return t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2; };
export function cameraAt(shot, frame, t, aspect = 9 / 16) {
  const e = ease(t), c = [...(shot.focus || frame.center || [0, 0, 0])], big = +frame.radius || 1;
  let r = Math.max(+shot.radius || big, 0.03 * big);
  const kind = shot.shot || "orbit", ext = [...(shot.extent || [r, r, r])];
  if (kind === "slide") r = Math.max([...ext].sort((a, b) => a - b)[1] / 2, Math.max(...ext) * 0.15, 0.03 * big);
  let d = r / Math.sin((FOV * Math.PI) / 360) * 1.15;
  if (aspect < 1) d /= Math.max(aspect, 0.45) ** 0.85;
  const fc = frame.center || c, dx = c[0] - fc[0], dz = c[2] - fc[2];
  const az0 = Math.hypot(dx, dz) > 0.1 * big ? Math.atan2(dx, dz) : 0.6;
  let tgt = [...c], az, el, dist;
  if (kind === "orbit") [az, el, dist] = [az0 - 0.5 + e, 0.35, d];
  else if (kind === "push_in") [az, el, dist] = [az0, 0.25, d * (1.9 - 0.9 * e)];
  else if (kind === "top_down") [az, el, dist] = [az0 + 0.3 * e, 0.9 + 0.45 * e, d * 1.1];
  else if (kind === "slide") {
    const axis = ext[0] >= ext[2] ? [1, 0, 0] : [0, 0, 1], span = Math.max(...ext) * 0.8 * (e - 0.5);
    tgt = c.map((v, i) => v + axis[i] * span); [az, el, dist] = [(axis[0] ? 0 : Math.PI / 2) + 0.35, 0.3, d * 0.9];
  } else [az, el, dist] = [az0, 0.3, d];
  return { pos: [tgt[0] + dist * Math.cos(el) * Math.sin(az), tgt[1] + dist * Math.sin(el), tgt[2] + dist * Math.cos(el) * Math.cos(az)], target: tgt };
}
export function suggestShot(box, model) {   // = engine/product3d.suggest_shot
  if (!box || !model) return { type: "orbit", duration: 4 };
  const s = [...box.size].sort((a, b) => b - a), ratio = box.radius / Math.max(model.radius, 1e-9);
  const flat = box.size[1] < 0.25 * Math.max(box.size[0], box.size[2], 1e-9);
  if (ratio > 0.95) return { type: "orbit", duration: 4.5 };
  if (s[0] > 3 * Math.max(s[1], 1e-9) && ratio > 0.25) return { type: "slide", duration: 4.5 };
  if (ratio > 0.7) return { type: "orbit", duration: 4.5 };
  if (flat && box.center[1] > model.center[1] + 0.15 * model.size[1]) return { type: "top_down", duration: 4 };
  return { type: "push_in", duration: 3.5 };
}

// draw a callout (dot, leader line, label) on a 2D canvas at the projected anchor
export function drawCallout(g, x, y, text, color = "#00E5FF", scale = 1) {
  const W = g.canvas.width, H = g.canvas.height, right = x < 0.55 * W, len = (W < H ? 0.15 : 0.1) * W;
  const ly = Math.max(0.1 * H, Math.min(0.66 * H, y)), ex = Math.max(0.05 * W, Math.min(0.95 * W, right ? x + len : x - len));
  g.save(); g.strokeStyle = g.fillStyle = color; g.lineWidth = Math.max(2, 4 * scale);
  g.beginPath(); g.arc(x, y, 7 * scale, 0, 7); g.fill();
  g.beginPath(); g.moveTo(x, y); if (Math.abs(ly - y) > 2) g.lineTo(x, ly); g.lineTo(ex, ly); g.stroke();
  if (text) {
    const fs = Math.round(Math.min(W, H) * 0.04), label = /^[\x00-\x7f]*$/.test(text) ? text.toUpperCase() : text;
    g.font = `700 ${fs}px Poppins, Inter, sans-serif`; const tw = g.measureText(label).width, pad = fs * 0.35;
    const bx = right ? ex + fs * 0.3 : ex - fs * 0.3 - tw - 2 * pad;
    g.fillStyle = "rgba(0,0,0,.55)"; g.fillRect(bx, ly - fs * 0.75, tw + 2 * pad, fs * 1.5);
    g.fillStyle = "#fff"; g.textBaseline = "middle"; g.fillText(label, bx + pad, ly);
  }
  g.restore();
}

function lightRig(THREE, scene, kind, frame) {
  const R = frame.radius || 1, C = new THREE.Vector3(...frame.center);
  const rigs = { studio: [[2.6, [1, 1.3, 1.2], 0xffffff], [0.9, [-1.3, 0.6, 0.6], 0xdfe8ff], [1.6, [0, 1.2, -1.5], 0xffffff]],
    soft: [[1.5, [1, 1.4, 1], 0xffffff], [1.1, [-1.2, 1, 1], 0xffffff]],
    dramatic: [[3.4, [1.4, 0.8, 0.4], 0xfff1dd], [2.2, [-0.6, 1, -1.5], 0x9fd8ff]],
    industrial: [[2.6, [0.8, 1.6, 1], 0xffe2b8], [0.8, [-1.5, 0.5, -0.2], 0xc8d4e0], [1.8, [0, 0.9, -1.6], 0xffd9a0]] };
  const g = new THREE.Group();
  g.add(new THREE.HemisphereLight(0xffffff, 0x2a2f38, kind === "dramatic" ? 0.35 : 0.8));
  for (const [i, d, col] of rigs[kind] || rigs.studio) { const l = new THREE.DirectionalLight(col, i); l.position.set(C.x + d[0] * R * 3, C.y + d[1] * R * 3, C.z + d[2] * R * 3); l.target.position.copy(C); g.add(l, l.target); }
  scene.add(g); return g;
}

// ---------------------------------------------------------------- the editor
export async function openEditor(item, ctx) {
  css();
  const { S, api, toast } = ctx;
  const canEdit = S.user?.role !== "viewer";
  const THREE = await import("./three.module.min.js"); const { GLTFLoader } = await import("./gltf-loader.js");
  const modal = document.createElement("div"); modal.className = "p3-modal";
  modal.innerHTML = `<div class="p3-top"><b>🏷 3D Product — ${esc(item.name)}</b>
    <span class="small muted" id="p3-st">लोड हो रहा है…</span>
    ${canEdit ? `<button class="btn small primary" id="p3-save">💾 सेव</button><button class="btn small" id="p3-snapall" title="हर shot की तस्वीर — 3D renderer न हो तो इन्हीं से video बनती है">📸 सभी shots</button><button class="btn small" id="p3-run">🎬 Video बनाएँ</button>` : ""}
    <button class="btn small quiet" id="p3-json">⬇ rig JSON</button><button class="btn small quiet" id="p3-x">✕ बंद</button></div>
    <div class="p3-main"><div class="p3-side" id="p3-tree"></div><div class="p3-stage"><canvas id="p3-c"></canvas><canvas class="ov" id="p3-ov"></canvas><div class="p3-hint" id="p3-hint">खींचकर घुमाएँ · scroll से zoom · Shift+खींचें = खिसकाएँ · हिस्से पर click = चुनें</div></div><div class="p3-side p3-right" id="p3-parts"></div></div>`;
  document.body.appendChild(modal);
  const $ = (s) => modal.querySelector(s), st = $("#p3-st");
  let info, rig, dead = false, raf = 0;
  try {
    info = await api("GET", `/product3d/models/${item.id}/nodes`);
    rig = (await api("GET", `/product3d/rigs/${item.id}`)).rig;
  } catch (e) { st.textContent = e.message; st.style.color = "#ff6b5e"; return; }
  const frame = { center: info.bbox?.center || [0, 0, 0], radius: info.bbox?.radius || 1 };
  rig = rig || { name: item.name, size: "9:16", background: "studio_dark", lighting: "studio", overview: { shot: { type: "orbit", duration: 4 } }, parts: [] };
  rig.overview = rig.overview || { shot: { type: "orbit", duration: 4 } };
  const nodeBy = new Map(info.nodes.map((n) => [n.index, n]));
  let sel = null, selPart = -1, anchorMode = false, dirty = false, preview = null;

  // three.js
  const canvas = $("#p3-c"), ov = $("#p3-ov"), og = ov.getContext("2d");
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(FOV, 1, frame.radius * 0.005, frame.radius * 80);
  let lights = null;
  const setLook = () => {
    const [a, b] = BACKDROPS[rig.background] || [parseInt(String(rig.background).slice(1), 16) || 0x15191f, 0x07090c];
    scene.background = new THREE.Color(b).lerp(new THREE.Color(a), 0.6);
    if (lights) scene.remove(lights); lights = lightRig(THREE, scene, rig.lighting, frame);
  };
  setLook();
  const floor = new THREE.Mesh(new THREE.CircleGeometry(frame.radius * 4, 48), new THREE.MeshStandardMaterial({ color: 0x1b1f26, roughness: 0.95 }));
  floor.rotation.x = -Math.PI / 2; floor.position.set(frame.center[0], (info.bbox?.min?.[1] ?? 0) - frame.radius * 0.002, frame.center[2]); scene.add(floor);
  const helpers = new THREE.Group(); scene.add(helpers);
  const marker = new THREE.Mesh(new THREE.SphereGeometry(frame.radius * 0.012, 16, 12), new THREE.MeshBasicMaterial({ color: 0x00e5ff, depthTest: false }));
  marker.renderOrder = 9; marker.visible = false; helpers.add(marker);
  let box = null;
  const objByNode = new Map();
  let root = null;
  const orbit = { az: 0.7, el: 0.35, dist: frame.radius * 3.2, target: new THREE.Vector3(...frame.center) };
  const placeCam = () => { const { az, el, dist, target: t } = orbit; cam.position.set(t.x + dist * Math.cos(el) * Math.sin(az), t.y + dist * Math.sin(el), t.z + dist * Math.cos(el) * Math.cos(az)); cam.lookAt(t); };
  const size = () => { const w = canvas.clientWidth, h = canvas.clientHeight; if (!w || !h) return; renderer.setSize(w, h, false); ov.width = w; ov.height = h; cam.aspect = w / h; cam.updateProjectionMatrix(); };
  const project = (p) => { const v = new THREE.Vector3(...p).project(cam); return [(v.x + 1) / 2, (1 - v.y) / 2, v.z]; };
  const partShot = (p) => ({ shot: p.shot?.type && p.shot.type !== "auto" ? p.shot.type : suggestShot(nodeBy.get(p.node)?.bbox, info.bbox).type, focus: p.focus, radius: p.radius, extent: p.extent });
  const ovShot = () => ({ shot: rig.overview.shot?.type || "orbit", focus: frame.center, radius: frame.radius });
  const drawOverlay = () => {
    og.clearRect(0, 0, ov.width, ov.height);
    const p = preview ? preview.part : rig.parts[selPart];
    if (!p || !p.anchor) return;
    const [x, y, z] = project(p.anchor); if (z > 1) return;
    drawCallout(og, x * ov.width, y * ov.height, p.name, "#00E5FF", Math.min(ov.width, ov.height) / 900);
  };
  const loop = (now) => {
    if (dead) return;
    size();
    if (preview) {
      const t = (now - preview.t0) / 1000 / preview.dur;
      const c = cameraAt(preview.shot, frame, Math.min(1, t), cam.aspect);
      cam.position.set(...c.pos); cam.lookAt(new THREE.Vector3(...c.target));
      if (t >= 1.15) { preview = null; placeCam(); }
    } else placeCam();
    if (box) box.update();
    renderer.render(scene, cam); drawOverlay();
    raf = requestAnimationFrame(loop);
  };
  const close = () => { if (dirty && !confirm("बिना सेव किए बंद करें?")) return; dead = true; cancelAnimationFrame(raf); renderer.dispose(); modal.remove(); };
  $("#p3-x").onclick = close;

  // pointer: orbit / pan / zoom / pick
  let drag = null;
  canvas.onpointerdown = (e) => { drag = { x: e.clientX, y: e.clientY, moved: 0, pan: e.shiftKey || e.button === 2 }; canvas.setPointerCapture(e.pointerId); preview = null; };
  canvas.onpointermove = (e) => {
    if (!drag) return; const dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag.moved += Math.abs(dx) + Math.abs(dy); drag.x = e.clientX; drag.y = e.clientY;
    if (drag.pan) { const k = orbit.dist * 0.0015, right = new THREE.Vector3().setFromMatrixColumn(cam.matrix, 0), up = new THREE.Vector3().setFromMatrixColumn(cam.matrix, 1); orbit.target.addScaledVector(right, -dx * k).addScaledVector(up, dy * k); }
    else { orbit.az -= dx * 0.008; orbit.el = Math.max(-0.2, Math.min(1.5, orbit.el + dy * 0.006)); }
  };
  canvas.onpointerup = (e) => { const d = drag; drag = null; if (d && d.moved < 5) pick(e); };
  canvas.oncontextmenu = (e) => e.preventDefault();
  canvas.onwheel = (e) => { e.preventDefault(); orbit.dist = Math.max(frame.radius * 0.05, Math.min(frame.radius * 20, orbit.dist * (1 + e.deltaY * 0.001))); };
  const ray = new THREE.Raycaster();
  function pick(e) {
    if (!root) return;
    const r = canvas.getBoundingClientRect();
    ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), cam);
    const hit = ray.intersectObject(root, true)[0];
    if (!hit) return;
    if (anchorMode && selPart >= 0) {
      rig.parts[selPart].anchor = hit.point.toArray().map((v) => +v.toFixed(5)); delete rig.parts[selPart].anchor2d;
      anchorMode = false; dirty = true; $("#p3-hint").textContent = "anchor लग गया ✓"; drawParts(); showMarker(); return;
    }
    let o = hit.object; const assoc = info._assoc;
    while (o && !(assoc.get(o) && assoc.get(o).nodes !== undefined && nodeBy.get(assoc.get(o).nodes))) o = o.parent;
    if (o) selectNode(assoc.get(o).nodes, hit.point.toArray());
  }
  function showMarker() { const p = rig.parts[selPart]; marker.visible = !!(p && p.anchor); if (marker.visible) marker.position.set(...p.anchor); }
  function selectNode(idx, point) {
    sel = idx; if (box) { helpers.remove(box); box = null; }
    const o = objByNode.get(idx); if (o) { box = new THREE.BoxHelper(o, 0x00e5ff); helpers.add(box); }
    const k = rig.parts.findIndex((p) => p.node === idx); if (k >= 0) { selPart = k; showMarker(); }
    info._lastPoint = point || null; drawTree(); drawParts();
  }

  // node tree
  function drawTree() {
    const named = new Set(rig.parts.map((p) => p.node));
    $("#p3-tree").innerHTML = `<div class="small muted" style="margin-bottom:.3rem">Nodes (${info.nodes.length}) · model के हिस्से</div>` + info.nodes.map((n) =>
      `<div class="p3-node${n.index === sel ? " sel" : ""}${named.has(n.index) ? " named" : ""}" data-i="${n.index}" style="padding-left:${0.3 + n.depth * 0.8}rem" title="${esc(n.name)}">${n.mesh != null ? "▣" : "▸"} ${esc(n.name)}</div>`).join("");
    $("#p3-tree").querySelectorAll(".p3-node").forEach((el) => { el.onclick = () => selectNode(+el.dataset.i); el.ondblclick = () => addPart(+el.dataset.i); });
  }

  // parts panel
  const shotSel = (v, id) => `<select data-k="${id}">${["auto", ...SHOTS].map((s) => `<option value="${s}"${(v || "auto") === s ? " selected" : ""}>${SHOT_LABEL[s]}</option>`).join("")}</select>`;
  function addPart(idx) {
    if (idx == null) return toast("पहले model पर या बाएँ list में कोई हिस्सा चुनें");
    if (rig.parts.some((p) => p.node === idx)) return toast("यह हिस्सा पहले से है");
    if (rig.parts.length >= 12) return toast("ज़्यादा से ज़्यादा 12 हिस्से");
    const n = nodeBy.get(idx), b = n?.bbox, sug = suggestShot(b, info.bbox);
    rig.parts.push({ node: idx, node_name: n?.name, name: (n?.name || "Part").replace(/[_.]+/g, " ").replace(/\s+\d+$/, "").trim().slice(0, 60), description: "",
      anchor: info._lastPoint || b?.center || frame.center, shot: { type: "auto", auto: true, duration: sug.duration }, focus: b?.center, extent: b?.size, radius: b?.radius });
    selPart = rig.parts.length - 1; dirty = true; drawTree(); drawParts(); showMarker();
  }
  function drawParts() {
    const thumb = (s) => s?.url ? `<img class="p3-snap" src="${esc(s.url)}" alt="">` : "";
    $("#p3-parts").innerHTML = `<div class="p3-row"><label class="small">नाम<input id="p3-name" value="${esc(rig.name)}" ${canEdit ? "" : "disabled"}></label></div>
      <div class="p3-row" style="margin-top:.3rem"><select id="p3-size"><option value="9:16"${rig.size === "9:16" ? " selected" : ""}>9:16 reel</option><option value="16:9"${rig.size === "16:9" ? " selected" : ""}>16:9</option></select>
      <select id="p3-bg">${Object.keys(BACKDROPS).map((b) => `<option${rig.background === b ? " selected" : ""}>${b}</option>`).join("")}</select>
      <select id="p3-light">${LIGHTINGS.map((b) => `<option${rig.lighting === b ? " selected" : ""}>${b}</option>`).join("")}</select></div>
      <div class="p3-part" data-p="ov"><b>🎬 पूरा product (overview)</b><div class="p3-row">${thumb(rig.overview.snapshot)}${shotSel(rig.overview.shot?.type || "orbit", "shot")}<input type="number" min="0.5" max="30" step="0.5" data-k="dur" value="${rig.overview.shot?.duration || 4}" title="सेकंड"></div>
      <div class="p3-row"><button class="btn small quiet" data-a="play">▶ देखें</button>${canEdit ? `<button class="btn small quiet" data-a="snap">📸</button>` : ""}</div></div>
      <div class="p3-row" style="margin:.4rem 0"><b>हिस्से (${rig.parts.length})</b>${canEdit ? `<button class="btn small" id="p3-add">＋ चुना हुआ हिस्सा जोड़ें</button>` : ""}</div>
      ${rig.parts.length ? "" : `<p class="small muted">model पर किसी हिस्से को click करें (या बाएँ list में double-click), फिर «＋ जोड़ें»। नाम लिखें — जैसे End Carriage, Bridge Girders, Hoist।</p>`}
      ${rig.parts.map((p, k) => { const sug = suggestShot(nodeBy.get(p.node)?.bbox, info.bbox); return `<div class="p3-part${k === selPart ? " sel" : ""}" data-p="${k}">
        <div class="p3-row">${thumb(p.snapshot)}<input data-k="name" value="${esc(p.name)}" placeholder="हिस्से का नाम" maxlength="60"></div>
        <textarea data-k="desc" rows="2" placeholder="यह क्या करता है? (AI इसी से voice-over लिखेगा)" maxlength="400">${esc(p.description || "")}</textarea>
        <div class="p3-row">${shotSel(p.shot?.auto ? "auto" : p.shot?.type, "shot")}<input type="number" min="0.5" max="30" step="0.5" data-k="dur" value="${p.shot?.duration || sug.duration}" title="सेकंड"></div>
        <div class="small muted">सुझाव: ${SHOT_LABEL[sug.type]} · node «${esc(p.node_name || nodeBy.get(p.node)?.name || p.node)}»${p.anchor2d ? " · 📸 anchor ✓" : ""}</div>
        <div class="p3-row"><button class="btn small quiet" data-a="anchor" title="फिर model पर click करें">📍 anchor</button><button class="btn small quiet" data-a="play">▶</button>${canEdit ? `<button class="btn small quiet" data-a="snap">📸</button><button class="btn small quiet" data-a="up">↑</button><button class="btn small danger" data-a="del">🗑</button>` : ""}</div></div>`; }).join("")}`;
    const P = $("#p3-parts");
    const nm = P.querySelector("#p3-name"); nm.oninput = () => { rig.name = nm.value; dirty = true; };
    P.querySelector("#p3-size").onchange = (e) => { rig.size = e.target.value; dirty = true; };
    P.querySelector("#p3-bg").onchange = (e) => { rig.background = e.target.value; dirty = true; setLook(); };
    P.querySelector("#p3-light").onchange = (e) => { rig.lighting = e.target.value; dirty = true; setLook(); };
    const add = P.querySelector("#p3-add"); if (add) add.onclick = () => addPart(sel);
    P.querySelectorAll(".p3-part").forEach((el) => {
      const k = el.dataset.p, isOv = k === "ov", p = isOv ? rig.overview : rig.parts[+k];
      el.onclick = (e) => { if (isOv || e.target.closest("button,input,select,textarea")) return; selPart = +k; selectNode(p.node); };
      el.querySelectorAll("[data-k]").forEach((inp) => {
        inp.onchange = inp.oninput = () => {
          const v = inp.value; dirty = true;
          if (inp.dataset.k === "name") p.name = v.slice(0, 60);
          else if (inp.dataset.k === "desc") p.description = v.slice(0, 400);
          else if (inp.dataset.k === "shot") p.shot = { ...(p.shot || {}), type: v, auto: v === "auto" };
          else if (inp.dataset.k === "dur") p.shot = { ...(p.shot || {}), duration: Math.max(0.5, Math.min(30, +v || 4)) };
        };
      });
      el.querySelectorAll("[data-a]").forEach((b) => b.onclick = async () => {
        const a = b.dataset.a;
        if (a === "anchor") { selPart = +k; anchorMode = true; $("#p3-hint").textContent = "📍 अब model पर उस जगह click करें जहाँ label की line लगे"; drawParts(); }
        else if (a === "play") { const shot = isOv ? ovShot() : partShot(p); preview = { shot, dur: p.shot?.duration || 4, t0: performance.now(), part: isOv ? null : p }; }
        else if (a === "del") { if (!confirm(`«${p.name}» हटाएँ?`)) return; rig.parts.splice(+k, 1); selPart = -1; dirty = true; drawTree(); drawParts(); showMarker(); }
        else if (a === "up" && +k > 0) { const [x] = rig.parts.splice(+k, 1); rig.parts.splice(+k - 1, 0, x); selPart = +k - 1; dirty = true; drawParts(); }
        else if (a === "snap") { try { if (dirty) await save(); await snapshot(isOv ? "overview" : +k); drawParts(); toast("📸 snapshot ✓"); } catch (e) { toast(e.message); } }
      });
    });
  }

  // save / snapshots / run
  const payload = () => ({ ...rig, parts: rig.parts.map((p) => ({ ...p, shot: { type: p.shot?.auto ? "auto" : p.shot?.type || "auto", duration: p.shot?.duration } })) });
  async function save() {
    if (!rig.name.trim()) throw new Error("product का नाम लिखें");
    rig = (await api("PUT", `/product3d/rigs/${item.id}`, { rig: payload() })).rig; dirty = false; st.textContent = "सेव ✓"; drawTree(); drawParts();
  }
  async function snapshot(which) {
    const [W, H] = rig.size === "16:9" ? [1920, 1080] : [1080, 1920];
    const keep = { w: canvas.width, h: canvas.height, pr: renderer.getPixelRatio(), aspect: cam.aspect };
    const isOv = which === "overview", p = isOv ? null : rig.parts[which];
    const shot = isOv ? ovShot() : partShot(p), c = cameraAt(shot, frame, HERO_T[shot.shot] ?? 0.5, W / H);
    helpers.visible = false; preview = null;
    renderer.setPixelRatio(1); renderer.setSize(W, H, false); cam.aspect = W / H; cam.updateProjectionMatrix();
    cam.position.set(...c.pos); cam.lookAt(new THREE.Vector3(...c.target)); cam.updateMatrixWorld();
    renderer.render(scene, cam);
    const blob = await new Promise((res) => canvas.toBlob(res, "image/png"));
    let ax = "", ay = "";
    if (p?.anchor) { const [x, y, z] = project(p.anchor); if (z <= 1 && x >= 0 && x <= 1 && y >= 0 && y <= 1) [ax, ay] = [x.toFixed(4), y.toFixed(4)]; }
    helpers.visible = true; renderer.setPixelRatio(keep.pr); cam.aspect = keep.aspect; cam.updateProjectionMatrix(); size();
    const fd = new FormData(); fd.append("file", blob, "shot.png"); fd.append("part", String(which)); fd.append("ax", ax); fd.append("ay", ay);
    const r = await fetch(`/api/product3d/rigs/${item.id}/snapshot`, { method: "POST", headers: { authorization: "Bearer " + S.token }, body: fd });
    const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(d.error || r.statusText);
    if (p && !ax) toast(`«${p.name}» का anchor इस shot में नहीं दिखा — callout नहीं बनेगा; anchor या shot बदलें`);
    rig = d.rig;
  }
  if (canEdit) {
    $("#p3-save").onclick = async () => { try { await save(); toast("rig सेव ✓"); } catch (e) { toast(e.message); } };
    $("#p3-snapall").onclick = async () => {
      try {
        if (!rig.parts.length) return toast("पहले कम से कम एक हिस्सा जोड़ें");
        await save();
        for (const w of ["overview", ...rig.parts.map((_, k) => k)]) { st.textContent = `📸 ${w === "overview" ? "overview" : rig.parts[w].name}…`; await snapshot(w); }
        st.textContent = "सभी snapshots ✓"; drawParts();
      } catch (e) { toast(e.message); st.textContent = e.message; }
    };
    $("#p3-run").onclick = async () => {
      try {
        if (dirty) await save();
        if (!rig.parts.length) return toast("पहले हिस्सों के नाम दें");
        const topic = prompt("Video का विषय (जैसे: Double Girder EOT Crane — mines के लिए)", rig.name); if (!topic || !topic.trim()) return;
        const notes = prompt("Product की जानकारी (capacity, span, फ़ायदे, कीमत / contact) — खाली भी चलेगा", "") || "";
        const r = await api("POST", "/patterns/product_explainer/run", { topic: topic.trim(), notes, rig_id: item.id });
        toast("🎬 Video बन रही है — project में दिखेगी"); dead = true; cancelAnimationFrame(raf); renderer.dispose(); modal.remove(); location.hash = `#/projects/${r.project_id}`;
      } catch (e) { toast(e.message); }
    };
  }
  $("#p3-json").onclick = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(payload(), null, 2)], { type: "application/json" })); a.download = `${(rig.name || "rig").replace(/[^\wऀ-ॿ-]+/g, "_")}.rig.json`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000); };
  addEventListener("keydown", function onKey(e) { if (dead) return removeEventListener("keydown", onKey); if (e.key === "Escape" && !anchorMode) close(); else if (e.key === "Escape") { anchorMode = false; $("#p3-hint").textContent = "anchor रद्द"; } });

  drawTree(); drawParts();
  new GLTFLoader().load(info.url || item.url, (g) => {
    root = g.scene; info._assoc = g.parser.associations;
    root.traverse((o) => { const a = g.parser.associations.get(o); if (a && a.nodes !== undefined && !objByNode.has(a.nodes)) objByNode.set(a.nodes, o); if (o.isMesh) for (const m of [].concat(o.material || [])) { m.side = THREE.DoubleSide; } });
    scene.add(root);
    st.textContent = `${info.nodes.length} nodes · ${rig.parts.length} हिस्से`;
    raf = requestAnimationFrame(loop);
  }, undefined, (e) => { st.textContent = "model खुल नहीं पाया: " + (e?.message || e); st.style.color = "#ff6b5e"; });
}
