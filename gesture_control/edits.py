"""Apply a relative transform to the selected clip in Edits' macOS inspector."""

import ctypes as C
import re
import threading
import time
from collections import deque
from dataclasses import dataclass

import objc
from AppKit import NSWorkspace

from gesture_control.config import TRANSFORM_RATE_S

_BUNDLE = "com.burbn.basel.mac"
_UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
_UTF8 = 0x08000100
_DOUBLE = 13  # kCFNumberDoubleType


def _bind(library, name, result, *arguments):
    function = getattr(library, name)
    function.restype, function.argtypes = result, arguments
    return function


class _Accessibility:
    """Small binding to the public Accessibility and Core Foundation C APIs."""

    def __init__(self):
        ptr, index, boolean = C.c_void_p, C.c_long, C.c_ubyte
        ax = C.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        cf = C.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        self.application = _bind(ax, "AXUIElementCreateApplication", ptr, C.c_int)
        self.timeout = _bind(ax, "AXUIElementSetMessagingTimeout", C.c_int, ptr, C.c_float)
        self.copy = _bind(ax, "AXUIElementCopyAttributeValue", C.c_int, ptr, ptr, C.POINTER(ptr))
        self.set = _bind(ax, "AXUIElementSetAttributeValue", C.c_int, ptr, ptr, ptr)
        self.settable = _bind(ax, "AXUIElementIsAttributeSettable", C.c_int, ptr, ptr, C.POINTER(boolean))
        self.release = _bind(cf, "CFRelease", None, ptr)
        self.retain = _bind(cf, "CFRetain", ptr, ptr)
        self.equal = _bind(cf, "CFEqual", boolean, ptr, ptr)
        self.make_string = _bind(cf, "CFStringCreateWithCString", ptr, ptr, C.c_char_p, C.c_uint32)
        self.get_string = _bind(cf, "CFStringGetCString", boolean, ptr, ptr, index, C.c_uint32)
        self.count = _bind(cf, "CFArrayGetCount", index, ptr)
        self.item = _bind(cf, "CFArrayGetValueAtIndex", ptr, ptr, index)
        self.make_number = _bind(cf, "CFNumberCreate", ptr, ptr, index, ptr)
        self.get_number = _bind(cf, "CFNumberGetValue", boolean, ptr, index, ptr)
        self.get_type = _bind(cf, "CFGetTypeID", C.c_ulong, ptr)
        self.string_type = _bind(cf, "CFStringGetTypeID", C.c_ulong)()
        self.number_type = _bind(cf, "CFNumberGetTypeID", C.c_ulong)()
        self.boolean_type = _bind(cf, "CFBooleanGetTypeID", C.c_ulong)()
        self.get_bool = _bind(cf, "CFBooleanGetValue", boolean, ptr)
        self.names = {}

    def name(self, key):
        if key not in self.names:
            self.names[key] = self.make_string(None, key.encode(), _UTF8)
        return self.names[key]

    def read(self, node, key):
        value = C.c_void_p()
        if self.copy(node, self.name(key), C.byref(value)) == 0:
            return value.value
        return None

    def scalar(self, node, key):
        value = self.read(node, key)
        if value is None:
            return None
        try:
            kind = self.get_type(value)
            if kind == self.number_type:
                number = C.c_double()
                if self.get_number(value, _DOUBLE, C.byref(number)):
                    return number.value
            elif kind == self.string_type:
                buffer = C.create_string_buffer(192)
                if self.get_string(value, buffer, len(buffer), _UTF8):
                    return buffer.value.decode()
            elif kind == self.boolean_type:
                return bool(self.get_bool(value))
        finally:
            self.release(value)
        return None

    def children(self, node):
        children = self.read(node, "AXChildren")
        if children is None:
            return ()
        try:
            return tuple(self.retain(self.item(children, i)) for i in range(min(self.count(children), 300)))
        finally:
            self.release(children)

    def can_set_value(self, node):
        allowed = C.c_ubyte()
        return self.settable(node, self.name("AXValue"), C.byref(allowed)) == 0 and bool(allowed.value)

    def write(self, node, value):
        number = self.make_number(None, _DOUBLE, C.byref(C.c_double(value)))
        try:
            return self.set(node, self.name("AXValue"), number) == 0
        finally:
            self.release(number)

    def close(self):
        for value in self.names.values():
            self.release(value)


@dataclass
class _Target:
    app: int
    window: int
    clip: int
    scale: int
    rotation: int

    def close(self, ax):
        for node in (self.app, self.window, self.clip, self.scale, self.rotation):
            ax.release(node)

    def valid(self, ax):
        window = ax.read(self.app, "AXFocusedWindow")
        if window is None:
            return False
        try:
            return (ax.equal(self.window, window) and bool(ax.scalar(self.clip, "AXSelected"))
                    and ax.can_set_value(self.scale) and ax.can_set_value(self.rotation))
        finally:
            ax.release(window)


