"""Run with the training environment: .venv-train/bin/python -B -m unittest discover -s tests/medical_layer_vision"""

import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
import torch

from medical_layer.vision import coco_people
from medical_layer.vision.losses import total
from medical_layer.vision.person_net import PersonNet, decode

SIDE = 320
STILL = np.float32([[1, 0, 0], [0, 1, 0]])


def rectangle(x, y, right, bottom):
    return np.float32([[x, y], [right, y], [right, bottom], [x, bottom]])


def record(*boxes, crowds=()):
    return dict(size=(SIDE, SIDE), people=[[rectangle(*b)] for b in boxes], crowds=[rectangle(*c) for c in crowds])


def perfect(wanted):
    """The outputs a network would give if it had learnt these targets exactly."""
    centre = torch.from_numpy(wanted["centre"]).clamp(1e-4, 1 - 1e-4).logit()[None]
    return centre, torch.from_numpy(wanted["distances"])[None]


class Targets(unittest.TestCase):
    def test_perfect_outputs_give_back_every_box(self):
        people = [(20, 30, 70, 200), (150, 220, 300, 270), (200, 40, 230, 100)]
        wanted = coco_people.targets(record(*people), STILL, SIDE)
        boxes, scores = decode(*perfect(wanted), (SIDE, SIDE), score=0.9, nms=0.6)[0]
        self.assertEqual(len(boxes), 3)
        np.testing.assert_allclose(sorted(boxes.tolist()), sorted(map(list, people)), atol=1e-3)

    def test_a_standing_person_turned_on_their_side_gets_a_lying_box(self):
        quarter = cv2.getRotationMatrix2D((160, 160), 90, 1).astype(np.float32)
        wanted = coco_people.targets(record((140, 60, 180, 260)), quarter, SIDE)
        np.testing.assert_allclose(wanted["boxes"], [[60, 140, 260, 180]], atol=1e-3)
        ys, xs = np.nonzero(wanted["mask"][0])
        self.assertGreater(np.ptp(xs), 4 * np.ptp(ys))

    def test_crowds_and_people_cut_off_by_the_crop_are_neither_wanted_nor_punished(self):
        wanted = coco_people.targets(record((-190, 40, 10, 100), crowds=[(200, 200, 300, 300)]), STILL, SIDE)
        self.assertEqual(len(wanted["boxes"]), 0)
        self.assertEqual(wanted["counted"][0, 8, 0], 0)
        self.assertEqual(wanted["counted"][0, 31, 31], 0)
        self.assertEqual(wanted["mask_counted"][0, 62, 62], 0)
        self.assertEqual(wanted["counted"][0, 20, 10], 1)

    def test_the_picture_and_the_outline_move_together(self):
        image = np.zeros((SIDE, SIDE, 3), np.uint8)
        image[60:260, 140:180] = 255
        rng = np.random.default_rng(4)
        for _ in range(20):
            matrix = coco_people.random_view((SIDE, SIDE), SIDE, rng, turn=1.0)
            mask = coco_people.targets(record((140, 60, 180, 260)), matrix, SIDE)["mask"][0] > 0
            seen = cv2.resize(coco_people.picture(image, matrix, SIDE), mask.shape, interpolation=cv2.INTER_AREA)
            seen = (seen[:, :, 0] > 184) | (seen[:, :, 0] == 255)
            if mask.sum() > 50:
                self.assertGreater((seen & mask).sum() / (seen | mask).sum(), 0.75)


class Licences(unittest.TestCase):
    def test_only_cleared_photos_are_loaded(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "annotations").mkdir()
            images = [dict(id=n, file_name=f"{n}.jpg", width=8, height=8, license=n) for n in range(1, 9)]
            (Path(folder) / "annotations/instances_train2017.json").write_text(
                json.dumps(dict(images=images, annotations=[])))
            records = coco_people.load(folder, "train", coco_people.CLEARED_LICENCES)
        self.assertEqual([r["id"] for r in records], [4, 7])

    def test_empty_places_hold_no_people_and_no_food(self):
        def row(things, people=(), crowds=()):
            return dict(things=set(things), people=people, crowds=crowds)
        good = row({62, 65})
        others = [row({62, 1}, people=[1]), row({62, 1}, crowds=[1]), row({62, 59}), row({17}), row(())]
        self.assertEqual(coco_people.empty_places([good, *others]), [good])


class Network(unittest.TestCase):
    def test_output_sizes_and_finite_gradients_with_and_without_people(self):
        torch.manual_seed(1)
        net = PersonNet()
        for people in ([], [(20, 30, 70, 200)]):
            wanted = coco_people.targets(record(*people), STILL, SIDE)
            del wanted["boxes"]
            outputs = net(torch.rand(2, 3, SIDE, SIDE))
            self.assertEqual([tuple(o.shape) for o in outputs], [(2, 1, 40, 40), (2, 4, 40, 40), (2, 1, 80, 80)])
            loss, _ = total(outputs, {k: torch.from_numpy(np.stack([v, v])) for k, v in wanted.items()})
            net.zero_grad()
            loss.backward()
            self.assertTrue(all(torch.isfinite(p.grad).all() for p in net.parameters() if p.grad is not None))

    def test_duplicates_are_removed_and_neighbours_are_kept(self):
        centre = torch.full((1, 1, 40, 40), -9.0)
        distances = torch.full((1, 4, 40, 40), 40.0)
        centre[0, 0, 10, 10], centre[0, 0, 10, 12], centre[0, 0, 10, 25] = 3.0, 2.0, 1.0
        boxes, scores = decode(centre, distances, (SIDE, SIDE), score=0.3, nms=0.6)[0]
        self.assertEqual(len(boxes), 2)
        self.assertGreater(scores[0], scores[1])


if __name__ == "__main__":
    unittest.main()
