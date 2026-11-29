// Huset: läktarbetong, väggar, limträbågar, innertak, ventilation, armaturer, mediaskärm, vepor, skyltar.
import * as THREE from 'three';
import { RL, RW, PERIM, S, SX, ARC, sweep, box, cyl, Batch, pt, sAtSideP } from './geo.js';
import { LOWER, UPPER, LOWER_TOP, UPPER_TOP, WALL_MID, WALL_OUT, HW, HL, EAVE, APEX, roofY, UP_SEGS, LOW_SEGS, CAM_PLATFORM, TERRACE, CORNER, ENDSTAND } from './stands.js';
import { roofTexture, woodTexture, concreteTexture, blockTexture, slatTexture, loungeWindowTexture, heartBannerTexture, loungeSignTexture, emblemTexture, ledTextTexture, wordmarkTexture, bannerTexture, signTexture, hangBannerTexture, LedStrip, ScreenBoard } from './textures.js';

export function makeMaterials() {
  const L = (c, o = {}) => new THREE.MeshLambertMaterial({ color: c, ...o });
  const conc = concreteTexture();
  return {
    kick: L(0xf2c400), boardWhite: L(0xf4f4f2), boardCap: L(0x1d4fb0), rubber: L(0x26292b), apron: L(0x6b6f73),
    alu: new THREE.MeshStandardMaterial({ color: 0xc9ced2, metalness: 0.7, roughness: 0.35 }),
    glass: new THREE.MeshStandardMaterial({ color: 0xdff2f2, transparent: true, opacity: 0.07, roughness: 0.05, metalness: 0.0, side: THREE.DoubleSide, depthWrite: false, envMapIntensity: 1.6 }),
    benchWood: L(0x2c3a33), goalRed: L(0xd3202c), goalWhite: L(0xf0f0f0),
    concrete: L(0x4c5054, { map: conc }), concreteDark: L(0x3a3f43), stairYellow: L(0xd9b100),
    wall: L(0xaba79d), wallGrey: L(0x9da3a6), wallDark: L(0x2a2e31), green: L(0x0f5a41),
    wood: L(0x8c7064, { map: woodTexture() }), woodLight: L(0xd9bd8e), duct: new THREE.MeshStandardMaterial({ color: 0x9ca3a8, metalness: 0.55, roughness: 0.62 }),
    black: L(0x111214), steel: L(0x4a4f54), seat: L(0x1c6a4a), seat2: L(0xb58a1e),
    white: L(0xe3e0d8), terrace: L(0xb9bbbd, { map: conc }), teal: L(0x0b7a80), block: L(0xffffff, { map: blockTexture() }), slat: L(0xffffff, { map: slatTexture() }), brick: L(0x9a5638), cloth: L(0xffffff, { side: THREE.DoubleSide, emissive: 0x77756f }),
  };
}

