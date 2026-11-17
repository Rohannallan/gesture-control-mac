"""The tracking, mapping and gesture modules on their own, without the V0 loop around them."""

import dataclasses
import math
import unittest
from pathlib import Path

import numpy as np

from v0_harness import CLICK, DT, LOOSE, OPEN, ROOT, SCROLL, hand

from gesture_control import gestures, mapping, tracking
from gesture_control.perception import INDEX_TIP
from gesture_control.signals import Landmark

W, H = 640, 480


def points(**pose):
    return [Landmark(*p) for p in hand(**pose)]


class Recognizer(unittest.TestCase):
    def feed(self, *steps, held=False):
        """steps: (count, pose-dict or None). Returns the facts for every frame.

        held: treat every click pinch as a drag, as the pipeline does once the button is down.
        """
        recognizer, out, t, pinched = gestures.GestureRecognizer(), [], 50.0, False
        for count, pose in steps:
            for _ in range(count):
                hold = held and pinched
                facts = recognizer.hand_lost(t, hold) if pose is None else recognizer.update(points(**pose), W, H, t, hold)
                pinched = facts.pinched
                out.append(facts)
                t += DT
        return out

    def test_a_held_pinch_survives_a_slightly_open_reading_for_the_grace_period_only(self):
        loose = dict(index=0.40, middle=1.2)
        facts = self.feed((2, OPEN), (3, CLICK), (9, loose), held=True)
        self.assertEqual([f.pinched for f in facts[5:]], [True] * 7 + [False] * 2)
        self.assertFalse(self.feed((2, OPEN), (3, CLICK), (1, loose))[-1].pinched)  # not held: ends at once

    def test_a_held_pinch_ends_on_the_second_frame_of_plainly_open_fingers(self):
        self.assertEqual([f.pinched for f in self.feed((2, OPEN), (3, CLICK), (3, OPEN), held=True)[5:]],
                         [True, False, False])
        below = self.feed((2, OPEN), (3, CLICK), (5, dict(index=0.49, middle=1.2)), held=True)
        self.assertTrue(below[-1].pinched)  # 0.49 is not "plainly open": still inside the grace period

    def test_a_held_pinch_survives_losing_the_hand_for_the_grace_period_only(self):
        facts = self.feed((2, OPEN), (3, CLICK), (9, None), held=True)
        self.assertEqual([f.pinched for f in facts[5:]], [True] * 7 + [False] * 2)

    def test_the_fingertip_never_steers_during_a_pinch_even_when_it_reads_open(self):
        facts = self.feed((2, OPEN), (3, CLICK), (2, dict(index=0.45, middle=1.2)), held=True)
        self.assertTrue(facts[-1].pinched)
        self.assertFalse(facts[-1].fingertip_steers)

    def test_facts_report_both_ratios(self):
        facts = self.feed((1, dict(index=0.5, middle=0.8)))[0]
        self.assertAlmostEqual(facts.index_ratio, 0.5, places=6)
        self.assertAlmostEqual(facts.middle_ratio, 0.8, places=6)

    def test_facts_cannot_be_modified(self):
        facts = self.feed((1, OPEN))[0]
        with self.assertRaises(dataclasses.FrozenInstanceError):
            facts.pinched = True

    def test_fingertip_steers_only_while_both_ratios_are_above_the_freeze_ratio(self):
        self.assertTrue(self.feed((1, dict(index=0.41, middle=0.41)))[0].fingertip_steers)
        self.assertFalse(self.feed((1, dict(index=0.39, middle=1.2)))[0].fingertip_steers)
        self.assertFalse(self.feed((1, dict(index=1.0, middle=0.39)))[0].fingertip_steers)

    def test_click_pinch_becomes_active_on_the_second_frame(self):
        self.assertEqual([f.pinched for f in self.feed((2, OPEN), (3, CLICK))], [False, False, False, True, True])

    def test_only_one_gesture_is_ever_active(self):
        facts = self.feed((2, OPEN), (4, CLICK), (4, dict(index=0.1, middle=0.15)), (3, OPEN), (4, SCROLL), (4, CLICK))
        self.assertFalse(any(f.pinched and f.scrolling for f in facts))

    def test_scroll_is_live_only_on_frames_where_the_pinch_is_seen_closed(self):
        facts = self.feed((2, OPEN), (3, SCROLL), (4, LOOSE), (2, SCROLL))
        self.assertEqual([f.scrolling for f in facts[3:]], [True] * 8)
        self.assertEqual([f.scroll_live for f in facts[3:]], [True, True, False, False, False, False, True, True])

    def test_plainly_open_frames_split_by_a_lost_hand_do_not_count_as_consecutive(self):
        facts = self.feed((2, OPEN), (3, SCROLL), (1, OPEN), (1, None), (1, OPEN))
        self.assertTrue(facts[-1].scrolling)
        self.assertFalse(self.feed((2, OPEN), (3, SCROLL), (2, OPEN))[-1].scrolling)

    def test_losing_the_hand_ends_a_click_pinch_at_once(self):
        facts = self.feed((2, OPEN), (3, CLICK), (1, None))
        self.assertTrue(facts[-2].pinched)
        self.assertFalse(facts[-1].pinched)
        self.assertTrue(math.isnan(facts[-1].index_ratio))

    def test_losing_the_hand_keeps_a_scroll_for_the_grace_period_only(self):
        facts = self.feed((2, OPEN), (3, SCROLL), (9, None))
        gone = facts[5:]
        self.assertEqual([f.scrolling for f in gone], [True] * 7 + [False] * 2)
        self.assertFalse(any(f.scroll_live or f.fingertip_steers for f in gone))

    BOTH = dict(index=0.10, middle=0.15)  # scrolling with the index finger resting on the thumb too
    INDEX_STILL_DOWN = dict(index=0.10, middle=1.2)  # the middle finger has lifted; the index has not

    def test_an_index_finger_left_on_the_thumb_when_a_scroll_ends_is_not_a_click(self):
        facts = self.feed((2, OPEN), (5, self.BOTH), (10, self.INDEX_STILL_DOWN))
        self.assertTrue(facts[6].scrolling)
        self.assertFalse(any(f.pinched for f in facts))
        self.assertFalse(facts[-1].scrolling)

    def test_once_the_index_finger_has_opened_it_can_click_again_at_once(self):
        facts = self.feed((2, OPEN), (5, self.BOTH), (4, self.INDEX_STILL_DOWN), (1, OPEN), (3, CLICK))
        self.assertEqual([f.pinched for f in facts[-4:]], [False, False, True, True])  # the usual two frames

    def test_a_scroll_that_ends_with_the_index_finger_open_delays_nothing(self):
        after_scroll = self.feed((2, OPEN), (5, SCROLL), (2, OPEN), (3, CLICK))
        fresh = self.feed((2, OPEN), (3, CLICK))
        self.assertEqual([f.pinched for f in after_scroll[-3:]], [f.pinched for f in fresh[-3:]])

    def test_a_scroll_ended_by_losing_the_hand_also_needs_the_index_finger_to_open(self):
        facts = self.feed((2, OPEN), (5, self.BOTH), (9, None), (6, self.INDEX_STILL_DOWN), (1, OPEN), (3, CLICK))
        self.assertFalse(any(f.pinched for f in facts[:-2]))
        self.assertTrue(facts[-1].pinched)

    def test_an_index_reading_between_the_two_thresholds_does_not_count_as_open(self):
        nearly = dict(index=0.25, middle=1.2)  # above the click threshold, below the release one
        facts = self.feed((2, OPEN), (5, self.BOTH), (3, nearly), (4, self.INDEX_STILL_DOWN))
        self.assertFalse(any(f.pinched for f in facts))

    def test_a_pinch_has_to_be_confirmed_again_after_the_hand_was_lost(self):
        facts = self.feed((2, OPEN), (1, CLICK), (1, None), (1, CLICK))
        self.assertFalse(facts[-1].pinched)  # one frame before the loss does not carry over


