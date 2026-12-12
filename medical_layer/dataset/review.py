"""Local review of preselected, single-shot event windows. Never serve source files."""

import argparse
import json
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from .labels import digest, load_labels, require, validate


def preview(root, clip, target):
    """Bound playback to the selected window. Sample by source time, dropping audio."""
    begin = clip["begin_ms"] / 1000
    duration = (clip["end_ms"] - clip["begin_ms"]) / 1000
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-ss", str(begin),
        "-i", str(root / clip["file"]), "-t", str(duration),
        "-map", "0:v:0", "-an", "-map_metadata", "-1", "-vf",
        "fps=15:round=up,scale=960:-2", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "21", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-y", str(target)
    ], check=True)


def save_edit(path, edit):
    labels = load_labels(path)
    require(isinstance(edit, dict) and edit.get("revision") == digest(labels), "reload stale labels")
    matches = [c for c in labels["clips"] if c["id"] == edit.get("id")]
    require(len(matches) == 1, "unknown window")
    clip = matches[0]
    events = edit.get("events")
    require(isinstance(events, list), "missing events")
    fields = {"person", "kind", "onset_ms", "down_ms", "until_ms"}
    require(all(isinstance(e, dict) and set(e) == fields for e in events), "invalid event fields")
    clip.update(events=events, kind="event" if events else "normal", review=edit.get("review"))
    validate(labels)
    with TemporaryDirectory(dir=path.parent) as tmp:
        new = Path(tmp) / "labels.json"
        new.write_text(json.dumps(labels, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        new.replace(path)
    return labels


def handler(path, previews):
    writer = Lock()

    class Review(BaseHTTPRequestHandler):
        def reply(self, body, mime="application/json", status=200):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                             "media-src blob:; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def local(self):
            expected = f"127.0.0.1:{self.server.server_port}"
            origin = self.headers.get("Origin")
            return self.headers.get("Host") == expected and (
                origin == "http://" + expected or (self.command == "GET" and origin is None))

        def state(self, labels):
            self.reply(json.dumps({"revision": digest(labels), "clips": labels["clips"]}).encode())

        def do_GET(self):
            if not self.local():
                return self.send_error(403)
            if self.path == "/":
                self.reply(Path(__file__).with_name("review.html").read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/labels":
                self.state(load_labels(path))
            elif self.path in previews:
                self.reply(previews[self.path].read_bytes(), "video/mp4")
            else:
                self.send_error(404)

        def do_POST(self):
            if not self.local() or self.path != "/labels" or self.headers.get_content_type() != "application/json":
                return self.send_error(403)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                require(0 < size <= 65536, "invalid edit size")
                edit = json.loads(self.rfile.read(size))
                with writer:
                    labels = save_edit(path, edit)
                self.state(labels)
            except ValueError as exc:
                self.reply(json.dumps({"error": str(exc)}).encode(), status=400)

    return Review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labels", type=Path)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    labels = load_labels(args.labels, verify_media=True)
    with TemporaryDirectory() as tmp:
        previews = {}
        for index, clip in enumerate(labels["clips"]):
            target = Path(tmp) / f"{index}.mp4"
            preview(args.labels.resolve().parent, clip, target)
            previews[f"/preview/{index}"] = target
        with ThreadingHTTPServer(("127.0.0.1", args.port), handler(args.labels, previews)) as server:
            print(f"http://127.0.0.1:{server.server_port}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
