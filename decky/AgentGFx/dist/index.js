// Agent GFx — Decky Loader plugin frontend (hand-written ESM, no build step).
// Loader injects globals: DFL (decky-frontend-lib) and SP_REACT (React).
const manifest = { name: "Agent GFx" };
const API_VERSION = 2;
const R = window.SP_REACT;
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

const fmt = (v, d = 1) => (v === null || v === undefined) ? "–" : Number(v).toFixed(d);
const MODES = [
  { id: "efficiency", label: "Battery", blurb: "Coolest & quietest" },
  { id: "balanced", label: "Balanced", blurb: "Recommended" },
  { id: "performance", label: "Performance", blurb: "Max FPS" },
];
const TDP_PRESETS = [4, 6, 8, 10, 12, 15, 20, 25];

function GfxIcon(props) {
  const I = (DFL.IconsModule || {});
  const C = I.Gamepad || I.Performance || I.Settings || I.SystemUpdate;
  return C ? R.createElement(C, { width: "1em", ...props }) : R.createElement("span", null, "⚡");
}

function Panel({ backend }) {
  const [st, setSt] = R.useState(null);
  const [busy, setBusy] = R.useState(false);
  const [bench, setBench] = R.useState(null);

  const refresh = () => backend.status().then(setSt).catch(() => {});
  R.useEffect(() => {
    refresh();
    const id = setInterval(refresh, 1500);
    return () => clearInterval(id);
  }, []);

  const Sec = DFL.PanelSection, Row = DFL.PanelSectionRow, Btn = DFL.ButtonItem;

  const doOptimize = async (mode) => {
    setBusy(true);
    const r = await backend.optimize(mode);
    const bits = [];
    if (r?.tdp_w) bits.push(`TDP ${r.tdp_w} W`);
    if (r?.unlocked_fps_cap) bits.push("FPS cap unlocked");
    if (r?.game) bits.push(r.game);
    toaster.toast({
      title: "Agent GFx · " + (r?.mode || mode),
      body: r?.ok ? (bits.join(" · ") || r.desc) : `Failed: ${r?.error}`,
    });
    setBusy(false); refresh();
  };

  const doFpsCap = async (fps) => {
    setBusy(true);
    const r = await backend.setFpsCap(fps);
    toaster.toast({ title: "Agent GFx", body: r?.ok
      ? (fps ? `FPS cap ${fps} applied · ${r.game}` : `FPS cap off · ${r.game}`)
      : `Failed: ${r?.error}` });
    setBusy(false); refresh();
  };

  const game = st?.game;
  const maxW = st?.tdp_max_w || 25;

  return R.createElement(R.Fragment, null,
    R.createElement(Sec, { title: "Live telemetry" },
      R.createElement(Row, null, R.createElement("div", { style: { fontWeight: "600" } },
        st ? st.name : "Detecting GPU…")),
      R.createElement(Row, null, R.createElement("div", null,
        `Temp ${fmt(st?.temp_c)}°C    Power ${fmt(st?.power_w, 2)} W    Util ${fmt(st?.util_pct, 0)}%`)),
      R.createElement(Row, null, R.createElement("div", { style: { color: "#67707b" } },
        `VRAM ${st?.vram_used_mb ?? "–"} / ${st?.vram_total_mb ?? "–"} MB  ·  TDP ${fmt(st?.tdp_w)} / ${fmt(st?.tdp_max_w)} W`)),
    ),

    R.createElement(Sec, { title: "Now playing" },
      R.createElement(Row, null, R.createElement("div", { style: game ? { fontWeight: "600" } : { color: "#67707b" } },
        game ? `${game.name}${game.adapter ? "  ·  auto-tunable" : ""}` : "No game detected")),
      game && game.has_profile && R.createElement(Row, null, R.createElement(Btn, {
        disabled: busy,
        onClick: async () => {
          setBusy(true);
          const r = await backend.applyProfile();
          toaster.toast({ title: "Agent GFx", body: r?.ok ? `Re-applied profile to ${r.game}` : `Failed: ${r?.error}` });
          setBusy(false); refresh();
        }
      }, "Re-apply saved profile")),
    ),

    R.createElement(Sec, { title: "One-tap optimize" },
      R.createElement(Row, null, R.createElement("div", { style: { display: "flex", gap: "6px", flexWrap: "wrap" } },
        MODES.map((m) => R.createElement(Btn, {
          key: m.id, disabled: busy || !(st?.caps?.power_limit),
          onClick: () => doOptimize(m.id),
        }, m.label)))),
      R.createElement(Row, null, R.createElement("div", { style: { color: "#67707b" } },
        "Sets an efficient TDP" + (game?.adapter ? " and unlocks the game's FPS cap" : "") + " in one tap.")),
    ),

    R.createElement(Sec, { title: "Power (TDP)" },
      R.createElement(Row, null, R.createElement("div", { style: { display: "flex", gap: "6px", flexWrap: "wrap" } },
        TDP_PRESETS.filter((p) => p <= maxW).map((p) => R.createElement(Btn, {
          key: p, disabled: busy || !(st?.caps?.power_limit),
          onClick: async () => {
            setBusy(true);
            const r = await backend.setTdp(p);
            toaster.toast({ title: "Agent GFx", body: r?.ok ? `TDP ${p} W applied` : `Failed: ${r?.error}` });
            setBusy(false); refresh();
          }
        }, `${p}W`)))),
    ),

    R.createElement(Sec, { title: "FPS cap" },
      R.createElement(Row, null, R.createElement("div", { style: { display: "flex", gap: "6px", flexWrap: "wrap" } },
        [30, 40, 60].map((f) => R.createElement(Btn, {
          key: f, disabled: busy || !(game && game.adapter),
          onClick: () => doFpsCap(f),
        }, `${f} fps`)),
        R.createElement(Btn, { key: "off", disabled: busy || !(game && game.adapter), onClick: () => doFpsCap(0) }, "Off"))),
      R.createElement(Row, null, R.createElement("div", { style: { color: "#67707b" } },
        game ? (game.adapter
          ? `Caps the frame rate to smooth the frametime tail — less stutter, cooler runs. Current: ${game.fps_cap ? game.fps_cap + " fps" : "off"}.`
          : "No frame-cap profile for this title yet.")
          : "Launch a game first.")),
    ),

    R.createElement(Sec, { title: "FPS benchmark" },
      R.createElement(Row, null, R.createElement(Btn, {
        disabled: busy,
        onClick: async () => {
          setBusy(true); setBench(null);
          toaster.toast({ title: "Agent GFx", body: "Running FPS test…", duration: 3000 });
          const r = await backend.bench();
          setBench(r); setBusy(false);
        }
      }, busy ? "Running…" : "Run FPS test (baseline vs tuned)")),
      bench && bench.ok && R.createElement(Row, null, R.createElement("div", null,
        `baseline ${bench.baseline_fps} fps / ${bench.baseline_power}W  →  tuned ${bench.agent_fps} fps / ${bench.agent_power}W`,
        R.createElement("div", { style: { color: "#57cbde", fontWeight: "600" } }, bench.fps_per_w_gain))),
      bench && !bench.ok && R.createElement(Row, null, R.createElement("div", { style: { color: "#ff6b6b" } },
        `Bench error: ${bench.error}`)),
    ),
  );
}

const index = DFL.definePlugin(() => {
  const backend = new Backend();
  return {
    title: R.createElement("div", { className: DFL.staticClasses.Title }, "Agent GFx"),
    content: R.createElement(Panel, { backend }),
    icon: R.createElement(GfxIcon, null),
  };
});

export { index as default };
