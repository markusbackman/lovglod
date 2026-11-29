// Alla texturer ritas på canvas: isen, LED-sargen, läktarkantens LED-band, tröjor, vepor, mediaskärmen.
import * as THREE from 'three';
import { RL, RW, RC, GOAL_X, BLUE_X, rng } from './geo.js';

export const C = {
  green: '#0f5a41', greenDark: '#0a3a2b', greenTv: '#11704d', gold: '#ffd000', red: '#f12d2d',
  saikBlack: '#141414', saikGold: '#f2b705', white: '#ffffff',
};

// Påhittade lokala sponsorer – inga riktiga varumärken.
export const SPONSORS = [
  { t: 'LÖVGLÖD', bg: '#0a3a2b', fg: '#ffd000' },
  { t: 'NORRSKEN EL', bg: '#0b2a5c', fg: '#ffffff' },
  { t: 'TEGS BYGG & TRÄ', bg: '#ffffff', fg: '#c8102e' },
  { t: 'KVARKEN FRAKT', bg: '#e8590c', fg: '#ffffff' },
  { t: 'BJÖRKSTA BAGERI', bg: '#fff3d6', fg: '#5a3311' },
  { t: 'ÄLVDALA BANK', bg: '#123c69', fg: '#f4d35e' },
  { t: 'VÄSTERBOTTENS BIL', bg: '#1a1a1a', fg: '#ffffff' },
  { t: 'GRANÖ SÅG', bg: '#2f6b2f', fg: '#ffffff' },
  { t: 'UMEÅ ENERGIHUS', bg: '#ffffff', fg: '#0b6fb8' },
  { t: 'NORDSTJÄRNAN FÖRSÄKRING', bg: '#5b1a6e', fg: '#ffffff' },
];

export const assets = { crest: null, saik: null };

export async function loadAssets() {
  const fonts = [
    new FontFace('Antonio', 'url(assets/fonts/Antonio-Variable.ttf)', { weight: '100 700' }),
    new FontFace('Barlow', 'url(assets/fonts/Barlow-SemiBold.ttf)', { weight: '600' }),
    new FontFace('Barlow', 'url(assets/fonts/Barlow-Bold.ttf)', { weight: '700' }),
    new FontFace('Barlow', 'url(assets/fonts/Barlow-Medium.ttf)', { weight: '500' }),
  ];
  await Promise.all(fonts.map(f => f.load().then(l => document.fonts.add(l)).catch(() => {})));
  assets.crest = await new Promise(res => { const i = new Image(); i.onload = () => res(i); i.onerror = () => res(null); i.src = 'assets/bjorkloven.svg'; });
  assets.saik = saikCrest(256);
}

function canvas(w, h) { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; }
function tex(c, o = {}) {
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = o.aniso ?? 8;
  if (o.repeat) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(...o.repeat); }
  if (o.wrapS) t.wrapS = THREE.RepeatWrapping;
  return t;
}
function fitText(g, text, maxW, size, font = 'Antonio', weight = 700) {
  let s = size;
  do { g.font = `${weight} ${s}px ${font}`; s -= 2; } while (g.measureText(text).width > maxW && s > 8);
}

// Eget, generiskt bortalagsmärke (svart sköld, guldbokstäver) – inte klubbens riktiga emblem.
export function saikCrest(n) {
  const c = canvas(n, n), g = c.getContext('2d');
  g.translate(n / 2, n / 2);
  g.beginPath();
  g.moveTo(-n * .42, -n * .44); g.lineTo(n * .42, -n * .44); g.lineTo(n * .42, n * .02);
  g.quadraticCurveTo(n * .40, n * .34, 0, n * .47); g.quadraticCurveTo(-n * .40, n * .34, -n * .42, n * .02); g.closePath();
  g.fillStyle = C.saikBlack; g.fill(); g.lineWidth = n * .05; g.strokeStyle = C.saikGold; g.stroke();
  g.fillStyle = C.saikGold; g.textAlign = 'center'; g.textBaseline = 'middle';
  g.font = `700 ${n * .34}px Antonio`; g.fillText('SAIK', 0, -n * .10);
  g.fillRect(-n * .30, n * .09, n * .60, n * .035);
  g.font = `700 ${n * .11}px Barlow`; g.fillText('SKELLEFTEÅ', 0, n * .22);
  return c;
}

