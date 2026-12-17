"""Frozen synthetic checks on the development labels. No media or predictions required."""

import json
from pathlib import Path
import unittest

from medical_layer.dataset.labels import digest
from medical_layer.dataset.people_controls import controls

BENCH = Path(__file__).resolve().parents[2]/"datasets"/"medical_layer"/"benchmark"


@unittest.skipUnless(all((BENCH/f).is_file() for f in ("labels.json", "people.json")),
                     "benchmark annotations absent")
class PeopleControls(unittest.TestCase):
    def setUp(self):
        self.windows = json.loads((BENCH/"labels.json").read_text())
        self.people = json.loads((BENCH/"people.json").read_text())

    def test_synthetic_observations_are_separate_from_real_scores(self):
        before = digest(self.windows), digest(self.people)
        result = controls(self.windows, self.people)
        self.assertEqual(before, (digest(self.windows), digest(self.people)))
        self.assertEqual(before, (result["windows_sha256"], result["labels_sha256"]))
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        self.assertTrue(result["synthetic"])
        self.assertEqual(result["drafts"], 8)
        self.assertTrue(result["default_drafts_rejected"])
        checks = result["checks"]
        self.assertEqual(len({s["run_sha256"] for s in checks.values()}), 6)
        ref = checks["identity"]
        self.assertEqual((ref["frames"], ref["total"], ref["found"], ref["false"]), (8, 32, 32, 0))
        self.assertEqual((ref["labelled"], ref["supplied"], ref["mean_error_px"]), (40, 40, 0))
        self.assertEqual((ref["lying"]["found"], ref["far"]["recall"]), (3, None))
        missed = checks["misses"]
        self.assertEqual((missed["found"], missed["missing"], missed["precision"]), (0, 40, None))
        false = checks["false_positives"]
        self.assertEqual((false["found"], false["false"], false["precision"]), (32, 1, 32/33))
        shifted = checks["shifted_joints"]
        self.assertEqual((shifted["supplied"], shifted["mean_error_px"]), (40, 1))
        missing = checks["missing_joints"]
        self.assertEqual((missing["found"], missing["missing"], missing["mean_error_px"]), (32, 40, None))
        swap = checks["id_swap"]
        self.assertEqual((ref["sample_id_changes"], swap["sample_id_changes"]), (0, 2))
        self.assertEqual((swap["comparable_pairs"], swap["consecutive_comparable_pairs"]), (23, 0))
        self.assertIsNone(swap["changes_per_minute"])

    def test_one_sample_is_not_swap_evidence(self):
        self.people["frames"] = self.people["frames"][:1]
        checks = controls(self.windows, self.people)["checks"]
        self.assertIsNone(checks["id_swap"])
        self.assertEqual(checks["identity"]["comparable_pairs"], 0)

    def test_rejects_wrong_camera(self):
        self.people["frames"][0]["camera"] = "different"
        with self.assertRaisesRegex(ValueError, "mismatched camera"):
            controls(self.windows, self.people)
