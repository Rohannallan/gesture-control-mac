"""The monitoring console: served on this computer only, only the takes it was given, and drawing exactly
what the monitor view decides (SCOPE §11)."""

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from emergency import console, monitor_view
from tests.test_monitor_view import _standing


def make_take(folder):
    folder = Path(folder)
    (folder / "manifest.json").write_text(json.dumps({
        "take": "unit", "place": "home",
        "cameras": [{"label": "cam", "position": "desk", "size": [640, 480], "fps_kept": 10.0, "video": "cam.mp4"},
                    {"label": "untracked", "size": [640, 480], "video": "other.mp4"}]}))
    start = 1_000_000_000_000
    frames = [{"frame": i, "timestamp_ns": start + i * 100_000_000,
               "people": [{"track": 1, "box": [280, 90, 360, 350], "score": 0.9, "points": _standing(320)}]}
              for i in range(40)]
    (folder / "cam-frames.jsonl").write_text(json.dumps({"frame": 0, "timestamp_ns": start}) + "\n")
    (folder / "tracks-cam.jsonl").write_text("\n".join(
        json.dumps(line) for line in [{"format": "emergency-tracks/1", "camera": "cam"}] + frames))
    (folder / "cam.mp4").write_bytes(bytes(range(256)) * 10)
    return folder


class Timeline(unittest.TestCase):
    def test_it_is_what_the_monitor_view_decides(self):
        with tempfile.TemporaryDirectory() as folder:
            take = make_take(folder)
            shown = console.timeline(take, "cam", lab_help=1.0)
            decided = list(monitor_view.play(take, "cam", lab_help=1.0))
            self.assertEqual(len(shown["frames"]), len(decided))
            self.assertEqual([len(f["incidents"]) for f in shown["frames"]], [len(f["incidents"]) for f in decided])
            self.assertTrue(shown["lab"])
            self.assertIsNone(shown["floor"])
            self.assertEqual(shown["frames"][-1]["incidents"][0]["what"], "CALLED FOR HELP")

    def test_a_missing_measurement_stays_missing(self):
        with tempfile.TemporaryDirectory() as folder:
            person = console.timeline(make_take(folder), "cam")["frames"][5]["people"][0]
            self.assertIsNone(person["state"])  # no floor: no posture, never a made-up one
            self.assertIsNone(person["rise"])

    def test_only_tracked_cameras_are_listed(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(console.describe(make_take(folder))["cameras"], ["cam"])


class Server(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        console.Console.takes = [make_take(self.folder.name)]
        self.server = ThreadingHTTPServer((console.HOST, 0), console.Console)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://{console.HOST}:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.folder.cleanup()

    def get(self, path, headers=None):
        request = urllib.request.Request(self.base + path, headers=headers or {})
        try:
            with urllib.request.urlopen(request) as answer:
                return answer.status, answer.read(), dict(answer.headers)
        except urllib.error.HTTPError as error:
            return error.code, error.read(), dict(error.headers)

    def test_it_listens_on_this_computer_only(self):
        self.assertEqual(console.HOST, "127.0.0.1")
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_the_page_and_the_takes(self):
        status, body, _ = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"GESTURELAYER", body)
        status, body, _ = self.get("/api/takes")
        self.assertEqual(json.loads(body), [{"id": 0, "take": "unit", "place": "home", "cameras": ["cam"]}])

    def test_a_camera_plays_through_the_product(self):
        status, body, _ = self.get("/api/take/0/cam?help=1")
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["lab"])

    def test_the_video_is_served_in_ranges(self):
        status, body, headers = self.get("/video/0/cam", {"Range": "bytes=10-19"})
        self.assertEqual(status, 206)
        self.assertEqual(body, bytes(range(10, 20)))
        self.assertEqual(headers["Content-Range"], "bytes 10-19/2560")

    def test_nothing_but_the_given_takes_is_served(self):
        for path in ("/api/take/1/cam", "/api/take/0/untracked", "/video/0/../manifest", "/api/take/0/..%2F..",
                     "/manifest.json", "/console.py", "/video/x/cam"):
            self.assertEqual(self.get(path)[0], 404, path)


if __name__ == "__main__":
    unittest.main()
