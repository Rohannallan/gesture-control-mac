"""Offline boundary recovery must abstain without fresh, connected evidence."""

import json
from pathlib import Path
import unittest

import cv2
import numpy as np

from medical_layer import config
from medical_layer.dataset.auto_view import AutoView
from medical_layer.dataset.floor_check import VERSION, select, validate
from medical_layer.dataset.room_scan import confirmed
from medical_layer.dataset.scene_layers import GROUND, INTERVAL, Layers, QUIET, RECENT
from medical_layer.dataset.site_replay import local_file
from medical_layer.dataset.surface import refine_boundary, SIZE
from medical_layer.dataset.temporal_surface import GroundWatch


class BoundaryPatch(unittest.TestCase):
    def setUp(self):
        self.base = np.zeros(SIZE[::-1], bool)
        self.base[100:110, 100:110] = True
        self.clear = np.ones_like(self.base)

    def test_isolated_fragment_cannot_seed_and_no_diagonal_jump(self):
        island = np.zeros_like(self.base)
        island[-1, -1] = True
        self.assertFalse(refine_boundary(island, self.clear).any())
        self.clear.fill(False)
        self.clear[109, 109] = self.clear[110, 110] = True
        np.testing.assert_array_equal(refine_boundary(self.base, self.clear), self.base)

    def test_distance_limit_and_barrier(self):
        res = refine_boundary(self.base, self.clear)
        self.assertTrue(res[105, 109+config.BOUNDARY_STEPS])
        self.assertFalse(res[105, 110+config.BOUNDARY_STEPS])
        self.clear[:, 111] = False
        res = refine_boundary(self.base, self.clear)
        self.assertFalse(res[:, 111:].any())
        self.assertTrue(res[105, 110])

    def test_recent_motion_veto_gap_and_no_rolling_expansion(self):
        size = SIZE[::-1]
        im = np.full((*size, 3), 90, np.uint8)
        patch = self.base.astype(np.uint8)*255
        layers = Layers(reference_tick=config.ROOM_HZ, refine=True)

        def look(tick, blocked=False, moving=False, source=im):
            passage = self.clear.copy()
            recent = np.zeros_like(passage)
            if blocked:
                passage[:, 110] = False
            if moving:
                recent[:, 110] = True
            row = dict(time_ns=tick*INTERVAL, epoch=1, state="observing")
            return layers.update(tick, im, recent, row, patch, dict(state="consistent"),
                                 source, passage=passage)

        t = config.ROOM_HZ+config.MATCH_FRAMES+4
        for i in range(t):
            result = look(i)
        self.assertEqual(result[105, 111], GROUND)
        self.assertEqual(result[105, 116], QUIET)
        self.assertFalse(layers.raw_ground[105, 111])
        self.assertEqual(look(t, moving=True)[105, 110], RECENT)
        self.assertEqual(look(t+1, blocked=True)[105, 111], QUIET)
        for j in range(1, config.MATCH_FRAMES):
            self.assertEqual(look(t+1+j)[105, 111], QUIET)
        t += 1+config.MATCH_FRAMES
        self.assertEqual(look(t)[105, 111], GROUND)
        other = im.copy()
        other[:, 111] = 150
        self.assertEqual(look(t+1, source=other)[105, 111], QUIET)
        self.assertFalse(np.any(look(t+3) == GROUND))

    def test_unsupported_mode_and_reset(self):
        with self.assertRaises(ValueError):
            GroundWatch("a", refine=True)
        watch = AutoView("a", "room", refine=True)
        watch.layers.raw_ground = self.base
        watch.layers.visibility.append((self.base, self.clear))
        watch.reset()
        self.assertTrue(watch.ground.check_support and watch.ground.refine)
        self.assertFalse(watch.layers.visibility)
        self.assertIsNone(watch.layers.raw_ground)
        row, layer, events = watch.update("a", 0, None, None)
        self.assertIsNone(row["ground_cells"])
        self.assertIsNone(layer)
        self.assertIsNone(events)


