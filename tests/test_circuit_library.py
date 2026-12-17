"""The parts of the electronics bench: what each does in a circuit, the box, what can be worked, time, and projects."""

import csv
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy.spatial.transform import Rotation

from gesture_control import circuit as circuit_module, model_file
from gesture_control.bench import Bench
from gesture_control.circuit import GATE_PINS, Heat, Live, State, solve
from gesture_control.circuit_library import DRAWERS, kind_of, make
from gesture_control.circuit_parts import BOX_AT, HOLES, box_parts, cell_at, sample_places, strip, stripes, tab_at
from gesture_control.circuit_project import LAST, load, nets
from gesture_control.circuit_shop import FACING
from gesture_control.circuit_words import BENCH, understood
from gesture_control.manipulate import Hand, Workshop
from gesture_control.viewpoint import on_glass
from gesture_control.workshop_words import steps
from tests.test_circuit import _Bench, needs_spice

FRAME = 1 / 60


def circuit(**legs):
    """(devices, nodes) of {"name": "node node ..."}, with "_" for a space in a name."""
    devices = [make(name.replace("_", " ").strip()) for name in legs]
    nodes = {(device.name, end): node for device, at in zip(devices, legs.values())
             for end, node in zip(device.ends, at.split()) if node != "-"}
    return devices, nodes


def named(*parts):
    """As `circuit`, of (name, "node node") pairs."""
    return circuit(**{name.replace(" ", "_"): at for name, at in parts})


def go(devices, nodes, state, seconds, live=None, see=lambda t, solved: None):
    live = live or Live()
    solved = live.settle(devices, nodes, state)
    for i in range(round(seconds / FRAME)):
        solved = live.step(devices, nodes, state, FRAME)
        see((i + 1) * FRAME, solved)
    return solved


@needs_spice
class Parts(unittest.TestCase):
    def test_a_capacitor_fills_as_it_should(self):
        devices, nodes = named(("battery", "1 0"), ("10k resistor", "1 2"), ("100 uf capacitor", "2 0"))
        state = State(on=True)
        go(devices, nodes, state, 1.0)
        self.assertAlmostEqual(state.memory["100 uf capacitor"], 9 * (1 - math.exp(-1)), 1)

    def test_a_timer_blinks_as_often_as_its_parts_say(self):
        devices, nodes = named(("battery", "1 0"), ("timer chip", "0 2 4 1 - 2 3 1"), ("10k resistor", "1 3"),
                               ("47k resistor", "3 2"), ("10 uf capacitor", "2 0"))
        state, ups, was = State(on=True), [], [True]

        def see(t, _):
            if state.memory["timer chip"] and not was[0]:
                ups.append(t)
            was[0] = state.memory["timer chip"]
        go(devices, nodes, state, 6.0, see=see)
        self.assertAlmostEqual(np.diff(ups[1:]).mean(), 0.693 * (10e3 + 2 * 47e3) * 10e-6, delta=0.02)

    def test_a_motor_takes_much_to_start_and_little_to_run(self):
        devices, nodes = named(("battery", "1 0"), ("motor", "1 0"))
        state, amps = State(on=True), []
        go(devices, nodes, state, 2.0, see=lambda _, solved: amps.append(solved["motor"].amps))
        self.assertGreater(amps[0], 5 * amps[-1])
        self.assertAlmostEqual(amps[-1], 0.06, 2)
        state.pressed.add("motor")  # fingers on its shaft
        self.assertGreater(go(devices, nodes, state, 1.0)["motor"].amps, 1.0)

    def test_transistors_switch(self):
        for part, base, legs in (("npn transistor", "10k resistor", "0 2 3"), ("mosfet", "1k resistor", "2 3 0")):
            for wired in (True, False):
                devices, nodes = named(("battery", "1 0"), (base, "1 2" if wired else "- 2"), ("470 ohm "
                "resistor", "1 3"),
                                       (part, legs), ("100k resistor", "2 0"))
                amps = solve(devices, nodes, State(on=True))["470 ohm resistor"].amps
                self.assertAlmostEqual(amps, 0.019 if wired else 0.0, 3, part)

    def test_every_gate_has_its_truth_table(self):
        for name, table in (("nand", "1110"), ("nor", "1000"), ("and", "0001"), ("or", "0111"), ("xor", "0110")):
            found = ""
            for a, b in ((0, 0), (0, 1), (1, 0), (1, 1)):
                devices = [make("battery"), make(f"{name} chip")]
                at = {"supply": 1, "ground": 0, "1a": a, "1b": b}
                nodes = {("battery", "plus"): 1, ("battery", "minus"): 0,
                         **{(f"{name} chip", end): at[end] for end in GATE_PINS if end in at}}
                found += str(int(Live().settle(devices, nodes, State(on=True)).at[f"{name} chip", "1 out"] > 4.5))
            self.assertEqual(found, table, name)

    def test_the_regulator_zener_and_relay_hold_what_they_should(self):
        devices, nodes = named(("battery", "1 0"), ("regulator", "1 0 2"), ("100 ohm resistor", "2 0"))
        self.assertAlmostEqual(solve(devices, nodes, State(on=True))["100 ohm resistor"].volts, 5.0, 1)
        devices, nodes = named(("battery", "1 0"), ("470 ohm resistor", "1 2"), ("zener diode", "0 2"))
        self.assertAlmostEqual(-solve(devices, nodes, State(on=True))["zener diode"].volts, 5.1, 1)
        devices, nodes = named(("battery", "1 0"), ("relay", "1 0 1 2 3"), ("1k resistor", "3 0"))
        state = State(on=True)
        self.assertAlmostEqual(Live().settle(devices, nodes, state)["1k resistor"].amps, 0.009, 3)
        state.on = False
        Live().settle(devices, nodes, state)
        self.assertFalse(state.memory["relay"])

    def test_a_capacitor_the_wrong_way_round_goes_and_a_meter_across_the_battery_loses_its_fuse(self):
        for (part, at), seconds in ((("100 uf capacitor", "0 1"), 4), (("meter", "1 0"), 1)):
            devices, nodes = named(("battery", "1 0"), (part, at))
            state, heat, gone = State(on=True, turned={"meter": "amps"}), Heat(), []
            live = Live()
            solved = live.settle(devices, nodes, state)
            for _ in range(round(seconds / FRAME)):
                solved = live.step(devices, nodes, state, FRAME)
                gone += heat.warm(devices, solved, FRAME)
            self.assertEqual(gone[:1], [part])


