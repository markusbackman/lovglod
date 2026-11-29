// Spelare, målvakter och domare: ett skinnat nät per figur (se body.js) och en pose som räknas om varje
// bildruta ur ett litet tillstånd. Inget minne mellan bildrutorna: samma tillstånd ger samma pose, så
// repriserna blir exakta. Modellen tittar mot +z, vänster sida är +x, hand = +1 betyder bladet till vänster.
//
// Lagren i pose(): 1) åkstil (framåt, baklänges, översteg, tvärstopp, stilla) 2) skridskornas banor på isen
// 3) bäckenet över stödfoten 4) ben med IK 5) rygg och huvud 6) klubba och armar 7) skott, passningar,
// målgester och domartecken ovanpå 8) småliv: andning, viktskiften, tröjans nederkant, skaftets böjning.
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { TEAMS, jerseyAtlas, kitAtlas, kitRoughness } from './textures.js';
import { clamp, lerp, smooth, rng, RW } from './geo.js';
import { BENCH } from './rink.js';
import { buildBody, B, NB, D } from './body.js';
import { posture, restKind } from './gait.js';

const TAU = Math.PI * 2, DEG = Math.PI / 180, DU = 0.004;
const sat = v => v < 0 ? 0 : v > 1 ? 1 : v;
const frac = v => v - Math.floor(v);
// Riktning mot ett mål, vikt så att den är kontinuerlig även när målet hamnar rakt bakom (±π).
const fold = a => Math.abs(a) <= 1.3 ? a : Math.sign(a) * 1.3 * (Math.PI - Math.min(Math.abs(a), Math.PI)) / (Math.PI - 1.3);
const V = () => new THREE.Vector3(), Q = () => new THREE.Quaternion();
const UP = new THREE.Vector3(0, 1, 0);
const TH2 = D.THIGH * D.THIGH, SH2 = D.SHIN * D.SHIN, LEG = D.THIGH + D.SHIN - 0.004, ARM = D.UARM + D.FARM;

// ── material ──
const BODIES = {}, KITS = {}, JERSEYS = new Map(), EXTRA = [];
let ENV = null, ENVK = 0.9;
const VISOR = new THREE.MeshStandardMaterial({ color: 0xeaf2f6, transparent: true, opacity: 0.28, roughness: 0.05, metalness: 0, side: THREE.DoubleSide, depthWrite: false });
const body = kind => BODIES[kind] || (BODIES[kind] = buildBody(kind));
const lit = m => { m.envMap = ENV; m.envMapIntensity = ENVK; return m; };
// Hallens miljökarta på figurerna: takets ljus fyller skuggsidan och ger hjälm och visir en glans.
// Anropas en gång med kartan och sedan med bara styrkan när ljuset i hallen ändras (målshowen).
export function characterLight(env, k = ENVK) {
  const fresh = env !== undefined && env !== ENV; if (fresh) ENV = env; ENVK = k;
  const all = [VISOR, ...Object.values(KITS), ...EXTRA]; for (const e of JERSEYS.values()) all.push(e.mat);
  for (const m of all) { m.envMap = ENV; m.envMapIntensity = k * (m === VISOR ? 1.6 : 1); if (fresh) m.needsUpdate = true; }
}
function kitMat(key, cage) {
  const k = key + (cage ? '+' : '');
  return KITS[k] || (KITS[k] = lit(new THREE.MeshStandardMaterial({ map: kitAtlas(TEAMS[key]), roughnessMap: kitRoughness(), roughness: 1, metalness: 0, vertexColors: true, alphaTest: cage ? 0.5 : 0 })));
}
// En tröja per identitet. De som inte längre används städas bort när det blir för många.
function jerseyMat(teamKey, number, name, armband) {
  const key = teamKey + '|' + number + '|' + name + '|' + (armband ? 1 : 0);
  let e = JERSEYS.get(key);
  if (!e) {
    e = { key, used: 0, mat: lit(new THREE.MeshStandardMaterial({ map: jerseyAtlas(TEAMS[teamKey], number, name, { armband }), roughness: 0.82, metalness: 0, vertexColors: true })) };
    JERSEYS.set(key, e);
    if (JERSEYS.size > 30) for (const [k, o] of JERSEYS) { if (JERSEYS.size <= 24) break; if (!o.used && o !== e) { o.mat.map.dispose(); o.mat.dispose(); JERSEYS.delete(k); } }
  }
  return e;
}

// ── vektorhjälp (inga nya objekt per bildruta) ──
const _m = new THREE.Matrix4(), _e = new THREE.Euler(), bX = V(), bY = V(), bZ = V();
const a1 = V(), a2 = V(), a3 = V(), a4 = V(), a5 = V(), a6 = V(), a7 = V(), a8 = V(), a9 = V(), a0 = V(), q1 = Q(), q2 = Q();
// Kvaternion ur en längdaxel y och en ungefärlig framåtriktning.
function basis(q, y, zh) {
  bY.copy(y).normalize();
  bZ.copy(zh).addScaledVector(bY, -zh.dot(bY));
  if (bZ.lengthSq() < 1e-8) { bZ.set(0, 0, 1).addScaledVector(bY, -bY.z); if (bZ.lengthSq() < 1e-8) bZ.set(1, 0, 0); }
  bZ.normalize(); bX.crossVectors(bY, bZ);
  return q.setFromRotationMatrix(_m.makeBasis(bX, bY, bZ));
}
// Kvaternion ur en längdaxel y och ledens gångjärnsaxel x (som alltid är vinkelrät mot lemmen, så den kan inte slå över).
function hinge(q, y, x) {
  bY.copy(y).normalize();
  bX.copy(x).addScaledVector(bY, -x.dot(bY));
  if (bX.lengthSq() < 1e-8) { bX.set(1, 0, 0).addScaledVector(bY, -bY.x); if (bX.lengthSq() < 1e-8) bX.set(0, 0, 1); }
  bX.normalize(); bZ.crossVectors(bX, bY);
  return q.setFromRotationMatrix(_m.makeBasis(bX, bY, bZ));
}
const euler = (q, x, y, z) => q.setFromEuler(_e.set(x, y, z, 'YXZ'));
// Tvåledad lem: o = rot, t = mål (flyttas om det ligger utom räckhåll), pole = åt vilket håll leden ska peka.
// Leden hamnar i j och dess riktning (vinkelrätt mot lemmen) i kd.
const ikd = V();
function ik2(o, t, L1, L2, pole, j, kd) {
  ikd.subVectors(t, o); let Dn = ikd.length();
  const max = L1 + L2 - 0.003, min = Math.abs(L1 - L2) + 0.03;
  if (Dn < 1e-6) { ikd.set(0, -1, 0); Dn = 1; }
  if (Dn > max) { ikd.multiplyScalar(max / Dn); Dn = max; t.copy(o).add(ikd); }
  else if (Dn < min) { ikd.multiplyScalar(min / Dn); Dn = min; t.copy(o).add(ikd); }
  ikd.divideScalar(Dn);
  const a = (L1 * L1 - L2 * L2 + Dn * Dn) / (2 * Dn), h = Math.sqrt(Math.max(0, L1 * L1 - a * a));
  kd.copy(pole).addScaledVector(ikd, -pole.dot(ikd));
  if (kd.lengthSq() < 1e-8) { kd.set(0, 0, 1).addScaledVector(ikd, -ikd.z); if (kd.lengthSq() < 1e-8) kd.set(1, 0, 0); }
  kd.normalize();
  j.copy(o).addScaledVector(ikd, a).addScaledVector(kd, h);
}
// Armbågens håll för en arm som pekar åt d (enhetsvektor): ett fält utan hopp över hela klotet utom i den enda
// riktningen N, som väljs dit handen aldrig når (bakom och ovanför axeln). c ⊥ N är armbågens håll när armen pekar
// rakt bort från N. (En fast "pol" duger inte: den blir obestämd både när armen pekar längs den och rakt emot den,
// och en hand på klubban hinner med båda – bakom axeln i tekningen, framför magen i skottet.)
function elbowDir(out, d, N, c) { const h = d.dot(N), k = d.dot(c); return out.copy(c).multiplyScalar(1 - h).addScaledVector(N, k).addScaledVector(d, -k); }
// vinkel i 0..π med ändarna mjukade (lutningen mot sin cosinus begränsad till 2/R0), så att en vinkel ur acos inte rycker vid ±1
const R0 = 0.5, softEnd = a => a * a / Math.sqrt(a * a + R0 * R0), softEnds = a => Math.PI - softEnd(Math.PI - softEnd(a));
// samma, men mjukare vid noll (skaftet nära bladets egen vinkel, där klubban hålls mest): lutningen begränsad till 2/0,8
const softLow = a => Math.PI - softEnd(Math.PI - a * a / Math.sqrt(a * a + 0.64));

// Ben: skenan ska stå kvar på isen. Räcker inte benet dras foten in längs isen i stället för att lyftas.
function legIK(hip, A, pole, knee, kd) {
  const dy = hip.y - A.y, hx = A.x - hip.x, hz = A.z - hip.z, hh = hx * hx + hz * hz, lim = LEG * LEG - dy * dy;
  if (hh > lim && lim > 1e-4) { const k = Math.sqrt(lim / hh); A.x = hip.x + hx * k; A.z = hip.z + hz * k; }
  ik2(hip, A, D.THIGH, D.SHIN, pole, knee, kd);
}

// Skridskons bana för ett ben, i kroppens ram. u = benets cykel 0..1:
// glid 0.92→0.15, frånskjut 0.15→0.50, tåavlyft 0.50→0.56, återföring 0.56→0.92 (58 % av tiden på isen).
// xa/za = där foten landar, xe/ze = hur långt ut och bak frånskjutet når, S = skärets storlek, wB = andel baklängesåkning.
function stride(u, S, wB, xa, xe, za, ze, o) {
  const xb = xa + 0.02, zb = za - 0.04, xE = xb + (xe - xb) * S, zE = zb - ze * S;
  let x, z, y = 0, pitch = 0, push = 0;
  if (u < 0.15 || u >= 0.92) { const k = (u < 0.15 ? u + 0.08 : u - 0.92) / 0.23; x = xa + 0.02 * k; z = za - 0.04 * k; }
  else if (u < 0.50) { const k = (u - 0.15) / 0.35, e = k * k * (2 - k); x = xb + (xE - xb) * e; z = zb + (zE - zb) * e; push = smooth(0, 0.3, k); }
  else {
    const r = (u - 0.50) / 0.42, r2 = r * r, r3 = r2 * r, h00 = 2 * r3 - 3 * r2 + 1, h10 = r3 - 2 * r2 + r, h01 = 3 * r2 - 2 * r3, h11 = r3 - r2;
    x = h00 * xE + h10 * 1.2 * (xE - xb) + h01 * xa + h11 * 0.0365;
    z = h00 * zE + h10 * 1.2 * (zE - zb) + h01 * za - h11 * 0.073;
    pitch = -0.45 * S * smooth(0, 0.22, r) * (1 - smooth(0.34, 0.80, r));          // tån sist från isen
    y = 0.19 * Math.sin(-pitch) + 0.09 * Math.sqrt(S) * Math.sin(Math.PI * sat((r - 0.143) / 0.857));
    push = 1 - smooth(0.05, 0.5, r);
  }
  if (wB > 0) {
    // baklänges: C-skär, båda skenorna på isen hela tiden
    let xc, zc; const k = u / 0.55;
    if (k < 1) { const c = Math.sin(Math.PI * k); xc = 0.20 + 0.31 * S * c * c; zc = -0.05 + 0.16 * (0.3 + 0.7 * S) * smooth(0, 1, k); }
    else { xc = 0.20; zc = -0.05 + 0.16 * (0.3 + 0.7 * S) * (1 - smooth(0, 1, (u - 0.55) / 0.45)); }
    x = lerp(x, xc, wB); z = lerp(z, zc, wB); y *= 1 - wB; pitch *= 1 - wB; push *= 1 - wB;
  }
  o.x = x; o.y = y; o.z = z; o.pitch = pitch; o.push = push;
}
const P0 = {}, P1 = {}, P2 = { x: 0, z: 0, push: 0 }, PT = { flex: 0, lean: 0 };

