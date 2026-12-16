"""A visible fragment is not evidence that a nearby reviewed pixel is clear."""

import unittest

import numpy as np

from medical_layer.dataset.local_surface import LocalSurface
from medical_layer.dataset.scene_layers import INTERVAL, QUIET, UNKNOWN


class PointEvidence(unittest.TestCase):
    def test_neighbour_change_point_loss_and_recovery(self):
        image = np.full((180, 320, 3), 120, np.uint8)
        anchor = dict(camera="a", view="test", version="test", state="observed", alignment="observing",
                      reference_ns=0, epoch=1, generation=1, tick=0, time_ns=0)
        watch = LocalSurface(anchor, image, [("wall", (90, 100)), ("floor", (200, 110))])
        sequence = ["collecting", "collecting", "visible", "neighbour_change_or_exclusion",
                    "local_change_or_exclusion", "no_quiet_match", "collecting", "collecting", "visible"]
        for tick, expected in enumerate(sequence, 1):
            layer = np.full(image.shape[:2], QUIET, np.uint8)
            veto = np.zeros_like(layer)
            if tick == 4:
                veto[100, 91] = 1
            if tick == 5:
                veto[100, 90] = 1
            if tick == 6:
                layer[100, 90] = UNKNOWN
            row = dict(anchor, tick=tick, time_ns=tick*INTERVAL)
            info, mask = watch.update(row, image, layer, exclude=veto)
            point, floor = info["points"]
            self.assertEqual(point["state"], expected)
            self.assertEqual(bool(mask[100, 90]), expected == "visible")
            if tick >= 3:
                self.assertTrue((mask == 2).any())
                self.assertEqual(floor["state"], "visible")

    def test_conflicted_mark_cannot_borrow_distant_evidence(self):
        image = np.full((180, 320, 3), 120, np.uint8)
        row = dict(camera="a", view="test", version="test", state="observed", alignment="observing",
                   reference_ns=0, epoch=1, generation=1, tick=0, time_ns=0)
        watch = LocalSurface(row, image, [("wall", (20, 20)), ("floor", (21, 20)), ("furniture", (230, 90))])
        for i in range(1, 4):
            info, mask = watch.update(dict(row, tick=i, time_ns=i*INTERVAL), image,
                                      np.full(image.shape[:2], QUIET, np.uint8))
        self.assertEqual([p["state"] for p in info["points"]], ["no_draft", "no_draft", "visible"])
