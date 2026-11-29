// Armarna: hur långt över kroppens mittlinje hamnar hand och armbåge, och går överarmen in i bålen?
const ROOT = decodeURIComponent(new URL('../src/', import.meta.url).pathname);
const THREE = await import('three');
const { Skater } = await import(ROOT + 'players.js');
const Z = { x: 0, z: 0, h: 0, t: 0.3, speed: 0, phase: 0, effort: 0, roll: 0, crouch: 0, carry: 0, cw: 0, shoot: -1, cele: 0, butterfly: 0, look: 0, sit: 0, mdir: 0, turn: 0, accel: 0, brake: 0, side: 1, cross: 0, start: 0, vs: 0, rest: 0, chestTo: 0, spin: 0, hands: 1, act: 0, aim: 0, sig: 0, sigT: 0, gmove: 0, reach: 0, reachY: 0.5 };
const f = (x, n = 2) => (x >= 0 ? ' ' : '') + x.toFixed(n);
const states = { idle: {}, 'glide 4': { speed: 4, vs: 4 }, 'stride 6': { speed: 6, vs: 6, effort: 0.8 }, 'sprint 8': { speed: 8, vs: 8, effort: 1 }, 'carry 5': { speed: 5, vs: 5, effort: 0.5, carry: 1, cw: 1 }, 'one hand 7': { speed: 7, vs: 7, effort: 1, hands: 0 }, 'rest': { rest: 1 }, 'faceoff': { crouch: 1 }, 'back 3': { speed: 3, vs: 3, effort: 0.5, mdir: Math.PI } };
const rows = [];
const run = (label, sk, st, worst) => {
  for (const ph of [0, 0.8, 1.6, 2.4, 3.2, 4.0, 4.8, 5.6]) {
    sk.pose({ ...Z, ...st, phase: ph, t: 0.3 + ph }); const K = sk.K, cx = K.chest.x, hx = K.P.x;
    for (let i = 0; i < 2; i++) {
      const s = i ? -1 : 1, wr = K.wr[i], el = K.el[i], sh = K.sh[i];
      // över mittlinjen: positivt = handen/armbågen ligger på fel sida om bröstets mitt
      const wCross = -s * (wr.x - cx), eCross = -s * (el.x - cx);
      // armbågens avstånd från bålens mittaxel (bäcken→bröst) i sidled/djupled, på armbågens höjd
      const ty = Math.min(1, Math.max(0, (el.y - K.P.y) / Math.max(K.chest.y - K.P.y, 0.01))), ax = hx + (cx - hx) * ty, az = K.P.z + (K.chest.z - K.P.z) * ty;
      const eDist = Math.hypot(el.x - ax, (el.z - az) * 1.5);       // bålen är ungefär 1,5 gånger bredare än djup
      const w = worst[i]; if (wCross > w.wCross) w.wCross = wCross; if (eCross > w.eCross) w.eCross = eCross; if (eDist < w.eDist) w.eDist = eDist;
      const front = wr.z - az; if (front < w.front) w.front = front;
    }
  }
};
for (const [kind, opt] of [['skater L-shot (hand +1)', { hand: 1 }], ['skater R-shot (hand -1)', { hand: -1 }], ['official', { noStick: true, upright: true, team: 'ref' }]]) {
  for (const num of kind === 'official' ? [12] : [10, 11, 12]) {       // tre vilotyper
    const sk = new Skater(opt.team || 'home', num, 'N', opt);
    for (const [name, st] of Object.entries(states)) {
      if (kind === 'official' && /carry|faceoff|one hand/.test(name)) continue; if (num !== 10 && name !== 'rest') continue;
      const worst = [0, 1].map(() => ({ wCross: -9, eCross: -9, eDist: 9, front: 9 })); run(name, sk, st, worst);
      console.log(`${kind.padEnd(24)} ${(name + (name === 'rest' ? ' k' + num % 3 : '')).padEnd(11)} LEFT hand over midline ${f(worst[0].wCross)} m, elbow ${f(worst[0].eCross)}, elbow–trunk axis ${f(worst[0].eDist)}, hand in front ${f(worst[0].front)} | RIGHT hand ${f(worst[1].wCross)}, elbow ${f(worst[1].eCross)}, axis ${f(worst[1].eDist)}, front ${f(worst[1].front)}`);
    }
  }
}
