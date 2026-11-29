// Armar, händer och klubba mot kraven i docs/arm-requirements.md (A1–F2), räknat ur den poserade figuren.
//   node --import ./register.mjs arm2.mjs                 galleriets 31 poser × två fattningar, svep och levande spel (120 s)
//   node --import ./register.mjs arm2.mjs --live 0        bara galleriet och svepen
//   node --import ./register.mjs arm2.mjs --src <mapp>    mät en annan kopia av src/ (t.ex. läget före en ändring)
//   node --import ./register.mjs arm2.mjs --json ut.json  spara talen (för före/efter-tabellen: --cmp före.json)
//   node --import ./register.mjs arm2.mjs --pose stride2  alla mätvärden för en pose
// Mått i meter och grader. "Klubbsida" = den sida bladet ligger på (nedre handens sida); x räknas positivt åt klubbsidan.
import fs from 'node:fs';
const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i < 0 ? d : process.argv[i + 1]; };
const ROOT = arg('src') ? (arg('src').replace(/\/?$/, '/')) : decodeURIComponent(new URL('../src/', import.meta.url).pathname);
const THREE = await import('three');
const { Skater } = await import(ROOT + 'players.js');
const { B, D } = await import(ROOT + 'body.js');
const { Game } = await import(ROOT + 'game.js');
const DEG = 180 / Math.PI, TAU = Math.PI * 2;
const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const Z = { x: 0, z: 0, h: 0, t: 0.3, speed: 0, phase: 0, effort: 0, roll: 0, crouch: 0, carry: 0, cw: 0, shoot: -1, cele: 0, butterfly: 0, look: 0, sit: 0, mdir: 0, turn: 0, accel: 0, brake: 0, side: 1, cross: 0, start: 0, vs: 0, rest: 0, chestTo: 0, spin: 0, hands: 1, act: 0, aim: 0, sig: 0, sigT: 0, gmove: 0, reach: 0, reachY: 0.5 };

// ── galleriet: samma tillstånd som bildarken shots/arm2-*.jpg (se tests/gallery.js) ──
const { POSES, REST_NUM } = await import('./gallery.js');

// ── bålens och byxornas volymer (ringarna i body.js, i bindläget relativt bäckenleden) ──
const TORSO = [[-0.125, .272, .190, -.010, 2.5], [-0.05, .266, .185, -.008, 2.5], [0.04, .252, .172, -.004, 2.4], [0.12, .238, .158, 0, 2.3], [0.20, .236, .155, .005, 2.2], [0.28, .250, .160, .010, 2.2], [0.40, .275, .165, .015, 2.4], [0.49, .290, .150, .008, 3.5], [0.535, .262, .130, .004, 2.8], [0.565, .120, .105, 0, 2]];
const ring = h => { const T = TORSO; if (h <= T[0][0]) return T[0]; for (let j = 0; j < T.length - 1; j++) if (h <= T[j + 1][0]) { const t = (h - T[j][0]) / (T[j + 1][0] - T[j][0]); return T[j].map((v, c) => v + (T[j + 1][c] - v) * t); } return T[T.length - 1]; };
const _q = new THREE.Quaternion(), _v = V(), _w = V();
// avstånd från en punkt till bålens yta (positivt utanför), räknat i det ben som bär den delen av tröjan
function torsoDist(sk, p) {
  const K = sk.K, kind = sk.goalie ? [1.17, 1.12] : sk.official ? [0.90, 0.90] : [1, 1];
  let best = 9;
  for (const [pos, q, h0, lo, hi, sx] of [[K.P, K.qP, 0, -0.16, 0.105, sk.hw], [K.waist, K.qW, D.WAIST, 0.105, 0.31, 1], [K.chest, K.qC, D.WAIST + D.CHEST, 0.31, 0.60, sk.sw]]) {
    _v.subVectors(p, pos).applyQuaternion(_q.copy(q).invert()); const h = _v.y + h0; if (h < lo - 0.06 || h > hi + 0.06) continue;
    const r = ring(clamp(h, -0.125, 0.565)), x = Math.abs(_v.x) / sx, z = Math.abs(_v.z - r[3]), rx = r[1] * kind[0], rz = r[2] * kind[1], n = r[4];
    const rho = ((x / rx) ** n + (z / rz) ** n) ** (1 / n), len = Math.hypot(x, z);
    let d = len * (1 - 1 / Math.max(rho, 1e-3));                               // längs strålen från bålens axel
    if (h < -0.125) d = Math.max(d, -0.125 - h); if (h > 0.565) d = Math.max(d, h - 0.565);
    best = Math.min(best, d);
  }
  return best;
}
const segDist = (p, a, b) => { _v.subVectors(b, a); const t = clamp(_w.subVectors(p, a).dot(_v) / Math.max(_v.lengthSq(), 1e-9), 0, 1); return _w.copy(a).addScaledVector(_v, t).distanceTo(p); };
const ang3 = (a, b, c) => V().subVectors(a, b).angleTo(V().subVectors(c, b)) * DEG;
// 2D-hjälp: avstånd punkt–sträcka och om två sträckor korsar varandra
const d2 = (px, py, ax, ay, bx, by) => { const vx = bx - ax, vy = by - ay, t = clamp(((px - ax) * vx + (py - ay) * vy) / Math.max(vx * vx + vy * vy, 1e-9), 0, 1); return Math.hypot(px - ax - vx * t, py - ay - vy * t); };
const cross2 = (a, b, c, d) => { const o = (p, q, r) => (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]); return o(a, b, c) * o(a, b, d) < 0 && o(c, d, a) * o(c, d, b) < 0; };

