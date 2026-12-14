"""Offline regression on an owner's local development recording, when present."""

import json
from pathlib import Path
import unittest

import cv2
import numpy as np

from medical_layer import config
from medical_layer.dataset.room_scan import confirmed
from medical_layer.dataset.scene_layers import DIFFERENT, GROUND, INTERVAL, RECENT, FrameChange, Layers
from medical_layer.dataset.site_replay import local_file, schedule
from medical_layer.dataset.surface import SIZE
from medical_layer.dataset.temporal_surface import GroundWatch
from medical_layer.dataset.view_watch import ViewWatch

ROOT = Path(__file__).resolve().parents[2]
TAKE = "room-20261214-170417-524865"
FOLDER = ROOT/"datasets"/"medical_layer"/"surroundings"/"inbox"/TAKE
MAP = ROOT/"runs"/"medical_layer"/"phase0"/TAKE/"confirmed"/"camera-map.json"


# Centres of added patches in the unaltered development take, in (row, column).
POSITIONS = {'kreo': [(118, 243), (136, 231)], 'mac': [(82, 241), (147, 213)]}


def trial(name, base, other, check, *, complementary=False):
    """Hold the camera and baseline constant to isolate the withdrawal rule."""
    motion, layers, ground = FrameChange(), Layers(), GroundWatch(name, complementary=complementary)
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
        self.check_patches(False)

    def test_extra_ground_withdrawal_and_recovery(self):
        self.check_patches(True)

    def check_patches(self, dual):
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
            if dual:
                x, y = {"kreo": (168, 112), "mac": (95, 94)}[name]
                baseline = trial(name, base, base, watch.compare(base))[38] == GROUND
            patch = np.zeros(SIZE[::-1], np.uint8)
            patch[y:y+24, x:x+24] = 1
            full = cv2.resize(patch, tuple(camera["size"]), interpolation=cv2.INTER_NEAREST) != 0
            for step in (7, 14, 45):
                with self.subTest(camera=name, step=step):
                    other = base.copy()
                    values = base[full].astype(np.int16)
                    other[full] = np.where(values < 128, values+step, values-step)
                    masks = trial(name, base, other, watch.compare(other), complementary=dual)
                    tested = (patch != 0) & (masks[38] == GROUND)
                    if dual:
                        tested &= ~baseline
                    self.assertGreater(tested.sum(), 0)
                    for tick in range(39, 52+config.MATCH_FRAMES-1):
                        self.assertFalse((masks[tick][patch != 0] == GROUND).any(), tick)
                    self.assertTrue(any((masks[t][tested] == GROUND).any() for t in range(52, 70)))
            for key, other in (("shift", np.roll(base, 12, axis=1)),
                               ("light", cv2.add(base, (25, 25, 25, 0))),
                               ("black", np.zeros_like(base))):
                with self.subTest(camera=name, control=key):
                    masks = trial(name, base, other, watch.compare(other), complementary=dual)
                    for tick in range(39, 52):
                        self.assertFalse(np.isin(masks[tick], (GROUND, DIFFERENT)).any())

    @unittest.skipUnless((MAP.parent.parent/"analysis/scan.json").is_file(), "private scan absent")
    def test_injected_patch_during_real_video(self):
        # Hold the registered view and recent-change inputs fixed. Exercise the
        # withdrawal check on *changing* source pixels, including camera noise.
        directory = MAP.parent.parent/"analysis"
        data = json.loads((directory/"scan.json").read_text())
        cameras, _ = confirmed(FOLDER, MAP)
        with np.load(directory/"layers.npz", allow_pickle=False) as archive:
            for camera, stream, key in zip(cameras, data["streams"], ("left", "right")):
                self.assertEqual(camera, stream["source"])
                self.check_video(camera, stream, archive[key])

    def check_video(self, camera, stream, source):
        name = camera["label"]
        positions = POSITIONS[name]
        levels = (0, 7, 14, 45)
        watches = [(GroundWatch(name, complementary=True), Layers()) for _ in levels]
        last = -1
        tested = [0, 0]
        cap = cv2.VideoCapture(str(local_file(FOLDER, camera["video"])))
        try:
            for j, obs in enumerate(stream["observations"]):
                tick = obs["tick_ns"]//INTERVAL
                if tick > 123:
                    break
                for _ in range(obs["frame"]-last):
                    self.assertTrue(cap.grab())
                ok, image = cap.retrieve()
                self.assertTrue(ok)
                last = obs["frame"]
                active = 44 <= tick <= 53 or 114 <= tick <= 123
                window = int(tick >= 114)
                y, x = positions[window]
                area = np.s_[y-12:y+12, x-12:x+12]
                region = np.zeros(SIZE[::-1], np.uint8)
                region[area] = 1
                full = cv2.resize(region, tuple(camera["size"]), interpolation=cv2.INTER_NEAREST) != 0
                frame = stream["frames"][last]
                recent = None if frame["recent"] is None else source[j] == RECENT
                for level, (watch, history) in zip(levels, watches):
                    changed = image.copy()
                    if active and level:
                        raw = image[full].astype(np.int16)
                        changed[full] = np.where(raw < 128, raw+level, raw-level)
                    record, draft = watch.update(name, TAKE, frame["time_ns"], changed)
                    small = cv2.resize(changed, SIZE, interpolation=cv2.INTER_AREA)
                    mask = history.update(tick, small, recent, record["alignment"], draft,
                                          obs["check"], changed)
                    if active and level:
                        self.assertFalse((mask[area] == GROUND).any(), (name, tick, level))
                    elif active:
                        tested[window] += int(((mask[area] == GROUND) &
                                               (source[j][area] != GROUND)).sum())
        finally:
            cap.release()
        self.assertGreater(min(tested), 0)
