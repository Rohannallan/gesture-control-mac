"""Known geometry, no learned detector or physical accuracy assumptions."""
import unittest
from xml.etree import ElementTree

import cv2
import numpy as np

from medical_layer import config
from medical_layer.dataset.floor import FloorPlan
from medical_layer.dataset.guided import confirm, distance, observe
from medical_layer.dataset.site import GRID, VERSION
from medical_layer.dataset.surface import interior, proposal
from medical_layer.dataset.target import CODES, locate, pattern, svg


def sheet():
    # Read the actual vector rectangles. Printed captions are outside the marks.
    doc = ElementTree.fromstring(svg())
    page = np.full((594, 420, 3), 255, np.uint8)
    for r in doc.findall("{http://www.w3.org/2000/svg}rect"):
        if "x" not in r.attrib:
            continue
        x, y, w, h = [round(float(r.get(k))*2) for k in ("x", "y", "width", "height")]
        page[y:y+h, x:x+w] = 255 if r.get("fill") == "white" else 0
    return page


class Target(unittest.TestCase):
    def setUp(self):
        self.a = sheet()
        self.row = dict(camera="A", epoch=2, baseline_ns=2, time_ns=10, tick_ns=12, frame=9,
                        state="observing", tiles={})
        self.draft = observe(self.a, "A", self.row, "take")["view"]
        self.check = dict(flat=True, placement="zone", rulers_mm=[160, 180], confirmed_ns=13)
        self.ends = [[109.5, 250], [309.5, 250]]

    def test_mark_distance(self):
        for code in CODES:
            for other in CODES:
                for flip in (True, False):
                    a = pattern(other)
                    for k in range(4):
                        if code == other and not flip and k == 0:
                            continue
                        self.assertGreaterEqual(np.count_nonzero(
                            pattern(code) != np.rot90(a[:, ::-1] if flip else a, k)), 8)

    def test_all_orientations(self):
        for k in range(4):
            detection = locate(np.rot90(self.a, k).copy())
            self.assertEqual(len(detection["points"]), 7)
            self.assertIsNone(locate(np.rot90(self.a[:, ::-1], k).copy())["points"])

    def test_missing_duplicate_and_displaced(self):
        self.assertEqual(locate(np.hstack([self.a, self.a]))["reason"], "duplicate_mark")
        a = self.a.copy()
        a[150:230, 80:160] = 255
        self.assertEqual(locate(a)["missing"], [4])
        a[154:224, 102:172] = self.a[154:224, 85:155]
        self.assertEqual(observe(a, "A", self.row, "take")["reason"], "failed_geometry")

    def test_draft_and_print_scale(self):
        self.assertEqual(self.draft["review"], "draft")
        for wrong in (dict(flat=False), dict(placement=""), dict(rulers_mm=[159, 170]),
                      dict(rulers_mm=[float("nan"), 180]), dict(confirmed_ns=11)):
            with self.assertRaises(ValueError):
                confirm(self.draft, **dict(self.check, **wrong))
        with self.assertRaises(ValueError):
            distance(self.draft, self.row, self.ends, "take")
        v = confirm(self.draft, **self.check)
        self.assertFalse(v["complete"])
        self.assertAlmostEqual(distance(v, self.row, self.ends, "take")["metres"], .1, places=5)
        corrected = confirm(self.draft, **dict(self.check, rulers_mm=[159.2, 180]))
        self.assertAlmostEqual(distance(corrected, self.row, self.ends, "take")["metres"], .0995, places=5)
        self.assertEqual(self.draft["review"], "draft")

    def test_no_unbounded_scale_or_reuse(self):
        v = confirm(self.draft, **self.check)
        for key in ("frame", "epoch", "camera", "time_ns", "tick_ns", "baseline_ns", "state"):
            with self.assertRaises(ValueError):
                distance(v, dict(self.row, **{key: 100}), self.ends, "take")
        with self.assertRaises(ValueError):
            distance(v, self.row, self.ends, "elsewhere")
        with self.assertRaises(ValueError):
            distance(v, self.row, [[5, 5], [150, 150]], "take")
        report = dict(version=VERSION, take="take", grid=GRID, sizes={"A": [420, 594]},
                      clock="shared_recorder_monotonic", streams={"A": [self.row]})
        with self.assertRaises(ValueError):
            FloorPlan(report, dict(take="take", floor="test", grid=[4, 4], cell_m=.04, views=[v]))

    def test_perspective(self):
        src = np.float32([[0, 0], [419, 0], [419, 593], [0, 593]])
        dst = np.float32([[160, 60], [570, 110], [535, 545], [40, 600]])
        m = cv2.getPerspectiveTransform(src, dst)
        im = cv2.warpPerspective(self.a, m, (640, 680), borderValue=(130,)*3)
        draft = observe(im, "A", self.row, "take")["view"]
        ends = cv2.perspectiveTransform(np.float32([self.ends]), m)[0]
        v = confirm(draft, **self.check)
        self.assertAlmostEqual(distance(v, self.row, ends, "take")["metres"], .1, delta=.001)


