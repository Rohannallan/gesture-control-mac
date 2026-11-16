# V1 notes

Deliberate changes to the behaviour frozen at tag `v0-feasibility-pass`, newest first.
Refactoring that leaves behaviour unchanged is not listed here.

## The active region stops short of the bottom and right of the camera image

**What changed.** `ACTIVE_REGION` is `(0.075, 0.075, 0.87, 0.72)`: its bottom edge moved from
0.925 to 0.72 of the image and its right edge from 0.925 to 0.87. `SCROLL_GAIN` went from
3000 to 2280 so that scrolling per centimetre of hand travel is what it was.

This departs from the contract's "centre 85%" mapping, on the measurements below.

**Why.** Reported after the acceptance run: the pointer flickers towards the edges. The
recordings show it is not jitter. A hand held still is as steady at the edges as in the centre
(filtered pointer wobble about 1 px median in every zone). It is the hand model losing the
hand for a moment and finding it again: the cursor stalls, then jumps.

**Evidence.** Brief losses (hand back within 0.5 s) across the 13 takes made with the old
region, 14.8 minutes, by pointer height on screen:

| Pointer height | Seconds | Brief losses | Per minute | Hand partly out of view |
|---|---|---|---|---|
| Top half | 589 | 3 | 0.3 | 2% of frames |
| 50–80% down | 246 | 12 | 2.9 | 13% |
| 80–90% down | 35 | 6 | 10.4 | 69% |
| Bottom 10% | 14 | 9 | 37.7 | 85% |

The rest of the hand hangs below the index fingertip by 0.28 of the image height (median,
0.32 at the 75th percentile) and to its right by 0.13 of the width. With the region reaching
0.925, a pointer at the bottom of the screen meant a fifth of the image height's worth of hand
was below the camera's view. Loss rate follows how far the hand sticks out: about 1 a minute
with a margin of 5% or more inside the image, 5–9 a minute within 5% of the edge or beyond it.

With the new region (`edges_trial`, 97 s, 44 s of it in the bottom fifth of the screen):

| | Old region | New region |
|---|---|---|
| Brief losses per minute, bottom fifth of the screen | 22.7 (19 in 50 s) | 1.4 (1 in 44 s) |
| Hand partly out of view, bottom 10% | 85% of frames | 2% |

The owner confirmed live that the bottom is steadier. That take also has 33 clicks, none a
double-click or a scroll.

**Cost.** The same hand movement now moves the cursor 1.32 times further vertically and 1.07
times further horizontally, and any shake is magnified by the same factors. The evidence for
the right edge is thinner than for the bottom (35 s of footage with the old region, 4 s with
the new). The values rest on one person's hand and seating position.

**Not re-tested live.** The scroll speed change was made to keep the feel that had been
accepted; scrolling and dragging have not been tried by the owner with the new region.

**Baselines.** All twenty regenerated, since every cursor position moved. Checked against the
old ones: the gesture state on every frame is identical in all twenty, every press, release
and scroll happens on the same frame, and scroll totals are within 4 px of what they were
(for example -2623 against -2627 on the real scroll take).

## Phase 7: a stalled camera and a killed program release the mouse

**What changed.**

- **Camera stops delivering frames.** If no frame arrives for `CAMERA_STALL_S` (0.2 s), the
  wait is treated as a frame with no hand, and again every 0.2 s. A held drag or scroll then
  ends through its ordinary grace period, about 0.4 s after the last frame. Before, the
  button stayed down for a full second and the program then quit. It still quits after
  `CAMERA_GIVE_UP_S` (1.0 s) without a frame, as before; if frames come back sooner it carries on.
- **`kill` and closing the terminal window.** SIGTERM and SIGHUP now go through the same
  cleanup as `q` and Ctrl-C. Before, they ended the program on the spot, and a drag in
  progress left the button down.

**Why.** The contract's safety rules: a camera failure must reset interaction state, and no
exit may leave a button held. Nothing here was observed going wrong in use; both gaps were
found by reading the code.

