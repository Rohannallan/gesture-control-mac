"""Automatic first checks, delayed approvals and fixed reference renewal."""
import unittest

import numpy as np

from medical_layer import config
from medical_layer.dataset.floor import FloorPlan
from medical_layer.dataset.renewal import SurveyReference, suggest_points
from medical_layer.dataset.site import GRID, VERSION
from medical_layer.dataset.setup_scan import candidates, setup_status
from medical_layer.dataset.view_watch import ViewWatch

STEP = 100_000_000


def observation(camera, i, epoch=1, start=0):
    return dict(camera=camera, epoch=epoch, baseline_ns=start, time_ns=i*STEP,
                frame=i, tick_ns=i*STEP, version=VERSION, state="observing",
                tiles=dict(recheck=[], uncovered=[], returning=[]))


def view(name):
    def row(x, y):
        return [x, y, 60 + 100*x, 40 + 80*y]
    return dict(camera=name, size=[640, 360], epoch=1, baseline_ns=0, review="confirmed",
                complete=True, fit=[row(0, 0), row(5, 0), row(5, 3), row(0, 3)],
                check=[row(1, 1), row(4, 1), row(2, 2)])


class Installation(unittest.TestCase):
    def setUp(self):
        self.report = dict(take="unit", grid=GRID, version=VERSION, clock="shared_recorder_monotonic",
                           duration_ns=15*STEP, sizes={k: [640, 360] for k in "AB"},
                           streams={k: [observation(k, i) for i in range(16)] for k in "AB"})
        self.plan = dict(take="unit", floor="test", grid=[10, 6], cell_m=.5, views=[view("A")])

    def test_automatic_first_for_each_camera(self):
        self.report["streams"]["B"][0]["tiles"]["returning"] = [3]
        result = setup_status(self.report, self.plan)
        self.assertEqual(result["geometry"], "partial")
        self.assertEqual(result["cameras"]["A"]["next"], "ready")
        self.assertEqual(result["cameras"]["B"]["next"], "guided_floor_check")
        self.assertEqual(result["joint"]["A"]["tick_ns"], 11*STEP)

    def test_dropout_preserves_sibling(self):
        self.report["streams"]["B"] = []
        result = setup_status(self.report, self.plan)
        self.assertIsNone(result["joint"])
        self.assertEqual(result["cameras"]["B"]["next"], "feed_unavailable")
        self.assertEqual(result["cameras"]["A"]["next"], "ready")

    def test_busy_gap_and_epoch_do_not_prompt(self):
        rows = self.report["streams"]["B"]
        rows[-1]["tiles"]["recheck"] = list(range(48))
        result = setup_status(self.report)
        self.assertEqual(result["cameras"]["B"]["next"], "wait_for_stable_view")
        self.assertIsNotNone(result["cameras"]["B"]["best"])
        self.assertFalse(list(candidates("B", rows[:5]+rows[8:])))
        rows[7]["epoch"] = 2
        self.assertFalse(list(candidates("B", rows)))
        with self.assertRaises(ValueError):
            list(candidates("B", rows[::-1]))

    def test_removal_is_different_from_loss(self):
        self.plan["membership"] = {"B": [5*STEP, 12*STEP]}
        model = FloorPlan(self.report, self.plan)
        self.assertNotIn("B", model.snapshot(4*STEP)["sources"])
        self.assertEqual(model.snapshot(5*STEP)["sources"]["B"]["status"], "unverified")
        self.assertNotIn("B", model.snapshot(12*STEP)["sources"])
        self.assertEqual(setup_status(self.report, self.plan)["geometry"], "ready")
        self.plan["membership"]["A"] = [0, 12*STEP]
        self.assertEqual(set(FloorPlan(self.report, self.plan).snapshot(13*STEP)["states"]), {"unknown"})

    def test_late_confirmation_never_backdates(self):
        self.plan["views"][0].update(valid_from_ns=6*STEP, valid_until_ns=12*STEP)
        history = FloorPlan(self.report, self.plan)
        for i, status in [(5, "unverified"), (6, "sampled"), (12, "unverified")]:
            self.assertEqual(history.snapshot(i*STEP)["sources"]["A"]["status"], status)

    def test_exclude_removed_camera_from_joint_selection(self):
        self.plan["membership"] = {"B": [0, 8*STEP]}
        result = setup_status(self.report, self.plan)
        self.assertEqual(list(result["joint"]), ["A"])
        self.assertEqual(result["cameras"]["B"]["next"], "not_installed")
        self.report["duration_ns"] = 5*STEP
        with self.assertRaises(ValueError):
            setup_status(self.report)

    def test_invalid_intervals(self):
        self.plan["membership"] = {"A": [10, 1]}
        with self.assertRaises(ValueError):
            FloorPlan(self.report, self.plan)
        self.plan["membership"] = {"A": [10, 11]}
        with self.assertRaises(ValueError):
            FloorPlan(self.report, self.plan)


class Renewal(unittest.TestCase):
    def setUp(self):
        self.image = np.random.default_rng(12).integers(20, 230, (360, 640, 3), dtype=np.uint8)

    def start(self):
        return SurveyReference(view("A"), observation("A", 0), self.image)

    def expired(self, n):
        i = (n-1)*config.MAX_REFERENCE_US*1000//STEP
        return dict(observation("A", i, n, i*STEP), state="checking", reason="reference_expired")

    def test_never_chain_a_small_shift(self):
        survey = self.start()
        result = survey.refresh(self.expired(2), np.roll(self.image, 1, axis=1))
        self.assertEqual(result["view"]["original_ns"], 0)
        result = survey.refresh(self.expired(3), np.roll(self.image, 2, axis=1))
        self.assertIsNone(result["view"])
        self.assertIsNone(survey.refresh(self.expired(4), self.image)["view"])

    def test_covered_and_reconnected(self):
        altered = self.image.copy()
        altered[108:134, 148:179] = 0
        self.assertIsNone(self.start().refresh(self.expired(2), altered)["view"])
        self.assertIsNone(self.start().refresh(dict(self.expired(2), reason="reconnect"), self.image)["view"])
        self.assertIsNone(self.start().refresh(self.expired(3), self.image)["view"])

    def test_draft_only_and_weak_texture(self):
        outline = [[30, 30], [610, 30], [610, 330], [30, 330]]
        draft = suggest_points(self.image, outline)
        self.assertEqual(draft["review"], "draft")
        self.assertEqual(len(draft["check"]), config.FLOOR_CHECKS)
        self.assertIsNone(suggest_points(np.zeros_like(self.image), outline))
        with self.assertRaises(ValueError):
            suggest_points(self.image, [[-2, 0], [100, 30], [150, 150]])

    def test_independent_view_check(self):
        watch = ViewWatch(self.image)
        self.assertEqual(watch.compare(self.image)["state"], "consistent")
        self.assertEqual(watch.compare(np.roll(self.image, 26, axis=1))["state"], "changed")
        self.assertEqual(watch.compare(np.zeros_like(self.image))["state"], "uncertain")
        self.assertEqual(watch.compare(self.image[::2])["state"], "resolution_changed")
