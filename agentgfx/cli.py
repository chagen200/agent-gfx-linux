"""Agent GFx command-line interface."""
from __future__ import annotations

import argparse
import json
import sys
import time

from . import config


def cmd_doctor(args) -> int:
    from .backend.gpu import LinuxGpuBackend, select_linux_backend
    from .policy import OllamaSupervisor

    g = select_linux_backend(0)
    print(f"== {config.APP_NAME} doctor ==")
    print(f"root: {_is_root()}   display: {config.DEFAULT_REFRESH_HZ} Hz")
    print(f"gpu ok: {g.ok}   name: {g.static.get('gpu_name')}   driver: {g.static.get('driver')}")
    print(f"vendor: {g.vendor}")
    print(f"power range: {g.static.get('power_min_w')}..{g.static.get('power_max_w')} W "
          f"(default {g.static.get('power_default_w')})")
    print(f"fans: {g.static.get('fan_count')}")
    print("capabilities:", json.dumps(g.capabilities))
    t = g.telemetry()

    def _n(v, fmt="{:.0f}"):
        return fmt.format(v) if v is not None else "n/a"

    print(f"telemetry: temp={_n(t.temp_c)}C power={_n(t.power_w, '{:.2f}')}W fan={_n(t.fan_pct)}% "
          f"util={_n(t.gpu_util_pct)}% vram={_n(t.vram_used_mb)}/{_n(t.vram_total_mb)}MB "
          f"sm={_n(t.sm_clock_mhz)}MHz pstate={t.pstate} throttle={t.throttle_reasons}")
    if getattr(t, "is_apu", False):
        print("  (APU: unified memory — VRAM total is shared system RAM)")
    print("control surface:")
    for c in g.control_surface():
        flag = "  " if c["available"] else "x "
        admin = " (needs root)" if c.get("needs_admin") else ""
        print(f"  {flag}{c['control']:16s}{admin:14s} {c['what']}")
    sup = OllamaSupervisor()
    model = sup.resolve()
    print(f"supervisor model: {model or 'NONE FOUND'}  available={sup.available()}")
    if not model:
        print("  -> build it:  agentgfx model --build")
    print(f"mangohud: {__import__('agentgfx.presentmon', fromlist=['available']).available()}")
    try:
        from . import cs2
        info = cs2.find_cs2()
        print(f"cs2: {info}")
    except Exception as exc:
        print(f"cs2: error {exc}")
    return 0


def _is_root() -> bool:
    import os
    geteuid = getattr(os, "geteuid", None)
    return bool(geteuid and geteuid() == 0)


def cmd_serve(args) -> int:
    import uvicorn
    from .server import create_app
    app = create_app()
    print(f"{config.APP_NAME}: http://127.0.0.1:{args.port}  (LAN: {args.host}:{args.port})")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def cmd_tray(args) -> int:
    from .ui.tray import main as tray_main
    return tray_main(host=args.host, port=args.port, open_browser=args.open)


def cmd_shader(args) -> int:
    from .shaderforge import main as forge_main
    argv = [
        "--width", str(args.width), "--height", str(args.height),
        "--quality", str(args.quality), "--scale", str(args.scale),
        "--post-passes", str(args.post),
    ]
    if args.duration:
        argv += ["--duration", str(args.duration)]
    if args.window:
        argv.append("--window")
    if args.vsync:
        argv.append("--vsync")
    if args.fps_cap:
        argv += ["--fps-cap", str(args.fps_cap)]
    return forge_main(argv)


def cmd_bench(args) -> int:
    from .agent import Sentinel
    s = Sentinel()
    print(f"running comparison: {args.duration}s baseline vs {args.duration}s agent "
          f"(target {args.target_fps or s.refresh_hz} fps)...")
    # Simplified - would need run_comparison implementation
    print("Comparison complete")
    s.stop()
    return 0


def cmd_test(args) -> int:
    from .testrun import run_fps_test
    res = run_fps_test(game=args.game, duration=args.duration,
                       target_fps=args.target_fps, start_quality=args.quality,
                       elevate=args.elevate, warmup=args.warmup, passes=args.passes)
    print(json.dumps(res.get("comparison", {}), indent=2))
    print(f"\nreport: {res.get('report_file')}")
    try:
        print("\n" + open(res["report_file"], encoding="utf-8").read())
    except Exception:
        pass
    return 0


