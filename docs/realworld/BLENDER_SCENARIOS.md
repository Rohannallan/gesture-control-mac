# Blender scenarios: what to build (P7 track 3)

Owner, 10 December 2026: Blender scenes are for what real recordings cannot give in volume: the same
incident seen from many camera positions, with exact labels. This file says exactly what is needed,
why, and in what form.

The scenes are built by scripts, not by hand (owner, 10 December 2026): another Claude session or
Codex writes Blender Python that assembles rooms, people, motion and cameras, renders, and writes the
labels. §11 is the brief for that session. Start with batch 1 (§8) and nothing else.

## 1. Why we need them

Measured on 10 December 2026 (docs/experiments/2026-12-10-mot17-tracker.md, PLAN P7b step 3):

| Gap | Number today | What Blender fixes |
|---|---|---|
| A person lying on the floor is not boxed | 31% missed on URFD (one camera angle) | lying people seen from every height and angle, exact boxes |
| Lying with feet toward a high camera reads as sitting (down.py, known limit) | not measured beyond 3 m | the same lying pose from many directions, with the true posture known |
| Small and far people missed | misses under 60 px tall | people at 2 to 25 m |
| Number swaps where people cross (F47) | most identity switches | crossings with known identities |
| Thresholds per camera position | tuned on 1 to 2 positions | each threshold read per height and tilt |

Real video stays the judge. Blender results are reported apart from real ones and never averaged with
them. A Blender-trained change is kept only if it improves the real held-out tests (URFD, MOT17, the
owner's own takes).

## 2. What every scene must export

One folder a scene: `datasets/blender/<scene id>_v<nn>/`, for example `BH01_v03/` (version 3 of
BH01). A list of every scene rendered, with its seed and settings, goes in `datasets/blender/scenes.json`,
so any scene can be made again exactly.

| File | Contents |
|---|---|
| `cam_<id>.mp4` | one video for each camera (`cam_C1.mp4` to `cam_C6.mp4`): 1280x720, 15 fps, H.264, 10 to 40 s. 15 fps halves the rendering, and the product reads 8 to 10 frames a second. |
| `cameras.json` | for each camera: position (m), height above the floor (m), tilt down (degrees), turn (degrees), field of view (degrees), lens (normal or fisheye), resolution |
| `floor.json` | the floor plane (point and normal, metres) and the floor's outline |
| `zones.json` | each place for lying or sitting (bed, sofa, yoga mat, bench, hospital bed, wheelchair): its kind and its 3D corners |
| `people.json` | one row for each person: id, age group (child, adult, older), height (m), build (slim, medium, heavy), clothing (§5), skin tone (Monk 1 to 10) |
| `labels/cam_<id>.jsonl` | one line a frame a camera, as below |
| `events.json` | for each incident: person id, kind, the frame it starts (onset), the frame the person is on the floor, the frame they get up (or none) |

One frame line (`labels/cam_<id>.jsonl`):

```json
{"frame": 120, "t": 4.0, "people": [
  {"id": 2,
   "box": [x1, y1, x2, y2],
   "visible_box": [x1, y1, x2, y2],
   "visible": 0.62,
   "points": [[x, y, v], ...],
   "points_3d": [[x, y, z], ...],
   "posture": "lying",
   "head_above_floor_m": 0.18,
   "in_zone": null}]}
```

- `box` is the whole body even where it is hidden. `visible_box` covers only what the camera sees.
  `visible` is the visible share of the body's pixels (0 to 1). We train and score on both, as in
  CrowdHuman.
- `points`: the 17 COCO body points, in the product's order (`emergency/people.py` KEYPOINTS: nose,
  eyes, ears, shoulders, elbows, wrists, hips, knees, ankles). `v` = 2 seen, 1 hidden behind
  something, 0 off the picture. Taken from the rig's joints, so they are exact.
- `posture`: standing, walking, sitting, kneeling, crouching, bending, lying, falling (the moving
  part of a fall). Set from the animation, never guessed from the picture.
- `in_zone`: the zone id when the person lies or sits on a bed, sofa, mat or bench. This is what
  tells a nap from a person down.
- A person entirely out of a camera's view is left out of that camera's line, never written with
  made-up numbers.
- Units and directions: picture coordinates in pixels, (0, 0) at the top left, x to the right, y
  down. 3D in metres, z up, the floor at z = 0. `frame` counts from 0; `t` = frame / 15.
- `head_above_floor_m`: the nose's height above the floor, or the eyes' if the nose is inside the
  body's mesh. Ground truth for down.py's height.
