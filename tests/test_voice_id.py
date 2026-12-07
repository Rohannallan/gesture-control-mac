"""Who is speaking, by voice: the features match Kaldi's, a check never guesses, and learning a
voice keeps only the sentences it should."""

import json
import time
import unittest
from unittest import mock

import numpy as np

from gesture_control import ruby
from gesture_control.config import VOICE_ENROL_SENTENCES, VOICE_MATCH_COSINE, VOICE_MIN_S, VOICE_UNKNOWN_COSINE
from gesture_control.face_id import KeychainFaces
from gesture_control.voice_id import VoiceEnrolment, check, fbank
from gesture_control.whisper_ear import WhisperEar
from test_whisper_ear import LoudIsSpeech, audio, feed, settle

# kaldi-native-fbank 1.23.3 on the signal below (Hamming window, 80 bins, no dither), mean taken
# away over the sentence, every 20th frame and 16th bin. Computed once, outside the project.
_KALDI = np.array([
    [0.3681, 1.3469, -0.5917, 0.2085, -0.0063],
    [0.6243, 1.0489, -0.6839, 0.1186, 0.4708],
    [0.444, -1.4489, 0.7185, -0.3571, -0.1221],
    [-0.0803, -0.0081, -0.9949, 0.4608, 0.0304],
    [0.7203, -1.1771, 0.293, -1.2273, -0.1717],
])


def _signal():
    rng = np.random.default_rng(7)
    t = np.arange(16000) / 16000
    x = 3000 * np.sin(2 * np.pi * 220 * t) + 900 * rng.standard_normal(len(t)) + 1500 * np.sin(2 * np.pi * 1800 * t)
    return np.clip(np.round(x), -32768, 32767).astype(np.int16)


def _unit(seed):
    v = np.random.default_rng(seed).standard_normal(256)
    return v / np.linalg.norm(v)


def _near(base, cosine, seed):
    """A unit vector at this cosine to `base`."""
    other = _unit(seed)
    other -= (other @ base) * base
    other /= np.linalg.norm(other)
    return cosine * base + np.sqrt(1 - cosine ** 2) * other


class Features(unittest.TestCase):
    def test_the_filterbanks_are_kaldis(self):
        feats = fbank(_signal())
        self.assertEqual(feats.shape, (98, 80))
        self.assertTrue(np.allclose(feats[::20, ::16], _KALDI, atol=2e-3))

    def test_too_little_audio_is_no_frames(self):
        self.assertEqual(fbank(np.zeros(100, np.int16)).shape, (0, 80))


class Checks(unittest.TestCase):
    def setUp(self):
        self.rohan = _unit(1)
        self.enrolled = {"Rohan": np.stack([self.rohan])}

    def test_a_close_voice_is_named(self):
        heard = check(_near(self.rohan, VOICE_MATCH_COSINE + 0.1, 2), 3.0, self.enrolled)
        self.assertEqual((heard.state, heard.name), ("named", "Rohan"))
        self.assertEqual(heard.words(), "Rohan, by voice")

    def test_a_far_voice_is_unknown_and_named_nobody(self):
        heard = check(_near(self.rohan, VOICE_UNKNOWN_COSINE - 0.1, 3), 3.0, self.enrolled)
        self.assertEqual((heard.state, heard.name), ("unknown", None))

    def test_between_is_not_sure_and_never_a_guess(self):
        middle = (VOICE_MATCH_COSINE + VOICE_UNKNOWN_COSINE) / 2
        heard = check(_near(self.rohan, middle, 4), 3.0, self.enrolled)
        self.assertEqual((heard.state, heard.name), ("uncertain", None))

    def test_a_short_sentence_is_not_sure(self):
        heard = check(self.rohan, VOICE_MIN_S - 0.1, self.enrolled)
        self.assertEqual(heard.state, "uncertain")

    def test_nobody_learnt_is_not_sure(self):
        self.assertEqual(check(self.rohan, 3.0, {}).state, "uncertain")


class Learning(unittest.TestCase):
    def test_short_sentences_are_not_kept(self):
        enrol = VoiceEnrolment("Rohan", 0)
        self.assertFalse(enrol.add(_unit(1), 0.5))
        self.assertFalse(enrol.add(None, 3.0))
        self.assertEqual(enrol.prints, [])
        for seed in range(VOICE_ENROL_SENTENCES - 1):
            self.assertFalse(enrol.add(_unit(seed), 3.0))
        self.assertTrue(enrol.add(_unit(9), 3.0))

    def test_voiceprints_keep_in_the_keychain_as_faces_do(self):
        kept = {}
        with mock.patch("gesture_control.face_id.keychain_read", side_effect=lambda service, account: kept.get(account)), \
                mock.patch("gesture_control.face_id.keychain_write",
                           side_effect=lambda service, account, value: kept.__setitem__(account, value)):
            store = KeychainFaces("test voices", width=256, looks=6)
            prints = np.stack([_unit(seed) for seed in range(VOICE_ENROL_SENTENCES)])
            store.add("Rohan", prints)
            self.assertLessEqual(len(kept["Rohan"]), 2732)  # one Keychain item, as a face look
            loaded = store.load()
        self.assertEqual(loaded["Rohan"].shape, (VOICE_ENROL_SENTENCES, 256))
        self.assertTrue(np.allclose(loaded["Rohan"], prints, atol=1e-2))


