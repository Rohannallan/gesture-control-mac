"""Body signals are measurements. A missing joint stays missing, and an old recording still loads."""

import unittest

from gesture_control.derive import body_signals
from gesture_control.signals import (
    BodyDerivedSignals, BodyJoint, BodyObservation, DerivedSignalFrame, Landmark, decode,
)


def _point(x, y):
    return Landmark(x, y, 0.0, 1.0, None)


def _body(points, stamp=1_000_000_000):
    names = (
        "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
        "left_wrist", "right_wrist", "left_hip", "right_hip",
        "left_knee", "right_knee", "left_ankle", "right_ankle",
    )
    joints = tuple(BodyJoint(name, points.get(name)) for name in names)
    return BodyObservation(stamp, joints, any(joint.landmark is not None for joint in joints))


class BodySignals(unittest.TestCase):
    def test_level_shoulders_and_raised_arms(self):
        level = _body({
            "left_shoulder": _point(0.6, 0.4), "right_shoulder": _point(0.4, 0.4),
            "left_elbow": _point(0.7, 0.2), "right_elbow": _point(0.3, 0.2),
        })
        signals = body_signals(level, None, level.source_timestamp_ns, 640, 480)
        self.assertAlmostEqual(signals.shoulder_tilt_deg, 0.0, places=5)
        self.assertTrue(signals.arms_raised)
        self.assertTrue(signals.shoulders_visible)
        self.assertFalse(signals.hips_visible)
        self.assertIsNone(signals.shoulder_speed)

    def test_a_missing_shoulder_is_not_replaced(self):
        one = _body({"left_shoulder": _point(0.6, 0.3), "right_elbow": _point(0.3, 0.2)})
        signals = body_signals(one, None, one.source_timestamp_ns, 640, 480)
        self.assertIsNone(signals.shoulder_tilt_deg)
        self.assertIsNone(signals.arms_raised)
        self.assertFalse(signals.shoulders_visible)

    def test_a_lowered_elbow_is_not_a_raised_arm(self):
        down = _body({
            "left_shoulder": _point(0.6, 0.3), "right_shoulder": _point(0.4, 0.3),
            "left_elbow": _point(0.6, 0.6), "right_elbow": _point(0.4, 0.2),
        })
        self.assertFalse(body_signals(down, None, down.source_timestamp_ns, 640, 480).arms_raised)

    def test_the_shoulder_to_hip_line_is_zero_when_upright_and_missing_without_hips(self):
        from gesture_control.derive import side_line

        sat = _body({
            "left_shoulder": _point(0.55, 0.4), "right_shoulder": _point(0.45, 0.4),
            "left_hip": _point(0.55, 0.7), "right_hip": _point(0.45, 0.7),
        })
        signals = body_signals(sat, None, sat.source_timestamp_ns, 640, 480)
        self.assertAlmostEqual(signals.back_tilt_deg, 0.0, places=4)
        self.assertIsNone(signals.back_tilt_rate)  # the first reading has no rate
        self.assertIn("back tilt +0 deg", side_line(signals))
        leaned = _body({
            "left_shoulder": _point(0.55, 0.4), "right_shoulder": _point(0.45, 0.4),
            "left_hip": _point(0.75, 0.7), "right_hip": _point(0.65, 0.7),
        }, stamp=sat.source_timestamp_ns + 1_000_000_000)
        later = body_signals(leaned, signals, leaned.source_timestamp_ns, 640, 480)
        self.assertGreater(later.back_tilt_deg, 20.0)
        self.assertAlmostEqual(later.back_tilt_rate, later.back_tilt_deg - signals.back_tilt_deg, places=4)
        no_hips = body_signals(_body({
            "left_shoulder": _point(0.55, 0.4), "right_shoulder": _point(0.45, 0.4),
        }), None, 1, 640, 480)
        self.assertIsNone(no_hips.back_tilt_deg)
        self.assertIn("back tilt unavailable", side_line(no_hips))
        self.assertIn("head above hips unavailable", side_line(None))

    def test_a_body_recorded_before_the_side_measurements_still_loads(self):
        body = decode(BodyDerivedSignals, {"source_timestamp_ns": 1, "derived_timestamp_ns": 1,
                                           "shoulder_tilt_deg": 3.0})
        self.assertEqual(body.shoulder_tilt_deg, 3.0)
        self.assertIsNone(body.back_tilt_deg)
        self.assertIsNone(body.head_hip_widths)

    def test_an_old_derived_frame_without_a_body_still_loads(self):
        frame = decode(DerivedSignalFrame, {
            "schema_version": 1, "timestamp_ns": 0, "hands": [],
            "two_hand": None, "head": None, "head_age_ms": None,
        })
        self.assertIsNone(frame.body)


