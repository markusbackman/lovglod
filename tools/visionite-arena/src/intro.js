// Inmarschen: Björklöven har just kommit ut på isen. Hallen är släckt, LED-sargen och ringen på isen
// går i grönt och gult, publiken står upp med mobillampor, strålkastare sveper över isen och gröna
// lasrar far runt arenan ibland. Bildregin klipper mellan vida bilder – ingen kamera går nära.
// Laddas av intro.html i stället för show.js (main.js bygger arenan som vanligt).
import * as THREE from 'three';
import { Game } from './game.js';
import { Skater, buildBenches, characterLight } from './players.js';
import { PERIM, sweep, pt, clamp, lerp, smooth, rng } from './geo.js';
import { HW, HL, roofY, forEachSeat } from './stands.js';
import { Sound } from './sound.js';

const TAU = Math.PI * 2;
const $ = id => document.getElementById(id);
const angDiff = (a, b) => { let d = (a - b) % TAU; if (d > Math.PI) d -= TAU; if (d < -Math.PI) d += TAU; return d; };
const ease = u => u * u * (3 - 2 * u);
const V3 = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);

// Björklövens trupp (samma som i game.js: fyra kedjor, tre backpar och målvakten).
const HOME = [
  ['G', 30, 'LEHTINEN'],
  ['C', 32, 'WALLMARK'], ['LW', 10, 'NILSSON'], ['RW', 56, 'FORSBERG'], ['LD', 47, 'BJÖRK'], ['RD', 44, 'DIDIER'],
  ['C', 18, 'OTTOSSON'], ['LW', 71, 'POSSLER'], ['RW', 88, 'DIDOMENICO'], ['LD', 11, 'REUNANEN'], ['RD', 7, 'NIEMELÄ'],
  ['C', 33, 'LUNDIN'], ['LW', 34, 'DI GIUSEPPE'], ['RW', 91, 'TELLSTRÖM'], ['LD', 16, 'EKESTÅHL JONSSON'], ['RD', 24, 'CRONHOLM'],
  ['C', 39, 'MUSTONEN'], ['LW', 28, 'ALBA'], ['RW', 86, 'KOVÁCS'],
];

// Varvet laget åker i egen zon (−x), moturs sett uppifrån.
const LOOP = { cx: -12.5, cz: 0, rx: 10.2, rz: 9.6 };
const loopPt = (a, lane, out) => out.set(LOOP.cx + (LOOP.rx + lane) * Math.cos(a), 0, LOOP.cz + (LOOP.rz + lane) * Math.sin(a));
const GATE = { x: -19.5, z: -14.4 };                   // spelarna kliver ut på isen vid båsets västra ände

// ── LED-mönster: delas av sargen, balkongbandet och ringen på isen ────────────
const LED_GLSL = `
  uniform float uT, uBright; uniform vec4 uMix; uniform vec2 uLaser; uniform sampler2D uClub; uniform float uRep;
  vec3 GREEN = vec3(0.02, 0.95, 0.34), GOLD = vec3(1.25, 0.78, 0.0);
  vec3 led(vec2 uv, float s) {
    // 0: band i grönt och gult som löper runt
    float f = fract(s * 40.0 - uT * 0.32);
    vec3 c0 = mix(GREEN, GOLD, smoothstep(0.46, 0.5, f) - smoothstep(0.96, 1.0, f));
    // 1: tre gula kometer med gröna svansar på mörkgrön botten
    vec3 c1 = GREEN * 0.18;
    for (int k = 0; k < 3; k++) {
      float d = fract(uT * 0.085 + float(k) / 3.0 - s);
      c1 += GOLD * exp(-d * 260.0) * 1.6 + GREEN * exp(-d * 24.0) * 1.1;
    }
    // 2: halva varvet gult, halva grönt, som vrider sig och andas
    float h = 0.5 + 0.5 * sin(TAU_ * (s * 2.0 - uT * 0.06));
    vec3 c2 = mix(GREEN, GOLD, smoothstep(0.35, 0.65, h)) * (0.75 + 0.35 * sin(uT * 2.2));
    // 3: klubbsidan (BJÖRKLÖVEN / HEJA LÖVEN och märket)
#ifdef GLOW
    vec3 c3 = mix(GREEN, GOLD, step(0.5, fract(s * 10.0 - uT * 0.05))) * 0.8;
#else
    vec3 c3 = texture2D(uClub, uv).rgb * 1.35;
#endif
    vec3 c = c0 * uMix.x + c1 * uMix.y + c2 * uMix.z + c3 * uMix.w;
    // lasern som träffar sargen: en grön fläck och ett kort spår
    for (int k = 0; k < 2; k++) {
      float L = k == 0 ? uLaser.x : uLaser.y;
      if (L >= 0.0) { float d = (s - L) * ${PERIM.toFixed(3)}; d -= floor(d / ${PERIM.toFixed(3)} + 0.5) * ${PERIM.toFixed(3)};
        c += vec3(0.25, 4.0, 0.7) * (exp(-d * d * 3.0) + 0.35 * exp(-max(d, 0.0) * 0.9) * step(0.0, d)); }
    }
    return c * uBright;
  }`;
