"""Activity over time (F5, unproven): unseen seconds are unavailable, never still."""

import unittest
from types import SimpleNamespace

from gesture_control.activity import ActivityWatcher, describe
from gesture_control.signals import BodyJoint, BodyObservation, Landmark


def _raw(stamp, x=0.5, seen=True):
    joints = (BodyJoint("left_shoulder", Landmark(x + 0.15, 0.6, 0.0, 0.9, 0.9) if seen else None),
              BodyJoint("right_shoulder", Landmark(x - 0.15, 0.6, 0.0, 0.9, 0.9) if seen else None))
    return SimpleNamespace(body=BodyObservation(stamp, joints, seen), camera=SimpleNamespace(width=640, height=480))


def _run(watcher, start, seconds, move=False, seen=True):
    """Feed body readings at 15 a second; `move` slides the shoulders a shoulder-width a second."""
    for step in range(int(seconds * 15)):
        now = start + step / 15
        x = 0.5 + (0.3 * ((step // 15) % 2) * (now % 1) if move else 0.0)
        watcher.update(now, _raw(int(now * 1e9), x, seen))
    return start + seconds


class Activity(unittest.TestCase):
    def test_still_counts_up_and_moving_resets_it(self):
        watcher = ActivityWatcher()
        end = _run(watcher, 0.0, 20)
        end = _run(watcher, end, 4, move=True)
        end = _run(watcher, end, 30.5)
        reading = watcher.reading()
        self.assertAlmostEqual(reading.still_for_s, 30, delta=1)
        self.assertGreater(reading.moving_last_minute, 0.0)
        self.assertLess(reading.moving_last_minute, 0.1)

    def test_an_unseen_stretch_makes_still_unavailable_not_longer(self):
        watcher = ActivityWatcher()
        end = _run(watcher, 0.0, 10)
        end = _run(watcher, end, 10, seen=False)
        end = _run(watcher, end, 5.5)
        self.assertIsNone(watcher.reading().still_for_s)
        self.assertIn("still: unavailable", describe(watcher.reading()))

    def test_nothing_seen_at_all_is_unavailable(self):
        watcher = ActivityWatcher()
        _run(watcher, 0.0, 5.5, seen=False)
        reading = watcher.reading()
        self.assertEqual((reading.still_for_s, reading.moving_last_minute), (None, None))
        self.assertIn("(unproven)", describe(reading))

    def test_jitter_of_overlapping_shoulders_is_still(self):
        """From the side or slumped, the shoulders overlap: 2 px of jitter is not movement."""
        watcher = ActivityWatcher()
        for step in range(int(30.5 * 15)):
            now = step / 15
            wobble = (2 if step % 2 else -2) / 640
            joints = (BodyJoint("left_shoulder", Landmark(0.51 + wobble, 0.6, 0.0, 0.9, 0.9)),
                      BodyJoint("right_shoulder", Landmark(0.49 + wobble, 0.6, 0.0, 0.9, 0.9)),
                      BodyJoint("nose", Landmark(0.5, 0.3, 0.0, 0.9, 0.9)))
            raw = SimpleNamespace(body=BodyObservation(int(now * 1e9), joints, True),
                                  camera=SimpleNamespace(width=640, height=480))
            watcher.update(now, raw)
        reading = watcher.reading()
        self.assertEqual(reading.moving_last_minute, 0.0)
        self.assertAlmostEqual(reading.still_for_s, 30, delta=1)

    def test_a_few_readings_a_second_are_unseen_not_moving(self):
        watcher = ActivityWatcher()
        for second in range(30):
            for offset, x in ((0.0, 0.3), (0.5, 0.7)):  # two jumping guesses a second
                now = second + offset
                watcher.update(now, _raw(int(now * 1e9), x))
        watcher.update(30.0, _raw(int(30e9), 0.5, seen=False))
        reading = watcher.reading()
        self.assertEqual((reading.still_for_s, reading.moving_last_minute), (None, None))
        self.assertIn("last minute mostly unseen", describe(reading))


if __name__ == "__main__":
    unittest.main()
