// Mediakuben över mittisen: ett LED-band format som en rundad rektangel, upphängt i limträbågarna.
// Bandet har en egen canvastextur (klubbgrafik, sponsorrad, målgrafik), en liten textur för
// ställning/period/klocka och fyra 16:9-rutor där sändningsbilden från feed.js visas.
import * as THREE from 'three';
import { box, cyl, Batch } from './geo.js';
import { roofY } from './stands.js';
import { assets, SPONSORS } from './textures.js';

// Mått i meter (uppskattade ur foton: jämförda med mittcirkeln, sargen och läktarplanens höjder).
export const CUBE = { L: 8.8, W: 5.4, H: 3.9, R: 1.3, Y0: 6.4 };
const BEAM = 0.9;                                  // limträbågens höjd (samma som i arena.js)
const GREEN = '#0b7a4e', GREEN_D = '#075c3a', GOLD = '#ffd000', INK = '#06301f';
const fmt = s => { s = Math.ceil(s); return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0'); };

// ── konturen: +z-långsidan (x växer), hörn, +x-gaveln, hörn, −z-långsidan, hörn, −x-gaveln, hörn ──
// Sedd utifrån löper s från vänster till höger, så text på bandet blir rättvänd.
function outline(arcN = 14) {
  const { L, W, R } = CUBE, a = L / 2 - R, b = W / 2 - R, q = Math.PI / 2 * R, pts = [];
  let s = 0;
  const line = (x0, z0, x1, z1, nx, nz, len) => { pts.push({ x: x0, z: z0, nx, nz, s }); s += len; pts.push({ x: x1, z: z1, nx, nz, s }); };
  const arc = (cx, cz, p0) => {
    for (let i = 1; i < arcN; i++) { const p = p0 + Math.PI / 2 * i / arcN, nx = Math.sin(p), nz = Math.cos(p); pts.push({ x: cx + nx * R, z: cz + nz * R, nx, nz, s: s + q * i / arcN }); }
    s += q;
  };
  line(-a, W / 2, a, W / 2, 0, 1, 2 * a); arc(a, b, 0);
  line(L / 2, b, L / 2, -b, 1, 0, 2 * b); arc(a, -b, Math.PI / 2);
  line(a, -W / 2, -a, -W / 2, 0, -1, 2 * a); arc(-a, -b, Math.PI);
  line(-L / 2, -b, -L / 2, b, -1, 0, 2 * b); arc(-a, b, Math.PI * 1.5);
  pts.push({ ...pts[0], s });                      // sluter varvet
  return { pts, P: s, a, b, q };
}
const O = outline();
export const PERIM = O.P;
// ytornas mitt och hörnens mitt längs s
const FACES = [
  { s: O.a, len: 2 * O.a, long: true }, { s: 2 * O.a + O.q + O.b, len: 2 * O.b, long: false },
  { s: 3 * O.a + 2 * O.q + 2 * O.b, len: 2 * O.a, long: true }, { s: 4 * O.a + 3 * O.q + 3 * O.b, len: 2 * O.b, long: false },
];
const CORNERS = [2 * O.a + O.q / 2, 2 * O.a + 1.5 * O.q + 2 * O.b, 4 * O.a + 2.5 * O.q + 2 * O.b, 4 * O.a + 3.5 * O.q + 4 * O.b];

// Remsa mellan två förskjutna kopior av konturen: (off0, y0) → (off1, y1). Framsidan pekar åt tangent × profil.
function strip(off0, y0, off1, y1, uv = false) {
  const pos = [], uvs = [], idx = [], n = O.pts.length;
  for (const p of O.pts) {
    pos.push(p.x + p.nx * off0, y0, p.z + p.nz * off0, p.x + p.nx * off1, y1, p.z + p.nz * off1);
    if (uv) uvs.push(p.s / O.P, 0, p.s / O.P, 1); else uvs.push(0, 0, 0, 0);
  }
  for (let i = 0; i < n - 1; i++) { const A = 2 * i, D = A + 1, B = A + 2, C = A + 3; idx.push(A, B, C, A, C, D); }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  g.setIndex(idx); g.computeVertexNormals();
  return g;
}
// Stång mellan två punkter.
function rod(a, b, r, seg = 5) {
  const d = new THREE.Vector3().subVectors(b, a), g = new THREE.CylinderGeometry(r, r, d.length(), seg, 1, false);
  g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.clone().normalize()));
  g.translate((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2);
  return g;
}

