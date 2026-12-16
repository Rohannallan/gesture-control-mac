"""The workshop when Ruby opened it: she hears and speaks, and it does what she passes on.

It stands where the workshop's own Voice does, so there is one microphone and one voice. Her folder for the session
carries both ways (terminal_session.py). Nothing is sent anywhere.
"""

import json
import time
from collections import deque

from gesture_control.config import WORKSHOP_TELL_S
from gesture_control.ruby import EMERGENCY_REPLY, Command
from gesture_control.terminal_session import SessionCommands, publish_gesture_status
from gesture_control.vertical import Vertical

_ELSEWHERE = "Close the workshop first, sir, then ask me again."
_UNTRACKED = {Command.HUSH, Command.QUIET, Command.URGENT, Command.SLEEP}  # she has dealt with these herself


class RubyVoice:
    def __init__(self, folder):
        self._session, self._waiting, self._asked = SessionCommands(folder), deque(), None
        self._line = None  # what she would say of it herself
        self._state, self._told = {}, float("-inf")
        self.closing = False  # she asked for the workshop to be closed, or is gone

    def tell(self, parts, models, hands, live, told):
        """What is on the bench, for her to know the words. `live`: the camera sends pictures.
        `told`: gives what her conversation model may know of it (Bench.told), and his own models' names."""
        state = {"session_id": self._session.folder.name, "revision": 0, "gesture_layer": "running",
                 "vertical": Vertical.WORKSHOP.value, "camera": "active" if live else "stalled",
                 "hands_detected": hands, "workshop": {"parts": parts, "models": models}}
        if state != self._state or time.monotonic() - self._told > WORKSHOP_TELL_S:
            self._state, self._told = state, time.monotonic()
            bench, own = told()
            publish_gesture_status(self._session.folder, {**state, "bench": bench, "own_models": own,
                                                          "updated_at": self._told})

    def next(self):
        """The next thing said: its ((command, what or None), ...), or None. `answered` comes after each."""
        self._waiting.extend(self._session.take_commands())
        while self._waiting and not self.closing:
            entry = self._waiting.popleft()
            command = getattr(entry, "command", entry)
            if command in (Command.STOP, Command.WORKSHOP_OFF):
                self.closing = True
            elif command is Command.WORKSHOP_DO:
                self._asked = entry
                asked = json.loads(entry.argument)
                self._line = asked["say"] if isinstance(asked, dict) else None
                return tuple(tuple(step) for step in (asked["steps"] if self._line is not None else asked))
            elif command in _UNTRACKED:
                continue
            else:
                text = {Command.HELP: EMERGENCY_REPLY, Command.OKAY: "Good to hear, sir.",
                        Command.WORKSHOP: "The workshop is already open, sir."}.get(command, _ELSEWHERE)
                if entry is command:
                    self.say(text)
                else:
                    self._session.reply_action(entry, "blocked", text, self._state)
        return None

    def answered(self, text, aloud, told=False):
        """`told`: `text` is something she could not know, a refusal or a hint, and goes before her own line."""
        said = text if told or aloud and self._line is None else self._line or ""
        self._session.reply_action(self._asked, "applied", said, self._state)

    def say(self, text):
        self._session.reply(text)

    def close(self):
        self._session.__exit__()