class Ear(unittest.TestCase):
    def test_each_sentence_comes_with_its_voice(self):
        class Voices:
            def read(self, pcm):
                return "print", len(pcm) / 2 / 16000

        ear = WhisperEar(lambda pcm, listen=None: {"text": "Ruby, hello.", "language": "en"}, LoudIsSpeech())
        ear.voices = Voices()
        results = settle(ear, feed(ear, audio(1.0, True) + audio(0.7, False)))
        self.assertEqual(results, ["Ruby, hello."])
        voiceprint, seconds = ear.take_voice()
        self.assertEqual(voiceprint, "print")
        self.assertGreater(seconds, 1.0)
        self.assertIsNone(ear.take_voice())

    def test_a_failed_voice_read_does_not_stop_hearing(self):
        class Broken:
            def read(self, pcm):
                raise RuntimeError("model failed")

        ear = WhisperEar(lambda pcm, listen=None: {"text": "Ruby, hello.", "language": "en"}, LoudIsSpeech())
        ear.voices = Broken()
        with mock.patch("builtins.print"):
            results = settle(ear, feed(ear, audio(1.0, True) + audio(0.7, False)))
        self.assertEqual(results, ["Ruby, hello."])
        self.assertIsNone(ear.take_voice())


class RubyVoice(unittest.TestCase):
    def listener(self):
        listener = ruby.RubyListener()
        listener._voices = object()
        listener._voice_store = mock.Mock()
        listener._voice_store.load.return_value = {"Rohan": np.stack([_unit(1)])}
        return listener

    def test_the_requests(self):
        self.assertEqual(ruby.voice_request("learn my voice i m rohan"), ("learn", "Rohan"))
        self.assertEqual(ruby.voice_request("i am rohan and learn my voice"), ("learn", "Rohan"))
        self.assertEqual(ruby.voice_request("learn my voice"), ("learn", None))
        self.assertEqual(ruby.voice_request("forget my voice"), ("forget", None))
        self.assertEqual(ruby.voice_request("who is speaking"), ("who", None))
        self.assertIsNone(ruby.voice_request("learn my face"))

    def test_learning_keeps_the_sentences_and_does_not_answer_them(self):
        listener = self.listener()
        listener._voice_request("learn", "Rohan", 0)
        self.assertIn("twenty seconds", listener._replies[-1].text)
        with mock.patch("builtins.print"):
            for n in range(VOICE_ENROL_SENTENCES):
                self.assertTrue(listener._voice_heard((_unit(n), 3.0), "the quick brown fox", 1 + n))
        for _ in range(100):
            if listener._voice_prints:
                break
            time.sleep(0.01)
        listener._voice_store.add.assert_called_once()
        self.assertEqual(listener._voice_store.add.call_args[0][0], "Rohan")
        self.assertIsNone(listener._voice_enrol)

    def test_stop_learning_stops(self):
        listener = self.listener()
        listener._voice_request("learn", "Rohan", 0)
        self.assertTrue(listener._voice_heard((_unit(1), 3.0), "Ruby, stop learning.", 1))
        self.assertIsNone(listener._voice_enrol)
        listener._voice_store.add.assert_not_called()

    def test_who_is_speaking_says_only_what_the_check_said(self):
        listener = self.listener()
        listener._voice_prints = {"Rohan": np.stack([_unit(1)])}
        with mock.patch("builtins.print"):
            listener._voice_heard((_unit(1), 3.0), "Ruby, who is speaking?", 0)
        listener._voice_request("who", None, 0)
        self.assertEqual(listener._replies[-1].text, "That sounds like Rohan.")
        with mock.patch("builtins.print"):
            listener._voice_heard((_unit(50), 3.0), "Ruby, who is speaking?", 1)
        listener._voice_request("who", None, 1)
        self.assertEqual(listener._replies[-1].text, "I don't know this voice.")

    def test_no_model_means_no_voices(self):
        listener = ruby.RubyListener()
        listener._voice_request("learn", "Rohan", 0)
        self.assertIn("isn't on", listener._replies[-1].text)


if __name__ == "__main__":
    unittest.main()
