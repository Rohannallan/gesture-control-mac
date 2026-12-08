"""Ruby looks through a named camera: "who do you see through the webcam?" (C3, owner 6 December 2026)."""

import functools
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from test_both_cameras import _Watcher
from test_face_id import ASHA, ROHAN, _identity
from v0_harness import OPEN, hand, run_v0, script

from gesture_control import app, body, face_id
from gesture_control.face_id import Person
from gesture_control.ruby import Command, CommandRequest, camera_look
from gesture_control.signals import ObjectSighting, ObjectsObservation


def _ask(requests, *, both=False, connected=("mac", "kreo"), frames=60, read=None):
    """A medical session with Rohan and Asha enrolled. `requests` is {frame: CommandRequest}.
    `read(frame)` overrides whose face each frame shows. Returns (run, replies)."""
    identity, face, _ = _identity({"Rohan": np.stack([ROHAN] * 3), "Asha": np.stack([ASHA] * 3)})
    face.face = ROHAN
    if read is not None:
        identity._read = lambda frame, *models: read(frame)
    with tempfile.TemporaryDirectory() as bridge:
        commands = Path(bridge) / "commands"
        commands.touch()

        def send(request):
            def append():
                with commands.open("a", encoding="ascii") as stream:
                    stream.write(request.encode() + "\n")
            return append

        argv = ["--vertical", "medical", "--ruby-session", bridge] + (["--both-cameras"] if both else [])
        run = run_v0(script((frames, hand(**OPEN))), {frame: send(request) for frame, request in requests.items()},
                     argv=argv, faces=identity, cameras=list(connected))
        replies = Path(bridge, "replies")
        return run, replies.read_text(encoding="utf-8") if replies.exists() else ""


def _who(camera=None):
    return CommandRequest(Command.WHO, 1, None, camera)


class Phrases(unittest.TestCase):
    def test_a_camera_named_in_the_question(self):
        for phrase, expected in (("who do you see through the webcam", (Command.WHO, "kreo")),
                                 ("who can you see from the mac camera", (Command.WHO, "mac")),
                                 ("look through the kreo", (Command.WHO, "kreo")),
                                 ("look through the webcam who s there", (Command.WHO, "kreo")),
                                 ("who is in front of the webcam", (Command.WHO, "kreo")),
                                 ("what do you see through the webcam", (Command.SEE, "kreo")),
                                 ("what can you see on the built in camera", (Command.SEE, "mac")),
                                 ("switch to the webcam", None),
                                 ("who do you see", None)):
            self.assertEqual(camera_look(phrase), expected, phrase)


class OneCamera(unittest.TestCase):
    def test_through_the_closed_camera_she_opens_it_for_one_look(self):
        run, replies = _ask({3: _who("kreo")})
        self.assertIn("Through the Kreo webcam, I can see Rohan.", replies)
        self.assertEqual(run.opened, ["mac", "kreo"])  # opened for the look; gesture control stayed on the Mac's

    def test_through_the_camera_in_use_she_looks_at_its_pictures(self):
        run, replies = _ask({3: _who("mac")})
        self.assertIn("Through the Mac's camera, I can see Rohan.", replies)
        self.assertEqual(run.opened, ["mac"])

    def test_a_camera_that_is_not_connected_is_said(self):
        run, replies = _ask({3: _who("kreo")}, connected=("mac",))
        self.assertIn("The Kreo webcam isn't connected, sir. Connected: the Mac's camera.", replies)

    def test_nobody_in_front_of_it_is_said_as_nobody(self):
        run, replies = _ask({3: _who("mac")}, frames=200, read=lambda frame: (None, 0))
        self.assertIn("Through the Mac's camera, I can't see anyone right now.", replies)


class BothCameras(unittest.TestCase):
    def setUp(self):
        _Watcher.made, _Watcher.closed, _Watcher.seeing, _Watcher.fail_at = [], [], None, None
        patcher = mock.patch.object(app, "WatchingCamera", _Watcher)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_who_do_you_see_answers_for_each_camera(self):
        run, replies = _ask({3: _who()}, both=True)
        self.assertIn("Through the Mac's camera, I can see Rohan. Through the Kreo webcam, I can see Rohan.", replies)

    def test_two_cameras_naming_two_people_are_two_people(self):
        # The watching camera's pictures are 1920 wide; Asha faces it, Rohan faces the Mac's camera.
        def read(frame):
            return (ASHA if frame.shape[1] == 1920 else ROHAN), 1
        run, replies = _ask({3: _who()}, both=True, read=read)
        self.assertIn("Through the Mac's camera, I can see Rohan. Through the Kreo webcam, I can see Asha.", replies)

    def test_through_the_camera_with_gesture_control(self):
        run, replies = _ask({3: _who("mac")}, both=True)
        self.assertIn("Through the Mac's camera, I can see Rohan.", replies)
        self.assertNotIn("Through the Kreo webcam", replies)

    def test_what_do_you_see_through_the_camera_with_gesture_control(self):
        class Detector:
            def __init__(self, path):
                pass

            def detect(self, frame, stamp):
                return ObjectsObservation(0, (ObjectSighting("cup", 0.9, 0.1, 0.1, 0.2, 0.2),))

            def close(self):
                pass

        with mock.patch.object(app, "ObjectDetector", Detector), \
                mock.patch.object(app, "OBJECT_MODEL_PATH", Path(__file__)), \
                mock.patch.object(app, "OneReading", functools.partial(body.OneReading, inline=True)):
            run, replies = _ask({3: CommandRequest(Command.SEE, 1, None, "mac")}, both=True)
        self.assertIn("Through the Mac's camera, I can see nobody, a cup.", replies)