// ── bandets innehåll ────────────────────────────────────────────────────────
const CW = 4096, CH = Math.round(CW * CUBE.H / O.P / 4) * 4, PX = CW / O.P, PY = CH / CUBE.H;
// 16:9-rutorna: [bredd, höjd, underkant] i meter. Gavelrutan går en bit in på hörnens rundning.
const PANEL = { long: [4.96, 2.79, 0.58], end: [3.4, 1.9125, 1.0] };
const STRIP = { w: 2.2, h: 0.33, top: 0.09, inset: 0.12 };          // ställning/klocka uppe till vänster på varje yta

class Content {
  constructor() {
    this.canvas = document.createElement('canvas'); this.canvas.width = CW; this.canvas.height = CH;
    this.g = this.canvas.getContext('2d');
    this.texture = new THREE.CanvasTexture(this.canvas);
    this.texture.colorSpace = THREE.SRGBColorSpace; this.texture.wrapS = THREE.RepeatWrapping; this.texture.anisotropy = 8;
    this.clk = document.createElement('canvas'); this.clk.width = 640; this.clk.height = 96;
    this.clkTex = new THREE.CanvasTexture(this.clk);
    this.clkTex.colorSpace = THREE.SRGBColorSpace; this.clkTex.generateMipmaps = false; this.clkTex.minFilter = THREE.LinearFilter;
    this.base = this.background();
  }
  // x i meter längs bandet → px; y i meter från underkanten → px (canvasens y pekar nedåt)
  X(m) { return m * PX; } Y(m) { return CH - m * PY; }
  // ritar något kring s (meter) och en gång till förskjutet ett varv, så att skarven inte syns
  wrap(s, half, fn) { fn(this.X(s)); if (s - half < 0) fn(this.X(s + O.P)); if (s + half > O.P) fn(this.X(s - O.P)); }

  // grön botten med svagt lövmönster – ritas en gång och återanvänds
  background() {
    const c = document.createElement('canvas'); c.width = CW; c.height = CH;
    const g = c.getContext('2d');
    const gr = g.createLinearGradient(0, 0, 0, CH); gr.addColorStop(0, GREEN_D); gr.addColorStop(0.45, GREEN); gr.addColorStop(1, GREEN_D);
    g.fillStyle = gr; g.fillRect(0, 0, CW, CH);
    let seed = 7; const r = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    const leaf = (x, y, sz, rot, col) => {
      g.save(); g.translate(x, y); g.rotate(rot); g.fillStyle = col;
      g.beginPath(); g.moveTo(0, -sz); g.bezierCurveTo(sz * 0.85, -sz * 0.35, sz * 0.7, sz * 0.55, 0, sz); g.bezierCurveTo(-sz * 0.7, sz * 0.55, -sz * 0.85, -sz * 0.35, 0, -sz); g.fill();
      g.strokeStyle = 'rgba(0,0,0,0.10)'; g.lineWidth = Math.max(1, sz * 0.05); g.beginPath(); g.moveTo(0, -sz * 0.8); g.lineTo(0, sz * 0.95); g.stroke();
      g.restore();
    };
    for (let i = 0; i < 520; i++) {
      const x = r() * CW, y = r() * CH, sz = 18 + r() * 34, rot = r() * 6.28, col = r() < 0.5 ? 'rgba(255,255,255,0.035)' : 'rgba(0,0,0,0.07)';
      leaf(x, y, sz, rot, col); if (x < 60) leaf(x + CW, y, sz, rot, col); if (x > CW - 60) leaf(x - CW, y, sz, rot, col);
    }
    return c;
  }
  crest(s, yMid, size) {
    const g = this.g, px = size * PY, y = this.Y(yMid);
    this.wrap(s, size, x => {
      g.fillStyle = GREEN; g.beginPath(); g.ellipse(x, y, px * 0.56, px * 0.56, 0, 0, 6.2832); g.fill();      // bryter ränderna
      if (!assets.crest) return;
      g.save(); g.shadowColor = 'rgba(255,214,40,0.55)'; g.shadowBlur = px * 0.10;
      g.drawImage(assets.crest, x - px / 2, y - px / 2, px, px); g.restore();
    });
  }
  stripes(yMid) {
    const g = this.g; g.fillStyle = GOLD;
    g.fillRect(0, this.Y(yMid + 0.17), CW, 0.13 * PY); g.fillRect(0, this.Y(yMid - 0.02), CW, 0.08 * PY);
  }
  sponsors(yMid, h = 0.2) {
    const g = this.g, n = 16, step = O.P / n;
    g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = '#ffffff';
    for (let i = 0; i < n; i++) {
      const t = SPONSORS[(i * 3) % SPONSORS.length].t; let f = h * PY;
      g.font = `italic 700 ${f}px Barlow`; const w = g.measureText(t).width, max = step * PX * 0.84;
      if (w > max) { f *= max / w; g.font = `italic 700 ${f}px Barlow`; }
      g.fillText(t, this.X((i + 0.5) * step), this.Y(yMid));
    }
  }
  panelRect(f) { const [w, h, y0] = f.long ? PANEL.long : PANEL.end; return [f.s - w / 2, y0, w, h]; }

