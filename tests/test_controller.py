"""The interaction controller on its own: facts and positions in, plain commands out.

No camera, no MediaPipe, no Quartz and no harness: nothing here can move the real mouse.
"""

import unittest
from pathlib import Path

import numpy as np

from v0_harness import DT, ROOT, config

from gesture_control.gestures import GestureFacts
from gesture_control.interaction import Drag, InteractionController, Move, Press, Release, Scroll
from gesture_control.mapping import Display, to_screen

DISPLAY = Display(0.0, 0.0, 1000.0, 800.0)
OPEN = GestureFacts(1.0, 1.2, False, False, False, True)
PINCH = GestureFacts(0.1, 1.2, True, False, False, False)
SCROLLING = GestureFacts(1.0, 0.15, False, True, True, False)
SCROLL_KEPT = GestureFacts(1.0, 0.6, False, True, False, False)  # still active, but not seen closed
GONE = GestureFacts(float("nan"), float("nan"), False, False, False, False)
GONE_SCROLLING = GestureFacts(1.0, 0.15, False, True, False, False)
GONE_DRAGGING = GestureFacts(0.1, 1.2, True, False, False, False)  # hand lost, drag kept alive
A = np.array([0.4, 0.6])


def at(p):
    return to_screen(p, DISPLAY)


class Session:
    """Drives a controller frame by frame and keeps everything it returned."""

    def __init__(self, *, control=True, drag=False):
        self.c, self.t, self.commands, self.restarts = InteractionController(DISPLAY), 10.0, [], []
        self.c.control, self.c.drag = control, drag

    def frames(self, count, facts, pos=A):
        for _ in range(count):
            self.t += DT
            if any(facts is lost for lost in (GONE, GONE_SCROLLING, GONE_DRAGGING)):
                out, restart = self.c.hand_lost(facts), False
            else:
                out, restart = self.c.update(facts, np.asarray(pos, float), self.t)
            self.last = out
            self.commands += out
            self.restarts.append(restart)
        return self

    def kinds(self, commands=None):
        return [type(c).__name__ for c in (self.commands if commands is None else commands)]


