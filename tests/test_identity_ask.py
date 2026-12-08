"""Requests to know a person, in any words (docs/identity/PLAN.md, I1; owner, 7 December 2026)."""

import unittest
from unittest import mock

from gesture_control import ruby
from gesture_control.identity_ask import BODY, CHECK, FACE, LEARN, VOICE, Ask, ask, told_height, told_tape


class Wordings(unittest.TestCase):
    def test_each_signal_in_many_words(self):
        cases = {
            "do a facial recognition": Ask(FACE, LEARN),
            "turn on face recognition": Ask(FACE, LEARN),
            "remember me": Ask(FACE, LEARN),
            "remember me my name is asha": Ask(FACE, LEARN, "Asha"),
            "register nani": Ask(FACE, LEARN, "Nani"),
            "this is nani remember her": Ask(FACE, LEARN, "Nani"),
            "do facial recognition on nani": Ask(FACE, LEARN, "Nani"),
            "start voice recognition": Ask(VOICE, LEARN),
            "learn nani s voice": Ask(VOICE, LEARN, "Nani"),
            "do a body scan": Ask(BODY, LEARN),
            "scan my body": Ask(BODY, LEARN),
            "measure me": Ask(BODY, LEARN),
            "do a full body scan for rohan": Ask(BODY, LEARN, "Rohan"),
            "who is this": Ask(FACE, CHECK),
        }
        for phrase, expected in cases.items():
            with self.subTest(phrase):
                self.assertEqual(ask(phrase), expected)

    def test_someone_else_unnamed_is_asked_for_a_name(self):
        for phrase in ("run a body scan on her", "learn her voice", "register her", "turn on face recognition for him"):
            with self.subTest(phrase):
                self.assertTrue(ask(phrase).other)

    def test_other_sentences_are_left_alone(self):
        for phrase in ("remember to buy milk", "scan the document", "register this", "tell me a joke",
                       "do the dishes", "take a picture", "start the medical layer", ""):
            with self.subTest(phrase):
                self.assertIsNone(ask(phrase))


class Routing(unittest.TestCase):
    def request(self, phrase):
        listener = ruby.RubyListener()
        return listener, listener._identity_request(ask(phrase), 0)

    def test_face_goes_to_the_camera_with_the_name(self):
        _, request = self.request("register nani")
        self.assertEqual((request.command, request.argument), (ruby.Command.ENROL, "Nani"))

    def test_body_goes_to_the_camera_as_a_scan(self):
        _, request = self.request("do a body scan")
        self.assertEqual((request.command, request.argument), (ruby.Command.BODY_SCAN, None))

    def test_who_is_this_only_looks(self):
        self.assertIs(self.request("who is this")[1].command, ruby.Command.WHO)

    def test_voice_is_learnt_here(self):
        listener = ruby.RubyListener()
        with mock.patch.object(listener, "_voice_request") as voice:
            self.assertIsNone(listener._identity_request(ask("learn nani s voice"), 5))
        voice.assert_called_once_with("learn", "Nani", 5)

    def test_an_unnamed_other_person_is_asked_for_first(self):
        listener, request = self.request("scan her body")
        self.assertIsNone(request)
        self.assertIn("name", listener._replies[-1].text)


class Height(unittest.TestCase):
    def test_heights_in_the_words_people_use(self):
        self.assertEqual(told_height("my height is 178 centimetres"), (None, 178.0))
        self.assertEqual(told_height("i am 178 cm tall"), (None, 178.0))
        self.assertAlmostEqual(told_height("i m 5 foot 10")[1], 177.8)
        self.assertEqual(told_height("nani s height is 1 52 metres"), ("Nani", 152.0))
        self.assertEqual(told_height("rohan is 178 cm tall"), ("Rohan", 178.0))

    def test_not_a_height(self):
        for phrase in ("what is my height", "my height is 12 cm", "she is 160 cm", "i am fine", "the room is 300 cm"):
            self.assertIsNone(told_height(phrase), phrase)


class Tape(unittest.TestCase):
    """A tape measurement said to Ruby, to check the body scan against (docs/identity/MEASURE_PLAN.md, M6)."""

    def test_tape_measurements_in_the_words_people_use(self):
        self.assertEqual(told_tape("my waist is 86 centimetres"), (None, "waist", 86.0))
        self.assertEqual(told_tape("my chest measures 98 point 5 cm"), (None, "chest", 98.5))
        self.assertEqual(told_tape("nani s hips are 102 cm"), ("Nani", "hips", 102.0))
        self.assertEqual(told_tape("remember my thigh circumference is 55 centimetres"), (None, "thigh", 55.0))

    def test_not_a_tape_measurement(self):
        for phrase in ("my waist is small", "my height is 178 centimetres", "my waist is 5 cm", "her waist is 70 cm",
                       "the table is 90 cm"):
            self.assertIsNone(told_tape(phrase), phrase)
        self.assertIsNone(told_height("my waist is 86 centimetres"))


if __name__ == "__main__":
    unittest.main()