  // vilolägets grafik (som på fotona): grönt, två gula ränder, klubbmärket på varje yta, sponsorrad nertill
  idle() {
    const g = this.g; g.drawImage(this.base, 0, 0);
    this.stripes(CUBE.H * 0.56);
    for (const f of FACES) this.crest(f.s, CUBE.H * 0.56, f.long ? 1.72 : 1.5);
    this.sponsors(0.52, 0.21);
    this.texture.needsUpdate = true;
  }
  // under spel: samma band, men märket flyttar ut till hörnen och ytorna får var sin bildruta
  live() {
    const g = this.g; g.drawImage(this.base, 0, 0);
    this.stripes(CUBE.H * 0.52);
    for (const s of CORNERS) this.crest(s, CUBE.H * 0.52, 1.2);
    this.sponsors(0.27, 0.19);
    g.fillStyle = '#020403';
    for (const f of FACES) { const [x, y, w, h] = this.panelRect(f), m = 0.045; g.fillRect(this.X(x - m), this.Y(y + h + m), (w + 2 * m) * PX, (h + 2 * m) * PY); }
    this.texture.needsUpdate = true;
  }
  // målgrafik över hela bandet
  goal(scorer) {
    const g = this.g;
    g.fillStyle = GOLD; g.fillRect(0, 0, CW, CH);
    g.fillStyle = 'rgba(255,255,255,0.22)';
    const k = CW / 64; for (let i = -2; i < 66; i++) { const x = i * k; g.beginPath(); g.moveTo(x, CH); g.lineTo(x + CH * 0.6, 0); g.lineTo(x + CH * 0.6 + k * 0.42, 0); g.lineTo(x + k * 0.42, CH); g.fill(); }
    g.fillStyle = INK; g.fillRect(0, 0, CW, 0.2 * PY); g.fillRect(0, CH - 0.2 * PY, CW, 0.2 * PY);
    g.textAlign = 'center'; g.textBaseline = 'alphabetic';
    const name = scorer ? `${scorer.number} ${scorer.name}`.toUpperCase() : 'BJÖRKLÖVEN';
    for (const f of FACES) {
      const x = this.X(f.s), maxW = (f.len + (f.long ? 0.2 : 0.9)) * PX;
      let fs = (f.long ? 2.35 : 1.75) * PY; g.font = `700 ${fs}px Antonio`;
      const w = g.measureText('MÅL!').width; if (w > maxW) { fs *= maxW / w; g.font = `700 ${fs}px Antonio`; }
      const base = this.Y(f.long ? 1.0 : 1.12);
      g.fillStyle = INK; g.fillText('MÅL!', x, base);
      // målskytten på en grön platta under
      const bw = Math.min(maxW, (f.long ? 4.6 : 3.0) * PX), bh = 0.5 * PY, by = this.Y(0.84);
      g.fillStyle = INK; g.fillRect(x - bw / 2, by, bw, bh);
      let ns = 0.4 * PY; g.font = `700 ${ns}px Antonio`; const nw = g.measureText(name).width; if (nw > bw * 0.92) { ns *= bw * 0.92 / nw; g.font = `700 ${ns}px Antonio`; }
      g.fillStyle = GOLD; g.textBaseline = 'middle'; g.fillText(name, x, by + bh / 2 + ns * 0.04); g.textBaseline = 'alphabetic';
    }
    if (assets.crest) for (const s of CORNERS) { const px = 1.45 * PY, y = this.Y(CUBE.H / 2); this.wrap(s, 1, x => { g.fillStyle = INK; g.beginPath(); g.arc(x, y, px * 0.6, 0, 6.2832); g.fill(); g.drawImage(assets.crest, x - px / 2, y - px / 2, px, px); }); }
    this.texture.needsUpdate = true;
  }
  // ställning, period och klocka
  clock(home, away, period, clock) {
    const c = this.clk, g = c.getContext('2d'), W = c.width, H = c.height;
    g.fillStyle = '#04110c'; g.fillRect(0, 0, W, H);
    g.fillStyle = GOLD; g.fillRect(0, H - 6, W, 6);
    g.textBaseline = 'middle'; g.textAlign = 'center';
    if (assets.crest) g.drawImage(assets.crest, 8, 10, 72, 72);
    g.fillStyle = '#ffffff'; g.font = '700 58px Antonio';
    g.fillText('BJÖ', 128, 48); g.fillText('SKE', 322, 48);
    g.fillStyle = GOLD; g.font = '700 70px Antonio'; g.fillText(`${home}–${away}`, 225, 48);
    g.fillStyle = 'rgba(255,255,255,0.35)'; g.fillRect(376, 16, 3, 58);
    g.fillStyle = '#ffffff'; g.font = '700 50px Antonio'; g.fillText('P' + period, 420, 48);
    g.fillStyle = '#ffb000'; g.font = '700 70px Antonio'; g.fillText(clock, 545, 48);
    this.clkTex.needsUpdate = true;
  }
}

