"""Draw the label check and validate the exports against their rendered masks."""
import argparse
import json
from math import hypot, isclose
from pathlib import Path

import cv2
import numpy as np

from spec import CAMERAS, FPS, KEYPOINTS, PREVIEWS, SIZE

FONT = cv2.FONT_HERSHEY_SIMPLEX
COLORS = {"whole": (126, 211, 90), "seen": (250, 219, 81),
          "points": (71, 222, 255), "occluded": (78, 145, 255)}
CAMERA_NAMES = ("Desk", "Cupboard", "High corner", "Ceiling fisheye", "Wall CCTV", "Doorway")
EDGES = ((0, 1), (0, 2), (1, 3), (2, 4), (5, 6), (5, 7), (6, 8), (7, 9),
         (8, 10), (5, 11), (6, 12), (11, 12), (11, 13), (12, 14), (13, 15), (14, 16))


def pixels(path, mode=cv2.IMREAD_COLOR):
    result = cv2.imread(str(path), mode)
    if result is None:
        raise ValueError(f"Could not read {path}")
    return result


def same(left, right):
    assert np.max(np.abs(np.asarray(left) - np.asarray(right))) < 1e-4, (left, right)


def mask_box(mask):
    x, y, width, height = cv2.boundingRect(mask)
    return [x, y, x + width, y + height] if width else None


def tag(image, message, position, size=0.70, color=(240, 244, 250)):
    cv2.putText(image, message, position, FONT, size, (8, 10, 14), 4, cv2.LINE_AA)
    cv2.putText(image, message, position, FONT, size, color, 1, cv2.LINE_AA)


def draw(image, rows):
    for person in rows:
        for key, color in (("box", "whole"), ("visible_box", "seen")):
            box = person[key]
            if box:
                left, top, right, bottom = (round(value) for value in box)
                cv2.rectangle(image, (left, top), (right, bottom), COLORS[color], 2 if key == "box" else 1)
        points = [(round(x), round(y), visibility) for x, y, visibility in person["points"]]
        for i, j in EDGES:
            x, y, a = points[i]
            u, v, b = points[j]
            if a == b == 2:
                cv2.line(image, (x, y), (u, v), COLORS["points"], 1, cv2.LINE_AA)
        for x, y, visibility in points:
            if visibility == 1:
                cv2.drawMarker(image, (x, y), COLORS["occluded"], cv2.MARKER_TILTED_CROSS, 9, 1, cv2.LINE_AA)
            if visibility == 2:
                cv2.circle(image, (x, y), 4, (10, 13, 18), -1, cv2.LINE_AA)
                cv2.circle(image, (x, y), 3, COLORS["points"], -1, cv2.LINE_AA)
        x1, y1 = (round(coord) for coord in person["box"][:2])
        zone = person["in_zone"]
        tag(image, f"#{person['id']}  {person['posture']}" + (f"  /  {zone}" if zone else ""),
            (max(9, min(1000, x1)), max(67, y1 - 7)), size=0.59)


def verify_projection(check):
    probes_path = check / "projection.json"
    probes = json.loads(probes_path.read_text(encoding="utf-8"))
    errors = {}
    for camera_id, points in probes.items():
        image = pixels(check / "projection" / f"{camera_id}.png")
        channels = image[:, :, ::-1]
        camera_errors = []
        for channel, (x, y) in enumerate(points):
            others = [index for index in range(3) if index != channel]
            marker = (channels[:, :, channel] > 160) & (channels[:, :, others].max(axis=2) < 95)
            ys, xs = np.nonzero(marker)
            assert len(xs) > 0, (camera_id, channel)
            camera_errors.append(hypot(xs.mean() + 0.5 - x, ys.mean() + 0.5 - y))
        errors[camera_id] = round(max(camera_errors), 3)
    assert max(errors.values()) < 2, errors
    return errors


