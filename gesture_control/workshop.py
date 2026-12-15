"""The 3D workshop: a model on the whole screen, turned, moved and resized by hand.

    .venv/bin/python -m gesture_control.workshop
    .venv/bin/python -m gesture_control.workshop --record NAME   (also saves the hand points)

Close GestureLayer first, or its cursor moves too. The Mac's camera sees the hands; the Kreo, where
it is connected, gives their distance. The first time, and after the Kreo moves (key c), one open
hand moved about shows the workshop where the Kreo stands.

Nothing here posts input to macOS. No picture is saved or sent; --record keeps hand points only.
"""

import argparse
import json
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from AppKit import NSScreen

from gesture_control.capture import CameraUnavailable, LatestFrame, open_camera
from gesture_control.config import (
    CAMERA_GIVE_UP_S, CAMERA_STALL_S, CAMERAS, KREO_FRESH_S, KREO_LEAD_S, RIG_SETTLED, RIG_SETUP_S, RIG_SLIPPED,
    RIG_SLIPPED_LOOKS, RIG_WATCH, WORKSHOP_LOWERED, WORKSHOP_NEAR_CM,
)
from gesture_control.engine_model import engine
from gesture_control.gestures import pinch_ratio
from gesture_control.hand_rig import (
    Grip, HandSpace, JoinedTurn, Rig, SmoothTurn, arm_offset, between, fit, own_distance, palm, palm_points, palm_turn,
)
from gesture_control.identity import TRACK_IDS, HandIdentities
from gesture_control.lens import FOCALS, load as load_lenses
from gesture_control.manipulate import Hand, Workshop, in_scene
from gesture_control.perception import INDEX_TIP, HandLandmarker
from gesture_control.signals import to_ns
from gesture_control.workshop_view import WorkshopView

ROOT = Path(__file__).resolve().parent.parent
MODEL_PATH = ROOT / "models" / "hand_landmarker.task"
TAKES = ROOT / "recordings" / "workshop"
WINDOW = "Workshop"
SETUP_SAMPLES = round(RIG_SETUP_S * CAMERAS["mac"][2][2])
HINT = ("Pinch the engine: hold it    Both hands: hold and resize    Pinch well beside it: spin    "
        "Two quick pinches: reset    C: set up the Kreo    Q: quit")
_PLAIN = ("Two cameras", "Kreo not used for this hand", "Setting up the Kreo")  # the rest ask for something
_WHITE, _DIM, _AMBER = (245, 240, 235), (150, 140, 130), (70, 180, 255)


class HandCamera:
    """One camera with a hand model of its own, on its own thread, keeping its last few readings."""

    def __init__(self, choice):
        self.error = self.picture = None
        self._readings = deque(maxlen=16)
        self._lock = threading.Lock()
        self._cap = open_camera(choice)
        self._frames, self._model = LatestFrame(self._cap), HandLandmarker(MODEL_PATH)
        self._running = True
        self._thread = threading.Thread(target=self._loop, name=f"workshop-{choice}", daemon=True)
        self._thread.start()

    def _loop(self):
        seq = 0
        while self._running:
            frame, stamp, seq = self._frames.next(seq, 0.5)
            if frame is None:
                continue
            frame = cv2.flip(frame, 1)
            try:
                hands = self._model.detect(frame, stamp)
            except Exception as error:  # kept for the workshop's loop, which says it
                self.error = error
                return
            self.picture = frame
            with self._lock:
                self._readings.append((stamp, hands, frame.shape[1], frame.shape[0]))

    def newest(self):
        """(stamp, hands, width, height), or None before the first."""
        with self._lock:
            return self._readings[-1] if self._readings else None

    def near(self, stamp):
        """The reading nearest `stamp`, or None when none is within KREO_FRESH_S."""
        with self._lock:
            found = min(self._readings, key=lambda reading: abs(reading[0] - stamp), default=None)
        return found if found is not None and abs(found[0] - stamp) <= KREO_FRESH_S else None

    def close(self):
        self._running = self._frames.running = False
        self._thread.join(2.0)
        self._cap.release()
        self._model.close()


