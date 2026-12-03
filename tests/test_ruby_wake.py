"""Wake recognition and the handoff to Ruby's Terminal."""

import shlex
import subprocess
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
            ("wacky wacky ruby", 0.9, True),
            ("ruby wacky wacky", 0.9, True),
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

    def test_short_pieces_of_one_phrase_wake_when_kept_together(self):
        words = []
        for text in ("it's time", "to wake", "up ruby"):
            words.extend({"word": word, "conf": 0.9} for word in text.split())
        self.assertEqual(ruby_wake.phrase_span(words), "it's time to wake up ruby")
        self.assertIsNone(ruby_wake.phrase_span([
            {"word": "ruby", "conf": 0.9}, {"word": "wake", "conf": 0.4}, {"word": "up", "conf": 0.9},
        ]))
        self.assertTrue(ruby_wake.embeds_phrase("don't say ruby wake up"))
        self.assertFalse(ruby_wake.embeds_phrase("wake up"))
        recent = []
        self.assertIsNone(ruby_wake._accepted_phrase(
            {"text": "it's time", "result": [{"word": "it's", "conf": 0.9}, {"word": "time", "conf": 0.9}]},
            recent,
        ))
        kept = list(recent)
        self.assertIsNone(ruby_wake._accepted_phrase(
            {"text": "[unk]", "result": [{"word": "[unk]", "conf": 0.9, "start": 0.0, "end": 0.05}]},
            recent,
        ))
        self.assertEqual(recent, kept)
        self.assertEqual(ruby_wake._accepted_phrase(
            {"text": "to wake up ruby", "result": [
                {"word": word, "conf": 0.9} for word in ("to", "wake", "up", "ruby")]},
            recent,
        ), "it's time to wake up ruby")
        self.assertEqual(recent, [])

    def test_eight_kilohertz_audio_is_resampled_to_sixteen(self):
        from gesture_control.ruby import SPEECH_RATE, resample_pcm
        import numpy as np
        source = np.arange(8, dtype=np.int16).tobytes()
        converted = np.frombuffer(resample_pcm(source, 8000), dtype=np.int16)
        self.assertEqual(len(converted), 16)
        self.assertEqual(resample_pcm(source, SPEECH_RATE), source)

    def test_hinglish_wake_lines_are_wake_requests(self):
        rows = read_examples("[hinglish]\nUth jao, Ruby.\n[no_wake]\nWake up, everyone.\n")
        self.assertEqual([row["intent"] for row in rows], [WAKE, "RUBY_NO_WAKE"])

    def test_open_waits_for_the_terminal_process_before_returning(self):
        with tempfile.TemporaryDirectory(prefix="ruby wake ") as directory:
            folder = Path(directory)

            def launch(args, *, check, timeout, capture_output=None, text=None):
                if args[0] == "ps":
                    return subprocess.CompletedProcess(args, 0, "ttys000\n", "")
                self.assertEqual(args[0], "/usr/bin/osascript")
                if "quoted form of" not in args[2]:
                    return subprocess.CompletedProcess(args, 0, "true", "")
                command = next(Path(directory).rglob("Ruby.command"))
                self.assertIn(str(command), args[2])
                script = command.read_text()
                self.assertIn("-m gesture_control --ruby --ruby-woken < /dev/tty", script)
                self.assertIn("RUBY_TERMINAL_DIR=", script)
                self.assertIn('printf \'%s\\n\' "$!"', script)
                self.assertNotIn('"$$"', script)
                (command.parent / "pid").write_text("123\n", encoding="ascii")

            with mock.patch.object(ruby_wake, "STATE", folder), \
                    mock.patch.object(ruby_wake.subprocess, "run", side_effect=launch), \
                    mock.patch.object(ruby_wake, "_pid_alive", side_effect=[True, False]) as active, \
                    mock.patch.object(ruby_wake.time, "sleep"):
                ruby_wake.open_ruby()
            self.assertEqual(active.call_args_list, [mock.call(123), mock.call(123)])
            self.assertEqual(list(folder.iterdir()), [])

    def test_a_detached_ruby_process_releases_wake_while_terminal_stays_open(self):
        with tempfile.TemporaryDirectory(prefix="ruby wake ") as directory:
            folder = Path(directory)

            def launch(args, *, check, timeout, capture_output=None, text=None):
                if args[0] == "ps":
                    return subprocess.CompletedProcess(args, 0, "??\n", "")
                if args[0] != "/usr/bin/osascript" or "quoted form of" not in args[2]:
                    return subprocess.CompletedProcess(args, 0, "true", "")
                command = next(Path(directory).rglob("Ruby.command"))
                (command.parent / "pid").write_text("123\n", encoding="ascii")
                return subprocess.CompletedProcess(args, 0, "", "")

            with mock.patch.object(ruby_wake, "STATE", folder), \
                    mock.patch.object(ruby_wake.subprocess, "run", side_effect=launch), \
                    mock.patch.object(ruby_wake, "_pid_alive", return_value=True), \
                    mock.patch.object(ruby_wake.os, "kill") as stop, \
                    mock.patch.object(ruby_wake.time, "sleep"):
                ruby_wake.open_ruby()
            stop.assert_called_once_with(123, ruby_wake.signal.SIGTERM)

    def test_a_stalled_microphone_open_is_replaced(self):
        proc = mock.Mock()
        proc.poll.return_value = None
        proc.stdout = mock.Mock()
        proc.wait.side_effect = subprocess.TimeoutExpired("capture", 2)
        clock = iter((0.0, 0.0, 20.0, 20.0, 20.0))
        with mock.patch.object(ruby_wake.subprocess, "Popen", return_value=proc), \
                mock.patch.object(ruby_wake.select, "select", return_value=([], [], [])), \
                mock.patch.object(ruby_wake.time, "monotonic", side_effect=lambda: next(clock)):
            self.assertIsNone(ruby_wake._capture_phrase())
        proc.kill.assert_called()

    def test_alive_heartbeats_are_kept_off_the_status_log(self):
        proc = mock.Mock()
        proc.poll.side_effect = [None, None, 0]
        proc.stdout = mock.Mock()
        proc.wait.return_value = 0
        chunks = [b"ALIVE\n", b""]

        def read(_fd, _size):
            return chunks.pop(0) if chunks else b""

        with mock.patch.object(ruby_wake.subprocess, "Popen", return_value=proc), \
                mock.patch.object(ruby_wake.select, "select", return_value=([1], [], [])), \
                mock.patch.object(ruby_wake.os, "read", side_effect=read), \
                mock.patch.object(ruby_wake, "print") as shown:
            self.assertIsNone(ruby_wake._capture_phrase())
        shown.assert_not_called()
