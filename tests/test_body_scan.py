"""The guided body scan (docs/identity/MEASURE_PLAN.md, S1-S3): the whole body in each picture of
the Kreo, the told height setting the scale inside it, front then side, a set pose, lines found on
the body, the two views agreeing, every size checked for sense and against the tape, and quiet when
he says "Ruby, wait"."""

import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

import drawn_body as drawn
from gesture_control.body_check import CHECKED, DOUBTFUL, SCALE, UNCHECKED, checks
from gesture_control.body_measure import Outline, ellipse, front, side
from gesture_control.body_profile import BodyProfiles
from gesture_control.body_scan import BodyScan, closing_words, kept, note_block
from gesture_control.config import SCAN_HUSH_S, SCAN_READINGS, SCAN_STILL, SCAN_TURN_S
from gesture_control.family import write_body_scan
from gesture_control.scale import write_sheet
from gesture_control.signals import BodyDerivedSignals

MAC, KREO = "mac", "kreo"
SPOKEN = {MAC: "the Mac's camera", KREO: "the Kreo webcam"}
TALL = drawn.TALL
STILL = BodyDerivedSignals(0, 0, shoulder_speed=0.0)


class Measuring(unittest.TestCase):
    def test_the_front_gives_the_drawn_sizes(self):
        sizes, problem = front(drawn.front(), TALL)
        self.assertIsNone(problem)
        for name, drawn_cm in drawn.FRONT_SIZES.items():
            self.assertAlmostEqual(sizes[name], drawn_cm, delta=0.5, msg=name)
        self.assertAlmostEqual(sizes["upper_arm"], 30.0, delta=0.5)
        self.assertAlmostEqual(sizes["shoulder_joint_h"], TALL - 32, delta=0.5)  # above the soles

    def test_the_side_gives_the_drawn_depths(self):
        sizes, problem = side(drawn.side(), TALL)
        self.assertIsNone(problem)
        for name in ("head_depth", "neck_depth", "foot"):
            self.assertAlmostEqual(sizes[name], drawn.SIDE_SIZES[name], delta=0.5, msg=name)
        profile = sizes["profile"]
        self.assertAlmostEqual(profile[round(TALL - 46)], 24.0, delta=0.5)  # the chest, 46 cm below the top
        self.assertAlmostEqual(profile[round(TALL - 98)], 17.0, delta=0.5)  # the thigh

    def test_the_told_height_sets_the_scale_inside_the_picture(self):
        """Nothing is carried across pictures: half the height, half every size."""
        sizes, _ = front(drawn.front(), TALL / 2)
        self.assertAlmostEqual(sizes["chest_width"], 16.0, delta=0.3)

    def test_a_picture_that_cannot_be_used_says_why(self):
        self.assertEqual(front(drawn.front(arms_deg=5), TALL)[1], "pose")  # arms down by the sides
        self.assertEqual(front(drawn.front(arms_deg=80), TALL)[1], "pose")  # straight out, a T
        self.assertEqual(front(drawn.front(feet=0), TALL)[1], "feet together")
        self.assertEqual(front(drawn.side(), TALL)[1], "square")
        self.assertEqual(side(drawn.front(), TALL)[1], "turn")
        for shift, problem in ((-0.2, "head cut"), (0.2, "feet cut")):  # the outline runs off the picture
            moved = drawn.front()
            moved.body = moved.body.__class__(0, moved.body.joints, True, None,
                                              tuple((x, min(1.0, max(0.0, y + shift))) for x, y in moved.body.outline))
            self.assertEqual(front(moved, TALL)[1], problem)

    def test_a_tilted_camera_is_caught_by_the_body(self):
        tilted = drawn.front_points()
        tilted = {name: (x + (170 - y) * 0.1, y) for name, (x, y) in tilted.items()}  # leaning 6 degrees
        self.assertEqual(front(drawn.picture(0, drawn.front_mask(), tilted), TALL)[1], "tilted")

    def test_two_legs_are_two_stretches(self):
        mask = drawn.front_mask()
        shape = [(x * drawn.WIDTH, y * drawn.HEIGHT) for x, y in drawn.front().body.outline]
        self.assertEqual(len(Outline(shape).runs_at(drawn.TOP + 120 * drawn.PX)), 2)
        self.assertEqual(mask.shape, (drawn.HEIGHT, drawn.WIDTH))

    def test_a_circle_s_circumference(self):
        self.assertAlmostEqual(ellipse(10.0, 10.0), 31.4159, places=3)


