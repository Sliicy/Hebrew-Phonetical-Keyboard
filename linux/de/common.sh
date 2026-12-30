#!/usr/bin/env bash
set -euo pipefail

backup_user_settings() {
    local backup_file="$HOME/.local/share/hebrew-phonetic/backup.json"
    [[ -f "$backup_file" ]] && return 0

    python3 - "$backup_file" <<'PY'
import json, os, shutil, subprocess, sys

backup_path = sys.argv[1]
data = {}

if shutil.which("gsettings"):
    for schema, key in (
        ("org.freedesktop.ibus.general", "use-system-keyboard-layout"),
        ("org.freedesktop.ibus.general", "embed-preedit-text"),
        ("org.freedesktop.ibus.panel", "show-icon-on-systray"),
    ):
        try:
            val = subprocess.check_output(["gsettings", "get", schema, key], text=True).strip()
            data[f"{schema}:{key}"] = val
        except Exception:
            pass

kread = shutil.which("kreadconfig6") or shutil.which("kreadconfig5")
if kread:
    for key in ("InputMethod", "VirtualKeyboardEnabled"):
        try:
            data[f"kwin:{key}"] = subprocess.check_output(
                [kread, "--file", "kwinrc", "--group", "Wayland", "--key", key], text=True
            ).strip()
        except Exception:
            data[f"kwin:{key}"] = ""

os.makedirs(os.path.dirname(backup_path), exist_ok=True)
with open(backup_path, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2)
PY
}

install_ibus_component() {
    local engine_bin="$1"
    local xml_content
    xml_content=$(cat <<EOF
<?xml version="1.0" encoding="utf-8"?>
<component>
  <name>org.freedesktop.IBus.HebrewPhonetic</name>
  <description>Hebrew Phonetic Keyboard</description>
  <exec>$engine_bin --ibus</exec>
  <version>1.0.0</version>
  <author>Hebrew Phonetic</author>
  <license>MIT</license>
  <homepage></homepage>
  <textdomain>hebrew-phonetic</textdomain>
  <engines>
    <engine>
      <name>hebrew-phonetic</name>
      <language>he</language>
      <license>MIT</license>
      <author>Hebrew Phonetic</author>
      <layout>default</layout>
      <longname>Hebrew (Phonetic)</longname>
      <description>Phonetic Hebrew keyboard toggled via Caps Lock</description>
      <rank>99</rank>
      <symbol>א</symbol>
      <icon>applications-internet</icon>
    </engine>
  </engines>
</component>
EOF
)

    if [[ -w /usr/share/ibus/component ]] || { [[ ! -e /run/ostree-booted ]] && command -v sudo >/dev/null 2>&1; }; then
        printf '%s\n' "$xml_content" | sudo tee /usr/share/ibus/component/hebrew-phonetic.xml >/dev/null
        sudo ibus write-cache --system
    else
        local user_comp="$HOME/.local/share/ibus/component"
        mkdir -p "$user_comp"
        printf '%s\n' "$xml_content" > "$user_comp/hebrew-phonetic.xml"
        mkdir -p "$HOME/.config/environment.d"
        printf 'IBUS_COMPONENT_PATH=%s:/usr/share/ibus/component\n' "$user_comp" \
            > "$HOME/.config/environment.d/90-hebrew-phonetic-comp.conf"
        IBUS_COMPONENT_PATH="$user_comp:/usr/share/ibus/component" ibus write-cache
    fi
}

configure_ibus_preload_engines() {
    command -v gsettings >/dev/null 2>&1 || return 0
    python3 - <<'PY'
import ast, subprocess

def get_list(key):
    try:
        out = subprocess.check_output(["gsettings", "get", "org.freedesktop.ibus.general", key], text=True).strip()
        if out.startswith("@as"):
            return []
        return list(ast.literal_eval(out))
    except Exception:
        return []

def set_list(key, vals):
    subprocess.run(["gsettings", "set", "org.freedesktop.ibus.general", key, str(vals)], check=False)

preload = get_list("preload-engines")
if "hebrew-phonetic" in preload:
    preload.remove("hebrew-phonetic")
preload.insert(0, "hebrew-phonetic")
if "xkb:us::eng" not in preload:
    preload.append("xkb:us::eng")
set_list("preload-engines", preload)

order = get_list("engines-order")
if "hebrew-phonetic" in order:
    order.remove("hebrew-phonetic")
order.insert(0, "hebrew-phonetic")
set_list("engines-order", order)

subprocess.run(["gsettings", "set", "org.freedesktop.ibus.general", "use-system-keyboard-layout", "true"], check=False)
subprocess.run(["gsettings", "set", "org.freedesktop.ibus.general", "embed-preedit-text", "true"], check=False)
subprocess.run(["gsettings", "set", "org.freedesktop.ibus.panel", "show-icon-on-systray", "false"], check=False)
PY
}
