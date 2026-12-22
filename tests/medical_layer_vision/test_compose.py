import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from medical_layer.vision import coco_people
from medical_layer.vision.compose import compose, load_cutouts, spread

SIDE = 320
STILL = np.float32([[1, 0, 0], [0, 1, 0]])


def block(height=60, width=200, value=255):
    return np.dstack((np.full((height, width, 3), value, np.uint8), np.full((height, width), 255, np.uint8)))


class Compose(unittest.TestCase):
    def test_a_lying_person_lands_where_asked_at_the_size_asked(self):
        alpha = spread(block(), SIDE, 100, (160, 200), 0, False)[:, :, 3]
        ys, xs = np.nonzero(alpha > 0.5)
        np.testing.assert_allclose([xs.min(), xs.max() + 1, ys.min(), ys.max() + 1], [110, 210, 185, 215], atol=1)

    def test_every_outline_covers_exactly_the_painted_person(self):
        view = np.zeros((SIDE, SIDE, 3), np.uint8)
        for seed in range(30):
            image, people, unsure = compose(view, [block()], np.random.default_rng(seed))
            painted = image[:, :, 0] > 0
            if not people:
                continue
            record = dict(people=people, crowds=unsure, size=(SIDE, SIDE))
            wanted = coco_people.targets(record, STILL, SIDE)
            ys, xs = np.nonzero(painted)
            points = np.concatenate(people[0])
            np.testing.assert_allclose(np.r_[points.min(0), points.max(0)],
                                       [xs.min(), ys.min(), xs.max() + 1, ys.max() + 1], atol=2)
            if painted.sum() > 3000:
                share = wanted["mask"].sum() * coco_people.MASK_STRIDE ** 2 / painted.sum()
                self.assertTrue(0.8 < share < 1.25, share)

    def test_the_nearer_person_hides_the_farther_one(self):
        view = np.full((SIDE, SIDE, 3), 90, np.uint8)
        overlapped = 0
        for seed in range(40):
            _, people, unsure = compose(view, [block(200, 200), block(200, 200)], np.random.default_rng(seed))
            masks = []
            for person in people:
                masks.append(coco_people.targets(dict(people=[person], crowds=[], size=(SIDE, SIDE)),
                                                 STILL, SIDE)["mask"][0] > 0)
            if len(masks) == 2:
                # Outlines may touch along the shared edge but never share a body.
                self.assertLess((masks[0] & masks[1]).sum(), 0.12 * min(m.sum() for m in masks) + 12)
            overlapped += len(unsure)
        self.assertGreater(overlapped, 0)

    def test_held_out_versions_never_reach_training(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "a.json").write_text(json.dumps([dict(file=f"{v}.png", version=v) for v in (1, 2, 3, 4)]))
            self.assertEqual([r["version"] for r in load_cutouts(folder)], [1, 2, 3])
            self.assertEqual([r["version"] for r in load_cutouts(folder, held_out=True)], [4])

    def test_composed_views_are_repeatable_and_carry_people_or_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            place, person = str(Path(folder) / "place.png"), str(Path(folder) / "person.png")
            cv2.imwrite(place, np.full((200, 300, 3), 80, np.uint8))
            cv2.imwrite(person, block())
            empty = dict(file=place, size=(300, 200), people=[], crowds=[])
            data = coco_people.People([empty] * 40, SIDE, 3, 0.3, [empty], [dict(file=person)], composed=1.0)
            views = [data[i] for i in range(40)]
            again = data[7]
        self.assertTrue((views[7][0] == again[0]).all() and (views[7][1]["mask"] == again[1]["mask"]).all())
        filled = sum(bool(w["mask"].any()) for _, w in views)
        self.assertTrue(15 < filled < 36, filled)
        with self.assertRaises(ValueError):
            coco_people.People([empty], SIDE, 3, 0.3, composed=0.5)


if __name__ == "__main__":
    unittest.main()