class Tracker(unittest.TestCase):
    def where(self, landmarks):
        tip = landmarks[INDEX_TIP]
        return mapping.to_region(tip.x, tip.y)

    def test_first_position_is_the_fingertip(self):
        pose = points(at=(0.3, 0.7), **OPEN)
        np.testing.assert_allclose(tracking.PointerTracker().update(pose, True, 10.0), self.where(pose))

    def test_fingertip_movement_is_ignored_while_the_fingertip_does_not_steer(self):
        tracker, still = tracking.PointerTracker(), points(at=(0.5, 0.6), **OPEN)
        curled = points(at=(0.5, 0.6), curl=(0, 40), **OPEN)
        tracker.update(still, True, 10.0)
        for i in range(1, 20):
            out = tracker.update(curled, False, 10.0 + i * DT)
        np.testing.assert_allclose(out, self.where(still), atol=1e-9)

    def test_fingertip_movement_is_followed_while_it_steers(self):
        tracker, still = tracking.PointerTracker(), points(at=(0.5, 0.6), **OPEN)
        curled = points(at=(0.5, 0.6), curl=(0, 40), **OPEN)
        tracker.update(still, True, 10.0)
        for i in range(1, 120):
            out = tracker.update(curled, True, 10.0 + i * DT)
        np.testing.assert_allclose(out, self.where(curled), atol=1e-3)

    def test_restart_smoothing_takes_the_next_position_as_is_but_keeps_the_fingertip_offset(self):
        tracker = tracking.PointerTracker()
        a, b = points(at=(0.2, 0.6), **OPEN), points(at=(0.8, 0.6), **OPEN)
        tracker.update(a, True, 10.0)
        tracker.restart_smoothing()
        np.testing.assert_allclose(tracker.update(b, False, 10.0 + DT), self.where(b), atol=1e-9)

    def test_reset_forgets_the_fingertip_offset_too(self):
        tracker = tracking.PointerTracker()
        tracker.update(points(at=(0.5, 0.6), **OPEN), True, 10.0)
        tracker.reset()
        curled = points(at=(0.5, 0.6), curl=(0, 40), **OPEN)
        np.testing.assert_allclose(tracker.update(curled, False, 10.5), self.where(curled), atol=1e-9)


