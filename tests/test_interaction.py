"""What V0 sends to macOS for each gesture: moves, clicks, double-clicks, drags, scrolls."""

import unittest

import v0_harness as h
from v0_harness import CLICK, DISPLAY_H, DISPLAY_W, LOOSE, OPEN, SCROLL, config, hand, live, pointer, script

A = (0.40, 0.60)


def near(a, b, tol=0.05):
    return a is not None and abs(a[0] - b[0]) < tol and abs(a[1] - b[1]) < tol


def pos(e):
    return (e.x, e.y)


class ControlToggle(unittest.TestCase):
    def test_nothing_is_sent_while_control_is_off(self):
        run = h.run_v0(script((5, hand(**OPEN)), (5, hand(**CLICK)), (5, hand(**SCROLL)), (5, hand(**OPEN))))
        self.assertEqual(run.events, [])
        self.assertIn("PINCHED", run.states)  # gestures are still recognised and shown

    def test_control_starts_off_and_m_turns_it_on(self):
        run = h.run_v0(script((6, hand(**OPEN))), keys={2: "m"})
        self.assertEqual(sorted({e.frame for e in run.events}), [3, 4, 5])

    def test_m_again_turns_it_off(self):
        run = live(script((6, hand(**OPEN))), keys={2: "m"})
        self.assertEqual(max(e.frame for e in run.events), run.offset + 2)

    def test_click_toggle_off_recognises_the_pinch_but_sends_no_click(self):
        still = hand(at=A, **OPEN)
        run = live(script((6, still), (6, hand(at=A, **CLICK))), setup="mc")
        self.assertEqual(run.of("down", "up"), [])
        self.assertIn("PINCHED", run.states)
        self.assertTrue(near(run.cursor_at(run.offset + 11), pointer(still)))


class PointerMovement(unittest.TestCase):
    def test_one_move_per_frame_and_no_buttons(self):
        run = live(script((10, hand(at=A, **OPEN))))
        self.assertEqual([e.kind for e in run.events], ["move"] * 10)

    def test_no_events_while_the_hand_is_out_of_view(self):
        run = live(script((5, hand(**OPEN)), (10, None), (5, hand(**OPEN))))
        gone = range(run.offset + 5, run.offset + 15)
        self.assertEqual([e for e in run.events if e.frame in gone], [])

    def test_hand_returning_points_immediately_without_sliding_from_the_old_spot(self):
        back = hand(at=(0.8, 0.8), **OPEN)
        run = live(script((5, hand(at=(0.2, 0.3), **OPEN)), (3, None), (1, back)))
        self.assertTrue(near(run.cursor_at(run.offset + 8), pointer(back)))


class SingleClick(unittest.TestCase):
    def run_click(self):
        self.still = hand(at=A, **OPEN)
        return live(script((10, self.still), (6, hand(at=A, **CLICK)), (6, self.still)))

    def test_press_and_release_are_sent_together_when_the_pinch_registers(self):
        run = self.run_click()
        frame = run.offset + 11  # second pinched frame
        self.assertEqual([(e.kind, e.clicks) for e in run.events if e.frame == frame],
                         [("move", 0), ("down", 1), ("up", 1), ("move", 0)])
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])  # nothing more on release

    def test_click_lands_where_the_hand_was_pointing(self):
        run = self.run_click()
        down, up = run.of("down", "up")
        self.assertTrue(near(pos(down), pointer(self.still)))
        self.assertEqual(pos(down), pos(up))

    def test_summary_counts_the_click(self):
        self.assertIn("clicks emitted           1   (of which double-clicks: 0)", self.run_click().output)