def _find_target(ax, pid):
    app = ax.application(pid)
    ax.timeout(app, 0.10)
    window = ax.read(app, "AXFocusedWindow")
    if window is None:
        ax.release(app)
        return None
    queue = deque([ax.retain(window)])
    found = {}
    selected = []
    preview = False
    try:
        for _ in range(350):
            if not queue:
                break
            node = queue.popleft()
            try:
                identity = ax.scalar(node, "AXIdentifier")
                role = ax.scalar(node, "AXRole")
                if identity == "editor.preview.selection":
                    preview = True
                if role in ("AXSlider", "AXIncrementor", "AXStepper"):
                    label = ax.scalar(node, "AXDescription")
                    if label in ("Scale value", "Rotate") and label not in found and ax.can_set_value(node):
                        found[label] = ax.retain(node)
                if role == "AXButton" and identity and _UUID.fullmatch(identity) and ax.scalar(node, "AXSelected"):
                    selected.append(ax.retain(node))
                queue.extend(ax.children(node))
            finally:
                ax.release(node)
        if preview and len(selected) == 1 and {"Scale value", "Rotate"} <= found.keys():
            return _Target(ax.retain(app), ax.retain(window), ax.retain(selected[0]),
                           ax.retain(found["Scale value"]), ax.retain(found["Rotate"]))
        return None
    finally:
        for node in (*queue, *found.values(), *selected, window, app):
            ax.release(node)


def _limit(ax, node, value, minimum=None):
    lower = ax.scalar(node, "AXMinValue")
    upper = ax.scalar(node, "AXMaxValue")
    if lower is not None or minimum is not None:
        value = max(value, lower if lower is not None else minimum)
    if upper is not None:
        value = min(value, upper)
    return value


def _write_transform(ax, target, baseline, last_value, command):
    scale = _limit(ax, target.scale, round(baseline[0] * command.scale, 1), minimum=1.0)
    rotation = _limit(ax, target.rotation, round(baseline[1] + command.degrees, 1))
    if scale != last_value[0] and not ax.write(target.scale, scale):
        return None
    if rotation != last_value[1] and not ax.write(target.rotation, rotation):
        return None
    return scale, rotation


def _frontmost_edits():
    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    return app.processIdentifier() if app and app.bundleIdentifier() == _BUNDLE else None


class EditsTransformOutput:
    """Keep Accessibility IPC off the camera loop and coalesce consecutive updates."""

    def __init__(self):
        self.token = None
        self._queue = deque()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="edits-transform", daemon=True)
        self._thread.start()

    def send(self, command, token):
        with self._lock:
            if command.phase == "update" and self._queue and self._queue[-1][0] == token \
                    and self._queue[-1][1].phase == "update":
                self._queue[-1] = (token, command)
            else:
                self._queue.append((token, command))

    def close(self):
        self._stop.set()
        self._thread.join(timeout=0.6)

    def _run(self):
        ax = _Accessibility()
        target = baseline = pid = last_value = None
        refresh_after = 0.0
        generation = 0
        try:
            while not self._stop.wait(TRANSFORM_RATE_S):
                with objc.autorelease_pool():
                    front = _frontmost_edits()
                    if front != pid or (target is not None and not target.valid(ax)):
                        self.token = None
                        if target is not None:
                            target.close(ax)
                        target = baseline = None
                        pid, refresh_after = front, 0.0
                    if target is None and pid is not None and time.monotonic() >= refresh_after:
                        target = _find_target(ax, pid)
                        refresh_after = time.monotonic() + 0.6
                        if target is not None:
                            generation += 1
                            self.token = generation
                    with self._lock:
                        commands = tuple(self._queue)
                        self._queue.clear()
                    for token, command in commands:
                        if command.phase == "end":
                            if token is None or token == self.token:
                                baseline = None
                        elif token is None or token != self.token:
                            continue
                        elif command.phase == "begin" and target is not None and target.valid(ax):
                            scale, rotation = ax.scalar(target.scale, "AXValue"), ax.scalar(target.rotation, "AXValue")
                            baseline = last_value = (scale, rotation) if scale is not None and rotation is not None else None
                        elif command.phase == "update" and baseline is not None and not self._stop.is_set():
                            if _frontmost_edits() != pid or target is None or not target.valid(ax):
                                baseline = None
                                self.token = None
                                if target is not None:
                                    target.close(ax)
                                    target = None
                                continue
                            last_value = _write_transform(ax, target, baseline, last_value, command)
                            if last_value is None:
                                baseline = None
                                self.token = None
                                target.close(ax)
                                target = None
        finally:
            self.token = None
            if target is not None:
                target.close(ax)
            ax.close()