// ── klubbans och armarnas grundmått ──
// Tophanden sitter framför sin egen höft (TX åt sin sida, TZ framför bäckenleden, TY över den) och bladet snett
// framför på klubbsidan (BX, BZ från bäckenet). Klubban är lång – 1,42 m från hälen till tophanden – så bladet
// hamnar en dryg meter från tophanden vart den än pekar; därför ligger handen långt ut på sin sida och bladet
// brett på den andra, annars måste händerna in mot mitten för att nå. WANT = nedre handens avstånd från tophanden.
// Pucken förs av samma skäl en bit längre ut åt klubbsidan (CX, CZ) än spelets puckläge (0,34; 1,05); bladet går dit
// först när skottet eller passningen laddas.
const TX = 0.265, TZ = 0.34, TY = 0.03, TXC = 0.27, TZC = 0.20, BX = 0.66, BZ = 0.76, CX = 0.52, CZ = 0.97, LEAD = 0.6, WANT = 0.47, WANTC = 0.53, DMIN = 0.36, REACH = D.UARM + D.FARM + 0.05;

// En handlings kurvor vid klockslaget u (0..1): bladets väg (AP), tophandens plats (tx åt sin sida, ty över
// bäckenleden, tz framför den – i åkriktningens ram – med vikten tk), bålens vridning, tyngdöverföringen och hur klubban kupas och böjs.
// Skott och passningar slutar i sitt avslut (u = 1); spelet låter sedan avslutet tona ut (fälten fol, folA).
// (tx: + åt vänster)
const AC = () => ({ AP: V(), w: 0, tw: 0, lean: 0, kick: 0, pz: 0, cup: 0, slide: 0, flex: 0, hands: 1, hold: 0, bside: 1, head: 0, flexK: 0, stance: 0, step: 0, shot: 0, tk: 0, tx: 0, ty: 0, tz: 0, up: 0 });
const ACT = AC(), FOL = AC();
function actCurve(o, act, u, hd, aim, aimRaw) {
  const relX = hd * 0.34, relZ = 1.05, AP = o.AP;       // släppunkten: där pucken lämnar bladet, samma punkt som i spelet
  const ac = hd > 0 ? clamp(aim, -0.8, 0.6) : clamp(aim, -0.6, 0.8), dx = Math.sin(ac), dz = Math.cos(ac), ox = Math.cos(ac), oz = -Math.sin(ac);
  o.w = 0; o.tw = 0; o.lean = 0; o.kick = 0; o.pz = 0; o.cup = 0; o.slide = 0; o.flex = 0; o.hands = 1; o.hold = 0; o.bside = 1; o.head = 0; o.flexK = 0; o.stance = 0; o.step = 0; o.shot = 0; o.tk = 0; o.tx = -hd * TX; o.ty = TY; o.tz = TZ; o.up = 0;
  if (act === 1) {
    // handledsskott: pucken dras bakåt på klubbsidan medan tophanden går fram och upp, bort från bröstet; i svepet
    // trycker den nedre handen igenom och tophanden dras tillbaka mot höften; avslutet pekar på målet med raka armar
    const k1 = smooth(0, 0.36, u), k2 = Math.pow(sat((u - 0.36) / 0.26), 1.4), k3 = smooth(0.62, 1.0, u);
    // (pucken går i en båge utanför kroppen, inte rakt längs skridskorna: klubban är lång, och handen ska inte behöva vika undan åt sidan)
    const lxp = relX - dx * 1.10 + ox * hd * 0.46, lzp = relZ - dz * 1.10 + oz * hd * 0.46, cxp = (relX + lxp) / 2 + ox * hd * 0.26, czp = (relZ + lzp) / 2 + oz * hd * 0.26;
    if (u < 0.62) { const k = u < 0.36 ? k1 : 1 - k2, a = (1 - k) * (1 - k), b = 2 * k * (1 - k), c = k * k; AP.set(a * relX + b * cxp + c * lxp, 0, a * relZ + b * czp + c * lzp); }
    else AP.set(relX + dx * 0.95 * k3 - ox * hd * 0.24 * k3, 0.50 * k3, relZ + dz * 0.95 * k3);
    o.w = smooth(0, 0.15, u); o.tw = hd * lerp(0.62 * k1, -0.72, smooth(0.36, 0.92, u)) + ac * 0.5; o.head = 0.8; o.shot = 1;
    o.cup = lerp(0.35 * k1, -0.35, smooth(0.5, 0.75, u)); o.slide = 0.10 * k1; o.flex = 0.09 * smooth(0.42, 0.56, u) * (1 - smooth(0.60, 0.70, u));
    o.pz = lerp(-0.07 * k1, 0.10, smooth(0.36, 0.75, u)); o.lean = 6 + 6 * smooth(0.3, 0.62, u) - 6 * k3; o.kick = smooth(0.62, 0.95, u); o.flexK = 14 - 6 * k3; o.stance = 0.30; o.step = 0.15;
    o.tx = 0; o.ty = 0.18; o.tz = 0.50; o.tk = k1; o.up = 0.08 * k1;               // laddningen: tophanden fram och upp framför bröstets mitt, bort från kroppen
    if (u >= 0.36) { const r = smooth(0.36, 0.62, u); o.tx = -hd * lerp(0, 0.27, r); o.ty = lerp(0.18, 0.10, r); o.tz = lerp(0.50, 0.14, r); o.tk = 1; o.up = 0.08 * (1 - r); }
    if (u >= 0.62) { o.tx = lerp(-hd * 0.27, dx * 0.70 - ox * hd * 0.14, k3); o.ty = lerp(0.10, 0.12, k3); o.tz = lerp(0.14, dz * 0.70 - oz * hd * 0.14, k3); o.up = 0.06 * k3; }
  } else if (act === 2) {
    // slagskott: bålen vrids mot klubbsidan och bladet förs upp bakom den med rak nedre arm; ner i isen strax bakom
    // pucken som ligger still; långt avslut i midjehöjd mot målet
    const k1 = smooth(0, 0.33, u), k2 = Math.pow(sat((u - 0.33) / 0.24), 1.6), k3 = sat((u - 0.57) / 0.05), k4 = smooth(0.62, 0.96, u);
    // bladet går i en båge runt kroppen (på klubbans längd från händerna), inte rakt genom fötterna
    const f0 = Math.atan2(relX, relZ), f1 = ac + hd * 2.32, r0 = Math.hypot(relX, relZ), sx = relX - dx * 0.25, sz = relZ - dz * 0.25, fs = Math.atan2(sx, sz), rs = Math.hypot(sx, sz);
    if (u < 0.33) { const f = lerp(f0, f1, k1), r = lerp(r0, 1.56, k1); AP.set(Math.sin(f) * r, 1.35 * Math.pow(k1, 1.5), Math.cos(f) * r); }
    else if (u < 0.57) { const f = lerp(f1, fs, k2), r = lerp(1.56, rs, k2); AP.set(Math.sin(f) * r, 1.35 * Math.pow(1 - k2, 1.3), Math.cos(f) * r); }
    else if (u < 0.62) AP.set(lerp(sx, relX, k3), 0, lerp(sz, relZ, k3));
    else AP.set(relX + dx * 1.20 * k4 - ox * hd * 0.25 * k4, 0.86 * k4, relZ + dz * 1.20 * k4);
    o.hold = smooth(0.02, 0.10, u) * (1 - smooth(0.62, 0.64, u));
    o.w = smooth(0, 0.15, u); o.tw = hd * lerp(0.95 * k1, -0.75, smooth(0.33, 0.90, u)) + ac * 0.5; o.head = 0.8; o.shot = 1;
    o.slide = lerp(0.32 * smooth(0, 0.2, u), 0.10, k4); o.flex = 0.11 * smooth(0.50, 0.58, u) * (1 - smooth(0.62, 0.72, u));
    o.pz = lerp(-0.08 * k1, 0.12, smooth(0.33, 0.75, u)); o.lean = 8 + 10 * smooth(0.33, 0.58, u) - 10 * k4; o.kick = smooth(0.66, 0.96, u); o.flexK = 24 - 12 * k4; o.stance = 0.35; o.step = 0.15;
    o.tx = hd * 0.36; o.ty = -0.04; o.tz = 0.21 + 0.16 * Math.sin(Math.PI * k1); o.tk = k1;                 // baksvingen: tophanden lågt framför klubbsidans höft (i en båge framför magen), armen sträckt tvärs över kroppen
    if (u >= 0.33) { const r = smooth(0.33, 0.60, u); o.tx = hd * lerp(0.36, -0.24, r); o.ty = lerp(-0.04, 0.08, r); o.tz = lerp(0.21, 0.18, r) + 0.16 * Math.sin(Math.PI * r); o.tk = 1; }
    if (u >= 0.62) { o.tx = lerp(-hd * 0.24, dx * 0.72 - ox * hd * 0.13, k4); o.ty = lerp(0.08, 0.14, k4); o.tz = lerp(0.18, dz * 0.72 - oz * hd * 0.13, k4); o.up = 0.06 * k4; }
  } else if (act === 3 || act === 4) {
    // passning: kort svep längs isen, bladet slutar lågt och pekar på mottagaren. Backhand: pucken dras först in
    // framför kroppen (över mot tophandens sida) och skjuts sedan ut med bladets baksida.
    const b = act === 4, px = Math.sin(aimRaw), pz = Math.cos(aimRaw), k1 = smooth(0, 0.28, u), k2 = sat((u - 0.28) / 0.22), k3 = smooth(0.5, 1.0, u), Dr = b ? 0.50 : 0.30;
    o.bside = b ? -1 : 1;
    if (u < 0.28) AP.set(relX - px * Dr * k1, 0, relZ - pz * Dr * k1);
    else if (u < 0.5) AP.set(relX - px * Dr * (1 - k2 * k2), 0, relZ - pz * Dr * (1 - k2 * k2));
    else AP.set(relX + px * 0.45 * k3, 0.08 * k3, relZ + pz * 0.45 * k3);
    o.w = smooth(0, 0.3, u); o.tw = o.bside * hd * lerp(0.22 * k1, -0.28, smooth(0.28, 0.7, u)) + aim * 0.3; o.cup = 0.25 * (1 - k3); o.lean = 7; o.head = 1;
    o.tx = -hd * (b ? 0.28 : 0.24); o.ty = 0.10; o.tz = b ? 0.30 : 0.22; o.tk = 1;
  } else if (act === 5) {
    // mottagning: bladet möter pucken, och ger efter när den kommer
    const k1 = smooth(0, 0.4, u), k2 = smooth(0.45, 0.7, u), r = 1.08 - 0.18 * k2;
    AP.set(Math.sin(aimRaw) * r * 0.7 + relX * 0.75, 0, Math.max(0.45, Math.cos(aimRaw) * r));
    o.w = k1 * (1 - smooth(0.6, 1, u)); o.cup = 0.3; o.head = 0.7;
  } else if (act === 6) {
    // pokcheck: en hand, armen sträcks rakt och bladet skjuts fram längs isen, två meter framför skridskorna
    AP.set(relX * 0.6 + Math.sin(aim) * 1.0, 0, 1.28 + 0.80 * Math.cos(aim));          // (riktningen vikt framåt: en puck bakom ryggen nås inte, och bladet får inte hamna inpå handen)
    o.w = Math.pow(Math.sin(Math.PI * u), 1.3); o.hands = 0; o.lean = 10; o.pz = 0.08; o.head = 0.6;
    o.tx = -hd * 0.16 + Math.sin(aim) * 0.30; o.ty = 0.10; o.tz = 0.42 + 0.46 * Math.max(0, Math.cos(aim)); o.tk = 1;
  } else {
    // tekningsdrag: bladet sveper bakåt förbi den egna skridskon, mot egen back
    const k = smooth(0, 0.35, u);
    AP.set(hd * (0.07 + 0.55 * k), 0, 0.62 - 0.75 * k); o.w = smooth(0, 0.15, u) * (1 - smooth(0.7, 1, u)); o.tw = -hd * 0.5 * k; o.cup = 0.3;
  }
}