class Checks(unittest.TestCase):
    def test_a_size_no_adult_has_is_doubtful(self):
        """The 8 December scan's 48 cm thigh."""
        found = checks({"thigh_width": [48.0, 47, 49, 30], "hip_width": [36.0, 35, 37, 30]}, 178.0)
        self.assertEqual(found["thigh_width"][0], DOUBTFUL)
        self.assertEqual(found["hip_width"][0], UNCHECKED)

    def test_the_tape_checks_a_size(self):
        sizes = {"waist_circ": [85.0, 84, 86, 30], "hip_circ": [99.0, 98, 100, 30], "height": [178.0] * 3 + [1]}
        found = checks(sizes, 178.0, {"waist_circ": 86.0, "hip_circ": 102.0})
        self.assertEqual(found["waist_circ"], (CHECKED, "within 1.0 cm of the tape"))
        self.assertEqual(found["hip_circ"], (DOUBTFUL, "3.0 cm under the tape"))
        self.assertEqual(found["height"][0], SCALE)

    def test_a_thigh_as_wide_as_the_hips_and_what_it_makes_are_doubtful(self):
        sizes = {"thigh_width": [24.0, 23, 25, 30], "hip_width": [34.0, 33, 35, 30], "thigh_depth": [17.0, 16, 18, 30],
                 "thigh_circ": [65.0, 64, 66, 30]}
        found = checks(sizes, 178.0)
        self.assertEqual(found["thigh_width"][0], DOUBTFUL)
        self.assertEqual(found["thigh_circ"], (DOUBTFUL, "made from a doubtful width or depth"))


def _feed(scan, t, count, picture, face="Rohan", linked=False, frame=None, derived=STILL, camera=KREO):
    """`count` readings at a tenth of a second from `camera`; `picture` makes its picture from a stamp."""
    for _ in range(count):
        t += 0.1
        scan.see(camera, t, picture(round(t * 10)), derived, face, frame, linked=linked)
    return t


def _front(stamp):
    return drawn.front(stamp)


def _side(stamp):
    """Side on, his face out of view: the name holds by his body."""
    return drawn.side(stamp)


def _scan(told=TALL):
    scan = BodyScan("Rohan", KREO, SPOKEN, 0.0, told_height_cm=told)
    scan.tick(0.0)
    return scan


def _scanned(told=TALL):
    scan = _scan(told)
    t = _feed(scan, 0.0, SCAN_READINGS, _front)
    scan.tick(t)
    t = _feed(scan, t, SCAN_READINGS, _side, face=None)
    scan.tick(t)
    return scan


