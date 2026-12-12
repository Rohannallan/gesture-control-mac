"""A room's people and points from RTMO in one look (P7b, 12 December 2026)."""

import unittest
import unittest.mock

import numpy as np

from emergency.people import ROOM_RTMO_SIZE, PeopleFinder
from gesture_control.config import PEOPLE_MIN_SCORE, PEOPLE_ROOM_FINDER


def rtmo_finder(rows):
    """A room finder whose RTMO answers `rows`: [(box in the 640x640 input, score, point offset)]."""
    finder = PeopleFinder.__new__(PeopleFinder)
    finder.crowd, finder.rtmo = False, True
    dets = np.array([[[*box, score] for box, score, _ in rows]], np.float32).reshape(1, len(rows), 5)
    points = np.zeros((1, len(rows), 17, 3), np.float32)
    for i, (box, _, _) in enumerate(rows):
        points[0, i, :, 0] = np.linspace(box[0], box[2], 17)
        points[0, i, :, 1] = np.linspace(box[1], box[3], 17)
        points[0, i, :, 2] = 0.9
    finder.seen = []

    def run(picture):
        finder.seen.append(picture)
        return dets, points
    finder._rtmo = run
    return finder


FRAME = np.full((480, 640, 3), 90, np.uint8)  # 640 wide: the input is the frame, its bottom padded


class RoomFinder(unittest.TestCase):
    def test_rooms_use_the_yolox_finder_until_rtmo_sees_people_lying(self):
        self.assertEqual(PEOPLE_ROOM_FINDER, "yolox")  # F61: RTMO missed a man lying in a gym

    def test_people_with_points_in_the_frames_pixels(self):
        finder = rtmo_finder([((100, 50, 200, 400), 0.9, 0)])
        (person,) = finder.find(np.full((960, 1280, 3), 90, np.uint8))  # half size in the input
        self.assertEqual(person.box, (200.0, 100.0, 400.0, 800.0))
        self.assertAlmostEqual(person.points[0][0], 200.0)
        self.assertAlmostEqual(person.points[-1][1], 800.0)
        self.assertEqual(person.seen(), 17)

    def test_the_input_is_bgr_0_to_255_padded_with_114(self):
        finder = rtmo_finder([((100, 50, 200, 400), 0.9, 0)])
        finder.find(FRAME)
        (picture,) = finder.seen
        self.assertEqual(picture.shape, (1, 3, ROOM_RTMO_SIZE, ROOM_RTMO_SIZE))
        self.assertEqual(picture[0, :, 0, 0].tolist(), [90, 90, 90])
        self.assertEqual(picture[0, :, -1, 0].tolist(), [114, 114, 114])

    def test_a_faint_box_has_no_points(self):
        finder = rtmo_finder([((100, 50, 200, 400), 0.9, 0), ((400, 50, 500, 400), PEOPLE_MIN_SCORE / 2, 0)])
        faint = [person for person in finder.find(FRAME) if person.score < PEOPLE_MIN_SCORE]
        self.assertEqual(len(faint), 1)
        self.assertIsNone(faint[0].points)

    def test_one_person_twice_is_kept_once(self):
        finder = rtmo_finder([((100, 50, 200, 400), 0.9, 0), ((102, 52, 202, 402), 0.8, 0)])
        (person,) = finder.find(FRAME)
        self.assertAlmostEqual(person.score, 0.9, places=5)

    def test_boxes_match_find(self):
        finder = rtmo_finder([((100, 50, 200, 400), 0.9, 0)])
        ((box, score),) = finder.boxes(FRAME)
        self.assertEqual(box, (100.0, 50.0, 200.0, 400.0))
        self.assertAlmostEqual(score, 0.9, places=5)

    def test_a_missing_model_says_how_to_make_it(self):
        with unittest.mock.patch("emergency.people.PEOPLE_ROOM_FINDER", "rtmo"), \
                self.assertRaisesRegex(FileNotFoundError, "rtmo_coco.py"):
            PeopleFinder(models="/nonexistent")

    def test_the_take_records_the_model_used(self):
        with unittest.mock.patch("emergency.people.PEOPLE_ROOM_FINDER", "rtmo"), \
                unittest.mock.patch("emergency.people.Path.exists", return_value=True), \
                unittest.mock.patch("emergency.people.onnxruntime.InferenceSession"):
            finder = PeopleFinder(models="/nonexistent")
        self.assertIn("rtmo-s_coco", finder.finder_model)
        self.assertEqual(finder.finder_model, finder.body_model)


if __name__ == "__main__":
    unittest.main()
