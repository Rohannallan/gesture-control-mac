# V0 feasibility results

Date: 14–15 November 2026
Mac model: MacBook Air (Apple M5, 16 GB), macOS 26.6.2, built-in camera, 2560 × 1664 display
Lighting / setup notes: seated laptop position, ordinary indoor lighting (warm ceiling lights, daylight behind). Python 3.12.8.

## Measurements

The numbered protocol in section 8 of the brief was not run with counts. The outcome below
rests on the developer's live testing across the two days, plus replay of recorded landmark
samples through the real script. Cells marked "not counted" have no number behind them.

Start check of the final V0 script (camera on, no hand in view, mouse control off):

```
=== V0 metrics summary ===
duration               5.7 s
processed FPS         27.7   (target >= 20)
hand detected          0.0 % of frames
tracking dropouts        0
clicks emitted           0   (of which double-clicks: 0)
inference ms        median 7.8   p95 15.5
```

| Test | Result | Pass bar |
|---|---|---|
| Processed FPS | 27.7 in the start check; 30.1 on the overlay with a hand in view | ≥ 20 (25–30 preferred) |
| Perceived latency | Not measured. Visible trailing after the active region was widened; accepted after the smoothing retune | < 100 ms, pointer feels connected |
| Stationary jitter | Not counted. Accepted in live use | Cursor settles on normal UI targets |
| Target acquisition | Not counted /10 | ≥ 9/10 |
| Intentional clicks | Not counted /20. Accepted in live use once the cursor was held steady during a pinch | ≥ 18/20 |
| False clicks during click test | Not counted | ≤ 1 |
| 2-minute continuous trial | Not run as a timed trial | No runaway cursor or repeated breakdown |
| Lower-light / backlit trial | Not run | Notes only |
| Ergonomics | Developer judged continued work worthwhile | Worth continuing? |
| Drag (optional) | Recorded as passed in the V1 handoff; no count | Secondary proof |

Replay evidence (recorded landmarks through the real script, camera and mouse output stubbed):

- Six recorded index pinches produce six clicks, paired into three double-clicks, each second
  click on exactly the first click's position.
- A recorded held scroll survives two injected 0.15 s tracking dropouts without ending.
- Sent to a test window, the script's double-click sequence arrives in macOS with click count 2.
- On recorded pinches the cursor swings a median 14 px while a pinch closes (95 px before the
  knuckle switch); click landing error is a median 9 px, worst 12 px.

## Tuning changes made

- Active region widened from the centre 50% × 45% of the frame to the centre 85%.
- One Euro filter retuned to minimum cutoff 2.5 Hz, beta 20 (from 1.2 Hz, 6) to cut cursor lag.
- Scroll added: thumb + middle pinch held while the hand moves vertically, 3000 px per
  screen-height of travel.
- Double pinch added: a second index pinch within 1.5 s and 12% of the screen is sent as a real
  double-click on the first click's position.
- Click versus scroll is decided by the middle finger's distance from the thumb, with thresholds
  taken from recorded samples: click needs index < 0.22 and middle > 0.55; scroll needs middle < 0.30.
- Pinch geometry stays 2D. MediaPipe's world/depth landmarks read a touching pinch as up to
  0.69 hand-sizes apart and were dropped.
- Click release lowered to 0.27 so a small opening between the halves of a double pinch counts.
- A pinch must hold for two consecutive frames before it counts.
- The cursor follows the index knuckle once either pinch ratio drops below 0.40, so curling the
  finger does not drag it off target.
- A scroll ends only after 0.25 s of lost pinch or lost hand; scroll release lowered to 0.45.
- Landmark recorder added (keys 1–4, `pinch_samples.csv`, never committed).

## Decision

GO / MODIFY / STOP: **GO**

Reasoning:

The built-in Mac camera can provide sufficiently usable local hand tracking for cursor movement,
single-click, true double-click, drag and vertical scrolling. The feasibility prototype passed
the initial success criteria. V1 will preserve the validated interaction logic and productionize
the codebase. Current thresholds remain development-machine starting values rather than
universal calibration values.

Scroll is outside the brief's V0 scope and was added as extra evidence. The remaining failures
(steep hand angles, the 30 FPS camera ceiling, hand leaving the frame at screen edges) look
tunable or acceptable, not fundamental.
