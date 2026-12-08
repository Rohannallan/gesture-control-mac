"""A person's own body profile (medical B6): their sizes and shape, so Ruby reads them, not an average.

One person is not another: shoulders, arm lengths and the shape of head, neck and chest differ.
While an enrolled person is named in view, each sure body reading (both shoulders and both ears
at SURE_VISIBILITY or more) adds its measurements to that person's session. Every
PROFILE_SAVE_S, and at quit, the session is folded into the saved profile.

Only for people who enrolled their face: a visitor is "unknown" and gets no profile. Profiles
stay on the Mac, in the login Keychain (encrypted), one item per person, and are deleted with
the person's face. A profile is a description of a body, never a health result (scope §26).

Folding a session in weights the saved middle values by their counts: an approximation of the
middle of all readings, written down as one.
"""

import json
import statistics
import threading
from collections import deque

from gesture_control.config import PROFILE_MAX_COUNT, PROFILE_READINGS, PROFILE_SAVE_S, SURE_VISIBILITY
from gesture_control.face_id import keychain_delete, keychain_read, keychain_write

KEYCHAIN_SERVICE = "GestureLayer Bodies"

# Each profile value, from the body measurements it averages (left and right together).
FIELDS = {
    "shoulder_width_m": ("shoulder_width_m",),
    "hip_width_m": ("hip_width_m",),
    "ear_width_m": ("ear_width_m",),
    "torso_m": ("torso_m",),
    "upper_arm_m": ("left_upper_arm_m", "right_upper_arm_m"),
    "forearm_m": ("left_forearm_m", "right_forearm_m"),
    "thigh_m": ("left_thigh_m", "right_thigh_m"),
    "shin_m": ("left_shin_m", "right_shin_m"),
    "head_width_widths": ("head_width_widths",),
    "neck_width_widths": ("neck_width_widths",),
    "chest_width_widths": ("chest_width_widths",),
    "head_top_widths": ("head_top_widths",),
}
_SURE_POINTS = ("left_shoulder", "right_shoulder", "left_ear", "right_ear")
# A guided scan's sizes in centimetres (body_scan.SIZES), kept as "<size>_cm"; the sizes it found
# doubtful (body_check.py) as "doubtful_<size>_cm", never read as measurements; the person's tape
# measurements as "tape_<size>_cm"; and the height they told Ruby, "told_height_cm". The scan and
# Ruby add them; live learning never does. A new scan replaces the last one's sizes.
TOLD_HEIGHT = "told_height_cm"
TAPE, DOUBTFUL = "tape_", "doubtful_"


def _kept(field):
    return field in FIELDS or field == TOLD_HEIGHT or field.endswith("_cm")


def sure(body):
    """Whether a raw body reading is sure enough to learn from."""
    if body is None or not body.valid:
        return False
    seen = {joint.name: joint.landmark for joint in body.joints}
    return all(seen.get(name) is not None and (seen[name].visibility or 0.0) >= SURE_VISIBILITY
               for name in _SURE_POINTS)


def values(derived_body):
    """{profile field: value} of one reading; a field none of whose measurements was seen is absent."""
    found = {}
    for field, sources in FIELDS.items():
        seen = [getattr(derived_body, source) for source in sources]
        seen = [value for value in seen if value is not None]
        if seen:
            found[field] = sum(seen) / len(seen)
    return found


def summarise(readings):
    """{field: [middle, 10th percentile, 90th percentile, count]} of {field: [values]}."""
    summary = {}
    for field, seen in readings.items():
        if seen:
            ordered = sorted(seen)
            summary[field] = [statistics.median(ordered), ordered[int(0.1 * (len(ordered) - 1))],
                              ordered[int(0.9 * (len(ordered) - 1))], len(ordered)]
    return summary


def fold(saved, session):
    """The saved profile with a session's summary folded in, each value weighted by its count."""
    merged = dict(saved)
    for field, (middle, low, high, count) in session.items():
        if field not in merged:
            merged[field] = [middle, low, high, min(count, PROFILE_MAX_COUNT)]
            continue
        old = merged[field]
        total = old[3] + count
        merged[field] = [(old[i] * old[3] + new * count) / total for i, new in enumerate((middle, low, high))] + \
            [min(total, PROFILE_MAX_COUNT)]
    return merged


class KeychainBodies:
    """Body profiles in the login Keychain, one item per enrolled name, as JSON."""

    def __init__(self, service=KEYCHAIN_SERVICE):
        self._service = service

    def load(self, name):
        try:
            stored = json.loads(keychain_read(self._service, name) or "{}")
        except ValueError:
            return {}
        return {field: entry for field, entry in stored.items()
                if _kept(field) and isinstance(entry, list) and len(entry) == 4} if isinstance(stored, dict) else {}

    def save(self, name, profile):
        keychain_write(self._service, name, json.dumps({field: [round(v, 4) for v in entry[:3]] + [entry[3]]
                                                        for field, entry in profile.items()}, sort_keys=True))

    def forget(self, name):
        keychain_delete(self._service, name)


