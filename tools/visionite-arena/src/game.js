// Matchsimuleringen i 2D: positionsspel, passningar, skott, räddningar, mål, tekningar, domare.
// Lag 0 = Björklöven (anfaller mot +x), lag 1 = Skellefteå (anfaller mot −x).
import { RL, RW, GOAL_X, BLUE_X, clamp, lerp, smooth, rng, rinkSdf } from './geo.js';
import { posture, restKind } from './gait.js';

// Trupperna säsongen 2026/27 (nummer och namn från Elite Prospects, hämtat 2026-11-12).
// Kedjor och backpar är satta efter spelarnas listade positioner – inte lagens verkliga formationer.
export const ROSTER = [
  [['G', 30, 'LEHTINEN'], ['LD', 47, 'BJÖRK'], ['RD', 44, 'DIDIER'], ['LW', 10, 'NILSSON'], ['C', 32, 'WALLMARK'], ['RW', 56, 'FORSBERG']],
  [['G', 32, 'SÖDERSTRÖM'], ['LD', 64, 'PUDAS'], ['RD', 57, 'DJUSE'], ['LW', 14, 'JOHNSSON'], ['C', 24, 'O. LINDBERG'], ['RW', 71, 'DAVIDSSON']],
];
const LINES = [
  { LW: [[10, 'NILSSON'], [71, 'POSSLER'], [34, 'DI GIUSEPPE'], [28, 'ALBA']], C: [[32, 'WALLMARK'], [18, 'OTTOSSON'], [33, 'LUNDIN'], [39, 'MUSTONEN']], RW: [[56, 'FORSBERG'], [88, 'DIDOMENICO'], [91, 'TELLSTRÖM'], [86, 'KOVÁCS']],
    LD: [[47, 'BJÖRK'], [11, 'REUNANEN'], [16, 'EKESTÅHL JONSSON']], RD: [[44, 'DIDIER'], [7, 'NIEMELÄ'], [24, 'CRONHOLM']] },
  { LW: [[14, 'JOHNSSON'], [96, 'HUGG'], [73, 'NORDLUND'], [72, 'VUOLLET']], C: [[24, 'O. LINDBERG'], [17, 'LINDHOLM'], [22, 'JOHNSON'], [33, 'Z. FORSFJÄLL']], RW: [[71, 'DAVIDSSON'], [20, 'FASCHING'], [29, 'AAGAARD'], [28, 'KADERLI']],
    LD: [[64, 'PUDAS'], [6, 'M. FORSFJÄLL'], [52, 'LUNDBERG']], RD: [[57, 'DJUSE'], [3, 'GRAHN'], [25, 'JOHANSSON']] },
];
const BENCH_OFF = { LW: -3, C: 0, RW: 3, LD: -1.5, RD: 1.5 };
const DOTS = [[0, 0], [-20, -7], [-20, 7], [20, -7], [20, 7], [-(BLUE_X - 1.5), -7], [-(BLUE_X - 1.5), 7], [BLUE_X - 1.5, -7], [BLUE_X - 1.5, 7]];
const TAU = Math.PI * 2;
const angDiff = (a, b) => { let d = (a - b) % TAU; if (d > Math.PI) d -= TAU; if (d < -Math.PI) d += TAU; return d; };
// Posens extra tillstånd (se players.js): färdriktning mot kroppen, svängfart, fartändring, tvåhandsfattning,
// handling (1 handledsskott, 2 slagskott, 3 forehandpass, 4 backhandpass, 5 mottagning, 6 pokcheck, 7 tekningsdrag,
// 8 målskytt firar, 9 medspelare firar), siktriktning, domartecken och målvaktens sidoförflyttning och räddningssida.
const POSE0 = { mdir: 0, turn: 0, accel: 0, brake: 0, side: 1, cross: 0, start: 0, vs: 0, pflex: 31, plean: 22, rest: 0, chestTo: 0, spin: 0, hands: 1, cw: 0, act: 0, aim: 0, sig: 0, sigT: 0, gmove: 0, reach: 0, reachY: 0.5, y: 0, fol: -1, folA: 0 };       // cw = puckföringen, brake = tvärstoppet (0..1), cross = översteg (−1..1), alla utjämnade;
// side = åt vilket håll tvärstoppet vrids, start = låst startläge, vs = utjämnad fart, pflex/plean = hållningens grundtal
// (ändras i mänsklig takt), rest = vila, chestTo = bröstets vridning mot spelet, spin = vridning på stället
// Handlingsklockan p.shoot går 0..1 över handlingens längd; pucken släpps vid AREL. Efter ett skott eller en passning
// går p.fol 0..1 över FOLDUR medan avslutet (handlingen p.folA) tonar ut i posen.
const MOVE0 = { over: -1, o: 1, piv: -1, pivCd: 0, stop: -1, stopDur: 1, stopCd: 0, push: 0, glideDrop: 0.7, startL: 0, grip2: 1, gripT: 9, oneT: 0 };
const NOOPT = {}, CELE = { through: true, tau: 0.8 }, THROUGH = { through: true, tau: 0.12 }, BACK = { back: true }, OFFREST = { back: true, rest: 1 }, PT = { flex: 0, lean: 0 };
const ADUR = [0.5, 0.5, 0.95, 0.32, 0.32, 0.7, 0.35, 0.35], AREL = [9, 0.62, 0.62, 0.5, 0.5, 9, 9, 9], FOLDUR = [1, 0.40, 0.45, 0.28, 0.28];
// Domartecken: 1 mål, 2 avvinkning, 3 utvisning, 4 icing, 5 nedsläpp, 6 offside
const SIGDUR = [1, 2.6, 1.4, 2.6, 2.2, 1, 2.4];

export class Game {
  constructor(seed = 2026) {
    this.r = rng(seed);
    this.t = 0; this.score = [0, 0]; this.shots = [0, 0]; this.period = 1; this.clock = 20 * 60;
    this.events = []; this.players = []; this.officials = [];
    this.puck = { x: 0, y: 0.02, z: 0, vx: 0, vy: 0, vz: 0, owner: null, last: null, passTo: null, shot: null, free: 0 };
    ROSTER.forEach((list, team) => list.forEach(([role, number, name], i) => {
      this.players.push({ team, role, number, name, goalie: role === 'G', hand: (number % 3 === 0) ? -1 : 1, seed: this.r() * 100, maxV: role === 'G' ? 3.5 : 7.6 + this.r() * 1.2,
        x: (team ? 1 : -1) * (4 + i * 2), z: -13, vx: 0, vz: 0, h: 0, tx: 0, tz: 0, phase: this.r() * 6, effort: 0, roll: 0, crouch: 0, shoot: -1, cele: 0, butterfly: 0, look: 0, carry: 0, think: 0, cool: 0, speed: 0, faceTo: null, sit: 0, box: 0, pokeT: 1, ...POSE0, ...MOVE0 });
    }));
    this.penT = 90 + this.r() * 150;
    for (const p of this.players) if (!p.goalie) { p.alts = LINES[p.team][p.role]; p.li = 0; }
    this.shift = [{ f: 0, d: 0 }, { f: 4, d: 6 }]; this.prevPx = 0;
    for (const [kind, number] of [['ref', 12], ['ref', 27], ['line', 54], ['line', 71]]) this.officials.push({ official: kind, team: 2, number, name: '', goalie: false, hand: 1, seed: this.r() * 100, maxV: 6.5, x: (number % 5) * 2 - 4, z: 12, vx: 0, vz: 0, h: Math.PI, tx: 0, tz: 0, phase: 0, effort: 0, roll: 0, crouch: 0, shoot: -1, cele: 0, butterfly: 0, look: 0, carry: 0, speed: 0, faceTo: null, sit: 0, box: 0, ...POSE0, ...MOVE0, hands: 0 });
    this.all = [...this.players, ...this.officials];
    this.phase = 'idle'; this.phaseT = 0; this.spot = DOTS[0]; this.focus = { x: 0, z: 0 };
    this.startFaceoff(DOTS[0]);
  }
  emit(type, data = {}) { this.events.push({ type, t: this.t, ...data }); }
  dir(team) { return team === 0 ? 1 : -1; }
  skaters(team) { return this.players.filter(p => p.team === team && !p.goalie && !p.box && !p.changing); }
  goalieOf(team) { return this.players.find(p => p.team === team && p.goalie); }

  // ── tekning ──
  startFaceoff(spot) {
    this.phase = 'faceoff'; this.phaseT = 0; this.spot = spot; this.dropped = false;
    const pk = this.puck; pk.owner = null; pk.passTo = null; pk.shot = null; pk.vx = pk.vy = pk.vz = 0; pk.hidden = true; pk.x = spot[0]; pk.z = spot[1]; pk.y = 0.02;
    for (const p of this.players) { p.shoot = -1; if (p.act < 8) p.act = 0; p.passPlan = null; p.carry = 0; }        // målgesten får tona ut själv (se nedan)
    this.setT = 0; this.lmT = 0;
    this.emit('faceoff', { spot });
  }
  faceoffTarget(p, spot = this.spot) {
    const [sx, sz] = spot, d = this.dir(p.team);
    const side = p.role === 'LW' || p.role === 'LD' ? 1 : -1;
    let x, z;
    switch (p.role) {
      case 'C': x = sx - d * 0.75; z = sz; break;
      case 'LW': case 'RW': x = sx - d * 1.2; z = clamp(sz + side * d * 5.0, -13, 13); break;
      default: x = sx - d * 6.0; z = clamp(sz + side * d * 3.2, -12, 12);
    }
    const s = rinkSdf(x, z); if (s.d > -1.2) { x -= s.nx * (s.d + 1.2); z -= s.nz * (s.d + 1.2); }      // platsen ska gå att nå: en bit innanför sargen
    return [x, z];
  }

