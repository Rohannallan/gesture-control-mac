"""The HUD draws only what was measured, and keeps an urgent card steady."""

import math
import random
import unittest
from types import SimpleNamespace

import numpy as np

from gesture_control.hud import HEIGHT, Hud, HudFacts, finite
from gesture_control.signals import Landmark
from v0_harness import OPEN, hand, run_v0, script

INTENT = (("engage", 0.9), ("select", 0.5), ("click", 0.1), ("scroll", 0.0), ("drag", 0.0))


def _facts(**changes):
    base = dict(vertical="control", camera_fps=30.0, processed_fps=29.0, infer_ms=None, latency_ms=None, tracks=0,
                clicks=0, double_clicks=0, mode="no hand", index_ratio=None, middle_ratio=None, control=False,
                clicking=True, drag=False, intent=INTENT)
    base.update(changes)
    return HudFacts(**base)


def _clock(*times):
    values = iter(times)
    return lambda: next(values)


def _frame():
    return np.random.default_rng(0).integers(0, 255, (480, 640, 3), dtype=np.uint8)


class Hud_(unittest.TestCase):
    def test_missing_values_draw_without_inventing_numbers(self):
        frame = _frame()
        before = frame.copy()
        shown = Hud(clock=_clock(0.0, 0.5)).render(frame, [], None, _facts(camera_fps=math.nan))
        self.assertEqual(shown.shape, (HEIGHT, 960, 3))
        np.testing.assert_array_equal(frame, before)  # the camera frame itself is left alone

    def test_a_hand_a_face_and_a_card_are_drawn(self):
        points = tuple(Landmark(0.5 + 0.01 * i, 0.6 - 0.01 * i, 0.0) for i in range(21))
        state = SimpleNamespace(track_id="hand_0", facts=SimpleNamespace(pinched=True, scrolling=False))
        face = ((0.5, 0.4), (0.5, 0.3), (0.5, 0.5), (0.45, 0.4), (0.55, 0.4))
        facts = _facts(face=face, person="someone I don't know", person_state="unknown", yaw=3.0,
                       index_ratio=0.1, middle_ratio=0.8, mode="pinch", recording=("demo", 10, 1),
                       context=("Ruby is listening.",))
        shown = Hud(clock=_clock(0.0, 5.0)).render(_frame(), [(points, state, True)], ("MOUSE CONTROL ON", (0, 0, 0)), facts)
        self.assertEqual(shown.shape, (HEIGHT, 960, 3))

    def test_nothing_glitches_while_an_urgent_card_shows(self):
        urgent = _facts(context=("URGENT: Chest pain", "  1. Sit down.", "  Source: card. Review"))
        calm = _facts(context=("Ruby is listening.",))
        for facts, same in ((urgent, True), (calm, False)):
            frame = _frame()
            # Past the intro and past the first glitch's latest start, so a glitch is due.
            one = Hud(clock=_clock(0.0, 9.5), rng=random.Random(1)).render(frame, [], None, facts)
            two = Hud(clock=_clock(0.0, 9.5), rng=random.Random(2)).render(frame, [], None, facts)
            self.assertEqual(np.array_equal(one, two), same)

    def test_the_app_shows_the_hud_and_h_switches_to_the_debug_view(self):
        run = run_v0(script((6, hand(**OPEN))), hud=True)
        self.assertEqual(run.shown.shape[0], HEIGHT)
        self.assertEqual(run.overlays, [])  # the debug view was not drawn
        switched = run_v0(script((6, hand(**OPEN))), keys={1: "h"}, hud=True)
        self.assertTrue(switched.overlays)
        self.assertEqual(switched.shown.shape[0], 480)

    def test_finite(self):
        self.assertIsNone(finite(None))
        self.assertIsNone(finite(math.nan))
        self.assertEqual(finite(0.0), 0.0)


if __name__ == "__main__":
    unittest.main()
