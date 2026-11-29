// Hjälpfunktioner för skärmbilder och mätningar i webbläsaren. Laddas från konsolen med
//   await import('/tests/helpers.js')
// och lägger funktionerna på window. Bilderna sparas i shots/ via utvecklingsserverns /shot.
const W = window, world = W.world;

// en bild i given storlek utan att spara den
W.__grab = async (w, h) => {
  const f = W.fetch; let data;
  W.fetch = async (u, o) => { data = o.body; return { text: async () => 'ok' }; };
  try { await W.__shot('x', w, h); } finally { W.fetch = f; }
  const im = new Image(); im.src = data; await im.decode(); return im;
};
const post = async (name, cv) => (await fetch('/shot?name=' + name, { method: 'POST', body: cv.toDataURL('image/jpeg', 0.9) })).text();
// kontaktkarta: flera kameror (eller funktioner som ställer in scenen) i ett rutnät
W.__sheet = async (name, views, cols = 3, w = 640, h = 360) => {
  const rows = Math.ceil(views.length / cols), cv = document.createElement('canvas'); cv.width = cols * w; cv.height = rows * h; const g = cv.getContext('2d');
  for (let k = 0; k < views.length; k++) { const v = views[k]; if (typeof v === 'function') await v(); else W.__cam(...v); g.drawImage(await W.__grab(w, h), (k % cols) * w, Math.floor(k / cols) * h); }
  return post(name, cv);
};
// frys spelet (posen ritas fortfarande), stega det själv, spola fram till ett villkor
W.__freeze = on => {
  if (on && !W.__upd) { W.__upd = world.show.update; W.__T = null; world.show.update = (t, dt) => { if (W.__T === null) W.__T = t; return W.__upd(W.__T, 0); }; }
  else if (!on && W.__upd) { world.show.update = W.__upd; W.__upd = null; }
};
W.__step = (n = 1) => { for (let i = 0; i < n; i++) { W.__T += 1 / 60; W.__upd(W.__T, 1 / 60); } };
W.__ff = (cond, max = 36000) => { let i = 0; while (i < max && !cond()) { W.__step(1); i++; } return i < max ? i : -1; };
// bildserie: n rutor med stepN simuleringssteg emellan, kameran ges av camFn(k)
W.__burst = async (name, camFn, n, stepN, cols = 4, w = 480, h = 360) => {
  const rows = Math.ceil(n / cols), cv = document.createElement('canvas'); cv.width = cols * w; cv.height = rows * h; const g = cv.getContext('2d');
  for (let k = 0; k < n; k++) { W.__cam(...camFn(k)); g.drawImage(await W.__grab(w, h), (k % cols) * w, Math.floor(k / cols) * h); if (k < n - 1) W.__step(stepN); }
  return post(name, cv);
};
// kamera runt figur i: az = vinkel från figurens framåtriktning
W.__at = (i, az, dist, h, fov = 30, ty = 1.0) => { const s = world.show.skaters[i].root, a = s.rotation.y + az; return [s.position.x + Math.sin(a) * dist, h, s.position.z + Math.cos(a) * dist, s.position.x, ty, s.position.z, fov]; };
W.__until = (fn, timeout = 60000) => new Promise(res => { const t0 = performance.now(); const id = setInterval(() => { let ok = false; try { ok = fn(); } catch (e) {} if (ok || performance.now() - t0 > timeout) { clearInterval(id); res(!!ok); } }, 8); });
W.__auto = () => { world.manualCam = false; };

// ateljé: ställ upp figurer med givna tillstånd (spelet fryses). list = [{ i, x, z, h, ...fält }]
const NEUTRAL = { speed: 0, vs: 0, phase: 0, effort: 0, roll: 0, crouch: 0, carry: 0, cw: 0, shoot: -1, cele: 0, look: 0, sit: 0, mdir: 0, turn: 0, accel: 0, brake: 0, side: 1, cross: 0, start: 0, rest: 0, chestTo: 0, spin: 0, hands: 1, act: 0, aim: 0, sig: 0, sigT: 0, vx: 0, vz: 0, fol: -1, folA: 0 };
W.__studio = list => {
  W.__freeze(true); const g = world.show.game;
  for (const o of list) { const p = g.all[o.i]; Object.assign(p, NEUTRAL, o); delete p.i; delete p.pflex; delete p.plean; }
  g.puck.owner = null; g.puck.x = 0; g.puck.z = -12; g.puck.vx = g.puck.vz = 0;
};

