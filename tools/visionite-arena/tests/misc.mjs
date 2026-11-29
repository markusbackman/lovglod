const ROOT = decodeURIComponent(new URL('../src/', import.meta.url).pathname);
const { Game } = await import(ROOT + 'game.js');
const game = new Game(), dt = 1 / 60; let goalFr = 0, maxStill = 0, still = new Map(), flyT = [], pairs07 = 0, playFr = 0, min = 9, pairFr = 0, t5 = [], goals = 0, flyStart = null;
for (let i = 0; i < 60 * 900; i++) {
  if (i % 3600 === 1800) game.forceGoal((i / 3600 | 0) % 2);
  if (game.phase === 'goal' && game.phaseT > 8.4) game.startFaceoff([0, 0]);
  const ph0 = game.phase; game.update(dt); game.events.length = 0;
  if (game.phase === 'goal') {
    if (ph0 !== 'goal') { goals++; flyStart = null; still.clear(); }
    goalFr++;
    for (const p of game.players) { if (p.goalie || p.sit) continue; const s = p.speed < 0.15 ? (still.get(p) || 0) + dt : 0; still.set(p, s); if (s > maxStill) maxStill = s; }
    if (flyStart === null && game.players.some(p => p.act === 10)) { flyStart = game.phaseT; flyT.push(flyStart); }
  } else if (game.phase === 'play') {
    playFr++; const a = game.all.filter(p => !p.sit); let any = false;
    for (let x = 0; x < a.length; x++) for (let y = x + 1; y < a.length; y++) { const d = Math.hypot(a[x].x - a[y].x, a[x].z - a[y].z); if (d < 0.7) { pairs07++; any = true; } if (d < min) min = d; }
    if (any) pairFr++;
  }
}
// 0→5 m/s
for (const maxV of [7.6, 8.0, 8.5]) { let v = 0, t = 0; while (v < 5 && t < 5) { v += (Math.min(6.5, (1.12 * maxV - v) / 1.2) - (0.25 + 0.012 * v * v)) * dt; t += dt; } t5.push(maxV + ': ' + t.toFixed(2) + ' s'); }
console.log('goals', goals, '| longest stationary (<0.15 m/s) skater in goal phase:', maxStill.toFixed(2), 's | fly-by (act 10) first seen at phaseT:', flyT.map(x => x.toFixed(2)).join(' '));
console.log('play: pairs closer than 0.7 m:', (pairs07 / playFr).toFixed(4), 'per frame;', (pairFr / playFr * 100).toFixed(2), '% of frames; min distance', min.toFixed(2));
console.log('0→5 m/s by the thrust law (maxV: time):', t5.join(', '), '| maxV of skaters:', [...new Set(game.players.filter(p => !p.goalie).map(p => p.maxV.toFixed(1)))].join(' '));
