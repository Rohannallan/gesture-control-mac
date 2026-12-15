import io
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from gesture_control import ruby
from gesture_control.openai_ruby import OpenAIRuby
from gesture_control.whatsapp_chat import Chat, Message, WhatsApp
from gesture_control.whatsapp_reply import Request, requested, run_session


class ChatStore(unittest.TestCase):
    def setUp(self):
        space = self.enterContext(tempfile.TemporaryDirectory())
        home = Path(space)
        vault = home / "Vault"
        family = vault / "Family"
        family.mkdir(parents=True)
        (family / "family.json").write_text(json.dumps({"people": [
            {"name": "Friends Note", "to_rohan": "WhatsApp group", "nicknames": ["our friends"],
             "whatsapp_chat": "Weekend Crew"},
            {"name": "Ada", "to_rohan": "mother", "nicknames": ["Mum"]},
        ]}), encoding="utf-8")
        self.whatsapp = WhatsApp(home, vault)
        self.whatsapp.database.parent.mkdir(parents=True)
        connection = sqlite3.connect(self.whatsapp.database)
        self.addCleanup(connection.close)
        self.db = connection
        self.db.executescript("""
            CREATE TABLE ZWACHATSESSION (Z_PK, ZCONTACTJID, ZPARTNERNAME, ZLASTMESSAGEDATE, ZREMOVED);
            CREATE TABLE ZWAMESSAGE (Z_PK, ZCHATSESSION, ZISFROMME, ZPUSHNAME, ZTEXT, ZMESSAGEDATE, ZGROUPMEMBER);
            CREATE TABLE ZWAGROUPMEMBER (Z_PK, ZCONTACTNAME, ZFIRSTNAME);
            INSERT INTO ZWACHATSESSION VALUES
                (1, 'crew@g.us', 'Weekend Crew', 50, 0), (2, 'other@g.us', 'Another Crew', 60, 0),
                (3, 'ada@s.whatsapp.net', 'Ada', 30, 0), (4, 'lost@g.us', 'Lost Crew', 70, 1);
            INSERT INTO ZWAGROUPMEMBER VALUES (1, 'Bea', 'B');
            INSERT INTO ZWAMESSAGE VALUES
                (1, 1, 0, 'B', 'Can we meet?', 50, 1), (2, 2, 0, 'Bea', 'Other chat', 51, 1),
                (3, 1, 1, '', 'Yes', 55, NULL), (4, 1, 0, '', NULL, 56, NULL);
        """)

    def test_alias_role_and_exact_title_without_an_obsidian_note(self):
        self.assertEqual(self.whatsapp.resolve("my friend group"), [Chat("crew@g.us", "Weekend Crew")])
        self.assertEqual(self.whatsapp.resolve("Mum"), [Chat("ada@s.whatsapp.net", "Ada")])
        self.assertEqual(self.whatsapp.resolve("my mother"), self.whatsapp.resolve("Mum"))
        self.assertEqual(self.whatsapp.resolve("Another Crew"), [Chat("other@g.us", "Another Crew")])
        self.assertEqual(len(self.whatsapp.resolve("Crew")), 2)
        self.assertEqual(self.whatsapp.resolve("Lost Crew"), [])

    def test_an_explicit_group_alias_beats_the_generic_group_fallback(self):
        path = self.whatsapp.vault / "Family" / "family.json"
        data = json.loads(path.read_text())
        data["people"][0]["nicknames"].append("my friend group")
        data["people"].append({"name": "Another Crew", "to_rohan": "WhatsApp group"})
        path.write_text(json.dumps(data))
        self.assertEqual(self.whatsapp.resolve("my friend group"), [Chat("crew@g.us", "Weekend Crew")])
        self.assertEqual(len(self.whatsapp.resolve("our group")), 2)

    def test_stored_alias_survives_a_rename(self):
        chat = self.whatsapp.resolve("my friend group")[0]
        self.assertTrue(self.whatsapp.remember("my friend group", chat))
        self.db.execute("UPDATE ZWACHATSESSION SET ZPARTNERNAME = 'New Title' WHERE Z_PK = 1")
        self.db.commit()
        self.assertEqual(self.whatsapp.resolve("my friend group"), [Chat(chat.jid, "New Title")])

    def test_group_history_scopes_by_chat_id_and_reads_senders(self):
        chat = self.whatsapp.resolve("my friend group")[0]
        history = self.whatsapp.history(chat, 3)
        self.assertEqual([(msg.author, msg.text) for msg in history],
                         [("Bea", "Can we meet?"), ("You", "Yes"), ("A group member", "")])
        self.assertEqual(self.whatsapp.cursor(chat), 4)
        self.assertEqual([item.row for item in self.whatsapp.after(chat, 1, 3)], [3, 4])

    def test_latest_received_text_excludes_own_messages_and_attachments(self):
        chat = self.whatsapp.resolve("my friend group")[0]
        latest = self.whatsapp.history(chat, 1, incoming=True)
        self.assertEqual(latest[0].row, 4)
        last_text = self.whatsapp.history(chat, 1, incoming=True, text_only=True)
        self.assertEqual(last_text[0].row, 1)

    def test_send_checks_chat_again_after_opening(self):
        chat = self.whatsapp.resolve("my friend group")[0]
        def race(operation, *args):
            self.db.execute("INSERT INTO ZWAMESSAGE VALUES (5, 1, 1, '', 'I took over', 60, NULL)")
            self.db.commit()
            return "open"
        with mock.patch("gesture_control.whatsapp_chat._run_ui", side_effect=race) as ui:
            self.assertFalse(self.whatsapp.send(chat, "Ruby's draft", expected=4))
        self.assertEqual([call.args[0] for call in ui.call_args_list], ["open"])

    def test_duplicate_titles_cannot_be_sent_to_through_the_ui(self):
        chat = self.whatsapp.resolve("my friend group")[0]
        self.db.execute("UPDATE ZWACHATSESSION SET ZPARTNERNAME = 'Weekend Crew' WHERE Z_PK = 2")
        self.db.commit()
        with mock.patch("gesture_control.whatsapp_chat._run_ui") as ui:
            self.assertFalse(self.whatsapp.send(chat, "Ruby's draft", expected=4))
        ui.assert_not_called()


