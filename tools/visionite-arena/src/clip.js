// Filmrendering av matchsändningen (index.html) med fast tidssteg och tv-grafiken inbränd i bilden.
// I konsolen på en nyladdad index.html:  const c = await import('/src/clip.js'); await c.penaltyAndGoal();
// Bildrutorna sparas i shots/ (pen_0000.jpg …, goal_0000.jpg …) och sätts ihop med ffmpeg (se README).
//
// 1) Utvisning Skellefteå, 5 s: spelet i huvudkameran, avblåsning och domarens tecken, den utvisade på väg
//    mot båset, Green Devils jublar.
// 2) Björklöven gör mål i powerplay (fem mot fyra): målet live, publiken och målshowen, repris, publiken igen.
// Ingen bild går nära: målbildernas närbildskamera ersätts av vida vinklar.
import { assets } from './textures.js';

const W = 1920, H = 1080, FPS = 30, DT = 1 / FPS, EM = W * 0.0122;
const $ = id => document.getElementById(id);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const smooth = (a, b, v) => { const t = Math.min(1, Math.max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); };

// ── tv-grafiken ritad på canvas (samma utseende som overlay.css) ──
const out = document.createElement('canvas'); out.width = W; out.height = H;
const g = out.getContext('2d');
const crest = new Image(); crest.src = 'assets/bjorkloven.svg';
const ui = { lowerOn: -1, wipeAt: -1, seen: new WeakSet(), ended: new WeakSet() };

