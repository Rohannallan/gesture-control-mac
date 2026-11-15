# V0 Proven Behavioral Baseline

This document describes behavior already validated on the development Mac. V1 must preserve it unless a measured regression test demonstrates a better alternative.

## Proven end-to-end actions

| Action | Gesture / behavior | V0 result |
|---|---|---|
| Move cursor | Index finger / open hand | Works |
| Single-click | Thumb + index pinch | Works |
| Double-click | Two valid index pinches within the window | Works; macOS receives a real double-click |
| Drag | Existing V0 pinch-hold drag behavior | Passed final feasibility gate; preserve current implementation semantics |
| Scroll | Thumb + middle pinch + vertical hand movement | Works |

## Proven processing pipeline

1. Built-in camera, 640×480, mirrored preview/input convention.
2. Background camera reader retains only the newest frame.
3. MediaPipe Hand Landmarker, one hand, 21 landmarks.
4. Centre 85% of the camera frame maps to the full primary display.
5. One Euro filter smooths cursor position.
6. Gesture logic uses 2D landmark distances normalized by hand size.
7. Quartz/CoreGraphics mouse and scroll events control macOS.
8. Everything stays on-device.

## Empirical design decisions — preserve these

These rules were discovered through live testing and replaced approaches that failed.

### 1. Pinch geometry is 2D

Use normalized distances in the image plane.

Do not use MediaPipe world/depth coordinates for pinch detection. During testing, touching fingers still appeared separated in estimated depth.

### 2. Click vs scroll is not “closest fingertip wins”

The model can place index and middle fingertips nearly on top of each other. Resolve intent using the current V0 middle-finger/thumb geometry.

- index pinch + middle finger sufficiently clear of thumb → click candidate
- thumb + middle pinch → scroll candidate

Preserve the exact V0 classification logic after inspecting the code. Do not reconstruct it from this prose if the implementation differs in detail.

### 3. Cursor anchor changes while a pinch forms

Normal pointer movement uses the index fingertip.

When either pinch becomes sufficiently close, switch the cursor anchor to the stable knuckle landmark used by V0.

Observed during feasibility testing:

- fingertip movement during pinch: ~95 px
- knuckle movement during pinch: ~14 px

This stabilization is required.

### 4. Click position uses recent cursor history

The click is placed at the cursor position from approximately **0.12 seconds earlier**, then held stable through the pinch.

Preserve the existing implementation and history semantics.

### 5. Double-click spatial stabilization

When a second valid click qualifies as a double-click, place the second click at the first click’s location.

Do not let hand jitter change the second click location.

### 6. Pinch confirmation

A pinch must satisfy its condition for **two consecutive processed frames** before it becomes active.

### 7. Scroll dropout grace

Once scroll is active, a brief recognition dropout does not immediately end scrolling.

Current grace period: **0.25 s**.

Preserve this unless measured replay/live testing justifies another value.

### 8. Tune from recorded data

Guessing gesture thresholds failed during V0.

The reliable workflow is:

record landmarks → inspect values → tune thresholds → replay the recording through production gesture code → live test

V1 must preserve and formalize recorder/replay tooling.

## Current tuned starting values

These are **baseline values**, not universal constants.

| Setting | Value |
|---|---|
| Active region | Centre 85% of frame |
| One Euro minimum cutoff | 2.5 Hz |
| One Euro beta | 20 |
| Click pinch enter | < 0.22 |
| Click pinch release | > 0.27 |
| Middle finger clear of thumb for click | > 0.55 |
| Scroll pinch enter | < 0.30 |
| Scroll pinch release | > 0.45, with 0.25 s grace |
| Switch cursor to knuckle | Either pinch < 0.40 |
| Double-pinch window | 1.5 s |
| Double-click spatial window | Within 12% of screen |
| Click history offset | ~0.12 s |
| Pinch confirmation | 2 consecutive processed frames |
| Scroll speed | 3000 px per screen-height of hand travel |

All threshold values must live in one V1 tuning/config location.

## Known limitations accepted in V1

- built-in camera ceiling around 30 FPS
- reduced frame rate / quality in dim lighting
- steep hand angles and finger occlusion can cause mislabelling
- current click posture requires the middle finger to remain sufficiently clear
- reaching display edges can push the hand partly outside camera view
- one hand only
- primary display only
- vertical scroll only

These are not automatic reasons to redesign V1.
