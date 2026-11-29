// Mäter posen mot specens checklista, utan webbläsare.
const ROOT = decodeURIComponent(new URL('../src/', import.meta.url).pathname);
const THREE = await import('three');
const { Skater } = await import(ROOT + 'players.js');
const { B, D } = await import(ROOT + 'body.js');
const { Game } = await import(ROOT + 'game.js');
const DEG = 180 / Math.PI, TAU = Math.PI * 2;
const Z = { x: 0, z: 0, h: 0, t: 0, speed: 0, phase: 0, effort: 0, roll: 0, crouch: 0, carry: 0, shoot: -1, cele: 0, butterfly: 0, look: 0, sit: 0, mdir: 0, turn: 0, accel: 0, hands: 1, act: 0, aim: 0, sig: 0, sigT: 0, gmove: 0, reach: 0 };
const sk = new Skater('home', 10, 'NILSSON', { hand: 1, size: 1 });
const v = () => new THREE.Vector3();
const knee = i => { const K = sk.K, a = v().subVectors(K.hip[i], K.knee[i]), b = v().subVectors(K.foot[i], K.knee[i]); return a.angleTo(b) * DEG; };
const wp = (bone, x, y, z) => { sk.root.updateMatrixWorld(true); const b = sk.bones[bone]; return v().set(x, y, z).applyMatrix4(new THREE.Matrix4().multiplyMatrices(b.matrixWorld, sk.skeleton.boneInverses[bone])); };
// skenans främre och bakre ände (bindläge: fot vid (±HIPX, ANKLE, 0); skenans underkant y = 0)
const runner = i => { const s = i ? -1 : 1, bn = i ? B.footR : B.footL; return [wp(bn, s * D.HIPX, 0, -0.09), wp(bn, s * D.HIPX, 0, 0.19)]; };
const P = st => { sk.pose({ ...Z, ...st }); return sk.K; };
const out = (n, s) => console.log(n.padEnd(34), s);

// 1 stilla
let K = P({});
const head = wp(B.head, 0, 1.665 + 0.262, -0.012);
const trunk = Math.atan2(K.neck.z - K.P.z, K.neck.y - K.P.y) * DEG;
out('1 idle knee/trunk/helmet top', `${knee(0).toFixed(1)}° ${knee(1).toFixed(1)}°  lean ${trunk.toFixed(1)}°  top ${head.y.toFixed(3)} m`);

// 2,3,4 sprint
let maxPush = 0, glideMid = 0, ext = null, liftMax = 0, runMax = 0, runMin = 0;
for (let k = 0; k < 400; k++) {
  const u = k / 400; K = P({ speed: 8.5, effort: 1, phase: u * TAU, hands: 0 });
  const kn = knee(0); if (kn > maxPush) { maxPush = kn; ext = { u, lat: K.foot[0].x - K.P.x, back: K.P.z - K.foot[0].z }; }
  if (Math.abs(u - 0.325) < 0.002) glideMid = knee(0);
  for (const i of [0, 1]) { const ui = (u + i * 0.5) % 1, on = ui >= 0.92 || ui < 0.50, r = runner(i); if (on) for (const p of r) { runMax = Math.max(runMax, p.y); runMin = Math.min(runMin, p.y); } else liftMax = Math.max(liftMax, Math.min(r[0].y, r[1].y)); }
}
out('2 sprint push knee max', `${maxPush.toFixed(1)}° at u=${ext.u.toFixed(2)};  knee at mid-push ${glideMid.toFixed(1)}°`);
out('3 push extent', `lateral ${ext.lat.toFixed(3)} m, behind pelvis ${ext.back.toFixed(3)} m`);
out('4 stance runner y range', `${(runMin * 1000).toFixed(1)} .. ${(runMax * 1000).toFixed(1)} mm; recovery lift ${(liftMax * 100).toFixed(1)} cm`);
// 4b med sväng
let rm = 0;
for (const roll of [-0.6, -0.3, 0.3, 0.6]) for (let k = 0; k < 100; k++) { const u = k / 100; P({ speed: 7, effort: 0.2, phase: u * TAU, roll, turn: Math.tan(roll) * 9.81 / 7 }); for (const i of [0, 1]) { const ui = (u + i * 0.5) % 1; if (ui >= 0.93 || ui < 0.49) for (const p of runner(i)) rm = Math.max(rm, Math.abs(p.y)); } }
out('4 runner |y| max with roll ±0.6', `${(rm * 1000).toFixed(1)} mm`);
K = P({ speed: 7, effort: 0, roll: 0.6, turn: Math.tan(0.6) * 9.81 / 7 });
out('13 turn lean / lead / knees', `lean ${(Math.atan2(K.P.x - (K.foot[0].x + K.foot[1].x) / 2, K.P.y) * DEG).toFixed(1)}° (want ${(0.6 * DEG).toFixed(1)}°), inside lead ${(K.foot[0].z - K.foot[1].z).toFixed(3)} m, knees in ${knee(0).toFixed(0)}° out ${knee(1).toFixed(0)}°`);

