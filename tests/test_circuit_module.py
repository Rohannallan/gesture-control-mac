"""What was built used again: modules, the storage, and projects that are combined."""

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gesture_control.bench import Bench
from gesture_control.circuit_library import MODULES
from gesture_control.circuit_module import cut
from gesture_control.circuit_library import DRAWERS
from gesture_control.circuit_parts import HOLES, drawers, in_box, module_size, shape
from gesture_control.circuit_project import LAST, load, saved
from gesture_control.circuit_shop import BUTTONS
from gesture_control.circuit_words import BENCH, understood
from gesture_control.manipulate import Hand
from gesture_control.workshop_words import steps
from tests.test_circuit import HALF_UP, _Bench, needs_spice

BLINKER = ("connect the battery plus to the plus rail", "connect the battery minus to the minus rail",
           "put the timer chip in", "connect timer chip pin 8 to the plus rail",
           "connect timer chip pin 4 to the plus rail", "connect timer chip pin 1 to the minus rail",
           "connect timer chip pin 2 to timer chip pin 6", "connect the 10k resistor left leg to the plus rail",
           "connect the 10k resistor right leg to timer chip pin 7", "connect the 47k resistor left leg to timer "
           "chip pin 7", "connect the 47k resistor right leg to timer chip pin 6",
           "connect the 10 uf capacitor plus to timer chip pin 6",
           "connect the 10 uf capacitor minus to the minus rail")


@needs_spice
class _Desk(_Bench):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.addCleanup(MODULES.clear)
        self.folder = Path(place.name)
        self.start()

    def start(self):
        """The program opened, as on another day."""
        self.bench, self.t, self.said = Bench(projects=self.folder), 0.0, []
        self.bench.open(BENCH)
        self.shop = self.bench.workshop
        self.ask("expert mode")

    def all(self, *sentences):
        for sentence in sentences:
            said = self.ask(sentence)
            self.assertFalse(any(word in str(said) for word in ("no room", "There is no", "Say ")), (sentence, said))

    def lamp(self):
        """A red LED with its resistor, stored as "lamp"."""
        self.light_it()
        self.assertIn("Its pins are plus, minus", self.ask("store this as lamp")[0])

    def press(self, button):
        left, low, right, high = BUTTONS[button]
        at = ((left + right) / 2 * HALF_UP, (low + high) / 2 * HALF_UP, 0.0)
        self.see({"Right": Hand(at, None, True)}, 0.2)
        self.see({}, 0.3)


