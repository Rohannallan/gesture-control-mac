"""Run the real V0 script on scripted hand landmarks, with no camera and no real mouse.

Only the edges are replaced: the camera, MediaPipe inference, the preview window, the
clock and Quartz event posting. Everything in between is `gesture_v0.main()` itself, so
these tests describe what V0 actually does, not what a spec says it should do.
"""

import contextlib
import io
import sys
import tempfile
import threading
import time
import types
from dataclasses import dataclass, field
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gesture_control import app as g  # noqa: E402
import Quartz  # noqa: E402
from mediapipe.tasks.python import vision  # noqa: E402

from gesture_control import cameras as camera_choice, capture, config, mapping, perception, recording, views  # noqa: E402
from gesture_control.assist import _QuietPlaces  # noqa: E402
from gesture_control.sender import SimulatedSender  # noqa: E402
from gesture_control.signals import to_seconds  # noqa: E402

FRAME_W, FRAME_H = config.CAMERAS[config.DEFAULT_CAMERA][2][:2]
DISPLAY_W, DISPLAY_H = 1000, 800  # fake primary display, so results don't depend on the machine
FPS = 30.0


class _Device:
    """A camera as capture.connected lists it."""

    def __init__(self, name, kind):
        self.name, self.kind = name, kind

    def localizedName(self):
        return self.name

    def deviceType(self):
        return self.kind


DEVICES = {"mac": _Device("MacBook Air Camera", capture.AV.AVCaptureDeviceTypeBuiltInWideAngleCamera),
           "kreo": _Device("Kreo Owl Camera", capture.AV.AVCaptureDeviceTypeExternal)}
DT = 1 / FPS
RECORDINGS = Path(__file__).parent / "fixtures" / "recordings"

STALL = object()  # in place of landmarks: the camera delivered no frame


class Hands(list):
    """In place of one hand's landmarks: several hands, as (label, landmarks) or
    (label, landmarks, score), in the order the hand model is to list them."""

_EVENT_NAMES = {
    Quartz.kCGEventMouseMoved: "move",
    Quartz.kCGEventLeftMouseDragged: "drag",
    Quartz.kCGEventLeftMouseDown: "down",
    Quartz.kCGEventLeftMouseUp: "up",
    Quartz.kCGEventScrollWheel: "scroll",
}


@dataclass
class Event:
    kind: str  # move | drag | down | up | scroll
    frame: int  # index of the frame being processed when it was posted
    t: float
    x: float = 0.0
    y: float = 0.0
    clicks: int = 0  # click state on down/up/drag
    scroll: int = 0  # pixels, on scroll


@dataclass
class Run:
    events: list = field(default_factory=list)
    states: list = field(default_factory=list)  # per frame: "open" | "PINCHED" | "SCROLL", of the hand that drives the cursor
    results: list = field(default_factory=list)  # per frame: the pipeline's StepResult
    output: str = ""  # what the script printed
    error: object = None  # the exception that ended the run, if one did
    overlays: list = field(default_factory=list)  # per frame: (status lines, banner) given to the preview
    preview: object = None  # the last preview image, as drawn
    shown: object = None  # the last image handed to the window
    senders: list = field(default_factory=list)  # the production senders the app made; nothing leaves the Mac
    opened: list = field(default_factory=list)  # the cameras opened, in order ("mac", "kreo")

    def of(self, *kinds):
        return [e for e in self.events if e.kind in kinds]

    @property
    def buttons(self):
        """Button and scroll activity only, as compact tuples."""
        return [(e.kind, e.clicks) for e in self.of("down", "up")]

    @property
    def scroll_total(self):
        return sum(e.scroll for e in self.of("scroll"))

    def episodes(self, state):
        """Number of separate runs of `state` across the frames."""
        return sum(1 for i, s in enumerate(self.states) if s == state and (i == 0 or self.states[i - 1] != state))

    def cursor_at(self, frame):
        """Last cursor position posted while processing `frame` (None if nothing was posted)."""
        pts = [(e.x, e.y) for e in self.events if e.frame == frame and e.kind in ("move", "drag")]
        return pts[-1] if pts else None


