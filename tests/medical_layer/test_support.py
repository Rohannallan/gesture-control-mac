"""Camera-local ground support and blinded review integrity."""

import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from medical_layer import config
from medical_layer.dataset.auto_view import AutoView
from medical_layer.dataset.point_review import CHOICES, LEGACY, score
from medical_layer.dataset.room_scan import confirmed
from medical_layer.dataset.scene_layers import INTERVAL
from medical_layer.dataset.site_replay import local_file
from medical_layer.dataset.support_study import classify, observations
from medical_layer.dataset.surface import SIZE, features, proposal, supported
from medical_layer.dataset.temporal_surface import GroundWatch


class ComponentSupport(unittest.TestCase):
    def test_connected_contact_with_resampling_margin(self):
        mask = np.zeros(SIZE[::-1], np.uint8)
        mask[64:165, :120] = 255  # wide but detached
        mask[110:, 150:170] = 255  # upright edge
        mask[110:-3, 195:305] = 255  # blurred bottom edge
        mask[130:140, 215:260] = 0
        result = supported(mask)
        self.assertFalse(result[:, :195].any())
        np.testing.assert_array_equal(result[:, 195:], mask[:, 195:])
        self.assertFalse(supported(mask*0).any())
        with self.assertRaises(ValueError):
            supported(mask.T)

    def test_diagonal_contact_is_not_a_bridge(self):
        mask = np.zeros(SIZE[::-1], np.uint8)
        mask[110:160, 120:180] = mask[160:, 180:230] = 255
        result = supported(mask)
        self.assertFalse(result[:160].any())
        self.assertTrue(result[170, 200])

    def test_broad_wall_can_still_pass(self):
        mask = np.zeros(SIZE[::-1], np.uint8)
        mask[80:, 40:280] = 255
        np.testing.assert_array_equal(supported(mask), mask)

    def test_shared_colour_features_match_separate_calls(self):
        image = np.full((180, 320, 3), 120, np.uint8)
        image[:100] = np.random.default_rng(122).integers(0, 255, (100, 320, 3), np.uint8)
        veto = np.zeros(image.shape[:2], np.uint8)
        veto[130:149, 156:180] = 255
        prepared = features(image, config.SURFACE_REPEATED.step)
        for limits, local in ((config.SURFACE_REPEATED, False), (config.SURFACE_COMPLEMENT, True)):
            expected = proposal(image, veto, limits=limits, local=local)
            actual = proposal(image, veto, limits=limits, local=local, prepared=prepared)
            self.assertTrue(actual.any())
            self.assertFalse(actual[veto != 0].any())
            np.testing.assert_array_equal(expected, actual)

    def test_each_look_needs_contact_and_reset_preserves_mode(self):
        image = np.random.default_rng(27).integers(0, 255, (180, 320, 3), np.uint8)
        watch = GroundWatch("A", complementary=True, check_support=True)
        valid = np.zeros(image.shape[:2], np.uint8)
        valid[100:, 50:200] = 255
        detached = valid.copy()
        detached[155:] = 0
        votes = [m.copy() for v in [valid, detached, valid, valid, valid] for m in (v, v*0)]
        with patch("medical_layer.dataset.temporal_surface.proposal", side_effect=votes):
            for tick in range(8):
                row, mask = watch.update("A", "room", tick*INTERVAL, image)
                if tick in (5, 6):
                    self.assertFalse(mask.any())
        self.assertTrue(mask[135, 145])
        self.assertIn("supported", row["version"])
        view = AutoView("A", "room", check_support=True)
        view.reset()
        self.assertTrue(view.ground.check_support)
        self.assertFalse(AutoView("B", "room").ground.check_support)


class Review(unittest.TestCase):
    def test_wall_is_explicit_only_in_new_review(self):
        point = dict(camera="A", id="x")
        for version, choices in (("point-review-01", LEGACY), ("point-review-02", CHOICES)):
            meta = dict(version=version, take="room", origin_ns=0, evidence_sha256="abc",
                        choices=list(choices))
            key = dict(meta, points=[point], groups={"x": "added"})
            response = dict(meta, answers=[dict(point=point, choice="Other")])
            self.assertEqual(score(key, response)["A"]["added"]["Other"], 1)
            response["answers"][0]["choice"] = "Wall"
            if choices == LEGACY:
                with self.assertRaises(ValueError):
                    score(key, response)
            else:
                self.assertEqual(score(key, response)["A"]["added"]["Wall"], 1)
                with self.assertRaises(ValueError):
                    score(key, dict(response, choices=list(LEGACY)))

    def test_unscored_and_exact_time_join(self):
        for proposed in (0, 4):
            self.assertEqual(classify(None, proposed), "pending")
            self.assertEqual(classify("Unclear", proposed), "unclear")
        sample = dict(frame=5, time_ns=500, epoch=2)
        stream = dict(camera="A", samples=[sample])
        point = dict(sample, camera="A", id="x", cell=[2, 1])
        key = dict(groups={"x": "base"})
        response = dict(answers=[dict(point=point, choice="Other")])
        masks = np.zeros((1, 2, 3), np.uint8)
        masks[0, 1, 2] = 8 | 2
        result, = observations(key, response, stream, masks)
        self.assertEqual((result["prior"], result["trial"]), ("false_floor", "withheld"))
        self.assertEqual(observations(key, response, dict(stream, camera="B"), masks), [])
        for k in sample:
            point[k] += 1
            with self.assertRaises(ValueError):
                observations(key, response, stream, masks)
            point[k] -= 1


ROOT = Path(__file__).resolve().parents[2]
TAKE = "room-20261214-170417-524865"
DATA = ROOT/"datasets"/"medical_layer"/"surroundings"/"inbox"/TAKE
RUN = ROOT/"runs"/"medical_layer"/"phase0"/TAKE


@unittest.skipUnless(DATA.is_dir() and (RUN/"visibility/point-key.json").is_file(),
                     "private development recording absent")
class RecordedSupport(unittest.TestCase):
    def test_eight_proposed_points_on_original_frames(self):
        cameras, times = confirmed(DATA, RUN/"confirmed/camera-map.json")
        key = json.loads((RUN/"visibility/point-key.json").read_text())
        checked = 0
        for camera, ts in zip(cameras, times):
            name = camera["label"]
            cap = cv2.VideoCapture(str(local_file(DATA, camera["video"])))
            last = -1
            try:
                for p in sorted(key["points"], key=lambda point: point["frame"]):
                    if p["camera"] != name or key["groups"][p["id"]] == "nearby":
                        continue
                    self.assertEqual(ts[p["frame"]], key["origin_ns"]+p["time_ns"])
                    for _ in range(p["frame"]-last):
                        self.assertTrue(cap.grab())
                    last = p["frame"]
                    ok, image = cap.retrieve()
                    self.assertTrue(ok)
                    small = cv2.resize(image, SIZE, interpolation=cv2.INTER_AREA)
                    mask = proposal(small, limits=config.SURFACE_REPEATED)
                    mask |= proposal(small, limits=config.SURFACE_COMPLEMENT, local=True)
                    x, y = p["cell"]
                    self.assertTrue(mask[y, x])
                    self.assertEqual(bool(supported(mask)[y, x]), name == "kreo")
                    checked += 1
            finally:
                cap.release()
        self.assertEqual(checked, 8)
