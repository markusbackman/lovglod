// Spelare, målvakter och domare: ledad modell med tvåledad IK för ben och armar.
// Modellen tittar mot +z, vänster sida är +x. Allt poseras från ett litet tillstånd (se pose()).
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { TEAMS, jerseyTexture, sockTexture, sleeveTexture, padTexture } from './textures.js';
import { clamp, lerp, rng, RW } from './geo.js';
import { BENCH } from './rink.js';

const DOWN = new THREE.Vector3(0, -1, 0), UP = new THREE.Vector3(0, 1, 0);
const L_THIGH = 0.45, L_SHIN = 0.44, L_UARM = 0.31, L_FARM = 0.33, ANKLE = 0.10;
const v1 = new THREE.Vector3(), v2 = new THREE.Vector3(), v3 = new THREE.Vector3(), v4 = new THREE.Vector3();
const mBasis = new THREE.Matrix4();
const pX = new THREE.Vector3(), pY = new THREE.Vector3(), pZ = new THREE.Vector3(), qFwd = new THREE.Quaternion();

function loft(rings, seg = 16, uFlip = true) {
  const pos = [], uv = [], idx = [];
  const y0 = rings[0][0], y1 = rings[rings.length - 1][0];
  rings.forEach(([y, rx, rz, oz = 0], j) => {
    for (let i = 0; i <= seg; i++) {
      const a = i / seg * Math.PI * 2;
      pos.push(Math.cos(a) * rx, y, Math.sin(a) * rz + oz);
      uv.push(uFlip ? 1 - i / seg : i / seg, (y - y0) / (y1 - y0));
    }
  });
  for (let j = 0; j < rings.length - 1; j++) for (let i = 0; i < seg; i++) {
    const a = j * (seg + 1) + i, b = a + seg + 1;
    idx.push(a, b, a + 1, a + 1, b, b + 1);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx); g.computeVertexNormals();
  return g;
}
function limb(r, len, r2 = r) {       // kapselliknande, toppen i origo, pekar nedåt
  const g = new THREE.CylinderGeometry(r, r2, len, 10, 1); g.translate(0, -len / 2, 0);
  const s1 = new THREE.SphereGeometry(r, 10, 6); const s2 = new THREE.SphereGeometry(r2, 10, 6); s2.translate(0, -len, 0);
  // uv: v längs lemmen för ränder
  for (const s of [s1, s2]) { const u = s.attributes.uv, p = s.attributes.position; for (let i = 0; i < u.count; i++) u.setY(i, clamp(1 + p.getY(i) / len, 0, 1)); }
  return mergeGeometries([g, s1, s2], false);
}

