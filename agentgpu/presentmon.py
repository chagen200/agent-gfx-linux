"""MangoHud / PresentMon equivalent for Linux FPS capture."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger("agentrtx.linux.presentmon")


def available() -> bool:
    """Check if MangoHud is available."""
    try:
        result = subprocess.run(["mangohud", "--version"], capture_output=True)
        return result.returncode == 0
    except Exception:
        return False


def capture(duration: float = 20.0, process: str = "cs2") -> dict[str, Any]:
    """Capture FPS data using MangoHud.

    MangoHud outputs JSON to a log file. We start it, wait, then parse.
    """
    if not available():
        return {"ok": False, "error": "MangoHud not installed"}

    log_file = Path("/tmp") / f"mangohud_{process}_{int(time.time())}.log"

    env = os.environ.copy()
    env["MANGOHUD"] = "1"
    env["MANGOHUD_CONFIGFILE"] = "/dev/null"  # Use defaults
    env["MANGOHUD_OUTPUT_FOLDER"] = str(log_file.parent)

    # This is a simplified approach - real implementation would inject MangoHud
    # into the running process via LD_PRELOAD or launch the game with it.
    # For now, return a placeholder.

    try:
        # Start a background capture
        # Note: Real implementation needs to attach to existing process
        # or launch the game with MANGOHUD=1
        cmd = ["mangohud", "--log-file", str(log_file), "--gpu-stats", "--dram", "--fps"]
        proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        time.sleep(duration)
        proc.terminate()
        proc.wait(timeout=5)

        # Parse log file
        frames = []
        if log_file.exists():
            for line in log_file.read_text().splitlines():
                try:
                    data = json.loads(line)
                    if "fps" in data:
                        frames.append(data["fps"])
                except Exception:
                    pass
        log_file.unlink(missing_ok=True)

        if not frames:
            return {"ok": False, "error": "no frames captured"}

        return {
            "ok": True,
            "frames": frames,
            "avg_fps": sum(frames) / len(frames),
            "min_fps": min(frames),
            "max_fps": max(frames),
            "1pct_low": sorted(frames)[max(0, len(frames) // 100)],
            "duration": duration,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# For compatibility with Windows API
def live_capture(process: str = "cs2") -> dict:
    """Start a live capture session (returns handle for polling)."""
    return {"ok": False, "error": "live capture not implemented on Linux yet"}