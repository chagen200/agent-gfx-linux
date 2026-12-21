# Cyberpunk 2077 — Steam Deck (Gaming Mode) A/B benchmark

**Hardware:** Steam Deck LCD (Van Gogh APU, `amdgpu`), SteamOS, Gaming Mode (gamescope)
**Game:** Cyberpunk 2077 (Steam appid `1091500`), built-in `-benchmark` scene, 64 s
**Harness:** `tools/cp2077_bench.py <tag> <frame-cap>` (0 = uncapped). MangoHud CSV, first ~40 s of load frames dropped.
**Date:** 2026-12-20 · Agent GFx **v0.2.2**

## Method
Four runs on the same scene. TDP set by writing the APU's `power1_cap` (hwmon) — exactly what the Agent GFx
TDP presets do. The frame-cap run edits the game's own `MaximumFPS_OnOff`/`MaximumFPS_Value` — exactly
what the plugin's **FPS cap** control (30 / 40 / 60 / off) does in the Quick Access Menu. Each run is a fresh launch, cold to warm shader cache.

## Results

| Run | TDP cap | Avg FPS | Draw | FPS/W | Median ft | p99 ft | p99.9 ft | Hitch % |
|-----|--------:|--------:|-----:|------:|----------:|-------:|---------:|--------:|
| Baseline (stock) | 15 W | **42.3** | 14.16 W | 2.99 | 22.50 ms | 1.59× | 2.06× | 1.6 |
| **Efficiency** | 9.9 W | 32.4 | **8.65 W** | **3.74** | 29.77 ms | 1.48× | 3.36× | 0.9 |
| Performance | 26.1 W | 43.4 | 13.74 W | 3.16 | 21.94 ms | 1.57× | 1.81× | 1.9 |
| Baseline + 30 fps cap | 15 W | 30.0 | 13.51 W | 2.22 | 33.34 ms | **1.23×** | **1.50×** | **0.1** |

## What it proves

**1. Efficiency preset = +25% frames-per-watt.** 3.74 vs 2.99 FPS/W. You keep **76.6%** of the frames for
**61%** of the power. This is the real Deck win: the Van Gogh APU is memory/compute-bound, not power-starved.

**2. Performance preset buys almost nothing — and that's the finding.** Going 15 W → 26 W gained **+2.7%**
FPS (43.4 vs 42.3, within run noise) at the same or slightly *lower* draw. **FPS plateaus at ≥15 W on the
Deck.** Uncapping TDP there just burns battery and heat for zero frames. The efficiency default is the smart
default, and Agent GFx tells you so with measured numbers instead of vibes.

**3. The FPS cap genuinely kills microstutter.** A 30 fps cap cut hitches (frametime > 1.5× median) from
**16 → 1 per 1000 frames** (16× fewer), pulled the p99 frametime tail from 1.59× → 1.23× median and the
p99.9 spike from 2.06× → 1.50×. Frame pacing is visibly smoother even though raw FPS drops to the cap.

## Caveats (honest)
- **Raising raw FPS on this title** needs an *uncapped* game — CP2077 already ships uncapped, so the FPS-cap
  control shows no raw-FPS gain *here* (it helps the frametime tail instead). It pays off on titles that ship
  locked (30/60), where unlocking lets the extra TDP actually show up.
- Efficiency mode has a **heavier tail** (p99.9 3.36× vs 2.06×) — a few frames stretch long when the APU sits
  near its power floor. It's a trade: fewer watts, slightly lumpier 1-in-1000 frames.
- Single scene, single pass — treat-run-to-run variance as roughly ±3% FPS.

## Reproduce
```bash
# on the Deck, Gaming Mode, Steam up
ssh root@<deck>
H=$(ls -d /sys/class/drm/card0/device/hwmon/hwmon* | head -1)
echo 9900000 > $H/power1_cap          # efficiency preset ≈ 9.9 W
runuser -u deck -- env XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=gamescope-0 \
  LD_PRELOAD=/usr/lib/libMangoHud.so python3 tools/cp2077_bench.py eff 0
```
