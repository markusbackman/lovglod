import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { loadAssets } from './textures.js';
import { makeMaterials, buildArena } from './arena.js';
import { buildRink } from './rink.js';
import { buildCrowd } from './crowd.js';
import { setupIceReflection } from './reflect.js';
import { setupFeed } from './feed.js';
import { buildCube } from './cube.js';

const canvas = document.getElementById('c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0b0d0e);
const camera = new THREE.PerspectiveCamera(40, 16 / 9, 0.3, 400);
camera.position.set(-4, 13, 30); camera.lookAt(2, 2, 0);

// ── ljus ──
const lights = {};
lights.hemi = new THREE.HemisphereLight(0xfff8ee, 0xd6c29a, 0.95); scene.add(lights.hemi);
lights.key = new THREE.DirectionalLight(0xffffff, 1.45); lights.key.position.set(-7, 36, 15); scene.add(lights.key);
lights.key.castShadow = true;
Object.assign(lights.key.shadow.camera, { left: -34, right: 34, top: 20, bottom: -20, near: 5, far: 70 });
lights.key.shadow.camera.updateProjectionMatrix();
lights.key.shadow.mapSize.set(2048, 2048); lights.key.shadow.radius = 3.5; lights.key.shadow.bias = -0.0004; lights.key.shadow.intensity = 0.72;
lights.fillA = new THREE.DirectionalLight(0xffffff, 0.35); lights.fillA.position.set(-30, 18, 30); scene.add(lights.fillA);
lights.fillB = new THREE.DirectionalLight(0xffffff, 0.35); lights.fillB.position.set(30, 18, -30); scene.add(lights.fillB);

const composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: 4 }));
const renderPass = new RenderPass(scene, camera);
const bloom = new UnrealBloomPass(new THREE.Vector2(256, 256), 0.22, 0.6, 2.2);
composer.addPass(renderPass); composer.addPass(bloom); composer.addPass(new OutputPass());

const world = { scene, camera, renderer, lights, composer, bloom };
window.world = world;

const stage = document.getElementById('stage');
function resize(w, h) {
  if (!w) {                                   // 16:9-ruta som ryms i fönstret
    w = innerWidth; h = Math.round(w * 9 / 16);
    if (h > innerHeight) { h = innerHeight; w = Math.round(h * 16 / 9); }
    stage.style.width = w + 'px'; stage.style.height = h + 'px';
  }
  renderer.setSize(w, h, false); composer.setSize(w, h);
  camera.aspect = w / h; camera.updateProjectionMatrix();
  if (world.refl) world.refl.setSize(w * renderer.getPixelRatio(), h * renderer.getPixelRatio());
}
addEventListener('resize', () => resize());



async function init() {
  await loadAssets();
  const M = world.M = makeMaterials();
  world.rink = buildRink(scene, M);
  world.arena = buildArena(scene, M);
  world.crowd = buildCrowd(scene);
  // miljökarta för is, glas och hjälmar: en kubrendering från mittpunkten
  const cubeRT = new THREE.WebGLCubeRenderTarget(256, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter });
  const cubeCam = new THREE.CubeCamera(0.5, 200, cubeRT); cubeCam.position.set(0, 2.2, 0);
  world.rink.ice.visible = false; cubeCam.update(renderer, scene); world.rink.ice.visible = true;
  const pm = new THREE.PMREMGenerator(renderer); world.env = pm.fromCubemap(cubeRT.texture).texture; pm.dispose();
  for (const m of [world.rink.iceMat, M.glass, M.alu, M.duct]) { m.envMap = world.env; m.needsUpdate = true; }

  world.refl = setupIceReflection(world);
  world.rink.iceMat.envMapIntensity = 0.08;
  world.cube = buildCube(world);              // efter miljökartan: kuben ska inte färga figurernas ljus uppifrån
  world.feed = setupFeed(world);
  renderer.info.autoReset = false;

  const mod = await import(window.SHOW_MODULE || './show.js').catch(e => { console.warn('show.js saknas ännu', e); return null; });
  if (mod) world.show = await mod.startShow(world);

  resize();
  document.getElementById('loading').classList.add('done');
  renderer.setAnimationLoop(frame);
}

const clock = new THREE.Clock();
let fpsT = 0, fpsN = 0; world.fps = 0;
function frame() {
  const dt = Math.min(clock.getDelta(), 0.05), t = clock.elapsedTime;
  step(t, dt);
}
// Ett steg med given tid: används av frame() och av filmrenderingen (world.step) med fast tidssteg.
function step(t, dt) {
  world.crowd.update(t, dt);
  world.rink.sargLed.update(dt); world.arena.ribbon.update(dt);
  if (world.show) world.show.update(t, dt);
  world.cube.update(t, dt);
  renderer.info.reset();
  world.refl.render();
  if (world.broadcastCam) world.feed.render(world.broadcastCam);
  composer.render();
  fpsT += dt; fpsN++;
  if (fpsT > 0.5) { world.fps = Math.round(fpsN / fpsT); fpsT = 0; fpsN = 0; const s = document.getElementById('stat'); if (s) s.textContent = `${world.fps} fps · ${renderer.info.render.calls} anrop · ${(renderer.info.render.triangles / 1e3 | 0)}k tri · ${world.crowd.count} åskådare` + (world.show ? ' · ' + world.show.label() : ''); }
}

// Skärmbild till shots/<name>.jpg via utvecklingsservern.
window.__shot = async (name, w = 1600, h = 900) => {
  const pr = renderer.getPixelRatio(); renderer.setPixelRatio(1); resize(w, h);
  if (world.show) world.show.update(clock.elapsedTime, 0);
  world.cube.update(clock.elapsedTime, 0);
  world.refl.render();
  composer.render();
  const data = canvas.toDataURL('image/jpeg', 0.9);
  renderer.setPixelRatio(pr); resize();
  const res = await fetch('/shot?name=' + name, { method: 'POST', body: data });
  return res.text();
};
world.step = step; world.resize = resize;
window.__cam = (px, py, pz, tx, ty, tz, fov = 40) => { camera.up.set(0, 1, 0); camera.position.set(px, py, pz); camera.lookAt(tx, ty, tz); camera.fov = fov; camera.updateProjectionMatrix(); world.manualCam = true; };

init().catch(e => { console.error(e); document.getElementById('loading').textContent = 'Fel: ' + e.message; });
