// Round-2 critic: numeric measurements over a real simulated game (60 Hz), no browser.
const ROOT = decodeURIComponent(new URL('../src/', import.meta.url).pathname);
const THREE = await import('three');
const { Skater } = await import(ROOT + 'players.js');
const { B, D } = await import(ROOT + 'body.js');
const { Game } = await import(ROOT + 'game.js');
const DEG = 180 / Math.PI, TAU = Math.PI * 2, dt = 1 / 60;
const SECS = Number(process.argv[2] || 600);
const game = new Game(), all = game.all;
const sks = all.map(p => new Skater(p.team === 0 ? 'home' : p.team === 1 ? 'away' : 'ref', p.number, p.name, { goalie: p.goalie, hand: p.hand, noStick: !!p.official, upright: !!p.official, armband: p.official === 'ref' }));
const v3 = () => new THREE.Vector3(), m4 = new THREE.Matrix4();
const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
const pct = (arr, q) => { if (!arr.length) return NaN; const s = Float64Array.from(arr).sort(); return s[Math.min(s.length - 1, Math.floor(q * s.length))]; };
const mean = a => a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN;
const f = (x, n = 2) => Number.isFinite(x) ? x.toFixed(n) : 'n/a';
const stat = a => `n=${a.length} mean ${f(mean(a))} p50 ${f(pct(a, 0.5))} p95 ${f(pct(a, 0.95))} max ${f(pct(a, 1))}`;
const wp = (sk, bone, x, y, z, out) => out.set(x, y, z).applyMatrix4(m4.multiplyMatrices(sk.bones[bone].matrixWorld, sk.skeleton.boneInverses[bone]));
const kneeAng = (K, i) => { const a = v3().subVectors(K.hip[i], K.knee[i]), b = v3().subVectors(K.foot[i], K.knee[i]); return a.angleTo(b) * DEG; };
const local2world = (p, lx, lz) => [p.x + lx * Math.cos(p.h) + lz * Math.sin(p.h), p.z - lx * Math.sin(p.h) + lz * Math.cos(p.h)];

// accumulators
const slip = {}, slipAng = {};                         // by category
const leanRate = [], hRate = [], leanBig = [];
const prev = all.map(() => ({ run: [null, null], lean: null, H: null, h: null, hands: null, bf: null, ok: false, puckLocal: null, blade: null }));
const idle = { frames: 0, stiff: 0, knee: [], lean: [], byPhase: {} };
const brakeS = { partial: 0, full: 0, any: 0, hipBack: [], lean: [], knee: [], yawErr: [] };
const decel = { hipBack: [], lean: [], knee: [] };
const fo = [];
const turntable = { frames: 0, standing: 0, rate: [] };
const handsToggle = all.map(() => 0);
const bfy = { toggles: 0, frames: 0, on: 0, dropT: [], cur: null };
const gk = { hRate: [], slideNoStep: 0, frames: 0 };
const cele = { oppKnee: [], oppLean: [], oppSpeed: [], oppStiff: 0, oppFrames: 0, mateDist: [], mateOverlap: 0, mateFrames: 0 };
const close = { pairs: 0, frames: 0 };
const hop = { y: [], side: [] };
const glideFrac = { play: 0, glide: 0, stride: 0, still: 0 };
const startCad = [];
const offi = { stiff: 0, frames: 0, speed: [], back: 0, moving: 0 };
const stride = { len: [], kneeMax: [] };
const a = v3(), b = v3(), c = v3(), d = v3();
let drops = 0, goals = 0, pens = 0;

