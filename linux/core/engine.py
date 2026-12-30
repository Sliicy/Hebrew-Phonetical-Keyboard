#!/usr/bin/env python3
import glob
import os
import sys
import time
import gi

gi.require_version("IBus", "1.0")
gi.require_version("GLib", "2.0")
gi.require_version("Gio", "2.0")
from gi.repository import IBus, GLib, GObject, Gio

RUNTIME_BASE = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/hebrew-phonetic-{os.getuid()}"
STATE_DIR = os.path.join(RUNTIME_BASE, "hebrew-phonetic")
ENABLED_FILE = os.path.join(STATE_DIR, "enabled")
STATUS_FILE = os.path.join(STATE_DIR, "status")

SOFIT_TIMEOUT_MS = 3000
COMBO_TIMEOUT_MS = 300

SOFIT_MAP = {
    "כ": "ך",
    "מ": "ם",
    "נ": "ן",
    "פ": "ף",
    "צ": "ץ",
}

MODIFIER_KEYVALS = {
    IBus.KEY_Shift_L, IBus.KEY_Shift_R,
    IBus.KEY_Control_L, IBus.KEY_Control_R,
    IBus.KEY_Alt_L, IBus.KEY_Alt_R,
    IBus.KEY_Meta_L, IBus.KEY_Meta_R,
    IBus.KEY_Super_L, IBus.KEY_Super_R,
    IBus.KEY_Hyper_L, IBus.KEY_Hyper_R,
    IBus.KEY_ISO_Level3_Shift, IBus.KEY_Mode_switch,
    IBus.KEY_Num_Lock, IBus.KEY_Scroll_Lock,
}

SOFIT_TRIGGERS = {
    IBus.KEY_comma: ",",
    IBus.KEY_period: ".",
    IBus.KEY_minus: "־",
    IBus.KEY_question: "?",
    IBus.KEY_parenleft: "(",
    IBus.KEY_parenright: ")",
    IBus.KEY_bracketleft: "[",
    IBus.KEY_bracketright: "]",
    IBus.KEY_less: "<",
    IBus.KEY_greater: ">",
}

PUNCTUATION_MAP = {
    IBus.KEY_colon: ("ְ", False),
    IBus.KEY_bar: ("ֽ", False),
    IBus.KEY_backslash: ("׀", False),
    IBus.KEY_apostrophe: ("׳", True),
    IBus.KEY_quotedbl: ("״", True),
}

SIMPLE_UNSHIFTED = {
    "g": "ג",
    "d": "ד",
    "v": "ו",
    "l": "ל",
    "q": "ק",
    "r": "ר",
    "b": "ב",
    "i": "י",
    "j": "י",
    "y": "י",
    "o": "וֹ",
    "u": "וּ",
}

SIMPLE_SHIFTED = {
    "e": ("ִ", False),
    "i": ("ִ", False),
    "y": ("ִ", False),
    "a": ("ֵ", False),
    "o": ("ֹ", False),
    "u": ("ֻ", False),
    "d": ("ּ", False),
    "r": ("ֿ", False),
    "v": ("וּ", True),
    "b": ("בּ", True),
    "t": ("ט", True),
    "l": ("ﭏ", True),
    "c": ("ך", True),
    "k": ("ך", True),
    "m": ("ם", True),
    "f": ("ף", True),
    "x": ("ץ", True),
    "z": ("ץ", True),
    "h": ("ח", True),
    "s": ("שׁ", True),
}

SOFIT_UNSHIFTED = {
    "k": "כ",
    "m": "מ",
    "n": "נ",
    "f": "פ",
    "p": "פ",
    "x": "צ",
}


def now_ms() -> float:
    return time.monotonic() * 1000.0


def atomic_write(path: str, value: str) -> None:
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(value)
    os.replace(tmp, path)


def read_capslock_led() -> bool | None:
    paths = glob.glob("/sys/class/leds/*capslock/brightness")
    if not paths:
        return None
    for p in paths:
        try:
            with open(p, "r", encoding="utf-8") as f:
                if f.read().strip() == "1":
                    return True
        except OSError:
            pass
    return False