class SpokenChatCommands(unittest.TestCase):
    def setUp(self):
        self.listener = ruby.RubyListener()
        self.addCleanup(self.listener._renderer.shutdown)
        self.chat = Chat("crew@g.us", "Weekend Crew")
        self.listener._whatsapp = mock.Mock()
        self.listener._whatsapp.resolve.return_value = [self.chat]
        self.listener._whatsapp.cursor.return_value = 1
        self.listener._whatsapp.history.return_value = [Message(1, False, "Ada", "See you Saturday.")]
        self.parser = ruby.CommandInterpreter(session=True)

    def ask(self, sentence):
        with self.listener._condition:
            return self.listener._command_from_transcript({"text": sentence}, time.monotonic(), None, self.parser)

    def test_open_and_read_route_uses_the_same_chat_and_never_calls_the_model(self):
        model = mock.Mock()
        self.ask("Ruby, open my friend group on WhatsApp and read the latest message")
        self.listener._handle_whatsapp(self.listener._pending_task, model)
        self.assertEqual(self.listener._whatsapp.open.call_args.args, (self.chat,))
        self.listener._whatsapp.history.assert_called_once_with(self.chat, 1)
        self.assertEqual(self.listener._replies[-1].text, "From Weekend Crew. Ada: See you Saturday.")
        self.assertTrue(self.listener._replies[-1].private)
        self.assertEqual(model.mock_calls, [])
        self.ask("Ruby, read the last five messages")
        self.listener._handle_whatsapp(self.listener._pending_task, model)
        self.assertEqual(self.listener._whatsapp.history.call_args.args, (self.chat, 5))

    def test_an_ambiguous_spoken_alias_can_be_pinned_by_choice(self):
        other = Chat("other@g.us", "Other Crew")
        self.listener._whatsapp.resolve.return_value = [self.chat, other]
        self.ask("Ruby, open my friend group on WhatsApp")
        self.listener._handle_whatsapp(self.listener._pending_task, None)
        self.listener._whatsapp.open.assert_not_called()
        self.ask("Ruby, the second one")
        self.listener._handle_whatsapp(self.listener._pending_task, None)
        self.listener._whatsapp.remember.assert_called_once_with("my friend group", other)
        self.assertEqual(self.listener._whatsapp.open.call_args.args, (other,))

    def test_a_delegated_session_requires_its_own_confirmation(self):
        self.ask("Ruby, talk to my friend group about Saturday dinner for 15 minutes")
        self.listener._handle_whatsapp(self.listener._pending_task, mock.Mock())
        with mock.patch.object(self.listener, "_start_whatsapp") as start:
            self.ask("Ruby, yes")
            start.assert_not_called()
            self.ask("Ruby, start replying")
        self.assertEqual(start.call_args.args[:2], (self.chat, Request("session", "my friend group",
                                                                     topic="saturday dinner", greet=True)))

    def test_draft_proposes_exact_text_and_waits_for_directed_send(self):
        self.ask("Ruby, draft a reply to my friend group on WhatsApp")
        model = mock.Mock()
        model.whatsapp_reply.return_value = "reply", "See you then!"
        with mock.patch.object(self.listener._quiet, "wait", return_value=True):
            self.listener._handle_whatsapp(self.listener._pending_task, model)
        self.listener._whatsapp.send.assert_not_called()
        started = threading.Event()
        self.listener._whatsapp.send.side_effect = lambda *args, **kwargs: started.set()
        self.ask("Ruby, send this message")
        self.assertTrue(started.wait(1))
        self.assertEqual(self.listener._whatsapp.send.call_args.args, (self.chat, "See you then!"))

    def test_stop_command_cancels_active_session(self):
        self.listener._whatsapp_cancel = threading.Event()
        self.ask("Ruby, stop replying")
        self.assertTrue(self.listener._whatsapp_cancel.is_set())

    def test_spoken_variations_go_to_the_named_chat(self):
        cases = {
            "look for the latest reply on my friend group on WhatsApp": ("read", "my friend group", 1, True),
            "open my WhatsApp group": ("open", "my whatsapp group", 0, False),
            "I need you to draft the reply to the message I received on my friend group on WhatsApp":
                ("draft", "my friend group", 0, True),
            "check the latest message on my friend group on WhatsApp and draft a reply":
                ("draft", "my friend group", 1, True),
            "open Family and Friends on WhatsApp and read the last five messages":
                ("open", "family and friends", 5, False),
        }
        for wording, expected in cases.items():
            with self.subTest(wording=wording):
                self.ask("Ruby, " + wording)
                self.assertIsInstance(self.listener._pending_task, ruby.ChatTask)
                request = self.listener._pending_task.request
                self.assertEqual((request.kind, request.name, request.count, request.incoming), expected)

    def test_check_and_draft_reads_the_same_incoming_message_without_sending(self):
        self.ask("Ruby, check the latest message on my friend group on WhatsApp and draft a reply")
        model = mock.Mock()
        model.whatsapp_reply.return_value = "reply", "See you then!"
        with mock.patch.object(self.listener._quiet, "wait", return_value=True):
            self.listener._handle_whatsapp(self.listener._pending_task, model)
        message, = self.listener._whatsapp.history.return_value
        self.assertIn(message.text, self.listener._replies[0].text)
        model.whatsapp_reply.assert_called_once_with("", [message], [message], delegated=False)
        self.listener._whatsapp.send.assert_not_called()

    def test_read_follows_a_failed_open_using_the_local_store(self):
        self.listener._whatsapp.open.return_value = False
        self.ask("Ruby, open my friend group on WhatsApp and read the latest message")
        self.listener._handle_whatsapp(self.listener._pending_task, None)
        self.assertIn("couldn't open", self.listener._replies[0].text)
        self.assertIn("See you Saturday", self.listener._replies[-1].text)
        self.assertEqual(self.listener._whatsapp_chat, self.chat)

    def test_attachment_is_reported_before_the_previous_readable_reply(self):
        self.ask("Ruby, look for the latest reply in my friend group on WhatsApp")
        self.listener._whatsapp.history.side_effect = [
            [Message(2, False, "Ada", "")], [Message(1, False, "Bea", "Earlier text")],
        ]
        self.listener._handle_whatsapp(self.listener._pending_task, None)
        self.assertIn("latest reply", self.listener._replies[-1].text)
        self.assertIn("previous text message was from Bea: Earlier text", self.listener._replies[-1].text)

    def test_followup_draft_keeps_the_last_chat(self):
        self.ask("Ruby, open my friend group on WhatsApp")
        self.listener._handle_whatsapp(self.listener._pending_task, None)
        self.ask("Draft a reply to the text I received")
        self.assertEqual(self.listener._pending_task.request, Request("draft", incoming=True))

    def test_existing_inbox_and_other_app_commands_are_distinct(self):
        self.assertIsNone(requested("check my WhatsApp"))
        self.assertIsNone(requested("read my messages"))
        self.assertIsNone(requested("open WhatsApp"))
        self.assertIsNone(requested("draft a reply to Ada by email"))
        self.assertEqual(requested("talk to Ada about dinner for 61 minutes").kind, "duration")


