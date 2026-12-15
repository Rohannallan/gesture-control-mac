"""The printed board: two bent lenses measured, the Kreo placed, and the workshop's points put right by them."""

import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from gesture_control import calibrate, lens
from gesture_control.config import BOARD_CHECKS, BOARD_PAIRS, BOARD_VIEWS
from gesture_control.perception import HandDetection
from gesture_control.signals import Landmark

SIZE = (640, 480)
CORNERS = calibrate.board().getChessboardCorners().astype(float)
# Made-up lenses: one a little off centre, one wide and plainly bent.
TRUE = {"mac": lens.Lens(np.array(((610.0, 0, 330), (0, 612.0, 236), (0, 0, 1))), np.array((0.05, -0.1, 0.001, 0, 0))),
        "kreo": lens.Lens(np.array(((480.0, 0, 312), (0, 478.0, 251), (0, 0, 1))), np.array((-0.28, 0.08, 0, 0.001, 0)))}
TURN = Rotation.from_euler("yx", (-75, 12), degrees=True)  # from the Mac's camera to a Kreo at the side
SHIFT = np.array((0, 0, 60.0)) - TURN.apply((0, 0, 50.0))


def in_picture(name, points):
    """Points in cm from the Mac's camera, not mirrored, in the pixels of one of the two."""
    if name == "kreo":
        points = TURN.apply(points) + SHIFT
    nowhere = np.zeros(3)
    return cv2.projectPoints(np.asarray(points, float), nowhere, nowhere, TRUE[name].matrix, TRUE[name].bend)[0][:, 0]


def views(noise, count):
    """The board held in both pictures `count` times, its corners read to a tenth of a pixel."""
    found = []
    while len(found) < count:
        tilt = Rotation.from_euler("yxz", noise.uniform((10, -25, -40), (65, 25, 40)), degrees=True)
        at = tilt.apply(CORNERS - CORNERS.mean(axis=0)) + noise.uniform((-9, -7, 42), (9, 7, 62))
        both = {name: in_picture(name, at) + noise.normal(0, 0.1, (len(CORNERS), 2)) for name in TRUE}
        if all((pixels > 0).all() and (pixels < SIZE).all() for pixels in both.values()):
            found.append({name: dict(enumerate(pixels)) for name, pixels in both.items()})
    return found


class Calibrating(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.views = calibrate.Views()
        for view in views(np.random.default_rng(5), 80):
            cls.views.add(view)
            cls.views.add(view)  # still: the same at the next look
        cls.lenses, cls.rig, cls.words = cls.views.solve(SIZE)

    def test_enough_different_views_are_kept_and_no_more_lens_views_than_needed(self):
        self.assertIsNone(self.views.wanted())
        self.assertEqual([len(kept) for kept in self.views.alone.values()], [BOARD_VIEWS] * 2)

    def test_a_point_seen_by_both_is_found_to_a_few_millimetres(self):
        hand = np.random.default_rng(6).uniform((-12, -9, 38), (12, 9, 62), (21, 3))
        read = {}
        for name in TRUE:  # as the hand model gives them: mirrored, in shares of the picture
            marks = tuple(Landmark(1 - x / SIZE[0], y / SIZE[1], 0.0) for x, y in in_picture(name, hand))
            reading = 0.0, (HandDetection(marks, marks, "Right", 0.9),), *SIZE
            (_, (put_right,), *_) = self.lenses[name].straight(reading, lens.FOCALS[name])
            read[name] = np.array([((p.x - 0.5) * SIZE[0] / SIZE[1], p.y - 0.5) for p in put_right.image_landmarks])
        off = np.linalg.norm(self.rig.points(read["mac"], read["kreo"]) - hand * (-1, 1, 1), axis=1)
        self.assertLess(np.median(off), 0.5)  # cm; the board's own views do not reach the pictures' corners here
        self.assertLess(off.max(), 1.0)

    def test_it_says_how_far_off_the_two_are_together(self):
        pairs = [(view["mac"], view["kreo"]) for view in views(np.random.default_rng(7), 5)]
        self.assertLess(calibrate.off_mm(pairs, self.lenses, self.rig)[1], 2.0)
        self.assertIn("both cameras together", self.words)

    def test_a_board_bent_out_of_shape_or_mixed_up_views_are_refused(self):
        mixed = calibrate.Views(self.lenses)
        found = views(np.random.default_rng(8), BOARD_PAIRS + BOARD_CHECKS)
        mixed.pairs = [(a["mac"], b["kreo"]) for a, b in zip(found, found[1:] + found[:1])]
        self.assertIsNone(mixed.solve(SIZE)[1])

    def test_a_moving_board_is_not_kept(self):
        moving = calibrate.Views()
        for view in views(np.random.default_rng(9), 5):
            moving.add(view)
        self.assertEqual((moving.alone, moving.pairs), ({"mac": [], "kreo": []}, []))

    def test_lenses_are_kept_for_next_time(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "lenses.json"
            self.assertIsNone(lens.load(path))
            lens.save(self.lenses, path)
            np.testing.assert_allclose(lens.load(path)["kreo"].bend, self.lenses["kreo"].bend)


class TheBoard(unittest.TestCase):
    def test_it_is_read_in_a_small_tilted_picture(self):
        drawn = cv2.copyMakeBorder(calibrate.board().generateImage((1620, 1080)), 80, 80, 80, 80, cv2.BORDER_CONSTANT,
                                   value=255)
        corners = np.float32(((0, 0), (1780, 0), (1780, 1240), (0, 1240)))
        seen = np.float32(((200, 140), (430, 110), (430, 370), (200, 330)))  # turned about 45 degrees away
        picture = cv2.warpPerspective(drawn, cv2.getPerspectiveTransform(corners, seen), SIZE, flags=cv2.INTER_AREA,
                                      borderValue=120)
        detector = cv2.aruco.CharucoDetector(calibrate.board())
        self.assertGreaterEqual(len(calibrate.find(detector, cv2.cvtColor(picture, cv2.COLOR_GRAY2BGR))), 12)
        self.assertEqual(calibrate.find(detector, np.full((480, 640, 3), 120, np.uint8)), {})

    def test_the_page_is_a_pdf(self):
        with tempfile.TemporaryDirectory() as folder:
            calibrate.write_page(Path(folder) / "page.pdf")
            self.assertTrue((Path(folder) / "page.pdf").read_bytes().startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
