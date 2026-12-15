"""The macOS boundary: how each input command becomes a Quartz event."""

import types
import re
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


class MovementForGames(unittest.TestCase):
    """Each move and drag says how far the cursor moved, which is all a game that locks the cursor reads."""

    def run_commands(self, commands):
        posted = []
        bounds = types.SimpleNamespace(origin=types.SimpleNamespace(x=0.0, y=0.0),
                                       size=types.SimpleNamespace(width=1000.0, height=800.0))
        with mock.patch.object(Quartz, "CGEventPost", lambda tap, event: posted.append(event)), \
                mock.patch.object(Quartz, "CGDisplayBounds", lambda display: bounds):
            out = output.QuartzMouseOutput()
            for command in commands:
                out.send(command)
        return [(Quartz.CGEventGetIntegerValueField(e, Quartz.kCGMouseEventDeltaX),
                 Quartz.CGEventGetIntegerValueField(e, Quartz.kCGMouseEventDeltaY)) for e in posted]

    def test_each_move_carries_how_far_it_went(self):
        got = self.run_commands([Move((100.0, 100.0)), Move((130.0, 90.0)), Move((125.0, 150.0))])
        self.assertEqual(got, [(0, 0), (30, -10), (-5, 60)])  # the first has nothing to measure from

    def test_drags_carry_it_too_measured_across_moves_and_drags_alike(self):
        got = self.run_commands([Move((100.0, 100.0)), Press((100.0, 100.0), 1), Drag((110.0, 100.0), 1),
                                 Drag((110.0, 125.0), 1), Release((110.0, 125.0), 1), Move((100.0, 125.0))])
        self.assertEqual(got, [(0, 0), (0, 0), (10, 0), (0, 25), (0, 0), (-10, 0)])

    def test_movement_under_a_point_adds_up_instead_of_being_lost(self):
        moves = [Move((100.0 + 0.3 * i, 200.0 - 0.3 * i)) for i in range(31)]  # 9 points in steps of 0.3
        got = self.run_commands(moves)
        self.assertEqual((sum(dx for dx, _ in got), sum(dy for _, dy in got)), (9, -9))
        self.assertTrue(all(abs(dx) <= 1 for dx, _ in got))

    def test_the_total_always_matches_where_the_cursor_went(self):
        path = [(500.0, 400.0), (512.7, 398.2), (530.1, 401.9), (529.6, 420.4), (480.05, 433.33)]
        got = self.run_commands([Move(p) for p in path])
        self.assertEqual((sum(dx for dx, _ in got), sum(dy for _, dy in got)), (round(480.05 - 500.0), round(433.33 - 400.0)))

    def test_where_the_cursor_goes_is_unchanged(self):
        e = Posting.send(Posting(), Move((200.0, 300.0)))
        self.assertEqual(e.pos, (200.0, 300.0))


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

    def test_only_the_listed_modules_use_quartz(self):
        # capture.py reads camera pixels through CoreVideo, which PyObjC ships inside Quartz.
        # mac_read.py lists the windows on screen, to find the one Ruby was asked to read.
        self.assertEqual([name for name, text in self.sources().items() if "Quartz" in text],
                         ["capture.py", "hotkey.py", "mac_read.py", "output.py"])

    def test_capture_uses_quartz_for_pixel_buffers_only(self):
        used = set(re.findall(r"Quartz\.(\w+)", self.sources()["capture.py"]))
        self.assertTrue(used)
        self.assertEqual({name for name in used if not name.startswith(("CVPixelBuffer", "kCV"))}, set())

    def test_reading_the_mac_uses_quartz_for_the_window_list_only(self):
        used = set(re.findall(r"Quartz\.(\w+)", self.sources()["mac_read.py"]))
        self.assertTrue(used)
        self.assertEqual({name for name in used if not name.startswith(("CGWindowList", "kCGWindowList", "kCGNullWindowID"))}, set())

    def test_only_the_output_module_creates_or_posts_events(self):
        for name, text in self.sources().items():
            if name != "output.py":
                for forbidden in ("CGEventPost", "CGEventCreate"):
                    self.assertNotIn(forbidden, text, name)


if __name__ == "__main__":
    unittest.main()