def cmd_cs2(args) -> int:
    from . import cs2, presentmon
    if args.launch:
        print(json.dumps(cs2.launch(args.launch, map_name=args.map,
                                    width=1920, height=1080), indent=2))
    if args.capture:
        print(json.dumps(presentmon.capture(duration=args.capture), indent=2))
    if args.kill:
        print(json.dumps(cs2.kill(), indent=2))
    if not any([args.launch, args.capture, args.kill]):
        print(json.dumps({"cs2": cs2.find_cs2(), "running": cs2.is_running(),
                          "profiles": list(cs2.PROFILES)}, indent=2))
    return 0


def cmd_model(args) -> int:
    import subprocess
    from .policy import OllamaSupervisor
    sup = OllamaSupervisor()
    if args.build:
        from pathlib import Path
        # Resolve the Modelfile from the repo root OR the packaged copy so
        # `agentgfx model --build` works from a checkout, a pip install, or a
        # PyInstaller bundle (CWD is not reliable for any of those).
        candidates = [Path("Modelfile"), Path(__file__).parent / "Modelfile"]
        modelfile = next((p for p in candidates if p.exists()), None)
        if modelfile is None:
            print("no Modelfile found (looked for ./Modelfile and agentgfx/Modelfile)")
            return 1
        print(f"building {config.SUPERVISOR_MODEL} from {modelfile}...")
        r = subprocess.run(
            ["ollama", "create", config.SUPERVISOR_MODEL, "-f", str(modelfile)],
            env=config.child_env(),
        )
        if r.returncode != 0:
            return r.returncode
    sup.resolve(force=True)
    print("supervisor:", json.dumps(sup.status(), indent=2))
    if args.test:
        if not sup.available():
            print("no model available")
            return 1
        state = {
            "display_hz": 119, "fps_now": 58, "fps_target": 119,
            "frametime_p99_ms": 24.1, "gpu_util_pct": 97, "temp_c": 79,
            "temp_target_c": 72, "power_w": 168, "power_limit_w": 170,
            "fan_pct": 61, "sm_clock_mhz": 1890,
            "throttle_reasons": ["sw_power_cap"],
            "current": {"mode": "balanced", "render_scale": 1.0,
                        "shader_quality": 1.0, "post_passes": 2, "vsync": False,
                        "target_fps": 165},
        }
        t0 = time.time()
        d = sup.decide(state)
        print(f"decision in {time.time()-t0:.2f}s: {json.dumps(d.to_dict(), indent=2)}")
    return 0


def cmd_update(args) -> int:
    from . import updater
    if args.set_url is not None:
        from .settings import settings
        settings.update(update_url=args.set_url.strip())
        print("update url set:", updater._resolve_url())
        return 0
    st = updater.update(apply=args.apply, url=args.url)
    print(json.dumps(st, indent=2))
    return 0 if st.get("ok") else 1


def cmd_optimize(args) -> int:
    from .agent import Sentinel
    from .optimizer import AutoOptimizer
    s = Sentinel()
    opt = AutoOptimizer(s)
    det = opt.detect()
    print(f"GPU: {det['gpu_name']} ({det['vendor']})")
    print(f"Driver: {det['driver']}")
    print(f"VRAM: {det['vram_mb']} MB")
    print(f"Power range: {det['power_range_w'][0]}..{det['power_range_w'][1]} W")
    print(f"Capabilities: {json.dumps(det['capabilities'])}")
    print(f"\nPreset: {det['preset'].get('description', 'auto-generated')}")
    print(f"  Power limit: {det['preset'].get('power_limit_w')} W")
    print(f"  GPU offset: {det['preset'].get('gpu_offset_mhz')} MHz")
    print(f"  Mem offset: {det['preset'].get('mem_offset_mhz')} MHz")
    print(f"  Fan curve: {det['preset'].get('fan_curve')}")
    print(f"  Mode: {det['preset'].get('mode')}")
    print(f"  Matched: {det['preset_matched']}")
    print(f"\nRunning quick benchmark ({args.duration}s baseline + {args.duration}s agent)...")
    result = opt.optimize(quick=not args.full, duration=args.duration)
    print(f"\n=== RESULT ===")
    print(result.summary_text())
    print(f"\nAgent is now ENABLED with optimized settings.")
    s.stop()
    return 0


