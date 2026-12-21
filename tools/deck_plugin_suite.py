#!/usr/bin/env python3
"""Agent GFx - END-TO-END TDP proof on the Steam Deck.

Same game pass as deck_suite.py, but the TDP rail is written by the DEPLOYED
plugin's own RPC (`Plugin.set_tdp(w)`) -- the exact code path the Quick Access
Menu button calls -- instead of a raw `echo` into sysfs. If the measured FPS/W
matches the echo-driven matrix, the QAM -> rail -> game loop is proven closed.

Run as ROOT (the plugin's _set_tdp_w writes the rail; the game runs as `deck`).
Results append to /home/deck/bench/plugin_results.jsonl.
"""
import asyncio
import json
import os
import re
import subprocess
import sys
import time
import types

RAIL = "/sys/class/drm/card0/device/hwmon/hwmon6/power1_cap"
PLUGIN = "/home/deck/homebrew/plugins/AgentGFx/main.py"
RUNNER = "/home/deck/cp2077_bench.py"
BENCH = "/home/deck/bench"
ORIG_CAP = 30

# (tag, frame-cap [0=off], TDP watts) -- mirrors the echo-driven uncapped trio.
JOBS = [("p10_u", 0, 10), ("p15_u", 0, 15), ("p26_u", 0, 26)]
RESULTS = BENCH + "/plugin_results.jsonl"
if len(sys.argv) > 1:  # `plugin_suite.py 6 8 10 ...` -> uncapped TDP ladder sweep
    JOBS = [("p%02d_u" % int(a), 0, int(a)) for a in sys.argv[1:]]
    RESULTS = BENCH + "/plugin_sweep.jsonl"


def rd(p):
    try:
        return int(open(p).read().strip())
    except Exception:
        return None


def load_plugin():
    """Exec the shipped plugin with a stubbed decky module (root can't hit Decky's
    debug socket). Returns the module globals so we can call its real methods."""
    m = types.ModuleType("decky")
    m.logger = types.SimpleNamespace(info=print, warning=print, error=print)
    m.emit = lambda *a, **k: None
    sys.modules["decky"] = m
    src = open(PLUGIN, encoding="utf-8").read()
    g = {}
    exec(compile(src, PLUGIN, "exec"), g)
    return g


def run_one(g, tag, cap, tdp_w):
    rec = {"tag": tag, "cap": cap, "tdp_set_w": tdp_w, "ts": time.time()}
    # --- set TDP via the PLUGIN RPC (QAM button path) ---
    try:
        rec["rpc"] = asyncio.run(g["Plugin"]().set_tdp(tdp_w))
    except Exception as exc:
        rec["rpc_error"] = "%s: %s" % (type(exc).__name__, exc)
    time.sleep(0.3)
    rec["tdp_read_w"] = (rd(RAIL) or 0) / 1e6
    if rec["tdp_read_w"] and abs(rec["tdp_read_w"] - tdp_w) > 0.01:
        print("[warn] plugin set %sW but rail reads %sW" % (tdp_w, rec["tdp_read_w"]), flush=True)

    cmd = ("runuser -u deck -- env HOME=/home/deck XDG_RUNTIME_DIR=/run/user/1000 "
           "WAYLAND_DISPLAY=gamescope-0 DISPLAY=:0 python3 %s %s %d" % (RUNNER, tag, cap))
    t0 = time.time()
    out = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    rec["wall_s"] = round(time.time() - t0, 1)
    rec["rc"] = out.returncode
    for line in out.stdout.splitlines():
        if line.startswith("[run]"):
            m = re.search(r"power=([\d.]+)W max_temp=([\d.]+)C avg_util=([\d.]+)%", line)
            if m:
                rec["power_w"] = float(m.group(1))
                rec["max_temp_c"] = float(m.group(2))
                rec["avg_util_pct"] = float(m.group(3))
        elif line.startswith("[bench]"):
            try:
                rec["game"] = json.loads(line.split("]", 1)[1].strip())
            except Exception:
                pass
        elif line.startswith("[mh-bench]"):
            m = re.search(r"n=(\d+) avg_fps=([\d.]+) median_ft=([\d.]+)ms p99_ft=([\d.]+)ms "
                          r"\(([\d.]+)x\) p99\.9_ft=([\d.]+)ms \(([\d.]+)x\) hitch%=([\d.]+)", line)
            if m:
                rec["mh"] = {"n": int(m.group(1)), "avg_fps": float(m.group(2)),
                             "median_ft_ms": float(m.group(3)), "p99_ft_ms": float(m.group(4)),
                             "p99_x": float(m.group(5)), "p999_ft_ms": float(m.group(6)),
                             "p999_x": float(m.group(7)), "hitch_pct": float(m.group(8))}
    avg = rec.get("game", {}).get("averageFps")
    if avg and rec.get("power_w"):
        rec["fps_per_w"] = round(avg / rec["power_w"], 3)
    with open(RESULTS, "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    print("[job %s] rpc=%s read=%sW avgFps=%s W=%s fps/W=%s hitch=%s%% rc=%s"
          % (tag, rec.get("rpc"), rec["tdp_read_w"], avg, rec.get("power_w"),
             rec.get("fps_per_w"), rec.get("mh", {}).get("hitch_pct"), out.returncode), flush=True)
    return rec


def main():
    os.makedirs(BENCH, exist_ok=True)
    g = load_plugin()
    orig_tdp = rd(RAIL)
    print("[plugin-suite] start %s plugin_rail=%s orig_cap=%s rpc_ok=%s"
          % (time.strftime("%Y-%m-%d %H:%M:%S"), orig_tdp, ORIG_CAP,
             hasattr(g.get("Plugin"), "set_tdp")), flush=True)
    for tag, cap, tdp in JOBS:
        try:
            run_one(g, tag, cap, tdp)
        except Exception as exc:
            print("[job %s] ERROR %s" % (tag, exc), flush=True)
            with open(RESULTS, "a") as fh:
                fh.write(json.dumps({"tag": tag, "error": str(exc)}) + "\n")
    try:
        asyncio.run(g["Plugin"]().set_tdp((orig_tdp or 15000000) / 1e6))
    except Exception:
        with open(RAIL, "w") as fh:
            fh.write(str(orig_tdp or 15000000))
    print("[plugin-suite] done %s restored tdp=%s cap=%s"
          % (time.strftime("%H:%M:%S"), rd(RAIL), ORIG_CAP), flush=True)


if __name__ == "__main__":
    main()
