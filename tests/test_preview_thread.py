"""The cursor is worked out on its own thread and never waits for the preview window.

Behind a full-screen game, showing a preview frame and reading the keys took about 95 ms
(experiments/loop_timing.py), and while both ran in one loop the cursor moved about 7 times a
second. These check the hand-over between the two threads, and that a stuck preview leaves
the cursor moving.
"""

import threading
import time
import unittest

import v0_harness as h
from v0_harness import OPEN, hand, script

from gesture_control.app import LatestPreview


class HandOver(unittest.TestCase):
    def test_publishing_never_waits(self):
        preview = LatestPreview()
        started = time.perf_counter()
        for i in range(100):
            preview.publish(i)
        self.assertLess(time.perf_counter() - started, 0.05)

    def test_the_preview_gets_the_newest_frame_and_skips_the_rest(self):
        preview = LatestPreview()
        for i in range(5):
            preview.publish(i)
        self.assertEqual(preview.take(0.01), 4)
        self.assertIsNone(preview.take(0.01))  # each frame is shown once

    def test_with_nothing_new_it_gives_up_after_the_timeout(self):
        started = time.perf_counter()
        self.assertIsNone(LatestPreview().take(0.05))
        self.assertGreaterEqual(time.perf_counter() - started, 0.04)

    def test_closing_wakes_a_waiting_preview(self):
        preview = LatestPreview()
        threading.Timer(0.02, preview.close).start()
        started = time.perf_counter()
        self.assertIsNone(preview.take(5.0))
        self.assertLess(time.perf_counter() - started, 1.0)
        self.assertTrue(preview.closed)


class StuckPreview(unittest.TestCase):
    def test_the_cursor_keeps_moving_while_the_preview_is_stuck(self):
        sweep = script((1, None), (40, lambda i: hand(at=(0.2 + 0.015 * i, 0.5), **OPEN)))
        # The shortcut turns control on as frame 1 arrives; the first preview update then
        # takes half a second, far longer than the 41 frames take to process.
        run = h.run_v0(sweep, shortcut=(0,), stuck_preview_s=0.5)
        moves = [e for e in run.events if e.kind == "move"]
        self.assertGreaterEqual(len({e.frame for e in moves}), 35)  # a move for nearly every frame
        self.assertLessEqual(len(run.overlays), 2)  # while the preview showed at most a couple
        self.assertGreater(moves[-1].x, moves[0].x)  # and the cursor followed the hand

    def test_quitting_with_the_preview_stuck_still_cleans_up(self):
        run = h.run_v0(script((10, hand(**OPEN))), shortcut=(0,), stuck_preview_s=0.1)
        self.assertTrue(run.hotkey_closed)
        self.assertIn("Metrics summary", run.output)


if __name__ == "__main__":
    unittest.main()
