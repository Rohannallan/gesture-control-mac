"""The workshop: the Kreo placed from a moving hand, hands in 3D, and what they do to the model."""

import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy.spatial.transform import Rotation

from gesture_control import hand_rig, workshop
from gesture_control.config import (
    KREO_FOCAL, MAC_FOCAL, RIG_CHECK_FRAMES, RIG_SLIPPED_LOOKS, RIG_WATCH, WORKSHOP_ARM, WORKSHOP_BOUNDS_CM,
    WORKSHOP_REACH, WORKSHOP_SCALE, WORKSHOP_TURN_SLACK_DEG,
)
from gesture_control.engine_model import engine, feature_edges
from gesture_control.manipulate import HOME, Hand, Pose, Workshop
from gesture_control.signals import Landmark

DT = 1 / 30


def kreo_at(place, facing, focal=KREO_FOCAL):
    """A Kreo at `place` (cm from the Mac's camera) looking at the point `facing`."""
    ahead = np.subtract(facing, place, dtype=float)
    ahead /= np.linalg.norm(ahead)
    down = np.array((0, 1.0, 0)) if abs(ahead[1]) < 0.9 else np.array((0, 0, 1.0))
    right = np.cross(down, ahead)
    right /= np.linalg.norm(right)
    turn = np.array((right, np.cross(ahead, right), ahead))
    return hand_rig.Rig(turn, -turn @ np.asarray(place, float), focal)


def seen(point):
    return np.array(point[:2]) / point[2] * MAC_FOCAL


def kreo_sees(rig, point):
    at = rig.turn @ point + rig.shift
    return rig.focal * at[:2] / at[2]


# An open palm's five points about its centre, in cm, as the Mac's camera sees one held up to it.
PALM = np.array(((0, 6.0, 0), (3.0, -2.5, 0), (1.0, -3.0, -0.5), (-1.0, -2.5, 0), (-3.0, 2.0, 0.5)))


def palm_at(middle, turn=None):
    points = PALM - PALM.mean(axis=0)
    return np.asarray(middle, float) + (points if turn is None else turn.apply(points))


def both_see(rig, points):
    return np.array([seen(p) for p in points]), np.array([kreo_sees(rig, p) for p in points])


def wave(n=300):
    t = np.arange(n) * DT
    return np.column_stack((10 * np.sin(1.3 * t), 5 * np.sin(2.1 * t), 42 + 12 * np.sin(1.9 * t)))


def take(rig, places, noise, turning=20):
    """What `fit` is given of a hand moved about: the two pictures, with the hand model's own errors."""
    samples = []
    for i, p in enumerate(places):
        mac, kreo = both_see(rig, palm_at(p, about("xyz", (turning * math.sin(i / 9), turning * math.sin(i / 7), 0))))
        samples.append((mac + noise.normal(0, 0.002, mac.shape), p[2] + noise.normal(0, 1.0),
                        kreo + noise.normal(0, 0.002, kreo.shape),
                        Rotation.from_rotvec(noise.normal(0, 0.2, 3)) * Rotation.from_matrix(rig.turn)))
    return samples