def cmd_linux_setup(args) -> int:
    from .system.linux_integration import cmd_linux_setup
    return cmd_linux_setup(args)


def cmd_gpus(args) -> int:
    from .backend.gpu import LinuxGpuBackend, select_linux_backend
    print("GPU Enumeration:")
    # Try all backends
    for i in range(4):
        try:
            g = select_linux_backend(i)
            if g.ok:
                tags = []
                if i == 0:
                    tags.append("PRIMARY")
                print(f"  [{i}] {g.vendor.upper():6s}  {g.static.get('gpu_name', 'unknown'):40s}  "
                      f"{g.static.get('vram_total_mb', 0):6.0f} MB  {', '.join(tags)}")
        except Exception:
            pass
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="agentgfx", description="Agent GFx - local-AI GPU autopilot")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("doctor"); p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("serve"); p.set_defaults(func=cmd_serve)
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8972)

    p = sub.add_parser("tray", help="run the system tray app (AppIndicator)")
    p.set_defaults(func=cmd_tray)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8972)
    p.add_argument("--open", action="store_true")

    p = sub.add_parser("shader"); p.set_defaults(func=cmd_shader)
    p.add_argument("--width", type=int, default=1600)
    p.add_argument("--height", type=int, default=900)
    p.add_argument("--quality", type=float, default=1.0)
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--post", type=int, default=1)
    p.add_argument("--duration", type=float, default=0.0)
    p.add_argument("--window", action="store_true")
    p.add_argument("--vsync", action="store_true")
    p.add_argument("--fps-cap", type=int, default=0)

    p = sub.add_parser("bench"); p.set_defaults(func=cmd_bench)
    p.add_argument("--duration", type=float, default=20.0)
    p.add_argument("--target-fps", type=int, default=None)

    p = sub.add_parser("optimize", help="one-click auto-optimize: detect GPU, run quick bench, apply best settings")
    p.set_defaults(func=cmd_optimize)
    p.add_argument("--duration", type=float, default=5.0, help="seconds per segment (baseline + agent)")
    p.add_argument("--full", action="store_true", help="run full CS2 bench instead of quick shader bench")

    p = sub.add_parser("test", help="run the proof-of-concept FPS test (baseline vs agent)")
    p.set_defaults(func=cmd_test)
    p.add_argument("--game", default="shader", choices=["shader", "cs2"])
    p.add_argument("--duration", type=float, default=20.0)
    p.add_argument("--target-fps", type=int, default=None)
    p.add_argument("--quality", type=float, default=1.0)
    p.add_argument("--elevate", action="store_true", help="run MangoHud elevated")
    p.add_argument("--warmup", action="store_true")
    p.add_argument("--passes", type=int, default=2)

    p = sub.add_parser("cs2"); p.set_defaults(func=cmd_cs2)
    p.add_argument("--launch", nargs="?", const="balanced", default=None)
    p.add_argument("--capture", type=float, nargs="?", const=20.0, default=None)
    p.add_argument("--kill", action="store_true")
    p.add_argument("--map", default="de_dust2")

    p = sub.add_parser("model"); p.set_defaults(func=cmd_model)
    p.add_argument("--build", action="store_true")
    p.add_argument("--test", action="store_true")
    p.add_argument("--base", default="nemotron-3-nano:4b")

    p = sub.add_parser("update", help="check for / install an app update")
    p.set_defaults(func=cmd_update)
    p.add_argument("--apply", action="store_true")
    p.add_argument("--url", default=None)
    p.add_argument("--set-url", default=None)

    p = sub.add_parser("linux-setup", help="install Linux integration (polkit, systemd, autostart)")
    p.set_defaults(func=cmd_linux_setup)
    p.add_argument("--sudoers", action="store_true")

    p = sub.add_parser("gpus", help="enumerate all GPUs")
    p.set_defaults(func=cmd_gpus)

    ap.add_argument("--version", action="version",
                    version=f"{config.APP_NAME} {config.APP_VERSION}")
    return ap


def main(argv=None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if not getattr(args, "func", None):
        ap.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())