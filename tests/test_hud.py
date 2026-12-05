"""The HUD: layers on command, only what was measured, and the safety parts always shown."""

import unittest
from types import SimpleNamespace

import numpy as np

from gesture_control.face_id import Person
from gesture_control.hud import HEIGHT, MENU_S, TAB, Hud, HudFacts
from gesture_control.layers import LAYERS, PRESETS, Layers
from gesture_control.signals import Landmark
from v0_harness import OPEN, hand, run_v0, script

FACE = ((0.5, 0.4), (0.5, 0.3), (0.5, 0.5), (0.45, 0.4), (0.55, 0.4))


def _facts(**changes):
    base = dict(vertical="control", fps=29.0, ruby="listening")
    base.update(changes)
    return HudFacts(**base)


ABOVE_LAYER_LINE = slice(0, HEIGHT - 60)  # the bottom line names the layers that are on


def _frame():
    return np.random.default_rng(0).integers(0, 255, (480, 640, 3), dtype=np.uint8)


def _hand_view():
    points = tuple(Landmark(0.5 + 0.01 * i, 0.6 - 0.01 * i, 0.0) for i in range(21))
    facts = SimpleNamespace(pinched=True, scrolling=False, settling=False, scroll_live=False)
    return points, SimpleNamespace(track_id="hand_0", facts=facts, seen=True, holding=False, dragging=False), True


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


class LayerSwitching(unittest.TestCase):
    def test_presets_cycle_and_a_changed_preset_reads_custom(self):
        layers = Layers()
        self.assertEqual(layers.shown(), PRESETS[0][1])
        self.assertEqual(layers.cycle(), PRESETS[1][0])
        self.assertEqual(layers.shown(), PRESETS[1][1])
        layers.toggle("face")
        self.assertEqual(layers.preset_name, "custom")
        layers.preset("clear")
        self.assertEqual(layers.shown(), frozenset())

    def test_the_menu_opens_switches_a_layer_and_closes(self):
        clock, layers = Clock(), Layers()
        hud = Hud(layers, clock)
        self.assertFalse(hud.key(ord("f")))  # without the menu, f is not the HUD's
        self.assertTrue(hud.key(ord("l")))
        self.assertTrue(hud.key(ord("f")))
        self.assertNotIn("face", layers.shown())
        clock.now += MENU_S + 0.1  # the menu has closed itself
        self.assertFalse(hud.key(ord("p")))
        self.assertIn("profile", layers.shown())

    def test_q_always_reaches_the_app_and_tab_cycles(self):
        layers = Layers()
        hud = Hud(layers, Clock())
        hud.key(ord("l"))
        self.assertFalse(hud.key(ord("q")))
        self.assertTrue(hud.key(TAB))
        self.assertEqual(layers.preset_name, PRESETS[1][0])


class Drawing(unittest.TestCase):
    def test_every_layer_and_none_draw_and_leave_the_camera_frame_alone(self):
        facts = _facts(face=FACE, face_mesh=FACE, person=Person("p", "named", "Rohan", 0.7), posture="sitting",
                       yaw=3.0, pitch=-2.0, handedness=(("hand_0", "Right"),), recording=("demo", 10, 1),
                       context=("Lab: watching",))
        for on in (LAYERS, ()):
            frame = _frame()
            before = frame.copy()
            shown = Hud(Layers(on), Clock()).render(frame, [_hand_view()], ("MOUSE CONTROL ON", None), facts)
            self.assertEqual(shown.shape, (HEIGHT, 960, 3))
            np.testing.assert_array_equal(frame, before)

    def test_a_layer_switched_off_draws_nothing_of_its_own(self):
        facts = _facts(face=FACE, face_mesh=FACE)
        without = Hud(Layers(()), Clock()).render(_frame(), [], None, facts)
        with_face = Hud(Layers({"face"}), Clock()).render(_frame(), [], None, facts)
        self.assertFalse(np.array_equal(without, with_face))
        unseen = Hud(Layers({"face"}), Clock()).render(_frame(), [], None, _facts())  # no face: nothing drawn
        empty = Hud(Layers(()), Clock()).render(_frame(), [], None, _facts())
        np.testing.assert_array_equal(unseen[ABOVE_LAYER_LINE], empty[ABOVE_LAYER_LINE])

    def test_mouse_control_and_an_urgent_card_show_with_every_layer_off(self):
        clear = Hud(Layers(()), Clock())
        plain = clear.render(_frame(), [], None, _facts())
        banner = clear.render(_frame(), [], ("MOUSE CONTROL ON", None), _facts())
        card = clear.render(_frame(), [], None, _facts(context=("URGENT: Chest pain", "  1. Sit down.")))
        self.assertFalse(np.array_equal(plain, banner))
        self.assertFalse(np.array_equal(plain, card))

    def test_no_card_without_face_recognition(self):
        on = Hud(Layers({"profile"}), Clock()).render(_frame(), [], None, _facts(face=FACE))
        off = Hud(Layers(()), Clock()).render(_frame(), [], None, _facts(face=FACE))
        np.testing.assert_array_equal(on[ABOVE_LAYER_LINE], off[ABOVE_LAYER_LINE])


