"""The Arduino on the electronics bench: real programs, made by the real compiler, on a simulated chip in a circuit."""

import json
import os
import shutil
import time
import unittest
from unittest import mock

import numpy as np

from gesture_control import arduino
from gesture_control.circuit import NANO_WORKED, roots
from gesture_control.circuit_library import MODULES
from gesture_control.circuit_parts import HOLES
from gesture_control.circuit_words import understood
from gesture_control.manipulate import Hand
from gesture_control.workshop_talk import asked_for, program_in, with_program
from gesture_control.workshop_words import steps
from tests.test_circuit_module import _Desk

needs_tools = unittest.skipUnless(shutil.which("arduino-cli") and shutil.which("node"), "needs arduino-cli and node")
POWERED = ("put an arduino in", "connect the battery plus to the arduino vin",
           "connect the battery minus to the arduino ground")
LAMP = ("connect the arduino pin 9 to the 470 ohm resistor", "connect the resistor to the long leg of the LED",
        "connect the short leg of the LED to the arduino ground")
FAST = ("void setup() { pinMode(9, OUTPUT); }\n"
        "void loop() { digitalWrite(9, HIGH); delay(100); digitalWrite(9, LOW); delay(100); }\n")


class Programs(unittest.TestCase):
    @needs_tools
    def test_every_program_of_the_bench_can_be_made(self):
        for name, source in arduino.sketches().items():
            self.assertTrue(arduino.made(source).startswith(":"), name)

    @needs_tools
    def test_what_is_wrong_is_said_with_its_line(self):
        with self.assertRaisesRegex(ValueError, "Line 2 .*lamp"):
            arduino.made("void setup() {\n  pinMode(lamp, OUTPUT);\n}\nvoid loop() {}\n")

    def test_a_program_cannot_read_the_mac(self):
        for line in ('#include "/etc/passwd"', "#include </etc/passwd>", '#include "../../secret"', "# include FILE",
                     'asm(".incbin \\"/etc/passwd\\"");', '#inc\\\nlude "/etc/passwd"', "#pragma GCC poison x"):
            with mock.patch("subprocess.run") as run, self.assertRaisesRegex(ValueError, "not allowed"):
                arduino.made(f"{line}\nvoid setup() {{}}\nvoid loop() {{}}\n")
            run.assert_not_called()

    def test_without_the_tools_it_says_what_to_install(self):
        with mock.patch("subprocess.run", side_effect=FileNotFoundError), self.assertRaisesRegex(ValueError, "brew"):
            arduino.made("void setup() {}\nvoid loop() {}\n")


class _Powered(_Desk):
    def setUp(self):
        super().setUp()
        self.addCleanup(lambda: self.shop.boards.close())

    def made(self):
        """Until the compiler is done."""
        for _ in range(1500):
            self.see({})
            if not self.shop.boards.making:
                return self.see({}, 0.1)
            time.sleep(0.01)
        self.fail("the compiler did not end")


