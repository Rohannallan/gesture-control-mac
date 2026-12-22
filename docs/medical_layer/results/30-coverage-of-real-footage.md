# 30 · What real footage we have · 19 December 2026

Counted from published labels by `medical_layer/dataset/coverage_chart.py`. No Open Images photo is downloaded yet and nothing was trained.
Every Open Images photo counted is listed as CC BY 2.0. Google does not warrant that, so each photo keeps its source link and author.

| Posture, Open Images | People labelled | Photos |
|---|---:|---:|
| Standing | 1,186,070 | 367,911 |
| Sitting | 537,267 | 170,735 |
| Walking | 148,757 | 67,947 |
| Running | 24,549 | 10,237 |
| **Lying** | **10,842** | **8,695** |
| Jumping | 3,525 | 2,591 |

For comparison, the 10,704 COCO photos used so far hold 435 people whose marked trunk is flat or lower.

| Rarer word, confirmed for the whole photo, no person box | Photos |
|---|---:|
| Crawling / Kneeling / Squat | 313 / 205 / 90 |
| Falling / Fainting | 120 / 54 |
| Injury / First aid | 246 / 133 |

No label exists here for bending. Of the 1,397 lying people who also carry MIAP descriptions: 783 middle-aged, 369 young, **10 older**, 235 unknown;
362 are partly hidden. Age and gender are what a viewer perceived.

GMDCSA24: 160 clips, 21.5 minutes, 4 people, 79 fall clips. All clips open. By eye, men in a few small home rooms, seen from low cameras.
Two activity entries have no readable time and are counted apart.

## Gaps

Older people on the floor, children falling, women falling on video, kneeling and bending, high security-camera views, dark clothes on dark floors,
crowded rooms, outdoor falls and bad weather. "Lying" also covers beds, beaches and sport. The share on floors is unknown until the photos are seen.
Posture boxes do not mark everyone in a photo, so other people must be boxed before training or they would be taught as background.