export function buildArena(scene, M) {
  const out = {};
  const B = new Batch();

  // ── golv ──
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(HL * 2 + 4, HW * 2 + 4), M.concreteDark);
  floor.rotation.x = -Math.PI / 2; floor.position.y = -0.02; scene.add(floor);

  // ── nedre läktaren, runt om ──
  const lp = [[LOWER.d0, 0.012], [LOWER.d0, LOWER.y0]];
  for (let i = 0; i < LOWER.rows; i++) { lp.push([LOWER.d0 + LOWER.tread * (i + 1), LOWER.y0 + LOWER.riser * i]); lp.push([LOWER.d0 + LOWER.tread * (i + 1), LOWER.y0 + LOWER.riser * (i + 1)]); }
  lp.push([WALL_MID, LOWER_TOP.y]);
  for (const [a, b] of LOW_SEGS) B.add(M.concrete, sweep(lp, a, b, { vMeters: true, uScale: 0.5 }));
  // sargnära front i grönt
  for (const [a, b] of LOW_SEGS) B.add(M.green, sweep([[LOWER.d0 - 0.01, 0.012], [LOWER.d0 - 0.01, LOWER.y0 + 0.02]], a, b));
  // väggen bakom nedre läktaren: under balkongen mörk, vid +x-gaveln hela vägen upp
  for (const [a, b] of UP_SEGS) B.add(M.wallDark, sweep([[WALL_MID, LOWER_TOP.y], [WALL_MID, UPPER.fasciaY[0]]], a, b));
  // dörröppningar (mörka) i väggen
  for (let s = 6; s < LOW_SEGS[1][1] - 2; s += 13.5) { if (!LOW_SEGS.some(([a, b]) => s > a + 1.5 && s < b - 1.5)) continue; const q = pt(s, WALL_MID - 0.03); B.add(M.black, box(2.0, 2.1, 0.06, q.x, LOWER_TOP.y + 1.05, q.z, q.phi)); }

  // ── övre läktaren (U) ──
  const up = [[UPPER.dFront + 0.16, UPPER.fasciaY[1]], [UPPER.dFront + 0.16, UPPER.y0], [UPPER.d0 + UPPER.tread, UPPER.y0]];
  for (let i = 1; i < UPPER.rows; i++) { up.push([UPPER.d0 + UPPER.tread * i, UPPER.y0 + UPPER.riser * i]); up.push([UPPER.d0 + UPPER.tread * (i + 1), UPPER.y0 + UPPER.riser * i]); }
  up.splice(2, 1, [UPPER.d0 + UPPER.tread, UPPER.y0]);
  // bygg om profilen stegvis (sättsteg, plansteg …)
  const up2 = [[UPPER.dFront + 0.16, UPPER.fasciaY[1]], [UPPER.dFront + 0.16, UPPER.y0]];
  for (let i = 0; i < UPPER.rows; i++) { up2.push([UPPER.d0 + UPPER.tread * (i + 1), UPPER.y0 + UPPER.riser * i]); up2.push([UPPER.d0 + UPPER.tread * (i + 1), UPPER.y0 + UPPER.riser * (i + 1)]); }
  up2.push([WALL_OUT, UPPER_TOP.y]);
  out.ribbon = new LedStrip(4096, 56, [['ribbon', 0], ['goal', 0], ['goalAway', 0]]);
  out.ribbonMat = new THREE.MeshBasicMaterial({ map: out.ribbon.texture, toneMapped: false }); out.ribbonMat.color.setScalar(1.0);
  const G = new Batch();
  for (const [u0, u1] of UP_SEGS) {
    B.add(M.concrete, sweep(up2, u0, u1, { vMeters: true, uScale: 0.5 }));
    B.add(M.wall, sweep([[WALL_OUT, UPPER_TOP.y], [WALL_OUT, APEX + 1]], u0, u1));
    B.add(M.wallGrey, sweep([[WALL_OUT - 0.02, UPPER_TOP.y], [WALL_OUT - 0.02, UPPER_TOP.y + 1.1]], u0, u1));
    // balkongens undersida och krön
    B.add(M.wallDark, sweep([[WALL_MID, UPPER.fasciaY[0]], [UPPER.dFront, UPPER.fasciaY[0]]], u0, u1, { flip: true }));
    B.add(M.teal, sweep([[UPPER.dFront, UPPER.fasciaY[1]], [UPPER.dFront + 0.16, UPPER.fasciaY[1]]], u0, u1));
    // LED-bandet på balkongfronten
    const rib = new THREE.Mesh(sweep([[UPPER.dFront, UPPER.fasciaY[0]], [UPPER.dFront, UPPER.fasciaY[1]]], u0, u1, { uScale: -3 / PERIM }), out.ribbonMat);
    rib.matrixAutoUpdate = false; scene.add(rib);
    // glasräcke
    G.add(M.glass, sweep([[UPPER.dFront + 0.08, UPPER.fasciaY[1]], [UPPER.dFront + 0.08, UPPER.fasciaY[1] + 0.62]], u0, u1));
    B.add(M.alu, sweep([[UPPER.dFront + 0.05, UPPER.fasciaY[1] + 0.62], [UPPER.dFront + 0.05, UPPER.fasciaY[1] + 0.66], [UPPER.dFront + 0.11, UPPER.fasciaY[1] + 0.66], [UPPER.dFront + 0.11, UPPER.fasciaY[1] + 0.62]], u0, u1));
  }
  // trappsteg i gult i gångarna hoppas över – bar betong räcker på tv-avstånd

  // ── kamerabalkong (övre +z) ──
  const py = UPPER.y0 + UPPER.riser * (CAM_PLATFORM.rows[0]) + 0.02, pd0 = UPPER.d0 + UPPER.tread * CAM_PLATFORM.rows[0], pd1 = UPPER.d0 + UPPER.tread * (CAM_PLATFORM.rows[1] + 1);
  B.add(M.steel, box(CAM_PLATFORM.x1 - CAM_PLATFORM.x0, 0.12, pd1 - pd0, 0, py + 0.9, RW / 2 + (pd0 + pd1) / 2));
  B.add(M.black, box(CAM_PLATFORM.x1 - CAM_PLATFORM.x0, 0.9, 0.06, 0, py + 0.45, RW / 2 + pd0));
  out.camPlatform = { y: py + 0.96, z: RW / 2 + pd0 + 0.7 };
  for (const x of [-2.2, 0, 2.2]) {
    const z = RW / 2 + pd0 + 0.7, y = py + 0.96;
    B.add(M.black, cyl(0.03, 1.3, x, y + 0.65, z), box(0.5, 0.32, 0.9, x, y + 1.5, z - 0.1), cyl(0.11, 0.5, x, y + 1.5, z - 0.75, 'z', 12));
  }

  // ── tak: limträbågar ──
  const HWr = HW + 0.4;
  const beamShape = new THREE.Shape();
  const N = 40, depth = 0.9;
  for (let i = 0; i <= N; i++) { const z = -HWr + 2 * HWr * i / N; const y = roofY(z); if (i === 0) beamShape.moveTo(z, y); else beamShape.lineTo(z, y); }
  for (let i = N; i >= 0; i--) { const z = -HWr + 2 * HWr * i / N; beamShape.lineTo(z, roofY(z) - depth); }
  const arches = [];
  for (let x = -HL + 2.6; x <= HL - 2; x += 6.0) arches.push(x);
  out.arches = arches;
  for (const x of arches) {
    const g = new THREE.ExtrudeGeometry(beamShape, { depth: 0.24, bevelEnabled: false, steps: 1 });
    g.rotateY(Math.PI / 2); g.translate(x - 0.12, 0, 0);
    // uv längs bågen
    const p = g.attributes.position, uv = g.attributes.uv;
    for (let i = 0; i < p.count; i++) uv.setXY(i, p.getZ(i) / 3, p.getY(i) / 1.2);
    B.add(M.wood, g);
    for (const sgn of [-1, 1]) B.add(M.wallGrey, box(0.42, EAVE, 0.5, x, EAVE / 2, sgn * (HW - 0.2)));
  }
  // ljusare sneda strävor mellan bågarna: ett kryss i varje fack på båda sidor
  for (let i = 0; i < arches.length - 1; i++) for (const sgn of [-1, 1]) {
    const xa = arches[i], xb = arches[i + 1], zl = sgn * 20.5, zh = sgn * 8.5, yl = roofY(zl) - depth + 0.1, yh = roofY(zh) - depth + 0.35;
    B.add(M.woodLight, rod([xa, yl, zl], [xb, yh, zh], 0.15, 4), rod([xb, yl, zl], [xa, yh, zh], 0.15, 4));
  }
  // innertak
  {
    const nz = 48, pos = [], uv = [], idx = [], nor = [];
    for (let i = 0; i <= nz; i++) {
      const z = -HWr + 2 * HWr * i / nz, y = roofY(z) + 0.02;
      const sl = -2 * (APEX - EAVE) * z / (HW * HW), l = Math.hypot(1, sl);
      for (const x of [-HL - 1, HL + 1]) { pos.push(x, y, z); nor.push(0, -1 / l, sl / l); uv.push(x / 2.5, z / 2.4); }
    }
    for (let i = 0; i < nz; i++) { const a = i * 2; idx.push(a, a + 2, a + 1, a + 1, a + 2, a + 3); }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx);
    out.ceilMat = new THREE.MeshLambertMaterial({ map: roofTexture(), side: THREE.DoubleSide, emissive: 0x4a463c });
    const m = new THREE.Mesh(g, out.ceilMat); m.matrixAutoUpdate = false; scene.add(m);
  }
  // gavlar ovanför läktarna (rak vägg i husets ändar)
  for (const sgn of [-1, 1]) B.add(M.wall, box(0.3, APEX + 1, HW * 2 + 1, sgn * (HL + 0.2), (APEX + 1) / 2, 0));
  for (const sgn of [-1, 1]) B.add(M.wall, box(HL * 2 + 1, APEX + 1, 0.3, 0, (APEX + 1) / 2, sgn * (HW + 0.25)));

  // ── ventilation: två stora spirorör längs långsidorna + munstycken ──
  for (const sgn of [-1, 1]) {
    const z = sgn * 23.5, y = roofY(z) - depth - 0.75;
    B.add(M.duct, cyl(0.55, HL * 2 - 8, 0, y, z, 'x', 20));
    for (let x = -HL + 5; x <= HL - 5; x += 5) B.add(M.steel, cyl(0.012, 0.9, x, y + 0.95, z, 'y', 4));
    for (let x = -HL + 6; x <= HL - 6; x += 3.1) {
      B.add(M.duct, cyl(0.2, 0.7, x, y - 0.5, z - sgn * 0.45, 'y', 10).rotateX(0), cyl(0.57, 0.06, x + 1.5, y, z, 'x', 20));
    }
    // mindre rör över övre läktaren
    const z2 = sgn * 29.5, y2 = roofY(z2) - depth - 0.45;
    B.add(M.duct, cyl(0.3, HL * 2 - 12, 0, y2, z2, 'x', 12));
  }

  // ── armaturer ──
  const fixGeo = new THREE.BoxGeometry(1.7, 0.1, 0.42), housingGeo = new THREE.BoxGeometry(1.8, 0.16, 0.5);
  out.lightMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(5.5, 5.4, 5.0), toneMapped: false });
  const spots = [];
  for (let i = 0; i < arches.length - 1; i++) {
    const x = (arches[i] + arches[i + 1]) / 2;
    if (Math.abs(x) > RL / 2 + 6) continue;
    for (const z of [-13.2, -7.9, -2.6, 2.6, 7.9, 13.2]) spots.push([x, roofY(z) - depth - 0.5, z]);
  }
  const fix = new THREE.InstancedMesh(fixGeo, out.lightMat, spots.length), hou = new THREE.InstancedMesh(housingGeo, M.black, spots.length);
  const m4 = new THREE.Matrix4();
  spots.forEach(([x, y, z], i) => { m4.makeTranslation(x, y, z); fix.setMatrixAt(i, m4); m4.makeTranslation(x, y + 0.1, z); hou.setMatrixAt(i, m4); });
  scene.add(fix, hou);
  for (const [x, y, z] of spots) B.add(M.steel, cyl(0.015, roofY(z) - depth - y, x - 0.7, (y + roofY(z) - depth) / 2 + 0.1, z, 'y', 4), cyl(0.015, roofY(z) - depth - y, x + 0.7, (y + roofY(z) - depth) / 2 + 0.1, z, 'y', 4));
  // svagare ljus över läktarna
  out.standLightMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(2.2, 2.1, 1.9), toneMapped: false });
  const sl = [];
  for (let i = 0; i < arches.length - 1; i += 1) { const x = (arches[i] + arches[i + 1]) / 2; for (const z of [-20.5, 20.5]) sl.push([x, roofY(z) - depth - 0.25, z]); }
  const slm = new THREE.InstancedMesh(new THREE.BoxGeometry(1.2, 0.06, 0.22), out.standLightMat, sl.length);
  sl.forEach(([x, y, z], i) => { m4.makeTranslation(x, y, z); slm.setMatrixAt(i, m4); }); scene.add(slm);

  // svarta trossar längs rinken som armaturerna sitter på
  for (const z of [-13.2, -7.9, -2.6, 2.6, 7.9, 13.2]) { const y = roofY(z) - depth - 0.32; B.add(M.black, box(RL + 10, 0.1, 0.1, 0, y, z - 0.3), box(RL + 10, 0.1, 0.1, 0, y, z + 0.3)); }
  buildDevilsEnd(scene, M, B, out, depth);
  buildEastEnd(scene, M, B, out, depth);

  // ── högtalare (line arrays) och ljusrigg ──
  for (const [x, z] of [[-27.5, -5.5], [-27.5, 5.5], [-9.6, -8.5], [-17, 8], [0, -9.5], [0, 9.5], [17, -8], [17, 8]]) {
    const y = 12.4;
    for (let k = 0; k < 5; k++) B.add(M.black, box(1.0, 0.36, 0.62, x, y - k * 0.38, z + Math.sign(z) * k * 0.05, 0, Math.sign(z) * (0.1 + k * 0.07)));
    B.add(M.steel, cyl(0.012, roofY(z) - depth - y, x, (y + roofY(z) - depth) / 2 + 0.15, z, 'y', 4));
  }
  // fyrkantig tross över mittisen med rörliga huvuden
  const ty = 13.6;
  for (const sgn of [-1, 1]) {
    B.add(M.steel, box(18, 0.3, 0.3, 0, ty, sgn * 6), box(0.3, 0.3, 12, sgn * 9, ty, 0));
    for (let x = -8; x <= 8; x += 2) B.add(M.black, cyl(0.16, 0.42, x, ty - 0.4, sgn * 6, 'y', 8));
    for (const sz of [-1, 1]) B.add(M.steel, cyl(0.012, roofY(6) - depth - ty, sgn * 9, (ty + roofY(6) - depth) / 2, sz * 6, 'y', 4));
  }

  // ── mediaskärmen på +x-gaveln är ersatt av mediakuben över mittisen (src/cube.js) ──
  // show.js ritar fortfarande till world.arena.screen varje bildruta; en tom mottagare ligger kvar tills det anropet är borta.
  out.screen = { draw() {} };

  // ── vepor ──
  // Fem hedersvepor på en gemensam stång tvärs över rinken, över −x-halvan. Läses från mittisen mot
  // Green Devils-gaveln: SM GULD 1987 längst till vänster (+z), sedan 27, 9, 23, 17.
  {
    const list = [['SM GULD', '1987', 'title'], ['ÖKVIST', '27'], ['BELIAVSKI', '9'], ['BULLEN', '23'], ['SUNDSTRÖM', '17']];
    const bx = -12.4, rodY = 14.55, gap = 0.38, total = 1.32 + 4 * 1.16 + 4 * gap;
    let z = total / 2;
    for (const [top, big, kind] of list) {
      const w = kind ? 1.32 : 1.16, h = kind ? 3.0 : 2.67;
      const mat = new THREE.MeshLambertMaterial({ map: bannerTexture(top, big, kind), emissive: 0x0a120e });
      for (const back of [0, 1]) {                       // tryck på båda sidor, rättvänt från båda håll
        const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat);
        m.position.set(bx + (back ? -0.01 : 0.01), rodY - 0.05 - h / 2, z - w / 2); m.rotation.y = back ? -Math.PI / 2 : Math.PI / 2;
        m.matrixAutoUpdate = false; m.updateMatrix(); scene.add(m);
      }
      B.add(M.steel, box(0.035, 0.035, w, bx, rodY - 0.05 - h, z - w / 2));
      z -= w + gap;
    }
    const zr = total / 2 + 0.5;
    B.add(M.steel, cyl(0.02, zr * 2, bx, rodY, 0, 'z', 6));
    for (const wz of [-zr + 0.3, 0, zr - 0.3]) B.add(M.steel, cyl(0.008, roofY(wz) - rodY, bx, (rodY + roofY(wz)) / 2, wz, 'y', 4));
    out.banners = { x: bx, z0: -zr, z1: zr, y: rodY };
  }

  // ── skyltar på bakväggarna ──
  let si = out.signNext || 0;
  const sign = (x, y, z, ry, w = 5.2, h = 1.25) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshLambertMaterial({ map: signTexture(si++), emissive: 0x222222 }));
    m.position.set(x, y, z); m.rotation.y = ry; m.matrixAutoUpdate = false; m.updateMatrix(); scene.add(m);
  };
  for (let i = 0; i < arches.length - 1; i++) {
    const x = (arches[i] + arches[i + 1]) / 2; if (Math.abs(x) > 26) continue;
    sign(x, UPPER_TOP.y + 2.0, -(HW - 0.1), 0); sign(x, UPPER_TOP.y + 2.0, HW - 0.1, Math.PI);
  }

  B.build(scene);
  out.glass = G.build(scene, { renderOrder: 5 });
  return out;
}

