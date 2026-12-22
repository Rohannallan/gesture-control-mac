"""Training that can stop and carry on, and a package that holds only what may leave this Mac."""

import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np
import torch

from medical_layer.vision import coco_people, pack_training, train_people

SETTINGS = dict(side=64, epochs=3, batch=2, rate=1e-3, seed=3, turn=0.3, composed=0.0, workers=0, device="cpu")


class Remote(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def photos(self):
        """Cleared photos 0 to 3 with a person, 4 an empty room; 5 a person without clearance; 6 nothing useful."""
        coco = self.root / "coco"
        (coco / "annotations").mkdir(parents=True)
        (coco / "train2017").mkdir()
        rng = np.random.default_rng(0)
        images, rows = [], []
        for n in range(7):
            cv2.imwrite(str(coco / "train2017" / f"{n}.png"), rng.integers(0, 255, (64, 64, 3), np.uint8))
            images.append(dict(id=n, file_name=f"{n}.png", width=64, height=64, license=1 if n == 5 else 4))
            if n != 6:
                rows.append(dict(image_id=n, category_id=62 if n == 4 else 1, iscrowd=0, bbox=[10, 10, 30, 40],
                                 segmentation=[[10, 10, 40, 10, 40, 50, 10, 50]]))
        (coco / "annotations/instances_train2017.json").write_text(
            json.dumps(dict(images=images, annotations=rows, categories=[], licenses=[])))
        return coco

    def test_a_stopped_run_carries_on_to_exactly_the_same_weights(self):
        records = [r for r in coco_people.load(self.photos(), "train", {4}) if r["people"]]
        whole, stopped = self.root / "whole", self.root / "stopped"
        whole.mkdir()
        stopped.mkdir()
        with mock.patch("builtins.print"):
            train_people.train(records, [], [], whole, **SETTINGS)
        with mock.patch("builtins.print", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            train_people.train(records, [], [], stopped, **SETTINGS)
        self.assertEqual(len(torch.load(stopped / "state.pt", weights_only=True)["log"]), 1)
        with mock.patch("builtins.print"):
            _, log = train_people.train(records, [], [], stopped, **SETTINGS)
        self.assertEqual([r["epoch"] for r in log], [1, 2, 3])
        a, b = (torch.load(f / "people.pt", weights_only=True) for f in (whole, stopped))
        self.assertTrue(all(torch.equal(a[k], b[k]) for k in a))

    def test_half_precision_trains_and_keeps_full_precision_weights(self):
        records = [r for r in coco_people.load(self.photos(), "train", {4}) if r["people"]]
        out = self.root / "half"
        out.mkdir()
        with mock.patch("builtins.print"):
            net, log = train_people.train(records, [], [], out, **SETTINGS, half=True)
        self.assertEqual(len(log), 3)
        self.assertTrue(all(p.dtype == torch.float32 and torch.isfinite(p).all() for p in net.parameters()))

    def test_the_package_holds_only_cleared_photos_training_people_and_code(self):
        coco, cutouts = self.photos(), self.root / "cutouts"
        cutouts.mkdir()
        for version in (1, 4):
            (cutouts / f"v{version}.png").write_bytes(b"picture")
            (cutouts / f"v{version}.json").write_text(json.dumps([dict(file=f"v{version}.png", version=version)]))
        pack_training.pack(coco, cutouts, self.root / "pack.tar")
        with tarfile.open(self.root / "pack.tar") as tar:
            names = tar.getnames()
            tar.extractall(self.root / "there", filter="data")
            self.assertTrue(all(not m.uname and not m.mtime for m in tar.getmembers()))
        data = sorted(n for n in names if not n.startswith("medical_layer/"))
        self.assertEqual(data, ["coco/annotations/instances_train2017.json", *(f"coco/train2017/{n}.png" for n in range(5)),
                                "cutouts/people.json", "cutouts/v1.png"])
        self.assertEqual(len(names) - len(data), len(pack_training.CODE))

        def ids(root):
            records = coco_people.load(root, "train", coco_people.CLEARED_LICENCES)
            return [r["id"] for r in records if r["people"]], [r["id"] for r in coco_people.empty_places(records)]
        self.assertEqual(ids(self.root / "there/coco"), ids(coco))


if __name__ == "__main__":
    unittest.main()
