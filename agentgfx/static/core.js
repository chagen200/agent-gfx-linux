/* Agent GFx — core: vendor theming, formatting helpers, chart engine.
   No dependencies. Loaded before app.js. */

/* ------------------------------------------------------------------ *
 * 1. Vendor palettes
 * The UI chrome follows the *manufacturer of the GPU it is running on*:
 * GeForce green, Radeon red, Arc blue, Steam blue for a Deck APU.
 * Board-partner names in the GPU string tint the gradient toward that
 * partner's brand colour (ROG red, Sapphire orange, XFX cyan…).
 * Data series colours are semantic and never vendor-tinted.
 * ------------------------------------------------------------------ */
const PALETTES = {
  nvidia: { brand: '#76b900', brand2: '#a3e635', ink: '#04120a', soft: 'rgba(118,185,0,.13)',  glow: 'rgba(118,185,0,.42)',  name: 'NVIDIA GeForce' },
  amd:    { brand: '#e11d2a', brand2: '#ff7a45', ink: '#1a0505', soft: 'rgba(225,29,42,.13)',  glow: 'rgba(225,29,42,.42)',  name: 'AMD Radeon' },
  intel:  { brand: '#0b7fd4', brand2: '#22d3ee', ink: '#00121f', soft: 'rgba(11,127,212,.15)', glow: 'rgba(34,211,238,.40)', name: 'Intel Arc' },
  steam:  { brand: '#1a9fff', brand2: '#66c0f4', ink: '#00121f', soft: 'rgba(26,159,255,.14)', glow: 'rgba(26,159,255,.42)', name: 'Steam Deck · AMD APU', accent2: '#e11d2a' },
  neutral:{ brand: '#38bdf8', brand2: '#7dd3fc', ink: '#041018', soft: 'rgba(56,189,248,.12)', glow: 'rgba(56,189,248,.35)', name: 'Generic GPU' }
};

const PARTNERS = {
  asus: '#ff0040', rog: '#ff0040', tuf: '#ffb800', msi: '#e60012', gigabyte: '#ff8a00', aorus: '#ff6a00',
  asrock: '#ff2d55', sapphire: '#ff4b00', powercolor: '#e60012', xfx: '#00d1ff', evga: '#00d0ff',
  zotac: '#ffcf00', pny: '#00b3a4', palit: '#00a3e0', gainward: '#e4002b', inno3d: '#00c853',
  colorful: '#ff2e63', valve: '#1a9fff', framework: '#ff6f00', alienware: '#00f0ff', nvidia: '#76b900',
  amd: '#e11d2a', intel: '#0b7fd4', lenovo: '#e2231a', hp: '#00a4ef', dell: '#007db8', sony: '#0070d1'
};
const PARTNER_LABEL = {
  asus: 'ASUS', rog: 'ASUS ROG', tuf: 'ASUS TUF', msi: 'MSI', gigabyte: 'Gigabyte', aorus: 'Gigabyte AORUS',
  asrock: 'ASRock', sapphire: 'Sapphire', powercolor: 'PowerColor', xfx: 'XFX', evga: 'EVGA', zotac: 'Zotac',
  pny: 'PNY', palit: 'Palit', gainward: 'Gainward', inno3d: 'Inno3D', colorful: 'Colorful', valve: 'Valve',
  framework: 'Framework', alienware: 'Alienware', lenovo: 'Lenovo', hp: 'HP', dell: 'Dell', sony: 'Sony'
};

/* Van Gogh / Aerith / Sephiroth are the Deck APUs — AMD silicon, Valve product. */
const DECK_RE = /van ?gogh|aerith|sephiroth|jupiter|galileo|steam ?deck/i;

function detectVendor(gpu, driver) {
  const s = String(gpu || '');
  const d = String(driver || '');
  const both = s + ' ' + d;
  if (DECK_RE.test(both)) return 'steam';
  if (/nvidia|geforce|\brtx\b|\bgtx\b|quadro|tesla/i.test(both)) return 'nvidia';
  if (/intel|\barc\b|iris|xe graphics|meteor ?lake|lunar ?lake/i.test(both)) return 'intel';
  if (/amd|radeon|advanced micro|\brx\s?\d|vega|navi|renoir|phoenix|rembrandt|hawaii|polaris|gcn/i.test(both)) return 'amd';
  if (/amdgpu/i.test(d)) return 'amd';
  return 'neutral';
}

