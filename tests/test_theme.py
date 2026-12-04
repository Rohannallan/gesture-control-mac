"""The owner's theme: a wake-up look that names only who it confirms, a theme that plays on its
own only for the owner and within the agreed limits, and one that always plays when asked."""

import random
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event
from unittest import mock

import numpy as np

from gesture_control import theme
from gesture_control.config import IDENTITY_CONFIRM, THEME_AWAY_S, THEME_DAILY_PLAYS, THEME_PLAY_S, THEME_VOLUME
from gesture_control.face_id import Person, identify
from gesture_control.ruby import Command, CommandInterpreter, RubyListener, SpokenReply, exit_command
from gesture_control.theme import AFPLAY, NO_SONGS, Theme, ThemePlayer, ThemeRecord, held_back, pick, quiet

ZONE = timezone(timedelta(hours=1))
MORNING = datetime(2026, 12, 5, 9, 0, tzinfo=ZONE)
ROHAN = Person("person_0", "named", "Rohan", 0.47)


def _print(seed):
    return np.random.default_rng(seed).normal(size=128).astype(np.float32)


OWNER_PRINT, OTHER_PRINT = _print(1), _print(2)


class _Player:
    def __init__(self):
        self.played, self.stops = [], 0

    def play(self, song):
        self.played.append(song.name)

    def stop(self):
        self.stops += 1


class _Folder:
    """A themes folder and a record file in a temporary directory."""

    def __init__(self, *names):
        self._dir = tempfile.TemporaryDirectory()
        root = Path(self._dir.name)
        self.songs = root / "songs"
        self.songs.mkdir()
        for name in names:
            (self.songs / name).write_bytes(b"")
        self.record = root / "theme.json"

    def theme(self, player):
        return Theme(self.songs, self.record, player, random.Random(0))

    def close(self):
        self._dir.cleanup()


class WakeLook(unittest.TestCase):
    """identify() settles the way "who do you see" does: a name only after it is confirmed."""

    @staticmethod
    def frames(*prints):
        """One frame every 0.1 s; a None print is a frame with no face (the dark first frame)."""
        return [(index * 0.1, value) for index, value in enumerate(prints)]

    @staticmethod
    def read(value):
        return (None, 0) if value is None else (value, 1)

    def test_the_owner_is_named_after_agreeing_checks_and_dark_frames_are_skipped(self):
        frames = self.frames(None, None, *[OWNER_PRINT] * IDENTITY_CONFIRM, OTHER_PRINT)
        person = identify(frames, {"Rohan": OWNER_PRINT[None]}, self.read)
        self.assertEqual((person.state, person.name), ("named", "Rohan"))

    def test_two_early_misses_while_the_exposure_settles_do_not_end_the_look(self):
        frames = self.frames(OTHER_PRINT, OTHER_PRINT, *[OWNER_PRINT] * IDENTITY_CONFIRM)
        person = identify(frames, {"Rohan": OWNER_PRINT[None]}, self.read)
        self.assertEqual((person.state, person.name), ("named", "Rohan"))

    def test_someone_not_enrolled_is_unknown_never_a_guess(self):
        person = identify(self.frames(*[OTHER_PRINT] * 4), {"Rohan": OWNER_PRINT[None]}, self.read)
        self.assertEqual((person.state, person.name), ("unknown", None))

    def test_no_face_and_too_few_checks_are_said_as_they_are(self):
        self.assertEqual(identify(self.frames(None, None), {"Rohan": OWNER_PRINT[None]}, self.read).state,
                         "no_face")
        self.assertEqual(identify(self.frames(OWNER_PRINT), {"Rohan": OWNER_PRINT[None]}, self.read).state,
                         "checking")


