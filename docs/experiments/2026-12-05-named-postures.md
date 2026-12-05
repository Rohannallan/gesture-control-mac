# Named postures from the owner's posture set (medical B3)

5 December 2026. Twelve lab takes by the owner, P01 to P12 (MacBook camera, at the desk), held
about 30 s each; P12 is every posture in a row. Rules were set from P01 to P11 and checked on
P12. `python -m gesture_control.posture_report` reproduces the numbers.

## Kept

| posture | rule | named in its own take |
|---|---|---|
| sitting | none of the below | P01 100%, P02 100%, P05 100%, P10 100% |
| head low | ears < 0.32 shoulder-widths above the shoulders | P03 100%, P04 100% |
| leaning left / right | ears >= 0.13 shoulder-widths to one side | P06 92%, P07 67% (the owner came back upright twice) |
| up | hips seen, shoulders < 0.33 frame high and above 0.60 of the frame | P08 94%, P09 93% |
| out of view | both shoulders not seen | P11 60% (the walk away and back is in the take) |

Each is named after holding 1 s. On P12 the names follow the order the owner went through, with
sitting between each.

## Rejected, for now

- **Slouched, reclined and low in the chair apart from upright.** In these takes they differ
  mostly in how far back from the camera the owner sat (shoulder span 0.38 to 0.40 against 0.52
  upright); the head's height over the shoulders barely moved (0.55 to 0.62 against 0.61). A
  rule on the span would name distance, not posture. Needs a measure against the person's own
  upright, and more takes.
- **Standing apart from bent down.** Shoulder height split them in P08 and P09 (0.55 against
  0.19), but standing in P12 read 0.34, with the head above the frame.
- **Leaning forward apart from head on the desk.** P04 hid the face 43% of the time and showed
  hips (the model guessing them), but in P12 the head went down with the face in view and no
  hips. The drop rule still covers a sudden fall forward (RW01).
- **A first "up" rule without the shoulder height** named sitting back from the camera as
  standing (P12, 11 to 16 s: hips briefly guessed, span 0.29, shoulders at 0.67).

The two values in frame units (span, shoulder height) depend on where this camera sits: phase C.
