"""Combined mode (C3): one camera has gesture control, the other watches the body, face and surroundings."""

import gzip
import json
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from test_face_id import ROHAN, _identity
from v0_harness import CLICK, OPEN, _point, hand, run_v0, script

from gesture_control import app, cameras, capture, hud
from gesture_control.config import WATCH_MODEL_SIZE
from gesture_control.perception import HandDetection, _landmarks
from gesture_control.recording import MANIFEST, SIGNALS, Seen, load
from gesture_control.ruby import Command, CommandRequest, _known_command, idle_camera
from gesture_control.watch_camera import WatchReading

_NAMES = {"mac": "MacBook Air Camera", "kreo": "Kreo Owl Camera"}


class _Watcher:
    """Stands in for WatchingCamera: a new reading each time one is asked for, in step with the run,
    with the hands `seeing` gives for that reading. The real one reads on a thread of its own."""

    made, closed = [], []
    seeing = None  # reading number -> landmarks or None; None for no hands at all
    fail_at = None  # reading number at which its models fail

    def __init__(self, choice, hands, head=None, body=None, objects=None):
        hands.close()
        self.choice, self.error, self.looking, self._seq = choice, None, False, 0
        self.cap = types.SimpleNamespace(name=_NAMES[choice], fps=30.0)
        _Watcher.made.append(choice)

    def latest(self):
        self._seq += 1
        if _Watcher.fail_at is not None and self._seq >= _Watcher.fail_at:
            self.error = RuntimeError("the watching model stopped")
        landmarks = _Watcher.seeing(self._seq) if _Watcher.seeing else None
        hands = () if landmarks is None else (
            HandDetection(_landmarks([_point(p) for p in landmarks]), None, "Right", 0.9),)
        width, height = WATCH_MODEL_SIZE
        small = np.zeros((height, width, 3), np.uint8)
        return WatchReading(self._seq, 100.0 + self._seq / 30, np.zeros((1080, 1920, 3), np.uint8), small, hands,
                            None, 5.0, None, 0.5, 0.2)

    def close(self):
        _Watcher.closed.append(self.choice)


class _Both(unittest.TestCase):
    def setUp(self):
        _Watcher.made, _Watcher.closed, _Watcher.seeing, _Watcher.fail_at = [], [], None, None
        patcher = mock.patch.object(app, "WatchingCamera", _Watcher)
        patcher.start()
        self.addCleanup(patcher.stop)


class StartingAndStopping(_Both):
    def test_the_flag_starts_the_other_camera_watching(self):
        run = run_v0(script((5, hand(**OPEN))), argv=["--both-cameras"], cameras=["mac", "kreo"])
        self.assertEqual(run.opened, ["mac"])  # the control camera; the watching one is the stand-in
        self.assertEqual(_Watcher.made, ["kreo"])
        self.assertIn("Watching through: Kreo Owl Camera (kreo), 1920x1080 at 30.0 frames a second.", run.output)
        self.assertEqual(_Watcher.closed, ["kreo"])  # closed when the session ends

    def test_the_preview_shows_both_pictures_side_by_side(self):
        run = run_v0(script((5, hand(**OPEN))), argv=["--both-cameras"], cameras=["mac", "kreo"])
        self.assertEqual(run.shown.shape[:2], (480, 640 + 853))

    def test_without_the_other_camera_it_says_so_and_runs_on_one(self):
        run = run_v0(script((5, hand(**OPEN))), argv=["--both-cameras"], cameras=["mac"])
        self.assertEqual(_Watcher.made, [])
        self.assertIn("The Kreo webcam isn't connected, sir. Connected: the Mac's camera. "
                      "Only the Mac's camera is on.", run.output)
        self.assertEqual(run.shown.shape[:2], (480, 640))

    def test_the_b_key_turns_watching_on_and_off(self):
        run = run_v0(script((10, hand(**OPEN))), {2: "b", 5: "b"}, cameras=["mac", "kreo"])
        self.assertIn("Both cameras are on, sir: the Mac's camera has gesture control and the Kreo webcam is "
                      "watching.", run.output)
        self.assertIn("One camera now, sir: the Mac's camera.", run.output)
        self.assertEqual((_Watcher.made, _Watcher.closed), (["kreo"], ["kreo"]))

    def test_a_failed_watching_camera_is_said_and_the_cursor_carries_on(self):
        _Watcher.fail_at = 3
        frames = script((10, hand(**OPEN)), (4, hand(**CLICK)), (10, hand(**OPEN)))
        run = run_v0(frames, {0: "m"}, argv=["--both-cameras"], cameras=["mac", "kreo"])
        self.assertIn("Watching through the Kreo webcam stopped, sir. Only the Mac's camera is on.", run.output)
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])


