"""Ruby command intent and its connection to the camera and gesture modes."""

import json
import os
import shlex
import tempfile
import threading
import time
import unittest
from pathlib import Path
from threading import Event
from unittest import mock

import numpy as np

from gesture_control import app, desktop_transform, edits, recording, terminal_session
from gesture_control.kokoro_voice import DEFAULT_VOICE, KokoroSpeaker
from datetime import datetime

from gesture_control.ruby import (
    _HUSH_WINDOW_S, EMERGENCY_REPLY, Command, CommandInterpreter, CommandRequest, HearingCorrections, PhraseLesson,
    RubyAsleep, RubyListener, SpokenReply, correct_hearing, echoes_playback, exit_command, greeting, is_stop_phrase,
)
from gesture_control.vertical import SessionLaunch, Vertical
from test_dual_pinch import _EditsOutput
from v0_harness import CLICK, OPEN, hand, run_v0, script
from gesture_control.terminal_session import SessionCommands


class SpokenIntent(unittest.TestCase):
    def test_reply_parses_a_sentence_and_a_label(self):
        from gesture_control.openai_ruby import parse_reply
        from gesture_control.ruby import describe_status
        self.assertEqual(parse_reply("SAY: Mouse control is on, sir.\nDO: MOUSE_ON"),
                         ("Mouse control is on, sir.", "MOUSE_ON"))
        self.assertEqual(parse_reply("I can leave the drag as it is, sir. Want me to explain it?"),
                         ("I can leave the drag as it is, sir. Want me to explain it?", "NONE"))
        self.assertEqual(parse_reply("START without explanation"),
                         ("START without explanation", "NONE"))
        for malformed in ("NONE", "START", "SAY: Okay.\nDO:",
                          "SAY: Okay.\nDO: NONE\nDO: START", "SAY: Okay.\nDO: START now"):
            self.assertEqual(parse_reply(malformed), ("", "NONE"))
        self.assertIn("not running", describe_status({"gesture_layer": "stopped"}))
        self.assertIn("1 hand", describe_status({
            "gesture_layer": "running", "camera": "active", "hands_detected": 1,
            "interaction_mode": "single_hand", "mouse_control": "on",
        }))
        self.assertIn("medical layer is running", describe_status({
            "gesture_layer": "running", "vertical": "medical", "camera": "active",
            "hands_detected": 2, "interaction_mode": "single_hand", "mouse_control": "off",
        }))

    def test_a_confirmed_mishearing_replaces_the_transcript(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "hearing-corrections.json"
            path.write_text(json.dumps({
                "can you turn out the mouse can draw": "turn off the mouse control",
            }), encoding="utf-8")
            corrections = HearingCorrections(path)
            self.assertEqual(corrections.apply("can you turn out the mouse can draw"),
                             "turn off the mouse control")
            self.assertEqual(corrections.apply("ruby kill the gesture control"),
                             "ruby kill the gesture control")

    def test_a_saved_correction_never_turns_one_command_into_another(self):
        # 8 December 2026: "Ruby, open the labs" opened the medical layer, from corrections
        # saved before the lab existed.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "hearing-corrections.json"
            path.write_text(json.dumps({
                "ruby open the labs": "open the medical layer",
                "close the labs": "close the medical layer",
                "hoping the labs": "open the medical layer",
            }), encoding="utf-8")
            corrections = HearingCorrections(path)
            self.assertEqual(corrections.apply("ruby open the labs"), "ruby open the labs")
            self.assertEqual(corrections.apply("close the labs"), "close the labs")
            self.assertEqual(corrections.apply("hoping the labs"), "open the medical layer")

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
            ("Ruby, goodbye", Command.SLEEP),
            ("Good bye, Ruby", Command.SLEEP),
            ("Ruby, what did I do in my last session?", Command.REPORT),
            ("Ruby, tell me what happened", Command.REPORT),
            ("Ruby, activate two-hand mode", Command.TWO_HAND_ON),
            ("Ruby, give me access to both hands", Command.TWO_HAND_ON),
            ("Ruby please turn on both hands", Command.TWO_HAND_ON),
            ("Ruby, deactivate two-hand mode", Command.TWO_HAND_OFF),
            ("Ruby, cut off two hands access", Command.TWO_HAND_OFF),
            ("Ruby disable 2-hand mode please", Command.TWO_HAND_OFF),
            ("Ruby, start the medical layer", Command.MEDICAL),
            ("Ruby, start medical monitoring", Command.MEDICAL),
            # The lab is the sandbox and the medical layer is production (M0). Each stops on its own.
            ("Ruby, open the lab", Command.LAB),
            ("Ruby, open the labs", Command.LAB),
            ("Ruby, stop the lab", Command.LAB_OFF),
            ("Ruby, close the labs", Command.LAB_OFF),
            # Heard on 5 December 2026: endings and mishearings that sent "open the lab" to the model.
            ("Ruby, open the lab now", Command.LAB),
            ("Ruby, open the lab, sir", Command.LAB),
            ("Ruby, open up the lab", Command.LAB),
            ("Ruby, open the lap", Command.LAB),
            ("Ruby, close the laps", Command.LAB_OFF),
            ("Ruby, open the workshop", Command.WORKSHOP),
            ("Ruby, launch the 3D workshop", Command.WORKSHOP),
            ("Ruby, close the workshop", Command.WORKSHOP_OFF),
            ("Ruby, kill the medical layer", Command.MEDICAL_OFF),
            ("Ruby, close the medical layer", Command.MEDICAL_OFF),
            ("Ruby, stop medical layer", Command.MEDICAL_OFF),
            ("Ruby, start combined mode", Command.COMBINED),
            ("Ruby, watch me while I work", Command.COMBINED),
            ("Ruby, keep an eye on me", Command.WATCH),
            ("Ruby, watch over me", Command.WATCH),
        ):
            with self.subTest(text=text):
                self.assertIs(parser.accept({"text": text}, 10), expected)
        # Stopping the medical layer no longer stops gesture control, so it is not the stop phrase.
        self.assertFalse(is_stop_phrase({"text": "Ruby, kill the medical layer"}))
        self.assertTrue(is_stop_phrase({"text": "Ruby, kill the gesture control"}))
        self.assertFalse(is_stop_phrase({"text": "Ruby, I am okay"}))
        self.assertIs(exit_command("kill the gesture control now"), Command.STOP)
        self.assertIs(exit_command("ruby bye bye"), Command.SLEEP)
        self.assertIs(exit_command("bye bye"), Command.SLEEP)
        self.assertIs(exit_command("goodbye"), Command.SLEEP)
        self.assertIs(exit_command("bye by ruby"), Command.SLEEP)
        self.assertIs(exit_command("kill the jester control"), Command.STOP)
        self.assertIs(parser.accept({"text": "ruby starred the gesture control"}, 10), Command.START)
        self.assertIs(parser.accept({"text": "juby start digestion control"}, 10), Command.START)
        self.assertIs(parser.accept({"text": "ruby started usher control"}, 10), Command.START)
        self.assertIsNone(parser.accept({"text": "ruby starred in the show"}, 10))
        self.assertIs(exit_command("bye ruby"), Command.SLEEP)
        self.assertIsNone(exit_command("bye"))
        self.assertIsNone(exit_command("ruby don't kill the gesture control"))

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

    def test_a_trailing_wake_word_still_requires_a_clear_positive_request(self):
        parser = CommandInterpreter()
        for text in ("could you turn both hands on", "do not turn both hands on, Ruby",
                     "tell me about Ruby and gesture control", "I think Ruby can start gesture control"):
            with self.subTest(text=text):
                self.assertIsNone(parser.accept({"text": text}, 10))

    def test_requires_wake_and_rejects_negated_speech(self):
        for text in ("Activate two-hand mode", "Ruby, don't activate two-hand mode",
                     "Was Ruby asked to activate two-hand mode?"):
            with self.subTest(text=text):
                self.assertIsNone(CommandInterpreter().accept({"text": text}, 10))

    def test_start_requires_gesture_control(self):
        parser = CommandInterpreter()
        self.assertIsNone(parser.accept({"text": "ruby start video editor"}, 10))

    def test_a_split_deactivate_is_still_a_deactivation(self):
        parser = CommandInterpreter()
        self.assertIs(parser.accept({"text": "ruby deactivate gesture control"}, 10), Command.STOP)
        self.assertIs(parser.accept({"text": "ruby the activate gesture control"}, 10), Command.STOP)
        self.assertIsNone(parser.accept({"text": "the activate gesture control"}, 10))
        self.assertIs(parser.accept({"text": "ruby the activate two hand mode"}, 10), Command.TWO_HAND_OFF)

    def test_separate_wake_word_only_arms_one_followup_for_three_seconds(self):
        parser = CommandInterpreter()
        self.assertIsNone(parser.accept({"text": "ruby"}, 10))
        self.assertIs(parser.accept({"text": "give me access to both hands"}, 11), Command.TWO_HAND_ON)
        self.assertIsNone(parser.accept({"text": "cut off two hands access"}, 11.1))
        self.assertIsNone(parser.accept({"text": "ruby"}, 12))
        self.assertIsNone(parser.accept({"text": "cut off two hands access"}, 16))


