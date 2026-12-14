"""Controlled appearance, timing, camera binding and geometry checks for the offline study."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import cv2
import numpy as np

from medical_layer import config
from medical_layer.dataset.repeat_geometry import assess_windows, repeated
from medical_layer.dataset.room_scan import confirmed
from medical_layer.dataset.scene_layers import (
    DIFFERENT, FrameChange, GROUND, INTERVAL, Layers, MAX_GAP, QUIET, RECENT, UNKNOWN, bursts,
)
from medical_layer.dataset.surroundings import file_hash
from medical_layer.dataset.view_check import features
from medical_layer.dataset.view_watch import ViewWatch


class Timing(unittest.TestCase):
    def test_mixed_rates_and_gap(self):
        for rate in (30, 60):
            probe = FrameChange()
            image = np.full((180, 320, 3), 80, np.uint8)
            for i in range(rate//10+1):
                data, _ = probe.update(i*10**9//rate, image)
            self.assertEqual(data["compared_ns"], 0)
            self.assertEqual(data["recent"], 0)
            t = INTERVAL + MAX_GAP + 1
            self.assertIsNone(probe.update(t, image)[0]["recent"])
            with self.assertRaises(ValueError):
                probe.update(t, image)

    def test_global_light_and_local_change(self):
        probe = FrameChange()
        old = np.full((180, 320, 3), 70, np.uint8)
        probe.update(0, old)
        image = old + 25
        image[:90, :160] += 40
        data, _ = probe.update(INTERVAL, image)
        self.assertEqual((data["raw"], data["offset"], data["recent"]), (1, 25, .25))
        data, mask = probe.update(2*INTERVAL, image+50)
        self.assertIsNone(mask)
        self.assertIsNone(data["recent"])
        self.assertEqual(data["raw"], 1)

    def test_peaks_never_bridge_missing_evidence(self):
        rows = [dict(time_ns=i*INTERVAL, recent=v)
                for i, v in enumerate([.1, .2, None, .15, 0, 0, .12])]
        self.assertEqual([b["peak"] for b in bursts(rows)], [.2, .15, .12])


class Visibility(unittest.TestCase):
    def setUp(self):
        self.layers = Layers()
        self.im = np.full((180, 320, 3), 90, np.uint8)
        self.region = np.s_[110:155, 40:90]
        self.mask = np.full(self.im.shape[:2], 255, np.uint8)
        self.tick = config.ROOM_REFERENCE_TICK - config.ROOM_HZ
        for _ in range(config.ROOM_HZ):
            self.last = self.look()

    def look(self, epoch=1, state="observing", result="consistent", changed=False):
        self.tick += 1
        row = dict(time_ns=self.tick*INTERVAL, epoch=epoch, state=state)
        recent = np.zeros(self.im.shape[:2], bool)
        recent[self.region] = changed
        check = dict(state=result) if result else None
        return self.layers.update(self.tick, self.im.copy(), recent, row, self.mask, check, self.im)

    def test_obstruction_and_return_require_fresh_evidence(self):
        self.look()
        self.assertTrue(np.all(self.look() == GROUND))
        self.im[self.region] += 45
        self.assertTrue(np.all(self.look(changed=True)[self.region] == RECENT))
        self.assertTrue(np.all(self.look()[self.region] == UNKNOWN))
        for _ in range(config.ROOM_HZ):
            layer = self.look()
        self.assertTrue(np.all(layer[self.region] == DIFFERENT))
        self.im[self.region] -= 45
        self.assertTrue(np.all(self.look()[self.region] == UNKNOWN))
        for _ in range(config.ROOM_HZ+1):
            layer = self.look()
        self.assertTrue(np.all(layer[self.region] == GROUND))

    def test_faint_patch_and_missing_ground(self):
        self.im[self.region] += 7
        self.assertTrue(np.all(self.look()[self.region] == QUIET))
        self.mask = None
        self.assertTrue(np.all(self.look() == QUIET))

    def test_faint_edge_stays_withdrawn_until_rechecked(self):
        for _ in range(3):
            self.look()
        self.im[self.region] += 7
        self.im[120, 60] -= 7
        self.assertEqual(self.look()[120, 60], QUIET)
        self.im[:] = 90
        for _ in range(config.MATCH_FRAMES - 1):
            self.assertEqual(self.look()[120, 60], QUIET)
        self.assertEqual(self.look()[120, 60], GROUND)

    def test_opposite_signs_inside_each_cell_do_not_cancel(self):
        self.layers = Layers()
        base = np.repeat(np.repeat(self.im, 4, axis=0), 4, axis=1)
        for tick in range(20, 40):
            full = base.copy()
            if tick == 39:
                full[400:500:2] = (97, 83, 97)
                full[401:500:2] = (83, 97, 83)
            row = dict(time_ns=tick*INTERVAL, epoch=1, state="observing")
            layer = self.layers.update(tick, self.im, np.zeros(self.mask.shape, bool),
                                       row, self.mask, dict(state="consistent"), full)
            if tick == 38:
                self.assertTrue(np.all(layer == GROUND))
        self.assertFalse(np.any(layer[100:125] == GROUND))
        self.assertTrue(np.all(layer[0] == GROUND))

    def test_unverified_and_changed_views(self):
        for reason in ("uncertain", "changed", None):
            self.assertTrue(np.all(self.look(result=reason) == UNKNOWN))
        self.assertTrue(np.all(self.look(state="aligned") == UNKNOWN))
        self.assertTrue(np.all(self.look(epoch=2) == UNKNOWN))

    def test_unstable_reference_never_fills_hidden_pixels(self):
        self.layers = Layers()
        self.tick = config.ROOM_REFERENCE_TICK-config.ROOM_HZ
        for i in range(config.ROOM_HZ*2):
            if i == 3:
                self.im[self.region] += 50
            layer = self.look()
        self.assertTrue(np.all(layer[self.region] == UNKNOWN))

    def test_difference_must_hold_for_entire_window(self):
        self.im[self.region] += 15
        self.look()
        self.im[self.region] += 10
        self.assertTrue(np.all(self.look()[self.region] == UNKNOWN))


class Geometry(unittest.TestCase):
    def test_repeat_requires_distinct_looks_and_locations(self):
        p = np.float32([[[5, 5], [20, 60]], [[6, 5], [87, 66]]])
        self.assertEqual(len(repeated([np.tile(p, (9, 1, 1))])), 0)
        self.assertEqual(len(repeated([p]*config.MATCH_FRAMES)), 1)
        self.assertEqual(len(repeated([p, p+10, p+20])), 0)

    def test_later_novel_locations_are_independent(self):
        points = np.float32([(x, y) for x in (90, 500, 1100) for y in (90, 300, 600)])
        pairs = np.stack((points, points+50), axis=1)
        def trial(later):
            return assess_windows(list(enumerate([pairs]*3+[later]*3)), 3)
        self.assertEqual(trial(pairs)["new_locations"]["matches"], 0)
        self.assertEqual(trial(pairs+25)["new_locations"]["state"], "candidate")
        bad = pairs + 25
        bad[:, 1] += 40
        self.assertEqual(trial(bad)["later"]["supporting"], 0)
        self.assertEqual(trial(pairs/10)["later"]["state"], "unverified")
        self.assertIsNone(trial(pairs)["scale_m"])

    def test_image_scale_is_not_metric(self):
        image = np.random.default_rng(8).integers(0, 256, (720, 1280, 3), np.uint8)
        transform = cv2.getRotationMatrix2D((640, 360), 0, 1.03)
        other = cv2.warpAffine(image, transform, (1280, 720))
        check = ViewWatch(image).compare_features(features(other), measure=True)
        self.assertEqual(check["state"], "changed")
        self.assertAlmostEqual(check["image_ratio"], 1.03, places=2)


class Provenance(unittest.TestCase):
    def test_swapped_camera_and_altered_timing_rejected(self):
        with TemporaryDirectory() as root:
            folder = Path(root)
            cameras, streams = [], []
            for i, name in enumerate(["upper", "lower"]):
                log, video = folder/(name+".jsonl"), folder/(name+".mp4")
                log.write_text(json.dumps(dict(frame=0, timestamp_ns=i)))
                video.write_bytes(name.encode())
                common = dict(position=name, size=[1280, 720], frames=1, frame_times=log.name)
                cameras.append(dict(label=name, name=name, video=video.name, **common))
                streams.append(dict(camera=name, device=name, source=video.name,
                                    sha256=file_hash(video), timing_sha256=file_hash(log), **common))
            manifest, mapping = folder/"manifest.json", folder/"map.json"
            manifest.write_text(json.dumps(dict(take=folder.name, clock="shared_recorder_monotonic",
                                                cameras=cameras)))
            mapping.write_text(json.dumps(dict(take=folder.name, streams=streams)))
            self.assertEqual(confirmed(folder, mapping)[1], [[0], [1]])
            log.write_text("{}")
            with self.assertRaisesRegex(ValueError, "hash"):
                confirmed(folder, mapping)
            streams.reverse()
            mapping.write_text(json.dumps(dict(take=folder.name, streams=streams)))
            with self.assertRaisesRegex(ValueError, "camera map"):
                confirmed(folder, mapping)
