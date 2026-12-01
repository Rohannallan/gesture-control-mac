"""Serve the trained Ruby command adapter. One JSON request per line, one label back.

This process is started by the Ruby Terminal and exits with it. The wake helper does
not load it.
"""

import json
import sys
from pathlib import Path

INSTRUCTION = (
    "You are Ruby, Rohan's voice assistant for GestureLayer. "
    "You like working with your master. Keep it light and a little playful. "
    "You are glad to be on the job, not gushing. "
    "On a routine command, one short line, and say sir. Add more only when he asks. "
    "Sound like you are talking with him, not reading a manual. "
    "When he asks a question, answer it, then ask if he wants you to do something. "
    "Do not run a tool in that same turn. "
    "Use the recent conversation and the status you are given. "
    "Do not treat talk meant for someone else as a command. "
    "Do not invent system state. Do not say an action succeeded. "
    "The program reports that after it runs. "
    "If you are unsure what he wants, ask one short question instead of choosing a tool. "
    "Reply with exactly two lines:\n"
    "SAY: one sentence\n"
    "DO: one label, or NONE when no tool should run\n"
    "Labels: START, STOP, TWO_HAND_ON, TWO_HAND_OFF, MOUSE_ON, MOUSE_OFF, "
    "CLICK_ON, CLICK_OFF, DRAG_ON, DRAG_OFF, REPORT, STATUS, SLEEP, NONE."
)
LABELS = ("TWO_HAND_OFF", "TWO_HAND_ON", "MOUSE_OFF", "MOUSE_ON", "CLICK_OFF", "CLICK_ON",
          "DRAG_OFF", "DRAG_ON", "START", "STOP", "REPORT", "STATUS", "SLEEP", "NONE")
MODEL = "mlx-community/Qwen2.5-1.5B-Instruct-4bit"


def user_turn(text, status):
    return f"Status: {json.dumps(status or {}, sort_keys=True)}\nYou: {text}"


def assistant_turn(say, label):
    return f"SAY: {say}\nDO: {label}"


def parse_reply(text):
    """Read SAY and DO. A bare label from the older adapter still counts."""
    say, label = "", "NONE"
    for line in (text or "").splitlines():
        stripped = line.strip()
        upper = stripped.upper()
        if upper.startswith("SAY:"):
            say = stripped.split(":", 1)[1].strip()
        elif upper.startswith("DO:"):
            token = stripped.split(":", 1)[1].strip().split(maxsplit=1)[0].strip(".,:;")
            if token in LABELS:
                label = token
    token = (text or "").strip().split(maxsplit=1)[0].strip(".,:;") if text else ""
    if token in LABELS and label == "NONE" and not say:
        label = token
    if label not in LABELS:
        label = "NONE"
    return say, label


def label_from(text):
    return parse_reply(text)[1]


def classify(model, tokenizer, text, history=(), status=None):
    from mlx_lm import generate

    messages = [{"role": "system", "content": INSTRUCTION}, *list(history)[-6:]]
    messages.append({"role": "user", "content": user_turn(text, status)})
    prompt = tokenizer.apply_chat_template(messages, add_generation_prompt=True)
    reply = generate(model, tokenizer, prompt=prompt, max_tokens=48, verbose=False)
    say, label = parse_reply(reply)
    return say, label


def main():
    from mlx_lm import load

    adapter = Path(sys.argv[1])
    stdout, sys.stdout = sys.stdout, sys.stderr
    model, tokenizer = load(MODEL, adapter_path=str(adapter))
    sys.stdout = stdout
    print("ready", flush=True)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
            say, label = classify(model, tokenizer, payload.get("text", ""),
                                  payload.get("history") or (), payload.get("status"))
        except Exception as error:  # A bad line must not take the listener down.
            print(f"Ruby command model skipped a line: {error}", file=sys.stderr, flush=True)
            say, label = "", "NONE"
        print(json.dumps({"say": say, "label": label}), flush=True)


if __name__ == "__main__":
    main()
