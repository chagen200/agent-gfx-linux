<p align="center">
  <img src="https://raw.githubusercontent.com/chagen200/agent-gfx-linux/master/assets/banner.svg" alt="Agent GFx" width="100%"/>
</p>

<p align="center">
  <a href="https://github.com/chagen200/agent-gfx-linux/releases">
    <img src="https://img.shields.io/github/v/release/chagen200/agent-gfx-linux?include_prereleases&label=latest&style=for-the-badge&logo=github" alt="Latest Release"/>
  </a>
  <a href="https://github.com/chagen200/agent-gfx-linux/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/chagen200/agent-gfx-linux/ci.yml?style=for-the-badge&logo=githubactions" alt="CI Status"/>
  </a>
  <a href="https://github.com/chagen200/agent-gfx-linux/blob/master/LICENSE">
    <img src="https://img.shields.io/github/license/chagen200/agent-gfx-linux?style=for-the-badge" alt="License"/>
  </a>
  <br/>
  <a href="https://python.org">
    <img src="https://img.shields.io/badge/python-3.11%2B-blue?style=flat-square&logo=python" alt="Python 3.11+"/>
  </a>
  <a href="https://ollama.com">
    <img src="https://img.shields.io/badge/llm-ollama%20local-green?style=flat-square&logo=ollama" alt="Ollama Local"/>
  </a>
  <a href="https://nvidia.com">
    <img src="https://img.shields.io/badge/GPU-NVIDIA%20%7C%20AMD%20%7C%20Intel-76b900?style=flat-square&logo=nvidia" alt="Multi-GPU"/>
  </a>
  <a href="https://steamdeck.com">
    <img src="https://img.shields.io/badge/Steam%20Deck-Ready-00adee?style=flat-square&logo=steam" alt="Steam Deck"/>
  </a>
  <a href="https://linux.org">
    <img src="https://img.shields.io/badge/OS-Linux-fcc624?style=flat-square&logo=linux" alt="Linux"/>
  </a>
</p>

<h1 align="center">Agent GFx</h1>

<p align="center"><strong>Local AI GPU Autopilot for Steam Deck, ROG Ally, Legion Go, and Linux handhelds.</strong></p>

<p align="center">
  <em>Agent GFx watches your GPU (NVIDIA, AMD, Intel) and tunes workloads in real-time to raise FPS, cut power, and reduce micro-stutters — all from a tiny local LLM running on your device.</em>
</p>

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| **Multi-GPU Support** | NVIDIA (NVML), AMD (amdgpu/rocm-smi), Intel (i915/intel_gpu_top) |
| **One-Click Optimize** | Auto-detects GPU, applies tuned preset, runs quick A/B bench, shows FPS/power/temp delta |
| **Fan Curve Editor** | Drag points in dashboard, presets (Quiet/Balanced/Performance), applies via hwmon |
| **Prometheus Metrics** | `/metrics` endpoint for Grafana/Prometheus scraping |
| **Game Profiles** | 10 built-in (CS2, Valorant, Cyberpunk, Elden Ring, RDR2, Warzone, Apex, OW2, Minecraft, Destiny 2) + auto-detect |
| **Launch Hook** | `agentgfx hook cs2` launches game with profile applied |
| **VRAM Auto-Tune** | Binary search for max stable memory offset |
| **Stress Test** | Controlled MangoHud workload with safety limits |
| **Scheduler** | Time-based policies (Work/Gaming/Night) with override |
| **Systemd/Polkit** | Auto-start, passwordless GPU control for `video` group |
| **AppIndicator Tray** | Ubuntu/GNOME/KDE system tray with menus |

---

## 📊 Measured on real hardware

Cyberpunk 2077 built-in benchmark scene, **Steam Deck LCD in Gaming Mode**, same scene each run, MangoHud
frame data. TDP set via the APU's `power1_cap` (the same rail Agent GFx drives); the frame-cap run
uses the plugin's own **FPS cap** control (set/clear, exposed in the Quick Access Menu).

