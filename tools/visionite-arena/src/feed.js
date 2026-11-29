// Mediakubens levande bild: sändningskameran renderas till en liten yta var tredje bildruta.
// Två ytor turas om: kuben syns själv i bilden och får inte läsa den yta som just ritas,
// så den visar förra bilden medan nästa renderas.
import * as THREE from 'three';

export function setupFeed(world) {
  const { renderer, scene } = world;
  const mk = () => new THREE.WebGLRenderTarget(512, 288, { type: THREE.HalfFloatType, samples: 0 });
  const rts = [mk(), mk()];
  const out = { render, texture: null };
  let n = 0, w = 0;
  function render(cam) {
    if (++n % 3) return;
    const refl = world.refl.uniforms.uReflStrength, keep = refl.value, auto = renderer.shadowMap.autoUpdate, tm = renderer.toneMapping;
    refl.value = 0; renderer.shadowMap.autoUpdate = false; renderer.toneMapping = THREE.NoToneMapping;
    const aspect = cam.aspect; cam.aspect = 16 / 9; cam.updateProjectionMatrix();
    const prev = renderer.getRenderTarget(), rt = rts[w];
    renderer.setRenderTarget(rt); renderer.clear(); renderer.render(scene, cam); renderer.setRenderTarget(prev);
    cam.aspect = aspect; cam.updateProjectionMatrix();
    refl.value = keep; renderer.shadowMap.autoUpdate = auto; renderer.toneMapping = tm;
    out.texture = rt.texture; w ^= 1;
    if (world.cube) world.cube.setFeed(rt.texture);
  }
  return out;
}
