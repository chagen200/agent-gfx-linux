"""Linux settings store - XDG-compliant JSON config."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

DEFAULTS = {
    "start_with_system": False,
    "start_minimized": True,
    "advanced": False,
    "agent_enabled": True,
    "model": "gpu-sentinel:latest",
    "target_fps": 0,
    "port": 8972,
    "open_dashboard_on_start": False,
    "icon": "bottle",
    "update_url": "gh:chagen200/agent-gfx-linux",
    "check_updates_on_start": False,
    "schedules": [],
}


def _settings_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "agentrtx" / "settings.json"


class Settings:
    def __init__(self, path: Path | None = None):
        self.path = path or _settings_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.data = dict(DEFAULTS)
        self.load()

    def load(self) -> dict:
        try:
            if self.path.exists():
                self.data.update(json.loads(self.path.read_text()))
        except Exception:
            pass
        return self.data

    def save(self) -> None:
        with self._lock:
            try:
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.data, indent=2))
                tmp.replace(self.path)
            except Exception:
                pass

    def get(self, key, default=None):
        return self.data.get(key, DEFAULTS.get(key, default))

    def update(self, **kw) -> dict:
        for k, v in kw.items():
            if v is not None:
                self.data[k] = v
        self.save()
        return self.data

    def as_dict(self) -> dict:
        return dict(self.data)


settings = Settings()