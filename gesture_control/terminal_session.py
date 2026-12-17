"""Run a GestureLayer session in its own macOS Terminal window."""

import dataclasses
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from gesture_control.ruby import Command, CommandRequest, RubyAsleep
from gesture_control.vertical import Vertical
from gesture_control.voice_id import VoiceCheck

_SPOKEN = {
    Vertical.CONTROL: ("Yes, sir. Starting gesture control.", "Gesture control is off, sir."),
    Vertical.MEDICAL: ("Yes, sir. Starting the medical layer.", "The medical layer is off, sir."),
    Vertical.COMBINED: ("Yes, sir. Starting gesture control and the medical layer.", "Gesture control is off, sir."),
    Vertical.LAB: ("Yes, sir. Opening the lab. Its alerts are simulated.", "The lab is closed, sir."),
    Vertical.WORKSHOP: ("Yes, sir. Opening the workshop.", "The workshop is closed, sir."),
}
_RUNNING = {"medical": "The medical layer is running.", "lab": "The lab is running.", "workshop": "The workshop is open."}


def spoken_off(vertical):
    """What Ruby says when a session in this vertical has closed."""
    return _SPOKEN[vertical][1]


def ends_session(command, vertical):
    """True when this command closes the whole camera session in the vertical that is running.

    Stopping one part of combined mode leaves the other part running.
    """
    if command is Command.STOP:
        return vertical != Vertical.COMBINED.value
    if command is Command.MEDICAL_OFF:
        return vertical == Vertical.MEDICAL.value
    if command is Command.LAB_OFF:
        return vertical == Vertical.LAB.value
    if command is Command.WORKSHOP_OFF:
        return vertical == Vertical.WORKSHOP.value
    return False

_OPEN = """
on run argv
    tell application id "com.apple.Terminal"
        set sessionTab to do script (item 1 of argv)
        set custom title of sessionTab to (item 2 of argv)
        set title displays custom title of sessionTab to true
        activate
        return tty of sessionTab
    end tell
end run
"""

_CLOSE = """
on run argv
    tell application id "com.apple.Terminal"
        repeat 20 times
            set found to false
            repeat with sessionWindow in windows
                if (count of tabs of sessionWindow) is 1 then
                    set sessionTab to tab 1 of sessionWindow
                    if tty of sessionTab is (item 1 of argv) and custom title of sessionTab is (item 2 of argv) then
                        if not busy of sessionTab then
                            close sessionWindow
                            return true
                        end if
                        set found to true
                    end if
                end if
            end repeat
            if not found then return false
            delay 0.1
        end repeat
        return false
    end tell
end run
"""

_WRAPPER = """#!/bin/bash
set -o pipefail
bridge=$1
shift
printf '%s\n' "$$" > "$bridge/pid.tmp"
/bin/mv "$bridge/pid.tmp" "$bridge/pid"
"$@" 2>&1 | /usr/bin/tee "$bridge/terminal.log"
status=$?
printf '%s\n' "$status" > "$bridge/status.tmp"
/bin/mv "$bridge/status.tmp" "$bridge/status"
exit "$status"
"""


class TerminalError(RuntimeError):
    pass


def _terminal(script, *args):
    try:
        result = subprocess.run(["/usr/bin/osascript", "-", *args], input=script,
                                text=True, capture_output=True, timeout=30, check=True)
    except subprocess.CalledProcessError as error:
        raise TerminalError(error.stderr.strip() or "Terminal rejected the request.") from error
    except (OSError, subprocess.TimeoutExpired) as error:
        raise TerminalError(str(error)) from error
    return result.stdout.strip()


def publish_gesture_status(folder, payload):
    """Atomically publish the controller state for Ruby."""
    path = Path(folder) / "status.json"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload), encoding="utf-8")
    temporary.replace(path)


