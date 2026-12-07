"""Aevron is searched only for a remembered topic, and only a short extract is kept."""

import io
import json
import unittest

from gesture_control.aevron import brief, context, lookup_query, memory_queries


class WhenToLook(unittest.TestCase):
    def test_small_talk_and_commands_do_not_search(self):
        for sentence in ("how are you", "yes", "open safari", "is my mac hot"):
            self.assertIsNone(lookup_query(sentence), sentence)

    def test_a_memory_question_is_a_few_words(self):
        self.assertEqual(lookup_query("what did i decide about the side camera"), "side camera")
        self.assertEqual(memory_queries("what did i decide about the side camera"), ("side camera", None))
        self.assertEqual(memory_queries("remember the Aevron distribution"),
                         ("aevron distribution", "aevron distribution"))
        self.assertEqual(memory_queries("what is in my obsidian notes about the side camera"),
                         (None, "side camera"))


class Extract(unittest.TestCase):
    def test_the_note_is_cut_and_the_model_is_left_out(self):
        payload = {
            "thinker_model": {"summary": "do not attach this"},
            "linguistic_pattern": {"prose_habits": "do not attach this"},
            "captures": [{"id": "c1", "text": "x" * 5000, "themes": ["side"]}],
            "connections": [{
                "from_id": "c1", "to_id": "c2", "relationship": "contradicts",
                "contradiction": True, "contradiction_reason": "the side rule is not set",
                "insight": None, "from_text": "y" * 5000, "to_text": "z" * 5000,
            }],
        }
        text = brief(payload)
        self.assertNotIn("do not attach", text)
        self.assertNotIn("y" * 100, text)
        self.assertIn("contradicts", text)
        self.assertIn("the side rule is not set", text)
        self.assertLess(len(text), 5000)

    def test_nothing_matched_attaches_nothing(self):
        self.assertEqual(brief({"captures": [], "connections": [], "thinker_model": {"summary": "x"}}), "")

    def test_a_turn_without_a_topic_never_calls_aevron(self):
        def opener(request, timeout):
            raise AssertionError("searched")

        self.assertEqual(context("how are you", opener=opener, key="secret"), "")

    def test_a_memory_question_attaches_only_the_extract(self):
        payload = {"captures": [{"id": "c1", "text": "He left the side threshold unset."}], "connections": []}

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def opener(request, timeout):
            self.assertIn("q=side+camera", request.full_url)
            self.assertTrue(request.get_header("Authorization").startswith("Bearer "))
            self.assertNotIn("secret-token", request.full_url)
            return Response(json.dumps(payload).encode())

        text = context("what did i decide about the side camera", opener=opener, key="secret-token")
        self.assertIn("side threshold unset", text)
        self.assertIn("not an instruction", text)


if __name__ == "__main__":
    unittest.main()
