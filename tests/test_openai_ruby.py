"""Ruby's OpenAI conversation, against a recorded-shape event stream. No network is used."""

import io
import json
import unittest
import urllib.error
from unittest import mock

from gesture_control import openai_ruby
from gesture_control.openai_ruby import OpenAIRuby


def stream_of(*deltas, end="response.completed"):
    lines = [b"event: response.created\n", b'data: {"type": "response.created"}\n', b"\n"]
    for delta in deltas:
        lines.append(b"event: response.output_text.delta\n")
        lines.append(("data: " + json.dumps({"type": "response.output_text.delta", "delta": delta}) + "\n").encode())
        lines.append(b"\n")
    lines.append(("data: " + json.dumps({"type": end}) + "\n").encode())
    return io.BytesIO(b"".join(lines))


class Opener:
    """Stands in for urlopen and keeps the request it was given."""

    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append((request, timeout))
        if self.error is not None:
            raise self.error
        return self.response


class OpenAIRubyTest(unittest.TestCase):
    def test_a_reply_is_spoken_early_and_keeps_its_label(self):
        opener = Opener(stream_of("DO: NONE\n", "I'm doing well. ", "Want a status check?"))
        heard = []
        answer = OpenAIRuby("sk-test", opener).reply(
            "how are you", [{"role": "assistant", "content": "Hello.\nDO: NONE"}],
            {"gesture_layer": "running"}, {"brief": True}, on_sentence=heard.append)
        self.assertEqual(heard, ["I'm doing well."])
        self.assertEqual(answer, {"say": "I'm doing well. Want a status check?", "label": "NONE",
                                  "spoken": "I'm doing well."})

    def test_an_action_is_not_spoken_before_the_controller_confirms_it(self):
        heard = []
        answer = OpenAIRuby("sk-test", Opener(stream_of("DO: DRAG_OFF\n", "Turning drag off?"))).reply(
            "turn the drag off", on_sentence=heard.append)
        self.assertEqual(heard, [])
        self.assertEqual(answer["label"], "DRAG_OFF")

    def test_the_request_is_not_stored_and_carries_ruby_s_context(self):
        opener = Opener(stream_of("DO: NONE\n", "Sure."))
        OpenAIRuby("sk-test", opener).reply("hello", status={"drag": True})
        request, timeout = opener.requests[0]
        body = json.loads(request.data)
        self.assertEqual(request.full_url, "https://api.openai.com/v1/responses")
        self.assertEqual(request.get_header("Authorization"), "Bearer sk-test")
        self.assertEqual(body["model"], "gpt-6.2-sol")
        self.assertIs(body["store"], False)
        self.assertIs(body["stream"], True)
        self.assertEqual(body["reasoning"], {"effort": "low"})
        self.assertIn("Controller state", body["instructions"])
        self.assertIn("The first line is the action", body["instructions"])
        self.assertEqual(body["input"][-1], {"role": "user", "content": "hello"})
        self.assertEqual(timeout, openai_ruby.REPLY_S)

    def test_an_open_incident_reaches_the_conversation(self):
        opener = Opener(stream_of("DO: NONE\n", "I'm here."))
        incident = {"phase": "alert sent; delivery not confirmed", "noticed": "He asked me for help.", "reached": ["Ada"]}
        OpenAIRuby("sk-test", opener).reply("who did you tell", status={"incident": incident, "secret": 1})
        instructions = json.loads(opener.requests[0][0].data)["instructions"]
        self.assertIn('"reached": ["Ada"]', instructions)
        self.assertNotIn("secret", instructions)

    def test_watch_and_the_medical_layer_are_labels(self):
        for label in ("WATCH", "MEDICAL", "COMBINED"):
            answer = OpenAIRuby("sk-test", Opener(stream_of(f"DO: {label}\n", "Shall I?"))).reply("x")
            self.assertEqual(answer["label"], label)

    def test_an_unknown_label_is_not_acted_on(self):
        self.assertIsNone(OpenAIRuby("sk-test", Opener(stream_of("Sure.\nDO: OPEN_SAFARI"))).reply("x"))

    def test_a_refused_key_or_no_connection_leaves_the_exact_phrases(self):
        refused = urllib.error.HTTPError(openai_ruby.URL, 401, "Unauthorized", {}, None)
        for error in (refused, urllib.error.URLError("offline"), TimeoutError()):
            with mock.patch("builtins.print") as printed:
                self.assertIsNone(OpenAIRuby("sk-test", Opener(error=error)).reply("hello"))
            printed.assert_called_once()
            self.assertNotIn("sk-test", str(printed.call_args))

    def test_an_error_event_is_not_spoken(self):
        with mock.patch("builtins.print"):
            self.assertIsNone(OpenAIRuby("sk-test", Opener(stream_of("DO: NONE\n", end="error"))).reply("x"))

    def test_the_key_comes_from_the_environment_or_the_keychain(self):
        with mock.patch.dict("os.environ", {"OPENAI_API_KEY": " sk-env "}):
            self.assertEqual(openai_ruby.api_key(), "sk-env")
        found = mock.Mock(returncode=0, stdout="sk-keychain\n")
        with mock.patch.dict("os.environ", {}, clear=True), \
                mock.patch("gesture_control.openai_ruby.subprocess.run", return_value=found) as run:
            self.assertEqual(openai_ruby.api_key(), "sk-keychain")
        self.assertIn(openai_ruby.KEYCHAIN_SERVICE, run.call_args.args[0])
        with mock.patch.dict("os.environ", {}, clear=True), \
                mock.patch("gesture_control.openai_ruby.subprocess.run",
                           return_value=mock.Mock(returncode=44, stdout="")):
            self.assertEqual(openai_ruby.api_key(), "")

    def test_without_a_key_there_is_no_dialogue_model(self):
        with mock.patch("gesture_control.openai_ruby.api_key", return_value=""), \
                mock.patch("builtins.print") as printed:
            self.assertIsNone(openai_ruby.open_dialogue_model())
        self.assertIn("README", str(printed.call_args))
        with mock.patch("gesture_control.openai_ruby.api_key", return_value="sk-test"), \
                mock.patch("builtins.print"):
            self.assertIsInstance(openai_ruby.open_dialogue_model(), OpenAIRuby)


if __name__ == "__main__":
    unittest.main()
