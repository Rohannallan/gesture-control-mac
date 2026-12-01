"""Serve the trained Ruby command adapter. One JSON request per line, one label back.

This process is started by the Ruby Terminal and exits with it. The wake helper does
not load it.
"""

import json
import sys
from pathlib import Path

INSTRUCTION = (
    "You are Ruby, GestureLayer's voice listener. "
    "The listener is already awake. Reply with exactly one label and no other words: "
    "START, STOP, TWO_HAND_ON, TWO_HAND_OFF, MOUSE_ON, MOUSE_OFF, "
    "CLICK_ON, CLICK_OFF, DRAG_ON, DRAG_OFF, or NONE."
)
LABELS = ("TWO_HAND_OFF", "TWO_HAND_ON", "MOUSE_OFF", "MOUSE_ON", "CLICK_OFF", "CLICK_ON",
          "DRAG_OFF", "DRAG_ON", "START", "STOP", "NONE")
MODEL = "mlx-community/Qwen2.5-1.5B-Instruct-4bit"


def label_from(text):
    token = text.strip().split(maxsplit=1)[0].strip(".,:;") if text.strip() else ""
    if token in LABELS:
        return token
    found = [label for label in LABELS if label in text]
    return found[0] if found else "NONE"


def classify(model, tokenizer, text):
    from mlx_lm import generate

    messages = [
        {"role": "system", "content": INSTRUCTION},
        {"role": "user", "content": text},
    ]
    prompt = tokenizer.apply_chat_template(messages, add_generation_prompt=True)
    reply = generate(model, tokenizer, prompt=prompt, max_tokens=6, verbose=False)
    return label_from(reply)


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
            text = json.loads(line)["text"]
            label = classify(model, tokenizer, text)
        except Exception as error:  # A bad line must not take the listener down.
            print(f"Ruby command model skipped a line: {error}", file=sys.stderr, flush=True)
            label = "NONE"
        print(json.dumps({"label": label}), flush=True)


if __name__ == "__main__":
    main()
