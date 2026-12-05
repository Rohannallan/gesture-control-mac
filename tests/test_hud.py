"""The HUD: layers on command, only what was measured, and the safety parts always shown."""

import unittest
from types import SimpleNamespace

import numpy as np

from gesture_control.face_id import Person
from gesture_control import hud3d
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
BODY = (("left_shoulder", 0.4, 0.4, True), ("right_shoulder", 0.6, 0.4, True), ("left_hip", 0.45, 0.8, True),
        ("right_hip", 0.55, 0.8, True))  # the mirrored picture: the person's left is on the picture's left
SIZES = (("shoulder_width_m", 0.39), ("torso_m", 0.5), ("hip_width_m", 0.31), ("upper_arm_m", 0.29))
SURFACE = tuple((0.4 + (i % 22) * 0.01, 0.3 + (i // 22) * 0.01, 0.01 * np.sin(i)) for i in range(478))


def _hand(track_id):
    image = tuple(Landmark(0.5 + 0.01 * (i % 5), 0.5 + 0.01 * (i // 5), 0.0) for i in range(21))
    state = SimpleNamespace(track_id=track_id, facts=SimpleNamespace(pinched=False, scrolling=False, settling=False,
                                                                     scroll_live=False),
                            seen=True, holding=False, dragging=False)
    world = tuple((0.01 * (i % 5) - 0.02, -0.015 * (i // 5), 0.003 * i) for i in range(21))
    return (image, state, True), (track_id, world)


class ThreeDViews(unittest.TestCase):
    # On the 640 x 480 test picture the HUD is 960 x 720: the body views sit left, the face and hands right.
    LEFT, RIGHT = (slice(96, HEIGHT - 70), slice(20, 350)), (slice(96, HEIGHT - 70), slice(610, 940))
    MIDDLE = (slice(0, HEIGHT - 60), slice(352, 608))

    def render(self, on, hands=(), clock=None, hud=None, **facts):
        hud = hud or Hud(Layers(on), clock or Clock())
        return hud.render(np.zeros((480, 640, 3), np.uint8), list(hands), None, _facts(**facts))

    def test_each_view_draws_in_its_column_only_when_on(self):
        drawn, world = _hand("hand_0")
        for name, column, facts in (("skeleton3d", self.LEFT, dict(skeleton3d=SKELETON, body=BODY)),
                                    ("mannequin", self.LEFT, dict(mannequin=SIZES)),
                                    ("face3d", self.RIGHT, dict(face3d=SURFACE)),
                                    ("hands3d", self.RIGHT, dict(hands3d=(world,)))):
            with self.subTest(name):
                hands = [drawn] if name == "hands3d" else []
                off = self.render((), hands, **facts)
                on = self.render({name}, hands, **facts)
                self.assertFalse(np.array_equal(off[column], on[column]))
                self.assertTrue(np.array_equal(off[self.MIDDLE], on[self.MIDDLE]))

    def test_a_view_without_measurements_draws_no_figure(self):
        partial = self.render({"mannequin"}, mannequin=(("hip_width_m", 0.31),))  # no shoulders or torso
        self.assertTrue(np.array_equal(partial, self.render({"mannequin"})))
        # A 3D skeleton without the picture's joints cannot be turned to the picture: no body.
        self.assertTrue(np.array_equal(self.render({"skeleton3d"}, skeleton3d=SKELETON), self.render({"skeleton3d"})))
        # Hand points of a hand not in the picture are not drawn.
        _, world = _hand("gone")
        self.assertTrue(np.array_equal(self.render({"hands3d"}, hands3d=(world,)), self.render({"hands3d"})))

    def test_the_views_turn_with_time(self):
        clock = Clock()
        hud = Hud(Layers({"face3d"}), clock)
        first = self.render(None, hud=hud, face3d=SURFACE)
        clock.now += 1.5
        second = self.render(None, hud=hud, face3d=SURFACE)
        self.assertFalse(np.array_equal(first[self.RIGHT], second[self.RIGHT]))

    def test_easing_changes_only_the_drawing(self):
        hud = Hud(Layers({"face3d"}), Clock())
        facts = _facts(face3d=SURFACE)
        self.render(None, hud=hud, face3d=SURFACE)
        moved = tuple((x + 0.05, y, z) for x, y, z in SURFACE)
        self.render(None, hud=hud, face3d=moved)
        self.assertEqual(facts.face3d, SURFACE)
        drawn = hud._eased["face"][1]
        self.assertTrue((drawn[:, 0] < np.array(moved)[:, 0] * 960).all())  # half way, not all the way


class Renderer(unittest.TestCase):
    def test_the_body_cloud_comes_forward_of_its_bones(self):
        flat = {name: (x, y) for name, x, y, _ in BODY}
        solid = {name: (x, y, z) for name, x, y, z, sure in SKELETON if sure}
        world, bones = hud3d.skeleton(flat, solid)
        outline = ((0.35, 0.35), (0.65, 0.35), (0.6, 0.85), (0.4, 0.85))
        cloud = hud3d.body_cloud(outline, flat, world, bones, (960, 720))
        self.assertGreater(len(cloud), 500)
        self.assertTrue((cloud[:, 2] <= 1e-9).all())  # the bones are at z 0; the surface is nearer the camera
        self.assertIsNone(hud3d.body_cloud(None, flat, world, bones, (960, 720)))

    def test_the_skeleton_is_turned_to_the_mirrored_picture(self):
        flat = {name: (x, y) for name, x, y, _ in BODY}
        solid = {name: (x, y, z) for name, x, y, z, sure in SKELETON if sure}
        world, _ = hud3d.skeleton(flat, solid)
        self.assertLess(world["left_shoulder"][0], world["right_shoulder"][0])  # left on the left, as pictured
        self.assertEqual(solid["left_shoulder"][0], 0.18)  # the reading itself is untouched
        self.assertIsNone(hud3d.skeleton({}, solid))

    def test_the_face_surface_is_for_drawing_and_never_recorded(self):
        from dataclasses import fields
        from gesture_control.perception import FACE_TRIANGLES
        from gesture_control.signals import HeadObservation
        self.assertGreater(len(FACE_TRIANGLES), 800)
        self.assertLess(max(max(t) for t in FACE_TRIANGLES), 478)
        # The recorder writes every field of a HeadObservation; the full surface is not one of them.
        self.assertNotIn("surface", {field.name for field in fields(HeadObservation)})

    def test_shading_stays_in_the_panel(self):
        panel = np.zeros((200, 200, 3), np.uint8)
        view = hud3d.View((200, 200), 0.3, (0, 0, 0), 300, distance=1.0)
        hud3d.shade(panel, view, *hud3d.ellipsoid((0, 0, 0), (0.2, 0.25, 0.2)), (232, 214, 80))
        lit = panel.any(axis=2)
        self.assertTrue(lit[100, 100])
        self.assertFalse(lit[0].any() or lit[-1].any())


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
