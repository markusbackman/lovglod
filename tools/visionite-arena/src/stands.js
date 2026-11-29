// Läktarnas mått och platsernas lägen. Arenan och publiken byggs från samma tal.
import { RL, RW, PERIM, S, SX, ARC, SZ, pt, rng, sAtSideP, stretch } from './geo.js';
import { APRON } from './rink.js';

export const LOWER = { d0: APRON, y0: 0.65, rows: 8, tread: 0.82, riser: 0.38 };
export const UPPER = { dFront: 8.3, d0: 8.95, y0: 6.3, rows: 7, tread: 0.82, riser: 0.52, fasciaY: [5.5, 6.45] };
export const LOWER_TOP = { d: LOWER.d0 + LOWER.rows * LOWER.tread, y: LOWER.y0 + LOWER.rows * LOWER.riser };
export const UPPER_TOP = { d: UPPER.d0 + UPPER.rows * UPPER.tread, y: UPPER.y0 + UPPER.rows * UPPER.riser };
export const WALL_MID = 11.0;                    // väggen bakom nedre läktaren
export const WALL_OUT = 16.2;                    // ytterväggen bakom övre läktaren
export const HW = RW / 2 + WALL_OUT, HL = RL / 2 + WALL_OUT;
export const EAVE = 11.7, APEX = 16.3;
export const roofY = z => EAVE + (APEX - EAVE) * (1 - (z / HW) ** 2);

// Övre läktaren finns bara längs långsidorna; den slutar mot loungeboxen vid +x och vid hörnen mot −x.
// Vid −x-gaveln (Green Devils) slutar balkongen där långsidan möter gaveln.
export const UP_SEGS = [[S.sideN[0], S.sideN[1]], [0, SX]];
export const UP_S0 = UP_SEGS[0][0], UP_S1 = PERIM + UP_SEGS[1][1];          // äldre namn: hela spannet
export const inUpper = s => { s = ((s % PERIM) + PERIM) % PERIM; return UP_SEGS.some(([a, b]) => s >= a && s <= b); };
// Nedre sittplatsläktaren går från −x/+z-hörnet medurs till −x/−z-hörnet; gaveln däremellan är ståplats.
export const LOW_S0 = 0, LOW_S1 = S.c3[0];
// … och slutar även vid +x-hörnen: där står loungeboxen och gavelns upphöjda sittläktare.
export const LOW_SEGS = [[0, SX], [S.sideN[0], S.c3[0]]];

// +x-gaveln: upphöjd sittläktare. Fronten ligger 2,8 m över isen med en svart vepa; under den en
// mörk nisch med låga svarta gradänger. Mittsektionen har röda stolar (bortaklacken).
export const ENDSTAND = (() => {
  const e = { xF: RL / 2 + 2.7, y0: 2.8, rows: 11, tread: 0.85, riser: 0.42, zT: 20.8, land: 1.2,
    aisleW: 1.2, aisles: [-20.1, -13, -6, 1, 8, 15, 20.1], red: [-6, 8], recessD: 2.8, recessH: 1.75 };
  e.xB = e.xF + e.rows * e.tread; e.xW = e.xB + e.land; e.yTop = e.y0 + e.rows * e.riser;
  return e;
})();

// −x-gaveln: en enda ståplatsläktare bakom målet. Framför den en gång i isnivå, fronten är en
// vit mur med räcke; breda betongsteg upp till gavelväggen. Rak tvärs över huset.
export const TERRACE = (() => {
  const t = { xF: -(RL / 2 + 2.7), y0: 1.8, rows: 10, tread: 1.15, riser: 0.38, zT: 23.3, land: 1.2,
    aisleW: 1.4, aisles: [-22.6, -13.6, -4.5, 4.5, 13.6, 22.6], stairs: [-22.6, -4.5, 4.5, 22.6],
    stairOut: 0.8, stairRows: 3 };
  t.xB = t.xF - t.rows * t.tread; t.xW = t.xB - t.land; t.yTop = t.y0 + t.rows * t.riser;
  return t;
})();
export const CORNER = { xL: -SX / 2, xS: -SX / 2 - 2.5 };   // långsidans slut och hörntrappans bortre kant

// Zoner
export const DEVILS = [S.c3[0], PERIM];                                  // −x-gaveln (s-intervall; platserna ges av TERRACE)
export const AWAY = ENDSTAND.red;                                         // bortasektion: z-intervall i +x-gavelns röda sektion
export const CAM_PLATFORM = { x0: -3.6, x1: 3.6, rows: [2, 5] };          // kamerabalkong, övre +z

