# Experiment E: a scroll that ends in a click

**Date:** 17 November 2026 · **Code:** branch `v2` after Phase 8 · **Decision: KEEP**

## Hypothesis

When a scroll ends in an unwanted click, the index finger was already resting on the thumb
during the scroll and stayed there as the middle finger lifted. Such a pinch is not a new
click. Requiring the index finger to be seen open after a scroll before it can click removes
the fault without making a deliberate click after a scroll any harder.

## Recordings

All sixteen V1 recordings (363 presses, 50 scrolls). `experiments/after_scroll_clicks.py`
lists every press within 1.5 s of a scroll ending:

| Take | Time | After the scroll | Index, lowest during scroll | Index, widest in between | Held | What it is |
|---|---|---|---|---|---|---|
| `accept_scroll` | 81.33 s | 0.07 s | 0.02 | 0.08 | 0.16 s | **The fault**: the finger never opened |
| `scroll_down_up` | 29.69 s | 0.15 s | 0.37 | 1.54 | 0.03 s | One-frame blip after the finger had opened |
| `click_angles` | 12.95 s | 0.63 s | 0.14 | 0.70 | 0.84 s | Deliberate click |
| `accept_scroll` | 55.70 s | 1.10 s | 0.23 | 0.53 | 0.13 s | Deliberate click |
| `double_pinch` | 30.11 s | 1.24 s | 0.14 | 1.06 | 0.13 s | Deliberate click |
| `double_pinch` | 30.32 s | 1.44 s | 0.14 | 1.06 | 0.09 s | Deliberate click (second of a double) |

## Rule

In `GestureRecognizer`: when a scroll ends with the index reading at or below `PINCH_EXIT`
(0.27), a click pinch cannot start until the index reading has been above `PINCH_EXIT`. It
uses the existing release threshold, adds no timer, and does nothing when the index finger
was open as the scroll ended.

## Baseline against candidate, all sixteen recordings

| | V1 | With the rule |
|---|---|---|
| Presses | 363 | 362 |
| The fault at `accept_scroll` 81.33 s | clicks | does not click |
| Every other press and release | | identical, to the frame |
| Scroll in `accept_scroll` | 1396 events, 1021 px | 1399 events, 1014 px |

The scroll figures differ only in `accept_scroll`: with the false click gone, the hand,
which was still scrolling, is recognized as scrolling three frames sooner.

All four deliberate clicks after a scroll are untouched: in each, the index finger had
opened to 0.53 or more.

## Not done

The 0.15 s blip in `scroll_down_up` is not this fault (the finger had opened) and is not
blocked. One example of a 0.03 s pinch is not enough to justify a timed lock-out after
every scroll, which would also delay real clicks.

## Regression test

`tests/fixtures/recordings/scroll_ends_index_down.jsonl` is 5.5 s of `accept_scroll`
around the fault. `test_scroll_ending_with_the_index_finger_down` requires three scrolls and
no click. Five scripted tests in `tests/test_modules.py` cover the rule's edges.

## To confirm live

Scroll, then click straight away, several times. The click should need nothing more than
it did: the index finger lifts off the thumb between the two anyway.