@needs_tools
class OnTheBench(_Powered):
    def test_a_new_one_blinks_its_own_light(self):
        self.all(*POWERED, "switch it on")
        self.made()
        lit = []
        for _ in range(25):
            self.see({}, 0.1)
            lit.append("arduino nano/light" in self.shop.glow(self.t, {}))
        self.assertIn(True, lit)
        self.assertIn(False, lit)

    def test_a_night_light_lights_when_it_is_dark(self):
        self.all(*POWERED, *LAMP, "connect the arduino 5 volts to the light sensor left leg",
                 "connect the light sensor right leg to the arduino analog 0",
                 "connect the 10k resistor left leg to the arduino a0",
                 "connect the 10k resistor right leg to the arduino ground", "load the night light on the arduino",
                 "switch it on")
        self.made()
        self.see({}, 0.5)
        self.assertAlmostEqual(int(self.shop.boards.serial["arduino nano"][0]), 512, delta=3)
        self.assertEqual(self.shop.light("red led"), 0.0)
        self.ask("cover the light sensor")
        self.see({}, 1.0)
        self.assertGreater(self.shop.light("red led"), 0.4)

    def test_a_dial_dims_a_light(self):
        self.all(*POWERED, *LAMP, "connect the arduino 5v to the dial left leg",
                 "connect the dial middle to the arduino a0", "connect the dial right leg to the arduino ground",
                 "load dial on the arduino", "turn the dial to 0 percent", "switch it on")
        self.made()
        self.see({}, 0.5)
        full = self.shop.live.average["red led"]
        self.ask("turn the dial to 75 percent")
        amps = []
        for _ in range(60):
            self.see({})
            amps.append(self.shop.live.average["red led"])
        self.assertAlmostEqual(sum(amps[20:]) / 40 / full, 0.25, delta=0.03)

    def test_it_starts_again_with_the_power_and_goes_on_with_a_new_program(self):
        self.all(*POWERED, *LAMP, "switch it on")
        self.ask("load fade on the arduino")
        self.made()
        self.assertIn("arduino nano", self.shop.boards.serial)
        self.ask("switch it off")
        self.see({}, 0.2)
        self.assertEqual(self.shop.boards.serial, {})
        self.bench.do("program", self.t, {}, ["arduino nano", None, FAST])
        self.ask("switch it on")
        self.made()
        self.see({}, 1.5)
        self.assertAlmostEqual(self.shop.blinks("red led"), 0.2, delta=0.02)
        self.ask("undo that")  # the power
        self.ask("undo that")
        self.assertIn("level", self.shop.programs()["arduino nano"])

    def test_a_wrong_program_is_said_and_the_old_one_goes_on(self):
        self.all(*POWERED, "switch it on")
        self.made()
        self.bench.do("program", self.t, {}, ["arduino nano", None, "void setup() { x(); }\nvoid loop() {}\n"])
        self.made()
        self.assertTrue(any("Line 1" in said and "goes on" in said for said in self.said), self.said)
        self.assertIn("Line 1", self.shop.told()["arduinos"]["arduino nano"]["wrong_with_it"])
        self.assertEqual(self.shop.reading("arduino nano").volts > 4.9, True)
        self.assertIn("arduino nano", self.shop.boards.serial)

    def test_nine_volts_on_a_pin_destroy_it(self):
        self.all(*POWERED, "switch it on")
        self.see({}, 0.5)
        self.assertNotIn("arduino nano", self.shop.state.burnt)
        self.ask("connect the battery plus to the arduino pin 4")
        self.see({}, 0.5)
        self.assertIn("arduino nano", self.shop.state.burnt)

    def test_a_light_without_a_resistor_takes_too_much_from_a_pin(self):
        self.all(*POWERED, "connect the arduino pin 9 to the long leg of the LED",
                 "connect the short leg of the LED to the arduino ground", "switch it on")
        steady = "void setup() { pinMode(9, OUTPUT); digitalWrite(9, 1); }\nvoid loop() {}\n"
        self.bench.do("program", self.t, {}, ["arduino nano", None, steady])
        self.made()
        self.see({}, 0.3)
        self.assertTrue(any("Pin d9" in words for words in self.shop.findings().values()), self.shop.findings())

    def test_nothing_is_plugged_in_under_it(self):
        self.all(*POWERED, *LAMP)
        rows = [HOLES[self.shop.holes["arduino nano", end]] for end in ("d1", "d13")]
        (left, low), (right, high) = rows
        for (name, _), hole in self.shop.holes.items():
            x, y = HOLES[hole]
            self.assertFalse(name != "arduino nano" and left <= x <= right and low <= y <= high, (name, hole))

    def test_it_keeps_its_program_in_a_module_and_in_the_export(self):
        self.all("new project lighthouse", *POWERED, *LAMP)
        self.bench.do("program", self.t, {}, ["arduino nano", None, FAST])
        self.ask("export it")
        self.assertEqual((self.folder / "lighthouse" / "arduino nano.ino").read_text(), FAST)
        self.assertIn("arduino nano.ino", (self.folder / "lighthouse" / "build.md").read_text())
        self.ask("store this as beacon")
        self.ask("start over")
        self.all("connect the battery plus to the beacon plus", "connect the battery minus to the beacon minus",
                 "switch it on")
        self.made()
        self.see({}, 1.5)
        self.assertAlmostEqual(self.shop.blinks("red led in beacon"), 0.2, delta=0.02)
        self.assertIn("beacon", MODULES)

    def test_what_he_saves_in_his_editor_goes_on_it(self):
        self.all("new project lighthouse", *POWERED)
        with mock.patch("subprocess.run") as opened:
            self.ask("edit the program")
        path = self.folder / "lighthouse" / "arduino nano.ino"
        self.assertEqual(opened.call_args[0][0][-1], str(path))
        path.write_text(FAST)
        os.utime(path, (1, 1))
        self.see({}, 3.0)
        self.assertEqual(self.shop.programs()["arduino nano"], FAST)


