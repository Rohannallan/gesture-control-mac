"""The hand without the cursor can scroll, and only scroll, while the owner keeps everything.

Scripted two-hand sessions through the real app loop. The right hand comes into view first
and so owns the cursor, unless a test says otherwise.
"""

import tempfile
import unittest
from pathlib import Path

import numpy as np

import v0_harness as h
from v0_harness import CLICK, DT, OPEN, SCROLL, Hands, config, hand, live, pointer, script

from gesture_control import recording, replay
from gesture_control.gestures import GestureFacts
from gesture_control.interaction import (
    NO_PERMISSIONS,
    OWNER_PERMISSIONS,
    SECONDARY_PERMISSIONS,
    Drag,
    InteractionController,
    Move,
    Press,
    Release,
    Scroll,
)
from gesture_control.mapping import Display
from gesture_control.signals import IntentFrame, decode, encode

R, L = (0.75, 0.5), (0.25, 0.5)
GONE = round(config.HAND_GONE_S / DT) + 2  # frames for a hand to count as gone
BOTH_DOWN = dict(index=0.10, middle=0.15)  # scrolling with the index finger resting on the thumb too
INDEX_STILL_DOWN = dict(index=0.10, middle=1.2)


def stroke(at=L, step=0.02):
    """Where a hand is on frame i of a scroll stroke: moving steadily down the screen."""
    return lambda i: (at[0], at[1] - 0.2 + step * i)


def both(right=OPEN, left=OPEN, right_at=R, left_at=L):
    return Hands([("Right", hand(at=right_at, **right)), ("Left", hand(at=left_at, **left))])


def right_only(pose=OPEN, at=R):
    return Hands([("Right", hand(at=at, **pose))])


def left_only(pose=OPEN, at=L):
    return Hands([("Left", hand(at=at, **pose))])


def owners(run):
    return [r.intent.pointer_owner_track_id for r in run.results[run.offset:]]


def sources(run):
    return [r.intent.active_scroll_source_track_id for r in run.results[run.offset:]]


def episodes(values):
    """The values with repeats collapsed."""
    return [v for i, v in enumerate(values) if i == 0 or v != values[i - 1]]


START = (5, right_only()), (5, both())  # the right hand takes the cursor, then the left joins it


class Permissions(unittest.TestCase):
    """The controller on its own: the same gestures, three sets of permissions."""

    display = Display(0.0, 0.0, 1000.0, 800.0)
    OPEN_ = GestureFacts(1.0, 1.2, False, False, False, True)
    PINCH = GestureFacts(0.1, 1.2, True, False, False, False)
    SCROLLING = GestureFacts(1.0, 0.15, False, True, True, False)

    def kinds(self, permissions, drag=True):
        c = InteractionController(self.display)
        c.set_permissions(permissions)
        c.drag, out, t = drag, [], 10.0
        frames = [(self.OPEN_, 0.5)] * 3 + [(self.PINCH, 0.5 + 0.02 * i) for i in range(15)] + [(self.OPEN_, 0.8)] * 3 \
            + [(self.SCROLLING, 0.5 + 0.02 * i) for i in range(10)] + [(self.OPEN_, 0.7)] * 2
        for facts, y in frames:
            commands, _ = c.update(facts, np.array([0.5, y]), t)
            out += commands
            t += DT
        return {type(command) for command in out}

    def test_the_owner_may_do_everything(self):
        self.assertEqual(self.kinds(OWNER_PERMISSIONS), {Move, Press, Drag, Release, Scroll})

    def test_the_other_hand_may_only_scroll(self):
        self.assertEqual(self.kinds(SECONDARY_PERMISSIONS), {Scroll})
        self.assertEqual(SECONDARY_PERMISSIONS, type(SECONDARY_PERMISSIONS)(
            can_move_pointer=False, can_click=False, can_drag=False, can_scroll=True))

    def test_with_control_off_nothing_is_sent(self):
        self.assertEqual(self.kinds(NO_PERMISSIONS), set())

    def test_taking_permissions_away_lets_go_of_a_held_button(self):
        c = InteractionController(self.display)
        c.set_permissions(OWNER_PERMISSIONS)
        c.drag = True
        for i, facts in enumerate([self.OPEN_, self.OPEN_, self.PINCH, self.PINCH]):
            c.update(facts, np.array([0.5, 0.5]), 10.0 + i * DT)
        self.assertTrue(c.holding)
        self.assertEqual([type(x) for x in c.set_permissions(SECONDARY_PERMISSIONS)], [Release])
        self.assertEqual(c.set_permissions(SECONDARY_PERMISSIONS), [])  # and only once