class ReplyModel(unittest.TestCase):
    def test_only_chat_context_reaches_the_reply_model(self):
        answer = {"status": "completed", "output": [{"type": "message", "content": [{
            "type": "output_text", "text": '{"decision":"reply","text":"What time?"}',
        }]}]}
        call = mock.Mock(return_value=io.BytesIO(json.dumps(answer).encode()))
        model = OpenAIRuby("test", opener=call)
        message = Message(4, False, "Ada", "Dinner Saturday?")
        self.assertEqual(model.whatsapp_reply("dinner", [message], [message], delegated=True), ("reply", "What time?"))
        body = json.loads(call.call_args.args[0].data)
        self.assertFalse(body["store"])
        self.assertNotIn("tools", body)
        self.assertEqual(set(json.loads(body["input"])), {"owner_topic", "context", "new_messages"})

    def test_invalid_model_output_cannot_be_sent(self):
        invalid = {"status": "completed", "output": [{"type": "message", "content": [{
            "type": "output_text", "text": '{"decision":"reply","text":"Hi","recipient":"Someone else"}',
        }]}]}
        call = mock.Mock(return_value=io.BytesIO(json.dumps(invalid).encode()))
        model = OpenAIRuby("test", opener=call)
        self.assertIsNone(model.whatsapp_reply("dinner", [], [], delegated=True))


