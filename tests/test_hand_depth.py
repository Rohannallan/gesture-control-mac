"""The depth experiment's arithmetic, on a hand placed at known distances before two pinhole cameras."""

import unittest

import numpy as np

from experiments import hand_depth

# A flat palm, in metres, at the five PALM points; the other sixteen are not read.
_PALM = {0: (0.0, 0.05, 0.0), 5: (0.03, -0.04, 0.0), 9: (0.01, -0.045, 0.0), 13: (-0.01, -0.04, 0.0),
         17: (-0.03, -0.03, 0.0)}
_FOCAL = 1.0  # in picture heights
_KREO_AT, _KREO_YAW = np.array([0.5, 0.0, 0.35]), np.radians(-75)


def _hand(where, kreo, tilt=0.0):
    solid = np.zeros((21, 3))
    for index, point in _PALM.items():
        solid[index] = point
    c, s = np.cos(tilt), np.sin(tilt)
    solid = solid @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]).T
    seen = solid + where
    if kreo:
        c, s = np.cos(_KREO_YAW), np.sin(_KREO_YAW)
        turn = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
        solid, seen = solid @ turn.T, (seen - _KREO_AT) @ turn.T
    image = seen[:, :2] / seen[:, 2:] * _FOCAL
    return {"label": "Right", "image": np.column_stack((image[:, 0] * 3 / 4 + 0.5, image[:, 1] + 0.5,
                                                        np.zeros(21))).tolist(), "world": solid.tolist()}


def _take(kreo_sees=lambda step: True):
    frames, clock = [], 0.0
    for name, _, _, cm in hand_depth.steps():
        across = hand_depth.SIDES.get(name.split()[-1], 0) / 100
        for i in range(60):
            clock += 1 / 60
            x = 0.1 * np.sin(i / 8) if name == "slide" else across
            tilt = 0.7 * np.sin(i / 8) if name == "tilt" else 0.0
            where = np.array([x, 0.0, (cm or 42) / 100])
            if i % 2 == 0:
                frames.append({"camera": "mac", "step": name, "t": clock, "hands": [_hand(where, False, tilt)]})
            hands = [_hand(where, True, tilt)] if kreo_sees(name) else []
            frames.append({"camera": "kreo", "step": name, "t": clock + 0.004, "hands": hands})
    size = {"size": (640, 480)}
    return {"place": "test", "frames": frames, "cameras": {"mac": size, "kreo": size}}


class HandDepth(unittest.TestCase):
    def test_both_cameras_find_distances_they_were_not_calibrated_at(self):
        found = hand_depth.score(_take())
        for cm in hand_depth.CHECK_CM:
            for side in hand_depth.SIDES:
                self.assertAlmostEqual(found["pair", f"check {cm} {side}"][0], cm, delta=0.5)

    def test_tilting_fools_the_palms_size_and_not_the_pair(self):
        found = hand_depth.score(_take())
        self.assertGreater(found["size", "tilt"][1], 2.0)
        self.assertLess(found["pair", "tilt"][1], 1.5)
        self.assertLess(found["pair", "slide"][1], 1.5)

    def test_a_kreo_that_saw_nothing_is_reported_as_not_seen(self):
        take = _take(kreo_sees=lambda step: False)
        self.assertFalse([key for key in hand_depth.score(take) if key[0] == "pair"])
        self.assertIn("not seen", hand_depth.report(take))

    def test_a_lowered_hand_in_view_changes_nothing(self):
        take = _take()
        before = hand_depth.score(take)
        lowered = {"mac": _hand(np.array([-0.2, 0.2, 0.5]), False), "kreo": _hand(np.array([-0.2, 0.2, 0.5]), True)}
        for row in take["frames"]:
            row["hands"] = [lowered[row["camera"]], *row["hands"]]
        self.assertEqual(hand_depth.score(take), before)

    def test_the_kreo_is_not_read_across_a_gap(self):
        take = _take()
        step = "check 36 middle"
        times = [row["t"] for row in take["frames"] if row["step"] == step]
        low, high = times[0] + 0.3, times[0] + 0.7
        take["frames"] = [row for row in take["frames"]
                          if not (row["camera"] == "kreo" and low < row["t"] < high)]
        rows = hand_depth.paired(take, step)
        inside = (rows[:, 0] > low + 0.02) & (rows[:, 0] < high - 0.02)
        self.assertTrue(inside.any() and np.isnan(rows[inside, 4]).all())


if __name__ == "__main__":
    unittest.main()
