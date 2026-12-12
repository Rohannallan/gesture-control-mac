# Real-world plan: from one desk to many people, cameras and places

> Replaced on 12 December 2026 by `BUILD_PLAN.md` (the product on real footage first; 3D and wireframe
> rendering later). Kept for its history.

Agreed by the owner, 9 December 2026. Follows `docs/realworld/SCOPE.md`. Each phase ends
with numbers from recordings, not with code alone. Thresholds come from recordings (AGENTS.md).

## Where we are

Built for one seated person in front of a laptop camera:

- `perception.py`: MediaPipe with `num_poses=1` and `num_faces=1`. A second person is not measured.
- `assist.py`: one scene holds one `_incident`. Two people in trouble cannot be two incidents.
- Rules (`drop.py`, `posture.py`, `observations.py`): shoulders falling, chin to chest, leaning,
  seen from the front at desk height.
- Recordings keep one body's points per camera, never video, so a take cannot be re-read with a better model.
- The medical code lives inside `gesture_control/`, mixed with Ruby and the cursor.

What carries over: the six records, one incident per person, "unavailable" for missing data, the
lab and production running one engine, the escalation with check-in and acknowledgement, the
spoken-report path, the encrypted health profile and records, and the 165 scenarios as a list of
what to test.

**Recording:** hold the full 165-take re-record. Takes recorded now would be single-person and
landmarks-only. Desk-only, one-person takes may still be recorded; they stay valid for the desk.

## Phases

### P0. Ground rules and a home of its own
- A product section in AGENTS.md (the owner approves it): database, networking between edge, hub and
  apps, the new packages, and video recording with consent for the dataset.
- The medical layer and lab move to their own package (`emergency/`), with no import of Ruby or
  the cursor. Ruby and gesture control call it through one narrow interface.
- Done when: the existing medical tests pass from the new package and nothing in it imports Ruby.
- Done in two steps. Step 1 (9 December 2026): sixteen modules moved to `emergency/`
  (medical, assist, observations, drop, posture, activity, breathing, face_signs, hand_signs,
  lab_runner, scenarios, health_profile, medical_record, risk, rooms, continuity), with
  `emergency/dataset_recorder.py` new; `tests/test_product_boundary.py` checks nothing reaches Ruby
  or the cursor. Step 2, after the WhatsApp work in progress is committed: `sender` (alerts),
  `cards` and `places`, and Ruby's own messages split from the product's alerts. The one known link
  left, `gesture_control.recording` and `.replay` loading the cursor's modules, ends with P2's recording format.

### P1. Seeing everyone: a perception bench
- Compare on this Mac, on our own footage: MediaPipe (multi-pose), RTMO / RTMPose (Apache-2.0),
  YOLO-pose (AGPL, only if licensed). Measure people found, keypoint quality, frames per second,
  with 1, 3, 6 and 10 people, near and far, from desk height and from a high corner.
- Record the bench footage as video, with consent, so every later model can be tried on it.
- Done when: one model is chosen by numbers, written in `docs/experiments/`.

### P2. Tracks, not frames
- Every camera reports every person as a track with an ID that survives crossing and short
  hiding (a tracker with an appearance cue: BoT-SORT or Deep OC-SORT).
- Recording format v2: per camera, per track, raw points with timestamps and quality.
- Done when: ID switches and lost tracks are measured on our multi-person footage.
- First pass (9 December 2026, `docs/experiments/2026-12-09-tracks.md`): `emergency/people.py`,
  `reid.py`, `tracker.py`, `track_take.py` and the format `emergency-tracks/1`. On the first take,
  ID switches measured (Mac 3, Kreo 1, all two people passing within arm's length of the camera);
  lost tracks wait for a take marked up for it.

### P3. "Down" from any angle
- Per camera, a setup step that finds the floor and the camera's height and tilt (a person walks
  across; the system fits the floor).
- Zones: the system proposes beds, sofas, mats, desks; a person confirms or draws them.
- Tier-1 rules from body points in floor terms: height above the floor against the person's own
  standing height, lying versus upright, speed of going down, time down, outside a rest zone or not.
- Done when: on held-out rooms and people, tier-1 "down" is caught 9 in 10, with false alarms
  counted per camera-hour, including gym-like look-alikes.
- First pass (9 December 2026, `docs/experiments/2026-12-09-down.md`): `emergency/floor.py`,
  `zones.py`, `down.py`. Checked on geometry from a desk and a high corner; on the first take, no
  false "down" (sofa sitting reads low). Catching a real person down waits for a take with one.

### P4. Many incidents at once
- The incident engine holds one incident per person, each with its own check-in and timers.
- Cameras add evidence to one person; one event seen twice is one incident.
- Order when several are open: no answer > down > called for help > other.
- Done when: multi-person takes (two down at once, one down and one helping, one down among many
  moving) give the right incidents, every time.
- First pass (9 December 2026, `docs/experiments/2026-12-09-incidents.md`): `emergency/incidents.py`.
  The three scenes pass from bodies on a floor; real takes of them are next.

### P5. The alert manager and responders
- Site roles (who is on duty where), the ladder of SCOPE §6, acknowledgement and escalation if
  nobody accepts, the 112/108 script, and the skeleton replay for the responder.