class RubyLearning(unittest.TestCase):
    @staticmethod
    def _result(text):
        return {"text": text}

    def test_rules_keep_a_quote_and_a_question_from_acting(self):
        listener = RubyListener()
        listener._turn = 1
        listener._respond(1, "quoted start gesture control", True,
                          {"gesture_layer": "stopped", "camera": "off"},
                          {"say": "I'll get us started, sir.", "label": "START"})
        self.assertEqual(listener._replies[-1].text, "I'll leave the controls as they are.")
        self.assertIsNone(listener._replies[-1].proposal)
        listener._replies.clear()
        listener._respond(1, "what is drag", True,
                          {"gesture_layer": "running", "camera": "active"},
                          {"say": "Drag holds a pinch, sir.", "label": "STATUS"})
        self.assertEqual(listener._replies[-1].text, "Drag holds a pinch, sir.")
        self.assertEqual(listener._replies[-1].label, "NONE")

    def test_a_known_command_runs_when_her_name_is_missing(self):
        listener = RubyListener()
        command = self.route(listener, "start the gesture control", 10)
        self.assertIsInstance(command, CommandRequest)
        self.assertIs(command.command, Command.START)
        self.assertIsNone(self.route(listener, "don't start the gesture control", 11))
        mouse = self.route(listener, "huh ruby can you turn off the mouse control", 13)
        self.assertIs(mouse.command, Command.MOUSE_OFF)
        self.assertIsNone(self.route(listener, "who really killed a dutch and job", 14))

    def test_the_open_workshop_gets_its_own_words_and_she_keeps_the_rest(self):
        listener = RubyListener()
        workshop = {"gesture_layer": "running", "vertical": "workshop", "session_id": "w", "revision": 0,
                    "workshop": {"parts": ["piston 1", "fan"], "models": ["engine", "jet engine"]}}
        with mock.patch.object(listener, "gesture_status", return_value=workshop):
            for second, (text, means) in enumerate((
                    ("Ruby, open the jet engine", ["open", "jet engine"]), ("cut it open", ["cut", None]),
                    ("Ruby, what is the fan?", ["what", "fan"]), ("Ruby, stop", ["stop", None]),
                    ("run the engine", ["run", None]), ("what am I holding", ["what", None]))):
                heard = self.route(listener, text, 10 * second)
                self.assertIs(heard.command, Command.WORKSHOP_DO, text)
                self.assertEqual(json.loads(heard.argument), [means])
            for second, (text, command) in enumerate((
                    ("Ruby, close the workshop", Command.WORKSHOP_OFF), ("I need help", Command.HELP),
                    ("Ruby, bye bye", Command.SLEEP)), start=20):
                heard = self.route(listener, text, 10 * second)
                self.assertIs(heard.command if isinstance(heard, CommandRequest) else heard, command)
            self.assertIsNone(self.route(listener, "stop", 400))  # one word, not said to her
            # The workshop hears first while it is open, and must leave these alone, whatever parts they name.
            for second, text in enumerate(("Ruby, I can't breathe. I can see your head.", "my chest hurts, take it off",
                                           "Ruby, I have chest pain, stop the engine"), start=50):
                heard = self.route(listener, text, 10 * second)
                self.assertIs(heard.command, Command.URGENT, text)
        self.assertIsNone(self.route(listener, "cut it open", 500))  # no workshop is open

    def test_a_check_in_is_answered_in_ordinary_words(self):  # docs/medical/REAL_WORLD.md
        listener = RubyListener()
        for second, (text, command) in enumerate((
                ("I'm OK", Command.OKAY), ("I'm alright", Command.OKAY), ("I'm okay, thanks", Command.OKAY),
                ("don't send it", Command.OKAY), ("help", Command.HELP), ("somebody help", Command.HELP),
                ("I'm not okay", Command.HELP), ("call 112", Command.HELP)), start=20):
            with self.subTest(text=text):
                heard = self.route(listener, text, second * 5)
                self.assertIs(heard.command if isinstance(heard, CommandRequest) else heard, command)
        for second, text in enumerate(("help me with this report", "can you help me with my email",
                                       "i need help with excel", "help me find the file"), start=100):
            with self.subTest(text=text):
                self.assertIsNone(self.route(listener, text, second * 5))  # in production: a real alert
        heard = self.route(listener, "um i need help", 600)
        self.assertIs(heard.command if isinstance(heard, CommandRequest) else heard, Command.HELP)

    def route(self, listener, text, now, parser=None, lesson=None):
        with listener._condition:
            return listener._command_from_transcript(self._result(text), now, lesson,
                                                     parser or CommandInterpreter(session=True))

    def play(self, listener):
        reply = listener._replies.popleft()
        listener._speaker = mock.Mock()
        listener._speaker.speak.return_value = True
        listener._speak(reply, listener._turn_text, Event())
        return reply

    def test_explicit_phrase_lesson_survives_restart(self):
        listener = RubyListener()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "learned.json"
            lesson = PhraseLesson(path)
            self.assertIsNone(self.route(listener, "ruby learn the phrase fire up hand tracking", 1, lesson=lesson))
            self.assertIn("fire up hand tracking", listener._replies[-1].text)
            self.assertFalse(path.exists())

            self.assertIsNone(self.route(listener, "ruby teach start gesture control", 2, lesson=lesson))
            self.assertEqual(json.loads(path.read_text()), {"fire up hand tracking": "START"})
            lesson = PhraseLesson(path)
            self.assertEqual(self.route(listener, "fire up hand tracking ruby", 3, lesson=lesson).command,
                             Command.START)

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

    def test_a_lesson_requires_her_name(self):
        listener = RubyListener()
        lesson = mock.Mock(aliases={})
        self.assertIsNone(listener._lesson_request(self._result("fire up hand tracking"), 1, lesson))
        lesson.accept.assert_not_called()

    def test_awake_ruby_accepts_a_command_without_her_name(self):
        parser = CommandInterpreter(session=True)
        self.assertIsNone(parser.accept(self._result("turn on the mouse control"), 1))
        self.assertIsNone(parser.accept(self._result("ruby"), 1))
        self.assertIs(parser.accept(self._result("turn on the mouse control"), 2), Command.MOUSE_ON)
        self.assertIsNone(parser.accept(self._result("turn on the mouse control"), 20))

    def test_conversation_is_not_stored_as_a_command(self):
        listener = RubyListener()
        parser = CommandInterpreter(session=True)
        lesson = mock.Mock(aliases={})
        lesson.pending.return_value = None
        overheard = self._result("i will turn the mouse on later")
        self.assertIsNone(listener._command_from_transcript(overheard, 1, lesson, parser))
        self.assertIsNone(listener._pending_task)  # not handed to the dialogue model
        lesson.note.assert_not_called()

    def test_ordinary_dialogue_never_starts_a_phrase_lesson(self):
        listener = RubyListener()
        lesson = mock.Mock(aliases={})
        self.assertIsNone(self.route(listener, "ruby make the pointer follow", 1, lesson=lesson))
        self.assertEqual(self.route(listener, "ruby turn on mouse control", 2, lesson=lesson).command,
                         Command.MOUSE_ON)
        lesson.note.assert_not_called()
        lesson.assign.assert_not_called()

    def test_indirect_start_requires_confirmation_after_playback(self):
        listener = RubyListener()
        self.assertIsNone(self.route(listener, "ruby fire up gesture layer", 1))
        listener._respond(listener._turn, "fire up gesture layer", True, listener.gesture_status(),
                          {"say": "Starting.", "label": "START"})
        self.assertIsNone(listener._pending)
        self.assertIn("Do you want me", self.play(listener).text)
        with mock.patch.object(listener, "gesture_status", wraps=listener.gesture_status):
            request = self.route(listener, "yes do that", 2)
        self.assertEqual(request, CommandRequest(Command.START, listener._turn, ("idle",)))

    def test_one_yes_to_her_own_offer_keeps_an_eye_on_him_with_nothing_running(self):
        listener = RubyListener()
        self.assertIsNone(self.route(listener, "ruby i feel a bit dizzy", 1))
        listener._respond(listener._turn, "i feel a bit dizzy", True, listener.gesture_status(),
                          {"say": "Sit down for a moment. Shall I keep an eye on you?", "label": "WATCH"})
        self.assertEqual(self.play(listener).text, "Sit down for a moment. Shall I keep an eye on you?")
        self.assertEqual(self.route(listener, "yes", 2),
                         CommandRequest(Command.WATCH, listener._turn, ("idle",)))

    def test_everyday_yes_confirms_an_offer(self):
        for answer in ("yeah", "sure ruby", "okay", "yes sir", "do it", "yep go ahead"):
            listener = RubyListener()
            self.assertIsNone(self.route(listener, "ruby fire up gesture layer", 1))
            listener._respond(listener._turn, "fire up gesture layer", True, listener.gesture_status(),
                              {"say": "Starting.", "label": "START"})
            self.play(listener)
            request = self.route(listener, answer, 2)
            self.assertEqual(request, CommandRequest(Command.START, listener._turn, ("idle",)), answer)

    def test_the_model_does_not_see_controller_receipts_as_labels(self):
        from gesture_control.openai_ruby import spoken_history
        history = [{"role": "user", "content": "ruby two hands please"},
                   {"role": "assistant", "content": "Do you want me to activate two-hand mode?"},
                   {"role": "user", "content": "yes"},
                   {"role": "assistant", "content": 'Both hands are on, sir.\nDO: RESULT applied {"drag": "off"}'},
                   {"role": "assistant", "content": "Drag is off.\nDO: STATUS"}]
        cleaned = spoken_history(history)
        self.assertEqual([turn["content"] for turn in cleaned], [
            "ruby two hands please", "DO: NONE\nDo you want me to activate two-hand mode?", "yes",
            "DO: NONE\nBoth hands are on, sir.", "DO: STATUS\nDrag is off."])

    def test_followup_after_audio_observes_current_controller_revision(self):
        listener = RubyListener()
        state = {"gesture_layer": "running", "session_id": "test", "revision": 7}
        listener.gesture_status = mock.Mock(side_effect=lambda: state.copy())
        self.assertIsNone(self.route(listener, "ruby would one hand be easier for this edit", 1))
        self.assertIn("Want me to switch?", self.play(listener).text)
        self.assertEqual(listener._history[-2]["role"], "user")
        self.assertEqual(self.route(listener, "yes do that", 2).expected, ("test", 7))
        self.assertIsNone(self.route(listener, "ruby would one hand be easier", 3))
        self.play(listener)
        state["revision"] = 8
        self.assertIsNone(self.route(listener, "yes", 4))
        self.assertIn("changed", listener._replies[-1].text)

    def test_followup_without_ruby_uses_history_without_arming_unaddressed_actions(self):
        listener = RubyListener()
        self.assertIsNone(self.route(listener, "ruby what are my options", 1))
        listener._respond(listener._turn, "what are my options", True, listener.gesture_status(),
                          {"say": "You can try one hand or both.", "label": "NONE"})
        self.play(listener)
        self.assertIsNone(self.route(listener, "make it shorter", 2))
        self.assertEqual(listener._pending_task[4][-1]["role"], "assistant")
        self.assertFalse(listener._pending_task[3])
        listener._respond(listener._turn, "make it shorter", False, listener.gesture_status(),
                          {"say": "Starting gesture control.", "label": "START"})
        self.assertIsNone(self.play(listener).proposal)

    def test_expired_cancelled_and_interrupted_turns_cannot_apply(self):
        listener = RubyListener()
        for followup in ("no thanks", "what is drag"):
            self.route(listener, "ruby wake the gesture app", 1)
            turn = listener._turn
            listener._respond(turn, "wake the gesture app", True, listener.gesture_status(),
                              {"say": "I can start.", "label": "START"})
            self.play(listener)
            self.assertIsNone(self.route(listener, followup, 2))
            self.assertIsNone(self.route(listener, "yes", 3))
            listener.interrupt()
            listener._respond(turn, "wake the gesture app", True, listener.gesture_status(),
                              {"say": "I can start.", "label": "START"})
            self.assertFalse(listener._replies)
        self.route(listener, "ruby wake the gesture app", 1)
        listener._respond(listener._turn, "wake the gesture app", True, listener.gesture_status(),
                          {"say": "I can start.", "label": "START"})
        self.play(listener)
        self.assertIsNone(self.route(listener, "yes", listener._pending.expires + 1))

    def test_interrupt_cancels_playback_and_drops_unforwarded_confirmations(self):
        listener = RubyListener()
        listener._commands.append(CommandRequest(Command.START, 1, ("idle",)))
        listener._commands.append(Command.STOP)
        listener._playback_cancel = Event()
        listener.speak("Previous reply")
        listener.interrupt()
        self.assertTrue(listener._playback_cancel.is_set())
        self.assertFalse(listener._replies)
        self.assertEqual(listener.take_commands(), (Command.STOP,))

    def test_quotes_and_negations_cannot_arm_a_proposal(self):
        listener = RubyListener()
        listener.gesture_status = lambda: {"gesture_layer": "running", "session_id": "test", "revision": 7}
        for text in ("ruby don't switch to one hand", 'ruby "switch to single hand mode"',
                     "ruby the manual says switch to single hand mode",
                     "ruby the note says you should stop the app",
                     "ruby could you do 'switch to one hand' in a sample dialogue"):
            self.assertIsNone(self.route(listener, text, 1))
            turn, _, phrase, directed, _, status, _ = listener._pending_task
            listener._respond(turn, phrase, directed, status, {"say": "Switching.", "label": "TWO_HAND_OFF"})
            self.assertIsNone(self.play(listener).proposal)
            self.assertIsNone(self.route(listener, "yes do that", 2))

    def test_status_reads_specific_control_without_requesting_a_change(self):
        listener = RubyListener()
        listener.gesture_status = lambda: {"gesture_layer": "running", "clicking": "off"}
        self.assertIsNone(self.route(listener, "ruby is clicking on", 1))
        self.assertIsNone(listener._pending_task)
        self.assertEqual(listener._replies[-1].text, "Clicking is off.")

    def test_status_questions_never_change_a_control(self):
        listener = RubyListener()
        listener.gesture_status = lambda: {"gesture_layer": "running", "session_id": "test", "revision": 7,
                                           "drag": "on", "mouse_control": "off"}
        self.assertIsNone(self.route(listener, "ruby is drag on", 1))
        self.assertEqual(listener._replies[-1].text, "Dragging is on.")
        for question in ("ruby is drag on", "ruby is mouse control off", "ruby why is drag off",
                         "huh ruby is drag on"):
            self.assertIsNone(self.route(listener, question, 1), question)
            self.assertFalse(listener._commands)

    def test_call_me_takes_only_a_name_and_an_ambulance_is_help(self):
        listener = RubyListener()
        with tempfile.TemporaryDirectory() as folder:
            preferences = Path(folder) / "preferences.json"
            with mock.patch("gesture_control.ruby.PREFERENCES_PATH", preferences):
                for text in ("ruby call me an ambulance", "ruby call me a doctor", "call an ambulance ruby"):
                    self.assertIs(self.route(listener, text, 1), Command.HELP, text)
                self.route(listener, "ruby call me later", 2)
                self.assertFalse(preferences.exists())
                self.route(listener, "ruby call me sam", 3)
        self.assertEqual(listener._preferences["name"], "Sam")

    def test_overheard_or_asked_exit_phrases_do_not_end_anything(self):
        self.assertIsNone(exit_command("why did you stop gesture control"))
        self.assertIsNone(exit_command("ruby did you stop gesture control"))
        self.assertIsNone(exit_command("my friend said goodbye to me"))
        self.assertIs(exit_command("ruby kill the gesture control"), Command.STOP)
        self.assertIs(exit_command("uh kill the gesture control"), Command.STOP)
        self.assertIs(exit_command("ruby i want you to stop gesture control now"), Command.STOP)
        self.assertIs(exit_command("okay goodbye ruby"), Command.SLEEP)
        self.assertIs(exit_command("goodbye"), Command.SLEEP)

    def test_live_session_log_reaches_the_model_only_when_meant_for_her(self):
        """The owner's session of 3 December 2026, 18:03: noise went to Qwen, mishearings did not run."""
        from time import monotonic
        listener = RubyListener()
        state = {"gesture_layer": "running", "session_id": "test", "revision": 1}
        listener.gesture_status = lambda: dict(state)
        start = monotonic()
        outcomes = []
        for offset, heard in enumerate((
                "honey", "return of the mouse control", "job", "the third last control of",
                "ravi turn of the mouse control", "through the turn of the drag mode", "we turn on the drag mode",
                "ruby turned off that drag mode", "ruby third of that drag mode", "ruby killed the gesture control")):
            # Each line arrives just after the receipt for the line before it.
            listener.action_result(listener._turn, "applied", "Done, sir.", state)
            self.play(listener)
            command = self.route(listener, correct_hearing(heard), start + offset)
            asked = listener._pending_task is not None
            listener._pending_task = None
            outcomes.append(("model" if asked else command.command.name if isinstance(command, CommandRequest)
                             else command.name if command else None))
        self.assertEqual(outcomes, [None, None, None, None, "MOUSE_OFF", "DRAG_OFF", "DRAG_ON",
                                    "DRAG_OFF", "DRAG_OFF", "STOP"])

    def test_hearing_repairs_apply_only_before_a_control(self):
        self.assertEqual(correct_hearing("ruby turned off that drag mode"), "ruby turn off the drag mode")
        self.assertEqual(correct_hearing("ruby killed the gesture control"), "ruby kill the gesture control")
        for ordinary in ("a third of the cake", "i turned off the light", "that was killed in the film",
                         "is that right", "the turn of the century"):
            self.assertEqual(correct_hearing(ordinary), ordinary)

    def test_unaddressed_followups_need_her_reply_and_do_not_keep_the_window_open(self):
        listener = RubyListener()
        self.assertIsNone(self.route(listener, "ruby what are my options", 1))
        listener._pending_task = None
        listener._respond(listener._turn, "what are my options", True, listener.gesture_status(),
                          {"say": "You can try one hand or both.", "label": "NONE"})
        self.play(listener)
        window = listener._conversation_until
        self.assertIsNone(self.route(listener, "honey", 2))
        self.assertIsNone(listener._pending_task)
        self.assertIsNone(self.route(listener, "make it shorter", 3))
        self.assertIsNotNone(listener._pending_task)
        self.assertEqual(listener._conversation_until, window)
        listener._respond(listener._turn, "make it shorter", False, listener.gesture_status(),
                          {"say": "One hand or both.", "label": "NONE"})
        self.play(listener)
        self.assertEqual(listener._conversation_until, window)

    def test_ignored_speech_says_why(self):
        listener = RubyListener()
        with mock.patch("builtins.print") as printed:
            self.route(listener, "honey", 1)
            self.route(listener, "ruby yes", 2)
            listener._conversation_until = 30
            self.route(listener, "two words", 20)
        self.assertEqual([call.args[0] for call in printed.call_args_list], [
            "Ignored (not said to Ruby).", "Ignored (no offer is waiting for a yes).",
            "Ignored (too short without her name)."])

    def test_preference_is_explicit_and_reloaded(self):
        listener = RubyListener()
        with tempfile.TemporaryDirectory() as folder:
            preferences = Path(folder) / "preferences.json"
            with mock.patch("gesture_control.ruby.PREFERENCES_PATH", preferences):
                self.route(listener, 'ruby "call me Sam"', 1)
                self.assertFalse(preferences.exists())
                self.route(listener, "ruby call me rohan", 2)
                self.route(listener, "ruby keep routine replies short", 3)
                reloaded = RubyListener()
                reloaded._load_preferences()
                self.assertEqual(reloaded._preferences,
                                 {"name": "Rohan", "no_honorific": False, "brief": True})

    def test_ruby_speaks_early_only_after_saying_nothing_changes(self):
        from gesture_control.openai_ruby import early_sentence, reply_parts
        self.assertEqual(early_sentence("DO: NONE\nSure, sir. Drag holds a pinch."), "Sure, sir.")
        self.assertEqual(early_sentence("DO: NONE\nSAY: Sure, sir. More"), "Sure, sir.")
        for unsafe in ("DO: TWO_HAND_ON\nSwitching to both hands now.", "Switching now.\nDO: TWO_HAND_ON",
                       "DO: NONE", "DO: NO"):
            self.assertEqual(early_sentence(unsafe), "", unsafe)
        self.assertEqual(reply_parts("DO: TWO_HAND_ON\nI can switch to both hands."),
                         ("I can switch to both hands.", "TWO_HAND_ON"))
        self.assertEqual(reply_parts("DO: NONE\nDrag holds a pinch."), ("Drag holds a pinch.", "NONE"))
        self.assertEqual(reply_parts("Drag holds a pinch.\nDO: DRAG_ON"), ("Drag holds a pinch.", "DRAG_ON"))