- Each person keeps one `id` for the whole scene and in every camera. That is what scores tracking.

Everything comes from the scene, never from looking at the picture: points from projecting the rig's
joints through each camera; visibility from raycasts (a joint is seen if a ray from the camera reaches
it before any other mesh); `visible` from rendering each person's mask; posture from the animation's
timeline (§4).

## 3. The camera positions: the same scene, every view

Each indoor scene is rendered from all six of these at once. Then one incident gives six views with
the same labels, and nothing else changes between them.

| Id | Where | Height | Tilt down | Like |
|---|---|---|---|---|
| C1 | on a desk or shelf | 1.0 m | 0 to 10° | a laptop or phone |
| C2 | on a cupboard | 1.8 m | 20° | the owner's USB webcam on a shelf |
| C3 | room corner, high | 2.4 m | 35° | a home security camera |
| C4 | ceiling, room middle | 2.7 m | 90° (straight down), fisheye | a ceiling dome |
| C5 | wall mount, CCTV | 3.0 m | 30° | a shop or ward camera |
| C6 | doorway, low | 1.4 m | 5° | someone looking in |

Street, station and plaza scenes use their own set: 3 m, 6 m and 10 m high, tilted 20°, 35° and 50°,
plus a 4 m camera with a long lens for far people.

For each indoor room, also turn C3 to all four corners on one third of the scenes. The difficult case
in down.py is lying with the feet toward the camera, and the corner decides which way the feet point.

## 4. The scenarios

Each id is one scene. "× n" means n versions with different people, places in the room and timing.
Every emergency scene has look-alike scenes that must NOT be reported (§4.7). Those count as much as
the emergencies, because false alarms are what stop people using the product.

### 4.1 Home (living room, bedroom, kitchen, bathroom doorway)

| Id | Scenario | People | Timeline | × n |
|---|---|---|---|---|
| BH01 | Faint while standing: knees give, body folds down, lies still | 1 | 5 s standing, 1.5 s going down, 20 s still on the floor | 10 |
| BH02 | Trip forward over a rug, onto the hands, then lies face down | 1 | walk 4 s, fall 1 s, lie 20 s | 10 |
| BH03 | Backward fall from a chair: tips over, lies on the back | 1 | sit 5 s, fall 1 s, lie 20 s | 6 |
| BH04 | Slides off a bed to the floor at night, half under the bed | 1 | lie on bed 5 s, slide 3 s, lie 20 s | 6 |
| BH05 | Falls, then gets up after 8 s (must close, not alert) | 1 | walk, fall, lie 8 s, get up over 4 s | 8 |
| BH06 | Falls, tries to get up twice, fails, stays down | 1 | fall, 2 tries over 15 s, lie 15 s | 6 |
| BH07 | Lies on the floor with the feet toward the camera, 1 to 6 m away | 1 | lie 20 s, at 1, 2, 3, 4, 5, 6 m | 6 distances |
| BH08 | Older person down, another person comes in and kneels beside them | 2 | fall, lie 10 s, helper walks in, kneels 15 s | 6 |
| BH09 | Two people, one falls behind the sofa (half hidden) | 2 | both standing, one falls behind the sofa, other walks on | 6 |
| BH10 | Kitchen: falls between counter and table (narrow gap, legs hidden) | 1 | stand 5 s, fall, lie 20 s | 4 |
| BH11 | Shaking on the floor, arms and legs jerking (seizure-like movement) | 1 | fall, 60 s of rhythmic jerking, then still | 4 |

### 4.2 Gym

| Id | Scenario | People | × n |
|---|---|---|---|
| BG01 | Collapse on a treadmill: slides off the back onto the floor | 1 to 4 | 6 |
| BG02 | Faint between machines, others keep training around | 4 to 10 | 6 |
| BG03 | Bench press, bar on the chest, does not move | 1 to 4 | 4 |
| BG04 | Falls from a pull-up bar | 1 to 4 | 4 |

### 4.3 Hospital ward

| Id | Scenario | People | × n |
|---|---|---|---|
| BW01 | Patient gets out of bed, falls beside the bed | 1 patient, 0 to 2 staff | 8 |
| BW02 | Patient slides out of a chair to the floor | 1 to 3 | 6 |
| BW03 | Patient on the floor, partly under the bed rail | 1 | 4 |

### 4.4 Classroom and office