function text(s, x, y, font, color, align = 'left') { g.font = font; g.fillStyle = color; g.textAlign = align; g.textBaseline = 'middle'; g.fillText(s, x, y); return g.measureText(s).width; }
function overlay(now) {
  // bildregin sveper in reprisen och ut ur den (show.js wipe()): samma ögonblick i bildtiden
  const cur = world.show.director.cur;
  if (cur && cur.delay !== undefined && !ui.seen.has(cur)) { ui.seen.add(cur); ui.wipeAt = now - 1 / 30; }
  if (cur && cur.ending && !ui.ended.has(cur)) { ui.ended.add(cur); ui.wipeAt = now - 1 / 30; }
  // poängtavlan
  const x0 = 3.2 * EM, y0 = 2.4 * EM, h = 2.7 * EM, cy = y0 + h / 2;
  g.save(); g.shadowColor = 'rgba(0,0,0,.45)'; g.shadowBlur = EM; g.shadowOffsetY = 0.3 * EM;
  const hw = 0.7 * EM + 2 * EM + 0.55 * EM + 2.3 * EM + 0.55 * EM + 1.9 * EM + 0.7 * EM;
  g.fillStyle = '#124734'; g.fillRect(x0, y0, hw, h);
  const aw = 0.7 * EM + 1.9 * EM + 0.55 * EM + 2.3 * EM + 0.55 * EM + 2 * EM + 0.7 * EM;
  g.fillStyle = '#f5b316'; g.fillRect(x0 + hw, y0, aw, h);
  const cw = 7.4 * EM; g.fillStyle = '#101412'; g.fillRect(x0 + hw + aw, y0, cw, h);
  g.restore();
  let x = x0 + 0.7 * EM;
  if (crest.complete) g.drawImage(crest, x, cy - EM, 2 * EM, 2 * EM);
  x += 2.55 * EM; text('BJÖ', x, cy + 0.06 * EM, `700 ${1.45 * EM}px Antonio`, '#fff');
  text($('sH').textContent, x0 + hw - 0.7 * EM - 0.95 * EM, cy + 0.06 * EM, `700 ${1.9 * EM}px Antonio`, '#ffd000', 'center');
  x = x0 + hw + 0.7 * EM;
  text($('sA').textContent, x + 0.95 * EM, cy + 0.06 * EM, `700 ${1.9 * EM}px Antonio`, '#141414', 'center');
  text('SKE', x + 2.45 * EM, cy + 0.06 * EM, `700 ${1.45 * EM}px Antonio`, '#141414');
  const sc = $('saik').querySelector('canvas'); if (sc) g.drawImage(sc, x0 + hw + aw - 0.7 * EM - 2 * EM, cy - EM, 2 * EM, 2 * EM);
  text($('per').textContent, x0 + hw + aw + 0.8 * EM, cy + 0.06 * EM, `700 ${1.1 * EM}px Antonio`, '#ffd000');
  text($('clk').textContent, x0 + hw + aw + 2.6 * EM, cy + 0.06 * EM, `700 ${1.5 * EM}px Antonio`, '#fff');
  // powerplay-rutan
  const pp = $('pp');
  if (pp.classList.contains('on') && world.show.game.players.some(p => p.box > 0.05)) {      // ett powerplaymål avslutar utvisningen
    g.font = `700 ${1.05 * EM}px Antonio`; const w = g.measureText(pp.textContent).width + 1.4 * EM, py = 5.25 * EM;
    g.fillStyle = pp.classList.contains('away') ? '#161616' : '#ffd000'; g.fillRect(x0, py, w, 1.5 * EM);
    text(pp.textContent, x0 + 0.7 * EM, py + 0.78 * EM, `700 ${1.05 * EM}px Antonio`, pp.classList.contains('away') ? '#f2b705' : '#0a2e22');
  }
  // DIREKT / REPRIS
  const rep = $('replay').classList.contains('on');
  if (!rep) liveBug(now);
  else {
    g.font = `700 ${1.5 * EM}px Antonio`; const w = g.measureText('REPRIS').width + 2.1 * EM;
    g.fillStyle = '#ffd000'; g.fillRect(W - 3.2 * EM - w, 2.6 * EM, w, 2.2 * EM);
    text('REPRIS', W - 3.2 * EM - w / 2, 3.72 * EM, `700 ${1.5 * EM}px Antonio`, '#0a2e22', 'center');
  }
  lowerBox(now);
  // reprisens övertoning: grön ridå med klubbmärket som sveper över bilden
  if (ui.wipeAt >= 0) {
    const u = (now - ui.wipeAt) / 0.7;
    if (u >= 0 && u <= 1) {
      const p = u < 0.45 ? -1.02 * (1 - smooth(0, 0.45, u)) : u < 0.55 ? 0 : 1.02 * smooth(0.55, 1, u);
      const ox = p * W; g.fillStyle = '#124734'; g.fillRect(ox, 0, W, H);
      if (crest.complete) { const s = 0.16 * W; g.drawImage(crest, ox + W / 2 - s / 2, H / 2 - s / 2, s, s); }
    }
  }
}
function liveBug(now) {
  {
    const rx = W - 3.2 * EM, ry = 2.6 * EM + 0.5 * EM;
    g.font = `600 ${0.85 * EM}px Barlow`; const w2 = g.measureText('VISIONITE ARENA · UMEÅ').width;
    g.globalAlpha = 0.85; text('VISIONITE ARENA · UMEÅ', rx, ry, `600 ${0.85 * EM}px Barlow`, '#fff', 'right'); g.globalAlpha = 1;
    g.font = `700 ${0.85 * EM}px Barlow`; const w1 = g.measureText('DIREKT ').width;
    text('DIREKT', rx - w2 - 0.4 * EM, ry, `700 ${0.85 * EM}px Barlow`, '#fff', 'right');
    g.globalAlpha = 0.6 + 0.4 * (Math.sin(now * 3.9) > -0.2 ? 1 : 0.4); g.fillStyle = '#f12d2d'; g.fillRect(rx - w2 - w1 - 1.3 * EM, ry - 0.35 * EM, 0.7 * EM, 0.7 * EM); g.globalAlpha = 1;
  }
}
// namnskylten nere till vänster: glider in underifrån
function lowerBox(now) {
  const lo = $('lower');
  if (lo.classList.contains('on')) { if (ui.lowerOn < 0) ui.lowerOn = now; } else ui.lowerOn = -1;
  if (ui.lowerOn >= 0) {
    const k = 1 - Math.pow(1 - Math.min(1, (now - ui.lowerOn) / 0.45), 3);
    const big = $('lowBig').textContent, small = $('lowSmall').textContent;
    g.font = `700 ${2.3 * EM}px Antonio`; const bw = g.measureText(big.toUpperCase()).width;
    g.font = `600 ${EM}px Barlow`; const sw = g.measureText(small.toUpperCase()).width * 1.06;
    const w = Math.max(24 * EM, Math.max(bw, sw) + 3 * EM), h2 = 4.4 * EM, lx = 3.2 * EM, ly = H - 3.4 * EM - h2 + (1 - k) * (h2 + 3.6 * EM);
    g.save(); g.shadowColor = 'rgba(0,0,0,.5)'; g.shadowBlur = 1.4 * EM; g.shadowOffsetY = 0.3 * EM;
    g.fillStyle = lo.classList.contains('away') ? '#161616' : '#124734'; g.fillRect(lx, ly, w, h2); g.restore();
    g.fillStyle = '#ffd000'; g.fillRect(lx, ly, 0.45 * EM, h2);
    text(big.toUpperCase(), lx + 1.6 * EM, ly + 1.95 * EM, `700 ${2.3 * EM}px Antonio`, '#fff');
    g.letterSpacing = '0.06em'; text(small.toUpperCase(), lx + 1.6 * EM, ly + 3.55 * EM, `600 ${EM}px Barlow`, '#ffd000'); g.letterSpacing = '0px';
  }
}