export class Skater {
  constructor(teamKey, number, name, o = {}) {
    this.team = teamKey; this.number = number; this.name = name;
    this.goalie = !!o.goalie; this.hand = o.hand ?? 1;         // +1 = vänsterfattad (bladet till vänster)
    this.size = o.size ?? 1;
    this.official = teamKey === 'ref'; this.upright = !!o.upright || this.official;      // domare åker upprätt
    this.armband = !!o.armband; this.noStick = !!o.noStick || this.official;
    const kind = this.goalie ? (this.hand > 0 ? 'goalieL' : 'goalieR') : this.official ? (this.armband ? 'ref' : 'line') : 'skater';
    const bd = this.body = body(kind);
    const root = this.root = new THREE.Group(); root.scale.setScalar(this.size);
    this.bones = bd.bind.map(p => { const b = new THREE.Bone(); b.position.copy(p); root.add(b); return b; });
    const skel = this.skeleton = new THREE.Skeleton(this.bones, bd.bind.map(p => new THREE.Matrix4().makeTranslation(-p.x, -p.y, -p.z)));
    if (o.jerseyMat) this.jersey = { mat: o.jerseyMat, used: 1 }; else { this.jersey = jerseyMat(teamKey, number, name, this.armband); this.jersey.used++; }
    const mesh = this.mesh = new THREE.SkinnedMesh(bd.geometry, [this.jersey.mat, kitMat(teamKey, this.goalie)]);
    mesh.bind(skel, new THREE.Matrix4()); mesh.castShadow = true; mesh.boundingSphere = bd.geometry.boundingSphere.clone();
    root.add(mesh);
    if (bd.visor) { const v = this.visor = new THREE.Mesh(bd.visor, VISOR); v.renderOrder = 4; this.bones[B.head].add(v); }
    this.hideStick = !!o.noStick && !this.official;
    this._build();
    // arbetsminne för posen
    this.K = { P: V(), waist: V(), chest: V(), neck: V(), head: V(), hip: [V(), V()], foot: [V(), V()], knee: [V(), V()], kd: [V(), V()], yaw: [0, 0], pitch: [0, 0], pole: [V(), V()],
      sh: [V(), V()], el: [V(), V()], wr: [V(), V()], ed: [V(), V()], tgt: [V(), V()], qHand: [Q(), Q()],
      qP: Q(), qW: Q(), qC: Q(), qN: Q(), qH: Q(), qS: Q(), qB: Q(), qHem: Q(), T: V(), T0: V(), heel: V(), sd: V(), nd: V(), bd: V(), fn: V(), PB: V(), AP: V(), puck: V(), puckHold: V(), hold: 0, gw: {} };
    this.K.puck.set(this.hand * 0.34, 0, 1.05);
    this.pose({ x: 0, z: 0, h: 0, t: 0 });
  }
  _build() {
    const n = typeof this.number === 'number' ? this.number : 7;
    this.rnd = (n * 0.6180339) % 1;
    this.sw = this.goalie ? 1 : 1 + 0.06 * (((n * 0.754877) % 1) * 2 - 1);      // axelbredd ±6 %
    this.hw = this.goalie ? 1 : 1 + 0.06 * (((n * 0.569840) % 1) * 2 - 1);      // höftbredd ±6 %
    this.variant = Math.floor(this.rnd * 3) % 3;
  }

