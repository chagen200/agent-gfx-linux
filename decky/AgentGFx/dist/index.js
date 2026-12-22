// Agent GFx — Decky Loader plugin frontend (hand-written ESM, no build step).
// Loader injects globals: DFL (decky-frontend-lib) and SP_REACT (React).
const manifest = { name: "Agent GFx" };
const API_VERSION = 2;
const R = window.SP_REACT;
const h = R.createElement;
const internal = window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit;
if (!internal) throw new Error("[AgentGFx] Decky loader API not initialised");

let api;
try {
  api = internal.connect(API_VERSION, manifest.name);
} catch (e) {
  api = internal.connect(1, manifest.name);
}
const call = api.call;
const toaster = api.toaster;

class Backend {
  async status() { return await call("get_status"); }
  async setTdp(w) { return await call("set_tdp", w); }
  async optimize(mode) { return await call("optimize", mode); }
  async applyProfile() { return await call("apply_profile"); }
  async unlockFps() { return await call("unlock_fps"); }
  async setFpsCap(fps) { return await call("set_fps_cap", fps); }
  async bench() { return await call("run_bench"); }
}

/* ---------------- tokens ----------------
   Panel chrome stays neutral, the way the rest of the QAM does. The vendor
   colour is signal only: a rail, a chip, an active state, a line. Never a
   filled slab — on a Radeon that would read as an error banner, not a theme. */
const C = {
  text: "#e9eef4",
  dim: "#94a1af",
  mute: "#616e7c",
  hair: "rgba(255,255,255,.07)",
  hair2: "rgba(255,255,255,.11)",
  surf: "rgba(255,255,255,.038)",
  surf2: "rgba(255,255,255,.075)",
  good: "#5ad39b",
  warn: "#ffc04d",
  bad: "#ff6b6b",
  cyan: "#6fd9f7",
  util: "#c9d5e1",
};
/* Manufacturer colours, matched to the desktop app's palette table so the
   panel and the app read as one product: GeForce green, Radeon red, Arc blue,
   and Valve's Steam blue for the Deck's own APU (custom GPU / Van Gogh). */
const VEND = { nvidia: "#76b900", amd: "#e11d2a", intel: "#0b7fd4", steam: "#1a9fff", generic: "#38bdf8" };
const VNAME = { nvidia: "NVIDIA", amd: "AMD RADEON", intel: "INTEL ARC", steam: "STEAM DECK", generic: "GPU" };

const tint = (hex, a) => {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ""));
  if (!m) return "rgba(255,255,255," + a + ")";
  const n = parseInt(m[1], 16);
  return "rgba(" + ((n >> 16) & 255) + "," + ((n >> 8) & 255) + "," + (n & 255) + "," + a + ")";
};
const vendorOf = (name) => {
  const s = String(name || "").toLowerCase();
  if (/nvidia|geforce|quadro|\brtx\b|\bgtx\b/.test(s)) return "nvidia";
  if (/vangogh|sephiroth|jupiter|galileo|custom gpu|steam deck/.test(s)) return "steam";
  if (/amd|radeon|vega|navi/.test(s)) return "amd";
  if (/intel|iris|\barc\b|\bxe\b/.test(s)) return "intel";
  return "generic";
};
const fmt = (v, d) => (v === null || v === undefined || Number.isNaN(Number(v))) ? "–" : Number(v).toFixed(d === undefined ? 1 : d);

const CAP = { fontSize: "9.5px", letterSpacing: ".11em", textTransform: "uppercase", color: C.mute, fontWeight: "700" };
const NUM = { fontVariantNumeric: "tabular-nums", letterSpacing: "-.02em" };

/* ---------------- primitives ---------------- */
function Pad(props) {
  // Decky is a gamepad UI: browser :focus never fires, so paint our own ring.
  const F = DFL.Focusable;
  const [foc, setFoc] = R.useState(false);
  const accent = props.accent || VEND.generic;
  const style = Object.assign({
    borderRadius: "8px",
    outline: "none",
    boxShadow: foc ? "0 0 0 2px rgba(255,255,255,.92), 0 0 0 4px " + tint(accent, .35) : "none",
    transition: "box-shadow .1s ease",
  }, props.style || {});
  const on = props.disabled ? undefined : props.onClick;
  if (!F) return h("div", { onClick: on, style: style }, props.children);
  return h(F, {
    onActivate: on || (() => {}),
    onOKActionDescription: props.desc || undefined,
    onGamepadFocus: () => setFoc(true),
    onGamepadBlur: () => setFoc(false),
    onFocus: () => setFoc(true),
    onBlur: () => setFoc(false),
    style: style,
  }, props.children);
}

