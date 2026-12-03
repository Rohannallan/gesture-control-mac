"""Reply with local Qwen3.5-9B. One line of text in, one JSON line out.

Thinking is closed. The first tokens are the words Kokoro can speak.
"""

import json
import re
import sys

MODEL = "mlx-community/Qwen3.5-9B-4bit"
INSTRUCTION = (
    "You are Ruby. Reply with one short sentence, nothing more. "
    "Do not add a follow-up question, advice, or a second remark."
)


def _one_sentence(text):
    """The first sentence only, once it has an ending."""
    for mark in (".", "?", "!"):
        at = text.find(mark)
        if at >= 0:
            return text[:at + 1].strip()
    return ""


def _spoken(text):
    cleaned = re.sub(r"<think>.*?</think>", " ", text or "", flags=re.DOTALL)
    cleaned = re.sub(r"</?think>", " ", cleaned)
    return " ".join(cleaned.split())


def main():
    from mlx_vlm import load, stream_generate
    from mlx_vlm.prompt_utils import apply_chat_template

    model, processor = load(MODEL)
    print("ready", flush=True)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        messages = [
            {"role": "system", "content": INSTRUCTION},
            {"role": "user", "content": line},
        ]
        prompt = apply_chat_template(
            processor, model.config, messages, enable_thinking=False)
        spoken = ""
        for result in stream_generate(
                model, processor, prompt, max_tokens=40, temperature=0.2,
                enable_thinking=False, verbose=False):
            piece = getattr(result, "text", "") or ""
            if spoken and piece.startswith(spoken):
                piece = piece[len(spoken):]
            if not piece:
                continue
            spoken += piece
            print(json.dumps({"token": piece}), flush=True)
            if _one_sentence(spoken):
                break
        print(json.dumps({"done": True, "say": _one_sentence(_spoken(spoken)) or _spoken(spoken)}), flush=True)


if __name__ == "__main__":
    main()
