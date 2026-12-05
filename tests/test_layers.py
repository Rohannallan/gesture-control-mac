"""HUD layers on command: the words, the model's labels, Ruby's routes and the app's receipt."""

import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest import mock

from gesture_control.app import gesture_status
from gesture_control.layers import LAYERS, PRESETS, Layers, describe, label_request, layer_request, model_labels
from gesture_control.openai_ruby import LABELS
from gesture_control.ruby import _NEEDS_CAMERA, Command, CommandInterpreter, CommandRequest, RubyListener
from v0_harness import OPEN, hand, run_v0, script

RUNNING = {"gesture_layer": "running", "session_id": "s1", "revision": 3}


class Words(unittest.TestCase):
    def test_layer_requests(self):
        for phrase, argument in (
            ("show the face mesh", "show:face"),
            ("show me my hands", "show:hands"),
            ("hide the profile card", "hide:profile"),
            ("turn off the hand mesh", "hide:hands"),
            ("face on", "show:face"),
            ("profile off", "hide:profile"),
            ("show everything", "show:all"),
            ("clear the screen", "hide:all"),
            ("switch to minimal view", "preset:minimal"),
            ("minimal mode", "preset:minimal"),
            ("standard", "preset:standard"),
            ("turn on the mannequin", "show:mannequin"),
            ("model view", "preset:model"),
            ("hologram mode", "preset:hologram"),
            ("surveillance mode", "show:surveillance"),
        ):
            self.assertEqual(layer_request(phrase), argument, phrase)

    def test_other_requests_are_not_layer_requests(self):
        for phrase in ("turn on mouse control", "turn on two hands", "show me how", "remember my face",
                       "who do you see", "turn off clicking", "all on", "start the medical layer"):
            self.assertIsNone(layer_request(phrase), phrase)

    def test_apply_says_whether_anything_changed(self):
        layers = Layers()
        self.assertFalse(layers.apply("show:face"))  # already showing
        self.assertTrue(layers.apply("hide:face"))
        self.assertNotIn("face", layers.shown())
        self.assertTrue(layers.apply("hide:all"))
        self.assertEqual(layers.shown(), frozenset())
        self.assertTrue(layers.apply("show:all"))
        self.assertEqual(layers.shown(), frozenset(LAYERS))
        self.assertTrue(layers.apply("preset:minimal"))
        self.assertEqual(layers.preset_name, "minimal")

    def test_receipts(self):
        self.assertEqual(describe("show:face"), "Face on, sir.")
        self.assertEqual(describe("hide:hands"), "Hands off, sir.")
        self.assertEqual(describe("preset:minimal"), "Minimal view, sir.")
        self.assertEqual(describe("hide:all"), "Nothing extra on screen, sir.")
        self.assertEqual(describe("show:mannequin"), "Measured body on, sir.")

    def test_every_display_label_is_one_the_model_may_use_and_maps_to_a_request(self):
        for label in model_labels():
            self.assertIn(label, LABELS)
            self.assertIsNotNone(label_request(label))
        self.assertEqual(label_request("SHOW_FACE"), "show:face")
        self.assertEqual(label_request("PRESET_CLEAR"), "preset:clear")
        self.assertIsNone(label_request("START"))
        self.assertIsNone(label_request("SHOW_NOTHING"))

    def test_ruby_is_told_what_is_showing(self):
        layers = Layers()
        layers.apply("hide:face")
        status = gesture_status(mock.Mock(two_hand=False, control=False, clicking=True, drag=False), 0, True,
                                mock.Mock(value="control"), "s1", 1, True, layers=layers)
        # "health" joined the standard preset with the health profile card (owner, 5 December 2026).
        self.assertEqual(status["display"], {"layers": ["hands", "health", "profile"], "preset": "custom"})

    def test_health_details_can_be_hidden_by_name_and_are_off_in_the_demo_presets(self):
        self.assertEqual(layer_request("hide health details"), "hide:health")
        self.assertEqual(layer_request("hide medical details"), "hide:health")
        presets = dict(PRESETS)
        self.assertIn("health", presets["standard"])
        self.assertTrue(all("health" not in presets[name] for name in ("demo", "scan", "hologram", "model")))


