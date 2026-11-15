"""Smoothing and the pointer anchor, as V0 implements them."""

import unittest

import numpy as np

from v0_harness import OPEN, config, hand, live, pointer, script

from gesture_control import tracking


class OneEuroFilter(unittest.TestCase):
    def make(self):
        return tracking.OneEuro(config.SMOOTH_MIN_CUTOFF, config.SMOOTH_BETA)

    def test_first_sample_comes_back_unchanged(self):
        out = self.make()(np.array([0.3, 0.7]), 10.0)
        np.testing.assert_array_equal(out, [0.3, 0.7])

    def test_constant_input_stays_exactly_put(self):
        f = self.make()
        for i in range(30):
            out = f(np.array([0.4, 0.6]), 10.0 + i / 30)
        np.testing.assert_allclose(out, [0.4, 0.6], atol=1e-12)

    def test_noise_on_a_still_hand_is_reduced(self):
        rng = np.random.default_rng(1)
        f = self.make()
        noisy = 0.5 + rng.normal(0, 0.001, size=(300, 2))  # about 1 px of jitter
        out = np.array([f(x, 10.0 + i / 30) for i, x in enumerate(noisy)])
        self.assertLess(out[30:].std(), 0.75 * noisy[30:].std())

    def test_fast_movement_is_followed_closely(self):
        f = self.make()
        for i in range(60):  # one screen-width per second
            x = np.array([i / 60, 0.5])
            out = f(x, 10.0 + i / 60)
        self.assertLess(abs(out[0] - x[0]), 0.02)

    def test_reset_forgets_the_previous_position(self):
        f = self.make()
        f(np.array([0.1, 0.1]), 10.0)
        f.reset()
        np.testing.assert_array_equal(f(np.array([0.9, 0.9]), 10.5), [0.9, 0.9])

    def test_repeated_timestamp_does_not_blow_up(self):
        f = self.make()
        f(np.array([0.1, 0.1]), 10.0)
        out = f(np.array([0.2, 0.2]), 10.0)
        self.assertTrue(np.all(np.isfinite(out)))


class PointerAnchor(unittest.TestCase):
    """Fingertip steers while the hand is open; the knuckle takes over as a pinch closes."""

    def assertNear(self, a, b, tol=0.05):
        self.assertIsNotNone(a)
        self.assertLess(max(abs(a[0] - b[0]), abs(a[1] - b[1])), tol, f"{a} != {b}")

    def test_open_steady_hand_points_with_the_fingertip(self):
        pose = hand(at=(0.4, 0.6), **OPEN)
        run = live(script((10, pose)))
        self.assertNear(run.cursor_at(run.offset + 9), pointer(pose))

    def test_fingertip_curl_below_the_freeze_ratio_does_not_move_the_cursor(self):
        still = hand(at=(0.5, 0.6), **OPEN)
        closing = hand(at=(0.5, 0.6), index=0.35, middle=1.2, curl=(0, 40))  # tip drops 40 px
        run = live(script((10, still), (10, closing)))
        self.assertEqual(set(run.states), {"open"})  # 0.35 is not yet a pinch
        self.assertNear(run.cursor_at(run.offset + 19), pointer(still))

    def test_same_curl_with_an_open_hand_moves_the_cursor_gradually(self):
        still = hand(at=(0.5, 0.6), **OPEN)
        curled = hand(at=(0.5, 0.6), curl=(0, 40), **OPEN)
        run = live(script((10, still), (90, curled)))
        y0, y1 = pointer(still)[1], pointer(curled)[1]
        after_one = run.cursor_at(run.offset + 10)[1]
        self.assertGreater(after_one, y0 + 1)  # already moving...
        self.assertLess(after_one, y1 - 20)  # ...but trailing the fingertip
        self.assertNear(run.cursor_at(run.offset + 99), pointer(curled), tol=1.0)

    def test_moving_the_hand_while_a_pinch_closes_still_moves_the_cursor(self):
        a = hand(at=(0.3, 0.6), index=0.35, middle=1.2)
        b = hand(at=(0.6, 0.6), index=0.35, middle=1.2)
        run = live(script((10, a), (60, b)))
        self.assertNear(run.cursor_at(run.offset + 69), pointer(b), tol=1.0)

    def test_scroll_pinch_also_freezes_the_fingertip_offset(self):
        still = hand(at=(0.5, 0.6), **OPEN)
        closing = hand(at=(0.5, 0.6), index=1.0, middle=0.35, curl=(0, 40))
        run = live(script((10, still), (10, closing)))
        self.assertNear(run.cursor_at(run.offset + 19), pointer(still))

    def test_freeze_ratio_is_the_boundary(self):
        still = hand(at=(0.5, 0.6), **OPEN)
        just_above = hand(at=(0.5, 0.6), index=0.41, middle=1.2, curl=(0, 40))
        run = live(script((10, still), (10, just_above)))
        self.assertGreater(run.cursor_at(run.offset + 19)[1], pointer(still)[1] + 20)


if __name__ == "__main__":
    unittest.main()
