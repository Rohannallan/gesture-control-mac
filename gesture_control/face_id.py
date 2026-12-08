"""Who is in front of the camera, by face (medical M1).

Local only. A faceprint is 128 numbers from OpenCV's SFace model (Apache 2.0), found with the
YuNet detector (MIT); no image is kept. Faceprints live in the macOS login Keychain, only for
people who asked Ruby to remember them, and are deleted when they ask. Recognition says whose
measurements and incidents these are. It is not security: it unlocks and authorises nothing.

The two models are loaded for each check and released after it (about 30 ms on an M5), so they
hold no memory between checks; a wake look, which checks every picture for a few seconds, loads
them once for the look (Faceprints). Checks run on their own thread, never in the cursor path. Once
someone is named, the face tracker that already runs keeps the name while their face stays in
view; a check confirms it now and then.
"""

import base64
import json
import re
import subprocess
import threading
import time
from dataclasses import dataclass, replace

import cv2
import numpy as np

from gesture_control.config import (
    ENROL_INTERVAL_S, ENROL_LOOKS, ENROL_PRINTS, ENROL_TIMEOUT_S, FACE_MATCH_COSINE, IDENTITY_ASK_TRIES, IDENTITY_CONFIRM,
    DEFAULT_CAMERA, IDENTITY_INTERVAL_S, IDENTITY_LOST_S, IDENTITY_RECHECK_S, WAKE_LOOK_S,
)
from gesture_control.capture import CameraUnavailable, open_camera

KEYCHAIN_SERVICE = "GestureLayer Faces"
_INDEX = "_index"  # the Keychain account that lists the enrolled names
PERSON_ID = "person_0"  # M1 follows one person: the main face in view
_NAME = re.compile(r"[A-Za-z][A-Za-z ]{0,31}")


@dataclass(frozen=True)
class Person:
    """The person in view, as far as Ruby can tell. Never a guess.

    state: no_face (nobody in view), checking (a face, not yet decided), named (an enrolled
    person, confirmed), unknown (a face that matches nobody enrolled), uncertain (a face is
    tracked but no clear face could be read), body_only (a body in view, no face: nobody is
    named from a body).
    score: the last check's cosine similarity to the best enrolled faceprint; None without one.
    """

    person_id: str
    state: str
    name: str | None = None
    score: float | None = None
    by_body: bool = False  # named, with the face hidden: kept by following the body (continuity.py)
    posture: str | None = None  # body_only: the posture seen (posture.py), when one could be named
    by_camera: str | None = None  # named through another camera's face check: linked (linked_person)
    by_voice: bool = False  # named by the voice Ruby just heard, with one person in view (heard_person)

    @property
    def enrolled(self):
        return self.state == "named"


NOBODY = Person(PERSON_ID, "no_face")

# A camera whose own check sees these may take the other camera's name for its body: no face, or a
# face not yet decided. Never "unknown" (someone else's face) or a name of its own.
_LINKABLE = ("no_face", "body_only", "checking", "uncertain")


def linked_person(own, other, other_camera, one_each):
    """`own` camera's Person, or the other camera's name for its body (owner, 8 December 2026).

    `one_each`: each camera's newest people count is exactly one, so both see the same person.
    The name is linked only then, and only when the other camera's own face check named someone
    and this one has no face of its own to name. A second person in either view drops the link.
    """
    if not one_each or other is None or other.state != "named" or other.by_camera or other.by_voice \
            or own.state not in _LINKABLE:
        return own
    return Person(own.person_id, "named", other.name, by_camera=other_camera, posture=own.posture)


def heard_person(own, voice_name, one_each):
    """`own`, or the name of the voice Ruby just heard (owner, 8 December 2026: voice "use it now").

    `one_each`: every open camera's newest people count is exactly one. Named by voice only then,
    and only when this camera has no face of its own to name. A face always wins over a voice.
    """
    if not one_each or voice_name is None or own.state not in _LINKABLE:
        return own
    return Person(own.person_id, "named", voice_name, by_voice=True, posture=own.posture)


