"""The proof report for the held-back measurements: breathing (F4) and activity (F5).

    .venv/bin/python -m gesture_control.proof_report            # every B and A take
    .venv/bin/python -m gesture_control.proof_report recordings/b01

Record each take in the lab with its ID as the label (docs/medical/RECORD_COMMANDS.md). For B03,
put the breaths you counted in the middle minute in the notes: --notes "counted 14".

Breathing: every 5 s from the first full window, what it read, against what the take asked
for. Activity: how long still and how much moving, every 5 s. The owner reads the report; a
measurement goes live only when he sets BREATHING_PROVEN or ACTIVITY_PROVEN in config.py.
"""

import argparse
import json
import re
import statistics
from pathlib import Path

from gesture_control.activity import ActivityWatcher
from gesture_control.breathing import BreathingWatcher
from gesture_control.config import BREATHING_WINDOW_S
from gesture_control.recording import Frame, load
from gesture_control.signals import to_seconds

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "recordings" / "medical-proof-report.md"
EVERY_S = 5.0

# Each take: what to do, and what breathing should read (a rate a minute, "moving", "counted"
# for the owner's own count from the notes, or None for activity takes).
TAKES = {
    "B01": ("Sit still. Breathe in for 3, out for 3, for 75 s (10 a minute)", 10.0),
    "B02": ("Sit still. Breathe in for 1.5, out for 1.5, for 75 s (20 a minute)", 20.0),
    "B03": ("Sit still, breathing normally, 75 s; count your breaths in the middle minute", "counted"),
    "B04": ("Sit still: breathe normally 30 s, hold your breath about 15 s if comfortable, then normally", None),
    "B05": ("Type and use the mouse normally for 75 s", "moving"),
    "A01": ("Sit completely still for 60 s", None),
    "A02": ("Still 30 s, then shift and fidget 15 s, then still 30 s", None),
    "A03": ("Work normally for 3 minutes", None),
}


def takes(folders):
    """(folder, take ID, notes) for every recording labelled with a take ID."""
    for folder in folders:
        manifest = Path(folder) / "manifest.json"
        if not manifest.exists():
            continue
        data = json.loads(manifest.read_text(encoding="utf-8"))
        label = (data.get("experiment_label") or "").strip().upper()
        if label in TAKES:
            yield Path(folder), label, data.get("notes") or ""


def timeline(recording):
    """[(seconds into the take, Breathing, Activity)] every EVERY_S."""
    breathing, activity, rows, start, next_at = BreathingWatcher(), ActivityWatcher(), [], None, None
    for event in recording.events:
        if not isinstance(event, Frame):
            continue
        now = to_seconds(event.raw.processed_timestamp_ns)
        start = now if start is None else start
        next_at = start + EVERY_S if next_at is None else next_at
        breathing.update(now, event.raw)
        activity.update(now, event.raw)
        if now >= next_at:
            rows.append((round(now - start), breathing.reading(), activity.reading()))
            next_at += EVERY_S
    return rows


def expected(take, notes):
    target = TAKES[take][1]
    if target == "counted":
        found = re.search(r"\d+", notes)
        return float(found.group()) if found else None
    return target


def section(name, take, notes, rows):
    target = expected(take, notes)
    lines = [f"## {take}: {TAKES[take][0]} ({name})", ""]
    if isinstance(target, float):
        lines.append(f"Breathing should read about {target:.0f} a minute.")
    elif target == "moving":
        lines.append('Breathing should read "moving".')
    full = [row for row in rows if row[0] >= BREATHING_WINDOW_S]
    rates = [row[1].per_minute for row in full if row[1].state == "measured"]
    if full:
        states = {state: sum(row[1].state == state for row in full) / len(full) for state in ("measured", "moving", "unclear")}
        lines.append("Breathing, from the first full window: " + ", ".join(f"{state} {share:.0%}" for state, share in states.items())
                     + (f"; middle rate {statistics.median(rates):.1f} a minute" if rates else ""))
    lines += ["", "| s | breathing | strength | movement | still for | moving, last minute |", "|---|---|---|---|---|---|"]
    for seconds, breath, act in rows:
        rate = f"{breath.per_minute:.1f}/min" if breath.per_minute is not None else breath.state
        lines.append(f"| {seconds} | {rate} | {'' if breath.strength is None else f'{breath.strength:.1f}'} | "
                     f"{'' if breath.movement_widths is None else f'{breath.movement_widths:.3f}'} | "
                     f"{'unavailable' if act.still_for_s is None else f'{act.still_for_s:.0f} s'} | "
                     f"{'unseen' if act.moving_last_minute is None else f'{act.moving_last_minute:.0%}'} |")
    return lines + [""]


def report(sections):
    lines = ["# Proof report: breathing and activity (unproven until the owner says)", ""]
    if not sections:
        lines.append("No B or A takes yet: see docs/medical/RECORD_COMMANDS.md, Proof takes.")
    for part in sections:
        lines += part
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("recordings", nargs="*", help="recording folders (default: all in recordings/)")
    args = parser.parse_args(argv)
    folders = args.recordings or sorted(path for path in (ROOT / "recordings").iterdir() if path.is_dir())
    sections = []
    for folder, take, notes in takes(folders):
        print(f"Replaying {folder.name} as {take}...", flush=True)
        sections.append(section(folder.name, take, notes, timeline(load(folder))))
    text = report(sections)
    REPORT.write_text(text, encoding="utf-8")
    print(text)
    print(f"Saved {REPORT}")


if __name__ == "__main__":
    main()
