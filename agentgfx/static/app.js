/* Agent GFx — UI wiring. Depends on core.js (theme, helpers, Chart, Spark). */
'use strict';

const S = {
  snap: null, hist: [], proof: null, settings: null, adv: null,
  caps: {}, online: false, view: 'overview', win: 60,
  lastEv: '', evSig: '', benchTimer: null, proofAt: 0, version: ''
};

const VIEW_META = {
  overview:    ['Overview', 'live telemetry &amp; adaptation'],
  performance: ['Performance', 'manual control, fan curve, optimizer'],
  proof:       ['Proof', 'measured runs &amp; realtime efficiency'],
  settings:    ['Settings', 'startup, model &amp; appearance']
};

const charts = {};
let sparkFps, sparkPwr, sparkTmp, sparkEff;

/* ------------------------------------------------------------------ *
 * snapshot normalisation (backend field names are stable but the
 * snapshot nests a few optional blocks — read defensively)
 * ------------------------------------------------------------------ */
function pick(o) {
  for (let i = 1; i < arguments.length; i++) {
    const k = arguments[i];
    if (o && o[k] !== undefined && o[k] !== null) return o[k];
  }
  return undefined;
}
function lastTele(s) {
  const t = s && s.telemetry;
  if (Array.isArray(t)) return t.length ? t[t.length - 1] : {};
  return t || {};
}
function gpuStatic(s) { return (s && (s.gpu_static || s.gpu)) || {}; }
function appliedOf(s) { return (s && (s.applied || s.decision)) || {}; }
function decisionOf(s) { return (s && (s.decision || s.applied)) || {}; }
function teleFields(s) {
  const t = lastTele(s);
  return {
    power: num(pick(t, 'power_w', 'power', 'board_power_w', 'gpu_power_w')),
    limit: num(pick(t, 'power_limit_w', 'limit_w', 'power_cap_w')),
    temp: num(pick(t, 'temp_c', 'temp', 'temperature_c')),
    util: num(pick(t, 'util_pct', 'utilization_pct', 'util')),
    clock: num(pick(t, 'sm_clock_mhz', 'clock_mhz', 'gfx_clock_mhz', 'sclk_mhz')),
    fan: num(pick(t, 'fan_pct', 'fan', 'fan_percent')),
    vram: num(pick(t, 'vram_used_mb', 'vram_mb', 'gtt_used_mb'))
  };
}

/* ------------------------------------------------------------------ *
 * boot
 * ------------------------------------------------------------------ */
document.addEventListener('DOMContentLoaded', boot);

async function boot() {
  const forced = localStorage.getItem('agfx.palette') || 'auto';
  Theme.forced = forced;
  $('#themeSel').value = forced;
  Theme.resolve('', '');
  $('#themeSel').addEventListener('change', e => {
    Theme.forced = e.target.value;
    localStorage.setItem('agfx.palette', Theme.forced);
    const r = Theme.resolve(gpuStaticName(), gpuDriver());
    paintAbout(r);
  });

  $$('#nav button').forEach(b => b.addEventListener('click', () => go(b.dataset.view)));
  go((location.hash || '#overview').slice(1), true);

  sparkFps = Spark($('#kFpsSpark'), () => cssv('--fps'));
  sparkPwr = Spark($('#kPwrSpark'), () => cssv('--power'));
  sparkTmp = Spark($('#kTmpSpark'), () => cssv('--temp'));
  sparkEff = Spark($('#kEffSpark'), () => cssv('--eff'));

  charts.live = new Chart($('#liveChart'), $('#liveTip'), { pad: [14, 12, 26, 44], padR2: 46 });
  charts.p1 = new Chart($('#p1Chart'), $('#p1Tip'), { pad: [16, 10, 52, 44], padR2: 48 });
  charts.p2 = new Chart($('#p2Chart'), $('#p2Tip'), { pad: [14, 10, 26, 42], padR2: 44 });
  charts.p3 = new Chart($('#p3Chart'), $('#p3Tip'), { pad: [14, 10, 26, 42], padR2: 44 });
  charts.eff = new Chart($('#effChart'), $('#effTip'), { pad: [12, 10, 24, 40], padR2: 40 });
  charts.live.set({ h: 300 });
  charts.p1.set({ h: 300 });
  charts.p2.set({ h: 210 });
  charts.p3.set({ h: 210 });
  charts.eff.set({ h: 168 });

  wireOverview();
  wirePerformance();
  wireSettings();

  await Promise.all([loadSettings(), loadProof(), loadAdvanced(), loadFan()]);
  poll();
  setInterval(poll, 1000);
  setInterval(() => { if (S.view === 'proof') loadProof(); }, 60000);
}

function cssv(n) { return getComputedStyle(document.documentElement).getPropertyValue(n).trim(); }
function gpuStaticName() { return String(gpuStatic(S.snap).gpu_name || gpuStatic(S.snap).name || ''); }
function gpuDriver() { return String(gpuStatic(S.snap).driver || gpuStatic(S.snap).driver_version || ''); }

function go(view, silent) {
  if (!VIEW_META[view]) view = 'overview';
  S.view = view;
  $$('.view').forEach(v => { if (v.id === 'view-' + view) v.setAttribute('data-active', ''); else v.removeAttribute('data-active'); });
  $$('#nav button').forEach(b => b.setAttribute('aria-current', b.dataset.view === view ? 'true' : 'false'));
  $('#viewTitle').textContent = VIEW_META[view][0];
  $('#viewSub').innerHTML = VIEW_META[view][1];
  if (!silent) history.replaceState(null, '', '#' + view);
  if (view === 'proof' && S.proof) drawProof();
  // canvases sized while hidden need a redraw
  requestAnimationFrame(() => Object.values(charts).forEach(c => c.draw()));
}

/* ------------------------------------------------------------------ *
 * polling
 * ------------------------------------------------------------------ */
async function poll() {
  try {
    const s = await api('/api/snapshot');
    S.snap = s; S.online = true;
    ingest(s);
    render(s);
    setConn('live', 'live · ' + hhmmss(Date.now() / 1000));
  } catch (e) {
    S.online = false;
    setConn('down', 'offline');
    if (e && e.status === 404) $('#viewSub').textContent = 'API not reachable';
  }
}

