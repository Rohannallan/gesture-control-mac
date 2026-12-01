"""The signal frames: what they hold, that they cannot change, and that they survive JSON."""

import dataclasses
import json
import unittest
from pathlib import Path

from v0_harness import CLICK, OPEN, ROOT, SCROLL, config, hand

from gesture_control import derive, intent, mapping, recording, signals
from gesture_control.mapping import Display
from gesture_control.pipeline import Pipeline
from gesture_control.signals import (
    CameraFrameMeta,
    DerivedSignalFrame,
    HandDerivedSignals,
    HandObservation,
    HeadDerivedSignals,
    HeadObservation,
    IntentFrame,
    Landmark,
    RawSignalFrame,
    TwoHandDerivedSignals,
    decode,
    encode,
    to_ns,
)

DISPLAY = Display(0.0, 0.0, 1000.0, 800.0)


def frame(i=0, **pose):
    """A raw one-hand frame from the harness's synthetic hand, or an empty one with no pose."""
    return recording.v1_frame(i, to_ns(10.0 + i / 30), 640, 480, hand(**pose) if pose else None)


def through_json(value):
    return json.loads(json.dumps(encode(value)))


class Schema(unittest.TestCase):
    def full_raw(self):
        points = tuple(Landmark(0.01 * i, 0.02 * i, -0.001 * i) for i in range(21))
        left = HandObservation("hand_0", 5_000, "Left", 0.98, 1.0, points, points, True)
        right = HandObservation("hand_1", 5_000, "Right", 0.91, 0.4, points, None, True)
        face = (Landmark(0.5, 0.45, 0.0, 0.9, 0.8), Landmark(0.5, 0.3, 0.0), Landmark(0.5, 0.6, 0.0),
                Landmark(0.4, 0.45, 0.0), Landmark(0.6, 0.45, 0.0))
        head = HeadObservation(4_000, face, (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, -40.0, 0.0, 0.0, 0.0, 1.0), True)
        return RawSignalFrame(1, CameraFrameMeta(7, 5_000, 640, 480, 30.0, "camera:0", True), 6_000, (left, right), head, 7.5, 3.1)

    def test_a_raw_frame_survives_json_unchanged(self):
        raw = self.full_raw()
        self.assertEqual(decode(RawSignalFrame, through_json(raw)), raw)

    def test_missing_values_stay_missing(self):
        raw = frame()  # no hand, no head, no timings, no frame rate
        back = decode(RawSignalFrame, through_json(raw))
        self.assertEqual(back, raw)
        self.assertEqual((back.hands, back.head, back.hand_inference_ms, back.camera.nominal_fps), ((), None, None, None))

    def test_a_landmark_without_optional_parts_is_three_numbers(self):
        self.assertEqual(encode(Landmark(0.1, 0.2, None)), [0.1, 0.2, None])
        self.assertEqual(encode(Landmark(0.1, 0.2, 0.3, 0.9, 0.8)), [0.1, 0.2, 0.3, 0.9, 0.8])
        self.assertEqual(decode(Landmark, [0.1, 0.2, None]), Landmark(0.1, 0.2, None))

    def test_both_timestamps_are_kept_as_whole_nanoseconds(self):
        data = through_json(self.full_raw())
        self.assertEqual((data["camera"]["source_timestamp_ns"], data["processed_timestamp_ns"]), (5_000, 6_000))
        self.assertEqual(data["head"]["source_timestamp_ns"], 4_000)

    def test_frames_carry_their_schema_version(self):
        self.assertEqual(through_json(self.full_raw())["schema_version"], signals.SCHEMA_VERSION)
        self.assertEqual(Pipeline(DISPLAY).step(frame(**OPEN)).derived.schema_version, signals.SCHEMA_VERSION)

    def test_derived_and_intent_frames_survive_json(self):
        hands = (HandDerivedSignals("hand_0", 9, control_point_x=0.25, index_extended=True),
                 HandDerivedSignals("hand_1", 9))
        derived = DerivedSignalFrame(1, 9, hands, TwoHandDerivedSignals(9, "hand_0", "hand_1", inter_hand_distance=0.3),
                                     HeadDerivedSignals(8, 9, yaw_deg=-4.0), 12.5)
        self.assertEqual(decode(DerivedSignalFrame, through_json(derived)), derived)
        made = Pipeline(DISPLAY).step(frame(**CLICK)).intent
        self.assertEqual(decode(IntentFrame, through_json(made)), made)

    def test_no_frame_can_be_modified(self):
        raw = self.full_raw()
        for value, field in ((raw, "hands"), (raw.camera, "width"), (raw.hands[0], "track_id"), (raw.head, "valid"),
                             (HandDerivedSignals("hand_0", 1), "speed"), (Pipeline(DISPLAY).step(raw).intent, "engaged")):
            with self.assertRaises(dataclasses.FrozenInstanceError):
                setattr(value, field, None)
        with self.assertRaises(AttributeError):
            raw.hands[0].image_landmarks[0].x = 1.0

    def test_seconds_and_nanoseconds_convert_exactly_for_recorded_times(self):
        for t in (0.0, 0.0333, 12.3456, 100.0):
            self.assertEqual(signals.to_seconds(to_ns(t)), t)


