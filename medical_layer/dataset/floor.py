"""Offline sampling of reviewed planar floor footprints on a shared metric grid."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from .. import config
from .labels import identifier, require
from .site import GRID, SiteHistory, VERSION

FORMAT = "floor-samples-01"


def hull(points):
    return cv2.convexHull(np.float32(points))


def project(matrix, xy):
    homogeneous = xy @ matrix[:, :2].T + matrix[:, 2]
    depth = homogeneous[:, 2:]
    require(np.isfinite(homogeneous).all() and ((depth > 0).all() or (depth < 0).all()),
            "floor crosses the projection horizon")
    return homogeneous[:, :2] / depth


def calibrate(view, size):
    """Rows contain x and y in metres followed by u and v in source pixels."""
    require(view["review"] == "confirmed", "unreviewed floor")
    return check_geometry(view, size)


def check_geometry(view, size):
    """Check a proposed geometry. Passing does not confirm a floor or its scale."""
    require(len(size) == 2 and all(type(n) is int and n > 0 for n in size), "invalid image size")
    fit, check = (np.asarray(view[k], dtype=np.float64) for k in ("fit", "check"))
    require(fit.ndim == check.ndim == 2 and fit.shape[1] == check.shape[1] == 4
            and len(fit) >= 4 and len(check) >= config.FLOOR_CHECKS, "missing floor landmarks")
    rows = np.vstack((fit, check))
    require(np.isfinite(rows).all(), "nonfinite landmark")
    floor, pixels = rows[:, :2], rows[:, 2:]
    require(len(np.unique(floor, axis=0)) == len(rows) == len(np.unique(pixels, axis=0)),
            "reused landmark")
    require((pixels >= 0).all() and (pixels < size).all(), "landmark outside image")
    require(cv2.contourArea(hull(fit[:, 2:])) >= config.PAIR_AREA * size[0]*size[1],
            "floor landmarks occupy too little of the view")
    footprint = hull(fit[:, :2])
    area = cv2.contourArea(footprint)
    require(area > 0 and cv2.contourArea(hull(check[:, :2])) >= area*config.FLOOR_CHECK_SPREAD,
            "insufficient landmark spread")
    require(all(cv2.pointPolygonTest(footprint, tuple(p), False) >= 0 for p in check[:, :2]),
            "test point outside footprint")
    matrix, _ = cv2.findHomography(fit[:, :2], fit[:, 2:], method=0)
    require(matrix is not None and np.linalg.matrix_rank(matrix) == 3, "invalid plane")
    px = np.linalg.norm(project(matrix, floor) - pixels, axis=1)
    metres = np.linalg.norm(project(np.linalg.inv(matrix), pixels) - floor, axis=1)
    require(px.max() <= config.FLOOR_ERROR_PX and metres.max() <= config.FLOOR_ERROR_M,
            "landmark error exceeds limits")
    return matrix, footprint, dict(max_px=float(px.max()), max_m=float(metres.max()))


def tile_lookup(view, size, centres, *, geometry=None):
    matrix, footprint, errors = geometry if geometry is not None else calibrate(view, size)
    inside = [i for i, p in enumerate(centres)
              if cv2.pointPolygonTest(footprint, tuple(p), False) >= 0]
    xy = project(matrix, centres[inside])
    require((xy >= 0).all() and (xy < size).all(), "outside camera")
    y_count, x_count = GRID
    x, y = np.floor(xy / size * [x_count, y_count]).astype(int).T
    lookup = np.full(len(centres), -1, dtype=int)
    lookup[inside] = y*x_count + x
    return lookup, errors


def excluded_tiles(tiles):
    return set(tiles["recheck"]) | set(tiles["uncovered"]) | set(tiles["returning"])


class FloorPlan:
    """Precompute each reference separately. Never carry geometry into a new view."""

    def __init__(self, replay, plan):
        require(replay["version"] == VERSION and tuple(replay["grid"]) == GRID
                and replay["clock"] == "shared_recorder_monotonic", "incompatible replay")
        require(identifier(plan["take"]) and plan["take"] == replay["take"]
                and identifier(plan["floor"]), "wrong take or floor")
        cols, rows = plan["grid"]
        step = plan["cell_m"]
        require(all(type(n) is int and n > 0 for n in (cols, rows))
                and type(step) in (int, float) and np.isfinite(step) and step > 0, "invalid grid")
        self.context = dict(format=FORMAT, take=plan["take"], floor=plan["floor"],
                            grid=[cols, rows], cell_m=step, version=VERSION)
        centres = (np.indices((rows, cols))[::-1].reshape(2, -1).T + 0.5)*step
        self.history = SiteHistory(replay["streams"])
        self.membership = {}
        membership = plan.get("membership", {})
        require(set(membership) <= set(replay["streams"]), "unknown installation camera")
        for camera in replay["streams"]:
            # A reinstalled or replaced camera receives a fresh key.
            joined, removed = membership.get(camera, (0, None))
            require(type(joined) is int and joined >= 0 and
                    (removed is None or (type(removed) is int and removed > joined)),
                    "invalid camera membership")
            self.membership[camera] = (joined, removed)
        self.views = {}
        self.projections = {}
        self.count = len(centres)
        for view in plan["views"]:
            require("target" not in view, "temporary sheet cannot define installed coverage")
            camera = view["camera"]
            epoch, start = view["epoch"], view["baseline_ns"]
            key = camera, epoch, start
            require(camera in replay["streams"] and type(epoch) is int and epoch > 0
                    and type(start) is int and start >= 0 and key not in self.views,
                    "invalid or duplicate reference")
            require(view["size"] == replay["sizes"][camera], "wrong image size")
            joined, removed = self.membership[camera]
            since = view.get("valid_from_ns", start)
            until = view.get("valid_until_ns")
            require(type(since) is int and joined <= start <= since and
                    (removed is None or since < removed) and
                    (until is None or (type(until) is int and since < until)),
                    "invalid calibration interval")
            geometry = calibrate(view, view["size"])
            matrix, footprint, _ = geometry
            lookup, errors = tile_lookup(view, view["size"], centres, geometry=geometry)
            self.projections[key] = (np.linalg.inv(matrix), footprint, tuple(view["size"]))
            self.views[key] = (lookup, view.get("complete") is True, errors, since, until)

    def snapshot(self, time_ns):
        rows = self.history.snapshot(time_ns)["cameras"]
        potential = np.zeros(self.count, dtype=int)
        stable = np.zeros_like(potential)
        sources = {}
        complete = True
        for name, row in rows.items():
            joined, removed = self.membership[name]
            if time_ns < joined or (removed is not None and time_ns >= removed):
                continue
            source = {k: row.get(k) for k in ("time_ns", "frame", "epoch", "baseline_ns")}
            sources[name] = source
            view = self.views.get((name, row.get("epoch"), row.get("baseline_ns")))
            if row["state"] != "observing" or row.get("tiles") is None or view is None:
                source["status"] = row.get("reason") or (
                    "shifted" if row["state"] == "aligned" else "unverified")
                complete = False
                continue
            lookup, full, errors, since, until = view
            if row["time_ns"] < since or (until is not None and time_ns >= until):
                source["status"] = "unverified"
                complete = False
                continue
            complete &= full
            tiles = row["tiles"]
            excluded = excluded_tiles(tiles)
            mask = lookup >= 0
            ready = mask & ~np.isin(lookup, list(excluded))
            potential += mask
            stable += ready
            source.update(status="sampled", calibration=dict(errors),
                          tiles=lookup[mask].tolist(),
                          footprint=np.flatnonzero(mask).tolist(), stable=np.flatnonzero(ready).tolist())
        # A missing camera or incomplete survey cannot establish an installation blind spot.
        labels = np.where(potential == 0, "blind" if complete and sources else "unknown",
                          np.where(stable == 0, "recheck", np.where(stable == 1, "single", "overlap")))
        return dict(self.context, grid=list(self.context["grid"]), time_ns=time_ns, sources=sources,
                    states=labels.tolist(), potential=potential.tolist(), stable=stable.tolist())

    def measure(self, time_ns, endpoints):
        """Straight-line distance between two reviewed, stationary points on one surveyed plane."""
        require(len(endpoints) == 2, "two floor points required")
        sources = self.snapshot(time_ns)["sources"]
        rows = self.history.snapshot(time_ns)["cameras"]
        samples = []
        for name, u, v in endpoints:
            source = sources.get(name)
            require(source is not None and source["status"] == "sampled", "unverified floor view")
            key = name, source["epoch"], source["baseline_ns"]
            inverse, footprint, size = self.projections[key]
            uv = np.float64([[u, v]])
            require(np.isfinite(uv).all() and (uv >= 0).all() and (uv < size).all(), "invalid pixel")
            x, y = np.floor(uv[0] / size * GRID[::-1]).astype(int)
            tile = int(y*GRID[1]+x)
            tiles = rows[name]["tiles"]
            require(tile not in excluded_tiles(tiles), "point needs review")
            point = project(inverse, uv)[0]
            limit = np.asarray(self.context["grid"])*self.context["cell_m"]
            require((point >= 0).all() and (point <= limit).all() and
                    cv2.pointPolygonTest(footprint, tuple(point), False) >= 0,
                    "outside surveyed floor")
            samples.append(dict(camera=name, source_frame=source["frame"], time_ns=source["time_ns"],
                                epoch=source["epoch"], baseline_ns=source["baseline_ns"],
                                pixel=uv[0].tolist(), tile=tile, xy_m=point.tolist()))
        delta = np.subtract(samples[0]["xy_m"], samples[1]["xy_m"])
        return dict(take=self.context["take"], floor=self.context["floor"], time_ns=time_ns,
                    format=FORMAT, endpoints=samples, metres=float(np.linalg.norm(delta)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("time_ns", type=int)
    parser.add_argument("--point", action="append", nargs=3, metavar=("CAMERA", "U", "V"),
                        help="Supply twice for two checked stationary floor points")
    args = parser.parse_args()
    try:
        floor = FloorPlan(json.loads(args.replay.read_text()), json.loads(args.plan.read_text()))
        if args.point:
            result = floor.measure(args.time_ns, [(c, float(u), float(v)) for c, u, v in args.point])
        else:
            result = floor.snapshot(args.time_ns)
        print(json.dumps(result, allow_nan=False))
    except (ValueError, OSError, KeyError, TypeError, cv2.error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
