"""Recorded hand sessions replayed through V0, compared with what V0 produced at the baseline.

The recordings are real landmark data from the V0 recorder (no camera images). Each
scenario is checked two ways: a few plain statements about what must happen, and an exact
match of every button and scroll event against a stored baseline in fixtures/expected.

If a refactor makes one of these fail, assume the refactor is wrong. To accept a deliberate,
measured behaviour change, regenerate the baselines with

    UPDATE_BASELINES=1 .venv/bin/python -m unittest discover -s tests

and say why in the commit.
"""

import json
import os
import unittest
from pathlib import Path

from v0_harness import drop_hand, live, load_recording

EXPECTED = Path(__file__).parent / "fixtures" / "expected"
POSITION_TOLERANCE = 0.5  # pixels


def summarise(run):
    """Every button and scroll event, plus the per-frame gesture state, in a comparable form."""
    actions = [[e.frame - run.offset, e.kind, e.clicks, e.scroll, round(e.x, 2), round(e.y, 2)]
               for e in run.of("down", "up", "scroll")]
    cursor = [[e.frame - run.offset, e.kind, round(e.x, 2), round(e.y, 2)] for e in run.of("move", "drag")]
    return {"states": run.states[run.offset:], "actions": actions, "cursor": cursor}


class Replay(unittest.TestCase):
    def check(self, scenario, run):
        got = summarise(run)
        path = EXPECTED / f"{scenario}.json"
        if os.environ.get("UPDATE_BASELINES"):
            EXPECTED.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(got, separators=(",", ":")) + "\n")
        want = json.loads(path.read_text())
        self.assertEqual(got["states"], want["states"], f"{scenario}: gesture states changed")
        for key, numeric_from in (("actions", 4), ("cursor", 2)):
            self.assertEqual(len(got[key]), len(want[key]), f"{scenario}: number of {key} events changed")
            for g_row, w_row in zip(got[key], want[key]):
                self.assertEqual(g_row[:numeric_from], w_row[:numeric_from], f"{scenario}: {key} event changed")
                for a, b in zip(g_row[numeric_from:], w_row[numeric_from:]):
                    self.assertLessEqual(abs(a - b), POSITION_TOLERANCE, f"{scenario}: {key} position moved: {g_row} vs {w_row}")
        return run

    def test_pointer_normal(self):
        """An open hand moving around at side-on angles: cursor moves, nothing else."""
        for name in ("open_side", "open_front_a"):
            run = self.check(f"pointer_normal__{name}", live(load_recording(name)))
            self.assertEqual(run.of("down", "up", "drag", "scroll"), [], name)
            self.assertEqual(set(run.states[run.offset:]), {"open"}, name)

    def test_single_click(self):
        """One long index pinch, held while the hand rotates: exactly one click."""
        for name in ("index_pinch_front_a", "index_pinch_front_b"):
            run = self.check(f"single_click__{name}", live(load_recording(name)))
            self.assertEqual(run.buttons, [("down", 1), ("up", 1)], name)

    def test_double_click(self):
        """Three pairs of index pinches. Two are quick enough to be double-clicks; one, 0.67 s apart, is not."""
        run = self.check("double_click__index_pinch_side", live(load_recording("index_pinch_side")))
        downs = run.of("down")
        self.assertEqual([d.clicks for d in downs], [1, 1, 1, 2, 1, 2])
        for first, second in ((downs[2], downs[3]), (downs[4], downs[5])):
            self.assertEqual((second.x, second.y), (first.x, first.y))

    def test_double_click_in_real_use(self):
        """Real quick double pinches with drag mode on, with three slow single pinches between them.

        Each double pinch is a click then a double-click on the same spot, and the slow
        pinches stay single clicks: nothing pairs across the gap.
        """
        run = self.check("double_click__double_pinch_drag_mode", live(load_recording("double_pinch_drag_mode"), setup="md"))
        downs = run.of("down")
        self.assertEqual([d.clicks for d in downs], [1, 2, 1, 2, 1, 1, 1, 1, 2])
        for first, second in ((downs[0], downs[1]), (downs[2], downs[3]), (downs[7], downs[8])):
            self.assertEqual((second.x, second.y), (first.x, first.y))
        self.assertEqual(len(run.of("up")), len(downs))

    def test_click_not_scroll(self):
        """Index pinches, front-on and side-on, never start a scroll."""
        for name in ("index_pinch_front_a", "index_pinch_front_b", "index_pinch_side"):
            run = live(load_recording(name))
            self.assertEqual(run.episodes("SCROLL"), 0, name)
            self.assertEqual(run.of("scroll"), [], name)

    def test_scroll_not_click(self):
        """Middle-finger pinches, front-on and side-on, scroll and never click."""
        for name, episodes in (("middle_pinch_side", 3), ("middle_pinch_front_a", 1), ("middle_pinch_front_b", 1)):
            run = self.check(f"scroll_not_click__{name}", live(load_recording(name)))
            self.assertEqual(run.of("down", "up", "drag"), [], name)
            self.assertEqual(run.episodes("SCROLL"), episodes, name)
            self.assertEqual(run.episodes("PINCHED"), 0, name)

    def test_scroll_dropout_grace(self):
        """The hand vanishes twice for 0.15 s in the middle of a held scroll; the scroll carries on."""
        frames = load_recording("middle_pinch_side")
        whole = live(frames)
        broken = drop_hand(drop_hand(frames, 3.50, 3.65), 4.50, 4.65)
        run = self.check("scroll_dropout_grace__middle_pinch_side", live(broken))
        self.assertEqual(run.episodes("SCROLL"), whole.episodes("SCROLL"))
        self.assertEqual(run.of("down", "up"), [])

    def test_scroll_dropout_longer_than_grace(self):
        """The same scroll with the hand gone for 0.5 s does end, and restarts afterwards."""
        frames = load_recording("middle_pinch_side")
        run = self.check("scroll_dropout_long__middle_pinch_side", live(drop_hand(frames, 3.50, 4.00)))
        self.assertEqual(run.episodes("SCROLL"), live(frames).episodes("SCROLL") + 1)

    def test_drag(self):
        """The long held index pinch replayed in drag mode: one press, drag events, one release."""
        for name in ("index_pinch_front_a", "index_pinch_front_b"):
            run = self.check(f"drag__{name}", live(load_recording(name), setup="md"))
            self.assertEqual(run.buttons, [("down", 1), ("up", 1)], name)
            down, up = run.of("down", "up")
            between = [e.kind for e in run.events if down.frame < e.frame < up.frame]
            self.assertEqual(set(between), {"drag"}, name)
            self.assertGreater(len(between), 100, name)

    def test_hand_loss(self):
        """The hand disappears for a second in the middle of that drag: released once the grace period is over, then idle.

        It comes back still pinched, and presses again only once it has settled.
        """
        frames = load_recording("index_pinch_front_a")
        run = self.check("hand_loss__index_pinch_front_a", live(drop_hand(frames, 4.0, 5.0), setup="md"))
        ups = run.of("up")
        self.assertEqual(len(run.of("down")), len(ups))
        first_gone = next(i for i, (t, lm) in enumerate(drop_hand(frames, 4.0, 5.0)) if lm is None)
        self.assertEqual(ups[0].frame - run.offset, first_gone + 7)  # the eighth frame without a hand
        gone = range(run.offset + first_gone + 8, run.offset + first_gone + 25)
        self.assertEqual([e for e in run.events if e.frame in gone], [])
        back = next(i for i, (t, lm) in enumerate(drop_hand(frames, 4.0, 5.0)) if i > first_gone and lm is not None)
        again = run.of("down")[1].frame - run.offset - back
        self.assertEqual(again, 16)  # 0.5 s to settle, then two frames of confirmation

    # The scenarios below are real takes of the action itself, recorded with --record.

    def test_pointing_at_targets(self):
        """16 s of moving the cursor between targets across the screen: cursor moves, nothing else."""
        run = self.check("pointer_normal__pointer_targets", live(load_recording("pointer_targets"), setup="cm"))
        self.assertEqual(run.of("down", "up", "drag", "scroll"), [])
        self.assertEqual(set(run.states[run.offset:]), {"open"})

    def test_hand_coming_into_view(self):
        """The hand enters after 1.8 s away, reading as pinched for its first five frames: no scroll, no click.

        Before the settle time this take sent 586 px of scroll in 0.2 s.
        """
        frames = load_recording("hand_enters")
        self.assertGreater(sum(1 for _, lm in frames if lm is None), 50)
        run = self.check("pointer_normal__hand_enters", live(frames))
        self.assertEqual(run.of("down", "up", "drag", "scroll"), [])
        self.assertEqual(set(run.states[run.offset:]), {"open"})
        self.assertGreater(len(run.of("move")), 50)

    def test_single_clicks_on_targets(self):
        """Nine separate clicks on targets with drag mode on: nine single clicks that stay where they were pressed."""
        run = self.check("single_click__single_clicks_drag_mode", live(load_recording("single_clicks_drag_mode"), setup="md"))
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)] * 9)
        self.assertEqual(run.episodes("SCROLL"), 0)
        downs, ups = run.of("down"), run.of("up")
        for down, up in zip(downs, ups):
            self.assertLess(abs(up.x - down.x) + abs(up.y - down.y), 10)

    def test_scroll_with_hand_travel(self):
        """Five scroll strokes, two one way and three the other, with drag mode on: scrolls and no click."""
        run = self.check("scroll_not_click__scroll_travel", live(load_recording("scroll_travel"), setup="md"))
        self.assertEqual(run.episodes("SCROLL"), 5)
        self.assertEqual(run.of("down", "up", "drag"), [])
        strokes, last = [], None
        for e in run.of("scroll"):
            if last is None or e.frame - last > 5:
                strokes.append(0)
            strokes[-1] += e.scroll
            last = e.frame
        self.assertEqual([s > 0 for s in strokes], [True, True, False, False, False])
        self.assertTrue(all(abs(s) > 1500 for s in strokes), strokes)

    def test_scroll_ending_with_the_index_finger_down(self):
        """Three scroll strokes. The first ends with the index finger still on the thumb as the middle finger lifts.

        V1 clicked there, 0.07 s after the scroll. The index finger never opened in between, so
        it is not a click (docs/experiments/scroll_exit.md).
        """
        run = self.check("scroll_not_click__scroll_ends_index_down", live(load_recording("scroll_ends_index_down")))
        self.assertEqual(run.of("down", "up", "drag"), [])
        self.assertEqual(run.episodes("PINCHED"), 0)
        self.assertEqual(run.episodes("SCROLL"), 3)

    def test_intentional_drag(self):
        """One 7.6 s drag that carries the cursor a quarter of the screen and back: one press, one release."""
        run = self.check("drag__drag_window", live(load_recording("drag_window"), setup="md"))
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        down, up = run.of("down", "up")
        between = [e for e in run.events if down.frame < e.frame < up.frame]
        self.assertEqual({e.kind for e in between}, {"drag"})
        self.assertGreater(max(abs(e.x - down.x) + abs(e.y - down.y) for e in between), 200)

    def test_hand_leaves_mid_drag(self):
        """Two drags, each ended by the hand leaving the frame: each is released once, with no hand in view."""
        frames = load_recording("drag_hand_leaves")
        run = self.check("hand_loss__drag_hand_leaves", live(frames, setup="md"))
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)] * 2)
        for up in run.of("up"):
            self.assertIsNone(frames[up.frame - run.offset][1])
        self.assertEqual(run.episodes("SCROLL"), 0)


if __name__ == "__main__":
    unittest.main()
