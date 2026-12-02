# V1 Baseline — Do Not Regress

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
- Center 85% frame mapping is the V1 baseline.
- One Euro filtering is the baseline stabilizer.
- Baseline tuning: min cutoff 2.5 Hz, beta 20.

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
- Baseline ~1.5 s window.
- Spatially constrained.
- Second click position equals first.

### Scroll
- Thumb + middle pinch.
- Baseline enter ~0.30 / release ~0.45.
- Scroll dropout grace ~0.25 s.
- Baseline speed ~3000 px per screen-height of hand travel.

### Drag
- Pinch-hold drag exists and passed V1 acceptance.

## Known accepted V1 limitations

1. Steep/edge-on hand angles can break click recognition.
2. Scroll can end in a click if index remains on thumb when middle finger lifts.
3. Loose drag can release and re-grab.
4. Keyboard toggles require preview focus.
5. Tuning is user/Mac/seating dependent.

V2 may address these only where they overlap V2 scope.

## Baseline rule

If V2 architecture makes a proven V1 behavior worse, V2 is wrong until evidence says otherwise.
