"""Body tracking on both cameras (C7 step 5; owner, 6 December 2026): optional, asked of Ruby or
with --body-on-both; one camera by default.

The camera with gesture control follows the body with a pose model of its own, and its readings
stay in its own record. Every open camera checks faces in its own pictures (8 December 2026). The
medical layer reads one camera: the watching one, or,
with the body followed on both, the one he said is in front of him when the watching one is not,
since the pose rules read only the front (views.py). Nothing seen through one camera carries over
to the other.
"""

import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_both_cameras import _Both
from test_face_id import ROHAN, _FRAME, _identity
from test_vertical import _session
from v0_harness import OPEN, hand, run_v0, script

from gesture_control import app, hud
from gesture_control.config import BODY_INTERVAL_S, IDENTITY_INTERVAL_S
from emergency.medical import MedicalWatch
from gesture_control.recording import SIGNALS
from gesture_control.ruby import Command, _contained_command
from gesture_control.signals import BodyJoint, BodyObservation, Landmark

MAC, KREO = "camera:MacBook Air Camera", "camera:Kreo Owl Camera"
_BODY = BodyObservation(1, (BodyJoint("left_shoulder", Landmark(0.65, 0.6, 0.0)),
                            BodyJoint("right_shoulder", Landmark(0.35, 0.6, 0.0))), True)


class _Pose:
    def __init__(self, path):
        pass

    def close(self):
        pass


class _Body:
    """Stands in for a LatestModel on the pose model: the frames offered, and one body once offered one."""
    made = []

    def __init__(self, name):
        self.name, self.offered, self.error = name, 0, None
        _Body.made.append(name)

    def offer(self, frame, stamp, *more):
        self.offered += 1

    def latest(self):
        return (_BODY, 4.0) if self.offered else (None, None)

    def close(self):
        pass


