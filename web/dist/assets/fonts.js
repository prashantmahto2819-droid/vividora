// Font Studio — stylish Hindi + English text, India-Font style.
// 1) type once, see it in every font  2) designer: gradient, outline, 3D, glow, curve, सजावटी सिरे (curled ends)
// 3) copy-paste stylish text. Works as its own page (#/fonts) and as a pop-up inside the video editor.
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const FS = 200; // layer font size in px — everything is drawn at this size, then scaled
let F = null;

const SAMPLE = { hi: "आपका नाम", en: "Your Name" };
const CATS_ORDER = ["kalakar", "clean", "display", "elegant", "handwriting", "script", "calligraphy", "bold", "comic", "cute", "retro", "tech", "army", "horror", "gothic"];
const SIZES = { sticker: [0, 0, "Sticker (transparent)"], sq: [1080, 1080, "1:1 Post"], story: [1080, 1920, "9:16 Story/Reel"], wide: [1920, 1080, "16:9 YouTube"], portrait: [1080, 1350, "4:5 Insta"] };
const FLOURISH = [["none", "कोई नहीं"], ["curl", "🌀 Curl ऊपर"], ["curldown", "🌀 Curl नीचे"], ["swirl", "〰 Swirl"], ["spiral", "🐚 Spiral"], ["drop", "💧 Drop"], ["leaf", "🍃 पत्ती"], ["wave", "🌊 लहर"], ["hook", "⤵ Hook"]];
const UNDER = [["none", "कोई नहीं"], ["swoosh", "Swoosh"], ["wave", "लहर"], ["loop", "बीच में loop"], ["double", "दो लकीरें"], ["tail", "पूँछ (दाएँ)"]];

const DEF = () => ({ font: "Vividora Mayur", bold: false, spacing: 0, lineh: 1.15, align: "center", size: 0.82, posy: 0.5, curve: 0,
  fill: { type: "grad", c1: "#fff3b0", c2: "#f5b700", c3: "#b86b00", angle: 90 },
  stroke: { w: 4, c: "#3a1f00" }, stroke2: { w: 0, c: "#ffffff" }, shadow: { on: true, x: 4, y: 8, blur: 14, c: "#000000" },
  depth: { d: 0, c: "#6b3a00", angle: 60 }, glow: { b: 0, c: "#ffd54a" },
  fl: { start: "none", end: "none", under: "none", len: 1, thick: 1, color: "" }, canvas: { preset: "sticker", bg: "grad", bg1: "#1a1033", bg2: "#5b1a4a", img: null } });

const NOFL = { start: "none", end: "none", under: "none", len: 1, thick: 1, color: "" };
const PRESETS = {
  "कलाकार मयूर": { font: "Vividora Mayur", bold: true, fill: { type: "grad", c1: "#ffe9a8", c2: "#e0a100", c3: "#9c5b00", angle: 90 }, stroke: { w: 3, c: "#3b2200" }, stroke2: { w: 0 }, depth: { d: 0 }, glow: { b: 0 }, shadow: { on: true, x: 3, y: 8, blur: 12, c: "#000000" }, fl: NOFL },
  "शाही 3D": { font: "Vividora Shahi", fill: { type: "grad", c1: "#fff6c2", c2: "#f2c230", c3: "#a76a00", angle: 90 }, stroke: { w: 4, c: "#4a2b00" }, stroke2: { w: 0 }, depth: { d: 9, c: "#5e3600", angle: 60 }, glow: { b: 0 }, shadow: { on: true, x: 0, y: 10, blur: 18, c: "#000000" }, fl: NOFL },
  "रेखा Royal": { font: "Vividora Rekha", bold: true, fill: { type: "solid", c1: "#ffffff" }, stroke: { w: 4, c: "#c9a227" }, stroke2: { w: 8, c: "#3b0a45" }, depth: { d: 0 }, glow: { b: 0 }, fl: NOFL },
  "तूफ़ान Neon": { font: "Vividora Toofan", fill: { type: "solid", c1: "#ffffff" }, stroke: { w: 3, c: "#ff2bd6" }, stroke2: { w: 0 }, glow: { b: 30, c: "#ff2bd6" }, depth: { d: 0 }, shadow: { on: false }, canvas: { bg: "solid", bg1: "#0b0420" }, fl: NOFL },
  "लेखनी आग": { font: "Vividora Lekhni", bold: true, fill: { type: "grad", c1: "#fff200", c2: "#ff7a00", c3: "#e00000", angle: 90 }, stroke: { w: 3, c: "#3a0000" }, stroke2: { w: 0 }, glow: { b: 18, c: "#ff6a00" }, depth: { d: 0 }, fl: NOFL },
  "मयूर गुलाबी": { font: "Vividora Mayur", fill: { type: "grad", c1: "#ff7eb3", c2: "#c2185b", c3: "", angle: 90 }, stroke: { w: 0 }, stroke2: { w: 0 }, depth: { d: 0 }, glow: { b: 0 }, shadow: { on: true, x: 2, y: 5, blur: 10, c: "#00000088" }, fl: NOFL },
  "सुनहरा 3D": { font: "Rozha One", fill: { type: "grad", c1: "#fff6c2", c2: "#f2c230", c3: "#a76a00", angle: 90 }, stroke: { w: 4, c: "#4a2b00" }, stroke2: { w: 0 }, depth: { d: 9, c: "#5e3600", angle: 60 }, glow: { b: 0 }, shadow: { on: true, x: 0, y: 10, blur: 18, c: "#000000" }, fl: { start: "curl", end: "curl", under: "none", len: 1, thick: 1, color: "" } },
  "Royal सिरे": { font: "Tillana", bold: true, fill: { type: "solid", c1: "#ffffff" }, stroke: { w: 4, c: "#c9a227" }, stroke2: { w: 7, c: "#3b0a45" }, depth: { d: 0 }, glow: { b: 0 }, fl: { start: "curl", end: "spiral", under: "swoosh", len: 1, thick: 1, color: "" } },
  "Neon": { font: "Yatra One", fill: { type: "solid", c1: "#ffffff" }, stroke: { w: 3, c: "#ff2bd6" }, stroke2: { w: 0 }, glow: { b: 34, c: "#ff2bd6" }, depth: { d: 0 }, shadow: { on: false }, canvas: { bg: "solid", bg1: "#0b0420" }, fl: { start: "spiral", end: "spiral", under: "none", len: 1, thick: 0.9, color: "" } },
  "आग 🔥": { font: "Gajraj One", fill: { type: "grad", c1: "#fff200", c2: "#ff7a00", c3: "#e00000", angle: 90 }, stroke: { w: 3, c: "#3a0000" }, stroke2: { w: 0 }, glow: { b: 26, c: "#ff6a00" }, depth: { d: 0 }, fl: { start: "hook", end: "swirl", under: "none", len: 1.1, thick: 1, color: "" } },
  "Insta gradient": { font: "Baloo 2", bold: true, fill: { type: "grad", c1: "#feda75", c2: "#d62976", c3: "#4f5bd5", angle: 20 }, stroke: { w: 0 }, stroke2: { w: 0 }, depth: { d: 0 }, glow: { b: 0 }, shadow: { on: true, x: 0, y: 6, blur: 12, c: "#00000088" }, fl: { start: "wave", end: "wave", under: "tail", len: 1, thick: 1, color: "" } },
  "Shadow pop": { font: "Modak", fill: { type: "solid", c1: "#ffe600" }, stroke: { w: 6, c: "#111111" }, stroke2: { w: 0 }, depth: { d: 12, c: "#111111", angle: 45 }, glow: { b: 0 }, shadow: { on: false }, fl: { start: "curldown", end: "curldown", under: "none", len: 1, thick: 1.2, color: "" } },
  "Calligraphy curl": { font: "Amita", bold: true, fill: { type: "grad", c1: "#ff4f9a", c2: "#c2185b", c3: "", angle: 90 }, stroke: { w: 0 }, stroke2: { w: 0 }, depth: { d: 0 }, glow: { b: 0 }, fl: { start: "swirl", end: "curl", under: "tail", len: 1.1, thick: 1, color: "" } },
  "शायरी": { font: "Kalam", bold: true, fill: { type: "solid", c1: "#ffffff" }, stroke: { w: 0 }, stroke2: { w: 0 }, depth: { d: 0 }, glow: { b: 0 }, shadow: { on: true, x: 2, y: 4, blur: 10, c: "#000000" }, fl: { start: "drop", end: "drop", under: "none", len: 0.9, thick: 0.8, color: "" } },
  "Chrome": { font: "Teko", bold: true, fill: { type: "grad", c1: "#ffffff", c2: "#8c8c8c", c3: "#f5f5f5", angle: 90 }, stroke: { w: 3, c: "#222222" }, stroke2: { w: 0 }, depth: { d: 5, c: "#333333", angle: 70 }, glow: { b: 0 }, fl: { start: "hook", end: "hook", under: "swoosh", len: 1, thick: 1, color: "" } },
  "बर्फ़ / Ice": { font: "Khand", bold: true, fill: { type: "grad", c1: "#ffffff", c2: "#7fd3ff", c3: "", angle: 90 }, stroke: { w: 3, c: "#0b4f7a" }, stroke2: { w: 0 }, glow: { b: 22, c: "#7fe3ff" }, depth: { d: 0 }, fl: { start: "drop", end: "drop", under: "wave", len: 1, thick: 1, color: "" } },
  "Vintage": { font: "Kurale", fill: { type: "solid", c1: "#f4e1c1" }, stroke: { w: 3, c: "#6d4c41" }, stroke2: { w: 0 }, depth: { d: 4, c: "#3e2723", angle: 45 }, glow: { b: 0 }, canvas: { bg: "solid", bg1: "#2b1d16" }, fl: { start: "leaf", end: "leaf", under: "double", len: 1, thick: 1, color: "" } },
  "Rainbow": { font: "Bakbak One", fill: { type: "grad", c1: "#ff3b30", c2: "#34c759", c3: "#0a84ff", angle: 0 }, stroke: { w: 4, c: "#ffffff" }, stroke2: { w: 0 }, depth: { d: 0 }, glow: { b: 0 }, fl: { start: "curl", end: "swirl", under: "swoosh", len: 1, thick: 1, color: "" } },
  "Wedding": { font: "Tillana", fill: { type: "grad", c1: "#fff1c1", c2: "#d4a017", c3: "", angle: 90 }, stroke: { w: 0 }, stroke2: { w: 0 }, depth: { d: 0 }, glow: { b: 10, c: "#ffe08a" }, fl: { start: "leaf", end: "leaf", under: "loop", len: 1, thick: 0.9, color: "" } },
  "Outline": { font: "Rozha One", bold: false, fill: { type: "none" }, stroke: { w: 6, c: "#ffffff" }, stroke2: { w: 0 }, depth: { d: 0 }, glow: { b: 0 }, shadow: { on: false }, fl: { start: "spiral", end: "curl", under: "none", len: 1, thick: 1, color: "" } },
};

