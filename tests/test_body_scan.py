"""The guided body scan (docs/identity/PLAN.md, I2; owner, 7 and 8 December 2026): from the head
down, one part at a time, moving on only with steady readings and saying what they were; no time
limit; each camera counts readings only while it has the person's name."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from gesture_control.body_scan import PARTS, BodyScan, closing_words, framing, note_block
from gesture_control.config import SCAN_READINGS, SCAN_STILL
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


def _derived(speed=0.0, elbows=175.0, **changed):
    sizes = dict(ear_width_m=0.15, head_width_widths=0.6, head_top_widths=0.9, neck_width_widths=0.35,
                 shoulder_width_m=0.36, chest_width_widths=1.1, left_upper_arm_m=0.3, right_upper_arm_m=0.3,
                 left_forearm_m=0.26, right_forearm_m=0.26, torso_m=0.5, hip_width_m=0.25, left_thigh_m=0.42,
                 right_thigh_m=0.44, left_shin_m=0.4, right_shin_m=0.4)
    sizes.update(changed)
    return BodyDerivedSignals(0, 0, shoulder_speed=speed, left_elbow_deg=elbows, right_elbow_deg=elbows, **sizes)


HEAD, SHOULDERS, ARMS, TORSO, LEGS = PARTS


class Framing(unittest.TestCase):
    def test_what_ruby_asks_for_each_part(self):
        self.assertIsNone(framing(_raw(1).body, _derived(), HEAD))
        self.assertEqual(framing(_raw(1, drop=("nose",)).body, _derived(), HEAD), "head cut")
        self.assertEqual(framing(_raw(1, {"nose": (0.5, 0.01)}).body, _derived(), HEAD), "head cut")
        # The head needs no feet: the camera may be raised to see it.
        self.assertIsNone(framing(_raw(1, drop=("left_ankle", "right_ankle")).body, _derived(), HEAD))
        self.assertEqual(framing(_raw(1, drop=("left_ankle", "right_ankle")).body, _derived(), LEGS), "feet cut")
        self.assertEqual(framing(_raw(1, drop=("left_knee",)).body, _derived(), LEGS), "knees cut")
        self.assertEqual(framing(_raw(1, drop=("left_hip",)).body, _derived(), TORSO), "hips cut")
        # Nor do the legs need the head: the camera may be lowered.
        self.assertIsNone(framing(_raw(1, drop=("nose", "left_ear", "right_ear")).body, _derived(), LEGS))
        self.assertEqual(framing(_raw(1, {"left_wrist": (0.62, 0.5), "right_wrist": (0.38, 0.5)}).body,
                                 _derived(elbows=90.0), ARMS), "arms")
        self.assertIsNone(framing(_raw(1, {"left_wrist": (0.62, 0.5)}).body, _derived(elbows=90.0), TORSO))
        self.assertEqual(framing(_raw(1).body, _derived(speed=SCAN_STILL * 2), HEAD), "moving")
        self.assertEqual(framing(None, None, HEAD), "absent")


def _feed(scan, t, stamp, frames, camera=MAC, other=None, **derived):
    """`frames` readings from `camera`, which names him; `other`, if given, sees him without a face."""
    for _ in range(frames):
        t, stamp = t + 0.1, stamp + 1
        scan.see(camera, t, _raw(stamp), _derived(**derived), "Rohan")
        if other is not None:
            scan.see(other, t, _raw(stamp, face=False), _derived(**derived), None)
    return t, stamp


class Procedure(unittest.TestCase):
    def test_from_the_head_down_one_part_at_a_time_with_what_she_got(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        first = scan.tick(0.0)[0]
        self.assertIn("starting from your head", first)
        self.assertIn("so it sees your whole head", first)
        t, stamp = _feed(scan, 0.0, 0, SCAN_READINGS - 1)
        self.assertEqual(scan.tick(t), [])  # not yet: one reading short
        t, stamp = _feed(scan, t, stamp, 1)
        said = scan.tick(t)[0]
        self.assertTrue(said.startswith("I've got your head, on the Mac's camera: head width at the ears 15 centimetres"))
        self.assertIn("head width 0.60 of your shoulder width", said)
        self.assertIn("Now moving on to your neck and shoulders.", said)
        for part, following in ((SHOULDERS, "your arms"), (ARMS, "your torso and hips"), (TORSO, "your legs")):
            t, stamp = _feed(scan, t, stamp, SCAN_READINGS)
            said = scan.tick(t)[0]
            self.assertTrue(said.startswith(f"I've got {part.said}"), said)
            self.assertIn(f"Now moving on to {following}.", said)
        t, stamp = _feed(scan, t, stamp, SCAN_READINGS)
        self.assertIn("I've got your legs", scan.tick(t)[0])
        self.assertTrue(scan.result.finished)
        self.assertEqual(scan.result.missing, [])
        self.assertAlmostEqual(scan.result.summary()["thigh_m"][0], 0.43)

    def test_no_time_limit_a_part_waits_for_its_readings(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        scan.tick(0.0)
        for n in range(SCAN_READINGS):  # the top of the head is cut off: no head readings
            scan.see(MAC, n * 0.1, _raw(n), _derived(head_top_widths=None), "Rohan")
        said = scan.tick(3.0)
        self.assertIn("can't see your whole head", said[-1])
        self.assertEqual(scan.tick(100000.0), [])
        self.assertIsNone(scan.result)

    def test_readings_that_do_not_agree_do_not_count_as_done(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        scan.tick(0.0)
        for n in range(SCAN_READINGS * 2):
            scan.see(MAC, n * 0.1, _raw(n), _derived(ear_width_m=0.1 if n % 2 else 0.2), "Rohan")
        said = scan.tick(10.0)
        self.assertNotIn("I've got your head", " ".join(said))
        self.assertIn("Hold still a little longer", said[-1])
        t, stamp = _feed(scan, 10.0, 1000, SCAN_READINGS)  # then still: the newest readings agree
        self.assertIn("I've got your head", scan.tick(t)[0])

    def test_two_cameras_take_turns_and_each_counts_only_with_the_name(self):
        scan = BodyScan("Rohan", [MAC, KREO], SPOKEN, 0.0)
        self.assertIn("First with the Mac's camera, then with the Kreo webcam", scan.tick(0.0)[0])
        t, stamp = 0.0, 0
        said = []
        for _ in PARTS:  # the Kreo sees him from the side but has never seen his face: nothing counts there
            t, stamp = _feed(scan, t, stamp, SCAN_READINGS, MAC, KREO)
            said = scan.tick(t)
        self.assertNotIn((KREO, "side"), scan.readings)
        self.assertIn("Now turn to face the Kreo webcam", said[0])
        self.assertIn("again from your head", said[0])
        # The Kreo names him; the Mac keeps his name by his body and adds the lengths from the side.
        for _ in PARTS:
            for _ in range(SCAN_READINGS):
                t, stamp = t + 0.1, stamp + 1
                scan.see(MAC, t, _raw(stamp, face=False), _derived(), None)
                scan.see(KREO, t, _raw(stamp), _derived(), "Rohan")
            said = scan.tick(t)
        self.assertIn("I've got your legs, on the Kreo webcam", said[0])
        result = scan.result
        self.assertTrue(result.finished)
        self.assertEqual(set(result.readings), {(MAC, "front"), (KREO, "front"), (MAC, "side")})
        self.assertEqual(set(result.readings[(MAC, "side")]), {"upper_arm_m", "forearm_m", "torso_m", "thigh_m",
                                                               "shin_m"})  # no widths from the side

    def test_someone_else_s_face_counts_for_nothing(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        scan.tick(0.0)
        for n in range(SCAN_READINGS):
            scan.see(MAC, n * 0.1, _raw(n), _derived(), "Asha")
        self.assertEqual(scan.readings, {})
        self.assertIn("Look at the Mac's camera", scan.tick(3.0)[-1])

    def test_stopping_keeps_what_was_measured_and_says_what_was_not_done(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        scan.tick(0.0)
        t, stamp = _feed(scan, 0.0, 0, SCAN_READINGS)
        scan.tick(t)
        scan.stop()
        self.assertFalse(scan.result.finished)
        self.assertEqual(scan.result.missing, [(MAC, part.key) for part in PARTS[1:]])
        words = closing_words(scan.result, SPOKEN, "")
        self.assertIn("We stopped before your neck and shoulders, your arms", words)
        empty = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        empty.stop()
        self.assertIn("Nothing was saved", closing_words(empty.result, SPOKEN, "kept"))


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
        t, stamp = 0.0, 0
        for _ in PARTS:
            t, stamp = _feed(scan, t, stamp, SCAN_READINGS)
            scan.tick(t)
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
