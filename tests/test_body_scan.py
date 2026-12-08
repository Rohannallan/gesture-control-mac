"""The guided body scan (docs/identity/PLAN.md, I2; owner, 7 and 8 December 2026): the marker's
scale first, then from the head down, one part at a time, then side on; moving on only with steady
readings and saying them in centimetres; no time limit; each camera counts readings only while it
has the person's name."""

import json
import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

from gesture_control.body_measure import ellipse, front, side
from gesture_control.body_profile import BodyProfiles
from gesture_control.body_scan import PARTS, SCALE_STEP, SIDE_PARTS, BodyScan, closing_words, framing, note_block
from gesture_control.config import MARKER_SIDE_CM, SCAN_READINGS, SCAN_STILL
from gesture_control.family import write_body_scan
from gesture_control.scale import marker_cm_per_pixel, write_sheet
from gesture_control.signals import BodyDerivedSignals, BodyJoint, BodyObservation, HeadObservation, Landmark

_STANDING = {  # facing the camera, arms out, head to feet in view
    "nose": (0.5, 0.15), "left_ear": (0.53, 0.14), "right_ear": (0.47, 0.14),
    "left_shoulder": (0.6, 0.3), "right_shoulder": (0.4, 0.3), "left_elbow": (0.75, 0.3), "right_elbow": (0.25, 0.3),
    "left_wrist": (0.9, 0.3), "right_wrist": (0.1, 0.3), "left_hip": (0.56, 0.55), "right_hip": (0.44, 0.55),
    "left_knee": (0.56, 0.72), "right_knee": (0.44, 0.72), "left_ankle": (0.56, 0.9), "right_ankle": (0.44, 0.9),
}
_SIDE_ON = {**_STANDING, "left_shoulder": (0.5, 0.3), "right_shoulder": (0.52, 0.3), "left_hip": (0.5, 0.55),
            "right_hip": (0.51, 0.55), "left_knee": (0.5, 0.72), "right_knee": (0.51, 0.72)}
_FRONT_OUTLINE = ((0.38, 0.05), (0.62, 0.05), (0.62, 0.95), (0.38, 0.95))  # 1.2 shoulder spans wide
_SIDE_OUTLINE = ((0.44, 0.05), (0.56, 0.05), (0.56, 0.95), (0.44, 0.95))  # 0.64 torso lengths deep
MAC, KREO = "mac", "kreo"
SPOKEN = {MAC: "the Mac's camera", KREO: "the Kreo webcam"}
_SHOULDER_PX = 0.2 * 640  # 128 pixels between the shoulders


def _marker_frame(side_px=64):
    """A frame with the marker in it, `side_px` pixels across."""
    frame = np.full((480, 640), 255, np.uint8)
    marker = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50), 0, side_px)
    frame[300:300 + side_px, 400:400 + side_px] = marker
    return cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)


_FRAME = _marker_frame()
_SHOULDER_CM = _SHOULDER_PX * MARKER_SIDE_CM / 64  # 30 centimetres


def _raw(stamp, points=None, face=True, drop=(), outline=_FRONT_OUTLINE, posture=None):
    points = {**(posture or _STANDING), **(points or {})}
    joints = tuple(BodyJoint(name, Landmark(x, y, 0.0, 0.99, 0.99)) for name, (x, y) in points.items()
                   if name not in drop)
    nose = points["nose"]
    head = HeadObservation(0, (Landmark(*nose, 0.0),) + (Landmark(*nose, 0.0),) * 4, None, True) if face \
        else HeadObservation(0, None, None, False)
    return SimpleNamespace(body=BodyObservation(stamp, joints, True, None, outline), head=head,
                           camera=SimpleNamespace(width=640, height=480))


def _side_raw(stamp, face=False):
    return _raw(stamp, face=face, outline=_SIDE_OUTLINE, posture=_SIDE_ON, drop=("right_shoulder",))


def _derived(speed=0.0, elbows=175.0, **changed):
    sizes = dict(ear_width_m=0.15, shoulder_width_m=0.36, left_upper_arm_m=0.3, right_upper_arm_m=0.3,
                 left_forearm_m=0.26, right_forearm_m=0.26, torso_m=0.5, hip_width_m=0.25, left_thigh_m=0.42,
                 right_thigh_m=0.44, left_shin_m=0.4, right_shin_m=0.4)
    sizes.update(changed)
    return BodyDerivedSignals(0, 0, shoulder_speed=speed, left_elbow_deg=elbows, right_elbow_deg=elbows, **sizes)