  // ── positionsspel (i anfallskoordinater: laget anfaller alltid mot +ax) ──
  formation(p, mode) {
    const d = this.dir(p.team), px = this.puck.x * d, pz = this.puck.z * d;
    const side = p.role === 'LW' || p.role === 'LD' ? 1 : p.role === 'C' ? 0 : -1;
    const strong = pz >= 0 ? 1 : -1;
    let ax, az;
    if (mode === 'off') {
      if (px > 8.3) {
        if (p.role === 'LW') [ax, az] = strong > 0 ? [21.5, 9.5] : [24.0, 1.7];
        else if (p.role === 'RW') [ax, az] = strong < 0 ? [21.5, -9.5] : [24.0, -1.7];
        else if (p.role === 'C') [ax, az] = [17.5, -strong * 3.0];
        else [ax, az] = [8.9, side * 6.8];
      } else {
        const maxAx = Math.max(px - 0.4, 6.4);
        if (p.role === 'C') [ax, az] = [Math.min(px + 3.5, maxAx), pz * 0.25 - strong * 2.5];
        else if (side && (p.role === 'LW' || p.role === 'RW')) [ax, az] = [Math.min(px + 8, maxAx), side * 10.2];
        else [ax, az] = [Math.max(px - 9, -21), side * 5.5];
      }
    } else {
      if (px < -8.3) {
        const strongD = (strong > 0) === (p.role === 'LD');
        if (p.role === 'LD' || p.role === 'RD') [ax, az] = strongD ? [lerp(px, -GOAL_X, 0.4), lerp(pz, 0, 0.45)] : [-23.6, -strong * 1.3];
        else if (p.role === 'C') [ax, az] = [-20, pz * 0.35];
        else [ax, az] = (strong > 0) === (p.role === 'LW') ? [-10.5, strong * 7.5] : [-13.5, -strong * 2];
      } else {
        if (p.role === 'LD' || p.role === 'RD') [ax, az] = [Math.max(px - 9.5, -21), side * 5.0 + pz * 0.2];
        else if (p.role === 'C') [ax, az] = [px - 3, pz * 0.6];
        else [ax, az] = [px - 4.5, side * 8.5];
      }
    }
    ax += Math.sin(this.t * 0.45 + p.seed) * 1.3; az += Math.cos(this.t * 0.37 + p.seed * 1.7) * 1.3;
    return [clamp(ax, -27.5, 27.5) * d, clamp(az, -13, 13) * d];
  }

  nearestOpp(p, x = p.x, z = p.z) {
    let best = null, bd = 1e9;
    for (const q of this.players) if (q.team !== p.team && !q.goalie && !q.box) { const dd = Math.hypot(q.x - x, q.z - z); if (dd < bd) { bd = dd; best = q; } }
    return [best, bd];
  }

  // ── puckförarens beslut ──
  think(p) {
    const d = this.dir(p.team), ax = p.x * d, az = p.z * d, r = this.r;
    const [, press] = this.nearestOpp(p);
    const distGoal = Math.hypot(GOAL_X - ax, az);
    // skott
    if (ax > 8.5 && ax < 25.3 && distGoal < 17 && Math.abs(az) < 11.5) {
      const pr = 0.115 + (press < 2.6 ? 0.22 : 0) + (distGoal < 9 ? 0.30 : 0) + (ax > 22 ? -0.03 : 0);       // skottvilja: avvägd så att en match ger 150–190 skott
      if (r() < pr) return this.beginShot(p);
    }
    // passning
    const wantPass = (press < 2.8 && r() < 0.65) || r() < 0.07;
    let best = null, bs = -1e9;
    for (const q of this.skaters(p.team)) {
      if (q === p) continue;
      const qax = q.x * d, dist = Math.hypot(q.x - p.x, q.z - p.z);
      if (dist < 3 || dist > 30) continue;
      if (ax < BLUE_X && qax > BLUE_X - 0.5) continue;                 // ingen passning in i zonen till någon som redan står där
      const [, open] = this.nearestOpp(q);
      // är passningsvägen fri?
      let lane = 9;
      for (const o of this.players) if (o.team !== p.team && !o.goalie && !o.box) {
        const tt = clamp(((o.x - p.x) * (q.x - p.x) + (o.z - p.z) * (q.z - p.z)) / (dist * dist), 0, 1);
        lane = Math.min(lane, Math.hypot(p.x + (q.x - p.x) * tt - o.x, p.z + (q.z - p.z) * tt - o.z));
      }
      if (lane < 1.2) continue;
      const s = (qax - ax) * 0.55 + Math.min(open, 6) * 1.1 + Math.min(lane, 4) * 0.6 - Math.max(0, dist - 18) * 0.5 + (qax > 9 && Math.abs(q.z) < 6 ? 3 : 0) + r() * 3;
      if (s > bs) { bs = s; best = q; }
    }
    if (best && (wantPass || bs > 9.5)) return this.beginPass(p, best);
    if (press < 1.8 && ax < -6 && r() < 0.3) {                       // rensning längs sargen
      const zs = p.z >= 0 ? 1 : -1;
      return this.release(p, d * 0.9, zs * 0.45, 13.5, 0.0, null);
    }
    // åk vidare
    p.think = 0.22 + r() * 0.25;
    const [opp, od] = this.nearestOpp(p);
    let tx, tz;
    if (ax > 9) { const sgn = az >= 0 ? 1 : -1; [tx, tz] = [lerp(ax, 20.5, 0.5) + Math.sin(this.t * 0.9 + p.seed) * 2.5, sgn * (5.5 + Math.sin(this.t * 0.6 + p.seed) * 4.5)]; }
    else [tx, tz] = [ax + 9, az * 0.75 + Math.sin(this.t * 0.8 + p.seed) * 4];
    if (opp && od < 4.5) { const oz = opp.z * d; tz += (az - oz >= 0 ? 1 : -1) * 3.2; }
    p.tx = clamp(tx, -27, 25.5) * d; p.tz = clamp(tz, -12.6, 12.6) * d;
  }
  release(p, dx, dz, speed, lift, to) {
    const pk = this.puck, l = Math.hypot(dx, dz) || 1;
    pk.icing = (!to && p.x * this.dir(p.team) < -0.3 && !this.players.some(q => q.team === p.team && q.box)) ? { team: p.team } : null;
    pk.owner = null; pk.last = p; pk.passTo = to; pk.vx = dx / l * speed; pk.vz = dz / l * speed; pk.vy = lift; pk.free = 0;
    p.carry = 0; p.cool = 0.45; p.think = 0.3;
  }
  pass(p, q) {
    const dist = Math.hypot(q.x - p.x, q.z - p.z), sp = clamp(11 + dist * 0.55, 12, 23), tt = dist / sp;
    const tx = q.x + q.vx * tt * 0.8, tz = q.z + q.vz * tt * 0.8;
    this.release(p, tx - p.x, tz - p.z, sp, 0, q);
    this.emit('pass', { from: p, to: q });
  }
  bearing(p, x, z) { return angDiff(Math.atan2(x - p.x, z - p.z), p.h); }
  // Passningen börjar med ett kort svep; pucken går i väg när klockan når AREL. Backhand om mottagaren står på klubbsidan.
  beginPass(p, q) { const a = this.bearing(p, q.x, q.z); p.shoot = 0; p.act = a * p.hand > 0.6 ? 4 : 3; p.aim = a; p.passPlan = q; p.think = 1; }
  // Slagskott på håll, annars handledsskott.
  beginShot(p, forced = null) {
    const gx = GOAL_X * this.dir(p.team);
    p.shoot = 0; p.act = Math.hypot(gx - p.x, p.z) > 11.5 ? 2 : 1; p.aim = this.bearing(p, gx, 0); p.shotPlan = forced; p.passPlan = null; p.think = 1;
  }
  // Ett nytt tecken väntar tills det pågående hunnit tonas ut, så armarna aldrig hoppar.
  signal(o, sig, x = 0, z = 0) {
    if (!o || o.sig === sig) return;
    if (o.sig) { o.sigNext = [sig, x, z]; o.sigT = Math.max(o.sigT, 0.86); return; }
    o.sig = sig; o.sigT = 0; o.sigX = x; o.sigZ = z; o.sigNext = null;
  }
  fireShot(p) {
    const d = this.dir(p.team), r = this.r, pk = this.puck;
    const gx = GOAL_X * d, dist = Math.hypot(gx - pk.x, pk.z);
    const gl = this.goalieOf(1 - p.team);
    let outcome = p.shotPlan;
    if (!outcome) {
      const ang = Math.abs(Math.atan2(pk.z, Math.abs(gx - pk.x)));
      const pg = clamp(0.086 - dist * 0.0035 - ang * 0.026, 0.018, 0.086);
      const u = r(); outcome = u < pg ? 'goal' : u < pg + 0.58 ? 'save' : 'wide';
    }
    if (outcome === 'goal' && this.noGoal && this.noGoal.includes(p.team)) outcome = 'save';      // filmklippen bestämmer vem som gör mål
    const sp = 27 + r() * 11;
    let tz, ty;
    if (outcome === 'goal') { tz = (gl.z >= 0 ? -1 : 1) * (0.45 + r() * 0.35); ty = 0.15 + r() * 0.8; }
    else if (outcome === 'save') { tz = gl.z + (r() - 0.5) * 0.4; ty = 0.2 + r() * 0.5; }
    else { tz = (r() < 0.5 ? -1 : 1) * (1.25 + r() * 1.6); ty = 0.2 + r() * 1.4; }
    const dx = gx - pk.x, dz = tz - pk.z, tt = Math.hypot(dx, dz) / sp;
    this.release(p, dx, dz, sp, (ty - 0.02) / tt + 4.9 * tt, null);
    pk.shot = { by: p, outcome, team: p.team, assist: this.lastPasser && this.lastPasser.team === p.team && this.lastPasser !== p ? this.lastPasser : null };
    if (outcome !== 'wide') this.shots[p.team]++;
    this.emit('shot', { by: p, outcome });
  }
  forceGoal(team) {
    this.forced = team;
  }

