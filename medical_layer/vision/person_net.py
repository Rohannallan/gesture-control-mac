"""One network, two answers: where each person is, and which pixels are people rather than the place."""

import torch
from torch import nn
from torch.nn import functional as F

BOX_STRIDE = 8
MASK_STRIDE = 4
INPUT_MULTIPLE = 32


def conv(inputs, outputs, kernel=3, stride=1):
    return nn.Sequential(nn.Conv2d(inputs, outputs, kernel, stride, kernel // 2, bias=False),
                         nn.BatchNorm2d(outputs), nn.SiLU(inplace=True))


class Residual(nn.Module):
    def __init__(self, width):
        super().__init__()
        self.body = nn.Sequential(conv(width, width // 2, 1), conv(width // 2, width))

    def forward(self, x):
        return x + self.body(x)


class PersonNet(nn.Module):
    """A residual backbone, a feature pyramid, then a centre, a box and an outline head."""

    def __init__(self, widths=(32, 64, 128, 256, 384), depths=(1, 2, 3, 2), neck=96):
        super().__init__()
        self.stem = conv(3, widths[0], stride=2)
        self.stages = nn.ModuleList(
            nn.Sequential(conv(a, b, stride=2), *(Residual(b) for _ in range(n)))
            for a, b, n in zip(widths[:-1], widths[1:], depths, strict=True))
        self.sides = nn.ModuleList(nn.Conv2d(w, neck, 1) for w in widths[1:])
        self.blends = nn.ModuleList(conv(neck, neck) for _ in widths[1:])
        self.centre = nn.Sequential(conv(neck, neck), nn.Conv2d(neck, 1, 1))
        self.box = nn.Sequential(conv(neck, neck), nn.Conv2d(neck, 4, 1))
        self.mask = nn.Sequential(conv(neck, neck // 2), nn.Conv2d(neck // 2, 1, 1))
        nn.init.constant_(self.centre[-1].bias, -4.0)  # nearly every cell is empty at the start

    def forward(self, x):
        x = self.stem(x)
        levels = []
        for stage in self.stages:
            x = stage(x)
            levels.append(x)
        x = None
        outputs = []
        for level, side, blend in zip(reversed(levels), reversed(self.sides), reversed(self.blends), strict=True):
            y = side(level)
            x = blend(y if x is None else y + F.interpolate(x, scale_factor=2.0, mode="nearest"))
            outputs.append(x)
        fine, finest = outputs[-2:]  # strides 8 and 4
        # Distances from the cell to left, top, right and bottom, in input pixels.
        return self.centre(fine), F.softplus(self.box(fine)) * BOX_STRIDE, self.mask(finest)


def cell_centres(height, width, device=None):
    y, x = torch.meshgrid(torch.arange(height, device=device), torch.arange(width, device=device), indexing="ij")
    return (torch.stack((x, y)).float() + 0.5) * BOX_STRIDE


def to_boxes(distances):
    """(N, 4, H, W) distances to (N, 4, H, W) left, top, right, bottom."""
    at = cell_centres(*distances.shape[-2:], distances.device)
    return torch.cat((at - distances[:, :2], at + distances[:, 2:]), 1)


def overlap(a, b):
    """IoU of every box in a with every box in b."""
    low, high = torch.maximum(a[:, None, :2], b[None, :, :2]), torch.minimum(a[:, None, 2:], b[None, :, 2:])
    shared = (high - low).clamp(min=0).prod(2)
    area = [(x[:, 2:] - x[:, :2]).clamp(min=0).prod(1) for x in (a, b)]
    return shared / (area[0][:, None] + area[1][None] - shared).clamp(min=1e-6)


def decode(centre_logits, distances, size, *, score, nms, limit=200):
    """People in each picture as (boxes, scores), clipped to size (width, height), best first."""
    scores = centre_logits.sigmoid()
    peaks = scores * (scores == F.max_pool2d(scores, 3, 1, 1))
    boxes = to_boxes(distances)
    results = []
    for peak, box in zip(peaks.cpu(), boxes.cpu(), strict=True):
        values, order = peak.flatten().topk(min(limit, peak.numel()))
        order = order[values >= score]
        found, values = box.flatten(1)[:, order].T.clone(), values[values >= score]
        found[:, 0::2] = found[:, 0::2].clamp(0, size[0])
        found[:, 1::2] = found[:, 1::2].clamp(0, size[1])
        ious, kept = overlap(found, found), []
        for i in range(len(found)):
            solid = found[i, 2] > found[i, 0] and found[i, 3] > found[i, 1]
            if solid and not any(ious[i, j] > nms for j in kept):
                kept.append(i)
        results.append((found[kept], values[kept]))
    return results
