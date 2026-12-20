"""Agent GFx — Decky Loader plugin backend.

Runs as root (plugin_loader), so it can read GPU telemetry and write the
Steam Deck TDP (power1_cap) directly. Self-contained: pure sysfs, no deps.
"""
import glob
import json
import os
import subprocess

APP_DIR = "/home/deck/agent-gfx-linux"
APP_PY = APP_DIR + "/.venv/bin/python"
DEV = "/sys/class/drm/card0/device"


def _hwmon():
    for d in sorted(glob.glob(DEV + "/hwmon/hwmon*")):
        if os.path.exists(os.path.join(d, "power1_average")):
            return d
    return None


def _ri(path):
    try:
        with open(path) as fh:
            return int(fh.read().strip())
    except Exception:
        return None


def _gpu_name():
    for p in (DEV + "/product_name",):
        try:
            v = open(p).read().strip()
            if v:
                return v
        except Exception:
            pass
    pci = None
    try:
        for line in open(DEV + "/uevent").read().splitlines():
            if line.startswith("PCI_ID="):
                pci = line.split("=", 1)[1].strip().lower()
    except Exception:
        pass
    names = {
        "1002:163f": "AMD Van Gogh (Steam Deck)",
        "1002:164e": "AMD Radeon 680M",
        "1002:15d8": "AMD Radeon Vega",
    }
    if pci and pci in names:
        return names[pci]
    return ("AMD GPU (" + pci + ")") if pci else "AMD GPU"


def _status():
    hw = _hwmon()

    def r(name):
        return _ri(os.path.join(hw, name)) if hw else None

    pw, temp = r("power1_average"), r("temp1_input")
    cap, capmax = r("power1_cap"), r("power1_cap_max")
    vram = _ri(DEV + "/mem_info_vram_total")
    gtt = _ri(DEV + "/mem_info_gtt_total")
    used = (_ri(DEV + "/mem_info_vram_used") or 0) + (_ri(DEV + "/mem_info_gtt_used") or 0)
    util = _ri(DEV + "/gpu_busy_percent")
    total = (vram or 0) + (gtt or 0) if (gtt or 0) > (vram or 0) else (vram or 0)
    name = _gpu_name()
    writable = bool(hw and os.access(hw + "/power1_cap", os.W_OK))
    return {
        "vendor": "amd",
        "name": name or "AMD GPU",
        "driver": "amdgpu",
        "temp_c": round(temp / 1000.0, 1) if temp is not None else None,
        "power_w": round(pw / 1e6, 2) if pw is not None else None,
        "tdp_w": round(cap / 1e6, 1) if cap is not None else None,
        "tdp_max_w": round(capmax / 1e6, 1) if capmax is not None else None,
        "util_pct": util,
        "vram_used_mb": used // (1024 * 1024) if used else None,
        "vram_total_mb": total // (1024 * 1024) if total else None,
        "caps": {"power_limit": writable},
    }


class Plugin:
    async def get_status(self):
        return _status()

    async def set_tdp(self, watts):
        hw = _hwmon()
        if not hw:
            return {"ok": False, "error": "no hwmon"}
        cap = hw + "/power1_cap"
        try:
            lo = _ri(hw + "/power1_cap_min") or 0
            hi = _ri(hw + "/power1_cap_max") or 0
            uw = int(float(watts) * 1_000_000)
            if hi and uw > hi:
                uw = hi
            if uw < lo:
                uw = lo
            with open(cap, "w") as fh:
                fh.write(str(uw))
            return {"ok": True, "tdp_w": uw / 1e6}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    async def run_bench(self):
        if not os.path.exists(APP_PY):
            return {"ok": False, "error": "agentgfx app not installed at " + APP_DIR}
        try:
            p = subprocess.run(
                [APP_PY, "-m", "agentgfx", "test", "--game", "shader", "--duration", "6"],
                cwd=APP_DIR, capture_output=True, text=True, timeout=180)
            out = p.stdout
            start, end = out.find("{"), out.rfind("}")
            data = json.loads(out[start:end + 1])
            b, a = data["baseline"], data["agent"]
            return {
                "ok": True,
                "resolution": data.get("resolution"),
                "baseline_fps": b["fps"], "baseline_power": b["power_w"],
                "agent_fps": a["fps"], "agent_power": a["power_w"],
                "fps_per_w_gain": f'{data["fps_per_w_baseline"]} → {data["fps_per_w_agent"]} fps/W',
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    async def _main(self):
        pass

    async def _unload(self):
        pass