function detectPartner(gpu) {
  const s = String(gpu || '');
  for (const key of Object.keys(PARTNERS)) {
    if (key === 'valve' || key === 'nvidia' || key === 'amd' || key === 'intel') continue;
    if (new RegExp('\\b' + key + '\\b', 'i').test(s)) return key;
  }
  if (/valve|steam deck/i.test(s)) return 'valve';
  return null;
}

function hexA(hex, a) {
  const h = hex.replace('#', '');
  const n = parseInt(h.length === 3 ? h.split('').map(c => c + c).join('') : h, 16);
  return 'rgba(' + ((n >> 16) & 255) + ',' + ((n >> 8) & 255) + ',' + (n & 255) + ',' + a + ')';
}
function mix(hex, other, t) {
  const p = x => { x = x.replace('#', ''); const n = parseInt(x, 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; };
  const a = p(hex), b = p(other);
  return '#' + a.map((v, i) => Math.round(v + (b[i] - v) * t).toString(16).padStart(2, '0')).join('');
}

const Theme = {
  vendor: 'neutral', partner: null, forced: 'auto',
  resolve(gpu, driver) {
    const auto = detectVendor(gpu, driver);
    const partner = detectPartner(gpu);
    this.partner = partner;
    this.vendor = this.forced === 'auto' ? auto : this.forced;
    // A partner colour only applies when we are following the real card.
    let p = PALETTES[this.vendor] || PALETTES.neutral;
    let brand = p.brand, brand2 = p.brand2;
    if (this.forced === 'auto' && partner && PARTNERS[partner] && partner !== 'valve') {
      brand2 = PARTNERS[partner];
      if (this.vendor === 'neutral') brand = mix(p.brand, brand2, .25);
    }
    if (this.vendor === 'steam' || (this.forced === 'auto' && auto === 'steam')) {
      brand = PALETTES.steam.brand; brand2 = PALETTES.steam.brand2;
    }
    this.apply(brand, brand2, p);
    return { vendor: this.vendor, partner, auto, label: p.name };
  },
  apply(brand, brand2, p) {
    const r = document.documentElement.style;
    r.setProperty('--brand', brand);
    r.setProperty('--brand-2', brand2);
    r.setProperty('--brand-ink', p.ink || '#041018');
    r.setProperty('--brand-soft', hexA(brand, .13));
    r.setProperty('--brand-glow', hexA(brand, .42));
    r.setProperty('--mark', 'linear-gradient(145deg,' + brand + ',' + brand2 + ')');
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', '#06080b');
    document.querySelectorAll('.mark-glyph').forEach(el => { el.style.background = 'linear-gradient(145deg,' + brand + ',' + brand2 + ')'; });
  }
};

/* ------------------------------------------------------------------ *
 * 2. Helpers
 * ------------------------------------------------------------------ */
const $ = (s, r) => (r || document).querySelector(s);
const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const num = v => (v === null || v === undefined || v === '' || Number.isNaN(+v)) ? null : +v;
function fmt(v, d) {
  const n = num(v);
  if (n === null) return '—';
  if (Math.abs(n) >= 1000 && d !== 0) return n.toFixed(0);
  return n.toFixed(d === undefined ? (Math.abs(n) >= 100 ? 0 : (Math.abs(n) >= 10 ? 1 : 2)) : d);
}
function bytes(n) { n = num(n); if (n === null) return '—'; const u = ['MB', 'GB', 'TB']; let i = 0; while (n >= 1024 && i < 2) { n /= 1024; i++; } return n.toFixed(n < 10 ? 1 : 0) + ' ' + u[i]; }
function ago(ts) {
  if (!ts) return '';
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 60) return Math.round(s) + 's';
  if (s < 3600) return Math.round(s / 60) + 'm';
  return (s / 3600).toFixed(1) + 'h';
}
function hhmmss(ts) {
  try { return new Date(ts * 1000).toLocaleTimeString(undefined, { hour12: false }); } catch (e) { return ''; }
}
function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }

