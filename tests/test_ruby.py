"""Ruby command intent and its connection to the camera and gesture modes."""

import json
import os
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest import mock

import numpy as np

from gesture_control import app, desktop_transform, edits, recording, terminal_session
from gesture_control.kokoro_voice import DEFAULT_VOICE, KokoroSpeaker
from datetime import datetime

from gesture_control.ruby import Command, CommandInterpreter, PhraseLesson, RubyListener, greeting
from test_dual_pinch import _EditsOutput
from v0_harness import CLICK, OPEN, hand, run_v0, script
from gesture_control.terminal_session import SessionCommands


class SpokenIntent(unittest.TestCase):
    def test_reply_parses_a_sentence_and_a_label(self):
        from experiments.ruby_qwen_serve import parse_reply
        from gesture_control.ruby import describe_status
        self.assertEqual(parse_reply("SAY: Mouse control is on, sir.\nDO: MOUSE_ON"),
                         ("Mouse control is on, sir.", "MOUSE_ON"))
        self.assertEqual(parse_reply("NONE"), ("", "NONE"))
        self.assertIn("not running", describe_status({"gesture_layer": "stopped"}))
        self.assertIn("1 hand", describe_status({
            "gesture_layer": "running", "camera": "active", "hands_detected": 1,
            "interaction_mode": "single_hand", "mouse_control": "on",
        }))

    def test_greeting_follows_the_clock_and_sometimes_welcomes_her_back(self):
        self.assertEqual(greeting(datetime(2026, 12, 1, 9, 0)), "Good morning, sir.")
        self.assertEqual(greeting(datetime(2026, 12, 1, 9, 1)), "Welcome back, how are you doing?")
        self.assertEqual(greeting(datetime(2026, 12, 1, 15, 0)), "Good afternoon, sir.")
        self.assertEqual(greeting(datetime(2026, 12, 1, 19, 2)), "Welcome back, sir.")
        self.assertEqual(greeting(datetime(2026, 12, 1, 19, 0)), "Good evening, sir.")
        self.assertEqual(greeting(datetime(2026, 12, 1, 23, 0)), "I'm here, sir.")


    def test_user_wordings_and_equivalents(self):
        parser = CommandInterpreter()
        for text, expected in (
            ("Ruby, start gesture control", Command.START),
            ("Ruby, activate gesture control", Command.START),
            ("Ruby, activate the gesture control", Command.START),
            ("Ruby, start the gesture control", Command.START),
            ("Ruby, Kill gesture control", Command.STOP),
            ("Ruby, kill off the gesture control", Command.STOP),
            ("Ruby, deactivate gesture control", Command.STOP),
            ("Ruby, give me the analysis", Command.REPORT),
            ("Ruby, turn on the drag", Command.DRAG_ON),
            ("Ruby, start drag", Command.DRAG_ON),
            ("Turn the drag off, Ruby", Command.DRAG_OFF),
            ("Ruby, turn on clicking", Command.CLICK_ON),
            ("Ruby, turn off click", Command.CLICK_OFF),
            ("Ruby, turn on mouse control", Command.MOUSE_ON),
            ("Ruby, turn on the mouse control", Command.MOUSE_ON),
            ("Turn off the mouse control, Ruby", Command.MOUSE_OFF),
            ("Mouse control off, Ruby", Command.MOUSE_OFF),
            ("Ruby, bye bye", Command.SLEEP),
            ("Bye-bye, Ruby", Command.SLEEP),
            ("Ruby, what did I do in my last session?", Command.REPORT),
            ("Ruby, tell me what happened", Command.REPORT),
            ("Ruby, activate two-hand mode", Command.TWO_HAND_ON),
            ("Ruby, give me access to both hands", Command.TWO_HAND_ON),
            ("Ruby please turn on both hands", Command.TWO_HAND_ON),
            ("Ruby, deactivate two-hand mode", Command.TWO_HAND_OFF),
            ("Ruby, cut off two hands access", Command.TWO_HAND_OFF),
            ("Ruby disable 2-hand mode please", Command.TWO_HAND_OFF),
        ):
            with self.subTest(text=text):
                self.assertIs(parser.accept({"text": text}, 10), expected)

    def test_paraphrases_with_ruby_at_either_end(self):
        parser = CommandInterpreter()
        for text, expected in (
            ("Could you open GestureLayer, Ruby?", Command.START),
            ("Hey Ruby, would you launch gesture control for me?", Command.START),
            ("Shut down gesture control, Ruby.", Command.STOP),
            ("Ruby, could you please turn the gesture control off?", Command.STOP),
            ("Turn both hands on, Ruby.", Command.TWO_HAND_ON),
            ("Ruby, can you enable the two-hand mode for me?", Command.TWO_HAND_ON),
            ("Ruby, go back to single-hand mode.", Command.TWO_HAND_OFF),
            ("Turn both hands off, Ruby.", Command.TWO_HAND_OFF),
            ("How did my last session go, Ruby?", Command.REPORT),
            ("Ruby, could you give me a recap of my last session?", Command.REPORT),
        ):
            with self.subTest(text=text):
                self.assertIs(parser.accept({"text": text}, 10), expected)

    def test_low_confidence_courtesy_words_do_not_mask_a_clear_command(self):
        parser = CommandInterpreter()
        result = {"text": "could you open gesture layer ruby",
                  "result": [{"word": "could", "conf": 0.4}, {"word": "ruby", "conf": 0.95}]}
        self.assertIs(parser.accept(result, 10), Command.START)
        result["result"].append({"word": "open", "conf": 0.4})
        self.assertIsNone(parser.accept(result, 10))

    def test_a_trailing_wake_word_still_requires_a_clear_positive_request(self):
        parser = CommandInterpreter()
        for text in ("could you turn both hands on", "do not turn both hands on, Ruby",
                     "tell me about Ruby and gesture control", "I think Ruby can start gesture control"):
            with self.subTest(text=text):
                self.assertIsNone(parser.accept({"text": text}, 10))
        self.assertIsNone(parser.accept({
            "text": "turn both hands on ruby",
            "result": [{"word": "ruby", "conf": 0.49}],
        }, 10))

    def test_requires_wake_and_rejects_unrecognized_negated_or_weak_speech(self):
        for text in ("Activate two-hand mode", "Ruby, don't activate two-hand mode",
                     "Ruby, [unk] activate two-hand mode", "Was Ruby asked to activate two-hand mode?"):
            with self.subTest(text=text):
                self.assertIsNone(CommandInterpreter().accept({"text": text}, 10))
        self.assertIsNone(CommandInterpreter().accept(
            {"text": "ruby activate both hands", "result": [{"word": "ruby", "conf": 0.4}]}, 10))

    def test_start_requires_a_confident_recognition_of_gesture_control(self):
        parser = CommandInterpreter()
        self.assertIsNone(parser.accept({
            "text": "ruby start gesture control", "result": [{"word": "control", "conf": 0.5}],
        }, 10))
        self.assertIsNone(parser.accept({"text": "ruby start video editor"}, 10))

    def test_full_stop_allows_a_majority_vote_on_deactivate_only(self):
        parser = CommandInterpreter()
        text = "ruby deactivate gesture control"
        self.assertIs(parser.accept({"text": text, "result": [{"word": "deactivate", "conf": 0.502}]}, 10),
                      Command.STOP)
        split = {"text": "ruby the activate gesture control",
                 "result": [{"word": "the", "conf": 0.5}, {"word": "activate", "conf": 0.5}]}
        self.assertIs(parser.accept(split, 10), Command.STOP)
        split["text"] = "the activate gesture control"
        self.assertIsNone(parser.accept(split, 10))
        split["text"] = "ruby the activate two hand mode"
        self.assertIs(parser.accept(split, 10), Command.TWO_HAND_OFF)
        for word, confidence in (("deactivate", 0.49), ("ruby", 0.59), ("control", 0.59)):
            self.assertIsNone(parser.accept({"text": text, "result": [{"word": word, "conf": confidence}]}, 10))

    def test_separate_wake_word_only_arms_one_followup_for_three_seconds(self):
        parser = CommandInterpreter()
        self.assertIsNone(parser.accept({"text": "ruby"}, 10))
        self.assertIs(parser.accept({"text": "give me access to both hands"}, 11), Command.TWO_HAND_ON)
        self.assertIsNone(parser.accept({"text": "cut off two hands access"}, 11.1))
        self.assertIsNone(parser.accept({"text": "ruby"}, 12))
        self.assertIsNone(parser.accept({"text": "cut off two hands access"}, 16))


