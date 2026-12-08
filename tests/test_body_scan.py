"""The body scan (docs/identity/SCAN_SOP.md): each size its own job with its own conditions, the scale
held a moment when the head or feet leave the picture, two passes with a step out between them,
every size checked in order (both passes, the adult range, proportion, the passes agreeing, the
tape), pictures kept only until the scan is saved, and quiet when he says "Ruby, wait"."""

import json
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

import drawn_body as drawn
from gesture_control.body_check import CONSISTENT, DOUBTFUL, NOT_MEASURED, SCALE, VERIFIED, verdicts
from gesture_control.body_measure import Outline, ellipse, front, holds, look, scale_of, side
from gesture_control.body_profile import BodyProfiles
from gesture_control.body_scan import AWAY, FRONT, SIDE, BodyScan, closing_words, kept, note_block, replay
from gesture_control.config import (SCAN_AWAY_S, SCAN_HOLD, SCAN_HOLD_S, SCAN_HUSH_S, SCAN_PROBLEM_S, SCAN_READINGS,
                                    SCAN_STILL, SCAN_STUCK_S, SCAN_TURN_S)
from gesture_control.family import write_body_scan
from gesture_control.scale import write_sheet
from gesture_control.scan_pictures import ScanPictures, clear
from gesture_control.signals import BodyDerivedSignals, HeadObservation

MAC, KREO = "mac", "kreo"
SPOKEN = {MAC: "the Mac's camera", KREO: "the Kreo webcam"}
TALL = drawn.TALL
STILL = BodyDerivedSignals(0, 0, shoulder_speed=0.0)
RECORDED = Path(__file__).resolve().parent.parent / "recordings" / "gesture-20261208-205915-261202"


def _measure(picture, lines=None):
    view, problem = look(picture)
    assert problem is None, problem
    scale, problem = scale_of(view, TALL, 0.0)
    assert problem is None, problem
    return (front(view, scale) if lines is None else side(view, scale, lines)), view, scale


def _shifted(picture, shift):
    """The same picture with the body moved down by `shift` of the picture's height, its outline cut at the
    picture's edges."""
    body = picture.body
    joints = tuple(j.__class__(j.name, j.landmark.__class__(j.landmark.x, j.landmark.y + shift, 0.0, 0.99, 0.99))
                   for j in body.joints)
    picture.body = body.__class__(body.source_timestamp_ns, joints, True, None,
                                  tuple((x, min(1.0, max(0.0, y + shift))) for x, y in body.outline))
    return picture


def _lying(picture):
    """The picture of a camera on its side: the body lies across it, every joint seen surely."""
    joints = tuple(j.__class__(j.name, j.landmark.__class__(j.landmark.y, j.landmark.x, 0.0, 0.99, 0.99))
                   for j in picture.body.joints)
    picture.body = picture.body.__class__(0, joints, True, None, picture.body.outline)
    return picture