**One reset path.** Everything that ends an interaction ends in
`InteractionController._release_in_place()`, which does nothing when no button is held:
control, click or drag toggled; hand lost beyond its grace; camera stalled (as hand lost);
and `shutdown()` from the single `finally` in the app loop (`gesture_control/app.py`), which runs for `q`, Esc,
Ctrl-C, the two signals, a dead camera and any error escaping the loop. The release is the
first thing that `finally` does. Errors are not swallowed: they are reported after the release.

**Not covered.** `kill -9` and a hard crash of the Python process cannot be caught by any
program. A real click on the trackpad clears a stuck button.

**Evidence.** `tests/test_safety.py` starts a drag and then stalls the camera, kills the
camera, presses `q`, raises Ctrl-C, sends each signal, and makes the hand model fail: one
press and one release every time. Removing the stall step or the shutdown call makes those
tests fail. The real app, stopped with SIGTERM after six seconds, printed its metrics summary
and exited 0. Recorded-session baselines are unchanged. With a real camera, 0.2 s is long
enough that one slowed to 5 FPS is not treated as stalled; that figure is a judgement, not
a measurement.

## A hand coming into view has to settle before it can start a gesture

**What changed.** After the hand has been out of view for more than `HAND_GONE_S` (0.5 s), no
click pinch or scroll can start until it has been back in view for `HAND_SETTLE_S` (0.5 s).
The cursor follows it from the first frame as before. Gestures already under way, and the
grace periods that keep a scroll or drag alive through a brief loss, are untouched.

**Why.** The scenario recordings showed a scroll firing as the hand came into the frame,
three times in two takes. A hand entering is half visible and moving fast, and for its first
frames both pinch ratios read 0.15–0.30, which is a scroll pinch as far as the thresholds can
tell. The worst case sent 586 px of scroll in 0.2 s.

**Evidence.** Across the seven raw recordings (about 140 gesture starts), time in view when a
gesture started, split by how long the hand had been away:

| Away for | Gesture started after | What it was |
|---|---|---|
| 3.84 s | 0.02 s | False scroll, 586 px (`pointer_targets`) |
| 1.41 s | 0.02 s | False scroll, nothing sent (`drag_hand_leaves`) |
| 1.04 s | 0.40 s | False scroll, 98 px (`drag_hand_leaves`) |
| 1.21 s | 0.59 s | 0.10 s click at the end of a take, probably not intended |
| 2.33 s | 0.81 s | Real scroll stroke, 1864 px |
| 0.04–0.40 s | 0.06 s, 0.13 s | Held pinches where tracking flickered (`click_angles`) |

Replaying all seven with the rule on removes the three false scrolls and changes no other
gesture. A 0.3 s settle time leaves the 98 px one; 0.6 s starts to delay real gestures. An
absence threshold of 0.25 s instead of 0.5 s drops one of the flicker clicks.

**Cost.** A pinch made within half a second of the hand appearing does nothing until the half
second is up. The margins are thin (0.40 s false against 0.59 s and 0.81 s real) and rest on
one person's recordings.

**Baselines.** New fixture and baseline `hand_enters`, the 586 px case. `hand_loss__index_pinch_front_a`
regenerated: that stand-in removes the hand for a second during a held pinch, and the pinch
that is still closed when the hand returns now presses again 0.5 s later, not at once.

## What the five scenario recordings show (no behaviour change)

Recorded 16 November 2026, one scenario per `--record` run: `pointer_targets`,
`single_clicks`, `scroll_down_up`, `drag_window`, `drag_hand_leaves`. Slices of each are now
regression fixtures (`tests/fixtures/README.md`). Nothing was tuned. Replayed through the
live pipeline:

| Take | What the code did |
|---|---|
| `pointer_targets` (36 s) | Cursor movement only, apart from the entry scroll below |
| `single_clicks` (61 s, drag mode on) | 18 single clicks, no double-clicks, no scrolls; each released within 6 px of its press except one 1.27 s hold that moved 17 px |
| `scroll_down_up` (54 s) | 8 scroll strokes, plus one stray click |
| `drag_window` (53 s) | 6 presses, each released once; drags carried the cursor up to 284 px on the 1000×800 replay display |
| `drag_hand_leaves` (51 s) | 4 drags, each released exactly once, in place, after the hand had left |

