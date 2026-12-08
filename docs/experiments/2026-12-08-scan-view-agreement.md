# Body scan: should the front and side views agree on joint heights?

8 December 2026. Recording: `recordings/gesture-20261208-205915-261202` (the Kreo, 178 cm told height,
one pass), replayed with `python -m gesture_control.body_scan --replay ... --name Rohan --height 178`.

## The idea

S1-S3 (66d03e2) required the shoulders' and hip joints' heights above the soles to agree between the
front and side pictures within 2% (SCAN_AGREE), or the side view was taken again. The thought: a
disagreement means the camera or the person moved between the two views.

## What the recording showed

| Joint height above the soles | Front | Side | Apart |
| --- | --- | --- | --- |
| Hip joints (whole windows) | 85.3 cm | 89.3 cm | 4.5% |
| Shoulders (whole windows) | 139.5 cm | 141.9 cm | 1.7% |
| Shoulders (the settled readings) | 138.6 cm | 143.3 cm | 3.2% |

The pose model puts both joints higher when it sees him side on: it is where the model places the
joint, not a movement. During the scan Ruby said "Your side view doesn't match your front view" three
times while he stood still.

## Why the check protects nothing

Each picture carries its own scale (the told height over the outline, body_measure.py), so a change of
distance between the views changes no size. A camera tilted between them changes heights by the cosine
of the tilt: under 0.2% for 3 degrees.

## Result

Rejected. The views are no longer compared to accept or refuse anything. The shoulder gap is still
measured and written in the Family note as information. SCAN_AGREE is removed.

The same replay showed the foot from the side outline reading 21-23 cm frame to frame (10th to 90th
percentile): the outline at the floor is too coarse for the 1 cm the scan asks, so the foot is
reported as not measured rather than guessed.
