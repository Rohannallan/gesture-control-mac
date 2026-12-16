"""Ruby’s four verticals. The medical layer and the lab can see a hand and must not move the cursor."""

import contextlib
import io
import json
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from gesture_control.app import commands_for_vertical, main, session_arguments
from gesture_control.ruby import EMERGENCY_REPLY
from gesture_control.terminal_session import ends_session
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


def _session(argv, sends, contacts=None, frames=None, cameras=None):
    """Run a Ruby session. `sends` is {frame: [command names]}. Returns (run, replies)."""
    with tempfile.TemporaryDirectory() as bridge:
        commands = Path(bridge) / "commands"
        commands.touch()
        path = None
        if contacts is not None:
            path = Path(bridge) / "contacts.json"
            path.write_text(json.dumps({"name": "Rohan", "contacts": contacts}), encoding="utf-8")

        def writer(names):
            def send():
                with commands.open("a", encoding="ascii") as stream:
                    stream.write("".join(f"{Command[name].name}\n" for name in names))
            return send

        run = run_v0(frames or _pinch(), argv=[*argv, "--ruby-session", bridge], contacts=path,
                     keys={frame: writer(names) for frame, names in sends.items()}, cameras=cameras)
        replies = Path(bridge, "replies")
        return run, replies.read_text(encoding="utf-8") if replies.exists() else ""


_ADA = [{"name": "Ada", "whatsapp": "9198000"}]


class Lab(unittest.TestCase):
    """The lab is the sandbox: the cursor stays still and no alert leaves the Mac (M0)."""

    def test_the_lab_keeps_the_cursor_still(self):
        run = run_v0(_pinch(), argv=["--vertical", "lab"])
        self.assertEqual(run.of("move", "down", "up", "drag", "scroll"), [])
        self.assertIn("Lab started. Alerts are simulated and never leave the Mac.", run.output)
        self.assertIn("Vertical: lab", run.overlays[-1][0])
        self.assertIn("Lab alerts are simulated. Nothing is sent.", run.overlays[-1][0])
        self.assertEqual(session_arguments("take", record=False, vertical=Vertical.LAB),
                         ["--vertical", "lab", "--analyze", "take"])

    def test_a_lab_alert_never_reaches_the_production_sender(self):
        run, replies = _session(["--vertical", "lab"], {3: ["HELP"]}, contacts=_ADA)
        self.assertIn("Lab alert: it would have gone to Ada. Nothing was sent.", replies)
        self.assertEqual(run.senders[0].jobs, [])

    def test_the_lab_cannot_be_combined_with_gesture_flags(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            main(["--vertical", "lab", "--unified"])

    def test_closing_the_lab_ends_its_session_and_does_nothing_elsewhere(self):
        run, _ = _session(["--vertical", "lab"], {3: ["LAB_OFF"]})
        self.assertLess(len(run.results), len(_pinch()) - 1)
        run, replies = _session(["--vertical", "medical"], {3: ["LAB_OFF"]})
        self.assertIn("The lab isn't open, sir.", replies)

    def test_opening_the_lab_from_gesture_control_stops_the_cursor(self):
        run, replies = _session(["--unified"], {19: ["LAB"]})
        self.assertIn("The lab is open, sir. Its alerts are simulated.", replies)
        self.assertEqual([event for event in run.of("move", "down", "drag", "scroll") if event.frame >= 20], [])


class Parts(unittest.TestCase):
    """In combined mode each part stops on its own, and the medical layer really runs (M0)."""

    def test_asking_for_help_in_combined_mode_reaches_the_production_sender(self):
        run, replies = _session(["--unified", "--vertical", "combined"], {3: ["HELP"]}, contacts=_ADA)
        self.assertNotIn(EMERGENCY_REPLY, replies)
        self.assertEqual([job.incident_id for job in run.senders[0].jobs], ["medical-manual-1"])
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])

    def test_stopping_gesture_control_in_combined_mode_keeps_the_medical_layer(self):
        run, replies = _session(["--unified", "--vertical", "combined"], {19: ["STOP"]})
        self.assertIn("Gesture control is off, sir. The medical layer stays on.", replies)
        self.assertEqual([event for event in run.of("move", "down", "drag", "scroll") if event.frame >= 20], [])
        self.assertIn("Vertical: medical", run.overlays[-1][0])

    def test_stopping_the_medical_layer_in_combined_mode_keeps_gesture_control(self):
        run, replies = _session(["--unified", "--vertical", "combined"], {2: ["MEDICAL_OFF"]})
        self.assertIn("The medical layer is off, sir. Gesture control stays on.", replies)
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertNotIn("Vertical: combined", run.overlays[-1][0])

    def test_the_workshop_never_ends_a_medical_watch(self):
        run, replies = _session(["--vertical", "medical"], {3: ["WORKSHOP"]})
        self.assertIn("I'm watching over you here, sir.", replies)
        self.assertEqual(len(run.results), len(_session(["--vertical", "medical"], {})[0].results))

    def test_stopping_the_medical_layer_alone_ends_the_session(self):
        run, _ = _session(["--vertical", "medical"], {3: ["MEDICAL_OFF"]})
        self.assertLess(len(run.results), len(_pinch()) - 1)

    def test_an_open_alert_blocks_a_switch_that_would_leave_it(self):
        run, replies = _session(["--unified", "--vertical", "combined"], {2: ["HELP"], 4: ["MEDICAL_OFF", "LAB"]},
                                contacts=_ADA)
        self.assertEqual(replies.count("An alert is open, sir."), 2)
        self.assertIn("Vertical: combined", run.overlays[-1][0])

    def test_which_commands_end_the_session(self):
        self.assertTrue(ends_session(Command.STOP, "control"))
        self.assertTrue(ends_session(Command.STOP, "medical"))
        self.assertFalse(ends_session(Command.STOP, "combined"))
        self.assertTrue(ends_session(Command.MEDICAL_OFF, "medical"))
        self.assertFalse(ends_session(Command.MEDICAL_OFF, "combined"))
        self.assertTrue(ends_session(Command.LAB_OFF, "lab"))
        self.assertFalse(ends_session(Command.LAB_OFF, "control"))
        self.assertFalse(ends_session(Command.LAB, "control"))


if __name__ == "__main__":
    unittest.main()


class KeepsAwake(unittest.TestCase):
    """Scope E04: while the medical layer watches, the Mac does not fall asleep on its own."""

    def test_only_watching_sessions_keep_the_mac_awake_and_it_ends_with_them(self):
        import v0_harness
        from v0_harness import OPEN, hand, run_v0, script
        for argv, expected in ((["--vertical", "medical"], True), ([], False)):
            with self.subTest(argv=argv):
                seen = []
                original = v0_harness._Awake.set

                def record(awake, on):
                    seen.append(on)
                    original(awake, on)

                with unittest.mock.patch.object(v0_harness._Awake, "set", record):
                    run_v0(script((5, hand(**OPEN))), argv=argv)
                self.assertEqual(any(seen), expected)
                self.assertFalse(seen[-1])