// ── stegning och inspelning ──
let t = 0;
const ring = [];
function frame(now) {
  g.drawImage(world.renderer.domElement, 0, 0, W, H);
  overlay(now);
  return out.toDataURL('image/jpeg', 0.93);
}
async function save(prefix, frames) {
  for (let i = 0; i < frames.length; i++) await fetch(`/shot?name=${prefix}_${String(i).padStart(4, '0')}`, { method: 'POST', body: frames[i] });
}
function stepN(n, each) { for (let i = 0; i < n; i++) { t += DT; world.step(t, DT); if (each && each() === false) return false; } return true; }

export async function penaltyAndGoal() {
  await document.fonts.load(`700 40px Antonio`); await document.fonts.load(`600 20px Barlow`);
  while (!world.show) await sleep(200);
  const S = world.show, game = S.game, R = world.renderer;
  R.setAnimationLoop(null); R.setPixelRatio(1); world.resize(W, H);
  $('ui').classList.add('hide');
  game.period = 2; game.clock = 11 * 60 + 42;
  S.manual('main');
  // tightare tv-kameror blir vida: aldrig närbild
  const tight = S.camDefs.tight.f; S.camDefs.tight.f = (F, tt) => ({ ...tight(F, tt), fov: 24 });
  const boxed = () => game.players.find(p => p.team === 1 && p.box > 0);
  const log = {};

  // ── 1) utvisningen ──
  stepN(8 * FPS);                                        // spelet kommer i gång efter tekningen
  let pen = -1;
  stepN(150 * FPS, () => {
    ring.push(frame(t)); if (ring.length > 1.3 * FPS) ring.shift();
    const pk = game.puck, c = pk.owner;
    if (game.phase === 'play' && c && c.team === 0 && c.x > -8 && !boxed() && game.players.some(q => q.team === 1 && !q.goalie && q.role !== 'C' && Math.hypot(q.x - c.x, q.z - c.z) < 3.0)) game.forcePen = true;
    if (boxed()) { pen = t; return false; }
  });
  if (pen < 0) throw new Error('ingen utvisning');
  const off = boxed(); log.penalty = `${off.number} ${off.name}`;
  const pf = ring.slice();
  // Ingen klippning på isen: huvudkameran står kvar och panorerar mjukt över till den utvisade på väg mot
  // båset (ett klipp till motsatta sidan spegelvänder bilden). Först på slutet klipps det till publiken.
  const main = S.camDefs.main.f, t0 = t;
  S.camDefs.main.f = (F, tt) => {
    const d = main(F, tt), o = boxed() || off, w = smooth(0.4, 1.6, t - t0);
    return { ...d, q: [d.q[0] + (o.x - d.q[0]) * w, d.q[1] + (0.9 - d.q[1]) * w, d.q[2] + (o.z - d.q[2]) * w], k: 2.2 };
  };
  while (pf.length < 3.9 * FPS) { stepN(1); pf.push(frame(t)); }
  S.manual('devils'); while (pf.length < 5 * FPS) { stepN(1); pf.push(frame(t)); }
  S.camDefs.main.f = main;
  await save('pen', pf.slice(0, 5 * FPS));

  // ── 2) powerplay-målet ──
  S.manual('main'); ring.length = 0;
  let playT = 0, goal = -1;
  stepN(90 * FPS, () => {
    if (game.phase === 'play') playT += DT;
    if (playT > 5 && game.forced == null && goal < 0) game.forceGoal(0);
    if (playT > 2) { ring.push(frame(t)); if (ring.length > 3.4 * FPS) ring.shift(); }
    if (game.score[0] > 0) { goal = t; return false; }
  });
  if (goal < 0) throw new Error('inget mål');
  const on = team => game.players.filter(p => p.team === team && !p.goalie && !p.box && !p.changing).length;
  log.onIce = `${on(0)} mot ${on(1)}`; log.scorer = game.scorer && `${game.scorer.number} ${game.scorer.name}`;
  const gf = ring.slice();
  // egen bildregi efter målet: publiken och målshowen, repris i halv fart bakom målet, publiken igen
  // reprisen som följer pucken: en kamera snett bakom och ovanför spelet som jagar pucken med lite eftersläp
  const chase = { x: 0, z: 0, t: -1 };
  S.camDefs.puck = { name: 'Följ pucken', f: (F, tt) => {
    const k = chase.t < 0 ? 1 : 1 - Math.exp(-(tt - chase.t) * 3.2); chase.t = tt;
    chase.x += (F.x - chase.x) * k; chase.z += (F.z - chase.z) * k;
    return { p: [chase.x - 8.5, 5.2, chase.z + 5.5], q: [chase.x + (F.x - chase.x) * 0.5 + 2, 0.4, chase.z + (F.z - chase.z) * 0.5], fov: 46, k: 8 };
  } };
  const d = S.director;
  d.queue = [
    { cam: 'main', dur: 1.3 }, { cam: 'devils', dur: 2.6 }, { cam: 'beauty', dur: 1.8 },
    { replay: [goal - 3.4, goal + 0.8], speed: 0.55, cam: 'puck' },
    { replay: [goal - 1.5, goal + 0.6], speed: 0.5, cam: 'endA' },
    { cam: 'devils', dur: 2.4, resume: true },
  ];
  d.cur = null; d.want = 'main'; S.setAuto();
  while (d.queue.length || d.cur) { stepN(1); gf.push(frame(t)); if (gf.length > 30 * FPS) break; }
  await save('goal', gf);
  log.frames = { pen: 5 * FPS, goal: gf.length };
  console.log('klipp klara', log);
  return log;
}

