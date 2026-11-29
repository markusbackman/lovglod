// Figurens kropp: ett enda skinnat nät per figur i stället för tjugo lösa delar.
// Allt byggs i viloläget (rak i ryggen, armarna rakt ner, klubban stående framför), med varje ben
// i sin led och utan vridning. Varje del följer ett ben; över lederna tonar två ben över i varandra.
// Modellen tittar mot +z, vänster sida är +x. Mått i meter för en 185 cm lång spelare.
import * as THREE from 'three';
import { JR, KR, JW, JH, KW, KH } from './textures.js';
import { clamp, lerp, smooth } from './geo.js';

const TAU = Math.PI * 2;
// ── mått ──
export const D = {
  ANKLE: 0.115, SHIN: 0.43, THIGH: 0.46, HIPX: 0.095, HIPY: 1.005,
  WAIST: 0.12, CHEST: 0.20, NECKB: 0.24, NECK: 0.075, SHOX: 0.215, SHOY: 0.19,
  UARM: 0.32, FARM: 0.285, GRIPY: 0.085, GRIPZ: 0.043,           // greppets mitt i handens ram: (0, −GRIPY, −GRIPZ)
  STICK: 1.50, LIE: 45 * Math.PI / 180, GSTICK: 1.42, GLIE: 62 * Math.PI / 180,
};
// ── ben ── (L = vänster = +x)
export const B = { pelvis: 0, waist: 1, chest: 2, neck: 3, head: 4, uarmL: 5, uarmR: 6, farmL: 7, farmR: 8, handL: 9, handR: 10,
  thighL: 11, thighR: 12, shinL: 13, shinR: 14, footL: 15, footR: 16, hem: 17, stickU: 18, stickL: 19, bladeA: 20, bladeB: 21, padL: 22, padR: 23 };
export const NB = 24;
const Y = D.HIPY, YS = Y + D.WAIST + D.CHEST + D.SHOY, YK = Y - D.THIGH, YN = Y + D.WAIST + D.CHEST + D.NECKB, YH = YN + D.NECK;
const STK = [0, 0, 1.0];                    // klubbans häl i viloläget
export function bindPose(sx = D.SHOX) {
  const p = new Array(NB);
  p[B.pelvis] = [0, Y, 0]; p[B.waist] = [0, Y + D.WAIST, 0]; p[B.chest] = [0, Y + D.WAIST + D.CHEST, 0]; p[B.neck] = [0, YN, 0]; p[B.head] = [0, YH, 0];
  p[B.uarmL] = [sx, YS, 0]; p[B.uarmR] = [-sx, YS, 0]; p[B.farmL] = [sx, YS - D.UARM, 0]; p[B.farmR] = [-sx, YS - D.UARM, 0];
  p[B.handL] = [sx, YS - D.UARM - D.FARM, 0]; p[B.handR] = [-sx, YS - D.UARM - D.FARM, 0];
  p[B.thighL] = [D.HIPX, Y, 0]; p[B.thighR] = [-D.HIPX, Y, 0]; p[B.shinL] = [D.HIPX, YK, 0]; p[B.shinR] = [-D.HIPX, YK, 0];
  p[B.footL] = [D.HIPX, D.ANKLE, 0]; p[B.footR] = [-D.HIPX, D.ANKLE, 0]; p[B.hem] = [0, Y, 0];
  p[B.stickU] = [STK[0], 0.775, STK[2]]; p[B.stickL] = STK.slice(); p[B.bladeA] = STK.slice(); p[B.bladeB] = STK.slice();
  p[B.padL] = [D.HIPX, YK, 0]; p[B.padR] = [-D.HIPX, YK, 0];
  return p.map(a => new THREE.Vector3(...a));
}

