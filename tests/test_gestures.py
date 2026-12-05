"""Which pose counts as which gesture, and when, as V0 implements it."""

import unittest

from v0_harness import CLICK, LOOSE, OPEN, SCROLL, config, hand, live, script

from gesture_control import gestures
from gesture_control.perception import INDEX_TIP, MIDDLE_TIP


def states(*steps):
    run = live(script(*steps))
    return run.states[run.offset:]


class BaselineTuning(unittest.TestCase):
    """The starting values in docs/v1/V0_BASELINE.md. Changing one needs a measured reason."""

    def test_values(self):
        expected = {
            "ACTIVE_REGION": (0.075, 0.075, 0.80, 0.72),
            "SMOOTH_MIN_CUTOFF": 2.5,
            "SMOOTH_BETA": 20.0,
            "PINCH_ENTER": 0.22,
            "PINCH_EXIT": 0.27,
            "MIDDLE_CLEAR": 0.55,
            "SCROLL_ENTER": 0.30,
            "SCROLL_EXIT": 0.45,
            "SCROLL_GRACE_S": 0.25,
            "SCROLL_OPEN": 0.75,
            "POINTER_FREEZE": 0.40,
            "POINTER_FINGER_LAG": 0.15,
            "POINTER_LANDMARK": 8,
            "POINTER_BASE": 5,
            "GESTURE_FRAMES": 2,
            "HAND_GONE_S": 0.5,
            "HAND_SETTLE_S": 0.5,
            "DRAG_GRACE_S": 0.25,
            "PINCH_OPEN": 0.50,
            "DRAG_START_S": 0.35,
            "DRAG_START_DISTANCE": 0.03,
            "CLICK_LOOKBACK_S": 0.12,
            "DOUBLE_PINCH_S": 0.5,
            "DOUBLE_PINCH_RADIUS": 0.12,
            "SCROLL_GAIN": 2280,
        }
        self.assertEqual({k: getattr(config, k) for k in expected}, expected)
        self.assertEqual(config.CAMERAS[config.DEFAULT_CAMERA][2][:2], (640, 480))


class HandComingIntoView(unittest.TestCase):
    """A hand that has just appeared can read as pinched. It has to settle before a gesture starts."""

    AWAY = (20, None)  # 0.67 s: longer than HAND_GONE_S

    def test_a_pinch_reading_on_entry_starts_nothing(self):
        for pose in (SCROLL, CLICK):
            got = states((10, hand(**OPEN)), self.AWAY, (6, hand(**pose)), (10, hand(**OPEN)))
            self.assertEqual(set(got), {"open"}, pose)

    def test_a_pinch_still_held_after_the_settle_time_does_start(self):
        got = states((10, hand(**OPEN)), self.AWAY, (30, hand(**SCROLL)))
        first = got.index("SCROLL") - 30  # frames after the hand came back
        # 15 frames at 30 FPS are 0.5 s in view, then the second confirming frame. This read 17 in
        # V1, where the scripted clock's float rounding left frame 15 at 0.49999999999997 s. Time
        # is whole nanoseconds since V2, so the frame that is 0.5 s in counts (docs/V2_NOTES.md).
        self.assertEqual(first, 16)

    def test_a_short_flicker_of_the_hand_does_not_restart_the_settle_time(self):
        flicker = (12, None)  # 0.40 s: tracking lost, the hand never left
        got = states((10, hand(**OPEN)), flicker, (6, hand(**CLICK)))
        self.assertEqual(got[22:], ["open", "PINCHED", "PINCHED", "PINCHED", "PINCHED", "PINCHED"])

    def test_a_hand_in_view_from_the_start_needs_no_settle_time(self):
        self.assertEqual(states((3, hand(**CLICK)))[1:], ["PINCHED", "PINCHED"])


class PinchMeasurement(unittest.TestCase):
    def test_ratio_is_fingertip_gap_over_hand_size_in_pixels(self):
        lm = [type("P", (), dict(x=x, y=y)) for x, y, _ in hand(index=0.5, middle=0.8)]
        self.assertAlmostEqual(gestures.pinch_ratio(lm, 640, 480, INDEX_TIP), 0.5, places=6)
        self.assertAlmostEqual(gestures.pinch_ratio(lm, 640, 480, MIDDLE_TIP), 0.8, places=6)

    def test_ratio_does_not_change_with_hand_size_in_the_frame(self):
        near = [type("P", (), dict(x=x, y=y)) for x, y, _ in hand(index=0.3)]
        far = [type("P", (), dict(x=0.5 + (p.x - 0.5) / 2, y=0.5 + (p.y - 0.5) / 2)) for p in near]
        self.assertAlmostEqual(gestures.pinch_ratio(near, 640, 480, INDEX_TIP),
                               gestures.pinch_ratio(far, 640, 480, INDEX_TIP), places=6)


