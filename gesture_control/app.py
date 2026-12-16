"""GestureLayer for macOS.

Built-in camera -> MediaPipe hand landmarks -> cursor, click, drag and scroll.
Gestures: thumb+index pinch = click, two quick pinches = double-click (open),
thumb+middle pinch held while moving the hand up/down = scroll.
Everything runs locally. No frame is saved or leaves the Mac.

Run:   .venv/bin/python -m gesture_control
       .venv/bin/python -m gesture_control --record NAME   (also saves the measured signals,
                                                            never images, to recordings/NAME/)
From any app:
    Control+Option+Command+M  toggle mouse control. Switching it off lets go of the mouse button.
Keys (the preview window must be focused):
    m  toggle mouse control (starts OFF: landmark-only view)
    c  toggle pinch click
    d  toggle drag (pinch-hold) instead of instant click
    r  reset metrics
    x  detailed exoskeleton: the whole body, how sure each point is, angles, whose hand (medical, lab)
    h  switch between the HUD and the debug view (every pipeline reading, as text)
    l  the HUD's layer menu (then a letter switches a layer)     Tab  the next layer preset
    1-9  while recording: mark this moment (the list is printed when recording starts)
    q / Esc  quit and print the metrics summary
"""

import argparse
import os
import re
import signal
import subprocess
import sys
import threading
import time
import types
from time import monotonic
from datetime import datetime
from pathlib import Path

import cv2

from gesture_control import identity
from gesture_control.cameras import (
    both_words, faces_learnt, forget_faces, learnt_on, missing_words, other, remember, remembered, remembered_both,
    spoken, unlearnt_words, which_words,
)
from gesture_control.capture import (
    CameraUnavailable, CameraWatch, LatestFrame, describe, light, open_camera, present,
)
from gesture_control.config import (
    CAMERA_GIVE_UP_S, CAMERA_STALL_S, CAMERAS, DEFAULT_CAMERA, HAND_GONE_S, WATCH_MODE, IDENTITY_ASK_WAIT_S, OBJECT_ASK_WAIT_S, OBJECTS_INTERVAL_S, SURE_VISIBILITY,
    HELD_INTERVAL_S, THING_CARD_S, VISION_WAIT_S, CALIBRATE_S, VIEW_CHECK_S, LINK_FRESH_S, VOICE_LINK_S,
)
from gesture_control.diagnostics import Metrics, control_banner, draw_overlay, status_lines
from gesture_control.dual_pinch import ClipTransform
from emergency.continuity import BodyContinuity, body_in_view
from gesture_control.body_profile import BodyProfiles, KeychainBodies, describe as describe_profile
from gesture_control.body_check import TAPED
from gesture_control.body_scan import SAID, BodyScan, closing_words, kept, note_block
from gesture_control.family import write_body_scan
from gesture_control.scan_pictures import ScanPictures
from gesture_control.scan_pictures import clear as clear_scan_pictures
from gesture_control.derive import body_signals, side_line
from emergency.activity import describe as describe_activity
from emergency.breathing import describe as describe_breathing
from emergency.face_signs import describe as describe_face
from emergency.health_profile import KeychainHealth, OnFile, open_form
from gesture_control.face_id import PERSON_ID, KeychainFaces, LatestIdentity, Person, heard_person, linked_person, look
from emergency.posture import OUT_OF_VIEW, classify
from gesture_control.body import LatestModel, OneReading
from gesture_control.head import LatestHead
from gesture_control.hotkey import SHORTCUT_NAME, GlobalHotkey
from gesture_control.hud import Hud, HudFacts, placed, reading, side_by_side
from gesture_control.layers import BODY_LAYERS, Layers, describe as describe_layers
from gesture_control.interaction import DictationShortcut, Drag, Move, Press, Release
from gesture_control.kokoro_voice import DEFAULT_VOICE, available_voices
from gesture_control.lab import MODES
from gesture_control.lab_view import render_lab
from gesture_control.output import QuartzMouseOutput, ensure_event_access
from gesture_control.held import HeldLook, best as best_held
from gesture_control.openai_ruby import api_key
from gesture_control.perception import FaceLandmarker, HandLandmarker, ObjectDetector, PoseLandmarker, ThingEmbedder
from emergency.rooms import RoomWatch, room_names
from gesture_control.things import EMPTY, Teaching, Things, spoken_name
from gesture_control.vision import DetailedLook, face_in_close_up
from gesture_control.room import Room
from gesture_control.surroundings import describe as describe_surroundings, holding_reply, seen_reply, surroundings
from gesture_control.pipeline import Pipeline
from gesture_control.recording import ANNOTATION_LABELS, ONSET, WATCH, SessionRecorder, new_manifest
from gesture_control.watch_camera import WatchingCamera
from gesture_control.ruby import (
    EMERGENCY_REPLY, Command, CommandRequest, RubyAsleep, RubyListener, RubyUnavailable,
)
from emergency.assist import SandboxAssist, load_contacts
from gesture_control.cards import REVIEW
from emergency.medical import MedicalWatch, linked_flags
from emergency.observations import overlay_lines
from gesture_control.sender import SenderAgent, SimulatedSender
from gesture_control.places import NearbyPlaces
from gesture_control.signals import SCHEMA_VERSION, CameraFrameMeta, RawSignalFrame, to_ns, to_seconds
from gesture_control.skeleton import LabNarration, draw_exoskeleton
from gesture_control.terminal_session import (
    SessionCommands, TerminalError, publish_gesture_status, run_terminal_session, spoken_off,
)
from gesture_control.vertical import CURSOR_STILL, WATCHING, Vertical, parse_vertical
from gesture_control.views import (
    FRONT, SIDES, KeychainUprights, Look, Uprights, check_words, place as place_camera, place_words, view_line,
    views as camera_places, where_words,
)

# Tuning values live in gesture_control/config.py. What stays here is not tuning.
ROOT = Path(__file__).resolve().parent.parent  # the repository: the model and recordings live beside the package
MODEL_PATH = ROOT / "models" / "hand_landmarker.task"
FACE_MODEL_PATH = ROOT / "models" / "face_landmarker.task"
POSE_MODEL_PATH = ROOT / "models" / "pose_landmarker_heavy.task"
OBJECT_MODEL_PATH = ROOT / "models" / "efficientdet_lite2.tflite"  # the most accurate of the three (B1)
EMBEDDER_PATH = ROOT / "models" / "mobilenet_v3_large_embedder.tflite"  # his taught things (things.py)
FACE_DETECTOR_PATH = ROOT / "models" / "face_detection_yunet_2023mar.onnx"
FACE_RECOGNIZER_PATH = ROOT / "models" / "face_recognition_sface_2021dec.onnx"
RECORDINGS_DIR = ROOT / "recordings"
CONTACTS_PATH = Path(__file__).resolve().parent / "assist_contacts.json"
TOGGLE_KEYS = {ord("m"): "control", ord("c"): "clicking", ord("d"): "drag"}


def gesture_status(pipeline, hands_detected, camera_active, vertical, session_id, revision, events_allowed,
                   incident=None, person=None, layers=None, cameras=None, surroundings_seen=None, rooms=None):
    status = {
        "session_id": session_id,
        "revision": revision,
        "updated_at": monotonic(),
        "gesture_layer": "running",
        "vertical": vertical.value,
        "camera": "active" if camera_active else "stalled",
        "hands_detected": hands_detected,
        "interaction_mode": "two_hand" if pipeline.two_hand else "single_hand",
        "mouse_control": "on" if pipeline.control and events_allowed else "off",
        "clicking": "on" if pipeline.clicking else "off",
        "drag": "on" if pipeline.drag else "off",
    }
    if incident is not None:
        status["incident"] = incident
    if person is not None:
        status["person"] = person_words(person)
    if layers is not None:  # what the HUD shows, so Ruby can say it and offer more
        status["display"] = {"layers": sorted(layers.shown()), "preset": layers.preset_name}
    if cameras is not None:  # which camera has gesture control, and which are connected: facts, for Ruby
        status["cameras"] = cameras
    if surroundings_seen:  # what the cameras saw, in words: never a picture (owner, 6 December 2026)
        status["surroundings"] = surroundings_seen
    if rooms:  # the other rooms Ruby watches, each with its own open incident (docs/rooms/PLAN.md)
        status["rooms"] = rooms
    return status


_PERSON_WORDS = {
    "no_face": "no one in view",
    "checking": "checking who this is",
    "unknown": "someone I don't know",
    "uncertain": "a face I can't read clearly",
    "body_only": "someone whose face I can't see",
}


class KeepAwake:
    """While the medical layer watches, the Mac does not fall asleep on its own (scope E04).

    `caffeinate -i` stops idle sleep only. Closing the lid still sleeps the Mac, and then nothing
    is watched; the README says so. `-w` ends it with this process, even after a crash.
    """

    def __init__(self):
        self._process = None

    def set(self, on):
        if on and self._process is None:
            self._process = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])
        elif not on and self._process is not None:
            self._process.terminate()
            self._process.wait()
            self._process = None


# A watching session ends when the camera stops (CAMERA_GIVE_UP_S); it is said, so the medical
# layer is never silently off (scope E03, E10).
_BLIND_END = "The camera stopped, so the medical layer has stopped. I'm not watching over you."


def person_words(person):
    """Who is in view, in words. A name only when it is confirmed."""
    if person.state == "named":
        if person.by_camera:
            return f"{person.name} (named through {CAMERAS[person.by_camera][1]})"
        if person.by_voice:
            return f"{person.name} (by voice, the one person in view)"
        return f"{person.name} (face hidden, followed by body)" if person.by_body else person.name
    if person.state == "body_only" and person.posture:
        return f"{_PERSON_WORDS['body_only']} ({person.posture})"
    return _PERSON_WORDS[person.state]


def who_reply(person):
    if person is None:
        return "Face recognition is off, sir: its model files are missing. See README.md (Setup)."
    if person.state == "named":
        if person.by_camera:
            return f"I can see {person.name}: {CAMERAS[person.by_camera][1]} recognised their face."
        if person.by_voice:
            return (f"I can see one person, and the voice I just heard was {person.name}'s, "
                    "so I take it to be them. I haven't seen their face.")
        if person.by_body:
            return f"I can see {person.name}, though not their face: I've kept track of them by their body."
        return f"I can see {person.name}."
    return {"no_face": "I can't see anyone right now.",
            "checking": "I can see a face. I'm still checking who it is.",
            "unknown": "I can see someone I don't know.",
            "uncertain": "I can see a face, but not clearly enough to know who it is.",
            "body_only": "I can see someone, but not their face, so I can't tell who it is."}[person.state]


VOICE_MODES = {
    Command.MOUSE_ON: ("control", True, "Mouse control is on, sir.", "Mouse control is already on, sir."),
    Command.MOUSE_OFF: ("control", False, "Mouse control is off, sir.", "Mouse control is already off, sir."),
    Command.CLICK_ON: ("clicking", True, "Clicking is on, sir.", "Clicking is already on, sir."),
    Command.CLICK_OFF: ("clicking", False, "Clicking is off, sir.", "Clicking is already off, sir."),
    Command.DRAG_ON: ("drag", True, "Drag is on, sir.", "Drag is already on, sir."),
    Command.DRAG_OFF: ("drag", False, "Drag is off, sir.", "Drag is already off, sir."),
}
EDITS_TARGET_STATUS = {
    "preview": "resize or rotate video", "zoom": "zoom timeline",
    "trim_start": "trim clip start on release", "trim_end": "trim clip end on release",
}
MARKERS = {ord("v"): "voluntary_movement", ord("i"): "involuntary_movement", ord("o"): ONSET}
_VERTICAL_REPLY = {
    Vertical.CONTROL: ("Gesture control is on, sir.", "Gesture control is already on, sir."),
    Vertical.MEDICAL: ("The medical layer is on, sir. The cursor stays still.",
                       "The medical layer is already on, sir."),
    Vertical.COMBINED: ("Gesture control and the medical layer are on, sir.",
                        "Gesture control and the medical layer are already on, sir."),
    Vertical.LAB: ("The lab is open, sir. Its alerts are simulated. The cursor stays still.",
                   "The lab is already open, sir."),
}
_NO_WORKSHOP = "I'm watching over you here, sir. Stop this first, then ask me for the workshop."
_OPEN_INCIDENT = "An alert is open, sir. Tell me you're okay first, or say that you need help."


def session_arguments(name, *, record, vertical, label=None, notes=None):
    """The GestureLayer process Ruby starts for one vertical. It uses the remembered camera (cameras.py)."""
    arguments = ["--record" if record else "--analyze", name]
    if label is not None:
        arguments.append(f"--label={label}")
    if notes is not None:
        arguments.append(f"--notes={notes}")
    if vertical is Vertical.WORKSHOP:
        return []  # a program of its own, which keeps no recording
    if vertical in CURSOR_STILL:
        return ["--vertical", vertical.value, *arguments]
    if vertical is Vertical.COMBINED:
        return ["--unified", "--vertical", "combined", *arguments]
    return ["--unified", *arguments]


def _release_only(command):
    """A command that lets go of something already held. The medical layer may still post these."""
    if isinstance(command, Release):
        return True
    if isinstance(command, DictationShortcut) and command.key_down is False:
        return True
    return isinstance(command, ClipTransform) and command.phase in ("end", "cancel")


def commands_for_vertical(vertical, commands):
    """Drop pointer, click, scroll and new shortcuts while the medical layer or the lab owns the session."""
    if vertical not in CURSOR_STILL:
        return commands
    return tuple(command for command in commands if _release_only(command))
# Ways the program is told to stop other than q or Ctrl-C: `kill`, and the terminal window closing.
STOP_SIGNALS = (signal.SIGTERM, signal.SIGHUP)
PREVIEW_IDLE_S = 0.05  # with no new frame to show, how long the preview waits before it looks at the keys anyway


class LatestPreview:
    """The newest frame for the preview, handed from the processing thread to the main thread.

    The preview window lives on the main thread (macOS draws windows only there), and drawing
    it can be slow: with a full-screen game in front, showing a frame and reading the keys took
    about 95 ms (experiments/loop_timing.py). So the cursor is worked out on its own thread and
    never waits for the preview. Publishing returns at once; a frame the preview has not got
    to yet is replaced by the newer one.
    """

    def __init__(self):
        self.closed = False
        self._cond = threading.Condition()
        self._snapshot = None

    def publish(self, snapshot):
        with self._cond:
            self._snapshot = snapshot
            self._cond.notify()

    def take(self, timeout):
        """The newest snapshot not yet taken, or None after `timeout` seconds or once closed."""
        with self._cond:
            self._cond.wait_for(lambda: self._snapshot is not None or self.closed, timeout)
            snapshot, self._snapshot = self._snapshot, None
            return snapshot

    def close(self):
        with self._cond:
            self.closed = True
            self._cond.notify_all()