// ---------- copy-paste stylish text ----------
const ALPHA = { bold: [0x1d400, 0x1d41a, 0x1d7ce], italic: [0x1d434, 0x1d44e, null], bolditalic: [0x1d468, 0x1d482, null], script: [0x1d49c, 0x1d4b6, null],
  boldscript: [0x1d4d0, 0x1d4ea, null], fraktur: [0x1d504, 0x1d51e, null], boldfraktur: [0x1d56c, 0x1d586, null], double: [0x1d538, 0x1d552, 0x1d7d8],
  sans: [0x1d5a0, 0x1d5ba, 0x1d7e2], sansbold: [0x1d5d4, 0x1d5ee, 0x1d7ec], sansitalic: [0x1d608, 0x1d622, null], sansbolditalic: [0x1d63c, 0x1d656, null], mono: [0x1d670, 0x1d68a, 0x1d7f6] };
const HOLES = { italic: { h: "ℎ" }, script: { B: "ℬ", E: "ℰ", F: "ℱ", H: "ℋ", I: "ℐ", L: "ℒ", M: "ℳ", R: "ℛ", e: "ℯ", g: "ℊ", o: "ℴ" }, fraktur: { C: "ℭ", H: "ℌ", I: "ℑ", R: "ℜ", Z: "ℨ" }, double: { C: "ℂ", H: "ℍ", N: "ℕ", P: "ℙ", Q: "ℚ", R: "ℝ", Z: "ℤ" } };
function mapAlpha(t, k) { const [U, L, D] = ALPHA[k]; const h = HOLES[k] || {};
  return [...t].map((c) => { if (h[c]) return h[c]; const o = c.charCodeAt(0);
    if (o >= 65 && o <= 90) return String.fromCodePoint(U + o - 65); if (o >= 97 && o <= 122) return String.fromCodePoint(L + o - 97); if (D && o >= 48 && o <= 57) return String.fromCodePoint(D + o - 48); return c; }).join(""); }
const range = (t, A, a, d) => [...t].map((c) => { const o = c.charCodeAt(0); if (A && o >= 65 && o <= 90) return String.fromCodePoint(A + o - 65); if (a && o >= 97 && o <= 122) return String.fromCodePoint(a + o - 97); if (d && o >= 49 && o <= 57) return String.fromCodePoint(d + o - 49); return c; }).join("");
const SMALLCAPS = "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ";
const FLIP = { a: "ɐ", b: "q", c: "ɔ", d: "p", e: "ǝ", f: "ɟ", g: "ƃ", h: "ɥ", i: "ᴉ", j: "ɾ", k: "ʞ", l: "l", m: "ɯ", n: "u", o: "o", p: "d", q: "b", r: "ɹ", s: "s", t: "ʇ", u: "n", v: "ʌ", w: "ʍ", x: "x", y: "ʎ", z: "z", ".": "˙", ",": "'", "?": "¿", "!": "¡", "'": ",", "(": ")", ")": "(" };
const comb = (t, m) => [...t].map((c) => (c === " " ? c : c + m)).join("");
const EN_STYLES = [
  ["Bold", (t) => mapAlpha(t, "bold")], ["Italic", (t) => mapAlpha(t, "italic")], ["Bold Italic", (t) => mapAlpha(t, "bolditalic")], ["Script", (t) => mapAlpha(t, "script")],
  ["Bold Script", (t) => mapAlpha(t, "boldscript")], ["Gothic", (t) => mapAlpha(t, "fraktur")], ["Bold Gothic", (t) => mapAlpha(t, "boldfraktur")], ["Double", (t) => mapAlpha(t, "double")],
  ["Sans Bold", (t) => mapAlpha(t, "sansbold")], ["Sans Italic", (t) => mapAlpha(t, "sansbolditalic")], ["Mono", (t) => mapAlpha(t, "mono")],
  ["Circled", (t) => range(t, 0x24b6, 0x24d0, 0x2460)], ["Bubble dark", (t) => range(t.toUpperCase(), 0x1f150, null, null)], ["Squared", (t) => range(t.toUpperCase(), 0x1f130, null, null)],
  ["Squared dark", (t) => range(t.toUpperCase(), 0x1f170, null, null)], ["Wide", (t) => [...t].map((c) => { const o = c.charCodeAt(0); return o > 32 && o < 127 ? String.fromCodePoint(o + 0xfee0) : c === " " ? "　" : c; }).join("")],
  ["Small caps", (t) => [...t].map((c) => { const o = c.toLowerCase().charCodeAt(0); return o >= 97 && o <= 122 ? SMALLCAPS[o - 97] : c; }).join("")],
  ["Upside down", (t) => [...t.toLowerCase()].reverse().map((c) => FLIP[c] || c).join("")], ["Strike", (t) => comb(t, "̶")], ["Underline", (t) => comb(t, "̲")],
  ["Slash", (t) => comb(t, "̸")], ["Hearts", (t) => [...t].map((c) => (c === " " ? c : c + "♥")).join("")], ["Stars", (t) => [...t].join("✦")],
];
const FRAMES = ["꧁༺ {} ༻꧂", "★彡 {} 彡★", "♡ {} ♡", "『 {} 』", "【 {} 】", "•´¯`•. {} .•´¯`•", "▄︻デ {} ══━一", "✿ {} ✿", "🌸 {} 🌸", "◦•●◉✿ {} ✿◉●•◦",
  "꧁☆ {} ☆꧂", "°•○ {} ○•°", "▀▄▀▄ {} ▄▀▄▀", "✧･ﾟ: {} :･ﾟ✧", "⫷ {} ⫸", "⊱✿⊰ {} ⊱✿⊰", "🔥 {} 🔥", "👑 {} 👑", "🦋 {} 🦋", "★·.·´¯`·.·★ {} ★·.·´¯`·.·★",
  "╰☆☆ {} ☆☆╮", "◤ {} ◥", "⚡ {} ⚡", "💫 {} 💫", "🕉 {} 🕉", "🙏 {} 🙏", "─═≡ {} ≡═─", "▁▂▃ {} ▃▂▁", "࿐ {} ࿐", "𓆩 {} 𓆪"];

// ---------- fonts ----------
let facesDone = new Set();
export function installFaces(fonts, own = []) {
  let css = "";
  for (const f of fonts) for (const [k, url] of Object.entries(f.urls || {})) {
    const key = f.family + ":" + k; if (facesDone.has(key)) continue; facesDone.add(key);
    css += `@font-face{font-family:"${f.family}";src:url("${url}");font-weight:${k === "bold" ? 700 : 400};font-display:swap}\n`;
    if (k === "regular" && !f.urls.bold) css += `@font-face{font-family:"${f.family}";src:url("${url}");font-weight:700;font-display:swap}\n`; }
  for (const o of own) { const key = "own:" + o.family; if (facesDone.has(key)) continue; facesDone.add(key); css += `@font-face{font-family:"${o.family.replace(/"/g, "")}";src:url("${o.url}")}\n`; }
  if (css) { const st = document.createElement("style"); st.dataset.vfonts = "1"; st.textContent = css; document.head.appendChild(st); }
}
let catCache = null;
// family → "hi" | "en" (for grouping font lists elsewhere); empty until the catalog has loaded
export function catalogSync() { const m = {}; for (const f of catCache?.fonts || []) m[f.family] = f.script; return m; }
export async function loadCatalog(api) { if (!catCache) catCache = await api("GET", "/fonts/catalog"); installFaces(catCache.fonts, catCache.own); return catCache; }

const favs = () => { try { return JSON.parse(localStorage.getItem("vfs_favs") || "[]"); } catch { return []; } };
const setFavs = (a) => { try { localStorage.setItem("vfs_favs", JSON.stringify(a)); } catch { /* private mode */ } };

// ---------- drawing ----------
const graphemes = (s) => (window.Intl?.Segmenter ? [...new Intl.Segmenter("hi", { granularity: "grapheme" }).segment(s)].map((x) => x.segment) : [...s]);
const fontStr = (d) => `${d.bold ? 700 : 400} ${FS}px "${d.font}", "Noto Sans Devanagari", sans-serif`;

// where is the शिरोरेखा (head line) of a line of text? → {y, t, x0, x1} relative to the baseline / line start, or null (Latin)
const headCache = new Map();
function headline(text, d) {
  const key = d.font + "|" + d.bold + "|" + d.spacing + "|" + text; if (headCache.has(key)) return headCache.get(key);
  const c = document.createElement("canvas"); const g = c.getContext("2d"); g.font = fontStr(d); if ("letterSpacing" in g) g.letterSpacing = d.spacing + "px";
  const w = Math.ceil(g.measureText(text).width) + 20, h = FS * 2; c.width = Math.max(4, w); c.height = h; g.font = fontStr(d); if ("letterSpacing" in g) g.letterSpacing = d.spacing + "px";
  g.fillStyle = "#000"; g.textBaseline = "alphabetic"; g.fillText(text, 10, FS * 1.3);
  const px = g.getImageData(0, 0, c.width, h).data; let best = -1, bestN = 0; const rows = [];
  for (let y = 0; y < h; y++) { let n = 0; for (let x = 0; x < c.width; x++) if (px[(y * c.width + x) * 4 + 3] > 100) n++; rows.push(n); if (y < FS * 1.3 && n > bestN) { bestN = n; best = y; } }
  let ink0 = c.width, ink1 = 0; for (let x = 0; x < c.width; x++) for (let y = 0; y < h; y += 2) if (px[(y * c.width + x) * 4 + 3] > 100) { ink0 = Math.min(ink0, x); ink1 = Math.max(ink1, x); break; }
  let r = null;
  if (/[ऀ-ॿ]/.test(text) && bestN > (ink1 - ink0) * 0.45) {
    let a = best, b = best; while (a > 0 && rows[a - 1] > bestN * 0.6) a--; while (b < h - 1 && rows[b + 1] > bestN * 0.6) b++;
    let x0 = c.width, x1 = 0; for (let y = a; y <= b; y++) for (let x = 0; x < c.width; x++) if (px[(y * c.width + x) * 4 + 3] > 100) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); }
    r = { y: (a + b) / 2 - FS * 1.3, t: Math.max(4, b - a + 1), x0: x0 - 10, x1: x1 - 10, deva: true };
  } else if (ink1 > ink0) r = { y: -FS * 0.02, t: FS * 0.07, x0: ink0 - 10, x1: ink1 - 10, deva: false };
  headCache.set(key, r); return r;
}