  // st: { x, z, h, t, speed, phase, effort, roll, crouch, carry, shoot, cele, butterfly, look, sit,
  //       mdir, turn, accel, brake, cross, hands, cw, act, aim, sig, sigT, gmove, reach, reachY }
  pose(st) {
    const hd = this.hand, t = st.t || 0, rnd = this.rnd, K = this.K, g = this.goalie, up = this.upright && !g;
    this.root.position.set(st.x || 0, st.y || 0, st.z || 0); this.root.rotation.y = st.h || 0;

    // ── tillstånd ──
    const v = st.speed || 0, eff = sat(st.effort || 0), md = st.mdir || 0, turn = st.turn || 0, acc = st.accel || 0;
    const roll = clamp(st.roll || 0, -0.6, 0.6), cr = g ? 0 : sat(st.crouch || 0), sit = st.sit ? 1 : 0, cele = sit ? 0 : sat(st.cele || 0);
    const bf = g ? smooth(0, 0.9, st.butterfly || 0) : 0, look = clamp(st.look || 0, -1.4, 1.4), carry = sat(st.cw ?? st.carry ?? 0);
    const actId = Math.round(st.act || 0), au = st.shoot >= 0 ? sat(st.shoot) : -1, act = au >= 0 && !g ? (actId >= 1 && actId <= 7 ? actId : 1) : 0;
    const aimRaw = st.aim || 0, aim = fold(aimRaw), sig = this.official ? Math.round(st.sig || 0) : 0, sigT = sat(st.sigT || 0);
    const folA = Math.round(st.folA || 0), wFol = st.fol >= 0 && !g && folA >= 1 && folA <= 4 ? 1 - smooth(0, 1, sat(st.fol)) : 0;      // avslutet efter ett skott eller en passning tonar ut
    const vS = st.vs ?? v, cmd = Math.cos(md), smd = Math.sin(md), moving = smooth(0.4, 2.0, vS);            // vS: utjämnad fart, så att åkstilen inte rycker
    const rest = sit || g ? 0 : sat(st.rest || 0) * (1 - smooth(1.5, 3, vS)), kind = restKind(this.number, this.official), chestTo = st.chestTo ?? 0.18 * look;

    // ── 1) åkstil ──
    const still = g || sit, mdA = Math.abs(md), wB0 = smooth(1.3, 2.2, mdA);
    const wBack = still ? 0 : wB0 * smooth(0.5, 1.5, vS);
    const wPiv = still ? 0 : 4 * wB0 * (1 - wB0) * smooth(0.5, 1.5, vS);          // vändningen mellan framåt och baklänges: båda skenorna på isen, inga skär
    const S = still ? 0 : smooth(0.04, 0.85, eff) * (1 - cr) * (1 - 0.6 * cele) * (up ? 0.85 : 1) * (1 - wPiv);
    const startF = sat(st.start ?? 0);                                                       // låst startläge (från spelet)
    const fr = lerp(2.1 + 1.6 * startF + 0.5 * smooth(6, 9, v), 1.9, wB0) * smooth(0.1, 0.35, eff);       // skär per sekund (samma som i spelet)
    // Underkroppen vrids mot färdriktningen när man åker snett mot dit man tittar (framåt eller baklänges),
    // och ställs tvärs i tvärstoppet. Benens åkstil räknas i den vridna ramen.
    const psiL = still ? 0 : smooth(0.5, 1.5, vS) * smooth(0.2, 0.7, v) * 0.75 * (clamp(md, -1.4, 1.4) * (1 - wB0) + (md - Math.sign(md) * Math.PI) * wB0) * (1 - cr);
    const mdL = md - psiL, cmL = Math.cos(mdL), smL = Math.sin(mdL), vf = v * cmL, vl = v * smL;
    const wStop = still ? 0 : sat(st.brake || 0) * (1 - cele), side = st.side < 0 ? -1 : 1;              // tvärstoppet är en låst handling: vikten kommer färdig från spelets klocka
    const wRun = still ? 0 : (1 - smooth(1.5, 3.5, v)) * (1 - wB0) * (1 - wStop) * (1 - cr) * (1 - wPiv) * (1 - cele) * Math.max(smooth(0.15, 1.0, S), smooth(0.1, 0.5, eff) * (1 - smooth(0.7, 1.5, v)));     // under 3,5 m/s: springande steg, stödfoten står still på isen
    const psiS = wStop * side * 1.4, psi = psiL + psiS, cps = Math.cos(psi), sps = Math.sin(psi);
    const lx = Math.sin(roll) * cmd, lz = -Math.sin(roll) * smd;                             // svänglutningen i kroppens ram
    const lxL = Math.sin(roll) * cmL, lzL = -Math.sin(roll) * smL, inLean = lxL >= 0 ? 1 : -1;       // ... och i benens ram
    const cross = st.cross ?? Math.sign(turn) * smooth(0.6, 1.1, Math.abs(turn)) * smooth(0.3, 0.5, eff) * smooth(2.5, 3.5, v);       // översteg: + åt vänster
    const wCross = still ? 0 : Math.min(1, Math.abs(cross)) * (1 - wBack) * smooth(0.3, 0.8, cmL), inside = cross >= 0 ? 1 : -1;
    const lead = 0.24 * smooth(0.08, 0.45, Math.abs(roll)) * (1 - 0.5 * wCross) * (1 - wBack) * moving;
    const cyc = (st.phase || 0) / TAU, uL = frac(cyc);
    const gait = S * (1 - wBack) * Math.sin(TAU * (uL - 0.2));                               // +1 när vänsterbenet skjutit färdigt
    const wKnee = cele * (actId !== 9 && this.variant === 1 ? 1 : 0) * (1 - moving * 0.3);   // målgest på ett knä
    const gm = g ? clamp(st.gmove || 0, -1, 1) : 0, reach = g ? clamp(st.reach || 0, -1, 1) : 0, ry = g ? clamp(st.reachY ?? 0.5, 0, 1.3) : 0, spin = st.spin || 0;
    { const G = K.gw; G.wRun = wRun; G.wPiv = wPiv; G.wBack = wBack; G.wStop = wStop; G.S = S; G.wCross = wCross; G.moving = moving; G.rest = rest; G.psiL = psiL; G.fr = fr; }      // posens vikter, för mätskripten

    // ── 7a) handlingarnas kurvor (läggs på längre ner) ──
    // Den pågående handlingen (vikt wA) ligger ovanpå det avslut som håller på att tona ut (vikt wF).
    let wA = 0, wF = 0;
    if (act) { actCurve(ACT, act, au, hd, aim, aimRaw); wA = ACT.w; }
    if (wFol > 0) { actCurve(FOL, folA, 1, hd, aim, aimRaw); wF = wFol * FOL.w; }
    const wF1 = wF * (1 - wA), aW = wA + wF1, mixA = k => (wA > 0 ? ACT[k] * wA : 0) + (wF1 > 0 ? FOL[k] * wF1 : 0);
    const aTw = mixA('tw'), aLean = mixA('lean'), aKick = mixA('kick'), aPz = mixA('pz'), aSlide = mixA('slide'), aFlex = mixA('flex'), aFlexK = mixA('flexK'), aStep = mixA('step'), aHead = mixA('head'), aShot = mixA('shot'), aUp = mixA('up');
    const aHands = wA > 0 ? lerp(1, ACT.hands, wA) : 1, hold = act ? ACT.hold : 0, stF = wF > 0 && FOL.stance > 0 ? wF : 0, stA = wA > 0 && ACT.stance > 0 ? wA : 0;
    const h2 = this.noStick || g || sit ? 0 : sat(st.hands ?? 1) * aHands * (1 - cele) * (1 - (kind === 1 ? rest : 0));      // två händer på klubban: bröstet vrids lite mot tophanden och klubbsidans axel sänks

    // ── 3a) bäckenets höjd och läge (behövs för att veta hur långt benen når) ──
    let flex, lean;                                   // glidknäts böjning och bålens framåtlutning, i grader
    if (st.pflex !== undefined) { flex = st.pflex; lean = st.plean; } else { posture(st, up, kind, PT); flex = PT.flex; lean = PT.lean; }
    flex = lerp(flex, 70, wStop); lean = lerp(lean, 40, wStop);                 // tvärstopp: knän 105°, bålen 40° fram över skridskorna
    flex += aFlexK; lean += aLean - 3 * carry * moving;
    if (sig === 5) lean = lerp(lean, 46 + 12 * smooth(0.62, 0.74, sigT), smooth(0, 0.25, sigT) * (1 - smooth(0.86, 1, sigT)));      // linjedomaren böjer sig inför nedsläppet, och lite till i snärten
    const idle = (1 - moving) * (1 - cr) * (1 - cele), breath = Math.sin(t * 1.7 + rnd * 9);
    const xGl = lerp(lerp(lerp(0.20, 0.09, smooth(0.1, 0.5, S)), stF ? FOL.stance : 0, stF), stA ? ACT.stance : 0, stA) + (up ? 0.01 : 0);      // glid och vila: 38 cm mellan skridskorna; i skären går foten in under kroppen
    const xs = lerp(lerp(xGl + 0.02, 0.22, wBack), 0.40, cr);
    const Lg = Math.sqrt(TH2 + SH2 + 2 * D.THIGH * D.SHIN * Math.cos(flex * DEG));
    const Hb = D.ANKLE + Math.sqrt(Math.max(Lg * Lg - Math.max(0, xs - D.HIPX) ** 2, 0.04));
    let H = Hb - 0.02 * S * (1 - wBack) * Math.cos(2 * TAU * uL) + 0.004 * breath * idle;      // lägst i frånskjutets slut
    const sway = 0.09 * S * (1 - wBack) * (1 - 0.5 * wCross) * Math.cos(TAU * (uL - 0.10)) - 0.05 * S * wBack * Math.cos(TAU * (uL - 0.275));     // över stödfoten, i benens ram
    let px = sway * cps + 0.05 * idle * clamp(1.3 * Math.sin(t * 1.57 + rnd * 20) + 0.5 * Math.sin(t * 0.61 + rnd * 7), -1, 1);       // stilla: vikten vandrar mellan benen
    let pz = 0.075 - 0.25 * Math.sin(lean * DEG) + aPz - 0.30 * cr - sway * sps;          // tekning: kroppen en bit bakom punkten
    let yawP = 8 * DEG * gait + psi * 0.9, yawC = -11 * DEG * gait + psi * 0.3 + chestTo * (1 - cele) * (1 - sit) * (1 - wStop) + aTw - hd * 0.10 * h2 * (1 - aW), pitP = 0.55, pitW = 0.90, pitC = 1.25;      // bröstet vänds mot spelet
    let hike = -6 * DEG * S * (1 - wBack) * Math.sin(TAU * uL), leanX = 0, leanZ = 0;

    // ── 2) skridskorna ──
    const sitZ = 0.43;
    for (let i = 0; i < 2; i++) {
      const s = i ? -1 : 1, F = K.foot[i];
      let fx, fz, lift = 0, pitch = 0, yaw;
      if (sit) { fx = s * 0.16; fz = sitZ + s * 0.03 + (rnd - 0.5) * 0.1; yaw = s * 0.12; }
      else if (g) {
        // målvakt: bred ställning; sidoförflyttning med små hasande steg eller T-skär; fjäril med fötterna utåt
        const sh = Math.abs(gm), ph = t * 3.6 + (i ? 0.5 : 0), ldg = s * gm > 0 ? 1 : 0;        // ldg: foten i färdriktningen
        const step = sh * (1 - bf) * Math.sin(TAU * ph);
        fx = s * (0.30 + 0.05 * step * (ldg ? 1 : -1)); fz = 0.03; lift = 0.012 * sh * (1 - bf) * Math.max(0, Math.sin(TAU * ph));
        yaw = s * lerp(0.25, 1.2, ldg * smooth(0.6, 0.95, sh));                                  // T-skär: främre foten pekar dit man ska
        fx = lerp(fx, s * (0.38 + 0.30 * Math.max(0, s * reach) * (1 - smooth(0.3, 0.55, ry))), bf);          // låga skott: benskyddet skjuts ut mot pucken fz = lerp(fz, -0.20, bf); yaw = lerp(yaw, s * 1.5, bf);
        fx += Math.sin(t * 1.3 + s) * 0.008;
      } else {
        const u = frac(cyc + (i ? 0.5 : 0)), ow = s * inside < 0 ? wCross : 0, iw = s * inside > 0 ? wCross : 0;       // ytter- och innerben i översteget
        const xa = lerp(xGl, -0.12, ow) + 0.04 * iw, za = 0.10 + 0.14 * ow;
        let xe = lerp(0.50, -0.22, iw), ze = Math.min(0.44, 0.47 * v / (fr * Math.max(S, 0.05) + 1e-3));       // foten får inte röra sig bakåt fortare än kroppen åker framåt
        // frånskjutet får inte nå längre än benet räcker från höften (annars glider skenan i sidled)
        const oh = D.HIPX * this.hw - 0.073 * S * (1 - wBack) + s * H * lxL, zh = 0.08 + (pz + sway * sps - 0.08) * cps + H * lzL, Hh = (Hb - 0.02 * S) * Math.cos(roll) - D.ANKLE * 0.9, rr = 0.93 * Math.max(LEG * LEG - Hh * Hh, 0.01);
        for (let n = 0; n < 2; n++) { const ex = xa + 0.02 + (xe - xa - 0.02) * S - oh, ez = za - 0.04 - ze * S - zh, d2 = ex * ex + ez * ez; if (d2 > rr) { const k = Math.sqrt(rr / d2); xe = xa + 0.02 + (xe - xa - 0.02) * k; ze *= k; } }
        // skenan kan bara glida längs sig själv: på isen vrids den efter sin egen fart över isen
        // (gäller när den rör sig ordentligt framåt eller bakåt; i starten ställs den 55° utåt i frånskjutet)
        const rate = fr / 2 / DU, tr = clamp(turn, -2.5, 2.5), ld = s * inLean * lead * 0.5;
        // Fotens bana i benens ram (x med tecken). I låg fart blandas springande steg in: stödfoten står still på isen
        // medan kroppen passerar över den, åt vilket håll kroppen än rör sig.
        const Lz = fr > 0.3 ? clamp(vf / fr, -0.5, 0.8) : 0, Lx = fr > 0.3 ? clamp(vl / fr, -0.35, 0.35) : 0, yawRun = lerp(0.35, 0.9, Math.max(startF, S));
        const foot = uu => {
          stride(uu, S, wBack, xa, xe, za, ze, P1);
          const k = uu < 0.5 ? 0.5 - 2 * uu : smooth(0, 1, 2 * uu - 1) - 0.5;
          P2.x = lerp(s * P1.x, s * 0.22 + Lx * k, wRun); P2.z = lerp(P1.z, 0.05 + Lz * k, wRun); P2.push = P1.push;
        };
        // Skenan kan bara glida längs sig själv: så fort den rör sig över isen vrids den efter sin egen fart.
        // Står den still (stödfoten i ett steg) är den utåtvriden för frånskjutet.
        const ground = uu => {
          // skärets del: skenan följer sin egen fart längs banan när kroppen åker ordentligt framåt eller bakåt
          stride(uu, S, wBack, xa, xe, za, ze, P1); const xs = s * P1.x, zs = P1.z, ps = P1.push; stride(frac(uu + DU), S, wBack, xa, xe, za, ze, P1);
          const wx = vl + (s * P1.x - xs) * rate + tr * (zs + ld), wz = vf + (P1.z - zs) * rate - tr * xs;
          const ys = lerp(s * (0.22 + 0.74 * ps * S), clamp(Math.atan(wx / (vf < 0 ? Math.min(wz, -0.8) : Math.max(wz, 0.8))) * s, -0.5, 1.05) * s, smooth(0.8, 2.0, Math.abs(vf)));
          if (wRun <= 0) return ys;
          // stegens del: stödfoten står still och är utåtvriden; i övergången mot glid (halvt steg, halvt skär) rör den sig
          // med en del av kroppens fart och vrids då efter den
          const rx = lerp(vl, vl - Lx * fr, wRun) + tr * (0.05 + ld), rz = lerp(vf, vf - Lz * fr, wRun) - tr * s * 0.22, sp = Math.hypot(rx, rz);
          const yr = sp < 0.2 ? s * yawRun : lerp(s * yawRun, clamp(Math.atan(rx / (rz < 0 ? Math.min(rz, -0.05) : Math.max(rz, 0.05))) * s, -0.5, 1.05) * s, smooth(0.2, 1.6, sp) * smooth(0.2, 0.6, Math.abs(rz) / sp));
          return lerp(ys, yr, wRun);
        };
        // i luften vrids den mjukt från avlyftets vinkel till landningens
        yaw = u >= 0.5 && u < 0.92 ? lerp(ground(0.4999), ground(0.92), smooth(0.05, 0.95, (u - 0.5) / 0.42)) : ground(u);
        stride(u, S, wBack, xa, xe, za, ze, P0); foot(u);
        fx = P2.x; fz = P2.z + ld; lift = lerp(P0.y, u < 0.5 ? 0 : (0.035 + 0.035 * Math.max(startF, S)) * Math.sin(Math.PI * (2 * u - 1)), wRun); pitch = P0.pitch * (1 - wRun);
        if (aStep > 0 && s === -hd) { fx += Math.sin(aim) * aStep; fz += Math.cos(aim) * aStep; }      // främre foten kliver mot målet
        { const ws = smooth(0.5, 1.2, Math.abs(spin)) * (1 - moving), c = TAU * (t * 1.25 + i * 0.5);      // vridning på stället: små steg
          if (ws > 0) { lift += 0.03 * ws * Math.max(0, Math.sin(c)); yaw -= Math.sign(spin) * 0.22 * ws * Math.cos(c); } }
        // tekning: brett och lågt
        fx = lerp(fx, s * 0.40, cr); fz = lerp(fz, -0.28 - s * hd * 0.05, cr); yaw = lerp(yaw, s * 0.38, cr);
        // tvärstopp: båda skenorna tvärs färdriktningen, underkroppen vriden
        yaw = lerp(yaw, s * 0.06, wPiv);
        if (wStop > 0) { yaw = lerp(yaw, 0, wStop); fx = lerp(fx, s * 0.25, wStop); fz = lerp(fz, 0.08 + s * side * 0.10, wStop); lift *= 1 - wStop; pitch *= 1 - wStop; }      // 50 cm isär, 20 cm förskjutna
        // från benens ram till kroppens
        { const dz = fz - 0.08, x2 = fx * cps + dz * sps; fz = 0.08 - fx * sps + dz * cps; fx = x2; yaw += psi; }
        // skottets bakre ben sträcks och lyfts
        if (aKick > 0 && s === hd) { const k = aKick; fz -= 0.42 * k; fx += s * 0.10 * k; lift += 0.22 * k; pitch -= 0.5 * k; }
        if (wKnee > 0) { if (s === hd) { fx = lerp(fx, s * 0.13, wKnee); fz = lerp(fz, -0.47, wKnee); lift = lerp(lift, 0.03, wKnee); pitch = lerp(pitch, -1.1, wKnee); yaw = lerp(yaw, 0, wKnee); } else { fx = lerp(fx, s * 0.15, wKnee); fz = lerp(fz, 0.30, wKnee); yaw = lerp(yaw, s * 0.1, wKnee); } }
      }
      // banan gäller skenans mitt (5 cm framför fotleden), så skenan vrids kring sin egen mitt
      if (!still) { fx -= 0.05 * (Math.sin(yaw) - sps); fz -= 0.05 * (Math.cos(yaw) - cps); }
      F.set(fx, lift, fz); K.yaw[i] = yaw; K.pitch[i] = pitch;
    }

    // ── 3) bäckenet ──
    if (g) {
      // stående: knän 120°, bål 38°. Fjäril: knäna i isen, bålen nästan rak.
      flex = 60; lean = lerp(38, 13, bf); pitP = 0.35; pitW = 0.65; pitC = 1;
      H = lerp(D.ANKLE + Math.sqrt(Math.max(TH2 + SH2 + 2 * D.THIGH * D.SHIN * 0.5 - 0.205 ** 2, 0.04)), 0.445, bf) + 0.004 * breath;
      px = 0.05 * gm * (1 - bf) + 0.05 * reach * bf; pz = lerp(0.075 - 0.20 * Math.sin(38 * DEG), -0.16, bf);
      yawP = 0; yawC = 0.25 * look; hike = 0;
    } else if (sit) {
      flex = 90; lean = 9 + rnd * 18 + 30 * (st.slump || 0); pitP = 0.35; pitW = 0.65; pitC = 1; H = D.ANKLE + D.SHIN + 0.01; px = 0; pz = sitZ - D.THIGH + 0.02; yawP = 0; yawC = 0.3 * look; hike = 0;
    } else {
      const lk = 1 - 0.5 * aShot;                                                         // i skottet reser man sig lite ur lutningen
      leanX = H * lx * lk; leanZ = H * lz * lk; px += leanX; pz += leanZ; H *= Math.cos(roll * lk);                     // svängen: hela kroppen lutar in, skenorna står kvar
      px -= 0.33 * wStop * smd; pz -= 0.33 * wStop * cmd; H *= 1 - 0.06 * wStop;         // tvärstoppet: hela kroppen lutar 28° bort från färdriktningen, över skridskolinjen
      if (wKnee > 0) { H = lerp(H, 0.53, wKnee); pz = lerp(pz, -0.02, wKnee); }
    }
    const leanR = lean * DEG, rollA = Math.asin(clamp(lx, -0.6, 0.6)), pitA = Math.asin(clamp(lz, -0.6, 0.6));
    K.P.set(px, H, pz);
    euler(K.qP, leanR * pitP + pitA * 0.8, yawP, -rollA * 0.8 + hike);
    euler(K.qW, leanR * pitW + pitA * 0.7, lerp(yawP, yawC, 0.45), -rollA * 0.7 + hike * 0.4);
    euler(K.qC, leanR * pitC + pitA * 0.6 + 0.02 * breath * (1 - moving * 0.5), yawC, -rollA * 0.6 - hd * 0.09 * h2 * (1 - aW));     // sidoböj: huvudet hålls plant
    K.waist.set(0, D.WAIST, 0).applyQuaternion(K.qP).add(K.P);
    K.chest.set(0, D.CHEST, 0).applyQuaternion(K.qW).add(K.waist);
    K.neck.set(0, D.NECKB, 0).applyQuaternion(K.qC).add(K.chest);

    // ── 5) huvudet ser dit blicken ska ──
    let yawH = lerp(look, aim, aHead) + rest * 0.7 * Math.sin(t * 0.55 + rnd * 20) * Math.sin(t * 0.21 + rnd * 5);       // i vila ser man sig om
    if (sig === 1 || sig === 6) yawH = lerp(yawH, aim, 0.7 * smooth(0, 0.2, sigT) * (1 - smooth(0.8, 1, sigT)));
    yawH = yawC + clamp(yawH - yawC, -1.2, 1.2);
    const pitH = (actId === 11 ? 0.35 * rest : 0) + lerp(0.10 + 0.12 * sat(lean / 50) + 0.10 * carry * (1 - 0.5 * moving), -0.22, cele) + (sig === 5 ? 0.25 * smooth(0, 0.25, sigT) * (1 - smooth(0.86, 1, sigT)) : 0);
    euler(K.qH, pitH, yawH, -rollA * 0.25 + 0.03 * Math.sin(t * 0.9 + rnd * 5) * idle);
    K.qN.copy(K.qC).slerp(K.qH, 0.35);
    K.head.set(0, D.NECK, 0).applyQuaternion(K.qN).add(K.neck);

    // ── 4) benen ──
    let hipFlex = 0;
    for (let i = 0; i < 2; i++) {
      const s = i ? -1 : 1, F = K.foot[i], hip = K.hip[i], knee = K.knee[i], kd = K.kd[i], pole = K.pole[i];
      const yaw = K.yaw[i], pitch = K.pitch[i], lift = F.y, fx0 = F.x, fz0 = F.z;
      hip.set(s * D.HIPX * this.hw, 0, 0).applyQuaternion(K.qP).add(K.P);
      pole.set(Math.sin(yaw) + s * 0.12, 0, Math.cos(yaw));                         // knät följer tårna
      if (sit) pole.set(s * 0.1, 0.5, 1);
      if (g) pole.set(lerp(pole.x, -s * 0.35, bf), -0.55 * bf, lerp(pole.z, 1, bf));     // fjäril: knäna ner och ihop
      if (wKnee > 0 && s === hd) pole.set(lerp(pole.x, 0, wKnee), -0.6 * wKnee, 1);
      const base = sit ? D.ANKLE : g ? lerp(D.ANKLE, 0.07, bf) : D.ANKLE;
      F.y = base + lift;
      legIK(hip, F, pole, knee, kd);
      // kantställning: kängan följer underbenets lutning i sidled, och skenan ska ändå nå isen
      a1.set(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch));       // tåriktningen
      a2.subVectors(knee, F).normalize(); a2.addScaledVector(a1, -a2.dot(a1));
      if (a2.lengthSq() < 1e-6) a2.set(0, 1, 0); a2.normalize();
      const ek = sit ? 0 : g ? 1 - smooth(0, 0.3, bf) : 1;                              // i fjärilen ligger kängan på sidan
      // banans punkt är där skenan möter isen: fotleden ställs ovanför den längs kängans lutning
      if (ek > 0) { F.x = fx0 + base * a2.x * ek; F.z = fz0 + base * a2.z * ek; F.y = base * lerp(1, Math.max(a2.y, 0.3), ek) + lift; legIK(hip, F, pole, knee, kd); a2.subVectors(knee, F).normalize(); a2.addScaledVector(a1, -a2.dot(a1)); if (a2.lengthSq() < 1e-6) a2.set(0, 1, 0); a2.normalize(); }
      this._set(i ? B.footR : B.footL, F, basis(q1, a2, a1));
      a4.subVectors(F, hip).normalize(); a5.crossVectors(kd, a4);                    // knäts gångjärnsaxel
      a3.subVectors(hip, knee); this._set(i ? B.thighR : B.thighL, hip, hinge(q1, a3, a5));
      // lårets böjning mot bäckenet, för tröjans nederkant
      a3.subVectors(knee, F); this._set(i ? B.shinR : B.shinL, knee, hinge(q1, a3, a5));
      a4.set(0, 0, 1).applyQuaternion(K.qP); a5.set(0, -1, 0).applyQuaternion(K.qP); a2.subVectors(knee, hip).normalize(); hipFlex += 0.5 * Math.max(0, Math.atan2(a2.dot(a4), a2.dot(a5)));
      if (g) {
        // benskyddet vrids för sig: i fjärilen ligger det på högkant med framsidan mot skytten
        a4.set(s * 0.15 * (1 - bf), 0.12, 1);
        this._set(i ? B.padR : B.padL, knee, basis(q1, a3, a4));
      }
    }

