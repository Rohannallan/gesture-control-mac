# Ruby Phase 1 commands

Run the shell commands below in Terminal on the Mac with the GestureLayer checkout.

```sh
cd '/Users/rohanparthasarathy/Desktop/Gesture-control'
ruby_training="$HOME/Library/Application Support/GestureLayer/ruby-intent/phase-1"
```

## Wake and stop Ruby

- Say **“Ruby, wake up”** or **“It's time to wake up, Ruby”** to open Ruby's Terminal.
- Say **“Ruby, start the gesture control”** after Bella finishes. GestureLayer opens a second Terminal.
- Say **“Ruby, deactivate gesture control”** to end the gesture session and leave Ruby awake.
- Press **Ctrl+C** in Ruby's Terminal to quit Ruby and return to wake listening.

To turn off wake listening manually, first quit Ruby if her Terminal is active, then run:

```sh
.venv/bin/python -m gesture_control.ruby_wake stop
```

To start the wake helper again:

```sh
open "$HOME/Applications/Ruby Wake.app"
```

To start Ruby directly in the current Terminal:

```sh
.venv/bin/python -m gesture_control --ruby
```

## Inspect and use the Phase 1 model

The original text sets, editable JSONL, and versioned model runs are in `ruby_training`
outside Git. `v1/intent-model.npz` is the checkpoint trained on both sets. `v1/metrics.json`
contains grouped five-fold results, and `v1/held-out.jsonl` contains every held-out test
prediction. Equivalent normalized phrases stay together in the holdout scheme. Near
paraphrases can appear in different folds.

```sh
cat "$ruby_training/v1/metrics.json"
.venv/bin/python -m experiments.ruby_intent predict \
  "$ruby_training/v1/intent-model.npz" 'Start GestureLayer, Ruby. No, wait, don’t.'
```

The offline command prints predicted labels and whether the text contains “Ruby.”
The live voice listener continues to use its existing command recognition. Phase 1
tests text and has no ground-truth labels for speaker addressing, speech timing, or
previous conversation turns.

## Edit and retrain

To re-import clean copies of the two original sets into a new file:

```sh
.venv/bin/python -m experiments.ruby_intent prepare \
  "$ruby_training/set-1.txt" "$ruby_training/set-2.txt" \
  "$ruby_training/reimport.jsonl"
```

For a different training version, copy the JSONL to a new file and edit the examples or
labels there. Keep the prior file and model so you can compare them later.

```sh
cp -n "$ruby_training/dataset.jsonl" "$ruby_training/dataset-v2.jsonl"
open -t "$ruby_training/dataset-v2.jsonl"
```

After saving your edits, run the trainer with a fresh output directory:

```sh
.venv/bin/python -m experiments.ruby_intent train \
  "$ruby_training/dataset-v2.jsonl" "$ruby_training/v2"
```

The trainer evaluates the held-out folds, then fits a checkpoint on all examples in that
version. To compare with the first model, point `predict` at `v1/intent-model.npz`.
