"""Calls for help and "I'm okay" in English, Hindi and Telugu (real-world plan P6)."""

import unittest

from emergency.help_words import heard


class Words(unittest.TestCase):
    def test_calls_for_help_in_three_languages_and_scripts(self):
        for text, language in (("Help! Help me!", "en"), ("Somebody help, call an ambulance", "en"),
                               ("Bachao!", "hi"), ("बचाओ", "hi"), ("मदद करो", "hi"), ("بچاؤ", "hi"),
                               ("Kapadandi", "te"), ("కాపాడండి", "te"), ("సహాయం చేయండి", "te")):
            self.assertEqual(heard(text)[:2], ("help", language), text)

    def test_okay_in_three_languages(self):
        for text, language in (("I'm okay.", "en"), ("I am fine", "en"), ("मैं ठीक हूँ", "hi"),
                               ("main theek hoon", "hi"), ("నేను బాగున్నాను", "te")):
            self.assertEqual(heard(text)[:2], ("okay", language), text)

    def test_not_okay_is_never_okay_and_counts_as_help(self):
        for text in ("I'm not okay", "I am not fine", "main theek nahi hoon", "मैं ठीक नहीं हूँ", "బాగాలేదు"):
            self.assertEqual(heard(text)[0], "help", text)

    def test_whispers_spellings_are_heard_by_sound(self):
        # What Whisper wrote for the Mac's Telugu voice (bench, 10 December 2026).
        for text in ("Lakshin Chandi", "RAKSHIN CHANDI", "का पाड़न्डी"):
            self.assertEqual(heard(text)[0], "help", text)
        # Missed at HELP_NEAR 0.3, the price of not hearing "Mother Dairy" as "madad karo".
        self.assertIsNone(heard("सहायों जे अन्डी"))

    def test_okay_is_never_heard_by_sound(self):
        self.assertEqual(heard("मैं ठीक हूँ")[0], "okay")
        self.assertIsNone(heard("Mæk tí hún"))  # Whisper's guess at "main theek hoon": missed, not guessed

    def test_sound_alikes_of_short_words_are_not_help(self):
        for text in ("बच्चे कहाँ हैं", "madam come here", "मैडम आ गई", "मदर देरी से दूद लाओ"):
            self.assertIsNone(heard(text), text)

    def test_ordinary_talk_is_nothing(self):
        for text in ("pass me the water", "that was helpful", "chalo chalte hain", "ఎక్కడికి వెళ్తున్నావు",
                     "okay let's go", ""):
            self.assertIsNone(heard(text), text)


if __name__ == "__main__":
    unittest.main()
