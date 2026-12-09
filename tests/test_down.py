"""The floor and down (real-world plan P3): bodies placed on a floor, seen by cameras at any height and tilt."""

import math
import random
import unittest

from emergency import zones
from emergency.down import LOW, LYING, UPRIGHT, DownWatch, height, posture
from emergency.floor import Floor, fit, upright_sample
from gesture_control.config import DOWN_HOLD_S, DOWN_UP_HOLD_S, FLOOR_MIN_SAMPLES

SIZE = (1280, 720)
DESK = Floor(*SIZE, 900.0, math.radians(5), 0.9)  # a webcam on a desk, a little down
CORNER = Floor(*SIZE, 700.0, math.radians(35), 1.7)  # high in a corner, looking down

# Heights of COCO's 17 points for a body, in head heights (nose = 1), and where they lie along the
# body (forward, across) from the feet. Standing: everything above the feet.
_STANDING = [(1.0, 0, 0), (1.03, 0, -0.03), (1.03, 0, 0.03), (1.0, 0, -0.07), (1.0, 0, 0.07),
             (0.86, 0, -0.13), (0.86, 0, 0.13), (0.66, 0, -0.16), (0.66, 0, 0.16), (0.5, 0, -0.17),
             (0.5, 0, 0.17), (0.55, 0, -0.09), (0.55, 0, 0.09), (0.3, 0, -0.08), (0.3, 0, 0.08),
             (0.04, 0, -0.08), (0.04, 0, 0.08)]
# Sitting on a chair: feet on the floor, knees forward of the hips, seat at 0.3.
_SITTING = [(0.74, -0.25, 0), (0.77, -0.25, -0.03), (0.77, -0.25, 0.03), (0.74, -0.25, -0.07),
            (0.74, -0.25, 0.07), (0.6, -0.28, -0.13), (0.6, -0.28, 0.13), (0.42, -0.25, -0.16),
            (0.42, -0.25, 0.16), (0.36, -0.05, -0.12), (0.36, -0.05, 0.12), (0.3, -0.3, -0.09),
            (0.3, -0.3, 0.09), (0.32, 0.0, -0.08), (0.32, 0.0, 0.08), (0.04, 0.02, -0.08), (0.04, 0.02, 0.08)]


def _lying(along):
    """Lying on the floor, feet at the origin, the head `along` (a unit floor direction)."""
    reach = [1.0, 1.03, 1.03, 1.0, 1.0, 0.86, 0.86, 0.66, 0.66, 0.5, 0.5, 0.55, 0.55, 0.3, 0.3, 0.04, 0.04]
    side = [0, -0.03, 0.03, -0.07, 0.07, -0.13, 0.13, -0.16, 0.16, -0.17, 0.17, -0.09, 0.09, -0.08, 0.08, -0.08, 0.08]
    ahead, across = along
    return [(0.12, r * ahead - s * across, r * across + s * ahead) for r, s in zip(reach, side)]


def seen(floor, body, across, ahead, hidden=()):
    """The 17 picture points [u, v, score] of `body` with its feet at (across, ahead) on the floor."""
    points = []
    for index, (up, forward, sideways) in enumerate(body):
        u, v = floor.to_picture(across + sideways, up, ahead + forward)
        points.append([u, v, 0.0 if index in hidden else 0.9])
    return points


class TheFloor(unittest.TestCase):
    def test_a_point_on_the_floor_comes_back_where_it_was(self):
        for floor in (DESK, CORNER):
            u, v = floor.to_picture(0.4, 0.0, 3.0)
            self.assertAlmostEqual(floor.floor_distance(v), 3.0, places=6)
            u, v = floor.to_picture(0.4, 0.7, 3.0)
            self.assertAlmostEqual(floor.height_above(v, 3.0), 0.7, places=6)

    def test_above_the_horizon_is_not_on_the_floor(self):
        self.assertIsNone(DESK.floor_distance(0))

    def test_walking_people_give_back_the_camera(self):
        random.seed(3)
        for floor in (DESK, CORNER):
            samples = []
            for _ in range(80):
                points = seen(floor, [(up * random.gauss(1, 0.05), f, s) for up, f, s in _STANDING],
                              random.uniform(-1.2, 1.2), random.uniform(2.0, 5.0))
                points = [[u + random.gauss(0, 2), v + random.gauss(0, 2), score] for u, v, score in points]
                sample = upright_sample(points, SIZE)
                if sample is not None:
                    samples.append(sample)
            found, error = fit(samples, SIZE)
            self.assertAlmostEqual(math.degrees(found.tilt), math.degrees(floor.tilt), delta=3)
            self.assertAlmostEqual(found.camera_height, floor.camera_height, delta=0.12 * floor.camera_height)
            self.assertLess(error, 0.08)

    def test_too_few_standing_moments_give_no_floor(self):
        self.assertIsNone(fit([(640, 600, 640, 300)] * (FLOOR_MIN_SAMPLES - 1), SIZE))

    def test_only_standing_counts_as_a_measuring_stick(self):
        self.assertIsNotNone(upright_sample(seen(DESK, _STANDING, 0, 3), SIZE))
        self.assertIsNone(upright_sample(seen(DESK, _SITTING, 0, 3), SIZE))
        self.assertIsNone(upright_sample(seen(CORNER, _lying((0, 1)), 0, 3), SIZE))
        self.assertIsNone(upright_sample(seen(DESK, _STANDING, 0, 3, hidden=(15, 16)), SIZE))