// a flourish = list of points in local units (x outward along the text, y down), drawn as a tapering stroke
function flourishPts(kind, s, L) {
  const pts = []; const P = (x, y) => pts.push([x, y]);
  const line = (x0, x1, n = 8) => { for (let i = 0; i <= n; i++) P(x0 + (x1 - x0) * i / n, 0); };
  const spiral = (cx, cy, r, turns, up) => { const n = Math.round(40 * turns); for (let i = 0; i <= n; i++) { const t = i / n, th = Math.PI / 2 * (up ? 1 : -1) - (up ? 1 : -1) * t * turns * 2 * Math.PI, rr = r * (1 - 0.72 * t); P(cx + rr * Math.cos(th), cy + rr * Math.sin(th) * (up ? 1 : 1)); } };
  if (kind === "curl") { line(0, L * 0.55); spiral(L * 0.55, -s * 0.17, s * 0.17, 1.3, true); }
  else if (kind === "curldown") { line(0, L * 0.55); const r = s * 0.17; const n = 52; for (let i = 0; i <= n; i++) { const t = i / n, th = -Math.PI / 2 + t * 1.3 * 2 * Math.PI, rr = r * (1 - 0.72 * t); P(L * 0.55 + rr * Math.cos(th), r + rr * Math.sin(th)); } }
  else if (kind === "swirl") { for (let i = 0; i <= 30; i++) { const t = i / 30; P(L * 0.75 * t, Math.sin(t * Math.PI * 1.5) * s * 0.16); } spiral(L * 0.75, -s * 0.16 + s * 0.16 - s * 0.12, s * 0.12, 1.1, true); }
  else if (kind === "spiral") { line(0, L * 0.4); spiral(L * 0.4, -s * 0.26, s * 0.26, 2.3, true); }
  else if (kind === "wave") { for (let i = 0; i <= 50; i++) { const t = i / 50; P(L * 1.2 * t, Math.sin(t * Math.PI * 3) * s * 0.09 * (1 - t * 0.6)); } }
  else if (kind === "hook") { line(0, L * 0.6); for (let i = 0; i <= 30; i++) { const th = -Math.PI / 2 + i / 30 * Math.PI * 1.15; P(L * 0.6 + Math.cos(th) * s * 0.2, s * 0.2 + Math.sin(th) * s * 0.2); } }
  else if (kind === "drop" || kind === "leaf") { for (let i = 0; i <= 20; i++) { const t = i / 20; P(L * 0.8 * t, -Math.sin(t * Math.PI) * s * 0.05); } }
  return pts;
}
function underPts(kind, x0, x1, y, s) {
  const out = []; const W = x1 - x0;
  if (kind === "swoosh" || kind === "double") { const a = []; for (let i = 0; i <= 50; i++) { const t = i / 50; a.push([x0 + W * t, y + Math.sin(t * Math.PI) * s * 0.14 - t * t * s * 0.12]); } out.push({ pts: a, both: true });
    if (kind === "double") { const b = a.map(([x, yy]) => [x + W * 0.04, yy + s * 0.08]); out.push({ pts: b, both: true, thin: 0.5 }); } }
  else if (kind === "wave") { const a = []; for (let i = 0; i <= 80; i++) { const t = i / 80; a.push([x0 + W * t, y + Math.sin(t * Math.PI * 4) * s * 0.06]); } out.push({ pts: a, both: true }); }
  else if (kind === "loop") { const a = []; const cx = x0 + W / 2, r = s * 0.13; for (let i = 0; i <= 30; i++) { const t = i / 30; a.push([x0 + (cx - x0) * t, y]); }
    for (let i = 0; i <= 40; i++) { const th = -Math.PI / 2 + i / 40 * Math.PI * 2; a.push([cx + Math.cos(th) * r, y + r + Math.sin(th) * r]); }
    for (let i = 0; i <= 30; i++) { const t = i / 30; a.push([cx + (x1 - cx) * t, y]); } out.push({ pts: a, both: true }); }
  else if (kind === "tail") { const a = []; for (let i = 0; i <= 50; i++) { const t = i / 50; a.push([x0 + W * 0.15 + W * 0.95 * t, y + Math.sin(t * Math.PI) * s * 0.1 - t * t * t * s * 0.35]); } out.push({ pts: a, both: false }); }
  return out;
}
// tapered polyline: width w0 → w1 (both = thin at both ends)
function taper(g, pts, w0, w1, extra, both) {
  g.lineCap = "round";
  for (let i = 1; i < pts.length; i++) { const t = i / (pts.length - 1); const w = both ? w1 + (w0 - w1) * Math.sin(t * Math.PI) : w0 + (w1 - w0) * Math.pow(t, 0.8);
    g.lineWidth = w + extra; g.beginPath(); g.moveTo(pts[i - 1][0], pts[i - 1][1]); g.lineTo(pts[i][0], pts[i][1]); g.stroke(); }
}

function linesOf(text) { return (text || "").split("\n").map((l) => l.replace(/\s+$/, "")); }

// draw the whole text block (with flourishes) in one paint "mode"
function paintBlock(g, d, L, mode) {
  g.font = fontStr(d); if ("letterSpacing" in g) g.letterSpacing = d.spacing + "px"; g.textBaseline = "alphabetic"; g.lineJoin = "round"; g.miterLimit = 2;
  const extra = mode.stroke || 0;
  for (const ln of L.lines) {
    if (!ln.text) continue;
    if (d.curve) {
      const R = ln.w / (Math.abs(d.curve) / 100 * Math.PI * 1.2); const sign = d.curve > 0 ? 1 : -1; const gs = ln.gr; let a = -ln.w / 2 / R;
      for (const [ch, cw] of gs) { const mid = a + cw / 2 / R; g.save(); g.translate(ln.cx + Math.sin(mid) * R, ln.y + sign * (R - Math.cos(mid) * R)); g.rotate(mid * sign);
        if (mode.stroke) g.strokeText(ch, -cw / 2, 0); else g.fillText(ch, -cw / 2, 0); g.restore(); a += cw / R; }
    } else { if (mode.stroke) g.strokeText(ln.text, ln.x, ln.y); else g.fillText(ln.text, ln.x, ln.y); }
    // flourishes
    const hd = ln.head; if (!hd || d.curve) continue; const s = FS, Lh = s * 0.9 * d.fl.len, w0 = (hd.deva ? hd.t : s * 0.07) * d.fl.thick, w1 = Math.max(1.5, w0 * 0.18);
    g.save(); if (!mode.stroke && d.fl.color) { g.strokeStyle = d.fl.color; g.fillStyle = d.fl.color; } else if (!mode.stroke) g.strokeStyle = g.fillStyle;
    const ends = [[d.fl.start, -1, ln.x + hd.x0], [d.fl.end, 1, ln.x + hd.x1]];
    for (const [kind, dir, ax] of ends) {
      if (!kind || kind === "none") continue; const ay = ln.y + hd.y; const pts = flourishPts(kind, s, Lh).map(([x, y]) => [ax + dir * x, ay + y]);
      taper(g, [[ax - dir * 2, ay], ...pts], w0, w1, extra, false);
      const end = pts[pts.length - 1];
      if (kind === "drop") { g.beginPath(); g.arc(end[0], end[1], w0 * 1.25 + extra / 2, 0, 7); mode.stroke ? g.stroke() : g.fill(); }
      if (kind === "leaf") { g.save(); g.translate(end[0], end[1]); g.rotate(dir < 0 ? Math.PI : 0); g.beginPath(); const lw = s * 0.32, lh = s * 0.12; g.moveTo(0, 0); g.quadraticCurveTo(lw / 2, -lh, lw, 0); g.quadraticCurveTo(lw / 2, lh, 0, 0); g.lineWidth = extra || 1; mode.stroke ? g.stroke() : g.fill(); g.restore(); }
    }
    if (d.fl.under && d.fl.under !== "none") { const uy = ln.y + s * 0.2; for (const u of underPts(d.fl.under, ln.x + hd.x0 - s * 0.15, ln.x + hd.x1 + s * 0.15, uy, s)) taper(g, u.pts, w0 * 1.1 * (u.thin || 1), w1, extra, u.both); }
    g.restore();
  }
}

function layout(d, text) {
  const c = document.createElement("canvas").getContext("2d"); c.font = fontStr(d); if ("letterSpacing" in c) c.letterSpacing = d.spacing + "px";
  const raw = linesOf(text); const lines = raw.map((t) => ({ text: t, w: c.measureText(t).width, gr: graphemes(t).map((ch) => [ch, c.measureText(ch).width + d.spacing]), head: t ? headline(t, d) : null }));
  const maxW = Math.max(10, ...lines.map((l) => l.w)); const lh = FS * d.lineh; const M = FS * 1.6 + (d.depth.d || 0) * 2 + (d.glow.b || 0) * 2;
  const W = Math.ceil(maxW + 2 * M), H = Math.ceil(lines.length * lh + 2 * M + FS * 0.4);
  lines.forEach((l, i) => { l.y = M + FS * 0.95 + i * lh; l.cx = W / 2; l.x = d.align === "left" ? M : d.align === "right" ? M + maxW - l.w : M + (maxW - l.w) / 2; });
  return { lines, W, H, M, maxW };
}

function gradFor(g, d, L) { const f = d.fill; if (f.type !== "grad") return f.c1;
  const a = (f.angle || 0) * Math.PI / 180, cx = L.W / 2, cy = L.H / 2, rx = L.maxW / 2, ry = (L.lines.length * FS * d.lineh) / 2;
  const dx = Math.cos(a) * rx, dy = Math.sin(a) * ry; const gr = g.createLinearGradient(cx - dx, cy - dy, cx + dx, cy + dy);
  const cs = [f.c1, f.c2, f.c3].filter(Boolean); cs.forEach((c, i) => gr.addColorStop(cs.length === 1 ? 0 : i / (cs.length - 1), c)); return gr; }

// Kalakar fonts: the first letter of every line gets the head-line curl (VS5), unless the creator chose its form
function autoInit(d, text) {
  if (d.autoInit === false || !isKalakar(d.font)) return text;
  return text.split("\n").map((ln) => { const ss = segs(ln); const k = ss.findIndex((x) => /[\u0900-\u097F]/.test(x.s)); if (k < 0 || formsOf(ss[k].s).hstart) return ln;
    return ln.slice(0, ss[k].i) + withForm(ss[k].s, "h1") + ln.slice(ss[k].i + ss[k].s.length); }).join("\n");
}

