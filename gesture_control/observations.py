"""What the camera shows about one person, over time (medical M2; scope §4, §5, §7, §19, §27).

Two records live here:
- A Measurement is one quantity from one frame, with its unit and a quality grade (§7).
- An Observation is one sign (chin down, hands still, ...) followed over time. Its state says
  whether it is observed now, has ended, cannot be measured now, or was never evaluated.

Rules this module keeps (§31):
- Missing data is never stillness or any other reading: a sign whose inputs are unavailable is
  "missing", never "observed" and never "clear" (rules 3 and 14).
- History stays apart from the present: a sign that was observed and is now unmeasurable is
  "missing", with when it was last observed (rule 4, T09, T12).
- Every sign is kept on its own; none is chosen over another (rule 1, T11).
- Each sign has an enter and an exit threshold (hysteresis), so it does not flicker (T13).

These are movement observations, not findings: chin down is a pose, not unconsciousness (§26).
Nothing here posts input events or reads the cursor's smoothed coordinates.
"""

from dataclasses import dataclass

from gesture_control.config import (
    CHIN_UP_PITCH, COLLAPSE_PITCH, EVIDENCE_WINDOW_S, LEAN_EXIT_DEG, LEAN_TILT_DEG, OBSERVATION_HISTORY_S,
    PINCH_ENTER, SHAKE_EXIT_SPEED, SHAKE_SPEED, STILL_EXIT_SPEED, STILL_SPEED,
)

# Quality grades (§7), as this module assigns them. Q3 (calibrated) and Q4 (clinically validated)
# are never assigned: no measurement here has been validated against a reference.
Q0 = "Q0"  # unavailable: the anatomy is not in view, or its tracker gave no value
Q1 = "Q1"  # unreliable: in view, but the value cannot be read yet (a hand's first frame has no speed)
Q2 = "Q2"  # relative: a camera landmark reading, comparable only within this session and setup


@dataclass(frozen=True)
class Measurement:
    """One quantity from one frame. `value` is None exactly when the grade is Q0 or Q1."""

    feature: str
    region: str
    value: object
    unit: str
    quality: str
    source: str = "camera"


def _graded(feature, region, value, unit, *, readable=True):
    if value is None:
        return Measurement(feature, region, None, unit, Q0)
    if not readable:
        return Measurement(feature, region, None, unit, Q1)
    return Measurement(feature, region, value, unit, Q2)


def measure(derived, *, front=True):
    """The measurements in one derived frame, by feature. Raw-landmark signals, never the cursor's.

    hands: one (speed, pinching) pair per visible hand. A pinching hand is doing a gesture on
    purpose (§4 context), so it is neither still nor shaking.
    `front`: the camera is in front of the person. Every sign here was set from front takes
    (views.py), so from any other view its measurement is unavailable; whether someone is in
    view still counts.
    """
    head = derived.head
    pitch = head.pitch_deg if head is not None else None
    hands = tuple((hand.speed, hand.index_pinch_ratio is not None and hand.index_pinch_ratio < PINCH_ENTER)
                  for hand in derived.hands)
    body = getattr(derived, "body", None)
    tilt = None if body is None else body.shoulder_tilt_deg
    raised = None if body is None else body.arms_raised
    in_view = pitch is not None or bool(hands) or body is not None
    if not front:
        pitch = tilt = raised = None
        hands = ()
    return {
        "head_pitch": _graded("head_pitch", "head", pitch, "deg"),
        "hands": _graded("hands", "hands", hands or None, "frame widths/s",
                         readable=all(speed is not None for speed, _ in hands)),
        "shoulder_tilt": _graded("shoulder_tilt", "shoulders", tilt, "deg"),
        "arms_raised": _graded("arms_raised", "arms", raised, "bool"),
        "in_view": Measurement("in_view", "body", in_view, "bool", Q2),
    }


def _chin_down(m, active):
    return m["head_pitch"].value <= (CHIN_UP_PITCH if active else COLLAPSE_PITCH)


def _hands_still(m, active):
    hands = m["hands"].value
    limit = STILL_EXIT_SPEED if active else STILL_SPEED
    return all(speed < limit and not pinching for speed, pinching in hands)


def _hands_fast(m, active):
    hands = m["hands"].value
    limit = SHAKE_EXIT_SPEED if active else SHAKE_SPEED
    return len(hands) >= 2 and all(speed >= limit and not pinching for speed, pinching in hands)


def _arms_up(m, active):
    return m["arms_raised"].value


def _shoulders_tilted(m, active):
    return abs(m["shoulder_tilt"].value) >= (LEAN_EXIT_DEG if active else LEAN_TILT_DEG)


# sign: (the measurement it needs, the test given whether the sign is active now, words).
# A test returns whether the sign holds: to enter when inactive, to stay when active.
SIGNS = {
    "chin_down": ("head_pitch", _chin_down, "chin down"),
    "hands_still": ("hands", _hands_still, "hands still"),
    "hands_fast": ("hands", _hands_fast, "both hands moving fast"),
    "arms_up": ("arms_raised", _arms_up, "both arms up"),
    "shoulders_tilted": ("shoulder_tilt", _shoulders_tilted, "shoulders tilted"),
}


