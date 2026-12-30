#!/usr/bin/env bash
set -euo pipefail

DE_TARGET="${1:-generic}"

if [[ -f /etc/os-release ]]; then
    # shellcheck disable=SC1091
    source /etc/os-release
else
    ID=""
    ID_LIKE=""
fi

DISTRO_STR=" ${ID:-} ${ID_LIKE:-} "

# Immutable ostree distros (Fedora Kinoite / Silverblue / Bazzite / openSUSE Kalpa)
if [[ -e /run/ostree-booted ]]; then
    echo "[pkg] Immutable ostree OS detected; skipping package manager install."
    echo "      Make sure ibus, python3-gobject/pygobject, gtk3, libayatana-appindicator, and wl-clipboard are layered if missing."
    exit 0
fi

if [[ "$DISTRO_STR" == *" fedora "* || "$DISTRO_STR" == *" rhel "* || "$DISTRO_STR" == *" centos "* ]]; then
    PKGS=(
        ibus
        ibus-panel
        ibus-wayland
        ibus-gtk3
        ibus-gtk4
        python3-gobject
        python3-ibus
        gtk3
        libayatana-appindicator-gtk3
        wl-clipboard
        xclip
        libnotify
    )
    if [[ "$DE_TARGET" == "gnome" ]]; then
        PKGS+=(gnome-shell-extension-appindicator)
    fi
    sudo dnf install -y "${PKGS[@]}"

elif [[ "$DISTRO_STR" == *" debian "* || "$DISTRO_STR" == *" ubuntu "* ]]; then
    sudo apt-get update
    PKGS=(
        ibus
        ibus-gtk3
        python3-gi
        gir1.2-gtk-3.0
        gir1.2-ibus-1.0
        gir1.2-ayatanaappindicator3-0.1
        wl-clipboard
        xclip
        libnotify-bin
    )
    if apt-cache show ibus-gtk4 >/dev/null 2>&1; then
        PKGS+=(ibus-gtk4)
    fi
    if [[ "$DE_TARGET" == "gnome" ]]; then
        PKGS+=(gnome-shell-extension-appindicator)
    fi
    sudo apt-get install -y "${PKGS[@]}"

elif [[ "$DISTRO_STR" == *" arch "* ]]; then
    PKGS=(
        ibus
        python-gobject
        gtk3
        libayatana-appindicator
        wl-clipboard
        xclip
        libnotify
    )
    sudo pacman -S --needed --noconfirm "${PKGS[@]}"

elif [[ "$DISTRO_STR" == *" suse "* || "$DISTRO_STR" == *" opensuse "* ]]; then
    PKGS=(
        ibus
        ibus-gtk3
        python3-gobject
        gtk3
        typelib-1_0-IBus-1_0
        typelib-1_0-AyatanaAppIndicator3-0_1
        wl-clipboard
        xclip
        libnotify-tools
    )
    sudo zypper install -y "${PKGS[@]}"

else
    echo "[pkg] Unknown distro ($ID). Please ensure these are installed:"
    echo "      ibus, PyGObject (gi), IBus & Gtk3 GObject-Introspection typelibs, AyatanaAppIndicator3, wl-clipboard, notify-send."
fi
