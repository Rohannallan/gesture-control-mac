"""Serve the trained Ruby command adapter. One JSON request per line, one label back.

This process is started by the Ruby Terminal and exits with it. The wake helper does
not load it.
"""

import json
import os
import sys
from pathlib import Path
from time import monotonic

INSTRUCTION = (
    "You are Ruby, Rohan's local voice assistant for GestureLayer. Speak naturally. "
    "Answer the actual question first. Keep routine replies brief and give useful detail when asked. "
    "Use recent dialogue, preferences, and the supplied controller state. "
    "Ask a specific question when context is missing. Offer help when it fits the conversation. "
    "Never invent controller state, capabilities, or an action result. "
    "Only propose an available action explicitly requested now. The controller asks for confirmation "
    "and reports the result. Quoted, hypothetical, negated, delayed, or third-party requests are NONE. "
    "Use STATUS to read current controller state and REPORT to read the latest session. "
    "Reminders, screenshots, apps, music and arbitrary commands are unavailable. "
    "Return exactly two lines, with speech on one line:\n"
    "SAY: your reply\n"
    "DO: one label, or NONE\n"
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
    """Ordinary speech, plus one optional last line `DO: LABEL` when a control should change."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if not lines or (len(lines) == 1 and lines[0] in LABELS):
        return "", "NONE"
    label = "NONE"
    if lines[-1].startswith("DO:"):
        candidate = lines[-1][3:].strip()
        if candidate not in LABELS:
            return "", "NONE"
        label = candidate
        lines = lines[:-1]
    if any(line.startswith("DO:") for line in lines):
        return "", "NONE"
    speech = []
    for line in lines:
        if line.startswith("SAY:"):
            line = line[4:].strip()
        if line:
            speech.append(line)
    say = " ".join(" ".join(speech).split())
    if not say:
        return "", "NONE"
    return say, label


def label_from(text):
    return parse_reply(text)[1]


def model_messages(text, history=(), status=None, preferences=None):
    personality = Path(__file__).resolve().parents[1] / "Ruby training" / "personality.txt"
    try:
        instruction = personality.read_text(encoding="utf-8").strip()
    except OSError:
        instruction = ""
    instruction = instruction or INSTRUCTION
    state = {key: value for key, value in (status or {}).items() if key in {
        "gesture_layer", "vertical", "camera", "hands_detected", "interaction_mode", "mouse_control",
        "clicking", "drag",
    }}
    if state:
        instruction += "\nController state: " + json.dumps(state, sort_keys=True)
    if preferences:
        instruction += "\nUser preferences: " + json.dumps(preferences, sort_keys=True)
    return [{"role": "system", "content": instruction}, *list(history)[-10:],
            {"role": "user", "content": text}]


def classify(model, tokenizer, text, history=(), status=None, preferences=None, *, first_token=None):
    from mlx_lm import stream_generate

    messages = model_messages(text, history, status, preferences)
    prompt = tokenizer.apply_chat_template(messages, add_generation_prompt=True)
    stream = stream_generate(model, tokenizer, prompt=prompt,
                             max_tokens=96 if preferences and preferences.get("brief") else 144)
    pieces = []
    for response in stream:
        if not pieces and first_token is not None:
            first_token()
        pieces.append(response.text)
    return parse_reply("".join(pieces))


def main():
    from mlx_lm import load

    adapter = None if sys.argv[1] == "-" else str(Path(sys.argv[1]))
    stdout, sys.stdout = sys.stdout, sys.stderr
    model, tokenizer = load(sys.argv[2], adapter_path=adapter)
    sys.stdout = stdout
    print("ready", flush=True)
    timing = os.environ.get("RUBY_TIMING") == "1"
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
            def first_token():
                print(f"Ruby timing {payload.get('turn')} first_token {monotonic():.6f}", file=sys.stderr, flush=True)

            say, label = classify(model, tokenizer, payload.get("text", ""),
                                  payload.get("history") or (), payload.get("status"), payload.get("preferences"),
                                  first_token=first_token if timing else None)
        except Exception as error:  # A bad line must not take the listener down.
            print(f"Ruby command model skipped a line: {error}", file=sys.stderr, flush=True)
            say, label = "", "NONE"
        print(json.dumps({"say": say, "label": label}), flush=True)


if __name__ == "__main__":
    main()
