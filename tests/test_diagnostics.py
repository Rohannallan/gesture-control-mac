"""The debug view: enough on the preview to tell which stage a failure is in."""

import re
import tempfile
import unittest

import numpy as np

import v0_harness as h
from v0_harness import CLICK, DT, LOOSE, OPEN, SCROLL, STALL, config, hand, live, script

from gesture_control import diagnostics
from gesture_control.gestures import GestureFacts

A = (0.40, 0.60)


def modes(run):
    """The mode shown on each frame, with repeats collapsed."""
    seen = []
    for lines, _ in run.overlays[run.offset:]:
        name = next(line for line in lines if line.startswith("mode ")).split("   ")[0][5:]
        if not seen or seen[-1] != name:
            seen.append(name)
    return seen


def line(run, start, frame=-1):
    return next(text for text in run.overlays[frame][0] if text.startswith(start))


class Mode(unittest.TestCase):
    def test_names(self):
        nan = float("nan")
        open_, pinch = GestureFacts(1.0, 1.2, False, False, False, True), GestureFacts(0.1, 1.2, True, False, False, False)
        cases = [
            (open_, True, False, False, "point"),
            (GestureFacts(1.0, 1.2, False, False, False, True, settling=True), True, False, False, "settling (just came into view)"),
            (GestureFacts(nan, nan, False, False, False, False), False, False, False, "no hand"),
            (pinch, True, False, False, "PINCH"),
            (pinch, True, True, False, "HOLD"),
            (pinch, True, True, True, "DRAG"),
            (pinch, False, True, True, "DRAG kept (no hand)"),
            (GestureFacts(1.0, 0.15, False, True, True, False), True, False, False, "SCROLL"),
            (GestureFacts(1.0, 0.60, False, True, False, False), True, False, False, "SCROLL kept (reads open)"),
            (GestureFacts(1.0, 0.15, False, True, False, False), False, False, False, "SCROLL kept (no hand)"),
        ]
        for facts, hand_seen, holding, dragging, want in cases:
            self.assertEqual(diagnostics.mode(facts, hand_seen, holding, dragging), want)


class ModeOnThePreview(unittest.TestCase):
    start = (10, hand(at=A, **OPEN))

    def test_a_drag_reads_point_hold_drag_point(self):
        run = live(script(self.start, (20, hand(at=A, **CLICK)), (5, hand(at=A, **OPEN))), setup="md")
        self.assertEqual(modes(run), ["point", "HOLD", "DRAG", "point"])

    def test_a_pinch_with_control_off_is_seen_but_holds_nothing(self):
        run = h.run_v0(script(self.start, (6, hand(at=A, **CLICK)), (3, hand(at=A, **OPEN))))
        run.offset = 0
        self.assertEqual(modes(run), ["point", "PINCH", "point"])

    def test_a_scroll_kept_alive_says_why(self):
        run = live(script(self.start, (6, hand(at=A, **SCROLL)), (3, hand(at=A, **LOOSE)), (3, None), (3, hand(at=A, **SCROLL))))
        self.assertEqual(modes(run), ["point", "SCROLL", "SCROLL kept (reads open)", "SCROLL kept (no hand)", "SCROLL"])

    def test_a_hand_that_has_just_come_into_view_reads_settling(self):
        run = live(script(self.start, (20, None), (20, hand(at=A, **OPEN))))
        self.assertEqual(modes(run), ["point", "no hand", "settling (just came into view)", "point"])


