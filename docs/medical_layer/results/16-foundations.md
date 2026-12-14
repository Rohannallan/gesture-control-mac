# 16 · Benchmark audit and surroundings intake · 14 December 2026

**F1 and F2, Phase 0.** A local audit and an intake queue are ready for review.
The benchmark remains open. No new labels were confirmed and no training ran.

[24-second review](../../../runs/medical_layer/phase0/foundations/review.mp4) ·
[Foundation checks](../FOUNDATION_CHECKS.md) ·
[First recording guide](../SURROUNDINGS_COLLECTION.md) ·
[Full audit by place and split](../../../runs/medical_layer/phase0/foundations/foundation.json)

## F1 · What can support a score?

The audit verified the hashes of 13 source files, read 23 windows and checked both
category annotation formats against their actual parents. Two gym masks refer to
the people annotations. Ten other masks refer directly to the window manifest.
The queue is regenerated for comparison and stays separate.

| Evidence | Confirmed | Draft | Collection goal |
|---|---:|---:|---:|
| Event windows | 2 | 11 | At least 30 distinct real incidents |
| Falls within those events | 2 | 10 | At least 100 real falls |
| Normal windows | 0 | 10, totalling 87.2 s | At least 20 hours |
| People frames | 0 | 8 | About 2,000 |
| Sparse category frames | 0 | 12 | Representative reviewed coverage by place |

Only two event labels are confirmed. The 92 additional candidates total 460 s.
Neither their content nor their continuity has been confirmed. An event count alone
cannot establish distinct real-world incidents across views or edited footage.

All eight people frames come from two development shots. Of 32 boxes, 14 have
unknown posture. Only 40 joints have visible reference coordinates. The held-out
set has one confirmed fall, ten draft event windows, two draft normal windows and
two draft category frames. It has no labelled body frames. The 12 category drafts
cover 602,052 pixels, leaving 2,431,548 unmarked. All 23 windows lack measured
camera height and an exact headcount. Those fields remain unknown.

![Unmarked regions in a gym frame](../../../runs/medical_layer/phase0/foundations/page2.jpg)

## F2 · Two clocks per camera

A short 826-frame file was checked first. Its manifest referenced a missing timing
log. Intake rejected that declaration. A video-only check succeeded with capture
time explicitly unavailable. No temporary copy was retained. The full paired take
was read in place using the recorded consent and timing logs. Both views reserve
one development site, `home-a`. The original benchmark remains unchanged.

| View | Frames | Media span | Recorder span | Recorder minus media | Longest recorder gap |
|---|---:|---:|---:|---:|---:|
| MacBook | 1,983 | 66.067 s | 66.059 s | −7.2 ms | 53.5 ms |
| Kreo | 3,997 | 66.600 s | 66.761 s | +161.4 ms | 66.9 ms |

Spans run from first to last timestamp. The Kreo difference is within one stream.
It does not establish a 161 ms offset between cameras. The [local record](../../../runs/medical_layer/phase0/foundations/pair.json)
preserves both clocks. The time midpoint changed from indices 991 and 1,998 on the
media clocks to 992 and 2,001 on the recorder clocks. No home image or audio
appears in the review.

![Why capture times matter](../../../runs/medical_layer/phase0/foundations/page3.jpg)

Two synthetic six-second clips at 20 and 30 fps exercised intake end to end.
The [queued frames](../../../runs/medical_layer/phase0/foundations/demo.json) were
0, 60, 119 and 0, 90, 179. Both remained pending. Tests cover permission,
incomplete decode, site and camera conflicts, duplicate content and untrusted paths.
Exact hashes cannot detect re-encoded duplicates or misnamed locations. Three
review frames are an index into the footage and can miss brief changes. This is
offline file validation using the existing FFprobe tool. No reference device
performance is claimed.

Active work took about eight minutes in a ten-minute experiment. The next check is
to label one unchanged chair behind an obstruction and one changed chair position,
then score old-region withdrawal, return and false changes on each camera.
