"""Self-update via GitHub Releases."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger("agentrtx.linux.updater")

# Default: GitHub Releases
DEFAULT_UPDATE_URL = "gh:chagen200/agent-gfx-linux"


def _resolve_url() -> str:
    url = os.environ.get("AGENTRTX_UPDATE_URL") or "gh:chagen200/agent-gfx-linux"
    if url.startswith("gh:"):
        repo = url[3:]
        return f"https://api.github.com/repos/{repo}/releases/latest"
    return url


def current_version() -> str:
    from . import config
    return config.APP_VERSION


def check() -> dict[str, Any]:
    """Check for updates."""
    url = _resolve_url()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "AgentGFx"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
        latest = data.get("tag_name", "").lstrip("v")
        current = current_version()
        return {
            "ok": True,
            "current": current,
            "latest": latest,
            "available": latest != current,
            "notes": data.get("body", ""),
            "url": data.get("html_url", ""),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def update(apply: bool = False, url: Optional[str] = None) -> dict[str, Any]:
    """Download and optionally apply update."""
    check_result = check()
    if not check_result.get("ok") or not check_result.get("available"):
        return {"ok": False, "error": "no update available"}

    if not apply:
        return {"ok": True, "available": True, **check_result}

    # Download AppImage or binary
    download_url = None
    for asset in check_result.get("assets", []):
        if asset["name"].endswith(".AppImage") or asset["name"].endswith(".tar.gz"):
            download_url = asset["browser_download_url"]
            break

    if not download_url:
        return {"ok": False, "error": "no suitable release asset found"}

    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".AppImage") as tmp:
            urllib.request.urlretrieve(download_url, tmp.name)
            tmp_path = Path(tmp.name)
        tmp_path.chmod(0o755)

        # Replace current executable
        current_exe = Path(sys.argv[0]).resolve()
        backup = current_exe.with_suffix(".bak")
        if backup.exists():
            backup.unlink()
        current_exe.rename(backup)
        tmp_path.rename(current_exe)

        return {"ok": True, "applied": True, "restart_required": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}