// ── alla mätvärden för den pose figuren står i ──
function measure(sk) {
  const K = sk.K, hd = sk.hand, iT = hd > 0 ? 1 : 0, iL = 1 - iT, m = {};
  const yawOf = q => { _v.set(0, 0, 1).applyQuaternion(q); return Math.atan2(_v.x, _v.z); };
  const yP = yawOf(K.qP), yC = yawOf(K.qC);
  const fr = (p, o, yaw) => { const dx = p.x - o.x, dz = p.z - o.z, c = Math.cos(yaw), s = Math.sin(yaw); return { x: (dx * c - dz * s) * hd, z: dx * s + dz * c, y: p.y }; };      // x: åt klubbsidan, z: framåt
  const axis = y => { const pts = [K.P, K.waist, K.chest, K.neck]; for (let j = 0; j < 3; j++) if (y <= pts[j + 1].y || j === 2) { const t = clamp((y - pts[j].y) / Math.max(pts[j + 1].y - pts[j].y, 1e-3), -0.5, 1.5); return V().lerpVectors(pts[j], pts[j + 1], t); } };
  const lat = (p, yaw = yC) => fr(p, axis(p.y), yaw).x;              // sidled från bålens axel på punktens höjd
  const grip = i => V(0, -D.GRIPY, -D.GRIPZ).applyQuaternion(K.qHand[i]).add(K.wr[i]);
  const glove = i => V(0, -0.055, 0).applyQuaternion(K.qHand[i]).add(K.wr[i]);
  const gT = grip(iT), gL = grip(iL), hasStick = !sk.noStick;
  const head = V(0, 0.12, 0).applyQuaternion(K.qH).add(K.head);
  m.hd = hd;
  // händerna
  const cT = V(0, -0.05, -0.02).applyQuaternion(K.qHand[iT]).add(K.wr[iT]), cL = V(0, -0.05, -0.02).applyQuaternion(K.qHand[iL]).add(K.wr[iL]);      // handens mitt (mellan handled och skaft)
  const fT = fr(cT, K.P, yC), fL = fr(cL, K.P, yC);            // händerna mäts i bröstets riktning (armarna sitter i axlarna), bladet i åkriktningen
  m.topRoot = [cT.x - K.P.x, cT.z - K.P.z]; m.topLat = -lat(cT); m.topFront = fT.z; m.topY = cT.y - K.P.y; m.topRib = K.chest.y - cT.y;         // tophanden: åt sin egen sida, framför bäckenet, över höften, under nedersta revbenen
  m.lowLat = lat(cL); m.lowFront = fL.z; m.lowBelow = cT.y - cL.y; m.sep = gT.distanceTo(gL);
  m.lowChest = K.chest.y - gL.y;
  if (hasStick) {
    m.lowDown = V().subVectors(gT, gL).dot(K.sd);                    // nedre handen: avstånd längs skaftet från tophanden
    m.lowOff = V().subVectors(gL, K.heel).addScaledVector(K.sd, -V().subVectors(gL, K.heel).dot(K.sd)).length();      // hur långt greppet ligger från skaftets linje
    m.topOff = V().subVectors(gT, K.heel).addScaledVector(K.sd, -V().subVectors(gT, K.heel).dot(K.sd)).length();
    // klubban
    const bc = V().copy(K.heel).addScaledVector(K.bd, 0.135), fb = fr(bc, K.P, 0), toe = V().copy(K.heel).addScaledVector(K.bd, 0.27);
    m.shaft = Math.asin(clamp(K.sd.y, -1, 1)) * DEG; m.bladeDist = Math.hypot(fb.x, fb.z); m.bladeLat = fb.x; m.bladeFront = fb.z; m.bladeY = bc.y; m.heelY = K.heel.y; m.toeY = toe.y;
    m.bladeX = bc.x * hd; m.bladeFlat = Math.abs(Math.asin(clamp(K.bd.y, -1, 1))) * DEG;
    m.puckOff = V().copy(K.puck).sub(bc).setY(0).length();
    // framifrån (längs kroppens framåtriktning): skaftet mot benen
    const P2 = p => [p.x * hd, p.y], sh2 = [P2(gT), P2(K.heel)], far = iT, near = iL;
    const midT = V().lerpVectors(K.hip[far], K.knee[far], 0.75);            // (handen sitter framför den höftens lår: där måste skaftet passera; det som räknas är knä och underben)
    m.crossFar = cross2(sh2[0], sh2[1], P2(midT), P2(K.knee[far])) || cross2(sh2[0], sh2[1], P2(K.knee[far]), P2(K.foot[far])) ? 1 : 0;
    const yk = (K.knee[0].y + K.knee[1].y) / 2, t = clamp((gT.y - yk) / Math.max(gT.y - K.heel.y, 1e-3), 0, 1), xs = (gT.x + (K.heel.x - gT.x) * t) * hd;
    m.shaftAtKnee = xs - (K.knee[near].x * hd - 0.07);                // ≥ 0: skaftet går utanför eller framför klubbsidans knä, inte mellan benen
    m.bladeOut = bc.x * hd - K.foot[near].x * hd;                     // ≥ 0: bladet ligger utanför klubbsidans skridsko sett framifrån
    m.headStick = Math.min(segDist(head, K.heel, V().copy(K.heel).addScaledVector(K.sd, D.STICK)), segDist(head, K.heel, toe));
    m.bladeBehind = fr(bc, K.neck, yC).z;                             // < 0: bladet bakom nacken
    m.aimErr = 0;
  }
  // armarna
  const shHalf = sk.body.shoX * sk.sw;
  m.elb = [ang3(K.sh[0], K.el[0], K.wr[0]), ang3(K.sh[1], K.el[1], K.wr[1])];
  m.elbT = m.elb[iT]; m.elbL = m.elb[iL];
  m.flare = [0, 1].map(i => Math.abs(lat(K.el[i], yC))); m.flareT = m.flare[iT] - shHalf; m.flareL = m.flare[iL] - shHalf;      // armbågen från bålens axel, minus axelns halva bredd
  m.behind = [0, 1].map(i => Math.abs(fr(K.el[i], K.chest, yC).x) - Math.abs(fr(K.sh[i], K.chest, yC).x)); m.akimbo = Math.max(...m.behind);      // bakifrån: armbågen utanför axellinjen
  m.elbBackT = fr(K.wr[iT], K.P, yC).z - fr(K.el[iT], K.P, yC).z;     // > 0: tophandens armbåge ligger bakom handen
  m.elbDownT = K.sh[iT].y - K.el[iT].y;
  m.shoDrop = K.sh[iT].y - K.sh[iL].y;                                // > 0: klubbsidans axel lägre
  m.chestYaw = (yC - yP) * DEG; m.pelvisYaw = yP * DEG; m.chestAbs = yC * DEG;
  // genomträngning: armens delar mot bål och lår, handskarna mot varandra och mot huvudet
  let clr = 9, what = '';
  for (let i = 0; i < 2; i++) {
    const pts = [[K.el[i], 0.03, 'elbow'], [V().lerpVectors(K.el[i], K.wr[i], 0.4), 0.045, 'farm'], [V().lerpVectors(K.el[i], K.wr[i], 0.75), 0.045, 'farm'], [K.wr[i], 0.045, 'wrist'], [glove(i), 0.055, 'glove']];
    for (const [p, r, nm] of pts) {
      let d = torsoDist(sk, p) - r; if (d < clr) { clr = d; what = nm + (i === iT ? 'T' : 'L') + '/torso'; }
      if (nm === 'elbow') continue;
      for (let l = 0; l < 2; l++) { d = segDist(p, K.hip[l], K.knee[l]) - 0.115 - r; if (d < clr) { clr = d; what = nm + (i === iT ? 'T' : 'L') + '/thigh'; } }
    }
  }
  m.clear = clr; m.clearAt = what;
  m.gloves = glove(0).distanceTo(glove(1)) - 0.11;
  m.headGlove = Math.min(glove(0).distanceTo(head), glove(1).distanceTo(head), K.wr[0].distanceTo(head), K.wr[1].distanceTo(head));
  m.faceGlove = Math.min(...[0, 1].map(i => { const f = fr(glove(i), head, yawOf(K.qH)); return f.z > 0 && Math.abs(glove(i).y - head.y) < 0.16 && Math.abs(f.x) < 0.14 ? f.z : 9; }));       // handske framför ansiktet: avstånd framåt, annars 9
  m.topChin = K.head.y - gT.y;
  // synlighet framifrån och snett framifrån (±45°): hur stor del av varje underarm som ligger utanför den andra armens projektion
  m.vis = 1; m.gloveGap = 9; m.fore = 1;
  for (const a of [0, Math.PI / 4, -Math.PI / 4]) {
    const c = Math.cos(a), s = Math.sin(a), pr = p => [p.x * c - p.z * s, p.y];
    for (let i = 0; i < 2; i++) {
      const o = 1 - i, S = [pr(K.sh[o]), pr(K.el[o]), pr(K.wr[o]), pr(glove(o))]; let out = 0;
      for (let k = 0; k <= 10; k++) { const p = pr(V().lerpVectors(K.el[i], K.wr[i], k / 10)); if (Math.min(d2(p[0], p[1], S[0][0], S[0][1], S[1][0], S[1][1]), d2(p[0], p[1], S[1][0], S[1][1], S[2][0], S[2][1]), d2(p[0], p[1], S[2][0], S[2][1], S[3][0], S[3][1])) > 0.075) out++; }
      m.vis = Math.min(m.vis, out / 11);
      const e = pr(K.el[i]), w = pr(K.wr[i]), s2 = pr(K.sh[i]);
      m.fore = Math.min(m.fore, (Math.hypot(e[0] - w[0], e[1] - w[1]) + Math.hypot(e[0] - s2[0], e[1] - s2[1])) / (D.UARM + D.FARM));      // armens projicerade längd (1 = helt i bildplanet)
    }
    const g0 = pr(glove(0)), g1 = pr(glove(1)); m.gloveGap = Math.min(m.gloveGap, Math.hypot(g0[0] - g1[0], g0[1] - g1[1]));
  }
  // underarmarna korsar varandra (framifrån) och överarmens lyft från bålen
  { const pr = p => [p.x, p.y]; m.armsCross = cross2(pr(K.el[0]), pr(K.wr[0]), pr(K.el[1]), pr(K.wr[1])) ? 1 : 0; }
  m.elev = [0, 1].map(i => { _v.subVectors(K.el[i], K.sh[i]); _w.subVectors(K.chest, K.neck); return _v.angleTo(_w) * DEG; });
  m.wrists = [K.wr[0].clone(), K.wr[1].clone()]; m.gT = gT; m.gL = gL; m.fT = fT; m.fL = fL; m.yC = yC; m.yP = yP;
  m.frontFoot = Math.hypot(K.P.x - K.foot[iT].x, K.P.z - K.foot[iT].z) - Math.hypot(K.P.x - K.foot[iL].x, K.P.z - K.foot[iL].z);       // < 0: bäckenet närmare den främre foten (tophandens sida)
  return m;
}