class SecondaryScrolls(unittest.TestCase):
    def test_the_other_hand_scrolls_while_the_owner_moves_the_cursor(self):
        frames = script(*START, (20, lambda i: both(left=SCROLL, right_at=(0.5 + 0.01 * i, 0.5), left_at=stroke()(i))), (5, both()))
        run = live(frames)
        scrolls = run.of("scroll")
        self.assertGreater(len(scrolls), 10)
        self.assertTrue(all(e.scroll > 0 for e in scrolls))  # one direction: the hand moved one way
        self.assertEqual(set(owners(run)), {"hand_0"})
        self.assertEqual(episodes(sources(run)), [None, "hand_1", None])
        for i in range(12, 30):  # and the cursor kept following the owner throughout
            got, want = run.cursor_at(run.offset + i), pointer(hand(at=(0.5 + 0.01 * (i - 10), 0.5), **OPEN))
            self.assertAlmostEqual(got[0], want[0], delta=12)  # the smoothing filter trails a moving hand a little
        self.assertGreater(run.cursor_at(run.offset + 29)[0], run.cursor_at(run.offset + 12)[0] + 100)

    def test_it_scrolls_as_far_as_the_owner_would_have_for_the_same_movement(self):
        second = live(script(*START, (20, lambda i: both(left=SCROLL, left_at=stroke()(i))), (5, both())))
        owner = live(script((10, right_only()), (20, lambda i: right_only(SCROLL, stroke(R)(i))), (5, right_only())))
        self.assertEqual(second.scroll_total, owner.scroll_total)
        self.assertEqual([e.scroll for e in second.of("scroll")], [e.scroll for e in owner.of("scroll")])

    def test_roles_follow_ownership_not_left_and_right(self):
        frames = script((5, left_only()), (5, both()), (20, lambda i: both(right=SCROLL, right_at=stroke(R)(i))), (5, both()))
        run = live(frames)
        self.assertEqual(set(owners(run)), {"hand_0"})
        self.assertEqual(run.results[-1].primary.track_id, "hand_0")
        self.assertEqual(episodes(sources(run)), [None, "hand_1", None])
        self.assertGreater(run.scroll_total, 0)

    def test_scrolling_never_takes_the_cursor(self):
        frames = script(*START, *[(12, lambda i: both(left=SCROLL, left_at=stroke()(i))), (6, both())] * 3)
        run = live(frames)
        self.assertEqual(set(owners(run)), {"hand_0"})
        self.assertIn("handovers 0", run.overlays[-1][0][5])
        self.assertIn("second hand 3", run.overlays[-1][0][5])

    def test_its_click_and_drag_still_do_nothing(self):
        held = (20, lambda i: both(left=CLICK, left_at=(0.25 + 0.01 * i, 0.5)))  # a pinch held and moved: a drag, if it were allowed
        run = live(script(*START, held, (5, both())), setup="md")
        self.assertEqual(run.of("down", "up", "drag", "scroll"), [])
        self.assertTrue(run.results[run.offset + 20].hands[1].facts.pinched)  # recognized, and recorded as such

    def test_with_control_off_it_does_not_scroll(self):
        run = h.run_v0(script(*START, (20, lambda i: both(left=SCROLL, left_at=stroke()(i)))))
        self.assertEqual(run.events, [])
        self.assertEqual(set(r.intent.active_scroll_source_track_id for r in run.results), {None})

    def test_switching_control_off_stops_it_at_once(self):
        frames = script(*START, (20, lambda i: both(left=SCROLL, left_at=stroke()(i))))
        run = live(frames, keys={18: "m"})
        self.assertEqual([e for e in run.events if e.frame > run.offset + 18], [])
        self.assertGreater(len(run.of("scroll")), 3)

    def test_the_preview_says_which_hand_is_scrolling(self):
        run = live(script(*START, (10, lambda i: both(left=SCROLL, left_at=stroke()(i)))))
        self.assertIn("scroll by hand_1", run.overlays[-1][0][5])
        self.assertIn("scroll by -", run.overlays[run.offset + 8][0][5])