async function api(path, body, opts) {
  const o = Object.assign({ headers: {} }, opts || {});
  if (body !== undefined) { o.method = 'POST'; o.headers['Content-Type'] = 'application/json'; o.body = JSON.stringify(body); }
  const r = await fetch(path, o);
  let data = null;
  try { data = await r.json(); } catch (e) { data = null; }
  if (!r.ok) {
    const err = new Error((data && (data.error || data.detail || data.reason)) || ('HTTP ' + r.status));
    err.status = r.status; err.data = data;
    throw err;
  }
  return data;
}

function setMsg(el, text, kind) {
  if (!el) return;
  el.textContent = text || '';
  el.className = 'msg' + (kind ? ' ' + kind : '');
  if (text) { clearTimeout(el._t); el._t = setTimeout(() => { el.textContent = ''; el.className = 'msg'; }, 6000); }
}

function deltaBits(cur, base, unit, invert) {
  const c = num(cur), b = num(base);
  if (c === null || b === null || b === 0) return { text: '—', cls: 'flat' };
  let pct = (c - b) / Math.abs(b) * 100;
  if (invert) pct = -pct;
  const cls = Math.abs(pct) < 0.5 ? 'flat' : (pct > 0 ? 'up' : 'down');
  const sign = pct > 0 ? '+' : '';
  return { text: sign + pct.toFixed(1) + '%' + (unit ? ' ' + unit : ''), cls };
}

/* ------------------------------------------------------------------ *
 * 3. Chart engine — canvas, DPR aware, dual axis, hover tooltip
 * ------------------------------------------------------------------ */
const CSSV = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

function niceStep(range, count) {
  const raw = range / Math.max(1, count);
  const mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
  const norm = raw / mag;
  const step = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10;
  return step * mag;
}
function ticks(min, max, count) {
  if (!isFinite(min) || !isFinite(max) || min === max) { max = min + 1; }
  const step = niceStep(max - min, count || 4);
  const start = Math.floor(min / step) * step;
  const end = Math.ceil(max / step) * step;
  const out = [];
  for (let v = start; v <= end + step * 1e-6; v += step) out.push(+v.toFixed(10));
  return out;
}