// tröjfärg (medel över tröjans bildpunkter) och hur mycket mörkare isen är under skridskorna, i den kamera som gäller
W.__measure = async (Wd = 1600, H = 900) => {
  const im = await W.__grab(Wd, H), cv = document.createElement('canvas'); cv.width = Wd; cv.height = H; const g = cv.getContext('2d', { willReadFrequently: true }); g.drawImage(im, 0, 0);
  const cam = world.camera, V3 = cam.position.constructor, v = new V3();
  cam.aspect = Wd / H; cam.updateProjectionMatrix(); cam.updateMatrixWorld();          // samma bildformat som bilden togs i (rutan kan vara dold)
  const scr = (x, y, z) => { v.set(x, y, z).project(cam); if (!(Math.abs(v.x) <= 0.97) || !(Math.abs(v.y) <= 0.97) || !(v.z <= 1)) return null; return [Math.round((v.x * 0.5 + 0.5) * Wd), Math.round((0.5 - v.y * 0.5) * H)]; };
  const ice = (x, z) => { const s = scr(x, 0, z); if (!s) return null; const d = g.getImageData(s[0], s[1], 1, 1).data, mx = Math.max(d[0], d[1], d[2]), mn = Math.min(d[0], d[1], d[2]); return mx - mn < 28 && mx > 50 ? (d[0] + d[1] + d[2]) / 3 : null; };
  const acc = { 0: [0, 0, 0, 0], 1: [0, 0, 0, 0] }, under = [], beside = [], game = world.show.game;
  game.all.forEach((p, i) => {
    if (p.official || p.sit) return; const s = world.show.skaters[i], r = s.root.position, K = s.K;
    const c = s._world(new V3().copy(K.chest)), top = scr(c.x, c.y + 0.15, c.z), bot = scr(c.x, c.y - 0.35, c.z); if (!top || !bot) return;
    const hh = Math.max(4, bot[1] - top[1]), ww = Math.max(3, Math.round(hh * 0.45)), d = g.getImageData(top[0] - ww, top[1], 2 * ww + 1, hh).data, a = acc[p.team];
    for (let k = 0; k < d.length; k += 4) { const R = d[k], G = d[k + 1], B = d[k + 2]; if (p.team === 0 ? (G > R * 1.25 && G > B * 1.25 && G < 200) : (R > G && G > B * 1.8 && R > 90)) { a[0] += R; a[1] += G; a[2] += B; a[3]++; } }
    let lo = 1e9; for (let f = 0; f < 2; f++) { const F = s._world(new V3().copy(K.foot[f])); for (let q = 0; q < 8; q++) { const u = ice(F.x + Math.cos(q * 0.785) * 0.15, F.z + Math.sin(q * 0.785) * 0.15); if (u !== null) lo = Math.min(lo, u); } }
    let hi = 0; for (let q = 0; q < 6; q++) { const u = ice(r.x + Math.cos(q * 1.047) * 1.5, r.z + Math.sin(q * 1.047) * 1.5); if (u !== null) hi = Math.max(hi, u); }
    if (lo < 1e9 && hi > 0) { under.push(lo); beside.push(hi); }
  });
  const m = a => a.reduce((s, x) => s + x, 0) / (a.length || 1), col = a => a[3] ? [Math.round(a[0] / a[3]), Math.round(a[1] / a[3]), Math.round(a[2] / a[3]), a[3]] : null;
  return { home: col(acc[0]), away: col(acc[1]), under: Math.round(m(under)), beside: Math.round(m(beside)), n: under.length, darker: +(1 - m(under) / m(beside)).toFixed(3) };
};

// anrop och trianglar per pass (isens spegling, huvudbilden med skuggkarta); sändningsbilden till kuben ritas var tredje bildruta
W.__passes = () => {
  const I = world.renderer.info, r = {}; I.reset(); world.refl.render(); r.refl = [I.render.calls, I.render.triangles];
  world.composer.render(); r.main = [I.render.calls - r.refl[0], I.render.triangles - r.refl[1]]; r.total = [I.render.calls, I.render.triangles]; return r;
};

// armarna: en vänster- och en högerskytt per lag i fyra lägen (stilla, glid, skär, puckföring), framifrån och ur huvudkamerans vinkel
W.__armShots = async tag => {
  const g = world.show.game, L = 1, R = 2, L2 = 7, R2 = 8; W.__freeze(true);
  const fix = (i, hand) => { const s = world.show.skaters[i]; if (s.hand !== hand) s.setIdentity(s.number, s.name, hand); g.all[i].hand = hand; };
  fix(L, 1); fix(R, -1); fix(L2, 1); fix(R2, -1);
  const park = g.all.map((p, i) => i).filter(i => ![L, R, L2, R2].includes(i)).map((i, k) => ({ i, x: -24 + k * 1.5, z: -13.2, h: 0 }));
  const st = { idle: {}, glide: { speed: 4, vs: 4 }, stride: { speed: 6, vs: 6, effort: 0.8, phase: 1.0 }, carry: { speed: 5, vs: 5, effort: 0.5, carry: 1, cw: 1, phase: 1.0 } };
  const set = (s, h1, h2) => W.__studio([...park, { i: L, x: -0.8, z: 0, h: h1, ...s }, { i: R, x: 0.8, z: 0, h: h1, ...s }, { i: L2, x: -2.4, z: 0, h: h2, ...s }, { i: R2, x: 2.4, z: 0, h: h2, ...s }]);
  const a = await W.__sheet('r4-arm-' + tag + '-front', Object.values(st).map(s => async () => { set(s, 0, 0); W.__cam(0, 1.2, 6.2, 0, 0.92, 0, 26); }), 2, 960, 420);
  const b = await W.__sheet('r4-arm-' + tag + '-main', Object.values(st).map(s => async () => { set(s, 0.5, -2.2); W.__cam(-3, 12, 29, 0, 0.9, 0, 7); }), 2, 960, 420);
  return [a, b];
};
export {};
