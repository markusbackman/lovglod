// Matchstatistik utan webbläsare: en timmes spel i 60 Hz, med regin efterliknad (målfas → tekning efter 8 s).
const ROOT = decodeURIComponent(new URL('../src/', import.meta.url).pathname);
const { Game } = await import(ROOT + 'game.js');
const game = new Game(Number(process.argv[3] || 2026)), n = {}, mins = Number(process.argv[2] || 60); let bad = 0, stuck = 0, still = 0, lastPx = 0, lastPz = 0, forcedOk = null;
for (let i = 0; i < mins * 3600; i++) {
  if (i === 30 * 3600 - 600) { game.forceGoal(0); forcedOk = { at: i, score: game.score[0] }; }
  if (game.phase === 'goal' && game.phaseT > 8) game.startFaceoff([0, 0]);
  game.update(1 / 60);
  for (const e of game.events) { n[e.type] = (n[e.type] || 0) + 1; if (e.type === 'whistle') n['w:' + e.reason] = (n['w:' + e.reason] || 0) + 1; if (e.type === 'shot') n['shot:' + e.outcome] = (n['shot:' + e.outcome] || 0) + 1; if (e.type === 'goal' && forcedOk && !forcedOk.done) { forcedOk.done = true; forcedOk.secs = (i - forcedOk.at) / 60; } }
  game.events.length = 0;
  const pk = game.puck; if (!Number.isFinite(pk.x + pk.z + pk.y)) bad++;
  for (const p of game.all) if (!Number.isFinite(p.x + p.z + p.h + p.speed + p.phase)) bad++;
  if (game.phase === 'play') { if (Math.hypot(pk.x - lastPx, pk.z - lastPz) < 1e-4 && !pk.owner) { still++; if (still > 600) { stuck++; still = 0; } } else still = 0; } else still = 0;
  lastPx = pk.x; lastPz = pk.z;
}
console.log(`min ${mins}: goals ${n.goal || 0} (score ${game.score}), shots ${n.shot || 0} (goal ${n['shot:goal'] || 0}, save ${n['shot:save'] || 0}, wide ${n['shot:wide'] || 0}), saves ${n.save || 0}, passes ${n.pass || 0}, steals ${n.steal || 0}, faceoffs ${n.faceoff || 0}, offside ${n['w:offside'] || 0}, icing ${n['w:icing'] || 0}, freeze ${n['w:freeze'] || 0}, penalties ${n.penalty || 0}, changes ${n.change || 0}, periodEnd ${n.periodEnd || 0}; NaN ${bad}, stuck-puck ${stuck}; forced goal ${forcedOk && forcedOk.done ? 'scored after ' + forcedOk.secs.toFixed(1) + ' s' : 'NOT scored'}`);
