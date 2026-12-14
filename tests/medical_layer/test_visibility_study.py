"""Visibility evidence cannot be accumulated across unrelated observations."""

import unittest
from unittest.mock import patch

import numpy as np

from medical_layer import config
from medical_layer.dataset.appearance_history import AppearanceHistory, PERSISTING, RETURNED
from medical_layer.dataset.epipolar import line_error, screen
from medical_layer.dataset.scene_layers import DIFFERENT, GROUND, INTERVAL, QUIET, RECENT, UNKNOWN
from medical_layer.dataset.surface import proposal
from medical_layer.dataset.temporal_surface import GroundWatch


class History(unittest.TestCase):
    def setUp(self):
        self.watch = AppearanceHistory("A")
        self.tick = -1

    def look(self, value, *, step=1, epoch=1, camera="A", state="observing", view="consistent"):
        self.tick += step
        row = dict(camera=camera, time_ns=self.tick*INTERVAL, epoch=epoch, state=state)
        check = dict(state=view) if view else None
        return self.watch.update(self.tick, np.full((1, 1), value, np.uint8), row, check).item()

    def test_one_return_after_confirmed_matches_on_both_sides(self):
        for v in (GROUND, QUIET, QUIET, RECENT, RECENT, UNKNOWN, GROUND, QUIET):
            self.assertEqual(self.look(v), 0)
        self.assertEqual(self.look(QUIET), RETURNED)
        self.assertEqual(self.look(QUIET), 0)

    def test_unknown_never_starts_return(self):
        for v in [QUIET]*3+[UNKNOWN]*3+[QUIET]*3:
            self.assertEqual(self.look(v), 0)

    def test_no_return_across_gap_view_change_or_uncertain_camera(self):
        for change in [dict(step=2), dict(epoch=2), dict(state="aligned"),
                       dict(state="checking"), dict(view="uncertain")]:
            for v in [QUIET]*3+[RECENT]:
                self.look(v)
            self.look(UNKNOWN, **change)
            for _ in range(3):
                self.assertEqual(self.look(QUIET), 0)

    def test_persistence_uses_duration_and_breaks_on_missing(self):
        for _ in range(config.ROOM_HZ):
            self.assertEqual(self.look(DIFFERENT), 0)
        self.assertEqual(self.look(DIFFERENT), PERSISTING)
        self.assertEqual(self.look(UNKNOWN), 0)
        self.assertEqual(self.look(DIFFERENT), 0)

    def test_wrong_camera_or_repetition(self):
        self.look(QUIET)
        with self.assertRaises(ValueError):
            self.look(QUIET, step=0)
        with self.assertRaises(ValueError):
            self.look(QUIET, camera="B")

    def test_expired_anchor_forgets_earlier_difference(self):
        self.look(DIFFERENT)
        for _ in range(2*config.ROOM_HZ):
            output = self.look(DIFFERENT, view=None)
        self.assertEqual(output, 0)
        self.assertEqual(self.look(DIFFERENT), 0)


class Complement(unittest.TestCase):
    def test_local_colours_and_excluded_patch(self):
        image = np.zeros((180, 320, 3), np.uint8)
        image[:102] = 210
        image[102:] = 40
        image[102:, 128:192] = 135
        primary = proposal(image, limits=config.SURFACE_COMPLEMENT)
        other = proposal(image, limits=config.SURFACE_COMPLEMENT, local=True)
        self.assertEqual(primary[155, 155], 0)
        self.assertTrue(other[155, 155])
        exclude = np.zeros_like(primary)
        exclude[150:160, 150:160] = 255
        mask = proposal(image, exclude, limits=config.SURFACE_COMPLEMENT, local=True)
        self.assertFalse(mask[exclude > 0].any())

    def test_alternating_profiles_cannot_supply_three_looks(self):
        rng = np.random.default_rng(27)
        image = rng.integers(0, 255, (180, 320, 3), np.uint8)
        watch = GroundWatch("A", complementary=True)
        full = np.full(image.shape[:2], 255, np.uint8)
        empty = np.zeros_like(full)
        votes = [full, empty, empty, full, full, empty]
        with patch("medical_layer.dataset.temporal_surface.proposal",
                   side_effect=lambda *a, **k: votes.pop(0).copy()):
            for tick in range(6):
                _, mask = watch.update("A", "view", tick*INTERVAL, image)
        self.assertIsNotNone(mask)
        self.assertFalse(mask.any())

    def test_current_exclusion_even_when_all_candidates_agree(self):
        image = np.full((180, 320, 3), 95, np.uint8)
        image[:100] = np.random.default_rng(19).integers(0, 255, (100, 320, 3), np.uint8)
        watch = GroundWatch("A", complementary=True)
        for t in range(6):
            _, mask = watch.update("A", "view", t*INTERVAL, image)
        self.assertTrue(mask[140, 150])
        veto = np.zeros_like(mask)
        veto[140, 150] = 255
        _, current = watch.update("A", "view", 6*INTERVAL, image, exclude=veto)
        self.assertEqual(current[140, 150], 0)