def check_sample(check, camera_id, row, reference, count):
    number = row["frame"]
    assert set(row) == {"frame", "t", "people"} and isclose(row["t"], number / FPS)
    stem = f"{camera_id}_{number:05d}"
    image = pixels(check / "frames" / f"{stem}.png")
    assert image.shape[1::-1] == SIZE
    full = pixels(check / f"{stem}_whole.png", cv2.IMREAD_GRAYSCALE) >= 128
    visible = (pixels(check / f"{stem}_visible.png", cv2.IMREAD_GRAYSCALE) >= 128) & full
    whole_box = mask_box(full.astype(np.uint8))
    assert len(row["people"]) == int(whole_box is not None), stem
    if row["people"]:
        person = row["people"][0]
        assert set(person) == {
            "id", "box", "visible_box", "visible", "points", "points_3d",
            "posture", "head_above_floor_m", "in_zone",
        }
        assert person["id"] == 1
        assert np.asarray(person["points"]).shape == np.asarray(person["points_3d"]).shape == (17, 3)
        assert person["visible_box"] == mask_box(visible.astype(np.uint8)), stem
        assert abs(person["visible"] - np.count_nonzero(visible) / np.count_nonzero(full)) < 0.000001
        assert np.isfinite(person["points_3d"]).all()
        assert abs(person["head_above_floor_m"] - person["points_3d"][0][2]) < 0.000001
        if number in reference:
            old = reference[number]
            assert (person["posture"], person["in_zone"]) == (old["posture"], old["in_zone"]), stem
            same(person["points_3d"], old["points_3d"])
        else:
            reference[number] = person
        distance = cv2.distanceTransform((~visible).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        for name, (x, y, value) in zip(KEYPOINTS, person["points"]):
            assert value in (0, 1, 2), (stem, name)
            count[value] += 1
            if value:
                assert 0 <= x < SIZE[0] and 0 <= y < SIZE[1], (stem, name)
            if value == 2:
                error = distance[int(y), int(x)]
                assert error < 10, (stem, name, "outside visible silhouette by px", float(error))
    draw(image, row["people"])
    tag(image, f"{camera_id}  {CAMERA_NAMES[CAMERAS.index(camera_id)]}  /  {row['t']:.2f} s", (15, 31))
    output = check / "overlays"
    output.mkdir(exist_ok=True)
    assert cv2.imwrite(str(output / f"{stem}.png"), image)
    return image


def contact_sheet(check, number, panels):
    width, height = 512, 288
    canvas = np.full((146 + 2 * height, 3 * width + 48, 3), (20, 24, 31), dtype=np.uint8)
    tag(canvas, f"{check.parent.parent.name}   /   {check.name.replace('_', ' ')}   /   FRAME {number:03d}   /   {number / FPS:.2f} s", (20, 38), 0.82)
    tag(canvas, "Green full box     Cyan visible box     Yellow visible joint     Orange x hidden joint",
        (20, 72), 0.64)
    for index, panel in enumerate(panels):
        y, x = 92 + (index // 3) * (height + 12), 16 + (index % 3) * (width + 8)
        canvas[y:y + height, x:x + width] = cv2.resize(panel, (width, height), interpolation=cv2.INTER_AREA)
    assert cv2.imwrite(str(check / f"frame_{number:05d}_all_cameras.png"), canvas)


def read_check(check):
    rows = {camera: [json.loads(line) for line in (check / "labels" / f"cam_{camera}.jsonl").read_text().splitlines()]
            for camera in CAMERAS}
    frames = [row["frame"] for row in rows[CAMERAS[0]]]
    assert frames == sorted(set(frames))
    reference = {}
    counts = [0, 0, 0]
    for index, number in enumerate(frames):
        panels = []
        for camera in CAMERAS:
            sample = rows[camera][index]
            assert sample["frame"] == number
            panels.append(check_sample(check, camera, sample, reference, counts))
        contact_sheet(check, number, panels)
    calibration = verify_projection(check)
    return {"scene": check.parent.parent.name, "lighting": check.name, "frames": frames, "views": len(CAMERAS),
            "checked_images": len(frames) * len(CAMERAS),
            "point_flags": {"off_image": counts[0], "hidden": counts[1], "visible": counts[2]},
            "projection_max_error_px": calibration,
            "sample_ground_truth":[{"frame": index, "posture": p["posture"], "zone":p["in_zone"]}
                                   for index, p in sorted(reference.items())]}


def detail_sheet(dataset, previews, condition):
    """Crop around each actor so the joints can be inspected at review size."""
    cases = (("BH02_v01", 68, "Trip  /  4.53 s"),
             ("BH07_v03", 30, "Feet toward high camera  /  2.00 s"),
             ("BN01_v02", 120, "Bed-rest look-alike  /  8.00 s"))
    width, height, gap = 324, 207, 10
    canvas = np.full((122 + 3 * (height + 48), 6 * width + 7 * gap, 3),
                     (23, 27, 34), dtype=np.uint8)
    tag(canvas, f"Batch 1  |  Joint and box review  |  Lighting setup {condition + 1}", (18, 36), 0.95)
    tag(canvas, "Green: full box   Cyan: visible box   Yellow: visible joint   Orange x: hidden joint",
        (18, 69), size=0.72)
    for column, (camera, title) in enumerate(zip(CAMERAS, CAMERA_NAMES)):
        tag(canvas, f"{camera}  {title}", (gap + column * (width + gap), 108), 0.67)
    for index, (folder, number, title) in enumerate(cases):
        check = previews[folder][condition]
        y_start = 125 + index * (height + 48)
        tag(canvas, f"{title}  /  {check.name.replace('_', ' ')}", (gap, y_start + 20), 0.70)
        for column, camera in enumerate(CAMERAS):
            image = pixels(check / "overlays" / f"{camera}_{number:05d}.png")
            rows = [json.loads(line) for line in (check / "labels" / f"cam_{camera}.jsonl").read_text().splitlines()]
            row = next(row for row in rows if row["frame"] == number)
            if row["people"]:
                x1, y1, x2, y2 = row["people"][0]["box"]
                center_x, center_y = (x1 + x2) / 2, (y1 + y2) / 2 - 11
                crop_height = max(132, int((y2 - y1) * 1.6) + 20, int((x2 - x1) * 1.35 * height / width))
                crop_width = round(crop_height * width / height)
                x0 = max(0, min(SIZE[0] - crop_width, round(center_x - crop_width / 2)))
                y0 = max(0, min(SIZE[1] - crop_height, round(center_y - crop_height / 2)))
                image = image[y0:y0 + crop_height, x0:x0 + crop_width]
            x_start = gap + column * (width + gap)
            canvas[y_start + 34:y_start + 34 + height, x_start:x_start + width] = cv2.resize(image, (width, height))
    assert cv2.imwrite(str(dataset / f"batch1_label_detail_light_{condition + 1}.png"), canvas)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("dataset", type=Path)
    args = parser.parse_args()
    manifest = json.loads((args.dataset / "scenes.json").read_text())
    by_scene = {row["folder"]: row for row in manifest}
    previews = {}
    reports = []
    for scene, version in PREVIEWS:
        folder = f"{scene}_v{version:02d}"
        entries = by_scene[folder]["exports"]
        checks = [args.dataset / entry["folder"] for entry in entries]
        assert len(checks) == 2 and checks[0].name != checks[1].name
        previews[folder] = checks
        for entry, check in zip(entries, checks):
            lighting = json.loads((check / "lighting.json").read_text())
            assert lighting == {"preset": entry["lighting"], "fixed": True}
            reports.append(read_check(check))
        for camera in CAMERAS:
            name = f"cam_{camera}.jsonl"
            assert ((checks[0] / "labels" / name).read_bytes()
                    == (checks[1] / "labels" / name).read_bytes()), (folder, name)
    text = json.dumps(reports, indent=2, allow_nan=False) + "\n"
    (args.dataset / "batch1_label_check.json").write_text(text, encoding="utf-8")
    for condition in range(2):
        detail_sheet(args.dataset, previews, condition)
    print(text, end="")


if __name__ == "__main__":
    main()
