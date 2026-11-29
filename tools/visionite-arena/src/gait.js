// Hållningens två grundtal – glidknäts böjning och bålens framåtlutning, i grader – ur åkarens tillstånd.
// Spelet räknar målvärdet och låter det ändras i mänsklig takt (pflex, plean); posen använder de utjämnade
// värdena, eller räknar själv när de saknas (bänken, provbilder). Vilosätt: 0 händerna på knäna,
// 1 upprätt glid, 2 lutad mot klubban, 3 domare med händerna på höfterna.
import { smooth, lerp, clamp } from './geo.js';

export const REST_FLEX = [42, 26, 30, 24], REST_LEAN = [46, 16, 26, 14];
export const restKind = (number, official) => official ? 3 : (typeof number === 'number' ? number : 7) % 3;

export function posture(st, upright, kind, out) {
  const v = st.vs ?? st.speed ?? 0, eff = clamp(st.effort || 0, 0, 1), md = Math.abs(st.mdir || 0);
  const moving = smooth(0.4, 2.0, v), wBack = smooth(1.3, 2.2, md) * smooth(0.5, 1.5, v), start = clamp(st.start || 0, 0, 1) * (1 - wBack);
  const cr = clamp(st.crouch || 0, 0, 1), cele = clamp(st.cele || 0, 0, 1), rest = clamp(st.rest || 0, 0, 1) * (1 - smooth(1.5, 3, v));
  let flex, lean;
  if (upright) { flex = 24 + 30 * Math.max(eff, 0.3 * moving); lean = 12 + 20 * eff + 4 * moving; }
  else { flex = lerp(31 + 19 * moving + 25 * eff * moving, 80, start); lean = lerp(22 + 10 * moving + 16 * eff * moving, 55, start); }      // även stillastående: lätt böjd, redo
  flex = lerp(flex, upright ? 45 : 70, wBack); lean = lerp(lean, upright ? 16 : 22, wBack);
  flex = lerp(flex, REST_FLEX[kind], rest); lean = lerp(lean, REST_LEAN[kind], rest);
  flex = lerp(flex, 82, cr); lean = lerp(lean, 56, cr);
  flex = lerp(flex, 22, cele * 0.85); lean = lerp(lean, 5, cele);
  out.flex = flex; out.lean = lean;
  return out;
}