class ClickPinch(unittest.TestCase):
    def test_starts_below_the_enter_ratio(self):
        self.assertIn("PINCHED", states((5, hand(**OPEN)), (5, hand(index=0.21))))

    def test_does_not_start_above_the_enter_ratio(self):
        self.assertEqual(set(states((5, hand(**OPEN)), (20, hand(index=0.23)))), {"open"})

    def test_one_frame_is_not_enough(self):
        self.assertEqual(set(states((5, hand(**OPEN)), (1, hand(**CLICK)), (5, hand(**OPEN)))), {"open"})

    def test_counts_on_the_second_consecutive_frame(self):
        s = states((5, hand(**OPEN)), (3, hand(**CLICK)))
        self.assertEqual(s[5:], ["open", "PINCHED", "PINCHED"])

    def test_interrupted_frames_do_not_add_up(self):
        s = states((5, hand(**OPEN)), (1, hand(**CLICK)), (1, hand(**OPEN)), (1, hand(**CLICK)), (3, hand(**OPEN)))
        self.assertEqual(set(s), {"open"})

    def test_stays_pinched_between_the_enter_and_release_ratios(self):
        s = states((5, hand(**OPEN)), (3, hand(**CLICK)), (10, hand(index=0.26)))
        self.assertEqual(s[-1], "PINCHED")

    def test_releases_above_the_release_ratio_at_once(self):
        s = states((5, hand(**OPEN)), (3, hand(**CLICK)), (2, hand(index=0.28)))
        self.assertEqual(s[-2:], ["open", "open"])

    def test_needs_the_middle_finger_clear_of_the_thumb(self):
        blocked = states((5, hand(**OPEN)), (20, hand(index=0.10, middle=0.50)))
        self.assertEqual(set(blocked), {"open"})  # neither a click nor (0.50 > 0.30) a scroll
        allowed = states((5, hand(**OPEN)), (5, hand(index=0.10, middle=0.60)))
        self.assertIn("PINCHED", allowed)

    def test_middle_finger_coming_in_later_does_not_end_a_click_pinch(self):
        s = states((5, hand(**OPEN)), (3, hand(**CLICK)), (5, hand(index=0.10, middle=0.15)))
        self.assertEqual(s[-1], "PINCHED")


class ScrollPinch(unittest.TestCase):
    def test_starts_below_the_enter_ratio(self):
        self.assertIn("SCROLL", states((5, hand(**OPEN)), (5, hand(middle=0.29))))

    def test_does_not_start_above_the_enter_ratio(self):
        self.assertEqual(set(states((5, hand(**OPEN)), (20, hand(middle=0.31)))), {"open"})

    def test_counts_on_the_second_consecutive_frame(self):
        s = states((5, hand(**OPEN)), (3, hand(**SCROLL)))
        self.assertEqual(s[5:], ["open", "SCROLL", "SCROLL"])

    def test_wins_over_the_index_finger_when_both_are_near_the_thumb(self):
        s = states((5, hand(**OPEN)), (10, hand(index=0.10, middle=0.15)))
        self.assertEqual(set(s), {"open", "SCROLL"})

    def test_index_pinch_during_a_scroll_does_not_click(self):
        s = states((5, hand(**OPEN)), (5, hand(**SCROLL)), (10, hand(index=0.10, middle=0.15)))
        self.assertNotIn("PINCHED", s)

    def test_stays_on_between_the_enter_and_release_ratios(self):
        s = states((5, hand(**OPEN)), (3, hand(**SCROLL)), (30, hand(middle=0.44)))
        self.assertEqual(s[-1], "SCROLL")

    def test_survives_a_slightly_open_reading_shorter_than_the_grace_period(self):
        # 7 frames = 0.233 s of the pinch reading slightly open, then closed again.
        s = states((5, hand(**OPEN)), (3, hand(**SCROLL)), (7, hand(**LOOSE)), (5, hand(**SCROLL)))
        self.assertEqual(set(s[6:]), {"SCROLL"})

    def test_ends_once_a_slightly_open_reading_outlasts_the_grace_period(self):
        s = states((5, hand(**OPEN)), (3, hand(**SCROLL)), (9, hand(**LOOSE)))
        self.assertEqual(s[8:15], ["SCROLL"] * 7)  # frames 1-7 of the opening: still inside 0.25 s
        self.assertEqual(s[15:], ["open", "open"])  # frame 8 onward: 0.267 s, over

    def test_plainly_open_fingers_end_it_on_the_second_frame_without_waiting(self):
        s = states((5, hand(**OPEN)), (3, hand(**SCROLL)), (3, hand(**OPEN)))
        self.assertEqual(s[8:], ["SCROLL", "open", "open"])

    def test_one_plainly_open_frame_is_not_enough(self):
        s = states((5, hand(**OPEN)), (3, hand(**SCROLL)), (1, hand(**OPEN)), (3, hand(**SCROLL)),
                   (1, hand(**OPEN)), (1, hand(**LOOSE)), (1, hand(**OPEN)), (3, hand(**SCROLL)))
        self.assertEqual(set(s[6:]), {"SCROLL"})

    def test_plainly_open_is_measured_against_the_open_ratio(self):
        below = states((5, hand(**OPEN)), (3, hand(**SCROLL)), (7, hand(middle=0.74)))
        self.assertEqual(below[-1], "SCROLL")  # still only "slightly open": waits out the grace period
        above = states((5, hand(**OPEN)), (3, hand(**SCROLL)), (2, hand(middle=0.76)))
        self.assertEqual(above[-1], "open")

    def test_release_is_measured_against_the_release_ratio_not_the_enter_ratio(self):
        s = states((5, hand(**OPEN)), (3, hand(**SCROLL)), (20, hand(middle=0.46)))
        self.assertEqual(s[-1], "open")


if __name__ == "__main__":
    unittest.main()
