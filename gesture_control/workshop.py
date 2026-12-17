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
import math
import textwrap
import threading
import time
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from AppKit import NSScreen

from gesture_control import circuit_view, guided
from gesture_control.bench import Bench, act
from gesture_control.capture import CameraUnavailable, LatestFrame, open_camera
from gesture_control.config import (
    CAMERAS, CAMERA_GIVE_UP_S, CAMERA_STALL_S, ENGINE_GLOW, KREO_FRESH_S, KREO_LEAD_S,
    MAC_FOCAL, RIG_BETTER, RIG_LOST, RIG_SETTLED, RIG_SETUP_S, RIG_SLIPPED, RIG_SLIPPED_LOOKS, RIG_WATCH,
    SWIPE_TURN_DEG, WORKSHOP_LOWERED, WORKSHOP_NEAR_CM, WORKSHOP_NOTICE_S, WORKSHOP_PULL_CLEAR, WORKSHOP_PULL_INDEX,
    WORKSHOP_READ_S,
)
from gesture_control.circuit_shop import CircuitShop
from gesture_control.depth import layer, together
from gesture_control.gestures import pinch_ratio
from gesture_control.hand_rig import (
    PALM, Fist, Grip, HandSpace, JoinedTurn, Rig, SmoothTurn, arm_offset, between, fit, own_distance, palm, palm_points,
    palm_turn,
)
from gesture_control.head import LatestHead
from gesture_control.identity import TRACK_IDS, HandIdentities
from gesture_control.lead import Lead
from gesture_control.lens import FOCALS, load as load_lenses
from gesture_control.manipulate import Hand, in_scene
from gesture_control.perception import INDEX_TIP, MIDDLE_TIP, FaceLandmarker, HandLandmarker
from gesture_control.practice import Practice
from gesture_control.reach import Reach
from gesture_control.signals import to_ns
from gesture_control.swipe import Swipes
from gesture_control.viewpoint import Viewpoint, head_place
from gesture_control.workshop_ruby import RubyVoice
from gesture_control.workshop_sound import Mixer, Sounds, open_stream
from gesture_control.workshop_view import WorkshopView
from gesture_control.workshop_voice import Voice
from gesture_control.workshop_words import WAYS

ROOT = Path(__file__).resolve().parent.parent
MODEL_PATH = ROOT / "models" / "hand_landmarker.task"
FACE_MODEL_PATH = ROOT / "models" / "face_landmarker.task"
TAKES = ROOT / "recordings" / "workshop"
GESTURES = ROOT / "recordings" / "gestures"
WINDOW = "Workshop"
SETUP_SAMPLES = round(RIG_SETUP_S * CAMERAS["mac"][2][2])
MODELS = ROOT / "models" / "workshop"  # his own: STL, OBJ and GLB files
PROJECTS = ROOT / "projects"  # what he builds on the electronics bench
HINT = ("Pinch: hold    Both hands: resize    Beside it: spin    Swipe: a quarter turn, down: together    "
        "Thumb and middle finger, up or apart: pull it apart    "
        "Two quick pinches: reset",
        "Hold the engine with one hand: the other pulls a part out, or turns a wheel and the engine with it",
        "E: apart    U: undo    F: fine    X: exact    S: straighten    I: this part alone    Z: zoom to it    "
        "G: run it    W: what is this    "
        "O: real order    K: cut it open    B: build challenge    N: hint    M: next model",
                "H: head view    J: sound    D: new depth    C: set up the Kreo    Q: quit")
HINT_CIRCUIT = ("Pinch: take a leg, a wire's end or a part    Turn your wrist: turn it    "
                "Quick pinch on the battery: power    Thumb and middle finger, up or down: zoom",
                "Space: next    N: hint    L: learner or expert    V: inside the board    G: power    U: undo    "
                "R: clear    M: next model    Q: quit")
HINT_EXPERT = ("Pinch in the box: take a part, or open a drawer    Drop it there: put it away    "
               "Turn your wrist: turn a part or a dial    Thumb and middle finger, up or down: zoom",
               "T: slow motion    Y: rewind    P: pause    K: keep it    X: export    N: hint    L: learner    "
               "V: inside the board    G: power    U: undo    R: clear    Q: quit")
HINT_FLOOR = ("Pinch the robot, the ball or a box: move it    Turn your wrist: turn it    "
              "A box beyond the wall goes back on the pile    Thumb and middle finger, up or down: zoom",
              "T: slow motion    Y: rewind    P: pause    K: keep it    G: power    U: undo    Q: quit")