class _Bodies(_Both):
    def setUp(self):
        super().setUp()
        _Body.made = []
        real = app.LatestModel

        def model(landmarker, interval=BODY_INTERVAL_S, name="body"):
            return _Body(name) if isinstance(landmarker, _Pose) else real(landmarker, interval, name)

        # POSE_MODEL_PATH is only checked for existence: the model itself is _Pose.
        for name, value in (("POSE_MODEL_PATH", Path(__file__)), ("PoseLandmarker", _Pose), ("LatestModel", model),
                            ("camera_places", lambda: {"mac": "front", "kreo": "right"})):
            patcher = mock.patch.object(app, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def read(self, argv, keys=None, frames=20, vertical="medical", faces=None):
        """Which camera's record the medical layer was given, each frame: (source, view, a body in it)."""
        given = []

        def frame(self_, scene, now, raw, derived, *, armed, view, upright=None, person=None, also=None):
            given.append((raw.camera.source_name, view, raw.body is not None))
            return []

        with mock.patch.object(MedicalWatch, "frame", frame):
            run = run_v0(script((frames, hand(**OPEN))), keys or {}, argv=["--vertical", vertical, *argv],
                         cameras=["mac", "kreo"], faces=faces)
        return run, given


class OneCameraByDefaultBesideTheCursor(_Bodies):
    """Combined mode: the camera with gesture control follows no body unless he asks (6 December 2026)."""

    def test_the_control_camera_follows_no_body_and_the_watching_one_is_read(self):
        _, given = self.read(["--both-cameras"], vertical="combined")
        self.assertNotIn("body-control", _Body.made)
        self.assertEqual(given[-1], (KREO, "right", False))  # the stand-in watcher has no body model

    def test_the_control_cameras_recording_has_no_body(self):
        with tempfile.TemporaryDirectory() as folder:
            run_v0(script((10, hand(**OPEN))), argv=["--vertical", "combined", "--both-cameras", "--record", "take"],
                   cameras=["mac", "kreo"], recordings_dir=folder)
            bodies = _bodies(Path(folder) / "take")
        self.assertEqual(set(bodies), {None})


class BothCamerasInTheLabAndTheMedicalLayer(_Bodies):
    """Where the cursor is still, both cameras follow the body and both are recorded, so the lab and
    the medical layer can combine their views (owner, 8 December 2026)."""

    def test_both_follow_the_body_and_the_front_one_is_read(self):
        for vertical in ("medical", "lab"):
            with self.subTest(vertical=vertical):
                _Body.made = []
                _, given = self.read(["--both-cameras"], vertical=vertical)
                self.assertIn("body-control", _Body.made)
                self.assertEqual(given[-1], (MAC, "front", True))

    def test_each_camera_is_recorded_with_its_own_body(self):
        with tempfile.TemporaryDirectory() as folder:
            run_v0(script((10, hand(**OPEN))), argv=["--vertical", "lab", "--both-cameras", "--record", "take"],
                   cameras=["mac", "kreo"], recordings_dir=folder)
            control = _bodies(Path(folder) / "take")
            watching = _bodies(Path(folder) / "take" / "watch")
        self.assertIn(MAC, control)
        self.assertTrue(watching)
        self.assertNotIn(MAC, watching)

    def test_opening_the_lab_from_gesture_control_follows_both(self):
        _, replies = _session(["--vertical", "combined", "--both-cameras"], {3: ["LAB"]}, frames=script((8, hand(**OPEN))),
                              cameras=["mac", "kreo"])
        self.assertIn("body-control", _Body.made)


class OnBoth(_Bodies):
    def test_the_flag_gives_the_control_camera_its_own_pose_model(self):
        _, given = self.read(["--both-cameras", "--body-on-both"])
        self.assertIn("body-control", _Body.made)
        # The Mac's camera is in front and the Kreo on his right: the pose rules read the Mac's.
        self.assertEqual(given[-1], (MAC, "front", True))

    def test_each_cameras_body_is_recorded_with_its_own_source(self):
        with tempfile.TemporaryDirectory() as folder:
            run_v0(script((10, hand(**OPEN))), argv=["--vertical", "medical", "--both-cameras", "--body-on-both", "--record", "take"],
                   cameras=["mac", "kreo"], recordings_dir=folder)
            control = _bodies(Path(folder) / "take")
            watching = _bodies(Path(folder) / "take" / "watch")
        self.assertIn(MAC, control)
        self.assertNotIn(KREO, control)
        self.assertNotIn(MAC, watching)

    def test_with_no_camera_in_front_the_watching_one_stays_read(self):
        with mock.patch.object(app, "camera_places", lambda: {"kreo": "right"}):
            _, given = self.read(["--both-cameras", "--body-on-both"])
        self.assertEqual(given[-1][:2], (KREO, "right"))

    def test_on_one_camera_its_body_is_read_as_always(self):
        _, given = self.read(["--body-on-both"])
        self.assertEqual(set(given), {(MAC, "front", True)})


class AskingRuby(_Bodies):
    def test_she_turns_it_on_and_off_and_says_which_camera_reads_his_posture(self):
        given = []

        def frame(self_, scene, now, raw, derived, *, armed, view, upright=None, person=None, also=None):
            given.append(raw.camera.source_name)
            return []

        with mock.patch.object(MedicalWatch, "frame", frame):
            _, replies = _session(["--vertical", "combined", "--both-cameras"],
                                  {3: ["BODY_BOTH"], 8: ["BODY_BOTH"], 12: ["BODY_ONE"]},
                                  frames=script((18, hand(**OPEN))), cameras=["mac", "kreo"])
        self.assertIn("I'm following your body on both cameras now, sir. I'm reading your posture through the "
                      "Mac's camera, the one in front of you.", replies)
        self.assertIn("Your body is already followed on both cameras, sir.", replies)
        self.assertIn("Back to following your body on one camera, sir: the Kreo webcam.", replies)
        self.assertEqual(given[0], KREO)
        self.assertIn(MAC, given)
        self.assertEqual(given[-1], KREO)

    def test_with_one_camera_on_she_keeps_it_for_when_both_are(self):
        _, replies = _session(["--vertical", "combined"], {3: ["BODY_BOTH"]}, frames=script((8, hand(**OPEN))),
                              cameras=["mac", "kreo"])
        self.assertIn("I'll follow your body on both cameras once both cameras are on, sir.", replies)

    def test_her_phrases(self):
        for phrase in ("turn body tracking on both cameras", "track my body on both cameras",
                       "turn on body tracking on both cameras", "i want body tracking on both cameras"):
            self.assertIs(_contained_command(phrase), Command.BODY_BOTH, phrase)
        for phrase in ("body tracking on one camera", "body tracking on just one camera",
                       "turn off body tracking on both cameras", "stop tracking my body on both cameras"):
            self.assertIs(_contained_command(phrase), Command.BODY_ONE, phrase)
        self.assertIs(_contained_command("use both cameras"), Command.CAMERA_BOTH)
        self.assertIsNone(_contained_command("don t track my body on both cameras"))


class _Faces:
    """Stands in for LatestIdentity: the frames each camera's face check was offered."""
    made = []

    def __init__(self, *args, **kwargs):
        self.offered, self.error = 0, None
        _Faces.made.append(self)

    def offer(self, frame, now, face_visible, body_holds=False):
        self.offered += 1

    def person(self):
        return app.Person(app.PERSON_ID, "no_face")

    def names(self):
        return ()

    def knows(self, name):
        return False

    def take_events(self):
        return []

    def restart(self):
        pass

    def close(self):
        pass


class _Rohan(_Faces):
    """A face check that names Rohan."""

    def person(self):
        return app.Person(app.PERSON_ID, "named", "Rohan")

    def knows(self, name):
        return name == "Rohan"


class TheScanCamera(_Bodies):
    """Owner, 8 December 2026: only the Kreo sees him head to toe; the Mac's camera sits on the desk."""

    def scan(self, argv):
        with tempfile.TemporaryDirectory() as bridge:
            commands = Path(bridge) / "commands"
            commands.touch()

            def send():
                with commands.open("a", encoding="ascii") as stream:
                    stream.write(f"{Command.BODY_SCAN.name}\n")

            run_v0(script((12, hand(**OPEN))), {3: send}, argv=[*argv, "--ruby-session", bridge],
                   cameras=["mac", "kreo"], faces=_Rohan)
            return Path(bridge, "replies").read_text(encoding="utf-8")

    def test_the_kreo_measures_and_the_mac_camera_only_checks_his_face(self):
        replies = self.scan(["--vertical", "combined"])
        self.assertIn("Let's measure you, Rohan. I'll use the Kreo webcam", replies)
        self.assertNotIn("Stand facing the Mac", replies)

    def test_with_gesture_control_on_the_kreo_she_asks_for_it_to_be_moved(self):
        replies = self.scan(["--vertical", "combined", "--camera", "kreo"])
        self.assertIn("The Kreo webcam has gesture control", replies)
        self.assertIn("Say give the Mac camera gesture control, then do a body scan.", replies)


class EveryOpenCameraChecksFaces(_Bodies):
    """Owner, 8 December 2026: "Ruby needs to use all the cameras that she has access to". With both
    cameras open, each checks faces in its own pictures, whichever one the body is followed on."""

    def _checks(self, argv, vertical):
        _Faces.made = []
        self.read(argv, vertical=vertical, faces=_Faces)
        return [faces.offered for faces in _Faces.made]

    def test_in_combined_mode_both_cameras_check_faces(self):
        checks = self._checks(["--both-cameras"], "combined")
        self.assertEqual(len(checks), 2)
        self.assertTrue(all(checks), checks)

    def test_with_one_camera_on_one_check(self):
        self.assertEqual(len(self._checks([], "control")), 1)


class NothingCarriesOver(unittest.TestCase):
    def test_a_name_from_one_camera_is_not_kept_for_the_other(self):
        identity, camera, _ = _identity({"Rohan": ROHAN[None]})
        camera.face = ROHAN
        identity.offer(_FRAME, 0, True)
        identity.offer(_FRAME, IDENTITY_INTERVAL_S, True)
        self.assertEqual(identity.person().name, "Rohan")
        identity.restart()
        self.assertNotEqual(identity.person().state, "named")

    def test_a_check_of_the_last_cameras_picture_does_not_name_anyone_on_the_new_one(self):
        identity, camera, _ = _identity({"Rohan": ROHAN[None]})
        camera.face = ROHAN
        identity.offer(_FRAME, 0, True)
        identity._inline = False  # the next check waits, as on the real thread
        identity.offer(_FRAME, IDENTITY_INTERVAL_S, True)
        identity.restart()
        identity._work()  # finishes on the tracker it was made for
        self.assertNotEqual(identity.person().state, "named")

    def test_the_medical_layer_starts_again_when_the_camera_it_reads_changes(self):
        resets = []
        with mock.patch.object(MedicalWatch, "reset", lambda self_: resets.append(True)):
            run_v0(script((10, hand(**OPEN))), {4: "b"}, argv=["--vertical", "combined"], cameras=["mac", "kreo"])
        self.assertEqual(len(resets), 1)  # the Mac's camera, then the Kreo watching


class Drawing(unittest.TestCase):
    def test_a_body_read_from_the_control_picture_is_drawn_on_its_half(self):
        facts = hud.HudFacts("control", 30.0, "off", face=((0.5, 0.5),), body=(("nose", 1.0, 0.1, True),))
        _, moved = hud.placed([], facts, 0.4, facts_left=True)
        self.assertAlmostEqual(moved.face[0][0], 0.2)
        self.assertAlmostEqual(moved.body[0][1], 0.4)


def _bodies(take):
    """The source of each recorded frame with a body in it, or None for one without."""
    with gzip.open(take / SIGNALS, "rt") as signals:
        lines = [json.loads(line) for line in signals]
    return [line["raw"]["camera"]["source_name"] if line["raw"].get("body") else None
            for line in lines if line["record_type"] == "signal_frame"]


if __name__ == "__main__":
    unittest.main()
