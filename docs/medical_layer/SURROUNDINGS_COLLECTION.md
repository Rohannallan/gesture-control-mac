# Recording surroundings · First collection

14 December 2026 · F2 · [Foundation checks](FOUNDATION_CHECKS.md)

**The most useful first recording is a short sequence in one familiar room.** An existing clip is welcome. A chair, a person walking past it and a visible patch of floor are enough. No fall or emergency is needed.

## A simple first take

Use the MacBook and webcam together if available. Aim both at the same area from different angles. Leave them fixed during the take. A single view is useful too. The timings are suggestions.

| Time | Activity | What we can check |
|---|---|---|
| 0–10 seconds | Start with the room clear. Show a brief hand wave in both views if possible. | Original layout and a shared timing cue |
| 10–25 seconds | Walk between the camera and chair. Leave the chair where it is. | Temporary obstruction and return |
| 25–40 seconds | Move the chair sideways and step away. | The new position and the floor it uncovered |
| 40–55 seconds | Walk past again and leave the view. | Whether the map preserves the change |
| 55–65 seconds | Repeat the timing cue, then keep the room still. | Clock drift and stability |

An empty-room recording is useful on its own. If you have more footage, the next most valuable examples are a quiet scene with changing light, a reflective floor, a crowded passage, or a **separate** take where one camera is repositioned while another stays fixed.

## Where to put the files

1. Keep original MOV or MP4 files, one per camera. Keep timing logs beside them if available. Avoid edits, stitched angles or messaging-app compression.
2. Put them in the [local inbox](../../datasets/medical_layer/surroundings/inbox/). A folder per take helps. Example filenames are `room-a/take-01/mac.mov` and `room-a/take-01/webcam.mp4`.
3. Tell me which files cover the same room and take, what changed, and whether the space was empty and authorised or everyone present consented. If camera heights or people counts are known, include them. Leave estimates out. No names, address or personal details needed.

Use only footage you are authorised to provide. Everyone recorded for the dataset must consent. Avoid identifiable bystanders, patient information, documents, private screens and mirrors showing other rooms. Public internet footage needs a separate rights and source check. Keep owner footage local. Nothing needs to be uploaded.

**The rest is handled locally.** The first pass records source times, camera IDs and candidate review frames. We then mark what was visible before, during and after changes. We leave hidden surfaces unknown. We do not declare a whole recording incident-free or training-ready on import.

## Operator notes

Run from the repository root. Create a fresh plan for each batch. Preparation lists new filenames without decoding footage.

```sh
P=.venv/bin/python
D=datasets/medical_layer/surroundings
"$P" -B -m medical_layer.dataset.surroundings "$D/plan-01.json" --prepare
```

Complete the local plan from the recording notes before scanning. Use a stable site alias across rooms and visits, one globally unique take ID per recording session, and different camera IDs for its simultaneous views. For each entry give place, lighting, view and scenario. Set permission to `empty_authorized_site` or `everyone_consented` only when verified. Keep the optional numeric fields null when unknown.

Reserve the whole site as `training`, `development` or `held_out` before annotation. The existing paired home take reserves the site alias `home-a` for development. Reuse that alias for additional footage from this home. Use the same alias for the same site. Check past benchmark groups and original sources for different edits of the same footage. Choose a different location for independent evaluation.

A compatible optional `frame_times` file is a sibling JSONL file with one row per video frame, consecutive zero-based `frame` and strictly increasing integer `timestamp_ns`. Leave it null if unavailable. Matching filenames or similar start times do not establish synchronisation.

```sh
"$P" -B -m medical_layer.dataset.surroundings "$D/plan-01.json"
```

The local catalogue under `surroundings/catalog/` keeps each completed batch in its own JSON file. Preserve earlier batches to enforce site and duplicate checks. Do not replace originals in place. The scanner uses the first video stream, validates the decoded count where available and keeps first, middle and last frame references. The midpoint follows recorded time when available. Review action boundaries separately because three samples can miss short movements. Files with invalid timing, missing declared logs or inconsistent frame sizes require review before intake.