# OpenCV 5's DNN engine warns, for every model it loads, that it ignores the processor target it
# was given (owner, 8 December 2026: "what are these warnings?"). Errors are still printed.
cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)


class Faceprints:
    """faceprint() with both models loaded once, for one look's pictures, on one thread."""

    def __init__(self, detector_path, recognizer_path):
        self._paths = (str(detector_path), str(recognizer_path))
        self._detector = self._recognizer = None

    def __call__(self, frame, *_paths):
        height, width = frame.shape[:2]
        if self._detector is None:
            self._detector = cv2.FaceDetectorYN.create(self._paths[0], "", (width, height))
        self._detector.setInputSize((width, height))
        _, faces = self._detector.detect(frame)
        if faces is None or len(faces) == 0:
            return None, 0
        largest = max(faces, key=lambda face: face[2] * face[3])
        if self._recognizer is None:
            self._recognizer = cv2.FaceRecognizerSF.create(self._paths[1], "")
        feature = self._recognizer.feature(self._recognizer.alignCrop(frame, largest))
        return np.asarray(feature, np.float32).reshape(-1), len(faces)


def faceprint(frame, detector_path, recognizer_path):
    """(faceprint of the largest face, how many faces). (None, 0) with no face."""
    height, width = frame.shape[:2]
    detector = cv2.FaceDetectorYN.create(str(detector_path), "", (width, height))
    _, faces = detector.detect(frame)
    if faces is None or len(faces) == 0:
        return None, 0
    largest = max(faces, key=lambda face: face[2] * face[3])
    recognizer = cv2.FaceRecognizerSF.create(str(recognizer_path), "")
    feature = recognizer.feature(recognizer.alignCrop(frame, largest))
    return np.asarray(feature, np.float32).reshape(-1), len(faces)


def best_match(print_, enrolled):
    """(name, cosine) of the closest enrolled person, or (None, None) when nobody is enrolled."""
    best_name, best_score = None, None
    probe = print_ / np.linalg.norm(print_)
    for name, prints in enrolled.items():
        stored = prints / np.linalg.norm(prints, axis=1, keepdims=True)
        score = float(np.max(stored @ probe))
        if best_score is None or score > best_score:
            best_name, best_score = name, score
    return best_name, best_score


def _matched(print_, enrolled):
    """(name, score) for IdentityTracker.checked: "" when the face matches nobody enrolled."""
    name, score = best_match(print_, enrolled)
    return (name if score is not None and score >= FACE_MATCH_COSINE else ""), score


def identify(frames, enrolled, read):
    """Who is in view, from (time, frame) pairs, checked back to back.

    `read(frame)` gives (faceprint, faces), as faceprint does. A name needs IDENTITY_CONFIRM
    agreeing checks, as everywhere. "Unknown" is the answer only when the frames run out without
    one: on 5 December 2026 the owner's scores straddled FACE_MATCH_COSINE (0.29 to 0.51) while
    the exposure settled, and two misses in a row called him unknown in one look of three; waiting
    named him in all three, within 0.6 s. Otherwise the answer is what is known: no_face, checking,
    unknown or uncertain, never a guess.
    """
    tracker = IdentityTracker()
    for now, frame in frames:
        if _check(tracker, now, frame, enrolled, read):
            return tracker.person
    return tracker.person


def _check(tracker, now, frame, enrolled, read):
    """One check of `frame` for identify and OneLook. True once a name is confirmed."""
    print_, faces = read(frame)
    tracker.face(now, faces > 0)
    if tracker.person.state == "no_face":
        return False
    tracker.started(now)
    tracker.checked(*(_matched(print_, enrolled) if print_ is not None else (None, None)))
    return tracker.person.state == "named"


