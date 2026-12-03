"""Noisy transcript to intent JSON. Separate from conversational qwen35_ruby.py.

One line of heard text in, one JSON line {"intent", "interpreted"} out.
Load the LoRA path from argv[1]; use "-" for the base model only.
"""

import json
import re
import sys
from pathlib import Path

MODEL = "mlx-community/Qwen3.5-9B-4bit"
SYSTEM = (
    "You are Ruby's intent parser. Input is noisy Vosk speech-to-text. "
    "Reply with JSON only."
)


def _parse_json(text):
    if not text:
        return None
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[^{}]*\}", text, flags=re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def main():
    from mlx_vlm import generate, load
    from mlx_vlm.prompt_utils import apply_chat_template

    adapter = None if len(sys.argv) < 2 or sys.argv[1] == "-" else str(Path(sys.argv[1]))
    model, processor = load(MODEL, adapter_path=adapter)
    print("ready", flush=True)
    for line in sys.stdin:
        heard = line.strip()
        if not heard:
            continue
        messages = [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": heard},
        ]
        prompt = apply_chat_template(
            processor, model.config, messages, enable_thinking=False)
        try:
            result = generate(
                model, processor, prompt, max_tokens=120, temperature=0.0, verbose=False)
            body = _parse_json(getattr(result, "text", "") or str(result))
        except Exception as error:
            print(json.dumps({"error": str(error)}), flush=True)
            continue
        if not body:
            print(json.dumps({"intent": None, "interpreted": None}), flush=True)
            continue
        print(json.dumps({
            "intent": body.get("intent"),
            "interpreted": body.get("interpreted"),
        }), flush=True)


if __name__ == "__main__":
    main()