class ClickPositionStabilisation(unittest.TestCase):
    def test_click_uses_the_cursor_position_from_three_frames_earlier(self):
        # The hand jumps to B on the very frame the pinch begins. The pinch registers one
        # frame later; 0.1 s (3 frames) before that the hand was still at A.
        a, b = hand(at=A, **OPEN), hand(at=(0.70, 0.60), **CLICK)
        run = live(script((10, a), (6, b)))
        self.assertTrue(near(pos(run.of("down")[0]), pointer(a)))

    def test_older_positions_are_not_used(self):
        # Here the hand reached B two frames before pinching, so 0.1 s back it is already
        # on its way to B: the click must not snap back to A.
        a = hand(at=A, **OPEN)
        run = live(script((10, a), (2, hand(at=(0.70, 0.60), **OPEN)), (6, hand(at=(0.70, 0.60), **CLICK))))
        self.assertGreater(run.of("down")[0].x, pointer(a)[0] + 50)

    def test_positions_from_before_a_hand_loss_are_not_used(self):
        # The hand vanishes for one frame and comes back pinching somewhere else. 0.1 s
        # earlier it was at A, but that was before the loss, so the click lands at B.
        a, b = hand(at=A, **OPEN), hand(at=(0.70, 0.60), **CLICK)
        run = live(script((10, a), (1, None), (4, b)))
        self.assertTrue(near(pos(run.of("down")[0]), pointer(b)))

    def test_cursor_holds_still_for_the_whole_pinch_while_the_hand_moves(self):
        a = hand(at=A, **OPEN)
        drift = lambda i: hand(at=(A[0] + 0.01 * i, A[1]), **CLICK)
        run = live(script((10, a), (12, drift)))
        held = [run.cursor_at(run.offset + f) for f in range(11, 22)]
        self.assertTrue(all(near(p, pointer(a)) for p in held), held)

    def test_cursor_jumps_to_the_hand_on_release(self):
        a, b = hand(at=A, **OPEN), hand(at=(0.70, 0.60), **OPEN)
        run = live(script((10, a), (6, hand(at=(0.70, 0.60), **CLICK)), (3, b)))
        self.assertTrue(near(run.cursor_at(run.offset + 16), pointer(b)))


class DoubleClick(unittest.TestCase):
    def pinches(self, gap_frames, second_at=A, third=False):
        a = hand(at=A, **OPEN)
        steps = [(10, a), (4, hand(at=A, **CLICK)), (gap_frames - 4, hand(at=second_at, **OPEN)),
                 (4, hand(at=second_at, **CLICK)), (6, hand(at=second_at, **OPEN))]
        if third:
            steps += [(4, hand(at=second_at, **CLICK)), (6, hand(at=second_at, **OPEN)),
                      (4, hand(at=second_at, **CLICK)), (6, hand(at=second_at, **OPEN))]
        return live(script(*steps))

    def test_second_pinch_soon_after_is_sent_as_a_double_click(self):
        run = self.pinches(gap_frames=9)
        self.assertEqual(run.buttons, [("down", 1), ("up", 1), ("down", 2), ("up", 2)])
        self.assertIn("clicks emitted           2   (of which double-clicks: 1)", run.output)

    def test_second_click_lands_exactly_on_the_first_even_if_the_hand_drifted(self):
        run = self.pinches(gap_frames=9, second_at=(A[0] + 0.08, A[1] + 0.04))
        d1, _, d2, u2 = run.of("down", "up")
        self.assertEqual(d2.clicks, 2)
        self.assertEqual(pos(d2), pos(d1))
        self.assertEqual(pos(u2), pos(d1))

    def test_cursor_is_held_on_the_first_click_spot_during_the_second_pinch(self):
        run = self.pinches(gap_frames=9, second_at=(A[0] + 0.08, A[1]))
        d1, d2 = run.of("down")
        self.assertEqual(run.cursor_at(d2.frame + 1), pos(d1))

    def test_window_is_half_a_second_between_pinch_starts(self):
        self.assertEqual(self.pinches(gap_frames=12).buttons[2], ("down", 2))  # 0.40 s: the slowest recorded double
        self.assertEqual(self.pinches(gap_frames=18).buttons[2], ("down", 1))  # 0.60 s: the quickest recorded non-double

    def test_a_click_then_a_double_pinch_a_second_later_is_a_click_and_a_double_click(self):
        # Select, then open: the earlier click must not pair with the first half of the double pinch.
        still, pinch = hand(at=A, **OPEN), hand(at=A, **CLICK)
        run = live(script((10, still), (4, pinch), (26, still), (4, pinch), (5, still), (4, pinch), (5, still)))
        self.assertEqual([c for k, c in run.buttons if k == "down"], [1, 1, 2])

    def test_second_pinch_too_far_away_is_a_separate_click(self):
        self.assertEqual(self.pinches(9, second_at=(A[0] + 0.10, A[1])).buttons[2], ("down", 2))
        far = self.pinches(9, second_at=(A[0] + 0.14, A[1]))
        self.assertEqual(far.buttons[2], ("down", 1))
        d1, d2 = far.of("down")
        self.assertGreater(d2.x, d1.x + 100)  # and it lands at the new place

    def test_a_third_pinch_starts_a_new_click_and_a_fourth_doubles_it(self):
        run = self.pinches(gap_frames=9, third=True)
        self.assertEqual([c for k, c in run.buttons if k == "down"], [1, 2, 1, 2])


