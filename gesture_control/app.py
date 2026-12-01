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
    1-9  while recording: mark this moment (the list is printed when recording starts)
    q / Esc  quit and print the metrics summary
"""

import argparse
import json
import signal
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2

from gesture_control import identity
from gesture_control.capture import CameraUnavailable, LatestFrame, describe, open_camera
from gesture_control.config import CAMERA_GIVE_UP_S, CAMERA_STALL_S
from gesture_control.diagnostics import Metrics, control_banner, draw_overlay, status_lines
from gesture_control.dual_pinch import ClipTransform
from gesture_control.head import LatestHead
from gesture_control.hotkey import SHORTCUT_NAME, GlobalHotkey
from gesture_control.interaction import DictationShortcut, Drag, Move, Press
from gesture_control.kokoro_voice import DEFAULT_VOICE, available_voices
from gesture_control.lab import MODES
from gesture_control.lab_view import render_lab
from gesture_control.output import QuartzMouseOutput, ensure_event_access
from gesture_control.perception import FaceLandmarker, HandLandmarker
from gesture_control.pipeline import Pipeline
from gesture_control.recording import ANNOTATION_LABELS, SessionRecorder, new_manifest
from gesture_control.ruby import (
    Command, MODEL_PATH as VOICE_MODEL_PATH, RubyAsleep, RubyListener, RubyUnavailable,
)
from gesture_control.signals import SCHEMA_VERSION, CameraFrameMeta, RawSignalFrame, to_ns
from gesture_control.terminal_session import SessionCommands, TerminalError, run_terminal_session

# Tuning values live in gesture_control/config.py. What stays here is not tuning.
ROOT = Path(__file__).resolve().parent.parent  # the repository: the model and recordings live beside the package
MODEL_PATH = ROOT / "models" / "hand_landmarker.task"
FACE_MODEL_PATH = ROOT / "models" / "face_landmarker.task"
RECORDINGS_DIR = ROOT / "recordings"
TOGGLE_KEYS = {ord("m"): "control", ord("c"): "clicking", ord("d"): "drag"}
def publish_gesture_status(folder, pipeline, hands_detected, camera_active):
    """Write the facts Ruby may read. She does not invent this state."""
    payload = {
        "gesture_layer": "running",
        "camera": "active" if camera_active else "stalled",
        "hands_detected": hands_detected,
        "interaction_mode": "two_hand" if pipeline.two_hand else "single_hand",
        "mouse_control": "on" if pipeline.control else "off",
        "clicking": "on" if pipeline.clicking else "off",
        "drag": "on" if pipeline.drag else "off",
    }
    path = Path(folder) / "status.json"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload), encoding="utf-8")
    temporary.replace(path)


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
MOVEMENT_MARKERS = {ord("v"): "voluntary_movement", ord("i"): "involuntary_movement"}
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
    parser.add_argument("--ruby", action="store_true", help="start Ruby's local voice controls with the camera off")
    parser.add_argument("--ruby-woken", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--voice-model", type=Path, help="path to Ruby's local Vosk model")
    parser.add_argument("--ruby-voice", metavar="NAME", help=f"local Kokoro voice (default: {DEFAULT_VOICE})")
    parser.add_argument("--list-ruby-voices", action="store_true", help="list the installed Kokoro voice profiles")
    parser.add_argument("--ruby-session", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.ruby_woken and not args.ruby:
        parser.error("--ruby-woken requires --ruby.")
    if args.ruby_session is not None and (args.ruby or not args.unified):
        parser.error("--ruby-session is for Ruby's GestureLayer Terminal.")
    args.unified |= args.ruby
    if args.voice_model and not args.ruby:
        parser.error("--voice-model requires --ruby.")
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
    if record_path and record_path.exists():
        raise SystemExit(f"{record_path} already exists. Pick another name or delete it first.")

    if not MODEL_PATH.exists():
        raise SystemExit(f"Missing model file: {MODEL_PATH}\nSee README.md (Setup) for the download command.")
    if args.ruby:
        return run_ruby(args, session_name)
    if args.ruby_session is not None:
        with SessionCommands(args.ruby_session) as commands:
            return run_app(args, session_name, record_path, ruby=commands, two_hand=commands.two_hand)
    return run_app(args, session_name, record_path)


def run_ruby(args, base_name):
    previous_handlers = {sig: signal.signal(sig, _stop) for sig in STOP_SIGNALS}
    try:
        with RubyListener(args.voice_model or VOICE_MODEL_PATH, voice=args.ruby_voice or DEFAULT_VOICE) as ruby:
            number = 1
            announce = args.ruby_woken
            while True:
                two_hand = ruby.wait_for_start(RECORDINGS_DIR, announce=announce)
                announce = False
                if base_name:
                    name = base_name if number == 1 else f"{base_name}-{number}"
                    while (RECORDINGS_DIR / name).exists():
                        number += 1
                        name = f"{base_name}-{number}"
                else:
                    name = datetime.now().strftime("gesture-%Y%m%d-%H%M%S-%f")
                record_path = RECORDINGS_DIR / name
                arguments = ["--unified", "--record" if args.record else "--analyze", name]
                if args.label is not None:
                    arguments.append(f"--label={args.label}")
                if args.notes is not None:
                    arguments.append(f"--notes={args.notes}")
                try:
                    status = run_terminal_session(ruby, ROOT, record_path, arguments, two_hand=two_hand)
                except TerminalError as error:
                    print(f"Ruby could not manage the GestureLayer Terminal: {error}", flush=True)
                except RubyAsleep:
                    return 0
                else:
                    print("GestureLayer stopped." if status == 0 else "GestureLayer Terminal finished.", flush=True)
                if record_path.exists():
                    print(f"Session files: {record_path}", flush=True)
    except RubyUnavailable as error:
        raise SystemExit(f"Ruby: {error}") from error
    except RubyAsleep:
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        for sig, handler in previous_handlers.items():
            signal.signal(sig, handler)


def run_app(args, session_name, record_path, *, ruby=None, two_hand=False):
    """Run one camera session. Voice commands arrive from Ruby’s Terminal."""
    wispr_flow = args.wispr_flow or args.unified
    desktop_transform = args.two_hand_transform or args.unified
    system_mode = not args.observe and (args.two_hand_lab in (None, "aim") or wispr_flow)
    events_allowed = system_mode and ensure_event_access()
    if system_mode and not events_allowed:
        print("WARNING: no Accessibility permission, so cursor/click events will be ignored.\n"
              "  Grant it to your terminal app in System Settings > Privacy & Security > Accessibility,\n"
              "  then restart the terminal.")

    try:
        cap = open_camera()
    except CameraUnavailable as error:
        raise SystemExit(str(error))

    landmarker = HandLandmarker(MODEL_PATH)
    models = {"hand_landmarker": MODEL_PATH}
    head = None
    if FACE_MODEL_PATH.exists():
        head = LatestHead(FaceLandmarker(FACE_MODEL_PATH))
        models["face_landmarker"] = FACE_MODEL_PATH
    else:
        print(f"Head tracking is off: no model file at {FACE_MODEL_PATH}. See README.md (Setup). Hands work without it.")

    source_name, nominal_fps = describe(cap)
    frames = LatestFrame(cap)
    output = QuartzMouseOutput()
    identities = identity.HandIdentities()
    pipeline = Pipeline(output.display, wispr_flow=wispr_flow, control_on=args.control_on or args.unified,
                        lab_mode=args.two_hand_lab, desktop_transform=desktop_transform,
                        two_hand=two_hand or not args.unified, steady_pointer=args.unified)
    edits = transforms = None
    metrics = Metrics()
    recorder = None
    recorder_failed = False
    stopped_by_voice = False

    had_hand = False
    seq, last_frame_t = 0, time.perf_counter()
    last_ns = None  # the time of the last frame or stall the pipeline was stepped with
    sent = None  # the screen position last sent to macOS
    # The pipeline, recorder, metrics and output belong to the processing thread. The main
    # thread touches them only while holding `in_use`: for a key press, and after the
    # processing thread has ended, to clean up.
    in_use = threading.Lock()
    stop = threading.Event()
    preview = LatestPreview()
    failure = []  # the exception that ended the processing thread, if one did

    def toggle(name):
        if args.observe and name == "control":
            return
        send(pipeline.toggle(name))
        if recorder:
            recorder.toggle(last_ns or 0, name)  # recording carries on whatever control does

    def set_two_hand(requested):
        if requested is not None and requested != pipeline.two_hand:
            toggle("two_hand")
            print("V3 two-hand mode" if requested else "V2 single-hand mode", flush=True)

    def shortcuts():
        """Apply pending controls and return True if Ruby asked to stop the session."""
        if hotkey is not None:
            for _ in range(hotkey.pressed()):
                toggle("control")
                print(f"Mouse control {'ON' if pipeline.control else 'off'} ({SHORTCUT_NAME})")
            if args.unified:
                set_two_hand(hotkey.requested_mode())
        if ruby is not None:
            for command in ruby.take_commands():
                if command == Command.STOP:
                    return True
                if command == Command.START:
                    if not pipeline.control:
                        toggle("control")
                        print("GestureLayer resumed.", flush=True)
                        ruby.reply("Gesture control is back on, sir.")
                    else:
                        ruby.reply("Gesture control is already running, sir.")
                elif command in VOICE_MODES:
                    name, requested, done, already = VOICE_MODES[command]
                    if args.observe and name == "control":
                        continue
                    releases = pipeline.set_flag(name, requested)
                    if releases is None:
                        ruby.reply(already)
                    else:
                        send(releases)
                        if recorder:
                            recorder.toggle(last_ns or 0, name)
                        print(f"{name} {'ON' if getattr(pipeline, name) else 'off'}", flush=True)
                        ruby.reply(done)
                else:
                    requested = command == Command.TWO_HAND_ON
                    set_two_hand(requested)
                    ruby.reply("You have access to both hands now, sir." if requested
                               else "Single-hand mode is on, sir.")
        return False

    def send(commands, transform_token=None):
        nonlocal sent
        for command in commands:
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

    def key_pressed(key):
        if key in TOGGLE_KEYS:
            toggle(TOGGLE_KEYS[key])
        elif key == ord("r"):
            metrics.reset()
        elif recorder and ord("1") <= key < ord("1") + len(ANNOTATION_LABELS):
            recorder.annotate(last_ns, ANNOTATION_LABELS[key - ord("1")])
        elif recorder and key in MOVEMENT_MARKERS:
            recorder.annotate(last_ns, MOVEMENT_MARKERS[key])

    def step(frame, stamp):
        """Process one camera frame, or a wait with none. Returns what the preview should show,
        None when there is nothing new to show, or False when the session has ended."""
        nonlocal recorder, recorder_failed, had_hand, last_frame_t, last_ns, stopped_by_voice
        if shortcuts():
            stopped_by_voice = True
            return False
        if frame is None:
            now = time.perf_counter()
            if now - last_frame_t >= CAMERA_GIVE_UP_S:
                print("No camera frames arriving (camera permission?).")
                return False
            metrics.stalls += 1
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
        t0 = time.perf_counter()
        detections = landmarker.detect(frame, stamp)
        now = last_frame_t = time.perf_counter()
        metrics.infer_ms.append((now - t0) * 1000)
        metrics.frame(now, seq)

        source_ns, last_ns = to_ns(stamp), to_ns(now)
        camera = CameraFrameMeta(seq, source_ns, w, h, nominal_fps, source_name, mirrored_for_display=True)
        head_seen, head_ms = head.latest() if head else (None, None)
        raw = RawSignalFrame(SCHEMA_VERSION, camera, last_ns, identities.assign(detections, w, h, source_ns), head_seen,
                             metrics.infer_ms[-1], head_ms)
        if transforms is not None:
            transform_token = transforms.target() if pipeline.two_hand and pipeline.control else None
            transform_ready = transforms.ready(transform_token)
        else:
            transform_token = edits.token if edits is not None else None
            transform_ready = transform_token is not None
        result = pipeline.step(raw, transform_ready=transform_ready)
        send(result.commands, transform_token)
        if ruby is not None and getattr(ruby, "folder", None) is not None and seq % 10 == 0:
            try:
                publish_gesture_status(ruby.folder, pipeline, len(raw.hands), True)
            except OSError as error:
                print(f"Ruby status was not written: {error}", flush=True)

        if record_path and recorder is None and not recorder_failed:
            try:
                recorder = SessionRecorder(record_path, new_manifest(
                    session_name, camera, output.display, models, args.label, args.notes,
                    wispr_flow=wispr_flow, control_on=pipeline.control, lab_mode=args.two_hand_lab,
                    desktop_transform=desktop_transform, two_hand=pipeline.two_hand, steady_pointer=args.unified))
            except OSError as error:
                recorder_failed = True
                print(f"Recording could not start: {error}")
            else:
                print("Recording. Keys that mark a moment:  "
                      + "  ".join(f"{i} {label}" for i, label in enumerate(ANNOTATION_LABELS, 1))
                      + "  v voluntary movement  i involuntary movement")
        if recorder:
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
        banner = control_banner(pipeline.control, events_allowed) if system_mode else None
        return frame, hands, lines, banner, result.lab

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
        worker.start()
        if ruby is not None and two_hand:
            ruby.reply("You have access to both hands now, sir.")
        while True:
            shown = preview.take(PREVIEW_IDLE_S)
            if shown is None and preview.closed:
                break
            if shown is not None:
                frame, hands, lines, banner, lab = shown
                draw_overlay(frame, hands, lines, banner)
                if lab is not None:
                    frame = render_lab(frame, lab)
                cv2.imshow("GestureLayer", frame)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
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
        send(pipeline.shutdown())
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
        frames.running = False
        time.sleep(0.05)
        cap.release()
        landmarker.close()
        if head:
            head.close()
            if head.error:
                print(f"Head tracking stopped early: {head.error!r}")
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
