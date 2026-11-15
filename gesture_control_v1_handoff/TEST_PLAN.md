# Gesture Control Mac — V1 Test Plan

Testing has three layers:

1. deterministic unit tests
2. recorded-landmark replay regression tests
3. live end-to-end camera tests

The replay layer is the most important protection against changing proven interaction behavior while refactoring.

## A. Deterministic unit tests

### One Euro filter

Test:

- initializes from first sample rather than zero
- stationary noisy input becomes more stable
- reset clears prior state
- timestamp/delta handling does not divide by zero or explode

Do not assert implementation-detail floating point values more tightly than necessary.

### Screen mapping

Test:

- centre maps to screen centre
- active-region edges map to display edges
- outside points clamp safely
- mirrored X behavior matches V0
- primary-display dimensions are handled correctly by the pure mapping function

### Gesture thresholds

Test hysteresis/confirmation around:

- click enter/release
- scroll enter/release
- middle-thumb click clearance
- knuckle-anchor switch
- two consecutive frame confirmation

### Interaction

Test:

- pointer move command
- single-click sequence
- qualifying double-click sequence uses first-click position
- non-qualifying second click remains separate
- drag sequence based on current V0 semantics
- scroll start/update/end
- scroll dropout shorter than grace does not end scroll
- dropout longer than grace ends scroll
- disabling control resets safely

## B. Replay regression fixtures

Recordings should contain landmark frames/timestamps and any required labels, not raw camera images by default.

Required regression scenarios:

### `pointer_normal`

Expected:

- stable move commands
- no click/scroll actions

### `single_click`

Expected:

- exactly one click semantic sequence
- click position corresponds to historical/stabilized cursor location

### `double_click`

Expected:

- two clicks qualify as double-click
- second output location exactly equals first

### `click_not_scroll`

Expected:

- index pinch + middle-clear condition becomes click
- no scroll activation

### `scroll_not_click`

Expected:

- thumb-middle scroll interaction activates scroll
- no click activation

### `scroll_dropout_grace`

Expected:

- brief invalid interval below 0.25 s does not terminate scrolling
- continued movement resumes same scroll interaction

### `drag`

Expected:

- event sequence matches the proven V0 drag behavior
- release occurs exactly once

### `hand_loss`

Expected:

- control state returns safe after loss tolerance
- no stuck click/drag state

## C. Live acceptance protocol

Run in normal room lighting with the built-in camera.

### 1. Tracking

Use the preview without mouse control first.

Check:

- hand remains detected during ordinary movement
- landmarks remain attached to correct fingers most of the time
- no obvious processing backlog

### 2. Pointer

Attempt 30 targets distributed across centre, corners and edges.

Pass criteria:

- meets or exceeds the V0 success level previously accepted by the user
- no severe runaway/jumping cursor behavior

Record misses/major corrections.

### 3. Single-click

Perform 30 deliberate clicks.

Record:

- successful clicks
- missed clicks
- false clicks
- accidental scroll classifications

Pass criterion:

- meets or exceeds accepted V0 behavior
- zero recurring false-trigger pattern

### 4. Double-click

Perform 15 deliberate double-click opens.

Pass criterion:

- macOS consistently interprets qualifying gestures as double-click
- second click does not visibly wander from first position

### 5. Drag

Test at minimum:

- moving a Finder window
- dragging a Finder item/icon
- dragging a slider

Pass criterion:

- no stuck mouse-down
- no recurring premature release pattern

### 6. Scroll

Scroll up/down continuously for at least 2 minutes.

Pass criterion:

- short recognition dropout does not repeatedly break scrolling
- no recurring click classification during intended scroll
- speed/direction remain controllable

### 7. Safety

Manually test while an interaction is active:

- remove hand from view
- disable mouse control
- stop camera if supported
- quit the program

Pass criterion:

- normal trackpad/mouse control returns
- no stuck button state

### 8. Continuous session

Use the system for 10 minutes across normal desktop tasks.

Record:

- tracking losses
- false click/scroll classifications
- noticeable lag
- safety resets
- physical discomfort/fatigue

Pass criterion:

- no regression below the already-accepted V0 usability level

## D. Performance metrics

Capture at least:

- camera FPS
- processed FPS
- MediaPipe inference time
- dropped/overwritten-frame count if cheaply available

Do not over-engineer latency instrumentation in V1. A dedicated hardware latency study is outside scope.

## E. Regression rule

If a refactor makes a previously passing recording fail, the default assumption is that the refactor is wrong.

Change expected replay output only when there is an explicit, measured interaction improvement and the reason is documented.
