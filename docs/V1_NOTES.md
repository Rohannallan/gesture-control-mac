# V1 notes

Deliberate changes to the behaviour frozen at tag `v0-feasibility-pass`, newest first.
Refactoring that leaves behaviour unchanged is not listed here.

## One click per held pinch

**What changed.** A click pinch now ends after two consecutive frames above the release line
(`RELEASE_FRAMES`), not one.

**Why.** Reported in live use: clicks are inconsistent at some hand angles. A recording made
for the purpose (`click_angles`: 21 one-second index pinches at varied angles, 75 s) shows
that with the hand edge-on a held pinch reads 0.17-0.24 with one-frame spikes to 0.29-0.35.
Each spike ended the pinch and the next frames started a new one.

**Measured on `click_angles`.**

| | Before | After |
|---|---|---|
| Clicks from one edge-on hold | 7 (3 marked as double-clicks) | 3 |
| A second hold that split into a false double-click | 2 clicks | 1 click |
| Pinch attempts that produced a click | 14 of 21 | 14 of 21 |

The earlier real-use session keeps its ten double-clicks, and the labelled index, middle and
open takes give the same clicks and scrolls as before.

**Cost.** A click pinch is released one frame (about 33 ms) later, so the opening between the
two halves of a double pinch has to last two frames. Every double pinch recorded so far does.

**Baselines regenerated.** `double_click__index_pinch_side` and both `single_click__*`: each
pinch ends one frame later; the presses and releases are identical. No other baseline changed.

**The seven attempts that still fail, and why.**
- Four are read as a scroll: at those angles the middle fingertip lands on or near the thumb
  in the flat image. Relaxing the middle-finger rule (0.55 down to 0.40) changed nothing.
- Three never read below 0.22. Two are edge-on, where the fingertips do not meet in the image.
  One has the fingers pointing toward the camera, which foreshortens the palm length that
  pinch distances are divided by.
- The edge-on hold still splits into three clicks: its reading sits on the release line.

**Tried and not adopted: a tilt-proof hand size.** Dividing by the larger of the palm length
and palm width / 0.70 (the flat hand's measured width-to-length ratio) makes the
toward-the-camera attempts register, but the fingertip landmarks jitter at that angle and each
came out as two clicks, and another attempt changed from click-then-scroll to scroll only.
Attempts with a click went 14 to 15 of 21; attempts with exactly one click stayed at 9.
Not enough gain to change how every pinch is measured.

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
