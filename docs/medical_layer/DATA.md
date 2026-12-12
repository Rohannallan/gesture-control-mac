# Data register

Every dataset in `datasets/medical_layer/` (outside git), with its source and terms. Nothing is downloaded before it is
listed here and the owner has said yes.

| Folder | What | Source | Terms | Use |
|---|---|---|---|---|
| `datasets/medical_layer/benchmark/incidents/` | 3 real incidents: `incident-gym-floor` (a man collapses on a gym floor, filmed from high), `incident-collapse-helpers` (a collapse, people come to help), `incident-doorbell` (doorbell camera) | Screen recordings of public online videos, 10 December 2026 | Public videos, no licence; prototype use only (owner accepted the risk) | Benchmark |
| `datasets/medical_layer/benchmark/normal/` | 10 normal scenes: crowds in Amsterdam, Italy, New York, Seoul in rain; a gym from high and a gym walkthrough; fixed CCTV in rain, London Bond Street, an overhead plaza; one unnamed clip of 10 December 13:13 | Same | Same | Benchmark (false alarms, crowds, tracking) |
| `datasets/medical_layer/own/2026-12-09-living-down-01/` | The owner's living room, Kreo and Mac cameras, with annotations | The owner's recording | The owner's; never leaves the owner's machines | Benchmark (home), floor geometry |
| `datasets/medical_layer/own/2026-12-09-test-01/` | A short Mac-camera test with annotations | The owner's recording | Same | Tooling checks |
| `datasets/medical_layer/train/crowdhuman/` | CrowdHuman: about 15,000 training and 4,370 validation pictures of crowds, full and visible boxes per person | huggingface.co/datasets/sshao0516/CrowdHuman | Non-commercial research | Person finder training (crowds, occlusion) |
| `datasets/medical_layer/train/falls-hiennguyen9874/` | Fall pictures with person boxes (6 parquet files, 2.7 GB) | huggingface.co/datasets/hiennguyen9874/fall-detection-dataset | **Not yet checked**: to be read before use | Lying and fallen people, after the terms are checked |
| `datasets/medical_layer/train/urfd/` | UR Fall: 70 staged clips (falls and daily activities), one camera, with labels | University of Rzeszów | Research use | Staged falls; never the benchmark |
| `datasets/medical_layer/public/MOT17/` | MOT17: 7 street sequences with tracked people | motchallenge.net | CC BY-NC-SA 3.0 | Public check for our tracker |

## Waiting for a yes

| Data | What | Size | Terms |
|---|---|---|---|
| COCO 2017 | About 250,000 labelled people with 17 body points | About 19 GB | Labels CC BY 4.0; photos under their Flickr licences |
| OmniFall OOPS-Fall | 818 real (not staged) falls, labelled in seconds: walking, falling, fallen, lying, getting up | 2.6 GB kept (about 45 GB streamed) | CC BY-NC-SA 4.0 |
