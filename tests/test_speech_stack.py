"""The one hearing pipeline, on every machine."""

import unittest

from gesture_control import speech_stack
from gesture_control.hearing import Hearing, wake_streak
from gesture_control.pipelines.match import wake_hit


class SpeechPipelines(unittest.TestCase):
    def test_every_machine_uses_the_same_pipeline(self):
        import gesture_control.pipelines as pipelines
        self.assertIsInstance(pipelines.current(), Hearing)
        self.assertEqual(pipelines.current().engines, ("openwakeword", "silero-vad", "whisper"))
        text = speech_stack.describe()
        self.assertIn("Whisper", text)
        self.assertIn("openWakeWord", text)

    def test_wake_phrase_matches_and_a_refusal_does_not(self):
        phrases = ("wake up ruby", "ruby wake up")
        self.assertEqual(wake_hit("please wake up ruby", phrases), "wake up ruby")
        self.assertIsNone(wake_hit("don't wake up ruby", phrases))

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
