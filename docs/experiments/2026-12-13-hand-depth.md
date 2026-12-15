# Hand depth from two cameras (13 December 2026)

**Question.** For turning and moving 3D models by hand, is the distance of a hand from the screen
found better by the Mac's camera and the Kreo together than by the Mac's camera alone?

**Take** (the owner's, hand points only, local): `recordings/hand_depth/side.json`, the Kreo on his
right. `python experiments/hand_depth.py side --report` gives the numbers again.

| cm | Mac alone, palm size | Mac alone, hand model | Both |
|---|---|---|---|
| Wobble holding still | 1.9 | 2.1 | 1.4 |
| False change while sliding | 7.3 | 5.6 | 3.9 |
| False change while tilting in place | 8.9 | 10.5 | **1.4** |
| Average error against the tape | 4.1 | 4.4 | 4.5 |

(Changes and wobble are 5th to 95th percentile spans.)

**Result: use both cameras for the 3D workshop.** Turning a held model means tilting the hand, and
one camera reads a tilt as about 10 cm of push or pull. One take, one Kreo place.

- **Push and pull.** One hand model and the pair followed each other closely (correlation 0.98), so
  one camera is enough for a plain push with the palm facing it. With the Kreo read 40 ms earlier it
  is 0.997: the Mac's pictures reach us about 40 ms later than the Kreo's.
- **Crossed hands.** Both hands found in 88% of frames by the Mac's camera, 62% by the Kreo, 98% by
  at least one. Whether each hand keeps its identity through the crossing was not checked.
- **A palm edge-on to the Kreo** was still found in every frame of the one-hand steps.

**Not settled: the distance in true centimetres.** The tape check failed for all three methods at 48
cm, which they put at 38 to 43. In both pictures the hand at "48 middle" is where it was at "36
middle", so the hand was most likely not over the mark. Moving and turning a model needs changes in
distance, not true distance, so this does not hold the workshop up. Measuring real sizes would.

**A fault in the script, fixed.** It first used only frames showing exactly one hand, which dropped
most of the tilt and push steps, because the lowered hand was in the bottom of the picture. It now
follows the higher hand. The take was rescored, not repeated.
