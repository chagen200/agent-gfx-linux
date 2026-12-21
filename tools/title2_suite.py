#!/usr/bin/env python3
"""Agent GFx - second-title proof: SAME QAM/plugin RPC path, DIFFERENT game.

Drives the DEPLOYED plugin's own `Plugin.set_tdp(w)` RPC (the exact Quick Access
Menu button code path) and benchmarks a NON-Cyberpunk title via title_bench.py,
so the FPS-per-watt win is proven to generalise to other AAA titles -- not just
one game.

Run as ROOT (the plugin writes the rail; the game runs as `deck`).
Results append to /home/deck/bench/title2_results.jsonl.

Env overrides: T2_APPID T2_EXE T2_DWELL T2_ANALYZE T2_ARGS T2_UEINI
Usage: title2_suite.py [watts ...]   (default: 10 15)
"""
import asyncio
import json
import os
import re
import subprocess
import sys
import time
import types
import atexit
import signal

RAIL = "/sys/class/drm/card0/device/hwmon/hwmon6/power1_cap"
PLUGIN = "/home/deck/homebrew/plugins/AgentGFx/main.py"
RUNNER = "/home/deck/bench/title_bench.py"
BENCH = "/home/deck/bench"
ORIG_CAP = 30

# --- target title (default: Borderlands 4 -- UE5, prefix + profile present) ---
APPID = os.environ.get("T2_APPID", "1285190")
EXE = os.environ.get(
    "T2_EXE",
    "/home/deck/.steam/steam/steamapps/common/Borderlands 4/"
    "OakGame/Binaries/Win64/Borderlands4.exe")
DWELL = int(os.environ.get("T2_DWELL", "210"))
ANALYZE = int(os.environ.get("T2_ANALYZE", "60"))
ARGS = os.environ.get("T2_ARGS", "").split()
# UE5 Saved/Config root for this title; if present we seed an uncapped ini.
UEINI = os.environ.get("T2_UEINI", "").rstrip("/")
# Optional shell command run IMMEDIATELY before each game launch (as deck) --
# input-free titles like BG3 rewrite their settings file on exit, undoing any
# uncap/quality edit between jobs, so we re-apply it per-launch here.
PRE = os.environ.get("T2_PRELAUNCH", "")

JOBS = sys.argv[1:] or ["10", "15"]
RESULTS = os.environ.get("T2_RESULTS", BENCH + "/title2_results.jsonl")

# Rail-restore FAILSAFE. A long sweep (game launch + dwell + analyze per point) can take
# minutes; if its launching SSH session ends, the run is killed mid-flight and the footer
# at the bottom of main() NEVER executes -- which is exactly how the rail got left at 11 W.
# Restore the original rail on normal exit AND on SIGTERM/SIGINT/SIGHUP.
_ORIG_RAIL = None


def _restore_rail(signum=None, frame=None):
    try:
        if _ORIG_RAIL:
            with open(RAIL, "w") as fh:
                fh.write(str(_ORIG_RAIL))
    except Exception:
        pass
    if signum is not None:
        raise SystemExit(0)


for _sig in (getattr(signal, "SIGTERM", None), getattr(signal, "SIGINT", None),
             getattr(signal, "SIGHUP", None)):
    if _sig is None:
        continue
    try:
        signal.signal(_sig, _restore_rail)
    except Exception:
        pass
atexit.register(_restore_rail)

UEINI_BODY = """[/Script/Engine.GameUserSettings]
bUseVSync=False
bUseDynamicResolution=False
FrameRateLimit=0.000000
ResolutionSizeX=1280
ResolutionSizeY=800
DesiredScreenWidth=1280
DesiredScreenHeight=800
LastUserConfirmedResolutionSizeX=1280
LastUserConfirmedResolutionSizeY=800
FullscreenMode=1
LastConfirmedFullscreenMode=1
PreferredFullscreenMode=1
Version=5
"""


def rd(p):
    try:
        return int(open(p).read().strip())
    except Exception:
        return None


def load_plugin():
    m = types.ModuleType("decky")
    m.logger = types.SimpleNamespace(info=print, warning=print, error=print)
    m.emit = lambda *a, **k: None
    sys.modules["decky"] = m
    src = open(PLUGIN, encoding="utf-8").read()
    g = {}
    exec(compile(src, PLUGIN, "exec"), g)
    return g


def seed_ue_ini():
    """Write an FPS-uncapped UE5 GameUserSettings.ini so the title's own menu
    becomes a heavy, input-free, uncapped AAA workload."""
    if not UEINI:
        return "skipped (no T2_UEINI)"
    written = []
    for sub in ("WindowsClient", "Windows", "WindowsNoEditor"):
        d = os.path.join(UEINI, sub)
        try:
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, "GameUserSettings.ini")
            with open(p, "w") as fh:
                fh.write(UEINI_BODY)
            subprocess.run(["chown", "-R", "deck:deck", UEINI], check=False)
            written.append(p)
        except Exception as exc:
            print("[warn] seed %s failed: %s" % (d, exc), flush=True)
    return written


