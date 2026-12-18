"""The lessons of the electronics bench: each can be done from its start to its end as the simulator has it, and they
are found by name, laid out on the mat, kept when done and told to Ruby."""

import shutil
import tempfile
import unittest
from pathlib import Path

from gesture_control import circuit_project
from gesture_control.bench import Bench
from gesture_control.circuit_courses import ARDUINO, COURSES, ROBOT, lesson_called
from gesture_control.circuit_library import kind_of
from gesture_control.circuit_parts import BODIES, kit_places
from gesture_control.circuit_words import BENCH, understood
from gesture_control.workshop_words import steps
from tests.test_circuit import DT, needs_spice

TOOLS = bool(shutil.which("arduino-cli") and shutil.which("node"))  # to compile what runs on the Arduino
_TRIES = 12  # of each step, at most, before it counts as stuck


class _Bench(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.folder = Path(place.name)
        self.bench, self.t = Bench(projects=self.folder), 0.0
        self.bench.open(BENCH)
        self.shop = self.bench.workshop
        self.addCleanup(self.shop.boards.close)

    def see(self, seconds):
        for _ in range(max(round(seconds / DT), 1)):
            self.t += DT
            self.shop.hands(self.t, DT, {})
            self.bench.step(self.t, {})
            self.shop.advance(self.t, DT)

    def ask(self, text):
        found = steps("Ruby, " + text, self.bench.names, tuple(self.bench.models()), alone=False)
        self.assertIsNotNone(found, text)
        said = [self.bench.do(command, self.t, {}, what) for command, what in found]
        self.see(0.3)
        return said


@needs_spice
class EveryLesson(_Bench):
    def walk(self, number):
        """Goes through a lesson as one who answers right, asks for each step to be done, and builds the last one."""
        self.ask(f"lesson {number}")
        lesson = self.shop.lesson
        self.assertIs(lesson.course, COURSES[number - 1])
        tries = 0
        while not lesson.finished:
            at, step = lesson.at, lesson.step
            if step.asks:
                self.ask(f"answer {step.right + 1}")
            elif step.alone:
                for ends in step.joins if tries == 0 else ():  # built once, then only worked again
                    self.assertIsNone(self.shop.asking.join(*ends), ends)
                for sentence in step.does:
                    self.ask(sentence)
                self.see(3.0)
            elif step.done is None and not step.joins:
                self.ask("next")
            else:
                self.ask("do this step for me")
                self.see(2.5)
            tries = 0 if lesson.at != at else tries + 1
            self.assertLess(tries, _TRIES, f"lesson {number} is stuck at {step.title}")
        self.assertIn(f"That is lesson {number} done", lesson.words(lesson.step.do))
        self.assertIn(lesson.course.title, self.shop.learnt)
        self.assertIn(lesson.course.title, circuit_project.learnt(self.folder))

    def test_each_one_to_its_end(self):
        for number, course in enumerate(COURSES, 1):
            if course in (ARDUINO, ROBOT) and not TOOLS:
                continue
            with self.subTest(course.title):
                self.walk(number)

    def test_the_lessons_are_shown_and_one_is_begun_from_them(self):
        self.assertIn("18 lessons, 0 done", self.ask("show the lessons")[0])
        self.assertTrue(self.shop.choosing)
        self.assertIn("course 18", self.shop.buttons())
        self.shop.learnt.add(COURSES[0].title)
        self.ask("lesson 3")
        self.assertEqual(self.shop.lesson.course, COURSES[2])
        self.assertFalse(self.shop.choosing)
        self.ask("next lesson")
        self.assertEqual(self.shop.lesson.course, COURSES[1], "the first that is not done")
        told = self.shop.told()["lessons"]
        self.assertEqual((len(told), told[COURSES[0].title], told[COURSES[1].title]), (18, "done", "not yet"))
        self.assertIn("There is no lesson called cooking", self.ask("teach me about cooking")[0])


class Words(unittest.TestCase):
    def test_a_lesson_is_found_by_its_number_or_what_it_is_about(self):
        for said, course in (("lesson 3", 2), ("start lesson two", 1), ("lesson number five", 4),
                             ("the transistor lesson", 7), ("teach me about capacitors", 5),
                             ("teach me about the arduino", 16), ("learn about relays", 9),
                             ("teach me about op amps", 12)):
            command, what = understood(said, {})
            self.assertEqual((command, lesson_called(what)), ("lesson", COURSES[course]), said)
        self.assertIsNone(lesson_called("19"))
        self.assertIsNone(lesson_called("cooking"))
        self.assertEqual(understood("show the lessons", {}), ("lessons", None))
        self.assertEqual(understood("next lesson", {}), ("lesson", None))
        self.assertEqual(understood("skip lesson", {})[0], "expert")


class Kept(unittest.TestCase):
    def test_the_lessons_done_are_kept_and_a_wrong_file_is_said(self):
        with tempfile.TemporaryDirectory() as place:
            self.assertEqual(circuit_project.learnt(place), set())
            circuit_project.keep_learnt(place, {COURSES[1].title, COURSES[0].title})
            self.assertEqual(circuit_project.learnt(place), {COURSES[0].title, COURSES[1].title})
            (Path(place) / "lessons.json").write_text('{"version": 9, "learnt": []}', encoding="utf-8")
            with self.assertRaises(ValueError):
                circuit_project.learnt(place)


class Laid(unittest.TestCase):
    def test_each_kit_lies_on_the_mat_beside_the_board(self):
        for course in COURSES:
            with self.subTest(course.title):
                places = kit_places(course.kit)
                self.assertEqual(set(places), set(course.kit))
                for name, at in places.items():
                    if kind_of(name).device.kind in BODIES:
                        self.assertIsNone(at)
                        continue
                    first = at[0] if isinstance(at[0], tuple) else at
                    self.assertLess(first[0], 40, name)
                    self.assertGreater(first[1], -26, name)
                self.assertEqual(len(set(map(str, places.values()))), len(places) - sum(
                    kind_of(name).device.kind in BODIES for name in places) + any(
                    kind_of(name).device.kind in BODIES for name in places), "no two in one place")

    def test_each_part_of_every_lesson_is_one_the_bench_has(self):
        for course in COURSES:
            for name in course.kit:
                self.assertIsNotNone(kind_of(name), name)
            for step in course.steps:
                for ends in step.joins:
                    for name, end in ends:
                        self.assertTrue(name in course.kit or name in ("battery", "plus rail", "minus rail"),
                                        f"{course.title}: {name}")


if __name__ == "__main__":
    unittest.main()
