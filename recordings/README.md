# Recordings

Sessions recorded with `python -m gesture_control --record NAME` land here, each in its own
folder `NAME/`. Ruby sessions also save here with a timestamped name by default. These
folders are git-ignored. The recordings stay on this Mac and contain measurements and
gesture events.

```
recordings/NAME/
    manifest.json       what was recorded, with which code, camera, display and tuning
    signals.jsonl.gz    one JSON object per line, in order
    annotations.jsonl   moments you marked while recording
    analysis.md         local movement report for an analysis session
    terminal.log        diagnostics from a Ruby-launched session
```

## Recording

```
.venv/bin/python -m gesture_control --record NAME
.venv/bin/python -m gesture_control --record NAME --label "experiment A" --notes "relaxed hand"
```

A name can be used once. While recording, the number keys mark the current moment (the
preview window must be focused):

| Key | Marker |
|---|---|
| 1 | `expected_click` |
| 2 | `expected_scroll_start` |
| 3 | `expected_scroll_end` |
| 4 | `expected_drag` |
| 5 | `expected_no_action` |
| 6 | `pointer_target` |
| 7 | `hand_stationary` |
| 8 | `hand_intentional_move` |
| 9 | `head_turned_away` |

## Format (version 2)

`signals.jsonl.gz` is gzip-compressed JSON Lines. Each line has a `record_type`, the
`schema_version` of the frames in it, and a `timestamp_ns` (nanoseconds on the monotonic clock).

| `record_type` | Meaning |
|---|---|
| `signal_frame` | One processed camera frame. `raw`: what was measured (Level 1). `derived`: values computed from it (Level 2). `intent`: what the rules made of it (Level 3). `control`: each hand's control state, with the pointer before and after smoothing. `commands`: what was sent to macOS |
| `camera_stall` | A moment the camera delivered nothing. Everything above except `raw` |
| `toggle` | `control`, `clicking` or `drag` was flipped after the line above it. Control and drag start off; clicking starts on |

The frames themselves are described in `docs/v2/SIGNAL_SCHEMA.md` and defined in
`gesture_control/signals.py`. Numbers are written in full, not rounded, so a replay starts
from exactly what the live program saw.

`manifest.json` holds the format and schema versions, the session name, when it was made, the
git commit and branch, the camera and display, every tuning value in force, a checksum of
each model file, the label and notes, and at the end the frame count and how many records
were dropped. Records are dropped, never queued without limit, if the disk cannot keep up:
recording must not slow the cursor.

If the program is killed outright while recording, the file is cut short. It still loads up
to the last flush (about a second before the end) and the replay says so.

### Version 1

Recordings made by V1 are single files, `NAME.jsonl`: a header line, then `{"t", "hand"}`
lines with `[x, y]` for one hand's 21 landmarks (or `null`), and `{"t", "toggle"}` lines. They
still load and replay. V2 no longer writes them.

## Replay

```
.venv/bin/python -m gesture_control.replay recordings/NAME --events
.venv/bin/python -m gesture_control.replay recordings/NAME --verify
```

This runs the recorded raw frames through the same pipeline as the live app, on the recorded
timestamps, and prints what it would have sent to macOS. It needs no camera and never moves
the mouse. `--verify` compares everything the replay produces with what the live run wrote
down; with unchanged code and tuning there are no differences.

## Turning a recording into a regression test

1. Record one scenario per session, named for what you did (`drag_window`, `scroll_down_up`).
2. Replay it and check the summary against what you actually did.
3. Copy it to `tests/fixtures/recordings/` and add a scenario to
   `tests/test_replay_regressions.py`. That copy is committed with the tests.
