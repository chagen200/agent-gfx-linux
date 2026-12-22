/* Agent GFx — public proof page. Read-only: proof.json + live ticker. */
'use strict';

const cvar = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const q = s => document.querySelector(s);
let PROOF = window.__PROOF || null;
const charts = {};

document.addEventListener('DOMContentLoaded', async () => {
  Theme.resolve('', '');
  charts.c1 = new Chart(q('#c1'), q('#tip1'), { pad: [16, 10, 54, 44], padR2: 48 });
  charts.c2 = new Chart(q('#c2'), q('#tip2'), { pad: [14, 10, 26, 42], padR2: 44 });
  charts.c3 = new Chart(q('#c3'), q('#tip3'), { pad: [14, 10, 26, 42], padR2: 44 });
  charts.c1.set({ h: 300 });
  charts.c2.set({ h: 220 });
  charts.c3.set({ h: 250 });

  // Live API first; fall back to the dataset shipped beside this page so the
  // showcase is never blank on a static host (GitHub Pages, a plain file server).
  let p = null;
  try {
    const r = await fetch('/api/proof', { headers: { Accept: 'application/json' } });
    if (r.ok) p = await r.json();
  } catch (e) { /* static host: no API */ }
  if (!p || p.available === false) {
    for (const u of ['proof.json', 'static/proof.json']) {
      try {
        const r2 = await fetch(u, { cache: 'no-cache' });
        if (r2.ok) { const d = await r2.json(); if (d && d.available !== false) { p = d; break; } }
      } catch (e) { /* try the next location */ }
    }
  }
  if (p && p.available !== false) { PROOF = p; paint(p); }
  else q('#headline').innerHTML = '<div class="card empty">No measured dataset published yet.</div>';
  tick(); setInterval(tick, 3000);
});

function chip(label) { return '<span class="chip">' + esc(label) + '</span>'; }

