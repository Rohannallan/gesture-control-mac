"""Apply a relative transform to the selected clip in Edits' macOS inspector."""

import ctypes as C
import math
import re
import threading
import time
from collections import deque
from dataclasses import dataclass

import objc
from AppKit import NSEvent, NSScreen, NSWorkspace

from gesture_control.config import TRANSFORM_RATE_S
from gesture_control.interaction import Drag, Press, Release
from gesture_control.output import QuartzMouseOutput

_BUNDLE = "com.burbn.basel.mac"
_UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
_UTF8 = 0x08000100
_DOUBLE = 13  # kCFNumberDoubleType
_EDGE = 9


class _Pair(C.Structure):
    _fields_ = (("a", C.c_double), ("b", C.c_double))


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
        self.get_pair = _bind(ax, "AXValueGetValue", boolean, ptr, C.c_int, ptr)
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

    def rect(self, node):
        if node is None:
            return None
        values = []
        for key, kind in (("AXPosition", 1), ("AXSize", 2)):
            value = self.read(node, key)
            if value is None:
                return None
            try:
                pair = _Pair()
                if not self.get_pair(value, kind, C.byref(pair)):
                    return None
                values.extend((pair.a, pair.b))
            finally:
                self.release(value)
        return tuple(values) if values[2] > 0 and values[3] > 0 else None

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
    clip: int | None
    scale: int | None
    rotation: int | None
    mode: str = "preview"
    area: tuple | None = None
    tool: int | None = None
    clip_rect: tuple | None = None

    def close(self, ax):
        for node in (self.app, self.window, self.clip, self.scale, self.rotation, self.tool):
            if node is not None:
                ax.release(node)

    def valid(self, ax):
        window = ax.read(self.app, "AXFocusedWindow")
        if window is None:
            return False
        try:
            if not ax.equal(self.window, window):
                return False
            if self.clip is not None and not ax.scalar(self.clip, "AXSelected"):
                return False
            if self.tool is not None and not ax.scalar(self.tool, "AXSelected"):
                return False
            return all(ax.can_set_value(node) for node in (self.scale, self.rotation) if node is not None)
        finally:
            ax.release(window)


def _inside(point, rect):
    if point is None or rect is None:
        return False
    x, y, width, height = rect
    return x <= point[0] < x + width and y <= point[1] < y + height


def _clip_area(point, rect, trim_selected, select_selected):
    if not _inside(point, rect):
        return None, None
    x, y, width, height = rect
    if width < 8:
        return None, None
    edge = min(_EDGE, width / 3)
    if trim_selected and point[0] < x + edge:
        return "trim_start", (x, y, edge, height)
    if trim_selected and point[0] >= x + width - edge:
        return "trim_end", (x + width - edge, y, edge, height)
    body = (x + edge, y, width - 2 * edge, height)
    if select_selected and _inside(point, body):
        return "move", body
    return None, None


def _find_target(ax, pid, pointer=None):
    app = ax.application(pid)
    ax.timeout(app, 0.10)
    window = ax.read(app, "AXFocusedWindow")
    if window is None:
        ax.release(app)
        return None
    queue = deque([ax.retain(window)])
    found = {}
    selected = []
    ids = {"editor.preview", "editor.preview.selection", "editor.timeline.ruler", "editor.tool.zoomSlider",
           "editor.tool.toolMode.trim", "editor.tool.toolMode.select"}
    try:
        for _ in range(350):
            if not queue:
                break
            node = queue.popleft()
            try:
                identity = ax.scalar(node, "AXIdentifier")
                role = ax.scalar(node, "AXRole")
                if identity in ids and identity not in found:
                    found[identity] = ax.retain(node)
                if role in ("AXSlider", "AXIncrementor", "AXStepper"):
                    label = ax.scalar(node, "AXDescription")
                    if label in ("Scale value", "Rotate") and label not in found and ax.can_set_value(node):
                        found[label] = ax.retain(node)
                if role == "AXButton" and identity and _UUID.fullmatch(identity) and ax.scalar(node, "AXSelected"):
                    selected.append(ax.retain(node))
                queue.extend(ax.children(node))
            finally:
                ax.release(node)
        clip = selected[0] if len(selected) == 1 else None
        preview = ax.rect(found.get("editor.preview"))
        if (clip is not None and "editor.preview.selection" in found and {"Scale value", "Rotate"} <= found.keys()
                and (pointer is None or _inside(pointer, preview))):
            return _Target(ax.retain(app), ax.retain(window), ax.retain(clip),
                           ax.retain(found["Scale value"]), ax.retain(found["Rotate"]), area=preview)
        zoom = found.get("editor.tool.zoomSlider")
        if zoom is not None and ax.can_set_value(zoom):
            for node in (found.get("editor.timeline.ruler"), zoom):
                area = ax.rect(node)
                if _inside(pointer, area):
                    return _Target(ax.retain(app), ax.retain(window), None, ax.retain(zoom), None, "zoom", area)
        if clip is not None and pointer is not None:
            trim = found.get("editor.tool.toolMode.trim")
            select = found.get("editor.tool.toolMode.select")
            rect = ax.rect(clip)
            mode, area = _clip_area(pointer, rect, trim is not None and ax.scalar(trim, "AXSelected"),
                                    select is not None and ax.scalar(select, "AXSelected"))
            if mode is not None:
                return _Target(ax.retain(app), ax.retain(window), ax.retain(clip), None, None, mode, area,
                               ax.retain(select if mode == "move" else trim), rect)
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


