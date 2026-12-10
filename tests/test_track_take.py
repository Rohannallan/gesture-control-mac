"""The take processor: a crowd camera reads each tracked body now and then, a room camera every frame."""

import unittest

import numpy as np

from emergency.people import Detection
from emergency.track_take import ahead, people_now
from emergency.tracker import Tracker
from gesture_control.config import PEOPLE_CROWD_POINTS_EVERY_S

STEP = 1 / 30


class FakeFinder:
    def __init__(self, crowd):
        self.crowd, self.bodies_read = crowd, 0

    def boxes(self, frame):
        return [((100, 100, 200, 400), 0.9)]

    def read_bodies(self, frame, detections):
        self.bodies_read += len(detections)
        return [Detection(d.box, d.score, np.zeros((17, 2)), np.ones(17)) for d in detections]

    def find(self, frame):
        return self.read_bodies(frame, [Detection(box, score) for box, score in self.boxes(frame)])


def frames(finder, count):
    tracker, read_at = Tracker(crowd=finder.crowd), {}
    return [people_now(finder, tracker, None, i * STEP, read_at) for i in range(count)]


class BodyReadings(unittest.TestCase):
    def test_a_room_camera_reads_every_body_every_frame(self):
        finder = FakeFinder(crowd=False)
        seen = frames(finder, 30)
        self.assertEqual(finder.bodies_read, 30)
        self.assertTrue(all(d.points is not None for frame in seen for d in frame.values()))

    def test_a_crowd_camera_reads_a_tracked_body_now_and_then_and_says_so(self):
        finder = FakeFinder(crowd=True)
        seen = [d for frame in frames(finder, 90) for d in frame.values()]
        expected = 3 * 1 / PEOPLE_CROWD_POINTS_EVERY_S  # three seconds
        self.assertLessEqual(abs(finder.bodies_read - expected), 2)
        self.assertEqual(sum(d.points is not None for d in seen), finder.bodies_read)
        self.assertTrue(any(d.points is None for d in seen))  # not read is None, never a copy


class MovingFinder(FakeFinder):
    """Two people walking toward each other, so the tracker has work to do; counts its looks."""

    def __init__(self):
        super().__init__(crowd=True)
        self.looked = []

    def boxes(self, frame):
        self.looked.append(frame)
        x = 10 * frame
        return [((100 + x, 100, 200 + x, 400), 0.9), ((900 - x, 100, 1000 - x, 400), 0.8)]


class ProductionLine(unittest.TestCase):
    def test_the_finder_looks_once_at_each_frame_in_order(self):
        finder = MovingFinder()
        items = [(i, i, i) for i in range(20)]
        got = list(ahead(finder, items))
        self.assertEqual([item for item, _ in got], items)
        self.assertEqual(finder.looked, list(range(20)))
        self.assertEqual([boxes for _, boxes in got], [MovingFinder().boxes(i) for i in range(20)])

    def test_tracks_are_the_same_with_the_finder_ahead(self):
        alone, line = MovingFinder(), MovingFinder()
        tracker, read_at = Tracker(crowd=True), {}
        one = [people_now(alone, tracker, i, i * STEP, read_at) for i in range(60)]
        tracker, read_at = Tracker(crowd=True), {}
        two = [people_now(line, tracker, i, i * STEP, read_at, boxes)
               for (i, _, _), boxes in ahead(line, [(i, i, i) for i in range(60)])]
        self.assertEqual([{n: d.box for n, d in f.items()} for f in one], [{n: d.box for n, d in f.items()} for f in two])
        self.assertEqual(len(line.looked), 60)  # given boxes: the finder is not asked again

    def test_nothing_to_read_yields_nothing(self):
        self.assertEqual(list(ahead(MovingFinder(), [])), [])


if __name__ == "__main__":
    unittest.main()
