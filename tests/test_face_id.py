"""Face identity (medical M1): a name only when it is confirmed, never a guess, nothing kept but faceprints."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from gesture_control import face_id
from gesture_control.config import (
    ENROL_INTERVAL_S, ENROL_PRINTS, ENROL_TIMEOUT_S, IDENTITY_INTERVAL_S, IDENTITY_LOST_S, IDENTITY_RECHECK_S,
)
from gesture_control.face_id import (
    IdentityTracker, KeychainFaces, LatestIdentity, Person, best_match, decode_prints, encode_prints,
)
from gesture_control.app import person_words, who_reply
from gesture_control.assist import SandboxAssist, practice_message
from gesture_control.ruby import Command, CommandInterpreter, CommandRequest, face_name
from v0_harness import OPEN, hand, run_v0, script


def _print(seed):
    return np.random.default_rng(seed).normal(size=128).astype(np.float32)


ROHAN, ASHA, STRANGER = _print(1), _print(2), _print(3)


class _Memory:
    """A Keychain stand-in."""

    def __init__(self, faces=None):
        self.faces = dict(faces or {})

    def load(self):
        return dict(self.faces)

    def save(self, name, prints):
        self.faces[name] = prints

    def forget(self, name):
        self.faces.pop(name, None)


class _Camera:
    """Hands each check the faceprint of whoever is in front of it."""

    def __init__(self):
        self.face = None
        self.faces = 1
        self.reads = 0

    def __call__(self, frame, detector, recognizer):
        self.reads += 1
        return (None, 0) if self.face is None else (self.face, self.faces)


def _identity(enrolled=None):
    camera = _Camera()
    store = _Memory(enrolled)
    return LatestIdentity(store, "detector", "recognizer", read=camera, inline=True), camera, store


_FRAME = np.zeros((4, 4, 3), np.uint8)


class Tracker(unittest.TestCase):
    def test_a_name_needs_two_matching_checks_and_is_kept_while_the_face_is_tracked(self):
        tracker = IdentityTracker()
        tracker.face(0, True)
        self.assertEqual(tracker.person.state, "checking")
        tracker.checked("Rohan", 0.8)
        self.assertEqual(tracker.person.state, "checking")
        tracker.checked("Rohan", 0.8)
        self.assertEqual(tracker.person, Person("person_0", "named", "Rohan", 0.8))
        tracker.checked(None, None)  # looking down: no clear face, still the same tracked person
        self.assertEqual(tracker.person.name, "Rohan")

    def test_one_disagreeing_check_does_not_change_the_name_and_brings_the_next_check_forward(self):
        tracker = IdentityTracker()
        tracker.face(0, True)
        tracker.checked("Rohan", 0.8)
        tracker.checked("Rohan", 0.8)
        tracker.started(10)
        self.assertFalse(tracker.due(10 + IDENTITY_INTERVAL_S))
        self.assertTrue(tracker.due(10 + IDENTITY_RECHECK_S))
        tracker.checked("", 0.1)
        self.assertEqual(tracker.person.name, "Rohan")
        self.assertTrue(tracker.due(10 + IDENTITY_INTERVAL_S))
        tracker.checked("", 0.1)
        self.assertEqual(tracker.person.state, "unknown")
        self.assertIsNone(tracker.person.name)

    def test_the_name_is_let_go_when_the_face_is_gone(self):
        tracker = IdentityTracker()
        tracker.face(0, True)
        tracker.checked("Rohan", 0.8)
        tracker.checked("Rohan", 0.8)
        tracker.face(1, False)
        self.assertEqual(tracker.person.name, "Rohan")
        tracker.face(1 + IDENTITY_LOST_S, False)
        self.assertEqual(tracker.person.state, "no_face")
        self.assertFalse(tracker.due(100))

    def test_no_clear_face_before_a_name_is_uncertain_not_a_guess(self):
        tracker = IdentityTracker()
        tracker.face(0, True)
        tracker.checked(None, None)
        self.assertEqual(tracker.person, Person("person_0", "uncertain"))

    def test_the_closest_enrolled_person_is_found(self):
        self.assertEqual(best_match(ROHAN * 2.0, {"Asha": ASHA[None], "Rohan": ROHAN[None]})[0], "Rohan")
        self.assertEqual(best_match(ROHAN, {}), (None, None))


class Recognition(unittest.TestCase):
    def test_an_enrolled_face_is_named_and_a_stranger_is_unknown(self):
        identity, camera, _store = _identity({"Rohan": ROHAN[None]})
        camera.face = ROHAN
        identity.offer(_FRAME, 0, True)
        identity.offer(_FRAME, IDENTITY_INTERVAL_S, True)
        self.assertEqual(identity.person().name, "Rohan")
        identity.offer(_FRAME, IDENTITY_INTERVAL_S + 1, False)
        identity.offer(_FRAME, IDENTITY_INTERVAL_S + 1 + IDENTITY_LOST_S, False)
        self.assertEqual(identity.person().state, "no_face")
        camera.face = STRANGER
        for second in (20, 20 + IDENTITY_INTERVAL_S):
            identity.offer(_FRAME, second, True)
        self.assertEqual(identity.person().state, "unknown")

    def test_checks_are_rare_once_someone_is_named(self):
        identity, camera, _store = _identity({"Rohan": ROHAN[None]})
        camera.face = ROHAN
        for tenth in range(0, 600):
            identity.offer(_FRAME, tenth / 10, True)
        # Two to name him, then one confirmation a minute.
        self.assertLessEqual(camera.reads, 3)

    def test_enrolling_keeps_faceprints_only_from_frames_with_one_face(self):
        identity, camera, store = _identity()
        self.assertTrue(identity.enrol("Asha", 0))
        self.assertFalse(identity.enrol("Someone", 0))
        camera.face = ASHA
        camera.faces = 2
        identity.offer(_FRAME, 0, True)
        self.assertEqual(store.faces, {})
        camera.faces = 1
        for step in range(1, ENROL_PRINTS + 1):
            identity.offer(_FRAME, step * ENROL_INTERVAL_S, True)
        self.assertEqual(store.faces["Asha"].shape, (ENROL_PRINTS, 128))
        self.assertEqual(identity.take_events(), ["I'll remember you, Asha."])
        later = (ENROL_PRINTS + 1) * ENROL_INTERVAL_S
        identity.offer(_FRAME, later, True)
        identity.offer(_FRAME, later + IDENTITY_INTERVAL_S, True)
        self.assertEqual(identity.person().name, "Asha")

    def test_enrolling_with_no_clear_face_gives_up_and_keeps_nothing(self):
        identity, _camera, store = _identity()
        identity.enrol("Asha", 0)
        identity.offer(_FRAME, ENROL_TIMEOUT_S, True)
        self.assertEqual(store.faces, {})
        self.assertIn("couldn't see one face clearly", identity.take_events()[0])

    def test_a_name_must_be_a_name(self):
        identity, _camera, _store = _identity()
        self.assertFalse(identity.enrol("", 0))
        self.assertFalse(identity.enrol("rm -rf; \"x\"", 0))

    def test_forgetting_deletes_the_faceprints_and_the_name(self):
        identity, camera, store = _identity({"Rohan": ROHAN[None]})
        camera.face = ROHAN
        identity.offer(_FRAME, 0, True)
        identity.offer(_FRAME, IDENTITY_INTERVAL_S, True)
        self.assertTrue(identity.forget("Rohan"))
        self.assertEqual(store.faces, {})
        self.assertNotEqual(identity.person().state, "named")
        self.assertFalse(identity.forget("Rohan"))


class Keychain(unittest.TestCase):
    def test_faceprints_round_trip_through_text(self):
        prints = np.stack([ROHAN, ASHA])
        self.assertTrue(np.allclose(decode_prints(encode_prints(prints)), prints, atol=1e-2))

    def test_faceprints_go_to_security_on_its_input_never_its_command_line(self):
        calls = []
        stored = {}

        def run(argv, input=None, **_kwargs):
            calls.append((argv, input))
            if argv[1] == "-i":
                account = input.split('-a "', 1)[1].split('"', 1)[0]
                quoted = input.split('-w "', 1)[1].rsplit('"', 1)[0]
                stored[account] = quoted.replace('\\"', '"').replace("\\\\", "\\")
                return mock.Mock(returncode=0, stdout="")
            account = argv[argv.index("-a") + 1]
            return mock.Mock(returncode=0 if account in stored else 44, stdout=stored.get(account, ""))

        with mock.patch.object(face_id.subprocess, "run", side_effect=run):
            KeychainFaces("test service").save("Rohan", ROHAN[None])
        secret = encode_prints(ROHAN[None])
        self.assertTrue(all(secret not in " ".join(argv) for argv, _ in calls))
        self.assertTrue(any(secret in (text or "") for _, text in calls))


class Words(unittest.TestCase):
    def test_who_is_in_view_is_said_without_guessing(self):
        self.assertEqual(person_words(Person("person_0", "named", "Rohan", 0.7)), "Rohan")
        self.assertEqual(person_words(Person("person_0", "unknown")), "someone I don't know")
        self.assertEqual(who_reply(Person("person_0", "uncertain")),
                         "I can see a face, but not clearly enough to know who it is.")
        self.assertIn("Face recognition is off", who_reply(None))

    def test_an_alert_names_someone_only_when_ruby_is_sure(self):
        with tempfile.TemporaryDirectory() as folder:
            contacts = Path(folder) / "contacts.json"
            contacts.write_text('{"name": "Rohan"}', encoding="utf-8")
            box = SandboxAssist(None, Path(folder) / "log", contacts)
            self.assertEqual(box._subject(), "Rohan")  # face recognition off: the owner, as before
            box.person = Person("person_0", "named", "Asha", 0.7)
            self.assertEqual(box._subject(), "Asha")
            box.person = Person("person_0", "unknown")
            self.assertEqual(box._subject(), "Someone at Rohan's computer")
        note = practice_message("Rohan", subject="Someone at Rohan's computer")
        self.assertIn("Someone at Rohan's computer may need help.", note)
        self.assertIn("Ruby will message again if they respond.", note)


class Session(unittest.TestCase):
    """Through the real app: Ruby asks who is there, and learns a face with the name he gave."""

    def test_remember_my_face_and_who_do_you_see(self):
        identity, camera, store = _identity()
        camera.face = ASHA
        with tempfile.TemporaryDirectory() as bridge:
            commands = Path(bridge) / "commands"
            commands.touch()

            def send(*requests):
                def append():
                    with commands.open("a", encoding="ascii") as stream:
                        stream.write("".join(request.encode() + "\n" for request in requests))
                return append

            run = run_v0(script((450, hand(**OPEN))), argv=["--vertical", "medical", "--ruby-session", bridge],
                         faces=identity, keys={2: send(CommandRequest(Command.WHO, 1)),
                                               3: send(CommandRequest(Command.ENROL, 2, None, "Asha")),
                                               448: send(CommandRequest(Command.WHO, 3))})
            replies = Path(bridge, "replies").read_text(encoding="utf-8")
        self.assertIn("I can see a face. I'm still checking who it is.", replies)
        self.assertIn("I'll remember your face as Asha and keep it only on this Mac.", replies)
        self.assertIn("I'll remember you, Asha.", replies)
        self.assertIn("I can see Asha.", replies)
        self.assertIn("Asha", store.faces)
        self.assertIn("Person: Asha", run.overlays[-1][0])


class Phrases(unittest.TestCase):
    def test_the_face_commands_and_the_name_they_carry(self):
        self.assertEqual(face_name("remember my face my name is asha"), "Asha")
        self.assertEqual(face_name("this is rohan remember my face"), "Rohan")
        self.assertIsNone(face_name("remember my face"))
        self.assertIsNone(face_name("remember my face as the"))
        parser = CommandInterpreter()
        for text, expected in (("Ruby, remember my face", Command.ENROL),
                               ("Ruby, forget my face", Command.FORGET_FACE),
                               ("Ruby, who do you see?", Command.WHO),
                               ("Ruby, do you recognise me", Command.WHO)):
            with self.subTest(text=text):
                self.assertIs(parser.accept({"text": text}, 1), expected)
        request = CommandRequest(Command.ENROL, 4, None, "Asha")
        self.assertEqual(CommandRequest.decode(request.encode()), request)
        self.assertIsNone(CommandRequest.decode('{"command": "WHO", "id": 1, "expected": null}').argument)


if __name__ == "__main__":
    unittest.main()