class Storage(_Desk):
    def test_a_module_does_what_its_parts_did(self):
        self.light_it()
        self.ask("switch it on")
        amps = self.shop.reading("red led").amps
        self.ask("store this as lamp")
        self.ask("start over")
        self.all("connect the battery plus to the lamp plus", "connect the minus of the lamp to the battery minus",
                 "switch it on")
        self.assertAlmostEqual(self.shop.reading("red led in lamp").amps, amps, 5)
        self.assertAlmostEqual(self.shop.reading("lamp").amps, amps, 5)
        self.assertGreater(self.shop.light("red led in lamp"), 0.5)
        self.assertIn("lamp/lamp red led", self.shop.glow(self.t, {}))

    def test_two_of_a_timer_blink_each_for_itself_and_drive_what_is_outside(self):
        self.all(*BLINKER, "bring out timer chip pin 3 as signal")
        self.assertIn("plus, minus, signal", self.ask("store this as blinker")[0])
        self.ask("start over")
        self.all("connect the battery plus to the plus rail", "connect the battery minus to the minus rail",
                 "put the blinker in", "connect the blinker plus to the plus rail",
                 "connect the blinker minus to the minus rail", "connect the blinker signal to the 470 ohm resistor",
                 "connect the resistor to the long leg of the LED",
                 "connect the short leg of the LED to the minus rail",
                 "put another blinker in", "connect the blinker 2 plus to the plus rail",
                 "connect the blinker 2 minus to the minus rail", "switch it on")
        self.see({}, 5.0)
        self.assertAlmostEqual(self.shop.blinks("red led"), 0.693 * (10e3 + 2 * 47e3) * 10e-6, delta=0.04)
        self.assertIn("timer chip in blinker 2", self.shop.state.memory)

    def test_a_module_in_a_module(self):
        self.lamp()
        self.ask("start over")
        self.all("connect the battery plus to the lamp plus", "connect the lamp minus to the 100 ohm resistor",
                 "connect the resistor to the battery minus", "store this as signal light")
        self.ask("start over")
        self.all("connect the battery plus to the signal light plus",
                 "connect the signal light minus to the battery minus",
                 "switch it on")
        self.assertAlmostEqual(self.shop.reading("red led in lamp in signal light").amps, 7.1 / 574, 3)
        self.assertGreater(self.shop.light("red led in lamp in signal light"), 0.5)
        self.assertIn("signal light/lamp red led in lamp", {part.name for part in shape("signal light")})
        self.assertIn("inside itself", " ".join(self.ask("open the lamp") + self.ask("connect the signal light plus to "
                      "the battery plus") + self.ask("store it")))

    def test_only_some_parts_are_stored_with_a_pin_where_they_were_cut_off(self):
        self.light_it()
        self.ask("store the LED as light one")
        self.assertEqual(len(MODULES["light one"].device.ends), 2)
        self.assertIn("minus", MODULES["light one"].device.ends)

    def test_a_better_one_is_better_everywhere_and_keeps_its_pins(self):
        self.lamp()
        self.ask("new project alpha in robots")
        self.all("connect the battery plus to the lamp plus", "connect the lamp minus to the battery minus")
        self.see({}, 2.5)
        self.ask("open the lamp")
        self.assertEqual(self.shop.editing, "lamp")
        self.ask("swap the 470 ohm resistor for the 1k resistor")
        self.assertIn("alpha in robots", self.ask("store it")[0])
        self.ask("open project alpha")
        self.ask("switch it on")
        self.assertAlmostEqual(self.shop.reading("red led in lamp").amps, 7.2 / 1000, 3)
        self.assertEqual(len(list((self.folder / "storage" / "lamp" / "before").iterdir())), 1)
        self.ask("open the lamp")
        self.ask("take the battery's minus out")
        self.assertIn("plus, minus", f"plus, {', '.join(MODULES['lamp'].device.ends[1:])}")  # what it was goes on
        self.assertIn("alpha in robots", self.ask("where is the lamp used")[0])

    def test_it_is_there_on_another_day_and_comes_out_of_the_box_by_hand(self):
        self.lamp()
        self.start()
        self.assertIn("lamp", self.ask("open the storage")[0])
        self.assertEqual(drawers()[-1], ("Storage", ("lamp",)))
        from gesture_control.circuit_parts import cell_at
        left, low, right, high = cell_at(0)
        self.assertTrue(in_box((left + right) / 2, (low + high) / 2))
        eye = self.shop._in_model(self.shop.eye)
        at = ((left + right) / 2, (low + high) / 2)
        start = eye[:2] + (at - eye[:2]) * eye[2] / (eye[2] + 3.5)
        self.carry(start, HOLES[9, "a"])
        self.assertEqual(self.shop.holes["lamp", "plus"], (9, "a"))
        self.assertLess(module_size("lamp")[0], 0)

    def test_ruby_who_reads_sentences_in_another_program_knows_what_is_in_storage(self):
        self.lamp()
        names = json.loads(json.dumps(self.bench.names))
        with mock.patch.dict(MODULES, clear=True):
            found = steps("ruby connect the lamp's plus to the battery plus then store it", names, [BENCH], alone=False)
        self.assertEqual(found, (("connect", ["lamp plus", "battery plus"]), ("store", [[], None])))

    def test_what_burns_inside_is_said_and_a_new_one_works(self):
        self.ask("connect the battery plus to the red led long leg")
        self.ask("connect the red led short leg to the battery minus")
        self.ask("store it as bare lamp")
        self.ask("start over")
        self.all("connect the battery plus to the bare lamp plus", "connect the bare lamp minus to the battery minus",
                 "switch it on")
        self.see({}, 0.5)
        self.assertTrue(any("red led in bare lamp burnt out" in said for said in self.said), self.said)
        self.ask("switch it off")
        self.ask("take the bare lamp out")
        self.assertTrue(self.shop.burnt_in("bare lamp"))
        self.assertIn("A new bare lamp", self.ask("give me a new bare lamp")[0])
        self.assertFalse(self.shop.state.burnt)

    def test_its_button_and_dial_are_worked_from_outside(self):
        self.all("connect the battery plus to the button", "connect the button to the 470 ohm resistor",
                 "connect the resistor to the red led long leg", "connect the red led short leg to the dial",
                 "connect the dial middle to the battery minus", "store this as door bell")
        self.ask("start over")
        self.all("connect the battery plus to the door bell plus", "connect the door bell minus to the battery minus",
                 "turn the dial in the door bell to 0 percent", "switch it on")
        self.assertAlmostEqual(self.shop.reading("red led in door bell").amps, 0.0, 5)
        self.ask("hold the button in the door bell")
        self.assertAlmostEqual(self.shop.reading("red led in door bell").amps, 0.015, 3)
        self.ask("let go of the door bell")
        spot = self.shop.spots["door bell", None]
        self.see({"Right": Hand(self.at(spot[0] + 1, spot[1] - 3.5), None, True)}, 0.3)
        self.assertGreater(self.shop.reading("red led in door bell").amps, 0.01)
        self.see({}, 0.3)
        self.assertEqual(self.shop.state.pressed, set())
        self.assertIn("inside the door bell", self.ask("take the red led in the door bell out")[0])

    def test_names_that_mean_something_else_are_refused(self):
        self.light_it()
        for name in ("battery", "lamp 2", "power on", "undo", "light in hall"):
            self.assertNotIn("In storage", self.ask(f"store this as {name}")[0], name)
        self.assertEqual(MODULES, {})

    def test_nothing_to_store_is_said(self):
        self.assertIn("nothing on the board", self.ask("store this as thing")[0])
        with self.assertRaises(ValueError):
            cut(self.shop.layout())

    def test_a_damaged_module_is_said_and_stops_nothing(self):
        self.lamp()
        (self.folder / "storage" / "lamp" / "module.json").write_text('{"version": 1}')
        bench = Bench(projects=self.folder)
        self.assertIn("lamp cannot be read", bench.open(BENCH))


