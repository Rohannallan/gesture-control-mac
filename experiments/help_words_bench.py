"""Help-words bench (plan P6): synthetic calls for help mixed into noise, written down by Whisper, matched.

    .venv/bin/python experiments/help_words_bench.py OUT_FOLDER [--noise FOLDER_OF_WAVS]

Voices: the Mac's Indian voices (Aman and Rishi, Indian English; Lekha, Hindi; Geeta, Telugu).
Each says calls for help, "I'm okay", and ordinary talk. Each clip is mixed into noise at 20, 10, 5
and 0 dB speech-to-noise: a crowd of the same voices talking over each other ("babble"), and every
WAV in --noise (real recordings of a gym, a classroom, a street, at 16 kHz mono). Whisper writes each
clip down twice: on its own guess of the language ("auto"), and told the site's language ("told").
help_words.heard then reads it. Reported per language, noise and loudness: calls for help caught,
"okay" caught, and ordinary talk wrongly read as either.
"""

import argparse
import json
import random
import subprocess
import sys
import tempfile
import wave
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from emergency.help_words import heard  # noqa: E402

RATE = 16000
VOICES = {"en": ("Aman", "Rishi"), "hi": ("Lekha",), "te": ("Geeta",)}
SAID = {
    "en": {"help": ("Help!", "Help me!", "Somebody help!", "Please help, call an ambulance!"),
           "okay": ("I'm okay.", "I am fine."),
           "talk": ("Pass me the water.", "Let's do ten more reps.", "Open your books to page five.",
                    "The bus is late again today.", "Where is the health club?", "Hello, how are you?",
                    "That was helpful.", "Hold the bar a little higher.")},
    "hi": {"help": ("बचाओ!", "मदद करो!", "कोई मदद करो!"),
           "okay": ("मैं ठीक हूँ।",),
           "talk": ("चलो चलते हैं।", "पानी दे दो।", "आज बहुत गर्मी है।", "बच्चे कहाँ हैं?", "मैडम आ गई।",
                    "मदर डेयरी से दूध लाओ।", "बस आ गई।")},
    "te": {"help": ("కాపాడండి!", "సహాయం చేయండి!", "రక్షించండి!"),
           "okay": ("నేను బాగున్నాను.",),
           "talk": ("ఎక్కడికి వెళ్తున్నావు?", "నీళ్ళు ఇవ్వు.", "ఈరోజు చాలా వేడిగా ఉంది.", "కాఫీ తాగండి.",
                     "పిల్లలు ఎక్కడ?", "సాయంత్రం కలుద్దాం.")},
}
SNRS = (None, 20, 10, 5, 0)  # None: clean
CLIP_S = 4.0


def speak(voice, text, folder):
    path = Path(folder) / f"say-{abs(hash((voice, text)))}.wav"
    if not path.exists():
        subprocess.run(["say", "-v", voice, "-o", str(path), "--file-format=WAVE", f"--data-format=LEI16@{RATE}", text],
                       check=True)
    with wave.open(str(path)) as clip:
        return np.frombuffer(clip.readframes(clip.getnframes()), np.int16).astype(np.float32) / 32768


def write(path, samples):
    with wave.open(str(path), "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(RATE)
        clip.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())


