import unittest

import numpy as np

from gesture_control.config import (
    REACH_GAIN, REACH_LIMITS_CM, REACH_MIDDLE_CM, REACH_OFF_CM, WORKSHOP_REACH, WORKSHOP_REST_CM,
)
from gesture_control.manipulate import Hand, in_scene
from gesture_control.reach import Reach

DT = 1 / 90


class OneHand(unittest.TestCase):
    def setUp(self):
        self.reach, self.t, self.hand = Reach(), 0.0, np.zeros(3)
        self.shown = self.go((0, 0), 0.2)

    def go(self, by, seconds):
        steps = round(seconds / DT)
        for _ in range(steps):
            self.t += DT
            self.hand = self.hand + np.array((*by, 0.0)) / steps
            self.shown = self.reach.step(self.t, {"Right": Hand(self.hand, None, True)})["Right"].point
        return self.shown

    def test_a_quick_hand_crosses_the_screen_and_a_slow_one_goes_as_it_moves(self):
        self.assertGreater(self.go((12, 0), 0.5)[0], 20)
        before = self.go((0, 0), 0.5)
        np.testing.assert_allclose(self.go((1, 0.5), 0.5) - before, (1, 0.5, 0), atol=0.1)

    def test_a_place_of_the_hand_is_a_place_on_the_screen_however_it_got_there(self):
        """Each cursor once went further the quicker its hand, and the two ended on each other's side."""
        random = np.random.default_rng(2)
        for _ in range(60):
            to = random.uniform((-14, -10), (14, 7))
            self.go(to - self.hand[:2], random.uniform(0.2, 2.0))
            off = self.shown[:2] - (self.hand[:2] - REACH_MIDDLE_CM) * REACH_GAIN
            self.assertLess(np.linalg.norm(off), REACH_OFF_CM + 0.3)

    def test_two_hands_side_by_side_never_change_sides(self):
        random, at = np.random.default_rng(3), {"Left": np.array((-8.0, 0, 0)), "Right": np.array((8.0, 0, 0))}
        for _ in range(400):
            middle, apart = random.uniform(-6, 6), random.uniform(3.5, 9)
            goal = {"Left": middle - apart, "Right": middle + apart}
            speed = {name: random.uniform(2, 60) * DT for name in at}
            for _ in range(20):
                self.t += DT
                for name in at:
                    at[name] = at[name] + (np.clip(goal[name] - at[name][0], -speed[name], speed[name]), 0, 0)
                shown = self.reach.step(self.t, {name: Hand(point, None, True) for name, point in at.items()})
                if at["Right"][0] - at["Left"][0] > REACH_OFF_CM:
                    self.assertLess(shown["Left"].point[0], shown["Right"].point[0])

    def test_it_stays_on_the_screen_and_turns_back_at_once(self):
        self.go((40, 0), 1.0)
        self.assertEqual(self.shown[0], REACH_LIMITS_CM[1][0])
        self.go((-40, 0), 1.0)
        self.assertLess(abs(self.shown[0]), REACH_OFF_CM + 0.3)

    def test_a_trembling_hand_does_not_wander(self):
        random = np.random.default_rng(1)
        for _ in range(900):
            self.t += DT
            at = random.normal(0, 0.08, 3) * (1, 1, 0)
            shown = self.reach.step(self.t, {"Right": Hand(at, None, True)})["Right"].point
        self.assertLess(np.linalg.norm(shown[:2] - (at[:2] - REACH_MIDDLE_CM) * REACH_GAIN), 1.0)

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


if __name__ == "__main__":
    unittest.main()