class RubyRoutes(unittest.TestCase):
    def route(self, listener, text, now=1.0, session=True):
        with listener._condition:
            return listener._command_from_transcript({"text": text}, now, None, CommandInterpreter(session=session))

    def test_an_exact_phrase_acts_at_once_in_a_session_without_her_name(self):
        listener = RubyListener()
        request = self.route(listener, "show the face mesh")
        self.assertEqual(request, CommandRequest(Command.LAYER, listener._turn, argument="show:face"))
        self.assertIsNone(listener._pending_task)  # not handed to the dialogue model

    def test_a_mention_or_a_negation_changes_nothing(self):
        listener = RubyListener()
        self.assertNotEqual(getattr(self.route(listener, "don't show the face mesh"), "command", None), Command.LAYER)
        self.assertIsNone(self.route(listener, "show the face mesh", session=False))  # not said to her

    def test_asked_through_the_model_it_is_done_without_a_question(self):
        listener = RubyListener()
        with listener._condition:
            listener._respond(listener._turn, "let me see the dots on my face", True, RUNNING,
                              {"say": "Showing your face.", "label": "SHOW_FACE"})
        self.assertEqual(list(listener._commands),
                         [CommandRequest(Command.LAYER, listener._turn, argument="show:face")])
        self.assertFalse(listener._replies)  # the controller's receipt is what she says

    def test_her_offer_needs_one_yes(self):
        listener = RubyListener()
        # Not a question of his: an ordinary question never starts an action (_guard_label).
        listener._respond(listener._turn, "i am sitting here working", True, RUNNING,
                          {"say": "You're upright. Want to see your profile card?", "label": "SHOW_PROFILE"})
        self.assertFalse(listener._commands)
        reply = listener._replies.popleft()
        listener._speaker = mock.Mock()
        listener._speaker.speak.return_value = True
        listener._speak(reply, listener._turn_text, Event())
        with mock.patch.object(listener, "gesture_status", return_value=RUNNING):
            request = self.route(listener, "yes", 2.0)
        self.assertEqual(request, CommandRequest(Command.LAYER, listener._turn, ("s1", 3), "show:profile"))

    def test_with_nothing_running_she_needs_the_camera(self):
        listener = RubyListener()
        listener._respond(listener._turn, "show my hands", True, {"gesture_layer": "stopped"},
                          {"say": "Showing your hands.", "label": "SHOW_HANDS"})
        self.assertFalse(listener._commands)
        self.assertEqual(listener._replies[-1].text, _NEEDS_CAMERA)


class InTheApp(unittest.TestCase):
    def test_a_layer_request_switches_the_hud_and_ruby_hears_the_receipt(self):
        with tempfile.TemporaryDirectory() as bridge:
            commands = Path(bridge) / "commands"
            commands.touch()

            def send(argument, turn):
                def write():
                    with commands.open("a", encoding="ascii") as stream:
                        stream.write(CommandRequest(Command.LAYER, turn, argument=argument).encode() + "\n")
                return write

            run_v0(script((8, hand(**OPEN))), argv=["--vertical", "combined", "--ruby-session", bridge], hud=True,
                   keys={1: send("hide:face", 7), 3: send("hide:face", 8), 5: send("preset:minimal", 9),
                         6: send("preset:model", 10)})  # the measured body, with nobody named
            replies = Path(bridge, "replies").read_text(encoding="utf-8")
        self.assertIn('"say": "Face off, sir."', replies)
        self.assertIn('"say": "It\'s already like that, sir."', replies)
        self.assertIn('"say": "Minimal view, sir."', replies)
        self.assertIn('"say": "Model view, sir."', replies)


if __name__ == "__main__":
    unittest.main()