// 5 sidglidning: jämn fart rakt fram, skenans riktning mot dess fart över isen
for (const [spd, eff] of [[3, 1], [5, 0.6], [8.5, 1]]) {
  let worst = 0, dt = 1 / 240, ph = 0, x = 0, prev = [null, null];
  const f = 2.1 + 0.5 * Math.min(1, Math.max(0, (spd - 6) / 3)) ** 2 * (3 - 2 * Math.min(1, Math.max(0, (spd - 6) / 3)));
  for (let k = 0; k < 600; k++) {
    ph += dt * Math.PI * f; x += spd * dt; sk.pose({ ...Z, z: x, speed: spd, effort: eff, phase: ph });
    for (const i of [0, 1]) { const r = runner(i), mid = v().addVectors(r[0], r[1]).multiplyScalar(0.5), u = (ph / TAU + i * 0.5) % 1;
      if (prev[i] && (u >= 0.94 || u < 0.49)) { const vel = v().subVectors(mid, prev[i]), dir = v().subVectors(r[1], r[0]); vel.y = 0; dir.y = 0; if (vel.length() / dt > 1) worst = Math.max(worst, vel.angleTo(dir) * DEG); }
      prev[i] = mid; }
  }
  out(`5 slip angle max @${spd} m/s`, `${worst.toFixed(1)}°`);
}

// 7,8 klubban, per läge
for (const [nm, st] of [['idle', {}], ['sprint 2h', { speed: 8.5, effort: 1 }], ['sprint 1h', { speed: 8.5, effort: 1, hands: 0 }], ['carry slow', { speed: 3, effort: 0.5, carry: 1 }], ['carry fast', { speed: 7, effort: 0.6, carry: 1 }], ['faceoff', { crouch: 1 }], ['coast', { speed: 5 }]]) {
  let handMax = -9, shoMax = -9, headMin = 9, heelMax = 0, toeMax = 0, shaft = [90, 0], pk = 0, hy = [9, 0], low = [9, 0];
  for (let k = 0; k < 120; k++) {
    K = P({ ...st, phase: k / 120 * TAU, t: k / 60 });
    const hand = K.wr[1];
    handMax = Math.max(handMax, hand.y - K.chest.y); shoMax = Math.max(shoMax, hand.y - K.sh[1].y); headMin = Math.min(headMin, hand.distanceTo(K.head.clone().add(v().set(0, 0.12, 0).applyQuaternion(K.qH))));
    hy = [Math.min(hy[0], hand.y), Math.max(hy[1], hand.y)]; low = [Math.min(low[0], K.wr[0].y), Math.max(low[1], K.wr[0].y)];
    const heel = wp(B.bladeA, 0, 0, 1.0), toe = wp(B.bladeA, 0, -Math.cos(D.LIE) * 0.27, 1.0 + Math.sin(D.LIE) * 0.27);
    heelMax = Math.max(heelMax, Math.abs(heel.y)); toeMax = Math.max(toeMax, Math.abs(toe.y));
    const el = Math.asin(K.sd.y) * DEG; shaft = [Math.min(shaft[0], el), Math.max(shaft[1], el)];
    pk = Math.max(pk, v().copy(K.puck).sub(v().copy(K.heel).addScaledVector(K.bd, 0.135)).setY(0).length());
  }
  out('7/8 ' + nm, `top hand y ${hy[0].toFixed(2)}–${hy[1].toFixed(2)} (chest joint ${handMax >= 0 ? '+' : ''}${handMax.toFixed(2)}, shoulder ${shoMax.toFixed(2)}, head ${headMin.toFixed(2)}); low hand y ${low[0].toFixed(2)}–${low[1].toFixed(2)}; heel/toe ${(heelMax * 100).toFixed(1)}/${(toeMax * 100).toFixed(1)} cm; shaft ${shaft[0].toFixed(0)}–${shaft[1].toFixed(0)}°; puck ${(pk * 100).toFixed(1)} cm`);
}

