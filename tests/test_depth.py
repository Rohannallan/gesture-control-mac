"""Depth in layers: one camera's reading of a hand, and several made into one by what each is sure of."""

import unittest
from unittest import mock

import numpy as np
from scipy.spatial.transform import Rotation

from gesture_control import depth, depth_view, workshop
from gesture_control.config import DEPTH_ERRORS, KREO_FOCAL, MAC_FOCAL
from gesture_control.hand_rig import Rig
from gesture_control.perception import HandDetection
from gesture_control.signals import Landmark

SIZE = 640, 480
# An open hand in cm about its middle: the wrist, then four points along each finger, a little cupped.
SHAPE = np.array([(0, 8, 0)] + [
    ((finger - 2) * (1.6 + 0.3 * joint), 1 - 2.6 * joint + abs(finger - 2) * 0.8, 0.3 * joint ** 2)
    for finger in range(5) for joint in range(4)], float)
TURN = Rotation.from_euler("y", -65, degrees=True).as_matrix()
KREO = Rig(TURN, np.array((0, 0, 50.0)) - TURN @ (0, 0, 45.0), KREO_FOCAL)


def seen(points, focal, turn=np.eye(3), shift=np.zeros(3), size=1.0):
    """What the hand model would give of `points`: the picture, and the shape, `size` times as large as it is."""
    at = points @ turn.T + shift
    picture = focal * at[:, :2] / at[:, 2:]
    shape = (at - at.mean(axis=0)) / 100 * size
    return HandDetection(tuple(Landmark(0.5 + x * SIZE[1] / SIZE[0], 0.5 + y, 0.0) for x, y in picture),
                         tuple(Landmark(*p) for p in shape), "Right", 0.9)


def layers(points, sizes=(1.0, 1.0)):
    return [depth.layer(seen(points, MAC_FOCAL, size=sizes[0]), *SIZE, MAC_FOCAL, "mac"),
            depth.layer(seen(points, KREO_FOCAL, KREO.turn, KREO.shift, sizes[1]), *SIZE, KREO_FOCAL, "kreo", KREO.turn,
                        KREO.shift)]


class Layers(unittest.TestCase):
    def setUp(self):
        self.hand = SHAPE @ Rotation.from_euler("xy", (20, 30), degrees=True).as_matrix().T + (3, -2, 46)

    def test_each_camera_alone_finds_a_hand_whose_size_is_right(self):
        for one in layers(self.hand):
            np.testing.assert_allclose(one.points, self.hand, atol=1e-3)

    def test_one_camera_errs_along_its_line_of_sight_when_the_size_is_wrong(self):
        mac, _ = layers(self.hand, (1.1, 1.0))
        np.testing.assert_allclose(mac.points / mac.points[:, 2:], self.hand / self.hand[:, 2:], atol=1e-6)
        self.assertAlmostEqual(mac.points[:, 2].mean() / 46, 1.1, delta=0.02)

    def test_together_they_are_nearer_than_either_and_say_they_are_surer(self):
        both = layers(self.hand, (1.1, 0.92))
        made = depth.together(both)
        off = [np.linalg.norm(one.points - self.hand, axis=1).mean() for one in both]
        self.assertLess(np.linalg.norm(made.points - self.hand, axis=1).mean(), 0.35 * min(off))
        self.assertLess(made.error(8), 0.5 * depth.together(both[:1]).error(8))

    def test_one_layer_alone_stays_as_it_is(self):
        mac, _ = layers(self.hand)
        made = depth.together([mac])
        np.testing.assert_allclose(made.points, mac.points, atol=1e-6)
        self.assertIsNone(made.disagree)

    def test_more_cameras_make_it_surer(self):
        mac, kreo = layers(self.hand)
        self.assertLess(depth.together([mac, kreo, kreo]).error(8), depth.together([mac, kreo]).error(8))

    def test_the_stated_errors_are_the_real_ones_and_the_disagreement_is_then_one(self):
        noise, (mac, kreo) = np.random.default_rng(1), layers(self.hand)
        off, disagree = [], []
        for _ in range(400):
            drawn = [depth.Layer(noise.multivariate_normal(one.points.ravel(), one.covariance).reshape(21, 3),
                                 one.covariance, one.distance) for one in (mac, kreo)]
            made = depth.together(drawn)
            off.append(np.sum((made.points[8] - self.hand[8]) ** 2))
            disagree.append(made.disagree)
        self.assertAlmostEqual(np.sqrt(np.mean(off)) / made.error(8), 1, delta=0.1)
        self.assertAlmostEqual(np.mean(disagree), 1, delta=0.05)

    def test_another_hand_taken_for_this_one_shows_as_disagreement(self):
        _, kreo = layers(self.hand + (0, 18, 0))
        self.assertGreater(depth.together([layers(self.hand)[0], kreo]).disagree, 5)

    def test_no_3d_hand_no_layer(self):
        hand = seen(self.hand, MAC_FOCAL)
        self.assertIsNone(depth.layer(HandDetection(hand.image_landmarks, None, "Right", 0.9), *SIZE, MAC_FOCAL, "mac"))

    def test_every_camera_has_its_errors(self):
        self.assertEqual(set(DEPTH_ERRORS), {"mac", "kreo"})


class TheView(unittest.TestCase):
    def test_a_hand_is_matched_by_side_and_drawn_with_one_camera_or_two(self):
        hand = SHAPE + (0, 0, 46)
        mac = 0.0, (seen(hand, MAC_FOCAL),), *SIZE
        kreo = 0.0, (seen(hand, KREO_FOCAL, KREO.turn, KREO.shift),), *SIZE
        blank = np.zeros((480, 640, 3), np.uint8)
        for beside, rig, two in ((kreo, KREO, True), (None, KREO, False), (kreo, None, False)):
            found = depth_view.read(mac, beside, rig)
            self.assertEqual(found[0][1] is not None, two)
            drawn = depth_view.draw(found, {"mac": blank, "kreo": blank if two else None})
            self.assertEqual(drawn.shape[1], 1280)


class InTheWorkshop(unittest.TestCase):
    def test_switched_on_the_hand_is_where_the_layers_say_and_crossed_lines_agree(self):
        hand = SHAPE @ Rotation.from_euler("xy", (20, 30), degrees=True).as_matrix().T + (3, -2, 46)
        readings = [(1.0, (seen(hand, MAC_FOCAL),), *SIZE),
                    (1.0, (seen(hand, KREO_FOCAL, KREO.turn, KREO.shift),), *SIZE)]
        placed = []
        for layered in (False, True):
            hands = workshop.Hands(KREO)
            hands.layered = layered
            with mock.patch.object(workshop, "together", wraps=depth.together) as used:
                placed.append(next(iter(hands.step(*readings).values())))
            self.assertEqual(used.called, layered)
        np.testing.assert_allclose(placed[1].point, placed[0].point, atol=0.5)
        self.assertLess(np.degrees((placed[1].turn * placed[0].turn.inv()).magnitude()), 3)


if __name__ == "__main__":
    unittest.main()
