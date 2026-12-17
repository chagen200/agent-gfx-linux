# Contributing to Agent RTx Linux

Thank you for your interest in contributing to the Linux port!

## 🤝 Ways to Contribute

- **Bug reports** — Steam Deck, ROG Ally, Legion Go issues welcome
- **Feature requests** — Handheld-specific features (TDP control, SteamOS integration)
- **Code contributions** — GPU backend improvements, AppImage/AppImage optimization
- **GPU presets** — Add presets for mobile GPUs (RTX 4050/4060/4070 mobile, RX 7600M, Arc A770M)
- **Game profiles** — Linux-native games, Proton/Wine titles
- **Documentation** — Steam Deck setup guides, handheld-specific tips

## 🛠️ Development Setup

```bash
# 1. Fork & clone
git clone https://github.com/YOUR_USERNAME/agent-rtx-linux
cd agent-rtx-linux

# 2. Create venv
python -m venv .venv
source .venv/bin/activate

# 3. Install dev dependencies
pip install -e ".[gui,gpu,dev]"

# 4. Run tests
pytest tests/ -v

# 5. Lint
ruff check agentrtx_linux/
mypy agentrtx_linux/ --ignore-missing-imports
```

## 🐧 Linux-Specific Guidelines

- **Backends**: Keep NVIDIA/AMD/Intel backends independent; no cross-imports
- **Sysfs paths**: Use `/sys/class/drm`, `/sys/class/hwmon` — never hardcode
- **Permissions**: Assume user in `video`/`render` groups; use polkit for privileged ops
- **Init systems**: Support systemd (primary) + OpenRC/runit fallbacks
- **Desktop entries**: Follow freedesktop.org spec for `.desktop` files
- **AppImage**: Keep binary size < 50 MB; bundle GTK/AppIndicator deps

## 🎮 Adding Mobile GPU Presets

Edit `agentrtx_linux/optimizer.py` — `PRESETS` dict:

```python
"rtx 4060 mobile": {
    "power_limit_w": 100,
    "gpu_offset_mhz": -100,
    "mem_offset_mhz": 0,
    "fan_curve": "balanced",
    "target_temp_c": 70,
    "mode": "balanced",
    "description": "RTX 4060 Mobile: 100W cap, -100MHz core",
},
```

## 🎯 Adding Linux Game Profiles

Edit `agentrtx_linux/game_profiles.py`:

```python
"game-linux.exe": GameProfile(
    exe_name="game-linux.exe",
    display_name="Game Title (Linux)",
    mode="balanced",
    target_fps=60,
    render_scale=0.9,
    shader_quality=0.95,
    post_passes=1,
    power_limit_w=80,
    window_title_contains=["game title"],
    process_names=["game", "game.x86_64"],
),
```

## 🧪 Testing on Handhelds

- **Steam Deck**: Test in Desktop Mode + GameMode
- **ROG Ally**: Test with Armoury Crate TDP profiles
- **Legion Go**: Test with Legion Space
- **Proton/Wine**: Verify profiles work for Windows games

## 📦 AppImage Building

```bash
# Local build
pip install -e ".[gui,gpu]"
pip install pyinstaller
pyinstaller --noconfirm --onefile --windowed \
  --add-data "agentrtx_linux/static:agentrtx_linux/static" \
  agentrtx_linux/__main__.py

# CI builds AppImage via linuxdeploy (see .github/workflows/ci.yml)
```

## 🐛 Bug Reports

Include:
- Device (Steam Deck LCD/OLED, ROG Ally Z1/Z1 Extreme, Legion Go, etc.)
- OS (SteamOS 3.x, Bazzite, ChimeraOS, Arch, Ubuntu, etc.)
- GPU (dGPU/iGPU model)
- Steps to reproduce
- `agentrtx_linux doctor` output
- Logs (`~/.cache/agentrtx/logs/app.log`)

## 💡 Feature Requests

Handheld-specific ideas welcome:
- SteamOS plugin / decky plugin
- TDP control integration (ryzenadj, nvidia-smi, intel-undervolt)
- SteamOS plugin for decky-loader
- Battery-aware scheduling
- External monitor detection

---

**Questions?** Open a [Discussion](https://github.com/chagen200/agent-rtx-linux/discussions).