def _point(p):
    # MediaPipe always reports a depth; a V1 recording has none to give back.
    return types.SimpleNamespace(x=float(p[0]), y=float(p[1]), z=float(p[2]) if len(p) > 2 and p[2] is not None else 0.0)


def _handed(label="Right", score=0.99):
    return [types.SimpleNamespace(category_name=label, score=score)]


class _Awake:
    """KeepAwake without caffeinate: a test never changes how the Mac sleeps."""

    def __init__(self):
        self.on = False

    def set(self, on):
        self.on = on


def _with_hook(faces):
    """The app builds LatestIdentity with an on_learnt hook: give it to the stand-in, as the real one keeps it."""
    def build(*args, on_learnt=None, **kwargs):
        # The other camera's check is built without a hook. The app keeps it apart from this one
        # (app.other_face), so it must not clear the hook the first one was given.
        if on_learnt is not None:
            faces._on_learnt = on_learnt
        return faces
    return build


def run_v0(frames, keys=None, camera_frame=None, argv=(), recordings_dir=None, expect_error=False, head=None,
           shortcut=(), shortcut_available=True, stuck_preview_s=None, mode_requests=None, contacts=None,
           faces=None, hud=False, cameras=None):
    """Feed `frames` through gesture_v0.main() and return what it posted.

    frames: list of (time_seconds, landmarks). landmarks is None for "no hand", else 21
            points in normalized image coordinates. Two special values: STALL means the
            camera delivered nothing up to that time, and an exception instance is raised
            from the hand model on that frame.
    keys:   {frame_index: "m"}; the key is delivered after that frame is processed, as in
            the live loop. A "q" is pressed after the last frame unless one is scripted.
            A callable is called in place of a key press (to raise, or to send a signal).
    hud:    draw the HUD, as the app does. Without it the debug view is drawn, whose status lines
            and banner the tests read from `overlays`.
    head:   a stand-in for LatestHead (called with the face model). Without one, head
            tracking is off, as it is when the face model file is missing.
    shortcut: frame indices during which the global shortcut is pressed (once each). It is
            noticed when the loop next looks, which is as the following frame arrives.
    stuck_preview_s: run the app's own LatestPreview instead of the lockstep one, and make the
            first preview update take this many real seconds, then quit (`keys` is not used).
            Shows what the cursor does while the preview is slow, as behind a full-screen game.
    contacts: a contacts file for the medical scene. Without one the list is empty. Either way
            the production sender is simulated and the place lookup is quiet: a test never
            messages a real contact or asks for the Mac's location.
    faces:  a stand-in for LatestIdentity. Without one, face recognition is off, as it is when
            its model files are missing. A test never reads or writes the real Keychain.
    cameras: the cameras connected, as a list of DEVICES keys (default: the Mac's only). A key
            callable may change the list, as plugging one in or out does. The remembered camera
            choice is kept in a temporary folder, never the real one.
    """
    cameras = ["mac"] if cameras is None else cameras
    keys = dict(keys or {})
    mode_requests = dict(mode_requests or {})
    if "q" not in keys.values():
        keys[len(frames) - 1] = "q"
    image = camera_frame if camera_frame is not None else np.zeros((FRAME_H, FRAME_W, 3), np.uint8)
    run = Run()
    clock = [frames[0][0] if frames else 0.0]
    cursor = [0, -1]  # [frames handed out, index being processed]
    seen_images = []
    last_location = [types.SimpleNamespace(x=0.0, y=0.0)]
    real_location = Quartz.CGEventGetLocation

    class FakeLatestFrame:
        def __init__(self, cap):
            self.running = True

        def next(self, last_seq, timeout=1.0):
            if cursor[0] >= len(frames):  # the camera is dead: time passes, nothing arrives
                clock[0] += timeout
                return None, 0.0, last_seq
            cursor[1] = cursor[0]
            cursor[0] += 1
            clock[0] = frames[cursor[1]][0]
            if frames[cursor[1]][1] is STALL:
                return None, 0.0, last_seq
            return image.copy(), clock[0], cursor[0]

    class FakeCapture:
        fps = FPS

        def __init__(self, choice, device, *mode):
            self.name = device.localizedName()
            run.opened.append(choice)

        def read(self, timeout=1.0):  # a camera opened for one look (face_id.look) reads its own pictures
            return True, image.copy()

        def release(self):
            pass

    class FakeHotkey:
        available = shortcut_available

        def __init__(self, *, voice_control=False):
            self.noticed = set()
            self.voice_control = voice_control

        def pressed(self):
            due = {i for i in shortcut if i < cursor[1]} - self.noticed  # pressed during an earlier frame
            self.noticed |= due
            return len(due)

        def requested_mode(self):
            return mode_requests.pop(cursor[1] - 1, None) if self.voice_control else None

        def close(self):
            run.hotkey_closed = True

    class FakeLandmarker:
        def detect_for_video(self, mp_image, timestamp_ms):
            seen_images.append(mp_image.numpy_view().copy())
            landmarks = frames[cursor[1]][1]
            if isinstance(landmarks, BaseException):
                raise landmarks
            if landmarks is None:
                return types.SimpleNamespace(hand_landmarks=[], hand_world_landmarks=[], handedness=[])
            hands = landmarks if isinstance(landmarks, Hands) else [("Right", landmarks)]
            points = [[_point(p) for p in hand[1]] for hand in hands]
            return types.SimpleNamespace(hand_landmarks=points, hand_world_landmarks=points,
                                         handedness=[_handed(hand[0], *hand[2:]) for hand in hands])

        def close(self):
            pass

    def post(tap, event):
        kind = _EVENT_NAMES.get(Quartz.CGEventGetType(event))
        if kind is None:
            return
        if kind == "scroll":
            # A scroll event carries no position of its own: macOS delivers it wherever the
            # cursor is, which here is the last place the script moved it to.
            e = Event(kind, cursor[1], clock[0], last_location[0].x, last_location[0].y)
            e.scroll = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGScrollWheelEventPointDeltaAxis1)
        else:
            loc = real_location(event)
            last_location[0] = types.SimpleNamespace(x=loc.x, y=loc.y)
            e = Event(kind, cursor[1], clock[0], loc.x, loc.y)
            if kind != "move":
                e.clicks = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGMouseEventClickState)
        run.events.append(e)

    class LockstepPreview:
        """Stands in for LatestPreview so a run is the same every time.

        The app works the cursor out on a thread of its own and shows the preview on the main
        thread. Here the processing thread waits, after handing over each frame, until the
        main thread has shown it, read the key and acted on it, and comes back for the next.
        So a key scripted for frame i is acted on after frame i and before frame i + 1, as it
        was when both ran in one loop.
        """

        def __init__(self):
            self.closed = False
            self._cond = threading.Condition()
            self._snapshot = None
            self._main_waiting = False  # the main thread is back for a frame: done with the last

        def publish(self, snapshot):
            with self._cond:
                self._snapshot = snapshot
                self._cond.notify_all()
                self._cond.wait_for(lambda: (self._snapshot is None and self._main_waiting) or self.closed)

        def take(self, timeout):
            with self._cond:
                self._main_waiting = True
                self._cond.notify_all()
                self._cond.wait_for(lambda: self._snapshot is not None or self.closed)
                snapshot, self._snapshot = self._snapshot, None
                self._main_waiting = False
                return snapshot

        def close(self):
            with self._cond:
                self.closed = True
                self._cond.notify_all()

    real_overlay, real_status = g.draw_overlay, g.status_lines

    def status(metrics, result, *args):
        facts = result.primary.facts  # of the hand that drives the cursor
        run.states.append("SCROLL" if facts.scrolling else "PINCHED" if facts.pinched else "open")
        run.results.append(result)
        return real_status(metrics, result, *args)

    def overlay(frame, hands, lines, banner=None):
        run.overlays.append((lines, banner))
        real_overlay(frame, hands, lines, banner)
        run.preview = frame

    def stuck_wait_key(_):
        time.sleep(stuck_preview_s)  # the real sleep: the fake clock is the app's, not this thread's
        return ord("q")

    def wait_key(_):
        key = keys.get(cursor[1])
        if callable(key):
            key()
            return 255
        return ord(key) if key else 255

    bounds = types.SimpleNamespace(
        origin=types.SimpleNamespace(x=0.0, y=0.0),
        size=types.SimpleNamespace(width=float(DISPLAY_W), height=float(DISPLAY_H)),
    )
    fake_time = types.SimpleNamespace(perf_counter=lambda: clock[0], sleep=lambda s: None)
    out = io.StringIO()
    choice_dir = tempfile.TemporaryDirectory()  # the remembered camera never touches the real one
    # Every connected camera opens unless he said "use one camera" (8 December 2026). The harness
    # starts from "use one camera", so a test runs one camera unless it asks for both (--both-cameras).
    (Path(choice_dir.name) / "camera.json").write_text('{"both": false}', encoding="utf-8")
    with contextlib.ExitStack() as stack:
        stack.callback(choice_dir.cleanup)
        for target, name, value in [
            (g, "time", fake_time),
            (g, "LatestFrame", FakeLatestFrame),
            (g, "GlobalHotkey", FakeHotkey),
            (g, "LatestPreview", LockstepPreview if stuck_preview_s is None else g.LatestPreview),
            (g, "draw_overlay", overlay),
            (g, "Hud", g.Hud if hud else lambda layers: None),
            (g, "status_lines", status),
            (g, "MODEL_PATH", Path(__file__)),  # only checked for existence; inference is stubbed
            (g, "FACE_MODEL_PATH", Path(__file__) if head else Path("/nonexistent/no-face-model")),
            (g, "LatestHead", head or g.LatestHead),
            (g, "FaceLandmarker", lambda path: None),
            (g, "RECORDINGS_DIR", Path(recordings_dir) if recordings_dir else Path("/nonexistent/never-written")),
            (g, "CONTACTS_PATH", Path(contacts) if contacts else Path("/nonexistent/no-contacts.json")),
            (g, "SenderAgent", lambda: run.senders.append(SimulatedSender()) or run.senders[-1]),
            (g, "NearbyPlaces", _QuietPlaces),
            (g, "KeepAwake", _Awake),
            (g, "FACE_DETECTOR_PATH", Path(__file__) if faces else Path("/nonexistent/no-face-detector")),
            (g, "FACE_RECOGNIZER_PATH", Path(__file__) if faces else Path("/nonexistent/no-face-recognizer")),
            # A class: one check of its own for each camera; an object: the one check every camera shares.
            (g, "LatestIdentity", faces if isinstance(faces, type) else _with_hook(faces) if faces
             else g.LatestIdentity),
            (capture, "_permitted", lambda: True),
            (capture, "connected", lambda: [DEVICES[name] for name in cameras]),
            (capture, "Camera", FakeCapture),
            (camera_choice, "CHOICE_PATH", Path(choice_dir.name) / "camera.json"),
            (camera_choice, "FACES_PATH", Path(choice_dir.name) / "face_cameras.json"),
            (views, "VIEWS_PATH", Path(choice_dir.name) / "camera_views.json"),
            (g, "KeychainUprights", lambda: types.SimpleNamespace(load=lambda name: {}, save=lambda name, kept: None,
                                                                   forget=lambda name: None)),
            (g.cv2, "imshow", lambda name, image: setattr(run, "shown", image)),
            (g.cv2, "waitKey", wait_key if stuck_preview_s is None else stuck_wait_key),
            (g.cv2, "destroyAllWindows", lambda: None),
            (vision.HandLandmarker, "create_from_options", staticmethod(lambda options: FakeLandmarker())),
            (Quartz, "CGEventPost", post),
            (Quartz, "CGPreflightPostEventAccess", lambda: True),
            (Quartz, "CGDisplayBounds", lambda display: bounds),
            # The script asks macOS where the cursor is before a cleanup release. On a real
            # system that is wherever it last moved the cursor to.
            (Quartz, "CGEventGetLocation", lambda event: last_location[0]),
        ]:
            stack.enter_context(mock.patch.object(target, name, value))
        stack.enter_context(contextlib.redirect_stdout(out))
        try:
            g.main(list(argv))
        except BaseException as error:  # kept, so a test can check both what was posted and what ended the run
            run.error = error
            if not expect_error:
                raise
    run.output = out.getvalue()
    run.seen_images = seen_images
    return run


