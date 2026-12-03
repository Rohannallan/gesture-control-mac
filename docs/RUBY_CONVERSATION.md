# Ruby conversations on macOS

Launch Ruby with `.venv/bin/python -m gesture_control --ruby`. With GestureLayer active, say
“Ruby, would one hand be easier?” When Bella offers to switch, say “Yes, do that.”
After a normal reply, “make it shorter” works in the same conversation window. Press Return
in Ruby’s Terminal to interrupt speech and ask a follow-up. Use the view’s q or Escape to
stop the controller independently of the dialogue model.

Ruby uses local Whisper behind Silero VAD for recognition, OpenAI `gpt-6.2-sol` for dialogue
(local MLX Qwen when no OpenAI key is set up), and Kokoro for speech. The
controller validates actions against the session and control revision and provides the
spoken result. Ruby’s Terminal uses its configured microphone. While she is speaking,
only “kill the gesture control” and “bye bye, Ruby” are heard, and a sentence that is
just her own line is ignored. Return still interrupts her and opens the next turn.

To keep memory free on a 16 GB Mac, both models are closed when unused. Whisper (about
2.3 GB) closes after a minute in which no one spoke and reloads for the next sentence, which
adds about 2 to 3 s to that sentence. The local Qwen 3.5 fallback (about 6 GB) closes
after a minute without a conversation turn and reloads for the next one, which adds about 5 s
to that reply. OpenAI holds no memory on the Mac. Exact
commands never wait for Qwen. Ruby Wake loads Whisper only to check a wake phrase.

## Compare dialogue models and recognition

Ruby resolves the default model to the locally cached MLX Qwen2.5 checkpoint.
Set `RUBY_MODEL_PATH` to an existing local MLX model directory. Set
`RUBY_ADAPTER_PATH=-` to run a base model or give it a path to a compatible adapter.
Set `RUBY_TIMING=1` to log the timing of completed transcripts, model work, and playback.
One spoken run can be timed with the controller active and again with the same action
sequence while Ruby is idle.

```sh
.venv/bin/python -m experiments.ruby_voice_eval router
.venv/bin/python -m experiments.ruby_voice_eval make-audio /tmp/ruby-eval-audio --voices Samantha Rishi
.venv/bin/python -m experiments.ruby_voice_eval asr /tmp/ruby-eval-audio/manifest.jsonl

ruby_mlx="$HOME/Library/Application Support/GestureLayer/ruby-intent/qwen-1.5b/venv/bin/python"
HF_HUB_OFFLINE=1 "$ruby_mlx" -m experiments.ruby_voice_eval model /path/to/local-mlx-model \
  --adapter /path/to/adapter --replay tests/fixtures/recordings/pointer_targets.jsonl
```

Gesture replay times the controller with recorded landmarks at 30 FPS. It does not include
camera inference, Quartz output, or the time for speech to reach the speaker.

The ASR runner also accepts an existing manifest with one JSON object per line containing
an `audio` file relative to the manifest and the reference `text`. Use mono 16-bit WAV at
16 kHz. The supplied synthetic audio exercises the tools and gives a reproducible check.
A microphone trial is needed to evaluate room noise, accents, wake accuracy, and audible
turn timing in actual use.

## Build and train a candidate

The data builder reads V2 and V3 conversation files from `Ruby training/` when present and
adds controller-state, confirmation, and action-result examples. It splits whole scenario
families and writes the same message format as the runtime. Choose a new output directory
for each dataset and checkpoint.

```sh
.venv/bin/python -m experiments.ruby_conversation_data /tmp/ruby-dialogue-v1
HF_HUB_OFFLINE=1 "$ruby_mlx" -m mlx_lm.lora --model /path/to/local-mlx-model \
  --train --data /tmp/ruby-dialogue-v1 --adapter-path /tmp/ruby-dialogue-adapter-v1 \
  --batch-size 1 --num-layers 16 --iters 480 --learning-rate 1e-5 \
  --seed 7 --mask-prompt --grad-checkpoint --max-seq-length 1024 --save-every 160
```

Compare the candidate and installed adapter on the same prompts and listen to multi-turn
replies before selecting a default. The benchmark reports label and speech-format scores
separately. Inspect the full responses for factual errors, unsupported success claims,
and whether Ruby actually did the conversational task.

## Pilot checkpoint

The pilot trained the 1.5B model for 480 steps with a rank-8 adapter. The versioned corpus
and the full benchmark outputs are in
`~/Library/Application Support/GestureLayer/ruby-intent/qwen-1.5b/adapter-conversation-v1/`.

The installed pattern adapter had the strongest action-label score in the 24-prompt check.
The pilot adapter had fewer spurious action proposals and got all six answer anchors.
Try it with the same controller and confirmation rules:

```sh
RUBY_ADAPTER_PATH="$HOME/Library/Application Support/GestureLayer/ruby-intent/qwen-1.5b/adapter-conversation-v1"   .venv/bin/python -m gesture_control --ruby
```