  // ── huvudsteg ──
  update(dt) {
    if (this.paused) return;
    this.t += dt; this.phaseT += dt;
    const pk = this.puck, r = this.r;
    if (this.phase === 'play') {
      this.clock = Math.max(0, this.clock - dt);
      if (this.clock === 0) { this.emit('periodEnd', { period: this.period }); this.phase = 'whistle'; this.phaseT = 0; this.nextSpot = DOTS[0]; this.period = this.period >= 3 ? 1 : this.period + 1; if (this.period === 1) { this.score = [0, 0]; this.shots = [0, 0]; } this.clock = 20 * 60; pk.owner = null; pk.vx = pk.vz = 0; }
    }

    // utvisningar
    if (this.phase === 'play') {
      this.penT -= dt;
      if ((this.penT <= 0 || this.forcePen) && pk.owner && !this.players.some(p => p.box)) {
        const c = pk.owner; let off = null, bd = 3.2;
        for (const q of this.players) if (q.team !== c.team && !q.goalie && q.role !== 'C') { const dd = Math.hypot(q.x - c.x, q.z - c.z); if (dd < bd) { bd = dd; off = q; } }
        if (off) {
          this.forcePen = false; this.penT = 180 + this.r() * 240;
          off.box = 120; off.boxWalk = true; off.carry = 0; off.shoot = -1; off.act = 0;
          this.signal(this.officials[0], 3);
          const d = this.dir(off.team); c.carry = 0; pk.owner = null; pk.vx = pk.vz = 0; pk.hidden = true; pk.shot = null; pk.passTo = null;
          this.phase = 'whistle'; this.phaseT = -1.2; this.nextSpot = [-d * 20, c.z >= 0 ? 7 : -7];
          this.emit('penalty', { player: off, reason: ['HAKNING', 'FASTHÅLLNING', 'SLASHING', 'TRIPPING', 'INTERFERENCE'][Math.floor(this.r() * 5)] });
        }
      }
    }

    // byten: i farten när pucken är på rätt planhalva, och vid avblåsningar
    for (const T of [0, 1]) {
      const sh = this.shift[T], mark = roles => { for (const p of this.players) if (p.team === T && roles.includes(p.role) && !p.box) p.wantChange = true; };
      if (this.phase === 'play') {
        sh.f += dt; sh.d += dt;
        const safe = pk.x * this.dir(T) > -3 && !this.players.some(p => p.team === T && p.changing);
        if (sh.f > 42 + T * 5 && safe) { sh.f = 0; mark(['LW', 'C', 'RW']); }
        else if (sh.d > 63 + T * 5 && safe) { sh.d = 0; mark(['LD', 'RD']); }
      } else if (this.phase === 'whistle' && this.phaseT >= 0 && this.phaseT < dt * 1.5) {
        if (sh.f > 20) { sh.f = 0; mark(['LW', 'C', 'RW']); }
        if (sh.d > 32) { sh.d = 0; mark(['LD', 'RD']); }
      }
    }

    // vem har pucken, vem jagar
    const own = pk.owner, mode = [0, 1].map(T => own ? (own.team === T ? 'off' : 'def') : 'loose');
    const chaser = [null, null];
    if (this.phase === 'play') for (const T of [0, 1]) {
      let bd = 1e9; const tx = own ? own.x + own.vx * 0.25 : pk.x + pk.vx * 0.35, tz = own ? own.z + own.vz * 0.25 : pk.z + pk.vz * 0.35;
      for (const p of this.skaters(T)) { if (p === own) continue; let dd = Math.hypot(p.x - tx, p.z - tz); if (pk.passTo === p) dd -= 100; if (own && own.team === T) dd = 1e9; if (dd < bd) { bd = dd; chaser[T] = p; } }
      this._cd = this._cd || [0, 0]; this._cd[T] = bd;
    }
    if (!own && this.phase === 'play') { for (const T of [0, 1]) mode[T] = (this._cd[T] <= this._cd[1 - T] + 1.5) ? 'off' : 'def'; }

    for (const p of this.players) {
      if (p.box) { this.stepBox(p, dt); continue; }
      p.cool = Math.max(0, p.cool - dt);
      if (p.wantChange && p !== pk.owner && this.phase !== 'goal') { p.wantChange = false; p.changing = true; p.changeT = 0; }
      if (p.changing) {
        const bd = p.team === 0 ? -1 : 1, bx = bd * (8 + BENCH_OFF[p.role]), bz = -(RW / 2 - 0.8);
        const swap = () => { p.li = (p.li + 1) % p.alts.length; [p.number, p.name] = p.alts[p.li]; p.hand = p.number % 3 === 0 ? -1 : 1; p.maxV = 7.6 + this.r() * 1.2; this.emit('change', { player: p }); };
        if (!(p.over >= 0)) {
          this.steer(p, bx, bz, p.maxV, null, dt); p.changeT += dt;
          const near = Math.hypot(p.x - bx, p.z - bz) < 0.9;
          if (near) { p.over = 0; p.ox = p.x; p.oz = p.z; p.vx = p.vz = 0; p.stop = -1; p.piv = -1; p.o = 1; p.startL = 0; }
          else if (p.changeT > 9) { swap(); p.changing = false; p.cool = 0.3; }          // kom aldrig fram: byt på stället
        } else {
          // bytet syns: över sargen in i båset (0,6 s), längs bänken medan nästa man reser sig (0,8 s), och han över sargen ut på isen
          const u0 = p.over; p.over += dt / 2.0; const u = p.over, zB = -(RW / 2 + 0.72), k8 = Math.min(1, dt * 8);
          // åkningen klingar av mjukt (inga ryck i posen) medan han tar sig över sargen
          p.speed = lerp(p.speed, 0, k8); p.vs = lerp(p.vs, 0, k8); p.effort = lerp(p.effort, 0, k8); p.brake = lerp(p.brake, 0, k8); p.start = lerp(p.start, 0, k8);
          p.roll = lerp(p.roll, 0, k8); p.turn = lerp(p.turn, 0, k8); p.accel = lerp(p.accel, 0, k8); p.spin = lerp(p.spin, 0, k8); p.rest = lerp(p.rest, 0, k8); p.cross = lerp(p.cross, 0, k8);
          if (u < 0.3) { const k = u / 0.3; p.z = lerp(p.oz, zB, smooth(0, 1, k)); p.y = 1.2 * Math.sin(Math.PI * k) + 0.22 * k; p.h += angDiff(Math.PI, p.h) * Math.min(1, dt * 6); p.crouch = lerp(p.crouch, 0.45, Math.min(1, dt * 8)); }
          else if (u < 0.7) { const k = (u - 0.3) / 0.4; p.z = zB; p.y = 0.22; p.x = p.ox - bd * 1.3 * smooth(0, 1, k); p.crouch = lerp(p.crouch, 0.8, Math.min(1, dt * 8)); if (u0 < 0.5 && u >= 0.5) swap(); if (u >= 0.5) p.h += angDiff(0, p.h) * Math.min(1, dt * 9); }
          else { const k = Math.min(1, (u - 0.7) / 0.3); p.h = 0; p.z = lerp(zB, bz + 0.25, smooth(0, 1, k)); p.y = 1.2 * Math.sin(Math.PI * k) + 0.22 * (1 - k); p.crouch = lerp(p.crouch, 0.3 * (1 - k), Math.min(1, dt * 8)); }
          if (u >= 1) { p.over = -1; p.y = 0; p.changing = false; p.cool = 0.3; }
        }
        continue;
      }
      let tx = p.x, tz = p.z, vmax = p.maxV, face = [pk.x, pk.z], opt = NOOPT;
      if (this.phase !== 'goal' && (p.cele > 0 || p.act >= 8)) { p.cele = p.cele < 0.006 ? 0 : lerp(p.cele, 0, 1 - Math.exp(-dt * 7)); if (p.cele === 0 && p.shoot < 0 && (p.act !== 11 || p.rest < 0.05)) p.act = 0; }
      const d = this.dir(p.team);
      if (p.goalie) {
        const gx = -GOAL_X * d, ddx = pk.x - gx, ddz = pk.z, l = Math.hypot(ddx, ddz) || 1;
        const out = this.phase === 'goal' ? 0.5 : 1.25;
        tx = gx + clamp(ddx / l * out, d > 0 ? 0.35 : -1.4, d > 0 ? 1.4 : -0.35); tz = clamp(ddz / l * out, -0.95, 0.95);
        face = [pk.x, pk.z];
        const threat = pk.shot && pk.shot.team !== p.team || (own && own.team !== p.team && l < 7);
        p.butterfly = lerp(p.butterfly, threat ? 1 : 0, 1 - Math.exp(-dt * (threat ? 9 : 3)));
        // i kroppens ram: fart i sidled, och var ett skott kommer att passera
        const ch = Math.cos(p.h), sh = Math.sin(p.h);
        p.gmove = lerp(p.gmove, clamp((p.vx * ch - p.vz * sh) / 1.5, -1, 1), 1 - Math.exp(-dt * 10));
        // var skottet passerar målvaktens plan: i sidled (reach, ±1 = 0,8 m) och på vilken höjd (reachY, m).
        // Posen för plock, stöt eller benskydd dit, och målvakten hasar samtidigt åt det hållet.
        let rc = 0, ry = p.reachY;
        if (pk.shot && pk.shot.team !== p.team && !pk.owner) {
          const rx = pk.x - p.x, rz = pk.z - p.z, bx = rx * ch - rz * sh, bz = rx * sh + rz * ch, vbx = pk.vx * ch - pk.vz * sh, vbz = pk.vx * sh + pk.vz * ch;
          if (vbz < -1 && bz > 0) {
            const tc = Math.max(0, (bz - 0.25) / -vbz), cross = bx + vbx * tc;
            rc = clamp(cross / 0.8, -1, 1); ry = clamp(pk.y + pk.vy * tc - 4.9 * tc * tc, 0.03, 1.3);
            const sl = clamp(cross, -0.5, 0.5) * 0.7; tx += ch * sl; tz -= sh * sl;
          }
        }
        p.reach += clamp(lerp(p.reach, rc, 1 - Math.exp(-dt * (rc ? 16 : 5))) - p.reach, -6 * dt, 6 * dt); p.reachY += clamp(lerp(p.reachY, ry, 1 - Math.exp(-dt * 16)) - p.reachY, -5 * dt, 5 * dt);       // jämn fart ut mot pucken, inget ryck i första bildrutan
      } else if (this.phase === 'faceoff') {
        // alla åker till sin plats och står still; centrarna går ner i tekningsställning, de andra i beredskap
        [tx, tz] = this.faceoffTarget(p); face = [this.spot[0], this.spot[1]]; vmax = Math.hypot(tx - p.x, tz - p.z) > 8 ? 6.8 : 5.5;
        const inPos = Math.hypot(p.x - tx, p.z - tz) < 0.5 && p.speed < 0.5;
        p.crouch = lerp(p.crouch, inPos ? (p.role === 'C' ? 1 : 0.45) : 0, 1 - Math.exp(-dt * 3));
      } else if (this.phase === 'goal') {
        const sc = this.scorer, T = this.phaseT;
        if (p.shoot < 0 && (p.cele < 0.006 || p.team !== sc.team)) p.act = p === sc ? (T > 5.0 ? 10 : 8) : p.team === sc.team ? (T > 5.0 ? 10 : 9) : 11;      // gesten byts bara när den förra tonat ut
        if (p.team === sc.team && T > 5.0) {
          // efter kramen: på led förbi det egna båset, handsken mot bänken
          const bd = p.team === 0 ? -1 : 1, k = p === sc ? 0 : 1 + (p.celeRank || 0);
          tx = bd * (2.5 + clamp(4 * (T - 5.0) - 1.5 * k, -4, 12)); tz = -(RW / 2 - 1.7); vmax = 4; face = [tx, -RW / 2 - 1];
          p.cele = lerp(p.cele, p.act === 10 ? 0.6 : 0, 1 - Math.exp(-dt * (p.act === 10 ? 3 : 8))); if (p.act === 10) p.aim = this.bearing(p, p.x, -RW / 2 - 1);
        } else if (p === sc) {
          // målskytten glider i en båge med armen i luften och bromsar sedan in så att de andra hinner fram
          const a = T * 0.7 + 0.5; tx = sc.celeX + Math.cos(a) * 2.2; tz = sc.celeZ + Math.sin(a) * 2.2;
          if (T < 1.8) { vmax = 4; opt = THROUGH; } else { vmax = 0.7; opt = CELE; }
          p.cele = lerp(p.cele, T < 4.6 ? 1 : 0, 1 - Math.exp(-dt * 6));
        }
        else if (p.team === sc.team) {
          // medspelarna kommer en i taget, var och en till sin plats i ringen runt målskytten
          const k = p.celeRank || 0, a = sc.h + [-1.4, -0.52, 0.52, 1.4][k % 4];
          if (T < 0.3 + 0.35 * k) { tx = p.x + p.vx; tz = p.z + p.vz; vmax = 3; opt = THROUGH; }
          else { tx = sc.x + sc.vx * 0.3 + Math.sin(a) * 0.95; tz = sc.z + sc.vz * 0.3 + Math.cos(a) * 0.95; vmax = 7.5; }
          p.cele = lerp(p.cele, T < 4.6 && Math.hypot(p.x - sc.x, p.z - sc.z) < 2.2 ? 0.75 : 0, 1 - Math.exp(-dt * 5)); face = [sc.x, sc.z];
        } else {
          // de som släppte in målet glider långsamt mot båset, med hängande huvuden
          const a = this.t * 0.25 + p.seed; tx = -d * (9 + (p.seed % 7)) + Math.cos(a) * 2.5; tz = -8 + (p.seed % 4) + Math.sin(a) * 1.5; vmax = 1.3 + (p.seed % 1) * 0.6; opt = { rest: 1, through: true, tau: 0.6 };
        }
      } else if (this.phase === 'whistle') {
        // avblåst: glid i en båge mot nästa tekningsplats, i lugn fart
        [tx, tz] = this.faceoffTarget(p, this.nextSpot || DOTS[0]); vmax = 1.1 + (p.seed % 1) * 0.9; opt = { rest: 1, tau: 0.6 };
      } else {
        p.crouch = lerp(p.crouch, 0, 1 - Math.exp(-dt * 8));
        if (p === own) {
          p.think -= dt;
          if (p.shoot < 0 && p.think <= 0) this.think(p);
          if (this.forced === p.team && p.shoot < 0) {
            // beställt mål: puckföraren går raka vägen in i skottläge och skjuter så fort han är där
            if (p.x * d > 7.5 && p.x * d < 22.5 && Math.abs(p.z) < 9.5) this.beginShot(p, 'goal');
            else { p.tx = d * (GOAL_X - 10); p.tz = clamp(p.z, -6, 6); p.think = Math.max(p.think, 0.25); }
          }
          tx = p.tx; tz = p.tz; vmax *= 0.93; opt = THROUGH; face = [GOAL_X * d, 0];
          if (p.shoot >= 0 && p.act <= 2) vmax *= 0.6;
        } else if (p === chaser[p.team]) {
          opt = THROUGH;
          if (own) {
            tx = own.x + own.vx * 0.2; tz = own.z + own.vz * 0.2;
            // pokcheck när puckföraren är inom räckhåll
            p.pokeT -= dt;
            if (p.pokeT <= 0 && p.shoot < 0 && p.cool <= 0 && own.team !== p.team && Math.hypot(pk.x - p.x, pk.z - p.z) < 2.3) { p.shoot = 0; p.act = 6; p.pokeT = 1.3 + (p.seed % 1) * 0.9; }
          }
          else if (pk.passTo === p) {
            const tt = clamp(Math.hypot(pk.x - p.x, pk.z - p.z) / (Math.hypot(pk.vx, pk.vz) + 1), 0, 0.6); tx = pk.x + pk.vx * tt; tz = pk.z + pk.vz * tt;
            if (p.shoot < 0 && Math.hypot(pk.x - p.x, pk.z - p.z) < 0.3 * Math.hypot(pk.vx, pk.vz) + 1.5) { p.shoot = 0; p.act = 5; p.aim = this.bearing(p, tx, tz); }        // visa bladet strax innan pucken kommer
          }
          else { const tt = clamp(Math.hypot(pk.x - p.x, pk.z - p.z) / 9, 0, 0.7); tx = pk.x + pk.vx * tt; tz = pk.z + pk.vz * tt; }
        } else {
          [tx, tz] = this.formation(p, mode[p.team]); if (Math.hypot(tx - p.x, tz - p.z) < 9) vmax *= 0.8;
          if (mode[p.team] === 'def' && (p.role === 'LD' || p.role === 'RD')) opt = BACK;        // backarna får backa hem med spelet framför sig
        }
      }
      this.steer(p, tx, tz, vmax, face, dt, opt);
    }
    this.separate(dt);

    // skottanimation → avfyrning
    for (const p of this.players) if (p.shoot >= 0) {
      const before = p.shoot, a = p.act >= 1 && p.act <= 7 ? p.act : 1, d = this.dir(p.team);
      if (a === 5 && pk.passTo === p && !pk.owner) p.shoot = Math.min(0.6, p.shoot + dt / ADUR[a]);       // mottagaren väntar in pucken
      else p.shoot += dt / ADUR[a];
      if (a <= 2) p.aim = this.bearing(p, GOAL_X * d, 0);
      else if (a <= 4) { if (p.passPlan) p.aim = this.bearing(p, p.passPlan.x, p.passPlan.z); }
      else if (a === 5) { if (pk.passTo === p && Math.hypot(pk.x - p.x, pk.z - p.z) > 1.2) p.aim += angDiff(this.bearing(p, p.gx ?? pk.x, p.gz ?? pk.z), p.aim) * (1 - Math.exp(-dt * 5)); }       // bladet visas där pucken väntas, inte efter puckens bäring
      else if (a === 6) { if (pk.owner !== p && Math.hypot(pk.x - p.x, pk.z - p.z) > 0.8) p.aim += angDiff(this.bearing(p, pk.x, pk.z), p.aim) * (p.shoot < 0.06 ? 1 : 1 - Math.exp(-dt * 12)); }       // följ pucken mjukt; nära kroppen säger bäringen inget
      if (before < AREL[a] && p.shoot >= AREL[a] && pk.owner === p) {
        if (a <= 2) this.fireShot(p); else if (p.passPlan) { const q = p.passPlan; p.passPlan = null; this.pass(p, q); }
      }
      if (p.shoot >= 1) { p.shoot = -1; p.act = 0; p.passPlan = null; if (a <= 4) { p.fol = 0; p.folA = a; } }
    }
    for (const p of this.players) if (p.fol >= 0) { p.fol += dt / FOLDUR[p.folA] ; if (p.fol >= 1) p.fol = -1; }

    // ── pucken ──
    if (this.phase === 'faceoff') this.stepFaceoff(dt);
    else if (pk.owner) {
      const p = pk.owner, fx = Math.sin(p.h), fz = Math.cos(p.h);
      pk.x = p.x + fx * 1.05 + fz * p.hand * 0.34; pk.z = p.z + fz * 1.05 - fx * p.hand * 0.34; pk.y = 0.02; pk.vx = p.vx; pk.vz = p.vz; p.carry = 1;
      if (this.phase === 'play') {
        const [opp, od] = this.nearestOpp(p, pk.x, pk.z);
        if (opp && od < 1.15 && opp.cool <= 0 && p.shoot < 0 && r() < dt * 1.5) {
          p.carry = 0; p.cool = 0.8; pk.owner = null; pk.last = p; pk.passTo = null;
          if (r() < 0.55) this.give(opp); else { pk.vx = (r() - 0.5) * 9; pk.vz = (r() - 0.5) * 9; pk.free = 0; }
          if (opp.shoot < 0) { opp.shoot = 0; opp.act = 6; opp.aim = this.bearing(opp, pk.x, pk.z); }
          this.emit('steal', { by: opp });
        }
      }
    } else this.stepPuck(dt);
    if (this.phase === 'goal' && this.phaseT > 20) this.startFaceoff(DOTS[0]);       // säkerhetsnät om ingen regi tar över
    if (this.phase === 'whistle' && this.phaseT > 2.6) this.startFaceoff(this.nextSpot || DOTS[0]);
    // offside: pucken går över anfallsblålinjen medan en medspelare redan är i zonen
    if (this.phase === 'play') {
      const T = pk.owner ? pk.owner.team : (pk.last && !pk.last.goalie ? pk.last.team : -1);
      if (T >= 0) {
        const d = this.dir(T), a0 = this.prevPx * d, a1 = pk.x * d;
        if (a0 < BLUE_X && a1 >= BLUE_X && this.skaters(T).some(q => q !== pk.owner && q.x * d > BLUE_X + 1.7)) this.blow('offside', [d * (BLUE_X - 1.5), pk.z >= 0 ? 7 : -7]);
      }
    }
    this.prevPx = pk.x;
    this.stepOfficials(dt);
    const f = this.phase === 'goal' && this.scorer ? this.scorer : pk;
    this.focus.x = f.x; this.focus.z = f.z;
  }

