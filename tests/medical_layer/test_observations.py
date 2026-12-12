"""Joint locations, availability, tracking and motion on matched people."""

import unittest
from copy import deepcopy

from medical_layer.dataset.labels import digest
from medical_layer.dataset.points import JOINTS
from medical_layer.dataset.score_people import score


class Observations(unittest.TestCase):
    def setUp(self):
        clip = dict(id="a", camera="cam", group="a", file="a.mov", source="fixture", terms="test",
                    sha256="a"*64, place="gym", lighting="day", view="high", kind="event",
                    review="confirmed", split="development", duration_ms=5000, begin_ms=500, end_ms=4500,
                    events=[dict(person="p1", kind="fall", onset_ms=1000, down_ms=1010, until_ms=1100)])
        self.windows = dict(format="windows-v1", clips=[clip])
        point = dict(dict.fromkeys(JOINTS), left_ankle=[10, 10])
        person = dict(person="p1", box=[0, 0, 30, 20], posture="lying", partial=True,
                      points=point, on_floor=True)
        self.labels = dict(format="people-v1", annotation_version="test", canvas=[100, 100], frames=[])
        self.run = dict(format="observations-v1", canvas=[100, 100], model_version="fixture", frames=[])
        for index in range(3):
            key = dict(clip="a", camera="cam", time_base="1/1000", pts=900+100*index)
            self.labels["frames"].append(dict(key, sha256=clip["sha256"], split="development",
                                              index=index, review="confirmed", people=[deepcopy(person)], ignore=[]))
            detection = dict(track="t1", box=person["box"][:], points=deepcopy(point))
            self.run["frames"].append(dict(key, detections=[detection]))
        self.frames = self.run["frames"]
        self.mid = self.frames[1]["detections"][0]

    def check(self):
        self.run["labels_sha256"] = digest(self.labels)
        return score(self.windows, self.labels, self.run)["scores"][0]

    def test_coverage_and_error_are_independent(self):
        self.mid["points"]["left_ankle"] = [16, 18]
        self.frames[2]["detections"] = []
        floor = self.check()["points"]["on_floor"]
        self.assertEqual((floor["labelled"], floor["supplied"], floor["mean_error_px"]), (3, 2, 5))
        self.assertAlmostEqual(floor["mean_error_fraction"], 5/30)
        self.assertEqual(floor["coverage"], 2/3)

    def test_unlabelled_is_neither_a_hit_nor_a_miss(self):
        for frame in self.labels["frames"]:
            p = frame["people"][0]
            p["points"]["left_ankle"] = None
            p.pop("on_floor")
        result = self.check()["points"]
        self.assertEqual((result["floor_unknown"], result["on_floor"]["person_frames"]), (3, 0))
        self.assertEqual(result["lying"]["unverified"], 3)
        self.assertEqual(result["lying"]["without_reference"], 3)
        self.assertIsNone(result["lying"]["coverage"])
        self.assertIsNone(result["lying"]["mean_error_px"])

    def test_unavailable_points_and_tracks(self):
        for row in self.frames:
            row["detections"][0].update(track=None, points=dict.fromkeys(JOINTS))
        result = self.check()
        self.assertEqual(result["tracking"]["untracked"], 3)
        self.assertIsNone(result["tracking"]["changes_per_minute"])
        self.assertEqual(result["points"]["all"]["coverage"], 0)
        self.assertIsNone(result["points"]["all"]["mean_error_px"])

    def test_invalid_joint_inputs(self):
        for bad in ([True, 5], [10, 100], [float("nan"), 0], [0]):
            self.mid["points"]["left_ankle"] = bad
            with self.assertRaisesRegex(ValueError, "left_ankle"):
                self.check()
        self.mid["points"].pop("left_ankle")
        with self.assertRaisesRegex(ValueError, "17 named"):
            self.check()

    def test_duplicate_id_even_for_unmatched_detection(self):
        self.frames[1]["detections"].append(deepcopy(self.mid))
        with self.assertRaisesRegex(ValueError, "duplicate track"):
            self.check()

    def test_id_changes_use_presentation_order_and_event_bounds(self):
        self.mid["track"] = "new"
        self.frames.reverse()
        s = self.check()["tracking"]
        self.assertEqual((s["event_id_changes"], s["sample_id_changes"]), (1, 2))
        self.assertAlmostEqual(s["changes_per_minute"], 600)
        self.assertIsNone(s["mean_center_jitter_px"])

    def test_sparse_pairs_excluded_from_continuous_rates(self):
        self.mid["track"] = "other"
        for f in self.labels["frames"]:
            f["index"] *= 10
        s = self.check()["tracking"]
        self.assertEqual(s["sample_id_changes"], 2)
        self.assertIsNone(s["changes_per_minute"])
        self.assertEqual(s["jitter_pairs"], 0)

    def test_missing_detection_breaks_continuity(self):
        self.frames[1]["detections"] = []
        self.frames[2]["detections"][0]["track"] = "other"
        s = self.check()["tracking"]
        self.assertEqual((s["sample_pairs"], s["comparable_pairs"], s["untracked"]), (2, 0, 1))
        self.assertIsNone(s["changes_per_minute"])

    def test_motion_subtracted_before_center_jitter(self):
        self.mid["box"] = [3, 4, 33, 24]
        self.assertEqual(self.check()["tracking"]["mean_center_jitter_px"], 5)
        self.labels["frames"][1]["people"][0]["box"] = self.mid["box"]
        self.assertEqual(self.check()["tracking"]["mean_center_jitter_px"], 0)

    def test_tracks_reset_between_shots(self):
        self.windows["clips"].append(dict(self.windows["clips"][0], id="b", camera="other", sha256="b"*64,
                                            file="b.mov", group="b", split="held_out", place="court"))
        self.labels["frames"][-1].update(clip="b", camera="other", sha256="b"*64, split="held_out")
        self.frames[-1].update(clip="b", camera="other")
        self.frames[-1]["detections"][0]["track"] = "different"
        s = self.check()["tracking"]
        self.assertEqual((s["sample_pairs"], s["sample_id_changes"]), (1, 0))

    def test_labelled_occlusion_is_separate_from_identity_changes_in_view(self):
        frame = self.labels["frames"][1]
        frame.update(people=[], hidden=["p1"])
        self.frames[1]["detections"] = []
        self.frames[2]["detections"][0]["track"] = "replacement"
        result = self.check()
        tracking = result["tracking"]
        self.assertEqual((result["total"], result["found"], tracking["sample_id_changes"]), (2, 2, 0))
        self.assertEqual(tracking["after_occlusion"]["changed"], 1)
        self.assertEqual(tracking["after_occlusion"]["retention"], 0)
        self.frames[2]["detections"] = []
        self.assertEqual(self.check()["tracking"]["after_occlusion"]["missing"], 1)
        self.labels["frames"][0]["hidden"] = ["p1"]
        with self.assertRaisesRegex(ValueError, "simultaneously visible"):
            self.check()
