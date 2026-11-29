// Räddningar: avstånd från pucken till närmaste lem (plock, stöt, benskydd, klubba, kropp) i den bildruta pucken stannar.
const ROOT = decodeURIComponent(new URL('../src/', import.meta.url).pathname);
const THREE = await import('three');
const { Skater } = await import(ROOT + 'players.js');
const { Game } = await import(ROOT + 'game.js');
const dt = 1 / 60, SECS = +(process.argv[2] || 1200);
const pct = (arr, q) => { const s = Float64Array.from(arr).sort(); return s[Math.min(s.length - 1, Math.floor(q * s.length))]; };
const mean = a => a.reduce((x, y) => x + y, 0) / a.length, f = (x, n = 2) => x.toFixed(n);
const stat = a => a.length ? `n=${a.length} mean ${f(mean(a))} p50 ${f(pct(a, 0.5))} p90 ${f(pct(a, 0.9))} max ${f(pct(a, 1))}` : 'none';
const game = new Game(), all = game.all;
const sks = all.map(p => new Skater(p.team === 0 ? 'home' : p.team === 1 ? 'away' : 'ref', p.number, p.name, { goalie: p.goalie, hand: p.hand, noStick: !!p.official, upright: !!p.official, armband: p.official === 'ref' }));
const V = () => new THREE.Vector3(), a = V(), b = V(), c = V(), pk = V();
const seg = (p, q0, q1) => { a.subVectors(q1, q0); const l = a.lengthSq() || 1, u = Math.min(1, Math.max(0, b.subVectors(p, q0).dot(a) / l)); return c.copy(q0).addScaledVector(a, u).distanceTo(p); };
const dist = [], limb = {}, centre = [], bfDrop = [], height = []; let fallback = 0, bf0 = [null, null], t = 0;
for (let i = 0; i < 60 * SECS; i++) {
  if (i % 3600 === 1800) game.forceGoal((i / 3600 | 0) % 2);
  if (game.phase === 'goal' && game.phaseT > 8.4) game.startFaceoff([0, 0]);
  const shot0 = game.puck.shot, x0 = game.puck.x;
  game.update(dt); t += dt;
  for (const e of game.events) if (e.type === 'save' && shot0) {
    const g = e.by, k = all.indexOf(g), sk = sks[k]; sk.pose({ ...g, t }); const K = sk.K, P = game.puck;
    // pucken där den stannade: returen har redan fått sin fart men inte flyttats; frysning flyttar in den till målvakten
    const hidden = P.hidden; pk.set(hidden ? e.px ?? P.x : P.x, P.y, hidden ? e.pz ?? P.z : P.z);
    const W = v => sk._world(V().copy(v));
    const cand = { plock: W(K.wr[g.hand > 0 ? 1 : 0]).distanceTo(pk), stot: W(K.wr[g.hand > 0 ? 0 : 1]).distanceTo(pk),
      skyddV: seg(pk, W(K.knee[0]), W(K.foot[0])), skyddH: seg(pk, W(K.knee[1]), W(K.foot[1])), klubba: seg(pk, W(K.T), sk.bladeWorld(V())), kropp: seg(pk, W(K.P), W(K.chest)) };
    let best = 'x', bd = 9; for (const n in cand) if (cand[n] < bd) { bd = cand[n]; best = n; }
    dist.push(bd); limb[best] = (limb[best] || 0) + 1; centre.push(Math.hypot(pk.x - g.x, pk.z - g.z)); height.push(pk.y);
    if (Math.abs(P.x) > 26.2 - 0.6 && Math.abs(P.x) > Math.abs(g.x) - 0.1) fallback++;
  }
  game.events.length = 0;
  all.forEach(p => { if (!p.goalie) return; const gi = p.team; if (p.butterfly > 0.02 && bf0[gi] === null) bf0[gi] = i; if (bf0[gi] !== null && bf0[gi] >= 0 && p.butterfly > 0.9) { bfDrop.push((i - bf0[gi]) / 60); bf0[gi] = -1; } if (p.butterfly < 0.02) bf0[gi] = null; });
}
console.log('saves', dist.length, ' puck–nearest limb m:', stat(dist));
console.log('share within 0.25 m:', f(dist.filter(x => x <= 0.25).length / dist.length * 100, 1), '%  within 0.35 m:', f(dist.filter(x => x <= 0.35).length / dist.length * 100, 1), '%');
console.log('nearest limb:', JSON.stringify(limb), ' puck–goalie centre m:', stat(centre), ' puck height m:', stat(height));
console.log('butterfly 0→0.9 s:', stat(bfDrop));
