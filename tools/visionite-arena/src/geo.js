// Mått och geometrihjälp. Allt i meter. x längs rinken, z tvärs, y upp, isen på y = 0.
// Huvudkameran står på +z-sidan, spelarbåsen på −z. Björklöven försvarar −x (Green Devils-gaveln).
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

export const RL = 60, RW = 30, RC = 8.5;       // rink, hörnradie
export const GOAL_X = 26, BLUE_X = 7.14;
export const BOARD_H = 1.07;
export const SX = RL - 2 * RC, SZ = RW - 2 * RC, ARC = Math.PI / 2 * RC;
export const PERIM = 2 * SX + 2 * SZ + 4 * ARC;

// Landmärken längs sargen (s i meter, medurs sett uppifrån från −x/+z-hörnets slut).
export const S = {
  sideP: [0, SX],                               // +z-långsidan, x = −21.5 + s
  c1: [SX, SX + ARC],
  endP: [SX + ARC, SX + ARC + SZ],              // +x-gaveln
  c2: [SX + ARC + SZ, SX + 2 * ARC + SZ],
  sideN: [SX + 2 * ARC + SZ, 2 * SX + 2 * ARC + SZ],   // −z-långsidan, x = 21.5 − (s − start)
  c3: [2 * SX + 2 * ARC + SZ, 2 * SX + 3 * ARC + SZ],
  endN: [2 * SX + 3 * ARC + SZ, 2 * SX + 3 * ARC + 2 * SZ],  // −x-gaveln
  c4: [2 * SX + 3 * ARC + 2 * SZ, PERIM],
};
export const sAtSideP = x => x + SX / 2;                 // s för ett x på +z-sidan
export const sAtSideN = x => S.sideN[0] + (SX / 2 - x);  // s för ett x på −z-sidan

// Hörnradien d meter utanför sargen: sargen och glaset följer rinkens runda hörn,
// läktarna rätas ut till husets raka form med nästan fyrkantiga hörn.
export const cornerR = d => d <= 0.6 ? RC + d : Math.max(1.2, RC + d - 3.0 * (d - 0.6));

// Punkt på konturen vid s (meter längs sargen), förskjuten d meter utåt.
// Raksträckorna behåller sitt x/z (trappor blir vinkelräta); hörnets s-intervall
// täcker förlängd raksträcka + båge + förlängd raksträcka.
export function pt(s, d = 0) {
  s = ((s % PERIM) + PERIM) % PERIM;
  const R = cornerR(d), e = RC + d - R;
  let acc = 0;
  for (let k = 0; k < 4; k++) {
    const len = k % 2 === 0 ? SX : SZ;
    const phi = k * Math.PI / 2;
    const nx = Math.sin(phi), nz = Math.cos(phi), tx = Math.cos(phi), tz = -Math.sin(phi);
    const half = k % 2 === 0 ? RW / 2 : RL / 2;
    if (s <= acc + len) {
      const u = s - acc - len / 2;
      return { x: nx * (half + d) + tx * u, z: nz * (half + d) + tz * u, nx, nz, tx, tz, phi, arc: false };
    }
    acc += len;
    if (s <= acc + ARC) {
      const total = 2 * e + R * Math.PI / 2, w = (s - acc) / ARC * total;
      const ex = nx * (half + d) + tx * len / 2, ez = nz * (half + d) + tz * len / 2;      // raksträckans slut
      if (w < e) return { x: ex + tx * w, z: ez + tz * w, nx, nz, tx, tz, phi, arc: true };
      const cx = ex + tx * e - nx * R, cz = ez + tz * e - nz * R;
      if (w <= e + R * Math.PI / 2) {
        const p = phi + (w - e) / R, ax = Math.sin(p), az = Math.cos(p);
        return { x: cx + ax * R, z: cz + az * R, nx: ax, nz: az, tx: Math.cos(p), tz: -Math.sin(p), phi: p, arc: true };
      }
      const p2 = phi + Math.PI / 2, n2x = Math.sin(p2), n2z = Math.cos(p2), t2x = Math.cos(p2), t2z = -Math.sin(p2), w2 = w - e - R * Math.PI / 2;
      return { x: cx + n2x * R + t2x * w2, z: cz + n2z * R + t2z * w2, nx: n2x, nz: n2z, tx: t2x, tz: t2z, phi: p2, arc: true };
    }
    acc += ARC;
  }
  return pt(0, d);
}
// Hur många meter konturen d meter ut rör sig per meter s.
export function stretch(s, d) { const a = pt(s - 0.05, d), b = pt(s + 0.05, d); return Math.hypot(b.x - a.x, b.z - a.z) / 0.1; }

// Provpunkter i s för ett intervall: segmentgränser + tät delning i bågarna.
export function samples(s0, s1, arcStep = ARC / 40, lineStep = 1e9) {
  const out = new Set([s0, s1]);
  const base = Math.floor(s0 / PERIM) * PERIM;
  for (let lap = base; lap <= s1; lap += PERIM) {
    let acc = lap;
    for (let k = 0; k < 4; k++) {
      const len = k % 2 === 0 ? SX : SZ;
      for (let u = 0; u <= len + 1e-6; u += Math.min(lineStep, len)) out.add(acc + Math.min(u, len));
      out.add(acc + len);
      acc += len;
      const n = Math.ceil(ARC / arcStep);
      for (let i = 0; i <= n; i++) out.add(acc + ARC * i / n);
      acc += ARC;
    }
  }
  return [...out].filter(v => v >= s0 - 1e-6 && v <= s1 + 1e-6).sort((a, b) => a - b)
    .filter((v, i, a) => i === 0 || v - a[i - 1] > 1e-4);
}

