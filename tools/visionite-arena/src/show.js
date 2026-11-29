// Sändningen: spelarna på isen, kameror, bildregi, repriser, grafik, arenans reaktioner och ljud.
import * as THREE from 'three';
import { Game } from './game.js';
import { Skater, buildBenches, characterLight } from './players.js';
import { GOAL_X, RW, RL, clamp, lerp, smooth } from './geo.js';
import { HW, HL, roofY } from './stands.js';
import { assets } from './textures.js';
import { Sound } from './sound.js';

const FIELDS = ['x', 'z', 'h', 'speed', 'phase', 'effort', 'roll', 'crouch', 'carry', 'shoot', 'cele', 'butterfly', 'look', 'sit',
  'mdir', 'turn', 'accel', 'brake', 'side', 'cross', 'start', 'vs', 'pflex', 'plean', 'rest', 'chestTo', 'spin', 'hands', 'cw', 'act', 'aim', 'sig', 'sigT', 'gmove', 'reach', 'reachY', 'y', 'fol', 'folA'];
const NF = FIELDS.length;
// Så blandas fälten mellan två sparade bildrutor i reprisen: 0 = rakt av, 1 = vinkel (hoppar över varvgränsen),
// 2 = steg (handling, tecken: blandas aldrig), 3 = klocka (blandas bara medan den går framåt).
const MIX = FIELDS.map(f => ['h', 'phase', 'mdir', 'aim'].includes(f) ? 1 : ['act', 'sig', 'sit', 'side', 'folA'].includes(f) ? 2 : ['shoot', 'sigT', 'fol'].includes(f) ? 3 : 0);
const ENV_K = 2.0;      // figurernas miljöljus (hallens tak och läktare)
const $ = id => document.getElementById(id);
const fmt = s => { s = Math.ceil(s); return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0'); };

export async function startShow(world) {
  const { scene, camera, lights } = world;
  const game = new Game();
  characterLight(world.env || null, ENV_K);
  buildBenches(scene);

  // ── spelare ──
  const skaters = game.all.map(p => {
    const key = p.team === 0 ? 'home' : p.team === 1 ? 'away' : 'ref';
    const s = new Skater(key, p.number, p.name, { goalie: p.goalie, hand: p.hand, noStick: !!p.official, upright: !!p.official, armband: p.official === 'ref', size: 0.97 + (p.seed % 7) / 100 });
    scene.add(s.root); return s;
  });
  const puck = new THREE.Mesh(new THREE.CylinderGeometry(0.038, 0.038, 0.0254, 16), new THREE.MeshStandardMaterial({ color: 0x0b0b0b, roughness: 0.6 }));
  puck.castShadow = true; scene.add(puck);
  const tmp = new THREE.Vector3(), st = {};
  const pkv = { owner: null, k: 1, from: new THREE.Vector3(), off: new THREE.Vector3() };       // mjuk övergång när pucken tas emot eller tappas
  // kontaktskuggor: en mjuk fläck under kroppen (förskjuten bort från huvudljuset) och en mörk kant under varje skridsko
  const blobTex = (() => { const c = document.createElement('canvas'); c.width = c.height = 64; const g = c.getContext('2d'); const gr = g.createRadialGradient(32, 32, 2, 32, 32, 32); gr.addColorStop(0, 'rgba(0,0,0,1)'); gr.addColorStop(0.5, 'rgba(0,0,0,0.45)'); gr.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = gr; g.fillRect(0, 0, 64, 64); return new THREE.CanvasTexture(c); })();
  const blobs = new THREE.InstancedMesh(new THREE.PlaneGeometry(1.2, 1.2).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ map: blobTex, transparent: true, depthWrite: false, opacity: 0.45 }), game.all.length);
  const feet = new THREE.InstancedMesh(new THREE.PlaneGeometry(0.26, 0.52).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ map: blobTex, transparent: true, depthWrite: false, opacity: 0.7 }), game.all.length * 2);
  blobs.renderOrder = 1; blobs.frustumCulled = false; scene.add(blobs); feet.renderOrder = 1; feet.frustumCulled = false; scene.add(feet);
  (world.reflectHide || (world.reflectHide = [])).push(blobs, feet);          // skuggfläckarna ska inte ritas en gång till i isens spegling
  const bm = new THREE.Matrix4(), bq = new THREE.Quaternion(), bs = new THREE.Vector3(), UPY = new THREE.Vector3(0, 1, 0);
  const kd = Math.hypot(lights.key.position.x, lights.key.position.z) || 1, kx = -lights.key.position.x / kd * 0.25, kz = -lights.key.position.z / kd * 0.25;
  const placeBlobs = () => {
    skaters.forEach((s, i) => {
      const r = s.root.position, K = s.K, h = s.root.rotation.y, sit = (game.all[i].sit ? 0 : 1) * (1 - smooth(0.03, 0.3, r.y));        // sittande och den som är i luften över sargen har ingen skugga på isen
      bm.compose(tmp.set(r.x + kx, 0.008, r.z + kz), bq.identity(), bs.set(sit, 1, sit)); blobs.setMatrixAt(i, bm);
      for (let f = 0; f < 2; f++) {
        const F = K.foot[f], k = sit * (1 - smooth(0.015, 0.09, F.y));            // en lyft skridsko släpper isen
        s._world(tmp.copy(F)); tmp.y = 0.009;
        bm.compose(tmp, bq.setFromAxisAngle(UPY, h + K.yaw[f]), bs.set(k, 1, k)); feet.setMatrixAt(i * 2 + f, bm);
      }
    });
    blobs.instanceMatrix.needsUpdate = true; feet.instanceMatrix.needsUpdate = true;
  };

  // ── ljuspölar på isen för målshowen ──
  const pools = [];
  const poolTex = (() => { const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d'); const gr = g.createRadialGradient(64, 64, 6, 64, 64, 64); gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.7, 'rgba(255,255,255,0.85)'); gr.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = gr; g.fillRect(0, 0, 128, 128); return new THREE.CanvasTexture(c); })();
  for (let i = 0; i < 10; i++) {
    const m = new THREE.Mesh(new THREE.CircleGeometry(2.4, 32), new THREE.MeshBasicMaterial({ map: poolTex, color: i % 3 === 2 ? 0x20e070 : 0xffd000, transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false }));
    m.rotation.x = -Math.PI / 2; m.position.y = 0.012; m.renderOrder = 2; scene.add(m); pools.push(m);
  }
  // två följespottar från trossen som plockar ut målskytten när hallen släcks
  const spots = [-1, 1].map(s => { const sp = new THREE.SpotLight(0xfff4dc, 0, 60, 0.14, 0.5, 0); sp.position.set(s * 13, 13.2, s * 9); scene.add(sp); scene.add(sp.target); return sp; });
  // ljuskäglor från trossen
  const beams = [];
  const beamGeo = new THREE.CylinderGeometry(0.12, 2.3, 13.6, 20, 1, true); beamGeo.translate(0, -6.8, 0);
  for (let i = 0; i < 10; i++) {
    const m = new THREE.Mesh(beamGeo, new THREE.MeshBasicMaterial({ color: i % 3 === 2 ? 0x30ff90 : 0xffd000, transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, toneMapped: false }));
    m.position.set(-8 + (i % 5) * 4, 13.4, i < 5 ? -6 : 6); m.renderOrder = 7; scene.add(m); beams.push(m);
  }

  // ── grafik ──
  const el = { sH: $('sH'), sA: $('sA'), per: $('per'), clk: $('clk'), lower: $('lower'), lowBig: $('lowBig'), lowSmall: $('lowSmall'), replay: $('replay'), wipe: $('wipe'), pp: $('pp'), cams: $('cams'), ui: $('ui') };
  if (assets.saik) { const c = document.createElement('canvas'); c.width = c.height = 96; c.getContext('2d').drawImage(assets.saik, 0, 0, 96, 96); $('saik').appendChild(c); }
  let lowerT = 0;
  const lowerThird = (big, small, away = false, dur = 6) => { el.lowBig.textContent = big; el.lowSmall.textContent = small; el.lower.classList.toggle('away', away); el.lower.classList.add('on'); lowerT = dur; };
  const wipe = () => { el.wipe.classList.remove('go'); void el.wipe.offsetWidth; el.wipe.classList.add('go'); };

  // ── kameror ──
  const plat = world.arena.camPlatform;
  const MAIN = [0, plat.y + 2.25, plat.z - 0.75];
  const camDefs = {
    main: { name: 'Huvud', f: (F) => ({ p: MAIN, q: [F.x * 0.86, 0.6, F.z * 0.38 - 1.6], fov: 32 + Math.max(0, F.z) * 0.45, k: 2.8 }) },
    tight: { name: 'Närbild', f: (F) => ({ p: [MAIN[0] - 9, MAIN[1] - 0.3, MAIN[2]], q: [F.x, 1.0, F.z], fov: 9.5 + Math.max(0, F.z + 6) * 0.22, k: 5 }) },
    endH: { name: 'Gavel väst', f: (F) => ({ p: [-(RL / 2 + 11.6), 9.2, 0.6], q: [lerp(F.x, -12, 0.45), 0.5, F.z * 0.55], fov: 33, k: 3 }) },
    endA: { name: 'Gavel öst', f: (F) => ({ p: [RL / 2 + 12.9, 10.3, -0.6], q: [lerp(F.x, 12, 0.45), 0.5, F.z * 0.55], fov: 36, k: 3 }) },
    low: { name: 'Isnivå', f: (F) => ({ p: [clamp(F.x * 0.25, -1.2, 1.2), 1.7, -(RW / 2 - 1.2)], q: [F.x, 1.05, F.z], fov: clamp(46 - Math.hypot(F.x, F.z + 14) * 0.9, 17, 44), k: 5 }) },
    net: { name: 'Målkamera', f: (F) => { const s = F.side || (F.x >= 0 ? 1 : -1); return { p: [s * (GOAL_X + 0.95), 2.1, 0], q: [s * (GOAL_X - 6) + (F.x - s * 20) * 0.15, 0.6, F.z * 0.5], fov: 78, k: 4 }; } },
    over: { name: 'Ovanifrån', f: (F) => ({ p: [F.x * 0.5, 6.0, 0.01], q: [F.x * 0.5, 0, 0], fov: 108, up: [0, 0, -1], k: 2 }) },
    devils: { name: 'Green Devils', f: (F, t) => ({ p: [-19, 6.8, Math.sin(t * 0.12) * 3], q: [-38.5, 3.0, Math.sin(t * 0.1 + 1) * 5], fov: 30, k: 2 }) },
    awayFans: { name: 'Bortaklack', f: (F, t) => ({ p: [20.5, 6.4, 1 + Math.sin(t * 0.12) * 2], q: [37, 4.6, 1], fov: 30, k: 2 }) },
    bench: { name: 'Båset', f: (F, t) => ({ p: [-8 + Math.sin(t * 0.15) * 1.5, 2.1, -6.5], q: [-8 + Math.sin(t * 0.15) * 2.5, 1.35, -16.6], fov: 34, k: 2 }) },
    beauty: { name: 'Översikt', f: (F, t) => ({ p: [-36 + Math.sin(t * 0.07) * 2.5, 10.6, 18.5], q: [6, -1.0, -3], fov: 60, k: 1.5 }) },
    rail: { name: 'Sargkamera', f: (F, t) => ({ p: [clamp(F.x + 9 * (F.x > 0 ? -1 : 1), -24, 24), 2.4, RW / 2 - 0.5], q: [F.x, 0.9, F.z], fov: 36, k: 4 }) },
  };
  const camOrder = ['main', 'tight', 'endH', 'endA', 'low', 'net', 'over', 'devils', 'beauty', 'bench', 'rail', 'awayFans'];
  const cs = { id: 'main', pos: new THREE.Vector3(...MAIN), tgt: new THREE.Vector3(), fov: 32, snap: true, auto: true, free: false };
  const upV = new THREE.Vector3(0, 1, 0);
  const bcam = world.broadcastCam = new THREE.PerspectiveCamera(35, 16 / 9, 0.3, 400);
  function cut(id) { if (cs.id !== id) { cs.id = id; cs.snap = true; } [...el.cams.children].forEach(b => b.classList.toggle('on', b.dataset.id === 'free' ? cs.free : b.dataset.id === (cs.auto ? 'auto' : id))); }
  const addBtn = (id, label, fn) => { const b = document.createElement('button'); b.textContent = label; b.dataset.id = id; b.onclick = fn; el.cams.appendChild(b); };
  addBtn('auto', 'A · Auto-regi', () => setAuto());
  camOrder.slice(0, 9).forEach((id, i) => addBtn(id, `${i + 1} · ${camDefs[id].name}`, () => manual(id)));
  addBtn('free', 'F · Fri kamera', () => toggleFree());
  const manual = id => { cs.auto = false; cs.free = false; document.exitPointerLock?.(); cut(id); };
  const setAuto = () => { cs.auto = true; cs.free = false; document.exitPointerLock?.(); cut(director.want || 'main'); };

  // fri kamera (förstaperson); utan pekarlås går det att dra med musen
  const lockPointer = () => { try { const pr = world.renderer.domElement.requestPointerLock?.(); if (pr && pr.catch) pr.catch(() => {}); } catch (e) { /* inbäddad vy utan pekarlås */ } };
  const free = { yaw: Math.PI, pitch: -0.25, keys: {}, pos: new THREE.Vector3(6, 4.9, 22.5) };
  function toggleFree() { cs.free = !cs.free; if (cs.free) { camera.up.set(0, 1, 0); lockPointer(); } else document.exitPointerLock?.(); cut(cs.id); }
  addEventListener('mousemove', e => { if (cs.free && (document.pointerLockElement || e.buttons)) { free.yaw -= e.movementX * 0.0022; free.pitch = clamp(free.pitch - e.movementY * 0.0022, -1.45, 1.45); } });
  world.renderer.domElement.addEventListener('click', () => { sound.start(); if (cs.free) lockPointer(); });
  addEventListener('keydown', e => {
    free.keys[e.code] = true; sound.start();
    if (e.code === 'KeyF') toggleFree();
    if (cs.free) return;
    if (e.code === 'KeyA') setAuto();
    if (e.code.startsWith('Digit')) { const i = +e.code.slice(5) - 1; if (camOrder[i]) manual(camOrder[i]); }
    if (e.code === 'KeyG') game.forceGoal(e.shiftKey ? 1 : 0);
    if (e.code === 'KeyV') fx.wave = 0;
    if (e.code === 'KeyP') game.forcePen = true;
    if (e.code === 'KeyM') sound.toggle();
    if (e.code === 'KeyH') el.ui.classList.toggle('hide');
  });
  addEventListener('keyup', e => { free.keys[e.code] = false; });

  // ── reprisbuffert ──
  const buf = [];
  const record = t => {
    const a = new Float32Array(game.all.length * NF + 4);
    game.all.forEach((p, i) => { for (let k = 0; k < NF; k++) a[i * NF + k] = p[FIELDS[k]]; });
    a.set([puck.position.x, puck.position.y, puck.position.z, puck.visible ? 1 : 0], game.all.length * NF);
    buf.push({ t, a }); while (buf.length && buf[0].t < t - 14) buf.shift();
  };
  const playback = t => {
    let i = buf.length - 1; while (i > 0 && buf[i].t > t) i--;
    const a = buf[i].a, b = buf[Math.min(i + 1, buf.length - 1)], u = b.t > buf[i].t ? clamp((t - buf[i].t) / (b.t - buf[i].t), 0, 1) : 0;
    game.all.forEach((p, n) => {
      for (let k = 0; k < NF; k++) {
        const v0 = a[n * NF + k], v1 = b.a[n * NF + k], m = MIX[k];
        st[FIELDS[k]] = m === 0 ? lerp(v0, v1, u) : m === 1 ? (Math.abs(v1 - v0) > 2 ? v0 : lerp(v0, v1, u)) : m === 2 ? v0 : (v0 < 0 || v1 < v0 ? v0 : lerp(v0, v1, u));
      }
      st.t = t; skaters[n].pose(st);
    });
    const o = game.all.length * NF;
    puck.position.set(lerp(a[o], b.a[o], u), lerp(a[o + 1], b.a[o + 1], u), lerp(a[o + 2], b.a[o + 2], u)); puck.visible = a[o + 3] > 0.5;
    return { x: puck.position.x, z: puck.position.z };
  };

  // ── bildregi ──
  const director = { queue: [], cur: null, want: 'main', nextRoam: 14, replay: null, playT: 0 };
  const seq = steps => { director.queue = steps.slice(); director.cur = null; };
  function onEvent(e, T) {
    if (e.type === 'goal') {
      const home = e.team === 0, sc = e.scorer;
      const sx = home ? 1 : -1;
      fx.goal(home);
      lowerThird(`MÅL! ${sc.number} ${sc.name}`, `${home ? 'BJÖRKLÖVEN' : 'SKELLEFTEÅ AIK'} ${game.score[0]}–${game.score[1]} · P${e.period} ${fmt(20 * 60 - e.time)}` + (e.assist ? ` · ASSIST ${e.assist.number} ${e.assist.name}` : ''), !home, 7.5);
      seq([
        { cam: 'tight', dur: 3.4 }, { cam: home ? 'devils' : 'awayFans', dur: 2.8 }, { cam: 'low', dur: 2.2 },
        { replay: [T - 3.4, T + 1.0], speed: 0.5, cam: 'tight' },
        { replay: [T - 1.7, T + 0.9], speed: 0.38, cam: 'net', side: sx },
        { cam: 'beauty', dur: 2.4, resume: true }, { cam: 'main', dur: 0.1 },
      ]);
    } else if (e.type === 'penalty') {
      const pl = e.player;
      lowerThird('UTVISNING · 2 MIN', `${pl.number} ${pl.name} · ${pl.team === 0 ? 'BJÖRKLÖVEN' : 'SKELLEFTEÅ AIK'} · ${e.reason}`, pl.team === 1, 6);
      sound.whistle(0.6); fx.ooh(0.4, pl.team === 1);
      seq([{ cam: 'tight', dur: 3.2 }, { cam: 'rail', dur: 2.2 }, { cam: 'main', dur: 0.1 }]);
    } else if (e.type === 'change') {
      const pl = e.player; skaters[game.all.indexOf(pl)].setIdentity(pl.number, pl.name, pl.hand);
    } else if (e.type === 'whistle') {
      if (e.reason === 'icing' || e.reason === 'offside') lowerThird(e.reason.toUpperCase(), 'AVBLÅSNING · TEKNING', false, 3.2);
      seq([{ cam: Math.random() < 0.5 ? 'low' : 'tight', dur: 2.4 }, { cam: 'main', dur: 0.1 }]);
    } else if (e.type === 'save') { fx.ooh(e.by.team === 0 ? 0.35 : 0.5, e.by.team === 0); sound.hit(0.5); }
    else if (e.type === 'shot') { sound.hit(1); if (e.by.team === 0) fx.ooh(0.25, true); }
    else if (e.type === 'pass' || e.type === 'faceoffWon') sound.hit(0.25);
    else if (e.type === 'boards') sound.thud(clamp(e.v / 25, 0.1, 1));
    else if (e.type === 'drop') sound.whistle(0.12);
    if (e.type === 'whistle' || e.type === 'goal' || e.type === 'periodEnd') sound.whistle(0.45);
    if (e.type === 'periodEnd') lowerThird(`SLUT PÅ PERIOD ${e.period}`, `BJÖRKLÖVEN ${game.score[0]}–${game.score[1]} SKELLEFTEÅ AIK`, false, 5);
  }
  function direct(t, dt) {
    const d = director;
    if (!d.cur && d.queue.length) {
      const s = d.cur = d.queue.shift(); s.t = 0;
      if (s.replay) { wipe(); s.delay = 0.33; s.cursor = s.replay[0]; }
      else d.want = s.cam;
    }
    const s = d.cur;
    if (s) {
      s.t += dt;
      if (s.replay) {
        if (s.delay > 0) { s.delay -= dt; if (s.delay <= 0) { game.paused = true; d.replay = s; d.want = s.cam; el.replay.classList.add('on'); cs.snap = true; } }
        else { s.cursor += dt * s.speed; if (s.cursor >= s.replay[1]) { if (!(d.queue[0] && d.queue[0].replay)) { wipe(); s.replay = null; s.dur = 0.33; s.t = 0; s.ending = true; } else d.cur = null; } }
      } else if (s.t >= s.dur) {
        if (s.ending) { d.replay = null; el.replay.classList.remove('on'); }
        if (s.resume) { game.paused = false; game.startFaceoff([0, 0]); }
        d.cur = null;
      }
    } else {
      // under spel: huvudkameran, ibland en annan vinkel
      d.want = d.roam || 'main';
      if (game.phase === 'play') {
        d.playT += dt;
        if (d.roam && d.playT > d.roamEnd) { d.roam = null; d.nextRoam = d.playT + 13 + Math.random() * 14; }
        else if (!d.roam && d.playT > d.nextRoam) {
          const ax = game.focus.x, deep = Math.abs(ax) > 11;
          d.roam = deep ? (Math.random() < 0.6 ? (ax > 0 ? 'endH' : 'endA') : 'rail') : (Math.random() < 0.5 ? 'tight' : 'low');
          d.roamEnd = d.playT + 3.5 + Math.random() * 3;
        }
      } else { d.roam = null; }
    }
    if (cs.auto) cut(d.want);
  }

  // ── arenans reaktioner ──
  const fx = {
    cheerH: 0, cheerA: 0, show: 0, dim: 0, envDim: -1, envK: ENV_K, fill: 0.35, spot: 2.4, keyFloor: 0.26, ledT: 0, ledPage: 0, ledHold: 0, wave: -1, lamp: [0, 0],
    goal(home) {
      if (home) { this.cheerH = 1.25; this.show = 9.5; this.lamp[1] = 6; world.rink.sargLed.show(4); world.arena.ribbon.show(1); this.ledHold = 9.5; sound.horn(); sound.roar(1); }
      else { this.cheerA = 1.25; this.lamp[0] = 4; world.rink.sargLed.show(5); world.arena.ribbon.show(2); this.ledHold = 6; sound.roar(0.35); }
      this.banner = home ? 'MÅÅÅL!' : 'MÅL'; this.bannerT = home ? 9 : 5;
    },
    ooh(v, home) { if (home) this.cheerH = Math.max(this.cheerH, v); else this.cheerA = Math.max(this.cheerA, v); sound.swell(v); },
    update(t, dt) {
      const u = world.crowd.uniforms;
      this.cheerH = Math.max(0, this.cheerH - dt * (this.cheerH > 0.6 ? 0.085 : 0.3)); this.cheerA = Math.max(0, this.cheerA - dt * (this.cheerA > 0.6 ? 0.1 : 0.3));
      u.uCheerHome.value = Math.min(1, this.cheerH); u.uCheerAway.value = Math.min(1, this.cheerA);
      u.uLift.value = this.dim * 3.2;
      u.uChant.value = 0.45 + 0.4 * Math.sin(t * 0.13) + 0.3 * Math.min(1, this.cheerH);
      if (this.wave >= 0) { this.wave += dt / 11; u.uWave.value = this.wave % 1; if (this.wave > 2) { this.wave = -1; u.uWave.value = -1; } }
      // LED-sidor
      if (this.ledHold > 0) { this.ledHold -= dt; if (this.ledHold <= 0) { world.rink.sargLed.show(this.ledPage); world.arena.ribbon.show(0); } }
      else { this.ledT += dt; if (this.ledT > 13) { this.ledT = 0; this.ledPage = (this.ledPage + 1) % 4; world.rink.sargLed.show(this.ledPage); } }
      world.rink.sargLed.texture.offset.x = t * 0.004;
      // mållampor
      this.lamp.forEach((v, i) => { this.lamp[i] = Math.max(0, v - dt); const on = v > 0 && Math.sin(t * 22) > -0.3; world.rink.lamps[i].material.color.setRGB(on ? 9 : 0.06, on ? 0.6 : 0.05, on ? 0.4 : 0.05); });
      // målshow: släck ner, ljuspölar och käglor
      this.show = Math.max(0, this.show - dt);
      const target = this.show > 0.8 ? 1 : 0; this.dim = lerp(this.dim, target, 1 - Math.exp(-dt * (target ? 5 : 2.2)));
      const L = 1 - this.dim * 0.74, pulse = this.dim * (0.5 + 0.5 * Math.sin(t * 7));
      lights.hemi.intensity = 0.95 * L; lights.key.intensity = 1.45 * Math.max(L, lerp(1, this.keyFloor, this.dim)); lights.fillA.intensity = lights.fillB.intensity = this.fill * L;
      const ek = this.envK * (1 - 0.35 * this.dim); if (Math.abs(ek - this.envDim) > 0.003) { this.envDim = ek; characterLight(undefined, ek); }
      const who = game.scorer && this.dim > 0.01 ? skaters[game.all.indexOf(game.scorer)] : null;
      spots.forEach((sp, i) => {
        sp.intensity = who ? this.dim * this.spot : 0;
        if (who) { sp.target.position.set(who.root.position.x, 1.0, who.root.position.z); sp.target.updateMatrixWorld(); }
      });
      lights.hemi.color.setRGB(1, lerp(0.97, 0.9, this.dim), lerp(0.93, 0.55, this.dim));
      world.arena.lightMat.color.setRGB(5.5 * L * L, 5.4 * L * L, 5.0 * L * L); world.arena.standLightMat.color.setRGB(2.2 * L, 2.1 * L, 1.9 * L);
      world.arena.ceilMat.emissive.setRGB(0.07 * L + 0.03 * pulse, 0.065 * L + 0.025 * pulse, 0.05 * L);
      world.rink.sargLedMat.color.setScalar(0.92 + this.dim * 0.5); world.arena.ribbonMat.color.setScalar(1.0 - this.dim * 0.25);
      pools.forEach((m, i) => { m.material.opacity = this.dim * 0.55; const a = t * (0.5 + i * 0.07) + i * 2.1; m.position.x = Math.sin(a) * 22 * Math.cos(i * 1.3 + t * 0.2); m.position.z = Math.cos(a * 1.3 + i) * 10.5; });
      beams.forEach((m, i) => { m.material.opacity = this.dim * 0.04; m.visible = this.dim > 0.01; m.rotation.x = Math.sin(t * 1.1 + i * 1.7) * 0.75; m.rotation.z = Math.cos(t * 0.9 + i * 2.3) * 0.75; });
      // mediaskärmen
      this.bannerT = Math.max(0, (this.bannerT || 0) - dt);
      const sc = game.scorer;
      world.arena.screen.draw({ home: game.score[0], away: game.score[1], clock: fmt(game.clock), period: game.period, shotsH: game.shots[0], shotsA: game.shots[1], banner: this.bannerT > 0 ? this.banner : '', sub: this.bannerT > 0 && sc ? `${sc.number} ${sc.name}` : '' });
    },
  };

  const sound = new Sound();
  let lastScore = '', lastClk = '';

  function update(t, dt) {
    // simulering
    const sub = dt > 0 ? Math.ceil(dt / 0.017) : 0;
    for (let i = 0; i < sub; i++) game.update(dt / sub);
    while (game.events.length) onEvent(game.events.shift(), t);
    direct(t, dt);

    let F = game.focus;
    const rp = director.replay;
    if (rp && rp.replay) { F = playback(rp.cursor); if (rp.side) F.side = rp.side; }
    else {
      game.all.forEach((p, i) => { p.t = t; skaters[i].pose(p); });
      const pk = game.puck;
      if (pk.owner) {
        // pucken ligger på bladet (i slagskottets baksving ligger den still på isen)
        if (pk.owner !== pkv.owner) { pkv.k = pkv.owner || pk.hidden ? 1 : 0; pkv.from.copy(puck.position); }
        pkv.k = Math.min(1, pkv.k + dt / 0.1);
        skaters[game.all.indexOf(pk.owner)].puckWorld(tmp);
        puck.position.set(lerp(pkv.from.x, tmp.x, pkv.k), 0.014, lerp(pkv.from.z, tmp.z, pkv.k));
        pkv.off.set(0, 0, 0);
      } else {
        if (pkv.owner && !pk.hidden) pkv.off.set(puck.position.x - pk.x, 0, puck.position.z - pk.z).clampLength(0, 0.6);
        pkv.off.multiplyScalar(Math.exp(-dt * 22));
        puck.position.set(pk.x + pkv.off.x, pk.y, pk.z + pkv.off.z);
      }
      pkv.owner = pk.owner;
      puck.visible = !pk.hidden;
      if (dt > 0) record(t);
    }

    placeBlobs();
    fx.update(t, dt);
    sound.update(dt, Math.min(1, fx.cheerH), Math.min(1, fx.cheerA), world.crowd.uniforms.uChant.value, game.phase === 'play');

    // grafik
    const sc = game.score.join('-'); if (sc !== lastScore) { lastScore = sc; el.sH.textContent = game.score[0]; el.sA.textContent = game.score[1]; }
    const ck = fmt(game.clock) + game.period; if (ck !== lastClk) { lastClk = ck; el.clk.textContent = fmt(game.clock); el.per.textContent = 'P' + game.period; }
    const boxed = game.players.find(p => p.box > 0);
    const ppTxt = boxed ? `${boxed.team === 0 ? 'SKE' : 'BJÖ'} POWERPLAY ${fmt(boxed.box)}` : '';
    if (ppTxt !== el.pp.textContent) { el.pp.textContent = ppTxt; el.pp.classList.toggle('on', !!boxed); el.pp.classList.toggle('away', !!boxed && boxed.team === 0); }
    if (lowerT > 0) { lowerT -= dt; if (lowerT <= 0) el.lower.classList.remove('on'); }

    // sändningskameran (visas också på mediaskärmen)
    const def = camDefs[cs.id].f(F, t);
    let fov = def.fov;
    if (rp && rp.tightFov) fov = rp.tightFov;
    const a = cs.snap ? 1 : 1 - Math.exp(-dt * def.k);
    cs.pos.set(...def.p); tmp.set(...def.q);
    cs.tgt.lerp(tmp, a); cs.fov = lerp(cs.fov, fov, cs.snap ? 1 : 1 - Math.exp(-dt * 2));
    cs.snap = false;
    bcam.position.copy(cs.pos);
    if (def.up) bcam.up.set(...def.up); else bcam.up.copy(upV);
    bcam.lookAt(cs.tgt);
    if (Math.abs(bcam.fov - cs.fov) > 0.01) { bcam.fov = cs.fov; bcam.updateProjectionMatrix(); }
    bcam.updateMatrixWorld();
    if (world.manualCam) return;
    if (cs.free) {
      const k = free.keys, sp = (k.ShiftLeft ? 16 : 6) * dt, fwd = (k.KeyW ? 1 : 0) - (k.KeyS ? 1 : 0), str = (k.KeyD ? 1 : 0) - (k.KeyA ? 1 : 0), up = (k.KeyE || k.Space ? 1 : 0) - (k.KeyQ ? 1 : 0);
      const cy = Math.cos(free.yaw), sy = Math.sin(free.yaw), cp = Math.cos(free.pitch);
      free.pos.x = clamp(free.pos.x + (sy * cp * fwd - cy * str) * sp, -HL + 1, HL - 1);
      free.pos.z = clamp(free.pos.z + (cy * cp * fwd + sy * str) * sp, -HW + 1, HW - 1);
      free.pos.y = clamp(free.pos.y + (Math.sin(free.pitch) * fwd + up) * sp, 0.4, roofY(free.pos.z) - 1.6);
      camera.position.copy(free.pos); camera.rotation.set(free.pitch, free.yaw + Math.PI, 0, 'YXZ');
      if (camera.fov !== 62) { camera.fov = 62; camera.updateProjectionMatrix(); }
      return;
    }
    camera.up.copy(bcam.up); camera.position.copy(bcam.position); camera.quaternion.copy(bcam.quaternion);
    if (camera.fov !== bcam.fov) { camera.fov = bcam.fov; camera.updateProjectionMatrix(); }
  }
  cut('main');
  return { game, update, director, fx, sound, skaters, camDefs, manual, setAuto, label: () => (cs.free ? 'fri kamera' : camDefs[cs.id].name + (cs.auto ? ' (auto)' : '')) };
}
