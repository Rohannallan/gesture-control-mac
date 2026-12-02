# Technical References

## MediaPipe Hand Landmarker

Official Google AI Edge documentation:

https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker?tab=Python

Relevant V2 capabilities:
- multiple detected hands;
- 21 landmarks per hand;
- image-space and world-space landmarks;
- handedness;
- Python `num_hands` configuration;
- live-stream/current-frame workflows.

## MediaPipe Face Landmarker

Official Google AI Edge documentation:

https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker?tab=Python

Relevant V2 capabilities:
- 478 3D face landmarks;
- optional 4×4 facial transformation matrix;
- single-face tracking;
- transformation matrix can be enabled without using facial-expression interpretation.

## macOS input

Continue the existing accepted Quartz/PyObjC output path from V1.

Do not replace working system-event generation without a concrete limitation.