class Drag(unittest.TestCase):
    start = hand(at=A, **OPEN)

    def drag(self, *after, keys=None):
        return live(script((10, self.start), (4, hand(at=A, **CLICK)), *after), setup="md", keys=keys)

    def test_press_on_pinch_and_nothing_else_until_release(self):
        run = self.drag((10, hand(at=A, **CLICK)))
        self.assertEqual(run.buttons[0], ("down", 1))
        self.assertEqual(len(run.of("down")), 1)
        self.assertTrue(near(pos(run.of("down")[0]), pointer(self.start)))

    def test_cursor_follows_the_hand_as_drag_events_while_held(self):
        moved = hand(at=(A[0] + 0.2, A[1] + 0.1), **CLICK)
        run = self.drag((60, moved))
        held = [e for e in run.events if e.frame > run.of("down")[0].frame and e.frame < run.offset + 73]
        self.assertEqual({e.kind for e in held}, {"drag"})
        want = (pointer(self.start)[0] + 0.2 * (DISPLAY_W - 1), pointer(self.start)[1] + 0.1 * (DISPLAY_H - 1))
        self.assertTrue(near(pos(held[-1]), want, tol=1.0), (pos(held[-1]), want))

    def test_opening_the_fingers_releases_once_where_the_drag_ended(self):
        moved = hand(at=(A[0] + 0.2, A[1]), **CLICK)
        run = self.drag((60, moved), (5, hand(at=(A[0] + 0.2, A[1]), **OPEN)))
        ups = run.of("up")
        self.assertEqual(len(ups), 1)
        self.assertEqual(ups[0].frame, run.offset + 75)  # second frame of plainly open fingers
        last_drag = run.of("drag")[-1]
        self.assertTrue(near(pos(ups[0]), pos(last_drag), tol=1.0))

    def test_losing_the_hand_mid_drag_releases_once_after_the_grace_period(self):
        run = self.drag((10, hand(at=A, **CLICK)), (12, None))
        ups = run.of("up")
        self.assertEqual(len(ups), 1)
        self.assertEqual(ups[0].frame, run.offset + 24 + 7)  # the eighth frame without a hand: 0.267 s
        self.assertEqual(run.states[-1], "open")

    def test_a_brief_loss_of_the_hand_does_not_drop_the_drag(self):
        moved = hand(at=(A[0] + 0.2, A[1]), **CLICK)
        run = self.drag((10, hand(at=A, **CLICK)), (5, None), (30, moved), (5, hand(at=(A[0] + 0.2, A[1]), **OPEN)))
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        want = pointer(self.start)[0] + 0.2 * (DISPLAY_W - 1)
        self.assertAlmostEqual(run.of("drag")[-1].x, want, delta=1.0)  # and it carried on to the new place

    def test_a_blurred_reading_mid_drag_does_not_drop_it(self):
        # Three frames reading 0.40, as recorded during a fast drag, then closed again.
        blurred = hand(at=(A[0] + 0.1, A[1]), index=0.40, middle=1.2)
        run = self.drag((10, hand(at=A, **CLICK)), (3, blurred), (20, hand(at=(A[0] + 0.2, A[1]), **CLICK)),
                        (5, hand(at=(A[0] + 0.2, A[1]), **OPEN)))
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertEqual(run.episodes("PINCHED"), 1)

    def test_a_reading_that_stays_slightly_open_ends_the_drag_after_the_grace_period(self):
        loose = hand(at=A, index=0.40, middle=1.2)
        run = self.drag((10, hand(at=A, **CLICK)), (12, loose))
        self.assertEqual(run.of("up")[0].frame, run.offset + 24 + 7)

    def test_a_quick_pinch_in_drag_mode_is_a_click_and_ends_the_moment_it_reads_open(self):
        loose = hand(at=A, index=0.30, middle=1.2)
        run = live(script((10, self.start), (4, hand(at=A, **CLICK)), (3, loose)), setup="md")
        down, up = run.of("down", "up")
        self.assertEqual((down.frame - run.offset, up.frame - run.offset), (11, 14))  # first loose frame

    def test_a_double_pinch_with_small_openings_works_in_drag_mode(self):
        loose = hand(at=A, index=0.30, middle=1.2)
        run = live(script((10, self.start), (4, hand(at=A, **CLICK)), (2, loose), (4, hand(at=A, **CLICK)), (3, loose)),
                   setup="md")
        self.assertEqual(run.buttons, [("down", 1), ("up", 1), ("down", 2), ("up", 2)])

    def test_a_still_hold_only_gets_the_tolerance_once_it_has_lasted_long_enough(self):
        loose = hand(at=A, index=0.30, middle=1.2)
        early = live(script((10, self.start), (10, hand(at=A, **CLICK)), (3, loose)), setup="md")  # held 0.27 s
        self.assertEqual(early.of("up")[0].frame - early.offset, 20)  # ends on the first loose frame
        late = live(script((10, self.start), (14, hand(at=A, **CLICK)), (3, loose), (5, hand(at=A, **CLICK))), setup="md")
        self.assertEqual(len(late.of("down")), 1)  # held 0.40 s: three loose frames no longer end it

    def test_moving_makes_it_a_drag_straight_away(self):
        moved = hand(at=(A[0] + 0.1, A[1]), **CLICK)
        blurred = hand(at=(A[0] + 0.15, A[1]), index=0.40, middle=1.2)
        run = live(script((10, self.start), (3, hand(at=A, **CLICK)), (3, moved), (3, blurred), (6, moved)), setup="md")
        self.assertEqual(len(run.of("down")), 1)
        self.assertEqual(run.episodes("PINCHED"), 1)

    def test_without_drag_mode_a_click_pinch_still_ends_the_moment_it_reads_open(self):
        loose = hand(at=A, index=0.40, middle=1.2)
        run = live(script((10, self.start), (4, hand(at=A, **CLICK)), (3, loose)))
        self.assertEqual(run.states[run.offset + 13:run.offset + 15], ["PINCHED", "open"])

    def test_quitting_mid_drag_releases_once(self):
        run = self.drag((10, hand(at=A, **CLICK)))
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])

    def test_toggling_control_click_or_drag_mid_drag_releases(self):
        for key in "mcd":
            run = self.drag((20, hand(at=A, **CLICK)), keys={20: key})
            ups = run.of("up")
            self.assertEqual((key, len(ups), ups[0].frame), (key, 1, run.offset + 20))

    def test_double_pinch_in_drag_mode_presses_with_click_state_two(self):
        run = self.drag((6, self.start), (6, hand(at=A, **CLICK)), (4, self.start))
        self.assertEqual(run.buttons, [("down", 1), ("up", 1), ("down", 2), ("up", 2)])


