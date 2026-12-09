"""Each person's medical record on this Mac, encrypted (owner, 9 December 2026: storage option 1).

    .venv/bin/python -m gesture_control.medical_record add Rohan report.pdf --kind lab_report \\
        --date 2026-11-30 --source clinician --by "City Lab" --note "Blood count"
    .venv/bin/python -m gesture_control.medical_record note Rohan "Started metformin 500 mg" --kind medicine
    .venv/bin/python -m gesture_control.medical_record list Rohan
    .venv/bin/python -m gesture_control.medical_record open Rohan 3     # a copy to read, then delete it
    .venv/bin/python -m gesture_control.medical_record size
    .venv/bin/python -m gesture_control.medical_record delete Rohan

One encrypted disk image per person (macOS's own AES-256 sparse bundle: it grows only as files are
added), in ~/Library/Application Support/GestureLayer/records/. Its password is random and kept in the
login Keychain, so deleting the Keychain item and the image deletes the record. The image is opened
only while something is read or added, never mounted in Finder, and closed again.

Inside: `timeline.jsonl`, one entry per line, never rewritten (a correction is a new entry that names
the one it corrects), and `documents/`, the files exactly as they were given. Each entry says when it
happened (None when unknown), when it was added, what kind it is, its source (self, caregiver,
clinician, device, document) and who gave it: what the person said is kept apart from what a
clinician wrote or a device measured.

Only for someone whose face Ruby knows (face_id), like the health profile. Nothing here reads,
interprets or sends a document: reading them is a later phase, with an open model on this Mac
(docs/medical/CONTEXT.md). This file never touches the network, OpenAI, Aevron or the vault.
"""

import argparse
import hashlib
import json
import secrets
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from gesture_control.face_id import KeychainFaces, keychain_delete, keychain_read, keychain_write

FOLDER = Path.home() / "Library" / "Application Support" / "GestureLayer" / "records"
KEYCHAIN_SERVICE = "GestureLayer Records"
MAX_SIZE = "50g"  # the most an image may grow to; it takes only what is in it
TIMELINE, DOCUMENTS = "timeline.jsonl", "documents"
KINDS = ("lab_report", "imaging", "prescription", "discharge", "consultation", "medicine", "measurement",
         "incident", "note", "other")
SOURCES = ("self", "caregiver", "clinician", "device", "document")


@dataclass(frozen=True)
class Entry:
    id: int
    kind: str
    source: str
    added_at: str  # when it went into the record (local time, ISO)
    occurred_on: Optional[str] = None  # the date it happened or was written, None when unknown
    by: Optional[str] = None  # who gave or wrote it: a clinic, a lab, a device, a person
    note: str = ""
    document: Optional[str] = None  # the file's name in documents/, when there is one
    sha256: Optional[str] = None  # of that file, as it was given
    corrects: Optional[int] = None  # the entry this one corrects


def image_path(name, folder=FOLDER):
    """The person's image. The file name is a hash, so the name is not on the disk in the clear."""
    return Path(folder) / (hashlib.sha256(name.strip().lower().encode()).hexdigest()[:16] + ".sparsebundle")


class DiskImage:
    """One person's encrypted sparse bundle, opened by `hdiutil` with the password on standard input."""

    def __init__(self, name, folder=FOLDER):
        self.name, self.path = name, image_path(name, folder)

    def exists(self):
        return self.path.exists() and keychain_read(KEYCHAIN_SERVICE, self.name) is not None

    def create(self):
        password = secrets.token_hex(32)
        keychain_write(KEYCHAIN_SERVICE, self.name, password)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        _hdiutil(["create", "-size", MAX_SIZE, "-type", "SPARSEBUNDLE", "-fs", "APFS", "-encryption", "AES-256",
                  "-stdinpass", "-volname", "Medical record", str(self.path)], password)

    @contextmanager
    def opened(self):
        """The image's folder while it is open; closed again whatever happens."""
        password = keychain_read(KEYCHAIN_SERVICE, self.name)
        if password is None:
            raise OSError("no key for this record in the Keychain")
        with tempfile.TemporaryDirectory(prefix="record-") as mount:
            _hdiutil(["attach", "-stdinpass", "-nobrowse", "-noautoopen", "-mountpoint", mount, str(self.path)],
                     password)
            try:
                yield Path(mount)
            finally:
                _hdiutil(["detach", mount], None)

    def delete(self):
        shutil.rmtree(self.path, ignore_errors=True)
        keychain_delete(KEYCHAIN_SERVICE, self.name)

    def size_bytes(self):
        return sum(item.stat().st_size for item in self.path.rglob("*") if item.is_file()) if self.path.exists() else 0


def _hdiutil(arguments, password):
    result = subprocess.run(["/usr/bin/hdiutil", *arguments], input=password, capture_output=True, text=True,
                            check=False)
    if result.returncode != 0:
        raise OSError(f"hdiutil {arguments[0]} failed: {result.stderr.strip() or result.returncode}")


def entries(folder):
    """Every entry in an open record, oldest first."""
    timeline = Path(folder) / TIMELINE
    if not timeline.exists():
        return []
    return [Entry(**json.loads(line)) for line in timeline.read_text(encoding="utf-8").splitlines() if line]


