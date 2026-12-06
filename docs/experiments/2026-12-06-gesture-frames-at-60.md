# GESTURE_FRAMES at 60 frames a second (6 December 2026)

**Question.** `GESTURE_FRAMES = 2` counts frames. On the Kreo at 60 frames a second a pinch
confirms in 33 ms instead of the 67 ms it was tuned at on the Mac's camera. Should it be 4 at
60, the same time as 2 at 30?

**Recordings** (the owner's, local only): `kreo_60_gestures` (Kreo, 164 s, 9,791 frames at
59.6 a second) and `mac_30_gestures` (Mac's camera, 61 s, 1,835 frames at 29.9). Both replay
with 0 differences from the live runs (`replay --verify`). Neither has the moments marked, so
"real" below is read from the pinch readings.

**Replays with 2, 3 and 4 frames:**

| Take | 2 frames | 3 frames | 4 frames |
|---|---|---|---|
| Kreo, 60 | 57 presses (4 double) | 56 (3 double) | 53 (3 double) |
| Mac, 30 | 8 presses | 8 | 5 |

Of the presses 4 frames loses on the Kreo, three are plainly real: the index reading falls
steadily from about 0.7 to 0.2, a light pinch that stays under PINCH_ENTER (0.22) for only 2 to 3
frames at 60. Stricter confirming would have lost them.

**Result: keep 2.** The owner also found clicking on the Kreo better than on the Mac's camera.

**Found on the way: one false double-click.** One pinch read 0.277 for a single frame, just over
PINCH_EXIT (0.27): press, release 18 ms later, press again 49 ms after the first, counted as a
double-click. In 34 real double-clicks recorded at 30 (`accept_double.jsonl`) the fastest pair
was 131 ms apart; the Kreo's other three were 193, 208 and 450 ms. A one-frame opening lasts
33 ms at 30 and 16 ms at 60, so this is new with 60. One case in 57 presses is not enough to
change anything: more 60-frame takes with marked double-clicks (key 1-9 while recording) would
show how often it happens, and a candidate fix (a release needing the opening to last as long
as one frame at 30) could then be replayed against them.

**Also seen, in Ruby sessions with both cameras on.** In `gesture-20261206-135316-241337` (Kreo
controlling, the Mac's camera watching, Ruby on) the Kreo fell from about 55 to 25-30 processed
frames a second after a minute, while the hand model's time rose from about 9.5 to 17 ms (p95 up
to 81 ms). Brightness was steady (0.48), so not the light. The newest frame still wins: the
cursor had fewer frames, not a backlog. Heat or other work on the Mac are the likely causes; this
recording cannot tell which. In `gesture-20261206-032043-923186` the same set-up held 59.5.
