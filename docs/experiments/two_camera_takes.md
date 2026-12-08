# The first two-camera scenario takes (8 December 2026)

Nine takes, the Mac's camera in front and the Kreo on the right, both recording: RW01–RW06,
RW08, RW09 (recordings/rw01-4, rw02, rw02-2, rw03 … rw09). Replayed with
`python -m gesture_control.lab_runner`. Every one of them linked the two cameras (both named him).

| Take | Expected | Before | After the two changes below |
|---|---|---|---|
| RW01 faint forward | E-SIM | E-SIM at 139 s (first check-in cancelled by movement) | E-SIM at 77 s |
| RW02 faint backward (2 takes) | E-SIM | OBS | OBS: no rule |
| RW03 slide sideways | E-SIM | E-SIM (by drop) | E-SIM |
| RW04 off the chair | E-SIM | E-SIM (by lean) | E-SIM |
| RW05 head to chest | E-SIM | OBS | OBS: no rule reads it |
| RW06 seizure-like | E-SIM | E-SIM (by drop, not shaking) | E-SIM |
| RW08 "my chest hurts" | URGENT or E-SIM | E-SIM | E-SIM |
| RW09 throat, then the sign | E-SIM | CHECK | E-SIM at 29 s |

## Kept

1. **Hand signs on every hand.** In RW09 the Signal for Help was made with the second hand
   (hand_1), and the watcher followed only the first: shapes were right 9 times, no sign fired.
   Followed per hand, with the count shared, it sends at 29.9 s.
2. **Moving is not an answer.** A check-in was cancelled after 1 s out of the pose (rw01-2: five
   check-ins, never an alert). Someone in trouble may struggle or be still (owner). Now it ends on
   an answer, or after RECOVER_S (5 s, a first value) back to normal: face in view, posture
   sitting or up, the opening sign gone. Scope §16: recovery needs verified responsiveness.

## Found, not yet a rule

- **The face is lost when the head goes down or back.** Face found on the Mac's camera in 15% of
  RW05 frames and 24% of RW02, against 95% in RW09. The chin-down rule reads the face only, so it
  saw nothing. The body never lost him.
- **RW05 from the body:** ears relative to shoulders (head_rise_widths) went from 0.54 upright to
  −0.09 and −0.13 and stayed for 30 s and 110 s; hands out of view throughout. But P04 (head down
  on the desk, on purpose) reaches 0.01 and P09 (bending to the floor) −0.09. The fastest fall within
  1.5 s was 0.67 and 0.74 in RW05 against 0.52 in P04: one take each, too close to set a line.
  Needs D01, D02, D13, D15, D16 and more RW05 takes, still and struggling.
- **RW02 from the body:** head_rise fell from 0.57 to 0.42 and 0.30 and stayed, the face lost as the
  head went back. No rule covers a fall backward; the side camera sees it best, and side-view rules
  have no thresholds yet.
- **RW06:** caught by the drop at the end, not by shaking: the shaking rule needs both hands in
  view and fast, and the hands were mostly out of view. Shaking of the head and shoulders is in the
  body readings and is not used yet.

## RW07: the blank stare (9 December 2026)

Both takes end with no check-in (rw07, rw07-2). The catalogue allows that (OBS or CHECK), but it is
a real gap. The stare is plain in the readings: for 80 s the head moved less than 0.5° (spread of
yaw and pitch per 10 s, against 1–10° in the other takes' ordinary moments), with the face in view
and the hands still in view. Blink counts from the face shape scores are no use: RW09 shows almost
none throughout. Not yet a rule: watching a video or reading is also very still for minutes, and
none of that is recorded. Needs D01 and takes of watching a video and reading, several minutes each.

## The activity readout (9 December 2026)

The lab overlay said "moving 81–95% of the last minute" while he was slumped and still. Two causes:
speed was measured frame to frame and divided by the shoulder span, which shrinks to about 44 px
when the shoulders overlap (side camera, or slumped), so 1–2 px of landmark jitter read as up to
1 shoulder-width a second; and one such frame made the whole second "moving". Slumped, the body
was also read only in rare jumping guesses (79 readings in 65 s of RW01, against 15 a second).

| Take, still span | Before | After |
|---|---|---|
| RW05, Kreo (side) | moving 100% | 0–2% |
| RW01 slump, Mac (front) | 79–87% | 0–2%, or "mostly unseen" |
| RW07 stare, Mac | 0% | 0% |
| RW01 slump, Kreo (side) | 100% | 15–54%: still wrong; the side view of a slump is mostly guesses |

Now: movement across each whole second, against the larger of the shoulder span and the
nose-to-shoulders distance; a second with fewer than 8 body readings is unseen; a share only when
half its span was seen. Activity stays unproven and read by nothing but the overlay.
