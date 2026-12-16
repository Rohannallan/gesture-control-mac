# Depth in layers, made into one

Owner, 16 December 2026: depth is to be calculated, not guessed, for each camera separately, and the layers then
combined, with room for more cameras. `gesture_control/depth.py` does it; `depth_view.py` shows it live.

## The method

1. **A layer for each camera.** The hand model gives 21 points in the picture and the hand's shape in cm. The place
   and turn at which that shape makes that picture are found by least squares. That gives all 21 distances.
2. **Its errors**, as a 63 by 63 covariance: pixels across the line of sight; along it, one error for the whole hand and
   one for each point.
3. **Together:** each layer weighted by the inverse of its covariance (generalised least squares).
4. **A check:** chi-square of the disagreement over its degrees of freedom. 1 means the errors are as stated.

## The errors, learnt and then tested

Maximum likelihood over `third`, `fourth` and `wrist`, from how far the two layers are apart:

| | Across, pixels | Along, whole hand | Along, each point |
|---|---|---|---|
| Mac | 7.3 | 4.4 cm | 1.0 cm |
| Kreo | 8.7 | 8.8 cm | 1.0 cm |

On takes not used for that, the disagreement was 0.84 (`cup`), 1.26 (`moved`, after the move) and 0.67 (`parts`).

| Held-out takes, `cup` / `moved` / `parts` | Palm's tremble, mm | Finger and palm bones vary |
|---|---|---|
| Mac alone | 1.7 / 1.3 / 1.6 | 8 / 6 / 7% |
| Kreo alone | 3.2 / 3.4 / 3.5 | 13 / 14 / 11% |
| Lines of sight crossed (used now) | 0.7 / 0.6 / 0.9 | 12 / 13 / 16% |
| Layers together | 0.8 / 0.7 / 0.9 | 11 / 12 / 10% |

One camera's bones vary little because the hand model supplies the shape; that says nothing for its distance.

## What it shows

- Two cameras tremble half as much as the Mac alone. The layers together are as steady as crossed lines of sight, keep
  the hand's shape a little better, and say how sure they are: **about 1.3 cm** for an index fingertip.
- An earlier estimate of 6 to 7 mm for two cameras was too hopeful. It took the lenses and the Kreo's place as right.
- **The lens cannot be had from hands.** With the Kreo's focal length anywhere from 1.0 to 1.4 picture heights the fit
  is as good (2.2 to 2.9 pixels), while the Kreo's own distance stays 4 to 20% short of the crossed one. It needs a
  target of known size: the printed board (`calibrate.py`).
- With the pixel error halved the same sums give 0.8 cm, and with a quarter of it 0.5 cm. Past that the hand model
  itself is the limit: seen from two sides it does not put a knuckle in quite the same place.

## Not shown

No true distance was known in any take, so this is agreement, not accuracy. The check is a hand at distances measured
with the board or a ruler.

## In the workshop, whole program, six takes replayed both ways

| Take | Place, mm, 95%: crossed, layers | Turn, degrees, 95%: crossed, layers |
|---|---|---|
| `third` | 2.24, 2.27 | 0.98, 0.94 |
| `fourth` | 1.61, 1.58 | 0.94, 0.91 |
| `wrist` | 2.29, 2.27 | 1.09, 0.99 |
| `cup` | 5.15, 5.31 | 1.35, 1.36 |
| `moved` | 1.51, 1.45 | 1.11, 1.09 |
| `parts` | 1.96, 1.91 | 1.15, 0.99 |

A tie for place, a little steadier in turning. So crossed lines of sight stay the default and the owner, who asked to
try the engine with it, switches the layers on with `d`. It costs 0.3 ms a picture. Takes keep which was on. The
cursor does not read it.

Holding by the fingertips in place of the palm was tried too: they move 1.9 to 2.9 cm on the screen while a pinch
closes, the palm 1.3 to 2.1, and they tremble about twice as much. The palm stays.