// ── byggklossar ──
// Loft: ringar [y, rx, rz, oz, n, ox] längs y. n är superellipsens exponent (2 = ellips, 3.5 = kantig).
function loft(rings, seg = 16, o = {}) {
  const a0 = o.a0 || 0, n = rings.length, y0 = rings[0][0], y1 = rings[n - 1][0], asc = y1 > y0;
  const vOf = o.v || (y => (y - y0) / ((y1 - y0) || 1));
  const pos = [], uv = [], idx = [];
  for (const [y, rx, rz, oz = 0, e = 2, ox = 0] of rings) for (let i = 0; i <= seg; i++) {
    const a = a0 + i / seg * TAU, c = Math.cos(a), s = Math.sin(a), k = 2 / e;
    pos.push(ox + Math.sign(c) * Math.abs(c) ** k * rx, y, oz + Math.sign(s) * Math.abs(s) ** k * rz);
    uv.push(1 - i / seg, vOf(y));
  }
  const out = asc !== !!o.flip;
  for (let j = 0; j < n - 1; j++) for (let i = 0; i < seg; i++) {
    const a = j * (seg + 1) + i, b = a + seg + 1;
    if (out) idx.push(a, b, a + 1, a + 1, b, b + 1); else idx.push(a, a + 1, b, a + 1, b + 1, b);
  }
  const cap = (j, top) => {
    const [y, , , oz = 0, , ox = 0] = rings[j], c = pos.length / 3, b = j * (seg + 1);
    pos.push(ox, y, oz); uv.push(0.5, vOf(y));
    for (let i = 0; i < seg; i++) { if (top) idx.push(c, b + i + 1, b + i); else idx.push(c, b + i, b + i + 1); }
  };
  if (o.capEnd) cap(n - 1, asc !== !!o.flip);
  if (o.capStart) cap(0, asc === !!o.flip);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx); g.computeVertexNormals();
  const N = g.attributes.normal;                   // sömmen: samma normal på båda sidor
  for (let j = 0; j < n; j++) {
    const a = j * (seg + 1), b = a + seg, x = N.getX(a) + N.getX(b), y = N.getY(a) + N.getY(b), z = N.getZ(a) + N.getZ(b), l = Math.hypot(x, y, z) || 1;
    N.setXYZ(a, x / l, y / l, z / l); N.setXYZ(b, x / l, y / l, z / l);
  }
  return g;
}
// Fler ringar emellan (Catmull–Rom) så profilen blir rund.
function refine(rings, k = 2) {
  const out = [], n = rings.length, get = (j, c) => rings[clamp(j, 0, n - 1)][c] ?? (c === 4 ? 2 : 0);
  for (let j = 0; j < n - 1; j++) for (let m = 0; m < k; m++) {
    const t = m / k, r = [];
    for (let c = 0; c < 6; c++) {
      const p0 = get(j - 1, c), p1 = get(j, c), p2 = get(j + 1, c), p3 = get(j + 2, c);
      r.push(c === 0 ? lerp(p1, p2, t) : 0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t * t * t));
    }
    out.push(r);
  }
  out.push([0, 1, 2, 3, 4, 5].map(c => get(n - 1, c)));
  return out;
}
// Rör längs en bana. ref = ungefärlig sidoriktning som hålls fast så röret inte vrider sig.
const _t = new THREE.Vector3(), _x = new THREE.Vector3(), _y = new THREE.Vector3();
function tube(pts, rad, sides = 4, ref = [1, 0, 0], sx = 1) {
  const n = pts.length, pos = [], uv = [], idx = [], P = pts.map(p => new THREE.Vector3(...p));
  for (let j = 0; j < n; j++) {
    _t.subVectors(P[Math.min(j + 1, n - 1)], P[Math.max(j - 1, 0)]).normalize();
    _x.set(...ref); _x.addScaledVector(_t, -_x.dot(_t)).normalize(); _y.crossVectors(_t, _x);
    const r = Array.isArray(rad) ? rad[j] : rad;
    for (let i = 0; i <= sides; i++) {
      const a = i / sides * TAU + Math.PI / sides, c = Math.cos(a) * r * sx, s = Math.sin(a) * r;
      pos.push(P[j].x + _x.x * c + _y.x * s, P[j].y + _x.y * c + _y.y * s, P[j].z + _x.z * c + _y.z * s); uv.push(i / sides, j / (n - 1));
    }
  }
  for (let j = 0; j < n - 1; j++) for (let i = 0; i < sides; i++) { const a = j * (sides + 1) + i, b = a + sides + 1; idx.push(a, a + 1, b, a + 1, b + 1, b); }
  for (const [j, e] of [[0, 0], [n - 1, 1]]) {
    const c = pos.length / 3, b = j * (sides + 1); pos.push(P[j].x, P[j].y, P[j].z); uv.push(0.5, e);
    for (let i = 0; i < sides; i++) { if (e) idx.push(c, b + i, b + i + 1); else idx.push(c, b + i + 1, b + i); }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx); g.computeVertexNormals();
  return g;
}
// Remsa mellan två kantlinjer (egna hörn, så kanterna blir skarpa). uv: u längs, v tvärs.
function strip(A, Bp, flip = false) {
  const n = A.length, pos = [], uv = [], idx = [];
  for (let k = 0; k < n; k++) { pos.push(...A[k], ...Bp[k]); uv.push(k / (n - 1), 0, k / (n - 1), 1); }
  for (let k = 0; k < n - 1; k++) { const a = 2 * k, b = a + 1, c = a + 2, d = a + 3; if (flip) idx.push(a, c, b, b, c, d); else idx.push(a, b, c, b, d, c); }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx); g.computeVertexNormals();
  return g;
}
const box = (w, h, d, x = 0, y = 0, z = 0, rx = 0) => { const g = new THREE.BoxGeometry(w, h, d); if (rx) g.rotateX(rx); g.translate(x, y, z); return g; };
const ball = (rx, ry, rz, x, y, z, ws = 10, hs = 6) => { const g = new THREE.SphereGeometry(1, ws, hs); g.scale(rx, ry, rz); g.translate(x, y, z); return g; };

// ── vikter: [ben0, vikt0, ben1, vikt1] ──
const W4 = [0, 1, 0, 0];
const mix = (b0, b1, t) => { t = clamp(t, 0, 1); W4[0] = b0; W4[1] = 1 - t; W4[2] = b1; W4[3] = t; return W4; };

