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
        self._moved_from = None  # the position of the last move or drag sent
        self._remainder = (0.0, 0.0)  # movement smaller than a whole point, not yet reported

    def send(self, command):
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
