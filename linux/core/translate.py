#!/usr/bin/env python3
import os
import subprocess
import urllib.parse


def read_cmd(cmd: list[str]) -> str:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=1.0)
        if res.returncode == 0:
            return res.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return ""


def get_selected_or_copied_text() -> str:
    if os.environ.get("WAYLAND_DISPLAY"):
        for cmd in (
            ["wl-paste", "--no-newline", "--primary"],
            ["wl-paste", "--no-newline"],
        ):
            text = read_cmd(cmd)
            if text:
                return text

    for cmd in (
        ["xclip", "-o", "-selection", "primary"],
        ["xclip", "-o", "-selection", "clipboard"],
        ["xsel", "-op"],
        ["xsel", "-ob"],
    ):
        text = read_cmd(cmd)
        if text:
            return text

    return ""


def main() -> None:
    text = get_selected_or_copied_text()
    if not text:
        subprocess.run(
            ["notify-send", "Hebrew Phonetic", "No highlighted or copied text found."],
            check=False,
        )
        return

    prompt = f"Translate to English: {text}"
    url = "https://chatgpt.com/?temporary-chat=true&q=" + urllib.parse.quote(prompt)
    subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
