"""Synthetic event controls must stay split, fail on scorer errors and preserve input labels."""

from copy import deepcopy
import hashlib
import json
import unittest
from unittest.mock import patch

from medical_layer.dataset.event_controls import controls
from medical_layer.dataset.score import score


def clip(name, events, *, split="development", review="confirmed"):
    return dict(id=name, camera=name, file=name+".mov", group=name, source="test", terms="fixture",
                sha256=hashlib.sha256(name.encode()).hexdigest(), place="gym", lighting="day",
                view="fixed", split=split, review=review, duration_ms=1000, begin_ms=0, end_ms=1000,
                kind="event" if events else "normal", events=events)


def fall(person="p1", onset=100, until=500):
    return dict(person=person, kind="fall", onset_ms=onset, down_ms=onset+50, until_ms=until)


class EventControls(unittest.TestCase):
    def test_review_status_and_held_out_separation(self):
        labels = dict(format="windows-v1", clips=[
            clip("confirmed", [fall()]), clip("positive", [fall(until=1000)], review="draft"),
            clip("negative", [], review="draft"), clip("reserved", [fall()], split="held_out")])
        original = deepcopy(labels)
        with patch("medical_layer.dataset.event_controls.score", wraps=score) as scorer:
            result = controls(labels)
        for call in scorer.call_args_list:
            subset = call.args[0]["clips"]
            self.assertEqual({c["split"] for c in subset}, {"development"})
            self.assertEqual(len({c["review"] for c in subset}), 1)
        self.assertEqual(labels, original)
        self.assertTrue(result["synthetic"])
        self.assertEqual(result["held_out_excluded"], 1)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        confirmed, draft = (result["groups"][name] for name in ("confirmed", "draft"))
        self.assertEqual(confirmed["windows"], 1)
        self.assertEqual(draft["windows"], 2)
        self.assertEqual(confirmed["cases"]["late"]["actual"]["false_alerts"], 1)
        self.assertNotIn("late", draft["cases"])
        self.assertIn("late_at_end/positive", draft["rejections"])
        self.assertIn("wrong_camera", draft["rejections"])
        self.assertIn("draft_guard", draft["rejections"])
        self.assertIn("missing_window", confirmed["rejections"])
        self.assertEqual(draft["cases"]["false_normal"]["actual"]["normal_false_alerts"], 1)

    def test_overlap_and_adjoining_episodes(self):
        events = [fall("control", 0), fall("other"), fall("control", 500, 1000)]
        result = controls(dict(format="windows-v1", clips=[clip("a", events)]))
        cases = result["groups"]["confirmed"]["cases"]
        self.assertEqual(cases["onset"]["actual"]["alert_s"], [0, 0, 0])
        self.assertEqual(cases["down"]["actual"]["alert_s"], [.05, .05, .05])
        self.assertEqual(cases["duplicate"]["actual"]["false_alerts"], 3)
        self.assertEqual(cases["wrong_person"]["actual"]["missed"], 3)
        self.assertEqual(cases["missing"]["actual"]["caught"], 0)
        self.assertIsNone(cases["missing"]["actual"]["mean_alert_s"])
        self.assertEqual(cases["last_valid"]["actual"]["caught"], 3)
        for key in ("early", "late"):
            self.assertEqual(cases[key]["actual"]["false_alerts"], 1)

    def test_no_development_evidence(self):
        with self.assertRaisesRegex(ValueError, "no development"):
            controls(dict(format="windows-v1", clips=[clip("test", [], split="held_out")]))

    def test_corrupted_aggregate_fails(self):
        def broken(*args, **kwargs):
            result = score(*args, **kwargs)
            for summary in result["scores"]:
                summary["missed"] += 1
            return result

        with patch("medical_layer.dataset.event_controls.score", side_effect=broken):
            with self.assertRaisesRegex(ValueError, "incorrect totals"):
                controls(dict(format="windows-v1", clips=[clip("a", [fall()])]))
