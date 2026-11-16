# Recordings

Landmark sessions recorded with `python -m gesture_control --record NAME` land here as `NAME.jsonl`.
They are git-ignored: nothing recorded leaves this Mac unless you move it deliberately.

## Format (version 1)

A JSON Lines text file: one JSON object per line. No camera images are stored.

```
{"format":"gesture-control-recording","version":1,"width":640,"height":480}
{"t":0.0,"hand":[[0.51234,0.40211],[0.49876,0.38001], ... 21 points ... ]}
{"t":0.0334,"hand":null}
{"t":0.0334,"toggle":"control"}
```

| Line | Meaning |
|---|---|
| Header (first line) | `width`, `height`: camera frame size in pixels |
| `hand` | One processed camera frame, in order. `t` is seconds since the first frame. The 21 points are MediaPipe's hand landmarks as `[x, y]`, normalized (0..1) to the mirrored frame. `null` means no hand was found |
| `toggle` | `control`, `clicking` or `drag` was flipped after the frame above it. Control and drag start off; clicking starts on |

Every processed frame is written, including frames with no hand, so a replay sees exactly
what the live loop saw.

## Replay

```
.venv/bin/python -m gesture_control.replay recordings/NAME.jsonl --events
```

This runs the recording through the same pipeline as the live app and prints what it would
have sent to macOS. It needs no camera and does not move the mouse.

## Turning a recording into a regression test

1. Record one scenario per file, named for what you did (`drag_window`, `scroll_down_up`).
2. Replay it and check the summary against what you actually did.
3. Copy the file to `tests/fixtures/recordings/` and add a scenario to
   `tests/test_replay_regressions.py`. That copy is committed with the tests.
