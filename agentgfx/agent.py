"""Linux agent - main control loop with local LLM supervisor."""
from __future__ import annotations

import logging
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Any, Optional

from . import config
from .backend.gpu import LinuxGpuBackend, select_linux_backend
from .policy import OllamaSupervisor, Decision
from .settings import settings

log = logging.getLogger("agentgfx.linux.agent")


@dataclass
class Telemetry:
    ts: float
    vendor: str
    gpu_name: str = "unknown"
    driver: str = ""
    temp_c: Optional[float] = None
    temp_slowdown_c: Optional[float] = None
    temp_max_c: Optional[float] = None
    fan_pct: Optional[float] = None
    fan_rpm: Optional[float] = None
    power_w: Optional[float] = None
    power_limit_w: Optional[float] = None
    enforced_power_limit_w: Optional[float] = None
    power_min_w: Optional[float] = None
    power_max_w: Optional[float] = None
    sm_clock_mhz: Optional[float] = None
    sm_max_mhz: Optional[float] = None
    mem_clock_mhz: Optional[float] = None
    mem_max_mhz: Optional[float] = None
    gpu_util_pct: Optional[float] = None
    mem_util_pct: Optional[float] = None
    vram_used_mb: Optional[float] = None
    vram_total_mb: Optional[float] = None
    pstate: Optional[str] = None
    throttle_reasons: list[str] = None


class WearAccumulator:
    """Simple wear tracking for SSD/GPU."""
    def __init__(self):
        self.thermal_cycles = 0
        self.max_temp_c = 0.0
        self.power_cycles = 0
        self._last_temp = None

    def add(self, temp_c: float, power_w: float):
        if self._last_temp is not None and abs(temp_c - self._last_temp) > 15:
            self.thermal_cycles += 1
        self.max_temp_c = max(self.max_temp_c, temp_c)
        self._last_temp = temp_c


