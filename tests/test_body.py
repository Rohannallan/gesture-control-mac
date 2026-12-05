"""Body signals are measurements. A missing joint stays missing, and an old recording still loads."""

import unittest

from gesture_control.derive import body_signals
from gesture_control.signals import BodyJoint, BodyObservation, DerivedSignalFrame, Landmark, decode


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
        signals = body_signals(level, None, level.source_timestamp_ns)
        self.assertAlmostEqual(signals.shoulder_tilt_deg, 0.0, places=5)
        self.assertTrue(signals.arms_raised)
        self.assertTrue(signals.shoulders_visible)
        self.assertFalse(signals.hips_visible)
        self.assertIsNone(signals.shoulder_speed)

    def test_a_missing_shoulder_is_not_replaced(self):
        one = _body({"left_shoulder": _point(0.6, 0.3), "right_elbow": _point(0.3, 0.2)})
        signals = body_signals(one, None, one.source_timestamp_ns)
        self.assertIsNone(signals.shoulder_tilt_deg)
        self.assertIsNone(signals.arms_raised)
        self.assertFalse(signals.shoulders_visible)

    def test_a_lowered_elbow_is_not_a_raised_arm(self):
        down = _body({
            "left_shoulder": _point(0.6, 0.3), "right_shoulder": _point(0.4, 0.3),
            "left_elbow": _point(0.6, 0.6), "right_elbow": _point(0.4, 0.2),
        })
        self.assertFalse(body_signals(down, None, down.source_timestamp_ns).arms_raised)

    def test_an_old_derived_frame_without_a_body_still_loads(self):
        frame = decode(DerivedSignalFrame, {
            "schema_version": 1, "timestamp_ns": 0, "hands": [],
            "two_hand": None, "head": None, "head_age_ms": None,
        })
        self.assertIsNone(frame.body)


if __name__ == "__main__":
    unittest.main()


class ThirtyThreePoints(unittest.TestCase):  # medical B1
    def _detect(self, visibility):
        import numpy as np
        from types import SimpleNamespace
        from unittest import mock
        from gesture_control import perception

        image = [SimpleNamespace(x=i / 100, y=0.5, z=0.0, visibility=visibility(i), presence=0.9) for i in range(33)]
        metres = [SimpleNamespace(x=i / 10, y=-0.2, z=0.05, visibility=visibility(i), presence=0.9) for i in range(33)]
        model = mock.Mock()
        model.detect_for_video.return_value = SimpleNamespace(pose_landmarks=[image], pose_world_landmarks=[metres])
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
