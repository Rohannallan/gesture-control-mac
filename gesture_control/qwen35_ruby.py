"""Qwen 3.5 as Ruby's dialogue model. Same contract as the 1.5B adapter.

One JSON request per line. The reply is {"say", "label"}. The controller
confirms and runs the label. Thinking stays closed. The model writes its DO
line first, and a sentence is sent early only after `DO: NONE`.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.ruby_qwen_serve import model_messages, parse_reply

MODEL = "mlx-community/Qwen3.5-9B-4bit"


# The action is decided before any speech, so nothing is spoken early that the
# controller would then contradict.
ORDER = ("\nFor this conversation, write the DO line first, on its own line, before anything you say. "
         "Write DO: NONE when nothing should change.")


def spoken_history(history):
    """Past turns in the order Qwen 3.5 is asked to answer in: the DO line first.

    Controller receipts (`DO: RESULT ...`) are dropped. Qwen 3.5 was never shown them.
    """
    cleaned = []
    for turn in history:
        if turn.get("role") == "assistant":
            speech, _, label = turn.get("content", "").partition("\nDO: ")
            if not label or label.startswith("RESULT "):
                label = "NONE"
            turn = {**turn, "content": f"DO: {label}\n{speech}"}
        cleaned.append(turn)
    return cleaned


def _plain(text):
    return re.sub(r"<think>.*?</think>", " ", text or "", flags=re.DOTALL)


def early_sentence(text):
    """The first spoken sentence, only after the reply has said that nothing changes."""
    plain = _plain(text).lstrip()
    first, newline, rest = plain.partition("\n")
    if not newline or first.replace(" ", "") != "DO:NONE":
        return ""
    rest = rest.split("DO:", 1)[0].strip()
    rest = " ".join(rest.removeprefix("SAY:").split())
    for mark in (".", "?", "!"):
        at = rest.find(mark)
        if at >= 0:
            return rest[:at + 1]
    return ""


def reply_parts(text):
    """(speech, label) from a reply that may put its DO line first or last."""
    lines = [line.strip() for line in _plain(text).splitlines() if line.strip()]
    if lines and lines[0].startswith("DO:"):
        lines = lines[1:] + lines[:1]
    return parse_reply("\n".join(lines))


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
            messages[0] = {**messages[0], "content": messages[0]["content"] + ORDER}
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
                sentence = early_sentence("".join(pieces))
                if sentence and not announced:
                    print(json.dumps({"sentence": sentence}), flush=True)
                    announced = True
            say, label = reply_parts("".join(pieces))
            if not say and announced:
                say = sentence
        except Exception as error:
            print(f"Ruby command model skipped a line: {error}", file=sys.stderr, flush=True)
            say, label = "", "NONE"
        print(json.dumps({"say": say, "label": label}), flush=True)


if __name__ == "__main__":
    main()
