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
import time
from pathlib import Path

from gesture_control.ruby import MODEL_PATH

ROOT = Path(__file__).resolve().parent.parent
APP = Path.home() / "Applications" / "Ruby Wake.app"
STATE = Path.home() / "Library" / "Application Support" / "GestureLayer" / "ruby-wake"
BUNDLE_ID = "local.gesturelayer.ruby-wake"
PHRASES = (
    "ruby wake up", "wake up ruby",
    "time to wake up ruby", "ruby time to wake up",
    "it's time to wake up ruby", "ruby it's time to wake up",
    "it is time to wake up ruby", "ruby it is time to wake up",
    "wakey wakey ruby", "ruby wakey wakey",
)
MIN_CONFIDENCE = 0.65
MAX_LEADING_NOISE_S = 0.09
# Include partial and negative phrases so the restricted decoder has ways to reject them.
GRAMMAR = json.dumps([*PHRASES, "[unk]", "ruby", "wake up", "ruby [unk]", "[unk] ruby",
                      "don't say ruby wake up", "don't wake up ruby", "ruby don't wake up",
                      "time to wake up", "it's time to wake up", "it is time to wake up",
                      "i told ruby to wake up yesterday", "if i say wake up ruby it should respond",
                      *(f"[unk] {phrase}" for phrase in PHRASES),
                      *(f"{phrase} [unk]" for phrase in PHRASES)])


def is_wake(result):
    return wake_rejection(result) is None


def wake_rejection(result):
    """Return the reason this completed Vosk utterance cannot launch Ruby."""
    text = result.get("text", "")
    words = result.get("result", ())
    # Vosk can mark the edge of an otherwise clean utterance as a brief unknown sound.
    if text.startswith("[unk] ") and words and words[0].get("word") == "[unk]":
        start, end = words[0].get("start"), words[0].get("end")
        if start is not None and end is not None and 0 <= end - start <= MAX_LEADING_NOISE_S:
            text, words = text.removeprefix("[unk] "), words[1:]
    if not text or not words:
        return "no words decoded"
    if text not in PHRASES:
        return "not a complete recognized wake phrase"
    if any(word["conf"] < MIN_CONFIDENCE for word in words):
        return "low speech confidence"
    return None


def listen_once(model, audio):
    from vosk import KaldiRecognizer

    rate = int(audio.query_devices(kind="input")["default_samplerate"])
    decoder = KaldiRecognizer(model, rate, GRAMMAR)
    decoder.SetWords(True)
    heard_audio = False
    deadline = time.monotonic() + 5
    with audio.RawInputStream(samplerate=rate, channels=1, dtype="int16") as stream:
        print('Ruby Wake is listening for “Ruby, wake up.”', flush=True)
        while True:
            buffer, overflowed = stream.read(rate // 12)
            data = bytes(buffer)
            if not heard_audio:
                heard_audio = any(data)
                if not heard_audio and time.monotonic() >= deadline:
                    raise RuntimeError("Microphone returned silence. Check Ruby Wake’s Microphone permission.")
            if overflowed:
                decoder.Reset()
            elif decoder.AcceptWaveform(data) and is_wake(json.loads(decoder.Result())):
                return


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def open_ruby():
    # Opening a local .command file starts Terminal through Launch Services. The helper
    # needs microphone access only, and Ruby retains Terminal's existing permissions.
    with tempfile.TemporaryDirectory(prefix="ruby-terminal-", dir=STATE) as directory:
        folder = Path(directory)
        command, pid_file = folder / "Ruby.command", folder / "pid"
        command.write_text(
            '#!/bin/bash\n'
            "printf '\\033]0;Ruby\\007'\n"
            f'cd {shlex.quote(str(ROOT))} || exit 1\n'
            f'printf "%s\\n" "$$" > {shlex.quote(str(pid_file))}\n'
            f'exec {shlex.join([sys.executable, "-B", "-m", "gesture_control", "--ruby", "--ruby-woken"])}\n',
            encoding="utf-8",
        )
        command.chmod(0o700)
        subprocess.run(["/usr/bin/open", "-a", "Terminal", str(command)], check=True, timeout=15)
        deadline = time.monotonic() + 30
        while not (pid_file.exists() and (pid := pid_file.read_text().strip()).isdigit()):
            if time.monotonic() >= deadline:
                raise RuntimeError("Terminal did not start Ruby. Check the Ruby Terminal for a launch or permission prompt.")
            time.sleep(0.1)
        print("Ruby Terminal started. Wake listening is paused.", flush=True)
        while _pid_alive(int(pid)):
            time.sleep(0.25)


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
            listen_once(model, sounddevice)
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