| Preset | TDP cap | Avg FPS | Draw | FPS/W | p99 frametime | Hitches / 1000 |
|--------|--------:|--------:|-----:|------:|--------------:|---------------:|
| Stock | 15 W | 42.3 | 14.2 W | 2.99 | 1.59× | 16 |
| **Efficiency** | 9.9 W | 32.4 | **8.7 W** | **3.74** | 1.48× | 9 |
| Performance | 26.1 W | 43.4 | 13.7 W | 3.16 | 1.57× | 19 |
| Stock + 30 fps cap | 15 W | 30.0 | 13.5 W | 2.22 | **1.23×** | **1** |

**Efficiency preset: +25% frames-per-watt** — 76.6% of the frames for 61% of the power.
**Performance preset buys +2.7% FPS (within noise)** — on the Deck the APU is not power-starved; raw FPS
plateaus at ≥15 W, so uncapping there only spends battery and heat. The **FPS cap cuts hitches 16× → 1 per
1000 frames** and pulls the p99 tail from 1.59× → 1.23× median. Full writeup + repro: [`docs/benchmarks/`](docs/benchmarks/cyberpunk-2077-steamdeck.md).

---

## 🚀 Quick Start

```bash
# Install dependencies (Arch/SteamOS)
sudo pacman -S python pynvml psutil prometheus-client pillow cairosvg
sudo pacman -S mangohud rocm-smi intel-gpu-tools  # GPU tools
sudo pacman -S polkit systemd  # system integration

# Install Agent GFx
pip install agent-gfx

# Run Linux setup (polkit, systemd, autostart)
agentgfx linux-setup

# Start tray app
agentgfx tray --open
```

Or run from source:
```bash
git clone https://github.com/chagen200/agent-gfx-linux
cd agent-gfx-linux
pip install -e ".[gui,gpu]"
agentgfx tray --open
```

---

## 🎮 Commands

```bash
agentgfx doctor          # Show GPU, capabilities, supervisor status
agentgfx optimize        # One-click auto-tune (5s baseline + 5s agent)
agentgfx stress --duration 60   # Stability validation
agentgfx memtune         # VRAM offset auto-tune
agentgfx profiles --list # Show 10 built-in game profiles
agentgfx hook cs2        # Launch CS2 with optimal profile
agentgfx gpus            # Enumerate all GPUs + Optimus detection
agentgfx schedule add --name "Gaming" --start 18:00 --end 23:00 --mode max_fps
agentgfx linux-setup     # Install polkit, systemd, autostart
agentgfx tray --open     # System tray (AppIndicator)
agentgfx serve           # Web dashboard on :8972
```

---

## 🖥️ Dashboard

Open `http://localhost:8972` (or `http://<deck-ip>:8972` from another device) for:
- Live telemetry charts (FPS, temp, power, util)
- **One-Click Optimize** card with GPU detection badge
- **Fan Curve** visual editor (drag points, presets)
- Agent controls (mode, target FPS, render scale, shader quality)
- Game profiles CRUD
- Prometheus `/metrics` endpoint

---

## 🎮 Steam Deck / Handheld Notes

- **SteamOS (Arch-based)**: Use `pacman` for system deps, `pip install --user` for Python deps
- **Desktop Mode**: Run `agentgfx tray` from terminal or add to autostart
- **GameMode**: Works alongside `gamemoded` for CPU governor
- **MangoHud**: Required for FPS capture (`sudo pacman -S mangohud`)
- **TDP Control**: Use `ryzenadj` or `nvidia-smi` power limits via agent

---

## 🕹️ Steam Deck — one-tap in Gaming Mode (Decky)

