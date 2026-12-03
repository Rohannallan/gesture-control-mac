# Ruby Conversational Training Corpus — V1

> Kept as a record. Ruby no longer trains or runs Qwen: since 4 December 2026 her dialogue is
> OpenAI `gpt-6.2-sol` (`gesture_control/openai_ruby.py`), which reads `personality.txt` from
> this folder as her instructions. The training notes below describe the retired Qwen setup.

Generated: 2026-12-01. Base model: `Qwen/Qwen2.5-1.5B-Instruct`.

## Dataset size

- 1,225 training episodes, 1,660 training assistant turns
- 217 validation episodes, 392 validation assistant turns
- 30 separately written held-out challenge cases
- 2,052 flattened turn-level examples for adapting an existing trainer
- Synthetic and hand-written examples, not collected from real user conversations.

## Files

- `ruby_sft_train.jsonl`: full-conversation HF/TRL SFT format, one episode per line with `messages`. Assistant content is compact JSON with `say` and `do`.
- `ruby_sft_validation.jsonl`: full-conversation validation split. Do NOT train on it.
- `ruby_prompt_completion_train.jsonl`: **recommended for completion-only HF/TRL SFT**; one assistant response per row, with full preceding context as a conversational `prompt`.
- `ruby_prompt_completion_validation.jsonl`: separate validation split for that format. Do NOT train on it.
- `ruby_challenge_holdout.jsonl`: adversarial/manual challenge set. Do NOT train on it.
- `ruby_adapter_turns.jsonl`: each turn has `history`, `user`, `say`, `do`, `runtime`, and split; use this if your adapter expects one example per turn.
- `ruby_conversations_readable.txt`: human-readable `USER / SAY / DO` transcripts.
- `ruby_dataset_index.csv`: categories, splits, episode lengths, final actions.
- `manifest.json`: metrics and category breakdown.
- `generate_dataset.py`: reproducible generator.

## Action contract — IMPORTANT

The corpus only uses real commands stated by the project owner:

| Action | Meaning | When to use |
|--|--|--|
| `TWO_HAND_ON` | Request controller to enable both hands | Clear current instruction |
| `TWO_HAND_OFF` | Request controller to restrict to one hand | Clear current instruction |
| `STATUS` | Request controller state | Status question or unexpected control symptom |
| `NONE` | No controller action | Ordinary conversation, hypothetical, quote, unsupported request, negation, uncertainty |

**Say is not an execution receipt.** Example: `{"say":"Switching to single-hand control.","do":"TWO_HAND_OFF"}` means the controller needs to attempt the action. A separate acknowledged result should drive any "confirmed on" language.

## Training sample (Qwen conversational messages)

```json
{"messages":[{"role":"system","content":"[Ruby system instructions]"},{"role":"user","content":"Ruby, please use one hand."},{"role":"assistant","content":"{\"say\":\"Switching to single-hand control.\",\"do\":\"TWO_HAND_OFF\"}"}]}
```

The actual train file contains full system prompts and exact JSON-escaped assistant completions. Do not paste `USER/SAY/DO` text directly into a generic conversational trainer unless you have a parser for that format. **Choose either the full-conversation or prompt/completion training format, not both, to avoid double-counting data.**

## Production architecture

1. Audio input -> ASR -> wake/speaker gate (outside this model).
2. Pass last meaningful chat turns, trusted controller state and current transcript to Qwen.
3. Parse EXACTLY `{"say":"...","do":"..."}`. Validate the action against the four-value allowlist.
4. If `do != NONE`, request the action through a controller API; let the controller own real mode/state.
5. Read tool result; only then announce success or failure. If the action fails, do not say it worked.
6. TTS speaks `say` in the appropriate order; for state changes, consider speaking an immediate *non-success* acknowledgement then follow with result confirmation.
7. A panic stop must work independently of Qwen and TTS. No emergency stop token is assumed in this dataset.

## Why the dataset contains lots of `NONE`

A real assistant should NOT perform a mode switch merely because it hears the phrase "turn on both hands" in a quotation, a question, or a story. False actions are costly. This set intentionally emphasizes conversation, uncertainty and non-actions.

## Training notes

- Base checkpoint is already instruction-tuned; start with a small supervised LoRA adaptation and compare against base Qwen before adding complexity.
- Use Qwen's tokenizer/chat template (`tokenizer.apply_chat_template`) rather than hand-invented delimiters.
- Prefer the provided `ruby_prompt_completion_train.jsonl` for an SFTTrainer that supports conversational prompt/completion and completion-only loss. If using full `messages`, enable assistant-only loss only when your installed Qwen chat template and TRL version support the required masking, or supply manually checked loss masks.
- Train with one fixed output contract and enforce JSON schema at inference. Never execute a token from free text.
- Preserve multi-turn episodes in a single row for training conversation continuity. Flattened turns also carry their prior history.
- Evaluate separately: JSON parse rate, action accuracy, false action rate on non-commands, follow-up resolution, outcome truthfulness, and speaking quality.
- Keep runtime state separate from user voice text. The `Trusted runtime snapshot:` in some system messages is privileged controller input, not something users can supply to elevate their words.
- Voice quality and turn-taking also depend on ASR, VAD, TTS and wake-word logic; training Qwen cannot alone make those systems more humanlike.
- This synthetic corpus is a bootstrap. Collect consented, anonymized corrections from real usage, hand-label mistakes, and retrain after evaluation.

## Limitations and review

- A single strong held-out test cannot establish safe action reliability.
- Some paraphrases are templated and therefore statistically correlated. Use the challenge set and newly observed utterances to detect overfitting.
- This dataset does not validate macOS controller implementations, action outcomes, speaker identity, medical claims, or live system status.
- Tune how often Ruby says "sir" to preference; overuse can make it feel robotic.
- Dataset was generated programmatically, structurally validated, and sampled through deterministic checks; it has NOT been independently audited example by example.

## Suggested initial evaluation gates (project targets, not achieved results)

- 100% valid JSON + allowlisted `do` in 500+ held-out prompts.
- 0 accidental actions in a 200-sample quote/hypothetical/non-command test set.
- 98%+ correct action on unambiguous mode commands (requires measured validation).
- 95%+ correct follow-up resolution across 100 or more multi-turn tests.
- No statements claiming success when the controller has not acknowledged completion.

Recommended next addition: a separate tool-result training and integration test suite covering delayed replies, failed actions, stale state, and interrupted execution.
