"""Review points must remain distinct at the surface map resolution."""

import unittest

from medical_layer.dataset.surface import SIZE
from medical_layer.dataset.surface_marks import identity, validate


class SurfaceGrid(unittest.TestCase):
    def check_marks(self, wall, furniture, scale=4):
        size = [v*scale for v in SIZE]
        hint = dict(camera="test", pixel=[11, 9])
        response = dict(review=identity(hint, size), marks=dict(wall=wall, furniture=furniture))
        return validate(hint, size, response)

    def test_distinct_source_pixels_on_the_floor_cell(self):
        for points in (([8, 8], "unclear"), ("not_visible", [10, 11])):
            with self.subTest(points=points), self.assertRaisesRegex(ValueError, "grid cell"):
                self.check_marks(*points)

    def test_wall_and_furniture_cannot_share_a_cell(self):
        with self.assertRaisesRegex(ValueError, "grid cell"):
            self.check_marks([40, 40], [43, 43])

    def test_adjacent_cells_preserve_source_pixels(self):
        self.assertEqual(self.check_marks([12, 9], [12, 12]),
                         [("wall", [12, 9]), ("furniture", [12, 12])])
        self.assertEqual(self.check_marks([12, 9], [12, 10], scale=1),
                         [("wall", [12, 9]), ("furniture", [12, 10])])
