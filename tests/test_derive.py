"""Level 2 signals: movement, micro-motion and two-hand relations, on trajectories with known answers."""

import math
import unittest

from v0_harness import CLICK, OPEN, SCROLL, config, hand

from gesture_control import derive
from gesture_control.signals import CameraFrameMeta, HandObservation, Landmark, RawSignalFrame, to_ns

W, H, FPS = 640, 480, 30.0


def observation(track_id, at, scale=1.0, **pose):
    points = hand(at=at, **(pose or OPEN))
    cx, cy = points[config.POINTER_BASE][:2]  # grow or shrink the hand about its index knuckle
    landmarks = tuple(Landmark(cx + (x - cx) * scale, cy + (y - cy) * scale, 0.0) for x, y, _ in points)
    return HandObservation(track_id, 0, None, None, 1.0, landmarks, None, True)


def raw(t, *hands):
    return RawSignalFrame(1, CameraFrameMeta(0, to_ns(t), W, H, FPS, "test", True), to_ns(t), tuple(hands), None, None, None)


def run(path, seconds, scale=lambda t: 1.0, start=5.0, **pose):
    """Derived signals for one hand following path(t) -> (x, y) for `seconds`, one per frame."""
    deriver, out = derive.SignalDeriver(), []
    for i in range(round(seconds * FPS) + 1):
        t = i / FPS
        out.append(deriver.update(raw(start + t, observation("hand_0", path(t), scale(t), **pose))).hands[0])
    return out


def still(t):
    return (0.5, 0.5)


def wobble(amplitude, hz, base=still):
    """`base` with a side-to-side oscillation added."""
    return lambda t: (base(t)[0] + amplitude * math.sin(2 * math.pi * hz * t), base(t)[1])


def rightward(speed):
    return lambda t: (0.2 + speed * t, 0.5)


class Movement(unittest.TestCase):
    def test_velocity_is_screen_fractions_per_second(self):
        last = run(lambda t: (0.2 + 0.3 * t, 0.6 - 0.1 * t), 0.5)[-1]
        self.assertAlmostEqual(last.velocity_x, 0.3, places=6)
        self.assertAlmostEqual(last.velocity_y, -0.1, places=6)
        self.assertAlmostEqual(last.speed, math.hypot(0.3, 0.1), places=6)

    def test_direction_is_the_unit_vector_of_the_velocity(self):
        last = run(lambda t: (0.2 + 0.3 * t, 0.2 + 0.4 * t), 0.5)[-1]
        self.assertAlmostEqual(last.direction_x, 0.6, places=6)
        self.assertAlmostEqual(last.direction_y, 0.8, places=6)

    def test_acceleration_is_the_change_of_velocity(self):
        last = run(lambda t: (0.2 + 0.5 * 0.8 * t * t, 0.5), 0.5)[-1]
        self.assertAlmostEqual(last.acceleration_x, 0.8, places=5)
        self.assertAlmostEqual(last.acceleration_y, 0.0, places=5)

    def test_a_hand_that_is_not_moving_has_speed_zero_and_no_direction(self):
        last = run(still, 0.5)[-1]
        self.assertEqual((last.speed, last.direction_x, last.direction_y), (0.0, None, None))

    def test_the_first_frames_have_no_rates_rather_than_made_up_ones(self):
        first, second, third = run(rightward(0.3), 0.1)[:3]
        self.assertEqual((first.velocity_x, first.speed, first.acceleration_x), (None, None, None))
        self.assertIsNotNone(second.velocity_x)
        self.assertIsNone(second.acceleration_x)
        self.assertIsNotNone(third.acceleration_x)

    def test_the_control_point_is_always_there_and_is_the_raw_position(self):
        out = run(wobble(0.01, 5.0), 1.0)
        for i, signals in enumerate(out):
            self.assertAlmostEqual(signals.control_point_x, 0.5 + 0.01 * math.sin(2 * math.pi * 5.0 * i / FPS), places=6)

    def test_a_gap_in_tracking_starts_the_history_again(self):
        deriver = derive.SignalDeriver()
        for i in range(31):
            deriver.update(raw(5.0 + i / FPS, observation("hand_0", (0.5, 0.5))))
        after_gap = deriver.update(raw(6.5, observation("hand_0", (0.9, 0.5)))).hands[0]  # 0.5 s unseen, far away
        self.assertEqual((after_gap.velocity_x, after_gap.directional_persistence, after_gap.stability_radius), (None, None, None))

    def test_the_same_frames_give_the_same_signals(self):
        self.assertEqual(run(wobble(0.004, 6.0, rightward(0.1)), 1.5), run(wobble(0.004, 6.0, rightward(0.1)), 1.5))


