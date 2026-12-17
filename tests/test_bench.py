"""The workbench: real order, the cut, the build, other models, and Ruby's end of it."""

import json
import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from gesture_control import model_file, terminal_session
from gesture_control.assembly import IN_PLACE, Assembly, Pose
from gesture_control.bench import Bench
from gesture_control.challenge import order_off
from gesture_control.config import (
    BUILD_LEVELS, BUILD_SLOTS_CM, MODEL_MOST_PARTS, MODEL_SIZE_CM, WORKSHOP_BOTH_S, WORKSHOP_EYE_CM,
)
from gesture_control.engine_model import engine
from gesture_control.machines import drone, jet_engine
from gesture_control.manipulate import Hand
from gesture_control.ruby import EMERGENCY_REPLY, Command, CommandRequest
from gesture_control.solids import box, join
from gesture_control.workshop_ruby import RubyVoice
from gesture_control.workshop_view import WorkshopView
from gesture_control.workshop_words import understood

DT = 1 / 30
MACHINES = (engine, jet_engine, drone)


def hand(at, pinched=True, turn=None):
    return Hand(np.array(at, float), turn or Rotation.identity(), pinched)


class OnTheBench(unittest.TestCase):
    def setUp(self):
        self.bench, self.t, self.said = Bench(), 0.0, []

    @property
    def shop(self):
        return self.bench.workshop

    def see(self, hands, seconds=DT):
        for _ in range(max(round(seconds / DT), 1)):
            self.t += DT
            self.shop.hands(self.t, DT, hands)
            if (said := self.bench.step(self.t, hands)) is not None:
                self.said.append(said[0])
            self.shop.advance(self.t, DT)

    def do(self, command, what=None, hands=None):
        return self.bench.do(command, self.t, hands or {}, what)

    def place(self, name, at=None):
        """Where the middle of a part is, in the scene."""
        return self.shop.pose.of(self.shop.assembly.pose(name) if at is None else at).position

    def hold(self, seconds=WORKSHOP_BOTH_S + 0.1):
        """One hand on the engine, at a corner with no part of its own in front."""
        self.left = hand(self.place("engine block") + (-6, -4, 0))
        self.see({"left": self.left}, seconds)

    def drag(self, name, to, steps=20):
        start = self.place(name)
        self.see({"left": self.left, "right": hand(start)})
        for share in np.linspace(0, 1, steps):
            self.see({"left": self.left, "right": hand(start + share * (np.asarray(to, float) - start))})
        return hand(to)