// ── delad geometri ──
const G = {
  torso: loft([[-0.13, 0.235, 0.182], [0.08, 0.222, 0.168], [0.30, 0.230, 0.165, 0.005], [0.46, 0.262, 0.165], [0.555, 0.245, 0.140], [0.61, 0.11, 0.10], [0.66, 0.075, 0.08]]),
  torsoG: loft([[-0.13, 0.275, 0.205], [0.08, 0.265, 0.195], [0.30, 0.285, 0.20, 0.01], [0.46, 0.31, 0.19], [0.555, 0.28, 0.16], [0.61, 0.12, 0.11], [0.66, 0.08, 0.085]]),
  pants: loft([[-0.30, 0.185, 0.14], [-0.17, 0.215, 0.165], [-0.02, 0.205, 0.155], [0.08, 0.18, 0.13]], 14),
  thigh: limb(0.108, L_THIGH, 0.085), shin: limb(0.078, L_SHIN - 0.04, 0.06),
  uarm: limb(0.082, L_UARM, 0.07), farm: limb(0.068, L_FARM - 0.12, 0.062),
  glove: new THREE.BoxGeometry(0.145, 0.2, 0.15).translate(0, -0.035, 0),
  boot: mergeGeometries([new THREE.BoxGeometry(0.085, 0.10, 0.25).translate(0, -0.03, 0.035), new THREE.BoxGeometry(0.08, 0.10, 0.09).translate(0, 0.05, -0.035)], false),
  blade: new THREE.BoxGeometry(0.012, 0.035, 0.30).translate(0, -0.083, 0.03),
  helmet: (() => { const g = new THREE.SphereGeometry(0.128, 16, 10, 0, Math.PI * 2, 0, Math.PI * 0.62); g.scale(0.94, 1.0, 1.12); g.translate(0, 0.13, 0); return g; })(),
  face: (() => { const g = new THREE.SphereGeometry(0.105, 12, 8); g.scale(0.9, 1.1, 0.95); g.translate(0, 0.105, 0.02); return g; })(),
  visor: (() => { const g = new THREE.CylinderGeometry(0.128, 0.122, 0.075, 12, 1, true, -1.0, 2.0); g.translate(0, 0.115, 0.02); return g; })(),
  cage: (() => { const g = new THREE.SphereGeometry(0.135, 10, 6, Math.PI / 2 - 1.1, 2.2, Math.PI * 0.28, Math.PI * 0.5); g.translate(0, 0.11, 0.035); return g; })(),
  stick: mergeGeometries([new THREE.BoxGeometry(0.03, 1.5, 0.022).translate(0, 0.75, 0), new THREE.BoxGeometry(0.012, 0.075, 0.28).translate(0, 0.035, 0.13)], false),
  stickG: mergeGeometries([new THREE.BoxGeometry(0.03, 1.05, 0.022).translate(0, 0.9, 0), new THREE.BoxGeometry(0.09, 0.62, 0.02).translate(0, 0.33, 0), new THREE.BoxGeometry(0.014, 0.09, 0.36).translate(0, 0.045, 0.17)], false),
  pad: (() => { const g = new THREE.CylinderGeometry(0.15, 0.15, 0.88, 12, 1); g.scale(1, 1, 0.52); g.translate(0, -0.27, 0.07); const top = new THREE.SphereGeometry(0.15, 12, 6, 0, 6.3, 0, 1.6); top.scale(1, 0.6, 0.52); top.translate(0, 0.17, 0.07); return mergeGeometries([g, top], false); })(),
  blocker: mergeGeometries([new THREE.BoxGeometry(0.22, 0.38, 0.05).translate(0, 0.02, 0.07), new THREE.BoxGeometry(0.13, 0.16, 0.12).translate(0, -0.02, 0)], false),
  trapper: (() => { const g = new THREE.SphereGeometry(0.17, 12, 8, 0, 6.3, 0, 2.0); g.scale(1, 1.25, 0.55); g.rotateX(Math.PI / 2 * 0.9); g.translate(0, 0.02, 0.04); const cuff = new THREE.BoxGeometry(0.16, 0.2, 0.1).translate(0, -0.12, 0); return mergeGeometries([g, cuff], false); })(),
  eyes: mergeGeometries([-1, 1].map(s => new THREE.SphereGeometry(0.012, 6, 4).translate(s * 0.037, 0.118, 0.112)).concat([new THREE.BoxGeometry(0.05, 0.006, 0.01).translate(0, 0.062, 0.112)]), false),
  mask: (() => { const g = new THREE.SphereGeometry(0.132, 16, 12); g.scale(0.95, 1.12, 1.12); g.translate(0, 0.115, 0.005); return g; })(),
};

const JERSEYS = new Map();
const shared = {};
function teamMats(team) {
  if (shared[team.key]) return shared[team.key];
  const L = c => new THREE.MeshLambertMaterial({ color: c });
  return shared[team.key] = {
    pants: L(team.pants), helmet: new THREE.MeshStandardMaterial({ color: team.helmet, roughness: 0.28, metalness: 0.05 }),
    sock: new THREE.MeshLambertMaterial({ map: sockTexture(team) }), glove: L(team.glove),
    sleeve: new THREE.MeshLambertMaterial({ map: sleeveTexture(team) }),
    sleeveBand: new THREE.MeshLambertMaterial({ map: sleeveTexture(team, 1) }),
    pad: new THREE.MeshLambertMaterial({ map: padTexture(team) }),
  };
}
const COMMON = {
  boot: new THREE.MeshLambertMaterial({ color: 0x131313 }), blade: new THREE.MeshStandardMaterial({ color: 0xd8dde0, metalness: 0.9, roughness: 0.25 }),
  visor: new THREE.MeshStandardMaterial({ color: 0xffffff, transparent: true, opacity: 0.16, roughness: 0.05, side: THREE.DoubleSide, depthWrite: false }),
  stick: new THREE.MeshLambertMaterial({ color: 0x1b1b1b }), stickW: new THREE.MeshLambertMaterial({ color: 0xe9e4d6 }),
  cage: new THREE.MeshBasicMaterial({ color: 0x222222, wireframe: true }),
  padW: new THREE.MeshLambertMaterial({ color: 0xf2f2ee }),
};
const SKINS = [0xf0c8a4, 0xe9b990, 0xf3d0b2, 0xd9a47c, 0xb9805a];
const SKIN_MATS = SKINS.map(c => new THREE.MeshLambertMaterial({ color: c }));

