"""The monitoring console (SCOPE §11): a web page served by the product on this computer only.

    .venv/bin/python -m emergency.console datasets/2026-12-09-living-down-01 datasets/public/takes/incident-gym-floor

then open http://127.0.0.1:8765. It listens on 127.0.0.1 alone: no other machine can reach it (SCOPE §11.1).

It plays a take's cameras through the product, exactly as monitor_view.play decides (tracks, floor, zones,
down.py, incidents.py, alerts.py on a lab channel), and the browser draws it over the take's own video:
people with detail that thins as the crowd grows, a card for whoever is clicked, the open incidents,
and in an emergency a zoom to the person with the incident's timeline and ladder. Nothing is stored;
a person is UNKNOWN unless enrolled, and the product has no enrolment yet, so everyone is. Only the takes
named on the command line are served, by number: no path from the browser is ever opened.
`?help=S` on a camera plays a LAB PRACTICE call for help at S seconds, marked as practice on screen.
"""

import argparse
import json
import re
from functools import lru_cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from emergency import monitor_view

HOST = "127.0.0.1"
PORT = 8765
WEB = Path(__file__).parent / "console_web"
PAGES = {"/": ("index.html", "text/html"), "/console.css": ("console.css", "text/css"),
         "/console.js": ("console.js", "text/javascript")}
_CHUNK = 1 << 20


def _round(value):
    if isinstance(value, float):
        return round(value, 2)
    if isinstance(value, (list, tuple)):
        return [_round(item) for item in value]
    if isinstance(value, dict):
        return {key: _round(item) for key, item in value.items()}
    return value


def describe(folder):
    """{take, place, cameras: [label]} for a take with at least one tracked camera."""
    manifest = json.loads((Path(folder) / "manifest.json").read_text(encoding="utf-8"))
    cameras = [camera["label"] for camera in manifest["cameras"]
               if (Path(folder) / f"tracks-{camera['label']}.jsonl").exists()]
    return {"take": manifest.get("take", Path(folder).name), "place": manifest.get("place") or "unknown",
            "cameras": cameras}


def timeline(folder, label, lab_help=None):
    """Everything the page draws for one camera: the camera, floor lines, zones, and each tracked frame."""
    manifest, camera, floor, zones, _, site = monitor_view.setup(folder, label)
    size = camera["size"]
    return _round({
        "take": manifest.get("take", Path(folder).name), "place": manifest.get("place") or "unknown",
        "room": site.room(label), "camera": label, "size": size, "fps": camera.get("fps_kept") or 30,
        "lab": lab_help is not None,
        "floor": None if floor is None else {
            "note": f"FLOOR FITTED · CAMERA {floor.camera_height:.2f} HEAD HEIGHTS UP",
            "lines": [[list(map(float, a)), list(map(float, b))] for a, b in monitor_view.grid_lines(floor, size[1])]},
        "zones": [{"kind": zone["kind"], "polygon": zone["polygon"], "confirmed": zone["confirmed"]} for zone in zones],
        "frames": list(monitor_view.play(folder, label, lab_help=lab_help)),
    })


class Console(BaseHTTPRequestHandler):
    takes = []  # folders, served by their number

    def log_message(self, *args):
        pass

    def _send(self, status, body, kind, extra=()):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in extra:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _take(self, number, label):
        if not number.isdigit() or int(number) >= len(self.takes):
            return None
        folder = self.takes[int(number)]
        return folder if label in describe(folder)["cameras"] else None

    def do_GET(self):
        url = urlparse(self.path)
        if url.path in PAGES:
            name, kind = PAGES[url.path]
            return self._send(HTTPStatus.OK, (WEB / name).read_bytes(), f"{kind}; charset=utf-8")
        if url.path == "/api/takes":
            listed = [{"id": i, **describe(folder)} for i, folder in enumerate(self.takes)]
            return self._send(HTTPStatus.OK, json.dumps(listed).encode(), "application/json")
        found = re.fullmatch(r"/api/take/(\w+)/([\w-]+)", url.path)
        if found and (folder := self._take(*found.groups())):
            asked = parse_qs(url.query).get("help", [None])[0]
            lab_help = float(asked) if asked and re.fullmatch(r"\d+(\.\d+)?", asked) else None
            return self._send(HTTPStatus.OK, _timeline(str(folder), found.group(2), lab_help), "application/json")
        found = re.fullmatch(r"/video/(\w+)/([\w-]+)", url.path)
        if found and (folder := self._take(*found.groups())):
            return self._video(folder, found.group(2))
        self._send(HTTPStatus.NOT_FOUND, b"not found", "text/plain")

    def _video(self, folder, label):
        """The take's own video, in ranges, as a browser asks to seek."""
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        path = folder / next(camera["video"] for camera in manifest["cameras"] if camera["label"] == label)
        size = path.stat().st_size
        asked = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        start, end = 0, size - 1
        if asked:
            start = int(asked.group(1)) if asked.group(1) else max(0, size - int(asked.group(2) or 0))
            end = min(int(asked.group(2)), size - 1) if asked.group(1) and asked.group(2) else end
        end = min(end, start + _CHUNK - 1)
        with path.open("rb") as video:
            video.seek(start)
            body = video.read(end - start + 1)
        self._send(HTTPStatus.PARTIAL_CONTENT if asked else HTTPStatus.OK, body, "video/mp4",
                   [("Accept-Ranges", "bytes")] + ([("Content-Range", f"bytes {start}-{end}/{size}")] if asked else []))


@lru_cache(maxsize=8)
def _timeline(folder, label, lab_help):
    return json.dumps(timeline(folder, label, lab_help), separators=(",", ":")).encode()


def serve(folders, port=PORT):
    Console.takes = [Path(folder) for folder in folders]
    server = ThreadingHTTPServer((HOST, port), Console)
    print(f"console on http://{HOST}:{port} (this computer only); {len(folders)} takes")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("takes", nargs="+", type=Path, help="take folders with tracks-CAMERA.jsonl")
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args(argv)
    serve(args.takes, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
