# Hebrew Phonetic Keyboard for Linux

Native **IBus** input engine + **System Tray** toggle supporting Wayland and X11 across Fedora, Ubuntu/Debian/Kubuntu/KDE Neon, Arch, and openSUSE.

## Install

```bash
cd linux
./install.sh
```

Then **log out and log back in once** so your desktop attaches the refreshed IBus registry (especially on KDE Plasma Wayland).

### Useful Installer Flags
- `./install.sh --de=kde` / `--de=gnome` / `--de=generic` — Force a specific desktop integration module.
- `./install.sh --skip-deps` — Skip distro package installation (useful when updating or re-testing scripts).

## Usage

- Leave **Hebrew (Phonetic)** selected as your input source.
- **Caps Lock ON** ➜ Types phonetic Hebrew (blue `א` icon in system tray).
- **Caps Lock OFF** ➜ Normal English typing (grey `א` icon in system tray).
- **System Tray `א` menu:**
  - Uncheck **Enable Phonetic Keyboard** (or click **Turn Off & Quit Tray**) to completely disable the script so Caps Lock behaves normally.
  - Click **Translate Highlighted Text (ChatGPT)** to translate whatever text is currently highlighted.

## Desktop Notes

### KDE Plasma (Wayland & X11)
- Automatically sets **System Settings → Keyboard → Virtual Keyboard** to **IBus Wayland** (on Wayland) or configures X11 IBus, and waits for Plasma's `StatusNotifierWatcher` on boot so the tray icon appears reliably.
- To bind a keyboard shortcut for Quick Translation: **System Settings → Keyboard → Shortcuts → Add New → Command or Script** → `~/.local/bin/hebrew-phonetic-translate`.

### GNOME
- Automatically enables `gnome-shell-extension-appindicator` for the top-bar tray icon and adds **Hebrew (Phonetic)** to Input Sources.

## Optional: Typing `ttt` Anywhere on Wayland

On Wayland, apps cannot sniff keystrokes outside text fields without explicit `input` group permission. If you want typing `ttt` anywhere (while Caps Lock is OFF) to trigger translation like on Windows:

1. Install `evdev` (`python3-evdev` on Fedora, `python3-evdev` on Debian/Ubuntu, `python-evdev` on Arch).
2. Add your user to the `input` group and re-login:
   ```bash
   sudo usermod -aG input "$USER"
   ```
3. Run `~/.local/share/hebrew-phonetic/` / `linux/core/ttt-watcher.py` at startup.

## Uninstall

```bash
./uninstall.sh
```