for (let i = 0; i < 60 * SECS; i++) {
  if (i % 3600 === 1800) game.forceGoal((i / 3600 | 0) % 2);
  if (i % 5400 === 4000) game.forcePen = true;
  if (game.phase === 'goal' && game.phaseT > 8.4) game.startFaceoff([0, 0]);
  const tele = all.map(p => [p.x, p.z, p.sit, p.number]);
  game.update(dt);
  for (const e of game.events) {
    if (e.type === 'drop') { drops++; const cs = game.players.filter(p => p.role === 'C' && !p.box); fo.push({ crouch: cs.map(p => p.crouch), speed: cs.map(p => p.speed), wing: game.players.filter(p => !p.goalie && p.role !== 'C' && !p.box).map(p => p.speed), phaseT: game.phaseT }); }
    if (e.type === 'goal') goals++; if (e.type === 'penalty') pens++;
  }
  game.events.length = 0;
  // pairs too close (bodies are ~0.6 m wide, sticks 1.5 m)
  if (game.phase === 'play') { close.frames++; for (let x = 0; x < all.length; x++) for (let y = x + 1; y < all.length; y++) { const p = all[x], q = all[y]; if (p.sit || q.sit) continue; if (Math.hypot(p.x - q.x, p.z - q.z) < 1.0) close.pairs++; } }
  all.forEach((p, k) => {
    p.t = i / 60; const sk = sks[k]; sk.pose(p); const K = sk.K, pr = prev[k];
    const jump = Math.hypot(p.x - tele[k][0], p.z - tele[k][1]) > 0.5 || p.sit !== tele[k][2] || p.number !== tele[k][3];
    const ok = !jump && !p.sit;
    sk.root.updateMatrixWorld(true);
    const isSk = !p.goalie && !p.official && !p.sit;
    // trunk lean / pelvis height rate
    const lean = Math.atan2(Math.hypot(K.neck.x - K.P.x, K.neck.z - K.P.z), K.neck.y - K.P.y) * DEG;
    if (ok && pr.ok && isSk && pr.lean !== null) { const r = Math.abs(lean - pr.lean) / dt; leanRate.push(r); hRate.push(Math.abs(K.P.y - pr.H) / dt); if (r > 150) leanBig.push({ i, who: p.role, r: +r.toFixed(0), lean: +lean.toFixed(0), acc: +p.accel.toFixed(1), brk: +p.brake.toFixed(2), sp: +p.speed.toFixed(1), act: p.act, cr: +p.crouch.toFixed(2), cele: +p.cele.toFixed(2) }); }
    // foot slip on ice
    for (let s = 0; s < 2; s++) {
      const bn = s ? B.footR : B.footL, sx = (s ? -1 : 1) * D.HIPX;
      wp(sk, bn, sx, 0, -0.09, a); wp(sk, bn, sx, 0, 0.19, b);
      const on = Math.max(a.y, b.y) < 0.006; c.addVectors(a, b).multiplyScalar(0.5);
      const pv = pr.run[s];
      if (ok && pr.ok && pv && on && pv.on && isSk) {
        const vx = (c.x - pv.x) / dt, vz = (c.z - pv.z) / dt, sp = Math.hypot(vx, vz), bx = b.x - a.x, bz = b.z - a.z, bl = Math.hypot(bx, bz) || 1;
        const lat = Math.abs(vx * bz - vz * bx) / bl, along = Math.abs(vx * bx + vz * bz) / bl;
        const mdA = Math.abs(p.mdir);
        const cat = p.crouch > 0.3 ? 'faceoff' : p.cele > 0.3 ? 'cele' : p.shoot >= 0 && p.act <= 2 ? 'shot' : p.brake > 0.25 ? 'brake' : (p.speed > 0.5 && mdA > 1.3 && mdA < 2.2) ? 'pivot' : mdA >= 2.2 && p.speed > 0.5 ? 'backward' : Math.abs(p.cross) > 0.3 ? 'crossover' : p.speed < 0.6 ? 'slow<0.6' : p.speed < 2 ? 'fwd 0.6-2' : p.speed < 4 ? 'fwd 2-4' : p.speed < 6 ? 'fwd 4-6' : 'fwd 6+';
        (slip[cat] ||= []).push(lat); if (sp > 0.8) (slipAng[cat] ||= []).push(Math.atan2(lat, along) * DEG);
      }
      pr.run[s] = { x: c.x, z: c.z, on };
    }
    if (isSk) {
      const kn = Math.max(kneeAng(K, 0), kneeAng(K, 1)), knMin = Math.min(kneeAng(K, 0), kneeAng(K, 1));
      // standing / slow: mannequin?
      if (p.speed < 1.0 && p.crouch < 0.2 && p.cele < 0.2 && p.shoot < 0) {
        idle.frames++; idle.knee.push(knMin); idle.lean.push(lean); const st = knMin > 160 && lean < 12; if (st) idle.stiff++;
        const ph = idle.byPhase[game.phase] ||= [0, 0]; ph[0]++; if (st) ph[1]++;
      }
      // brake weight as in players.js
      const cmd = Math.cos(p.mdir), wB0 = smooth(1.3, 2.2, Math.abs(p.mdir)), wBack = wB0 * smooth(0.5, 1.5, p.speed);
      const wStop = Math.min(1, Math.max(0, p.brake)) * smooth(1.5, 3, p.speed) * (1 - wBack) * smooth(0.3, 0.8, cmd) * (1 - Math.min(1, p.cele));
      const sp = p.speed, tx = sp > 0.3 ? p.vx / sp : Math.sin(p.h), tz = sp > 0.3 ? p.vz / sp : Math.cos(p.h);
      const [fx0, fz0] = local2world(p, K.foot[0].x, K.foot[0].z), [fx1, fz1] = local2world(p, K.foot[1].x, K.foot[1].z), [hx, hz] = local2world(p, K.P.x, K.P.z);
      const hipBack = -(((hx - (fx0 + fx1) / 2) * tx + (hz - (fz0 + fz1) / 2) * tz));       // + = hips behind feet along travel
      if (wStop > 0.1) { brakeS.any++; if (wStop > 0.85) brakeS.full++; else brakeS.partial++; brakeS.hipBack.push(hipBack); brakeS.lean.push(lean); brakeS.knee.push(knMin);
        // skate yaw relative to travel direction: a real stop has blades 70–90° across
        for (let s = 0; s < 2; s++) { const wy = p.h + K.yaw[s], e = Math.abs(Math.asin(Math.sin(wy - Math.atan2(tx, tz)))) * DEG; brakeS.yawErr.push(e); } }
      else if (p.accel < -1.5 && p.speed > 1.5 && p.effort < 0.15 && Math.abs(p.mdir) < 1) { decel.hipBack.push(hipBack); decel.lean.push(lean); decel.knee.push(knMin); }
      // turntable: body rotating in place with planted feet
      if (ok && pr.ok && pr.h !== null) { let dh = p.h - pr.h; dh = Math.atan2(Math.sin(dh), Math.cos(dh)); const r = Math.abs(dh) / dt; turntable.frames++; if (p.speed < 1.0) { turntable.rate.push(r); if (r > 1.5) turntable.standing++; } }
      if (pr.hands !== null && ok) { if ((p.hands > 0.5) !== (pr.hands > 0.5)) handsToggle[k]++; }
      if (game.phase === 'play') { glideFrac.play++; if (p.speed < 0.6) glideFrac.still++; else if (p.effort < 0.12) glideFrac.glide++; else glideFrac.stride++; }
      // stickhandling hop: blade height while dangling
      if (p.carry && p.speed < 4 && p.shoot < 0 && p.cw > 0.95) { hop.y.push(K.heel.y); }
      // celebration: opponents and mates
      if (game.phase === 'goal' && game.scorer && game.phaseT > 1.5 && game.phaseT < 8) {
        if (p.team !== game.scorer.team) { cele.oppFrames++; cele.oppKnee.push(knMin); cele.oppLean.push(lean); cele.oppSpeed.push(p.speed); if (knMin > 160 && lean < 12 && p.speed < 1) cele.oppStiff++; }
        else if (p !== game.scorer) { const dd = Math.hypot(p.x - game.scorer.x, p.z - game.scorer.z); cele.mateDist.push(dd); cele.mateFrames++; if (dd < 0.7) cele.mateOverlap++; }
      }
      // start cadence
      if (p.speed < 0.3) p._st = { t: i, unw: 0, ph: p.phase }; else if (p._st) { let dp = p.phase - p._st.ph; if (dp < -1) dp += TAU * 16; p._st.unw += dp; p._st.ph = p.phase; if (i - p._st.t === 48) { if (p.effort > 0.6 && p.speed > 2) startCad.push(p._st.unw / Math.PI / 0.8); p._st = null; } }
    }
    if (p.goalie) {
      const on = p.butterfly > 0.5; bfy.frames++; if (on) bfy.on++;
      if (pr.bf !== null && on !== pr.bf) { bfy.toggles++; }
      // drop time: 0.1 → knees on ice (knee joint y < 0.13)
      if (p.butterfly > 0.1 && !p._bd && p.butterfly < 0.5) p._bd = i; if (p._bd && Math.min(K.knee[0].y, K.knee[1].y) < 0.13) { bfy.dropT.push((i - p._bd) / 60); p._bd = -1; } if (p.butterfly < 0.05) p._bd = 0;
      pr.bf = on;
      if (ok && pr.ok && pr.h !== null) { let dh = p.h - pr.h; dh = Math.atan2(Math.sin(dh), Math.cos(dh)); gk.hRate.push(Math.abs(dh) / dt); }
      gk.frames++; if (p.speed > 0.8 && Math.abs(p.gmove) < 0.3) gk.slideNoStep++;
    }
    if (p.official) {
      offi.frames++; const knMin = Math.min(kneeAng(K, 0), kneeAng(K, 1)); if (p.speed < 1 && knMin > 160) offi.stiff++; offi.speed.push(p.speed); if (p.speed > 1) { offi.moving++; if (Math.abs(p.mdir) > 2.2) offi.back++; }
    }
    pr.lean = lean; pr.H = K.P.y; pr.h = p.h; pr.hands = p.hands; pr.ok = ok;
  });
}
const P = (n, s) => console.log(n.padEnd(40), s);
console.log(`== ${SECS}s game: ${drops} faceoffs, ${goals} goals, ${pens} penalties ==`);
console.log('-- A. lateral blade slip on the ice (m/s sideways; angle to own velocity) --');
for (const k of Object.keys(slip).sort()) P('slip ' + k, `lat m/s: ${stat(slip[k])} | angle°: ${slipAng[k] ? `p50 ${f(pct(slipAng[k], 0.5), 1)} p95 ${f(pct(slipAng[k], 0.95), 1)} max ${f(pct(slipAng[k], 1), 1)}` : 'n/a'}`);
console.log('-- B. pose pumping --');
P('trunk lean rate °/s', stat(leanRate)); P('  frames > 90°/s', `${(leanRate.filter(x => x > 90).length / leanRate.length * 100).toFixed(2)} % ; >150°/s ${leanBig.length}`);
P('pelvis height rate m/s', stat(hRate));
console.log('  examples:', leanBig.filter((_, j) => j % Math.max(1, Math.floor(leanBig.length / 8)) === 0).slice(0, 8).map(o => JSON.stringify(o)).join('\n            '));
console.log('-- C. standing / slow (<1 m/s) skaters --');
P('frames', `${idle.frames}; stiff (knee>160° & lean<12°) ${(idle.stiff / idle.frames * 100).toFixed(1)} %`); P('knee (min of both)', stat(idle.knee)); P('lean', stat(idle.lean));
for (const k of Object.keys(idle.byPhase)) P('  phase ' + k, `${idle.byPhase[k][0]} frames, stiff ${(idle.byPhase[k][1] / idle.byPhase[k][0] * 100).toFixed(1)} %`);
console.log('-- D. braking --');
P('wStop>0.1 frames', `${brakeS.any}; partial (0.1–0.85) ${(brakeS.partial / brakeS.any * 100).toFixed(1)} %, full ${(brakeS.full / brakeS.any * 100).toFixed(1)} %`);
P('hips behind feet (m)', stat(brakeS.hipBack)); P('trunk lean', stat(brakeS.lean)); P('knee', stat(brakeS.knee)); P('blade angle to travel (90=across)', stat(brakeS.yawErr));
P('coast decel: hips behind feet', stat(decel.hipBack)); P('coast decel: lean', stat(decel.lean)); P('coast decel: knee', stat(decel.knee));
console.log('-- E. faceoffs at the drop --');
P('centre crouch', stat(fo.flatMap(o => o.crouch))); P('centre speed m/s', stat(fo.flatMap(o => o.speed))); P('other skaters speed', stat(fo.flatMap(o => o.wing))); P('drop phaseT', stat(fo.map(o => o.phaseT)));
P('drops with both centres set (crouch>0.9, v<0.3)', `${fo.filter(o => o.crouch.every(x => x > 0.9) && o.speed.every(x => x < 0.3)).length} / ${fo.length}`);
console.log('-- F. turntable (heading rate while <1 m/s) --');
P('rad/s', stat(turntable.rate)); P('frames >1.5 rad/s', `${turntable.standing} (${(turntable.standing / turntable.rate.length * 100).toFixed(1)} % of slow frames)`);
console.log('-- G. misc --');
P('hands toggles per skater-minute', f(mean(handsToggle.filter((_, k) => !all[k].goalie && !all[k].official)) / (SECS / 60)));
P('play: still/glide/stride %', `${(glideFrac.still / glideFrac.play * 100).toFixed(0)} / ${(glideFrac.glide / glideFrac.play * 100).toFixed(0)} / ${(glideFrac.stride / glideFrac.play * 100).toFixed(0)}`);
P('stickhandling heel height (m)', stat(hop.y.map(x => x * 100)) + ' cm');
P('start cadence pushes/s', stat(startCad));
P('pairs < 1.0 m per play frame', f(close.pairs / close.frames));
console.log('-- H. goalie --');
P('butterfly on %', `${(bfy.on / bfy.frames * 100).toFixed(1)} ; toggles/min per goalie ${f(bfy.toggles / 2 / (SECS / 60))}`); P('drop time s', stat(bfy.dropT)); P('heading rate rad/s', stat(gk.hRate)); P('moving >0.8 m/s with |gmove|<0.3', `${(gk.slideNoStep / gk.frames * 100).toFixed(1)} %`);
console.log('-- I. goal phase --');
P('opponents: stiff standing', `${(cele.oppStiff / cele.oppFrames * 100).toFixed(1)} % of frames`); P('opp knee', stat(cele.oppKnee)); P('opp lean', stat(cele.oppLean)); P('opp speed', stat(cele.oppSpeed));
P('mates dist to scorer', stat(cele.mateDist)); P('mates < 0.7 m (bodies overlap)', `${(cele.mateOverlap / cele.mateFrames * 100).toFixed(1)} %`);
console.log('-- J. officials --');
P('stiff standing', `${(offi.stiff / offi.frames * 100).toFixed(1)} %`); P('speed', stat(offi.speed)); P('backward share of moving', `${(offi.back / offi.moving * 100).toFixed(1)} %`);
