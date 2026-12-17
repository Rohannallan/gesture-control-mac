"""The two-wheeled robot: what MuJoCo makes of the amps in its motors, its room, and the circuit that drives it."""

import math
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

from gesture_control.bench import Bench
from gesture_control.circuit import MOTOR_K
from gesture_control.manipulate import Hand
from gesture_control.robot_body import BOX, ROOM, START, Body
from gesture_control.robot_floor import MAZE
from gesture_control.workshop_words import steps


def _drive(body, volts, seconds):
    """Turns the wheels with so many volts on each motor, of 6 ohms. The amps at the end."""
    amps = turns = 0.0, 0.0
    for _ in range(round(seconds / 0.002)):
        amps = [(v - MOTOR_K * turn) / 6 for v, turn in zip(volts, turns)]
        turns = body.step(amps, (False, False), 0.002)
    return amps


def _faces(body):
    _, turn = body.place()
    return math.degrees(math.atan2(-turn[0, 1], turn[1, 1]))


class OnItsWheels(unittest.TestCase):
    def setUp(self):
        self.body = Body()

    def test_it_stands_still_without_current(self):
        _drive(self.body, (0.0, 0.0), 1.0)
        np.testing.assert_allclose(self.body.place()[0][:2], START[:2], atol=0.002)
        self.assertEqual(self.body.bumps, 0)

    def test_the_same_in_both_motors_drives_it_straight_on_and_turned_round_back(self):
        _drive(self.body, (3.6, 3.6), 1.5)
        x, y, _ = self.body.place()[0]
        self.assertAlmostEqual(x, START[0], delta=0.01)
        self.assertGreater(y, START[1] + 0.2)
        _drive(self.body, (-3.6, -3.6), 0.6)
        self.assertLess(self.body.moves(), -0.1)

    def test_it_stops_soon_after_the_current_does(self):
        _drive(self.body, (3.6, 3.6), 1.0)
        start = self.body.place()[0][1]
        _drive(self.body, (0.0, 0.0), 1.0)
        self.assertLess(self.body.place()[0][1] - start, 0.04)

    def test_it_goes_as_fast_when_the_circuit_is_worked_out_less_often(self):
        speeds = []
        for every in (0.002, 0.05):
            body, turns = Body(), (0.0, 0.0)
            for _ in range(round(1.0 / every)):
                turns = body.step([(3.6 - MOTOR_K * turn) / 6 for turn in turns], (False, False), every)
            speeds.append(body.moves())
        self.assertAlmostEqual(*speeds, delta=0.01)

    def test_the_left_wheel_alone_turns_it_to_the_right(self):
        _drive(self.body, (3.6, 0.0), 0.8)
        self.assertLess(_faces(self.body), -10)

    def test_a_wall_stops_it_and_its_motors_draw_more(self):
        free = _drive(self.body, (3.6, 3.6), 1.5)
        pushing = _drive(self.body, (3.6, 3.6), 3.0)
        self.assertGreaterEqual(self.body.bumps, 1)
        self.assertLess(self.body.place()[0][1], ROOM[1] / 2)
        self.assertGreater(pushing[0], 1.3 * free[0])

    def test_its_sensor_sees_the_nearest_thing_before_it(self):
        _, wall = self.body.sees(0)
        self.assertAlmostEqual(wall, 100 * (ROOM[1] / 2 - START[1] - 0.142), delta=1)
        self.body.boxes[0] = START[0], START[1] + 0.142 + 0.20 + BOX / 2, 0.0
        self.body.put_boxes()
        self.assertAlmostEqual(self.body.sees(0)[1], 20, delta=0.5)

    def test_while_a_hand_has_it_it_hangs_there_and_then_stands_there(self):
        self.body.hold((0.2, 0.1, 90.0))
        _drive(self.body, (3.6, 3.6), 0.5)
        np.testing.assert_allclose(self.body.place()[0][:2], (0.2, 0.1), atol=0.01)
        _drive(self.body, (0.0, 0.0), 1.0)  # with its wheels turning it would jump ahead
        self.body.hold(None)
        _drive(self.body, (0.0, 0.0), 0.3)
        np.testing.assert_allclose(self.body.place()[0][:2], (0.2, 0.1), atol=0.01)
        self.assertAlmostEqual(_faces(self.body), 90, delta=1)


