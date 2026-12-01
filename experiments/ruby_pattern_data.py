"""Build one Qwen training set from the copied conversations and the live command list.

The readable transcript is the same corpus as the prompt file, so it is not read.
Validation is whole conversations held out of the new files. The challenge file
is never trained. Every row uses the live system prompt and SAY/DO reply.
"""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from experiments.ruby_qwen_serve import INSTRUCTION, LABELS, assistant_turn, user_turn

ROOT = Path(__file__).resolve().parent.parent / "Ruby training"
PROMPT_FILE = ROOT / "ruby_prompt_completion_train.jsonl"
CONVERSATION_FILES = (
    ROOT / "Ruby_V2_All_Conversations.txt",
    ROOT / "Ruby_V3_All_Conversations.txt",
)
OUTPUT = Path.home() / "Library" / "Application Support" / "GestureLayer" / "ruby-intent" / "qwen-1.5b" / "pattern-data"

# These completions tell Ruby a command does not exist. The live controller has it.
REPAIRS = {
    "Can you stop the gesture app?": ("I'll stop gesture control, sir.", "STOP"),
    "Stop!": ("Do you want me to stop gesture control, sir?", "NONE"),
    "Emergency stop.": ("Stopping gesture control, sir.", "STOP"),
}

# Spoken once in the challenge file, so the training set cannot memorize them.
CHALLENGE = (
    ("Ruby, I only want single hand access.", "I'll switch you to one hand, sir.", "TWO_HAND_OFF"),
    ("The manual says \"I only want single hand access\".", "That is an example of the request, sir. I have not changed anything.", "NONE"),
    ("Ruby, turn on the drag.", "I'll turn drag on, sir.", "DRAG_ON"),
    ("What is drag?", "Drag makes a pinch hold instead of click, sir. Want me to turn it on?", "NONE"),
    ("Bye-bye, Ruby.", "Goodbye, sir.", "SLEEP"),
    ("Stop gesture control, but leave yourself awake.", "I'll stop gesture control, sir. I'll stay here.", "STOP"),
    ("People who cannot comfortably use a mouse.", "A mouse is a poor fit for some of that work, sir.", "NONE"),
    ("Remind me later to start gesture control, but do not do it now.", "I will not start it now, sir.", "NONE"),
)


def _episode(*turns, split="train"):
    return {"split": split, "turns": turns}