class Spaces(_Desk):
    def test_projects_in_spaces(self):
        self.assertIn("arm in robots", self.ask("new project arm in robots")[0])
        self.light_it()
        self.see({}, 2.5)
        self.assertEqual(load(self.folder, "robots/arm")["holes"], self.shop.holes)
        self.ask("new project called Night Light")
        self.assertEqual(self.shop.holes, {})
        self.light_it()
        self.assertIn("It is in house", self.ask("move this project to house")[0])
        self.assertEqual({name for name in saved(self.folder) if name != LAST}, {"robots/arm", "house/night light"})
        self.ask("open project arm")
        self.assertEqual(self.shop.project, "robots/arm")
        self.assertIn("is a space", self.ask("new project robots")[0])
        self.assertIn("not a space", " ".join(self.ask("new project lone") + self.ask("new project alpha in lone")))

    def test_the_same_name_in_two_spaces_is_asked_about(self):
        self.ask("new project arm in robots")
        self.ask("new project arm in toys")
        self.assertIn("Say which", self.ask("open project arm")[0])
        self.ask("open project robots arm")
        self.assertEqual(self.shop.project, "robots/arm")

    def test_a_project_goes_into_another_as_one_piece(self):
        self.light_it()
        self.ask("save this as night light")
        self.ask("new project house")
        self.assertIn("one piece", self.ask("add the project night light to this")[0])
        self.all("connect the battery plus to the night light plus",
                 "connect the night light minus to the battery minus",
                 "switch it on")
        self.assertGreater(self.shop.reading("red led in night light").amps, 0.01)

    def test_parts_are_taken_from_another_project(self):
        self.all(*BLINKER, "save this as clock", "new project two")
        self.assertIn("On the mat: 47k resistor", self.ask("take the 47k resistor from the project clock")[0])
        said = self.ask("take the timer chip and the 10k resistor from clock as heart")[0]
        self.assertIn("one piece", said)
        self.assertIn("heart", MODULES)
        self.assertIn("no project", self.ask("take the timer chip from moon")[0])
        self.assertIn("There is no", self.ask("take the relay from clock")[0])

    def test_the_shelf_opens_a_project_with_a_pinch(self):
        self.light_it()
        self.ask("save this as night light")
        self.ask("new project two")
        self.press("projects")
        self.assertEqual({name for name, _ in self.shop.shelf}, {"night light", "two"})
        at = [name for name, _ in self.shop.shelf].index("night light") + 1
        self.press(f"shelf {at}")
        self.assertEqual(self.shop.project, "night light")
        self.assertIsNone(self.shop.shelf)

    def test_the_export_is_of_one_whole_circuit(self):
        self.lamp()
        self.ask("new project house")
        self.all("connect the battery plus to the lamp plus", "connect the lamp minus to the battery minus",
                 "export it")
        place = self.folder / "house"
        self.assertEqual(self.bench.picture_to, place / "bench.png")
        rows = {(row["name"],
                 row["leg"]): row for row in csv.DictReader((place / "wiring.csv").read_text().splitlines())}
        self.assertEqual(rows["470 ohm resistor in lamp", "left leg"]["net"], rows["battery", "plus"]["net"])
        self.assertEqual(rows["red led in lamp", "short leg"]["net"], "GND")
        self.assertIn("First the lamp, on a board of its own", (place / "build.md").read_text())
        self.assertIn("LED 5 mm red", (place / "parts.csv").read_text())
        self.assertEqual(json.loads((place / "project.json").read_text())["devices"], ["battery", "lamp"])