class Build {
  constructor() { this.grp = [0, 1].map(() => ({ pos: [], nor: [], uv: [], col: [], si: [], sw: [], idx: [] })); }
  // grp 0 = tröjatlasen, 1 = lagatlasen. R: ruta [x, y, b, h] som delens egna uv läggs i (små rutor är enfärgade),
  // eller en funktion (x, y, z, u, v) → [px, py]. w: ben eller funktion (x, y, z) → vikter. ao: tal eller funktion.
  add(geo, grp, R, w, ao = 1) {
    const G = this.grp[grp], P = geo.attributes.position, N = geo.attributes.normal, U = geo.attributes.uv, base = G.pos.length / 3;
    const TW = grp ? KW : JW, TH = grp ? KH : JH, fn = typeof R === 'function', flat = !fn && R[2] <= 48;
    for (let i = 0; i < P.count; i++) {
      const x = P.getX(i), y = P.getY(i), z = P.getZ(i);
      G.pos.push(x, y, z); G.nor.push(N.getX(i), N.getY(i), N.getZ(i));
      let px, py;
      if (fn) [px, py] = R(x, y, z, U ? U.getX(i) : 0, U ? U.getY(i) : 0);
      else if (flat) { px = R[0] + R[2] / 2; py = R[1] + R[3] / 2; }
      else { const m = R[2] >= TW ? 0 : 6; px = R[0] + m + clamp(U.getX(i), 0.004, 0.996) * (R[2] - 2 * m); py = R[1] + 3 + (1 - clamp(U.getY(i), 0, 1)) * (R[3] - 6); }      // lite marginal mot grannrutorna
      G.uv.push(px / TW, 1 - py / TH);
      const W = typeof w === 'function' ? w(x, y, z) : mix(w, w, 0);
      G.si.push(W[0], W[2], 0, 0); G.sw.push(W[1], W[3], 0, 0);
      const a = typeof ao === 'function' ? ao(x, y, z) : ao; G.col.push(a, a, a);
    }
    const I = geo.index;
    if (I) for (let i = 0; i < I.count; i++) G.idx.push(base + I.getX(i)); else for (let i = 0; i < P.count; i++) G.idx.push(base + i);
    geo.dispose();
    return this;
  }
  finish() {
    const [a, b] = this.grp, na = a.pos.length / 3, g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(a.pos.concat(b.pos), 3));
    g.setAttribute('normal', new THREE.Float32BufferAttribute(a.nor.concat(b.nor), 3));
    g.setAttribute('uv', new THREE.Float32BufferAttribute(a.uv.concat(b.uv), 2));
    g.setAttribute('color', new THREE.Float32BufferAttribute(a.col.concat(b.col), 3));
    g.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(a.si.concat(b.si), 4));
    g.setAttribute('skinWeight', new THREE.Float32BufferAttribute(a.sw.concat(b.sw), 4));
    g.setIndex(a.idx.concat(b.idx.map(i => i + na)));
    g.addGroup(0, a.idx.length, 0); g.addGroup(a.idx.length, b.idx.length, 1);
    g.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 0.95, 0.3), 2.6);      // rymmer alla poser, även klubban i luften
    g.userData.tris = (a.idx.length + b.idx.length) / 3;
    return g;
  }
}

// Hjälmskalets yta. a = vinkel runt (π/2 = pannan), t = 0 vid kanten, 1 på hjässan. Relativt huvudleden.
const rimY = sa => 0.085 + 0.088 * smooth(0.30, 0.85, sa) - 0.018 * smooth(0.2, 0.9, -sa);
function shell(a, t, k = 1, out = []) {
  const ca = Math.cos(a), sa = Math.sin(a), q = (rimY(sa) - 0.13) / 0.132;
  const pE = Math.asin(clamp(Math.sign(q) * Math.abs(q) ** 1.25, -1, 1)), p = pE + (Math.PI / 2 - pE) * t;
  const cp = Math.max(Math.cos(p), 0) ** 0.8, sp = Math.sign(Math.sin(p)) * Math.abs(Math.sin(p)) ** 0.8;
  out[0] = 0.103 * ca * cp * k; out[1] = 0.13 + 0.132 * sp; out[2] = -0.012 + 0.138 * sa * cp * k;
  return out;
}