SERVO = ("put a servo in", "put in an aa pack", "connect the aa pack plus to the servo plus",
         "connect the aa pack minus to the servo ground", "connect the aa pack minus to the arduino ground",
         "connect the servo signal to the arduino pin 9")
SONAR = ("put a distance sensor in", "connect the distance sensor vcc to the arduino 5v",
         "connect the distance sensor ground to the arduino ground",
         "connect the distance sensor trig to arduino pin 7",
         "connect the distance sensor echo to arduino pin 8")
DRIVER = ("put a motor driver in", "put a motor in", "put in an aa pack",
          "connect the arduino 5v to the motor driver supply", "connect the motor driver ground to the arduino ground",
          "connect the aa pack plus to the motor driver motor supply",
          "connect the aa pack minus to the arduino ground",
          "connect the motor driver enable 1 to arduino pin 5", "connect the motor driver in 1 to arduino pin 4",
          "connect the motor driver in 2 to arduino pin 3", "connect the motor one end to the motor driver out 1",
          "connect the motor other end to the motor driver out 2")


@needs_tools
class Robots(_Powered):
    """What moves and what sees, worked by a program."""

    def angles(self, seconds):
        found = []
        for _ in range(round(seconds / 0.1)):
            self.see({}, 0.1)
            found.append(self.shop.state.memory["servo"]["angle"])
        return found

    def test_a_servo_goes_where_the_program_says_and_takes_its_time(self):
        self.all(*POWERED, *SERVO, "load sweep on the arduino", "switch it on")
        self.made()
        angles = self.angles(3.0)
        self.assertAlmostEqual(min(angles), 0, delta=1)
        self.assertAlmostEqual(max(angles), 180, delta=1)
        self.assertTrue(any(30 < angle < 150 for angle in angles))
        self.assertEqual(self.shop.told()["to_know"], [])

    def test_a_servo_that_is_held_takes_much_more(self):
        self.all(*POWERED, *SERVO, "load sweep on the arduino", "switch it on", "hold the servo")
        self.made()
        amps = []
        for _ in range(25):
            self.see({}, 0.1)
            amps.append(self.shop.reading("servo").amps)
        self.assertGreater(max(amps), 0.6)

    def test_nine_volts_are_too_much_for_a_servo(self):
        self.all("put a servo in", "connect the battery plus to the servo plus",
                 "connect the battery minus to the servo ground", "switch it on")
        self.assertIn("made for 5 to 6", " ".join(self.shop.told()["to_know"]))
        self.see({}, 3.0)
        self.assertIn("servo", self.shop.state.burnt)

    def test_supplies_whose_minus_is_apart_are_told_of_and_harm_nothing(self):
        self.all(*POWERED, *(line for line in SERVO if line != SERVO[4]), "switch it on")
        self.made()
        self.see({}, 1.0)
        self.assertIn("minus of one supply", " ".join(self.shop.told()["to_know"]))
        self.assertEqual(self.shop.state.burnt, set())

    def test_a_distance_sensor_measures_what_is_put_before_it(self):
        self.all(*POWERED, *SONAR, "load distance on the arduino", "switch it on")
        self.made()
        for said, cm in (("put something 25 cm from the distance sensor", 25),
                         ("take the hand away from the distance sensor", 100)):
            self.ask(said)
            self.see({}, 0.5)
            wrote = [line for line in self.shop.boards.serial["arduino nano"] if line]
            self.assertAlmostEqual(int(wrote[-1]), cm, delta=1)

    def test_an_open_hand_before_the_distance_sensor_is_seen(self):
        self.all("put a distance sensor in")
        sensor = np.array(self.shop.bodies["distance sensor"])
        before, beside = (Hand(self.shop.in_scene((*sensor + away, 2.0)), None, False) for away in ((0, -10), (12, 0)))
        self.see({"a": before}, 0.1)
        self.assertLess(self.shop.state.far["distance sensor"], 30)
        self.see({"a": beside}, 0.1)
        self.assertEqual(self.shop.state.far["distance sensor"], 100)

    def test_a_barrier_lifts_for_what_comes_near(self):
        self.all(*POWERED, *SERVO, *SONAR, "load barrier on the arduino", "switch it on")
        self.made()
        self.assertAlmostEqual(self.angles(1.0)[-1], 0, delta=1)
        self.ask("put something 10 centimetres from the distance sensor")
        self.assertAlmostEqual(self.angles(1.0)[-1], 90, delta=1)

    def test_a_motor_driver_turns_a_motor_both_ways(self):
        self.all(*POWERED, *DRIVER, "load drive on the arduino", "switch it on")
        self.made()
        speeds = []
        for _ in range(45):
            self.see({}, 0.1)
            speeds.append(self.shop.state.memory["motor"])
            self.assertFalse([line for line in self.shop.told()["to_know"] if "milliamps to carry" in line])
        self.assertGreater(max(speeds), 250)
        self.assertLess(min(speeds), -150)
        self.assertLess(-min(speeds), max(speeds))  # the second way at half power

    def test_there_is_always_room_for_one_more_wire(self):
        self.all(*POWERED)
        for i in range(8):
            self.ask("give me another green wire")
        wires = [name for name, device in self.shop.devices.items() if device.kind == "wire"]
        for name in wires:
            self.ask(f"connect the {name} one end to the arduino ground")
        root = roots(list(self.shop.devices.values()), self.shop.nodes())
        nodes = self.shop.nodes()
        for name in wires:
            self.assertIn(root[nodes[name, "one end"]], (root[nodes["arduino nano", "ground"]],
                                                         root[nodes["arduino nano", "ground 2"]]), name)