# --------------------------------------------------------------------------------------
# Scripted hands
# --------------------------------------------------------------------------------------
HAND_SIZE = 100.0  # pixels, wrist to middle knuckle: what V0 divides pinch distances by
FINGER = 80.0  # pixels, index knuckle to index tip when the finger is straight


def hand(at=(0.5, 0.5), index=1.0, middle=1.2, curl=(0.0, 0.0)):
    """A synthetic hand whose two pinch ratios and position are set directly.

    at:     where the index knuckle sits, as a fraction of the active region (0..1), so
            (0.5, 0.5) points at the middle of the screen.
    index:  thumb-to-index-tip distance in hand sizes (V0's "pinch" reading).
    middle: thumb-to-middle-tip distance in hand sizes (V0's "scroll" reading).
    curl:   extra index-fingertip displacement in pixels, to imitate the finger curling
            toward the thumb during a pinch without the knuckle moving.
    """
    left, top, right, bottom = config.ACTIVE_REGION
    kx = (left + at[0] * (right - left)) * FRAME_W
    ky = (top + at[1] * (bottom - top)) * FRAME_H
    tip = (kx + curl[0], ky - FINGER + curl[1])
    thumb = (tip[0] + index * HAND_SIZE, tip[1])
    middle_tip = (thumb[0], thumb[1] - middle * HAND_SIZE)
    middle_knuckle = (kx + 20.0, ky)
    wrist = (middle_knuckle[0], middle_knuckle[1] + HAND_SIZE)
    pts = [(kx, ky)] * 21
    pts[perception.WRIST], pts[perception.THUMB_TIP], pts[perception.INDEX_TIP] = wrist, thumb, tip
    pts[perception.MIDDLE_MCP], pts[perception.MIDDLE_TIP] = middle_knuckle, middle_tip
    pts[config.POINTER_BASE] = (kx, ky)
    return [(x / FRAME_W, y / FRAME_H, 0.0) for x, y in pts]


