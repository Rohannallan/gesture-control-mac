"""The guided body scan (docs/identity/PLAN.md, I2; owner, 7 December 2026): each camera counts
readings only while it has the person's name, Ruby says what to fix, and the end says and keeps
what was measured."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from gesture_control.body_scan import BodyScan, closing_words, framing, note_block
from gesture_control.config import SCAN_READINGS, SCAN_STEP_S, SCAN_STILL
from gesture_control.family import write_body_scan
from gesture_control.signals import BodyDerivedSignals, BodyJoint, BodyObservation, HeadObservation, Landmark

_STANDING = {  # facing the camera, arms out, head to feet in view
    "nose": (0.5, 0.15), "left_ear": (0.53, 0.14), "right_ear": (0.47, 0.14),
    "left_shoulder": (0.6, 0.3), "right_shoulder": (0.4, 0.3), "left_elbow": (0.75, 0.3), "right_elbow": (0.25, 0.3),
    "left_wrist": (0.9, 0.3), "right_wrist": (0.1, 0.3), "left_hip": (0.56, 0.55), "right_hip": (0.44, 0.55),
    "left_knee": (0.56, 0.72), "right_knee": (0.44, 0.72), "left_ankle": (0.56, 0.9), "right_ankle": (0.44, 0.9),
}
MAC, KREO = "mac", "kreo"
SPOKEN = {MAC: "the Mac's camera", KREO: "the Kreo webcam"}


def _raw(stamp, points=None, face=True, drop=()):
    points = {**_STANDING, **(points or {})}
    joints = tuple(BodyJoint(name, Landmark(x, y, 0.0, 0.99, 0.99)) for name, (x, y) in points.items()
                   if name not in drop)
    nose = points["nose"]
    head = HeadObservation(0, (Landmark(*nose, 0.0),) + (Landmark(*nose, 0.0),) * 4, None, True) if face \
        else HeadObservation(0, None, None, False)
    return SimpleNamespace(body=BodyObservation(stamp, joints, True), head=head,
                           camera=SimpleNamespace(width=640, height=480))


def _derived(speed=0.0, elbows=175.0):
    return BodyDerivedSignals(0, 0, shoulder_speed=speed, left_elbow_deg=elbows, right_elbow_deg=elbows,
                              shoulder_width_m=0.36, torso_m=0.5, left_thigh_m=0.42, right_thigh_m=0.44)


class Framing(unittest.TestCase):
    def test_what_ruby_asks_for(self):
        self.assertIsNone(framing(_raw(1).body, _derived(), True))
        self.assertEqual(framing(_raw(1, drop=("left_ankle", "right_ankle")).body, _derived(), True), "feet cut")
        self.assertEqual(framing(_raw(1, drop=("nose",)).body, _derived(), True), "head cut")
        self.assertEqual(framing(_raw(1, drop=("nose", "left_ankle", "right_ankle")).body, _derived(), True),
                         "too close")
        self.assertEqual(framing(_raw(1, {"left_wrist": (0.62, 0.5), "right_wrist": (0.38, 0.5)}).body,
                                 _derived(elbows=90.0), True), "arms")
        self.assertIsNone(framing(_raw(1, {"left_wrist": (0.62, 0.5)}).body, _derived(elbows=90.0), False))
        self.assertEqual(framing(_raw(1).body, _derived(speed=SCAN_STILL * 2), True), "moving")
        self.assertEqual(framing(None, None, True), "absent")


class Turns(unittest.TestCase):
    def test_two_cameras_take_turns_and_each_counts_only_with_the_name(self):
        scan = BodyScan("Rohan", [MAC, KREO], SPOKEN, 0.0)
        self.assertIn("facing the Mac's camera", scan.tick(0.0)[0])
        t, stamp = 0.0, 0
        # The Kreo sees him from the side but has never seen his face: nothing counts there.
        for _ in range(SCAN_READINGS):
            t, stamp = t + 0.1, stamp + 1
            scan.see(MAC, t, _raw(stamp), _derived(), "Rohan")
            scan.see(KREO, t, _raw(stamp, face=False), _derived(), None)
        self.assertEqual(scan._count(KREO, "side"), 0)
        said = scan.tick(t)
        self.assertIn("turn to face the Kreo webcam", said[0])
        for _ in range(SCAN_READINGS):  # the Kreo names him; the Mac keeps his name by his body
            t, stamp = t + 0.1, stamp + 1
            scan.see(MAC, t, _raw(stamp, face=False), _derived(), None)
            scan.see(KREO, t, _raw(stamp), _derived(), "Rohan")
        self.assertIn("turn back", scan.tick(t)[0])
        for _ in range(SCAN_READINGS):
            t, stamp = t + 0.1, stamp + 1
            scan.see(MAC, t, _raw(stamp), _derived(), "Rohan")
            scan.see(KREO, t, _raw(stamp, face=False), _derived(), None)
        scan.tick(t)
        result = scan.result
        self.assertTrue(result.finished)
        self.assertEqual(result.missing, [])
        self.assertEqual(set(result.readings), {(MAC, "front"), (KREO, "front"), (MAC, "side"), (KREO, "side")})
        self.assertAlmostEqual(result.summary()["thigh_m"][0], 0.43)

    def test_someone_else_s_face_counts_for_nothing(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        scan.tick(0.0)
        for n in range(SCAN_READINGS):
            scan.see(MAC, n * 0.1, _raw(n), _derived(), "Asha")
        self.assertEqual(scan.readings, {})
        self.assertIn("Look at the Mac's camera", scan.tick(3.0)[-1])

    def test_a_stuck_step_moves_on_and_the_end_says_what_is_missing(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        scan.tick(0.0)
        for n in range(SCAN_READINGS):
            scan.see(MAC, n * 0.1, _raw(n), _derived(), "Rohan")
        scan.tick(3.0)  # front done: now the side
        scan.tick(3.0 + SCAN_STEP_S)
        self.assertEqual(scan.result.missing, [(MAC, "side")])
        words = closing_words(scan.result, SPOKEN, "")
        self.assertIn("didn't get the Mac's camera from the side", words)
        self.assertIn("thigh 43 centimetres", words)

    def test_stopping_keeps_what_was_measured_and_nothing_is_said_saved_when_empty(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        scan.stop()
        self.assertFalse(scan.result.finished)
        self.assertIn("Nothing was saved", closing_words(scan.result, SPOKEN, "kept"))


class FamilyNote(unittest.TestCase):
    def vault(self, people=("Rohan",)):
        folder = tempfile.TemporaryDirectory()
        root = Path(folder.name)
        (root / "Family").mkdir()
        (root / "Family" / "family.json").write_text(json.dumps(
            {"people": [{"name": name, "to_rohan": "me"} for name in people]}))
        self.addCleanup(folder.cleanup)
        return root

    def scanned(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        for n in range(SCAN_READINGS):
            scan.see(MAC, n * 0.1, _raw(n), _derived(), "Rohan")
        scan.stop()
        return note_block(scan.result, SPOKEN, "7 December 2026")

    def test_the_scan_goes_into_his_note_and_a_new_scan_replaces_it(self):
        root = self.vault()
        note = root / "Family" / "Rohan.md"
        note.write_text("%% family-tree\nRohan.\n%% end-family-tree\n")
        block = self.scanned()
        self.assertIn("| thigh | 43.0 cm |", block)
        write_body_scan("Rohan", block, root=root)
        write_body_scan("Rohan", block.replace("7 December", "9 December"), root=root)
        text = note.read_text()
        self.assertIn("%% family-tree", text)  # the tree's part is kept
        self.assertEqual(text.count("## Body scan"), 1)
        self.assertIn("9 December", text)

    def test_nobody_is_added_to_the_family_and_nothing_leaves_the_vault(self):
        root = self.vault()
        self.assertIsNone(write_body_scan("Stranger", "x", root=root))
        self.assertIsNone(write_body_scan("../Rohan", "x", root=root))
        self.assertFalse((root / "Family" / "Stranger.md").exists())
        self.assertIsNotNone(write_body_scan("rohan", "x", root=root))  # listed: the note is made


if __name__ == "__main__":
    unittest.main()