class Library(unittest.TestCase):
    def test_any_value_is_made_and_nonsense_is_not(self):
        self.assertEqual(make("3.3k resistor 2").value, 3300)
        self.assertEqual(make("47 uf capacitor").kind, "electrolytic")
        for name in ("0 ohm resistor", "1000 ohm resistor", "99999 uf capacitor", "flux capacitor", "5"):
            self.assertIsNone(kind_of(name), name)
        self.assertEqual([stripes(ohms) for ohms in (470, 4700, 1e6, 2.2)],
                         [(4, 7, 1), (4, 7, 2), (1, 0, 5), (2, 2, -1)])

    def test_every_part_in_the_box_is_drawn_inside_its_compartment(self):
        shapes, places = {part.name: part for part in box_parts()}, sample_places()
        for drawer, (_, kinds) in enumerate(DRAWERS):
            for i, kind in enumerate(kinds):
                left, low, right, high = cell_at(i)
                whole = [name for name in places if name.split("/")[0] == f"box {drawer}:{kind}"]
                self.assertTrue(whole, kind)
                for name in whole:
                    points = shapes[name].vertices @ places[name][:3, :3].T + places[name][:3, 3]
                    self.assertTrue((points[:, 0] > left).all() and (points[:, 0] < right).all(), name)
                    self.assertTrue((points[:, 1] > low).all() and (points[:, 1] < high).all(), name)

    def test_ways_to_say_it(self):
        for said, means in (
            ("give me a 4k7 resistor", ("new", "4.7k resistor")),
            ("Ruby, put a 555 timer on the board", ("put", "timer chip")),
            ("connect pin 3 of the timer chip to the red LED's long leg",
             ("connect", ["timer chip pin 3", "red led long leg"])),
            ("connect the transistor's base to the 1000 ohm resistor", ("connect", ["transistor base", "1k resistor"])),
            ("connect the second red LED's short leg to the minus rail", ("connect", ["red led 2 short leg", "minus "
            "rail"])),
            ("turn the dial to 30 percent", ("dial", ["dial", "30"])),
            ("turn the dial all the way up", ("dial", ["dial", "100"])),
            ("measure the voltage across the 470 ohm resistor", ("measure", "470 ohm resistor")),
            ("measure from pin 3 of the timer chip to ground", ("measure", ["timer chip pin 3", "battery minus"])),
            ("switch the meter to amps", ("meter", ["meter", "amps"])),
            ("make it dark", ("cover", "light sensor")),
            ("go back ten seconds", ("rewind", "10")),
            ("go back", ("back", None)),
            ("slow motion", ("slow", None)),
            ("take the LED out", ("off", "led")),
            ("open the logic drawer", ("drawer", "4")),
            ("save this as night light", ("save", "night light")),
            ("open the project night light", ("open project", "night light")),
            ("export it", ("export", None)),
            ("save the world please", None),
        ):
            self.assertEqual(understood(said, {}), means, said)


