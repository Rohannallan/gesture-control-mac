# Gesture Control Mac

Control the Mac's cursor with one hand in front of the built-in camera: point to move, pinch
to click, double pinch to open, pinch and hold to drag, and pinch with the middle finger to
scroll.

Everything runs on the Mac. No camera frame, hand position, recording or metric is uploaded,
and the program makes no network connection. Nothing is saved to disk unless you start it in
recording mode, and then only hand positions are saved, never images.

This is V1: the feasibility prototype (V0) rebuilt as a tested, modular codebase with the same
behaviour. The prototype itself is kept at the git tag `v0-feasibility-pass`.

## Gestures

| Gesture | What it does |
|---|---|
| Point with the index finger | Moves the cursor |
| Pinch thumb and index finger | Click |
| Two quick pinches (within half a second, same spot) | Double-click: opens files, folders and apps |
| Pinch and hold, with drag mode on | Drag; open the fingers to drop |
| Pinch thumb and middle finger, move the hand up or down | Scroll |

Keep the middle finger extended when clicking. It is what tells a click from a scroll.

## Requirements

- A Mac with a built-in camera. Built and tested on a MacBook Air (Apple M5), macOS 26.6.2.
- Python 3.12 (3.12.8 was used). MediaPipe did not support newer versions when this was written.
- [uv](https://docs.astral.sh/uv/) to create the environment, or plain `venv` and `pip` (below).
- An internet connection once, for the packages and the hand model. None is needed to run.

## Setup (once)

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
mkdir -p models
curl -L -o models/hand_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task
curl -L -o models/face_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task
```

The second model is for head tracking (which way the head is turned, never the eyes or the
expression). Without it the program runs as before and the preview says head tracking is off.

Without uv, replace the first two lines with:

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

`requirements.txt` pins the four packages used: MediaPipe (hand model), OpenCV (camera and
preview), NumPy, and PyObjC's Quartz bindings (mouse and scroll events).

### macOS permissions

macOS grants these to the app you start Python from, not to Python itself: Terminal, iTerm or
your editor. Under System Settings → Privacy & Security, give that app:

- **Camera**, to read the built-in camera. Without it the program stops with a message saying so.
- **Accessibility**, to move the cursor and click. Without it macOS silently ignores the
  events; the program prints a warning at start and the preview shows a red box when control is on.

Quit and reopen that app after granting either one.

## Run

```sh
.venv/bin/python -m gesture_control
```

A preview window opens showing the camera image, the tracked hand and status lines. Mouse
control starts **off**, so nothing moves until you press `m`. Click the preview window first:
it has to be the focused window for the keys to work.

| Key | Action |
|---|---|
| `m` | Mouse control on/off |
| `c` | Pinch click on/off (starts on) |
| `d` | Drag mode on/off: a held pinch drags instead of clicking at once |
| `r` | Reset the metrics |
| `q` / `Esc` | Quit and print a metrics summary |

Taking your hand out of view always gives the mouse back.
Quitting, Ctrl-C, closing the terminal window or the camera stopping all release the mouse
button first, so a drag in progress cannot be left stuck.

`.venv/bin/python gesture_v0.py`, the command used during feasibility testing, starts the same program.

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

## Scope and limitations

V1 covers one hand, the built-in camera, the primary display, and vertical scrolling. It does
not cover external cameras, two hands, more than one display, horizontal scrolling or custom
gestures.

Known limits:

- **Hand angle.** Clicks fail when the hand is turned steeply: edge-on to the camera, or with
  the fingers pointing at it. In one recording of pinches at many angles, 14 of 21 clicked.
  Facing the palm roughly toward the camera works best.
- **Tuned for one setup.** The thresholds in `gesture_control/config.py` come from one person's
  hand, one Mac and one room. Treat them as starting values.
- **Half-second wait on entry.** A hand that has just come into view cannot click or scroll
  for its first half second.
- **Hand leaving mid-drag.** After about a quarter of a second out of view the drag is dropped.
- **Response time.** A pinch is recognised 70–100 ms after it closes, at best: the camera runs
  at 30 frames per second and a pinch must be seen on two frames.
- **A scroll can end in a click** if the index finger is still touching the thumb when the
  middle finger lifts, and a drag held with a loose pinch can be let go and picked up again.
- **The preview window must stay open**, and focused when you press a key. There is no
  background mode and no settings screen.
- **A force-quit cannot be caught.** If the program is killed outright (`kill -9`) during a
  drag, one real click on the trackpad clears the held button.

## How it works

```
camera → hand model → gesture recognition → pointer tracking → interaction → macOS events
```

- The blue rectangle in the preview is the active region. It maps to the whole primary display.
  It stops short of the bottom and right of the image so that the whole hand is still in view
  when the pointer is at those edges of the screen.
- The index fingertip drives the cursor, smoothed with a One Euro filter. While a pinch is closing
  the cursor follows the index knuckle instead, so curling the finger does not drag it off target.
- Pinch = thumb-tip to fingertip distance ÷ hand size, with separate enter and exit thresholds,
  and it must hold for two frames before it counts.
- Pinching pulls the fingertip toward the thumb, so the click lands where the cursor was
  120 ms earlier and the cursor holds still while pinched.
- A double pinch sends a real macOS double-click, with the second click placed exactly on the first.
- The middle finger tells the two gestures apart: near the thumb means scroll, well clear of
  it lets the index pinch click.
- A scroll or drag survives a quarter of a second of blur or lost tracking.
- Only the newest camera frame is processed. Frames the program is too slow for are dropped,
  never queued, so the cursor does not fall behind.

| File | Responsibility |
|---|---|
| `gesture_control/app.py` | The program: camera loop, preview window, keys, `--record` |
| `gesture_control/config.py` | Every tuning value, with the reason for each |
| `gesture_control/capture.py` | Opens the camera and keeps only the newest frame |
| `gesture_control/perception.py` | The hand model and the face model; the only code that uses MediaPipe |
| `gesture_control/head.py` | Runs the face model on its own thread, so it can never hold up the cursor |
| `gesture_control/gestures.py` | Decides whether a click pinch or a scroll pinch is active |
| `gesture_control/tracking.py` | Which part of the hand steers the cursor, and the smoothing |
| `gesture_control/mapping.py` | Camera image → active region → screen |
| `gesture_control/interaction.py` | Turns gestures into move, press, release, drag and scroll commands |
| `gesture_control/output.py` | Sends those commands to macOS; the only code that uses Quartz |
| `gesture_control/pipeline.py` | The per-frame path shared by the live program and replay, and which hand owns the cursor |
| `gesture_control/signals.py` | The raw, derived and intent frames passed between the layers |
| `gesture_control/identity.py` | Which detected hand is which, from frame to frame |
| `gesture_control/derive.py` | Signals computed from the raw frame alone |
| `gesture_control/intent.py` | What the hands are taken to be doing, from named rules |
| `gesture_control/recording.py`, `replay.py` | Recording signal sessions and replaying them |
| `gesture_control/diagnostics.py` | Metrics and the preview overlay |

## Tests

```sh
.venv/bin/python -m unittest discover -s tests
```

The tests run the real program loop on scripted and recorded hand positions, with the camera,
the hand model and macOS event posting replaced. They need no camera, no model file and no
permissions, and they do not move the mouse. Recorded sessions are compared event by event
with stored baselines, so a change in behaviour shows up as a failing test. See
`tests/fixtures/README.md`.

## Recording and replay

Record a run's measurements (never camera images) to the folder `recordings/NAME/`:

```sh
.venv/bin/python -m gesture_control --record NAME
```

Replay a recording through the same gesture code the live program uses, with no camera and
without touching the mouse:

```sh
.venv/bin/python -m gesture_control.replay recordings/NAME
.venv/bin/python -m gesture_control.replay recordings/NAME --events
.venv/bin/python -m gesture_control.replay recordings/NAME --verify
```

`--verify` checks that the replay reproduces exactly what the live run recorded. Recordings
made by V1 (`recordings/NAME.jsonl`) still replay.

Recordings stay on this Mac: everything in `recordings/` is git-ignored. See
`recordings/README.md` for the format, the marker keys, and how a recording becomes a
regression test.

Tune from recordings, not by guessing: record the gesture that misbehaves, replay it with a
candidate value, and count the outcomes. `docs/V1_NOTES.md` lists every change made that way,
with its evidence, and what was tried and rejected.

## Documents

| File | What it is |
|---|---|
| `docs/V1_NOTES.md` | Behaviour changes since V0, with the measurements behind each |
| `docs/V2_NOTES.md` | What each V2 phase did and measured, and where it departs from the V2 documents |
| `docs/v2/` | The V2 scope, technical contract, signal schema, plans and test plan |
| `docs/experiments/` | One write-up per signal experiment: hypothesis, recordings, numbers, decision |
| `experiments/` | The scripts that produced those numbers; they read recordings and change nothing |
| `docs/v1/` | The V1 scope, technical contract, implementation plan and test plan |
| `docs/V1_ACCEPTANCE.md` | The V1 acceptance run: what was tested and what the recordings show |
| `RESULTS.md` | The V0 feasibility result |
| `AGENTS.md` | Rules for coding agents working in this repository |
