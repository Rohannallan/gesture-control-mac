"""Ruby's Whisper hearing: where sentences start and end, and that the microphone never waits."""

import json
import threading
import time
import unittest
from unittest import mock

import numpy as np

from gesture_control import whisper_ear
from gesture_control.ruby import _confident_request, correct_hearing
from gesture_control.speech_vad import RATE
from gesture_control.whisper_ear import END_S, PREROLL_S, WhisperEar


class LoudIsSpeech:
    """A stand-in for Silero VAD: a frame with any sound is speech."""

    def reset(self):
        pass

    def score(self, frame):
        return 0.9 if np.abs(frame).max() > 0 else 0.0


def audio(seconds, loud):
    return (np.full(int(seconds * RATE), 1000 if loud else 0, dtype=np.int16)).tobytes()


def feed(ear, data, block=1333 * 2):
    """Feed audio the way Ruby's microphone loop does; return each result Ruby would read."""
    results = []
    for start in range(0, len(data), block):
        if ear.AcceptWaveform(data[start:start + block]):
            results.append(json.loads(ear.Result())["text"])
    return results


def settle(ear, results, seconds=2.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and not results:
        results.extend(feed(ear, audio(0.05, loud=False)))
        time.sleep(0.01)
    return results


class WhisperEarTest(unittest.TestCase):
    def test_a_sentence_ends_after_half_a_second_of_quiet(self):
        heard = []

        def transcribe(pcm, listen=None):
            heard.append(len(pcm) // 2)
            return {"text": "Ruby, start gesture control.", "language": "en"}

        ear = WhisperEar(transcribe, LoudIsSpeech())
        results = feed(ear, audio(0.5, False) + audio(1.0, True) + audio(END_S - 0.1, False))
        time.sleep(0.2)
        self.assertEqual(results + feed(ear, audio(0.05, False)), [])
        results = settle(ear, feed(ear, audio(0.2, False)))
        self.assertEqual(results, ["Ruby, start gesture control."])
        # The words, the quiet that ended them, and a little from just before.
        self.assertGreater(heard[0], RATE * (1.0 + END_S))
        self.assertLess(heard[0], RATE * (1.0 + END_S + PREROLL_S + 0.2))

    def test_silence_and_a_click_are_never_sent_to_whisper(self):
        transcribe = mock.Mock(return_value={"text": "Thank you.", "language": "en"})
        ear = WhisperEar(transcribe, LoudIsSpeech())
        click = np.zeros(RATE, dtype=np.int16)
        click[100:120] = 2000  # shorter than one 32 ms frame of speech
        feed(ear, audio(2.0, False) + click.tobytes() + audio(1.0, False))
        time.sleep(0.2)
        transcribe.assert_not_called()

    def test_the_microphone_does_not_wait_for_whisper(self):
        release = threading.Event()

        def slow(pcm, listen=None):
            release.wait(2)
            return {"text": "Ruby, turn off the drag.", "language": "en"}

        ear = WhisperEar(slow, LoudIsSpeech())
        started = time.monotonic()
        feed(ear, audio(1.0, True) + audio(END_S + 0.2, False) + audio(1.0, False))
        self.assertLess(time.monotonic() - started, 0.5)
        release.set()
        self.assertEqual(settle(ear, []), ["Ruby, turn off the drag."])

    def test_reset_drops_a_sentence_still_being_written_down(self):
        release = threading.Event()

        def slow(pcm, listen=None):
            release.wait(2)
            return {"text": "Ruby, kill the gesture control.", "language": "en"}

        ear = WhisperEar(slow, LoudIsSpeech())
        feed(ear, audio(1.0, True) + audio(END_S + 0.1, False))
        ear.Reset()  # Ruby resets after her own speech and while dictation has the microphone
        release.set()
        self.assertEqual(settle(ear, [], seconds=0.5), [])

    def test_a_long_sentence_is_sent_without_a_pause(self):
        transcribe = mock.Mock(return_value={"text": "a long one", "language": "en"})
        ear = WhisperEar(transcribe, LoudIsSpeech())
        self.assertEqual(settle(ear, feed(ear, audio(whisper_ear.MAX_S + 0.5, True))), ["a long one"])

    def test_while_she_talks_the_sound_is_written_down_every_few_seconds(self):
        """Owner, 8 December 2026: her voice keeps a sentence from ending in quiet, so "Ruby, stop" was
        heard only when she finished. Cut every `cut_s`, overlapping so the words are not split."""
        heard = []

        def transcribe(pcm, listen=None):
            heard.append(len(pcm) // 2 / RATE)
            return {"text": "ruby stop", "language": "en"}

        ear = WhisperEar(transcribe, LoudIsSpeech())
        ear.cut_s = 2.5
        results = settle(ear, feed(ear, audio(2.6, True)))
        self.assertEqual(results, ["ruby stop"])  # before she has stopped talking
        self.assertAlmostEqual(heard[0], 2.5, delta=0.1)
        feed(ear, audio(1.6, True))
        time.sleep(0.2)
        feed(ear, audio(0.05, True))
        self.assertGreaterEqual(len(heard), 2)  # the next window starts with the last second of this one
        self.assertAlmostEqual(heard[1], 2.5, delta=0.1)

    def test_whisper_rests_when_no_one_speaks_and_comes_back_for_the_next_sentence(self):
        transcribe = mock.Mock(return_value={"text": "Ruby, show me.", "language": "en"})
        rest = mock.Mock()
        with mock.patch.object(whisper_ear, "REST_S", 0.1):
            ear = WhisperEar(transcribe, LoudIsSpeech(), rest)
            time.sleep(0.35)
            rest.assert_called_once()  # once, not again for every quiet stretch
            self.assertEqual(settle(ear, feed(ear, audio(1.0, True) + audio(END_S + 0.1, False))),
                             ["Ruby, show me."])
        transcribe.assert_called_once()

    def test_a_missing_whisper_environment_is_reported(self):
        with mock.patch.object(whisper_ear, "PYTHON", whisper_ear.ROOT / "no-such-venv" / "python"), \
                mock.patch("builtins.print") as printed:
            self.assertIsNone(whisper_ear.open_whisper_ear())
        printed.assert_called_once()


class WhisperText(unittest.TestCase):
    def test_whisper_spelling_of_two_hand_mode(self):
        self.assertEqual(correct_hearing("Ruby, activate to hand mode"), "ruby activate two hand mode")
        self.assertEqual(correct_hearing("I went to hand it in"), "i went to hand it in")

    def test_a_lesson_without_word_scores_needs_her_name(self):
        self.assertTrue(_confident_request({"text": "Ruby, learn the phrase fire it up"}))
        self.assertFalse(_confident_request({"text": "learn the phrase fire it up"}))


if __name__ == "__main__":
    unittest.main()