// Löser en tvåledad lem. Returnerar ledpunkten i j och klampat mål i t.
function ik(o, t, L1, L2, hint, j) {
  v1.subVectors(t, o); let D = v1.length();
  const max = L1 + L2 - 0.004, min = Math.abs(L1 - L2) + 0.02;
  if (D > max) { v1.multiplyScalar(max / D); D = max; t.copy(o).add(v1); }
  if (D < min) { v1.multiplyScalar(min / (D || 1)); D = min; t.copy(o).add(v1); }
  v1.divideScalar(D);
  const a = (L1 * L1 - L2 * L2 + D * D) / (2 * D), h = Math.sqrt(Math.max(0, L1 * L1 - a * a));
  v2.copy(hint).addScaledVector(v1, -hint.dot(v1));
  if (v2.lengthSq() < 1e-6) v2.set(0, 0, 1); v2.normalize();
  j.copy(o).addScaledVector(v1, a).addScaledVector(v2, h);
}
function aim(mesh, from, to) { mesh.position.copy(from); v1.subVectors(to, from).normalize(); mesh.quaternion.setFromUnitVectors(DOWN, v1); }

export class Skater {
  constructor(teamKey, number, name, o = {}) {
    const team = TEAMS[teamKey], tm = teamMats(team);
    this.team = teamKey; this.number = number; this.name = name;
    this.goalie = !!o.goalie; this.hand = o.hand ?? 1;         // +1 = vänsterfattad (bladet till vänster)
    this.size = o.size ?? 1;
    this.upright = !!o.upright;                                // domare åker upprätt
    const root = this.root = new THREE.Group();
    const tilt = this.tilt = new THREE.Group(); root.add(tilt);
    tilt.scale.setScalar(this.size);
    const skin = SKIN_MATS[(number * 7) % SKINS.length];
    const jersey = o.jerseyMat || new THREE.MeshLambertMaterial({ map: jerseyTexture(team, number, name) });
    const mk = (g, m, parent = tilt, shadow = true) => { const x = new THREE.Mesh(g, m); x.castShadow = shadow; parent.add(x); return x; };

    this.torso = new THREE.Group(); tilt.add(this.torso);
    this.jerseyMesh = mk(this.goalie ? G.torsoG : G.torso, jersey, this.torso);
    mk(G.pants, tm.pants, this.torso);
    this.head = new THREE.Group(); this.head.position.set(0, 0.63, 0.015); this.torso.add(this.head);
    if (this.goalie) mk(G.mask, tm.helmet, this.head); else { mk(G.face, skin, this.head, false); mk(G.eyes, COMMON.boot, this.head, false); mk(G.helmet, tm.helmet, this.head); }
    if (this.goalie) mk(G.cage, COMMON.cage, this.head, false); else mk(G.visor, COMMON.visor, this.head, false).renderOrder = 4;

    this.legs = [1, -1].map(s => ({ s, thigh: mk(G.thigh, tm.pants), shin: mk(G.shin, tm.sock), boot: mk(G.boot, COMMON.boot), blade: mk(G.blade, COMMON.blade, undefined, false), pad: this.goalie ? mk(G.pad, tm.pad) : null, foot: new THREE.Vector3(), knee: new THREE.Vector3(), hip: new THREE.Vector3() }));
    this.arms = [1, -1].map(s => ({ s, u: mk(G.uarm, o.armband ? tm.sleeveBand : tm.sleeve), f: mk(G.farm, o.armband ? tm.sleeveBand : tm.sleeve), glove: mk(this.goalie ? (s * this.hand > 0 ? G.trapper : G.blocker) : G.glove, this.goalie ? tm.pad : tm.glove), sh: new THREE.Vector3(), el: new THREE.Vector3(), hd: new THREE.Vector3() }));
    if (this.upright) for (const A of this.arms) A.glove.scale.setScalar(0.6);      // domare har tunna handskar
    this.stick = o.noStick ? null : mk(this.goalie ? G.stickG : G.stick, team.key === 'away' ? COMMON.stickW : COMMON.stick);
    this.bladeLocal = new THREE.Vector3(); this.bladeWorldV = new THREE.Vector3();
    this.rnd = (number * 0.6180339) % 1;
  }

