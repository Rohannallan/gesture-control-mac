"""His swipe: what is one, and the things his recordings held that are not."""

import unittest

import numpy as np

from gesture_control.perception import HandDetection
from gesture_control.signals import Landmark
from gesture_control.swipe import Swipes

DT = 1 / 30


def hand(x, y=0.1, label="Left", straight=True):
    """A hand whose palm is at (x, y) picture heights from the middle."""
    at = Landmark(0.5 + x * 480 / 640, 0.5 + y, 0.0)
    shape = [Landmark(0.0, 0.0, 0.0)] * 21
    for tip, joint in ((8, 6), (12, 10), (16, 14), (20, 18)):
        shape[joint], shape[tip] = Landmark(0.0, 0.1, 0.0), Landmark(0.0, 0.14 if straight else 0.08, 0.0)
    return HandDetection((at,) * 21, tuple(shape), label, 0.9)


def sweep(start, end, seconds, **how):
    """One hand going across, after resting half a second."""
    steps = max(round(seconds / DT), 1)
    return [(hand(start, **how),)] * 15 + [(hand(x, **how),) for x in np.linspace(start, end, steps + 1)]


class ASwipe(unittest.TestCase):
    def setUp(self):
        self.swipes, self.t = Swipes(), 0.0

    def see(self, pictures, free=True):
        found = []
        for hands in pictures:
            self.t += DT
            found.append(self.swipes.step(self.t, hands, 640, 480, free))
        return [way for way in found if way]

    def test_each_hand_sweeps_inwards(self):
        self.assertEqual(self.see(sweep(0.35, -0.35, 0.25)), ["left"])
        self.see([()] * 45)
        self.assertEqual(self.see(sweep(-0.35, 0.35, 0.25, label="Right")), ["right"])

    def test_down_is_one_though_the_hand_is_lost_on_the_way_and_up_is_not(self):
        down = [(hand(0, y),) for y in (-0.2,) * 15 + (-0.1, 0.1, 0.3, 0.38)]
        down[-3:-1] = [()] * 2
        self.assertEqual(self.see(down), ["down"])
        self.see([()] * 45)
        self.assertEqual(self.see(down[::-1]), [])

    def test_one_hand_found_twice_is_one(self):
        pictures = sweep(0.35, -0.35, 0.25)
        pictures[-3] = (*pictures[-3], *pictures[-3])
        self.assertEqual(self.see(pictures), ["left"])

    def test_the_way_back_is_not_one(self):
        self.assertEqual(self.see(sweep(0.35, -0.35, 0.25) + sweep(-0.35, 0.35, 0.25)), ["left"])

    def test_it_survives_the_pictures_a_fast_hand_blurs_in(self):
        pictures = sweep(0.35, -0.35, 0.2)
        pictures[-5:-1] = [()] * 4
        self.assertEqual(self.see(pictures), ["left"])

    def test_a_blurred_hand_called_the_other_one_does_not_end_it(self):
        pictures = sweep(0.35, -0.35, 0.25)
        pictures[-4] = (hand(-0.1, label="Right", straight=False),)
        self.assertEqual(self.see(pictures), ["left"])

    def test_what_is_not_one(self):
        for why, pictures in {
                "slow": sweep(0.35, -0.35, 1.0), "short": sweep(0.15, -0.15, 0.15),
                "a closed hand": sweep(0.35, -0.35, 0.25, straight=False),
                "down at the desk": sweep(0.35, -0.35, 0.25, y=0.4),
                "two hands taken for one another": sweep(0.35, -0.35, DT) + [(hand(-0.35),)] * 10,
                "two hands": [(*one, hand(0.0)) for one in sweep(0.35, -0.35, 0.25)],
                "gone for a while": [(hand(0.35),)] * 5 + [()] * 12 + [(hand(-0.35),)] * 5}.items():
            self.assertEqual(self.see(pictures), [], why)
            self.see([()] * 45)

    def test_none_while_something_is_held(self):
        self.assertEqual(self.see(sweep(0.35, -0.35, 0.25), free=False), [])


if __name__ == "__main__":
    unittest.main()
