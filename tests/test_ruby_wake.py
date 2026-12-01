"""Wake recognition and the handoff to Ruby's Terminal."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from experiments.ruby_wake_intent import WAKE, read_examples
from gesture_control import ruby_wake


class WakeDetection(unittest.TestCase):
    def test_only_confident_complete_wake_phrases_launch_ruby(self):
        for text, confidence, expected in (
            ("ruby wake up", 0.9, True),
            ("wake up ruby", 0.9, True),
            ("time to wake up ruby", 0.9, True),
            ("it's time to wake up ruby", 0.9, True),
            ("ruby it's time to wake up", 0.9, True),
            ("it is time to wake up ruby", 0.9, True),
            ("wakey wakey ruby", 0.9, True),
            ("ruby wakey wakey", 0.9, True),
            ("ruby", 0.9, False),
            ("wake up", 0.9, False),
            ("[unk] ruby wake up", 0.9, False),
            ("ruby wake up [unk]", 0.9, False),
            ("don't say ruby wake up", 0.9, False),
            ("don't wake up ruby", 0.9, False),
            ("i told ruby to wake up yesterday", 0.9, False),
            ("ruby wake up", 0.4, False),
        ):
            with self.subTest(text=text, confidence=confidence):
                result = {"text": text, "result": [{"word": word, "conf": confidence} for word in text.split()]}
                self.assertIs(ruby_wake.is_wake(result), expected)
        self.assertFalse(ruby_wake.is_wake({"text": "ruby wake up"}))

    def test_leading_noise_must_be_shorter_than_a_word(self):
        result = {"text": "[unk] ruby wake up", "result": [
            {"word": "[unk]", "start": 0.0, "end": 0.06, "conf": 0.9},
            {"word": "ruby", "conf": 0.9}, {"word": "wake", "conf": 0.9}, {"word": "up", "conf": 0.9},
        ]}
        self.assertTrue(ruby_wake.is_wake(result))
        result["result"][0]["end"] = 0.18
        self.assertFalse(ruby_wake.is_wake(result))

    def test_hinglish_wake_lines_are_wake_requests(self):
        rows = read_examples("[hinglish]\nUth jao, Ruby.\n[no_wake]\nWake up, everyone.\n")
        self.assertEqual([row["intent"] for row in rows], [WAKE, "RUBY_NO_WAKE"])

    def test_open_waits_for_the_terminal_process_before_returning(self):
        with tempfile.TemporaryDirectory(prefix="ruby wake ") as directory:
            folder = Path(directory)

            def launch(args, *, check, timeout):
                self.assertEqual(args[:3], ["/usr/bin/open", "-a", "Terminal"])
                command = Path(args[-1])
                self.assertEqual(command.name, "Ruby.command")
                self.assertIn("-m gesture_control --ruby --ruby-woken", command.read_text())
                (command.parent / "pid").write_text("123\n", encoding="ascii")

            with mock.patch.object(ruby_wake, "STATE", folder), \
                    mock.patch.object(ruby_wake.subprocess, "run", side_effect=launch), \
                    mock.patch.object(ruby_wake, "_pid_alive", side_effect=[True, False]) as active, \
                    mock.patch.object(ruby_wake.time, "sleep"):
                ruby_wake.open_ruby()
            self.assertEqual(active.call_args_list, [mock.call(123), mock.call(123)])
            self.assertEqual(list(folder.iterdir()), [])