_GHOST = {"engine block", "cylinder head", "head cover", "oil pan", "flywheel", "crank pulley", "intake manifold",
          "exhaust manifold"}  # enough to line up with
KEYS = {"r": "reset", "e": "pull", "u": "undo", "f": "fine", "x": "exact", "s": "straighten", "i": "isolate",
        "z": "zoom", "g": "run", "w": "what", "o": "ordered", "k": "cut", "b": "build", "n": "hint",
        "m": "next model", "j": "sound off"}
KEYS_CIRCUIT = {" ": "next", "l": "lesson", "v": "inside", "1": "answer", "2": "answer", "3": "answer", "t": "slow",
                "y": "rewind", "p": "pause", "k": "save", "x": "export",
                "=": "zoom", "-": "zoom out"}
# A key pressed again: whether that is on -> what turns it off.
_OFF = {"ordered": (lambda bench: bench.workshop.ordered and bench.build is None, "any order"),
        "cut": (lambda bench: bench.cut is not None, "close cut"), "build": (lambda bench: bench.build, "end build"),
        "sound off": (lambda bench: not bench.sound, "sound on")}
ALOUD = ("what", "hint", "commands", "open", "next model", "build", "measure", "projects", "export",
         "open project", "programs")  # what is asked for to be answered, not only done
_REFUSALS = ("I could not", "There is no", "Nothing in", "Put a hand", "Let go", "No build", "The build is on",
             "It is ", "There is ", "Those ", "Say which", "Say what", "Nothing", "In the lesson", "They are joined")
_ONE_IS_ENOUGH = "The Kreo is not connected. This bench works the same with one camera."
_PLAIN = (
    _ONE_IS_ENOUGH,
    "Two cameras", "Two cameras, new depth", "This hand: Mac's camera only", "Setting up the Kreo",
)  # the rest ask for something
_SHORT = 60  # letters in a line
_SIDE = {"Left": "R", "Right": "L"}  # the model takes the mirrored picture for a plain one: so in 5,057 of 5,072
_WHITE, _DIM, _AMBER, _INK = (245, 240, 235), (186, 180, 174), (70, 180, 255), (34, 32, 30)


class HandCamera:
    """One camera with a hand model of its own, on its own thread, keeping its last few readings."""

    def __init__(self, choice, head=None):
        self.error = self.picture = None
        self.head = head  # a LatestHead to show the pictures to, or None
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
            if self.head is not None:
                self.head.offer(frame, stamp)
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
        if self.head is not None:
            self.head.close()


