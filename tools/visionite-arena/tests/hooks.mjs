// Löser 'three' och 'three/addons/' mot projektets vendor-mapp (samma som sidans import map).
import { pathToFileURL } from 'node:url';
const ROOT = decodeURIComponent(new URL('../', import.meta.url).pathname);
export async function resolve(spec, ctx, next) {
  if (spec === 'three') return { url: pathToFileURL(ROOT + 'vendor/three/three.module.js').href, shortCircuit: true };
  if (spec.startsWith('three/addons/')) return { url: pathToFileURL(ROOT + 'vendor/three/addons/' + spec.slice(13)).href, shortCircuit: true };
  return next(spec, ctx);
}
