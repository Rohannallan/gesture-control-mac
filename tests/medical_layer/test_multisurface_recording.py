"""Local regression on one owner-marked picture, with controlled visibility inputs."""

import hashlib
from itertools import permutations
import json
from pathlib import Path
import unittest

import cv2
import numpy as np

from medical_layer import config
from medical_layer.dataset.floor_check import validate as validate_floor
from medical_layer.dataset.local_surface import LocalSurface, NAMES, draft
from medical_layer.dataset.room_scan import confirmed
from medical_layer.dataset.scene_layers import INTERVAL, QUIET
from medical_layer.dataset.site_replay import local_file
from medical_layer.dataset.surface import SIZE
from medical_layer.dataset.surface_marks import validate as validate_marks

ROOT = Path(__file__).resolve().parents[2]
TAKE = "room-20261214-170417-524865"
DATA = ROOT/"datasets"/"medical_layer"/"surroundings"/"inbox"/TAKE
RUN = ROOT/"runs"/"medical_layer"/"phase0"/TAKE
MAP = RUN/"confirmed/camera-map.json"
KEY = RUN/"boundary/check/key.json"
ANSWER = RUN/"local-map/answer.json"
MARKS = RUN/"surfaces/marks.json"


@unittest.skipUnless(DATA.is_dir() and all(p.is_file() for p in (MAP, KEY, ANSWER, MARKS)),
                     "private three-surface recording or review absent")
class RecordedSurfaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        key = json.loads(KEY.read_text())
        hint = validate_floor(key, json.loads(ANSWER.read_text()))
        extras = validate_marks(hint, key["size"], json.loads(MARKS.read_text()))
        if len(extras) != 2:
            raise unittest.SkipTest("both optional category points are needed")
        cls.hints = [("floor", hint["pixel"]), *extras]
        cameras, times = confirmed(DATA, MAP)
        i = next(i for i, camera in enumerate(cameras) if camera["label"] == hint["camera"])
        source = hint["source"]
        frame = source["frame"]
        if hint["take"] != TAKE or times[i][frame] != key["origin_ns"]+source["time_ns"]:
            raise AssertionError("wrong review frame")
        cap = cv2.VideoCapture(str(local_file(DATA, cameras[i]["video"])))
        try:
            for _ in range(frame+1):
                if not cap.grab():
                    raise AssertionError("missing source frame")
            ok, cls.image = cap.retrieve()
            if not ok or list(cls.image.shape[1::-1]) != key["size"]:
                raise AssertionError("wrong source dimensions")
        finally:
            cap.release()
        ok, raw = cv2.imencode(".jpg", cls.image, [cv2.IMWRITE_JPEG_QUALITY, 95])
        if not ok or hashlib.sha256(raw.tobytes()).hexdigest() != source["jpg_sha256"]:
            raise AssertionError("reviewed picture changed")
        cls.sx, cls.sy = (k//s for k, s in zip(key["size"], SIZE))
        cls.row = dict(camera=hint["camera"], view=TAKE, version="controlled-quiet-01",
                       epoch=source["epoch"], generation=source["generation"],
                       reference_ns=source["reference_ns"], time_ns=source["time_ns"],
                       tick=(source["time_ns"]+INTERVAL-1)//INTERVAL,
                       state="observed", alignment="observing")
        cls.quiet = np.full(SIZE[::-1], QUIET, np.uint8)

    def test_all_six_orders_preserve_each_mark_and_its_independent_region(self):
        expected = np.zeros_like(self.quiet)
        for name, (u, v) in self.hints:
            separate = draft(self.image, [(name, (u, v))])
            self.assertEqual(separate[v//self.sy, u//self.sx], NAMES.index(name)+1)
            self.assertFalse(((separate > 0) & (expected > 0)).any())
            expected |= separate
        for order in permutations(self.hints):
            with self.subTest(order=[name for name, _ in order]):
                np.testing.assert_array_equal(draft(self.image, order), expected)

    def test_one_pixel_exclusion(self):
        for name, point in self.hints:
            with self.subTest(category=name):
                self.exercise(name, point, exclusion=True)

    def test_low_contrast_block(self):
        for name, point in self.hints:
            with self.subTest(category=name):
                self.exercise(name, point, exclusion=False)

    def exercise(self, name, point, *, exclusion):
        # Freeze the source and upstream layer to isolate the local withdrawal logic.
        watch = LocalSurface(self.row, self.image, self.hints)
        u, v = point
        x, y = u//self.sx, v//self.sy
        code = NAMES.index(name)+1
        target = np.zeros_like(self.quiet, bool)
        changed = self.image.copy()
        veto = None
        if exclusion:
            veto = np.zeros(self.image.shape[:2], np.uint8)
            veto[v, u] = 255
            target[y, x] = True
        else:
            target[y-2:y+3, x-2:x+3] = True
            block = changed[(y-2)*self.sy:(y+3)*self.sy, (x-2)*self.sx:(x+3)*self.sx]
            values = block.astype(np.int16)
            step = config.SURFACE_LUMA_CHANGE+1
            block[:] = np.where(values < 128, values+step, values-step)
        self.assertEqual(watch.base[y, x], code)
        affected = target & (watch.base == code)
        self.assertGreaterEqual(int(affected.sum()), 1 if exclusion else 2)
        self.assertEqual(config.MATCH_FRAMES, 3)
        for offset in range(1, 9):
            active = offset in (4, 5)
            row = dict(self.row, tick=self.row["tick"]+offset,
                       time_ns=self.row["time_ns"]+offset*INTERVAL)
            info, mask = watch.update(row, changed if active else self.image, self.quiet,
                                      exclude=veto if active else None)
            self.assertIsNotNone(mask)
            if offset < 3:
                self.assertFalse(mask.any())
                continue
            if offset == 3:
                baseline = mask.copy()
                self.assertTrue((baseline[affected] == code).all())
            if 4 <= offset < 8:
                self.assertFalse(mask[affected].any())
                self.assertFalse(((mask != 0) & (mask != baseline)).any())
                np.testing.assert_array_equal(mask[baseline != code], baseline[baseline != code])
                if offset == 4:
                    self.assertGreaterEqual(info["lost"], int(affected.sum()))
            if offset == 8:
                np.testing.assert_array_equal(mask, baseline)
                self.assertGreaterEqual(info["newly_visible"], int(affected.sum()))

    @unittest.skipUnless((RUN/"surfaces/report.json").is_file(), "private replay absent")
    def test_saved_point_evidence_matches_each_source_mask(self):
        location = RUN/"surfaces"
        report = json.loads((location/"report.json").read_text())
        self.assertEqual(report["camera"], self.row["camera"])
        with np.load(location/"masks.npz", allow_pickle=False) as archive:
            masks = archive["current"]
        for name, (u, v) in self.hints:
            code = NAMES.index(name)+1
            x, y = u//self.sx, v//self.sy
            stats = report["coverage"][name]
            self.assertEqual(stats["cell"], [x, y])
            self.assertEqual(stats["point_ticks"], int((masks[:, y, x] == code).sum()))
            self.assertEqual(stats["patch_ticks"], int((masks == code).any(axis=(1,2)).sum()))
            self.assertEqual(stats["measured"]+stats["unavailable"], len(report["samples"]))
            for r in report["samples"]:
                self.assertEqual(r["camera"], report["camera"])
                if "mask_index" not in r:
                    self.assertIsNone(r["visible"])
                    continue
                check = next(item for item in r["points"] if item["category"] == name)
                self.assertEqual(check["state"] == "visible", masks[r["mask_index"], y, x] == code)
