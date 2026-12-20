"""Linux FPS / throughput test harness.

Baseline vs agent-tuned A/B on a self-contained GPU workload, sampling real
sysfs telemetry (power, temp, utilisation). This is the Linux counterpart of
the Windows PresentMon/CS2 harness.

The workload is a fill-rate-bound fragment shader rendered offscreen via
moderngl (EGL) — no display required, so it runs in Gaming Mode over SSH too.
If moderngl is unavailable we fall back to timing ``vkcube`` (Vulkan) frames.
"""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Optional

from . import config
from .backend.gpu import drm_root, select_linux_backend

# Stable defaults — the Deck GPU hard-resets under much heavier shaders at low
# TDP, so keep the workload in a reliable envelope.
DEF_W, DEF_H = 1920, 1080
DEF_LOOPS = 1024
DEF_FRAMES = 180
DEF_WARMUP = 30


# ---------------------------------------------------------------------------
# Telemetry sampling
# ---------------------------------------------------------------------------
def _hwmon_dir() -> Optional[str]:
    for d in sorted(glob.glob(str(drm_root() / "card0" / "device" / "hwmon" / "hwmon*"))):
        if os.path.exists(os.path.join(d, "power1_average")):
            return d
    return None


def _read_int(path: str) -> Optional[int]:
    try:
        return int(Path(path).read_text().strip())
    except Exception:
        return None


class _Sampler:
    def __init__(self, period: float = 0.1):
        self.period = period
        self.pw: list[float] = []
        self.temp: list[float] = []
        self.util: list[float] = []
        self._stop = threading.Event()
        self._t: Optional[threading.Thread] = None
        self._hw = _hwmon_dir()

    def start(self) -> None:
        self._t = threading.Thread(target=self._loop, daemon=True)
        self._t.start()

    def _loop(self) -> None:
        busy = str(drm_root() / "card0" / "device" / "gpu_busy_percent")
        while not self._stop.is_set():
            if self._hw:
                p = _read_int(os.path.join(self._hw, "power1_average"))
                t = _read_int(os.path.join(self._hw, "temp1_input"))
                if p is not None:
                    self.pw.append(p / 1e6)
                if t is not None:
                    self.temp.append(t / 1000.0)
            u = _read_int(busy)
            if u is not None:
                self.util.append(float(u))
            self._stop.wait(self.period)

    def stop(self) -> dict[str, float]:
        self._stop.set()
        if self._t:
            self._t.join(timeout=1)
        avg = lambda xs: (sum(xs) / len(xs)) if xs else 0.0
        return {
            "power_w": round(avg(self.pw), 2),
            "temp_c": round(avg(self.temp), 1),
            "util_pct": round(avg(self.util), 1),
        }


# ---------------------------------------------------------------------------
# Workloads
# ---------------------------------------------------------------------------
def _run_moderngl(w: int, h: int, loops: int, frames: int, warmup: int) -> Optional[float]:
    """Return FPS for an offscreen GL fragment-shader workload, or None."""
    try:
        import moderngl  # type: ignore
    except Exception:
        return None
    try:
        import struct

        ctx = moderngl.create_standalone_context(backend="egl")
        tex = ctx.texture((w, h), 4)
        fbo = ctx.framebuffer(color_attachments=[tex])
        fbo.use()
        ctx.viewport = (0, 0, w, h)
        prog = ctx.program(
            vertex_shader="#version 330\nin vec2 in_vert;\nvoid main(){ gl_Position=vec4(in_vert,0.0,1.0); }",
            fragment_shader=(
                "#version 330\nout vec4 f_color;\nuniform float u_time;\n"
                "void main(){\n"
                f"  vec2 p = gl_FragCoord.xy / vec2(float({w}), float({h}));\n"
                "  vec3 c = vec3(p, 0.5);\n"
                f"  for (int i=0;i<{loops};i++){{\n"
                "    c = 0.5 + 0.5*sin(u_time + c.yzx*3.14159 + float(i)*0.13);\n"
                "    c += 0.015*cos(c.zxy*float(i+1));\n"
                "  }\n"
                "  f_color = vec4(c, 1.0);\n"
                "}\n"
            ),
        )
        vbo = ctx.buffer(struct.pack("6f", -1.0, -1.0, 3.0, -1.0, -1.0, 3.0))
        vao = ctx.simple_vertex_array(prog, vbo, "in_vert")
        for i in range(warmup):
            prog["u_time"].value = i * 0.01
            vao.render()
        ctx.finish()
        t0 = time.perf_counter()
        for i in range(frames):
            prog["u_time"].value = i * 0.01
            vao.render()
        ctx.finish()
        dt = time.perf_counter() - t0
        ctx.release()
        return frames / dt if dt else 0.0
    except Exception:
        return None