Agent GFx ships a **[Decky Loader](https://decky.xyz)** plugin: live telemetry, TDP
presets, a real **FPS cap** control (30 / 40 / 60 / off) and an FPS test live right
in the Quick Access Menu (the **⋯** button) — no terminal, no Desktop Mode.

**Install — one tap (Custom Store):**
1. Install Decky Loader (Decky Installer, run once from Desktop Mode).
2. Decky → **⚙ Settings → Custom Store** → paste this URL and add it:

   ```
   https://raw.githubusercontent.com/chagen200/agent-gfx-linux/master/decky/store/plugins.json
   ```
3. Open the **Store** tab → search **Agent GFx** → **Install**.
4. Press **⋯** in any game → **Agent GFx**.

**Install — from ZIP (offline / pinned version):**
1. Download `AgentGFx-decky.zip` from the [latest release](https://github.com/chagen200/agent-gfx-linux/releases/latest).
2. Decky → **⚙ Settings → Developer → Install Plugin from ZIP** → pick the zip.

Tap **Optimize** for one-tap efficiency tuning, tap a TDP preset for manual control,
set the **FPS cap** (30 / 40 / 60 / off) or run the built-in **FPS test**. Built on
generic `amdgpu` sysfs (not Deck-only paths), so the same controls target other
modern AMD handhelds such as ROG Ally and Legion Go.

> Keep the zip and the store manifest in sync: `python tools/build_decky_zip.py`
> rebuilds `decky/AgentGFx-decky.zip` and rewrites `decky/store/plugins.json` with the
> matching sha256 (`--check` exits non-zero if they ever drift).

---

## 🏗️ Architecture

```
agentgfx/
├── agent.py           # Main control loop + LLM supervisor
├── backend/gpu.py     # NVIDIA/AMD/Intel Linux backends (NVML, amdgpu, i915)
├── optimizer.py       # GPU presets + quick A/B benchmark
├── policy.py          # Tiny local LLM (Ollama) decision engine
├── scheduler.py       # Time-based policy switching
├── server.py          # FastAPI + Prometheus /metrics
├── ui/tray.py         # AppIndicator3 system tray
├── system/linux_integration.py  # polkit, systemd, autostart
├── cs2.py             # Steam/CS2 launch configs
├── presentmon.py      # MangoHud FPS capture
├── shaderforge.py     # SDL2/OpenGL GPU workload
└── cli.py             # Command-line interface
```

---

## 🤖 Local LLM Supervisor

Uses **Ollama** with a tiny quantized model (~1.5B params):
```bash
ollama pull nemotron-3-nano:4b
ollama create gpu-sentinel -f Modelfile
```
Falls back to deterministic rule-based logic if Ollama unavailable.

---

## 📦 Install Options

| Method | Command |
|--------|---------|
| **AppImage** (recommended) | <a href="https://github.com/chagen200/agent-gfx-linux/releases/latest/download/AgentGFx-Linux-x86_64.AppImage">Download AppImage</a> → `chmod +x` → run |
| **pip (source)** | `pip install -e ".[gui,gpu]"` |
| **pip (PyPI)** | `pip install agent-gfx` *(coming soon)* |

---

## 🗺️ Roadmap

- [ ] **AppImage/Flatpak** on Flathub
- [ ] **Undervolt curve optimizer** (AMD/NVIDIA/Intel Linux interfaces)
- [ ] **Memory offset auto-tune** (binary search VRAM stability)
- [ ] **Per-game auto-detect** (background systemd watcher)
- [ ] **Multi-GPU** (iGPU + dGPU, Optimus/MUX, external monitor detection)
- [x] **Steam Deck UI integration** (Decky plugin — Gaming Mode Quick Access Menu)
- [x] **In-QAM FPS cap control** (set 30 / 40 / 60 fps or off, per game)
- [ ] **Flatpak** on Flathub

---

## 🤝 Contributing

Issues and PRs welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

---

## 📄 License

MIT — see [LICENSE](LICENSE).

---

<p align="center">
  <sub>Agent GFx v0.2.9 • <a href="https://github.com/chagen200/agent-gfx-linux">github.com/chagen200/agent-gfx-linux</a> • By <a href="https://github.com/chagen200">chagen200</a> • Windows version: <a href="https://github.com/chagen200/agent-gfx">agent-gfx</a></sub>
</p>