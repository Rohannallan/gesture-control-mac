"""The head moves the eye: where the head is, and what the eye does with it."""

import unittest

import numpy as np

from gesture_control.config import (
    HEAD_MAX_AGE_S, MAC_FOCAL, WORKSHOP_EYE_CM, WORKSHOP_EYE_LIMITS_CM, WORKSHOP_HEAD_GAIN, WORKSHOP_HEAD_SAMPLES,
)
from gesture_control.signals import HeadObservation, Landmark
from gesture_control.viewpoint import STRAIGHT, Viewpoint, head_place

AHEAD = np.array((4.0, -3, 50))


class TheHead(unittest.TestCase):
    def test_its_place_is_its_distance_along_the_line_to_the_nose(self):
        matrix = np.eye(4)
        matrix[2, 3] = -57.0  # what the face model says, for the lens it takes for granted
        nose = Landmark(0.6, 0.4, 0.0)
        place = head_place(HeadObservation(0, (nose,) * 5, tuple(matrix.ravel()), True), 640, 480)
        self.assertAlmostEqual(place[2], 50, delta=0.1)
        np.testing.assert_allclose(place[:2] / place[2] * MAC_FOCAL, (0.1 * 4 / 3, -0.1))

    def test_no_face_no_place(self):
        self.assertIsNone(head_place(None, 640, 480))
        self.assertIsNone(head_place(HeadObservation(0, None, None, False), 640, 480))


class TheEye(unittest.TestCase):
    def setUp(self):
        self.view, self.now = Viewpoint(), 0.0

    def look(self, place, seconds=1.0):
        for _ in range(round(seconds * 15)):
            self.now += 1 / 15
            self.view.see(None if place is None else np.asarray(place, float), self.now)
            eye = self.view.eye(self.now)
        return eye

    def test_where_the_head_first_is_is_straight_in_front(self):
        np.testing.assert_allclose(self.look(AHEAD, 2), STRAIGHT, atol=1e-6)

    def test_it_goes_with_the_head_sideways_up_and_nearer(self):
        self.look(AHEAD)
        eye = self.look(AHEAD + (10, -5, -10))
        moved = 10 * WORKSHOP_HEAD_GAIN, 5 * WORKSHOP_HEAD_GAIN, WORKSHOP_EYE_CM * 0.8
        np.testing.assert_allclose(eye, moved, atol=0.01)

    def test_it_never_jumps_and_never_goes_through_the_glass(self):
        self.look(AHEAD)
        before = self.view.eye(self.now)
        self.view.see(AHEAD + (200, 0, -45), self.now + 0.01)
        self.assertLess(np.linalg.norm(self.view.eye(self.now + 0.01) - before), 10)
        least, most = WORKSHOP_EYE_LIMITS_CM
        eye = self.look(AHEAD + (200, 0, -45))
        np.testing.assert_allclose(eye, (most[0], 0, least[2]), atol=0.01)

    def test_a_lost_head_is_waited_for_and_then_it_drifts_home(self):
        self.look(AHEAD)
        there = self.look(AHEAD + (10, 0, 0))
        np.testing.assert_allclose(self.look(None, HEAD_MAX_AGE_S * 0.8), there, atol=0.01)
        np.testing.assert_allclose(self.look(None, 6), STRAIGHT, atol=0.05)

    def test_switched_off_it_goes_home_and_on_again_the_middle_is_taken_afresh(self):
        self.look(AHEAD)
        self.look(AHEAD + (10, 0, 0))
        self.view.on = False
        np.testing.assert_allclose(self.look(AHEAD + (10, 0, 0), 6), STRAIGHT, atol=0.05)
        self.view.on = True
        self.view.centre()
        np.testing.assert_allclose(self.look(AHEAD + (10, 0, 0), 2), STRAIGHT, atol=0.05)

    def test_one_picture_counts_once(self):
        for _ in range(2 * WORKSHOP_HEAD_SAMPLES):
            self.view.see(AHEAD, 1.0)
        self.assertIsNone(self.view._ahead)


if __name__ == "__main__":
    unittest.main()
