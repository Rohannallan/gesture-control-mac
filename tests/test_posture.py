"""Named postures (medical B3): one written definition each, named only once held."""

import unittest

from gesture_control.config import POSTURE_HOLD_S
from gesture_control.posture import (
    HEAD_LOW, LEANING_LEFT, LEANING_RIGHT, OUT_OF_VIEW, SITTING, UP, PostureWatcher, classify,
)
from gesture_control.signals import BodyDerivedSignals


def _body(rise=0.61, offset=-0.02, span=0.52, mid_y=0.66, hips=False, shoulders=True):
    return BodyDerivedSignals(0, 0, head_rise_widths=rise, head_offset_widths=offset, shoulder_span=span,
                              shoulder_mid_y=mid_y, hips_visible=hips, shoulders_visible=shoulders)


class Definitions(unittest.TestCase):  # values are the owner's medians, P01 to P09
    def test_each_posture(self):
        self.assertEqual(classify(True, _body()), SITTING)  # P01
        self.assertEqual(classify(True, _body(span=0.40, mid_y=0.85)), SITTING)  # P02 slouched: still sitting
        self.assertEqual(classify(True, _body(rise=0.22, offset=-0.05)), HEAD_LOW)  # P03
        self.assertEqual(classify(True, _body(rise=0.16, span=0.45, mid_y=0.83, hips=True)), HEAD_LOW)  # P04
        self.assertEqual(classify(True, _body(offset=-0.21)), LEANING_LEFT)  # P06
        self.assertEqual(classify(True, _body(offset=0.24, rise=0.42)), LEANING_RIGHT)  # P07
        self.assertEqual(classify(True, _body(span=0.21, mid_y=0.55, hips=True)), UP)  # P08
        self.assertEqual(classify(True, _body(span=0.21, mid_y=0.19, hips=True)), UP)  # P09

    def test_sitting_back_from_the_camera_is_not_standing(self):  # P12, 11 to 16 s
        self.assertEqual(classify(True, _body(span=0.29, mid_y=0.67, hips=True)), SITTING)

    def test_nobody_seen_is_out_of_view_and_no_reading_is_no_posture(self):
        self.assertEqual(classify(True, None), OUT_OF_VIEW)
        self.assertEqual(classify(True, _body(shoulders=False)), OUT_OF_VIEW)
        self.assertIsNone(classify(False, None))  # the body model did not run: unknown, not out of view

    def test_a_missing_measurement_names_nothing_it_needs(self):
        self.assertEqual(classify(True, _body(rise=None, offset=None)), SITTING)
        self.assertEqual(classify(True, _body(span=0.21, mid_y=None, hips=True)), SITTING)


class Holding(unittest.TestCase):
    def test_named_only_once_held_and_one_odd_reading_changes_nothing(self):
        watcher = PostureWatcher()
        self.assertIsNone(watcher.update(0.0, True, _body()))
        self.assertEqual(watcher.update(POSTURE_HOLD_S, True, _body()), SITTING)
        watcher.update(POSTURE_HOLD_S + 0.1, True, _body(offset=-0.3))  # one reading leaning
        self.assertEqual(watcher.update(POSTURE_HOLD_S + 0.2, True, _body()), SITTING)
        start = POSTURE_HOLD_S + 1.0
        watcher.update(start, True, _body(rise=0.2))
        self.assertEqual(watcher.update(start + POSTURE_HOLD_S / 2, True, _body(rise=0.2)), SITTING)
        self.assertEqual(watcher.update(start + POSTURE_HOLD_S, True, _body(rise=0.2)), HEAD_LOW)

    def test_no_reading_keeps_the_last_posture_and_reset_forgets_it(self):
        watcher = PostureWatcher()
        watcher.update(0.0, True, None)
        watcher.update(POSTURE_HOLD_S, True, None)
        self.assertEqual(watcher.update(5.0, False, None), OUT_OF_VIEW)
        watcher.reset()
        self.assertIsNone(watcher.posture)


if __name__ == "__main__":
    unittest.main()
