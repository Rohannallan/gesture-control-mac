"""Your own things, taught to Ruby (owner, 6 December 2026): "Ruby, this is my remote".

The image classifier guessed from 1000 stock labels and named the owner's hair and collar ("wig",
"bow tie"), so it was removed (docs/experiments/2026-12-06-classifier-on-hands.md). Instead Ruby
keeps a few looks at each thing the owner teaches her, as the image embedder's fingerprint of a
close-up of the hand holding it, noted against the camera it came through. A close-up later is
that thing when it is like its looks (THING_MATCH) and clearly more like it than like the
owner's empty hand through the same camera (THING_MARGIN), which is taught the same way ("this
is my empty hand"): a hand fills most of a close-up, so two empty-hand close-ups are already
alike.

It knows the owner's things, not kinds of things: another remote that looks different is not
his remote. Anything else is unknown, never guessed; for that he can ask for a detailed look
(vision.py). Kept in ~/Library/Application Support/GestureLayer/things.json, fingerprints only,
never a picture.
"""

import json
import os
import tempfile
import threading
from pathlib import Path

import numpy as np

from gesture_control.config import THING_LOOKS, THING_MARGIN, THING_MATCH

THINGS_PATH = Path.home() / "Library" / "Application Support" / "GestureLayer" / "things.json"
EMPTY = "empty hand"


class Things:
    """Taught things: {name: [(camera, fingerprint)]}. Read by the close-up threads, changed by the loop."""

    def __init__(self, path=THINGS_PATH):
        self._path = Path(path)
        self._lock = threading.Lock()
        self._looks = {}
        try:
            saved = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        for name, looks in (saved if isinstance(saved, dict) else {}).items():
            self._looks[name] = [(camera, np.asarray(vector, np.float32)) for camera, vector in looks]

    def names(self):
        with self._lock:
            return sorted(name for name in self._looks if name != EMPTY)

    def has_empty(self, camera):
        with self._lock:
            return any(seen == camera for seen, _ in self._looks.get(EMPTY, ()))

    def teach(self, name, looks):
        """Add (camera, fingerprint) looks to `name` and save. OSError if the file was not written."""
        with self._lock:
            self._looks.setdefault(name, []).extend((camera, np.asarray(vector, np.float32)) for camera, vector in looks)
            self._save()

    def forget(self, name):
        """True when `name` was known."""
        with self._lock:
            known = self._looks.pop(name, None) is not None
            if known:
                self._save()
            return known

    def match(self, camera, vector):
        """(name, similarity) of the taught thing a close-up from `camera` is, or (None, best similarity).

        Only looks through the same camera count: the same hand through the other camera is a
        different picture."""
        vector = np.asarray(vector, np.float32)
        with self._lock:
            best = {}
            for name, looks in self._looks.items():
                scores = [float(look @ vector) for seen, look in looks if seen == camera]
                if scores:
                    best[name] = max(scores)
        empty = best.pop(EMPTY, None)
        if not best:
            return None, None
        name = max(best, key=best.get)
        similar = best[name]
        if similar < THING_MATCH or (empty is not None and similar - empty < THING_MARGIN):
            return None, similar
        return name, similar

    def match_one(self, name, camera, vector):
        """The similarity of a close-up to one taught thing through `camera`, or None without its looks there."""
        with self._lock:
            scores = [float(look @ vector) for seen, look in self._looks.get(name, ()) if seen == camera]
        return max(scores) if scores else None

    def looks_of(self, name):
        with self._lock:
            return list(self._looks.get(name, ()))

    def _save(self):
        data = {name: [(camera, [round(float(x), 5) for x in vector]) for camera, vector in looks]
                for name, looks in self._looks.items()}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=self._path.parent, delete=False, encoding="utf-8") as output:
            json.dump(data, output)
            temporary = output.name
        os.replace(temporary, self._path)


class Teaching:
    """Collects THING_LOOKS fingerprints of one thing from the close-ups, then is done."""

    def __init__(self, name, started):
        self.name = name
        self.started = started
        self.looks = []
        self._taken = set()

    def take(self, observation):
        """Add the hand close-ups of a new observation; True once enough are taken."""
        key = None if observation is None else (observation.camera, observation.source_timestamp_ns)
        if key is None or key in self._taken:
            return self.done
        self._taken.add(key)
        for thing in observation.things:
            if len(self.looks) < THING_LOOKS:
                self.looks.append((observation.camera, thing.vector))
        return self.done

    @property
    def done(self):
        return len(self.looks) >= THING_LOOKS


def spoken_name(name):
    return "your empty hand" if name == EMPTY else f"your {name}"
