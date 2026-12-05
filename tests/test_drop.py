"""A sudden drop with the face hidden (RW01), measured in the person's own shoulder-widths."""

import unittest
from types import SimpleNamespace

from gesture_control.config import DROP_WIDTHS
from gesture_control.drop import DropWatcher, shoulders
from gesture_control.signals import BodyJoint, Landmark


def _raw(y, width=0.35, *, seen=True, camera=(640, 480)):
    """Shoulders `width` of the frame apart, their middle at `y`."""
    joints = (BodyJoint("left_shoulder", Landmark(0.5 + width / 2, y, 0.0) if seen else None),
              BodyJoint("right_shoulder", Landmark(0.5 - width / 2, y, 0.0)))
    return SimpleNamespace(body=SimpleNamespace(valid=True, joints=joints),
                           camera=SimpleNamespace(width=camera[0], height=camera[1]))


def _run(watcher, steps, start=0.0, fps=30):
    """steps: (seconds, shoulder y or None for unseen, face visible). Returns down per frame."""
    now, downs = start, []
    for seconds, y, face in steps:
        for _ in range(round(seconds * fps)):
            raw = _raw(y) if y is not None else _raw(0.5, seen=False)
            downs.append(watcher.update(now, raw, face))
            now += 1 / fps
    return downs


class Drop(unittest.TestCase):
    def test_a_sudden_fall_with_the_face_hidden_is_down_until_the_face_returns(self):
        watcher = DropWatcher()
        downs = _run(watcher, [(3, 0.6, True), (0.5, 0.8, False), (60, 0.8, False)])
        self.assertTrue(downs[-1])
        self.assertTrue(_run(watcher, [(0.2, 0.6, True)])[-1] is False)

    def test_a_slow_settle_is_not_a_drop(self):  # a nap: low before the face goes
        watcher = DropWatcher()
        steps = [(3, 0.6, True)] + [(0.5, 0.6 + 0.02 * n, True) for n in range(10)] + [(30, 0.82, False)]
        self.assertFalse(any(_run(watcher, steps)))

    def test_a_small_drop_is_not_a_drop(self):
        watcher = DropWatcher()
        # 0.06 of the frame is about 0.23 shoulder-widths here: below DROP_WIDTHS.
        self.assertLess(0.06 * 480 / (0.35 * 640), DROP_WIDTHS)
        self.assertFalse(any(_run(watcher, [(3, 0.6, True), (30, 0.66, False)])))

    def test_the_same_fall_far_from_the_camera_is_still_a_drop(self):  # owner, 5 December 2026
        near, far = DropWatcher(), DropWatcher()
        self.assertTrue(_run(near, [(3, 0.6, True), (10, 0.8, False)])[-1])
        # Twice as far: shoulders half as wide, and the fall half as long in the picture.
        steps = [(3, 0.55, True), (10, 0.65, False)]
        now, downs = 0.0, []
        for seconds, y, face in steps:
            for _ in range(round(seconds * 30)):
                downs.append(far.update(now, _raw(y, width=0.175), face))
                now += 1 / 30
        self.assertTrue(downs[-1])

    def test_sitting_back_up_ends_it_and_unseen_shoulders_change_nothing(self):
        watcher = DropWatcher()
        self.assertTrue(_run(watcher, [(3, 0.6, True), (5, 0.8, False)])[-1])
        self.assertTrue(_run(watcher, [(2, None, False)], start=8)[-1])  # unknown is not up
        self.assertFalse(_run(watcher, [(0.5, 0.61, False)], start=10)[-1])

    def test_leaving_without_a_face_seen_first_is_not_a_drop(self):
        self.assertFalse(any(_run(DropWatcher(), [(10, 0.8, False)])))

    def test_shoulders_are_measured_in_camera_pixels(self):
        y, width = shoulders(_raw(0.5, width=0.25))
        self.assertAlmostEqual(y, 240.0)
        self.assertAlmostEqual(width, 160.0)


if __name__ == "__main__":
    unittest.main()
