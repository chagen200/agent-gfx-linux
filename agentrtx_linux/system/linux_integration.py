"""Linux system integration — systemd, polkit, AppIndicator, autostart."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

from .config import APP_NAME, APP_VERSION


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
def user_config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "agentrtx"


def user_data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "agentrtx"


def user_cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "agentrtx"


def systemd_user_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "systemd" / "user"


# ---------------------------------------------------------------------------
# Polkit policy for elevation (like Windows UAC)
# ---------------------------------------------------------------------------
POLKIT_POLICY = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE policyconfig PUBLIC "-//freedesktop//DTD PolicyKit Policy Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/PolicyKit/1/policyconfig.dtd">
<policyconfig>
  <vendor>{APP_NAME}</vendor>
  <vendor_url>https://github.com/chagen200/agent-rtx</vendor_url>
  <icon_name>agentrtx</icon_name>
  <action id="org.agentrtx.manage-gpu">
    <description>Manage GPU power, clocks, and fan settings</description>
    <message>Authentication is required to modify GPU settings</message>
    <defaults>
      <allow_any>auth_admin</allow_any>
      <allow_inactive>auth_admin</allow_inactive>
      <allow_active>yes</allow_active>
    </defaults>
    <annotate key="org.freedesktop.policykit.exec-path">{sys.executable}</annotate>
    <annotate key="org.freedesktop.policykit.exec-argv1">gpu-privileged</annotate>
  </action>
</policyconfig>
"""

POLKIT_RULE = """polkit.addRule(function(action, subject) {
    if (action.id == "org.agentrtx.manage-gpu" && subject.isInGroup("video")) {
        return polkit.Result.YES;
    }
});
"""

def install_polkit() -> dict:
    """Install polkit policy for passwordless GPU control for users in 'video' group."""
    results = {"policy": False, "rule": False}

    # Policy file
    policy_path = Path("/usr/share/polkit-1/actions/org.agentrtx.policy")
    try:
        policy_path.write_text(POLKIT_POLICY)
        results["policy"] = True
    except PermissionError:
        # Try user polkit dir
        user_polkit = Path.home() / ".local" / "share" / "polkit-1" / "actions"
        user_polkit.mkdir(parents=True, exist_ok=True)
        (user_polkit / "org.agentrtx.policy").write_text(POLKIT_POLICY)
        results["policy"] = True
    except Exception as exc:
        results["policy_error"] = str(exc)

    # Rules file (for newer polkit)
    rule_path = Path("/etc/polkit-1/rules.d/50-agentrtx.rules")
    try:
        rule_path.write_text(POLKIT_RULE)
        results["rule"] = True
    except PermissionError:
        pass
    except Exception as exc:
        results["rule_error"] = str(exc)

    # Reload polkit
    try:
        subprocess.run(["systemctl", "reload", "polkit"], capture_output=True)
    except Exception:
        pass

    return results


# ---------------------------------------------------------------------------
# Systemd user service
# ---------------------------------------------------------------------------
SYSTEMD_SERVICE = f"""[Unit]
Description={APP_NAME} - Local AI GPU Autopilot
After=graphical-session.target network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart={sys.executable} -m agentrtx_linux tray
Restart=on-failure
RestartSec=5
Environment=DISPLAY=:0
Environment=XDG_RUNTIME_DIR=%t

# GPU access
SupplementaryGroups=video render

# Resource limits
MemoryMax=500M
CPUQuota=50%%

[Install]
WantedBy=default.target
"""

