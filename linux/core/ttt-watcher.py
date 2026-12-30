#!/usr/bin/env python3
import glob
import os
import selectors
import subprocess
import time
import evdev


def capslock_on() -> bool:
    for p in glob.glob("/sys/class/leds/*capslock/brightness"):
        try:
            with open(p, "r", encoding="utf-8") as f:
                if f.read().strip() == "1":
                    return True
        except OSError:
            pass
    return False


def main() -> None:
    sel = selectors.DefaultSelector()
    for path in evdev.list_devices():
        try:
            dev = evdev.InputDevice(path)
            caps = dev.capabilities()
            if evdev.ecodes.EV_KEY in caps and evdev.ecodes.KEY_T in caps[evdev.ecodes.EV_KEY]:
                sel.register(dev, selectors.EVENT_READ)
        except OSError:
            pass

    t_times: list[float] = []
    translate_bin = os.path.expanduser("~/.local/bin/hebrew-phonetic-translate")

    while True:
        for key, _ in sel.select():
            for ev in key.fileobj.read():
                if ev.type == evdev.ecodes.EV_KEY and ev.value == 1:
                    if ev.code == evdev.ecodes.KEY_T and not capslock_on():
                        now = time.monotonic()
                        t_times = [x for x in t_times if now - x < 0.8] + [now]
                        if len(t_times) >= 3:
                            t_times.clear()
                            subprocess.Popen([translate_bin])
                    else:
                        t_times.clear()


if __name__ == "__main__":
    main()