// ── Isen ────────────────────────────────────────────────────────────────────
export function iceTextures() {
  const W = 4096, H = 2048, k = W / RL;
  const c = canvas(W, H), g = c.getContext('2d');
  const X = x => (x + RL / 2) * k, Z = z => (z + RW / 2) * k;
  const r = rng(7);
  g.fillStyle = '#f5f8fb'; g.fillRect(0, 0, W, H);
  // molnig variation i isen
  for (let i = 0; i < 260; i++) {
    const x = r() * W, y = r() * H, rad = 80 + r() * 320;
    const gr = g.createRadialGradient(x, y, 0, x, y, rad);
    const a = 0.035 + r() * 0.04, w = r() > 0.5;
    gr.addColorStop(0, w ? `rgba(255,255,255,${a * 2})` : `rgba(196,212,226,${a})`); gr.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = gr; g.fillRect(x - rad, y - rad, rad * 2, rad * 2);
  }
  // reklam i isen (under linjerna)
  const ad = (x, z, w, s, rot = 0) => {
    g.save(); g.translate(X(x), Z(z)); g.rotate(rot); g.globalAlpha = 0.88;
    const pw = w * k, ph = pw * 0.26;
    g.fillStyle = s.bg; g.beginPath(); g.roundRect(-pw / 2, -ph / 2, pw, ph, ph * 0.12); g.fill();
    g.fillStyle = s.fg; g.textAlign = 'center'; g.textBaseline = 'middle';
    fitText(g, s.t, pw * 0.9, ph * 0.72); g.fillText(s.t, 0, ph * 0.04);
    g.restore();
  };
  ad(-13.6, -10.2, 8.4, SPONSORS[1]); ad(13.6, -10.2, 8.4, SPONSORS[3]);
  ad(-13.6, 10.2, 8.4, SPONSORS[5]); ad(13.6, 10.2, 8.4, SPONSORS[2]);
  ad(-3.7, -11.4, 5.2, SPONSORS[0]); ad(3.7, 11.4, 5.2, SPONSORS[0]);
  ad(3.7, -11.4, 5.2, SPONSORS[7]); ad(-3.7, 11.4, 5.2, SPONSORS[9]);
  // stora cirkelreklamer i zonerna, som i arenan
  const disc = (x, z, s) => {
    g.save(); g.translate(X(x), Z(z)); g.globalAlpha = 0.8;
    g.fillStyle = s.bg; g.beginPath(); g.arc(0, 0, 2.6 * k, 0, 7); g.fill();
    g.strokeStyle = s.fg; g.lineWidth = 0.12 * k; g.beginPath(); g.arc(0, 0, 2.3 * k, 0, 7); g.stroke();
    g.fillStyle = s.fg; g.textAlign = 'center'; g.textBaseline = 'middle';
    const words = s.t.split(' ');
    const lines = words.length > 1 ? [words.slice(0, Math.ceil(words.length / 2)).join(' '), words.slice(Math.ceil(words.length / 2)).join(' ')] : [s.t];
    lines.forEach((l, i) => { fitText(g, l, 3.9 * k, 1.2 * k); g.fillText(l, 0, (i - (lines.length - 1) / 2) * 1.15 * k); });
    g.restore();
  };
  disc(-14.2, 0, SPONSORS[6]); disc(14.2, 0, SPONSORS[8]);

  const red = '#d2202f', blue = '#1f4fa8';
  // linjer
  g.fillStyle = blue; g.fillRect(X(-BLUE_X) - 0.15 * k, 0, 0.3 * k, H); g.fillRect(X(BLUE_X) - 0.15 * k, 0, 0.3 * k, H);
  g.fillStyle = red; g.fillRect(X(0) - 0.15 * k, 0, 0.3 * k, H);
  g.fillRect(X(-GOAL_X) - 0.025 * k, 0, 0.05 * k, H); g.fillRect(X(GOAL_X) - 0.025 * k, 0, 0.05 * k, H);
  // mittlinjens streckning
  g.fillStyle = '#eef3f7'; for (let z = -15; z < 15; z += 0.6) g.fillRect(X(0) - 0.05 * k, Z(z), 0.1 * k, 0.3 * k);
  const circle = (x, z, rad, col, lw = 0.05) => { g.strokeStyle = col; g.lineWidth = lw * k; g.beginPath(); g.arc(X(x), Z(z), rad * k, 0, 7); g.stroke(); };
  const dot = (x, z, rad, col) => { g.fillStyle = col; g.beginPath(); g.arc(X(x), Z(z), rad * k, 0, 7); g.fill(); };
  // mittcirkel + klubbmärke
  g.fillStyle = 'rgba(238,243,247,0.92)'; g.beginPath(); g.arc(X(0), Z(0), 4.45 * k, 0, 7); g.fill();
  if (assets.crest) { const s = 6.6 * k; g.globalAlpha = 0.93; g.drawImage(assets.crest, X(0) - s / 2, Z(0) - s / 2, s, s); g.globalAlpha = 1; }
  circle(0, 0, 4.5, blue); dot(0, 0, 0.15, blue);
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
    const x = sx * 20, z = sz * 7;
    circle(x, z, 4.5, red); dot(x, z, 0.3, red);
    g.fillStyle = red;
    for (const a of [-1, 1]) for (const b of [-1, 1]) {      // hashmärken och L-märken
      g.fillRect(X(x + a * 0.85) - 0.025 * k, Z(z + b * 4.5) - (b < 0 ? 0.6 * k : 0), 0.05 * k, 0.6 * k);
      g.fillRect(X(x + a * 0.6) - (a < 0 ? 1.2 * k : 0), Z(z + b * 0.45) - 0.025 * k, 1.2 * k, 0.05 * k);
      g.fillRect(X(x + a * 0.6) - 0.025 * k, Z(z + b * 0.45) - (b < 0 ? 0.9 * k : 0), 0.05 * k, 0.9 * k);
    }
    dot(sx * (BLUE_X - 1.5), z, 0.3, red);
  }
  // målgårdar
  for (const sx of [-1, 1]) {
    g.save(); g.translate(X(sx * GOAL_X), Z(0)); g.scale(-sx, 1);
    g.beginPath(); g.moveTo(0, -1.22 * k); g.lineTo(1.37 * k, -1.22 * k);
    g.arc(0, 0, 1.83 * k, -Math.asin(1.22 / 1.83), Math.asin(1.22 / 1.83)); g.lineTo(0, 1.22 * k); g.closePath();
    g.fillStyle = 'rgba(96,160,232,0.75)'; g.fill(); g.strokeStyle = red; g.lineWidth = 0.05 * k; g.stroke();
    g.restore();
  }
  // domarhalvcirkel vid sekretariatet (+z)
  g.strokeStyle = red; g.lineWidth = 0.05 * k; g.beginPath(); g.arc(X(0), Z(15), 3 * k, Math.PI, 2 * Math.PI); g.stroke();

  // skridskospår: glans/roughness-karta och ljusa repor i färgen
  const R = 2048, rc = canvas(R, R / 2), rg = rc.getContext('2d');
  rg.fillStyle = '#404040'; rg.fillRect(0, 0, R, R / 2);
  g.lineCap = 'round';
  for (let i = 0; i < 5200; i++) {
    // fler spår i mittzonen och framför målen
    let x = (r() + r() + r()) / 3 * RL - RL / 2, z = (r() + r()) / 2 * RW - RW / 2;
    if (r() < 0.25) { x = (r() < 0.5 ? -1 : 1) * (GOAL_X - 2 - r() * 8); z = (r() - 0.5) * 12; }
    const a0 = r() * 7, len = 0.6 + r() * 5, rad = 1.5 + r() * 14, sweepA = len / rad * (r() < 0.5 ? -1 : 1);
    const cx = x - Math.cos(a0) * rad, cz = z - Math.sin(a0) * rad;
    g.strokeStyle = `rgba(255,255,255,${0.10 + r() * 0.22})`; g.lineWidth = 0.6 + r() * 1.4;
    g.beginPath(); g.arc(X(cx), Z(cz), rad * k, a0, a0 + sweepA, sweepA < 0); g.stroke();
    const kr = R / RL;
    rg.strokeStyle = `rgba(255,255,255,${0.12 + r() * 0.2})`; rg.lineWidth = 1 + r() * 2;
    rg.beginPath(); rg.arc((cx + RL / 2) * kr, (cz + RW / 2) * kr, rad * kr, a0, a0 + sweepA, sweepA < 0); rg.stroke();
  }
  // snö längs sargen
  for (let i = 0; i < 900; i++) {
    const t = r() * 7, e = 0.3 + r() * 1.0;
    const hx = RL / 2 - RC, hz = RW / 2 - RC;
    const side = Math.floor(r() * 4); let x, z;
    if (side === 0) { x = (r() - 0.5) * 2 * hx; z = RW / 2 - e; } else if (side === 1) { x = (r() - 0.5) * 2 * hx; z = -RW / 2 + e; }
    else { const sx = side === 2 ? 1 : -1, sz = r() < 0.5 ? 1 : -1; x = sx * (hx + Math.cos(t % 1.57) * (RC - e)); z = sz * (hz + Math.sin(t % 1.57) * (RC - e)); if (r() < 0.4) { x = sx * (RL / 2 - e); z = (r() - 0.5) * 2 * hz; } }
    const rad = (0.2 + r() * 0.7) * k, gr = g.createRadialGradient(X(x), Z(z), 0, X(x), Z(z), rad);
    gr.addColorStop(0, 'rgba(255,255,255,0.35)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = gr; g.fillRect(X(x) - rad, Z(z) - rad, rad * 2, rad * 2);
  }
  const map = tex(c, { aniso: 16 });
  const rough = new THREE.CanvasTexture(rc); rough.anisotropy = 8;
  return { map, rough };
}

// ── LED-band (sarg och läktarkant) ──────────────────────────────────────────
// En sida = en bildremsa. Remsan ligger fyra gånger runt sargen.
const TEAL = '#0b7a80';
function ledPage(w, h, kind, i = 0) {
  const c = canvas(w, h), g = c.getContext('2d');
  g.textAlign = 'center'; g.textBaseline = 'middle';
  if (kind === 'sponsor') {
    const n = 4;
    for (let j = 0; j < n; j++) {
      const s = SPONSORS[(i + j * 3) % SPONSORS.length], x0 = j * w / n;
      g.fillStyle = s.bg; g.fillRect(x0, 0, w / n + 1, h);
      g.fillStyle = s.fg; fitText(g, s.t, w / n * 0.86, h * 0.74); g.fillText(s.t, x0 + w / n / 2, h * 0.54);
    }
  } else if (kind === 'club') {
    g.fillStyle = C.green; g.fillRect(0, 0, w, h);
    const n = 4;
    for (let j = 0; j < n; j++) {
      const x = (j + 0.5) * w / n;
      g.fillStyle = C.gold; g.font = `700 ${h * 0.74}px Antonio`;
      g.fillText(j % 2 ? 'HEJA LÖVEN' : 'BJÖRKLÖVEN', x + h * 0.5, h * 0.54);
      if (assets.crest) g.drawImage(assets.crest, x - w / n * 0.36, h * 0.06, h * 0.88, h * 0.88);
    }
  } else if (kind === 'goal') {
    const gr = g.createLinearGradient(0, 0, w, 0);
    for (let j = 0; j <= 16; j++) gr.addColorStop(j / 16, j % 2 ? C.gold : '#fff3a0');
    g.fillStyle = gr; g.fillRect(0, 0, w, h);
    g.fillStyle = C.greenDark; g.font = `700 ${h * 0.86}px Antonio`;
    for (let j = 0; j < 8; j++) g.fillText('MÅÅÅL!', (j + 0.5) * w / 8, h * 0.55);
  } else if (kind === 'goalAway') {
    g.fillStyle = '#101010'; g.fillRect(0, 0, w, h);
    g.fillStyle = '#8a8a8a'; g.font = `700 ${h * 0.6}px Antonio`;
    for (let j = 0; j < 8; j++) g.fillText('MÅL SKELLEFTEÅ', (j + 0.5) * w / 8, h * 0.55);
  } else if (kind === 'teal') {
    // sargens grundsida: petrol med ett och samma vita ordmärke upprepat
    g.fillStyle = TEAL; g.fillRect(0, 0, w, h);
    g.fillStyle = '#ffffff'; g.font = `italic 700 ${h * 0.62}px Antonio`;
    for (let j = 0; j < 8; j++) g.fillText('Lövglöd', (j + 0.5) * w / 8, h * 0.55);
  } else if (kind === 'tealMix') {
    // petrol med flera olika vita ordmärken sida vid sida
    g.fillStyle = TEAL; g.fillRect(0, 0, w, h);
    g.fillStyle = '#ffffff';
    for (let j = 0; j < 8; j++) {
      const t = SPONSORS[(j * 3 + 1) % SPONSORS.length].t;
      fitText(g, t, w / 8 * 0.8, h * 0.5, j % 2 ? 'Barlow' : 'Antonio', 700); g.fillText(t, (j + 0.5) * w / 8, h * 0.55);
      g.fillStyle = 'rgba(255,255,255,0.35)'; g.fillRect(j * w / 8, h * 0.25, 2, h * 0.5); g.fillStyle = '#ffffff';
    }
  } else if (kind === 'ribbon') {
    g.fillStyle = TEAL; g.fillRect(0, 0, w, h);
    g.fillStyle = '#ffffff'; g.font = `italic 700 ${h * 0.72}px Antonio`;
    for (let j = 0; j < 12; j++) g.fillText('Lövglöd', (j + 0.5) * w / 12, h * 0.56);
  } else if (kind === 'ribbonOld') {
    g.fillStyle = '#0c7434'; g.fillRect(0, 0, w, h);
    const n = 6;
    for (let j = 0; j < n; j++) {
      const x = (j + 0.5) * w / n;
      g.fillStyle = C.gold; g.font = `700 ${h * 0.7}px Antonio`;
      const t = ['LÖVGLÖD', 'UMEÅ', 'HEJA LÖVEN', 'LÖVGLÖD', 'SEDAN 1970', 'VISIONITE ARENA'][j];
      g.fillText(t, x, h * 0.55);
      g.fillStyle = 'rgba(255,208,0,0.5)'; g.fillRect(j * w / n, h * 0.2, 3, h * 0.6);
    }
  }
  // LED-raster
  g.fillStyle = 'rgba(0,0,0,0.10)';
  for (let x = 0; x < w; x += 4) g.fillRect(x, 0, 1, h);
  return c;
}

