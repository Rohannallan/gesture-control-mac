"""Offline JSON intent accuracy on qwen35-intent valid.jsonl (base vs LoRA adapter)."""

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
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


def _rows(path, limit):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        messages = record.get("messages") or []
        heard = gold = None
        for item in messages:
            role = item.get("role")
            content = item.get("content") or ""
            if role == "user":
                heard = content
            elif role == "assistant":
                gold = _parse_json(content)
        if heard and gold and gold.get("intent"):
            rows.append((heard, gold))
        if limit and len(rows) >= limit:
            break
    return rows


def _load(adapter):
    from mlx_vlm import load

    adapter_path = str(adapter) if adapter else None
    return load(MODEL, adapter_path=adapter_path)


def _predict(model, processor, heard):
    from mlx_vlm import generate
    from mlx_vlm.prompt_utils import apply_chat_template

    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": heard},
    ]
    prompt = apply_chat_template(
        processor, model.config, messages, enable_thinking=False)
    result = generate(
        model, processor, prompt, max_tokens=120, temperature=0.0, verbose=False)
    return _parse_json(getattr(result, "text", "") or str(result))


def _score(rows, model, processor):
    parsed = intent_ok = 0
    misses = []
    for heard, gold in rows:
        body = _predict(model, processor, heard)
        if not body or "intent" not in body:
            misses.append({"heard": heard, "gold": gold["intent"], "got": body})
            continue
        parsed += 1
        if body.get("intent") == gold["intent"]:
            intent_ok += 1
        else:
            misses.append({"heard": heard, "gold": gold["intent"], "got": body.get("intent")})
    total = len(rows)
    return {
        "n": total,
        "json_parsed": parsed,
        "json_rate": round(parsed / total, 4) if total else 0.0,
        "intent_correct": intent_ok,
        "intent_rate": round(intent_ok / total, 4) if total else 0.0,
        "misses": misses[:12],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=ROOT / "models" / "qwen35-intent" / "valid.jsonl")
    parser.add_argument("--adapter", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--compare-base", action="store_true")
    args = parser.parse_args()

    rows = _rows(args.data, args.limit)
    if not rows:
        print(json.dumps({"error": "no rows"}))
        return 1

    report = {"rows": len(rows)}
    if args.compare_base:
        model, processor = _load(None)
        report["base"] = _score(rows, model, processor)
        del model, processor

    model, processor = _load(args.adapter)
    tag = "adapter" if args.adapter else "base"
    report[tag] = _score(rows, model, processor)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())