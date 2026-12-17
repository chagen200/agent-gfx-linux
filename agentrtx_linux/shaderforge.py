"""Linux shader benchmark - SDL2/OpenGL workload for GPU load testing."""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Optional

log = logging.getLogger("agentrtx.linux.shaderforge")

_shader_proc: Optional[subprocess.Popen] = None
_shader_lock = threading.Lock()
_stats = {"frames": 0, "fps": 0.0, "duration": 0.0}


def _shaderforge_exe() -> Path:
    """Path to compiled shaderforge binary or Python script."""
    # Look for compiled binary first
    for base in [Path(__file__).parent.parent / "build", Path(__file__).parent]:
        exe = base / "shaderforge"
        if exe.exists():
            return exe
    # Fallback to Python module
    return Path(sys.executable)


def run_shaderforge(
    duration: float = 0.0,
    window: bool = False,
    quality: float = 1.0,
    scale: float = 1.0,
    post_passes: int = 1,
    fps_cap: int = 0,
) -> dict:
    """Start the shader benchmark workload."""
    global _shader_proc, _stats
    with _shader_lock:
        if _shader_proc and _shader_proc.poll() is None:
            return {"ok": False, "error": "shaderforge already running"}

        exe = _shaderforge_exe()
        if exe.suffix == "" or exe.name == "python":
            # Run as Python module
            cmd = [
                sys.executable, "-m", "agentrtx_linux.shaderforge",
                "--duration", str(duration),
                "--quality", str(quality),
                "--scale", str(scale),
                "--post-passes", str(post_passes),
            ]
            if window:
                cmd.append("--window")
            if fps_cap > 0:
                cmd.extend(["--fps-cap", str(fps_cap)])
        else:
            cmd = [
                str(exe),
                "--duration", str(duration),
                "--quality", str(quality),
                "--scale", str(scale),
                "--post-passes", str(post_passes),
            ]
            if window:
                cmd.append("--window")
            if fps_cap > 0:
                cmd.extend(["--fps-cap", str(fps_cap)])

        env = os.environ.copy()
        env["MESA_GL_VERSION_OVERRIDE"] = "4.5"  # Force modern GL on Mesa
        env["MESA_GLSL_VERSION_OVERRIDE"] = "450"

        try:
            _shader_proc = subprocess.Popen(cmd, env=env)
            _stats = {"frames": 0, "fps": 0.0, "duration": duration}
            log.info("Shaderforge started: %s", cmd)
            return {"ok": True, "pid": _shader_proc.pid}
        except Exception as exc:
            log.error("Failed to start shaderforge: %s", exc)
            return {"ok": False, "error": str(exc)}


def stop_shaderforge() -> dict:
    """Stop the shader benchmark."""
    global _shader_proc
    with _shader_lock:
        if _shader_proc and _shader_proc.poll() is None:
            _shader_proc.terminate()
            try:
                _shader_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                _shader_proc.kill()
                _shader_proc.wait()
            _shader_proc = None
            return {"ok": True}
        return {"ok": False, "error": "not running"}


def _shaderforge_running() -> bool:
    with _shader_lock:
        return _shader_proc is not None and _shader_proc.poll() is None


# ---------------------------------------------------------------------------
# CLI entry for running as module
# ---------------------------------------------------------------------------
def main():
    import argparse
    ap = argparse.ArgumentParser(description="Agent RTx ShaderForge - GPU workload")
    ap.add_argument("--duration", type=float, default=0.0)
    ap.add_argument("--quality", type=float, default=1.0)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--post-passes", type=int, default=1)
    ap.add_argument("--fps-cap", type=int, default=0)
    ap.add_argument("--window", action="store_true")
    args = ap.parse_args()

    # This is a placeholder - real implementation would use SDL2/PyOpenGL
    print(f"ShaderForge: quality={args.quality} scale={args.scale} post={args.post_passes}")
    print("Note: Full shader workload requires SDL2/PyOpenGL build")

    if args.duration > 0:
        time.sleep(args.duration)
    else:
        # Run until interrupted
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())