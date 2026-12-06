"""Rooms (R1): a camera with a room name watches that room's person, with a medical layer of its own."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_both_cameras import _Both, _Watcher
from v0_harness import OPEN, hand, run_v0, script

from gesture_control import app
from gesture_control.assist import COLLAPSE_HOLD_S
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


class InTheApp(_Both):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(app, "room_names", return_value={"kreo": GRAN})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_rooms_camera_never_takes_gesture_control(self):
        run = run_v0(script((20, hand(**OPEN))), {3: "k"}, argv=["--both-cameras", "--vertical", "lab"],
                     cameras=["mac", "kreo"])
        self.assertIn(f"The Kreo webcam watches {GRAN}, sir. Take its room name away first", run.output)
        self.assertEqual(run.opened, ["mac"])

    def test_the_room_is_on_the_screen_and_said_when_it_stops(self):
        _Watcher.fail_at = 6
        run = run_v0(script((20, hand(**OPEN))), argv=["--both-cameras", "--vertical", "lab"],
                     cameras=["mac", "kreo"])
        self.assertIn(f"I've stopped watching {GRAN}, sir.", run.output)

    def test_clicks_are_the_same_with_a_room_watched(self):
        from v0_harness import CLICK
        frames = script((10, hand(**OPEN)), (4, hand(**CLICK)), (10, hand(**OPEN)))
        alone = run_v0(frames, {0: "m"}, cameras=["mac", "kreo"])
        both = run_v0(frames, {0: "m"}, argv=["--both-cameras"], cameras=["mac", "kreo"])
        self.assertEqual([(e.kind, e.frame, e.x, e.y) for e in both.events],
                         [(e.kind, e.frame, e.x, e.y) for e in alone.events])


if __name__ == "__main__":
    unittest.main()