// kind: 'skater' | 'goalieL' | 'goalieR' | 'ref' | 'line'
export function buildBody(kind) {
  const goalie = kind.startsWith('goalie'), off = kind === 'ref' || kind === 'line', gh = kind === 'goalieR' ? -1 : 1;
  const b = new Build();
  const wT = goalie ? 1.17 : off ? 0.90 : 1, dT = goalie ? 1.12 : off ? 0.90 : 1, wA = goalie ? 1.3 : off ? 0.78 : 1, wP = goalie ? 1.16 : 1;
  const SX = goalie ? 0.265 : off ? 0.205 : D.SHOX;
  const at = (g, x, y, z) => g.translate(x, y, z);

  // ── tröjan ──
  const hemY = off ? -0.07 : -0.125;
  const T = [[hemY, .272, .190, -.010, 2.5], [-0.05, .266, .185, -.008, 2.5], [0.04, .252, .172, -.004, 2.4], [0.12, .238, .158, 0, 2.3], [0.20, .236, .155, .005, 2.2], [0.28, .250, .160, .010, 2.2], [0.40, .275, .165, .015, 2.4], [0.49, .290, .150, .008, 3.5]]
    .map(r => [r[0] + Y, r[1] * wT, r[2] * dT, r[3], r[4]]);
  if (off) { T[0][1] *= 0.86; T[0][2] *= 0.86; T[1][0] = Y - 0.02; }           // domarskjortans resår sitter åt
  const wTorso = (x, y) => { const h = y - Y; return h < -0.02 ? mix(B.hem, B.pelvis, (h - hemY - 0.015) / 0.09) : h < 0.18 ? mix(B.pelvis, B.waist, (h - 0.05) / 0.11) : mix(B.waist, B.chest, (h - 0.25) / 0.12); };
  b.add(loft(refine(T), 24, { v: y => (y - Y - hemY) / (0.49 - hemY) }), 0, JR.torso, wTorso,
    (x, y) => { const h = y - Y; return h < hemY + 0.03 ? 0.82 : (Math.abs(x) > 0.22 * wT && h > 0.22 && h < 0.44) ? 0.78 : 1; });
  // nederkantens insida, så man inte ser rakt igenom
  b.add(loft([[Y + hemY, T[0][1], T[0][2], -.010, 2.5], [Y + hemY + 0.006, T[0][1] - 0.016, T[0][2] - 0.016, -.010, 2.5], [Y + hemY + 0.07, T[0][1] - 0.024, T[0][2] - 0.024, -.008, 2.5], [Y + hemY + 0.075, 0.15, 0.10, -.008, 2.5]], 24, { flip: true, v: () => 0.012 }), 0, JR.torso, wTorso, 0.4);
  // oket: från axelhyllan upp till kragen, texturen lagd rakt uppifrån
  const yokeUV = (x, y, z) => [JR.yoke[0] + (0.5 - x / 0.80) * JR.yoke[2], JR.yoke[1] + (0.5 - z / 0.44) * JR.yoke[3]];
  const YK2 = [[0.49, .290, .150, .008, 3.5], [0.515, .284, .145, .006, 3.2], [0.535, .262, .130, .004, 2.8], [0.565, .120, .105, 0, 2], [0.60, .085, .090, 0, 2]].map(r => [r[0] + Y, r[1] * (r[1] > 0.2 ? wT : 1), r[2] * (r[1] > 0.2 ? dT : 1), r[3], r[4]]);
  b.add(loft(YK2, 24), 0, yokeUV, B.chest, (x, y) => y - Y > 0.59 ? 0.75 : 1);
  b.add(loft([[Y + 0.60, .085, .090], [Y + 0.585, .066, .070]], 24, { flip: true }), 0, yokeUV, B.chest, 0.35);
  for (const s of [1, -1]) {
    // axelkåpa: 60 % bröst, 40 % överarm
    const cap = off ? ball(0.052, 0.045, 0.085, s * 0.232, Y + 0.478, 0.004) : ball(0.082 * Math.min(wA, 1.2), 0.054, 0.108 * dT, s * 0.250 * wT, Y + 0.488, 0.006);      // flack kåpa som går över i ärmen
    b.add(cap, 0, yokeUV, () => mix(B.chest, s > 0 ? B.uarmL : B.uarmR, 0.4));
    // ärm: överkanten vid axeln, numret på utsidan, armbågsskyddets bula bakåt
    const ua = s > 0 ? B.uarmL : B.uarmR, fa = s > 0 ? B.farmL : B.farmR;
    // (överarmen smalnar jämnt från axeln, armbågsskyddet är ärmens tjockaste ställe nedanför axeln, underarmen är fyllig ner till handskens krage)
    const U = D.UARM, F = D.FARM, AL = U + F - 0.015;
    const SL = [[0.02, .078], [-0.05, .083], [-0.14, .079], [-(U - 0.09), .074], [-(U - 0.035), .079, -.012], [-U, .083, -.020], [-(U + 0.04), .078, -.012], [-(U + 0.10), .070], [-(U + 0.19), .065], [-AL, .060]]
      .map(([dy, r, oz = 0]) => [YS + dy, r * wA, r * wA, oz, 2, s * SX]);
    b.add(loft(SL, 12, { a0: s > 0 ? Math.PI : 0, v: y => 1 - (YS + 0.02 - y) / (AL + 0.02) }), 0, JR.sleeve,
      (x, y) => mix(ua, fa, (YS - y - (U - 0.08)) / 0.16), (x, y) => YS - y > AL - 0.025 ? 0.7 : (YS - y < 0.14 && x * s < SX) ? 0.75 : 1);
  }

  // ── byxor ──
  if (!off) {
    const PB = [[-0.155, .11, .09, -.012, 2.4], [-0.11, .225, .155, -.014, 2.6], [-0.03, .250, .170, -.014, 2.6], [0.06, .226, .150, -.006, 2.3], [0.11, .195, .130, 0, 2.2]].map(r => [r[0] + Y, r[1] * wP, r[2] * (goalie ? 1.08 : 1), r[3], r[4]]);
    b.add(loft(refine(PB), 20, { capStart: true, capEnd: true }), 1, KR.pants, B.pelvis, (x, y) => y - Y < -0.10 ? 0.7 : 1);
    for (const s of [1, -1]) {
      const th = s > 0 ? B.thighL : B.thighR, cx = s * 0.103 * wP;
      const LG = [[-0.04, .124, .108], [-0.12, .130, .112], [-0.24, .130, .112], [-0.34, .132, .112], [-0.405, .138, .114]].map(r => [r[0] + Y, r[1] * wP, r[2] * wP, 0, 2.6, cx]);
      const wLeg = (x, y) => mix(B.pelvis, th, 0.40 + 0.45 * clamp((Y - y - 0.04) / 0.2, 0, 1));        // skalet släpar efter låret
      b.add(loft(LG, 14), 1, KR.pants, wLeg);
      b.add(loft([[Y - 0.405, .138 * wP, .114 * wP, 0, 2.6, cx], [Y - 0.396, .095, .082, 0, 2, cx], [Y - 0.392, .045, .045, 0, 2, s * D.HIPX]], 14, { flip: true, capEnd: true }), 1, KR.pants, wLeg, 0.35);      // helt stängt: med böjt knä ser man annars rakt in
    }
  } else {
    // domarbyxor: raka, från midjan ner över skridskons plös
    const PB = [[-0.13, .09, .075, -.01, 2.5], [-0.09, .185, .135, -.012, 3], [-0.02, .200, .145, -.012, 3], [0.06, .195, .140, -.004, 3]].map(r => [r[0] + Y, ...r.slice(1)]);
    b.add(loft(refine(PB), 18, { capStart: true }), 1, KR.trouser, B.pelvis, (x, y) => y - Y < -0.08 ? 0.75 : 1);
    for (const s of [1, -1]) {
      const th = s > 0 ? B.thighL : B.thighR, sh = s > 0 ? B.shinL : B.shinR;
      const LG = [[-0.04, .098, .098], [-0.20, .095, .096], [-0.40, .086, .090], [-0.46, .082, .088, .008], [-0.52, .080, .086], [-0.70, .080, .088], [-0.86, .086, .100, .012]].map(r => [r[0] + Y, r[1], r[2], r[3] || 0, 2, s * 0.098]);
      b.add(loft(refine(LG), 12, { capEnd: true }), 1, KR.trouser,
        (x, y) => { const h = Y - y; return h < 0.40 ? mix(B.pelvis, th, 0.45 + 0.55 * clamp((h - 0.04) / 0.13, 0, 1)) : mix(th, sh, (h - 0.40) / 0.12); });
    }
  }

  // ── underben med strumpa ──
  for (const s of [1, -1]) {
    const th = s > 0 ? B.thighL : B.thighR, sh = s > 0 ? B.shinL : B.shinR, ft = s > 0 ? B.footL : B.footR, cx = s * D.HIPX;
    if (!off) {
      const SH = [[0.07, .068, .074, 0], [0, .078, .084, .022], [-0.07, .066, .072, .012], [-0.18, .070, .076, -.008], [-0.32, .054, .058, 0], [-0.40, .048, .052, 0]].map(r => [r[0] + YK, r[1], r[2], r[3], 2, cx]);
      b.add(loft(refine(SH), 12, { a0: -Math.PI / 2, capStart: true, v: y => (y - YK + 0.40) / 0.47 }), 1, KR.sock,
        (x, y) => mix(sh, th, clamp((y - YK - 0.01) / 0.06, 0, 1) * 0.7), (x, y) => y - YK > 0.03 ? 0.55 : 1);
    }
    // ── skridsko: känga, plös, vit hållare och blank skena ──
    const A = D.ANKLE;
    const BT = [[-0.088, .020, -.050, .105], [-0.075, .033, -.058, .110], [-0.03, .042, -.060, .100], [0.02, .047, -.060, .085], [0.07, .049, -.060, .015], [0.14, .047, -.060, -.012], [0.195, .040, -.058, -.022], [0.207, .020, -.052, -.030]]
      .map(([z, w, bot, top]) => [z, w, (top - bot) / 2, -(top + bot) / 2, 2.6]);
    const boot = loft(BT, 12, { capStart: true, capEnd: true }); boot.rotateX(Math.PI / 2);
    b.add(at(boot, cx, A, 0), 1, KR.boot, ft);
    if (!off) b.add(at(box(0.066, 0.15, 0.012, 0, 0.066, 0.060, 0.35), cx, A, 0), 1, KR.tongue, ft);
    b.add(at(box(0.020, 0.040, 0.085, 0, -0.080, 0.130), cx, A, 0), 1, KR.holder, ft);
    b.add(at(box(0.020, 0.040, 0.070, 0, -0.080, -0.040), cx, A, 0), 1, KR.holder, ft);
    b.add(at(box(0.012, 0.012, 0.272, 0, -0.097, 0.050), cx, A, 0), 1, KR.holder, ft);
    b.add(at(box(0.006, 0.017, 0.280, 0, -0.1065, 0.050), cx, A, 0), 1, KR.runner, ft);
    b.add(at(box(0.006, 0.013, 0.030, 0, -0.1035, 0.200, -0.5), cx, A, 0), 1, KR.runner, ft);          // skenans uppböjda ändar
    b.add(at(box(0.006, 0.013, 0.026, 0, -0.1040, -0.098, 0.5), cx, A, 0), 1, KR.runner, ft);
  }

  // ── händer ──
  for (const s of [1, -1]) {
    const hb = s > 0 ? B.handL : B.handR, wx = s * SX, wy = YS - D.UARM - D.FARM, m = -s;
    const P = g => at(g, wx, wy, 0);
    if (off) {
      // bar hand, lätt knuten
      b.add(P(loft([[0.0, .030, .020], [-0.05, .044, .018, 0, 3], [-0.10, .042, .016, 0, 3]], 8, { capEnd: true })), 0, JR.skin, hb);
      b.add(P(tube([[0, -0.098, 0], [0, -0.140, -0.012], [0, -0.160, -0.040]], [0.012, 0.011, 0.009], 4, [1, 0, 0], 3.3)), 0, JR.skin, hb);
      b.add(P(tube([[m * 0.040, -0.030, 0], [m * 0.058, -0.075, -0.014]], 0.011, 4)), 0, JR.skin, hb);
      if (kind === 'ref' && s < 0) b.add(P(box(0.022, 0.022, 0.046, 0, -0.150, -0.050)), 1, KR.whistle, hb);     // fingervisselpipa
      continue;
    }
    const stickHand = goalie && s === -gh, catchHand = goalie && s === gh;
    if (catchHand) {
      // plock: handledsskydd och en stor ficka med T-nät
      const tUV = (x, y, z) => [KR.trapper[0] + (0.5 + (x - wx) / 0.26) * KR.trapper[2], KR.trapper[1] + clamp(0.38 - (y - wy) / 0.42, 0.02, 0.98) * KR.trapper[3]];
      b.add(P(box(0.17, 0.15, 0.075, 0, 0.035, 0.0)), 1, tUV, hb);
      b.add(P(ball(0.125, 0.165, 0.055, 0, -0.105, -0.028, 12, 8)), 1, tUV, hb);
      b.add(P(tube([[m * 0.10, -0.02, -0.02], [m * 0.16, -0.10, -0.06], [m * 0.13, -0.21, -0.05]], 0.030, 5)), 1, KR.padSide, hb);      // tumme
      b.add(P(box(0.02, 0.17, 0.05, m * 0.075, -0.17, -0.055)), 1, KR.guard, hb);                                              // nätet mellan tumme och fingrar
      continue;
    }
    // krage som går över ärmen
    b.add(P(loft([[0.11, .074, .058], [0.04, .066, .052], [-0.012, .056, .045]], 10, { capStart: true })), 1, KR.gloveCuff, hb, (x, y) => y - wy > 0.09 ? 0.7 : 1);
    b.add(P(loft([[-0.012, .052, .034, .004, 3], [-0.06, .054, .034, .006, 3], [-0.105, .050, .030, .006, 3]], 10, { capEnd: true, capStart: true })), 1, KR.gloveHand, hb);
    if (stickHand) {
      // stöt: plan skiva på handryggen, böjd bakåt upptill
      const bUV = (x, y, z) => [KR.blocker[0] + (0.5 + (x - wx) / 0.21) * KR.blocker[2], KR.blocker[1] + clamp(0.42 - (y - wy) / 0.42, 0.02, 0.98) * KR.blocker[3]];
      b.add(P(box(0.20, 0.28, 0.05, 0, -0.045, 0.066)), 1, bUV, hb);
      b.add(P(box(0.20, 0.12, 0.05, 0, 0.14, 0.046, -0.35)), 1, bUV, hb);
      b.add(P(box(0.03, 0.20, 0.09, -s * 0.10, -0.06, 0.025)), 1, KR.padSide, hb);       // sidovägg över pekfingret
    } else for (let i = 0; i < 3; i++) {
      // tre vulster över handryggen
      const r = new THREE.CylinderGeometry(0.0165, 0.0165, 0.105, 6); r.rotateZ(Math.PI / 2); r.scale(1, 1, 0.85);
      b.add(P(at(r, 0, -0.028 - i * 0.035, 0.038)), 1, KR.gloveRoll, hb);
    }
    // fyra fingrar krökta runt skaftet, och tummen från andra hållet
    for (let i = 0; i < 4; i++) {
      const fx = (i - 1.5) * 0.0265, pts = [[fx, -0.100, 0.000]];
      for (const a of [-50, -100, -150, -200, -245]) { const r = a * Math.PI / 180; pts.push([fx, -D.GRIPY + 0.031 * Math.sin(r), -D.GRIPZ + 0.031 * Math.cos(r)]); }
      b.add(P(tube(pts, [0.013, 0.013, 0.0125, 0.012, 0.011, 0.010], 4)), 1, KR.gloveFinger, hb, (x, y, z) => z < -0.02 ? 0.8 : 1);
    }
    b.add(P(tube([[m * 0.050, -0.035, -0.012], [m * 0.050, -0.060, -0.062], [m * 0.026, -0.086, -0.080]], [0.016, 0.015, 0.013], 5)), 1, KR.gloveFinger, hb);
  }

  // ── hals ──
  b.add(loft([[YN - 0.035, .066, .068], [YN + 0.02, .066, .068], [YN + 0.075, .064, .066]], 12), 1, KR.guard, (x, y) => mix(B.chest, B.neck, (y - YN + 0.035) / 0.04));
  b.add(loft([[YN + 0.07, .060, .062, .004], [YN + 0.105, .056, .060, .006]], 12, { a0: -Math.PI / 2 }), 0, (x, y, z) => z < 0.01 ? [JR.hair[0] + 24, JR.hair[1] + 24] : [JR.skin[0] + 24, JR.skin[1] + 24], (x, y) => mix(B.neck, B.head, (y - YN - 0.05) / 0.05), 0.8);      // hud fram, hår i nacken

  // ── huvud och hjälm (allt relativt huvudleden) ──
  const H = g => at(g, 0, YH, 0);
  let visor = null;
  if (!goalie) {
    const HD = [[0.0, .042, .050, .004], [0.018, .046, .060, .018], [0.045, .062, .078, .010], [0.085, .072, .092, .004], [0.125, .077, .097, 0], [0.165, .078, .098, 0], [0.200, .070, .090, -.002], [0.226, .042, .056, -.004]];
    b.add(H(loft(refine(HD), 16, { a0: -Math.PI / 2, capEnd: true, v: y => y / 0.232 })), 0, JR.face, B.head, (x, y) => y - YH > 0.158 ? 0.55 : y - YH < 0.03 ? 0.8 : 1);
    // näsa
    const nose = new THREE.BufferGeometry(), nt = [0, .132, .096], np = [0, .098, .121], nl = [.014, .094, .097], nr = [-.014, .094, .097];
    nose.setAttribute('position', new THREE.Float32BufferAttribute([...nt, ...np, ...nl, ...nt, ...nr, ...np, ...nl, ...np, ...nr], 3)); nose.computeVertexNormals();
    b.add(H(nose), 0, () => [JR.face[0] + 0.5 * JR.face[2], JR.face[1] + 0.52 * JR.face[3]], B.head);
    // skal med öronskydd och nackparti; kantens insida för sig, mörkare
    const seg = 18, rows = 6, pos = [], uv = [], idx = [], p = [], rim = [], lip = [];
    for (let j = 0; j <= rows; j++) for (let i = 0; i <= seg; i++) { shell(-Math.PI / 2 + i / seg * TAU, j / rows, 1, p); pos.push(p[0], p[1], p[2]); uv.push(0, 0); }
    for (let j = 0; j < rows; j++) for (let i = 0; i < seg; i++) { const a = j * (seg + 1) + i, c = a + seg + 1; idx.push(a, c, a + 1, a + 1, c, c + 1); }
    for (let i = 0; i <= seg; i++) { const a = -Math.PI / 2 + i / seg * TAU; rim.push(shell(a, 0, 1, [])); const q = shell(a, 0, 0.72, []); lip.push([q[0], q[1] + 0.012, q[2]]); }
    const sg = new THREE.BufferGeometry();
    sg.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); sg.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); sg.setIndex(idx); sg.computeVertexNormals();
    const helmUV = (x, y, z) => [KR.helmet[0] + clamp(0.5 + x / 0.23, 0.02, 0.98) * KR.helmet[2], KR.helmet[1] + clamp(0.5 - (z + 0.012) / 0.30, 0.02, 0.98) * KR.helmet[3]];
    b.add(H(sg), 1, helmUV, B.head);
    b.add(H(strip(lip, rim)), 1, helmUV, B.head, 0.4);
    // två ryggar längs hjässan
    for (const s of [1, -1]) {
      const pts = [];
      for (let k = 0; k <= 8; k++) {
        const z = 0.105 - 0.235 * k / 8, r2 = (0.034 / 0.103) ** 2 + ((z + 0.012) / 0.138) ** 2, y = 0.132 * Math.max(0, 1 - r2 ** 1.25) ** 0.4;
        pts.push([s * 0.034 * 1.03, 0.13 + y * 1.03 + 0.002, -0.012 + (z + 0.012) * 1.03]);
      }
      b.add(H(tube(pts, 0.007, 3, [1, 0, 0])), 1, KR.helmet, B.head);
    }
    // hakrem
    for (const s of [1, -1]) b.add(H(tube([[s * 0.088, 0.088, 0.026], [s * 0.076, 0.045, 0.050], [s * 0.046, 0.016, 0.070], [0, 0.008, 0.076]], 0.004, 3, [0, 0, 1])), 1, KR.strap, B.head);
    // visirets ogenomskinliga överkant och själva visiret (eget, genomskinligt nät)
    const A0 = [], A1 = [], V0 = [], V1 = [];
    for (let k = 0; k <= 10; k++) {
      const a = (15 + 150 * k / 10) * Math.PI / 180, sa = Math.sin(a), e = shell(a, 0, 1.035, []), hgt = 0.085 * smooth(0.1, 0.6, sa);
      A0.push([e[0], e[1] + 0.006, e[2]]); A1.push([e[0], e[1] - 0.012, e[2]]);
      V0.push([e[0], e[1] - 0.010, e[2]]); V1.push([e[0] * 0.97, e[1] - 0.010 - hgt, e[2] * 0.985 + 0.004]);
    }
    b.add(H(strip(A1, A0)), 1, KR.band, B.head);
    visor = strip(V1, V0);
    // litet nummer bak på hjälmen
    const N0 = [], N1 = [];
    for (let k = 0; k <= 4; k++) { const a = (-58 - 64 * k / 4) * Math.PI / 180, lo = shell(a, 0.17, 1.012, []), hi = shell(a, 0.47, 1.012, []); N0.push(lo); N1.push(hi); }
    b.add(H(strip(N0, N1, true)), 0, JR.helmNo, B.head);
  } else {
    // målvaktsmask: helt skal med målad front, galler framför ögonen
    const MK = [[-0.06, .050, .062, .040], [-0.02, .070, .082, .032], [0.02, .090, .102, .020], [0.08, .104, .122, .006], [0.14, .108, .128, 0], [0.20, .100, .120, -.004, 3], [0.245, .062, .078, -.006, 2.4]];
    const mUV = (x, y, z) => [KR.mask[0] + clamp(z < 0 ? (x > 0 ? 0.97 : 0.03) : 0.5 + x / 0.235, 0.03, 0.97) * KR.mask[2], KR.mask[1] + clamp(1 - (y - YH + 0.06) / 0.33, 0.03, 0.97) * KR.mask[3]];
    b.add(H(loft(refine(MK), 16, { capEnd: true, capStart: true })), 1, mUV, B.head);
    const pos = [], uv = [], idx = [], nc = 8, nr = 3;
    for (let j = 0; j <= nr; j++) for (let i = 0; i <= nc; i++) {
      const a = (90 - 50 + 100 * i / nc) * Math.PI / 180, y = 0.064 + 0.106 * j / nr, k = 1.012 - 0.25 * (y - 0.12) ** 2 * 10;
      pos.push(0.108 * Math.cos(a) * k, y, 0.004 + 0.128 * Math.sin(a) * k); uv.push(1 - i / nc, j / nr);
    }
    for (let j = 0; j < nr; j++) for (let i = 0; i < nc; i++) { const a = j * (nc + 1) + i, c = a + nc + 1; idx.push(a, a + 1, c, a + 1, c + 1, c, a, c, a + 1, a + 1, c, c + 1); }      // båda sidor
    const cg = new THREE.BufferGeometry();
    cg.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); cg.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); cg.setIndex(idx);
    cg.setAttribute('normal', new THREE.Float32BufferAttribute(pos.map((v, i) => i % 3 === 1 ? 0.1 : v * 8), 3)); cg.normalizeNormals();
    b.add(H(cg), 1, KR.cage, B.head);
  }

  // ── klubba (domare har ingen): skaft i två ben, blad i två spegelvända utföranden ──
  if (!off) {
    const L = goalie ? D.GLIE : D.LIE, len = goalie ? 0.39 : 0.27, hgt = goalie ? 0.09 : 0.07, top = goalie ? D.GSTICK : D.STICK;
    const S = g => at(g, STK[0], STK[1], STK[2]);
    const SR = goalie
      ? [[0, .006, .040, 0, 4], [0.05, .009, .045, 0, 4], [0.66, .009, .045, 0, 4], [0.70, .0095, .016, 0, 4], [top - 0.062, .0095, .016, 0, 4], [top - 0.06, .0125, .018, 0, 4], [top, .0125, .018, 0, 4]]
      : [[0, .0045, .0165, 0, 3], [0.06, .008, .0155, 0, 4], [0.14, .0095, .015, 0, 4], [0.65, .0095, .015, 0, 4], [0.775, .0095, .015, 0, 4], [0.90, .0095, .015, 0, 4], [top - 0.062, .0095, .015, 0, 4], [top - 0.06, .0125, .018, 0, 4], [top, .0125, .018, 0, 4]];
    b.add(S(loft(SR, 8, { capEnd: true })), 0, (x, y, z, u) => y > top - 0.061 ? [JR.knob[0] + 24, JR.knob[1] + 24]
      : goalie && y < 0.69 ? [JR.paddle[0] + clamp(u, 0.02, 0.98) * JR.paddle[2], JR.paddle[1] + clamp(1 - y / 0.69, 0.02, 0.98) * JR.paddle[3]]
        : [JR.stick[0] + clamp(u, 0.05, 0.95) * JR.stick[2], JR.stick[1] + clamp(1 - y / (top - 0.06), 0.01, 0.99) * JR.stick[3]],
    (x, y) => mix(B.stickL, B.stickU, (y - 0.65) / 0.25));
    const bl = [0, -Math.cos(L), Math.sin(L)], bh = [0, Math.sin(L), Math.cos(L)], n = 10;
    for (const c of [1, -1]) {
      const bone = c > 0 ? B.bladeA : B.bladeB, bL = [], bR = [], tL = [], tR = [];
      for (let k = 0; k <= n; k++) {
        const l = len * k / n, h = hgt * (k === n ? 0.60 : k === n - 1 ? 0.90 : 0.94 + 0.06 * Math.sin(Math.PI * k / n));
        const xc = c * (goalie ? 0.006 : 0.013) * Math.sin(Math.PI * Math.min(1, l / len * 1.1)) , xt = xc + c * h * 0.105, t = 0.003;
        const pb = [xc, bl[1] * l, bl[2] * l], pt = [xt, pb[1] + bh[1] * h, pb[2] + bh[2] * h];
        bL.push([pb[0] - t, pb[1], pb[2]]); bR.push([pb[0] + t, pb[1], pb[2]]); tL.push([pt[0] - t, pt[1], pt[2]]); tR.push([pt[0] + t, pt[1], pt[2]]);
      }
      const wB = (x, y, z) => mix(B.stickL, bone, Math.hypot(y, z - STK[2]) / 0.04);
      b.add(S(strip(bR, tR)), 0, JR.tape, wB); b.add(S(strip(bL, tL, true)), 0, JR.tape, wB);
      b.add(S(strip(tL, tR, true)), 0, JR.tape, wB); b.add(S(strip(bL, bR)), 0, JR.tape, wB);
      b.add(S(strip([bL[n], bR[n]], [tL[n], tR[n]], true)), 0, JR.tape, bone);
    }
  }

  // ── målvaktens benskydd: plan framsida, yttervulst, knäkloss och fotdel ──
  if (goalie) for (const s of [1, -1]) {
    const pb = s > 0 ? B.padL : B.padR, cx = s * (D.HIPX + 0.02);
    const pUV = (x, y, z) => [KR.pad[0] + clamp(0.5 + (x - cx) / 0.29, 0.03, 0.97) * KR.pad[2], KR.pad[1] + clamp(1 - (y - YK + 0.56) / 1.07, 0.02, 0.98) * KR.pad[3]];
    const PD = [[0.50, .100, .045, .040, 3], [0.46, .125, .060, .040, 4], [0.29, .135, .072, .040, 4], [0.10, .140, .080, .040, 4], [0.062, .136, .078, .040, 4], [0.058, .140, .080, .040, 4], [0.0, .136, .080, .046, 4], [-0.10, .140, .080, .040, 4], [-0.202, .136, .078, .040, 4], [-0.206, .140, .080, .040, 4], [-0.40, .140, .080, .040, 4]].map(r => [r[0] + YK, r[1], r[2], r[3], r[4], cx]);
    b.add(loft(PD, 12, { capStart: true, capEnd: true }), 1, pUV, pb);
    b.add(box(0.27, 0.18, 0.10, cx, YK - 0.44, 0.115, -1.05), 1, pUV, pb);
    b.add(tube([[cx + s * 0.13, YK + 0.44, 0.095], [cx + s * 0.13, YK - 0.40, 0.095]], 0.035, 6, [1, 0, 0]), 1, KR.padSide, pb);      // yttervulst
    b.add(box(0.07, 0.20, 0.14, cx - s * 0.16, YK - 0.02, -0.02), 1, KR.padSide, pb);                                          // knävinge på insidan
    b.add(box(0.10, 0.30, 0.06, cx - s * 0.10, YK - 0.22, -0.065), 1, KR.padSide, pb); b.add(box(0.10, 0.30, 0.06, cx + s * 0.09, YK - 0.22, -0.065), 1, KR.padSide, pb);      // vadklossar som sluter om benet
  }
  return { geometry: b.finish(), visor, bind: bindPose(SX), shoX: SX, goalie, off };
}
