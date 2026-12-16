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
    WORKSHOP_APART_CM, WORKSHOP_APART_SHRINK, WORKSHOP_BOTH_S, WORKSHOP_REACH, WORKSHOP_SCALE, WORKSHOP_TURN_SLACK_DEG,
)
from gesture_control.engine_model import engine
from gesture_control.manipulate import HOME, Hand, Pose, Workshop
from gesture_control.perception import HandDetection
from gesture_control.signals import Landmark
from gesture_control.solids import Part, feature_edges
from gesture_control.workshop_words import understood

DT = 1 / 30
ENGINE = engine()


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
        self.assertIn("Reach closer", why)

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
            with mock.patch.object(workshop, "_samples", return_value=[sample]):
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

    def test_one_a_little_out_goes_on_being_used_until_it_is_found(self):
        true = kreo_at((50, 0, 33), (0, 3, 42))  # nudged: it looks a little lower
        follow = workshop.Follow(self.was)
        changes = self.follow(follow, true, wave(900))
        self.assertTrue(changes)
        self.assertFalse(any(lost for _, lost in changes))
        self.assertLess(self.off_by(follow.rig, true), 5)

    def test_a_few_misread_pictures_are_not_a_move(self):
        follow = workshop.Follow(self.was)
        self.assertEqual(self.follow(follow, self.was, wave(600), spoilt=RIG_WATCH // 2), [])

    def test_one_put_back_while_the_lid_was_blamed_is_right_again(self):
        follow = workshop.Follow(self.was)
        self.follow(follow, kreo_at((40, -25, 25), (0, 0, 42)), wave(RIG_WATCH * (RIG_SLIPPED_LOOKS + 2) // 2))
        self.assertTrue(follow.lid)  # for so short a time a tilted lid passes for it
        self.follow(follow, self.was, wave(900))
        self.assertFalse(follow.lost)
        self.assertLess(self.off_by(follow.rig, self.was), 4)

    def test_one_that_was_put_back_is_used_again_as_it_was(self):
        follow = workshop.Follow(self.was)
        with mock.patch.object(hand_rig.Rig, "with_the_lid_moved", lambda rig, samples: rig):  # no tilt explains it
            self.follow(follow, kreo_at((40, -25, 25), (0, 0, 42)), wave(RIG_WATCH * (RIG_SLIPPED_LOOKS + 2) // 2))
        self.assertTrue(follow.lost)
        self.follow(follow, self.was, wave(RIG_WATCH * 2))
        self.assertFalse(follow.lost)
        self.assertIs(follow.rig, self.was)

    def test_a_tilted_lid_is_found_in_seconds_from_a_hand_kept_at_one_distance(self):
        follow, true = workshop.Follow(self.was), self.was.tilted(11)
        still = [place * (1, 1, 0) + (0, 0, 42) for place in map(np.asarray, wave(300))]
        changes = self.follow(follow, true, still)
        self.assertFalse(follow.lost)
        self.assertTrue(follow.lid)
        self.assertLess(changes[-1][0], 4 * RIG_WATCH)
        self.assertLess(self.off_by(follow.rig, true), 2)

    def test_a_new_place_waits_until_nothing_is_held(self):
        follow, true = workshop.Follow(self.was), kreo_at((40, -25, 25), (0, 0, 42))
        self.follow(follow, true, wave(700), free=False)
        self.assertIs(follow.rig, self.was)
        self.assertEqual(self.follow(follow, true, wave(1)), [(1, False)])


class WhichHandIsWhich(unittest.TestCase):
    def reading(self, *hands):
        """Hands given as (label, how far down the palm is in the picture)."""
        shape = [Landmark(0.02 * (i % 4), -0.02 * (i // 4), 0.01 * (i % 3)) for i in range(21)]
        return 0.0, tuple(HandDetection(tuple(Landmark(0.5 + p.x, down + p.y, 0.0) for p in shape), tuple(shape), label,
                                        0.9) for label, down in hands), 640, 480

    def test_both_hands_count_each_with_its_own_whatever_the_order_or_the_height_in_the_kreos(self):
        mac = self.reading(("Left", 0.4), ("Right", 0.6))
        kreo = self.reading(("Right", 0.95), ("Left", 0.3))
        found = workshop._samples(mac, kreo)
        self.assertEqual(len(found), 2)
        np.testing.assert_allclose(found[0][2], hand_rig.palm_points(kreo[1][1].image_landmarks, 640, 480))

    def test_a_hand_the_other_camera_does_not_have_or_has_twice_is_left_out(self):
        mac = self.reading(("Left", 0.4))
        for kreo in (None, self.reading(("Right", 0.4)), self.reading(("Left", 0.4), ("Left", 0.6))):
            self.assertEqual(workshop._samples(mac, kreo), [])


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


def hand(x, y, z=0.0, turn=None, pinched=True, seen=True, pulling=False):
    return Hand(np.array((x, y, z), float), Rotation.identity() if turn is None else turn, pinched, seen, pulling=pulling)


def about(axis, degrees):
    return Rotation.from_euler(axis, degrees, degrees=True)


BESIDE = 29.0  # across, where no part of the engine is


def box(name, middle, half, out=(0, 0, 0), shell=False):
    corners = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
    return Part(name, corners * half + middle, np.zeros((0, 3), int), (1, 1, 1), shell, out)


class TheModel(unittest.TestCase):
    def setUp(self):
        self.shop, self.now = Workshop([box("it", (0, 0, 0), (13, 10.3, 7))]), 0.0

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
        return (self.shop.pose.matrix() @ np.append(local, 1.0))[:3]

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
        local = np.linalg.inv(self.shop.pose.matrix()) @ np.append(start.point, 1.0)
        for i in range(1, 11):
            self.feed({"a": hand(5 + i, 3 + i / 2, -i, about("xyz", (4 * i, -3 * i, 6 * i)))} if i > 1 else {"a": start})
        np.testing.assert_allclose(self.grip(local[:3]), (15, 8, -10), atol=1e-6)
        np.testing.assert_allclose((self.shop.pose.turn * HOME.turn.inv()).as_matrix(),
                                   about("xyz", (40, -30, 60)).as_matrix(), atol=1e-6)
        self.assertEqual(self.shop.pose.scale, 1.0)

    def test_turning_the_wrist_turns_it_in_place(self):
        wrist = np.array((4.0, -6, 0))
        local = np.linalg.inv(self.shop.pose.matrix()) @ (4, 0, 0, 1.0)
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


class ThumbAndMiddleFinger(unittest.TestCase):
    def pulls(self, *readings, down=0.0):
        """Whether it pulls after each (index, middle), a hand having been there a while."""
        hands = workshop.Hands()
        for i in range(30):
            hands._pulling("hand_0", 1.0, 1.0, (0, down), i * DT)
        return [hands._pulling("hand_0", index, middle, (0, down), (30 + i) * DT)
                for i, (index, middle) in enumerate(readings)]

    def test_it_pulls_with_the_index_finger_clear_and_goes_on_when_that_droops(self):
        self.assertEqual(self.pulls(*[(0.5, 0.1)] * 3, (0.15, 0.1), (None, None)), [False, True, True, True, True])

    def test_a_pinch_with_every_finger_does_not(self):
        self.assertFalse(any(self.pulls(*[(0.15, 0.1)] * 9)))
        self.assertFalse(any(self.pulls(*[(0.26, 0.21)] * 9)))

    def test_nor_does_a_lowered_hand(self):
        self.assertFalse(any(self.pulls(*[(0.5, 0.1)] * 9, down=0.4)))


class ItsParts(unittest.TestCase):
    """Two parts, left and right, that go further left and right, seen straight on."""

    def setUp(self):
        self.shop, self.now = Workshop([box("left", (-4, 0, 0), (3, 3, 3), (-8, 0, 0)),
                                        box("right", (4, 0, 0), (3, 3, 3), (8, 0, 0)),
                                        box("case", (0, 0, 0), (12, 6, 4), shell=True)]), 0.0
        self.shop.pose = Pose(np.zeros(3), Rotation.identity(), 1.0)

    feed, wait = TheModel.feed, TheModel.wait

    def pulled(self, name, *heights):
        self.feed(*[{name: hand(0, y, pinched=False, pulling=True)} for y in heights])

    def apart(self):
        self.shop.pull(self.now)
        self.wait(1)
        return {name: self.shop.assembly.pose(name).position for name in ("left", "right")}

    def test_one_hand_going_up_pulls_it_apart_and_down_puts_it_together(self):
        self.pulled("a", 0, WORKSHOP_APART_CM / 2)
        self.assertAlmostEqual(self.shop.assembly.apart, 0.5)
        self.feed({})
        self.wait(1)
        self.assertAlmostEqual(self.shop.assembly.apart, 0.5)
        self.pulled("a", 3, 3 - WORKSHOP_APART_CM)
        self.assertEqual(self.shop.assembly.apart, 0)

    def test_two_hands_going_apart_pull_it_apart(self):
        for span in (6, 6 + WORKSHOP_APART_CM):
            self.feed({"a": hand(-span / 2, 0, pinched=False, pulling=True),
                       "b": hand(span / 2, 0, pinched=False, pulling=True)})
        self.assertAlmostEqual(self.shop.assembly.apart, 1.0)

    def test_a_second_pulling_hand_or_one_lost_for_a_moment_makes_no_jump(self):
        self.pulled("a", 0, 6)
        self.feed({"a": hand(0, 6, pinched=False, pulling=True), "b": hand(30, 6, pinched=False, pulling=True)})
        self.assertAlmostEqual(self.shop.assembly.apart, 0.5)
        self.feed({"b": Hand(np.array((30.0, 6, 0)), None, False, False, None, True)})
        self.pulled("b", 14)
        self.assertAlmostEqual(self.shop.assembly.apart, 0.5)

    def test_together_a_pinch_takes_the_whole_and_apart_the_part_it_is_on(self):
        self.feed({"a": hand(-4, 0)})
        self.assertEqual((self.shop.mode, self.shop.part), ("hold", None))
        self.feed({})
        left = self.apart()["left"]
        self.feed({"a": hand(*left)}, {"a": hand(left[0], 5, 0, about("z", 40))})
        self.assertEqual(self.shop.part, "left")
        moved = self.shop.assembly.pose("left")
        np.testing.assert_allclose(moved.position, (left[0], 5, 0), atol=1e-6)
        np.testing.assert_allclose(moved.turn.as_rotvec(degrees=True), (0, 0, 40), atol=1e-6)
        self.assertEqual(set(self.shop.assembly.moved), {"left"})
        np.testing.assert_allclose(self.shop.pose.position, 0)

    def test_a_solid_part_goes_before_the_case_round_it(self):
        self.apart()
        self.assertEqual(self.shop.part_at(np.array((6.6, 0, 0))), "right")
        self.assertEqual(self.shop.part_at(np.zeros(3)), "case")
        self.assertIsNone(self.shop.part_at(np.array((0, 12, 0))))

    def take_out(self):
        left = self.apart()["left"]
        self.feed(*[{"a": hand(left[0], y)} for y in (0, 4, 8, *[9] * 8)], {})
        self.wait(0.3)
        return left

    def test_let_go_away_from_its_place_it_stays_there_and_goes_along_with_the_whole(self):
        left = self.take_out()
        np.testing.assert_allclose(self.shop.assembly.pose("left").position, (left[0], 9, 0), atol=1e-6)
        before = self.shop.matrices()["left"]
        self.shop.pose = Pose(np.array((1.0, 2, 3)), Rotation.identity(), 1.0)
        np.testing.assert_allclose(self.shop.matrices()["left"][:3, 3] - before[:3, 3], (1, 2, 3), atol=1e-9)

    def test_let_go_by_its_place_it_goes_back_in(self):
        left = self.take_out()
        self.feed(*[{"a": hand(left[0], y)} for y in (9, 5, *[1] * 8)])
        self.assertTrue(self.shop.fits("left"))
        self.feed({})
        self.wait(0.3)
        self.assertEqual(self.shop.assembly.moved, {})

    def test_putting_it_together_brings_every_part_home(self):
        self.take_out()
        self.pulled("b", 9, 9 - 2 * WORKSHOP_APART_CM)
        self.feed({})
        self.wait(1)
        self.assertEqual((self.shop.assembly.moved, self.shop.assembly.apart), ({}, 0))

    def test_both_hands_at_about_once_take_the_whole_and_a_later_second_joins_the_part(self):
        left = self.apart()["left"]
        a, b = hand(*left), hand(12, 0)
        self.feed({"a": a}, {"a": a, "b": b})
        self.assertIsNone(self.shop.part)
        self.assertEqual(self.shop.assembly.moved, {})
        self.feed({})
        self.feed(*[{"a": a}] * (round(WORKSHOP_BOTH_S / DT) + 2), {"a": a, "b": hand(left[0], 14)},
                  {"a": a, "b": hand(left[0], 24)})
        self.assertEqual(self.shop.held_parts(), ["left"])
        self.assertGreater(self.shop.assembly.pose("left").scale, 1 - WORKSHOP_APART_SHRINK + 0.1)
        self.assertEqual(self.shop.pose.scale, 1.0)

    def both_held(self):
        """A hand on each part, one taken after the other: where those hands are."""
        places = self.apart()
        a, b = (hand(*places[name]) for name in ("left", "right"))
        self.feed(*[{"a": a}] * (round(WORKSHOP_BOTH_S / DT) + 2), {"a": a, "b": b})
        self.assertEqual(self.shop.held_parts(), ["left", "right"])
        return a, b

    def test_each_hand_moves_its_own_part_one_back_and_one_forward_at_once(self):
        a, b = self.both_held()
        before, whole = self.shop.matrices(), self.shop.pose
        self.feed({"a": hand(*a.point - (0, 0, 6)), "b": hand(*b.point + (0, 0, 5))})
        after = self.shop.matrices()
        np.testing.assert_allclose(after["left"][:3, 3] - before["left"][:3, 3], (0, 0, -6), atol=1e-6)
        np.testing.assert_allclose(after["right"][:3, 3] - before["right"][:3, 3], (0, 0, 5), atol=1e-6)
        self.assertIs(self.shop.pose, whole)
        self.assertEqual((self.shop.part_of("a"), self.shop.part_of("b")), ("left", "right"))

    def test_either_hand_lets_go_first_and_the_other_goes_on_without_a_jump(self):
        for first, other, part in (("a", "b", "right"), ("b", "a", "left")):
            with self.subTest(first=first):
                self.setUp()
                held = dict(zip("ab", self.both_held()))
                held = {name: hand(*one.point + (0, 9, 0)) for name, one in held.items()}
                self.feed(held)
                before = self.shop.matrices()[part]
                self.feed({other: held[other]}, {other: held[other]})
                np.testing.assert_allclose(self.shop.matrices()[part], before, atol=1e-6)
                self.assertEqual(self.shop.held_parts(), [part])
                self.feed({other: hand(*held[other].point + (0, 3, 0))})
                np.testing.assert_allclose(self.shop.matrices()[part][:3, 3] - before[:3, 3], (0, 3, 0), atol=1e-6)
                self.feed({})
                self.assertEqual((self.shop.mode, self.shop.held_parts()), ("idle", []))

    def test_one_hand_out_of_sight_stops_only_its_own_part(self):
        a, b = self.both_held()
        before = self.shop.matrices()
        self.feed({"a": hand(*a.point + (0, 4, 0)), "b": hand(*b.point, seen=False)})
        after = self.shop.matrices()
        np.testing.assert_allclose(after["left"][:3, 3] - before["left"][:3, 3], (0, 4, 0), atol=1e-6)
        np.testing.assert_allclose(after["right"], before["right"], atol=1e-9)
        self.feed({"a": hand(*a.point + (0, 4, 0)), "b": hand(*b.point + (0, 5, 0))})  # back, somewhere else
        np.testing.assert_allclose(self.shop.matrices()["right"], before["right"], atol=1e-9)

    def test_what_was_done_is_undone_one_at_a_time(self):
        left = self.take_out()
        self.feed({"a": hand(left[0], 9)}, {"a": hand(left[0], 9)}, {})  # taken and not moved: nothing to undo
        self.wait(0.3)
        self.shop.undo(self.now)
        self.wait(1)
        self.assertEqual((self.shop.assembly.moved, self.shop.assembly.apart), ({}, 1.0))
        self.shop.undo(self.now)
        self.wait(1)
        self.assertEqual(self.shop.assembly.apart, 0)
        self.shop.undo(self.now)
        self.wait(1)
        self.assertEqual(self.shop.assembly.apart, 0)

    def test_taking_a_part_never_makes_it_jump_whatever_the_whole_is_like(self):
        self.shop.pose = Pose(np.array((2.0, 1, -5)), about("xyz", (20, -30, 10)), 0.5)
        self.apart()
        before = self.shop.matrices()["right"]
        at = self.shop.pose.of(self.shop.assembly.pose("right")).position
        taken = hand(*at, turn=about("y", 33))
        self.feed({"a": taken}, {"a": taken})
        self.assertEqual(self.shop.part, "right")
        np.testing.assert_allclose(self.shop.matrices()["right"], before, atol=1e-9)


class Precisely(unittest.TestCase):
    def setUp(self):
        self.shop, self.t = Workshop([box("engine", (0, 0, 0), (6, 6, 6)), box("bolt", (4, 0, 0), (1, 1, 1))]), 0.0
        self.shop.pose = Pose(np.zeros(3), Rotation.identity(), 1.0)

    def hold(self, *hands):
        for one in hands:
            self.t += DT
            self.shop.hands(self.t, DT, {} if one is None else {"a": one})
            self.shop.advance(self.t, DT)

    def turned(self):
        return self.shop.pose.turn.as_rotvec(degrees=True)

    def test_fine_lets_a_quarter_of_the_move_and_turn_through(self):
        self.shop.precise(fine=True)
        self.hold(hand(0, 0), hand(8, 4, turn=about("y", 40)))
        np.testing.assert_allclose(self.shop.pose.position, (2, 1, 0), atol=1e-6)
        np.testing.assert_allclose(self.turned(), (0, 10, 0), atol=1e-6)

    def test_exact_turns_in_place_about_one_axis_by_whole_steps(self):
        self.shop.precise(exact=True)
        self.hold(hand(0, 0), hand(5, 3, turn=about("y", 8)))
        np.testing.assert_allclose(self.turned(), 0, atol=1e-9)
        self.hold(hand(5, 3, turn=about("xy", (9, 47))))
        np.testing.assert_allclose(self.turned(), (0, 45, 0), atol=1e-6)
        np.testing.assert_allclose(self.shop.pose.position, 0, atol=1e-9)
        self.assertEqual(self.shop.stepped, 45)
        self.hold(hand(5, 3, turn=about("x", 80)))  # it keeps to the axis it has
        self.assertAlmostEqual(self.turned()[0], 0)

    def test_an_exact_step_does_not_flicker_at_its_edge(self):
        self.shop.precise(exact=True)
        self.hold(hand(0, 0), hand(0, 0, turn=about("y", 24)))
        seen = set()
        for degrees in (21, 24, 22, 23, 21.5) * 3:
            self.hold(hand(0, 0, turn=about("y", degrees)))
            seen.add(self.shop.stepped)
        self.assertEqual(len(seen), 1)

    def test_switching_while_held_does_not_make_it_jump(self):
        self.hold(hand(0, 0), hand(6, 0, turn=about("y", 30)))
        before = self.shop.pose
        for way in ({"fine": True}, {"exact": True}, {}):
            self.shop.precise(**way)
            self.hold(hand(6, 0, turn=about("y", 30)))
            np.testing.assert_allclose(self.shop.pose.position, before.position, atol=1e-6)
            self.assertLess((self.shop.pose.turn * before.turn.inv()).magnitude(), 1e-6)

    def test_straighten_goes_the_nearest_way_square_and_can_be_undone(self):
        tilted = about("xyz", (12, 80, -7))
        self.shop.pose = Pose(np.zeros(3), tilted, 1.0)
        self.shop.straighten(self.t)
        self.hold(*[None] * 40)
        self.assertLess((self.shop.pose.turn * about("y", 90).inv()).magnitude(), 1e-6)
        self.shop.undo(self.t)
        self.hold(*[None] * 40)
        self.assertLess((self.shop.pose.turn * tilted.inv()).magnitude(), 1e-6)

    def test_one_part_alone_is_all_there_is_to_see_and_hold(self):
        self.shop = Workshop([box("sump", (-4, 0, 0), (1, 1, 1)), box("bolt", (4, 0, 0), (1, 1, 1))])
        self.shop.pose = Pose(np.zeros(3), Rotation.identity(), 1.0)
        self.assertEqual(workshop.act(self.shop, "isolate", 0.0, {"a": hand(4, 0, pinched=False)}), "Only the bolt")
        self.assertEqual(set(self.shop.matrices()), {"bolt"})
        self.assertFalse(self.shop.touches(np.array((-4.0, 0, 0))))
        self.hold(hand(4, 0), hand(4, 0, turn=about("z", 90)))  # it turns about itself, not about the engine
        middle = self.shop.pose.of(self.shop.assembly.pose("bolt")).position
        np.testing.assert_allclose(middle, (4, 0, 0), atol=1e-6)
        workshop.act(self.shop, "everything", 0.0, {})
        self.assertEqual(len(self.shop.matrices()), 2)

    def test_isolate_with_no_hand_on_anything_says_so(self):
        self.assertIn("Put a hand", workshop.act(self.shop, "isolate", 0.0, {}))
        self.assertIsNone(self.shop.alone)


class AsItIsTold(unittest.TestCase):
    def setUp(self):
        self.shop, self.t = Workshop(ENGINE), 0.0

    def wait(self, seconds):
        for _ in range(round(seconds / DT)):
            self.t += DT
            self.shop.advance(self.t, DT)

    def say(self, words):
        command, what = understood(words, set(self.shop.assembly.parts))
        return workshop.act(self.shop, command, self.t, {}, what)

    def test_it_turns_exactly_so_far_and_the_near_side_goes_the_way_that_was_said(self):
        for words, way in (("right", (1, 0)), ("left", (-1, 0)), ("up", (0, 1)), ("down", (0, -1))):
            before = self.shop.pose
            self.say(f"Ruby, rotate it 30 degrees {words}")
            self.wait(1)
            turned = self.shop.pose.turn * before.turn.inv()
            self.assertAlmostEqual(np.degrees(turned.magnitude()), 30, places=6)
            np.testing.assert_allclose(turned.apply((0, 0, 1))[:2], np.array(way) * 0.5, atol=1e-9)
            np.testing.assert_allclose(self.shop.pose.position, before.position, atol=1e-9)

    def test_all_the_way_round_goes_all_the_way_round(self):
        before, furthest = self.shop.pose.turn, 0.0
        self.say("Turn it all the way around")
        for _ in range(40):
            self.wait(0.1)
            furthest = max(furthest, (self.shop.pose.turn * before.inv()).magnitude())
        self.assertGreater(np.degrees(furthest), 170)
        self.assertLess((self.shop.pose.turn * before.inv()).magnitude(), 1e-6)

    def test_it_keeps_turning_until_told_to_stop_or_taken(self):
        self.say("Ruby, keep rotating")
        self.wait(5)
        self.assertFalse(self.shop.settled)
        self.say("Ruby, stop")
        still = self.shop.pose
        self.wait(1)
        self.assertIs(self.shop.pose, still)
        self.say("Ruby, keep rotating")
        self.shop.hands(self.t, DT, {"a": hand(0, 0)})
        self.assertIsNone(self.shop._turning)
        self.assertEqual(self.say("Ruby, rotate it left"), "Let go of it first")

    def test_zooming_brings_the_part_to_the_middle_large_and_back_again(self):
        home = self.shop.pose
        for apart in ("Ruby, put it back together", "Ruby, give me an exploded view"):
            self.say(apart)
            self.wait(2)
            for part in ("flywheel", "piston 2"):
                self.say(f"Ruby, zoom into the {part}")
                self.wait(2)
                at = self.shop.pose.of(self.shop.assembly.pose(part))
                np.testing.assert_allclose(at.position, 0, atol=1e-6)
                self.assertGreater(self.shop.assembly.half(part).max() * at.scale, 5)
                self.assertEqual(len(self.shop.matrices()), len(ENGINE))
                self.say("Rotate it 40 degrees to the left")  # about the part
                self.wait(1)
                np.testing.assert_allclose(self.shop.pose.of(self.shop.assembly.pose(part)).position, 0, atol=1e-6)
            self.say("Ruby, zoom out")
            self.wait(2)
            np.testing.assert_allclose(self.shop.pose.position, home.position, atol=1e-6)
            self.assertAlmostEqual(self.shop.pose.scale, home.scale)
            self.assertIsNone(self.shop.alone)

    def test_taking_it_while_zoomed_in_does_not_make_it_jump(self):
        for part in self.shop.assembly.parts:
            self.shop.zoom(self.t, part)
            self.wait(2)
            before = self.shop.pose
            for _ in range(2):
                self.t += DT
                self.shop.hands(self.t, DT, {"a": hand(0, 0)})
            np.testing.assert_allclose(self.shop.pose.position, before.position, atol=1e-6, err_msg=part)
            self.shop.hands(self.t + DT, DT, {})
            self.wait(1)

    def test_the_exploded_view_is_of_all_of_it(self):
        home = self.shop.pose
        self.say("Ruby, zoom into the flywheel")
        self.wait(2)
        self.say("Ruby, give me an exploded view")
        self.wait(2)
        self.assertIsNone(self.shop.alone)
        self.assertEqual(self.shop.assembly.apart, 1)
        self.assertAlmostEqual(self.shop.pose.scale, home.scale)

    def test_undo_leaves_the_zoom(self):
        home = self.shop.pose
        self.say("Ruby, zoom into the flywheel")
        self.wait(2)
        self.say("Undo that")
        self.wait(2)
        self.assertIsNone(self.shop.alone)
        np.testing.assert_allclose(self.shop.pose.position, home.position, atol=1e-6)


class ReachingIn(unittest.TestCase):
    def setUp(self):
        self.shop = Workshop([box("front", (0, 0, 8), (3, 3, 1)), box("behind", (0, 0, -8), (3, 3, 1))])
        self.shop.pose, self.shop.assembly.apart = Pose(np.zeros(3), Rotation.identity(), 1.0), 1.0

    def test_of_two_behind_one_another_the_hand_is_on_the_one_it_has_reached_to(self):
        for z, part in ((20, "front"), (8, "front"), (3, "front"), (-3, "behind"), (-20, "behind")):
            self.assertEqual(self.shop.part_at(np.array((0, 0, z))), part, z)

    def test_a_hand_is_on_what_the_eye_sees_it_over(self):
        hand_at = np.array((0, 0, 8.0))
        self.shop.assembly.moved["front"] = Pose(np.array((20.0, 0, 0)), Rotation.identity(), 1.0)
        self.assertEqual(self.shop.part_at(hand_at), "behind")
        self.shop.eye = np.array((-35.0, 0, 62))
        self.assertIsNone(self.shop.part_at(hand_at))


class TheEngineInHisHands(unittest.TestCase):
    """The whole engine, seen straight from its front unless a test turns it: x along the crank, z to the viewer."""

    def setUp(self):
        self.shop, self.now = Workshop(ENGINE), 0.0
        self.shop.pose = Pose(np.zeros(3), Rotation.identity(), 1.0)

    def step(self, hands):
        self.now += DT
        self.shop.hands(self.now, DT, hands)
        self.shop.advance(self.now, DT)

    def at(self, name):
        return self.shop.pose.of(self.shop.assembly.pose(name)).position

    def over(self, name):
        """In front of a part, as the viewer sees it, with nothing solid between."""
        return np.array((*self.at(name)[:2] * (self.shop.eye[2] - 12) / (self.shop.eye[2] - self.at(name)[2]), 12))

    def hold_and_take(self, name, whole=(0, -2, 0)):
        self.a = hand(*whole)
        for _ in range(round(WORKSHOP_BOTH_S / DT) + 3):
            self.step({"a": self.a})
        self.start = self.over(name)
        self.move()
        self.assertEqual((self.shop.part, self.shop.held_parts()), (None, [name]))

    def move(self, by=(0, 0, 0), steps=1, a=True):
        """The second hand goes `by` from where it last was, in so many steps."""
        for _ in range(steps):
            self.start = self.start + np.array(by, float) / steps
            self.step({**({"a": self.a} if a else {}), "b": hand(*self.start)})

    def own(self, name):
        return self.shop.assembly.moved[name]

    def test_one_hand_holds_the_engine_and_the_other_slides_a_piston_up_out_of_it(self):
        self.hold_and_take("piston 4")
        self.move((2, 5, 1), 10)
        np.testing.assert_allclose(self.own("piston 4").position, (0, 5, 0), atol=1e-6)  # only along its cylinder
        self.move((2, 6, 1), 20)
        np.testing.assert_allclose(self.own("piston 4").position, (4, 11, 2), atol=1e-6)  # clear, and in the hand
        self.move((3, -11, 0), 20)
        np.testing.assert_allclose(self.own("piston 4").position, (7, 0, 2), atol=1e-6)  # and it stays free
        self.assertEqual(set(self.shop.assembly.moved), {"piston 4"})

    def test_coming_free_it_never_jumps(self):
        self.hold_and_take("flywheel")
        last = None
        for _ in range(120):
            self.move((0.06, 0.03, 0))
            at = self.shop.matrices()["flywheel"][:3, 3]
            if last is not None:
                self.assertLess(np.linalg.norm(at - last), 0.9 if _ < 25 else 0.35)
            last = at

    def test_a_piston_does_not_go_down_through_the_crank_or_out_of_the_side(self):
        self.hold_and_take("piston 1")
        self.move((-6, -4, 5), 10)
        np.testing.assert_allclose(self.own("piston 1").position, 0, atol=1e-6)

    def test_the_part_follows_its_hand_while_the_other_moves_the_engine(self):
        self.hold_and_take("piston 4")
        self.move((0, 12, 0), 20)
        before = self.at("piston 4")
        self.a = hand(-5, -2, 0)
        self.move((1, 0, 0))
        np.testing.assert_allclose(self.shop.pose.position, (-5, 0, 0), atol=1e-6)
        np.testing.assert_allclose(self.at("piston 4") - before, (1, 0, 0), atol=1e-6)

    def test_let_go_over_its_cylinder_it_goes_home_and_elsewhere_it_stays(self):
        for aside, home in ((1.5, True), (8, False)):
            with self.subTest(aside=aside):
                self.setUp()
                self.hold_and_take("piston 4")
                self.move((0, 12, 0), 20)
                self.move((aside, 0, 0), 8)
                self.move((0, -7, 0), 12)
                self.move((0, 0, 0), 8)
                self.assertEqual(self.shop.fits("piston 4"), home)
                for _ in range(25):
                    self.step({"a": self.a})
                self.assertEqual("piston 4" not in self.shop.assembly.moved, home)

    def test_with_a_part_out_one_hand_still_takes_the_whole(self):
        self.hold_and_take("piston 4")
        self.move((3, 14, 0), 20)
        for _ in range(8):
            self.move()
        for _ in range(20):
            self.step({})
        self.step({"a": self.a})
        self.assertEqual((self.shop.mode, self.shop.part), ("hold", None))
        self.step({})
        self.step({"b": hand(*self.over("piston 4"))})
        self.assertEqual(self.shop.part, "piston 4")

    def test_the_second_hand_beside_the_engine_still_resizes_it(self):
        self.start = np.array((BESIDE, 0, 0))
        self.a = hand(0, -2, 0)
        for _ in range(round(WORKSHOP_BOTH_S / DT) + 3):
            self.step({"a": self.a})
        self.move()
        self.move((10, 0, 0), 5)
        self.assertEqual(self.shop.held_parts(), [])
        self.assertGreater(self.shop.pose.scale, 1.2)

    def test_in_practice_it_is_one_piece(self):
        self.shop.solid = True
        self.a = hand(0, -2, 0)
        for _ in range(round(WORKSHOP_BOTH_S / DT) + 3):
            self.step({"a": self.a})
        self.step({"a": self.a, "b": hand(*self.over("piston 4"))})
        self.assertEqual(self.shop.held_parts(), [])

    def test_rolling_the_near_side_of_the_flywheel_turns_the_engine(self):
        self.hold_and_take("flywheel")
        piston = self.shop.matrices()["piston 1"][1, 3]
        self.move((0.1, -1.2, 0), 4)
        self.assertTrue(self.shop.cranking)
        self.move((0, -0.1, 0))
        before = self.shop.assembly.crank
        self.move((0, -4, 0), 10)
        turned = (self.shop.assembly.crank - before + 360) % 720 - 360
        seen = 4 * 62 / 50  # on the wheel, 12 cm behind the hand. Down at the near side is from up towards him
        self.assertAlmostEqual(turned, np.degrees(seen / 4.6), delta=2)
        self.assertNotIn("flywheel", self.shop.assembly.moved)
        self.assertLess(self.shop.matrices()["piston 1"][1, 3], piston - 0.3)

    def test_seen_end_on_the_hand_goes_round_the_flywheel_and_it_with_the_hand(self):
        self.shop.pose = Pose(np.zeros(3), about("y", -90), 1.0)
        middle = self.at("flywheel")
        self.assertGreater(middle[2], 10)  # it faces him
        self.a = hand(0, 8, 0)
        for _ in range(round(WORKSHOP_BOTH_S / DT) + 3):
            self.step({"a": self.a})

        def rim(degrees):
            return hand(*middle + 3.5 * np.array((np.cos(np.radians(degrees)), np.sin(np.radians(degrees)), 0)))
        for degrees in range(-40, 1, 4):
            self.step({"a": self.a, "b": rim(degrees)})
        self.assertTrue(self.shop.cranking)
        spoke, before = np.array((0, 0, 1.0)), self.shop.matrices()["flywheel"][:3, :3]
        for degrees in range(4, 121, 4):
            self.step({"a": self.a, "b": rim(degrees)})
        turn = Rotation.from_matrix(self.shop.matrices()["flywheel"][:3, :3] @ before.T).as_rotvec(degrees=True)
        np.testing.assert_allclose(turn, 120 * spoke, atol=3)

    def test_pulled_along_its_axle_a_wheel_comes_off_and_the_engine_does_not_turn(self):
        self.hold_and_take("flywheel")
        self.move((8, 0.5, 0), 20)
        self.assertEqual(self.shop.assembly.crank, 0)
        self.assertGreater(self.own("flywheel").position[0], 5)

    def test_a_flicked_flywheel_goes_on_and_dies_away(self):
        self.hold_and_take("flywheel")
        self.move((0, -8, 0), 8)
        self.step({"a": self.a})
        self.assertGreater(self.shop.speed, 200)
        for _ in range(round(8 / DT)):
            self.step({"a": self.a})
        self.assertEqual(self.shop.speed, 0)

    def test_the_hand_that_turns_it_goes_on_when_the_other_lets_go(self):
        self.hold_and_take("flywheel")
        self.move((0, -3, 0), 6)
        before = self.shop.assembly.crank
        self.move((0, -3, 0), 6, a=False)
        self.assertNotAlmostEqual(self.shop.assembly.crank, before)
        self.step({})
        self.assertEqual((self.shop.mode, self.shop.held_parts()), ("idle", []))

    def test_it_runs_until_stopped_and_taking_a_part_stops_it(self):
        workshop.act(self.shop, "run", 0.0, {})
        for _ in range(90):
            self.step({})
        self.assertGreater(self.shop.speed, 150)
        workshop.act(self.shop, "stop", 0.0, {})
        for _ in range(round(8 / DT)):
            self.step({})
        self.assertEqual(self.shop.speed, 0)
        workshop.act(self.shop, "run", 0.0, {})
        self.hold_and_take("piston 4")
        self.assertEqual((self.shop.rpm, self.shop.speed), (0, 0))

    def test_hold_and_ask(self):
        self.hold_and_take("piston 4")
        hands = {"a": self.a, "b": hand(*self.start)}
        self.assertIn("cylinder", workshop.act(self.shop, "what", self.now, hands))
        self.assertEqual(workshop.act(self.shop, "isolate", self.now, hands), "Only the piston 4")
        self.assertEqual(set(self.shop.matrices()), {"piston 4"})
        workshop.act(self.shop, "everything", self.now, hands)
        self.assertEqual(len(self.shop.matrices()), len(ENGINE))
        self.assertEqual(self.shop.held_parts(), ["piston 4"])

    def test_what_is_hidden_is_not_drawn_or_taken(self):
        for name in ("piston 4", "connecting rod 4"):
            workshop.act(self.shop, "hide", self.now, {}, name)
        self.assertNotIn("piston 4", self.shop.matrices())
        self.assertNotIn(self.shop.under_hand({"a": hand(*self.over("piston 4"))}), ("piston 4", "connecting rod 4"))
        self.shop.reset(self.now)
        self.assertIn("piston 4", self.shop.matrices())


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