class _Bench(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.bench, self.now = Bench(projects=Path(folder.name)), 0.0
        self.bench.open("electronics bench")
        self.shop = self.bench.workshop
        self.addCleanup(self.shop.boards.close)

    def ask(self, *sentences):
        for sentence in sentences:
            found = steps(f"Ruby, {sentence}", self.bench.names, tuple(self.bench.models()), alone=False)
            self.assertTrue(found, sentence)
            for command, what in found:
                said = self.bench.do(command, self.now, {}, what)
        return said

    def wait(self, seconds, hands=None):
        for _ in range(round(seconds * 60)):
            self.now += 1 / 60
            self.shop.hands(self.now, 1 / 60, hands or {})
            self.bench.step(self.now, hands or {})
            self.shop.advance(self.now, 1 / 60)

    def ready(self):
        self.ask("build me a robot")
        self.wait(0.1)
        until = time.perf_counter() + 60
        while self.shop.boards.making and time.perf_counter() < until:
            time.sleep(0.02)
            self.wait(1 / 60)
        self.shop.boards.off("arduino nano")


class TheCircuitDrives(_Bench):
    def test_the_ready_one_is_whole_and_keeps_off_the_walls(self):
        self.ready()
        body = self.shop.floor.body
        self.wait(0.5)
        np.testing.assert_allclose(body.place()[0][:2], START[:2], atol=0.005)  # the power is off
        self.ask("switch it on")
        been = []
        for _ in range(24):
            self.wait(0.5)
            been.append(body.place()[0][:2])
        self.assertEqual(body.bumps, 0)
        self.assertGreater(np.sum(np.linalg.norm(np.diff(been, axis=0), axis=1)), 0.8)
        self.assertFalse(self.shop.state.burnt)

    def test_time_that_stands_still_holds_it_and_rewind_takes_it_back(self):
        self.ready()
        self.ask("switch it on")
        body = self.shop.floor.body
        self.wait(1.0)
        before = body.place()[0][1]
        self.wait(1.0)
        self.assertGreater(body.place()[0][1], before + 0.1)
        self.ask("rewind 1 second")
        self.assertAlmostEqual(body.place()[0][1], before, delta=0.07)
        there = body.place()[0]
        self.wait(0.5)
        np.testing.assert_allclose(body.place()[0], there)

    def test_a_motor_straight_on_the_battery_drives_too(self):
        self.ask("expert mode", "give me a motor", "connect the battery plus to the motor one end",
                 "connect the battery minus to the motor other end", "put it on wheels", "switch it on")
        self.wait(0.4)
        self.assertLess(_faces(self.shop.floor.body), -5)

    def test_without_a_motor_it_says_what_is_missing(self):
        self.ask("expert mode")
        self.assertIn("no motor", self.ask("put it on wheels"))
        self.assertFalse(self.shop.on_floor)

    def test_the_lesson_takes_it_back_to_the_table(self):
        self.ready()
        self.ask("learner mode")
        self.assertFalse(self.shop.on_floor)


class TheRoom(_Bench):
    def setUp(self):
        super().setUp()
        self.ready()
        self.floor = self.shop.floor

    def hand(self, at, pinched):
        return {"a": Hand(self.floor.in_scene((*at, BOX)), None, pinched)}

    def carry(self, start, end):
        self.wait(0.1, self.hand(start, False))
        for share in np.linspace(0, 1, 12):
            self.wait(0.05, self.hand(np.add(start, np.subtract(end, start) * share), True))
        self.wait(0.1, self.hand(end, False))

    def test_a_pinch_carries_the_robot(self):
        self.carry(START[:2], (0.3, 0.1))
        np.testing.assert_allclose(self.floor.body.place()[0][:2], (0.3, 0.1), atol=0.03)
        self.assertEqual(self.floor.held(), {})

    def test_a_box_comes_from_the_pile_and_goes_back_there(self):
        self.carry((0.98, -0.25), (0.3, 0.2))
        (x, y, _), = self.floor.body.boxes.values()
        np.testing.assert_allclose((x, y), (0.3, 0.2), atol=0.03)
        self.carry((0.3, 0.2), (1.0, 0.1))
        self.assertEqual(self.floor.body.boxes, {})

    def test_a_box_let_go_on_the_robot_lands_beside_it(self):
        self.floor.place_box(0, *START[:2])
        at = self.floor.body.boxes[0][:2]
        self.assertGreater(np.linalg.norm(np.subtract(at, START[:2])), 0.12)

    def test_a_box_asked_for_with_the_wall_before_it_stays_in_the_room(self):
        self.floor.body.hold((0.0, 0.3, 0.0))
        self.floor.body.hold(None)
        self.ask("put a box in front of it")
        self.assertEqual(len(self.floor.body.boxes), 1)

    def test_what_is_in_hand_is_let_go_when_the_table_is_asked_for(self):
        self.wait(0.1, self.hand(START[:2], False))
        self.wait(0.2, self.hand(START[:2], True))
        self.assertEqual(self.floor.held(), {"a": "robot"})
        self.ask("back to the table")
        self.assertIsNone(self.floor.body.held)

    def test_the_words(self):
        self.ask("make a maze")
        self.assertEqual(len(self.floor.body.boxes), len(MAZE))
        self.assertIn("All the boxes", self.ask("put a box in front of it"))
        self.ask("clear the room", "add a box")
        self.assertEqual(len(self.floor.body.boxes), 1)
        self.ask("follow the robot")
        self.assertTrue(self.floor.following)
        self.ask("show the whole room")
        self.wait(4)
        self.assertFalse(self.floor.following)
        self.ask("back to the table")
        self.assertFalse(self.shop.on_floor)
        self.ask("open the robot drawer")
        self.assertFalse(self.shop.on_floor)
        self.ask("let it drive")
        self.assertTrue(self.shop.on_floor)

    def test_all_that_is_placed_is_drawn_and_has_one_place(self):
        names = [part.name for part in self.shop.drawn]
        self.assertEqual(len(names), len(set(names)))
        self.assertLessEqual(set(self.shop.cables()), set(names))
        self.assertTrue(all(np.isfinite(at).all() for at in self.shop.matrices().values()))

    def test_ruby_is_told_where_it_is(self):
        told = self.shop.told()["robot"]
        self.assertEqual(told["robot_at_cm_from_the_middle"], [round(100 * v) for v in START[:2]])
        self.assertEqual(told["distance_sensors_look"], {"distance sensor": "ahead"})


if __name__ == "__main__":
    unittest.main()
