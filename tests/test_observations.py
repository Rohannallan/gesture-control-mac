"""Medical M2: signs over time. Missing data is never a reading; history stays apart from now."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from gesture_control.assist import SandboxAssist, what_ruby_noticed
from gesture_control.config import CHIN_UP_PITCH, COLLAPSE_PITCH, EVIDENCE_WINDOW_S, OBSERVATION_HISTORY_S
from gesture_control.observations import Q0, Q1, Q2, ObservationTracker, measure, overlay_lines, relation, Interval
from gesture_control.sender import SimulatedSender


def _frame(pitch=None, hands=(), arms=None, tilt=None, body=True):
    """A derived frame. hands: (speed, pinch ratio) per visible hand."""
    return SimpleNamespace(
        head=SimpleNamespace(pitch_deg=pitch) if pitch is not None else None,
        hands=tuple(SimpleNamespace(speed=speed, index_pinch_ratio=ratio) for speed, ratio in hands),
        body=SimpleNamespace(arms_raised=arms, shoulder_tilt_deg=tilt) if body else None)


STILL = (0.0, 1.0)
FAST = (2.0, 1.0)
PINCH = (2.0, 0.1)


def _run(tracker, *frames, start=0.0, step=1.0):
    now = start
    for frame in frames:
        tracker.update(measure(frame), now)
        now += step
    return now - step


class Measurements(unittest.TestCase):
    def test_every_measurement_carries_a_grade_and_missing_is_none(self):
        m = measure(_frame(pitch=-30.0, hands=(STILL,), body=False))
        self.assertEqual((m["head_pitch"].value, m["head_pitch"].unit, m["head_pitch"].quality), (-30.0, "deg", Q2))
        self.assertEqual((m["shoulder_tilt"].value, m["shoulder_tilt"].quality), (None, Q0))
        self.assertEqual(measure(_frame(hands=((None, 1.0),)))["hands"].quality, Q1)
        self.assertEqual(measure(_frame())["hands"].quality, Q0)
        self.assertNotIn("Q3", {x.quality for x in m.values()})


class Signs(unittest.TestCase):
    def test_the_lab_signs_are_seen_as_before(self):
        tracker = ObservationTracker()
        _run(tracker, _frame(pitch=-30.0, hands=(STILL,)))
        self.assertTrue(tracker.observed("chin_down"))
        self.assertTrue(tracker.observed("hands_still"))
        _run(tracker, _frame(hands=(PINCH, PINCH)))
        self.assertFalse(tracker.observed("hands_fast"))  # a pinch is a gesture on purpose
        _run(tracker, _frame(hands=(FAST, FAST), arms=True, tilt=0.0))
        self.assertTrue(tracker.observed("hands_fast"))
        self.assertTrue(tracker.observed("arms_up"))
        self.assertFalse(tracker.observed("shoulders_tilted"))
        _run(tracker, _frame(arms=False, tilt=15.0))
        self.assertTrue(tracker.observed("shoulders_tilted"))

    def test_no_hand_in_view_is_not_still_hands(self):  # rule 3
        tracker = ObservationTracker()
        _run(tracker, _frame(pitch=-30.0))
        self.assertEqual(tracker.state("hands_still").state, "not_evaluated")
        _run(tracker, _frame(pitch=-30.0, hands=((None, 1.0),)))  # a hand whose speed is not read yet
        self.assertFalse(tracker.observed("hands_still"))

    def test_a_reading_near_the_threshold_does_not_flicker(self):  # T13
        tracker = ObservationTracker()
        between = (COLLAPSE_PITCH + CHIN_UP_PITCH) / 2
        _run(tracker, _frame(pitch=COLLAPSE_PITCH - 1), *[_frame(pitch=between)] * 5)
        self.assertTrue(tracker.observed("chin_down"))
        _run(tracker, _frame(pitch=CHIN_UP_PITCH + 1), start=10)
        self.assertEqual(tracker.state("chin_down").state, "ended")

    def test_two_signs_end_independently(self):  # T11
        tracker = ObservationTracker()
        _run(tracker, _frame(pitch=-30.0, hands=(STILL,)), _frame(pitch=0.0, hands=(STILL,)))
        self.assertEqual(tracker.state("chin_down").state, "ended")
        self.assertTrue(tracker.observed("hands_still"))

    def test_losing_the_view_makes_signs_missing_not_still_active(self):  # T09, T12
        tracker = ObservationTracker()
        _run(tracker, _frame(pitch=-30.0, hands=(STILL,), arms=True, tilt=20.0))
        _run(tracker, _frame(body=False), start=5)
        for sign in ("chin_down", "hands_still", "arms_up", "shoulders_tilted"):
            state = tracker.state(sign)
            self.assertEqual((state.state, state.last_observed), ("missing", 5), sign)
        self.assertFalse(tracker.in_view)
        self.assertEqual(overlay_lines(tracker, 5), ["Observed: no one in view"])

    def test_history_is_kept_for_a_while_then_dropped(self):  # T02
        tracker = ObservationTracker()
        _run(tracker, _frame(pitch=-30.0), _frame(pitch=0.0))
        self.assertEqual(tracker.state("chin_down").last_observed, 1)
        _run(tracker, _frame(pitch=0.0), start=1 + OBSERVATION_HISTORY_S + 1)
        self.assertEqual(tracker.state("chin_down").state, "clear")

    def test_a_different_person_starts_a_clean_history(self):  # rule 2
        tracker = ObservationTracker()
        tracker.follow("Rohan")
        _run(tracker, _frame(pitch=-30.0), _frame(pitch=0.0))
        tracker.follow(None)  # an unnamed moment keeps his history
        self.assertEqual(tracker.state("chin_down").state, "ended")
        tracker.follow("Amma")
        _run(tracker, _frame(pitch=0.0), start=3)
        self.assertEqual(tracker.state("chin_down").state, "clear")


class Time(unittest.TestCase):
    def test_relations_between_intervals(self):
        self.assertEqual(relation(Interval("a", 0, 5), Interval("b", 3)), "simultaneous")
        self.assertEqual(relation(Interval("a", 0, 2), Interval("b", 3, 4)), "precedes")
        self.assertEqual(relation(Interval("a", 5, 6), Interval("b", 3, 4)), "follows")

    def test_evidence_keeps_what_ended_what_was_lost_and_the_order(self):  # §27
        tracker = ObservationTracker()
        tracker.follow("Rohan")
        _run(tracker, _frame(arms=True, tilt=0.0), _frame(arms=False, tilt=0.0),
             _frame(pitch=-30.0, hands=(STILL,), arms=False, tilt=0.0), _frame(pitch=-30.0, body=False))
        record = tracker.evidence("chin_down", 3)
        self.assertEqual(record["person"], "Rohan")
        rows = {row["sign"]: row for row in record["observations"]}
        self.assertEqual((rows["arms_up"]["ended_by"], rows["arms_up"]["relation"]), ("ended", "precedes"))
        self.assertEqual((rows["hands_still"]["ended_by"], rows["hands_still"]["relation"]), ("unknown", "simultaneous"))
        self.assertIsNone(rows["chin_down"]["end"])
        self.assertIn({"sign": "hands_still", "state": "missing"}, record["now"])
        self.assertEqual(tracker.evidence("chin_down", 3 + EVIDENCE_WINDOW_S + 10)["observations"][0]["sign"], "chin_down")

    def test_the_overlay_separates_now_ended_and_unavailable(self):
        tracker = ObservationTracker()
        _run(tracker, _frame(pitch=-30.0, arms=True, tilt=0.0), _frame(pitch=-30.0, arms=False, tilt=0.0))
        self.assertEqual(overlay_lines(tracker, 3), ["Observed: chin down", "Ended: both arms up 2 s ago",
                                                     "Unavailable: hands"])


class Notes(unittest.TestCase):
    def test_a_check_with_no_hand_in_view_says_so_instead_of_still_hands(self):
        self.assertEqual(what_ruby_noticed("collapse", "stayed", hands_seen=False),
                         "Their chin stayed down. Their hands were not in view. They stayed like that and did not answer.")

    def test_the_incident_log_carries_the_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            contacts = Path(folder) / "contacts.json"
            contacts.write_text('{"name": "Rohan"}', encoding="utf-8")
            box = SandboxAssist(SimulatedSender(), Path(folder) / "log", contacts, lab=True)
            box.observations = tracker = ObservationTracker()
            now = 0.0
            for _ in range(40):
                now = _run(tracker, _frame(pitch=-30.0), start=now + 0.25)
                box.step(now, armed=True, present=True, collapse=True, shaking=False)
            self.assertEqual(box.phase, "checkin")
            row = json.loads(Path(folder, "log", "sandbox.jsonl").read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(row["event"], "checkin")
            self.assertEqual(row["evidence"]["sign"], "chin_down")
            self.assertFalse(box._hands_seen)


if __name__ == "__main__":
    unittest.main()