class OwnerUnchanged(unittest.TestCase):
    def test_the_owners_scroll_is_what_it_was_with_an_idle_second_hand_in_view(self):
        alone = live(script((10, right_only()), (20, lambda i: right_only(SCROLL, stroke(R)(i))), (5, right_only())))
        watched = live(script(*START, (20, lambda i: both(right=SCROLL, right_at=stroke(R)(i))), (5, both())))
        self.assertEqual([(e.kind, e.frame, e.x, e.y, e.scroll) for e in watched.events],
                         [(e.kind, e.frame, e.x, e.y, e.scroll) for e in alone.events])
        self.assertEqual(episodes(sources(watched)), [None, "hand_0", None])

    def test_the_owners_clicks_are_unchanged_while_the_other_hand_scrolls_now_and_then(self):
        def right(i):
            return CLICK if i % 20 in (8, 9, 10, 11) else OPEN

        def left(i):
            return SCROLL if 5 <= i % 25 < 17 else OPEN

        n = 80
        plain = live(script((10, right_only()), (n, lambda i: right_only(right(i)))))
        busy = live(script(*START, (n, lambda i: both(right=right(i), left=left(i), left_at=stroke()(i % 25)))))
        self.assertEqual(plain.buttons, [("down", 1), ("up", 1)] * 4)
        self.assertEqual([(e.kind, e.frame, e.x, e.y, e.clicks) for e in busy.of("down", "up")],
                         [(e.kind, e.frame, e.x, e.y, e.clicks) for e in plain.of("down", "up")])
        self.assertGreater(len(busy.of("scroll")), 10)

    def test_the_owner_can_drag_while_the_other_hand_scrolls(self):
        frames = script(*START, (10, both(right=CLICK)),
                        (20, lambda i: both(right=CLICK, left=SCROLL, right_at=(0.75 - 0.01 * i, 0.5), left_at=stroke()(i))),
                        (5, both(right_at=(0.55, 0.5))))
        run = live(frames, setup="md")
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        down, up = run.of("down", "up")
        during = [e.kind for e in run.events if down.frame < e.frame < up.frame]
        self.assertEqual(set(during), {"drag", "scroll"})
        self.assertGreater(during.count("scroll"), 10)
        self.assertGreater(during.count("drag"), 25)  # one on every frame: the drag was never interrupted


class OneScrollAtATime(unittest.TestCase):
    def test_both_starting_together_is_the_owners_scroll_alone(self):
        together = live(script(*START, (20, lambda i: both(right=SCROLL, left=SCROLL, right_at=stroke(R)(i), left_at=stroke(L, 0.03)(i))),
                               (5, both())))
        alone = live(script((10, right_only()), (20, lambda i: right_only(SCROLL, stroke(R)(i))), (5, right_only())))
        self.assertEqual([e.scroll for e in together.of("scroll")], [e.scroll for e in alone.of("scroll")])  # not added, not doubled
        self.assertEqual(episodes(sources(together)), [None, "hand_0", None])

    def test_never_more_than_one_scroll_event_a_frame(self):
        frames = script(*START, (30, lambda i: both(right=SCROLL if i > 8 else OPEN, left=SCROLL,
                                                    right_at=stroke(R)(i), left_at=stroke(L, 0.015)(i))), (5, both()))
        run = live(frames)
        per_frame = {}
        for e in run.of("scroll"):
            per_frame[e.frame] = per_frame.get(e.frame, 0) + 1
        self.assertEqual(set(per_frame.values()), {1})

    def test_the_hand_that_started_keeps_the_scroll_until_it_stops(self):
        steps = (*START,
                 (10, lambda i: both(left=SCROLL, left_at=stroke()(i))),  # the second hand starts
                 (10, lambda i: both(right=SCROLL, left=SCROLL, right_at=stroke(R, -0.02)(i), left_at=stroke()(10 + i))),  # the owner joins in, the other way
                 (10, lambda i: both(right=SCROLL, right_at=stroke(R, -0.02)(10 + i))),  # the second hand lets go
                 (5, both()))
        run = live(script(*steps))
        self.assertEqual(episodes(sources(run)), [None, "hand_1", "hand_0", None])  # one clean change, when the first one ended
        joined = [e.scroll for e in run.of("scroll") if run.offset + 20 <= e.frame < run.offset + 30]
        self.assertTrue(joined and all(v > 0 for v in joined))  # the owner's opposite stroke was not mixed in
        after = [e.scroll for e in run.of("scroll") if e.frame >= run.offset + 33]
        self.assertTrue(after and all(v < 0 for v in after))

    def test_a_blurred_frame_does_not_hand_the_scroll_to_the_other_hand(self):
        """The second hand's pinch reads open for 0.1 s just as the owner starts to scroll. Its
        scroll is still alive inside its grace period, so it is still the source."""
        loose = dict(index=1.0, middle=0.60)
        steps = (*START, (8, lambda i: both(left=SCROLL, left_at=stroke()(i))),
                 (3, lambda i: both(left=loose, right=SCROLL, left_at=stroke()(8 + i))),
                 (8, lambda i: both(left=SCROLL, right=SCROLL, left_at=stroke()(11 + i))), (5, both()))
        self.assertEqual(episodes(sources(live(script(*steps)))), [None, "hand_1", None])