def tail(path, n=18):
    try:
        with open(path, errors="ignore") as fh:
            return "".join(fh.readlines()[-n:])
    except Exception:
        return ""


def run_one(g, tag, tdp_w):
    rec = {"tag": tag, "appid": APPID, "tdp_set_w": tdp_w, "ts": time.time()}
    try:
        rec["rpc"] = asyncio.run(g["Plugin"]().set_tdp(tdp_w))
    except Exception as exc:
        rec["rpc_error"] = "%s: %s" % (type(exc).__name__, exc)
    time.sleep(0.3)
    rec["tdp_read_w"] = (rd(RAIL) or 0) / 1e6
    if rec["tdp_read_w"] and abs(rec["tdp_read_w"] - tdp_w) > 0.01:
        print("[warn] plugin set %sW but rail reads %sW" % (tdp_w, rec["tdp_read_w"]), flush=True)

    if PRE:
        pr = subprocess.run(PRE, shell=True, capture_output=True, text=True)
        rec["prelaunch_rc"] = pr.returncode
        rec["prelaunch_out"] = (pr.stdout or pr.stderr or "").strip()[-400:]
        print("[prelaunch] rc=%s %s" % (pr.returncode, rec["prelaunch_out"][:200]), flush=True)

    cmd = ("runuser -u deck -- env HOME=/home/deck XDG_RUNTIME_DIR=/run/user/1000 "
           "WAYLAND_DISPLAY=gamescope-0 DISPLAY=:0 python3 %s %s %s \"%s\" %d %d %s"
           % (RUNNER, tag, APPID, EXE, DWELL, ANALYZE, " ".join(ARGS)))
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
        elif line.startswith("[mh2]"):
            m = re.search(r"n=(\d+) window_s=([\d.]+) avg_fps=([\d.]+) median_ft=([\d.]+)ms "
                          r"p99_ft=([\d.]+)ms \(([\d.]+)x\) p99\.9_ft=([\d.]+)ms "
                          r"\(([\d.]+)x\) hitch%=([\d.]+)", line)
            if m:
                rec["mh2"] = {"n": int(m.group(1)), "window_s": float(m.group(2)),
                              "avg_fps": float(m.group(3)), "median_ft_ms": float(m.group(4)),
                              "p99_ft_ms": float(m.group(5)), "p99_x": float(m.group(6)),
                              "p999_ft_ms": float(m.group(7)), "p999_x": float(m.group(8)),
                              "hitch_pct": float(m.group(9))}
            else:
                rec["mh2_note"] = line.strip()
    rec["log_tail"] = tail("/home/deck/titlebench_%s.log" % tag)
    if rec.get("mh2", {}).get("avg_fps") and rec.get("power_w"):
        rec["fps_per_w"] = round(rec["mh2"]["avg_fps"] / rec["power_w"], 3)
    with open(RESULTS, "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    mh = rec.get("mh2", {})
    print("[job %s] rpc=%s read=%sW avgFps=%s W=%s fps/W=%s hitch=%s%% util=%s%% rc=%s"
          % (tag, rec.get("rpc"), rec["tdp_read_w"], mh.get("avg_fps"), rec.get("power_w"),
             rec.get("fps_per_w"), mh.get("hitch_pct"), rec.get("avg_util_pct"), out.returncode),
          flush=True)
    return rec


def main():
    global _ORIG_RAIL
    os.makedirs(BENCH, exist_ok=True)
    g = load_plugin()
    orig_tdp = rd(RAIL)
    _ORIG_RAIL = orig_tdp
    seeded = seed_ue_ini()
    print("[title2-suite] start %s appid=%s exe=%s rail=%s orig_cap=%s rpc_ok=%s ueini=%s prelaunch=%s"
          % (time.strftime("%Y-%m-%d %H:%M:%S"), APPID, EXE, orig_tdp, ORIG_CAP,
             hasattr(g.get("Plugin"), "set_tdp"), seeded, (PRE or "none")), flush=True)
    for w in JOBS:
        try:
            run_one(g, "t2_p%s" % w, int(w))
        except Exception as exc:
            print("[job %s] ERROR %s" % (w, exc), flush=True)
            with open(RESULTS, "a") as fh:
                fh.write(json.dumps({"tag": "t2_p%s" % w, "error": str(exc)}) + "\n")
    try:
        asyncio.run(g["Plugin"]().set_tdp((orig_tdp or 15000000) / 1e6))
    except Exception:
        with open(RAIL, "w") as fh:
            fh.write(str(orig_tdp or 15000000))
    print("[title2-suite] done %s restored tdp=%s cap=%s"
          % (time.strftime("%H:%M:%S"), rd(RAIL), ORIG_CAP), flush=True)


if __name__ == "__main__":
    main()