class RubyLearning(unittest.TestCase):
    @staticmethod
    def _result(text, confidence=0.95):
        return {"text": text, "result": [{"word": word, "conf": confidence} for word in text.split()]}

    def test_unknown_addressed_phrase_learns_only_on_confirmation_and_survives_restart(self):
        listener = RubyListener()
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(listener, "speak") as speak:
            path = Path(folder) / "learned.json"
            lesson = PhraseLesson(path)
            miss = self._result("fire up hand tracking ruby")
            self.assertIsNone(listener._lesson_request(miss, 1, lesson))
            speak.assert_called_once()
            self.assertIn("fire up hand tracking", speak.call_args.args[0])
            self.assertFalse(path.exists())

            teach = self._result("ruby teach start gesture control")
            self.assertIsNone(listener._lesson_request(teach, 2, lesson))
            self.assertEqual(json.loads(path.read_text()), {"fire up hand tracking": "START"})
            lesson = PhraseLesson(path)
            self.assertIs(listener._lesson_request(miss, 3, lesson), Command.START)

    def test_cancellation_expiration_and_negation_prevent_learning(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "learned.json"
            lesson = PhraseLesson(path)
            self.assertIsNone(lesson.accept("do not fire up hand tracking", 1))
            self.assertIn("phrase first", lesson.accept("teach start gesture control", 2))
            lesson.accept("fire up hand tracking", 3)
            lesson.accept("cancel lesson", 4)
            self.assertIn("phrase first", lesson.accept("teach start gesture control", 5))
            lesson.accept("fire up hand tracking", 10)
            self.assertIn("phrase first", lesson.accept("teach start gesture control", 55))
            self.assertFalse(path.exists())

    def test_transcription_requires_clear_address(self):
        listener = RubyListener()
        lesson = mock.Mock(aliases={})
        for result in (self._result("fire up hand tracking"), self._result("ruby fire up hand tracking", 0.4)):
            self.assertIsNone(listener._lesson_request(result, 1, lesson))
        lesson.accept.assert_not_called()

    def test_open_transcription_waits_for_its_own_endpoint(self):
        listener = RubyListener()
        decoder = mock.Mock()
        decoder.AcceptWaveform.side_effect = [True]
        decoder.Result.return_value = json.dumps(self._result("ruby [unk]"))
        transcription = mock.Mock()
        transcription.AcceptWaveform.side_effect = [False, False, True]
        transcription.Result.return_value = json.dumps(self._result("ruby fire up hand tracking"))
        lesson = mock.Mock(aliases={})
        lesson.pending.return_value = None

        def note(phrase, now):
            listener._stop.set()
            return None

        lesson.note.side_effect = note
        stream = mock.Mock()
        stream.read.side_effect = [(b"ruby", False), (b"fire up", False), (b"hand tracking", False)]
        listener._decode(stream, 48000, decoder, transcription=transcription, lesson=lesson)
        lesson.note.assert_called_once_with("fire up hand tracking", mock.ANY)
        self.assertEqual(transcription.AcceptWaveform.call_count, 3)

    def test_awake_ruby_accepts_a_command_without_her_name(self):
        parser = CommandInterpreter(session=True)
        self.assertIsNone(parser.accept(self._result("turn on the mouse control"), 1))
        self.assertIsNone(parser.accept(self._result("ruby"), 1))
        self.assertIs(parser.accept(self._result("turn on the mouse control"), 2), Command.MOUSE_ON)
        self.assertIsNone(parser.accept(self._result("turn on the mouse control"), 20))

    def test_conversation_is_not_stored_as_a_command(self):
        listener = RubyListener()
        listener._qwen = mock.Mock()
        parser = CommandInterpreter(session=True)
        lesson = mock.Mock(aliases={})
        lesson.pending.return_value = None
        overheard = self._result("i will turn the mouse on later")
        self.assertIsNone(listener._command_from_transcript(overheard, 1, lesson, parser))
        listener._qwen.classify.assert_not_called()
        lesson.note.assert_not_called()

    def test_an_unknown_sentence_is_saved_when_the_next_line_names_the_action(self):
        listener = RubyListener()
        listener._qwen = mock.Mock()
        listener._qwen.classify.return_value = "NONE"
        parser = CommandInterpreter(session=True)
        with tempfile.TemporaryDirectory() as folder, mock.patch("gesture_control.ruby.remember_example") as remember:
            lesson = PhraseLesson(Path(folder) / "learned.json")
            heard = self._result("ruby make the pointer follow")
            self.assertIsNone(listener._command_from_transcript(heard, 1, lesson, parser))
            self.assertEqual(lesson.pending(1), "make the pointer follow")
            self.assertFalse((Path(folder) / "learned.json").exists())
            self.assertIsNone(listener._command_from_transcript(self._result("turn on mouse control"), 2, lesson, parser))
            self.assertEqual(json.loads((Path(folder) / "learned.json").read_text()),
                             {"make the pointer follow": "MOUSE_ON"})
            remember.assert_called_once()
            listener._qwen.classify.return_value = "STOP"
            self.assertIs(listener._command_from_transcript(heard, 3, lesson, parser), Command.MOUSE_ON)
            listener._qwen.classify.assert_called_once()

    def test_trained_model_starts_gesture_control_without_a_lesson(self):
        listener = RubyListener()
        listener._qwen = mock.Mock()
        listener._qwen.classify.return_value = "START"
        lesson = mock.Mock(aliases={})
        lesson.pending.return_value = None
        result = self._result("ruby fire up gesture layer")
        self.assertIs(listener._command_from_transcript(result, 1, lesson, CommandInterpreter(session=True)), Command.START)
        lesson.accept.assert_not_called()

    def test_model_none_asks_what_the_sentence_should_do(self):
        listener = RubyListener()
        listener._qwen = mock.Mock()
        listener._qwen.classify.return_value = "NONE"
        lesson = mock.Mock(aliases={})
        lesson.pending.return_value = None
        lesson.note.return_value = 'I heard "shut it down". What should that do?'
        self.assertIsNone(listener._command_from_transcript(
            self._result("ruby shut it down"), 1, lesson, CommandInterpreter(session=True)))
        lesson.note.assert_called_once()

    def test_qwen_process_round_trip(self):
        from gesture_control.qwen_commands import QwenCommands

        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "serve.py"
            script.write_text(
                "import json,sys\n"
                "print('ready', flush=True)\n"
                "for line in sys.stdin:\n"
                "    text = json.loads(line)['text']\n"
                "    label = 'TWO_HAND_ON' if 'both' in text else 'NONE'\n"
                "    print(json.dumps({'label': label}), flush=True)\n",
                encoding="utf-8",
            )
            commands = QwenCommands(sys.executable, script, folder)
            self.assertTrue(commands.start())
            try:
                self.assertEqual(commands.classify("give me both hands ruby"), "TWO_HAND_ON")
                self.assertEqual(commands.classify("hello"), "NONE")
            finally:
                commands.close()


class RubyLaunch(unittest.TestCase):
    def test_ruby_starts_a_separate_terminal_with_automatic_analysis(self):
        voice = mock.MagicMock()
        voice.__enter__.return_value = voice
        voice.wait_for_start.side_effect = [True, False, KeyboardInterrupt()]
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(app, "RubyListener", return_value=voice) as listener, \
                mock.patch.object(app, "run_terminal_session", return_value=0) as terminal, \
                mock.patch.object(app, "RECORDINGS_DIR", Path(folder)), \
                mock.patch.object(app, "MODEL_PATH", Path(__file__)), \
                mock.patch.object(app, "open_camera") as camera:
            self.assertEqual(app.main(["--ruby"]), 0)
        camera.assert_not_called()
        self.assertEqual(listener.call_args.kwargs["voice"], "af_bella")
        self.assertEqual(terminal.call_count, 2)
        paths = []
        for call, two_hand in zip(terminal.call_args_list, (True, False)):
            ruby, root, path, arguments = call.args
            self.assertIs(ruby, voice)
            self.assertEqual(root, app.ROOT)
            self.assertEqual(arguments, ["--unified", "--analyze", path.name])
            self.assertEqual(call.kwargs, {"two_hand": two_hand})
            paths.append(path)
        self.assertNotEqual(*paths)
        voice.__exit__.assert_called_once()

    def test_terminal_session_reads_mode_commands_then_cleans_up_a_held_drag(self):
        frames = script((8, hand(**OPEN)), (14, hand(**CLICK)), (10, hand(**OPEN)))
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as bridge, \
                mock.patch.object(app, "open_camera", wraps=app.open_camera) as camera, \
                mock.patch.object(edits, "EditsTransformOutput", _EditsOutput), \
                mock.patch.object(desktop_transform.DesktopTransforms, "target", return_value=(99, 1)):
            commands = Path(bridge) / "commands"
            commands.touch()

            def send(command):
                def append():
                    with commands.open("a", encoding="ascii") as stream:
                        stream.write(f"{command.name}\n")
                return append

            run = run_v0(frames, argv=["--unified", "--analyze", "take", "--ruby-session", bridge],
                         recordings_dir=folder,
                         keys={0: "d", 2: send(Command.TWO_HAND_ON), 20: send(Command.STOP)})
            take = recording.load(Path(folder) / "take")
            self.assertTrue((Path(folder) / "take" / "analysis.md").is_file())
            self.assertIn("You have access to both hands now, sir.", (Path(bridge) / "replies").read_text())
        camera.assert_called_once()
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertEqual(run.of("up")[0].frame, 21)
        self.assertTrue(run.of("drag"))
        self.assertFalse(take.manifest["control_profile"]["two_hand"])
        self.assertIn("V3 two-hand mode", run.output)
        self.assertIn("Movement analysis saved", run.output)

    def test_session_commands_see_new_lines_and_dictation_marker(self):
        with tempfile.TemporaryDirectory() as folder:
            bridge = Path(folder)
            path = bridge / "commands"
            path.touch()
            (bridge / "two-hand").touch()
            with SessionCommands(bridge) as child:
                self.assertTrue(child.two_hand)
                self.assertEqual(child.take_commands(), ())
                path.write_text("TWO_HAND_OFF\n", encoding="ascii")
                self.assertEqual(child.take_commands(), (Command.TWO_HAND_OFF,))
                child.mute_for_dictation(True)
                self.assertTrue((bridge / "dictating").exists())
                child.mute_for_dictation(False)
                self.assertFalse((bridge / "dictating").exists())

    def test_only_the_launched_terminal_receives_stop_and_its_log_is_saved(self):
        ruby = mock.Mock()
        ruby.take_commands.side_effect = [(Command.REPORT, Command.TWO_HAND_ON), (Command.STOP,)]
        tty = "/dev/ttys-test"
        bridge = title = None

        def terminal(script, *arguments):
            nonlocal bridge, title
            if script == terminal_session._OPEN:
                command, title = arguments
                words = shlex.split(command)
                bridge = Path(words[words.index("--ruby-session") + 1])
                (bridge / "pid").write_text(str(os.getpid()))
                (bridge / "terminal.log").write_text("GestureLayer session output")
                return tty
            self.assertEqual(script, terminal_session._CLOSE)
            self.assertEqual(arguments, (tty, title))
            return "true"

        def wait(_seconds):
            commands = (bridge / "commands").read_text().splitlines()
            if commands == ["TWO_HAND_ON"]:
                (bridge / "replies").write_text('"You have access to both hands now, sir."\n')
            if commands == ["TWO_HAND_ON", "STOP"]:
                (bridge / "status").write_text("0")

        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(terminal_session, "_terminal", side_effect=terminal) as scripted, \
                mock.patch.object(terminal_session.time, "sleep", side_effect=wait):
            root = Path(folder)
            record = root / "recordings" / "test"
            status = terminal_session.run_terminal_session(ruby, root, record, ["--unified"], two_hand=False)
            self.assertEqual(status, 0)
            self.assertEqual((record / "terminal.log").read_text(), "GestureLayer session output")
        self.assertEqual(scripted.call_count, 2)
        ruby.review.assert_called_once_with(root / "recordings")
        self.assertEqual(ruby.speak.call_args_list, [
            mock.call("Yes, sir. Starting gesture control."),
            mock.call("You have access to both hands now, sir."),
            mock.call("Gesture control is off, sir."),
        ])

    def test_stop_leaves_later_commands_for_the_next_session(self):
        voice = RubyListener()
        voice._ready.set()
        voice._commands.extend((Command.TWO_HAND_ON, Command.STOP, Command.STOP, Command.START))
        self.assertEqual(voice.take_commands(), (Command.TWO_HAND_ON, Command.STOP))
        with mock.patch("builtins.print"):
            self.assertFalse(voice.wait_for_start())
        self.assertEqual(voice.take_commands(), ())

    def test_report_request_while_idle_does_not_start_camera_control(self):
        voice = RubyListener()
        voice._ready.set()
        voice._commands.extend((Command.REPORT, Command.START))
        folder = Path("/tmp/recordings")
        with mock.patch.object(voice, "review") as review, mock.patch("builtins.print"):
            self.assertFalse(voice.wait_for_start(folder))
        review.assert_called_once_with(folder)

    def test_ruby_speaks_the_analysis_and_prints_the_path(self):
        voice = RubyListener()
        folder = Path("/tmp/recordings")
        path = folder / "take" / "analysis.md"
        summary = "The log shows 10 scroll updates."
        with mock.patch("gesture_control.analysis.latest_spoken_summary", return_value=(summary, path)) as select, \
                mock.patch.object(voice, "speak") as speak, mock.patch("builtins.print") as output:
            voice._review_latest(folder)
        select.assert_called_once_with(folder)
        speak.assert_called_once_with(summary)
        output.assert_called_once_with(f"{summary}\nSession analysis: {path}", flush=True)

    def test_ruby_queues_kokoro_playback_without_speaking_during_dictation(self):
        listener = RubyListener()
        listener._speaker = mock.Mock()
        listener.mute_for_dictation(True)
        text = "Yes, sir. Starting gesture control."
        listener.speak(text)
        with mock.patch("gesture_control.ruby.threading.Thread") as thread:
            self.assertIsNone(listener._play_reply())
            thread.assert_not_called()
            listener.mute_for_dictation(False)
            self.assertIs(listener._play_reply(), thread.return_value)
            thread.return_value.start.assert_called_once()
            thread.call_args.kwargs["target"](*thread.call_args.kwargs["args"])
        listener._speaker.speak.assert_called_once_with(text, listener._stop, listener._muted)

    def test_ruby_does_not_recognize_audio_while_playback_is_active(self):
        listener = RubyListener()
        stream = mock.Mock()
        playback = mock.Mock()
        playback.is_alive.return_value = True

        def read(_frames):
            if stream.read.call_count == 3:
                listener._stop.set()
            return b"speech", False

        stream.read.side_effect = read
        decoder = mock.Mock()
        with mock.patch.object(listener, "_play_reply", return_value=playback):
            listener._decode(stream, 48000, decoder)
        decoder.AcceptWaveform.assert_not_called()
        self.assertEqual(decoder.Reset.call_count, 3)
        playback.join.assert_called_once_with(timeout=2)

    def test_kokoro_playback_stops_when_wispr_takes_the_microphone(self):
        speaker = object.__new__(KokoroSpeaker)
        speaker._audio = mock.MagicMock()
        speaker.render = mock.Mock(return_value=(np.ones(3600, dtype=np.float32), 24000))
        muted = Event()
        stream = speaker._audio.OutputStream.return_value.__enter__.return_value
        stream.write.side_effect = lambda _chunk: muted.set()

        speaker.speak("Both hands are ready.", Event(), muted)

        speaker.render.assert_called_once_with("Both hands are ready.")
        stream.write.assert_called_once()
        self.assertEqual(stream.write.call_args.args[0].shape, (1200, 1))
        stream.abort.assert_called_once()

    def test_voice_catalog_lists_locally_and_selection_reaches_ruby(self):
        with mock.patch.object(app, "available_voices", return_value=[DEFAULT_VOICE, "bf_emma"]), \
                mock.patch.object(app, "MODEL_PATH", Path(__file__)), \
                mock.patch.object(app, "RubyListener") as listener, \
                mock.patch("builtins.print") as output:
            self.assertEqual(app.main(["--list-ruby-voices"]), 0)
            output.assert_called_once_with(f"{DEFAULT_VOICE}\nbf_emma")
            listener.return_value.__enter__.return_value.wait_for_start.side_effect = KeyboardInterrupt()
            self.assertEqual(app.main(["--ruby", "--ruby-voice", "bf_emma"]), 0)
            self.assertEqual(listener.call_args.kwargs["voice"], "bf_emma")

    def test_wispr_mutes_and_clears_queued_voice_commands(self):
        voice = RubyListener()
        voice._commands.append(Command.TWO_HAND_ON)
        voice.mute_for_dictation(True)
        self.assertTrue(voice._muted.is_set())
        self.assertEqual(voice.take_commands(), ())
        voice.mute_for_dictation(False)
        self.assertFalse(voice._muted.is_set())


if __name__ == "__main__":
    unittest.main()
