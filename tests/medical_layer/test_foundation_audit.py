"""Draft or stale labels must never advance a confirmed benchmark target."""

import unittest

from medical_layer.dataset.candidates import schedule
from medical_layer.dataset.foundation_audit import count
from medical_layer.dataset.labels import digest
from medical_layer.dataset.points import JOINTS


class FoundationAudit(unittest.TestCase):
    def setUp(self):
        self.clip = dict(id="shot", file="take.mov", sha256="a"*64, group="site", camera="west",
                         source="fixture", terms="test", place="gym", lighting="bright", view="high",
                         split="held_out", review="draft", kind="normal", events=[],
                         duration_ms=6000, begin_ms=0, end_ms=2000)
        self.windows = dict(format="windows-v1", clips=[self.clip])
        frame = dict(clip="shot", index=1, camera="west", sha256="a"*64, split="held_out",
                     pts=10, time_base="1/25", review="confirmed")
        person = dict(person="p", posture=None, partial=True, box=[0,0,3,3],
                      points=dict.fromkeys(JOINTS))
        person["points"]["nose"] = [1, 1]
        self.people = dict(format="people-v1", annotation_version="first", canvas=[4,4],
                           frames=[dict(frame, people=[person], ignore=[])])
        region = dict(category="floor", polygon=[[1,1],[2,1],[2,2],[1,2]])
        self.labels = dict(format="categories-v1", annotation_version="first", canvas=[4,4],
                           source_labels_sha256=digest(self.people), categories=["floor"],
                           frames=[dict(frame, regions=[region])])

    def test_parent_draft_and_queue_cannot_count_as_confirmed(self):
        queue = schedule(self.windows, length_ms=2000, gap_ms=0)
        report = count(self.windows, self.people, [self.labels], queue)
        self.assertEqual(report["unreviewed_queue"], {"windows": 2, "ms": 4000})
        self.assertEqual(report["minimum_count_gaps"]["normal_ms"], 72_000_000)
        self.assertEqual(report["by_place"][0]["split"], "held_out")
        self.assertEqual(report["by_review"]["confirmed"]["people_frames"], 0)
        draft = report["by_review"]["draft"]
        self.assertEqual((draft["normal_ms"], draft["marked_pixels"]), (2000, 4))
        self.assertEqual((draft["unknown_postures"], draft["visible_joints"]), (1, 1))
        self.assertEqual(draft["unmarked_pixels"], 12)
        self.assertEqual((draft["unknown_camera_height"], draft["unknown_people_count"]), (1,1))
        self.clip["review"] = "confirmed"
        with self.assertRaisesRegex(ValueError, "queue"):
            count(self.windows, self.people, [self.labels], queue)

    def test_both_lineages_and_parent_review(self):
        self.clip["review"] = "confirmed"
        self.people["frames"][0]["review"] = "draft"
        self.labels["source_labels_sha256"] = digest(self.people)
        report = count(self.windows, self.people, [self.labels])
        self.assertEqual(report["by_review"]["draft"]["category_frames"], 1)
        self.labels["source_labels_sha256"] = digest(self.windows)
        report = count(self.windows, self.people, [self.labels])
        self.assertEqual(report["by_review"]["confirmed"]["category_frames"], 1)

    def test_bad_links_and_duplicate_categories(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            count(self.windows, self.people, [self.labels, self.labels])
        self.labels["frames"][0]["index"] = 99
        with self.assertRaisesRegex(ValueError, "parent frame"):
            count(self.windows, self.people, [self.labels])
        self.labels["source_labels_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "parent"):
            count(self.windows, self.people, [self.labels])

    def test_one_window_can_contain_multiple_events(self):
        events = [dict(person=p, kind=k, onset_ms=100, down_ms=300, until_ms=1000)
                  for p, k in (("a","fall"),("b","incident"))]
        self.clip.update(review="confirmed", kind="event", events=events)
        report = count(self.windows, self.people, [])
        row = report["by_review"]["confirmed"]
        self.assertEqual((row["events"], row["falls"], row["event_windows"]), (2,1,1))
        self.assertEqual(report["minimum_count_gaps"]["events"], 28)