function ledMaterial(club, rep, glow) {
  return new THREE.ShaderMaterial({
    uniforms: { uT: { value: 0 }, uBright: { value: 1 }, uMix: { value: new THREE.Vector4(1, 0, 0, 0) }, uLaser: { value: new THREE.Vector2(-1, -1) }, uClub: { value: club }, uRep: { value: rep } },
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `#define TAU_ 6.2831853\n${glow ? '#define GLOW\n' : ''}${LED_GLSL}
      varying vec2 vUv;
      void main() {
        float s = fract(-vUv.x / uRep);
        vec3 c = led(vUv, s);
        ${glow
          ? 'float y = clamp(vUv.y, 0.0, 1.0); float a = y * y * y * 0.42; gl_FragColor = vec4(max(c * a, 0.0), 1.0);'
          : '// lysdiodernas raster: svaga mörka linjer mellan raderna\n        float row = 0.82 + 0.18 * smoothstep(0.0, 0.25, abs(fract(vUv.y * 9.0) - 0.5));\n        gl_FragColor = vec4(c * row, 1.0);'}
      }`,
    transparent: glow, blending: glow ? THREE.AdditiveBlending : THREE.NormalBlending, depthWrite: !glow, side: glow ? THREE.DoubleSide : THREE.FrontSide,
  });
}

// ── laserstråle: en tunn kärna och ett svagt dis runt den ───────────────────
const beamGeo = new THREE.CylinderGeometry(1, 1, 1, 6, 1, true).translate(0, 0.5, 0);
const Y_AXIS = V3(0, 1, 0);
class Beam {
  constructor(scene) {
    this.core = new THREE.Mesh(beamGeo, new THREE.MeshBasicMaterial({ color: new THREE.Color(0.35, 7, 1.0), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false, fog: false }));
    this.haze = new THREE.Mesh(beamGeo, new THREE.MeshBasicMaterial({ color: new THREE.Color(0.02, 0.5, 0.1), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false, fog: false }));
    for (const m of [this.core, this.haze]) { m.renderOrder = 8; m.frustumCulled = false; m.visible = false; scene.add(m); }
    this.d = V3();
  }
  set(a, b, k) {
    const on = k > 0.01;
    this.core.visible = this.haze.visible = on; if (!on) return;
    this.d.subVectors(b, a); const L = this.d.length(); this.d.divideScalar(L);
    for (const [m, r] of [[this.core, 0.018], [this.haze, 0.11]]) { m.position.copy(a); m.quaternion.setFromUnitVectors(Y_AXIS, this.d); m.scale.set(r, L, r); }
    this.core.material.opacity = k; this.haze.material.opacity = k * 0.45;
  }
}