// Trappor (s-lägen för mittlinjen), bredd 1.1 m
const aisleLower = [], aisleUpper = [];
for (const [a] of [S.sideP, S.sideN]) for (const u of [0.02, 0.25, 0.5, 0.75, 0.98]) { aisleLower.push(a + SX * u); aisleUpper.push(a + SX * u); }
for (const [a] of [S.c1, S.c2, S.c3, S.c4]) { aisleLower.push(a + ARC * 0.5); aisleUpper.push(a + ARC * 0.5); }
aisleLower.push(S.endP[0] + SZ * 0.5);
export const AISLES = { lower: aisleLower, upper: aisleUpper };
const AISLE_W = 1.15;

function arcLenFactor(s, d) { return pt(s).arc ? Math.max(0.2, stretch(s, d)) : 1; }

// Anropar cb för varje plats: { x, y, z, phi, tier, row, zone, s, d }
export function forEachSeat(cb) {
  const r = rng(42);
  const emit = (tier, row, s, d, y, zone) => {
    const p = pt(s, d);
    cb({ x: p.x, y, z: p.z, phi: p.phi, nx: p.nx, nz: p.nz, tier, row, zone, s, d });
  };
  const inAisle = (s, d, list) => {
    for (const a of list) { let ds = Math.abs(((s - a + PERIM * 1.5) % PERIM) - PERIM / 2); if (ds * arcLenFactor(s, d) < AISLE_W / 2) return true; }
    return false;
  };
  const zoneOf = s => {
    const m = ((s % PERIM) + PERIM) % PERIM;
    if (m >= DEVILS[0] && m <= DEVILS[1]) return 'devils';
    return 'normal';
  };
  const walk = (tier, T, s0, s1, aisles) => {
    for (let row = 0; row < T.rows; row++) {
      const d = T.d0 + T.tread * row + 0.44, y = T.y0 + T.riser * row;
      let s = s0;
      while (s < s1) {
        const zone = zoneOf(s);
        const pitch = 0.5;
        const f = arcLenFactor(s, d);
        const ds = pitch / f;
        const sm = ((s % PERIM) + PERIM) % PERIM;
        let ok = !inAisle(s, d, aisles);
        if (tier === 1) {
          if (sm < SX) { const x = sm - SX / 2; if (x > CAM_PLATFORM.x0 && x < CAM_PLATFORM.x1 && row >= CAM_PLATFORM.rows[0] && row <= CAM_PLATFORM.rows[1]) ok = false; }
        }
        if (ok) emit(tier, row, s + (r() - 0.5) * 0.03, d, y, zone);
        s += ds;
      }
    }
  };
  for (const [a, b] of LOW_SEGS) walk(0, LOWER, a + 0.3, b - 0.3, AISLES.lower);
  for (const [a, b] of UP_SEGS) walk(1, UPPER, a + 0.5, b - 0.5, AISLES.upper);
  // ståplatsläktaren: tre led per (djupt) steg, tätt, plus ett led på övre planet
  const T = TERRACE, sMid = (S.endN[0] + S.endN[1]) / 2, pitch = 0.45;
  const stand = (row, x, y, k) => {
    for (let z = -T.zT + 0.36 + (k % 2) * pitch / 2; z < T.zT - 0.3; z += pitch) {
      if (T.aisles.some(a => Math.abs(z - a) < T.aisleW / 2 + 0.06)) continue;
      cb({ x: x + (r() - 0.5) * 0.08, y, z: z + (r() - 0.5) * 0.05, phi: Math.PI * 1.5, nx: -1, nz: 0, tier: 0, row, zone: 'devils', s: sMid + z * 0.55, d: -RL / 2 - x });
    }
  };
  for (let row = 0; row < T.rows; row++) {
    const y = T.y0 + T.riser * row, x = T.xF - T.tread * row;
    stand(row, x - 0.22, y, 0); stand(row, x - 0.58, y, 1); stand(row, x - 0.94, y, 0);
  }
  stand(T.rows, T.xB - 0.55, T.yTop, 0);
  // +x-gavelns sittläktare: röda sektionen är bortaklack, resten hemmafans; gradängerna i nischen under
  const E = ENDSTAND, eMid = (S.endP[0] + S.endP[1]) / 2;
  const sit = (x, y, row, o) => {
    for (let z = -E.zT + 0.5; z < E.zT - 0.4; z += o.pitch) {
      if (E.aisles.some(a => Math.abs(z - a) < E.aisleW / 2 + 0.1)) continue;
      const red = !o.bench && z > E.red[0] && z < E.red[1];
      cb({ x, y, z: z + (r() - 0.5) * 0.03, phi: Math.PI / 2, nx: 1, nz: 0, tier: 2, row, zone: red ? 'away' : 'home', red, bench: !!o.bench, s: eMid - z * 0.55, d: x - RL / 2 });
    }
  };
  for (let row = 0; row < E.rows; row++) sit(E.xF + E.tread * row + 0.44, E.y0 + E.riser * row, row, { pitch: 0.5 });
  for (let row = 0; row < 2; row++) sit(E.xF + 0.95 + 0.8 * row, 0.35 * (row + 1) - 0.43, row, { pitch: 0.62, bench: true });
}
