#!/usr/bin/env python3
"""Agent GFx - generic single-title benchmark runner (Steam Deck).

Launches ANY title's own exe directly under Proton with MangoHud logging
(MANGOHUD=1 -> /home/deck/mhlogs/*.csv, via the global MangoHud.conf), samples
APU power + GPU util for a fixed dwell, then terminates the game and reports
the TRAILING-window frame stats. No input injection required: the title just has
to reach a self-running screen (menu / attract / benchmark).

Usage: title_bench.py <tag> <appid> <exe> [dwell_s] [analyze_s] [game args...]
Prints:  [run] rc=.. killed=.. wall=..s power=..W max_temp=..C avg_util=..%
         [mh2] n=.. window_s=.. avg_fps=.. median_ft=..ms p99_ft=..ms .. hitch%=..
"""
import glob
import os
import signal
import subprocess
import sys
import threading
import time

TAG = sys.argv[1]
APPID = sys.argv[2]
EXE = sys.argv[3]
DWELL = int(sys.argv[4]) if len(sys.argv) > 4 else 200
ANALYZE = int(sys.argv[5]) if len(sys.argv) > 5 else 60
ARGS = sys.argv[6:]

D = "/home/deck/.steam/steam"
PROTON = f"{D}/steamapps/common/Proton 11.0/proton"
MHDIR = "/home/deck/mhlogs"

# 1) clear old MangoHud logs so we read only this run's CSV
for f in glob.glob(MHDIR + "/*.csv"):
    try:
        os.remove(f)
    except Exception:
        pass


def _reap_game():
    """Some launchers (BG3) detach the real renderer into its OWN session, so
    killpg() on the tracked parent misses it and the orphan keeps drawing frames
    into the next run's MangoHud CSV. Sweep /proc by cmdline and hard-kill any
    survivor under this title's dir (we only ever kill our own user's procs)."""
    root = os.path.dirname(EXE)
    me = os.getpid()
    try:
        for pid in os.listdir("/proc"):
            if not pid.isdigit() or int(pid) == me:
                continue
            try:
                cl = open("/proc/%s/cmdline" % pid, "rb").read().decode("utf-8", "ignore")
            except Exception:
                continue
            if root and root in cl:
                try:
                    os.kill(int(pid), signal.SIGKILL)
                except Exception:
                    pass
    except Exception:
        pass


_reap_game()  # clear any survivor from a previous crashed/aborted run first

# 2) telemetry sampler (APU power/temp + GPU util), same rail as cp2077_bench
hw = [h for h in glob.glob("/sys/class/drm/card0/device/hwmon/hwmon*")
      if os.path.exists(h + "/power1_average")]
s = {"pw": [], "tm": [], "ut": []}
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
                s["pw"].append(p / 1e6)
            if t is not None:
                s["tm"].append(t / 1000.0)
        u = _rd("/sys/class/drm/card0/device/gpu_busy_percent")
        if u is not None:
            s["ut"].append(u)
        stop.wait(0.25)


# 3) launch with MangoHud, kill after DWELL. Native Linux ELF -> run directly;
#    Windows .exe -> run under Proton (one generic runner serves both worlds).
NATIVE = not EXE.lower().endswith(".exe")
env = dict(os.environ)
env.update(SteamAppId=APPID, SteamGameId=APPID, MANGOHUD="1")
# Force a non-vsync presentation so a title's own FIFO/double-buffer limiter
# cannot pin us to half the refresh rate (BG3 sits at exactly 30.0 fps on this
# Deck). Applies to native Vulkan (BG3) AND Proton/DXVK -- both present through
# the Mesa WSI. setdefault so a run can override to compare vsync on/off.
env.setdefault("MESA_VK_WSI_PRESENT_MODE", "immediate")
env.setdefault("vblank_mode", "0")
if NATIVE:
    _extra = env.get("AGFX_EXTRA_LIBS", "/home/deck/bg3libs")
    _parts = [os.path.dirname(EXE)]
    if os.path.isdir(_extra):
        _parts.append(_extra)
    if env.get("LD_LIBRARY_PATH"):
        _parts.append(env["LD_LIBRARY_PATH"])
    env["LD_LIBRARY_PATH"] = ":".join(_parts)
    env.setdefault("HOME", "/home/deck")
    env.setdefault("XDG_RUNTIME_DIR", "/run/user/1000")
    env.setdefault("WAYLAND_DISPLAY", "gamescope-0")
    env.setdefault("DISPLAY", ":0")
    mh = glob.glob("/usr/lib*/libMangoHud.so") + glob.glob("/usr/lib/*/libMangoHud.so")
    if mh:
        env["LD_PRELOAD"] = mh[0] + ":" + env.get("LD_PRELOAD", "")
    cmd = [EXE] + ARGS
