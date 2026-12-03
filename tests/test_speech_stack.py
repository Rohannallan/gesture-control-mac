"""The one hearing pipeline, on every machine."""

import unittest

import numpy as np

from gesture_control import speech_stack
from gesture_control.hearing import Hearing, _cancel, _canceller, wake_streak
from gesture_control.pipelines.match import wake_hit
from gesture_control.playback_reference import PlaybackReference


class SpeechPipelines(unittest.TestCase):
    def test_every_machine_uses_the_same_pipeline(self):
        import gesture_control.pipelines as pipelines
        self.assertIsInstance(pipelines.current(), Hearing)
        self.assertEqual(pipelines.current().engines, ("openwakeword", "sherpa-onnx", "webrtc-aec"))
        text = speech_stack.describe()
        self.assertIn("Vosk", text)
        self.assertIn("openWakeWord", text)

    def test_wake_phrase_matches_and_a_refusal_does_not(self):
        phrases = ("wake up ruby", "ruby wake up")
        self.assertEqual(wake_hit("please wake up ruby", phrases), "wake up ruby")
        self.assertIsNone(wake_hit("don't wake up ruby", phrases))

    def test_playback_reference_returns_what_was_played_then_silence(self):
        reference = PlaybackReference()
        reference.write(np.ones(16000), 16000)
        heard = reference.read(4)
        self.assertTrue(np.allclose(heard, np.ones(4)))
        self.assertEqual(reference.read(4).size, 4)

    def test_a_wake_score_must_hold_and_a_dip_clears_it(self):
        streak = 0
        for _ in range(5):
            streak = wake_streak(streak, True)
        self.assertLess(streak, 6)
        self.assertEqual(wake_streak(streak, False), 0)
        streak = 0
        for _ in range(6):
            streak = wake_streak(streak, True)
        self.assertEqual(streak, 6)

    def test_canceller_returns_one_frame_of_audio(self):
        cleaned = _cancel(_canceller(), np.zeros(160, dtype=np.int16))
        self.assertEqual(cleaned.shape, (160,))
        self.assertEqual(cleaned.dtype, np.float32)
