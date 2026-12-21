#!/usr/bin/env python3
"""Agent GFx - Cyberpunk 2077 proof-of-concept benchmark suite (Steam Deck).

Run as ROOT (needs write on the TDP rail); every game pass is fired as the
`deck` user inside the live gamescope session so it renders on screen. Passes
run back-to-back to keep the Deck busy (no idle suspend). Results append to
/home/deck/bench/results.jsonl as one JSON object per pass.
"""
import json
import os
import re
import subprocess
import time

RAIL = "/sys/class/drm/card0/device/hwmon/hwmon6/power1_cap"
SETTINGS = ("/home/deck/.steam/steam/steamapps/compatdata/1091500/pfx/drive_c/"
            "users/steamuser/AppData/Local/CD Projekt Red/Cyberpunk 2077/UserSettings.json")
RUNNER = "/home/deck/cp2077_bench.py"
BENCH = "/home/deck/bench"
RESULTS = BENCH + "/results.jsonl"
ORIG_CAP = 30                       # Chase's live Cyberpunk frame cap

# (tag, frame-cap [0=off], TDP watts)
JOBS = [
    ("t10_u",     0, 10),
    ("t15_u",     0, 15),
    ("t26_u",     0, 26),
    ("t10_c30",  30, 10),
    ("t15_c30",  30, 15),
    ("t26_c30",  30, 26),
    ("t15_c40",  40, 15),
    ("t15_c60",  60, 15),
    ("t15_u_r2",  0, 15),
    ("t15_c30_r2", 30, 15),
]


def rd(p):
    try:
        return int(open(p).read().strip())
    except Exception:
        return None


def wr_tdp(watts):
    with open(RAIL, "w") as fh:
        fh.write(str(int(round(watts * 1_000_000))))
    return rd(RAIL)


def set_cap(cap):
    cfg = json.load(open(SETTINGS, encoding="utf-8-sig"))
    for grp in cfg.get("data", []):
        for opt in grp.get("options", []):
            if opt.get("name") == "MaximumFPS_OnOff":
                opt["value"] = bool(cap)
            elif opt.get("name") == "MaximumFPS_Value":
                opt["value"] = cap if cap else 240
    with open(SETTINGS, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=4)


def run_one(tag, cap, tdp_w):
    rec = {"tag": tag, "cap": cap, "tdp_set_w": tdp_w, "ts": time.time()}
    rec["tdp_read_w"] = wr_tdp(tdp_w)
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
        elif line.startswith("[mh-timeline"):
            try:
                rec["timeline_fps_5s"] = json.loads(line.split("]", 1)[1].strip())
            except Exception:
                pass
    avg = rec.get("game", {}).get("averageFps")
    if avg and rec.get("power_w"):
        rec["fps_per_w"] = round(avg / rec["power_w"], 3)
    with open(RESULTS, "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    print("[job %s] cap=%s tdp=%sW read=%s avgFps=%s W=%s fps/W=%s hitch=%s%% rc=%s"
          % (tag, cap, tdp_w, rec["tdp_read_w"], avg, rec.get("power_w"),
             rec.get("fps_per_w"), rec.get("mh", {}).get("hitch_pct"), out.returncode),
          flush=True)
    return rec


def main():
    os.makedirs(BENCH, exist_ok=True)
    orig_tdp = rd(RAIL)
    print("[suite] start %s orig_tdp=%s uw orig_cap=%s" %
          (time.strftime("%Y-%m-%d %H:%M:%S"), orig_tdp, ORIG_CAP), flush=True)
    for tag, cap, tdp in JOBS:
        try:
            run_one(tag, cap, tdp)
        except Exception as exc:
            print("[job %s] ERROR %s" % (tag, exc), flush=True)
            with open(RESULTS, "a") as fh:
                fh.write(json.dumps({"tag": tag, "error": str(exc)}) + "\n")
    wr_tdp((orig_tdp or 15000000) / 1e6)
    set_cap(ORIG_CAP)
    print("[suite] done %s restored tdp=%s cap=%s" %
          (time.strftime("%H:%M:%S"), rd(RAIL), ORIG_CAP), flush=True)


if __name__ == "__main__":
    main()