export class LedStrip {
  constructor(w, h, kinds) {
    this.w = w; this.h = h;
    this.pages = kinds.map(([k, i]) => ledPage(w, h, k, i));
    this.canvas = canvas(w, h); this.ctx = this.canvas.getContext('2d');
    this.ctx.drawImage(this.pages[0], 0, 0);
    this.texture = tex(this.canvas, { wrapS: true, aniso: 16 });
    this.cur = 0; this.next = 0; this.t = 1; this.hold = 0;
  }
  show(i) { if (i === this.next) return; this.cur = this.next; this.next = i; this.t = 0; }
  update(dt) {
    if (this.t >= 1) return;
    this.t = Math.min(1, this.t + dt / 0.7);
    const g = this.ctx, w = this.w, h = this.h, cut = Math.round(h * this.t);
    g.drawImage(this.pages[this.cur], 0, 0);
    g.drawImage(this.pages[this.next], 0, 0, w, cut, 0, 0, w, cut);      // sveper in uppifrån
    this.texture.needsUpdate = true;
  }
}

// ── Tröjor ──────────────────────────────────────────────────────────────────
// Björklöven hemma: mörkgrön tröja utan ok, gula dubbelränder på ärmar och nederkant, gula siffror.
// Skellefteå borta: gul tröja med svarta axelpartier och breda svarta ärmränder, svarta byxor, gul hjälm.
// (Skellefteås andra ställ är svart med gula ränder; byt SAIK_KIT till 'black' för det.)
export const SAIK_KIT = 'yellow';
const SAIK = SAIK_KIT === 'yellow'
  ? { jersey: '#f5b316', band: '#141414', num: '#141414', numEdge: '#f5b316', helmet: '#f2ae12', sock: '#f5b316' }
  : { jersey: '#151515', band: '#f5b316', num: '#f5b316', numEdge: '#151515', helmet: '#151515', sock: '#151515' };
export const TEAMS = {
  home: { key: 'home', name: 'BJÖRKLÖVEN', abbr: 'BJÖ', jersey: '#14603f', band: '#ffd000', num: '#ffd000', numEdge: '#083526', pants: '#0c4a34', helmet: '#11553b', sock: '#14603f', glove: '#0c4a34' },
  away: { key: 'away', name: 'SKELLEFTEÅ AIK', abbr: 'SKE', ...SAIK, pants: '#141414', glove: '#141414' },
  ref: { key: 'ref', name: 'DOMARE', jersey: '#f2f2f2', pants: '#111111', helmet: '#111111', sock: '#111111', glove: '#111111' },
};

// Tröjan lindas runt bålen: ryggen mitt på vänstra halvan (u = 0.25), bröstet på högra (u = 0.75).
export function jerseyTexture(team, number, name, armband = false) {
  const W = 512, H = 256, c = canvas(W, H), g = c.getContext('2d');
  if (team.key === 'ref') {
    g.fillStyle = '#f2f2f2'; g.fillRect(0, 0, W, H);
    g.fillStyle = '#111'; for (let x = 0; x < W; x += 32) g.fillRect(x, 0, 16, H);
    g.fillStyle = '#111'; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillStyle = '#f2f2f2'; g.fillRect(128 - 44, 70, 88, 80); g.fillStyle = '#111';
    g.font = '700 72px Antonio'; g.fillText(String(number), 128, 114);
    return tex(c);
  }
  g.fillStyle = team.jersey; g.fillRect(0, 0, W, H);
  if (team.key === 'home') {
    // dubbelrand nertill: tunn, bred, tunn
    g.fillStyle = team.band; g.fillRect(0, H - 60, W, 5); g.fillRect(0, H - 50, W, 20); g.fillRect(0, H - 25, W, 5);
  } else {
    // svarta axelpartier (sidorna u = 0 och 0.5), V-krage och en smal rand nertill
    g.fillStyle = team.band;
    for (const x of [0, 256, 512]) g.fillRect(x - 62, 0, 124, 40);
    g.fillRect(0, 0, W, 10); g.fillRect(0, H - 26, W, 8);
    g.fillStyle = '#c8281e'; for (const x of [0, 256, 512]) g.fillRect(x - 62, 40, 124, 3);
  }
  g.textAlign = 'center'; g.textBaseline = 'middle';
  // rygg: namn + nummer
  fitText(g, name, 150, 30, 'Barlow', 700); g.fillStyle = team.num; g.fillText(name, 128, 70);
  g.font = '700 104px Antonio'; g.lineWidth = 6; g.strokeStyle = team.numEdge; g.lineJoin = 'round';
  if (number !== '') { g.strokeText(String(number), 128, 140); g.fillStyle = team.num; g.fillText(String(number), 128, 140); }
  // bröst: märke
  const img = team.key === 'home' ? assets.crest : assets.saik;
  if (img) g.drawImage(img, 384 - 58, 62, 116, 116);
  return tex(c);
}

export function padTexture(team) {
  const c = canvas(64, 192), g = c.getContext('2d');
  g.fillStyle = '#f4f4f0'; g.fillRect(0, 0, 64, 192);
  g.fillStyle = team.key === 'home' ? '#0c4a35' : '#161616'; g.fillRect(0, 0, 64, 30); g.fillRect(0, 150, 64, 14); g.fillRect(0, 0, 9, 192); g.fillRect(55, 0, 9, 192);
  g.fillStyle = team.key === 'home' ? '#ffd000' : '#f5b316'; g.fillRect(9, 30, 46, 7); g.fillRect(9, 143, 46, 7);
  g.strokeStyle = 'rgba(0,0,0,0.18)'; g.lineWidth = 2; for (const y of [58, 78, 98, 118]) { g.beginPath(); g.moveTo(9, y); g.lineTo(55, y); g.stroke(); }
  return tex(c);
}
export function sockTexture(team) {
  const c = canvas(32, 64), g = c.getContext('2d');
  g.fillStyle = team.sock; g.fillRect(0, 0, 32, 64);
  if (team.key === 'home') { g.fillStyle = team.band; g.fillRect(0, 14, 32, 3); g.fillRect(0, 20, 32, 11); g.fillRect(0, 34, 32, 3); }
  else if (team.band) { g.fillStyle = team.band; g.fillRect(0, 10, 32, 10); g.fillRect(0, 28, 32, 10); }
  return tex(c);
}
export function sleeveTexture(team, number) {
  const c = canvas(64, 128), g = c.getContext('2d');
  g.fillStyle = team.jersey; g.fillRect(0, 0, 64, 128);
  if (team.key === 'ref') { g.fillStyle = '#111'; for (let x = 0; x < 64; x += 16) g.fillRect(x, 0, 8, 128); if (number) { g.fillStyle = '#ff6a00'; g.fillRect(0, 30, 64, 26); } return tex(c); }
  if (team.key === 'home') { g.fillStyle = team.band; g.fillRect(0, 70, 64, 5); g.fillRect(0, 80, 64, 20); g.fillRect(0, 105, 64, 5); }
  else { g.fillStyle = team.band; g.fillRect(0, 22, 64, 30); g.fillRect(0, 76, 64, 30); g.fillStyle = '#c8281e'; for (const y of [20, 52, 74, 106]) g.fillRect(0, y, 64, 2); }
  return tex(c);
}

