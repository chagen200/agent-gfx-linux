"""Agent GFx - Frozen entry point.

Double-clicked (no args) launches the tray app; otherwise forwards to CLI.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import traceback
from pathlib import Path


def _is_root() -> bool:
    # POSIX-only: Windows and some embedded builds have no geteuid().
    geteuid = getattr(os, "geteuid", None)
    return bool(geteuid and geteuid() == 0)


def _needs_root(argv: list[str]) -> bool:
    if not argv:
        return False
    cmd = argv[0].lower()
    root_commands = {
        "doctor", "serve", "tray", "bench", "test", "optimize",
        "memtune", "stress", "hook", "profiles", "cs2", "model",
        "linux-setup",
    }
    return cmd in root_commands


def _relaunch_with_pkexec(argv: list[str]) -> int:
    """Re-launch with pkexec for root privileges (POSIX only)."""
    if os.name != "posix":
        print("Elevation needs a POSIX host (pkexec); re-run with administrator rights.",
              file=sys.stderr)
        return -1
    try:
        exe = sys.executable
        # pkexec requires a .policy file installed
        cmd = ["pkexec", exe] + argv
        result = subprocess.run(cmd)
        return result.returncode
    except Exception as exc:
        print(f"Elevation failed: {exc}", file=sys.stderr)
        return -1


def _log_crash(exc: BaseException) -> Path | None:
    try:
        base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "agentgfx" / "logs"
        base.mkdir(parents=True, exist_ok=True)
        p = base / "app.log"
        with p.open("a", encoding="utf-8") as fh:
            fh.write("\n=== crash ===\n")
            traceback.print_exception(type(exc), exc, exc.__traceback__, file=fh)
        return p
    except Exception:
        return None


def main() -> int:
    # AUTO-ROOT: Check if we need root and aren't root
    argv = list(sys.argv[1:])
    if argv[:1] in (["--version"], ["-V"]):
        from .config import APP_NAME, APP_VERSION
        print(f"{APP_NAME} {APP_VERSION}")
        return 0
    if _needs_root(argv) and not _is_root():
        if not argv or argv[0].lower() in ("tray", "serve", "doctor", "linux-setup"):
            try:
                from .settings import settings
                if not settings.get("advanced", False):
                    pass  # Safe mode - no root needed
                else:
                    return _relaunch_with_pkexec(argv)
            except Exception:
                return _relaunch_with_pkexec(argv)
        else:
            return _relaunch_with_pkexec(argv)

    from .cli import main as cli_main

    # In a windowed build, stdout/stderr may be None
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    # GPU probe for vendor backends
    if argv[:1] == ["--gpu-probe"] and len(argv) >= 3:
        vendor, out_path = argv[1], argv[2]
        try:
            if vendor == "amd":
                from .backend.gpu import AmdLinuxBackend
                payload = AmdLinuxBackend.read_once() if hasattr(AmdLinuxBackend, "read_once") else {"ok": False}
            elif vendor == "intel":
                from .backend.gpu import IntelLinuxBackend
                payload = IntelLinuxBackend.read_once() if hasattr(IntelLinuxBackend, "read_once") else {"ok": False}
            else:
                raise SystemExit(2)
        except SystemExit:
            raise
        except Exception as exc:
            payload = {"ok": False, "vendor": vendor, "error": str(exc)}
        try:
            Path(out_path).write_text(json.dumps(payload), encoding="utf-8")
        except Exception:
            pass
        return 0

    if not argv:
        argv = ["tray"]

    try:
        return cli_main(argv)
    except SystemExit:
        raise
    except BaseException as exc:
        path = _log_crash(exc)
        if path:
            print(f"agentgfx: unexpected error; traceback written to {path}", file=sys.stderr)
        else:
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())