"""The medical lab names the tracked points and says when the picture is a poor fit."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from gesture_control.signals import HandObservation, HeadObservation, Landmark
from gesture_control.skeleton import GAP_S, HOLD_S, LabNarration, draw_exoskeleton
from v0_harness import OPEN, hand, run_v0, script


def _hand(x=0.5, scale=0.22, track="hand_0", label="Right"):
    points = [Landmark(0.5, 0.5, 0.0) for _ in range(21)]
    points[0] = Landmark(x, 0.6, 0.0)
    observation = HandObservation(track, 0, label, 0.9, 1.0, tuple(points), None, True)
    derived = SimpleNamespace(track_id=track, hand_scale=scale)
    return observation, derived


def _scene(*hands, head=None):
    observations, derived = zip(*hands) if hands else ((), ())
    return list(observations), SimpleNamespace(hands=tuple(derived), head=head)


class Narration(unittest.TestCase):
    def test_a_steady_hand_is_named_once(self):
        guide, scene = LabNarration(), _scene(_hand())
        self.assertIsNone(guide.update(0.0, *scene, head_enabled=False))
        self.assertIsNone(guide.update(HOLD_S - 0.05, *scene, head_enabled=False))
        spoken = guide.update(HOLD_S, *scene, head_enabled=False)
        self.assertEqual(spoken, "I can see your hand. Wrist, knuckles and fingertips are marked.")
        self.assertIsNone(guide.update(HOLD_S + 0.2, *scene, head_enabled=False))
        self.assertIsNone(guide.update(HOLD_S + GAP_S, *scene, head_enabled=False))

    def test_the_second_hand_and_the_head_are_named_after_the_first(self):
        guide = LabNarration()
        one, one_derived = _scene(_hand())
        both, both_derived = _scene(_hand(), _hand(x=0.62, track="hand_1", label="Left"))
        both_derived.head = SimpleNamespace(relative_distance=3.0, center_x=0.5)
        guide.update(0.0, one, one_derived, head_enabled=True)
        self.assertIn("your hand", guide.update(HOLD_S, one, one_derived, head_enabled=True))
        self.assertIsNone(guide.update(HOLD_S + GAP_S, both, both_derived, head_enabled=True))
        self.assertEqual(guide.update(HOLD_S + GAP_S + HOLD_S, both, both_derived, head_enabled=True),
                         "Both hands are in view.")
        self.assertIsNone(guide.update(HOLD_S + 2 * GAP_S + HOLD_S, both, both_derived, head_enabled=True))
        self.assertEqual(guide.update(HOLD_S + 2 * GAP_S + 2 * HOLD_S, both, both_derived, head_enabled=True),
                         "I can see your head. Nose, chin and the sides of the face are marked.")

    def test_a_detection_on_the_face_is_not_called_a_hand(self):
        guide = LabNarration()
        hands, derived = _scene(_hand(x=0.5))
        derived.head = SimpleNamespace(relative_distance=3.0, center_x=0.5, center_y=0.5)
        guide.update(0.0, hands, derived, head_enabled=True)
        spoken = guide.update(HOLD_S, hands, derived, head_enabled=True)
        self.assertEqual(spoken, "I can see your head. Nose, chin and the sides of the face are marked.")
        self.assertNotIn("hand", guide.latest)

    def test_an_unsure_hand_is_not_named(self):
        guide = LabNarration()
        observation, derived_hand = _hand()
        observation = HandObservation(
            observation.track_id, 0, "Right", 0.2, 1.0, observation.image_landmarks, None, True)
        hands, derived = _scene()
        hands, derived = [observation], SimpleNamespace(hands=(derived_hand,), head=None)
        guide.update(0.0, hands, derived, head_enabled=False)
        self.assertEqual(guide.update(HOLD_S, hands, derived, head_enabled=False),
                         "Step into view of the camera.")

    def test_shoulders_in_view_are_not_told_to_step_into_view(self):  # owner, 5 December 2026
        guide = LabNarration()
        hands, derived = _scene()
        derived.body = SimpleNamespace(shoulders_visible=True, hips_visible=False, knees_visible=False)
        guide.update(0.0, hands, derived, head_enabled=True)
        self.assertNotEqual(guide.update(HOLD_S, hands, derived, head_enabled=True), "Step into view of the camera.")
        derived.body = SimpleNamespace(shoulders_visible=False, hips_visible=False, knees_visible=False)
        guide = LabNarration()
        guide.update(0.0, hands, derived, head_enabled=True)
        self.assertEqual(guide.update(HOLD_S, hands, derived, head_enabled=True), "Step into view of the camera.")

    def test_advice_is_said_once_until_the_picture_is_fine_again(self):  # owner, 5 December 2026
        guide, empty = LabNarration(), _scene()
        good = _scene(_hand())
        said = [guide.update(t / 10, *empty, head_enabled=False) for t in range(0, 600)]
        self.assertEqual([line for line in said if line], ["Step into view of the camera."])
        guide.update(60.0, *good, head_enabled=False)
        guide.update(60.0 + HOLD_S, *good, head_enabled=False)
        said = [guide.update(70 + t / 10, *empty, head_enabled=False) for t in range(0, 50)]
        self.assertEqual([line for line in said if line], ["Step into view of the camera."])

    def test_a_small_hand_asks_you_to_move_closer_before_it_is_named(self):
        guide, scene = LabNarration(), _scene(_hand(scale=0.05))
        self.assertIsNone(guide.update(0.0, *scene, head_enabled=False))
        self.assertEqual(guide.update(HOLD_S, *scene, head_enabled=False),
                         "Move closer. Your hand is small in the picture.")
        self.assertNotIn("marked", guide.latest)

    def test_an_absent_head_is_requested_only_after_a_hand_and_only_when_head_tracking_is_on(self):
        guide, scene = LabNarration(), _scene(_hand())
        guide.update(0.0, *scene, head_enabled=True)
        self.assertIn("your hand", guide.update(HOLD_S, *scene, head_enabled=True))
        self.assertIsNone(guide.update(HOLD_S + GAP_S, *scene, head_enabled=True))
        self.assertEqual(guide.update(HOLD_S + GAP_S + HOLD_S, *scene, head_enabled=True),
                         "Face the camera. I can't see your head.")
        quiet, same = LabNarration(), _scene(_hand())
        quiet.update(0.0, *same, head_enabled=False)
        quiet.update(HOLD_S, *same, head_enabled=False)
        self.assertIsNone(quiet.update(HOLD_S + GAP_S, *same, head_enabled=False))

    def test_a_hand_at_the_edge_asks_you_to_shift(self):
        guide, scene = LabNarration(), _scene(_hand(x=0.05))
        self.assertIsNone(guide.update(0.0, *scene, head_enabled=False))
        self.assertEqual(guide.update(HOLD_S, *scene, head_enabled=False),
                         "Shift toward the middle of the picture.")

    def test_the_medical_session_speaks_the_hand_line_and_control_does_not(self):
        frames = script((30, hand(**OPEN)))
        with tempfile.TemporaryDirectory() as bridge:
            Path(bridge, "commands").touch()
            run = run_v0(frames, argv=["--vertical", "medical", "--ruby-session", bridge])
            self.assertIn("I can see your hand. Wrist, knuckles and fingertips are marked.",
                          Path(bridge, "replies").read_text())
        # Production shows what it observed. The lab line belongs to the lab (M0).
        self.assertTrue(any(line.startswith("Observed:") for line in run.overlays[-1][0]))
        with tempfile.TemporaryDirectory() as bridge:
            Path(bridge, "commands").touch()
            lab = run_v0(frames, argv=["--vertical", "lab", "--ruby-session", bridge])
            self.assertIn("I can see your hand. Wrist, knuckles and fingertips are marked.",
                          Path(bridge, "replies").read_text())
        self.assertTrue(any(line.startswith("Lab:") for line in lab.overlays[-1][0]))
        control = run_v0(frames, argv=["--unified"])
        self.assertNotIn("Wrist, knuckles and fingertips are marked.", control.output)


    def test_combined_mode_reads_posture_without_framing_advice(self):
        def spoken(argv, at):
            frames = script((30, hand(**{**OPEN, "at": at})))
            with tempfile.TemporaryDirectory() as bridge:
                Path(bridge, "commands").touch()
                run_v0(frames, argv=[*argv, "--ruby-session", bridge])
                replies = Path(bridge, "replies")
                return replies.read_text() if replies.exists() else ""

        combined = ["--unified", "--vertical", "combined"]
        self.assertIn("I can see your hand. Wrist, knuckles and fingertips are marked.", spoken(combined, (0.5, 0.5)))
        self.assertNotIn("Shift toward the middle", spoken(combined, (0.05, 0.5)))
        self.assertIn("Shift toward the middle", spoken(["--vertical", "lab"], (0.05, 0.5)))


class Drawing(unittest.TestCase):
    def test_marks_are_drawn_for_a_hand_and_a_head(self):
        frame = np.zeros((120, 160, 3), np.uint8)
        observation, _ = _hand()
        face = tuple(Landmark(0.3 + 0.1 * i, 0.4, 0.0) for i in range(5))
        head = HeadObservation(0, face, None, True)
        draw_exoskeleton(frame, (observation,), head)
        self.assertGreater(int(frame.sum()), 0)
        draw_exoskeleton(frame, (observation,), HeadObservation(0, None, None, False))

    def test_the_detailed_view_draws_sure_and_unsure_points_and_skips_unseen_ones(self):  # medical B4
        from gesture_control.perception import POSE_JOINTS
        from gesture_control.signals import BodyJoint, BodyObservation
        from gesture_control.skeleton import _SURE, _UNSURE

        def body(visibility):
            return BodyObservation(0, tuple(
                BodyJoint(name, Landmark(0.3 + 0.01 * index, 0.3 + 0.015 * index, 0.0, visibility(name), 0.9)
                if visibility(name) is not None else None) for index, name in POSE_JOINTS), True)

        frame = np.zeros((480, 640, 3), np.uint8)
        observation, _ = _hand()
        derived = SimpleNamespace(body=SimpleNamespace(left_elbow_deg=95.0, right_elbow_deg=None, left_knee_deg=None,
                                                       right_knee_deg=None, head_rise_widths=0.65),
                                  hands=(SimpleNamespace(track_id="hand_0", body_side="other"),))
        draw_exoskeleton(frame, (observation,), None, body(lambda name: 0.95 if "left" in name else 0.6),
                         derived, detailed=True)
        colors = {tuple(int(v) for v in pixel) for pixel in frame.reshape(-1, 3)}
        self.assertIn(_SURE, colors)
        self.assertIn(_UNSURE, colors)
        blank = np.zeros((480, 640, 3), np.uint8)
        draw_exoskeleton(blank, (), None, body(lambda name: None if name != "nose" else 0.9), None, detailed=True)
        above_the_legend = blank[:400]
        self.assertNotIn(_UNSURE, {tuple(int(v) for v in pixel) for pixel in above_the_legend.reshape(-1, 3)})


if __name__ == "__main__":
    unittest.main()
