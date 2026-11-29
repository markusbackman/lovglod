const ROOT = decodeURIComponent(new URL('../src/', import.meta.url).pathname);
const THREE = await import('three');
const { Skater } = await import(ROOT + 'players.js');
const { B, D } = await import(ROOT + 'body.js');
const { Game } = await import(ROOT + 'game.js');
const DEG = 180 / Math.PI, dt = 1 / 60, SECS = 600, TAU = Math.PI * 2;
const pct = (arr, q) => { const s = Float64Array.from(arr).sort(); return s[Math.min(s.length - 1, Math.floor(q * s.length))]; };
const mean = a => a.reduce((x, y) => x + y, 0) / a.length, f = (x, n = 2) => x.toFixed(n);
const stat = a => a.length ? `n=${a.length} mean ${f(mean(a))} p50 ${f(pct(a, 0.5))} p90 ${f(pct(a, 0.9))} p99 ${f(pct(a, 0.99))} max ${f(pct(a, 1))}` : 'none';
const sat = v => v < 0 ? 0 : v > 1 ? 1 : v, smooth = (a, b, x) => { const t = sat((x - a) / (b - a)); return t * t * (3 - 2 * t); };
const Z = { x: 0, z: 0, h: 0, t: 0, speed: 0, phase: 0, effort: 0, roll: 0, crouch: 0, carry: 0, cw: 0, shoot: -1, cele: 0, butterfly: 0, look: 0, sit: 0, mdir: 0, turn: 0, accel: 0, brake: 0, cross: 0, hands: 1, act: 0, aim: 0, sig: 0, sigT: 0, gmove: 0, reach: 0 };
const P = (n, s) => console.log(n.padEnd(40), s);
const knee = (K, i) => { const a = new THREE.Vector3().subVectors(K.hip[i], K.knee[i]), b = new THREE.Vector3().subVectors(K.foot[i], K.knee[i]); return a.angleTo(b) * DEG; };
const lean = K => Math.atan2(K.neck.z - K.P.z, K.neck.y - K.P.y) * DEG;
// ── static poses ──
{ const sk = new Skater('home', 10, 'N', { hand: 1 });
  const show = (name, st) => { sk.pose({ ...Z, ...st }); const K = sk.K; P(name, `knees ${f(knee(K, 0), 0)}°/${f(knee(K, 1), 0)}°, trunk ${f(lean(K), 0)}°, hip height ${f(K.P.y)} m, stance (ankle–ankle) ${f(Math.hypot(K.foot[0].x - K.foot[1].x, K.foot[0].z - K.foot[1].z))} m, hips behind feet ${f((K.foot[0].z + K.foot[1].z) / 2 - K.P.z)} m, skate yaw ${f(K.yaw[0] * DEG, 0)}°/${f(K.yaw[1] * DEG, 0)}°, pelvis yaw ${f(new THREE.Euler().setFromQuaternion(K.qP, 'YXZ').y * DEG, 0)}°, chest yaw ${f(new THREE.Euler().setFromQuaternion(K.qC, 'YXZ').y * DEG, 0)}°, top hand y ${f(K.T.y)}`); };
  show('idle', {}); show('glide 3 m/s eff 0', { speed: 3 }); show('glide 7 m/s eff 0', { speed: 7 }); show('cruise 7 m/s eff .3', { speed: 7, effort: 0.3, phase: 0.6 }); show('sprint 8.5 eff 1', { speed: 8.5, effort: 1, phase: 0.6 });
  show('stop full (brake 1, 6 m/s)', { speed: 6, brake: 1, accel: -8 }); show('stop half (brake .5, 4 m/s)', { speed: 4, brake: 0.5, accel: -8 }); show('stop tail (brake .8, 2 m/s)', { speed: 2, brake: 0.8, accel: -8 });
  show('backward 4 m/s eff .6', { speed: 4, effort: 0.6, mdir: Math.PI, phase: 1 }); show('sideways 3 m/s (mdir 1.57)', { speed: 3, effort: 0.6, mdir: 1.57, phase: 1 });
  show('slap u=.37', { speed: 4, effort: 0.2, shoot: 0.37, act: 2, carry: 1, cw: 1 }); show('slap u=.58', { speed: 4, effort: 0.2, shoot: 0.58, act: 2, carry: 1, cw: 1 }); show('wrist u=.4', { speed: 4, effort: 0.2, shoot: 0.4, act: 1, carry: 1, cw: 1 });
  show('pass u=.4', { speed: 6, effort: 0.2, shoot: 0.4, act: 3, carry: 1, cw: 1, aim: 0.8 });
  const gk = new Skater('home', 30, 'G', { goalie: true, hand: 1 }); gk.pose({ ...Z }); const G = gk.K; P('goalie stance', `knees ${f(knee(G, 0), 0)}°, trunk ${f(lean(G), 0)}°, hip height ${f(G.P.y)}, stance ${f(G.foot[0].x - G.foot[1].x)}`);
}
// ── game statistics ──
const game = new Game(), all = game.all;
const sks = all.map(p => new Skater(p.team === 0 ? 'home' : p.team === 1 ? 'away' : 'ref', p.number, p.name, { goalie: p.goalie, hand: p.hand, noStick: !!p.official, upright: !!p.official, armband: p.official === 'ref' }));
let play = 0, startHi = 0, startEp = 0; const wasStart = all.map(() => false), backSp = [], sideSp = [], effAt = { lo: [], hi: [] }, hRate = [], bfDrop = [], saveDist = [], glideTime = [], ownT = [];
const leanSeries = all.map(() => []);
let bf0 = [null, null];
for (let i = 0; i < 60 * SECS; i++) {
  if (i % 3600 === 1800) game.forceGoal((i / 3600 | 0) % 2);
  if (game.phase === 'goal' && game.phaseT > 8.4) game.startFaceoff([0, 0]);
  const hh = all.map(p => p.h);
  const pk0 = { x: game.puck.x, z: game.puck.z, shot: game.puck.shot };
  game.update(dt);
  for (const e of game.events) if (e.type === 'save' && pk0.shot) saveDist.push(Math.hypot(pk0.x - e.by.x, pk0.z - e.by.z));
  game.events.length = 0;
  all.forEach((p, k) => {
    if (p.goalie) { const gi = p.team; if (p.butterfly > 0.02 && bf0[gi] === null) bf0[gi] = i; if (bf0[gi] !== null && p.butterfly > 0.9) { bfDrop.push((i - bf0[gi]) / 60); bf0[gi] = -1; } if (p.butterfly < 0.02) bf0[gi] = null; return; }
    if (p.official || p.sit) return;
    if (game.phase !== 'play') return;
    play++;
    const startK = sat(p.accel / 6) * (1 - smooth(5, 9, p.speed)), start = startK * sat(p.effort) * (1 - smooth(1.3, 2.2, Math.abs(p.mdir)) * smooth(0.5, 1.5, p.speed));
    const on = start > 0.5; if (on) startHi++; if (on && !wasStart[k]) startEp++; wasStart[k] = on;
    const md = Math.abs(p.mdir); if (p.speed > 0.5 && md >= 2.2) backSp.push(p.speed); if (p.speed > 0.5 && md > 1.3 && md < 2.2) sideSp.push(p.speed);
    if (p.speed > 6.5 && Math.abs(p.accel) < 1) effAt.hi.push(p.effort);
    let dh = p.h - hh[k]; dh = Math.atan2(Math.sin(dh), Math.cos(dh)); hRate.push(Math.abs(dh) / dt);
  });
}
console.log('-- game --');
P('start pose (lean→55°) active', `${f(startHi / play * 100, 1)} % of play frames, ${f(startEp / (10 * SECS / 60), 1)} episodes per skater-minute`);
P('backward speed m/s', stat(backSp)); P('sideways (pivot zone) speed m/s', stat(sideSp));
P('effort while holding >6.5 m/s', stat(effAt.hi));
P('heading rate rad/s (play)', stat(hRate)); P('  share > 4 rad/s', `${f(hRate.filter(x => x > 4).length / hRate.length * 100, 1)} %`);
P('butterfly 0→0.9 time s', stat(bfDrop));
P('puck–goalie distance when "saved" m', stat(saveDist));
