"""The programs on the Arduinos of the electronics bench: made by the real compiler, and run on a simulated chip.

`arduino-cli` makes a program on a thread of its own, so nothing waits for it. The chip is avr8js (arduino_chip.mjs),
in a process beside this one; circuit.py says how long it runs and what volts are at its pins. A program can touch
nothing but that chip. Nothing here uses the network.
"""

import json
import os
import re
import subprocess
import tempfile
import threading
from collections import deque
from pathlib import Path

_CHIP = Path(__file__).with_name("arduino_chip.mjs")
SKETCHES = Path(__file__).with_name("sketches")
_HZ = 16_000_000
_BOARD = "arduino:avr:nano"
_MAKE_S = 120.0  # the first one on a Mac takes some seconds, the next ones a third of one
_LINES = 200  # of what a program wrote that are kept
MOST = 20_000  # letters in a program
# A program may not bring in files of the Mac: the compiler would put their words into what it says is wrong.
_OWN = re.compile(r"#\s*(?:include(?:_next)?|import)\s*+(?!<[\w.]+>|\"[\w.]+\")|\b(?:asm|__asm__|__asm|__has_embed)\b|"
                  r"#\s*(?:embed|pragma)|\?\?=")
_MISSING = {"arduino-cli": "The Arduino compiler is not installed. In Terminal: brew install arduino-cli, then "
                           "arduino-cli core install arduino:avr",
            "Servo": "The Servo library is not installed. In Terminal: arduino-cli lib install Servo",
            "node": "Node, which runs the chip, is not installed. In Terminal: brew install node"}


def sketches():
    """{name: source} of the programs that come with the bench."""
    return {path.stem: path.read_text(encoding="utf-8") for path in sorted(SKETCHES.glob("*.ino"))}


def made(source):
    """The machine code of a program, as Intel hex. Raises ValueError with what is wrong, in words."""
    if len(source) > MOST:
        raise ValueError("The program is too long")
    if _OWN.search(source.replace("\\\n", "")):
        raise ValueError("The program uses something that is not allowed here: only plain libraries, like <EEPROM.h>")
    with tempfile.TemporaryDirectory() as place:
        sketch = Path(place) / "sketch"
        sketch.mkdir()
        (sketch / "sketch.ino").write_text(source, encoding="utf-8")
        try:
            done = subprocess.run(
                ["arduino-cli", "compile", "-b", _BOARD, "--output-dir", str(Path(place) / "out"), str(sketch)],
                capture_output=True, text=True, timeout=_MAKE_S, check=False,
                env={**os.environ, "ARDUINO_UPDATER_ENABLE_NOTIFICATION": "false"})
        except FileNotFoundError as error:
            raise ValueError(_MISSING["arduino-cli"]) from error
        except subprocess.TimeoutExpired as error:
            raise ValueError("The compiler took too long") from error
        if done.returncode:
            raise ValueError(_wrong(done.stderr))
        return (Path(place) / "out" / "sketch.ino.hex").read_text(encoding="utf-8")


def _wrong(said):
    """The first thing that the compiler did not like."""
    if "Servo.h: No such" in said:
        return _MISSING["Servo"]
    if found := re.search(r"sketch\.ino:(\d+):\d+: (?:fatal )?error: (.+)", said):
        return f"Line {found[1]} of the program is wrong: {found[2]}"
    return _MISSING["arduino-cli"] if "not installed" in said else "The program cannot be made: " + (
        said.strip().splitlines() or ["no reason given"])[0]


class Boards:
    """The chips of the boards on one bench, by the board's name."""

    def __init__(self):
        self._made = {}  # source -> its machine code, or a ValueError
        self._making = set()
        self._runs = {}  # board -> the source of the program it has
        self._started = set()  # boards whose chip is under way
        self._told = {}  # board -> the source that was last told of
        self._process = None
        self.wrong = {}  # board -> what is wrong with the program it was last given
        self.trouble = None  # why no chip can run, if so
        self.serial = {}  # board -> deque of the lines that its program wrote, the last one not ended yet

    def want(self, programs):
        """{board: source} of what there is now. The words for what is new: a program is on its board, or is wrong."""
        news = []
        for board in self._runs.keys() - programs.keys():
            del self._runs[board]
            self._told.pop(board, None)
            self.wrong.pop(board, None)
            self.off(board)
        for board, source in programs.items():
            done = self._made.get(source)
            if done is None:
                if source not in self._making:
                    self._making.add(source)
                    threading.Thread(target=self._make, args=(source,), name="arduino-compiler", daemon=True).start()
                continue
            if self._told.get(board) == source:
                continue
            first, self._told[board] = board not in self._told, source
            self.wrong.pop(board, None)
            if isinstance(done, ValueError):
                self.wrong[board] = str(done)
                news.append(f"{done}. The {board} goes on with what it had" if board in self._runs else str(done))
                continue
            self._runs[board] = source
            self.off(board)
            if not first:
                news.append(f"The program is on the {board}, and starts from its beginning")
        return news

    def _make(self, source):
        try:
            self._made[source] = made(source)
        except ValueError as error:
            self._made[source] = error
        except OSError as error:
            self._made[source] = ValueError(f"The program cannot be made: {error}")
        self._making.discard(source)

    @property
    def making(self):
        return bool(self._making)

    def off(self, board):
        """Its chip has no power, or is held in reset: it starts from the beginning after that."""
        if board in self._started:
            self._started.discard(board)
            self.serial.pop(board, None)

    def run(self, board, seconds, volts, supply, sonars=()):
        """Lets a chip run. [how a pin is, the share of that time it was high, the microseconds of the last pulse that
        ended in it or None] for each, or None: nothing runs. `volts` are those at d0 to d13 and a0 to a7, over its
        ground. `sonars`: (the pin at trig, the one at echo, cm or None) of each distance sensor."""
        if board not in self._runs or self.trouble is not None:
            return None
        try:
            if board not in self._started:
                self._send({"name": board, "hex": self._made[self._runs[board]]})
                self._started.add(board)
                self.serial[board] = deque([""], maxlen=_LINES)
            self._send({"name": board, "cycles": seconds * _HZ, "volts": volts, "supply": supply,
                        "sonars": sonars})
            line = self._process.stdout.readline()
        except FileNotFoundError:
            self.trouble = _MISSING["node"]
            return None
        except BrokenPipeError:
            line = ""
        if not line:
            self.trouble = "The program that plays the Arduino's chip has stopped. Open the bench again"
            return None
        answer = json.loads(line)
        lines = self.serial[board]
        first, *more = answer["serial"].replace("\r", "").split("\n")
        lines[-1] = (lines[-1] + first)[-200:]
        lines.extend(one[-200:] for one in more)
        return answer["pins"]

    def _send(self, what):
        if self._process is None:
            self._process = subprocess.Popen(["node", str(_CHIP)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                             text=True)
        self._process.stdin.write(json.dumps(what) + "\n")
        self._process.stdin.flush()

    def close(self):
        if self._process is not None:
            self._process.kill()
            self._process.communicate()
            self._process = None
            self._started.clear()
