"""The medical record: one encrypted image per person, an append-only timeline, sources kept apart."""

import io
import json
import tempfile
import unittest
from contextlib import contextmanager, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import mock

from gesture_control import medical_record
from gesture_control.medical_record import TIMELINE, append, entries, image_path, line, main


class FakeImage:
    """A plain folder in place of the encrypted image, for the timeline's own tests."""
    folders = {}

    def __init__(self, name):
        self.name = name

    def exists(self):
        return self.name in self.folders

    def create(self):
        self.folders[self.name] = tempfile.mkdtemp()

    @contextmanager
    def opened(self):
        yield Path(self.folders[self.name])

    def delete(self):
        self.folders.pop(self.name, None)


class Faces:
    def __init__(self, names):
        self.names = names

    def load(self):
        return {name: object() for name in self.names}


def run(*argv, faces=("Rohan",)):
    out = io.StringIO()
    with redirect_stdout(out):
        code = main(list(argv), faces=Faces(faces), image=FakeImage)
    return code, out.getvalue()


class Timeline(unittest.TestCase):
    def test_entries_keep_their_source_and_a_missing_date_stays_missing(self):
        with tempfile.TemporaryDirectory() as folder:
            said = append(folder, kind="note", source="self", note="Dizzy after lunch",
                          now=datetime(2026, 12, 9, 10, 0))
            self.assertIsNone(said.occurred_on)
            report = Path(folder) / "cbc.pdf"
            report.write_bytes(b"%PDF-1.4 sample")
            written = append(folder, kind="lab_report", source="clinician", by="City Lab", occurred_on="2026-11-30",
                             document=report)
            self.assertEqual([item.source for item in entries(folder)], ["self", "clinician"])
            self.assertEqual(written.document, "00002-cbc.pdf")
            self.assertEqual((Path(folder) / "documents" / "00002-cbc.pdf").read_bytes(), b"%PDF-1.4 sample")
            self.assertEqual(len(written.sha256), 64)

    def test_a_correction_is_a_new_entry_and_the_old_one_stays(self):
        with tempfile.TemporaryDirectory() as folder:
            append(folder, kind="medicine", source="self", note="Metformin 500 mg")
            append(folder, kind="medicine", source="self", note="Metformin 1000 mg", corrects=1)
            lines = (Path(folder) / TIMELINE).read_text().splitlines()
            self.assertEqual([json.loads(row)["note"] for row in lines], ["Metformin 500 mg", "Metformin 1000 mg"])
            with self.assertRaises(ValueError):
                append(folder, kind="note", source="self", corrects=9)

    def test_unknown_kinds_sources_and_dates_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            for bad in ({"kind": "diagnosis", "source": "self"}, {"kind": "note", "source": "ruby"},
                        {"kind": "note", "source": "self", "occurred_on": "last week"}):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    append(folder, **bad)
            self.assertEqual(entries(folder), [])

    def test_the_line_says_where_it_came_from(self):
        with tempfile.TemporaryDirectory() as folder:
            entry = append(folder, kind="lab_report", source="clinician", by="City Lab", occurred_on="2026-11-30",
                           note="Blood count")
        self.assertEqual(line(entry), "  1  2026-11-30  lab_report · from clinician (City Lab) · Blood count")


class Command(unittest.TestCase):
    def setUp(self):
        FakeImage.folders = {}

    def test_only_an_enrolled_person_gets_a_record(self):
        code, said = run("note", "Visitor", "hello", faces=("Rohan",))
        self.assertEqual(code, 1)
        self.assertIn("doesn't know Visitor's face", said)
        self.assertEqual(FakeImage.folders, {})

    def test_add_then_list(self):
        self.assertEqual(run("note", "Rohan", "Started metformin", "--kind", "medicine")[0], 0)
        code, said = run("list", "Rohan")
        self.assertEqual(code, 0)
        self.assertIn("medicine · from self · Started metformin", said)

    def test_listing_a_person_with_no_record_creates_nothing(self):
        code, said = run("list", "Rohan")
        self.assertEqual((code, FakeImage.folders), (1, {}))
        self.assertIn("no medical record yet", said)

    def test_delete_asks_first(self):
        run("note", "Rohan", "x")
        with mock.patch("builtins.input", return_value="no"):
            self.assertEqual(run("delete", "Rohan")[0], 1)
        self.assertIn("Rohan", FakeImage.folders)
        with mock.patch("builtins.input", return_value="yes"):
            self.assertEqual(run("delete", "Rohan")[0], 0)
        self.assertEqual(FakeImage.folders, {})


class Image(unittest.TestCase):
    def test_the_file_name_does_not_say_whose_it_is(self):
        path = image_path("Rohan", "/tmp/records")
        self.assertNotIn("rohan", path.name.lower())
        self.assertEqual(path, image_path(" rohan ", "/tmp/records"))

    def test_the_password_goes_on_standard_input_never_the_command_line(self):
        calls = []

        def fake_run(command, input=None, **_):
            calls.append((command, input))
            return mock.Mock(returncode=0, stderr="")

        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(medical_record.subprocess, "run", fake_run), \
                mock.patch.object(medical_record, "keychain_write"), \
                mock.patch.object(medical_record, "keychain_read", return_value="secret-pass"):
            image = medical_record.DiskImage("Rohan", folder)
            image.create()
            with image.opened():
                pass
        create, attach, detach = calls
        self.assertIn("AES-256", create[0])
        self.assertIn("-nobrowse", attach[0])
        self.assertEqual(attach[1], "secret-pass")
        self.assertIsNone(detach[1])
        self.assertFalse(any("secret-pass" in part for command, _ in calls for part in command))


if __name__ == "__main__":
    unittest.main()
