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
LABELS = {"START", "STOP", "TWO_HAND_ON", "TWO_HAND_OFF", "MOUSE_ON", "MOUSE_OFF",
          "CLICK_ON", "CLICK_OFF", "DRAG_ON", "DRAG_OFF", "REPORT", "STATUS", "SLEEP", "NONE"}


class QwenCommands:
    """One loaded adapter. `classify` returns a label, or None when the model cannot answer."""

    def __init__(self, python, script, adapter):
        self._python = str(python)
        self._script = str(script)
        self._adapter = str(adapter)
        self._process = None

    def start(self):
        self._process = subprocess.Popen(
            [self._python, "-u", self._script, self._adapter],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=None,
            text=True, cwd=ROOT, env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
        ready = self._read(120)
        if ready != "ready":
            self.close()
            return False
        return True

    def classify(self, text):
        answer = self.reply(text)
        return None if answer is None else answer["label"]

    def reply(self, text, history=(), status=None):
        process = self._process
        if process is None or process.poll() is not None or process.stdin is None:
            return None
        try:
            process.stdin.write(json.dumps({
                "text": text, "history": list(history)[-6:], "status": status or {},
            }) + "\n")
            process.stdin.flush()
        except OSError:
            return None
        line = self._read(30)
        if not line:
            return None
        try:
            body = json.loads(line)
        except json.JSONDecodeError:
            return None
        label = body.get("label")
        if label not in LABELS:
            label = "NONE"
        return {"say": body.get("say") or "", "label": label}

    def close(self):
        process, self._process = self._process, None
        if process is None:
            return
        for stream in (process.stdin, process.stdout):
            if stream is not None:
                stream.close()
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()

    def _read(self, timeout):
        stream = None if self._process is None else self._process.stdout
        if stream is None:
            return ""
        ready, _, _ = select.select([stream], [], [], timeout)
        if not ready:
            return ""
        return stream.readline().strip()


def open_qwen_commands():
    """Start the trained adapter when this Mac has it. None leaves Ruby on exact phrases."""
    python = MODEL_ROOT / "venv" / "bin" / "python"
    adapter = MODEL_ROOT / "adapter-pattern"
    script = ROOT / "experiments" / "ruby_qwen_serve.py"
    if not python.is_file() or not (adapter / "adapters.safetensors").is_file() or not script.is_file():
        return None
    commands = QwenCommands(python, script, adapter)
    if commands.start():
        return commands
    return None