const mk = (hand, num = hand > 0 ? 47 : 44, o = {}) => new Skater(o.team || 'home', num, 'N', { hand, size: 1, ...o });
const SK = { 1: mk(1), [-1]: mk(-1) };
const pose = (hand, st, sk = SK[hand]) => { sk.pose({ ...Z, ...st }); return measure(sk); };
const f = (x, n = 2) => x === undefined ? '  –  ' : (x >= 0 ? ' ' : '') + x.toFixed(n);
const rng = a => [Math.min(...a), Math.max(...a)];
const R = {};                // resultat: nyckel → { L: [..], R: [..] } (tal eller intervall)
const put = (key, hand, val) => { (R[key] = R[key] || {})[hand > 0 ? 'L' : 'R'] = val; };

// ── galleriets poser ──
const G = {};
for (const hand of [1, -1]) for (const [nm, st] of Object.entries(POSES)) {
  const sk = REST_NUM[nm] !== undefined ? mk(hand, REST_NUM[nm]) : SK[hand];
  (G[nm] = G[nm] || {})[hand] = pose(hand, st, sk);
}
const NEUTRAL = ['idle', 'glide', 'stride1', 'stride2', 'stride3', 'stride4', 'turnL', 'turnR', 'crossL', 'crossR', 'carry1', 'carry2'], BASIC = ['idle', 'glide', 'stride1', 'stride2', 'stride3', 'stride4', 'carry1', 'carry2'];
const TWOH = Object.keys(POSES).filter(n => !/sprint|cele|rest|poke/.test(n));
const over = (names, hand, fn) => rng(names.map(n => fn(G[n][hand])));
for (const hand of [1, -1]) {
  put('A1 top hand lateral (own side) 0.10–0.25', hand, over(NEUTRAL, hand, m => m.topLat));
  put('A1 top hand in front of pelvis 0.15–0.35', hand, over(NEUTRAL, hand, m => m.topFront));
  put('A1 top hand above hip joint ≥ 0', hand, over(NEUTRAL, hand, m => m.topY));
  put('A1 top hand below lower ribs ≥ 0', hand, over(NEUTRAL, hand, m => m.topRib));
  put('A2 lower hand down the shaft 0.35–0.55', hand, over(NEUTRAL, hand, m => m.lowDown));
  put('A2 lower hand lateral (stick side) ≥ 0', hand, over(NEUTRAL, hand, m => m.lowLat));
  put('A2 lower hand in front of pelvis 0.25–0.50', hand, over(NEUTRAL, hand, m => m.lowFront));
  put('A2 lower hand below top hand > 0', hand, over(NEUTRAL, hand, m => m.lowBelow));
  put('A3 hand separation ≥ 0.35 (all two-handed poses)', hand, over(TWOH, hand, m => m.sep));
  put('A4 shaft angle 35–55° (idle/glide/stride/carry)', hand, over(BASIC, hand, m => m.shaft));
  put('A4 blade centre from pelvis 0.7–1.2', hand, over(BASIC, hand, m => m.bladeDist));
  put('A4 blade lateral (stick side) ≥ 0.25', hand, over(BASIC, hand, m => m.bladeLat));
  put('A4 shaft outside stick-side knee, front view ≥ 0', hand, over(NEUTRAL, hand, m => m.shaftAtKnee));
  put('A4 shaft crosses far leg, front view (count)', hand, NEUTRAL.reduce((a, n) => a + G[n][hand].crossFar, 0));
  put('A5 elbow flare beyond shoulder half-width ≤ 0.10: top', hand, over(NEUTRAL, hand, m => m.flareT));
  put('A5 elbow flare beyond shoulder half-width ≤ 0.10: lower', hand, over(NEUTRAL, hand, m => m.flareL));
  put('A5 top elbow behind hand > 0', hand, over(NEUTRAL, hand, m => m.elbBackT));
  put('A5 lower elbow angle ≥ 120° idle/glide', hand, over(['idle', 'glide'], hand, m => m.elbL));
  put('A5 lower elbow angle ≥ 100° carry', hand, over(['carry1', 'carry2'], hand, m => m.elbL));
  put('A5 lower elbow angle, stride/turn (info)', hand, over(['stride1', 'stride2', 'stride3', 'stride4', 'turnL', 'turnR', 'crossL', 'crossR'], hand, m => m.elbL));
  put('A6 top elbow angle 70–120°', hand, over(NEUTRAL, hand, m => m.elbT));
  put('A7 arm/glove clearance to torso and thighs ≥ 0.01', hand, over(NEUTRAL, hand, m => m.clear));
  put('A7 gloves apart (surface) ≥ 0', hand, over(TWOH, hand, m => m.gloves));
  put('B1 forearm visible outside other arm ≥ 0.60', hand, over(NEUTRAL, hand, m => m.vis));
  put('B1 glove centres apart in view ≥ 0.09', hand, over(NEUTRAL, hand, m => m.gloveGap));
  put('B1x arm projected length fraction, front/±45° (info)', hand, over(NEUTRAL, hand, m => m.fore));
  put('B2 elbow beyond shoulder line from behind ≤ 0.08', hand, over(NEUTRAL, hand, m => m.akimbo));
  put('B3 lower hand + blade on stick side: min(lowLat, bladeLat−0.25) ≥ 0', hand, over(BASIC, hand, m => Math.min(m.lowLat, m.bladeLat - 0.25)));
}

