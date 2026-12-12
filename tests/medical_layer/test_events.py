"""Timing, isolation, coverage, provenance and review checks for Phase 0."""

import hashlib
import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from medical_layer.dataset.labels import digest, load_labels, validate
from medical_layer.dataset.review import save_edit
from medical_layer.dataset.score import score


def event(person="p1", start=1000):
    return dict(person=person, kind="fall", onset_ms=start, down_ms=start + 500, until_ms=start + 1000)


def clip(name, split, events):
    return dict(id=name, camera=name, group=name, file=name + ".mov", source="fixture", terms="test",
                sha256=hashlib.sha256(name.encode()).hexdigest(), place=name, lighting="day", view="high",
                review="confirmed", split=split, kind="event" if events else "normal", events=events,
                duration_ms=5000, begin_ms=500, end_ms=4500)


class Events(unittest.TestCase):
    def setUp(self):
        self.first = clip("gym", "development", [event()])
        self.second = clip("home", "held_out", [])
        self.labels = dict(format="windows-v1", clips=[self.first, self.second])
        self.run = dict(format="alerts-v1", labels_sha256=digest(self.labels), model_version="test",
                        windows=[dict(id=c["id"], camera=c["camera"], begin_ms=500, end_ms=4500,
                                      alerts=[]) for c in self.labels["clips"]])

    def check(self, alerts, normal=()):
        for window, entries in zip(self.run["windows"], [alerts, normal]):
            window["alerts"] = [dict(person=p, at_ms=t) for p, t in entries]
        self.run["labels_sha256"] = digest(self.labels)
        return score(self.labels, self.run)

    def test_time_boundaries_duplicate_and_wrong_person(self):
        report = self.check([("p1", 999), ("other", 1000), ("p1", 1000), ("p1", 1400), ("p1", 2000)])
        row = report["scores"][0]
        self.assertEqual((row["caught"], row["false_alerts"], row["alert_s"]), (1, 4, [0]))
        self.assertEqual(report["windows"][0]["hits"][0]["person"], "p1")

    def test_until_excluded_and_no_invented_latency(self):
        row = self.check([("p1", 2000)])["scores"][0]
        self.assertEqual((row["missed"], row["false_alerts"]), (1, 1))
        self.assertIsNone(row["mean_alert_s"])

    def test_simultaneous_people_and_separate_episodes(self):
        self.first["events"] += [event("p2"), dict(event(start=2000), kind="incident")]
        row = self.check([("p1", 1090), ("p2", 1090), ("p1", 2200)])["scores"][0]
        self.assertEqual(row["alert_s"], [.09, .09, .2])
        self.assertEqual(row["incident"], {"caught": 1, "total": 1})
        self.assertEqual(row["fall"], {"caught": 2, "total": 2})

    def test_time_counted_once_and_per_split_and_place(self):
        self.first["events"].append(event("p2"))
        rows = self.check([], [("p1", 1500)])["scores"]
        summary = {(r["split"], r["place"]): r for r in rows}
        self.assertAlmostEqual(summary["all", None]["false_per_camera_hour"], 450)
        self.assertAlmostEqual(summary["all", None]["normal_false_per_camera_hour"], 900)
        self.assertEqual(summary["held_out", "home"]["false_alerts"], 1)
        self.assertIsNone(summary["development", "gym"]["normal_false_per_camera_hour"])
        self.assertEqual(summary["all", "gym"]["missed"], 2)

    def test_incomplete_duplicate_and_unrecognised_coverage_rejected(self):
        windows = self.run["windows"]
        for bad in [windows[:1], windows + windows[:1], [dict(windows[0], id="new"), windows[1]]]:
            with self.assertRaises(ValueError):
                score(self.labels, dict(self.run, windows=bad))
        for key, value in [("camera", "other"), ("begin_ms", 0), ("end_ms", 4400), ("alerts", None)]:
            with self.assertRaises(ValueError):
                score(self.labels, dict(self.run, windows=[dict(windows[0], **{key:value}), windows[1]]))

    def test_invalid_alerts_rejected(self):
        for times in [[499], [4500], [501, 500], [True], [float("nan")], [1000.1], [None]]:
            with self.assertRaises(ValueError):
                self.check([("p1", t) for t in times])

    def test_drafts_and_label_changes_fail_closed(self):
        self.first["review"] = "draft"
        with self.assertRaisesRegex(ValueError, "unconfirmed"):
            self.check([])
        self.assertEqual(score(self.labels, self.run, allow_drafts=True)["drafts"], ["gym"])
        self.first["events"][0]["onset_ms"] += 1
        with self.assertRaisesRegex(ValueError, "different labels"):
            score(self.labels, self.run, allow_drafts=True)

    def test_same_group_or_file_cannot_cross_split(self):
        for key in ("group", "file", "sha256"):
            labels = deepcopy(self.labels)
            labels["clips"][1][key] = self.first[key]
            with self.assertRaisesRegex(ValueError, "leakage"):
                validate(labels)

    def test_no_double_count_or_missing_negative(self):
        self.labels["clips"].append(dict(self.first, id="other"))
        with self.assertRaisesRegex(ValueError, "overlapping"):
            validate(self.labels)
        self.labels["clips"].pop()
        del self.second["events"]
        with self.assertRaisesRegex(ValueError, "missing"):
            validate(self.labels)

    def test_invalid_labels(self):
        for changes in [dict(onset_ms=1), dict(down_ms=900), dict(until_ms=4501),
                        dict(person=" "), dict(kind="unknown"), dict(until_ms=None)]:
            self.first["events"] = [dict(event(), **changes)]
            with self.assertRaises(ValueError):
                validate(self.labels)
        self.first["events"] = [event(), event(start=1700)]
        with self.assertRaises(ValueError):
            validate(self.labels)

    def test_verify_real_file_identity(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "labels.json"
            for c in self.labels["clips"]:
                (path.parent / c["file"]).write_bytes(c["id"].encode())
            path.write_text(json.dumps(self.labels))
            self.assertEqual(load_labels(path, verify_media=True), self.labels)
            (path.parent / self.first["file"]).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "source changed"):
                load_labels(path, verify_media=True)

    def test_invalid_or_stale_edits_preserve_saved_labels(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "labels.json"
            path.write_text(json.dumps(self.labels))
            edit = dict(revision=digest(self.labels), id="home", review="draft", events=[event()])
            with self.assertRaises(ValueError):
                save_edit(path, dict(edit, events=[event(start=5000)]))
            self.assertEqual(load_labels(path), self.labels)
            updated = save_edit(path, edit)
            self.assertEqual(updated["clips"][1]["kind"], "event")
            self.assertEqual(updated["clips"][0], self.first)
            with self.assertRaisesRegex(ValueError, "stale"):
                save_edit(path, edit)
            self.assertEqual(load_labels(path), updated)
