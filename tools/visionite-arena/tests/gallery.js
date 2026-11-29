// Galleriets poser: samma tillstånd i mätskriptet (arm2.mjs, Node) och i bildarken (armsheets.js, webbläsaren).
// Tillstånden är valda så som spelet ger dem (se arm2.mjs --live): vs är den utjämnade farten och alltid ≥ 0,
// svängens lutning följer svängfarten (roll = atan(v·turn / g)), och vilosättet väljs av tröjnumret (nummer % 3).
const sk = { speed: 6, vs: 6, effort: 0.8 };
export const POSES = {
  idle: {}, glide: { speed: 4, vs: 4 },
  stride1: { ...sk, phase: 0.6 }, stride2: { ...sk, phase: 2.2 }, stride3: { ...sk, phase: 3.8 }, stride4: { ...sk, phase: 5.3 },
  sprint: { speed: 8, vs: 8, effort: 1, hands: 0, phase: 1.2 }, sprint2: { speed: 8, vs: 8, effort: 1, hands: 0, phase: 4.3 },
  turnL: { speed: 6, vs: 6, turn: 1.0, roll: 0.55, effort: 0.3, phase: 1 }, turnR: { speed: 6, vs: 6, turn: -1.0, roll: -0.55, effort: 0.3, phase: 1 },
  crossL: { speed: 6, vs: 6, turn: 1.0, roll: 0.55, cross: 1, effort: 0.8, phase: 2 }, crossR: { speed: 6, vs: 6, turn: -1.0, roll: -0.55, cross: -1, effort: 0.8, phase: 2 },
  back: { speed: 4, vs: 4, mdir: Math.PI, effort: 0.6, phase: 1.5 }, stop: { speed: 3, vs: 3, brake: 1, side: 1 },
  carry1: { speed: 5, vs: 5, effort: 0.5, carry: 1, cw: 1, phase: 1 }, carry2: { speed: 5, vs: 5, effort: 0.5, carry: 1, cw: 1, phase: 2.6 },
  wrist1: { speed: 4, vs: 4, carry: 1, cw: 1, act: 1, shoot: 0.3 }, wrist2: { speed: 4, vs: 4, act: 1, shoot: 0.62 }, wrist3: { speed: 4, vs: 4, act: 1, shoot: 0.9 },
  slap1: { speed: 2, vs: 2, act: 2, shoot: 0.35 }, slap2: { speed: 2, vs: 2, act: 2, shoot: 0.62 }, slap3: { speed: 2, vs: 2, act: 2, shoot: 0.9 },
  passF: { speed: 4, vs: 4, act: 3, shoot: 0.5 }, passB: { speed: 4, vs: 4, act: 4, shoot: 0.5 },
  recv: { speed: 4, vs: 4, act: 5, shoot: 0.5 }, poke: { speed: 4, vs: 4, act: 6, shoot: 0.5 }, faceoff: { act: 7, shoot: 0.3, crouch: 1 },
  cele: { speed: 3, vs: 3, act: 8, cele: 1 },
  rest0: { rest: 1 }, rest1: { rest: 1 }, rest2: { rest: 1 },
};
// vilosätten: 0 händerna på knäna, 1 upprätt glid med klubban i en hand, 2 lutad mot klubban
export const REST_NUM = { rest0: 45, rest1: 46, rest2: 47 };
