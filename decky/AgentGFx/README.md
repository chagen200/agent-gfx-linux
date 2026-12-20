# Agent GFx — Decky Loader plugin

GPU autopilot in the Steam Deck **Gaming Mode** Quick Access Menu (··· button):
live telemetry + TDP presets + an on-device FPS benchmark (baseline vs tuned).

## Install

Copy the `AgentGFx/` folder into the Decky plugins directory and reload:

```bash
cp -r AgentGFx /home/deck/homebrew/plugins/
sudo systemctl restart plugin_loader
```

Or zip the `AgentGFx/` folder and use **Decky → Settings → Developer → Install
from zip**.

## What it does

- **Live telemetry** — temp, GPU power, utilisation, VRAM (APU-aware: vram+gtt),
  current/max TDP. Polls `get_status()` every 1.5 s from `/sys/class/drm/card0`.
- **Power (TDP)** — one-tap presets (4/6/8/10/12/15 W) written straight to
  `power1_cap` (runs as root via Decky, so no sudo/polkit needed).
- **FPS benchmark** — runs the Agent GFx `test` harness (`baseline` vs `agent`
  power cap) and shows the fps + fps/W delta.

## Backend API (`main.py`)

| method | args | returns |
|---|---|---|
| `get_status` | — | telemetry snapshot |
| `set_tdp` | `watts: number` | `{ok, tdp_w}` |
| `run_bench` | — | `{ok, baseline_fps, agent_fps, fps_per_w_gain, ...}` |

Self-contained: the backend is pure sysfs (no Python deps). `run_bench` shells
out to the app venv at `/home/deck/agent-gfx-linux/.venv`.

Frontend (`dist/index.js`) is hand-written ESM — no Node build step required.
