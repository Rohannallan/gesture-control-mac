"""Run Ruby's offline wake listener separately from her Terminal and the camera."""

import argparse
import json
import os
import plistlib
import select
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = Path.home() / "Applications" / "Ruby Wake.app"
STATE = Path.home() / "Library" / "Application Support" / "GestureLayer" / "ruby-wake"
BUNDLE_ID = "local.gesturelayer.ruby-wake"
PHRASES = (
    "ruby wake up", "wake up ruby",
    "time to wake up ruby", "ruby time to wake up",
    "it's time to wake up ruby", "ruby it's time to wake up",
    "it is time to wake up ruby", "ruby it is time to wake up",
    # Indian English Vosk has "wakey". Older US/UK small models wrote "wacky".
    "wakey wakey ruby", "ruby wakey wakey",
    "wacky wacky ruby", "ruby wacky wacky",
)
MIN_CONFIDENCE = 0.65
MAX_LEADING_NOISE_S = 0.15
# The small model often ends a result in the middle of the sentence.
PHRASE_WINDOW_S = 5.0
_CAPTURE_OPEN_S = 15.0
# Capture prints ALIVE while waiting. Missing that means the child is wedged.
_CAPTURE_HEARTBEAT_S = 10.0
_CAPTURE_IDLE_S = 35.0


def is_wake(result):
    return wake_rejection(result) is None


def _phrase_text(text):
    return " ".join(word for word in text.split() if word != "[unk]")


def _drop_edge_unknown(text, words):
    """Ignore a short unknown sound at either edge. A longer one can be a real word."""
    text_words = text.split()
    words = list(words)
    for index in (0, -1):
        if not text_words or text_words[index] != "[unk]":
            continue
        if not words or words[index].get("word") != "[unk]":
            return text, words
        start, end = words[index].get("start"), words[index].get("end")
        if start is None or end is None or not 0 <= end - start <= MAX_LEADING_NOISE_S:
            return text, words
        text_words.pop(index)
        words.pop(index)
    return " ".join(text_words), words


def wake_rejection(result):
    """Return the reason this completed Vosk utterance cannot launch Ruby."""
    text, words = _drop_edge_unknown(result.get("text", ""), result.get("result", ()))
    if not text or not words:
        return "no words decoded"
    if text not in PHRASES:
        return "not a complete recognized wake phrase"
    if any(word["conf"] < MIN_CONFIDENCE for word in words):
        return "low speech confidence"
    return None


def phrase_span(words):
    """A wake phrase these words form in order, or None. `[unk]` is ignored."""
    kept = [word for word in words if word.get("word") not in (None, "[unk]")]
    tokens = [word["word"] for word in kept]
    for phrase in sorted(PHRASES, key=lambda item: len(item.split()), reverse=True):
        parts = phrase.split()
        size = len(parts)
        if len(tokens) < size:
            continue
        for start in range(len(tokens) - size + 1):
            if tokens[start:start + size] != parts:
                continue
            span = kept[start:start + size]
            if all(word.get("conf", 0) >= MIN_CONFIDENCE for word in span):
                return phrase
    return None


def embeds_phrase(text):
    """True when a longer sentence mentions a wake phrase in order to refuse it."""
    words = [word for word in text.split() if word != "[unk]"]
    if not any(word in words for word in ("don't", "not", "yesterday", "if", "told")):
        return False
    for phrase in PHRASES:
        parts = phrase.split()
        size = len(parts)
        for start in range(len(words) - size + 1):
            if words[start:start + size] == parts and len(words) > size:
                return True
    return False


class MicrophoneChanged(Exception):
    """The default input changed while a stream was already open."""


def _accepted_phrase(result, recent):
    """The wake phrase in this result, or in the last few seconds of short pieces."""
    if is_wake(result):
        recent.clear()
        return _phrase_text(result.get("text", ""))
    text, words = _drop_edge_unknown(result.get("text", ""), result.get("result", ()))
    if embeds_phrase(text):
        recent.clear()
        return None
    if not text:
        return None
    now = time.monotonic()
    for word in words:
        if word.get("word") in (None, "[unk]"):
            continue
        recent.append((now, word))
    cutoff = now - PHRASE_WINDOW_S
    recent[:] = [item for item in recent if item[0] >= cutoff]
    phrase = phrase_span([word for _, word in recent])
    if phrase:
        recent.clear()
    return phrase


