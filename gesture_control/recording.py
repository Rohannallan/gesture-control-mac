"""Recording signal sessions to disk and loading them back.

A session is a folder. It holds measurements and what the program made of them, never
camera images, and it is only ever written to this Mac's disk.

    recordings/NAME/
        manifest.json       what was recorded, with which code, camera, display and tuning
        signals.jsonl.gz    one JSON object per line, in order (below)
        annotations.jsonl   {"timestamp_ns": ..., "label": "expected_click"} markers

Lines of signals.jsonl.gz, by "record_type":

- "signal_frame": one processed camera frame. "raw" is the Level 1 frame, "derived" Level 2,
  "intent" Level 3, "control" each hand's control state, "commands" what was sent to macOS.
- "camera_stall": a moment the camera delivered nothing. Everything but "raw".
- "toggle": "control", "clicking" or "drag" was flipped after the line above it. Control and
  drag start off, clicking starts on.
- "camera_place": where this camera was said to be ("view", None when not said) and the named
  person's calibrated upright on it ("upright", or None), as the medical rules were given them
  from this line on (views.py). Recordings made before it have none.
- "camera_person": who this camera's own face check has confirmed ("name"), or None when it has
  confirmed nobody, from this line on. With two cameras, the lab links their readings only when
  both name the same person, as the live app does. Recordings made before 8 December 2026 have
  none, so their two cameras are never linked.

Numbers are written in full, so a replay starts from exactly what the live program saw.

Recordings made by V1 are single .jsonl files (format version 1: x and y of one hand's 21
landmarks per frame). They still load, as one-hand sessions with nothing recorded but the
raw frames.
"""

import datetime
import gzip
import hashlib
import json
import math
import queue
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from gesture_control import config
from gesture_control.config import RECORDER_FLUSH_EVERY, RECORDER_QUEUE_SIZE
from gesture_control.dictation import FIST_PROFILE
from gesture_control.dual_pinch import ClipTransform
from gesture_control.gestures import GestureFacts
from gesture_control.identity import TRACK_IDS
from gesture_control.interaction import DictationShortcut, Drag, Move, Press, Release, Scroll
from gesture_control.mapping import Display
from gesture_control.pipeline import HandState
from gesture_control.signals import (
    SCHEMA_VERSION,
    CameraFrameMeta,
    HandObservation,
    Landmark,
    RawSignalFrame,
    decode,
    encode,
    to_ns,
)

FORMAT, VERSION = "gesture-control-recording", 2
MANIFEST, SIGNALS, ANNOTATIONS = "manifest.json", "signals.jsonl.gz", "annotations.jsonl"
WATCH = "watch"  # the second camera's recording of the same session, inside the session's folder
TOGGLES = ("control", "clicking", "drag", "two_hand")
ANNOTATION_LABELS = (
    "expected_click", "expected_scroll_start", "expected_scroll_end", "expected_drag", "expected_no_action",
    "pointer_target", "hand_stationary", "hand_intentional_move", "head_turned_away",
)
ONSET = "onset"  # the moment a scenario's emergency begins (key o); the lab runner times from it
_COMMANDS = {Move: "move", Drag: "drag", Press: "press", Release: "release", Scroll: "scroll"}


@dataclass(frozen=True)
class Frame:
    raw: RawSignalFrame
    recorded: Optional[dict] = None  # the rest of the line as it was written live; None in a V1 recording


@dataclass(frozen=True)
class Stall:
    timestamp_ns: int
    recorded: Optional[dict] = None


@dataclass(frozen=True)
class Toggle:
    timestamp_ns: int
    name: str


@dataclass(frozen=True)
class Heard:
    """A request Ruby understood during a watching session, as text: never audio.

    `kind` is "report" (with `argument` "card:self" or "card:other"), "okay", "help" or
    "confirm". The lab runner hands these to the scene at the moment they were heard.
    """
    timestamp_ns: int
    kind: str
    argument: Optional[str] = None


HEARD = ("report", "okay", "help", "confirm")


@dataclass(frozen=True)
class Placed:
    """Where the camera was said to be, and the upright the rules read against, from here on."""
    timestamp_ns: int
    view: Optional[str]
    upright: Optional[dict] = None


