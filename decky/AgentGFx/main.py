"""Agent GFx — Decky Loader plugin backend.

Runs as root (plugin_loader), so it reads GPU telemetry, writes the TDP
(`power1_cap`) and edits game configs directly. Works on any AMD handheld
(Steam Deck / ROG Ally / Legion Go) — all expose the same amdgpu sysfs.

Self-contained: pure sysfs, no deps.
"""
import glob
import json
import os
import platform
import re
import subprocess

APP_DIR = "/home/deck/agent-gfx-linux"
APP_PY = APP_DIR + "/.venv/bin/python"
DEV = "/sys/class/drm/card0/device"
STEAM_ROOTS = [
    "/home/deck/.steam/steam",
    "/home/deck/.local/share/Steam",
    "/home/deck/.var/app/com.valvesoftware.Steam/.local/share/Steam",
]
PROFILE_DIR = "/home/deck/.config/agentgfx"
PROFILE_FILE = PROFILE_DIR + "/profiles.json"

DEVICE_NAMES = {
    "1002:163f": "Steam Deck (Van Gogh)",
    "1002:1435": "Steam Deck OLED (Sephiroth)",
    "1002:150e": "ROG Ally (Z1)",
    "1002:15bf": "Z1 Extreme (Ally / Legion Go)",
    "1002:164e": "Radeon 680M",
    "1002:15d8": "Radeon Vega",
}
# Fraction of the [min, max] TDP span per preset. Tuned against the *clamped*
# floor (MIN_CAP_W = 3 W): on a 3-29 W Deck these land at ~9.9 / 15.1 / 26.1 W.
MODE_FRAC = {"efficiency": 0.265, "balanced": 0.465, "performance": 0.888}

# Never offer a "TDP" below this. Some amdgpu boards report power1_cap_min = 0,
# which would let the UI hand a user a 0 W setting (screen pins off / hangs).
# Steam Deck's own minimum is 3 W.
MIN_CAP_W = 3.0
MODE_DESC = {
    "efficiency": "Longest battery, coolest, quietest",
    "balanced": "Good FPS with sane power (recommended)",
    "performance": "Max FPS - runs hotter and louder",
}
_HAS_ADAPTER = {"1091500"}  # games with a frame-cap adapter

# Processes under steamapps/common that are NOT the game: the Proton wrapper
# and the Steam Linux Runtime start before the game, so a naive "first match"
# scan mis-detects them (and then FPS-cap unlock fails on "Proton 11.0").
_TOOL_PREFIXES = (
    "Proton", "SteamLinuxRuntime", "Steamworks", "Steam Controller", "SteamVR",
)


# --- sysfs ---------------------------------------------------------------- #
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


def _pci():
    try:
        for line in open(DEV + "/uevent").read().splitlines():
            if line.startswith("PCI_ID="):
                return line.split("=", 1)[1].strip().lower()
    except Exception:
        pass
    return None


def _device_name():
    try:
        v = open(DEV + "/product_name").read().strip()
        if v:
            return v
    except Exception:
        pass
    pci = _pci()
    if pci:
        return DEVICE_NAMES.get(pci, "AMD handheld (" + pci + ")")
    return "AMD GPU"


def _tdp_range():
    hw = _hwmon()
    if not hw:
        return (None, None, None)
    f = lambda v: round(v / 1e6, 1) if v is not None else None
    lo = f(_ri(hw + "/power1_cap_min"))
    hi = f(_ri(hw + "/power1_cap_max"))
    cur = f(_ri(hw + "/power1_cap"))
    if lo is None or lo < MIN_CAP_W:
        lo = MIN_CAP_W
    if hi is not None and hi < lo:
        hi = lo
    return (lo, hi, cur)


def _set_tdp_w(watts):
    hw = _hwmon()
    if not hw:
        return False
    lo = _ri(hw + "/power1_cap_min") or 0
    hi = _ri(hw + "/power1_cap_max") or 0
    lo = max(lo, int(MIN_CAP_W * 1_000_000))
    uw = int(float(watts) * 1_000_000)
    if hi and uw > hi:
        uw = hi
    if uw < lo:
        uw = lo
    try:
        with open(hw + "/power1_cap", "w") as fh:
            fh.write(str(uw))
        return True
    except Exception:
        return False


def _deck_ids():
    try:
        s = os.stat("/home/deck")
        return s.st_uid, s.st_gid
    except Exception:
        return 1000, 1000


def _chown_deck(path):
    try:
        uid, gid = _deck_ids()
        os.chown(path, uid, gid)
    except Exception:
        pass


# --- Steam / game detection ----------------------------------------------- #
def _steam_libs():
    libs = []
    for root in STEAM_ROOTS:
        if os.path.isdir(root + "/steamapps"):
            libs.append(root)
        try:
            txt = open(root + "/steamapps/libraryfolders.vdf", errors="ignore").read()
            for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                if os.path.isdir(m.group(1) + "/steamapps"):
                    libs.append(m.group(1))
        except Exception:
            pass
    seen, out = set(), []
    for x in libs:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _manifests():
    out = {}
    for lib in _steam_libs():
        for m in glob.glob(lib + "/steamapps/appmanifest_*.acf"):
            try:
                txt = open(m, errors="ignore").read()
                appid = re.search(r"appmanifest_(\d+)\.acf", m).group(1)
                name = re.search(r'"name"\s+"([^"]+)"', txt)
                inst = re.search(r'"installdir"\s+"([^"]+)"', txt)
                out[appid] = {
                    "appid": appid,
                    "name": name.group(1) if name else "?",
                    "installdir": inst.group(1) if inst else "",
                    "lib": lib,
                }
            except Exception:
                pass
    return out


