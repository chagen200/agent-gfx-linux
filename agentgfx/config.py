"""Linux configuration constants."""
from __future__ import annotations

APP_NAME = "Agent GFx"
APP_VERSION = "0.2.3"
APP_TAGLINE = "A tiny local AI agent that tunes your GPU live."

# Default self-update source
UPDATE_URL = "gh:chagen200/agent-gfx-linux"

# Default ports
DEFAULT_PORT = 8972
DEFAULT_HOST = "127.0.0.1"

# Icon variants
ICON_DEFAULT = "bottle"
ICON_NAMES = ["bottle", "capsule", "bolt", "tile"]

# Safe operating envelope — OUTER sanity rails only.
# Real limits are hardware-clamped at runtime (hwmon power1_cap_min/max,
# nvidia-smi --power-limit min/max), so these only stop a nonsense value.
# They must fit handhelds (Steam Deck 3-29W, ROG Ally / Legion Go 4-30W)
# AND desktops (250W+), so the floor cannot be a desktop figure.
POWER_FLOOR_W = 3.0
POWER_CEIL_W = 250.0
TEMP_TARGET_C = 72.0
TEMP_HARD_C = 82.0
TEMP_CRIT_C = 88.0

RENDER_SCALE_RANGE = (0.4, 1.0)
SHADER_QUALITY_RANGE = (0.10, 1.0)
POST_PASS_RANGE = (0, 2)
TARGET_FPS_RANGE = (30, 360)

# Clock offsets (conservative - undervolt only by default)
CLOCK_OFFSET_RANGE = (-500, 0)
MEM_OFFSET_RANGE = (-1000, 0)
FAN_RANGE = (0, 100)

# Safe-by-default envelope
SAFE_GPU_OFFSET_RANGE = (-500, 0)
SAFE_MEM_OFFSET_RANGE = (-1000, 0)
SAFE_FAN_MAX = 90
SAFE_POWER_FRACTION = 1.0

ADVANCED_WARNING = (
    "ADVANCED / OVERCLOCKING MODE. Enabling this lets Agent GFx push your GPU "
    "ABOVE factory settings (positive clock offsets, manual fan, higher power "
    "budget where the board allows). Overclocking or overvolting can cause "
    "instability, crashes, data loss, increased heat/wear, and may void your "
    "warranty. Proceed only if you understand and accept the risk. Safe-by-"
    "default autotuning (undervolt + power cap) needs none of this."
)

# Ollama supervisor
OLLAMA_HOST = "http://127.0.0.1:11434"
SUPERVISOR_MODEL = "gpu-sentinel:latest"
SUPERVISOR_BASE_MODEL = "nemotron-3-nano:4b"
SUPERVISOR_FALLBACK_MODELS = [
    "nemotron-3-nano:4b",
    "qwen2.5:1.5b",
    "qwen2.5:3b",
    "qwen2.5-coder:7b",
]
SUPERVISOR_NUM_CTX = 4096
SUPERVISOR_KEEP_ALIVE = "10m"
SUPERVISOR_TEMPERATURE = 0.15
SUPERVISOR_TIMEOUT_S = 20.0

# Control loop timing
SAMPLE_INTERVAL_S = 0.5
AGENT_INTERVAL_S = 6.0
FAST_CONTROL_INTERVAL_S = 0.5
HISTORY_SECONDS = 900

# Paths
import os
from pathlib import Path

def _config_root() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "agentgfx"

def _data_root() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "agentgfx"

def _cache_root() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "agentgfx"

CONFIG_DIR = _config_root()
DATA_DIR = _data_root()
CACHE_DIR = _cache_root()

RUNTIME_DIR = DATA_DIR / "runtime"
DOCS_DIR = DATA_DIR / "docs"
BENCHMARKS_DIR = DATA_DIR / "benchmarks"
RESULTS_DIR = BENCHMARKS_DIR / "results"
LOGS_DIR = RUNTIME_DIR / "logs"

for _d in (RUNTIME_DIR, DOCS_DIR, RESULTS_DIR, LOGS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

STATIC_DIR = Path(__file__).parent / "static"

SHADER_CONTROL = RUNTIME_DIR / "shader_control.json"
SHADER_STATS = RUNTIME_DIR / "shader_stats.json"
SHADER_SUMMARY = RUNTIME_DIR / "shader_summary.json"
CS2_LAUNCH_JSON = RUNTIME_DIR / "cs2_launch.json"

PRESENTMON_EXE = Path("/usr/bin/mangohud")  # Linux equivalent

DEFAULT_REFRESH_HZ = 120

def child_env() -> dict:
    env = dict(os.environ)
    env.setdefault("OLLAMA_HOST", "127.0.0.1:11434")
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env