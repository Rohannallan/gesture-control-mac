# V1 notes

Deliberate changes to the behaviour frozen at tag `v0-feasibility-pass`, newest first.
Refactoring that leaves behaviour unchanged is not listed here.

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