@needs_spice
class Box(_Bench):
    def setUp(self):
        super().setUp()
        self.ask("expert mode")

    def compartment(self, i):
        """Where on the board's face the middle of a compartment is seen."""
        left, low, right, high = cell_at(i)
        return self.seen((left + right) / 2, (low + high) / 2, -3.5)

    def seen(self, x, y, up):
        eye = self.shop._in_model(self.shop.eye)
        return eye[:2] + (np.array((x, y)) - eye[:2]) * eye[2] / (eye[2] - up)

    def hover(self, at, seconds):
        self.see({"Right": Hand(self.at(*at), None, False)}, seconds)

    def test_a_part_is_taken_out_put_in_and_put_away_by_hand(self):
        self.carry(self.compartment(0), HOLES[9, "d"])
        self.assertEqual(self.shop.holes["red led", "long leg"], (9, "d"))
        self.see({}, 1.0)
        np.testing.assert_allclose(self.shop.pose.position, FACING.position, atol=1e-6)
        self.carry(self.compartment(0), HOLES[15, "d"])
        self.assertIn("red led 2", self.shop.devices)
        self.see({}, 1.0)
        self.carry(HOLES[9, "d"], self.seen(*BOX_AT, -3.5))
        self.assertNotIn("red led", self.shop.devices)
        self.ask("undo")
        self.assertEqual(self.shop.holes["red led", "long leg"], (9, "d"))

    def test_a_pinch_that_misses_moves_nothing_and_hides_no_method(self):
        """The bench once closed the session here: a field of it had the name of the workshop's letting go."""
        point = self.at(-13, -8)
        for moved in (0, 1, 2, 3):
            turned = Rotation.from_euler("z", 9 * moved, degrees=True)
            self.see({"Right": Hand(point + (moved, 0, 0), turned, True)}, 0.2)
        self.see({}, 0.5)
        np.testing.assert_allclose(self.shop.pose.position, FACING.position)
        shared = {name for name in vars(self.shop) if callable(getattr(Workshop, name, None))}
        self.assertEqual(shared, set())

    def zoomed(self, over, far=5.0):
        """Thumb and middle finger over a place on the board, then up by `far`."""
        point = self.at(*over)
        for up in np.r_[0, np.linspace(0, far, 30)]:
            self.see({"Right": Hand(point + (0, up, 0), None, False, pulling=True)})
        self.see({}, 0.6)

    def test_thumb_and_middle_finger_zoom_anywhere_and_take_nothing(self):
        self.ask("put the red LED in")
        over = self.shop.middle("red led")
        seen, layout = on_glass(self.at(*over), self.shop.eye), self.shop.layout()
        self.zoomed(over)
        self.assertGreater(self.shop.pose.scale, 1.5 * FACING.scale)
        np.testing.assert_allclose(on_glass(self.at(*over), self.shop.eye), seen, atol=0.02)  # it stays under the hand
        self.assertEqual(self.shop.layout(), layout)
        self.zoomed(over, -15.0)
        self.assertAlmostEqual(self.shop.pose.scale, FACING.scale, 3)
        np.testing.assert_allclose(self.shop.pose.position, FACING.position, atol=0.02)

    def test_both_hands_pinched_together_zoom_though_parts_are_under_them(self):
        self.ask("put the red LED in")
        self.ask("put the button in")
        before = self.shop.layout()
        ends = [self.at(*self.shop.middle(name)) for name in ("red led", "button")]
        apart = (ends[1] - ends[0]) / np.linalg.norm(ends[1] - ends[0])
        for far in np.r_[0, 0, np.linspace(0, 4, 30)]:
            left, right = ends[0] - apart * far, ends[1] + apart * far
            self.see({"Left": Hand(left, None, True), "Right": Hand(right, None, True)})
        one = self.shop.view._goal
        for far in np.linspace(0, 3, 20):  # the left one opens first
            self.see({"Right": Hand(ends[1] + apart * 4 + (far, far, 0), None, True)})
        np.testing.assert_allclose(self.shop.pose.position, one.position, atol=0.2)
        self.see({}, 0.6)
        self.assertGreater(self.shop.pose.scale, 1.3 * FACING.scale)
        self.assertEqual(self.shop.layout(), before)
        self.assertFalse(self.shop.state.pressed)

    def test_zoomed_in_a_pinch_on_nothing_slides_the_table_and_zoom_out_brings_it_back(self):
        self.ask("zoom in")
        self.see({}, 1.0)
        self.assertGreater(self.shop.pose.scale, 1.4 * FACING.scale)
        before, point = self.shop.pose.position, self.at(-9, 0.0)
        self.assertIsNone(self.shop.part_at(point))
        for far in np.linspace(0, 4, 30):
            self.see({"Right": Hand(point + (far, 0, 0), None, True)})
        self.see({}, 0.6)
        self.assertGreater(self.shop.pose.position[0] - before[0], 3.0)
        self.ask("zoom out")
        self.see({}, 1.5)
        np.testing.assert_allclose(self.shop.pose.position, FACING.position, atol=0.02)

    def test_the_table_lies_still_while_a_part_is_carried(self):
        self.carry(self.compartment(0), HOLES[9, "d"])
        np.testing.assert_array_equal(self.shop.pose.position, FACING.position)

    def test_a_project_is_opened_while_a_part_is_in_the_hand(self):
        empty = self.shop.layout()
        self.ask("put the red LED in")
        at = self.shop.middle("red led")
        for moved in (0, 1, 2):
            self.see({"Right": Hand(self.at(*at) + (moved, 0, 0), None, True)}, 0.1)
        self.assertEqual(list(self.shop.held_parts()), ["red led"])
        self.shop.lay_out(empty)
        self.see({"Right": Hand(self.at(*at), None, True)}, 0.3)
        self.see({}, 0.3)
        self.assertEqual(list(self.shop.devices), ["battery"])

    def test_a_lesson_never_goes_back_to_a_build_from_before_it(self):
        self.ask("swap the 470 ohm resistor for a 1 ohm resistor")
        self.bench.do("lesson", self.t, {}, None)
        for said in ("undo that", "rewind"):
            self.ask(said)
            self.assertIn("470 ohm resistor", self.shop.devices, said)

    def test_random_hands_and_words_do_not_stop_the_bench(self):
        random = np.random.default_rng(3)
        said = (
            "give me a red LED",
            "put a 555 timer in",
            "connect the motor to the battery",
            "undo that",
            "switch it on",
            "start over",
            "rewind",
            "normal speed",
            "put the button in",
            "press the button",
            "open the logic drawer",
            "connect battery plus to plus rail",
            "put the dial in",
            "flip the red LED",
            "learner mode",
            "expert mode",
        )
        hands = {}
        for _ in range(6000):
            for side in ("Left", "Right"):
                if random.random() < 0.02:
                    hands.pop(side, None)
                elif side in hands or random.random() < 0.05:
                    was = hands.get(side) or Hand(random.uniform((-16, -10, 3), (16, 10, 9)), None, False)
                    hands[side] = Hand(np.clip(was.point + random.normal(0, 0.3, 3), (-18, -12, 0), (18, 12, 12)),
                                       was.turn, was.pinched != (random.random() < 0.05))
            if random.random() < 0.02:
                for command, what in steps("ruby " + said[random.integers(len(said))], self.bench.names, alone=False):
                    self.bench.do(command, self.t, hands, what)
            self.see(hands)

    def test_the_second_of_a_kind_is_another_one(self):
        self.ask("connect the 47k resistor's right leg to the plus rail")
        self.shop.asked("connect", self.t, {}, ["47k resistor 2 left leg", "47k resistor right leg"])
        self.assertTrue(self.shop.placed("47k resistor 2"))
        self.assertNotIn("red wire", self.shop.devices)
        self.assertIn("no red led 2", self.ask("take the second red LED out")[0])

    def test_a_drawer_opens_with_a_pinch_and_a_word(self):
        left, low, right, high = tab_at(4)
        at = self.seen((left + right) / 2, (low + high) / 2, -3.5)
        self.see({"Right": Hand(self.at(*at), None, True)}, 0.1)
        self.see({}, 0.2)
        self.assertEqual(self.shop.drawer, 4)
        self.ask("show me the resistors")
        self.assertEqual(self.shop.drawer, 1)

    def test_a_chip_goes_across_the_gap_wherever_near_it_is_dropped(self):
        self.ask("open the power drawer")
        self.carry(self.compartment(5), np.add(HOLES[12, "d"], (0.3, 0.2)))
        rows = {self.shop.holes["timer chip", end][1] for end in make("timer chip").ends}
        self.assertEqual(rows, {"e", "f"})

    def test_a_button_is_pressed_while_it_is_pinched(self):
        self.build("battery plus, plus rail; battery minus, minus rail; button one end, plus rail; "
                   "button other end, 470 ohm resistor left leg; 470 ohm resistor right leg, red led long leg; "
                   "red led short leg, minus rail")
        self.ask("switch it on")
        self.assertEqual(self.shop.light("red led"), 0.0)
        at = self.shop.middle("button")
        self.see({"Right": Hand(self.at(*at), None, True)}, 0.3)
        self.assertGreater(self.shop.light("red led"), 0.7)
        self.see({"Right": Hand(self.at(*at), None, False)}, 0.4)
        self.assertEqual(self.shop.light("red led"), 0.0)
        self.ask("hold the button down")
        self.assertGreater(self.shop.light("red led"), 0.7)
        self.ask("let go of the button")
        self.assertEqual(self.shop.light("red led"), 0.0)

    def test_a_wrist_turns_the_dial_and_does_not_pull_it_out(self):
        self.ask("put the dial in")
        at, holes = self.shop.middle("dial"), dict(self.shop.holes)
        for degrees in range(0, -100, -4):
            self.see({"Right": Hand(self.at(*at), Rotation.from_euler("z", degrees, degrees=True), True)})
        self.see({}, 0.2)
        self.assertAlmostEqual(self.shop.state.turned["dial"], 0.5 + 96 / 270, 2)
        self.assertEqual(self.shop.holes, holes)
        self.ask("turn the dial to 20 percent")
        self.assertAlmostEqual(self.shop.state.turned["dial"], 0.2)

    def build(self, text):
        for pair in text.split("; "):
            said = self.shop.asked("connect", self.t, {}, [one.strip() for one in pair.split(",")])
            self.assertTrue(said.startswith("Connected"), f"{pair}: {said}")
            self.see({}, 0.05)

    def test_a_night_light(self):
        """A dark sensor lets a transistor's base rise, and the LED lights."""
        self.build("battery plus, plus rail; battery minus, minus rail; 47k resistor left leg, plus rail; "
                   "47k resistor right leg, npn transistor base; light sensor left leg, npn transistor base; "
                   "light sensor right leg, 1k resistor left leg; 1k resistor right leg, minus rail; "
                   "npn transistor emitter, red led long leg; "
                   "red led short leg, minus rail; 470 ohm resistor left leg, plus rail; "
                   "470 ohm resistor right leg, npn transistor collector")
        self.ask("switch it on")
        bright = self.shop.light("red led")
        self.hover(self.shop.middle("light sensor"), 1.5)
        self.assertGreater(self.shop.light("red led"), 0.5)
        self.assertLess(bright, 0.1)
        self.see({}, 1.5)
        self.assertLess(self.shop.light("red led"), 0.1)

    def test_a_button_turns_a_motor_through_a_mosfet(self):
        self.build("battery plus, plus rail; battery minus, minus rail; mosfet source, minus rail; "
                   "motor one end, plus rail; motor other end, mosfet drain; button one end, plus rail; "
                   "button other end, mosfet gate; 10k resistor left leg, mosfet gate; 10k resistor right leg, "
                   "minus rail; "
                   "power diode banded end, plus rail; power diode plain end, mosfet drain")
        self.ask("switch it on")
        self.assertEqual(self.shop.state.memory["motor"], 0.0)
        self.ask("hold the button")
        self.see({}, 2.0)
        self.assertGreater(self.shop.state.memory["motor"], 700)  # radians a second
        self.ask("let go of the button")
        self.see({}, 5.0)
        self.assertEqual(self.shop.state.memory["motor"], 0.0)

    def test_a_blinker_is_built_from_what_ruby_says_and_its_blinking_is_counted(self):
        """Her model asks for a part of a build in one go, in plain sentences."""
        for asked in ("connect battery plus to plus rail then connect battery minus to minus rail then "
                      "put the timer chip in then connect timer chip pin 8 to plus rail then "
                      "connect timer chip pin 1 to minus rail then connect timer chip pin 4 to plus rail then "
                      "connect timer chip pin 2 to timer chip pin 6 then connect 10k resistor left leg to plus rail",
                      "connect 10k resistor right leg to timer chip pin 7 then "
                      "connect 68k resistor left leg to timer chip pin 7 then "
                      "connect 68k resistor right leg to timer chip pin 6 then "
                      "connect 10 uf capacitor plus to timer chip pin 6 then "
                      "connect 10 uf capacitor minus to minus rail then "
                      "connect timer chip pin 3 to 1k resistor left leg then "
                      "connect 1k resistor right leg to red led long leg then "
                      "connect red led short leg to minus rail"):
            for command, what in steps(f"ruby {asked}", self.bench.names, alone=False):
                self.bench.do(command, self.t, {}, what)
        self.ask("switch it on")
        self.assertIsNone(self.shop.blinks("red led"))
        self.see({}, 4.0)
        self.assertAlmostEqual(self.shop.blinks("red led"), 0.693 * (10e3 + 2 * 68e3) * 10e-6, delta=0.05)
        self.ask("switch it off")
        self.see({}, 2.0)
        self.assertIsNone(self.shop.blinks("red led"))

    def test_a_digit_counts_the_presses_and_shows_them(self):
        self.build("battery plus, plus rail; battery minus, minus rail; digit chip pin 16, plus rail; "
                   "digit chip pin 3, plus rail; digit chip pin 8, minus rail; digit chip pin 2, minus rail; "
                   "digit chip pin 15, minus rail; number display pin 3, minus rail; "
                   + "; ".join(f"digit chip pin {a}, number display pin {b}" for a, b in (
                       (10, 7), (12, 6), (13, 4), (9, 2), (11, 1), (6, 9), (7, 10)))
                   + "; 10k resistor left leg, digit chip pin 1; 10k resistor right leg, minus rail; "
                     "button one end, plus rail; button other end, digit chip pin 1")
        self.ask("switch it on")
        shown = []
        for _ in range(4):
            shown.append("".join(sorted(bar[-1] for bar in self.shop.bars())))
            self.ask("press the button")
            self.see({}, 1.2)
        self.assertEqual(shown, ["abcdef", "bc", "abdeg", "abcdg"])

    def test_the_meter_reads_what_the_simulator_says(self):
        self.light_it()
        self.ask("switch it on")
        said = self.ask("measure the red LED")[0]
        self.assertEqual(said, f"{self.shop.readings['red led'].volts:.2f} volts")
        self.ask("switch it off")
        self.ask("take the red LED out")
        self.ask("measure the 470 ohm resistor")
        self.ask("switch the meter to ohms")
        self.assertAlmostEqual(self.shop.meter("meter")[0], 470, delta=1)

    def test_slow_motion_is_slower_and_rewind_brings_a_burnt_led_back(self):
        self.light_it()
        self.ask("switch it on")
        self.see({}, 6.0)
        self.ask("swap the resistor for the 1 ohm resistor")
        self.see({}, 1.0)
        self.assertIn("red led", self.shop.state.burnt)
        self.assertIn("time stands still", self.ask("rewind")[0])
        self.assertEqual((self.shop.state.burnt, self.shop.pace), (set(), 0.0))
        self.assertIn("470 ohm resistor", self.shop.devices)
        clock = self.shop._clock
        self.see({}, 1.0)
        self.assertEqual(self.shop._clock, clock)
        self.ask("slow motion")
        self.see({}, 1.0)
        self.assertAlmostEqual(self.shop._clock - clock, 0.05 * 1.3, 2)

    def test_what_is_taken_out_of_the_box_by_mistake_is_undone(self):
        self.ask("give me a mosfet")
        self.ask("undo")
        self.assertEqual(list(self.shop.devices), ["battery"])

    def test_a_circuit_without_an_answer_is_said_and_does_not_stop_the_bench(self):
        with mock.patch.object(circuit_module._spice, "solve", return_value=None):
            self.ask("put the red LED in")
        self.assertTrue(any("finds no answer" in said for said in self.said))
        self.ask("put the green LED in")
        self.assertFalse(self.shop.unsolved)


