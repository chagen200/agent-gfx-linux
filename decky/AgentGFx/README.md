# Agent GFx — Steam Deck plugin

Local GPU autopilot for handhelds, right in the Quick Access Menu. No terminal,
no config files — live telemetry, one-tap tuning, a real FPS-cap control and a
built-in benchmark.

## Install (one tap)

1. Open **Decky Loader** in Gaming Mode (the plug icon in the Quick Access Menu).
2. **⚙ Settings → Custom Store** → paste this URL and add it:

   ```
   https://raw.githubusercontent.com/chagen200/agent-gfx-linux/master/decky/store/plugins.json
   ```

3. Open the **Store** tab, find **Agent GFx** and tap **Install**. It appears in
   the Quick Access Menu immediately — no reboot, no CLI.

That's the whole install. Updates arrive the same way: Decky shows a new version
in the store and you tap **Update**. To pin a version offline instead, download
`AgentGFx-decky.zip` from the latest release and use
**⚙ Settings → Developer → Install Plugin from ZIP**.

## What you get

- **Live telemetry** — temp, package power, GPU utilisation and VRAM, refreshing
  every 1.5 s.
- **One-tap optimize** — Battery / Balanced / Performance presets that apply a
  sensible TDP (and clear a known game's frame cap) in a single tap.
- **Power (TDP)** — tap 4–25 W to set the APU power limit directly.
- **FPS cap** — set **30 / 40 / 60 fps** or **Off** for the running game.
  Capping smooths the frametime tail and cuts microstutter on handhelds.
- **FPS benchmark** — a quick baseline-vs-tuned synthetic test.

## Requirements

- Steam Deck, ROG Ally, Legion Go or any AMD handheld on a recent kernel
  (`amdgpu` + `hwmon` power rail). Non-AMD features fall back gracefully.
- SteamOS / Bazzite with **Decky Loader** installed.

## Notes

- Per-game frame caps are **best-effort adapters** for titles the plugin has
  been taught (Cyberpunk 2077 today); more ship over time. For other games the
  TDP and telemetry controls still work.
- TDP is written to the standard `amdgpu` `power1_cap` rail, so it targets any
  modern AMD handheld — not just the Deck.

MIT-licensed. Version lives in `plugin.json` / `package.json`; the release
artifact is built deterministically by `tools/build_decky_zip.py`.