class Session(unittest.TestCase):
    def setUp(self):
        self.chat = Chat("crew@g.us", "Weekend Crew")
        self.now = 0
        self.rows = [Message(1, False, "Ada", "Previous message")]
        self.sent = []
        self.engine = mock.Mock()
        self.engine.cursor.side_effect = lambda chat: self.rows[-1].row
        self.engine.after.side_effect = lambda chat, cursor, cap: [row for row in self.rows if row.row > cursor][:cap]
        self.engine.history.side_effect = lambda chat, count: self.rows[-count:]
        self.engine.send.side_effect = self.send
        self.cancel = mock.Mock()
        self.cancel.is_set.return_value = False

    def send(self, chat, text, *, expected, stopped):
        self.assertEqual(chat, self.chat)
        self.assertEqual(expected, self.rows[-1].row)
        self.assertFalse(stopped())
        self.sent.append(text)
        self.rows.append(Message(expected + 1, True, "You", text))
        return True

    def run_session(self, next_rows, side_effect=None, greet=False):
        def wait(seconds):
            self.now += seconds
            if next_rows:
                author, text = next_rows.pop(0)
                self.rows.append(Message(self.rows[-1].row + 1, author == "You", author, text))
            elif not self.sent or self.now > len(self.sent) + 2:
                self.now = 60
            return False
        self.cancel.wait.side_effect = wait
        model = mock.Mock()
        if side_effect:
            model.whatsapp_reply.side_effect = side_effect
        else:
            model.whatsapp_reply.return_value = ("reply", "What time on Saturday?")
        request = Request("session", "my friend group", topic="dinner", minutes=1, greet=greet)
        return run_session(self.engine, self.chat, request, model, self.cancel, clock=lambda: self.now, tick=1)

    def test_ignores_old_messages_and_own_echo_and_replies_once_per_new_batch(self):
        result = self.run_session([("Ada", "Dinner Saturday?"), ("Bea", "What time?")])
        self.assertIn("ended", result)
        self.assertEqual(self.sent, ["Ruby here, Rohan's assistant. What time on Saturday?", "What time on Saturday?"])

    def test_other_outgoing_message_hands_back_control(self):
        result = self.run_session([("You", "I will take this")])
        self.assertIn("you replied", result)
        self.assertEqual(self.sent, [])

    def test_respects_a_pause_and_does_not_retry_an_uncertain_send(self):
        result = self.run_session([("Ada", "Can he transfer money?")], lambda *a, **k: ("pause", ""))
        self.assertIn("take over", result)
        self.assertEqual(self.sent, [])
        self.engine.send.side_effect = None
        self.engine.send.return_value = False
        result = self.run_session([("Ada", "Dinner Saturday?")])
        self.assertIn("couldn't verify", result)
        self.assertEqual(self.engine.send.call_count, 1)

    def test_stop_while_the_model_is_working_prevents_the_send(self):
        def cancel_model(*args, **kwargs):
            self.cancel.is_set.return_value = True
            return "reply", "I'll keep this to myself."
        self.assertEqual(self.run_session([("Ada", "Dinner Saturday?")], cancel_model), "")
        self.assertEqual(self.sent, [])

    def test_caps_a_delegated_conversation(self):
        result = self.run_session([("Ada", "Dinner?")] * 8, greet=True)
        self.assertIn("message limit", result)
        self.assertEqual(len(self.sent), 5)
