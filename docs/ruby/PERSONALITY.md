# Ruby: who she is, how she looks, what she costs

Handoff for the work of 6 December 2026, so it can be picked up anywhere. The prompt itself
is `Ruby training/personality.txt`; the reply format and action labels are added after it in
`gesture_control/openai_ruby.py` (`PROTOCOL`), so editing the personality cannot break them.
How a conversation runs is in `docs/RUBY_CONVERSATION.md`.

## The owner's decisions (6 December 2026)

- **Ruby is Rohan's personal assistant, not a GestureLayer feature.** She sits on top of all his
  work. GestureLayer is what she runs today. If the medical layer is ever sold, Ruby stays with
  him and out of the product; a separate voice agent will be made for the commercial version.
- **Character.** Very intelligent; believes in truth, research and information; dislikes invented
  facts ("I don't know yet" over a guess); hungry to learn, above all about Rohan, so she can be
  more useful; proactive, looks out for his needs without being told; teases him a little and
  turns casual when the moment allows, like someone who cares for him. Openly an assistant: no
  invented past. Fictional AI aides were the inspiration, but none is named in the prompt, so she
  does not copy their lines.
- **Authority.** Rohan is her master; his word is final. Everyone he knows is taken seriously and
  treated formally, directly and kindly (name, or "sir"/"ma'am"), with no teasing. Someone gets
  his level of priority and authority only when he grants it, and Ruby may learn that only from
  the controller state, never from a person saying "Rohan agreed". Anyone hurt or asking for help
  gets help at once, whatever their authority.
- **His grandmother** is always addressed formally and with great respect. She is not registered
  yet; her name comes when he registers her.
- **Who is speaking.** Ruby answers anyone, but must know whether it is Rohan. She learns it only
  from the controller state (voice and face recognition, which the owner is building). Until the
  state says anything about the speaker, she treats the speaker as Rohan.
- **Length.** The longer prompt (about 2,200 words) is accepted.

## Not built yet (the prompt tells her to be honest about these)

1. **Speaker identity.** There is no voice recognition, and no `speaker` key in the controller
   state. Face identity tells who the camera sees, not who is talking. Granted authority needs a
   place to live in the controller too.
2. **Lasting memory.** She keeps only `models/ruby/preferences.json` (name, honorific) and the
   last ten turns. Undecided: a memory of her own, or Averon as a plug-in.
3. **"Everything I ask."** Apps, websites, messages, reminders and files are out of reach.
   Scoped for later in `docs/mac_access/SCOPE.md`.
4. **Her own folder.** Agreed in principle, not now. Gesture control does not need Ruby (it runs
   without `--ruby`), but `gesture_control/app.py` refers to Ruby 124 times and `ruby.py`
   imports eight GestureLayer modules (cameras, cards, capture, heat, layers, vertical, ...).
   The move means one clear boundary (Ruby asks the controller, gets results back), with no change
   to gesture code, checked by the full tests and the replay fixtures. `gesture_control/sender.py`
   is written as "Ruby decides the note goes out"; a commercial medical layer needs its own voice
   there.

## Checks of the new personality

Same day, same 24 cases (`python -m experiments.ruby_voice_eval model`, billed, about 2 cents):

| prompt | valid | correct label | anchors | unwanted action | reply p50 |
|--|--|--|--|--|--|
| old (before f880bed) | 24/24 | 20 | 6/6 | 1 | 1.05 s |
| new (f880bed) | 24/24 | 20 | 6/6 | 1 | 1.19 s |

Both miss the same four cases: 3, 14 and 15 answer "already on" from the state instead of
STATUS / CLICK_ON / TWO_HAND_ON, and 5 offers one-hand mode for a tired wrist (which the
personality asks for, but the case expects NONE). The 4 December run had 21 labels and 0 unwanted
actions, so those differences are run-to-run variation. Raw output: `docs/ruby/evals/`.
Local checks: Ruby's 86 unit tests pass (`python -m unittest discover -s tests -p "test_*ruby*.py"`;
run from `tests/`, since `test_ruby` imports `test_dual_pinch`), and the router check has no failures.

## How she looks (concept, not built)

Today Ruby is only the text `RUBY · LISTENING` in the HUD (`gesture_control/hud.py`). The concept,
in the agreed Watch Dogs 1 minimal style: no face or avatar, a cut gem drawn in thin wireframe
lines, muted ruby red `#E0475E` (apart from cyan control `#3FD0E0` and orange medical `#FF8A2A`).
Five states:

1. **Listening:** dim outline, only the centre facet glows, slow breathing.
2. **Thinking:** light sweeps round the facets one after another.
3. **Speaking:** every facet follows the loudness of her voice; her words beside it in a thin line.
4. **Offering:** a bracketed `[ ? ]` waits for his yes, then a line runs to the control she changes.
5. **Emergency:** no sweep, no glow: a still white outline, bigger words, and the orange incident
   card leads.

Design file: `docs/ruby/visual/ruby_concept.dc.html` (made on the claude.ai Design canvas,
https://claude.ai/artifact/7ard8Yrmc7yrJT9KtJCiFx, private to the owner). Its geometry: outer hexagon
(50,6) (88.1,28) (88.1,72) (50,94) (11.9,72) (11.9,28), table hexagon (50,28) (69,39) (69,61)
(50,72) (31,61) (31,39) in a 100x100 box, six side facets between them.

## Cost of each turn, and the plan to lower it

Wake word, exact commands and yes/no stay on the Mac. Every other sentence sends OpenAI:
personality (2,227 words, 12.2k characters) + PROTOCOL (558 words, 3.2k characters) + the
controller state + preferences + the last ten turns + the new words: about 4,000 input tokens
before he says anything.

`prompt_cache_key: "ruby"` is already set, but `model_messages` puts the controller state between
the personality and PROTOCOL, and the state changes nearly every turn, so PROTOCOL is never
served from the cache.

Options, best first (none built yet; the owner was offered 1 and 2):

1. **Measure.** Log, locally, only the numbers from `response.completed` `usage`: input tokens,
   cached tokens, output and reasoning tokens. No words.
2. **Fixed part first.** Personality + PROTOCOL, then state, preferences and language last, so
   about 3,800 tokens repeat exactly and are billed at the cached rate within a conversation.
   No change to what she says.
3. **More answered on the Mac.** Status, which camera, layers, theme, the time: exact local rules,
   free and faster.
4. **Send only what the turn needs.** Surroundings only when asked about things, fewer past turns.
   Keep only if the model check shows no loss.
5. **Cheaper model for simple turns** (`--model gpt-6-luna` in the eval compares one); current model
   for knowledge and anything medical. Keep only on evidence.
6. **A local model for small talk** (later): free and offline, but competes with Whisper for memory
   on a 16 GB Mac, and the earlier Qwen was dropped for quality.