// ── hjälp för gavelbygget ──
function prismZ(poly, z0, z1) {                 // tvärsnitt [[x, y], …] draget längs z
  const g = new THREE.ExtrudeGeometry(new THREE.Shape(poly.map(([x, y]) => new THREE.Vector2(x, y))), { depth: z1 - z0, bevelEnabled: false, steps: 1 });
  g.translate(0, 0, z0); return g;
}
function prismX(poly, x0, x1) {                 // tvärsnitt [[z, y], …] draget längs x
  const g = new THREE.ExtrudeGeometry(new THREE.Shape(poly.map(([z, y]) => new THREE.Vector2(-z, y))), { depth: x1 - x0, bevelEnabled: false, steps: 1 });
  g.rotateY(Math.PI / 2); g.translate(x0, 0, 0); return g;
}
const _y = new THREE.Vector3(0, 1, 0);
function rod(a, b, r = 0.025, seg = 6) {        // rör mellan två punkter
  const d = new THREE.Vector3(b[0] - a[0], b[1] - a[1], b[2] - a[2]), len = d.length();
  const g = new THREE.CylinderGeometry(r, r, len, seg, 1, false);
  g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(_y, d.normalize()));
  g.translate((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2);
  return g;
}
const ball = (r, x, y, z) => new THREE.SphereGeometry(r, 14, 10).translate(x, y, z);