  // st: { x, z, h, speed, phase, effort, roll, crouch, carry, shoot, cele, butterfly, look, t, glide }
  pose(st) {
    const g = this.goalie, hd = this.hand, t = st.t || 0;
    this.root.position.set(st.x, 0, st.z); this.root.rotation.y = st.h;
    this.tilt.rotation.z = -(st.roll || 0);
    const eff = st.effort || 0, cr = st.crouch || 0, cele = st.cele || 0, bf = st.butterfly || 0;
    const sp = clamp((st.speed || 0) / 9, 0, 1);
    // höft och bål
    let hipH = g ? lerp(0.74, 0.43, bf) : lerp(lerp(0.83, 0.76, Math.max(eff, sp * 0.6)), 0.68, cr);
    hipH = lerp(hipH, 0.92, cele * 0.8);
    hipH += Math.sin((st.phase || 0) * 2) * 0.012 * eff;
    const sit = st.sit || 0;
    if (sit) hipH = 0.57;
    if (this.upright) hipH = lerp(1.0, 0.965, Math.max(eff, sp * 0.6)) + Math.sin((st.phase || 0) * 2) * 0.01 * eff;
    let lean = g ? lerp(0.52, 0.25, bf) : lerp(0.48 + 0.30 * Math.max(eff, sp * 0.7), 0.95, cr);
    lean = lerp(lean, 0.05, cele);
    if (sit) lean = 0.16 + this.rnd * 0.32;
    if (this.upright) lean = 0.10 + 0.16 * Math.max(eff, sp * 0.7);
    const hipX = Math.sin(st.phase || 0) * 0.035 * eff;
    const tw = st.shoot >= 0 ? Math.sin(clamp(st.shoot, 0, 1) * Math.PI * 1.2 - 0.9) * 0.55 * hd : Math.sin(st.phase || 0) * 0.10 * eff;
    this.torso.position.set(hipX, hipH, -0.03 - lean * 0.10); this.torso.rotation.set(lean, tw, 0, 'YXZ');
    this.head.rotation.set(-lean * 0.8, clamp(st.look || 0, -1.1, 1.1) - tw, 0, 'YXZ');
    const cl = Math.cos(lean), sl = Math.sin(lean), ct = Math.cos(tw), stw = Math.sin(tw);
    const torsoPt = (x, y, z, out) => {            // bålens lokala punkt → tilt-rummet (YXZ: först lutning, sen vridning)
      const y1 = y * cl - z * sl, z1 = y * sl + z * cl;
      return out.set(hipX + x * ct + z1 * stw, hipH + y1, this.torso.position.z - x * stw + z1 * ct);
    };
    // ben
    for (const L of this.legs) {
      const s = L.s, p = (st.phase || 0) + (s > 0 ? 0 : Math.PI);
      const push = Math.max(0, Math.sin(p)), rec = Math.max(0, -Math.sin(p));
      let fx, fy, fz, yaw;
      if (g) {
        fx = s * lerp(0.30, 0.62, bf); fz = lerp(0.03, -0.22, bf); fy = ANKLE + bf * 0.03; yaw = s * lerp(0.25, 1.25, bf);
        fx += Math.sin(t * 1.3 + s) * 0.01;
      } else {
        const w = this.upright ? 0.13 : lerp(0.17, 0.30, cr);
        const se = eff * (this.upright ? 0.5 : 1);
        fx = s * (w + 0.30 * push * se); fz = 0.02 - 0.40 * push * se + 0.16 * rec * se + cr * 0.05 * s * hd;
        fy = ANKLE + 0.09 * eff * Math.max(0, Math.sin(p + Math.PI + 0.7)) ; yaw = s * (0.14 + 0.55 * push * eff);
        fx = lerp(fx, s * 0.2, cele); fz = lerp(fz, 0, cele);
        if (sit) { fx = s * 0.16; fz = 0.44 + s * 0.03; fy = ANKLE; yaw = s * 0.12; }
      }
      L.foot.set(fx, fy, fz);
      L.hip.set(hipX + s * 0.115, hipH - 0.06, this.torso.position.z);
      v3.set(s * 0.25 + (g ? s * bf * 0.4 : 0), g ? -bf * 0.6 : 0, 1);
      ik(L.hip, L.foot, L_THIGH, L_SHIN, v3, L.knee);
      aim(L.thigh, L.hip, L.knee); aim(L.shin, L.knee, L.foot);
      L.boot.position.copy(L.foot); L.boot.rotation.y = yaw; L.blade.position.copy(L.foot); L.blade.rotation.y = yaw;
      if (L.pad) { L.pad.position.copy(L.knee); pY.subVectors(L.knee, L.foot).normalize(); pZ.set(s * (0.15 + bf * 0.5), 0.15, 1); pZ.addScaledVector(pY, -pZ.dot(pY)).normalize(); pX.crossVectors(pY, pZ); mBasis.makeBasis(pX, pY, pZ); L.pad.quaternion.setFromRotationMatrix(mBasis); }
    }
    // klubba: bladpunkt B på isen och skaftets topp T
    const B = v4, T = this._T || (this._T = new THREE.Vector3());
    if (g) {
      B.set(-hd * 0.10, 0.0, 0.42); T.set(-hd * 0.42, 1.25, 0.22);
    } else {
      const sway = st.carry ? Math.sin(t * 9 + this.rnd * 6) * 0.2 : Math.sin(t * 1.7 + this.rnd * 6) * 0.05;
      B.set(hd * (0.34 + sway), 0.0, 0.98 + cr * -0.12); T.set(-hd * 0.20, hipH + 0.24 - cr * 0.1, 0.24 + lean * 0.22);
      if (cr) B.x = lerp(B.x, hd * 0.12, cr);
      if (sit) { B.set(hd * (0.1 + this.rnd * 0.25), 0.0, 0.5 + this.rnd * 0.2); T.set(hd * (this.rnd - 0.4) * 0.5, 1.5, 0.3 + this.rnd * 0.25); }
      if (st.shoot >= 0) {
        const u = clamp(st.shoot, 0, 1);
        const wind = u < 0.45 ? u / 0.45 : 1 - (u - 0.45) / 0.2, fol = clamp((u - 0.55) / 0.3, 0, 1);
        const back = Math.max(0, wind);
        B.x += hd * 0.25 * back; B.z += -0.95 * back + 0.5 * fol; B.y += 0.55 * back * back + 0.5 * fol;
      }
      if (cele > 0) { v1.set(hd * 0.62, 2.12 + Math.sin(t * 9) * 0.05, 0.12); B.lerp(v1, cele); v1.set(-hd * 0.62, 1.98 + Math.sin(t * 9 + 1) * 0.05, 0.12); T.lerp(v1, cele); }
    }
    let top = T;
    if (this.stick) {
      const len = g ? 1.42 : 1.5;
      v1.subVectors(T, B).normalize(); const dir = v1.clone();
      top = v2.copy(B).addScaledVector(dir, len).clone();
      // bas: y = skaftet, z = bladets riktning (framåt, vinkelrät mot skaftet)
      const zf = new THREE.Vector3(cele > 0.5 ? 0 : 0, cele > 0.5 ? -1 : 0, cele > 0.5 ? 0.2 : 1); zf.addScaledVector(dir, -zf.dot(dir)).normalize();
      const xf = new THREE.Vector3().crossVectors(dir, zf);
      mBasis.makeBasis(xf, dir, zf); this.stick.quaternion.setFromRotationMatrix(mBasis); this.stick.position.copy(B);
      this.bladeLocal.copy(B).addScaledVector(zf, 0.16);
      this._dir = dir;
    }
    // armar
    for (const A of this.arms) {
      const s = A.s; torsoPt(s * 0.235, 0.50, 0.0, A.sh);
      if (this.stick && this._dir) {
        const lowHand = s * hd > 0;                 // nedre handen på bladets sida
        if (g) { if (lowHand) A.hd.set(s * 0.50, hipH + 0.30 + bf * 0.06, 0.34); else A.hd.copy(top).addScaledVector(this._dir, -0.42); }
        else A.hd.copy(top).addScaledVector(this._dir, sit ? (lowHand ? -0.85 : -0.55) : (lowHand ? -0.60 : -0.06));
      } else A.hd.set(s * 0.30, hipH - 0.06 + Math.sin(t * 6 + s) * 0.02 * eff, 0.06 + Math.sin((st.phase || 0) + (s > 0 ? Math.PI : 0)) * 0.22 * eff);
      v3.set(s * 0.7, -0.5, -0.75);
      ik(A.sh, A.hd, L_UARM, L_FARM, v3, A.el);
      aim(A.u, A.sh, A.el); aim(A.f, A.el, A.hd);
      A.glove.position.copy(A.hd); if (g) A.glove.quaternion.copy(qFwd); else A.glove.quaternion.copy(A.f.quaternion);
    }
  }
  // Byte: samma kropp, ny tröja (nummer och namn)
  setIdentity(number, name, hand) {
    const key = this.team + '|' + number + '|' + name;
    if (!JERSEYS.has(key)) JERSEYS.set(key, new THREE.MeshLambertMaterial({ map: jerseyTexture(TEAMS[this.team], number, name) }));
    this.jerseyMesh.material = JERSEYS.get(key); this.number = number; this.name = name; this.hand = hand; this.rnd = (number * 0.6180339) % 1;
  }
  // Bladets läge i världen (för pucken)
  bladeWorld(out) { this.root.updateMatrixWorld(true); return out.copy(this.bladeLocal).applyMatrix4(this.tilt.matrixWorld); }
}