class OnItsOwnThread(unittest.TestCase):
    def test_a_look_fed_frames_names_on_its_thread_and_ends_at_its_time(self):
        enrolled = {"Rohan": np.stack([ROHAN] * 3)}
        frame = np.zeros((4, 4, 3), np.uint8)
        named = face_id.OneLook(enrolled, lambda frame: (ROHAN, 1))
        nobody = face_id.OneLook(enrolled, lambda frame: (None, 0), timeout=1.0)
        moment, deadline = 0.0, time.monotonic() + 5
        while not (named.done and nobody.done) and time.monotonic() < deadline:
            named.offer(frame, moment)
            nobody.offer(frame, moment)
            moment += 1 / 30
            time.sleep(0.002)
        self.assertEqual((named.person.state, named.person.name), ("named", "Rohan"))
        self.assertEqual(nobody.person.state, "no_face")
        self.assertGreaterEqual(moment, 1.0)  # nobody's look lasted its full time, never cut short


class WakeLook(unittest.TestCase):
    """At wake-up she looks through every connected camera at once, each checking faces itself, and
    says which camera was missing or would not open (7 and 8 December 2026)."""

    def _first(self, connected, sees=None, opens=("mac", "kreo"), models=True, preferred="mac"):
        looked = []
        sees = sees or {"mac": Person("person-1", "named", "Rohan"), "kreo": Person("person-1", "named", "Rohan")}

        def wake_look(camera, owner):
            looked.append(camera)
            if not models:
                return None, None
            if camera not in opens:
                return None, f"I couldn't look through {camera}, sir."
            return sees[camera], None

        with mock.patch.object(app, "present", lambda: set(connected)), \
                mock.patch.object(app, "wake_look", wake_look):
            return app.first_look(preferred, "Rohan"), sorted(looked)

    def test_both_cameras_look_at_once(self):
        (person, words), looked = self._first({"mac", "kreo"})
        self.assertEqual((person.name, words, looked), ("Rohan", None, ["kreo", "mac"]))

    def test_the_camera_that_sees_his_face_names_him(self):
        # The Kreo, to his side, sees no face; the Mac's camera, in front, names him.
        sees = {"mac": Person("person-1", "named", "Rohan"), "kreo": Person("person-1", "body_only")}
        (person, words), _ = self._first({"mac", "kreo"}, sees, preferred="kreo")
        self.assertEqual((person.state, person.name, words), ("named", "Rohan", None))

    def test_nobody_named_is_what_the_chosen_camera_saw(self):
        sees = {"mac": Person("person-1", "unknown"), "kreo": Person("person-1", "body_only")}
        (person, _), _ = self._first({"mac", "kreo"}, sees, preferred="kreo")
        self.assertEqual(person.state, "body_only")

    def test_another_camera_when_it_is_not_connected_and_she_says_so(self):
        (person, words), looked = self._first({"mac"}, preferred="kreo")
        self.assertEqual(person.name, "Rohan")
        self.assertEqual(looked, ["mac"])
        self.assertEqual(words, "The Kreo webcam isn't connected, sir. I looked through the Mac's camera instead.")

    def test_another_camera_when_it_will_not_open(self):
        (person, words), looked = self._first({"mac", "kreo"}, opens=("mac",), preferred="kreo")
        self.assertEqual((person.name, looked), ("Rohan", ["kreo", "mac"]))
        self.assertEqual(words, "I couldn't look through kreo, sir. I looked through the Mac's camera instead.")

    def test_no_camera_at_all(self):
        (person, words), looked = self._first(set(), preferred="kreo")
        self.assertEqual((person, words, looked), (None, "The Kreo webcam isn't connected, sir.", []))

    def test_without_face_models_nobody_is_seen(self):
        (person, words), _ = self._first({"mac", "kreo"}, models=False)
        self.assertEqual((person, words), (None, None))


class Idle(unittest.TestCase):
    def test_with_nothing_running_she_opens_the_camera_for_a_look(self):
        with mock.patch.object(app, "wake_look", lambda camera, owner: (Person("person-1", "named", "Rohan"), None)):
            self.assertEqual(app.idle_look("kreo", "Rohan"), "Through the Kreo webcam, I can see Rohan.")
        with mock.patch.object(app, "wake_look", lambda camera, owner: (None, "I couldn't look through the Kreo "
                                                                         "webcam, sir. It is not connected.")):
            self.assertEqual(app.idle_look("kreo"), "I couldn't look through the Kreo webcam, sir. It is not connected.")


if __name__ == "__main__":
    unittest.main()
