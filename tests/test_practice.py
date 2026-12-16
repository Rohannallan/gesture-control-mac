"""Practice rounds, the guided take, and the words the workshop understands."""

import threading
import unittest

import numpy as np
from scipy.spatial.transform import Rotation

from gesture_control import guided, workshop
from gesture_control.assembly import Pose
from gesture_control.bench import Bench
from gesture_control.config import WORKSHOP_DROPPED_S, WORKSHOP_MATCH, WORKSHOP_ROUNDS
from gesture_control.engine_model import engine
from gesture_control.manipulate import HOME
from gesture_control.practice import Practice, goals, off
from gesture_control.workshop_voice import Voice
from gesture_control.workshop_words import _MEANS, understood

PARTS = {part.name for part in engine()}


class Goals(unittest.TestCase):
    def test_both_ways_of_measuring_get_as_many_rounds_as_hard_and_take_turns_at_going_first(self):
        found = goals(3)
        self.assertEqual(len(found), WORKSHOP_ROUNDS)
        self.assertEqual(sum(layered for _, layered in found), WORKSHOP_ROUNDS // 2)
        self.assertEqual([layered for _, layered in found[:4]], [False, True, True, False])
        for (one, _), (other, _) in zip(found[::2], found[1::2]):
            np.testing.assert_allclose(off(HOME, one), off(HOME, other), atol=1e-6)

    def test_none_is_done_before_it_begins(self):
        for seed in range(50):
            self.assertTrue(all(off(HOME, goal)[1] > WORKSHOP_MATCH[1] for goal, _ in goals(seed)))


class Rounds(unittest.TestCase):
    def setUp(self):
        self.practice, self.t = Practice(1), 0.0
        self.goal = self.practice.goal

    def see(self, mode, pose, seconds):
        done = False
        for _ in range(round(seconds * 30)):
            self.t += 1 / 30
            done = self.practice.step(self.t, mode, pose, mode == "idle") or done
        return done

    def test_a_round_is_over_once_it_is_let_go_in_place_and_rests_there(self):
        self.assertFalse(self.see("idle", HOME, 2))
        self.assertFalse(self.see("hold", self.goal, 3))
        self.assertTrue(self.see("idle", self.goal, 1))
        (done,) = self.practice.done
        self.assertTrue(done.matched)
        self.assertAlmostEqual(done.seconds, 3, delta=0.1)  # looking at it first does not count, nor the wait after
        self.assertEqual((done.holds, done.dropped), (1, 0))

    def test_a_hold_that_breaks_is_counted_and_does_not_end_the_round(self):
        self.see("hold", self.goal, 1)
        self.assertFalse(self.see("idle", self.goal, WORKSHOP_DROPPED_S / 2))
        self.see("hold", self.goal, 1)
        self.assertTrue(self.see("idle", self.goal, 1))
        self.assertEqual((self.practice.done[0].holds, self.practice.done[0].dropped), (2, 1))

    def test_near_is_not_there(self):
        cm, degrees, _ = WORKSHOP_MATCH
        for pose in (Pose(self.goal.position + (cm * 1.2, 0, 0), self.goal.turn, self.goal.scale),
                     Pose(self.goal.position, Rotation.from_euler("x", degrees * 1.2, degrees=True) * self.goal.turn,
                          self.goal.scale), Pose(self.goal.position, self.goal.turn, self.goal.scale * 1.2)):
            self.see("hold", pose, 1)
            self.assertFalse(self.see("idle", pose, 1))

    def test_the_summary_sets_the_two_side_by_side_once_all_are_done(self):
        while self.practice.goal is not None:
            goal = self.practice.goal
            self.see("hold", goal, 1)
            self.see("idle", goal, 1)
        self.assertEqual(len(self.practice.rows()), WORKSHOP_ROUNDS)
        self.assertIn(f"{WORKSHOP_ROUNDS // 2}/{WORKSHOP_ROUNDS // 2}", self.practice.summary()[2])
        self.assertFalse(self.see("idle", HOME, 1))

    def test_a_skipped_round_is_kept_as_not_done(self):
        self.practice.skip(1.0, HOME)
        self.assertFalse(self.practice.done[0].matched)


class TheGuidedTake(unittest.TestCase):
    def test_each_goes_through_all_of_it_and_ends(self):
        for script, labels in ((guided.GRAB, {"rest", "open", "grab", "fist", "point", "talk", "face", "pinch"}),
                               (guided.gesture("swipe"), {"rest", "do"}), (guided.ORDINARY, {"ordinary"})):
            length = sum(seconds for *_, seconds in script)
            self.assertEqual({guided.asked(script, t)[0] for t in np.arange(0, length, 0.5)}, labels)
            self.assertIsNone(guided.asked(script, length))

    def test_it_says_how_often_the_cameras_saw_the_gesture(self):
        rows = []
        for mac, kreo in ((1, 1), (1, 0), (0, 0)):
            for asked in ("rest", "do"):
                for _ in range(9):
                    rows += [{"camera": "mac", "asked": asked, "hands": [0] * mac},
                             {"camera": "kreo", "hands": [0] * kreo}]
        self.assertEqual(guided.seen(rows), (3, 2, 1))


class Words(unittest.TestCase):
    def test_what_is_understood(self):
        for said, means in (("Isolate this.", ("isolate", None)), ("Ruby, undo.", ("undo", None)),
                            ("Isolate the flywheel", ("isolate", "flywheel")),
                            ("Ruby, show me piston two, please.", ("isolate", "piston 2")),
                            ("Isolate connecting rod 3", ("isolate", "connecting rod 3")),
                            ("Put it back together!", ("together", None)), ("Show everything", ("everything", None))):
            self.assertEqual(understood(said, PARTS), means, said)

    def test_the_exploded_view_however_it_is_asked_for(self):
        for said in ("Ruby, give me an exploded view.", "Can you give me the exploded view please?", "Ruby, explode it",
                     "Show me an exploded view", "Ruby, exploded view"):
            self.assertEqual(understood(said, PARTS), ("apart", None), said)

    def test_zooming(self):
        for said, means in (("Ruby, zoom into the flywheel.", ("zoom", "flywheel")),
                            ("Zoom in on piston 3", ("zoom", "piston 3")),
                            ("Can you zoom into the head cover for me?", ("zoom", "head cover")),
                            ("Zoom in to the oil pan", ("zoom", "oil pan")),
                            ("Zoom into the crank shaft", ("zoom", "crankshaft")),
                            ("Zoom into this", ("zoom", None)), ("Ruby, zoom out", ("zoom out", None))):
            self.assertEqual(understood(said, PARTS), means, said)

    def test_turning(self):
        for said, way, degrees in (
                ("Ruby, rotate everything by 30 degrees to the right.", "right", 30),
                ("Rotate it to the left", "left", 45),
                ("Turn the engine ninety degrees up", "up", 90), ("Rotate it 90\u00b0 clockwise", "clockwise", 90),
                ("Ruby, rotate it a little to the left", "left", 15), ("Turn it all the way around", "right", 360),
                ("Rotate left by 180 degrees", "left", 180),
                ("Ruby, rotate by some degrees to the right", "right", 45),
                ("Ruby. Rotated 90 degrees to the left.", "left", 90),
                ("Rotate it counter-clockwise 20 degrees", "counterclockwise", 20)):
            command, (_, by, words) = understood(said, PARTS)
            self.assertEqual((command, words, by), ("turn", way, degrees), said)
        self.assertEqual(understood("Ruby, keep rotating to the left", PARTS),
                         ("keep turning", ((0, -1, 0), None, "left")))
        self.assertEqual(understood("Ruby, stop.", PARTS), ("stop", None))

    def test_asking_running_and_hiding(self):
        for said, means in (("Ruby, what is this?", ("what", None)), ("Ruby, what's this part?", ("what", None)),
                            ("Ruby, what does the flywheel do?", ("what", "flywheel")),
                            ("Ruby, tell me about the crank shaft", ("what", "crankshaft")),
                            ("Ruby, what does a piston do?", ("what", "piston 1")),
                            ("Ruby, what are the pistons for?", ("what", "piston 1")),
                            ("Ruby, what am I holding?", ("what", None)),
                            ("Hide everything else", ("isolate", None)),
                            ("Hide the engine block", ("hide", "engine block")),
                            ("Ruby, hide this", ("hide", None)), ("Ruby, run the engine", ("run", None)),
                            ("Start the engine", ("run", None)), ("Ruby, faster", ("faster", None)),
                            ("Ruby, slow down", ("slower", None)), ("Stop the engine", ("stop", None))):
            self.assertEqual(understood(said, PARTS), means, said)
        for said in ("What is this?", "What does that do?", "Ruby, what is the time?", "Hide and seek", "Faster"):
            self.assertIsNone(understood(said, PARTS), said)

    def test_talk_is_not(self):
        for said in ("Fine.", "Yeah, fine.", "I had to undo that yesterday", "Reset", "Isolate the problem", "", "Ruby",
                     "Can you show me the flywheel of that car?", "Thank you.", "Stop",
                     "Turn left at the light", "Turn it off",
                     "Rotate the screen", "Zoom meeting at five", "Turn it up and down", "Give me a minute"):
            self.assertIsNone(understood(said, PARTS), said)

    def test_it_does_not_listen_to_itself(self):
        heard, talking = [], threading.Event()

        class Stream:
            def read(self, _):
                if len(heard) >= 2:
                    voice._running = False
                talking.set() if not talking.is_set() else talking.clear()
                heard.append(talking.is_set())
                return b"\0\0" * 10, False

        class Ear:
            fed = 0

            def AcceptWaveform(self, _):
                Ear.fed += 1
                return False
        voice = Voice.__new__(Voice)
        voice._stream, voice._ear, voice._rate, voice._running, voice._speaking = Stream(), Ear(), 16000, True, talking
        voice._loop()
        self.assertEqual((heard, Ear.fed), ([True, False, True], 1))

    def test_every_word_does_something(self):
        for command in {*_MEANS.values(), *workshop.KEYS.values()}:
            bench = Bench()
            shop = bench.workshop
            before = shop.alone, shop.fine, shop.exact, dict(shop._glides), len(shop._undo)
            said = bench.do(command, 0.0, {})
            after = shop.alone, shop.fine, shop.exact, dict(shop._glides), len(shop._undo)
            self.assertTrue(said or before != after or command in ("undo", "stop", "zoom out"), command)


if __name__ == "__main__":
    unittest.main()