def _close_ruby_window(tty=""):
    """Close Ruby's Terminal once her process has exited."""
    tty_test = f'tty of sessionTab is "{tty}" or ' if tty.startswith("/dev/tty") else ""
    script = f"""
tell application id "com.apple.Terminal"
    repeat with sessionWindow in windows
        try
            if (count of tabs of sessionWindow) is 1 then
                set sessionTab to tab 1 of sessionWindow
                set windowName to name of sessionWindow
                if {tty_test}windowName is "Ruby" or custom title of sessionTab is "Ruby" then
                    if not busy of sessionTab then
                        close sessionWindow
                    end if
                end if
            end if
        end try
    end repeat
end tell
"""
    try:
        subprocess.run(["/usr/bin/osascript", "-e", script], check=False,
                       capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired):
        pass


def _process_tty(pid):
    """The controlling terminal of a process, ``??`` when it has none, or None if ps failed."""
    try:
        result = subprocess.run(
            ["ps", "-o", "tty=", "-p", str(pid)],
            check=False, capture_output=True, text=True, timeout=2,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or "??"


def _ruby_still_attached(pid):
    """False once Ruby's own terminal is gone. Terminal.app staying open does not count."""
    tty = _process_tty(pid)
    if tty is None:
        return _terminal_open()
    return tty not in {"", "??"}


def _terminal_open():
    """True when Terminal is running. A failure here must not stop a live Ruby."""
    try:
        result = subprocess.run(
            ["/usr/bin/osascript", "-e",
             'tell application "System Events" to (name of processes) contains "Terminal"'],
            check=False, capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return True
    return result.stdout.strip() == "true"


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def open_ruby():
    """Open Ruby in Terminal and wait until that process exits.

    Ask Terminal to run the script directly. If Terminal refuses the request, fall
    back to opening the command file, which needs no Automation permission.
    """
    with tempfile.TemporaryDirectory(prefix="ruby-terminal-", dir=STATE) as directory:
        folder = Path(directory)
        command, pid_file = folder / "Ruby.command", folder / "pid"
        log_file = STATE / "ruby-terminal.log"
        # Record Ruby's process, not this shell. The shell can exit while she still
        # holds the microphone, and the next wake then deadlocks inside Core Audio.
        command.write_text(
            "#!/bin/bash\n"
            "printf '\\033]0;Ruby\\007'\n"
            f"export RUBY_TERMINAL_DIR={shlex.quote(str(folder))}\n"
            f"cd {shlex.quote(str(ROOT))} || exit 1\n"
            f"{shlex.join([sys.executable, '-B', '-m', 'gesture_control', '--ruby', '--ruby-woken'])}"
            f" < /dev/tty > >(tee {shlex.quote(str(log_file))}) 2>&1 &\n"
            f"printf '%s\\n' \"$!\" > {shlex.quote(str(pid_file))}\n"
            "wait \"$!\"\n",
            encoding="utf-8",
        )
        command.chmod(0o700)
        # `quoted form of` is AppleScript's own shell quoting. A Python quote inside
        # the string is split by Terminal at the space in "Application Support".
        apple = (
            'tell application id "com.apple.Terminal"\n'
            f'  do script quoted form of {json.dumps(str(command))}\n'
            "  activate\n"
            "end tell\n"
        )
        try:
            subprocess.run(["/usr/bin/osascript", "-e", apple], check=True, timeout=20,
                           capture_output=True, text=True)
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            detail = getattr(error, "stderr", "") or error
            print(f"Ruby Wake could not control Terminal ({detail}). Opening the command file.", flush=True)
            subprocess.run(["/usr/bin/open", "-a", "Terminal", str(command)], check=True, timeout=15)
        deadline = time.monotonic() + 20
        while not (pid_file.exists() and (pid := pid_file.read_text().strip()).isdigit()):
            if time.monotonic() >= deadline:
                raise RuntimeError("Terminal did not start Ruby. Check the Ruby Terminal for a launch or permission prompt.")
            time.sleep(0.1)
        print("Ruby Terminal started. Wake listening is paused.", flush=True)
        started = time.monotonic()
        while _pid_alive(int(pid)):
            time.sleep(1.0)
            if not _ruby_still_attached(int(pid)):
                print("The Ruby Terminal closed. Wake listening is resuming.", flush=True)
                try:
                    os.kill(int(pid), signal.SIGTERM)
                except OSError:
                    pass
                break
        asleep = folder / "asleep"
        if asleep.is_file():
            tty = asleep.read_text(encoding="ascii", errors="replace").strip()
            for _ in range(12):
                _close_ruby_window(tty)
                time.sleep(0.25)
        if time.monotonic() - started < 3 and log_file.is_file():
            print("Ruby Terminal closed immediately:", flush=True)
            print(log_file.read_text(encoding="utf-8", errors="replace")[-1500:], flush=True)


_capture_proc = None


def _stop_capture(proc):
    """End a capture process. A stalled Core Audio open only yields to SIGKILL."""
    if proc is None or proc.poll() is not None:
        return
    proc.kill()
    try:
        proc.wait(timeout=2)
    except subprocess.TimeoutExpired:
        pass


def _capture_phrase():
    """Hear one wake phrase in a child process.

    The child owns the microphone and exits when the phrase arrives, which releases
    Core Audio. If opening the device stalls, the child is killed and the caller
    starts another one.
    """
    global _capture_proc
    # A text-mode pipe reads ahead into a buffer select cannot see, so the
    # listening line and the wake line would sit there until the process exits.
    proc = subprocess.Popen(
        [sys.executable, "-B", "-u", "-m", "gesture_control.ruby_wake", "capture"],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0,
        start_new_session=True,
    )
    _capture_proc = proc
    opened = False
    started = time.monotonic()
    last_line = time.monotonic()
    phrase = None
    pending = b""
    try:
        stream = proc.stdout.fileno()
        while True:
            ready, _, _ = select.select([stream], [], [], 0.5)
            if ready:
                chunk = os.read(stream, 4096)
                if not chunk:
                    break
                pending += chunk
                while b"\n" in pending:
                    raw, pending = pending.split(b"\n", 1)
                    line = raw.decode("utf-8", "replace")
                    last_line = time.monotonic()
                    if line == "ALIVE":
                        continue
                    if line.startswith("Ruby Wake is listening") or line.startswith("Wake pipeline:"):
                        opened = True
                    if line.startswith("WAKE "):
                        phrase = line.removeprefix("WAKE ").strip()
                        return phrase
                    print(line, flush=True)
            elif proc.poll() is not None:
                break
            elif not opened and time.monotonic() - started > _CAPTURE_OPEN_S:
                print("Ruby Wake microphone stalled. Listening again.", flush=True)
                break
            elif opened and time.monotonic() - last_line > _CAPTURE_IDLE_S:
                print("Ruby Wake capture went quiet. Listening again.", flush=True)
                break
        return phrase
    finally:
        _stop_capture(proc)
        _capture_proc = None


def capture():
    """Listen once and exit. Process exit is what releases the microphone."""
    from vosk import Model, SetLogLevel

    from gesture_control.pipelines import current
    from gesture_control.ruby import MODEL_PATH

    signal.signal(signal.SIGTERM, _finish)
    if not MODEL_PATH.is_dir():
        print(f"Wake word check needs the Vosk model at {MODEL_PATH}.", flush=True)
        return
    SetLogLevel(-1)
    model = Model(model_path=str(MODEL_PATH))
    pipeline = current()
    print("Wake pipeline: openWakeWord, then Vosk.", flush=True)
    print(f"Ruby Wake is listening on {pipeline.input_name()}.", flush=True)
    while True:
        try:
            audio = _wake_with_heartbeat(pipeline)
        except Exception as error:
            print(f"Ruby Wake {error}. Listening again.", flush=True)
            continue
        phrase = _confirm_phrase(model, audio)
        if phrase:
            print(f"Heard {phrase!r}.", flush=True)
            print(f"WAKE {phrase}", flush=True)
            os._exit(0)
        print("That sound was not a wake phrase. Still listening.", flush=True)


def _wake_with_heartbeat(pipeline):
    """Run openWakeWord and keep the parent alive while the score has not fired yet."""
    import threading

    box = {}
    failure = {}

    def run():
        try:
            box["audio"] = pipeline.wake(PHRASES)
        except Exception as error:
            failure["error"] = error

    thread = threading.Thread(target=run, name="ruby-wake-score", daemon=True)
    thread.start()
    while thread.is_alive():
        print("ALIVE", flush=True)
        thread.join(_CAPTURE_HEARTBEAT_S)
    if "error" in failure:
        raise failure["error"]
    return box["audio"]


def _wake_grammar():
    return json.dumps(["[unk]", *PHRASES])


def _confirm_phrase(model, audio):
    """The wake phrase in this lookback audio, or None when the words are something else.

    Only the openWakeWord buffer is decoded. Opening a second microphone here used to
    hang Core Audio and leave the capture child stuck until a force restart.
    """
    from vosk import KaldiRecognizer

    from gesture_control.ruby import MODEL_PATH, SPEECH_RATE

    grammar = _wake_grammar() if (MODEL_PATH / "graph" / "HCLr.fst").is_file() else None
    recognizer = KaldiRecognizer(model, SPEECH_RATE, grammar) if grammar else KaldiRecognizer(model, SPEECH_RATE)
    recognizer.SetWords(True)
    recent = []
    raw = audio.astype("int16").tobytes()
    frame = max(2, (SPEECH_RATE // 10) * 2)
    for index in range(0, len(raw), frame):
        heard = _phrase_from(recognizer, recent, raw[index:index + frame])
        if heard:
            return heard
    return _accepted_phrase(json.loads(recognizer.FinalResult()), recent)


def _phrase_from(recognizer, recent, pcm):
    from gesture_control.ruby import accept_waveform

    if not pcm or not accept_waveform(recognizer, pcm):
        return None
    return _accepted_phrase(json.loads(recognizer.Result()), recent)


def serve():
    import fcntl

    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE / "listener.lock").open("a+", encoding="ascii") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Ruby Wake is already running.", flush=True)
            return
        lock.seek(0)
        lock.truncate()
        lock.write(f"{os.getpid()}\n")
        lock.flush()
        while True:
            try:
                phrase = _capture_phrase()
            except (OSError, subprocess.SubprocessError, ValueError) as error:
                print(f"Ruby Wake mic error: {error}. Listening again.", flush=True)
                time.sleep(0.5)
                continue
            if not phrase:
                time.sleep(0.3)
                continue
            try:
                open_ruby()
            except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                print(f"Ruby Wake could not open Ruby: {error}", flush=True)


def install_app():
    info = APP / "Contents" / "Info.plist"
    if APP.exists():
        if not info.is_file() or plistlib.loads(info.read_bytes()).get("CFBundleIdentifier") != BUNDLE_ID:
            raise RuntimeError(f"Another app already exists at {APP}.")
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    launcher = APP / "Contents" / "MacOS" / "ruby-wake"
    launcher.parent.mkdir(parents=True, exist_ok=True)
    log = shlex.quote(str(STATE / "status.log"))
    launcher.write_text(
        f"#!/bin/bash\ncd {shlex.quote(str(ROOT))} || exit 1\n"
        f'{shlex.join([sys.executable, "-B", "-u", "-m", "gesture_control.ruby_wake", "listen"])}'
        f" > {log} 2>&1\n",
        encoding="utf-8",
    )
    launcher.chmod(0o755)
    info.write_bytes(plistlib.dumps({
        "CFBundleExecutable": "ruby-wake", "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleName": "Ruby Wake", "CFBundlePackageType": "APPL", "CFBundleVersion": "1",
        "LSUIElement": True,
        "NSMicrophoneUsageDescription": "Listen locally for Ruby’s wake phrase while her Terminal is closed.",
        "NSSpeechRecognitionUsageDescription": "Recognize the wake phrase on this Mac. Audio stays on the device.",
    }))
    subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", str(APP)], check=True, timeout=30)
    subprocess.run(["/usr/bin/open", str(APP)], check=True, timeout=15)
    print(f"Opened {APP}\nStatus log: {STATE / 'status.log'}", flush=True)


def stop():
    import fcntl

    path = STATE / "listener.lock"
    if path.exists():
        with path.open(encoding="ascii") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                pid = lock.read().strip()
                if pid.isdigit() and _pid_alive(int(pid)):
                    os.kill(int(pid), signal.SIGTERM)
                    print("Ruby Wake stopped.")
                    return
    print("Ruby Wake is already stopped.")


def _finish(signum, frame):
    _stop_capture(_capture_proc)
    raise SystemExit(0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "listen", "capture", "stop"))
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("The Terminal launcher currently supports macOS.")
    if args.action == "listen":
        signal.signal(signal.SIGTERM, _finish)
    try:
        {"install": install_app, "listen": serve, "capture": capture, "stop": stop}[args.action]()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Ruby Wake: {error}\n")


if __name__ == "__main__":
    main()