class TheRealOrder(OnTheBench):
    def test_every_machine_comes_apart_and_the_last_part_stays(self):
        for machine in MACHINES:
            parts = Assembly(machine())
            order = order_off(parts)
            self.assertEqual(len(order), len(parts.parts) - 1)
            self.assertEqual(len(set(order)), len(order))
            for part in order:
                self.assertEqual(parts.in_the_way(part), [], part)
                parts.put(part, IN_PLACE)
            for part in reversed(order):
                self.assertEqual(parts.missing(part), [], part)
                parts.put(part, None)

    def test_what_is_in_the_way_of_a_piston(self):
        parts = Assembly(engine())
        way = parts.way_to("piston 1")
        self.assertEqual(way[-1], "piston 1")
        self.assertLess(way.index("head cover"), way.index("cylinder head"))
        self.assertIn("oil pan", way)
        self.assertEqual(parts.way_to("head cover"), ["head cover"])

    def test_a_stuck_part_stays_and_it_says_what_comes_first(self):
        self.do("ordered")
        self.hold()
        stuck = "piston 2"
        self.assertEqual(self.shop.stuck_at(self.place(stuck)), stuck)
        self.drag(stuck, self.place(stuck) + (0, 12, 0))
        self.assertEqual(self.shop.assembly.moved, {})
        self.assertEqual(len(self.said), 1)
        self.assertIn("Take off the", self.said[0])
        self.assertEqual(self.shop.held_parts(), [])
        self.see({"left": self.left})  # the stuck hand opens, and the engine is still held
        self.assertEqual(self.shop.mode, "hold")

    def test_the_head_takes_its_valves_along(self):
        parts = Assembly(engine())
        valve, head = parts.pose("intake valves 1").position, parts.pose("cylinder head").position
        parts.put("cylinder head", Pose(np.array((0.0, 9.0, 0.0)), Rotation.identity(), 1.0))
        np.testing.assert_allclose(parts.pose("intake valves 1").position - valve, (0, 9, 0), atol=1e-9)
        np.testing.assert_allclose(parts.pose("cylinder head").position - head, (0, 9, 0), atol=1e-9)
        parts.put("intake valves 1", Pose(np.array((3.0, 0.0, 0.0)), Rotation.identity(), 1.0))
        lies = parts.pose("intake valves 1").position
        parts.put("cylinder head", None)  # what was taken off it stays where it is
        np.testing.assert_allclose(parts.pose("intake valves 1").position, lies, atol=1e-9)

    def test_a_drone_s_arm_takes_its_motor_and_prop_along(self):
        parts = Assembly(drone())
        before = {name: parts.pose(name).position for name in parts.parts}
        parts.put("front left arm", Pose(np.array((0.0, 5.0, 0.0)), Rotation.identity(), 1.0))
        for name in ("front left arm", "front left motor", "front left prop"):
            np.testing.assert_allclose(parts.pose(name).position - before[name], (0, 5, 0), atol=1e-9)
        np.testing.assert_allclose(parts.pose("back left prop").position, before["back left prop"], atol=1e-9)

    def test_too_early_it_does_not_go_in(self):
        self.do("ordered")
        out = Pose(np.array((0.0, 14.0, 0.0)), Rotation.identity(), 1.0)
        self.shop.assembly.put("head cover", IN_PLACE)
        self.shop.assembly.put("intake cam gear", IN_PLACE)
        self.shop.assembly.put("intake camshaft", out)
        self.shop.assembly.put("head cover", Pose(np.array((0.0, 1.0, 0.0)), Rotation.identity(), 1.0))
        self.assertEqual(self.shop.assembly.missing("head cover"), ["intake camshaft"])
        self.assertTrue(self.shop.at_home("head cover"))
        self.assertFalse(self.shop.fits("head cover"))
        self.do("any order")
        self.assertTrue(self.shop.fits("head cover"))

    def test_the_hint_gives_the_whole_way(self):
        self.do("ordered")
        at = self.place("piston 4")
        said = self.do("hint", hands={"right": hand(at, pinched=False)})
        self.assertTrue(said.startswith(("To take off the", "The")), said)
        self.assertIsNotNone(self.bench.hint)


class TheBuild(OnTheBench):
    def finish(self):
        for part in reversed(self.bench.build.parts):
            self.assertEqual(self.shop.assembly.missing(part), [])
            self.shop.assembly.put(part, None)
        self.see({})

    def test_the_parts_lie_round_the_model_on_the_screen(self):
        (wide, high), _, (clear_x, clear_y) = BUILD_SLOTS_CM
        for model in ("engine", "jet engine", "drone"):
            for level in BUILD_LEVELS:
                self.bench.open(model)
                self.do("build", level)
                parts = list(self.bench.build.parts)
                self.see({}, 4)
                at = np.array([self.place(part) for part in parts])
                self.assertTrue((np.abs(at[:, 0]) <= wide + 0.1).all() and (np.abs(at[:, 1]) <= high + 0.1).all())
                self.assertTrue(((np.abs(at[:, 0]) > clear_x) | (np.abs(at[:, 1]) > clear_y)).all())
                apart = np.linalg.norm(at[:, None] - at[None], axis=2) + 99 * np.eye(len(at))
                self.assertGreater(apart.min(), 3.0, (model, level))
                self.do("end build")

    def test_it_is_timed_and_the_best_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            self.bench = Bench(builds=Path(folder) / "workshop" / "builds.jsonl")
            for wait in (20, 10, 15):
                self.do("build", "easy")
                self.see({}, 3)
                self.assertFalse(self.said and self.said[-1].startswith("Built") and self.bench.build is None)
                self.see({}, wait)
                self.finish()
                self.assertIsNone(self.bench.build)
                self.assertFalse(self.shop.ordered or self.shop.building)
            self.assertNotIn("best", self.said[0])
            self.assertIn("Your best yet", self.said[1])
            self.assertRegex(self.said[2], r"Your best is 1\d seconds")

    def test_nothing_but_hands_puts_it_together(self):
        self.do("build", "easy")
        self.see({}, 3)
        out = len(self.shop.assembly.moved)
        for command in ("reset", "pull", "apart", "together", "any order"):
            self.assertIn("end the build", self.do(command))
        for _ in range(3):  # quick pinches
            self.see({"right": hand((0, 0, 0))}, 0.1)
            self.see({}, 0.1)
        self.see({}, 2)
        self.assertEqual(len(self.shop.assembly.moved), out)
        self.do("end build")
        self.see({}, 2)
        self.assertEqual(self.shop.assembly.moved, {})

    def test_a_part_is_carried_home_by_one_hand(self):
        self.do("build", "easy")
        self.see({}, 3)
        part = self.bench.build.next(self.shop)[0]
        start, end = self.place(part), self.place(part, self.shop.assembly.place(part))
        self.see({"right": hand(start)})
        self.assertEqual(self.shop.held_parts(), [part])
        for share in np.linspace(0, 1, 30):
            self.see({"right": hand(start + share * (end - start))})
        self.see({"right": hand(end)}, 0.5)
        self.see({}, 1)
        self.assertNotIn(part, self.shop.assembly.moved)

    def test_the_hint_is_a_part_that_goes_in_now(self):
        self.do("build", "hard")
        self.see({}, 4)
        self.assertEqual(self.do("hint"), f"Next: the {self.bench.hint}")
        self.assertEqual(self.shop.assembly.missing(self.bench.hint), [])