// the text alone, transparent, cropped → canvas
export function renderLayer(d, text) {
  text = isKalakar(d.font) ? autoInit(d, text) : stripMarks(text);
  const L = layout(d, text); const c = document.createElement("canvas"); c.width = L.W; c.height = L.H; const g = c.getContext("2d");
  const o1 = d.stroke.w || 0, o2 = d.stroke2.w || 0, outer = 2 * (o1 + o2);
  const paintSolid = (style, stroke) => { g.fillStyle = style; g.strokeStyle = style; paintBlock(g, d, L, { stroke }); };
  // shadow under everything
  if (d.shadow.on) { g.save(); g.shadowColor = d.shadow.c; g.shadowBlur = d.shadow.blur; g.shadowOffsetX = d.shadow.x + (d.depth.d ? Math.cos(d.depth.angle * Math.PI / 180) * d.depth.d : 0); g.shadowOffsetY = d.shadow.y + (d.depth.d ? Math.sin(d.depth.angle * Math.PI / 180) * d.depth.d : 0);
    paintSolid(d.shadow.c, outer || 0.01); g.restore(); }
  if (d.depth.d > 0) { const a = d.depth.angle * Math.PI / 180; for (let k = d.depth.d; k >= 1; k--) { g.save(); g.translate(Math.cos(a) * k, Math.sin(a) * k); paintSolid(d.depth.c, outer || 0.01); if (!outer) paintSolid(d.depth.c, 0); g.restore(); } }
  if (d.glow.b > 0) { g.save(); g.shadowColor = d.glow.c; g.shadowBlur = d.glow.b; for (let i = 0; i < 3; i++) paintSolid(d.glow.c, outer || 2); g.restore(); }
  if (o2) paintSolid(d.stroke2.c, outer);
  if (o1) paintSolid(d.stroke.c, 2 * o1);
  if (d.fill.type !== "none") { const gr = gradFor(g, d, L); g.fillStyle = gr; g.strokeStyle = gr; paintBlock(g, d, L, { stroke: 0 }); }
  return crop(c);
}
function crop(c) {
  const g = c.getContext("2d"); const { width: W, height: H } = c; const px = g.getImageData(0, 0, W, H).data; let x0 = W, y0 = H, x1 = -1, y1 = -1;
  for (let y = 0; y < H; y += 2) for (let x = 0; x < W; x += 2) if (px[(y * W + x) * 4 + 3] > 6) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
  if (x1 < 0) { const e = document.createElement("canvas"); e.width = e.height = 4; return e; }
  const pad = 12; x0 = Math.max(0, x0 - pad); y0 = Math.max(0, y0 - pad); x1 = Math.min(W, x1 + pad); y1 = Math.min(H, y1 + pad);
  const o = document.createElement("canvas"); o.width = x1 - x0; o.height = y1 - y0; o.getContext("2d").drawImage(c, x0, y0, o.width, o.height, 0, 0, o.width, o.height); return o;
}
export function composeFinal(d, layer, bgImg) {
  const [W, H] = SIZES[d.canvas.preset] || [0, 0];
  if (!W) return layer;
  const c = document.createElement("canvas"); c.width = W; c.height = H; const g = c.getContext("2d"); const cv = d.canvas;
  if (cv.bg === "solid") { g.fillStyle = cv.bg1; g.fillRect(0, 0, W, H); }
  else if (cv.bg === "grad") { const gr = g.createLinearGradient(0, 0, W, H); gr.addColorStop(0, cv.bg1); gr.addColorStop(1, cv.bg2); g.fillStyle = gr; g.fillRect(0, 0, W, H); }
  else if (cv.bg === "image" && bgImg) { const k = Math.max(W / bgImg.width, H / bgImg.height); g.drawImage(bgImg, (W - bgImg.width * k) / 2, (H - bgImg.height * k) / 2, bgImg.width * k, bgImg.height * k); }
  const k = Math.min((W * d.size) / layer.width, (H * 0.92) / layer.height); const w = layer.width * k, h = layer.height * k;
  g.drawImage(layer, (W - w) / 2, Math.max(0, Math.min(H - h, H * d.posy - h / 2)), w, h); return c;
}

// ---------- UI ----------
const css = `
.fst{--fst-line:var(--line,#2a3345)}
.fst-top{display:flex;flex-direction:column;gap:.45rem;margin-bottom:.8rem}
.fst-in{width:100%;font-size:1.15rem;min-height:64px;resize:vertical}
.fst-row{display:flex;flex-wrap:wrap;gap:.45rem;align-items:center}
.fst-tabs{display:flex;gap:.3rem;flex-wrap:wrap;margin:.2rem 0 .8rem}
.fst-tabs button{border:1px solid var(--fst-line);background:transparent;color:inherit;border-radius:99px;padding:.35rem .85rem;cursor:pointer}
.fst-tabs button.on{background:var(--accent,#7c5cff);border-color:transparent;color:#fff}
.fst-chips{display:flex;gap:.3rem;flex-wrap:wrap}
.fst-chips button{font-size:.78rem;border:1px solid var(--fst-line);background:transparent;color:inherit;border-radius:99px;padding:.2rem .6rem;cursor:pointer}
.fst-chips button.on{border-color:var(--accent,#7c5cff);background:color-mix(in srgb,var(--accent,#7c5cff) 20%,transparent)}
.fst-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,230px),1fr));gap:.6rem}
.fst-card{position:relative;border:1px solid var(--fst-line);border-radius:12px;padding:.7rem .7rem .45rem;cursor:pointer;min-height:118px;display:flex;flex-direction:column;justify-content:space-between;background:color-mix(in srgb,var(--card,#141a26) 70%,transparent);min-width:0}
.fst-card:hover{border-color:var(--accent,#7c5cff)}
.fst-card .t{font-size:2rem;line-height:1.35;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-height:2.7rem}
.fst-card .n{display:flex;justify-content:space-between;align-items:center;font-size:.72rem;opacity:.75;gap:.3rem}
.fst-card .fav{background:none;border:0;color:inherit;cursor:pointer;font-size:1rem;padding:0}
.fst-d{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(280px,1fr);gap:1rem;align-items:start}
@media(max-width:860px){.fst-d{grid-template-columns:1fr}}
.fst-prev{position:sticky;top:.5rem;border-radius:14px;padding:.8rem;display:grid;place-items:center;min-height:260px;background:repeating-conic-gradient(#1a2130 0 25%,#232c3d 0 50%) 50%/18px 18px}
.fst-prev canvas{max-width:100%;max-height:62vh;height:auto;border-radius:6px}
.fst-ctl details{border:1px solid var(--fst-line);border-radius:10px;padding:.45rem .7rem;margin-bottom:.45rem}
.fst-ctl summary{cursor:pointer;font-weight:600;font-size:.9rem}
.fst-f{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,150px),1fr));gap:.45rem .8rem;margin-top:.5rem}
.fst-f label{display:flex;flex-direction:column;gap:.15rem;font-size:.76rem}
.fst-f label.c{flex-direction:row;align-items:center;justify-content:space-between}
.fst-f input[type=color]{width:44px;height:28px;padding:0;border:0;background:none}
.fst-pre{display:flex;flex-wrap:wrap;gap:.35rem;margin-bottom:.6rem}
.fst-galhd{margin:.1rem 0 .45rem}
.fst-gal{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:.5rem;margin-bottom:1rem}
@media(max-width:700px){.fst-gal{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;padding-bottom:.4rem}.fst-gc{flex:0 0 46%;scroll-snap-align:start}}
.fst-gc{display:flex;flex-direction:column;gap:.25rem;align-items:stretch;padding:.3rem;border-radius:12px;border:2px solid var(--fst-line);background:repeating-conic-gradient(#1a2130 0 25%,#222b3c 0 50%) 50%/14px 14px;color:inherit;cursor:pointer;font-size:.75rem}
.fst-gc canvas{width:100%;height:auto;aspect-ratio:300/140}
.fst-gc.on{border-color:var(--accent,#7c5cff)}
.fst-flb{display:flex;flex-wrap:wrap;gap:.3rem}
.fst-flb button{border:1px solid var(--fst-line);background:transparent;color:inherit;border-radius:9px;padding:.3rem .55rem;cursor:pointer;font-size:.8rem}
.fst-flb button.on{background:var(--accent,#7c5cff);border-color:transparent;color:#fff}
.fst-letters{display:flex;flex-wrap:wrap;gap:.3rem;align-items:center;font-size:1.6rem;font-feature-settings:"calt" 0}
.fst-letters button{min-width:2.4rem;padding:.15rem .45rem;border-radius:10px;border:1px solid var(--fst-line);background:transparent;color:inherit;cursor:pointer;font:inherit;line-height:1.5}
.fst-letters button.on{border-color:var(--accent,#7c5cff);background:color-mix(in srgb,var(--accent,#7c5cff) 25%,transparent)}
.fst-letters button.has{box-shadow:inset 0 -3px 0 #f5b700}
.fst-letters .sp{width:.8rem}
.fst-vars{display:flex;flex-direction:column;gap:.55rem;margin-top:.6rem}
.fst-vrow{display:flex;gap:.35rem;overflow-x:auto;padding-bottom:.25rem}
.fst-vc{flex:0 0 auto;display:flex;flex-direction:column;align-items:center;gap:.1rem;padding:.25rem;border-radius:10px;border:1px solid var(--fst-line);background:transparent;color:inherit;cursor:pointer;font-size:.7rem}
.fst-vc canvas{width:96px;height:77px}
.fst-vc .none{width:96px;height:77px;display:grid;place-items:center;font-size:1.4rem;opacity:.6}
.fst-vc i{font-style:normal}
.fst-vc.on{border-color:var(--accent,#7c5cff);background:color-mix(in srgb,var(--accent,#7c5cff) 22%,transparent)}
.fst-kalhint{border:1px dashed var(--accent,#7c5cff);border-radius:10px;padding:.55rem .7rem;margin-bottom:.45rem;font-size:.85rem}
.fst-flbox{border-color:color-mix(in srgb,var(--accent,#7c5cff) 60%,transparent)!important}
.fst-ai{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;padding:.55rem;border:1px dashed var(--fst-line);border-radius:10px}
.fst-ai-res{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,220px),1fr));gap:.4rem;width:100%}
.fst-ai-res button{white-space:pre-line;text-align:left;border:1px solid var(--fst-line);background:transparent;color:inherit;border-radius:10px;padding:.45rem .6rem;cursor:pointer;font-size:.92rem;line-height:1.45}
@media(max-width:700px){.fst-intro{display:none}.fst-prev{min-height:180px;position:static}}
.fst-fancy{display:grid;gap:.4rem}
.fst-fancy div{display:flex;gap:.5rem;align-items:center;border:1px solid var(--fst-line);border-radius:10px;padding:.45rem .6rem;min-width:0}
.fst-fancy span{flex:1;min-width:0;overflow-wrap:anywhere;font-size:1.05rem}
.fst-fancy i{font-style:normal;font-size:.7rem;opacity:.6;width:86px;flex:none}
.fst-sug{display:flex;gap:.3rem;flex-wrap:wrap;min-height:1.6rem}
.fst-sug button{border:1px solid var(--fst-line);background:transparent;color:inherit;border-radius:8px;padding:.1rem .5rem;cursor:pointer;font-size:.95rem}
`;

export async function mount(root, ctx, opts = {}) {
  const { api, esc, toast } = ctx;
  F = { root, ctx, opts, tab: opts.tab || "design", ai: null, preset: "", text: opts.text || "", script: "all", cat: "", q: "", d: DEF(), translit: true, sug: null, cat0: null, bgImg: null, timer: 0 };
  try { const saved = JSON.parse(localStorage.getItem("vfs_last") || "null"); if (saved) { F.d = { ...F.d, ...saved, canvas: { ...F.d.canvas, ...(saved.canvas || {}), img: null } }; } } catch { /* ignore */ }
  root.innerHTML = `<style>${css}</style><div class="fst"><p class="muted small">लोड हो रहा है…</p></div>`;
  // Ctrl + .  /  Ctrl + ,  → next / previous form of the selected letter (as in calligraphy apps)
  F.keyH = (e) => { if (!F || F.tab !== "design" || F.letterSel == null || !(e.ctrlKey || e.metaKey)) return; if (e.key === "." || e.key === ",") { e.preventDefault(); cycleForm(e.key === "." ? 1 : -1); } };
  window.addEventListener("keydown", F.keyH);
  try { F.cat0 = await loadCatalog(api); } catch (e) { root.innerHTML = `<p>${esc(e.message)}</p>`; return; }
  draw();
}
export function unmount() { if (F?.keyH) window.removeEventListener("keydown", F.keyH); F = null; }

