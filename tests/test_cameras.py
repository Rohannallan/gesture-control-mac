"""Which camera has gesture control: chosen, remembered, switched safely, and said by Ruby (C1);
what Ruby knows and says about the cameras (C2)."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from v0_harness import CLICK, DEVICES, OPEN, STALL, hand, run_v0, script
from test_face_id import ROHAN, _identity
from test_vertical import _session

from gesture_control import app, cameras, capture
from gesture_control.face_id import Person
from gesture_control.openai_ruby import model_messages
from gesture_control.ruby import Command, CommandRequest, RubyListener, _known_command, describe_status, idle_camera


def _held_drag_then(key_or_action, cameras_connected):
    """Control and drag on, a pinch held into a drag, then `key_or_action` mid-drag with the pinch still
    held for 25 frames (0.83 s): less than HAND_GONE_S and HAND_SETTLE_S together, the time a hand
    on the new camera needs before it can press."""
    frames = script((10, hand(**OPEN)), (30, hand(**CLICK)), (25, hand(**CLICK)), (10, hand(**OPEN)))
    run = run_v0(frames, {0: "m", 1: "d", 39: key_or_action}, cameras=cameras_connected)
    return run


class Remembered(unittest.TestCase):
    def test_the_choice_is_kept_and_a_bad_or_missing_file_means_the_macs_camera(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "camera.json"
            self.assertEqual(cameras.remembered(path), "mac")
            cameras.remember("kreo", path)
            self.assertEqual(cameras.remembered(path), "kreo")
            path.write_text('{"control": "phone"}', encoding="utf-8")
            self.assertEqual(cameras.remembered(path), "mac")
            path.write_text("not json", encoding="utf-8")
            self.assertEqual(cameras.remembered(path), "mac")

    def test_the_camera_flag_is_remembered_once_the_camera_opens(self):
        run = run_v0(script((5, hand(**OPEN))), argv=["--camera", "kreo"], cameras=["mac", "kreo"])
        self.assertEqual(run.opened, ["kreo"])
        self.assertIn("Camera: Kreo Owl Camera (kreo)", run.output)

    def test_without_the_flag_the_remembered_camera_opens(self):
        with mock.patch("gesture_control.app.remembered", return_value="kreo"):
            run = run_v0(script((5, hand(**OPEN))), cameras=["mac", "kreo"])
        self.assertEqual(run.opened, ["kreo"])


class SwitchMidSession(unittest.TestCase):
    """The k key, or Ruby, gives gesture control to the other camera (owner, 6 December 2026)."""

    def test_a_held_drag_is_let_go_and_the_new_camera_cannot_click_at_once(self):
        run = _held_drag_then("k", ["mac", "kreo"])
        self.assertEqual(run.opened, ["mac", "kreo"])
        self.assertIn("Gesture control is on the Kreo webcam now, sir.", run.output)
        buttons = run.buttons
        self.assertEqual(buttons.count(("down", 1)), 1)  # the one drag, before the switch
        self.assertEqual(buttons[-1], ("up", 1))  # let go at the switch, and nothing pressed after it

    def test_once_the_hand_has_settled_on_the_new_camera_a_click_works(self):
        frames = script((10, hand(**OPEN)), (40, hand(**OPEN)), (4, hand(**CLICK)), (10, hand(**OPEN)))
        run = run_v0(frames, {0: "m", 12: "k"}, cameras=["mac", "kreo"])
        self.assertEqual(run.opened, ["mac", "kreo"])
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])

    def test_rubys_commands_move_gesture_control_and_say_which_camera(self):
        # Spaced beyond the half second after each switch, when the preview shows no frame.
        run, replies = _session(["--unified"], {2: ["CAMERA_KREO"], 25: ["CAMERA_WHICH"], 27: ["CAMERA_SWAP"],
                                                50: ["CAMERA_MAC"]},
                                frames=script((70, hand(**OPEN))), cameras=["mac", "kreo"])
        self.assertEqual(run.opened, ["mac", "kreo", "mac"])
        for said in ("Gesture control is on the Kreo webcam now, sir.",
                     "Gesture control is using the Kreo webcam at 30.0 frames a second, sir. "
                     "Connected: the Mac's camera and the Kreo webcam.",
                     "Gesture control is on the Mac's camera now, sir.",
                     "Gesture control is already on the Mac's camera, sir."):
            self.assertIn(said, replies)

    def test_switching_to_a_camera_that_is_not_connected_changes_nothing(self):
        run = _held_drag_then("k", ["mac"])
        self.assertEqual(run.opened, ["mac"])
        self.assertIn("The Kreo webcam isn't connected, sir. Connected: the Mac's camera.", run.output)
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])  # the drag ran its course, released by the hand

    def test_unplugging_the_camera_in_use_moves_gesture_control_to_the_other(self):
        connected = ["mac", "kreo"]
        frames = script((10, hand(**OPEN)), (40, STALL), (20, hand(**OPEN)))
        run = run_v0(frames, {0: "m", 3: lambda: connected.remove("kreo")}, argv=["--camera", "kreo"],
                     cameras=connected)
        self.assertEqual(run.opened, ["kreo", "mac"])
        self.assertIn("The Kreo webcam was unplugged, sir. Gesture control is on the Mac's camera now.", run.output)
        self.assertNotIn("No camera frames arriving", run.output)

    def test_unplugged_with_no_other_camera_the_session_ends_as_before(self):
        connected = ["kreo"]
        frames = script((10, hand(**OPEN)), (40, STALL), (20, hand(**OPEN)))
        run = run_v0(frames, {3: lambda: connected.remove("kreo")}, argv=["--camera", "kreo"], cameras=connected)
        self.assertIn("The Kreo webcam was unplugged, sir, and no other camera is connected.", run.output)
        self.assertIn("No camera frames arriving", run.output)


class CameraWatch(unittest.TestCase):
    def test_plugging_in_and_unplugging_are_noticed_once_each(self):
        connected = [DEVICES["mac"]]
        with mock.patch.object(capture, "connected", lambda: list(connected)), \
                mock.patch.object(capture, "CAMERA_POLL_S", 3600):
            watch = capture.CameraWatch()
            connected.append(DEVICES["kreo"])
            watch.poll()
            watch.poll()
            self.assertEqual(watch.changes(), [("kreo", True)])
            connected.remove(DEVICES["kreo"])
            watch.poll()
            self.assertEqual(watch.changes(), [("kreo", False)])
            self.assertEqual(watch.changes(), [])
            watch.running = False


class RubyWords(unittest.TestCase):
    def test_her_phrases_for_each_camera(self):
        for phrase, command in (("give the kreo gesture control", Command.CAMERA_KREO),
                                ("give kreo access to gesture control", Command.CAMERA_KREO),
                                ("use the webcam", Command.CAMERA_KREO),
                                ("switch to creo", Command.CAMERA_KREO),
                                ("move gesture control to the mac camera", Command.CAMERA_MAC),
                                ("use the built in camera", Command.CAMERA_MAC),
                                ("swap the cameras", Command.CAMERA_SWAP),
                                ("which camera are you using", Command.CAMERA_WHICH),
                                ("is the webcam connected", Command.CAMERA_WHICH)):
            self.assertIs(_known_command(phrase), command, phrase)

    def test_with_nothing_running_the_choice_is_kept_for_the_next_session(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(cameras, "CHOICE_PATH", Path(folder) / "camera.json"):
            path = Path(folder) / "camera.json"
            with mock.patch("gesture_control.ruby.remembered", lambda: cameras.remembered(path)), \
                    mock.patch("gesture_control.ruby.remember", lambda choice: cameras.remember(choice, path)):
                both = {"mac": "MacBook Air Camera", "kreo": "Kreo Owl Camera"}
                self.assertEqual(idle_camera(Command.CAMERA_KREO, both),
                                 "Done, sir. Gesture control will use the Kreo webcam when it starts.")
                self.assertEqual(cameras.remembered(path), "kreo")
                # Nothing saved: every connected camera opens, so the other one watches (8 December 2026).
                self.assertEqual(idle_camera(Command.CAMERA_WHICH, both),
                                 "Gesture control will use the Kreo webcam when it starts, sir. The Mac's camera will "
                                 "watch. Connected: the Mac's camera and the Kreo webcam.")
                self.assertEqual(idle_camera(Command.CAMERA_SWAP, both),
                                 "Done, sir. Gesture control will use the Mac's camera when it starts.")
                self.assertEqual(idle_camera(Command.CAMERA_KREO, {"mac": "MacBook Air Camera"}),
                                 "The Kreo webcam isn't connected, sir. Connected: the Mac's camera.")
                self.assertEqual(cameras.remembered(path), "mac")  # a missing camera is never chosen



def _owner_session(camera, sends, frames=450):
    """A medical session with Rohan enrolled, as the owner, on `camera`. Returns (run, replies, learnt)."""
    identity, face, _ = _identity({"Rohan": np.stack([ROHAN] * 3)})
    face.face = ROHAN
    learnt = []
    with tempfile.TemporaryDirectory() as bridge, \
            mock.patch.object(app, "learnt_on", lambda name, choice: learnt.append((name, choice))):
        commands = Path(bridge) / "commands"
        commands.touch()
        contacts = Path(bridge) / "contacts.json"
        contacts.write_text(json.dumps({"name": "Rohan", "contacts": []}), encoding="utf-8")

        def send(request):
            def append():
                with commands.open("a", encoding="ascii") as stream:
                    stream.write(request.encode() + "\n")
            return append

        run = run_v0(script((frames, hand(**OPEN))), {frame: send(request) for frame, request in sends.items()},
                     argv=["--vertical", "medical", "--camera", camera, "--ruby-session", bridge],
                     contacts=contacts, faces=identity, cameras=["mac", "kreo"])
        replies = Path(bridge, "replies")
        return run, replies.read_text(encoding="utf-8") if replies.exists() else "", learnt


class FacesPerCamera(unittest.TestCase):
    """Ruby says when the owner's face was never learnt through the camera in use (C2)."""

    def test_the_record_of_cameras_each_face_was_learnt_through(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "face_cameras.json"
            self.assertEqual(cameras.faces_learnt("Rohan", path), {"mac"})  # before the record began
            cameras.learnt_on("Rohan", "kreo", path)
            self.assertEqual(cameras.faces_learnt("Rohan", path), {"mac", "kreo"})
            cameras.forget_faces("Rohan", path)
            self.assertEqual(cameras.faces_learnt("Rohan", path), {"mac"})
            cameras.learnt_on("Asha", "kreo", path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"Asha": ["kreo", "mac"]})

    def test_a_session_on_a_camera_his_face_was_never_learnt_through_says_so(self):
        run, replies, _ = _owner_session("kreo", {}, frames=5)
        self.assertIn(cameras.unlearnt_words("kreo"), replies)
        run, replies, _ = _owner_session("mac", {}, frames=5)
        self.assertNotIn("I haven't learnt your face", replies)

    def test_remembering_his_face_notes_the_camera_it_was_learnt_through(self):
        run, replies, learnt = _owner_session("kreo", {3: CommandRequest(Command.ENROL, 1, None, "Rohan")})
        self.assertIn("I've added another look of you, Rohan.", replies)
        self.assertEqual(learnt, [("Rohan", "kreo")])

    def test_the_wake_look_says_so_when_it_cannot_name_him_through_that_camera(self):
        unknown = Person("person-1", "unknown")
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(cameras, "FACES_PATH", Path(folder) / "face_cameras.json"), \
                mock.patch.object(app, "FACE_DETECTOR_PATH", Path(__file__)), \
                mock.patch.object(app, "FACE_RECOGNIZER_PATH", Path(__file__)), \
                mock.patch.object(app, "KeychainFaces", lambda: mock.Mock(load=lambda: {"Rohan": ROHAN})), \
                mock.patch.object(app, "look", lambda *args, **kwargs: unknown):
            self.assertEqual(app.wake_look("kreo", "Rohan"), (unknown, cameras.unlearnt_words("kreo")))
            self.assertEqual(app.wake_look("mac", "Rohan"), (unknown, None))  # learnt there: just unknown
            cameras.learnt_on("Rohan", "kreo")
            self.assertEqual(app.wake_look("kreo", "Rohan"), (unknown, None))


