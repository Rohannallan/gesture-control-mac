"""Check local intake, recording clocks and whole-site reservations without cameras."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from medical_layer.dataset.surroundings import catalog, inspect, intake, register, review_times, starter


class Intake(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.inbox = self.root/"surroundings/inbox"
        self.inbox.mkdir(parents=True)
        self.source = self.inbox/"one.MOV"
        self.source.write_bytes(b"one")
        self.extra = self.inbox/"two.mp4"
        self.extra.write_bytes(b"two")
        self.item = dict(site="A", take="room-1", camera="left", split="training", place="home",
                         file="surroundings/inbox/one.MOV", permission="everyone_consented",
                         view="fixed", scenario="move", lighting="day")
        self.second = dict(self.item, camera="right", file="surroundings/inbox/two.mp4")
        self.plan = dict(format="surroundings-plan-v1", recordings=[self.item])
        bench = self.root/"benchmark"
        bench.mkdir()
        (bench/"old.mp4").write_bytes(b"old")
        clip = dict(id="old", camera="test", group="old", file="old.mp4", source="fixture",
                    terms="test", sha256=hashlib.sha256(b"old").hexdigest(), place="home",
                    lighting="day", view="high", review="draft", split="held_out", kind="normal",
                    events=[], begin_ms=0, end_ms=500, duration_ms=1000)
        self.windows = dict(format="windows-v1", clips=[clip])
        (bench/"labels.json").write_text(json.dumps(self.windows))
        probe = patch("medical_layer.dataset.surroundings.inspect",
                      return_value=("1/100", [320,180], [10,15,20,90,100]))
        self.inspect = probe.start()
        self.addCleanup(probe.stop)

    def test_prepare_never_decodes_or_grants_permission(self):
        plan = starter(self.root)
        self.assertEqual(len(plan["recordings"]), 2)
        self.assertIsNone(plan["recordings"][0]["permission"])
        with self.assertRaises(ValueError):
            intake(self.root, plan)
        self.inspect.assert_not_called()

    def test_pair_and_next_batch(self):
        first = intake(self.root, self.plan)
        self.assertEqual(len(starter(self.root)["recordings"]), 1)
        second = intake(self.root, dict(self.plan, recordings=[self.second]))
        self.assertNotEqual(first, second)
        self.assertEqual(len(catalog(self.root)), 2)
        self.assertFalse(starter(self.root)["recordings"])
        row = json.loads(first.read_text())["recordings"][0]
        self.assertEqual(row["review"], "pending")
        self.assertNotIn("events", row)
        self.assertEqual([p["index"] for p in row["samples"]], [0,3,4])
        self.assertIsNone(row["capture_span_ms"])
        self.assertEqual(row["largest_gap_ms"], 700)

    def test_site_take_camera_and_file_isolation(self):
        intake(self.root, self.plan)
        for bad in (dict(self.second, site="a", split="held_out"),
                    dict(self.second, site="b"), dict(self.second, camera="LEFT"),
                    dict(self.second, site="old", take="new"), dict(self.second, file=self.item["file"])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                intake(self.root, dict(self.plan, recordings=[bad]))
        self.assertEqual(len(catalog(self.root)), 1)

    def test_duplicates_and_reserved_material(self):
        self.plan["recordings"].append(self.second)
        self.extra.write_bytes(b"one")
        with self.assertRaisesRegex(ValueError, "duplicate recording"):
            intake(self.root, self.plan)
        self.assertFalse(catalog(self.root))
        self.source.write_bytes(b"old")
        with self.assertRaisesRegex(ValueError, "benchmark"):
            register(self.root, self.plan, self.windows)
        owner = self.root/"own"/"test"
        owner.mkdir(parents=True)
        (owner/"clip.mp4").write_bytes(b"private")
        self.source.write_bytes(b"private")
        with self.assertRaisesRegex(ValueError, "reserved"):
            register(self.root, self.plan, self.windows)

    def test_no_outside_access_or_implicit_consent(self):
        self.source.unlink()
        self.source.symlink_to(self.root/"benchmark"/"old.mp4")
        with self.assertRaisesRegex(ValueError, "outside"):
            starter(self.root)
        with self.assertRaisesRegex(ValueError, "outside"):
            register(self.root, self.plan, self.windows)
        self.item.update(self.second, permission=None)
        with self.assertRaisesRegex(ValueError, "permission"):
            register(self.root, self.plan, self.windows)
        self.inspect.assert_not_called()

    def test_optional_metadata_is_measured_or_unknown(self):
        for edit in (dict(camera_height_m=0), dict(camera_height_m=float("nan")),
                     dict(people_count=True), dict(people_count=2, permission="empty_authorized_site")):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                register(self.root, dict(self.plan, recordings=[dict(self.item, **edit)]), self.windows)
        self.item["camera_height_m"] = 1.4
        row = register(self.root, self.plan, self.windows)["recordings"][0]
        self.assertEqual(row["camera_height_m"], 1.4)
        self.assertIsNone(row["people_count"])

    def test_capture_log_is_separate_and_must_match(self):
        self.item["frame_times"] = "times.jsonl"
        clock = self.inbox/"times.jsonl"
        clock.write_text("".join(json.dumps(dict(frame=i,timestamp_ns=i*100000000))+"\n"
                                 for i in range(5)))
        row = register(self.root, self.plan, self.windows)["recordings"][0]
        self.assertEqual(row["capture_minus_media_ms"], -500)
        self.assertEqual(row["largest_capture_gap_ms"], 100)
        self.assertEqual(row["samples"][1], dict(index=2, pts=20, capture_ns=200000000))
        clock.write_text("")
        with self.assertRaisesRegex(ValueError, "timing count"):
            register(self.root, self.plan, self.windows)


class VideoProbe(unittest.TestCase):
    def test_short_take_and_unknown_gap(self):
        result = review_times("1/30", [8])
        self.assertEqual(len(result["samples"]), 1)
        self.assertIsNone(result["largest_gap_ms"])

    @patch("medical_layer.dataset.surroundings.subprocess.run")
    def test_decode_validation(self, run):
        video = dict(width=160, height=90, time_base="1/600", nb_frames="2")
        frame = dict(width=160, height=90, pts=0)
        run.return_value.stderr = b""
        for frames in ([frame], [frame, frame], [frame, dict(frame, pts=None)],
                       [frame, dict(frame, pts=2, width=180)]):
            run.return_value.stdout = json.dumps(dict(streams=[video], frames=frames))
            with self.assertRaises(ValueError):
                inspect(Path("test.mp4"))
        run.return_value.stdout = json.dumps(dict(streams=[video], frames=[frame,dict(frame,pts=20)]))
        self.assertEqual(inspect(Path("test.mp4")), ("1/600", [160,90], [0,20]))
        run.return_value.stderr = b"decode failure"
        with self.assertRaises(ValueError):
            inspect(Path("test.mp4"))