class Surface(unittest.TestCase):
    def test_uniform_and_exclusions(self):
        a = np.full((360, 640, 3), 110, dtype=np.uint8)
        self.assertFalse(proposal(a).any())
        a[:195] = 15
        self.assertTrue(proposal(a).any())
        blocked = np.zeros(a.shape[:2], np.uint8)
        blocked[260:310, 140:260] = 255
        m = proposal(a, blocked)
        self.assertFalse(m[blocked > 0].any())
        self.assertFalse(m[:195].any())
        with self.assertRaises(ValueError):
            proposal(a, blocked[::2])

    def test_shaded_floor_and_different_colour(self):
        image = np.full((180, 320, 3), 20, np.uint8)
        image[88:] = 120
        image[88:, :, :] -= np.linspace(0, 48, 320, dtype=np.uint8)[None, :, None]
        image[112:161, 120:200] = [112, 96, 90]
        mask = proposal(image, limits=config.SURFACE_TRIAL)
        self.assertTrue(mask[130, 30] and mask[130, 290])
        self.assertFalse(mask[112:161, 120:200].any())

    def test_no_hole_filling(self):
        mask = np.full((180, 320), 255, np.uint8)
        mask[45:135, 130:190] = 0
        (x, y), _, (right, bottom), _ = interior(mask)
        self.assertTrue(mask[y:bottom+1, x:right+1].all())
        self.assertIsNone(interior(np.zeros_like(mask)))


class SurveyDistances(unittest.TestCase):
    def setUp(self):
        views, streams = [], {}
        for name, start in (("A", 0), ("B", 4)):
            def point(x, y):
                return [x+start, y, 60 + 100*x, 40 + 80*y]
            views.append(dict(camera=name, size=[640, 360], epoch=1, baseline_ns=0, review="confirmed",
                              fit=[point(0, 0), point(5, 0), point(5, 3), point(0, 3)],
                              check=[point(1, 1), point(4, 1), point(2, 2)]))
            streams[name] = [dict(camera=name, epoch=1, baseline_ns=0, time_ns=20, frame=1,
                                  state="observing", tiles=dict(recheck=[], returning=[], uncovered=[]))]
        self.report = dict(version=VERSION, take="take", grid=GRID, sizes={k: [640, 360] for k in streams},
                           clock="shared_recorder_monotonic", streams=streams)
        self.plan = dict(take="take", floor="test", grid=[18, 6], cell_m=.5, views=views)
        self.points = [("A", 160, 120), ("B", 260, 120)]

    def test_common_floor(self):
        floor = FloorPlan(self.report, self.plan)
        measured = floor.measure(20, self.points)
        self.assertAlmostEqual(measured["metres"], 5)
        self.assertEqual([p["camera"] for p in measured["endpoints"]], ["A", "B"])
        with self.assertRaises(ValueError):
            floor.measure(20, [self.points[0], ("B", 18, 150)])
        with self.assertRaises(ValueError):
            floor.measure(19, self.points)

    def test_withhold_changed_or_unavailable_point(self):
        row = self.report["streams"]["B"][0]
        for k in ("recheck", "returning", "uncovered"):
            row["tiles"][k] = [19]
            with self.assertRaises(ValueError):
                FloorPlan(self.report, self.plan).measure(20, self.points)
            row["tiles"][k] = []
        row["state"] = "aligned"
        with self.assertRaises(ValueError):
            FloorPlan(self.report, self.plan).measure(20, self.points)