// ── C1: skärcykeln (6 m/s, 0,8 i kraft), 60 Hz ──
const ARMB = [B.uarmL, B.uarmR, B.farmL, B.farmR, B.handL, B.handR], prevQ = ARMB.map(() => new THREE.Quaternion());
function sweep(hand, n, stAt, sk = SK[hand]) {
  const out = []; let step = 0, flip = 0; const steps = [];
  for (let k = 0; k <= n; k++) {
    const m = pose(hand, stAt(k), sk); out.push(m);
    const s = ARMB.map((b, j) => { const a = k ? prevQ[j].angleTo(sk.bones[b].quaternion) * DEG : 0; prevQ[j].copy(sk.bones[b].quaternion); return a; });
    steps.push(s); if (k) step = Math.max(step, ...s);
  }
  for (let k = 2; k < steps.length - 1; k++) for (let j = 0; j < ARMB.length; j++) if (steps[k][j] > 8 && steps[k][j] > 2.5 * Math.max(steps[k - 1][j], steps[k + 1][j]) + 3) flip++;
  out.step = step; out.flip = flip; return out;
}
for (const hand of [1, -1]) {
  const f0 = 2.1, n = Math.round(60 * 2 / f0), S = sweep(hand, n, k => ({ speed: 6, vs: 6, effort: 0.8, phase: k / n * TAU, t: 0.3 + k / 60 }));
  const cy = S.map(m => m.chestAbs), py = S.map(m => m.pelvisYaw), bl = S.map(m => m.bladeX), tl = S.map(m => m.topRoot[0]), tz = S.map(m => m.topRoot[1]), el = S.map(m => m.elbL), et = S.map(m => m.elbT);
  // fas: korrelationen mellan bröstets och bäckenets vridning (−1 = rakt emot)
  const mean = a => a.reduce((x, y) => x + y, 0) / a.length, mc = mean(cy), mp = mean(py), corr = cy.reduce((a, c, i) => a + (c - mc) * (py[i] - mp), 0) / Math.sqrt(cy.reduce((a, c) => a + (c - mc) ** 2, 0) * py.reduce((a, c) => a + (c - mp) ** 2, 0) || 1);
  put('C1 chest yaw amplitude ±6–12°', hand, (Math.max(...cy) - Math.min(...cy)) / 2);
  put('C1 chest vs pelvis yaw correlation (−1 = counter-rotation)', hand, corr);
  put('C1 blade lateral sweep per stride 0.10–0.25', hand, Math.max(...bl) - Math.min(...bl));
  put('C1 top hand travel relative to pelvis, travel frame (not rigid) > 0.03', hand, Math.hypot(Math.max(...tl) - Math.min(...tl), Math.max(...tz) - Math.min(...tz)));
  put('C1 elbow angle variation over cycle: lower / top (info)', hand, [Math.max(...el) - Math.min(...el), Math.max(...et) - Math.min(...et)]);
  put('F1 stride cycle: max arm-bone step ≤ 8°/frame', hand, S.step);
  put('F1 stride cycle: flips (step > 2.5× neighbours)', hand, S.flip);
  put('A*  stride cycle: hand separation min', hand, Math.min(...S.map(m => m.sep)));
  put('A*  stride cycle: clearance min', hand, Math.min(...S.map(m => m.clear)));
  // C2: sprint med en hand
  const f1 = 2.6, n1 = Math.round(60 * 2 / f1), S1 = sweep(hand, n1, k => ({ speed: 8, vs: 8, effort: 1, hands: 0, phase: k / n1 * TAU, t: 0.3 + k / 60 }));
  const iT = hand > 0 ? 1 : 0, iL = 1 - iT, fz = S1.map(m => m.fL.z), sk = SK[hand];
  // fria handens läge fram/bak mot samma sidas fot (motfas: korrelation < 0)
  const footZ = []; for (let k = 0; k <= n1; k++) { pose(hand, { speed: 8, vs: 8, effort: 1, hands: 0, phase: k / n1 * TAU, t: 0.3 + k / 60 }); footZ.push(sk.K.foot[iL].z - sk.K.P.z); }
  const mz = mean(fz), mf = mean(footZ), c2 = fz.reduce((a, c, i) => a + (c - mz) * (footZ[i] - mf), 0) / Math.sqrt(fz.reduce((a, c) => a + (c - mz) ** 2, 0) * footZ.reduce((a, c) => a + (c - mf) ** 2, 0) || 1);
  put('C2 free hand fore–aft swing 0.35–0.60', hand, Math.max(...fz) - Math.min(...fz));
  put('C2 free hand vs same-side foot correlation < 0', hand, c2);
  put('C2 free arm elbow 80–110°', hand, rng(S1.map(m => m.elbL)));
  put('C2 free arm clearance to torso/thigh ≥ 0.01', hand, Math.min(...S1.map(m => m.clear)));
  put('C2 blade height (on or just above ice) ≤ 0.15', hand, rng(S1.map(m => m.bladeY)));
  put('C2 blade fore–aft drive (travel) > 0.10', hand, Math.max(...S1.map(m => m.bladeFront)) - Math.min(...S1.map(m => m.bladeFront)));
  put('C2 blade not beyond stick-side skate (front view) ≤ 0', hand, Math.max(...S1.map(m => m.bladeOut)));
  put('C2 stick-arm elbow (info)', hand, rng(S1.map(m => m.elbT)));
  put('F1 one-hand sprint cycle: max arm-bone step', hand, S1.step);
  // C3: svängar och översteg mot rak åkning
  const base = G.stride2[hand];
  for (const [nm, dir] of [['turnL', 1], ['turnR', -1], ['crossL', 1], ['crossR', -1]]) {
    const m = G[nm][hand], sk2 = SK[hand]; pose(hand, POSES[nm]);
    const st0 = { ...POSES[nm], turn: 0, roll: 0, cross: 0 }, m0 = pose(hand, st0), m1 = pose(hand, POSES[nm]);
    const K = sk2.K, inner = dir > 0 ? 0 : 1;
    put(`C3 ${nm}: blade shift toward inside ≥ 0.20`, hand, (m1.bladeLat - m0.bladeLat) * hand * dir);
    put(`C3 ${nm}: inside shoulder lower by (m) > 0`, hand, K.sh[1 - inner].y - K.sh[inner].y);
    put(`C3 ${nm}: grip keeps handedness: top lat / low lat`, hand, [m1.topLat, m1.lowLat]);
  }
  // C4 baklänges, C5 tvärstopp
  { const m = G.back[hand]; put('C4 backward: blade height ≤ 0.03, in front ≥ 0.5', hand, [m.bladeY, m.bladeFront]); put('C4 backward: hand separation ≥ 0.35, top hand lateral', hand, [m.sep, m.topLat]); put('C4 backward: clearance', hand, m.clear); }
  { const m = G.stop[hand]; put('C5 stop: blade height ≤ 0.03, in front ≥ 0.5', hand, [m.bladeY, m.bladeFront]); put('C5 stop: hands in front of pelvis top / lower ≥ 0.2', hand, [m.topFront, m.lowFront]); put('C5 stop: elbows top / lower (not folded: lower ≥ 110°)', hand, [m.elbT, m.elbL]); put('C5 stop: separation, clearance', hand, [m.sep, m.clear]); }

  // ── D: skott och passningar över hela klockan (60 Hz mot handlingens längd) ──
  const ADUR = [0.5, 0.5, 0.95, 0.32, 0.32, 0.7, 0.35, 0.35];
  const actSweep = (act, extra = {}, aim = 0) => { const n = Math.round(ADUR[act] * 60); return sweep(hand, n, k => ({ speed: 4, vs: 4, carry: act <= 4 && k / n < 0.62 ? 1 : 0, cw: act <= 4 && k / n < 0.62 ? 1 : 0, act, shoot: k / n, aim, t: 0.3 + k / 60, ...extra })); };
  for (const aim of [0, 0.5 * hand, -0.5 * hand]) {
    const tag = aim === 0 ? '' : aim * hand > 0 ? ' (aim to stick side)' : ' (aim to top-hand side)';
    const W = actSweep(1, {}, aim), n = W.length - 1, at = u => W[Math.round(u * n)];
    if (!tag) {
      put('D1 wrist: forearms cross in front view (frames)', hand, W.reduce((a, m) => a + m.armsCross, 0));
      put('D1 wrist wind-up (u=0.3): lower elbow, blade lateral, blade behind release (m)', hand, [at(0.3).elbL, at(0.3).bladeLat, 1.05 - (at(0.3).bladeFront + SK[hand].K.P.z)]);
      put('D1 wrist wind-up: top hand front of pelvis, height over hip', hand, [at(0.3).topFront, at(0.3).topY]);
      put('D1 wrist release (0.4→0.62): lower hand moves forward, top hand back (m)', hand, [at(0.62).fL.z - at(0.4).fL.z, at(0.62).fT.z - at(0.4).fT.z]);
      put('D1 wrist follow-through (u=0.95): blade height 0.3–1.0', hand, at(0.95).bladeY);
      put('D1 wrist follow-through: elbows top / lower ≥ 140°', hand, [at(0.95).elbT, at(0.95).elbL]);
      put('D1 wrist follow-through: chest yaw toward target side (°, + = top-hand shoulder forward)', hand, -at(0.95).chestAbs * hand);
      put('F1 wrist shot: max arm-bone step °/frame, flips', hand, [W.step, W.flip]);
    }
    put('D5 wrist' + tag + ': min glove–head ≥ 0.20, min clearance', hand, [Math.min(...W.map(m => m.headGlove)), Math.min(...W.map(m => m.clear))]);
    const S2 = actSweep(2, { speed: 2, vs: 2 }, aim), n2 = S2.length - 1, a2 = u => S2[Math.round(u * n2)];
    if (!tag) {
      const apex = S2.reduce((a, m) => m.bladeY > a.bladeY && S2.indexOf(m) < 0.5 * n2 ? m : a, S2[0]);
      put('D2 slap backswing: blade apex height 1.2–1.7', hand, apex.bladeY);
      put('D2 slap backswing apex: blade lateral (stick side), behind pelvis (m)', hand, [apex.bladeLat, -apex.bladeFront]);
      put('D2 slap backswing apex: lower elbow ≥ 150°', hand, apex.elbL);
      put('D2 slap: top hand below chin, min margin (m) > 0', hand, Math.min(...S2.map(m => m.topChin)));
      const ft = a2(0.95), sk3 = SK[hand]; pose(hand, { speed: 2, vs: 2, act: 2, shoot: 0.95, aim, t: 0.3 + 0.9 * 0.95 });
      const K = sk3.K, dir = V().subVectors(K.heel, ft.gT).setY(0).normalize();
      put('D2 slap follow-through (u=0.95): shaft heading error to target ≤ 30°', hand, Math.acos(clamp(dir.x * Math.sin(aim) + dir.z * Math.cos(aim), -1, 1)) * DEG);
      put('D2 slap follow-through: blade height, waist (P.y) and shoulder height', hand, [ft.bladeY, K.P.y, Math.min(K.sh[0].y, K.sh[1].y)]);
      put('D2 slap follow-through: elbows top / lower ≥ 140°', hand, [ft.elbT, ft.elbL]);
      put('D2 slap follow-through: weight on front leg (< 0)', hand, ft.frontFoot);
      put('D2 slap: min head–stick distance (whole swing) ≥ 0.25', hand, Math.min(...S2.map(m => m.headStick)));
      put('D2 slap: glove in front of face (frames)', hand, S2.reduce((a, m) => a + (m.faceGlove < 0.45 ? 1 : 0), 0));
      put('D2 slap: forearms cross in front view (frames)', hand, S2.reduce((a, m) => a + m.armsCross, 0));
      put('F1 slap shot: max arm-bone step °/frame, flips', hand, [S2.step, S2.flip]);
    }
    put('D5 slap' + tag + ': min glove–head ≥ 0.20, min clearance', hand, [Math.min(...S2.map(m => m.headGlove)), Math.min(...S2.map(m => m.clear))]);
  }
  for (const [act, nm] of [[3, 'forehand pass'], [4, 'backhand pass']]) {
    let hi = 0, cr = -9, ch = 9, hg = 9, cl = 9, bl = [9, -9], st = 0, fl = 0;
    for (const aim of act === 3 ? [-0.3 * hand, 0.4 * hand, 1.0 * hand] : [-0.7 * hand, -1.2 * hand, -2.0 * hand]) {       // backhand: mottagaren på tophandens sida
      const S3 = actSweep(act, {}, aim); hi = Math.max(hi, ...S3.map(m => m.bladeY)); cr = Math.max(cr, ...S3.map(m => -m.lowLat)); ch = Math.min(ch, ...S3.map(m => m.lowChest)); hg = Math.min(hg, ...S3.map(m => m.headGlove)); cl = Math.min(cl, ...S3.map(m => m.clear));
      bl = [Math.min(bl[0], ...S3.map(m => m.bladeLat)), Math.max(bl[1], ...S3.map(m => m.bladeLat))]; st = Math.max(st, S3.step); fl += S3.flip;
    }
    put(`D3 ${nm}: blade max height (along the ice) ≤ 0.12`, hand, hi);
    put(`D3 ${nm}: blade lateral range (− = top-hand side)`, hand, bl);
    put(`D3 ${nm}: lower hand across midline ≤ ${act === 4 ? '0.25' : '0'}`, hand, cr);
    put(`D3 ${nm}: lower hand below chest joint (m) > 0`, hand, ch);
    put(`D5 ${nm}: min glove–head, min clearance`, hand, [hg, cl]);
    put(`F1 ${nm}: max arm-bone step °/frame, flips`, hand, [st, fl]);
  }
  for (const [act, nm, extra] of [[5, 'receive', {}], [6, 'poke', {}], [7, 'faceoff', { crouch: 1, speed: 0, vs: 0 }]]) {
    const S4 = actSweep(act, extra, act === 6 ? 0.3 * hand : 0), mid = S4[Math.round((S4.length - 1) * 0.5)];
    put(`D4 ${nm}: blade max height ≤ 0.05`, hand, Math.max(...S4.map(m => m.bladeY)));
    put(`D4 ${nm}: arms visible (min forearm fraction, glove gap)`, hand, [Math.min(...S4.map(m => m.vis)), Math.min(...S4.map(m => m.gloveGap))]);
    if (act === 6) put('D4 poke (u=0.5): stick-arm elbow ≥ 150° (one-handed) / lower elbow', hand, [mid.elbT, mid.elbL]);
    put(`D5 ${nm}: min glove–head, min clearance`, hand, [Math.min(...S4.map(m => m.headGlove)), Math.min(...S4.map(m => m.clear))]);
    put(`F1 ${nm}: max arm-bone step °/frame, flips`, hand, [S4.step, S4.flip]);
  }
  // ── E: vila och målgester ──
  for (const nm of ['rest0', 'rest1', 'rest2']) { const m = G[nm][hand]; put(`E1 ${nm}: hands apart ≥ 0.30, blade height, clearance`, hand, [m.sep, m.bladeY, m.clear]); }
  { let eMax = 0, eMin = 180, elev = 0, hs = 9, cl = 9;
    for (const num of [45, 46, 47]) for (const act of [8, 9, 10]) for (let k = 0; k < 40; k++) { const sk4 = mk(hand, num), m = pose(hand, { speed: 3, vs: 3, act, cele: act === 10 ? 0.6 : 1, aim: act === 10 ? 1.2 : 0, t: k / 13 }, sk4); eMax = Math.max(eMax, ...m.elb); eMin = Math.min(eMin, ...m.elb); elev = Math.max(elev, ...m.elev); hs = Math.min(hs, m.headStick); cl = Math.min(cl, m.clear); }
    put('E2 celebrations: elbow angle range (35–175°)', hand, [eMin, eMax]); put('E2 celebrations: max upper-arm elevation ≤ 170°', hand, elev); put('E2 celebrations: min stick–head distance ≥ 0.14 (helmet radius)', hand, hs); put('E2 celebrations: min clearance (info)', hand, cl); }
  // F1: armbågens vinkel i alla galleriets poser
  put('F1 elbow angle range, all gallery poses 35–175°', hand, rng(Object.values(G).flatMap(g => g[hand].elb)));
}
put('F2 upper arm 0.30–0.34, forearm 0.27–0.30', 1, [D.UARM, D.FARM]); put('F2 upper arm 0.30–0.34, forearm 0.27–0.30', -1, [D.UARM, D.FARM]);
{ // ärmens bredd: mitt på överarmen mot underarm och handske (ur nätet i bindläget, vänster arm)
  const g = SK[1].body.geometry, P = g.attributes.position, SI = g.attributes.skinIndex, SW = g.attributes.skinWeight, YS = D.HIPY + D.WAIST + D.CHEST + D.SHOY, sx = SK[1].body.shoX;
  const width = (bones, y0, y1) => { let a = 9, b = -9, c = 9, d = -9; for (let i = 0; i < P.count; i++) { const bi = SW.getX(i) >= SW.getY(i) ? SI.getX(i) : SI.getY(i); if (!bones.includes(bi)) continue; const y = P.getY(i); if (y < y0 || y > y1) continue; a = Math.min(a, P.getX(i)); b = Math.max(b, P.getX(i)); c = Math.min(c, P.getZ(i)); d = Math.max(d, P.getZ(i)); } return [b - a, d - c]; };
  const ua = width([B.uarmL], YS - D.UARM * 0.6, YS - D.UARM * 0.4), el = width([B.uarmL, B.farmL], YS - D.UARM - 0.04, YS - D.UARM + 0.04), fa = width([B.farmL], YS - D.UARM - D.FARM * 0.8, YS - D.UARM - D.FARM * 0.3), gl = width([B.handL], YS - D.UARM - D.FARM - 0.12, YS - D.UARM - D.FARM + 0.12), sh = width([B.uarmL, B.chest], YS - 0.03, YS + 0.08);
  for (const h of [1, -1]) { put('F2 widths x/z: upper arm, elbow, forearm, glove', h, [ua[0], el[0], fa[0], gl[0]]); put('F2 forearm / upper-arm width ≥ 0.70; glove / upper-arm', h, [fa[0] / ua[0], gl[0] / ua[0]]); put('F2 elbow pad depth (z) vs upper arm depth: ratio > 1', h, el[1] / ua[1]); }
}