    // ── axlar ──
    for (let i = 0; i < 2; i++) K.sh[i].set((i ? -1 : 1) * this.body.shoX * this.sw, D.SHOY + 0.004 * breath, 0).applyQuaternion(K.qC).add(K.chest);
    const iTop = hd > 0 ? 1 : 0, iLow = 1 - iTop, shT = K.sh[iTop], shL = K.sh[iLow];
    const cy = Math.cos(yawC), sy = Math.sin(yawC);
    const rel = (out, sh, x, y, z) => out.set(sh.x + x * cy + z * sy, sh.y + y, sh.z - x * sy + z * cy);      // punkt relativt en axel, vriden med bröstet

    // ── fria armar: pendling, målgester, domartecken ──
    const swing = [gait, -gait];                                    // vänster arm fram när vänster ben skjutit ifrån
    const free = (i, out) => {
      const s = i ? -1 : 1, k = swing[i] * (up ? 1 : 1) * (1 - cele), kf = Math.max(k, 0), kb = Math.max(-k, 0);
      if (up) rel(out, K.sh[i], s * (0.07 - 0.09 * kf + 0.02 * kb), -0.50 + 0.16 * kf + 0.04 * kb, 0.06 + 0.30 * kf - 0.42 * kb);
      else rel(out, K.sh[i], s * (0.14 - 0.09 * kf + 0.03 * kb), -0.43 + 0.19 * kf + 0.03 * kb, 0.13 + 0.19 * kf - 0.20 * kb);      // armen pendlar en knapp halvmeter, armbågen kring 90°
      return out;
    };

