"""Rooms (R1): a camera with a room name watches that room's person, with a medical layer of its own."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_both_cameras import _Both, _Watcher
from v0_harness import OPEN, hand, run_v0, script

from gesture_control import app
from gesture_control.assist import COLLAPSE_HOLD_S
from gesture_control.ruby import Command, CommandRequest
from gesture_control.rooms import RoomWatch, main, name_room, room_names
from gesture_control.sender import SimulatedSender

GRAN = "Grandmother's room"


def _room():
    folder = tempfile.mkdtemp()
    return RoomWatch("kreo", GRAN, SimulatedSender(), Path(folder), Path(folder) / "none.json", None)


def _collapse(scene, start, seconds, present=True):
    lines = []
    for tenth in range(int(seconds * 10)):
        lines += scene.step(start + tenth / 10, armed=True, present=present, collapse=present, shaking=False)
    return lines


class Names(unittest.TestCase):
    def test_a_camera_is_given_a_room_and_it_is_taken_away(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rooms.json"
            self.assertEqual(room_names(path), {})
            name_room("kreo", f"  {GRAN}  ", path)
            self.assertEqual(room_names(path), {"kreo": GRAN})
            name_room("kreo", None, path)
            self.assertEqual(room_names(path), {})

    def test_the_command_line_refuses_an_unknown_camera(self):
        with mock.patch("sys.stdout"):
            self.assertEqual(main(["phone", "Kitchen"]), 2)


class Asking(unittest.TestCase):
    def test_ruby_hears_watch_and_stop_watching_the_room(self):
        from gesture_control.ruby import _known_command
        for phrase in ("watch the other room", "watch grandmother s room", "rooms on"):
            self.assertIs(_known_command(phrase), Command.ROOMS_ON)
        for phrase in ("stop watching the other room", "stop watching grandma s room", "rooms off"):
            self.assertIs(_known_command(phrase), Command.ROOMS_OFF)
        self.assertIs(_known_command("watch me"), Command.WATCH)


class EachRoomIsItsOwn(unittest.TestCase):
    def test_an_incident_in_one_room_leaves_the_other_alone(self):
        desk, gran = _room(), _room()
        _collapse(gran.lab, 0.0, COLLAPSE_HOLD_S + 1)
        self.assertEqual((gran.lab.phase, desk.lab.phase), ("checkin", "idle"))
        self.assertEqual(gran.summary(True)["room"], GRAN)
        self.assertIn("incident", gran.summary(True))
        self.assertNotIn("incident", desk.summary(True))
        self.assertEqual(gran.live.phase, "idle")  # the lab never touches the room's production scene

    def test_a_room_escalates_as_a_scene_alone_does(self):
        alone, gran = _room().lab, _room()
        lines_alone = _collapse(alone, 0.0, 60)
        lines_room = _collapse(gran.lab, 0.0, 60)
        self.assertEqual(lines_room, lines_alone)

    def test_a_room_whose_camera_stops_keeps_counting_and_never_says_fine(self):
        gran = _room()
        _collapse(gran.lab, 0.0, COLLAPSE_HOLD_S + 1)
        said = []
        for tenth in range(600):
            said += gran.blind(COLLAPSE_HOLD_S + 1 + tenth / 10, lab=True)
        self.assertFalse(gran.seeing)
        self.assertIn("I can't see you.", said)
        self.assertNotEqual(gran.lab.phase, "checkin")  # it went on to the alert, simulated in the lab
        self.assertIn("CAN'T SEE", gran.status(True))

    def test_a_quiet_room_without_its_camera_has_nothing_to_say(self):
        self.assertEqual(_room().blind(5.0, lab=True), [])


def _run(frames, asks, argv, keys=None):
    """Run a session with Ruby: `asks` {frame: Command} go through the session's command file.
    Returns (run, everything said: printed and replied)."""
    with tempfile.TemporaryDirectory() as bridge:
        commands = Path(bridge) / "commands"
        commands.touch()

        def asker(command, turn):
            def ask():
                with commands.open("a", encoding="ascii") as stream:
                    stream.write(CommandRequest(command, turn).encode() + "\n")
            return ask

        keys = dict(keys or {})
        keys.update({frame: asker(command, turn) for turn, (frame, command) in enumerate(asks.items(), 1)})
        run = run_v0(frames, keys, argv=[*argv, "--ruby-session", bridge], cameras=["mac", "kreo"])
        replies = Path(bridge) / "replies"
        said = run.output + (replies.read_text(encoding="utf-8") if replies.exists() else "")
    return run, said


class InTheApp(_Both):
    def setUp(self):
        super().setUp()
        for patcher in (mock.patch.object(app, "room_names", return_value={"kreo": GRAN}),):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_off_unless_asked_a_named_camera_is_the_usual_second_angle(self):
        run = run_v0(script((20, hand(**OPEN))), argv=["--both-cameras", "--vertical", "lab"],
                     cameras=["mac", "kreo"])
        self.assertNotIn(GRAN, run.output)
        self.assertEqual(_Watcher.made, ["kreo"])

    def test_asked_the_room_is_watched_and_said_when_it_stops(self):
        _Watcher.fail_at = 8
        _, said = _run(script((20, hand(**OPEN))), {2: Command.ROOMS_ON}, ["--both-cameras", "--vertical", "lab"])
        self.assertIn(f"Watching {GRAN} through the Kreo webcam now, sir.", said)
        self.assertIn(f"I've stopped watching {GRAN}, sir.", said)

    def test_asked_the_rooms_camera_never_takes_gesture_control(self):
        run, said = _run(script((20, hand(**OPEN))), {2: Command.ROOMS_ON},
                         ["--both-cameras", "--vertical", "lab"], keys={6: "k"})
        self.assertIn(f"The Kreo webcam watches {GRAN}, sir. Take its room name away first", said)
        self.assertEqual(run.opened, ["mac"])

    def test_stopping_goes_back_to_what_was_on_before(self):
        _, said = _run(script((20, hand(**OPEN))), {2: Command.ROOMS_ON, 6: Command.ROOMS_OFF},
                       ["--vertical", "lab"])
        self.assertIn(f"Watching {GRAN} through the Kreo webcam now, sir.", said)
        self.assertIn("I've stopped watching the other room, sir.", said)
        self.assertEqual((_Watcher.made, _Watcher.closed), (["kreo"], ["kreo"]))  # one camera again, as before

    def test_clicks_are_the_same_with_a_room_watched(self):
        from v0_harness import CLICK
        frames = script((10, hand(**OPEN)), (4, hand(**CLICK)), (10, hand(**OPEN)))
        alone = run_v0(frames, {0: "m"}, cameras=["mac", "kreo"])
        both = run_v0(frames, {0: "m"}, argv=["--both-cameras"], cameras=["mac", "kreo"])
        self.assertEqual([(e.kind, e.frame, e.x, e.y) for e in both.events],
                         [(e.kind, e.frame, e.x, e.y) for e in alone.events])


if __name__ == "__main__":
    unittest.main()