export async function startShow(world) {
  const { scene, camera, lights, renderer } = world;
  buildBenches(scene);
  characterLight(world.env || null, 0.32);       // hallens bakade ljus ska inte lysa upp figurerna nu

  // ── släck hallen ──
  scene.background = new THREE.Color(0x010302);
  scene.fog = new THREE.FogExp2(0x010403, 0.0035);
  lights.hemi.intensity = 0.05; lights.hemi.color.setRGB(0.55, 0.85, 0.75); lights.hemi.groundColor.setRGB(0.05, 0.12, 0.08);
  lights.key.intensity = 0.06; lights.key.color.setRGB(0.55, 0.75, 1.0);
  lights.fillA.intensity = lights.fillB.intensity = 0;
  world.arena.lightMat.color.setRGB(0.012, 0.012, 0.012);
  world.arena.standLightMat.color.setRGB(0.01, 0.01, 0.01);
  world.arena.ceilMat.emissive.setRGB(0, 0, 0);
  world.rink.iceMat.envMapIntensity = 0.02;
  world.refl.uniforms.uReflStrength.value = 1.7;
  Object.assign(world.bloom, { strength: 0.7, radius: 0.5, threshold: 0.8 });
  world.cube.hold('idle');
  for (const l of world.rink.lamps) l.material.color.setRGB(0.04, 0.03, 0.03);
  const hide = world.reflectHide || (world.reflectHide = []);

  // ── LED: sargen, balkongbandet och en ring av ljus på isen längs sargen ──
  const club = new THREE.CanvasTexture(world.rink.sargLed.pages[1]);
  club.colorSpace = THREE.SRGBColorSpace; club.wrapS = THREE.RepeatWrapping; club.anisotropy = 8;
  const sargMat = ledMaterial(club, 4, false), ribMat = ledMaterial(club, 3, false), glowMat = ledMaterial(club, 1, true);
  scene.traverse(o => { if (o.material === world.rink.sargLedMat) o.material = sargMat; else if (o.material === world.arena.ribbonMat) o.material = ribMat; });
  const ring = new THREE.Mesh(sweep([[-2.4, 0.007], [-0.01, 0.007]], 0, PERIM, { uScale: -1 / PERIM }), glowMat);
  ring.renderOrder = 2; scene.add(ring); hide.push(ring);
  // samma ljus på isen och på figurerna nära sargen
  const ledLights = [[-22, -9], [-22, 9], [0, -13], [0, 13], [22, -9], [22, 9]].map(([x, z]) => { const l = new THREE.PointLight(0x20ff80, 0, 16, 1.6); l.position.set(x, 1.2, z); scene.add(l); return l; });
  const leds = [sargMat, ribMat, glowMat];
  const ledPlan = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0], [0, 1, 0, 0], [1, 0, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]];
  const ledMix = new THREE.Vector4(1, 0, 0, 0), ledTo = new THREE.Vector4();

  // ── mobillampor i publiken ──
  const phones = (() => {
    const r = rng(512), pos = [], rnd = [];
    forEachSeat(s => { if (r() < (s.zone === 'devils' ? 0.12 : 0.24)) { pos.push(s.x - (s.nx || 0) * 0.15, s.y + 1.75 + r() * 0.25, s.z - (s.nz || 0) * 0.15); rnd.push(r(), r(), r(), 0); } });
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('aRnd', new THREE.Float32BufferAttribute(rnd, 4));
    const m = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 }, uScale: { value: 600 }, uOn: { value: 0 } },
      vertexShader: `attribute vec4 aRnd; uniform float uT, uScale, uOn; varying float vI;
        void main() {
          vec3 p = position; p.x += sin(uT * (1.1 + aRnd.y) + aRnd.x * 6.28) * 0.12; p.z += cos(uT * (0.9 + aRnd.y) + aRnd.x * 6.28) * 0.12;
          vec4 mv = modelViewMatrix * vec4(p, 1.0); gl_Position = projectionMatrix * mv;
          float on = smoothstep(aRnd.z * 0.9, aRnd.z * 0.9 + 0.1, uOn);
          vI = on * (0.65 + 0.35 * sin(uT * (3.0 + aRnd.x * 4.0) + aRnd.y * 40.0));
          gl_PointSize = clamp(0.32 * uScale / -mv.z, 1.2, 14.0);
        }`,
      fragmentShader: `varying float vI; void main() { vec2 q = gl_PointCoord - 0.5; float d = dot(q, q) * 4.0; float a = exp(-d * 5.0) + 0.6 * exp(-d * 40.0); gl_FragColor = vec4(vec3(1.0, 0.97, 0.88) * 2.2 * a * vI, 1.0); }`,
      transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, fog: false,
    });
    const pts = new THREE.Points(g, m); pts.frustumCulled = false; pts.renderOrder = 9; scene.add(pts); hide.push(pts);
    return { pts, m, count: pos.length / 3 };
  })();

  // ── rörliga strålkastare i trossen: ljus, kägla i diset och en pöl på isen ──
  const coneMat = col => new THREE.ShaderMaterial({
    uniforms: { uC: { value: new THREE.Color(col) }, uO: { value: 0 } },
    vertexShader: 'varying vec3 vN; varying vec3 vV; varying float vY; void main(){ vY = position.y; vN = normalize(normalMatrix * normal); vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }',
    fragmentShader: 'uniform vec3 uC; uniform float uO; varying vec3 vN; varying vec3 vV; varying float vY; void main(){ float e = pow(abs(dot(vN, vV)), 1.6); float along = 0.35 + 0.65 * (1.0 + vY); gl_FragColor = vec4(uC * uO * e * along, 1.0); }',
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide, fog: false,
  });
  const coneGeo = new THREE.CylinderGeometry(0.06, 1, 1, 28, 1, true).translate(0, -0.5, 0);
  const poolTex = (() => { const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d'); const gr = g.createRadialGradient(64, 64, 4, 64, 64, 64); gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.6, 'rgba(255,255,255,0.7)'); gr.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = gr; g.fillRect(0, 0, 128, 128); return new THREE.CanvasTexture(c); })();
  const NEG_Y = V3(0, -1, 0);
  const heads = [
    [-17, -7.9, 0xffe6a0], [-17, 7.9, 0xffffff], [-5, -2.6, 0xffd000], [-5, 13.2, 0x40ff90],
    [7, -13.2, 0x40ff90], [7, 2.6, 0xffd000], [19, -7.9, 0xffffff], [19, 7.9, 0xffe6a0],
  ].map(([x, z, col], i) => {
    const y = roofY(z) - 0.9 - 0.75;
    const sp = new THREE.SpotLight(col, 0, 70, 0.13, 0.55, 0); sp.position.set(x, y, z); scene.add(sp); scene.add(sp.target);
    const cone = new THREE.Mesh(coneGeo, coneMat(col)); cone.position.copy(sp.position); cone.renderOrder = 7; cone.frustumCulled = false; scene.add(cone); hide.push(cone);
    const pool = new THREE.Mesh(new THREE.CircleGeometry(1, 32).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ map: poolTex, color: col, transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false }));
    pool.position.y = 0.011; pool.renderOrder = 2; scene.add(pool); hide.push(pool);
    return { sp, cone, pool, x, z, i, tgt: V3(x * 0.6, 0, z * 0.5), follow: i === 1 || i === 2 };
  });

  // ── lasrar ──
  const beams = Array.from({ length: 18 }, () => new Beam(scene));
  hide.push(...beams.flatMap(b => [b.core, b.haze]));
  const SRC_CUBE = V3(0, world.cube.dims.Y0 - 0.25, 0);
  const laserState = { prog: null, t: 0, dur: 0, k: 0 };
  const A = V3(), Bv = V3(), D = V3();
  // strålen från a i riktning d tills den slår i taket, väggarna eller golvet
  const hit = (a, d, out) => {
    out.copy(a);
    for (let i = 0; i < 160; i++) {
      out.addScaledVector(d, 0.4);
      if (out.y < 0 || out.y > roofY(out.z) - 0.6 || Math.abs(out.x) > HL - 0.5 || Math.abs(out.z) > HW - 0.5) break;
    }
    return out;
  };
  const programs = {
    // två punkter som far runt sargen åt samma håll, strålarna från mediakubens undersida
    travel(t, k) {
      const s0 = (laserState.s0 + t * 0.075) % 1;
      [s0, (s0 + 0.5) % 1].forEach((s, i) => {
        const q = pt(s * PERIM, -0.02); A.set(q.x, 0.62, q.z);
        beams[i].set(SRC_CUBE, A, k);
      });
      for (const m of leds) m.uniforms.uLaser.value.set(k > 0.2 ? s0 : -1, k > 0.2 ? (s0 + 0.5) % 1 : -1);
      return 2;
    },
    // en solfjäder som roterar strax över publikens huvuden
    fan(t, k) {
      const n = 14, el = 0.16 + 0.12 * Math.sin(t * 0.7);
      for (let i = 0; i < n; i++) {
        const a = i / n * TAU + t * 0.55;
        D.set(Math.cos(a) * Math.cos(el), Math.sin(el), Math.sin(a) * Math.cos(el));
        beams[i].set(SRC_CUBE, hit(SRC_CUBE, D, Bv), k * (0.75 + 0.25 * Math.sin(t * 9 + i)));
      }
      return n;
    },
    // ett grönt ljusblad från Green Devils-gaveln som sveper längs isen och tillbaka
    sweep(t, k) {
      const n = 12, src = V3(-HL + 3.5, 12.2, 0), x = -24 + 48 * (0.5 - 0.5 * Math.cos(t * 0.7));
      for (let i = 0; i < n; i++) { A.set(x, 0.02, -13.5 + 27 * i / (n - 1)); beams[i].set(src, A, k * 0.85); }
      return n;
    },
  };
  function runLasers(dt) {
    const L = laserState; let used = 0;
    for (const m of leds) m.uniforms.uLaser.value.set(-1, -1);
    if (L.prog) {
      L.t += dt;
      const k = smooth(0, 0.5, L.t) * (1 - smooth(L.dur - 0.6, L.dur, L.t));
      // ett kort blink vid start, som en riktig laser som tänds
      L.k = k * (L.t < 0.5 ? 0.6 + 0.4 * Math.sign(Math.sin(L.t * 60)) : 1);
      used = programs[L.prog](L.t, L.k);
      if (L.t >= L.dur) L.prog = null;
    }
    for (let i = used; i < beams.length; i++) beams[i].set(A, A, 0);
  }
  const laser = (prog, dur) => { Object.assign(laserState, { prog, t: 0, dur, s0: Math.random() }); };

  // ── spelarna ──
  const tpl = new Game().players.find(p => p.team === 0 && !p.goalie);
  const r = rng(77);
  const runners = HOME.map(([role, number, name], i) => {
    const goalie = role === 'G', hand = number % 3 === 0 ? -1 : 1;
    const sk = new Skater('home', number, name, { goalie, hand, size: 0.97 + (number % 7) / 100 });
    scene.add(sk.root); sk.root.visible = false;
    const p = { ...tpl, role, number, name, goalie, hand, x: GATE.x, z: GATE.z - 1.5, vx: 0, vz: 0, h: 0, speed: 0, vs: 0, effort: 0, turn: 0, roll: 0, cross: 0, accel: 0, mdir: 0, phase: r() * 6, shoot: -1, fol: -1, act: 0, cele: 0 };
    return { sk, p, goalie, on: false, spawn: 1.2 + i * 0.85, a: 0, lane: (r() - 0.5) * 2.6, v: goalie ? 5.2 : 6.6 + r() * 1.6, wob: r() * 6, tgtV: V3(), tgt: V3() };
  });
  // målvakten först, som i verkligheten
  const TMP = V3(), TAN = V3();
  function skate(t, dt) {
    for (const R of runners) {
      const p = R.p;
      if (!R.on) {
        if (T < R.spawn) continue;
        R.on = true; R.sk.root.visible = true;
        p.x = GATE.x; p.z = GATE.z; p.vx = 1.2; p.vz = 4.5; p.h = Math.atan2(p.vx, p.vz);
        R.a = Math.atan2((p.z - LOOP.cz) / LOOP.rz, (p.x - LOOP.cx) / LOOP.rx) + 0.35;
      }
      const lane = R.lane + 0.6 * Math.sin(t * 0.21 + R.wob), rr = (LOOP.rx + LOOP.rz) / 2 + lane;
      const vNow = R.v * (1 + 0.08 * Math.sin(t * 0.3 + R.wob * 2));
      R.a += vNow / rr * dt;
      loopPt(R.a, lane, R.tgt);
      TAN.set(-(LOOP.rx + lane) * Math.sin(R.a), 0, (LOOP.rz + lane) * Math.cos(R.a)).normalize().multiplyScalar(vNow);
      // fjäder mot punkten på varvet, dämpad mot varvets fart
      let ax = 5 * (R.tgt.x - p.x) + 3.6 * (TAN.x - p.vx), az = 5 * (R.tgt.z - p.z) + 3.6 * (TAN.z - p.vz);
      for (const O of runners) {                        // håll avstånd till lagkamraterna
        if (O === R || !O.on) continue;
        const dx = p.x - O.p.x, dz = p.z - O.p.z, d2 = dx * dx + dz * dz;
        if (d2 < 2.6 && d2 > 1e-4) { const f = (2.6 - d2) * 3.5 / Math.sqrt(d2); ax += dx * f; az += dz * f; }
      }
      const am = Math.hypot(ax, az), lim = 9; if (am > lim) { ax *= lim / am; az *= lim / am; }
      const osp = Math.hypot(p.vx, p.vz);
      p.vx += ax * dt; p.vz += az * dt; p.x += p.vx * dt; p.z += p.vz * dt;
      const sp = Math.hypot(p.vx, p.vz);
      p.speed = sp; p.vs = lerp(p.vs, sp, 1 - Math.exp(-dt / 0.3));
      const h = sp > 0.3 ? Math.atan2(p.vx, p.vz) : p.h, turn = dt > 0 ? angDiff(h, p.h) / dt : 0; p.h = h;
      p.turn = lerp(p.turn, clamp(turn, -6.6 / Math.max(sp, 1.5), 6.6 / Math.max(sp, 1.5)), 1 - Math.exp(-dt / 0.25));
      p.roll = lerp(p.roll, clamp(Math.atan(sp * p.turn / 9.81), -0.6, 0.6), 1 - Math.exp(-dt / 0.1));
      p.accel = lerp(p.accel, dt > 0 ? clamp((sp - osp) / dt, -14, 14) : 0, 1 - Math.exp(-dt / 0.12));
      // frånskjut i perioder, glid emellan
      const e = R.goalie ? 0.5 : clamp(0.45 + 0.35 * Math.sin(t * 0.55 + R.wob * 3) + 0.1 * p.accel, 0.12, 0.95);
      p.effort += clamp(lerp(p.effort, e, 1 - Math.exp(-dt / 0.15)) - p.effort, -3.2 * dt, 4.5 * dt);
      p.cross = lerp(p.cross, Math.sign(p.turn) * smooth(0.6, 1.1, Math.abs(p.turn)) * smooth(0.3, 0.5, p.effort) * smooth(2.5, 3.5, sp), 1 - Math.exp(-dt / 0.2));
      p.phase = (p.phase + dt * Math.PI * (2.1 + 0.5 * smooth(6, 9, sp)) * smooth(0.1, 0.35, p.effort)) % (TAU * 16);
      p.t = t; R.sk.pose(p);
    }
  }
  const centroid = V3();
  const pack = () => {
    let n = 0; centroid.set(0, 0, 0);
    for (const R of runners) if (R.on) { centroid.x += R.p.x; centroid.z += R.p.z; n++; }
    return n ? centroid.divideScalar(n) : centroid.set(LOOP.cx, 0, 0);
  };

  // ── bildregi: bara vida bilder, långsamma rörelser ──
  const plat = world.arena.camPlatform, MAINY = plat.y + 2.25, MAINZ = plat.z - 0.75;
  const L3 = (a, b, u) => [lerp(a[0], b[0], u), lerp(a[1], b[1], u), lerp(a[2], b[2], u)];
  const SHOTS = [
    { id: 'open', name: 'Kran över hörnet', dur: 10, f: u => ({ p: L3([37, 10.8, 24.5], [30, 9.6, 20], u), q: L3([-4, 0, -1], [-10, 0, 0], u), fov: lerp(54, 48, u) }) },
    { id: 'gondola', name: 'Huvudkamera', dur: 9, lower: true, f: (u, C) => ({ p: [lerp(-5, 5, u), MAINY, MAINZ], q: [C.x * 0.8, 0, C.z * 0.4 - 1], fov: 40 }) },
    { id: 'overhead', name: 'Ovanifrån', dur: 9, laser: ['travel', 8.2, 0.3], f: u => ({ p: [-11 + 3 * Math.sin(u * 2), 13.4, 0.01], q: [-11, 0, 0], fov: 84, up: [Math.cos(u * 0.7 + 0.3), 0, Math.sin(u * 0.7 + 0.3)] }) },
    { id: 'devils', name: 'Över Green Devils', dur: 9, f: u => ({ p: [-40.5, lerp(8.6, 9.6, u), lerp(-7, 6, u)], q: [-6, 0.5, lerp(4, -3, u)], fov: 52 }) },
    { id: 'across', name: 'Tvärs över hallen', dur: 9, laser: ['fan', 7.5, 0.6], f: u => ({ p: [lerp(-12, 4, u), 11.4, -27.2], q: [lerp(-8, 3, u), 3.2, 6], fov: 58 }) },
    { id: 'ice', name: 'Isnivå i hörnet', dur: 8, f: u => ({ p: [lerp(27.5, 25, u), 1.45, lerp(11, 6, u)], q: [-12, 1.4, lerp(1, -1, u)], fov: 44 }) },
    { id: 'laserEnd', name: 'Gaveln öst', dur: 10, laser: ['sweep', 8.6, 0.6], f: u => ({ p: [41.2, 11.2, lerp(6, -6, u)], q: [-2, lerp(4.5, 3, u), 0], fov: 58 }) },
    { id: 'orbit', name: 'Runt arenan', dur: 11, laser: ['travel', 7, 3.2], f: u => { const a = 0.9 + u * 0.75; return { p: [Math.cos(a) * 36, 11.2, Math.sin(a) * 24], q: [-6, 0.5, 0], fov: 50 }; } },
  ];
  const dir = { i: 0, t: 0, lowerDone: false, auto: true };
  const cam = { pos: V3(), tgt: V3(), up: V3(0, 1, 0), fov: 45 };
  function cutTo(i) { dir.i = (i + SHOTS.length) % SHOTS.length; dir.t = 0; const s = SHOTS[dir.i]; s.lasered = false; if (s.lower) dir.lowerDone = false; }
  function direct(dt) {
    dir.t += dt;
    const s = SHOTS[dir.i];
    if (dir.t >= s.dur) { cutTo(dir.i + 1); return direct(0); }
    if (s.laser && !s.lasered && dir.t >= s.laser[2]) { s.lasered = true; laser(s.laser[0], s.laser[1]); }
    if (s.lower && !dir.lowerDone && dir.t > 1.2) { dir.lowerDone = true; lowerThird('BJÖRKLÖVEN ÄR PÅ ISEN', 'BJÖRKLÖVEN – SKELLEFTEÅ AIK · VISIONITE ARENA, UMEÅ', 6.5); }
    const d = s.f(ease(clamp(dir.t / s.dur, 0, 1)), pack(), T);
    cam.pos.set(...d.p); cam.tgt.set(...d.q); cam.fov = d.fov;
    if (d.up) cam.up.set(...d.up); else cam.up.set(0, 1, 0);
  }
  // Aldrig närbild: en figur (2 m) får fylla högst en tiondel av bildhöjden. Annars vidgas bilden.
  function noCloseups() {
    let dmin = 1e9;
    for (const R of runners) if (R.on) dmin = Math.min(dmin, Math.hypot(R.p.x - cam.pos.x, 1 - cam.pos.y, R.p.z - cam.pos.z));
    const need = 2 * Math.atan(10 / Math.max(dmin, 1)) * 180 / Math.PI;
    return Math.max(cam.fov, Math.min(need, 95));
  }

  // ── grafik och ljud ──
  const el = { lower: $('lower'), lowBig: $('lowBig'), lowSmall: $('lowSmall'), fade: $('fade'), tap: $('tap') };
  let lowerT = 0;
  const lowerThird = (big, small, dur) => { el.lowBig.textContent = big; el.lowSmall.textContent = small; el.lower.classList.add('on'); lowerT = dur; };
  requestAnimationFrame(() => setTimeout(() => el.fade.classList.add('off'), 300));
  const sound = new Sound();
  let hornDone = false;
  const wake = () => { const first = !sound.ctx; sound.start(); if (first) { el.tap.classList.add('off'); if (T > 1) sound.horn(); hornDone = hornDone || T > 1; } };
  addEventListener('pointerdown', wake);
  addEventListener('keydown', e => {
    wake();
    if (e.code === 'KeyM') sound.toggle();
    if (e.code === 'KeyT') document.body.classList.toggle('tvclean');
    if (e.code === 'KeyF') { if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen?.().catch(() => {}); }
    if (e.code.startsWith('Digit')) { const i = +e.code.slice(5) - 1; if (SHOTS[i]) cutTo(i); }
  });

  // ── arenans liv ──
  let T = 0, ledI = 0, ledT = 0;
  const u = world.crowd.uniforms;
  function update(t, dt) {
    T += dt;
    skate(t, dt);

    // publiken: på fötter, armar upp, klacken sjunger; jublet växer när laget kommer ut
    const rise = smooth(0.5, 4.5, T);
    u.uCheerHome.value = rise * (0.82 + 0.18 * Math.sin(t * 0.9)); u.uCheerAway.value = 0;
    u.uChant.value = 0.85 + 0.15 * Math.sin(t * 0.4); u.uLift.value = 1.4;
    phones.m.uniforms.uT.value = t; phones.m.uniforms.uOn.value = smooth(1, 9, T);
    phones.m.uniforms.uScale.value = renderer.domElement.height / (2 * Math.tan(camera.fov * Math.PI / 360));
    if (sound.ctx) {
      if (!hornDone && T > runners[0].spawn) { hornDone = true; sound.horn(); }
      sound.roar(0.75 + 0.25 * Math.max(0, Math.sin(t * 0.35)));
      sound.update(dt, rise * 0.9, 0, u.uChant.value, false);
    }

    // LED: byt mönster var åttonde sekund med en mjuk övertoning
    ledT += dt; if (ledT > 8) { ledT = 0; ledI = (ledI + 1) % ledPlan.length; }
    ledTo.set(...ledPlan[ledI]); ledMix.lerp(ledTo, 1 - Math.exp(-dt * 2.5));
    const pulse = 1 + 0.12 * Math.sin(t * 3.1);
    for (const m of leds) { m.uniforms.uT.value = t; m.uniforms.uMix.value.copy(ledMix); }
    sargMat.uniforms.uBright.value = 1.05 * pulse * smooth(0, 1.5, T); ribMat.uniforms.uBright.value = 0.8 * smooth(0.5, 2.5, T); glowMat.uniforms.uBright.value = 1.0 * pulse * smooth(0, 1.5, T);
    const gold = ledMix.x * 0.5 + ledMix.z * 0.5 + ledMix.w * 0.3;
    ledLights.forEach((l, i) => { l.intensity = 4.5 * smooth(0, 1.5, T) * (0.8 + 0.2 * Math.sin(t * 2 + i)); l.color.setRGB(lerp(0.05, 1, gold * (i % 2)), 1, lerp(0.35, 0, gold * (i % 2))); });

    // strålkastarna sveper; två följer laget
    const C = pack();
    for (const H of heads) {
      const ph = t * (0.23 + H.i * 0.031) + H.i * 1.7;
      const want = H.follow ? TMP.set(C.x + Math.sin(ph) * 3, 0, C.z + Math.cos(ph * 1.3) * 3) : TMP.set(Math.sin(ph) * 24 * Math.cos(H.i + t * 0.05), 0, Math.cos(ph * 1.27) * 11);
      H.tgt.lerp(want, 1 - Math.exp(-dt * 1.5));
      const on = smooth(2 + H.i * 0.35, 3 + H.i * 0.35, T) * (0.75 + 0.25 * Math.sin(t * 0.8 + H.i));
      H.sp.intensity = 1.1 * on; H.sp.target.position.copy(H.tgt); H.sp.target.updateMatrixWorld();
      D.subVectors(H.tgt, H.sp.position); const len = D.length(); D.divideScalar(len);
      const R = len * Math.tan(H.sp.angle) * 1.05;
      H.cone.quaternion.setFromUnitVectors(NEG_Y, D); H.cone.scale.set(R, len, R); H.cone.material.uniforms.uO.value = 0.075 * on;
      H.pool.position.set(H.tgt.x, 0.011, H.tgt.z); H.pool.scale.setScalar(R * 1.25); H.pool.material.opacity = 0.1 * on;
    }

    runLasers(dt);
    if (lowerT > 0) { lowerT -= dt; if (lowerT <= 0) el.lower.classList.remove('on'); }
    if (dir.auto) direct(dt);

    if (world.manualCam) return;
    camera.position.copy(cam.pos); camera.up.copy(cam.up); camera.lookAt(cam.tgt);
    const fov = noCloseups();
    if (Math.abs(camera.fov - fov) > 0.01) { camera.fov = fov; camera.updateProjectionMatrix(); }
  }
  cutTo(0);
  // Klipp in mitt i en bild (för filmen): bildens klocka står på t0 och en laser som redan borde lysa är tänd.
  function cutAt(i, t0) {
    cutTo(i); dir.t = t0; const s = SHOTS[dir.i];
    laserState.prog = null;
    if (s.laser && t0 >= s.laser[2]) { s.lasered = true; laser(s.laser[0], s.laser[1]); laserState.t = Math.min(t0 - s.laser[2], s.laser[1] - 1.2) + 0.6; }
    if (s.lower) dir.lowerDone = true;
  }
  // cube.update läser fx.dim (strålkastarna under kuben); hallen är släckt
  // Börja om från släckt hall (för filmen): laget kommer ut efter `ut` sekunder.
  function restart(ut = 1.2) {
    T = 0; ledI = 0; ledT = 0; ledMix.set(1, 0, 0, 0); laserState.prog = null;
    runners.forEach((R, i) => { R.on = false; R.sk.root.visible = false; R.spawn = ut + i * 0.85; R.a = 0; R.p.x = GATE.x; R.p.z = GATE.z - 1.5; R.p.vx = R.p.vz = 0; });
    hornDone = true;
  }
  return { update, fx: { dim: 1 }, sound, runners, shots: SHOTS, cut: cutTo, cutAt, laser, restart, label: () => SHOTS[dir.i].name };
}