class BodyProfiles:
    """Every enrolled person's profile. `learn` runs on the camera loop; `save` may run beside it."""

    def __init__(self, store, names=()):
        """`names`: the enrolled people, whose saved profiles are read now, never on the camera loop."""
        self._store = store
        self._lock = threading.Lock()
        self._saved = {name: store.load(name) for name in names}  # name -> the profile as last loaded or saved
        self._session = {}  # name -> {field: deque of this session's newest values}
        self._last_reading = None  # the camera time of the newest body reading learned from
        self._last_save = None

    def learn(self, person, body, derived_body):
        """Add one reading for `person` (a named, enrolled person, or None: nothing is learned)."""
        if person is None or derived_body is None or not sure(body):
            return
        if body.source_timestamp_ns == self._last_reading:
            return  # the same reading, carried on the next camera frame
        self._last_reading = body.source_timestamp_ns
        found = values(derived_body)
        if not found:
            return
        with self._lock:
            session = self._session.setdefault(person, {})
            for field, value in found.items():
                session.setdefault(field, deque(maxlen=PROFILE_READINGS)).append(value)

    def profile(self, person):
        """The person's profile with this session folded in: {field: [middle, low, high, count]}."""
        with self._lock:
            session = summarise(self._session.get(person, {}))
            saved = self._saved_of(person)
        return fold(saved, session)

    def save_due(self, now):
        """True once every PROFILE_SAVE_S of session time `now`; the first call starts the clock."""
        if self._last_save is None:
            self._last_save = now
        if now - self._last_save < PROFILE_SAVE_S:
            return False
        self._last_save = now
        return True

    def save(self):
        """Fold every session into its saved profile and keep it. OSError if the Keychain refused."""
        with self._lock:
            pending = {name: summarise(session) for name, session in self._session.items()}
            self._session = {}
            merged = {name: fold(self._saved_of(name), summary) for name, summary in pending.items() if summary}
            self._saved.update(merged)
        for name, profile in merged.items():
            self._store.save(name, profile)

    def add_scan(self, person, summary, sizes=None, doubtful=None):
        """Keep a guided scan in the person's saved profile: `summary` in the pose model's metres, folded
        in; `sizes` and `doubtful` in centimetres ({size: [middle, low, high, count]}), replacing the
        last scan's. OSError if the Keychain refused. Off the camera loop."""
        with self._lock:
            merged = fold({field: entry for field, entry in self._saved_of(person).items()
                           if not field.endswith("_cm") or field == TOLD_HEIGHT or field.startswith(TAPE)}, summary)
            merged.update({f"{size}_cm": entry for size, entry in (sizes or {}).items()})
            merged.update({f"{DOUBTFUL}{size}_cm": entry for size, entry in (doubtful or {}).items()})
            self._saved[person] = merged
        self._store.save(person, merged)
        return merged

    def tell_tape(self, person, size, centimetres):
        """A tape measurement the person told Ruby (`size` as body_scan.SIZES names it), replacing an
        earlier one. OSError if the Keychain refused. Off the camera loop."""
        with self._lock:
            merged = dict(self._saved_of(person))
            merged[f"{TAPE}{size}_cm"] = [centimetres, centimetres, centimetres, 1]
            self._saved[person] = merged
        self._store.save(person, merged)

    def tapes(self, person):
        """{size: centimetres} of the person's tape measurements."""
        with self._lock:
            saved = self._saved_of(person)
        return {field[len(TAPE):-3]: entry[0] for field, entry in saved.items() if field.startswith(TAPE)}

    def tell_height(self, person, centimetres):
        """The height the person told Ruby, replacing an earlier one. OSError if the Keychain refused. Off the
        camera loop."""
        with self._lock:
            merged = dict(self._saved_of(person))
            merged[TOLD_HEIGHT] = [centimetres, centimetres, centimetres, 1]
            self._saved[person] = merged
        self._store.save(person, merged)

    def told_height(self, person):
        with self._lock:
            entry = self._saved_of(person).get(TOLD_HEIGHT)
        return entry[0] if entry else None

    def forget(self, person):
        with self._lock:
            self._session.pop(person, None)
            self._saved.pop(person, None)
        self._store.forget(person)

    def _saved_of(self, person):
        return self._saved.get(person, {})


_SAID = (("shoulder_width_m", "shoulders {:.2f} m"), ("upper_arm_m", "upper arm {:.2f} m"),
         ("forearm_m", "forearm {:.2f} m"), ("torso_m", "torso {:.2f} m"),
         ("head_width_widths", "head {:.2f} shoulder-widths wide"), ("chest_width_widths", "chest {:.2f}"))
_SAID_CM = (("height_cm", "height"), ("shoulder_width_cm", "shoulders"), ("chest_circ_cm", "chest"),
            ("waist_circ_cm", "waist"), ("hip_circ_cm", "hips"), ("arm_length_cm", "arm"), ("leg_length_cm", "leg"))


def describe(name, profile):
    """One line for the lab: whose profile, how many readings, and its main sizes, in centimetres once scanned."""
    if not profile:
        return f"Body profile, {name}: learning"
    count = max(entry[3] for field, entry in profile.items() if field in FIELDS) if any(
        field in FIELDS for field in profile) else 0
    sizes = ", ".join(text.format(profile[field][0]) for field, text in _SAID if field in profile)
    scanned = ", ".join(f"{label} {profile[field][0]:.0f} cm" for field, label in _SAID_CM if field in profile)
    line = f"Body profile, {name}: {count} readings; {sizes}"
    return f"{line}; scanned: {scanned}" if scanned else line
