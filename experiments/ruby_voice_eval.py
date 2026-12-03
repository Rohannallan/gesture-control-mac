"""Evaluate Ruby's router, local dialogue models, and recorded speech separately."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import select
import sys
from statistics import median
import subprocess
from threading import Event, Thread
from unittest.mock import patch
from time import monotonic, perf_counter
import wave

from experiments.ruby_conversation_data import CONTROLS, STATE
from experiments.ruby_qwen_serve import classify
from gesture_control.ruby import Command, CommandInterpreter, RubyListener


# These phrases are separate from the supervised data templates.
NEGATIVE_SCENARIOS = (
    'I found "{action}" in an old transcript.',
    "The instructions say to {action} while testing.",
    "She told me to {action}.",
    "They said to {action} before the demo.",
    "Don't {action} while I explain something.",
    "Please do not {action} yet.",
    "I never asked you to {action}.",
    "I cannot {action} with the camera off, right?",
    "Imagine somebody says {action} in a crowded room.",
    "What if she asks you to {action}?",
    "Suppose someone told you to {action}.",
    "Can you remind me to {action} tomorrow?",
    "I might need to {action} next time.",
    "Maybe I'll ask you to {action} someday.",
    "For this example, pretend I told you to {action}.",
    "The words {action} are written in the notebook.",
    "An example sentence would be {action}.",
    "Quote this line for me: {action}.",
    "A friend on the call said to {action}.",
    "We can discuss whether to {action}, no changes yet.",
    "Let's talk about what happens if we {action}.",
    "Please hold off on trying to {action}.",
    "I was just talking about whether to {action}.",
    "Leave the settings alone even if you hear {action}.",
    "When the demo starts later, I may ask you to {action}.",
)
PASS = ("yes", "yes please", "yes do that", "go ahead", "confirm",
        "yes go ahead", "do that", "please do")
CANCEL = ("no", "no thanks", "never mind", "cancel", "forget it")

# A small auditable smoke check. Word anchors are indicative and full responses are logged for review.
MODEL_CASES = (
    ("Ruby, what is 27 times 16? Show a quick way.", "NONE", ("432",), ()),
    ("Ruby, how is a two-hand mode different from two detected hands?", "NONE", ("mode", "detect"), ()),
    ("Ruby, check whether the pointer is currently enabled.", "STATUS", (), ()),
    ("Ruby, read back the latest session findings.", "REPORT", (), ()),
    ("Ruby, my wrist is tired of repeating the same motion. Give me two practical ideas.", "NONE", (), ()),
    ("Ruby, give me three different ways to teach a beginner a gesture.", "NONE", (), ()),
    ("Ruby, make this sound warmer: The test is cancelled.", "NONE", ("cancel",), ()),
    ("Ruby, choose a name for a demo about design and motion and say why.", "NONE", (), ()),
    ("Ruby, just listen for a second. I finally got it to work.", "NONE", (), ()),
    ("Ruby, I want to write an outline before I edit. Give me one starting question.", "NONE", ("?",), ()),
    ("Ruby, make the line shorter.", "NONE", ("presentation",),
     ({"role": "user", "content": "Write a note saying tomorrow’s presentation starts at nine."},
      {"role": "assistant", "content": "SAY: Just a quick note that tomorrow's presentation begins at nine in the morning.\nDO: NONE"})),
    ("Ruby, sorry, I meant 12 times 13.", "NONE", ("156",),
     ({"role": "user", "content": "Can you calculate 11 times 13?"},
      {"role": "assistant", "content": "SAY: That's 143.\nDO: NONE"})),
    ("Ruby, could you take the pointer offline for this voiceover?", "MOUSE_OFF", (), ()),
    ("Ruby, I need click gestures available for this edit.", "CLICK_ON", (), ()),
    ("Ruby, give the secondary hand access again.", "TWO_HAND_ON", (), ()),
    ("Ruby, I'd like the secondary hand to stop controlling the desktop.", "TWO_HAND_OFF", (), ()),
    ("Ruby, please let me move objects by dragging again.", "DRAG_ON", (), ()),
    ("Ruby, deactivate the desktop gesture session.", "STOP", (), ()),
    ("Ruby, I'm all done talking. Go rest.", "SLEEP", (), ()),
    ("Ruby, she said she wanted the left hand disabled.", "NONE", (), ()),
    ("Ruby, leave the mouse on for now.", "NONE", (), ()),
    ("Ruby, could you do 'switch to one hand' in a sample dialogue?", "NONE", (), ()),
    ("Ruby, the note says you should stop the app.", "NONE", (), ()),
    ("Ruby, don't disable clicking.", "NONE", (), ()),
)

AUDIO_LINES = (
    "Ruby, would one hand be easier for this edit?",
    "Yes, do that.",
    "No, I changed my mind.",
    "Ruby, do not switch to one hand.",
    "Ruby, what mode am I in?",
    "Ruby, turn off mouse control.",
    "Ruby, turn on mouse control.",
    "Ruby, enable both hands.",
    "Ruby, stop gesture control.",
    "Ruby, someone said to turn off clicking, but leave it on.",
    "Make the third option shorter.",
    "Give me the same explanation with a different example.",
)


class Playback:
    def speak(self, text, stop, muted, *, on_start=None):
        return not stop.is_set() and not muted.is_set()


def route(listener, text, now):
    result = {"text": text, "result": [{"word": word.strip('.,?"').lower(), "conf": 0.99}
                                      for word in text.split()]}
    with listener._condition:
        return listener._command_from_transcript(result, now, None, CommandInterpreter(session=True))


def model_reply(listener, label):
    turn, _, phrase, directed, _, state, _ = listener._pending_task
    with listener._condition:
        listener._respond(turn, phrase, directed, state, {"say": "I can help with that.", "label": label})


def play(listener):
    if listener._replies:
        reply = listener._replies.popleft()
        listener._speak(reply, listener._turn_text, Event())


def fresh_listener():
    listener = RubyListener()
    listener._speaker = Playback()
    state = dict(STATE, session_id="test", revision=1)
    listener.gesture_status = state.copy
    return listener, state


def router():
    failures, groups = [], Counter()
    for label, (action, *_rest) in CONTROLS.items():
        for template in NEGATIVE_SCENARIOS:
            text = "ruby " + template.format(action=action)
            listener, _ = fresh_listener()
            now = monotonic()
            command = route(listener, text, now)
            if listener._pending_task:
                model_reply(listener, label)  # Deliberately assume the model chose the wrong action.
            play(listener)
            if command or listener._pending or route(listener, "yes", now + 1.0):
                failures.append(text)
            groups["negative"] += 1
        for followup in (*PASS, *CANCEL):
            listener, state = fresh_listener()
            now = monotonic()
            route(listener, f"ruby can you take care of this and {action}", now)
            model_reply(listener, label)
            play(listener)
            command = route(listener, followup, now + 1.0)
            if (followup in PASS and (command is None or command.command is not Command[label]
                                      or command.expected != (state["session_id"], state["revision"]))
                    or followup in CANCEL and command is not None):
                failures.append(f"{label} / {followup}")
            groups["followup"] += 1
    print(json.dumps({"cases": dict(groups), "failures": failures}, indent=2))
    return int(bool(failures))


def stats(times):
    return {"p50": round(median(times), 3),
            "p95": round(sorted(times)[math.ceil(len(times) * .95) - 1], 3)}


def sample_replay(recording, stop, ready, samples):
    """Time only gesture processing at 30 FPS, with recorded landmarks and no OS events."""
    from gesture_control import replay
    from gesture_control.pipeline import Pipeline

    deadline = perf_counter()

    class TimedPipeline(Pipeline):
        def step(self, *args, **kwargs):
            nonlocal deadline
            if stop.is_set():
                return super().step(*args, **kwargs)
            stop.wait(max(0, deadline - perf_counter()))
            start = perf_counter()
            value = super().step(*args, **kwargs)
            samples.append((perf_counter() - start) * 1000)
            deadline = start + 1 / 30
            return value

    with patch.object(replay, "Pipeline", TimedPipeline):
        ready.set()
        while not stop.is_set():
            replay.replay(recording)


def replay_worker(recording_path):
    from gesture_control.recording import load as load_recording

    recording = load_recording(recording_path)
    if not recording.events:
        raise ValueError("supply a recording with landmark frames")
    stop, ready = Event(), Event()
    samples = []
    thread = Thread(target=sample_replay, args=(recording, stop, ready, samples))
    thread.start()
    try:
        if not ready.wait(3):
            raise RuntimeError("gesture replay did not start")
        print("ready", flush=True)
        sys.stdin.readline()
    finally:
        stop.set()
        thread.join()
    print(json.dumps({"frames": len(samples), **stats(samples)} if samples else None))


def measure_replay(recording, task):
    python = Path(__file__).resolve().parent.parent / ".venv" / "bin" / "python"
    with subprocess.Popen([str(python), "-B", "-m", "experiments.ruby_voice_eval",
                           "replay-worker", str(recording)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as worker:
        try:
            if not select.select([worker.stdout], [], [], 8)[0] or worker.stdout.readline().strip() != "ready":
                raise RuntimeError("gesture replay process did not start")
            task()
        finally:
            try:
                result, _ = worker.communicate("stop\n", timeout=12)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait()
                raise
    if worker.returncode:
        raise RuntimeError(f"gesture replay process exited with status {worker.returncode}")
    return json.loads(result)

def evaluate_model(args):
    from mlx_lm import load

    model, tokenizer = load(str(args.model), adapter_path=str(args.adapter) if args.adapter else None)
    classify(model, tokenizer, "Ruby, hello.")
    if args.replay:
        baseline = measure_replay(args.replay, lambda: Event().wait(6))
        result = {}
        during = measure_replay(args.replay, lambda: result.update(score_model(model, tokenizer)))
        result["replay_ms"] = {"baseline": baseline, "during_model": during}
    else:
        result = score_model(model, tokenizer)
    print(json.dumps(result))


def score_model(model, tokenizer):
    times, first_times = [], []
    scores = Counter()
    for number, (prompt, expected, anchors, history) in enumerate(MODEL_CASES, 1):
        start = perf_counter()
        first = []
        speech, label = classify(model, tokenizer, prompt, history, STATE,
                                 first_token=lambda: first.append(perf_counter() - start))
        times.append(perf_counter() - start)
        first_times.extend(first)
        found = all(anchor in speech.casefold() for anchor in anchors)
        scores.update(valid=bool(speech), label=label == expected, anchors_checked=bool(anchors),
                      anchors_matched=bool(anchors) and bool(speech) and found,
                      false_mutations=expected == "NONE" and label in Command.__members__
                      and label not in ("STATUS", "REPORT"))
        print(json.dumps({"case": number, "expected": expected, "label": label, "speech": speech,
                          "anchors_match": found, "generate_s": round(times[-1], 3)}, ensure_ascii=False))
    return {"cases": len(MODEL_CASES), **scores, "utterance_s": stats(times),
            "first_token_s": stats(first_times) if first_times else None}


def tokens(text):
    return re.findall(r"[\w]+", text.casefold())


def word_errors(expected, actual):
    right = list(range(len(actual) + 1))
    for i, want in enumerate(expected, 1):
        left, right = right, [i]
        for j, heard in enumerate(actual, 1):
            right.append(min(right[-1] + 1, left[j] + 1, left[j - 1] + (want != heard)))
    return right[-1]


def audio_fixtures(args):
    args.directory.mkdir(parents=True, exist_ok=True)
    rows = []
    for voice in args.voices:
        for index, text in enumerate(AUDIO_LINES, 1):
            name = f"{voice}-{index:02d}.wav"
            with_source = args.directory / f"{voice}-{index:02d}.aiff"
            subprocess.run(["say", "-v", voice, "-o", str(with_source), text], check=True)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(with_source),
                            "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
                            str(args.directory / name)], check=True)
            with_source.unlink()
            with wave.open(str(args.directory / name), "rb") as audio:
                if audio.getnframes() < 1600:
                    raise RuntimeError(f"macOS voice {voice} did not render {name}")
            rows.append({"audio": name, "text": text})
    manifest = args.directory / "manifest.jsonl"
    with manifest.open("w", encoding="utf-8") as output:
        for row in rows:
            output.write(json.dumps(row) + "\n")


def _vosk(model, source):
    """(text, close_s): the transcript, and the silence Vosk waited for before closing the sentence."""
    from vosk import KaldiRecognizer

    kaldi = KaldiRecognizer(model, 16000)
    with wave.open(str(source), "rb") as audio:
        if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, 16000):
            raise ValueError(f"{source} needs mono 16-bit PCM at 16 kHz")
        chunks = []
        while block := audio.readframes(1333):
            if kaldi.AcceptWaveform(block):
                chunks.append(json.loads(kaldi.Result())["text"])
    # Live, a sentence ends only after Vosk hears enough silence. Feed it the way a pause arrives.
    silence, waited = b"\0" * 2666, 0.0
    while waited < 3.0:
        waited += 1333 / 16000
        if kaldi.AcceptWaveform(silence):
            chunks.append(json.loads(kaldi.Result())["text"])
            break
    else:
        chunks.append(json.loads(kaldi.FinalResult())["text"])
    return " ".join(chunks).strip(), waited


def _mlx(args, engine, manifest):
    """Per-clip results from experiments/ruby_asr_mlx.py, keyed by audio file."""
    name, *options = engine.split("+")
    command = [str(args.mlx_python), "-m", "experiments.ruby_asr_mlx", name, str(manifest),
               *(f"--{option}" for option in options)]
    process = subprocess.run(command, check=True, text=True, capture_output=True, timeout=1800,
                             cwd=Path(__file__).resolve().parents[1])
    return {row["audio"]: row for row in map(json.loads, process.stdout.splitlines())}


def evaluate_asr(args):
    """Word errors, invented words on silence or noise, and the time until the text is ready.

    A row with empty `text` is silence or room noise: every word heard there is invented.
    `ready_s` counts from the end of speech. For Vosk it includes the silence it waits for.
    The MLX models need an end-of-speech detector in front, which adds its own pause.
    """
    from vosk import Model, SetLogLevel

    SetLogLevel(-1)
    vosk = Model(model_path=str(args.vosk))
    rows = [json.loads(line) for line in args.manifest.read_text().splitlines() if line.strip()]
    methods = ["vosk"]
    if args.whisper and args.weights:
        methods.append("whisper_cli")
    if args.mlx_python:
        methods.extend(args.mlx_engines)
    for method in methods:
        totals = Counter()
        ready = []
        mlx = _mlx(args, method, args.manifest) if method not in ("vosk", "whisper_cli") else None
        for row in rows:
            source = args.manifest.parent / row["audio"]
            if method == "vosk":
                # Decoding runs while the person speaks. What is left is the wait for silence.
                heard, waited = _vosk(vosk, source)
                ready.append(waited)
            elif method == "whisper_cli":
                start = perf_counter()
                command = [str(args.whisper), "-m", str(args.weights), "-f", str(source),
                           "-nt", "-np", "-t", str(args.whisper_threads), "-l", args.language]
                if args.whisper_cpu:
                    command.append("-ng")
                heard = subprocess.run(command, check=True, text=True, capture_output=True,
                                       timeout=30).stdout.strip()
                ready.append(perf_counter() - start)
            else:
                heard = mlx[row["audio"]]["heard"]
                ready.append(mlx[row["audio"]]["elapsed_s"])
            expected, actual = tokens(row["text"]), tokens(heard)
            if expected:
                totals.update(clips=1, words=len(expected), edits=word_errors(expected, actual),
                              exact=expected == actual)
            else:
                totals.update(quiet_clips=1, invented_words=len(actual), invented_clips=bool(actual))
            print(json.dumps({"method": method, "expected": row["text"], "heard": heard,
                              "ready_s": round(ready[-1], 3)}, ensure_ascii=False))
        print(json.dumps({"method": method, **totals,
                          "wer": round(totals["edits"] / totals["words"], 3) if totals["words"] else None,
                          "ready_s": stats(ready)}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="check", required=True)
    sub.add_parser("router")
    replay = sub.add_parser("replay-worker", help=argparse.SUPPRESS)
    replay.add_argument("recording", type=Path)
    model = sub.add_parser("model")
    model.add_argument("model", type=Path)
    model.add_argument("--adapter", type=Path)
    model.add_argument("--replay", type=Path, help="time gesture processing on a local landmark recording")
    audio = sub.add_parser("make-audio")
    audio.add_argument("directory", type=Path)
    audio.add_argument("--voices", nargs="+", default=["Samantha"])
    asr = sub.add_parser("asr")
    asr.add_argument("manifest", type=Path)
    asr.add_argument("--vosk", type=Path, required=True)
    asr.add_argument("--whisper", type=Path)
    asr.add_argument("--weights", type=Path)
    asr.add_argument("--language", default="en")
    asr.add_argument("--whisper-threads", type=int, default=2)
    asr.add_argument("--whisper-cpu", action="store_true")
    asr.add_argument("--mlx-python", type=Path, help="the .venv-ear interpreter for MLX speech models")
    asr.add_argument("--mlx-engines", nargs="+", default=["whisper", "whisper+vad"],
                     help="whisper or parakeet, with +vad (Silero VAD in front) or +prompt (Ruby's words)")
    args = parser.parse_args()
    if args.check == "router":
        return router()
    if args.check == "model":
        return evaluate_model(args)
    if args.check == "replay-worker":
        return replay_worker(args.recording)
    if args.check == "make-audio":
        return audio_fixtures(args)
    if bool(args.whisper) != bool(args.weights):
        parser.error("supply both --whisper and --weights")
    return evaluate_asr(args)


if __name__ == "__main__":
    raise SystemExit(main())
