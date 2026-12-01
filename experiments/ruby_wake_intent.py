"""Fit and evaluate a private text model for Ruby's wake requests."""

import argparse
import hashlib
import json
import re
import wave
from collections import Counter
from itertools import chain, repeat
from pathlib import Path

import numpy as np

from experiments.ruby_intent import features, folds_for, scores_for, vectorize


WAKE = "RUBY_WAKE"
NO_WAKE = "RUBY_NO_WAKE"
COMPOUND = "wake_and_command"
ACTIONS = {"START", "STOP", "TWO_HAND_ON", "TWO_HAND_OFF"}
SECTIONS = {"direct", "natural", "jarvis", "casual", "hinglish", COMPOUND, "no_wake"}


def read_examples(text):
    section = None
    rows = []
    for line_number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            if section not in SECTIONS:
                raise ValueError(f"Unsupported section at line {line_number}")
            continue
        if section is None:
            raise ValueError(f"Missing section for line {line_number}")
        intent = NO_WAKE if section == "no_wake" else WAKE
        behavior = NO_WAKE if intent == NO_WAKE else "WAKE_ONLY"
        if section == COMPOUND:
            action, text = line.split("|", 1)
            if action not in ACTIONS:
                raise ValueError(f"Unsupported action at line {line_number}")
            behavior, line = f"WAKE+{action}", text
        rows.append(dict(line=line_number, section=section, text=line, intent=intent, behavior=behavior))
    return rows


def words(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold().replace("’", "").replace("'", "")))


def train(source, output):
    raw = source.read_bytes()
    rows = read_examples(raw.decode("utf-8"))
    normalized = [words(row["text"]) for row in rows]
    if len(set(normalized)) < 5 or len({row["intent"] for row in rows}) != 2 or not all(normalized):
        raise ValueError("Provide at least five distinct utterances and examples of both wake and no-wake")
    examples = [features(text) for text in normalized]
    # Keep equivalent utterances in one fold even when the name appears at a different position.
    keys = [" ".join(token for token in text.split() if token != "ruby") for text in normalized]
    intents, behaviors = (sorted({row[key] for row in rows}) for key in ("intent", "behavior"))
    predictions = []
    for number, held in enumerate(folds_for(rows, keys), 1):
        excluded = set(held)
        training = [i for i in range(len(rows)) if i not in excluded]
        _, _, scores = scores_for([rows[i] for i in training], [examples[i] for i in training],
                                  [examples[i] for i in held], intents, behaviors)
        for i, score in zip(held, scores):
            predictions.append({**rows[i], "fold": number,
                                "predicted_intent": intents[score[:len(intents)].argmax()],
                                "predicted_behavior": behaviors[score[len(intents):].argmax()]})
    compound = [row for row in predictions if row["section"] == COMPOUND]
    metrics = dict(dataset_sha256=hashlib.sha256(raw).hexdigest(), examples=len(rows),
                   by_section=dict(Counter(row["section"] for row in rows)), folds=5,
                   wake_misses=sum(row["intent"] == WAKE and row["predicted_intent"] == NO_WAKE
                                   for row in predictions),
                   false_wakes=sum(row["intent"] == NO_WAKE and row["predicted_intent"] == WAKE
                                   for row in predictions),
                   compound_correct=sum(row["behavior"] == row["predicted_behavior"] for row in compound))
    vocabulary, weights, _ = scores_for(rows, examples, [], intents, behaviors)
    output.mkdir(parents=True, exist_ok=False)
    np.savez_compressed(output / "wake-intent.npz", version=1, vocabulary=vocabulary,
                        weights=weights, intents=intents, behaviors=behaviors)
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    (output / "held-out.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n"
                                                 for row in sorted(predictions, key=lambda row: row["line"])),
                                         encoding="utf-8")
    print(json.dumps(metrics, indent=2))


def predict(path, text):
    with np.load(path, allow_pickle=False) as checkpoint:
        if checkpoint["version"].item() != 1:
            raise ValueError("Unsupported Ruby wake-intent version")
        x = vectorize([features(words(text))], checkpoint["vocabulary"].tolist())
        scores = (x @ checkpoint["weights"])[0]
        intents = checkpoint["intents"].tolist()
        behaviors = checkpoint["behaviors"].tolist()
    intent = intents[scores[:len(intents)].argmax()] if x.any() else NO_WAKE
    behavior = behaviors[scores[len(intents):].argmax()] if intent == WAKE else NO_WAKE
    print(json.dumps(dict(intent=intent, behavior=behavior)))


def diagnose(audio_path, model_path):
    from vosk import KaldiRecognizer, Model, SetLogLevel

    from gesture_control.ruby_wake import GRAMMAR, MODEL_PATH, wake_rejection

    SetLogLevel(-1)
    model = Model(model_path=str(model_path or MODEL_PATH))
    with wave.open(str(audio_path)) as source:
        if (source.getnchannels(), source.getsampwidth(), source.getcomptype()) != (1, 2, "NONE"):
            raise ValueError("Use a 16-bit mono PCM WAV recording")
        rate = source.getframerate()
        decoder = KaldiRecognizer(model, rate, GRAMMAR)
        decoder.SetWords(True)
        frames = rate // 12
        chunks = iter(lambda: source.readframes(frames), b"")
        saw_utterance = False
        for chunk in chain(chunks, repeat(bytes(frames * 2), 24)):
            if decoder.AcceptWaveform(chunk):
                result = json.loads(decoder.Result())
                if result.get("text"):
                    saw_utterance = True
                    reason = wake_rejection(result)
                    print(json.dumps(dict(text=result["text"], wake=reason is None, rejection=reason,
                                          words=result.get("result", ()))))
        if not saw_utterance:
            print(json.dumps(dict(wake=False, rejection="no completed utterance decoded")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    fit = commands.add_parser("train")
    fit.add_argument("source", type=Path)
    fit.add_argument("output", type=Path)
    score = commands.add_parser("predict")
    score.add_argument("model", type=Path)
    score.add_argument("text")
    replay = commands.add_parser("diagnose", help="run the production wake decoder on a local WAV")
    replay.add_argument("audio", type=Path)
    replay.add_argument("--vosk-model", type=Path)
    args = parser.parse_args()
    if args.command == "train":
        train(args.source, args.output)
    elif args.command == "predict":
        predict(args.model, args.text)
    else:
        diagnose(args.audio, args.vosk_model)


if __name__ == "__main__":
    main()
