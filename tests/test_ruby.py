"""Ruby command intent and its connection to the camera and gesture modes."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gesture_control import app, desktop_transform, edits, recording
from gesture_control.ruby import Command, CommandInterpreter, RubyListener
from test_dual_pinch import _EditsOutput, _pair, _transforms
from v0_harness import CLICK, OPEN, hand, run_v0, script


class SpokenIntent(unittest.TestCase):
    def test_user_wordings_and_equivalents(self):
        parser = CommandInterpreter()
        for text, expected in (
            ("Ruby, start gesture control", Command.START),
            ("Ruby, activate gesture control", Command.START),
            ("Ruby, Kill gesture control", Command.STOP),
            ("Ruby, deactivate gesture control", Command.STOP),
            ("Ruby, activate two-hand mode", Command.TWO_HAND_ON),
            ("Ruby, give me access to both hands", Command.TWO_HAND_ON),
            ("Ruby please turn on both hands", Command.TWO_HAND_ON),
            ("Ruby, deactivate two-hand mode", Command.TWO_HAND_OFF),
            ("Ruby, cut off two hands access", Command.TWO_HAND_OFF),
            ("Ruby disable 2-hand mode please", Command.TWO_HAND_OFF),
        ):
            with self.subTest(text=text):
                self.assertIs(parser.accept({"text": text}, 10), expected)

    def test_requires_wake_and_rejects_unrecognized_negated_or_weak_speech(self):
        for text in ("Activate two-hand mode", "Ruby, don't activate two-hand mode",
                     "Ruby, [unk] activate two-hand mode", "Was Ruby asked to activate two-hand mode?"):
            with self.subTest(text=text):
                self.assertIsNone(CommandInterpreter().accept({"text": text}, 10))
        self.assertIsNone(CommandInterpreter().accept(
            {"text": "ruby activate both hands", "result": [{"word": "ruby", "conf": 0.4}]}, 10))

    def test_start_requires_a_confident_recognition_of_gesture_control(self):
        parser = CommandInterpreter()
        self.assertIsNone(parser.accept({
            "text": "ruby start gesture control", "result": [{"word": "control", "conf": 0.5}],
        }, 10))
        self.assertIsNone(parser.accept({"text": "ruby start gesture layer"}, 10))

    def test_separate_wake_word_only_arms_one_followup_for_three_seconds(self):
        parser = CommandInterpreter()
        self.assertIsNone(parser.accept({"text": "ruby"}, 10))
        self.assertIs(parser.accept({"text": "give me access to both hands"}, 11), Command.TWO_HAND_ON)
        self.assertIsNone(parser.accept({"text": "cut off two hands access"}, 11.1))
        self.assertIsNone(parser.accept({"text": "ruby"}, 12))
        self.assertIsNone(parser.accept({"text": "cut off two hands access"}, 16))


class RubyLaunch(unittest.TestCase):
    def test_keeps_camera_closed_until_start_command_then_applies_voice_mode_requests(self):
        listener = mock.Mock(error=None)
        listener.__enter__ = mock.Mock(return_value=listener)
        listener.__exit__ = mock.Mock()
        commands = {11: [Command.TWO_HAND_ON], 40: [Command.TWO_HAND_OFF]}
        seen = 0

        def arm():
            self.assertFalse(camera.called)
            return False

        def take():
            nonlocal seen
            seen += 1
            return commands.get(seen, [])

        listener.wait_for_start.side_effect = arm
        listener.take_commands.side_effect = take
        closed = _pair(index=(0.1, 0.1))
        frames = script((15, _pair()), (10, closed), (30, _pair()))
        with mock.patch.object(app, "RubyListener", return_value=listener), \
                mock.patch.object(app, "open_camera", wraps=app.open_camera) as camera, \
                mock.patch.object(edits, "EditsTransformOutput", _EditsOutput), \
                mock.patch.object(desktop_transform.DesktopTransforms, "target", return_value=(99, 1)):
            run = run_v0(frames, argv=["--ruby"])
        self.assertTrue(camera.called)
        self.assertIn("GestureLayer started in V2 single-hand mode", run.output)
        self.assertIn("V3 two-hand mode", run.output)
        self.assertEqual([action.phase for action in _transforms(run) if action.phase != "update"], ["begin", "end"])
        listener.__exit__.assert_called_once()

    def test_voice_stop_releases_drag_closes_camera_and_saves_separate_restarts(self):
        listener = mock.MagicMock(error=None)
        listener.__enter__.return_value = listener
        captures = []
        seen = 0
        real_open_camera = app.open_camera

        def open_camera():
            cap = real_open_camera()
            cap.release = mock.Mock(wraps=cap.release)
            captures.append(cap)
            return cap

        def wait_for_start():
            if captures:
                captures[-1].release.assert_called_once()
            return not captures  # start in V3, restart in normal V2

        def take():
            nonlocal seen
            seen += 1
            return (Command.STOP,) if seen == 22 else ()

        listener.wait_for_start.side_effect = wait_for_start
        listener.take_commands.side_effect = take
        frames = script((8, hand(**OPEN)), (14, hand(**CLICK)), (10, hand(**OPEN)))
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(app, "RubyListener", return_value=listener), \
                mock.patch.object(app, "open_camera", side_effect=open_camera), \
                mock.patch.object(edits, "EditsTransformOutput", _EditsOutput), \
                mock.patch.object(desktop_transform.DesktopTransforms, "target", return_value=(99, 1)):
            (Path(folder) / "take-2").mkdir()
            run = run_v0(frames, argv=["--ruby", "--record", "take"], recordings_dir=folder, keys={0: "d"})
            first = recording.load(Path(folder) / "take")
            second = recording.load(Path(folder) / "take-3")
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertTrue(run.of("drag"))
        self.assertTrue(first.manifest["control_profile"]["two_hand"])
        self.assertFalse(second.manifest["control_profile"]["two_hand"])
        self.assertIn("GestureLayer stopped.", run.output)
        self.assertEqual(listener.wait_for_start.call_count, 2)
        listener.__exit__.assert_called_once()
        self.assertEqual(len(captures), 2)
        for cap in captures:
            cap.release.assert_called_once()

    def test_stop_leaves_later_commands_for_the_next_session(self):
        voice = RubyListener()
        voice._ready.set()
        voice._commands.extend((Command.TWO_HAND_ON, Command.STOP, Command.STOP, Command.START))
        self.assertEqual(voice.take_commands(), (Command.TWO_HAND_ON, Command.STOP))
        with mock.patch("builtins.print"):
            self.assertFalse(voice.wait_for_start())
        self.assertEqual(voice.take_commands(), ())

    def test_wispr_mutes_and_clears_queued_voice_commands(self):
        voice = RubyListener()
        voice._commands.append(Command.TWO_HAND_ON)
        voice.mute_for_dictation(True)
        self.assertTrue(voice._muted.is_set())
        self.assertEqual(voice.take_commands(), ())
        voice.mute_for_dictation(False)
        self.assertFalse(voice._muted.is_set())


if __name__ == "__main__":
    unittest.main()