def _env_gameid(pid):
    """SteamGameId from a process env — authoritative, works even though every
    wine process's exe is the Proton preloader, not the game."""
    try:
        env = open("/proc/%s/environ" % pid, "rb").read().decode("utf-8", "replace")
    except Exception:
        return None
    for kv in env.split("\0"):
        if kv.startswith("SteamGameId="):
            v = kv.split("=", 1)[1].strip()
            if v.isdigit():
                return v
    return None


def _proc_blob(pid):
    parts = []
    for link in ("exe", "cwd"):
        try:
            parts.append(os.readlink("/proc/%s/%s" % (pid, link)))
        except Exception:
            pass
    try:
        parts.append(open("/proc/%s/cmdline" % pid, "rb").read().replace(b"\0", b" ").decode("utf-8", "replace"))
    except Exception:
        pass
    return " ".join(parts).replace("\\", "/")


def _running_game():
    manifests = _manifests()
    cands = {}
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        # 1) authoritative: the app id Steam stamped into the process env
        gid = _env_gameid(pid)
        if gid:
            m = manifests.get(gid)
            if m and not m["installdir"].startswith(_TOOL_PREFIXES):
                cands[gid] = m
            continue
        # 2) fallback for non-Steam launches: game dir in cmdline/cwd (exe is
        #    always the Proton preloader, so it is useless here)
        blob = _proc_blob(pid)
        if "steamapps/common/" not in blob:
            continue
        inst = blob.split("steamapps/common/", 1)[1].split("/", 1)[0]
        if inst.startswith(_TOOL_PREFIXES):
            continue
        for m in manifests.values():
            if m["installdir"] and m["installdir"] == inst:
                cands[m["appid"]] = m
    if not cands:
        return None
    # Prefer the app we have a frame-cap adapter for; tooling is filtered above.
    for a in _HAS_ADAPTER:
        if a in cands:
            return cands[a]
    return next(iter(cands.values()))


# --- per-game profiles ---------------------------------------------------- #
def _load_profiles():
    try:
        return json.load(open(PROFILE_FILE))
    except Exception:
        return {}


def _save_profile(appid, profile):
    try:
        os.makedirs(PROFILE_DIR, exist_ok=True)
        _chown_deck(PROFILE_DIR)
        p = _load_profiles()
        p[appid] = profile
        with open(PROFILE_FILE, "w") as fh:
            json.dump(p, fh, indent=2)
        _chown_deck(PROFILE_FILE)
    except Exception:
        pass


# --- game config adapters (unlock the FPS cap) ---------------------------- #
_CP_SETTINGS = ("pfx/drive_c/users/steamuser/AppData/Local/CD Projekt Red/"
                "Cyberpunk 2077/UserSettings.json")


def _cyberpunk_settings(appid):
    for lib in _steam_libs():
        f = "%s/steamapps/compatdata/%s/%s" % (lib, appid, _CP_SETTINGS)
        if os.path.exists(f):
            return f
    return None


_CP_FPS_OFF = 240  # value written when a cap is disabled (the game ignores it)


def _write_fps_cap(appid, fps):
    """Set or clear a known game's internal frame cap. Best-effort, root-safe.

    fps > 0 sets the cap to that value; fps == 0 (or None) clears it. Returns
    the value actually written, or None when the game has no adapter / the
    settings file or keys were not found - so callers never report success on a
    silent no-op.
    """
    if appid != "1091500":  # Cyberpunk 2077 - only adapter shipped today
        return None
    f = _cyberpunk_settings(appid)
    if not f:
        return None
    on = bool(fps)
    want = int(fps) if on else _CP_FPS_OFF
    try:
        cfg = json.load(open(f, encoding="utf-8-sig"))
        found = False
        for grp in cfg.get("data", []):
            for opt in grp.get("options", []):
                if opt.get("name") == "MaximumFPS_OnOff":
                    found = True
                    opt["value"] = on
                elif opt.get("name") == "MaximumFPS_Value":
                    found = True
                    opt["value"] = want
        if not found:
            return None  # schema didn't match - do NOT claim success
        with open(f, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, indent=4)
        _chown_deck(f)  # game runs as deck - keep it writable
        return want
    except Exception:
        return None


def _unlock_fps_cap(appid):
    """Remove a known game's frame cap (used by one-tap Optimize)."""
    return _write_fps_cap(appid, 0) is not None


