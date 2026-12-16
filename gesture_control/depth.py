"""A hand's 21 points in 3D from any number of cameras: each camera's own layer, and the layers made into one.

One camera's layer. It sees in which direction each point lies. How far away they are follows from the hand's
shape in cm, which the hand model gives: there is one place and turn at which a hand of that shape makes that
picture (`layer`, by least squares over the 21 points).

How wrong a layer is. Across its lines of sight by so many pixels, which is little. Along them by much more: an
error that the whole hand shares, as its size is only known so well, and one of each point's own. That makes a
63 by 63 covariance, long and thin along the camera's lines of sight.

The layers made into one. Each counts by the inverse of its covariance, for all points at once (generalised least
squares: for errors of this kind no unbiased linear combination has a smaller variance). Cameras that look from
different sides are sure of different directions, so together they are surer than either. Where two lines of sight
cross is the case in which nothing is known along them.

Whether to believe it. How far the layers are from each other, measured in their own covariances, is 1 on average
if the errors are as stated (`Hand3D.disagree`, chi-square over its 63 degrees of freedom).

The errors (DEPTH_ERRORS) were found by maximum likelihood from recordings, not chosen. The workshop uses this only
while he has it switched on (the key D): on recordings it is as good as crossed lines of sight, not clearly better.
"""

from dataclasses import dataclass

import cv2
import numpy as np

from gesture_control.config import DEPTH_ERRORS

_N = 21


@dataclass(frozen=True)
class Layer:
    """One camera's own reading of a hand, in the common frame: cm from the Mac's camera."""

    points: np.ndarray  # 21 x 3
    covariance: np.ndarray  # 63 x 63
    distance: float  # from this camera to the middle of the hand


@dataclass(frozen=True)
class Hand3D:
    points: np.ndarray  # 21 x 3
    covariance: np.ndarray  # 63 x 63
    disagree: float  # about 1 when the layers agree as well as their errors say; None from one layer

    def error(self, point):
        """The standard error of one point's place, in cm."""
        at = slice(3 * point, 3 * point + 3)
        return float(np.sqrt(np.trace(self.covariance[at, at])))


def layer(hand, width, height, focal, camera, turn=np.eye(3), shift=np.zeros(3)):
    """The Layer of `camera`, or None without a 3D hand. `focal` is in picture heights; a point p of the common
    frame is at `turn` p + `shift` for this camera."""
    if hand.world_landmarks is None:
        return None
    seen = np.array([((p.x - 0.5) * width / height, p.y - 0.5) for p in hand.image_landmarks])
    shape = np.array([(p.x, p.y, p.z) for p in hand.world_landmarks]) * 100
    size = np.linalg.norm(shape[9] - shape[0])
    across = np.linalg.norm(seen[9] - seen[0])
    start = np.array((0.0, 0.0, focal * size / max(across, 1e-3)))  # the hand model's axes are near the camera's
    found, turned, moved = cv2.solvePnP(shape, seen, np.diag((focal, focal, 1.0)), None, np.zeros(3), start, True,
                                        cv2.SOLVEPNP_ITERATIVE)
    if not found:
        return None
    solid = shape @ cv2.Rodrigues(turned)[0].T + moved.ravel()
    lines = np.column_stack((seen / focal, np.ones(_N)))
    lines /= np.linalg.norm(lines, axis=1)[:, None]
    along = (solid * lines).sum(axis=1)
    if along.min() <= 1.0:
        return None
    pixel, whole, each = DEPTH_ERRORS[camera]
    lines_here = lines @ turn  # the lines of sight in the common frame
    covariance = np.einsum("ia,ij,jb->iajb", lines_here, each ** 2 * np.eye(_N) + whole ** 2, lines_here)
    i = np.arange(_N)
    sideways = np.eye(3) - np.einsum("ia,ib->iab", lines_here, lines_here)
    covariance[i, :, i, :] += (pixel * along / focal)[:, None, None] ** 2 * sideways
    return Layer((lines * along[:, None] - shift) @ turn, covariance.reshape(3 * _N, 3 * _N), float(along.mean()))


def together(layers):
    """The Hand3D of the Layers of one hand, however many cameras they come from."""
    weights = [np.linalg.inv(one.covariance) for one in layers]
    covariance = np.linalg.inv(sum(weights))
    points = covariance @ sum(weight @ one.points.ravel() for weight, one in zip(weights, layers))
    if len(layers) == 1:
        return Hand3D(points.reshape(_N, 3), covariance, None)
    off = [one.points.ravel() - points for one in layers]
    disagree = sum(float(o @ weight @ o) for o, weight in zip(off, weights)) / (3 * _N * (len(layers) - 1))
    return Hand3D(points.reshape(_N, 3), covariance, disagree)