  blow(reason, spot) {
    const pk = this.puck; if (pk.owner) pk.owner.carry = 0;
    pk.owner = null; pk.vx = pk.vz = pk.vy = 0; pk.shot = null; pk.passTo = null; pk.icing = null;
    this.phase = 'whistle'; this.phaseT = 0; this.nextSpot = spot;
    if (reason === 'icing') this.signal(this.officials[pk.x > 0 ? 3 : 2], 4);
    if (reason === 'offside') this.signal(this.officials[spot[0] > 0 ? 3 : 2], 6, spot[0], spot[1]);
    this.emit('whistle', { reason });
  }
  stepBox(p, dt) {
    const bx = p.team === 0 ? -4.1 : 4.1;
    if (p.boxWalk) {
      this.steer(p, bx, RW / 2 - 0.9, 6, null, dt);
      if (Math.hypot(p.x - bx, p.z - (RW / 2 - 0.9)) < 0.9) { p.boxWalk = false; p.x = bx; p.z = RW / 2 + 1.2; p.h = Math.PI; p.vx = p.vz = 0; p.speed = 0; p.vs = 0; p.effort = 0; p.roll = 0; p.turn = 0; p.accel = 0; p.mdir = 0; p.brake = 0; p.stop = -1; p.piv = -1; p.o = 1; p.start = 0; p.startL = 0; p.hands = 1; p.sit = 1; }
    } else if (this.phase === 'play') {
      p.box -= dt;
      if (p.box <= 0) { p.box = 0; p.sit = 0; p.z = RW / 2 - 1.0; p.cool = 0.5; this.emit('penaltyOver', { player: p }); }
    }
  }
  give(p) { const pk = this.puck; if (pk.icing && Math.abs(pk.x) > 10) this.signal(this.officials[pk.x > 0 ? 3 : 2], 2); pk.icing = null; if (pk.owner && pk.owner !== p) pk.owner.carry = 0; if (pk.last && pk.last.team === p.team && pk.last !== p) this.lastPasser = pk.last; else if (!pk.last || pk.last.team !== p.team) this.lastPasser = null; pk.owner = p; pk.passTo = null; pk.shot = null; pk.free = 0; p.think = 0.3 + this.r() * 0.3; p.tx = p.x + Math.sin(p.h) * 5; p.tz = p.z + Math.cos(p.h) * 5; }