// 9 puckföring
{ let xs = [], cups = [], sides = []; for (let k = 0; k < 240; k++) { K = P({ speed: 2.5, effort: 0.3, carry: 1, t: k / 240 }); xs.push(K.puck.x); const q = sk.bones[B.bladeA].quaternion.clone().premultiply(sk.bones[B.stickL].quaternion.clone().invert()); cups.push(2 * Math.acos(Math.min(1, Math.abs(q.w))) * DEG); }
  let zc = 0; const m = xs.reduce((a, b) => a + b) / xs.length; for (let k = 1; k < xs.length; k++) if ((xs[k] - m) * (xs[k - 1] - m) < 0) zc++;
  out('9 stickhandling', `${(zc / 2).toFixed(1)} Hz, ±${((Math.max(...xs) - Math.min(...xs)) / 2).toFixed(3)} m, cup up to ${Math.max(...cups).toFixed(0)}°`); }

// 10, 11 skott
for (const [act, dur, name] of [[1, 0.5, '10 wrist'], [2, 0.95, '11 slap']]) {
  let tw = [9, -9], apex = 0, rel = null, kick = 0;
  for (let k = 0; k <= 200; k++) { const u = k / 200; K = P({ speed: 4, effort: 0.2, carry: u < 0.62 ? 1 : 0, shoot: u, act, phase: 1 });
    const e = new THREE.Euler().setFromQuaternion(K.qC, 'YXZ'); tw = [Math.min(tw[0], e.y), Math.max(tw[1], e.y)];
    const mid = wp(B.bladeA, 0, -Math.cos(D.LIE) * 0.135, 1.0 + Math.sin(D.LIE) * 0.135); apex = Math.max(apex, mid.y);
    if (k === 124) rel = { y: mid.y, d: Math.hypot(mid.x - 0.34, mid.z - 1.05) };
    kick = Math.max(kick, Math.min(...runner(0).map(p => p.y))); }
  out(name, `release: blade ${(rel.y * 100).toFixed(1)} cm up, ${(rel.d * 100).toFixed(1)} cm from puck; chest twist range ${((tw[1] - tw[0]) * DEG).toFixed(0)}°; apex ${apex.toFixed(2)} m; back skate lift ${(kick * 100).toFixed(0)} cm; dur ${dur}s`);
}

// 14 baklänges
{ let ym = 0, xr = [9, -9]; for (let k = 0; k < 200; k++) { K = P({ speed: 4, effort: 0.8, mdir: Math.PI, phase: k / 200 * TAU }); for (const i of [0, 1]) for (const p of runner(i)) ym = Math.max(ym, Math.abs(p.y)); xr = [Math.min(xr[0], K.foot[0].x), Math.max(xr[1], K.foot[0].x)]; }
  out('14 backward', `runner |y| max ${(ym * 1000).toFixed(1)} mm, lateral carve ${(xr[1] - xr[0]).toFixed(3)} m, knee ${knee(0).toFixed(0)}°`); }

