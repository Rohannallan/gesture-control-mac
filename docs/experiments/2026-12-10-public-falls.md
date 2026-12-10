# P7 first pass: our "down" posture on a public fall dataset (10 December 2026)

Real-world plan P7: public fall datasets converted to body points and read by the product's own
rules. `emergency/public_falls.py`.

## Data

URFD (Kwolek and Kepski, University of Rzeszów): 30 falls and 40 daily activities, front camera,
320x240 colour (enlarged to 640x480), each frame labelled by the authors: not lying, falling,
lying on the ground. Licence CC BY-NC-SA 4.0, non-commercial academic use: measured on this Mac
only, never trained on, never shipped. Commercial use needs the authors' permission.

Clips are 5-10 s, shorter than DOWN_HOLD_S (10 s), so this measures the posture under a down
episode, not the episode's timing. Floors were fitted per camera setup (11 setups, grouped by
their first picture) from the standing moments of all that setup's clips.

## Results

| | frames | read lying | low | upright | unavailable |
|---|---|---|---|---|---|
| On the ground (falls and ADL beds) | 2373 | 23% | 1% | 0% | 76% |
| Not lying | 7452 | 3% | 15% | 62% | 19% |

- When a body with its feet is found, a person on the ground in a fall clip is read lying 92% of
  the time (448 of 487 frames). The floor and posture geometry works from these angles.
- The gap is finding the body: about half the on-ground frames of the fall clips have no person
  or no ankles. The light person finder (YOLOX-tiny) misses people lying on the floor.
- Falls with half a second or more read lying on the ground (unseen frames neither end nor
  start a run, as in down.py): 13 of 30. By camera setup: 11 of 12 from the first office view,
  2 of 18 from the second, where the camera is low and the person falls at the bottom edge of the
  picture with head or feet cut off. A camera cannot see a fall at its own feet: placement matters.
- Read lying while not lying: 8 of 70 clips, all deep crouches (picking something up, head down
  by the knees) for 0.3-1 s. DOWN_HOLD_S would filter these; the reading itself is wrong.
- 16 daily activities lie down on a bed or sofa on purpose; no rest zones were confirmed here, so
  these were not scored as false.

## Rejected: looking in the picture turned a quarter each way

The finder found 8 more of 17 missed lying people on a sample when the picture was also turned
90 degrees each way (no extra finds on frames with nobody lying). Over all 70 clips it found more
boxes (no person 396 -> 319 lying frames) but the body model then missed the ankles in them, so
measurable lying frames did not rise (466 -> 458) and caught falls did not rise. Three times the
work for nothing: not kept.

## Next

- A stronger person finder or body model for lying people (e.g. RTMDet-m, RTMO, a larger RTMPose),
  measured here the same way.
- More public sets (CAUCAFall, Le2i, OmniFall's in-the-wild falls), each licence checked.
- Our own fall recordings with older people, Indian homes, fixed cameras, and 20-30 s on the
  floor so the hold time is tested too.
