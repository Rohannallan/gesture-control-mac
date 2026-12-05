"""The face in detail for the medical layer (F1): eyes, mouth and how level the mouth is."""

import unittest

from gesture_control.face_signs import describe, face_signs
from gesture_control.perception import BLENDSHAPES, FACE_MESH_POINTS, MESH
from gesture_control.signals import HeadObservation, Landmark


def _head(left_lid=0.03, right_lid=0.03, mouth_gap=0.0, mouth_drop=0.0, scores=True):
    points = {  # a face 0.2 of the frame wide; eyes 0.1 wide, the mouth 0.1 wide
        "right_eye_outer": (0.40, 0.40), "right_eye_inner": (0.48, 0.40),
        "left_eye_inner": (0.52, 0.40), "left_eye_outer": (0.60, 0.40),
        "right_eye_top": (0.44, 0.40 - right_lid / 2), "right_eye_bottom": (0.44, 0.40 + right_lid / 2),
        "left_eye_top": (0.56, 0.40 - left_lid / 2), "left_eye_bottom": (0.56, 0.40 + left_lid / 2),
        "mouth_right": (0.45, 0.55), "mouth_left": (0.55, 0.55 + mouth_drop),
        "lip_top": (0.50, 0.55 - mouth_gap / 2), "lip_bottom": (0.50, 0.55 + mouth_gap / 2),
    }
    mesh = [Landmark(0.5, 0.5, 0.0)] * len(FACE_MESH_POINTS)
    for name, (x, y) in points.items():
        mesh[MESH[name]] = Landmark(x, y, 0.0)
    blend = tuple(0.9 if name == "eyeBlinkLeft" else 0.1 for name in BLENDSHAPES) if scores else None
    return HeadObservation(0, (Landmark(0.5, 0.5, 0.0),) * 5, None, True, tuple(mesh), blend)


class FaceSigns(unittest.TestCase):
    def test_open_eyes_a_closed_eye_and_an_open_mouth(self):
        signs = face_signs(_head(left_lid=0.004, mouth_gap=0.04), 640, 640)
        self.assertAlmostEqual(signs.right_eye_open, 0.03 / 0.08)
        self.assertAlmostEqual(signs.left_eye_open, 0.004 / 0.08)
        self.assertAlmostEqual(signs.mouth_open, 0.4)
        self.assertAlmostEqual(signs.mouth_tilt_deg, 0.0)
        self.assertEqual((signs.left_blink, signs.right_blink), (0.9, 0.1))

    def test_a_mouth_lower_on_the_person_s_left_tilts_and_level_eyes_stay_the_reference(self):
        signs = face_signs(_head(mouth_drop=0.02), 640, 640)
        self.assertGreater(signs.mouth_tilt_deg, 10)

    def test_nothing_without_a_face_or_its_outlines(self):
        self.assertIsNone(face_signs(None, 640, 480))
        self.assertIsNone(face_signs(HeadObservation(0, None, None, False), 640, 480))
        self.assertIsNone(face_signs(HeadObservation(0, (Landmark(0, 0, 0),) * 5, None, True), 640, 480))
        self.assertIsNone(face_signs(_head(scores=False), 640, 640).left_blink)
        self.assertEqual(describe(None), "Face: not seen")
        self.assertIn("mouth tilt +0 deg", describe(face_signs(_head(), 640, 640)))


if __name__ == "__main__":
    unittest.main()
