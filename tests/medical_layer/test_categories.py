"""Check visible-only class masks and their offline metrics."""

import unittest
import numpy as np

from medical_layer.dataset.categories import compare, isolate, rasterize


class Categories(unittest.TestCase):
    def setUp(self):
        self.names = ["floor", "person", "equipment"]
        self.floor = dict(category="floor", polygon=[[0,0],[1,0],[1,2],[0,2]])
        self.person = dict(category="person", polygon=[[2,0],[3,0],[3,2],[2,2]])
        self.mask = rasterize([5,3], self.names, [self.floor, self.person])

    def test_unmarked_is_never_floor(self):
        self.assertEqual(self.mask.nbytes, 15)
        selected = isolate(self.mask, 1)
        self.assertTrue(np.all(selected[:, :2] == 255))
        self.assertFalse(np.any(selected[:, 2:]))
        self.assertEqual(self.mask[0,4], 0)
        with self.assertRaises(ValueError):
            isolate(self.mask, 0)

    def test_no_overwriting_categories(self):
        same = rasterize([5,3], self.names, [self.floor, self.person, self.floor])
        np.testing.assert_array_equal(same, self.mask)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            rasterize([5,3], self.names, [self.floor, dict(self.floor, category="person")])

    def test_invalid_polygons(self):
        for points in ([], [[0,0],[1,1],[2,2]], [[0,0],[0,2],[5,1]], [[0,0],[1,0],[0,True]]):
            with self.assertRaises(ValueError):
                rasterize([5,3], self.names, [dict(self.floor, polygon=points)])

    def test_unknown_reference_is_excluded_but_abstention_is_a_miss(self):
        out = self.mask.copy()
        out[:,4] = 2
        out[0,0] = 0
        out[1,0] = 2
        result = compare(self.mask, out, self.names)
        self.assertEqual((result["labelled"],result["unavailable"]), (12,1))
        self.assertEqual(result["classes"]["floor"]["iou"], 4/6)
        self.assertEqual(result["classes"]["person"]["iou"], 6/7)
        self.assertIsNone(result["classes"]["equipment"]["iou"])

    def test_invalid_maps(self):
        for mask in (self.mask[:-1], self.mask.astype(float), self.mask + 5):
            with self.assertRaises(ValueError):
                compare(self.mask, mask, self.names)

    def test_single_pixel_and_invalid_palette(self):
        self.assertEqual(isolate(self.mask[:1, :1], 1).item(), 255)
        self.assertEqual(isolate(self.mask[:1, :1], 2).item(), 0)
        for names in ([], ["floor", "floor"], ["unknown"], ["floor", ""]):
            with self.assertRaises(ValueError):
                compare(self.mask, self.mask, names)