class Chart {
  constructor(canvas, tip, opts) {
    this.c = canvas; this.tip = tip || null; this.o = Object.assign({ pad: [14, 16, 26, 48], padR2: 52, h: 220 }, opts || {});
    this.series = []; this.xFmt = v => String(v); this.yFmt = v => String(v); this.y2Fmt = v => String(v);
    this.h = 0; this.w = 0; this.hover = null; this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (!canvas.style.height) canvas.style.height = (this.o.h || 220) + 'px';
    this._baseH = canvas.style.height;
    this._ro = new ResizeObserver(() => this.draw());
    const host = canvas.parentElement || canvas;
    try { this._ro.observe(host); } catch (e) { /* older webview */ }
    canvas.addEventListener('mousemove', e => this._move(e));
    canvas.addEventListener('mouseleave', () => { this.hover = null; if (this.tip) this.tip.removeAttribute('data-show'); this.draw(); });
    canvas.addEventListener('touchstart', e => this._move(e.touches[0]), { passive: true });
    canvas.addEventListener('touchmove', e => this._move(e.touches[0]), { passive: true });
  }
  set(opts) {
    if (opts.series) this.series = opts.series;
    if (opts.xFmt) this.xFmt = opts.xFmt;
    if (opts.yFmt) this.yFmt = opts.yFmt;
    if (opts.y2Fmt) this.y2Fmt = opts.y2Fmt;
    if (opts.xMin !== undefined) this.o.xMin = opts.xMin;
    if (opts.xMax !== undefined) this.o.xMax = opts.xMax;
    if (opts.zeroBase !== undefined) this.o.zeroBase = opts.zeroBase;
    if (opts.h) { this._baseH = opts.h + 'px'; this.c.style.height = this._baseH; }
    this.draw();
    return this;
  }
  _size() {
    const r = this.c.getBoundingClientRect();
    this.w = Math.max(10, r.width); this.h = Math.max(10, r.height || 220);
    this.c.width = Math.round(this.w * this.dpr); this.c.height = Math.round(this.h * this.dpr);
    const g = this.c.getContext('2d');
    g.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    return g;
  }
  _bounds() {
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity, v0 = Infinity, v1 = -Infinity;
    for (const s of this.series) for (const p of s.data) {
      if (p.x < x0) x0 = p.x; if (p.x > x1) x1 = p.x;
      if (s.axis === 1) { if (p.y < v0) v0 = p.y; if (p.y > v1) v1 = p.y; }
      else { if (p.y < y0) y0 = p.y; if (p.y > y1) y1 = p.y; }
    }
    if (!isFinite(x0)) return null;
    if (this.o.xMin !== undefined) x0 = Math.min(x0, this.o.xMin);
    if (this.o.xMax !== undefined) x1 = Math.max(x1, this.o.xMax);
    if (x0 === x1) { x0 -= 1; x1 += 1; }
    for (const s of this.series) {
      if ((s.kind === 'bar' || s.kind === 'area') && this.o.zeroBase !== false) {
        if (s.axis === 1) { v0 = Math.min(v0, 0); v1 = Math.max(v1, 0); } else { y0 = Math.min(y0, 0); y1 = Math.max(y1, 0); }
      }
    }
    const hls = this.o.hlines || (this.o.hline ? [this.o.hline] : []);
    for (const hl of hls) {
      const yv = parseFloat(hl && hl.y);
      if (!isFinite(yv)) continue;
      if (hl.axis === 1) { v0 = Math.min(v0, yv); v1 = Math.max(v1, yv); }
      else { y0 = Math.min(y0, yv); y1 = Math.max(y1, yv); }
    }
    if (!isFinite(y0)) { y0 = 0; y1 = 1; }
    if (!isFinite(v0)) { v0 = 0; v1 = 1; }
    if (y0 === y1) { y1 = y0 + 1; }
    if (v0 === v1) { v1 = v0 + 1; }
    return { x0, x1, y0, y1, v0, v1, has2: this.series.some(s => s.axis === 1) };
  }
  draw() {
    const g = this._size();
    if (!g) return;
    const W = this.w, H = this.h;
    g.clearRect(0, 0, W, H);
    const b = this._bounds();
    const font = '11px ui-monospace, "Cascadia Mono", Consolas, monospace';
    const muted = CSSV('--ink-3') || '#64748b';
    g.font = font; g.textBaseline = 'middle';

    if (!b) {
      const cy = H / 2;
      g.save(); g.globalAlpha = 0.22; g.strokeStyle = muted; g.lineWidth = 1;
      g.setLineDash([3, 5]); g.beginPath();
      g.moveTo(14, cy - 26); g.lineTo(W - 14, cy - 26); g.stroke(); g.restore();
      g.textAlign = 'left';
      g.fillStyle = CSSV('--ink-2') || '#94a3b8';
      g.font = '600 13px Inter, system-ui, -apple-system, sans-serif';
      g.fillText(this.o.emptyTitle || 'No capture yet', 14, cy - 8);
      g.fillStyle = muted; g.font = font;
      g.fillText(this.o.emptyHint || 'Charts fill in live while a game is running.', 14, cy + 10);
      if (!this._baseH) this._baseH = this.c.style.height || '220px';
      this.c.style.height = '104px';
      return;
    }
    if (this.c.style.height === '104px') this.c.style.height = this._baseH || '220px';
    const padT = this.o.pad[0], padR = this.o.pad[1], padB = this.o.pad[2], padL = this.o.pad[3];
    const L = padL, R = W - (b.has2 ? this.o.padR2 : padR), T = padT, B = H - padB;
    const PW = Math.max(1, R - L), PH = Math.max(1, B - T);

    const xs = ticks(b.x0, b.x1, 5);
    // extend domain to tick ends so bars/areas touch the axes cleanly
    const xmin = Math.min(b.x0, xs[0]), xmax = Math.max(b.x1, xs[xs.length - 1]);
    const ys = ticks(b.y0, b.y1, 4);
    const vs = b.has2 ? ticks(b.v0, b.v1, 4) : [];

    const X = v => L + (v - xmin) / (xmax - xmin || 1) * PW;
    const Y = v => B - (v - ys[0]) / (ys[ys.length - 1] - ys[0] || 1) * PH;
    const Y2 = v => B - (v - vs[0]) / (vs[vs.length - 1] - vs[0] || 1) * PH;

    // grid
    g.strokeStyle = CSSV('--grid') || 'rgba(255,255,255,.055)';
    g.lineWidth = 1;
    for (const v of ys) { const y = Math.round(Y(v)) + .5; g.beginPath(); g.moveTo(L, y); g.lineTo(R, y); g.stroke(); }
    if (this.o.xGrid !== false) for (const v of xs) { const x = Math.round(X(v)) + .5; g.beginPath(); g.moveTo(x, T); g.lineTo(x, B); g.stroke(); }
    // axis baseline
    g.strokeStyle = CSSV('--line-2') || '#28313f';
    g.beginPath(); g.moveTo(L, Math.round(B) + .5); g.lineTo(R, Math.round(B) + .5); g.stroke();

    // reference lines (measured baselines / targets)
    const hls = this.o.hlines || (this.o.hline ? [this.o.hline] : []);
    for (const hl of hls) {
      const yv = parseFloat(hl && hl.y);
      if (!isFinite(yv)) continue;
      const yy = Math.round(hl.axis === 1 ? Y2(yv) : Y(yv)) + .5;
      if (yy < T - 2 || yy > B + 2) continue;
      const col = hl.color || muted;
      g.save();
      g.strokeStyle = hexA(col, .42); g.lineWidth = 1; g.setLineDash([3, 4]);
      g.beginPath(); g.moveTo(L, yy); g.lineTo(R, yy); g.stroke();
      g.setLineDash([]);
      if (hl.label) {
        g.font = '10px ui-monospace, "Cascadia Mono", Consolas, monospace';
        g.textAlign = 'right'; g.textBaseline = 'bottom';
        g.fillStyle = hexA(col, .95);
        g.fillText(hl.label, R - 3, yy - 4);
        g.textBaseline = 'middle';
      }
      g.restore();
    }

    // labels
    g.fillStyle = muted; g.textAlign = 'right';
    let yLab = ys.map(v => this.yFmt(v));
    if (new Set(yLab).size < yLab.length) yLab = ys.map(v => (+v).toFixed(1).replace(/\.0$/, ''));
    for (let i = 0; i < ys.length; i++) g.fillText(yLab[i], L - 9, Y(ys[i]));
    g.textAlign = 'left';
    if (b.has2) {
      let vLab = vs.map(v => this.y2Fmt(v));
      if (new Set(vLab).size < vLab.length) vLab = vs.map(v => (+v).toFixed(1).replace(/\.0$/, ''));
      for (let i = 0; i < vs.length; i++) g.fillText(vLab[i], R + 9, Y2(vs[i]));
    }
    for (const v of xs) {
      const px = X(v);
      const al = px <= L + 1 ? 'left' : px >= R - 1 ? 'right' : 'center';
      g.textAlign = al;
      g.fillText(this.xFmt(v), al === 'left' ? L : al === 'right' ? R : px, B + 14);
    }
    g.textAlign = 'center';

    // series
    const bars = this.series.filter(s => s.kind === 'bar');
    if (bars.length) {
      const all = bars[0].data.length;
      const gap = PW / Math.max(1, all);
      const bw = Math.min(78, (gap * 0.62) / bars.length);
      bars.forEach((s, si) => {
        const col = s.color || CSSV('--brand');
        s.data.forEach((p, i) => {
          const cx = all === 1 ? L + PW / 2 : X(p.x);
          const x = cx - (bars.length * bw) / 2 + si * bw;
          const y = Y(p.y), y0 = Y(Math.max(ys[0], 0));
          const grad = g.createLinearGradient(0, Math.min(y, y0), 0, Math.max(y, y0));
          grad.addColorStop(0, hexA(col, .9));
          grad.addColorStop(1, hexA(col, .24));
          g.fillStyle = grad;
          const rr = Math.min(3, bw / 2);
          roundRect(g, x + 1, Math.min(y, y0), Math.max(2, bw - 2), Math.abs(y0 - y) || 1, rr);
          g.fill();
          if (this.hover === i) { g.strokeStyle = hexA(col, .9); g.lineWidth = 1.5; g.stroke(); }
          if (bars.length === 1 && s.fmt && num(p.y)) {
            g.save();
            g.fillStyle = CSSV('--ink-2') || CSSV('--ink-3') || '#93a0b1';
            g.font = '600 10px ' + CSSV('--mono');
            g.textAlign = 'center';
            g.textBaseline = 'bottom';
            g.fillText(s.fmt(p.y), x + bw / 2, Math.min(y, y0) - 5);
            g.restore();
          }
        });
      });
    }

    for (const s of this.series) {
      if (s.kind === 'bar' || !s.data.length) continue;
      const YY = s.axis === 1 ? Y2 : Y;
      const col = s.color || CSSV('--brand');
      if (s.kind === 'area') {
        const grad = g.createLinearGradient(0, T, 0, B);
        grad.addColorStop(0, hexA(col, .34));
        grad.addColorStop(1, hexA(col, 0));
        g.beginPath();
        g.moveTo(X(s.data[0].x), YY(s.data[0].y));
        s.data.forEach(p => g.lineTo(X(p.x), YY(p.y)));
        const lastX = X(s.data[s.data.length - 1].x), firstX = X(s.data[0].x);
        g.lineTo(lastX, YY(Math.max(ys[0], 0)));
        g.lineTo(firstX, YY(Math.max(ys[0], 0)));
        g.closePath(); g.fillStyle = grad; g.fill();
      }
      g.save();
      g.beginPath();
      s.data.forEach((p, i) => { const x = X(p.x), y = YY(p.y); i ? g.lineTo(x, y) : g.moveTo(x, y); });
      g.strokeStyle = col;
      g.lineWidth = s.width || 2;
      g.lineJoin = 'round'; g.lineCap = 'round';
      if (s.kind === 'dash') { g.setLineDash([5, 5]); g.lineWidth = 1.6; }
      if (s.glow !== false) { g.shadowColor = hexA(col, .55); g.shadowBlur = 9; }
      g.stroke();
      g.restore();
      if (s.dots) {
        for (const p of s.data) {
          g.beginPath(); g.arc(X(p.x), YY(p.y), 3.2, 0, Math.PI * 2);
          g.fillStyle = '#0a0d12'; g.fill();
          g.lineWidth = 2; g.strokeStyle = col; g.stroke();
        }
      }
    }

    // hover crosshair
    if (this.hover !== null && this._hoverX !== undefined) {
      const hx = this._hoverX;
      g.save();
      g.strokeStyle = hexA('#ffffff', .18);
      g.setLineDash([3, 4]); g.lineWidth = 1;
      g.beginPath(); g.moveTo(hx, T); g.lineTo(hx, B); g.stroke();
      g.restore();
      for (const s of this.series) {
        if (!s.data.length) continue;
        const YY = s.axis === 1 ? Y2 : Y;
        let best = s.data[0];
        for (const p of s.data) if (Math.abs(X(p.x) - hx) < Math.abs(X(best.x) - hx)) best = p;
        if (Math.abs(X(best.x) - hx) > 22) continue;
        g.beginPath(); g.arc(X(best.x), YY(best.y), 4, 0, Math.PI * 2);
        g.fillStyle = s.color || CSSV('--brand'); g.fill();
        g.strokeStyle = '#06080b'; g.lineWidth = 2; g.stroke();
      }
    }
    this._X = X; this._xmin = xmin; this._xmax = xmax; this._L = L; this._R = R;
  }
  _move(e) {
    if (!e || !this.series.length || this._X === undefined) return;
    const r = this.c.getBoundingClientRect();
    const px = e.clientX - r.left;
    if (px < this._L - 6 || px > this._R + 6) { this.hover = null; if (this.tip) this.tip.removeAttribute('data-show'); this.draw(); return; }
    this._hoverX = px;
    const t = this._xmin + (px - this._L) / (this._R - this._L || 1) * (this._xmax - this._xmin);
    let idx = 0, best = Infinity;
    const first = this.series.find(s => s.data.length);
    if (!first) return;
    first.data.forEach((p, i) => { const d = Math.abs(p.x - t); if (d < best) { best = d; idx = i; } });
    this.hover = idx;
    this.draw();
    this._tip(idx, px);
  }
  _tip(idx, px) {
    if (!this.tip) return;
    const rows = [];
    for (const s of this.series) {
      const p = s.data[idx];
      if (!p) continue;
      const unit = s.unit || '';
      rows.push('<div class="r"><span style="color:' + (s.color || CSSV('--brand')) + '">' + esc(s.label) + '</span><span>' + esc(this._val(s, p)) + ' ' + esc(unit) + '</span></div>');
    }
    const head = this.series.find(s => s.data[idx]);
    const title = head && head.labelX !== false ? this.xFmt(head.data[idx].x) : '';
    this.tip.innerHTML = (title ? '<div class="t">' + esc(title) + '</div>' : '') + rows.join('');
    const host = this.tip.parentElement || this.c.parentElement;
    const cw = host.clientWidth;
    const x = clamp(px, 76, cw - 76);
    this.tip.style.left = x + 'px';
    this.tip.style.top = Math.max(56, (this.tip.parentElement ? this.tip.parentElement.clientHeight * .42 : 80)) + 'px';
    this.tip.setAttribute('data-show', '1');
  }
  _val(s, p) {
    const v = num(p.y);
    if (v === null) return '—';
    if (s.fmt) return s.fmt(v);
    return Math.abs(v) >= 100 ? v.toFixed(0) : v.toFixed(2);
  }
}