class Measuring(unittest.TestCase):
    def test_the_front_gives_the_drawn_sizes(self):
        (sizes, refused), _, _ = _measure(drawn.front())
        self.assertEqual(refused, {})
        for name, drawn_cm in drawn.FRONT_SIZES.items():
            self.assertAlmostEqual(sizes[name], drawn_cm, delta=0.5, msg=name)
        self.assertAlmostEqual(sizes["left_upper_arm"], 30.0, delta=0.5)
        self.assertAlmostEqual(sizes["right_forearm"], 26.0, delta=0.5)
        self.assertAlmostEqual(sizes["shoulder_joint_h"], TALL - 32, delta=0.5)  # above the soles

    def test_the_side_gives_the_drawn_depths_at_the_front_s_lines(self):
        (sizes, refused), _, _ = _measure(drawn.side(), {"chest": TALL - 46, "thigh": TALL - 98})
        self.assertEqual(refused, {})
        for name in ("head_depth", "neck_depth", "foot", "chest_depth", "thigh_depth"):
            self.assertAlmostEqual(sizes[name], drawn.SIDE_SIZES[name], delta=0.5, msg=name)
        self.assertAlmostEqual(sizes["side_shoulder_h"], TALL - 32, delta=0.5)

    def test_the_told_height_sets_the_scale_inside_the_picture(self):
        view, _ = look(drawn.front())
        scale, _ = scale_of(view, TALL / 2, 0.0)
        self.assertAlmostEqual(front(view, scale)[0]["chest_width"], 16.0, delta=0.3)

    def test_each_size_is_refused_on_its_own(self):
        """Owner, 8 December 2026: "treat every measurement as a standalone"."""
        (sizes, refused), _, _ = _measure(drawn.front(arms_deg=5))  # arms down by the sides
        self.assertEqual(refused["shoulder_width"], "pose")
        self.assertEqual(refused["waist_width"], "pose")
        self.assertIn("thigh_width", sizes)
        self.assertIn("head_width", sizes)
        (sizes, refused), _, _ = _measure(drawn.front(feet=0))  # legs together
        self.assertEqual(refused["thigh_width"], "feet together")
        self.assertEqual(refused["hip_width"], "feet together")
        self.assertIn("chest_width", sizes)
        self.assertIn("waist_width", sizes)
        self.assertIn("shoulder_width", sizes)

    def test_a_bent_elbow_refuses_only_that_arm(self):
        points = drawn.front_points()
        points["left_wrist"] = (points["left_elbow"][0] + 20, points["left_elbow"][1])  # forearm out level
        (sizes, refused), _, _ = _measure(drawn.picture(0, drawn.front_mask(), points))
        self.assertEqual(refused["left_upper_arm"], "bent")
        self.assertEqual(refused["left_forearm"], "bent")
        self.assertIn("right_upper_arm", sizes)
        self.assertIn("left_thigh", sizes)

    def test_a_picture_on_its_side_is_never_measured(self):
        """8 December 2026: about 1,000 pictures of him lying on his side passed as a side view."""
        self.assertEqual(look(_lying(drawn.side())), (None, "sideways"))

    def test_the_head_or_feet_at_the_edge_give_no_scale(self):
        """8 December 2026: about 3,000 pictures flickered with the head or feet at the picture's edge."""
        for shift, problem in ((-0.07, "head cut"), (0.1, "feet cut")):
            view, _ = look(_shifted(drawn.front(), shift))
            self.assertEqual(scale_of(view, TALL, 0.0), (None, problem))

    def test_a_held_scale_measures_what_is_in_view(self):
        """The head cut off a moment after a whole picture: the waist is measured, the head is not."""
        _, _, scale = _measure(drawn.front())
        view, _ = look(_shifted(drawn.front(), -0.07))
        self.assertTrue(holds(scale, view, SCAN_HOLD_S))
        sizes, refused = front(view, scale)
        self.assertEqual(refused["head_width"], "head cut")
        self.assertIn("waist_width", sizes)

    def test_a_held_scale_lapses(self):
        _, view, scale = _measure(drawn.front())
        self.assertFalse(holds(scale, view, SCAN_HOLD_S + 0.1))  # too long ago
        self.assertFalse(holds(replace(scale, cue=view.cue / (1 + 2 * SCAN_HOLD)), view, 0.0))  # he moved nearer

    def test_two_legs_are_two_stretches(self):
        shape = [(x * drawn.WIDTH, y * drawn.HEIGHT) for x, y in drawn.front().body.outline]
        self.assertEqual(len(Outline(shape).runs_at(drawn.TOP + 120 * drawn.PX)), 2)

    def test_a_circle_s_circumference(self):
        self.assertAlmostEqual(ellipse(10.0, 10.0), 31.4159, places=3)