class StatusLines(unittest.TestCase):
    def test_each_stage_has_its_line(self):
        run = live(script((10, hand(at=A, **OPEN))))
        starts = [text.split()[0] for text in run.overlays[-1][0]]
        self.assertEqual(starts, ["camera", "hand", "index", "mode", "pointer", "tracks", "head", "intent", "[m]"])

    def test_camera_and_processing_rates_are_shown_separately(self):
        run = live(script((10, hand(at=A, **OPEN))))
        self.assertEqual(line(run, "camera"), "camera 30.0 fps   processed 30.0 fps   skipped 0   stalls 0")

    def test_the_pinch_readings_are_shown_against_the_thresholds_in_force(self):
        run = live(script((10, hand(at=A, index=0.31, middle=0.87))))
        self.assertEqual(line(run, "index"), "index 0.31 (click <0.22)   middle 0.87 (scroll <0.30, click >0.55)")
        self.assertIn(f"<{config.PINCH_ENTER:.2f}", line(run, "index"))

    def test_the_position_sent_is_the_one_macos_was_given(self):
        run = live(script((10, hand(at=A, **OPEN))))
        last = run.of("move")[-1]
        sent = re.search(r"sent \(\s*(\d+),\s*(\d+)\)", line(run, "pointer"))
        self.assertEqual((int(sent[1]), int(sent[2])), (round(last.x), round(last.y)))

    def test_raw_and_filtered_differ_while_the_hand_moves_and_agree_at_rest(self):
        moving = live(script((10, lambda i: hand(at=(0.2 + 0.03 * i, 0.5), **OPEN))))
        still = live(script((40, hand(at=A, **OPEN))))

        def raw_and_filtered(run):
            found = re.search(r"raw \(\s*(\d+),\s*(\d+)\)\s+filtered \(\s*(\d+),\s*(\d+)\)", line(run, "pointer"))
            return (int(found[1]), int(found[2])), (int(found[3]), int(found[4]))

        raw, filtered = raw_and_filtered(moving)
        self.assertGreater(raw[0], filtered[0])  # the filter trails a moving hand
        raw, filtered = raw_and_filtered(still)
        self.assertEqual(raw, filtered)

    def test_nothing_to_point_with_when_there_is_no_hand(self):
        run = live(script((5, hand(at=A, **OPEN)), (12, None)))
        self.assertIn("raw (   -,   -)  filtered (   -,   -)", line(run, "pointer"))
        self.assertTrue(line(run, "hand").startswith("hand no "))

    def test_the_toggles_show_their_state(self):
        run = live(script((6, hand(at=A, **OPEN))), setup="mcd")
        self.assertTrue(line(run, "[m]").startswith("[m] control ON   [c] click off   [d] drag ON"))

    def test_camera_stalls_are_counted(self):
        frames = script((10, hand(at=A, **OPEN)))
        gap = [(frames[-1][0] + 0.2 * (i + 1), STALL) for i in range(2)]
        run = live(frames + gap + script((3, hand(at=A, **OPEN)), start=gap[-1][0] + DT))
        self.assertIn("stalls 2", line(run, "camera"))
        self.assertIn("2 stalls", run.output)  # and in the summary printed on quit

    def test_recording_is_stated_only_while_recording(self):
        plain = live(script((4, hand(at=A, **OPEN))))
        self.assertFalse(any(text.startswith("REC") for text in plain.overlays[-1][0]))
        with tempfile.TemporaryDirectory() as folder:
            run = h.run_v0(script((4, hand(at=A, **OPEN))), argv=["--record", "take"], recordings_dir=folder)
        self.assertEqual(run.overlays[-1][0][-1], "REC take: 4 frames")


class Banner(unittest.TestCase):
    def test_control_off_then_on(self):
        run = h.run_v0(script((6, hand(at=A, **OPEN))), keys={2: "m"})
        texts = [banner[0] for _, banner in run.overlays]
        self.assertEqual(texts, ["MOUSE CONTROL OFF"] * 3 + ["MOUSE CONTROL ON"] * 3)

    def test_on_without_accessibility_permission_says_events_go_nowhere(self):
        self.assertEqual(diagnostics.control_banner(True, events_allowed=False)[0], "ON, BUT NO ACCESSIBILITY PERMISSION")
        self.assertEqual(diagnostics.control_banner(False, events_allowed=False)[0], "MOUSE CONTROL OFF")

    def test_on_and_off_are_different_colours(self):
        colours = {diagnostics.control_banner(*state)[1] for state in ((False, True), (True, True), (True, False))}
        self.assertEqual(len(colours), 3)

    def test_the_banner_is_drawn_in_its_colour_at_the_bottom_right(self):
        frame = np.zeros((480, 640, 3), np.uint8)
        diagnostics.draw_overlay(frame, (), [], ("MOUSE CONTROL ON", (0, 150, 0)))
        self.assertEqual(tuple(frame[470, 630]), (0, 150, 0))
        self.assertEqual(tuple(frame[100, 100]), (0, 0, 0))


class Rates(unittest.TestCase):
    def test_frames_the_loop_never_saw_count_as_skipped_and_only_slow_the_processed_rate(self):
        m = diagnostics.Metrics()
        for i in range(1, 21):
            m.frame(i / 15, seq=2 * i)  # the loop handles every second camera frame
        self.assertAlmostEqual(m.processed_fps, 15.0, places=3)
        self.assertAlmostEqual(m.camera_fps, 30.0, places=3)
        self.assertEqual((m.frames, m.skipped), (20, 19))

    def test_reset_starts_the_rates_again(self):
        m = diagnostics.Metrics()
        m.frame(0.0, 1)
        m.frame(0.1, 2)
        m.reset()
        self.assertEqual((m.processed_fps, m.camera_fps, m.skipped, m.frames), (0.0, 0.0, 0, 0))


if __name__ == "__main__":
    unittest.main()