// ── Spelarmodellens atlaser ─────────────────────────────────────────────────
// Två ytor per figur. Tröjatlasen ritas per identitet: bålen runt om, en ärm, oket sett uppifrån,
// ansiktet, hjälmnumret och klubban. Lagatlasen delas av hela laget: hjälm, byxor, strumpor,
// handskar, skridskor och målvaktens utrustning. Rutorna är [x, y, bredd, höjd] i pixlar.
export const JW = 1024, JH = 768, KW = 1024, KH = 512;
export const JR = {
  torso: [0, 0, 1024, 512], sleeve: [0, 512, 256, 256], face: [256, 512, 256, 256], yoke: [512, 512, 320, 176],
  helmNo: [512, 688, 128, 64], skin: [648, 696, 48, 48], hair: [712, 696, 48, 48], knob: [776, 696, 48, 48],
  stick: [832, 512, 64, 256], tape: [896, 512, 128, 64], paddle: [896, 576, 128, 192],
};
export const KR = {
  helmet: [0, 0, 256, 256], mask: [256, 0, 256, 256], cage: [512, 0, 192, 192], pad: [704, 0, 128, 256], sock: [832, 0, 64, 256],
  gloveCuff: [896, 0, 128, 88], gloveHand: [896, 88, 128, 72], gloveRoll: [904, 168, 48, 40], gloveFinger: [968, 168, 48, 40],
  pants: [8, 264, 48, 48], boot: [72, 264, 48, 48], tongue: [136, 264, 48, 48], holder: [200, 264, 48, 48], runner: [264, 264, 48, 48],
  guard: [328, 264, 48, 48], strap: [392, 264, 48, 48], band: [456, 264, 48, 48],
  trouser: [8, 328, 48, 48], whistle: [72, 328, 48, 48], padSide: [136, 328, 48, 48], lace: [200, 328, 48, 48],
  blocker: [512, 256, 128, 256], trapper: [640, 256, 192, 256],
};
// Glans per ruta i lagatlasen (0 = blankt, 1 = matt)
const KROUGH = { helmet: 0.25, mask: 0.3, cage: 0.35, pad: 0.6, sock: 0.85, gloveCuff: 0.6, gloveHand: 0.62, gloveRoll: 0.55, gloveFinger: 0.6,
  pants: 0.9, boot: 0.45, tongue: 0.7, holder: 0.35, runner: 0.22, guard: 0.85, strap: 0.6, band: 0.3, trouser: 0.85, whistle: 0.3, padSide: 0.6, lace: 0.8, blocker: 0.55, trapper: 0.6 };

const FACES = [                       // hy, hår, skäggväxt
  ['#f0c8a4', '#c9a468', 0.0], ['#e9b990', '#5a3d25', 0.55], ['#f3d0b2', '#2a1d14', 0.25], ['#d9a47c', '#1d1510', 0.8],
  ['#b9805a', '#120d0a', 0.35], ['#eec3a0', '#8a5a2c', 0.9], ['#e2b08a', '#3b2a1c', 0.0], ['#f1cdb0', '#b88a4a', 0.45],
];
const shade = (hex, k) => { const c = new THREE.Color(hex).convertLinearToSRGB(); c.multiplyScalar(k); return `rgb(${[c.r, c.g, c.b].map(v => Math.round(Math.min(1, v) * 255)).join(',')})`; };

function paintFace(g, R, seed) {
  const [x0, y0, w, h] = R, [skin, hair, beard] = FACES[seed % FACES.length];
  const X = u => x0 + u * w, Y = v => y0 + (1 - v) * h;       // u runt huvudet (0.5 = rakt fram), v från haka till hjässa
  g.save(); g.beginPath(); g.rect(x0, y0, w, h); g.clip();
  g.fillStyle = skin; g.fillRect(x0, y0, w, h);
  // sidorna lite mörkare, kinderna varmare
  let gr = g.createLinearGradient(X(0.22), 0, X(0.78), 0);
  gr.addColorStop(0, 'rgba(60,30,20,0.28)'); gr.addColorStop(0.25, 'rgba(60,30,20,0)'); gr.addColorStop(0.75, 'rgba(60,30,20,0)'); gr.addColorStop(1, 'rgba(60,30,20,0.28)');
  g.fillStyle = gr; g.fillRect(x0, y0, w, h);
  for (const s of [-1, 1]) { gr = g.createRadialGradient(X(0.5 + s * 0.085), Y(0.40), 1, X(0.5 + s * 0.085), Y(0.40), w * 0.06); gr.addColorStop(0, 'rgba(205,90,80,0.22)'); gr.addColorStop(1, 'rgba(205,90,80,0)'); g.fillStyle = gr; g.fillRect(x0, y0, w, h); }
  // skäggväxt över käke och överläpp
  if (beard > 0) {
    gr = g.createLinearGradient(0, Y(0.48), 0, Y(0.0)); gr.addColorStop(0, 'rgba(0,0,0,0)'); gr.addColorStop(0.45, hair); gr.addColorStop(1, hair);
    g.globalAlpha = beard * 0.75; g.fillStyle = gr; g.fillRect(X(0.24), Y(0.48), w * 0.52, h * 0.48);
    g.globalAlpha = beard * 0.5; g.fillStyle = hair; g.fillRect(X(0.44), Y(0.345), w * 0.12, h * 0.045); g.globalAlpha = 1;
  }
  // hår: nacke, sidor och polisonger (resten ligger under hjälmen)
  g.fillStyle = hair; g.fillRect(x0, y0, w * 0.215, h * 0.72); g.fillRect(X(0.785), y0, w * 0.215, h * 0.72);
  g.fillRect(X(0.215), y0, w * 0.035, h * 0.52); g.fillRect(X(0.75), y0, w * 0.035, h * 0.52);
  g.fillRect(x0, y0, w, h * 0.16);
  // skugga under hjälmkanten
  gr = g.createLinearGradient(0, Y(0.80), 0, Y(0.60)); gr.addColorStop(0, 'rgba(0,0,0,0.55)'); gr.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = gr; g.fillRect(x0, Y(0.80), w, h * 0.2);
  // ögon och ögonbryn
  for (const s of [-1, 1]) {
    const ex = X(0.5 + s * 0.058), ey = Y(0.555);
    g.fillStyle = 'rgba(70,35,25,0.35)'; g.beginPath(); g.ellipse(ex, ey, w * 0.036, h * 0.028, 0, 0, 7); g.fill();
    g.fillStyle = '#f4efe8'; g.beginPath(); g.ellipse(ex, ey, w * 0.026, h * 0.014, 0, 0, 7); g.fill();
    g.fillStyle = '#2b2118'; g.beginPath(); g.arc(ex, ey, h * 0.013, 0, 7); g.fill();
    g.strokeStyle = shade(hair, 0.8); g.lineWidth = h * 0.016; g.lineCap = 'round';
    g.beginPath(); g.moveTo(ex - s * w * 0.03, Y(0.60)); g.lineTo(ex + s * w * 0.028, Y(0.612)); g.stroke();
  }
  // näsa och mun
  g.strokeStyle = 'rgba(90,45,30,0.4)'; g.lineWidth = h * 0.012;
  g.beginPath(); g.moveTo(X(0.482), Y(0.53)); g.lineTo(X(0.478), Y(0.42)); g.moveTo(X(0.518), Y(0.53)); g.lineTo(X(0.522), Y(0.42)); g.stroke();
  g.fillStyle = 'rgba(70,30,20,0.5)'; g.fillRect(X(0.474), Y(0.405), w * 0.052, h * 0.014);
  g.strokeStyle = 'rgba(120,45,40,0.85)'; g.lineWidth = h * 0.016; g.beginPath(); g.moveTo(X(0.455), Y(0.285)); g.quadraticCurveTo(X(0.5), Y(0.27), X(0.545), Y(0.285)); g.stroke();
  g.restore();
}

