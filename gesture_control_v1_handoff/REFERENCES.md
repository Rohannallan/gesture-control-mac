# Platform References

These are supporting platform references, not instructions to change the validated V1 stack.

## MediaPipe Python

Google AI Edge currently documents `mp.tasks.vision.HandLandmarker` in the Python MediaPipe Tasks Vision API.

https://ai.google.dev/edge/api/mediapipe/python/mp/tasks/vision

## PyObjC

PyObjC is the Python ↔ Objective-C bridge used for macOS framework access and currently supports modern macOS/Python environments.

https://pyobjc.readthedocs.io/en/latest/

## Apple Vision (future evaluation only)

Apple Vision supports native macOS hand-pose detection through `VNDetectHumanHandPoseRequest`. It is deliberately **not** the V1.1 backend because changing landmark backends would require a new calibration/feasibility comparison.

https://developer.apple.com/documentation/vision/vndetecthumanhandposerequest
