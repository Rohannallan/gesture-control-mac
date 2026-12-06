"""Languages: English by default; Hindi heard by itself; Telugu once asked for; never for alerts."""

import unittest
from unittest import mock

from gesture_control import kokoro_voice
from gesture_control.languages import NOT_FOR_ALERTS, SWITCHED, addressed, asked_language, instruction, script
from gesture_control.openai_ruby import model_messages
from gesture_control.whisper_serve import choose


class Hearing(unittest.TestCase):
    # Whisper's scores on the Mac's voices, 6 December 2026 (whisper_serve.py)
    INDIAN_ENGLISH = {"en": 0.976, "hi": 0.0}
    HINDI = {"en": 0.003, "hi": 0.953, "ur": 0.029}
    TELUGU = {"en": 0.014, "hi": 0.44, "te": 0.002, "ta": 0.178}

    def test_english_stays_english_whatever_is_expected(self):
        for listen in (None, "hi", "te"):
            self.assertEqual(choose(self.INDIAN_ENGLISH, listen), "en")

    def test_hindi_is_heard_by_itself(self):
        self.assertEqual(choose(self.HINDI, None), "hi")

    def test_telugu_only_when_expected(self):
        self.assertEqual(choose(self.TELUGU, None), "hi")  # Whisper cannot tell it from Hindi
        self.assertEqual(choose(self.TELUGU, "te"), "te")


class Words(unittest.TestCase):
    def test_the_script_of_a_text(self):
        self.assertEqual([script("Hello."), script("मैं ठीक हूँ"), script("నేను బాగానే ఉన్నాను")], ["en", "hi", "te"])

    def test_her_name_in_each_script(self):
        for text in ("Ruby, मैं ठीक हूँ.", "रुबी, मुझे मदद चाहिए.", "రోబి నేను బాగానే ఉన్నాను."):
            self.assertTrue(addressed(text))
        self.assertFalse(addressed("मेरे सीने में दर्द हो रहा है।"))

    def test_asking_for_a_language_in_each_language(self):
        self.assertEqual(asked_language("speak telugu"), "te")
        self.assertEqual(asked_language("talk to me in hindi"), "hi")
        self.assertEqual(asked_language("switch to english"), "en")
        self.assertIsNone(asked_language("i like hindi films"))
        self.assertEqual(asked_language("रूबी, तेलुगु में बात करो", "hi"), "te")
        self.assertEqual(asked_language("రూబీ, ఇంగ్లీష్ లో మాట్లాడు", "te"), "en")
        self.assertIsNone(asked_language("हिंदी फ़िल्म अच्छी है", "hi"))  # a language named, no asking

    def test_her_answers_are_in_the_language_asked(self):
        self.assertEqual({code: script(line) for code, line in SWITCHED.items()}, {"en": "en", "hi": "hi", "te": "te"})
        self.assertEqual(instruction("en"), "")
        system = model_messages("नमस्ते", (), {}, {"reply_language": "hi"})[0]["content"]
        self.assertIn("Answer in Hindi, in Devanagari script", system)

    def test_alerts_are_said_to_need_english(self):
        self.assertIn("in English", NOT_FOR_ALERTS)
        self.assertIn("112", NOT_FOR_ALERTS)


class Voice(unittest.TestCase):
    def test_the_voice_follows_the_script(self):
        speaker = kokoro_voice.KokoroSpeaker.__new__(kokoro_voice.KokoroSpeaker)
        speaker._voice, speaker._language = "af_bella", "en-us"
        speaker._model = mock.Mock()
        speaker._model.create.return_value = ("audio", 24000)
        with mock.patch.object(kokoro_voice, "say_telugu", return_value=("telugu", 24000)) as telugu:
            self.assertEqual(speaker.render("నమస్తే"), ("telugu", 24000))
            telugu.assert_called_once()
        speaker.render("नमस्ते")
        speaker.render("Hello.")
        self.assertEqual([call.kwargs["voice"] for call in speaker._model.create.call_args_list],
                         ["hf_alpha", "af_bella"])


if __name__ == "__main__":
    unittest.main()


class Ruby(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path

        from gesture_control import ruby
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.object(ruby, "PREFERENCES_PATH", Path(folder.name) / "preferences.json")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.listener = ruby.RubyListener()
        self.parser = ruby.CommandInterpreter(session=True)

    def hear(self, text, language, status=None):
        self.listener.gesture_status = lambda: status or {"gesture_layer": "running"}
        self.listener._route_spoken({"text": text, "language": language}, self.parser)

    def test_a_hindi_sentence_to_her_is_a_conversation_in_hindi_and_changes_nothing(self):
        self.hear("रुबी, आज मौसम कैसा है?", "hi")
        turn, text, phrase, directed, _, _, preferences = self.listener._pending_task
        self.assertEqual((text, phrase, preferences["reply_language"]), ("रुबी, आज मौसम कैसा है?", "spoken hi", "hi"))
        self.assertEqual(list(self.listener._commands), [])

    def test_not_said_to_her_it_is_ignored(self):
        self.hear("आज मौसम अच्छा है", "hi")
        self.assertIsNone(self.listener._pending_task)

    def test_she_starts_in_english_and_telugu_asked_for_lasts_while_she_is_on(self):
        self.assertEqual(self.listener._language, "en")
        self.hear("రూబీ, తెలుగులో మాట్లాడు", "te")
        self.assertEqual(self.listener._language, "te")
        self.assertEqual(self.listener._replies[-1].text, SWITCHED["te"])
        from gesture_control import ruby
        self.assertFalse(ruby.PREFERENCES_PATH.exists())  # never saved
        self.assertEqual(ruby.RubyListener()._language, "en")  # the next time she starts

    def test_during_an_alert_she_says_in_english_how_to_answer_and_asks_no_model(self):
        for status in ({"incident": {"phase": "checking on them"}},
                       {"rooms": [{"room": "Grandmother's room", "incident": {"phase": "checking on them"}}]}):
            self.listener._replies.clear()
            self.hear("रुबी, मैं ठीक हूँ", "hi", status)
            self.assertEqual(self.listener._replies[-1].text, NOT_FOR_ALERTS)
            self.assertIsNone(self.listener._pending_task)
            self.assertEqual(list(self.listener._commands), [])
