const ROOT = decodeURIComponent(new URL('../src/', import.meta.url).pathname);
const THREE = await import('three');
const { Skater } = await import(ROOT + 'players.js');
const { B, D } = await import(ROOT + 'body.js');
const DEG = 180 / Math.PI, TAU = Math.PI * 2;
const Z = { x: 0, z: 0, h: 0, t: 0, speed: 0, phase: 0, effort: 0, roll: 0, crouch: 0, carry: 0, cw: 0, shoot: -1, cele: 0, butterfly: 0, look: 0, sit: 0, mdir: 0, turn: 0, accel: 0, brake: 0, cross: 0, hands: 1, act: 0, aim: 0, sig: 0, sigT: 0, gmove: 0, reach: 0 };
const sk = new Skater('home', 10, 'N', { hand: 1 }); const m4 = new THREE.Matrix4(), a = new THREE.Vector3(), b = new THREE.Vector3();
const wp = (bone, x, y, z, out) => out.set(x, y, z).applyMatrix4(m4.multiplyMatrices(sk.bones[bone].matrixWorld, sk.skeleton.boneInverses[bone]));
for (const [spd, eff, acc] of [[3, 1, 0], [3, 1, 6], [1.5, 1, 6], [5, 0.6, 0], [8.5, 1, 0]]) {
  const dt = 1 / 240, sm = (x0, x1, x) => { const t = Math.min(1, Math.max(0, (x - x0) / (x1 - x0))); return t * t * (3 - 2 * t); };
  const f = 2.1 + 1.7 * Math.min(1, acc / 6) * (1 - sm(5, 9, spd)) + 0.5 * sm(6, 9, spd);
  let ph = 0, x = 0, pA = null, pB = null, wA = 0, wB = 0, uA = 0, uB = 0, rollMax = 0, shift = 0, yawMax = 0;
  for (let k = 0; k < 960; k++) {
    ph += dt * Math.PI * f; x += spd * dt; sk.pose({ ...Z, z: x, speed: spd, effort: eff, accel: acc, phase: ph }); sk.root.updateMatrixWorld(true);
    const K = sk.K, u = (ph / TAU) % 1, yaw = K.yaw[0];
    // (A) planned path: ankle + 5 cm along the toe direction, world
    const A = new THREE.Vector3(K.foot[0].x + 0.05 * Math.sin(yaw), 0, x + K.foot[0].z + 0.05 * Math.cos(yaw));
    // (B) actual runner mid on the mesh
    wp(B.footL, D.HIPX, 0, -0.09, a); wp(B.footL, D.HIPX, 0, 0.19, b); const on = Math.max(a.y, b.y) < 0.006; const Bm = new THREE.Vector3((a.x + b.x) / 2, 0, (a.z + b.z) / 2); const dir = new THREE.Vector3(b.x - a.x, 0, b.z - a.z).normalize();
    if (pA && on && u > 0.0 && u < 0.5) {
      const vA = A.clone().sub(pA).divideScalar(dt), vB = Bm.clone().sub(pB).divideScalar(dt);
      const sA = Math.abs(Math.atan2(vA.x * dir.z - vA.z * dir.x, vA.x * dir.x + vA.z * dir.z)) * DEG, sB = Math.abs(Math.atan2(vB.x * dir.z - vB.z * dir.x, vB.x * dir.x + vB.z * dir.z)) * DEG;
      if (sA > wA) { wA = sA; uA = u; } if (sB > wB) { wB = sB; uB = u; }
      shift = Math.max(shift, Math.hypot(Bm.x - A.x, Bm.z - A.z)); yawMax = Math.max(yawMax, Math.abs(yaw) * DEG);
    }
    pA = A; pB = Bm;
  }
  console.log(`v=${spd} eff=${eff} acc=${acc} f=${f.toFixed(2)}/s: slip of planned path ${wA.toFixed(1)}° (u=${uA.toFixed(2)}), slip of the real runner ${wB.toFixed(1)}° (u=${uB.toFixed(2)}); runner mid is up to ${(shift * 100).toFixed(1)} cm from the planned point; max turn-out ${yawMax.toFixed(0)}°`);
}