class TheKreoAlone(unittest.TestCase):
    """Owner, 8 December 2026: only the Kreo sees him head to toe; the Mac's camera sits on the desk."""

    def test_the_front_then_he_turns(self):
        scan = BodyScan("Rohan", KREO, SPOKEN, 0.0, told_height_cm=TALL)
        opening = scan.tick(0.0)[0]
        self.assertIn("I'll use the Kreo webcam", opening)
        self.assertIn("Stand facing the Kreo webcam", opening)
        t = _feed(scan, 0.0, SCAN_READINGS, _front)
        said = scan.tick(t)
        self.assertIn("I've got you from the front: shoulder width, joint to joint 34 centimetres", said[-1])
        self.assertIn("Now turn so your left side faces the Kreo webcam", said[-1])
        t = _feed(scan, t, SCAN_READINGS, _side, face=None)
        self.assertIn("I've got you from the side", scan.tick(t)[-1])
        self.assertTrue(scan.result.finished)
        sizes = scan.result.sizes()
        self.assertAlmostEqual(sizes["chest_circ"][0], ellipse(32.0, 24.0), delta=1.0)
        self.assertAlmostEqual(sizes["hip_circ"][0], ellipse(36.0, 22.0), delta=1.0)
        self.assertEqual(sizes["height"][0], TALL)
        self.assertEqual(scan.result.agreement(), 0.0)

    def test_the_mac_camera_counts_for_nothing(self):
        scan = _scan()
        _feed(scan, 0.0, SCAN_READINGS, _front, camera=MAC)
        self.assertEqual(scan.readings, {})

    def test_a_side_view_that_does_not_match_the_front_is_taken_again(self):
        """He or the camera moved between the views: the shoulders sit 4 cm lower side on."""
        scan = _scan()
        t = _feed(scan, 0.0, SCAN_READINGS, _front)
        scan.tick(t)
        t = _feed(scan, t, SCAN_READINGS, lambda stamp: drawn.side(stamp, shoulder_y=36), face=None)
        said = scan.tick(t)
        self.assertIsNone(scan.result)
        self.assertIn("Your side view doesn't match your front view.", " ".join(said))
        self.assertNotIn((KREO, "side"), scan.readings)
        self.assertIn((KREO, "front"), scan.readings)
        t = _feed(scan, t, SCAN_READINGS, _side, face=None)
        scan.tick(t)
        self.assertIsNotNone(scan.result)

    def test_it_counts_only_with_the_name(self):
        scan = _scan()
        said = scan.tick(_feed(scan, 0.0, SCAN_READINGS, _side, face=None))
        self.assertEqual(scan.readings, {})
        self.assertIn("Look at the Kreo webcam for a moment, so it can see your face.", said)

    def test_a_name_linked_from_the_mac_camera_counts(self):
        """His face far away on the Kreo: the Mac's camera named him, one person in each view."""
        scan = _scan()
        _feed(scan, 0.0, SCAN_READINGS, lambda stamp: drawn.front(stamp, face=False), linked=True)
        self.assertIn((KREO, "front"), scan.readings)

    def test_someone_else_s_face_counts_for_nothing(self):
        scan = _scan()
        scan.tick(_feed(scan, 0.0, SCAN_READINGS, _front, face="Nani"))
        self.assertEqual(scan.readings, {})

    def test_moving_counts_for_nothing(self):
        scan = _scan()
        t = _feed(scan, 0.0, SCAN_READINGS, _front, derived=BodyDerivedSignals(0, 0, shoulder_speed=SCAN_STILL * 2))
        self.assertIn("Good. Now hold still for a moment.", scan.tick(t))
        self.assertEqual(scan.readings, {})

    def test_the_wrong_pose_is_said_once_not_again_and_again(self):
        scan = _scan()
        said = scan.tick(_feed(scan, 0.0, 100, lambda stamp: drawn.front(stamp, arms_deg=5)))
        self.assertEqual(sum("like an A" in text for text in said), 1)

    def test_ruby_wait_keeps_her_quiet_while_the_scan_goes_on(self):
        """Owner, 8 December 2026: "Ruby speaks nonstop even when I say Ruby, stop or Ruby, wait." """
        scan = _scan()
        scan.hush(0.0)
        t = _feed(scan, 0.0, SCAN_READINGS, _front)
        self.assertEqual(scan.tick(t), [])  # measured, said nothing
        self.assertEqual(scan.step.key, "side")
        t = _feed(scan, t, 50, lambda stamp: drawn.front(stamp, arms_deg=5))  # facing it still: advice kept back
        self.assertEqual(scan.tick(t), [])
        said = scan.tick(SCAN_HUSH_S + 0.1)
        self.assertEqual(len(said), 1)
        self.assertIn("I've got you from the front", said[0])

    def test_a_camera_on_its_side_is_turned(self):
        """No upright body for SCAN_TURN_S: the Kreo may be standing on its side."""
        scan = _scan()
        sideways = drawn.side()
        joints = tuple(j.__class__(j.name, j.landmark.__class__(j.landmark.y, j.landmark.x, 0.0, 0.0, 0.0))
                       for j in sideways.body.joints)  # nothing seen surely: the pose model finds no one upright
        sideways.body = sideways.body.__class__(0, joints, True, None, sideways.body.outline)
        scan.see(KREO, 1.0, sideways, STILL, None)
        self.assertFalse(scan.needs_turn(KREO, SCAN_TURN_S - 0.1))
        self.assertTrue(scan.needs_turn(KREO, SCAN_TURN_S))
        self.assertFalse(scan.needs_turn(MAC, SCAN_TURN_S))  # only the scan's camera
        scan.turned(SCAN_TURN_S)
        self.assertFalse(scan.needs_turn(KREO, SCAN_TURN_S + 1.0))
        scan.see(KREO, 2 * SCAN_TURN_S + 1, drawn.side(1), STILL, None)
        self.assertFalse(scan.needs_turn(KREO, 2 * SCAN_TURN_S + 1))

    def test_without_a_height_the_marker_gives_it(self):
        frame = np.full((drawn.HEIGHT, drawn.WIDTH), 255, np.uint8)
        marker = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50), 0, 60)
        frame[300:360, 240:300] = marker  # 15 cm across in 60 pixels: 4 pixels a centimetre, as drawn
        frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        scan = BodyScan("Rohan", KREO, SPOKEN, 0.0)
        self.assertIn("hold the marker card flat against your chest", scan.tick(0.0)[0])
        said = scan.tick(_feed(scan, 0.0, SCAN_READINGS, _front, frame=frame))
        self.assertIn("I've got your height from the marker", said[-1])
        self.assertAlmostEqual(scan.height_cm, TALL, delta=1.0)

    def test_stopping_keeps_what_was_measured_and_says_what_was_not_done(self):
        scan = _scan()
        scan.tick(_feed(scan, 0.0, SCAN_READINGS, _front))
        scan.stop()
        self.assertEqual(scan.result.missing, ["side"])
        self.assertIn("We stopped before the side view.", closing_words(scan.result, "Saved."))
        self.assertIn("chest_width", scan.result.sizes())

    def test_without_the_scale_no_centimetres_are_kept(self):
        scan = BodyScan("Rohan", KREO, SPOKEN, 0.0)
        scan.stop()
        self.assertEqual(scan.result.sizes(), {})
        self.assertIn("Nothing was saved", closing_words(scan.result, ""))