// A segmented control cell: neutral when idle, accent hairlines when active.
function Seg(props) {
  const on = !!props.on;
  const a = props.accent || VEND.generic;
  const dead = !!props.disabled;
  return h(Pad, { onClick: props.onClick, disabled: dead, accent: a, style: { minWidth: 0 } },
    h("div", {
      style: {
        position: "relative",
        height: props.height || "32px",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        gap: "1px",
        borderRadius: "8px",
        background: on ? tint(a, .13) : C.surf,
        border: "1px solid " + (on ? tint(a, .60) : C.hair),
        boxShadow: on ? "inset 0 0 16px " + tint(a, .09) + ", inset 0 1px 0 rgba(255,255,255,.06)" : "none",
        opacity: dead ? .42 : 1,
        transition: "background .12s, border-color .12s",
        overflow: "hidden",
      },
    },
      props.children));
}

function Sect(props) {
  return h("div", { style: { marginTop: "14px" } },
    h("div", { style: { display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: "8px", padding: "0 2px 6px" } },
      h("div", { style: Object.assign({}, CAP, { fontSize: "9px", letterSpacing: ".14em", color: C.dim }) }, props.title),
      h("div", { style: { flex: "1 1 auto", height: "1px", background: C.hair, margin: "0 2px", alignSelf: "center" } }),
      props.right ? h("div", { style: Object.assign({ fontSize: "10px", color: C.mute }, NUM) }, props.right) : null),
    props.children);
}

function Box(props) {
  return h("div", {
    style: Object.assign({
      background: C.surf,
      border: "1px solid " + C.hair,
      borderRadius: "10px",
      padding: props.pad || "10px",
      position: "relative",
      overflow: "hidden",
    }, props.style || {}),
  }, props.children);
}

// Trend: line-only sparkline, auto-scaled to the window's own range. The meter
// above it carries the absolute level; this only has to show shape, and a
// ceiling-scaled line of a stable sensor is just a flat rule.
function Trend(props) {
  const pts = (props.data || []).filter((v) => Number.isFinite(Number(v))).map(Number);
  const H = 14, TOP = 2, BOT = H - 3, W = 100;
  if (pts.length < 2) {
    return h("div", { style: { height: H + "px", display: "flex", alignItems: "center" } },
      h("div", { style: { height: "1px", width: "100%", background: "rgba(255,255,255,.06)" } }));
  }
  const lo = Math.min.apply(null, pts), hi = Math.max.apply(null, pts);
  const span = hi - lo;
  const flat = span < Math.max(0.4, Math.abs(hi) * 0.008);
  const step = (W - 4) / Math.max(1, pts.length - 1);
  const y = (v) => flat ? (TOP + BOT) / 2 : BOT - ((v - lo) / span) * (BOT - TOP);
  const line = pts.map((v, i) => (i * step).toFixed(1) + "," + y(v).toFixed(1)).join(" ");
  const lastY = y(pts[pts.length - 1]);
  return h("svg", { viewBox: "0 0 " + W + " " + H, preserveAspectRatio: "none",
      style: { width: "100%", height: H + "px", display: "block", overflow: "hidden" } },
    h("polyline", { points: line, fill: "none", stroke: props.color, strokeWidth: "1.3", opacity: ".95",
      strokeLinejoin: "round", strokeLinecap: "round", vectorEffect: "non-scaling-stroke" }),
    h("circle", { cx: (W - 3).toFixed(1), cy: lastY.toFixed(1), r: "1.3", fill: props.color }));
}

// Level against the real ceiling: 95 °C, TDP watts, 100 %.
function Meter(props) {
  const pctv = Math.max(0, Math.min(100, Number(props.pct) || 0));
  return h("div", { style: { position: "relative", height: "2px", borderRadius: "2px", background: "rgba(255,255,255,.06)", overflow: "hidden", marginTop: "7px" } },
    h("div", { style: { position: "absolute", left: 0, top: 0, bottom: 0, width: pctv.toFixed(1) + "%", borderRadius: "2px",
      background: props.color, opacity: ".72", boxShadow: "0 0 6px " + tint(props.color, .45),
      transition: "width .5s ease" } }));
}