    // ── 6) klubban ──
    let hands = this.noStick ? 0 : sat(st.hands ?? 1) * aHands;
    const hasStick = !this.noStick, gTop = g ? 0.72 : sit ? 1.0 : D.STICK - 0.08, lie = g ? D.GLIE : D.LIE;
    const PB = K.PB, T0 = K.T0;
    let cup = 0, sideF = 1, precise = 1;                // precise: 1 = bladets plats styr (puckföring, skott), 0 = tophandens plats styr
    if (hasStick) {
      if (g) {
        // bladet plant tvärs över öppningen mellan benen, en bit framför tårna
        const rB = Math.max(0, -hd * reach), wB = smooth(0, 0.45, rB) * smooth(0.3, 0.5, ry);          // höga skott på klubbsidan: stöten möter pucken
        PB.set(-hd * 0.02 + 0.10 * gm, 0, lerp(0.58, 0.36, bf)); T0.set(-hd * lerp(0.60 + 0.12 * rB, clamp(rB * 0.8, 0.35, 0.85), wB) + px * (1 - wB), lerp(lerp(0.62, 0.40, bf), clamp(ry, 0.3, 1.2) + 0.05, wB), lerp(lerp(0.30, 0.16, bf), 0.28, wB));
      } else if (sit) {
        PB.set(hd * (0.10 + rnd * 0.22) + (st.tilt || 0) * 0.45, 0, 0.50 + rnd * 0.12); T0.set(hd * (rnd - 0.45) * 0.35, 0.93 - 0.16 * (st.slump || 0), 0.26 + rnd * 0.1 + 0.12 * (st.slump || 0));
      } else {
        // Två händer. Fri klubba: bladet snett framför på klubbsidan, räknat från bäckenet så att det följer kroppen in i
        // svängen och leder inåt; det följer bröstets vridning till hälften. Puckföring: bladet vid spelets puckläge,
        // snabbt fram och åter i låg fart, pucken på forehand i hög fart; i svängen bärs pucken in under kroppen.
        const dng = carry * (1 - smooth(4, 6, v)), th = TAU * (3.0 * t + rnd * 7), sn = Math.sin(th), cs = Math.cos(th);
        sideF = lerp(1, -hd * Math.tanh(1.4 * cs), dng);                   // bladet byter sida om pucken varje halvperiod
        const yB = 0.5 * yawC + 0.5 * 11 * DEG * gait - 0.15 * chestTo * (1 - cele) * (1 - wStop) + LEAD * Math.sin(roll) * (1 - wBack) * moving, cB = Math.cos(yB), sB = Math.sin(yB);      // (skärens motvridning tas ut: bladet sveper med bäckenets sidoförflyttning; i svängen vrids det inåt)
        const fxs = hd * BX + 0.04 * Math.sin(t * 1.7 + rnd * 6) + 0.20 * look * (1 - cr), fzs = BZ + 0.05 * (1 - moving);
        const fbx = K.P.x + fxs * cB + fzs * sB, fbz = K.P.z - fxs * sB + fzs * cB;
        const cbx = hd * CX + 0.17 * sn * dng + 0.6 * leanX, cbz = CZ + 0.04 * Math.sin(2 * th + 1) * dng + 0.05 * (1 - dng) * Math.sin(TAU * t / 0.6 + rnd * 4) + 0.6 * leanZ;
        const bx = lerp(fbx, cbx, carry), bz = lerp(fbz, cbz, carry);
        const icx = lerp(bx, hd * 0.07, cr), icz = lerp(bz, 0.62, cr), ily = 0.026 * (1 - sideF * sideF) * dng;
        const cu0 = 0.42 * sideF * dng + 0.6 * (1 - sideF * sideF) * dng + 0.12 * carry * (1 - dng);
        // en hand: klubban är armens förlängning rakt fram på tophandens sida, bladet strax över isen; armen driver den fram och åter
        const kT = swing[iTop], ax = K.P.x - hd * 0.13, ay = 0.05 + 0.06 * Math.abs(kT) + 0.03 * S, az = K.P.z + 1.30 + 0.30 * kT;
        PB.set(lerp(ax, icx, hands), lerp(ay, ily, hands), lerp(az, icz, hands)); cup = cu0 * hands;
        // tophanden: framför och strax utanför sin egen höft, i höfthöjd (reses längre ner om den nedre handen inte når)
        { // (händerna följer bröstets vridning mot spelet bara till hälften: den som ser sig om över axeln har klubban kvar framför sig)
          const yT = yawC - 0.5 * chestTo * (1 - cele) * (1 - wStop) + 0.4 * 11 * DEG * gait, cT = Math.cos(yT), sT = Math.sin(yT), x = -hd * lerp(lerp(TX, TXC, carry), 0.32, cr), z = lerp(lerp(TZ, TZC, carry), 0.12, cr);
          T0.set(K.P.x + x * cT + z * sT, H + lerp(TY, 0.10, cr), K.P.z - x * sT + z * cT); }
        if (hands < 1) { free(iTop, a1); a1.y -= 0.03; a1.z += 0.05; T0.lerp(a1, 1 - hands); }      // en hand: handen pendlar från sin axel som den fria armen
        precise = Math.max(carry * hands, aW, cr);
        if (rest > 0 && kind < 3) {
          if (kind === 0) { a1.copy(K.knee[iTop]); a1.y += 0.14; a1.z += 0.04; a2.set(a1.x + hd * 1.25, a1.y - 0.07, a1.z + 0.14); }             // händerna på knäna, klubban tvärs över låren
          else if (kind === 1) { rel(a1, K.P, -hd * 0.32, 0, 0.10); a1.y = H - 0.02; a2.set(a1.x + hd * 0.15, 0, a1.z + 1.2); hands *= 1 - rest; }       // upprätt, klubban i en hand med bladet på isen
          else { rel(a1, K.head, -hd * 0.05, 0, 0.26); a1.y = K.chest.y - 0.02; a2.set(a1.x + hd * 0.16, 0, a1.z + 0.5); }                           // lutad mot klubban
          T0.lerp(a1, rest); PB.lerp(a2, rest); cup *= 1 - rest; precise *= 1 - rest;
        }
        // handlingen tar över bladet och tophanden: först avslutet som tonar ut, sedan den pågående ovanpå
        if (wF > 0) { PB.lerp(FOL.AP, wF); cup = lerp(cup, FOL.cup * FOL.bside, wF); sideF = lerp(sideF, FOL.bside, wF); a1.set(K.P.x + FOL.tx, H + FOL.ty, K.P.z + FOL.tz); T0.lerp(a1, wF * FOL.tk); }
        if (wA > 0) { PB.lerp(ACT.AP, wA); cup = lerp(cup, ACT.cup * ACT.bside, wA); sideF = lerp(sideF, ACT.bside, wA); a1.set(K.P.x + ACT.tx, H + ACT.ty, K.P.z + ACT.tz); T0.lerp(a1, wA * ACT.tk); }
        // målgester
        if (cele > 0) {
          const pump = Math.sin(t * 9 + rnd * 20), vr = (rnd * 7.3) % 1 - 0.5;        // vr: egen variation per spelare
          if (actId === 10) {
            // förbi det egna båset: handen på bänksidan ut för att ta emot handskarna
            const wS = smooth(-0.35, 0.35, Math.sin(aimRaw) * -hd);        // glider över mellan händerna när båset byter sida, inget hopp
            rel(a1, shT, -hd * lerp(0.26, 0.42, wS), lerp(-0.38, -0.02, wS), lerp(0.10, 0.15, wS)); a2.set(a1.x + hd * lerp(-0.2, 0.25, wS), lerp(0.12, 0.30, wS), a1.z + lerp(1.1, 1.2, wS));
          } else if (actId === 9) {
            if (this.variant === 0) { rel(a1, shT, -hd * (0.20 + 0.12 * vr), 0.40 + 0.12 * vr + 0.04 * pump, 0.10); a2.set(a1.x - hd * (0.25 + 0.5 * vr), a1.y + 1.2, a1.z + 0.1 + 0.4 * vr); }            // klubban i skyn
            else if (this.variant === 1) { rel(a1, shT, -hd * 0.34, -0.25, 0.30); a2.set(a1.x - hd * 0.5, 0.25, a1.z + 1.0); }                            // öppna armar, klubban åt sidan
            else { rel(a1, shT, -hd * 0.26, -0.38, 0.10); a2.set(a1.x - hd * 0.2, 0.12, a1.z + 1.1); }                                                 // klubban lågt, andra handen högt
          } else if (this.variant === 0) { rel(a1, shT, -hd * 0.16, 0.46 + 0.05 * pump, 0.06); a2.set(a1.x - hd * 0.35, a1.y + 1.15, a1.z - 0.15); }      // båda armarna upp
          else if (this.variant === 1) { rel(a1, shT, -hd * 0.30, -0.30, 0.22); a2.set(a1.x - hd * 0.45, 0.20, a1.z + 1.05); }                           // på ett knä
          else { rel(a1, shT, -hd * 0.28, 0.05, 0.25); a2.set(a1.x - hd * 0.15, a1.y + 1.25, a1.z + 0.35); }                                           // knuten näve, klubban snett upp
          // Bladet lyfts i en båge framför kroppen (via en punkt snett framför handen), inte rakt genom handen: där vore
          // klubbans riktning obestämd och den slog runt.
          const ce = cele * smooth(0, 0.25, cele);                      // mjuk start: gesten kommer i jämn takt från spelet, och klubban ska inte rycka i väg i första bildrutan
          a3.set(T0.x + hd * 0.9, T0.y + 0.35, T0.z + 0.9); const c0 = (1 - ce) * (1 - ce), c1 = 2 * ce * (1 - ce), c2 = ce * ce;
          PB.multiplyScalar(c0).addScaledVector(a3, c1).addScaledVector(a2, c2);
          T0.lerp(a1, ce); hands *= 1 - cele; cup *= 1 - cele; precise *= 1 - cele;
        }
      }
      // tophanden: aldrig över bröstet eller framför ansiktet (utom i målgester)
      const yMax = lerp(g ? K.chest.y - 0.10 : Math.min(K.chest.y - 0.05, gTop * 0.79) + aUp, 3, Math.max(cele, sit, rest));      // 0,79 = sin 52°: brantare än så kan bladet inte vila mot isen
      for (let pass = 0; pass < 2; pass++) {
        // skaftet går från hälen mot tophanden; hälen ligger så att bladets mitt hamnar i PB
        a1.copy(PB); if (pass) { a1.addScaledVector(K.bd, -0.135).addScaledVector(K.fn, -0.042 * sideF * (1 - cele)); }
        // bladets mål uttrycks runt tophandens markpunkt: minst en halv meter bort och på klubbsidans halvplan (±100°),
        // så att skaftets riktning alltid är entydig. Det som hamnar bortom viks tillbaka in utan hopp.
        if (!sit) {
          // Ett mål närmare än en halv meter skjuts ut från en punkt 30 cm på tophandens sida, inte från handen själv:
          // rakt ut från handen vände riktningen när målet passerade nära den (handledsskottets svep).
          let ox = (a1.x - T0.x) * hd, oz = a1.z - T0.z; const oo = ox * ox + oz * oz, A = 1.75;
          if (oo < 0.25) { let dx = ox + 0.3, dz = oz; const dl = Math.hypot(dx, dz) || 1; dx /= dl; dz /= dl; const od = ox * dx + oz * dz, tt = -od + Math.sqrt(Math.max(0, od * od - oo + 0.25)); ox += dx * tt; oz += dz * tt; }
          const r = Math.max(Math.hypot(ox, oz), 0.5); let az = Math.atan2(oz, ox + 1e-4);
          if (Math.abs(az) > A) az = Math.sign(az) * A * (Math.PI - Math.abs(az)) / (Math.PI - A);
          a1.x = T0.x + hd * Math.cos(az) * r; a1.z = T0.z + Math.sin(az) * r;
        }
        K.sd.subVectors(T0, a1); let L = K.sd.length(); if (L < 1e-4) { K.sd.set(0, 1, 0); L = 1; } K.sd.divideScalar(L);
        K.T.copy(a1).addScaledVector(K.sd, gTop).lerp(T0, 1 - precise);
        if (K.T.y > yMax) K.T.y = yMax;
        a1.y = clamp(a1.y, K.T.y - gTop + 0.05, K.T.y + gTop - 0.05);
        a2.subVectors(K.T, shT); const dl = a2.length(), rmax = ARM + 0.02 + (g || sit ? 0 : 0.07 * (1 - hands)); if (dl > rmax) K.T.copy(shT).addScaledVector(a2, rmax / dl);      // (en hand: handleden sitter en bit bakom greppet, så greppet når längre med rak arm)
        else if (!g && !sit && dl < 0.34 && dl > 1e-4) K.T.copy(shT).addScaledVector(a2, lerp(0.34 / dl, 1, Math.max(cele, rest)));      // … och aldrig tätt inpå axeln: armen ska ha plats att böja sig
        // handen hålls utanför en cirkel på 16 cm kring huvudet (skjuts rakt ut från huvudets mitt; vilans mål ligger framför huvudet)
        a2.subVectors(K.T, K.head).setY(0); const dh = a2.length(); if (dh < 0.16) { if (dh < 1e-4) a2.set(-hd, 0, 0); K.T.addScaledVector(a2, (0.16 - dh) / Math.max(dh, 1e-4) * smooth(K.head.y - 0.32, K.head.y - 0.22, K.T.y) * (1 - smooth(0.3, 0.7, cele))); }
        // hälen: på klubbans längd från handen, åt det önskade hållet och på den önskade höjden
        let dy = K.T.y - a1.y;
        if (!g && !sit) {
          // står skaftet brantare än bladets vinkel (upprätt hållning) vilar bladet på tån och hälen lättar från isen
          const s0 = clamp(dy / gTop, -1, 1), tl = 0.27 * Math.max(0, s0 * Math.cos(lie) - Math.sqrt(1 - s0 * s0) * Math.sin(lie)) * (1 - smooth(0.02, 0.12, PB.y));
          a1.y += tl; dy -= tl;
        }
        const r = Math.sqrt(Math.max(gTop * gTop - dy * dy, 0.01));
        let hx = a1.x - K.T.x + hd * 0.01, hz = a1.z - K.T.z + 0.017, hl = Math.hypot(hx, hz) || 1;
        K.heel.set(K.T.x + hx / hl * r, a1.y, K.T.z + hz / hl * r);
        K.sd.subVectors(K.T, K.heel).normalize();
        if (!pass && !sit && !g) {
          // Den nedre handen ska nå skaftet en dryg tredjedels meter under tophanden med lätt böjd arm. Räcker inte armen
          // (upprätt hållning: axlarna högt) reses klubban: tophanden lyfts, högst till nedersta revbenen, och först
          // därefter förs den in mot den nedre axeln. Annars glider den nedre handen upp intill tophanden.
          const wR = hands * (1 - cele) * (1 - rest) * (1 - cr);
          if (wR > 0) {
            a2.copy(K.T).addScaledVector(K.sd, -DMIN).sub(K.sh[iLow]); const d2 = a2.length(); let def = (d2 - REACH) * wR;
            if (def > 0) {
              const dy = Math.min(def * 1.3, Math.max(0, Math.min(H + 0.24, yMax) - T0.y)); T0.y += dy; def -= dy * 0.55 + 0.03 * wR;       // (de sista centimetrarna tar armen själv: den får sträckas)
              if (def > 0) { const hl = Math.hypot(a2.x, a2.z) || 1; T0.x -= a2.x / hl * def * 1.3; T0.z -= a2.z / hl * def * 1.3; }
            }
          }
        }
        // bladets vridning kring skaftet: plant mot isen när det går (cos ρ = tan ε · cot L)
        const se = K.sd.y, ce = Math.sqrt(Math.max(1 - se * se, 1e-6));
        a3.copy(UP).addScaledVector(K.sd, -se); if (a3.lengthSq() < 1e-6) a3.set(0, 0, 1); a3.normalize();
        a4.crossVectors(K.sd, UP); if (a4.lengthSq() < 1e-6) a4.set(1, 0, 0); a4.normalize();
        // acos har oändlig lutning vid ±1 (där skaftet står för brant för att bladet ska ligga plant): mjukas upp i båda
        // ändarna, annars snurrar bladet tiotals grader i en bildruta när hållningen ändras en aning
        // (i luften finns ingen is att ligga plant mot: där går vridningen mot ett fast värde, annars slår bladet runt när det lyfter)
        const ac0 = Math.acos(clamp(se / ce / Math.tan(lie), -1, 1)), rho = (g || sit ? softEnds(ac0) : lerp(softLow(ac0), 0.25, smooth(0.03, 0.45, K.heel.y))) * hd;
        K.nd.copy(a3).multiplyScalar(Math.cos(rho)).addScaledVector(a4, Math.sin(rho));
        K.bd.copy(K.sd).multiplyScalar(-Math.cos(lie)).addScaledVector(K.nd, Math.sin(lie));
        K.fn.set(-K.bd.z, 0, K.bd.x).multiplyScalar(hd); if (K.fn.lengthSq() < 1e-6) K.fn.set(0, 0, 1); K.fn.normalize();        // forehandsidans normal
      }
      // puckens plats: mitt på bladet, på den sida bladet kupar
      K.puck.copy(K.heel).addScaledVector(K.bd, 0.135).addScaledVector(K.fn, 0.042 * sideF).setY(0);
      K.hold = hold; K.puckHold.set(hd * 0.34, 0, 1.05);       // släppunkten: där pucken lämnar bladet, samma punkt som i spelet
      // klubbans ben: skaftet böjs i skottet, bladet kupas kring sin underkant
      a1.crossVectors(K.sd, K.nd); _m.makeBasis(a1, K.sd, K.nd); K.qS.setFromRotationMatrix(_m);
      const fl = aFlex * hd;
      q1.copy(K.qS).multiply(q2.setFromAxisAngle(a2.set(0, 0, 1), fl * 0.5));
      this._set(B.stickL, K.heel, q1);
      a3.set(0, 0.775, 0).applyQuaternion(q1).add(K.heel);
      this._set(B.stickU, a3, q1.copy(K.qS).multiply(q2.setFromAxisAngle(a2.set(0, 0, 1), -fl * 0.5)));
      q1.copy(K.qS).multiply(q2.setFromAxisAngle(a2.set(0, -Math.cos(lie), Math.sin(lie)), -cup * hd));
      const sA = hd > 0 ? 1 : 1e-4, sB = hd > 0 ? 1e-4 : 1;
      this._set(B.bladeA, K.heel, q1, sA); this._set(B.bladeB, K.heel, q1, sB);
    } else K.puck.set(hd * 0.34, 0, 1.05);