class HandsComingAndGoing(unittest.TestCase):
    def test_the_second_hand_vanishing_ends_its_scroll_and_touches_nothing_else(self):
        steps = (*START, (10, both(right=CLICK)),
                 (10, lambda i: both(right=CLICK, left=SCROLL, left_at=stroke()(i))),
                 (20, right_only(CLICK)), (5, right_only()))
        run = live(script(*steps), setup="md")
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertEqual(run.of("up")[0].frame, run.offset + 51)  # by the owner opening its fingers, at the end (two open frames)
        self.assertEqual(set(owners(run)), {"hand_0"})
        gone_at = run.offset + 30
        self.assertEqual([e for e in run.of("scroll") if e.frame >= gone_at], [])
        ended = sources(run).index(None, 22)
        self.assertLessEqual((ended - 30) * DT, config.SCROLL_GRACE_S + DT)

    def test_the_owner_vanishing_mid_drag_releases_once_and_the_scrolling_hand_does_not_change_role(self):
        steps = (*START, (10, both(right=CLICK)),
                 (10, lambda i: both(right=CLICK, left=SCROLL, left_at=stroke()(i))),
                 (GONE + 10, lambda i: left_only(SCROLL, stroke(L, 0.005)(10 + i))),  # the owner is gone; the scroll goes on
                 (6, left_only()), (6, left_only()))
        run = live(script(*steps), setup="md")
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])  # one release, no second, no click
        release = run.of("up")[0]
        self.assertLessEqual(release.t - script(*steps)[29][0], config.DRAG_GRACE_S + DT + 1e-6)
        got, src = owners(run), sources(run)
        scroll_ends = len(src) - 1 - src[::-1].index("hand_1")
        self.assertTrue(all(o in ("hand_0", None) for o in got[:scroll_ends + 1]))  # never hand_1 while it scrolls
        self.assertIn(None, got[30:scroll_ends + 1])  # the old owner did time out
        self.assertEqual(got[-1], "hand_1")  # and the scroll over, it takes the cursor
        self.assertEqual(src[30 + GONE + 5], "hand_1")  # still scrolling, with no owner at all
        self.assertGreater(len([e for e in run.of("scroll") if e.frame > run.offset + 30 + GONE]), 3)

    def test_a_hand_that_scrolled_then_takes_the_cursor_does_not_click_until_its_index_finger_opens(self):
        steps = (*START, (10, lambda i: both(left=BOTH_DOWN, left_at=stroke()(i))),  # scrolls with the index down too
                 (5, both(left=INDEX_STILL_DOWN)),  # the scroll is over; the index finger has not moved
                 (GONE + 5, left_only(INDEX_STILL_DOWN)),  # the owner leaves; this hand takes over, still pinched
                 (10, left_only(INDEX_STILL_DOWN)))
        run = live(script(*steps))
        self.assertEqual(owners(run)[-1], "hand_1")
        self.assertEqual(run.of("down", "up"), [])
        opened = live(script(*steps, (3, left_only()), (6, left_only(CLICK)), (4, left_only())))
        self.assertEqual(opened.buttons, [("down", 1), ("up", 1)])  # and once it has opened, it clicks as usual

    def test_the_owner_coming_back_while_the_other_hand_scrolls_keeps_the_cursor(self):
        steps = (*START, (10, lambda i: both(left=SCROLL, left_at=stroke()(i))),
                 (8, lambda i: left_only(SCROLL, stroke()(10 + i))),  # 0.27 s: a flicker, not a departure
                 (10, lambda i: both(left=SCROLL, left_at=stroke()(18 + i))), (5, both()))
        run = live(script(*steps))
        self.assertEqual(set(owners(run)), {"hand_0"})
        self.assertEqual(episodes(sources(run)), [None, "hand_1", None])


