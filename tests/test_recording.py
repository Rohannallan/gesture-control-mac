"""The recorder: when it writes, what it writes, that it loads back, and that it cannot block control."""

import dataclasses
import gzip
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import v0_harness as h
from v0_harness import CLICK, OPEN, hand, script

from gesture_control import recording, replay
from gesture_control.mapping import Display
from gesture_control.pipeline import Pipeline
from gesture_control.signals import to_ns

DISPLAY = Display(0.0, 0.0, 1000.0, 800.0)


def raw_frame(i, shift=0.0, seen=True):
    points = [(0.3 + 0.01 * j + shift, 0.2 + 0.02 * j) for j in range(21)] if seen else None
    return recording.v1_frame(i, to_ns(50.0 + i / 30), 640, 480, points)


def manifest(camera):
    return recording.new_manifest("take", camera, DISPLAY, {"hand_landmarker": __file__}, "experiment A", "a note")


class Session(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.folder = Path(self.dir.name) / "recordings" / "take"

    def record(self):
        pipeline, frames = Pipeline(DISPLAY), [raw_frame(0), raw_frame(1, seen=False), raw_frame(2, 0.1)]
        r = recording.SessionRecorder(self.folder, manifest(frames[0].camera))
        r.toggle(frames[0].processed_timestamp_ns, "control")
        pipeline.toggle("control")
        r.frame(frames[0], pipeline.step(frames[0]))
        r.frame(frames[1], pipeline.step(frames[1]))
        r.stall(pipeline.stall(frames[1].processed_timestamp_ns + 200_000_000))
        r.annotate(frames[1].processed_timestamp_ns, "expected_click")
        r.frame(frames[2], pipeline.step(frames[2]))
        r.close()
        return r, frames

    def rows(self):
        with gzip.open(self.folder / "signals.jsonl.gz", "rt") as f:
            return [json.loads(line) for line in f]

    def test_a_session_is_a_folder_of_three_files(self):
        self.record()
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["annotations.jsonl", "manifest.json", "signals.jsonl.gz"])

    def test_each_line_says_what_it_is_and_when(self):
        _, frames = self.record()
        rows = self.rows()
        self.assertEqual([r["record_type"] for r in rows], ["toggle", "signal_frame", "signal_frame", "camera_stall", "signal_frame"])
        self.assertEqual(rows[1]["timestamp_ns"], frames[0].processed_timestamp_ns)
        self.assertTrue(all(r["schema_version"] == 1 for r in rows))

    def test_a_frame_line_holds_all_three_levels_and_what_was_sent(self):
        self.record()
        row = self.rows()[1]
        self.assertEqual(sorted(row), ["commands", "control", "derived", "intent", "raw", "record_type", "schema_version", "timestamp_ns"])
        self.assertEqual(len(row["raw"]["hands"][0]["image_landmarks"]), 21)
        self.assertEqual(row["derived"]["hands"][0]["track_id"], "hand_0")
        self.assertEqual(row["intent"]["pointer_owner_track_id"], "hand_0")
        self.assertEqual([c[0] for c in row["commands"]], ["move"])

    def test_a_stall_line_has_no_raw_frame(self):
        self.record()
        self.assertNotIn("raw", self.rows()[3])

    def test_numbers_are_written_in_full(self):
        _, frames = self.record()
        x = self.rows()[4]["raw"]["hands"][0]["image_landmarks"][8][0]
        self.assertEqual(x, frames[2].hands[0].image_landmarks[8].x)  # not rounded: 0.3 + 0.08 + 0.1 in floating point

    def test_the_manifest_says_what_made_the_recording(self):
        self.record()
        m = json.loads((self.folder / "manifest.json").read_text())
        self.assertEqual((m["format"], m["version"], m["schema_version"], m["session_id"]), ("gesture-control-recording", 2, 1, "take"))
        self.assertEqual(m["camera"], {"source_name": "v1-recording", "width": 640, "height": 480, "nominal_fps": None,
                                       "mirrored_for_display": True})
        self.assertEqual(m["display"], {"x": 0.0, "y": 0.0, "width": 1000.0, "height": 800.0})
        self.assertEqual(m["tuning"]["PINCH_ENTER"], h.config.PINCH_ENTER)
        self.assertEqual(sorted(m["tuning"]), sorted(name for name in vars(h.config) if name.isupper()))
        self.assertRegex(m["git_commit"], r"^[0-9a-f]{40}$")
        self.assertRegex(m["models"]["hand_landmarker"], r"^[0-9a-f]{64}$")
        self.assertEqual((m["experiment_label"], m["notes"]), ("experiment A", "a note"))

    def test_the_manifest_ends_with_the_counts(self):
        r, _ = self.record()
        m = json.loads((self.folder / "manifest.json").read_text())
        self.assertEqual((r.frames, m["frames"], m["dropped_records"], m["error"]), (3, 3, 0, None))

    def test_what_ruby_heard_is_saved_as_words_and_replay_ignores_it(self):  # medical M4
        r, frames = self.record()
        folder = Path(self.dir.name) / "recordings" / "heard"
        pipeline = Pipeline(DISPLAY)
        r = recording.SessionRecorder(folder, manifest(frames[0].camera))
        r.frame(frames[0], pipeline.step(frames[0]))
        r.heard(frames[0].processed_timestamp_ns, "report", "chest:self")
        r.heard(frames[0].processed_timestamp_ns, "okay")
        r.frame(frames[2], pipeline.step(frames[2]))
        r.close()
        take = recording.load(folder)
        self.assertEqual([event for event in take.events if isinstance(event, recording.Heard)],
                         [recording.Heard(frames[0].processed_timestamp_ns, "report", "chest:self"),
                          recording.Heard(frames[0].processed_timestamp_ns, "okay")])
        self.assertEqual(replay.differences(replay.replay(take)), [])

    def test_annotations_go_to_their_own_file(self):
        _, frames = self.record()
        self.assertEqual(json.loads((self.folder / "annotations.jsonl").read_text()),
                         {"timestamp_ns": frames[1].processed_timestamp_ns, "label": "expected_click"})

    def test_it_loads_back_as_the_same_events(self):
        _, frames = self.record()
        take = recording.load(self.folder)
        self.assertEqual([type(e).__name__ for e in take.events], ["Toggle", "Frame", "Frame", "Stall", "Frame"])
        self.assertEqual([e.raw for e in take.events if isinstance(e, recording.Frame)], frames)
        self.assertEqual((take.width, take.height, take.display), (640, 480, DISPLAY))
        self.assertEqual(take.annotations, (recording.Annotation(frames[1].processed_timestamp_ns, "expected_click"),))
        self.assertFalse(take.truncated)

    def test_a_replay_reproduces_exactly_what_was_recorded(self):
        self.record()
        steps = replay.replay(recording.load(self.folder))
        self.assertEqual(sum(1 for s in steps if s.recorded is not None), 4)
        self.assertEqual(replay.differences(steps), [])

    def test_a_replay_with_other_tuning_shows_where_it_differs(self):
        self.record()
        # A wider display stands in for any change to the code or tuning.
        steps = replay.replay(recording.load(self.folder), Display(0.0, 0.0, 2000.0, 800.0))
        self.assertEqual({part for _, part, _, _ in replay.differences(steps)}, {"commands"})

    def test_an_existing_session_is_never_overwritten(self):
        _, frames = self.record()
        with self.assertRaises(FileExistsError):
            recording.SessionRecorder(self.folder, manifest(frames[0].camera))

    def test_a_file_cut_short_by_a_kill_loads_up_to_the_cut(self):
        self.record()
        path = self.folder / "signals.jsonl.gz"
        path.write_bytes(path.read_bytes()[:-12])  # the gzip trailer is missing
        take = recording.load(self.folder)
        self.assertTrue(take.truncated)
        self.assertEqual(len(take.events), 5)  # nothing that was written is lost

    def test_other_folders_and_other_versions_are_rejected(self):
        self.record()
        m = json.loads((self.folder / "manifest.json").read_text())
        (self.folder / "manifest.json").write_text(json.dumps({**m, "version": 3}))
        with self.assertRaisesRegex(ValueError, "version 3"):
            recording.load(self.folder)
        (self.folder / "manifest.json").write_text('{"something": "else"}')
        with self.assertRaisesRegex(ValueError, "not a gesture-control recording"):
            recording.load(self.folder)


