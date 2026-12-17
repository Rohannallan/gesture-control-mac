# 25b · Does a hidden person's track move to a bystander?

17 December 2026 · Phase 0.4 scorer check, pending review · 10-minute time box

[20-second replay](../../../runs/medical_layer/phase0/hidden-id-25/review.mp4) ·
[Frame-level evidence](../../../runs/medical_layer/phase0/hidden-id-25/audit.json) ·
[Original return check](05-occlusion.md) · [Benchmark](25-benchmark.md)

A person disappears behind someone else. Their original track ID appears on
a bystander for one frame and then returns to the right person. Comparing
only the two visible endpoints gave full credit. The new scorer checks each
explicitly hidden frame and records the first conflicting assignment.

**Real public footage, scripted outputs.** We changed one track assignment in
each of three extracts. All 2,675 visible reference boxes still matched.
The old endpoint measure credited all 40 returns. The new measure credited
37 and flagged all three transfers. This tests the scorer. No tracker ran.

| MOT17 extract | Track | Bystander | Source frame | Endpoint matches | Retained without a conflict |
|---|---|---|---:|---:|---:|
| 05 · Street | T53 | 124 | 523 | 8 / 8 | 7 / 8 |
| 09 · Street | T8 | 19 | 190 | 19 / 19 | 18 / 19 |
| 11 · Mall | T39 | 44 | 713 | 13 / 13 | 12 / 13 |

![Track 39 assigned to a different pedestrian for one frame](../../../runs/medical_layer/phase0/hidden-id-25/11-fault.jpg)
![The original track returns after 32 hidden frames](../../../runs/medical_layer/phase0/hidden-id-25/11-return.jpg)

The controls with unchanged, replaced and missing IDs still scored as expected
on all three extracts. The first trial changed a bystander on their own return
frame and affected two records. The isolated trials choose a bystander visible
on both neighbouring frames. The scorer still checks each person separately.
The second clip has two obstructions only five visible frames apart. The replay
starts at the last clear stretch before the second obstruction. Each gap gets
a fresh record. Half-speed playback pauses at the transfer and return.
Source frame numbers are one-based. The evidence index starts at zero within
the extract and uses the extract's time base.

## Independent checks

A backward scan of seven MOT17 training sequences agreed with the forward
scorer on the person, return frame and hidden duration in frames for all
489 returns. There were 5,316 frames, 101,812 visible and 10,485 hidden
person-frames. The clean control retained 489 of 489.

- For each return, assign the absent person's ID to a visible pedestrian for
  one frame. Test the first, middle and last eligible frames where distinct.
  The scorer found all 1,308 transfers at the exact frame and assigned label.
- Inject one unmatched output carrying that ID into each gap. The scorer
  marked all 489 unresolved. No bystander was inferred.
- Two audit runs gave identical evidence after excluding run time. The second
  took 0.47 s on the development Mac, excluding video rendering. The suite
  passed 257 medical-layer tests plus the package boundary test.

The full scan operates on labelled associations. Only the three short
extracts also exercise box matching. Results are conditional on that matching
and the supplied visibility labels. No held-out footage, hardware benchmark,
identity recognition, automatic alerts or field accuracy claim is involved.

## How to read the report

`endpoint_retention` preserves the previous calculation. `retention` now
requires the same ID and no conflicting or unresolved use during the gap.
Both use the count of returns with a prior ID as denominator. A different or
missing ID at return remains changed or missing. Separate counters preserve
conflicts even in those cases. The per-frame evidence survives if the person
never returns. No hidden location is inferred.

An unmatched or ignored prediction carrying the ID could be a prediction
behind the obstruction. It remains unresolved. With no labelled continuity
across a missing frame, camera or shot change, the scorer drops the link.
A clean result only rules out documented conflicts in those frames.

## Repeat locally

The scripts read the existing public training annotations and the three
verified extracts from result 05. Use a fresh destination from the project
root. The scripts contain no recordings. Keep the outputs local under the
[existing data terms](../DATA.md) for MOT17 research.

```sh
umask 077
D=runs/medical_layer/phase0/hidden-id-25
T=$(mktemp -d "$D/recheck.XXXXXX")
cp "$D/audit.py" "$D/review.py" "$T/"
PYTHONPATH=. .venv/bin/python -B "$T/audit.py"
PYTHONPATH=. .venv/bin/python -B "$T/review.py"
.venv/bin/python -B -m unittest tests.medical_layer.test_hidden_ids
```
