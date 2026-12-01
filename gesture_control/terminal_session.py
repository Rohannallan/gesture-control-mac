"""Run a GestureLayer session in its own macOS Terminal window."""

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from gesture_control.ruby import Command, RubyAsleep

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


class SessionCommands:
    """Read Ruby's local command file from the Terminal process."""

    def __init__(self, folder):
        self.folder = folder
        self.two_hand = (folder / "two-hand").exists()
        self.error = None
        self._commands = (folder / "commands").open(encoding="ascii")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._commands.close()

    def take_commands(self):
        if not self.folder.is_dir():
            return (Command.STOP,)
        return tuple(Command[line.strip()] for line in self._commands)

    def reply(self, text):
        try:
            with (self.folder / "replies").open("a", encoding="utf-8") as replies:
                replies.write(json.dumps(text) + "\n")
        except FileNotFoundError:  # Ruby has already shut down.
            pass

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


def run_terminal_session(ruby, root, record_path, arguments, *, two_hand):
    """Forward Ruby commands until the dedicated Terminal job exits."""
    folder = Path(tempfile.mkdtemp(prefix="gesturelayer-"))
    leave_running = False
    try:
        wrapper = folder / "session.sh"
        wrapper.write_text(_WRAPPER, encoding="utf-8")
        script = shlex.join(["/bin/bash", str(wrapper), str(folder), sys.executable, "-u", "-m",
                             "gesture_control", *arguments, "--ruby-session", str(folder)])
        title = f"GestureLayer — {record_path.name} ({folder.name.rsplit('-', 1)[-1]})"
        commands = folder / "commands"
        commands.touch()
        replies = folder / "replies"
        replies.touch()
        if two_hand:
            (folder / "two-hand").touch()
        tty = _terminal(_OPEN, f"cd {shlex.quote(str(root))} && {script}", title)
        if not tty.startswith("/dev/"):
            raise TerminalError("Terminal did not report the new session's TTY.")
        ruby.status_path = folder / "status.json"
        ruby.speak("Yes, sir. Starting gesture control.")
        status, pid = folder / "status", folder / "pid"
        deadline = time.monotonic() + 15
        stop_requested = muted = False
        try:
            with commands.open("a", encoding="ascii", buffering=1) as stream, \
                    replies.open(encoding="utf-8") as responses:
                while not status.exists():
                    for response in responses:
                        ruby.speak(json.loads(response))
                    if pid.exists():
                        if not _shell_alive(pid):
                            break
                    elif time.monotonic() >= deadline:
                        raise TerminalError("The GestureLayer Terminal did not start.")
                    if not stop_requested and not leave_running:
                        dictating = (folder / "dictating").exists()
                        if dictating != muted:
                            ruby.mute_for_dictation(dictating)
                            muted = dictating
                        for command in ruby.take_commands():
                            if command == Command.SLEEP:
                                leave_running = True
                                break
                            if command == Command.REPORT:
                                ruby.review(record_path.parent)
                                continue
                            if command == Command.STATUS:
                                ruby.speak_status()
                                continue
                            stream.write(f"{command.name}\n")
                            if command == Command.STOP:
                                stop_requested = True
                    if leave_running:
                        break
                    time.sleep(0.05)
        finally:
            if not leave_running and not status.exists() and _shell_alive(pid):
                with commands.open("a", encoding="ascii") as stream:
                    stream.write(f"{Command.STOP.name}\n")
                for _ in range(100):
                    if status.exists() or not _shell_alive(pid):
                        break
                    time.sleep(0.05)
            if muted:
                ruby.mute_for_dictation(False)
            log = folder / "terminal.log"
            if log.exists() and not leave_running:
                try:
                    record_path.mkdir(parents=True, exist_ok=True)
                    with log.open("rb") as source, (record_path / "terminal.log").open("xb") as destination:
                        shutil.copyfileobj(source, destination)
                except FileExistsError:
                    pass
                except OSError as error:
                    print(f"Ruby could not archive the GestureLayer Terminal log: {error}", flush=True)
            if not leave_running and (stop_requested or (status.exists() and status.read_text().strip() == "0")):
                _terminal(_CLOSE, tty, title)
        if leave_running:
            ruby.dismiss()
            raise RubyAsleep()
        result = int(status.read_text()) if status.exists() else None
        if stop_requested and result == 0:
            ruby.speak("Gesture control is off, sir.")
        return result
    finally:
        if not leave_running:
            shutil.rmtree(folder, ignore_errors=True)
