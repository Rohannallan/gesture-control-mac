"""The owner's theme song: which song plays, when one plays on its own, and the player.

The songs are the MP3 files the owner puts in THEMES_DIR. One is picked at random, and not the
one that played last when there is a choice. Asking Ruby for the theme always plays it. On its
own it plays only as Ruby wakes, only for the owner confirmed by face (never for someone else,
someone unknown, or a face not clear enough to name), and only when:

- it is outside THEME_QUIET_HOURS,
- the owner was last seen at least THEME_AWAY_S ago,
- fewer than THEME_DAILY_PLAYS automatic plays happened today.

"Last seen" is when a wake look confirmed the owner, and when Ruby closed after one did.
macOS's afplay plays the file. Nothing leaves the Mac. Ruby's speech stops the theme
(RubyListener), so a reply, a card or an alert is never played under music.
"""

import json
import os
import random
import subprocess
import tempfile
import threading
from dataclasses import asdict, dataclass
from pathlib import Path

from gesture_control.config import THEME_AWAY_S, THEME_DAILY_PLAYS, THEME_PLAY_S, THEME_QUIET_HOURS, THEME_VOLUME

THEMES_DIR = Path(__file__).resolve().parent.parent / "Theme songs"  # git-ignored: the owner's own files
RECORD_PATH = Path.home() / "Library" / "Application Support" / "GestureLayer" / "theme.json"
AFPLAY = "/usr/bin/afplay"
NO_SONGS = "I don't have a theme song yet, sir. Put MP3 files in the Theme songs folder of GestureLayer."


def songs(folder):
    """The MP3 files in `folder`, sorted. None there, or no folder, is an empty list."""
    try:
        return sorted(path for path in folder.iterdir() if path.suffix.lower() == ".mp3" and path.is_file())
    except OSError:
        return []


def pick(choices, last=None, rng=random):
    """A random song, not the one called `last` when there is another. None without songs."""
    fresh = [path for path in choices if path.name != last] or list(choices)
    return rng.choice(fresh) if fresh else None


def quiet(hour, hours=THEME_QUIET_HOURS):
    """Whether a local hour falls in the quiet hours, which may run past midnight."""
    start, end = hours
    return (hour >= start or hour < end) if start > end else start <= hour < end


@dataclass
class ThemeRecord:
    """What the conditions need between wake-ups. Kept in RECORD_PATH."""

    last_seen: float | None = None  # wall-clock seconds the owner was last confirmed at the Mac
    day: str | None = None  # the local date `plays` counts
    plays: int = 0  # automatic plays on `day`
    last_song: str | None = None

    @classmethod
    def load(cls, path):
        """The saved record. A missing or unreadable file starts a fresh one."""
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(saved, dict):
            return cls()
        last_seen, day, plays, last_song = (saved.get(key) for key in ("last_seen", "day", "plays", "last_song"))
        return cls(float(last_seen) if isinstance(last_seen, (int, float)) else None,
                   day if isinstance(day, str) else None,
                   plays if isinstance(plays, int) and plays >= 0 else 0,
                   last_song if isinstance(last_song, str) else None)

    def save(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as output:
                temporary = Path(output.name)
                json.dump(asdict(self), output, indent=2, sort_keys=True)
                output.write("\n")
            os.replace(temporary, path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


def held_back(person, owner, now, record):
    """Why the theme does not play on its own for this wake look, or None when it plays.

    `person` is the wake look's face_id.Person, or None when Ruby could not look. `now` is an
    aware local datetime.
    """
    if (person is None or person.state != "named" or not owner
            or person.name.casefold() != owner.casefold()):
        return "not the owner"
    if quiet(now.hour):
        return "quiet hours"
    if record.last_seen is not None and now.timestamp() - record.last_seen < THEME_AWAY_S:
        return "not away long enough"
    if record.day == now.date().isoformat() and record.plays >= THEME_DAILY_PLAYS:
        return "played enough today"
    return None


class ThemePlayer:
    """One song at a time, through afplay. `stop` is safe from any thread, at any time."""

    def __init__(self, start=subprocess.Popen):
        self._start = start
        self._lock = threading.Lock()
        self._process = None

    def play(self, song):
        """Raises OSError when afplay cannot start."""
        self.stop()
        process = self._start([AFPLAY, "-v", str(THEME_VOLUME), "-t", str(THEME_PLAY_S), str(song)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with self._lock:
            self._process = process

    def playing(self):
        with self._lock:
            return self._process is not None and self._process.poll() is None

    def stop(self):
        with self._lock:
            process, self._process = self._process, None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(1.0)
            except subprocess.TimeoutExpired:
                process.kill()


class Theme:
    """The theme for one Ruby: asked for, chosen at wake-up, and stopped."""

    def __init__(self, folder=THEMES_DIR, record_path=RECORD_PATH, player=None, rng=random):
        self._folder = folder
        self._record_path = record_path
        self._player = player or ThemePlayer()
        self._rng = rng
        self._lock = threading.Lock()
        self._owner_here = False  # this wake look confirmed the owner

    def request(self):
        """Play a song now, as asked. None when it plays, else what Ruby says instead."""
        with self._lock:
            record = ThemeRecord.load(self._record_path)
            song = pick(songs(self._folder), record.last_song, self._rng)
            if song is None:
                return NO_SONGS
            record.last_song = song.name
            self._save(record)
        try:
            self._player.play(song)
        except OSError as error:
            print(f"The theme did not play: {error}", flush=True)
            return "I couldn't play your theme, sir."
        print(f"Theme: {song.name}", flush=True)
        return None

    def arrival(self, person, owner, now):
        """The song to play for this wake look, or None. Notes the owner as seen either way."""
        with self._lock:
            record = ThemeRecord.load(self._record_path)
            reason = held_back(person, owner, now, record)
            song = None
            if reason is None:
                song = pick(songs(self._folder), record.last_song, self._rng)
                reason = None if song is not None else "no songs"
            if person is not None and reason != "not the owner":
                self._owner_here = True
                record.last_seen = now.timestamp()
            if song is not None:
                today = now.date().isoformat()
                record.plays = record.plays + 1 if record.day == today else 1
                record.day, record.last_song = today, song.name
            self._save(record)
        print(f"Theme on wake-up: {song.name if song else 'none (' + reason + ')'}", flush=True)
        return song

    def play(self, song):
        try:
            self._player.play(song)
        except OSError as error:
            print(f"The theme did not play: {error}", flush=True)

    def stop(self):
        self._player.stop()

    def close(self, now):
        """Stop the music, and note the owner as seen now if this wake look confirmed them."""
        self.stop()
        with self._lock:
            if not self._owner_here:
                return
            record = ThemeRecord.load(self._record_path)
            record.last_seen = now.timestamp()
            self._save(record)

    def _save(self, record):
        try:
            record.save(self._record_path)
        except OSError as error:
            print(f"The theme record was not saved: {error}", flush=True)