class Postures(unittest.TestCase):
    def posture_of(self, floor, body, across=0.3, ahead=3.0, hidden=()):
        measured = height(seen(floor, body, across, ahead, hidden), floor)
        return posture(None if measured is None else measured / 1.0)

    def test_standing_sitting_and_lying_from_a_desk_and_a_corner(self):
        for floor in (DESK, CORNER):
            self.assertEqual(self.posture_of(floor, _STANDING), UPRIGHT)
            self.assertEqual(self.posture_of(floor, _SITTING), LOW)
            self.assertEqual(self.posture_of(floor, _lying((0, 1))), LYING)  # across the picture
        self.assertEqual(self.posture_of(DESK, _lying((1, 0)), ahead=2.5), LYING)  # head away from a low camera
        self.assertEqual(self.posture_of(CORNER, _lying((1, 0)), ahead=4.0), LYING)  # and from a high one, further off

    def test_lying_head_toward_the_camera_reads_lying(self):
        self.assertEqual(self.posture_of(CORNER, _lying((-1, 0)), ahead=4.0), LYING)

    def test_known_limit_feet_toward_a_close_high_camera_reads_low_not_lying(self):
        # The head, far along the floor, shows high in the picture: the same as sitting. Written
        # in down.py; a second camera from the side covers it.
        for ahead in (1.5, 2.5):
            self.assertEqual(self.posture_of(CORNER, _lying((1, 0)), ahead=ahead), LOW)

    def test_no_feet_or_no_head_is_unavailable_never_low(self):
        self.assertIsNone(self.posture_of(DESK, _STANDING, hidden=(15, 16)))
        self.assertIsNone(self.posture_of(DESK, _STANDING, hidden=(0, 1, 2, 3, 4)))
        self.assertIsNone(height(None, DESK))


SOFA = {"kind": "sofa", "polygon": [[0, 0], [1280, 0], [1280, 720], [0, 720]], "source": "drawn", "confirmed": True}
STEP = 0.2


class Episodes(unittest.TestCase):
    def run_through(self, watch, frames, start=0.0):
        for index, body in enumerate(frames):
            points = None if body is None else seen(CORNER, body, 0.3, 3.0)
            watch.step(1, points, start + index * STEP)
        return start + len(frames) * STEP

    def down_for(self, seconds):
        return [_lying((0, 1))] * int(seconds / STEP)

    def test_lying_on_the_floor_opens_an_episode_after_the_hold(self):
        watch = DownWatch(CORNER)
        self.run_through(watch, [_STANDING] * 10 + self.down_for(DOWN_HOLD_S - 1))
        self.assertEqual(watch.episodes, [])
        self.run_through(watch, self.down_for(2), start=10 * STEP + DOWN_HOLD_S - 1)
        self.assertEqual(len(watch.episodes), 1)
        episode = watch.episodes[0]
        self.assertAlmostEqual(episode["went_down_s"], STEP, places=6)
        self.assertIsNone(episode["end"])

    def test_never_seen_standing_has_no_speed(self):
        watch = DownWatch(CORNER)
        self.run_through(watch, self.down_for(DOWN_HOLD_S + 1))
        self.assertIsNone(watch.episodes[0]["went_down_s"])

    def test_getting_up_ends_it_after_the_up_hold(self):
        watch = DownWatch(CORNER)
        end = self.run_through(watch, self.down_for(DOWN_HOLD_S + 1))
        self.run_through(watch, [_SITTING] * int((DOWN_UP_HOLD_S + 1) / STEP), start=end)
        self.assertIsNotNone(watch.episodes[0]["end"])

    def test_lying_in_a_confirmed_rest_zone_is_not_down(self):
        watch = DownWatch(CORNER, [SOFA])
        self.run_through(watch, self.down_for(DOWN_HOLD_S * 2))
        self.assertEqual(watch.episodes, [])

    def test_an_unconfirmed_zone_hides_nothing(self):
        watch = DownWatch(CORNER, [dict(SOFA, confirmed=False, source="proposed")])
        self.run_through(watch, self.down_for(DOWN_HOLD_S + 1))
        self.assertEqual(len(watch.episodes), 1)

    def test_sitting_for_long_is_never_down(self):
        watch = DownWatch(CORNER)
        self.run_through(watch, [_SITTING] * int(DOWN_HOLD_S * 5 / STEP))
        self.assertEqual(watch.episodes, [])

    def test_unseen_frames_neither_open_nor_end_an_episode(self):
        watch = DownWatch(CORNER)
        end = self.run_through(watch, self.down_for(DOWN_HOLD_S + 1))
        self.run_through(watch, [None] * int((DOWN_UP_HOLD_S + 5) / STEP), start=end)
        self.assertIsNone(watch.episodes[0]["end"])
        watch = DownWatch(CORNER)
        self.run_through(watch, [None] * int(DOWN_HOLD_S * 2 / STEP))
        self.assertEqual(watch.episodes, [])

    def test_each_person_is_their_own(self):
        watch = DownWatch(CORNER)
        for index in range(int((DOWN_HOLD_S + 1) / STEP)):
            watch.step(1, seen(CORNER, _lying((0, 1)), 0.3, 3.0), index * STEP)
            watch.step(2, seen(CORNER, _STANDING, -0.8, 3.5), index * STEP)
        self.assertEqual([episode["track"] for episode in watch.episodes], [1])


class Zones(unittest.TestCase):
    def test_a_point_inside_a_confirmed_rest_zone(self):
        self.assertEqual(zones.rest_zone([SOFA], (100, 100)), "sofa")
        self.assertIsNone(zones.rest_zone([dict(SOFA, confirmed=False)], (100, 100)))
        self.assertIsNone(zones.rest_zone([dict(SOFA, kind="chair")], (100, 100)))
        self.assertIsNone(zones.rest_zone([SOFA], None))


if __name__ == "__main__":
    unittest.main()