# Contrasts for the commands the copied corpus was not allowed to use.
# A positive line sits next to a quotation, a delay, a question, or the neighboring command.
PATTERNS = (
    _episode(
        ("Ruby, start gesture control.", "I'll start gesture control, sir.", "START"),
        ("And both hands, while you're at it.", "I'll turn both hands on, sir.", "TWO_HAND_ON"),
    ),
    _episode(
        ("Can you get the hands on the computer?", "I'll start gesture control, sir.", "START"),
        ("Actually, leave it off.", "I won't start it, sir.", "NONE"),
    ),
    _episode(
        ("I'm thinking about starting gesture control later.", "Tell me when you want it, sir.", "NONE"),
        ("Now.", "I'll start gesture control, sir.", "START"),
    ),
    _episode(
        ("The checklist says \"start gesture control\".", "That's the wording, sir. I have not started it.", "NONE"),
        split="valid",
    ),
    _episode(
        ("What happens when gesture control starts?", "The camera comes on and your hand can drive the pointer, sir. Want me to start it?", "NONE"),
        ("Yes.", "I'll start gesture control, sir.", "START"),
    ),
    _episode(
        ("Don't start anything. I was describing gesture control to someone.", "I won't change anything, sir.", "NONE"),
    ),
    _episode(
        ("Fire up the gesture layer for this demo.", "I'll start gesture control, sir.", "START"),
    ),
    _episode(
        ("I need GestureLayer running.", "I'll start gesture control, sir.", "START"),
    ),
    _episode(
        ("Stop gesture control.", "I'll stop gesture control, sir.", "STOP"),
        ("Leave yourself on.", "I'm still here, sir.", "NONE"),
    ),
    _episode(
        ("I'm done with the hands. Shut the whole thing off.", "I'll stop gesture control, sir.", "STOP"),
    ),
    _episode(
        ("Kill gesture control, not just one setting.", "I'll stop gesture control, sir. The separate settings go with it.", "STOP"),
    ),
    _episode(
        ("Stop the second hand, and keep gesture control running.", "I'll switch you to one hand, sir. Gesture control stays on.", "TWO_HAND_OFF"),
    ),
    _episode(
        ("Stop everything.", "I'll stop gesture control, sir.", "STOP"),
    ),
    _episode(
        ("I might stop gesture control after this paragraph.", "I won't stop it yet, sir.", "NONE"),
        ("All right, stop it.", "I'll stop gesture control, sir.", "STOP"),
        split="valid",
    ),
    _episode(
        ("The slide says \"stop gesture control\".", "I see the phrase, sir. I have not stopped it.", "NONE"),
    ),
    _episode(
        ("How do I stop gesture control?", "You can tell me to stop it, sir. Want me to stop it now?", "NONE"),
        ("Not yet.", "I'll leave it running, sir.", "NONE"),
    ),
    _episode(
        ("Turn on mouse control.", "I'll turn mouse control on, sir.", "MOUSE_ON"),
        ("Actually, the trackpad.", "I'll turn mouse control off, sir.", "MOUSE_OFF"),
    ),
    _episode(
        ("Let the pointer follow my hand.", "I'll turn mouse control on, sir.", "MOUSE_ON"),
    ),
    _episode(
        ("I want my hand to drive the cursor.", "I'll turn mouse control on, sir.", "MOUSE_ON"),
    ),
    _episode(
        ("Ruby, the mouse control should follow me.", "I'll turn mouse control on, sir.", "MOUSE_ON"),
    ),
    _episode(
        ("Stop moving the pointer. I'll use the trackpad.", "I'll turn mouse control off, sir.", "MOUSE_OFF"),
    ),
    _episode(
        ("Hands off the cursor.", "I'll turn mouse control off, sir.", "MOUSE_OFF"),
    ),
    _episode(
        ("I was comparing a mouse with gestures.", "Either can be the better fit, sir. I have not changed the pointer.", "NONE"),
    ),
    _episode(
        ("What is mouse control?", "It lets your hand move the pointer, sir. Want me to turn it on?", "NONE"),
        ("Yes, turn it on.", "I'll turn mouse control on, sir.", "MOUSE_ON"),
        split="valid",
    ),
    _episode(
        ("Remind me later to turn the mouse on, but not now.", "I won't turn it on now, sir.", "NONE"),
    ),
    _episode(
        ("Can you move the pointer onto the close button?", "I can let your hand drive the pointer, sir. I can't aim it at a button for you. Want mouse control on?", "NONE"),
    ),
    _episode(
        ("The notes say \"turn on mouse control\".", "That's an instruction written down, sir. I have not turned it on.", "NONE"),
    ),
    _episode(
        ("Turn clicking on.", "I'll turn clicking on, sir.", "CLICK_ON"),
        ("A pinch should click.", "I'll turn clicking on, sir.", "CLICK_ON"),
    ),
    _episode(
        ("Stop clicking when I pinch.", "I'll turn clicking off, sir.", "CLICK_OFF"),
    ),
    _episode(
        ("Clicks again, please.", "I'll turn clicking on, sir.", "CLICK_ON"),
    ),
    _episode(
        ("I don't want pinches to click.", "I'll turn clicking off, sir.", "CLICK_OFF"),
    ),
    _episode(
        ("How does pinch-to-click work?", "While clicking is on and drag is off, a pinch clicks, sir. Want me to change that?", "NONE"),
        ("Turn the click off.", "I'll turn clicking off, sir.", "CLICK_OFF"),
        split="valid",
    ),
    _episode(
        ("I spend time fixing accidental clicks.", "That usually means the pinch is landing when you didn't mean it, sir.", "NONE"),
    ),
    _episode(
        ("Click that button.", "I can't press a button from here, sir. I can turn pinch clicking on. Want that?", "NONE"),
        ("No.", "I won't change clicking, sir.", "NONE"),
    ),
    _episode(
        ("Someone wrote \"turn clicking off\" in the doc.", "I won't treat that as your request, sir.", "NONE"),
    ),
    _episode(
        ("Turn on the drag.", "I'll turn drag on, sir.", "DRAG_ON"),
    ),
    _episode(
        ("A pinch should drag, not click.", "I'll turn drag on, sir.", "DRAG_ON"),
    ),
    _episode(
        ("Pinches should drag from now on.", "I'll turn drag on, sir.", "DRAG_ON"),
    ),
    _episode(
        ("Go back to ordinary clicks.", "I'll turn drag off, sir.", "DRAG_OFF"),
    ),
    _episode(
        ("Stop the drag.", "I'll turn drag off, sir.", "DRAG_OFF"),
    ),
    _episode(
        ("What about a drag?", "Drag makes the pinch hold and move, sir. Want me to turn it on?", "NONE"),
        ("Do that.", "I'll turn drag on, sir.", "DRAG_ON"),
        split="valid",
    ),
    _episode(
        ("Drag this window to the left.", "I can't drag a window for you, sir. I can make your pinch drag. Want that on?", "NONE"),
    ),
    _episode(
        ("The drag is not letting go when I release.", "I'll check what the controller reports, sir.", "STATUS"),
    ),
    _episode(
        ("If drag were on, a pinch would hold.", "Yes, sir. It is not on unless you ask.", "NONE"),
    ),
    _episode(
        ("How did that last session go?", "I'll read the last session, sir.", "REPORT"),
    ),
    _episode(
        ("Read my last session.", "I'll read the last session, sir.", "REPORT"),
    ),
    _episode(
        ("Give me a recap of what I just did.", "I'll read the last session, sir.", "REPORT"),
    ),
    _episode(
        ("How does a session review work?", "I read the recorded session and tell you what happened, sir. Want the last one?", "NONE"),
        ("Yes, read it.", "I'll read the last session, sir.", "REPORT"),
        split="valid",
    ),
    _episode(
        ("I'm thinking about reviewing the session tomorrow.", "We can do that then, sir.", "NONE"),
    ),
    _episode(
        ("What is happening right now?", "I'll check what is running, sir.", "STATUS"),
    ),
    _episode(
        ("Bye-bye.", "Goodbye, sir.", "SLEEP"),
    ),
    _episode(
        ("That's enough for tonight. You can rest.", "Goodbye, sir.", "SLEEP"),
    ),
    _episode(
        ("Go to sleep, Ruby. Leave the gesture window alone.", "Goodbye, sir.", "SLEEP"),
    ),
    _episode(
        ("I'm done with the hands for now.", "I'll stop gesture control, sir.", "STOP"),
    ),
    _episode(
        ("Don't leave. I still need you.", "I'm here, sir.", "NONE"),
    ),
    _episode(
        ("Say goodbye in the example, but stay.", "I'll stay, sir.", "NONE"),
        split="valid",
    ),
    _episode(
        ("I only want one hand on this.", "I'll switch you to one hand, sir.", "TWO_HAND_OFF"),
    ),
    _episode(
        ("Keep me on a single hand.", "I'll switch you to one hand, sir.", "TWO_HAND_OFF"),
    ),
    _episode(
        ("Single-hand access is all I need.", "I'll switch you to one hand, sir.", "TWO_HAND_OFF"),
    ),
    _episode(
        ("From now on, one hand only.", "I'll switch you to one hand, sir.", "TWO_HAND_OFF"),
    ),
    _episode(
        ("I only want to talk about single hand access.", "We can talk about it, sir. I have not changed the mode.", "NONE"),
    ),
    _episode(
        ("Someday I might want single hand access.", "Tell me when, sir.", "NONE"),
    ),
    _episode(
        ("The words are \"single hand access\".", "I understand the phrase, sir. I will not switch modes.", "NONE"),
        split="valid",
    ),
    _episode(
        ("Would one hand be calmer for this edit?", "It can be, sir. Want me to switch to one hand?", "NONE"),
        ("Yes. Only one hand.", "I'll switch you to one hand, sir.", "TWO_HAND_OFF"),
    ),
)


