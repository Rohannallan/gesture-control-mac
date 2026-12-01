# Ruby wake training and diagnosis

Ruby's background listener accepts “Ruby, wake up,” “Wake up, Ruby,” and the
“time to wake up” variants with her name at either end. When the dedicated Ruby
Terminal is open and ready, Bella says “I'm here, Sir.” The gesture camera starts
when you give Ruby the separate start command.

## Train or test wake intent offline

Run from the GestureLayer checkout on your Mac.

```sh
cd '/Users/rohanparthasarathy/Desktop/Gesture-control'
ruby_wake_training="$HOME/Library/Application Support/GestureLayer/ruby-intent/wake"
.venv/bin/python -m experiments.ruby_wake_intent predict \
  "$ruby_wake_training/v1/wake-intent.npz" 'Rise and shine, Ruby.'
cat "$ruby_wake_training/v1/metrics.json"
```

The dataset contains 120 wake requests, 20 wake-and-command examples, and 25
no-wake examples. Compound examples have a separate follow-up action label.
The model is for evaluation. The live wake helper continues to use Vosk's
constrained wake grammar, and the commands still wait for Ruby's active session.

To create a new checkpoint, copy the dataset, edit the copies, and train to a
fresh directory.

```sh
cp -n "$ruby_wake_training/wake-training.txt" "$ruby_wake_training/wake-training-v2.txt"
open -t "$ruby_wake_training/wake-training-v2.txt"
.venv/bin/python -m experiments.ruby_wake_intent train \
  "$ruby_wake_training/wake-training-v2.txt" "$ruby_wake_training/v2"
```

## Diagnose a missed wake

Look at the local helper log to see whether it's listening or Ruby's Terminal
is already awake. The helper pauses its microphone while Ruby handles commands.

```sh
tail -n 12 "$HOME/Library/Application Support/GestureLayer/ruby-wake/status.log"
```

Replay a short 16-bit mono PCM WAV recording of an attempted wake. The diagnostic
prints the decoded words, their Vosk confidence, and the wake decision. It reads
the file locally and cannot open Ruby, start the camera, or expose the clip to Git.

```sh
.venv/bin/python -m experiments.ruby_wake_intent diagnose '/absolute/path/to/wake-attempt.wav'
```