class SessionCommands:
    """Read Ruby's local command file from the Terminal process."""

    def __init__(self, folder):
        self.folder = folder
        self.two_hand = (folder / "two-hand").exists()
        self.error = None
        self._commands = (folder / "commands").open(encoding="ascii")
        voices = folder / "voices"
        self._voices = voices.open(encoding="utf-8") if voices.exists() else None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._commands.close()
        if self._voices is not None:
            self._voices.close()

    def take_voices(self):
        """The VoiceChecks of the sentences Ruby heard since the last call, oldest first."""
        if self._voices is None:
            return ()
        return tuple(VoiceCheck(**json.loads(line)) for line in self._voices if line.endswith("\n"))

    def take_commands(self):
        if not self.folder.is_dir():
            return (Command.STOP,)
        return tuple(CommandRequest.decode(line) if line.startswith("{") else Command[line.strip()]
                     for line in self._commands)

    def reply(self, text):
        try:
            with (self.folder / "replies").open("a", encoding="utf-8") as replies:
                replies.write(json.dumps(text) + "\n")
        except FileNotFoundError:  # Ruby has already shut down.
            pass

    def reply_action(self, request, outcome, text, state):
        self.reply({"id": request.turn, "outcome": outcome, "say": text, "state": state})

    def mute_for_dictation(self, active):
        marker = self.folder / "dictating"
        if active:
            try:
                marker.touch()
            except FileNotFoundError:  # Ruby has already shut down.
                pass
        else:
            marker.unlink(missing_ok=True)


def _shell_alive(path):
    try:
        os.kill(int(path.read_text()), 0)
    except (ValueError, ProcessLookupError, FileNotFoundError):
        return False
    return True