class Hands:
    """Both cameras' readings in, the workshop's hands out: where each is and whether it is pinched."""

    def __init__(self, rig=None):
        self.space = HandSpace(rig)
        self.paired = False  # the last picture's hands all had their distance from both cameras
        self._identities = HandIdentities()
        self._grips = {name: Grip() for name in TRACK_IDS}
        self._ignored = set()  # pinches that began on a lowered hand
        self._joined = {name: JoinedTurn() for name in TRACK_IDS}
        self._turns = {name: SmoothTurn() for name in TRACK_IDS}
        self._last = {}  # track -> its last (point, turn, arm)

    def step(self, reading, kreo):
        """{track: Hand} for one Mac reading beside the Kreo's of the same moment, or None."""
        now, detections, width, height = reading
        seen = {hand.track_id: hand for hand in self._identities.assign(detections, width, height, to_ns(now))}
        kreo_points = [] if kreo is None else [palm(hand.image_landmarks, *kreo[2:]) for hand in kreo[1]]
        points = {name: palm(hand.image_landmarks, width, height) for name, hand in seen.items()}
        placed = self.space.step(now, {
            name: (points[name], own_distance(hand.image_landmarks, hand.world_landmarks, width, height))
            for name, hand in seen.items()}, kreo_points,
            {name: arm_offset(hand.world_landmarks) for name, hand in seen.items()})
        self.paired = bool(placed) and all(point.paired for point in placed.values())
        hands = {}
        for name, grip in self._grips.items():
            held = grip.closed
            closed = grip.update(pinch_ratio(seen[name].image_landmarks, width, height, INDEX_TIP)
                                 if name in placed else None, now)
            if not closed:
                self._ignored.discard(name)
            elif not held and points[name][1] > WORKSHOP_LOWERED:
                self._ignored.add(name)
            if name in placed:
                turn = self._turn(name, seen[name], placed[name].kreo, kreo, now, width, height)
                self._last[name] = (in_scene(placed[name].position),
                                    None if turn is None else self._turns[name](turn, now),
                                    in_scene(placed[name].arm))
            elif not closed:  # a held hand lost for a moment stays where it was
                continue
            point, turn, arm = self._last[name]
            hands[name] = Hand(point, turn, closed and name not in self._ignored, name in placed, arm)
        return hands

    def _turn(self, name, hand, which, kreo, now, width, height):
        """Which way a palm faces, or None: from both pictures where the Kreo's hand `which` is the same one."""
        mac, both = palm_turn(hand.world_landmarks), None
        if mac is None:
            return None
        if which is not None:
            both = self.space.rig.palm_turn(
                palm_points(hand.image_landmarks, width, height),
                palm_points(kreo[1][which].image_landmarks, *kreo[2:]), hand.world_landmarks)
        return self._joined[name](mac, both, now)


def _raised(reading):
    """[(hand, its palm points)] of the hands in a reading that are not resting low in the picture."""
    found = [(hand, palm_points(hand.image_landmarks, *reading[2:])) for hand in reading[1]]
    return [(hand, points) for hand, points in found if points[:, 1].mean() < WORKSHOP_LOWERED]


def _sample(reading, kreo):
    """What one moment says about where the Kreo stands, for `fit`, or None: one hand up in both pictures."""
    mac, beside = _raised(reading), [] if kreo is None else _raised(kreo)
    if not len(mac) == len(beside) == 1:  # with two up, each camera might take a different one
        return None
    (hand, points), (other, seen) = mac[0], beside[0]
    own = own_distance(hand.image_landmarks, hand.world_landmarks, *reading[2:])
    turns = palm_turn(hand.world_landmarks), palm_turn(other.world_landmarks)
    return None if own is None or None in turns else (points, own, seen, between(*turns))


class Setup:
    """Collects one open hand moved about, seen by both cameras, until the Kreo can be placed."""

    def __init__(self, why=None):
        self.why = why or "One open hand up, the other down: push, pull, side to side, and tilt it."
        self.samples = []

    def step(self, reading, kreo):
        """A Rig once there is one, else None. On a poor take it starts over and `why` says so."""
        if (sample := _sample(reading, kreo)) is not None:
            self.samples.append(sample)
        if len(self.samples) < SETUP_SAMPLES:
            return None
        rig, why = fit(self.samples)
        if rig is None:
            self.__init__(why)
        return rig


