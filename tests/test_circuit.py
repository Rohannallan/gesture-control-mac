"""The electronics bench: the simulator's numbers, what burns, the hands that plug things in, and the words."""

import unittest
from unittest import mock

import numpy as np
from scipy.spatial.transform import Rotation

from gesture_control import circuit
from gesture_control.bench import Bench
from gesture_control.circuit import Device, Heat, State, solve
from gesture_control.circuit_courses import LED
from gesture_control.circuit_library import DRAWERS, make
from gesture_control.circuit_parts import BATTERY_AT, HOLES, legs, strip
from gesture_control.circuit_sense import advice, levels
from gesture_control.circuit_shop import BUTTONS
from gesture_control.circuit_words import BENCH, understood
from gesture_control.manipulate import Hand
from gesture_control.viewpoint import HALF_UP
from gesture_control.workshop_words import steps

STEPS = LED.steps
DT = 1 / 60
try:
    solve((make("battery"),), {}, State())
    INSTALLED = True
except OSError:
    INSTALLED = False
needs_spice = unittest.skipUnless(INSTALLED, "ngspice is not installed (brew install libngspice)")

BATTERY, LED = make("battery"), make("red led")
ROUND = {
    ("battery", "plus"): 1,
    ("r", "a"): 1,
    ("r", "b"): 2,
    ("red led", "long leg"): 2,
    ("red led", "short leg"): 3,
    ("battery", "minus"): 3,
}


ON_BATTERY = BATTERY_AT[0], BATTERY_AT[1] - 5


def resistor(ohms):
    return Device("r", "resistor", ("a", "b"), ohms)


@needs_spice
class Physics(unittest.TestCase):
    def test_ohms_law_holds_round_the_circuit(self):
        for ohms in (100, 470, 10_000):
            found = solve((BATTERY, resistor(ohms), LED), ROUND, State(on=True))
            amps = found["red led"].amps
            self.assertAlmostEqual(found["r"].volts, amps * ohms, 4)
            self.assertAlmostEqual(9, amps * (ohms + circuit.BATTERY_OHM) + found["red led"].volts, 3)
            self.assertAlmostEqual(found["battery"].amps, amps, 6)

    def test_off_backwards_burnt_or_loose_nothing_flows(self):
        turned = {**ROUND, ("red led", "long leg"): 3, ("red led", "short leg"): 2}
        for nodes, state in (
            (ROUND, State()),
            (turned, State(on=True)),
            (ROUND, State(on=True, burnt={"red led"})),
            ({}, State(on=True)),
        ):
            found = solve((BATTERY, resistor(470), LED), nodes, state)
            self.assertLess(abs(found["red led"].amps), 1e-6)

    def test_the_switch_joins_its_middle_to_one_side(self):
        switch = make("switch")
        nodes = {
            ("battery", "plus"): 1,
            ("switch", "middle pin"): 1,
            ("switch", "left pin"): 2,
            ("switch", "right pin"): 3,
            ("r", "a"): 2,
            ("r", "b"): 4,
            ("battery", "minus"): 4,
        }
        left, right = (
            solve((BATTERY, resistor(470), switch), nodes, State(True, {"switch": end}))
            for end in ("left pin", "right pin")
        )
        self.assertAlmostEqual(left["r"].amps, 9 / 471.7, 4)
        self.assertAlmostEqual(left["switch"].amps, -left["r"].amps, 5)  # it runs from the middle to the left
        self.assertLess(abs(right["r"].amps), 1e-6)

    def test_a_bare_led_goes_at_once_and_a_small_resistor_slowly(self):
        def lasts(device, nodes):
            found, heat, t = solve((BATTERY, device), nodes, State(on=True)), Heat(), 0.0
            while t < 120 and not heat.warm((device,), found, DT):
                t += DT
            return t

        self.assertLess(lasts(LED, {**ROUND, ("red led", "long leg"): 1}), 0.5)
        across = {**ROUND, ("r", "b"): 3}
        self.assertTrue(5 < lasts(resistor(100), across) < 60)
        self.assertEqual(lasts(resistor(470), across) < 120, False)

    def test_without_the_simulator_the_bench_says_so_and_the_engine_stays(self):
        bench = Bench()
        with mock.patch.object(circuit, "_spice", None), mock.patch.object(circuit, "_LIBRARIES", ("nowhere.dylib",)):
            self.assertIn("brew install libngspice", bench.open(BENCH))
        self.assertEqual(bench.name, "engine")