class Hands:
    """Both cameras' readings in, the workshop's hands out: where each is and whether it is pinched."""

    def __init__(self, rig=None):
        self.space = HandSpace(rig)
        self.layered = False  # distance and turn from both cameras' layers (depth.py), not crossed lines of sight
        self.paired = False  # the last picture's hands all had their distance from both cameras
        self._identities = HandIdentities()
        self._grips = {name: Grip() for name in TRACK_IDS}
        self._fists = {name: Fist() for name in TRACK_IDS}
        self._pulls = {name: Grip() for name in TRACK_IDS}  # thumb and middle finger
        self._ignored = set()  # pinches that began on a lowered hand
        self._joined = {name: JoinedTurn() for name in TRACK_IDS}
        self._turns = {name: SmoothTurn() for name in TRACK_IDS}
        self._last = {}  # track -> its last (point, turn, arm)
        self._sides = {name: Counter() for name in TRACK_IDS}  # which hand it was called, since it came up

    def step(self, reading, kreo):
        """{track: Hand} for one Mac reading beside the Kreo's of the same moment, or None."""
        now, detections, width, height = reading
        seen = {hand.track_id: hand for hand in self._identities.assign(detections, width, height, to_ns(now))}
        kreo_points = [] if kreo is None else [palm(hand.image_landmarks, *kreo[2:]) for hand in kreo[1]]
        points = {name: palm(hand.image_landmarks, width, height) for name, hand in seen.items()}
        solid = {}  # track -> its points in 3D from the layers

        def distance(name, which):
            layers = layer(seen[name], width, height, MAC_FOCAL, "mac"), layer(
                kreo[1][which], *kreo[2:], self.space.rig.focal, "kreo", self.space.rig.turn, self.space.rig.shift)
            if None in layers:
                return None
            solid[name] = together(layers).points[list(PALM)]
            return float(solid[name][:, 2].mean())

        placed = self.space.step(now, {
            name: (points[name], own_distance(hand.image_landmarks, hand.world_landmarks, width, height))
            for name, hand in seen.items()}, kreo_points,
            {name: arm_offset(hand.world_landmarks) for name, hand in seen.items()}, distance if self.layered else None)
        self.paired = bool(placed) and all(point.paired for point in placed.values())
        hands = {}
        for name, grip in self._grips.items():
            held, index, middle = grip.closed or self._fists[name].closed, None, None
            if name in placed:
                index, middle = (pinch_ratio(seen[name].image_landmarks, width, height, tip)
                                 for tip in (INDEX_TIP, MIDDLE_TIP))
            pulling = self._pulling(name, index, middle, points.get(name), now)
            closed = grip.update(1.0 if pulling and index is not None else index, now)
            closed = self._fists[name].update(seen[name].world_landmarks if name in placed else None, now) or closed
            if not closed:
                self._ignored.discard(name)
            elif not held and points[name][1] > WORKSHOP_LOWERED:
                self._ignored.add(name)
            if name in placed:
                turn = self._turn(name, seen[name], placed[name].kreo, kreo, now, width, height, solid.get(name))
                self._last[name] = (in_scene(placed[name].position),
                                    None if turn is None else self._turns[name](turn, now),
                                    in_scene(placed[name].arm))
                self._sides[name][_SIDE.get(seen[name].handedness_label, "")] += 1
            elif not closed and not pulling:  # a held hand lost for a moment stays where it was
                self._sides[name].clear()
                continue
            point, turn, arm = self._last[name]
            hands[name] = Hand(point, turn, closed and name not in self._ignored, name in placed, arm, pulling,
                               side=max(self._sides[name], key=self._sides[name].get, default=""))
        return hands

    def _pulling(self, name, index, middle, point, now):
        """Whether thumb and middle finger are together with the index finger clear of them."""
        pull = self._pulls[name]
        if middle is not None and not pull.closed and (
                self._grips[name].closed or index < WORKSHOP_PULL_INDEX or index - middle < WORKSHOP_PULL_CLEAR
                or point[1] > WORKSHOP_LOWERED):
            middle = 1.0
        return pull.update(middle, now)

    def _turn(self, name, hand, which, kreo, now, width, height, solid):
        """Which way a palm faces, or None: from both pictures where the Kreo's hand `which` is the same one."""
        mac, both = palm_turn(hand.world_landmarks), None
        if mac is None:
            return None
        if which is not None:
            both = self.space.rig.palm_turn(
                palm_points(hand.image_landmarks, width, height),
                palm_points(kreo[1][which].image_landmarks, *kreo[2:]), hand.world_landmarks, solid)
        return self._joined[name](mac, both, now)


def _samples(reading, kreo):
    """What one moment says about where the Kreo stands, for `fit`: one sample for each raised hand both see.

    The two cameras call a hand left or right alike (over 99% of 20,000 pairs), so that tells which is which."""
    samples, beside = [], [] if kreo is None else kreo[1]
    for hand in reading[1]:
        same = [other for other in beside if other.handedness_label == hand.handedness_label]
        points = palm_points(hand.image_landmarks, *reading[2:])
        if (len(same) != 1 or sum(h.handedness_label == hand.handedness_label for h in reading[1]) != 1
                or points[:, 1].mean() >= WORKSHOP_LOWERED):
            continue
        own = own_distance(hand.image_landmarks, hand.world_landmarks, *reading[2:])
        turns = palm_turn(hand.world_landmarks), palm_turn(same[0].world_landmarks)
        if own is not None and None not in turns:
            samples.append((points, own, palm_points(same[0].image_landmarks, *kreo[2:]), between(*turns)))
    return samples


class Setup:
    """Collects one open hand moved about, seen by both cameras, until the Kreo can be placed."""

    def __init__(self, why=None):
        self.why = why or "One open hand up, the other down: push, pull, side to side, and tilt it."
        self.samples = []

    def step(self, reading, kreo):
        """A Rig once there is one, else None. On a poor take it starts over and `why` says so."""
        self.samples += _samples(reading, kreo)
        if len(self.samples) < SETUP_SAMPLES:
            return None
        rig, why = fit(self.samples)
        if rig is None:
            self.__init__(why)
        return rig