class RecordedAndReplayed(unittest.TestCase):
    STEPS = (*START, (10, lambda i: both(left=SCROLL, left_at=stroke()(i))),
             (10, lambda i: both(right=SCROLL, left=SCROLL, right_at=stroke(R, -0.02)(i), left_at=stroke()(10 + i))),
             (10, lambda i: both(right=SCROLL, right_at=stroke(R, -0.02)(10 + i))), (5, both()),
             (GONE + 8, left_only()), (6, left_only(CLICK)), (4, left_only()))

    def record(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        frames = script(*self.STEPS)
        lead = [(frames[0][0] - DT, None)]
        run = h.run_v0(lead + frames, keys={0: "m"}, argv=["--record", "take"], recordings_dir=self.dir.name)
        return run, recording.load(Path(self.dir.name) / "take")

    def test_the_recording_says_which_hand_was_the_scroll_source_on_every_frame(self):
        run, take = self.record()
        written = [f.recorded["intent"]["active_scroll_source_track_id"] for f in take.events if isinstance(f, recording.Frame)]
        self.assertEqual(written, [r.intent.active_scroll_source_track_id for r in run.results])
        self.assertEqual(episodes(written), [None, "hand_1", "hand_0", None])
        both_scrolling = [f for f in take.events if isinstance(f, recording.Frame)
                          and all(row["scrolling"] for row in f.recorded["control"])]
        self.assertGreater(len(both_scrolling), 5)  # each hand's own scroll is on record beside the choice

    def test_a_replay_reproduces_the_source_and_every_scroll(self):
        run, take = self.record()
        steps = replay.replay(take)
        self.assertEqual(replay.differences(steps), [])
        replayed = [c.pixels for s in steps for c in s.commands if isinstance(c, Scroll)]
        self.assertEqual(replayed, [e.scroll for e in run.of("scroll")])
        self.assertEqual([s.result.intent.active_scroll_source_track_id for s in steps if s.result],
                         [r.intent.active_scroll_source_track_id for r in run.results])
        self.assertEqual(replay.replay(take)[10].result, steps[10].result)  # and again, the same

    def test_intent_recomputed_from_derived_signals_keeps_the_source(self):
        _, take = self.record()
        pairs = replay.reinterpret(take)
        self.assertTrue(any(made.active_scroll_source_track_id == "hand_1" for made, _ in pairs))
        for made, recorded in pairs:
            self.assertEqual(made, recorded)

    def test_scroll_intent_names_the_hand_whose_scroll_is_sent(self):
        run, _ = self.record()
        for r in run.results:
            source = r.intent.active_scroll_source_track_id
            if source is not None:
                self.assertEqual(r.intent.scroll_intent_track_id, source)
                if next(hand for hand in r.hands if hand.track_id == source).facts.scroll_live:
                    self.assertGreater(r.intent.scroll_confidence, 0.0)  # read from that hand's pinch, not the owner's

    def test_a_recording_made_before_this_field_existed_still_loads(self):
        run, _ = self.record()
        old = encode(run.results[-1].intent)
        del old["active_scroll_source_track_id"]
        self.assertIsNone(decode(IntentFrame, old).active_scroll_source_track_id)

    def test_a_recording_made_before_this_field_existed_still_verifies(self):
        _, take = self.record()
        for event in take.events:
            if getattr(event, "recorded", None):
                del event.recorded["intent"]["active_scroll_source_track_id"]
        self.assertEqual(replay.differences(replay.replay(take)), [])


if __name__ == "__main__":
    unittest.main()