  stepFaceoff(dt) {
    const pk = this.puck, cs = this.players.filter(p => p.role === 'C');
    // pucken släpps först när alla står still på sina platser, båda centrarna har stått nere en sekund
    // och linjedomaren har hållit pucken framme en stund
    const set = cs.every(p => p.crouch > 0.95) && this.players.every(p => { if (p.goalie || p.box || p.changing) return true; const [tx, tz] = this.faceoffTarget(p); return Math.hypot(p.x - tx, p.z - tz) < 0.6 && p.speed < 0.3; });
    const lm = this.officials[2 + (this.spot[0] <= 0 ? 0 : 1)];
    this.setT = set ? (this.setT || 0) + dt : 0; this.lmT = lm.sig === 5 && lm.sigT >= 0.6 ? (this.lmT || 0) + dt : 0;
    if (!this.dropped && ((this.setT >= 1 && this.lmT >= 0.6) || this.phaseT > 14)) { this.dropped = true; this.dropT = this.phaseT; pk.hidden = false; pk.y = 1.0; pk.vy = 0; this.emit('drop'); }
    if (this.dropped) {
      pk.vy -= 9.8 * dt; pk.y = Math.max(0.02, pk.y + pk.vy * dt);
      if (pk.y <= 0.021 && this.phaseT - this.dropT > 0.35) {
        const w = this.r() < 0.55 ? 0 : 1, d = this.dir(w);
        const br = this.r() < 0.5 ? 'LD' : 'RD', back = this.players.find(p => p.team === w && p.role === br && !p.box) || this.skaters(w)[0];
        this.phase = 'play'; this.phaseT = 0;
        const c = cs.find(p => p.team === w); pk.last = c; this.lastPasser = null;
        pk.vx = (back.x - pk.x); pk.vz = (back.z - pk.z); const l = Math.hypot(pk.vx, pk.vz) || 1; pk.vx *= 9 / l; pk.vz *= 9 / l; pk.passTo = back; pk.free = 0;
        for (const p of this.players) p.cool = p.team === w ? 0 : 0.5;
        for (const p of cs) if (!p.box) { p.shoot = 0; p.act = 7; }                    // båda centrarna drar
        this.emit('faceoffWon', { team: w });
      }
    }
  }

  stepPuck(dt) {
    const pk = this.puck, r = this.r;
    const sp = Math.hypot(pk.vx, pk.vz);
    if (sp > 0) { const dec = Math.min(sp, (pk.y > 0.03 ? 0.3 : 1.6) * dt); pk.vx -= pk.vx / sp * dec; pk.vz -= pk.vz / sp * dec; }
    const ox = pk.x;
    pk.x += pk.vx * dt; pk.z += pk.vz * dt;
    if (pk.y > 0.02 || pk.vy > 0) { pk.vy -= 9.8 * dt; pk.y += pk.vy * dt; if (pk.y < 0.02) { pk.y = 0.02; pk.vy = pk.vy < -2 ? -pk.vy * 0.25 : 0; } }
    // mållinjen
    for (const sx of [-1, 1]) {
      const gx = sx * GOAL_X;
      if ((ox - gx) * sx < 0 && (pk.x - gx) * sx >= 0 && Math.abs(pk.z) < 0.9 && pk.y < 1.18) {
        const sh = pk.shot, defTeam = sx > 0 ? 1 : 0;
        if (sh && sh.outcome === 'goal' && sh.team !== defTeam && this.phase === 'play') return this.goal(sh, sx);
        // annars tar målvakten den
        const gl = this.goalieOf(defTeam);
        if (sh && Math.hypot(ox - gl.x, pk.z - gl.z) < 1.2) { pk.x = gx - sx * 0.06; return this.save(defTeam, false, true); }       // tagen vid stolpen, där målvakten står
        pk.x = gx - sx * 0.5; return this.save(defTeam);
      }
    }
    // icing: skickad från egen planhalva förbi motståndarnas mållinje utan att någon rört den
    if (pk.icing && this.phase === 'play') { const d = this.dir(pk.icing.team); if (pk.x * d > GOAL_X + 0.3) return this.blow('icing', [-d * 20, pk.z >= 0 ? 7 : -7]); }
    // målvakten räddar skott som är på väg in
    if (pk.shot && pk.shot.outcome === 'save') {
      // räddningen avgörs när pucken når målvaktens plan (en kvarts meter framför honom), inte en meter ut i luften
      const gl = this.goalieOf(1 - pk.shot.team), ch = Math.cos(gl.h), sh = Math.sin(gl.h);
      const rx = pk.x - gl.x, rz = pk.z - gl.z, bz = rx * sh + rz * ch, vbz = pk.vx * sh + pk.vz * ch;
      if (bz < 0.27 && Math.hypot(rx, rz) < 1.3) {
        if (vbz < -1) { const tb = clamp((0.25 - bz) / -vbz, 0, dt * 1.5); pk.x -= pk.vx * tb; pk.z -= pk.vz * tb; pk.y = Math.max(0.02, pk.y - pk.vy * tb); }      // tillbaka till planet om steget gick förbi
        return this.save(gl.team, false, true);
      }
    }
    // målburen som hinder (bakifrån och från sidan)
    for (const sx of [-1, 1]) {
      const lx = (pk.x - sx * GOAL_X) * sx;
      if (lx > 0.02 && lx < 1.12 && Math.abs(pk.z) < 0.98 && pk.y < 1.25) {
        if (Math.abs(pk.z) > 0.8 || lx > 0.95) { if (lx > 0.95 && Math.abs(pk.z) < 0.9) { pk.x = sx * (GOAL_X + 1.14); pk.vx = Math.abs(pk.vx) * 0.3 * sx; } else { pk.z = Math.sign(pk.z) * 1.0; pk.vz = -pk.vz * 0.3; } }
      }
    }
    // sargen
    const s = rinkSdf(pk.x, pk.z);
    if (s.d > -0.06) {
      pk.x -= s.nx * (s.d + 0.06); pk.z -= s.nz * (s.d + 0.06);
      const vn = pk.vx * s.nx + pk.vz * s.nz;
      if (vn > 0) { pk.vx -= s.nx * vn * 1.5; pk.vz -= s.nz * vn * 1.5; pk.vx *= 0.86; pk.vz *= 0.86; if (vn > 6) this.emit('boards', { v: vn }); if (pk.shot) pk.shot = null; }
    }
    if (this.phase !== 'play') return;
    // upplockning
    pk.free += dt;
    const spd = Math.hypot(pk.vx, pk.vz);
    let best = null, bd = 1e9;
    for (const p of this.players) {
      if (p.goalie || p.box || p.changing || p.cool > 0 || (p === pk.last && pk.free < 0.35)) continue;
      const fx = Math.sin(p.h), fz = Math.cos(p.h);
      const dd = Math.hypot(p.x + fx * 0.6 - pk.x, p.z + fz * 0.6 - pk.z);
      const reach = pk.passTo === p ? 1.35 : (pk.last && p.team !== pk.last.team && spd > 12 ? 0.75 : 1.1);
      if (dd < reach && dd < bd && pk.y < 0.5 && (spd < 24 || pk.passTo === p)) { bd = dd; best = p; }
    }
    if (best) { if (pk.shot) pk.shot = null; this.give(best); return; }
    // målvakten plockar lös puck nära målet
    for (const T of [0, 1]) { const gl = this.goalieOf(T); if (Math.hypot(pk.x - gl.x, pk.z - gl.z) < 0.9 && spd < 14 && (!pk.shot) && !(pk.last === gl && pk.free < 0.7)) return this.save(T, true); }
    if (pk.free > 5 && spd < 0.4) { let n = null, nd = 1e9; for (const p of this.players) if (!p.goalie && !p.box) { const dd = Math.hypot(p.x - pk.x, p.z - pk.z); if (dd < nd) { nd = dd; n = p; } } if (nd < 2.5) this.give(n); }
  }