class Follow:
    """Notices while he works that the Kreo, or the Mac's lid, was moved, and finds the Kreo again from his hands.

    Ten seconds of one hand, or five of both, give a first place, and it is worked out again each time there is
    twice as much to go by. A tilted lid is tried first, as it takes two seconds (`_place`). A place
    loaded at the start is left alone until it stops being right. `samples`:
    what `rig` was just found from, where it was, so that it goes on getting better."""

    def __init__(self, rig, samples=()):
        self.rig = rig
        self.lost = False  # the Kreo is too far from where `rig` has it to be of use
        self.lid = False  # `rig` is the old place with the Mac's lid tilted: good here, but not yet proven
        self.why = None  # why the last search found no place
        self._searching = False  # `rig` does not fit what is seen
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
        seen = _samples(reading, kreo)
        self._samples += seen
        self._fresh += len(seen)
        if self._finding is not None:
            return free and self._finding.done() and self._found(*self._finding.result())
        if self._fresh < RIG_WATCH // 2 or len(self._samples) < RIG_WATCH:
            return False
        self._fresh = 0
        off, was_lost = self.rig.off(self._samples[-RIG_WATCH:]), self.lost
        self._bad = self._bad + 1 if off > RIG_SLIPPED else 0
        if self._bad == 0:
            self.lost = False
            if self._searching:  # it was put back, or only misread for a while
                self._searching, self._next = False, None
            if self._next is None:
                self._samples = self._samples[-RIG_WATCH:]
            elif len(self._samples) >= self._next:
                self._find()
        elif self._bad >= RIG_SLIPPED_LOOKS:
            if not self._searching:
                self._searching, self.why = True, None
                if not self.lid:  # else all of them are from after the move
                    self._samples = self._samples[-RIG_WATCH:]
            self.lost = off > RIG_LOST
            self._find()
        return self.lost != was_lost

    def _find(self):
        self._finding = self._work.submit(_place, list(self._samples), self.rig, self._searching, self.lid)

    def _found(self, rig, samples, why, lid):
        """Takes what `_place` came to. Whether it is a better place."""
        self._finding, self.why, looked = None, why, len(samples)
        self._next = SETUP_SAMPLES if lid else 2 * looked if looked < RIG_SETTLED * SETUP_SAMPLES else None
        if rig is None:
            return False
        if self._searching and not lid:
            self._samples = self._samples[-looked:]
        self.rig, self.lid, self.lost, self._searching, self._bad = rig, lid, False, False, 0
        return True


def _place(samples, old, searching, lid):
    """(a Rig that fits these samples better than `old`, or None, the samples it is from, why there is none,
    whether it is only `old` with the lid tilted). When a camera moved and they do not all agree, the latest may.

    A tilted lid is one unknown and is had from the latest two seconds. But for so short a time it can also
    pass for a moved Kreo, so with enough samples a place of its own goes before it if it fits clearly better."""
    why = tilted = None
    if searching:
        latest = samples[-RIG_WATCH:]
        tilted = old.with_the_lid_moved(latest)
        if tilted.off(latest) >= min(RIG_SLIPPED, old.off(latest) * RIG_BETTER):
            tilted = None
    if len(samples) >= SETUP_SAMPLES:
        for some in [samples, samples[-SETUP_SAMPLES:]] if searching else [samples]:
            rig, refused = fit(some)
            why = why or refused
            clearly = RIG_BETTER if searching or lid else 1.0
            if rig is not None and rig.off(some) < (tilted or old).off(some) * clearly:
                return rig, some, None, False
    return tilted, samples, why, tilted is not None


def _words(picture, text, at, colour=_WHITE, size=0.55):
    for by, ink in ((1, _INK), (-1, _INK), (0, colour)):  # an edge round the letters, to be read on anything
        cv2.putText(picture, text, (at[0] + by, at[1] + by), cv2.FONT_HERSHEY_SIMPLEX, size, ink, 1, cv2.LINE_AA)