class Follow:
    """Notices while he works that the Kreo, or the Mac's lid, was moved, and finds the Kreo again from his hand.

    Ten seconds of one hand give a first place, and it is worked out again each time there is twice as much to go
    by. A place loaded at the start is left alone until it stops being right. `samples`: what `rig` was just
    found from, where it was, so that it goes on getting better."""

    def __init__(self, rig, samples=()):
        self.rig = rig
        self.lost = False  # the Kreo is not where `rig` has it
        self._samples = list(samples)  # since it last moved; the last few only once the place is settled
        self._next = 2 * SETUP_SAMPLES if samples else None  # so many, and the place is worked out again
        self._fresh = self._bad = 0  # samples since the last look, and looks in a row that did not fit
        self._work = ThreadPoolExecutor(1)  # working a place out takes as long as several pictures
        self._finding = None

    @property
    def share(self):
        """How much of what it takes to find the Kreo there is."""
        return min(len(self._samples) / SETUP_SAMPLES, 1.0)

    def step(self, reading, kreo, free):
        """Whether `rig` or `lost` changed. A new place waits until nothing is held (`free`)."""
        if (sample := _sample(reading, kreo)) is not None:
            self._samples.append(sample)
            self._fresh += 1
        if self._finding is not None:
            return free and self._finding.done() and self._found(self._finding.result())
        if self._fresh < RIG_WATCH // 2 or len(self._samples) < RIG_WATCH:
            return False
        self._fresh = 0
        fits = self.rig.off(self._samples[-RIG_WATCH:]) <= RIG_SLIPPED
        self._bad = 0 if fits else self._bad + 1
        if self.lost:
            if fits:  # it was put back
                self.lost = False
                return True
            if len(self._samples) >= SETUP_SAMPLES:
                self._find()
        elif self._bad >= RIG_SLIPPED_LOOKS:
            self.lost, self._next, self._samples = True, None, self._samples[-RIG_WATCH:]
            return True
        elif self._next is None:
            self._samples = self._samples[-RIG_WATCH:]
        elif len(self._samples) >= self._next:
            self._find()
        return False

    def _find(self):
        self._finding = self._work.submit(_place, list(self._samples), self.rig, self.lost)

    def _found(self, found):
        """Takes what `_place` came to. Whether it is a better place."""
        rig, samples = found
        self._finding, looked = None, len(samples)
        self._next = 2 * looked if looked < RIG_SETTLED * SETUP_SAMPLES else None
        if rig is None:
            return False
        if self.lost:
            self._samples = self._samples[-looked:]
        self.rig, self.lost, self._bad = rig, False, 0
        return True


def _place(samples, old, lost):
    """(a Rig that fits these samples better than `old`, or None, the samples it is from). When the Kreo is lost
    and they do not all agree, the latest of them may."""
    tries = [samples, samples[-SETUP_SAMPLES:]] if lost else [samples]
    for some in tries:
        rig, _ = fit(some)
        if rig is not None and rig.off(some) < min(old.off(some), RIG_SLIPPED):
            return rig, some
    return None, samples


def _words(picture, text, at, colour=_WHITE, size=0.55):
    cv2.putText(picture, text, at, cv2.FONT_HERSHEY_SIMPLEX, size, colour, 1, cv2.LINE_AA)