function roundRect(g, x, y, w, h, r) {
  r = Math.min(r, w / 2, h / 2);
  g.beginPath();
  g.moveTo(x + r, y);
  g.arcTo(x + w, y, x + w, y + h, r);
  g.arcTo(x + w, y + h, x, y + h, r);
  g.arcTo(x, y + h, x, y, r);
  g.arcTo(x, y, x + w, y, r);
  g.closePath();
}

/* tiny sparkline — no axes, gradient fill, last-point dot */
function Spark(canvas, color) {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  return function draw(vals, opts) {
    const o = opts || {};
    const r = canvas.getBoundingClientRect();
    const w = Math.max(20, r.width || 120), h = Math.max(16, r.height || 34);
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    const g = canvas.getContext('2d');
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    const data = (vals || []).filter(v => v !== null && isFinite(v));
    if (data.length < 2) return;
    const col = (typeof color === 'function' ? color() : color) || CSSV('--brand');
    const min = o.min !== undefined ? o.min : Math.min.apply(null, data);
    const max = o.max !== undefined ? o.max : Math.max.apply(null, data);
    const span = (max - min) || 1;
    const X = i => (i / (data.length - 1)) * (w - 2) + 1;
    const Y = v => h - 2 - ((v - min) / span) * (h - 5);
    const grad = g.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, hexA(col, .30));
    grad.addColorStop(1, hexA(col, 0));
    g.beginPath(); g.moveTo(X(0), Y(data[0]));
    data.forEach((v, i) => g.lineTo(X(i), Y(v)));
    g.lineTo(X(data.length - 1), h); g.lineTo(X(0), h); g.closePath();
    g.fillStyle = grad; g.fill();
    g.beginPath();
    data.forEach((v, i) => { i ? g.lineTo(X(i), Y(v)) : g.moveTo(X(i), Y(v)); });
    g.strokeStyle = col; g.lineWidth = 1.6; g.lineJoin = 'round';
    g.shadowColor = hexA(col, .5); g.shadowBlur = 6; g.stroke(); g.shadowBlur = 0;
    const lx = X(data.length - 1), ly = Y(data[data.length - 1]);
    g.beginPath(); g.arc(lx, ly, 2.1, 0, Math.PI * 2); g.fillStyle = col; g.fill();
  };
}
