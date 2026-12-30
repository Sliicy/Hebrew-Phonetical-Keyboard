#!/usr/bin/env bash
set -euo pipefail

configure_de() {
    echo "[gnome] Configuring GNOME..."
    gnome-extensions enable appindicatorsupport@rgcjonas.gmail.com 2>/dev/null || true

    python3 - <<'PY'
import ast, subprocess
raw = subprocess.check_output(["gsettings", "get", "org.gnome.desktop.input-sources", "sources"], text=True).strip()
sources = [] if raw.startswith("@a") else ast.literal_eval(raw)
entry = ("ibus", "hebrew-phonetic")
if entry not in sources:
    sources.append(entry)
    subprocess.run(["gsettings", "set", "org.gnome.desktop.input-sources", "sources", str(sources)], check=True)
idx = sources.index(entry)
subprocess.run(["gsettings", "set", "org.gnome.desktop.input-sources", "current", f"uint32 {idx}"], check=True)
PY

    ibus restart 2>/dev/null || true
}
