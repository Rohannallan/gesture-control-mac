# Ruby wake training and diagnosis

Ruby's background listener accepts “Ruby, wake up,” “Wake up, Ruby,” and the
“time to wake up” variants with her name at either end. When the dedicated Ruby
Terminal is open and ready, Bella says “I'm here, Sir.” The gesture camera starts
when you give Ruby the separate start command.

## How a wake is decided

openWakeWord (`models/wake/ruby.onnx`, trained with `gesture_control.train_wake`) scores the
microphone. When the score holds for about half a second, Ruby Wake keeps the last three
seconds, trims them to speech with Silero VAD, and loads Whisper to read them. Ruby opens only
when that text holds a whole wake phrase that is not refused ("don't wake up, Ruby"). Whisper is
closed again straight away, so nothing large stays in memory while Ruby sleeps.

## Diagnose a missed wake

Look at the local helper log to see whether it's listening or Ruby's Terminal
is already awake. The helper pauses its microphone while Ruby handles commands.

```sh
tail -n 12 "$HOME/Library/Application Support/GestureLayer/ruby-wake/status.log"
```

Each check prints `Wake check heard: '...'` in that log, with the words Whisper read. If the
score never fires, the log shows no check at all: retrain the wake model with more of your
recordings.