function fonts() { const c = F.cat0; return [...c.fonts, ...c.own.map((o) => ({ ...o, urls: {} }))]; }
function filtered() {
  const fv = favs(); const q = F.q.trim().toLowerCase();
  return fonts().filter((f) => (F.script === "all" || (F.script === "fav" ? fv.includes(f.family) : f.script === F.script)) && (!F.cat || f.cat === F.cat) && (!q || f.family.toLowerCase().includes(q)));
}
const hasDeva = (t) => /[ऀ-ॿ]/.test(t);
function sampleFor(f) { const t = F.text.trim(); if (t) { if (f.script === "en" && hasDeva(t) && !/[A-Za-z]/.test(t)) return SAMPLE.en; return t.split("\n")[0]; } return f.script === "en" ? SAMPLE.en : SAMPLE.hi; }

function draw() {
  const { esc } = F.ctx; const r = F.root;
  r.innerHTML = `<style>${css}</style><div class="fst">
    ${F.opts.inEditor ? "" : `<p class="small muted fst-intro" style="margin:0 0 .6rem">अपना नाम, शायरी या title लिखें — ${F.cat0.fonts.length} free Hindi + English fonts में तुरंत देखें, फिर सजाकर PNG / sticker बनाएँ। ये सारे fonts video editor के text और captions में भी मिलते हैं।</p>`}
    <div class="fst-top"><textarea class="fst-in" id="fst-text" rows="2" placeholder="यहाँ लिखें… (Hinglish में लिखें तो अपने-आप हिंदी — जैसे “namaste dosto”)">${esc(F.text)}</textarea>
      <div class="fst-row"><label class="small"><input type="checkbox" id="fst-tl" ${F.translit ? "checked" : ""}> ✍ English अक्षरों से हिंदी (space दबाते ही)</label><button class="btn small quiet" id="fst-tlall">पूरा हिंदी में बदलो</button><button class="btn small" id="fst-aiopen">🤖 AI से text लिखवाएँ</button><div class="fst-sug" id="fst-sug"></div></div>
      ${F.ai ? `<div class="fst-ai"><select id="fst-aik">${[["shayari", "शायरी"], ["quote", "Motivational quote"], ["title", "Title / Heading"], ["name", "नाम + tagline"], ["caption", "Caption"], ["wish", "Wish / बधाई"], ["bhakti", "भक्ति"], ["attitude", "Attitude / Status"]].map(([k, l]) => `<option value="${k}" ${F.ai.kind === k ? "selected" : ""}>${l}</option>`).join("")}</select>
        <select id="fst-ail">${[["hi", "हिंदी"], ["en", "English"], ["hinglish", "Hinglish"]].map(([k, l]) => `<option value="${k}" ${F.ai.lang === k ? "selected" : ""}>${l}</option>`).join("")}</select>
        <input id="fst-ait" placeholder="किस बारे में — जैसे “दोस्ती”, “माँ”, “Diwali”, “Prashant”" value="${esc(F.ai.topic || "")}" style="flex:1;min-width:160px"><button class="btn small primary" id="fst-aigo" ${F.ai.busy ? "disabled" : ""}>${F.ai.busy ? "लिख रहा है…" : "लिखो"}</button>
        ${F.ai.items?.length ? `<div class="fst-ai-res">${F.ai.items.map((t, i) => `<button data-aipick="${i}">${esc(t)}</button>`).join("")}</div>` : ""}</div>` : ""}</div>
    <div class="fst-tabs">${[["fonts", "🅰 सारे fonts"], ["design", "🎨 Design करें"], ["fancy", "✨ Stylish text (copy)"]].map(([k, l]) => `<button data-ftab="${k}" class="${F.tab === k ? "on" : ""}">${l}</button>`).join("")}</div>
    <div id="fst-body">${F.tab === "fonts" ? gridHtml() : F.tab === "design" ? designHtml() : fancyHtml()}</div></div>`;
  bind();
}

function gridHtml() {
  const { esc } = F.ctx; const fv = favs(); const list = filtered(); const cats = F.cat0.cats || {};
  const counts = { all: fonts().length, hi: fonts().filter((f) => f.script === "hi").length, en: fonts().filter((f) => f.script === "en").length, own: F.cat0.own.length, fav: fv.length };
  return `<div class="fst-row" style="margin-bottom:.5rem"><div class="fst-chips">${[["all", "सब"], ["hi", "हिंदी"], ["en", "English"], ["own", "मेरे upload"], ["fav", "⭐ पसंदीदा"]].map(([k, l]) => `<button data-fscript="${k}" class="${F.script === k ? "on" : ""}">${l} ${counts[k]}</button>`).join("")}</div>
      <input id="fst-q" placeholder="font का नाम खोजें" value="${esc(F.q)}" style="flex:1;min-width:140px"></div>
    <div class="fst-chips" style="margin-bottom:.7rem"><button data-fcat="" class="${F.cat ? "" : "on"}">सारी styles</button>${CATS_ORDER.filter((k) => fonts().some((f) => f.cat === k)).map((k) => `<button data-fcat="${k}" class="${F.cat === k ? "on" : ""}">${esc(cats[k] || k)}</button>`).join("")}</div>
    ${list.length ? `<div class="fst-grid">${list.map((f) => `<div class="fst-card" data-ffont="${esc(f.family)}" title="इस font में design करें"><div class="t" data-lazy="${esc(f.family)}">${esc(sampleFor(f))}</div>
      <div class="n"><span>${esc(f.family)} · ${f.script === "hi" ? (f.latin === false ? "सिर्फ़ हिंदी" : "हिंदी+Eng") : f.script === "own" ? "आपका" : "English"}</span><button class="fav" data-ffav="${esc(f.family)}" title="पसंदीदा">${fv.includes(f.family) ? "⭐" : "☆"}</button></div></div>`).join("")}</div>`
      : `<p class="muted">कोई font नहीं मिला।${F.script === "own" ? " Library में .ttf/.otf upload करें (kind: font) — यहाँ और editor में दिखेगा।" : ""}</p>`}
    <p class="small muted" style="margin-top:.8rem">सारे fonts Google Fonts से हैं — OFL / Apache licence, YouTube, Instagram और commercial काम में free।</p>`;
}

