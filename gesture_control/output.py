"""macOS output: the only module that creates or posts Quartz mouse and scroll events."""

import Quartz

from gesture_control.interaction import Drag, Move, Press, Release, Scroll
from gesture_control.mapping import Display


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


class QuartzMouseOutput:
    """Carries out input commands as left-button mouse and scroll events on the primary display."""

    def __init__(self):
        b = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID())
        self.display = Display(b.origin.x, b.origin.y, b.size.width, b.size.height)

    def send(self, command):
        if isinstance(command, Scroll):
            event = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitPixel, 1, command.pixels)
        elif isinstance(command, Move):
            event = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventMouseMoved, command.pos, Quartz.kCGMouseButtonLeft)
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
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