def run_terminal_session(ruby, root, record_path, arguments, *, two_hand, vertical=Vertical.CONTROL):
    """Forward Ruby commands until the dedicated Terminal job exits."""
    folder = Path(tempfile.mkdtemp(prefix="gesturelayer-"))
    asleep = False
    launch = getattr(ruby, "launch_request", None)
    if not isinstance(launch, CommandRequest):
        launch = None
    stop_request = None
    awaiting = {}
    try:
        wrapper = folder / "session.sh"
        wrapper.write_text(_WRAPPER, encoding="utf-8")
        script = shlex.join(["/bin/bash", str(wrapper), str(folder), sys.executable, "-u", "-m",
                             "gesture_control.workshop" if vertical is Vertical.WORKSHOP else "gesture_control",
                             *arguments, "--ruby-session", str(folder)])
        title = f"GestureLayer — {record_path.name} ({folder.name.rsplit('-', 1)[-1]})"
        commands = folder / "commands"
        commands.touch()
        replies = folder / "replies"
        replies.touch()
        voices = folder / "voices"  # whose voice each sentence was, for the session (owner, 8 December 2026)
        voices.touch()
        voice_seq = ruby.voice_heard()[0]
        if two_hand:
            (folder / "two-hand").touch()
        tty = _terminal(_OPEN, f"cd {shlex.quote(str(root))} && {script}", title)
        if not tty.startswith("/dev/"):
            raise TerminalError("Terminal did not report the new session's TTY.")
        ruby.status_path = folder / "status.json"
        ruby.speak(_SPOKEN[vertical][0])
        status, pid = folder / "status", folder / "pid"
        deadline = time.monotonic() + 15
        stop_requested = muted = False
        try:
            with commands.open("a", encoding="ascii", buffering=1) as stream, \
                    replies.open(encoding="utf-8") as responses:
                def read_receipts():
                    for response in responses:
                        message = json.loads(response)
                        if isinstance(message, dict):
                            if awaiting.pop(message["id"], None) is not None:
                                ruby.action_result(message["id"], message["outcome"],
                                                   message["say"], message["state"])
                        else:
                            ruby.speak(message)

                while True:
                    read_receipts()
                    seq, heard = ruby.voice_heard()
                    if seq != voice_seq:
                        voice_seq = seq
                        if heard is not None:
                            with voices.open("a", encoding="utf-8") as stream_:
                                stream_.write(json.dumps(dataclasses.asdict(heard)) + "\n")
                    if status.exists():
                        read_receipts()
                        break
                    if launch is not None:
                        state = ruby.gesture_status()
                        if state.get("gesture_layer") == "running" and state.get("camera") == "active":
                            enabled = state.get("vertical") in _RUNNING or state.get("mouse_control") == "on"
                            text = _RUNNING.get(state.get("vertical"), "Gesture control is running.") if enabled else (
                                "The camera is running, but mouse control needs Accessibility.")
                            ruby.action_result(launch.turn, "applied" if enabled else "blocked", text, state)
                            launch = None
                    if pid.exists():
                        if not _shell_alive(pid):
                            break
                    elif time.monotonic() >= deadline:
                        raise TerminalError("The GestureLayer Terminal did not start.")
                    if not stop_requested:
                        dictating = (folder / "dictating").exists()
                        if dictating != muted:
                            ruby.mute_for_dictation(dictating)
                            muted = dictating
                        for entry in ruby.take_commands():
                            request = entry if isinstance(entry, CommandRequest) else None
                            command = request.command if request else entry
                            if command == Command.SLEEP:
                                stream.write(f"{Command.STOP.name}\n")
                                stop_requested = True
                                asleep = True
                                break
                            if command == Command.REPORT:
                                if request:
                                    ruby.review(record_path.parent, request.turn)
                                else:
                                    ruby.review(record_path.parent)
                                continue
                            if command == Command.STATUS:
                                if request:
                                    ruby.speak_status(request.turn)
                                else:
                                    ruby.speak_status()
                                continue
                            running = ruby.gesture_status().get("vertical", vertical.value)
                            if command is Command.WORKSHOP and running == Vertical.CONTROL.value:
                                # Both want the hands, so gesture control closes and she then opens the workshop.
                                # Nothing that watches over someone is ever closed for it.
                                ruby.ask_again(entry)
                                stream.write(f"{Command.STOP.name}\n")
                                stop_requested = True
                                break
                            stream.write((request.encode() if request else command.name) + "\n")
                            if request:
                                awaiting[request.turn] = request
                            if ends_session(command, running) and (request is None or request.expected is None):
                                stop_requested = True
                                stop_request = request
                                vertical = Vertical(running) if running in {item.value for item in Vertical} else vertical
                    if asleep:
                        break
                    time.sleep(0.05)
        finally:
            if not status.exists() and _shell_alive(pid):
                with commands.open("a", encoding="ascii") as stream:
                    stream.write(f"{Command.STOP.name}\n")
                for _ in range(100):
                    if status.exists() or not _shell_alive(pid):
                        break
                    time.sleep(0.05)
            if muted:
                ruby.mute_for_dictation(False)
            log = folder / "terminal.log"
            if log.exists():
                try:
                    record_path.mkdir(parents=True, exist_ok=True)
                    with log.open("rb") as source, (record_path / "terminal.log").open("xb") as destination:
                        shutil.copyfileobj(source, destination)
                except FileExistsError:
                    pass
                except OSError as error:
                    print(f"Ruby could not archive the GestureLayer Terminal log: {error}", flush=True)
            if stop_requested or (status.exists() and status.read_text().strip() == "0"):
                _terminal(_CLOSE, tty, title)
        if vertical is Vertical.WORKSHOP:
            ruby.leave_workshop()
            for request in awaiting.values():
                if request is not stop_request:
                    print(f"The workshop closed before it did: {request.argument}", flush=True)
            awaiting.clear()
        if asleep:
            ruby.speak(_SPOKEN[vertical][1])
            ruby.dismiss()
            raise RubyAsleep()
        result = int(status.read_text()) if status.exists() else None
        if launch is not None:
            ruby.action_result(launch.turn, "failed", "GestureLayer didn't finish starting.",
                               {"gesture_layer": "unknown"})
            launch = None
        if stop_request is not None:
            awaiting.pop(stop_request.turn, None)
            turn = None if vertical is Vertical.WORKSHOP else stop_request.turn  # leaving it ended every turn
            ruby.action_result(turn, "applied" if result == 0 else "failed",
                               _SPOKEN[vertical][1] if result == 0 else "GestureLayer ended with an error.",
                               {"gesture_layer": "stopped"})
        elif stop_requested and result == 0:
            ruby.speak(_SPOKEN[vertical][1])
        return result
    finally:
        ruby.status_path = None
        if launch is not None:
            ruby.action_result(launch.turn, "failed", "GestureLayer couldn't start.",
                               {"gesture_layer": "unknown"})
        for request in awaiting.values():
            ruby.action_result(request.turn, "failed", "GestureLayer ended before I could verify that change.",
                               {"gesture_layer": "unknown"})
        shutil.rmtree(folder, ignore_errors=True)