class _Bench(unittest.TestCase):
    def setUp(self):
        self.bench, self.t, self.said = Bench(), 0.0, []
        self.bench.open(BENCH)
        self.shop = self.bench.workshop

    def at(self, x, y, depth=0.0):
        """A hand that is seen over a place on the board, so far nearer to the viewer than the board."""
        on_board = self.shop.pose.position + self.shop.pose.scale * self.shop.pose.turn.apply((x, y, 0.0))
        return on_board + (self.shop.eye - on_board) * depth

    def lies(self, name, end):
        """Where on the board's face a thing is seen, (x, y), that lies lower, on the mat."""
        eye = self.shop._in_model(self.shop.eye)
        x, y, up, *_ = self.shop._shown[name, end]
        return eye[:2] + (np.array((x, y)) - eye[:2]) * eye[2] / (eye[2] - up)

    def see(self, hands, seconds=DT):
        for _ in range(max(round(seconds / DT), 1)):
            self.t += DT
            self.shop.hands(self.t, DT, hands)
            if (said := self.bench.step(self.t, hands)) is not None:
                self.said.append(said[0])
            self.shop.advance(self.t, DT)

    def carry(self, start, end, track="Right", turn=0.0, depth=0.0, beside=None, shake=None):
        shake = shake or (lambda: np.zeros(3))
        for share in np.r_[np.zeros(3), np.linspace(0, 1, 20), np.ones(15)]:
            where = np.add(start, np.subtract(end, start) * share)
            palm = Rotation.from_euler("z", turn * share, degrees=True)
            self.see({track: Hand(self.at(*where, depth * share) + shake(), palm, True), **(beside or {})})
        self.see({track: Hand(self.at(*end, depth), palm, False), **(beside or {})}, 0.2)

    def ask(self, text):
        found = steps("Ruby, " + text, self.bench.names, tuple(self.bench.models()), alone=False)
        self.assertIsNotNone(found, text)
        said = [self.bench.do(command, self.t, {}, what) for command, what in found]
        self.see({}, 0.3)
        return said

    def light_it(self):
        self.ask("connect the battery's plus to the 470 ohm resistor")
        self.ask("connect the resistor to the long leg of the LED")
        self.ask("connect the short leg of the LED to the battery's minus")


