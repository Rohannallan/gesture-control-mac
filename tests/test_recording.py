"""The recorder: when it writes, what it writes, and that it loads back."""

import json
import tempfile
import unittest
from pathlib import Path

import v0_harness as h
from v0_harness import CLICK, OPEN, hand, script

from gesture_control import recording
from gesture_control.perception import HandFrame, Point


def a_hand(shift=0.0):
    return HandFrame(tuple(Point(0.01 * i + shift, 0.02 * i, -0.5) for i in range(21)))


class Format(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "take.jsonl"

    def record(self):
        r = recording.Recorder(self.path, 640, 480)
        r.toggle("control")  # pressed before the first frame
        r.frame(50.0, a_hand())
        r.frame(50.0333, None)
        r.toggle("drag")
        r.frame(50.0667, a_hand(0.1))
        r.close()
        return r

    def test_file_is_a_header_then_one_json_line_per_frame_or_toggle(self):
        self.record()
        rows = [json.loads(line) for line in self.path.read_text().splitlines()]
        self.assertEqual(rows[0], {"format": "gesture-control-recording", "version": 1, "width": 640, "height": 480})
        self.assertEqual([sorted(r) for r in rows[1:]], [["t", "toggle"], ["hand", "t"], ["hand", "t"], ["t", "toggle"], ["hand", "t"]])
        self.assertEqual([r["t"] for r in rows[1:]], [0.0, 0.0, 0.0333, 0.0333, 0.0667])

    def test_only_x_and_y_of_the_21_landmarks_are_stored(self):
        self.record()
        rows = [json.loads(line) for line in self.path.read_text().splitlines()]
        self.assertEqual(len(rows[2]["hand"]), 21)
        self.assertEqual(rows[2]["hand"][8], [0.08, 0.16])
        self.assertIsNone(rows[3]["hand"])

    def test_frame_count_is_reported(self):
        self.assertEqual(self.record().frames, 3)

    def test_it_loads_back_as_the_same_events(self):
        self.record()
        take = recording.load(self.path)
        self.assertEqual((take.width, take.height), (640, 480))
        kinds = [type(e).__name__ for e in take.events]
        self.assertEqual(kinds, ["Toggle", "Frame", "Frame", "Toggle", "Frame"])
        self.assertEqual([e.name for e in take.events if isinstance(e, recording.Toggle)], ["control", "drag"])
        frames = [e for e in take.events if isinstance(e, recording.Frame)]
        self.assertIsNone(frames[1].hand)
        self.assertEqual(frames[2].hand.image[8], Point(0.18, 0.16, 0.0))

    def test_an_existing_recording_is_never_overwritten(self):
        self.record()
        with self.assertRaises(FileExistsError):
            recording.Recorder(self.path, 640, 480)

    def test_other_files_and_other_versions_are_rejected(self):
        self.path.write_text('{"something": "else"}\n')
        with self.assertRaisesRegex(ValueError, "not a gesture-control recording"):
            recording.load(self.path)
        self.path.write_text('{"format": "gesture-control-recording", "version": 2, "width": 640, "height": 480}\n')
        with self.assertRaisesRegex(ValueError, "version 2"):
            recording.load(self.path)

    def test_an_unknown_toggle_is_rejected(self):
        self.path.write_text('{"format": "gesture-control-recording", "version": 1, "width": 640, "height": 480}\n'
                             '{"t": 0.0, "toggle": "turbo"}\n')
        with self.assertRaisesRegex(ValueError, "turbo"):
            recording.load(self.path)


class RecordingFromTheApp(unittest.TestCase):
    def run_app(self, argv, keys=None):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        frames = script((3, hand(**OPEN)), (2, None), (3, hand(**CLICK)))
        run = h.run_v0(frames, keys=keys, argv=argv, recordings_dir=Path(self.dir.name) / "recordings")
        return run, Path(self.dir.name) / "recordings"

    def test_nothing_is_written_unless_recording_is_asked_for(self):
        _, folder = self.run_app([])
        self.assertFalse(folder.exists())

    def test_record_saves_every_frame_including_those_without_a_hand(self):
        run, folder = self.run_app(["--record", "take1"])
        take = recording.load(folder / "take1.jsonl")
        frames = [e for e in take.events if isinstance(e, recording.Frame)]
        self.assertEqual([f.hand is not None for f in frames], [True] * 3 + [False] * 2 + [True] * 3)
        self.assertEqual((take.width, take.height), (640, 480))
        self.assertIn("Saved 8 frames", run.output)

    def test_times_are_seconds_from_the_first_frame(self):
        _, folder = self.run_app(["--record", "take1"])
        frames = [e for e in recording.load(folder / "take1.jsonl").events if isinstance(e, recording.Frame)]
        self.assertEqual(frames[0].t, 0.0)
        self.assertAlmostEqual(frames[-1].t, 7 / 30, places=3)

    def test_setting_changes_are_saved_after_the_frame_they_followed(self):
        _, folder = self.run_app(["--record", "take1"], keys={0: "m", 4: "d"})
        events = recording.load(folder / "take1.jsonl").events
        placed = [(i, e.name) for i, e in enumerate(events) if isinstance(e, recording.Toggle)]
        self.assertEqual(placed, [(1, "control"), (6, "drag")])

    def test_an_existing_name_is_refused_before_the_camera_is_opened(self):
        _, folder = self.run_app(["--record", "take1"])
        before = (folder / "take1.jsonl").read_text()
        with self.assertRaises(SystemExit) as exit_:
            h.run_v0(script((2, hand(**OPEN))), argv=["--record", "take1"], recordings_dir=folder)
        self.assertIn("already exists", str(exit_.exception))
        self.assertEqual((folder / "take1.jsonl").read_text(), before)


if __name__ == "__main__":
    unittest.main()
