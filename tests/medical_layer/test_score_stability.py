"""Regression fixtures for observation association and comparable camera time."""

from itertools import permutations, product
import unittest

from medical_layer.dataset import points, score_people, tracks


class StableAssignment(unittest.TestCase):
    def setUp(self):
        self.labels = [dict(person=name, box=[x, 0, x+30, 20], posture="standing", partial=False,
                            points=dict(dict.fromkeys(points.JOINTS), nose=[x+10, 5]))
                       for name, x in (("left", 10), ("right", 17))]
        self.detections = [dict(box=[x, 0, x+30, 20], track=track, points=label["points"])
                           for x, track, label in zip((8, 12), ("t2", "t1"), self.labels)]

    def row(self, index, detections, labels=None):
        frame = dict(clip="a", camera="cam", pts=index, time_base="1/10", index=index,
                     people=self.labels if labels is None else labels, ignore=[])
        return score_people.observations_for(frame, dict(detections=list(detections)), [100, 100])

    def summary(self, rows):
        tracks.transitions(rows, {"a": {"events": []}})
        return score_people.summarize(rows, observations=True)

    def test_global_overlap_stabilizes_ids_and_joint_errors(self):
        for labels in permutations(self.labels):
            for predictions in permutations(self.detections):
                rows = [self.row(0, self.detections), self.row(1, predictions, labels)]
                result = self.summary(rows)
                self.assertEqual(result["tracking"]["sample_id_changes"], 0)
                self.assertEqual(result["tracking"]["mean_center_jitter_px"], 0)
                self.assertEqual(result["points"]["all"]["mean_error_px"], 0)
                self.assertAlmostEqual(sum(p["iou"] for p in rows[1]["people"]), .875+25/35)
                for p in rows[1]["people"]:
                    self.assertEqual(predictions[p["prediction"]]["track"], p["track"])

    def test_indistinguishable_geometry_has_repeatable_ties(self):
        detections = [dict(d, box=[12, 0, 42, 20]) for d in self.detections]
        rows = [self.row(0, detections), self.row(1, detections[::-1], self.labels[::-1])]
        self.assertEqual(self.summary(rows)["tracking"]["sample_id_changes"], 0)
        no_tracks = [dict(d, track=None) for d in detections]
        first = self.row(0, no_tracks)
        second = self.row(0, no_tracks[::-1])
        self.assertEqual([p["errors_px"] for p in first["people"]],
                         [p["errors_px"] for p in second["people"]])

    def test_cardinality_then_overlap_matches_exhaustive_optimum(self):
        # Covers unbalanced graphs, tied costs, absent edges and alternate paths.
        for values in product((0, .5, 1.), repeat=6):
            for width in (2, 3):
                weights = [dict(enumerate(values[i:i+width])) for i in range(0, 6, width)]
                choices = [[j for j, score in row.items() if score] for row in weights]
                actual = score_people.match(choices, overlaps=weights)
                self.assertEqual(len(actual), len(set(actual.values())))
                optimum = max((len(cols), sum(weights[i][j] for i, j in enumerate(p) if j is not None))
                              for p in product(*[row+[None] for row in choices])
                              if len(cols := [j for j in p if j is not None]) == len(set(cols)))
                self.assertEqual((len(actual), sum(weights[i][j] for i, j in actual.items())), optimum)
        self.assertEqual(score_people.match([[0, 1], [0]]), {0: 1, 1: 0})

    def test_missing_pairs_do_not_dilute_comparable_rate(self):
        swapped = [dict(d, track=other["track"])
                   for d, other in zip(self.detections, self.detections[::-1])]
        rows = [self.row(0, self.detections), self.row(1, swapped), self.row(2, [])]
        summary = self.summary(rows)["tracking"]
        self.assertEqual(summary["consecutive_comparable_pairs"], 2)
        self.assertAlmostEqual(summary["consecutive_seconds"], .2)
        self.assertAlmostEqual(summary["comparable_seconds"], .1)
        self.assertAlmostEqual(summary["changes_per_minute"], 600)
        self.assertAlmostEqual(summary["changes_per_comparable_minute"], 1200)

    def test_no_comparable_interval_and_sparse_pairs(self):
        rows = [self.row(0, self.detections), self.row(2, self.detections), self.row(3, [])]
        summary = self.summary(rows)["tracking"]
        self.assertEqual(summary["comparable_seconds"], 0)
        self.assertIsNone(summary["changes_per_comparable_minute"])
        self.assertIsNone(summary["changes_per_minute"])