class Checks(unittest.TestCase):
    """SCAN_SOP §6: the first check a size fails decides its status."""

    def test_the_order(self):
        runs = [{"waist_circ": 85.0, "hip_circ": 99.0, "chest_circ": 95.0, "neck_circ": 38.0, "head_circ": 57.0},
                {"waist_circ": 85.5, "hip_circ": 102.5, "chest_circ": 95.0, "neck_circ": 38.0}]
        found = verdicts(runs, 178.0, {"waist_circ": 86.0, "chest_circ": 90.0},
                         missing={"calf_circ": "your legs were together"})
        self.assertEqual(found["head_circ"], (DOUBTFUL, "measured in one pass only"))
        self.assertEqual(found["hip_circ"], (DOUBTFUL, "the two passes differ by 3.5 cm"))
        self.assertEqual(found["waist_circ"], (VERIFIED, "within 0.8 cm of the tape"))
        self.assertEqual(found["chest_circ"], (DOUBTFUL, "5.0 cm over the tape"))
        self.assertEqual(found["neck_circ"][0], CONSISTENT)
        self.assertEqual(found["calf_circ"], (NOT_MEASURED, "your legs were together"))
        self.assertEqual(found["height"][0], SCALE)

    def test_a_size_no_adult_has_is_doubtful(self):
        """The 8 December scan's 48 cm thigh."""
        found = verdicts([{"thigh_width": 48.0}] * 2, 178.0)
        self.assertEqual(found["thigh_width"], (DOUBTFUL, "outside the usual 11-25 cm"))

    def test_lengths_must_agree_closely(self):
        found = verdicts([{"torso": 52.0, "shin": 40.0}, {"torso": 52.4, "shin": 41.0}], 178.0)
        self.assertEqual(found["torso"][0], CONSISTENT)
        self.assertEqual(found["shin"], (DOUBTFUL, "the two passes differ by 2.4%"))

    def test_left_and_right_must_agree(self):
        found = verdicts([{"thigh": 40.0}] * 2, 178.0, sides=({"thigh": (38.0, 42.0)}, {}))
        self.assertEqual(found["thigh"], (DOUBTFUL, "left and right differ by 10%"))

    def test_a_thigh_as_wide_as_the_hips_and_what_it_makes_are_doubtful(self):
        run = {"thigh_width": 24.0, "hip_width": 34.0, "thigh_depth": 17.0, "thigh_circ": 65.0}
        found = verdicts([run, run], 178.0)
        self.assertEqual(found["thigh_width"][0], DOUBTFUL)
        self.assertEqual(found["thigh_circ"], (DOUBTFUL, "made from a doubtful part"))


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


def _gone(stamp):
    return SimpleNamespace(body=None, head=HeadObservation(0, None, None, False),
                           camera=SimpleNamespace(width=drawn.WIDTH, height=drawn.HEIGHT))


def _scan(told=TALL, pictures=None):
    scan = BodyScan("Rohan", KREO, SPOKEN, 0.0, told_height_cm=told, pictures=pictures)
    scan.tick(0.0)
    return scan


def _one_pass(scan, t, front_picture=_front):
    said = []
    t = _feed(scan, t, SCAN_READINGS, front_picture)
    said += scan.tick(t)
    t = _feed(scan, t, SCAN_READINGS, _side, face=None)
    said += scan.tick(t)
    return t, said


def _step_out(scan, t):
    t = _feed(scan, t, round(SCAN_AWAY_S * 10) + 1, _gone, face=None)
    t = _feed(scan, t, 1, _front)
    return t, scan.tick(t)


def _scanned(told=TALL, pictures=None):
    scan = _scan(told, pictures)
    t, _ = _one_pass(scan, 0.0)
    t, _ = _step_out(scan, t)
    _one_pass(scan, t)
    return scan