// ── G3: målvakt och domare ──
for (const [nm, o, sts] of [['goalie', { goalie: true }, [{}, { butterfly: 1 }, { gmove: 1 }, { reach: 0.8, reachY: 0.9 }, { reach: -0.8, reachY: 0.9 }, { look: 0.8 }]], ['official', { team: 'ref', noStick: true, upright: true }, [{}, { speed: 5, vs: 5, effort: 0.8, phase: 1 }, { speed: 5, vs: 5, effort: 0.8, phase: 4 }, { rest: 1 }, { sig: 2, sigT: 0.5 }, { sig: 3, sigT: 0.5 }, { sig: 1, sigT: 0.5, aim: 1 }, { sig: 5, sigT: 0.7 }, { sig: 6, sigT: 0.7, aim: 1 }]]]) for (const hand of [1, -1]) {
  const sk = mk(hand, nm === 'goalie' ? 32 : 12, o); let cl = 9, at = '', vis = 1, e = [180, 0];
  for (const st of sts) for (const t of [0.3, 1.1]) { const m = pose(hand, { ...st, t }, sk); if (m.clear < cl) { cl = m.clear; at = m.clearAt + ' ' + JSON.stringify(st); } vis = Math.min(vis, m.vis); e = [Math.min(e[0], ...m.elb), Math.max(e[1], ...m.elb)]; }
  put(`G3 ${nm}: A7 min clearance`, hand, cl); put(`G3 ${nm}: B1 min forearm visible fraction`, hand, vis); put(`G3 ${nm}: F1 elbow range`, hand, e);
  if (process.argv.includes('--v')) console.log(nm, hand, 'worst clearance at', at);
}

