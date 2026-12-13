# Failures: the product (medical layer + lab, real world)

> The 62 failures of the first product (this repository, tag `product-baseline-2026-12-12`).
> The rebuilt product is checked against each one; new failures are added below the old ones.

Every failure found, big or small, until it is fixed and the fix is measured (owner, 10 December
2026). One line per failure, newest last. Nothing is removed: a fixed one stays, marked fixed, with
the commit and the measurement that shows it.

Fixes are tuned on the clips listed here; whether they work is judged on new footage the owner
brings afterwards, never on the clips they were tuned on (owner, 10 December 2026).

Severity: **high** (misses or invents an emergency, or fails the owner's bar), **medium** (wrong
reading that later rules usually absorb), **low** (cosmetic, speed, or tooling).
Status: open, partly fixed, fixed (commit), rejected (the idea, not the failure).

| # | Found | Part | Failure | Evidence | Severity | Status |
|---|---|---|---|---|---|---|
| F1 | 9 Dec | Tracking | Two people passing within arm's length of the camera swap numbers | Living take 1: Mac 3 swaps, Kreo 1 (`2026-12-09-tracks.md`) | high | open |
| F2 | 9 Dec | Tracking | Single-frame tracks: a number given for one frame and never seen again | Living take 1, Kreo: 2 (`2026-12-09-tracks.md`) | low | open |
| F3 | 9 Dec | Floor | The floor cannot be fitted for a camera that saw too few people standing | Living take 1, Mac camera: 3 samples, refused (`2026-12-09-down.md`) | medium | open |
| F4 | 9 Dec | Down | A person lying with feet toward a high camera within about 3 m reads "low", not "lying" | Geometry test, corner camera (`down.py` docstring, `test_down.py`) | high | open |
| F5 | 9 Dec | Down | Sitting on a sofa reads "low" (0.62-0.68), close to the lying line when slumped | Living take 1 (`2026-12-09-down.md`) | medium | open |
| F6 | 10 Dec | Listening | Hindi and Telugu "I'm okay" often missed (spelt too freely to match exactly) | Help-words bench: hi okay 0-1 of 1, te auto 0 of 1 (`2026-12-10-help-words.md`) | medium | open |
| F7 | 10 Dec | Listening | Calls for help lost in loud noise: 0 dB caught English 3/8, Hindi 0/3, Telugu 0/3 | Help-words bench | high | open |
| F8 | 10 Dec | Listening | Telugu not recognised unless Whisper is told the language (auto: 1/3 clean) | Help-words bench | high | open (a site must set its languages) |
| F9 | 10 Dec | Listening | A Telugu call for help ("సహాయం చేయండి" as Whisper spelt it) missed at HELP_NEAR 0.3 | `test_help_words.py` | medium | open |
| F10 | 10 Dec | Listening | Whisper loops in noise ("I like the video" repeated) and once took 30 s for a 4 s clip | Help-words bench | medium | open (live listener must cut it short) |
| F11 | 10 Dec | Listening | Synthetic voices and a synthetic crowd only: not measured on real people or real noise | — | high | open (needs owner's noise recordings) |
| F12 | 10 Dec | Finding people | The light finder (YOLOX-tiny) missed people lying on the floor: about half of on-ground frames in URFD falls had no body | URFD (`2026-12-10-public-falls.md`) | high | partly fixed (new finder, not yet re-measured on URFD) |
| F13 | 10 Dec | Down | Falls at the bottom edge of a low camera, head or feet cut off, read "unavailable": 2 of 18 caught from that view | URFD setup 11 | high | open (camera placement advice; second camera) |
| F14 | 10 Dec | Down | Deep crouch (picking something up) read "lying" for 0.3-1 s | URFD: 8 of 70 clips | medium | open (DOWN_HOLD_S absorbs it; the reading is wrong) |
| F15 | 10 Dec | Down | URFD clips are shorter than DOWN_HOLD_S, so the down episode's timing was not tested on real falls | URFD | medium | open (owner's takes) |
| F16 | 10 Dec | Finding people | Turned-picture search did not help lying people (ankles not read in turned boxes) | URFD, 70 clips | — | rejected |
| F17 | 10 Dec | Finding people | The light finder found only 57% of people in crowds (11% of small, far people) | Finder bench, 12 public clips (`2026-12-10-crowds.md`) | high | fixed (YOLOX-m in four parts on CoreML: 93%, small 90%) |
| F18 | 10 Dec | Finding people | Still missed with the new finder: 7% of people overall; 12% on the collapse clip, 17% on the gym-floor clip | Finder bench, product finder | high | open |
| F19 | 10 Dec | Finding people | Gym mirrors: reflections are boxed as people | Finder bench frames, crowd-gym-high | high | open (surroundings setup: mirror zones) |
| F20 | 10 Dec | Finding people | A person lying on the gym floor gets a loose box that takes in nearby equipment | Finder bench frame, incident-gym-floor | medium | open |
| F21 | 10 Dec | Measurement | "Found" is measured against a larger model, not hand-marked truth; the larger model itself boxed a barbell rack as a person | Finder bench frames | medium | open (hand-marking tool) |
| F22 | 10 Dec | Speed | Tracking a crowd is far slower than real time: 28 s of a dense street took 7 min 20 s; the 32-person plaza 11x slower than real time | track_take timings | high | partly fixed (looks on CoreML, 15x faster); body points per person per frame still the bottleneck |
| F23 | 10 Dec | Speed | The looks model took 1.7 s a frame in a crowd (one person at a time on the CPU) | Timing, crowd-italy-street | high | fixed (CoreML, 1.8 ms a person) |
| F24 | 10 Dec | Speed | Batching the looks model on the CPU gave no gain | Timing | — | rejected |
| F25 | 10 Dec | Speed | Body model on CoreML: a seen point sometimes lands up to 366 px away | CPU vs CoreML comparison, 8 frames | medium | open (body model kept on the CPU) |
| F26 | 10 Dec | Tracking | 282 numbers for 45 s of the London street: people are given new numbers when they should keep theirs | fixed-london-bondstreet | high | open |
| F27 | 10 Dec | Tooling | The importer's first run failed on macOS screen-recording names (a hidden narrow space before "PM") | import_video | low | fixed (files found by their real names) |
| F28 | 10 Dec | Setup | The system knows people and a floor but not the surroundings: mirrors, screens, posters, equipment, mats, roads | Owner, gym clips | high | open (surroundings setup, planned) |
| F29 | 10 Dec | Floor | A moving camera (walking tours) cannot have a floor, so "down" cannot be read on it | Crowd clips | low | open (product cameras are fixed; noted) |
| F30 | 10 Dec | Lab | URFD licence is non-commercial; the owner accepted the risk for now | URFD page | low | open (owner's decision recorded) |
| F31 | 10 Dec | Tracking | People lose their number and get a new one: numbers per person in view 2.7 (plaza), 12.7 (London), 9.0 (rain street), 4.0 (collapse) | Tracks of five public clips (`2026-12-10-crowds.md`) | high | open |
| F32 | 10 Dec | Tracking | In London the churn is in the far background crowd: small people hiding behind each other get new numbers; people in front keep theirs | Monitor render, fixed-london-bondstreet 20-21.5 s | high | open |
| F33 | 10 Dec | Finding people | A person on a poster in a shop window is tracked as a person (#147) | Monitor render, fixed-london-bondstreet | high | open (surroundings setup: picture zones) |
| F34 | 10 Dec | Finding people | A dog statue at a shop door is tracked as a person (#111) | Monitor render, fixed-london-bondstreet | medium | open |
| F35 | 10 Dec | Finding people | Gym equipment boxed as people (incident-gym-floor, 6 s) | Monitor render | medium | open |
| F36 | 10 Dec | Body points | The man lying on the gym floor: his skeleton is drawn across the weight plates (points on the equipment) | Monitor render, incident-gym-floor 9 s | high | open |
| F37 | 10 Dec | Tracking | A cut in the video (news montage switching cameras or zoom) is not noticed: everyone gets new numbers and old ones linger | incident-gym-floor (cuts at about 5 s and 15 s) | medium | open (cut detection; real cameras do not cut) |
| F38 | 10 Dec | Monitor view | Labels of nearby people pile on top of each other ("UNKNOWN UNAVAILABLE" over each other) | Monitor render, incident-gym-floor 15 s | low | open (HUD redesign) |
| F39 | 10 Dec | Floor | No floor fitted yet for the public fixed-camera clips, so posture and "down" read unavailable on them | Monitor renders | medium | open |
| F40 | 10 Dec | Tracking | MOT17 fixed-camera baseline far below the bar: IDF1 40.9 / 61.4 / 52.3 (target 75), 125 / 66 / 98 number switches, up to 2.31 numbers per person | `experiments/mot_score.py`, MOT17-02/04/09 | high | open |
| F41 | 10 Dec | Finding people | People mostly hidden behind others are rarely found: under 25% visible, 24-43% found (over 75% visible: 90-99%) | MOT17 recall by visibility | medium | open |
| F42 | 10 Dec | Finding people | For a half-hidden person the box covers what shows, not the whole body, so it misses MOT17's full-body box (counts as a miss and a false box) | MOT17 precision 63-77% | low | open (a convention; affects scores, not safety) |
| F43 | 10 Dec | Tooling | motmetrics' own overlap function fails on numpy 2 | mot_score crash | low | fixed (overlap computed in mot_score) |
| F44 | 10 Dec | Finding people | The crowd finder (ByteTrack YOLOX-x, CrowdHuman+MOT20) takes 160-270 ms a frame on this Mac: about 4 frames a second, not live | `experiments/crowd_finder.py` | high | open |
| F45 | 10 Dec | Tracking | The densest street (MOT17-02) stays at IDF1 58% with the best settings: 60% of people found, 218 number switches | `experiments/track_variants.py` | high | open |
| F46 | 10 Dec | Tooling | OSNet (Market-1501, Qualcomm ONNX) separates people worse than today's Youtu model (AUC 0.95-0.99 vs 0.99-1.00): rejected | `experiments/looks_bench.py` | low | closed (rejected) |
| F47 | 10 Dec | Tracking | Most number switches are swaps where two people overlap (02: 122 of 218; 09: 46 of 57), mostly while both are in view: the box-overlap and look costs pick the wrong pairing as people cross | `experiments/track_failures.py` | high | open |
| F48 | 10 Dec | Tracking | Moving cameras (MOT17-13, filmed from a moving vehicle): no camera-motion compensation, so predicted boxes land in the wrong place | held-out IDF1 61% | low (product cameras are fixed) | open |
| F49 | 10 Dec | Tooling | In the variant replays, boxes under 0.5 have no saved look, so the second pass joins them unchecked; replays slightly overstate swaps against the live tracker | `experiments/crowd_finder.py` | low | open |
| F50 | 10 Dec | Finding people | The crowd finder finds people lying on the floor less often than today's finder (URFD: a sure box on 44% of lying frames vs 57%; falling 83% vs 90%; standing 83% vs 97%): trained on street crowds, it cannot replace today's finder alone | `experiments/lying_finders.py` | high | open |
| F51 | 10 Dec | Speed | Crowd cameras run at 8.0 frames read per second of work on the London clip (30+ people), under the 10 asked; at that rate MOT17 IDF1 is 65.3% (every 4th frame), under the 70% asked. The small picture: 9.2 a second, 64.2%. Today's room finder in a crowd is slower still | `emergency/track_take.py` summary; `experiments/track_variants.py` | high | open (step 3: a smaller crowd-and-floor finder) |
| F52 | 10 Dec | Finding people | The gym: both finders together box lying people best (63% vs 57%) but take about 180 ms a read, about 4 a second; the gym keeps today's finder | `experiments/lying_finders.py` | medium | open (step 3) |
| F53 | 10 Dec | Speed | My Kalman tracker predicted each track once per pairing (about 1,600 times a frame, 44 ms) | profile of the London clip | low | fixed (one prediction per track per frame) |
| F54 | 10 Dec | Training data | The public fall collection boxes only the fallen person; standing people beside them are unboxed, which would teach the finder that standing people are not people | drawn sample of 12 pictures | high | fixed before training (the large crowd finder boxes the others) |
| F55 | 11 Dec | Measuring | Check A was judged on one replay of five clips; the same finder run three near-identical ways scored 67.0-70.3%, and the 70.3% was the luckiest of three starting frames. Steadier (seven clips, three starts): 67.5%, under the 70% | `track_variants.steady` | high | open (measure fixed; score under target) |
| F56 | 11 Dec | Speed | The crowd finder on the graphics chip (Core ML) is faster alone (47 vs 61 ms) but slower beside the looks (91 vs 82 ms): the chain fell from 10.1 to 7.8 frames a second | `experiments/coreml_convert.py` | low | closed (rejected) |
| F57 | 11 Dec | Measuring | `experiments/lying_finders.py` gave the finders the whole URFD video, the depth picture beside the colour one; today's finder often boxed the person in the depth picture. Every URFD finder result before 11 Dec is void (check B's 57%, the trained finder's 92% standing). Colour only: today's finder lying 55% / standing 96%, crowd finder 49% / 86% | 45 frames drawn | high | fixed (colour half, as public_falls) |
| F58 | 11 Dec | Training data | URFD colour frames came in with the public fall collection: the near-copy check hashed the whole two-picture frame, so it never matched them (71 pictures confirmed by eye; 69 of 70 clips have a frame near one). The trained finder's URFD results (lying 75%) do not count | `experiments/finder_train/prepare.py` | high | open (needs a held-out fall test: Blender, the owner's recordings; a clean retrain must hash the colour half) |
| F59 | 11 Dec | Finding people | On URFD colour, the trained finder boxes standing people less often than today's finder (84% vs 96%), even having seen URFD frames | `experiments/lying_finders.py` | high | open |
| F60 | 12 Dec | Licences | Rooms read bodies with RTMPose body7 (research-only data) | `emergency/people.py` | high | fixed for rooms (RTMO-s COCO); crowd cameras still use RTMPose body7 and a CrowdHuman finder |
| F61 | 12 Dec | Finding people | RTMO-s (rooms, from 12 Dec) misses a man lying on a gym floor filmed from high (incident-gym-floor, 9-13 s: best lying box 0.00-0.49; YOLOX-m with four parts 0.34-0.89). URFD had shown it finds fewer people lying (44% vs 55%) but the same falls caught, and that was taken as enough | `experiments/rtmo_trial.py`; this clip | high | fixed the same day (rooms back to "yolox"); RTMO only if it learns lying people |
| F62 | 12 Dec | Floor | A short clip, or a news edit cutting between cameras, never gives the 20 standing moments a floor needs; without a floor "down" is unavailable, so a collapse there opens no incident | incident-gym-floor: 1 standing moment | high | open (the surroundings setup: a person marks the floor) |
| F63 | 12 Dec | Benchmark | The three incident files include news edits and a doorbell compilation. Treating each whole recording as one camera would merge unrelated events. | [13-window review](results/00-event-review.md) | high | Single shots isolated. Drafts await owner review. |
| F64 | 12 Dec | Replay | On the variable-rate doorbell recording, OpenCV seeking to 1.0 s returned 2.1 s. | Three seeks on each incident clip, [review](results/00-event-review.md) | high | FFmpeg timestamp-based previews. Checked the three down marks in the browser. Full-frame precision still unverified. |
| F65 | 12 Dec | Data | The OOPS archive URL in omnifall 0.2.0 returned HTTP 404 for HEAD and range GET. | [Data register](DATA.md), 818 mapped videos, none acquired | high | Open. Need a working authorised source. |
| F66 | 12 Dec | Transfer | COCO training range requests timed out during transfer. | [Data register](DATA.md), 118,287 train images | low | Recovered via retries. Multipart ETag and every file CRC passed. |
| F67 | 12 Dec | Benchmark | Sampling only one event per file omitted ten visible fall candidates from a compilation. | [Timeline pass](results/01-timelines.md), 13 events over 3 files | high | Separate single-shot drafts, all 11 doorbell episodes kept together in held-out. Confirmation pending. |
| F68 | 12 Dec | Frame labels | A clear lying posture can still have no reliable joint marks. The rack hides the gym subject at 8.40 s. Overlapping runners also make box edges uncertain. | [Eight development frames](results/02-frame-sample.md), 24 of 32 boxes partial | high | Open. Keep missing points unset and review partial boxes before scoring. |
| F69 | 12 Dec | Measuring | A scripted replay omitting every lying box still gets 29/32 overall with perfect precision. | [Box scores](results/03-box-scores.md), gym and court | high | Separate lying recall shows 0/3. Control only. Check again on model output. |
| F70 | 12 Dec | Tracking | Every box and labelled joint can be correct while two people exchange IDs. Sparse samples cannot measure jitter. | [Tracking controls](results/04-observations.md), 2 ID changes and 1 involving the event subject | high | Added separate identity and consecutive-frame checks. Reacquisition and longer continuous footage remain open. |
| F71 | 12 Dec | Tracking | A different ID after full occlusion can pass every adjacent visible pair check. | [Crossing review](results/05-occlusion.md), 40 returns over 369 frames | high | Added first-return scoring. Three scripted ID changes and three missing IDs detected in separate controls. Delayed recovery remains unmeasured. |
| F72 | 12 Dec | Environment | Reusing an earlier gym map after framing and people moved marked 5,152 person pixels as floor. | [Level 1 draft](results/06-categories.md), 23,860 conflicting pixels | high | Open. Need alignment, scene refresh and separate current person masks. |
| F73 | 12 Dec | Environment | OpenCV scalar comparison failed for a single-pixel mask. | test_single_pixel_and_invalid_palette | low | Fixed with inRange, tested for selected and excluded pixels. |
| F74 | 13 Dec | Environment | The colour measurement for a partly obscured cone overlaps the values seen when its highlighted patch is hidden. | [Visibility review](results/07-visibility.md), 36 frames | medium | No colour cutoff adopted. Need independent checks on visibility and physical obstruction. |
| F75 | 13 Dec | Environment | A small mark spanning 6 × 14 pixels escaped the area-only test. | [Batch review](results/08-changes.md), 6.25% of the region | medium | A solid core check caught this control. Other scales and thin items remain unverified. |
| F76 | 13 Dec | Environment | A small gym view shift retired all 13 regions. Translating the image restored agreement for 10, leaving 3 unresolved. | [Gym check](results/08-changes.md) | high | Open. Replaced the reference manually. Automatic realignment needs independent verification. |
| F77 | 13 Dec | Environment | Local shadow and glare both triggered a recheck. Pixel change alone cannot establish whether a physical object moved. | [Street controls](results/08-changes.md) | medium | Open. Treat the result as a request to inspect the region. |
