"""Review candidates stay separate from labels and respect recording boundaries."""

import unittest
from copy import deepcopy

from medical_layer.dataset.candidates import schedule
from medical_layer.dataset.labels import digest, validate


class Candidates(unittest.TestCase):
    def setUp(self):
        self.clip = dict(id="a", file="one.mov", sha256="a"*64, group="group", camera="cam",
                         source="synthetic", terms="test", place="gym", lighting="day", view="high",
                         review="draft", split="held_out", kind="normal", events=[],
                         duration_ms=5000, begin_ms=1100, end_ms=1900)
        self.labels = dict(format="windows-v1", clips=[self.clip])

    def test_gap_and_split(self):
        original = deepcopy(self.labels)
        data = schedule(self.labels, length_ms=1000, gap_ms=100)
        self.assertEqual(data["labels_sha256"], digest(original))
        self.assertEqual(original, self.labels)
        rows = data["candidates"]
        self.assertEqual([(r["begin_ms"], r["end_ms"]) for r in rows],
                         [(0, 1000), (2000, 3000), (3100, 4100)])
        self.assertTrue(all(r["split"] == "held_out" and "kind" not in r and "events" not in r
                            for r in rows))
        with self.assertRaises(ValueError):
            validate(data)

    def test_hash_aliases_and_boundary(self):
        self.labels["clips"].append(dict(self.clip, id="b", file="two.mov", begin_ms=2700, end_ms=3900))
        data = schedule(self.labels, length_ms=1000, gap_ms=100)
        self.labels["clips"].reverse()
        self.assertEqual(data["candidates"], schedule(self.labels, length_ms=1000,
                                                     gap_ms=100)["candidates"])
        self.assertEqual([r["begin_ms"] for r in data["candidates"]], [0, 4000])
        self.labels["clips"][0]["duration_ms"] += 10
        with self.assertRaisesRegex(ValueError, "durations"):
            schedule(self.labels, length_ms=1000, gap_ms=100)

    def test_whole_recording_excluded_if_any_event(self):
        event = dict(person="p", kind="fall", onset_ms=2100, down_ms=2200, until_ms=2300)
        self.labels["clips"].append(dict(self.clip, id="b", kind="event", events=[event],
                                         begin_ms=2000, end_ms=3000))
        self.assertEqual(schedule(self.labels, length_ms=100, gap_ms=0)["candidates"], [])

    def test_bad_times_and_short_recordings(self):
        for length, gap in ((0, 1), (-1, 0), (True, 0), (1, -1), (1, 0.5)):
            with self.assertRaises(ValueError):
                schedule(self.labels, length_ms=length, gap_ms=gap)
        self.assertEqual(schedule(self.labels, length_ms=4000, gap_ms=0)["candidates"], [])
