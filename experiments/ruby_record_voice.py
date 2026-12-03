"""Record the owner saying Ruby's lines, for `ruby_voice_eval asr`.

For each line: press Return, say it, press Return. Type r and Return to redo the
last one, q and Return to stop early. Quiet clips record 3 seconds on their own.
Writes mono 16-bit WAV at 16 kHz and manifest.jsonl to recordings/ruby-voice/<time>/.
"""

import argparse
import json
import queue
import wave
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RATE = 16000
QUIET_S = 3.0
# (what to say, the exact words). An empty transcript is a quiet clip: any word heard is invented.
LINES = (
    ("Ruby, start gesture control.", "Ruby, start gesture control."),
    ("Ruby, kill the gesture control.", "Ruby, kill the gesture control."),
    ("Ruby, turn off the mouse control.", "Ruby, turn off the mouse control."),
    ("Ruby, turn on the mouse control.", "Ruby, turn on the mouse control."),
    ("Ruby, turn on the drag.", "Ruby, turn on the drag."),
    ("Ruby, turn off the drag.", "Ruby, turn off the drag."),
    ("Ruby, turn on clicking.", "Ruby, turn on clicking."),
    ("Ruby, turn off clicking.", "Ruby, turn off clicking."),
    ("Ruby, activate two hand mode.", "Ruby, activate two hand mode."),
    ("Ruby, deactivate two hand mode.", "Ruby, deactivate two hand mode."),
    ("Ruby, is clicking on?", "Ruby, is clicking on?"),
    ("Ruby, what mode am I in?", "Ruby, what mode am I in?"),
    ("Ruby, give me the analysis.", "Ruby, give me the analysis."),
    ("Ruby, start the medical layer.", "Ruby, start the medical layer."),
    ("Ruby, I need help.", "Ruby, I need help."),
    ("I am okay.", "I am okay."),
    ("Yes, do that.", "Yes, do that."),
    ("No, I changed my mind.", "No, I changed my mind."),
    ("Ruby, don't switch to one hand.", "Ruby, don't switch to one hand."),
    ("Ruby, would one hand be easier for this edit?", "Ruby, would one hand be easier for this edit?"),
    ("Ruby, what does drag do?", "Ruby, what does drag do?"),
    ("Make it shorter.", "Make it shorter."),
    ("Say this as if to a friend: I'll call you back in five minutes.", "I'll call you back in five minutes."),
    ("Bye bye, Ruby.", "Bye bye, Ruby."),
    ("Say it fast and casually: Ruby, turn off the drag.", "Ruby, turn off the drag."),
    ("Say it from further away, or turned aside: Ruby, turn on the mouse control.",
     "Ruby, turn on the mouse control."),
    ("(Stay silent.)", ""),
    ("(Stay silent, but type or click.)", ""),
    ("(Let ordinary room noise play: a fan, a video, people nearby.)", ""),
)


def record(sounddevice, until_return):
    """Mono int16 bytes from the microphone, until Return or for QUIET_S seconds."""
    blocks = queue.Queue()

    def callback(data, _frames, _time, status):
        if status:
            print(f"  (microphone: {status})", flush=True)
        blocks.put(bytes(data))

    with sounddevice.RawInputStream(samplerate=RATE, channels=1, dtype="int16", callback=callback):
        if until_return:
            input()
        else:
            sounddevice.sleep(int(QUIET_S * 1000))
    audio = bytearray()
    while not blocks.empty():
        audio.extend(blocks.get())
    return bytes(audio)


def save(path, audio):
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(RATE)
        output.writeframes(audio)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, help="folder for the clips (default: a new one in recordings/ruby-voice)")
    args = parser.parse_args()
    import sounddevice

    folder = args.out or ROOT / "recordings" / "ruby-voice" / datetime.now().strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True, exist_ok=True)
    print(f"Saving to {folder}\nUse your normal voice and distance from the Mac.\n", flush=True)
    rows = []
    index = 0
    while index < len(LINES):
        prompt, text = LINES[index]
        print(f"[{index + 1}/{len(LINES)}] {prompt}", flush=True)
        if text:
            answer = input("  Return to start (r redo last, q stop): ").strip().lower()
            if answer == "q":
                break
            if answer == "r" and rows:
                rows.pop()
                index -= 1
                continue
            print("  Recording. Return when you have finished.", flush=True)
            audio = record(sounddevice, until_return=True)
        else:
            input(f"  Return to record {QUIET_S:.0f} seconds: ")
            audio = record(sounddevice, until_return=False)
        name = f"{index + 1:02d}.wav"
        save(folder / name, audio)
        rows.append({"audio": name, "text": text})
        print(f"  Saved {name} ({len(audio) / 2 / RATE:.1f} s)\n", flush=True)
        index += 1
    with (folder / "manifest.jsonl").open("w", encoding="utf-8") as manifest:
        for row in rows:
            manifest.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"{len(rows)} clips. Compare the speech models with:\n"
          f"  .venv/bin/python -m experiments.ruby_voice_eval asr {folder / 'manifest.jsonl'} "
          f"--vosk models/vosk-model-en-in-0.5 --mlx-python .venv-ear/bin/python", flush=True)


if __name__ == "__main__":
    main()