  save(team, soft = false, there = false) {
    const pk = this.puck, r = this.r, gl = this.goalieOf(team), d = this.dir(team);
    const shot = pk.shot; pk.shot = null;
    if (shot) this.emit('save', { by: gl, shooter: shot.by });
    if (soft || r() < 0.16) {
      if (soft && r() < 0.96) {            // målvakten spelar ut till back
        const br = r() < 0.5 ? 'LD' : 'RD', back = this.players.find(p => p.team === team && p.role === br && !p.box) || this.skaters(team)[0];
        pk.x = gl.x + d * 0.6; pk.z = gl.z; pk.last = gl; pk.vx = back.x - pk.x; pk.vz = back.z - pk.z; const l = Math.hypot(pk.vx, pk.vz) || 1; pk.vx *= 10 / l; pk.vz *= 10 / l; pk.vy = 0; pk.y = 0.02; pk.passTo = back; pk.free = 0; return;
      }
      pk.vx = pk.vz = pk.vy = 0; if (!there) { pk.x = gl.x + d * 0.3; pk.z = gl.z; pk.y = 0.3; } pk.hidden = true;       // pucken försvinner i plocken eller under skydden där den träffade
      this.phase = 'whistle'; this.phaseT = 0; this.nextSpot = [-d * 20, (pk.z >= 0 ? 7 : -7)];
      this.emit('whistle', { reason: 'freeze' });
    } else {                               // retur
      const a = (r() - 0.5) * 2.2, sp = 5 + r() * 7;
      if (there) { pk.vy = r() * 1.5; }                       // returen går från där pucken träffade
      else { pk.x = gl.x + d * 0.5; pk.z = gl.z; pk.y = 0.05; pk.vy = r() * 2; }
      pk.vx = d * Math.cos(a) * sp; pk.vz = Math.sin(a) * sp; pk.last = gl; pk.free = 0; pk.passTo = null;
    }
  }
  goal(sh, sx) {
    const pk = this.puck;
    pk.vx = pk.vz = pk.vy = 0; pk.x = sx * (GOAL_X + 0.55); pk.y = 0.02; pk.shot = null; pk.owner = null;
    for (const p of this.players) if (p.team !== sh.team && p.box > 0 && !p.boxWalk) p.box = 0.01;       // mål i numerärt underläge släpper ut den utvisade
    if (this.forced === sh.team) this.forced = null;
    this.score[sh.team]++; this.phase = 'goal'; this.phaseT = 0; this.scorer = sh.by;
    this.signal(this.officials[1], 1, sx * GOAL_X, 0);
    this.skaters(sh.team).filter(p => p !== sh.by).sort((a, b) => Math.hypot(a.x - sh.by.x, a.z - sh.by.z) - Math.hypot(b.x - sh.by.x, b.z - sh.by.z)).forEach((p, k) => { p.celeRank = k; });
    sh.by.celeX = clamp(sh.by.x - sx * 3, -22, 22); sh.by.celeZ = clamp(sh.by.z + (sh.by.z > 0 ? -2 : 2), -9, 9);
    this.emit('goal', { team: sh.team, scorer: sh.by, assist: sh.assist, time: this.clock, period: this.period });
  }

  // Målvakten flyttar sig kort och snabbt i målgården och står alltid vänd mot pucken.
  steerGoalie(p, tx, tz, vmax, face, dt) {
    const dx = tx - p.x, dz = tz - p.z, dist = Math.hypot(dx, dz), osp = Math.hypot(p.vx, p.vz);
    const want = dist < 0.1 ? 0 : Math.min(vmax, dist * 2.2 + 0.3), wx = dist > 0 ? dx / dist * want : 0, wz = dist > 0 ? dz / dist * want : 0;
    let ax = (wx - p.vx) * 4.5, az = (wz - p.vz) * 4.5; const al = Math.hypot(ax, az);
    if (al > 9) { ax *= 9 / al; az *= 9 / al; }
    p.vx += ax * dt; p.vz += az * dt; p.x += p.vx * dt; p.z += p.vz * dt;
    const sp = p.speed = Math.hypot(p.vx, p.vz); p.vs = lerp(p.vs, sp, 1 - Math.exp(-dt / 0.3));
    if (face) p.h += clamp(angDiff(Math.atan2(face[0] - p.x, face[1] - p.z), p.h) * 6, -3, 3) * dt;
    if (sp > 0.3) { p.mdir += angDiff(angDiff(Math.atan2(p.vx, p.vz), p.h), p.mdir) * (1 - Math.exp(-dt / 0.1)); if (p.mdir > Math.PI) p.mdir -= TAU; else if (p.mdir < -Math.PI) p.mdir += TAU; }
    p.accel = lerp(p.accel, dt > 1e-5 ? clamp((sp - osp) / dt, -14, 14) : 0, 1 - Math.exp(-dt / 0.12));
    const pk = this.puck; p.look = lerp(p.look, clamp(angDiff(Math.atan2(pk.x - p.x, pk.z - p.z), p.h), -1, 1), 1 - Math.exp(-dt * 6));
  }