class LabNotMedical(unittest.TestCase):
    def test_a_request_that_names_the_lab_never_starts_the_medical_layer(self):  # owner, 5 December 2026
        from gesture_control.ruby import _guard_label
        self.assertEqual(_guard_label("oh look at the labs", "MEDICAL"), "LAB")
        self.assertEqual(_guard_label("open the lab", "WATCH"), "LAB")
        self.assertEqual(_guard_label("start the medical layer", "MEDICAL"), "MEDICAL")
        self.assertEqual(_guard_label("open the medical lab", "MEDICAL"), "MEDICAL")
        self.assertEqual(_guard_label("open the labs", "LAB"), "LAB")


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
            self.assertEqual(call.kwargs, {"two_hand": two_hand, "vertical": Vertical.CONTROL})
            paths.append(path)
        self.assertNotEqual(*paths)
        voice.__exit__.assert_called_once()

    def test_a_name_already_used_numbers_the_next_take_instead_of_refusing(self):  # owner, 5 December 2026
        voice = mock.MagicMock()
        voice.__enter__.return_value = voice
        voice.wait_for_start.side_effect = [False, KeyboardInterrupt()]
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(app, "RubyListener", return_value=voice), \
                mock.patch.object(app, "run_terminal_session", return_value=0) as terminal, \
                mock.patch.object(app, "RECORDINGS_DIR", Path(folder)), \
                mock.patch.object(app, "MODEL_PATH", Path(__file__)), \
                mock.patch.object(app, "open_camera"):
            (Path(folder) / "rw01").mkdir()
            self.assertEqual(app.main(["--ruby", "--record", "rw01", "--label", "RW01"]), 0)
        _ruby, _root, path, arguments = terminal.call_args.args
        self.assertEqual(path.name, "rw01-2")
        self.assertIn("--label=RW01", arguments)

    def test_ruby_launches_the_medical_layer_without_gesture_control(self):
        voice = mock.MagicMock()
        voice.__enter__.return_value = voice

        def start(*_args, **_kwargs):
            if voice.wait_for_start.call_count > 1:
                raise KeyboardInterrupt
            voice.launch = SessionLaunch(Vertical.MEDICAL, False)
            return False

        voice.wait_for_start.side_effect = start
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(app, "RubyListener", return_value=voice), \
                mock.patch.object(app, "run_terminal_session", return_value=0) as terminal, \
                mock.patch.object(app, "RECORDINGS_DIR", Path(folder)), \
                mock.patch.object(app, "MODEL_PATH", Path(__file__)), \
                mock.patch.object(app, "open_camera") as camera:
            self.assertEqual(app.main(["--ruby"]), 0)
        camera.assert_not_called()
        ruby, _root, path, arguments = terminal.call_args.args
        self.assertIs(ruby, voice)
        self.assertEqual(arguments, ["--vertical", "medical", "--analyze", path.name])
        self.assertEqual(terminal.call_args.kwargs, {"two_hand": False, "vertical": Vertical.MEDICAL})

    def test_an_idle_medical_request_is_remembered_for_the_launch(self):
        voice = RubyListener()
        voice._ready.set()
        voice._commands.append(Command.MEDICAL)
        with mock.patch("builtins.print"):
            self.assertFalse(voice.wait_for_start())
        self.assertEqual(voice.launch, SessionLaunch(Vertical.MEDICAL, False))

    def test_keep_an_eye_on_me_with_nothing_running_opens_the_medical_layer(self):
        voice = RubyListener()
        voice._ready.set()
        voice._commands.append(CommandRequest(Command.WATCH, 1))
        with mock.patch("builtins.print"):
            self.assertFalse(voice.wait_for_start())
        self.assertEqual(voice.launch, SessionLaunch(Vertical.MEDICAL, False))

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

    def test_session_takes_each_voice_ruby_heard_once(self):
        # Owner, 8 December 2026: the session recognises people by voice too.
        from gesture_control.voice_id import VoiceCheck
        with tempfile.TemporaryDirectory() as folder:
            bridge = Path(folder)
            (bridge / "commands").touch()
            (bridge / "voices").touch()
            with SessionCommands(bridge) as child:
                self.assertEqual(child.take_voices(), ())
                (bridge / "voices").write_text(
                    json.dumps({"state": "named", "name": "Rohan", "score": 0.7, "seconds": 2.0}) + "\n",
                    encoding="utf-8")
                self.assertEqual(child.take_voices(), (VoiceCheck("named", "Rohan", 0.7, 2.0),))
                self.assertEqual(child.take_voices(), ())

    def test_ruby_passes_each_new_voice_check_to_the_session(self):
        from gesture_control.voice_id import VoiceCheck
        heard = VoiceCheck("named", "Rohan", 0.7, 2.0)
        ruby = mock.Mock()
        ruby.take_commands.return_value = ()
        # Before the session, one check already made; then one new sentence, seen on several passes.
        calls = []
        ruby.voice_heard.side_effect = lambda: calls.append(1) or ((3, None) if len(calls) == 1 else (4, heard))
        bridge, passes = None, []

        def terminal(script, *arguments):
            nonlocal bridge
            if script is not terminal_session._OPEN:  # closing the window afterwards
                return ""
            words = shlex.split(arguments[0])
            bridge = Path(words[words.index("--ruby-session") + 1])
            (bridge / "pid").write_text(str(os.getpid()))
            return "/dev/test"

        def wait(_seconds):
            passes.append((bridge / "voices").read_text(encoding="utf-8"))
            if len(passes) == 3:
                (bridge / "status").write_text("0")

        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(terminal_session, "_terminal", side_effect=terminal), \
                mock.patch.object(terminal_session.time, "sleep", side_effect=wait):
            root = Path(folder)
            terminal_session.run_terminal_session(ruby, root, root / "take", (), two_hand=False)
        line = json.dumps({"state": "named", "name": "Rohan", "score": 0.7, "seconds": 2.0}) + "\n"
        self.assertEqual(passes, [line, line, line])  # written once, not again on each pass

    def test_command_request_round_trip_and_result_use_controller_state(self):
        frames = script((18, hand(**OPEN)))
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as bridge:
            commands = Path(bridge) / "commands"
            commands.touch()

            def send(request, use_state=True):
                def append():
                    with commands.open("a", encoding="ascii") as stream:
                        if use_state:
                            state = json.loads((Path(bridge) / "status.json").read_text())
                            request_with_state = CommandRequest(request.command, request.turn,
                                                                (state["session_id"], state["revision"]))
                        else:
                            request_with_state = request
                        stream.write(request_with_state.encode() + "\n")
                return append

            run_v0(frames, argv=["--unified", "--analyze", "take", "--ruby-session", bridge], recordings_dir=folder,
                   keys={2: send(CommandRequest(Command.TWO_HAND_ON, 41)),
                         4: send(CommandRequest(Command.TWO_HAND_ON, 42)),
                         6: send(CommandRequest(Command.TWO_HAND_OFF, 43, ("old", 1)), False)})
            outcomes = [json.loads(line) for line in (Path(bridge) / "replies").read_text().splitlines()]
            self.assertEqual([(item["id"], item["outcome"]) for item in outcomes],
                             [(41, "applied"), (42, "already_set"), (43, "blocked")])
            self.assertEqual(outcomes[-1]["state"]["interaction_mode"], "two_hand")

    def test_only_the_launched_terminal_receives_stop_and_its_log_is_saved(self):
        ruby = mock.Mock()
        ruby.take_commands.side_effect = [(Command.REPORT, Command.TWO_HAND_ON), (Command.STOP,)]
        ruby.voice_heard.return_value = (0, None)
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

    def test_controller_exit_before_receipt_reports_unknown_result(self):
        ruby = mock.Mock()
        request = CommandRequest(Command.DRAG_ON, 41, ("session", 3))
        ruby.take_commands.side_effect = [(request,), ()]
        ruby.voice_heard.return_value = (0, None)
        bridge = None

        def terminal(script, *arguments):
            nonlocal bridge
            self.assertEqual(script, terminal_session._OPEN)
            words = shlex.split(arguments[0])
            bridge = Path(words[words.index("--ruby-session") + 1])
            (bridge / "pid").write_text(str(os.getpid()))
            return "/dev/test"

        def wait(_seconds):
            self.assertEqual(CommandRequest.decode((bridge / "commands").read_text()), request)
            (bridge / "status").write_text("1")

        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(terminal_session, "_terminal", side_effect=terminal), \
                mock.patch.object(terminal_session.time, "sleep", side_effect=wait):
            root = Path(folder)
            self.assertEqual(terminal_session.run_terminal_session(
                ruby, root, root / "take", (), two_hand=False), 1)
        ruby.action_result.assert_called_once_with(
            41, "failed", "GestureLayer ended before I could verify that change.", {"gesture_layer": "unknown"})

    def test_the_workshop_takes_over_from_gesture_control_and_never_from_the_medical_layer(self):
        for running in ("control", "medical"):
            request = CommandRequest(Command.WORKSHOP, 9)
            ruby = mock.Mock(launch_request=None)
            ruby.take_commands.side_effect = [(request,)] + [()] * 9
            ruby.voice_heard.return_value = (0, None)
            ruby.gesture_status.return_value = {"vertical": running}
            bridge, sent = None, []

            def terminal(script, *arguments):
                nonlocal bridge
                if script is terminal_session._OPEN:
                    words = shlex.split(arguments[0])
                    bridge = Path(words[words.index("--ruby-session") + 1])
                    (bridge / "pid").write_text(str(os.getpid()))
                    return "/dev/test"
                return ""

            def wait(_seconds):
                sent.append((bridge / "commands").read_text())
                (bridge / "status").write_text("0")

            with tempfile.TemporaryDirectory() as folder, \
                    mock.patch.object(terminal_session, "_terminal", side_effect=terminal), \
                    mock.patch.object(terminal_session.time, "sleep", side_effect=wait):
                terminal_session.run_terminal_session(ruby, Path(folder), Path(folder) / "take", (), two_hand=False)
            if running == "control":
                self.assertEqual(sent[0], "STOP\n")
                ruby.ask_again.assert_called_once_with(request)
            else:
                self.assertEqual(CommandRequest.decode(sent[0]).command, Command.WORKSHOP)
                ruby.ask_again.assert_not_called()

    def test_nothing_of_the_workshop_is_said_after_it_has_closed(self):  # owner, 17 December 2026
        for asked_to_stop in (False, True):
            listener = RubyListener()
            listener._ready.set()
            speaking = listener._playback_cancel = threading.Event()
            listener._speaking = "The red led is lit."
            listener._turn = 4
            listener._commands.append(CommandRequest(Command.WORKSHOP_DO, 4, argument="[]"))
            if asked_to_stop:
                listener._commands.append(CommandRequest(Command.WORKSHOP_OFF, 4))

            def terminal(script, *arguments):
                if script is terminal_session._OPEN:
                    words = shlex.split(arguments[0])
                    self.bridge = Path(words[words.index("--ruby-session") + 1])
                    (self.bridge / "pid").write_text(str(os.getpid()))
                    return "/dev/test"
                return ""

            def wait(_seconds):
                with (self.bridge / "replies").open("a") as replies:
                    replies.write(json.dumps("The motor turns.") + "\n" + json.dumps(EMERGENCY_REPLY) + "\n")
                (self.bridge / "status").write_text("0")

            with tempfile.TemporaryDirectory() as folder, \
                    mock.patch.object(terminal_session, "_terminal", side_effect=terminal), \
                    mock.patch.object(terminal_session.time, "sleep", side_effect=wait):
                terminal_session.run_terminal_session(listener, Path(folder), Path(folder) / "take", (),
                                                      two_hand=False, vertical=Vertical.WORKSHOP)
            closed = ["The workshop is closed, sir."] if asked_to_stop else []
            self.assertEqual([reply.text for reply in listener._replies], [EMERGENCY_REPLY, *closed])
            self.assertTrue(speaking.is_set())
            self.assertFalse(listener._commands)

    def test_a_command_asked_again_opens_the_workshop(self):
        listener = RubyListener()
        listener._ready.set()
        listener.ask_again(CommandRequest(Command.WORKSHOP, 9, ("old", 3)))
        listener.wait_for_start()
        self.assertIs(listener.launch.vertical, Vertical.WORKSHOP)
        self.assertEqual(app.session_arguments("take", record=False, vertical=Vertical.WORKSHOP), [])

    def test_uncertain_stop_and_goodbye_still_run(self):
        listener = RubyListener()
        parser = CommandInterpreter(session=True)
        stop = {"text": "ruby kill the gesture control", "result": [
            {"word": "ruby", "conf": 0.9}, {"word": "kill", "conf": 0.4},
            {"word": "the", "conf": 0.9}, {"word": "gesture", "conf": 0.9},
            {"word": "control", "conf": 0.9}]}
        with listener._condition:
            request = listener._command_from_transcript(stop, 1, None, parser)
            self.assertEqual(request.command, Command.STOP)
            self.assertFalse(listener._replies)
            goodbye = {"text": "bye bye [unk] ruby", "result": [
                {"word": "bye", "conf": 0.42}, {"word": "bye", "conf": 0.42}, {"word": "ruby", "conf": 0.42}]}
            self.assertIs(listener._command_from_transcript(goodbye, 2, None, parser), Command.SLEEP)
            self.assertIsNone(listener._command_from_transcript(
                {"text": "ruby don't kill the gesture control"}, 3, None, parser))

    def test_bye_bye_ends_the_idle_session(self):
        voice = RubyListener()
        voice._ready.set()
        voice._commands.append(Command.SLEEP)
        with mock.patch.object(voice, "dismiss") as goodbye, mock.patch("builtins.print"):
            with self.assertRaises(RubyAsleep):
                voice.wait_for_start()
        goodbye.assert_called_once_with()

    def test_kill_while_idle_says_gesture_control_is_already_off(self):
        voice = RubyListener()
        voice._ready.set()
        voice._commands.extend((Command.STOP, Command.START))
        with mock.patch.object(voice, "speak") as speak, mock.patch("builtins.print"):
            self.assertFalse(voice.wait_for_start())
        speak.assert_called_once_with("Gesture control is already off, sir.")

    def test_bye_bye_stops_gesture_control_and_ends_ruby(self):
        ruby = mock.Mock()
        ruby.take_commands.side_effect = [(Command.SLEEP,), ()]
        ruby.voice_heard.return_value = (0, None)
        tty = "/dev/ttys-bye"
        bridge = title = None

        def terminal(script, *arguments):
            nonlocal bridge, title
            if script == terminal_session._OPEN:
                command, title = arguments
                words = shlex.split(command)
                bridge = Path(words[words.index("--ruby-session") + 1])
                (bridge / "pid").write_text(str(os.getpid()))
                return tty
            self.assertEqual(script, terminal_session._CLOSE)
            self.assertEqual(arguments, (tty, title))
            return "true"

        seen = {}

        def wait(_seconds):
            seen["commands"] = (bridge / "commands").read_text()
            if "STOP" in seen["commands"]:
                (bridge / "status").write_text("0")

        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(terminal_session, "_terminal", side_effect=terminal) as scripted, \
                mock.patch.object(terminal_session.time, "sleep", side_effect=wait):
            root = Path(folder)
            with self.assertRaises(RubyAsleep):
                terminal_session.run_terminal_session(ruby, root, root / "take", (), two_hand=False)
        self.assertEqual(scripted.call_count, 2)
        self.assertIn("STOP", seen["commands"])
        ruby.dismiss.assert_called_once_with()
        ruby.speak.assert_any_call("Gesture control is off, sir.")

    def test_lab_answers_while_idle_are_answered(self):
        voice = RubyListener()
        voice._ready.set()
        voice._commands.extend((Command.HELP, Command.OKAY, Command.CONFIRM, Command.START))
        with mock.patch.object(voice, "speak") as speak, mock.patch("builtins.print"):
            self.assertFalse(voice.wait_for_start())
        self.assertEqual(speak.call_args_list, [
            mock.call(EMERGENCY_REPLY), mock.call("Good to hear, sir."),
            mock.call("There's no alert waiting to send.")])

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
        # Play it with real threads: playback renders the next sentence on one.
        thread.call_args.kwargs["target"](*thread.call_args.kwargs["args"])
        # Every reply is now played sentence by sentence, each rendered ahead of time.
        self.assertEqual(listener._speaker.speak.call_args_list, [
            mock.call(sentence, listener._playback_cancel, listener._muted, on_start=mock.ANY,
                      audio=listener._speaker.render.return_value)
            for sentence in ("Yes, sir.", "Starting gesture control.")])

    def test_next_sentence_is_rendered_while_the_current_one_plays(self):
        listener = RubyListener()
        second_rendered = Event()
        played = []

        class Speaker:
            def render(self, text):
                if text == "Want to try a pinch?":
                    second_rendered.set()
                return (text, 24000)

            def speak(self, text, stop, muted, *, on_start=None, audio=None):
                if text == "It is easy, sir.":
                    second_rendered.wait(2)
                played.append((text, audio, second_rendered.is_set()))
                return True

        listener._speaker = Speaker()
        listener._speak(SpokenReply("It is easy, sir. Want to try a pinch?"), "", Event())
        self.assertEqual(played, [("It is easy, sir.", ("It is easy, sir.", 24000), True),
                                  ("Want to try a pinch?", ("Want to try a pinch?", 24000), True)])

    def test_ruby_ignores_ordinary_audio_while_playback_is_active(self):
        listener = RubyListener()
        stream = mock.Mock()
        playback = mock.Mock()
        playback.is_alive.return_value = True

        def read(_frames):
            if stream.read.call_count == 3:
                listener._stop.set()
            return b"\x00\x00", False

        stream.read.side_effect = read
        decoder = mock.Mock()
        decoder.AcceptWaveform.return_value = False
        with mock.patch.object(listener, "_play_reply", return_value=playback):
            listener._decode(stream, 48000, decoder)
        self.assertEqual(decoder.AcceptWaveform.call_count, 3)
        decoder.Result.assert_not_called()
        self.assertFalse(listener._commands)
        playback.join.assert_called_once_with(timeout=2)

    def test_bye_bye_is_heard_while_ruby_is_speaking(self):
        listener = RubyListener()
        stream = mock.Mock()
        playback = mock.Mock()
        playback.is_alive.return_value = True

        def read(_frames):
            if stream.read.call_count == 2:
                listener._stop.set()
            return b"\x00\x00", False

        stream.read.side_effect = read
        decoder = mock.Mock()
        decoder.AcceptWaveform.return_value = True
        decoder.Result.return_value = json.dumps({"text": "ruby bye bye"})
        with mock.patch.object(listener, "_play_reply", return_value=playback):
            listener._decode(stream, 48000, decoder)
        self.assertIn(Command.SLEEP, listener._commands)

    def test_ruby_stop_inside_her_own_sentence_stops_her_and_quiets_the_scan(self):
        """Owner, 8 December 2026: "Ruby speaks nonstop even when I say Ruby, stop." Her sentence says
        "stop the scan", so "stop" alone was taken for her echo; with her name beside it, it is his."""
        listener = RubyListener()
        listener._speaking = "Hold still. Say stop the scan to end it early."
        stream = mock.Mock()
        playback = mock.Mock()
        playback.is_alive.return_value = True

        def read(_frames):
            if stream.read.call_count == 2:
                listener._stop.set()
            return b"\x00\x00", False

        stream.read.side_effect = read
        decoder = mock.Mock()
        decoder.AcceptWaveform.return_value = True
        decoder.Result.return_value = json.dumps({"text": "hold still ruby stop say stop the scan"})
        with mock.patch.object(listener, "_play_reply", return_value=playback), mock.patch("builtins.print"), \
                mock.patch.object(listener, "interrupt") as interrupt:
            listener._decode(stream, 48000, decoder)
        interrupt.assert_called()
        self.assertEqual(set(listener._commands), {Command.HUSH})  # the session's scan holds its advice
        self.assertEqual(decoder.cut_s, _HUSH_WINDOW_S)  # written down every few seconds while she talks

    def test_ruby_wait_between_her_sentences_gets_no_reply(self):
        listener = RubyListener()
        stream = mock.Mock()

        def read(_frames):
            if stream.read.call_count == 2:
                listener._stop.set()
            return b"\x01\x00", False

        stream.read.side_effect = read
        decoder = mock.Mock()
        decoder.AcceptWaveform.return_value = True
        decoder.Result.return_value = json.dumps({"text": "Ruby, wait."})
        decoder.take_voice.return_value = None
        with mock.patch.object(listener, "_route") as route, mock.patch("builtins.print"):
            listener._decode(stream, 16000, decoder)
        route.assert_not_called()
        self.assertEqual(set(listener._commands), {Command.HUSH})

    def test_an_empty_sentence_is_not_routed(self):
        listener = RubyListener()
        stream = mock.Mock()

        def read(_frames):
            if stream.read.call_count == 2:
                listener._stop.set()
            return b"\x01\x00", False

        stream.read.side_effect = read
        decoder = mock.Mock()
        decoder.AcceptWaveform.return_value = True
        decoder.Result.return_value = json.dumps({"text": ""})
        with mock.patch.object(listener, "_route") as route, mock.patch("builtins.print") as printed:
            listener._decode(stream, 16000, decoder)
        route.assert_not_called()
        printed.assert_not_called()

    def test_her_own_sentence_is_not_a_stop_command(self):
        listener = RubyListener()
        listener._speaking = "Turning gesture control off."
        stream = mock.Mock()
        playback = mock.Mock()
        playback.is_alive.return_value = True

        def read(_frames):
            if stream.read.call_count == 2:
                listener._stop.set()
            return b"\x00\x00", False

        stream.read.side_effect = read
        decoder = mock.Mock()
        decoder.AcceptWaveform.return_value = True
        decoder.Result.return_value = json.dumps({"text": "turn gesture control off", "result": [
            {"word": word, "conf": 0.9} for word in ("turn", "gesture", "control", "off")]})
        with mock.patch.object(listener, "_play_reply", return_value=playback):
            listener._decode(stream, 48000, decoder)
        self.assertFalse(listener._commands)
        self.assertTrue(echoes_playback("turn gesture control off", listener._speaking))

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


