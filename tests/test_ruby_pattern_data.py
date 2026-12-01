"""The pattern set teaches every live command without training the challenge lines."""

import json
import unittest

from experiments.ruby_pattern_data import CHALLENGE, PROMPT_FILE, build
from experiments.ruby_qwen_serve import INSTRUCTION, LABELS


def _label(messages):
    return messages[-1]["content"].split("DO: ", 1)[-1].strip()


def _users(messages):
    return [message["content"].split("You: ", 1)[-1] for message in messages if message["role"] == "user"]


class PatternData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train, cls.valid, cls.challenge, _ = build()

    def test_challenge_lines_are_absent_from_training(self):
        trained = {user for messages in self.train + self.valid for user in _users(messages)}
        for user, _, _ in CHALLENGE:
            self.assertNotIn(user, trained)
        self.assertEqual(len(self.challenge), len(CHALLENGE))

    def test_every_live_label_is_in_the_training_split(self):
        present = {_label(messages) for messages in self.train}
        self.assertTrue(present <= set(LABELS))
        self.assertEqual(present, set(LABELS))

    def test_stop_is_repaired_and_the_readable_copy_is_not_a_source(self):
        stops = [messages for messages in self.train if _users(messages)[-1] == "Can you stop the gesture app?"]
        self.assertTrue(stops)
        self.assertEqual(_label(stops[0]), "STOP")
        self.assertIn("prompt_completion", PROMPT_FILE.name)
        self.assertTrue(all(messages[0]["content"] == INSTRUCTION for messages in self.train))

    def test_a_quotation_does_not_become_the_command_it_quotes(self):
        quoted = [messages for messages in self.train + self.valid if "checklist says" in _users(messages)[-1]]
        self.assertEqual({_label(messages) for messages in quoted}, {"NONE"})

    def test_rows_are_json_serializable(self):
        json.dumps(self.train[0])
        json.dumps(self.challenge[0])


if __name__ == "__main__":
    unittest.main()