@dataclass(frozen=True)
class Seen:
    """Who this camera's face check has confirmed from here on: a name, or None."""
    timestamp_ns: int
    name: Optional[str]


@dataclass(frozen=True)
class Annotation:
    timestamp_ns: int
    label: str


@dataclass(frozen=True)
class Recording:
    width: int
    height: int
    events: tuple  # of Frame, Stall, Toggle, Heard, Placed and Seen, in the order they happened
    display: Optional[Display] = None  # the display it was recorded on; None in a V1 recording
    manifest: Optional[dict] = None
    annotations: tuple = ()
    truncated: bool = False  # the signals file ends mid-stream: the program did not close it


# --- What a line holds ------------------------------------------------------------------
def encode_commands(commands):
    rows = []
    for command in commands:
        if isinstance(command, ClipTransform):
            rows.append(["clip_transform", command.phase, command.scale, command.degrees, command.offset_x])
            continue
        if isinstance(command, DictationShortcut):
            if command.key_down is None:
                rows.append(["dictation_shortcut", command.track_id])
            else:
                rows.append(["dictation_start" if command.key_down else "dictation_stop", command.track_id])
            continue
        if isinstance(command, Scroll):
            rows.append(["scroll", command.pixels])
            continue
        pos = None if command.pos is None else [float(command.pos[0]), float(command.pos[1])]
        rows.append(["move", pos] if isinstance(command, Move) else [_COMMANDS[type(command)], pos, command.clicks])
    return rows


def encode_control(hands):
    def number(value):
        return None if math.isnan(value) else value

    return [{
        "track_id": hand.track_id, "seen": hand.seen,
        "index_ratio": number(hand.facts.index_ratio), "middle_ratio": number(hand.facts.middle_ratio),
        "pinched": hand.facts.pinched, "scrolling": hand.facts.scrolling, "scroll_live": hand.facts.scroll_live,
        "fingertip_steers": hand.facts.fingertip_steers, "settling": hand.facts.settling,
        "holding": hand.holding, "dragging": hand.dragging,
        "pointer_raw": hand.pointer_raw and list(hand.pointer_raw),
        "pointer_filtered": hand.pointer_filtered and list(hand.pointer_filtered),
    } for hand in hands]


def decode_control(rows):
    """The reverse of encode_control: the hands' control states as the intent rules read them."""
    def number(value):
        return float("nan") if value is None else value

    return tuple(HandState(
        row["track_id"], row["seen"],
        GestureFacts(number(row["index_ratio"]), number(row["middle_ratio"]), row["pinched"], row["scrolling"],
                     row["scroll_live"], row["fingertip_steers"], row["settling"]),
        row["holding"], row["dragging"],
        row["pointer_raw"] and tuple(row["pointer_raw"]), row["pointer_filtered"] and tuple(row["pointer_filtered"]),
    ) for row in rows)


def encode_result(result):
    """What the pipeline produced for one frame or stall, as it is written to a line."""
    payload = {"derived": encode(result.derived), "intent": encode(result.intent),
               "control": encode_control(result.hands), "commands": encode_commands(result.commands)}
    if result.lab is not None:
        payload["lab"] = encode(result.lab)
    if result.transform_ready is not None:
        payload["transform_ready"] = result.transform_ready
    return payload


# --- Writing ----------------------------------------------------------------------------
def new_manifest(session_id, camera, display, models, label=None, notes=None, *,
                 wispr_flow=False, control_on=False, lab_mode=None, desktop_transform=False, two_hand=True,
                 steady_pointer=False, vertical="control"):
    """camera: the CameraFrameMeta of the first frame. models: {name: path of the model file}."""
    root = Path(__file__).resolve().parent.parent

    def git(*args):
        try:
            return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return None  # not a checkout, or no git: the recording is still worth having

    return {
        "format": FORMAT, "version": VERSION, "schema_version": SCHEMA_VERSION,
        "session_id": session_id,
        "created": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "git_commit": git("rev-parse", "HEAD"), "git_branch": git("rev-parse", "--abbrev-ref", "HEAD"),
        "camera": {"source_name": camera.source_name, "width": camera.width, "height": camera.height,
                   "nominal_fps": camera.nominal_fps, "mirrored_for_display": camera.mirrored_for_display},
        "display": {"x": display.x, "y": display.y, "width": display.width, "height": display.height},
        "tuning": {name: value for name, value in vars(config).items() if name.isupper()},
        "models": {name: hashlib.sha256(Path(path).read_bytes()).hexdigest() for name, path in models.items()},
        "experiment_label": label, "notes": notes,
        "control_profile": {"wispr_flow": wispr_flow, "control_on": control_on,
                            "dictation_gesture": FIST_PROFILE, "lab_mode": lab_mode,
                            "desktop_transform": desktop_transform, "two_hand": two_hand,
                            "steady_pointer": steady_pointer, "vertical": vertical},
    }