// ── −x-gaveln (Green Devils): ståplatsläktare med gång framför, hörnblock, gavelvägg, rör, vepa ──
function buildDevilsEnd(scene, M, B, out, depth) {
  const T = TERRACE, hw = T.aisleW / 2, sy = i => T.y0 + T.riser * i;
  const zB = RW / 2 + WALL_MID, zLow = RW / 2 + LOWER_TOP.d, zFront = RW / 2 + LOWER.d0;   // 26, 23.31, 16.75
  // golvet i gången och hörnen
  B.add(M.apron, sweep([[LOWER.d0, 0.01], [13, 0.01]], S.c3[0], PERIM));

  // betongstegen: raka tvärs över, med nedsänkta trappor ner till gången
  const stepPts = from => {
    const a = [];
    for (let i = from; i < T.rows; i++) { a.push([T.xF - T.tread * i, sy(i)]); a.push([T.xF - T.tread * (i + 1), sy(i)]); }
    a.push([T.xB, T.yTop], [T.xW, T.yTop], [T.xW, 0]);
    return a;
  };
  const plain = [[T.xF, 0], ...stepPts(0)];
  const nS = 15, xS0 = T.xF + T.stairOut, run = T.stairOut + T.stairRows * T.tread, tr = run / nS, rise = sy(T.stairRows) / nS;
  const stair = [[xS0, 0]];
  for (let k = 0; k < nS; k++) { stair.push([xS0 - tr * k, rise * (k + 1)]); if (k < nS - 1) stair.push([xS0 - tr * (k + 1), rise * (k + 1)]); }
  stair.push(...stepPts(T.stairRows));
  const segs = [];
  let z = -T.zT;
  for (const s of T.stairs) { if (s - hw - z > 0.05) segs.push([z, s - hw]); z = Math.min(T.zT, s + hw); }
  if (T.zT - z > 0.05) segs.push([z, T.zT]);
  for (const [a, b] of segs) {
    B.add(M.terrace, prismZ(plain, a, b));
    // vit front med uppstick och svart räcke
    B.add(M.white, box(0.08, T.y0 + 0.22, b - a, T.xF + 0.035, (T.y0 + 0.22) / 2, (a + b) / 2));
    for (const h of [0.62, 1.1]) B.add(M.black, rod([T.xF - 0.03, T.y0 + h, a], [T.xF - 0.03, T.y0 + h, b], 0.024));
    const n = Math.max(1, Math.round((b - a) / 1.6));
    for (let i = 0; i <= n; i++) { const zz = a + (b - a) * i / n; B.add(M.black, rod([T.xF - 0.03, T.y0 + 0.2, zz], [T.xF - 0.03, T.y0 + 1.1, zz], 0.022)); }
  }
  for (const s of T.stairs) {
    B.add(M.terrace, prismZ(stair, Math.max(-T.zT, s - hw), Math.min(T.zT, s + hw)));
    for (const sg of [-1, 1]) {
      const zc = s + sg * (hw + 0.07), hTop = sy(T.stairRows) + 0.08;
      if (Math.abs(zc) < T.zT) B.add(M.white, box(run, hTop, 0.14, xS0 - run / 2, hTop / 2, zc));
      const zr = s + sg * (hw - 0.07);
      B.add(M.black, rod([xS0, 0.95, zr], [T.xF - T.stairRows * T.tread, sy(T.stairRows) + 0.95, zr], 0.022), rod([xS0, 0, zr], [xS0, 0.95, zr], 0.022));
    }
  }
  // ledstänger uppför gångarna
  const yAt = d => T.y0 + T.riser * d / T.tread;
  for (const a of T.aisles) {
    const d0 = T.stairs.includes(a) ? T.stairRows * T.tread + 0.35 : 0.45, d1 = T.rows * T.tread - 0.25;
    B.add(M.black, rod([T.xF - d0, yAt(d0) + 0.75, a], [T.xF - d1, yAt(d1) + 0.75, a], 0.024));
    for (let d = d0; d <= d1 + 0.01; d += (d1 - d0) / 4) B.add(M.black, rod([T.xF - d, sy(Math.floor(d / T.tread)), a], [T.xF - d, yAt(d) + 0.75, a], 0.02));
  }
  // störtskydd: korta svarta lutningsräcken, förskjutna steg för steg
  const bays = [];
  for (let i = 0; i < T.aisles.length - 1; i++) bays.push([T.aisles[i] + hw + 0.15, T.aisles[i + 1] - hw - 0.15]);
  [1, 3, 5, 7, 9].forEach((row, k) => {
    const x = T.xF - T.tread * row - 0.1, y = sy(row);
    for (const [a, b] of bays) {
      const w = b - a, parts = k % 2 === 0 ? [[0.3, 0.3 + w * 0.37], [w * 0.55, w - 0.3]] : [[w * 0.26, w * 0.74]];
      for (const [p, q] of parts) {
        B.add(M.black, rod([x, y + 1.05, a + p], [x, y + 1.05, a + q], 0.03));
        for (const zz of [a + p + 0.12, (2 * a + p + q) / 2, a + q - 0.12]) B.add(M.black, rod([x, y, zz], [x, y + 1.05, zz], 0.024));
      }
    }
  });

  const cornerSigns = [];
  for (const sg of [-1, 1]) {
    const Z = v => sg * v;
    // läktarens vita sidomur med sluttande krön
    const zw = sg > 0 ? [T.zT, T.zT + 0.18] : [-T.zT - 0.18, -T.zT];
    B.add(M.white, prismZ([[xS0, 0], [xS0, T.y0 + 1.1], [T.xF, T.y0 + 1.1], [T.xB, T.yTop + 1.1], [T.xW, T.yTop + 1.1], [T.xW, 0]], zw[0], zw[1]));
    // hörnblock: vitt, med planet bakom långsidans nedre läktare som fortsätter runt hörnet
    const blk = (x0, x1, za, zb, h) => {
      B.add(M.white, box(x1 - x0, h, zb - za, (x0 + x1) / 2, h / 2, Z((za + zb) / 2)));
      B.add(M.terrace, box(x1 - x0, 0.04, zb - za, (x0 + x1) / 2, h + 0.02, Z((za + zb) / 2)));
    };
    blk(T.xW, CORNER.xL, zLow, zB, LOWER_TOP.y);
    // räcke på planets kant mot hörnets golv, mörk dörr och skylt på hörnväggen
    for (const h of [0.55, 1.05]) B.add(M.black, rod([xS0, LOWER_TOP.y + h, Z(zLow + 0.06)], [CORNER.xS, LOWER_TOP.y + h, Z(zLow + 0.06)], 0.024));
    for (let x = xS0; x <= CORNER.xS + 0.01; x += (CORNER.xS - xS0) / 5) B.add(M.black, rod([x, LOWER_TOP.y, Z(zLow + 0.06)], [x, LOWER_TOP.y + 1.05, Z(zLow + 0.06)], 0.022));
    cornerSigns.push([-29.5, 8.6, Z(zB - 0.04), sg > 0 ? Math.PI : 0]);
    // hörntrappan upp från gången, med vit sluttande mur mot hörnet
    const nC = 10, zs = zFront + 0.2, tc = (zLow - zs) / nC, rc = LOWER_TOP.y / nC, st = [[Z(zs), 0]];
    for (let k = 0; k < nC; k++) { st.push([Z(zs + tc * k), rc * (k + 1)]); st.push([Z(zs + tc * (k + 1)), rc * (k + 1)]); }
    st.push([Z(zLow), 0]);
    B.add(M.terrace, prismX(st, CORNER.xS + 0.18, CORNER.xL - 0.2));
    B.add(M.white, prismX([[Z(zs - 0.3), 0], [Z(zs - 0.3), 1.0], [Z(zLow), LOWER_TOP.y + 1.0], [Z(zLow), 0]], CORNER.xS, CORNER.xS + 0.18));
    B.add(M.black, rod([CORNER.xS + 0.3, 0.95, Z(zs)], [CORNER.xS + 0.3, LOWER_TOP.y + 0.95, Z(zLow)], 0.024));
    // långsidans nedre läktare slutar mot en vit mur som följer lutningen
    B.add(M.white, prismX([[Z(zFront), 0], [Z(zFront), LOWER.y0 + 0.9], [Z(zLow), LOWER_TOP.y + 0.9], [Z(zLow), 0]], CORNER.xL - 0.2, CORNER.xL));
    // balkongens slut: petrolfärgad front runt gaveln, vit vägg bakom
    B.add(M.teal, prismX([[Z(zLow - 0.08), UPPER.fasciaY[0]], [Z(zLow - 0.08), UPPER.fasciaY[1] + 0.7], [Z(zB + 0.05), UPPER.y0 + UPPER.riser * 2 + 1.0], [Z(zB + 0.05), UPPER.fasciaY[0]]], CORNER.xL - 0.22, CORNER.xL));
    // hörnet är öppet: planet fortsätter in i en mörk foajé under ett vitt väggband
    const yBulk = 7.2, zO = HW + 0.1, xa = T.xW, xb = CORNER.xL - 0.3, xm = (xa + xb) / 2, zm = Z((zB + zO) / 2);
    B.add(M.concrete, box(xb - xa, 0.3, zO - zB, xm, LOWER_TOP.y - 0.15, zm));
    B.add(M.wallDark, box(xb - xa, yBulk - LOWER_TOP.y, 0.1, xm, (yBulk + LOWER_TOP.y) / 2, Z(zO - 0.05)), box(xb - xa, 0.2, zO - zB, xm, yBulk + 0.1, zm));
    B.add(M.white, box(xb - xa, APEX + 1 - yBulk, 0.3, xm, (APEX + 1 + yBulk) / 2, Z(zB + 0.15)));
    for (let x = xb - 0.2; x > xa; x -= 5.8) B.add(M.white, box(0.4, yBulk - LOWER_TOP.y, 0.4, x, (yBulk + LOWER_TOP.y) / 2, Z(zB + 0.2)));
    for (const h of [0.55, 1.05]) B.add(M.black, rod([xa + 0.4, LOWER_TOP.y + h, Z(zB + 1.6)], [xb - 4, LOWER_TOP.y + h, Z(zB + 1.6)], 0.022));
    for (const x of [-33.4, -31.9, -30.4]) B.add(M.duct, cyl(0.55, 0.5, x, 11.0, Z(zB - 0.2), 'z', 18));
    // balkongens gavel: mörk nedtill mot foajén, vit upptill
    B.add(M.wallDark, box(0.3, yBulk - LOWER_TOP.y, zO + 0.3 - zB, CORNER.xL - 0.15, (yBulk + LOWER_TOP.y) / 2, Z((zB + zO + 0.3) / 2)));
    B.add(M.white, box(0.3, APEX + 1 - yBulk, zO + 0.3 - zB, CORNER.xL - 0.15, (APEX + 1 + yBulk) / 2, Z((zB + zO + 0.3) / 2)));
  }

  // gavelväggen
  B.add(M.white, box(0.3, APEX + 1, HW * 2 + 0.8, T.xW - 0.15, (APEX + 1) / 2, 0));
  {                                               // grått blockmurat band nedtill
    const bh = 2.4, g = new THREE.PlaneGeometry(zB * 2, bh), uv = g.attributes.uv;
    for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * zB * 2 / 0.8, uv.getY(i) * bh / 0.4);
    g.rotateY(Math.PI / 2); g.translate(T.xW + 0.03, T.yTop + bh / 2, 0); B.add(M.block, g);
  }
  let si = 2;
  const sign = (x, y, z, w, h, i = si++, ry = Math.PI / 2) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshLambertMaterial({ map: signTexture(i), emissive: 0x222222 }));
    m.position.set(x, y, z); m.rotation.y = ry; m.matrixAutoUpdate = false; m.updateMatrix(); scene.add(m);
  };
  cornerSigns.forEach(([x, y, z, ry], i) => sign(x, y, z, 6.4, 1.5, 4 + i * 5, ry));
  for (const [z, w, h] of [[-19.5, 6.8, 1.6], [-13.2, 3.6, 1.0], [-8.2, 4.4, 1.1], [-2.6, 3.6, 1.0], [2.6, 4.4, 1.1], [8.0, 3.6, 1.0], [13.2, 4.4, 1.1], [19.5, 6.8, 1.6]]) sign(T.xW + 0.06, T.yTop + 2.55 + h / 2, z, w, h);
  // sponsorvepor på frontens räcke
  [-18, -9, 0, 9, 18].forEach((z, i) => sign(T.xF + 0.09, T.y0 + 0.66, z, 3.0, 0.72, i % 2 ? 7 : 0));

  // stor hängande vepa
  {
    const bx = T.xW + 3.7, bz = -6.2, bw = 5.4, bh = 4.05, by = 10.6;
    const m = new THREE.Mesh(new THREE.PlaneGeometry(bw, bh), new THREE.MeshLambertMaterial({ map: hangBannerTexture(), side: THREE.DoubleSide, emissive: 0x111111 }));
    m.position.set(bx, by, bz); m.rotation.y = Math.PI / 2; m.matrixAutoUpdate = false; m.updateMatrix(); scene.add(m);
    for (const dz of [-bw / 2 + 0.1, bw / 2 - 0.1]) B.add(M.steel, rod([bx, by + bh / 2, bz + dz], [bx, roofY(bz + dz) - depth, bz + dz], 0.012, 4));
    B.add(M.black, rod([bx, by + bh / 2, bz - bw / 2], [bx, by + bh / 2, bz + bw / 2], 0.03), rod([bx, by - bh / 2, bz - bw / 2], [bx, by - bh / 2, bz + bw / 2], 0.03));
  }

  // ventilation: långsidornas spirorör går runt gaveln; framför väggen hänger grövre rör i flera
  // nivåer med böjar, stick ned och rör som viker av upp längs taket
  {
    const xd = T.xW + 0.9, zd = 23.5, yd = roofY(zd) - depth - 0.75, xe = -(HL - 4);
    const duct = (pts, r) => {
      for (let i = 0; i < pts.length - 1; i++) {
        const a = pts[i], b = pts[i + 1], L = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]), u = [(b[0] - a[0]) / L, (b[1] - a[1]) / L, (b[2] - a[2]) / L];
        B.add(M.duct, rod(a, b, r, 16)); if (i) B.add(M.duct, ball(r * 1.03, ...a));
        for (let s = 0.7; s < L - 0.3; s += 1.4) B.add(M.duct, rod([a[0] + u[0] * s, a[1] + u[1] * s, a[2] + u[2] * s], [a[0] + u[0] * (s + 0.06), a[1] + u[1] * (s + 0.06), a[2] + u[2] * (s + 0.06)], r * 1.05, 16));
      }
    };
    for (const sg of [-1, 1]) duct([[xe, yd, sg * zd], [xd, yd, sg * zd], [xd, yd, 0]], 0.55);
    // grovt rör en bit ut från väggen som böjer upp och in över rinken
    duct([[xd + 0.2, 10.9, -22.4], [xd + 1.7, 10.9, -20.5], [xd + 1.7, 10.9, 3.6], [xd + 1.7, 12.5, 6.2], [xd + 4.2, roofY(6.2) - depth - 0.85, 6.2], [-28.5, roofY(6.2) - depth - 0.85, 6.2]], 0.66);
    // lägre rör längs väggen som slutar i ett stick ned med kon
    duct([[xd + 0.5, yd, -17.5], [xd + 0.5, 9.5, -16.6], [xd + 0.5, 9.5, -2.2], [xd + 0.5, 8.3, -0.9]], 0.45);
    B.add(M.duct, cyl(0.26, 0.8, xd + 0.5, 7.75, -0.6, 'y', 16, 0.45));
    // rör från andra hållet som stiger upp till det övre
    duct([[xd + 0.5, 9.9, 22.2], [xd + 0.5, 9.9, 12.5], [xd + 1.3, 11.2, 10.4], [xd + 1.7, 12.5, 6.2]], 0.5);
    // stort lodrätt rör med kon
    duct([[xd, yd, 15.5], [xd + 0.3, 9.0, 15.5]], 0.52);
    B.add(M.duct, cyl(0.3, 0.9, xd + 0.3, 8.6, 15.5, 'y', 16, 0.52));
    // rör som viker av upp längs taket in över rinken
    for (const z of [-11, 12.5]) { const y1 = roofY(z) - depth - 0.7; duct([[xd, yd, z], [xd + 5, y1, z], [-27.4, y1, z]], 0.45); }
  }

  // vita tygvåder som hänger i bukter under taket, i flera fack
  [[-30.3, -26.9, 3], [-24.4, -20.8, 2], [-18.4, -14.8, 3]].forEach(([x0, x1, swags], k) => {
    const zz = 17, nz = 60, pos = [], idx = [];
    for (let i = 0; i <= nz; i++) {
      const z = -zz + 2 * zz * i / nz, f = i === nz ? 0 : (i / nz * swags) % 1, sag = (1.15 + 0.35 * (k % 2)) * Math.sin(Math.PI * f) ** 0.8;
      const y = roofY(z) - depth - 0.12 - sag;
      pos.push(x0, y, z, (x0 + x1) / 2, y - 0.3, z, x1, y, z);
    }
    for (let i = 0; i < nz; i++) for (let j = 0; j < 2; j++) { const a = i * 3 + j; idx.push(a, a + 3, a + 1, a + 1, a + 3, a + 4); }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(new Float32Array(pos.length / 3 * 2), 2));
    g.setIndex(idx); g.computeVertexNormals();
    B.add(M.cloth, g);
  });
}