def draw(view, workshop, hands, status, setup=None, cameras=()):
    """The whole picture: the model, a ring at each hand, and the words."""
    near = {name for name, hand in hands.items() if workshop.touches(hand.point, WORKSHOP_NEAR_CM)}
    picture = view.draw(workshop.matrix(), lit=1.0 if workshop.mode == "hold" else 0.4 if near else 0.0)
    width, height = view.size
    rings = []
    for name, hand in hands.items():
        at = view.place(hand.point)
        if at is None:
            continue
        x, y, scale = at
        centre, radius = (round(x), round(y)), int(np.clip(0.8 * scale, 5, 60))
        cv2.circle(picture, centre, radius, _AMBER if hand.pinched else _WHITE,
                   2 if hand.pinched or name in near else 1, cv2.LINE_AA)
        if hand.pinched:
            cv2.circle(picture, centre, max(radius // 3, 2), _AMBER, -1, cv2.LINE_AA)
            rings.append(centre)
    if len(rings) == 2 and workshop.mode == "hold":
        cv2.line(picture, *rings, _AMBER, 1, cv2.LINE_AA)
    plain = status in _PLAIN
    _words(picture, status, (28, 40), _DIM if plain else _AMBER, 0.55 if plain else 0.9)
    if setup is None:
        if not hands:  # out of the way while he works
            _words(picture, HINT, (28, height - 28), _DIM, 0.5)
        return picture
    _words(picture, setup.why, (28, height - 60), _WHITE, 0.7)
    done = min(len(setup.samples) / SETUP_SAMPLES, 1.0)
    cv2.line(picture, (28, height - 36), (width - 28, height - 36), _DIM, 1)
    cv2.line(picture, (28, height - 36), (28 + round((width - 56) * done), height - 36), _AMBER, 3)
    for i, camera in enumerate(cameras):  # both pictures, to see that the hand is in each
        if camera is not None and camera.picture is not None:
            top, left = 64, 28 if i == 0 else width - 268
            picture[top:top + 180, left:left + 240] = cv2.resize(camera.picture, (240, 180))
    return picture


def status_words(kreo, follow, hands):
    if kreo is None:
        return "One camera. Distance is rough."
    if follow is None:
        return "Setting up the Kreo"
    if follow.lost:
        return f"The Kreo moved. Finding it: {follow.share:.0%}. One hand up, reach in and out."
    if hands.space.moved:
        return "The Kreo seems to have moved. Put one hand down for a moment."
    return "Two cameras" if hands.paired else "Kreo not used for this hand"


def _row(camera, reading):
    stamp, hands, *_ = reading
    return {"camera": camera, "t": stamp, "hands": [
        {"label": hand.handedness_label, "image": [(p.x, p.y, p.z) for p in hand.image_landmarks],
         "world": [(p.x, p.y, p.z) for p in hand.world_landmarks]} for hand in hands]}


def run(mac, kreo, view, rows=None):
    """The loop, until q or Esc. `kreo` may be None. `rows` collects the readings used."""
    rig = Rig.load() if kreo is not None else None
    lenses = load_lenses()
    hands, workshop, shown = Hands(rig), Workshop(view.reach), {}
    setup = Setup() if kreo is not None and rig is None else None
    follow = Follow(rig) if rig is not None else None
    last_seen, drawn = None, time.perf_counter()
    stalled = opened = drawn
    while True:
        if mac.error is not None:
            raise RuntimeError(f"The hand model stopped: {mac.error}")
        if kreo is not None and kreo.error is not None:
            print(f"The Kreo's hand model stopped: {kreo.error}. Going on with one camera.", flush=True)
            kreo.error = None
            kreo, follow, setup = None, None, None
            hands.space.rig = None
        reading, now = mac.newest(), time.perf_counter()
        if reading is not None and reading[0] != last_seen:
            beside = kreo.near(reading[0] - KREO_LEAD_S) if kreo is not None else None
            if rows is not None:  # as they were read
                rows += [_row("mac", reading)] + ([_row("kreo", beside)] if beside is not None else [])
            if lenses is not None:
                reading = lenses["mac"].straight(reading, FOCALS["mac"])
                beside = beside and lenses["kreo"].straight(beside, FOCALS["kreo"])
            if setup is not None:
                if (rig := setup.step(reading, beside)) is not None:
                    rig.save()
                    hands, follow, setup = Hands(rig), Follow(rig, setup.samples), None
            else:
                if follow is not None and follow.step(reading, beside, workshop.mode == "idle"):
                    hands.space.place(None if follow.lost else follow.rig)  # meanwhile the Mac's camera alone
                    if not follow.lost:
                        follow.rig.save()
                shown = hands.step(reading, beside)
                workshop.hands(reading[0], min(reading[0] - (last_seen or reading[0]), 0.1), shown)
            last_seen = stalled = reading[0]
        elif now - stalled > CAMERA_STALL_S:  # no picture: the hands are taken to be gone
            if now - max(last_seen or 0.0, opened) > CAMERA_GIVE_UP_S:
                raise RuntimeError("The Mac's camera stopped sending pictures.")
            shown = hands.step((now, (), *CAMERAS["mac"][2][:2]), None)
            workshop.hands(now, 0.1, shown)
            stalled = now
        workshop.advance(now, min(now - drawn, 0.1))
        drawn = now
        cv2.imshow(WINDOW, draw(view, workshop, {} if setup else shown, status_words(kreo, follow, hands), setup,
                                (mac, kreo)))
        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), 27):
            return
        if key == ord("r"):
            workshop.reset(now)
        elif key == ord("c") and kreo is not None:
            setup, follow, shown = Setup(), None, {}
            workshop.hands(now, 0.1, {})


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", metavar="NAME", help="save the hand points to recordings/workshop/NAME.json")
    args = parser.parse_args()
    take = None
    if args.record:
        take = TAKES / f"{args.record}.json"
        if take.parent != TAKES or take.exists():
            parser.error(f"{args.record!r} is not a new, plain name")
    if not MODEL_PATH.exists():
        raise SystemExit(f"Missing model file: {MODEL_PATH}. See README.md (Setup).")
    cameras, rows = [], [] if take else None
    try:
        try:
            cameras.append(HandCamera("mac"))
        except CameraUnavailable as error:
            raise SystemExit(str(error))
        try:
            cameras.append(HandCamera("kreo"))
        except CameraUnavailable as error:
            print(f"{error} Going on with the Mac's camera alone.", flush=True)
        screen = NSScreen.mainScreen().frame().size
        view = WorkshopView((int(screen.width) // 4 * 4, int(screen.height) // 4 * 4), engine())
        cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
        cv2.setWindowProperty(WINDOW, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
        run(cameras[0], cameras[1] if len(cameras) > 1 else None, view, rows)
    finally:
        for camera in cameras:
            camera.close()
        cv2.destroyAllWindows()
        if rows:
            TAKES.mkdir(parents=True, exist_ok=True)
            rig = Rig.load()
            take.write_text(json.dumps({"size": CAMERAS["mac"][2][:2], "frames": rows, "rig": rig and {
                "turn": rig.turn.tolist(), "shift": rig.shift.tolist(), "focal": rig.focal}}), encoding="utf-8")
            print(f"Saved {take}")


if __name__ == "__main__":
    main()