def append(folder, *, kind, source, note="", occurred_on=None, by=None, document=None, corrects=None, now=None):
    """Add one entry (and its document, copied as given) to an open record. Returns the entry."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of: {', '.join(KINDS)}")
    if source not in SOURCES:
        raise ValueError(f"source must be one of: {', '.join(SOURCES)}")
    if occurred_on is not None:
        date.fromisoformat(occurred_on)  # a date, or the entry is refused
    folder = Path(folder)
    known = entries(folder)
    if corrects is not None and corrects not in {item.id for item in known}:
        raise ValueError(f"there is no entry {corrects} to correct")
    number = max((item.id for item in known), default=0) + 1
    kept = digest = None
    if document is not None:
        document = Path(document)
        (folder / DOCUMENTS).mkdir(exist_ok=True)
        kept = f"{number:05d}-{document.name}"
        shutil.copy2(document, folder / DOCUMENTS / kept)
        digest = hashlib.sha256((folder / DOCUMENTS / kept).read_bytes()).hexdigest()
    entry = Entry(number, kind, source, (now or datetime.now()).astimezone().isoformat(timespec="seconds"),
                  occurred_on, by, note, kept, digest, corrects)
    with open(folder / TIMELINE, "a", encoding="utf-8") as timeline:
        timeline.write(json.dumps(asdict(entry), ensure_ascii=False) + "\n")
    return entry


def line(entry):
    """One entry as a line to read."""
    when = entry.occurred_on or "date unknown"
    parts = [f"{entry.id:>3}  {when}  {entry.kind}", f"from {entry.source}" + (f" ({entry.by})" if entry.by else "")]
    if entry.note:
        parts.append(entry.note)
    if entry.document:
        parts.append(f"[{entry.document}]")
    if entry.corrects:
        parts.append(f"corrects {entry.corrects}")
    return " · ".join(parts)


def main(argv=None, *, faces=None, image=DiskImage):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="action", required=True)
    for action, help_text in (("add", "add a document"), ("note", "add a note with no document")):
        command = sub.add_parser(action, help=help_text)
        command.add_argument("name")
        command.add_argument("document" if action == "add" else "text")
        command.add_argument("--kind", choices=KINDS, default="other" if action == "add" else "note")
        command.add_argument("--source", choices=SOURCES, default="document" if action == "add" else "self")
        command.add_argument("--date", help="when it happened or was written, YYYY-MM-DD")
        command.add_argument("--by", help="who gave or wrote it")
        command.add_argument("--note", default="")
        command.add_argument("--corrects", type=int)
    for action in ("list", "delete"):
        sub.add_parser(action).add_argument("name")
    opening = sub.add_parser("open", help="a copy of one entry's document, to read")
    opening.add_argument("name")
    opening.add_argument("id", type=int)
    sub.add_parser("size", help="how much space each record takes")
    args = parser.parse_args(argv)

    if args.action == "size":
        images = sorted(FOLDER.glob("*.sparsebundle")) if FOLDER.exists() else []
        total = 0
        for path in images:
            size = sum(item.stat().st_size for item in path.rglob("*") if item.is_file())
            total += size
            print(f"{path.name}: {size / 1e6:.1f} MB")
        print(f"All records: {total / 1e6:.1f} MB, in {FOLDER}")
        return 0

    record = image(args.name)
    if args.action == "delete":
        if input(f"Delete {args.name}'s whole medical record? Type yes: ").strip().lower() != "yes":
            print("Kept.")
            return 1
        record.delete()
        print("Deleted.")
        return 0
    if not record.exists():
        if args.action not in ("add", "note"):
            print(f"{args.name} has no medical record yet.")
            return 1
        if args.name not in (faces or KeychainFaces()).load():
            print(f"Ruby doesn't know {args.name}'s face. Say \"Ruby, remember my face\" first: a record is kept "
                  "only for someone who has enrolled.")
            return 1
        record.create()
    with record.opened() as folder:
        if args.action in ("add", "note"):
            document = Path(args.document).expanduser() if args.action == "add" else None
            if document is not None and not document.is_file():
                print(f"No file at {document}.")
                return 1
            note = args.note if args.action == "add" else args.text
            entry = append(folder, kind=args.kind, source=args.source, note=note, occurred_on=args.date, by=args.by,
                           document=document, corrects=args.corrects)
            print("Added: " + line(entry))
        elif args.action == "list":
            items = entries(folder)
            print("\n".join(line(item) for item in items) if items else "The record is empty.")
        elif args.action == "open":
            match = next((item for item in entries(folder) if item.id == args.id and item.document), None)
            if match is None:
                print(f"Entry {args.id} has no document.")
                return 1
            copy = Path(tempfile.mkdtemp(prefix="record-copy-")) / match.document
            shutil.copy2(folder / DOCUMENTS / match.document, copy)
            subprocess.run(["/usr/bin/open", str(copy)], check=False)
            print(f"Opened a copy: {copy}\nIt is not encrypted: delete it when you are done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
