// Filmen "Visionite Arena": den tomma arenan, inmarschen och matchen som Löven vinner.
// Bilderna spelas in med fast tidssteg och sparas i shots/ via utvecklingsservern:
//   index.html:  const f = await import('/src/film.js'); await f.tomArena();   → shots/va1_0000.jpg …
//   intro.html:  const f = await import('/src/film.js'); await f.inmarsch();    → shots/va2_0000.jpg …
//   index.html:  const f = await import('/src/film.js'); await f.slutskylt();   → shots/va9_0000.jpg …
// Matchscenerna är Derbykvällens klipp (kv2, kv4 från clip.js derbyKvall()). Filmen sätts ihop av
// tools/visionite-arena/film/bygg_film.py.
import * as THREE from 'three';

const W = 1920, H = 1080, FPS = 30, DT = 1 / FPS, EM = W * 0.0122;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const smooth = (a, b, v) => { const t = Math.min(1, Math.max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); };
const lerp = (a, b, u) => a + (b - a) * u;
const ease = u => u * u * (3 - 2 * u);

const out = document.createElement('canvas'); out.width = W; out.height = H;
const g = out.getContext('2d');
const crest = new Image(); crest.src = 'assets/bjorkloven.svg';

async function ready() {
  await document.fonts.load('700 40px Antonio'); await document.fonts.load('600 20px Barlow');
  while (!world.show) await sleep(200);
  while (!crest.complete) await sleep(50);
  world.renderer.setAnimationLoop(null); world.renderer.setPixelRatio(1); world.resize(W, H);
  document.getElementById('ui')?.classList.add('hide');
  document.getElementById('tv')?.style.setProperty('display', 'none');
  world.manualCam = true;
}
function aim(p, q, fov) {
  const c = world.camera; c.up.set(0, 1, 0); c.position.set(...p); c.lookAt(...q);
  if (c.fov !== fov) { c.fov = fov; c.updateProjectionMatrix(); }
}
// Titel nere till vänster i klubbens stil: grön skylt med gul list, glider in och ut.
function title(T, t0, t1, big, small) {
  if (T < t0 || T > t1) return;
  const kin = 1 - Math.pow(1 - smooth(t0, t0 + 0.5, T), 3), kout = smooth(t1 - 0.4, t1, T);
  g.font = `700 ${2.6 * EM}px Antonio`; const bw = g.measureText(big).width;
  g.font = `600 ${EM}px Barlow`; const sw = g.measureText(small).width * 1.08;
  const w = Math.max(bw, sw) + 3.2 * EM, h = 4.8 * EM, x = 3.2 * EM, y = H - 3.4 * EM - h + (1 - kin) * (h + 3.6 * EM);
  g.save(); g.globalAlpha = 1 - kout;
  g.shadowColor = 'rgba(0,0,0,.5)'; g.shadowBlur = 1.4 * EM; g.shadowOffsetY = 0.3 * EM;
  g.fillStyle = '#124734'; g.fillRect(x, y, w, h); g.shadowColor = 'transparent';
  g.fillStyle = '#ffd000'; g.fillRect(x, y, 0.45 * EM, h);
  g.textBaseline = 'middle'; g.textAlign = 'left';
  g.font = `700 ${2.6 * EM}px Antonio`; g.fillStyle = '#fff'; g.fillText(big, x + 1.6 * EM, y + 2.1 * EM);
  g.font = `600 ${EM}px Barlow`; g.fillStyle = '#ffd000'; g.letterSpacing = '0.06em'; g.fillText(small, x + 1.6 * EM, y + 3.85 * EM); g.letterSpacing = '0px';
  g.restore();
}
async function put(name, n) {
  await fetch(`/shot?name=${name}_${String(n).padStart(4, '0')}`, { method: 'POST', body: out.toDataURL('image/jpeg', 0.94) });
}