    // ── armarna ──
    for (let i = 0; i < 2; i++) {
      const s = i ? -1 : 1, sh = K.sh[i], el = K.el[i], wr = K.wr[i], ed = K.ed[i], tg = K.tgt[i], qh = K.qHand[i];
      let grip = 0;                                     // 1 = handen håller i skaftet
      free(i, tg);
      a5.set(s * 0.55, -0.25, -1);                      // armbågen bakåt och utåt
      let zx = 0, zy = 0, zz = 1;                       // zz < 0: handryggens riktning är given (plocken); annars utåt från armen
      if (this.official) {
        // domartecken
        const w = smooth(0, 0.18, sigT) * (1 - smooth(0.84, 1, sigT)), ca = Math.cos(aimRaw), sa = Math.sin(aimRaw), right = s < 0;
        if (sig === 1 && right) { a1.set(sh.x + sa * 0.52, sh.y - 0.10, sh.z + ca * 0.52); tg.lerp(a1, w); }                                   // mål: pekar mot kassen
        else if (sig === 2) { rel(a1, sh, s * (0.30 + 0.24 * Math.sin(sigT * 16) ** 2), -0.04, 0.20 - 0.1 * Math.sin(sigT * 16) ** 2); tg.lerp(a1, w); }   // avvinkning: armarna sveper ut åt sidorna
        else if ((sig === 3 || sig === 4) && !right) { rel(a1, sh, s * 0.05, 0.55, 0.03); tg.lerp(a1, w); a5.lerp(a4.set(s, 0, -0.2), w); }                 // utvisning på gång, icing: armen rakt upp
        else if (sig === 6 && right) { const k = smooth(0.45, 0.6, sigT); rel(a1, sh, s * 0.05, 0.55, 0.03); a2.set(sh.x + sa * 0.52, sh.y - 0.02, sh.z + ca * 0.52); a1.lerp(a2, k); tg.lerp(a1, w); }   // offside: armen upp, sedan pekar den längs linjen
        else if (sig === 5 && right) {
          // nedsläpp: puckhanden i bälteshöjd, sedan en snärt neråt
          const k = smooth(0.62, 0.74, sigT); a1.set(K.P.x - 0.10, lerp(0.95, 0.55, k), K.P.z + lerp(0.42, 0.50, k)); tg.lerp(a1, smooth(0, 0.25, sigT) * (1 - smooth(0.86, 1, sigT)));
        }
        if (rest > 0) { const rw = rest * (1 - (sig ? smooth(0, 0.18, sigT) * (1 - smooth(0.84, 1, sigT)) : 0)); rel(a1, K.P, s * 0.30, 0.06, 0.03); tg.lerp(a1, rw); a5.lerp(a4.set(s, 0.1, -0.5), rw); }        // står med händerna på höfterna
      } else if (g && i === iLow) {
        // plocken: ut åt sidan, framför kroppen, följer pucken
        const r = Math.max(0, hd * reach), w = smooth(0, 0.45, r), a = 0.5 * look * (1 - w);          // w: skottet går på plocksidan, handen möter pucken där den passerar
        tg.set(hd * lerp(0.46, clamp(r * 0.8, 0.30, 0.85), w), lerp(lerp(0.80, 0.60, bf) + (H - 0.80) * (1 - bf) + 0.02 * Math.sin(t * 3.1), clamp(ry, 0.12, 1.25), w), lerp(0.35, 0.28, w));
        const c = Math.cos(a), sn = Math.sin(a), x2 = tg.x * c + tg.z * sn; tg.z = -tg.x * sn + tg.z * c; tg.x = x2 + px * (1 - w);
        a5.set(s, -0.3, -0.6); zx = 0; zy = 0; zz = -1;           // handflatan mot skytten
      } else if (cele > 0 && !sit && i === iLow) {
        // den fria handen firar
        const pump = Math.sin(t * 18 + rnd * 20), slow = Math.sin(t * 9 + rnd * 20 + 1);
        if (actId === 10) { const wS = smooth(-0.35, 0.35, Math.sin(aimRaw) * s); rel(a1, sh, s * lerp(0.12, 0.48, wS), lerp(-0.42, 0.02, wS), lerp(0.08, 0.14, wS)); }
        else if (actId === 9) {
          if (this.variant === 0) rel(a1, sh, s * 0.30, -0.12, 0.34);                                      // en arm ut för kramen
          else if (this.variant === 1) rel(a1, sh, s * 0.36, -0.20, 0.30);
          else rel(a1, sh, s * 0.10, 0.44 + 0.04 * slow, 0.20);                                            // handsken i luften
        } else if (this.variant === 0) rel(a1, sh, s * 0.18, 0.46 + 0.05 * slow, 0.06);
        else rel(a1, sh, s * 0.05, 0.08 + 0.13 * pump, 0.30);                                              // näven pumpar, 0,35 s per slag
        tg.lerp(a1, cele); a5.lerp(a4.set(s, -0.2, -0.5), cele);
      }
      let tilt = 0, adapt = 0, eDir = 0;                          // hur långt handen får luta sig längs skaftet mot underarmen (snett grepp), och om handleden får vandra runt skaftet mot armbågen
      if (hasStick && (i === iTop || !g)) {
        // greppet på skaftet; den nedre handen glider längs skaftet och aldrig längre än armen räcker
        let lam = gTop;
        if (i === iLow) {
          const want = g ? 0.30 : sit ? 0.34 : lerp(lerp(lerp(WANT, WANTC, carry * (1 - aW)) + aSlide, gTop - 0.33, cr), kind === 2 ? 0.46 : 0.52, rest);
          a1.subVectors(K.heel, sh); const b = a1.dot(K.sd), disc = b * b - a1.lengthSq() + (ARM + 0.05) ** 2;
          lam = gTop - want;
          if (disc > 0) { const rt = Math.sqrt(disc); lam = clamp(lam, -b - rt, -b + rt); } else lam = -b;
          lam = clamp(lam, 0.22, gTop - (g || sit ? 0.16 : 0.36));
        }
        a1.copy(K.heel).addScaledVector(K.sd, lam);                  // greppets mitt
        grip = i === iTop ? 1 : hands;
        // Armbågens håll bestäms längre ner, när handledens plats är känd (se elbowDir).
        if (g || sit) a5.set(lerp(a5.x, s * 0.9, grip), lerp(a5.y, -0.15, grip), lerp(a5.z, -0.5, grip)); else eDir = i === iTop ? 1 : 2;
        // Handen: skaftet tvärs genom näven, båda händerna greppar ovanifrån med tummarna mot varandra.
        // Tophanden: handleden under och bakom skaftet (referensen är rakt ner: skaftet står aldrig närmare än drygt 30°
        // från lodlinjen, uppmätt över en hel match, målgesterna inräknade), och näven ligger snett över skaftänden så att
        // handsken fortsätter underarmen. Nedre handen: handleden på axelns sida om skaftet, så att armen kommer ovanifrån.
        a2.set(0, -1, 0); a2.addScaledVector(K.sd, -a2.dot(K.sd)); if (a2.lengthSq() < 1e-6) a2.set(0, 1, 0); a2.normalize();
        if (g && i === iTop) {
          // stöten visar framsidan mot skytten: handryggen framåt, handleden inåt och uppåt (tecknet följer fattningen)
          a3.set(0, 0, 1).addScaledVector(K.sd, -K.sd.z); if (a3.lengthSq() < 1e-6) a3.set(1, 0, 0); a3.normalize();
          a2.crossVectors(a3, K.sd).multiplyScalar(-hd);
        } else if (sit) a3.crossVectors(K.sd, a2).multiplyScalar(i === iTop ? s : -s);
        else if (i === iTop) {
          // tophanden: handleden på kroppens sida om skaftet (vågrätt in mot bålen), handryggen uppåt och framåt, tummen mot bladet
          a3.crossVectors(K.sd, UP).multiplyScalar(hd); if (a3.lengthSq() < 1e-6) a3.set(hd, 0, 0); a3.normalize();
          a2.multiplyScalar(0.6).addScaledVector(a3, 0.8).normalize();                       // … och lite under det, där armen har mest plats
          a3.crossVectors(K.sd, a2).multiplyScalar(s); tilt = 0.75; adapt = (1 - sat(st.hands ?? 1)) * (1 - cele) * (1 - rest);
        }
        else {
          a3.subVectors(sh, a1); a3.addScaledVector(K.sd, -a3.dot(K.sd)); a3.addScaledVector(a2, -0.10);         // mot axeln, med en liten dragning uppåt så att riktningen aldrig blir obestämd
          if (a3.lengthSq() < 1e-6) a3.copy(a2).negate(); a2.copy(a3).normalize();
          a3.crossVectors(K.sd, a2).multiplyScalar(-s); tilt = 0.45;
        }
        a4.copy(a1).addScaledVector(a2, D.GRIPY).addScaledVector(a3, D.GRIPZ);       // handleden
        a8.copy(a2); a9.copy(a3);                                    // greppets axlar: y mot handleden, z handryggen (x blir längs skaftet)
        a7.copy(tg); tg.lerp(a4, grip);
      }
      if (!g && !sit && !this.official) {
        // skuldran följer med: höjs och dras bakåt när handen kommer nära axeln, skjuts fram mot en hand som är långt borta (högst 3 cm)
        a6.subVectors(sh, tg); const d = a6.length() || 1, k = clamp(0.36 - d, 0, 0.035) * 0.85 - clamp(d - (ARM - 0.02), 0, 0.03);
        sh.addScaledVector(a6, k / d);
      }
      if (eDir) {
        // Armbågen: tophandens pekar bakåt och neråt, bakom handen och tätt intill sidan; den nedre armens neråt och utåt.
        a6.subVectors(tg, sh).normalize().applyQuaternion(q2.copy(K.qC).invert());      // (i bröstkorgens egen ram: riktningarna följer dess vridning och lutning)
        // Fältets blinda riktning ligger bakom ryggen i bröstkorgens egen ram (för tophanden snett in bakom motsatta
        // skulderbladet): dit når ingen hand på klubban, vare sig framför magen, bakom höften i tekningens djupa läge eller
        // rakt upp i målgesten. Med den lutningen pekar tophandens armbåge rakt bakåt när handen sitter vid höften, och
        // utåt-neråt när armen sträcks fram tvärs över bröstet i skottets avslut.
        if (eDir === 1) elbowDir(a4, a6, a2.set(-s * 0.35, -0.2, -0.92), a3.set(s * 0.36, -0.915, 0.062)); else elbowDir(a4, a6, a2.set(s * 0.15, -0.2, -0.968), a3.set(s * 0.55, -0.82, 0.255));
        a5.lerp(a4.applyQuaternion(K.qC), grip);
      }
      ik2(sh, tg, D.UARM, D.FARM, a5, el, ed);
      if (tilt > 0 && grip > 0) {
        // snett grepp: handen vrids kring handryggens axel mot underarmens riktning, och armen löses om mot den nya handleden
        a6.subVectors(el, a1);
        if (adapt > 0) {
          // en hand på klubban: handleden dras runt skaftet mot armbågen (högst 53°), så att handen hänger rätt när underarmen kommer ovanifrån
          a4.copy(a6).addScaledVector(K.sd, -a6.dot(K.sd)).multiplyScalar(4); const l = a4.length(); if (l > 0.8) a4.multiplyScalar(0.8 / l); a4.multiplyScalar(adapt);
          a8.add(a4).normalize(); a9.crossVectors(K.sd, a8).multiplyScalar(s);
        }
        a6.normalize(); const fs = a6.dot(K.sd), fy = a6.dot(a8), ang = tilt * fs / Math.sqrt(fs * fs + fy * fy + 0.15);      // (mjukt genom noll: handen kan hamna bakom armbågen när tophanden dras bakåt)
        a8.multiplyScalar(Math.cos(ang)).addScaledVector(K.sd, Math.sin(ang));
        a4.copy(a1).addScaledVector(a8, D.GRIPY).addScaledVector(a9, D.GRIPZ); tg.copy(a7).lerp(a4, grip);
        ik2(sh, tg, D.UARM, D.FARM, a5, el, ed);
      }
      wr.copy(tg);
      // fri hand: i underarmens förlängning, handryggen utåt
      // (axlarna blandas var för sig mellan fri hand och grepp: det kan inte slå över som en blandning av färdiga vridningar)
      a4.subVectors(wr, sh).normalize(); a6.crossVectors(a4, ed);                   // armbågens gångjärnsaxel: alltid tvärs armen
      a2.subVectors(el, wr).normalize(); if (zz < 0) { a2.set(s * 0.15, -1, 0.1).normalize(); a3.set(zx, zy, zz); } else a3.copy(a6).multiplyScalar(s);      // fri hand: handryggen utåt (plocken: fingrarna uppåt, handflatan mot skytten)
      if (hasStick && (i === iTop || !g)) { a2.lerp(a8, grip); if (zz >= 0) a3.addScaledVector(a9, 0.6).lerp(a9, grip); }      // handen behåller det mesta av greppets vridning när den släpper skaftet
      basis(qh, a2, a3);
      // överarm, underarm, hand. Framsidan pekar dit armbågen viker sig; underarmen vrids en bit med handen.
      a3.copy(a6); a2.subVectors(sh, el); this._set(i ? B.uarmR : B.uarmL, sh, hinge(q2, a2, a3));
      a2.subVectors(el, wr); a4.set(1, 0, 0).applyQuaternion(qh); a3.addScaledVector(a4, 0.35); this._set(i ? B.farmR : B.farmL, el, hinge(q2, a2, a3));
      this._set(i ? B.handR : B.handL, wr, qh);
    }

