"""Ask the trained Qwen adapter which GestureLayer command a transcript is.

The adapter runs in its own process, started with the Ruby Terminal and stopped
with it. A missing model or a failed reply leaves exact phrase matching in place.
"""

import json
import os
import select
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL_ROOT = Path.home() / "Library" / "Application Support" / "GestureLayer" / "ruby-intent" / "qwen-1.5b"
MODEL_CACHE = Path.home() / ".cache" / "huggingface" / "hub" / "models--mlx-community--Qwen2.5-1.5B-Instruct-4bit"
LABELS = {"START", "STOP", "TWO_HAND_ON", "TWO_HAND_OFF", "MOUSE_ON", "MOUSE_OFF",
          "CLICK_ON", "CLICK_OFF", "DRAG_ON", "DRAG_OFF", "REPORT", "STATUS", "SLEEP", "NONE"}


class QwenCommands:
    """One loaded adapter. `classify` returns a label, or None when the model cannot answer."""

    def __init__(self, python, script, adapter, model=None):
        self._python = str(python)
        self._script = str(script)
        self._adapter = str(adapter) if adapter is not None else "-"
        self._model = str(model) if model is not None else None
        self._process = None

    def start(self):
        arguments = [self._python, "-u", self._script, self._adapter]
        if self._model is not None:
            arguments.append(self._model)
        self._process = subprocess.Popen(
            arguments,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=None,
            text=True, cwd=ROOT, env={**os.environ, "PYTHONUNBUFFERED": "1",
                                       "HF_HUB_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1"},
        )
        # The 1.5B model can take longer than a short command to load on this Mac.
        ready = self._read(45)
        if ready != "ready":
            self.close()
            return False
        return True

    def classify(self, text):
        answer = self.reply(text)
        return None if answer is None else answer["label"]

    def running(self):
        return self._process is not None and self._process.poll() is None

    def reply(self, text, history=(), status=None, preferences=None, *, turn=None):
        process = self._process
        if process is None or process.poll() is not None or process.stdin is None:
            return None
        try:
            process.stdin.write(json.dumps({
                "text": text, "history": list(history)[-10:], "status": status or {},
                "preferences": preferences or {}, "turn": turn,
            }) + "\n")
            process.stdin.flush()
        except OSError:
            self.close()
            return None
        # A conversational reply is up to 144 tokens. Six seconds expired mid-answer,
        # killed the model, and the sentence became "I missed that."
        line = self._read(18)
        if not line:
            # The next request must never read a response from a timed-out turn.
            self.close()
            return None
        try:
            body = json.loads(line)
        except json.JSONDecodeError:
            return None
        if not isinstance(body, dict):
            return None
        label, speech = body.get("label"), body.get("say", "")
        if not isinstance(label, str) or label not in LABELS or not isinstance(speech, str):
            return None
        return {"say": speech, "label": label}

    def close(self):
        process, self._process = self._process, None
        if process is None:
            return
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        for stream in (process.stdin, process.stdout):
            if stream is not None:
                stream.close()

    def _read(self, timeout):
        stream = None if self._process is None else self._process.stdout
        if stream is None:
            return ""
        ready, _, _ = select.select([stream], [], [], timeout)
        if not ready:
            return ""
        return stream.readline().strip()


def local_model():
    if model := os.environ.get("RUBY_MODEL_PATH"):
        return Path(model).expanduser()
    try:
        revision = (MODEL_CACHE / "refs" / "main").read_text().strip()
    except OSError:
        return None
    return MODEL_CACHE / "snapshots" / revision


def open_qwen_commands():
    """Load a pinned local model and adapter, or keep Ruby on exact phrases."""
    python = MODEL_ROOT / "venv" / "bin" / "python"
    selected = os.environ.get("RUBY_ADAPTER_PATH")
    adapter = None if selected == "-" else Path(selected).expanduser() if selected else MODEL_ROOT / "adapter-pattern"
    model = local_model()
    script = ROOT / "experiments" / "ruby_qwen_serve.py"
    if (not python.is_file() or model is None or not (model / "config.json").is_file()
            or (adapter is not None and not (adapter / "adapters.safetensors").is_file())):
        return None
    commands = QwenCommands(python, script, adapter, model)
    return commands if commands.start() else None