def _read_fps_cap(appid):
    """Current frame cap: an int when enabled, 0 when off, None if unknown."""
    if appid != "1091500":
        return None
    f = _cyberpunk_settings(appid)
    if not f:
        return None
    try:
        cfg = json.load(open(f, encoding="utf-8-sig"))
        on = val = None
        for grp in cfg.get("data", []):
            for opt in grp.get("options", []):
                if opt.get("name") == "MaximumFPS_OnOff":
                    on = opt.get("value")
                elif opt.get("name") == "MaximumFPS_Value":
                    val = opt.get("value")
        if on is None:
            return None
        if not on:
            return 0
        return int(val) if isinstance(val, (int, float)) else None
    except Exception:
        return None


# --- status --------------------------------------------------------------- #
def _status():
    hw = _hwmon()

    def r(name):
        return _ri(os.path.join(hw, name)) if hw else None

    pw, temp = r("power1_average"), r("temp1_input")
    lo, hi, cur = _tdp_range()
    vram = _ri(DEV + "/mem_info_vram_total")
    gtt = _ri(DEV + "/mem_info_gtt_total")
    used = (_ri(DEV + "/mem_info_vram_used") or 0) + (_ri(DEV + "/mem_info_gtt_used") or 0)
    total = (vram or 0) + (gtt or 0) if (gtt or 0) > (vram or 0) else (vram or 0)
    writable = bool(hw and os.access(hw + "/power1_cap", os.W_OK))
    game = _running_game()
    prof = (_load_profiles().get(game["appid"]) or {}) if game else {}
    return {
        "vendor": "amd",
        "name": _device_name(),
        "driver": "amdgpu",
        "kernel": platform.release(),
        "temp_c": round(temp / 1000.0, 1) if temp is not None else None,
        "power_w": round(pw / 1e6, 2) if pw is not None else None,
        "tdp_w": cur,
        "tdp_min_w": lo,
        "tdp_max_w": hi,
        "util_pct": _ri(DEV + "/gpu_busy_percent"),
        "vram_used_mb": used // (1024 * 1024) if used else None,
        "vram_total_mb": total // (1024 * 1024) if total else None,
        "caps": {"power_limit": writable},
        "game": ({
            "mode": prof.get("mode"),
            "appid": game["appid"],
            "name": game["name"],
            "adapter": game["appid"] in _HAS_ADAPTER,
            "has_profile": game["appid"] in _load_profiles(),
            "fps_cap": _read_fps_cap(game["appid"]) if game["appid"] in _HAS_ADAPTER else None,
        } if game else None),
    }


class Plugin:
    async def get_status(self):
        return _status()

    async def set_tdp(self, watts):
        if not _set_tdp_w(watts):
            return {"ok": False, "error": "no hwmon / not writable"}
        return {"ok": True, "tdp_w": _tdp_range()[2]}

    async def optimize(self, mode="balanced"):
        lo, hi, _ = _tdp_range()
        applied = None
        if hi:
            span = (hi or 0) - (lo or 0)
            applied = round((lo or 0) + span * MODE_FRAC.get(mode, 0.52), 1)
            if not _set_tdp_w(applied):
                applied = None
        game = _running_game()
        unlocked = False
        if game:
            unlocked = _unlock_fps_cap(game["appid"])
            _save_profile(game["appid"], {"mode": mode, "tdp_w": applied})
        return {
            "ok": True,
            "mode": mode,
            "desc": MODE_DESC.get(mode, ""),
            "tdp_w": applied,
            "game": game["name"] if game else None,
            "unlocked_fps_cap": unlocked,
        }

    async def apply_profile(self):
        game = _running_game()
        if not game:
            return {"ok": False, "error": "No game running"}
        prof = _load_profiles().get(game["appid"])
        if not prof:
            return {"ok": False, "error": "No saved profile for " + game["name"]}
        if prof.get("tdp_w"):
            _set_tdp_w(prof["tdp_w"])
        unlocked = _unlock_fps_cap(game["appid"])
        return {"ok": True, "game": game["name"], "tdp_w": prof.get("tdp_w"),
                "mode": prof.get("mode"), "unlocked_fps_cap": unlocked}

    async def unlock_fps(self):
        game = _running_game()
        if not game:
            return {"ok": False, "error": "No game running"}
        if not _unlock_fps_cap(game["appid"]):
            return {"ok": False, "error": "No FPS-cap profile for " + game["name"] + " yet"}
        return {"ok": True, "game": game["name"], "unlocked_fps_cap": True}

    async def set_fps_cap(self, fps):
        """Set (fps 1-240) or clear (0) the running game's internal frame cap."""
        game = _running_game()
        if not game:
            return {"ok": False, "error": "No game running"}
        if game["appid"] not in _HAS_ADAPTER:
            return {"ok": False, "error": "No frame-cap profile for " + game["name"] + " yet"}
        try:
            fps = int(fps)
        except (TypeError, ValueError):
            return {"ok": False, "error": "fps must be a number"}
        if fps < 0 or fps > 240:
            return {"ok": False, "error": "fps must be 0 (off) or 1-240"}
        written = _write_fps_cap(game["appid"], fps)
        if written is None:
            return {"ok": False, "error": "Could not write " + game["name"] + " settings"}
        return {"ok": True, "game": game["name"], "fps_cap": written if fps else 0}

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