// ── Derbykvällen: sändningen som tv:n i kvällsfilmen visar (tools/match-day-movie/kvall.py) ──
// Klipp ur samma match, vart och ett sparat för sig (shots/kv1_0000.jpg …):
//   kvs  Matchstarten: lagen ställer upp och pucken släpps (efter inmarschen, se inmarsch()).
//   kv1  Skellefteå gör 0–1 i första perioden (används inte längre i filmen).
//   kv2  Skellefteå utvisas, Björklöven kvitterar i powerplay, 1–1.
//   kv3  Slutminuterna i tredje, 1–1: spel i huvudkameran, ett farligt skott.
//   kv4  Björklöven gör 2–1 med en minut kvar, slutsignalen, segerjubel.
// Bilden går aldrig nära spelarna: huvudkameran, gavelkamerorna, översikten och klackarna. Kamerorna som
// går nära (närbild, isnivå, målkamera, sarg) byts mot vida. Returnerar varje klipps längd och målens rutor.
export async function derbyKvall(only = null) {
  await document.fonts.load(`700 40px Antonio`); await document.fonts.load(`600 20px Barlow`);
  while (!world.show) await sleep(200);
  const S = world.show, game = S.game, R = world.renderer, d = S.director;
  R.setAnimationLoop(null); R.setPixelRatio(1); world.resize(W, H);
  $('ui').classList.add('hide');
  const C = S.camDefs, wide = { ...C.main };
  for (const k of ['tight', 'low', 'net', 'rail', 'bench']) C[k] = wide;
  const log = {};
  let n = 0, pre = '';
  const put = async () => { await fetch(`/shot?name=${pre}_${String(n++).padStart(4, '0')}`, { method: 'POST', body: frame(t) }); };
  const rec = async (secs, each) => { for (let i = 0; i < secs * FPS; i++) { t += DT; world.step(t, DT); const r = each && each(); await put(); if (r === false) return; } };
  const begin = (p, clock, score) => {
    pre = p; n = 0; ui.lowerOn = -1;
    game.forced = null; game.noGoal = { kvs: [0, 1], kv1: [0], kv2: [1], kv3: [0, 1], kv4: [1] }[p]; game.forcePen = false; game.paused = false; game.penT = 1e9;
    game.players.forEach(q => { if (q.box) q.box = 0; });
    for (const id of ['replay', 'lower', 'pp']) $(id).classList.remove('on');
    game.startFaceoff([0, 0]);
    game.period = p === 'kvs' || p === 'kv1' ? 1 : p === 'kv2' ? 2 : 3; game.clock = clock; game.score = score.slice();
    d.queue = []; d.cur = null; d.replay = null; d.roam = null; d.nextRoam = 999; S.manual('main');
  };
  const warm = secs => stepN(secs * FPS);                 // utan bild: spelet kommer i gång
  const goalWhen = (team, after) => { let playT = 0; return () => { if (game.phase === 'play') playT += DT; if (playT > after && game.forced == null) game.forceGoal(team); }; };
  const show = (steps) => { d.queue = steps; d.cur = null; d.want = 'main'; S.setAuto(); };
  const skip = k => only && !only.includes(k);

  // kvs: matchstarten. Lagen ställer upp på mittcirkeln och domaren släpper pucken; klockan står på 20:00.
  if (!skip('kvs')) {
    begin('kvs', 20 * 60, [0, 0]);
    let drop = -1;
    await rec(20, () => { if (game.dropped && drop < 0) drop = n; if (drop >= 0 && n > drop + 6 * FPS) return false; });
    log.kvs = { frames: n, drop };
  }
  // kv1: 0–1
  if (!skip('kv1')) {
    begin('kv1', 8 * 60 + 20, [0, 0]); warm(6);
    let g = -1; const gw = goalWhen(1, 9.0), s0 = game.score[1];
    await rec(40, () => { gw(); if (game.score[1] > s0) { g = n; return false; } });
    show([{ cam: 'main', dur: 1.6 }, { cam: 'awayFans', dur: 2.6 }, { cam: 'beauty', dur: 2.0, resume: true }, { cam: 'main', dur: 0.1 }]);
    await rec(6.5);
    log.kv1 = { frames: n, goal: g };
  }
  // kv2: utvisning, sedan 1–1 i powerplay
  if (!skip('kv2')) {
    begin('kv2', 11 * 60 + 42, [0, 1]); warm(8);
    const boxed = () => game.players.find(p => p.team === 1 && p.box > 0);
    let pen = -1;
    await rec(60, () => {
      const pk = game.puck, c = pk.owner;
      if (game.phase === 'play' && c && c.team === 0 && c.x > -8 && !boxed() && game.players.some(q => q.team === 1 && !q.goalie && q.role !== 'C' && Math.hypot(q.x - c.x, q.z - c.z) < 3.0)) game.forcePen = true;
      if (boxed()) { pen = n; return false; }
    });
    S.manual('main');
    await rec(3.0);
    // tiden går fram till powerplay-målet: klockan hoppar, tv:n klipper
    warm(4);
    let g = -1; const gw = goalWhen(0, 3.0), s0 = game.score[0];
    await rec(90, () => { gw(); if (game.score[0] > s0) { g = n; return false; } });
    show([{ cam: 'main', dur: 1.3 }, { cam: 'devils', dur: 2.8 }, { cam: 'beauty', dur: 2.0 },
          { replay: [t - 3.2, t + 0.8], speed: 0.55, cam: 'endA' }, { cam: 'devils', dur: 2.0, resume: true }, { cam: 'main', dur: 0.1 }]);
    await rec(15, () => !(d.queue.length === 0 && !d.cur) || false);
    log.kv2 = { frames: n, penalty: pen, goal: g };
  }
  // kv3: slutminuterna, 1–1
  if (!skip('kv3')) {
    begin('kv3', 2 * 60 + 35, [1, 1]); warm(6);
    await rec(11);
    log.kv3 = { frames: n };
  }
  // kv4: 2–1, slutsignalen och jublet
  if (!skip('kv4')) {
    begin('kv4', 62, [1, 1]); warm(6);
    let g = -1; const gw = goalWhen(0, 2.0), s0 = game.score[0];
    await rec(40, () => { gw(); if (game.score[0] > s0) { g = n; return false; } });
    show([{ cam: 'main', dur: 1.4 }, { cam: 'devils', dur: 3.0 }, { cam: 'beauty', dur: 2.2, resume: true }, { cam: 'main', dur: 0.1 }]);
    await rec(6.8);
    // de sista sekunderna: klockan nära noll, slutsignal
    game.clock = 4.5; let horn = -1;
    await rec(12, () => {
      if (game.period !== 3) {                             // spelet nollställer efter tredje: behåll resultatet
        game.period = 3; game.clock = 0; game.score = [2, 1]; game.paused = true; horn = n;
        $('sH').textContent = '2'; $('sA').textContent = '1'; $('per').textContent = 'P3'; $('clk').textContent = '00:00';
        $('lowBig').textContent = 'SLUTRESULTAT'; $('lowSmall').textContent = 'BJÖRKLÖVEN 2–1 SKELLEFTEÅ AIK';
        $('lower').classList.remove('away'); $('lower').classList.add('on');
        const f = S.fx; f.cheerH = 1.3; f.show = 7; world.rink.sargLed.show(4); world.arena.ribbon.show(1); f.ledHold = 12;
        f.banner = 'SEGER!'; f.bannerT = 12;
        d.queue = [{ cam: 'devils', dur: 3.2 }, { cam: 'beauty', dur: 9 }]; d.cur = null; S.setAuto();
        return false;
      }
    });
    await rec(12);
    log.kv4 = { frames: n, goal: g, horn };
  }
  console.log('derbykväll klar', JSON.stringify(log));
  return log;
}

