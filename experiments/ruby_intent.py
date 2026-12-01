"""Prepare, train, and test Ruby's Phase 1 text intent classifier offline."""

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np


PRIMARY = {
    "GESTURE_START": "START",
    "GESTURE_STOP": "STOP",
    "BOTH_HANDS_ENABLE": "TWO_HAND_ON",
    "BOTH_HANDS_DISABLE": "TWO_HAND_OFF",
}
HEADINGS = {*PRIMARY, "NO_ACTION", "AMBIGUOUS_INTENT", "MULTI_INTENT", "NO_ACTION / AMBIGUOUS_INTENT"}
TABLE_HEADERS = {"Command", "Training sample"}
PLAN_NAMES = {
    "enable both": "TWO_HAND_ON",
    "ensure single-hand": "TWO_HAND_OFF",
    "start": "START",
    "start if needed": "START_IF_NEEDED",
    "restart": "RESTART",
    "disable dual-hand": "TWO_HAND_OFF",
    "disable dual-hand only": "TWO_HAND_OFF",
    "disable secondary hand": "TWO_HAND_OFF",
    "stop gesture layer": "STOP",
    "cancel pending activation": "CANCEL",
}
INACTIVE = {"NO_ACTION", "AMBIGUOUS_INTENT"}
MIXED_BEHAVIORS = {
    "No action": "NO_CHANGE",
    "Maintain state": "NO_CHANGE",
    "No new action": "NO_CHANGE",
    "Check status": "STATUS",
    "Discuss, don't execute": "ANSWER_ONLY",
    "Answer question": "ANSWER_ONLY",
    "Cancel or defer": "CANCEL_OR_DEFER",
    "Cancel pending change": "CANCEL",
}


def labels(section, number, expected):
    if section in PRIMARY:
        return section, PRIMARY[section]
    if section == "MULTI_INTENT":
        steps = re.split(r"\s*[+→]\s*", expected.casefold())
        return section, "+".join(PLAN_NAMES[step] for step in steps)
    if section == "AMBIGUOUS_INTENT":
        return section, "CANCEL" if expected.startswith("Cancel ") else "CLARIFY"
    if section == "NO_ACTION":
        behavior = {8: "STATUS", 18: "CANCEL_OR_DEFER", 25: "CANCEL"}.get(number)
        if behavior is None:
            behavior = "ANSWER_ONLY" if number in {6, 7, 9, 10, 11, 12, 21, 24} else "NO_CHANGE"
        return section, behavior
    if expected.startswith("Resolve "):
        return "AMBIGUOUS_INTENT", "CLARIFY"
    return "NO_ACTION", MIXED_BEHAVIORS[expected]


def read_source(path, set_id):
    section = None
    rows = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if line.startswith(("1. Intent classification", "7. Train Ruby")):
            section = None
        if line in HEADINGS:
            section = line
            continue
        if section is None:
            continue
        numbered = re.fullmatch(r"(\d+)\. (.+)", line)
        expected = None
        if "\t" in line:
            text, expected = line.split("\t", 1)
            if text in TABLE_HEADERS:
                continue
            number = None
        elif numbered and section in {*PRIMARY, "NO_ACTION"}:
            number, text = int(numbered[1]), numbered[2]
            if not re.search(r"\bRuby\b", text, re.IGNORECASE):
                continue
        else:
            continue
        intent, behavior = labels(section, number, expected)
        rows.append({"source": set_id, "line": line_number, "section": section, "text": text,
                     "intent": intent, "behavior": behavior, "source_expected": expected})
    return rows


def prepare(set1, set2, output):
    datasets = (read_source(set1, "set1"), read_source(set2, "set2"))
    expected_counts = ({**dict.fromkeys(PRIMARY, 40), "NO_ACTION": 25, "AMBIGUOUS_INTENT": 20,
                        "MULTI_INTENT": 15},
                       {**dict.fromkeys(PRIMARY, 40), "NO_ACTION / AMBIGUOUS_INTENT": 20,
                        "MULTI_INTENT": 20})
    for data, expected in zip(datasets, expected_counts):
        counts = Counter(row["section"] for row in data)
        if counts != expected:
            raise ValueError(f"Example counts {dict(counts)} did not match {expected}")
    with output.open("x", encoding="utf-8") as file:
        for row in datasets[0] + datasets[1]:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Prepared {len(datasets[0])} + {len(datasets[1])} examples in {output}")


def normalize(text):
    words = re.findall(r"[a-z0-9]+", text.casefold().replace("’", "'").replace("'", ""))
    words = [word for word in words if word not in {"ruby", "please"}]
    while words and words[0] in {"alright", "okay", "hey", "now"}:
        words.pop(0)
    return " ".join(words).replace("gesturelayer", "gesture layer")


def features(text):
    words = text.split()
    padded = f" {text} "
    output = {f"w:{word}": 2.0 for word in words}
    output.update({f"b:{left} {right}": 1.4 for left, right in zip(words, words[1:])})
    for width in (3, 4, 5):
        output.update({f"c:{padded[i:i + width]}": 0.4 for i in range(len(padded) - width + 1)})
    return output


def vectorize(examples, vocabulary):
    columns = {name: index for index, name in enumerate(vocabulary)}
    matrix = np.zeros((len(examples), len(columns)), dtype=np.float32)
    for i, example in enumerate(examples):
        for feature, value in example.items():
            if feature in columns:
                matrix[i, columns[feature]] = value
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.maximum(norms, 1e-8)