class Conditions(unittest.TestCase):
    def test_quiet_hours_run_past_midnight(self):
        self.assertEqual([hour for hour in range(24) if quiet(hour, (23, 7))], [0, 1, 2, 3, 4, 5, 6, 23])
        self.assertEqual([hour for hour in range(24) if quiet(hour, (13, 15))], [13, 14])

    def test_only_the_owner_confirmed_by_face(self):
        record = ThemeRecord()
        self.assertIsNone(held_back(ROHAN, "Rohan", MORNING, record))
        self.assertIsNone(held_back(ROHAN, "rohan", MORNING, record))
        for person in (None, Person("person_0", "named", "Amma", 0.5), Person("person_0", "unknown"),
                       Person("person_0", "uncertain"), Person("person_0", "checking"), Person("person_0", "no_face")):
            self.assertEqual(held_back(person, "Rohan", MORNING, record), "not the owner", person)
        self.assertEqual(held_back(ROHAN, "", MORNING, record), "not the owner")

    def test_quiet_hours_time_away_and_the_daily_limit(self):
        self.assertEqual(held_back(ROHAN, "Rohan", MORNING.replace(hour=23, minute=30), ThemeRecord()), "quiet hours")
        recent = ThemeRecord(last_seen=MORNING.timestamp() - THEME_AWAY_S + 60)
        self.assertEqual(held_back(ROHAN, "Rohan", MORNING, recent), "not away long enough")
        away = ThemeRecord(last_seen=MORNING.timestamp() - THEME_AWAY_S)
        self.assertIsNone(held_back(ROHAN, "Rohan", MORNING, away))
        full = ThemeRecord(day="2026-12-05", plays=THEME_DAILY_PLAYS)
        self.assertEqual(held_back(ROHAN, "Rohan", MORNING, full), "played enough today")
        self.assertIsNone(held_back(ROHAN, "Rohan", MORNING + timedelta(days=1), full))

    def test_a_different_song_from_last_time_when_there_is_one(self):
        songs = [Path("a.mp3"), Path("b.mp3")]
        for seed in range(10):
            self.assertEqual(pick(songs, "a.mp3", random.Random(seed)).name, "b.mp3")
        self.assertEqual(pick(songs[:1], "a.mp3").name, "a.mp3")
        self.assertIsNone(pick([], None))


class Arrival(unittest.TestCase):
    def setUp(self):
        self.folder = _Folder("one.mp3", "two.MP3", "notes.txt")
        self.player = _Player()
        self.theme = self.folder.theme(self.player)

    def tearDown(self):
        self.folder.close()

    def test_only_mp3_files_are_songs(self):
        self.assertEqual([path.name for path in theme.songs(self.folder.songs)], ["one.mp3", "two.MP3"])
        self.assertEqual(theme.songs(self.folder.songs / "missing"), [])

    def test_the_first_arrival_plays_and_a_quick_return_does_not(self):
        song = self.theme.arrival(ROHAN, "Rohan", MORNING)
        self.assertIsNotNone(song)
        record = ThemeRecord.load(self.folder.record)
        self.assertEqual((record.day, record.plays, record.last_seen, record.last_song),
                         ("2026-12-05", 1, MORNING.timestamp(), song.name))
        self.assertIsNone(self.theme.arrival(ROHAN, "Rohan", MORNING + timedelta(minutes=20)))
        self.assertEqual(ThemeRecord.load(self.folder.record).last_seen,
                         (MORNING + timedelta(minutes=20)).timestamp())  # still here: the clock restarts

    def test_the_daily_limit_counts_only_automatic_plays(self):
        later = MORNING
        for _ in range(THEME_DAILY_PLAYS):
            self.assertIsNotNone(self.theme.arrival(ROHAN, "Rohan", later))
            later += timedelta(seconds=THEME_AWAY_S)
        self.assertIsNone(self.theme.request())  # asking always plays and is not counted
        self.assertIsNone(self.theme.arrival(ROHAN, "Rohan", later))
        self.assertEqual(ThemeRecord.load(self.folder.record).plays, THEME_DAILY_PLAYS)

    def test_someone_else_plays_nothing_and_is_not_the_owner_seen(self):
        self.assertIsNone(self.theme.arrival(Person("person_0", "named", "Amma", 0.5), "Rohan", MORNING))
        self.assertIsNone(ThemeRecord.load(self.folder.record).last_seen)
        self.theme.close(MORNING + timedelta(hours=1))
        self.assertIsNone(ThemeRecord.load(self.folder.record).last_seen)

    def test_closing_after_the_owner_was_seen_notes_when_he_left(self):
        self.theme.arrival(ROHAN, "Rohan", MORNING)
        self.theme.close(MORNING + timedelta(hours=5))
        self.assertEqual(ThemeRecord.load(self.folder.record).last_seen, (MORNING + timedelta(hours=5)).timestamp())
        self.assertEqual(self.player.stops, 1)

    def test_asking_plays_at_once_and_without_songs_ruby_says_where_they_go(self):
        self.assertIsNone(self.theme.request())
        self.assertEqual(len(self.player.played), 1)
        empty = _Folder()
        try:
            self.assertEqual(empty.theme(self.player).request(), NO_SONGS)
            self.assertIsNone(empty.theme(self.player).arrival(ROHAN, "Rohan", MORNING))
        finally:
            empty.close()

    def test_an_unreadable_record_starts_fresh(self):
        self.folder.record.write_text("{not json", encoding="utf-8")
        self.assertEqual(ThemeRecord.load(self.folder.record), ThemeRecord())
        self.folder.record.write_text('{"plays": -3, "last_seen": "soon"}', encoding="utf-8")
        self.assertEqual(ThemeRecord.load(self.folder.record), ThemeRecord())