class Controller(unittest.TestCase):
    def test_nothing_is_produced_while_control_is_off(self):
        s = Session(control=False).frames(5, OPEN).frames(5, PINCH).frames(5, OPEN).frames(5, SCROLLING, A + [0, 0.1])
        self.assertEqual(s.commands, [])

    def test_open_hand_gives_one_move_per_frame_to_the_pointer_position(self):
        s = Session().frames(3, OPEN)
        self.assertEqual(s.commands, [Move(at(A))] * 3)

    def test_click(self):
        s = Session().frames(5, OPEN).frames(1, PINCH)
        self.assertEqual(s.last, [Move(at(A)), Press(at(A), 1), Release(at(A), 1), Move(at(A))])
        self.assertEqual(s.frames(4, PINCH).frames(3, OPEN).kinds().count("Press"), 1)

    def test_double_click_reuses_the_first_position(self):
        s = Session().frames(5, OPEN).frames(3, PINCH).frames(5, OPEN, A + 0.03).frames(1, PINCH, A + 0.03)
        self.assertEqual(s.last[:3], [Move(at(A)), Press(at(A), 2), Release(at(A), 2)])

    def test_drag_presses_drags_and_releases_once(self):
        s = Session(drag=True).frames(5, OPEN).frames(1, PINCH)
        self.assertEqual(s.last, [Move(at(A)), Press(at(A), 1), Drag(at(A), 1)])
        s.frames(3, PINCH, A + [0.2, 0.0])
        self.assertEqual(s.last, [Drag(at(A + [0.2, 0.0]), 1)])
        s.frames(1, OPEN, A + [0.2, 0.0])
        self.assertEqual(s.last, [Release(at(A + [0.2, 0.0]), 1), Move(at(A + [0.2, 0.0]))])
        self.assertEqual(s.kinds().count("Release"), 1)

    def test_losing_the_hand_mid_drag_releases_where_the_cursor_is(self):
        s = Session(drag=True).frames(5, OPEN).frames(3, PINCH).frames(1, GONE)
        self.assertEqual(s.last, [Release(None, 1)])
        self.assertEqual(s.frames(5, GONE).last, [])

    def test_hand_lost_during_a_kept_drag_keeps_the_button_down(self):
        s = Session(drag=True).frames(5, OPEN).frames(3, PINCH).frames(4, GONE_DRAGGING)
        self.assertEqual(s.last, [])
        self.assertTrue(s.c.holding)
        s.frames(1, PINCH, A + [0.2, 0.0])
        self.assertEqual(s.last, [Drag(at(A + [0.2, 0.0]), 1)])  # same drag, picked up where the hand is now
        self.assertEqual(s.frames(1, GONE).last, [Release(None, 1)])
        self.assertFalse(s.c.holding)

    def test_a_held_button_becomes_a_drag_by_moving_or_by_lasting(self):
        s = Session(drag=True).frames(5, OPEN).frames(2, PINCH)
        self.assertEqual((s.c.holding, s.c.dragging), (True, False))  # just pressed: still only a click
        s.frames(1, PINCH, A + [0.02, 0.0])
        self.assertFalse(s.c.dragging)  # 2% of the screen is not yet a drag
        s.frames(1, PINCH, A + [0.04, 0.0])
        self.assertTrue(s.c.dragging)
        still = Session(drag=True).frames(5, OPEN).frames(10, PINCH)
        self.assertFalse(still.c.dragging)  # 0.30 s
        self.assertTrue(still.frames(2, PINCH).c.dragging)  # 0.37 s
        self.assertFalse(still.frames(1, OPEN).c.dragging)  # released

    def test_toggles_mid_drag_release_and_flip_their_setting(self):
        for name, attr in (("toggle_control", "control"), ("toggle_clicking", "clicking"), ("toggle_drag", "drag")):
            s = Session(drag=True).frames(5, OPEN).frames(3, PINCH)
            before = getattr(s.c, attr)
            self.assertEqual(getattr(s.c, name)(), [Release(None, 1)], name)
            self.assertEqual(getattr(s.c, attr), not before, name)

    def test_toggles_with_nothing_held_produce_no_commands(self):
        c = InteractionController(DISPLAY)
        self.assertEqual(c.toggle_control() + c.toggle_clicking() + c.toggle_drag(), [])
        self.assertEqual((c.control, c.clicking, c.drag), (True, False, True))

    def test_shutdown_releases_once_and_is_safe_to_repeat(self):
        s = Session(drag=True).frames(5, OPEN).frames(3, PINCH)
        self.assertEqual(s.c.shutdown(), [Release(None, 1)])
        self.assertEqual(s.c.shutdown(), [])

    def test_scroll_follows_vertical_travel_and_holds_the_cursor(self):
        s = Session().frames(5, OPEN).frames(2, SCROLLING).frames(10, SCROLLING, A + [0.0, 0.1])
        scrolls = [c for c in s.commands if isinstance(c, Scroll)]
        # 0.1 of the screen height x the gain; whole pixels only, so the last fraction is still carried.
        self.assertAlmostEqual(sum(c.pixels for c in scrolls), 0.1 * config.SCROLL_GAIN, delta=1)
        self.assertEqual(s.last, [Move(at(A))])  # cursor still where the scroll began

    def test_scroll_kept_alive_but_not_seen_closed_scrolls_nothing(self):
        s = Session().frames(5, OPEN).frames(2, SCROLLING).frames(5, SCROLL_KEPT, A + [0.0, 0.1])
        self.assertEqual([c for c in s.commands if isinstance(c, Scroll)], [])

    def test_hand_lost_during_a_kept_scroll_changes_nothing(self):
        s = Session().frames(5, OPEN).frames(2, SCROLLING).frames(3, GONE_SCROLLING)
        self.assertEqual(s.last, [])
        s.frames(1, SCROLLING, A + [0.0, 0.1])
        self.assertEqual(s.kinds(s.last), ["Scroll", "Move"])  # same scroll, travel during the gap counted
        self.assertAlmostEqual(s.last[0].pixels, 0.1 * config.SCROLL_GAIN, delta=1)
        self.assertEqual(s.last[1], Move(at(A)))

    def test_smoothing_restart_is_requested_exactly_when_a_hold_ends(self):
        s = Session().frames(3, OPEN).frames(3, PINCH).frames(2, OPEN).frames(3, SCROLLING).frames(2, OPEN)
        self.assertEqual([i for i, r in enumerate(s.restarts) if r], [6, 11])

    def test_smoothing_restart_is_requested_even_with_control_off(self):
        s = Session(control=False).frames(3, OPEN).frames(3, PINCH).frames(1, OPEN)
        self.assertTrue(s.restarts[-1])

    def test_commands_cannot_be_modified(self):
        with self.assertRaises(Exception):
            Move((1.0, 2.0)).pos = (3.0, 4.0)


class Boundary(unittest.TestCase):
    def test_interaction_code_never_touches_macos_the_camera_or_the_hand_model(self):
        source = (Path(ROOT) / "gesture_control" / "interaction.py").read_text()
        for forbidden in ("Quartz", "cv2", "mediapipe"):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