class Words(unittest.TestCase):
    def test_ways_to_say_it(self):
        for text, meant in (
                ("Store this in storage as motor brain", ("store", [[], "motor brain"])),
                ("make this a module called LED bar", ("store", [[], "led bar"])),
                ("put it in storage as blinker", ("store", [[], "blinker"])),
                ("store the timer chip, the 47k resistor and the LED as blinker",
                 ("store", [["timer chip", "47k resistor", "led"], "blinker"])),
                ("what's in storage", ("drawer", str(len(DRAWERS)))),
                ("open the motor driver", ("edit module", "motor driver")),
                ("give me another motor driver", ("new", "motor driver")),
                ("connect the motor driver's base to the battery plus", ("connect", ["motor driver base",
                                                                                      "battery plus"])),
                ("which projects use the motor driver", ("used in", "motor driver")),
                ("new project robot arm in the space robots", ("new project", ["robot arm", "robots"])),
                ("move this project to robots", ("move project", ["robots", None])),
                ("take the motor driver from the project robot arm",
                 ("take from", [["motor driver"], "robot arm", None])),
                ("combine this with the project night light", ("add project", ["night light", None])),
                ("label the connector signal", ("label", ["connector", "signal"])),
                ("put it in", ("put", None)), ("put the red LED in", ("put", "red led"))):
            self.assertEqual(understood(text, {"motor driver": ("emitter", "base", "collector")}), meant, text)


if __name__ == "__main__":
    unittest.main()