class Player(unittest.TestCase):
    def test_afplay_plays_one_song_at_a_time_for_a_limited_time(self):
        processes = []

        def start(command, **_):
            process = mock.Mock()
            process.poll.return_value = None
            processes.append((command, process))
            return process

        player = ThemePlayer(start)
        player.play(Path("a.mp3"))
        self.assertEqual(processes[0][0], [AFPLAY, "-v", str(THEME_VOLUME), "-t", str(THEME_PLAY_S), "a.mp3"])
        self.assertTrue(player.playing())
        player.play(Path("b.mp3"))
        processes[0][1].terminate.assert_called_once()
        player.stop()
        player.stop()
        processes[1][1].terminate.assert_called_once()
        self.assertFalse(player.playing())


class RubyAndTheTheme(unittest.TestCase):
    def setUp(self):
        self.player = mock.Mock()
        self.player.request.return_value = None
        self.listener = RubyListener(theme=self.player)

    def route(self, text, session=True):
        with self.listener._condition:
            self.listener._route({"text": text}, None, CommandInterpreter(session=session))

    def test_said_to_her_in_any_of_his_words_the_theme_plays(self):
        for text in ("Ruby, I'm here.", "I am here, Ruby.", "Ruby, let's get started.", "Ruby, play my theme."):
            self.player.request.reset_mock()
            self.route(text)
            self.player.request.assert_called_once_with()
        self.assertFalse(self.listener._commands)  # Ruby plays it herself; GestureLayer is not asked

    def test_not_said_to_her_it_does_not_play_even_in_a_session(self):
        self.route("I'm here")
        self.route("let's get started")
        self.player.request.assert_not_called()

    def test_stop_the_music_stops_it_and_never_stops_gesture_control(self):
        self.assertIsNone(exit_command("stop the music"))
        self.assertIsNone(exit_command("Ruby, stop the music"))
        self.route("stop the music")
        self.player.stop.assert_called_once_with()
        self.assertFalse(self.listener._commands)

    def test_without_songs_she_says_so(self):
        self.player.request.return_value = NO_SONGS
        self.route("Ruby, play my theme")
        self.assertEqual(self.listener._replies[-1].text, NO_SONGS)

    def test_the_model_routes_other_words_and_a_negation_does_not_play(self):
        self.listener._turn = 1
        with self.listener._condition:
            self.listener._respond(1, "i am back let us do this", True, {"gesture_layer": "stopped"},
                                   {"say": "Here we go, sir!", "label": "THEME"})
        self.player.request.assert_called_once_with()
        self.assertFalse(self.listener._replies)
        with self.listener._condition:
            self.listener._respond(1, "don t play my theme", True, {"gesture_layer": "stopped"},
                                   {"say": "Playing it.", "label": "THEME"})
        self.player.request.assert_called_once_with()

    def test_her_speech_and_an_interrupt_stop_the_music(self):
        self.listener._speaker = mock.Mock()
        self.listener._replies.append(SpokenReply("I need to check on you."))
        with mock.patch.object(self.listener, "_speak"):
            self.listener._play_reply().join()
        self.player.stop.assert_called_once_with()
        self.listener.interrupt()
        self.assertEqual(self.player.stop.call_count, 2)

    def test_the_wake_up_theme_waits_for_her_greeting_and_gives_way_to_more_speech(self):
        song = Path("one.mp3")
        self.listener._quiet.set()
        self.listener._theme_after_greeting(song)
        self.player.play.assert_called_once_with(song)
        self.listener._replies.append(SpokenReply("One more thing, sir."))
        self.listener._theme_after_greeting(song)
        self.player.play.assert_called_once_with(song)


class Labels(unittest.TestCase):
    def test_the_dialogue_model_can_choose_the_theme(self):
        from gesture_control.openai_ruby import LABELS, PROTOCOL
        self.assertIn("THEME", LABELS)
        self.assertIn("THEME_OFF", LABELS)
        self.assertIn("THEME plays his theme song", PROTOCOL)
        self.assertEqual(Command.THEME.value, "play my theme")


if __name__ == "__main__":
    unittest.main()
