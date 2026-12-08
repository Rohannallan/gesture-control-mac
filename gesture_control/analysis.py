"""Read a local recording and explain the observed signals, timed events and limits."""

import argparse
import math
import gzip
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from gesture_control.config import ANALYSIS_DIRECTION_COSINE, HEAD_MAX_AGE_S, SELECTION_SPEED, TRACK_FRESH_S
from gesture_control.recording import ANNOTATIONS, FORMAT, MANIFEST, SIGNALS, VERSION
from gesture_control.signals import to_seconds

# Small, bounded evidence samples keep long sessions readable and memory use constant.
EXAMPLES_PER_EVENT = 5
SPOKEN_SUMMARY_HEADING = "## Spoken summary"

_ACTIONS = {
    "move": "pointer move",
    "press": "mouse press",
    "release": "mouse release",
    "drag": "drag update",
    "scroll": "scroll update",
    "dictation_shortcut": "Wispr Flow shortcut",
    "dictation_start": "Wispr Flow Fn press",
    "dictation_stop": "Wispr Flow Fn release",
    "clip_transform": "Edits clip transform event",
}
_DICTATION_EVENTS = {
    "dictation_shortcut": "triggered Fn+Space",
    "dictation_start": "pressed Fn",
    "dictation_stop": "released Fn",
}


@dataclass
class _TransformSpan:
    start: int
    initial_scale: float
    initial_rotation: float
    scale: float
    rotation: float

    def review(self, source, end, *, interrupted=False):
        change = self.scale / self.initial_scale
        angle = math.remainder(self.rotation - self.initial_rotation, 360)
        detail = (f"{source} scale {self.initial_scale:.2f}× → {self.scale:.2f}× "
                  f"({(change - 1) * 100:+.0f}%). Net rotation {angle:+.0f}°.")
        if interrupted:
            detail += " This gesture was interrupted before a normal finish."
        priority = 3 if interrupted else max(abs(math.log2(change)), abs(angle) / 90)
        return priority, self.start, end, detail