class Mapping(unittest.TestCase):
    display = mapping.Display(100.0, 50.0, 1000.0, 800.0)

    def test_to_screen_adds_the_display_origin_and_stays_one_point_inside(self):
        self.assertEqual(mapping.to_screen((0.0, 0.0), self.display), (100.0, 50.0))
        self.assertEqual(mapping.to_screen((1.0, 1.0), self.display), (1099.0, 849.0))

    def test_to_screen_clamps(self):
        self.assertEqual(mapping.to_screen((-1.0, 2.0), self.display), (100.0, 849.0))


class Boundaries(unittest.TestCase):
    def source(self, name):
        return (Path(ROOT) / "gesture_control" / f"{name}.py").read_text()

    def test_gesture_tracking_and_mapping_code_never_touches_macos_or_the_camera(self):
        for name in ("gestures", "tracking", "mapping"):
            for forbidden in ("Quartz", "cv2", "mediapipe"):
                self.assertNotIn(forbidden, self.source(name), (name, forbidden))

    def test_the_region_transform_is_written_in_one_place(self):
        files = [Path(ROOT) / "gesture_v0.py", *sorted((Path(ROOT) / "gesture_control").glob("*.py"))]
        owners = [f.name for f in files if "(r - l)" in f.read_text()]
        self.assertEqual(owners, ["mapping.py"])

    def test_v0_no_longer_carries_its_own_copy_of_the_extracted_logic(self):
        v0 = (Path(ROOT) / "gesture_control" / "app.py").read_text()
        for gone in ("class OneEuro", "def pinch_ratio", "def to_region", "PINCH_ENTER", "POINTER_FREEZE"):
            self.assertNotIn(gone, v0)


if __name__ == "__main__":
    unittest.main()
