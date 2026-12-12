"""Exercise the same local HTTP handler without opening a listening socket."""

import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from medical_layer.dataset.labels import digest
from medical_layer.dataset.review import handler


class Request:
    def __init__(self, request):
        self.request = request
        self.response = bytearray()

    def makefile(self, *args):
        return io.BytesIO(self.request)

    def sendall(self, data):
        self.response.extend(data)


class Review(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "labels.json"
        self.labels = dict(format="windows-v1", clips=[
            dict(id="one", camera="a", group="a", file="a.mov", source="test", terms="test",
                 sha256="b"*64, place="home", lighting="day", view="high", review="draft",
                 split="development", kind="normal", events=[], duration_ms=2000, begin_ms=0, end_ms=2000)])
        self.path.write_text(json.dumps(self.labels))
        self.edit = dict(revision=digest(self.labels), id="one", review="confirmed", events=[])
        self.handler = handler(self.path, {})
        self.handler.log_message = lambda *args: None

    def request(self, route="/labels", edit=None, host="127.0.0.1:8765", origin="http://127.0.0.1:8765"):
        method = "GET" if edit is None else "POST"
        body = b"" if edit is None else json.dumps(edit).encode()
        header = (f"{method} {route} HTTP/1.0\r\nHost: {host}\r\nOrigin: {origin}\r\n"
                  f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n")
        request = Request(header.encode() + body)
        self.handler(request, ("127.0.0.1", 12345), SimpleNamespace(server_port=8765))
        return bytes(request.response)

    def test_only_local_origin_and_no_file_browser(self):
        self.assertIn(b"403 Forbidden", self.request(host="other"))
        self.assertIn(b"403 Forbidden", self.request(edit=self.edit, origin="https://other"))
        self.assertIn(b"404 Not Found", self.request("/../labels.json"))
        self.assertIn(b"Event review", self.request("/"))
        self.assertEqual(json.loads(self.path.read_text()), self.labels)

    def test_confirmation_requires_current_revision(self):
        self.assertIn(digest(self.labels).encode(), self.request())
        self.assertIn(b"200 OK", self.request(edit=self.edit))
        self.assertIn(b"400 Bad Request", self.request(edit=self.edit))
        self.assertEqual(json.loads(self.path.read_text())["clips"][0]["review"], "confirmed")