class TheCursorStaysTheControlCameras(_Both):
    def test_a_pinch_seen_only_by_the_watching_camera_never_clicks(self):
        _Watcher.seeing = lambda seq: hand(**CLICK)
        run = run_v0(script((30, hand(**OPEN))), {0: "m"}, argv=["--both-cameras"], cameras=["mac", "kreo"])
        self.assertEqual(run.buttons, [])

    def test_clicks_are_the_same_with_the_other_camera_watching(self):
        _Watcher.seeing = lambda seq: hand(**OPEN)
        frames = script((10, hand(**OPEN)), (4, hand(**CLICK)), (10, hand(**OPEN)), (4, hand(**CLICK)),
                        (10, hand(**OPEN)))
        alone = run_v0(frames, {0: "m"}, cameras=["mac", "kreo"])
        both = run_v0(frames, {0: "m"}, argv=["--both-cameras"], cameras=["mac", "kreo"])
        self.assertEqual([(e.kind, e.frame, e.x, e.y) for e in both.events],
                         [(e.kind, e.frame, e.x, e.y) for e in alone.events])


class SwitchingInCombinedMode(_Both):
    def test_the_cameras_trade_jobs(self):
        run = run_v0(script((30, hand(**OPEN))), {3: "k"}, argv=["--both-cameras"], cameras=["mac", "kreo"])
        self.assertEqual(run.opened, ["mac", "kreo"])
        self.assertEqual(_Watcher.made, ["kreo", "mac"])
        self.assertIn("Gesture control is on the Kreo webcam now, sir. The Mac's camera is watching.", run.output)

    def test_unplugging_the_watching_camera_goes_back_to_one(self):
        class Polled(capture.CameraWatch):  # macOS is asked every CAMERA_POLL_S; here, at every check
            def changes(self):
                self.poll()
                return super().changes()

        connected = ["mac", "kreo"]
        with mock.patch.object(app, "CameraWatch", Polled):
                run = run_v0(script((30, hand(**OPEN))), {3: lambda: connected.remove("kreo")},
                         argv=["--both-cameras"], cameras=connected)
        self.assertIn("The Kreo webcam was unplugged, sir. Only the Mac's camera is on now.", run.output)
        self.assertEqual(_Watcher.closed[:1], ["kreo"])


class TheWatchingCameraChecksFaces(_Both):
    def test_faces_are_checked_in_its_full_picture_and_learnt_against_it(self):
        identity, face, _ = _identity()
        face.face = ROHAN
        shapes = []
        read = identity._read
        identity._read = lambda frame, *models: shapes.append(frame.shape) or read(frame, *models)
        learnt = []
        # No camera placed: the watching camera is the one read. (With one in front and the body
        # followed on both, as the medical layer now does, the front one would be: test_body_both.)
        with tempfile.TemporaryDirectory() as bridge, \
                mock.patch.object(app, "learnt_on", lambda name, choice: learnt.append((name, choice))), \
                mock.patch.object(app, "camera_places", lambda: {}):
            commands = Path(bridge) / "commands"
            commands.touch()

            def enrol():
                with commands.open("a", encoding="ascii") as stream:
                    stream.write(CommandRequest(Command.ENROL, 1, None, "Rohan").encode() + "\n")

            run_v0(script((450, hand(**OPEN))), {3: enrol},
                   argv=["--vertical", "medical", "--both-cameras", "--ruby-session", bridge],
                   faces=identity, cameras=["mac", "kreo"])
        self.assertTrue(shapes)
        self.assertEqual(set(shapes), {(1080, 1920, 3)})
        self.assertEqual(learnt, [("Rohan", "kreo")])


    def test_who_each_camera_named_is_recorded_beside_its_own_signals(self):
        identity, face, _ = _identity()
        face.face = ROHAN
        with tempfile.TemporaryDirectory() as bridge, tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(app, "learnt_on", lambda name, choice: None), \
                mock.patch.object(app, "camera_places", lambda: {}):
            commands = Path(bridge) / "commands"
            commands.touch()

            def enrol():
                with commands.open("a", encoding="ascii") as stream:
                    stream.write(CommandRequest(Command.ENROL, 1, None, "Rohan").encode() + "\n")

            run_v0(script((450, hand(**OPEN))), {3: enrol},
                   argv=["--vertical", "medical", "--both-cameras", "--ruby-session", bridge, "--record", "take"],
                   faces=identity, cameras=["mac", "kreo"], recordings_dir=folder)
            watching = [event for event in load(Path(folder) / "take" / "watch").events if isinstance(event, Seen)]
            control = [event for event in load(Path(folder) / "take").events if isinstance(event, Seen)]
        self.assertEqual(watching[0].name, "Rohan")  # the Kreo watched, and its face check named him
        self.assertNotIn("Rohan", [event.name for event in control])  # the Mac's camera had no face check


