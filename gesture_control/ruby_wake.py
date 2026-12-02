"""Run Ruby's offline wake listener separately from her Terminal and the camera."""

import argparse
import json
import os
import plistlib
import shlex
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from gesture_control.ruby import MODEL_PATH, SPEECH_RATE, accept_waveform, open_speech_input, resample_pcm

ROOT = Path(__file__).resolve().parent.parent
APP = Path.home() / "Applications" / "Ruby Wake.app"
STATE = Path.home() / "Library" / "Application Support" / "GestureLayer" / "ruby-wake"
BUNDLE_ID = "local.gesturelayer.ruby-wake"
PHRASES = (
    "ruby wake up", "wake up ruby",
    "time to wake up ruby", "ruby time to wake up",
    "it's time to wake up ruby", "ruby it's time to wake up",
    "it is time to wake up ruby", "ruby it is time to wake up",
    # The small model has no spelling "wakey". Those sounds come out as "wacky".
    "wacky wacky ruby", "ruby wacky wacky",
)
MIN_CONFIDENCE = 0.65
MAX_LEADING_NOISE_S = 0.15
# The small model often ends a result in the middle of the sentence.
PHRASE_WINDOW_S = 5.0
# Include partial and negative phrases so the restricted decoder has ways to reject them.
GRAMMAR = json.dumps([*PHRASES, "[unk]", "ruby", "wake up", "ruby [unk]", "[unk] ruby",
                      "don't say ruby wake up", "don't wake up ruby", "ruby don't wake up",
                      "time to wake up", "it's time to wake up", "it is time to wake up",
                      "i told ruby to wake up yesterday", "if i say wake up ruby it should respond",
                      *(f"[unk] {phrase}" for phrase in PHRASES),
                      *(f"{phrase} [unk]" for phrase in PHRASES)])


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


def listen_once(model, audio):
    from vosk import KaldiRecognizer

    chosen = audio.query_devices(kind="input")
    device_name = chosen["name"]
    decoder = KaldiRecognizer(model, SPEECH_RATE, GRAMMAR)
    decoder.SetWords(True)
    heard_audio = False
    deadline = time.monotonic() + 5
    stream, device_rate = open_speech_input(audio)
    stream.start()
    matched = False
    recent = []
    try:
        print(f'Ruby Wake is listening on {device_name}.', flush=True)
        while True:
            if audio.query_devices(kind="input")["name"] != device_name:
                print("Microphone changed. Listening again.", flush=True)
                raise MicrophoneChanged()
            buffer, overflowed = stream.read(max(1, device_rate // 12))
            data = resample_pcm(bytes(buffer), device_rate)
            if not heard_audio:
                heard_audio = any(data)
                if not heard_audio and time.monotonic() >= deadline:
                    raise RuntimeError("Microphone returned silence. Check Ruby Wake’s Microphone permission.")
            if overflowed:
                decoder.Reset()
                recent.clear()
                continue
            if accept_waveform(decoder, data):
                result = json.loads(decoder.Result())
                heard = _accepted_phrase(result, recent)
                if heard:
                    matched = True
                    print(f"Heard {heard!r}.", flush=True)
                    return
                if result.get("text"):
                    print(f"Heard {result['text']!r} — {wake_rejection(result)}", flush=True)
                continue
            partial = _phrase_text(json.loads(decoder.PartialResult()).get("partial", ""))
            if partial in PHRASES:
                matched = True
                print(f"Heard {partial!r}.", flush=True)
                return
    finally:
        # Closing the microphone on this thread can deadlock Core Audio. Release it
        # beside the listener so a recognized phrase can still open Terminal.
        threading.Thread(target=_close_stream, args=(stream,), daemon=True).start()
        if matched:
            time.sleep(0.2)


def _accepted_phrase(result, recent):
    """The wake phrase in this result, or in the last few seconds of short pieces."""
    if is_wake(result):
        recent.clear()
        return _phrase_text(result.get("text", ""))
    text, words = _drop_edge_unknown(result.get("text", ""), result.get("result", ()))
    if not text or embeds_phrase(text):
        recent.clear()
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


def _close_stream(stream):
    try:
        stream.abort()
    except Exception:
        pass
    try:
        stream.close()
    except Exception:
        pass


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
            time.sleep(0.25)
        if time.monotonic() - started < 3 and log_file.is_file():
            print("Ruby Terminal closed immediately:", flush=True)
            print(log_file.read_text(encoding="utf-8", errors="replace")[-1500:], flush=True)


def serve():
    import fcntl

    try:
        import sounddevice
        from vosk import Model, SetLogLevel
    except (ImportError, OSError) as error:
        raise RuntimeError(f"Install the voice dependencies from requirements.txt ({error}).") from error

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
        if not MODEL_PATH.is_dir():
            raise RuntimeError(f"Local speech model missing at {MODEL_PATH}.")
        SetLogLevel(-1)
        model = Model(model_path=str(MODEL_PATH))
        while True:
            try:
                listen_once(model, sounddevice)
            except MicrophoneChanged:
                continue
            except Exception as error:
                print(f"Ruby Wake mic error: {error}. Listening again.", flush=True)
                time.sleep(0.5)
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
    raise SystemExit(0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "listen", "stop"))
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("The Terminal launcher currently supports macOS.")
    if args.action == "listen":
        signal.signal(signal.SIGTERM, _finish)
    try:
        {"install": install_app, "listen": serve, "stop": stop}[args.action]()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Ruby Wake: {error}\n")


if __name__ == "__main__":
    main()