@needs_spice
class Lessons(_Bench):
    def press(self, button):
        left, low, right, high = BUTTONS[button]
        at = np.array(((left + right) / 2 * HALF_UP, (low + high) / 2 * HALF_UP, 0.0))
        self.see({"Right": Hand(at, None, False)}, 0.1)
        self.see({"Right": Hand(at, None, True)}, 0.2)
        self.see({"Right": Hand(at, None, False)}, 0.2)

    def tap(self, x, y):
        self.see({"Right": Hand(self.at(x, y), None, True)}, 0.1)
        self.see({"Right": Hand(self.at(x, y), None, False)}, 0.4)

    def follow(self):
        """Does with a hand what the dotted line shows."""
        holes, quarter = self.shop.lesson.target()
        (name, end), hole = next(iter(holes.items()))
        self.carry(self.lies(name, end if (name, end) in self.shop.spots else None), HOLES[hole], turn=70 * quarter)
        self.see({}, 0.3)

    def title(self):
        return self.shop.lesson.step.title

    def test_the_whole_lesson_by_hand_alone(self):
        self.press("next")
        self.assertTrue(self.shop.seen_inside())
        self.press("next")
        for title in ("Bring in the power", "Add the bodyguard: a resistor", "Add the light", "Close the circle"):
            self.assertEqual(self.title(), title)
            self.follow()
        self.assertEqual(self.title(), "Before you switch it on")
        self.press("answer 3")
        self.tap(*ON_BATTERY)
        self.assertEqual(self.title(), "You made light")
        self.assertIn("15 milliamps", self.said[-1])
        self.assertIn('You said "Nothing happens". Now you know', self.said[-1])
        self.press("next")
        self.press("answer 2")
        self.follow()
        self.assertEqual(self.title(), "What killed it?")
        self.assertIn("Right. 1.5 amps went through it", self.said[-1])
        self.press("next")
        self.tap(*ON_BATTERY)
        self.assertEqual(self.title(), "Put the bodyguard back")
        self.follow()
        self.assertEqual(self.title(), "A new LED")
        self.tap(*self.shop.middle("red led"))
        self.assertEqual(self.title(), "And on again")
        self.tap(*ON_BATTERY)
        self.assertEqual(self.title(), "Now you, alone")
        self.assertEqual((self.shop.holes, self.shop.state.on), ({}, False))
        self.assertIsNone(self.shop.lesson.target())
        self.assertIsNone(self.shop.lesson.trouble())
        self.light_it()
        self.ask("give me a hint")
        self.ask("switch it on")
        self.assertEqual(self.title(), "That is yours now")
        self.assertIn("with 1 hint.", self.said[-1])
        self.press("expert")
        self.assertIsNone(self.shop.lesson)

    def test_what_is_pulled_out_again_is_asked_for_again(self):
        self.ask("next")
        self.ask("next")
        self.light_it()
        self.assertEqual(self.title(), "Before you switch it on")
        self.shop.lesson.at = 4
        self.ask("take the resistor out")
        self.assertEqual(self.title(), "Add the bodyguard: a resistor")

    def test_it_says_what_is_wrong_and_what_is_right(self):
        self.ask("next")
        self.ask("next")
        self.ask("connect the battery's plus to the 100 ohm resistor")
        self.assertIn("yellow, violet, brown", self.shop.lesson.trouble())
        self.ask("swap the 100 ohm resistor for the 470 ohm one")
        self.ask("connect the resistor to the short leg of the LED")
        self.assertIn("short leg", self.shop.lesson.trouble())
        self.ask("flip the LED")
        self.assertIsNone(self.shop.lesson.trouble())
        self.assertEqual(self.title(), "Close the circle")

    def test_it_goes_on_only_when_it_is_done_or_answered(self):
        self.ask("next")
        self.ask("next")
        self.assertIn("with your hands", self.ask("next")[0])
        self.assertEqual(self.ask("answer two"), ["There is no question now"])
        self.light_it()
        self.assertIn("Choose an answer first", self.ask("next")[0])
        self.ask("I think two")
        self.assertEqual(self.title(), "Switch it on")
        self.ask("go back")
        self.assertEqual(self.title(), "Before you switch it on")

    def test_it_does_a_step_for_him_but_not_the_last(self):
        self.ask("next")
        self.ask("next")
        for _ in range(4):
            self.ask("can you do this one for me")
        self.assertEqual(self.title(), "Before you switch it on")
        self.shop.lesson.at = next(i for i, step in enumerate(STEPS) if step.alone)
        self.assertIn("This one is yours", self.ask("do it for me")[0])

    def test_ruby_is_told_the_step_and_not_to_give_it_away(self):
        told = self.shop.told()["lesson"]
        self.assertEqual((told["step"], told["title"]), (f"1 of {len(STEPS)}", "Light your first LED"))
        self.shop.lesson.at = next(i for i, step in enumerate(STEPS) if step.alone)
        self.assertIn("do not give the answer", self.shop.lesson.told()["he_is_on_his_own"])
        self.ask("expert mode")
        self.assertEqual(self.shop.told()["lesson"], "none: expert mode")

    def test_every_step_has_its_words_before_anything_is_built(self):
        for self.shop.lesson.at, step in enumerate(STEPS):
            self.assertTrue(self.shop.lesson.words(step.do))
            self.shop.lesson.words(step.why)
            self.shop.lesson.trouble()
            self.shop.lesson.target()