// ── LED-ytans material: oupplyst, läser bandet, klockremsan och sändningsbilden ──
function ledMaterial(content, black) {
  const panels = FACES.map(f => { const [x, y, w, h] = content.panelRect(f); return new THREE.Vector4(x / O.P, y / CUBE.H, (x + w) / O.P, (y + h) / CUBE.H); });
  const strips = FACES.map(f => { const x = f.s - f.len / 2 + STRIP.inset, y1 = CUBE.H - STRIP.top; return new THREE.Vector4(x / O.P, (y1 - STRIP.h) / CUBE.H, (x + STRIP.w) / O.P, y1 / CUBE.H); });
  return new THREE.ShaderMaterial({
    uniforms: {
      uMap: { value: content.texture }, uClk: { value: content.clkTex }, uFeed: { value: black },
      uPanel: { value: panels }, uStrip: { value: strips },
      uFeedMix: { value: 0 }, uClkMix: { value: 1 }, uGain: { value: 1.25 }, uHot: { value: 0.75 },
    },
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `
      uniform sampler2D uMap, uClk, uFeed; uniform vec4 uPanel[4], uStrip[4];
      uniform float uFeedMix, uClkMix, uGain, uHot; varying vec2 vUv;
      void main() {
        vec3 c = texture2D(uMap, vUv).rgb;
        for (int i = 0; i < 4; i++) {
          vec2 q = (vUv - uStrip[i].xy) / (uStrip[i].zw - uStrip[i].xy);
          float in1 = step(0.0, q.x) * step(q.x, 1.0) * step(0.0, q.y) * step(q.y, 1.0);
          c = mix(c, texture2D(uClk, q).rgb, in1 * uClkMix);
          vec2 p = (vUv - uPanel[i].xy) / (uPanel[i].zw - uPanel[i].xy);
          float in2 = step(0.0, p.x) * step(p.x, 1.0) * step(0.0, p.y) * step(p.y, 1.0);
          c = mix(c, min(texture2D(uFeed, p).rgb * 0.95, vec3(1.25)), in2 * uFeedMix);
        }
        // lysdioder: ljusa partier (gult, vitt) lyser lite extra så att de blommar svagt
        float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
        c *= uGain * (1.0 + uHot * smoothstep(0.42, 0.9, l));
        gl_FragColor = vec4(c, 1.0);
      }`,
  });
}

