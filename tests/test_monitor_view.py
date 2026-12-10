"""The monitor view draws a small take, skeleton only, with a practice call for help, end to end."""

import json
import tempfile
import unittest
from pathlib import Path

import cv2

from emergency import monitor_view


def _standing(x):
    points = [[x, 100, 0.9]] * 5 + [[x - 20, 140, 0.9], [x + 20, 140, 0.9]] + [[x, 170, 0.9]] * 4
    points += [[x - 10, 220, 0.9], [x + 10, 220, 0.9], [x - 10, 280, 0.9], [x + 10, 280, 0.9],
               [x - 10, 340, 0.9], [x + 10, 340, 0.9]]
    return points


class Monitor(unittest.TestCase):
    def test_a_take_is_drawn_with_its_incident(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "manifest.json").write_text(json.dumps({
                "take": "unit", "place": "home",
                "cameras": [{"label": "cam", "position": "desk", "size": [640, 480], "fps_kept": 10.0,
                             "video": "cam.mp4"}]}))
            start = 1_000_000_000_000
            frames = [{"frame": i, "timestamp_ns": start + i * 100_000_000,
                       "people": [{"track": 1, "box": [280, 90, 360, 350], "score": 0.9, "points": _standing(320)}]}
                      for i in range(40)]
            (folder / "cam-frames.jsonl").write_text(json.dumps({"frame": 0, "timestamp_ns": start}) + "\n")
            (folder / "tracks-cam.jsonl").write_text("\n".join(
                json.dumps(line) for line in [{"format": "emergency-tracks/1", "camera": "cam"}] + frames))
            out = monitor_view.render(folder, "cam", skeleton_only=True, lab_help=1.0)
            video = cv2.VideoCapture(str(out))
            self.assertEqual(int(video.get(cv2.CAP_PROP_FRAME_COUNT)), 40)
            video.set(cv2.CAP_PROP_POS_FRAMES, 30)
            ok, picture = video.read()
            video.release()
            self.assertTrue(ok)
            header = picture[88:104, 330:610].reshape(-1, 3)  # the first incident card's header
            orange = (header[:, 2] > 200) & (header[:, 0] < 120)
            self.assertGreater(orange.mean(), 0.5)


if __name__ == "__main__":
    unittest.main()
