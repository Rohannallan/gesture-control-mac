# Test fixtures

## recordings/

Hand-landmark sessions from the development Mac, in recording format version 1 (the V1
single-file format described in `recordings/README.md`, which V2 still reads). They were captured with the V0 feasibility recorder and converted:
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
| `pointer_targets` | 16 s of moving the cursor between targets, no pinching (clicking off) |
| `single_clicks_drag_mode` | 21 s: nine separate clicks on targets, drag mode on |
| `scroll_travel` | 15 s: five scroll strokes with real hand travel, two one way and three back |
| `drag_window` | 9.5 s: one intentional drag held for 7.6 s |
| `drag_hand_leaves` | 12 s: two drags, each ended by taking the hand out of the frame |
| `hand_enters` | 4 s: the hand comes into view after 1.8 s away, reading as pinched for its first five frames |
| `scroll_ends_index_down` | 5.5 s of the scroll acceptance take: three scroll strokes, the first ending with the index finger still on the thumb |

The last six are slices of one-scenario takes recorded with `--record` on 16 November 2026
(`hand_enters` is the opening of the pointer take).
Like `double_pinch_drag_mode` they begin with one empty frame and the toggles that were on.

The takes above them were not recorded as an intentional drag, a scroll with deliberate hand
travel, or a hand leaving the frame. The older drag, hand-loss and dropout scenarios in
`test_replay_regressions.py` are built from them: the held pinch replayed in drag mode, and
frames removed to imitate lost tracking. They are kept alongside the real takes. The
scroll-dropout scenario still rests only on removed frames: no take has the hand vanishing
in the middle of a scroll stroke.

## expected/

What the code produces for each replay scenario: the gesture state on every frame, every
button and scroll event, and every cursor position, on a fake 1000×800 display. They began as
the output of the code at tag `v0-feasibility-pass` and have been regenerated only for the
deliberate changes listed in `docs/V1_NOTES.md`. `test_replay_regressions.py` explains how
and when to regenerate them.