def _stop(signum, frame):
    raise SystemExit(0)  # unwinds through main()'s cleanup, so no button is left held


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m gesture_control", description="GestureLayer controls the Mac with hand gestures from the built-in camera.")
    sessions = parser.add_mutually_exclusive_group()
    sessions.add_argument("--record", metavar="NAME", help="save signals to recordings/NAME")
    sessions.add_argument("--analyze", metavar="NAME", help="record signals and write a local report on exit")
    parser.add_argument("--label", help="experiment label for a recording")
    parser.add_argument("--notes", help="experiment notes for a recording")
    parser.add_argument("--wispr-flow", action="store_true", help="hold Fn with a fist and release it with an open palm")
    parser.add_argument("--control-on", action="store_true", help="start with system gestures enabled")
    parser.add_argument("--observe", action="store_true", help="disable system actions for this run")
    parser.add_argument("--two-hand-lab", nargs="?", const="transform", choices=MODES,
                        help="open an opt-in two-hand workspace (default: transform)")
    parser.add_argument("--two-hand-transform", action="store_true",
                        help="use both hands on Edits' preview and timeline")
    parser.add_argument("--unified", action="store_true",
                        help="start V2 and Wispr Flow with system-wide V3 gestures")
    parser.add_argument("--vertical", choices=[item.value for item in Vertical if item is not Vertical.WORKSHOP],
                        default=Vertical.CONTROL.value,
                        help="control, medical (camera on, cursor still), combined, or lab "
                             "(the medical sandbox: cursor still, alerts simulated)")
    parser.add_argument("--camera", choices=list(CAMERAS),
                        help=f"which camera has gesture control, by name; remembered for the next runs "
                             f"(first time: {DEFAULT_CAMERA}). Never another one in its place")
    parser.add_argument("--both-cameras", action=argparse.BooleanOptionalAction, default=None,
                        help="combined mode: the other camera watches the body, face and surroundings at 1080p "
                             "while this one has gesture control; remembered for the next runs")
    parser.add_argument("--body-on-both", action="store_true",
                        help="combined mode: track the body on the camera with gesture control too, for this run "
                             "(default: only the watching camera)")
    parser.add_argument("--ruby", action="store_true", help="start Ruby's local voice controls with the camera off")
    parser.add_argument("--ruby-woken", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--ruby-voice", metavar="NAME", help=f"local Kokoro voice (default: {DEFAULT_VOICE})")
    parser.add_argument("--list-ruby-voices", action="store_true", help="list the installed Kokoro voice profiles")
    parser.add_argument("--ruby-session", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.ruby_woken and not args.ruby:
        parser.error("--ruby-woken requires --ruby.")
    if args.ruby_session is not None and (args.ruby or (args.vertical == "control" and not args.unified)):
        parser.error("--ruby-session is for Ruby's GestureLayer Terminal.")
    args.unified |= args.ruby
    if args.vertical in ("medical", "lab") and (args.unified or args.control_on or args.wispr_flow
                                                or args.two_hand_transform or args.two_hand_lab):
        parser.error(f"the {'lab' if args.vertical == 'lab' else 'medical layer'} keeps the cursor still "
                     "and runs on its own.")
    if args.ruby_voice and not args.ruby:
        parser.error("--ruby-voice requires --ruby.")
    if args.list_ruby_voices or args.ruby_voice:
        try:
            voices = available_voices()
        except (OSError, ValueError) as error:
            parser.exit(1, f"Ruby could not read the local Kokoro voice catalog: {error}\n")
        if args.list_ruby_voices:
            print("\n".join(voices))
            return 0
        if args.ruby_voice not in voices:
            parser.error(f"unknown Ruby voice {args.ruby_voice!r}. See --list-ruby-voices.")
    if args.unified and (args.observe or args.two_hand_lab or args.two_hand_transform):
        parser.error("--unified already includes desktop gestures and needs its own run.")
    if args.observe and (args.control_on or args.wispr_flow):
        parser.error("--observe cannot be combined with --control-on or --wispr-flow")
    if args.observe and args.two_hand_lab == "aim":
        parser.error("aim uses the system pointer. Choose a canvas or coordination mode with --observe.")
    if args.two_hand_transform and (args.observe or args.two_hand_lab):
        parser.error("--two-hand-transform uses the desktop profile. Run it without --observe or --two-hand-lab.")
    session_name = args.analyze or args.record
    if session_name is not None and (Path(session_name).name != session_name or session_name == ".."):
        parser.error("use a session name without a folder path")
    record_path = RECORDINGS_DIR / session_name if session_name else None
    # With Ruby the name is where the numbering starts: rw01, rw01-2, rw01-3... (run_ruby).
    if record_path and record_path.exists() and not args.ruby:
        raise SystemExit(f"{record_path} already exists. Pick another name or delete it first.")

    if not MODEL_PATH.exists():
        raise SystemExit(f"Missing model file: {MODEL_PATH}\nSee README.md (Setup) for the download command.")
    if args.ruby:
        return run_ruby(args, session_name)
    if args.ruby_session is not None:
        with SessionCommands(args.ruby_session) as commands:
            return run_app(args, session_name, record_path, ruby=commands, two_hand=commands.two_hand)
    return run_app(args, session_name, record_path)


def _terminal_tty():
    try:
        tty = os.ttyname(sys.stdin.fileno())
    except OSError:
        return ""
    return tty if re.fullmatch(r"/dev/tty\w+", tty) else ""


def _close_ruby_window_later(tty):
    """Close Ruby's Terminal after this process has exited and the shell is idle."""
    match = 'tty of sessionTab is "%s" or windowName is "Ruby" or custom title of sessionTab is "Ruby"' % tty
    script = f"""
sleep 0.4
for _ in 1 2 3 4 5 6 7 8; do
    /usr/bin/osascript -e 'tell application id "com.apple.Terminal"
        repeat with sessionWindow in windows
            try
                if (count of tabs of sessionWindow) is 1 then
                    set sessionTab to tab 1 of sessionWindow
                    set windowName to name of sessionWindow
                    if ({match}) and not busy of sessionTab then
                        close sessionWindow
                    end if
                end if
            end try
        end repeat
    end tell' >/dev/null 2>&1
    sleep 0.25
done
"""
    subprocess.Popen(["/bin/bash", "-c", script], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _ruby_off():
    tty = _terminal_tty()
    folder = os.environ.get("RUBY_TERMINAL_DIR")
    if folder:
        try:
            (Path(folder) / "asleep").write_text(tty + "\n", encoding="ascii")
        except OSError:
            pass
    _close_ruby_window_later(tty)
    print("Ruby is off.", flush=True)
    return 0


def wake_body(frame):
    """(a body in view, its posture or None) in one frame: for a wake look that saw no face."""
    landmarker = PoseLandmarker(POSE_MODEL_PATH)
    try:
        seen = landmarker.detect(frame, 0.0)
    finally:
        landmarker.close()
    height, width = frame.shape[:2]
    derived = body_signals(seen, None, seen.source_timestamp_ns, width, height) if seen.valid else None
    named = classify(True, derived)
    return named not in (None, OUT_OF_VIEW), (named if named not in (None, OUT_OF_VIEW) else None)


def wake_look(camera=DEFAULT_CAMERA, owner=""):
    """(who is at the Mac as Ruby wakes or None, what Ruby says about the camera or None).

    The camera is open for at most WAKE_LOOK_S. When it cannot be opened Ruby says so aloud.
    """
    if not (FACE_DETECTOR_PATH.exists() and FACE_RECOGNIZER_PATH.exists()):
        print("Ruby did not look: no face models in models/. See README.md (Setup).", flush=True)
        return None, None
    started = time.perf_counter()
    enrolled = KeychainFaces().load()
    try:
        person = look(enrolled, FACE_DETECTOR_PATH, FACE_RECOGNIZER_PATH,
                      body=wake_body if POSE_MODEL_PATH.exists() else None, camera=camera)
    except (CameraUnavailable, cv2.error) as error:
        print(f"Ruby could not look: {error}", flush=True)
        return None, f"I couldn't look through {CAMERAS[camera][1]}, sir. {error}".split("\n")[0]
    print(f"Ruby looked through {CAMERAS[camera][1]} for {time.perf_counter() - started:.1f} s and sees: "
          f"{person_words(person)}. The camera is off again.", flush=True)
    if person.state != "named" and owner in enrolled and camera not in faces_learnt(owner):
        return person, unlearnt_words(camera)
    return person, None


def first_look(preferred, owner=""):
    """The wake look, through every connected camera at once (owner, 8 December 2026: "why are both
    the cameras not working at the same time to identify me?"). Each camera checks faces in its own
    pictures, and no camera names anyone from another's: the answer is the first camera, `preferred`
    first, whose own check named someone, and otherwise what `preferred` saw. A camera that is
    missing or will not open is said, never silently replaced. (who is at the Mac or None, what Ruby
    says or None)."""
    said = []
    if preferred not in present():
        said.append(f"{spoken(preferred)[0].upper()}{spoken(preferred)[1:]} isn't connected, sir.")
    cameras = [camera for camera in (preferred, *CAMERAS) if camera in present()]
    cameras = list(dict.fromkeys(cameras))
    looks = {}
    threads = [threading.Thread(target=lambda camera=camera: looks.__setitem__(camera, wake_look(camera, owner)),
                                name=f"wake-look-{camera}", daemon=True) for camera in cameras]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    seen = [(camera, *looks[camera]) for camera in cameras if looks.get(camera, (None, None))[0] is not None]
    named = next((entry for entry in seen if entry[1].state == "named"), None)
    chosen = named or (seen[0] if seen else None)
    for camera in cameras:
        person, warning = looks.get(camera, (None, None))
        if warning and (person is None or named is None):  # a camera that failed; or nobody named anywhere
            said.append(warning)
    if chosen is not None and chosen[0] != preferred and looks.get(preferred, (None, None))[0] is None:
        said.append(f"I looked through {spoken(chosen[0])} instead.")
    return (chosen[1] if chosen else None), " ".join(said) or None


def idle_look(camera, owner=""):
    """Ruby's answer, with nothing running, to "who do you see through the webcam": a wake look
    through that camera, opened and closed again."""
    person, warning = wake_look(camera, owner)
    if person is None:
        return warning or who_reply(None)
    words = f"Through {spoken(camera)}, {who_reply(person)}"
    return f"{words} {warning}" if warning else words


def run_ruby(args, base_name):
    previous_handlers = {sig: signal.signal(sig, _stop) for sig in STOP_SIGNALS}
    try:
        with RubyListener(voice=args.ruby_voice or DEFAULT_VOICE) as ruby:
            number = 1
            announce = args.ruby_woken
            # Her hearing loads while she looks, so the look costs no extra wait.
            if args.camera or args.both_cameras is not None:
                remember(args.camera or remembered(), both=args.both_cameras)
            owner = load_contacts(CONTACTS_PATH)[0]
            # She looks through every camera at once; the one with gesture control is asked first.
            person, warning = first_look(remembered(), owner) if announce else (None, None)
            if warning:
                ruby.speak(warning)
            while True:
                two_hand = ruby.wait_for_start(RECORDINGS_DIR, announce=announce, person=person, owner=owner,
                                               look=lambda camera: idle_look(camera, owner))
                announce = False
                if not isinstance(two_hand, bool):
                    two_hand = False
                vertical = getattr(getattr(ruby, "launch", None), "vertical", Vertical.CONTROL)
                if vertical not in Vertical:
                    vertical = Vertical.CONTROL
                if base_name:
                    name = base_name if number == 1 else f"{base_name}-{number}"
                    while (RECORDINGS_DIR / name).exists():
                        number += 1
                        name = f"{base_name}-{number}"
                else:
                    name = datetime.now().strftime("gesture-%Y%m%d-%H%M%S-%f")
                record_path = RECORDINGS_DIR / name
                arguments = session_arguments(name, record=bool(args.record), vertical=vertical,
                                              label=args.label, notes=args.notes)
                try:
                    status = run_terminal_session(ruby, ROOT, record_path, arguments,
                                                  two_hand=two_hand, vertical=vertical)
                except TerminalError as error:
                    print(f"Ruby could not manage the GestureLayer Terminal: {error}", flush=True)
                except RubyAsleep:
                    return _ruby_off()
                else:
                    print("GestureLayer stopped." if status == 0 else "GestureLayer Terminal finished.", flush=True)
                if record_path.exists():
                    print(f"Session files: {record_path}", flush=True)
    except RubyUnavailable as error:
        raise SystemExit(f"Ruby: {error}") from error
    except RubyAsleep:
        return _ruby_off()
    except KeyboardInterrupt:
        return 0
    finally:
        for sig, handler in previous_handlers.items():
            signal.signal(sig, handler)


def run_app(args, session_name, record_path, *, ruby=None, two_hand=False):
    """Run one camera session. Voice commands arrive from Ruby’s Terminal."""
    vertical = parse_vertical(args.vertical)
    wispr_flow = args.wispr_flow or args.unified
    desktop_transform = args.two_hand_transform or args.unified
    system_mode = vertical not in CURSOR_STILL and not args.observe and (
        args.two_hand_lab in (None, "aim") or wispr_flow)
    events_allowed = system_mode and ensure_event_access()
    if system_mode and not events_allowed:
        print("WARNING: no Accessibility permission, so cursor/click events will be ignored.\n"
              "  Grant it to your terminal app in System Settings > Privacy & Security > Accessibility,\n"
              "  then restart the terminal.")

    camera_choice = args.camera or remembered()  # which camera has gesture control
    try:
        cap = open_camera(camera_choice)
    except CameraUnavailable as error:
        raise SystemExit(str(error))
    if args.camera or args.both_cameras is not None:
        remember(camera_choice, both=args.both_cameras)
    print(f"Camera: {cap.name} ({camera_choice}), {CAMERAS[camera_choice][2][0]}x{CAMERAS[camera_choice][2][1]} "
          f"at {cap.fps} frames a second. The k key moves gesture control to the other camera.", flush=True)
    watch = CameraWatch()

    landmarker = HandLandmarker(MODEL_PATH)
    models = {"hand_landmarker": MODEL_PATH}
    head = None
    if FACE_MODEL_PATH.exists():
        head = LatestHead(FaceLandmarker(FACE_MODEL_PATH))
        models["face_landmarker"] = FACE_MODEL_PATH
    else:
        print(f"Head tracking is off: no model file at {FACE_MODEL_PATH}. See README.md (Setup). Hands work without it.")
    body_tracker = None
    if POSE_MODEL_PATH.exists():
        body_tracker = LatestModel(PoseLandmarker(POSE_MODEL_PATH))
        models["pose_landmarker"] = POSE_MODEL_PATH
    else:
        print(f"Body tracking is off: no model file at {POSE_MODEL_PATH}. See README.md (Setup). Hands and head work without it.")
    # The camera with gesture control follows the body too: always in the lab and the medical layer,
    # where the cursor is still, so both cameras' views are recorded and combined (owner, 8 December
    # 2026); in combined mode only when he asks (6 December 2026), since it would share the Mac with
    # the cursor. Its own model, so each camera's readings stay its own.
    body_both = (bool(args.body_on_both) or vertical in CURSOR_STILL) and body_tracker is not None
    control_body = LatestModel(PoseLandmarker(POSE_MODEL_PATH), name="body-control") if body_both else None
    objects_tracker = None
    if OBJECT_MODEL_PATH.exists():
        objects_tracker = LatestModel(ObjectDetector(OBJECT_MODEL_PATH), OBJECTS_INTERVAL_S, "objects")
        models["object_detector"] = OBJECT_MODEL_PATH
    else:
        print(f"The surroundings are off: no model file at {OBJECT_MODEL_PATH}. See README.md (Setup).")
    # In combined mode each camera has its own detector and close-ups: two angles on the room (room.py).
    control_objects = LatestModel(ObjectDetector(OBJECT_MODEL_PATH), OBJECTS_INTERVAL_S, "objects-control") \
        if OBJECT_MODEL_PATH.exists() else None
    things = Things()  # what he has taught Ruby: "this is my remote"
    held_models = {}  # "control" and "watch": close-ups of the hands, matched with his things
    if EMBEDDER_PATH.exists():
        for job in ("control", "watch"):
            held_models[job] = LatestModel(HeldLook(ThingEmbedder(EMBEDDER_PATH), things), HELD_INTERVAL_S,
                                           f"held-{job}")
        models["image_embedder"] = EMBEDDER_PATH
    else:
        print(f"Held things are off: no model file at {EMBEDDER_PATH}. See README.md (Setup).")
    room = Room()
    thing_card = None  # (until, HudFacts.thing) while the surroundings card shows
    carded = (None, float("-inf"))  # (the thing last shown by itself, when)
    teaching = None  # (request, Teaching) while "this is my remote" collects looks
    detailed_look = None  # (request, DetailedLook, HeldThing, camera, when) while a detailed look is out
    face_identity = None
    if FACE_DETECTOR_PATH.exists() and FACE_RECOGNIZER_PATH.exists():
        # Each look is noted against the camera it was learnt through, so Ruby can say when a face
        # was never learnt through the camera in use.
        face_identity = LatestIdentity(KeychainFaces(), FACE_DETECTOR_PATH, FACE_RECOGNIZER_PATH,
                                       on_learnt=lambda name: learnt_on(name, body_camera()))
    else:
        print("Face recognition is off: no face models in models/. See README.md (Setup).")
    # Body profiles are for enrolled people only, so they need face recognition (medical B6).
    profiles = BodyProfiles(KeychainBodies(), face_identity.names()) if face_identity is not None else None
    # Where each camera is, as he said, and each enrolled person's upright on it (views.py).
    camera_views = camera_places()
    uprights = Uprights(KeychainUprights(), face_identity.names()) if face_identity is not None else None

    def save_profiles():
        try:
            profiles.save()
        except OSError as error:
            print(f"Body profiles were not saved: {error}", flush=True)

    source_name, nominal_fps = describe(cap)
    frames = LatestFrame(cap)
    output = QuartzMouseOutput()
    identities = identity.HandIdentities()
    narration = LabNarration()
    continuity = BodyContinuity()  # keeps a confirmed name while the face is hidden (medical B7)
    agent = SenderAgent()
    places = NearbyPlaces()
    # Production and the lab each keep their own scene. The lab's sender cannot reach the network.
    health = KeychainHealth().load
    on_file = OnFile()  # for the profile card
    live_assist = SandboxAssist(agent, RECORDINGS_DIR / "incidents", CONTACTS_PATH, places, lab=False, health=health)
    lab_assist = SandboxAssist(SimulatedSender(), RECORDINGS_DIR / "incidents", CONTACTS_PATH, places, lab=True,
                               health=health)
    medical = MedicalWatch()  # the signs of the person in view, while a watching vertical runs
    medical_other = MedicalWatch()  # the other camera's own signs, when the body is followed on both
    other_identity = None  # face check for that camera; only a confirmed same name may add to his
    awake = KeepAwake()
    live_assist.observations = lab_assist.observations = medical.observations
    pipeline = Pipeline(output.display, wispr_flow=wispr_flow,
                        control_on=vertical not in CURSOR_STILL and (args.control_on or args.unified),
                        lab_mode=args.two_hand_lab, desktop_transform=desktop_transform,
                        two_hand=two_hand or not args.unified, steady_pointer=args.unified)
    edits = transforms = None
    metrics = Metrics()
    recorder = None
    recorder_failed = False
    stopped_by_voice = False

    had_hand = False
    seq, last_frame_t = 0, time.perf_counter()
    blind_until = float("-inf")  # after a camera switch: frames before this count as none (switch_camera)
    # Combined mode (C3): the other camera watches. Its readings get a pipeline and hand tracks of
    # their own, for the measurements only: nothing from them is ever sent.
    watcher = None
    watch_pipeline = watch_identities = watch_raw = watch_result = watch_recorder = None
    watched_seq = 0
    # A watching camera given a room name (rooms.py) watches that room's person, not a second angle
    # on the owner: its own medical layer and body model. Kept while its camera is off if an
    # incident there is open, so the check-in keeps counting.
    other_room = room_body = None
    rooms_on = False  # only when he asks Ruby, for this session; otherwise as before (owner, 6 December 2026)
    watched_before_rooms = False  # whether a second angle was on when he asked, to go back to it
    last_ns = None  # the time of the last frame or stall the pipeline was stepped with
    sent = None  # the screen position last sent to macOS
    # The pipeline, recorder, metrics and output belong to the processing thread. The main
    # thread touches them only while holding `in_use`: for a key press, and after the
    # processing thread has ended, to clean up.
    in_use = threading.Lock()
    stop = threading.Event()
    preview = LatestPreview()
    layers = Layers()  # which HUD layers show: the l menu and Tab on the preview thread, Ruby's commands here
    failure = []  # the exception that ended the processing thread, if one did
    tracked_stop = None
    revision = 0
    control_state = None
    visible_hands = None
    camera_active = False
    person = None  # who is in view, from face identity; None when it is off
    other_person = None  # who the other open camera sees: its own face check, or linked (linked_person)
    heard = None  # (VoiceCheck, session seconds) of the last sentence Ruby checked, while she runs
    asked_who = None  # (request, when) while "who do you see" waits for a fresh look
    scan = None  # the guided body scan while it runs (body_scan.py)
    scan_started = False  # the scan started the second camera
    scan_said = []  # what the scan's saving thread has for Ruby to say
    scan_pictures = None  # the scan's pictures, kept until it is saved (scan_pictures.py)
    clear_scan_pictures()  # any left by a scan that ended without its clean-up
    asked_what = None  # (request, command, when, the look before) while "what am I holding" waits for a fresh look
    # (request, WHO or SEE, [(camera, its look, offered frames by step)]) while "who do you see
    # through the webcam" waits: one look per camera, each with its own tracker.
    asked_look = None
    view_looks = {}  # camera -> the Look that checks where it is, once a session (views.py)
    views_checked = set()  # the cameras whose view Ruby has checked or been told this session
    calibrating = None  # the Look while "calibrate the cameras" runs
    placed_in = {}  # recording ("control" or "watch") -> the (view, upright) last written to it
    seen_in = {}  # recording ("control" or "watch") -> (the recorder, the name last written to it)
    body_from = None  # the camera the medical layer and the face check last read (body_camera)
    # In combined mode the cursor is let go and paused while Ruby checks on something the camera
    # noticed (SandboxAssist.holds_cursor): a slumped, fumbling or jerking hand must not click or drag
    # on whatever is open (docs/medical/REAL_WORLD.md).
    incident_paused = False

    def current_state():
        nonlocal revision, control_state
        flags = (vertical, pipeline.two_hand, pipeline.control, pipeline.clicking,
                 pipeline.drag, events_allowed)
        if flags != control_state:
            revision += 1
            control_state = flags
        return gesture_status(pipeline, visible_hands, camera_active, vertical, ruby.folder.name,
                              revision, events_allowed, scene().summary(), person, layers,
                              {"gesture_control": camera_choice, "frames_per_second": cap.fps,
                               "connected": sorted(watch.present),
                               "watching": watcher.choice if watcher is not None else None,
                               "places": dict(camera_views),
                               "body_followed_on": "both" if body_both else "one",
                               "faces_seen": {choice: person_words(who) for choice, who in faces_seen().items()}},
                              room.words(to_seconds(last_ns or 0), spoken),
                              [other_room.summary(vertical is Vertical.LAB)]
                              if other_room is not None and vertical in WATCHING else None)

    def asked_models(command):
        """The models a "what am I holding" or "what do you see" waits on, by name, that are running."""
        found = dict(held_models) if command is Command.HOLDING else {}
        if command is Command.SEE or not found:
            found |= {"objects": objects_tracker, "objects-control": control_objects}
        return {name: model for name, model in found.items() if model is not None and model.error is None}

    def show_thing(headline, first_row, thing, camera, moment):
        """Put a held thing on the surroundings card for THING_CARD_S (hud.py). With one camera, a
        frame on it in the picture too."""
        nonlocal thing_card
        recent = [seen.name for seen in room.seen(moment) if moment - seen.when <= THING_CARD_S
                  and not seen.in_hand and seen.sure]
        rows = [first_row, "In your hand", f"Through {spoken(camera)}"]
        if recent:
            rows.append("Also in view: " + ", ".join(recent[:4]))
        single = watcher is None and camera == camera_choice
        thing_card = (moment + THING_CARD_S, (headline.upper(), tuple(rows), thing.picture,
                                              thing.box if single else None))

    def holding_answer(thing, camera, hands_seen, moment, head_seen):
        """Ruby's words for "what am I holding?", and a detailed look started when it is not his."""
        nonlocal detailed_look
        if not hands_seen or thing is None:
            return "I can't see your hands. Hold it up where a camera can see it."
        if thing.name is not None:
            show_thing(f"Your {thing.name}", f"Taught · match {thing.similarity:.2f}", thing, camera, moment)
            return f"That's your {thing.name}."
        key = api_key()
        if not key:
            return "I don't know that one. Teach me: hold it up and say, this is my, then its name."
        points = None
        if head_seen is not None and head_seen.valid:  # where the face model saw the face, blurred whatever the detector finds
            points = [(point.x, point.y) for point in (head_seen.face_mesh or head_seen.face_landmarks or ())]
        known = face_in_close_up(points, thing.box, thing.detail.shape[0])
        detailed_look = (None, DetailedLook(thing.detail, FACE_DETECTOR_PATH, key, known=(known,) if known else ()),
                         thing, camera, time.perf_counter())
        return "Let me take a detailed look. I'm sending a close-up of your hand to OpenAI, with any face blurred."

    def scene():
        """The medical scene for this vertical: the lab's, or production's."""
        return lab_assist if vertical is Vertical.LAB else live_assist

    def cursor_locked():
        return args.observe or vertical in CURSOR_STILL

    def toggle(name):
        if name == "control" and cursor_locked():
            return
        send(pipeline.toggle(name))
        if recorder:
            recorder.toggle(last_ns or 0, name)  # recording carries on whatever control does
        if isinstance(ruby, SessionCommands):
            current_state()

    def set_two_hand(requested):
        if requested is not None and requested != pipeline.two_hand:
            toggle("two_hand")
            print("V3 two-hand mode" if requested else "V2 single-hand mode", flush=True)

    def set_vertical(requested):
        """Switch vertical. Entering the medical layer or the lab lets go of anything the cursor is holding.

        A switch that would leave an open production incident is refused: the medical layer
        runs in medical and combined mode, and nowhere else.
        """
        nonlocal vertical, events_allowed, hotkey, narration
        if requested is vertical:
            return "already_set", _VERTICAL_REPLY[requested][1]
        if ((live_assist.phase != "idle" or (other_room is not None and other_room.live.phase != "idle"))
                and requested not in (Vertical.MEDICAL, Vertical.COMBINED)):
            return "blocked", _OPEN_INCIDENT
        lab_assist.reset()
        if other_room is not None:
            other_room.reset_lab()
        if vertical not in WATCHING:  # nothing was watched meanwhile: no history to continue
            medical.reset()
            if other_room is not None:
                other_room.medical.reset()
        if requested in CURSOR_STILL:
            if not body_both and body_tracker is not None:
                track_body(True)  # both cameras' views, as when the session starts there
            narration = LabNarration()
            turning_off = pipeline.control
            releases = pipeline.set_flag("control", False) if turning_off else ()
            vertical = requested
            send(releases or ())
            if recorder is not None and turning_off:
                recorder.toggle(last_ns or 0, "control")
            scene().prepare()
            print("Lab. Alerts are simulated. The cursor stays still." if requested is Vertical.LAB
                  else "Medical layer. The cursor stays still.", flush=True)
            return "applied", _VERTICAL_REPLY[requested][0]
        if not events_allowed:
            events_allowed = ensure_event_access()
        vertical = requested
        if requested is Vertical.COMBINED:
            narration = LabNarration()
            live_assist.prepare()
        if hotkey is None and not args.observe:
            hotkey = GlobalHotkey(voice_control=True)
            if not hotkey.available:
                print(f"{SHORTCUT_NAME} is not available: macOS refused the keyboard listener.", flush=True)
        if events_allowed and not pipeline.control:
            releases = pipeline.set_flag("control", True)
            send(releases or ())
            if recorder is not None:
                recorder.toggle(last_ns or 0, "control")
        print("Gesture control and the medical layer." if requested is Vertical.COMBINED
              else "Gesture control.", flush=True)
        if events_allowed:
            return "applied", _VERTICAL_REPLY[requested][0]
        return "blocked", "Gesture control needs Accessibility before the cursor can move, sir."

    def shortcuts():
        """Apply pending controls and return True if Ruby asked to stop the session."""
        nonlocal tracked_stop, asked_who, asked_what, asked_look, teaching
        if hotkey is not None and vertical not in CURSOR_STILL:
            for _ in range(hotkey.pressed()):
                toggle("control")
                print(f"Mouse control {'ON' if pipeline.control else 'off'} ({SHORTCUT_NAME})")
            if args.unified or vertical is Vertical.COMBINED:
                set_two_hand(hotkey.requested_mode())
        if ruby is None:
            return False
        for entry in ruby.take_commands():
            request = entry if isinstance(entry, CommandRequest) else None
            command = request.command if request else entry
            if request is not None and request.expected is not None:
                state = current_state()
                if request.expected != (state["session_id"], state["revision"]):
                    ruby.reply_action(request, "blocked", "GestureLayer changed. Please ask again.", state)
                    continue
            ending = {Command.STOP: vertical is not Vertical.COMBINED,
                      Command.MEDICAL_OFF: vertical is Vertical.MEDICAL,
                      Command.LAB_OFF: vertical is Vertical.LAB}.get(command, False)
            if ending:
                tracked_stop = request if request and request.expected is not None else None
                return True
            if command is Command.LAYER:  # only the drawing changes, so it is done at once
                if request is not None and request.argument:
                    changed = layers.apply(request.argument)
                    ruby.reply_action(request, "applied" if changed else "already_set",
                                      describe_layers(request.argument) if changed else "It's already like that, sir.",
                                      current_state())
                continue
            if command is Command.QUIET:  # she finished a line: an urgent report's wait starts after its offer
                if vertical in WATCHING and request is not None and request.argument:
                    if recorder and request.argument == scene().urgent_offer:
                        recorder.heard(last_ns or 0, "quiet", request.argument)
                    scene().quiet(request.argument, to_seconds(last_ns or 0))
                continue
            if command is Command.URGENT:  # Ruby has spoken its card; a watching session opens an incident
                if vertical in WATCHING and request is not None and request.argument:
                    if recorder:
                        recorder.heard(last_ns or 0, "report", request.argument)
                    card, about = request.argument.split(":", 1)
                    for line in scene().report(card, about == "other", to_seconds(last_ns or 0)):
                        print(line, flush=True)
                        ruby.reply(line)
                continue
            if command in (Command.OKAY, Command.HELP, Command.CONFIRM):
                if vertical not in WATCHING:
                    ruby.reply(EMERGENCY_REPLY if command is Command.HELP else "That is for the medical layer, sir.")
                else:
                    kind = {Command.OKAY: "okay", Command.HELP: "help", Command.CONFIRM: "confirm"}[command]
                    if recorder:
                        recorder.heard(last_ns or 0, kind)
                    for line in scene().answer(kind, to_seconds(last_ns or 0)):
                        print(line, flush=True)
                        ruby.reply(line)
                continue
            if command is Command.WATCH:  # beside gesture control, or the medical layer on its own
                command = Command.COMBINED if vertical in (Vertical.CONTROL, Vertical.COMBINED) else Command.MEDICAL
            if command is Command.STOP:  # combined mode: gesture control stops, the medical layer stays
                outcome, text = set_vertical(Vertical.MEDICAL)
                if outcome == "applied":
                    text = "Gesture control is off, sir. The medical layer stays on."
            elif command is Command.MEDICAL_OFF and vertical is Vertical.COMBINED:
                outcome, text = set_vertical(Vertical.CONTROL)
                if outcome == "applied":
                    text = "The medical layer is off, sir. Gesture control stays on."
            elif command is Command.MEDICAL_OFF:
                outcome, text = "already_set", "The medical layer isn't on, sir."
            elif command is Command.LAB_OFF:
                outcome, text = "already_set", "The lab isn't open, sir."
            elif command is Command.WORKSHOP:  # beside gesture control alone, Ruby's side closes this first
                outcome, text = "blocked", _NO_WORKSHOP
            elif command is Command.WORKSHOP_OFF:
                outcome, text = "already_set", "The workshop isn't open, sir."
            elif command is Command.WHO:
                target = request.argument if request else None
                if face_identity is None or face_identity.error is not None or person is None:
                    outcome, text = "applied", who_reply(None if face_identity is None else person)
                elif target is None and watcher is None:  # answered from a fresh look in step()
                    face_identity.ask()
                    asked_who = (request, time.perf_counter())
                    continue
                else:  # a camera named, or both cameras on: a look through each, answered in step()
                    outcome, text, looks = start_looks(command, target)
                    if looks:
                        asked_look = (request, command, looks)
                        continue
            elif command is Command.SEE and request and request.argument \
                    and request.argument != looking_through():
                if objects_tracker is None or objects_tracker.error is not None:
                    outcome, text = "blocked", "I can't look at things right now: the object model isn't running."
                else:
                    outcome, text, looks = start_looks(command, request.argument)
                    if looks:
                        asked_look = (request, command, looks)
                        continue
            elif command is Command.TEACH_THING:
                name = (request.argument if request else "") or ""
                if not held_models:
                    outcome, text = "blocked", "I can't learn things right now: the close-up model isn't running."
                elif not name:
                    outcome, text = "blocked", "Tell me its name: hold it up and say, this is my, then the name."
                else:
                    teaching = (request, Teaching(name, time.perf_counter()))
                    outcome, text = "applied", (f"Hold {spoken_name(name)} up to a camera and turn it slowly."
                                                if name != EMPTY else "Hold your empty hand up to a camera, open.")
            elif command is Command.FORGET_THING:
                name = (request.argument if request else "") or ""
                outcome, text = ("applied", f"I've forgotten your {name}.") if things.forget(name) \
                    else ("blocked", f"I don't know a thing of yours called {name}.")
            elif command is Command.THINGS:
                known = things.names()
                outcome, text = "applied", ("You've taught me: " + ", ".join(f"your {name}" for name in known) + "."
                                            if known else "You haven't taught me any of your things yet. Hold one up "
                                                          "and say, this is my, then its name.")
            elif command in (Command.HOLDING, Command.SEE):
                waiting = asked_models(command)
                if not waiting:
                    outcome, text = "blocked", "I can't look at things right now: the object models aren't running."
                else:  # answered in step(), from a look taken after the question
                    asked_what = (request, command, time.perf_counter(),
                                  {name: model.latest()[0] for name, model in waiting.items()})
                    continue
            elif command is Command.ENROL:
                # No name said: the person named in view, or the owner while his face is not yet known.
                # Never the owner's name for a face that is not his ("remember me" from a visitor).
                owner = live_assist.owner
                name = (request.argument if request else None) or named_now() or \
                    (owner if owner and face_identity is not None and not face_identity.knows(owner) else None)
                if face_identity is None:
                    outcome, text = "blocked", who_reply(None)
                elif not name:
                    outcome, text = "blocked", "Tell me your name with it, such as: remember me, my name is Asha."
                elif face_identity.knows(name) and face_identity.enrol(name, to_seconds(last_ns or 0)):
                    outcome, text = "applied", (f"I'll add another look of {name} and keep it only on this Mac. "
                                                "Look at the camera and turn your head slowly left and right.")
                elif face_identity.enrol(name, to_seconds(last_ns or 0)):
                    outcome, text = "applied", (f"I'll remember your face as {name} and keep it only on this Mac. "
                                                "Look at the camera and turn your head slowly left and right.")
                else:
                    outcome, text = "blocked", "I'm already learning a face. Give me a moment."
            elif command is Command.BODY_SCAN:
                outcome, text = start_scan((request.argument if request else None) or named_now())
            elif command is Command.HEIGHT:
                outcome, text = tell_height(request.argument if request else None)
            elif command is Command.TAPE:
                outcome, text = tell_tape(request.argument if request else None)
            elif command is Command.HUSH:  # "Ruby, wait": the scan keeps its advice back; nothing else changes
                if scan is not None:
                    scan.hush(to_seconds(last_ns or 0))
                continue
            elif command is Command.BODY_SCAN_OFF:
                if scan is None:
                    outcome, text = "already_set", "No body scan is running."
                else:
                    scan.stop()  # ends on the next frame, keeping what was measured
                    outcome, text = "applied", "Stopping the scan. I'll keep what I measured."
            elif command is Command.FORGET_FACE:
                name = person.name if person is not None and person.state == "named" else None
                if face_identity is None:
                    outcome, text = "blocked", who_reply(None)
                elif name is None:
                    outcome, text = "blocked", "I don't recognise anyone right now, so I don't know whose face to forget."
                else:
                    face_identity.forget(name)
                    forget_faces(name)
                    if profiles is not None:
                        profiles.forget(name)
                    if uprights is not None:
                        uprights.forget(name)
                    KeychainHealth().forget(name)
                    outcome, text = "applied", (f"I've forgotten your face, your body profile, your calibration and "
                                                f"your health profile, {name}.")
            elif command is Command.HEALTH:
                name = person.name if person is not None and person.state == "named" else None
                if face_identity is None:
                    outcome, text = "blocked", who_reply(None)
                elif name is None:
                    outcome, text = "blocked", ("I need to recognise you first. Health profiles are only for people "
                                                "whose face I know: say remember my face.")
                elif open_form(name):
                    outcome, text = "applied", (f"I've opened your health profile in Terminal, {name}. Type your "
                                                "answers there; they stay on this Mac.")
                else:
                    outcome, text = "blocked", "I couldn't open Terminal for your health profile."
            elif command in (Command.MEDICAL, Command.COMBINED, Command.LAB) or (
                    command is Command.START and vertical is not Vertical.CONTROL):
                requested = {Command.MEDICAL: Vertical.MEDICAL, Command.COMBINED: Vertical.COMBINED,
                             Command.LAB: Vertical.LAB, Command.START: Vertical.CONTROL}[command]
                outcome, text = set_vertical(requested)
            elif command is Command.START:
                if not events_allowed:
                    outcome, text = "blocked", "Gesture control needs Accessibility before the cursor can move, sir."
                elif not pipeline.control:
                    toggle("control")
                    print("GestureLayer resumed.", flush=True)
                    outcome, text = "applied", "Gesture control is back on, sir."
                else:
                    outcome, text = "already_set", "Gesture control is already running, sir."
            elif command in VOICE_MODES:
                name, requested, done, already = VOICE_MODES[command]
                if name == "control" and requested and (cursor_locked() or not events_allowed):
                    outcome = "blocked"
                    text = ("The lab keeps the cursor still, sir." if vertical is Vertical.LAB
                            else "The medical layer keeps the cursor still, sir." if vertical is Vertical.MEDICAL
                            else "This session can't move the pointer.")
                else:
                    releases = pipeline.set_flag(name, requested)
                    if releases is None:
                        outcome, text = "already_set", already
                    else:
                        send(releases)
                        if recorder:
                            recorder.toggle(last_ns or 0, name)
                        print(f"{name} {'ON' if getattr(pipeline, name) else 'off'}", flush=True)
                        outcome, text = "applied", done
            elif command is Command.CAMERA_WHICH:
                outcome, text = "applied", which_words(camera_choice, watch.present, cap.fps,
                                                       watching=watcher.choice if watcher is not None else None)
            elif command is Command.CAMERA_PLACE and request is not None and request.argument:
                choice, view = request.argument.split(":", 1)
                place_camera(choice, view)
                camera_views[choice] = view
                views_checked.add(choice)  # what he said answers her question: she does not ask again
                outcome, text = "applied", place_words(choice, view)
            elif command is Command.CAMERA_WHERE:
                asked = (request.argument,) if request is not None and request.argument else None
                outcome, text = "applied", where_words(camera_views, asked)
            elif command is Command.CALIBRATE:
                outcome, text = start_calibrating()
            elif command in (Command.BODY_BOTH, Command.BODY_ONE):
                outcome, text = track_body(command is Command.BODY_BOTH)
            elif command in (Command.CAMERA_KREO, Command.CAMERA_MAC, Command.CAMERA_SWAP):
                choice = {Command.CAMERA_KREO: "kreo", Command.CAMERA_MAC: "mac"}.get(command) or other(camera_choice)
                outcome, text = switch_camera(choice)
            elif command in (Command.CAMERA_BOTH, Command.CAMERA_ONE):
                outcome, text = set_both(command is Command.CAMERA_BOTH)
            elif command in (Command.ROOMS_ON, Command.ROOMS_OFF):
                outcome, text = set_rooms(command is Command.ROOMS_ON)
            elif command in (Command.TWO_HAND_ON, Command.TWO_HAND_OFF):
                requested = command is Command.TWO_HAND_ON
                already = requested == pipeline.two_hand
                set_two_hand(requested)
                outcome = "already_set" if already else "applied"
                text = "You have access to both hands now, sir." if requested else "Single-hand mode is on, sir."
            else:
                continue
            if request:
                state = current_state()
                ruby.reply_action(request, outcome, text, state)
                try:
                    publish_gesture_status(ruby.folder, state)
                except OSError as error:
                    print(f"Ruby status was not written: {error}", flush=True)
            else:
                ruby.reply(text)
        return False

    def send(commands, transform_token=None):
        nonlocal sent
        for command in commands_for_vertical(vertical, commands):
            if isinstance(command, ClipTransform):
                if not stop.is_set() or command.phase in ("end", "cancel"):
                    if transforms is not None:
                        transforms.send(command, transform_token)
                    elif edits is not None:
                        edits.send(command, transform_token)
                continue
            if isinstance(command, DictationShortcut) and command.key_down and stop.is_set():
                continue
            if isinstance(command, DictationShortcut) and not events_allowed:
                print("Wispr Flow gesture recognized. macOS did not grant event posting.", flush=True)
                continue
            if ruby is not None and isinstance(command, DictationShortcut):
                ruby.mute_for_dictation(command.key_down)
            output.send(command)
            if isinstance(command, (Move, Drag)):
                sent = command.pos
            if isinstance(command, Press):
                metrics.clicks += 1
                metrics.double_clicks += command.clicks == 2
            if isinstance(command, DictationShortcut):
                action = "pressed" if command.key_down else "released"
                print(f"Wispr Flow: Fn {action} by {command.track_id}", flush=True)

    def announce(text):
        print(text, flush=True)
        if ruby is not None:
            ruby.reply(text)

    def looking_through():
        """The camera the surroundings are read from."""
        return watcher.choice if watcher is not None else camera_choice

    def face_cameras():
        """Every open camera that checks faces for him: each checks its own pictures (owner, 8
        December 2026: "Ruby needs to use all the cameras that she has access to"). A room's camera
        checks its own room's person instead."""
        if watcher is None or other_room is not None:
            return [camera_choice]
        return [camera_choice, watcher.choice]

    def faces_seen():
        """{camera: Person} from each open camera's own face check: who each one names, never merged."""
        seen = {}
        for choice in face_cameras():
            if choice == body_camera():
                seen[choice] = person
            elif other_identity is not None:
                seen[choice] = other_person
        return {choice: who for choice, who in seen.items() if who is not None}

    def people_in(choice):
        """The people count of `choice`'s newest object reading, no older than LINK_FRESH_S; None
        without one. In combined mode the watching camera's detector is objects_tracker."""
        tracker = objects_tracker if watcher is None or choice == watcher.choice else control_objects
        seen = tracker.latest()[0] if tracker is not None and tracker.error is None else None
        if seen is None or to_seconds(last_ns or 0) - seen.source_timestamp_ns / 1e9 > LINK_FRESH_S:
            return None
        return sum(sighting.name == "person" for sighting in seen.objects)

    def face_check():
        """Say so when the owner's face was never learnt through any open camera that checks faces."""
        owner = load_contacts(CONTACTS_PATH)[0]
        if face_identity is not None and owner and face_identity.knows(owner) \
                and not set(face_cameras()) & set(faces_learnt(owner)):
            announce(unlearnt_words(body_camera()))

    def named_now():
        return person.name if person is not None and person.state == "named" else None

    def body_camera():
        """The camera whose readings the medical layer reads, and whose face check names its body: the watching one in
        combined mode, but not a room's camera, which has its own. With the body followed on both
        cameras, the one he said is in front of him when the watching one is not: the pose rules
        read only the front (views.py)."""
        if watcher is None or other_room is not None:
            return camera_choice
        if both_bodies() and camera_views.get(watcher.choice) != FRONT and camera_views.get(camera_choice) == FRONT:
            return camera_choice
        return watcher.choice

    def both_bodies():
        """Whether the camera with gesture control follows the body too: asked for, with two cameras
        on as two angles on him."""
        return body_both and watcher is not None and other_room is None

    def other_face():
        """A face check for the camera the main one is not reading. None when face recognition is off,
        and None when a test has made both checks the same object: two cameras must not share one."""
        nonlocal other_identity
        if face_identity is None:
            return None
        if other_identity is None:
            made = LatestIdentity(KeychainFaces(), FACE_DETECTOR_PATH, FACE_RECOGNIZER_PATH)
            other_identity = None if made is face_identity else made
        return other_identity

    def track_body(on):
        """"Track my body on both cameras" or "on one camera". (outcome, what Ruby says)."""
        nonlocal body_both, control_body
        if on and body_tracker is None:
            return "blocked", "I can't follow your body, sir: the pose model isn't installed."
        if on == body_both:
            return "already_set", (f"Your body is already followed on {'both cameras' if on else 'one camera'}, sir.")
        body_both = on
        if on and control_body is None:
            control_body = LatestModel(PoseLandmarker(POSE_MODEL_PATH), name="body-control")
        if not on:
            medical_other.reset()
            return "applied", f"Back to following your body on one camera, sir: {spoken(body_camera())}."
        if watcher is None or other_room is not None:
            return "applied", "I'll follow your body on both cameras once both cameras are on, sir."
        words = "I'm following your body on both cameras now, sir."
        if FRONT not in (camera_views.get(camera_choice), camera_views.get(watcher.choice)):
            words += " Tell me which camera is in front of you, and I'll read your posture through it."
        else:
            words += f" I'm reading your posture through {spoken(body_camera())}, the one in front of you."
        return "applied", words

    def upright_of(name, camera):
        return uprights.of(name, camera) if uprights is not None else None

    def start_calibrating():
        """"Calibrate the cameras": the camera that reads his body learns how he sits upright."""
        nonlocal calibrating
        if vertical not in WATCHING or body_tracker is None:
            return "blocked", "I calibrate while the lab or the medical layer watches you, sir."
        if uprights is None or named_now() is None:
            return "blocked", ("I need to recognise you first, sir: I keep a calibration only for people "
                               "whose face I know.")
        if calibrating is not None:
            return "already_set", "I'm already calibrating, sir. Keep sitting upright."
        calibrating = Look(body_camera(), to_seconds(last_ns or 0), person=named_now())
        return "applied", (f"Sit upright as you usually do and keep still for {CALIBRATE_S:.0f} seconds, sir. "
                           f"I'm calibrating {spoken(calibrating.camera)}.")

    def look_at_view(now, body, derived_body):
        """The camera that reads his body: once a session, whether what it shows agrees with where he
        said it is; and calibration while it runs. Returns what Ruby says."""
        nonlocal calibrating
        camera_ = body_camera()
        said = []
        if camera_ not in views_checked:
            check = view_looks.setdefault(camera_, Look(camera_, now))
            check.add(body, None)
            if now - check.started >= VIEW_CHECK_S:
                views_checked.add(camera_)
                if (words := check_words(camera_, camera_views.get(camera_), check.yaw())) is not None:
                    said.append(words)
        if calibrating is None:
            return said
        if calibrating.camera != camera_:
            calibrating = None
            return [*said, "The cameras changed, so I stopped calibrating, sir. Ask me again."]
        if named_now() == calibrating.person:  # never another person's readings
            calibrating.add(body, derived_body)
        if now - calibrating.started < CALIBRATE_S:
            return said
        done, calibrating = calibrating, None
        upright = done.upright()
        if upright is None:
            return [*said, f"I couldn't see you clearly enough through {spoken(done.camera)}, sir, "
                           "so I didn't keep it. Ask me again when you're in view."]
        uprights.keep(done.person, done.camera, upright)
        views_checked.add(done.camera)
        words = f"Done, sir. I know how you sit upright through {spoken(done.camera)} now."
        if camera_views.get(done.camera) != FRONT:
            words += " I'll use it once I have posture rules for where it is."
        if watcher is not None and other_room is None:
            words += f" I calibrated only {spoken(done.camera)}, the camera I read your posture through"
            words += ("." if both_bodies() else f"; {spoken(camera_choice)} follows your body only when you ask me "
                                                "to track your body on both cameras.")
        if (check := check_words(done.camera, camera_views.get(done.camera), done.yaw())) is not None:
            words += " " + check
        return [*said, words]

    def note_place(role, into, camera, timestamp_ns):
        """Write to a recording where its camera is, and the upright the rules read against, when that
        changes, so a replay gives the rules what they were given live. A room's camera reads the
        room's person, never his."""
        name = (other_room.person.name if other_room.person is not None and other_room.person.state == "named"
                else None) if role == "watch" and other_room is not None else named_now()
        now_placed = (camera_views.get(camera), upright_of(name, camera))
        known = placed_in.get(role)
        if now_placed != (known[1] if known is not None and known[0] is into else (None, None)):
            into.place(timestamp_ns, *now_placed)
        placed_in[role] = (into, now_placed)

    def name_through(camera):
        """Who the face check reading `camera` has confirmed, or None. A room's camera reads the
        room's person; with the body on one camera, the other camera has no face check."""
        if other_room is not None and watcher is not None and camera == watcher.choice:
            seen = other_room.person
        elif camera == body_camera():
            seen = person
        elif camera in face_cameras() and other_face() is not None:
            seen = other_person
        else:
            seen = None
        return seen.name if seen is not None and seen.state == "named" else None

    def note_person(role, into, camera, timestamp_ns):
        """Write to a recording who its camera's face check confirmed, when that changes, so the lab
        links two cameras' readings only as the live app did."""
        name = name_through(camera)
        known = seen_in.get(role)
        if name != (known[1] if known is not None and known[0] is into else None):  # none written: nobody
            into.person(timestamp_ns, name)
        seen_in[role] = (into, name)

    def start_watching():
        """Combined mode: the camera without gesture control starts watching. (outcome, what Ruby says)."""
        nonlocal watcher, watch_pipeline, watch_identities, watch_raw, watch_result, watched_seq, other_room, room_body
        choice = other(camera_choice)
        there = present()
        if choice not in there:
            return "blocked", missing_words(choice, there)
        room_name = room_names().get(choice) if rooms_on else None
        if room_name and room_body is None and POSE_MODEL_PATH.exists():
            room_body = LatestModel(PoseLandmarker(POSE_MODEL_PATH), name="body-room")
        try:
            watcher = WatchingCamera(choice, HandLandmarker(MODEL_PATH),
                                     FaceLandmarker(FACE_MODEL_PATH) if FACE_MODEL_PATH.exists() else None,
                                     room_body if room_name else body_tracker, objects_tracker)
        except CameraUnavailable as error:
            return "blocked", f"I couldn't open {spoken(choice)}, sir. {str(error).splitlines()[0]}"
        if other_room is not None and other_room.camera != choice:
            other_room.close()
            other_room = None
        if room_name and other_room is None:
            other_room = RoomWatch(choice, room_name, agent, RECORDINGS_DIR / "incidents", CONTACTS_PATH, places,
                                   health=health, identity=LatestIdentity(KeychainFaces(), FACE_DETECTOR_PATH,
                                                                          FACE_RECOGNIZER_PATH)
                                   if face_identity is not None else None)
            if vertical in WATCHING:
                other_room.scene(vertical is Vertical.LAB).prepare()
        watch_pipeline, watch_identities = Pipeline(output.display), identity.HandIdentities()
        watch_raw = watch_result = None
        watched_seq = 0
        print(f"Watching through: {watcher.cap.name} ({choice}), {WATCH_MODE[0]}x{WATCH_MODE[1]} "
              f"at {watcher.cap.fps} frames a second.", flush=True)
        face_check()
        return "applied", both_words(camera_choice, True)

    def start_scan(name):
        """"Do a body scan": the person, by face, on the camera that sees the whole body. (outcome, what Ruby
        says)."""
        nonlocal scan, scan_started, scan_pictures
        if body_tracker is None or face_identity is None:
            return "blocked", "I can't do a body scan: the body and face models aren't installed. See README.md (Setup)."
        if scan is not None:
            return "blocked", f"I'm already scanning {scan.name}. Say stop the scan to end it."
        if not name:
            return "blocked", ("I don't recognise you yet, so I don't know whose body this is. Say remember me, "
                               "and your name, first.")
        if not face_identity.knows(name):
            return "blocked", (f"I don't know {name}'s face yet. The scan needs the face first: say remember me, "
                               f"my name is {name}.")
        # The camera that sees him head to toe (owner, 8 December 2026): the Kreo, whenever it is
        # connected. The Mac's camera sits on the desk and only checks his face.
        there = present()
        camera = next((choice for choice in there if choice != DEFAULT_CAMERA), DEFAULT_CAMERA)
        if camera == camera_choice and camera != DEFAULT_CAMERA:
            return "blocked", (f"{spoken(camera)[0].upper()}{spoken(camera)[1:]} has gesture control, so its picture "
                               "is the small one the cursor uses, and I can't turn it upright. Say give the Mac "
                               "camera gesture control, then do a body scan.")
        started = False
        if camera != camera_choice and watcher is None and other_room is None:
            started = start_watching()[0] == "applied"
        if camera != camera_choice and (watcher is None or watcher.choice != camera):
            return "blocked", f"I can't open {spoken(camera)} for the scan right now."
        scan_started = started
        scan_pictures = ScanPictures()
        scan = BodyScan(name, camera, {choice: spoken(choice) for choice in there}, to_seconds(last_ns or 0),
                        profiles.told_height(name) if profiles is not None else None, scan_pictures)
        text = " ".join(scan.tick(to_seconds(last_ns or 0)))
        if camera == DEFAULT_CAMERA:
            text += f" Only {spoken(camera)} is connected, so it has to be low enough to see your feet."
        return "applied", text

    def tell_height(argument):
        """"My height is 178 centimetres": kept with the person's body profile, off the camera loop, to check
        the scan's scale. (outcome, what Ruby says)."""
        if not argument:
            return "blocked", "Tell me the number with it: say, my height is 178 centimetres."
        value, _, name = argument.partition("|")
        name = name or named_now()
        if profiles is None or face_identity is None:
            return "blocked", "I can't keep a height: the face model isn't installed. See README.md (Setup)."
        if not name:
            return "blocked", "I don't recognise you yet, so I don't know whose height this is. Say remember me first."
        if not face_identity.knows(name):
            return "blocked", f"I don't know {name}'s face yet, so I can't keep their height. Register them first."
        centimetres = float(value)

        def keep():
            try:
                profiles.tell_height(name, centimetres)
            except OSError as error:
                print(f"Height was not saved in the Keychain: {error}", flush=True)
                scan_said.append(f"I couldn't keep {name}'s height on this Mac.")

        threading.Thread(target=keep, name="height-save", daemon=True).start()
        return "applied", (f"Noted: {name} is {centimetres:.0f} centimetres tall. I'll use it to check the scale "
                           "in the body scan.")

    def tell_tape(argument):
        """"My waist is 86 centimetres": a tape measurement kept with the person's body profile, off the
        camera loop, to check every scan against (body_check.py). (outcome, what Ruby says)."""
        if not argument:
            return "blocked", "Tell me where and the number: say, my waist is 86 centimetres."
        place, value, name = argument.split("|")
        name = name or named_now()
        if profiles is None or face_identity is None:
            return "blocked", "I can't keep a measurement: the face model isn't installed. See README.md (Setup)."
        if not name:
            return "blocked", ("I don't recognise you yet, so I don't know whose measurement this is. Say remember "
                               "me first.")
        if not face_identity.knows(name):
            return "blocked", f"I don't know {name}'s face yet, so I can't keep their measurement. Register them first."
        size, centimetres = TAPED[place], float(value)

        def keep():
            try:
                profiles.tell_tape(name, size, centimetres)
            except OSError as error:
                print(f"Tape measurement was not saved in the Keychain: {error}", flush=True)
                scan_said.append(f"I couldn't keep {name}'s {SAID[size]} on this Mac.")

        threading.Thread(target=keep, name="tape-save", daemon=True).start()
        return "applied", (f"Noted: {name}'s {SAID[size]} is {centimetres:g} centimetres by the tape. I'll check "
                           "every body scan against it.")

    def scan_frames(now, body, watched, control):
        """Give the scan this frame's fresh readings from each camera, with that camera's own face check.
        `body`: (raw, result, fresh, frame) of body_camera(); `watched`: (fresh, frame) of the watching camera;
        `control`: (raw, result, frame) of the camera with gesture control."""
        b_raw, b_result, b_fresh, b_frame = body
        if b_fresh:
            scan.see(body_camera(), now, b_raw, b_result.derived.body if b_result is not None else None, named_now(),
                     b_frame, linked=person is not None and (person.by_camera is not None or person.by_voice))
        if not both_bodies():
            return
        if body_camera() == camera_choice:
            o_cam, o_raw, o_der, o_fresh, o_frame = watcher.choice, watch_raw, watch_result, watched[0], watched[1]
        else:
            o_cam, o_raw, o_der, o_fresh, o_frame = camera_choice, control[0], control[1], True, control[2]
        if not o_fresh or o_raw is None or o_der is None:
            return
        seen = other_person  # its own check, offered its frames in step(), or linked
        scan.see(o_cam, now, o_raw, o_der.derived.body, seen.name if seen is not None and seen.state == "named"
                 else None, o_frame, linked=seen is not None and (seen.by_camera is not None or seen.by_voice))

    def scan_turn(now):
        """A watching camera in the scan that has shown no upright body for SCAN_TURN_S may stand on its
        side: try its picture turned a quarter one way, then the other, then as it was."""
        if watcher is not None and scan.needs_turn(watcher.choice, now):
            turns = (None, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE)
            watcher.turn = turns[(turns.index(watcher.turn) + 1) % len(turns)]
            scan.turned(now)

    def end_scan():
        """Put the camera set-up back, keep the scan (Keychain and the Family note, off the camera
        loop), delete its pictures once the profile the measured figure is drawn from is saved, and have
        Ruby say what was measured."""
        nonlocal scan, scan_pictures
        done, scan = scan, None
        pictures, scan_pictures = scan_pictures, None
        if watcher is not None:
            watcher.turn = None
        if scan_started:
            stop_watching()
        result = done.result
        names = {result.camera: spoken(result.camera)}
        tapes = profiles.tapes(result.name) if profiles is not None else {}
        summary, (sizes, doubtful) = result.summary(), kept(result, tapes)

        def keep():
            where = []
            if not result.finished:  # a size measured once is never kept, nor allowed to replace the last scan
                pictures.delete()
                scan_said.append(closing_words(result, ""))
                return
            if (summary or sizes) and profiles is not None:
                try:
                    profiles.add_scan(result.name, summary, sizes, doubtful)
                    where.append("kept it on this Mac")
                except OSError as error:
                    print(f"Body scan was not saved in the Keychain: {error}", flush=True)
            if summary or sizes:
                try:
                    day = datetime.now().strftime("%d %B %Y")
                    note = write_body_scan(result.name, note_block(result, names, day, tapes))
                except OSError as error:
                    print(f"Body scan was not written to the Family note: {error}", flush=True)
                    note = None
                where.append(f"put it in {result.name}'s note in the Family tree" if note is not None
                             else f"didn't find {result.name} in the Family tree, so there's no note")
            pictures.delete()
            scan_said.append(closing_words(result, ("I've " + " and ".join(where) + ".") if where else "", tapes))

        threading.Thread(target=keep, name="body-scan-save", daemon=True).start()

    def stop_watching():
        """Back to one camera. Safe to call when only one is on."""
        nonlocal watcher, watch_raw, watch_result, other_room
        if watcher is not None:
            watcher.close()
            watcher, watch_raw, watch_result = None, None, None
        if body_both:
            medical_other.reset()
        if other_room is not None:
            if other_room.open_scenes():  # its check-in keeps counting: the person there is unavailable
                announce(f"{other_room.name} can't be seen now, sir: {spoken(other_room.camera)} stopped. "
                         "Please check on them.")
            else:
                if vertical in WATCHING:
                    announce(f"I've stopped watching {other_room.name}, sir.")
                other_room.close()
                other_room = None

    def is_open(choice):
        return choice == camera_choice or (watcher is not None and choice == watcher.choice)

    def start_looks(command, target):
        """(outcome, words, looks) for "who" or "what do you see" through `target`, or through each
        camera in combined mode. An open camera's look is offered its frames by step(); a closed
        one is opened by the look itself, for a moment, as the wake look does."""
        asked = [target] if target else [camera_choice, watcher.choice]
        there = present()
        for choice in asked:
            if choice not in there:
                return "blocked", missing_words(choice, there), None
        looks = []
        for choice in asked:
            opened = is_open(choice)
            if command is Command.WHO:
                looks.append((choice, face_identity.one_look(None if opened else choice), opened))
            else:
                looks.append((choice, OneReading(ObjectDetector(OBJECT_MODEL_PATH), camera=None if opened else choice),
                              opened))
        return "applied", "", looks

    def look_words(command, choice, one, seen):
        """One camera's answer. `seen`: that camera's record this frame, or None for a closed one."""
        through = f"Through {spoken(choice)}, "
        if one.error is not None:
            return f"I couldn't look through {spoken(choice)}, sir. {str(one.error).splitlines()[0]}"
        if command is Command.WHO:
            answer = one.person
            if answer.state == "no_face" and seen is not None and body_in_view(seen):
                answer = Person(PERSON_ID, "body_only")
            return through + who_reply(answer)
        if one.result is None:
            return f"I couldn't get a clear picture through {spoken(choice)}, sir."
        return through + seen_reply(surroundings(types.SimpleNamespace(objects=one.result, hands=())))

    def set_both(on):
        """Ruby's "use both cameras" and "use one camera", and the b key. (outcome, what Ruby says)."""
        if on == (watcher is not None):
            return "already_set", ("Both cameras are already on, sir." if on
                                   else f"Only {spoken(camera_choice)} is on already, sir.")
        if on:
            outcome, text = start_watching()
        else:
            stop_watching()
            outcome, text = "applied", both_words(camera_choice, False)
        if outcome == "applied":
            remember(camera_choice, both=on)
        return outcome, text

    def set_rooms(on):
        """Ruby's "watch the other room" and "stop watching the other room". (outcome, what Ruby says)."""
        nonlocal rooms_on, other_room, watched_before_rooms
        names = room_names()
        if on == rooms_on:
            return "already_set", ("I'm already watching the other room, sir." if on
                                   else "I'm not watching another room, sir.")
        if on:
            named = [choice for choice in names if choice != camera_choice]
            if not named:
                return "blocked", (f"{spoken(camera_choice)[0].upper()}{spoken(camera_choice)[1:]} has gesture "
                                   "control, sir. Give it to the other camera first." if camera_choice in names
                                   else "No camera has a room name yet, sir. In Terminal: python -m "
                                        "emergency.rooms kreo, then the room's name.")
            if other(camera_choice) not in present():
                return "blocked", missing_words(other(camera_choice), present())
            rooms_on, watched_before_rooms = True, watcher is not None
            stop_watching()
            outcome, text = start_watching()
            if outcome != "applied":
                rooms_on = False
                if watched_before_rooms:
                    start_watching()
                return outcome, text
            when = "" if vertical in WATCHING else " I'll watch it while the lab or the medical layer runs."
            return "applied", f"Watching {names[named[0]]} through {spoken(named[0])} now, sir.{when}"
        if other_room is not None and other_room.live.phase != "idle":
            return "blocked", f"There's an open alert in {other_room.name}, sir. I'll keep watching it."
        rooms_on = False
        if other_room is not None:  # a lab check-in there ends with the room: nothing real was open
            other_room.close()
            other_room = None
        stop_watching()
        if watched_before_rooms:
            start_watching()  # back to the usual second angle on him
        return "applied", "I've stopped watching the other room, sir."

    def switch_camera(choice):
        """Give gesture control to another camera: (outcome, what Ruby says).

        Nothing stays pressed across the change, and for HAND_GONE_S no frame is used: the hand
        has left view, so on the new camera it comes into view and settles like any hand, and
        cannot click straight away.
        """
        nonlocal cap, frames, camera_choice, source_name, nominal_fps, seq, blind_until, last_frame_t, last_ns
        if choice == camera_choice:
            return "already_set", f"Gesture control is already on {spoken(choice)}, sir."
        if rooms_on and room_names().get(choice):
            return "blocked", (f"{spoken(choice)[0].upper()}{spoken(choice)[1:]} watches {room_names()[choice]}, sir. "
                               "Take its room name away first to give it gesture control.")
        there = present()
        if choice not in there:
            return "blocked", missing_words(choice, there)
        # In combined mode the cameras trade jobs: the one watching is closed first, as a camera
        # opens in one place at a time, and watches again from the other side once the switch is done.
        rewatch = watcher is not None
        stop_watching()
        send(pipeline.shutdown())
        try:
            fresh = open_camera(choice)
        except CameraUnavailable as error:
            if rewatch:
                start_watching()
            return "blocked", f"I couldn't open {spoken(choice)}, sir. {str(error).splitlines()[0]}"
        old_cap = cap
        frames.running = False
        cap, camera_choice = fresh, choice
        source_name, nominal_fps = describe(cap)
        frames, seq = LatestFrame(cap), 0
        last_frame_t = time.perf_counter()
        last_ns = to_ns(last_frame_t)
        result = pipeline.stall(last_ns)  # the hand is gone from this moment, not from the next frame
        if recorder:
            recorder.stall(result)
        send(result.commands)
        blind_until = last_frame_t + HAND_GONE_S
        old_cap.release()
        remember(choice)
        print(f"Camera: {cap.name} ({choice}), at {cap.fps} frames a second.", flush=True)
        if rewatch:
            outcome, _ = start_watching()
            return "applied", f"Gesture control is on {spoken(choice)} now, sir. " + (
                f"{spoken(other(choice))[0].upper()}{spoken(other(choice))[1:]} is watching."
                if outcome == "applied" else f"I couldn't start watching through {spoken(other(choice))}.")
        face_check()
        return "applied", f"Gesture control is on {spoken(choice)} now, sir."

    def cameras_changed():
        """Say what was plugged in or unplugged. Gesture control leaves an unplugged camera for the other."""
        for choice, plugged in watch.changes():
            if plugged:
                hint = "" if choice == camera_choice else " Ask me to give it gesture control to use it."
                announce(f"{spoken(choice)[0].upper()}{spoken(choice)[1:]} is connected, sir.{hint}")
            elif choice != camera_choice:
                if watcher is not None and watcher.choice == choice:
                    stop_watching()
                    announce(f"{spoken(choice)[0].upper()}{spoken(choice)[1:]} was unplugged, sir. "
                             f"Only {spoken(camera_choice)} is on now.")
                else:
                    announce(f"{spoken(choice)[0].upper()}{spoken(choice)[1:]} was unplugged, sir.")
            elif other(choice) in watch.present:
                stop_watching()  # the camera that watched takes gesture control, alone
                outcome, _ = switch_camera(other(choice))
                announce(f"{spoken(choice)[0].upper()}{spoken(choice)[1:]} was unplugged, sir. "
                         + (f"Gesture control is on {spoken(other(choice))} now." if outcome == "applied"
                            else f"I couldn't move gesture control to {spoken(other(choice))}."))
            else:
                announce(f"{spoken(choice)[0].upper()}{spoken(choice)[1:]} was unplugged, sir, "
                         "and no other camera is connected.")

    def key_pressed(key):
        if key in TOGGLE_KEYS:
            toggle(TOGGLE_KEYS[key])
        elif key == ord("k"):
            announce(switch_camera(other(camera_choice))[1])
        elif key == ord("b"):
            announce(set_both(watcher is None)[1])
        elif key == ord("r"):
            metrics.reset()
        elif recorder and ord("1") <= key < ord("1") + len(ANNOTATION_LABELS):
            recorder.annotate(last_ns, ANNOTATION_LABELS[key - ord("1")])
        elif recorder and key in MARKERS:
            recorder.annotate(last_ns, MARKERS[key])

    def step(frame, stamp):
        """Process one camera frame, or a wait with none. Returns what the preview should show,
        None when there is nothing new to show, or False when the session has ended."""
        nonlocal recorder, recorder_failed, had_hand, last_frame_t, last_ns, stopped_by_voice
        nonlocal visible_hands, camera_active, person, other_person, heard, asked_who, asked_what, thing_card, carded, teaching, detailed_look
        nonlocal watch_raw, watch_result, watched_seq, watch_recorder, asked_look, other_room, body_from
        nonlocal incident_paused
        if shortcuts():
            stopped_by_voice = True
            return False
        cameras_changed()
        awake.set(vertical in WATCHING)
        if frame is not None and stamp <= blind_until:
            frame = None  # from the camera given up, or the first moment of the new one
        if frame is None:
            now = time.perf_counter()
            if now - last_frame_t >= CAMERA_GIVE_UP_S:
                watch.poll()  # an unplugged camera hands gesture control to the other one
                cameras_changed()
                if time.perf_counter() - last_frame_t < CAMERA_GIVE_UP_S:
                    return None
                print("No camera frames arriving (camera permission?).")
                if vertical in WATCHING and ruby is not None:
                    ruby.reply(_BLIND_END)
                return False
            metrics.stalls += 1
            if isinstance(ruby, SessionCommands) and camera_active:
                camera_active, visible_hands = False, None
                try:
                    publish_gesture_status(ruby.folder, current_state())
                except OSError as error:
                    print(f"Ruby status was not written: {error}", flush=True)
            if last_ns is not None:
                # A camera that has stopped delivering is a hand that cannot be seen: the
                # usual grace periods run out and anything held is let go.
                last_ns = to_ns(now)
                result = pipeline.stall(last_ns)
                if recorder:
                    recorder.stall(result)
                send(result.commands)
            return None
        frame = cv2.flip(frame, 1)  # mirror, so moving right moves the cursor right
        h, w = frame.shape[:2]

        if head:
            head.offer(frame, stamp)  # looked at on its own thread, while the hands are found here
        # In combined mode the watching camera's own thread offers its frames to the body and
        # surroundings models instead (watch_camera.py).
        body_wanted = vertical is not Vertical.CONTROL or layers.shown() & BODY_LAYERS or scan is not None
        if body_tracker and (watcher is None or other_room is not None) and body_wanted:
            body_tracker.offer(frame, stamp)
        elif both_bodies() and body_wanted:
            control_body.offer(frame, stamp)
        t0 = time.perf_counter()
        detections = landmarker.detect(frame, stamp)
        # The room is watched in the medical verticals and with two cameras; in gesture control on one
        # camera only while a question waits, so the cursor's camera carries no more than it must.
        room_on = vertical is not Vertical.CONTROL or watcher is not None
        looking = objects_tracker is not None and (room_on or asked_what is not None)
        if watcher is not None:
            watcher.looking = looking
            if looking and control_objects is not None:
                control_objects.offer(frame, stamp)  # the second angle
        elif looking:
            objects_tracker.offer(frame, stamp)
        if detections and "control" in held_models and (room_on or asked_what is not None or teaching is not None):
            held_models["control"].offer(frame, stamp, tuple(hand.image_landmarks for hand in detections), camera_choice)
        now = last_frame_t = time.perf_counter()
        metrics.infer_ms.append((now - t0) * 1000)
        metrics.frame(now, seq)

        source_ns, last_ns = to_ns(stamp), to_ns(now)
        brightness, contrast = light(frame)
        camera = CameraFrameMeta(seq, source_ns, w, h, nominal_fps, source_name, mirrored_for_display=True,
                                 brightness=brightness, contrast=contrast)
        head_seen, head_ms = head.latest() if head else (None, None)
        if watcher is None or other_room is not None:
            body_seen = body_tracker.latest()[0] if body_tracker else None
        else:
            body_seen = control_body.latest()[0] if both_bodies() else None
        objects_seen = objects_tracker.latest()[0] if looking else None
        # Each record holds what one camera saw: in combined mode the surroundings, and the body unless
        # it is followed on both cameras, are the watching camera's, so they go in its record
        # (watching_record), not this one.
        raw = RawSignalFrame(SCHEMA_VERSION, camera, last_ns, identities.assign(detections, w, h, source_ns), head_seen,
                             metrics.infer_ms[-1], head_ms, body_seen, objects_seen if watcher is None else None)
        if transforms is not None:
            transform_token = transforms.target() if pipeline.two_hand and pipeline.control else None
            transform_ready = transforms.ready(transform_token)
        else:
            transform_token = edits.token if edits is not None else None
            transform_ready = transform_token is not None
        result = pipeline.step(raw, transform_ready=transform_ready)
        send(result.commands, transform_token)

        # What the body, the face check, the surroundings and the medical layer read: this camera's
        # record, or in combined mode the watching camera's newest one. `fresh` says it is new, so
        # what keeps state advances once per watching frame, at the rate it was tuned at.
        seen_raw, seen_result, seen_frame, fresh, split = raw, result, frame, True, None
        control_frame = frame
        if watcher is not None and watcher.error is not None:
            print(f"Watching stopped: {watcher.error!r}", flush=True)
            failed = watcher.choice
            stop_watching()
            announce(f"Watching through {spoken(failed)} stopped, sir. Only {spoken(camera_choice)} is on.")
        if watcher is not None:
            reading_ = watcher.latest()
            fresh = reading_ is not None and reading_.seq != watched_seq
            if fresh:
                watched_seq = reading_.seq
                if reading_.hands and "watch" in held_models:  # a close-up from the sharp 1080p picture
                    held_models["watch"].offer(reading_.frame, reading_.stamp,
                                               tuple(hand.image_landmarks for hand in reading_.hands), watcher.choice)
                watch_raw = watching_record(reading_, objects_seen)
                watch_result = watch_pipeline.step(watch_raw)  # measurements only: its commands are never sent
                if recorder and watch_recorder is None:
                    watch_recorder = start_watch_recording(watch_raw)
                if watch_recorder:
                    note_place("watch", watch_recorder, watcher.choice, watch_raw.processed_timestamp_ns)
                    note_person("watch", watch_recorder, watcher.choice, watch_raw.processed_timestamp_ns)
                    watch_recorder.frame(watch_raw, watch_result)
            if watch_raw is not None:
                if other_room is None:  # a second angle on the owner; a room's camera is its own room's
                    seen_raw, seen_result, seen_frame = watch_raw, watch_result, reading_.frame
                frame, split = side_by_side(frame, reading_.small)
        # The face check and the medical layer read body_camera()'s record. A name or a sign seen
        # through one camera never carries over to the other: both start again on a change.
        body_left = watcher is not None and other_room is None and body_camera() == camera_choice
        if body_left:
            body_raw, body_result, body_frame, body_fresh = raw, result, control_frame, True
        else:
            body_raw, body_result, body_frame, body_fresh = seen_raw, seen_result, seen_frame, fresh
        if body_camera() != body_from:
            if body_from is not None:
                medical.reset()
                if body_both:
                    medical_other.reset()
                continuity.reset()
                if face_identity is not None:
                    face_identity.restart()
                if other_identity is not None:
                    other_identity.restart()
            body_from = body_camera()
        if other_room is not None and vertical in WATCHING:
            lab_now = vertical is Vertical.LAB
            room_lines = ()
            if watcher is not None and watcher.choice == other_room.camera:
                if fresh and watch_raw is not None:
                    room_lines = other_room.frame(to_seconds(last_ns), watch_raw, watch_result.derived,
                                                  reading_.frame, lab=lab_now, view=camera_views.get(other_room.camera),
                                                  uprights=uprights)
            else:
                room_lines = other_room.blind(to_seconds(last_ns), lab=lab_now)
                if not other_room.open_scenes():
                    other_room.close()
                    other_room = None
            for line in room_lines:  # said on the Mac with the room first, until the room has a speaker (R2)
                announce(f"{other_room.name if other_room is not None else 'The other room'}: {line}")
        if asked_look is not None:
            request, command, looks = asked_look
            moment = to_seconds(last_ns)
            records = {camera_choice: raw}
            if watcher is not None and watch_raw is not None:
                records[watcher.choice] = watch_raw
            words = []
            for choice, one, offered in looks:
                if offered and not is_open(choice):
                    words.append(f"I stopped looking through {spoken(choice)}, sir: the cameras changed.")
                    continue
                if offered and choice == camera_choice:
                    one.offer(control_frame, moment)
                elif offered and fresh and watcher is not None and choice == watcher.choice:
                    one.offer(seen_frame, moment)
                if one.done:
                    words.append(look_words(command, choice, one, records.get(choice)))
            if len(words) == len(looks):
                asked_look = None
                text = " ".join(words)
                print(text, flush=True)
                if ruby is not None:
                    if request is not None:
                        ruby.reply_action(request, "applied", text, current_state())
                    else:
                        ruby.reply(text)
        moment = to_seconds(last_ns)
        watching_choice = watcher.choice if watcher is not None else camera_choice
        room.take_objects(watching_choice, objects_seen, seen_raw.hands, moment)
        if watcher is not None and control_objects is not None and looking:
            room.take_objects(camera_choice, control_objects.latest()[0], raw.hands, moment)
        held_seen = [model.latest()[0] for model in held_models.values()]
        held_seen = [seen for seen in held_seen if seen is not None
                     and moment - to_seconds(seen.source_timestamp_ns) <= 2 * HELD_INTERVAL_S + 0.5]
        for seen in held_seen:
            room.take_held(seen, moment)
        thing, thing_camera = best_held(held_seen)
        if (room_on and thing is not None and thing.name is not None
                and (thing.name != carded[0] or moment - carded[1] > 30)):  # his own thing: by itself, silently
            carded = (thing.name, moment)
            show_thing(f"Your {thing.name}", f"Taught · match {thing.similarity:.2f}", thing, thing_camera, moment)
        if teaching is not None:
            request, lesson = teaching
            for seen in held_seen:
                lesson.take(seen)
            words = None
            if lesson.done:
                try:
                    things.teach(lesson.name, lesson.looks)
                    through = sorted({spoken(camera) for camera, _ in lesson.looks})
                    words = f"Got it: {spoken_name(lesson.name)}, through {' and '.join(through)}."
                    if lesson.name != EMPTY and not all(things.has_empty(camera) for camera, _ in lesson.looks):
                        words += " Show me your empty hand once too: hold it up and say, this is my empty hand."
                except OSError as error:
                    words = f"I couldn't save it: {error.strerror or error}."
            elif time.perf_counter() - lesson.started > 15:
                words = "I couldn't see it in your hand. Hold it up closer to a camera and try again."
            if words is not None:
                teaching = None
                if ruby is not None:
                    ruby.reply(words)
        if detailed_look is not None:
            _, look, looked_at, look_camera, started = detailed_look
            if look.answer is not None or time.perf_counter() - started > VISION_WAIT_S:
                detailed_look = None
                answer = (look.answer or "").strip()
                if not answer:
                    words = "I couldn't take a detailed look: OpenAI didn't answer, or faces couldn't be blurred."
                elif answer.lower().startswith("nothing"):
                    words = "Your hand looks empty to me."
                elif answer.lower().startswith("maybe"):
                    words = f"I'm not sure. It might be {answer[5:].strip(' ,:')}."
                else:
                    words = f"It looks like {answer}."
                if answer and not answer.lower().startswith("nothing"):
                    show_thing(answer.removeprefix("maybe").strip(" ,:"), "Detailed look · OpenAI", looked_at,
                               look_camera, moment)
                if ruby is not None:
                    ruby.reply(words + (" Teach me, and next time I'll know it without asking OpenAI."
                                        if answer and not answer.lower().startswith("nothing") else ""))
        if asked_what is not None:
            request, command, asked_at, before = asked_what
            waited = time.perf_counter() - asked_at
            now_seen = {name: model.latest()[0] for name, model in asked_models(command).items()}
            if any(seen is not None and seen is not before.get(name) for name, seen in now_seen.items()) \
                    or waited >= OBJECT_ASK_WAIT_S:
                asked_what = None
                hands_seen = bool(raw.hands) or bool(seen_raw.hands)
                if command is Command.HOLDING and held_models:
                    text = holding_answer(thing, thing_camera, hands_seen, moment,
                                          raw.head if thing_camera == camera_choice else seen_raw.head)
                else:
                    found = surroundings(seen_raw) if objects_seen is not None else None
                    text = holding_reply(found, seen_raw.hands) if command is Command.HOLDING else seen_reply(found)
                    if command is Command.SEE and watcher is not None and found is not None:
                        others = [seen.name for seen in room.seen(moment) if seen.camera == camera_choice
                                  and moment - seen.when <= 5 and seen.name not in found.things]
                        if others:
                            text += f" Through {spoken(camera_choice)} I can also see " + ", ".join(others[:4]) + "."
                if ruby is not None:
                    if request is not None:
                        ruby.reply_action(request, "applied", text, current_state())
                    else:
                        ruby.reply(text)
        if thing_card is not None and moment >= thing_card[0]:
            thing_card = None
        if face_identity is not None:
            # Without the face tracker, every check decides for itself whether a face is there.
            if body_fresh:
                holds = continuity.update(to_seconds(last_ns), body_raw)
                face_identity.offer(body_frame, to_seconds(last_ns),
                                    body_raw.head.valid if body_raw.head is not None else head is None,
                                    body_holds=holds)
            if len(face_cameras()) > 1 and other_face() is not None:
                # The other open camera checks faces in its own pictures, all the time. Its name
                # is its own: it names the body that camera sees, never the one this camera sees.
                if body_left:
                    o_fresh, o_frame, o_raw = fresh, seen_frame if fresh else None, watch_raw
                else:
                    o_fresh, o_frame, o_raw = True, control_frame, raw
                if o_fresh and o_frame is not None and o_raw is not None:
                    other_face().offer(o_frame, to_seconds(last_ns), o_raw.head is not None and o_raw.head.valid)
            person = face_identity.person()
            if len(face_cameras()) > 1 and other_identity is not None:
                o_cam = next(choice for choice in face_cameras() if choice != body_camera())
                one_each = people_in(body_camera()) == 1 and people_in(o_cam) == 1
                own_other = other_identity.person()
                person, other_person = (linked_person(person, own_other, o_cam, one_each),
                                        linked_person(own_other, person, body_camera(), one_each))
            else:
                other_person = None
            if isinstance(ruby, SessionCommands):
                for check in ruby.take_voices():
                    heard = (check, to_seconds(last_ns))
            voice_name = heard[0].name if heard is not None and heard[0].state == "named" \
                and to_seconds(last_ns) - heard[1] <= VOICE_LINK_S else None
            if voice_name is not None:
                # Every open camera sees exactly one person, and no face there is someone else's.
                one_each = all(people_in(choice) == 1 for choice in face_cameras())
                faces = {who.name for who in (person, other_person)
                         if who is not None and who.state == "named" and not who.by_camera}
                if faces <= {voice_name}:
                    person = heard_person(person, voice_name, one_each)
                    if other_person is not None:
                        other_person = heard_person(other_person, voice_name, one_each)
            if asked_who is not None:
                answer = face_identity.take_answer()
                if answer is None and time.perf_counter() - asked_who[1] >= IDENTITY_ASK_WAIT_S:
                    answer = person  # the checks did not settle in time: say what is known
                if answer is not None and answer.state == "no_face" and body_in_view(body_raw):
                    answer = Person(PERSON_ID, "body_only", posture=medical.posture.posture)
                if answer is not None and ruby is not None:
                    request, asked_who = asked_who[0], None
                    if request is not None:
                        ruby.reply_action(request, "applied", who_reply(answer), current_state())
                    else:
                        ruby.reply(who_reply(answer))
            live_assist.see(person)
            lab_assist.see(person)
        if scan is not None:
            scan_now = to_seconds(last_ns)
            scan_frames(scan_now, (body_raw, body_result, body_fresh, body_frame), (fresh, seen_frame if fresh else None),
                        (raw, result, control_frame))
            scan_turn(scan_now)
            for text in scan.tick(scan_now):
                announce(text)
            if scan.result is not None:
                end_scan()
        while scan_said:
            announce(scan_said.pop(0))
        if face_identity is not None:
            for text in face_identity.take_events():
                print(text, flush=True)
                if ruby is not None:
                    ruby.reply(text)
        if isinstance(ruby, SessionCommands):
            first_frame = not camera_active
            camera_active, visible_hands = True, len(raw.hands)
            if seq % 10 == 0 or first_frame:
                try:
                    publish_gesture_status(ruby.folder, current_state())
                except OSError as error:
                    print(f"Ruby status was not written: {error}", flush=True)

        if record_path and recorder is None and not recorder_failed:
            try:
                recorder = SessionRecorder(record_path, new_manifest(
                    session_name, camera, output.display, models, args.label, args.notes,
                    wispr_flow=wispr_flow, control_on=pipeline.control, lab_mode=args.two_hand_lab,
                    desktop_transform=desktop_transform, two_hand=pipeline.two_hand, steady_pointer=args.unified,
                    vertical=vertical.value))
            except OSError as error:
                recorder_failed = True
                print(f"Recording could not start: {error}")
            else:
                print("Recording. Keys that mark a moment:  "
                      + "  ".join(f"{i} {label}" for i, label in enumerate(ANNOTATION_LABELS, 1))
                      + "  v voluntary movement  i involuntary movement  o onset (the emergency begins)")
        if recorder:
            note_place("control", recorder, camera_choice, raw.processed_timestamp_ns)
            note_person("control", recorder, camera_choice, raw.processed_timestamp_ns)
            recorder.frame(raw, result)

        if raw.hands:
            metrics.hand_frames += 1
            metrics.two_hand_frames += len(raw.hands) == 2
            had_hand = True
            if pipeline.control:
                metrics.latency_ms.append((time.perf_counter() - stamp) * 1000)
        elif had_hand:
            metrics.dropouts += 1
            had_hand = False

        recording = None
        if recorder:
            name = session_name if recorder.error is None else f"{session_name} FAILED ({recorder.error})"
            recording = (name, recorder.frames, recorder.dropped)
        elif recorder_failed:
            recording = (f"{session_name} FAILED to start", 0, 0)
        head_state = "off (no model file)" if head is None else f"FAILED ({head.error})" if head.error else None
        lines = status_lines(metrics, result, raw.hands, pipeline, sent, recording, head_state)
        debug_lines = len(lines)  # what follows is context: who is in view, Ruby, the lab, the medical layer
        if person is not None and len(faces_seen()) > 1:
            lines.append("Person: " + "; ".join(f"{person_words(who)} ({CAMERAS[choice][1]})"
                                                for choice, who in faces_seen().items()))
        elif person is not None:
            lines.append(f"Person: {person_words(person)}")
        elif face_identity is not None and face_identity.error is not None:
            lines.append(f"Person: face recognition FAILED ({face_identity.error})")
        body = None
        if vertical in WATCHING:
            def say(text):
                print(text, flush=True)
                if ruby is not None:
                    ruby.reply(text)

            watching = scene()
            # Framing advice belongs to a session that is about the body, not beside the cursor.
            now = to_seconds(last_ns)
            named = person.name if person is not None and person.state == "named" else None
            also = None
            if both_bodies():
                # The camera the check-in is not already reading. Its own signs, counted only when
                # its face check names the same person.
                if body_left:
                    o_cam, o_raw, o_der = watcher.choice, watch_raw, watch_result.derived if watch_result else None
                    o_fresh, o_frame = fresh, seen_frame if fresh else None
                else:
                    o_cam, o_raw, o_der, o_fresh, o_frame = camera_choice, raw, result.derived, True, control_frame
                if o_fresh and o_raw is not None and o_der is not None:
                    seen = other_person  # its own check, offered its frames above, or linked
                    medical_other.reading(now, o_raw, o_der, view=camera_views.get(o_cam),
                                          upright=upright_of(seen.name if seen is not None and seen.state == "named"
                                                             else None, o_cam),
                                          person=seen.name if seen is not None and seen.state == "named" else None)
                also = linked_flags(medical_other.held(now), other_person, named)
            if body_fresh:
                if watching.phase == "idle":
                    advice = narration.update(now, body_raw.hands, body_result.derived,
                                              head_enabled=head is not None and head.error is None,
                                              advise=vertical in CURSOR_STILL)
                    if advice is not None:
                        say(advice)
                if profiles is not None:
                    profiles.learn(named, body_raw.body, body_result.derived.body)
                    if profiles.save_due(now):
                        threading.Thread(target=save_profiles, name="body-profiles", daemon=True).start()
                for line in medical.frame(watching, now, body_raw, body_result.derived, armed=narration.watching,
                                          view=camera_views.get(body_camera()),
                                          upright=upright_of(named, body_camera()), person=named, also=also):
                    say(line)
                for line in look_at_view(now, body_raw.body, body_result.derived.body):
                    say(line)
            incident = vertical is Vertical.COMBINED and watching.holds_cursor
            if incident and pipeline.control:  # turned back on by hand meanwhile: paused again
                incident_paused = True
                send(pipeline.set_flag("control", False) or ())
                if recorder is not None:
                    recorder.toggle(last_ns or 0, "control")
                print("Cursor paused while Ruby checks on him.", flush=True)
            elif incident_paused and not incident:
                incident_paused = False
                if vertical is Vertical.COMBINED and not pipeline.control:
                    send(pipeline.set_flag("control", True) or ())
                    if recorder is not None:
                        recorder.toggle(last_ns or 0, "control")
                    print("Cursor back on.", flush=True)
            place_line = view_line(body_camera(), camera_views.get(body_camera()),
                                   upright_of(named, body_camera()) is not None)
            if vertical is Vertical.LAB:
                if watching.phase == "idle":
                    lines.append(f"Lab: {narration.latest or 'watching'}")
                else:
                    lines.append(f"Assist: {watching.phase}")
                lines.append("Lab alerts are simulated. Nothing is sent.")
                lines.append(place_line)
                lines.append(f"Posture: {medical.posture.posture or 'not yet named'}")
                for choice, derived in ((camera_choice, result.derived),
                                        (watcher.choice if watcher is not None else None,
                                         watch_result.derived if watch_result is not None else None)):
                    if choice is not None and camera_views.get(choice) in SIDES and derived is not None:
                        lines.append(f"{spoken(choice)}: {side_line(derived.body)}")
                lines.append(describe_face(medical.face))
                lines.append(describe_surroundings(surroundings(seen_raw)))
                lines.append(describe_breathing(medical.breathing.reading()))
                lines.append(describe_activity(medical.activity.reading()))
                lines.append(f"Light: brightness {seen_raw.camera.brightness:.2f}, "
                             f"contrast {seen_raw.camera.contrast:.2f}")
                if named is not None and profiles is not None:
                    lines.append(describe_profile(named, profiles.profile(named)))
            else:
                lines.extend(overlay_lines(medical.observations, now))
                lines.append(place_line)
                if watching.phase != "idle":
                    lines.append(f"Medical: {watching.phase}")
                    lines.append("Call 112 from your phone if you need an ambulance.")
            if watching.card is not None:
                card = watching.card
                lines.append(f"URGENT: {card.title}")
                lines.extend(f"  {number}. {step}" for number, step in enumerate(watching.steps, 1))
                lines.append(f"  Source: {card.source} ({card.revised}). {REVIEW}")
            seen_head = (body_raw.head if body_raw.head is not None and body_raw.head.valid
                         and body_result.derived.head is not None else None)
            seen_body = body_raw.body if body_raw.body is not None and body_raw.body.valid else None
            body = (body_raw.hands, seen_head, seen_body, body_result.derived, medical.posture.posture)
        if other_room is not None and vertical in WATCHING:
            lines.append(other_room.status(vertical is Vertical.LAB))
        if vertical is not Vertical.CONTROL:
            lines.append(f"Vertical: {vertical.value}")
        if args.unified:
            mode = "V3 two-hand" if pipeline.two_hand else "V2 single-hand"
            lines = [*lines, f"{mode} mode"]
            if ruby is not None and ruby.error:
                lines.append(f"Ruby: {ruby.error}")
            elif ruby is not None:
                verb = "deactivate" if pipeline.two_hand else "activate"
                lines.append(f'Ruby is listening. Say "Ruby, {verb} two-hand mode".')
            if pipeline.two_hand and transform_token:
                status = EDITS_TARGET_STATUS.get(edits.mode) if transform_token[1] is not None else None
                lines.append(f"Two-hand gesture: {status or 'spread to zoom or twist to rotate'}")
        elif args.two_hand_transform:
            transform_status = EDITS_TARGET_STATUS.get(
                edits.mode if edits else None, "aim at the Edits preview or timeline tracks")
            lines = [*lines, f"Two-hand transform: {transform_status}"]
            if not args.wispr_flow:
                lines.append("Wispr Flow off. Add --wispr-flow to enable fist dictation.")
        owner = result.intent.pointer_owner_track_id
        states = {state.track_id: state for state in result.hands}
        hands = [(seen.image_landmarks, states[seen.track_id], seen.track_id == owner) for seen in raw.hands]
        show_controls = vertical not in CURSOR_STILL and not args.observe and (
            args.two_hand_lab in (None, "aim") or wispr_flow)
        banner = control_banner(pipeline.control, events_allowed) if show_controls else None
        facts = hud_facts(result, raw, body_result, body_raw, recording, lines[debug_lines:])
        return frame, hands, lines, banner, result.lab, body, facts, split, body_left

    def watching_record(reading_, objects_seen):
        """The watching camera's RawSignalFrame: its own source, timestamps and hand tracks. Its size is
        the picture its models read (WATCH_MODEL_SIZE), which the landmarks are fractions of."""
        height, width = reading_.small.shape[:2]
        source_ns = to_ns(reading_.stamp)
        meta = CameraFrameMeta(reading_.seq, source_ns, width, height, watcher.cap.fps,
                               describe(watcher.cap)[0], mirrored_for_display=True,
                               brightness=reading_.brightness, contrast=reading_.contrast)
        return RawSignalFrame(SCHEMA_VERSION, meta, to_ns(time.perf_counter()),
                              watch_identities.assign(reading_.hands, width, height, source_ns), reading_.head,
                              reading_.hand_ms, reading_.head_ms,
                              body_tracker.latest()[0] if body_tracker else None, objects_seen)

    def start_watch_recording(first):
        """The watching camera's measurements, in a folder of their own beside the session's."""
        try:
            return SessionRecorder(record_path / WATCH, new_manifest(
                f"{session_name}-watch", first.camera, output.display, models, args.label, args.notes,
                vertical=vertical.value))
        except OSError as error:
            print(f"The watching camera's recording could not start: {error}", flush=True)
            return False

    def hud_facts(result, raw, seen_result, seen_raw, recording, context):
        """`result` and `raw`: the control camera's, for the hands and the cursor's readings.
        `seen_result` and `seen_raw`: the record the face and body come from (body_camera's: in
        combined mode the watching camera's, unless the body is followed on both cameras)."""
        head_signals = seen_result.derived.head
        seen = seen_raw.head if seen_raw.head is not None and seen_raw.head.valid else None
        face = tuple((point.x, point.y) for point in seen.face_landmarks) if seen and seen.face_landmarks else None
        mesh = tuple((point.x, point.y) for point in seen.face_mesh) if seen and seen.face_mesh else None
        body = _fresh_body(seen_raw)
        named = person.name if person is not None and person.state == "named" else None
        clock = to_seconds(last_ns or 0)  # the incident's clock: camera time
        return HudFacts(
            vertical.value, metrics.processed_fps,
            "off" if ruby is None else "unavailable" if ruby.error else "listening",
            tuple((hand.track_id, hand.handedness_label) for hand in raw.hands), face, mesh, person,
            medical.posture.posture if vertical in WATCHING else None,
            head_signals.yaw_deg if head_signals else None, head_signals.pitch_deg if head_signals else None,
            recording, tuple(context), None if body is None else tuple(
                (joint.name, joint.landmark.x, joint.landmark.y, (joint.landmark.visibility or 0.0) >= SURE_VISIBILITY)
                for joint in body.joints if joint.landmark is not None), (
                ("CAMERA", reading(metrics.camera_fps, "{:.0f} FPS")),
                ("PROCESSED", reading(metrics.processed_fps, "{:.0f} FPS")),
                ("HAND MODEL", reading(metrics.infer_ms[-1] if metrics.infer_ms else None, "{:.1f} MS")),
                ("BODY MODEL", reading(body_tracker.latest()[1] if body_tracker else None, "{:.1f} MS")),
                ("FRAME>CURSOR", reading(metrics.latency_ms[-1] if pipeline.control and result.primary.seen
                                         and metrics.latency_ms else None, "{:.0f} MS")),
                ("INDEX", reading(result.primary.facts.index_ratio, "{:.2f}")),
                ("MIDDLE", reading(result.primary.facts.middle_ratio, "{:.2f}")),
                ("CLICKS", str(metrics.clicks)),
            ), (
                ("HAND MODEL", True), ("FACE MODEL", head is not None and head.error is None),
                ("POSE MODEL", seen_raw.body is not None and seen_raw.body.valid),
                ("FACE ID", face_identity is not None and face_identity.error is None),
                ("RUBY", ruby is not None and not ruby.error), ("MEDICAL", vertical in WATCHING),
            ), body.outline if body is not None else None,
            tuple((field, value[0]) for field, value in profiles.profile(named).items())
            if "mannequin" in layers.shown() and profiles is not None and named else None,
            on_file.get(named, clock) if named else None, vertical in WATCHING,
            scene().screen(clock) if vertical in WATCHING else None,
            thing_card[1] if thing_card is not None else None)

    def _fresh_body(raw):
        """The body reading for the HUD; None when there is none or it is over half a second old."""
        body = raw.body
        if body is None or not body.valid or raw.camera.source_timestamp_ns - body.source_timestamp_ns > 500_000_000:
            return None
        return body

    def process():
        """The processing thread: camera frame -> hands -> cursor, as fast as frames come."""
        nonlocal seq
        try:
            while not stop.is_set():
                frame, stamp, seq = frames.next(seq, CAMERA_STALL_S)
                with in_use:
                    if stop.is_set():
                        break
                    shown = step(frame, stamp)
                if shown is False:
                    break
                if shown is not None:
                    preview.publish(shown)
        except BaseException as error:  # handed to the main thread, which raises it after cleaning up
            failure.append(error)
        finally:
            stop.set()
            preview.close()

    print(__doc__)
    if vertical in WATCHING:
        scene().prepare()
        if other_room is not None:
            other_room.scene(vertical is Vertical.LAB).prepare()
    if vertical is Vertical.MEDICAL:
        print("Medical layer started. The cursor stays still.", flush=True)
    elif vertical is Vertical.LAB:
        print("Lab started. Alerts are simulated and never leave the Mac. The cursor stays still.", flush=True)
    if args.unified:
        name = "V3 two-hand mode" if pipeline.two_hand else "V2 single-hand mode"
        print(f"GestureLayer started in {name}. Control+Option+Command+U/J switches modes.", flush=True)
    if wispr_flow:
        print("Wispr Flow: show an open palm, then hold a closed fist to dictate. "
              "Open the same hand to finish. Available when control is on.")
    hotkey = (GlobalHotkey(voice_control=True) if args.unified else GlobalHotkey()) if system_mode else None
    if hotkey is not None and not hotkey.available:
        print(f"{SHORTCUT_NAME} is not available: macOS refused the keyboard listener. Grant Accessibility\n"
              "  (and Input Monitoring, if asked) to your terminal app and restart it. The preview keys still work.")
    previous_handlers = {s: signal.signal(s, _stop) for s in STOP_SIGNALS}
    worker = threading.Thread(target=process, name="processing", daemon=True)
    try:
        if desktop_transform and events_allowed:
            from gesture_control.edits import EditsTransformOutput

            edits = EditsTransformOutput()
            if args.unified:
                from gesture_control.desktop_transform import DesktopTransforms

                transforms = DesktopTransforms(edits)
        both = args.both_cameras if args.both_cameras is not None else remembered_both()
        if both:
            outcome, text = start_watching()  # says so too when a face was never learnt through it
            if outcome != "applied":
                announce(f"{text} Only {spoken(camera_choice)} is on.")
        else:
            face_check()
        worker.start()
        if ruby is not None and two_hand:
            ruby.reply("You have access to both hands now, sir.")
        detailed = False  # the x key: the detailed exoskeleton (medical B4)
        hud = Hud(layers)  # the h key switches to the debug view (hud = None)
        while True:
            shown = preview.take(PREVIEW_IDLE_S)
            if shown is None and preview.closed:
                break
            if shown is not None:
                frame, hands, lines, banner, lab, body, facts, split, body_left = shown
                # Combined mode: the control picture on the left, the watching one on the right. Each
                # is drawn on with its own camera's readings; views of the halves keep their coordinates.
                # The body and face go on the half of the camera they were read from (body_camera).
                left = frame if split is None else frame[:, :round(frame.shape[1] * split)]
                right = frame if split is None else frame[:, round(frame.shape[1] * split):]
                body_half = left if body_left else right
                if hud is None:
                    draw_overlay(left, hands, lines, banner)
                    if body is not None:
                        draw_exoskeleton(body_half, *body, detailed=detailed)
                else:
                    if body is not None and detailed:
                        draw_exoskeleton(body_half, *body, detailed=True)
                    hands, facts = placed(hands, facts, split, facts_left=body_left)
                    frame = hud.render(frame, hands, banner, facts)
                if lab is not None:
                    frame = render_lab(frame, lab)
                cv2.imshow("GestureLayer", frame)

            key = cv2.waitKey(1) & 0xFF
            if key != 255 and hud is not None and hud.key(key):  # the layer menu and Tab: drawing only
                continue
            if key in (ord("q"), 27):
                break
            if key == ord("x"):  # only the drawing changes: nothing the pipeline does
                detailed = not detailed
                continue
            if key == ord("h"):  # the same: HUD or debug view
                hud = None if hud is not None else Hud(layers)
                continue
            if key != 255:
                with in_use:
                    key_pressed(key)
    except KeyboardInterrupt:
        pass
    finally:
        # The one way out, whatever ended the loop: q, a voice stop, Ctrl-C, a stop signal,
        # a dead camera or an error. The processing thread is stopped first, so the pipeline has one user
        # again; then releasing comes first so nothing below can leave a button held.
        stop.set()
        preview.close()
        if worker.ident is not None:
            worker.join(CAMERA_GIVE_UP_S)
        agent.close()
        awake.set(False)
        send(pipeline.shutdown())
        if tracked_stop is not None:
            ruby.reply_action(tracked_stop, "applied", spoken_off(vertical),
                              {"gesture_layer": "stopped"})
        if edits is not None:
            edits.close()
        if hotkey is not None:
            hotkey.close()
        for s, handler in previous_handlers.items():
            signal.signal(s, handler)
        if recorder:
            try:
                recorder.close()
            except OSError as error:
                recorder_failed = True
                print(f"Could not finalize recording metadata: {error}")
            print(f"Saved {recorder.frames} frames to {record_path}"
                  + (f" ({recorder.dropped} records dropped)" if recorder.dropped else "")
                  + (f"\nRecording stopped early: {recorder.error}" if recorder.error else ""))
        if watch_recorder:
            try:
                watch_recorder.close()
            except OSError as error:
                print(f"Could not finalize the watching camera's recording: {error}")
            print(f"Saved {watch_recorder.frames} frames from the watching camera to {record_path / WATCH}")
        stop_watching()
        if other_room is not None:
            other_room.close()
        if room_body is not None:
            room_body.close()
        frames.running = False
        watch.running = False
        time.sleep(0.05)
        cap.release()
        landmarker.close()
        if head:
            head.close()
            if head.error:
                print(f"Head tracking stopped early: {head.error!r}")
        if profiles is not None:
            save_profiles()
        if face_identity is not None:
            face_identity.close()
        if other_identity is not None:
            other_identity.close()
        for model in (control_objects, *held_models.values()):
            if model is not None:
                model.close()
        if objects_tracker:
            objects_tracker.close()
            if objects_tracker.error:
                print(f"The object detector stopped early: {objects_tracker.error!r}")
        if body_tracker:
            body_tracker.close()
            if body_tracker.error:
                print(f"Body tracking stopped early: {body_tracker.error!r}")
        if control_body:
            control_body.close()
            if control_body.error:
                print(f"Body tracking on the gesture-control camera stopped early: {control_body.error!r}")
        cv2.destroyAllWindows()
        print(metrics.summary())
    if failure:
        raise failure[0]
    status = int(recorder_failed)
    if args.analyze and recorder:
        from gesture_control.analysis import analyze

        report_path = record_path / "analysis.md"
        try:
            report_path.write_text(analyze(record_path), encoding="utf-8")
            print(f"Movement analysis saved to {report_path}")
        except (OSError, ValueError) as error:
            print(f"Movement analysis failed: {error}")
            status = 1
    elif args.analyze and not stopped_by_voice:
        print("Movement analysis requires a recording. No session was created.")
        status = 1
    return status


if __name__ == "__main__":
    raise SystemExit(main())