def look(enrolled, detector_path, recognizer_path, timeout=WAKE_LOOK_S, body=None, camera=DEFAULT_CAMERA,
         read=None):
    """Open the camera, see who is there, and close it again. At most `timeout` once it is open.

    `body(frame)`, when given, reads the last frame for a body if no face was seen: it returns
    (True, posture or None) for a body in view, (False, None) for none. Then the answer is
    body_only: someone is there, and nobody is named from it.
    `camera` is which of CAMERAS to look through. Raises CameraUnavailable when it cannot be opened.
    """
    read = read or Faceprints(detector_path, recognizer_path)  # `read`: a stand-in, as OneLook passes its own
    cap = open_camera(camera)
    last = []
    try:
        opened = time.monotonic()

        def frames():
            while (now := time.monotonic()) - opened < timeout:
                ok, frame = cap.read()
                if ok:
                    last[:] = [frame]
                    yield now, frame

        person = identify(frames(), enrolled, lambda frame: read(frame, detector_path, recognizer_path))
    finally:
        cap.release()
    if person.state == "no_face" and body is not None and last:
        seen, posture = body(last[0])
        if seen:
            return Person(PERSON_ID, "body_only", posture=posture)
    return person


class OneLook:
    """One look through one camera, for "who do you see through the webcam?", beside the loop.

    Either the camera loop offers the frames of a camera already open, or, given `camera`, the
    look opens that closed camera itself and closes it again, as the wake look does. Each look has
    its own tracker: one camera's checks never count towards another's (AGENTS.md, two cameras).
    `person` is None until the look is done; `error` is the CameraUnavailable that stopped it.
    """

    def __init__(self, enrolled, read, timeout=WAKE_LOOK_S, *, camera=None, inline=False):
        self.person = None
        self.error = None
        self._enrolled, self._read, self._timeout, self._inline = enrolled, read, timeout, inline
        self._tracker = IdentityTracker()
        self._until = None
        self._cond = threading.Condition()
        self._job = None
        if camera is not None:
            if inline:
                self._open(camera)
            else:
                threading.Thread(target=self._open, args=(camera,), name="one-look", daemon=True).start()
        elif not inline:
            threading.Thread(target=self._loop, name="one-look", daemon=True).start()

    @property
    def done(self):
        return self.person is not None

    def offer(self, frame, now):
        """A frame of the open camera, at session time `now`. Copied only when the last is checked."""
        with self._cond:
            if self.person is not None:
                return
            if self._until is None:
                self._until = now + self._timeout
            if now >= self._until:
                self.person = self._tracker.person  # time is up: what is known, never a guess
                self._cond.notify()
                return
            if self._inline:
                if _check(self._tracker, now, frame, self._enrolled, self._read):
                    self.person = self._tracker.person
            elif self._job is None:
                self._job = (now, frame.copy())
                self._cond.notify()

    def _loop(self):
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._job is not None or self.person is not None)
                if self.person is not None:
                    return
                (now, frame), self._job = self._job, None
            named = _check(self._tracker, now, frame, self._enrolled, self._read)
            with self._cond:
                if named and self.person is None:
                    self.person = self._tracker.person

    def _open(self, camera):
        try:
            person = look(self._enrolled, None, None, self._timeout, camera=camera,
                          read=lambda frame, *models: self._read(frame))
        except CameraUnavailable as error:
            self.error = error
            person = NOBODY
        with self._cond:
            self.person = person