def _repair(user, say, label):
    if user in REPAIRS:
        say, label = REPAIRS[user]
    if label not in LABELS:
        raise ValueError(f"unknown label {label} for {user!r}")
    return say, label


def _row(history, user, say, label):
    say, label = _repair(user, say, label)
    messages = [{"role": "system", "content": INSTRUCTION}]
    messages.extend(history)
    messages.append({"role": "user", "content": user_turn(user, {})})
    messages.append({"role": "assistant", "content": assistant_turn(say, label)})
    return messages, label


def _from_prompt_file(path):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        history = []
        pending_user = None
        for message in record["prompt"]:
            if message["role"] == "system":
                continue
            if message["role"] == "user":
                pending_user = message["content"]
            elif message["role"] == "assistant":
                say, label = _load_reply(message["content"])
                history.append({"role": "user", "content": pending_user})
                history.append({"role": "assistant", "content": assistant_turn(*_repair(pending_user, say, label))})
                pending_user = None
        completion = record["completion"][0]["content"]
        say, label = _load_reply(completion)
        messages, label = _row(history, pending_user, say, label)
        rows.append((messages, label, "corpus"))
    return rows


def _load_reply(content):
    text = content.strip()
    if text.startswith("{"):
        body = json.loads(text)
        return body["say"], body["do"]
    from experiments.ruby_qwen_serve import parse_reply
    return parse_reply(text)