class DirectionalPersistence(unittest.TestCase):
    def test_steady_travel_is_one(self):
        self.assertAlmostEqual(run(rightward(0.3), 1.0)[-1].directional_persistence, 1.0, places=6)

    def test_oscillation_about_one_spot_is_near_zero(self):
        self.assertLess(run(wobble(0.01, 5.0), 1.0)[-1].directional_persistence, 0.1)

    def test_travel_with_a_wobble_is_still_far_more_persistent_than_the_wobble_alone(self):
        travelling = run(wobble(0.003, 5.0, rightward(0.3)), 1.0)[-1].directional_persistence
        on_the_spot = run(wobble(0.003, 5.0), 1.0)[-1].directional_persistence
        self.assertGreater(travelling, 0.8)
        self.assertGreater(travelling, 5 * on_the_spot)

    def test_it_stays_between_zero_and_one(self):
        for signals in run(wobble(0.02, 3.0, rightward(0.1)), 2.0):
            if signals.directional_persistence is not None:
                self.assertTrue(0.0 <= signals.directional_persistence <= 1.0 + 1e-9)

    def test_it_is_absent_until_the_window_is_nearly_full(self):
        out = run(rightward(0.3), 1.0)
        need = math.ceil(config.WINDOW_FILL * config.MOTION_WINDOW_S * FPS)
        self.assertTrue(all(s.directional_persistence is None for s in out[:need]))
        self.assertIsNotNone(out[need + 1].directional_persistence)

    def test_a_perfectly_still_hand_has_none(self):
        self.assertIsNone(run(still, 1.0)[-1].directional_persistence)  # no path to take a ratio of