// Tröjatlasen. Ryggen ligger mitt på vänstra halvan av bålen (u = 0.25), bröstet på högra (u = 0.75).
// o: { armband (huvuddomare), goalie }
export function jerseyAtlas(team, number, name, o = {}) {
  const c = canvas(JW, JH), g = c.getContext('2d'), ref = team.key === 'ref', home = team.key === 'home';
  const seed = (typeof number === 'number' ? number : 0) * 7 + (name ? name.length : 3) + (o.seed || 0);
  const inR = (R, fn) => { g.save(); g.beginPath(); g.rect(R[0], R[1], R[2], R[3]); g.clip(); g.translate(R[0], R[1]); fn(R[2], R[3]); g.restore(); };
  g.fillStyle = team.jersey; g.fillRect(0, 0, JW, JH);
  g.textAlign = 'center'; g.textBaseline = 'middle'; g.lineJoin = 'round';

  // ── bålen ──
  inR(JR.torso, (W, H) => {
    if (ref) {
      g.fillStyle = '#f2f2f2'; g.fillRect(0, 0, W, H); g.fillStyle = '#111';
      for (let x = 0; x < W; x += 64) g.fillRect(x, 0, 32, H);
      g.fillStyle = '#f2f2f2'; g.fillRect(256 - 84, 120, 168, 170); g.fillStyle = '#111';
      g.font = '700 170px Antonio'; g.fillText(String(number), 256, 212);
      g.fillStyle = '#111'; g.fillRect(0, H - 26, W, 26);                          // resår nertill
    } else {
      if (home) {
        // gula ränder nertill: tunn, bred, tunn
        g.fillStyle = team.band; g.fillRect(0, H - 120, W, 10); g.fillRect(0, H - 100, W, 40); g.fillRect(0, H - 50, W, 10);
      } else {
        // svarta axelpartier vid sidorna (u = 0 och 0.5) med röd passpoal, smal rand nertill
        g.fillStyle = team.band;
        for (const x of [0, 512, 1024]) g.fillRect(x - 124, 0, 248, 86);
        g.fillRect(0, H - 54, W, 16);
        g.fillStyle = '#c8281e'; for (const x of [0, 512, 1024]) g.fillRect(x - 124, 86, 248, 6);
      }
      // rygg: namn och nummer (siffrorna cirka 27 cm höga, namnet 8 cm)
      g.fillStyle = team.num; fitText(g, name, 320, 98, 'Barlow', 700); g.fillText(name, 256, home ? 84 : 96);
      if (number !== '') {
        g.font = '700 300px Antonio'; g.lineWidth = 14; g.strokeStyle = team.numEdge;
        g.strokeText(String(number), 256, 262); g.fillStyle = team.num; g.fillText(String(number), 256, 262);
      }
      // bröst: märke, och en vit sponsorrad ovanför
      const img = home ? assets.crest : assets.saik;
      if (img) g.drawImage(img, 768 - 128, 108, 256, 256);
      const sp = SPONSORS[home ? 0 : 6];
      g.fillStyle = home ? '#ffffff' : '#141414'; fitText(g, sp.t, 190, 40, 'Barlow', 700); g.fillText(sp.t, 768, 62);
      // skuggning: mörkare under armarna och mot nederkanten
      for (const x of [0, 512, 1024]) { const gr = g.createLinearGradient(x - 90, 0, x + 90, 0); gr.addColorStop(0, 'rgba(0,0,0,0)'); gr.addColorStop(0.5, 'rgba(0,0,0,0.22)'); gr.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = gr; g.fillRect(x - 90, 90, 180, H - 90); }
    }
    const gr = g.createLinearGradient(0, H - 90, 0, H); gr.addColorStop(0, 'rgba(0,0,0,0)'); gr.addColorStop(1, 'rgba(0,0,0,0.18)'); g.fillStyle = gr; g.fillRect(0, H - 90, W, 90);
  });

  // ── ärmen: u runt armen (0.5 = utsidan), överkanten vid axeln ──
  inR(JR.sleeve, (W, H) => {
    if (ref) {
      g.fillStyle = '#f2f2f2'; g.fillRect(0, 0, W, H); g.fillStyle = '#111'; for (let x = 0; x < W; x += 64) g.fillRect(x, 0, 32, H);
      if (o.armband) { g.fillStyle = '#ff6a00'; g.fillRect(0, 44, W, 42); }       // orange band, bara på överarmen
      g.fillStyle = '#111'; g.fillRect(0, H - 14, W, 14);
      return;
    }
    if (home) { g.fillStyle = team.band; g.fillRect(0, 118, W, 6); g.fillRect(0, 130, W, 22); g.fillRect(0, 158, W, 6); }
    else {
      g.fillStyle = team.band; g.fillRect(0, 0, W, 34); g.fillRect(0, 118, W, 46); g.fillRect(0, 214, W, 42);
      g.fillStyle = '#c8281e'; for (const y of [34, 115, 164, 211]) g.fillRect(0, y, W, 3);
    }
    if (number !== '') { g.font = '700 62px Antonio'; g.fillStyle = team.num; g.fillText(String(number), W / 2, 76); }
  });

  // ── oket sett uppifrån: x = ±0,40 m över bredden, bröstsidan uppåt ──
  inR(JR.yoke, (W, H) => {
    const cx = W / 2, cy = H / 2;
    if (ref) { g.fillStyle = '#f2f2f2'; g.fillRect(0, 0, W, H); g.fillStyle = '#111'; for (let x = cx % 36 - 36; x < W; x += 36) g.fillRect(x, 0, 18, H); }
    else if (!home) { g.fillStyle = team.band; g.fillRect(0, 0, cx - 52, H); g.fillRect(cx + 52, 0, cx - 52, H); g.fillStyle = '#c8281e'; g.fillRect(cx - 55, 0, 3, H); g.fillRect(cx + 52, 0, 3, H); }
    else {
      // små vita sponsormärken på axlarna
      g.fillStyle = '#ffffff'; g.font = '700 13px Barlow';
      [[-88, 30, 3], [88, 30, 4], [-88, -30, 1], [88, -30, 7]].forEach(([x, y, i]) => { g.save(); g.translate(cx + x, cy + y); if (y < 0) g.rotate(Math.PI); g.fillText(SPONSORS[i].t.split(' ')[0], 0, 0); g.restore(); });      // bröstsidans text läses framifrån
    }
    // kragen
    g.strokeStyle = ref ? '#111' : home ? team.band : team.band; g.lineWidth = 9; g.beginPath(); g.ellipse(cx, cy, 41, 37, 0, 0, 7); g.stroke();
    g.fillStyle = ref ? '#111' : shade(team.jersey, 0.6); g.beginPath(); g.ellipse(cx, cy, 36, 32, 0, 0, 7); g.fill();
  });

  inR(JR.face, (W, H) => paintFace(g, [0, 0, W, H], seed));
  const [skin, hair] = FACES[seed % FACES.length];
  g.fillStyle = skin; g.fillRect(JR.skin[0] - 8, JR.skin[1] - 8, 64, 64);
  g.fillStyle = hair; g.fillRect(JR.hair[0] - 8, JR.hair[1] - 8, 64, 64);
  g.fillStyle = '#f4f4f0'; g.fillRect(JR.knob[0] - 8, JR.knob[1] - 8, 64, 64);

  // litet vitt nummer bak på hjälmen
  inR(JR.helmNo, (W, H) => { g.fillStyle = team.helmet; g.fillRect(0, 0, W, H); if (number !== '' && !ref) { g.fillStyle = home ? '#ffffff' : '#141414'; g.font = '700 58px Antonio'; g.fillText(String(number), W / 2, H / 2 + 4); } });

  // klubban: skaftet (nederkant vid bladet), tejpen på bladet, målvaktens breda nederdel
  const dark = (seed % 3) !== 0, shaft = team.key === 'away' ? (dark ? '#1c1c1c' : '#e9e4d6') : (dark ? '#1b1b1b' : '#23272b');
  inR(JR.stick, (W, H) => {
    g.fillStyle = shaft; g.fillRect(0, 0, W, H);
    g.fillStyle = home ? team.band : '#f5b316'; g.fillRect(0, H - 60, W, 5); g.fillRect(0, H - 96, W, 14);
    g.fillStyle = '#d9d9d4'; g.fillRect(0, H - 128, W, 12);
    g.fillStyle = '#f4f4f0'; g.fillRect(0, 0, W, 34);                           // grepptejp upptill
    g.fillStyle = 'rgba(0,0,0,0.12)'; for (let y = 3; y < 34; y += 6) g.fillRect(0, y, W, 1);
  });
  inR(JR.tape, (W, H) => {
    const white = seed % 2 === 0; g.fillStyle = white ? '#ecebe6' : '#151515'; g.fillRect(0, 0, W, H);
    g.strokeStyle = white ? 'rgba(0,0,0,0.13)' : 'rgba(255,255,255,0.10)'; g.lineWidth = 1.5;
    for (let x = -H; x < W; x += 9) { g.beginPath(); g.moveTo(x, H); g.lineTo(x + H * 0.35, 0); g.stroke(); }
    g.fillStyle = shaft; g.fillRect(0, 0, 10, H);                               // hälen är otejpad
  });
  inR(JR.paddle, (W, H) => {
    g.fillStyle = '#f2f1ec'; g.fillRect(0, 0, W, H);
    g.fillStyle = home ? team.jersey : '#141414'; g.fillRect(0, 30, W, 46); g.fillStyle = home ? team.band : '#f5b316'; g.fillRect(0, 84, W, 10);
  });
  return tex(c, { aniso: 8 });
}