class Sentinel:
    """Main agent controller."""

    def __init__(self, gpu_index: int = 0, allow_power: Optional[bool] = None,
                 model: Optional[str] = None, refresh_hz: Optional[int] = None,
                 autostart: bool = True):
        self.gpu: LinuxGpuBackend = select_linux_backend(gpu_index)
        self.refresh_hz = refresh_hz or config.DEFAULT_REFRESH_HZ

        if allow_power is None:
            allow_power = self.gpu.capabilities.get("power_limit", False)
        self.allow_power = bool(allow_power) and self.gpu.capabilities.get("power_limit", False)
        self.allow_fan = self.gpu.capabilities.get("fan_control", False)
        self.allow_clocks = self.gpu.capabilities.get("clock_lock", False)

        # Load advanced mode from settings
        self.advanced = bool(settings.get("advanced", False))
        # Benchmark state (surfaced by GET /api/bench); None until a run starts
        self.bench: Optional[dict] = None

        self.user_target_fps = self.refresh_hz
        self.supervisor = OllamaSupervisor(model or config.SUPERVISOR_MODEL)

        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._llm_event = threading.Event()
        self._threads: list[threading.Thread] = []

        self.telemetry: deque = deque(maxlen=6000)
        self.events: deque = deque(maxlen=600)
        self.wear = WearAccumulator()

        self.decision = Decision(target_fps=self.refresh_hz, mode="balanced", reason="boot")
        self.applied = {
            "render_scale": 1.0, "shader_quality": 1.0, "post_passes": 1,
            "vsync": False, "fps_cap": 0,
        }
        self.fps_now: Optional[float] = None
        self.fps_delivered: Optional[float] = None
        self.enabled = bool(settings.get("agent_enabled", True))
        self.last_llm_ts = 0.0
        self.last_llm_latency = 0.0
        self.llm_calls = 0
        self.llm_failures = 0
        self._llm_pending = False
        self._last_apply_ts = 0.0

        name = self.gpu.static.get("gpu_name") or "unknown GPU"
        self.log("boot", f"{config.APP_NAME} watching {name} "
                         f"@ {self.refresh_hz} Hz; power control={'on' if self.allow_power else 'off'}")
        if autostart:
            self.start()

    def log(self, kind: str, message: str) -> None:
        ev = {"ts": time.time(), "kind": kind, "message": message}
        with self._lock:
            self.events.append(ev)
        log.info("[%s] %s", kind, message)

    def start(self) -> None:
        if self._threads:
            return
        self._stop.clear()
        for target, name in ((self._telemetry_loop, "telemetry"),
                             (self._supervisor_loop, "supervisor"),
                             (self._control_loop, "control")):
            t = threading.Thread(target=target, name=name, daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self) -> None:
        self._stop.set()
        for t in self._threads:
            t.join(timeout=3)
        self._threads.clear()
        self.gpu.close()

    def set_enabled(self, on: bool) -> None:
        self.enabled = bool(on)
        settings.update(agent_enabled=self.enabled)
        self.log("agent", f"agent control {'ENABLED' if on else 'DISABLED'}")
        if on:
            self.last_llm_ts = 0.0
            self._llm_event.set()

    def set_advanced(self, on: bool, acknowledged: bool = False) -> dict:
        if on and not acknowledged:
            return {"ok": False, "advanced": self.advanced,
                    "needs_acknowledgement": True, "warning": config.ADVANCED_WARNING}
        self.advanced = bool(on)
        settings.update(advanced=self.advanced)
        self.log("advanced", f"advanced mode {'ENABLED' if on else 'disabled'}")
        return {"ok": True, "advanced": self.advanced, "warning": config.ADVANCED_WARNING}

    def set_manual(self, **kw) -> dict:
        with self._lock:
            d = self.decision
            for k in ("mode",):
                if k in kw and kw[k]:
                    setattr(d, k, kw[k])
            if kw.get("target_fps"):
                d.target_fps = int(kw["target_fps"])
            if kw.get("render_scale"):
                d.render_scale = float(kw["render_scale"])
            if kw.get("shader_quality"):
                d.shader_quality = float(kw["shader_quality"])
            if "post_passes" in kw and kw["post_passes"] is not None:
                d.post_passes = int(kw["post_passes"])
            if "vsync" in kw and kw["vsync"] is not None:
                d.vsync = bool(kw["vsync"])
            d.reason = "manual"
            return d.to_dict()

    def snapshot(self, history_s: int = 120) -> dict:
        cutoff = time.time() - history_s
        recent = [t for t in self.telemetry if t.ts >= cutoff]
        return {
            "telemetry": [t.__dict__ for t in recent],
            "events": list(self.events)[-50:],
            "decision": self.decision.to_dict(),
            "applied": self.applied,
            "enabled": self.enabled,
            "advanced": self.advanced,
            "fps_now": self.fps_now,
            "gpu_static": self.gpu.static,
            "capabilities": self.gpu.capabilities,
        }

    # -----------------------------------------------------------------------
    # Internal loops
    # -----------------------------------------------------------------------
    def _telemetry_loop(self) -> None:
        while not self._stop.is_set():
            try:
                tel = self.gpu.telemetry()
                tel.ts = time.time()
                tel.vendor = self.gpu.kind
                tel.fps = self.fps_now
                with self._lock:
                    self.telemetry.append(tel)
                    self.wear.add(tel.temp_c or 0, tel.power_w or 0)
                self._apply_control(tel)
            except Exception as exc:
                log.debug("Telemetry error: %s", exc)
            self._stop.wait(config.SAMPLE_INTERVAL_S)

    def _supervisor_loop(self) -> None:
        while not self._stop.is_set():
            if not self.enabled:
                self._stop.wait(1.0)
                continue

            if self._llm_pending:
                self._llm_event.wait(config.AGENT_INTERVAL_S)
                continue

            now = time.time()
            if now - self.last_llm_ts < config.AGENT_INTERVAL_S:
                self._llm_event.wait(config.AGENT_INTERVAL_S - (now - self.last_llm_ts))
                continue

            self._llm_pending = True
            self._llm_event.clear()
            try:
                self._call_supervisor()
            finally:
                self._llm_pending = False
                self._llm_event.set()

    def _call_supervisor(self) -> None:
        if not self.telemetry:
            return
        recent = list(self.telemetry)[-10:]
        t = recent[-1]

        state = {
            "display_hz": self.refresh_hz,
            "fps_now": self.fps_now,
            "fps_target": self.user_target_fps,
            "frametime_p99_ms": 0,
            "gpu_util_pct": t.gpu_util_pct,
            "temp_c": t.temp_c,
            "temp_target_c": config.TEMP_TARGET_C,
            "power_w": t.power_w,
            "power_limit_w": t.power_limit_w,
            "fan_pct": t.fan_pct,
            "sm_clock_mhz": t.sm_clock_mhz,
            "throttle_reasons": t.throttle_reasons or [],
            "current": self.applied,
        }

        t0 = time.time()
        try:
            decision = self.supervisor.decide(state)
            self.last_llm_latency = time.time() - t0
            self.last_llm_ts = time.time()
            self.llm_calls += 1
            with self._lock:
                self.decision = decision
        except Exception as exc:
            self.llm_failures += 1
            log.warning("Supervisor failed: %s", exc)

    def _control_loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._apply_control(None)
            except Exception as exc:
                log.debug("Control loop error: %s", exc)
            self._stop.wait(config.FAST_CONTROL_INTERVAL_S)

    def _apply_control(self, tel: Optional[Telemetry]) -> None:
        with self._lock:
            d = self.decision
            actions = {}

            # Frame cap
            if d.target_fps and d.target_fps != self.applied.get("fps_cap"):
                actions["fps_cap"] = d.target_fps

            # Render scale
            if d.render_scale != self.applied.get("render_scale"):
                actions["render_scale"] = d.render_scale

            # Shader quality
            if d.shader_quality != self.applied.get("shader_quality"):
                actions["shader_quality"] = d.shader_quality

            # Post passes
            if d.post_passes != self.applied.get("post_passes"):
                actions["post_passes"] = d.post_passes

            # VSync
            if d.vsync != self.applied.get("vsync"):
                actions["vsync"] = d.vsync

            self.applied.update(actions)

            # GPU-level tweaks (advanced only)
            if self.advanced and (self.allow_power or self.allow_fan or self.allow_clocks):
                self.gpu.apply_tweaks(
                    power_limit_w=d.power_limit_w if self.allow_power else None,
                    fan_pct=d.fan_pct if self.allow_fan else None,
                    gpu_offset_mhz=d.gpu_offset_mhz if self.allow_clocks else None,
                    mem_offset_mhz=d.mem_offset_mhz if self.allow_clocks else None,
                    lock_min_mhz=d.lock_min_mhz if self.allow_clocks else None,
                    lock_max_mhz=d.lock_max_mhz if self.allow_clocks else None,
                )

    def start_shader(self, duration: float = 0.0, window: bool = False,
                     quality: float = 1.0, scale: float = 1.0,
                     post_passes: int = 1, fps_cap: int = 0) -> dict:
        # Linux: use shaderforge with SDL2/OpenGL
        from .shaderforge import run_shaderforge
        return run_shaderforge(duration, window, quality, scale, post_passes, fps_cap)

    def stop_shader(self) -> dict:
        from .shaderforge import stop_shaderforge
        return stop_shaderforge()

    # ------------------------------------------------------------------
    # Benchmark: walk a quality ladder and record what each step is worth.
    # Runs in the server's bench thread; progress is published on self.bench
    # so GET /api/bench can stream it to the UI.
    # ------------------------------------------------------------------
    BENCH_LADDER = (
        (1.00, 1.00, 1),
        (0.90, 0.90, 1),
        (0.80, 0.70, 0),
        (0.70, 0.55, 0),
        (0.60, 0.45, 0),
    )

    def _sample_window(self, seconds: float) -> dict:
        """Average the live counters over `seconds` and report the step."""
        import statistics

        fps, pwr, tmp, util = [], [], [], []
        t0 = time.time()
        while time.time() - t0 < seconds:
            if self.fps_now is not None:
                fps.append(float(self.fps_now))
            if self.telemetry:
                t = self.telemetry[-1]
                for bucket, val in ((pwr, t.power_w), (tmp, t.temp_c), (util, t.gpu_util_pct)):
                    if val is not None:
                        bucket.append(float(val))
            time.sleep(0.25)

        mean = lambda v: statistics.fmean(v) if v else None  # noqa: E731
        med = statistics.median(fps) if fps else None
        hitch = (sum(1 for f in fps if f < med * 0.8) / len(fps) * 100.0) if med else None
        fps_avg, pwr_avg = mean(fps), mean(pwr)
        return {
            "fps": fps_avg,
            "power_w": pwr_avg,
            "fps_per_w": (fps_avg / pwr_avg) if (fps_avg and pwr_avg) else None,
            "temp_c": mean(tmp),
            "util_pct": mean(util),
            "hitch_pct": hitch,
            "samples": len(fps),
        }

    def run_comparison(self, duration: float = 20.0, start_quality: float = 1.0,
                       target_fps: Optional[int] = None) -> dict:
        ladder = [r for r in self.BENCH_LADDER if r[1] <= start_quality + 1e-6] or [self.BENCH_LADDER[0]]
        started = time.time()
        self.bench = {"running": True, "started": started, "duration": duration,
                      "steps": [], "index": 0, "total": len(ladder)}
        prev = self.decision.to_dict()
        prev_enabled = self.enabled
        steps: list = []
        log.info("bench: %d steps x %.1fs", len(ladder), duration)
        try:
            self.set_enabled(False)
            cap = target_fps or prev.get("target_fps") or 60
            for i, (scale, qual, post) in enumerate(ladder):
                self.set_manual(render_scale=scale, shader_quality=qual, post_passes=post,
                                target_fps=cap, vsync=False)
                self.log("bench", f"step {i + 1}/{len(ladder)}: scale {scale:.2f}, quality {qual:.2f}")
                time.sleep(min(2.0, max(0.5, duration * 0.12)))
                st = self._sample_window(duration)
                st.update({"quality": qual, "scale": scale, "post": post, "index": i})
                steps.append(st)
                self.bench["steps"] = steps
                self.bench["index"] = i + 1
            best = max(steps, key=lambda s: s["fps_per_w"] or 0) if steps else None
            self.bench = {"running": False, "started": started, "finished": time.time(),
                          "duration": duration, "steps": steps, "best": best,
                          "result": {"steps": steps, "best": best}}
            self.log("bench", "done: best " + (
                f"{best['fps']:.1f} fps at {best['quality']:.2f} quality" if best and best.get("fps") else "no samples"))
            return self.bench
        finally:
            try:
                self.set_manual(**{k: prev[k] for k in
                                   ("mode", "target_fps", "render_scale", "shader_quality", "post_passes", "vsync")
                                   if prev.get(k) is not None})
                with self._lock:
                    self.decision.reason = prev.get("reason") or "restored"
            except Exception as exc:  # never leave the agent in a manual state
                log.warning("bench restore failed: %s", exc)
            self.set_enabled(prev_enabled)