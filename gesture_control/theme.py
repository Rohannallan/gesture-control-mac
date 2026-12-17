"""The owner's theme song: which song plays, when one plays on its own, and the player.

The songs are the MP3 files the owner puts in THEMES_DIR. One is picked at random, and not the
one that played last when there is a choice. Asking Ruby for the theme always plays it. On its
own it plays only as Ruby wakes, only for the owner confirmed by face (never for someone else,
someone unknown, or a face not clear enough to name), and only when:

- the owner was last seen at least THEME_AWAY_S ago,
- fewer than THEME_DAILY_PLAYS automatic plays happened today.

"Last seen" is when a wake look confirmed the owner, and when Ruby closed after one did.
macOS's afconvert decodes the file and sounddevice plays it, so the last THEME_FADE_S fade
out. Nothing leaves the Mac. Ruby's speech stops the theme (RubyListener), with a fade short
enough that a reply, a card or an alert is never played under music.
"""

import json
import os
import random
import subprocess
import tempfile
import threading
import wave
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from gesture_control.config import (
    SOUND_SLICE, THEME_AWAY_S, THEME_DAILY_PLAYS, THEME_FADE_S, THEME_PLAY_S, THEME_STOP_FADE_S, THEME_VOLUME,
)

THEMES_DIR = Path(__file__).resolve().parent.parent / "Theme songs"  # git-ignored: the owner's own files
RECORD_PATH = Path.home() / "Library" / "Application Support" / "GestureLayer" / "theme.json"
AFCONVERT = "/usr/bin/afconvert"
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
    if person is None:  # no camera could be opened: nobody was seen, so nobody was ruled out
        return "Ruby could not look"
    if person.state != "named" or not owner or person.name.casefold() != owner.casefold():
        return "not the owner"
    if record.last_seen is not None and now.timestamp() - record.last_seen < THEME_AWAY_S:
        return "not away long enough"
    if record.day == now.date().isoformat() and record.plays >= THEME_DAILY_PLAYS:
        return "played enough today"
    return None


def decode(song, seconds=THEME_PLAY_S):
    """(samples, rate): the first `seconds` of a song as float32 frames by channels, from -1 to 1.

    Raises OSError when the file cannot be decoded.
    """
    with tempfile.TemporaryDirectory() as folder:
        pcm = Path(folder) / "theme.wav"
        try:
            subprocess.run([AFCONVERT, "-f", "WAVE", "-d", "LEI16", str(song), str(pcm)],
                           check=True, capture_output=True, timeout=20)
            with wave.open(str(pcm), "rb") as reader:
                rate, channels = reader.getframerate(), reader.getnchannels()
                data = reader.readframes(int(seconds * rate))
        except (subprocess.SubprocessError, wave.Error, EOFError) as error:
            raise OSError(f"could not decode {song.name}: {error}") from error
    return np.frombuffer(data, "<i2").astype(np.float32).reshape(-1, channels) / 32768.0, rate


def fade_out(samples, rate, seconds):
    """The samples with their last `seconds` faded to silence along a smooth (cosine) curve."""
    count = min(len(samples), int(seconds * rate))
    if count <= 0:
        return samples
    curve = (0.5 + 0.5 * np.cos(np.linspace(0.0, np.pi, count, dtype=np.float32)))[:, None]
    faded = samples.copy()
    faded[-count:] *= curve
    return faded


def _output_stream(rate, channels):
    import sounddevice

    return sounddevice.OutputStream(samplerate=rate, channels=channels, dtype="float32", blocksize=SOUND_SLICE)


class ThemePlayer:
    """One song at a time, on its own thread. `stop` is safe from any thread, at any time, and
    fades the music out over THEME_STOP_FADE_S instead of cutting it."""

    def __init__(self, decode=decode, open_stream=_output_stream):
        self._decode = decode
        self._open_stream = open_stream
        self._lock = threading.Lock()
        self._thread = None
        self._stop = None

    def play(self, song):
        self.stop()
        stop = threading.Event()
        thread = threading.Thread(target=self._run, args=(song, stop), name="ruby-theme-player", daemon=True)
        with self._lock:
            self._thread, self._stop = thread, stop
        thread.start()

    def playing(self):
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def stop(self):
        with self._lock:
            thread, stop, self._thread, self._stop = self._thread, self._stop, None, None
        if thread is not None:
            stop.set()
            thread.join(1.0)

    def _run(self, song, stop):
        try:
            from sounddevice import PortAudioError

            samples, rate = self._decode(song)
        except (ImportError, OSError) as error:
            print(f"The theme did not play: {error}", flush=True)
            return
        audio = fade_out(samples * THEME_VOLUME, rate, THEME_FADE_S)
        block = max(1, rate // 20)
        try:
            with self._open_stream(rate, audio.shape[1]) as stream:
                for start in range(0, len(audio), block):
                    if stop.is_set():
                        ending = audio[start:start + int(THEME_STOP_FADE_S * rate)]
                        stream.write(np.ascontiguousarray(fade_out(ending, rate, THEME_STOP_FADE_S)))
                        return
                    stream.write(np.ascontiguousarray(audio[start:start + block]))
        except PortAudioError as error:
            print(f"The theme did not play: {error}", flush=True)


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
        self._player.play(song)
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
        self._player.play(song)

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