// Lagatlasen (färg) och den gemensamma glanskartan.
let kitRough = null;
export function kitRoughness() {
  if (kitRough) return kitRough;
  const c = canvas(KW, KH), g = c.getContext('2d');
  g.fillStyle = 'rgb(204,204,204)'; g.fillRect(0, 0, KW, KH);
  for (const k of Object.keys(KR)) { const [x, y, w, h] = KR[k], v = Math.round(KROUGH[k] * 255); g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(x - 8 * (w < 64), y - 8 * (w < 64), w + 16 * (w < 64), h + 16 * (w < 64)); }
  // genomskinlig tejp över strumpan nedanför knät och ovanför skridskon
  const [sx, sy, sw, sh] = KR.sock; g.fillStyle = 'rgb(140,140,140)'; g.fillRect(sx, sy + sh * 0.31, sw, sh * 0.06); g.fillRect(sx, sy + sh * 0.88, sw, sh * 0.07);
  kitRough = new THREE.CanvasTexture(c); kitRough.anisotropy = 4;
  return kitRough;
}
export function kitAtlas(team) {
  const c = canvas(KW, KH), g = c.getContext('2d'), home = team.key === 'home', ref = team.key === 'ref';
  const acc = ref ? '#111111' : home ? '#ffd000' : '#f5b316', main = ref ? '#111111' : home ? team.jersey : '#141414';
  const sw = (k, col) => { const [x, y, w, h] = KR[k]; g.fillStyle = col; g.fillRect(x - 8, y - 8, w + 16, h + 16); };
  const inR = (R, fn) => { g.save(); g.beginPath(); g.rect(R[0], R[1], R[2], R[3]); g.clip(); g.translate(R[0], R[1]); fn(R[2], R[3]); g.restore(); };
  g.fillStyle = team.pants; g.fillRect(0, 0, KW, KH);
  sw('pants', team.pants); sw('boot', '#16171a'); sw('tongue', '#2a2c30'); sw('holder', '#f1f1ee'); sw('runner', '#dfe5ea'); sw('guard', '#17181a');
  sw('strap', '#101010'); sw('band', '#e8ebee'); sw('trouser', '#131313'); sw('whistle', '#cfd3d6'); sw('padSide', '#efefea'); sw('lace', '#e8e6df');
  // hjälmen uppifrån: skal, luftspringor, två ryggar
  inR(KR.helmet, (W, H) => {
    g.fillStyle = team.helmet; g.fillRect(0, 0, W, H);
    const gr = g.createRadialGradient(W / 2, H / 2, 20, W / 2, H / 2, 150); gr.addColorStop(0, 'rgba(255,255,255,0.10)'); gr.addColorStop(1, 'rgba(0,0,0,0.18)'); g.fillStyle = gr; g.fillRect(0, 0, W, H);
    g.fillStyle = 'rgba(0,0,0,0.6)';
    for (const sx of [-1, 1]) for (const z of [-0.5, -0.17, 0.16]) { g.beginPath(); g.roundRect(W / 2 + sx * 0.25 * W - 9, H / 2 - z * H * 0.5 - 20, 18, 40, 7); g.fill(); }
    for (const z of [-0.34, 0.0, 0.32]) { g.beginPath(); g.roundRect(W / 2 - 7, H / 2 - z * H * 0.5 - 15, 14, 30, 6); g.fill(); }
    g.fillStyle = ref ? '#f2f2f2' : home ? '#ffd000' : '#141414'; g.fillRect(W / 2 - 30, 30, 60, 5);          // dekalrand i pannan (rutans överkant är fram)
  });
  // målvaktsmasken framifrån
  inR(KR.mask, (W, H) => {
    // målad i klubbens färg: gula löv på kinderna, en smal vit rand över hjässan och hakan (vitt är bara accent)
    g.fillStyle = ref ? '#111111' : home ? team.helmet : '#161616'; g.fillRect(0, 0, W, H);
    const gr = g.createLinearGradient(0, 0, 0, H); gr.addColorStop(0, 'rgba(255,255,255,0.10)'); gr.addColorStop(1, 'rgba(0,0,0,0.22)'); g.fillStyle = gr; g.fillRect(0, 0, W, H);
    for (const s of [-1, 1]) {
      const X = u => W / 2 + s * u * W;
      g.fillStyle = acc;
      g.beginPath(); g.moveTo(X(0.10), H * 0.05); g.quadraticCurveTo(X(0.44), H * 0.10, X(0.42), H * 0.36); g.quadraticCurveTo(X(0.20), H * 0.28, X(0.10), H * 0.05); g.fill();      // lövet över tinningen
      g.beginPath(); g.moveTo(X(0.42), H * 0.56); g.quadraticCurveTo(X(0.40), H * 0.84, X(0.12), H * 0.95); g.quadraticCurveTo(X(0.20), H * 0.72, X(0.42), H * 0.56); g.fill();      // och över käken
      g.strokeStyle = 'rgba(0,0,0,0.35)'; g.lineWidth = 2; g.beginPath(); g.moveTo(X(0.12), H * 0.07); g.lineTo(X(0.40), H * 0.33); g.moveTo(X(0.40), H * 0.59); g.lineTo(X(0.14), H * 0.93); g.stroke();
    }
    g.fillStyle = '#f1f1ec'; g.fillRect(W / 2 - W * 0.045, 0, W * 0.09, H * 0.25); g.fillRect(W / 2 - W * 0.045, H * 0.68, W * 0.09, H * 0.32);
    g.fillStyle = '#17110e'; g.beginPath(); g.ellipse(W / 2, H * 0.455, W * 0.32, H * 0.175, 0, 0, 7); g.fill();          // öppningen bakom gallret
    g.fillStyle = '#7d5a45'; g.beginPath(); g.ellipse(W / 2, H * 0.475, W * 0.20, H * 0.115, 0, 0, 7); g.fill();
    g.fillStyle = '#1b1411'; g.fillRect(W / 2 - 40, H * 0.43, 26, 7); g.fillRect(W / 2 + 14, H * 0.43, 26, 7);
  });
  // gallret: ogenomskinliga stänger, resten genomskinligt (alphaTest)
  { const [x, y, w, h] = KR.cage; g.fillStyle = '#d4d8dc'; g.fillRect(x, y, w, h); g.clearRect(x + 10, y + 10, w - 20, h - 20); }
  inR(KR.cage, (W, H) => {
    g.strokeStyle = '#d4d8dc'; g.lineWidth = 9; g.lineCap = 'round';
    for (const yy of [0.10, 0.30, 0.50, 0.70, 0.90]) { g.beginPath(); g.moveTo(4, yy * H); g.lineTo(W - 4, yy * H); g.stroke(); }
    for (const xx of [0.04, 0.24, 0.42, 0.58, 0.76, 0.96]) { g.beginPath(); g.moveTo(xx * W, 4); g.lineTo(xx * W, H - 4); g.stroke(); }
  });
  // benskydd, stöt och plock
  const padLike = (W, H, rows) => {
    g.fillStyle = '#f4f4f0'; g.fillRect(0, 0, W, H);
    g.fillStyle = main; g.fillRect(0, 0, W, H * 0.16); g.fillRect(0, H * 0.78, W, H * 0.07); g.fillRect(0, 0, W * 0.14, H); g.fillRect(W * 0.86, 0, W * 0.14, H);
    g.fillStyle = acc; g.fillRect(W * 0.14, H * 0.16, W * 0.72, H * 0.035); g.fillRect(W * 0.14, H * 0.745, W * 0.72, H * 0.035);
    g.strokeStyle = 'rgba(0,0,0,0.2)'; g.lineWidth = 2; for (const yy of rows) { g.beginPath(); g.moveTo(W * 0.14, yy * H); g.lineTo(W * 0.86, yy * H); g.stroke(); }
  };
  inR(KR.pad, (W, H) => padLike(W, H, [0.30, 0.40, 0.50, 0.60]));
  inR(KR.blocker, (W, H) => padLike(W, H, []));
  inR(KR.trapper, (W, H) => {
    g.fillStyle = '#f4f4f0'; g.fillRect(0, 0, W, H); g.fillStyle = main; g.fillRect(0, 0, W, H * 0.2); g.fillRect(0, H * 0.82, W, H * 0.18);
    g.strokeStyle = acc; g.lineWidth = 8; g.beginPath(); g.moveTo(W * 0.5, H * 0.24); g.lineTo(W * 0.5, H * 0.74); g.moveTo(W * 0.25, H * 0.3); g.lineTo(W * 0.75, H * 0.3); g.stroke();
    g.strokeStyle = 'rgba(0,0,0,0.25)'; g.lineWidth = 2; for (let i = 1; i < 6; i++) { g.beginPath(); g.moveTo(W * 0.2, H * (0.3 + i * 0.07)); g.lineTo(W * 0.8, H * (0.3 + i * 0.07)); g.stroke(); }
  });
  // strumpan: överkanten strax ovanför knät
  inR(KR.sock, (W, H) => {
    g.fillStyle = team.sock; g.fillRect(0, 0, W, H);
    if (home) { g.fillStyle = team.band; g.fillRect(0, 98, W, 7); g.fillRect(0, 111, W, 26); g.fillRect(0, 143, W, 7); }
    else if (team.band) { g.fillStyle = team.band; g.fillRect(0, 62, W, 40); g.fillRect(0, 138, W, 40); }
    g.fillStyle = 'rgba(255,255,255,0.10)'; g.fillRect(0, H * 0.31, W, H * 0.06); g.fillRect(0, H * 0.88, W, H * 0.07);
  });
  // handsken: krage, handrygg och handflata, vulster och fingrar
  inR(KR.gloveCuff, (W, H) => { g.fillStyle = team.glove; g.fillRect(0, 0, W, H); g.fillStyle = acc; g.fillRect(0, 14, W, 12); g.fillStyle = '#f2f2ee'; g.fillRect(0, 34, W, 5); });
  inR(KR.gloveHand, (W, H) => { g.fillStyle = team.glove; g.fillRect(0, 0, W, H); g.fillStyle = '#b3a892'; g.fillRect(0, 0, W / 2, H); });
  { const [x, y, w, h] = KR.gloveRoll; g.fillStyle = team.glove; g.fillRect(x - 8, y - 8, w + 16, h + 16); g.fillStyle = acc; g.fillRect(x - 8, y - 8, w + 16, 14); }
  sw('gloveFinger', team.glove);
  const t = tex(c, { aniso: 4 });
  return t;
}

