const ROOT = decodeURIComponent(new URL('../src/', import.meta.url).pathname);
const THREE = await import('three');
const { Skater } = await import(ROOT + 'players.js');
const { Game } = await import(ROOT + 'game.js');
const { rinkSdf } = await import(ROOT + 'geo.js');
const dt = 1 / 60, SECS = 300, game = new Game(), all = game.all;
const sks = all.map(p => new Skater(p.team === 0 ? 'home' : p.team === 1 ? 'away' : 'ref', p.number, p.name, { goalie: p.goalie, hand: p.hand, noStick: !!p.official, upright: !!p.official, armband: p.official === 'ref' }));
let n = 0, out = 0, deep = 0, thru = 0, pairs = 0, bodyHit = 0; const v = new THREE.Vector3(), w = new THREE.Vector3();
for (let i = 0; i < 60 * SECS; i++) {
  if (game.phase === 'goal' && game.phaseT > 8.4) game.startFaceoff([0, 0]);
  game.update(dt); game.events.length = 0;
  const blades = [];
  all.forEach((p, k) => { p.t = i / 60; sks[k].pose(p); if (p.official || p.sit) return; const K = sks[k].K; sks[k]._world(v.copy(K.heel)); blades.push([v.x, v.y, v.z, p]); n++; const s = rinkSdf(v.x, v.z); if (s.d > 0.02) out++; if (s.d > 0.25) deep++; });
  // blade or lower shaft inside another skater's body cylinder (r = 0.22 m, below 1.2 m)
  for (const [bx, by, bz, owner] of blades) for (const q of all) { if (q === owner || q.sit) continue; pairs++; if (by < 1.2 && Math.hypot(bx - q.x, bz - q.z) < 0.22) bodyHit++; }
}
console.log(`stick heel outside the boards: ${(out / n * 100).toFixed(1)} % of skater-frames (more than 25 cm outside: ${(deep / n * 100).toFixed(1)} %)`);
console.log(`stick heel inside another figure's body (r<0.22 m): ${(bodyHit / (60 * SECS)).toFixed(2)} cases per frame on average`);