@needs_spice
class OnTheBench(_Bench):
    def setUp(self):
        super().setUp()
        self.ask("expert mode")

    def lay(self, *names):
        """Has these parts on the mat, out of the box."""
        for name in names:
            self.ask(f"give me a {name}")

    def test_volts_are_known_wherever_the_battery_reaches(self):
        self.light_it()
        self.ask("switch it on")
        volts = sorted(levels(self.shop).values())
        self.assertAlmostEqual(volts[0], 0.0)
        self.assertAlmostEqual(volts[1], self.shop.readings["red led"].volts, 4)
        self.assertAlmostEqual(volts[2], self.shop.readings["battery"].volts, 4)

    def test_a_circuit_wired_by_hand_lights_whatever_the_depth(self):
        self.lay("470 ohm resistor", "red led")
        self.carry(self.lies("470 ohm resistor", None), HOLES[3, "c"], depth=0.2)
        self.carry(self.lies("red led", None), HOLES[7, "d"], depth=-0.2)
        self.carry(self.lies("battery", "plus"), HOLES[3, "e"], depth=0.1)
        self.carry(self.lies("battery", "minus"), HOLES[8, "e"])
        self.assertEqual(self.shop.holes["470 ohm resistor", "right leg"], (7, "c"))
        self.assertEqual(self.shop.holes["red led", "short leg"], (8, "d"))
        self.assertEqual(self.shop.light("red led"), 0.0)
        x, y = ON_BATTERY
        self.see({"Right": Hand(self.at(x, y), None, True)}, 0.1)  # a short pinch on the battery
        self.see({"Right": Hand(self.at(x, y), None, False)}, 0.5)
        self.assertTrue(self.shop.state.on)
        self.assertGreater(self.shop.light("red led"), 0.8)
        self.assertIn("The red led is lit: 15 milliamps", self.said)

    def test_shaking_hands_still_find_the_hole(self):
        random = np.random.default_rng(4)
        right = 0
        self.lay("yellow wire")
        for _ in range(40):
            column, row = int(random.integers(1, 31)), "abcdefghij"[random.integers(10)]
            start = self.lies("yellow wire", "one end")
            # As far off as a slow hand is at 95% of the time in five takes: 2.5 mm. It was 3.6 with its distance,
            # which the bench no longer goes by (manipulate.on_the_glass).
            self.carry(start, HOLES[column, row], shake=lambda: random.normal(0, 0.25 / 3**0.5, 3))
            right += self.shop.holes.get(("yellow wire", "one end")) == (column, row)
        self.assertGreaterEqual(right, 38)

    def test_the_wrist_turns_a_part_a_quarter(self):
        self.lay("red led")
        self.carry(self.lies("red led", None), HOLES[9, "b"], turn=70)
        self.assertEqual(self.shop.holes, {("red led", "long leg"): (9, "b"), ("red led", "short leg"): (9, "c")})
        self.assertTrue(any("same five holes" in said for said in self.said))

    def test_each_hand_has_one_and_a_hand_on_the_board_does_not_move_it(self):
        self.lay("wire", "wire", "red led")
        wire = {end: self.lies("blue wire", end) for end in ("one end", "other end")}
        for share in np.r_[np.linspace(0, 1, 30), np.ones(15)]:
            self.see(
                {
                    track: Hand(self.at(*(np.add(wire[end], np.subtract(HOLES[hole], wire[end]) * share))), None, True)
                    for track, end, hole in (("Left", "one end", (4, "b")), ("Right", "other end", (12, "h")))
                }
            )
        self.see({}, 0.3)
        self.assertEqual([self.shop.holes["blue wire", end] for end in wire], [(4, "b"), (12, "h")])
        board = Hand(self.at(5, 0), None, True)
        before = self.shop.pose
        self.see({"Left": board}, 0.6)
        self.carry(self.lies("red led", None), HOLES[9, "b"], beside={"Left": board})
        self.assertIn(("red led", "long leg"), self.shop.holes)
        np.testing.assert_allclose(self.shop.pose.position, before.position)

    def test_taken_holes_are_not_taken_twice_and_beside_the_board_it_lies_down(self):
        self.lay("wire", "wire")
        self.carry(self.lies("yellow wire", "one end"), HOLES[5, "c"])
        self.carry(self.lies("blue wire", "one end"), HOLES[5, "c"])
        self.assertNotEqual(self.shop.holes["blue wire", "one end"], (5, "c"))
        self.carry(self.lies("yellow wire", "one end"), (0.0, -19.0))
        self.assertNotIn(("yellow wire", "one end"), self.shop.holes)
        self.assertEqual(self.ask("undo"), ["Undone"])
        self.assertEqual(self.shop.holes["yellow wire", "one end"], (5, "c"))

    def test_what_is_put_beside_the_board_lies_on_the_mat_where_it_was_let_go(self):
        self.lay("red led")
        self.carry(self.lies("red led", None), (-6.0, -17.0))
        self.see({}, 0.5)
        *_, up, _, side = self.shop._shown["red led", None]
        self.assertLess(up, -2.0)
        self.assertAlmostEqual(side, 1.0, 2)
        np.testing.assert_allclose(self.lies("red led", None), (-6.0, -17.0), atol=0.1)
        self.carry(self.lies("red led", None) + (0.6, 3.0), HOLES[9, "b"] + np.array((0.6, 0.0)))  # by its body
        self.assertEqual(self.shop.holes["red led", "long leg"], (9, "b"))
        self.see({}, 0.5)
        np.testing.assert_allclose(self.shop._shown["red led", None][2:], (0, 0, 0), atol=0.01)

    def test_a_hand_lost_for_a_moment_or_a_pinch_in_place_moves_nothing(self):
        self.ask("put the red LED in")
        before, at = dict(self.shop.holes), self.lies("red led", None)
        self.see({"Right": Hand(self.at(*at), None, True)}, 0.5)
        self.see({"Right": Hand(self.at(at[0] + 9, at[1]), None, True, seen=False)}, 0.2)
        self.see({}, 0.3)
        self.assertEqual(self.shop.holes, before)

    def test_by_voice_a_light_then_too_much_then_a_new_one(self):
        self.light_it()
        self.assertIn("say what you think will happen", advice(self.shop))
        self.assertEqual(self.ask("switch it on"), ["Power on"])
        self.assertGreater(self.shop.light("red led"), 0.8)
        self.ask("swap the 470 ohm resistor for the 100 ohm resistor")
        self.assertTrue(any("69 milliamps" in said for said in self.said), self.said)
        self.ask("take the resistor out")
        self.ask("connect the battery plus to the long leg of the LED")
        self.assertIn("red led", self.shop.state.burnt)
        self.assertTrue(any(said.startswith("The red led burnt out. 1.5 amps") for said in self.said), self.said)
        self.assertEqual(self.shop.light("red led"), 0.0)
        self.assertGreater(self.shop.smoke(self.t)["red led"], 0.5)
        self.ask("switch it off")
        self.ask("replace the LED")
        self.assertEqual(self.shop.state.burnt, set())

    def test_what_if_is_worked_out_before_it_is_built(self):
        self.light_it()
        told = self.bench.told({})
        said = [line for line in told["simulator_says_if"] if line.startswith("a 100 ohm")]
        self.assertEqual(
            said, ["a 100 ohm resistor in place of the 470 ohm resistor: battery 69 milliamps, red led 69 milliamps"]
        )
        self.ask("swap the resistor for the 100 ohm resistor")
        self.ask("switch it on")
        self.assertAlmostEqual(self.shop.readings["red led"].amps, 0.069, 3)
        self.assertTrue(
            any(line.startswith("the red led the other way round: battery 0.0") for line in told["simulator_says_if"]),
            told["simulator_says_if"],
        )

    def test_the_hint_follows_the_way_round(self):
        self.assertIn("red lead", self.ask("give me a hint")[0])
        self.ask("put the battery plus in")
        self.ask("put the battery minus in")
        self.assertIn("the way stops", advice(self.shop))
        self.ask("connect the battery plus to the 470 ohm resistor")
        self.assertIn("right leg of the 470 ohm resistor", advice(self.shop))

    def test_it_is_refused_in_words_and_what_belongs_to_machines_too(self):
        for text, part in (
            ("swap the red led for the battery", "not on the board"),
            ("take the switch out", "no switch on this bench"),
            ("flip the battery", "no right way"),
        ):
            self.assertIn(part, self.ask(text)[0])
        self.assertIn("for the machines", self.bench.do("cut", self.t, {}))
        self.assertIn("Turning right", self.bench.do("turn", self.t, {}, ((0, 1, 0), 45.0, "right")))
        self.assertIn("The engine", self.bench.open("engine"))

    def test_every_drawn_part_has_its_place(self):
        for drawer, (_, kinds) in enumerate(DRAWERS):  # every kind there is, on the bench at once
            for kind in kinds:
                self.assertIsNotNone(self.shop.add(kind), kind)
        self.ask("look inside the board")
        for self.shop.drawer in range(len(DRAWERS)):
            drawn = {part.name for part in self.shop.drawn}
            placed = self.shop.matrices().keys()
            self.assertLessEqual(placed, drawn)
            others = {name for name in drawn - placed if not name.startswith("box ")}
            self.assertEqual(others, set())
        self.assertEqual(len([name for name in placed if "/strip " in name]), 64)
        skins = {part.name: len(part.vertices) for part in self.shop.drawn}
        for name, (skin, _) in self.shop.cables().items():
            self.assertEqual(len(skin), skins[name])


