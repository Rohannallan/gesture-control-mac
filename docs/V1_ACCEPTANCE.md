# V1 acceptance run

Date: 16 November 2026. MacBook Air (Apple M5), macOS 26.6.2, built-in camera, ordinary indoor
lighting. Protocol: `docs/v1/TEST_PLAN.md` section C.

## How to read this

Each test was recorded with `--record` and replayed through the live pipeline. The owner did
not keep counts, so the figures below are what the program did, taken from the recordings.
They cannot show a pinch the owner made that the program missed entirely. Pass or fail against
"no worse than the accepted V0 behaviour" is the owner's judgement from live use.

The recordings were made at commit `ca46be7`, before the active region was changed (see
"After the run"). They are on the development Mac and are not in the repository.

## Results

| # | Test | Recording | What it shows | Result |
|---|---|---|---|---|
| 1 | Tracking | `accept_tracking`, 41 s | Hand tracked throughout apart from two gaps of 0.6 s | Pass |
| 2 | Pointer | `accpept_pointer`, 64 s | Hand never lost; no click or scroll in a minute of pointing | Pass, with the edge problem below |
| 3 | Single click | `accept_clicks`, 100 s | 54 clicks; none sent as a double-click or a scroll; cursor carried under 10 px during every one | Pass |
| 4 | Double-click | `accept_double`, 163 s | 34 quick pairs (0.1–0.3 s apart), all 34 sent as click then double-click with the second exactly on the first; no pair 0.6 s or more apart was doubled | Pass |
| 5 | Drag | `accept_drag`, 114 s | 26 presses and 26 releases; 22 held a second or more; 2 under 0.1 s | Pass |
| 6 | Scroll | `accept_scroll`, 121 s | 32 scrolls, 25 of a second or more; 5 clicks also fired | Pass with a reservation, below |
| 7 | Safety | `accept_dragsafety`, 23 s | Hand taken away mid-drag: button released once, with no hand in view | Pass for hand-away; see below |
| 8 | Continuous session | not recorded | Owner used it for general work: moving, clicking, opening folders, and sending a WhatsApp message | Pass, on the owner's report |

Performance, from the metrics summaries of start checks on the same Mac: 25–27 processed
frames per second, inference 5–8 ms median, a handful of camera frames skipped in each
few-second run, no stalls.

## Reservations

- **Clicks during the scroll test.** Five in two minutes. One came straight out of a scroll:
  the middle finger lifted while the index finger was still on the thumb. The other four were
  ordinary index pinches from an open hand and may have been intended; the owner was not asked
  to avoid clicking. Not resolved either way.
- **`m` and `q` mid-drag were not done live.** Once a Finder window is being dragged, Finder
  is the front app and the keys no longer reach the preview. Accepted by the owner on the
  automated tests (`tests/test_safety.py`, `tests/test_interaction.py`), which cover both.
- **No counts of missed gestures.** See "How to read this".

## After the run

The owner reported the pointer flickering towards the edges. The cause was the hand being
partly out of the camera's view near the bottom of the screen; the active region was changed
and the owner confirmed the bottom is steadier (`docs/V1_NOTES.md`, first section). A
recording with the new region (`edges_trial`, 97 s) has 33 clicks, none a double-click or a
scroll, and 1 brief hand loss in 44 s spent in the bottom fifth of the screen.

Scrolling and dragging have not been tried live with the new region. Recorded-session replays
give the same gestures on the same frames as before, and scroll speed per centimetre of hand
travel was kept.

## Known limitations carried out of V1

Listed in `README.md` under "Scope and limitations". The ones that came from this run or the
recordings before it: clicks fail at steep hand angles; a drag held with a loose pinch can be
let go and picked up again; a scroll can end in a click if the index finger is still pinched.