if __name__ == "__main__":
    unittest.main()


class ThirtyThreePoints(unittest.TestCase):  # medical B1
    def _detect(self, visibility, mask=None):
        import numpy as np
        from types import SimpleNamespace
        from unittest import mock
        from gesture_control import perception

        image = [SimpleNamespace(x=i / 100, y=0.5, z=0.0, visibility=visibility(i), presence=0.9) for i in range(33)]
        metres = [SimpleNamespace(x=i / 10, y=-0.2, z=0.05, visibility=visibility(i), presence=0.9) for i in range(33)]
        masks = [] if mask is None else [SimpleNamespace(numpy_view=lambda: mask)]
        model = mock.Mock()
        model.detect_for_video.return_value = SimpleNamespace(pose_landmarks=[image], pose_world_landmarks=[metres],
                                                              segmentation_masks=masks)
        with mock.patch.object(perception.vision.PoseLandmarker, "create_from_options", return_value=model):
            return perception.PoseLandmarker("model").detect(np.zeros((48, 64, 3), np.uint8), 1.0)

    def test_all_33_points_in_the_picture_and_in_metres(self):
        body = self._detect(lambda i: 0.99)
        self.assertEqual(len(body.joints), 33)
        self.assertEqual(body.joints[0].name, "nose")
        self.assertEqual(body.joints[32].name, "right_foot_index")
        self.assertEqual(len({joint.name for joint in body.joints}), 33)
        nose = body.world_joints[0].landmark
        self.assertEqual((nose.x, nose.y, nose.z), (0.0, -0.2, 0.05))
        self.assertAlmostEqual(body.world_joints[12].landmark.x, 1.2)

    def test_the_outline_traces_the_body_mask_and_is_missing_without_one(self):  # medical B6
        import numpy as np
        mask = np.zeros((48, 64, 1), np.float32)
        mask[10:40, 16:48] = 0.9  # a person 32 pixels wide, 30 tall
        outline = self._detect(lambda i: 0.99, mask).outline
        xs, ys = [x for x, _ in outline], [y for _, y in outline]
        self.assertAlmostEqual(min(xs), 16 / 64, places=2)
        self.assertAlmostEqual(max(xs), 47 / 64, places=2)
        self.assertAlmostEqual(min(ys), 10 / 48, places=2)
        self.assertIsNone(self._detect(lambda i: 0.99).outline)
        self.assertIsNone(self._detect(lambda i: 0.99, np.zeros((48, 64, 1), np.float32)).outline)

    def test_an_unseen_point_is_missing_in_both(self):
        body = self._detect(lambda i: 0.1 if i == 12 else 0.99)
        self.assertIsNone(body.joints[12].landmark)
        self.assertIsNone(body.world_joints[12].landmark)
        self.assertIsNotNone(body.world_joints[11].landmark)

    def test_the_3d_skeleton_is_recorded_and_an_older_recording_has_none(self):
        from gesture_control.signals import encode
        body = self._detect(lambda i: 0.99)
        self.assertEqual(decode(BodyObservation, encode(body)), body)
        old = encode(body)
        del old["world_joints"]
        old["joints"] = old["joints"][11:23]
        loaded = decode(BodyObservation, old)
        self.assertIsNone(loaded.world_joints)
        self.assertEqual(len(loaded.joints), 12)


