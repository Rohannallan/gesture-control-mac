"""However the run ends or is interrupted, no mouse button is left held.

Every case here starts a drag (button down) and then takes away something the loop needs:
the camera, the hand model, or the program itself. Each must post exactly one release.
"""

import os
import signal
import tempfile
import unittest
from pathlib import Path

import v0_harness as h
from v0_harness import CLICK, DT, OPEN, SCROLL, STALL, config, hand, live, script

from gesture_control import recording

A = (0.40, 0.60)
HELD = script((10, hand(at=A, **OPEN)), (20, hand(at=A, **CLICK)))  # 0.67 s held: an established drag


def stalled(after, seconds):
    """The camera delivering nothing for `seconds` once `after` has played, as the loop sees it."""
    ticks = round(seconds / config.CAMERA_STALL_S)
    return [(after[-1][0] + (i + 1) * config.CAMERA_STALL_S, STALL) for i in range(ticks)]


def then(before, *steps):
    return script(*steps, start=before[-1][0] + DT)


class CameraStopsDelivering(unittest.TestCase):
    def test_a_stall_mid_drag_releases_once_when_the_drag_grace_runs_out(self):
        gap = stalled(HELD, 0.8)
        run = live(HELD + gap + then(gap, (10, hand(at=A, **OPEN))), setup="md")
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        waited = run.of("up")[0].t - HELD[-1][0]
        self.assertGreater(waited, config.DRAG_GRACE_S)
        self.assertLessEqual(waited, config.DRAG_GRACE_S + config.CAMERA_STALL_S + 1e-6)

    def test_the_run_carries_on_when_frames_come_back(self):
        gap = stalled(HELD, 0.8)
        after = then(gap, (20, hand(at=A, **OPEN)), (6, hand(at=A, **CLICK)), (6, hand(at=A, **OPEN)))
        run = live(HELD + gap + after, setup="md")
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)] * 2)
        self.assertNotIn("No camera frames", run.output)

    def test_a_stall_shorter_than_the_grace_does_not_drop_the_drag(self):
        gap = stalled(HELD, 0.2)
        run = live(HELD + gap + then(gap, (10, hand(at=A, **CLICK)), (5, hand(at=A, **OPEN))), setup="md")
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertGreater(run.of("up")[0].t, gap[-1][0])  # released by opening the fingers, afterwards

    def test_a_stall_mid_scroll_ends_the_scroll(self):
        scrolling = script((10, hand(at=A, **OPEN)), (10, hand(at=A, **SCROLL)))
        gap = stalled(scrolling, 0.8)
        run = live(scrolling + gap + then(gap, (5, hand(at=A, **OPEN))))
        self.assertEqual(run.states[-1], "open")
        self.assertEqual(run.of("down", "up"), [])

    def test_a_camera_that_never_comes_back_releases_then_stops_the_program(self):
        run = live(HELD + stalled(HELD, 0.4), setup="md")  # nothing after this: the fake camera is dead
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertIn("No camera frames arriving", run.output)
        self.assertIn("=== Metrics summary ===", run.output)  # the normal way out, not a crash
        self.assertIsNone(run.error)

    def test_no_frames_at_all_stops_after_the_give_up_time_without_sending_anything(self):
        run = h.run_v0([])
        self.assertEqual(run.events, [])
        self.assertIn("No camera frames arriving", run.output)

    def test_a_recording_shows_the_stall_between_the_frames(self):
        with tempfile.TemporaryDirectory() as folder:
            gap = stalled(HELD, 0.6)
            h.run_v0(HELD + gap + then(gap, (2, hand(at=A, **OPEN))), argv=["--record", "take"], recordings_dir=folder)
            events = recording.load(Path(folder) / "take").events
        self.assertEqual([type(e).__name__ for e in events], ["Frame"] * 30 + ["Stall"] * 3 + ["Frame"] * 2)
        self.assertTrue(all(e.raw.hands for e in events if isinstance(e, recording.Frame)))


class ProgramEndsMidDrag(unittest.TestCase):
    def ended_by(self, key=None, frames=HELD):
        keys = {len(HELD) - 5: key} if key else None  # well before the "q" the harness presses at the end
        return live(frames, setup="md", keys=keys, expect_error=True)

    def assertReleasedOnce(self, run):
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertIn("=== Metrics summary ===", run.output)  # cleanup ran to the end

    def test_q(self):
        run = self.ended_by()
        self.assertReleasedOnce(run)
        self.assertIsNone(run.error)

    def test_ctrl_c(self):
        def ctrl_c():
            raise KeyboardInterrupt

        run = self.ended_by(ctrl_c)
        self.assertReleasedOnce(run)
        self.assertLess(len(run.states), len(HELD))  # it really did stop early
        self.assertIsNone(run.error)  # a normal way to quit: no traceback

    def test_kill_and_closing_the_terminal_window(self):
        for stop in (signal.SIGTERM, signal.SIGHUP):
            before = signal.getsignal(stop)
            run = self.ended_by(lambda: os.kill(os.getpid(), stop))
            self.assertReleasedOnce(run)
            self.assertIsInstance(run.error, SystemExit, stop)
            self.assertEqual(run.error.code, 0)
            self.assertIs(signal.getsignal(stop), before)  # the handler is ours only while the loop runs

    def test_an_error_in_the_loop_releases_and_is_still_reported(self):
        crash = RuntimeError("hand model failed")
        run = self.ended_by(frames=HELD + then(HELD, (1, crash)))
        self.assertReleasedOnce(run)
        self.assertIs(run.error, crash)  # not swallowed

    def test_the_release_comes_before_the_rest_of_the_cleanup(self):
        source = (Path(h.ROOT) / "gesture_control" / "app.py").read_text()
        cleanup = source[source.index("    finally:"):]
        self.assertLess(cleanup.index("pipeline.shutdown()"), cleanup.index("recorder.close()"))
        self.assertLess(cleanup.index("pipeline.shutdown()"), cleanup.index("cap.release()"))


if __name__ == "__main__":
    unittest.main()