class NeverBlocksControl(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.folder = Path(self.dir.name) / "take"
        self.pipeline = Pipeline(DISPLAY)

    def test_records_are_dropped_and_counted_when_the_writer_cannot_keep_up(self):
        gate, real_run = threading.Event(), recording.SessionRecorder._run

        def stuck(recorder):  # a writer that does nothing until it is let go
            gate.wait()
            real_run(recorder)

        with mock.patch.object(recording.SessionRecorder, "_run", stuck), mock.patch.object(recording, "RECORDER_QUEUE_SIZE", 5):
            r = recording.SessionRecorder(self.folder, manifest(raw_frame(0).camera))
            for i in range(12):  # returns at once every time: nothing here waits for the disk
                frame = raw_frame(i)
                r.frame(frame, self.pipeline.step(frame))
            self.assertEqual((r.frames, r.dropped), (5, 7))
            gate.set()
            r.close()
        take = recording.load(self.folder)
        self.assertEqual(len(take.events), 5)
        self.assertEqual(take.manifest["dropped_records"], 7)

    def test_a_disk_error_stops_the_recording_and_nothing_else(self):
        def broken(*args, **kwargs):
            raise OSError("disk full")

        with mock.patch.object(recording.gzip, "open", broken):
            r = recording.SessionRecorder(self.folder, manifest(raw_frame(0).camera))
            r._thread.join()
            for i in range(3):  # still safe to call, and still returns at once
                frame = raw_frame(i)
                r.frame(frame, self.pipeline.step(frame))
            r.close()
        self.assertEqual(str(r.error), "disk full")
        self.assertEqual(json.loads((self.folder / "manifest.json").read_text())["error"], "disk full")


    def test_a_record_that_cannot_be_written_stops_the_recording_and_is_reported(self):
        """Found live on 17 November 2026: the writer died on a value JSON could not take, and
        said nothing. The last 47 s of a take were lost without a word on the preview."""
        r = recording.SessionRecorder(self.folder, manifest(raw_frame(0).camera))
        frame = raw_frame(0)
        result = self.pipeline.step(frame)
        r.frame(frame, dataclasses.replace(result, commands=(object(),)))  # nothing the recorder knows how to write
        r._thread.join(2.0)
        self.assertIsNotNone(r.error)
        r.frame(frame, result)  # still safe to call
        r.close()
        self.assertIsNotNone(json.loads((self.folder / "manifest.json").read_text())["error"])


class V1Recordings(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "take.jsonl"

    HEADER = '{"format": "gesture-control-recording", "version": 1, "width": 640, "height": 480}\n'

    def test_a_v1_file_loads_as_one_hand_frames_and_toggles(self):
        points = [[round(0.01 * i, 5), round(0.02 * i, 5)] for i in range(21)]
        self.path.write_text(self.HEADER + '{"t": 0.0, "toggle": "control"}\n'
                             + json.dumps({"t": 0.0, "hand": points}) + '\n{"t": 0.0333, "hand": null}\n')
        take = recording.load(self.path)
        self.assertEqual((take.width, take.height, take.display, take.manifest), (640, 480, None, None))
        toggle, seen, empty = take.events
        self.assertEqual(toggle, recording.Toggle(0, "control"))
        self.assertEqual(seen.raw.hands[0].track_id, "hand_0")
        self.assertEqual(tuple(seen.raw.hands[0].image_landmarks[8]), (0.08, 0.16, None, None, None))  # V1 stored no depth
        self.assertIsNone(seen.raw.hands[0].handedness_label)
        self.assertIsNone(seen.raw.hands[0].world_landmarks)
        self.assertEqual((empty.raw.hands, empty.raw.processed_timestamp_ns), ((), 33_300_000))
        self.assertIsNone(seen.recorded)

    def test_other_files_and_other_versions_are_rejected(self):
        self.path.write_text('{"something": "else"}\n')
        with self.assertRaisesRegex(ValueError, "not a gesture-control recording"):
            recording.load(self.path)
        self.path.write_text('{"format": "gesture-control-recording", "version": 2, "width": 640, "height": 480}\n')
        with self.assertRaisesRegex(ValueError, "version 2"):
            recording.load(self.path)

    def test_an_unknown_toggle_is_rejected(self):
        self.path.write_text(self.HEADER + '{"t": 0.0, "toggle": "turbo"}\n')
        with self.assertRaisesRegex(ValueError, "turbo"):
            recording.load(self.path)


class RecordingFromTheApp(unittest.TestCase):
    def run_app(self, argv, keys=None):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        frames = script((3, hand(**OPEN)), (2, None), (3, hand(**CLICK)))
        run = h.run_v0(frames, keys=keys, argv=argv, recordings_dir=Path(self.dir.name) / "recordings")
        return run, Path(self.dir.name) / "recordings"

    def frames(self, folder):
        return [e for e in recording.load(folder / "take1").events if isinstance(e, recording.Frame)]

    def test_nothing_is_written_unless_recording_is_asked_for(self):
        _, folder = self.run_app([])
        self.assertFalse(folder.exists())

    def test_record_saves_every_frame_including_those_without_a_hand(self):
        run, folder = self.run_app(["--record", "take1"])
        self.assertEqual([bool(f.raw.hands) for f in self.frames(folder)], [True] * 3 + [False] * 2 + [True] * 3)
        self.assertIn("Saved 8 frames", run.output)

    def test_the_camera_and_the_display_are_in_the_manifest(self):
        _, folder = self.run_app(["--record", "take1", "--label", "clicks", "--notes", "left hand"])
        take = recording.load(folder / "take1")
        self.assertEqual((take.width, take.height, take.display), (640, 480, DISPLAY))
        self.assertEqual(take.manifest["camera"]["nominal_fps"], 30.0)
        self.assertEqual((take.manifest["experiment_label"], take.manifest["notes"]), ("clicks", "left hand"))

    def test_both_clock_readings_of_a_frame_are_kept(self):
        _, folder = self.run_app(["--record", "take1"])
        first, last = self.frames(folder)[0].raw, self.frames(folder)[-1].raw
        self.assertEqual(first.camera.source_timestamp_ns, to_ns(100.0))
        self.assertEqual(last.processed_timestamp_ns - first.processed_timestamp_ns, to_ns(100.0 + 7 / 30) - to_ns(100.0))
        self.assertEqual(first.hands[0].source_timestamp_ns, first.camera.source_timestamp_ns)

    def test_setting_changes_are_saved_after_the_frame_they_followed(self):
        _, folder = self.run_app(["--record", "take1"], keys={0: "m", 4: "d"})
        events = recording.load(folder / "take1").events
        placed = [(i, e.name) for i, e in enumerate(events) if isinstance(e, recording.Toggle)]
        self.assertEqual(placed, [(1, "control"), (6, "drag")])

    def test_a_number_key_marks_the_moment(self):
        _, folder = self.run_app(["--record", "take1"], keys={2: "1", 5: "5"})
        take = recording.load(folder / "take1")
        times = [f.raw.processed_timestamp_ns for f in self.frames(folder)]
        self.assertEqual(take.annotations, (recording.Annotation(times[2], "expected_click"),
                                            recording.Annotation(times[5], "expected_no_action")))

    def test_what_the_app_recorded_replays_to_exactly_what_it_sent(self):
        run, folder = self.run_app(["--record", "take1"], keys={0: "m", 4: "d"})
        steps = replay.replay(recording.load(folder / "take1"))
        self.assertEqual(replay.differences(steps), [])
        sent = [c[0] for s in steps for c in recording.encode_commands(s.commands)]
        self.assertEqual(sent, [{"down": "press", "up": "release"}.get(e.kind, e.kind) for e in run.events])

    def test_a_drag_that_starts_by_moving_is_recorded_to_the_end(self):
        """The take that showed the fault: a pinch that became a drag by moving, not by being held."""
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        frames = script((5, hand(at=(0.3, 0.5), **OPEN)), (3, hand(at=(0.3, 0.5), **CLICK)),
                        (10, lambda i: hand(at=(0.32 + 0.02 * i, 0.5), **CLICK)), (4, hand(at=(0.5, 0.5), **OPEN)))
        folder = Path(self.dir.name) / "recordings"
        run = h.run_v0(frames, keys={0: "m", 1: "d"}, argv=["--record", "take1"], recordings_dir=folder)
        take = recording.load(folder / "take1")
        self.assertEqual(len(self.frames(folder)), len(frames))
        self.assertIsNone(take.manifest["error"])
        self.assertTrue(any(row["dragging"] for f in self.frames(folder) for row in f.recorded["control"]))
        self.assertEqual(replay.differences(replay.replay(take)), [])
        self.assertEqual(run.overlays[-1][0][-1], f"REC take1: {len(frames)} frames")

    def test_an_existing_name_is_refused_before_the_camera_is_opened(self):
        _, folder = self.run_app(["--record", "take1"])
        before = (folder / "take1" / "signals.jsonl.gz").read_bytes()
        with self.assertRaises(SystemExit) as exit_:
            h.run_v0(script((2, hand(**OPEN))), argv=["--record", "take1"], recordings_dir=folder)
        self.assertIn("already exists", str(exit_.exception))
        self.assertEqual((folder / "take1" / "signals.jsonl.gz").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
