"""Person-box scoring on small, explicit matching and coverage cases."""

import unittest
from copy import deepcopy

from medical_layer.dataset.labels import digest
from medical_layer.dataset.score_people import score


class Boxes(unittest.TestCase):
    def setUp(self):
        clip = dict(id="a", camera="a", group="a", file="a.mov", source="fixture", terms="test",
                    sha256="a"*64, place="gym", lighting="day", view="high", events=[], kind="normal",
                    review="confirmed", split="development", duration_ms=5000, begin_ms=500, end_ms=4500)
        self.windows = dict(format="windows-v1", clips=[clip])
        self.p = dict(person="p1", box=[0, 0, 30, 20], posture="lying", partial=True)
        self.f = dict(clip="a", camera="a", sha256=clip["sha256"], split="development", pts=300,
                      time_base="1/600", index=12, review="confirmed", people=[self.p], ignore=[])
        self.labels = dict(format="people-v1", annotation_version="test", canvas=[100, 100], frames=[self.f])
        self.out = dict(clip="a", camera="a", pts=300, time_base="1/600", boxes=[self.p["box"]])
        self.run = dict(format="boxes-v1", canvas=[100, 100], model_version="fixture", frames=[self.out])

    def check(self, **kwargs):
        self.run["labels_sha256"] = digest(self.labels)
        return score(self.windows, self.labels, self.run, **kwargs)

    def test_boundary_and_unavailable_distance(self):
        self.out["boxes"] = [[10, 0, 40, 20]]
        row = self.check()["scores"][0]
        self.assertEqual(row["lying"]["found"], 1)
        self.assertEqual(row["partial"]["recall"], 1)
        self.assertIsNone(row["far"]["recall"])
        self.assertIsNone(row["standing"]["recall"])
        self.out["boxes"][0][0] += 1
        self.assertEqual(self.check()["scores"][0]["false"], 1)

    def test_no_predictions_and_no_people(self):
        self.out["boxes"] = []
        row = self.check()["scores"][0]
        self.assertEqual(row["recall"], 0)
        self.assertIsNone(row["precision"])
        self.f["people"] = []
        self.out["boxes"] = [self.p["box"]]
        row = self.check()["scores"][0]
        self.assertIsNone(row["recall"])
        self.assertEqual(row["precision"], 0)
        self.assertEqual(row["false_per_100_frames"], 100)

    def test_neighbour_can_use_only_shared_prediction(self):
        self.f["people"].append(dict(self.p, person="p2", box=[10, 0, 40, 20]))
        self.out["boxes"] = [[5, 0, 35, 20], [0, 0, 19, 20]]
        row = self.check()["frames"][0]
        self.assertEqual([p["prediction"] for p in row["people"]], [1, 0])
        self.out["boxes"].pop()
        self.assertEqual(self.check()["scores"][0]["found"], 1)

    def test_one_box_prefers_tighter_person_even_if_labelled_second(self):
        target = [5, 0, 35, 20]
        self.f["people"].append(dict(self.p, person="p2", posture="standing", box=target))
        self.out["boxes"] = [target]
        row = self.check()["scores"][0]
        self.assertEqual((row["lying"]["found"], row["standing"]["found"]), (0, 1))

    def test_ignore_never_hides_duplicate(self):
        other = [50, 30, 60, 60]
        self.f["ignore"] = [other, self.p["box"]]
        self.out["boxes"] += [self.p["box"], other]
        row = self.check()["scores"][0]
        self.assertEqual((row["found"], row["false"], row["ignored"], row["precision"]), (1, 1, 1, .5))

    def test_split_and_place(self):
        self.windows["clips"].append(dict(self.windows["clips"][0], id="b", camera="b", sha256="b"*64,
                                            file="b.mov", group="b", place="home", split="held_out"))
        self.labels["frames"].append(dict(self.f, clip="b", camera="b", sha256="b"*64, split="held_out",
                                          people=[dict(self.p, posture=None, far=True)]))
        self.run["frames"].append(dict(self.out, clip="b", camera="b", boxes=[]))
        rows = {(r["split"], r["place"]): r for r in self.check()["scores"]}
        self.assertEqual(rows["all", None]["recall"], .5)
        self.assertEqual(rows["development", "gym"]["recall"], 1)
        self.assertEqual(rows["held_out", "home"]["far"]["recall"], 0)
        self.assertIsNone(rows["held_out", None]["lying"]["recall"])

    def test_missing_duplicate_and_wrong_output(self):
        for frames in ([], [self.out, self.out], [dict(self.out, camera="b")], [dict(self.out, pts=301)],
                       [dict(self.out, time_base="1/60")], [dict(self.out, boxes=None)]):
            self.run["frames"] = frames
            with self.assertRaises(ValueError):
                self.check()

    def test_wrong_source_or_time(self):
        original = self.f.copy()
        for change in (dict(pts=299), dict(pts=2700), dict(time_base="1/0"), dict(split="held_out"),
                       dict(sha256="b"*64), dict(people=[self.p, self.p]), dict(camera="b")):
            self.labels["frames"] = [dict(original, **change)]
            with self.assertRaises(ValueError):
                self.check()
        self.labels["frames"] = [original, deepcopy(original)]
        with self.assertRaises(ValueError):
            self.check()

    def test_bad_geometry(self):
        for box in ([False, 0, 1, 1], [0, 0, 101, 1], [0, 4, 30, 4], [0, 0, float("nan"), 1], []):
            self.out["boxes"] = [box]
            with self.assertRaises(ValueError):
                self.check()

    def test_draft_frame_or_window_and_stale_run(self):
        for source in (self.f, self.windows["clips"][0]):
            source["review"] = "draft"
            with self.assertRaises(ValueError):
                self.check()
            self.assertEqual(len(self.check(allow_drafts=True)["drafts"]), 1)
            source["review"] = "confirmed"
        self.check()
        self.p["posture"] = "standing"
        with self.assertRaisesRegex(ValueError, "different frame labels"):
            score(self.windows, self.labels, self.run)
