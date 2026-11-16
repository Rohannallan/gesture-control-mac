# Test fixtures

## recordings/

Hand-landmark sessions from the development Mac, in the recording format described in
`recordings/README.md`. They were captured with the V0 feasibility recorder and converted:
`t` is seconds from the start of the take, and each frame holds `[x, y]` for the 21 landmarks.
There are no camera images. These takes contain no frames without a hand and no toggles; the
tests add those.

| File | What was recorded |
|---|---|
| `index_pinch_front_a`, `_b` | One long thumb+index pinch, palm toward the camera, hand rotating |
| `index_pinch_side` | Six quick thumb+index pinches (three double pinches), hand side-on |
| `middle_pinch_front_a`, `_b` | Thumb+middle pinches, palm toward the camera |
| `middle_pinch_side` | Three thumb+middle pinches, hand side-on |
| `open_front_a`, `open_side` | Open hand moving around |
| `double_pinch_drag_mode` | 17 s of real use recorded with `--record`: three quick double pinches and three slow single pinches |

None of these was recorded as an intentional drag, a scroll with deliberate hand travel, or a
hand leaving the frame. The drag, hand-loss and dropout scenarios in
`test_replay_regressions.py` are built from them: the held pinch replayed in drag mode, and
frames removed to imitate lost tracking.

## expected/

What the code at tag `v0-feasibility-pass` produced for each replay scenario: the gesture state on
every frame, every button and scroll event, and every cursor position, on a fake 1000×800
display. `test_replay_regressions.py` explains how and when to regenerate them.