export function buildCube(world) {
  const { L, W, H, R, Y0 } = CUBE, Y1 = Y0 + H;
  const group = new THREE.Group(); group.name = 'mediakub'; world.scene.add(group);
  const content = new Content();
  const black = new THREE.DataTexture(new Uint8Array([0, 0, 0, 255]), 1, 1); black.needsUpdate = true;
  const mat = ledMaterial(content, black);

  // LED-bandet
  const band = new THREE.Mesh(strip(0, 0, 0, H, true), mat);
  band.position.y = Y0; band.matrixAutoUpdate = false; band.updateMatrix(); group.add(band);

  // stomme: ramar, insida, innertak, tross, lyft och vajrar
  const dark = new THREE.MeshLambertMaterial({ color: 0x08090a }), truss = new THREE.MeshLambertMaterial({ color: 0x565b60 });
  const B = new Batch(), bz = 0.07, lip = 0.03, inn = -0.18;
  const up = g => g.translate(0, Y0, 0);
  B.add(dark, up(strip(lip, -bz, lip, 0)), up(strip(inn, -bz, lip, -bz)), up(strip(lip, H, lip, H + bz)), up(strip(lip, H + bz, inn, H + bz)), up(strip(inn, H + bz, inn, -bz)));
  // innertak (syns underifrån) och lock (syns uppifrån)
  const sh = new THREE.Shape(), a = L / 2 + inn, b = W / 2 + inn, r = R + inn;
  sh.moveTo(-a + r, -b); sh.lineTo(a - r, -b); sh.absarc(a - r, -b + r, r, -Math.PI / 2, 0); sh.lineTo(a, b - r); sh.absarc(a - r, b - r, r, 0, Math.PI / 2);
  sh.lineTo(-a + r, b); sh.absarc(-a + r, b - r, r, Math.PI / 2, Math.PI); sh.lineTo(-a, -b + r); sh.absarc(-a + r, -b + r, r, Math.PI, Math.PI * 1.5);
  B.add(dark, new THREE.ShapeGeometry(sh, 6).rotateX(Math.PI / 2).translate(0, Y1 - 0.3, 0), new THREE.ShapeGeometry(sh, 6).rotateX(-Math.PI / 2).translate(0, Y1 - 0.28, 0));
  // tross: två ramar (nere och uppe) med stag emellan
  const tx = L / 2 - 0.55, tz = W / 2 - 0.55, yl = Y0 + 0.32, yu = Y1 - 0.75, t = 0.07;
  for (const y of [yl, yu]) for (const d of [-0.14, 0.14]) {
    for (const s of [-1, 1]) B.add(truss, box(tx * 2, t, t, 0, y + d, s * tz), box(t, t, tz * 2, s * tx, y + d, 0));
    for (const x of [-tx / 3, tx / 3]) B.add(truss, box(t, t, tz * 2, x, y + d, 0));
  }
  const V = (x, y, z) => new THREE.Vector3(x, y, z);
  for (const s of [-1, 1]) {
    const n = 8;
    for (let i = 0; i < n; i++) { const x0 = -tx + 2 * tx * i / n, x1 = x0 + 2 * tx / n, f = i % 2; B.add(truss, rod(V(x0, f ? yu : yl, s * tz), V(x1, f ? yl : yu, s * tz), 0.022, 4)); }
    for (let i = 0; i < 5; i++) { const z0 = -tz + 2 * tz * i / 5, z1 = z0 + 2 * tz / 5, f = i % 2; B.add(truss, rod(V(s * tx, f ? yu : yl, z0), V(s * tx, f ? yl : yu, z1), 0.022, 4)); }
    for (const z of [-1, 1]) B.add(truss, box(t, yu - yl, t, s * tx, (yl + yu) / 2, z * tz));
  }
  // små strålkastare på trossens undersida, riktade nedåt
  const lampGeo = [], lamps = [];
  for (const s of [-1, 1]) { for (const x of [-2.7, -0.9, 0.9, 2.7]) lamps.push([x, s * tz]); lamps.push([s * tx, 0]); }
  for (const [x, z] of lamps) {
    B.add(truss, cyl(0.085, 0.2, x, yl - 0.27, z, 'y', 8));
    lampGeo.push(new THREE.CircleGeometry(0.07, 10).rotateX(Math.PI / 2).translate(x, yl - 0.375, z));
  }
  const lampMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(4.2, 4.0, 3.5), toneMapped: false });
  B.add(lampMat, lampGeo);
  // upphängning: två stålbalkar under limträbågarna, fyra lyftblock, två vajrar i V från varje block
  const hz = 1.35, hy = roofY(hz) - BEAM - 0.08, arches = world.arena && world.arena.arches ? world.arena.arches : [-7.6, -1.6, 4.4];
  const near = arches.filter(x => Math.abs(x) < 9), bx0 = Math.min(...near, -3.2), bx1 = Math.max(...near, 3.2);
  for (const s of [-1, 1]) {
    B.add(truss, box(bx1 - bx0, 0.16, 0.12, (bx0 + bx1) / 2, hy, s * hz));
    for (const hx of [-2.5, 2.5]) {
      B.add(truss, box(0.22, 0.42, 0.22, hx, hy - 0.3, s * hz));
      const top = V(hx, hy - 0.5, s * hz);
      for (const dx of [-1.25, 1.25]) B.add(truss, rod(top, V(hx + dx, Y1 + bz, s * (W / 2 - 0.1)), 0.014, 4));
    }
  }
  B.build(group);

  // ── läge och uppdatering ──
  const st = { mode: '', hold: null, goalT: 0, home: null, key: '', feedMix: 0 };
  const GOAL_TIME = 7;
  const paint = (mode, game) => {
    if (mode === st.mode) return; st.mode = mode;
    if (mode === 'goal') content.goal(game && game.scorer); else if (mode === 'live') content.live(); else content.idle();
  };
  content.clock(0, 0, 1, '20:00'); paint('idle');

  function update(t, dt) {
    const game = world.show && world.show.game, fx = world.show && world.show.fx;
    if (game) {
      const home = game.score[0];
      if (st.home !== null && home > st.home) { st.goalT = GOAL_TIME; st.mode = ''; }      // Björklöven har gjort mål
      st.home = home;
      const key = `${game.score[0]}|${game.score[1]}|${game.period}|${fmt(game.clock)}`;
      if (key !== st.key) { st.key = key; content.clock(game.score[0], game.score[1], game.period, fmt(game.clock)); }
    }
    st.goalT = Math.max(0, st.goalT - dt);
    const mode = st.hold || (st.goalT > 0 ? 'goal' : game && game.phase !== 'idle' ? 'live' : 'idle');
    paint(mode, game);
    const u = mat.uniforms, k = dt > 0 ? 1 - Math.exp(-dt * 6) : 1;
    st.feedMix += ((mode === 'live' ? 1 : 0) - st.feedMix) * k;
    u.uFeedMix.value = st.feedMix; u.uClkMix.value = mode === 'goal' ? 0 : 1;
    // målgrafiken blinkar de första sekunderna
    const flash = mode === 'goal' && st.goalT > GOAL_TIME - 2.4 ? 0.82 + 0.3 * Math.max(0, Math.sin(t * 16)) : 1;
    u.uGain.value = (mode === 'goal' ? 1.0 : 1.25) * flash; u.uHot.value = mode === 'goal' ? 0.12 : 0.75;      // den gula målgrafiken ska inte bränna ut
    const dim = fx ? 1 - 0.8 * (fx.dim || 0) : 1; lampMat.color.setRGB(4.2 * dim, 4.0 * dim, 3.5 * dim);
  }
  return {
    group, band, mat, content, update, dims: CUBE,
    setFeed(tex) { mat.uniforms.uFeed.value = tex || black; },
    hold(mode) { st.hold = mode || null; },          // 'idle' | 'live' | 'goal' låser läget (för bilder); null släpper
    get mode() { return st.mode; },
  };
}
