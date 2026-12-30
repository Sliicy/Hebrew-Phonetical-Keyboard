#!/usr/bin/env bash
set -euo pipefail

configure_de() {
    local session_type="${XDG_SESSION_TYPE:-x11}"
    echo "[generic] Configuring IBus ($session_type)..."
    configure_ibus_preload_engines

    if [[ "$session_type" == "x11" ]]; then
        mkdir -p "$HOME/.config/environment.d"
        cat > "$HOME/.config/environment.d/80-ibus-x11.conf" <<'EOF'
GTK_IM_MODULE=ibus
QT_IM_MODULE=ibus
XMODIFIERS=@im=ibus
EOF
        ibus-daemon -drx || ibus restart || true
        sleep 1
        ibus engine hebrew-phonetic 2>/dev/null || true
    else
        echo "[generic] Wayland compositor detected (${XDG_CURRENT_DESKTOP:-unknown})."
        echo "          Launch 'ibus start --type wayland' in your compositor startup, then run 'ibus engine hebrew-phonetic'."
    fi
}
