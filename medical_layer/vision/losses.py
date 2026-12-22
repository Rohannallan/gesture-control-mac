"""What the people network is asked to get right."""

import torch
from torch.nn import functional as F

from .person_net import to_boxes


def centre_loss(logits, wanted, counted):
    """Focal loss: cells close to a true centre are punished less for firing."""
    score = logits.sigmoid().clamp(1e-5, 1 - 1e-5)
    hit = (wanted == 1).float() * counted
    miss = (1 - hit) * counted
    loss = hit * (1 - score) ** 2 * score.log() + miss * (1 - wanted) ** 4 * score ** 2 * (1 - score).log()
    return -loss.sum() / hit.sum().clamp(min=1)


def box_loss(distances, wanted, owned):
    """Generalised IoU on the cells that belong to a person, weighted so every cell counts the same."""
    a, b = to_boxes(distances), to_boxes(wanted)
    shared = (torch.minimum(a[:, 2:], b[:, 2:]) - torch.maximum(a[:, :2], b[:, :2])).clamp(min=0).prod(1, keepdim=True)
    around = (torch.maximum(a[:, 2:], b[:, 2:]) - torch.minimum(a[:, :2], b[:, :2])).clamp(min=0).prod(1, keepdim=True)
    union = ((a[:, 2:] - a[:, :2]).prod(1, keepdim=True) + (b[:, 2:] - b[:, :2]).prod(1, keepdim=True) - shared)
    giou = shared / union.clamp(min=1e-6) - (around - union) / around.clamp(min=1e-6)
    return ((1 - giou) * owned).sum() / owned.sum().clamp(min=1)


def mask_loss(logits, wanted, counted):
    """Per-pixel error plus a share-of-outline term, so small people are not drowned by background."""
    pixel = (F.binary_cross_entropy_with_logits(logits, wanted, reduction="none") * counted).sum() / \
        counted.sum().clamp(min=1)
    score = logits.sigmoid() * counted
    wanted = wanted * counted
    dice = 1 - (2 * (score * wanted).sum() + 1) / (score.sum() + wanted.sum() + 1)
    return pixel + dice


def total(outputs, wanted):
    centre, distances, mask = outputs
    parts = dict(centre=centre_loss(centre, wanted["centre"], wanted["counted"]),
                 box=box_loss(distances, wanted["distances"], wanted["owned"]),
                 mask=mask_loss(mask, wanted["mask"], wanted["mask_counted"]))
    return parts["centre"] + 2 * parts["box"] + parts["mask"], parts
