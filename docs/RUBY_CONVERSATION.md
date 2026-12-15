# Ruby conversations on macOS

The [user guide](GUIDE.md#ruby) is the account of who Ruby is and what she will and will not do.
This note is how one conversation turn runs.

Launch Ruby with `.venv/bin/python -m gesture_control --ruby`. With GestureLayer active, say
“Ruby, would one hand be easier?” When Bella offers to switch, say “Yes, do that.”
After a normal reply, “make it shorter” works in the same conversation window. Press Return
in Ruby’s Terminal to interrupt speech and ask a follow-up. Use the view’s q or Escape to
stop the controller independently of the dialogue model.

Ruby uses local Whisper behind Silero VAD for recognition, OpenAI `gpt-6.2-sol` for dialogue,
and Kokoro for speech. The controller validates actions against the session and control
revision and provides the spoken result. Ruby’s Terminal uses its configured microphone.
While she is speaking, only “kill the gesture control”, “bye bye, Ruby” and “Ruby, stop” (or
“Ruby, wait”, “stop talking”, “be quiet” and the like) are heard, and a sentence that is just her
own line is ignored. Her voice keeps what the microphone hears from ending in quiet, so while she
talks it is written down every 2.5 seconds, each piece overlapping the last by a second, and
“Ruby, stop” is found anywhere in it with her name beside it (owner, 8 December 2026: “Ruby speaks
nonstop even when I say Ruby, stop”). “Ruby, stop” between her sentences gets no reply. Either way
a running session's body scan keeps its advice back for `SCAN_HUSH_S`; alerts are never held.
Return still interrupts her and opens the next turn. Without an OpenAI key or a connection she keeps her exact phrases.

Her personality is `Ruby training/personality.txt`; the reply format and the action labels are
added after it in `gesture_control/openai_ruby.py`, so editing the personality cannot break
them. She can propose MEDICAL, COMBINED and WATCH (“keep an eye on me”) as well as the gesture
controls; the controller resolves WATCH to the medical layer when nothing is running and to
combined mode during gesture control. During an incident the controller state carries its
phase, what she noticed and who was reached, so she can explain it and guide him, and the parts
of the person's health profile they agreed to share (only while the incident is open).

To keep memory free on a 16 GB Mac, Whisper (about 2.3 GB) closes after a minute in which no
one spoke and reloads for the next sentence, which adds about 2 to 3 s to that sentence.
OpenAI holds no memory on the Mac. Ruby Wake loads Whisper only to check a wake phrase.

## Check the router, the dialogue model and recognition

Set `RUBY_TIMING=1` to log the timing of completed transcripts, model work, and playback.

```sh
.venv/bin/python -m experiments.ruby_voice_eval router
.venv/bin/python -m experiments.ruby_voice_eval model                    # billed, about 2 cents
.venv/bin/python -m experiments.ruby_voice_eval model --model gpt-6-luna  # compare another model
.venv/bin/python -m experiments.ruby_voice_eval make-audio /tmp/ruby-eval-audio --voices Samantha Rishi
.venv/bin/python -m experiments.ruby_voice_eval asr /tmp/ruby-eval-audio/manifest.jsonl
```

`router` checks, without any model, that quoted, negated and hypothetical requests never
run and that a yes or no settles an offer. `model` asks OpenAI the 24 prompts in
`MODEL_CASES` and reports valid replies, correct labels, answer anchors, actions proposed
when none was asked for, and reply times. On 4 December 2026 gpt-6.2-sol gave 24 valid
replies, 21 correct labels, 6 of 6 anchors, 0 unwanted actions, and a median of 1.3 s with the
personality of that day.
Read the full responses it prints for factual errors and unsupported success claims.

The ASR runner also accepts an existing manifest with one JSON object per line containing
an `audio` file relative to the manifest and the reference `text`. Use mono 16-bit WAV at
16 kHz. The supplied synthetic audio exercises the tools and gives a reproducible check.
A microphone trial is needed to evaluate room noise, accents, wake accuracy, and audible
turn timing in actual use.

Who Ruby is, the owner's decisions about her, her visual concept and the plan to lower her
OpenAI cost: `docs/ruby/PERSONALITY.md`.