// ── avbytarbänkar: riktiga spelarmodeller i sittande pose, bakade till ett nät per material ──
export function buildBenches(scene) {
  const r = rng(99);
  for (const key of ['home', 'away']) {
    const team = TEAMS[key], sgn = key === 'home' ? -1 : 1;
    const x0 = sgn > 0 ? BENCH.x0 : -BENCH.x1, x1 = sgn > 0 ? BENCH.x1 : -BENCH.x0, zb = -(RW / 2 + 1.0);
    const jerseyMat = new THREE.MeshLambertMaterial({ map: jerseyTexture(team, '', '') });
    const byMat = new Map();
    const bake = root => { root.updateMatrixWorld(true); root.traverse(o => { if (!o.isMesh) return; const g = o.geometry.clone(); g.applyMatrix4(o.matrixWorld); if (!byMat.has(o.material)) byMat.set(o.material, []); byMat.get(o.material).push(g.index ? g.toNonIndexed() : g); }); };
    let n = 0;
    for (let x = x0 + 0.6; x < x1 - 0.35; x += 0.80, n++) {
      const sk = new Skater(key, 40 + n * 3 + (key === 'home' ? 0 : 1), '', { jerseyMat, hand: r() < 0.6 ? 1 : -1 });
      sk.pose({ x: x + (r() - 0.5) * 0.08, z: zb + (r() - 0.5) * 0.05, h: (r() - 0.5) * 0.3, sit: 1, t: r() * 10, look: (r() - 0.5) * 1.2 });
      sk.root.position.y = 0.22; bake(sk.root);
    }
    for (const [mat, geoms] of byMat) {
      for (const g of geoms) for (const k of Object.keys(g.attributes)) if (!['position', 'normal', 'uv'].includes(k)) g.deleteAttribute(k);
      const m = new THREE.Mesh(mergeGeometries(geoms, false), mat); m.matrixAutoUpdate = false; scene.add(m);
    }
    // ledare bakom bänken
    const parts = [];
    const add = (g, color) => { g = g.index ? g.toNonIndexed() : g; const c = new THREE.Color(color), k = g.attributes.position.count, a = new Float32Array(k * 3); for (let i = 0; i < k; i++) c.toArray(a, i * 3); g.setAttribute('color', new THREE.Float32BufferAttribute(a, 3)); g.deleteAttribute('uv'); parts.push(g); };
    for (const x of [x0 + 2.2, (x0 + x1) / 2, x1 - 2.2]) {
      const m = new THREE.Matrix4().makeTranslation(x, 0.22, -(RW / 2 + 1.42));
      const T = (g, px, py, pz) => { g.translate(px, py, pz); g.applyMatrix4(m); return g; };
      const coat = key === 'home' ? 0x0c3f2e : 0x202020;
      add(T(new THREE.CylinderGeometry(0.15, 0.13, 0.86, 8), 0, 0.43, 0), 0x1b1d22);
      add(T(new THREE.CylinderGeometry(0.2, 0.19, 0.62, 10).scale(1.25, 1, 0.75), 0, 1.17, 0), coat);
      add(T(new THREE.SphereGeometry(0.105, 12, 8), 0, 1.63, 0.01), 0xe9b990);
      add(T(new THREE.SphereGeometry(0.109, 12, 6, 0, 6.3, 0, 1.25), 0, 1.645, -0.012), 0x3a2a1c);
      for (const s of [-1, 1]) add(T(new THREE.CylinderGeometry(0.06, 0.05, 0.6, 6), s * 0.3, 1.15, 0.03), coat);
    }
    const mesh = new THREE.Mesh(mergeGeometries(parts, false), new THREE.MeshLambertMaterial({ vertexColors: true }));
    mesh.matrixAutoUpdate = false; scene.add(mesh);
  }
}