// 18 målvakt
{ const gk = new Skater('away', 32, 'S', { goalie: true, hand: 1 }); const kn = i => { const K = gk.K, a = v().subVectors(K.hip[i], K.knee[i]), b = v().subVectors(K.foot[i], K.knee[i]); return a.angleTo(b) * DEG; };
  gk.pose({ ...Z }); let G = gk.K;
  console.log('18 goalie stance'.padEnd(34), `skates ${(G.foot[0].x - G.foot[1].x).toFixed(2)} m apart, knees ${kn(0).toFixed(0)}°, gloves x ${G.wr[0].x.toFixed(2)} / ${G.wr[1].x.toFixed(2)}, y ${G.wr[0].y.toFixed(2)} / ${G.wr[1].y.toFixed(2)}`);
  gk.pose({ ...Z, butterfly: 1 }); G = gk.K;
  gk.root.updateMatrixWorld(true);
  const toe = i => new THREE.Vector3((i ? -1 : 1) * D.HIPX, D.ANKLE - 0.04, 0.2).applyMatrix4(new THREE.Matrix4().multiplyMatrices(gk.bones[i ? B.footR : B.footL].matrixWorld, gk.skeleton.boneInverses[i ? B.footR : B.footL]));
  const pz = new THREE.Vector3(0, 0, 1).applyQuaternion(gk.bones[B.padL].quaternion);
  console.log('18 butterfly'.padEnd(34), `knee joints y ${G.knee[0].y.toFixed(3)} / ${G.knee[1].y.toFixed(3)}, toes ${(toe(0).x - toe(1).x).toFixed(2)} m apart, pad face tilt ${(Math.asin(pz.y) * DEG).toFixed(0)}° from vertical, trunk ${(Math.atan2(G.neck.z - G.P.z, G.neck.y - G.P.y) * DEG).toFixed(0)}°`); }

