# Data register

Every dataset in `datasets/medical_layer/` (outside git), with its source and terms. Nothing is downloaded before it is
listed here and the owner has said yes.

| Folder | What | Source | Terms | Use |
|---|---|---|---|---|
| `datasets/medical_layer/benchmark/incidents/` | 3 real incidents: `incident-gym-floor` (a man collapses on a gym floor, filmed from high), `incident-collapse-helpers` (a collapse, people come to help), `incident-doorbell` (doorbell camera) | Screen recordings of public online videos, 10 December 2026 | Public videos, no licence; prototype use only (owner accepted the risk) | Benchmark |
| `datasets/medical_layer/benchmark/normal/` | 10 normal scenes: crowds in Amsterdam, Italy, New York, Seoul in rain; a gym from high and a gym walkthrough; fixed CCTV in rain, London Bond Street, an overhead plaza; one unnamed clip of 10 December 13:13 | Same | Same | Benchmark (false alarms, crowds, tracking) |
| `datasets/medical_layer/own/2026-12-09-living-down-01/` | The owner's living room, Kreo and Mac cameras with timing logs. Local annotations.jsonl is empty. No verified floor survey | The owner's recording | The owner's; never leaves the owner's machines | Benchmark (home), floor geometry |
| `datasets/medical_layer/own/2026-12-09-test-01/` | A short Mac-camera test. Local annotations.jsonl is empty | The owner's recording | Same | Tooling checks |
| `datasets/medical_layer/train/crowdhuman/` | CrowdHuman: about 15,000 training and 4,370 validation pictures of crowds, full and visible boxes per person | huggingface.co/datasets/sshao0516/CrowdHuman | Non-commercial research | Person finder training (crowds, occlusion) |
| `datasets/medical_layer/train/falls-hiennguyen9874/` | Fall pictures with person boxes (6 parquet files, 2.7 GB) | huggingface.co/datasets/hiennguyen9874/fall-detection-dataset | No licence identified on the dataset card (12 Dec 2026). Quarantined pending source rights and overlap checks (F58) | Lying and fallen people, after the terms are checked |
| `datasets/medical_layer/train/urfd/` | UR Fall: 70 staged clips (falls and daily activities), one camera, with labels | University of Rzeszów | Research use | Staged falls; never the benchmark |
| `datasets/medical_layer/public/MOT17/` | MOT17: 7 street sequences with tracked people | motchallenge.net | CC BY-NC-SA 3.0 | Public check for our tracker |

## Approved on 12 December 2026

