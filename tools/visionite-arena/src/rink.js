// Rinken: is, sarg med LED, plexiglas, skyddsnät, mål, spelarbås, utvisningsbås.
import * as THREE from 'three';
import { RL, RW, RC, GOAL_X, BOARD_H, PERIM, S, SX, sweep, box, cyl, Batch, pt, sAtSideP, sAtSideN, samples } from './geo.js';
import { iceTextures, netTexture, LedStrip } from './textures.js';

export const BENCH = { x0: 2.6, x1: 13.4 };        // |x| för spelarbåsen på −z-sidan
export const PEN = { x0: 1.6, x1: 6.6 };           // |x| för utvisningsbåsen på +z-sidan
export const APRON = 1.75;                          // golvremsan mellan sarg och läktare

export function buildRink(scene, M) {
  const out = {};
  // ── is ──
  const shape = new THREE.Shape();
  const hx = RL / 2, hz = RW / 2;
  shape.moveTo(-hx + RC, -hz); shape.lineTo(hx - RC, -hz); shape.absarc(hx - RC, -hz + RC, RC, -Math.PI / 2, 0);
  shape.lineTo(hx, hz - RC); shape.absarc(hx - RC, hz - RC, RC, 0, Math.PI / 2);
  shape.lineTo(-hx + RC, hz); shape.absarc(-hx + RC, hz - RC, RC, Math.PI / 2, Math.PI);
  shape.lineTo(-hx, -hz + RC); shape.absarc(-hx + RC, -hz + RC, RC, Math.PI, Math.PI * 1.5);
  const ig = new THREE.ShapeGeometry(shape, 24);
  const p = ig.attributes.position, uv = ig.attributes.uv;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), z = p.getY(i);
    uv.setXY(i, (x + hx) / RL, 1 - (z + hz) / RW);
    p.setXYZ(i, x, 0, z);
  }
  ig.setIndex([...ig.index.array].reverse());
  ig.computeVertexNormals();
  const it = iceTextures();
  out.iceMat = new THREE.MeshStandardMaterial({ map: it.map, roughnessMap: it.rough, roughness: 1.0, metalness: 0.0, envMapIntensity: 0.25 });
  out.ice = new THREE.Mesh(ig, out.iceMat);
  out.ice.receiveShadow = true;
  scene.add(out.ice);

  // ── sarg ──
  const B = new Batch();
  B.add(M.kick, sweep([[0, 0], [0, 0.2]]));
  // blå sockel: smal list mot isen och bred på utsidan
  B.add(M.boardCap, sweep([[-0.004, 0], [-0.004, 0.05]]), sweep([[0.146, 0.32], [0.146, 0]], 0, PERIM, { flip: true }));
  B.add(M.boardWhite, sweep([[0, 0.98], [0, BOARD_H]]), sweep([[0.14, BOARD_H], [0.14, 0]], 0, PERIM, { flip: true }));
  B.add(M.boardCap, sweep([[-0.015, BOARD_H], [-0.015, BOARD_H + 0.03], [0.155, BOARD_H + 0.03], [0.155, BOARD_H]]));
  out.sargLed = new LedStrip(4096, 80, [['teal', 0], ['club', 0], ['tealMix', 0], ['sponsor', 7], ['goal', 0], ['goalAway', 0]]);
  const ledGeo = sweep([[0, 0.2], [0, 0.98]], 0, PERIM, { uScale: -4 / PERIM });
  out.sargLedMat = new THREE.MeshBasicMaterial({ map: out.sargLed.texture, toneMapped: false });
  out.sargLedMat.color.setScalar(0.92);
  const led = new THREE.Mesh(ledGeo, out.sargLedMat); led.matrixAutoUpdate = false; scene.add(led);
  // golvet runt rinken
  B.add(M.apron, sweep([[0.14, 0.012], [APRON, 0.012]]));

  // ── plexiglas ──
  const HS = 1.35, HE = 2.1;
  const glassRanges = [
    [0, SX, HS], [SX, S.sideN[0], HE], [S.c3[0], PERIM, HE],
    [S.sideN[0], sAtSideN(BENCH.x1), HS], [sAtSideN(BENCH.x0), sAtSideN(-BENCH.x0), HS], [sAtSideN(-BENCH.x1), S.sideN[1], HS],
  ];
  const G = new Batch();
  for (const [a, b, h] of glassRanges) {
    G.add(M.glass, sweep([[0.07, BOARD_H + 0.03], [0.07, BOARD_H + h]], a, b));
    B.add(M.alu, sweep([[0.05, BOARD_H + h], [0.05, BOARD_H + h + 0.025], [0.09, BOARD_H + h + 0.025], [0.09, BOARD_H + h]], a, b));
    const n = Math.max(1, Math.round((b - a) / 1.5));
    for (let i = 0; i <= n; i++) {
      const q = pt(a + (b - a) * i / n, 0.085);
      B.add(M.alu, box(0.05, h, 0.035, q.x, BOARD_H + h / 2, q.z, q.phi));
    }
  }
  // bås: glas bakom och i ändarna
  const benchGlass = (x0, x1, zSign, depth, h) => {
    const z0 = zSign * (RW / 2 + 0.14), z1 = zSign * (RW / 2 + depth);
    G.add(M.glass, box(x1 - x0, h, 0.02, (x0 + x1) / 2, BOARD_H + h / 2, z1));
    for (const x of [x0, x1]) G.add(M.glass, box(0.02, h, Math.abs(z1 - z0), x, BOARD_H + h / 2, (z0 + z1) / 2));
    B.add(M.boardWhite, box(x1 - x0, BOARD_H, 0.08, (x0 + x1) / 2, BOARD_H / 2, z1));
    for (const x of [x0, x1]) B.add(M.boardWhite, box(0.08, BOARD_H, Math.abs(z1 - z0), x, BOARD_H / 2, (z0 + z1) / 2));
    for (const x of [x0, x1]) for (const z of [z0, z1]) B.add(M.alu, box(0.05, h, 0.05, x, BOARD_H + h / 2, z));
  };
  for (const sgn of [-1, 1]) {
    const x0 = sgn > 0 ? BENCH.x0 : -BENCH.x1, x1 = sgn > 0 ? BENCH.x1 : -BENCH.x0;
    benchGlass(x0, x1, -1, APRON - 0.1, 1.9);
    B.add(M.rubber, box(x1 - x0, 0.22, APRON - 0.3, (x0 + x1) / 2, 0.11, -(RW / 2 + 0.14 + (APRON - 0.3) / 2)));
    B.add(M.benchWood, box(x1 - x0 - 0.4, 0.07, 0.36, (x0 + x1) / 2, 0.70, -(RW / 2 + 1.05)));
    for (let x = x0 + 0.4; x < x1; x += 1.6) B.add(M.alu, box(0.05, 0.46, 0.3, x, 0.45, -(RW / 2 + 1.05)));
    // vattenflaskhylla på sargen
    B.add(M.alu, box(x1 - x0 - 0.6, 0.03, 0.14, (x0 + x1) / 2, BOARD_H + 0.06, -(RW / 2 + 0.22)));
    const px0 = sgn > 0 ? PEN.x0 : -PEN.x1, px1 = sgn > 0 ? PEN.x1 : -PEN.x0;
    benchGlass(px0, px1, 1, 1.7, 1.7);
    B.add(M.benchWood, box(px1 - px0 - 0.5, 0.07, 0.34, (px0 + px1) / 2, 0.5, RW / 2 + 1.35));
  }
  benchGlass(-PEN.x0, PEN.x0, 1, 1.7, 1.7);                         // sekretariatet
  B.add(M.boardWhite, box(PEN.x0 * 2 - 0.3, 0.05, 0.6, 0, 0.85, RW / 2 + 0.9));
  B.build(scene);
  out.glass = G.build(scene, { renderOrder: 5 });

  // ── skyddsnät ovanför glaset på gavlarna ──
  const nt = netTexture();
  const netMat = new THREE.MeshBasicMaterial({ map: nt, transparent: true, opacity: 0.07, side: THREE.DoubleSide, depthWrite: false, color: 0xdfe6ea });
  // gavlarna: svart nät från glaset ända upp till taket, runt hela gaveln
  {
    // tätheten ökar när man ser nätet snett (som ett riktigt nät): tydligt från långsidorna, glest rakt igenom
    const top = 14.3, blackNet = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide,
      uniforms: { map: { value: netTexture(6) }, uBase: { value: 0.5 } },
      vertexShader: 'varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main(){ vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }',
      fragmentShader: 'uniform sampler2D map; uniform float uBase; varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main(){ float c = abs(dot(normalize(vN), normalize(vV))); float k = min(1.0 / max(c, 0.2), 5.0); gl_FragColor = vec4(0.012, 0.013, 0.016, min(texture2D(map, vUv).a * uBase * k, 0.9)); }' });
    out.blackNet = blackNet;
    for (const [a, b] of [[S.c3[0] - 2.5, PERIM + 2.5], [SX - 2.5, S.sideN[0] + 2.5]]) {      // båda gavlarna
      const g = sweep([[0.12, BOARD_H + HE], [0.12, top]], a, b, { uScale: 1 / 0.05, vRange: [0, (top - BOARD_H - HE) / 0.05] });
      const m = new THREE.Mesh(g, blackNet); m.renderOrder = 6; m.matrixAutoUpdate = false; scene.add(m);
    }
  }

  // ── mål ──
  out.goals = [];
  const goalNetMat = new THREE.MeshBasicMaterial({ map: nt, transparent: true, opacity: 0.55, side: THREE.DoubleSide, depthWrite: false, color: 0xffffff });
  for (const sx of [-1, 1]) {
    const g = new THREE.Group();
    const GB = new Batch(), w = 1.83, h = 1.22, dTop = 0.55, dBot = 1.05, r = 0.03;
    GB.add(M.goalRed, cyl(r, h, 0, h / 2, -w / 2), cyl(r, h, 0, h / 2, w / 2), cyl(r, w + 2 * r, 0, h, 0, 'z'));
    // bakre ram i vitt
    const pts = [];
    for (let i = 0; i <= 12; i++) { const a = -Math.PI / 2 + Math.PI * i / 12; pts.push(new THREE.Vector3(dBot * Math.cos(a) * 0.9 + 0.12 * (1 - Math.abs(Math.sin(a))), 0.03, w / 2 * Math.sin(a))); }
    GB.add(M.goalWhite, new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 24, 0.025, 6));
    const top = pts.map(q => new THREE.Vector3(q.x * dTop / dBot, h, q.z));
    GB.add(M.goalWhite, new THREE.TubeGeometry(new THREE.CatmullRomCurve3(top), 24, 0.02, 6));
    GB.build(g);
    // nät: lofta mellan topp- och bottenbåge + tak
    const pos = [], uvs = [], idx = [];
    for (let i = 0; i <= 12; i++) { pos.push(top[i].x, top[i].y, top[i].z, pts[i].x, 0.02, pts[i].z); uvs.push(i * 0.9, 0, i * 0.9, 5); }
    for (let i = 0; i < 12; i++) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 2, a + 1, a + 3); }
    const c0 = pos.length / 3;
    pos.push(0, h, 0); uvs.push(3, 3);
    for (let i = 0; i <= 12; i++) { pos.push(top[i].x, top[i].y, top[i].z); uvs.push(top[i].x * 8, top[i].z * 8); }
    for (let i = 0; i < 12; i++) idx.push(c0, c0 + 1 + i, c0 + 2 + i);
    const ng = new THREE.BufferGeometry();
    ng.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); ng.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2)); ng.setIndex(idx);
    const net = new THREE.Mesh(ng, goalNetMat); net.renderOrder = 3; g.add(net);
    g.position.set(sx * GOAL_X, 0, 0); g.rotation.y = sx > 0 ? 0 : Math.PI;
    g.traverse(o => { if (o.isMesh && o !== net) o.castShadow = true; });
    scene.add(g); out.goals.push(g);
    // mållampa bakom glaset
    const lamp = new THREE.Mesh(new THREE.SphereGeometry(0.09, 12, 8), new THREE.MeshBasicMaterial({ color: 0x551111 }));
    lamp.position.set(sx * (RL / 2 + 0.35), BOARD_H + HE + 0.2, 0); scene.add(lamp);
    (out.lamps ||= []).push(lamp);
  }
  return out;
}
