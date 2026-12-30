#!/usr/bin/env bash
set -euo pipefail

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$HOME/.local/share/hebrew-phonetic"
BIN_DIR="$HOME/.local/bin"
AUTOSTART_DIR="$HOME/.config/autostart"
RUNTIME_STATE="${XDG_RUNTIME_DIR:-/tmp/hebrew-phonetic-$UID}/hebrew-phonetic"

DE_OVERRIDE=""
SKIP_DEPS=0

for arg in "$@"; do
    case "$arg" in
        --de=*) DE_OVERRIDE="${arg#*=}" ;;
        --skip-deps) SKIP_DEPS=1 ;;
        *) echo "Unknown option: $arg"; exit 1 ;;
    esac
done

detect_de() {
    if [[ -n "$DE_OVERRIDE" ]]; then
        echo "$DE_OVERRIDE"
        return
    fi
    local desktop="${XDG_CURRENT_DESKTOP:-} ${XDG_SESSION_DESKTOP:-} ${DESKTOP_SESSION:-}"
    desktop="${desktop,,}"
    if [[ "$desktop" == *kde* || "$desktop" == *plasma* ]]; then
        echo "kde"
    elif [[ "$desktop" == *gnome* ]]; then
        echo "gnome"
    else
        echo "generic"
    fi
}

DE_TARGET="$(detect_de)"
echo "Detected desktop environment: $DE_TARGET"

if [[ "$SKIP_DEPS" -eq 0 ]]; then
    bash "$SRC_DIR/pkg/install_deps.sh" "$DE_TARGET"
fi

mkdir -p "$APP_DIR" "$BIN_DIR" "$AUTOSTART_DIR" "$RUNTIME_STATE"
chmod 700 "$RUNTIME_STATE"
printf '1' > "$RUNTIME_STATE/enabled"

cp "$SRC_DIR/core/engine.py" "$APP_DIR/engine.py"
cp "$SRC_DIR/core/tray.py" "$APP_DIR/tray.py"
cp "$SRC_DIR/core/translate.py" "$APP_DIR/translate.py"
chmod +x "$APP_DIR/engine.py" "$APP_DIR/tray.py" "$APP_DIR/translate.py"

ln -sf "$APP_DIR/engine.py" "$BIN_DIR/hebrew-phonetic-engine"
ln -sf "$APP_DIR/tray.py" "$BIN_DIR/hebrew-phonetic-tray"
ln -sf "$APP_DIR/translate.py" "$BIN_DIR/hebrew-phonetic-translate"

# Load shared & DE-specific modules
# shellcheck source=de/common.sh
source "$SRC_DIR/de/common.sh"
backup_user_settings
install_ibus_component "$BIN_DIR/hebrew-phonetic-engine"

# shellcheck disable=SC1090
source "$SRC_DIR/de/${DE_TARGET}.sh"
configure_de

# Autostart tray applet
cat > "$AUTOSTART_DIR/hebrew-phonetic-tray.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Hebrew Phonetic Keyboard Tray
Exec=$BIN_DIR/hebrew-phonetic-tray
Icon=applications-internet
Terminal=false
X-GNOME-Autostart-enabled=true
EOF

pkill -f "hebrew-phonetic-tray" 2>/dev/null || true
nohup "$BIN_DIR/hebrew-phonetic-tray" >/dev/null 2>&1 &

echo ""
echo "Done! Installed for [$DE_TARGET]."
echo "Please log out and log back in once so KDE attaches IBus cleanly."
