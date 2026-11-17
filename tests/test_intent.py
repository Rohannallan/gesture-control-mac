"""The intent rules: V1 geometry first, context only adjusts, and none of it reaches the cursor."""

import dataclasses
import tempfile
import unittest
from pathlib import Path

from v0_harness import CLICK, OPEN, SCROLL, config, hand

from gesture_control import recording, replay
from gesture_control.mapping import Display
from gesture_control.pipeline import Pipeline
from gesture_control.signals import HeadObservation, to_ns
from test_head import head_at

DISPLAY = Display(0.0, 0.0, 1000.0, 800.0)
AT = (0.4, 0.6)


def frame(i, pose, head=None, at=AT, t0=10.0):
    raw = recording.v1_frame(i, to_ns(t0 + i / 30), 640, 480, None if pose is None else hand(at=at, **pose))
    return dataclasses.replace(raw, head=head)


def run(*steps, head=lambda i: None, drag=False, at=lambda i: AT):
    """steps: (count, pose). Returns every StepResult. head and at are given the frame number."""
    pipeline, results, i = Pipeline(DISPLAY), [], 0
    pipeline.toggle("control")
    if drag:
        pipeline.toggle("drag")
    for count, pose in steps:
        for _ in range(count):
            results.append(pipeline.step(frame(i, pose, head(i), at(i))))
            i += 1
    return results


def facing(i):
    return head_at(10.0 + i / 30)


def turned_away(i):
    return head_at(10.0 + i / 30, yaw=config.HEAD_YAW_AWAY_DEG + 15)


class GeometryComesFirst(unittest.TestCase):
    def test_there_is_no_click_intent_without_a_confirmed_v1_pinch(self):
        """However favourable the context: head facing, hand still, fingers nearly closed."""
        nearly = dict(index=config.PINCH_ENTER + 0.02, middle=1.2)
        results = run((40, nearly), head=facing)
        self.assertFalse(any(r.primary.facts.pinched for r in results))
        self.assertTrue(all(r.intent.click_intent_track_id is None and r.intent.click_confidence == 0.0 for r in results))

    def test_click_confidence_exists_only_while_the_pinch_does(self):
        results = run((5, OPEN), (5, CLICK), (5, OPEN))
        for r in results:
            self.assertEqual(r.intent.click_confidence > 0.0, r.primary.facts.pinched)

    def test_the_commands_are_the_same_whatever_the_head_does(self):
        steps = ((10, OPEN), (6, CLICK), (6, OPEN), (8, SCROLL), (6, OPEN))
        plain = [r.commands for r in run(*steps)]
        for head in (facing, turned_away):
            self.assertEqual([r.commands for r in run(*steps, head=head)], plain)


class HeadContext(unittest.TestCase):
    def click_confidence(self, head):
        return run((40, OPEN), (4, CLICK), head=head)[-1].intent.click_confidence

    def test_no_head_does_not_block_or_lower_a_click(self):
        without = self.click_confidence(lambda i: None)
        self.assertGreater(without, 0.5)
        self.assertAlmostEqual(without, (1 - 0.10 / config.PINCH_EXIT + 1.0) / 2, places=6)  # closed and steady, averaged

    def test_a_head_facing_the_screen_raises_it_and_one_turned_away_lowers_it(self):
        without, towards, away = (self.click_confidence(h) for h in (lambda i: None, facing, turned_away))
        self.assertGreater(towards, without)
        self.assertLess(away, without)
        self.assertGreater(away, 0.0)  # lowered, never removed: the geometry still says click

    def test_a_stale_head_is_ignored(self):
        old = head_at(10.0, yaw=config.HEAD_YAW_AWAY_DEG + 15)  # seen once, at the start, turned away
        stale = self.click_confidence(lambda i: old)
        self.assertEqual(stale, self.click_confidence(lambda i: None))
        results = run((40, OPEN), (4, CLICK), head=lambda i: old)
        self.assertGreater(results[-1].derived.head_age_ms, config.HEAD_MAX_AGE_S * 1000)

    def test_a_lost_face_is_the_same_as_no_head(self):
        lost = self.click_confidence(lambda i: HeadObservation(to_ns(10.0 + i / 30), None, None, False))
        self.assertEqual(lost, self.click_confidence(lambda i: None))


class Engagement(unittest.TestCase):
    def test_no_hand_is_not_engaged(self):
        last = run((5, OPEN), (20, None))[-1].intent
        self.assertEqual((last.engaged, last.engagement_confidence, last.pointer_owner_track_id), (False, 0.0, None))

    def test_a_hand_that_has_just_gestured_is_more_engaged_than_one_that_has_done_nothing(self):
        idle = run((30, OPEN))[-1].intent.engagement_confidence
        busy = run((20, OPEN), (5, CLICK), (5, OPEN))[-1].intent.engagement_confidence
        self.assertAlmostEqual(idle, 2 / 3)  # tracked, counted twice, and not active
        self.assertEqual(busy, 1.0)

    def test_activity_wears_off(self):
        frames = round((config.ACTIVE_S + 0.5) * 30)
        self.assertAlmostEqual(run((5, OPEN), (5, CLICK), (frames, OPEN))[-1].intent.engagement_confidence, 2 / 3)

    def test_deliberate_travel_counts_as_activity_and_wobble_does_not(self):
        travel = run((40, OPEN), at=lambda i: (0.2 + 0.01 * i, 0.5))[-1].intent.engagement_confidence
        wobble = run((40, OPEN), at=lambda i: (0.5 + 0.003 * (-1) ** i, 0.5))[-1].intent.engagement_confidence
        self.assertEqual(travel, 1.0)
        self.assertAlmostEqual(wobble, 2 / 3)

    def test_the_head_adjusts_engagement(self):
        towards, away = (run((30, OPEN), head=h)[-1].intent.engagement_confidence for h in (facing, turned_away))
        self.assertAlmostEqual(towards, 3 / 4)
        self.assertAlmostEqual(away, 2 / 4)