// Sveper en profil [[d, y], …] längs konturen mellan s0 och s1.
// Varje profilsegment får egna hörn (hårda kanter). uv: u = s·uScale (+uOff), v = 0..1 per segment
// eller löpande meter om vMeters.
export function sweep(profile, s0 = 0, s1 = PERIM, o = {}) {
  const { uScale = 1, uOff = 0, vMeters = false, flip = false, arcStep, lineStep, vRange } = o;
  const ss = samples(s0, s1, arcStep, lineStep);
  const pos = [], nor = [], uv = [], idx = [];
  let vAcc = 0;
  for (let j = 0; j < profile.length - 1; j++) {
    const [d0, y0] = profile[j], [d1, y1] = profile[j + 1];
    const dd = d1 - d0, dy = y1 - y0, L = Math.hypot(dd, dy) || 1;
    let nd = -dy / L, ny = dd / L;
    if (flip) { nd = -nd; ny = -ny; }
    const v0 = vRange ? vRange[0] : (vMeters ? vAcc : 0), v1 = vRange ? vRange[1] : (vMeters ? vAcc + L : 1);
    vAcc += L;
    const start = pos.length / 3;
    for (const s of ss) {
      const a = pt(s, d0), b = pt(s, d1);
      pos.push(a.x, y0, a.z, b.x, y1, b.z);
      nor.push(nd * a.nx, ny, nd * a.nz, nd * a.nx, ny, nd * a.nz);
      const u = s * uScale + uOff;
      uv.push(u, v0, u, v1);
    }
    for (let i = 0; i < ss.length - 1; i++) {
      const A = start + 2 * i, B = A + 1, C = A + 3, D = A + 2;
      // välj lindning efter den avsedda normalen
      const ax = pos[3 * A], ay = pos[3 * A + 1], az = pos[3 * A + 2];
      const e1 = [pos[3 * D] - ax, pos[3 * D + 1] - ay, pos[3 * D + 2] - az];
      const e2 = [pos[3 * B] - ax, pos[3 * B + 1] - ay, pos[3 * B + 2] - az];
      const cx = e1[1] * e2[2] - e1[2] * e2[1], cy = e1[2] * e2[0] - e1[0] * e2[2], cz = e1[0] * e2[1] - e1[1] * e2[0];
      const dot = cx * nor[3 * A] + cy * nor[3 * A + 1] + cz * nor[3 * A + 2];
      if (dot >= 0) idx.push(A, D, B, B, D, C); else idx.push(A, B, D, B, C, D);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  return g;
}

// Låda med centrum (x, y, z), vriden ry kring y.
export function box(w, h, d, x = 0, y = 0, z = 0, ry = 0, rx = 0, rz = 0) {
  const g = new THREE.BoxGeometry(w, h, d);
  if (rx || rz) g.applyMatrix4(new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(rx, 0, rz)));
  if (ry) g.rotateY(ry);
  g.translate(x, y, z);
  return g;
}

export function cyl(r, len, x, y, z, axis = 'y', seg = 10, r2 = r) {
  const g = new THREE.CylinderGeometry(r2, r, len, seg, 1, false);
  if (axis === 'x') g.rotateZ(Math.PI / 2);
  if (axis === 'z') g.rotateX(Math.PI / 2);
  g.translate(x, y, z);
  return g;
}

// Samlar geometri per material och slår ihop till ett nät per material.
export class Batch {
  constructor() { this.map = new Map(); }
  add(mat, ...geoms) {
    if (!this.map.has(mat)) this.map.set(mat, []);
    for (const g of geoms.flat()) if (g) this.map.get(mat).push(g.index ? g.toNonIndexed() : g);
    return this;
  }
  build(parent, opts = {}) {
    const out = [];
    for (const [mat, geoms] of this.map) {
      if (!geoms.length) continue;
      for (const g of geoms) for (const k of Object.keys(g.attributes)) if (!['position', 'normal', 'uv'].includes(k)) g.deleteAttribute(k);
      const m = new THREE.Mesh(mergeGeometries(geoms, false), mat);
      m.matrixAutoUpdate = false;
      Object.assign(m, opts);
      parent.add(m);
      out.push(m);
      geoms.forEach(g => g.dispose());
    }
    this.map.clear();
    return out;
  }
}

export const lerp = (a, b, t) => a + (b - a) * t;
export const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
export const smooth = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
export function rng(seed) {
  let s = seed >>> 0;
  return () => { s |= 0; s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
}

// Avstånd från (x, z) till sargens insida; negativt innanför. Returnerar även utåtnormalen.
export function rinkSdf(x, z) {
  const hx = RL / 2 - RC, hz = RW / 2 - RC;
  const qx = Math.abs(x) - hx, qz = Math.abs(z) - hz;
  const ox = Math.max(qx, 0), oz = Math.max(qz, 0);
  const outside = Math.hypot(ox, oz);
  const d = outside + Math.min(Math.max(qx, qz), 0) - RC;
  let nx, nz;
  if (qx > 0 && qz > 0) { nx = ox / (outside || 1) * Math.sign(x); nz = oz / (outside || 1) * Math.sign(z); }
  else if (qx > qz) { nx = Math.sign(x); nz = 0; } else { nx = 0; nz = Math.sign(z); }
  return { d, nx, nz };
}