class Scroll(unittest.TestCase):
    def scroll(self, travel, frames=60):
        start = hand(at=A, **OPEN)
        return live(script((10, start), (4, hand(at=A, **SCROLL)),
                           (frames, hand(at=(A[0], A[1] + travel), **SCROLL)), (12, hand(at=(A[0], A[1] + travel), **OPEN))))

    def test_hand_down_scrolls_positive_by_the_gain_times_the_travel(self):
        self.assertAlmostEqual(self.scroll(0.10).scroll_total, 0.10 * config.SCROLL_GAIN, delta=1)

    def test_hand_up_scrolls_negative(self):
        self.assertAlmostEqual(self.scroll(-0.10).scroll_total, -0.10 * config.SCROLL_GAIN, delta=1)

    def test_no_clicks_and_one_scroll_episode(self):
        run = self.scroll(0.10)
        self.assertEqual(run.of("down", "up", "drag"), [])
        self.assertEqual(run.episodes("SCROLL"), 1)

    def test_cursor_holds_still_while_scrolling(self):
        run = self.scroll(0.10)
        first = run.states.index("SCROLL")
        last = len(run.states) - 1 - run.states[::-1].index("SCROLL")
        spots = {run.cursor_at(f) for f in range(first + 1, last + 1)}
        self.assertEqual(len(spots), 1)
        self.assertTrue(near(spots.pop(), pointer(hand(at=A, **OPEN))))

    def test_sideways_movement_does_not_scroll(self):
        run = live(script((10, hand(at=A, **OPEN)), (4, hand(at=A, **SCROLL)), (30, hand(at=(A[0] + 0.2, A[1]), **SCROLL))))
        self.assertEqual(run.scroll_total, 0)

    def test_finger_wiggle_without_hand_movement_does_not_scroll(self):
        run = live(script((10, hand(at=A, **OPEN)), (4, hand(at=A, **SCROLL)),
                          (30, hand(at=A, curl=(0, 40), **SCROLL))))
        self.assertEqual(run.scroll_total, 0)

    def test_nothing_is_scrolled_while_control_is_off(self):
        run = h.run_v0(script((10, hand(at=A, **OPEN)), (4, hand(at=A, **SCROLL)),
                              (30, hand(at=(A[0], A[1] + 0.1), **SCROLL))))
        self.assertEqual(run.events, [])
        self.assertIn("SCROLL", run.states)


