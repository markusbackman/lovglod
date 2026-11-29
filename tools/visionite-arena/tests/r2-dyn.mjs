const ROOT = decodeURIComponent(new URL('../src/', import.meta.url).pathname);
const THREE = await import('three');
const { Skater } = await import(ROOT + 'players.js');
const { B, D } = await import(ROOT + 'body.js');
const { Game } = await import(ROOT + 'game.js');
const DEG = 180 / Math.PI, dt = 1 / 60, SECS = 600;
const game = new Game(), all = game.all;
const sks = all.map(p => new Skater(p.team === 0 ? 'home' : p.team === 1 ? 'away' : 'ref', p.number, p.name, { goalie: p.goalie, hand: p.hand, noStick: !!p.official, upright: !!p.official, armband: p.official === 'ref' }));
const pct = (arr, q) => { const s = Float64Array.from(arr).sort(); return s[Math.min(s.length - 1, Math.floor(q * s.length))]; };
const mean = a => a.reduce((x, y) => x + y, 0) / a.length, f = (x, n = 2) => x.toFixed(n);
const stat = a => `n=${a.length} mean ${f(mean(a))} p50 ${f(pct(a, 0.5))} p90 ${f(pct(a, 0.9))} p99 ${f(pct(a, 0.99))} max ${f(pct(a, 1))}`;
const m4 = new THREE.Matrix4(), a = new THREE.Vector3(), b = new THREE.Vector3();
const wp = (sk, bone, x, y, z, out) => out.set(x, y, z).applyMatrix4(m4.multiplyMatrices(sk.bones[bone].matrixWorld, sk.skeleton.boneInverses[bone]));
const acc = [], lat = [], spd = [], rollErr = [], effs = [], revT = [];
const prev = all.map(p => ({ vx: 0, vz: 0, run: [null, null], yaw: [null, null] }));
const slipBy = {}, yawRate = [], yawRateOn = [];
let stopEv = 0, stopFrames = 0, inStop = all.map(() => 0), stopDur = [];
let pivFrames = 0, backFrames = 0, skFrames = 0, one = 0;
const leanBy = {};
for (let i = 0; i < 60 * SECS; i++) {
  if (i % 3600 === 1800) game.forceGoal((i / 3600 | 0) % 2);
  if (game.phase === 'goal' && game.phaseT > 8.4) game.startFaceoff([0, 0]);
  const tele = all.map(p => [p.x, p.z, p.sit, p.number]);
  game.update(dt); game.events.length = 0;
  all.forEach((p, k) => {
    p.t = i / 60; const sk = sks[k]; sk.pose(p); const K = sk.K, pr = prev[k];
    const jump = Math.hypot(p.x - tele[k][0], p.z - tele[k][1]) > 0.5 || p.sit !== tele[k][2] || p.number !== tele[k][3];
    if (p.goalie || p.official || p.sit || jump) { pr.vx = p.vx; pr.vz = p.vz; pr.run = [null, null]; pr.yaw = [null, null]; return; }
    sk.root.updateMatrixWorld(true);
    if (game.phase === 'play') {
      skFrames++;
      const ax = (p.vx - pr.vx) / dt, az = (p.vz - pr.vz) / dt; acc.push(Math.hypot(ax, az)); spd.push(p.speed); lat.push(p.speed * Math.abs(p.turn)); effs.push(p.effort);
      rollErr.push((Math.atan(p.speed * Math.abs(p.turn) / 9.81) - Math.abs(p.roll)) * DEG);
      const md = Math.abs(p.mdir); if (p.speed > 0.5 && md > 1.3 && md < 2.2) pivFrames++; if (p.speed > 0.5 && md >= 2.2) backFrames++;
      if (p.hands < 0.5) one++;
      const wst = p.brake > 0.5 && p.speed > 2.2;
      if (wst) { stopFrames++; if (!inStop[k]) { stopEv++; inStop[k] = i; } } else if (inStop[k] && p.brake < 0.2) { stopDur.push((i - inStop[k]) / 60); inStop[k] = 0; }
    }
    for (let s = 0; s < 2; s++) {
      const bn = s ? B.footR : B.footL, sx = (s ? -1 : 1) * D.HIPX;
      wp(sk, bn, sx, 0, -0.09, a); wp(sk, bn, sx, 0, 0.19, b);
      const on = Math.max(a.y, b.y) < 0.006, cx = (a.x + b.x) / 2, cz = (a.z + b.z) / 2, wy = Math.atan2(b.x - a.x, b.z - a.z);
      const pv = pr.run[s];
      if (pv) { let dy = wy - pv.wy; dy = Math.atan2(Math.sin(dy), Math.cos(dy)); const r = Math.abs(dy) / dt * DEG; yawRate.push(r); if (on && pv.on) yawRateOn.push(r); }
      if (pv && on && pv.on && p.speed >= 4 && p.brake < 0.25 && Math.abs(p.mdir) < 1.3) {
        const vx = (cx - pv.x) / dt, vz = (cz - pv.z) / dt, bx = b.x - a.x, bz = b.z - a.z, bl = Math.hypot(bx, bz);
        const ang = Math.atan2(Math.abs(vx * bz - vz * bx) / bl, Math.abs(vx * bx + vz * bz) / bl) * DEG;
        const key = (Math.abs(p.turn) > 1 ? 'turn>1 ' : Math.abs(p.turn) > 0.4 ? 'turn.4-1 ' : 'straight ') + (Math.abs(p.mdir) > 0.3 ? 'md>.3 ' : '') + (p.accel > 3 ? 'accel ' : p.accel < -3 ? 'decel ' : '') + (p.shoot >= 0 ? 'action' : '');
        (slipBy[key] ||= []).push(ang);
      }
      pr.run[s] = { x: cx, z: cz, on, wy };
    }
    pr.vx = p.vx; pr.vz = p.vz;
  });
}
const P = (n, s) => console.log(n.padEnd(36), s);
P('accel |a| m/s² (play)', stat(acc)); P('  share >5 / >8 m/s²', `${f(acc.filter(x => x > 5).length / acc.length * 100, 1)} % / ${f(acc.filter(x => x > 8).length / acc.length * 100, 1)} %`);
P('speed m/s', stat(spd)); P('lateral accel v·ω m/s²', stat(lat)); P('  share >7 m/s²', `${f(lat.filter(x => x > 7).length / lat.length * 100, 1)} %`);
P('lean deficit atan(vω/g) − roll (°)', stat(rollErr));
P('effort', stat(effs)); P('  share effort<0.12 / >0.6', `${f(effs.filter(x => x < 0.12).length / effs.length * 100, 1)} % / ${f(effs.filter(x => x > 0.6).length / effs.length * 100, 1)} %`);
P('pivot / backward share of play', `${f(pivFrames / skFrames * 100, 1)} % / ${f(backFrames / skFrames * 100, 1)} %`);
P('one-hand share', `${f(one / skFrames * 100, 1)} %`);
P('hard stops (brake>0.5 & v>2.2)', `${stopEv} events = ${f(stopEv / (10 * SECS / 60), 1)} per skater-minute; ${f(stopFrames / skFrames * 100, 1)} % of play frames; duration ${stat(stopDur)}`);
P('skate yaw rate °/s (all)', stat(yawRate)); P('skate yaw rate °/s (on ice)', stat(yawRateOn)); P('  on-ice frames >300°/s', `${f(yawRateOn.filter(x => x > 300).length / yawRateOn.length * 100, 2)} %`);
console.log('-- slip angle (°) at ≥4 m/s forward, by condition --');
for (const k of Object.keys(slipBy).sort((x, y) => slipBy[y].length - slipBy[x].length)) P('  ' + (k || 'straight'), `n=${slipBy[k].length} p50 ${f(pct(slipBy[k], 0.5), 1)} p90 ${f(pct(slipBy[k], 0.9), 1)} p99 ${f(pct(slipBy[k], 0.99), 1)}`);
