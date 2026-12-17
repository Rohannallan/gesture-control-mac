"""A benchmark report cannot silently mix runs, review states or source frames."""

from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from medical_layer.dataset.benchmark import evaluate
from medical_layer.dataset.labels import digest
from medical_layer.dataset.points import JOINTS
from medical_layer.dataset.source_clock import boundary, verify


class SourceTimes(unittest.TestCase):
    def setUp(self):
        self.clock = dict(pts=[0, 250, 375, 900], size=[90, 60], time_base="1/1000")
        self.clip = dict(sha256="abc", id="camera", file="movie", camera="view", place="home",
                         review="draft", split="development", begin_ms=100, end_ms=1000,
                         events=[dict(person="one", kind="incident", onset_ms=247,
                                      down_ms=376, until_ms=980)])
        self.frame = dict(sha256="abc", clip="camera", time_base="1/1000", index=2,
                          pts=375, source_size=[90, 60])

    def test_variable_intervals_and_exclusive_end(self):
        self.assertEqual(boundary(self.clock, 250)["index"], 1)
        with patch("medical_layer.dataset.source_clock.probe", return_value=self.clock) as probe:
            report = verify(Path("."), {"clips":[self.clip, dict(self.clip, id="second")]},
                            [dict(frames=[self.frame])])
            probe.assert_called_once()
        first = report["timeline"][0]
        self.assertEqual(first["events"][0]["down"]["pts"], 900)
        self.assertEqual(first["end"]["index"], 4)
        self.assertIsNone(first["end"]["pts"])

    def test_reject_mismatch_and_empty_event(self):
        with patch("medical_layer.dataset.source_clock.probe", return_value=self.clock):
            for change in (dict(pts=374), dict(index=3), dict(index=4), dict(source_size=[89, 60]),
                           dict(time_base="1/100")):
                with self.assertRaisesRegex(ValueError, "source clock"):
                    verify(Path("."), {"clips":[self.clip]}, [dict(frames=[dict(self.frame, **change)])])
            self.clip["events"][0]["down_ms"] = 940
            with self.assertRaisesRegex(ValueError, "no down frame"):
                verify(Path("."), {"clips":[self.clip]}, [])


class Outputs(unittest.TestCase):
    def setUp(self):
        clips = []
        frames = []
        for i, (split, review) in enumerate((("development", "confirmed"),
                                             ("development", "draft"), ("held_out", "confirmed"))):
            name = "camera"+str(i)
            c = dict(id=name, file=name, camera=name, group=name, sha256=str(i)*64, source="test",
                     terms="test", place="home", lighting="day", view="high", duration_ms=1000,
                     review=review, split=split, begin_ms=0, end_ms=1000, events=[], kind="normal")
            clips.append(c)
            p = dict(person="a", partial=False, posture="lying", box=[0, 0, 10, 15],
                     points=dict.fromkeys(JOINTS))
            frames.append(dict(clip=name, camera=name, sha256=c["sha256"], pts=0, index=0, review="confirmed",
                               split=split, time_base="1/10", ignore=[], people=[p]))
        self.windows = dict(format="windows-v1", clips=clips)
        self.people = dict(format="people-v1", canvas=[32, 20], annotation_version="test", frames=frames)
        self.alerts = dict(format="alerts-v1", model_version="test", labels_sha256=digest(self.windows),
                           windows=[dict(id=c["id"], camera=c["camera"], begin_ms=0, end_ms=1000,
                                         alerts=[] if i != 1 else [dict(person="a", at_ms=1)])
                                    for i,c in enumerate(clips)])
        self.pred = dict(format="observations-v1", model_version="test", windows_sha256=digest(self.windows),
                         labels_sha256=digest(self.people), canvas=self.people["canvas"],
                         frames=[dict(clip=f["clip"], camera=f["camera"], pts=0, time_base="1/10",
                                      detections=[]) for f in frames])

    def test_absent_outputs_and_default_refusal(self):
        self.assertEqual(evaluate(self.windows, self.people), dict(people=None, events=None))
        with self.assertRaisesRegex(ValueError, "unconfirmed"):
            evaluate(self.windows, self.people, self.alerts)
        with self.assertRaisesRegex(ValueError, "unconfirmed"):
            evaluate(self.windows, self.people, observations=self.pred)

    def test_separate_review_and_held_out_groups(self):
        before = deepcopy(self.pred)
        result = evaluate(self.windows, self.people, self.alerts, self.pred, allow_drafts=True)
        self.assertEqual(before, self.pred)
        for kind in ("events", "people"):
            totals = [r for r in result[kind]["scores"] if r["place"] is None]
            self.assertEqual([(r["split"],r["review"]) for r in totals],
                             [("development","confirmed"),("development","draft"),("held_out","confirmed")])
            if kind == "events":
                self.assertEqual([r["false_alerts"] for r in totals], [0,1,0])
            else:
                self.assertTrue(all(r["total"] == 1 and r["found"] == 0 for r in totals))

    def test_conflicting_optional_index(self):
        for value in (1, False):
            self.pred["frames"][0]["index"] = value
            with self.assertRaisesRegex(ValueError, "frame index"):
                evaluate(self.windows, self.people, observations=self.pred, allow_drafts=True)

    def test_stale_wrong_version_and_incomplete(self):
        for change in (dict(windows_sha256="bad"), dict(model_version="wrong"),
                       dict(frames=self.pred["frames"][:-1]), dict(labels_sha256="bad")):
            with self.assertRaises(ValueError):
                evaluate(self.windows, self.people, self.alerts, dict(self.pred, **change), allow_drafts=True)

    def test_disputed_windows_are_separate_and_unclear_is_never_normal(self):
        review = dict(disputed=["camera0"], unresolved=["camera1"], all_agree=False)
        with self.assertRaisesRegex(ValueError, "independent review"):
            evaluate(self.windows, self.people, self.alerts, self.pred, review=review)
        run = evaluate(self.windows, self.people, self.alerts, self.pred, allow_drafts=True, review=review)
        for mode, key in (("events","windows"), ("people","frames")):
            self.assertEqual(len(run[mode][key]), 2)
            totals = [r for r in run[mode]["scores"] if r["place"] is None]
            self.assertEqual([(r["review"],r["split"]) for r in totals],
                             [("disputed","development"),("confirmed","held_out")])
        self.assertEqual(sum(r["false_alerts"] for r in run["events"]["scores"]), 0)
