# V1 Baseline — Do Not Regress

> **Corrected in V2 Phase 0 (17 November 2026).** This document was written from the V0
> values. Five of them changed during V1, each with recorded evidence in `docs/V1_NOTES.md`.
> The values below are now the ones in the code at `v1-complete`. Where this file and
> `gesture_control/config.py` ever disagree, the code is right.

V2 starts from the accepted V1 state.

## Accepted state

- V1 implementation complete.
- All ten V1 phases complete.
- 245 tests passed at V1 completion.
- Acceptance recorded in `docs/V1_ACCEPTANCE.md`.
- `main` and `v1` were at commit `732a63f`.
- Frozen tag: `v1-complete`.

The agent must verify the repository state rather than assume it.

## Proven behaviors that V2 must preserve

### Pointer
- Built-in Mac camera drives the system cursor.
- The active region is `(0.075, 0.075, 0.87, 0.72)` of the camera image (left, top, right, bottom). It was the centre 85% in V0; V1 cut it short at the bottom and right so the whole hand stays in view.
- One Euro filtering is the baseline stabilizer.
- Baseline tuning: min cutoff 2.5 Hz, beta 20, speed cutoff 1.0 Hz.
- A hand that has just come into view cannot start a gesture for its first 0.5 s.

### Click
- Thumb + index pinch.
- 2D image-plane geometry.
- Normalized by hand scale.
- Baseline enter ~0.22 / release ~0.27.
- Consecutive-frame confirmation.
- Middle-finger geometry disambiguates click from scroll.

### Stable click placement
- Pointer normally follows index fingertip.
- Near pinch, control uses a more stable knuckle reference.
- Click uses an earlier stable cursor position.
- Cursor is held stable during click.
- Second double-click lands on the first click location.

### Double-click
- True macOS double-click.
- Baseline 0.5 s window (1.5 s in V0).
- Spatially constrained.
- Second click position equals first.

### Scroll
- Thumb + middle pinch.
- Baseline enter ~0.30 / release ~0.45, or at once above 0.75 for two frames.
- Scroll dropout grace ~0.25 s.
- Baseline speed 2280 px per screen-height of hand travel (3000 in V0, rescaled when the active region changed).

### Drag
- Pinch-hold drag exists and passed V1 acceptance.
- A drag already survives 0.25 s of blur or lost tracking, once the pinch has been held 0.35 s or moved 3% of the screen.

## Known accepted V1 limitations

1. Steep/edge-on hand angles can break click recognition.
2. Scroll can end in a click if index remains on thumb when middle finger lifts.
3. Loose drag can release and re-grab.
4. Keyboard toggles require preview focus.
5. Tuning is user/Mac/seating dependent.

V2 may address these only where they overlap V2 scope.

## Baseline rule

If V2 architecture makes a proven V1 behavior worse, V2 is wrong until evidence says otherwise.