class TheCut(OnTheBench):
    def test_it_goes_with_an_open_hand_and_stays_where_it_is_left(self):
        self.shop.pose = Pose(np.zeros(3), Rotation.identity(), 1.0)
        self.do("cut")
        self.see({"right": hand((0, 0, 3), pinched=False)})
        along, far = self.bench.cut.plane(self.shop.pose)
        np.testing.assert_allclose(along, (0, 0, 1), atol=1e-9)
        self.assertAlmostEqual(far, 3.0)
        sideways = Rotation.from_euler("y", 90, degrees=True)  # the palm faces along x
        self.see({"right": hand((2, 0, 0), False, sideways)})
        self.assertEqual(np.argmax(np.abs(self.bench.cut.plane(self.shop.pose)[0])), 0)
        self.see({"right": hand((2, 0, 0), True, sideways)})
        before = self.bench.cut.plane(self.shop.pose)[1]
        self.see({"right": hand((5, 0, 0), False, sideways)})
        self.assertEqual(self.bench.cut.plane(self.shop.pose)[1], before)
        self.do("close cut")
        self.assertIsNone(self.bench.cut)

    def test_the_picture_shows_the_inside_solid(self):
        solid = model_file._parts([("block", *box((10, 10, 10), (0, 0, 0)))], "a test")
        try:
            view = WorkshopView((320, 200), solid)
        except Exception as error:  # moderngl's own, where there is no graphics card
            self.skipTest(str(error))
        place = {"block": np.eye(4)}
        eye = np.array((0.0, 0.0, WORKSHOP_EYE_CM))
        whole = view.draw(place, {}, eye=eye, bright=0.0)
        half = view.draw(place, {}, eye=eye, cut=(np.array((0.0, 0.0, 1.0)), 0.0), bright=0.0)
        gone = view.draw(place, {}, eye=eye, cut=(np.array((0.0, 0.0, 1.0)), -MODEL_SIZE_CM), bright=0.0)
        spared = view.draw(place, {}, eye=eye, cut=(np.array((0.0, 0.0, 1.0)), -MODEL_SIZE_CM), whole={"block"},
                           bright=0.0)
        view.close()
        middle = [int(picture[95:105, 155:165].sum()) for picture in (whole, half, gone, spared)]
        self.assertGreater(middle[1], 3 * middle[2])  # cut through, it is solid there, not a hollow shell
        self.assertNotEqual(middle[0], middle[1])
        self.assertEqual(middle[0], middle[3])


def stl(vertices, triangles):
    rows = b"".join(struct.pack("<12fH", 0, 0, 0, *vertices[t].ravel(), 0) for t in triangles)
    return bytes(80) + struct.pack("<I", len(triangles)) + rows


def obj(**solids):
    lines, start = [], 1
    for name, (vertices, triangles) in solids.items():
        lines += [f"o {name}", *(f"v {x} {y} {z}" for x, y, z in vertices)]
        lines += [f"f {a + start}//1 {b + start}//1 {c + start}//1" for a, b, c in triangles]
        start += len(vertices)
    return "\n".join(lines).encode()


def glb(vertices, triangles, **node):
    points, corners = vertices.astype("<f4").tobytes(), triangles.astype("<u2").tobytes()
    tree = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
            "nodes": [{"children": [1], "translation": [5, 0, 0]}, {"mesh": 0, "name": "Left_Wing", **node}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
            "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(vertices), "type": "VEC3"},
                          {"bufferView": 1, "componentType": 5123, "count": triangles.size, "type": "SCALAR"}],
            "bufferViews": [{"buffer": 0, "byteLength": len(points)},
                            {"buffer": 0, "byteOffset": len(points), "byteLength": len(corners)}],
            "buffers": [{"byteLength": len(points) + len(corners)}]}
    text = json.dumps(tree).encode()
    text += b" " * (-len(text) % 4)
    binary = points + corners + bytes(-(len(points) + len(corners)) % 4)
    body = struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(binary), b"BIN\0") + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body


