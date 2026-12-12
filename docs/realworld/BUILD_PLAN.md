# Build plan: the product, built by us, on real footage

Owner, 12 December 2026. This replaces the phases in `PLAN.md` (kept for its history). `SCOPE.md` and the
product rules in `AGENTS.md` still hold.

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

- **Built by us.** Our code, our models, our weights. No ready-made detection, pose, tracking or
  segmentation product. Public data and footage only as training examples, each set's terms recorded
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
- Ruby and gesture control stay outside the product; joined for the owner's own use after it works.

## How we work: the milestone loop

Every milestone goes through the same five steps. Nothing is built on a milestone that has not passed.

1. **Build** the smallest piece that can be tested.
2. **Test** it on the benchmark (and the piece's own test set).
3. **Analyse**: a short results note in `docs/realworld/results/` with the numbers, the worst failures
   as pictures, and a side-by-side video against the baseline.
4. **Gate**: the owner looks at the note and the video. Pass, the next milestone starts. Fail, we fix
   and re-test, or change the approach; every failure goes in `FAILURES.md`.
5. **Commit** with the numbers in the message.

Further rules:
- A **small run before every long run**: a training run starts at minutes, to prove the code and
  measure GPU hours, before a run of hours or days.
- Each milestone has a **time box**. When it runs out, work stops and comes back to the owner with what
  was learned.
- Thresholds live in config, each with the recording evidence it came from.
- The old system (YOLOX, RTMO, RTMPose, ByteTrack, MediaPipe in `emergency/`) keeps running only as
  the **baseline to beat**, and is removed piece by piece as ours pass.

## Where the code lives

A new package for the rebuilt product (working name `product/`), with one folder per part: `data/`,
`vision/`, `track/`, `place/`, `body/`, `events/`, `platform/`, `alerts/`, `console/`, `site/`. It never
imports Ruby, gesture control or the old `emergency/` perception. Parts of `emergency/` that are logic
rather than seeing (incidents, alerts, sites, health profiles, the lab, consent recording) are moved
across in phases 8-9 once they are tested on the new data. Today's state is tagged in git before the
rebuild starts.

---

# Phases

Times are working estimates for planning; each milestone's real time is reported in its note.

## Phase 0. Foundations (about 2 weeks)

What everything else is measured with and built on.

**0.1 Benchmark clips.** Real incidents (collapses, falls that do not get up, people hurt after a fight),
gathered by the owner and Claude; real falls from OmniFall OOPS-Fall; hours of normal footage (homes,
gyms, streets, wards, offices, CCTV) for false alarms; the owner's own recordings. Each clip: source,
terms, place type, camera height, number of people, lighting.
*Target:* 30+ real incidents, 100+ real falls, 20+ hours of normal footage. Held-out part chosen now
and never used for tuning.

**0.2 Our labelling tool.** A local web page (127.0.0.1 only) to label clips fast: event labels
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

**0.6 Baseline.** Today's system scored on the benchmark. These are the numbers to beat.

*Gate:* the owner confirms the benchmark and its labels; the scorer's numbers on 3 known clips match
what we see by eye; baseline written down.

## Phase 1. Training data (about 2 weeks, overlaps phase 0)

**1.1 Public examples.** COCO 2017 (people boxes and body points), OOPS-Fall frames (real falls); other
sets only after their terms are checked and the owner agrees.

**1.2 Our own lying-people data.** The gap in public data. Three sources, all ours:
- the owner's recordings with consent (lying on floors, beds, sofas; different rooms and heights);
- Blender renders of people lying, sitting and falling in many rooms, camera heights and lights,
  labelled automatically because we made them;
- frames from the benchmark's *training* part, labelled in our tool.

**1.3 Our own augmentation logic.** Turning, perspective as seen from a ceiling or a high CCTV camera,
blur, low light, compression, rain, crowds pasted in. It teaches the models what real cameras show.

*Gate:* data counts per kind (standing, sitting, lying, far, crowded, overhead) reported; a sample of
each checked by eye.

## Phase 2. Finding people (about 3 weeks)

Our own detection network: a backbone, a feature pyramid and a head that predicts each person's centre
and box, written by us in PyTorch and trained from nothing on our GPU.

- **2.1 First small run.** Train on a slice of COCO for minutes; the loss falls; boxes appear on test
  pictures. Measures GPU hours per epoch.
- **2.2 Full training** on COCO people. Scored against the baseline.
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

*Pass:* body points available in at least 80% of on-floor frames; accuracy beats the baseline on
standing and lying people separately.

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
jitter beat the baseline on every place type.

## Phase 5. The place (about 3 weeks)

- **5.1 Camera geometry from one picture.** Our own logic: lines in the room and the sizes of people
  give the camera's height, tilt and lens, so the floor is known on day one, not after people walk.
- **5.2 Scene labels.** Our own segmentation network: floor, wall, door, window, bed, sofa, chair,
  table, stairs, road, pavement, grass, car, bike, tree, pole and street light, sign and billboard,
  screen, mirror. Trained on public scenes whose terms allow it, and our own labelled setup pictures.
- **5.3 Zones from labels.** Where lying is normal (bed, sofa, mat, bench) and where it is not (floor,
  road, stairs), from the labels and the floor, with a one-picture setup a person confirms.
- **5.4 Changes.** The place re-checked when furniture moves or light changes.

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

*Pass:* incidents caught, seconds to alert and false alarms per camera-hour beat the baseline by an
agreed margin on every place type, on held-out clips.

## Phase 8. Incidents and the data platform (about 3 weeks)

- **8.1 Incidents** on the new events: one per person and event, many at once; the existing incident
  logic moved across and tested on the new data.
- **8.2 The database**: every measurement, track, event, incident and alert stored with its camera,
  time, model version and certainty, linked as Person, Camera, Place, Measurement, Observation,
  Episode, Decision, Response.
- **8.3 The incident buffer**: rolling video kept only when an incident opens; the clip and the
  replay come from it.
- **8.4 The flywheel**: a human confirms or rejects each incident; that becomes a label and goes back
  into training.
- **8.5 Retention and deletion** per site and per person.

*Pass:* any incident traced to its evidence; one confirmed incident becomes a training label without
hand work.

## Phase 9. Alerts and response (about 2-3 weeks)

Words, the picture of the moment and a short clip, over the responder app, WhatsApp, SMS and voice;
who is reached in what order; acceptance and escalation; several incidents at once. The existing alert
manager moved across. The 112 call composed in full in the lab only. No message claims help is coming
unless confirmed.

*Pass:* the whole flow runs on benchmark incidents in the lab; no lab alert leaves the machine.

## Phase 10. The operator console (about 3 weeks)

Live cameras with the real footage; boxes, labels and layers (place, people, activity, incidents, one
chosen person); the identity card (what was measured about this person); incidents with their timeline
and stages; replay from the buffer; several cameras.

*Pass:* an operator follows a benchmark incident from first sign to closed report; no visible flicker.

## Phase 11. The site system (about 3 weeks)

Many cameras at one site on one GPU box; camera loss and recovery; time from camera to alert measured;
the box keeps alerting when the internet is down; remote updates of models.

*Pass:* the agreed number of cameras at the agreed frame rate; alert time measured end to end.

## Phase 12. Pilot

Real sites, with consent. *Pass:* the benchmark numbers hold on site, or the gap is known and written.

## Later

- The simulated view: 3D and wireframe layers from the same data (prototype kept from 12 December
  2026).
- More events: breathing difficulty, seizures, crowd crush, as each is shown to work.
- Ruby and gesture control joined to the medical layer for the owner's own use.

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
