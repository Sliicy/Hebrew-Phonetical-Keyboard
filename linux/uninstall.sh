#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$HOME/.local/share/hebrew-phonetic"
BACKUP_FILE="$APP_DIR/backup.json"
RUNTIME_STATE="${XDG_RUNTIME_DIR:-/tmp/hebrew-phonetic-$UID}/hebrew-phonetic"

pkill -f "hebrew-phonetic-tray" 2>/dev/null || true
pkill -f "hebrew-phonetic-engine" 2>/dev/null || true

# 1. Switch away from hebrew-phonetic if IBus is currently running
if command -v ibus >/dev/null 2>&1; then
    cur_engine="$(ibus engine 2>/dev/null || true)"
    if [[ "$cur_engine" == "hebrew-phonetic" ]]; then
        ibus engine xkb:us::eng 2>/dev/null || true
    fi
fi

# 2. Restore or reset IBus gsettings
if command -v gsettings >/dev/null 2>&1; then
    python3 - "$BACKUP_FILE" <<'PY'
import ast, json, os, subprocess, sys

backup_path = sys.argv[1]
backup = {}
if os.path.exists(backup_path):
    try:
        with open(backup_path, "r", encoding="utf-8") as f:
            backup = json.load(f)
    except Exception:
        backup = {}

for key in ("preload-engines", "engines-order"):
    try:
        out = subprocess.check_output(
            ["gsettings", "get", "org.freedesktop.ibus.general", key], text=True
        ).strip()
        vals = [] if out.startswith("@as") else list(ast.literal_eval(out))
        if "hebrew-phonetic" in vals:
            vals.remove("hebrew-phonetic")
            subprocess.run(
                ["gsettings", "set", "org.freedesktop.ibus.general", key, str(vals)],
                check=False,
            )
    except Exception:
        pass

for schema, key in (
    ("org.freedesktop.ibus.general", "use-system-keyboard-layout"),
    ("org.freedesktop.ibus.general", "embed-preedit-text"),
    ("org.freedesktop.ibus.panel", "show-icon-on-systray"),
):
    bkey = f"{schema}:{key}"
    if bkey in backup and backup[bkey] is not None:
        subprocess.run(["gsettings", "set", schema, key, backup[bkey]], check=False)
    else:
        subprocess.run(["gsettings", "reset", schema, key], check=False)

# Remove GNOME input source if present
try:
    raw = subprocess.check_output(
        ["gsettings", "get", "org.gnome.desktop.input-sources", "sources"], text=True
    ).strip()
    if not raw.startswith("@a"):
        sources = list(ast.literal_eval(raw))
        entry = ("ibus", "hebrew-phonetic")
        if entry in sources:
            sources.remove(entry)
            subprocess.run(
                ["gsettings", "set", "org.gnome.desktop.input-sources", "sources", str(sources)],
                check=False,
            )
except Exception:
    pass
PY
fi

# 3. Restore or remove KDE kwinrc Virtual Keyboard entries
if [[ -f "$HOME/.config/kwinrc" ]]; then
    python3 - "$BACKUP_FILE" <<'PY'
import json, os, shutil, subprocess, sys

backup_path = sys.argv[1]
backup = {}
if os.path.exists(backup_path):
    try:
        with open(backup_path, "r", encoding="utf-8") as f:
            backup = json.load(f)
    except Exception:
        backup = {}

kwrite = shutil.which("kwriteconfig6") or shutil.which("kwriteconfig5")
kread = shutil.which("kreadconfig6") or shutil.which("kreadconfig5")

def read_kwin(key):
    if not kread:
        return ""
    return subprocess.check_output(
        [kread, "--file", "kwinrc", "--group", "Wayland", "--key", key], text=True
    ).strip()

def set_or_del_kwin(key, orig_val):
    if not kwrite:
        return
    if orig_val:
        subprocess.run(
            [kwrite, "--notify", "--file", "kwinrc", "--group", "Wayland", "--key", key, orig_val],
            check=False,
        )
    else:
        subprocess.run(
            [kwrite, "--notify", "--file", "kwinrc", "--group", "Wayland", "--key", key, "--delete"],
            check=False,
        )

cur_im = read_kwin("InputMethod")
if "kwin:InputMethod" in backup:
    set_or_del_kwin("InputMethod", backup["kwin:InputMethod"])
    set_or_del_kwin("VirtualKeyboardEnabled", backup.get("kwin:VirtualKeyboardEnabled", ""))
elif "IBus.Panel.Wayland" in cur_im:
    set_or_del_kwin("InputMethod", "")
    set_or_del_kwin("VirtualKeyboardEnabled", "")
PY

    if command -v qdbus6 >/dev/null 2>&1; then
        qdbus6 org.kde.KWin /KWin reconfigure >/dev/null 2>&1 || true
    elif command -v qdbus >/dev/null 2>&1; then
        qdbus org.kde.KWin /KWin reconfigure >/dev/null 2>&1 || true
    fi
fi

# 4. Remove app files, symlinks, autostart, and runtime state
rm -rf "$APP_DIR" "$RUNTIME_STATE"
rm -f "$HOME/.local/bin/hebrew-phonetic-engine" \
      "$HOME/.local/bin/hebrew-phonetic-tray" \
      "$HOME/.local/bin/hebrew-phonetic-translate" \
      "$HOME/.config/autostart/hebrew-phonetic-tray.desktop" \
      "$HOME/.local/share/ibus/component/hebrew-phonetic.xml" \
      "$HOME/.config/environment.d/90-hebrew-phonetic-comp.conf" \
      "$HOME/.config/environment.d/80-ibus-x11.conf"

# 5. Remove system IBus component XML and refresh cache
if [[ -f /usr/share/ibus/component/hebrew-phonetic.xml ]]; then
    sudo rm -f /usr/share/ibus/component/hebrew-phonetic.xml
    sudo ibus write-cache --system
fi
ibus write-cache 2>/dev/null || true

echo "Uninstalled Hebrew Phonetic Keyboard and restored settings."
