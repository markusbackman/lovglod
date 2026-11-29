// Bildark över armar, händer och klubba (shots/arm2-*.jpg). I webbläsarens konsol:
//   await import('/tests/armsheets.js'); window.__seq = __arm.all('arm2-')
// Arken: galleriet (31 poser × 5 vinklar, en vänster- och en högerskytt), närbilder, huvudkameran,
// bildserier (skärcykel, handledsskott, slagskott) och rutor ur levande spel.
import { POSES, REST_NUM } from './gallery.js';
await import('/tests/helpers.js');
const W = window, world = W.world, g = world.show.game, L = 1, R = 2, TAU = Math.PI * 2;
const ident = {};
const fix = (i, h, num) => { const s = world.show.skaters[i], p = g.all[i]; if (!ident[i]) ident[i] = [p.number, p.name, p.hand]; num = num ?? ident[i][0]; if (s.hand !== h || s.number !== num) s.setIdentity(num, s.name, h); p.hand = h; p.number = num; };
const park = () => g.all.map((p, i) => i).filter(i => ![L, R].includes(i)).map((i, k) => ({ i, x: -24 + k * 1.5, z: -13.2, h: 0 }));
// ställ upp vänsterskytten (till vänster i bild framifrån) och högerskytten med samma tillstånd
const set = (s, nm, o = {}) => { fix(L, 1, REST_NUM[nm]); fix(R, -1, REST_NUM[nm]); W.__studio([...park(), { i: L, x: -(o.dx ?? 0.8), z: 0, h: o.h ?? 0, ...s }, { i: R, x: o.dx ?? 0.8, z: 0, h: o.h ?? 0, ...s }]); };
const ANG = [0, 0.8, 1.57, 3.14, -1.57];
const A = W.__arm = {
  set,
  // galleriet: per ark n poser (rader) × 5 vinklar (framifrån, snett framifrån, höger sida, bakifrån, vänster sida)
  async gallery(prefix = 'arm2-', per = 4, w = 420, h = 400) {
    const names = Object.keys(POSES), out = [];
    for (let n = 0; n < names.length; n += per) {
      const grp = names.slice(n, n + per), vs = [];
      for (const nm of grp) for (const a of ANG) vs.push(async () => { set(POSES[nm], nm); W.__cam(Math.sin(a) * 6, 1.5, Math.cos(a) * 6, 0, 0.95, 0, 24); });
      out.push(await W.__sheet(prefix + String(n / per + 1).padStart(2, '0') + '-' + grp.join('_'), vs, 5, w, h));
    }
    return out;
  },
  // närbilder: en figur i taget (vänsterskytten överst, högerskytten under), fyra vinklar, stora rutor
  async zoom(name, poses, o = {}) {
    const vs = [], ang = o.ang || [0, 0.8, -0.8, 3.14], dist = o.dist || 3.6, fov = o.fov || 26;
    for (const nm of poses) for (const who of [L, R]) for (const a of ang) vs.push(async () => {
      set(typeof nm === 'string' ? POSES[nm] : nm, typeof nm === 'string' ? nm : '', { dx: 3 });
      const x = who === L ? -3 : 3; W.__cam(x + Math.sin(a) * dist, o.cy ?? 1.35, Math.cos(a) * dist, x, o.ty ?? 0.9, 0, fov);
    });
    return W.__sheet(name, vs, ang.length, o.w || 520, o.h || 520);
  },
  // huvudkameran (0, 12, 29): åtta lägen, figurerna vända åt fyra håll
  async main(name = 'arm2-main') {
    const sts = ['idle', 'glide', 'stride2', 'carry1', 'turnL', 'wrist1', 'slap1', 'back'], vs = [];
    for (const nm of sts) vs.push(async () => {
      fix(L, 1); fix(R, -1); const s = POSES[nm], hs = [Math.PI / 2, -Math.PI / 2, 0.5, Math.PI - 0.4], idx = g.all.map((p, i) => i).filter(i => !g.all[i].goalie && !g.all[i].official).slice(0, 8);
      // åtta utespelare: fyra vänsterskyttar på övre raden, fyra högerskyttar på nedre; nummer syns på ryggen
      const list = g.all.map((p, i) => i).filter(i => !idx.includes(i)).map((i, k) => ({ i, x: -24 + k * 1.5, z: -13.2, h: 0 }));
      idx.forEach((i, k) => { fix(i, k < 4 ? 1 : -1); list.push({ i, x: -6 + (k % 4) * 4, z: k < 4 ? -2.8 : 2.8, h: hs[k % 4], ...s }); });
      W.__studio(list); W.__cam(0, 12, 29, 0, 0.9, 0, 13);
    });
    return W.__sheet(name, vs, 2, 1100, 430);
  },
  // bildserie ur ett tillstånd som ändras: stAt(k) → tillstånd, n rutor; vänsterskytten på övre raden, högerskytten på nedre
  async burst(name, n, stAt, o = {}) {
    const vs = [], a = o.a ?? 0.6, dist = o.dist || 7.2;
    for (const who of [L, R]) for (let k = 0; k < n; k++) vs.push(async () => { set(stAt(k), '', { dx: 4 }); const x = who === L ? -4 : 4; W.__cam(x + Math.sin(a) * dist, o.cy ?? 1.6, Math.cos(a) * dist, x, 0.8, 0.2, o.fov || 24); });
    return W.__sheet(name, vs, n, o.w || 330, o.h || 380);
  },
  async bursts(prefix = 'arm2-') {
    const out = [];
    for (const [a, tag] of [[0.6, ''], [1.57, '-side'], [3.14, '-back']]) {
      out.push(await A.burst(prefix + 'burst-stride' + tag, 8, k => ({ speed: 6, vs: 6, effort: 0.8, phase: k / 8 * TAU }), { a }));
      out.push(await A.burst(prefix + 'burst-wrist' + tag, 8, k => ({ speed: 4, vs: 4, act: 1, shoot: [0.08, 0.22, 0.36, 0.48, 0.58, 0.66, 0.78, 0.90][k], carry: k < 5 ? 1 : 0, cw: k < 5 ? 1 : 0 }), { a }));
      out.push(await A.burst(prefix + 'burst-slap' + tag, 8, k => ({ speed: 2, vs: 2, act: 2, shoot: [0.10, 0.25, 0.37, 0.47, 0.56, 0.64, 0.76, 0.90][k] }), { a }));
    }
    out.push(await A.burst(prefix + 'burst-sprint1h', 8, k => ({ speed: 8, vs: 8, effort: 1, hands: 0, phase: k / 8 * TAU }), { a: 1.2 }));
    return out;
  },
  // levande spel: tät kamera på puckföraren och dem som jagar honom, var 0,7:e sekund. Körs först av allt
  // (på en nyladdad sida), innan ateljén har flyttat om spelarna.
  async live(prefix = 'arm2-', sheets = 3) {
    W.__freeze(true); const out = [];
    W.__ff(() => g.phase === 'play' && g.puck.owner && !g.puck.owner.goalie, 3000);
    for (let n = 0; n < sheets; n++) {
      const vs = [];
      for (let k = 0; k < 8; k++) vs.push(async () => {
        W.__step(42); W.__ff(() => g.phase === 'play' && g.puck.owner && !g.puck.owner.goalie, 1500);
        const c = g.puck.owner || g.all[1], a = c.h + (k % 2 ? 2.3 : 0.8) * (n % 2 ? -1 : 1);
        W.__cam(c.x + Math.sin(a) * 7.5, 2.2, c.z + Math.cos(a) * 7.5, c.x, 0.95, c.z, 32);
      });
      out.push(await W.__sheet(prefix + 'live-' + (n + 1), vs, 4, 640, 420));
    }
    return out;
  },
  async all(prefix = 'arm2-') { const o = []; o.push(await A.live(prefix)); o.push(await A.gallery(prefix)); o.push(await A.main(prefix + 'main')); o.push(await A.bursts(prefix)); await W.__sheet(prefix + 'done', [async () => {}], 1, 64, 36); return o; },
};
export {};