class SessionAnalysis:
    def __init__(self, manifest):
        self.manifest = manifest
        self.samples = Counter()
        self.actions = Counter()
        self.evidence = {}
        self.previous = set()
        self.track_labels = {}
        self.origin = None
        self.last_time = None
        self.last_frame = None
        self.last_camera_stamp = None
        self.last_head_stamp = None
        self.measurements = {}
        self.truncated = False
        self.lab = None
        self._transforms = {}
        self._transform_reviews = []

    def _event(self, name, timestamp_ns, description):
        self.samples[name] += 1
        examples = self.evidence.setdefault(name, [])
        if len(examples) < EXAMPLES_PER_EVENT:
            examples.append((timestamp_ns, description))

    def _measure(self, name, value):
        if value is None:
            return
        low, high = self.measurements.get(name, (value, value))
        self.measurements[name] = (min(low, value), max(high, value))

    def _transform(self, source, phase, stamp, scale=None, angle=None):
        if phase == "begin":
            self._transforms[source] = _TransformSpan(stamp, scale, angle, scale, angle)
            return
        active = self._transforms.get(source)
        if active is None:
            return
        if scale is not None and angle is not None:
            active.scale, active.rotation = scale, angle
        if phase in ("end", "cancel"):
            self._transforms.pop(source)
            self._transform_reviews.append(active.review(source, stamp, interrupted=phase == "cancel"))
            self._transform_reviews.sort(key=lambda moment: -moment[0])
            del self._transform_reviews[EXAMPLES_PER_EVENT:]

    def add(self, row):
        kind = row["record_type"]
        if kind not in ("signal_frame", "camera_stall"):  # a toggle, place, person or what Ruby heard
            return
        stamp = row["timestamp_ns"]
        if self.origin is None:
            self.origin = stamp
        self.last_time = stamp
        commands = row["commands"]
        self.actions.update(command[0] for command in commands)
        if "lab" in row:
            self._lab(row["lab"], stamp)
        for name, *details in commands:
            if name in _DICTATION_EVENTS:
                self._event("dictation gestures", stamp, f"`{details[0]}` {_DICTATION_EVENTS[name]}.")
            if name == "clip_transform":
                phase, scale, angle, *_ = details
                if phase == "begin":
                    self._transform("Desktop transform", phase, stamp, 1.0, 0.0)
                elif phase == "update":
                    self._transform("Desktop transform", phase, stamp, scale, angle)
                else:
                    self._transform("Desktop transform", phase, stamp)
                if phase != "update":
                    self._event("clip transforms", stamp, f"Two-hand transform {phase}.")
                else:
                    self._measure("clip transform scale", scale)
                    self._measure("clip transform rotation", angle)
        if kind == "camera_stall":
            self._event("camera stalls", stamp, "Camera stopped delivering frames.")
            self.previous.clear()
            return
        if kind != "signal_frame":
            raise ValueError(f"Unknown record type {kind!r}")
        raw, derived, intent = row["raw"], row["derived"], row["intent"]
        self.samples["frames"] += 1
        self.samples[f"{len(raw['hands'])} hands"] += 1
        camera = raw["camera"]
        frame_id = camera["frame_id"]
        if self.last_frame is not None and frame_id > self.last_frame + 1:
            self.samples["sequence gaps"] += frame_id - self.last_frame - 1
        if self.last_camera_stamp is not None and to_seconds(camera["source_timestamp_ns"] - self.last_camera_stamp) > TRACK_FRESH_S:
            self.previous.clear()
        self.last_frame = frame_id
        self.last_camera_stamp = camera["source_timestamp_ns"]

        self._head(raw.get("head"), derived, commands)
        self._measure("shoulder tilt", (derived.get("body") or {}).get("shoulder_tilt_deg"))
        owner, scroller = intent.get("pointer_owner_track_id"), intent.get("active_scroll_source_track_id")
        command_tracks = set()
        for command in commands:
            if command[0] in _DICTATION_EVENTS:
                command_tracks.add(command[1])
            elif command[0] == "scroll":
                command_tracks.add(scroller)
                self.samples["secondary scroll updates"] += owner is not None and scroller not in (None, owner)
            else:
                command_tracks.add(owner)
        active = self._hands(raw["hands"], derived["hands"], row["control"], command_tracks)
        pair = derived.get("two_hand")
        if pair:
            self._pair(pair, active)
        for name, description in sorted(active - self.previous):
            self._event(name, stamp, description)
        self.previous = active
        for command in commands:
            if command[0] == "press":
                owner = intent.get("pointer_owner_track_id") or "unknown track"
                double = len(command) > 2 and command[2] == 2
                self.samples["double-click presses"] += double
                action = "a double-click press" if double else "a mouse press"
                self._event("click or drag starts", stamp, f"`{owner}` produced {action}.")

    def _lab(self, snapshot, stamp):
        self.lab = snapshot
        if snapshot["mode"] == "transform":
            pose = snapshot["object_pose"]
            if pose:
                numbers = pose["scale"], math.degrees(pose["angle"])
                self._transform("Lab square", "update", stamp, *numbers)
                for event in snapshot["events"]:
                    phase = {"transform_started": "begin", "transform_finished": "end",
                             "tracking_interrupted": "cancel"}.get(event["name"])
                    if phase:
                        self._transform("Lab square", phase, stamp, *numbers)
        for event in snapshot["events"]:
            name = event["name"]
            tracks = event["tracks"]
            if name == "tap_pair":
                lag = event["lag_ms"]
                self._measure("tap lag", lag)
                timing = "Both taps registered on the same camera frame." if lag == 0 else (
                    f"`{tracks[0]}` led `{tracks[1]}` by {lag:.0f} ms.")
                self._event("lab tap pairs", stamp, timing)
            elif name == "independent_motion":
                self._event("lab independent motion", stamp,
                            f"`{tracks[0]}` moved while `{tracks[1]}` remained within the steady-speed threshold.")
            else:
                tracks_text = ", ".join(f"`{track}`" for track in tracks)
                self._event(f"lab {name.replace('_', ' ')}", stamp, tracks_text or "No hand assignment.")

    def _head(self, head, derived, commands):
        age_ms = derived.get("head_age_ms")
        if not head or not head["valid"]:
            return
        self.samples["valid head"] += 1
        stamp = head["source_timestamp_ns"]
        if stamp != self.last_head_stamp:
            self.samples["head observations"] += 1
            self.last_head_stamp = stamp
            pose = derived.get("head") or {}
            self._measure("head yaw", pose.get("yaw_deg"))
            self._measure("head pitch", pose.get("pitch_deg"))
            self._measure("head roll", pose.get("roll_deg"))
        if age_ms is not None and 0 <= age_ms <= HEAD_MAX_AGE_S * 1000:
            self.samples["fresh head"] += 1
            if commands:
                self.samples["fresh head with commands"] += 1

    def _hands(self, raw_hands, hands, controls, command_tracks):
        for hand in raw_hands:
            track = hand["track_id"]
            label = hand.get("handedness_label")
            if label:
                self.track_labels.setdefault(track, Counter())[label] += 1
            self.samples["image landmark sets"] += bool(hand.get("image_landmarks"))
            self.samples["hand-relative 3D sets"] += bool(hand.get("world_landmarks"))
        gestures = {hand["track_id"]: hand for hand in controls}
        active = set()
        for hand in hands:
            track = hand["track_id"]
            state = gestures[track]
            if state["pinched"]:
                active.add(("index pinch episodes", f"`{track}` entered the recognized index-pinch state."))
            if state["scrolling"]:
                active.add(("scroll gesture episodes", f"`{track}` entered the recognized scroll state."))
            speed = hand.get("speed")
            if (speed is not None and speed >= SELECTION_SPEED and track not in command_tracks
                    and not (state["pinched"] or state["scrolling"] or state["holding"])):
                active.add(("unlinked movement episodes",
                            f"`{track}` moved without a recognized pinch or a command attributed to that hand."))
            if hand.get("dominant_micro_motion_hz") is not None:
                self.samples["oscillation estimates"] += 1
                self._measure("visible oscillation frequency", hand["dominant_micro_motion_hz"])
        return active

    def _pair(self, pair, active):
        self._measure("hand separation", pair.get("inter_hand_distance"))
        direction = pair.get("motion_synchrony")
        if direction is not None:
            self.samples["paired directions"] += 1
            self.samples["same direction"] += direction >= ANALYSIS_DIRECTION_COSINE
            self.samples["opposite direction"] += direction <= -ANALYSIS_DIRECTION_COSINE
        if pair.get("simultaneous_index_pinch"):
            active.add(("paired index-pinch episodes", "Both index pinch distances were below their geometric thresholds."))
        if pair.get("simultaneous_middle_pinch"):
            active.add(("paired middle-pinch episodes", "Both middle pinch distances were below their geometric thresholds."))

    def _time(self, stamp):
        if self.origin is None or stamp is None:
            return "time unavailable"
        seconds = to_seconds(stamp - self.origin)
        return f"{seconds:+.2f} s"

    def _activity_review(self):
        actions, samples = self.actions, self.samples
        lines = ["", "## What you did", ""]
        if samples["lab transform started"]:
            lines.append(f"- **Two-hand lab** — You started {samples['lab transform started']} square transforms "
                         f"and finished {samples['lab transform finished']}. "
                         f"Tracking interrupted {samples['lab tracking interrupted']}.")
        if actions:
            lines.append(f"- **Desktop controls** — {actions['move']:,} pointer moves, {actions['press']:,} mouse presses "
                         f"({samples['double-click presses']:,} flagged as double-click), "
                         f"{actions['drag']:,} drag updates and {actions['scroll']:,} scroll updates.")
        else:
            lines.append("- **Desktop controls** — The recording contains no macOS input commands.")
        if samples["dictation gestures"]:
            lines.append(f"- **Dictation** — {samples['dictation gestures']:,} recorded Wispr Flow shortcut events.")
        if actions["clip_transform"]:
            lines.append(f"- **Desktop transforms** — {actions['clip_transform']:,} two-hand transform events, "
                         "including updates while both pinches were held.")
        moments = self._transform_reviews + [
            span.review(source, self.last_time, interrupted=True)
            for source, span in self._transforms.items()
        ]
        for priority, event in ((2, "camera stalls"), (1, "dictation gestures"),
                                (0, "click or drag starts"), (0, "lab tap pairs"),
                                (0, "scroll gesture episodes")):
            examples = self.evidence.get(event, ())
            if examples:
                stamp, description = examples[0]
                moments.append((priority, stamp, stamp, description))
        if moments:
            selected = sorted(sorted(moments, key=lambda moment: -moment[0])[:EXAMPLES_PER_EVENT],
                              key=lambda moment: moment[1])
            lines.extend(["", "## Moments worth reviewing", ""])
            for _, start, end, description in selected:
                label = self._time(start) if start == end else f"{self._time(start)} to {self._time(end)}"
                lines.append(f"- **{label}** — {description}")
        return lines

    @staticmethod
    def _spoken_time(seconds):
        minutes, seconds = divmod(max(0, round(seconds)), 60)
        parts = []
        if minutes:
            parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
        if seconds or not parts:
            parts.append(f"{seconds} second{'s' if seconds != 1 else ''}")
        return " and ".join(parts)

    def _spoken_summary(self, duration):
        samples, actions = self.samples, self.actions
        lines = [f"Your last saved session lasted about {self._spoken_time(duration)}."]
        attempts = samples["lab transform started"]
        if attempts:
            lines.append(f"You completed {samples['lab transform finished']} of {attempts} square transforms.")
        else:
            activity = [f"{actions[key]:,} {label}{'s' if actions[key] != 1 else ''}"
                        for key, label in (("move", "pointer move"), ("press", "mouse press"),
                                           ("drag", "drag update"), ("scroll", "scroll update"))
                        if actions[key]]
            if activity:
                described = " and ".join(filter(None, (", ".join(activity[:-1]), activity[-1])))
                lines.append(f"The log shows {described}.")
            elif not actions:
                lines.append("The session recorded movement with no desktop commands.")

        transform = max(self._transform_reviews, default=None, key=lambda item: item[0])
        if transform and self.origin is not None:
            _, start, end, detail = transform
            if "interrupted before a normal finish" in detail:
                time = self._spoken_time(to_seconds(end - self.origin))
                lines.append(f"A two-hand gesture was interrupted {time} in.")
            else:
                time = self._spoken_time(to_seconds(start - self.origin))
                lines.append(f"Review the two-hand transform starting {time} in.")
        elif self.origin is not None:
            for event, description in (
                ("camera stalls", "the camera stopped delivering frames"),
                ("dictation gestures", "a Wispr Flow shortcut was sent"),
                ("click or drag starts", "a mouse press was sent"),
                ("scroll gesture episodes", "a scroll gesture was recognized"),
                ("lab tap pairs", "both hands tapped"),
            ):
                examples = self.evidence.get(event)
                if examples:
                    time = self._spoken_time(to_seconds(examples[0][0] - self.origin))
                    lines.append(f"At {time} in, {description}.")
                    break
        return " ".join(lines)

    def report(self, annotations):
        samples, manifest = self.samples, self.manifest
        frames = samples["frames"]
        duration = to_seconds(self.last_time - self.origin) if self.origin is not None else 0
        dropped = manifest.get("dropped_records")
        lines = [
            "# Movement analysis", "",
            f"Analyzed {frames:,} processed camera frames over {duration:.1f} seconds.",
            "Times below are relative to the first frame or camera stall.",
            *self._activity_review(),
            "", SPOKEN_SUMMARY_HEADING, "", self._spoken_summary(duration),
            "", "## What the camera captured", "",
            f"- **Hands** — {samples['0 hands']:,} frames with neither hand, {samples['1 hands']:,} with one, "
            f"and {samples['2 hands']:,} with both. The session contains {samples['image landmark sets']:,} image landmark "
            f"sets and {samples['hand-relative 3D sets']:,} model-estimated, hand-relative 3D sets.",
            "- **Hand measurements** — per-hand landmarks, handedness and track quality, pinch and extension, position, "
            "speed, acceleration, direction, apparent scale, and small movement estimates. Pair measurements cover "
            "separation, its change over time, directional agreement and simultaneous pinch geometry.",
            f"- **Head** — {samples['head observations']:,} distinct valid head observations; "
            f"{samples['fresh head']:,} frames had a valid reading at most {HEAD_MAX_AGE_S:g} seconds old. "
            "The head channel carries five face points, pose, camera-facing score, and the age of the observation.",
            f"- **Data gaps** — {samples['camera stalls']:,} recorded camera stalls, {samples['sequence gaps']:,} "
            f"missing frame IDs, and {dropped if dropped is not None else 'an unknown number of'} recorder drops. "
            "Frame-ID gaps can include frames skipped during processing or lost during recording.",
        ]
        if self.truncated or manifest.get("error"):
            lines.append("- The recording ended early. The report covers the readable records.")
        if not frames:
            lines.append("- No processed frames were available to interpret.")
        for track, counts in sorted(self.track_labels.items()):
            labels = ", ".join(f"{label}: {count:,}" for label, count in counts.most_common())
            lines.append(f"- **Hand labels for `{track}`** — {labels}. These are model assignments across frames.")
        for name, unit in (("head yaw", "degrees"), ("head pitch", "degrees"), ("head roll", "degrees"),
                           ("shoulder tilt", "degrees"),
                           ("hand separation", "camera-frame heights"), ("visible oscillation frequency", "Hz"),
                           ("clip transform scale", "times the starting size"), ("clip transform rotation", "degrees")):
            if name in self.measurements:
                low, high = self.measurements[name]
                lines.append(f"- **Observed {name} range** — {low:.2f} to {high:.2f} {unit}.")

        counts = ", ".join(f"{_ACTIONS.get(kind, kind)} {n:,}" for kind, n in self.actions.most_common())
        lines.extend([
            "", "## How the signals relate", "",
            f"- **Hands together** — Of {samples['paired directions']:,} frames with comparable recent movement, "
            f"{samples['same direction']:,} showed similar travel direction and {samples['opposite direction']:,} "
            "showed opposing directions. These counts describe overlapping windows of movement.",
            f"- **Shared control** — {samples['secondary scroll updates']:,} scroll updates came from a different hand "
            "than the one holding the pointer.",
            f"- **Head and hands** — {samples['fresh head with commands']:,} frames paired a fresh head reading with "
            "a control command. Head pose supplies context to the intent scores. The action logic uses hand gestures.",
            f"- **Control output** — {counts or 'The pipeline produced no commands in this session'}. "
            "This is the command log. It cannot confirm how another app responded.",
            "", "## What you can infer", "",
            f"- **Recognized gestures** — {samples['index pinch episodes']:,} index-pinch and "
            f"{samples['scroll gesture episodes']:,} scroll episodes. A recognized gesture can occur with controls paused.",
            f"- **Motion without a linked action** — {samples['unlinked movement episodes']:,} visible movement episodes "
            "met the speed threshold without a command or recognized pinch for that hand on the same frame. "
            "Ordinary repositioning and unintentional movement can both appear here.",
            f"- **Small movements** — {samples['oscillation estimates']:,} hand samples had a frequency estimate. "
            "These are measurements of visible motion and can include camera or landmark noise.",
            "- **Voluntary or involuntary** — the camera measures motion. Intent comes from your annotations or the task "
            "you were doing. The report preserves your labels and leaves unlabeled movement open to interpretation.",
        ])
        if self.lab:
            mode = self.lab["mode"]
            lines.extend(["", "## Two-hand lab", "", f"- **Mode** — {mode}."])
            if mode in ("transform", "adjust"):
                pose = self.lab["object_pose"]
                x, y = pose["center"]
                lines.append(f"- **Final square** — {pose['scale']:.2f}× size, {math.degrees(pose['angle']):.0f}° "
                             f"rotation, center at {x:.0%} across and {y:.0%} down the canvas.")
            if mode == "frame" and self.lab["selected"]:
                left, top, right, bottom = self.lab["selected"]
                lines.append(f"- **Selected region** — {right-left:.0%} of the canvas width by {bottom-top:.0%} "
                             f"of its height, starting at {left:.0%} across and {top:.0%} down.")
            if mode == "coordination":
                pairs = self.samples["lab tap pairs"]
                unpaired = max(0, self.samples["lab tap"] - 2 * pairs)
                lines.append(f"- **Tap timing** — {pairs:,} paired tap events and {unpaired:,} unpaired taps. "
                             "Timing uses camera frames and the existing pinch confirmation.")
                lines.append(f"- **Independent motion** — {samples['lab independent motion']:,} detected episodes.")
                if pairs:
                    low, high = self.measurements["tap lag"]
                    lines.append(f"- **Lag range** — {low:.0f} to {high:.0f} ms. The timeline lists which track led.")
        if annotations:
            lines.extend(["", "### Session annotations", ""])
            lines.extend(f"- {self._time(row['timestamp_ns'])} · {row['label']}" for row in annotations)
        if self.evidence:
            lines.extend(["", "### Recorded event examples", ""])
            for name, examples in sorted(self.evidence.items()):
                lines.append(f"- **{name.capitalize()}** ({samples[name]:,} total)")
                lines.extend(f"  - {self._time(stamp)} · {description}" for stamp, description in examples)
        return "\n".join(lines) + "\n"