class MicroMotion(unittest.TestCase):
    def test_a_perfectly_still_hand_measures_zero_with_no_frequency(self):
        last = run(still, 1.5)[-1]
        self.assertEqual((last.micro_motion_rms, last.micro_motion_peak_to_peak, last.stability_radius), (0.0, 0.0, 0.0))
        self.assertIsNone(last.dominant_micro_motion_hz)

    def test_an_oscillation_is_measured_in_size_axis_and_frequency(self):
        last = run(wobble(0.004, 5.0), 1.5)[-1]
        self.assertAlmostEqual(last.micro_motion_rms, 0.004 / math.sqrt(2), delta=0.0003)
        self.assertAlmostEqual(last.micro_motion_x_rms, last.micro_motion_rms, places=9)
        self.assertAlmostEqual(last.micro_motion_y_rms, 0.0, places=9)
        self.assertAlmostEqual(last.micro_motion_peak_to_peak, 0.008, delta=0.0012)
        self.assertAlmostEqual(last.dominant_micro_motion_hz, 5.0, delta=0.5)  # bins are about 1 Hz apart

    def test_frequencies_are_told_apart_to_the_nearest_hertz(self):
        for hz in (2.0, 4.0, 8.0, 11.0):
            self.assertAlmostEqual(run(wobble(0.004, hz), 1.5)[-1].dominant_micro_motion_hz, hz, delta=0.5, msg=hz)

    def test_the_stability_radius_follows_the_amplitude(self):
        small, large = (run(wobble(a, 5.0), 1.5)[-1].stability_radius for a in (0.002, 0.012))
        self.assertAlmostEqual(large / small, 6.0, delta=0.01)
        self.assertGreater(small, 0.0015)
        self.assertLessEqual(small, 0.002 + 1e-9)  # most of the window lies within the amplitude

    def test_one_stray_frame_does_not_set_the_stability_radius(self):
        def path(t):
            x, y = wobble(0.002, 5.0)(t)
            return (x + 0.05, y) if abs(t - 1.2) < 1e-6 else (x, y)  # a single-frame glitch

        clean, glitched = run(wobble(0.002, 5.0), 1.5)[-1], run(path, 1.5)[-1]
        self.assertGreater(glitched.micro_motion_peak_to_peak, 10 * clean.micro_motion_peak_to_peak)
        self.assertLess(glitched.stability_radius, 2.5 * clean.stability_radius)

    def test_steady_travel_is_not_micro_motion(self):
        last = run(rightward(0.3), 1.5)[-1]
        self.assertLess(last.micro_motion_rms, 1e-9)
        self.assertLess(last.stability_radius, 1e-9)

    def test_an_oscillation_is_still_measured_while_the_hand_travels(self):
        on_the_spot, travelling = run(wobble(0.004, 5.0), 1.5)[-1], run(wobble(0.004, 5.0, rightward(0.3)), 1.5)[-1]
        self.assertAlmostEqual(travelling.micro_motion_rms, on_the_spot.micro_motion_rms, delta=0.0002)
        self.assertAlmostEqual(travelling.dominant_micro_motion_hz, 5.0, delta=0.5)

    def test_it_is_absent_until_a_second_of_history_is_nearly_full(self):
        out = run(wobble(0.004, 5.0), 1.5)
        need = math.ceil(config.WINDOW_FILL * config.MICRO_WINDOW_S * FPS)
        self.assertTrue(all(s.micro_motion_rms is None and s.dominant_micro_motion_hz is None for s in out[:need]))
        self.assertIsNotNone(out[need + 1].micro_motion_rms)

    def test_uneven_frame_times_do_not_break_the_frequency_estimate(self):
        deriver, t, last = derive.SignalDeriver(), 5.0, None
        for i in range(60):
            t += (1 / FPS) * (1.5 if i % 7 == 0 else 1.0)  # a skipped half-frame now and then
            x = 0.5 + 0.004 * math.sin(2 * math.pi * 4.0 * t)
            last = deriver.update(raw(t, observation("hand_0", (x, 0.5)))).hands[0]
        self.assertAlmostEqual(last.dominant_micro_motion_hz, 4.0, delta=0.6)


class SizeAndFingers(unittest.TestCase):
    def test_a_hand_coming_closer_reads_as_approaching(self):
        last = run(still, 1.0, scale=lambda t: math.exp(0.8 * t))[-1]  # growing 80% of its size per second
        self.assertAlmostEqual(last.approach_velocity, 0.8, places=4)
        self.assertEqual((last.approaching, last.receding), (True, False))
        self.assertLess(last.relative_distance, run(still, 1.0)[-1].relative_distance)

    def test_a_hand_moving_away_reads_as_receding(self):
        last = run(still, 1.0, scale=lambda t: math.exp(-0.8 * t))[-1]
        self.assertEqual((last.approaching, last.receding), (False, True))

    def test_a_hand_holding_its_distance_is_neither(self):
        last = run(rightward(0.3), 1.0)[-1]
        self.assertAlmostEqual(last.approach_velocity, 0.0, places=6)
        self.assertEqual((last.approaching, last.receding), (False, False))

    def test_relative_distance_is_frame_heights_per_hand(self):
        last = run(still, 0.2)[-1]
        self.assertAlmostEqual(last.hand_scale, 100.0 / H, places=6)
        self.assertAlmostEqual(last.relative_distance, H / 100.0, places=5)

    def test_finger_extension_compares_the_tip_with_the_middle_joint(self):
        def points(curled):
            p = [Landmark(0.5, 0.9, 0.0)] * 21  # everything at the wrist to start with
            for tip, joint in derive.FINGERS:
                p[joint] = Landmark(0.5, 0.6, 0.0)
                p[tip] = Landmark(0.5, 0.75 if tip in curled else 0.4, 0.0)
            return tuple(p)

        seen = HandObservation("hand_0", 0, None, None, 1.0, points(curled={12, 20}), None, True)
        got = derive.SignalDeriver().update(raw(5.0, seen)).hands[0]
        self.assertEqual((got.index_extended, got.middle_extended, got.ring_extended, got.little_extended),
                         (True, False, True, False))