def _is_root() -> bool:
    return getattr(os, "geteuid", lambda: 1)() == 0


def _run_vkcube(frames: int, w: int, h: int) -> Optional[float]:
    exe = shutil.which("vkcube")
    if not exe:
        return None
    env = dict(os.environ)
    if _is_root():
        env.setdefault("XDG_RUNTIME_DIR", "/run/user/1000")
        env.setdefault("WAYLAND_DISPLAY", "gamescope-0")
    args = [exe, "--c", str(frames), "--present_mode", "1", "--width", str(w), "--height", str(h)]
    if _is_root():
        args = ["runuser", "-u", "deck", "--", "env",
                "XDG_RUNTIME_DIR=/run/user/1000", "WAYLAND_DISPLAY=gamescope-0"] + args
    try:
        t0 = time.perf_counter()
        subprocess.run(args, env=env, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=120)
        dt = time.perf_counter() - t0
        return frames / dt if dt else 0.0
    except Exception:
        return None


def _measure_pass(label: str, w: int, h: int, loops: int, frames: int, warmup: int) -> dict[str, Any]:
    s = _Sampler()
    s.start()
    fps = _run_moderngl(w, h, loops, frames, warmup)
    if fps is None:
        fps = _run_vkcube(frames, w, h)
    tel = s.stop()
    return {"label": label, "fps": round(fps, 1) if fps else 0.0, **tel}


# ---------------------------------------------------------------------------
# A/B driver
# ---------------------------------------------------------------------------
def run_fps_test(game: str = "shader", duration: float = 20.0, target_fps: Optional[int] = None,
                 start_quality: float = 1.0, elevate: bool = False, warmup: bool = False,
                 passes: int = 2, **kw) -> dict[str, Any]:
    g = select_linux_backend(0)
    frames = max(60, int(duration * (DEF_FRAMES / 6.0))) if duration else DEF_FRAMES
    frames = min(frames, 600)

    base = _measure_pass("baseline", DEF_W, DEF_H, DEF_LOOPS, frames, DEF_WARMUP)

    # "Agent" pass: apply an efficiency power cap if the backend exposes one.
    tuned = None
    applied = None
    if g.capabilities.get("power_limit"):
        rng = g.static.get("power_min_w"), g.static.get("power_max_w")
        cur = g.static.get("power_default_w") or 15.0
        target = round(max((rng[0] or 0) + 1.0, cur * 0.66), 1)
        res = g.set_power_limit(target)
        if res.get("ok"):
            applied = res.get("power_limit_w", target)
            time.sleep(2)
            tuned = _measure_pass(f"agent @{applied:g}W", DEF_W, DEF_H, DEF_LOOPS, frames, DEF_WARMUP)
            g.set_power_limit(cur)  # restore
    if tuned is None:
        tuned = base

    def pct(a, b):
        return round((b - a) / a * 100, 1) if a else 0.0

    comparison = {
        "game": game,
        "resolution": f"{DEF_W}x{DEF_H}",
        "baseline": base,
        "agent": tuned,
        "applied_power_limit_w": applied,
        "fps_delta_pct": pct(base["fps"], tuned["fps"]),
        "power_delta_pct": pct(base["power_w"], tuned["power_w"]),
        "temp_delta_c": round(tuned["temp_c"] - base["temp_c"], 1),
        "fps_per_w_baseline": round(base["fps"] / base["power_w"], 2) if base["power_w"] else 0.0,
        "fps_per_w_agent": round(tuned["fps"] / tuned["power_w"], 2) if tuned["power_w"] else 0.0,
    }

    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    report_file = config.RESULTS_DIR / f"fps_test_{int(time.time())}.json"
    try:
        report_file.write_text(json.dumps(comparison, indent=2), encoding="utf-8")
    except Exception:
        pass

    return {"comparison": comparison, "report_file": str(report_file)}
