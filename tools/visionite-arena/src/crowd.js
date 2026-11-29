// Publiken: en instansierad figur per plats, animerad i vertexshadern. Stolar som instanser.
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { PERIM, rng, pt } from './geo.js';
import { forEachSeat, TERRACE } from './stands.js';

const PART = { TORSO: 0, SKIN: 1, HAT: 2, ARM: 3, HAND: 4, LAP: 5, SCARF: 6, BANNER: 7 };

function personGeometry() {
  const parts = [];
  const tag = (g, part) => { g = g.index ? g.toNonIndexed() : g; const n = g.attributes.position.count; g.setAttribute('aPart', new THREE.Float32BufferAttribute(new Float32Array(n).fill(part), 1)); g.deleteAttribute('uv'); parts.push(g); return g; };
  // bål: loftad med runda axlar
  const rings = [[0.45, 0.165, 0.125, 0.02], [0.62, 0.185, 0.13, 0.01], [0.82, 0.235, 0.13, 0], [0.94, 0.225, 0.115, 0], [1.0, 0.085, 0.075, 0.005]], seg = 8;
  const pos = [], idx = [];
  rings.forEach(([y, rx, rz, oz]) => { for (let i = 0; i < seg; i++) { const a = i / seg * Math.PI * 2; pos.push(Math.cos(a) * rx, y, Math.sin(a) * rz + oz); } });
  for (let j = 0; j < rings.length - 1; j++) for (let i = 0; i < seg; i++) { const a = j * seg + i, b = j * seg + (i + 1) % seg, c = a + seg, d = b + seg; idx.push(a, c, b, b, c, d); }
  const torso = new THREE.BufferGeometry(); torso.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); torso.setIndex(idx); torso.computeVertexNormals();
  tag(torso, PART.TORSO);
  // huvud: övre delen och bakhuvudet blir hår/mössa
  const head = new THREE.SphereGeometry(0.106, 7, 5); head.scale(0.92, 1.12, 1); head.translate(0, 1.14, 0.015);
  const hg = tag(head, PART.SKIN); {
    const p = hg.attributes.position, a = hg.attributes.aPart;
    for (let i = 0; i < p.count; i++) if (p.getY(i) > 1.175 || p.getZ(i) < -0.035) a.setX(i, PART.HAT);
  }
  for (const s of [-1, 1]) {
    const arm = new THREE.CylinderGeometry(0.056, 0.046, 0.36, 6, 1, true); arm.translate(s * 0.262, 0.79, 0.03); tag(arm, PART.ARM);
    const hand = new THREE.SphereGeometry(0.052, 4, 2); hand.translate(s * 0.262, 0.59, 0.03); tag(hand, PART.HAND);
  }
  const lap = new THREE.BoxGeometry(0.36, 0.15, 0.44); lap.translate(0, 0.50, 0.27); tag(lap, PART.LAP);
  const scarf = new THREE.CylinderGeometry(0.115, 0.15, 0.085, 8, 1, true); scarf.scale(1, 1, 0.82); scarf.translate(0, 0.985, 0.005); tag(scarf, PART.SCARF);
  const ban = new THREE.BoxGeometry(0.66, 0.13, 0.015, 5, 1, 1); ban.translate(0, 1.27, 0.27); tag(ban, PART.BANNER);
  return mergeGeometries(parts, false);
}

const HOME_JACKETS = [0x0f6a47, 0x0f6a47, 0x12805a, 0x0c5038, 0x0f6a47, 0x0d5c40, 0xf2c200, 0xe0b400];
const NEUTRAL = [0x15171a, 0x15171a, 0x1b2740, 0x2a2d31, 0x3b3f44, 0x3a4630, 0x5a1f24, 0x26343f, 0x6b6f73, 0x8a2a2a, 0xc9c2b0, 0x244a7a, 0x1d1d1d, 0x4a3a2a];
const AWAY_J = [0x111111, 0x111111, 0xf2b705, 0xf0f0f0, 0x222222];
const SKIN = [0xf1c9a5, 0xeebd98, 0xe5b08a, 0xf4d2b5, 0xd9a47c, 0xc68e63, 0x9a6845, 0x6f4a30];
const HAIR = [0x2a1d14, 0x4a3524, 0x6d5233, 0xb9955b, 0x15110e, 0x8c8c8c, 0xd8c9a0, 0x7a3b1c];
const HATS = [0x0f6a47, 0xffd000, 0x111111, 0x0f6a47, 0x2a2d31, 0x7a1f1f, 0xdddddd];