class SessionRecorder:
    """Writes one session. Refuses to overwrite an existing one.

    The control loop only hands records over; a background thread turns them into JSON and
    writes them. If that thread falls behind, records are dropped and counted, so recording
    can never hold up the cursor. If writing fails for any reason, recording stops, the
    reason is kept in `error` for the preview and the manifest, and control carries on.
    """

    def __init__(self, folder, manifest):
        self.folder = Path(folder)
        self.frames = self.dropped = 0
        self.error = None  # the exception that stopped the recording, if one did
        self._manifest = manifest
        self.folder.mkdir(parents=True)
        self._write_manifest()
        self._queue = queue.Queue(RECORDER_QUEUE_SIZE)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def frame(self, raw, result):
        self.frames += self._offer("signal_frame", raw.processed_timestamp_ns, raw, result)

    def stall(self, result):
        self._offer("camera_stall", result.timestamp_ns, None, result)

    def toggle(self, timestamp_ns, name):
        self._offer("toggle", timestamp_ns, name, None)

    def annotate(self, timestamp_ns, label):
        self._offer("annotation", timestamp_ns, label, None)

    def heard(self, timestamp_ns, kind, argument=None):
        self._offer("ruby_heard", timestamp_ns, (kind, argument), None)

    def place(self, timestamp_ns, view, upright):
        self._offer("camera_place", timestamp_ns, (view, upright), None)

    def person(self, timestamp_ns, name):
        self._offer("camera_person", timestamp_ns, name, None)

    def close(self):
        """Write out everything still queued, then the final counts. Safe to call twice."""
        while self._thread.is_alive():
            try:
                self._queue.put(None, timeout=0.1)
            except queue.Full:
                continue
            self._thread.join()
        self._manifest.update(frames=self.frames, dropped_records=self.dropped,
                              error=None if self.error is None else str(self.error))
        self._write_manifest()

    def _offer(self, *record):
        if self.error is not None:
            return False
        try:
            self._queue.put_nowait(record)
        except queue.Full:
            self.dropped += 1
            return False
        return True

    def _write_manifest(self):
        (self.folder / MANIFEST).write_text(json.dumps(self._manifest, indent=2) + "\n")

    def _run(self):
        try:
            with gzip.open(self.folder / SIGNALS, "wt") as signals, open(self.folder / ANNOTATIONS, "w") as annotations:
                written = 0
                while (record := self._queue.get()) is not None:
                    kind, timestamp_ns, subject, result = record
                    row = {"record_type": kind, "schema_version": SCHEMA_VERSION, "timestamp_ns": timestamp_ns}
                    if kind == "annotation":
                        annotations.write(json.dumps({"timestamp_ns": timestamp_ns, "label": subject}) + "\n")
                        annotations.flush()
                        continue
                    if kind == "toggle":
                        row["name"] = subject
                    elif kind == "ruby_heard":
                        row["kind"], row["argument"] = subject
                    elif kind == "camera_place":
                        row["view"], row["upright"] = subject
                    elif kind == "camera_person":
                        row["name"] = subject
                    else:
                        if subject is not None:
                            row["raw"] = encode(subject)
                        row.update(encode_result(result))
                    signals.write(json.dumps(row, separators=(",", ":")) + "\n")
                    written += 1
                    if written % RECORDER_FLUSH_EVERY == 0:
                        signals.flush()  # so a run that is killed keeps all but its last second
        except Exception as error:  # a full disk, or a record that cannot be written: recording ends, and says so
            self.error = error