// ── levande spel: alla utespelare, varje bildruta ──
const secs = Number(arg('live', 120));
if (secs > 0) {
  const game = new Game(), all = game.all, sks = all.map(p => new Skater(p.team === 0 ? 'home' : p.team === 1 ? 'away' : 'ref', p.number, p.name, { goalie: p.goalie, hand: p.hand, noStick: !!p.official, upright: !!p.official, armband: p.official === 'ref' }));
  const acc = { 1: {}, [-1]: {} }, tally = (hand, key, bad, val) => { const a = acc[hand][key] || (acc[hand][key] = { n: 0, bad: 0, lo: 9e9, hi: -9e9 }); a.n++; if (bad) a.bad++; if (val < a.lo) a.lo = val; if (val > a.hi) a.hi = val; };
  const prev = sks.map(s => ARMB.map(b => s.bones[b].quaternion.clone())), st1 = sks.map(() => new Float32Array(6)), st2 = sks.map(() => new Float32Array(6)), ok = sks.map(() => 0);
  const other = { goalie: { n: 0, clr: 9, vis: 1, e: [180, 0] }, official: { n: 0, clr: 9, vis: 1, e: [180, 0] } };
  for (let i = 0; i < 60 * secs; i++) {
    if (i === 1500) game.forceGoal(0); if (i === 4200) game.forcePen = true; if (i === 5600) game.forceGoal(1);
    if (game.phase === 'goal' && game.phaseT > 8) game.startFaceoff([0, 0]);
    const tele = all.map(p => [p.x, p.z, p.sit, p.number, p.h]);
    game.update(1 / 60);
    for (const e of game.events) if (e.type === 'change') { const k = all.indexOf(e.player); sks[k].setIdentity(e.player.number, e.player.name, e.player.hand); ok[k] = 0; }
    game.events.length = 0;
    all.forEach((p, k) => {
      p.t = i / 60; const sk = sks[k]; sk.pose(p);
      const jump = Math.hypot(p.x - tele[k][0], p.z - tele[k][1]) > 0.5 || p.sit !== tele[k][2] || p.number !== tele[k][3] || Math.abs(p.h - tele[k][4]) > 0.5;
      const s = ARMB.map((b, j) => { const a = prev[k][j].angleTo(sk.bones[b].quaternion) * DEG; prev[k][j].copy(sk.bones[b].quaternion); return a; });
      if (p.sit || p.box > 0) { ok[k] = 0; return; }
      const m = measure(sk), hand = sk.hand;
      if (p.goalie || p.official) { const o = other[p.goalie ? 'goalie' : 'official']; o.n++; o.clr = Math.min(o.clr, m.clear); o.vis = Math.min(o.vis, m.vis); o.e = [Math.min(o.e[0], ...m.elb), Math.max(o.e[1], ...m.elb)]; }
      else {
        const acting = p.shoot >= 0, two = p.hands > 0.97 && p.cele < 0.02 && p.rest < 0.05 && (p.act || 0) < 8, neutral = two && !acting && !(p.fol >= 0) && p.crouch < 0.05 && p.brake < 0.05;
        const cat = acting ? 'act' : neutral ? 'neutral' : 'other';
        if (neutral) {
          tally(hand, 'A1 top hand lateral 0.10–0.25', m.topLat < 0.10 || m.topLat > 0.25, m.topLat); tally(hand, 'A1 top hand across midline (< 0)', m.topLat < 0, m.topLat);
          tally(hand, 'A1 top hand front 0.15–0.35', m.topFront < 0.15 || m.topFront > 0.35, m.topFront); tally(hand, 'A1 top hand hip..ribs', m.topY < 0 || m.topRib < 0, m.topY);
          tally(hand, 'A2 lower hand down shaft 0.35–0.55', m.lowDown < 0.35 || m.lowDown > 0.55, m.lowDown); tally(hand, 'A2 lower hand lateral ≥ 0', m.lowLat < 0, m.lowLat);
          tally(hand, 'A2 lower hand front 0.25–0.50', m.lowFront < 0.25 || m.lowFront > 0.50, m.lowFront);
          tally(hand, 'A4 shaft angle 35–55°', m.shaft < 35 || m.shaft > 55, m.shaft); tally(hand, 'A4 blade from pelvis 0.7–1.2', m.bladeDist < 0.7 || m.bladeDist > 1.2, m.bladeDist); tally(hand, 'A4 blade lateral ≥ 0.25', m.bladeLat < 0.25, m.bladeLat);
          tally(hand, 'A4 shaft crosses far leg', m.crossFar > 0, m.crossFar); tally(hand, 'A4 shaft outside stick-side knee ≥ 0', m.shaftAtKnee < 0, m.shaftAtKnee);
          tally(hand, 'A5 flare top ≤ 0.10', m.flareT > 0.10, m.flareT); tally(hand, 'A5 flare lower ≤ 0.10', m.flareL > 0.10, m.flareL); tally(hand, 'A5 top elbow behind hand', m.elbBackT <= 0, m.elbBackT);
          tally(hand, 'A5 lower elbow ≥ 100°', m.elbL < 100, m.elbL); tally(hand, 'A6 top elbow 70–120°', m.elbT < 70 || m.elbT > 120, m.elbT);
          tally(hand, 'B1 forearm visible ≥ 0.60', m.vis < 0.6, m.vis); tally(hand, 'B1 glove gap ≥ 0.09', m.gloveGap < 0.09, m.gloveGap); tally(hand, 'B2 akimbo ≤ 0.08', m.akimbo > 0.08, m.akimbo); tally(hand, 'B2 akimbo ≤ 0.12 (info)', m.akimbo > 0.12, m.akimbo); tally(hand, 'A6 top elbow ≥ 62° (info)', m.elbT < 62, m.elbT); tally(hand, 'A1 top hand lateral ≤ 0.30 (info)', m.topLat > 0.30, m.topLat); tally(hand, 'A2 lower hand lateral ≥ −0.05 (info)', m.lowLat < -0.05, m.lowLat);
          tally(hand, 'G2 blade flat on ice: heel/toe height ≤ 0.02', Math.max(Math.abs(m.heelY), Math.abs(m.toeY)) > 0.02, Math.max(Math.abs(m.heelY), Math.abs(m.toeY)));
          if (p.carry) tally(hand, 'G2 puck on blade when carrying ≤ 0.05', m.puckOff > 0.05, m.puckOff);
        }
        if (two && p.crouch < 0.05) tally(hand, 'A3 hand separation ≥ 0.35 (two-handed)', m.sep < 0.35, m.sep);
        if (two) { tally(hand, 'grip on shaft: lower hand off the shaft line ≤ 0.02', m.lowOff > 0.02, m.lowOff); tally(hand, 'grip on shaft: top hand off the shaft line ≤ 0.02', m.topOff > 0.02, m.topOff); }
        if (p.hands < 0.03 && p.cele < 0.02 && p.rest < 0.05 && !acting && p.speed > 5) { tally(hand, 'C2 one-hand: free elbow 80–110°', m.elbL < 80 || m.elbL > 110, m.elbL); tally(hand, 'C2 one-hand: blade height ≤ 0.15', m.bladeY > 0.15, m.bladeY); tally(hand, 'C2 one-hand: blade not beyond stick-side skate', m.bladeOut > 0, m.bladeOut); }
        tally(hand, `A7 clearance ≥ 0.01 (${cat})`, m.clear < 0.01, m.clear); tally(hand, `A7 clearance ≥ −0.02 (${cat})`, m.clear < -0.02, m.clear);
        tally(hand, 'F1 elbow 35–175°: min', Math.min(...m.elb) < 35, Math.min(...m.elb)); tally(hand, 'F1 elbow 35–175°: max', Math.max(...m.elb) > 175, Math.max(...m.elb));
        if (p.cele < 0.02 && (p.act || 0) < 8) tally(hand, 'D5 gloves ≥ 0.20 from head (not celebrating)', m.headGlove < 0.20, m.headGlove);
        if (acting) { tally(hand, 'D5 act: stick ≥ 0.25 from head', m.headStick < 0.25, m.headStick); if (p.act <= 2) tally(hand, 'D1/D2 shot: forearms cross (front view)', m.armsCross > 0, m.armsCross); if (p.act === 2) tally(hand, 'D2 slap: top hand below chin', m.topChin < 0, m.topChin); }
        if (ok[k] >= 2 && !jump) { const mx = Math.max(...st1[k]); if (mx > 45 && process.argv.includes('--v')) console.log(`live step ${mx.toFixed(0)}° at frame ${i - 1}, figure ${k} (${p.role}), act ${p.act}/${p.shoot.toFixed(2)}, fol ${p.fol.toFixed(2)}/${p.folA}, hands ${p.hands.toFixed(2)}, cele ${p.cele.toFixed(2)}`); tally(hand, 'F1 arm-bone step ≤ 8°/frame (' + (acting ? 'act' : 'skating') + ')', mx > 8, mx); let fl = 0; for (let j = 0; j < 6; j++) if (st1[k][j] > 8 && st1[k][j] > 2.5 * Math.max(st2[k][j], s[j]) + 3) fl++; tally(hand, 'F1 arm-bone flips (step > 2.5× neighbours)', fl > 0, fl); }
      }
      st2[k].set(st1[k]); st1[k].set(s); ok[k] = jump ? 0 : ok[k] + 1;
    });
  }
  for (const hand of [1, -1]) for (const [key, a] of Object.entries(acc[hand])) put(`LIVE ${secs}s ${key}`, hand, { n: a.n, bad: a.bad, lo: a.lo, hi: a.hi });
  for (const [nm, o] of Object.entries(other)) for (const hand of [1, -1]) put(`LIVE ${secs}s G3 ${nm}: frames, min clearance, min forearm visible, elbow range`, hand, [o.n, o.clr, o.vis, ...o.e]);
}

