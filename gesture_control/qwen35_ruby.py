"""Qwen 3.5 as Ruby's dialogue model. Same contract as the 1.5B adapter.

One JSON request per line. The reply is {"say", "label"}. The controller
confirms and runs the label. Thinking stays closed so the first words are speech.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.ruby_qwen_serve import model_messages, parse_reply

MODEL = "mlx-community/Qwen3.5-9B-4bit"


def spoken_history(history):
    """History without controller receipts. Qwen 3.5 was not trained on `DO: RESULT` lines."""
    cleaned = []
    for turn in history:
        content = turn.get("content", "")
        if turn.get("role") == "assistant" and "\nDO: RESULT " in content:
            turn = {**turn, "content": content.split("\nDO: RESULT ", 1)[0]}
        cleaned.append(turn)
    return cleaned


def _plain(text):
    return re.sub(r"<think>.*?</think>", " ", text or "", flags=re.DOTALL)


def _first_sentence(text):
    """The first spoken sentence, once SAY has produced an ending."""
    plain = _plain(text)
    if "SAY:" in plain:
        plain = plain.split("SAY:", 1)[1]
    if "DO:" in plain:
        plain = plain.split("DO:", 1)[0]
    plain = " ".join(plain.split())
    for mark in (".", "?", "!"):
        at = plain.find(mark)
        if at >= 0:
            return plain[:at + 1]
    return ""


def main():
    from mlx_vlm import load, stream_generate
    from mlx_vlm.prompt_utils import apply_chat_template

    model, processor = load(MODEL)
    print("ready", flush=True)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
            messages = model_messages(
                payload.get("text", ""), spoken_history(payload.get("history") or ()),
                payload.get("status"), payload.get("preferences"))
            brief = bool((payload.get("preferences") or {}).get("brief"))
            prompt = apply_chat_template(
                processor, model.config, messages, enable_thinking=False)
            pieces = []
            announced = False
            for result in stream_generate(
                    model, processor, prompt, max_tokens=64 if brief else 180,
                    temperature=0.2, enable_thinking=False, verbose=False):
                piece = getattr(result, "text", "") or ""
                have = "".join(pieces)
                if have and piece.startswith(have):
                    piece = piece[len(have):]
                if not piece:
                    continue
                pieces.append(piece)
                sentence = _first_sentence("".join(pieces))
                if sentence and not announced:
                    print(json.dumps({"sentence": sentence}), flush=True)
                    announced = True
            say, label = parse_reply(_plain("".join(pieces)))
            if not say and announced:
                say = sentence
        except Exception as error:
            print(f"Ruby command model skipped a line: {error}", file=sys.stderr, flush=True)
            say, label = "", "NONE"
        print(json.dumps({"say": say, "label": label}), flush=True)


if __name__ == "__main__":
    main()