class HisOwnModels(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def load(self, name, data):
        (self.folder / name).write_bytes(data)
        return model_file.load(self.folder / name)

    def test_one_lump_is_divided_where_it_is_not_joined(self):
        two = join(box((2, 2, 2), (0, 0, 0)), box((1, 1, 1), (6, 0, 0)))
        for data in (stl(*two), b"solid x\n" + b"\n".join(
                b"facet normal 0 0 0\nouter loop\n" + b"\n".join(
                    "vertex {} {} {}".format(*two[0][i]).encode() for i in t) + b"\nendloop\nendfacet"
                for t in two[1]) + b"\nendsolid x"):
            parts = self.load("two.stl", data)
            self.assertEqual([part.name for part in parts], ["part 1", "part 2"])
            everything = np.vstack([part.vertices for part in parts])
            self.assertAlmostEqual(np.ptp(everything, axis=0).max(), MODEL_SIZE_CM)
            np.testing.assert_allclose(everything.min(axis=0) + everything.max(axis=0), 0, atol=1e-9)

    def test_the_names_in_an_obj_are_kept(self):
        parts = self.load("a.obj", obj(Front_Wheel=box((2, 2, 2), (0, 0, 0)), Frame=box((9, 1, 1), (0, 3, 0))))
        self.assertEqual({part.name for part in parts}, {"front wheel", "frame"})

    def test_a_glb_is_placed_as_its_nodes_say(self):
        solid = box((2, 4, 6), (0, 0, 0))
        (part,) = self.load("a.glb", glb(*solid, scale=[1, 1, 1], rotation=[0, 0, 0.7071068, 0.7071068]))
        self.assertEqual(part.name, "left wing")
        np.testing.assert_allclose(np.ptp(part.vertices, axis=0), np.array((4, 2, 6)) * MODEL_SIZE_CM / 6, rtol=1e-4)

    def test_a_solid_that_is_inside_out_is_turned(self):
        v, t = box((2, 2, 2), (0, 0, 0))
        for way in (t, t[:, ::-1]):
            (part,) = self.load("a.stl", stl(v, way))
            a, b, c = (part.vertices[part.triangles[:, i]] for i in range(3))
            self.assertGreater((a * np.cross(b, c)).sum(), 0)

    def test_many_small_parts_go_together(self):
        many = {f"p{i}": box((1, 1, 1), (3 * i, 0, 0)) for i in range(MODEL_MOST_PARTS + 20)}
        parts = self.load("many.obj", obj(**many))
        self.assertEqual(len(parts), MODEL_MOST_PARTS)
        self.assertEqual(parts[-1].name, "small parts")

    def test_what_cannot_be_used_is_said(self):
        good = glb(*box((1, 1, 1), (0, 0, 0)))
        for name, data in (("a.stl", b""), ("a.stl", b"\xff" * 300), ("a.obj", b"v 1 2\nf 1 2 3"), ("a.obj", b""),
                           ("a.obj", b"v 1 2 3\nf 1 2 9"), ("a.glb", b"nothing"), ("a.glb", good[:-40]),
                           ("a.step", b"x"), ("a.obj", b"v 1 1 nan\nv 1 2 3\nv 2 2 2\nf 1 2 3"),
                           ("a.obj", b"v 1 2 3\nf x y z")):
            with self.assertRaises(ValueError, msg=(name, data[:20])):
                self.load(name, data)

    def test_on_the_bench_by_the_name_of_the_file(self):
        (self.folder / "My_Arm v2.stl").write_bytes(stl(*join(box((2, 2, 2), (0, 0, 0)), box((1, 1, 1), (6, 0, 0)))))
        (self.folder / "broken.stl").write_bytes(b"?")
        bench = Bench(self.folder)
        self.assertEqual(list(bench.models()), ["engine", "jet engine", "drone", "electronics bench", "my arm v2", "broken"])
        self.assertEqual(understood("Ruby, open my arm v2", (), bench.models()), ("open", "my arm v2"))
        self.assertEqual(understood("Ruby, open the my arm v2", (), bench.models()), ("open", "my arm v2"))
        self.assertEqual(bench.do("open", 0.0, {}, "my arm v2"), "The my arm v2: 2 parts")
        self.assertEqual(bench.do("run", 0.0, {}), "Nothing in this one runs")
        kept = bench.workshop
        self.assertIn("could not open", bench.do("open", 0.0, {}, "broken"))
        self.assertIs(bench.workshop, kept)
        self.assertIn("no piston 1", bench.do("what", 0.0, {}, "piston 1"))


class TheWords(unittest.TestCase):
    MODELS = ("engine", "jet engine", "drone")

    def test_what_is_understood(self):
        parts = [part.name for part in engine()]
        for said, means in (
                ("Ruby, open the jet engine.", ("open", "jet engine")), ("Show me the drone", ("open", "drone")),
                ("Switch to the engine", ("open", "engine")), ("Open the drone model", ("open", "drone")),
                ("Cut it open", ("cut", None)), ("Ruby, cut", ("cut", None)), ("Close the cut", ("close cut", None)),
                ("Start the build challenge", ("build", "easy")), ("Start a hard build", ("build", "hard")),
                ("Ruby, real order", ("ordered", None)), ("What's next?", ("hint", None)),
                ("Give me a hint", ("hint", None)), ("End the build", ("end build", None)),
                ("Open it up", ("apart", None)), ("Show me how it works", ("run", None)),
                ("open the window", None), ("build me a website", None), ("cut the budget", None), ("cut", None),
                ("the jet engine is loud", None)):
            self.assertEqual(understood(said, parts, self.MODELS), means, said)


class RubysEnd(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "commands").touch()
        self.voice = RubyVoice(self.folder)
        self.addCleanup(self.voice.close)

    def send(self, *entries):
        with (self.folder / "commands").open("a") as stream:
            for entry in entries:
                stream.write((entry.encode() if isinstance(entry, CommandRequest) else entry.name) + "\n")

    def replies(self):
        return [json.loads(line) for line in (self.folder / "replies").read_text().splitlines()]

    def test_she_learns_what_is_on_the_bench(self):
        self.voice.tell(("fan",), ("jet engine",), 2, True, lambda: ({"model": "jet engine"}, []))
        status = json.loads((self.folder / "status.json").read_text())
        self.assertEqual((status["gesture_layer"], status["vertical"], status["camera"]),
                         ("running", "workshop", "active"))
        self.assertEqual(status["workshop"], {"parts": ["fan"], "models": ["jet engine"]})

    def test_what_she_passes_on_is_done_and_answered(self):
        self.send(CommandRequest(Command.WORKSHOP_DO, 7, argument=json.dumps([["what", "fan"]])),
                  CommandRequest(Command.WORKSHOP_DO, 8, argument=json.dumps([["undo", None]])))
        self.assertEqual(self.voice.next(), (("what", "fan"),))
        self.voice.answered("Fan: it pushes air.", True)
        self.assertEqual(self.voice.next(), (("undo", None),))
        self.voice.answered("Undo", False)
        self.assertIsNone(self.voice.next())
        self.assertEqual([(reply["id"], reply["say"]) for reply in self.replies()], [(7, "Fan: it pushes air."), (8, "")])

    def test_her_own_line_is_said_unless_it_was_refused(self):
        line = {"steps": [["off", "fan"]], "say": "There it goes."}
        self.send(CommandRequest(Command.WORKSHOP_DO, 1, argument=json.dumps(line)),
                  CommandRequest(Command.WORKSHOP_DO, 2, argument=json.dumps(line)))
        self.assertEqual(self.voice.next(), (("off", "fan"),))
        self.voice.answered("Off: fan", False)
        self.voice.next()
        self.voice.answered("Let go of it first", True, True)
        self.assertEqual([reply["say"] for reply in self.replies()], ["There it goes.", "Let go of it first"])

    def test_it_closes_when_she_says_so_or_is_gone(self):
        self.send(CommandRequest(Command.WORKSHOP_OFF, 3))
        self.assertIsNone(self.voice.next())
        self.assertTrue(self.voice.closing)
        self.assertTrue(terminal_session.ends_session(Command.WORKSHOP_OFF, "workshop"))
        self.assertTrue(terminal_session.ends_session(Command.STOP, "workshop"))
        self.assertFalse(terminal_session.ends_session(Command.WORKSHOP_OFF, "medical"))

    def test_a_call_for_help_is_never_dropped(self):
        self.send(Command.HELP, CommandRequest(Command.MEDICAL, 5))
        self.assertIsNone(self.voice.next())
        help_, medical = self.replies()
        self.assertEqual(help_, EMERGENCY_REPLY)
        self.assertEqual((medical["id"], medical["outcome"]), (5, "blocked"))


if __name__ == "__main__":
    unittest.main()
