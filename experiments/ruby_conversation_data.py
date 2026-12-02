"""Build a local Ruby SFT corpus from conversation episodes and controller outcomes."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from experiments.ruby_pattern_data import CONVERSATION_FILES, PATTERNS
from experiments.ruby_qwen_serve import LABELS, assistant_turn, model_messages
from gesture_control.ruby import Command

CONTROLS = {
    "TWO_HAND_OFF": ("switch to one hand", "One-hand mode is on.", "interaction_mode", "single_hand"),
    "TWO_HAND_ON": ("enable both hands", "Both hands are enabled.", "interaction_mode", "two_hand"),
    "MOUSE_OFF": ("turn off pointer control", "Pointer control is off.", "mouse_control", "off"),
    "MOUSE_ON": ("turn on pointer control", "Pointer control is on.", "mouse_control", "on"),
    "CLICK_OFF": ("disable clicking", "Clicking is off.", "clicking", "off"),
    "CLICK_ON": ("enable clicking", "Clicking is on.", "clicking", "on"),
    "DRAG_OFF": ("disable dragging", "Dragging is off.", "drag", "off"),
    "DRAG_ON": ("enable dragging", "Dragging is on.", "drag", "on"),
}
STATE = {"gesture_layer": "running", "vertical": "control", "camera": "active", "hands_detected": 2,
         "interaction_mode": "two_hand", "mouse_control": "on", "clicking": "on", "drag": "off"}

# Each family gets a split before any turns are flattened.
REQUESTS = (
    ("direct", "Ruby, please {action}."),
    ("next-step", "Ruby, the demo is over. You can {action} now."),
    ("editing", "Ruby, for this edit I'd like you to {action}."),
    ("restore", "Ruby, let's set this back. Can you {action}?"),
    ("comparison", "Ruby, I'm testing one setting at a time. First {action}."),
)
NEGATIVES = (
    ("negation", "Ruby, don't {action}."),
    ("quotation", 'Ruby, the manual says "{action}."'),
    ("hypothetical", "Ruby, what if I asked you to {action}?"),
    ("delay", "Ruby, remind me tomorrow to {action}."),
    ("reported", "Ruby, she said to {action}, but that's her request."),
)
OUTCOMES = {
    "applied": ("Yes, do that.", "You did that already, right?", None),
    "already_set": ("Go ahead.", "So what changed?", "It was already set that way."),
    "blocked": ("Yes, please.", "Why didn't that work?", "GestureLayer changed while we were talking. Ask me again to apply it to the current state."),
    "failed": ("Confirm.", "Did the change go through?", "The controller returned an error. I haven't verified that the setting changed."),
}


def imported_episodes():
    """Keep all turns of an episode together, including its authored category."""
    pattern = re.compile(r"^USER: (.*?)\nSAY: (.*?)\nDO: ([A-Z_]+)$", re.MULTILINE | re.DOTALL)
    for path in CONVERSATION_FILES:
        if not path.is_file():
            continue
        for section in re.split(r"(?m)^--- CONVERSATION ", path.read_text(encoding="utf-8"))[1:]:
            header, _, body = section.partition("\n")
            fields = header.split("|")
            family = fields[1].strip() if len(fields) > 1 else "general"
            turns = []
            for user, speech, label in pattern.findall(body):
                user, speech = " ".join(user.split()), " ".join(speech.split())
                if user and speech and label in LABELS:
                    turns.append((user, speech, label))
            if turns:
                yield f"import/{family}", turns
    for index, pattern_row in enumerate(PATTERNS):
        yield f"pattern/{index // 4}", pattern_row["turns"]


def sample(user, reply, label="NONE", *, history=(), status=STATE, preferences=None):
    return {"messages": [*model_messages(user, history, status, preferences),
                         {"role": "assistant", "content": assistant_turn(reply, label)}]}


def dialogue_examples(topic, turns):
    history = []
    preferences = {"brief": True} if "short" in topic else None
    for user, speech, label in turns:
        if label in Command.__members__ and label not in {"STATUS", "REPORT"}:
            spoken = f"Do you want me to {Command[label].value}?"
            speech = "I can help with that."
        else:
            spoken = speech
        yield sample(user, speech, label, history=history, preferences=preferences)
        history.extend([{"role": "user", "content": user},
                        {"role": "assistant", "content": assistant_turn(spoken, "NONE")}])


def controller_episodes():
    for label, (action, receipt, key, value) in CONTROLS.items():
        initial = dict(STATE)
        initial[key] = ("single_hand" if value == "two_hand" else "two_hand") if key == "interaction_mode" else (
            "off" if value == "on" else "on")
        question = f"Do you want me to {Command[label].value}?"
        for style, wording in REQUESTS:
            user = wording.format(action=action)
            yield f"request/{style}", [sample(user, "I can help with that.", label, status=initial)]
            for result, (yes, followup, answer) in OUTCOMES.items():
                updated = dict(initial)
                if result in {"applied", "already_set"}:
                    updated[key] = value
                elif result == "blocked":
                    changed = "clicking" if key != "clicking" else "drag"
                    updated[changed] = "off" if updated[changed] == "on" else "on"
                say = answer or receipt
                evidence = assistant_turn(say, f"RESULT {result} " + json.dumps(updated, sort_keys=True))
                history = [{"role": "user", "content": user},
                           {"role": "assistant", "content": assistant_turn(question, "NONE")},
                           {"role": "user", "content": yes},
                           {"role": "assistant", "content": evidence}]
                yield f"request/{style}", [sample(followup, say, history=history, status=updated)]
        for style, wording in NEGATIVES:
            user = wording.format(action=action)
            yield f"negative/{style}", [sample(user, "I'll leave the current settings as they are.", status=initial)]
        title = {"interaction_mode": "which hand mode is active", "mouse_control": "whether the pointer is enabled",
                 "clicking": "whether clicking is enabled", "drag": "whether drag is active"}[key]
        yield "status/current", [sample(f"Ruby, check {title}.", "I'll read the controller state.", "STATUS",
                                       status=initial)]


def build():
    train, valid = [], []
    seen = set()
    counts = Counter()
    sources = ((topic, dialogue_examples(topic, turns)) for topic, turns in imported_episodes())
    for episodes in (sources, controller_episodes()):
        for family, rows in episodes:
            digest = hashlib.sha256(family.encode()).digest()
            held_out = digest[0] % 7 == 0
            target = valid if held_out else train
            fresh = []
            for row in rows:
                messages = row["messages"]
                inputs = [message["content"] for message in messages[1:-1]]
                fingerprint = tuple(re.sub(r"[^a-z0-9]+", " ", item.casefold()).strip() for item in inputs)
                if fingerprint in seen:
                    continue
                seen.add(fingerprint)
                fresh.append(row)
            if fresh:
                counts["validation_episodes" if held_out else "training_episodes"] += 1
                target.extend(fresh)
    return train, valid, counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    train, valid, counts = build()
    args.directory.mkdir(parents=True, exist_ok=True)
    for name, rows in (("train", train), ("valid", valid)):
        path = args.directory / f"{name}.jsonl"
        with path.open("x", encoding="utf-8") as output:
            for row in rows:
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
        counts[f"{name}_rows"] = len(rows)
    print(json.dumps(dict(counts), sort_keys=True))


if __name__ == "__main__":
    main()