class RobotWords(unittest.TestCase):
    def test_ways_to_say_it(self):
        for text, meant in (
            ("put something 20 centimetres in front of the ultrasonic sensor", ("far", ["distance sensor", "20"])),
            ("hold my hand 5 cm away", ("far", ["5"])),
            ("take the hand away", ("far", ["away"])),
            ("hold the servo still", ("hold", "servo")),
            ("give me a servo motor", ("new", "servo")),
            ("connect the AA batteries plus to the L293D motor supply",
             ("connect", ["aa pack plus", "motor driver motor supply"])),
            ("connect the h-bridge input one to the arduino pin 4",
             ("connect", ["motor driver in 1", "arduino nano pin 4"])),
            ("connect the sonar trigger to the arduino pin 7",
             ("connect", ["distance sensor trig", "arduino nano pin 7"])),
            ("put the phone charger in", ("put", "usb power")),
            ("open the robots drawer", ("drawer", "5")),
        ):
            self.assertEqual(understood(text, {}), meant, text)


class Words(unittest.TestCase):
    def test_ways_to_say_it(self):
        nano = "arduino nano"
        for said, meant in (
                ("load blink on the Arduino", ("program", [nano, "blink"])),
                ("upload the night light program to the nano", ("program", [nano, "night light"])),
                ("program the arduino nano", ("program", [nano, None])),
                ("program the Arduino with fade", ("program", [nano, "fade"])),
                ("show me the program", ("code", None)),
                ("show the serial monitor", ("code", None)),
                ("hide the program", ("no code", None)),
                ("what programs are there", ("programs", None)),
                ("edit the program", ("edit program", None)),
                ("restart the arduino", ("restart", nano)),
                ("connect pin 13 of the Arduino to the red LED",
                 ("connect", [f"{nano} pin 13", "red led"])),
                ("connect the arduino's analog 0 to the dial middle", ("connect", [f"{nano} a0", "dial middle"])),
                ("put the Arduino in", ("put", nano)),
                ("put the red led in", ("put", "red led"))):
            self.assertEqual(understood(said, {}), meant, said)

    def test_ruby_writes_a_program_and_does_not_read_it_aloud(self):
        reply = f"DO: BENCH program the arduino nano\nNow it is quick.\n```cpp\n{FAST}```\n"
        whole, program = program_in(reply)
        self.assertEqual(program, FAST)
        text, sentences = asked_for(whole)
        self.assertNotIn("digitalWrite", text)
        asked = with_program(steps(f"ruby {sentences}", ("breadboard", "arduino nano"), (), alone=False), program)
        self.assertEqual(json.loads(json.dumps(asked)), [["program", ["arduino nano", None, FAST]]])

    def test_a_program_that_is_cut_off_is_not_put_on(self):
        whole, program = program_in("DO: BENCH program the arduino nano\nHere.\n```\nvoid setup() {")
        self.assertIsNone(program)
        self.assertNotIn("setup", whole)

    def test_the_pins_are_those_of_the_chip(self):
        self.assertEqual((len(NANO_WORKED), NANO_WORKED[13], NANO_WORKED[14]), (20, "d13", "a0"))


if __name__ == "__main__":
    unittest.main()
