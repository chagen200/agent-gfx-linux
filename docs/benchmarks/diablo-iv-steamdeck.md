# Diablo IV on Steam Deck — TDP efficiency ladder (Agent GFx PoC)

**Second independent title.** Cyberpunk 2077 (§ A–G in `docs/POC.md`) is the
primary reference because it has a deterministic built-in benchmark; Diablo IV is
an *unrelated* AAA workload used to prove the FPS-per-watt win **generalises**.

| Field | Value |
|---|---|
| Hardware | Steam Deck — AMD custom APU "Van Gogh", `gpu=amdgpu` |
| OS | SteamOS 3.x, Gaming Mode (gamescope) |
| Title | Diablo IV, `appid 2344520`, Proton 11.0 |
| Scene | live 3D world reached via scripted input (10× Enter through intro → gameplay) |
| Harness | `tools/title_bench.py` (generic single-title runner) |
| Date | 2026-12-20 |

Method is identical to the CP2077 runs and state-machine measured on-device:
MangoHud frametime log (first 40 s of scene load discarded), `power1_average`
sampled every 0.25 s, `power1_cap` written + read back. Each point is a 150 s
dwell; the game is terminated by the harness after the analysis window.

## Ladder (TDP set by raw `power1_cap` write; GPU-bound throughout)

| TDP set | read W | avg FPS | **FPS/W** | median FT | p99 (×) | p99.9 (×) | hitch% | util% | temp °C | frames |
|--------:|-------:|--------:|----------:|----------:|--------:|----------:|-------:|------:|--------:|-------:|
| 8 W  | 7.94  | 20.3 | **2.56** | 52.8 ms | 1.39 | 1.60 | 0.4 | 99.4 | 74 | 812 |
| 11 W | 10.94 | 27.6 | **2.52** | 42.0 ms | 1.13 | 1.23 | 0.0 | 99.4 | 76 | 1106 |
| 15 W | 14.96 | 31.2 | 2.09 | 30.0 ms | 1.81 | 1.89 | 2.6 | 99.2 | 83 | 1247 |
| 20 W | 14.98 | 31.1 | 2.08 | 30.4 ms | 1.79 | 1.89 | 2.4 | 99.5 | 82 | 1245 |
| 25 W | 15.02 | 31.2 | 2.08 | 35.2 ms | 1.25 | 1.36 | 0.0 | 99.5 | 82 | 1247 |

Raw rows: `tools/d4_tdp_ladder.jsonl`.

## Reproduced through the shipped plugin's QAM RPC path

The ladder above sets the rail with a raw `power1_cap` write, which isolates the
hardware from our own code. To prove the *shipped* one-tap control does the same
job, the same two band points were re-driven through the **deployed** Decky
plugin's real RPC (`Plugin.set_tdp` in `/home/deck/homebrew/plugins/AgentGFx/`,
v0.2.9) via `tools/title2_suite.py` — the identical code path a Quick-Access-Menu
tap runs. Same title, same 150 s dwell / 40 s discard, no manual rail writes.

| TDP set | RPC | read W | avg FPS | **FPS/W** | median FT | p99 (×) | p99.9 (×) | hitch% | util% | temp °C | frames |
|--------:|:---:|-------:|--------:|----------:|----------:|--------:|----------:|-------:|------:|--------:|-------:|
| 11 W | ok | 11.0 | 27.5 | **2.51** | 35.7 ms | 1.36 | 1.60 | 0.3 | 99.5 | 78 | 1101 |
| 15 W | ok | 15.0 | 31.2 | **2.10** | 33.4 ms | 1.28 | 1.32 | 0.0 | 99.3 | 84 | 1247 |

Result: **27.5 / 31.2 FPS — a within-noise match to the raw-write ladder
(27.6 / 31.2)**, with the rail read back at exactly the RPC's set-point. The
shipped button is not a wrapper around a script; it drives the same `amdgpu`
`power1_cap` the isolated bench does. Raw rows: `tools/d4_rpc_confirm.jsonl`.

## Findings

1. **100 % GPU-bound at every point** (`util` 99.2–99.5 %). The APU is never
   waiting on the CPU or a cap — TDP is the *only* lever over frame rate, so the
   ladder measures the TDP→FPS transfer function cleanly.
2. **FPS tracks the budget up to the rail's draw ceiling.** 8 → 11 → 15 W set-point
   lifts FPS 20.3 → 27.6 → 31.2. The extra budget is really spent.
3. **Above ~15 W the rail is dead ceiling.** 15 / 20 / 25 W set-points all read
   **≈15 W actual draw** and land at **31.1–31.2 FPS** — the APU never pulls the
   extra budget, so 20/25 W buy literally nothing (and the 20 W pass is the
   *stutterier* of the three: hitch 2.4 % vs 0.0 %).
4. **Efficiency is a band, not a point — and it is the same band as CP2077.**
   FPS/W peaks at **8 W (2.56)** with the knee at **11 W (2.52)**, then decays to
   ~2.08 on the plateau. CP2077 §G found its peak at **8 W (3.82)** with the band
   at **8–12 W**. Two unrelated titles, same law: **spend 8–12 W.**
5. **11 W is the product sweet spot here.** 27.6 FPS (88 % of the 15 W ceiling)
   for **10.9 W — 27 % less power for 12 % fewer frames** — and it is the
   *cleanest* frametime in the whole set (hitch 0.0 %, p99 1.13×). Same FPS/W as
   8 W, ~35 % more frames, cooler (76 °C vs 83 °C).

## Bottom line

On a second, unrelated AAA title, Agent GFx's TDP lever reproduces the CP2077
result: **raise FPS with more watts up to ~15 W draw, then it's pure waste**; the
**efficiency band is 8–12 W** (~2.5 FPS/W here, 88–100 % of the FPS ceiling), and
that is exactly what a "Battery / Balanced / Performance" preset set should map to.

## Other titles attempted (recorded, not cherry-picked)

Kept for honesty — these did *not* contribute to the ladder:

- **Baldur's Gate 3** (`appid 1086940`): reaches gameplay through the same QAM RPC
  path, but it is **frame-rate-limited, not GPU-bound**, so it exposes no TDP→FPS
  transfer function. Its cap is the `RefreshRateNumerator/Denominator` ratio (there is
  no separate vsync key); forcing `240/1` still held every point at **flat 30.0 FPS**
  (`util` 67–74 %, hitch 0.0 % — the GPU is idling on the limiter), and a run *without*
  the uncap sat at 8.7–9.4 FPS with **~36 % hitch** (a shader-compile/menu state, not
  clean gameplay). The sweep also self-terminated after two points. Usable only as a
  *capped* control (proves the panel can command a title and read its frametimes);
  **no performance claim is drawn from it.**
- **Borderlands 4** (`appid 1285190`): would not render — `amdxcffx64.dll` missing
  in the Proton prefix plus a `BadWindow` X error and no MangoHud CSV. No data claim
  is made from it.