def babble(folder, length, rng):
    """A crowd: four ordinary sentences in different voices, over each other, repeated to `length`."""
    out = np.zeros(length, np.float32)
    talk = [(voice, text) for language, said in SAID.items() for voice in VOICES[language] for text in said["talk"]]
    for _ in range(4):
        voice, text = talk[rng.randrange(len(talk))]
        speech = speak(voice, text, folder)
        reps = np.tile(speech, length // len(speech) + 2)
        offset = rng.randrange(len(speech))
        out += reps[offset:offset + length]
    return out


def noise_from(path, length, rng):
    with wave.open(str(path)) as clip:
        if clip.getframerate() != RATE or clip.getnchannels() != 1:
            raise SystemExit(f"{path}: needs 16 kHz mono WAV")
        samples = np.frombuffer(clip.readframes(clip.getnframes()), np.int16).astype(np.float32) / 32768
    start = rng.randrange(max(1, len(samples) - length))
    return np.resize(samples[start:start + length], length)


def mix(speech, noise, snr):
    length = int(CLIP_S * RATE)
    clip = np.zeros(length, np.float32)
    start = (length - len(speech)) // 2 if len(speech) < length else 0
    clip[start:start + min(len(speech), length)] = speech[:length]
    if snr is None:
        return clip
    speech_rms = np.sqrt(np.mean(speech ** 2))
    noise = noise * (speech_rms / (np.sqrt(np.mean(noise ** 2)) + 1e-9)) / (10 ** (snr / 20))
    return clip + noise


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--noise", type=Path)
    parser.add_argument("--score-only", action="store_true", help="score the clips already written down")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(9)
    voices_dir = args.out / "voices"
    voices_dir.mkdir(exist_ok=True)
    noises = {"babble": None}
    if args.noise:
        noises.update({path.stem: path for path in sorted(args.noise.glob("*.wav"))})
    clips = []
    length = int(CLIP_S * RATE)
    listed, written = args.out / "clips.json", args.out / "written.json"
    if args.score_only:
        return score(json.loads(written.read_text(encoding="utf-8")), noises, args.out)
    for language, said in SAID.items():
        for voice in VOICES[language]:
            for meaning, texts in said.items():
                for text in texts:
                    speech = speak(voice, text, voices_dir)
                    for noise_name, path in noises.items():
                        for snr in SNRS:
                            if snr is None and noise_name != "babble":
                                continue
                            noise = babble(voices_dir, length, rng) if path is None else noise_from(path, length, rng)
                            name = f"{language}-{voice}-{meaning}-{len(clips)}-{noise_name}-{snr}.wav"
                            write(args.out / name, mix(speech, noise, snr))
                            for told in (None, language):
                                clips.append({"path": str(args.out / name), "language": told, "said": language,
                                              "meaning": meaning, "text_said": text, "noise": "clean" if snr is None else noise_name,
                                              "snr": snr})
    listed.write_text(json.dumps(clips, ensure_ascii=False))
    print(f"{len(clips)} clips to write down...", flush=True)
    subprocess.run([str(Path(__file__).resolve().parent.parent / ".venv-ear" / "bin" / "python"),
                    str(Path(__file__).resolve().parent / "whisper_batch.py"), str(listed), str(written)], check=True)
    score(json.loads(written.read_text(encoding="utf-8")), noises, args.out)


def score(results, noises, out):
    table = defaultdict(lambda: [0, 0])
    for clip in results:
        found = heard(clip["text"])
        got = found[0] if found else "nothing"
        right = got == clip["meaning"] if clip["meaning"] != "talk" else got == "nothing"
        key = (clip["said"], "told" if clip["language"] else "auto", clip["noise"], clip["snr"], clip["meaning"])
        table[key][0] += right
        table[key][1] += 1
    (out / "scored.json").write_text(json.dumps(
        [{"said": k[0], "whisper": k[1], "noise": k[2], "snr": k[3], "meaning": k[4], "right": v[0], "of": v[1]}
         for k, v in sorted(table.items(), key=str)], ensure_ascii=False, indent=1))
    print("language whisper noise  snr   help   okay   talk-not-misread")
    for said in SAID:
        for whisper in ("auto", "told"):
            for noise in ["clean"] + list(noises):
                for snr in SNRS:
                    if (snr is None) != (noise == "clean"):
                        continue
                    cells = [table.get((said, whisper, noise, snr, meaning)) for meaning in ("help", "okay", "talk")]
                    if not any(cells):
                        continue
                    print(f"{said:8} {whisper:7} {noise:6} {str(snr):5} " +
                          "  ".join(f"{c[0]:>2}/{c[1]:<2}" if c else "  -  " for c in cells))
    speeds = [clip["seconds"] for clip in results]
    print(f"Whisper: {np.median(speeds):.2f} s a clip in the middle, {max(speeds):.2f} s at most")


if __name__ == "__main__":
    main()