Problems seen. The first is fixed (section above); the other two are not acted on:

- **A scroll fires as the hand enters or re-enters the frame.** Three times in two takes. A
  hand coming into view is partly visible and reads as pinched (index and middle ratios both
  0.15–0.30) for a few frames while it is also moving fast. In `pointer_targets` at 3.86 s
  this sent 586 px of scroll in 0.2 s; in `drag_hand_leaves` at 46.60 s, 98 px; at 38.20 s
  the scroll state was entered but nothing was sent.
- **One stray click between scroll strokes** (`scroll_down_up`, 29.69 s). The hand reading
  was wild for about ten frames (ratios jumping between 0.02 and 17), and two of them
  happened to read as an index pinch.
- **One drag split in two** (`drag_window`, 33.40 s then 34.70 s). The pinch read 0.38–0.41
  for most of the 0.93 s hold, above the 0.27 release line, so it was let go and pressed
  again when the fingers closed fully. Whether the fingers were really loose is not known.

## Double-pinch window shortened from 1.5 s to 0.5 s

**What changed.** `DOUBLE_PINCH_S` is 0.5 s. A second pinch counts as a double-click only if
it starts within half a second of the first.

**Why.** Reported in live use: double clicks are inconsistent, and the first pinch still seems
to count when pinching again. A recording made for the purpose (`double_pinch`: 66 pinches in
112 s, drag mode on) shows why. The 1.5 s window, set during V0 when pinch release was
unreliable, is longer than the pause between separate pinches, so the first half of a double
pinch was paired with whatever single pinch came before it. macOS then received a
double-click on that first half and a stray single click on the second.

**Evidence.** Time from one pinch start to the next falls into two groups with nothing in
between: 18 quick pairs at 0.19–0.40 s, and everything else at 0.60 s or more.

| Window | Quick pairs sent as click then double-click | Sent as double-click then click | Slow pinches wrongly marked double |
|---|---|---|---|
| 1.5 s | 5 of 18 | 13 | 22 |
| 0.8 s | 17 of 18 | 1 | 4 |
| 0.5 s | 18 of 18 | 0 | 0 |

**Cost.** Two pinches more than half a second apart are now two single clicks. The oldest
double-pinch take has one pair 0.67 s apart, recorded when the hand had to open wide between
pinches; it now replays as two single clicks.

**Baselines.** `double_click__index_pinch_side` regenerated for that pair. New fixture and
baseline `double_pinch_drag_mode`, a 17 s slice of the new recording.

## The drag tolerance waits until the pinch has become a drag

**What changed.** The tolerance described in the next entry used to start the moment the
button went down. With drag mode on, that slowed every click's release and swallowed the
second half of a double pinch, because a small opening between the two pinches no longer
ended the first. The tolerance now starts only once the held pinch has lasted 0.35 s
(`DRAG_START_S`) or moved 3% of the screen (`DRAG_START_DISTANCE`). Until then a held pinch
ends the moment it reads open, exactly like a click with drag mode off.

**Why.** Reported in live use: double clicks became inconsistent, with the first pinch still
held when the second began, and release felt delayed.

**Evidence.** The double-pinch takes of the earlier session, replayed with drag mode on:

| | Presses | Marked as double-click |
|---|---|---|
| Drag mode off (reference) | 22 | 9 |
| Drag mode on, tolerance from the press | 15 | 5 |
| Drag mode on, tolerance once it is a drag | 22 | 9 |

Recorded click and double-click pinches last 0.06–0.33 s and move under 10 px; the recorded
drags last over 3 s. The drag that used to break mid-move is still one press and one release.

**No baseline changed.**

## What the `click_angles` recording shows (no behaviour change)

21 one-second index pinches at varied hand angles, 75 s, recorded to find why clicks fail at
some angles. 14 produced a click, 7 did not:

- Four are read as a scroll: at those angles the middle fingertip lands on or near the thumb
  in the flat image. Relaxing the middle-finger rule (0.55 down to 0.40) changed nothing.
- Two are edge-on: the thumb and index tips do not meet in the image, so the reading never
  goes below 0.22.
- One has the fingers pointing toward the camera, which foreshortens the palm length that
  pinch distances are divided by.

With the hand edge-on, a held pinch reads 0.17–0.24 with one-frame spikes to 0.29–0.35, and
each spike ends and restarts the pinch: one hold produced seven clicks.

**Tried and not kept.**
- *Ending a click pinch after two frames above the release line instead of one.* It cut that
  hold from seven clicks to three, but it delays every release by a frame, and double clicks
  were then reported as inconsistent in live use. Reverted.
- *A tilt-proof hand size* (the larger of palm length and palm width / 0.70). The
  toward-the-camera attempts registered, but as two clicks each, and another attempt got
  worse. Attempts with exactly one click stayed at 9 of 21.

These misses come from how one flat image sees the hand at those angles. They fall under the
accepted V1 limitation on steep hand angles and finger occlusion.

## A drag survives blur and brief loss of the hand

**What changed.** A click pinch used to end on the first frame it read above 0.27, and a held
button was released on the first frame without a hand. While the button is held (drag mode),
the pinch now gets the tolerance a scroll has: it ends after 0.25 s (`DRAG_GRACE_S`) of
reading open or of the hand being missing, or at once when the thumb–index distance reads
above 0.50 (`PINCH_OPEN`) on two consecutive frames. A click that is not a drag is unchanged:
it still ends the moment it reads open, so quick double pinches work as before.

**Why.** Reported in live use: a drag drops when the hand moves a lot or fast.

**Evidence.** A recorded session contains three drags. During one, the thumb–index reading
jumped from 0.2 to 0.34, 0.38, 0.34 for three frames and came back; the drag was released and
pressed again 0.2 s later. Another read 0.33, 0.41 just before the hand was lost. Held pinches
otherwise read up to 0.26, a hair under the 0.27 release line. Replayed with the new rule, the
broken drag is one press and one release. Real releases in the same session pass 0.50 within
three frames, so 0.50 separates them from the blur readings (highest 0.41).

**Cost.** Releasing a drag takes about one frame longer when the fingers open wide, and up to
0.25 s when they open only slightly. Taking the hand away mid-drag now gives the mouse back
after 0.25 s, not instantly.

**Baselines regenerated.** `drag__index_pinch_front_a`, `drag__index_pinch_front_b` and
`hand_loss__index_pinch_front_a`: the release comes 1, 4 and 7 frames later respectively.
No other baseline changed.

**Not yet measured.** Three drags is thin evidence. Record more with `--record` and replay
them before trusting 0.25 s and 0.50.

## Scroll ends promptly when the fingers are plainly open

**What changed.** A scroll used to end only after the thumb–middle distance had read above
0.45 for 0.25 s, however far apart the fingers were. Now it also ends as soon as that distance
reads above 0.75 (`SCROLL_OPEN`) on two consecutive frames. The 0.25 s grace period still
applies to readings between 0.45 and 0.75 and to frames where the hand is not found.

**Why.** Reported in live use: after opening the fingers, the scroll stayed active until they
were more than half way apart. That was the grace period, added at the end of V0 so that
blurred frames during a moving scroll would not interrupt it.

**Evidence.** In the recorded takes every scroll stayed active for 0.23 s after the fingers
passed 0.45. The readings the grace period had to bridge during a held scroll peaked at 0.62,
so 0.75 sits above them. No recorded take changes: the recorded releases only open to
0.50–0.67, so they still end through the grace period, and the replay baselines are identical.

**Not yet measured.** There is no recording of a scroll with fast hand travel, which is the case
the grace period was built for. If blur ever reads above 0.75 for two frames in a row, the
scroll will drop. Check live; raise `SCROLL_OPEN` if it does.
