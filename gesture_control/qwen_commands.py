"""Ask the trained Qwen adapter which GestureLayer command a transcript is.

The adapter runs in its own process, started with the Ruby Terminal and stopped
with it. A missing model or a failed reply leaves exact phrase matching in place.
"""

import json
import os
import queue
import subprocess
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL_ROOT = Path.home() / "Library" / "Application Support" / "GestureLayer" / "ruby-intent" / "qwen-1.5b"
MODEL_CACHE = Path.home() / ".cache" / "huggingface" / "hub" / "models--mlx-community--Qwen2.5-1.5B-Instruct-4bit"
LABELS = {"START", "STOP", "TWO_HAND_ON", "TWO_HAND_OFF", "MOUSE_ON", "MOUSE_OFF",
          "CLICK_ON", "CLICK_OFF", "DRAG_ON", "DRAG_OFF", "REPORT", "STATUS", "SLEEP", "NONE"}


class ProcessLines:
    """A child's output lines, read on their own thread.

    select() on the pipe misses a line that readline() has already pulled into
    Python's buffer, so two lines written together left the second one waiting
    for the timeout.
    """

    def __init__(self, stream):
        self._queue = queue.Queue()
        threading.Thread(target=self._pump, args=(stream,), name="ruby-model-output", daemon=True).start()

    def _pump(self, stream):
        try:
            for line in stream:
                self._queue.put(line.strip())
        except (OSError, ValueError):  # The stream was closed with the process.
            pass
        self._queue.put("")

    def read(self, timeout):
        """The next line, or "" when the process ended or the timeout passed."""
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return ""


class QwenCommands:
    """One loaded adapter. `classify` returns a label, or None when the model cannot answer."""

    def __init__(self, python, script, adapter, model=None):
        self._python = str(python)
        self._script = str(script)
        self._adapter = str(adapter) if adapter is not None else "-"
        self._model = str(model) if model is not None else None
        self._process = None
        self._lines = None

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
        self._lines = ProcessLines(self._process.stdout)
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

    def reply(self, text, history=(), status=None, preferences=None, *, turn=None, on_sentence=None):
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
        spoken = None
        while True:
            line = self._read(18)
            if not line:
                self.close()
                return None
            try:
                body = json.loads(line)
            except json.JSONDecodeError:
                return None
            if not isinstance(body, dict):
                return None
            sentence = body.get("sentence")
            if isinstance(sentence, str) and sentence and spoken is None and on_sentence is not None:
                spoken = sentence
                on_sentence(sentence)
            if "label" not in body:
                continue
            label, speech = body.get("label"), body.get("say", "")
            if not isinstance(label, str) or label not in LABELS or not isinstance(speech, str):
                return None
            answer = {"say": speech, "label": label}
            if spoken:
                answer["spoken"] = spoken
            return answer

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
        return "" if self._process is None else self._lines.read(timeout)


def local_model():
    if model := os.environ.get("RUBY_MODEL_PATH"):
        return Path(model).expanduser()
    try:
        revision = (MODEL_CACHE / "refs" / "main").read_text().strip()
    except OSError:
        return None
    return MODEL_CACHE / "snapshots" / revision


class IntentParser:
    """LoRA intent JSON only. Set RUBY_INTENT_ADAPTER to a checkpoint directory."""

    def __init__(self, python, script, adapter):
        self._python = str(python)
        self._script = str(script)
        self._adapter = str(adapter)
        self._process = None
        self._lines = None

    def start(self):
        self._process = subprocess.Popen(
            [self._python, "-u", self._script, self._adapter],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=None,
            text=True, cwd=ROOT, env={**os.environ, "PYTHONUNBUFFERED": "1",
                                       "HF_HUB_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1"},
        )
        self._lines = ProcessLines(self._process.stdout)
        ready = self._read(60)
        if ready != "ready":
            self.close()
            return False
        return True

    def parse(self, text):
        process = self._process
        if process is None or process.poll() is not None or process.stdin is None:
            return None
        try:
            process.stdin.write(text.strip() + "\n")
            process.stdin.flush()
        except OSError:
            self.close()
            return None
        line = self._read(12)
        if not line:
            self.close()
            return None
        try:
            body = json.loads(line)
        except json.JSONDecodeError:
            return None
        return body if isinstance(body, dict) else None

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
        return "" if self._process is None else self._lines.read(timeout)


def open_intent_parser():
    """Optional Vosk mishear parser. Off unless RUBY_INTENT_ADAPTER points at a LoRA."""
    selected = os.environ.get("RUBY_INTENT_ADAPTER")
    if not selected:
        return None
    adapter = "-" if selected == "-" else str(Path(selected).expanduser())
    if adapter != "-" and not (Path(adapter) / "adapters.safetensors").is_file():
        return None
    qwen35 = ROOT / ".venv-qwen35" / "bin" / "python"
    script = ROOT / "gesture_control" / "qwen35_intent.py"
    if not qwen35.is_file() or not script.is_file():
        return None
    parser = IntentParser(qwen35, script, adapter)
    return parser if parser.start() else None


def open_qwen_commands():
    """Load Qwen 3.5 with Ruby's personality, or the 1.5B adapter if it is absent."""
    qwen35 = ROOT / ".venv-qwen35" / "bin" / "python"
    script35 = ROOT / "gesture_control" / "qwen35_ruby.py"
    if qwen35.is_file() and script35.is_file():
        commands = QwenCommands(qwen35, script35, "-", None)
        if commands.start():
            return commands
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