def _zoom_value(start, ratio):
    return min(1.0, max(0.0, start + math.log2(ratio) * 0.25))


def _pointer():
    screens = NSScreen.screens()
    if not screens:
        return None
    point = NSEvent.mouseLocation()
    return point.x, screens[0].frame().size.height - point.y


def _drag_points(target, start, command, window, display_width):
    x, y = start
    if target.mode == "move":
        offset = command.offset_x * display_width
    else:
        clip_x, _, width, _ = target.clip_rect
        if target.mode == "trim_start":
            x, offset = clip_x + 2, (1 - command.scale) * width
        else:
            x, offset = clip_x + width - 2, (command.scale - 1) * width
    if abs(offset) < 4 or window is None:
        return None
    left, _, width, _ = window
    destination = min(left + width - 2, max(left + 2, x + offset))
    if abs(destination - x) < 4:
        return None
    return (x, y), (destination, y)


def _commit_drag(ax, target, start, command):
    if ax.rect(target.clip) != target.clip_rect:
        return
    mouse = QuartzMouseOutput()
    points = _drag_points(target, start, command, ax.rect(target.window), mouse.display.width)
    if points is None:
        return
    begin, finish = points
    mouse.send(Press(begin, 1))
    try:
        mouse.send(Drag(((begin[0] + finish[0]) / 2, finish[1]), 1))
        mouse.send(Drag(finish, 1))
    finally:
        mouse.send(Release(finish, 1))


def _frontmost_edits():
    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    return app.processIdentifier() if app and app.bundleIdentifier() == _BUNDLE else None


class EditsTransformOutput:
    """Keep Accessibility IPC off the camera loop and coalesce consecutive updates."""

    def __init__(self):
        self.token = None
        self.mode = None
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
        target = baseline = pid = last_value = pending_edit = None
        refresh_after = 0.0
        generation = 0
        try:
            while not self._stop.wait(TRANSFORM_RATE_S):
                with objc.autorelease_pool():
                    front = _frontmost_edits()
                    pointer = _pointer() if front is not None else None
                    if front != pid or (target is not None and (
                            not target.valid(ax) or (baseline is None and not _inside(pointer, target.area)))):
                        self.token = None
                        self.mode = None
                        if target is not None:
                            target.close(ax)
                        target = baseline = pending_edit = None
                        pid, refresh_after = front, 0.0
                    if target is None and pid is not None and time.monotonic() >= refresh_after:
                        target = _find_target(ax, pid, pointer) if pointer is not None else None
                        refresh_after = time.monotonic() + 0.35
                        if target is not None:
                            generation += 1
                            self.token = generation
                            self.mode = target.mode
                    with self._lock:
                        commands = tuple(self._queue)
                        self._queue.clear()
                    for token, command in commands:
                        if command.phase == "cancel" and (token is None or token == self.token):
                            baseline = pending_edit = None
                            continue
                        if token is None or token != self.token or target is None:
                            continue
                        if self._stop.is_set() or _frontmost_edits() != pid or not target.valid(ax):
                            baseline = pending_edit = None
                            self.token = self.mode = None
                            target.close(ax)
                            target = None
                            continue
                        if command.phase == "begin":
                            baseline = pending_edit = None
                            if not _inside(pointer, target.area):
                                continue
                            if target.mode == "preview":
                                scale = ax.scalar(target.scale, "AXValue")
                                rotation = ax.scalar(target.rotation, "AXValue")
                                if scale is not None and rotation is not None:
                                    baseline = last_value = (scale, rotation)
                            elif target.mode == "zoom":
                                baseline = last_value = ax.scalar(target.scale, "AXValue")
                            else:
                                baseline = pointer
                        elif command.phase == "end":
                            if baseline is not None and pending_edit is not None:
                                _commit_drag(ax, target, baseline, pending_edit)
                            baseline = pending_edit = None
                        elif command.phase == "update" and baseline is not None:
                            if target.mode == "preview":
                                last_value = _write_transform(ax, target, baseline, last_value, command)
                            elif target.mode == "zoom":
                                zoom = round(_zoom_value(baseline, command.scale), 3)
                                if zoom != last_value:
                                    last_value = zoom if ax.write(target.scale, zoom) else None
                            else:
                                pending_edit = command
                                continue
                            if last_value is None:
                                baseline = pending_edit = None
                                self.token = self.mode = None
                                target.close(ax)
                                target = None
        finally:
            self.token = self.mode = None
            if target is not None:
                target.close(ax)
            ax.close()