// ── Vepor i taket ───────────────────────────────────────────────────────────
// Hedersvepa: mörkgrönt tyg, gul text. Namn överst, dubbla smala ränder, stort nummer, dubbla ränder,
// klubbmärket nederst. kind 'title' (SM GULD): märket i mitten och årtalet nederst.
export function bannerTexture(top, big, kind = 'number') {
  const W = 256, H = 590, c = canvas(W, H), g = c.getContext('2d');
  g.fillStyle = '#12513a'; g.fillRect(0, 0, W, H);
  g.fillStyle = 'rgba(0,0,0,0.10)'; g.fillRect(0, 0, W, 6); g.fillRect(0, H - 6, W, 6);
  const gold = '#e9c22f', y1 = 122, y2 = kind === 'title' ? 372 : 398;
  g.fillStyle = gold;
  for (const y of [y1, y2]) { g.fillRect(0, y, W, 7); g.fillRect(0, y + 14, W, 7); }
  g.textAlign = 'center'; g.textBaseline = 'middle';
  fitText(g, top, 218, 62); g.fillText(top, W / 2, 68);
  const crest = (cy, s) => { if (assets.crest) g.drawImage(assets.crest, W / 2 - s / 2, cy - s / 2, s, s); };
  if (kind === 'title') { crest((y1 + 21 + y2) / 2, 190); fitText(g, big, 200, 96); g.fillText(big, W / 2, (y2 + 21 + H) / 2 + 4); }
  else { fitText(g, big, 190, 230); g.fillText(big, W / 2, (y1 + 21 + y2) / 2 + 10); crest((y2 + 21 + H) / 2, 120); }
  return tex(c);
}

// Stor hängande vepa på Green Devils-gaveln: petrol med gul rubrikplatta. Påhittad text och avsändare.
export function hangBannerTexture() {
  const c = canvas(640, 480), g = c.getContext('2d');
  g.fillStyle = '#0b6a62'; g.fillRect(0, 0, 640, 480);
  g.fillStyle = '#0d7a70'; g.fillRect(0, 0, 640, 12);
  g.fillStyle = C.gold; g.beginPath(); g.roundRect(70, 60, 500, 130, 26); g.fill();
  g.fillStyle = '#0a3a2b'; g.textAlign = 'center'; g.textBaseline = 'middle';
  fitText(g, 'VI ÄR LÖVEN', 440, 104); g.fillText('VI ÄR LÖVEN', 320, 130);
  g.fillStyle = '#ffffff';
  fitText(g, 'Från första nedsläpp', 480, 50, 'Barlow', 600); g.fillText('Från första nedsläpp', 320, 250);
  g.fillText('till sista signalen.', 320, 310);
  g.fillStyle = 'rgba(255,255,255,0.85)'; fitText(g, SPONSORS[8].t, 300, 30, 'Barlow', 700); g.fillText(SPONSORS[8].t, 320, 420);
  return tex(c);
}

// ── Reklamskyltar på väggarna ───────────────────────────────────────────────
export function signTexture(i) {
  const s = SPONSORS[i % SPONSORS.length], c = canvas(512, 128), g = c.getContext('2d');
  g.fillStyle = s.bg; g.fillRect(0, 0, 512, 128);
  g.fillStyle = s.fg; g.textAlign = 'center'; g.textBaseline = 'middle';
  fitText(g, s.t, 460, 92); g.fillText(s.t, 256, 70);
  return tex(c);
}