class ScrollGrace(unittest.TestCase):
    def with_gap(self, gap):
        lower = hand(at=(A[0], A[1] + 0.10), **SCROLL)
        return live(script((10, hand(at=A, **OPEN)), (6, hand(at=A, **SCROLL)), gap, (40, lower)))

    def test_hand_lost_for_less_than_the_grace_period_keeps_the_same_scroll(self):
        run = self.with_gap((5, None))
        self.assertEqual(run.episodes("SCROLL"), 1)
        self.assertAlmostEqual(run.scroll_total, 0.10 * config.SCROLL_GAIN, delta=1)  # movement during the gap still counts

    def test_hand_lost_for_longer_ends_the_scroll(self):
        run = self.with_gap((10, None))
        self.assertEqual(run.episodes("SCROLL"), 2)
        self.assertEqual(run.states[run.offset + 16 + 8], "open")  # 0.267 s after the last good frame

    def test_frames_where_the_pinch_reads_open_do_not_scroll(self):
        open_and_moving = lambda i: hand(at=(A[0], A[1] + 0.02 * (i + 1)), **LOOSE)
        run = self.with_gap((5, open_and_moving))
        gap = range(run.offset + 16, run.offset + 21)
        self.assertEqual([e for e in run.of("scroll") if e.frame in gap], [])
        self.assertEqual(run.episodes("SCROLL"), 1)

    def test_opening_the_fingers_wide_stops_the_scroll_within_two_frames(self):
        away = lambda i: hand(at=(A[0], A[1] + 0.02 * (i + 1)), **OPEN)
        run = live(script((10, hand(at=A, **OPEN)), (6, hand(at=A, **SCROLL)), (10, away)))
        self.assertEqual(run.states[run.offset + 16:run.offset + 18], ["SCROLL", "open"])
        self.assertEqual(run.scroll_total, 0)  # the hand moving away afterwards scrolls nothing

    def test_no_click_slips_out_when_a_scroll_breaks_and_resumes(self):
        run = self.with_gap((10, None))
        self.assertEqual(run.of("down", "up"), [])


if __name__ == "__main__":
    unittest.main()