class TwoHands(unittest.TestCase):
    def run_two(self, path_a, path_b, seconds, pose_a=OPEN, pose_b=OPEN):
        deriver, out = derive.SignalDeriver(), []
        for i in range(round(seconds * FPS) + 1):
            t = i / FPS
            out.append(deriver.update(raw(5.0 + t, observation("hand_0", path_a(t), **pose_a),
                                          observation("hand_1", path_b(t), **pose_b))).two_hand)
        return out

    def test_one_hand_alone_has_no_two_hand_signals(self):
        self.assertIsNone(derive.SignalDeriver().update(raw(5.0, observation("hand_0", (0.5, 0.5)))).two_hand)

    def test_distance_between_the_hands_is_in_frame_heights(self):
        last = self.run_two(lambda t: (0.25, 0.5), lambda t: (0.75, 0.5), 0.2)[-1]
        left, top, right, bottom = config.ACTIVE_REGION
        self.assertAlmostEqual(last.inter_hand_distance, 0.5 * (right - left) * W / H, places=6)
        self.assertEqual((last.hand_a_track_id, last.hand_b_track_id), ("hand_0", "hand_1"))

    def test_hands_closing_have_a_negative_distance_rate(self):
        closing = self.run_two(lambda t: (0.2 + 0.1 * t, 0.5), lambda t: (0.8 - 0.1 * t, 0.5), 0.5)[-1]
        left, _, right, _ = config.ACTIVE_REGION
        self.assertAlmostEqual(closing.inter_hand_distance_velocity, -0.2 * (right - left) * W / H, places=5)
        parting = self.run_two(lambda t: (0.4 - 0.1 * t, 0.5), lambda t: (0.6 + 0.1 * t, 0.5), 0.5)[-1]
        self.assertGreater(parting.inter_hand_distance_velocity, 0)

    def test_hands_moving_the_same_way_are_in_synchrony(self):
        last = self.run_two(lambda t: (0.2 + 0.2 * t, 0.4), lambda t: (0.6 + 0.2 * t, 0.6), 1.0)[-1]
        self.assertAlmostEqual(last.motion_synchrony, 1.0, places=6)
        self.assertAlmostEqual(last.moving_together_score, 1.0, places=6)

    def test_hands_moving_opposite_ways_are_not(self):
        last = self.run_two(lambda t: (0.2 + 0.2 * t, 0.5), lambda t: (0.8 - 0.2 * t, 0.5), 1.0)[-1]
        self.assertAlmostEqual(last.motion_synchrony, -1.0, places=6)
        self.assertAlmostEqual(last.moving_together_score, 0.0, places=6)

    def test_one_hand_still_and_one_moving(self):
        last = self.run_two(lambda t: (0.2, 0.5), lambda t: (0.6 + 0.2 * t, 0.5), 1.0)[-1]
        self.assertIsNone(last.motion_synchrony)  # a hand that did not move has no direction to compare
        self.assertAlmostEqual(last.moving_together_score, 0.0, places=6)

    def test_both_hands_still_have_neither_score(self):
        last = self.run_two(lambda t: (0.2, 0.5), lambda t: (0.6, 0.5), 1.0)[-1]
        self.assertEqual((last.motion_synchrony, last.moving_together_score), (None, None))

    def test_simultaneous_pinches_are_read_from_both_hands_geometry(self):
        both = self.run_two(still, lambda t: (0.8, 0.5), 0.1, CLICK, CLICK)[-1]
        one = self.run_two(still, lambda t: (0.8, 0.5), 0.1, CLICK, OPEN)[-1]
        scroll = self.run_two(still, lambda t: (0.8, 0.5), 0.1, SCROLL, SCROLL)[-1]
        self.assertEqual((both.simultaneous_index_pinch, both.simultaneous_middle_pinch), (True, False))
        self.assertEqual((one.simultaneous_index_pinch, scroll.simultaneous_middle_pinch), (False, True))


if __name__ == "__main__":
    unittest.main()
