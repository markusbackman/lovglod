// Reprisprov: spara fälten som show.js gör (Float32) och posera om ur dem; jämför benens matriser med liveposen.
import fs from 'node:fs';
const ROOT = decodeURIComponent(new URL('../src/', import.meta.url).pathname);
const THREE = await import('three');
const { Skater } = await import(ROOT + 'players.js');
const { Game } = await import(ROOT + 'game.js');
const src = fs.readFileSync(ROOT + 'show.js', 'utf8');
const FIELDS = eval(/const FIELDS = (\[[\s\S]*?\]);/.exec(src)[1]), NF = FIELDS.length;
const mk = p => new Skater(p.team === 0 ? 'home' : p.team === 1 ? 'away' : 'ref', p.number, p.name, { goalie: p.goalie, hand: p.hand, noStick: !!p.official, upright: !!p.official, armband: p.official === 'ref', size: 0.97 + (p.seed % 7) / 100 });
const game = new Game(), live = game.all.map(mk), rep = game.all.map(mk);
let worst = 0, wInfo = null, n = 0; const st = {};
for (let i = 0; i < 60 * 180; i++) {
  if (i === 1500) game.forceGoal(0); if (i === 5000) game.forcePen = true; if (i === 8000) game.forceGoal(1);
  if (game.phase === 'goal' && game.phaseT > 8) game.startFaceoff([0, 0]);
  game.update(1 / 60);
  for (const e of game.events) if (e.type === 'change') { const k = game.all.indexOf(e.player); live[k].setIdentity(e.player.number, e.player.name, e.player.hand); rep[k].setIdentity(e.player.number, e.player.name, e.player.hand); }
  game.events.length = 0;
  const t = i / 60;
  game.all.forEach((p, k) => {
    p.t = t; live[k].pose(p);
    const a = new Float32Array(NF); for (let f = 0; f < NF; f++) a[f] = p[FIELDS[f]];
    for (let f = 0; f < NF; f++) st[FIELDS[f]] = a[f]; st.t = t; rep[k].pose(st);
    live[k].root.updateMatrixWorld(true); rep[k].root.updateMatrixWorld(true);
    live[k].bones.forEach((b, j) => { if (b.scale.x < 0.01) return; const A = b.matrixWorld.elements, B2 = rep[k].bones[j].matrixWorld.elements; for (let e = 0; e < 16; e++) { const d = Math.abs(A[e] - B2[e]); n++; if (d > worst) { worst = d; wInfo = { frame: i, who: p.role || p.official, bone: j, el: e, h: p.h, phase: p.phase }; } } });
  });
}
console.log('fields', NF, 'compared', n, 'max |Δ| bone world matrix element', worst.toExponential(2), JSON.stringify(wInfo));