class HebrewPhoneticEngine(IBus.Engine):
    __gtype_name__ = "HebrewPhoneticEngine"

    def __init__(self, bus: IBus.Bus, object_path: str):
        super().__init__(
            connection=bus.get_connection(),
            object_path=object_path,
            engine_name="hebrew-phonetic",
        )
        os.makedirs(STATE_DIR, mode=0o700, exist_ok=True)
        if not os.path.exists(ENABLED_FILE):
            atomic_write(ENABLED_FILE, "1")

        self._kb_enabled = self._read_enabled()
        self.last_status = ""
        self.preedit_supported = True
        self.surrounding_supported = False

        self.pending_char = ""
        self.combo_key = ""
        self.combo_time = 0.0
        self.double_key = ""
        self.double_time = 0.0
        self.sofit_candidate = ""
        self.sofit_time = 0.0
        self.word_length = 0
        self.timer_id = 0

        self._dir_monitor = Gio.File.new_for_path(STATE_DIR).monitor_directory(
            Gio.FileMonitorFlags.NONE, None
        )
        self._dir_monitor.connect("changed", self._on_state_dir_changed)
        self._write_status("disabled" if not self._kb_enabled else "standby")

    def _read_enabled(self) -> bool:
        try:
            with open(ENABLED_FILE, "r", encoding="utf-8") as f:
                return f.read().strip() != "0"
        except OSError:
            return True

    def _write_status(self, status: str) -> None:
        if status != self.last_status:
            self.last_status = status
            try:
                atomic_write(STATUS_FILE, status)
            except OSError:
                pass

    def _on_state_dir_changed(self, _monitor, gfile, _other, _event) -> None:
        if gfile and gfile.get_basename() == "enabled":
            new_enabled = self._read_enabled()
            if new_enabled != self._kb_enabled:
                self._kb_enabled = new_enabled
                if not self._kb_enabled:
                    self._flush_pending(reset_word=True)
                    self._write_status("disabled")
                else:
                    self._write_status("standby")

    def _cancel_timer(self) -> None:
        if self.timer_id:
            GLib.source_remove(self.timer_id)
            self.timer_id = 0

    def _set_preedit(self, text: str) -> None:
        if not self.preedit_supported:
            return
        if text:
            self.update_preedit_text(IBus.Text.new_from_string(text), len(text), True)
        else:
            self.update_preedit_text(IBus.Text.new_from_string(""), 0, False)

    def _delete_prev_char_fallback(self) -> None:
        if self.surrounding_supported:
            self.delete_surrounding_text(-1, 1)
        else:
            self.forward_key_event(IBus.KEY_BackSpace, 14, 0)

    def _commit(self, text: str) -> None:
        self.commit_text(IBus.Text.new_from_string(text))

    def _clear_tracking(self) -> None:
        self.combo_key = ""
        self.double_key = ""
        self.sofit_candidate = ""

    def _flush_pending(self, reset_word: bool = False) -> None:
        self._cancel_timer()
        if self.pending_char:
            ch = self.pending_char
            self.pending_char = ""
            self._set_preedit("")
            self._commit(ch)
        self._clear_tracking()
        if reset_word:
            self.word_length = 0

    def _on_timeout(self) -> bool:
        self.timer_id = 0
        if self.pending_char:
            ch = self.pending_char
            self.pending_char = ""
            self._set_preedit("")
            self._commit(ch)
        self._clear_tracking()
        return False

    def _schedule_flush(self, delay_ms: int) -> None:
        self._cancel_timer()
        self.timer_id = GLib.timeout_add(delay_ms, self._on_timeout)

    def _send_char(self, char: str, is_letter: bool = True) -> None:
        self._flush_pending(reset_word=False)
        self._commit(char)
        if is_letter:
            self.word_length += 1

    def _set_sofit_candidate(self, char: str, is_replacement: bool = False) -> None:
        self._cancel_timer()
        if is_replacement:
            if self.preedit_supported:
                self.pending_char = ""
                self._set_preedit("")
            else:
                self._delete_prev_char_fallback()
        else:
            self._flush_pending(reset_word=False)
            self.word_length += 1

        self.combo_key = ""
        self.double_key = ""

        if self.word_length > 1:
            self.sofit_candidate = char
            self.sofit_time = now_ms()
            if self.preedit_supported:
                self.pending_char = char
                self._set_preedit(char)
                self._schedule_flush(SOFIT_TIMEOUT_MS)
            else:
                self._commit(char)
        else:
            self.sofit_candidate = ""
            self._commit(char)

    def _set_sofit_and_combo(self, key: str, char: str) -> None:
        self._flush_pending(reset_word=False)
        self.word_length += 1
        t = now_ms()
        self.combo_key = key
        self.combo_time = t

        if self.word_length > 1:
            self.sofit_candidate = char
            self.sofit_time = t
            delay = SOFIT_TIMEOUT_MS
        else:
            self.sofit_candidate = ""
            delay = COMBO_TIMEOUT_MS

        if self.preedit_supported:
            self.pending_char = char
            self._set_preedit(char)
            self._schedule_flush(delay)
        else:
            self._commit(char)

    def _handle_double_press(
        self,
        key_id: str,
        single_char: str,
        double_char: str,
        is_letter: bool = True,
        also_combo_key: str = "",
    ) -> bool:
        t = now_ms()
        if (
            self.double_key == key_id
            and (t - self.double_time) < COMBO_TIMEOUT_MS
            and (not self.preedit_supported or self.pending_char == single_char)
        ):
            self._cancel_timer()
            if self.preedit_supported:
                self.pending_char = ""
                self._set_preedit("")
            else:
                self._delete_prev_char_fallback()
            self._commit(double_char)
            self._clear_tracking()
            return True

        self._flush_pending(reset_word=False)
        self.double_key = key_id
        self.double_time = t
        if also_combo_key:
            self.combo_key = also_combo_key
            self.combo_time = t
        if is_letter:
            self.word_length += 1

        if self.preedit_supported:
            self.pending_char = single_char
            self._set_preedit(single_char)
            self._schedule_flush(COMBO_TIMEOUT_MS)
        else:
            self._commit(single_char)
        return False

    def _check_and_apply_sofit(self, trigger_char: str) -> None:
        t = now_ms()
        if (
            self.sofit_candidate
            and (t - self.sofit_time) < SOFIT_TIMEOUT_MS
            and self.word_length > 1
            and self.sofit_candidate in SOFIT_MAP
        ):
            sofit = SOFIT_MAP[self.sofit_candidate]
            self._cancel_timer()
            if self.preedit_supported:
                self.pending_char = ""
                self._set_preedit("")
            else:
                self._delete_prev_char_fallback()
            self._commit(sofit + trigger_char)
        else:
            self._flush_pending(reset_word=False)
            self._commit(trigger_char)

        self._clear_tracking()
        self.word_length = 0

    def do_set_capabilities(self, cap: int) -> None:
        if cap != 0:
            cap_enum = getattr(IBus, "Capabilite", getattr(IBus, "Capability", None))
            if cap_enum is not None:
                self.preedit_supported = bool(cap & cap_enum.PREEDIT_TEXT)
                self.surrounding_supported = bool(cap & cap_enum.SURROUNDING_TEXT)

    def do_focus_out(self) -> None:
        self._flush_pending(reset_word=True)

    def do_reset(self) -> None:
        self._flush_pending(reset_word=True)

    def do_disable(self) -> None:
        self._flush_pending(reset_word=True)

    def do_destroy(self) -> None:
        self._cancel_timer()
        super().do_destroy()

    def do_process_key_event(self, keyval: int, _keycode: int, state: int) -> bool:
        if state & IBus.ModifierType.RELEASE_MASK:
            return False

        if keyval in MODIFIER_KEYVALS:
            return False

        if not self._kb_enabled:
            self._flush_pending(reset_word=True)
            self._write_status("disabled")
            return False

        if keyval == IBus.KEY_Caps_Lock:
            self._flush_pending(reset_word=True)
            return False

        caps_on = bool(state & IBus.ModifierType.LOCK_MASK) or (read_capslock_led() is True)
        if not caps_on:
            self._write_status("standby")
            self._flush_pending(reset_word=True)
            return False

        self._write_status("active")

        if state & (
            IBus.ModifierType.CONTROL_MASK
            | IBus.ModifierType.SUPER_MASK
            | IBus.ModifierType.META_MASK
            | IBus.ModifierType.MOD4_MASK
        ):
            self._flush_pending(reset_word=True)
            return False

        alt = bool(state & IBus.ModifierType.MOD1_MASK)
        shift = bool(state & IBus.ModifierType.SHIFT_MASK)

        lower_keyval = IBus.keyval_to_lower(keyval)
        uc = IBus.keyval_to_unicode(lower_keyval)
        if isinstance(uc, int):
            ch = chr(uc) if 0x20 <= uc <= 0x7E else ""
        else:
            ch = uc if uc and 0x20 <= ord(uc) <= 0x7E else ""

        if alt:
            if ch == "s" and not shift:
                self._send_char("שׂ", is_letter=True)
                return True
            self._flush_pending(reset_word=True)
            return False

        if keyval == IBus.KEY_BackSpace:
            if self.pending_char and self.preedit_supported:
                self._cancel_timer()
                self.pending_char = ""
                self._set_preedit("")
                self._clear_tracking()
                self.word_length = max(0, self.word_length - 1)
                return True
            self._flush_pending(reset_word=True)
            return False

        if keyval == IBus.KEY_space and not shift:
            self._check_and_apply_sofit(" ")
            return True
        if keyval in SOFIT_TRIGGERS:
            self._check_and_apply_sofit(SOFIT_TRIGGERS[keyval])
            return True

        if keyval in PUNCTUATION_MAP:
            out, is_letter = PUNCTUATION_MAP[keyval]
            self._send_char(out, is_letter=is_letter)
            return True

        if shift and "a" <= ch <= "z":
            if ch in SIMPLE_SHIFTED:
                out, is_letter = SIMPLE_SHIFTED[ch]
                self._send_char(out, is_letter=is_letter)
                return True
            if ch == "n":
                self._handle_double_press("sh-n", "ן", "׆", is_letter=True)
                return True
            if ch == "q":
                self._handle_double_press("sh-q", "ָ", "ֳ", is_letter=False)
                return True
            if ch == "p":
                self._handle_double_press("sh-p", "ַ", "ֲ", is_letter=False)
                return True
            self._flush_pending(reset_word=True)
            return False

        if not shift and "a" <= ch <= "z":
            if ch in SIMPLE_UNSHIFTED:
                self._send_char(SIMPLE_UNSHIFTED[ch], is_letter=True)
                return True
            if ch in SOFIT_UNSHIFTED:
                self._set_sofit_candidate(SOFIT_UNSHIFTED[ch])
                return True
            if ch == "c":
                self._set_sofit_and_combo("c", "כ")
                return True
            if ch == "t":
                self._handle_double_press("t", "ת", "ט", is_letter=True, also_combo_key="t")
                return True
            if ch == "a":
                self._handle_double_press("a", "א", "ע", is_letter=True)
                return True
            if ch == "e":
                self._handle_double_press("e", "ֶ", "ֱ", is_letter=False)
                return True
            if ch == "h":
                t = now_ms()
                if self.combo_key in ("c", "s") and (t - self.combo_time) < COMBO_TIMEOUT_MS:
                    out = "ח" if self.combo_key == "c" else "שׁ"
                    self._cancel_timer()
                    if self.preedit_supported:
                        self.pending_char = ""
                        self._set_preedit("")
                    else:
                        self._delete_prev_char_fallback()
                    self._commit(out)
                    self._clear_tracking()
                else:
                    self._send_char("ה", is_letter=True)
                return True
            if ch == "z":
                t = now_ms()
                if self.combo_key == "t" and (t - self.combo_time) < COMBO_TIMEOUT_MS:
                    self._set_sofit_candidate("צ", is_replacement=True)
                else:
                    self._send_char("ז", is_letter=True)
                return True
            if ch == "s":
                t = now_ms()
                if self.combo_key == "t" and (t - self.combo_time) < COMBO_TIMEOUT_MS:
                    self._set_sofit_candidate("צ", is_replacement=True)
                else:
                    self._handle_double_press("s", "ש", "ס", is_letter=True, also_combo_key="s")
                return True

        self._flush_pending(reset_word=True)
        return False