class Geometry(unittest.TestCase):
    def pairs(self):
        rng = np.random.default_rng(31)
        xy = rng.uniform((150, 60), (1200, 660), (100, 2))
        other = xy.copy()
        other[:, 0] -= rng.uniform(10, 100, len(xy))
        return np.stack((xy, other), axis=1)

    def score(self, first, second):
        looks = [dict(tick_ns=t, eligible=True, points=p.tolist())
                 for t, p in enumerate([first]*3+[second]*3)]
        return screen(looks, 3)

    def test_multidepth_stereo_uses_unseen_locations(self):
        a, b = np.split(self.pairs(), 2)
        r = self.score(a, b)
        self.assertTrue(r["candidate"])
        self.assertIsNone(r["scale_m"])
        self.assertEqual(r["shared_floor"], "unverified")
        self.assertFalse(self.score(a, a)["candidate"])
        b[:, 1, 1] += 70
        self.assertFalse(self.score(a, b)["candidate"])

    def test_missing_support_and_degenerate_lines(self):
        p = self.pairs()[:4]
        r = self.score(p, p)
        self.assertIsNone(r["fit"]["supporting"])
        self.assertFalse(r["candidate"])
        self.assertTrue(np.isinf(line_error(np.zeros((3, 3)), p)).all())


class PointReview(unittest.TestCase):
    def test_separate_groups_and_spatially_distinct_locations(self):
        from medical_layer.dataset.point_review import select
        masks = np.zeros((4, 180, 320), np.uint8)
        rows = []
        for i in range(4):
            x = 40 if i < 2 else 200
            masks[i, 120:146, x:x+25] = 8
            masks[i, 125:150, x+40:x+60] = 4
            rows.append(dict(time_ns=i*700000000, added=625, base=500))
        source = np.full_like(masks, QUIET)
        source[masks == 4] = GROUND
        result = select(rows, masks, source)
        self.assertEqual(len(result), 6)
        for item in result:
            x, y = item["cell"]
            self.assertEqual(masks[item["index"], y, x], dict(base=4, added=8, nearby=0)[item["group"]])
        self.assertEqual(select(rows, masks*0, source), [])

    def test_pending_unclear_and_wrong_references(self):
        from medical_layer.dataset.point_review import score
        meta = dict(version="v", take="take", origin_ns=0, evidence_sha256="a")
        points = [dict(camera="A", id=k) for k in ("x", "y", "z")]
        key = dict(meta, points=points, groups=dict.fromkeys(("x", "y", "z"), "added"))
        answers = [dict(point=p, choice=c) for p, c in zip(points, ["Floor", "Unclear", None])]
        response = dict(meta, answers=answers)
        counts = score(key, response)["A"]["added"]
        self.assertEqual((counts["Floor"], counts["Unclear"], counts["Pending"]), (1, 1, 1))
        with self.assertRaises(ValueError):
            score(key, dict(response, evidence_sha256="different"))
        with self.assertRaises(ValueError):
            score(key, dict(response, answers=answers[::-1]))
        answers[0]["choice"] = "unchecked"
        with self.assertRaises(ValueError):
            score(key, response)