// ── utskrift ──
const show = v => v === undefined ? '–' : typeof v === 'number' ? f(v).trim() : Array.isArray(v) ? v.map(x => f(x).trim()).join(' … ') : `${(100 * v.bad / Math.max(v.n, 1)).toFixed(1)}% bad of ${v.n} [${f(v.lo).trim()} … ${f(v.hi).trim()}]`;
const cmp = arg('cmp') ? JSON.parse(fs.readFileSync(arg('cmp'), 'utf8')) : null;
if (process.argv.includes('--table')) {
  const cols = ['topLat', 'topFront', 'topY', 'lowLat', 'lowFront', 'lowDown', 'sep', 'shaft', 'bladeDist', 'bladeLat', 'bladeY', 'flareT', 'flareL', 'akimbo', 'elbT', 'elbL', 'clear', 'vis', 'shaftAtKnee', 'crossFar', 'gloveGap'];
  console.log('pose'.padEnd(10) + cols.map(c => c.slice(0, 7).padStart(8)).join('') + '  clearAt');
  for (const [nm, g] of Object.entries(G)) for (const hand of [1, -1]) console.log((nm + (hand > 0 ? ' L' : ' R')).padEnd(10) + cols.map(c => (g[hand][c] === undefined ? '–' : g[hand][c].toFixed(c === 'shaft' || c.startsWith('elb') ? 0 : 2)).padStart(8)).join('') + '  ' + g[hand].clearAt);
} else if (arg('pose')) { for (const hand of [1, -1]) { const m = G[arg('pose')][hand]; console.log(arg('pose'), hand > 0 ? 'L-shot' : 'R-shot', Object.fromEntries(Object.entries(m).filter(([k, v]) => typeof v === 'number' || typeof v === 'string' || (Array.isArray(v) && typeof v[0] === 'number')).map(([k, v]) => [k, typeof v === 'number' ? +v.toFixed(3) : typeof v === 'string' ? v : v.map(x => +x.toFixed(2))]))); } }
else for (const [key, v] of Object.entries(R)) {
  if (cmp) { const b = cmp[key] || {}; console.log(`${key}\n    L-shot  ${show(b.L)}  →  ${show(v.L)}\n    R-shot  ${show(b.R)}  →  ${show(v.R)}`); }
  else console.log(`${key.padEnd(74)} L ${show(v.L).padEnd(34)} R ${show(v.R)}`);
}
if (arg('json')) fs.writeFileSync(arg('json'), JSON.stringify(R));