class EngineFactory(IBus.Factory):
    __gtype_name__ = "HebrewPhoneticFactory"

    def __init__(self, bus: IBus.Bus):
        super().__init__(
            connection=bus.get_connection(),
            object_path=IBus.PATH_FACTORY,
        )
        self._bus = bus
        self._engine_id = 0

    def do_create_engine(self, engine_name: str):
        if engine_name == "hebrew-phonetic":
            self._engine_id += 1
            path = f"/org/freedesktop/IBus/Engine/HebrewPhonetic/{self._engine_id}"
            return HebrewPhoneticEngine(self._bus, path)
        return super().do_create_engine(engine_name)


def main():
    exec_by_ibus = "--ibus" in sys.argv
    IBus.init()

    bus = IBus.Bus()
    if not bus.is_connected():
        print("Cannot connect to IBus daemon.", file=sys.stderr)
        sys.exit(1)

    loop = GLib.MainLoop()
    bus.connect("disconnected", lambda *_: loop.quit())

    factory = EngineFactory(bus)

    if exec_by_ibus:
        bus.request_name("org.freedesktop.IBus.HebrewPhonetic", 0)
    else:
        component = IBus.Component.new(
            "org.freedesktop.IBus.HebrewPhonetic",
            "Hebrew Phonetic Keyboard",
            "1.0.0",
            "MIT",
            "Hebrew Phonetic",
            "",
            sys.executable + " " + os.path.abspath(__file__),
            "hebrew-phonetic",
        )
        engine_desc = IBus.EngineDesc.new(
            "hebrew-phonetic",
            "Hebrew (Phonetic)",
            "Phonetic Hebrew keyboard toggled via Caps Lock",
            "he",
            "MIT",
            "Hebrew Phonetic",
            "",
            "default",
        )
        component.add_engine(engine_desc)
        bus.register_component(component)

    loop.run()


if __name__ == "__main__":
    main()