class Words(unittest.TestCase):
    def test_ways_to_say_it(self):
        for said, means in (
            ("Connect the battery's positive to the resistor.", ("connect", ["battery plus", "resistor"])),
            ("Ruby, plug the red lead into the 470 ohm resistor", ("connect", ["battery plus", "470 ohm resistor"])),
            ("wire the short leg of the green LED to ground", ("connect", ["green led short leg", "battery minus"])),
            ("swap the ten k resistor for the 100 ohm one", ("swap", ["10k resistor", "100 ohm resistor"])),
            ("okay, next", ("next", None)),
            ("say that again", ("again", None)),
            ("I think two", ("answer", "2")),
            ("option three", ("answer", "3")),
            ("switch to expert mode", ("expert", None)),
            ("start the lesson", ("lesson", None)),
            ("look inside the board", ("inside", None)),
            ("next to the window", None),
            ("swap the ten k for the hundred ohm", None),
            ("swap the ten k for the 100 ohm", ("swap", ["10k resistor", "100 ohm resistor"])),
            ("flip the L.E.D. around", ("flip", "led")),
            ("turn the power off", ("stop", None)),
            ("flick the switch", ("throw", "switch")),
            ("switch it on", ("run", None)),
            ("give me a new LED", ("new", "led")),
            ("take out the yellow wire", ("off", "yellow wire")),
            ("put the switch on the board", ("put", "switch")),
            ("the LED looks nice on your desk", None),
        ):
            self.assertEqual(understood(said, {}), means, said)

    def test_it_is_opened_by_its_name_and_leaves_the_engine_alone(self):
        models = ("engine", BENCH)
        for said in ("Ruby, open the electronics bench", "Ruby, let's do electronics", "Ruby, show me the breadboard"):
            self.assertEqual(steps(said, ("flywheel",), models), (("open", BENCH),), said)
        self.assertEqual(steps("Ruby, switch it on", ("flywheel",), models), (("run", None),))
        self.assertIsNone(steps("Ruby, don't switch it on", ("breadboard",), models))

    def test_strips_and_legs(self):
        self.assertEqual(strip((3, "c")), tuple((3, row) for row in "abcde"))
        self.assertEqual(len(HOLES), 400)
        self.assertEqual(list(legs("switch")), ["left pin", "middle pin", "right pin"])


if __name__ == "__main__":
    unittest.main()