class PlacingTheKreo(unittest.TestCase):
    def test_it_is_found_beside_or_above_from_a_moving_hand(self):
        noise = np.random.default_rng(1)
        for place in ((50, 0, 33), (-50, 0, 40), (45, 0, 2), (0, -55, 42)):
            true = kreo_at(place, (0, 0, 42))
            rig, why = hand_rig.fit(take(true, wave(), noise))
            self.assertIsNone(why, place)
            for p in ((0, 0, 35), (8, 4, 48), (-8, -3, 42)):
                self.assertAlmostEqual(rig.distance(seen(p), kreo_sees(true, p))[0], p[2], delta=2.0, msg=str(place))

    def test_the_side_and_the_turn_are_told_from_how_the_palm_faces(self):
        rig, turn, axes = kreo_at((50, 0, 33), (0, 0, 42)), about("xyz", (20, 30, -10)), np.diag((1.0, -1, 1))
        as_kreo_sees = Rotation.from_matrix(axes @ rig.turn @ axes) * turn
        np.testing.assert_allclose(hand_rig.between(turn, as_kreo_sees).as_matrix(), rig.turn, atol=1e-9)

    def test_a_hand_held_still_is_refused(self):
        rig, why = hand_rig.fit(take(kreo_at((50, 0, 33), (0, 0, 42)), [(0, 0, 42)] * 300, np.random.default_rng(3)))
        self.assertIsNone(rig)
        self.assertIn("Push and pull", why)

    def test_two_cameras_that_do_not_agree_are_refused(self):
        noise, true = np.random.default_rng(2), kreo_at((50, 0, 33), (0, 0, 42))
        rig, why = hand_rig.fit([(mac, own, noise.uniform(-0.4, 0.4, 2) + noise.normal(0, 0.05, (5, 2)), turn)
                                 for mac, own, _, turn in take(true, wave(), noise)])
        self.assertIsNone(rig)
        self.assertIn("did not agree", why)

    def test_a_place_found_with_another_focal_length_is_not_used(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rig.json"
            kreo_at((50, 0, 33), (0, 0, 42), focal=2.0).save(path)
            self.assertIsNone(hand_rig.Rig.load(path))

    def test_it_is_kept_for_next_time_and_a_spoilt_file_is_no_rig(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rig.json"
            self.assertIsNone(hand_rig.Rig.load(path))
            rig = kreo_at((50, 0, 33), (0, 0, 42))
            rig.save(path)
            np.testing.assert_allclose(hand_rig.Rig.load(path).turn, rig.turn)
            path.write_text("{}", encoding="utf-8")
            self.assertIsNone(hand_rig.Rig.load(path))


class AMovedKreo(unittest.TestCase):
    """It stood at `was`. A hand is then seen from wherever `true` is."""

    def setUp(self):
        self.was, self.noise = kreo_at((50, 0, 33), (0, 0, 42)), np.random.default_rng(4)

    def follow(self, follow, true, places, free=True, spoilt=0):
        """Every change there was, as (pictures so far, lost)."""
        changes = []
        samples = take(true, places, self.noise)
        samples[:spoilt] = [(mac, own, kreo + 0.2, turn) for mac, own, kreo, turn in samples[:spoilt]]
        for i, sample in enumerate(samples):
            with mock.patch.object(workshop, "_sample", return_value=sample):
                if follow.step(None, None, free):
                    changes.append((i + 1, follow.lost))
            if follow._finding is not None:
                follow._finding.result()  # as if pictures came slowly enough
        return changes

    def off_by(self, rig, true):
        return np.linalg.norm(rig.turn.T @ rig.shift - true.turn.T @ true.shift)

    def test_it_is_left_alone_while_it_stands_still(self):
        follow = workshop.Follow(self.was)
        self.assertEqual(self.follow(follow, self.was, wave(900)), [])
        self.assertIs(follow.rig, self.was)

    def test_a_moved_one_is_noticed_and_found_again_while_he_works(self):
        follow, true = workshop.Follow(self.was), kreo_at((40, -25, 25), (0, 0, 42))
        (noticed, lost), (found, still), *_ = self.follow(follow, true, wave(900))
        self.assertTrue(lost)
        self.assertFalse(still)
        self.assertLess(noticed, 5 * RIG_WATCH)
        self.assertLess(found, 450)
        self.assertLess(self.off_by(follow.rig, true), 4)

    def test_a_few_misread_pictures_are_not_a_move(self):
        follow = workshop.Follow(self.was)
        self.assertEqual(self.follow(follow, self.was, wave(600), spoilt=RIG_WATCH // 2), [])

    def test_one_that_was_put_back_is_used_again_as_it_was(self):
        follow = workshop.Follow(self.was)
        self.follow(follow, kreo_at((40, -25, 25), (0, 0, 42)), wave(RIG_WATCH * (RIG_SLIPPED_LOOKS + 1) // 2))
        self.assertTrue(follow.lost)
        self.follow(follow, self.was, wave(RIG_WATCH * 2))
        self.assertFalse(follow.lost)
        self.assertIs(follow.rig, self.was)

    def test_a_new_place_waits_until_nothing_is_held(self):
        follow, true = workshop.Follow(self.was), kreo_at((40, -25, 25), (0, 0, 42))
        self.follow(follow, true, wave(700), free=False)
        self.assertTrue(follow.lost)
        self.assertEqual(self.follow(follow, true, wave(1)), [(1, False)])


class HandsInSpace(unittest.TestCase):
    def setUp(self):
        self.rig = kreo_at((50, 0, 33), (0, 0, 42))

    def test_a_wrong_distance_of_the_macs_own_is_corrected_by_the_kreo(self):
        space, p = hand_rig.HandSpace(self.rig), (3, 2, 42)
        for i in range(10):
            hand = space.step(i * DT, {"a": (seen(p), 42 + 8 * math.sin(i))}, [kreo_sees(self.rig, p)])["a"]
        self.assertTrue(hand.paired)
        np.testing.assert_allclose(hand.position, p, atol=0.1)

    def test_two_hands_are_matched_whatever_order_the_kreo_gives(self):
        places = {"a": (-10, 3, 36), "b": (12, -4, 50)}
        for order in ("ab", "ba"):
            found = hand_rig.HandSpace(self.rig).step(
                0.0, {name: (seen(p), p[2] + 3) for name, p in places.items()},
                [kreo_sees(self.rig, places[name]) for name in order])
            for name, p in places.items():
                np.testing.assert_allclose(found[name].position, p, atol=0.1)

    def test_losing_and_regaining_the_kreo_never_makes_the_hand_jump(self):
        space, p, z = hand_rig.HandSpace(self.rig), (3, 2, 42), []
        for i in range(90):
            kreo = [kreo_sees(self.rig, p)] if not 30 <= i < 60 else []
            z.append(space.step(i * DT, {"a": (seen(p), 50.0)}, kreo)["a"].position[2])
        self.assertLess(np.abs(np.diff(z)).max(), 0.7)  # 8 cm apart, faded in
        self.assertAlmostEqual(z[-1], 42, delta=1.5)

    def test_a_wrong_reading_of_the_kreos_does_not_throw_the_hand(self):
        space, z = hand_rig.HandSpace(self.rig), []
        for i in range(40):
            p = (3, 2, 42 if i < 20 else 52)  # the Kreo's line of sight leaps; the Mac's own distance does not
            z.append(space.step(i * DT, {"a": (seen((3, 2, 42)), 42.0)}, [kreo_sees(self.rig, p)])["a"].position[2])
        self.assertLess(np.abs(np.diff(z)).max(), 0.8)

    def test_without_a_kreo_the_macs_own_distance_is_used(self):
        hand = hand_rig.HandSpace().step(0.0, {"a": (seen((3, 2, 42)), 42.0)}, [])["a"]
        self.assertFalse(hand.paired)
        np.testing.assert_allclose(hand.position, (3, 2, 42), atol=1e-6)

    def test_a_hand_with_no_distance_is_left_out(self):
        self.assertEqual(hand_rig.HandSpace().step(0.0, {"a": (seen((3, 2, 42)), None)}, []), {})

    def test_a_kreo_that_moved_is_noticed(self):
        space, p = hand_rig.HandSpace(self.rig), (3, 2, 42)
        for i in range(RIG_CHECK_FRAMES):
            self.assertFalse(space.moved)
            space.step(i * DT, {"a": (seen(p), 42.0)}, [kreo_sees(self.rig, p) + (0.1, 0.3)])
        self.assertTrue(space.moved)


def hand(x, y, z=0.0, turn=None, pinched=True, seen=True):
    return Hand(np.array((x, y, z), float), Rotation.identity() if turn is None else turn, pinched, seen)


def about(axis, degrees):
    return Rotation.from_euler(axis, degrees, degrees=True)


BESIDE = 29.0  # across, where no part of the engine is


class TheModel(unittest.TestCase):
    def setUp(self):
        self.shop, self.now = Workshop((13, 10.3, 7)), 0.0

    def feed(self, *frames):
        for hands in frames:
            self.now += DT
            self.shop.hands(self.now, DT, hands)

    def wait(self, seconds):
        for _ in range(round(seconds / DT)):
            self.now += DT
            self.shop.advance(self.now, DT)

    def turned(self, since=HOME):
        return (self.shop.pose.turn * since.turn.inv()).as_rotvec(degrees=True)

    def same(self, pose, atol=1e-6):
        np.testing.assert_allclose(self.shop.pose.position, pose.position, atol=atol)
        np.testing.assert_allclose(self.turned(pose), 0, atol=atol)
        self.assertAlmostEqual(self.shop.pose.scale, pose.scale, places=5)

    def grip(self, local):
        """Where a point of the model is in the scene."""
        return (self.shop.matrix() @ np.append(local, 1.0))[:3]

    def test_an_open_hand_does_nothing(self):
        self.feed(*[{"a": hand(x, x, x, about("y", 9 * x), pinched=False)} for x in range(10)])
        self.assertEqual(self.shop.mode, "idle")
        self.same(HOME)

    def test_a_hand_is_on_the_model_where_the_viewer_sees_it_there_at_any_depth(self):
        for z in (-20, 0, 25):
            self.assertTrue(self.shop.touches(np.array((0.0, 0, z))))
        self.assertFalse(self.shop.touches(np.array((BESIDE, 0, 0))))
        self.assertFalse(self.shop.touches(np.array((0.0, 18, 0))))

    def test_one_hand_moves_and_turns_it_together_about_where_it_was_taken(self):
        start = hand(5, 3, 0)  # as deep as the model: from elsewhere it turns about the place under the hand
        local = np.linalg.inv(self.shop.matrix()) @ np.append(start.point, 1.0)
        for i in range(1, 11):
            self.feed({"a": hand(5 + i, 3 + i / 2, -i, about("xyz", (4 * i, -3 * i, 6 * i)))} if i > 1 else {"a": start})
        np.testing.assert_allclose(self.grip(local[:3]), (15, 8, -10), atol=1e-6)
        np.testing.assert_allclose((self.shop.pose.turn * HOME.turn.inv()).as_matrix(),
                                   about("xyz", (40, -30, 60)).as_matrix(), atol=1e-6)
        self.assertEqual(self.shop.pose.scale, 1.0)

    def test_turning_the_wrist_turns_it_in_place(self):
        wrist = np.array((4.0, -6, 0))
        local = np.linalg.inv(self.shop.matrix()) @ (4, 0, 0, 1.0)
        for degrees in (0, 0, 15, 30, 45):  # the palm swings about the wrist
            turn = about("z", degrees)
            self.feed({"a": Hand(wrist + turn.apply((0, 6, 0)), turn, True, arm=wrist)})
        np.testing.assert_allclose(self.turned(), (0, 0, 45), atol=1e-6)
        np.testing.assert_allclose(self.grip(local[:3]), (4, 0, 0), atol=1e-6)

    def test_a_pinch_that_just_misses_it_holds_it_and_turns_it_where_it_is(self):
        self.feed({"a": hand(19, 0)}, {"a": hand(19, 0, turn=about("z", 60))})
        self.assertEqual(self.shop.mode, "hold")
        np.testing.assert_allclose(self.shop.pose.position, 0, atol=1e-9)
        np.testing.assert_allclose(self.turned(), (0, 0, 60), atol=1e-6)

    def test_taken_from_far_in_front_it_turns_where_it_is(self):
        self.shop.pose = Pose(np.array((0, 0, -35.0)), HOME.turn, 1.0)
        self.feed({"a": hand(0, 0)}, {"a": hand(0, 0, turn=about("y", 40))})
        np.testing.assert_allclose(self.shop.pose.position, (0, 0, -35), atol=1e-9)

    def test_taking_it_never_makes_it_jump(self):
        self.feed({"a": hand(9, -4, 8, about("z", 70))}, {"a": hand(9, -4, 8, about("z", 70))})
        self.assertEqual(self.shop.mode, "hold")
        self.same(HOME)

    def test_a_hand_whose_turn_was_not_read_still_moves_it(self):
        self.feed(*[{"a": Hand(np.array((x, 0.0, 0)), None, True)} for x in (0, 1, 2)])
        np.testing.assert_allclose(self.shop.pose.position, (2, 0, 0), atol=1e-9)

    def test_let_go_it_stays_as_it_was_before_the_fingers_opened(self):
        self.feed(*[{"a": hand(min(x, 6), 0)} for x in range(16)])
        held = self.shop.pose
        self.feed(*[{"a": hand(6, 0, 0, about("x", 4 * i))} for i in range(1, 4)], {"a": hand(6, 0, pinched=False)})
        self.wait(0.5)
        self.same(held)
        self.wait(1)
        self.same(held)

    def test_holding_it_never_throws_it(self):
        self.feed(*[{"a": hand(2 * x, 0, 0, about("y", 9 * x))} for x in range(6)], {})
        self.wait(0.3)
        still = self.shop.pose
        self.wait(1)
        self.same(still)

    def test_a_pinch_beside_it_turns_the_near_side_with_the_hand(self):
        self.feed(*[{"a": hand(BESIDE + x * WORKSHOP_REACH, 0, 0, about("z", 20 * x))} for x in (0, 1, 2)])
        self.assertEqual(self.shop.mode, "spin")
        np.testing.assert_allclose(self.turned(), (0, 12, 0), atol=1e-6)
        np.testing.assert_allclose(self.shop.pose.position, 0)

    def test_letting_go_while_turning_spins_it_and_a_pinch_catches_it(self):
        self.feed(*[{"a": hand(BESIDE + x, 0)} for x in range(6)], {})
        before = self.shop.pose
        self.wait(0.2)
        self.assertGreater(np.linalg.norm(self.turned(before)), 15)
        self.feed({"a": hand(BESIDE, 0)})
        caught = self.shop.pose
        self.wait(0.2)
        self.same(caught)

    def test_a_spin_comes_to_rest(self):
        self.feed(*[{"a": hand(BESIDE + x, 0)} for x in range(6)], {})
        self.wait(20)
        still = self.shop.pose
        self.wait(1)
        self.same(still)

    def test_both_hands_move_turn_and_resize_it_at_once(self):
        spread, middle, turn = 1.5, np.array((3.0, 2, -4)), about("z", 25)
        self.feed({"a": hand(-10, 0), "b": hand(10, 0)}, {"a": hand(-10, 0), "b": hand(10, 0)})
        for i in range(1, 6):
            arm = about("z", 5 * i).apply((10 * (1 + (spread - 1) * i / 5), 0, 0))
            self.feed({"a": hand(*(middle * i / 5 - arm)), "b": hand(*(middle * i / 5 + arm))})
        np.testing.assert_allclose(self.shop.pose.position, middle, atol=1e-6)
        np.testing.assert_allclose((self.shop.pose.turn * HOME.turn.inv()).as_matrix(), turn.as_matrix(), atol=1e-6)
        self.assertAlmostEqual(self.shop.pose.scale, spread)

    def test_two_hands_beside_it_resize_and_turn_it_where_it_is(self):
        self.feed(*[{"a": hand(BESIDE - s, 12), "b": hand(BESIDE + s, 12)} for s in (5, 5, 10)])
        np.testing.assert_allclose(self.shop.pose.position, 0, atol=1e-9)
        self.assertAlmostEqual(self.shop.pose.scale, 2)

    def test_it_cannot_be_put_where_it_cannot_be_reached(self):
        self.feed(*[{"a": hand(x, -x)} for x in (0, 20, 60)])
        self.assertTrue((np.abs(self.shop.pose.position) <= WORKSHOP_BOUNDS_CM).all())

    def test_a_twist_counts_only_as_far_as_both_hands_made_it(self):
        for a, b, expected in ((30, 20, 20), (30, -20, 0), (30, 0, 0), (-15, -40, -15)):
            self.setUp()
            self.feed({"a": hand(-10, 0), "b": hand(10, 0)},
                      {"a": hand(-10, 0, 0, about("x", a)), "b": hand(10, 0, 0, about("x", b))})
            np.testing.assert_allclose(self.turned(), (expected, 0, 0), atol=1e-6)

    def test_its_size_has_limits(self):
        self.feed(*[{"a": hand(-s, 0), "b": hand(s, 0)} for s in (5, 10, 20, 40, 80)])
        self.assertEqual(self.shop.pose.scale, WORKSHOP_SCALE[1])

    def test_hands_brought_together_leave_it_and_take_it_again_apart(self):
        self.feed({"a": hand(-10, 0), "b": hand(10, 0)}, {"a": hand(-4, 0), "b": hand(4, 0)})
        small = self.shop.pose
        self.feed(*[{"a": hand(-1, s), "b": hand(1, -s)} for s in (1, -1, 0.5)], {"a": hand(-5, 3), "b": hand(5, 3)})
        self.same(small)
        self.feed({"a": hand(-10, 3), "b": hand(10, 3)})
        self.assertAlmostEqual(self.shop.pose.scale, 2 * small.scale)

    def test_a_second_hand_joining_and_either_leaving_never_makes_it_jump(self):
        self.feed({"a": hand(-5, 0)}, {"a": hand(-4, 1, 2, about("y", 20))})
        before = self.shop.pose
        self.feed({"a": hand(-4, 1, 2, about("y", 20)), "b": hand(12, -3, 5, about("x", 50))})
        self.same(before)
        self.feed({"a": hand(-8, 1, 2, about("y", 20)), "b": hand(16, -3, 5, about("x", 50))})
        before = self.shop.pose
        self.feed({"b": hand(16, -3, 5, about("x", 50))})
        self.assertEqual(self.shop.mode, "hold")
        self.same(before)
        self.feed({"b": hand(18, -3, 5, about("x", 50))})  # and it goes on with the other hand
        np.testing.assert_allclose(self.shop.pose.position - before.position, (2, 0, 0), atol=1e-6)

    def test_a_hand_lost_for_a_moment_neither_drops_it_nor_makes_it_jump(self):
        self.feed({"a": hand(0, 0)}, {"a": hand(3, 0)})
        before = self.shop.pose
        self.feed(*[{"a": hand(3, 0, seen=False)}] * 5, {"a": hand(9, 4, 3, about("z", 40))})
        self.same(before)
        self.feed({"a": hand(10, 4, 3, about("z", 40))})
        np.testing.assert_allclose(self.shop.pose.position - before.position, (1, 0, 0), atol=1e-6)

    def test_two_quick_pinches_in_place_bring_it_home(self):
        self.shop.pose = Pose(np.array((5.0, 5, 5)), about("y", 80), 2.0)
        tap = [{"a": hand(5, 5, 5)}] * 4 + [{"a": hand(5, 5, 5, pinched=False)}] * 4
        self.feed(*tap)
        self.wait(0.1)
        self.assertEqual(self.shop.pose.scale, 2.0)  # one is not enough
        self.feed(*tap)
        self.wait(1)
        self.same(HOME)

    def test_two_quick_spins_are_not_a_reset(self):
        flick = [{"a": hand(BESIDE + x, 0)} for x in range(5)] + [{}] * 3
        self.feed(*flick, *flick)
        self.wait(1)
        self.assertGreater(abs(self.turned()[1]), 10)


class TheGrip(unittest.TestCase):
    def setUp(self):
        self.grip, self.now = hand_rig.Grip(), 0.0
        self.feed(*[0.8] * 15)

    def feed(self, *ratios):
        for ratio in ratios:
            self.now += DT
            self.grip.update(ratio, self.now)
        return self.grip.closed

    def test_a_grip_that_loosens_while_the_hand_moves_holds(self):
        self.assertTrue(self.feed(0.15, 0.15))
        # hand_0 of the take `second` at 90 s, where the cursor's pinch let go.
        self.assertTrue(self.feed(0.21, 0.30, 0.52, 0.47, 0.44, 0.41, 0.10))
        self.assertTrue(self.feed(*[0.35] * 60))

    def test_opening_the_fingers_lets_go_at_once(self):
        self.feed(0.15, 0.15)
        self.assertTrue(self.feed(0.6, 0.7))
        self.assertFalse(self.feed(0.8))

    def test_fingers_left_half_open_let_go_soon(self):
        self.feed(0.15, 0.15)
        self.assertTrue(self.feed(*[0.45] * 11))
        self.assertFalse(self.feed(*[0.45] * 3))

    def test_a_hand_out_of_sight_lets_go_after_a_moment_and_must_settle_when_back(self):
        self.feed(0.15, 0.15)
        self.assertTrue(self.feed(*[None] * 6))
        self.assertFalse(self.feed(*[None] * 12))
        self.assertFalse(self.feed(0.15, 0.15))


class NearTheWrist(unittest.TestCase):
    def test_it_lies_from_the_palm_towards_the_wrist(self):
        points = [Landmark(0.0, 0.0, 0.0)] * 21
        points[0] = Landmark(0.0, 0.10, 0.0)
        offset = hand_rig.arm_offset(points)
        np.testing.assert_allclose(offset, (0, 8 * WORKSHOP_ARM, 0))
        np.testing.assert_allclose(hand_rig.arm_offset(None), 0)
        found = hand_rig.HandSpace().step(0.0, {"a": (seen((3, 2, 42)), 42.0)}, [], {"a": offset})["a"]
        np.testing.assert_allclose(found.arm - found.position, offset, atol=1e-9)


class TurnFromBothCameras(unittest.TestCase):
    def test_every_axis_is_read_even_when_the_hand_model_flattens_the_hand(self):
        rig = kreo_at((50, 0, 33), (0, 0, 42))

        def read(turn):  # a 3D hand from the Mac's camera alone, with half of the palm's true tilt
            points = palm_at((2, 1, 42), turn)
            model = Rotation.from_rotvec(turn.as_rotvec() * (0.5, 0.5, 1)).apply(PALM - PALM.mean(axis=0)) / 100
            world = [Landmark(0, 0, 0)] * 21
            for i, at in zip(hand_rig.PALM, model):
                world[i] = Landmark(*at)
            return rig.palm_turn(*both_see(rig, points), world)
        for axis, in_the_scene in (("x", (-1, 0, 0)), ("y", (0, 1, 0)), ("z", (0, 0, -1))):  # the scene's y is up
            found = (read(about(axis, 40)) * read(about(axis, 0)).inv()).as_rotvec(degrees=True)
            np.testing.assert_allclose(found, np.multiply(in_the_scene, 40), atol=0.5, err_msg=axis)

    def test_points_that_make_no_palm_give_none(self):
        rig, world = kreo_at((50, 0, 33), (0, 0, 42)), [Landmark(0, 0, 0)] * 21
        for i, at in zip(hand_rig.PALM, PALM / 100):
            world[i] = Landmark(*at)
        mac, kreo = both_see(rig, palm_at((0, 0, 42)))
        self.assertIsNotNone(rig.palm_turn(mac, kreo, world))
        self.assertIsNone(rig.palm_turn(mac, kreo + np.array((0.1, -0.1, 0.1, -0.1, 0.1))[:, None], world))

    def test_changing_between_one_camera_and_two_never_turns_it(self):
        joined, off = hand_rig.JoinedTurn(), about("xyz", (12, -15, 5))
        for i in range(40):
            turn = about("y", 2 * i)
            out = joined(turn, turn * off if 10 <= i < 30 else None, i * DT)
            np.testing.assert_allclose(out.as_matrix(), turn.as_matrix(), atol=1e-9)

    def test_a_leap_of_both_cameras_reading_is_taken_out(self):
        joined = hand_rig.JoinedTurn()
        for i in range(20):
            out = joined(Rotation.identity(), about("x", 70 if i == 10 else 0), i * DT)
            self.assertLess(np.degrees(out.magnitude()), 1e-6)


class PalmTurn(unittest.TestCase):
    def test_it_follows_the_hand_the_way_the_viewer_sees_it_turn(self):
        solid = np.random.default_rng(3).normal(0, 0.03, (21, 3))
        turn = about("xyz", (20, -35, 50))

        def read(points):  # the scene's axes written as the hand model writes them: y down
            return hand_rig.palm_turn([Landmark(x, -y, z) for x, y, z in points])
        np.testing.assert_allclose((read(turn.apply(solid)) * read(solid).inv()).as_matrix(), turn.as_matrix(), atol=1e-9)

    def test_no_3d_hand_is_no_turn(self):
        self.assertIsNone(hand_rig.palm_turn(None))
        self.assertIsNone(hand_rig.palm_turn([Landmark(0, 0, 0)] * 21))

    def test_smoothing_steadies_a_still_hand_and_arrives(self):
        noise, smooth = np.random.default_rng(4), hand_rig.SmoothTurn()
        raw = [about("xyz", noise.normal(0, 2, 3)) for _ in range(60)]
        out = [smooth(turn, i * DT) for i, turn in enumerate(raw)]

        def shake(turns):
            return np.mean([(b * a.inv()).magnitude() for a, b in zip(turns[20:], turns[21:])])
        self.assertLess(shake(out), shake(raw) / 2)
        for i in range(60, 79):  # 60 degrees in 0.4 s, then 0.2 s to arrive
            last = smooth(about("y", min((i - 60) * 5, 60)), i * DT)
        self.assertLess(np.degrees((last * about("y", 60).inv()).magnitude()), WORKSHOP_TURN_SLACK_DEG + 1)

    def test_a_trembling_hand_turns_nothing(self):
        smooth = hand_rig.SmoothTurn()
        out = [smooth(about("x", 1.5 * math.sin(i)), i * DT) for i in range(60)]
        self.assertLess(max((turn * out[0].inv()).magnitude() for turn in out), 1e-9)


class Engine(unittest.TestCase):
    def test_its_parts_are_separate_closed_and_centred(self):
        parts = engine()
        self.assertEqual(len({part.name for part in parts}), len(parts))
        for part in parts:
            self.assertTrue(np.isfinite(part.vertices).all())
            self.assertLess(part.triangles.max(), len(part.vertices))
            edges = np.sort(np.vstack([part.triangles[:, pair] for pair in ((0, 1), (1, 2), (2, 0))]), axis=1)
            self.assertTrue((np.unique(edges, axis=0, return_counts=True)[1] == 2).all(), part.name)
            self.assertTrue(len(feature_edges(part.vertices, part.triangles)), part.name)
        points = np.vstack([part.vertices for part in parts])
        self.assertLess(np.abs(points.min(axis=0) + points.max(axis=0)).max(), 2.5)


if __name__ == "__main__":
    unittest.main()