    // ── bål, huvud, tröjans nederkant ──
    this._set(B.pelvis, K.P, K.qP, this.hw, 1, 1); this._set(B.waist, K.waist, K.qW); this._set(B.chest, K.chest, K.qC, this.sw, 1, 1);
    this._set(B.neck, K.neck, K.qN); this._set(B.head, K.head, K.qH);
    // nederkanten rider upp över låren när höften böjs, och släpar efter i farten
    const hem = -0.42 * Math.min(hipFlex, 1.5) + 0.07 * sat(vf / 8) + 0.035 * S * Math.sin(2 * TAU * uL + 1);
    this._set(B.hem, K.P, K.qHem.copy(K.qP).multiply(q2.setFromAxisAngle(a2.set(1, 0, 0), hem)), this.hw * (1 + 0.05 * Math.min(hipFlex, 1.2)), 1, 1 + 0.10 * Math.min(hipFlex, 1.2));
    if (!hasStick || this.hideStick) for (const k of [B.stickU, B.stickL, B.bladeA, B.bladeB]) this._set(k, K.P, K.qP, 1e-4);
    if (!g) { this._set(B.padL, K.knee[0], K.qP, 1e-4); this._set(B.padR, K.knee[1], K.qP, 1e-4); }
  }
  _set(i, p, q, sx = 1, sy = sx, sz = sx) { const b = this.bones[i]; b.position.copy(p); b.quaternion.copy(q); b.scale.set(sx, sy, sz); }
  _world(v) {
    const h = this.root.rotation.y, c = Math.cos(h), s = Math.sin(h), x = v.x * this.size, z = v.z * this.size;
    return v.set(this.root.position.x + x * c + z * s, v.y * this.size, this.root.position.z - x * s + z * c);
  }

  // Byte: samma kropp, ny tröja (nummer och namn), nytt ansikte och ny fattning
  setIdentity(number, name, hand) {
    const e = jerseyMat(this.team, number, name, this.armband);
    this.jersey.used--; e.used++; this.jersey = e;
    this.mesh.material[0] = e.mat; this.number = number; this.name = name; this.hand = hand; this._build();
  }
  // Bladets läge i världen: mitt på bladet vid isen, på den sida bladet kupar (där pucken ligger när den förs)
  bladeWorld(out) { return this._world(out.copy(this.K.puck)); }
  // Puckens läge när spelaren äger den: på bladet, utom i slagskottets baksving då den ligger still på isen
  puckWorld(out) { return this._world(out.copy(this.K.puck).lerp(this.K.puckHold, this.K.hold)); }
  get triangles() { return this.body.geometry.userData.tris + (this.body.visor ? this.body.visor.index.count / 3 : 0); }
}

// Bakar en poserad figur till fasta nät (CPU-skinning), ett per material.
const _bm = [], _p = V(), _n = V(), _acc = V(), _nac = V(), _nm = new THREE.Matrix3();
function bake(sk, byMat) {
  sk.root.updateMatrixWorld(true);
  const geo = sk.body.geometry, P = geo.attributes.position, N = geo.attributes.normal, SI = geo.attributes.skinIndex, SW = geo.attributes.skinWeight;
  for (let i = 0; i < NB; i++) (_bm[i] || (_bm[i] = new THREE.Matrix4())).multiplyMatrices(sk.bones[i].matrixWorld, sk.skeleton.boneInverses[i]);
  const pos = new Float32Array(P.count * 3), nor = new Float32Array(P.count * 3);
  for (let i = 0; i < P.count; i++) {
    _acc.set(0, 0, 0); _nac.set(0, 0, 0);
    for (let k = 0; k < 2; k++) {
      const w = SW.getComponent(i, k); if (w <= 0) continue;
      const m = _bm[SI.getComponent(i, k)];
      _acc.addScaledVector(_p.fromBufferAttribute(P, i).applyMatrix4(m), w);
      _nac.addScaledVector(_n.fromBufferAttribute(N, i).transformDirection(m), w);
    }
    _nac.normalize(); _acc.toArray(pos, i * 3); _nac.toArray(nor, i * 3);
  }
  geo.groups.forEach((gr, gi) => {
    const g = new THREE.BufferGeometry(), idx = geo.index.array.slice(gr.start, gr.start + gr.count);
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
    g.setAttribute('uv', geo.attributes.uv); g.setAttribute('color', geo.attributes.color); g.setIndex(new THREE.BufferAttribute(idx, 1));
    const mat = sk.mesh.material[gi]; if (!byMat.has(mat)) byMat.set(mat, []); byMat.get(mat).push(g.toNonIndexed());
  });
  if (sk.visor) { const g = sk.visor.geometry.clone().applyMatrix4(sk.bones[B.head].matrixWorld).toNonIndexed(); g.setAttribute('color', new THREE.Float32BufferAttribute(new Float32Array(g.attributes.position.count * 3).fill(1), 3)); if (!byMat.has(VISOR)) byMat.set(VISOR, []); byMat.get(VISOR).push(g); }
}

// ── avbytarbänkar: riktiga spelarmodeller i sittande pose, bakade till ett nät per material ──
export function buildBenches(scene) {
  const r = rng(99);
  for (const key of ['home', 'away']) {
    const team = TEAMS[key], sgn = key === 'home' ? -1 : 1;
    const x0 = sgn > 0 ? BENCH.x0 : -BENCH.x1, x1 = sgn > 0 ? BENCH.x1 : -BENCH.x0, zb = -(RW / 2 + 1.0);
    const mats = [0, 1, 2].map(i => lit(new THREE.MeshStandardMaterial({ map: jerseyAtlas(team, '', '', { seed: 3 + i * 5 }), roughness: 0.82, metalness: 0, vertexColors: true }))); EXTRA.push(...mats);
    const byMat = new Map();
    let n = 0;
    for (let x = x0 + 0.6; x < x1 - 0.35; x += 0.80, n++) {
      const kindB = r(), px = x + (r() - 0.5) * 0.08, tt = r() * 10, lk = (r() - 0.5) * 1.2;
      const sk = new Skater(key, 40 + n * 3 + (key === 'home' ? 0 : 1), '', { jerseyMat: mats[n % 3], hand: r() < 0.6 ? 1 : -1, noStick: kindB < 0.2 });      // den som står har ställt ifrån sig klubban
      if (kindB < 0.2) sk.pose({ x: px, z: zb + 0.56, h: (r() - 0.5) * 0.5, rest: 1, vs: 0, t: tt, look: lk, hands: 1 });            // står vid sargen och följer spelet
      else sk.pose({ x: px, z: zb + (r() - 0.5) * 0.05, h: (r() - 0.5) * 0.3, sit: 1, t: tt, look: lk, slump: kindB < 0.55 ? 0.5 + 0.5 * r() : 0, tilt: (r() - 0.5) * 1.6 });
      sk.root.position.y = 0.22; bake(sk, byMat);
    }
    for (const [mat, geoms] of byMat) {
      const m = new THREE.Mesh(mergeGeometries(geoms, false), mat); m.matrixAutoUpdate = false; if (mat === VISOR) m.renderOrder = 4; scene.add(m);
      geoms.forEach(g => g.dispose());
    }
    // ledare bakom bänken
    const parts = [];
    const add = (g, color) => { g = g.index ? g.toNonIndexed() : g; const c = new THREE.Color(color), k = g.attributes.position.count, a = new Float32Array(k * 3); for (let i = 0; i < k; i++) c.toArray(a, i * 3); g.setAttribute('color', new THREE.Float32BufferAttribute(a, 3)); g.deleteAttribute('uv'); parts.push(g); };
    for (const x of [x0 + 2.2, (x0 + x1) / 2, x1 - 2.2]) {
      const m = new THREE.Matrix4().makeTranslation(x, 0.22, -(RW / 2 + 1.42));
      const T = (g, px, py, pz) => { g.translate(px, py, pz); g.applyMatrix4(m); return g; };
      const coat = key === 'home' ? 0x0c3f2e : 0x202020;
      add(T(new THREE.CylinderGeometry(0.15, 0.13, 0.86, 8), 0, 0.43, 0), 0x1b1d22);
      add(T(new THREE.CylinderGeometry(0.2, 0.19, 0.62, 10).scale(1.25, 1, 0.75), 0, 1.17, 0), coat);
      add(T(new THREE.SphereGeometry(0.105, 12, 8), 0, 1.63, 0.01), 0xe9b990);
      add(T(new THREE.SphereGeometry(0.109, 12, 6, 0, 6.3, 0, 1.25), 0, 1.645, -0.012), 0x3a2a1c);
      for (const s of [-1, 1]) add(T(new THREE.CylinderGeometry(0.06, 0.05, 0.6, 6), s * 0.3, 1.15, 0.03), coat);
    }
    const mesh = new THREE.Mesh(mergeGeometries(parts, false), new THREE.MeshLambertMaterial({ vertexColors: true }));
    mesh.matrixAutoUpdate = false; scene.add(mesh);
  }
}
