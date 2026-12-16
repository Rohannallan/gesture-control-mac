"""The engine runs as a real one does: nothing stretches, nothing collides, and it fires 1, 3, 4, 2."""

import unittest

import numpy as np
from scipy.spatial.transform import Rotation

from gesture_control.assembly import Assembly, Pose
from gesture_control.engine_model import CENTRE, CYLINDERS, engine
from gesture_control.engine_motion import CAM_BASE, CAM_LIFT, CAM_Y, CAM_Z, ROD, STROKE, THROWS, lift, stroke

PARTS = engine()
WHOLE = Pose(np.zeros(3), Rotation.identity(), 1.0)


class Running(unittest.TestCase):
    def setUp(self):
        self.it = Assembly(PARTS)

    def at(self, name, point):
        """Where a point of a part, given from the crankshaft's middle as built, is now."""
        return (self.it.matrix(WHOLE)[name] @ np.append(np.asarray(point, float) - CENTRE, 1))[:3] + CENTRE

    def every(self, step=10):
        for _ in range(0, 720, step):
            self.it.turn_crank(step)
            yield self.it.crank

    def test_the_rods_stay_joined_to_the_crank_and_the_pistons(self):
        for _ in self.every():
            for number, (x, way) in enumerate(zip(CYLINDERS, THROWS), 1):
                pin, top = (x, way * STROKE, 0), (x, way * STROKE + ROD, 0)
                rod = f"connecting rod {number}"
                np.testing.assert_allclose(self.at(rod, pin), self.at("crankshaft", pin), atol=1e-9)
                np.testing.assert_allclose(self.at(rod, top), self.at(f"piston {number}", top), atol=1e-9)
                np.testing.assert_allclose(self.at(rod, top)[[0, 2]], (x, 0), atol=1e-9)

    def test_after_two_turns_all_is_as_it_was(self):
        before = self.it.matrix(WHOLE)
        for _ in self.every(90):
            pass
        for name, placed in self.it.matrix(WHOLE).items():
            np.testing.assert_allclose(placed, before[name], atol=1e-9)

    def test_valves_are_pushed_by_their_lobes_and_never_meet_a_piston(self):
        tops = {number: STROKE * way + ROD + 1.8 for number, way in enumerate(THROWS, 1)}
        cams = {which: next(part for part in PARTS if part.name == f"{which} camshaft")
                for which in ("intake", "exhaust")}
        for angle in self.every():
            placed = self.it.matrix(WHOLE)
            for number, x in enumerate(CYLINDERS, 1):
                top = self.at(f"piston {number}", (x, tops[number], 0))[1]
                for which, side in (("intake", 1), ("exhaust", -1)):
                    opened = lift(number, which, angle)
                    valve = self.at(f"{which} valves {number}", (x, 10.0, 0))[1]
                    self.assertAlmostEqual(valve, 10.0 - opened)
                    self.assertGreater(valve, top)
                    points = cams[which].vertices
                    points = (placed[f"{which} camshaft"] @ np.c_[points, np.ones(len(points))].T).T[:, :3] + CENTRE
                    under = points[(abs(points[:, 0] - x) < 1.4) & (abs(points[:, 2] - side * CAM_Z) < 0.08)]
                    self.assertAlmostEqual(under[:, 1].min(), CAM_Y - CAM_BASE - opened, delta=0.06)

    def test_it_fires_one_three_four_two(self):
        fires = [next(n for n in (1, 2, 3, 4) if stroke(n, angle + 1)[0] == "power") for angle in (0, 180, 360, 540)]
        self.assertEqual(fires, [1, 3, 4, 2])

    def test_intake_opens_on_the_way_down_and_both_are_shut_while_it_burns(self):
        for number in (1, 2, 3, 4):
            for angle in range(0, 720, 5):
                name, share = stroke(number, angle)
                if name == "intake" and 0.3 < share < 0.7:
                    self.assertGreater(lift(number, "intake", angle), CAM_LIFT / 2)
                if name == "power" and share < 0.6:
                    self.assertLess(lift(number, "intake", angle) + lift(number, "exhaust", angle), 0.12)

    def test_a_part_taken_out_stays_where_it_is_while_the_rest_runs(self):
        self.it.moved["piston 2"] = Pose(np.array((0, 12.0, 3)), Rotation.from_euler("z", 20, degrees=True), 1.0)
        before, other = self.it.matrix(WHOLE)["piston 2"], self.it.matrix(WHOLE)["piston 3"]
        self.it.turn_crank(130)
        np.testing.assert_allclose(self.it.matrix(WHOLE)["piston 2"], before, atol=1e-9)
        self.assertGreater(abs(self.it.matrix(WHOLE)["piston 3"] - other).max(), 1)

    def test_every_part_says_what_it_is_for(self):
        for part in PARTS:
            self.assertTrue(part.about, part.name)


if __name__ == "__main__":
    unittest.main()
