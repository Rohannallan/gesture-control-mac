"""Which kind of scroll event does an app accept?

    .venv/bin/python experiments/scroll_event_kinds.py

Run it, then within eight seconds click the window of the document that would not scroll,
so it is in front, and leave the cursor over the document (use the trackpad; the gesture
program should not be running). It sends six kinds of scroll event in turn, each for about
two seconds, scrolling down, with a pause between them. Before each kind it prints which
app's window the cursor is over, because a scroll goes to the window under the cursor: if
that says Terminal, the document was never sent anything. Note which numbers moved it.

Unlike the other scripts here, this one sends real scroll events to macOS. It sends
nothing else: no clicks, no cursor movement, no keys.

  1  what the program sends now: pixel amounts, marked as a smooth (trackpad-like) scroll,
     with no start or end marker
  2  the same, with the start, continue and end markers a real trackpad scroll carries
  3  mouse-wheel clicks: whole lines, not marked as smooth
  4  pixel amounts, not marked as smooth
  5  mouse-wheel lines, made to look as if they came from the hardware
  6  mouse-wheel lines, delivered at a later point in macOS's event path
"""

import time

import Quartz as Q

STEPS, PIXELS, GAP_S = 40, -12, 0.05  # about two seconds of steady scrolling down
BEGAN, CHANGED, ENDED = 1, 2, 4  # values of the scroll-phase field


def pixel_event(pixels):
    return Q.CGEventCreateScrollWheelEvent(None, Q.kCGScrollEventUnitPixel, 1, pixels)


def as_now(i):
    return pixel_event(PIXELS)


def with_phases(i):
    event = pixel_event(0 if i == STEPS - 1 else PIXELS)
    phase = BEGAN if i == 0 else ENDED if i == STEPS - 1 else CHANGED
    Q.CGEventSetIntegerValueField(event, Q.kCGScrollWheelEventScrollPhase, phase)
    return event


def wheel_lines(i):
    return Q.CGEventCreateScrollWheelEvent(None, Q.kCGScrollEventUnitLine, 1, -1) if i % 2 == 0 else None


def pixels_not_smooth(i):
    event = pixel_event(PIXELS)
    Q.CGEventSetIntegerValueField(event, Q.kCGScrollWheelEventIsContinuous, 0)
    return event


HARDWARE = Q.CGEventSourceCreate(Q.kCGEventSourceStateHIDSystemState)


def wheel_lines_as_hardware(i):
    return Q.CGEventCreateScrollWheelEvent(HARDWARE, Q.kCGScrollEventUnitLine, 1, -1) if i % 2 == 0 else None


KINDS = (  # (name, event maker, where in macOS's event path it is posted)
    ("1  as the program sends now", as_now, Q.kCGHIDEventTap),
    ("2  with start and end markers, like a trackpad", with_phases, Q.kCGHIDEventTap),
    ("3  mouse-wheel lines", wheel_lines, Q.kCGHIDEventTap),
    ("4  pixels, not marked as smooth", pixels_not_smooth, Q.kCGHIDEventTap),
    ("5  mouse-wheel lines, as if from the hardware", wheel_lines_as_hardware, Q.kCGHIDEventTap),
    ("6  mouse-wheel lines, delivered later in the event path", wheel_lines, Q.kCGSessionEventTap),
)


def app_under_cursor():
    """The name of the app whose window is topmost under the cursor."""
    at = Q.CGEventGetLocation(Q.CGEventCreate(None))
    windows = Q.CGWindowListCopyWindowInfo(
        Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements, Q.kCGNullWindowID)
    for window in windows:  # front to back
        box = window["kCGWindowBounds"]
        if (window.get("kCGWindowLayer") == 0 and box["X"] <= at.x <= box["X"] + box["Width"]
                and box["Y"] <= at.y <= box["Y"] + box["Height"]):
            return window["kCGWindowOwnerName"]
    return "no window"


def main():
    for left in range(8, 0, -1):
        print(f"Click the document's window and leave the cursor over it... {left}", flush=True)
        time.sleep(1)
    for name, make, tap in KINDS:
        print(f"\nSending kind {name}   (the cursor is over: {app_under_cursor()})", flush=True)
        for i in range(STEPS):
            event = make(i)
            if event is not None:
                Q.CGEventPost(tap, event)
            time.sleep(GAP_S)
        time.sleep(2.5)
    print("\nFinished. Tell me which numbers moved the document, and what the lines above say the cursor was over.")


if __name__ == "__main__":
    main()
