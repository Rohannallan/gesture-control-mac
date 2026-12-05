"""What is in a hand (owner, 5 December 2026): Ruby's answer, sure only at OBJECT_SURE_SCORE."""

import unittest
from gesture_control.ruby import Command, CommandInterpreter
from gesture_control.surroundings import Surroundings, holding_reply, seen_reply


def _found(things=(), in_hand=(), people=1, scores=()):
    return Surroundings(people, tuple(things), tuple(in_hand), tuple(scores))


class Answers(unittest.TestCase):
    def test_holding_says_plainly_when_sure_and_might_when_not(self):
        hands = ("a hand",)
        self.assertEqual(holding_reply(_found(["mouse"], ["mouse"], scores=[("mouse", 0.85)]), hands),
                         "You're holding a mouse.")
        self.assertEqual(holding_reply(_found(["remote"], ["remote"], scores=[("remote", 0.35)]), hands),
                         "It might be a remote, but I'm not sure.")
        self.assertEqual(holding_reply(_found(["cell phone"], ["cell phone"], scores=[("cell phone", 0.9)]), hands),
                         "You're holding a phone.")

    def test_holding_says_why_it_cannot_tell(self):
        self.assertIn("can't see your hands", holding_reply(_found(), ()))
        self.assertIn("can't make out anything", holding_reply(_found(["tv"], scores=[("tv", 0.9)]), ("a hand",)))
        self.assertIn("haven't had a look", holding_reply(None, ("a hand",)))

    def test_seen_counts_people_and_names_things(self):
        self.assertEqual(seen_reply(_found(["chair", "tv"], scores=[("chair", 0.8), ("tv", 0.54)])),
                         "I can see one person, a chair. Maybe a TV.")
        self.assertEqual(seen_reply(_found(people=2)), "I can see 2 people, and nothing else I can name.")

    def test_the_questions_are_heard(self):
        parser = CommandInterpreter()
        for text, expected in (("Ruby, what am I holding?", Command.HOLDING),
                               ("Ruby, what's in my hand", Command.HOLDING),
                               ("Ruby, what do you see?", Command.SEE),
                               ("Ruby, who do you see?", Command.WHO)):
            with self.subTest(text=text):
                self.assertIs(parser.accept({"text": text}, 1), expected)


if __name__ == "__main__":
    unittest.main()
