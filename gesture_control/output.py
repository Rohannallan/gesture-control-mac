"""macOS output: the only module that creates or posts Quartz mouse and scroll events."""

import time

import Quartz

from gesture_control.interaction import DictationShortcut, Drag, Move, Press, Release, Scroll
from gesture_control.mapping import Display

# Carbon virtual key codes used by Core Graphics keyboard events.
_FUNCTION_KEY = 0x3F
_SPACE_KEY = 0x31


def _dictation_events(key_down):
    """Build one Fn edge or a complete legacy Fn+Space chord."""
    fn = Quartz.kCGEventFlagMaskSecondaryFn
    if key_down is None:
        keys = ((_FUNCTION_KEY, True, fn), (_SPACE_KEY, True, fn),
                (_SPACE_KEY, False, fn), (_FUNCTION_KEY, False, 0))
    else:
        keys = ((_FUNCTION_KEY, key_down, fn if key_down else 0),)
    for key, down, flags in keys:
        event = Quartz.CGEventCreateKeyboardEvent(None, key, down)
        if event is None:
            raise RuntimeError("macOS could not create the Wispr Flow shortcut")
        if key == _FUNCTION_KEY:
            Quartz.CGEventSetType(event, Quartz.kCGEventFlagsChanged)
        Quartz.CGEventSetFlags(event, flags)
        yield event


def ensure_event_access():
    """Whether this process may post input events (Accessibility permission).

    If it may not, macOS is asked to show its permission prompt and False is returned;
    events posted without the permission are silently ignored.
    """
    if not hasattr(Quartz, "CGPreflightPostEventAccess") or Quartz.CGPreflightPostEventAccess():
        return True
    if hasattr(Quartz, "CGRequestPostEventAccess"):
        Quartz.CGRequestPostEventAccess()
    return False


# A trackpad gesture uses the CGEvent type 29 envelope. These gesture payload
# fields are not named by the public Quartz SDK. AppKit decodes their subtypes
# into NSEventTypeMagnify and NSEventTypeRotate.
# https://github.com/Hammerspoon/hammerspoon/blob/master/extensions/eventtap/TouchEvents.c
_GESTURE_TYPE = 29
_GESTURE_SUBTYPE, _GESTURE_PHASE = 0x6E, 0x84
_MAGNIFY, _ROTATE = (0x08, 0x71), (0x05, 0x72)
_BEGAN, _CHANGED, _ENDED, _CANCELLED = 1, 2, 4, 8
_MAGNIFY_START, _ROTATE_START = 0.04, 4.0


class TrackpadOutput:
    """Send the deltas of one transform to its original foreground app and position."""

    def __init__(self):
        self._pid = None

    def send(self, command, pid):
        if command.phase == "begin":
            self.close()
            anchor = Quartz.CGEventCreate(None)
            if anchor is None:
                return
            position = Quartz.CGEventGetLocation(anchor)
            self._position = position.x, position.y
            self._pid = pid
            self._scale, self._angle = 1.0, 0.0
            self._magnifying = self._rotating = False
        elif self._pid == pid:
            if command.phase == "update":
                self._update(command.scale, command.degrees)
            else:
                self.close(_ENDED if command.phase == "end" else _CANCELLED)

    def _update(self, scale, angle):
        magnification = scale / self._scale - 1
        # Image coordinates grow downward. AppKit uses positive counterclockwise rotation.
        rotation = (self._angle - angle + 180) % 360 - 180
        if not self._magnifying and abs(magnification) >= _MAGNIFY_START:
            self._magnifying = self._post(_MAGNIFY, _BEGAN)
        if self._magnifying and magnification and self._post(_MAGNIFY, _CHANGED, magnification):
            self._scale = scale
        if not self._rotating and abs(rotation) >= _ROTATE_START:
            self._rotating = self._post(_ROTATE, _BEGAN)
        if self._rotating and rotation and self._post(_ROTATE, _CHANGED, rotation):
            self._angle = angle

    def close(self, phase=_CANCELLED):
        if self._pid is None:
            return
        if self._magnifying:
            self._post(_MAGNIFY, phase)
        if self._rotating:
            self._post(_ROTATE, phase)
        self._pid = None

    def _post(self, gesture, phase, value=0.0):
        event = Quartz.CGEventCreate(None)
        if event is None:
            return False
        subtype, value_field = gesture
        Quartz.CGEventSetType(event, _GESTURE_TYPE)
        Quartz.CGEventSetFlags(event, 0x100)
        Quartz.CGEventSetTimestamp(event, time.monotonic_ns())
        Quartz.CGEventSetLocation(event, self._position)
        Quartz.CGEventSetIntegerValueField(event, _GESTURE_SUBTYPE, subtype)
        Quartz.CGEventSetIntegerValueField(event, _GESTURE_PHASE, phase)
        Quartz.CGEventSetDoubleValueField(event, value_field, value)
        Quartz.CGEventPostToPid(self._pid, event)
        return True


class QuartzMouseOutput:
    """Carries out input commands as left-button mouse and scroll events on the primary display."""

    def __init__(self):
        b = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID())
        self.display = Display(b.origin.x, b.origin.y, b.size.width, b.size.height)
        self._moved_from = None  # the position of the last move or drag sent
        self._remainder = (0.0, 0.0)  # movement smaller than a whole point, not yet reported

    def send(self, command):
        if isinstance(command, DictationShortcut):
            for event in tuple(_dictation_events(command.key_down)):
                Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
            return
        if isinstance(command, Scroll):
            event = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitPixel, 1, command.pixels)
        elif isinstance(command, Move):
            event = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventMouseMoved, command.pos, Quartz.kCGMouseButtonLeft)
            self._report_movement(event, command.pos)
        else:
            kind = {Drag: Quartz.kCGEventLeftMouseDragged, Press: Quartz.kCGEventLeftMouseDown,
                    Release: Quartz.kCGEventLeftMouseUp}[type(command)]
            pos = command.pos
            if pos is None:
                loc = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
                pos = (loc.x, loc.y)
            event = Quartz.CGEventCreateMouseEvent(None, kind, pos, Quartz.kCGMouseButtonLeft)
            # macOS reads the click count from the event: 2 is what makes a double-click.
            Quartz.CGEventSetIntegerValueField(event, Quartz.kCGMouseEventClickState, command.clicks)
            if isinstance(command, Drag):
                self._report_movement(event, pos)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)

    def _report_movement(self, event, pos):
        """Write how far the cursor moved since the last move or drag into the event's movement fields.

        Ordinary apps read where the cursor is. Games that aim with the mouse lock the cursor
        and read only these fields, which an event made from a position alone leaves at 0.
        They take whole points, so the part of a movement under a point is carried into the
        next event: a slow hand still turns the view, and no movement is lost or invented.
        """
        if self._moved_from is not None:
            dx = pos[0] - self._moved_from[0] + self._remainder[0]
            dy = pos[1] - self._moved_from[1] + self._remainder[1]
            whole_x, whole_y = round(dx), round(dy)
            self._remainder = (dx - whole_x, dy - whole_y)
            Quartz.CGEventSetIntegerValueField(event, Quartz.kCGMouseEventDeltaX, whole_x)
            Quartz.CGEventSetIntegerValueField(event, Quartz.kCGMouseEventDeltaY, whole_y)
        self._moved_from = pos
