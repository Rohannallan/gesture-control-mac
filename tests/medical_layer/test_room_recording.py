"""Offline regression on an owner's local development recording, when present."""

from pathlib import Path
import unittest

import cv2
import numpy as np

from medical_layer import config
from medical_layer.dataset.room_scan import confirmed
from medical_layer.dataset.scene_layers import DIFFERENT, GROUND, INTERVAL, FrameChange, Layers
from medical_layer.dataset.site_replay import local_file, schedule
from medical_layer.dataset.surface import SIZE
from medical_layer.dataset.temporal_surface import GroundWatch
from medical_layer.dataset.view_watch import ViewWatch

ROOT = Path(__file__).resolve().parents[2]
TAKE = "room-20261214-170417-524865"
FOLDER = ROOT/"datasets"/"medical_layer"/"surroundings"/"inbox"/TAKE
MAP = ROOT/"runs"/"medical_layer"/"phase0"/TAKE/"confirmed"/"camera-map.json"


def trial(name, base, other, check):
    """Hold the camera and baseline constant to isolate the withdrawal rule."""
    motion, layers, ground = FrameChange(), Layers(), GroundWatch(name)
    masks = {}
    for tick in range(20, 70):
        injected = 39 <= tick < 52
        image = other if injected else base
        view = check if injected else dict(state="consistent")
        small = cv2.resize(image, SIZE, interpolation=cv2.INTER_AREA)
        t = tick*INTERVAL
        _, active = motion.update(t, small)
        evidence, draft = ground.update(name, TAKE, t, image)
        masks[tick] = layers.update(tick, small, active, evidence["alignment"], draft, view, image)
    return masks


@unittest.skipUnless(FOLDER.is_dir() and MAP.is_file(), "private development footage absent")
class RecordedAppearance(unittest.TestCase):
    def test_first_obstruction_withdrawal_and_recovery(self):
        cameras, times = confirmed(FOLDER, MAP)
        origin = min(t[0] for t in times)
        for camera, ts in zip(cameras, times):
            name = camera["label"]
            reference = origin+config.ROOM_REFERENCE_TICK*INTERVAL
            index = next(i for i, tick in schedule(ts, origin, config.ROOM_HZ, reference)
                         if tick == reference)
            cap = cv2.VideoCapture(str(local_file(FOLDER, camera["video"])))
            try:
                for _ in range(index+1):
                    self.assertTrue(cap.grab())
                ok, base = cap.retrieve()
                self.assertTrue(ok)
            finally:
                cap.release()
            watch = ViewWatch(base)
            x, y = {"kreo": (78, 139), "mac": (184, 125)}[name]
            patch = np.zeros(SIZE[::-1], np.uint8)
            patch[y:y+24, x:x+24] = 1
            full = cv2.resize(patch, tuple(camera["size"]), interpolation=cv2.INTER_NEAREST) != 0
            for step in (7, 14, 45):
                with self.subTest(camera=name, step=step):
                    other = base.copy()
                    values = base[full].astype(np.int16)
                    other[full] = np.where(values < 128, values+step, values-step)
                    masks = trial(name, base, other, watch.compare(other))
                    tested = (patch != 0) & (masks[38] == GROUND)
                    self.assertGreater(tested.sum(), 0)
                    for tick in range(39, 52+config.MATCH_FRAMES-1):
                        self.assertFalse((masks[tick][tested] == GROUND).any(), tick)
                    self.assertTrue(any((masks[t][tested] == GROUND).any() for t in range(52, 70)))
            for key, other in (("shift", np.roll(base, 12, axis=1)),
                               ("light", cv2.add(base, (25, 25, 25, 0))),
                               ("black", np.zeros_like(base))):
                with self.subTest(camera=name, control=key):
                    masks = trial(name, base, other, watch.compare(other))
                    for tick in range(39, 52):
                        self.assertFalse(np.isin(masks[tick], (GROUND, DIFFERENT)).any())