class IdentityTracker:
    """Who is in view, from face continuity and checks. One owner: LatestIdentity's lock."""

    def __init__(self):
        self.person = NOBODY
        self._seen_at = None
        self._last_check = None
        self._streak = (None, 0)
        self._asked = False  # "who do you see": check now, back to back, until it settles
        self._unclear = 0
        self._answer = None

    def ask(self):
        """Answer from a fresh look, not the remembered name."""
        self._asked, self._unclear, self._answer = True, 0, None
        self._last_check = None

    def take_answer(self):
        """The person once a check after `ask` has settled, else None. Nobody in view settles at once."""
        if self._asked and self.person.state == "no_face":
            self._asked = False
            return self.person
        answer, self._answer = self._answer, None
        return answer

    def _settle(self):
        if self._asked:
            self._asked, self._answer = False, self.person

    def face(self, now, visible, body_holds=False):
        """Face continuity from the face tracker. A name is let go after IDENTITY_LOST_S unseen,
        unless `body_holds`: the body seen with the face is still in view (continuity.py)."""
        if visible:
            self._seen_at = now
            if self.person.state == "no_face":
                self.person = Person(PERSON_ID, "checking")
                self._last_check, self._streak = None, (None, 0)
            elif self.person.by_body:
                self.person = replace(self.person, by_body=False)
        elif self.person.state != "no_face" and (self._seen_at is None or now - self._seen_at >= IDENTITY_LOST_S):
            if self.person.state == "named" and body_holds:
                if not self.person.by_body:
                    self.person = replace(self.person, by_body=True)
            else:
                self.forget()

    def forget(self):
        self.person = NOBODY
        self._last_check, self._streak = None, (None, 0)

    def due(self, now):
        if self.person.state == "no_face":
            return False
        if self._last_check is None or self._asked:
            return True
        settled = self.person.state == "named" and self._streak[0] == self.person.name
        return now - self._last_check >= (IDENTITY_RECHECK_S if settled else IDENTITY_INTERVAL_S)

    def started(self, now):
        self._last_check = now

    def checked(self, name, score):
        """name: the enrolled name matched, "" for a face that matches nobody, None for no clear face."""
        if self.person.state == "no_face":
            return
        if name is None:
            if self.person.state != "named":
                self.person = Person(PERSON_ID, "uncertain")
            self._unclear += 1
            if self._unclear >= IDENTITY_ASK_TRIES:
                self._settle()
            return
        previous, count = self._streak
        self._streak = (name, count + 1 if previous == name else 1)
        if self.person.state == "named" and name == self.person.name:
            self.person = replace(self.person, score=score)
            self._settle()
        elif self.person.state == "named":
            # Someone else, or nobody enrolled: the name no longer holds, and is never kept as a
            # guess. Checking goes on every IDENTITY_INTERVAL_S until a name is confirmed again.
            self.person = Person(PERSON_ID, "checking")
        elif self._streak[1] >= IDENTITY_CONFIRM:
            self.person = (Person(PERSON_ID, "named", name, score) if name
                           else Person(PERSON_ID, "unknown", score=score))
            self._settle()


@dataclass
class _Enrolment:
    name: str
    started: float
    prints: list
    last: float | None = None