| Id | Scenario | People | × n |
|---|---|---|---|
| BC01 | Student faints from a chair, lies between the desks (only head and shoulders seen) | 15 to 30 | 6 |
| BC02 | Office worker slumps forward on the desk, then slides to the floor | 5 to 12 | 6 |
| BC03 | Person falls on the stairs | 3 to 8 | 4 |

### 4.5 Street, station, plaza (crowds)

| Id | Scenario | People | × n |
|---|---|---|---|
| BS01 | Person collapses on a pavement; walkers pass, some stop | 20 to 60 | 8 |
| BS02 | Station platform: person falls, crowd gathers in a ring and hides them | 30 to 80 | 6 |
| BS03 | People crossing in groups, identities known (for tracking only, no incident) | 20 to 100 | 10 |
| BS04 | Small, far people: 15 to 25 m from the camera | 20 to 60 | 6 |
| BS05 | Two people down at once in different places | 30 to 60 | 4 |

### 4.6 Crossings, for tracking (any place)

| Id | Scenario | × n |
|---|---|---|
| BX01 | Two people of similar build and clothing walk toward each other and cross | 10 |
| BX02 | Same, but one stops behind the other for 2 s | 6 |
| BX03 | A group of 4 walks together, then splits | 6 |

### 4.7 Look-alikes: must NOT be reported (as important as the emergencies)

| Id | Scenario | Why it is hard | × n |
|---|---|---|---|
| BN01 | Lies down on a bed or sofa to rest | lying, but in a rest zone | 8 |
| BN02 | Yoga or stretching on a mat, including lying flat | lying on the floor, on purpose | 8 |
| BN03 | Sits on the floor (cross-legged, as many Indian homes do), eats or works | low, not down | 8 |
| BN04 | Child plays on the floor, rolls, lies, gets up | lying and fast movement | 6 |
| BN05 | Picks something up, ties a shoelace, looks under the bed | bends low, quickly up | 8 |
| BN06 | Push-ups, sit-ups, planks, floor exercises in the gym | lying on the floor in a gym | 8 |
| BN07 | Sweeping or mopping the floor while squatting or kneeling | low for minutes | 6 |
| BN08 | Prayer: kneeling and bowing to the floor (namaz, pranam) | head to the floor, on purpose | 6 |
| BN09 | Sleeping on a mattress on the floor | lying on the floor, rest zone on the floor | 6 |
| BN10 | Sitting on a low stool or step | low posture | 4 |

## 5. Who is in the scenes

Every scenario draws people from this mix, written into `people.json`, so results can be reported per
group (AGENTS.md: every threshold per group of people).

- Age: children (6 to 12) 15%, adults 55%, older adults (65+) 30%. Older people bend, walk and fall
  differently, and they are the main users.
- Build and height: slim, medium, heavy; 1.2 to 1.9 m.
- Skin tone: spread across Monk 1 to 10, at least a third from 6 to 10. Pose models are known to be
  weaker on darker skin in poor light, and this must be measured, not assumed.
- Clothing: Indian dress is required, not optional. Saree (the drape hides the legs), salwar kameez
  with dupatta, dhoti, lungi, kurta pyjama, burqa and abaya (the body shape is hidden), school
  uniforms, hospital gowns, gym clothes, western casual, winter shawls and blankets. Loose cloth hides
  the knees and hips, which is where lying and sitting differ.
- Aids: walking stick, walker, wheelchair (a wheelchair user is seated, never "down").

## 6. Light and picture

Each scene is rendered under at least two of these: daylight through a window, evening room light,
one dim lamp, night infrared (grayscale with IR glow, as security cameras switch to), strong
backlight from a window. Add camera noise, motion blur and video compression on half of the renders.
Clean renders teach the model a world without noise, and real cameras are noisy.

## 7. Where the movement comes from

The falls must move like real falls. A hand-animated fall that looks wrong teaches the wrong thing.

| Source | Has falls? | Licence | Use |
|---|---|---|---|
| CMU Graphics Lab Motion Capture | a few (fall, stumble) | free for any use | walking, sitting, everyday moves |
| Mixamo (Adobe) | several falls, deaths, knockdowns | free with an account; terms say not for training models that are redistributed. Check before training. | rigged characters, fall clips |
| AMASS / BMLmovi | everyday moves, few falls | non-commercial research | everyday moves |
| Our own: the owner's falls recorded on a mat and turned into motion with a video-to-motion tool (Rokoko Video, Move AI, or open-source WHAM / GVHMR) | yes, our own | ours | the realistic falls, especially older-adult style |

