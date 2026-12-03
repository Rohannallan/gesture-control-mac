"""Ruby’s three verticals. The medical layer can see a hand and must not move the cursor."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from gesture_control.app import commands_for_vertical, main
from gesture_control.dual_pinch import ClipTransform
from gesture_control.interaction import Drag, Move, Press, Release
from gesture_control.ruby import Command
from gesture_control.vertical import Vertical
from v0_harness import CLICK, OPEN, hand, run_v0, script


def _pinch():
    return script((20, hand(**OPEN)), (16, hand(**CLICK)), (10, hand(**OPEN)))


class MedicalLayer(unittest.TestCase):
    def test_a_pinch_posts_nothing_while_the_medical_layer_is_on(self):
        run = run_v0(_pinch(), argv=["--vertical", "medical"])
        self.assertEqual(run.of("move", "down", "up", "drag", "scroll"), [])
        self.assertIn("Medical layer started. The cursor stays still.", run.output)
        self.assertIn("Vertical: medical", run.overlays[-1][0])
        self.assertIsNone(run.overlays[-1][1])

    def test_the_preview_key_cannot_turn_the_cursor_on(self):
        run = run_v0(_pinch(), argv=["--vertical", "medical"], keys={5: "m"})
        self.assertEqual(run.of("move", "down", "up", "drag", "scroll"), [])

    def test_medical_cannot_be_combined_with_gesture_flags(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            main(["--vertical", "medical", "--unified"])

    def test_only_a_release_survives_the_medical_filter(self):
        commands = (Move((1, 1)), Press((1, 1), 1), Drag((1, 1), 1), Release(None, 1),
                    ClipTransform("begin", 1, 1.0, 0.0))
        self.assertEqual(commands_for_vertical(Vertical.MEDICAL, commands), (Release(None, 1),))
        self.assertEqual(commands_for_vertical(Vertical.COMBINED, commands), commands)

    def test_combined_mode_still_clicks(self):
        run = run_v0(_pinch(), argv=["--unified", "--vertical", "combined"])
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertIn("Vertical: combined", run.overlays[-1][0])

    def test_switching_to_the_medical_layer_stops_the_cursor(self):
        with tempfile.TemporaryDirectory() as bridge:
            commands = Path(bridge) / "commands"
            commands.touch()

            def send():
                with commands.open("a", encoding="ascii") as stream:
                    stream.write(f"{Command.MEDICAL.name}\n")

            run = run_v0(_pinch(), argv=["--unified", "--ruby-session", bridge], keys={19: send})
            self.assertTrue(any(event.kind == "move" and event.frame < 20 for event in run.events))
            self.assertEqual([event for event in run.of("move", "down", "drag", "scroll") if event.frame >= 20], [])
            self.assertIn("The medical layer is on, sir. The cursor stays still.",
                          Path(bridge, "replies").read_text())

    def test_keep_an_eye_on_me_during_gesture_control_adds_the_medical_layer_beside_it(self):
        for argv, reply in ((["--unified"], "Gesture control and the medical layer are on, sir."),
                            (["--vertical", "medical"], "The medical layer is already on, sir.")):
            with self.subTest(argv=argv), tempfile.TemporaryDirectory() as bridge:
                commands = Path(bridge) / "commands"
                commands.touch()

                def send():
                    with commands.open("a", encoding="ascii") as stream:
                        stream.write(f"{Command.WATCH.name}\n")

                run = run_v0(_pinch(), argv=[*argv, "--ruby-session", bridge], keys={4: send})
                self.assertIn(reply, Path(bridge, "replies").read_text())
                if argv == ["--unified"]:
                    self.assertEqual(run.buttons, [("down", 1), ("up", 1)])

    def test_a_request_to_move_the_cursor_is_refused_in_the_medical_layer(self):
        with tempfile.TemporaryDirectory() as bridge:
            commands = Path(bridge) / "commands"
            commands.touch()

            def send():
                with commands.open("a", encoding="ascii") as stream:
                    stream.write(f"{Command.MOUSE_ON.name}\n")

            run = run_v0(_pinch(), argv=["--vertical", "medical", "--ruby-session", bridge], keys={4: send})
            self.assertEqual(run.of("move", "down", "up", "drag", "scroll"), [])
            self.assertIn("The medical layer keeps the cursor still, sir.", Path(bridge, "replies").read_text())


if __name__ == "__main__":
    unittest.main()