class LatestIdentity:
    """Face identity beside the camera loop. `offer` and `person` never wait for a check."""

    def __init__(self, store, detector_path, recognizer_path, *, read=faceprint, inline=False, on_learnt=None):
        self.error = None
        self._on_learnt = on_learnt  # called with a name once a look of it is saved
        self._store = store
        self._paths = (detector_path, recognizer_path)
        self._read = read
        self._inline = inline
        self._enrolled = store.load()
        self._tracker = IdentityTracker()
        self._enrolment = None
        self._events = []
        self._cond = threading.Condition()
        self._job = None
        self._running = True
        self._thread = None
        if not inline:
            self._thread = threading.Thread(target=self._loop, name="face-identity", daemon=True)
            self._thread.start()

    def offer(self, frame, now, face_visible, body_holds=False):
        """Hand over a frame at session time `now`. Copies it only when a check is due.

        `body_holds`: the body seen with the face is still in view, so a confirmed name is kept
        while the face is hidden.
        """
        with self._cond:
            if self.error is not None:
                return
            self._tracker.face(now, face_visible, body_holds)
            enrolment = self._enrolment
            if enrolment is not None:
                if now - enrolment.started >= ENROL_TIMEOUT_S:
                    self._enrolment = None
                    self._events.append("I couldn't see one face clearly enough. "
                                        "Say remember my face to try again.")
                    return
                due = enrolment.last is None or now - enrolment.last >= ENROL_INTERVAL_S
            else:
                due = self._tracker.due(now)
            if not due or self._job is not None:
                return
            if enrolment is not None:
                enrolment.last = now
            else:
                self._tracker.started(now)
            self._job = (frame.copy(), now, self._tracker)
            self._cond.notify()
        if self._inline:
            self._work()

    def person(self):
        with self._cond:
            return self._tracker.person

    def ask(self):
        with self._cond:
            self._tracker.ask()

    def take_answer(self):
        with self._cond:
            return self._tracker.take_answer()

    def restart(self):
        """Another camera's pictures from now on: nobody is named until a face is checked on it. A
        check still running on the last camera's picture finishes on the tracker it was made for."""
        with self._cond:
            asked = self._tracker._asked
            self._tracker = IdentityTracker()
            if asked:
                self._tracker.ask()

    def enrol(self, name, now):
        """Start remembering `name`. False if a name is not usable or one is already being learned."""
        if not _NAME.fullmatch(name or ""):
            return False
        with self._cond:
            if self._enrolment is not None:
                return False
            self._enrolment = _Enrolment(name, now, [])
            return True

    def one_look(self, camera=None):
        """A OneLook with these faceprints and this face model: offered frames, or `camera` opened."""
        with self._cond:
            enrolled = dict(self._enrolled)
        return OneLook(enrolled, lambda frame: self._read(frame, *self._paths), camera=camera, inline=self._inline)

    def names(self):
        """Everyone enrolled."""
        with self._cond:
            return tuple(self._enrolled)

    def knows(self, name):
        """Whether this name is already enrolled: remembering it again adds a look."""
        with self._cond:
            return name in self._enrolled

    def forget(self, name):
        """Delete this person's faceprints. False if they were not enrolled."""
        with self._cond:
            if name not in self._enrolled:
                return False
            del self._enrolled[name]
            if self._tracker.person.name == name:
                self._tracker.forget()
        self._store.forget(name)
        return True

    def take_events(self):
        """What Ruby should say about enrolment since the last call."""
        with self._cond:
            events, self._events = self._events, []
            return events

    def close(self):
        with self._cond:
            self._running = False
            self._cond.notify()
        if self._thread is not None:
            self._thread.join()

    def _loop(self):
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._job is not None or not self._running)
                if not self._running:
                    return
            self._work()

    def _work(self):
        with self._cond:
            if self._job is None:
                return
            frame, _now, tracker = self._job
        try:
            print_, faces = self._read(frame, *self._paths)
        except (cv2.error, OSError) as error:  # a face-model failure ends identity, not the session
            with self._cond:
                self.error = error
                self._job = None
            return
        finished = None
        with self._cond:
            self._job = None
            enrolment = self._enrolment
            if enrolment is not None:
                # One face only, and not someone else's: "register Nani" said by Rohan in front of
                # the camera must not teach Nani's name his face.
                if faces == 1 and _matched(print_, {name: prints for name, prints in self._enrolled.items()
                                                    if name != enrolment.name})[0] == "":
                    enrolment.prints.append(print_)
                if len(enrolment.prints) >= ENROL_PRINTS:
                    self._enrolment = None
                    finished = (enrolment.name, np.stack(enrolment.prints))
            elif print_ is None:
                tracker.checked(None, None)
            else:
                tracker.checked(*_matched(print_, self._enrolled))
        if finished is not None:
            name, prints = finished
            try:
                self._store.add(name, prints)
            except OSError:
                with self._cond:
                    self._events.append("I couldn't save your face. Nothing was kept.")
                return
            with self._cond:
                before = self._enrolled.get(name)
                if before is None:
                    self._enrolled[name] = prints
                    self._events.append(f"I'll remember you, {name}.")
                else:  # the store keeps the newest ENROL_LOOKS looks; so does memory
                    self._enrolled[name] = np.concatenate((before, prints))[-ENROL_LOOKS * ENROL_PRINTS:]
                    looks = len(self._enrolled[name]) // ENROL_PRINTS
                    self._events.append(f"I've added another look of you, {name}. I know {looks} looks of you now.")
                self._tracker.forget()  # check again at once, against the new faceprints
            if self._on_learnt is not None:
                self._on_learnt(name)


