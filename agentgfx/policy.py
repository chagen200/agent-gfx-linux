"""LLM Supervisor - tiny local model that proposes GPU control strategy."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import time
from dataclasses import dataclass
from typing import Any, Optional

log = logging.getLogger("agentgfx.linux.policy")


@dataclass
class Decision:
    mode: str = "balanced"          # max_fps | balanced | cool | quiet
    target_fps: int = 144
    render_scale: float = 1.0
    shader_quality: float = 1.0
    post_passes: int = 1
    vsync: bool = False
    power_limit_w: Optional[float] = None
    gpu_offset_mhz: int = 0
    mem_offset_mhz: int = 0
    fan_pct: Optional[float] = None
    lock_min_mhz: Optional[int] = None
    lock_max_mhz: Optional[int] = None
    reason: str = "init"

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "target_fps": self.target_fps,
            "render_scale": self.render_scale,
            "shader_quality": self.shader_quality,
            "post_passes": self.post_passes,
            "vsync": self.vsync,
            "power_limit_w": self.power_limit_w,
            "gpu_offset_mhz": self.gpu_offset_mhz,
            "mem_offset_mhz": self.mem_offset_mhz,
            "fan_pct": self.fan_pct,
            "lock_min_mhz": self.lock_min_mhz,
            "lock_max_mhz": self.lock_max_mhz,
            "reason": self.reason,
        }


class OllamaSupervisor:
    """Tiny local LLM that proposes GPU control decisions."""

    def __init__(self, model: str = "gpu-sentinel:latest"):
        self.model = model
        self._resolved: Optional[str] = None

    def resolve(self, force: bool = False) -> Optional[str]:
        if self._resolved and not force:
            return self._resolved
        try:
            result = subprocess.run(
                ["ollama", "list"], capture_output=True, text=True, timeout=10
            )
            for line in result.stdout.splitlines():
                if line.startswith(self.model.split(":")[0]):
                    self._resolved = self.model
                    return self._resolved
        except Exception:
            pass
        return None

    def available(self) -> bool:
        return self.resolve() is not None

    def status(self) -> dict:
        return {"model": self.model, "resolved": self._resolved, "available": self.available()}

    def _build_prompt(self, state: dict) -> str:
        """Build compact prompt for the supervisor."""
        t = state
        return (
            f"GPU: {t.get('gpu_name', 'unknown')} | "
            f"Temp: {t.get('temp_c', '?')}°C (target {t.get('temp_target_c', 72)}°C) | "
            f"Power: {t.get('power_w', '?')}W (limit {t.get('power_limit_w', '?')}W) | "
            f"Util: {t.get('gpu_util_pct', '?')}% | Fan: {t.get('fan_pct', '?')}% | "
            f"FPS: {t.get('fps_now', '?')}/{t.get('fps_target', '?')} | "
            f"Throttle: {', '.join(t.get('throttle_reasons', ['none']))}\n"
            f"Current: mode={t.get('current', {}).get('mode')}, "
            f"scale={t.get('current', {}).get('render_scale')}, "
            f"qual={t.get('current', {}).get('shader_quality')}, "
            f"post={t.get('current', {}).get('post_passes')}\n"
            "Reply with ONE JSON object only. Keys: mode (max_fps|balanced|cool|quiet), "
            "target_fps, render_scale (0.4-1.0), shader_quality (0.1-1.0), post_passes (0-2), "
            "vsync (bool), power_limit_w, gpu_offset_mhz, mem_offset_mhz, fan_pct. "
            "Reason briefly."
        )

    def decide(self, state: dict) -> Decision:
        if not self.available():
            return self._rule_based(state)

        prompt = self._build_prompt(state)
        try:
            result = subprocess.run(
                ["ollama", "run", self.model, prompt],
                capture_output=True, text=True, timeout=15
            )
            if result.returncode != 0:
                log.warning("Ollama run failed: %s", result.stderr)
                return self._rule_based(state)

            # Parse JSON from output
            for line in result.stdout.splitlines():
                line = line.strip()
                if line.startswith("{"):
                    try:
                        data = json.loads(line)
                        return Decision(
                            mode=data.get("mode", "balanced"),
                            target_fps=data.get("target_fps", 144),
                            render_scale=max(0.4, min(1.0, float(data.get("render_scale", 1.0)))),
                            shader_quality=max(0.1, min(1.0, float(data.get("shader_quality", 1.0)))),
                            post_passes=max(0, min(2, int(data.get("post_passes", 1)))),
                            vsync=bool(data.get("vsync", False)),
                            power_limit_w=data.get("power_limit_w"),
                            gpu_offset_mhz=int(data.get("gpu_offset_mhz", 0)),
                            mem_offset_mhz=int(data.get("mem_offset_mhz", 0)),
                            fan_pct=data.get("fan_pct"),
                            reason=data.get("reason", "llm"),
                        )
                    except Exception:
                        continue
        except subprocess.TimeoutExpired:
            log.warning("Ollama timeout")
        except Exception as exc:
            log.warning("Ollama error: %s", exc)

        return self._rule_based(state)

    def _rule_based(self, state: dict) -> Decision:
        """Deterministic fallback when LLM unavailable."""
        t = state
        def num(key, default):
            v = t.get(key)
            return default if v is None else v
        temp = num("temp_c", 0)
        power = num("power_w", 0)
        power_limit = num("power_limit_w", 170)
        util = num("gpu_util_pct", 0)
        fps = num("fps_now", 0)
        target = num("fps_target", 144)
        throttle = t.get("throttle_reasons", [])

        # Temperature-based mode
        if temp >= 82:
            mode = "cool"
        elif temp >= 75:
            mode = "balanced"
        elif temp <= 55 and util < 50:
            mode = "quiet"
        else:
            mode = "max_fps"

        # Power limit if throttling on power
        pl = None
        if "sw_power_cap" in throttle or power >= power_limit * 0.95:
            pl = round(power_limit * 0.9)
        elif temp < 65 and util < 40:
            pl = round(power_limit * 0.8)

        # Frame cap
        fps_cap = target
        if fps > target * 1.2:
            fps_cap = target

        return Decision(
            mode=mode,
            target_fps=fps_cap,
            render_scale=1.0 if mode == "max_fps" else 0.9,
            shader_quality=1.0 if mode != "quiet" else 0.7,
            post_passes=1 if mode != "quiet" else 0,
            vsync=False,
            power_limit_w=pl,
            reason="rule",
        )