def install_systemd_user() -> dict:
    """Install systemd user service for auto-start."""
    svc_dir = systemd_user_dir()
    svc_dir.mkdir(parents=True, exist_ok=True)
    svc_file = svc_dir / "agentrtx.service"

    try:
        svc_file.write_text(SYSTEMD_SERVICE)
        # Enable and start
        subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
        subprocess.run(["systemctl", "--user", "enable", "agentrtx"], capture_output=True)
        subprocess.run(["systemctl", "--user", "start", "agentrtx"], capture_output=True)
        return {"ok": True, "service": str(svc_file)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def uninstall_systemd_user() -> dict:
    try:
        subprocess.run(["systemctl", "--user", "stop", "agentrtx"], capture_output=True)
        subprocess.run(["systemctl", "--user", "disable", "agentrtx"], capture_output=True)
        svc_file = systemd_user_dir() / "agentrtx.service"
        if svc_file.exists():
            svc_file.unlink()
        subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# Desktop entry / autostart (fallback for non-systemd)
# ---------------------------------------------------------------------------
DESKTOP_ENTRY = f"""[Desktop Entry]
Type=Application
Name={APP_NAME}
Comment=Local AI GPU Autopilot
Exec={sys.executable} -m agentrtx_linux tray
Icon=agentrtx
Terminal=false
Categories=System;Utility;
StartupNotify=false
X-GNOME-Autostart-enabled=true
"""

def install_autostart() -> dict:
    """Install .desktop autostart file."""
    autostart_dir = user_config_dir() / "autostart"
    autostart_dir.mkdir(parents=True, exist_ok=True)
    desktop_file = autostart_dir / "agentrtx.desktop"

    try:
        desktop_file.write_text(DESKTOP_ENTRY)
        return {"ok": True, "file": str(desktop_file)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# Sudoers drop-in (for headless/embedded where polkit not available)
# ---------------------------------------------------------------------------
SUDOERS_DROPIN = """# Agent RTx - GPU management without password for users in video group
%video ALL=(ALL) NOPASSWD: /usr/bin/nvidia-smi, /usr/bin/rocm-smi, /usr/bin/intel_gpu_top
"""

def install_sudoers() -> dict:
    """Install sudoers drop-in for passwordless GPU tools."""
    path = Path("/etc/sudoers.d/agentrtx")
    try:
        path.write_text(SUDOERS_DROPIN)
        # Validate
        result = subprocess.run(["visudo", "-c", "-f", str(path)], capture_output=True)
        if result.returncode != 0:
            path.unlink()
            return {"ok": False, "error": "visudo validation failed"}
        return {"ok": True, "file": str(path)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def cmd_linux_setup(args) -> int:
    """Run Linux-specific setup."""
    print(f"=== {APP_NAME} Linux Setup ===")
    print()

    # Polkit
    print("Installing polkit policy...")
    res = install_polkit()
    if res.get("policy"):
        print("  ✓ Policy installed")
    else:
        print(f"  ✗ Policy: {res.get('policy_error', 'failed')}")
    if res.get("rule"):
        print("  ✓ Rule installed")

    # Systemd
    print()
    print("Installing systemd user service...")
    res = install_systemd_user()
    if res.get("ok"):
        print(f"  ✓ Service installed: {res['service']}")
    else:
        print(f"  ✗ Service: {res.get('error', 'failed')}")

    # Autostart fallback
    print()
    print("Installing autostart desktop entry...")
    res = install_autostart()
    if res.get("ok"):
        print(f"  ✓ Autostart: {res['file']}")
    else:
        print(f"  ✗ Autostart: {res.get('error', 'failed')}")

    # Sudoers (optional)
    if args.sudoers:
        print()
        print("Installing sudoers drop-in...")
        res = install_sudoers()
        if res.get("ok"):
            print(f"  ✓ Sudoers: {res['file']}")
        else:
            print(f"  ✗ Sudoers: {res.get('error', 'failed')}")

    print()
    print("Setup complete! Log out/in or run: systemctl --user start agentrtx")
    return 0


def build_linux_setup_parser(sub):
    p = sub.add_parser("linux-setup", help="install Linux integration (polkit, systemd, autostart)")
    p.add_argument("--sudoers", action="store_true", help="also install sudoers drop-in")
    p.set_defaults(func=cmd_linux_setup)