class LocalCheck(unittest.TestCase):
    def test_offer_only_when_comparison_works_but_lacks_patches(self):
        rows = [dict(tick=t, fault=None, state="observed", ground_cells=0, quiet_cells=t)
                for t in range(9)]
        self.assertEqual([r["tick"] for r in select(rows)], [2, 5, 8])
        rows[3]["ground_cells"] = 9
        self.assertFalse(select(rows))
        self.assertFalse(select([dict(r, state="missing") for r in rows]))
        rows[3]["fault"] = "freeze"
        with self.assertRaises(ValueError):
            select(rows)

    def test_only_one_valid_source_location_or_an_explicit_abstention(self):
        key = dict(version=VERSION, take="room", camera="A", size=[1280, 720],
                   frames=[dict(frame=7, time_ns=42)])
        answer = dict(review=key, choice="floor", point=dict(index=0, pixel=[1279, 719]))
        self.assertEqual(validate(key, answer)["source"], key["frames"][0])
        for choice in ("unclear", "not_visible"):
            self.assertIsNone(validate(key, dict(answer, choice=choice, point=None)))
            with self.assertRaises(ValueError):
                validate(key, dict(answer, choice=choice))
        for bad in (dict(index=-1, pixel=[1, 1]), dict(index=0, pixel=[1280, 0]),
                    dict(index=0, pixel=[0, -1]), dict(index=0, pixel=[False, 1])):
            with self.assertRaises(ValueError):
                validate(key, dict(answer, point=bad))
        with self.assertRaises(ValueError):
            validate(key, dict(answer, review=dict(key, camera="B")))


ROOT = Path(__file__).resolve().parents[2]
TAKE = "room-20261214-170417-524865"
DATA = ROOT/"datasets"/"medical_layer"/"surroundings"/"inbox"/TAKE
RUN = ROOT/"runs"/"medical_layer"/"phase0"/TAKE


@unittest.skipUnless(DATA.exists() and (RUN/"analysis/layers.npz").is_file(),
                     "private development data absent")
class RecordedBoundary(unittest.TestCase):
    def test_real_floor_at_edge_and_full_resolution_obstruction(self):
        cameras, _ = confirmed(DATA, RUN/"confirmed/camera-map.json")
        i = next(i for i, cam in enumerate(cameras) if cam["label"] == "kreo")
        stream = json.loads((RUN/"analysis/scan.json").read_text())["streams"][i]
        with np.load(RUN/"analysis/layers.npz", allow_pickle=False) as a:
            before = a[("left", "right")[i]]
        watch = GroundWatch("kreo", complementary=True, check_support=True, refine=True)
        clean, blocked = Layers(refine=True), Layers(refine=True)
        cap = cv2.VideoCapture(str(local_file(DATA, cameras[i]["video"])))
        last = -1
        checked = []
        try:
            for j, obs in enumerate(stream["observations"]):
                idx = obs["frame"]
                for _ in range(idx-last):
                    self.assertTrue(cap.grab())
                last = idx
                ok, image = cap.retrieve()
                self.assertTrue(ok)
                f = stream["frames"][idx]
                evidence, draft = watch.update("kreo", TAKE, f["time_ns"], image)
                small = cv2.resize(image, SIZE, interpolation=cv2.INTER_AREA)
                recent = None if f["recent"] is None else before[j] == RECENT
                args = (obs["tick_ns"]//INTERVAL, small, recent, evidence["alignment"], draft, obs["check"])
                current = clean.update(*args, image, passage=watch.passage)
                if idx == 702:
                    image = image.copy()
                    image[360:364, 900:904] = 0
                control = blocked.update(*args, image, passage=watch.passage)
                if idx == 702:
                    self.assertFalse(clean.raw_ground[90, 225])
                    self.assertEqual(current[90, 225], GROUND)
                    self.assertNotEqual(control[90, 225], GROUND)
                    checked.append(idx)
                if idx == 1086:
                    self.assertNotEqual(current[75, 211], GROUND)
                    checked.append(idx)
                    break
        finally:
            cap.release()
        self.assertEqual(checked, [702, 1086])