else:
    env.update(STEAM_COMPAT_CLIENT_INSTALL_PATH=D,
               STEAM_COMPAT_DATA_PATH=f"{D}/steamapps/compatdata/{APPID}",
               STEAM_RUNTIME="1", PROTON_VERB="waitforexitandrun")
    cmd = [PROTON, "run", EXE] + ARGS

# 3b) optional timed input injection so a title can be driven past its menu into
#     REAL gameplay (Game Mode has no operator). AGFX_INPUT is a comma list of
#     "t:key" (xdotool key name, e.g. Return/space) or "t:click@X,Y". Needs the
#     title on Xwayland (set AGFX_SDL_X11=1 to force SDL_VIDEODRIVER=x11). Sends
#     via XTEST to the focused window, so no window lookup is required.
if os.environ.get("AGFX_SDL_X11") == "1":
    env["SDL_VIDEODRIVER"] = "x11"
INPUT = os.environ.get("AGFX_INPUT", "").strip()

def _xauth():
    if os.environ.get("XAUTHORITY"):
        return os.environ["XAUTHORITY"]
    for pat in ("/run/user/1000/*Xauthority*", "/run/user/1000/.mutter-Xwaylandauth*",
                "/home/deck/.Xauthority"):
        g = glob.glob(pat)
        if g:
            return g[0]
    return None

def _inject(seq, start):
    if not seq:
        return
    ie = dict(os.environ)
    ie.setdefault("DISPLAY", ":0")
    ie.setdefault("XDG_RUNTIME_DIR", "/run/user/1000")
    xa = _xauth()
    if xa:
        ie["XAUTHORITY"] = xa
    print(f"[input] xauth={xa} display={ie['DISPLAY']}", flush=True)
    for item in seq.split(","):
        item = item.strip()
        if not item:
            continue
        t, _, action = item.partition(":")
        try:
            target = start + float(t)
            while time.time() < target and proc.poll() is None:
                time.sleep(0.2)
            if proc.poll() is not None:
                return
            if action.startswith("click@"):
                x, y = action[6:].split(",")
                subprocess.run(["xdotool", "mousemove", x.strip(), y.strip(),
                                "click", "1"], timeout=10, env=ie,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                subprocess.run(["xdotool", "key", "--clearmodifiers", action],
                               timeout=10, env=ie, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
            print(f"[input] t={t}s action={action}", flush=True)
        except Exception as e:
            print(f"[input] err {item}: {e}", flush=True)

def _start_input():
    if INPUT:
        threading.Thread(target=_inject, args=(INPUT, time.time()), daemon=True).start()

th = threading.Thread(target=sampler, daemon=True)
th.start()
t0 = time.time()
log = open(f"/home/deck/titlebench_{TAG}.log", "w")
proc = subprocess.Popen(cmd, cwd=os.path.dirname(EXE), env=env,
                        stdout=log, stderr=subprocess.STDOUT,
                        preexec_fn=os.setsid)
_start_input()
deadline = time.time() + DWELL
while time.time() < deadline and proc.poll() is None:
    time.sleep(1.0)
killed = False
if proc.poll() is None:
    killed = True
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        pass
    try:
        proc.wait(timeout=20)
    except Exception:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            pass
_reap_game()  # reap detached renderer BEFORE flushing, or it pollutes the CSV
dt = time.time() - t0
time.sleep(2.0)  # let MangoHud flush its CSV
stop.set()
th.join(1)
avg = lambda xs: round(sum(xs) / len(xs), 2) if xs else None
print(f"[run] rc={proc.returncode} killed={killed} wall={dt:.1f}s "
      f"power={avg(s['pw'])}W max_temp={round(max(s['tm']), 1) if s['tm'] else None}C "
      f"avg_util={avg(s['ut'])}%", flush=True)

# 4) trailing-window frame stats from the newest MangoHud CSV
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
        total = sum(ft) / 1000.0
        acc, start = 0.0, 0
        for i in range(len(ft) - 1, -1, -1):
            acc += ft[i] / 1000.0
            if acc >= ANALYZE:
                start = i
                break
        w = ft[start:]
        n = len(w)
        ss = sorted(w)
        med = ss[n // 2]
        dur = sum(w) / 1000.0
        p = lambda frac: ss[min(n - 1, int(n * frac))]
        stut = 100.0 * sum(1 for f in w if f > 1.5 * med) / n
        print(f"[mh2] n={n} window_s={dur:.1f} avg_fps={n/dur:.1f} median_ft={med:.2f}ms "
              f"p99_ft={p(0.99):.2f}ms ({p(0.99)/med:.2f}x) "
              f"p99.9_ft={p(0.999):.2f}ms ({p(0.999)/med:.2f}x) hitch%={stut:.1f}",
              flush=True)
        print(f"[csv] {csvs[-1]} total_s={total:.1f}", flush=True)
    else:
        print("[mh2] csv present but no frametime rows", flush=True)
else:
    print("[mh2] no MangoHud CSV found", flush=True)