HEAD, SHOULDERS, ARMS, TORSO, LEGS = PARTS
_UPPER = ("nose", "left_ear", "right_ear", "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
          "left_wrist", "right_wrist")
_HIPS_AND_BELOW = ("left_hip", "right_hip", "left_knee", "right_knee", "left_ankle", "right_ankle")
_TOLD = 0.9 * 480 / _SHOULDER_PX * _SHOULDER_CM  # 101.25 cm: the same scale as the marker's


class Framing(unittest.TestCase):
    def test_what_ruby_asks_for_each_part(self):
        self.assertIsNone(framing(_raw(1).body, _derived(), HEAD))
        self.assertEqual(framing(_raw(1, drop=("nose",)).body, _derived(), HEAD), "head cut")
        self.assertEqual(framing(_raw(1, {"nose": (0.5, 0.01)}).body, _derived(), HEAD), "head cut")
        # The head needs no feet: the camera may be raised to see it.
        self.assertIsNone(framing(_raw(1, drop=("left_ankle", "right_ankle")).body, _derived(), HEAD))
        self.assertEqual(framing(_raw(1, drop=("left_ankle", "right_ankle")).body, _derived(), LEGS), "feet cut")
        self.assertEqual(framing(_raw(1, drop=("left_knee",)).body, _derived(), LEGS), "knees cut")
        # The camera at the face need not see the hips for the neck and shoulders, nor, lowered, the
        # shoulders for the legs.
        self.assertIsNone(framing(_raw(1, drop=_HIPS_AND_BELOW).body, _derived(), SHOULDERS))
        self.assertIsNone(framing(_raw(1, drop=_UPPER).body, _derived(), LEGS))
        self.assertEqual(framing(_raw(1, drop=("left_hip",)).body, _derived(), TORSO), "hips cut")
        # Nor do the legs need the head: the camera may be lowered.
        self.assertEqual(framing(_raw(1, {"left_wrist": (0.62, 0.5), "right_wrist": (0.38, 0.5)}).body,
                                 _derived(elbows=90.0), ARMS), "arms")
        self.assertIsNone(framing(_raw(1, {"left_wrist": (0.62, 0.5)}).body, _derived(elbows=90.0), TORSO))
        self.assertEqual(framing(_raw(1).body, _derived(speed=SCAN_STILL * 2), HEAD), "moving")
        self.assertEqual(framing(None, None, HEAD), "absent")


class Measuring(unittest.TestCase):
    def test_widths_from_the_front_in_shoulder_spans_and_the_legs_in_hip_spans(self):
        found = front(_raw(1))
        for size in ("head_w", "neck_w", "chest_w", "waist_w", "hips_w", "span"):
            self.assertAlmostEqual(found[size], 1.2, places=3, msg=size)
        hip_px = 0.12 * 640
        for size in ("thigh_w", "calf_w"):
            self.assertAlmostEqual(found[size], 0.24 * 640 / hip_px, places=3, msg=size)
        self.assertAlmostEqual(found["head_top"], (0.3 - 0.05) * 480 / _SHOULDER_PX)
        self.assertAlmostEqual(found["torso_v"], (0.55 - 0.3) * 480 / _SHOULDER_PX)
        self.assertAlmostEqual(found["hips_span"], hip_px / _SHOULDER_PX)
        self.assertAlmostEqual(found["leg_v"], (0.95 - 0.55) * 480 / hip_px)
        # A head cut off by the top of the frame has no head top: never a made-up number.
        cut = front(_raw(1, outline=((0.38, 0.0), (0.62, 0.0), (0.62, 0.95), (0.38, 0.95))))
        self.assertNotIn("head_top", cut)

    def test_the_legs_need_no_shoulders(self):
        legs_only = front(_raw(1, drop=("nose", "left_ear", "right_ear", "left_shoulder", "right_shoulder")))
        self.assertEqual(set(legs_only), {"thigh_w", "calf_w", "leg_v"})

    def test_depths_from_the_side_in_torso_lengths(self):
        found = side(_side_raw(1))
        for size in ("head_d", "neck_d", "chest_d", "waist_d", "hips_d"):
            self.assertAlmostEqual(found[size], 0.12 * 640 / (0.25 * 480), places=2, msg=size)
        self.assertAlmostEqual(found["thigh_d"], 0.12 * 640 / (0.17 * 480), places=2)  # in thigh lengths

    def test_a_circle_s_circumference(self):
        self.assertAlmostEqual(ellipse(10, 10), math.pi * 10, places=6)