class TargetSelection(unittest.TestCase):
    def test_it_rises_as_a_click_pinch_forms_before_the_click_is_confirmed(self):
        forming = [dict(index=r, middle=1.2) for r in (0.45, 0.38, 0.30, 0.24)]
        results = run((40, OPEN), *((1, pose) for pose in forming))
        got = [r.intent.target_selection_confidence for r in results[-4:]]
        self.assertEqual(got[0], 0.0)  # fingers still wider than the point where a pinch starts to count
        self.assertTrue(got[1] < got[2] < got[3])
        self.assertTrue(all(r.intent.click_intent_track_id is None for r in results))

    def test_a_scroll_pinch_forming_is_not_target_selection(self):
        results = run((40, OPEN), (3, dict(index=0.30, middle=0.35)))
        self.assertEqual(results[-1].intent.target_selection_confidence, 0.0)

    def test_a_fast_moving_hand_is_less_likely_to_be_selecting(self):
        pose = dict(index=0.30, middle=1.2)
        still = run((40, OPEN), (3, pose))[-1].intent.target_selection_confidence
        moving = run((40, OPEN), (3, pose), at=lambda i: (0.1 + 0.015 * i, 0.5))[-1].intent.target_selection_confidence
        self.assertLess(moving, still)


class IncidentalAction(unittest.TestCase):
    AWAY_THEN_BACK = ((5, OPEN), (20, None))

    def test_a_pinch_reading_from_a_hand_just_entering_with_the_head_turned_away_is_flagged(self):
        results = run(*self.AWAY_THEN_BACK, (4, CLICK), head=turned_away)
        self.assertTrue(results[-1].intent.suppress_incidental_action)
        self.assertTrue(results[-1].primary.facts.settling)

    def test_not_with_the_head_facing_or_with_no_head(self):
        for head in (facing, lambda i: None):
            self.assertFalse(run(*self.AWAY_THEN_BACK, (4, CLICK), head=head)[-1].intent.suppress_incidental_action)

    def test_not_for_a_hand_that_has_been_in_view_a_while(self):
        self.assertFalse(run((40, OPEN), (4, CLICK), head=turned_away)[-1].intent.suppress_incidental_action)

    def test_the_flag_only_reports(self):
        steps = (*self.AWAY_THEN_BACK, (30, CLICK), (5, OPEN))
        self.assertEqual([r.commands for r in run(*steps, head=turned_away)], [r.commands for r in run(*steps)])


class Deterministic(unittest.TestCase):
    STEPS = ((20, OPEN), (5, CLICK), (5, OPEN), (8, SCROLL), (5, OPEN))

    def test_the_same_frames_give_the_same_intent(self):
        self.assertEqual([r.intent for r in run(*self.STEPS, head=facing)], [r.intent for r in run(*self.STEPS, head=facing)])

    def test_confidences_stay_between_zero_and_one(self):
        for r in run(*self.STEPS, head=turned_away, at=lambda i: (0.2 + 0.01 * i, 0.5)):
            for name in ("engagement_confidence", "click_confidence", "scroll_confidence", "drag_confidence", "target_selection_confidence"):
                self.assertTrue(0.0 <= getattr(r.intent, name) <= 1.0, name)

    def test_intent_recomputed_from_recorded_derived_signals_matches_the_recording(self):
        """Level 2 replay: derived signals and control states in, the same intent frames out."""
        with tempfile.TemporaryDirectory() as folder:
            pipeline = Pipeline(DISPLAY)
            first = frame(0, OPEN, facing(0))
            recorder = recording.SessionRecorder(Path(folder) / "take", recording.new_manifest("take", first.camera, DISPLAY, {}))
            i = 0
            for count, pose in self.STEPS:
                for _ in range(count):
                    raw = frame(i, pose, facing(i))
                    recorder.frame(raw, pipeline.step(raw))
                    i += 1
            recorder.stall(pipeline.stall(to_ns(10.0 + i / 30 + 0.2)))
            recorder.close()
            pairs = replay.reinterpret(recording.load(Path(folder) / "take"))
        self.assertEqual(len(pairs), i + 1)
        self.assertTrue(any(made.click_confidence > 0 for made, _ in pairs))
        for made, recorded in pairs:
            self.assertEqual(made, recorded)


if __name__ == "__main__":
    unittest.main()