| Folder under `datasets/medical_layer/train/` | Source | Terms and use |
|---|---|---|
| `coco/` | [COCO 2017](https://cocodataset.org/#download), train2017, val2017, annotations_trainval2017 from the images.cocodataset.org S3 bucket | [Annotations CC BY 4.0](https://cocodataset.org/#termsofuse). Flickr terms and licences vary by photo. Preserve the licence IDs and attribution. Research only pending per-photo review. |
| `oops-fall/` | [OmniFall OF-ItW](https://huggingface.co/datasets/simplexsigil2/omnifall), mapping and timed labels, [OOPS original video archive](https://oops.cs.columbia.edu/data/) | OOPS is CC BY-NC-SA 4.0, third-party footage for non-commercial research or education only. OmniFall metadata says CC BY-NC 4.0, prose says CC BY-NC-SA 4.0. Keep local for non-commercial research only, no redistribution or commercial training pending clarification. Credit both projects. |

Reviewed the OOPS path in [omnifall 0.2.0](https://pypi.org/project/omnifall/0.2.0/) before transfer.
The wheel SHA-256 was `d3033a7fc7df6ad7f6380474b2b63fa11dc18ba9de1c11ace9452391924d75ee`.
Only the mapping and labels from simplexsigil2/omnifall and the nested archive on oops.cs.columbia.edu are expected.
The directory name does not grant training permission. Reserve evaluation sources before sampling training frames.

### Transfer checks, 12 December

- COCO. The annotations ZIP matched the publisher's ETag and all six files passed CRC during extraction.
  The keypoint JSONs list 118,287 train and 5,000 validation images. Of 262,465 train and 11,004 validation
  person annotations, 149,813 and 6,352 respectively have at least one labelled point.
  **Complete.** The three ZIPs totalled 20,405,354,669 bytes. Ranged HTTPS transfers recovered
  after timeouts. Both multipart ETags matched (train `62ff7d7fbcc7e0c0604cbb0f9047ce77-2306`,
  val `d366be60d3dc737327160d62453e3973-98`). All entries passed CRC during allowlisted extraction.
  All 123,287 filenames matched their split's keypoint JSON. A fixed sample of 100 per split
  (seed 1212, sorted filenames) decoded at the annotated dimensions, 200/200. Only extracted
  data remains in the dataset folder.
- OmniFall. Fetched only the mapping, class list, OOPS labels and CS split CSVs at
  [revision 83572a3](https://huggingface.co/datasets/simplexsigil2/omnifall/tree/83572a37b9e3081df8c06a56874b1d1f2a19386c).
  All 4,022 rows map to the same 818 unique paths as the mapping. The CS lists contain repeated paths.
  Deduplicating within split gives 165 train, 81 validation and 572 test, with zero overlap.
  Preserve the upstream test split. Video coverage is **0/818**. Columbia's archive returned HTTP 404 for
  HEAD and a range GET. No alternate host used. The wheel was inspected as text and never installed or run.
- The [existing fall image collection](https://huggingface.co/datasets/hiennguyen9874/fall-detection-dataset)
  exposes 46,273 rows and no licence field in its card or API. Keep it out of training and evaluation.

### Candidate only

[UCF-Crime](https://www.crcv.ucf.edu/projects/real-world/) reports 1,900 videos over 128 hours.
Its linked Dropbox endpoint returned a content length of 102,967,273,958 bytes for
`Anomaly-Detection-Dataset.zip` (about 103 GB). Research candidate only. Confirm terms and obtain
the owner's approval before acquiring footage. No UCF archive downloaded.

### Photos cleared for weights that ship, 18 December

COCO photos carry their own Flickr licence. Of the 64,115 training photos with people, 10,322 are under Creative Commons
Attribution and 382 have no known copyright restrictions: 10,704 in all. Only these train weights meant to ship
(`CLEARED_LICENCES` in `medical_layer/vision/coco_people.py`). Share-alike (5,809) and no-derivatives (3,233) photos stay out
until someone qualified has read those terms. The other 44,369 forbid commercial use. Attribution must be kept for every photo used.
A photo licence does not cover the privacy of the people in it. val2017 is used only to measure, never to train.

### Rendered people, 18 December

`datasets/medical_layer/train/cutouts-01/` holds 3,840 pictures of a person alone on a clear background, 120 from each of the 32
Blender scenes (`medical_layer/vision/blender/render_people.py`, seed 18). Bodies are MakeHuman (CC0). Motion is from the CMU
motion capture database, free for all use under its published terms. Both are recorded in `datasets/blender/SOURCES.md`.
Version 4 of every scene, 960 pictures, is held out and never trained on. They are placed into 4,651 cleared COCO photos that
show a room, a street or a vehicle and have nobody labelled in them.

### Real posture sources, 19 December

The owner decided on 19 December to train on real photos and footage only: no rotation, cutouts, rendered people, zooms or crops.
- `train/openimages/labels/`: [Open Images V7](https://storage.googleapis.com/openimages/web/index.html) posture and photo-source files and the
  [MIAP extension](https://storage.googleapis.com/openimages/web/extended.html). Annotations CC BY 4.0, photos listed as CC BY 2.0 without warranty. Labels only.
- `train/gmdcsa24/`: [GMDCSA24 v2.1](https://zenodo.org/records/13354453), archive MD5 `3d36f2c5c1a666b99639e4e9fd843efb` matches the publisher.
  Zenodo says CC BY 4.0, the licence file inside says MIT. Both allow commercial use with credit. 4 people: split by person.

## Local surroundings intake · 14 December 2026

`datasets/medical_layer/surroundings/inbox/` is the local arrival folder for authorised
original MOV and MP4 files. Keep original recordings and review catalogues on the owner's
machines. No content is approved for cloud transfer or training by being listed here.
The first catalogue entry references the existing paired home take in place under the
development alias `home-a`. Its consent and retention terms above still apply.
The [collection guide](SURROUNDINGS_COLLECTION.md) describes permission and review.
Public sources require their own register entries and approval before acquisition.
