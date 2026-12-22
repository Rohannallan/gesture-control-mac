# 27 · Our first three people networks · 18 December 2026

**Phase 2.1, three small runs. Phase 0 is still open, so this closes neither phase.** One network design of our own,
4,543,062 parameters, trained from nothing on this Mac, three times. It reports a box per person and which pixels are people rather than the place.

## What the first one learnt from

10,704 COCO photos whose licence allows commercial use, 44,421 people, 12 passes at 320 px, 2,204 s of training. In 30% of
views the picture is turned to any angle. Before the run, the network had to learn 32 fixed pictures: it found 59 of 62 people.

## Baseline

A person counts as found when a box overlaps theirs by at least half, at a score of 0.30.

| Check | Found | Share |
|---|---:|---:|
| COCO val2017, everyone (never trained on) | 3,634 / 10,777 | 33.7% |
| COCO val2017, large people | 2,299 / 3,849 | 59.7% |
| COCO val2017, small people | 183 / 3,206 | 5.7% |
| COCO val2017, people wider than tall | 59 / 500 | 11.8% |
| Our gym and court frames, draft labels | 14 / 32 | 43.8% |
| Lying people in those frames | 0 / 3 | 0% |
| 30 staged falls, last frame, draft boxes | 4 / 30 | 13.3% |

COCO AP is 0.111 and AP50 is 0.279. There are 109 false boxes per 100 COCO photos. The plan asks for at most 1 per 100 frames.
Person pixels overlap the marked outlines by 48.7%.

On 40 staged activity clips (URFD) at least one box was reported in 92.6% of upright frames and 66.3% of lying frames. That check
has no boxes to compare with, and chairs were often boxed, so it overstates what was found. Read the 30 falls instead.

## What failed, seen by eye

- The man lying on the gym floor is missed completely: dark clothes on a dark floor, partly behind a rack.
- Office chairs and a backpack are reported as people. No photo in this run was free of people.
- On fallen people only the bent legs are boxed, or only skin is marked as a person.

## Second run: rendered people and empty places

Same network, seed, passes and number of steps. In 35% of views the photo is replaced by one of 4,651 cleared places with nobody
labelled in them: a third left empty, the rest with one to three rendered people.

| Check | First | With rendered people |
|---|---:|---:|
| 30 staged falls, last frame, draft boxes | 4 / 30 | **8 / 30** |
| False boxes per 100 COCO photos | 109 | **79** |
| Person pixels overlapping the outlines | 48.7% | **51.0%** |
| COCO, everyone | **33.7%** | 30.6% |
| COCO, small people | **5.7%** | 3.7% |
| COCO, people wider than tall | 11.8% | 12.8% |
| COCO AP50 | **0.279** | 0.265 |
| Gym and court frames, draft labels | **14 / 32** | 11 / 32 |
| False boxes in those frames | **3** | 10 |
| Lying people in those frames | 0 / 3 | 0 / 3 |

**Decision: the mix is promising and is not adopted.** It doubled the fallen people found, from a low base, and lost people elsewhere.
Seen by eye: the gym man on the floor is still missed. Weight plates are boxed together with the bystander, and an object at the
edge of the court is boxed in all four frames. In the staged room the office chairs are boxed more often and with higher scores, although
the empty places include chairs. Each mix was trained once, so small differences may be chance.

Possible causes, not yet separated: a third fewer real people were seen in the same number of steps; plain rendered clothes may teach that
smooth cloth-like shapes are people; and 320 px leaves little of a small or far person.

## Third run: 15% instead of 35%

Same seed and number of steps; the order of the photos differs, because training can now resume.

| Check | 0% | 15% | 35% |
|---|---:|---:|---:|
| 30 staged falls, last frame, draft boxes | 4 | **13** | 8 |
| False boxes per 100 COCO photos | 109 | 101 | **79** |
| COCO, everyone | **33.7%** | 32.0% | 30.6% |
| COCO AP50 | **0.279** | 0.265 | 0.265 |
| Gym and court frames, of 32 | **14** | 11 | 11 |
| False boxes in those frames | **3** | 11 | 10 |
| Lying people in those frames, of 3 | 0 | 0 | 0 |

**Decision: 15% is the starting recipe for longer runs. No network is adopted.** The gain on staged falls is the largest so far, and all 30
come from one room. The result does not rise steadily with the share, so part of it may be chance. The gym man on the floor is still
missed, a weight rack is boxed in that frame, and office chairs are still boxed. Most scores sit between 0.30 and 0.50: the networks are unsure
of almost everything, which fits too little training.

Next, one change at a time: longer training at 15%, then 512 px input, then a second seed of the best, then a larger network.

## Limits

The box scores on our own frames use draft labels from two development shots. URFD is staged, is for research use and is only
measured, never trained on. Speed on the reference box is not measured. No incident logic ran.
