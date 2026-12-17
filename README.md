# Agent RTx Linux

**Local AI GPU Autopilot for Steam Deck, ROG Ally, Legion Go, and Linux handhelds.**

Agent RTx watches your GPU (NVIDIA, AMD, Intel) and tunes workloads in real-time to raise FPS, cut power, and reduce micro-stutters — all from a tiny local LLM running on your device.

<p align="center">
  <img src="https://img.shields.io/badge/Linux-Steam%20Deck%20%7C%20ROG%20Ally%20%7C%20Legion%20Go-blue" />
  <img src="https://img.shields.io/badge/GPU-NVIDIA%20%7C%20AMD%20%7C%20Intel-green" />
  <img src="https://img.shields.io/badge/LLM-Ollama%20local-orange" />
  <img src="https://img.shields.io/badge/License-MIT-yellow" />
</p>

---

## Features

| Feature | Description |
|---------|-------------|
| **Multi-GPU Support** | NVIDIA (NVML), AMD (amdgpu/rocm-smi), Intel (i915/intel_gpu_top) |
| **One-Click Optimize** | Auto-detects GPU, applies tuned preset, runs quick A/B bench, shows FPS/power/temp delta |
| **Fan Curve Editor** | Drag points in dashboard, presets (Quiet/Balanced/Performance), applies via hwmon |
| **Prometheus Metrics** | `/metrics` endpoint for Grafana/Prometheus scraping |
| **Game Profiles** | 10 built-in (CS2, Valorant, Cyberpunk, Elden Ring, RDR2, Warzone, Apex, OW2, Minecraft, Destiny 2) + auto-detect |
| **Launch Hook** | `agentrtx_linux hook cs2` launches game with profile applied |
| **VRAM Auto-Tune** | Binary search for max stable memory offset |
| **Stress Test** | Controlled MangoHud workload with safety limits |
| **Scheduler** | Time-based policies (Work/Gaming/Night) with override |
| **Systemd/Polkit** | Auto-start, passwordless GPU control for `video` group |
| **AppIndicator Tray** | Ubuntu/GNOME/KDE system tray with menus |

---

## Quick Start

```bash
# Install dependencies (Arch/SteamOS)
sudo pacman -S python pynvml psutil prometheus-client pillow cairosvg
sudo pacman -S mangohud rocm-smi intel-gpu-tools  # GPU tools
sudo pacman -S polkit systemd  # system integration

# Install Agent RTx
pip install agentrtx-linux

# Run Linux setup (polkit, systemd, autostart)
agentrtx_linux linux-setup

# Start tray app
agentrtx_linux tray --open
```

Or run from source:
```bash
git clone https://github.com/chagen200/agent-rtx-linux
cd agent-rtx-linux
pip install -e ".[gui,gpu]"
agentrtx_linux tray --open
```

---

## Commands

```bash
agentrtx_linux doctor          # Show GPU, capabilities, supervisor status
agentrtx_linux optimize        # One-click auto-tune (5s baseline + 5s agent)
agentrtx_linux stress --duration 60   # Stability validation
agentrtx_linux memtune         # VRAM offset auto-tune
agentrtx_linux profiles --list # Show 10 built-in game profiles
agentrtx_linux hook cs2        # Launch CS2 with optimal profile
agentrtx_linux gpus            # Enumerate all GPUs + Optimus detection
agentrtx_linux schedule add --name "Gaming" --start 18:00 --end 23:00 --mode max_fps
agentrtx_linux linux-setup     # Install polkit, systemd, autostart
agentrtx_linux tray --open     # System tray (AppIndicator)
agentrtx_linux serve           # Web dashboard on :8972
```

---

## Dashboard

Open `http://localhost:8972` (or `http://<deck-ip>:8972` from another device) for:
- Live telemetry charts (FPS, temp, power, util)
- **One-Click Optimize** card with GPU detection badge
- **Fan Curve** visual editor (drag points, presets)
- Agent controls (mode, target FPS, render scale, shader quality)
- Game profiles CRUD
- Prometheus `/metrics` endpoint

---

## Steam Deck / Handheld Notes

- **SteamOS (Arch-based)**: Use `pacman` for system deps, `pip install --user` for Python deps
- **Desktop Mode**: Run `agentrtx_linux tray` from terminal or add to autostart
- **GameMode**: Works alongside `gamemoded` for CPU governor
- **MangoHud**: Required for FPS capture (`sudo pacman -S mangohud`)
- **TDP Control**: Use `ryzenadj` or `nvidia-smi` power limits via agent

---

## Architecture

```
agentrtx_linux/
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

## Local LLM Supervisor

Uses **Ollama** with a tiny quantized model (~1.5B params):
```bash
ollama pull nemotron-3-nano:4b
ollama create gpu-sentinel -f Modelfile
```
Falls back to deterministic rule-based logic if Ollama unavailable.

---

## License

MIT — see [LICENSE](LICENSE).

---

## Contributing

Issues and PRs welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.