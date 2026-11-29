// Syntetiskt arenaljud med WebAudio: publiksorl, jubel, trumma, målhorn, visselpipa, puckljud.
export class Sound {
  constructor() { this.ctx = null; this.muted = false; this.beat = 0; }
  start() {
    if (this.ctx) return;
    const AC = window.AudioContext || window.webkitAudioContext; if (!AC) return;
    const c = this.ctx = new AC();
    this.master = c.createGain(); this.master.gain.value = 0.7; this.master.connect(c.destination);
    const noise = c.createBuffer(1, c.sampleRate * 3, c.sampleRate), d = noise.getChannelData(0);
    let b = 0; for (let i = 0; i < d.length; i++) { const w = Math.random() * 2 - 1; b = (b + 0.02 * w) / 1.02; d[i] = b * 3.2 + w * 0.12; }
    this.noise = noise;
    const layer = (freq, q, gain) => { const s = c.createBufferSource(); s.buffer = noise; s.loop = true; s.playbackRate.value = 0.8 + Math.random() * 0.4; const f = c.createBiquadFilter(); f.type = 'bandpass'; f.frequency.value = freq; f.Q.value = q; const g = c.createGain(); g.gain.value = gain; s.connect(f); f.connect(g); g.connect(this.master); s.start(); return g; };
    this.bed = layer(420, 0.5, 0.5); this.mid = layer(900, 0.7, 0.0); this.high = layer(2100, 0.8, 0.0);
    this.roarV = 0; this.swellV = 0;
  }
  toggle() { this.start(); this.muted = !this.muted; if (this.master) this.master.gain.value = this.muted ? 0 : 0.7; }
  env(g, t, a, peak, dec) { g.gain.cancelScheduledValues(t); g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(peak, t + a); g.gain.exponentialRampToValueAtTime(0.0001, t + a + dec); }
  burst(freq, q, peak, dec, type = 'bandpass') {
    const c = this.ctx; if (!c) return; const t = c.currentTime;
    const s = c.createBufferSource(); s.buffer = this.noise; const f = c.createBiquadFilter(); f.type = type; f.frequency.value = freq; f.Q.value = q;
    const g = c.createGain(); s.connect(f); f.connect(g); g.connect(this.master); this.env(g, t, 0.002, peak, dec); s.start(t, Math.random() * 2); s.stop(t + dec + 0.1);
  }
  hit(v) { this.burst(1800 + v * 1400, 2.5, 0.25 * v + 0.05, 0.05 + v * 0.05); }
  thud(v) { this.burst(160, 1.2, 0.9 * v, 0.22, 'lowpass'); }
  tone(freq, type, peak, a, dec, detune = 0) {
    const c = this.ctx; if (!c) return; const t = c.currentTime;
    const o = c.createOscillator(); o.type = type; o.frequency.value = freq; o.detune.value = detune; const g = c.createGain(); o.connect(g); g.connect(this.master);
    g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(peak, t + a); g.gain.setValueAtTime(peak, t + a + dec * 0.7); g.gain.exponentialRampToValueAtTime(0.0001, t + a + dec);
    o.start(t); o.stop(t + a + dec + 0.1); return o;
  }
  horn() { for (const [f, d] of [[155, 0], [155, 9], [233, -6], [311, 4]]) this.tone(f, 'sawtooth', 0.11, 0.05, 2.6, d); }
  whistle(len) { const o = this.tone(2900, 'sine', 0.07, 0.01, len); if (o) { const c = this.ctx, l = c.createOscillator(), lg = c.createGain(); l.frequency.value = 38; lg.gain.value = 140; l.connect(lg); lg.connect(o.frequency); l.start(); l.stop(c.currentTime + len + 0.2); } }
  roar(v) { this.roarV = Math.max(this.roarV || 0, v); }
  swell(v) { this.swellV = Math.max(this.swellV || 0, v); }
  update(dt, cheerH, cheerA, chant, playing) {
    const c = this.ctx; if (!c) return;
    this.roarV = Math.max(0, this.roarV - dt * 0.12); this.swellV = Math.max(0, this.swellV - dt * 0.6);
    const ex = Math.max(cheerH, cheerA * 0.4, this.roarV, this.swellV * 0.6), t = c.currentTime;
    this.bed.gain.setTargetAtTime(0.42 + ex * 0.5, t, 0.2); this.mid.gain.setTargetAtTime(0.05 + ex * 0.75, t, 0.15); this.high.gain.setTargetAtTime(ex * ex * 0.5, t, 0.15);
    // klackens trumma
    this.beat += dt * (1.9 + chant * 0.5);
    if (this.beat >= 1) { this.beat -= 1; this.n = (this.n || 0) + 1; if (chant > 0.35 && (this.n % 4 !== 3)) { const o = this.tone(95, 'sine', 0.22 * chant, 0.004, 0.16); if (o) o.frequency.exponentialRampToValueAtTime(48, t + 0.15); } }
  }
}
