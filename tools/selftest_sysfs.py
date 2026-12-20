#!/usr/bin/env python3
"""Offline self-test for the AMD (amdgpu) sysfs control path.

Builds a mock DRM tree in a temp dir, points AGENTGFX_DRM_ROOT at it, and
proves the real backend code:

  1. discovers the amdgpu card                 (AmdLinuxBackend.probe)
  2. parses the board's power rail correctly   (static: min/max/default)
  3. advertises the power_limit capability
  4. writes TDP in microwatts                  (set_power_limit -> power1_cap)
  5. CLAMPS below-rail requests to the floor   (min rail / 3 W fallback)
  6. CLAMPS above-rail requests to the ceiling
  7. reads live telemetry back                 (power / temp / util)
  8. restores the original value

No GPU, no root, no /sys writes — so it runs on any OS and in CI.
This is the substitute proof for hardware we cannot reach right now.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FAILS: list[str] = []
CHECKS = 0


def check(label: str, got, want) -> None:
    global CHECKS
    CHECKS += 1
    ok = got == want
    if not ok:
        FAILS.append(f"{label}: got {got!r}, want {want!r}")
    print(f"  [{'ok' if ok else 'FAIL'}] {label}: {got!r}" + ("" if ok else f" (want {want!r})"))


def check_true(label: str, got) -> None:
    global CHECKS
    CHECKS += 1
    if not got:
        FAILS.append(f"{label}: expected truthy, got {got!r}")
    print(f"  [{'ok' if got else 'FAIL'}] {label}: {got!r}")


def build_mock(drm: Path) -> Path:
    dev = drm / "card0" / "device"
    hw = dev / "hwmon" / "hwmon0"
    hw.mkdir(parents=True)
    (dev / "vendor").write_text("0x1002\n")
    (dev / "device").write_text("0x163f\n")          # Van Gogh / Deck-class APU
    (dev / "gpu_busy_percent").write_text("37\n")
    (hw / "name").write_text("amdgpu\n")
    (hw / "power1_average").write_text("13500000\n")  # 13.5 W live draw
    (hw / "power1_cap").write_text("15000000\n")      # 15 W default
    (hw / "power1_cap_min").write_text("3000000\n")   # 3 W rail min
    (hw / "power1_cap_max").write_text("29000000\n")  # 29 W rail max
    (hw / "temp1_input").write_text("54000\n")        # 54 C
    return dev


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="agfxsysfs-"))
    drm = tmp / "drm"
    build_mock(drm)
    os.environ["AGENTGFX_DRM_ROOT"] = str(drm)

    from agentgfx.backend.gpu import AmdLinuxBackend

    print(f"mock DRM root : {drm}")
    print("1/8 probe discovers the amdgpu card")
    check_true("AmdLinuxBackend.probe()", AmdLinuxBackend.probe())

    print("2/8 backend initialises from the mock tree")
    b = AmdLinuxBackend(0)
    check_true("backend.ok", b.ok)
    check("static.power_min_w", b.static.get("power_min_w"), 3.0)
    check("static.power_max_w", b.static.get("power_max_w"), 29.0)
    check("static.power_default_w", b.static.get("power_default_w"), 15.0)

    print("3/8 capability advertised")
    check("capabilities.power_limit", b.capabilities.get("power_limit"), True)

    cap = drm / "card0" / "device" / "hwmon" / "hwmon0" / "power1_cap"

    print("4/8 in-rail write hits power1_cap (microwatts)")
    r = b.set_power_limit(12)
    check("write ok", r.get("ok"), True)
    check("returned watts", r.get("power_limit_w"), 12.0)
    check("file content", cap.read_text().strip(), "12000000")

    print("5/8 below-rail request clamped to the 3 W floor")
    r = b.set_power_limit(1)
    check("clamped watts", r.get("power_limit_w"), 3.0)
    check("file content", cap.read_text().strip(), "3000000")

    print("6/8 above-rail request clamped to the 29 W ceiling")
    r = b.set_power_limit(99)
    check("clamped watts", r.get("power_limit_w"), 29.0)
    check("file content", cap.read_text().strip(), "29000000")

    print("7/8 telemetry reads back")
    t = b.telemetry()
    check("power_w", t.power_w, 13.5)
    check("temp_c", t.temp_c, 54.0)
    check("gpu_util_pct", t.gpu_util_pct, 37.0)
    check("vendor", t.vendor, "amd")

    print("8/8 restore original default")
    r = b.set_power_limit(15)
    check("restored", cap.read_text().strip(), "15000000")

    print()
    if FAILS:
        print(f"FAILED {len(FAILS)}/{CHECKS} checks:")
        for f in FAILS:
            print(f"  - {f}")
        return 1
    print(f"PASS: {CHECKS}/{CHECKS} checks — AMD sysfs control path verified offline")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