export function buildCrowd(scene) {
  const r = rng(1234);
  const pick = a => a[Math.floor(r() * a.length)];
  const seats = [];
  forEachSeat(s => seats.push(s));

  const uniforms = { uTime: { value: 0 }, uCheerHome: { value: 0 }, uCheerAway: { value: 0 }, uChant: { value: 0.5 }, uWave: { value: -1 }, uLift: { value: 0 } };
  const mat = new THREE.MeshLambertMaterial({ color: 0xffffff });
  mat.onBeforeCompile = sh => {
    Object.assign(sh.uniforms, uniforms);
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', `#include <common>
        attribute float aPart; attribute vec3 aCol; attribute vec3 aCol2; attribute vec3 aSkin; attribute vec4 aRnd; attribute float aS;
        uniform float uTime, uCheerHome, uCheerAway, uChant, uWave;
        varying vec3 vCrowd;`)
      .replace('#include <begin_vertex>', `
        vec3 p = position;
        float ph = aRnd.x * 6.2831;
        float cheer = aRnd.z > 0.5 ? uCheerHome : (aRnd.z < -0.5 ? uCheerAway : uCheerHome * 0.8);
        float devil = aRnd.w;
        // vågen: en puckel som går runt arenan
        float wd = abs(fract(aS - uWave + 0.5) - 0.5);
        float wave = uWave < 0.0 ? 0.0 : smoothstep(0.035, 0.0, wd) * step(-0.5, aRnd.z);
        float standing = max(max(devil, wave), smoothstep(0.30, 0.36, cheer * (0.55 + aRnd.y)));
        float chant = devil * uChant;
        float armUp = clamp(cheer * (0.35 + aRnd.y * 1.3) + wave + chant * step(0.45, fract(aRnd.x * 7.31)) * (0.55 + 0.45 * sin(uTime * 1.3 + ph * 0.2)), 0.0, 1.0);
        float jump = standing * (chant * 0.7 + cheer) * abs(sin(uTime * (3.2 + aRnd.y * 0.8) + ph * (1.0 - devil * 0.8))) * 0.13;
        if (aPart > 4.5 && aPart < 5.5) {
          p = mix(p, vec3(p.x * 0.8, 0.49 - (p.z - 0.05) * 1.02, 0.02 + (p.y - 0.5) * 0.8), standing);
        } else {
          p.y += standing * 0.41;
          float sway = sin(uTime * (0.5 + aRnd.y * 0.5) + ph) * 0.018 + sin(uTime * 2.1 + ph) * 0.03 * chant;
          p.x += sway * (p.y - 0.45) * 2.0;
          p.z += (1.0 - standing) * 0.02 * sin(uTime * 0.37 + ph * 3.0) * (p.y - 0.45);
          if (aPart > 2.5 && aPart < 4.5) {
            vec3 piv = vec3(sign(p.x) * 0.265, 0.95 + standing * 0.41, 0.0);
            vec3 v = p - piv;
            float clap = (1.0 - armUp) * cheer * 0.0;
            float a = -armUp * (2.3 + 0.5 * aRnd.y) + sin(uTime * (7.0 + aRnd.y * 3.0) + ph) * 0.22 * armUp - (1.0 - armUp) * (1.0 - standing) * 0.55;
            float ca = cos(a), sa = sin(a);
            v = vec3(v.x, v.y * ca - v.z * sa, v.y * sa + v.z * ca);
            float b = -sign(p.x) * armUp * 0.25;
            float cb = cos(b), sb = sin(b);
            v = vec3(v.x * cb - v.y * sb, v.x * sb + v.y * cb, v.z);
            p = piv + v;
          }
          if (aPart > 6.5) { float sh = step(0.5, abs(aRnd.z)) * step(0.5, fract(aRnd.x * 13.7)) * smoothstep(0.6, 0.9, armUp); p = mix(vec3(0.0, 1.0 + standing * 0.41, 0.0), p, sh); }
          p.y += jump;
        }
        vCrowd = aPart < 0.5 ? aCol : aPart < 1.5 ? aSkin : aPart < 2.5 ? aCol2 : aPart < 3.5 ? aCol : aPart < 4.5 ? aSkin : aPart < 5.5 ? vec3(0.07, 0.08, 0.11) + aCol * 0.08 : mix(aCol * 0.7, vec3(1.0, 0.82, 0.0), step(0.3, abs(aRnd.z)) * step(0.35, aRnd.y));
        if (aPart > 6.5) vCrowd = mix(vec3(1.0, 0.82, 0.0), aRnd.z < 0.0 ? vec3(0.05) : vec3(0.05, 0.42, 0.2), step(0.5, fract((position.x + 0.33) / 0.264 + 0.25))) * 2.4;
        vec3 transformed = p;`);
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vCrowd; uniform float uLift;')
      .replace('#include <color_fragment>', '#include <color_fragment>\ndiffuseColor.rgb *= vCrowd * 0.62 * (1.0 + uLift);');
  };

  const geo = personGeometry();
  const NSEC = 20;
  const buckets = new Map();
  for (const s of seats) {
    const key = s.tier * 100 + Math.floor((((s.s % PERIM) + PERIM) % PERIM) / PERIM * NSEC);
    if (!buckets.has(key)) buckets.set(key, []);
    buckets.get(key).push(s);
  }
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), v = new THREE.Vector3(), sc = new THREE.Vector3(), col = new THREE.Color();
  // stol: skal i ljus bok, grön klädsel på ryggens framsida och sitsens ovansida
  const seatPart = (g, face) => {
    const n = g.attributes.position.count, c = new Float32Array(n * 3), beech = new THREE.Color(0xc4a06c), green = new THREE.Color(0x1f6b4c);
    for (let i = 0; i < n; i++) (Math.floor(i / 4) === face ? green : beech).toArray(c, i * 3);
    g.setAttribute('color', new THREE.Float32BufferAttribute(c, 3)); return g;
  };
  const seatGeo = mergeGeometries([seatPart(new THREE.BoxGeometry(0.46, 0.44, 0.05).translate(0, 0.66, -0.2), 4), seatPart(new THREE.BoxGeometry(0.46, 0.06, 0.42).translate(0, 0.43, 0.0), 2)], false);
  const seatMat = new THREE.MeshLambertMaterial({ color: 0xffffff, vertexColors: true });
  const redSeatMat = new THREE.MeshLambertMaterial({ color: 0xb3222c });
  let count = 0, homeFans = 0, awayFans = 0;
  const group = new THREE.Group();
  for (const list of buckets.values()) {
    const n = list.length;
    const g = geo.clone();
    const aCol = new Float32Array(n * 3), aCol2 = new Float32Array(n * 3), aSkin = new Float32Array(n * 3), aRnd = new Float32Array(n * 4), aS = new Float32Array(n);
    const mesh = new THREE.InstancedMesh(g, mat, n);
    const noSeat = s => (s.zone === 'devils' && s.tier === 0) || s.bench;
    const seatList = list.filter(s => !noSeat(s) && !s.red), redList = list.filter(s => s.red);
    const seatMesh = new THREE.InstancedMesh(seatGeo, seatMat, seatList.length), redMesh = new THREE.InstancedMesh(seatGeo, redSeatMat, redList.length);
    let ri = 0;
    let si = 0;
    list.forEach((s, i) => {
      const devil = s.zone === 'devils' && s.tier === 0 ? 1 : 0;
      const kid = r() < 0.06 && !devil;
      const h = kid ? 0.7 + r() * 0.1 : 0.93 + r() * 0.14;
      q.setFromAxisAngle(up, s.phi + Math.PI + (r() - 0.5) * 0.25);
      v.set(s.x + (r() - 0.5) * 0.04, s.y, s.z); sc.set(0.94 + r() * 0.14, h, 0.95 + r() * 0.1);
      m4.compose(v, q, sc); mesh.setMatrixAt(i, m4);
      let jacket, side;
      if (s.zone === 'away') { jacket = pick(AWAY_J); side = -1; awayFans++; }
      else if (s.zone === 'devils' || s.zone === 'home') { jacket = r() < 0.86 ? pick(HOME_JACKETS) : 0x151515; side = 1; homeFans++; }
      else if (r() < 0.34) { jacket = pick(HOME_JACKETS); side = 1; homeFans++; }
      else { jacket = pick(NEUTRAL); side = 0; }
      col.setHex(jacket); col.offsetHSL((r() - 0.5) * 0.02, (r() - 0.5) * 0.1, (r() - 0.5) * 0.06); col.toArray(aCol, i * 3);
      const hat = r() < (side !== 0 ? 0.5 : 0.3);
      col.setHex(hat ? (side < 0 ? pick([0x111111, 0xf2b705]) : pick(HATS)) : pick(HAIR)); col.toArray(aCol2, i * 3);
      col.setHex(pick(SKIN)); col.offsetHSL(0, 0, (r() - 0.5) * 0.05); col.toArray(aSkin, i * 3);
      aRnd.set([r(), r(), side, devil], i * 4);
      if (s.tier === 0 && s.row >= 5 && s.zone !== 'devils') for (const arr of [aCol, aCol2, aSkin]) for (let k = 0; k < 3; k++) arr[i * 3 + k] *= 0.62 + (7 - s.row) * 0.08;
      aS[i] = (((s.s % PERIM) + PERIM) % PERIM) / PERIM;
      if (!noSeat(s)) {
        q.setFromAxisAngle(up, s.phi + Math.PI); v.set(s.x, s.y, s.z); sc.set(1, 1, 1); m4.compose(v, q, sc);
        if (s.red) redMesh.setMatrixAt(ri++, m4); else seatMesh.setMatrixAt(si, m4);
        if (!s.red) si++;
      }
    });
    for (const [name, arr, size] of [['aCol', aCol, 3], ['aCol2', aCol2, 3], ['aSkin', aSkin, 3], ['aRnd', aRnd, 4], ['aS', aS, 1]]) g.setAttribute(name, new THREE.InstancedBufferAttribute(arr, size));
    mesh.computeBoundingSphere(); mesh.boundingSphere.radius += 1;
    seatMesh.computeBoundingSphere(); if (redList.length) { redMesh.computeBoundingSphere(); redMesh.matrixAutoUpdate = false; group.add(redMesh); }
    mesh.matrixAutoUpdate = seatMesh.matrixAutoUpdate = false;
    group.add(mesh); if (seatList.length) group.add(seatMesh);
    count += n;
  }
  scene.add(group);

  // ── Green Devils flaggor ──
  const flags = [];
  const flagTex = kind => {
    const c = document.createElement('canvas'); c.width = 256; c.height = 160; const g = c.getContext('2d');
    g.fillStyle = '#0f7a3e'; g.fillRect(0, 0, 256, 160);
    g.fillStyle = '#ffd000';
    if (kind === 0) { g.fillRect(74, 0, 36, 160); g.fillRect(0, 62, 256, 36); }
    else if (kind === 1) { g.fillRect(0, 0, 256, 53); g.fillRect(0, 107, 256, 53); }
    else { g.fillRect(0, 0, 128, 160); g.fillStyle = '#0f7a3e'; g.font = '700 70px Antonio'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('GD', 64, 84); }
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
  };
  const fr = rng(77);
  for (let i = 0; i < 9; i++) {
    const row = 1 + Math.floor(fr() * 8);
    const p = { x: TERRACE.xF - TERRACE.tread * row - 0.45, z: TERRACE.zT * 2 * (0.06 + 0.88 * i / 8 - 0.5) }, y = TERRACE.y0 + TERRACE.riser * row;
    const w = 2.3 + fr() * 0.8, h = w * 0.62;
    if (Math.abs(p.z) < 7) continue;
    const geoF = new THREE.PlaneGeometry(w, h, 12, 5); geoF.translate(w / 2, 0, 0);
    const fl = new THREE.Mesh(geoF, new THREE.MeshLambertMaterial({ map: flagTex(i % 3), side: THREE.DoubleSide }));
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.018, 3.6, 5).translate(0, 1.8, 0), new THREE.MeshLambertMaterial({ color: 0x222222 }));
    const g = new THREE.Group(); g.position.set(p.x, y + 0.9, p.z); g.rotation.y = fr() * 6.28;
    fl.position.y = 3.6 - h / 2; g.add(pole, fl); scene.add(g);
    flags.push({ g, fl, base: geoF.attributes.position.array.slice(), ph: fr() * 6.28, sp: 0.8 + fr() * 0.6, w });
  }

  function update(t, dt) {
    uniforms.uTime.value = t;
    for (const f of flags) {
      const sw = Math.sin(t * f.sp + f.ph);
      f.g.rotation.z = sw * 0.42; f.g.rotation.x = Math.cos(t * f.sp * 0.9 + f.ph) * 0.2;
      const p = f.fl.geometry.attributes.position, b = f.base;
      for (let i = 0; i < p.count; i++) {
        const x = b[i * 3], k = x / f.w;
        p.setZ(i, Math.sin(x * 2.6 - t * 6 * f.sp + f.ph) * 0.22 * k + sw * 0.5 * k * k);
        p.setY(i, b[i * 3 + 1] - Math.abs(sw) * 0.25 * k * k);
      }
      p.needsUpdate = true;
    }
  }
  return { uniforms, update, count, homeFans, awayFans, group };
}
