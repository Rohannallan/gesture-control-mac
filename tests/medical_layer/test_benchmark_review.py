"""The blind review is independent, source bound, and never updates the labels."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from medical_layer.dataset import benchmark_review as review
from medical_layer.dataset.labels import digest


class BlindReview(unittest.TestCase):
    def setUp(self):
        rows = [dict(id=name, split="development", review="draft", events=[],
                     begin=dict(index=10), end=dict(index=25)) for name in review.CLIPS]
        rows[0]["events"].append(dict(onset=dict(index=11), down=dict(index=14), until=dict(index=25)))
        self.report = dict(format="benchmark-01", source_clocks=dict(timeline=rows))
        self.response = dict(version=review.VERSION, reference=digest(self.report["source_clocks"]),
                             answers=[dict(slot=0, kind="event", onset=11, down=14, until=25),
                                      dict(slot=1, kind="none"), dict(slot=2, kind="unclear")])

    def test_comparison_and_no_auto_confirmation(self):
        before = deepcopy(self.report)
        result = review.compare(self.report, self.response)
        self.assertEqual([r["agrees"] for r in result], [True, True, None])
        self.response["answers"][0].update(onset=10, down=15, until=24)
        first = review.compare(self.report, self.response)[0]
        self.assertFalse(first["agrees"])
        self.assertEqual(first["offset_frames"], dict(onset=-1, down=1, until=-1))
        self.assertEqual(before, self.report)

    def test_wrong_windows_stale_or_incomplete(self):
        for change in (dict(reference="wrong"), dict(answers=self.response["answers"][:2]),
                       dict(answers=self.response["answers"][::-1])):
            with self.assertRaises(ValueError):
                review.compare(self.report, dict(self.response, **change))
        rows = self.report["source_clocks"]["timeline"]
        rows[0]["split"] = "held_out"
        with self.assertRaisesRegex(ValueError, "development"):
            review.selection(self.report)
        rows.append(rows[0])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            review.selection(self.report)

    def test_reject_invalid_frames_and_contradictions(self):
        for change in (dict(onset=9), dict(onset=15), dict(until=14), dict(until=26),
                       dict(down=14.0), dict(kind="none"), dict(kind="unclear"), dict(kind="maybe")):
            response = deepcopy(self.response)
            response["answers"][0].update(change)
            with self.assertRaises(ValueError):
                review.compare(self.report, response)

    def test_decode_must_match_presentation_time(self):
        packet = b"\xff\xd8mock\xff\xd9"
        row = dict(time_base="1/10", begin=dict(index=1), end=dict(index=3))
        with patch.object(review, "probe", return_value=dict(time_base="1/10", pts=[2,5,6])), \
                patch.object(review.subprocess, "run") as run:
            run.return_value.stdout = packet*2
            run.return_value.stderr = b"config in time_base: 1/10, n: 0 pts: 5 n: 1 pts: 6"
            self.assertEqual(review.extract(Path("local"), row)["pts"], [5,6])
            run.return_value.stderr = b"config in time_base: 1/10, n: 0 pts: 4 n: 1 pts: 6"
            with self.assertRaisesRegex(ValueError, "presentation times"):
                review.extract(Path("local"), row)
