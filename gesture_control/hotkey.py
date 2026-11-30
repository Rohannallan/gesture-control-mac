"""System-wide mouse control and Voice Control shortcuts.

The preview window's keys only work while the preview is focused, which it is not while
the cursor is being used on something else. This listens for one shortcut system-wide, so
mouse control can always be switched off (or on) from the keyboard.

It listens only: it cannot change or block a key, and it posts nothing. macOS shows every
key press to a listener like this, so the callback looks at the key code and the modifier
keys of each press and keeps only the resulting control request. It needs the
same Accessibility permission the program already needs to move the cursor.
"""

import threading

import Quartz

from gesture_control.config import HOTKEY_KEYCODE

MODIFIERS = Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskAlternate | Quartz.kCGEventFlagMaskCommand
# Shift is the only other modifier that must be up; Caps Lock and the like do not matter.
MODIFIERS_CHECKED = MODIFIERS | Quartz.kCGEventFlagMaskShift
SHORTCUT_NAME = "Control+Option+Command+M"
ACTIVATE_TWO_HAND = "Activate two-hand mode"
DEACTIVATE_TWO_HAND = "Deactivate two-hand mode"
_MODE_KEYS = {0x20: True, 0x26: False}  # Carbon virtual keys U and J


def _shortcut_key(event):
    if (Quartz.CGEventGetFlags(event) & MODIFIERS_CHECKED == MODIFIERS
            and not Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventAutorepeat)):
        return Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode)
    return None


def is_shortcut(event):
    """Whether this is an initial press of the mouse control shortcut."""
    return _shortcut_key(event) == HOTKEY_KEYCODE


class GlobalHotkey:
    """Pass mouse toggles and the latest explicit mode request to the control loop."""

    def __init__(self, *, voice_control=False):
        self.available = False  # False if macOS refused the listener (no permission)
        self._presses = 0
        self.voice_control = voice_control
        self._mode_request = None
        self._lock = threading.Lock()
        self._loop = self._tap = None
        ready = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(ready,), daemon=True)
        self._thread.start()
        ready.wait(2.0)

    def pressed(self):
        """How many times the shortcut was pressed since this was last asked."""
        with self._lock:
            presses, self._presses = self._presses, 0
        return presses

    def requested_mode(self):
        """True/False when Voice Control requested a mode, or None when idle."""
        with self._lock:
            requested, self._mode_request = self._mode_request, None
        return requested

    def close(self):
        if self._loop is not None:
            Quartz.CFRunLoopStop(self._loop)
        self._thread.join(2.0)

    def _on_event(self, proxy, kind, event, refcon):
        if kind in (Quartz.kCGEventTapDisabledByTimeout, Quartz.kCGEventTapDisabledByUserInput):
            Quartz.CGEventTapEnable(self._tap, True)  # macOS switches a slow listener off; switch it back on
        elif kind == Quartz.kCGEventKeyDown:
            key = _shortcut_key(event)
            if key == HOTKEY_KEYCODE:
                with self._lock:
                    self._presses += 1
            elif key in _MODE_KEYS and self.voice_control:
                with self._lock:
                    self._mode_request = _MODE_KEYS[key]
        return event

    def _run(self, ready):
        self._tap = Quartz.CGEventTapCreate(
            Quartz.kCGSessionEventTap, Quartz.kCGHeadInsertEventTap, Quartz.kCGEventTapOptionListenOnly,
            Quartz.CGEventMaskBit(Quartz.kCGEventKeyDown), self._on_event, None)
        if self._tap is None:
            ready.set()
            return
        source = Quartz.CFMachPortCreateRunLoopSource(None, self._tap, 0)
        self._loop = Quartz.CFRunLoopGetCurrent()
        Quartz.CFRunLoopAddSource(self._loop, source, Quartz.kCFRunLoopCommonModes)
        Quartz.CGEventTapEnable(self._tap, True)
        self.available = True
        ready.set()
        Quartz.CFRunLoopRun()
