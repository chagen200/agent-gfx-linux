"""Linux GPU backends — NVML (NVIDIA), AMD (amdgpu/rocm), Intel (i915/sysfs).

Unified interface matching the Windows agentgfx.gpu.GpuBackend API.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger("agentgfx.linux.gpu")


def drm_root() -> Path:
    """Root of the DRM sysfs tree.

    Overridable via AGENTGFX_DRM_ROOT so the AMD/Intel sysfs paths can be
    exercised against a mock tree on a machine with no amdgpu device
    (CI, containers, and this repo's own tools/selftest_sysfs.py).
    """
    return Path(os.environ.get("AGENTGFX_DRM_ROOT", "/sys/class/drm"))


# ---------------------------------------------------------------------------
# Common data structures
# ---------------------------------------------------------------------------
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
    power_default_w: Optional[float] = None
    is_apu: bool = False
    fps: Optional[float] = None  # frames/s sampled with this reading


@dataclass
class StaticInfo:
    gpu_name: str
    driver: str
    vram_total_mb: Optional[float]
    power_min_w: Optional[float]
    power_max_w: Optional[float]
    power_default_w: Optional[float]
    fan_count: int


# ---------------------------------------------------------------------------
# Base backend
# ---------------------------------------------------------------------------
class LinuxGpuBackend:
    """Base class for Linux GPU backends."""

    kind: str = "unknown"  # nvidia, amd, intel

    def __init__(self, index: int = 0):
        self.index = index
        self._lock = threading.RLock()
        self._ok = False
        self._static: Optional[StaticInfo] = None
        self._capabilities: dict[str, bool] = {
            "telemetry": False,
            "power_limit": False,
            "fan_control": False,
            "clock_lock": False,
        }
        self._last_error: Optional[str] = None
        self._init()

    def _init(self) -> None:
        raise NotImplementedError

    @property
    def ok(self) -> bool:
        return self._ok

    @property
    def static(self) -> dict[str, Any]:
        if self._static:
            return {
                "gpu_name": self._static.gpu_name,
                "driver": self._static.driver,
                "vram_total_mb": self._static.vram_total_mb,
                "power_min_w": self._static.power_min_w,
                "power_max_w": self._static.power_max_w,
                "power_default_w": self._static.power_default_w,
                "fan_count": self._static.fan_count,
            }
        return {}

    @property
    def capabilities(self) -> dict[str, bool]:
        return dict(self._capabilities)

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error

    @property
    def vendor(self) -> str:
        return self.kind

    def telemetry(self) -> Telemetry:
        raise NotImplementedError

    def set_power_limit(self, watts: float) -> dict:
        return {"ok": False, "error": "unsupported"}

    def set_fan_speed(self, pct: float) -> dict:
        return {"ok": False, "error": "unsupported"}

    def reset_fan(self) -> dict:
        return {"ok": False, "error": "unsupported"}

    def lock_clocks(self, min_mhz: int, max_mhz: int) -> dict:
        return {"ok": False, "error": "unsupported"}

    def reset_clocks(self) -> dict:
        return {"ok": False, "error": "unsupported"}

    def set_clock_offset(self, clock_type: int, mhz: int) -> dict:
        return {"ok": False, "error": "unsupported"}

    def control_surface(self) -> list[dict]:
        caps = self.capabilities
        return [
            {"control": "frame_cap", "available": True, "needs_admin": False,
             "what": "Cap frames per second (removes wasted frames/heat)."},
            {"control": "render_scale", "available": True, "needs_admin": False,
             "what": "Internal render resolution of a supported workload."},
            {"control": "shader_quality", "available": True, "needs_admin": False,
             "what": "Fragment-shader / pipeline complexity of a supported workload."},
            {"control": "post_process", "available": True, "needs_admin": False,
             "what": "Number of post-processing passes (bloom/blur)."},
            {"control": "vsync", "available": True, "needs_admin": False,
             "what": "Present pacing / tearing trade-off."},
            {"control": "power_limit", "available": caps.get("power_limit", False),
             "needs_admin": True,
             "what": "Board power limit (W) - direct efficiency lever.",
             "range": [self.static.get("power_min_w"), self.static.get("power_max_w")],
             "current": self.static.get("power_default_w")},
            {"control": "fan_speed", "available": caps.get("fan_control", False),
             "needs_admin": True, "fans": self.static.get("fan_count", 0),
             "what": "Manual fan speed (thermal headroom vs noise/wear)."},
            {"control": "clock_lock", "available": caps.get("clock_lock", False),
             "needs_admin": True,
             "what": "Lock core clock range (stabilise/undervolt)."},
            {"control": "clock_offset", "available": caps.get("clock_lock", False),
             "needs_admin": True,
             "what": "GPU/memory clock offset (undervolt & memory tuning)."},
        ]

    def apply_tweaks(self, **kw) -> dict:
        out = {}
        if kw.get("power_limit_w") is not None:
            out["power_limit_w"] = self.set_power_limit(kw["power_limit_w"])
        if kw.get("fan_pct") is not None:
            out["fan_pct"] = self.set_fan_speed(kw["fan_pct"]) if kw["fan_pct"] > 0 else self.reset_fan()
        if kw.get("gpu_offset_mhz") is not None:
            out["gpu_offset"] = self.set_clock_offset(0, kw["gpu_offset_mhz"])
        if kw.get("mem_offset_mhz") is not None:
            out["mem_offset"] = self.set_clock_offset(2, kw["mem_offset_mhz"])
        if kw.get("lock_min_mhz") and kw.get("lock_max_mhz"):
            out["clock_lock"] = self.lock_clocks(kw["lock_min_mhz"], kw["lock_max_mhz"])
        return out

    def get_fan_curve(self) -> dict:
        return {"ok": False, "error": "unsupported on Linux (use hwmon/fancontrol)"}

    def set_fan_curve(self, points: list[list[int]]) -> dict:
        return {"ok": False, "error": "unsupported on Linux (use hwmon/fancontrol)"}

    def processes(self) -> list[dict]:
        return []

    def close(self) -> None:
        pass


# ---------------------------------------------------------------------------
# NVIDIA (NVML) - works on Linux with nvidia driver
# ---------------------------------------------------------------------------
_NVML_WARNED: set = set()


class NvidiaLinuxBackend(LinuxGpuBackend):
    kind = "nvidia"

    @classmethod
    def probe(cls) -> bool:
        try:
            import pynvml
            pynvml.nvmlInit()
            count = pynvml.nvmlDeviceGetCount()
            pynvml.nvmlShutdown()
            return count > 0
        except Exception:
            return False

    def _init(self) -> None:
        try:
            import pynvml
            pynvml.nvmlInit()
            self._handle = pynvml.nvmlDeviceGetHandleByIndex(self.index)
            self._ok = True
            self._static = self._read_static()
            self._probe_capabilities()
        except Exception as exc:
            self._last_error = str(exc)
            # NVML raises transient/benign errors on some driver builds and
            # under WSL; enumerating GPUs must not spam one error per backend.
            key = (self.index, str(exc))
            if key not in _NVML_WARNED:
                _NVML_WARNED.add(key)
                log.warning("NVIDIA Linux backend %d: NVML init degraded (%s)", self.index, exc)

    def _read_static(self) -> StaticInfo:
        import pynvml
        h = self._handle
        name = pynvml.nvmlDeviceGetName(h).decode() if isinstance(pynvml.nvmlDeviceGetName(h), bytes) else str(pynvml.nvmlDeviceGetName(h))
        try:
            dv = pynvml.nvmlSystemGetDriverVersion()
            driver = dv.decode() if isinstance(dv, bytes) else str(dv)
        except Exception:
            driver = ""
        try:
            mem_total = pynvml.nvmlDeviceGetMemoryInfo(h).total / (1024 * 1024)
        except Exception:
            mem_total = None
        try:
            pmin, pmax = [x / 1000.0 for x in pynvml.nvmlDeviceGetPowerManagementLimitConstraints(h)]
        except Exception:
            pmin = pmax = None
        try:
            pdef = pynvml.nvmlDeviceGetPowerManagementDefaultLimit(h) / 1000.0
        except Exception:
            pdef = None
        try:
            fan_count = pynvml.nvmlDeviceGetNumFans(h)
        except Exception:
            fan_count = 0
        return StaticInfo(
            gpu_name=name, driver=driver, vram_total_mb=mem_total,
            power_min_w=pmin, power_max_w=pmax, power_default_w=pdef, fan_count=fan_count,
        )

    def _probe_capabilities(self) -> None:
        caps = {"telemetry": True, "power_limit": False, "fan_control": False, "clock_lock": False}
        try:
            if self._static.power_max_w:
                caps["power_limit"] = True
        except Exception:
            pass
        try:
            if self._static.fan_count:
                caps["fan_control"] = True
        except Exception:
            pass
        try:
            import pynvml
            if hasattr(pynvml, "nvmlDeviceSetGpuLockedClocks"):
                caps["clock_lock"] = True
        except Exception:
            pass
        self._capabilities = caps

    def telemetry(self) -> Telemetry:
        import pynvml
        t = Telemetry(ts=__import__("time").time(), vendor=self.kind)
        t.gpu_name = self._static.gpu_name
        t.driver = self._static.driver
        if not self._ok:
            return t
        h = self._handle
        with self._lock:
            t.temp_c = self._safe(pynvml.nvmlDeviceGetTemperature, h, pynvml.NVML_TEMPERATURE_GPU)
            t.temp_slowdown_c = self._safe(pynvml.nvmlDeviceGetTemperatureThreshold, h, pynvml.NVML_TEMPERATURE_THRESHOLD_SLOWDOWN)
            t.temp_max_c = self._safe(pynvml.nvmlDeviceGetTemperatureThreshold, h, pynvml.NVML_TEMPERATURE_THRESHOLD_GPU_MAX)
            t.fan_pct = self._safe(pynvml.nvmlDeviceGetFanSpeed, h)
            t.fan_rpm = self._safe(pynvml.nvmlDeviceGetFanSpeedRPM, h) if hasattr(pynvml, "nvmlDeviceGetFanSpeedRPM") else None
            t.power_w = self._safe(lambda: pynvml.nvmlDeviceGetPowerUsage(h) / 1000.0)
            t.power_limit_w = self._safe(lambda: pynvml.nvmlDeviceGetPowerManagementLimit(h) / 1000.0)
            t.enforced_power_limit_w = self._safe(lambda: pynvml.nvmlDeviceGetEnforcedPowerLimit(h) / 1000.0)
            t.power_min_w = self._static.power_min_w
            t.power_max_w = self._static.power_max_w
            t.sm_clock_mhz = self._safe(lambda: float(pynvml.nvmlDeviceGetClockInfo(h, pynvml.NVML_CLOCK_SM)))
            t.sm_max_mhz = self._safe(lambda: float(pynvml.nvmlDeviceGetMaxClockInfo(h, pynvml.NVML_CLOCK_SM)))
            t.mem_clock_mhz = self._safe(lambda: float(pynvml.nvmlDeviceGetClockInfo(h, pynvml.NVML_CLOCK_MEM)))
            t.mem_max_mhz = self._safe(lambda: float(pynvml.nvmlDeviceGetMaxClockInfo(h, pynvml.NVML_CLOCK_MEM)))
            util = self._safe(pynvml.nvmlDeviceGetUtilizationRates, h)
            if util:
                t.gpu_util_pct = float(util.gpu)
                t.mem_util_pct = float(util.memory)
            mem = self._safe(pynvml.nvmlDeviceGetMemoryInfo, h)
            if mem:
                t.vram_used_mb = mem.used / (1024 * 1024)
                t.vram_total_mb = mem.total / (1024 * 1024)
            t.pstate = self._safe(lambda: self._pstate_str(pynvml.nvmlDeviceGetPerformanceState(h)))
            reasons = self._safe(lambda: int(pynvml.nvmlDeviceGetCurrentClocksThrottleReasons(h))) or 0
            t.throttle_reasons = self._decode_throttle(reasons)
        return t

    def _safe(self, fn, *args, default=None):
        try:
            return fn(*args)
        except Exception:
            return default

    def _pstate_str(self, pstate: int) -> str:
        names = {0: "P0", 1: "P1", 2: "P2", 3: "P3", 4: "P4", 5: "P5", 6: "P6", 7: "P7", 8: "P8", 15: "P15"}
        return names.get(pstate, f"P{pstate}")

    def _decode_throttle(self, reasons) -> list[str]:
        # NVML may return None/0 when throttle info is unsupported (e.g. WSL).
        if not reasons:
            return []
        mapping = {
            1 << 0: "gpu_idle", 1 << 1: "sw_thermal_slowdown", 1 << 2: "sw_power_cap",
            1 << 3: "sw_power_brake", 1 << 4: "sw_low_utilization", 1 << 8: "hw_thermal_slowdown",
            1 << 9: "hw_power_brake", 1 << 10: "sync_boost",
        }
        return [v for k, v in mapping.items() if reasons & k]

    def set_power_limit(self, watts: float) -> dict:
        if not self._ok:
            return {"ok": False, "error": "NVML unavailable"}
        import pynvml
        lo = self._static.power_min_w or 50.0
        hi = self._static.power_max_w or 200.0
        watts = max(lo, min(hi, float(watts)))
        with self._lock:
            try:
                pynvml.nvmlDeviceSetPowerManagementLimit(self._handle, int(watts * 1000))
                return {"ok": True, "power_limit_w": watts}
            except Exception as exc:
                return {"ok": False, "error": str(exc), "power_limit_w": watts}

    def set_fan_speed(self, pct: float) -> dict:
        if not self._ok or not self._static.fan_count:
            return {"ok": False, "error": "no controllable fan"}
        import pynvml
        pct = max(0.0, min(100.0, float(pct)))
        with self._lock:
            try:
                pynvml.nvmlDeviceSetFanSpeed_v2(self._handle, 0, int(pct))
                return {"ok": True, "fan_pct": pct}
            except Exception as exc:
                return {"ok": False, "error": str(exc), "fan_pct": pct}

    def reset_fan(self) -> dict:
        import pynvml
        with self._lock:
            try:
                pynvml.nvmlDeviceSetDefaultFanSpeed_v2(self._handle, 0)
                return {"ok": True}
            except Exception as exc:
                return {"ok": False, "error": str(exc)}

    def lock_clocks(self, min_mhz: int, max_mhz: int) -> dict:
        import pynvml
        with self._lock:
            try:
                pynvml.nvmlDeviceSetGpuLockedClocks(self._handle, int(min_mhz), int(max_mhz))
                return {"ok": True, "min_mhz": min_mhz, "max_mhz": max_mhz}
            except Exception as exc:
                return {"ok": False, "error": str(exc)}

    def reset_clocks(self) -> dict:
        import pynvml
        with self._lock:
            try:
                pynvml.nvmlDeviceResetGpuLockedClocks(self._handle)
                return {"ok": True}
            except Exception as exc:
                return {"ok": False, "error": str(exc)}

    def set_clock_offset(self, clock_type: int, mhz: int) -> dict:
        import pynvml
        if not self._ok:
            return {"ok": False, "error": "NVML unavailable"}
        with self._lock:
            try:
                info = pynvml.c_nvmlClockOffset_t()
                info.version = pynvml.nvmlClockOffset_v1
                info.type = int(clock_type)
                info.pstate = getattr(pynvml, "NVML_PSTATE_0", 0)
                info.clockOffsetMHz = int(mhz)
                pynvml.nvmlDeviceSetClockOffsets(self._handle, info)
                return {"ok": True, "clock_type": int(clock_type), "offset_mhz": int(mhz)}
            except Exception as exc:
                return {"ok": False, "error": str(exc), "offset_mhz": int(mhz)}

    def processes(self) -> list[dict]:
        import pynvml
        out = []
        if not self._ok:
            return out
        with self._lock:
            for fn, kind in ((pynvml.nvmlDeviceGetGraphicsRunningProcesses, "gfx"),
                             (pynvml.nvmlDeviceGetComputeRunningProcesses, "compute")):
                try:
                    for p in fn(self._handle):
                        out.append({"pid": p.pid, "kind": kind,
                                   "used_mb": (p.usedGpuMemory or 0) / (1024 * 1024)
                                   if p.usedGpuMemory and p.usedGpuMemory < 2**48 else None})
                except Exception:
                    pass
        return out


# ---------------------------------------------------------------------------
# AMD (amdgpu/rocm) - Linux sysfs + rocm-smi
# ---------------------------------------------------------------------------
class AmdLinuxBackend(LinuxGpuBackend):
    kind = "amd"

    @classmethod
    def probe(cls) -> bool:
        # Check for amdgpu devices in /sys/class/drm
        drm_path = drm_root()
        if not drm_path.exists():
            return False
        for entry in drm_path.iterdir():
            if entry.name.startswith("card") and (entry / "device").exists():
                vendor_file = entry / "device" / "vendor"
                if vendor_file.exists():
                    try:
                        if vendor_file.read_text().strip() == "0x1002":  # AMD
                            return True
                    except Exception:
                        pass
        return False

    def _init(self) -> None:
        self._card_path = self._find_amd_card(self.index)
        if not self._card_path:
            self._last_error = f"AMD card{self.index} not found"
            return
        self._hwmon_path = self._find_hwmon(self._card_path)
        self._static = self._read_static()
        self._capabilities = self._probe_capabilities()
        self._ok = True

    def _find_amd_card(self, index: int) -> Optional[Path]:
        drm_path = drm_root()
        count = 0
        for entry in sorted(drm_path.iterdir()):
            if entry.name.startswith("card") and (entry / "device").exists():
                vendor_file = entry / "device" / "vendor"
                if vendor_file.exists():
                    try:
                        if vendor_file.read_text().strip() == "0x1002":
                            if count == index:
                                return entry
                            count += 1
                    except Exception:
                        pass
        return None

    def _find_hwmon(self, card_path: Path) -> Optional[Path]:
        # Standard Linux layout is device/hwmon/hwmonN/ — the device dir holds
        # a 'hwmon' CONTAINER, and the real sensor device is one level deeper.
        # Glob the container level too, since that dir itself matches "hwmon*"
        # and would otherwise shadow the actual hwmonN device (all reads -> None).
        device_path = card_path / "device"
        for base in sorted(device_path.glob("hwmon/hwmon*")):
            if base.is_dir():
                return base
        for base in sorted(device_path.glob("hwmon*")):
            if base.is_dir() and base.name != "hwmon" and (base / "name").exists():
                return base
        return None

    def _read_static(self) -> StaticInfo:
        # Read from sysfs and rocm-smi
        name = "AMD GPU"
        driver = "amdgpu"
        vram_mb = None
        pmin = pmax = pdef = None
        fan_count = 0

        # Try rocm-smi first
        try:
            out = subprocess.run(["rocm-smi", "--showproductname", "--json"], capture_output=True, text=True, timeout=5)
            import json
            data = json.loads(out.stdout)
            for gpu in data:
                if str(self.index) in gpu:
                    name = gpu.get("Card series", name)
        except Exception:
            pass

        # Read from sysfs
        try:
            if self._card_path:
                dev = self._card_path / "device"
                # VRAM: discrete cards expose a real dedicated pool. APUs
                # (Steam Deck / Van Gogh) carve out only a tiny slice as
                # 'vram' and serve the rest from GTT (shared system RAM), so
                # a Deck would otherwise read as ~1 GB. Sum both.
                vram_bytes = gtt_bytes = 0
                vf = dev / "mem_info_vram_total"
                if vf.exists():
                    vram_bytes = int(vf.read_text().strip())
                gf = dev / "mem_info_gtt_total"
                if gf.exists():
                    gtt_bytes = int(gf.read_text().strip())
                total_bytes = vram_bytes + gtt_bytes if gtt_bytes > vram_bytes else vram_bytes
                if total_bytes:
                    vram_mb = total_bytes // (1024 * 1024)
                # Power limits (hwmon reports microwatts)
                if self._hwmon_path:
                    hw = self._hwmon_path

                    def _uw(name: str):
                        f = hw / name
                        if f.exists():
                            try:
                                return int(f.read_text().strip()) / 1_000_000.0
                            except Exception:
                                return None
                        return None
                    pdef = _uw("power1_cap")
                    pmax = _uw("power1_cap_max")
                    pmin = _uw("power1_cap_min")
        except Exception:
            pass

        # Fan count from hwmon
        if self._hwmon_path:
            fan_count = len(list(self._hwmon_path.glob("fan*_input")))

        return StaticInfo(
            gpu_name=name, driver=driver, vram_total_mb=vram_mb,
            power_min_w=pmin, power_max_w=pmax, power_default_w=pdef, fan_count=fan_count,
        )

    def _probe_capabilities(self) -> dict[str, bool]:
        caps = {"telemetry": True, "power_limit": False, "fan_control": False, "clock_lock": False}
        # Power limit: rocm-smi, OR a WRITABLE hwmon power1_cap (amdgpu /
        # Steam Deck TDP control — present even where rocm-smi is not installed).
        try:
            r = subprocess.run(["rocm-smi", "--help"], capture_output=True, timeout=2)
            if r.returncode == 0:
                caps["power_limit"] = True
        except Exception:
            pass
        if not caps["power_limit"] and self._hwmon_path:
            cap = self._hwmon_path / "power1_cap"
            if cap.exists() and os.access(cap, os.W_OK):
                caps["power_limit"] = True
        # Fan control via hwmon
        if self._hwmon_path and list(self._hwmon_path.glob("pwm*")):
            caps["fan_control"] = True
        # Clock lock via pp_od_clk_voltage
        if self._card_path and (self._card_path / "device" / "pp_od_clk_voltage").exists():
            caps["clock_lock"] = True
        return caps

    def telemetry(self) -> Telemetry:
        import time
        t = Telemetry(ts=time.time(), vendor=self.kind)
        t.gpu_name = self._static.gpu_name
        t.driver = self._static.driver
        t.vram_total_mb = self._static.vram_total_mb
        t.power_min_w = self._static.power_min_w
        t.power_max_w = self._static.power_max_w
        t.power_default_w = self._static.power_default_w

        if not self._ok or not self._hwmon_path:
            return t

        hwmon = self._hwmon_path
        # Temperature
        for f in hwmon.glob("temp*_input"):
            try:
                t.temp_c = int(f.read_text().strip()) / 1000.0
                break
            except Exception:
                pass
        # Fan
        for f in hwmon.glob("fan*_input"):
            try:
                t.fan_rpm = int(f.read_text().strip())
                # Need fan max for percentage - try pwm
                pwm = hwmon / f.name.replace("fan", "pwm").replace("_input", "")
                if pwm.exists():
                    t.fan_pct = int(pwm.read_text().strip()) / 255.0 * 100
                break
            except Exception:
                pass
        # Power (prefer instantaneous average, fall back to raw input)
        for pat in ("power*_average", "power*_input"):
            hit = False
            for f in sorted(hwmon.glob(pat)):
                try:
                    t.power_w = int(f.read_text().strip()) / 1_000_000.0
                    hit = True
                    break
                except Exception:
                    pass
            if hit:
                break
        # Clocks (need debugfs or rocm-smi)
        try:
            out = subprocess.run(["rocm-smi", "--showclk", "--json"], capture_output=True, text=True, timeout=3)
            import json
            data = json.loads(out.stdout)
            for gpu in data:
                if str(self.index) in gpu:
                    t.sm_clock_mhz = float(gpu.get("SCLK", 0))
                    t.mem_clock_mhz = float(gpu.get("MCLK", 0))
                    break
        except Exception:
            pass

        # GPU utilisation (amdgpu sysfs; rocm-smi is not always present)
        try:
            if self._card_path:
                busy = self._card_path / "device" / "gpu_busy_percent"
                if busy.exists():
                    t.gpu_util_pct = float(busy.read_text().strip())
        except Exception:
            pass

        # VRAM usage — vram + gtt (APUs share system RAM via GTT)
        try:
            if self._card_path:
                dev = self._card_path / "device"
                vt = gt = 0
                vtf = dev / "mem_info_vram_total"
                if vtf.exists():
                    vt = int(vtf.read_text().strip())
                gtf = dev / "mem_info_gtt_total"
                if gtf.exists():
                    gt = int(gtf.read_text().strip())
                t.is_apu = gt > vt > 0
                used = 0
                vf = dev / "mem_info_vram_used"
                if vf.exists():
                    used += int(vf.read_text().strip())
                uf = dev / "mem_info_gtt_used"
                if uf.exists():
                    used += int(uf.read_text().strip())
                if used:
                    t.vram_used_mb = used // (1024 * 1024)
        except Exception:
            pass

        return t

    def set_power_limit(self, watts: float) -> dict:
        if not self._ok:
            return {"ok": False, "error": "AMD backend not initialized"}
        watts = float(watts)
        # Clamp to the board's advertised rail before writing. Some amdgpu
        # boards report power1_cap_min = 0 (no usable rail), and a write below
        # the true minimum is rejected by the kernel with EINVAL — so a naive
        # write appears to "work" in rocm-smi-less shells but silently no-ops.
        # Mirror the Decky plugin's 3 W floor when the board advertises none.
        info = self.static
        pmin = info.get("power_min_w")
        pmax = info.get("power_max_w")
        watts = max(pmin if (pmin and pmin > 0) else 3.0, watts)
        if pmax and pmax > 0:
            watts = min(watts, pmax)
        watts = round(watts, 1)
        # Prefer direct sysfs (amdgpu / Steam Deck TDP). rocm-smi is optional
        # and usually absent on handhelds — never let its absence mask sysfs.
        sysfs_err = "no hwmon path"
        if self._hwmon_path:
            cap = self._hwmon_path / "power1_cap"
            if cap.exists():
                try:
                    cap.write_text(str(int(watts * 1_000_000)))
                    return {"ok": True, "power_limit_w": watts, "method": "sysfs"}
                except Exception as exc:
                    sysfs_err = str(exc)
            else:
                sysfs_err = "no power1_cap"
        # Fallback: rocm-smi
        if shutil.which("rocm-smi"):
            try:
                r = subprocess.run(["rocm-smi", "--setpowerlimit", str(int(watts))],
                                   capture_output=True, text=True, timeout=5)
                if r.returncode == 0:
                    return {"ok": True, "power_limit_w": watts, "method": "rocm-smi"}
            except Exception:
                pass
        return {"ok": False, "error": sysfs_err, "power_limit_w": watts}

    def set_fan_speed(self, pct: float) -> dict:
        if not self._hwmon_path:
            return {"ok": False, "error": "no hwmon path"}
        try:
            pwm_val = int(max(0, min(100, float(pct))) / 100.0 * 255)
            for f in self._hwmon_path.glob("pwm*"):
                if "enable" not in f.name:
                    # Enable manual mode
                    en = self._hwmon_path / f.name.replace("pwm", "fan").replace("pwm", "fan").replace("_input", "_enable")
                    if en.exists():
                        en.write_text("1")
                    f.write_text(str(pwm_val))
                    return {"ok": True, "fan_pct": pct}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "fan_pct": pct}
        return {"ok": False, "error": "no pwm control found", "fan_pct": pct}

    def reset_fan(self) -> dict:
        if not self._hwmon_path:
            return {"ok": False, "error": "no hwmon path"}
        try:
            for f in self._hwmon_path.glob("pwm*_enable"):
                f.write_text("2")  # 2 = automatic
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# Intel (i915) - Linux sysfs / intel_gpu_top
# ---------------------------------------------------------------------------
class IntelLinuxBackend(LinuxGpuBackend):
    kind = "intel"

    @classmethod
    def probe(cls) -> bool:
        drm_path = drm_root()
        if not drm_path.exists():
            return False
        for entry in drm_path.iterdir():
            if entry.name.startswith("card") and (entry / "device").exists():
                vendor_file = entry / "device" / "vendor"
                if vendor_file.exists():
                    try:
                        if vendor_file.read_text().strip() == "0x8086":  # Intel
                            return True
                    except Exception:
                        pass
        return False

    def _init(self) -> None:
        self._card_path = self._find_intel_card(self.index)
        if not self._card_path:
            self._last_error = f"Intel card{self.index} not found"
            return
        self._static = self._read_static()
        self._capabilities = self._probe_capabilities()
        self._ok = True

    def _find_intel_card(self, index: int) -> Optional[Path]:
        drm_path = drm_root()
        count = 0
        for entry in sorted(drm_path.iterdir()):
            if entry.name.startswith("card") and (entry / "device").exists():
                vendor_file = entry / "device" / "vendor"
                if vendor_file.exists():
                    try:
                        if vendor_file.read_text().strip() == "0x8086":
                            if count == index:
                                return entry
                            count += 1
                    except Exception:
                        pass
        return None

    def _read_static(self) -> StaticInfo:
        name = "Intel GPU"
        driver = "i915"
        vram_mb = None
        pmin = pmax = pdef = None
        fan_count = 0

        # Try intel_gpu_top
        try:
            out = subprocess.run(["intel_gpu_top", "-J", "-l", "1"], capture_output=True, text=True, timeout=3)
            import json
            data = json.loads(out.stdout)
            # Parse name from GPU info
        except Exception:
            pass

        return StaticInfo(
            gpu_name=name, driver=driver, vram_total_mb=vram_mb,
            power_min_w=pmin, power_max_w=pmax, power_default_w=pdef, fan_count=fan_count,
        )

    def _probe_capabilities(self) -> dict[str, bool]:
        caps = {"telemetry": True, "power_limit": False, "fan_control": False, "clock_lock": False}
        # Intel has limited direct control on Linux
        return caps

    def telemetry(self) -> Telemetry:
        import time
        t = Telemetry(ts=time.time(), vendor=self.kind)
        t.gpu_name = self._static.gpu_name
        t.driver = self._static.driver
        t.vram_total_mb = self._static.vram_total_mb

        # Try intel_gpu_top JSON output
        try:
            out = subprocess.run(["intel_gpu_top", "-J", "-l", "1", "-s", "100"],
                               capture_output=True, text=True, timeout=3)
            import json
            data = json.loads(out.stdout)
            # Parse rings/engines for utilization
            # This is simplified - real implementation would parse the JSON structure
        except Exception:
            pass

        return t


# ---------------------------------------------------------------------------
# Backend selector
# ---------------------------------------------------------------------------
def select_linux_backend(index: int = 0) -> LinuxGpuBackend:
    """Select the best available backend for the given GPU index."""
    # Try in order: NVIDIA, AMD, Intel
    for backend_cls in (NvidiaLinuxBackend, AmdLinuxBackend, IntelLinuxBackend):
        if backend_cls.probe():
            return backend_cls(index)
    # Fallback - return a dummy backend that won't crash
    return _DummyBackend(index)


class _DummyBackend(LinuxGpuBackend):
    """No supported GPU present (or non-Linux host): report cleanly, never raise."""

    kind = "unknown"

    def __init__(self, index: int = 0):
        # Deliberately skip LinuxGpuBackend.__init__ -> self._init() probe.
        self.index = index
        self._lock = threading.RLock()
        self._ok = False
        self._last_error = "No supported GPU found"
        self._capabilities = {
            "telemetry": False,
            "power_limit": False,
            "fan_control": False,
            "clock_lock": False,
        }
        self._static = StaticInfo(
            gpu_name="none",
            driver="none",
            vram_total_mb=None,
            power_min_w=None,
            power_max_w=None,
            power_default_w=None,
            fan_count=0,
        )

    def telemetry(self) -> Telemetry:
        import time
        return Telemetry(ts=time.time(), vendor="unknown")