function Stat(props) {
  return h("div", { style: { flex: "1 1 0", minWidth: 0, display: "flex", flexDirection: "column",
      padding: "1px 10px 0 " + (props.first ? "0" : "10px"),
      borderRight: props.last ? "none" : "1px solid rgba(255,255,255,.06)",
      paddingRight: props.last ? "0" : "10px", overflow: "hidden" } },
    h("div", { style: Object.assign({}, CAP, { fontSize: "8px", letterSpacing: ".13em", marginBottom: "4px" }) }, props.label),
    h("div", { style: Object.assign({ fontSize: "23px", fontWeight: "800", color: C.text, lineHeight: "1.02", letterSpacing: "-.02em" }, NUM) },
      props.value,
      h("span", { style: { fontSize: "9.5px", fontWeight: "600", color: C.mute, marginLeft: "2px", letterSpacing: "0" } }, props.unit)),
    h("div", { style: { margin: "8px 0 0" } }, h(Trend, { data: props.data, color: props.color })));
}

function Delta(props) {
  const v = Number(props.value);
  if (!Number.isFinite(v)) return null;
  const c = v >= 0 ? C.good : C.bad;
  return h("div", { style: Object.assign({ fontSize: "10px", fontWeight: "700", color: c,
    border: "1px solid " + tint(c, .38), background: tint(c, .10), borderRadius: "999px", padding: "1px 7px", flex: "0 0 auto" }, NUM) },
    (v >= 0 ? "+" : "") + v.toFixed(props.dp === undefined ? 1 : props.dp) + (props.suffix || "%"));
}

/* ---------------- proof bars ---------------- */
function ABChart(props) {
  const b = Number(props.base) || 0, a = Number(props.tuned) || 0;
  const hi = Math.max(1e-6, b, a);
  const bars = [{ k: "Stock", v: b, c: C.mute }, { k: "Tuned", v: a, c: props.accent }];
  return h("div", { style: { display: "flex", alignItems: "flex-end", gap: "12px", height: "72px", marginTop: "10px" } },
    bars.map((bar) => h("div", { key: bar.k, style: { flex: "1 1 0", minWidth: 0, height: "100%", display: "flex", flexDirection: "column", justifyContent: "flex-end" } },
      h("div", { style: Object.assign({ fontSize: "11px", fontWeight: "700", color: bar.c, marginBottom: "4px" }, NUM) },
        fmt(bar.v, 1), h("span", { style: { fontSize: "9px", color: C.mute, fontWeight: "600", marginLeft: "2px" } }, "fps")),
      h("div", { style: { height: Math.max(3, (bar.v / hi) * 46) + "px", borderRadius: "4px 4px 1px 1px",
        background: "linear-gradient(180deg," + bar.c + "," + tint(bar.c, .35) + ")" } }),
      h("div", { style: Object.assign({}, CAP, { fontSize: "8.5px", letterSpacing: ".09em", marginTop: "5px" }) }, bar.k))));
}

/* ---------------- panel ---------------- */
const MODES = [
  { id: "efficiency", label: "Battery", hint: "low W" },
  { id: "balanced", label: "Balanced", hint: "auto" },
  { id: "performance", label: "Perf", hint: "max fps" },
];
const TDP_PRESETS = [4, 5, 6, 8, 10, 12, 15, 20, 25, 30];