function designHtml() {
  const { esc } = F.ctx; const d = F.d; const fl = fonts();
  const num = (path, l, min, max, step) => { const v = get(path); return `<label><span>${l} <b data-fv="${path}">${v}</b></span><input type="range" data-fk="${path}" min="${min}" max="${max}" step="${step}" value="${v}"></label>`; };
  const col = (path, l) => `<label class="c"><span>${l}</span><input type="color" data-fk="${path}" value="${esc(String(get(path) || "#000000").slice(0, 7))}"></label>`;
  const sel = (path, l, opts) => `<label><span>${l}</span><select data-fk="${path}">${opts.map(([v, t]) => `<option value="${v}" ${String(get(path)) === String(v) ? "selected" : ""}>${t}</option>`).join("")}</select></label>`;
  const hi = fl.filter((f) => f.script === "hi"), en = fl.filter((f) => f.script === "en"), own = fl.filter((f) => f.script === "own");
  const fontSel = `<label style="grid-column:1/-1"><span>Font</span><select data-fk="font">${[["हिंदी + English", hi], ["English", en], ["मेरे fonts", own]].filter(([, a]) => a.length).map(([g, a]) => `<optgroup label="${g}">${a.map((f) => `<option ${f.family === d.font ? "selected" : ""}>${esc(f.family)}</option>`).join("")}</optgroup>`).join("")}</select></label>`;
  const flBtns = (path, list) => `<div class="fst-flb">${list.map(([v, t]) => `<button data-flset="${path}" data-v="${v}" class="${get(path) === v ? "on" : ""}">${t}</button>`).join("")}</div>`;
  return `<div class="fst-galhd"><b>✨ आपके text के तैयार designs</b> <span class="small muted">— एक tap करें, फिर नीचे बदलें</span></div>
  <div class="fst-gal" id="fst-gal">${Object.keys(PRESETS).map((k) => `<button class="fst-gc ${F.preset === k ? "on" : ""}" data-fpre="${esc(k)}"><canvas data-gal="${esc(k)}" width="300" height="140"></canvas><span>${esc(k)}</span></button>`).join("")}</div>
  <div class="fst-d"><div class="fst-prev" id="fst-prev"><canvas id="fst-cv"></canvas></div>
  <div class="fst-ctl">
    ${isKalakar(d.font) ? letterPickerHtml() : `<div class="fst-kalhint">✒ अक्षर-अक्षर पर पूँछ, Alom-Wilom, सजावटी मात्राएँ (AMS जैसा) के लिए <b>कलाकार</b> font चाहिए —
      ${(fonts().find((f) => f.family === d.font) || {}).script === "hi" ? `<button class="btn small primary" data-kmake>✒ “${esc(d.font)}” का कलाकार version बनाओ</button> (10–30 सेकंड) या `
        : fonts().find((f) => f.family === d.font) ? `<button class="btn small primary" data-kmake>✍ “${esc(d.font)}” का English Swash version बनाओ</button> (5–10 सेकंड) या ` : ""}<button class="btn small" data-kalgo>Vividora Mayur लगाओ</button>${F.kjob ? `<div class="small" style="margin-top:.4rem">⏳ ${esc(F.kjob)}</div>` : ""}</div>`}
    <details ${isKalakar(d.font) ? "" : "open"} class="fst-flbox"><summary>〰 ऊपर से जोड़ी जाने वाली सजावट (हर font पर)</summary>
      <p class="small muted" style="margin:.35rem 0">शुरू (बाएँ)</p>${flBtns("fl.start", FLOURISH)}
      <p class="small muted" style="margin:.5rem 0 .35rem">आख़िर (दाएँ)</p>${flBtns("fl.end", FLOURISH)}
      <p class="small muted" style="margin:.5rem 0 .35rem">नीचे की सजावट</p>${flBtns("fl.under", UNDER)}
      <div class="fst-f">${num("fl.len", "लंबाई", 0.4, 2.2, 0.05)}${num("fl.thick", "मोटाई", 0.3, 2, 0.05)}<label class="c"><span>अलग रंग <input type="checkbox" data-flc ${d.fl.color ? "checked" : ""}></span><input type="color" data-fk="fl.color" value="${esc(d.fl.color || "#ffffff")}" ${d.fl.color ? "" : "disabled"}></label></div></details>
    <details open><summary>Font और आकार</summary><div class="fst-f">${fontSel}
      <label class="c"><span>Bold</span><input type="checkbox" data-fk="bold" ${d.bold ? "checked" : ""}></label>
      ${sel("align", "Line alignment", [["center", "बीच"], ["left", "बाएँ"], ["right", "दाएँ"]])}
      ${num("spacing", "अक्षरों की दूरी", -20, 80, 1)}${num("lineh", "Line की दूरी", 0.8, 2, 0.05)}${num("curve", "मोड़ (arc)", -100, 100, 1)}</div></details>
    <details open><summary>रंग</summary><div class="fst-f">${sel("fill.type", "भराव", [["solid", "एक रंग"], ["grad", "Gradient"], ["none", "खाली (सिर्फ़ outline)"]])}
      ${col("fill.c1", "रंग 1")}${d.fill.type === "grad" ? `${col("fill.c2", "रंग 2")}<label class="c"><span>रंग 3 <input type="checkbox" data-f3 ${d.fill.c3 ? "checked" : ""}></span><input type="color" data-fk="fill.c3" value="${esc(d.fill.c3 || "#ffffff")}" ${d.fill.c3 ? "" : "disabled"}></label>${num("fill.angle", "दिशा °", 0, 360, 5)}` : ""}</div></details>
    <details><summary>Outline · 3D · Shadow · Glow</summary><div class="fst-f">
      ${num("stroke.w", "Outline", 0, 24, 1)}${col("stroke.c", "Outline रंग")}${num("stroke2.w", "दूसरी outline", 0, 30, 1)}${col("stroke2.c", "उसका रंग")}
      ${num("depth.d", "3D गहराई", 0, 40, 1)}${col("depth.c", "3D रंग")}${num("depth.angle", "3D दिशा °", 0, 360, 5)}
      <label class="c"><span>Shadow</span><input type="checkbox" data-fk="shadow.on" ${d.shadow.on ? "checked" : ""}></label>${col("shadow.c", "Shadow रंग")}${num("shadow.blur", "Shadow blur", 0, 60, 1)}${num("shadow.x", "Shadow →", -40, 40, 1)}${num("shadow.y", "Shadow ↓", -40, 40, 1)}
      ${num("glow.b", "Glow", 0, 80, 1)}${col("glow.c", "Glow रंग")}</div></details>
    <details open><summary>Canvas / background</summary><div class="fst-f">${sel("canvas.preset", "साइज़", Object.entries(SIZES).map(([k, v]) => [k, v[2]]))}
      ${d.canvas.preset !== "sticker" ? `${sel("canvas.bg", "Background", [["transparent", "Transparent"], ["solid", "एक रंग"], ["grad", "Gradient"], ["image", "अपनी photo"]])}${col("canvas.bg1", "BG रंग 1")}${d.canvas.bg === "grad" ? col("canvas.bg2", "BG रंग 2") : ""}
        ${d.canvas.bg === "image" ? `<label><span>Photo</span><input type="file" accept="image/*" id="fst-bgimg"></label>` : ""}${num("size", "Text का आकार", 0.2, 1, 0.01)}${num("posy", "ऊपर ↕ नीचे", 0.1, 0.9, 0.01)}` : `<p class="small muted" style="grid-column:1/-1;margin:0">Transparent PNG — video में sticker या कहीं भी लगाने के लिए।</p>`}</div></details>
    <div class="fst-row" style="margin-top:.6rem">${F.opts.onUse ? `<button class="btn primary" id="fst-use">📌 Video में लगाएँ</button>` : ""}<button class="btn ${F.opts.onUse ? "" : "primary"}" id="fst-lib">📚 Library में sticker</button><button class="btn" id="fst-png">⬇ PNG</button><button class="btn quiet small" id="fst-reset">Reset</button></div>
    <p class="small muted">India Font के AMS fonts उनकी कंपनी के paid fonts हैं — यहाँ free fonts पर अपने “सजावटी सिरे” बनते हैं। अपने खरीदे हुए Unicode fonts Library में upload करेंगे तो यहाँ “मेरे fonts” में आ जाएँगे।</p></div></div>`;
}

function fancyHtml() {
  const { esc } = F.ctx; const t = F.text.trim() || "Prashant"; const lat = /[A-Za-z]/.test(t);
  const row = (label, val) => `<div><i>${esc(label)}</i><span>${esc(val)}</span><button class="btn small" data-fcopy="${esc(val)}">Copy</button></div>`;
  return `<p class="small muted">ये Unicode अक्षर हैं — Instagram bio, WhatsApp, YouTube title में copy-paste करें, कोई font install नहीं करना।${lat ? "" : " (English अक्षरों के style सिर्फ़ English पर लगते हैं; हिंदी पर नीचे वाली सजावट लगती है।)"}</p>
    <h4 style="margin:.6rem 0 .3rem">सजावट — हिंदी या English किसी पर भी</h4><div class="fst-fancy">${FRAMES.map((f) => row("Frame", f.replace("{}", t))).join("")}</div>
    ${lat ? `<h4 style="margin:.9rem 0 .3rem">English styles</h4><div class="fst-fancy">${EN_STYLES.map(([n, fn]) => row(n, fn(t))).join("")}</div>` : ""}`;
}

// ---------- Kalakar fonts: every ornament is picked by an invisible marker at the END of the letter ----------
// (Vedic combining signs, drawn as nothing — or as the ornament itself — in Kalakar fonts; see engine/kalakar.py)
const STY = { t1: ["tail", "लंबी पूँछ", "᳐"], t2: ["tail", "Loop", "᳑"], t3: ["tail", "दाएँ swash", "᳒"], t4: ["tail", "लटकन", "᳔"],
  t5: ["tail", "S लहर", "᳗"], t6: ["tail", "कुंडल", "᳘"], t7: ["tail", "पत्ती", "᳙"], t8: ["tail", "तलवार", "᳚"],
  a1: ["top", "बायाँ झंडा", "᳛"], a2: ["top", "दायाँ झंडा", "᳜"], a3: ["top", "ऊपर spiral", "᳝"], a4: ["top", "ऊपर बूँद", "᳞"], a5: ["top", "ऊपर पत्ती", "᳟"], a6: ["top", "मोर पंख", "᳠"],
  h1: ["hstart", "ब्रश घुमाव", "᳕"], h2: ["hstart", "Spiral", "᳢"], h3: ["hstart", "पत्ती", "᳣"], h4: ["hstart", "लंबी लहर", "᳤"],
  r1: ["hend", "ब्रश घुमाव", "᳥"], r2: ["hend", "Spiral", "᳦"], r3: ["hend", "पत्ती", "᳧"], r4: ["hend", "लंबी लहर", "᳨"],
  e1: ["e", "घुमावदार", "᳭"], e2: ["e", "लंबी", "᳴"], m1: ["i", "कलगी", "᳸"], m2: ["i", "पूँछ", "᳹"], n1: ["ii", "कलगी", "꣠"], u1: ["u", "swash", "꣡"],
  b1: ["bindu", "हीरा", "꣢"], b2: ["bindu", "तारा", "꣣"], b3: ["bindu", "फूल", "꣤"], b4: ["bindu", "दिल", "꣥"], plain: ["plain", "सादा", "᳖"],
  // English letters: one swash per letter, picked by a variation selector (engine/swash.py)
  l1: ["latin", "Entry घुमाव", "\uFE00"], l2: ["latin", "Exit swash", "\uFE01"], l3: ["latin", "नीचे loop", "\uFE02"], l4: ["latin", "ऊपर घुमाव", "\uFE03"],
  l5: ["latin", "बड़ा loop", "\uFE04"], l6: ["latin", "Underline", "\uFE05"] };
const LATIN = /^[A-Za-z]$/;
const GROUPS = [["tail", "〰 पूँछ (पाई के नीचे)"], ["top", "🚩 आ/ई की मात्रा — ऊपर"], ["hstart", "⟵ शुरू की शिरोरेखा (Alom)"], ["hend", "⟶ आख़िर की शिरोरेखा (Wilom)"],
  ["e", "े ै ो ौ — सजावटी मात्रा"], ["i", "ि — सजावटी मात्रा"], ["ii", "ी — सजावटी मात्रा"], ["u", "ु ू — सजावटी मात्रा"], ["bindu", "ं — सजावटी बिंदी"], ["latin", "✍ English swash"]];
const MARK_CH = Object.fromEntries(Object.entries(STY).map(([k, v]) => [v[2], k]));
const isKalakar = (fam) => !!(F?.cat0?.fonts || catCache?.fonts || []).find((f) => f.family === fam && f.kalakar);
const VS_RE = /[᳐-᳿꣠-꣱︀-️]/g;
export const stripMarks = (t) => String(t || "").replace(VS_RE, "");
function segs(text) { return window.Intl?.Segmenter ? [...new Intl.Segmenter("hi", { granularity: "grapheme" }).segment(text)].map((x) => ({ s: x.segment, i: x.index })) : [...text].map((c, i) => ({ s: c, i })); }
// the chosen style of each group on one letter: {tail: "t1", bindu: "b3", …}
function formsOf(g) { const out = {}; for (const ch of g) { const k = MARK_CH[ch]; if (k) out[STY[k][0]] = k; } return out; }
function withForms(g, forms) {
  const base = stripMarks(g);
  if (LATIN.test(base)) return base + (forms.latin ? STY[forms.latin][2] : "");
  if (!/[ऀ-ॿ]/.test(base)) return base;
  return base + Object.entries(forms).filter(([grp, k]) => k && grp !== "latin").map(([, k]) => STY[k][2]).join("");
}
function letterForm(g) { const f = formsOf(g); return Object.keys(f).length ? Object.values(f)[0] : "auto"; }
function withForm(g, form) { const f = formsOf(g); if (form === "auto") return stripMarks(g); f[STY[form][0]] = form; return withForms(g, f); }
const STEM_YES = new Set([..."खगघचजझञणतथधनऩपबभमयलळऴवशषसाी"]);
// which groups make sense for this letter (word start / end matter for the head-line groups)
function groupsFor(ss, i) {
  const g = stripMarks(ss[i].s); const out = [];
  if (LATIN.test(g)) return ["latin"];
  const isWordStart = i === 0 || /\s/.test(ss[i - 1].s); const isWordEnd = i === ss.length - 1 || /\s/.test(ss[i + 1].s);
  if ([...g].some((c) => STEM_YES.has(c))) out.push("tail");
  if (/[ाीोौ]/.test(g)) out.push("top");
  if (isWordStart) out.push("hstart");
  if (isWordEnd) out.push("hend");
  if (/[ेैोौ]/.test(g)) out.push("e");
  if (/ि/.test(g)) out.push("i");
  if (/ी/.test(g)) out.push("ii");
  if (/[ुू]/.test(g)) out.push("u");
  if (/ं/.test(g)) out.push("bindu");
  return out;
}
function letterPickerHtml() {
  const { esc } = F.ctx; const text = F.text.trim() ? F.text : SAMPLE.hi; const ss = segs(text);
  const sel = F.letterSel != null && ss[F.letterSel] && !/^\s+$/.test(ss[F.letterSel].s) ? F.letterSel : null;
  const cur = sel != null ? formsOf(ss[sel].s) : null; const gs = sel != null ? groupsFor(ss, sel) : [];
  return `<details open class="fst-flbox"><summary>✒ कलाकार — अक्षर-अक्षर की सजावट</summary>
    <div class="fst-row" style="margin:.45rem 0"><button class="btn small primary" data-quick>⚡ Quick Calligraphy</button><button class="btn small" data-quick="again">🎲 फिर से</button><button class="btn small quiet" data-lclear>सब हटाओ</button>
      <label class="small"><input type="checkbox" data-fk="autoInit" ${F.d.autoInit === false ? "" : "checked"}> line के पहले अक्षर पर घुमाव</label></div>
    <p class="small muted" style="margin:.2rem 0 .4rem">किसी अक्षर पर tap करें → उसके सारे रूप असली तस्वीर के साथ दिखेंगे। <b>Ctrl + .</b> / <b>Ctrl + ,</b> से अगला/पिछला रूप। शब्द का आख़िरी अक्षर अपने-आप swash लेता है।</p>
    <div class="fst-letters" style="font-family:'${esc(F.d.font)}'">${ss.map((x, i) => (/^\s+$/.test(x.s) ? `<span class="sp"></span>` : `<button data-letter="${i}" class="${sel === i ? "on" : ""} ${Object.keys(formsOf(x.s)).length ? "has" : ""}">${esc(stripMarks(x.s))}</button>`)).join("")}</div>
    ${sel != null ? `<div class="fst-vars">${gs.map((grp) => { const label = GROUPS.find((x) => x[0] === grp)?.[1] || grp; const ids = Object.keys(STY).filter((k) => STY[k][0] === grp);
      return `<div class="fst-vg"><div class="small muted">${label}</div><div class="fst-vrow"><button class="fst-vc ${!cur[grp] ? "on" : ""}" data-vset="${grp}:" title="कोई नहीं"><span class="none">—</span><i>${grp === "tail" ? "अपने-आप" : "कोई नहीं"}</i></button>${ids.map((k) => `<button class="fst-vc ${cur[grp] === k ? "on" : ""}" data-vset="${grp}:${k}"><canvas data-vthumb="${k}" width="150" height="120"></canvas><i>${esc(STY[k][1])}</i></button>`).join("")}${grp === "tail" ? `<button class="fst-vc ${cur.plain ? "on" : ""}" data-vset="plain:plain"><span class="none">✕</span><i>सादा</i></button>` : ""}</div></div>`; }).join("")}</div>` : ""}
    ${!(F.cat0?.fonts || []).find((f) => f.family === F.d.font)?.generated ? "" : ""}</details>`;
}
// thumbnails: the selected letter drawn with each form, in the current font
async function renderVarThumbs() {
  const r = F.root; const cvs = $$("canvas[data-vthumb]", r); if (!cvs.length) return; const ss = segs(F.text.trim() ? F.text : SAMPLE.hi); const x = ss[F.letterSel]; if (!x) return;
  const d = F.d; const fam = `"${d.font}"`; try { await document.fonts.load(`${d.bold ? 700 : 400} 60px ${fam}`, stripMarks(x.s)); } catch { /* */ }
  for (const cv of cvs) {
    const k = cv.dataset.vthumb; const grp = STY[k][0]; const f = formsOf(x.s); f[grp] = k; const txt = withForms(x.s, f);
    const g = cv.getContext("2d"); g.clearRect(0, 0, cv.width, cv.height); g.font = `${d.bold ? 700 : 400} 38px ${fam}, sans-serif`; g.textBaseline = "alphabetic"; g.fillStyle = getComputedStyle(F.root).color || "#fff";
    const w = g.measureText(txt).width; g.fillText(txt, Math.max(4, (cv.width - w) / 2 + (grp === "hstart" || ["l1", "l5", "l3"].includes(k) ? 22 : grp === "hend" || ["l2", "l6"].includes(k) ? -22 : grp === "tail" && ["t1", "t2", "t5", "t6", "t7"].includes(k) ? 22 : 0)), grp === "top" || k === "l4" ? 80 : 58);
  }
}
// ⚡ Quick Calligraphy: a pleasing mix in one click — like a calligrapher would decorate the line
export function quickCalligraphy(text, seed) {
  let x = seed * 9301 + 49297; const rnd = () => ((x = (x * 9301 + 49297) % 233280) / 233280);
  const pick = (a) => a[Math.floor(rnd() * a.length)];
  return text.split("\n").map((line) => {
    const ss = segs(stripMarks(line)); const out = ss.map((t) => ({ s: t.s, f: {} }));
    const words = []; let cur = [];
    ss.forEach((t, i) => { if (/^\s+$/.test(t.s)) { if (cur.length) words.push(cur); cur = []; } else cur.push(i); }); if (cur.length) words.push(cur);
    words.forEach((w, wi) => {
      if (LATIN.test(ss[w[0]].s)) {  // an English word: an opening swash, an ending one, a loop under a descender
        const ch = (i) => ss[i].s, first = w[0], last = w[w.length - 1];
        if (rnd() < 0.7) out[first].f.latin = /[A-Z]/.test(ch(first)) ? pick(["l5", "l5", "l1"]) : "l1";
        if (w.length > 1 && rnd() < 0.7) out[last].f.latin = /[gjpqy]/.test(ch(last)) ? "l3" : pick(["l2", "l2", "l6"]);
        const mids = w.slice(1, -1);
        const d = mids.filter((i) => /[gjpqy]/.test(ch(i))); if (d.length && rnd() < 0.5) out[pick(d)].f.latin = "l3";
        const a = mids.filter((i) => /[bdfhkl]/.test(ch(i)) && !out[i].f.latin); if (a.length && rnd() < 0.3) out[pick(a)].f.latin = "l4";
        return;
      }
      if (wi === 0 && rnd() < 0.85) out[w[0]].f.hstart = pick(["h1", "h1", "h2", "h3", "h4"]);
      if (wi === words.length - 1 && rnd() < 0.55) { out[w[w.length - 1]].f.hend = pick(["r1", "r2", "r3", "r4"]); out[w[w.length - 1]].f.plain = "plain"; }
      const mid = w.slice(0, -1).filter((i) => [...ss[i].s].some((c) => STEM_YES.has(c)));
      if (mid.length && rnd() < 0.55) out[pick(mid)].f.tail = pick(["t1", "t1", "t2", "t5", "t6", "t7", "t4"]);
      for (const i of w) {
        const g = ss[i].s;
        if (/[ा]/.test(g) && rnd() < 0.3 && !out[i].f.tail) out[i].f.top = pick(["a1", "a2", "a3", "a4", "a5", "a6"]);
        if (/[ेैोौ]/.test(g) && rnd() < 0.5) out[i].f.e = pick(["e1", "e2"]);
        if (/ि/.test(g) && rnd() < 0.45) out[i].f.i = pick(["m1", "m1", "m2"]);
        if (/ी/.test(g) && rnd() < 0.4) out[i].f.ii = "n1";
        if (/[ुू]/.test(g) && rnd() < 0.45) out[i].f.u = "u1";
        if (/ं/.test(g) && rnd() < 0.7) out[i].f.bindu = pick(["b1", "b2", "b3", "b4"]);
      }
    });
    return out.map((o) => withForms(o.s, o.f)).join("");
  }).join("\n");
}
function cycleForm(dir) {
  const ss = segs(F.text); const i = F.letterSel; if (i == null || !ss[i]) return;
  const opts = []; for (const grp of groupsFor(ss, i)) for (const k of Object.keys(STY)) if (STY[k][0] === grp) opts.push(k);
  if (!opts.length) return; const f = formsOf(ss[i].s); const curK = Object.values(f).find((k) => opts.includes(k));
  const n = opts[(opts.indexOf(curK) + dir + opts.length) % opts.length]; const grp0 = curK ? STY[curK][0] : null; if (grp0) delete f[grp0]; f[STY[n][0]] = n;
  F.text = F.text.slice(0, ss[i].i) + withForms(ss[i].s, f) + F.text.slice(ss[i].i + ss[i].s.length); draw();
}

async function makeKalakar(family) {
  const { api, toast } = F.ctx;
  try { let r = await api("POST", "/fonts/kalakar", { family }); const jid = r.job; F.kjob = "बन रहा है…"; draw();
    while (r.status === "running") { await new Promise((res) => setTimeout(res, 1200)); r = await api("GET", "/fonts/kalakar/" + jid); if (!F) return; F.kjob = r.message || "बन रहा है…"; const el = $(".fst-kalhint .small", F.root); if (el) el.textContent = "⏳ " + F.kjob; }
    if (r.status === "error") throw new Error(r.error || "नहीं बना");
    catCache = null; F.cat0 = await loadCatalog(api); F.d.font = r.family; F.kjob = null; save(); draw(); toast(`✒ “${r.family}” तैयार — अब अक्षरों पर सजावट करें`);
  } catch (e) { F.kjob = null; draw(); toast(e.message, 8000); }
}

function presetDesign(name, canvas) {
  const p = PRESETS[name]; const base = DEF(); const d = { ...base, canvas: { ...(canvas || base.canvas) } };
  for (const [k, v] of Object.entries(p)) d[k] = v && typeof v === "object" && !Array.isArray(v) ? { ...base[k], ...v } : v;
  if (p.canvas) d.canvas = { ...d.canvas, ...p.canvas }; return d;
}

// every style, drawn with the user's own text — tap one to start from it
let galSeq = 0;
async function renderGallery() {
  const box = $("#fst-gal", F.root); if (!box) return; const seq = ++galSeq; const text = F.text.trim() ? F.text.trim().split("\n").slice(0, 2).join("\n") : SAMPLE.hi;
  for (const cv of $$("canvas[data-gal]", box)) {
    const d = presetDesign(cv.dataset.gal); d.canvas.preset = "sticker";
    try { await document.fonts.load(`${d.bold ? 700 : 400} 80px "${d.font}"`, text); } catch { /* fallback */ }
    if (seq !== galSeq || !F) return;
    const layer = renderLayer(d, text); const W = cv.width, H = cv.height; const g = cv.getContext("2d"); g.clearRect(0, 0, W, H);
    if (d.canvas.bg === "solid") { g.fillStyle = d.canvas.bg1; g.fillRect(0, 0, W, H); }
    const k = Math.min((W - 16) / layer.width, (H - 12) / layer.height); g.drawImage(layer, (W - layer.width * k) / 2, (H - layer.height * k) / 2, layer.width * k, layer.height * k);
    await new Promise((res) => setTimeout(res, 0));
  }
}

// path helpers for nested design keys
function get(path) { return path.split(".").reduce((o, k) => (o == null ? o : o[k]), F.d); }
function set(path, v) { const ks = path.split("."); let o = F.d; for (const k of ks.slice(0, -1)) o = o[k] = o[k] || {}; o[ks.at(-1)] = v; }
function save() { try { localStorage.setItem("vfs_last", JSON.stringify({ ...F.d, canvas: { ...F.d.canvas, img: null } })); } catch { /* ignore */ } }

let drawSeq = 0;
async function renderPreview() {
  const cv = $("#fst-cv", F.root); if (!cv) return; const seq = ++drawSeq; const d = F.d; const text = F.text.trim() ? F.text : SAMPLE.hi;
  try { await document.fonts.load(`${d.bold ? 700 : 400} 80px "${d.font}"`, text); } catch { /* fallback font */ }
  if (seq !== drawSeq || !F) return;
  const layer = renderLayer(d, text); const out = composeFinal(d, layer, F.bgImg); F.last = { layer, out };
  cv.width = out.width; cv.height = out.height; cv.getContext("2d").drawImage(out, 0, 0);
  const maxPx = d.canvas.preset === "sticker" ? 560 : 520; cv.style.width = Math.min(maxPx, out.width) + "px";
}
const schedule = () => { clearTimeout(F.timer); F.timer = setTimeout(renderPreview, 60); save(); };

function exportBlob() { const src = F.last?.out; if (!src) return Promise.resolve(null);
  let c = src; const M = 2400; if (Math.max(c.width, c.height) > M && F.d.canvas.preset === "sticker") { const k = M / Math.max(c.width, c.height); const o = document.createElement("canvas"); o.width = Math.round(c.width * k); o.height = Math.round(c.height * k); o.getContext("2d").drawImage(c, 0, 0, o.width, o.height); c = o; }
  return new Promise((res) => c.toBlob(res, "image/png")); }
async function toLibrary() {
  const { S } = F.ctx; const blob = await exportBlob(); if (!blob) throw new Error("पहले कुछ लिखें");
  const title = (F.text.trim().split("\n")[0] || "stylish text").slice(0, 60);
  const r = await fetch(`/api/library?kind=sticker&filename=${encodeURIComponent("fontstudio-" + Date.now() + ".png")}&scope=ws`, { method: "PUT", headers: { authorization: "Bearer " + S.token, "content-type": "application/octet-stream" }, body: blob });
  const it = await r.json(); if (!r.ok) throw new Error(it.error || "save नहीं हुआ");
  try { return await F.ctx.api("PATCH", `/library/${it.id}`, { name: `🅰 ${title}`, tags: "text,fontstudio", meta: { font: F.d.font, text: F.text.slice(0, 300) } }); } catch { return it; }
}

async function translitAll(text) { const r = await F.ctx.api("GET", "/fonts/translit?text=" + encodeURIComponent(text)); return r; }
function showSug(opts, onPick) { const box = $("#fst-sug", F.root); if (!box) return; box.innerHTML = (opts || []).slice(0, 5).map((o, i) => `<button data-fsug="${i}">${F.ctx.esc(o)}</button>`).join("");
  $$("[data-fsug]", box).forEach((b) => (b.onclick = () => onPick(opts[+b.dataset.fsug]))); }

function bind() {
  const r = F.root; const { toast } = F.ctx;
  $$("[data-ftab]", r).forEach((b) => (b.onclick = () => { F.tab = b.dataset.ftab; draw(); }));
  const ta = $("#fst-text", r);
  ta.oninput = async (e) => {
    F.text = ta.value; F.letterSel = null; refreshText();
    if (!F.translit || e.inputType === "deleteContentBackward") return;
    const v = ta.value; const last = v.slice(-1); if (!/[\s,.!?।]/.test(last) || ta.selectionStart !== v.length) return;
    const m = v.slice(0, -1).match(/([A-Za-z]+)$/); if (!m) return;
    const pre = v.slice(0, v.length - 1 - m[1].length);
    try { const res = await translitAll(m[1]); const w = res.words[0]; const cur = ta.value; if (!w || !cur.startsWith(pre + m[1] + last)) return;
      const tail = cur.slice(pre.length + m[1].length); const caret = ta.selectionStart === cur.length;
      ta.value = pre + w.options[0] + tail; if (caret) ta.setSelectionRange(ta.value.length, ta.value.length); F.text = ta.value; refreshText();
      showSug(w.options, (o) => { const cur = ta.value; const i = cur.lastIndexOf(w.options[0]); if (i >= 0) { ta.value = cur.slice(0, i) + o + cur.slice(i + w.options[0].length); F.text = ta.value; refreshText(); w.options[0] = o; } });
    } catch { /* offline — keep typing */ }
  };
  $("#fst-tl", r).onchange = (e) => { F.translit = e.target.checked; };
  $("#fst-aiopen", r).onclick = () => { F.ai = F.ai ? null : { kind: "shayari", lang: "hi", topic: "", items: [] }; draw(); };
  if (F.ai) {
    $("#fst-aik", r).onchange = (e) => (F.ai.kind = e.target.value); $("#fst-ail", r).onchange = (e) => (F.ai.lang = e.target.value); $("#fst-ait", r).oninput = (e) => (F.ai.topic = e.target.value);
    $("#fst-aigo", r).onclick = async () => { F.ai.busy = true; draw();
      try { const res = await F.ctx.api("POST", "/fonts/write", { kind: F.ai.kind, lang: F.ai.lang, topic: F.ai.topic }); F.ai.items = res.items; } catch (e) { toast(e.message, 7000); }
      F.ai.busy = false; draw(); };
    $$("[data-aipick]", r).forEach((b) => (b.onclick = () => { F.text = F.ai.items[+b.dataset.aipick]; F.ai = null; if (F.tab === "fonts") F.tab = "design"; draw(); }));
  }
  $("#fst-tlall", r).onclick = async () => { if (!/[A-Za-z]/.test(F.text)) return toast("English अक्षरों में कुछ लिखें — जैसे “namaste dosto”"); try { const res = await translitAll(F.text); ta.value = F.text = res.text; refreshText(); if (!res.online) toast("Internet से suggestion नहीं मिले — अंदाज़े से बदला है, जाँच लें", 6000); } catch (e) { toast(e.message); } };
  if (F.tab === "fonts") bindGrid(); else if (F.tab === "design") bindDesign(); else bindFancy();
}
function refreshText() {
  if (F.tab === "fonts") { $$("[data-lazy]", F.root).forEach((el) => { const f = fonts().find((x) => x.family === el.dataset.lazy); el.textContent = sampleFor(f || {}); }); }
  else if (F.tab === "design") { schedule(); clearTimeout(F.gt); F.gt = setTimeout(renderGallery, 450); }
  else { const b = $("#fst-body", F.root); b.innerHTML = fancyHtml(); bindFancy(); }
}
function bindGrid() {
  const r = F.root;
  $$("[data-fscript]", r).forEach((b) => (b.onclick = () => { F.script = b.dataset.fscript; draw(); }));
  $$("[data-fcat]", r).forEach((b) => (b.onclick = () => { F.cat = b.dataset.fcat; draw(); }));
  const q = $("#fst-q", r); q.oninput = () => { F.q = q.value; const b = $("#fst-body", r); b.innerHTML = gridHtml(); bindGrid(); const n = $("#fst-q", r); n.focus(); n.setSelectionRange(n.value.length, n.value.length); };
  $$("[data-ffav]", r).forEach((b) => (b.onclick = (e) => { e.stopPropagation(); const f = b.dataset.ffav; const a = favs(); const i = a.indexOf(f); i >= 0 ? a.splice(i, 1) : a.push(f); setFavs(a); b.textContent = i >= 0 ? "☆" : "⭐"; }));
  $$("[data-ffont]", r).forEach((c) => (c.onclick = () => { F.d.font = c.dataset.ffont; F.tab = "design"; save(); draw(); }));
  // fonts download only when their card scrolls into view
  const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.style.fontFamily = `"${e.target.dataset.lazy}", "Noto Sans Devanagari", sans-serif`; io.unobserve(e.target); } }), { rootMargin: "200px" });
  $$("[data-lazy]", r).forEach((el) => io.observe(el));
}
function bindDesign() {
  const r = F.root; const { toast } = F.ctx;
  $$("[data-fk]", r).forEach((el) => {
    const k = el.dataset.fk; const structural = ["fill.type", "canvas.preset", "canvas.bg", "font"].includes(k);
    const apply = () => { const v = el.type === "checkbox" ? el.checked : el.type === "range" ? +el.value : el.value; set(k, v); const lab = $(`[data-fv="${k}"]`, r); if (lab) lab.textContent = el.value; if (structural) { save(); draw(); } else schedule(); };
    el.oninput = apply; el.onchange = apply;
  });
  const f3 = $("[data-f3]", r); if (f3) f3.onchange = () => { F.d.fill.c3 = f3.checked ? "#ffffff" : ""; save(); draw(); };
  const flc = $("[data-flc]", r); if (flc) flc.onchange = () => { F.d.fl.color = flc.checked ? "#ffffff" : ""; save(); draw(); };
  $$("[data-fpre]", r).forEach((b) => (b.onclick = () => { F.d = presetDesign(b.dataset.fpre, F.d.canvas); F.preset = b.dataset.fpre; save(); draw(); }));
  $$("[data-flset]", r).forEach((b) => (b.onclick = () => { set(b.dataset.flset, b.dataset.v); $$(`[data-flset="${b.dataset.flset}"]`, r).forEach((x) => x.classList.toggle("on", x === b)); schedule(); }));
  setTimeout(renderGallery, 50);
  const kg = $("[data-kalgo]", r); if (kg) kg.onclick = () => { F.d.font = "Vividora Mayur"; F.d.fl = { ...F.d.fl, start: "none", end: "none", under: "none" }; save(); draw(); };
  $$("[data-letter]", r).forEach((b) => (b.onclick = () => { F.letterSel = +b.dataset.letter; draw(); }));
  $$("[data-vset]", r).forEach((b) => (b.onclick = () => {
    if (!F.text.trim()) F.text = SAMPLE.hi; const ss = segs(F.text); const x = ss[F.letterSel]; if (!x) return;
    const [grp, k] = b.dataset.vset.split(":"); const f = formsOf(x.s); if (k) f[grp] = k; else delete f[grp]; if (grp === "tail" && k) delete f.plain;
    F.text = F.text.slice(0, x.i) + withForms(x.s, f) + F.text.slice(x.i + x.s.length); draw(); }));
  $$("[data-quick]", r).forEach((b) => (b.onclick = () => { if (!F.text.trim()) F.text = SAMPLE.hi; F.qseed = b.dataset.quick === "again" ? (F.qseed || 1) + 1 : (F.qseed || 1); F.text = quickCalligraphy(F.text, F.qseed); F.letterSel = null; draw(); }));
  const km = $("[data-kmake]", r); if (km) km.onclick = () => makeKalakar(F.d.font);
  setTimeout(renderVarThumbs, 80);
  const lc = $("[data-lclear]", r); if (lc) lc.onclick = () => { F.text = F.text.replace(VS_RE, ""); F.letterSel = null; draw(); };
  const bi = $("#fst-bgimg", r); if (bi) bi.onchange = () => { const f = bi.files[0]; if (!f) return; const img = new Image(); img.onload = () => { F.bgImg = img; schedule(); }; img.src = URL.createObjectURL(f); };
  $("#fst-reset", r).onclick = () => { F.d = DEF(); save(); draw(); };
  $("#fst-png", r).onclick = async () => { const b = await exportBlob(); if (!b) return; const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = (F.text.trim().split("\n")[0] || "stylish-text").slice(0, 40) + ".png"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); };
  $("#fst-lib", r).onclick = async (e) => { const b = e.target; b.disabled = true; try { await toLibrary(); toast("📚 Sticker Library में जुड़ गया — editor के Stickers में मिलेगा"); } catch (er) { toast(er.message); } b.disabled = false; };
  const use = $("#fst-use", r); if (use) use.onclick = async () => { use.disabled = true; use.textContent = "लग रहा है…"; try { const it = await toLibrary(); F.opts.onUse(it); } catch (er) { toast(er.message); use.disabled = false; use.textContent = "📌 Video में लगाएँ"; } };
  renderPreview();
}
function bindFancy() {
  $$("[data-fcopy]", F.root).forEach((b) => (b.onclick = async () => { const v = b.dataset.fcopy; try { await navigator.clipboard.writeText(v); F.ctx.toast("Copy हो गया ✓"); } catch { const t = document.createElement("textarea"); t.value = v; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove(); F.ctx.toast("Copy हो गया ✓"); } }));
}
