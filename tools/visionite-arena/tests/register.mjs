import { register } from 'node:module';
register('./hooks.mjs', import.meta.url);
// minimal DOM-stubbe: canvas som sväljer alla ritanrop
const ctx = new Proxy(function () {}, { get: (t, k) => k === 'measureText' ? () => ({ width: 10 }) : k === 'createLinearGradient' || k === 'createRadialGradient' ? () => ({ addColorStop() {} }) : (typeof k === 'symbol' ? undefined : () => {}), set: () => true });
globalThis.document = { createElement: () => ({ width: 0, height: 0, getContext: () => ctx, style: {} }), createElementNS: () => ({ style: {} }) };
globalThis.self = globalThis;
