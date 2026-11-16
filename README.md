# Gesture Control Mac — V0 feasibility prototype

Built-in Mac camera → hand landmarks → cursor → pinch click.

This is a throwaway prototype that answers one question: **can the Mac's built-in camera
track one hand well enough to make cursor control and pinch-to-click usable?**
The full brief is in `Gesture_Control_Mac_V0_Feasibility_Document.docx`.

Everything runs locally. No cloud, no telemetry, and no camera frame is saved or leaves the Mac.

## Setup (once)

Needs Python 3.12 (MediaPipe does not support newer versions yet) and [uv](https://docs.astral.sh/uv/).

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
mkdir -p models
curl -L -o models/hand_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task
```

The model download is the only step that needs internet. Nothing is fetched at runtime.

### macOS permissions

Grant both to the app you launch Python from (Terminal, iTerm, your IDE), under
System Settings → Privacy & Security, then restart that app:

- **Camera** — to read the built-in camera.
- **Accessibility** — to move the cursor and click. Without it macOS silently ignores the events.

## Run

```sh
.venv/bin/python gesture_v0.py
```

A preview window opens with the hand landmarks, FPS and measurements. Mouse control starts **off**.
The preview window must be focused for the keys to work.

| Key | Action |
|---|---|
| `m` | Toggle mouse control |
| `c` | Toggle pinch click (on by default) |
| `d` | Toggle drag: pinch-hold drags instead of clicking |
| `r` | Reset metrics |
| `q` / `Esc` | Quit and print the metrics summary |

Taking your hand out of view always gives the mouse back.

### Reading the preview

The box at the bottom right says whether this program is moving the mouse: grey **MOUSE
CONTROL OFF**, green **MOUSE CONTROL ON**, or red if control is on but macOS is ignoring the
events because Accessibility permission is missing. The lines at the top follow a frame through
the program, so you can see where something goes wrong:

| Line | What it tells you |
|---|---|
| `camera … processed … skipped … stalls` | Frames per second from the camera and through the program; camera frames never processed; waits with no frame at all |
| `hand … dropouts … infer … frame->cursor` | Whether a hand was found, how often it was lost, and how long the hand model and the whole frame took |
| `index … middle …` | The two pinch readings, next to the values they must cross to click or scroll |
| `mode …` | What the program thinks you are doing: `point`, `PINCH`, `HOLD`, `DRAG`, `SCROLL`, `settling`, `no hand`, or a gesture being `kept` through a brief loss |
| `pointer raw … filtered … sent` | Screen position before smoothing, after smoothing, and as last sent to macOS |
| `[m] … [c] … [d] …` | The three toggles |
| `REC name: N frames` | Shown only while recording |
Quitting, Ctrl-C, closing the terminal window or the camera stopping all release the mouse
button first, so a drag in progress cannot be left stuck.

## How it works

- The blue rectangle in the preview is the active region. It maps to the whole primary display.
- The index fingertip drives the cursor, smoothed with a One Euro filter. While a pinch is closing
  the cursor follows the index knuckle instead, so curling the finger does not drag it off target.
- Pinch = thumb-tip to index-tip distance ÷ hand size, with separate enter and exit thresholds.
- Pinching pulls the fingertip toward the thumb, so the click lands where the cursor was
  120 ms earlier and the cursor holds still while pinched.
- Double pinch = two thumb+index pinches within 0.5 s at the same spot. The second one is
  sent as a double-click, which opens files, folders and apps.
- Scroll = hold a thumb+middle-finger pinch and move the hand up or down. The cursor holds
  still and the page follows the hand.
- A hand that has just come into view cannot click or scroll for its first half second, because
  a half-visible hand can look like a pinch.
- The middle finger tells the two gestures apart: near the thumb means scroll, well clear of
  it lets the index pinch click. So keep the middle finger extended when clicking.

All tuning values live in `gesture_control/config.py`.

## Tests

```
.venv/bin/python -m unittest discover -s tests
```

The tests run the real `gesture_v0.py` loop on scripted and recorded hand landmarks, with the
camera, the hand model and macOS event posting replaced. They need no camera, no model file
and no permissions, and they do not move the mouse. They pin down the behaviour that passed
feasibility testing, so the V1 work can be checked against it. See `tests/fixtures/README.md`
for the recordings.

## Recording and replay

Record a run's hand landmarks (never camera images) to `recordings/NAME.jsonl`:

```
.venv/bin/python gesture_v0.py --record NAME
```

Replay a recording through the same gesture code the live app uses, with no camera and
without touching the mouse:

```
.venv/bin/python -m gesture_control.replay recordings/NAME.jsonl
.venv/bin/python -m gesture_control.replay recordings/NAME.jsonl --events
```

Recordings stay on this Mac: `recordings/*.jsonl` is git-ignored. See `recordings/README.md`
for the file format and for how a recording becomes a regression test.

## Running the feasibility test

Follow the protocol in section 8 of the brief and record the outcome in `RESULTS.md`.
The summary printed on quit gives FPS, detection rate, dropouts, inference time and
frame-to-cursor latency. That latency figure excludes the camera's own sensor delay (about one frame).