class SkeletonMeasurements(unittest.TestCase):  # medical B2
    def _world(self, **points):
        from gesture_control.perception import POSE_JOINTS
        return tuple(BodyJoint(name, Landmark(*points[name], 0.99, 0.99) if name in points else None)
                     for _, name in POSE_JOINTS)

    def test_an_upright_neck_and_one_leaning_toward_the_camera(self):
        from gesture_control.derive import skeleton_measurements
        shoulders = {"left_shoulder": (0.15, -0.45, 0.0), "right_shoulder": (-0.15, -0.45, 0.0)}
        upright = skeleton_measurements(self._world(**shoulders, left_ear=(0.07, -0.6, 0.0), right_ear=(-0.07, -0.6, 0.0)))
        self.assertAlmostEqual(upright["neck_forward_deg"], 0.0)
        self.assertAlmostEqual(upright["neck_side_deg"], 0.0)
        self.assertAlmostEqual(upright["ear_above_shoulder_m"], 0.15)
        forward = skeleton_measurements(self._world(**shoulders, left_ear=(0.07, -0.6, -0.15),
                                                    right_ear=(-0.07, -0.6, -0.15)))
        self.assertAlmostEqual(forward["neck_forward_deg"], 45.0)
        self.assertNotIn("trunk_forward_deg", forward)  # no hips seen: no trunk angle

    def test_elbow_and_knee_angles_and_hands_to_face(self):
        from gesture_control.derive import skeleton_measurements
        values = skeleton_measurements(self._world(
            left_shoulder=(0.15, -0.45, 0.0), left_elbow=(0.15, -0.15, 0.0), left_wrist=(0.15, 0.15, 0.0),
            right_shoulder=(-0.15, -0.45, 0.0), right_elbow=(-0.15, -0.15, 0.0), right_wrist=(-0.15, -0.15, -0.3),
            nose=(0.0, -0.6, -0.1), left_hip=(0.1, 0.0, 0.0), right_hip=(-0.1, 0.0, 0.0),
            left_knee=(0.1, 0.0, -0.4), left_ankle=(0.1, 0.4, -0.4)))
        self.assertAlmostEqual(values["left_elbow_deg"], 180.0)
        self.assertAlmostEqual(values["right_elbow_deg"], 90.0)
        self.assertAlmostEqual(values["left_knee_deg"], 90.0)
        self.assertNotIn("right_knee_deg", values)
        self.assertAlmostEqual(values["trunk_forward_deg"], 0.0)
        self.assertAlmostEqual(values["left_wrist_to_chest_m"], ((0.15) ** 2 + 0.6 ** 2) ** 0.5)
        self.assertGreater(values["left_wrist_to_nose_m"], values["right_wrist_to_nose_m"])

    def test_the_head_against_the_shoulders_in_shoulder_widths(self):
        from gesture_control.derive import picture_measurements
        points = {"left_shoulder": _point(0.7, 0.7), "right_shoulder": _point(0.3, 0.7),
                  "left_ear": _point(0.55, 0.4), "right_ear": _point(0.45, 0.4)}
        values = picture_measurements(points, 640, 480)
        self.assertAlmostEqual(values["head_rise_widths"], 0.3 * 480 / (0.4 * 640))
        self.assertAlmostEqual(values["head_offset_widths"], 0.0)
        self.assertAlmostEqual(values["shoulder_span"], 0.4 * 640 / 480)
        far = picture_measurements({name: _point(0.5 + (p.x - 0.5) / 2, 0.5 + (p.y - 0.5) / 2)
                                    for name, p in points.items()}, 640, 480)
        self.assertAlmostEqual(far["head_rise_widths"], values["head_rise_widths"])  # the same at half the size
        self.assertEqual(picture_measurements({"left_ear": _point(0.5, 0.4)}, 640, 480), {})

    def test_a_recording_without_the_3d_skeleton_has_none_of_them(self):
        from gesture_control.derive import skeleton_measurements
        self.assertEqual(skeleton_measurements(None), {})
        old = _body({"left_shoulder": _point(0.6, 0.4), "right_shoulder": _point(0.4, 0.4)})
        signals = body_signals(old, None, old.source_timestamp_ns, 640, 480)
        self.assertIsNone(signals.neck_forward_deg)
        self.assertIsNone(signals.left_elbow_deg)


class WhoseHand(unittest.TestCase):  # medical B2
    def test_a_hand_at_a_body_wrist_is_that_side_and_one_elsewhere_is_someone_else(self):
        from types import SimpleNamespace
        from gesture_control.derive import hand_side
        joints = {"left_shoulder": _point(0.7, 0.5), "right_shoulder": _point(0.3, 0.5),
                  "left_wrist": _point(0.75, 0.9), "right_wrist": _point(0.25, 0.9)}

        def hand(x, y):
            return SimpleNamespace(image_landmarks=(Landmark(x, y, 0.0),) + (Landmark(0, 0, 0),) * 20)

        self.assertEqual(hand_side(hand(0.74, 0.88), joints, 640, 480), "left")
        self.assertEqual(hand_side(hand(0.27, 0.9), joints, 640, 480), "right")
        self.assertEqual(hand_side(hand(0.5, 0.2), joints, 640, 480), "other")
        self.assertIsNone(hand_side(hand(0.5, 0.2), {"left_wrist": _point(0.75, 0.9)}, 640, 480))