class TheStations(unittest.TestCase):
    def test_front_side_out_and_back_front_side(self):
        scan = BodyScan("Rohan", KREO, SPOKEN, 0.0, told_height_cm=TALL)
        opening = scan.tick(0.0)[0]
        self.assertIn("I'll use the Kreo webcam", opening)
        self.assertIn("Stand facing the Kreo webcam", opening)
        t, said = _one_pass(scan, 0.0)
        self.assertIn("Front done. Now turn so your left side faces the Kreo webcam", said[0])
        self.assertIn("Side done. Now the second pass", said[1])
        self.assertEqual(scan.station.key, AWAY)
        t, said = _step_out(scan, t)
        self.assertIn("Welcome back. Face the Kreo webcam again", said[-1])
        _one_pass(scan, t)
        self.assertTrue(scan.result.finished)
        sizes, found = scan.result.sizes(), scan.result.verdicts()
        self.assertAlmostEqual(sizes["chest_circ"][0], ellipse(32.0, 24.0), delta=1.0)
        self.assertAlmostEqual(sizes["hip_circ"][0], ellipse(36.0, 22.0), delta=1.0)
        self.assertAlmostEqual(sizes["arm_length"][0], 56.0, delta=1.0)
        self.assertEqual(sizes["height"][0], TALL)
        self.assertEqual({status for status, _ in found.values()}, {CONSISTENT, SCALE})
        self.assertEqual(scan.result.agreement(1), 0.0)

    def test_one_size_that_cannot_be_seen_does_not_hold_the_rest(self):
        """Legs together all through the front: everything else settles, and the legs' widths are given
        up SCAN_STUCK_S later, with the reason."""
        scan = _scan()
        t = _feed(scan, 0.0, SCAN_READINGS, lambda stamp: drawn.front(stamp, feet=0))
        scan.tick(t)
        self.assertEqual(scan.station.key, FRONT)
        said = scan.tick(t + SCAN_STUCK_S)
        self.assertIn("Front done. I couldn't get your hip width: your legs were together; your thigh width: your "
                      "legs were together; your calf width: your legs were together.", said[-1])
        self.assertEqual(scan.station.key, SIDE)
        self.assertLessEqual({"chest_width", "waist_width", "shoulder_width"}, set(scan.runs[1]))
        self.assertEqual(scan.missing[1]["thigh_depth"], "no line")  # the side has no line to read it at

    def test_skip_gives_up_what_has_not_settled(self):
        scan = _scan()
        t = _feed(scan, 0.0, SCAN_READINGS, lambda stamp: drawn.front(stamp, feet=0))
        scan.skip()
        self.assertIn("Front done. I couldn't get", scan.tick(t)[-1])

    def test_redo_starts_the_station_again(self):
        scan = _scan()
        _feed(scan, 0.0, SCAN_READINGS - 1, _front)
        scan.redo(3.0)
        scan.tick(_feed(scan, 3.0, 1, _front))
        self.assertEqual(scan.station.key, FRONT)  # one reading since: nothing settled

    def test_the_mac_camera_counts_for_nothing(self):
        scan = _scan()
        scan.tick(_feed(scan, 0.0, SCAN_READINGS, _front, camera=MAC))
        self.assertEqual(scan.station.key, FRONT)

    def test_it_counts_only_with_the_name(self):
        scan = _scan()
        said = scan.tick(_feed(scan, 0.0, SCAN_READINGS, _side, face=None))
        self.assertEqual(scan.station.key, FRONT)
        self.assertIn("Look at the Kreo webcam for a moment, so it can see your face.", said)

    def test_a_name_linked_from_the_mac_camera_counts(self):
        """His face far away on the Kreo: the Mac's camera named him, one person in each view."""
        scan = _scan()
        scan.tick(_feed(scan, 0.0, SCAN_READINGS, lambda stamp: drawn.front(stamp, face=False), linked=True))
        self.assertEqual(scan.station.key, SIDE)

    def test_someone_else_s_face_counts_for_nothing(self):
        scan = _scan()
        scan.tick(_feed(scan, 0.0, SCAN_READINGS, _front, face="Nani"))
        self.assertEqual(scan.station.key, FRONT)

    def test_moving_counts_for_nothing(self):
        scan = _scan()
        t = _feed(scan, 0.0, SCAN_READINGS, _front, derived=BodyDerivedSignals(0, 0, shoulder_speed=SCAN_STILL * 2))
        self.assertIn("Good. Now hold still for a moment.", scan.tick(t))
        self.assertEqual(scan.station.key, FRONT)

    def test_a_flicker_is_not_said(self):
        """A problem is said only once it has held SCAN_PROBLEM_S."""
        scan = _scan()
        t = _feed(scan, 0.0, round(SCAN_PROBLEM_S * 10) - 2, lambda stamp: drawn.front(stamp, arms_deg=5))
        self.assertEqual(scan.tick(_feed(scan, t, 3, _front)), [])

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
        self.assertEqual(scan.station.key, SIDE)
        t = _feed(scan, t, 50, _front)  # facing it still: advice kept back
        self.assertEqual(scan.tick(t), [])
        said = scan.tick(SCAN_HUSH_S + 0.1)
        self.assertEqual(len(said), 1)
        self.assertIn("Front done.", said[0])

    def test_a_camera_on_its_side_is_turned(self):
        """No upright body for SCAN_TURN_S: the Kreo may be standing on its side."""
        scan = _scan()
        scan.see(KREO, 1.0, _lying(drawn.side()), STILL, None)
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

    def test_stopping_before_the_second_pass_saves_nothing(self):
        """A size measured once is never kept, nor allowed to replace the last scan."""
        scan = _scan()
        _one_pass(scan, 0.0)
        scan.stop()
        self.assertFalse(scan.result.finished)
        self.assertEqual(scan.result.not_done, ["away 2", "front 2", "side 2"])
        self.assertIn("I haven't saved anything, and your last scan stays as it was.", closing_words(scan.result, ""))
        self.assertEqual(scan.result.verdicts()["chest_circ"], (DOUBTFUL, "measured in one pass only"))


