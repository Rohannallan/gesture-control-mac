# Build plan: the product, built by us, on real footage

Owner, 12 December 2026. The plan for the medical layer, a vertical of its own in the Gesture-control
repository. `SCOPE.md` says what the product is; where the two differ, this plan wins. The rules for
building it are in `medical_layer/AGENTS.md`.

**Status, 15 December 2026.** Phase 0 (foundations) is in progress. The notes in `results/` are
measurements from that phase. Phases 1 and later are the plan, and they are not built. This package
does not yet recognise a fall or send an alert. The desk watcher that runs with Ruby is a separate
part, described in the [user guide](../GUIDE.md#the-desk-watcher).

**Why a rebuild.** The product as of 12 December 2026 is not usable on real footage: people are missed
(especially lying down), boxes and points flicker, identities swap, surroundings are not understood,
and incidents are not raised. It was built on small ready-made models and never measured on real clips
before more was built on top. This plan builds the product again, our own way, and measures every
piece before the next one starts.

## The vision

The product watches any place through its cameras and understands it as layers: the place, the people,
what they are doing, and what is going wrong. When someone goes down or is hurt, it knows at once, shows
exactly what happened, and alerts the right people with evidence, over several channels, while everyone
around is busy helping. The data is the power: every measurement and every incident is kept with its
source and makes the system better.

## Decisions this plan rests on (owner, 12 December 2026)

- **Built by us, by default.** Our code, our models, our weights. An open model is used only where we need one, under the
  conditions in `medical_layer/AGENTS.md` (owner, 18 December 2026). Public data and footage only as training examples, each set's terms recorded
  before download. Building blocks allowed: PyTorch, OpenCV, numpy, ONNX. Where something is hard, we
  write our own logic for it rather than download something to cover it.
- **3D and wireframe rendering wait** until the product works. 3D *measurement* (the floor, camera
  height, body height above the floor) is in scope because it makes detection reliable.
- Live footage is shown on screen; never stored, except a rolling buffer kept only when an incident
  opens.
- The automatic call to 112/108 is built in the lab and stays there until it is right; in production
  a person agrees first.
- Fights are in scope as a cause of injury. Strangers stay unknown unless enrolled; height and build
  describe a person, never name one.
- Compute: the owner's RunPod GPU for training, run only for work and stopped in between.
- Ruby and gesture control are other verticals of the same repository and stay outside the product;
  joined for the owner's own use after it works.
- **The working product first; the AI layer later.** The product's own networks (people, body points,
  scene, looks, events) are the product and are built now. The language and vision-language layer
  (incident check, alert writing, operator questions) is plugged in after the product works.
- **No customer buys a GPU.** The product runs in three ways, all designed in from the start (below).
- A clip of a few seconds around an incident may go to our cloud for checking, only where the
  customer agrees; otherwise skeletons only.

### Multiple cameras at every site (owner, 13 December 2026)

Design for simultaneous cameras from Phase 0. Start with the MacBook and Kreo webcam.
The number of cameras is configurable. Some may show the same space from different angles,
others may cover separate rooms. The system must keep working with the remaining cameras
when one fails. Report the loss of that view even when other cameras are healthy.

Benchmark all feeds together, including different frame rates, temporary gaps, movement,
reconnection, and additional devices. Report per-camera delay, missing data and throughput
alongside total site load. Match clocks across devices before comparing times. Validate
geometry and associations before linking people or combining incident evidence across views.
See the [first two-camera check](results/09-multicamera.md).