function Panel({ backend }) {
  const [st, setSt] = R.useState(null);
  const [busy, setBusy] = R.useState(false);
  const [bench, setBench] = R.useState(null);
  const [, setTick] = R.useState(0);
  const hist = R.useRef({ temp: [], power: [], util: [] });

  const refresh = () => backend.status().then((s) => {
    setSt(s);
    if (s) {
      const H = hist.current;
      const push = (k, v) => {
        const n = Number(v);
        if (Number.isFinite(n)) { H[k].push(n); if (H[k].length > 40) H[k].shift(); }
      };
      push("temp", s.temp_c); push("power", s.power_w); push("util", s.util_pct);
      setTick((n) => (n + 1) % 1000000);
    }
  }).catch(() => {});

  R.useEffect(() => {
    refresh();
    const id = setInterval(refresh, 1500);
    return () => clearInterval(id);
  }, []);

  const vendor = vendorOf(st && st.name);
  const ACC = VEND[vendor];
  const toast = (body, title) => toaster.toast({ title: title || "Agent GFx", body: body });

  const game = st && st.game;
  const maxW = Number((st && st.tdp_max_w) || 25);
  const canPower = !!(st && st.caps && st.caps.power_limit);
  const tdpNow = Number((st && st.tdp_w) || 0);
  const tempPct = Math.min(100, (100 * Number((st && st.temp_c) || 0)) / 95);
  const tempColor = tempPct > 82 ? C.bad : tempPct > 68 ? C.warn : C.good;

  const doOptimize = async (mode) => {
    setBusy(true);
    const r = await backend.optimize(mode);
    const bits = [];
    if (r && r.tdp_w) bits.push("TDP " + r.tdp_w + " W");
    if (r && r.unlocked_fps_cap) bits.push("cap unlocked");
    if (r && r.game) bits.push(r.game);
    toast(r && r.ok ? (bits.join(" · ") || r.desc) : "Failed: " + (r && r.error), "Agent GFx · " + ((r && r.mode) || mode));
    setBusy(false); refresh();
  };
  const doFpsCap = async (fps) => {
    setBusy(true);
    const r = await backend.setFpsCap(fps);
    toast(r && r.ok ? (fps ? "Cap " + fps + " fps · " + r.game : "Cap off · " + r.game) : "Failed: " + (r && r.error));
    setBusy(false); refresh();
  };
  const doTdp = async (w) => {
    setBusy(true);
    const r = await backend.setTdp(w);
    toast(r && r.ok ? "TDP " + w + " W applied" : "Failed: " + (r && r.error));
    setBusy(false); refresh();
  };
  const doProfile = async () => {
    setBusy(true);
    const r = await backend.applyProfile();
    toast(r && r.ok ? "Profile re-applied to " + r.game : "Failed: " + (r && r.error));
    setBusy(false); refresh();
  };
  const doBench = async () => {
    setBusy(true); setBench(null);
    toaster.toast({ title: "Agent GFx", body: "Running FPS test…", duration: 3000 });
    const r = await backend.bench();
    setBench(r); setBusy(false); refresh();
  };

  let gain = null, gainPct = null;
  if (bench && bench.ok) {
    const m = String(bench.fps_per_w_gain || "").match(/([\d.]+)\s*\S+\s*([\d.]+)/);
    if (m) {
      const a = Number(m[1]), b = Number(m[2]);
      gain = m[1] + " → " + m[2];
      if (a > 0) gainPct = ((b - a) / a) * 100;
    }
  }
  const fpsGainPct = (bench && bench.ok && Number(bench.baseline_fps) > 0)
    ? ((Number(bench.agent_fps) - Number(bench.baseline_fps)) / Number(bench.baseline_fps)) * 100
    : null;
  const vram = (st && st.vram_used_mb && st.vram_total_mb)
    ? (st.vram_used_mb / 1024).toFixed(1) + " / " + (st.vram_total_mb / 1024).toFixed(0) + " GB"
    : "–";

  /* --- hero: identity, three live stats, vendor rail --- */
  const hero = h(Box, { pad: "12px 12px 11px 15px" },
    h("div", { style: { position: "absolute", left: 0, top: 0, bottom: 0, width: "3px",
      background: "linear-gradient(180deg," + ACC + "," + tint(ACC, .18) + ")" } }),
    h("div", { style: { display: "flex", alignItems: "center", gap: "8px" } },
      h("div", { style: { minWidth: 0, flex: "1 1 auto" } },
        h("div", { style: { fontSize: "13px", fontWeight: "700", color: C.text, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", letterSpacing: "-.01em" } },
          (st && st.name) || "Detecting GPU…"),
        h("div", { style: Object.assign({ fontSize: "9.5px", color: C.mute, marginTop: "2px", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }, NUM) },
          st ? "TDP " + fmt(st.tdp_w, 0) + "/" + fmt(st.tdp_max_w, 0) + " W · VRAM " + vram : "reading sysfs…")),
      st ? h("div", { style: { display: "flex", alignItems: "center", gap: "5px", flex: "0 0 auto" } },
        h("div", { style: { width: "5px", height: "5px", borderRadius: "50%", background: ACC, boxShadow: "0 0 7px " + tint(ACC, .8) } }),
        h("div", { style: { fontSize: "8.5px", fontWeight: "800", letterSpacing: ".10em", color: C.mute } }, VNAME[vendor])) : null),
    h("div", { style: { display: "flex", gap: "0", marginTop: "12px" } },
      h(Stat, { label: "Temp", value: fmt(st && st.temp_c, 1), unit: "°C", pct: tempPct, data: hist.current.temp, max: 95, color: tempColor, first: true }),
      h(Stat, { label: "Power", value: fmt(st && st.power_w, 1), unit: "W", pct: (100 * Number((st && st.power_w) || 0)) / maxW, data: hist.current.power, max: maxW, color: C.cyan }),
      h(Stat, { label: "Util", value: fmt(st && st.util_pct, 0), unit: "%", pct: Number((st && st.util_pct) || 0), data: hist.current.util, max: 100, color: C.util, last: true })));

  /* --- now playing --- */
  const playing = h(Sect, { title: "Now playing", right: game && Number(game.fps_cap) ? "cap " + game.fps_cap + " fps" : null },
    h(Box, { pad: "9px 11px" },
      h("div", { style: { display: "flex", alignItems: "center", gap: "8px" } },
        h("div", { style: { minWidth: 0, flex: "1 1 auto" } },
          h("div", { style: { fontSize: "12.5px", fontWeight: "700", color: game ? C.text : C.mute, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" } },
            game ? game.name : "No game detected"),
          h("div", { style: { fontSize: "9.5px", color: C.mute, marginTop: "2px" } },
            game ? (game.adapter ? "Auto-tuned by adapter" : "No profile for this title") : "Start a game to unlock tuning")),
        game && game.has_profile
          ? h(Pad, { onClick: doProfile, disabled: busy, accent: ACC, desc: "Re-apply profile" },
            h("div", { style: { padding: "5px 10px", borderRadius: "999px", fontSize: "10.5px", fontWeight: "700",
              color: C.text, background: tint(ACC, .13), border: "1px solid " + tint(ACC, .45), whiteSpace: "nowrap" } }, "Re-apply"))
          : null)));

  /* --- optimize --- */
  const optimize = h(Sect, { title: "One-tap optimize", right: busy ? "working…" : null },
    h("div", { style: { display: "grid", gridTemplateColumns: "repeat(3, minmax(0,1fr))", gap: "6px" } },
      MODES.map((m) => h(Seg, { key: m.id, on: !!(game && game.mode === m.id), accent: ACC, disabled: busy || !canPower, onClick: () => doOptimize(m.id), height: "42px", desc: "Optimize for " + m.label },
        h("div", { style: { fontSize: "11.5px", fontWeight: "700", color: C.text, whiteSpace: "nowrap" } }, m.label),
        h("div", { style: { fontSize: "8.5px", color: C.mute, whiteSpace: "nowrap" } }, m.hint)))));

  /* --- power limit --- */
  const presets = TDP_PRESETS.filter((p) => p <= maxW);
  const tdpCols = presets.length <= 7 ? Math.max(1, presets.length) : 5;
  const power = h(Sect, { title: "Power limit", right: fmt(st && st.tdp_w, 0) + " W now" },
    h("div", { style: { display: "grid", gridTemplateColumns: "repeat(" + tdpCols + ", minmax(0,1fr))", gap: "5px" } },
      presets.map((p) => h(Seg, {
        key: p, on: Math.round(tdpNow) === p, accent: ACC, disabled: busy || !canPower, onClick: () => doTdp(p), height: "30px",
        desc: "Set " + p + " W",
      }, h("div", { style: Object.assign({ fontSize: "10.5px", fontWeight: "700", color: Math.round(tdpNow) === p ? C.text : C.dim }, NUM) }, p + " W")))));

  /* --- frame cap --- */
  const cap = h(Sect, { title: "Frame cap", right: game ? (Number(game.fps_cap) ? game.fps_cap + " fps" : "off") : null },
    h("div", { style: { display: "grid", gridTemplateColumns: "repeat(4, minmax(0,1fr))", gap: "6px" } },
      [30, 40, 60].map((f) => h(Seg, {
        key: f, on: !!(game && Number(game.fps_cap) === f), accent: ACC,
        disabled: busy || !(game && game.adapter), onClick: () => doFpsCap(f), height: "30px", desc: "Cap at " + f + " fps",
      }, h("div", { style: Object.assign({ fontSize: "11.5px", fontWeight: "700", color: C.dim }, NUM) }, f))),
      h(Seg, {
        on: !!(game && game.adapter && !Number(game.fps_cap)), accent: ACC,
        disabled: busy || !(game && game.adapter), onClick: () => doFpsCap(0), height: "30px", desc: "Remove frame cap",
      }, h("div", { style: { fontSize: "11px", fontWeight: "700", color: C.dim } }, "Off"))));

  /* --- proof --- */
  const proofBody = (bench && bench.ok)
    ? h(R.Fragment, null,
      h("div", { style: { display: "flex", alignItems: "flex-end", justifyContent: "space-between", gap: "8px" } },
        h("div", null,
          h("div", { style: CAP }, "FPS per watt"),
          h("div", { style: Object.assign({ fontSize: "21px", fontWeight: "700", color: C.text, marginTop: "2px" }, NUM) }, gain || "–")),
        h("div", { style: { display: "flex", flexDirection: "column", alignItems: "flex-end", gap: "3px" } },
          h(Delta, { value: gainPct })))
      , h(ABChart, { base: bench.baseline_fps, tuned: bench.agent_fps, accent: ACC }),
      h("div", { style: Object.assign({ display: "flex", justifyContent: "space-between", fontSize: "10px", color: C.mute, marginTop: "7px" }, NUM) },
        h("span", null, fmt(bench.baseline_power, 1) + " W → " + fmt(bench.agent_power, 1) + " W"),
        h("span", { style: { color: (fpsGainPct || 0) >= 0 ? C.good : C.bad, fontWeight: "700" } },
          fpsGainPct === null ? "" : (fpsGainPct >= 0 ? "+" : "") + fpsGainPct.toFixed(0) + "% fps")))
    : (bench && !bench.ok)
      ? h("div", { style: { color: C.bad, fontSize: "11.5px" } }, "Bench error: " + bench.error)
      : h("div", { style: { color: C.mute, fontSize: "11px", lineHeight: "1.45" } },
        "One controlled A/B pass on the running game. The graphs stream live in the desktop app.");

  const proof = h(Sect, { title: "Proof", right: "measured, not claimed" },
    h(Box, null,
      proofBody,
      h("div", { style: { marginTop: "10px" } },
        h(Pad, { onClick: doBench, disabled: busy, accent: ACC, desc: "Run A/B test" },
          h("div", { style: { padding: "9px 10px", borderRadius: "9px", textAlign: "center", fontSize: "11.5px", fontWeight: "800",
            letterSpacing: ".01em", color: "#fff", background: "linear-gradient(180deg," + tint(ACC, .36) + "," + tint(ACC, .18) + ")",
            border: "1px solid " + tint(ACC, .62),
            boxShadow: "inset 0 1px 0 rgba(255,255,255,.12), 0 2px 12px " + tint(ACC, .16) } },
            busy ? "Running…" : bench && bench.ok ? "Run again" : "Run FPS test")),
      h("div", { style: { fontSize: "8.5px", color: C.mute, letterSpacing: ".07em", fontWeight: "600", textAlign: "center", marginTop: "6px" } },
        "~20 S · STOCK VS TUNED · LOCAL ONLY"))));

  const footer = h("div", { style: { display: "flex", alignItems: "center", justifyContent: "space-between",
    marginTop: "14px", paddingTop: "9px", borderTop: "1px solid " + C.hair } },
    h("div", { style: { display: "flex", alignItems: "center", gap: "5px" } },
      h("div", { style: { width: "4px", height: "4px", borderRadius: "50%", background: st ? C.good : C.mute } }),
      h("div", { style: { fontSize: "8.5px", color: C.mute, letterSpacing: ".07em", fontWeight: "600" } }, "LOCAL ONLY · NOTHING LEAVES THE DECK")),
    h("div", { style: { fontSize: "8.5px", color: C.mute, letterSpacing: ".07em", fontWeight: "600" } }, "AGENT GFX"));

  const body = h("div", { className: "agfx-wrap", style: { paddingBottom: "6px" } },
    h(DFL.PanelSectionRow || "div", null, hero),
    playing, optimize, power, cap, proof, footer);

  const PS = DFL.PanelSection;
  return h(R.Fragment, null,
    h("style", null, ".agfx-wrap *{box-sizing:border-box}.agfx-wrap .DialogLabel{color:" + C.text + "}"),
    PS ? h(PS, null, body) : body);
}

const index = DFL.definePlugin(() => {
  const backend = new Backend();
  return {
    title: h("div", { className: DFL.staticClasses.Title }, "Agent GFx"),
    content: h(Panel, { backend }),
    icon: h((() => {
      const I = (DFL.IconsModule || {});
      return I.Gamepad || I.Performance || I.Settings || I.SystemUpdate || (() => h("span", null, "⚡"));
    })(), { width: "1em" }),
  };
});

export { index as default };