OPEN = dict(index=1.0, middle=1.2)
CLICK = dict(index=0.10, middle=1.2)
SCROLL = dict(index=1.0, middle=0.15)
LOOSE = dict(index=1.0, middle=0.60)  # a scroll pinch reading as slightly open, as blur makes it


def script(*steps, start=100.0):
    """Build frames from (count, landmarks-or-None) steps at 30 FPS.

    A step's landmarks may be a callable taking the step-local frame index.
    """
    frames, t = [], start
    for count, pose in steps:
        for i in range(count):
            frames.append((t, pose(i) if callable(pose) else pose))
            t += DT
    return frames


def live(frames, setup="m", keys=None, expect_error=False):
    """Run with the given keys pressed first, one per leading empty frame ("m" = control on).

    Returned frame indices are shifted by len(setup); use `Run.offset` to translate.
    """
    start = frames[0][0]
    lead = [(start - (len(setup) - i) * DT, None) for i in range(len(setup))]
    all_keys = {i: k for i, k in enumerate(setup)}
    all_keys.update({i + len(setup): k for i, k in (keys or {}).items()})
    run = run_v0(lead + list(frames), all_keys, expect_error=expect_error)
    run.offset = len(setup)
    return run


def screen(at):
    """Where a region-relative point (0..1) lands on the fake display."""
    return (min(max(at[0], 0.0), 1.0) * (DISPLAY_W - 1), min(max(at[1], 0.0), 1.0) * (DISPLAY_H - 1))


# --------------------------------------------------------------------------------------
# Recorded hands
# --------------------------------------------------------------------------------------
def load_recording(name):
    """Frames from a fixture recording, as (time, landmarks-or-None) pairs."""
    take = recording.load(RECORDINGS / f"{name}.jsonl")
    return [(to_seconds(e.raw.processed_timestamp_ns), list(e.raw.hands[0].image_landmarks) if e.raw.hands else None)
            for e in take.events if isinstance(e, recording.Frame)]


def drop_hand(frames, start, end):
    """The same frames with the hand missing between two times (seconds from the first frame)."""
    t0 = frames[0][0]
    return [(t, None if start <= t - t0 < end else lm) for t, lm in frames]


def pointer(landmarks):
    """Screen position an open, steady hand with these landmarks points at (its index fingertip)."""
    x, y = landmarks[perception.INDEX_TIP][:2]
    return screen(mapping.to_region(x, y))