def draw(view, workshop, hands, status, setup=None, cameras=(), notice="", ghost=None,
         bench=None, now=0.0):
    """The whole picture: the model, a ring at each hand, and the words. `notice`: what a key just
    did. `ghost`: the Pose to bring it to, in practice. `bench`: for its cut, its build and its hint."""
    cut, build, hint = (None, None, None) if bench is None else (bench.cut, bench.build, bench.hint)
    near = {name for name, hand in hands.items() if workshop.touches(hand.point, WORKSHOP_NEAR_CM)}
    over = {name: workshop.part_at(hand.point) for name, hand in hands.items()}
    if workshop.held_parts():
        lit = dict.fromkeys(workshop.held_parts(), 1.0)
    elif workshop.mode == "hold" and len(hands) == 1:
        lit = dict.fromkeys(workshop.assembly.parts, 1.0)
    elif any(over.values()):  # what a pinch would take
        lit = {part: 0.7 for part in over.values() if part is not None}
    else:
        lit = dict.fromkeys(workshop.assembly.parts, 0.4 if near else 0.0)
    if workshop.speed:  # what burns glows
        for name, part in workshop.assembly.parts.items():
            if part.now is not None and (heat := part.now(workshop.assembly.crank)[1]):
                lit[name] = ENGINE_GLOW * heat
    if hint is not None:
        lit[hint] = ENGINE_GLOW
    electronics = isinstance(workshop, CircuitShop)
    if electronics:
        if view.parts is not workshop.drawn:  # something came out of the box, or went back
            view.load(workshop.drawn)
        lit = workshop.glow(now, hands)
        for name, (skin, _) in workshop.cables().items():
            view.reshape(name, skin)
    outlined = workshop.empty_place()
    if ghost is not None:
        outlined = {name: at for name, at in workshop.assembly.matrix(ghost).items() if name in _GHOST}
    elif hint in workshop.assembly.moved:
        outlined[hint] = workshop.assembly.place_matrix(workshop.pose, hint)
    picture = view.draw(workshop.matrices(), lit, outlined, workshop.eye,
                        workshop.alone if workshop.before_zoom else None,
                        None if cut is None else cut.plane(workshop.pose), workshop.assembly.moved.keys(),
                        circuit_view.lamps(workshop) if electronics else (),
                        workshop.colours() if electronics else ())
    if electronics:
        circuit_view.over(picture, view, workshop, hands, now)
    width, height = view.size
    rings = []
    for name, hand in hands.items():
        at = view.place(hand.point, workshop.eye)
        if at is None:
            continue
        x, y, scale = at
        centre, radius = (round(x), round(y)), int(np.clip(0.8 * scale, 5, 60))
        cv2.circle(picture, centre, radius, _INK, 4, cv2.LINE_AA)
        cv2.circle(picture, centre, radius, _AMBER if hand.pinched else _WHITE,
                   2 if hand.pinched or name in near else 1, cv2.LINE_AA)
        if hand.side:
            _words(picture, hand.side, (centre[0] - radius - 20, centre[1] + 6),
                   _AMBER if hand.pinched else _WHITE, 0.6)
        if hand.pinched or hand.pulling:
            cv2.circle(picture, centre, max(radius // 3, 2), _AMBER, -1, cv2.LINE_AA)
            rings.append(centre)
        if hand.pinched and workshop.mode == "hold" and workshop.exact:
            _words(picture, f"{workshop.stepped:+.0f} degrees", (centre[0] + radius + 12, centre[1] + 36), _AMBER, 0.9)
        part = workshop.part_of(name) if hand.pinched else over[name]
        if part is not None:
            says = workshop.says(part, hand.pinched)
            _words(picture, says, (centre[0] + radius + 12, centre[1] + 6), _AMBER if hand.pinched else _WHITE, 0.7)
    if len(rings) == 2 and workshop.mode in ("hold", "pull", "zoom") and workshop.second is None:
        cv2.line(picture, *rings, _AMBER, 1, cv2.LINE_AA)
    if electronics and workshop.lesson is not None and notice.startswith(workshop.lesson.step.title):
        notice = ""  # it is on the card
    caption = electronics and notice
    if electronics:  # the lesson, or the instruments, have the top
        for line, text in enumerate(reversed(textwrap.wrap(notice, 2 * _SHORT))):
            wide = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.75, 1)[0][0]
            _words(picture, text, ((width - wide) // 2, height - 64 - 32 * line), _WHITE, 0.75)
        notice = ""
    said, _, more = notice.partition(": ") if len(notice) > _SHORT else (notice, "", "")
    _words(picture, said, (28, 84), _AMBER, 1.0)
    for line, text in enumerate(textwrap.wrap(more, _SHORT)):
        _words(picture, text, (28, 120 + 30 * line), _WHITE, 0.7)
    if workshop.speed:
        _words(picture, f"{abs(workshop.speed) / 6:.0f} turns a minute", (width - 260, 40), _DIM, 0.6)
    if build is not None:
        _words(picture, build.clock(now), (width - 200, 90), _AMBER, 1.3)
        _words(picture, f"{len(workshop.assembly.moved)} to go", (width - 200, 124), _WHITE, 0.7)
    plain = status in _PLAIN
    if not (electronics and plain):
        _words(picture, status, (28, 40), _DIM if plain else _AMBER, 0.55 if plain else 0.9)
    if setup is None:
        if not hands and not caption:  # out of the way while he works
            hint = (HINT if not electronics else HINT_FLOOR if workshop.on_floor else
                    HINT_EXPERT if workshop.lesson is None else HINT_CIRCUIT)
            for line, text in enumerate(reversed(hint)):
                _words(picture, text, (28, height - 28 - 24 * line), _DIM, 0.5)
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


def status_words(kreo, follow, hands, on_table=False):
    if kreo is None:
        return _ONE_IS_ENOUGH if on_table else "The Kreo is not connected. One camera: distance is rough."
    if follow is None:
        return "Setting up the Kreo"
    if follow.lost:
        if follow.why is not None:
            return f"A camera moved. {follow.why}"
        return f"A camera moved. Finding it: {follow.share:.0%}. Keep your hands where both cameras see them."
    if hands.space.moved:
        return "A camera seems to have moved. Show both cameras one hand."
    if hands.paired and hands.layered:
        return "Two cameras, new depth"
    return "Two cameras" if hands.paired else "This hand: Mac's camera only"


def _row(camera, reading):
    stamp, hands, *_ = reading
    return {"camera": camera, "t": stamp, "hands": [
        {"label": hand.handedness_label, "image": [(p.x, p.y, p.z) for p in hand.image_landmarks],
         "world": [(p.x, p.y, p.z) for p in hand.world_landmarks]} for hand in hands]}


def run(mac, kreo, view, rows=None, practice=None, voice=None, script=None, bench=None, sounds=None):
    """The loop, until q or Esc, or Ruby closes it. `kreo` may be None. `rows` collects the readings used.
    `practice`: a Practice. `voice`: a Voice or a RubyVoice. `bench`: what is worked on. `sounds`: its Sounds.
    `script`: says what to ask for and when (guided.asked); the hands then move nothing."""
    rig = Rig.load() if kreo is not None else None
    lenses = load_lenses()
    bench = bench or Bench()
    hands, workshop, shown, models = Hands(rig), bench.workshop, {}, tuple(bench.models())
    setup = Setup() if kreo is not None and rig is None else None
    follow = Follow(rig) if rig is not None else None
    workshop.solid = practice is not None
    swipes, lead, reach = Swipes(), Lead(), Reach()
    viewpoint, layered, notice = Viewpoint(), False, ("", -math.inf)
    if isinstance(workshop, CircuitShop):
        viewpoint.on = False  # a table to work on lies still
        if kreo is None:
            notice = _ONE_IS_ENOUGH, time.perf_counter()
    last_seen, place, drawn = None, None, time.perf_counter()
    stalled = opened = drawn

    def say(text, aloud=False):
        nonlocal notice
        notice = text, now
        if aloud and voice is not None:
            voice.say(text)

    asking = began = None  # the script's (label, words, seconds left), and when it began
    if bench.parts is not view.parts:
        view.load(bench.parts)
    while True:
        if mac.error is not None:
            raise RuntimeError(f"The hand model stopped: {mac.error}")
        if kreo is not None and kreo.error is not None:
            print(f"The Kreo's hand model stopped: {kreo.error}. Going on with one camera.", flush=True)
            kreo.error = None
            kreo, follow, setup = None, None, None
            hands.space.rig = None
        reading, now = mac.newest(), time.perf_counter()
        if mac.head is not None:
            head, _ = mac.head.latest()
            if head is not None:
                place = head_place(head, *CAMERAS["mac"][2][:2])
                viewpoint.see(place, head.source_timestamp_ns / 1e9)
        workshop.eye = viewpoint.eye(now)
        if reading is not None and reading[0] != last_seen:
            beside = kreo.near(reading[0] - KREO_LEAD_S) if kreo is not None else None
            if rows is not None:  # as they were read
                head_at = None if place is None else place.tolist()
                rows.append({**_row("mac", reading), "layered": layered, "head": head_at, "view": viewpoint.on,
                             **({} if asking is None else {"asked": asking[0]})})
                rows += [_row("kreo", beside)] if beside is not None else []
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
                        if follow.lid:  # the head is elsewhere in the picture, though he did not move
                            viewpoint.centre()
                hands.layered = layered
                shown = hands.step(reading, beside)
                lead.see(reading[0], shown)
                if script is None:
                    if (said := bench.step(now, shown)) is not None:
                        say(*said)
                    free = workshop.mode == "idle" and not any(hand.pinched or hand.pulling for hand in shown.values())
                    free = free and not (bench.cut is not None and bench.cut.following)  # the hand is the blade
                    free = free and not isinstance(workshop, CircuitShop)  # there a quick hand is on its way somewhere
                    way = swipes.step(*reading, free)
                    if way == "down" and practice is None and workshop.assembly.apart > 0:
                        act(workshop, "together", now, shown)
                        notice = "Together", now
                    elif way in WAYS and practice is None:
                        notice = act(workshop, "turn", now, shown, (WAYS[way], SWIPE_TURN_DEG, way)), now
            last_seen = stalled = reading[0]
        elif now - stalled > CAMERA_STALL_S:  # no picture: the hands are taken to be gone
            if now - max(last_seen or 0.0, opened) > CAMERA_GIVE_UP_S:
                raise RuntimeError("The Mac's camera stopped sending pictures.")
            shown = hands.step((now, (), *CAMERAS["mac"][2][:2]), None)
            lead.see(now, shown)
            stalled = now
        if setup is None and script is None:
            shown = lead.at(now)
            if isinstance(workshop, CircuitShop):
                shown = reach.step(now, shown)
            workshop.hands(now, min(now - drawn, 0.1), shown)
        workshop.advance(now, min(now - drawn, 0.1))
        drawn = now
        if script is not None and setup is None:
            began = began or now
            asking = script(now - began)
            if asking is None:
                return
            notice = f"{asking[1]}    {asking[2]:.0f}", now
        if practice is not None and setup is None:
            if practice.step(now, workshop.mode, workshop.pose, workshop.settled):
                workshop.reset(now)
            layered, notice = practice.layered, (practice.words(workshop.pose), now)
        if voice is not None:
            voice.tell(tuple(bench.names), models, len(shown), now - stalled < CAMERA_STALL_S,
                       lambda: (bench.told(shown), bench.own_models()))
            while (said := voice.next()) is not None:
                texts, aloud, refused = [], False, []
                for command, what in said:
                    text = bench.do(command, now, shown, what)
                    texts.append(text or command.capitalize())
                    aloud = aloud or command in ALOUD
                    if text is not None and (text.startswith(_REFUSALS) or command in ("hint", "what", "commands")):
                        refused.append(text)
                say(". ".join(texts))
                voice.answered(". ".join(refused) or notice[0], aloud or bool(refused), bool(refused))
            if voice.closing:
                return
        if sounds is not None:
            sounds.step(bench)
        if bench.workshop is not workshop:  # another model
            workshop = bench.workshop
            view.load(bench.parts)
            viewpoint.on = not isinstance(workshop, CircuitShop)
        read = now - notice[1] > WORKSHOP_NOTICE_S + len(notice[0]) * WORKSHOP_READ_S
        status = status_words(kreo, follow, hands, isinstance(workshop, CircuitShop))
        picture = draw(view, workshop, {} if setup else shown, status, setup,
                       (mac, kreo), "" if read else notice[0], None if practice is None else practice.goal, bench, now)
        if bench.picture_to is not None:
            cv2.imwrite(str(bench.picture_to), draw(view, workshop, {}, _PLAIN[0], bench=bench, now=now))
            bench.picture_to = None
        cv2.imshow(WINDOW, picture)
        key = cv2.waitKey(1) & 0xFF
        if ord("A") <= key <= ord("Z"):  # caps lock
            key += 32
        if key in (ord("q"), 27):
            return
        command, what = KEYS.get(chr(key)), None
        if isinstance(workshop, CircuitShop) and chr(key) in KEYS_CIRCUIT:
            command = KEYS_CIRCUIT[chr(key)]
            what = chr(key) if command == "answer" else None
            if command == "lesson" and workshop.lesson is not None:
                command = "expert"
            elif command == "pause" and workshop.pace == 0.0:
                command = "normal speed"
        if practice is not None and (command is not None or key in (ord("d"), ord("c"))):
            continue  # every round is to be done by hand, in the same way
        if command is not None:
            if command in ("isolate", "zoom") and (workshop.alone is not None or workshop.hidden):
                command = "everything"
            elif command == "run" and (workshop.rpm or isinstance(workshop, CircuitShop) and workshop.state.on):
                command = "stop"
            elif command in ("fine", "exact") and getattr(workshop, command):
                command = "free"
            elif command in _OFF and _OFF[command][0](bench):
                command = _OFF[command][1]
            if said := bench.do(command, now, shown, what):
                say(said)
        elif key == ord("n") and practice is not None:
            practice.skip(now, workshop.pose)
            workshop.reset(now)
        elif key == ord("d"):
            layered = not layered
            notice = ("New depth on" if layered else "New depth off") + (
                "" if hands.paired or not layered else ", once both cameras see the hand"), now
        elif key == ord("h"):
            viewpoint.on = not viewpoint.on
            viewpoint.centre()
            notice = "Head view on: this is the middle" if viewpoint.on else "Head view off", now
            if mac.head is None or mac.head.error is not None:
                notice = "No head view: the face model is not running", now
        elif key == ord("c") and kreo is not None:
            setup, follow, shown, lead = Setup(), None, {}, Lead()
            workshop.hands(now, 0.1, {})


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", metavar="NAME", help="save the hand points to recordings/workshop/NAME.json")
    what = parser.add_mutually_exclusive_group()
    what.add_argument("--practice", action="store_true", help="bring the engine onto a ghost of it, 12 times, measured")
    what.add_argument("--grab", metavar="NAME", help="a guided take of about 3 minutes, to teach it a natural grab")
    what.add_argument("--teach", metavar="GESTURE", help="record a gesture of your own, 15 times (about 90 seconds)")
    what.add_argument("--ordinary", action="store_true", help="record what hands do when no gesture is meant")
    parser.add_argument("--model", metavar="NAME", default="engine",
                        help="what to open: \"engine\", \"jet engine\", \"drone\", \"electronics bench\", "
                             "or one of yours in models/workshop")
    parser.add_argument("--ruby-session", type=Path, help=argparse.SUPPRESS)  # Ruby opened it, and hears and speaks
    parser.add_argument("--voice", action="store_true", help="also listen for words such as \"isolate this\"")
    args = parser.parse_args()
    script = (guided.GRAB if args.grab else guided.ORDINARY if args.ordinary
              else guided.gesture(args.teach) if args.teach else None)
    if args.record and script:
        parser.error("this one records already")
    if args.voice and (args.practice or script):
        parser.error("--voice is for working, not for --practice or a guided take")
    bench = Bench(MODELS, TAKES / "builds.jsonl", PROJECTS)
    if args.model != "engine":
        if args.practice or script:
            parser.error("--model is for working: practice and the guided takes have the engine")
        if args.model not in bench.models():
            parser.error(f"there is no model {args.model!r}. There are: {', '.join(bench.models())}")
        print(bench.open(args.model), flush=True)
    take, name = None, args.record or args.grab or args.teach or (args.ordinary and time.strftime("ordinary-%d-%H%M"))
    if name:
        folder = GESTURES if args.teach or args.ordinary else TAKES
        take = folder / f"{name}.json"
        if take.parent != folder or take.exists():
            parser.error(f"{name!r} is not a new, plain name")
    practice = Practice(int(time.time())) if args.practice else None
    if not MODEL_PATH.exists():
        raise SystemExit(f"Missing model file: {MODEL_PATH}. See README.md (Setup).")
    cameras, voice, rows = [], None, [] if take else None
    mixer, speaker = Mixer(), None
    try:
        try:
            head = LatestHead(FaceLandmarker(FACE_MODEL_PATH)) if FACE_MODEL_PATH.exists() else None
            cameras.append(HandCamera("mac", head))
        except CameraUnavailable as error:
            raise SystemExit(str(error))
        try:
            cameras.append(HandCamera("kreo"))
        except CameraUnavailable as error:
            print(f"{error} Going on with the Mac's camera alone.", flush=True)
        if args.ruby_session:
            voice = RubyVoice(args.ruby_session)
        elif args.voice:
            try:
                voice = Voice()
            except OSError as error:
                print(f"No voice: {error}. Going on without it.", flush=True)
        screen = NSScreen.mainScreen().frame().size
        view = WorkshopView((int(screen.width) // 4 * 4, int(screen.height) // 4 * 4), bench.parts)
        speaker = None if practice or script else open_stream(mixer)
        cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
        cv2.setWindowProperty(WINDOW, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
        run(cameras[0], cameras[1] if len(cameras) > 1 else None, view, rows, practice, voice,
            None if script is None else lambda seconds: guided.asked(script, seconds), bench,
            None if speaker is None else Sounds(mixer))
    finally:
        if speaker is not None:
            speaker.close()
        if voice is not None:
            voice.close()
        for camera in cameras:
            camera.close()
        cv2.destroyAllWindows()
        if rows:
            take.parent.mkdir(parents=True, exist_ok=True)
            rig = Rig.load()
            take.write_text(json.dumps({"size": CAMERAS["mac"][2][:2], "frames": rows, "rig": rig and {
                "turn": rig.turn.tolist(), "shift": rig.shift.tolist(), "focal": rig.focal}}), encoding="utf-8")
            print(f"Saved {take}")
            if args.teach:
                print("Asked {} times. A hand was seen in {}, by both cameras in {}.".format(*guided.seen(rows)))
        if practice is not None and practice.done:
            TAKES.mkdir(parents=True, exist_ok=True)
            with open(TAKES / "practice.jsonl", "a", encoding="utf-8") as log:
                log.write(json.dumps({"when": time.strftime("%Y-%m-%d %H:%M"), "rounds": practice.rows()}) + "\n")
            print(*practice.summary(), sep="\n")


if __name__ == "__main__":
    main()
