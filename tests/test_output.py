"""The macOS boundary: how each input command becomes a Quartz event."""

import types
import unittest
from pathlib import Path
from unittest import mock

import Quartz

from v0_harness import ROOT

from gesture_control import output
from gesture_control.interaction import Drag, Move, Press, Release, Scroll


class Posting(unittest.TestCase):
    def send(self, command, cursor=(321.0, 123.0)):
        posted = []
        bounds = types.SimpleNamespace(origin=types.SimpleNamespace(x=0.0, y=0.0),
                                       size=types.SimpleNamespace(width=1000.0, height=800.0))
        real_location = Quartz.CGEventGetLocation
        with mock.patch.object(Quartz, "CGEventPost", lambda tap, event: posted.append((tap, event))), \
                mock.patch.object(Quartz, "CGDisplayBounds", lambda display: bounds), \
                mock.patch.object(Quartz, "CGEventGetLocation", lambda event: types.SimpleNamespace(x=cursor[0], y=cursor[1])):
            output.QuartzMouseOutput().send(command)
        self.assertEqual(len(posted), 1)
        tap, event = posted[0]
        self.assertEqual(tap, Quartz.kCGHIDEventTap)
        loc = real_location(event)
        return types.SimpleNamespace(
            type=Quartz.CGEventGetType(event), pos=(loc.x, loc.y),
            clicks=Quartz.CGEventGetIntegerValueField(event, Quartz.kCGMouseEventClickState),
            scroll=Quartz.CGEventGetIntegerValueField(event, Quartz.kCGScrollWheelEventPointDeltaAxis1))

    def test_move(self):
        e = self.send(Move((200.0, 300.0)))
        self.assertEqual((e.type, e.pos), (Quartz.kCGEventMouseMoved, (200.0, 300.0)))

    def test_drag_is_a_move_with_the_left_button_held(self):
        e = self.send(Drag((200.0, 300.0), 1))
        self.assertEqual((e.type, e.pos, e.clicks), (Quartz.kCGEventLeftMouseDragged, (200.0, 300.0), 1))

    def test_press_and_release(self):
        down, up = self.send(Press((10.0, 20.0), 1)), self.send(Release((10.0, 20.0), 1))
        self.assertEqual((down.type, down.pos, down.clicks), (Quartz.kCGEventLeftMouseDown, (10.0, 20.0), 1))
        self.assertEqual((up.type, up.pos, up.clicks), (Quartz.kCGEventLeftMouseUp, (10.0, 20.0), 1))

    def test_double_click_is_marked_on_the_event_itself(self):
        self.assertEqual(self.send(Press((10.0, 20.0), 2)).clicks, 2)
        self.assertEqual(self.send(Release((10.0, 20.0), 2)).clicks, 2)

    def test_release_without_a_position_happens_where_the_cursor_is(self):
        e = self.send(Release(None, 1), cursor=(640.0, 480.0))
        self.assertEqual((e.type, e.pos), (Quartz.kCGEventLeftMouseUp, (640.0, 480.0)))

    def test_scroll_is_vertical_and_in_pixels(self):
        e = self.send(Scroll(-37))
        self.assertEqual((e.type, e.scroll), (Quartz.kCGEventScrollWheel, -37))


class DisplayAndPermission(unittest.TestCase):
    def test_display_is_read_from_the_primary_display_bounds(self):
        bounds = types.SimpleNamespace(origin=types.SimpleNamespace(x=5.0, y=7.0),
                                       size=types.SimpleNamespace(width=1440.0, height=900.0))
        with mock.patch.object(Quartz, "CGDisplayBounds", lambda display: bounds):
            self.assertEqual(tuple(output.QuartzMouseOutput().display), (5.0, 7.0, 1440.0, 900.0))

    def test_permission_granted(self):
        with mock.patch.object(Quartz, "CGPreflightPostEventAccess", lambda: True), \
                mock.patch.object(Quartz, "CGRequestPostEventAccess") as request:
            self.assertTrue(output.ensure_event_access())
        request.assert_not_called()

    def test_permission_missing_asks_macos_to_prompt_and_reports_it(self):
        with mock.patch.object(Quartz, "CGPreflightPostEventAccess", lambda: False), \
                mock.patch.object(Quartz, "CGRequestPostEventAccess") as request:
            self.assertFalse(output.ensure_event_access())
        request.assert_called_once_with()


class Boundary(unittest.TestCase):
    def sources(self):
        files = [Path(ROOT) / "gesture_v0.py", *sorted((Path(ROOT) / "gesture_control").glob("*.py"))]
        return {f.name: f.read_text().replace("QuartzMouseOutput", "") for f in files}

    def test_only_the_output_module_and_the_shortcut_listener_use_quartz(self):
        self.assertEqual([name for name, text in self.sources().items() if "Quartz" in text], ["hotkey.py", "output.py"])

    def test_only_the_output_module_creates_or_posts_events(self):
        for name, text in self.sources().items():
            if name != "output.py":
                for forbidden in ("CGEventPost", "CGEventCreate"):
                    self.assertNotIn(forbidden, text, name)


if __name__ == "__main__":
    unittest.main()