OUTLINE = ((0.3, 0.2), (0.7, 0.2), (0.8, 0.9), (0.2, 0.9))


class BodyAsData(unittest.TestCase):
    def test_particles_need_the_silhouette_and_ascii_fills_the_picture_without_one(self):
        def render(on, outline):
            return Hud(Layers(on), Clock()).render(_frame(), [], None, _facts(outline=outline))[ABOVE_LAYER_LINE]

        plain = render((), None)
        self.assertFalse(np.array_equal(render({"particles"}, OUTLINE), plain))
        self.assertFalse(np.array_equal(render({"ascii"}, OUTLINE), plain))
        self.assertFalse(np.array_equal(render({"ascii"}, None), plain))
        # Without a silhouette there is nothing to fill with points: only the picture is darkened.
        no_points = render({"particles"}, None)
        self.assertLess(int(no_points.max()), int(plain.max()) + 1)

    def test_outside_the_silhouette_there_are_no_points(self):
        shown = Hud(Layers({"particles"}), Clock()).render(_frame(), [], None, _facts(outline=OUTLINE))
        corner = shown[100:200, 20:120]  # left of the silhouette, below the title
        self.assertLess(int(corner.max()), 60)


SKELETON = (("left_shoulder", 0.18, -0.45, 0.0, True), ("right_shoulder", -0.18, -0.45, 0.0, True),
            ("left_hip", 0.1, 0.0, 0.0, True), ("right_hip", -0.1, 0.0, 0.0, True),
            ("left_elbow", 0.3, -0.2, -0.1, False))
SIZES = (("shoulder_width_m", 0.39), ("torso_m", 0.5), ("hip_width_m", 0.31), ("upper_arm_m", 0.29))


class ThreeDViews(unittest.TestCase):
    RIGHT_COLUMN = (slice(96, HEIGHT - 70), slice(-262, -20))

    def render(self, on, **facts):
        clock = Clock()
        return Hud(Layers(on), clock).render(np.zeros((480, 640, 3), np.uint8), [], None, _facts(**facts))

    def test_each_view_draws_in_the_right_column_only_when_on(self):
        for name, facts in (("skeleton3d", dict(skeleton3d=SKELETON)), ("mannequin", dict(mannequin=SIZES)),
                            ("face3d", dict(face3d=tuple((0.45 + i % 7 * 0.015, 0.3 + i // 7 * 0.02, 0.0)
                                                         for i in range(136)))),
                            ("hands3d", dict(hands3d=(("hand_0", tuple((i * 0.004, -i * 0.004, 0.0)
                                                                       for i in range(21))),)))):
            with self.subTest(name):
                off, on = self.render((), **facts), self.render({name}, **facts)
                self.assertFalse(np.array_equal(off[self.RIGHT_COLUMN], on[self.RIGHT_COLUMN]))
                left = (slice(0, HEIGHT - 60), slice(0, -264))  # the picture is 960 wide here
                self.assertTrue(np.array_equal(off[left], on[left]))

    def test_a_view_without_measurements_says_so_and_draws_no_figure(self):
        missing = self.render({"skeleton3d", "mannequin", "face3d", "hands3d"})
        partial = self.render({"mannequin"}, mannequin=(("hip_width_m", 0.31),))  # no shoulders or torso
        empty = self.render({"mannequin"})
        self.assertTrue(np.array_equal(partial, empty))
        self.assertFalse(np.array_equal(missing, self.render(())))

    def test_the_views_turn_with_time(self):
        clock = Clock()
        hud = Hud(Layers({"skeleton3d"}), clock)
        first = hud.render(np.zeros((480, 640, 3), np.uint8), [], None, _facts(skeleton3d=SKELETON))
        clock.now += 1.5
        second = hud.render(np.zeros((480, 640, 3), np.uint8), [], None, _facts(skeleton3d=SKELETON))
        self.assertFalse(np.array_equal(first[self.RIGHT_COLUMN], second[self.RIGHT_COLUMN]))


class InTheApp(unittest.TestCase):
    def test_the_app_shows_the_hud_and_h_switches_to_the_debug_view(self):
        run = run_v0(script((6, hand(**OPEN))), hud=True)
        self.assertEqual(run.shown.shape[0], HEIGHT)
        self.assertEqual(run.overlays, [])  # the debug view was not drawn
        switched = run_v0(script((6, hand(**OPEN))), keys={1: "h"}, hud=True)
        self.assertTrue(switched.overlays)
        self.assertEqual(switched.shown.shape[0], 480)

    def test_m_still_switches_mouse_control_with_the_hud_showing(self):
        run = run_v0(script((6, hand(**OPEN))), keys={1: "m"}, hud=True)
        self.assertEqual(run.overlays, [])
        self.assertTrue(run.events)  # the cursor moved once control came on


if __name__ == "__main__":
    unittest.main()