class DialogueModel(unittest.TestCase):
    def test_without_a_dialogue_model_ruby_keeps_her_exact_phrases(self):
        listener = RubyListener()
        opened = mock.Mock(return_value=None)
        with mock.patch("gesture_control.ruby.open_dialogue_model", opened), mock.patch("builtins.print"):
            worker = threading.Thread(target=listener._model_loop, daemon=True)
            worker.start()
            with listener._condition:
                listener._turn = 1
                listener._pending_task = (1, "how are you", "how are you", True, [], {}, {})
                listener._condition.notify_all()
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline and listener._finished_task is None:
                time.sleep(0.01)
            listener._stop.set()
            with listener._condition:
                listener._condition.notify_all()
            worker.join(2)
        self.assertEqual(listener._finished_task[-1], None)
        opened.assert_called_once()



class StopTalking(unittest.TestCase):
    """Owner, 8 December 2026: she can be interrupted by voice, not only by Return."""

    def test_said_over_her_voice_it_stops_her_and_nothing_else(self):
        from gesture_control.ruby import exit_command, hush_command
        for text in ("Ruby, stop", "Ruby, wait", "Ruby, be quiet", "stop talking", "okay Ruby, hold on"):
            self.assertTrue(hush_command(text), text)
            self.assertIsNone(exit_command(text), text)  # gesture control keeps running

    def test_heard_inside_her_own_sentence_it_still_stops_her(self):
        """Over her voice the microphone hears her words and his together."""
        from gesture_control.ruby import hush_heard
        spoken = "Hold still. Say stop the scan to end it early."
        self.assertTrue(hush_heard("hold still say ruby stop the scan", spoken))
        self.assertTrue(hush_heard("to end it ruby wait early", spoken))
        self.assertTrue(hush_heard("stop talking", spoken))
        self.assertFalse(hush_heard("say stop the scan to end it early", spoken))  # only her own words
        self.assertFalse(hush_heard("ruby stop", "I'll say it: Ruby, stop."))  # her own sentence

    def test_ordinary_words_do_not_stop_her(self):
        from gesture_control.ruby import hush_command
        for text in ("stop", "wait", "Ruby, what is that", "stop gesture control", '"Ruby, stop" she said'):
            self.assertFalse(hush_command(text), text)


if __name__ == "__main__":
    unittest.main()
