"""COCO people with outlines, limited to photos whose licence allows commercial use, turned and cropped for training."""

import json
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import torch

from .compose import compose, read_cutout
from .person_net import BOX_STRIDE, MASK_STRIDE

PERSON = 1
# Creative Commons Attribution, and "no known copyright restrictions". Share-alike,
# no-derivatives and non-commercial photos stay out of weights that are meant to ship.
CLEARED_LICENCES = {4, 7}
# COCO categories that show a room, a street or a vehicle, and the food close-ups that do not.
PLACE_THINGS = {*range(2, 12), 13, 14, 15, 62, 63, 64, 65, 70, 72, 78, 79, 81, 82}
FOOD = set(range(52, 62))
MIN_SIDE = 4          # input pixels: a smaller person has no usable box at this input size
MIN_VISIBLE = 0.30    # part of the box that must survive the crop


def load(root, split, licences=None):
    """One record per picture: file, size, people as polygons, crowd areas. Pictures without people are kept."""
    root = Path(root)
    data = json.loads((root / "annotations" / f"instances_{split}2017.json").read_text())
    people, crowds, things = defaultdict(list), defaultdict(list), defaultdict(set)
    for a in data["annotations"]:
        things[a["image_id"]].add(a["category_id"])
        if a["category_id"] == PERSON:
            if a["iscrowd"]:
                x, y, w, h = a["bbox"]
                crowds[a["image_id"]].append(np.float32([[x, y], [x + w, y], [x + w, y + h], [x, y + h]]))
            else:
                people[a["image_id"]].append([np.float32(p).reshape(-1, 2) for p in a["segmentation"]])
    return [dict(id=i["id"], file=str(root / f"{split}2017" / i["file_name"]), size=(i["width"], i["height"]),
                 people=people[i["id"]], crowds=crowds[i["id"]], things=things[i["id"]])
            for i in sorted(data["images"], key=lambda i: i["id"]) if licences is None or i["license"] in licences]


def empty_places(records):
    """Pictures of somewhere a person could be, with nobody labelled in them."""
    return [r for r in records if not r["people"] and not r["crowds"] and
            r["things"] & PLACE_THINGS and not r["things"] & FOOD]


def fit(size, side):
    """The transform that fits a whole picture in a square, centred."""
    scale = side / max(size)
    return np.float32([[scale, 0, (side - scale * size[0]) / 2], [0, scale, (side - scale * size[1]) / 2]])


def random_view(size, side, rng, turn):
    """A random zoom, shift and mirror. With chance `turn`, any rotation, so bodies lie at every angle."""
    angle = rng.uniform(-180, 180) if rng.random() < turn else rng.uniform(-8, 8)
    scale = side / max(size) * rng.uniform(0.6, 1.8)
    matrix = cv2.getRotationMatrix2D((size[0] / 2, size[1] / 2), angle, scale)
    slack = np.maximum(0, np.array(size) * scale - side) / 2 + side * 0.1
    matrix[:, 2] += side / 2 - np.array(size) / 2 + rng.uniform(-slack, slack)
    if rng.random() < 0.5:
        matrix[0] = -matrix[0]
        matrix[0, 2] += side
    return np.float32(matrix)


def move(points, matrix):
    return points @ matrix[:, :2].T + matrix[:, 2]