  // Åkaren rör sig som en skridskoåkare, inte som en servo. Han åker dit kroppen pekar (eller rakt baklänges),
  // tar fart med benen – mest från stillastående, nästan inget i toppfart – glider med lite friktion, bromsar mjukt
  // eller gör ett låst tvärstopp, och svänger aldrig snävare än 6,5 m/s² i sidled.
  // o: { through: åk igenom målpunkten utan att bromsa in, tau: målpunktens utjämning, back: får backa, rest: vila }
  steer(p, tx, tz, vmax, face, dt, o = NOOPT) {
    if (p.goalie) return this.steerGoalie(p, tx, tz, vmax, face, dt);
    const pk = this.puck, ok = dt > 1e-5, ovx = p.vx, ovz = p.vz, sp0 = Math.hypot(ovx, ovz), top = p.maxV * 1.12;
    // målpunkten utjämnas, så att formationens små ryck inte blir acceleration
    if (p.gx === undefined || Math.hypot(tx - p.gx, tz - p.gz) > 8) { p.gx = tx; p.gz = tz; }
    const kt = 1 - Math.exp(-dt / (o.tau || 0.3)); p.gx += (tx - p.gx) * kt; p.gz += (tz - p.gz) * kt;
    const dx = p.gx - p.x, dz = p.gz - p.z, dist = Math.hypot(dx, dz);
    // färdriktningen: dit farten pekar, eller dit kroppen pekar när man står still
    let th = sp0 > 0.3 ? Math.atan2(ovx, ovz) : (p.o < 0 ? p.h + Math.PI : p.h);
    const dth = dist > 0.25 ? angDiff(Math.atan2(dx, dz), th) : 0, adth = Math.abs(dth);
    let a = 0, e = 0, om = 0, want = 0;
    p.stopCd = Math.max(0, p.stopCd - dt); p.pivCd = Math.max(0, p.pivCd - dt);
    // tvärstopp: en låst handling med egen klocka, när man annars skulle åka långt förbi eller måste vända helt om
    if (p.stop < 0 && sp0 > 3.5 && p.stopCd <= 0 && p.shoot < 0 && p.o > 0 && p.piv < 0 && this.phase !== 'goal'
      && ((!o.through && sp0 * sp0 / 5 > dist + 1.5) || (adth > 2.3 && dist < 14 && dist > 1.5))) {
      p.stop = 0; p.stopDur = sp0 / 7.5 + 0.15; p.side = adth > 0.5 ? (dth > 0 ? 1 : -1) : p.hand; p.stopCd = 4.5 + (p.seed % 4);
    }
    // framme: nära målpunkten i låg fart tar man små steg rakt dit, åt vilket håll som helst, och blir stående
    const settle = !o.through && p.stop < 0 && dist < 1.3 && sp0 < 2;
    if (p.stop >= 0) { p.stop += dt / p.stopDur; a = -7.5; if (p.stop >= 1) p.stop = -1; }
    else if (settle) {
      const vt = dist < 0.12 ? 0 : Math.min(1.3, dist * 2.2), ux = dist > 1e-3 ? dx / dist : 0, uz = dist > 1e-3 ? dz / dist : 0;
      let ax = (ux * vt - ovx) * 6, az = (uz * vt - ovz) * 6; const al = Math.hypot(ax, az); if (al > 3.5) { ax *= 3.5 / al; az *= 3.5 / al; }
      p.vx = ovx + ax * dt; p.vz = ovz + az * dt; e = vt > 0.3 ? 0.4 : 0; p.push = 0; p.startL = 0;       // små förflyttningar tas med steg
    } else {
      // sväng: högst 6,5 m/s² i sidled och högst 4 rad/s (2,5 i krypfart)
      om = clamp(dth * 2.5, -1, 1) * Math.min((3.8 + 2.7 * smooth(0.5, 1.5, adth)) / Math.max(sp0, 1.5), sp0 < 1 ? 2.5 : 4);       // mjuka bågar; full kantgrepp bara i tvära svängar
      // önskad fart: sakta in mot målpunkten, och aldrig fortare än svängen dit tillåter
      want = o.through ? vmax : Math.min(vmax, Math.sqrt(4 * Math.max(dist - 0.25, 0)));
      if (dist < 0.3) want = 0;
      else if (adth > 0.25) want = Math.min(want, Math.max(1.5, Math.sqrt(6.5 * dist / (2 * Math.sin(Math.min(adth, Math.PI / 2))))));
      if (p.o < 0) want = Math.min(want, 0.8 * p.maxV, 6.5);
      if (sp0 < 1.3 && adth > 1.2 && dist > 0.6) want = Math.max(Math.min(want, 1.6), 1.3);      // målet bakom ryggen: åk i en snäv båge i stället för att snurra på stället
      const drag = 0.25 + 0.012 * sp0 * sp0, amax = Math.max(0, Math.min(6.5, (top - sp0) / 1.2)), def = want - sp0;
      // benarbetet: full kraft när farten ska upp, annars några skär och sedan glid tills farten sjunkit en bit
      let ft = 0;
      if (def > 1.2 || (sp0 < 1.2 && def > 0.4)) { p.push = 1; ft = o.through || def > 2.5 ? 1 : clamp(def / 2.5, 0.45, 1); e = 0.4 + 0.6 * ft; }       // full kraft bara när det är långt upp till önskad fart
      else if (def > -0.05) {
        if (!p.push && def > p.glideDrop) p.push = 1;
        else if (p.push && def < 0.05) { p.push = 0; p.glideDrop = 0.65 + ((p.seed * 7.3 + this.t * 0.37) % 1) * 0.6; }
        if (p.push) { ft = clamp(drag / Math.max(amax, 0.3) + 0.2, 0.3, 1); e = 0.45 + 0.55 * ft; }
      } else p.push = 0;
      a = ft * amax - drag;
      if (def < -0.3) a = -clamp(-def * 2.5, drag, 2.5);                          // mjuk inbromsning, utan tvärstopp
      if (sp0 < 2 && ft >= 0.9 && want > 3) p.startL = 1; else if (sp0 > 4.5 || ft < 0.45) p.startL = 0;
    }
    if (!settle || p.stop >= 0) { const spn = Math.max(0, sp0 + a * dt); th += om * dt; p.vx = Math.sin(th) * spn; p.vz = Math.cos(th) * spn; }
    p.x += p.vx * dt; p.z += p.vz * dt;
    // håll dig innanför sargen, utanför målburarna och – om du inte är målvakt – utanför målgården
    const s = rinkSdf(p.x, p.z);
    { const vn = p.vx * s.nx + p.vz * s.nz; if (vn > 0 && s.d > -2.6) { const k = vn * smooth(-2.6, -0.6, s.d) * Math.min(1, dt * 9); p.vx -= s.nx * k; p.vz -= s.nz * k; } }
    if (s.d > -0.55) { p.x -= s.nx * (s.d + 0.55); p.z -= s.nz * (s.d + 0.55); const vn = p.vx * s.nx + p.vz * s.nz; if (vn > 0) { p.vx -= s.nx * vn; p.vz -= s.nz * vn; } }
    for (const sx of [-1, 1]) {
      const lx = (p.x - sx * GOAL_X) * sx; if (lx > -0.5 && lx < 1.5 && Math.abs(p.z) < 1.4) { if (lx < 0.2) p.x = sx * (GOAL_X - 0.5); else p.z = Math.sign(p.z || 1) * 1.4; }
      const cx = p.x - sx * GOAL_X, cd = Math.hypot(cx, p.z);
      if (cx * sx < 0 && cd < 3.0 && cd > 1e-3) {
        // målgården: farten in mot den bromsas mjukt redan en meter utanför, så att ingen tvärnitar i kanten
        const vn = (p.vx * cx + p.vz * p.z) / cd; if (vn < 0) { const k = vn * smooth(3.0, 1.9, cd) * Math.min(1, dt * 9); p.vx -= cx / cd * k; p.vz -= p.z / cd * k; }
        if (cd < 1.9) { const k = (1.9 - cd) * Math.min(1, dt * 8); p.x += cx / cd * k; p.z += p.z / cd * k; }
      }
    }
    const sp = p.speed = Math.hypot(p.vx, p.vz);
    // framåt eller baklänges: den som får backa gör det när spelet han bevakar ligger bakom färdriktningen
    let wantO = 1;
    if (o.back && face) { const fx = face[0] - p.x, fz = face[1] - p.z, fd = Math.hypot(fx, fz) || 1; wantO = (Math.sin(th) * fx + Math.cos(th) * fz) / fd < (p.o < 0 ? -0.1 : -0.55) && fd < 25 && sp < 0.78 * Math.min(p.maxV, 8) ? -1 : 1; }
    if (wantO !== p.o && p.piv < 0) { if (sp < 0.8) p.o = wantO; else if (p.pivCd <= 0 && p.stop < 0) { p.piv = 0; p.o = wantO; p.pivCd = 1.5; } }      // vändning i farten: en låst halv sekund
    if (p.piv >= 0) { p.piv += dt / 0.5; if (p.piv >= 1) p.piv = -1; }
    // kroppens riktning följer färden; stillastående vänder man sig dit man ska, eller mot spelet
    let hT = p.h;
    if (settle && p.stop < 0) { if (face) hT = Math.atan2(face[0] - p.x, face[1] - p.z); }
    else if (sp > 0.3) hT = Math.atan2(p.vx, p.vz) + (p.o < 0 ? Math.PI : 0);
    else if (dist > 0.3 && want > 0) hT = Math.atan2(dx, dz) + (p.o < 0 ? Math.PI : 0);
    else if (face) hT = Math.atan2(face[0] - p.x, face[1] - p.z);
    if (p.shoot >= 0 && p.act <= 2 && sp > 0.3) hT += clamp(angDiff(Math.atan2(GOAL_X * this.dir(p.team) - p.x, -p.z), hT), -0.9, 0.9);      // skytten öppnar kroppen mot målet
    const hcap = p.piv >= 0 ? 7.5 : sp < 1 ? 1.4 : 4, dh = clamp(angDiff(hT, p.h) * 8, -hcap, hcap) * dt;
    p.h += dh;

    // ── posens tillstånd ──
    p.vs = lerp(p.vs, sp, 1 - Math.exp(-dt / 0.3));
    if (p.effort < 0.02 && e > 0) p.phase = (Math.round(p.phase / Math.PI - 0.6) + 0.6) * Math.PI;      // ur glidet börjar man alltid med ett frånskjut på ena benet medan det andra kommer fram
    { const e1 = lerp(p.effort, e, 1 - Math.exp(-dt / (p.startL && e > p.effort ? 0.08 : 0.12))); p.effort += clamp(e1 - p.effort, -3.2 * dt, 4.5 * dt); }      // högst 4,5 per sekund: benen hinner med när frånskjuten börjar
    p.start = lerp(p.start, p.startL, 1 - Math.exp(-dt / (p.startL ? 0.1 : 0.5)));
    p.brake = p.stop >= 0 ? smooth(0, 0.2, p.stop) * (1 - smooth(0.8, 1, p.stop)) : 0;
    // färdriktning relativt kroppen, banans svängfart och fartändringen längs banan (utjämnade)
    // i låg fart vrids färdriktningen in långsamt, annars rycker benen
    if (sp > 0.6) { p.mdir += angDiff(angDiff(Math.atan2(p.vx, p.vz), p.h), p.mdir) * (1 - Math.exp(-dt / lerp(0.45, 0.1, smooth(0.6, 1.6, sp)))); if (p.mdir > Math.PI) p.mdir -= TAU; else if (p.mdir < -Math.PI) p.mdir += TAU; }
    const tlim = Math.min(4, 6.6 / Math.max(sp0, 1.5));           // knuffar och sargstudsar ska inte ge lutning: högst vad isen ger
    p.turn = lerp(p.turn, ok && sp0 > 0.3 ? clamp((ovz * (p.vx - ovx) - ovx * (p.vz - ovz)) / dt / Math.max(sp0 * sp0, 1), -tlim, tlim) : 0, 1 - Math.exp(-dt / 0.25));
    p.accel = lerp(p.accel, ok ? clamp((sp - sp0) / dt, -14, 14) : 0, 1 - Math.exp(-dt / 0.12));
    { const tl = 6.6 / Math.max(sp, 1.5); p.turn = clamp(p.turn, -tl, tl); }
    p.roll = lerp(p.roll, clamp(Math.atan(sp * p.turn / 9.81), -0.6, 0.6), 1 - Math.exp(-dt / 0.1));      // lutningen som håller svängen
    p.cross = lerp(p.cross, Math.sign(p.turn) * smooth(0.6, 1.1, Math.abs(p.turn)) * smooth(0.3, 0.5, p.effort) * smooth(2.5, 3.5, sp), 1 - Math.exp(-dt / 0.2));     // översteg i kraftfulla svängar
    p.spin = lerp(p.spin, ok && sp < 1 ? dh / dt : 0, 1 - Math.exp(-dt / 0.15));                         // vridning på stället: små steg
    // skär per sekund: snabba korta steg i starten, 2,1 i marschfart, lite fler i toppfart, lugnare baklänges, inga i glid
    const f = lerp(2.1 + 1.6 * p.start + 0.5 * smooth(6, 9, sp), 1.9, smooth(1.3, 2.2, Math.abs(p.mdir)));
    p.phase = (p.phase + dt * Math.PI * f * smooth(0.1, 0.35, p.effort)) % (TAU * 16);
    // hållningens grundtal ändras i mänsklig takt
    p.rest = lerp(p.rest, o.rest ? 1 : 0, 1 - Math.exp(-dt / 0.6));
    posture(p, !!p.official, restKind(p.number, !!p.official), PT);
    p.pflex += clamp(PT.flex - p.pflex, -120 * dt, 120 * dt); p.plean += clamp(PT.lean - p.plean, -70 * dt, 70 * dt);
    // två händer på klubban i och nära spelet. En hand först efter en sekunds hårt åkande långt från pucken,
    // och minst en och en halv sekund mellan bytena.
    const dpk = Math.hypot(pk.x - p.x, pk.z - p.z), must = p.carry || p.shoot >= 0 || pk.passTo === p, two = must || this.phase === 'faceoff' || dpk < 6 || p.effort < 0.4;
    p.oneT = p.effort > 0.68 && dpk > 8.5 && !two ? p.oneT + dt : 0; p.gripT += dt;
    if (p.grip2 && p.oneT > 0.9 && p.gripT > 2.4) { p.grip2 = 0; p.gripT = 0; }
    else if (!p.grip2 && two && (must || p.gripT > 1.5)) { p.grip2 = 1; p.gripT = 0; }
    p.hands += clamp(lerp(p.hands, p.official || p.cele > 0.3 ? 0 : p.grip2, 1 - Math.exp(-dt / 0.1)) - p.hands, -4.5 * dt, 4.5 * dt);       // greppbytet tar en dryg kvarts sekund
    if (p.celeP !== undefined) p.cele = p.celeP + clamp(p.cele - p.celeP, -3.5 * dt, 3.5 * dt); p.celeP = p.cele;                            // gesten tonar in och ut i jämn takt
    { const c1 = lerp(p.cw, p.carry ? 1 : 0, 1 - Math.exp(-dt * 14)); p.cw += clamp(c1 - p.cw, -6 * dt, 6 * dt); }      // högst 6 per sekund: klubban byter grepp utan ryck
    // blicken och bröstet vänds mot det man bevakar; skridskorna gör det inte
    const rel = face ? angDiff(Math.atan2(face[0] - p.x, face[1] - p.z), p.h) : 0;
    p.look = lerp(p.look, clamp(rel, -1.3, 1.3) * (p.carry ? 0.2 : 1), 1 - Math.exp(-dt / 0.3));
    p.chestTo = lerp(p.chestTo, clamp(rel * 0.6, -1.05, 1.05) * (p.carry || p.o < 0 ? 0.3 : 1), 1 - Math.exp(-dt / 0.25));
  }
  // Åkare som kommer för nära varandra knuffas isär och byter lite fart längs kontaktlinjen.
  separate(dt = 1 / 60) {
    const a = this.all;
    for (let i = 0; i < a.length; i++) for (let j = i + 1; j < a.length; j++) {
      const p = a[i], q = a[j]; if (p.sit || q.sit || p.y > 0.1 || q.y > 0.1) continue;
      // domare väjer för spelare (bara domaren flyttas), utom linjedomaren som står vid tekningspunkten
      const yp = p.official && !q.official && !p.dropping, yq = q.official && !p.official && !q.dropping, fo = this.phase === 'faceoff';
      const dx = q.x - p.x, dz = q.z - p.z, d = Math.hypot(dx, dz), min = (this.phase === 'goal' && p.team === q.team) ? 0.8 : (yp || yq) && !fo ? 1.45 : 1.05;
      if (d < min && d > 1e-4) {
        const k = (min - d) / d * 0.5 * Math.min(1, dt * 14), nx = dx / d, nz = dz / d;
        const mp = p.goalie || yq ? 0 : yp ? 2 : 1, mq = q.goalie || yp ? 0 : yq ? 2 : 1;
        p.x -= dx * k * mp; p.z -= dz * k * mp; q.x += dx * k * mq; q.z += dz * k * mq;
        const vn = (q.vx - p.vx) * nx + (q.vz - p.vz) * nz;               // närmar de sig varandra?
        if (vn < 0) { const im = 0.5 * vn * Math.min(1, dt * 7), kp = Math.min(mp, 1), kq = Math.min(mq, 1); p.vx += nx * im * kp; p.vz += nz * im * kp; q.vx -= nx * im * kq; q.vz -= nz * im * kq; }      // farten mot varandra dämpas på en dryg tiondel, inte i ett ryck
      }
    }
  }
  stepOfficials(dt) {
    const pk = this.puck, o = this.officials, fo = this.phase === 'faceoff';
    const px = this.focus.x, pz = this.focus.z;
    // huvuddomare: en följer spelet bakifrån, en djupt i anfallszonen. Båda håller sig ut mot sargen på andra
    // sidan om pucken; den bakre stannar vid blålinjen när spelet går in i zonen (aldrig mitt i slottet).
    // Var domare håller sin sida av isen hela tiden (den bakre på kamerasidan, den djupa på andra sidan) –
    // annars korsar de isen genom spelet varje gång pucken passerar mitten.
    const zone = px > 0 ? 1 : -1, trail = Math.min(Math.abs(px) - 7, BLUE_X + 2.5);
    let t = [[zone * trail, 12.6], [zone * 22.5, -12.0]];
    // linjedomare: vid blålinjerna längs sargen på kamerasidan
    let l = [[-BLUE_X - 0.6 + clamp(px + 8, -6, 0) * 0.3, 13.6], [BLUE_X + 0.6 + clamp(px - 8, 0, 6) * 0.3, 13.6]];
    if (fo) {
      const [sx, sz] = this.spot; const k = sx <= 0 ? 0 : 1;
      l[k] = [sx, sz + (this.dropped ? 2.4 : 0.85)];
      const s = sx > 0 ? 1 : sx < 0 ? -1 : -1;
      t = [[sx - s * 9, 12.6], [clamp(sx + s * 5, -24, 24), -12.0]];          // samma sidor som i spelet
    }
    const kd = fo ? 2 + (this.spot[0] <= 0 ? 0 : 1) : -1;                 // linjedomaren som släpper pucken
    [...t, ...l].forEach(([tx, tz], i) => {
      const p = o[i];
      if (i !== kd) {
        // väj i god tid: målet skjuts bort från spelare som är på väg in i domarens bana (2,5 m framförhållning)
        let ax = 0, az = 0;
        for (const q of this.players) {
          if (q.sit) continue;
          const dx = p.x + p.vx * 0.4 - q.x - q.vx * 0.4, dz = p.z + p.vz * 0.4 - q.z - q.vz * 0.4, d = Math.hypot(dx, dz);
          if (d < 2.5 && d > 1e-3) { const k = (2.5 - d) / d * 1.4; ax += dx * k; az += dz * k; }
        }
        tx += clamp(ax, -3, 3); tz += clamp(az, -3, 3);
      }
      // platsen ska ligga innanför sargen (även i hörnen) och utanför målgårdarna, annars åker domaren in i dem och tvärbromsas
      tx = clamp(tx, -28, 28); tz = clamp(tz, -13.8, 13.8);
      { const sd = rinkSdf(tx, tz); if (sd.d > -1.5) { tx -= sd.nx * (sd.d + 1.5); tz -= sd.nz * (sd.d + 1.5); } }
      if (i !== kd) for (const sx of [-1, 1]) { const cx = tx - sx * GOAL_X, cd = Math.hypot(cx, tz); if (cd < 3.4) { const k = 3.4 / Math.max(cd, 0.1); tx = sx * GOAL_X + cx * k; tz = tz * k; if ((tx - sx * GOAL_X) * sx > -0.5) tx = sx * (GOAL_X - 0.5); } }
      this.steer(p, clamp(tx, -28, 28), clamp(tz, -13.8, 13.8), p.maxV, [fo ? this.spot[0] : pk.x, fo ? this.spot[1] : pk.z], dt, this.phase === 'play' ? BACK : OFFREST);
      p.dropping = i === kd && !this.dropped && Math.hypot(p.x - tx, p.z - tz) < 0.5;
      // tecken: nedsläppet väntar halvvägs tills pucken släpps, de andra löper klockan ut
      if (p.dropping && p.sig !== 5) this.signal(p, 5);
      if (p.sig === 5) { p.sigT = i === kd && !this.dropped ? Math.min(0.6, p.sigT + dt / 0.5) : p.sigT + dt / 0.9; }
      else if (p.sig) { p.sigT += dt / SIGDUR[p.sig]; if (p.sig === 1 || p.sig === 6) p.aim = this.bearing(p, p.sigX, p.sigZ); }
      if (p.sigT >= 1) { p.sig = 0; p.sigT = 0; if (p.sigNext) { const n = p.sigNext; p.sigNext = null; this.signal(p, n[0], n[1], n[2]); } }
    });
  }
}
