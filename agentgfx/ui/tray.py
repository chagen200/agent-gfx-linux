"""Linux tray app using AppIndicator (GTK/Ayatana) with fallback to dbus StatusNotifier."""
from __future__ import annotations

import logging
import threading
import time
import webbrowser
from pathlib import Path
from typing import Optional

from ..config import APP_NAME, APP_VERSION, ICON_DEFAULT
from ..icons import make_icon, NAMES
from ..settings import settings

log = logging.getLogger("agentgfx.linux.tray")


class LinuxTrayApp:
    """System tray using AppIndicator3 (Ubuntu/GNOME) or fallback to StatusNotifier."""

    def __init__(self, sentinel=None, host: str = "127.0.0.1", port: int = 8972):
        from ..agent import Sentinel
        self.host = host
        self.port = port
        self.sentinel = sentinel or Sentinel()
        self.url = f"http://{self.host}:{self.port}/"
        self._indicator = None
        self._menu = None
        self._server = None
        self._stop = threading.Event()

    def _start_server(self):
        import uvicorn
        from ..server import create_app
        app = create_app(self.sentinel)
        cfg = uvicorn.Config(app, host=self.host, port=self.port, log_level="warning",
                             log_config=None, access_log=False)
        self._server = uvicorn.Server(cfg)
        self._server.install_signal_handlers = lambda: None
        t = threading.Thread(target=self._server.run, name="uvicorn", daemon=True)
        t.start()

    # -----------------------------------------------------------------------
    # Menu callbacks
    # -----------------------------------------------------------------------
    def _open_dashboard(self, *args):
        webbrowser.open(self.url)

    def _quick_optimize(self, *args):
        def _run():
            try:
                self._notify("Agent GFx", "Auto-optimize started…")
                from ..optimizer import AutoOptimizer
                opt = getattr(self.sentinel, "_optimizer", None)
                if not opt:
                    opt = AutoOptimizer(self.sentinel)
                    self.sentinel._optimizer = opt
                det = opt.detect()
                result = opt.optimize(quick=True, duration=5.0)
                self._notify("Agent GFx", f"Optimized! {result.fps_change_pct:+.1f}% FPS, {result.power_change_w:+.1f}W, {result.temp_change_c:+.1f}°C")
            except Exception as exc:
                self._notify("Optimize failed", str(exc))
        threading.Thread(target=_run, daemon=True).start()

    def _toggle_agent(self, *args):
        self.sentinel.set_enabled(not self.sentinel.enabled)

    def _set_mode(self, mode):
        def cb(*args):
            self.sentinel.set_manual(mode=mode)
        return cb

    def _set_icon(self, name):
        def cb(*args):
            from ..settings import settings
            settings.update(icon=name)
            self._update_icon()
        return cb

    def _toggle_startup(self, *args):
        from ..system.linux_integration import install_systemd_user, uninstall_systemd_user
        # Toggle logic would check current state
        pass

    def _toggle_advanced(self, *args):
        from ..settings import settings
        current = settings.get("advanced", False)
        settings.update(advanced=not current)
        self._notify("Advanced mode", f"{'Enabled' if not current else 'Disabled'} — restart required")

    def _check_updates(self, *args):
        from .. import updater
        try:
            st = updater.check()
        except Exception as exc:
            self._notify("Update check failed", str(exc))
            return
        if not st.get("ok"):
            self._notify("Update check", st.get("error", "unknown"))
            return
        if st.get("available"):
            self._notify("Update available", f"{st['current']} -> {st['latest']}")
            self._open_dashboard()
        else:
            self._notify("Agent GFx", f"Up to date (v{st['current']}).")

    def _about(self, *args):
        g = self.sentinel.gpu.static
        self._notify(
            f"{APP_NAME} {APP_VERSION}",
            f"{g.get('gpu_name', 'Unknown')}\n"
            f"driver {g.get('driver', 'N/A')}\n"
            f"agent {'ON' if self.sentinel.enabled else 'OFF'} · "
            f"{'advanced' if self.sentinel.advanced else 'safe mode'}\n{self.url}"
        )

    def _quit(self, *args):
        self._stop.set()
        try:
            self.sentinel.stop()
        except Exception:
            pass
        if self._server:
            try:
                self._server.should_exit = True
            except Exception:
                pass
        # GTK main quit
        try:
            import gi
            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk
            Gtk.main_quit()
        except Exception:
            pass

    def _notify(self, title: str, message: str):
        try:
            import subprocess
            subprocess.run(["notify-send", "-a", APP_NAME, title, message], capture_output=True)
        except Exception:
            print(f"[{title}] {message}")

    # -----------------------------------------------------------------------
    # AppIndicator / StatusNotifier
    # -----------------------------------------------------------------------
    def _build_menu(self):
        try:
            import gi
            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk

            menu = Gtk.Menu()

            # Open dashboard
            item = Gtk.MenuItem(label="Open Dashboard")
            item.connect("activate", self._open_dashboard)
            menu.append(item)

            # Agent control
            item = Gtk.CheckMenuItem(label="Agent Enabled")
            item.set_active(self.sentinel.enabled)
            item.connect("toggled", self._toggle_agent)
            menu.append(item)

            # Quick Optimize
            item = Gtk.MenuItem(label="⚡ Quick Optimize")
            item.connect("activate", self._quick_optimize)
            menu.append(item)

            # Mode submenu
            mode_item = Gtk.MenuItem(label="Mode")
            mode_menu = Gtk.Menu()
            for mode_name, mode_key in [("Max FPS", "max_fps"), ("Balanced", "balanced"),
                                         ("Cool", "cool"), ("Quiet", "quiet")]:
                mi = Gtk.RadioMenuItem(label=mode_name)
                mi.set_active(self.sentinel.decision.mode == mode_key)
                mi.connect("activate", self._set_mode(mode_key))
                mode_menu.append(mi)
            mode_item.set_submenu(mode_menu)
            menu.append(mode_item)

            # Icon submenu
            icon_item = Gtk.MenuItem(label="Icon")
            icon_menu = Gtk.Menu()
            from ..icons import NAMES
            from ..settings import settings
            current = settings.get("icon", ICON_DEFAULT)
            group = None
            for name in NAMES:
                mi = Gtk.RadioMenuItem.new_with_label(group, name.title())
                group = mi.get_group()
                mi.set_active(name == current)
                mi.connect("activate", self._set_icon(name))
                icon_menu.append(mi)
            icon_item.set_submenu(icon_menu)
            menu.append(icon_item)

            # Start with system (systemd)
            item = Gtk.CheckMenuItem(label="Start with System")
            # Would check systemd enablement
            item.connect("toggled", self._toggle_startup)
            menu.append(item)

            # Advanced
            item = Gtk.MenuItem(label="Advanced / Overclocking…")
            item.connect("activate", self._toggle_advanced)
            menu.append(item)

            # Separator
            menu.append(Gtk.SeparatorMenuItem())

            # Updates
            item = Gtk.MenuItem(label="Check for Updates…")
            item.connect("activate", self._check_updates)
            menu.append(item)

            # About
            item = Gtk.MenuItem(label=f"About {APP_NAME}")
            item.connect("activate", self._about)
            menu.append(item)

            menu.append(Gtk.SeparatorMenuItem())

            # Quit
            item = Gtk.MenuItem(label="Quit")
            item.connect("activate", self._quit)
            menu.append(item)

            menu.show_all()
            return menu

        except Exception as exc:
            log.error("Failed to build GTK menu: %s", exc)
            return None

    def _update_icon(self):
        if self._indicator:
            try:
                vendor = "unknown"
                try:
                    g = self.sentinel.gpu.static
                    vendor = g.get("vendor", "unknown")
                except Exception:
                    pass
                icon_path = make_icon(name=settings.get("icon", ICON_DEFAULT), size=24, vendor=vendor).convert("RGBA")
                # Save to temp and set
                import tempfile
                with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
                    icon_path.save(f, format="PNG")
                    self._indicator.set_icon(f.name)
            except Exception as exc:
                log.debug("Failed to update icon: %s", exc)

    def _tooltip_loop(self):
        last_icon = None
        last_vendor = "unknown"
        while not self._stop.is_set():
            try:
                from ..settings import settings
                cur = settings.get("icon")
                vendor = "unknown"
                try:
                    g = self.sentinel.gpu.static
                    vendor = g.get("vendor", "unknown")
                except Exception:
                    pass
                if cur != last_icon or vendor != last_vendor:
                    last_icon = cur
                    last_vendor = vendor
                    self._update_icon()

                t = self.sentinel.telemetry[-1] if self.sentinel.telemetry else {}
                fps = self.sentinel.fps_now
                tooltip = (
                    f"{APP_NAME} — {'ON' if self.sentinel.enabled else 'OFF'}"
                    f" · {t.get('temp_c', '?')}°C"
                    f" · {round(t.get('power_w', 0) or 0)}W"
                    + (f" · {round(fps)}fps" if fps else "")
                )
                if self._indicator:
                    self._indicator.set_title(tooltip)
            except Exception:
                pass
            self._stop.wait(2.0)

    def run(self):
        self._start_server()
        time.sleep(0.5)

        # Try AppIndicator first (Ubuntu/GNOME/KDE with ayatana)
        try:
            import gi
            gi.require_version("AppIndicator3", "0.1")
            from gi.repository import AppIndicator3 as AppIndicator
            self._indicator = AppIndicator.Indicator.new(
                "agentgfx", "", AppIndicator.IndicatorCategory.SYSTEM_SERVICES
            )
            self._indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
            self._indicator.set_menu(self._build_menu())
            log.info("Using AppIndicator3")
        except Exception:
            # Fallback: try Gtk.StatusIcon (deprecated but works on some DEs)
            try:
                import gi
                gi.require_version("Gtk", "3.0")
                from gi.repository import Gtk
                vendor = "unknown"
                try:
                    g = self.sentinel.gpu.static
                    vendor = g.get("vendor", "unknown")
                except Exception:
                    pass
                self._indicator = Gtk.StatusIcon()
                self._indicator.set_from_pixbuf(make_icon(name=settings.get("icon", ICON_DEFAULT), size=24, vendor=vendor))
                self._indicator.set_tooltip_text(APP_NAME)
                self._indicator.connect("popup-menu", self._on_popup_menu)
                log.info("Using Gtk.StatusIcon (deprecated)")
            except Exception as exc:
                log.error("No tray backend available: %s", exc)
                # Headless mode - just run server
                self._indicator = None

        threading.Thread(target=self._tooltip_loop, daemon=True).start()
        self._notify(APP_NAME, f"Running. Dashboard: {self.url}")

        # GTK main loop
        try:
            import gi
            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk
            Gtk.main()
        except KeyboardInterrupt:
            pass
        except Exception as exc:
            log.error("GTK main loop error: %s", exc)

    def _on_popup_menu(self, icon, button, time):
        menu = self._build_menu()
        if menu:
            menu.popup_at_pointer(None)


def main(host: str = "127.0.0.1", port: int = 8972, open_browser: bool = False):
    import logging
    logging.basicConfig(level=logging.INFO)

    app = LinuxTrayApp(host=host, port=port)
    if open_browser:
        webbrowser.open(app.url)
    app.run()
    return 0