def encode_prints(prints):
    """Faceprints as Keychain text: float16, base64. About 2.7 KB for eight."""
    return base64.b64encode(np.asarray(prints, np.float16).tobytes()).decode("ascii")


def decode_prints(text, width=128):
    return np.frombuffer(base64.b64decode(text), np.float16).astype(np.float32).reshape(-1, width)


class KeychainFaces:
    """Faceprints in the login Keychain: one item per look, and an index of each person's looks.

    A look is the faceprints of one "remember" (about 2.7 KB): `security -i` takes no more than
    that in one item. The first look of a person is the item named after them; later looks are
    "Name#2", "Name#3"... The index maps each name to its items, oldest first. An index written
    before looks existed is a plain list of names, each with one look.

    Values go to `security` on its standard input, never its command line, so they do not
    appear in the process list.
    """

    def __init__(self, service=KEYCHAIN_SERVICE, *, width=128, looks=ENROL_LOOKS):
        self._service = service
        self._width = width  # numbers in one print: 128 for a face, 256 for a voice (voice_id.py)
        self._looks = looks

    def load(self):
        faces = {}
        for name, items in self._index().items():
            looks = []
            for item in items:
                text = self._read(item)
                if not text:
                    continue
                try:
                    looks.append(decode_prints(text, self._width))
                except ValueError:
                    continue
            if looks:
                faces[name] = np.concatenate(looks)
        return faces

    def add(self, name, prints):
        """Keep one more look of this person. Past `looks` the oldest item is reused."""
        if not _NAME.fullmatch(name):
            raise OSError("not a usable name")
        index = self._index()
        items = index.get(name, [])
        if len(items) >= self._looks:
            item, items = items[0], items[1:]
        else:
            taken = set(items)
            item = next(candidate for candidate in (name, *(f"{name}#{n}" for n in range(2, self._looks + 2)))
                        if candidate not in taken)
        self._write(item, encode_prints(prints))
        index[name] = [*items, item]
        self._write(_INDEX, json.dumps(index, sort_keys=True))

    def forget(self, name):
        index = self._index()
        for item in index.pop(name, [name]):
            keychain_delete(self._service, item)
        self._write(_INDEX, json.dumps(index, sort_keys=True))

    def _index(self):
        """{name: [Keychain items, oldest first]}."""
        try:
            stored = json.loads(self._read(_INDEX) or "{}")
        except ValueError:
            return {}
        if isinstance(stored, list):  # written before looks existed: one item per name
            stored = {name: [name] for name in stored}
        if not isinstance(stored, dict):
            return {}
        return {name: [item for item in items if isinstance(item, str)] for name, items in stored.items()
                if isinstance(name, str) and _NAME.fullmatch(name) and isinstance(items, list)}

    def _read(self, account):
        return keychain_read(self._service, account)

    def _write(self, account, value):
        keychain_write(self._service, account, value)


def keychain_read(service, account):
    """The text kept in the login Keychain for this service and account, or None."""
    result = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", service,
                             "-a", account, "-w"], capture_output=True, text=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else None


def keychain_write(service, account, value):
    """Keep `value` (at most about 2.7 KB) in the login Keychain; OSError if it was not kept.

    The value goes to `security` on its standard input, never its command line.
    """
    quoted = value.replace("\\", "\\\\").replace('"', '\\"')
    command = f'add-generic-password -U -s "{service}" -a "{account}" -w "{quoted}"\n'
    subprocess.run(["/usr/bin/security", "-i"], input=command, capture_output=True, text=True, check=False)
    if keychain_read(service, account) != value:
        raise OSError("the Keychain did not keep it")


def keychain_delete(service, account):
    subprocess.run(["/usr/bin/security", "delete-generic-password", "-s", service, "-a", account],
                   capture_output=True, check=False)
