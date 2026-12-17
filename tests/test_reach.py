import unittest

import numpy as np

from gesture_control.config import REACH_LIMITS_CM, WORKSHOP_REACH, WORKSHOP_REST_CM
from gesture_control.manipulate import Hand, in_scene
from gesture_control.reach import Reach

DT = 1 / 90


class OneHand(unittest.TestCase):
    def setUp(self):
        self.reach, self.t, self.hand = Reach(), 0.0, np.zeros(3)
        self.shown = self.go((0, 0), 0.2)

    def go(self, by, seconds, as_is=()):
        steps = round(seconds / DT)
        for _ in range(steps):
            self.t += DT
            self.hand = self.hand + np.array((*by, 0.0)) / steps
            self.shown = self.reach.step(self.t, {"Right": Hand(self.hand, None, True)}, as_is)["Right"].point
        return self.shown

    def test_a_quick_hand_crosses_the_screen_and_a_slow_one_goes_as_it_moves(self):
        self.assertGreater(self.go((8, 0), 0.4)[0], 20)
        before = self.go((0, 0), 0.5)
        np.testing.assert_allclose(self.go((2, 1), 1.0) - before, (2, 1, 0), atol=0.05)

    def test_it_stays_on_the_screen_and_turns_back_at_once(self):
        self.go((40, 0), 1.0)
        self.assertEqual(self.shown[0], REACH_LIMITS_CM[1][0])
        self.go((-3, 0), 0.2)
        self.assertLess(self.shown[0], REACH_LIMITS_CM[1][0] - 3)

    def test_there_and_back_brings_the_hand_nearer_to_where_it_came_up(self):
        self.go((8, 0), 0.4)
        self.go((0, 0), 0.5)
        self.go((-8, 0), 0.4)
        self.assertGreater(self.shown[0], 1.0)  # the screen is not back yet, the hand is: so it ends on the near side

    def test_a_trembling_hand_does_not_wander(self):
        random = np.random.default_rng(1)
        for _ in range(900):
            self.t += DT
            at = random.normal(0, 0.08, 3) * (1, 1, 0)
            shown = self.reach.step(self.t, {"Right": Hand(at, None, True)})["Right"].point
        self.assertLess(np.linalg.norm(shown - at), 1.0)

    def test_a_hand_the_camera_finds_elsewhere_goes_no_further_than_that(self):
        self.go((3, 0), 0.2)
        before = self.shown
        np.testing.assert_allclose(self.go((6, 0), DT) - before, (6, 0, 0), atol=1e-6)

    def test_how_far_away_the_hand_seems_does_not_move_it(self):
        """One camera reads distance badly. The same direction, nearer and further, is the same place."""
        self.go((6, 4), 0.5)
        before, way = self.shown, self.hand
        for out in np.r_[np.linspace(0, 8, 20), np.linspace(8, -8, 40)]:
            self.t += DT
            at = way / WORKSHOP_REACH * (1, -1, 1) + WORKSHOP_REST_CM
            at = at * (at[2] + out) / at[2]
            self.shown = self.reach.step(self.t, {"Right": Hand(in_scene(at), None, True)})["Right"].point
        np.testing.assert_allclose(self.shown, before, atol=1e-6)

    def test_the_whole_board_goes_as_the_hand_does(self):
        np.testing.assert_allclose(self.go((15, 0), 0.6, as_is={"Right"}), (15, 0, 0), atol=0.1)


if __name__ == "__main__":
    unittest.main()
