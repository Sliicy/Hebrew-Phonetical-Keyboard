#!/usr/bin/env bash
set -euo pipefail

configure_de() {
    local session_type="${XDG_SESSION_TYPE:-wayland}"
    echo "[kde] Configuring KDE Plasma ($session_type)..."

    configure_ibus_preload_engines

    if [[ "$session_type" == "wayland" ]]; then
        local desktop_file=""
        for candidate in \
            "/usr/share/applications/org.freedesktop.IBus.Panel.Wayland.Gtk3.desktop" \
            "/usr/local/share/applications/org.freedesktop.IBus.Panel.Wayland.Gtk3.desktop"; do
            if [[ -f "$candidate" ]]; then
                desktop_file="$candidate"
                break
            fi
        done

        if [[ -z "$desktop_file" ]]; then
            echo "[kde] ERROR: Could not find org.freedesktop.IBus.Panel.Wayland.Gtk3.desktop."
            echo "      Make sure ibus / ibus-panel is installed."
            exit 1
        fi

        if command -v kwriteconfig6 >/dev/null 2>&1; then
            kwriteconfig6 --notify --file kwinrc --group Wayland --key InputMethod "$desktop_file"
            kwriteconfig6 --notify --file kwinrc --group Wayland --key VirtualKeyboardEnabled true
        elif command -v kwriteconfig5 >/dev/null 2>&1; then
            kwriteconfig5 --notify --file kwinrc --group Wayland --key InputMethod "$desktop_file"
            kwriteconfig5 --notify --file kwinrc --group Wayland --key VirtualKeyboardEnabled true
        else
            python3 - "$desktop_file" <<'PY'
import configparser, os, sys
path = os.path.expanduser("~/.config/kwinrc")
cp = configparser.ConfigParser(interpolation=None)
cp.optionxform = str
if os.path.exists(path):
    cp.read(path)
if not cp.has_section("Wayland"):
    cp.add_section("Wayland")
cp.set("Wayland", "InputMethod", sys.argv[1])
cp.set("Wayland", "VirtualKeyboardEnabled", "true")
with open(path, "w", encoding="utf-8") as f:
    cp.write(f, space_around_delimiters=False)
PY
        fi

        # Reload KWin cleanly if running
        if command -v qdbus6 >/dev/null 2>&1; then
            qdbus6 org.kde.KWin /KWin reconfigure >/dev/null 2>&1 || true
        elif command -v qdbus >/dev/null 2>&1; then
            qdbus org.kde.KWin /KWin reconfigure >/dev/null 2>&1 || true
        fi

        # Warn if legacy IM env vars are forcing X11 modules on KDE Wayland
        if [[ "${GTK_IM_MODULE:-}" == "ibus" || "${QT_IM_MODULE:-}" == "ibus" ]]; then
            echo "[kde] NOTE: GTK_IM_MODULE/QT_IM_MODULE=ibus detected in your current environment."
            echo "      On KDE Plasma Wayland, IBus recommends leaving those unset (use im-chooser/im-config -> None)."
        fi

        ibus engine hebrew-phonetic 2>/dev/null || true
        echo "[kde] KWin Wayland Virtual Keyboard set to IBus Wayland."
        echo "      If Hebrew doesn't trigger on Caps Lock immediately, log out and back in once so KWin attaches IBus."

    else
        # KDE on X11
        if command -v imsettings-switch >/dev/null 2>&1; then
            imsettings-switch -q ibus || true
        elif command -v im-config >/dev/null 2>&1; then
            im-config -n ibus || true
        else
            mkdir -p "$HOME/.config/environment.d"
            cat > "$HOME/.config/environment.d/80-ibus-x11.conf" <<'EOF'
GTK_IM_MODULE=ibus
QT_IM_MODULE=ibus
XMODIFIERS=@im=ibus
EOF
        fi
        ibus-daemon -drx || ibus restart || true
        sleep 1
        ibus engine hebrew-phonetic 2>/dev/null || true
        echo "[kde] KDE X11 IBus configured and started."
    fi
}
