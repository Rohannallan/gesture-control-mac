"""Replay runs recordings through the same pipeline the live app uses."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import v0_harness as h
from v0_harness import DT, RECORDINGS, ROOT, live, load_recording

from gesture_control import recording, replay
from gesture_control.interaction import Drag, Move, Press, Release, Scroll
from gesture_control.signals import to_ns

KIND = {Move: "move", Drag: "drag", Press: "down", Release: "up", Scroll: "scroll"}
TAKES = sorted(p.stem for p in RECORDINGS.glob("*.jsonl"))


def as_recording(frames, setup):
    """The same session the harness's `live()` runs: one empty frame and one toggle per setup key."""
    names = {"m": "control", "c": "clicking", "d": "drag"}
    start, events = frames[0][0], []

    def frame(t, lm):
        return recording.Frame(recording.v1_frame(len(events), to_ns(t), 640, 480, lm))

    for i, key in enumerate(setup):
        t = start - (len(setup) - i) * DT
        events += [frame(t, None), recording.Toggle(to_ns(t), names[key])]
    for t, lm in frames:
        events.append(frame(t, lm))
    return recording.Recording(640, 480, tuple(events))


class SameAsTheLiveLoop(unittest.TestCase):
    def assertSameOutput(self, frames, setup):
        app = live(frames, setup)
        steps = replay.replay(as_recording(frames, setup))
        commands = [c for s in steps for c in s.commands]
        self.assertEqual([KIND[type(c)] for c in commands], [e.kind for e in app.events])
        for command, event in zip(commands, app.events):
            if isinstance(command, Scroll):
                self.assertEqual(command.pixels, event.scroll)
                continue
            if command.pos is not None:  # None: "wherever the cursor is", resolved by the output
                self.assertAlmostEqual(command.pos[0], event.x, places=6)
                self.assertAlmostEqual(command.pos[1], event.y, places=6)
            if not isinstance(command, Move):
                self.assertEqual(command.clicks, event.clicks)
        states = ["SCROLL" if s.facts.scrolling else "PINCHED" if s.facts.pinched else "open"
                  for s in steps if s.facts is not None]
        self.assertEqual(states, app.states)

    def test_every_fixture_gives_exactly_what_the_app_sends_to_macos(self):
        for name in TAKES:
            for setup in ("m", "md"):
                with self.subTest(take=name, setup=setup):
                    self.assertSameOutput(load_recording(name), setup)

    def test_also_with_the_hand_dropping_out(self):
        frames = h.drop_hand(h.drop_hand(load_recording("middle_pinch_side"), 3.5, 3.65), 4.5, 5.0)
        self.assertSameOutput(frames, "m")
        self.assertSameOutput(h.drop_hand(load_recording("index_pinch_front_a"), 4.0, 5.0), "md")

    def test_replay_does_not_have_its_own_copy_of_the_gesture_logic(self):
        source = (Path(ROOT) / "gesture_control" / "replay.py").read_text()
        for forbidden in ("GestureRecognizer", "PointerTracker", "InteractionController", "PINCH", "Quartz", "cv2"):
            self.assertNotIn(forbidden, source)
        app = (Path(ROOT) / "gesture_control" / "app.py").read_text()
        self.assertIn("pipeline.step(", app)
        self.assertIn("pipeline.step(", source)


class Summary(unittest.TestCase):
    def summary(self, name, setup="m"):
        return replay.summarise(replay.replay(as_recording(load_recording(name), setup)))

    def test_double_pinch_take(self):
        s = self.summary("index_pinch_side")  # three pairs; the first is 0.67 s apart, too slow to be a double
        self.assertEqual((s["presses"], s["double-click presses"], s["releases"], s["scrolls"]), (6, 2, 6, 0))

    def test_scroll_take(self):
        s = self.summary("middle_pinch_side")
        self.assertEqual((s["presses"], s["scrolls"], s["click pinches"]), (0, 3, 0))
        self.assertNotEqual(s["scroll pixels"], 0)

    def test_drag_take(self):
        s = self.summary("index_pinch_front_a", setup="md")
        self.assertEqual((s["presses"], s["releases"]), (1, 1))
        self.assertGreater(s["drag moves"], 100)

    def test_frames_without_a_hand_are_counted(self):
        frames = h.drop_hand(load_recording("open_side"), 1.0, 2.0)
        s = replay.summarise(replay.replay(as_recording(frames, "m")))
        self.assertEqual(s["frames without a hand"], 1 + sum(1 for _, lm in frames if lm is None))


class CommandLine(unittest.TestCase):
    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            replay.main(list(argv))
        return out.getvalue()

    def test_prints_a_summary_and_optionally_the_events(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "take.jsonl"  # the fixture with mouse control switched on at the start
            header, *rows = (RECORDINGS / "index_pinch_side.jsonl").read_text().splitlines()
            path.write_text("\n".join([header, '{"t":0.0,"toggle":"control"}', *rows]) + "\n")
            brief = self.run_cli(str(path))
            full = self.run_cli(str(path), "--events")
        self.assertRegex(brief, r"presses\s+6")
        self.assertRegex(brief, r"double-click presses\s+2")
        self.assertNotIn("Press(", brief)
        self.assertEqual(full.count("Press("), 6)
        self.assertEqual(full.count("clicks=2"), 4)  # two presses and their two releases


if __name__ == "__main__":
    unittest.main()