function setConn(state, text) {
  const el = $('#conn');
  if (el.dataset.state !== state) el.dataset.state = state;
  const t = $('#connTxt');
  if (t.textContent !== text) t.textContent = text;
}

function ingest(s) {
  const g = gpuStatic(s);
  const name = String(g.gpu_name || g.name || '');
  if (name && name !== S._gpuName) {
    S._gpuName = name;
    const r = Theme.resolve(name, String(g.driver || ''));
    paintAbout(r);
    const seen = !/^(none|null|undefined)$/i.test(name);
    $('#railGpu').textContent = seen ? shortGpu(name) : 'Not detected';
    $('#railDrv').textContent = (seen && [g.driver, g.vram_total_mb ? bytes(g.vram_total_mb) : ''].filter(Boolean).join(' · ')) || 'neutral palette';
  }
  const t = teleFields(s);
  const fps = num(s.fps_now);
  const now = Date.now();
  /* first paint: backfill the window from the daemon's ring so the graph is
     populated the moment the panel opens instead of growing from empty */
  if (!S._seeded && Array.isArray(s.telemetry) && s.telemetry.length) {
    S._seeded = true;
    for (const r of s.telemetry) {
      const ts = num(r.ts) === null ? null : num(r.ts) * 1000;
      if (ts === null || ts > now - 1200) continue;
      const p = { ts: ts, fps: num(r.fps), power: num(r.power_w), temp: num(r.temp_c), util: num(r.gpu_util_pct) };
      if (p.fps === null && p.power === null && p.temp === null) continue;
      S.hist.push(p);
    }
    if (S.hist.length > 400) S.hist = S.hist.slice(-400);
  }
  const last = S.hist[S.hist.length - 1];
  if (!last || now - last.ts > 400) {
    S.hist.push({ ts: now, fps: fps, power: t.power, temp: t.temp, util: t.util });
    if (S.hist.length > 400) S.hist.shift();
  } else {
    last.fps = fps !== null ? fps : last.fps;
    last.power = t.power !== null ? t.power : last.power;
    last.temp = t.temp !== null ? t.temp : last.temp;
    last.util = t.util !== null ? t.util : last.util;
  }
}

function shortGpu(n) {
  return String(n || '—').replace(/\s*\[[0-9a-f:]{4,}\]\s*/i, '').replace(/\s*\(rev [^)]*\)/i, '').trim();
}