class ThePictures(unittest.TestCase):
    """Owner, 8 December 2026: the pictures are kept only until the scan is done."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "scan-pictures"

    @staticmethod
    def wait(pictures, count):
        for _ in range(200):
            if len(pictures.kept()) >= count:
                return
            time.sleep(0.01)

    def test_each_size_s_picture_is_kept_then_deleted(self):
        pictures = ScanPictures(self.root)
        frame = np.zeros((drawn.HEIGHT, drawn.WIDTH, 3), np.uint8)
        scan = _scan(pictures=pictures)
        scan.tick(_feed(scan, 0.0, SCAN_READINGS, _front, frame=frame))
        self.wait(pictures, 10)
        self.assertIn("front-1-chest_width", {path.stem for path in pictures.kept()})
        pictures.delete()
        self.assertFalse(pictures.folder.exists())
        pictures.keep("late", frame)  # after the scan: nothing written
        self.wait(pictures, 1)
        self.assertEqual(pictures.kept(), [])

    def test_left_overs_are_cleared(self):
        pictures = ScanPictures(self.root)
        pictures.keep("x", np.zeros((4, 4, 3), np.uint8))
        self.wait(pictures, 1)
        clear(self.root)
        self.assertFalse(self.root.exists())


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
        self.assertIn("height", trusted)
        words = closing_words(scan.result, "", {"waist_circ": 70.0})
        self.assertIn("1 size didn't pass the checks, so I kept it apart.", words)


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

    def test_every_size_with_both_passes_and_its_check(self):
        block = self.scanned({"chest_circ": 88.0})
        self.assertIn("| height | 180.0 cm | 180.0 cm | 180.0 cm | scale: the scale of every picture |", block)
        self.assertIn("Scale: the told height, 180 cm, top of the head to the soles.", block)
        self.assertIn("Camera: the Kreo webcam.", block)
        self.assertIn("Pass 1: the front and side views put the shoulders within 0.0% of each other.", block)
        self.assertRegex(block, r"\| chest circumference \| 88\.\d cm \| 88\.\d cm \| 88\.\d cm \| verified: within "
                                r"0\.\d cm of the tape \|")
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


@unittest.skipUnless(RECORDED.exists(), "the owner's 8 December scan is recorded on his Mac only")
class TheRecordedScan(unittest.TestCase):
    """The 8 December scan (one pass, the Kreo, 178 cm), replayed: what was hit or miss now finishes the
    first pass, and refuses what it cannot measure rather than guess."""

    @classmethod
    def setUpClass(cls):
        cls.scan, cls.said = replay(RECORDED, "Rohan", 178.0)

    def test_the_front_and_side_finish(self):
        done = {words.split(".")[0]: seconds for seconds, words in self.said if " done." in words}
        self.assertLess(done["Front done"], 180)
        self.assertLess(done["Side done"], 250)
        self.assertFalse(any("doesn't match" in words for _, words in self.said))

    def test_the_foot_is_not_guessed(self):
        self.assertEqual(self.scan.result.verdicts()["foot"][0], NOT_MEASURED)

    def test_sizes_land_where_the_body_is(self):
        sizes = self.scan.result.pass_sizes(1)[0]
        self.assertAlmostEqual(sizes["shoulder_width"][0], 34.0, delta=1.0)
        self.assertAlmostEqual(sizes["hip_width"][0], 39.2, delta=1.0)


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
