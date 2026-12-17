"""The Arduino on the electronics bench: real programs, made by the real compiler, on a simulated chip in a circuit."""

import json
import os
import shutil
import time
import unittest
from unittest import mock

from gesture_control import arduino
from gesture_control.circuit import NANO_WORKED
from gesture_control.circuit_library import MODULES
from gesture_control.circuit_parts import HOLES
from gesture_control.circuit_words import understood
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


@needs_tools
class OnTheBench(_Desk):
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