function render(s) {
  const g = gpuStatic(s);
  if (g.gpu_name && !S._gpuName) { S._gpuName = g.gpu_name; Theme.resolve(g.gpu_name, g.driver || ''); }
  const t = teleFields(s);
  const d = decisionOf(s);
  const ap = appliedOf(s);
  const caps = s.capabilities || S.caps || {};
  S.caps = caps;

  /* ---- KPIs ---- */
  const fps = num(s.fps_now);
  const win = S.hist.filter(p => p.ts > Date.now() - S.win * 1000);
  const fpsVals = win.map(p => p.fps);
  const pwrVals = win.map(p => p.power);
  const tmpVals = win.map(p => p.temp);
  const effVals = win.map(p => (p.fps !== null && p.power) ? p.fps / p.power : null);

  $('#kFps').textContent = fps === null ? '—' : Math.round(fps);
  $('#kFpsFoot').textContent = fps === null
    ? (caps.frame_capture === false ? 'no frame capture on this GPU' : 'waiting for capture')
    : 'avg ' + fmt(avg(fpsVals), 0) + ' · min ' + fmt(minOf(fpsVals), 0);
  sparkFps(fpsVals, { min: 0 });

  $('#kPwr').textContent = t.power === null ? '—' : fmt(t.power, 1);
  const lim = t.limit || num(pick(ap, 'power_limit_w')) || num(g.power_limit_w);
  $('#kPwrFoot').textContent = lim ? 'limit ' + fmt(lim, 0) + ' W' + (t.power && lim ? ' · ' + Math.round(t.power / lim * 100) + '%' : '') : 'no limit reported';
  meter($('#kPwrBar'), t.power && lim ? t.power / lim * 100 : null, t.power && lim ? t.power / lim : 0);
  sparkPwr(pwrVals, { min: 0 });

  $('#kTmp').textContent = t.temp === null ? '—' : fmt(t.temp, 0);
  $('#kTmpFoot').textContent = t.clock ? 'clock ' + fmt(t.clock, 0) + ' MHz' : 'sensor range 30–100 °C';
if (t.fan === undefined || t.fan === null) $('#kFanCap').textContent = 'fan —';
  else if (t.fan <= 0) $('#kFanCap').textContent = 'fan idle';
  else $('#kFanCap').textContent = 'fan ' + fmt(t.fan, 0) + '%';
  meter($('#kTmpBar'), t.temp === null ? null : clamp((t.temp - 30) / 70 * 100, 0, 100), t.temp === null ? 0 : (t.temp >= 85 ? 1 : t.temp >= 72 ? 0.6 : 0.2), true);
  sparkTmp(tmpVals);

  const eff = (fps !== null && t.power) ? fps / t.power : null;
  $('#kEff').textContent = eff === null ? '—' : fmt(eff, 1);
  const ref = nearestSweep(t.limit || (lim ? lim : null));
  if (eff !== null && ref) {
    const dd = deltaBits(eff, ref.fps_per_w, '');
    const el = $('#kEffDelta');
    el.style.display = '';
    el.className = 'delta ' + dd.cls;
    el.textContent = dd.text + ' vs ' + fmt(ref.tdp_set_w, 0) + ' W point';
  } else if (eff !== null && S.proof) {
    const base = (S.proof.headline || []).find(h => h.key === 'fps_per_w');
    if (base && base.baseline) {
      const dd = deltaBits(eff, base.baseline, '');
      const el = $('#kEffDelta');
      el.style.display = '';
      el.className = 'delta ' + dd.cls;
      el.textContent = dd.text + ' vs stock';
    }
  } else {
    const el = $('#kEffDelta');
    el.className = 'delta flat';
    el.textContent = '';
    el.style.display = 'none';
  }
  sparkEff(effVals, { min: 0 });

  /* ---- live chart ---- */
  const nowS = Date.now() / 1000;
  const sF = [], sP = [];
  for (const p of win) {
    const x = Math.round((p.ts / 1000 - nowS) * 10) / 10;
    if (p.fps !== null) sF.push({ x: x, y: p.fps });
    if (p.power !== null) sP.push({ x: x, y: p.power });
  }
  const hasFps = sF.some(v => v !== null && v !== undefined);
  const liveSeries = [
    { key: 'pwr', label: 'Power', color: cssv('--power'), kind: 'line', axis: 0, unit: 'W', data: sP, fmt: v => v.toFixed(1) }
  ];
  if (hasFps) {
    liveSeries.unshift({ key: 'fps', label: 'FPS', color: cssv('--fps'), kind: 'area', axis: 1, unit: 'fps', data: sF, fmt: v => v.toFixed(0) });
  }
  charts.live.set({
    xMin: -S.win, xMax: 0,
    xFmt: v => v >= -1 ? 'now' : Math.round(v) + 's',
    yFmt: v => v.toFixed(0),
    y2Fmt: v => v.toFixed(0),
    series: liveSeries
  });
  $('#liveSub').textContent = fps === null ? 'no capture' : 'last ' + S.win + 's';
  legend($('#liveLegend'), [
    ...(hasFps ? [{ label: 'FPS', color: cssv('--fps') }] : []),
    { label: 'Board power', color: cssv('--power') },
    { label: 'Frame cap ' + (num(pick(ap, 'target_fps')) || num(pick(d, 'target_fps')) || '—'), color: cssv('--ink-3'), dash: true }
  ]);

  /* ---- live efficiency ---- */
  const baseH = (((S.proof || {}).headline || []).find(h => h.key === 'fps_per_w') || {});
  const baseN = baseH.baseline === undefined || baseH.baseline === null ? null : Number(baseH.baseline);
  const swPts = ((S.proof || {}).sweep || {}).points || [];
  const bestN = swPts.length ? Math.max.apply(null, swPts.map(x => num(x.fps_per_w) || 0)) || null : null;
  const sE = [];
  for (const p of win) {
    if (p.fps !== null && p.power) sE.push({ x: Math.round((p.ts / 1000 - nowS) * 10) / 10, y: p.fps / p.power });
  }
  const hls = [];
  if (isFinite(baseN) && baseN) hls.push({ y: baseN, label: 'stock ' + fmt(baseN, 1), color: cssv('--ink-2') });
  if (bestN) hls.push({ y: bestN, label: 'best ' + fmt(bestN, 1), color: cssv('--good') });
  charts.eff.set({
    xMin: -S.win, xMax: 0,
    xFmt: v => v >= -1 ? 'now' : Math.round(v) + 's',
    yFmt: v => v.toFixed(1), y2Fmt: v => v.toFixed(1),
    hlines: hls, zeroBase: false,
    series: [{ key: 'eff', label: 'FPS/W', color: cssv('--eff'), kind: 'area', axis: 0, unit: 'FPS/W', data: sE, fmt: v => v.toFixed(1) }]
  });
  legend($('#effLegend'), [
    { label: 'live FPS/W', color: cssv('--eff') }
  ].concat(isFinite(baseN) && baseN ? [{ label: 'stock ' + fmt(baseN, 1) + ' FPS/W', color: cssv('--ink-2'), dash: true }] : [])
   .concat(bestN ? [{ label: 'best measured ' + fmt(bestN, 1), color: cssv('--good'), dash: true }] : []));
  $('#effSub').textContent = eff === null ? 'no capture' : fmt(eff, 1) + ' fps/W now';
  if (eff !== null && isFinite(baseN) && baseN) {
    const de = deltaBits(eff, baseN, '');
    const ce = $('#effChip');
    ce.className = 'chip' + (de.cls === 'up' ? ' ok' : de.cls === 'down' ? ' no' : '');
    ce.textContent = de.text + ' vs stock';
  }

  /* ---- decision ---- */
  const mode = pick(d, 'mode') || pick(ap, 'mode') || 'auto';
  const MODES = { max_fps: 'Max FPS', quiet: 'Quiet', balanced: 'Balanced', auto: 'Balanced', battery: 'Battery',
    performance: 'Performance', max: 'Max', idle: 'Idle', hold: 'Hold', manual: 'Manual' };
  $('#dMode').textContent = MODES[String(mode).toLowerCase()] || String(mode);
  $('#dTarget').textContent = fmtV(num(pick(ap, 'target_fps', 'fps_cap')) || num(pick(d, 'target_fps')), 'fps');
  const scale = num(pick(ap, 'render_scale'));
  $('#dScale').textContent = scale === null ? '—' : (scale <= 1.001 ? Math.round(scale * 100) : Math.round(scale)) + '%';
  $('#dQual').textContent = fmtV(num(pick(ap, 'shader_quality', 'quality')), '');
  $('#dPost').textContent = fmtV(num(pick(ap, 'post_passes', 'post')), '');
  $('#dPowerLim').textContent = fmtV(num(pick(ap, 'power_limit_w')) || lim, 'W');
  const clk = num(pick(d, 'gpu_offset_mhz', 'clock_offset_mhz'));
  const fan = num(pick(d, 'fan_pct', 'fan'));
  $('#dClkFan').textContent = (clk === null || clk === 0 ? '—' : (clk > 0 ? '+' : '') + clk + ' MHz') + ' / ' + (fan === null ? (t.fan !== null ? fmt(t.fan, 0) + '%' : '—') : fmt(fan, 0) + '%');
  const REASON = { boot: 'default profile at startup', idle: 'no game running', hold: 'holding the last good profile',
    thermal: 'backing off — thermal headroom', gpu_load: 'following GPU load', manual: 'manual values applied',
    rule: 'deterministic policy — no model call needed', model: 'model supervisor override', llm: 'model supervisor override' };
  const reason = pick(d, 'reason', 'why', 'detail');
  $('#dReason').textContent = reason ? (REASON[String(reason).toLowerCase()] || String(reason))
    : (s.enabled === false ? 'agent paused — manual values applied' : 'holding the last good profile');

  /* ---- agent ---- */
  const on = s.enabled !== false;
  if ($('#agentToggle').checked !== on) $('#agentToggle').checked = on;
  const chip = $('#agentChip');
  chip.textContent = on ? 'active' : 'paused';
  chip.className = 'chip ' + (on ? 'ok' : 'no');
  $$('#presetSeg button').forEach(b => b.setAttribute('aria-pressed', String(normMode(b.dataset.mode) === normMode(mode) ? 'true' : 'false')));

  /* ---- caps ---- */
  renderCaps(caps, g);

  /* ---- events ---- */
  const ev = Array.isArray(s.events) ? s.events : [];
  renderEvents(ev);

  /* ---- advanced chip ---- */
  if (s.advanced !== undefined) S.adv = { on: !!s.advanced };
  const advOn = !!(S.adv && (S.adv.on || S.adv.enabled));
  const aChip = $('#advChip');
  aChip.textContent = advOn ? 'on' : 'off';
  aChip.className = 'chip ' + (advOn ? 'ok' : 'no');
  if (S.adv) { $('#advToggle').checked = advOn; paintFanGate(); }

  /* ---- proof live compare ---- */
  if (S.proof) renderProofLive(eff, lim || num(pick(ap, 'power_limit_w')));

  /* ---- sliders follow the live profile (unless being dragged) ---- */
  syncSlider('sFps', 'vFps', num(pick(ap, 'fps_cap')) || num(pick(d, 'target_fps')), 0);
  const sc = num(pick(ap, 'render_scale'));
  if (sc !== null) syncSlider('sScale', 'vScale', sc <= 1.001 ? sc * 100 : sc, 0);
  syncSlider('sQual', 'vQual', num(pick(ap, 'shader_quality')), 2);
  syncSlider('sPost', 'vPost', num(pick(ap, 'post_passes')), 0);
  const vs = pick(ap, 'vsync');
  if (vs !== undefined && document.activeElement !== $('#sVsync')) $('#sVsync').checked = !!vs;

  /* ---- version ---- */
  const v = s.version || (S.proof && S.proof.app && S.proof.app.version);
  if (v && v !== S.version) { S.version = v; $('#fver').textContent = 'v' + v; }
}

