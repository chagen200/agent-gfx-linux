import glob
import json
import os
import subprocess
import sys
import threading
import time

TAG = sys.argv[1] if len(sys.argv) > 1 else "run"
CAP = int(sys.argv[2]) if len(sys.argv) > 2 else 0  # frame cap; 0 = uncapped
D = "/home/deck/.steam/steam"
GAME = "1091500"
PREFIX = f"{D}/steamapps/compatdata/{GAME}/pfx"
SETTINGS = (f"{PREFIX}/drive_c/users/steamuser/AppData/Local/CD Projekt Red/"
            "Cyberpunk 2077/UserSettings.json")
EXE = f"{D}/steamapps/common/Cyberpunk 2077/bin/x64/Cyberpunk2077.exe"
PROTON = f"{D}/steamapps/common/Proton 11.0/proton"
MHDIR = "/home/deck/mhlogs"

# 1) remove the 30 fps cap so the GPU is the limit
try:
    with open(SETTINGS, encoding="utf-8-sig") as fh:
        cfg = json.load(fh)
    for grp in cfg.get("data", []):
        for opt in grp.get("options", []):
            if opt.get("name") == "MaximumFPS_OnOff":
                opt["value"] = bool(CAP)
            elif opt.get("name") == "MaximumFPS_Value":
                opt["value"] = CAP if CAP else 240
    with open(SETTINGS, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=4)
    print(f"[cfg] frame cap = {CAP if CAP else 'OFF (uncapped)'}")
except Exception as exc:
    print("[cfg] edit failed:", exc)

# 2) clear MangoHud logs
for f in glob.glob(MHDIR + "/*.csv"):
    try:
        os.remove(f)
    except Exception:
        pass

# 3) telemetry sampler
hw = [h for h in glob.glob("/sys/class/drm/card0/device/hwmon/hwmon*")
      if os.path.exists(h + "/power1_average")]
samples = {"pw": [], "tm": [], "ut": []}
stop = threading.Event()


def _rd(p):
    try:
        return int(open(p).read().strip())
    except Exception:
        return None


def sampler():
    while not stop.is_set():
        if hw:
            p = _rd(hw[0] + "/power1_average")
            t = _rd(hw[0] + "/temp1_input")
            if p is not None:
                samples["pw"].append(p / 1e6)
            if t is not None:
                samples["tm"].append(t / 1000.0)
        u = _rd("/sys/class/drm/card0/device/gpu_busy_percent")
        if u is not None:
            samples["ut"].append(u)
        stop.wait(0.25)


# 4) run the benchmark
env = dict(os.environ)
env.update(SteamAppId=GAME, SteamGameId=GAME,
           STEAM_COMPAT_CLIENT_INSTALL_PATH=D,
           STEAM_COMPAT_DATA_PATH=f"{D}/steamapps/compatdata/{GAME}",
           STEAM_RUNTIME="1", PROTON_VERB="waitforexitandrun", MANGOHUD="1")
th = threading.Thread(target=sampler, daemon=True)
th.start()
t0 = time.time()
rc = subprocess.run(
    [PROTON, "run", EXE, "--launcher-skip", "--intro-skip", "-benchmark"],
    cwd=os.path.dirname(EXE), env=env,
    stdout=open(f"/home/deck/cpbench_{TAG}.log", "w"), stderr=subprocess.STDOUT).returncode
dt = time.time() - t0
stop.set()
th.join(1)
avg = lambda xs: round(sum(xs) / len(xs), 2) if xs else None
print(f"[run] rc={rc} wall={dt:.1f}s power={avg(samples['pw'])}W "
      f"max_temp={round(max(samples['tm']), 1) if samples['tm'] else None}C "
      f"avg_util={avg(samples['ut'])}%")

# 5) Cyberpunk's own summary
res = f"{PREFIX}/drive_c/users/steamuser/Documents/CD Projekt Red/Cyberpunk 2077/benchmarkResults"
js = sorted(glob.glob(res + "/*/summary.json"), key=os.path.getmtime)
if js:
    d = json.load(open(js[-1]))["Data"]
    keep = ("averageFps", "minFps", "maxFps", "frameNumber", "time", "fpsClamp")
    print("[bench]", json.dumps({k: d[k] for k in keep if k in d}))

# 6) MangoHud frametimes
csvs = sorted(glob.glob(MHDIR + "/*.csv"), key=os.path.getmtime)
if csvs:
    hdr, ft = None, []
    for line in open(csvs[-1], errors="ignore"):
        line = line.strip()
        if not line:
            continue
        if line.startswith("fps,"):
            hdr = line.split(",")
            continue
        if hdr is None:
            continue
        parts = line.split(",")
        try:
            ft.append(float(parts[hdr.index("frametime")]))
        except Exception:
            pass
    if ft:
        t = 0.0
        bucket, timeline = [], []
        for f in ft:
            bucket.append(f)
            t += f / 1000.0
            if t >= 5.0:
                timeline.append(round(len(bucket) / t, 1))
                bucket, t = [], 0.0
        print("[mh-timeline fps per 5s]", timeline)
        # drop the ~load phase (first 40s), keep the benchmark scene
        acc, start = 0.0, 0
        for i, f in enumerate(ft):
            acc += f / 1000.0
            if acc >= 40.0:
                start = i
                break
        bench = ft[start:]
        s = sorted(bench)
        n = len(s)
        med = s[n // 2]
        p = lambda frac: s[min(n - 1, int(n * frac))]
        dur = sum(bench) / 1000.0
        stut = 100.0 * sum(1 for f in bench if f > 1.5 * med) / n
        print(f"[mh-bench] n={n} avg_fps={n/dur:.1f} median_ft={med:.2f}ms "
              f"p99_ft={p(0.99):.2f}ms ({p(0.99)/med:.2f}x) "
              f"p99.9_ft={p(0.999):.2f}ms ({p(0.999)/med:.2f}x) hitch%={stut:.1f}")
