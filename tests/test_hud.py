"""The HUD: layers on command, only what was measured, and the safety parts always shown."""

import unittest
from types import SimpleNamespace

import numpy as np

from gesture_control.face_id import Person
from gesture_control import body_template, gpu3d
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

    def test_an_open_incident_shows_its_card_with_every_layer_off(self):
        person = Person("p", "named", "Rohan", 0.7)
        calm = Hud(Layers(()), Clock()).render(_frame(), [], None, _facts(face=FACE, person=person))
        alert = Hud(Layers(()), Clock()).render(_frame(), [], None, _facts(
            face=FACE, person=person, incident=("Rohan", "CHECKING IN", "Asked 3 s ago. Alert in 27 s.", ())))
        self.assertFalse(np.array_equal(calm, alert))

    def test_health_lines_only_with_health_details_on_and_only_on_their_own_card(self):
        person = Person("p", "named", "Rohan", 0.7)

        def card(layers, whose):
            incident = (whose, "CHECKING IN", "Asked 3 s ago. Alert in 27 s.", ("Age: 72", "Allergies: Penicillin"))
            return Hud(Layers(layers), Clock()).render(_frame(), [], None, _facts(face=FACE, person=person,
                                                                                incident=incident))

        hidden = card({"profile"}, "Rohan")
        self.assertFalse(np.array_equal(hidden, card({"profile", "health"}, "Rohan")))
        np.testing.assert_array_equal(hidden[ABOVE_LAYER_LINE],  # not this person's profile
                                      card({"profile", "health"}, "Amma")[ABOVE_LAYER_LINE])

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


SIZES = (("shoulder_width_m", 0.39), ("torso_m", 0.5), ("hip_width_m", 0.31), ("upper_arm_m", 0.29))


class MeasuredBody(unittest.TestCase):
    # On the 640 x 480 test picture the HUD is 960 x 720: the measured body sits on the left.
    LEFT = (slice(96, HEIGHT - 70), slice(20, 350))
    REST = (slice(0, HEIGHT - 60), slice(352, 960))

    def render(self, on, clock=None, **facts):
        return Hud(Layers(on), clock or Clock()).render(np.zeros((480, 640, 3), np.uint8), [], None, _facts(**facts))

    def test_it_draws_on_the_left_only_when_on(self):
        off, on = self.render((), mannequin=SIZES), self.render({"mannequin"}, mannequin=SIZES)
        self.assertFalse(np.array_equal(off[self.LEFT], on[self.LEFT]))
        self.assertTrue(np.array_equal(off[self.REST], on[self.REST]))

    def test_without_the_shoulders_and_torso_there_is_no_figure(self):
        partial = self.render({"mannequin"}, mannequin=(("hip_width_m", 0.31),))
        self.assertTrue(np.array_equal(partial, self.render({"mannequin"})))

    def test_it_turns_with_time(self):
        clock = Clock()
        first = self.render({"mannequin"}, clock, mannequin=SIZES)
        clock.now += 1.5
        self.assertFalse(np.array_equal(first[self.LEFT], self.render({"mannequin"}, clock, mannequin=SIZES)[self.LEFT]))


class Template(unittest.TestCase):
    def setUp(self):
        self.template = body_template.template()
        self.rest = {name: point for name, point in self.template.rest.items() if not name.endswith("hand_end")}

    def test_the_rest_pose_leaves_the_template_where_it_is(self):
        transforms = body_template.pose_body(self.rest)
        vertices, _, _, bones, weights = self.template.body
        self.assertTrue(np.allclose(body_template.skin(vertices, bones, weights, transforms), vertices, atol=1e-6))

    def test_it_is_scaled_by_the_shoulders(self):
        transforms = body_template.pose_body({name: point * 1.2 for name, point in self.rest.items()})
        self.assertAlmostEqual(np.linalg.det(transforms[0][:3, :3]) ** (1 / 3), 1.2, places=3)

    def test_a_longer_shin_stretches_the_shin_and_keeps_the_head_on_the_neck(self):
        longer = dict(self.rest)
        shin = self.rest["left_ankle"] - self.rest["left_knee"]
        for joint in ("left_ankle", "left_foot_index"):
            longer[joint] = longer[joint] + 0.2 * shin
        transforms = body_template.pose_body(longer)
        segment = transforms[body_template.BODY_SEGMENTS.index("shin_l")]
        self.assertTrue(np.allclose(segment[:3, :3] @ self.rest["left_ankle"] + segment[:3, 3], longer["left_ankle"]))
        head, torso, base = transforms[1], transforms[0], self.rest["head_base"]
        self.assertTrue(np.allclose(head[:3, :3] @ base + head[:3, 3], torso[:3, :3] @ base + torso[:3, 3]))

    def test_the_template_is_cc0_and_has_a_whole_body(self):
        with np.load(body_template.TEMPLATE) as data:
            self.assertIn("CC0", str(data["licence"]))
        self.assertGreater(np.ptp(self.template.body[0][:, 1]), 1.5)  # head to foot, in metres


class Gpu(unittest.TestCase):
    def test_a_mesh_is_drawn_in_the_middle_and_placed_where_it_is_drawn(self):
        vertices, edges, triangles = body_template.template().body[:3]
        gpu = gpu3d.renderer()
        picture = gpu.draw((200, 300), [(vertices, edges, triangles, (232, 214, 80), 1.0)], 0.0)
        self.assertEqual(picture.shape, (300, 200, 3))
        self.assertGreater(int(picture[150, 100].max()), 0)
        self.assertEqual(int(picture[:6].max()), 0)  # fitted inside, with room
        middle = gpu.place(np.array(((vertices.min(axis=0) + vertices.max(axis=0)) / 2,)))[0]
        self.assertLess(np.linalg.norm(middle - (100, 150)), 3)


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
