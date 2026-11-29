// Rökprov utan webbläsare: bygg alla figurtyper, kör matchen en stund och leta efter NaN i benen.
const ROOT = decodeURIComponent(new URL('../src/', import.meta.url).pathname);
const THREE = await import('three');
const { Skater } = await import(ROOT + 'players.js');
const { Game } = await import(ROOT + 'game.js');
const game = new Game();
const sk = game.all.map(p => new Skater(p.team === 0 ? 'home' : p.team === 1 ? 'away' : 'ref', p.number, p.name, { goalie: p.goalie, hand: p.hand, noStick: !!p.official, upright: !!p.official, armband: p.official === 'ref', size: 0.97 + (p.seed % 7) / 100 }));
for (const s of sk) console.log(s.team, s.number, s.goalie ? 'G' : '', 'tris', s.triangles, 'verts', s.body.geometry.attributes.position.count);
let bad = 0, frames = 0; const t0 = Date.now();
const secs = Number(process.argv[2] || 120);
const acts = {}, sigs = {};
for (let i = 0; i < secs * 60; i++) {
  if (i === 600) game.forceGoal(0); if (i === 3000) game.forcePen = true; if (i === 5000) game.forceGoal(1);
  if (game.phase === 'goal' && game.phaseT > 8) game.startFaceoff([0, 0]);
  game.update(1 / 60); game.events.length = 0;
  game.all.forEach((p, k) => {
    p.t = i / 60; sk[k].pose(p); frames++;
    if (p.shoot >= 0) acts[p.act] = (acts[p.act] || 0) + 1; if (p.sig) sigs[p.sig] = (sigs[p.sig] || 0) + 1;
    for (const f of ['x', 'z', 'h', 'speed', 'phase', 'effort', 'roll', 'mdir', 'turn', 'accel', 'hands', 'act', 'aim', 'sig', 'sigT', 'gmove', 'reach', 'shoot']) if (!Number.isFinite(p[f])) { if (bad++ < 10) console.log('NaN field', f, p.role || p.official, i); }
    for (const b of sk[k].bones) if (!(Number.isFinite(b.position.x + b.position.y + b.position.z + b.quaternion.x + b.quaternion.y + b.quaternion.z + b.quaternion.w))) { if (bad++ < 10) console.log('NaN bone', sk[k].bones.indexOf(b), p.role || p.official, i, JSON.stringify({ sh: p.shoot, act: p.act, cele: p.cele, sit: p.sit })); break; }
  });
}
console.log('frames', frames, 'bad', bad, 'ms/pose', ((Date.now() - t0) / frames).toFixed(4), 'score', game.score, 'acts', acts, 'sigs', sigs);