class CameraFacts(unittest.TestCase):
    """Ruby answers about the cameras from the real camera list, never guessed (C2)."""

    def test_with_nothing_running_her_status_has_the_cameras(self):
        with mock.patch("gesture_control.ruby.cameras_present", lambda: {"mac", "kreo"}), \
                mock.patch("gesture_control.ruby.remembered", lambda: "kreo"), \
                mock.patch("gesture_control.ruby.remembered_both", lambda: False), \
                mock.patch("gesture_control.ruby.views", lambda: {"kreo": "right"}):
            status = RubyListener().gesture_status()
        self.assertEqual(status["cameras"], {"gesture_control": "kreo", "connected": ["kreo", "mac"], "watching": None,
                                             "places": {"kreo": "right"}})
        self.assertEqual(describe_status(status),
                         "Gesture control is not running. Gesture control will use the Kreo webcam when it starts, "
                         "sir. Connected: the Mac's camera and the Kreo webcam.")

    def test_a_running_session_reports_its_camera(self):
        published = []
        with mock.patch.object(app, "publish_gesture_status", lambda folder, payload: published.append(payload)):
            _session(["--unified"], {}, frames=script((20, hand(**OPEN))), cameras=["mac", "kreo"])
        self.assertEqual(published[-1]["cameras"],
                         {"gesture_control": "mac", "frames_per_second": 30.0, "connected": ["kreo", "mac"],
                          "watching": None, "places": {}, "body_followed_on": "one", "faces_seen": {}})
        self.assertTrue(describe_status(published[-1]).endswith(
            "Gesture control is using the Mac's camera at 30.0 frames a second, sir. "
            "Connected: the Mac's camera and the Kreo webcam."))

    def test_her_model_sees_the_camera_names_and_nothing_else_new(self):
        facts = {"gesture_control": "mac", "frames_per_second": 30.0, "connected": ["kreo", "mac"]}
        system = model_messages("which camera", status={"gesture_layer": "running", "cameras": facts,
                                                        "frame": [1, 2, 3]})[0]["content"]
        self.assertIn('"cameras": {"connected": ["kreo", "mac"], "frames_per_second": 30.0, '
                      '"gesture_control": "mac"}', system)
        self.assertNotIn("frame\"", system)


if __name__ == "__main__":
    unittest.main()
