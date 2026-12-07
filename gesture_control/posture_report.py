"""The posture report (medical B5): what each measurement reads in each posture the owner recorded.

    .venv/bin/python -m gesture_control.posture_report            # every posture recording
    .venv/bin/python -m gesture_control.posture_report recordings/p03

Record a posture in the lab with its ID as the label (docs/medical/RECORD_COMMANDS.md):

    .venv/bin/python -m gesture_control --vertical lab --record p03 --label P03

Each take is replayed through the same pipeline as the live app. The first and last
SETTLE_S seconds are left out (getting into the posture, reaching for q), and for the rest the
report gives each measurement's middle value and its 10th to 90th percentile range, and how
often the face, the shoulders and the hips were seen. B3's posture definitions are set from
these numbers; nothing here names a posture.
"""

import argparse
import json
from pathlib import Path

from gesture_control.posture import PostureWatcher
from gesture_control.recording import Frame, load
from gesture_control.replay import pipeline_for
from gesture_control.signals import to_seconds

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "recordings" / "medical-posture-report.md"
SETTLE_S = 5.0

POSTURES = {
    "P01": "Upright, working at the desk",
    "P02": "Slouched in the chair",
    "P03": "Leaning forward toward the screen",
    "P04": "Head down on the desk, on folded arms",
    "P05": "Reclined back in the chair",
    "P06": "Leaning to your left",
    "P07": "Leaning to your right",
    "P08": "Standing up beside the desk",
    "P09": "Bent down, reaching to the floor",
    "P10": "Low in the chair, sliding down",
    "P11": "Out of view: walk away from the desk",
    "P12": "All of them, one after another, back to upright between each",
}

MEASUREMENTS = (
    "head_rise_widths", "head_offset_widths", "shoulder_span", "shoulder_mid_y", "shoulder_tilt_deg",
    "back_tilt_deg", "head_hip_widths", "back_tilt_rate", "head_hip_rate",
    "neck_forward_deg", "neck_side_deg", "ear_above_shoulder_m", "trunk_forward_deg", "trunk_side_deg",
    "left_elbow_deg", "right_elbow_deg", "left_knee_deg", "right_knee_deg",
    "left_wrist_to_nose_m", "right_wrist_to_nose_m", "left_wrist_to_chest_m", "right_wrist_to_chest_m",
    "head_width_widths", "neck_width_widths", "chest_width_widths", "head_top_widths",
    "shoulder_width_m", "hip_width_m", "ear_width_m", "torso_m", "left_upper_arm_m", "right_upper_arm_m",
    "left_forearm_m", "right_forearm_m", "left_thigh_m", "right_thigh_m", "left_shin_m", "right_shin_m",
)


def postures(folders):
    """(folder, posture ID) for every recording whose label is a posture."""
    for folder in folders:
        manifest = Path(folder) / "manifest.json"
        if not manifest.exists():
            continue
        label = (json.loads(manifest.read_text(encoding="utf-8")).get("experiment_label") or "").strip().upper()
        if label in POSTURES:
            yield Path(folder), label


def readings(recording):
    """(seconds, face seen, BodyDerivedSignals or None) for each new body reading of a recording."""
    pipeline, seen, rows = pipeline_for(recording), None, []
    try:
        for event in recording.events:
            if not isinstance(event, Frame):
                continue
            derived = pipeline.step(event.raw).derived
            body = event.raw.body
            if body is None or body.source_timestamp_ns == seen:
                continue
            seen = body.source_timestamp_ns
            face = event.raw.head is not None and event.raw.head.valid
            rows.append((to_seconds(event.raw.processed_timestamp_ns), face, derived.body if body.valid else None))
    finally:
        pipeline.shutdown()
    return rows


def summary(rows):
    """{name: (middle, 10th percentile, 90th percentile, readings)} and the share of readings with each part seen.

    The first and last SETTLE_S seconds are left out. A measurement never seen is absent.
    """
    if not rows:
        return {}, {}
    start, end = rows[0][0] + SETTLE_S, rows[-1][0] - SETTLE_S
    held = [row for row in rows if start <= row[0] <= end] or rows
    values = {}
    for name in MEASUREMENTS:
        seen = sorted(value for _, _, body in held if body is not None
                      for value in (getattr(body, name),) if value is not None)
        if seen:
            values[name] = (_at(seen, 0.5), _at(seen, 0.1), _at(seen, 0.9), len(seen))
    watcher, named = PostureWatcher(), []
    for when, _, body in rows:
        posture = watcher.update(when, True, body)
        if start <= when <= end:
            named.append(posture)
    share = {f"named {posture}": named.count(posture) / len(named) for posture in dict.fromkeys(named)} if named else {}
    share |= {
        "face": sum(face for _, face, _ in held) / len(held),
        "shoulders": sum(bool(body and body.shoulders_visible) for _, _, body in held) / len(held),
        "hips": sum(bool(body and body.hips_visible) for _, _, body in held) / len(held),
    }
    return values, share


def _at(ordered, fraction):
    return ordered[min(len(ordered) - 1, int(fraction * len(ordered)))]


def report(takes):
    """The markdown report for [(folder name, posture ID, summary)]."""
    lines = ["# Medical posture report", "",
             f"Each posture take, its first and last {SETTLE_S:.0f} s left out. Middle value, then the 10th to 90th "
             "percentile. Measurements, not conclusions (scope §26).", ""]
    if not takes:
        lines.append("No posture recordings yet: see docs/medical/RECORD_COMMANDS.md, Postures.")
    for name, posture, (values, share) in takes:
        lines += [f"## {posture}: {POSTURES[posture]} ({name})", "",
                  "Seen: " + ", ".join(f"{part} {fraction:.0%}" for part, fraction in share.items()), "",
                  "| measurement | middle | 10% to 90% | readings |", "|---|---|---|---|"]
        lines += [f"| {key} | {middle:.2f} | {low:.2f} to {high:.2f} | {count} |"
                  for key, (middle, low, high, count) in values.items()]
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("recordings", nargs="*", help="recording folders (default: all in recordings/)")
    args = parser.parse_args(argv)
    folders = args.recordings or sorted(path for path in (ROOT / "recordings").iterdir() if path.is_dir())
    takes = []
    for folder, posture in postures(folders):
        print(f"Replaying {folder.name} as {posture}...", flush=True)
        takes.append((folder.name, posture, summary(readings(load(folder)))))
    text = report(takes)
    REPORT.write_text(text, encoding="utf-8")
    print(text)
    print(f"Saved {REPORT}")


if __name__ == "__main__":
    main()