# --- Reading ----------------------------------------------------------------------------
def load(path):
    """A V2 session folder or a V1 .jsonl file, as a Recording."""
    path = Path(path)
    return _load_session(path) if path.is_dir() else _load_v1(path)


def _load_session(folder):
    manifest = json.loads((folder / MANIFEST).read_text())
    if manifest.get("format") != FORMAT:
        raise ValueError(f"{folder} is not a gesture-control recording")
    if manifest.get("version") != VERSION:
        raise ValueError(f"{folder} is recording version {manifest.get('version')}; this code reads versions 1 and {VERSION}")
    events, truncated = [], False
    with gzip.open(folder / SIGNALS, "rt") as signals:
        try:
            for line in signals:
                row = json.loads(line)
                kind, timestamp_ns = row["record_type"], row["timestamp_ns"]
                if kind == "toggle":
                    if row["name"] not in TOGGLES:
                        raise ValueError(f"{folder}: unknown toggle {row['name']!r}")
                    events.append(Toggle(timestamp_ns, row["name"]))
                    continue
                if kind == "ruby_heard":
                    if row["kind"] not in HEARD:
                        raise ValueError(f"{folder}: unknown request {row['kind']!r}")
                    events.append(Heard(timestamp_ns, row["kind"], row.get("argument")))
                    continue
                if kind == "camera_place":
                    events.append(Placed(timestamp_ns, row["view"], row.get("upright")))
                    continue
                if kind == "camera_person":
                    events.append(Seen(timestamp_ns, row["name"]))
                    continue
                recorded = {key: row[key] for key in ("derived", "intent", "control", "commands")}
                if "lab" in row:
                    recorded["lab"] = row["lab"]
                if "transform_ready" in row:
                    recorded["transform_ready"] = row["transform_ready"]
                if kind == "signal_frame":
                    events.append(Frame(decode(RawSignalFrame, row["raw"]), recorded))
                elif kind == "camera_stall":
                    events.append(Stall(timestamp_ns, recorded))
                else:
                    raise ValueError(f"{folder}: unknown record type {kind!r}")
        except EOFError:
            truncated = True  # killed before it could close the file: everything flushed so far is good
    notes = folder / ANNOTATIONS
    annotations = tuple(Annotation(row["timestamp_ns"], row["label"])
                        for row in map(json.loads, notes.read_text().splitlines())) if notes.exists() else ()
    camera, display = manifest["camera"], manifest["display"]
    return Recording(camera["width"], camera["height"], tuple(events),
                     Display(display["x"], display["y"], display["width"], display["height"]),
                     manifest, annotations, truncated)


def _load_v1(path):
    with open(path) as f:
        rows = [json.loads(line) for line in f if line.strip()]
    header = rows[0] if rows else {}
    if header.get("format") != FORMAT:
        raise ValueError(f"{path} is not a gesture-control recording")
    if header.get("version") != 1:
        raise ValueError(f"{path} is recording version {header.get('version')}; a single file must be version 1")
    width, height = header["width"], header["height"]
    events = []
    for row in rows[1:]:
        timestamp_ns = to_ns(row["t"])
        if "toggle" in row:
            if row["toggle"] not in TOGGLES:
                raise ValueError(f"{path}: unknown toggle {row['toggle']!r}")
            events.append(Toggle(timestamp_ns, row["toggle"]))
        else:
            events.append(Frame(v1_frame(len(events), timestamp_ns, width, height, row["hand"])))
    return Recording(width, height, tuple(events))


def v1_frame(frame_id, timestamp_ns, width, height, points):
    """The raw frame for what V1 recorded: one time, and x and y of one hand's landmarks (or None)."""
    hands = () if points is None else (HandObservation(
        TRACK_IDS[0], timestamp_ns, None, None, 1.0, tuple(Landmark(p[0], p[1], None) for p in points), None, True),)
    camera = CameraFrameMeta(frame_id, timestamp_ns, width, height, None, "v1-recording", True)
    return RawSignalFrame(SCHEMA_VERSION, camera, timestamp_ns, hands, None, None, None)
