"""A known 6 x 4 metre test floor. Coordinate origin is the upper left."""
from collections import Counter
from copy import deepcopy
import unittest

from medical_layer import config
from medical_layer.dataset.floor import FloorPlan
from medical_layer.dataset.site import GRID, VERSION


def view(name, x0, epoch=1, start=0):
    def point(u, v):
        # Two different perspective projections of rectangular floor patches.
        x, y = x0 + 3.5*u, 3.5*v
        if name == "B":
            u, v = 1-u, 1-v
        d = 1 + 0.2*v
        return [x, y, (60+500*u+45*v)/d, (25+360*v)/d]

    return dict(camera=name, size=[640, 360], epoch=epoch, baseline_ns=start,
                review="confirmed", complete=True,
                fit=[point(0, 0), point(0, 1), point(1, 1), point(1, 0)],
                check=[point(.2, .2), point(.8, .2), point(.5, .8)])


def sample(name, t=10, state="observing", epoch=1, start=0):
    return dict(camera=name, time_ns=t, epoch=epoch, baseline_ns=start, state=state,
                tiles=dict(recheck=[], uncovered=[], returning=[]), frame=t)


def setup():
    plan = dict(take="controlled", floor="room", grid=[12, 8], cell_m=.5,
                views=[view("A", 0), view("B", 2.5)])
    replay = dict(take="controlled", grid=GRID, version=VERSION, clock="shared_recorder_monotonic",
                  streams={c: [sample(c)] for c in "AB"}, sizes={c: [640, 360] for c in "AB"})
    return replay, plan


class FloorChecks(unittest.TestCase):
    def setUp(self):
        self.replay, self.plan = setup()

    def read(self, t=10):
        return FloorPlan(self.replay, self.plan).snapshot(t)

    def test_known_coverage(self):
        row = self.read()
        self.assertEqual(Counter(row["states"]), dict(overlap=14, single=70, blind=12))
        self.assertEqual(row["states"][5], "overlap")
        self.assertEqual(row["states"][-12:], ["blind"]*12)

    def test_missing_calibration_is_unknown(self):
        self.plan["views"] = []
        self.assertEqual(self.read()["states"], ["unknown"]*96)

    def test_coverage_with_partial_survey(self):
        del self.plan["views"][1]["complete"]
        self.assertEqual(Counter(self.read()["states"])["unknown"], 12)

    def test_view_move_and_recalibration(self):
        self.replay["streams"]["B"].extend([sample("B", 20, "aligned"), sample("B", 30, epoch=2, start=25)])
        for t in [20, 30]:
            self.assertEqual(Counter(self.read(t)["states"]), dict(single=49, unknown=47))
        self.plan["views"].append(view("B", 2.5, 2, 25))
        self.assertEqual(self.read(30)["states"][5], "overlap")

    def test_no_future_or_stale_projection(self):
        self.replay["streams"]["A"][0]["tick_ns"] = 40
        self.assertEqual(self.read()["states"][0], "unknown")
        self.assertEqual(self.read(40)["states"][0], "single")
        self.assertEqual(set(self.read(11+config.MAX_GAP_US*1000)["states"]), {"unknown"})

    def test_recheck_and_disjoint_history(self):
        for key in ("recheck", "returning", "uncovered"):
            r, p = setup()
            later = sample("A", 20)
            later["tiles"][key] = list(range(48))
            r["streams"]["A"].append(later)
            floor = FloorPlan(r, p)
            self.assertEqual(Counter(floor.snapshot(20)["states"]), dict(recheck=35, single=49, blind=12))
            earlier = floor.snapshot(10)
            earlier["sources"]["B"]["stable"].clear()
            self.assertEqual(len(floor.snapshot(10)["sources"]["B"]["stable"]), 49)

    def test_reject_mismatched_inputs(self):
        for field, value in [("review", "draft"), ("size", [320, 180]), ("camera", "other")]:
            r, p = setup()
            p["views"][0][field] = value
            with self.assertRaises(ValueError):
                FloorPlan(r, p)
        self.plan["take"] = "different"
        with self.assertRaises(ValueError):
            self.read()

    def test_check_points_are_separate_and_must_predict(self):
        v = self.plan["views"][0]
        for check in (v["fit"], v["check"][:2], [[1,1,100,100], [2,2,200,200], [3,3,300,300]]):
            p = deepcopy(self.plan)
            p["views"][0]["check"] = check
            with self.assertRaises(ValueError):
                FloorPlan(self.replay, p)
        v["check"][0][2] += 18
        with self.assertRaises(ValueError):
            self.read()

    def test_four_cameras_trace_to_source_tiles(self):
        for camera in ("C", "D"):
            self.replay["streams"][camera] = [sample(camera)]
            self.replay["sizes"][camera] = [640, 360]
            self.plan["views"].append(view(camera, 0))
        row = self.read()
        self.assertEqual(row["stable"][5], 4)
        for source in row["sources"].values():
            self.assertEqual(len(source["footprint"]), len(source["tiles"]))
            self.assertIn(source["tiles"][source["footprint"].index(5)], range(48))

    def test_small_image_cluster_cannot_define_a_room(self):
        for key in ("fit", "check"):
            for point in self.plan["views"][0][key]:
                point[2] *= .02
                point[3] *= .02
        with self.assertRaises(ValueError):
            self.read()

    def test_wrong_baseline_even_with_matching_epoch(self):
        self.plan["views"][0]["baseline_ns"] = 1
        self.assertEqual(self.read()["states"][0], "unknown")