class Scale(unittest.TestCase):
    def test_the_marker_gives_centimetres_and_counts_only_flat(self):
        self.assertAlmostEqual(marker_cm_per_pixel(_FRAME), MARKER_SIDE_CM / 64, places=3)
        self.assertIsNone(marker_cm_per_pixel(cv2.resize(_FRAME, (320, 480))))  # squashed: not flat
        self.assertIsNone(marker_cm_per_pixel(np.full((480, 640, 3), 255, np.uint8)))

    def test_the_sheet_is_a_pdf(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "marker.pdf"
            write_sheet(path)
            data = path.read_bytes()
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        self.assertIn(b"/MediaBox [0 0 595.28 841.89]", data)  # A4, so it prints at actual size


def _feed(scan, t, stamp, frames, camera=MAC, other=None, raw=None, face="Rohan", frame=_FRAME, **derived):
    """`frames` readings from `camera`; `other`, if given, sees him without a face."""
    for _ in range(frames):
        t, stamp = t + 0.1, stamp + 1
        seen = raw(stamp) if raw is not None else _raw(stamp)
        scan.see(camera, t, seen, _derived(**derived), face if raw is None else None, frame)
        if other is not None:
            scan.see(other, t, _raw(stamp, face=False), _derived(**derived), None, frame)
    return t, stamp


def _whole_round(scan, t, stamp, camera=MAC, other=None):
    """Every front part, then the side, on `camera`. Returns the time, the stamp and what Ruby said."""
    said = []
    for _ in PARTS:
        t, stamp = _feed(scan, t, stamp, SCAN_READINGS, camera, other)
        said += scan.tick(t)
    for _ in SIDE_PARTS:
        t, stamp = _feed(scan, t, stamp, SCAN_READINGS, camera, raw=_side_raw)
        said += scan.tick(t)
    return t, stamp, said


class Procedure(unittest.TestCase):
    def test_from_the_head_down_and_his_height_sets_the_scale_once_the_feet_are_seen(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0, told_height_cm=_TOLD)
        first = scan.tick(0.0)[0]
        self.assertIn("starting from your head, and you'll move the camera down", first)
        self.assertIn("Put the Mac's camera level with your face", first)
        t, stamp = _feed(scan, 0.0, 0, SCAN_READINGS - 1, frame=None)
        self.assertEqual(scan.tick(t), [])  # not yet: one reading short
        t, stamp = _feed(scan, t, stamp, 1, frame=None)
        said = scan.tick(t)[0]
        # Before the feet: the camera's own estimate, 1.2 shoulder spans of its 36 centimetres.
        self.assertIn("I've got your head, on the Mac's camera: width between the ears about 15 centimetres, head "
                      "width about 43 centimetres", said)
        self.assertIn("Now moving on to your neck and shoulders. Keep the Mac's camera where it is", said)
        said = []
        for _ in PARTS[1:]:
            t, stamp = _feed(scan, t, stamp, SCAN_READINGS, frame=None)
            said += scan.tick(t)
        self.assertEqual([line.split(",")[0] for line in said],
                         ["I've got your neck and shoulders", "I've got your arms", "I've got your chest",
                          "I've got your legs"])
        self.assertIn("I couldn't see your hand length", said[1])  # no 3D skeleton in this picture
        self.assertIn("now sets the scale. The camera's own estimate was 20% too big", said[-1])
        self.assertIn("Turn so your left side faces it", said[-1])
        t, stamp = _feed(scan, t, stamp, SCAN_READINGS, raw=_side_raw)
        said = scan.tick(t)[0]
        self.assertIn("I've got your legs side on", said)
        self.assertIn("thigh circumference", said)
        self.assertIn("Raise the Mac's camera back", said)
        t, stamp = _feed(scan, t, stamp, SCAN_READINGS, raw=_side_raw)
        said = scan.tick(t)[0]
        self.assertIn("waist circumference", said)
        result = scan.result
        self.assertTrue(result.finished)
        self.assertEqual(result.missing, [])
        self.assertNotIn((MAC, "scale"), result.readings)  # no marker was needed
        sizes = result.sizes()
        self.assertAlmostEqual(sizes["height"][0], _TOLD)
        self.assertAlmostEqual(sizes["shoulder_width"][0], _SHOULDER_CM)
        self.assertAlmostEqual(sizes["thigh_width"][0], 36.0)
        self.assertAlmostEqual(sizes["thigh"][0], 0.43 * 30 / 0.36)
        self.assertAlmostEqual(sizes["leg_length"][0], (0.43 + 0.4) * 30 / 0.36)
        torso_cm = 0.5 * 30 / 0.36
        self.assertAlmostEqual(sizes["waist_depth"][0], 0.64 * torso_cm, places=1)  # the torso leans a little
        self.assertAlmostEqual(sizes["waist_circ"][0], ellipse(36, 0.64 * torso_cm), places=1)

    def test_the_name_holds_while_the_camera_is_moved_down(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0, told_height_cm=_TOLD)
        t, stamp = _feed(scan, 0.0, 0, SCAN_READINGS)  # the head: his face names him
        for _ in PARTS[1:4]:
            scan.tick(t)
            t, stamp = _feed(scan, t, stamp, SCAN_READINGS)
        scan.tick(t)
        t += 10.0  # the camera is moved: nothing in view for 10 seconds
        for _ in range(SCAN_READINGS):  # now only the legs: no face, no shoulders
            t, stamp = t + 0.1, stamp + 1
            scan.see(MAC, t, _raw(stamp, face=False, drop=_UPPER), _derived(), None)
        self.assertIn("I've got your legs", scan.tick(t)[0])

    def test_a_long_gap_loses_the_name(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0, told_height_cm=_TOLD)
        t, stamp = _feed(scan, 0.0, 0, SCAN_READINGS)
        scan.tick(t)
        t += 60.0  # gone for a minute: it may not be him who comes back
        for _ in range(SCAN_READINGS):
            t, stamp = t + 0.1, stamp + 1
            scan.see(MAC, t, _raw(stamp, face=False), _derived(), None)
        self.assertIn("I've lost track of you", scan.tick(t)[-1])

    def test_without_a_height_the_marker_sets_the_scale(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        self.assertIn("Hold the marker card flat", scan.tick(0.0)[0])
        for n in range(SCAN_READINGS):  # no marker in the picture: nothing counts
            scan.see(MAC, n * 0.1, _raw(n), _derived(), "Rohan", np.full((480, 640, 3), 255, np.uint8))
        self.assertIn("I can't see the marker", scan.tick(3.0)[-1])
        t, stamp = _feed(scan, 3.0, 100, SCAN_READINGS)
        said = scan.tick(t)[0]
        self.assertIn("I've got the scale, on the Mac's camera: shoulder width, joint to joint 30 centimetres", said)
        self.assertIn("Tell me your height some time", said)
        self.assertIn("Now moving on to your head.", said)
        t, stamp = _feed(scan, t, stamp, SCAN_READINGS)
        self.assertIn("head width 36 centimetres", scan.tick(t)[0])  # with the marker, no "about"

    def test_no_time_limit_a_part_waits_for_its_readings(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0, told_height_cm=_TOLD)
        scan.tick(0.0)
        cut = ((0.38, 0.0), (0.62, 0.0), (0.62, 0.95), (0.38, 0.95))  # the top of the head is cut off
        for n in range(SCAN_READINGS):
            scan.see(MAC, n * 0.1, _raw(1000 + n, outline=cut), _derived(), "Rohan")
        self.assertIn("can't see your whole head", scan.tick(10.0)[-1])
        self.assertEqual(scan.tick(100000.0), [])
        self.assertIsNone(scan.result)

    def test_readings_that_do_not_agree_do_not_count_as_done(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0, told_height_cm=_TOLD)
        t, stamp = _feed(scan, 0.0, 0, SCAN_READINGS)
        scan.tick(t)  # the head: now the neck, shoulders and chest
        for n in range(SCAN_READINGS * 2):
            scan.see(MAC, t + n * 0.1, _raw(1000 + n), _derived(shoulder_width_m=0.3 if n % 2 else 0.4), "Rohan")
        said = scan.tick(t + 10)
        self.assertNotIn("I've got your neck", " ".join(said))
        self.assertIn("Hold still a little longer", said[-1])
        t, stamp = _feed(scan, t + 10, 2000, SCAN_READINGS)  # then still: the newest readings agree
        self.assertIn("I've got your neck", scan.tick(t)[0])

    def test_two_cameras_take_turns_and_each_counts_only_with_the_name(self):
        scan = BodyScan("Rohan", [MAC, KREO], SPOKEN, 0.0)
        self.assertIn("First with the Mac's camera, then with the Kreo webcam", scan.tick(0.0)[0])
        t, stamp = _feed(scan, 0.0, 0, SCAN_READINGS, MAC, KREO)
        scan.tick(t)
        t, stamp, said = _whole_round(scan, t, stamp, MAC, KREO)
        self.assertIn("That's every part on the Mac's camera. Now turn to face the Kreo webcam", said[-1])
        self.assertIn("again from your head", said[-1])
        self.assertNotIn((KREO, "front"), scan.readings)  # it had never seen his face
        t, stamp, said = _whole_round(scan, t, stamp, KREO)
        self.assertIn("I've got your head and body side on, on the Kreo webcam", said[-1])
        result = scan.result
        self.assertTrue(result.finished)
        self.assertEqual(set(result.readings), {(MAC, "scale"), (MAC, "front"), (MAC, "side"), (KREO, "front"),
                                                (KREO, "side")})
        self.assertEqual(result.sizes()["height"][3], 2)  # a height added up on each camera, one scale

    def test_side_on_the_name_holds_by_the_body(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        t, stamp = _feed(scan, 0.0, 0, SCAN_READINGS)
        scan.tick(t)
        t, stamp, _ = _whole_round(scan, t, stamp)
        self.assertTrue(scan.result.finished)  # the side readings counted with one shoulder in view

    def test_someone_else_s_face_counts_for_nothing(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        scan.tick(0.0)
        _feed(scan, 0.0, 0, SCAN_READINGS, face="Asha")
        self.assertEqual(scan.readings, {})
        self.assertIn("Look at the Mac's camera", scan.tick(3.0)[-1])

    def test_the_same_advice_is_not_repeated_again_and_again(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0, told_height_cm=_TOLD)
        scan.tick(0.0)
        said = []
        for n in range(290):  # 29 seconds of someone else's face
            scan.see(MAC, n * 0.1, _raw(n), _derived(), "Asha")
            said += scan.tick(n * 0.1)
        self.assertEqual(len(said), 1)
        scan.see(MAC, 31.0, _raw(1000), _derived(), "Asha")
        self.assertEqual(len(scan.tick(31.0)), 1)  # said again after SCAN_REPEAT_S

    def test_stopping_keeps_what_was_measured_and_says_what_was_not_done(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        t, stamp = _feed(scan, 0.0, 0, SCAN_READINGS)
        scan.tick(t)
        t, stamp = _feed(scan, t, stamp, SCAN_READINGS)
        scan.tick(t)
        scan.stop()
        self.assertFalse(scan.result.finished)
        self.assertEqual(scan.result.missing, [(MAC, step.key) for step in PARTS[1:] + SIDE_PARTS])
        words = closing_words(scan.result, SPOKEN, "")
        self.assertIn("We stopped before your neck and shoulders, your arms", words)
        empty = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        empty.stop()
        self.assertEqual(empty.result.missing[0], (MAC, SCALE_STEP.key))
        self.assertIn("Nothing was saved", closing_words(empty.result, SPOKEN, "kept"))

    def test_without_the_scale_no_centimetres_are_kept(self):
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0)
        scan.see(MAC, 0.1, _raw(1), _derived(), "Rohan", None)
        scan.stop()
        self.assertEqual(scan.result.sizes(), {})
        self.assertIn("No scale this time", note_block(scan.result, SPOKEN, "8 December 2026"))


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
    def test_the_profile_keeps_centimetres_and_the_told_height(self):
        profiles = BodyProfiles(_Store(), ("Rohan",))
        profiles.tell_height("Rohan", 178.0)
        profiles.add_scan("Rohan", {"torso_m": [0.5, 0.49, 0.51, 30]}, {"waist_circ": [80.0, 78.0, 82.0, 30]})
        profile = profiles.profile("Rohan")
        self.assertEqual(profile["waist_circ_cm"][0], 80.0)
        self.assertEqual(profiles.told_height("Rohan"), 178.0)
        self.assertEqual(profile["torso_m"][0], 0.5)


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
        scan = BodyScan("Rohan", [MAC], SPOKEN, 0.0, told_height_cm=_TOLD)
        _whole_round(scan, 0.0, 0)
        return note_block(scan.result, SPOKEN, "7 December 2026")

    def test_the_scan_goes_into_his_note_and_a_new_scan_replaces_it(self):
        root = self.vault()
        note = root / "Family" / "Rohan.md"
        note.write_text("%% family-tree\nRohan.\n%% end-family-tree\n")
        block = self.scanned()
        self.assertIn("| height | 101.2 cm |", block)
        self.assertIn("| waist circumference |", block)
        self.assertIn("Scale: the told height, 101 cm.", block)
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
