"""The proof report for breathing and activity."""

import unittest
from types import SimpleNamespace

from gesture_control.activity import Activity
from gesture_control.breathing import Breathing
from gesture_control.proof_report import expected, report, section


class ProofReport(unittest.TestCase):
    def test_what_each_take_should_read(self):
        self.assertEqual(expected("B01", ""), 10.0)
        self.assertEqual(expected("B03", "counted 14"), 14.0)
        self.assertIsNone(expected("B03", ""))
        self.assertEqual(expected("B05", ""), "moving")

    def test_a_section_reads_from_the_first_full_window(self):
        rows = [(25, Breathing("unclear"), Activity(20.0, 0.0, 0.0)),
                (30, Breathing("measured", 10.2, 6.0, 0.01), Activity(25.0, 0.0, 0.0)),
                (35, Breathing("measured", 9.8, 6.0, 0.01), Activity(None, None, None))]
        text = "\n".join(section("b01", "B01", "", rows))
        self.assertIn("measured 100%", text)
        self.assertIn("middle rate 10.0 a minute", text)
        self.assertIn("| 35 | 9.8/min | 6.0 | 0.010 | unavailable | unseen |", text)
        self.assertIn("No B or A takes yet", report([]))


if __name__ == "__main__":
    unittest.main()