function syncSlider(id, out, v, d) {
  const el = $('#' + id);
  if (!el || v === null || v === undefined || Number.isNaN(v)) return;
  if (document.activeElement === el) return;
  const str = String(+v);
  if (el.value !== str) el.value = str;
  const o = $('#' + out);
  if (o) o.textContent = d === 2 ? (+v).toFixed(2) : (+v).toFixed(0);
}

function avg(a) { const v = a.filter(x => x !== null && x !== undefined); return v.length ? v.reduce((s, x) => s + x, 0) / v.length : null; }
function minOf(a) { const v = a.filter(x => x !== null && x !== undefined); return v.length ? Math.min.apply(null, v) : null; }
function fmtV(v, unit) { return v === null || v === undefined || Number.isNaN(v) ? '—' : (Math.abs(v % 1) > 0.001 ? v.toFixed(2) : v.toFixed(0)) + (unit ? ' ' + unit : ''); }

function meter(el, pct, sev, invert) {
  if (!el) return;
  const i = el.firstElementChild;
  if (!i) return;
  if (pct === null || pct === undefined) { el.style.opacity = '0'; return; }
  el.style.opacity = '';
  i.style.width = clamp(pct || 0, 0, 100) + '%';
  el.classList.toggle('hot', sev === 1);
  el.classList.toggle('warm', sev === 0.6 || (invert === true && sev > 0.45 && sev < 0.6));
}

function renderCaps(caps, g) {
  const host = $('#caps');
  const rows = [];
  const map = {
    telemetry: 'Telemetry', frame_capture: 'Frame capture', power_limit: 'Power limit',
    fan_control: 'Fan control', clock_offset: 'Clock offset', tdp: 'TDP control',
    gpu_power: 'GPU power', vram: 'VRAM telemetry', shader_control: 'Shader control'
  };
  for (const k of Object.keys(caps)) {
    const v = caps[k];
    const label = map[k] || k.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
    const ok = v === true || v === 1 || (typeof v === 'string' && /yes|ok|true|avail/i.test(v));
    rows.push('<div class="row"><span class="k">' + esc(label) + '</span><span class="v"><span class="chip ' + (ok ? 'ok' : 'no') + '">' + (ok ? 'available' : String(v === false || v === 0 ? 'unavailable' : v)) + '</span></span></div>');
  }
  if (g.vram_total_mb) rows.push('<div class="row"><span class="k">VRAM</span><span class="v">' + esc(bytes(g.vram_total_mb)) + '</span></div>');
  if (g.driver) rows.push('<div class="row"><span class="k">Driver</span><span class="v">' + esc(g.driver) + '</span></div>');
  if (!rows.length) rows.push('<div class="row"><span class="k">Backend</span><span class="v"><span class="chip no">no sysfs</span></span></div>');
  host.innerHTML = rows.join('');
}

function renderEvents(ev) {
  const sig = ev.length + ':' + (ev.length ? (ev[ev.length - 1].ts || ev[ev.length - 1].time || '') : '');
  if (sig === S.evSig) return;
  S.evSig = sig;
  $('#evCount').textContent = ev.length;
  const host = $('#log');
  const slice = ev.slice(-60).reverse();
  host.innerHTML = slice.map(e => {
    const ts = e.ts || e.time || 0;
    const msg = e.message || e.msg || e.text || JSON.stringify(e);
    const kind = String(e.kind || e.level || 'info').toLowerCase();
    const tag = /warn|adv|limit|throttl/.test(kind + ' ' + msg) && /warn/.test(kind) ? 'warn' : '';
    return '<div' + (tag ? ' class="' + tag + '"' : '') + '><time>' + esc(hhmmss(ts)) + '</time><span>' + esc(msg) + '</span></div>';
  }).join('');
  if (!slice.length) host.innerHTML = '<div><time>—</time><span>no events yet</span></div>';
}

function legend(host, items) {
  host.innerHTML = items.map(it => it.note ? '<span class="lg note">' + esc(it.label) + '</span>' : '<span class="lg' + (it.dash ? ' dash' : '') + '"><i style="background:' + it.color + '"></i>' + esc(it.label) + '</span>').join('');
}

