"""The posture report (medical B5) summarises what each measurement reads in a held posture."""

import unittest
from types import SimpleNamespace

from gesture_control.posture_report import POSTURES, SETTLE_S, report, summary


def _body(**values):
    fields = dict.fromkeys(("head_rise_widths", "neck_forward_deg", "shoulders_visible", "hips_visible"))
    fields.update(values)
    return SimpleNamespace(**{name: fields.get(name) for name in fields},
                           **{name: None for name in ("head_offset_widths", "shoulder_span", "shoulder_mid_y",
                                                      "shoulder_tilt_deg", "back_tilt_deg", "head_hip_widths",
                                                      "back_tilt_rate", "head_hip_rate", "neck_side_deg",
                                                      "ear_above_shoulder_m",
                                                      "trunk_forward_deg", "trunk_side_deg", "left_elbow_deg",
                                                      "right_elbow_deg", "left_knee_deg", "right_knee_deg",
                                                      "left_wrist_to_nose_m", "right_wrist_to_nose_m",
                                                      "left_wrist_to_chest_m", "right_wrist_to_chest_m",
                                                      "head_width_widths", "neck_width_widths", "chest_width_widths",
                                                      "head_top_widths", "shoulder_width_m", "hip_width_m",
                                                      "ear_width_m", "torso_m", "left_upper_arm_m",
                                                      "right_upper_arm_m", "left_forearm_m", "right_forearm_m",
                                                      "left_thigh_m", "right_thigh_m", "left_shin_m", "right_shin_m")})


class Summary(unittest.TestCase):
    def test_the_settling_seconds_are_left_out_and_unseen_values_are_absent(self):
        rows = [(0.0, True, _body(head_rise_widths=0.1, shoulders_visible=True))]  # getting into the posture
        rows += [(SETTLE_S + i * 0.1, True, _body(head_rise_widths=0.6 + i * 0.001, shoulders_visible=True))
                 for i in range(100)]
        rows += [(SETTLE_S + 15.0, False, None), (SETTLE_S * 3 + 15.0, True, _body(head_rise_widths=0.1))]
        values, share = summary(rows)
        middle, low, high, count = values["head_rise_widths"]
        self.assertAlmostEqual(middle, 0.65, places=2)
        self.assertGreater(low, 0.6)
        self.assertEqual(count, 100)
        self.assertNotIn("neck_forward_deg", values)
        self.assertEqual(share["hips"], 0.0)
        self.assertLess(share["face"], 1.0)

    def test_no_readings_and_no_recordings(self):
        self.assertEqual(summary([]), ({}, {}))
        self.assertIn("No posture recordings yet", report([]))

    def test_the_report_names_the_posture(self):
        values, share = summary([(float(i), True, _body(head_rise_widths=0.5, shoulders_visible=True)) for i in range(30)])
        text = report([("p04", "P04", (values, share))])
        self.assertIn(POSTURES["P04"], text)
        self.assertIn("| head_rise_widths | 0.50 |", text)


if __name__ == "__main__":
    unittest.main()
