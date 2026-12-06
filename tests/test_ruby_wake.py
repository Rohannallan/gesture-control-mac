"""Wake recognition and the handoff to Ruby's Terminal."""

import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gesture_control import ruby_wake


class WakeDetection(unittest.TestCase):
    def test_whisper_text_of_a_complete_wake_phrase_launches_ruby(self):
        for text, expected in (
            ("Ruby, wake up.", "ruby wake up"),
            ("Wake up, Ruby!", "wake up ruby"),
            ("Time to wake up, Ruby.", "time to wake up ruby"),
            ("It\u2019s time to wake up, Ruby.", "it's time to wake up ruby"),
            ("Ruby, it is time to wake up.", "ruby it is time to wake up"),
            ("Wakey wakey, Ruby.", "wakey wakey ruby"),
            ("wacky wacky ruby", "wacky wacky ruby"),
            ("Okay. Ruby, wake up.", "ruby wake up"),
            ("Ruby.", None),
            ("Wake up.", None),
            ("Thank you.", None),
            ("Don't say Ruby, wake up.", None),
            ("Don't wake up, Ruby.", None),
            ("I told Ruby to wake up yesterday.", None),
            ("", None),
        ):
            with self.subTest(text=text):
                self.assertEqual(ruby_wake.wake_phrase(text), expected)

    def test_silence_is_never_sent_to_whisper(self):
        import numpy as np

        with mock.patch("gesture_control.speech_vad.Vad", return_value=mock.Mock(speech=mock.Mock(return_value=None))), \
                mock.patch("gesture_control.whisper_ear.WhisperProcess") as whisper:
            self.assertIsNone(ruby_wake._confirm_phrase(np.zeros(16000 * 2, dtype=np.int16)))
        whisper.assert_not_called()

    def test_whisper_is_closed_after_the_check(self):
        import numpy as np

        whisper = mock.Mock()
        whisper.start.return_value = True
        whisper.transcribe.return_value = {"text": "Ruby, wake up.", "language": "en"}  # as WhisperProcess answers
        speech = np.zeros(16000, dtype=np.float32)
        with mock.patch("gesture_control.speech_vad.Vad", return_value=mock.Mock(speech=mock.Mock(return_value=speech))), \
                mock.patch("gesture_control.whisper_ear.WhisperProcess", return_value=whisper), \
                mock.patch("builtins.print"):
            self.assertEqual(ruby_wake._confirm_phrase(np.zeros(16000 * 2, dtype=np.int16)), "ruby wake up")
        whisper.close.assert_called_once()

    def test_eight_kilohertz_audio_is_resampled_to_sixteen(self):
        from gesture_control.ruby import SPEECH_RATE, resample_pcm
        import numpy as np
        source = np.arange(8, dtype=np.int16).tobytes()
        converted = np.frombuffer(resample_pcm(source, 8000), dtype=np.int16)
        self.assertEqual(len(converted), 16)
        self.assertEqual(resample_pcm(source, SPEECH_RATE), source)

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


class Heartbeat(unittest.TestCase):
    """A capture whose microphone has stopped must stop saying ALIVE, so it is restarted."""

    def _beats(self, heard_ago):
        import contextlib
        import io
        import threading
        import time

        release = threading.Event()

        class Pipeline:
            heard_at = None if heard_ago is None else time.monotonic() - heard_ago

            def wake(self, phrases):
                release.wait(2)
                return b""

        out = io.StringIO()
        with mock.patch.object(ruby_wake, "_CAPTURE_HEARTBEAT_S", 0.2), contextlib.redirect_stdout(out):
            timer = threading.Timer(0.5, release.set)
            timer.start()
            ruby_wake._wake_with_heartbeat(Pipeline())
        return out.getvalue().count("ALIVE")

    def test_alive_while_sound_arrives(self):
        self.assertGreater(self._beats(0.0), 0)

    def test_silent_when_the_stream_is_stuck(self):
        self.assertEqual(self._beats(60.0), 0)
        self.assertEqual(self._beats(None), 0)
