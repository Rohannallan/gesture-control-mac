"""The floor, as one camera sees it: the camera's height, its tilt and its lens, from people walking.

    .venv/bin/python -m emergency.floor datasets/2026-12-09-living-down-01

A camera mounted anywhere sees the floor at an angle. To say how high a body point is above the
floor, the system needs three numbers for that camera: its focal length in pixels, how far it is
tilted down, and its height. A person standing upright is a measuring stick: the feet are on the
floor and the head is about the same height above them wherever they stand. Many such moments,
from people walking across, fix all three (the idea of camera calibration from walking people).

Heights are in units of a standing person's nose height ("head heights"), the unit the fit gives;
a camera 1.8 head heights up is about 2.7 m for a person of 1.6 m. Each person's own standing
height is taken later from their own track (down.py), so a child or a tall adult is measured
against themselves.

Model: a pinhole camera, no roll, its centre at the middle of the picture. Floor flat. A camera
tilted up from level has a negative tilt. When people are seen only near the middle of the picture
the focal length is weakly fixed; the fit then leans on a usual webcam lens (FLOOR_PRIOR_FOV_DEG)
and says so in its quality.

Written per camera as floor-CAMERA.json beside the take's tracks:
    {"format": "emergency-floor/1", "camera": ..., "size": [w, h], "focal": f, "tilt_deg": t,
     "height": h, "samples": n, "error": e}
error: the middle head-position miss, as a share of the person's height in the picture.
"""

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

from gesture_control.config import (FLOOR_MIN_SAMPLES, FLOOR_PRIOR_FOV_DEG, FLOOR_STRAIGHT_KNEE_DEG,
                                    FLOOR_UPRIGHT_LEAN_DEG, PEOPLE_KEYPOINT_SCORE)

FORMAT = "emergency-floor/1"
NOSE, L_SHOULDER, R_SHOULDER, L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANKLE, R_ANKLE = 0, 5, 6, 11, 12, 13, 14, 15, 16
_EVERY_S = 0.5  # one standing sample per person per half second, so a person standing still does not outweigh the rest


@dataclass(frozen=True)
class Floor:
    width: int
    height: int
    focal: float
    tilt: float  # radians, down is positive
    camera_height: float  # head heights

    def _t(self, v):
        return (v - self.height / 2) / self.focal

    def floor_distance(self, v):
        """How far along the floor, ahead of the camera, a floor point at picture row v is; None at
        or above the horizon."""
        t, cos, sin = self._t(v), math.cos(self.tilt), math.sin(self.tilt)
        below = t * cos + sin
        if below <= 1e-6:
            return None
        return self.camera_height * (cos - t * sin) / below

    def height_above(self, v, distance):
        """Height above the floor of a point at picture row v that is `distance` ahead of the camera."""
        t, cos, sin = self._t(v), math.cos(self.tilt), math.sin(self.tilt)
        if cos - t * sin <= 1e-6:
            return None
        return self.camera_height - distance * (t * cos + sin) / (cos - t * sin)

    def to_picture(self, across, up, ahead):
        """The picture point (u, v) of a point `across` to the right, `up` above the floor, `ahead`."""
        down = self.camera_height - up
        cos, sin = math.cos(self.tilt), math.sin(self.tilt)
        depth = ahead * cos + down * sin
        return (self.width / 2 + self.focal * across / depth,
                self.height / 2 + self.focal * (down * cos - ahead * sin) / depth)

    def to_json(self, camera, samples, error):
        return {"format": FORMAT, "camera": camera, "size": [self.width, self.height],
                "focal": round(self.focal, 2), "tilt_deg": round(math.degrees(self.tilt), 2),
                "height": round(self.camera_height, 3), "samples": samples, "error": round(error, 4)}

    @classmethod
    def from_json(cls, data):
        if data.get("format") != FORMAT:
            raise ValueError(f"not a {FORMAT} file")
        width, height = data["size"]
        return cls(width, height, data["focal"], math.radians(data["tilt_deg"]), data["height"])


def _seen(points, index):
    return points[index][2] > PEOPLE_KEYPOINT_SCORE


def _mean(points, indices):
    seen = [points[index] for index in indices if _seen(points, index)]
    if not seen:
        return None
    return (sum(point[0] for point in seen) / len(seen), sum(point[1] for point in seen) / len(seen))


def _angle(a, b, c):
    """The angle at b, in degrees."""
    first, second = np.subtract(a[:2], b[:2]), np.subtract(c[:2], b[:2])
    norm = np.linalg.norm(first) * np.linalg.norm(second)
    if norm == 0:
        return 0.0
    return math.degrees(math.acos(float(np.clip(np.dot(first, second) / norm, -1, 1))))