@needs_spice
class Projects(_Bench):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.folder = Path(place.name)
        self.bench, self.t, self.said = Bench(projects=self.folder), 0.0, []
        self.bench.open(BENCH)
        self.shop = self.bench.workshop
        self.ask("expert mode")

    def test_it_is_kept_opened_and_never_written_over(self):
        self.assertIn("Nothing is on the board", self.ask("save it")[0])
        self.light_it()
        self.assertEqual(self.ask("save this as Night Light!"), ["Saved: night light"])
        holes = dict(self.shop.holes)
        self.ask("start over")
        self.assertEqual(self.shop.holes, {})
        self.light_it()
        self.assertIn("already", self.ask("save this as night light")[0])
        self.assertIn("night light", self.ask("show my projects")[0])
        self.ask("start over")
        self.ask("open the project night light")
        self.assertEqual(self.shop.holes, holes)
        self.assertFalse(self.shop.state.on)
        self.assertIn("no project", self.ask("open the project moon")[0])

    def test_it_keeps_what_is_built_by_itself(self):
        self.light_it()
        self.see({}, 2.5)
        self.assertEqual(load(self.folder, LAST)["holes"], self.shop.holes)

    def test_a_damaged_project_is_said_to_be(self):
        (self.folder / "broken").mkdir()
        (self.folder / "broken" / "project.json").write_text('{"version": 1, "devices": ["flux capacitor"]}')
        self.assertIn("cannot be read", self.ask("open the project broken")[0])

    def test_everything_is_written_to_build_it_for_real(self):
        self.light_it()
        self.ask("export this")
        place = self.folder / "build 1"
        self.assertEqual(self.bench.picture_to, place / "bench.png")
        parts = list(csv.reader((place / "parts.csv").read_text().splitlines()))
        self.assertIn(["1", "LED 5 mm red", "D1"], parts)
        rows = csv.DictReader((place / "wiring.csv").read_text().splitlines())
        wiring = {(row["name"], row["leg"]): row for row in rows}
        self.assertEqual(wiring["red led", "long leg"]["net"], wiring["470 ohm resistor", "right leg"]["net"])
        column, row = self.shop.holes["red led", "short leg"]
        self.assertEqual(wiring["red led", "short leg"]["hole"], f"{row}{column}")
        self.assertIn(f"short leg in {row}{column}", (place / "build.md").read_text())
        self.assertIn('(node (ref "D1") (pin "2"))', (place / "circuit.net").read_text())  # KiCad's anode
        model_file.load(place / "bench.glb")
        self.assertEqual(json.loads((place / "project.json").read_text())["version"], 1)

    def test_wires_make_one_net(self):
        devices = [make(name) for name in ("red led", "green led", "yellow wire")]
        holes = {("red led", "long leg"): (3, "a"), ("green led", "long leg"): (9, "a"),
                 ("yellow wire", "one end"): (3, "c"), ("yellow wire", "other end"): (9, "c")}
        self.assertEqual(nets(devices, {lead: strip(hole)[0] for lead, hole in holes.items()}),
                         {"N1": [("red led", "long leg"), ("green led", "long leg")]})


if __name__ == "__main__":
    unittest.main()