@dataclass(frozen=True)
class Interval:
    """One stretch in which a sign was observed. `end` is None while it lasts. `ended_by` is
    "ended" (seen to stop) or "unknown" (its measurement became unavailable: T09, T12)."""

    sign: str
    start: float
    end: float | None = None
    ended_by: str | None = None


@dataclass(frozen=True)
class Observation:
    """A sign now. state: not_evaluated (no usable input yet), clear (measured, never observed
    in the kept history), observed, ended (measured, observed before, not now), missing
    (cannot be measured now). `last_observed` is when it was last observed, or None."""

    sign: str
    state: str
    since: float | None = None
    last_observed: float | None = None

    @property
    def words(self):
        return SIGNS[self.sign][2]


def relation(a, b):
    """How interval `a` stands to interval `b` (§5): simultaneous, precedes or follows."""
    a_end = float("inf") if a.end is None else a.end
    b_end = float("inf") if b.end is None else b.end
    if a.start < b_end and b.start < a_end:
        return "simultaneous"
    return "precedes" if a_end <= b.start else "follows"


class ObservationTracker:
    """The signs of the person in view, and their recent history. One owner: the camera loop."""

    def __init__(self):
        self.person = None
        self.reset()

    def reset(self):
        self._open = {}  # sign -> start of the interval now open
        self._history = []  # closed Intervals, oldest first
        self._evaluated = set()
        self._now = None
        self.measurements = {}
        self.in_view = False

    def follow(self, name):
        """Whose signs these are. A different confirmed person starts a clean history: evidence
        is never merged across people (§13, rule 2). An unnamed view keeps the current one."""
        if name is not None and self.person is not None and name != self.person:
            self.reset()
        if name is not None:
            self.person = name

    def update(self, measurements, now):
        """Fold in one frame's measurements at session time `now`."""
        self._now = now
        self.measurements = measurements
        self.in_view = bool(measurements["in_view"].value)
        for sign, (feature, holds, _) in SIGNS.items():
            active = sign in self._open
            if measurements[feature].quality != Q2:
                if active:
                    self._close(sign, now, "unknown")
                continue
            self._evaluated.add(sign)
            if holds(measurements, active):
                if not active:
                    self._open[sign] = now
            elif active:
                self._close(sign, now, "ended")
        horizon = now - OBSERVATION_HISTORY_S
        self._history = [interval for interval in self._history if interval.end >= horizon]

    def _close(self, sign, now, how):
        self._history.append(Interval(sign, self._open.pop(sign), now, how))

    def observed(self, sign):
        return sign in self._open

    def state(self, sign):
        feature = SIGNS[sign][0]
        last = max((interval.end for interval in self._history if interval.sign == sign), default=None)
        if sign in self._open:
            return Observation(sign, "observed", self._open[sign], self._now)
        measured = self.measurements.get(feature)
        if measured is None or measured.quality != Q2:
            return Observation(sign, "missing" if sign in self._evaluated else "not_evaluated", last_observed=last)
        return Observation(sign, "clear" if last is None else "ended", last_observed=last)

    def states(self):
        return [self.state(sign) for sign in SIGNS]

    def intervals(self, since):
        """Every interval that overlaps [since, now], open ones with end None, by start time."""
        current = [Interval(sign, start) for sign, start in self._open.items()]
        kept = [interval for interval in self._history if interval.end >= since]
        return sorted(kept + current, key=lambda interval: interval.start)

    def evidence(self, sign, now):
        """An incident's record (§27): every sign observed in the last EVIDENCE_WINDOW_S, how each
        stands to `sign`, which ended and which became unmeasurable. No interpretation."""
        window = self.intervals(now - EVIDENCE_WINDOW_S)
        anchor = next((interval for interval in reversed(window) if interval.sign == sign), None)
        rows = []
        for interval in window:
            row = {"sign": interval.sign, "start": round(interval.start, 2),
                   "end": None if interval.end is None else round(interval.end, 2),
                   "ended_by": interval.ended_by}
            if anchor is not None and interval is not anchor:
                row["relation"] = relation(interval, anchor)
            rows.append(row)
        return {"person": self.person, "sign": sign, "observations": rows,
                "now": [{"sign": state.sign, "state": state.state} for state in self.states()]}


def overlay_lines(tracker, now):
    """The production overlay: what is observed now, what ended recently, what cannot be measured."""
    if not tracker.in_view:
        return ["Observed: no one in view"]
    states = tracker.states()
    now_seen = [state.words for state in states if state.state == "observed"]
    lines = [f"Observed: {', '.join(now_seen) if now_seen else 'no tracked pose'}"]
    ended = [f"{state.words} {now - state.last_observed:.0f} s ago" for state in states
             if state.state == "ended" and now - state.last_observed <= EVIDENCE_WINDOW_S]
    if ended:
        lines.append(f"Ended: {', '.join(ended)}")
    unknown = sorted({tracker.measurements[SIGNS[state.sign][0]].region for state in states
                      if state.state in ("missing", "not_evaluated")})
    if unknown:
        lines.append(f"Unavailable: {', '.join(unknown)}")
    return lines