class BodyShapeAndSize(unittest.TestCase):  # medical B6
    def test_silhouette_widths_in_shoulder_widths_the_same_near_or_far(self):
        from gesture_control.derive import outline_measurements
        points = {"left_shoulder": _point(0.7, 0.6), "right_shoulder": _point(0.3, 0.6),
                  "left_ear": _point(0.55, 0.25), "right_ear": _point(0.45, 0.25)}
        # A head 0.2 wide from y 0.15 to 0.45, on a body 0.5 wide from 0.45 down past the frame.
        outline = ((0.4, 0.15), (0.6, 0.15), (0.6, 0.45), (0.75, 0.45), (0.75, 1.0), (0.25, 1.0), (0.25, 0.45),
                   (0.4, 0.45))
        values = outline_measurements(outline, points, 640, 480)
        self.assertAlmostEqual(values["head_width_widths"], 0.5)
        self.assertAlmostEqual(values["neck_width_widths"], 0.5)  # halfway, 0.425, is still within the head
        self.assertAlmostEqual(values["chest_width_widths"], 1.25)
        span = 0.4 * 640
        self.assertAlmostEqual(values["head_top_widths"], (0.6 - 0.15) * 480 / span)
        half = lambda x, y: (0.5 + (x - 0.5) / 2, 0.5 + (y - 0.5) / 2)
        far = outline_measurements(tuple(half(x, y) for x, y in outline),
                                   {name: _point(*half(p.x, p.y)) for name, p in points.items()}, 640, 480)
        self.assertAlmostEqual(far["chest_width_widths"], values["chest_width_widths"])

    def test_hands_raised_beside_the_head_are_not_the_head(self):
        from gesture_control.derive import outline_measurements
        points = {"left_shoulder": _point(0.7, 0.6), "right_shoulder": _point(0.3, 0.6),
                  "left_ear": _point(0.55, 0.25), "right_ear": _point(0.45, 0.25)}
        # The head from 0.4 to 0.6, and a raised hand on each side, 0.1 to 0.2 and 0.8 to 0.9.
        head = ((0.4, 0.15), (0.6, 0.15), (0.6, 0.45), (0.4, 0.45))
        left_hand = ((0.8, 0.2), (0.9, 0.2), (0.9, 0.3), (0.8, 0.3))
        right_hand = ((0.1, 0.2), (0.2, 0.2), (0.2, 0.3), (0.1, 0.3))
        # One outline: the hands joined to the head by thin bridges below the ear line.
        outline = head[:2] + ((0.6, 0.35), (0.8, 0.35)) + left_hand[1:3][::-1] + left_hand[:1] + \
            ((0.8, 0.36), (0.6, 0.36)) + head[2:] + ((0.2, 0.36), (0.2, 0.35)) + right_hand[:2][::-1] + \
            right_hand[3:] + ((0.2, 0.31), (0.4, 0.31))
        self.assertAlmostEqual(outline_measurements(outline, points, 640, 480)["head_width_widths"], 0.5)

    def test_a_head_cut_off_by_the_frame_has_no_top_and_nothing_without_an_outline(self):
        from gesture_control.derive import outline_measurements
        points = {"left_shoulder": _point(0.7, 0.6), "right_shoulder": _point(0.3, 0.6)}
        values = outline_measurements(((0.4, 0.0), (0.6, 0.0), (0.75, 1.0), (0.25, 1.0)), points, 640, 480)
        self.assertNotIn("head_top_widths", values)
        self.assertNotIn("head_width_widths", values)  # no ears seen
        self.assertEqual(outline_measurements(None, points, 640, 480), {})

    def test_bone_lengths_need_both_ends(self):
        from gesture_control.derive import skeleton_lengths
        from gesture_control.perception import POSE_JOINTS
        at = {"left_shoulder": (0.18, -0.5, 0.0), "right_shoulder": (-0.18, -0.5, 0.0), "left_elbow": (0.2, -0.2, 0.0),
              "left_hip": (0.1, 0.0, 0.0), "right_hip": (-0.1, 0.0, 0.0)}
        world = tuple(BodyJoint(name, Landmark(*at[name], 0.9, 0.9) if name in at else None) for _, name in POSE_JOINTS)
        values = skeleton_lengths(world)
        self.assertAlmostEqual(values["shoulder_width_m"], 0.36)
        self.assertAlmostEqual(values["hip_width_m"], 0.2)
        self.assertAlmostEqual(values["torso_m"], 0.5)
        self.assertAlmostEqual(values["left_upper_arm_m"], (0.02 ** 2 + 0.3 ** 2) ** 0.5)
        self.assertNotIn("left_forearm_m", values)
        self.assertNotIn("right_upper_arm_m", values)
        self.assertEqual(skeleton_lengths(None), {})