- Channels: phone call, WhatsApp, SMS, a responder app later. "Sent", "delivered", "acknowledged"
  kept apart. Lab incidents never leave the machine (as now).
- Done when: every ladder path is tested, including a responder who never answers and a channel
  that fails.
- First pass (10 December 2026, `docs/experiments/2026-12-10-alerts.md`): `emergency/site.py`,
  `alerts.py`, `skeleton_replay.py`; every ladder path tested with a lab channel. Real channels
  come with P0 step 2.

### P6. Listening in a crowd
- Calls for help in English, Hindi, Telugu from anyone, any distance a site's microphones reach;
  the check-in and its answer tied to the right person.
- Sound cues (scream, impact) raise attention only.
- Done when: help words are measured in noisy places (gym music, classroom, street) with
  synthetic voices mixed into real background noise, then a few real takes.
- First pass (10 December 2026, `docs/experiments/2026-12-10-help-words.md`): `emergency/help_words.py`
  and `incidents.heard`; on synthetic voices in a synthetic crowd, help caught down to 10 dB in all
  three languages, no ordinary sentence misread. Real noise and real voices are next.

### P7. The lab, rebuilt for the real world
- Sources: our recordings per place type; public fall and action datasets converted to body points
  (e.g. OmniFall, UP-Fall, CAUCAFall, NTU RGB+D health classes); synthetic people for angles and
  bodies we cannot record.
- Reports split by place, camera angle, number of people, age group and mobility aid, with the
  measures of SCOPE §2, always on people and places held out.
- The 165 scenarios are rewritten per place type, with multi-person and concurrent versions.
- Four kinds of video (owner, 10 December 2026), each scored on its own, never mixed:
  1. Busy places, many people walking: every person found as a person and followed with one
     number. Identity (face, voice, body) comes after, on top of that. Public crowd videos and
     tracking benchmarks with every person marked (MOT17/MOT20 style); measured: people found,
     number swaps, frame rate with many in view.
  2. Falls and other incidents, already public (URFD, CAUCAFall, Le2i, OmniFall in-the-wild,
     internet CCTV): is each incident recognised, and how many false ones per camera-hour.
  3. Blender scenes: any camera height and angle, crowds, hiding, body types, several people
     down; motion-capture movement; labels exact from the scene. Reported apart from real video.
  4. The owner's own recordings of incidents, real takes: the held-out test closest to the product.
  Public videos are used as they are published, on the owner's machines, to measure; a licence is
  checked before anything is trained on or shipped.
- First pass (10 December 2026, `docs/experiments/2026-12-10-public-falls.md`): URFD through
  `emergency/public_falls.py`. A body found on the ground reads lying 92% of the time; half the
  on-ground frames have no body found. 13 of 30 falls caught. Next: a finder that sees lying people.

### P7b. Tracking fixes, then the console (owner, 10 December 2026)
- Fix plan, in order: 0 a true score (MOT17/MOT20 marked identities; a marking tool for the owner's
  clips); 1 tracking keeps each person's number; 2 speed (body points a few times a second); 3 the
  surroundings setup (mirrors, screens, posters, equipment, zones; confirmed by a person); 4 body points
  on hard bodies; 5 floor and down; 6 listening. Pass, on fixed cameras: 95% of people found, at most
  1.3 numbers per person, IDF1 75 or more, live with 30 people in view. Judged on new footage.
- Then the web console (SCOPE §11), then the HUD.
- Status, 12 December 2026. Checks on public clips: A (MOT17 IDF1, steady measure) 67.5% on all seven
  clips, 71.3% on the three fixed-camera ones (tuned on them); B (URFD, colour half, after F57/F58) not
  met: rooms now use RTMO-s COCO, 13 of 30 falls caught as before; C about 10 frames a second, borderline.
  The owner chose to go on to the console and HUD and to re-judge A and B on his own fixed-camera
  footage and the Blender batch.
- Console, first version (12 December 2026): `python -m emergency.console TAKE...`, on 127.0.0.1:8765.
  Replays takes through monitor_view.play (the same decisions as the monitor video, checked frame for
  frame) over the take's video: floor, zones, people with detail by crowd size (full labels up to 5, a
  number up to 15, markers and a density layer beyond), a card on click (face crop, UNKNOWN, measured
  facts, head height over 20 s), incident cards, the timeline and ladder, auto-zoom to the person, and
  a skeleton-only mode. Live cameras come next.

### P8. Pilots
- Two or three real places the owner chooses, with consent, the confirming human named, and the
  system running for weeks. Every alert is reviewed; every false alarm becomes a lab case.
- Done when: the §2 targets hold in each pilot place, or the gap is known and written.

### P9. Scale and tier 2
- Edge devices (e.g. Hailo or Jetson) and IP cameras; a site hub; device health.
- Tier-2 signs (unsteadiness, long stillness, crowd density, a group around someone).

## Order and what can run together

P0 first. P1 and the P5 design can start together. P2 needs P1's model. P3 and P4 need P2. P6 is
independent once P0 is done. P7 grows from P1 onwards. P8 needs P3 to P5. P9 last.
