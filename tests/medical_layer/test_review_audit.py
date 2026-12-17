"""Round trip a review through the real millisecond event scorer."""

from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from medical_layer.dataset import benchmark_review, review_audit, source_clock
from medical_layer.dataset.labels import digest


class ReviewAudit(unittest.TestCase):
    def setUp(self):
        self.clock = dict(pts=[0,10,20,41,55,59], time_base="1/600", size=[100,120])
        event = dict(person="one", kind="fall", onset_ms=30, down_ms=68, until_ms=100)
        clips = [dict(id=name, camera=name, group=name, file=name, sha256=str(i)*64,
                      source="test", terms="test", place="gym", lighting="day", view="side",
                      split="development", review="confirmed", begin_ms=0, end_ms=100, duration_ms=100,
                      kind="event" if i<2 else "normal", events=[event] if i<2 else [])
                 for i,name in enumerate(benchmark_review.CLIPS)]
        self.windows = dict(format="windows-v1", clips=clips)
        with patch.object(source_clock,"probe",return_value=self.clock):
            clocks = source_clock.verify(Path("."), self.windows, [])
        self.report = dict(format="benchmark-01", inventory=dict(windows_sha256=digest(self.windows)),
                           source_clocks=clocks)
        self.response = dict(version=benchmark_review.VERSION, reference=digest(clocks),
                             answers=[dict(slot=0,kind="event",onset=1,down=4,until=5),
                                      dict(slot=1,kind="event",onset=2,down=3,until=6),
                                      dict(slot=2,kind="unclear")])

    def audit(self):
        with patch.object(source_clock,"probe",return_value=self.clock):
            return review_audit.audit(Path("."), self.windows, self.report, self.response)

    def test_different_labels_change_scoring_but_never_change_source(self):
        original = deepcopy((self.windows,self.report,self.response))
        result = self.audit()
        self.assertEqual(original, (self.windows,self.report,self.response))
        self.assertFalse(result["all_agree"])
        self.assertEqual(result["disputed"],[benchmark_review.CLIPS[0]])
        self.assertEqual(result["unresolved"],[benchmark_review.CLIPS[2]])
        first, second, last = result["comparisons"]
        trial = first["synthetic"]
        self.assertEqual(trial["marks"]["onset"]["ms"],16)
        self.assertEqual(trial["offset_ticks"]["onset"], -10)
        self.assertEqual(trial["scripted"]["onset"]["caught"],1)
        self.assertEqual(trial["scripted"]["down"]["latency_ms"],75)
        self.assertEqual(trial["original_at_review_onset"]["false"],1)
        self.assertEqual(trial["scripted"]["until"]["false"],1)
        self.assertEqual(trial["scripted"]["last_included_ms"]["caught"],1)
        self.assertTrue(second["agrees"])
        self.assertIsNone(second["synthetic"]["marks"]["until"]["pts"])
        self.assertNotIn("until",second["synthetic"]["scripted"])
        self.assertIsNone(last["synthetic"])

    def test_no_event_and_exact_agreement(self):
        self.response["answers"][0].update(onset=2,down=3,until=6)
        self.response["answers"][2]["kind"]="none"
        self.assertTrue(self.audit()["all_agree"])

    def test_stale_manifest_and_unrepresentable_frames(self):
        self.windows["clips"][0]["place"]="street"
        with self.assertRaisesRegex(ValueError,"stale labels"):
            self.audit()
        clock=dict(pts=[0,1,2,1000],time_base="1/10000")
        with self.assertRaisesRegex(ValueError,"cannot be represented"):
            review_audit.instant(clock,1,source_clock.boundary(clock,50))

    def normal_review(self):
        windows = deepcopy(self.windows)
        c = windows["clips"][2]
        c["review"] = "draft"
        audit = dict(response_sha256="review", unresolved=[c["id"]], disputed=["other"])
        decision = dict(decision="no_incident", windows_sha256=digest(windows), response_sha256="review",
                        clip=c["id"], sha256=c["sha256"], camera=c["camera"], note="walking",
                        time_base="1/600", begin_ms=16, end_ms=91, first=1, stop=4,
                        preview_frames=[1,3], pts_sha256=digest([10,20,41]))
        return windows, audit, decision

    def test_confirm_only_replacement_span(self):
        windows, old, decision = self.normal_review()
        before = deepcopy((windows,old))
        revised, audit = review_audit.resolve_normal(windows, old, decision, self.clock)
        self.assertEqual((windows,old),before)
        self.assertEqual(revised["clips"][:2], windows["clips"][:2])
        c = revised["clips"][2]
        self.assertEqual((c["begin_ms"], c["end_ms"], c["review"]), (16,91,"confirmed"))
        self.assertEqual(audit["unresolved"], [])
        self.assertFalse(audit["all_agree"])
        self.assertEqual(audit["disputed"], ["other"])

    def test_reject_stale_confirmation_and_invisible_edges(self):
        windows, old, decision = self.normal_review()
        for change in (dict(begin_ms=-1),dict(end_ms=110),dict(decision="unsure"),
                       dict(camera="b"),dict(sha256="bad"),dict(response_sha256="old"),
                       dict(windows_sha256="old"),dict(pts_sha256="bad"),dict(first=0),
                       dict(preview_frames=[1,2]),dict(preview_frames=[1,1,3])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                review_audit.resolve_normal(windows, old, dict(decision,**change), self.clock)
