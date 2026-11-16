"""One cursor, two hands: which hand drives it, and that a handover never leaves a button held."""

import unittest

from v0_harness import CLICK, DT, OPEN, SCROLL, Hands, config, hand, live, pointer, script

R, L = (0.75, 0.5), (0.25, 0.5)  # where the right and left hands sit, as fractions of the screen


def both(right=OPEN, left=OPEN, right_at=R, left_at=L, right_first=True):
    hands = [("Right", hand(at=right_at, **right)), ("Left", hand(at=left_at, **left))]
    return Hands(hands if right_first else hands[::-1])


def right_only(pose=OPEN, at=R):
    return Hands([("Right", hand(at=at, **pose))])


def left_only(pose=OPEN, at=L):
    return Hands([("Left", hand(at=at, **pose))])


def owners(run):
    return [r.intent.pointer_owner_track_id for r in run.results[run.offset:]]


def near(test, got, want):
    test.assertAlmostEqual(got[0], want[0], delta=1.0)
    test.assertAlmostEqual(got[1], want[1], delta=1.0)


class Acquiring(unittest.TestCase):
    def test_the_first_hand_in_view_takes_the_cursor(self):
        run = live(script((5, right_only()), (10, both())))
        self.assertEqual(set(owners(run)), {"hand_0"})
        near(self, run.cursor_at(run.offset + 14), pointer(hand(at=R, **OPEN)))

    def test_the_hand_model_listing_them_the_other_way_round_changes_nothing(self):
        frames = script((5, right_only()), (20, lambda i: both(right_first=i % 2 == 0)))
        run = live(frames)
        self.assertEqual(set(owners(run)), {"hand_0"})
        for frame in range(run.offset + 5, run.offset + 25):
            near(self, run.cursor_at(frame), pointer(hand(at=R, **OPEN)))
        self.assertEqual(run.results[-1].intent.pointer_owner_track_id, "hand_0")

    def test_with_no_hand_nobody_owns_it(self):
        run = live(script((5, right_only()), (20, None)))
        self.assertEqual(owners(run)[-1], None)
        self.assertEqual(owners(run)[5 + 10], "hand_0")  # 0.33 s gone could be a flicker: still the owner


class TheOtherHand(unittest.TestCase):
    def test_its_pinch_is_measured_but_does_nothing(self):
        run = live(script((5, right_only()), (5, both()), (10, both(left=CLICK)), (5, both())), setup="md")
        self.assertEqual(run.of("down", "up", "scroll"), [])
        measured = [r.hands[1].facts.pinched for r in run.results[run.offset:]]
        self.assertEqual(measured, [False] * 11 + [True] * 9 + [False] * 5)
        self.assertEqual(set(run.states[run.offset:]), {"open"})  # the owner's state is what is shown

    def test_its_scroll_pinch_does_nothing(self):
        run = live(script((5, right_only()), (10, lambda i: both(left=SCROLL, left_at=(0.25, 0.3 + 0.03 * i))), (3, both())))
        self.assertEqual(run.of("scroll"), [])
        self.assertTrue(run.results[-4].hands[1].facts.scrolling)

    def test_both_pinching_presses_the_button_once(self):
        run = live(script((5, right_only()), (5, both()), (20, both(right=CLICK, left=CLICK)), (5, both())), setup="md")
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])

    def test_its_movement_does_not_move_the_cursor(self):
        run = live(script((5, right_only()), (20, lambda i: both(left_at=(0.1 + 0.02 * i, 0.5)))))
        for frame in range(run.offset + 5, run.offset + 25):
            near(self, run.cursor_at(frame), pointer(hand(at=R, **OPEN)))

    def test_each_hand_keeps_its_own_gesture_state(self):
        run = live(script((5, right_only()), (5, both()), (6, both(right=SCROLL, left=CLICK))))
        last = run.results[-1]
        self.assertEqual((last.hands[0].facts.scrolling, last.hands[0].facts.pinched), (True, False))
        self.assertEqual((last.hands[1].facts.scrolling, last.hands[1].facts.pinched), (False, True))


class HandingOver(unittest.TestCase):
    GONE = round(config.HAND_GONE_S / DT) + 2  # frames for the owner to count as gone

    def test_the_other_hand_takes_over_once_the_owner_has_really_gone(self):
        run = live(script((5, right_only()), (5, both()), (self.GONE + 5, left_only())))
        got = owners(run)
        self.assertEqual(got[:10], ["hand_0"] * 10)
        self.assertEqual(got[-1], "hand_1")
        waited = (got.index("hand_1") - 9) * DT  # frame 9 is the last one the owner was seen on
        self.assertGreater(waited, config.HAND_GONE_S)
        near(self, run.cursor_at(len(run.results) - 1), pointer(hand(at=L, **OPEN)))
        self.assertIn("handovers 1", run.overlays[-1][0][5])

    def test_the_cursor_does_not_move_while_the_owner_is_briefly_lost(self):
        run = live(script((5, right_only()), (5, both()), (8, left_only()), (5, both())))
        self.assertEqual(set(owners(run)), {"hand_0"})
        for frame in range(run.offset + 10, run.offset + 18):
            self.assertIsNone(run.cursor_at(frame))

    def test_an_owner_that_leaves_mid_drag_lets_go_before_the_other_hand_moves_anything(self):
        held = script((5, right_only()), (5, both()), (20, both(right=CLICK)), (self.GONE + 5, left_only()))
        run = live(held, setup="md")
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        release = run.of("up")[0]
        handover = run.offset + owners(run).index("hand_1")
        self.assertLess(release.frame, handover)
        self.assertEqual([e.kind for e in run.events if e.frame >= handover and e.kind != "move"], [])
        self.assertLessEqual(release.t - held[29][0], config.DRAG_GRACE_S + DT + 1e-6)

    def test_the_new_owner_can_click(self):
        frames = script((5, right_only()), (5, both()), (self.GONE + 5, left_only()), (6, left_only(CLICK)), (4, left_only()))
        run = live(frames)
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        near(self, (run.of("down")[0].x, run.of("down")[0].y), pointer(hand(at=L, **OPEN)))

    def test_a_pinch_the_new_owner_was_already_holding_does_not_click(self):
        frames = script((5, right_only()), (5, both()), (self.GONE + 10, left_only(CLICK)), (5, left_only()))
        run = live(frames, setup="md")
        self.assertEqual(run.of("down", "up"), [])  # the press edge came while it did not own the cursor

    def test_the_first_owner_gets_the_cursor_back_only_when_the_second_has_gone(self):
        frames = script((5, right_only()), (5, both()), (self.GONE + 5, left_only()), (10, both()),
                        (self.GONE + 5, right_only()))
        got = owners(live(frames))
        self.assertEqual(got[10 + self.GONE + 5 + 9], "hand_1")  # the right hand is back, but the left still owns it
        self.assertEqual(got[-1], "hand_0")

    def test_switching_control_off_mid_drag_with_two_hands_releases_once(self):
        frames = script((5, right_only()), (5, both()), (20, both(right=CLICK)), (5, both(right=CLICK)))
        run = live(frames, setup="md", keys={29: "m"})
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertEqual(run.of("up")[0].frame, run.offset + 29)

    def test_quitting_mid_drag_with_two_hands_releases_once(self):
        run = live(script((5, right_only()), (5, both()), (20, both(right=CLICK, left=CLICK))), setup="md")
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])


if __name__ == "__main__":
    unittest.main()