class TheWatchingCamerasRecord(_Both):
    def test_its_measurements_are_recorded_apart_with_their_own_source(self):
        _Watcher.seeing = lambda seq: hand(**OPEN)
        with tempfile.TemporaryDirectory() as folder:
            run_v0(script((10, hand(**OPEN))), argv=["--both-cameras", "--record", "take"], cameras=["mac", "kreo"],
                   recordings_dir=folder)
            watch = Path(folder) / "take" / "watch"
            manifest = json.loads((watch / MANIFEST).read_text())
            with gzip.open(watch / SIGNALS, "rt") as signals:
                records = [json.loads(line) for line in signals]
            with gzip.open(Path(folder) / "take" / SIGNALS, "rt") as signals:
                control = [json.loads(line) for line in signals]
        self.assertIn("Kreo Owl Camera", json.dumps(manifest))
        def sources(lines):
            return {line["raw"]["camera"]["source_name"] for line in lines if line["record_type"] == "signal_frame"}
        self.assertEqual(sources(records), {"camera:Kreo Owl Camera"})
        self.assertEqual(sources(control), {"camera:MacBook Air Camera"})


class Picture(unittest.TestCase):
    def test_side_by_side_keeps_each_picture_whole(self):
        left = np.full((480, 640, 3), 10, np.uint8)
        right = np.full((540, 960, 3), 200, np.uint8)
        canvas, split = hud.side_by_side(left, right)
        self.assertEqual(canvas.shape, (480, 640 + 853, 3))
        self.assertAlmostEqual(split, 640 / 1493)
        self.assertTrue((canvas[:, :640] == 10).all() and (canvas[:, 640:] == 200).all())

    def test_placed_moves_hands_left_and_the_body_right(self):
        landmarks = (_landmarks([_point((0.5, 0.25))]),)
        facts = hud.HudFacts("control", 30.0, "off", face=((0.5, 0.5),), body=(("nose", 0.0, 0.1, True),),
                             outline=((1.0, 0.2),))
        hands, moved = hud.placed([(landmarks[0], "state", True)], facts, 0.4)
        self.assertAlmostEqual(hands[0][0][0].x, 0.2)
        self.assertEqual(hands[0][0][0].y, 0.25)
        self.assertAlmostEqual(moved.face[0][0], 0.7)
        self.assertAlmostEqual(moved.body[0][1], 0.4)
        self.assertAlmostEqual(moved.outline[0][0], 1.0)
        self.assertEqual(hud.placed(hands, facts, None), (hands, facts))


class RubyWords(unittest.TestCase):
    def test_her_phrases(self):
        for phrase, command in (("use both cameras", Command.CAMERA_BOTH),
                                ("turn on both cameras", Command.CAMERA_BOTH),
                                ("let the other camera watch", Command.CAMERA_BOTH),
                                ("use one camera", Command.CAMERA_ONE),
                                ("turn off the second camera", Command.CAMERA_ONE)):
            self.assertIs(_known_command(phrase), command, phrase)

    def test_every_connected_camera_opens_unless_he_said_use_one_camera(self):
        # Owner, 8 December 2026: "use all the tools at once".
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "camera.json"
            with mock.patch.object(cameras, "CHOICE_PATH", path):
                self.assertTrue(cameras.remembered_both())  # nothing saved
                self.assertEqual(idle_camera(Command.CAMERA_ONE, {"mac", "kreo"}),
                                 "Done, sir. Only the Mac's camera will be on when it starts.")
                self.assertFalse(cameras.remembered_both())

    def test_with_nothing_running_the_choice_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "camera.json"
            with mock.patch.object(cameras, "CHOICE_PATH", path):
                both = {"mac", "kreo"}
                self.assertEqual(idle_camera(Command.CAMERA_BOTH, both),
                                 "Done, sir. Both cameras will be on when it starts: the Mac's camera for gesture "
                                 "control and the Kreo webcam watching.")
                self.assertTrue(cameras.remembered_both())
                self.assertEqual(idle_camera(Command.CAMERA_WHICH, both),
                                 "Gesture control will use the Mac's camera when it starts, sir. The Kreo webcam "
                                 "will watch. Connected: the Mac's camera and the Kreo webcam.")
                cameras.remember("kreo")  # switching keeps combined mode
                self.assertTrue(cameras.remembered_both())
                self.assertEqual(idle_camera(Command.CAMERA_ONE, both),
                                 "Done, sir. Only the Kreo webcam will be on when it starts.")
                self.assertFalse(cameras.remembered_both())
                self.assertEqual(idle_camera(Command.CAMERA_BOTH, {"kreo"}),
                                 "The Mac's camera isn't connected, sir. Connected: the Kreo webcam.")


if __name__ == "__main__":
    unittest.main()