/* ------------------------------------------------------------------ *
 * overview controls
 * ------------------------------------------------------------------ */
function wireOverview() {
  $('#agentToggle').addEventListener('change', async e => {
    const on = e.target.checked;
    try {
      await api('/api/agent', { enabled: on });
      setMsg($('#presetMsg'), on ? 'agent resumed' : 'agent paused', 'ok');
      poll();
    } catch (err) { e.target.checked = !on; setMsg($('#presetMsg'), err.message, 'err'); }
  });

  $$('#presetSeg button').forEach(b => b.addEventListener('click', async () => {
    try {
      await api('/api/manual', { mode: b.dataset.mode });
      setMsg($('#presetMsg'), b.textContent.trim() + ' applied', 'ok');
      poll();
    } catch (err) { setMsg($('#presetMsg'), err.message, 'err'); }
  }));

  $$('#liveWindow button').forEach(b => b.addEventListener('click', () => {
    S.win = +b.dataset.w;
    $$('#liveWindow button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
    if (S.snap) render(S.snap);
  }));
}

/* ------------------------------------------------------------------ *
 * performance controls
 * ------------------------------------------------------------------ */
function wirePerformance() {
  const bind = (id, out, d) => {
    const el = $('#' + id), o = $('#' + out);
    const upd = () => { o.textContent = d === 0 ? (+el.value).toFixed(0) : d === 2 ? (+el.value).toFixed(2) : (+el.value).toFixed(d); };
    el.addEventListener('input', upd); upd();
  };
  bind('sFps', 'vFps', 0); bind('sScale', 'vScale', 0); bind('sQual', 'vQual', 2); bind('sPost', 'vPost', 0);
  bind('shaderDur', 'vShaderDur', 0); bind('benchDur', 'vBenchDur', 0);

  $('#applyManual').addEventListener('click', async () => {
    const body = {
      target_fps: +$('#sFps').value,
      render_scale: +$('#sScale').value / 100,
      shader_quality: +$('#sQual').value,
      post_passes: +$('#sPost').value,
      vsync: $('#sVsync').checked
    };
    try { await api('/api/manual', body); setMsg($('#manualMsg'), 'applied', 'ok'); poll(); }
    catch (e) { setMsg($('#manualMsg'), e.message, 'err'); }
  });
  $('#resetManual').addEventListener('click', async () => {
    try { await api('/api/agent', { enabled: true }); setMsg($('#manualMsg'), 'agent controls the profile again', 'ok'); poll(); }
    catch (e) { setMsg($('#manualMsg'), e.message, 'err'); }
  });

  $('#shaderBtn').addEventListener('click', async () => {
    const b = $('#shaderBtn');
    b.disabled = true;
    try {
      const r = await api('/api/shader', { action: 'start', duration: +$('#shaderDur').value });
      setMsg($('#shaderMsg'), (r && r.message) || 'boost running for ' + $('#shaderDur').value + 's', 'ok');
      setTimeout(() => { b.disabled = false; }, 1200);
    } catch (e) { setMsg($('#shaderMsg'), e.message, 'err'); b.disabled = false; }
  });

  const opt = async quick => {
    const dur = quick ? 5 : 20;
    $('#optQuick').disabled = $('#optFull').disabled = true;
    setMsg($('#optMsg'), 'optimising · ' + dur + 's…');
    try {
      const r = await api('/api/optimize', { quick: quick, duration: dur });
      const best = (r && (r.best || r.result || r.chosen)) || null;
      setMsg($('#optMsg'), 'done', 'ok');
      renderOpt(best || r);
      poll();
    } catch (e) { setMsg($('#optMsg'), e.message, 'err'); }
    $('#optQuick').disabled = $('#optFull').disabled = false;
  };
  $('#optQuick').addEventListener('click', () => opt(true));
  $('#optFull').addEventListener('click', () => opt(false));

  $('#benchGo').addEventListener('click', async () => {
    const b = $('#benchGo');
    b.disabled = true;
    try {
      await api('/api/bench', { duration: +$('#benchDur').value });
      setMsg($('#benchMsg'), 'benchmark running…');
      watchBench();
    } catch (e) { setMsg($('#benchMsg'), e.message, 'err'); b.disabled = false; }
  });

  $('#fanAdd').addEventListener('click', () => {
    const rows = fanRead();
    const last = rows[rows.length - 1] || [30, 30];
    rows.push([Math.min(95, last[0] + 10), Math.min(100, last[1] + 12)]);
    fanPaint(rows);
  });
  $('#fanSave').addEventListener('click', async () => {
    const pts = fanRead().sort((a, b) => a[0] - b[0]);
    try { await api('/api/fan-curve', { points: pts }); setMsg($('#fanMsg'), 'curve saved', 'ok'); }
    catch (e) { setMsg($('#fanMsg'), e.message, 'err'); }
  });

  $('#advToggle').addEventListener('change', e => {
    if (e.target.checked) {
      $('#advWarn').classList.remove('hidden');
      e.target.checked = false;
    } else {
      setAdv(false);
    }
  });
  wireAdvBanner();

  loadOptLast();
}

function wireAdvBanner() {
  const ok = $('#advConfirm'), no = $('#advCancel');
  if (ok && !ok._wired) { ok._wired = 1; ok.addEventListener('click', () => { $('#advWarn').classList.add('hidden'); setAdv(true); }); }
  if (no && !no._wired) { no._wired = 1; no.addEventListener('click', () => { $('#advWarn').classList.add('hidden'); $('#advToggle').checked = false; }); }
}

async function loadOptLast() {
  try {
    const r = await api('/api/optimize/last');
    renderOpt(r);
  } catch (e) { /* none yet */ }
}
function renderOpt(r) {
  const host = $('#optLast');
  if (!r || r.available === false || (!r.best && !r.result && !r.chosen)) { host.innerHTML = '<div class="row"><span class="k">Last run</span><span class="v">—</span></div>'; return; }
  const b = r.best || r.result || r.chosen || r;
  const rows = [];
  const cells = [['target', 'Target', 'fps'], ['render_scale', 'Scale', '%'], ['shader_quality', 'Quality', ''], ['post_passes', 'Post', ''], ['fps', 'FPS', ''], ['fps_per_w', 'FPS/W', '']];
  for (const c of cells) {
    let v = num(b[c[0]]);
    if (v === null) continue;
    if (c[0] === 'render_scale' && v <= 1.001) v = Math.round(v * 100);
    rows.push('<div class="row"><span class="k">' + c[1] + '</span><span class="v">' + fmt(v, c[0] === 'shader_quality' ? 2 : 0) + ' ' + c[2] + '</span></div>');
  }
  host.innerHTML = rows.join('') || '<div class="row"><span class="k">Last run</span><span class="v">—</span></div>';
}

async function watchBench() {
  clearTimeout(S.benchTimer);
  try {
    const r = await api('/api/bench');
    const running = !!(r && (r.running || r.active || r.progress !== undefined && r.running !== false));
    const steps = (r && (r.steps || r.results || (r.result && r.result.steps))) || [];
    $('#benchProg').innerHTML = steps.slice(-6).map(s => {
      const q = num(s.quality !== undefined ? s.quality : s.q);
      const f = num(s.fps);
      return '<div class="row"><span class="k">quality ' + fmt(q, 2) + '</span><span class="v">' + fmt(f, 1) + ' fps' + (num(s.fps_per_w) !== null ? ' · ' + fmt(s.fps_per_w, 1) + ' fps/W' : '') + '</span></div>';
    }).join('');
    if (running) { setMsg($('#benchMsg'), 'benchmark running…'); S.benchTimer = setTimeout(watchBench, 2500); }
    else { setMsg($('#benchMsg'), 'benchmark finished', 'ok'); $('#benchGo').disabled = false; poll(); }
  } catch (e) { setMsg($('#benchMsg'), e.message, 'err'); $('#benchGo').disabled = false; }
}

function fanRead() {
  const out = [];
  $$('#fanRows .fan-pt').forEach(row => {
    const t = +$('input[data-k="t"]', row).value, p = +$('input[data-k="p"]', row).value;
    out.push([clamp(Math.round(t), 0, 110), clamp(Math.round(p), 0, 100)]);
  });
  return out.sort((a, b) => a[0] - b[0]);
}
function fanPaint(pts) {
  const host = $('#fanRows');
  host.innerHTML = pts.map(pt => (
    '<div class="row fan-pt" style="gap:8px">' +
      '<span class="k">temp</span>' +
      '<input type="number" data-k="t" value="' + pt[0] + '" min="0" max="110" step="1" style="width:74px">' +
      '<span class="k">°C → fan</span>' +
      '<input type="number" data-k="p" value="' + pt[1] + '" min="0" max="100" step="1" style="width:74px">' +
      '<span class="k">%</span>' +
      '<button class="btn sm ghost" data-del="1">✕</button>' +
    '</div>'
  )).join('');
  $$('#fanRows [data-del]').forEach(b => b.addEventListener('click', () => {
    b.closest('.fan-pt').remove();
    if (!$$('#fanRows .fan-pt').length) fanPaint([[30, 30], [50, 45], [70, 70], [80, 100]]);
  }));
  paintFanGate();
}
function paintFanGate() {
  const advOn = !!(S.adv && (S.adv.on || S.adv.enabled));
  const gate = $('#fanGate');
  gate.textContent = advOn ? 'unlocked' : 'advanced required';
  gate.className = 'chip ' + (advOn ? 'ok' : 'no');
  $$('#fanRows input, #fanRows [data-del]').forEach(el => { el.disabled = !advOn; });
  $('#fanAdd').disabled = !advOn;
  $('#fanSave').disabled = !advOn;
}
async function loadFan() {
  try {
    const r = await api('/api/fan-curve');
    const pts = (r && (r.points || r.curve)) || null;
    fanPaint(Array.isArray(pts) && pts.length ? pts.map(p => [p[0], p[1]]) : [[30, 30], [50, 45], [65, 60], [75, 85], [85, 100]]);
  } catch (e) {
    fanPaint([[30, 30], [50, 45], [65, 60], [75, 85], [85, 100]]);
  }
}
async function loadAdvanced() {
  try {
    const raw = await api('/api/settings');
    const s = (raw && raw.settings) || raw || {};
    S.adv = { on: !!s.advanced };
  } catch (e) { S.adv = { on: false }; }
  const on = !!(S.adv && (S.adv.on || S.adv.enabled));
  $('#advToggle').checked = on;
  paintFanGate();
}
async function setAdv(on) {
  try {
    const r = await api('/api/advanced', { on: on, acknowledge: on });
    S.adv = r || { on: on };
    $('#advToggle').checked = on;
    paintFanGate();
    setMsg($('#advMsg'), on ? 'advanced controls unlocked' : 'advanced controls locked', 'ok');
  } catch (e) {
    $('#advToggle').checked = !on;
    setMsg($('#advMsg'), e.message, 'err');
  }
}

/* ------------------------------------------------------------------ *
 * settings
 * ------------------------------------------------------------------ */
async function loadSettings() {
  try {
    const raw = await api('/api/settings');
    const s = (raw && raw.settings) || raw || {};
    S.settings = s;
    const set = (id, v) => { const el = $('#' + id); if (el && v !== undefined && v !== null) { if (el.type === 'checkbox') el.checked = !!v; else el.value = v; } };
    set('setAuto', pick(s, 'start_with_system', 'autostart'));
    set('setMin', pick(s, 'start_minimized'));
    set('setDash', pick(s, 'open_dashboard_on_start', 'open_dashboard'));
    set('setModel', pick(s, 'model'));
    set('setIcons', pick(s, 'icon', 'icon_style'));
    $('#abModel') && ($('#abModel').textContent = s.model || '—');
    if (s.advanced_warning) {
      const b = $('#advWarn div');
      if (b) b.innerHTML = '<b>Advanced controls can crash the driver or overheat the deck.</b> ' + esc(s.advanced_warning).replace(/^ADVANCED \/ OVERCLOCKING MODE\.\s*/, '') +
        '<div style="display:flex;gap:8px;margin-top:9px"><button class="btn sm danger" id="advConfirm">I understand, enable</button><button class="btn sm ghost" id="advCancel">Cancel</button></div>';
      wireAdvBanner();
    }
    if (s.advanced !== undefined && !S.adv) S.adv = { on: !!s.advanced };
  } catch (e) { /* defaults remain */ }
}
function wireSettings() {
  $('#setSave').addEventListener('click', async () => {
    const body = {
      start_with_system: $('#setAuto').checked,
      start_minimized: $('#setMin').checked,
      open_dashboard_on_start: $('#setDash').checked,
      model: $('#setModel').value.trim() || null,
      icon: $('#setIcons').value
    };
    try { await api('/api/settings', body); setMsg($('#setMsg'), 'saved', 'ok'); }
    catch (e) { setMsg($('#setMsg'), e.message, 'err'); }
  });
  $('#themeSel').addEventListener('change', () => setTimeout(() => { if (S.snap) render(S.snap); if (S.proof) drawProof(); }, 30));
}

function paintAbout(r) {
  if (!r) return;
  $('#abVendor').textContent = r.label || r.vendor;
  $('#abPartner').textContent = r.partner ? (PARTNER_LABEL[r.partner] || r.partner) : 'reference design';
  const tag = [];
  if (r.auto === 'steam') tag.push('Steam blue + AMD red');
  else if (r.vendor === 'nvidia') tag.push('GeForce green');
  else if (r.vendor === 'amd') tag.push('Radeon red');
  else if (r.vendor === 'intel') tag.push('Arc blue');
  else tag.push('Neutral grey');
  if (r.partner) tag.push('· ' + (PARTNER_LABEL[r.partner] || r.partner));
  const el = $('#abTheme');
  if (el) el.textContent = tag.join(' ');
}

/* ------------------------------------------------------------------ *
 * proof
 * ------------------------------------------------------------------ */
async function loadProof() {
  try {
    const p = await api('/api/proof');
    if (!p || p.available === false) {
      $('#proofEmpty').classList.remove('hidden');
      $('#proofHeadline').innerHTML = '';
      return;
    }
    S.proof = p;
    $('#proofEmpty').classList.add('hidden');
    drawProof();
  } catch (e) {
    $('#proofEmpty').classList.remove('hidden');
  }
}

function nearestSweep(limitW) {
  const pts = S.proof && S.proof.sweep && S.proof.sweep.points;
  const l = num(limitW);
  if (!pts || !pts.length || l === null) return null;
  let best = pts[0], bd = Infinity;
  for (const p of pts) {
    const d = Math.abs(num(p.tdp_set_w) - l);
    if (d < bd) { bd = d; best = p; }
  }
  return bd <= 2.5 ? best : null;
}

function normMode(m) { m = String(m || '').toLowerCase(); return m === 'balanced' ? 'auto' : m; }

function trimf(v) { const s = Number(v).toFixed(2); return s.replace(/\.?0+$/, '') || '0'; }

function drawProof() {
  const p = S.proof;
  if (!p) return;
  const dev = p.device || {};
  const hl = p.headline || [];
  $('#proofRunsSub').textContent = (dev.label || '') + (dev.gpu ? ' · ' + dev.gpu : '');

  /* headline cards */
  $('#proofHeadline').innerHTML = hl.slice(0, 4).map(h => {
    const d = (h.baseline !== undefined && h.baseline !== null) ? deltaBits(h.value, h.baseline, '') : null;
    const isFactor = h.factor !== undefined && h.factor !== null;
    return '<div class="card kpi">' +
      '<div class="lbl"><i style="background:var(--brand)"></i>' + esc(h.label) + '</div>' +
      '<div class="row"><div class="val">' + (Number.isInteger(h.value) ? String(h.value) : fmt(h.value, 1)) + '</div><div class="unit">' + esc(h.unit || '') + '</div></div>' +
      '<div class="foot">' + (isFactor
        ? '<span class="delta ' + (h.better === 'down' ? 'up' : 'flat') + '">' + fmt(h.baseline, 0) + ' → ' + trimf(h.value) + '</span> ' + esc(h.note || '')
        : (d ? '<span class="delta ' + (h.better === 'down' ? (d.cls === 'up' ? 'down' : d.cls === 'down' ? 'up' : 'flat') : d.cls) + '">' + d.text + '</span> ' : '') + esc(h.note || '')) +
      '</div></div>';
  }).join('') + hl.slice(4).map(h => (
    '<div class="card kpi"><div class="lbl"><i style="background:var(--brand)"></i>' + esc(h.label) + '</div>' +
    '<div class="row"><div class="val">' + (Number.isInteger(h.value) ? String(h.value) : fmt(h.value, 1)) + '</div><div class="unit">' + esc(h.unit || '') + '</div></div>' +
    '<div class="foot">' + esc(h.note || '') + '</div></div>'
  )).join('');

  /* p1 — cyberpunk A/B bars + efficiency line */
  const cp = p.cp2077 || {};
  const runs = cp.runs || [];
  $('#p1Title').textContent = (cp.title || 'Run') + ' · measured A/B';
  $('#p1Sub').textContent = cp.scene || '';
  $('#p1Chip').textContent = (dev.label || 'device');
  const names = runs.map(r => String(r.name || '').replace(/\s*\(.*?\)\s*/g, '').trim());
  charts.p1.set({
    xMin: -0.5, xMax: Math.max(1, runs.length - 0.5),
    xFmt: v => names[Math.round(v)] || '',
    yFmt: v => v.toFixed(0), y2Fmt: v => v.toFixed(1),
    series: [
      { key: 'fps', label: 'FPS', color: cssv('--fps'), kind: 'bar', axis: 0, unit: 'fps', data: runs.map((r, i) => ({ x: i, y: num(r.fps) || 0 })), fmt: v => v.toFixed(1) },
      { key: 'eff', label: 'FPS/W', color: cssv('--eff'), kind: 'line', axis: 1, unit: 'FPS/W', dots: true, width: 2, data: runs.map((r, i) => ({ x: i, y: num(r.fps_per_w) || 0 })), fmt: v => v.toFixed(1) }
    ]
  });
  legend($('#p1Legend'), [
    { label: 'Frames per second', color: cssv('--fps') },
    { label: 'Frames per watt', color: cssv('--eff') },
    { note: true, label: 'bars = FPS · line = FPS/W (right)' }
  ]);

  /* p2 — diablo ladder */
  const d4 = p.d4 || {};
  const lad = d4.ladder || [];
  $('#p2Title').textContent = (d4.title || 'Ladder') + ' · TDP ladder';
  $('#p2Sub').textContent = lad.length ? lad.length + ' points' : '';
  charts.p2.set({
    xFmt: v => v.toFixed(0) + 'W', yFmt: v => v.toFixed(0), y2Fmt: v => v.toFixed(1),
    series: [
      { key: 'fps', label: 'FPS', color: cssv('--fps'), kind: 'area', axis: 0, unit: 'fps', data: lad.map(r => ({ x: num(r.tdp_set_w), y: num(r.fps) })), fmt: v => v.toFixed(1) },
      { key: 'eff', label: 'FPS/W', color: cssv('--eff'), kind: 'line', axis: 1, unit: 'FPS/W', dots: true, data: lad.map(r => ({ x: num(r.tdp_set_w), y: num(r.fps_per_w) })), fmt: v => v.toFixed(1) }
    ]
  });
  legend($('#p2Legend'), [{ label: 'FPS', color: cssv('--fps') }, { label: 'FPS/W', color: cssv('--eff') }]);

  /* p3 — deck sweep */
  const sw = p.sweep || {};
  const pts = sw.points || [];
  $('#p3Title').textContent = sw.title || 'TDP sweep';
  $('#p3Sub').textContent = pts.length ? 'best ' + fmt(Math.max.apply(null, pts.map(x => num(x.fps_per_w) || 0)), 2) + ' FPS/W' : '';
  charts.p3.set({
    xFmt: v => v.toFixed(0) + 'W', yFmt: v => v.toFixed(0), y2Fmt: v => v.toFixed(1),
    series: [
      { key: 'fps', label: 'FPS', color: cssv('--fps'), kind: 'area', axis: 0, unit: 'fps', data: pts.map(r => ({ x: num(r.tdp_set_w), y: num(r.fps) })), fmt: v => v.toFixed(1) },
      { key: 'eff', label: 'FPS/W', color: cssv('--eff'), kind: 'line', axis: 1, unit: 'FPS/W', dots: true, data: pts.map(r => ({ x: num(r.tdp_set_w), y: num(r.fps_per_w) })), fmt: v => v.toFixed(1) }
    ]
  });
  legend($('#p3Legend'), [{ label: 'FPS', color: cssv('--fps') }, { label: 'FPS/W (right)', color: cssv('--eff') }]);

  /* table */
  const rows = [];
  runs.forEach(r => rows.push({
    name: r.name, tag: /baseline|stock/i.test(r.name) ? 'base' : 'perf', tdp: r.tdp_w, fps: r.fps,
    eff: r.fps_per_w, p99: r.p99, p999: r.p999, hitch: r.hitch_pct
  }));
  lad.forEach(r => rows.push({
    name: (d4.title || 'Ladder') + ' @ ' + fmt(r.tdp_set_w, 0) + ' W', tag: 'cap', tdp: r.tdp_set_w, fps: r.fps,
    eff: r.fps_per_w, p99: r.p99, p999: r.p999, hitch: r.hitch_pct
  }));
  $('#proofTbl').querySelector('tbody').innerHTML = rows.map(r => (
    '<tr><td class="name"><span class="tag ' + r.tag + '">' + esc(r.tag === 'base' ? 'base' : r.tag === 'perf' ? 'agent' : 'ladder') + '</span> ' + esc(r.name) + '</td>' +
    '<td>' + fmt(r.tdp, 0) + '</td><td>' + fmt(r.fps, 1) + '</td><td>' + fmt(r.eff, 1) + '</td>' +
    '<td>' + trimf(r.p99) + '</td><td>' + trimf(r.p999) + '</td><td>' + fmt(r.hitch, 1) + '</td></tr>'
  )).join('');

  /* method + provenance */
  const src = p.sources || [];
  $('#proofMethod').innerHTML = '<b>Method.</b> ' + esc(cp.scene || '') + ' ' + esc(d4.scene || '') +
    ' Measurements were taken on ' + esc((dev.label || 'a reference device')) + ' (' + esc(dev.gpu || '') + ') running ' + esc(dev.os || '') + '. ' +
    'They are honest captures of that build, not marketing claims — ' +
    ((p.excluded || []).length ? 'excluded runs: ' + p.excluded.map(e => esc(e.title)).join(', ') + '.' : 'no runs were excluded.');
  $('#proofSrc').innerHTML = '<b>Provenance.</b> Generated ' + esc(p.generated || '') + ' by <code>tools/build_proof.py</code>. ' +
    'Inputs: ' + src.map(s => '<code>' + esc(s.file) + '</code> (' + esc(s.sha256_16) + ')').join(', ') +
    '. Every number above is derived from those files.';

  if (S.snap) renderProofLive(null, null);
}

function renderProofLive(effNow, limitW) {
  const p = S.proof;
  if (!p) return;
  const t = S.snap ? teleFields(S.snap) : {};
  const fps = num(S.snap && S.snap.fps_now);
  const eff = effNow !== null && effNow !== undefined ? effNow : (fps !== null && t.power ? fps / t.power : null);
  const lim = num(limitW) || num(t.limit) || num(pick(appliedOf(S.snap), 'power_limit_w'));
  $('#proofLive').textContent = eff === null ? '—' : fmt(eff, 2) + ' fps/W';
  const ref = nearestSweep(lim);
  if (ref) {
    $('#proofLiveRef').textContent = fmt(ref.fps_per_w, 2) + ' fps/W @ ' + fmt(ref.tdp_set_w, 0) + ' W';
    const dd = deltaBits(eff, ref.fps_per_w, '');
    const el = $('#proofLiveDelta');
    el.innerHTML = '<span class="delta ' + dd.cls + '">' + dd.text + '</span>';
  } else {
    $('#proofLiveRef').textContent = lim === null ? 'no power limit' : 'no measured point near ' + fmt(lim, 0) + ' W';
    $('#proofLiveDelta').innerHTML = '<span class="delta flat">—</span>';
  }
}