def fit(rows, x, intents, behaviors):
    targets = np.zeros((len(rows), len(intents) + len(behaviors)), dtype=np.float32)
    for key, choices, offset in (("intent", intents, 0), ("behavior", behaviors, len(intents))):
        counts = Counter(row[key] for row in rows)
        for i, row in enumerate(rows):
            label = row[key]
            targets[i, offset + choices.index(label)] = counts[label] ** -0.35
    gram = x @ x.T
    gram.flat[::len(x) + 1] += 0.35
    return x.T @ np.linalg.solve(gram, targets)


def folds_for(rows, normalized, size=5):
    groups = defaultdict(list)
    for i, text in enumerate(normalized):
        groups[text].append(i)
    folds = [[] for _ in range(size)]
    counts = [Counter() for _ in folds]
    # Larger equivalent-phrase groups go first. Stable hashes spread equal-sized groups.
    for text, group in sorted(groups.items(), key=lambda item: (-len(item[1]), hashlib.sha256(item[0].encode()).digest())):
        labels = Counter(rows[i]["intent"] for i in group)
        fold = min(range(size), key=lambda f: (sum(counts[f][key] * n for key, n in labels.items()), len(folds[f]), f))
        folds[fold].extend(group)
        counts[fold].update(labels)
    return folds


def scores_for(train_rows, train_features, test_features, intents, behaviors):
    vocabulary = sorted(set().union(*train_features))
    training = vectorize(train_features, vocabulary)
    weights = fit(train_rows, training, intents, behaviors)
    scores = vectorize(test_features, vocabulary) @ weights
    return vocabulary, weights, scores


def train(dataset, out):
    source = dataset.read_bytes()
    rows = [json.loads(line) for line in source.decode("utf-8").splitlines() if line.strip()]
    normalized = [normalize(row["text"]) for row in rows]
    if len(set(normalized)) < 5 or not all(normalized):
        raise ValueError("At least five distinct nonempty utterances are required")
    examples = [features(text) for text in normalized]
    intents = sorted({row["intent"] for row in rows})
    behaviors = sorted({row["behavior"] for row in rows})
    predictions = []
    for fold, held in enumerate(folds_for(rows, normalized), 1):
        excluded = set(held)
        training = [i for i in range(len(rows)) if i not in excluded]
        _, _, scores = scores_for([rows[i] for i in training], [examples[i] for i in training],
                                  [examples[i] for i in held], intents, behaviors)
        for i, score in zip(held, scores):
            predictions.append({**rows[i], "fold": fold,
                                "predicted_intent": intents[score[:len(intents)].argmax()],
                                "predicted_behavior": behaviors[score[len(intents):].argmax()]})
    counts = Counter(row["intent"] for row in predictions)
    correct = Counter(row["intent"] for row in predictions if row["intent"] == row["predicted_intent"])
    by_source = Counter(row["source"] for row in rows)
    action_confusion = sum(row["intent"] in INACTIVE and row["predicted_intent"] not in INACTIVE
                           for row in predictions)
    metrics = {"dataset_sha256": hashlib.sha256(source).hexdigest(), "examples": len(rows),
               "by_source": dict(by_source), "unique_normalized": len(set(normalized)), "folds": 5,
               "intent_correct": sum(correct.values()),
               "behavior_correct": sum(row["behavior"] == row["predicted_behavior"] for row in predictions),
               "nonaction_examples": sum(counts[label] for label in INACTIVE),
               "nonaction_predicted_action_or_compound": action_confusion,
               "per_intent": {label: {"total": counts[label], "correct": correct[label]} for label in intents}}
    # Fit the release candidate again using every example after scoring held-out folds.
    vocabulary, weights, _ = scores_for(rows, examples, [], intents, behaviors)
    out.mkdir(parents=True, exist_ok=False)
    np.savez_compressed(out / "intent-model.npz", version=1, vocabulary=vocabulary, weights=weights,
                        intents=intents, behaviors=behaviors)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    with (out / "held-out.jsonl").open("x", encoding="utf-8") as file:
        for row in sorted(predictions, key=lambda item: (item["source"], item["line"])):
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps(metrics, indent=2))


def predict(model, text):
    # This is a literal name check. The two text sets do not label addressee or microphone audio.
    has_ruby = bool(re.search(r"\bruby\b", text, re.IGNORECASE))
    with np.load(model, allow_pickle=False) as checkpoint:
        if checkpoint["version"].item() != 1:
            raise ValueError("Unsupported Ruby intent model version")
        x = vectorize([features(normalize(text))], checkpoint["vocabulary"].tolist())
        score = (x @ checkpoint["weights"])[0]
        labels = checkpoint["intents"].tolist()
        behaviors = checkpoint["behaviors"].tolist()
    if not x.any():
        print(json.dumps({"intent": "AMBIGUOUS_INTENT", "behavior": "CLARIFY", "mentions_ruby": has_ruby}))
        return
    print(json.dumps({"intent": labels[score[:len(labels)].argmax()],
                      "behavior": behaviors[score[len(labels):].argmax()], "mentions_ruby": has_ruby}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    ingest = sub.add_parser("prepare", help="convert both original text attachments to JSONL")
    ingest.add_argument("set1", type=Path)
    ingest.add_argument("set2", type=Path)
    ingest.add_argument("output", type=Path)
    learn = sub.add_parser("train", help="evaluate on held-out folds and fit a final model")
    learn.add_argument("dataset", type=Path)
    learn.add_argument("output", type=Path)
    query = sub.add_parser("predict", help="score text without issuing an action")
    query.add_argument("model", type=Path)
    query.add_argument("text")
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.set1, args.set2, args.output)
    elif args.action == "train":
        train(args.dataset, args.output)
    else:
        predict(args.model, args.text)


if __name__ == "__main__":
    main()