**Installation (owner, 13 December 2026).** Try automatic setup first. Only request a short
guided check when needed. A missing floor measurement in one view should leave the other
cameras running. See [installation behaviour](ENVIRONMENT_LEVEL_1.md#installation-and-camera-changes)
and the [first installation tests](results/12-setup.md).

## How we work: the milestone loop

Every milestone goes through the same five steps. Nothing is built on a milestone that has not passed.

1. **Build** the smallest piece that can be tested.
2. **Test** it on the benchmark (and the piece's own test set).
3. **Analyse**: a short results note in `docs/medical_layer/results/` with the numbers, the worst failures
   as pictures, and a video of the result.
4. **Gate**: the owner looks at the note and the video. Pass, the next milestone starts. Fail, we fix
   and re-test, or change the approach; every failure goes in `FAILURES.md`.
5. **Commit** with the numbers in the message.

Further rules:
- A **small run before every long run**: a training run starts at minutes, to prove the code and
  measure GPU hours, before a run of hours or days.
- Each milestone has a **time box**. When it runs out, work stops and comes back to the owner with what
  was learned.
- Thresholds live in config, each with the recording evidence it came from.
- Every pass test is absolute (the numbers below), measured at the reference box's speed.

## How it runs: three ways, one product

The same models and the same code in all three; only where they run changes.

| | Where it runs | The customer buys | For |
|---|---|---|---|
| **A. Our box** (main) | A small device we supply in the subscription, with an AI chip, beside their existing cameras | Nothing | Homes, gyms, clinics; places with patchy internet |
| **B. Our cloud** | Their cameras stream to our servers | Nothing | Sites with good internet that want no box |
| **C. Their hardware** | Our software on a PC, a hospital server or a control-room server they own | Nothing new | Hospitals, city control rooms |

What this means for the design:
- **Compute only when something happens**: motion first, then people, then body points, then events.
  A fall needs about 10 frames a second, a person lying needs 2 to 5.
- **Big teacher, fast student**: large models of ours trained on the GPU teach small models of ours
  that run on the box.
- **One reference box** is chosen in phase 0, and every pass test is measured at that box's speed, not
  only on the GPU.
- **Alerts work without the internet** in A and C; the cloud adds the heavy checks and the console.
- Video never leaves the site in A and C, except the incident clip where the customer agrees.

## Where the code lives

A vertical of its own in the Gesture-control repository, beside gesture control and Ruby:

| What | Where |
|---|---|
| Code: one package, one folder per part (`dataset/`, `vision/`, `track/`, `place/`, `body/`, `events/`, `platform/`, `alerts/`, `console/`, `runtime/`) | `medical_layer/` |
| The rules for this vertical | `medical_layer/AGENTS.md` |
| Plan, scope, lessons, data register, results | `docs/medical_layer/` |
| Data (git-ignored) | `datasets/medical_layer/` |
| Trained models and training runs (git-ignored) | `models/medical_layer/`, `runs/medical_layer/` |
| Tests | `tests/medical_layer/` |

`medical_layer/` never imports `gesture_control/`, `emergency/` or anything of Ruby's; a test enforces
it. `docs/medical_layer/DATA.md` lists every dataset with its source and terms. The first product is
kept only as the git tag `product-baseline-2026-12-12`; its 62 failures are in
`docs/medical_layer/LESSONS.md`, and each becomes a check the new system must pass. The 13 modules in
`emergency/` that Ruby still runs on are Ruby's, not the product's, until the product replaces them.

---

# Phases

Times are working estimates for planning; each milestone's real time is reported in its note.

## Phase 0. Foundations (about 2 weeks)

What everything else is measured with and built on.

**14 December 2026 · F1 and F2.** See the [foundation checks](FOUNDATION_CHECKS.md),
[first surroundings recording guide](SURROUNDINGS_COLLECTION.md) and
[benchmark audit](results/16-foundations.md). Intake creates pending review records only.

**0.1 Benchmark clips.** Real incidents (collapses, falls that do not get up, people hurt after a fight),
gathered by the owner and Claude; real falls from OmniFall OOPS-Fall; hours of normal footage (homes,
gyms, streets, wards, offices, CCTV) for false alarms; the owner's own recordings. Each clip: source,
terms, place type, camera height, number of people, lighting.
*Target:* 30+ real incidents, 100+ real falls, 20+ hours of normal footage. Held-out part chosen now
and never used for tuning.

**0.2 Our labelling tool.** Before defining the floor, zone and object labels, review the
[environment examples and open questions](#phase-5-the-place-about-3-weeks) with the owner.
A local web page (127.0.0.1 only) to label clips fast: event labels
("person goes down 0:09, lies to 0:14"), people boxes, body points, posture, floor and zones. Built by
us; it is used in every phase.

**0.3 Labels.** Event labels on every benchmark clip. A frame subset (about 2,000 frames, chosen across
places) labelled with boxes, points and posture, for perception scores.

**0.4 The scorer.** One command runs a system on the benchmark and reports, per place type and on the
held-out part:
- people: found (recall), false people (precision), lying and far people separately;
- body points: accuracy, and how often points are available on the floor;
- tracking: identity swaps, box jitter;
- events: incidents caught, seconds to alert, false alarms per camera-hour.

**0.5 GPU workflow.** RunPod setup script, data sync, a run log for every training run (code version,
data version, settings, scores), export to ONNX, a runner that plays clips through our models.

**0.6 Reference box.** Two or three candidate devices bought or rented and measured (frames per second
for a known network, power, price); one chosen as the box every pass test is measured on.

*Gate:* the owner confirms the benchmark and its labels; the scorer's numbers on 3 known clips match
what we see by eye; reference box chosen.

## Phase 1. Training data (about 2 weeks, overlaps phase 0)

**1.1 Public examples.** COCO 2017 (people boxes and body points), OOPS-Fall frames (real falls); other
sets only after their terms are checked and the owner agrees.

**Real footage only (owner, 19 December 2026).** Training uses real photos and footage of real people. No rotated pictures, cut-out or
pasted people, rendered or AI-made people, zooms or crops. The whole picture is only resized to the network's input. A zoom is allowed only
for a closer look at a person already found. The earlier Blender and turning work is measured history, not the recipe.
The full training recipe (sources, shares, every change to a picture) goes to the owner for a yes before each run.

**1.2 Real people in every posture.** Lying, falling, sitting, running, bending, kneeling and unusual positions; men, women, children,
older people; head seen and hidden; many places, cameras, light and weather. Sources, each with its terms in DATA.md before download:
- Open Images photos listed as CC BY 2.0, chosen by their posture labels (result 30), every person boxed and checked;
- real fall videos whose terms allow commercial use (GMDCSA24 so far), split by person;
- the owner's recordings with consent (lying on floors, beds, sofas; different rooms and heights);
- frames from the benchmark's *training* part, labelled in our tool.

**1.3 A coverage chart.** Every picture is tagged by posture, age, clothes, light, place, camera height and whether the head is seen.
Collection fills the empty cells. Many different real people and moments count; near-identical video frames do not. Open models may
draft labels offline that a person confirms, and may later teach our model (owner, 19 December 2026).

*Gate:* data counts per kind (standing, sitting, lying, far, crowded, overhead) reported; a sample of
each checked by eye.

## Phase 2. Finding people (about 3 weeks)

Our own detection network: a backbone, a feature pyramid and a head that predicts each person's centre
and box, written by us in PyTorch and trained from nothing on our GPU.

- **2.1 First small run.** Train on a slice of COCO for minutes; the loss falls; boxes appear on test
  pictures. Measures GPU hours per epoch.
- **2.2 Full training** on real people of every posture (phase 1.2). Our own model first; if it does not reach the pass mark, an open
  model trained on the same data (owner, 19 December 2026).
- **2.3 Lying and overhead people.** Trained further on phase 1.2 data. Our own logic: a lying person
  is long and low, so the network also predicts the body's angle, and the box follows the body, not
  the screen.
- **2.4 Far and small people.** Our own tiling: the picture is read in overlapping tiles where people
  are small, the results merged.
- **2.5 Things that are not people.** Mirrors, screens, posters and mannequins taught as "not a
  person" from our examples.
- **2.6 Speed.** Exported to ONNX; frames per second on the Mac and the GPU.

*Pass:* on the benchmark, standing people found in at least 95% of frames, lying in at least 85%, far
people reported separately; at most 1 false person per 100 frames; at least 15 frames per second per
camera on the site GPU.

## Phase 3. Body points (about 3 weeks)

Our own keypoint network: given a person, where are the head, shoulders, elbows, wrists, hips, knees,
ankles, each with its own certainty.

- **3.1 First small run**, then **3.2 full training** on COCO body points.
- **3.3 Lying bodies.** Our own logic: the person is turned upright using the body angle from phase 2,
  read, and the points turned back. Trained further on our lying data.
- **3.4 Hidden points.** A point the network cannot see is "unavailable", never guessed.
- **3.5 Outline (optional).** The person's outline from the same network, for occlusion and, later,
  the wireframe view.

*Pass:* body points available in at least 80% of on-floor frames; accuracy reported on standing and
lying people separately, at the agreed bar.

## Phase 4. Tracking (about 2-3 weeks)

Our own tracker: each person keeps one number for as long as they are in view.

- **4.1 Motion.** Our own motion model predicts where each person moves next.
- **4.2 Appearance.** Our own small network that turns a person's look into numbers, trained on our
  tracks, so a person who is hidden for a moment gets their number back.
- **4.3 Matching logic.** Motion, appearance, body points and the floor position together; crossings,
  short misses and people sitting or lying down handled.
- **4.4 Steady display.** The raw measurements are kept; the screen shows a smoothed version, so boxes
  and points do not flicker.
- **4.5 Across cameras** at one site, using the floor positions from phase 5.

*Pass:* no identity swap on any person involved in a benchmark incident; swaps per minute and box
jitter within the agreed bar on every place type (MOT17 as the public check).

## Phase 5. The place (about 3 weeks)

**Owner direction, 12 December 2026.** Design the environment layer together starting in
Phase 0. In a crowded hospital corridor or street, an investigator should be able to locate
an incident precisely, follow what changed and assess whether the surroundings contributed.
The same observations should help filter mistaken detections and enrich the incident report.

**13 December 2026 · Continuous mapping.** The owner requires the map to follow changes as
they happen, including during sustained movement in hospitals, gyms, streets and offices.
The [Level 1 category and update design](ENVIRONMENT_LEVEL_1.md) proposes a first test set,
rules for obstructed views and a hospital example for owner review.

**13 December 2026 · Environmental conditions.** Record time-varying conditions separately
from visible categories. A condition can be unverified while the place remains known. Use the
[observation rules](ENVIRONMENT_LEVEL_1.md#environmental-conditions) to review evidence and
lookalikes for each condition before using it in reports.

**Current scope, agreed with the owner.** Implement Level 1 first. Prioritise category accuracy,
stable boundaries and efficient operation. Level 2 is optional and remains undecided. Design for
all four levels. Only the first is active.

| Level | Question | Scope |
|---|---|---|
| 1 · Categories | Which visible regions are floor, equipment, wall or other categories? | Current. Use a compact category map and explicit unknown regions. |
| 2 · Individual objects | Which rack is this, and is it the same rack over time? | Optional later step. Keep object identities separate from category codes. |
| 3 · Components | Which visible parts belong to the rack? | Later. Link parts to individual objects. |
| 4 · Physical relationships | What supports, moves, blocks or contacts what? | Later. Link time-specific evidence, including uncertainty. |

Preserve the camera, source frame, timestamp, coordinate system, category list and version so
future object and relationship records can refer back to a map. Level 1 should carry no tracking,
component or relationship processing cost. A category alone cannot establish contact or fault.

**Proposed Level 1 checks for owner review.** Measure overlap per category and the confusion
between people and background, with extra attention to boundaries around people on the floor.
Check stability on continuous video, camera shifts, lighting changes and moved equipment.
Reuse a map only when alignment and scene validity are verified. Keep current people separate.
Measure memory, median and 95th percentile processing time, refresh delay and impact on other
work on the reference device. Set numerical targets together after representative measurements.

The longer-term environment vision combines three capabilities.

- Separate people from their surroundings in real time. Examine the scene without the crowd
  and bring back the people relevant to the incident.
- Isolate one object or surface. Follow its position, movement and relationship to the person
  and other objects before, during and after the event.
- Maintain a spatial representation of the place and its changes to support later reconstruction.
  Keep the scene as it was at the time of the incident distinct from its current layout. The
  3D simulation and the Phase 10 UI and HUD discussion remain separate later work.

**First [Level 1 sample](results/06-categories.md).** Compare the [gym at 2.50 s](../../runs/medical_layer/phase0/frames/0.png)
and [8.40 s](../../runs/medical_layer/phase0/frames/3.png). The person ends up beside the weight
rack. The rack blocks part of the view. Neither proximity nor image overlap establishes impact.
Removing a person from a view cannot reveal what was hidden at that instant. Mark any region
taken from another time, another camera or a reconstruction with its source. Leave unresolved
areas unknown. Review labels, evidence rules and pass criteria with the owner on real cases.

- **5.1 Camera geometry from one picture.** Our own logic: lines in the room and the sizes of people
  give the camera's height, tilt and lens, so the floor is known on day one, not after people walk.
- **5.2 Scene labels.** Our own segmentation network: floor, wall, door, window, bed, sofa, chair,
  table, stairs, road, pavement, grass, car, bike, tree, pole and street light, sign and billboard,
  screen, mirror. Trained on public scenes whose terms allow it, and our own labelled setup pictures.
- **5.3 Zones from labels.** Where lying is normal (bed, sofa, mat, bench) and where it is not (floor,
  road, stairs), from the labels and the floor, with a one-picture setup a person confirms.
- **5.4 Changes.** Refresh changed and newly visible areas as the scene evolves. Verify the
  camera view before reusing earlier regions. Keep stale or hidden areas distinct from the
  current scene. Preserve incident-time evidence when later observations change the map.

*Pass:* floor and zones correct on every benchmark camera; labels scored on labelled frames; no false
person from a screen, mirror or poster on the benchmark.

## Phase 6. Body understanding (about 2 weeks)

Per person, every frame, from body points and the floor, our own logic:
- posture: standing, walking, sitting, kneeling, on hands and knees, lying, and in a place for lying
  or not;
- head and hips height above the floor; body angle; speed of movement; stillness;
- attempts to get up;
- height and build, as description only.

*Pass:* posture correct on labelled frames per place type; height within an agreed error on people we
measured.

## Phase 7. Events (about 3 weeks)

From body understanding over time:
- **fall**: a fast drop toward the floor;
- **down**: on the floor, outside a place for lying;
- **not getting up**: down and still, or trying and failing;
- **collapse vs lying down on purpose**: the speed and shape of the descent;
- **fight** and **injury after a fight**: two or more people, strikes, then one down.

Stages shown as they build: falling, possibly down, down, incident. Our own temporal network trained on
labelled falls, with written rules beside it; waits per place type set from the benchmark's training
part.

*Pass:* incidents caught, seconds to alert and false alarms per camera-hour within the agreed bar on
every place type, on held-out clips; quiet on every clip of the false-alarm library (yoga, push-ups,
children playing, sleeping on a bench, tying shoes, lifting).

## Phase 8. Incidents and the data platform (about 3 weeks)

- **8.1 Incidents** on the new events: one per person and event, many at once; written anew, with the
  lessons of the old incident logic.
- **8.2 The database**: every measurement, track, event, incident and alert stored with its camera,
  time, model version and certainty, linked as Person, Camera, Place, Measurement, Observation,
  Episode, Decision, Response.
- **8.3 The incident buffer**: rolling video kept only when an incident opens; the clip and the
  replay come from it.
- **8.4 The flywheel**: a human confirms or rejects each incident; that becomes a label and goes back
  into training.
- **8.5 Retention and deletion** per site and per person.
- **8.6 Environment in the incident report.** Give the most precise supported location, including
  the zone and nearby landmarks. Distinguish where the incident began from where the person
  ended up. Link the relevant objects, changes and interactions to their camera and time.
  Separate observed facts, possible contributing factors and unresolved questions. A nearby
  object can be a landmark, obstruct the view or be involved in the event. Document the
  evidence for each role independently. Leave responsibility for human review.

*Pass:* any incident traced to its evidence; one confirmed incident becomes a training label without
hand work.

## Phase 9. Alerts and response (about 2-3 weeks)

Words, the picture of the moment and a short clip, over the responder app, WhatsApp, SMS and voice;
who is reached in what order; acceptance and escalation; several incidents at once. Written anew. The 112 call composed in full in the lab only. No message claims help is coming
unless confirmed.

*Pass:* the whole flow runs on benchmark incidents in the lab; no lab alert leaves the machine.

## Phase 10. The operator console (about 3 weeks)

**Before design starts**, discuss the owner's specific multilayer UI and HUD concept with them.
Agree on the layers, interactions and visual treatment together before implementing the console.
The capabilities below describe what operators need to do. The labelling tools, review overlays
and earlier prototypes leave the product interface open.

Live cameras with the real footage; boxes, labels and layers (place, people, activity, incidents, one
chosen person); the identity card (what was measured about this person); incidents with their timeline
and stages; replay from the buffer; several cameras.

*Pass:* an operator follows a benchmark incident from first sign to closed report; no visible flicker.

## Phase 11. Running everywhere (about 4 weeks)

- **11.1 The box (A):** our runtime on the reference box; several cameras; camera loss and recovery;
  alerts without the internet; model updates from our servers.
- **11.2 The cloud (B):** cameras streaming to our servers; many sites on one GPU; bandwidth per camera
  measured.
- **11.3 Their hardware (C):** the same runtime installed on a customer's PC or server.

*Pass:* the agreed cameras per box at the agreed frame rate; time from camera to alert measured end to
end in all three; alerts keep working with the internet cut in A and C.

## Phase 12. Pilot

Real sites, with consent. *Pass:* the benchmark numbers hold on site, or the gap is known and written.

## Later

- The simulated view: 3D and wireframe layers from the same data (prototype kept from 12 December
  2026).
- The AI layer: a vision-language check of each incident clip before the alert (fewer false alarms,
  what happened in words), alerts written in English, Hindi and Telugu, a voice call that answers a
  responder's questions from live data, and operator questions over all the data. Open models
  fine-tuned on our data, running at the site where they can. Tested rules still decide every alert;
  112 is never called by AI alone.
- More events: breathing difficulty, seizures, crowd crush, sound (a thud, a scream, a call for help),
  as each is shown to work.
- Ruby and gesture control joined to the product for the owner's own use.

## Body camera track (owner, 14 December 2026)

Personal safety for someone walking alone, on this same engine ([scope §12](SCOPE.md), [detail](BODY_CAMERA.md)).
Scored apart from fixed cameras. It never holds up a fixed-camera phase.

- **B1. Record**, beside phase 0: a phone on the chest records picture, sound and movement on one clock.
  Normal life first, then staged scenes with trained adults.
- **B2. Force from movement and sound**: impact, struggle, call for help, camera covered or lost.
- **B3. Alert in the lab**, with phases 8 and 9. Evidence is sent off the device the moment an alert opens, tested
  against a stand-in server on the same machine.
- **B4. Who is around**, after phases 2 to 4: approach, blocking, staying near, with walking motion corrected (F29, F48).
- **B5. Phone version**, with phase 11, then a small supervised trial.

*Pass:* proposed marks are in [BODY_CAMERA.md](BODY_CAMERA.md), for the owner to confirm.

## Casualty track (owner, 14 December 2026)

The long-term goal of the same engine ([scope §13](SCOPE.md)). Scored apart. It never holds up a phase above, and each
step passes before the next one starts.

- **C1. Record first aid**, inside the staged scenes of B1, so the footage exists when it is needed. Rules for
  staging are in [BODY_CAMERA.md](BODY_CAMERA.md#first-aid-scenes).
- **C2. Who is down and who is helping**, fixed cameras, after phase 7.
- **C3. The same from a moving camera**, after B4.
- **C4. Three actions**: tourniquet, bandage, chest compressions, each with its start, end and evidence.
- **C5. Several casualties and several cameras**: one number per casualty across all of them.

*Pass:* set from the first recordings, before C2 starts. Casualties mixed up is always reported first and on its own.

## Drone and robot track (owner, 16 December 2026)

A responder that goes to the protected person ([scope §15](SCOPE.md)). Scored apart. It starts after B3 and never
holds up a phase above.

- **D1. Light and voice**, after B3: a staged alert in a room switches on a floodlight and speaker. No drone.
- **D2. Go to a place**: a small drone, indoors, flies to a marked spot when a person approves the launch.
- **D3. Find the right person** among three, after B4, or say it is not sure.
- **D4. One timeline**: body camera and drone evidence joined in one incident, with phase 8.
- **D5. Supervised outdoor trial** on a private site, with the flying permissions in hand.

*Pass:* set before D1 starts. Going to the wrong person, and launching on a false alarm, are always reported first.

---

## Order and overlap

Phases 0 and 1 run together. Phases 2 and 3 are in order (3 uses 2's body angle). Phase 5.1 can start
beside phase 3. Phase 4 needs 2, 3 and 5.1. Phases 6 and 7 follow in order. Phase 8 can start beside 6.
Planning total to a working product on the benchmark (end of phase 10): about 7-8 months, re-estimated
after phase 2 when real training times are known.

## What the owner provides

- Benchmark clips found in parallel; confirmation of labels.
- A yes before each download (source, size, terms stated).
- Consent arrangements for recordings and pilot sites.
- The gate decision at the end of each milestone.