// ── Småmönster ──────────────────────────────────────────────────────────────
export function netTexture(lw = 3) {
  const c = canvas(64, 64), g = c.getContext('2d');
  g.clearRect(0, 0, 64, 64); g.strokeStyle = 'rgba(235,235,235,0.9)'; g.lineWidth = lw;
  g.beginPath(); g.moveTo(0, 0); g.lineTo(64, 64); g.moveTo(64, 0); g.lineTo(0, 64); g.stroke();
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 4; t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
export function roofTexture() {
  const c = canvas(256, 256), g = c.getContext('2d'), r = rng(3);
  // träullsplattor i sandbeige med synliga skarvar (en ruta = 2,5 × 2,4 m, plattor 0,6 × 1,2 m)
  g.fillStyle = '#c9b68c'; g.fillRect(0, 0, 256, 256);
  for (let i = 0; i < 2600; i++) { g.fillStyle = `rgba(${r() < 0.5 ? '110,92,60' : '240,228,196'},${r() * 0.09})`; g.fillRect(r() * 256, r() * 256, 2 + r() * 14, 1 + r() * 2); }
  for (let j = 0; j < 4; j++) for (let k = 0; k < 2; k++) { g.fillStyle = `rgba(${r() < 0.5 ? '90,70,40' : '255,245,215'},${0.03 + r() * 0.05})`; g.fillRect(j * 64, k * 128, 64, 128); }
  g.fillStyle = 'rgba(70,55,32,0.55)';
  for (let j = 0; j < 4; j++) g.fillRect(j * 64, 0, 2, 256);
  for (let k = 0; k < 2; k++) g.fillRect(0, k * 128, 256, 2);
  return tex(c, { repeat: [1, 1] });
}
export function woodTexture() {
  const c = canvas(256, 64), g = c.getContext('2d'), r = rng(11);
  g.fillStyle = '#9a6331'; g.fillRect(0, 0, 256, 64);
  for (let y = 0; y < 64; y += 5) { g.fillStyle = `rgba(${r() < 0.5 ? '60,30,10' : '200,140,80'},${0.08 + r() * 0.14})`; g.fillRect(0, y, 256, 1 + r() * 3); }
  return tex(c, { repeat: [1, 1] });
}
// ── +x-gaveln: loungebox, sittläktare, gavelvägg ─────────────────────────────
// Beige ribbad panel; en ruta = 1 × 1 m.
export function slatTexture() {
  const c = canvas(128, 128), g = c.getContext('2d'), r = rng(21);
  g.fillStyle = '#cdb98e'; g.fillRect(0, 0, 128, 128);
  for (let x = 0; x < 128; x += 8) { g.fillStyle = `rgba(95,75,45,${0.35 + r() * 0.15})`; g.fillRect(x, 0, 2, 128); g.fillStyle = 'rgba(255,245,215,0.18)'; g.fillRect(x + 2, 0, 2, 128); }
  g.fillStyle = 'rgba(95,75,45,0.28)'; g.fillRect(0, 0, 128, 2);
  return tex(c, { repeat: [1, 1] });
}
// Mörkt glas med dämpat varmt ljus, bord och några gäster bakom.
export function loungeWindowTexture(seed, cols = 3) {
  const W = 512, H = 320, c = canvas(W, H), g = c.getContext('2d'), r = rng(seed);
  const bg = g.createLinearGradient(0, 0, 0, H); bg.addColorStop(0, '#15110c'); bg.addColorStop(0.55, '#1d1711'); bg.addColorStop(1, '#0c0b0a');
  g.fillStyle = bg; g.fillRect(0, 0, W, H);
  for (let i = 0; i < 9; i++) {                                   // lampor
    const x = r() * W, y = 30 + r() * 110, rad = 14 + r() * 22, gl = g.createRadialGradient(x, y, 0, x, y, rad);
    gl.addColorStop(0, 'rgba(255,200,120,0.85)'); gl.addColorStop(0.25, 'rgba(230,150,70,0.35)'); gl.addColorStop(1, 'rgba(200,120,40,0)');
    g.fillStyle = gl; g.fillRect(x - rad, y - rad, rad * 2, rad * 2);
  }
  g.fillStyle = 'rgba(190,170,140,0.5)'; g.fillRect(0, H * 0.74, W, 5);          // bardisk längs glaset
  for (let i = 0; i < 2 + cols * 2; i++) {                        // gäster
    const x = 30 + r() * (W - 60), hgt = 95 + r() * 30, y = H * 0.74 - hgt + 34;
    g.fillStyle = ['#3a3328', '#2c2a26', '#4a3a1c', '#243028'][Math.floor(r() * 4)];
    g.beginPath(); g.ellipse(x, y + 62, 24, 46, 0, 0, 7); g.fill();
    g.fillStyle = '#7a5f48'; g.beginPath(); g.arc(x, y, 13, 0, 7); g.fill();
    if (r() < 0.4) { g.fillStyle = '#c9a400'; g.fillRect(x - 12, y + 16, 24, 8); }
  }
  g.fillStyle = 'rgba(255,255,255,0.05)'; g.beginPath(); g.moveTo(0, H); g.lineTo(W * 0.5, 0); g.lineTo(W * 0.72, 0); g.lineTo(W * 0.22, H); g.fill();   // reflex
  g.fillStyle = '#0a0a0a';
  for (let i = 0; i <= cols; i++) g.fillRect(Math.min(W - 5, i * W / cols - 2), 0, 5, H);
  g.fillRect(0, 0, W, 6); g.fillRect(0, H - 6, W, 6);
  return tex(c);
}
// Svart vepa längs läktarfronten: vit text med röda hjärtan. Påhittad text.
export function heartBannerTexture() {
  const W = 2048, H = 128, c = canvas(W, H), g = c.getContext('2d');
  g.fillStyle = '#0d0d0e'; g.fillRect(0, 0, W, H);
  g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = '700 74px Barlow';
  const words = ['UMEÅ', 'LÖVEN', 'VISIONITE', 'UMEÅ', 'LÖVEN'], heart = (x, y, s) => {
    g.strokeStyle = '#d81e2c'; g.lineWidth = s * 0.2; g.lineJoin = 'round'; g.beginPath();
    g.moveTo(x, y + s * 0.75); g.bezierCurveTo(x - s * 1.4, y - s * 0.2, x - s * 0.6, y - s * 1.1, x, y - s * 0.35);
    g.bezierCurveTo(x + s * 0.6, y - s * 1.1, x + s * 1.4, y - s * 0.2, x, y + s * 0.75); g.stroke();
  };
  let x = 70;
  words.forEach((w, i) => { const tw = g.measureText(w).width; g.fillStyle = '#f4f4f2'; g.fillText(w, x + tw / 2, H / 2 + 4); x += tw + 34; if (i < words.length - 1) { heart(x + 34, H / 2 + 2, 38); x += 104; } });
  return tex(c, { aniso: 16 });
}
export function loungeSignTexture() {
  const c = canvas(512, 256), g = c.getContext('2d'), r = rng(31);
  g.fillStyle = '#101010'; g.fillRect(0, 0, 512, 256);
  g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = '#d6a92b';
  g.font = '700 96px Antonio'; g.fillText('LÖV', 150, 92); g.font = '300 96px Antonio'; g.fillText('LOUNGE', 345, 92);
  g.fillRect(246, 138, 208, 5);
  for (let i = 0; i < 12; i++) { g.fillStyle = `rgba(214,169,43,${0.45 + r() * 0.4})`; g.fillRect(40 + (i % 6) * 76, 172 + Math.floor(i / 6) * 36, 30 + r() * 28, 12); }
  return tex(c);
}
// Rund väggmålning: påhittat emblem i brun linjeteckning (björklöv, klubba och puck).
export function emblemTexture() {
  const S = 512, c = canvas(S, S), g = c.getContext('2d');
  g.fillStyle = '#e6e2d8'; g.fillRect(0, 0, S, S);
  g.fillStyle = '#b06a3c'; g.beginPath(); g.arc(256, 256, 250, 0, 7); g.fill();
  g.strokeStyle = '#4a2613'; g.lineWidth = 9; g.lineCap = 'round'; g.lineJoin = 'round';
  g.beginPath(); g.arc(256, 256, 222, 0, 7); g.stroke();
  g.beginPath(); g.moveTo(256, 96); g.bezierCurveTo(390, 150, 400, 300, 256, 400); g.bezierCurveTo(112, 300, 122, 150, 256, 96); g.stroke();   // löv
  g.beginPath(); g.moveTo(256, 110); g.lineTo(256, 440); g.stroke();
  for (let i = 0; i < 5; i++) { const y = 170 + i * 44, w = 78 - Math.abs(i - 1.6) * 16; g.beginPath(); g.moveTo(256, y + 26); g.lineTo(256 + w, y); g.moveTo(256, y + 26); g.lineTo(256 - w, y); g.stroke(); }
  g.beginPath(); g.moveTo(120, 130); g.lineTo(350, 392); g.lineTo(404, 372); g.stroke();                                                          // klubba
  g.beginPath(); g.ellipse(150, 392, 34, 13, 0, 0, 7); g.stroke();                                                                               // puck
  g.fillStyle = '#4a2613'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = '700 40px Antonio'; g.fillText('UMEÅ', 256, 462);
  return tex(c);
}
// Mörk LED-textskylt med röd punkttext.
export function ledTextTexture(text) {
  const c = canvas(512, 160), g = c.getContext('2d');
  g.fillStyle = '#0b0b0c'; g.fillRect(0, 0, 512, 160);
  g.fillStyle = '#ff3b2a'; g.textAlign = 'center'; g.textBaseline = 'middle'; fitText(g, text, 470, 78, 'Barlow', 700); g.fillText(text, 256, 84);
  g.fillStyle = 'rgba(0,0,0,0.45)'; for (let x = 0; x < 512; x += 5) g.fillRect(x, 0, 2, 160); for (let y = 0; y < 160; y += 5) g.fillRect(0, y, 512, 2);
  return tex(c);
}
// Vitt ordmärke på petrol (sargnära skyltar).
export function wordmarkTexture(i) {
  const c = canvas(512, 128), g = c.getContext('2d');
  g.fillStyle = TEAL; g.fillRect(0, 0, 512, 128);
  g.fillStyle = '#ffffff'; g.textAlign = 'center'; g.textBaseline = 'middle'; const t = SPONSORS[i % SPONSORS.length].t;
  fitText(g, t, 440, 74, i % 2 ? 'Barlow' : 'Antonio', 700); g.fillText(t, 256, 68);
  return tex(c);
}
export function blockTexture() {
  const c = canvas(128, 64), g = c.getContext('2d'), r = rng(9);
  g.fillStyle = '#8d9193'; g.fillRect(0, 0, 128, 64);
  for (let i = 0; i < 300; i++) { g.fillStyle = `rgba(${r() < 0.5 ? '50,52,56' : '215,215,215'},${r() * 0.08})`; g.fillRect(r() * 128, r() * 64, 1 + r() * 8, 1 + r() * 5); }
  g.fillStyle = 'rgba(55,58,60,0.6)'; g.fillRect(0, 0, 128, 2); g.fillRect(0, 32, 128, 2); g.fillRect(0, 0, 2, 32); g.fillRect(64, 32, 2, 32);
  return tex(c, { repeat: [1, 1] });
}
export function concreteTexture() {
  const c = canvas(128, 128), g = c.getContext('2d'), r = rng(5);
  g.fillStyle = '#8c8f92'; g.fillRect(0, 0, 128, 128);
  for (let i = 0; i < 900; i++) { g.fillStyle = `rgba(${r() < 0.5 ? '40,40,45' : '220,220,220'},${r() * 0.07})`; g.fillRect(r() * 128, r() * 128, 1 + r() * 6, 1 + r() * 6); }
  return tex(c, { repeat: [1, 1] });
}

// ── Mediaskärmen på gaveln ──────────────────────────────────────────────────
export class ScreenBoard {
  constructor() {
    this.canvas = canvas(1024, 512); this.g = this.canvas.getContext('2d');
    this.texture = tex(this.canvas, { aniso: 8 });
    this.last = '';
  }
  draw(st) {
    const key = [st.home, st.away, st.clock, st.period, st.banner, st.shotsH, st.shotsA].join('|');
    if (key === this.last) return; this.last = key;
    const g = this.g, W = 1024, H = 512;
    const gr = g.createLinearGradient(0, 0, 0, H); gr.addColorStop(0, '#0d4f39'); gr.addColorStop(1, '#062a1e');
    g.fillStyle = gr; g.fillRect(0, 0, W, H);
    g.fillStyle = 'rgba(255,208,0,0.07)'; for (let i = -H; i < W; i += 46) { g.beginPath(); g.moveTo(i, H); g.lineTo(i + H, 0); g.lineTo(i + H + 18, 0); g.lineTo(i + 18, H); g.fill(); }
    g.textAlign = 'center'; g.textBaseline = 'middle';
    const HH = 112;                                   // huvudremsan; resten täcks av den levande bilden
    g.fillStyle = '#062a1e'; g.fillRect(0, 0, W, HH);
    if (st.banner) {
      g.fillStyle = C.gold; g.fillRect(0, 0, W, HH);
      g.fillStyle = C.greenDark; g.font = '700 104px Antonio'; g.fillText(st.banner + (st.sub ? '  ' + st.sub : ''), W / 2, 60);
    } else {
      if (assets.crest) g.drawImage(assets.crest, 180, 8, 96, 96);
      if (assets.saik) g.drawImage(assets.saik, W - 276, 8, 96, 96);
      g.fillStyle = '#fff'; g.font = '700 100px Antonio';
      g.fillText(String(st.home), 340, 60); g.fillText(String(st.away), W - 340, 60);
      g.fillStyle = '#000'; g.fillRect(W / 2 - 120, 14, 240, 84);
      g.fillStyle = '#ffb000'; g.font = '700 66px Antonio'; g.fillText(st.clock, W / 2 + 26, 60);
      g.fillStyle = '#fff'; g.font = '700 30px Barlow'; g.fillText('P' + st.period, W / 2 - 88, 58);
    }
    // sidopaneler
    for (const [x, name, shots, img] of [[60, 'BJÖ', st.shotsH, assets.crest], [W - 60, 'SKE', st.shotsA, assets.saik]]) {
      g.fillStyle = 'rgba(255,255,255,0.9)'; g.font = '700 44px Antonio'; g.fillText(name, x, 170);
      g.fillStyle = C.gold; g.font = '700 84px Antonio'; g.fillText(String(shots), x, 280);
      g.fillStyle = 'rgba(255,255,255,0.7)'; g.font = '700 24px Barlow'; g.fillText('SKOTT', x, 340);
      if (img) g.drawImage(img, x - 42, 390, 84, 84);
    }
    this.texture.needsUpdate = true;
  }
}