def targets(record, matrix, side):
    """Centre map, box distances, which cells carry a box, person pixels, and which cells count."""
    cells, fine = side // BOX_STRIDE, side // MASK_STRIDE
    centre = np.zeros((cells, cells), np.float32)
    distances = np.zeros((4, cells, cells), np.float32)
    owned = np.zeros((cells, cells), np.float32)
    counted = np.ones((cells, cells), np.uint8)
    mask, mask_counted = np.zeros((fine, fine), np.uint8), np.ones((fine, fine), np.uint8)
    for area in record["crowds"]:
        area = move(area, matrix)
        cv2.fillPoly(counted, [np.round(area / BOX_STRIDE).astype(np.int32)], 0)
        cv2.fillPoly(mask_counted, [np.round(area / MASK_STRIDE).astype(np.int32)], 0)
    boxes = []
    for polygons in record["people"]:
        moved = [move(p, matrix) for p in polygons]
        cv2.fillPoly(mask, [np.round(p / MASK_STRIDE - 0.5).astype(np.int32) for p in moved], 1)
        points = np.concatenate(moved)
        full = np.concatenate((points.min(0), points.max(0)))
        box = full.clip(0, side)
        width, height = box[2:] - box[:2]
        if width <= 0 or height <= 0:
            continue
        if min(width, height) < MIN_SIDE or width * height < MIN_VISIBLE * np.prod(full[2:] - full[:2]):
            # Too small or too cut off to ask for, so the network is not punished there either.
            x, y, right, bottom = (box / BOX_STRIDE).astype(int)
            counted[y:bottom + 1, x:right + 1] = 0
            continue
        boxes.append(box)
    # Largest first: where two people share a cell, the smaller one in front keeps it.
    boxes.sort(key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))
    grid = (np.arange(cells) + 0.5) * BOX_STRIDE
    for box in boxes:
        middle, extent = (box[:2] + box[2:]) / 2, box[2:] - box[:2]
        sigma = np.maximum(extent * 0.10, BOX_STRIDE * 0.45)
        x, y = np.minimum((middle / BOX_STRIDE).astype(int), cells - 1)
        bump = np.exp(-((grid[None] - grid[x]) ** 2 / (2 * sigma[0] ** 2) +
                        (grid[:, None] - grid[y]) ** 2 / (2 * sigma[1] ** 2)))
        centre = np.maximum(centre, bump.astype(np.float32))
        counted[y, x] = 1
        near = bump > 0.6
        for k, edge in enumerate((grid[None] - box[0], grid[:, None] - box[1],
                                  box[2] - grid[None], box[3] - grid[:, None])):
            distances[k][near] = np.broadcast_to(edge, near.shape)[near]
        owned[near] = (distances.min(0) > 0)[near]
    return dict(centre=centre[None], distances=distances, owned=owned[None], counted=counted[None].astype(np.float32),
                mask=mask[None].astype(np.float32), mask_counted=mask_counted[None].astype(np.float32),
                boxes=np.float32(boxes).reshape(-1, 4))


def picture(image, matrix, side):
    return cv2.warpAffine(image, matrix, (side, side), flags=cv2.INTER_LINEAR, borderValue=(114, 114, 114))


def as_input(image):
    """BGR bytes to the network's input: RGB from 0 to 1, channels first."""
    return torch.from_numpy(np.ascontiguousarray(image[:, :, ::-1].transpose(2, 0, 1))).float() / 255


def weather(image, rng):
    """Dim light, contrast, grey cameras, blur and heavy compression."""
    image = image.astype(np.float32) * rng.uniform(0.35, 1.3)
    image = (image - image.mean()) * rng.uniform(0.6, 1.3) + image.mean()
    image = image.clip(0, 255).astype(np.uint8)
    if rng.random() < 0.15:
        image = cv2.cvtColor(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    if rng.random() < 0.2:
        image = cv2.GaussianBlur(image, (0, 0), rng.uniform(0.4, 1.5))
    if rng.random() < 0.3:
        _, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(20, 70))])
        image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    return image


class People(torch.utils.data.Dataset):
    """Training views. The seed, the epoch and the picture fix every random choice.

    With chance `composed`, a view is an empty place instead: left empty a third of the time,
    otherwise with one to three rendered people in it. An epoch keeps the same length either way.
    """

    def __init__(self, records, side, seed, turn, places=(), cutouts=(), composed=0.0):
        if composed and not (places and cutouts):
            raise ValueError("composed views need empty places and rendered people")
        self.records, self.side, self.seed, self.turn, self.epoch = records, side, seed, turn, 0
        self.places, self.cutouts, self.composed = places, cutouts, composed

    def __len__(self):
        return len(self.records)

    def __getitem__(self, i):
        rng = np.random.default_rng((self.seed, self.epoch, i))
        empty = rng.random() < self.composed
        record = self.places[rng.integers(len(self.places))] if empty else self.records[i]
        image = cv2.imread(record["file"])
        if image is None:
            raise ValueError(f"cannot read {record['file']}")
        matrix = random_view(record["size"], self.side, rng, 0.0 if empty else self.turn)
        view = picture(image, matrix, self.side)
        if empty:
            count = rng.integers(1, 4) if rng.random() < 2 / 3 else 0
            chosen = [read_cutout(self.cutouts[k]) for k in rng.integers(len(self.cutouts), size=count)]
            view, people, unsure = compose(view, chosen, rng)
            record = dict(people=people, crowds=unsure)
            matrix = np.float32([[1, 0, 0], [0, 1, 0]])
        view = as_input(weather(view, rng))
        wanted = targets(record, matrix, self.side)
        del wanted["boxes"]
        return view, {k: torch.from_numpy(v) for k, v in wanted.items()}
