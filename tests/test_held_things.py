"""What is in a hand (owner, 5 December 2026): a closer look at each hand, and Ruby's answer."""

import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from gesture_control.perception import ObjectDetector, hand_crop
from gesture_control.ruby import Command, CommandInterpreter
from gesture_control.surroundings import Surroundings, holding_reply, seen_reply


class CloserLook(unittest.TestCase):
    def test_the_crop_is_a_square_around_the_hand_inside_the_frame(self):
        left, top, right, bottom = hand_crop((0.45, 0.45, 0.55, 0.55), 1000, 800)
        self.assertEqual(right - left, bottom - top)
        self.assertEqual(right - left, 250)  # 2.5 times the hand's 100 px
        self.assertAlmostEqual((left + right) / 2, 500, delta=1)
        edge = hand_crop((0.95, 0.9, 1.0, 1.0), 1000, 800)
        self.assertEqual((edge[2], edge[3]), (1000, 800))  # pushed inside, not cut short
        self.assertAlmostEqual(edge[2] - edge[0], 0.1 * 800 * 2.5, delta=1)  # the hand's taller side sets it
        tiny = hand_crop((0.5, 0.5, 0.51, 0.51), 1000, 800)
        self.assertEqual(tiny[2] - tiny[0], 160)  # never smaller than OBJECT_CROP_MIN_PX

    def test_what_the_closer_look_finds_is_given_in_frame_terms(self):
        detector = ObjectDetector.__new__(ObjectDetector)
        detector._last_ms = 0
        box = SimpleNamespace(origin_x=50, origin_y=25, width=100, height=50)
        found = SimpleNamespace(detections=[SimpleNamespace(categories=[SimpleNamespace(category_name="mouse", score=0.8)],
                                                            bounding_box=box)])
        calls = []

        def detect_for_video(image, ms):
            calls.append((image.width, image.height, ms))
            return found if image.width == 200 else SimpleNamespace(detections=[])

        detector._detector = SimpleNamespace(detect_for_video=detect_for_video)
        with mock.patch("gesture_control.perception.hand_crop", return_value=(400, 300, 600, 500)):
            seen = detector.detect(np.zeros((800, 1000, 3), np.uint8), 1.0, ((0.45, 0.4, 0.55, 0.6),)).objects
        self.assertEqual([call[:2] for call in calls], [(1000, 800), (200, 200)])
        self.assertLess(calls[0][2], calls[1][2])  # each look a later timestamp
        self.assertEqual(len(seen), 1)
        for got, want in zip((seen[0].x, seen[0].y, seen[0].width, seen[0].height), (0.45, 0.40625, 0.1, 0.0625)):
            self.assertAlmostEqual(got, want, places=3)


def _found(things=(), in_hand=(), people=1, scores=()):
    return Surroundings(people, tuple(things), tuple(in_hand), tuple(scores))


class Answers(unittest.TestCase):
    def test_holding_says_plainly_when_sure_and_might_when_not(self):
        hands = ("a hand",)
        self.assertEqual(holding_reply(_found(["mouse"], ["mouse"], scores=[("mouse", 0.7)]), hands),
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
        self.assertEqual(seen_reply(_found(["chair", "tv"], scores=[("chair", 0.6), ("tv", 0.31)])),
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
