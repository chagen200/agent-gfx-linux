"""CS2 / Steam integration for Linux."""
from __future__ import annotations

import glob
import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger("agentgfx.linux.cs2")

# Default Steam paths on Linux
DEFAULT_STEAM_PATHS = [
    Path.home() / ".steam" / "steam",
    Path.home() / ".local" / "share" / "Steam",
    Path("/mnt") / "steam",
    Path("/media") / os.environ.get("USER", "") / "Steam",
]

CS2_APPID = "730"
CS2_EXE_NAME = "cs2"


def _steam_roots() -> list[Path]:
    """Candidate Steam roots across the invoking user + all /home/* users.

    When run as root (pkexec/ssh) Path.home() is /root, so the real user's
    library would never be found — enumerate every home instead.
    """
    homes: list[Path] = []
    for env in ("HOME",):
        h = os.environ.get(env)
        if h:
            homes.append(Path(h))
    for u in (os.environ.get("SUDO_USER"), os.environ.get("USER")):
        if u and u != "root":
            homes.append(Path("/home") / u)
    for h in glob.glob("/home/*"):
        homes.append(Path(h))
    roots: list[Path] = []
    for h in homes:
        roots.append(h / ".steam" / "steam")
        roots.append(h / ".local" / "share" / "Steam")
    seen, uniq = set(), []
    for r in roots:
        if str(r) not in seen:
            seen.add(str(r))
            uniq.append(r)
    return uniq


def find_steam() -> Optional[Path]:
    for p in _steam_roots():
        if (p / "steamapps").exists():
            return p
    # Try steam command
    try:
        result = subprocess.run(["steam", "--version"], capture_output=True, text=True)
        if result.returncode == 0:
            return Path.home() / ".steam" / "steam"
    except Exception:
        pass
    return None


def find_cs2() -> dict[str, Any]:
    steam = find_steam()
    if not steam:
        return {"installed": False, "error": "Steam not found"}

    # Check common CS2 install locations
    cs2_paths = [
        steam / "steamapps" / "common" / "Counter-Strike Global Offensive" / "game" / "bin" / "linuxsteamrt64" / CS2_EXE_NAME,
        steam / "steamapps" / "common" / "Counter-Strike Global Offensive" / "game" / "bin" / "linux64" / CS2_EXE_NAME,
    ]

    for exe in cs2_paths:
        if exe.exists():
            return {
                "installed": True,
                "exe": str(exe),
                "install_dir": str(exe.parent.parent.parent),
                "cfg_dir": str(exe.parent.parent.parent / "game" / "csgo" / "cfg"),
            }

    return {"installed": False, "error": "CS2 not found in Steam library"}


def is_running() -> bool:
    try:
        result = subprocess.run(["pgrep", "-f", "cs2"], capture_output=True)
        return result.returncode == 0
    except Exception:
        return False


def launch(profile: str = "balanced", map_name: Optional[str] = None,
           width: int = 1920, height: int = 1080, refresh: int = 144) -> dict:
    info = find_cs2()
    if not info.get("installed"):
        return {"ok": False, "error": info.get("error", "CS2 not found")}

    exe = info["exe"]
    cfg_dir = info["cfg_dir"]

    # Write launch config
    launch_cfg = Path(cfg_dir) / "agentgfx_launch.cfg"
    launch_opts = [
        f"-w {width}",
        f"-h {height}",
        f"-refresh {refresh}",
        "-novid",
        "-high",
        "-nojoy",
    ]
    if map_name:
        launch_opts.append(f"+map {map_name}")

    try:
        launch_cfg.write_text(" ".join(launch_opts))
    except Exception as exc:
        return {"ok": False, "error": f"failed to write launch config: {exc}"}

    # Launch via Steam
    steam_cmd = ["steam", f"steam://rungameid/{CS2_APPID}"]
    try:
        subprocess.Popen(steam_cmd, start_new_session=True)
        return {"ok": True, "launched": True, "profile": profile}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def kill() -> dict:
    try:
        subprocess.run(["pkill", "-f", "cs2"], capture_output=True)
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# Launch config profiles for CS2
PROFILES = {
    "max_fps": {
        "fps_max": 0,
        "cl_showfps": 1,
        "mat_queue_mode": 2,
        "r_dynamic": 0,
    },
    "balanced": {
        "fps_max": 144,
        "cl_showfps": 1,
        "mat_queue_mode": 2,
    },
    "cool": {
        "fps_max": 60,
        "cl_showfps": 1,
        "mat_queue_mode": 2,
        "r_dynamic": 0,
    },
    "quiet": {
        "fps_max": 60,
        "cl_showfps": 0,
        "mat_queue_mode": 2,
    },
}


def write_live(profile: str, target_fps: int = 0) -> dict:
    """Write live config that CS2 reads on next map change."""
    info = find_cs2()
    if not info.get("installed"):
        return {"ok": False, "error": "CS2 not found"}

    cfg_dir = info["cfg_dir"]
    live_cfg = Path(cfg_dir) / "agentgfx_live.cfg"

    opts = []
    if profile in PROFILES:
        for k, v in PROFILES[profile].items():
            opts.append(f"{k} {v}")
    if target_fps > 0:
        opts.append(f"fps_max {target_fps}")

    try:
        live_cfg.write_text(" ".join(opts))
        return {"ok": True, "path": str(live_cfg), "key": "kp_end"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}