class _Store:
    def __init__(self):
        self.saved = {}

    def load(self, name):
        return self.saved.get(name, {})

    def save(self, name, profile):
        self.saved[name] = profile

    def forget(self, name):
        self.saved.pop(name, None)


class Kept(unittest.TestCase):
    def test_a_new_scan_replaces_the_last_and_keeps_the_tape_and_height(self):
        profiles = BodyProfiles(_Store(), ("Rohan",))
        profiles.tell_height("Rohan", 178.0)
        profiles.tell_tape("Rohan", "waist_circ", 86.0)
        profiles.add_scan("Rohan", {"torso_m": [0.5, 0.49, 0.51, 30]}, {"thigh_width": [48.0, 47, 49, 30]})
        profiles.add_scan("Rohan", {}, {"waist_circ": [85.0, 84.0, 86.0, 30]}, {"thigh_width": [48.0, 47, 49, 30]})
        profile = profiles.profile("Rohan")
        self.assertNotIn("thigh_width_cm", profile)  # the earlier scan's size is gone
        self.assertEqual(profile["doubtful_thigh_width_cm"][0], 48.0)  # kept apart, not as a measurement
        self.assertEqual(profile["waist_circ_cm"][0], 85.0)
        self.assertEqual(profiles.tapes("Rohan"), {"waist_circ": 86.0})
        self.assertEqual(profiles.told_height("Rohan"), 178.0)
        self.assertEqual(profile["torso_m"][0], 0.5)

    def test_doubtful_sizes_are_not_kept_as_measurements(self):
        scan = _scanned()
        trusted, doubtful = kept(scan.result, {"waist_circ": 70.0})
        self.assertIn("waist_circ", doubtful)  # 6 cm over the tape
        self.assertNotIn("waist_circ", trusted)
        self.assertIn("hip_circ", trusted)
        words = closing_words(scan.result, "", {"waist_circ": 70.0})
        self.assertIn("1 size looks wrong, so I kept it apart: waist circumference.", words)


class FamilyNote(unittest.TestCase):
    def vault(self, people=("Rohan",)):
        folder = tempfile.TemporaryDirectory()
        root = Path(folder.name)
        (root / "Family").mkdir()
        (root / "Family" / "family.json").write_text(json.dumps(
            {"people": [{"name": name, "to_rohan": "me"} for name in people]}))
        self.addCleanup(folder.cleanup)
        return root

    def scanned(self, tapes=None):
        return note_block(_scanned().result, SPOKEN, "8 December 2026", tapes)

    def test_every_size_with_its_check(self):
        block = self.scanned({"chest_circ": 88.0})
        self.assertIn("| height | 180.0 cm |", block)
        self.assertIn("Scale: the told height, 180 cm, top of the head to the soles in each picture.", block)
        self.assertIn("Camera: the Kreo webcam (front, side).", block)
        self.assertIn("The front and side views agreed within 0.0%.", block)
        self.assertRegex(block, r"\| chest circumference \| 88\.\d cm \| .* \| checked: within 0\.\d cm of the tape \|")
        self.assertIn("| waist circumference |", block)

    def test_the_scan_goes_into_his_note_and_a_new_scan_replaces_it(self):
        root = self.vault()
        note = root / "Family" / "Rohan.md"
        note.write_text("%% family-tree\nRohan.\n%% end-family-tree\n")
        block = self.scanned()
        write_body_scan("Rohan", block, root=root)
        write_body_scan("Rohan", block.replace("8 December", "9 December"), root=root)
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


class Sheet(unittest.TestCase):
    def test_the_sheet_is_a_pdf(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "marker.pdf"
            write_sheet(path)
            data = path.read_bytes()
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        self.assertIn(b"/MediaBox [0 0 595.28 841.89]", data)  # A4, so it prints at actual size


if __name__ == "__main__":
    unittest.main()