// ── Inmarschen till Derbykvällen: körs på intro.html (src/intro.js) ──
// Hallen släckt, LED-sargen i grönt och gult och mobillampor på läktaren; laget kommer ut
// efter `ut` sekunder, och bildregin klipper till bilden tvärs över hallen med lasrarna vid `tvars`.
// Sparas som shots/kv0_0000.jpg … I konsolen: const c = await import('/src/clip.js'); await c.inmarsch();
export async function inmarsch({ secs = 10, ut = 5.6, tvars = 6.6, skylt = 6.2 } = {}) {
  await document.fonts.load(`700 40px Antonio`); await document.fonts.load(`600 20px Barlow`);
  while (!world.show || !world.show.restart) await sleep(200);
  const S = world.show, R = world.renderer;
  R.setAnimationLoop(null); R.setPixelRatio(1); world.resize(W, H);
  S.restart(ut);
  S.cutAt(0, 0);
  $('lowBig').textContent = 'BJÖRKLÖVEN ÄR PÅ ISEN';
  $('lowSmall').textContent = 'BJÖRKLÖVEN – SKELLEFTEÅ AIK · VISIONITE ARENA, UMEÅ';
  $('lower').classList.remove('on');
  let n = 0, cut = false;
  for (let i = 0; i < secs * FPS; i++) {
    t += DT; world.step(t, DT);
    const T = (i + 1) * DT;
    if (!cut && T >= tvars) { cut = true; S.cutAt(4, 0); }
    if (T >= skylt && T < skylt + 3.6) $('lower').classList.add('on'); else $('lower').classList.remove('on');
    g.drawImage(world.renderer.domElement, 0, 0, W, H);
    liveBug(T); lowerBox(T);
    await fetch(`/shot?name=kv0_${String(n++).padStart(4, '0')}`, { method: 'POST', body: out.toDataURL('image/jpeg', 0.93) });
  }
  console.log('inmarsch klar', n);
  return { frames: n, ut };
}