// Plan med uv i meter (för upprepade texturer med 1 m-ruta), normal mot +z före vridning.
function texPlane(w, h, tile = 1) {
  const g = new THREE.PlaneGeometry(w, h), uv = g.attributes.uv;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * w / tile, uv.getY(i) * h / tile);
  return g;
}

// ── +x-gaveln: loungebox i hörnet mot −z, upphöjd sittläktare med röd bortasektion, gavelvägg ──
function buildEastEnd(scene, M, B, out, depth) {
  const E = ENDSTAND, sy = i => E.y0 + E.riser * i, xL = SX / 2;                 // långsidornas slut, x = 21,5
  const zB = RW / 2 + WALL_MID, zLow = RW / 2 + LOWER_TOP.d, zFront = RW / 2 + LOWER.d0, zS = E.zT + 0.2, yBox = 3.95;
  const plane = (mat, w, h, x, y, z, ry) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat); m.position.set(x, y, z); m.rotation.y = ry; m.matrixAutoUpdate = false; m.updateMatrix(); scene.add(m); return m; };
  const lit = (map, k = 1) => { const m = new THREE.MeshBasicMaterial({ map }); m.color.setScalar(k); return m; };
  B.add(M.apron, sweep([[LOWER.d0, 0.01], [13, 0.01]], SX, S.sideN[0]));

  // läktaren: stegprofil med urtag för nischen under fronten
  const prof = [[E.xF, E.recessH], [E.xF, E.y0]];
  for (let i = 0; i < E.rows; i++) { prof.push([E.xF + E.tread * (i + 1), sy(i)]); prof.push([E.xF + E.tread * (i + 1), sy(i + 1)]); }
  prof.push([E.xW, E.yTop], [E.xW, 0], [E.xF + E.recessD, 0], [E.xF + E.recessD, E.recessH]);
  B.add(M.terrace, prismZ(prof, -E.zT, E.zT));
  // nischen: mörk, med två låga svarta gradänger
  B.add(M.black, box(0.04, E.recessH, E.zT * 2, E.xF + E.recessD - 0.03, E.recessH / 2, 0), box(E.recessD, 0.04, E.zT * 2, E.xF + E.recessD / 2, E.recessH - 0.03, 0));
  B.add(M.rubber, box(0.8, 0.35, E.zT * 2 - 0.4, E.xF + 0.9, 0.175, 0), box(1.1, 0.7, E.zT * 2 - 0.4, E.xF + 1.85, 0.35, 0));
  // fronten: svart band med vepa, vitt räcke ovanpå
  B.add(M.black, box(0.08, E.y0 + 0.08 - E.recessH, E.zT * 2, E.xF - 0.04, (E.y0 + 0.08 + E.recessH) / 2, 0));
  plane(new THREE.MeshLambertMaterial({ map: heartBannerTexture(), emissive: 0x1c1c1c }), 18.6, 1.02, E.xF - 0.09, (E.y0 + 0.08 + E.recessH) / 2, -10.3, -Math.PI / 2);
  B.add(M.white, box(0.1, 1.5, 1.5, E.xF - 0.07, E.y0 - 0.55, -E.zT + 0.5));
  for (const h of [0.5, 0.95]) B.add(M.boardWhite, rod([E.xF + 0.05, E.y0 + h, -E.zT], [E.xF + 0.05, E.y0 + h, E.zT], 0.022));
  for (let z = -E.zT; z <= E.zT + 0.01; z += E.zT * 2 / 26) B.add(M.boardWhite, rod([E.xF + 0.05, E.y0, z], [E.xF + 0.05, E.y0 + 0.95, z], 0.02));
  // petrolskylt i isnivå framför den högra delen, med olika vita ordmärken
  B.add(M.teal, box(0.1, 1.0, 20.5, E.xF - 0.95, 0.72, 9.2));
  [1, 4, 6, 8].forEach((i, k) => plane(new THREE.MeshLambertMaterial({ map: wordmarkTexture(i), emissive: 0x1a1a1a }), 4.0, 0.9, E.xF - 1.01, 0.72, 1.6 + k * 5.05, -Math.PI / 2));
  // trappor mellan sektionerna: ledstänger
  const yAt = d => E.y0 + E.riser * d / E.tread;
  for (const a of E.aisles) {
    const d1 = E.rows * E.tread - 0.2, zz = Math.abs(a) > E.zT - 1 ? a - Math.sign(a) * 0.45 : a;
    B.add(M.steel, rod([E.xF + 0.5, yAt(0.5) + 0.85, zz], [E.xF + d1, yAt(d1) + 0.85, zz], 0.024));
    for (let d = 0.5; d <= d1 + 0.01; d += (d1 - 0.5) / 4) B.add(M.steel, rod([E.xF + d, sy(Math.floor(d / E.tread)), zz], [E.xF + d, yAt(d) + 0.85, zz], 0.02));
  }

  for (const sg of [-1, 1]) {
    const Z = v => sg * v, face = sg < 0 ? 0 : Math.PI, addWall = (w, h, x, y, z, ry) => { const g = texPlane(w, h); g.rotateY(ry); g.translate(x, y, z); B.add(M.slat, g); };
    // ribbad beige vägg från hörnet till gaveln (bakom den slutar långsidans läktare)
    addWall(E.xW - xL - 0.5, APEX + 1 - yBox, (E.xW + xL + 0.5) / 2, (APEX + 1 + yBox) / 2, Z(zS), face);
    addWall(E.xW - E.xF + 0.1, yBox, (E.xW + E.xF - 0.1) / 2, yBox / 2, Z(zS), face);
    addWall(HW + 0.4 - zS, APEX + 1 - yBox, xL + 0.5, (APEX + 1 + yBox) / 2, Z((HW + 0.4 + zS) / 2), -Math.PI / 2);
    // öppningen i isnivå under väggen: mörk, med tegelkiosk
    B.add(M.wallDark, box(E.xF - xL, 0.2, zB - zS + 0.2, (E.xF + xL) / 2, yBox + 0.1, Z((zB + zS) / 2 + 0.1)), box(E.xF - xL, yBox, 0.2, (E.xF + xL) / 2, yBox / 2, Z(zB + 0.1)), box(0.2, yBox, zB - zS, E.xF + 0.1, yBox / 2, Z((zB + zS) / 2)));
    B.add(M.wallDark, box(0.2, yBox, HW - zLow, xL + 0.4, yBox / 2, Z((HW + zLow) / 2)));
    B.add(M.brick, box(2.6, 2.5, 1.6, E.xF - 1.6, 1.25, Z(zS + 1.0)));
    plane(new THREE.MeshBasicMaterial({ color: 0x2f9a5a }), 1.3, 0.55, E.xF - 1.6, 1.75, Z(zS + 0.18), face);
    // långsidans nedre läktare slutar mot en vit mur; balkongen slutar med petrolfront mot väggen
    B.add(M.white, prismX([[Z(zFront), 0], [Z(zFront), LOWER.y0 + 0.9], [Z(zLow), LOWER_TOP.y + 0.9], [Z(zLow), 0]], xL, xL + 0.2));
    B.add(M.teal, prismX([[Z(zLow - 0.08), UPPER.fasciaY[0]], [Z(zLow - 0.08), UPPER.fasciaY[1] + 0.7], [Z(zB + 0.05), UPPER.y0 + UPPER.riser * 2 + 1.0], [Z(zB + 0.05), UPPER.fasciaY[0]]], xL, xL + 0.22));
    // trappa ner från läktarplanet till isnivå, längs rinken, med vita sidomurar och räcke
    const nC = 10, x0 = xL + 8.2, tc = 0.64, rc = LOWER_TOP.y / nC, st = [[x0, 0]];
    for (let k = 0; k < nC; k++) { st.push([x0 - tc * k, rc * (k + 1)]); st.push([x0 - tc * (k + 1), rc * (k + 1)]); }
    st.push([xL + 0.2, LOWER_TOP.y], [xL + 0.2, 0]);
    const za = Math.min(Z(zFront + 1.0), Z(zFront + 2.7)), zb = Math.max(Z(zFront + 1.0), Z(zFront + 2.7));
    B.add(M.terrace, prismZ(st, za, zb));
    const par = [[x0 + 0.2, 0], [x0 + 0.2, 1.0], [x0 - tc * nC, LOWER_TOP.y + 1.0], [xL + 0.2, LOWER_TOP.y + 1.0], [xL + 0.2, 0]];
    B.add(M.white, prismZ(par, za - 0.12, za), prismZ(par, zb, zb + 0.12));
    B.add(M.boardWhite, rod([x0, 1.05, Z(zFront + 1.85)], [x0 - tc * nC, LOWER_TOP.y + 1.05, Z(zFront + 1.85)], 0.024));
    // avsats som binder ihop trappan med planet bakom läktaren
    B.add(M.white, box(1.6, LOWER_TOP.y, zLow - zFront - 2.82, xL + 1.0, LOWER_TOP.y / 2, Z((zLow + zFront + 2.82) / 2)));
    B.add(M.terrace, box(1.6, 0.04, zLow - zFront - 2.82, xL + 1.0, LOWER_TOP.y + 0.02, Z((zLow + zFront + 2.82) / 2)));
    for (const h of [0.55, 1.05]) B.add(M.boardWhite, rod([xL + 1.8, LOWER_TOP.y + h, Z(zFront + 2.9)], [xL + 1.8, LOWER_TOP.y + h, Z(zS)], 0.022));
  }

  // loungeboxen i hörnet mot −z: två våningar mörkt glas i ett fasat burspråk
  {
    const xa = xL + 1.3, xb = xa + 1.5, xc = xb + 5.0, xd = xc + 1.5, zf = -(zS - 0.85), zw = -zS, yT = roofY(zS) - depth + 0.4;
    const sh = new THREE.Shape([[xa, zw], [xb, zf], [xc, zf], [xd, zw]].map(([x, z]) => new THREE.Vector2(x, -z)));
    const g = new THREE.ExtrudeGeometry(sh, { depth: yT - yBox, bevelEnabled: false, steps: 1 }); g.rotateX(-Math.PI / 2); g.translate(0, yBox, 0);
    B.add(M.slat, g);
    B.add(M.wallDark, box(xd - xa + 0.3, 0.5, 1.2, (xa + xd) / 2, yBox - 0.2, zw + 0.45));
    const ang = Math.atan2(zf - zw, xb - xa), wl = Math.hypot(xb - xa, zf - zw) - 0.35;
    [[4.75, 7.55, 11], [8.6, 11.4, 12]].forEach(([y0, y1, seed]) => {
      const h = y1 - y0, y = (y0 + y1) / 2;
      plane(lit(loungeWindowTexture(seed, 4), 0.9), xc - xb - 0.4, h, (xb + xc) / 2, y, zf + 0.03, 0);
      plane(lit(loungeWindowTexture(seed + 5, 1), 0.9), wl, h, (xa + xb) / 2 - 0.02, y, (zw + zf) / 2 + 0.03, -ang);
      plane(lit(loungeWindowTexture(seed + 9, 1), 0.9), wl, h, (xc + xd) / 2 + 0.02, y, (zw + zf) / 2 + 0.03, ang);
    });
    // ismaskinen parkerad i öppningen under boxen
    const zx = xL + 4.6, zz = -(zS + 2.4);
    B.add(M.boardWhite, box(3.7, 0.95, 1.95, zx, 0.85, zz));
    B.add(M.goalRed, box(1.9, 0.85, 1.85, zx + 0.75, 1.75, zz), box(0.5, 1.3, 0.12, zx - 1.0, 1.4, zz + 0.95));
    B.add(M.kick, box(1.5, 0.5, 1.97, zx - 0.9, 1.0, zz));
    B.add(M.black, box(0.6, 0.7, 0.7, zx - 0.9, 1.65, zz - 0.3), box(0.5, 0.35, 2.3, zx - 2.1, 0.22, zz));
    for (const dx of [-1.2, 1.2]) for (const dz of [-0.9, 0.9]) B.add(M.black, cyl(0.38, 0.3, zx + dx, 0.38, zz + dz, 'z', 12));
  }

  // gavelväggen med loungeskylt, paneler, rund väggmålning, runda skyltar och LED-text
  B.add(M.white, box(0.3, APEX + 1, zS * 2 + 0.6, E.xW + 0.15, (APEX + 1) / 2, 0));
  const wx = E.xW - 0.03, ry = -Math.PI / 2;
  plane(new THREE.MeshLambertMaterial({ map: loungeSignTexture(), emissive: 0x161616 }), 5.6, 2.8, wx, E.yTop + 3.6, -9.2, ry);
  for (const [z, y] of [[-4.2, E.yTop + 2.75], [-4.2, E.yTop + 3.75]]) { B.add(M.black, box(0.08, 0.85, 2.3, wx - 0.02, y, z)); B.add(M.alu, box(0.02, 0.5, 0.9, wx - 0.07, y, z)); }
  { const m = new THREE.Mesh(new THREE.CircleGeometry(1.55, 40), new THREE.MeshLambertMaterial({ map: emblemTexture(), emissive: 0x161310 })); m.position.set(wx, E.yTop + 4.4, 1.6); m.rotation.y = ry; m.matrixAutoUpdate = false; m.updateMatrix(); scene.add(m); }
  for (const z of [-0.6, 0.9, 2.4]) { B.add(M.black, cyl(0.42, 0.06, wx - 0.02, E.yTop + 2.2, z, 'x', 20)); B.add(M.boardWhite, cyl(0.36, 0.08, wx - 0.03, E.yTop + 2.2, z, 'x', 20)); }
  plane(lit(ledTextTexture('HEJA LÖVEN'), 1.3), 4.4, 1.4, wx, E.yTop + 4.3, 7.4, ry);
  plane(new THREE.MeshLambertMaterial({ map: signTexture(3), emissive: 0x222222 }), 6.4, 1.6, wx, E.yTop + 4.2, 15.2, ry);
  plane(new THREE.MeshLambertMaterial({ map: wordmarkTexture(5), emissive: 0x1a1a1a }), 3.2, 0.8, E.xF + 3.9, sy(4) + 1.35, -6, ry);
}
