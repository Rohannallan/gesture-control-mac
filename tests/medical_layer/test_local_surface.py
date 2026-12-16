"""Assisted surface maps remain separate by camera, view, source time and category."""

import json
from pathlib import Path
import unittest

import cv2
import numpy as np

from medical_layer import config
from medical_layer.dataset.auto_view import AutoView
from medical_layer.dataset.local_surface import LocalSurface, NAMES, draft
from medical_layer.dataset.paced_replay import due
from medical_layer.dataset.room_scan import confirmed
from medical_layer.dataset.scene_layers import DIFFERENT, INTERVAL, QUIET, RECENT, UNKNOWN
from medical_layer.dataset.site_replay import local_file
from medical_layer.dataset.surface import SIZE


def observation(tick, **overrides):
    row = dict(camera="a", view="room", version="pipeline", generation=1, epoch=2, reference_ns=0,
               tick=tick, time_ns=tick*INTERVAL, alignment="observing", state="observed")
    return dict(row, **overrides)


class LocalRegions(unittest.TestCase):
    def setUp(self):
        self.im = np.full((720, 1280, 3), 84, np.uint8)
        self.im[:360] = 140
        self.im[120:300, 400:600] = 205
        self.hints = [("wall", (170, 160)), ("floor", (170, 600)), ("furniture", (500, 200))]
        self.clear = np.full(SIZE[::-1], QUIET, np.uint8)
        self.local = LocalSurface(observation(0), self.im, self.hints)

    def test_categories_conflict_and_spatial_bound(self):
        result = self.local.base
        for label, (x, y) in self.hints:
            self.assertEqual(result[y//4, x//4], NAMES.index(label)+1)
        self.assertFalse(result[:, 210:].any())
        for order in [self.hints, self.hints[::-1]]:
            conflict = draft(self.im, order+[("other", (170, 160))])
            self.assertEqual(conflict[40, 42], 0)
        with self.assertRaises(ValueError):
            draft(self.im, [("floor", (1280, 0))])

    def test_equipment_does_not_follow_small_floor_brightness_step(self):
        image = np.full((180, 320, 3), 120, np.uint8)
        image[:, 160:] += 8
        mask = draft(image, [("equipment", (154, 90))])
        self.assertEqual(mask[90, 154], NAMES.index("equipment")+1)
        self.assertFalse(mask[90, 166])

    def test_disconnect_and_seed_on_edge(self):
        self.im[:, 184:196] = 255
        mask = draft(self.im, [("floor", (170, 600))])
        self.assertTrue(mask[150, 42])
        self.assertFalse(mask[150, 53])
        self.assertFalse(draft(self.im, [("floor", (184, 600))]).any())

    def test_change_and_fresh_recovery_with_no_inpainting(self):
        before = self.local.base.copy()
        for tick in range(1, 4):
            info, mask = self.local.update(observation(tick), self.im, self.clear)
            self.assertEqual(bool(info["visible"]), tick == 3)
        other = self.im.copy()
        other[600:604:2, 168:172] += 12
        other[601:604:2, 168:172] -= 12
        info, mask = self.local.update(observation(4), other, self.clear)
        self.assertGreater(info["lost"], 0)
        self.assertEqual(mask[150, 42], 0)
        self.assertTrue(mask[40, 42])
        for i in (5, 6, 7):
            _, mask = self.local.update(observation(i), self.im, self.clear)
            self.assertEqual(bool(mask[150, 42]), i == 7)
        np.testing.assert_array_equal(self.local.base, before)

    def test_blocked_pixels_unknown_recent_and_exclusion(self):
        for i in (1, 2, 3):
            self.local.update(observation(i), self.im, self.clear)
        veto = np.zeros(self.im.shape[:2], np.uint8)
        veto[600, 170] = 1
        _, mask = self.local.update(observation(4), self.im, self.clear, exclude=veto)
        self.assertFalse(mask[150, 42])
        for tick, code in enumerate((UNKNOWN, RECENT, DIFFERENT), 5):
            self.clear[40, 42] = code
            _, mask = self.local.update(observation(tick), self.im, self.clear)
            self.assertFalse(mask[40, 42])

    def test_freshness_and_view_invalidation(self):
        for i in (1, 2):
            self.local.update(observation(i), self.im, self.clear)
        with self.assertRaises(ValueError):
            self.local.update(observation(2), self.im, self.clear)
        with self.assertRaises(ValueError):
            self.local.update(observation(3, camera="b"), self.im, self.clear)
        self.assertFalse(self.local.update(observation(4), self.im, self.clear)[1].any())
        self.assertIsNone(self.local.update(observation(5, state="missing", time_ns=None), None, None)[1])
        self.assertFalse(self.local.update(observation(6), self.im, self.clear)[1].any())
        for tick, epoch in [(7, 3), (8, 2)]:
            info, mask = self.local.update(observation(tick, epoch=epoch), self.im, self.clear)
            self.assertEqual(info["state"], "new_view")
            self.assertIsNone(mask)

    def test_zero_hint_never_supplies_a_label(self):
        empty = LocalSurface(observation(0), self.im, [])
        row, mask = empty.update(observation(1), self.im, self.clear)
        self.assertEqual(row["state"], "no_patch")
        self.assertIsNone(mask)


class RegionalSetup(unittest.TestCase):
    def test_setup_fallback_uses_only_stable_tiles(self):
        rng = np.random.default_rng(92)
        view = AutoView("a", "room", refine=True, regional=True)
        image = rng.integers(30, 210, (180, 320, 3), np.uint8)
        for tick in range(config.REGIONAL_WAIT_NS//INTERVAL+config.ROOM_HZ+6):
            im = (image+rng.integers(-3, 4, image.shape, np.int16)).astype(np.uint8)
            im[60:120, 120:200] = 20 if tick%2 else 240
            row, _, _ = view.update("a", tick, tick*INTERVAL, im)
            if tick*INTERVAL < config.REGIONAL_WAIT_NS:
                self.assertIsNone(row["reference_ns"])
        self.assertIsNotNone(row["reference_ns"])
        self.assertTrue(row["regional_setup"])
        self.assertFalse(view.setup_mask[80, 150])
        self.assertFalse(view.layers.reference[1][80, 150])

    def test_no_valid_tiles_on_global_change(self):
        view = AutoView("a", "room", refine=True, regional=True)
        view.partial = True
        rng = np.random.default_rng(4)
        for _ in range(21):
            image = rng.integers(0, 255, (180, 320), np.uint8)
            self.assertIsNone(view.ready(1, image, np.ones_like(image, bool)))

    def test_latest_due_tick_without_backlog(self):
        self.assertEqual(due(4, 3*INTERVAL, 30), 4)
        self.assertEqual(due(4, 18*INTERVAL+12, 30), 18)
        self.assertEqual(due(19, 38*INTERVAL, 30), 30)


ROOT = Path(__file__).resolve().parents[2]
TAKE = "room-20261214-170417-524865"
DATA = ROOT/"datasets"/"medical_layer"/"surroundings"/"inbox"/TAKE
RUN = ROOT/"runs"/"medical_layer"/"phase0"/TAKE


@unittest.skipUnless(DATA.is_dir() and (RUN/"local-map/answer.json").exists(), "private review absent")
class RealPatch(unittest.TestCase):
    def test_recorded_lower_view_with_injected_obstructions(self):
        from medical_layer.dataset.floor_check import validate
        key = json.loads((RUN/"boundary/check/key.json").read_text())
        hint = validate(key, json.loads((RUN/"local-map/answer.json").read_text()))
        cameras, _ = confirmed(DATA, RUN/"confirmed/camera-map.json")
        camera = next(c for c in cameras if c["label"] == hint["camera"])
        cap = cv2.VideoCapture(str(local_file(DATA, camera["video"])))
        try:
            for _ in range(hint["source"]["frame"]+1):
                self.assertTrue(cap.grab())
            ok, base = cap.retrieve()
            self.assertTrue(ok)
        finally:
            cap.release()
        u, v = hint["pixel"]
        x, y = u//4, v//4
        clear = np.full(SIZE[::-1], QUIET, np.uint8)
        for step in (7, 14, 45):
            watch = LocalSurface(observation(0), base, [("floor", (u, v))])
            other = base.copy()
            region = other[y*4:y*4+4, x*4:x*4+4]
            region[:] = np.where(region < 128, region+step, region-step)
            for tick in range(1, 9):
                _, mask = watch.update(observation(tick), other if tick in (4, 5) else base, clear)
                self.assertEqual(bool(mask[y, x]), tick in (3, 8))


class Marks(unittest.TestCase):
    def test_optional_marks_bound_to_hint_and_camera(self):
        from medical_layer.dataset.surface_marks import identity, validate
        hint = dict(take="room", camera="a", pixel=[10, 8], source=dict(frame=99))
        size = [640, 360]
        response = dict(review=identity(hint, size), marks=dict(wall=[639, 359], furniture="unclear"))
        self.assertEqual(validate(hint, size, response), [("wall", [639, 359])])
        with self.assertRaises(ValueError):
            validate(dict(hint, camera="b"), size, response)
        for point in ([10, 8], [639, 359], [640, 0], None, [0.1, 3]):
            with self.assertRaises(ValueError):
                validate(hint, size, dict(response, marks=dict(wall=[639, 359], furniture=point)))
        response["marks"] = dict(wall="not_visible", furniture="unclear")
        self.assertEqual(validate(hint, size, response), [])


class ReviewRegressions(unittest.TestCase):
    def test_no_orphan_region_after_conflicting_hints(self):
        image = np.full((180, 320, 3), 100, np.uint8)
        hints = [("floor", (100, 100)), ("wall", (110, 100))]
        self.assertFalse(draft(image, hints).any())
        isolated = draft(image, hints+[("floor", (240, 100))])
        self.assertTrue(isolated[100, 240])
        self.assertFalse(isolated[:, :180].any())

    def test_source_gap_with_consecutive_review_ticks(self):
        image = np.full((180, 320, 3), 120, np.uint8)
        clear = np.full(SIZE[::-1], QUIET, np.uint8)
        watch = LocalSurface(observation(0), image, [("floor", (100, 100))])
        for tick, t in enumerate((1, 2, 3*INTERVAL, 4*INTERVAL, 5*INTERVAL), 1):
            row, mask = watch.update(observation(tick, time_ns=t), image, clear)
            self.assertEqual(bool(mask.any()), tick == 5)
            self.assertEqual(row["visible"]+row["withheld"], row["reference_cells"])
            self.assertEqual(row["blocked"], 0)

    def test_outage_is_not_setup_time(self):
        view = AutoView("a", "room", regional=True, refine=True)
        img = np.random.default_rng(283).integers(0, 255, (180, 320, 3), np.uint8)
        view.update("a", 0, 0, img)
        view.update("a", 1, None, None)
        tick = config.REGIONAL_WAIT_NS//INTERVAL+3
        row, _, _ = view.update("a", tick, tick*INTERVAL, img)
        self.assertFalse(row["regional_setup"])
        self.assertEqual(view.first_ns, tick*INTERVAL)

    def test_cumulative_brightness_shift_can_make_comparison_unavailable(self):
        rng = np.random.default_rng(672)
        base = rng.integers(35, 175, (180, 320, 3), np.uint8)
        view = AutoView("east", "room", refine=True)
        for tick in range(50):
            offset = min(50, max(0, tick-17)*5)
            image = (base+offset+rng.integers(-3, 4, base.shape, np.int16)).astype(np.uint8)
            row, layer, _ = view.update("east", tick, tick*INTERVAL, image)
            if tick == 17:
                self.assertEqual(row["state"], "observed")
        self.assertEqual(row["state"], "no_comparison")
        self.assertIsNone(layer)
        self.assertIsNone(row["ground_cells"])

    def test_decoder_failure_is_scoped_to_its_camera(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from medical_layer.dataset import paced_replay as paced
        from medical_layer.dataset.surroundings import file_hash

        with TemporaryDirectory() as root:
            folder = Path(root)/"room"
            folder.mkdir()
            records, cameras = [], []
            for name in ["A", "B"]:
                stream = folder/(name+".mp4")
                stream.write_bytes(name.encode())
                clock = folder/(name+".jsonl")
                clock.write_text(json.dumps(dict(frame=0, timestamp_ns=0)))
                cameras.append(dict(label=name, video=stream.name, frame_times=clock.name, frames=1))
                records.append(dict(take="room", camera=name, permission="everyone_consented",
                                    sha256=file_hash(stream), frame_times_sha256=file_hash(clock)))
            (folder/"manifest.json").write_text(json.dumps(dict(take="room", cameras=cameras)))
            audit = folder/"audit.json"
            audit.write_text(json.dumps(dict(recordings=records)))

            def worker(path, camera, *args):
                if camera["label"] == "A":
                    raise ValueError("decode gap")
                return [dict(tick=0, skipped=0, state="setup", finish_ns=1500)]

            with patch.object(paced, "replay_camera", side_effect=worker):
                with self.assertRaisesRegex(ValueError, "incomplete replay"):
                    paced.run(folder, audit, folder/"out")
            report = json.loads((folder/"out/report.json").read_text())
            self.assertEqual(report["errors"], {"A": "decode gap"})
            self.assertFalse(report["complete"])
            self.assertEqual(report["streams"]["B"][0]["tick"], 0)
