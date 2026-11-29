const ROOT = decodeURIComponent(new URL('../src/', import.meta.url).pathname);
const { Game } = await import(ROOT + 'game.js');
const game = new Game(); let close = 0, frames = 0, shown = 0, inCrease = 0, nearSk = 0, n2 = 0;
for (let i = 0; i < 60 * 900; i++) {
  if (i % 3600 === 1800) game.forceGoal((i / 3600 | 0) % 2);
  if (game.phase === 'goal' && game.phaseT > 8.4) game.startFaceoff([0, 0]);
  game.update(1 / 60); game.events.length = 0; frames++;
  for (const o of game.officials) {
    for (const g of [game.all[0], game.all[6]]) { const d = Math.hypot(o.x - g.x, o.z - g.z); if (d < 1.0) { close++; if (shown < 6 && i % 30 === 0) { shown++; console.log(`t=${(i / 60).toFixed(1)} ${game.phase} ${o.official}${o.number} at (${o.x.toFixed(1)},${o.z.toFixed(1)}) v ${o.speed.toFixed(1)} g (${(o.gx ?? 0).toFixed(1)},${(o.gz ?? 0).toFixed(1)}) goalie (${g.x.toFixed(1)},${g.z.toFixed(1)}) d ${d.toFixed(2)} sig ${o.sig}`); } } }
    if (Math.hypot(Math.abs(o.x) - 26, o.z) < 1.9) inCrease++;
    for (const p of game.players) { if (p.sit || p.goalie) continue; n2++; if (Math.hypot(o.x - p.x, o.z - p.z) < 1.0) nearSk++; }
  }
}
console.log('official within 1.0 m of a goalie:', (close / frames / 4 * 100).toFixed(2), '% of official-frames; in crease', (inCrease / frames / 4 * 100).toFixed(2), '%; official–skater pairs <1.0 m:', (nearSk / frames).toFixed(3), 'per frame');
