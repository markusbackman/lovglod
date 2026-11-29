// Plan spegling i isen: scenen renderas från en speglad kamera till en halvupplöst yta
// som isens material läser med projektiva koordinater, utsmetad och fresnel-viktad.
import * as THREE from 'three';

export function setupIceReflection(world) {
  const { renderer, scene, camera } = world;
  const rt = new THREE.WebGLRenderTarget(512, 288, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, samples: 0 });
  const cam = new THREE.PerspectiveCamera();
  const uniforms = { uRefl: { value: rt.texture }, uReflMat: { value: new THREE.Matrix4() }, uReflStrength: { value: 1.25 }, uReflPx: { value: new THREE.Vector2(1 / 512, 1 / 288) } };
  const mat = world.rink.iceMat;
  mat.onBeforeCompile = sh => {
    Object.assign(sh.uniforms, uniforms);
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nuniform mat4 uReflMat; varying vec4 vReflC;')
      .replace('#include <project_vertex>', '#include <project_vertex>\nvReflC = uReflMat * modelMatrix * vec4(transformed, 1.0);');
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\nuniform sampler2D uRefl; uniform float uReflStrength; uniform vec2 uReflPx; varying vec4 vReflC;')
      .replace('#include <opaque_fragment>', `
        {
          vec2 ruv = vReflC.xy / vReflC.w;
          float rgh = roughnessFactor;
          vec3 rc = vec3(0.0); float wsum = 0.0;
          // isen smetar ut speglingen mest i höjdled
          for (int i = -3; i <= 3; i++) {
            float fi = float(i), w = exp(-fi * fi * 0.22);
            rc += texture2D(uRefl, ruv + vec2(fi * 0.6, fi * 3.2) * uReflPx * 2.6, 2.3).rgb * w; wsum += w;
          }
          rc /= wsum;
          float ndv = clamp(dot(normalize(vViewPosition), normal), 0.0, 1.0);
          float fres = 0.10 + 0.80 * pow(1.0 - ndv, 2.2);
          outgoingLight = outgoingLight * (1.0 - fres * 0.5) + min(rc, vec3(1.5)) * fres * uReflStrength;
        }
        #include <opaque_fragment>`);
  };
  mat.needsUpdate = true;

  const bias = new THREE.Matrix4().set(0.5, 0, 0, 0.5, 0, 0.5, 0, 0.5, 0, 0, 0.5, 0.5, 0, 0, 0, 1);
  const tgt = new THREE.Vector3(), dir = new THREE.Vector3();
  const hide = [];
  function render() {
    if (camera.position.y < 0.05) return;
    camera.updateMatrixWorld();
    camera.getWorldDirection(dir);
    cam.position.set(camera.position.x, -camera.position.y, camera.position.z);
    tgt.copy(camera.position).add(dir); tgt.y = -tgt.y;
    cam.up.set(camera.up.x, -camera.up.y, camera.up.z);
    cam.lookAt(tgt);
    cam.fov = camera.fov; cam.aspect = camera.aspect; cam.near = camera.near; cam.far = camera.far;
    cam.updateProjectionMatrix(); cam.updateMatrixWorld(); cam.matrixWorldInverse.copy(cam.matrixWorld).invert();
    uniforms.uReflMat.value.copy(bias).multiply(cam.projectionMatrix).multiply(cam.matrixWorldInverse);
    hide.length = 0;
    for (const o of [world.rink.ice, world.crowd.group, ...(world.reflectHide || [])]) if (o.visible) { o.visible = false; hide.push(o); }
    const auto = renderer.shadowMap.autoUpdate, tm = renderer.toneMapping;
    renderer.shadowMap.autoUpdate = false; renderer.toneMapping = THREE.NoToneMapping;
    const prev = renderer.getRenderTarget();
    renderer.setRenderTarget(rt); renderer.clear(); renderer.render(scene, cam); renderer.setRenderTarget(prev);
    renderer.shadowMap.autoUpdate = auto; renderer.toneMapping = tm;
    for (const o of hide) o.visible = true;
  }
  function setSize(w, h) { const rw = Math.max(64, Math.round(w / 2)), rh = Math.max(36, Math.round(h / 2)); rt.setSize(rw, rh); uniforms.uReflPx.value.set(1 / rw, 1 / rh); }
  return { render, setSize, uniforms, rt };
}