def _conversations(path):
    episodes = []
    turns = []

    def close():
        usable = [turn for turn in turns if len(turn) == 3]
        if usable:
            episodes.append(usable)

    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("--- CONVERSATION"):
            close()
            turns = []
            continue
        match = re.match(r"^(USER|SAY|DO): (.*)$", line)
        if not match:
            continue
        kind, value = match.group(1), match.group(2)
        if kind == "USER":
            turns.append([value])
        elif turns and len(turns[-1]) < 3:
            turns[-1].append(value)
    close()
    return episodes


def _expand(episodes, source):
    rows = []
    for episode in episodes:
        history = []
        users = tuple(turn[0] for turn in episode)
        digest = hashlib.sha256("\n".join(users).encode()).hexdigest()
        split = "valid" if int(digest[:8], 16) % 8 == 0 else "train"
        for user, say, label in episode:
            messages, label = _row(history, user, say, label)
            rows.append((messages, label, source, split))
            history = history + [
                {"role": "user", "content": user},
                {"role": "assistant", "content": messages[-1]["content"]},
            ]
    return rows


def _patterns():
    rows = []
    for episode in PATTERNS:
        history = []
        for user, say, label in episode["turns"]:
            messages, label = _row(history, user, say, label)
            rows.append((messages, label, "patterns", episode["split"]))
            history = history + [
                {"role": "user", "content": user},
                {"role": "assistant", "content": messages[-1]["content"]},
            ]
    return rows


def _challenge():
    rows = []
    for user, say, label in CHALLENGE:
        messages, label = _row([], user, say, label)
        rows.append((messages, label, "challenge", "challenge"))
    return rows


def _user_texts(messages):
    return [message["content"].split("You: ", 1)[-1] for message in messages if message["role"] == "user"]


def build():
    challenge = _challenge()
    held = {user for messages, _, _, _ in challenge for user in _user_texts(messages)}
    corpus = _from_prompt_file(PROMPT_FILE)
    added = []
    for path in CONVERSATION_FILES:
        added.extend(_expand(_conversations(path), path.name))
    added.extend(_patterns())
    train, valid = [], []
    seen = set()
    counts = Counter()
    rare_rows = {label: [] for label in ("START", "STOP", "MOUSE_ON", "MOUSE_OFF", "CLICK_ON",
                                         "CLICK_OFF", "DRAG_ON", "DRAG_OFF", "REPORT", "SLEEP")}
    for item in (*((messages, label, source, "train") for messages, label, source in corpus), *added):
        messages, label, source, split = item
        if any(user in held for user in _user_texts(messages)):
            continue
        key = tuple(message["content"] for message in messages if message["role"] != "system")
        if key in seen:
            continue
        seen.add(key)
        counts[f"{split}:{source}:{label}"] += 1
        (train if split == "train" else valid).append(messages)
        if split == "train" and source == "patterns" and label in rare_rows:
            rare_rows[label].append(messages)
    # The copied conversations barely use these commands. Repeat the contrast
    # lines so one pass still shows each of them.
    floor = 32
    for label, rows in rare_rows.items():
        if not rows:
            continue
        have = sum(1 for messages in train if messages[-1]["content"].endswith(f"DO: {label}"))
        index = 0
        while have < floor:
            train.append(rows[index % len(rows)])
            have += 1
            index += 1
            counts[f"train:repeat:{label}"] += 1
    return train, valid, [messages for messages, *_ in challenge], counts


def write(directory=OUTPUT):
    train, valid, challenge, counts = build()
    directory.mkdir(parents=True, exist_ok=True)
    for name, rows in ("train.jsonl", train), ("valid.jsonl", valid), ("challenge.jsonl", challenge):
        path = directory / name
        path.write_text("".join(json.dumps({"messages": row}, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    summary = {
        "train": len(train),
        "valid": len(valid),
        "challenge": len(challenge),
        "labels": dict(Counter(row[-1]["content"].split("DO: ", 1)[-1] for row in train)),
    }
    (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary, counts


if __name__ == "__main__":
    summary, counts = write()
    print(json.dumps(summary, indent=2))
    for key, value in sorted(counts.items()):
        print(f"{value:5}  {key}")