class DerivedFromRawAlone(unittest.TestCase):
    def test_pinch_ratios_and_hand_size_come_from_the_landmarks(self):
        made = derive.SignalDeriver().update(frame(index=0.31, middle=0.87)).hands[0]
        self.assertAlmostEqual(made.index_pinch_ratio, 0.31, places=6)
        self.assertAlmostEqual(made.middle_pinch_ratio, 0.87, places=6)
        self.assertAlmostEqual(made.hand_scale, 100.0 / 480, places=6)  # the synthetic hand is 100 px, the frame 480 high

    def test_the_control_point_is_the_index_knuckle_in_screen_fractions(self):
        raw = frame(at=(0.3, 0.7), **OPEN)
        made = derive.SignalDeriver().update(raw).hands[0]
        knuckle = raw.hands[0].image_landmarks[config.POINTER_BASE]
        self.assertEqual((made.control_point_x, made.control_point_y), tuple(mapping.to_region(knuckle.x, knuckle.y)))
        self.assertAlmostEqual(made.control_point_x, 0.3, places=6)
        self.assertAlmostEqual(made.control_point_y, 0.7, places=6)

    def test_what_is_not_computed_yet_is_absent_not_zero(self):
        made = derive.SignalDeriver().update(frame(**OPEN)).hands[0]
        self.assertIsNone(made.speed)
        self.assertIsNone(made.stability_radius)

    def test_no_hand_gives_no_hand_signals(self):
        made = derive.SignalDeriver().update(frame())
        self.assertEqual((made.hands, made.two_hand, made.head, made.head_age_ms), ((), None, None, None))

    def test_the_analysis_path_does_not_read_the_control_path(self):
        source = (Path(ROOT) / "gesture_control" / "derive.py").read_text()
        imports = "\n".join(line for line in source.splitlines() if line.startswith(("import ", "from ")))
        for forbidden in ("tracking", "interaction", "pipeline", "output", "Quartz"):
            self.assertNotIn(forbidden, imports)
        for forbidden in ("OneEuro", "PointerTracker", "pointer_filtered"):
            self.assertNotIn(forbidden, source)


class IntentFollowsTheV1Gestures(unittest.TestCase):
    def run_frames(self, *steps, drag=False):
        pipeline, results, i = Pipeline(DISPLAY), [], 0
        pipeline.toggle("control")
        if drag:
            pipeline.toggle("drag")
        for count, pose in steps:
            for _ in range(count):
                results.append(pipeline.step(frame(i, **pose) if pose else frame(i)))
                i += 1
        return results

    def test_drag_turns_on_and_stays_on_when_asked_again(self):
        pipeline = Pipeline(DISPLAY)
        self.assertFalse(pipeline.drag)
        self.assertEqual(pipeline.set_flag("drag", True), [])
        self.assertTrue(pipeline.drag)
        self.assertTrue(all(hand.controller.drag for hand in pipeline.hands.values()))
        self.assertIsNone(pipeline.set_flag("drag", True))
        self.assertTrue(pipeline.drag)
        self.assertEqual(pipeline.set_flag("drag", False), [])
        self.assertFalse(pipeline.drag)

    def test_an_open_hand_is_pointing(self):
        made = self.run_frames((3, OPEN))[-1].intent
        self.assertEqual((made.engaged, made.pointing_track_id, made.pointer_owner_track_id), (True, "hand_0", "hand_0"))
        self.assertEqual((made.click_intent_track_id, made.scroll_intent_track_id, made.drag_intent_track_id), (None, None, None))

    def test_click_intent_appears_only_once_the_v1_pinch_is_confirmed(self):
        results = self.run_frames((3, OPEN), (3, CLICK))
        self.assertEqual([r.intent.click_intent_track_id for r in results], [None] * 4 + ["hand_0"] * 2)
        self.assertEqual([r.primary.facts.pinched for r in results], [False] * 4 + [True] * 2)
        self.assertIsNone(results[-1].intent.pointing_track_id)

    def test_a_scroll_pinch_is_scroll_intent(self):
        made = self.run_frames((3, OPEN), (3, SCROLL))[-1].intent
        self.assertEqual((made.scroll_intent_track_id, made.click_intent_track_id), ("hand_0", None))
        self.assertAlmostEqual(made.scroll_confidence, 1 - 0.15 / config.SCROLL_EXIT, places=6)  # how firmly it is closed

    def test_a_held_pinch_becomes_drag_intent(self):
        results = self.run_frames((3, OPEN), (20, CLICK), drag=True)
        self.assertEqual(results[4].intent.click_intent_track_id, "hand_0")
        self.assertEqual((results[-1].intent.drag_intent_track_id, results[-1].intent.click_intent_track_id), ("hand_0", None))

    def test_no_hand_is_not_engaged(self):
        made = self.run_frames((3, OPEN), (20, None))[-1].intent
        self.assertEqual((made.engaged, made.engagement_confidence, made.pointing_track_id), (False, 0.0, None))

    def test_intent_never_touches_macos(self):
        source = (Path(ROOT) / "gesture_control" / "intent.py").read_text()
        imports = "\n".join(line for line in source.splitlines() if line.startswith(("import ", "from ")))
        for forbidden in ("Quartz", "output", "interaction", "tracking", "pipeline"):
            self.assertNotIn(forbidden, imports)
        self.assertTrue(callable(intent.Interpreter().interpret))


if __name__ == "__main__":
    unittest.main()
