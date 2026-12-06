"""Ruby answers how warm and busy the Mac is, read on the Mac (heat.py)."""

import time
import unittest
from unittest import mock

from gesture_control import heat, ruby
from gesture_control.heat import gesture_cores, power, words

PS = """ %CPU COMMAND
156.5 /Users/r/.venv/bin/python -u -m gesture_control --unified
  3.1 /Users/r/.venv/bin/python -B -u -m gesture_control.ruby_wake listen
 12.0 /System/Library/cameracaptured
"""
BATTERY = """Now drawing from 'AC Power'
 -InternalBattery-0 (id=7209059)	75%; charging; 2:08 remaining present: true
"""


class Reading(unittest.TestCase):
    def test_only_the_camera_process_counts(self):
        self.assertEqual(gesture_cores(PS), 1.6)
        self.assertIsNone(gesture_cores(" %CPU COMMAND\n 3.1 python -m gesture_control.ruby_wake listen\n"))

    def test_power(self):
        self.assertEqual(power(BATTERY), (True, 75, True))
        self.assertEqual(power("Now drawing from 'Battery Power'\n -InternalBattery-0\t40%; discharging;"),
                         (False, 40, False))
        self.assertIsNone(power(""))


class Words(unittest.TestCase):
    def test_warm_with_both_cameras(self):
        said = words("fair", 1.6, (True, 75, True), {"gesture_control": "kreo", "watching": "mac"}, 10)
        self.assertEqual(said, "Your Mac is warm but fine: macOS rates it fair, 2 of 4. GestureLayer is using about "
                               "1.6 of 10 cores, with both cameras on. It's plugged in and charging at 75%.")

    def test_hot_says_what_would_help(self):
        said = words("serious", 3.2, (False, 40, False), {"gesture_control": "kreo", "watching": "mac"}, 10)
        self.assertIn("macOS is slowing it down", said)
        self.assertIn("It's on battery at 40%.", said)
        self.assertIn("Using one camera would cool it down, and the Mac's camera for gesture control runs at 30", said)

    def test_unknown_is_said_never_guessed(self):
        self.assertEqual(words(None, None, None), "I can't read your Mac's heat level right now.")


class Asking(unittest.TestCase):
    def test_ruby_answers_on_the_mac_and_changes_nothing(self):
        listener = ruby.RubyListener()
        listener.gesture_status = lambda: {"gesture_layer": "running", "cameras": {"watching": "mac"}}
        with mock.patch.object(ruby, "heat_report", return_value="Your Mac is cool.") as read:
            with listener._condition:
                request = listener._command_from_transcript({"text": "Ruby, is my Mac hot?"}, 5, None,
                                                            ruby.CommandInterpreter(session=True))
            for _ in range(100):
                if listener._replies:
                    break
                time.sleep(0.01)
        self.assertIsNone(request)
        self.assertEqual(listener._replies[-1].text, "Your Mac is cool.")
        read.assert_called_once_with({"watching": "mac"})
        self.assertEqual(list(listener._commands), [])

    def test_the_phrases(self):
        for phrase in ("is my mac hot", "check the heating status", "how busy is my mac", "is my mac overheating"):
            self.assertIs(ruby._known_command(phrase), ruby.Command.HEAT)

    def test_the_level_is_read_from_macos(self):
        self.assertIn(heat.thermal(), (*heat.LEVELS, None))


if __name__ == "__main__":
    unittest.main()