// ── 1) den tomma arenan: inga spelare, ingen publik, kameran går runt hallen ──
export async function tomArena({ secs = 14 } = {}) {
  await ready();
  const S = world.show, scene = world.scene;
  S.skaters.forEach(s => scene.remove(s.root));
  world.crowd.group.visible = false;
  scene.traverse(o => {
    if (o.isMesh && o.geometry?.parameters?.radiusTop === 0.038) o.visible = false;                    // pucken
    if (o.isInstancedMesh && o.material?.isMeshBasicMaterial && o.material.transparent && o.parent === scene) o.visible = false;   // skuggfläckarna
    if (o.isGroup && o.children[0]?.geometry?.parameters?.radiusTop === 0.018) o.visible = false;      // flaggorna
  });
  // spelarna och ledarna i båsen (bakade nät bakom sargen på −z-sidan)
  const box = new THREE.Box3();
  scene.children.forEach(o => {
    if (!o.isMesh || o.matrixAutoUpdate) return;
    box.setFromObject(o);
    if (box.max.y < 2.4 && box.min.z > -17 && box.max.z < -14.5 && box.max.x - box.min.x < 12) o.visible = false;
  });
  let t = 0;
  const N = secs * FPS;
  for (let i = 0; i < N; i++) {
    // längs långsidan ovanför läktaren, från Green Devils-hörnet mot östra hörnet (utanför målnäten)
    const u = ease(i / (N - 1)), a = lerp(2.15, 0.85, u);
    aim([Math.cos(a) * 30, lerp(10.6, 8.8, u), Math.sin(a) * 23], [lerp(-4, 4, u), 2.4, -7], lerp(60, 54, u));
    t += DT; world.step(t, DT);
    g.drawImage(world.renderer.domElement, 0, 0, W, H);
    title(i * DT, 2.0, 8.5, 'VISIONITE ARENA', 'UMEÅ · HEMMA HOS IF BJÖRKLÖVEN');
    await put('va1', i);
  }
  console.log('tom arena klar', N);
  return N;
}

// ── 2) inmarschen: hallen släckt, grönt och gult ljus, laget kommer ut, kameran går runt ──
export async function inmarsch({ secs = 20, ut = 1.4 } = {}) {
  await ready();
  while (!world.show.restart) await sleep(100);
  const S = world.show;
  S.restart(ut);
  const pack = new THREE.Vector3(-14, 0, -6), C = new THREE.Vector3();
  let t = 0;
  const N = secs * FPS;
  for (let i = 0; i < N; i++) {
    const T = i * DT, u = ease(i / (N - 1));
    S.cut(0);                                            // intro.js egen bildregi står still: inga egna lasrar
    if (i === Math.round(5 * FPS)) S.laser('fan', 6.5);
    if (i === Math.round(12.5 * FPS)) S.laser('travel', 7.2);
    let n = 0; C.set(0, 0, 0);
    for (const R of S.runners) if (R.on) { C.x += R.p.x; C.z += R.p.z; n++; }
    if (n) { C.divideScalar(n); pack.lerp(C, 1 - Math.exp(-DT * 0.8)); }
    const a = lerp(-1.75, 0.55, u), cx = lerp(-6, -2, u);
    aim([cx + Math.cos(a) * 32, lerp(10.6, 8.4, smooth(0, 0.6, u)) + 1.4 * smooth(0.6, 1, u), Math.sin(a) * 21.5],
        [lerp(pack.x, -4, 0.25), 0.6, pack.z * 0.6], lerp(48, 56, u));
    t += DT; world.step(t, DT);
    g.drawImage(world.renderer.domElement, 0, 0, W, H);
    title(T, 4.2, 10.5, 'BJÖRKLÖVEN ÄR PÅ ISEN', 'BJÖRKLÖVEN – SKELLEFTEÅ AIK · VISIONITE ARENA');
    await put('va2', i);
  }
  console.log('inmarsch klar', N);
  return N;
}

// ── slutskylten: grönt, märket och resultatet ──
export async function slutskylt({ secs = 5 } = {}) {
  await document.fonts.load('700 40px Antonio'); await document.fonts.load('600 20px Barlow');
  while (!crest.complete) await sleep(50);
  const N = secs * FPS;
  for (let i = 0; i < N; i++) {
    const T = i * DT, k = smooth(0, 0.8, T), k2 = smooth(0.6, 1.4, T);
    const gr = g.createRadialGradient(W / 2, H * 0.42, 50, W / 2, H / 2, W * 0.7);
    gr.addColorStop(0, '#1a5c43'); gr.addColorStop(1, '#0a2e22'); g.fillStyle = gr; g.fillRect(0, 0, W, H);
    const s = H * 0.34 * (0.92 + 0.08 * k);
    g.globalAlpha = k; g.drawImage(crest, W / 2 - s / 2, H * 0.36 - s / 2, s, s);
    g.globalAlpha = k2; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.font = `700 ${H * 0.095}px Antonio`; g.fillStyle = '#ffd000'; g.fillText('LÖVEN VANN', W / 2, H * 0.66);
    g.font = `600 ${H * 0.036}px Barlow`; g.fillStyle = '#fff'; g.letterSpacing = '0.12em';
    g.fillText('BJÖRKLÖVEN 2–1 SKELLEFTEÅ AIK · VISIONITE ARENA', W / 2, H * 0.76); g.letterSpacing = '0px';
    g.globalAlpha = 1;
    await put('va9', i);
  }
  return N;
}