function paint(p) {
  const dev = p.device || {};
  Theme.resolve(dev.gpu || '', dev.driver || '');
  q('#devrow').innerHTML = [
    dev.label && chip(dev.label),
    dev.gpu && chip(dev.gpu),
    dev.driver && chip(dev.driver + ' driver'),
    dev.os && chip(dev.os),
    dev.proton && chip('Proton ' + dev.proton),
    dev.control && chip(dev.control)
  ].filter(Boolean).join('');

  const hl = p.headline || [];
  q('#headline').innerHTML = hl.map(h => {
    const d = (h.baseline !== undefined && h.baseline !== null) ? deltaBits(h.value, h.baseline, '') : null;
    const flipped = h.better === 'down' && d ? { cls: d.cls === 'up' ? 'down' : d.cls === 'down' ? 'up' : 'flat', text: d.text } : d;
    return '<div class="card kpi"><div class="lbl"><i style="background:var(--brand)"></i>' + esc(h.label) + '</div>' +
      '<div class="row"><div class="val">' + fmt(h.value, h.value % 1 ? 1 : 0) + '</div><div class="unit">' + esc(h.unit || '') + '</div></div>' +
      '<div class="foot">' + (flipped ? '<span class="delta ' + flipped.cls + '">' + flipped.text + '</span> ' : '') + esc(h.note || '') + '</div></div>';
  }).join('');

  const cp = p.cp2077 || {}, runs = cp.runs || [];
  q('#t1').textContent = cp.title || 'Measured A/B';
  q('#s1').textContent = cp.scene || '';
  const names = runs.map(r => String(r.name || '').replace(/\s*\(.*?\)\s*/g, '').trim());
  charts.c1.set({
    xMin: -0.5, xMax: Math.max(1, runs.length - 0.5),
    xFmt: v => names[Math.round(v)] || '', yFmt: v => v.toFixed(0), y2Fmt: v => v.toFixed(1),
    series: [
      { label: 'FPS', color: cvar('--fps'), kind: 'bar', axis: 0, unit: 'fps', data: runs.map((r, i) => ({ x: i, y: +r.fps || 0 })), fmt: v => v.toFixed(1) },
      { label: 'FPS/W', color: cvar('--brand'), kind: 'line', axis: 1, unit: 'FPS/W', dots: true, data: runs.map((r, i) => ({ x: i, y: +r.fps_per_w || 0 })), fmt: v => v.toFixed(2) }
    ]
  });
  q('#l1').innerHTML = '<span class="lg"><i style="background:' + cvar('--fps') + '"></i>frames per second</span><span class="lg"><i style="background:' + cvar('--brand') + '"></i>frames per watt (right)</span>';

  const d4 = p.d4 || {}, lad = d4.ladder || [];
  q('#t2').textContent = d4.title || 'TDP ladder';
  q('#s2').textContent = lad.length + ' points';
  charts.c2.set({
    xFmt: v => v.toFixed(0) + 'W', yFmt: v => v.toFixed(0), y2Fmt: v => v.toFixed(1),
    series: [
      { label: 'FPS', color: cvar('--fps'), kind: 'area', axis: 0, unit: 'fps', data: lad.map(r => ({ x: +r.tdp_set_w, y: +r.fps })), fmt: v => v.toFixed(1) },
      { label: 'FPS/W', color: cvar('--brand'), kind: 'line', axis: 1, unit: 'FPS/W', dots: true, data: lad.map(r => ({ x: +r.tdp_set_w, y: +r.fps_per_w })), fmt: v => v.toFixed(2) }
    ]
  });
  q('#l2').innerHTML = '<span class="lg"><i style="background:' + cvar('--fps') + '"></i>FPS</span><span class="lg"><i style="background:' + cvar('--brand') + '"></i>FPS/W</span>';

  const sw = p.sweep || {}, pts = sw.points || [];
  q('#t3').textContent = sw.title || 'Power sweep';
  q('#s3').textContent = pts.length ? pts.length + ' TDP points · best ' + fmt(Math.max.apply(null, pts.map(x => +x.fps_per_w || 0)), 2) + ' FPS/W' : '';
  charts.c3.set({
    xFmt: v => v.toFixed(0) + 'W', yFmt: v => v.toFixed(0), y2Fmt: v => v.toFixed(1),
    series: [
      { label: 'FPS', color: cvar('--fps'), kind: 'area', axis: 0, unit: 'fps', data: pts.map(r => ({ x: +r.tdp_set_w, y: +r.fps })), fmt: v => v.toFixed(1) },
      { label: 'FPS/W', color: cvar('--brand'), kind: 'line', axis: 1, unit: 'FPS/W', dots: true, data: pts.map(r => ({ x: +r.tdp_set_w, y: +r.fps_per_w })), fmt: v => v.toFixed(2) },
      { label: 'watts', color: cvar('--power'), kind: 'dash', axis: 1, unit: 'W', data: pts.map(r => ({ x: +r.tdp_set_w, y: +r.power_w })), fmt: v => v.toFixed(1) }
    ]
  });
  q('#l3').innerHTML = '<span class="lg"><i style="background:' + cvar('--fps') + '"></i>FPS</span><span class="lg"><i style="background:' + cvar('--brand') + '"></i>FPS/W (right)</span><span class="lg dash"><i style="background:' + cvar('--power') + '"></i>measured watts</span>';

  const rows = [];
  runs.forEach(r => rows.push({ name: r.name, tag: /baseline|stock/i.test(r.name) ? 'base' : 'perf', tdp: r.tdp_w, fps: r.fps, eff: r.fps_per_w, p99: r.p99, p999: r.p999, hitch: r.hitch_pct }));
  lad.forEach(r => rows.push({ name: (d4.title || 'Ladder') + ' @ ' + fmt(r.tdp_set_w, 0) + ' W', tag: 'cap', tdp: r.tdp_set_w, fps: r.fps, eff: r.fps_per_w, p99: r.p99, p999: r.p999, hitch: r.hitch_pct }));
  q('#tbl').querySelector('tbody').innerHTML = rows.map(r =>
    '<tr><td class="name"><span class="tag ' + r.tag + '">' + (r.tag === 'base' ? 'base' : r.tag === 'perf' ? 'agent' : 'ladder') + '</span> ' + esc(r.name) + '</td>' +
    '<td>' + fmt(r.tdp, 0) + '</td><td>' + fmt(r.fps, 1) + '</td><td>' + fmt(r.eff, 2) + '</td><td>' + fmt(r.p99, 2) + '</td><td>' + fmt(r.p999, 2) + '</td><td>' + fmt(r.hitch, 1) + '</td></tr>'
  ).join('');

  q('#method').innerHTML = '<b>How these were taken.</b> ' + esc(cp.scene || '') + ' ' + esc(d4.scene || '') +
    ' Captures are first-party runs on ' + esc(dev.label || 'a reference device') + ' (' + esc(dev.gpu || '') + ') under ' + esc(dev.os || '') + '.' +
    ' FPS is averaged over the capture; p99 and p99.9 are frametime percentiles expressed as multiples of the median; hitch rate is the share of frames over 2× median.' +
    ((p.excluded || []).length ? ' Excluded, and why: ' + p.excluded.map(e => esc(e.title) + ' — ' + esc(e.reason)).join('; ') : '');
  q('#prov').innerHTML = '<b>Provenance.</b> Generated ' + esc(p.generated || '') + ' by <code>tools/build_proof.py</code> (build ' + esc((p.app || {}).version || '') + ').' +
    ' Inputs, with content hashes: ' + (p.sources || []).map(s => '<code>' + esc(s.file) + '</code> · ' + esc(s.sha256_16)).join(', ') + '.';
  q('#gen').textContent = (p.generated || '').replace('T', ' ').replace('Z', ' UTC');
  q('#ver').textContent = 'v' + ((p.app || {}).version || '—');
}

async function tick() {
  try {
    const r = await fetch('/api/snapshot', { headers: { Accept: 'application/json' } });
    if (!r.ok) throw new Error('no snapshot');
    const s = await r.json();
    const t = Array.isArray(s.telemetry) ? s.telemetry[s.telemetry.length - 1] : (s.telemetry || {});
    const fps = s.fps_now, pwr = t && t.power_w;
    const lim = (t && (t.power_limit_w || t.enforced_power_limit_w)) || (s.decision && s.decision.power_limit_w);
    const bits = [];
    if (fps !== null && fps !== undefined) bits.push('<b>' + Math.round(fps) + '</b> fps');
    if (pwr) bits.push('<b>' + (+pwr).toFixed(1) + '</b> W');
    if (fps && pwr) bits.push('<b>' + (fps / pwr).toFixed(2) + '</b> fps/W');
    if (t && t.temp_c) bits.push('<b>' + Math.round(t.temp_c) + '</b> °C');
    if (lim) bits.push('cap <b>' + Math.round(lim) + '</b> W');
    q('#liveTxt').innerHTML = bits.length ? 'live · ' + bits.join(' · ') : 'idle — no frame capture on this host';
  } catch (e) {
    q('#liveTxt').textContent = 'live telemetry unavailable';
    const dot = document.querySelector('.pulse');
    if (dot) dot.style.background = 'var(--ink-3)';
  }
}
