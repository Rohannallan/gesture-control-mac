"""A keyboard shortcut that works while any app is in front: Control+Option+Command+M.

The preview window's keys only work while the preview is focused, which it is not while
the cursor is being used on something else. This listens for one shortcut system-wide, so
mouse control can always be switched off (or on) from the keyboard.

It listens only: it cannot change or block a key, and it posts nothing. macOS shows every
key press to a listener like this, so the callback looks at the key code and the modifier
keys of each press, compares them with the shortcut, and keeps nothing else. It needs the
same Accessibility permission the program already needs to move the cursor.
"""

import threading

import Quartz

from gesture_control.config import HOTKEY_KEYCODE

MODIFIERS = Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskAlternate | Quartz.kCGEventFlagMaskCommand
# Shift is the only other modifier that must be up; Caps Lock and the like do not matter.
MODIFIERS_CHECKED = MODIFIERS | Quartz.kCGEventFlagMaskShift
SHORTCUT_NAME = "Control+Option+Command+M"


def is_shortcut(event):
    """Whether a key-down event is the shortcut, pressed afresh and not held to repeat."""
    return (Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode) == HOTKEY_KEYCODE
            and Quartz.CGEventGetFlags(event) & MODIFIERS_CHECKED == MODIFIERS
            and not Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventAutorepeat))


class GlobalHotkey:
    """Counts presses of the shortcut. The control loop asks for the count; nothing is done here."""

    def __init__(self):
        self.available = False  # False if macOS refused the listener (no permission)
        self._presses = 0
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

    def close(self):
        if self._loop is not None:
            Quartz.CFRunLoopStop(self._loop)
        self._thread.join(2.0)

    def _on_event(self, proxy, kind, event, refcon):
        if kind in (Quartz.kCGEventTapDisabledByTimeout, Quartz.kCGEventTapDisabledByUserInput):
            Quartz.CGEventTapEnable(self._tap, True)  # macOS switches a slow listener off; switch it back on
        elif kind == Quartz.kCGEventKeyDown and is_shortcut(event):
            with self._lock:
                self._presses += 1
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