Characters: MakeHuman or MPFB2 (CC0 characters, any body and age) or Mixamo characters. Rooms: Blender
assets or free CC0 rooms (Poly Haven, BlenderKit free).

## 8. How many, and in what order

Batch 1 is the smallest set that answers the two open questions from P7b: lying people from other
angles, and feet toward the camera.

| Batch | Scenes | Cameras | Clips | Purpose |
|---|---|---|---|---|
| 1 | BH01, BH02, BH05, BH07, BN01, BN02, BN03, BN05 (×4 each): 32 scenes | C1 to C6 | 192 | lying people at every angle, and their look-alikes |
| 2 | the rest of §4.1, §4.3, §4.7: 126 more scenes (158 with batch 1) | C1 to C6 | 756 more | homes and wards, the medical core |
| 3 | §4.2, §4.4 (36 scenes, C1 to C6) and §4.5, §4.6 (56 scenes, 4 cameras) | own sets | about 440 | crowds, tracking, small people |

In all: about 250 scenes and 1,400 videos of 10 to 40 s. One scene is one acted moment; each camera
that films it makes one video.

Where to render (Apple M5, 16 GB):

| Stage | Where | Why |
|---|---|---|
| Writing scripts, test renders, checking labels | the Mac | free, quick to change |
| Batch 1 (192 videos) | the Mac, overnight, Eevee | about 3 to 5 hours at 15 fps |
| Batches 2 and 3 | a rented GPU (RTX 4090, about $0.90 an hour), deleted when done | about 10 to 20 hours, $9 to $18; big crowds need more memory than 16 GB |

Eevee (fast) is the default. Cycles looks more real but is 10 to 50 times slower; use it only if
batch 1 shows Eevee's look hurts the scores.

## 9. How the results are used and judged

1. **Score first, train later.** Batch 1 is first a test: today's finder and down.py are scored per
   camera position (C1 to C6). That shows which angles fail, by how much, before anything is trained.
2. **Then train** the finder and the lying rule on part of the scenes, and keep whole scenes, rooms
   and characters held out (never the same scene in training and testing).
3. **Kept only if real video improves.** The trained model must raise the real held-out tests (URFD,
   the owner's own takes) and not lower MOT17 or standing people. If it only improves Blender scores,
   it is rejected and written down in `docs/experiments/`.
4. Results per camera position, place, age group, clothing and light, never one blended number.

## 10. Still to decide

- Mixamo's terms for training, before any Mixamo fall is used to train. Until then, Mixamo motion
  may be used for batch 1, which is a test set and is not trained on.
- Whether the owner records his own falls on a mat for §7's last row: the most realistic movement we
  can get.

## 11. Brief for the session that writes the scripts

Read this file first, then `emergency/people.py` (KEYPOINTS, the order of the 17 points) and
`emergency/down.py` (what "lying" and head height mean to the product). Then:

1. **Install.** Blender 4.2 LTS or newer from blender.org into /Applications. Run it headless:
   `/Applications/Blender.app/Contents/MacOS/Blender -b -P script.py -- args`.
2. **Where to write.** Scripts in `experiments/blender/`. Renders and labels in `datasets/blender/`
   (git-ignored: renders never go to GitHub). Downloaded characters, motions and rooms in
   `models/blender/` (add to .gitignore). Touch nothing else: not `emergency/`, not
   `gesture_control/`, not the Ruby files.
3. **Parts.** One script builds one scene from a scenario id, a version number and a seed:
   room, people (§5), motion (§7), zones, light (§6), the six cameras (§3). Same inputs, same scene.
4. **Labels.** One export script writes §2's files for a built scene. Labels come from the scene,
   never from a model looking at the picture.
5. **Check before batch 1.** For 3 scenes, draw the labels (boxes, 17 points, posture word) on the
   rendered frames, and show them to the owner. Points must sit on the joints in every camera,
   including C4 (fisheye). A label 10 px off on a lying person makes the test worthless.
6. **Batch 1 only** (§8): 32 scenes, 192 videos. Render on the Mac overnight. Then stop and report:
   how many scenes, how long they took, any scenario that could not be built and why.
7. **Licences.** Write each downloaded part's source and licence into `datasets/blender/SOURCES.md`.
8. **Commits.** Scripts only, never renders. Stage files by name; do not commit files from other
   sessions. End messages with the Co-Authored-By line the session is given.

The product session (this one) then scores today's finder and down.py on batch 1, per camera
position (§9).
