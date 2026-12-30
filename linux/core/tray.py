#!/usr/bin/env python3
import glob
import os
import signal
import subprocess
import sys
import time
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("IBus", "1.0")
gi.require_version("GLib", "2.0")
gi.require_version("Gio", "2.0")

try:
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as AppIndicator3
except ValueError:
    gi.require_version("AppIndicator3", "0.1")
    from gi.repository import AppIndicator3

from gi.repository import Gtk, IBus, GLib, Gio

APP_DIR = os.path.dirname(os.path.abspath(__file__))
TRANSLATE_BIN = os.path.join(APP_DIR, "translate.py")

RUNTIME_BASE = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/hebrew-phonetic-{os.getuid()}"
STATE_DIR = os.path.join(RUNTIME_BASE, "hebrew-phonetic")
ENABLED_FILE = os.path.join(STATE_DIR, "enabled")
STATUS_FILE = os.path.join(STATE_DIR, "status")


def atomic_write(path: str, value: str) -> None:
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(value)
    os.replace(tmp, path)


def read_capslock_led() -> bool | None:
    paths = glob.glob("/sys/class/leds/*capslock/brightness")
    if not paths:
        return None
    for p in paths:
        try:
            with open(p, "r", encoding="utf-8") as f:
                if f.read().strip() == "1":
                    return True
        except OSError:
            pass
    return False


def wait_for_sni_host(timeout_sec: float = 12.0) -> None:
    """Wait until Plasma/DE registers StatusNotifierWatcher on D-Bus at login."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    except Exception:
        return

    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        for name in ("org.kde.StatusNotifierWatcher", "org.freedesktop.StatusNotifierWatcher"):
            try:
                res = bus.call_sync(
                    "org.freedesktop.DBus",
                    "/org/freedesktop/DBus",
                    "org.freedesktop.DBus",
                    "NameHasOwner",
                    GLib.Variant("(s)", (name,)),
                    GLib.VariantType("(b)"),
                    Gio.DBusCallFlags.NONE,
                    500,
                    None,
                )
                if res.unpack()[0]:
                    return
            except Exception:
                pass
        time.sleep(0.5)


class TrayController:
    def __init__(self):
        os.makedirs(STATE_DIR, mode=0o700, exist_ok=True)
        if not os.path.exists(ENABLED_FILE):
            atomic_write(ENABLED_FILE, "1")

        self.updating_ui = False
        self.last_visual = None
        self._ibus_tries = 0

        theme = Gtk.IconTheme.get_default()
        pick = lambda *names: next((n for n in names if theme and theme.has_icon(n)), "applications-internet")
        self.icon_active = pick("applications-internet")
        self.icon_standby = pick("globe", "globe-symbolic", "applications-internet")
        self.icon_disabled = pick("action-unavailable", "process-stop", "dialog-cancel", "applications-internet")

        self.indicator = AppIndicator3.Indicator.new(
            "hebrew-phonetic-keyboard",
            self.icon_standby,
            AppIndicator3.IndicatorCategory.APPLICATION_STATUS,
        )
        self.indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)

        self.menu = Gtk.Menu()

        self.status_item = Gtk.MenuItem(label="Status: Standby (Caps Lock OFF)")
        self.status_item.set_sensitive(False)
        self.menu.append(self.status_item)

        self.menu.append(Gtk.SeparatorMenuItem())

        self.toggle_item = Gtk.CheckMenuItem(label="Enable Phonetic Keyboard (Caps Lock)")
        self.toggle_item.set_active(self._is_enabled())
        self.toggle_item.connect("toggled", self._on_toggled)
        self.menu.append(self.toggle_item)

        translate_item = Gtk.MenuItem(label="Translate Highlighted Text (ChatGPT)")
        translate_item.connect("activate", self._on_translate)
        self.menu.append(translate_item)

        self.menu.append(Gtk.SeparatorMenuItem())

        quit_off_item = Gtk.MenuItem(label="Turn Off & Quit Tray")
        quit_off_item.connect("activate", self._on_quit_and_disable)
        self.menu.append(quit_off_item)

        self.menu.show_all()
        self.indicator.set_menu(self.menu)

        self._monitor = Gio.File.new_for_path(STATE_DIR).monitor_directory(
            Gio.FileMonitorFlags.NONE, None
        )
        self._monitor.connect("changed", lambda *_: self._refresh_state())
        GLib.timeout_add(300, self._poll_state)
        GLib.timeout_add(1000, self._ensure_ibus_engine)

        self._refresh_state()

    def _ensure_ibus_engine(self) -> bool:
        if not self._is_enabled():
            return False
        self._ibus_tries += 1
        try:
            bus = IBus.Bus()
            if bus.is_connected():
                eng = bus.get_global_engine()
                if eng and eng.get_name() == "hebrew-phonetic":
                    return False
                if bus.set_global_engine("hebrew-phonetic"):
                    return False
        except Exception:
            pass
        return self._ibus_tries < 15

    def _is_enabled(self) -> bool:
        try:
            with open(ENABLED_FILE, "r", encoding="utf-8") as f:
                return f.read().strip() != "0"
        except OSError:
            return True

    def _read_engine_status(self) -> str:
        try:
            with open(STATUS_FILE, "r", encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            return "standby"

    def _on_toggled(self, widget: Gtk.CheckMenuItem) -> None:
        if self.updating_ui:
            return
        enabled = widget.get_active()
        atomic_write(ENABLED_FILE, "1" if enabled else "0")
        if not enabled:
            atomic_write(STATUS_FILE, "disabled")
        self._refresh_state()

    def _on_translate(self, _widget) -> None:
        subprocess.Popen([sys.executable, TRANSLATE_BIN])

    def _on_quit_and_disable(self, _widget) -> None:
        atomic_write(ENABLED_FILE, "0")
        atomic_write(STATUS_FILE, "disabled")
        Gtk.main_quit()

    def _poll_state(self) -> bool:
        self._refresh_state()
        return True

    def _refresh_state(self) -> None:
        enabled = self._is_enabled()
        if not enabled:
            visual = "disabled"
        else:
            led = read_capslock_led()
            if led is True:
                visual = "active"
            elif led is False:
                visual = "standby"
            else:
                st = self._read_engine_status()
                visual = "active" if st == "active" else "standby"

        if visual == self.last_visual:
            return
        self.last_visual = visual

        self.updating_ui = True
        self.toggle_item.set_active(enabled)
        self.updating_ui = False

        if visual == "active":
            self.indicator.set_icon_full(self.icon_active, "Hebrew Phonetic: Active")
            self.status_item.set_label("Status: Hebrew ON (Caps Lock ON)")
        elif visual == "standby":
            self.indicator.set_icon_full(self.icon_standby, "Hebrew Phonetic: Standby")
            self.status_item.set_label("Status: English (Caps Lock OFF)")
        else:
            self.indicator.set_icon_full(self.icon_disabled, "Hebrew Phonetic: Disabled")
            self.status_item.set_label("Status: Turned Off (Normal Caps Lock)")


def main() -> None:
    if "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper():
        wait_for_sni_host()
    TrayController()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, Gtk.main_quit)
    Gtk.main()


if __name__ == "__main__":
    main()
