// model3d player — runs inside headless Chromium (render-service/lib/model3d.mjs). One normalized model3d scene:
// load the .glb, then M3D.frame(t) draws scene time t (s) with the shot's camera move + the callout (dot, leader line,
// label) following the part, and returns a JPEG data URL. three.js comes from ./vendor (copied from
// web/dist/assets by the Dockerfile). Camera maths = server/vividora/engine/product3d.camera_at (keep in step).
import * as THREE from './vendor/three.module.min.js';
import { GLTFLoader } from './vendor/gltf-loader.js';

const FOV = 35;
const BACKDROPS = { studio_dark: [0x1a1f27, 0x07090c], industrial: [0x2a2620, 0x0c0b09], plain: [0x101215, 0x101215] };
const ease = (t) => { t = Math.max(0, Math.min(1, t)); return t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2; };

function cameraAt(shot, frame, t, aspect) {
  const e = ease(t), c = [...(shot.focus || frame.center || [0, 0, 0])], big = +frame.radius || 1;
  let r = Math.max(+shot.radius || big, 0.03 * big);
  const kind = shot.shot || 'orbit', ext = [...(shot.extent || [r, r, r])];
  if (kind === 'slide') r = Math.max([...ext].sort((a, b) => a - b)[1] / 2, Math.max(...ext) * 0.15, 0.03 * big);
  let d = r / Math.sin((FOV * Math.PI) / 360) * 1.15;
  if (aspect < 1) d /= Math.max(aspect, 0.45) ** 0.85;
  const fc = frame.center || c, dx = c[0] - fc[0], dz = c[2] - fc[2];
  const az0 = Math.hypot(dx, dz) > 0.1 * big ? Math.atan2(dx, dz) : 0.6;
  let tgt = [...c], az, el, dist;
  if (kind === 'orbit') [az, el, dist] = [az0 - 0.5 + e, 0.35, d];
  else if (kind === 'push_in') [az, el, dist] = [az0, 0.25, d * (1.9 - 0.9 * e)];
  else if (kind === 'top_down') [az, el, dist] = [az0 + 0.3 * e, 0.9 + 0.45 * e, d * 1.1];
  else if (kind === 'slide') {
    const axis = ext[0] >= ext[2] ? [1, 0, 0] : [0, 0, 1], span = Math.max(...ext) * 0.8 * (e - 0.5);
    tgt = c.map((v, i) => v + axis[i] * span); [az, el, dist] = [(axis[0] ? 0 : Math.PI / 2) + 0.35, 0.3, d * 0.9];
  } else [az, el, dist] = [az0, 0.3, d];
  return { pos: [tgt[0] + dist * Math.cos(el) * Math.sin(az), tgt[1] + dist * Math.sin(el), tgt[2] + dist * Math.cos(el) * Math.cos(az)], target: tgt };
}

function callout(g, x, y, text, color, a) {
  const W = g.canvas.width, H = g.canvas.height, right = x < 0.55 * W, len = (W < H ? 0.15 : 0.1) * W, k = Math.min(W, H) / 1080;
  const ly = Math.max(0.1 * H, Math.min(0.66 * H, y)), ex = Math.max(0.05 * W, Math.min(0.95 * W, right ? x + len : x - len));
  g.save(); g.globalAlpha = a; g.strokeStyle = g.fillStyle = color; g.lineWidth = 5 * k;
  g.beginPath(); g.arc(x, y, 9 * k, 0, 7); g.fill();
  g.beginPath(); g.moveTo(x, y); if (Math.abs(ly - y) > 2) g.lineTo(x, ly); g.lineTo(ex, ly); g.stroke();
  if (text) {
    const fs = Math.round(Math.min(W, H) * 0.042), label = /^[\x00-\x7f]*$/.test(text) ? text.toUpperCase() : text;
    g.font = `700 ${fs}px Poppins, Inter, "Noto Sans Devanagari", sans-serif`;
    const tw = g.measureText(label).width, pad = fs * 0.35, bx = right ? ex + fs * 0.3 : ex - fs * 0.3 - tw - 2 * pad;
    g.fillStyle = 'rgba(0,0,0,.5)'; g.fillRect(bx, ly - fs * 0.78, tw + 2 * pad, fs * 1.56);
    g.fillStyle = '#fff'; g.textBaseline = 'middle'; g.fillText(label, bx + pad, ly);
  }
  g.restore();
}

let S = null;
window.M3D = {
  async load({ glbUrl, w, h, scene: sc, color }) {
    const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    renderer.setPixelRatio(1); renderer.setSize(w, h, false); renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    const frame = sc.frame || { center: [0, 0, 0], radius: 1 };
    const scene = new THREE.Scene();
    const [a, b] = BACKDROPS[sc.background] || [parseInt(String(sc.background || '#15191f').slice(1), 16), 0x07090c];
    scene.background = new THREE.Color(b).lerp(new THREE.Color(a), 0.6);
    const C = new THREE.Vector3(...frame.center), R = frame.radius;
    const rigs = { studio: [[2.6, [1, 1.3, 1.2]], [0.9, [-1.3, 0.6, 0.6]], [1.6, [0, 1.2, -1.5]]], soft: [[1.5, [1, 1.4, 1]], [1.1, [-1.2, 1, 1]]],
      dramatic: [[3.4, [1.4, 0.8, 0.4]], [2.2, [-0.6, 1, -1.5]]], industrial: [[2.6, [0.8, 1.6, 1]], [0.8, [-1.5, 0.5, -0.2]], [1.8, [0, 0.9, -1.6]]] };
    scene.add(new THREE.HemisphereLight(0xffffff, 0x2a2f38, sc.lighting === 'dramatic' ? 0.35 : 0.8));
    for (const [i, d] of rigs[sc.lighting] || rigs.studio) { const l = new THREE.DirectionalLight(0xffffff, i); l.position.set(C.x + d[0] * R * 3, C.y + d[1] * R * 3, C.z + d[2] * R * 3); l.target.position.copy(C); scene.add(l, l.target); }
    const gltf = await new GLTFLoader().loadAsync(glbUrl);
    gltf.scene.traverse((o) => { if (o.isMesh) for (const m of [].concat(o.material || [])) m.side = THREE.DoubleSide; });
    scene.add(gltf.scene);
    const cam = new THREE.PerspectiveCamera(FOV, w / h, R * 0.005, R * 80);
    const out = document.createElement('canvas'); out.width = w; out.height = h;
    S = { renderer, scene, cam, frame, sc, color: color || '#00E5FF', out, g: out.getContext('2d') };
    document.body.appendChild(out);
    return true;
  },
  frame(t) {
    const { renderer, scene, cam, frame, sc, out, g, color } = S;
    const shots = sc.shots;
    let sh = shots[shots.length - 1];
    for (const s of shots) if (t < s.at + s.duration) { sh = s; break; }
    const lt = Math.max(0, t - sh.at), c = cameraAt(sh, frame, lt / Math.max(0.05, sh.duration), cam.aspect);
    cam.position.set(...c.pos); cam.lookAt(new THREE.Vector3(...c.target)); cam.updateMatrixWorld();
    renderer.render(scene, cam);
    g.drawImage(renderer.domElement, 0, 0);
    const co = sh.callout;
    if (co && co.anchor && lt > 0.3) {
      const v = new THREE.Vector3(...co.anchor).project(cam);
      if (v.z <= 1) callout(g, (v.x + 1) / 2 * out.width, (1 - v.y) / 2 * out.height, co.text, color, Math.min(1, (lt - 0.3) / 0.3));
    }
    return out.toDataURL('image/jpeg', 0.92);
  },
};
window.M3D_READY = true;