def analyze(folder):
    """Analyze the saved stream in order, without opening the camera or replaying input."""
    folder = Path(folder)
    manifest = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    if manifest.get("format") != FORMAT or manifest.get("version") != VERSION:
        raise ValueError("Analysis requires a version 2 session folder.")
    session = SessionAnalysis(manifest)
    with gzip.open(folder / SIGNALS, "rt", encoding="utf-8") as stream:
        try:
            for line in stream:
                if not line.endswith("\n"):
                    session.truncated = True
                    break
                session.add(json.loads(line))
        except EOFError:
            session.truncated = True
    notes = folder / ANNOTATIONS
    annotations = [json.loads(line) for line in notes.read_text(encoding="utf-8").splitlines()] if notes.exists() else []
    return session.report(annotations)


def latest_spoken_summary(recordings):
    """Read the newest completed session's briefing, generating a report on request if needed."""
    latest = None
    for manifest_path in Path(recordings).glob(f"*/{MANIFEST}"):
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            stamp = manifest_path.stat().st_mtime_ns
        except (OSError, ValueError):
            continue
        folder = manifest_path.parent
        frames = manifest.get("frames", 0) if isinstance(manifest, dict) else 0
        if (isinstance(frames, int) and frames > 0 and manifest.get("format") == FORMAT
                and manifest.get("version") == VERSION and (folder / SIGNALS).is_file()
                and (latest is None or stamp > latest[0])):
            latest = stamp, folder
    if latest is None:
        return None

    folder = latest[1]
    report_path = folder / "analysis.md"
    try:
        report = report_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        report = ""
    heading = f"\n{SPOKEN_SUMMARY_HEADING}\n"
    if heading not in report:
        report = analyze(folder)
        try:
            with report_path.open("x", encoding="utf-8") as stream:
                stream.write(report)
        except FileExistsError:
            pass
    summary = report.partition(heading)[2].strip().split("\n\n", 1)[0]
    return summary, report_path


def main(argv=None):
    parser = argparse.ArgumentParser(description="Explain an existing local movement session.")
    parser.add_argument("recording", type=Path, help="path to a session folder")
    args = parser.parse_args(argv)
    try:
        print(analyze(args.recording), end="")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Analysis failed: {error}\n")


if __name__ == "__main__":
    main()
