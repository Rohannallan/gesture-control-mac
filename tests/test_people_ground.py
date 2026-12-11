"""A crowd camera's two finders: the crowd finder's boxes kept, the ground finder's people lying added
now and then (P7b, 11 December 2026)."""

import unittest
import unittest.mock

import numpy as np

from emergency.people import PeopleFinder, _grid, with_ground
from gesture_control.config import PEOPLE_CROWD_SIZE, PEOPLE_GROUND_SAME_IOU

EVERY = 3

STANDING = ((100, 100, 200, 400), 0.9)
FAINT_LYING = ((300, 350, 600, 450), 0.35)


class Merge(unittest.TestCase):
    def test_the_crowd_boxes_are_kept_as_they_are(self):
        merged = with_ground([STANDING, FAINT_LYING], [((302, 352, 598, 452), 0.8)])
        self.assertEqual([box for box, _ in merged], [STANDING[0], FAINT_LYING[0]])

    def test_a_ground_box_on_a_crowd_box_only_raises_its_score(self):
        merged = dict(with_ground([STANDING, FAINT_LYING], [((302, 352, 598, 452), 0.8)]))
        self.assertEqual(merged[FAINT_LYING[0]], 0.8)
        self.assertEqual(merged[STANDING[0]], 0.9)

    def test_a_ground_box_never_lowers_a_score(self):
        merged = dict(with_ground([STANDING], [((100, 100, 200, 400), 0.4)]))
        self.assertEqual(merged[STANDING[0]], 0.9)

    def test_a_person_only_the_ground_finder_sees_is_added(self):
        lying = ((700, 400, 1000, 480), 0.7)
        self.assertIn(lying, with_ground([STANDING], [lying]))

    def test_overlap_under_the_line_is_another_person(self):
        box = (100, 100, 200, 400)
        shifted = (170, 100, 270, 400)  # IoU 30/170, under the line
        self.assertLess(30 / 170, PEOPLE_GROUND_SAME_IOU)
        self.assertEqual(len(with_ground([(box, 0.9)], [(shifted, 0.8)])), 2)


class NowAndThen(unittest.TestCase):
    def finder(self):
        finder = PeopleFinder.__new__(PeopleFinder)
        finder.crowd, finder.reads, finder.ground_runs = True, 0, 0
        finder._cells, finder._strides = _grid(PEOPLE_CROWD_SIZE)
        empty = np.zeros((1, len(finder._cells), 6), np.float32)

        def ground(picture):
            finder.ground_runs += 1
            self.assertEqual(picture.shape, (1, 3, *PEOPLE_CROWD_SIZE))
            self.assertGreater(picture.max(), 1)  # 0 to 255, not normalised
            return empty

        finder._crowd, finder._ground = (lambda picture: empty), ground
        return finder

    def test_the_ground_finder_runs_every_few_reads(self):
        finder = self.finder()
        frame = np.full((720, 1280, 3), 128, np.uint8)
        with unittest.mock.patch("emergency.people.PEOPLE_CROWD_GROUND_EVERY", EVERY):
            for _ in range(4 * EVERY):
                finder.boxes(frame)
        self.assertEqual(finder.ground_runs, 4)

    def test_without_a_ground_finder_only_the_crowd_finder_runs(self):
        finder = self.finder()
        finder._ground = None
        for _ in range(9):
            finder.boxes(np.full((720, 1280, 3), 128, np.uint8))
        self.assertEqual(finder.reads, 9)


if __name__ == "__main__":
    unittest.main()