// 6, 12 i matchen: skär per sekund från stillastående, och hopp i benens vridning (ett steg mycket större än grannarna)
{ const game = new Game(), all = game.all, sks = all.map(p => new Skater(p.team === 0 ? 'home' : p.team === 1 ? 'away' : 'ref', p.number, p.name, { goalie: p.goalie, hand: p.hand, noStick: !!p.official, upright: !!p.official, armband: p.official === 'ref' }));
  const NBn = sks[0].bones.length, names = Object.keys(B);
  const prev = sks.map(s => s.bones.map(b => b.quaternion.clone())), st1 = sks.map(() => new Float32Array(NBn)), st2 = sks.map(() => new Float32Array(NBn)), inf1 = sks.map(() => null), ok1 = sks.map(() => false), ok2 = sks.map(() => false);
  let worst = 0, wi = null, big = 0; const hist = {}, pops = [];
  const ring = sks.map(() => []), f3 = v => `(${v.x.toFixed(2)},${v.y.toFixed(2)},${v.z.toFixed(2)})`, seen = new Set(); let dumped = 0; const NDUMP = Number(process.argv[4] || 0), SKIP = Number(process.argv[5] || 0);
  const starts = [], secs = Number(process.argv[2] || 240);
  // Vilka tillståndsfält ändrades ryckigt i bildrutan med hoppet: steget är stort och mer än 2,5 gånger stegen före och efter.
  const SF = ['act', 'shoot', 'cele', 'hands', 'brake', 'cross', 'start', 'rest', 'sit', 'y', 'crouch', 'effort', 'speed', 'vs', 'mdir', 'turn', 'roll', 'accel', 'spin', 'pflex', 'plean', 'chestTo', 'look', 'aim', 'sig', 'sigT', 'butterfly', 'gmove', 'reach', 'reachY', 'cw', 'side', 'h', 'o', 'piv', 'stop', 'over', 'changing'];
  const GF = ['wRun', 'wPiv', 'wBack', 'wStop', 'S', 'wCross', 'moving', 'rest', 'psiL', 'fr'];
  const DISC = new Set(['act', 'sig', 'sit', 'side', 'o', 'changing']), ANG = new Set(['mdir', 'aim', 'h']), THR = { speed: 0.08, vs: 0.05, y: 0.01, pflex: 0.6, plean: 0.6, accel: 0.5, turn: 0.05, spin: 0.1, fr: 0.05, cxp: 0.004, cxz: 0.004 };
  const snap = (p, K) => { const o = {}; for (const f of SF) o[f] = f === 'piv' || f === 'stop' || f === 'over' ? (p[f] >= 0 ? p[f] : -1) : f === 'changing' ? (p.changing ? 1 : 0) : +(p[f] ?? 0); for (const f of GF) o['g.' + f] = K.gw[f] ?? 0; return o; };
  const snaps = all.map(() => []);
  const dlt = (f, a, b) => { let d = b[f] - a[f]; if (ANG.has(f)) { d = (d + Math.PI) % TAU; if (d < 0) d += TAU; d -= Math.PI; } return d; };
  const changed = (k) => { const S4 = snaps[k]; if (S4.length < 4) return []; const [s0, s1, s2, s3] = S4, out = [];
    for (const f of Object.keys(s0)) { const d0 = Math.abs(dlt(f, s0, s1)), d1 = Math.abs(dlt(f, s1, s2)), d2 = Math.abs(dlt(f, s2, s3)), base = f.replace('g.', '');
      if (DISC.has(f) ? d1 > 0 : d1 > (THR[base] ?? 0.02) && d1 > 2.5 * Math.max(d0, d2)) out.push(f + ':' + (+dlt(f, s1, s2).toFixed(3)));
      else if ((f === 'piv' || f === 'stop' || f === 'over') && (s1[f] < 0) !== (s2[f] < 0)) out.push(f + (s2[f] < 0 ? ':end' : ':begin')); }
    return out; };
  for (let i = 0; i < 60 * secs; i++) {
    if (i === 2000) game.forceGoal(0); if (i === 7000) game.forcePen = true; if (i === 9000) game.forceGoal(1);
    if (game.phase === 'goal' && game.phaseT > 8) game.startFaceoff([0, 0]);
    const tele = all.map(p => [p.x, p.z, p.sit, p.number, p.h]);
    game.update(1 / 60); game.events.length = 0;
    all.forEach((p, k) => {
      p.t = i / 60; sks[k].pose(p); snaps[k].push(snap(p, sks[k].K)); if (snaps[k].length > 4) snaps[k].shift();
      const jump = Math.hypot(p.x - tele[k][0], p.z - tele[k][1]) > 0.5 || p.sit !== tele[k][2] || p.number !== tele[k][3] || Math.abs(p.h - tele[k][4]) > 0.5;
      const info = { frame: i, k, who: p.role || p.official, act: p.act, shoot: +p.shoot.toFixed(2), cele: +p.cele.toFixed(2), sp: +p.speed.toFixed(1), acc: +p.accel.toFixed(1), brk: +p.brake.toFixed(2), md: +p.mdir.toFixed(2), turn: +p.turn.toFixed(2), eff: +p.effort.toFixed(2), cr: +p.crouch.toFixed(2), hands: +p.hands.toFixed(2), bf: +p.butterfly.toFixed(2), sig: p.sig, sigT: +p.sigT.toFixed(2), carry: p.carry, cw: +p.cw.toFixed(2), ph: +((p.phase / TAU) % 1).toFixed(3) };
      { const K = sks[k].K; ring[k].push(`   f${i} md=${p.mdir.toFixed(2)} sp=${p.speed.toFixed(1)} ph=${((p.phase / TAU) % 1).toFixed(2)} st=${p.start.toFixed(2)} vs=${p.vs.toFixed(1)} spin=${p.spin.toFixed(2)} pf=${p.pflex.toFixed(0)} rest=${p.rest.toFixed(2)} brk=${p.brake.toFixed(2)} turn=${p.turn.toFixed(2)} roll=${p.roll.toFixed(2)} eff=${p.effort.toFixed(2)} cw=${p.cw.toFixed(2)} hands=${p.hands.toFixed(2)} act=${p.act}/${p.shoot.toFixed(2)} aim=${p.aim.toFixed(2)} look=${p.look.toFixed(2)} | P${f3(K.P)} L${f3(K.foot[0])}y${(K.yaw[0] * DEG).toFixed(0)} R${f3(K.foot[1])}y${(K.yaw[1] * DEG).toFixed(0)} kL${f3(K.knee[0])} kR${f3(K.knee[1])} | T${f3(K.T)} heel${f3(K.heel)} wrL${f3(K.wr[0])} wrR${f3(K.wr[1])}`); if (ring[k].length > 4) ring[k].shift(); }
      sks[k].bones.forEach((b, j) => {
        const a = b.scale.x < 0.01 ? 0 : prev[k][j].angleTo(b.quaternion) * DEG; prev[k][j].copy(b.quaternion);
        // steget i förra bildrutan (st1) jämförs med stegen före (st2) och efter (a)
        const m = st1[k][j];
        if (ok1[k] && ok2[k] && !jump && i > 10 && m > 8 && m > 2.5 * Math.max(st2[k][j], a) + 3) { big++; hist[names[j]] = (hist[names[j]] || 0) + 1; if (m > worst) { worst = m; wi = { bone: names[j], step: [st2[k][j].toFixed(1), m.toFixed(1), a.toFixed(1)], ...inf1[k] }; } if (pops.length < 4000) pops.push({ bone: names[j], m: +m.toFixed(0), kind: p.goalie ? 'goalie' : p.official ? 'official' : 'skater', ...inf1[k], chg: changed(k) }); const key = k + ':' + Math.floor(i / 30); if (!seen.has(key)) { seen.add(key); if (seen.size > SKIP && dumped < NDUMP && m > Number(process.argv[6] || 0) && (!process.argv[7] || i === Number(process.argv[7]))) { dumped++; console.log(`POP ${names[j]} ${m.toFixed(0)}° (${st2[k][j].toFixed(0)},${m.toFixed(0)},${a.toFixed(0)}) ${p.role || p.official}`); console.log(ring[k].join('\n')); } } }
        st2[k][j] = m; st1[k][j] = a;
      });
      ok2[k] = ok1[k]; ok1[k] = !jump; inf1[k] = info;
      if (!p.goalie && !p.official) { if (p.speed < 0.3) p._st = { t: i, ph: p.phase, unw: 0 }; else if (p._st) { let d = p.phase - p._st.ph; if (d < -1) d += TAU * 16; p._st.unw += d; p._st.ph = p.phase; if (i - p._st.t === 48) { if (p.effort > 0.6 && p.speed > 4) starts.push(p._st.unw / Math.PI / 0.8); p._st = null; } } }
    });
  }
  out('12 pops (step >8° and >2.5x neighbours)', `${big} in ${secs}s; worst ${worst.toFixed(1)}° ${JSON.stringify(wi)}`);
  out('12 pops per bone', JSON.stringify(hist));
  const byKey = {}; for (const q of pops) { const key = `act${q.act}/${q.shoot < 0 ? '-' : 'clk'}/cele${q.cele > 0.05 ? 1 : 0}/sig${q.sig}/${q.who}`; byKey[key] = (byKey[key] || 0) + 1; }
  out('12 pops by state', JSON.stringify(byKey));
  if (process.argv[3]) for (const q of pops.slice(0, Number(process.argv[3]))) console.log(JSON.stringify(q));
  out('6 cadence first 0.8 s from rest', starts.length ? `${(starts.reduce((a, b) => a + b) / starts.length).toFixed(2)} pushes/s (n=${starts.length}, min ${Math.min(...starts).toFixed(2)}, max ${Math.max(...starts).toFixed(2)})` : 'no samples');
}
