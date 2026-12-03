"""Ruby's conversation with OpenAI gpt-6.2-sol.

This is the only part of GestureLayer that uses the network. It is asked only for a
conversation turn: Ruby's words reach it after the wake word, exact commands, the
lessons and the yes/no answers have all been handled on the Mac. It is sent the
personality, the controller state, her preferences, the last ten turns and the new
words. Audio, camera frames, the medical layer and emergency notes never go through it.

The reply contract is Qwen 3.5's: the DO line first, then the speech, and the first
sentence is spoken early only after `DO: NONE`. The controller still confirms and runs
the label. Without a key, or without a connection, Ruby keeps her exact phrases.

The key is read from OPENAI_API_KEY, or from the macOS Keychain item named
KEYCHAIN_SERVICE. Responses are not stored by OpenAI (`store: false`).
"""

import json
import os
import subprocess
import urllib.error
import urllib.request

from experiments.ruby_qwen_serve import LABELS, model_messages
from gesture_control.qwen35_ruby import ORDER, early_sentence, reply_parts, spoken_history

MODEL = "gpt-6.2-sol"
URL = "https://api.openai.com/v1/responses"
KEYCHAIN_SERVICE = "GestureLayer Ruby OpenAI"
# gpt-6.2-sol refuses "none". Low keeps the thinking, which is billed as output, short.
EFFORT = "low"
# Reasoning tokens count against this, so it is far above a spoken reply.
MAX_OUTPUT_TOKENS = 2000
REPLY_S = 18.0  # the same wait Ruby gave Qwen for a whole reply


def api_key():
    """The OpenAI key, or "" when none is set up on this Mac."""
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if key:
        return key
    try:
        found = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"],
            capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return found.stdout.strip() if found.returncode == 0 else ""


class OpenAIRuby:
    """Same surface as QwenCommands: start, running, reply, close."""

    def __init__(self, key, opener=urllib.request.urlopen):
        self._key = key
        self._open = opener
        self._closed = False

    def start(self):
        return bool(self._key)

    def running(self):
        return bool(self._key) and not self._closed

    def close(self):
        self._closed = True

    def reply(self, text, history=(), status=None, preferences=None, *, turn=None, on_sentence=None):
        """{"say", "label"} (and "spoken" when a first sentence went out early), or None."""
        del turn
        messages = model_messages(text, spoken_history(history or ()), status, preferences)
        body = {
            "model": MODEL,
            "instructions": messages[0]["content"] + ORDER,
            "input": messages[1:],
            "stream": True,
            "store": False,
            "reasoning": {"effort": EFFORT},
            "text": {"verbosity": "low"},
            "max_output_tokens": MAX_OUTPUT_TOKENS,
            "prompt_cache_key": "ruby",
        }
        request = urllib.request.Request(
            URL, data=json.dumps(body).encode("utf-8"), method="POST",
            headers={"Authorization": f"Bearer {self._key}", "Content-Type": "application/json",
                     "Accept": "text/event-stream"})
        pieces = []
        spoken = None
        try:
            with self._open(request, timeout=REPLY_S) as stream:
                for event in _events(stream):
                    kind = event.get("type")
                    if kind == "response.output_text.delta":
                        pieces.append(str(event.get("delta") or ""))
                        sentence = early_sentence("".join(pieces))
                        if sentence and spoken is None and on_sentence is not None:
                            spoken = sentence
                            on_sentence(sentence)
                    elif kind in ("response.completed", "response.incomplete"):
                        break
                    elif kind in ("error", "response.failed"):
                        print("Ruby's OpenAI conversation returned an error.", flush=True)
                        return None
        except urllib.error.HTTPError as error:
            print(f"Ruby's OpenAI conversation was refused (HTTP {error.code}).", flush=True)
            return None
        except (urllib.error.URLError, OSError, ValueError):
            print("Ruby could not reach OpenAI. Exact phrases still work.", flush=True)
            return None
        say, label = reply_parts("".join(pieces))
        if not say and spoken:
            say = spoken
        if not say or label not in LABELS:
            return None
        answer = {"say": say, "label": label}
        if spoken:
            answer["spoken"] = spoken
        return answer


def _events(stream):
    """The JSON payload of each server-sent event."""
    for raw in stream:
        line = raw.decode("utf-8", "replace").strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            return
        try:
            event = json.loads(data)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            yield event


def open_dialogue_model():
    """OpenAI when a key is set up; otherwise the local Qwen model, as before."""
    key = api_key()
    if key:
        print(f"Ruby's conversation: OpenAI {MODEL}.", flush=True)
        return OpenAIRuby(key)
    from gesture_control.qwen_commands import open_qwen_commands

    print("No OpenAI key is set up. Ruby's conversation uses the local Qwen model.", flush=True)
    return open_qwen_commands()
