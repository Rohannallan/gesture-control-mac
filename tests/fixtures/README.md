# Test fixtures

## recordings/

Hand-landmark sessions captured with the V0 recorder (keys `1`–`3` in `gesture_v0.py`) on the
development Mac. Each row is one processed camera frame: `label, t, w, h`, then `x, y, z` for
the 21 MediaPipe image landmarks, normalized to the mirrored 640×480 frame. `t` is seconds
from the start of the take. There are no camera images, and the 3D world landmarks the
recorder also writes were dropped because V0 does not use them.

| File | What was recorded |
|---|---|
| `index_pinch_front_a`, `_b` | One long thumb+index pinch, palm toward the camera, hand rotating |
| `index_pinch_side` | Six quick thumb+index pinches (three double pinches), hand side-on |
| `middle_pinch_front_a`, `_b` | Thumb+middle pinches, palm toward the camera |
| `middle_pinch_side` | Three thumb+middle pinches, hand side-on |
| `open_front_a`, `open_side` | Open hand moving around |

None of these was recorded as an intentional drag, a scroll with deliberate hand travel, or a
hand leaving the frame. The drag, hand-loss and dropout scenarios in
`test_replay_regressions.py` are built from them: the held pinch replayed in drag mode, and
frames removed to imitate lost tracking.

## expected/

What V0 at tag `v0-feasibility-pass` produced for each replay scenario: the gesture state on
every frame, every button and scroll event, and every cursor position, on a fake 1000×800
display. `test_replay_regressions.py` explains how and when to regenerate them.
