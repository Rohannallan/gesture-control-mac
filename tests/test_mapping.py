"""Camera-to-screen mapping, as V0 implements it."""

import types
import unittest
from unittest import mock

import numpy as np

import v0_harness as h
from v0_harness import OPEN, FINGER, FRAME_H, FRAME_W, DISPLAY_H, DISPLAY_W, config, hand, live, script

from gesture_control import mapping, output


class ActiveRegion(unittest.TestCase):
    def test_region_stops_short_of_the_bottom_and_right_of_the_frame(self):
        # Room for the rest of the hand, which hangs below and to the right of the index fingertip.
        self.assertEqual(config.ACTIVE_REGION, (0.075, 0.075, 0.87, 0.72))

    def test_region_centre_maps_to_the_middle(self):
        left, top, right, bottom = config.ACTIVE_REGION
        np.testing.assert_allclose(mapping.to_region((left + right) / 2, (top + bottom) / 2), [0.5, 0.5])

    def test_region_edges_map_to_zero_and_one(self):
        left, top, right, bottom = config.ACTIVE_REGION
        np.testing.assert_allclose(mapping.to_region(left, top), [0.0, 0.0], atol=1e-12)
        np.testing.assert_allclose(mapping.to_region(right, bottom), [1.0, 1.0], atol=1e-12)

    def test_points_outside_the_region_are_not_clamped_here(self):
        x, y = mapping.to_region(0.0, 1.0)
        self.assertLess(x, 0.0)
        self.assertGreater(y, 1.0)


class ScreenConversion(unittest.TestCase):
    def mouse(self, x0=0.0, y0=0.0, w=1000.0, h=800.0):
        bounds = types.SimpleNamespace(origin=types.SimpleNamespace(x=x0, y=y0),
                                       size=types.SimpleNamespace(width=w, height=h))
        with mock.patch.object(output.Quartz, "CGDisplayBounds", lambda display: bounds):
            display = output.QuartzMouseOutput().display
        return types.SimpleNamespace(to_screen=lambda n: mapping.to_screen(n, display))

    def test_corners_stay_one_point_inside_the_display(self):
        m = self.mouse()
        self.assertEqual(m.to_screen((0.0, 0.0)), (0.0, 0.0))
        self.assertEqual(m.to_screen((1.0, 1.0)), (999.0, 799.0))

    def test_centre(self):
        self.assertEqual(self.mouse().to_screen((0.5, 0.5)), (499.5, 399.5))

    def test_out_of_range_input_clamps_to_the_edges(self):
        m = self.mouse()
        self.assertEqual(m.to_screen((-0.3, 1.4)), (0.0, 799.0))

    def test_display_origin_is_added(self):
        self.assertEqual(self.mouse(x0=100.0, y0=50.0).to_screen((0.0, 0.0)), (100.0, 50.0))

    def test_the_whole_path_from_camera_to_screen_never_reverses_and_never_jumps(self):
        """What any future mapping must keep (docs/v2/V2_TECHNICAL_CONTRACT.md, section 14)."""
        m = self.mouse()
        for axis in (0, 1):
            across = np.linspace(-0.1, 1.1, 2401)  # the camera image and a little beyond, in fine steps
            screen = [m.to_screen(mapping.to_region(v, v))[axis] for v in across]
            steps = np.diff(screen)
            self.assertTrue((steps >= 0).all(), "moving the hand one way never moves the cursor back")
            self.assertLess(steps.max(), 1.0, "a step of 1/2000 of the image never moves the cursor a whole point")
            self.assertEqual((screen[0], screen[-1]), (0.0, (999.0, 799.0)[axis]))  # both edges are reached


class EndToEndMapping(unittest.TestCase):
    # The knuckle sits this far below the fingertip, in region units.
    tip_drop = FINGER / (FRAME_H * (config.ACTIVE_REGION[3] - config.ACTIVE_REGION[1]))

    def cursor(self, at):
        run = live(script((6, hand(at=at, **OPEN))))
        return run.cursor_at(run.offset + 5)

    def test_fingertip_at_the_region_centre_puts_the_cursor_at_screen_centre(self):
        x, y = self.cursor((0.5, 0.5 + self.tip_drop))
        self.assertAlmostEqual(x, (DISPLAY_W - 1) / 2, places=3)
        self.assertAlmostEqual(y, (DISPLAY_H - 1) / 2, places=3)

    def test_fingertip_on_the_region_edges_reaches_the_display_edges(self):
        x, y = self.cursor((0.0, 0.0 + self.tip_drop))
        self.assertAlmostEqual(x, 0.0, places=3)
        self.assertAlmostEqual(y, 0.0, places=3)
        x, y = self.cursor((1.0, 1.0 + self.tip_drop))
        self.assertAlmostEqual(x, DISPLAY_W - 1, places=3)
        self.assertAlmostEqual(y, DISPLAY_H - 1, places=3)

    def test_fingertip_outside_the_region_pins_the_cursor_to_the_edge(self):
        self.assertEqual(self.cursor((-0.05, -0.05)), (0.0, 0.0))
        self.assertEqual(self.cursor((1.2, 1.5)), (DISPLAY_W - 1, DISPLAY_H - 1))

    def test_moving_right_in_the_mirrored_image_moves_the_cursor_right(self):
        left, right = self.cursor((0.3, 0.6)), self.cursor((0.7, 0.6))
        self.assertGreater(right[0], left[0])


class MirroredCameraInput(unittest.TestCase):
    def test_frame_is_flipped_and_converted_to_rgb_before_inference(self):
        camera = np.zeros((FRAME_H, FRAME_W, 3), np.uint8)
        camera[:, 0] = (255, 0, 0)  # pure blue (BGR) down the camera's left edge
        run = h.run_v0(script((1, None)), camera_frame=camera)
        seen = run.seen_images[0]
        self.assertEqual(tuple(seen[0, FRAME_W - 1]), (0, 0, 255))  # now on the right, as RGB
        self.assertEqual(tuple(seen[0, 0]), (0, 0, 0))


if __name__ == "__main__":
    unittest.main()
