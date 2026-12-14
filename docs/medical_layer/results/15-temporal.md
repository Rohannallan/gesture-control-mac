# 15 · Visible ground over time · 14 December 2026

**Phase 0, Level 1. Keep the single-frame default.** The optional offline check finds
some previously missed gym floor. It loses too much ground in rain and often has
no reliable view. It must not confirm a floor, calibrate a distance or suppress
an incident. No live camera was opened.

[30-second review](../../../runs/medical_layer/phase0/temporal/review.mp4) ·
[Development results](../../../runs/medical_layer/phase0/temporal/development.json) ·
[Held-out results](../../../runs/medical_layer/phase0/temporal/held_out.json)

## What did the preceding second add?

Each of 12 labelled endpoints has up to one second of earlier video, 130 frames
in total. The comparison uses the same presentation times and sparse polygons as
[the earlier check](14-surface.md). Recovery is the percentage of marked ground
pixels outlined. A withheld result contributes zero recovered pixels. Unmarked
areas cannot establish overall precision. Sites and people are too few to estimate
general reliability.

| Development endpoint | Single frame | Repeated observations |
|---|---:|---:|
| Gym incident at 2.50 s | 14.8% | Withheld, translation |
| Gym incident at 8.40 s | 39.1% | Withheld, changed view |
| Overhead gym | 0% | 8.7% |
| Gym walkthrough | 85.7% | 91.2% |
| Amsterdam street | 0% | Withheld, translation rejected |
| Italy and New York streets, one each | 0% each | Both settling |
| Fixed CCTV in rain | 36.0% | 2.3% |
| London street | 82.1% | 81.1% |
| Waterfront | 42.9% | 57.8% |

| Held-out endpoint | Single frame | Repeated observations |
|---|---:|---:|
| Seoul street in rain | 14.9% | Withheld, settling |
| Overhead plaza | 87.9% | 80.2% |

Across the ten development endpoints the two methods recovered 137,147 and 101,702
of 327,237 marked ground pixels respectively. On the two held-out endpoints the
counts were 65,814 and 52,709 of 119,918. The temporal method returned six drafts
and withheld six. Its drafts included no pixels marked as people, equipment or
vehicles in this small sample.

**Why the gym improved.** A simple majority vote across the two gym incident
sequences included 615 and 1,673 marked person pixels. The camera had moved.
The revised method allows smaller candidate patches, then requires three consecutive
fixed-view observations and vetoes local changes relative to the camera reference.
[Separating those effects](../../../runs/medical_layer/phase0/temporal/diagnosis.json)
shows where the gains came from. Smaller patches alone recovered 5,134 marked
pixels in the overhead gym. The visibility checks retained 1,393. Applying the
checks to the original proposals alone recovered zero there. In rainy CCTV footage
the smaller-patch settings already reduced 13,415 pixels to 1,616 before the
visibility checks reduced that to 842.

![Lost pavement in rain](../../../runs/medical_layer/phase0/temporal/page3.jpg)

**Decoder sensitivity.** In the first run the last frame came from the existing
JPEG or PNG while preceding pictures came directly from video. On the plaza this
caused an alignment rejection. On the rainy CCTV endpoint the single-frame count
changed from zero to 13,415 when the saved JPEG was replaced. We repeated all
windows with continuous video decoding and independently decoded the exact endpoint
timestamps. [Both video runs](../../../runs/medical_layer/phase0/temporal/endpoint.json)
agreed on all 12 pairs of counts. This explains the difference from the still
benchmark. The held-out recordings never determined thresholds.

## People and visibility

A short MOT17-02 trial preceded two batches of 560 frames across seven sequences.
The second batch is additional development footage from the same sequences.
Only compare pedestrian probes on frames where the temporal check could run.

| Frames per sequence | Eligible frames | Nonempty drafts | Box centres included | Points at 80% of box height included |
|---|---:|---:|---:|---:|
| [1–80](../../../runs/medical_layer/phase0/temporal/mot1.json) | 234 | 230 | 0 / 5,204 | 0 / 5,276 |
| [401–480](../../../runs/medical_layer/phase0/temporal/mot401.json) | 220 | 210 | 0 / 6,532 | 5 / 6,581 |

The single-frame default included zero lower points on those eligible frames.
The smaller patches alone included 12 and 95 respectively. All five remaining
temporal overlaps occurred in MOT17-04 frames 417–421 on the same pedestrian.
A box includes visible pavement too. These probes cannot establish limb overlap.

![Five lower-body probes, original above and outline below](../../../runs/medical_layer/phase0/temporal/hits.jpg)

A [separate test](../../../runs/medical_layer/phase0/temporal/veto.json) supplied
annotated pedestrian boxes as exclusions on MOT17-04 frames 401–480. Proposed pixels
inside boxes dropped from 158,088 to zero. Total proposed pixels fell from
25,480,944 to 24,397,416. This measures the exclusion mechanism with supplied
annotations. Automatic person masks are still needed.

## Changed objects and camera failures

Three source pictures preceded 30 MOT17 backgrounds with nine interventions each.
In [270 controlled trials](../../../runs/medical_layer/phase0/temporal/control.json)
a 16 × 16 patch changed by 7, 14 or 60 levels stayed excluded in all 90 trials
through four checks. All 30 explicit masks also held. The original patch returned
on the third clean observation in 30 of 30 tests. All 120 gap, darkening, translation
and zoom trials withheld the result on the first affected frame. Early variants
missed lower contrast changes. A coherent 3 × 3 change now adds a two-cell margin
at 320 × 180. Smaller, similar-looking or already present objects can still be missed.
The reference expires after five seconds. This check has no long-term object memory.

## Two simultaneous recorded cameras

A four-second check preceded the full [66.76-second replay](../../../runs/medical_layer/phase0/temporal/paired.json)
at 15 checks/s per camera. The original recorder timestamps determined sample
selection. Both streams completed locally in 3.73 seconds. Processing times include
camera checks and exclude decoding. Availability is separate from correctness.

| Camera | Sampled | Ground check available | Nonempty draft | Median / p95 |
|---|---:|---:|---:|---:|
| MacBook | 992 | 896 | 467 | 3.29 / 3.86 ms |
| Kreo | 1,001 | 684 | 457 | 3.22 / 3.90 ms |

Both returned a draft on 272 of 991 shared ticks. No home ground labels or scale
were inferred. In a [20-second fault replay](../../../runs/medical_layer/phase0/temporal/isolation.json),
all 301 MacBook results stayed identical while Kreo lost 30 samples, reconnected,
shifted 56 pixels and returned. No previous Kreo mask survived those transitions.
Only diagnostic data was saved from this home take. Reference hardware remains open.

## Repeat locally

The offline trial took about eight minutes of active work within a ten-minute budget.
The video contains only public examples. Use a fresh output name for the paired replay.

```sh
D=runs/medical_layer/phase0/temporal
P=.venv/bin/python
"$P" -B -m medical_layer.dataset.site_replay datasets/medical_layer/own/2026-12-09-living-down-01 "$D/recheck.json" --ground
for split in development held_out
do
  PYTHONPATH=. "$P" -B "$D/samples.py" "$split"
  PYTHONPATH=. "$P" -B "$D/evaluate.py" "$split"
done
```

Next investigate the sensitivity to decoding, rain and camera motion on development
footage. Keep current visibility separate from historical ground and evaluate overlap
on actual limb outlines before considering automatic use.