def upright_sample(points, size):
    """(foot u, foot v, nose u, nose v) when the body points show a person standing straight, else None.

    Standing: nose, a hip, a knee and an ankle seen, in that order down the picture, the seen legs
    straight (FLOOR_STRAIGHT_KNEE_DEG or more at the knee), the trunk within FLOOR_UPRIGHT_LEAN_DEG
    of the picture's vertical, and the body not cut by the picture's top or bottom edge."""
    if not _seen(points, NOSE):
        return None
    hip, knee, foot = _mean(points, (L_HIP, R_HIP)), _mean(points, (L_KNEE, R_KNEE)), _mean(points, (L_ANKLE, R_ANKLE))
    shoulder = _mean(points, (L_SHOULDER, R_SHOULDER))
    if hip is None or knee is None or foot is None or shoulder is None:
        return None
    nose = points[NOSE]
    if not nose[1] < shoulder[1] < hip[1] < knee[1] < foot[1]:
        return None
    for h, k, a in ((L_HIP, L_KNEE, L_ANKLE), (R_HIP, R_KNEE, R_ANKLE)):
        if all(_seen(points, index) for index in (h, k, a)) and _angle(points[h], points[k], points[a]) < FLOOR_STRAIGHT_KNEE_DEG:
            return None
    lean = math.degrees(math.atan2(abs(hip[0] - shoulder[0]), hip[1] - shoulder[1]))
    if lean > FLOOR_UPRIGHT_LEAN_DEG:
        return None
    edge = 0.01 * size[1]
    if nose[1] < edge or foot[1] > size[1] - edge:
        return None
    return foot[0], foot[1], nose[0], nose[1]


def _misses(params, samples, size):
    focal, tilt, camera_height = params
    floor = Floor(size[0], size[1], focal, tilt, camera_height)
    misses = []
    for foot_u, foot_v, nose_u, nose_v in samples:
        tall = foot_v - nose_v
        ahead = floor.floor_distance(foot_v)
        if ahead is None or ahead <= 0:
            misses += [10.0, 10.0]
            continue
        depth = ahead * math.cos(tilt) + camera_height * math.sin(tilt)
        across = (foot_u - size[0] / 2) * depth / focal
        u, v = floor.to_picture(across, 1.0, ahead)
        misses += [(u - nose_u) / tall, (v - nose_v) / tall]
    return np.array(misses)


def fit(samples, size):
    """(Floor, error) from standing samples, or None when there are fewer than FLOOR_MIN_SAMPLES."""
    if len(samples) < FLOOR_MIN_SAMPLES:
        return None
    prior = size[0] / 2 / math.tan(math.radians(FLOOR_PRIOR_FOV_DEG / 2))
    best = None
    for tilt_deg in (-10, 5, 20, 40, 60):
        for camera_height in (0.6, 1.0, 1.6):
            start = (prior, math.radians(tilt_deg), camera_height)
            result = least_squares(
                lambda params: np.append(_misses(params, samples, size), 0.05 * math.log(params[0] / prior)),
                start, bounds=([0.3 * size[0], math.radians(-45), 0.2], [4 * size[0], math.radians(89), 6]),
                loss="soft_l1", f_scale=0.05)
            if best is None or result.cost < best.cost:
                best = result
    focal, tilt, camera_height = best.x
    misses = _misses(best.x, samples, size).reshape(-1, 2)
    return Floor(size[0], size[1], focal, tilt, camera_height), float(np.median(np.hypot(misses[:, 0], misses[:, 1])))


def samples_from_tracks(frames, size):
    """Standing samples from a tracks file's frames: at most one per person per half second."""
    samples, last = [], {}
    for frame in frames:
        now = frame["timestamp_ns"] / 1e9
        for person in frame["people"]:
            if person["points"] is None or now - last.get(person["track"], -1e9) < _EVERY_S:
                continue
            sample = upright_sample(person["points"], size)
            if sample is not None:
                samples.append(sample)
                last[person["track"]] = now
    return samples


def main(argv=None):
    from emergency.track_take import read_tracks

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("take", type=Path)
    args = parser.parse_args(argv)
    manifest = json.loads((args.take / "manifest.json").read_text(encoding="utf-8"))
    for camera in manifest["cameras"]:
        label, size = camera["label"], tuple(camera["size"])
        tracks = args.take / f"tracks-{label}.jsonl"
        if not tracks.exists():
            print(f"{label}: no tracks yet; run emergency.track_take first")
            continue
        samples = samples_from_tracks(read_tracks(tracks)[1], size)
        found = fit(samples, size)
        if found is None:
            print(f"{label}: only {len(samples)} standing moments with the feet in view; "
                  f"{FLOOR_MIN_SAMPLES} are needed. Walk across where the camera sees the floor.")
            continue
        floor, error = found
        (args.take / f"floor-{label}.json").write_text(json.dumps(floor.to_json(label, len(samples), error)) + "\n")
        fov = math.degrees(2 * math.atan(size[0] / 2 / floor.focal))
        print(f"{label}: {len(samples)} standing moments; camera {floor.camera_height:.2f} head heights up, "
              f"tilted {math.degrees(floor.tilt):.0f} degrees down, lens {fov:.0f} degrees across; "
              f"head miss {error:.1%} of a person's height")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
