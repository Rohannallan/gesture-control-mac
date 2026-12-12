# Build plan: a product that works on real footage

Owner, 12 December 2026. This replaces the phases in `PLAN.md` (kept for its history). `SCOPE.md` and the
product rules in `AGENTS.md` still hold.

## The vision, and what is built first

The product watches any place through its cameras and understands it as layers: the place, the people,
what they are doing, and what is going wrong. When someone goes down or is hurt, it knows at once, shows
exactly what happened, and alerts the right people with evidence, over several channels, while everyone
around is busy helping. The data is the power: every measurement and every incident is kept with its
source and makes the system better.

**Out of scope until the product works:** 3D and wireframe rendering (the simulated look). It comes
later as a view onto the same data. The product is complete without it.

**In scope:** 3D *measurement* where it makes detection reliable: the floor plane, depth, real heights
and body proportions from body points.

## Decisions this plan rests on (owner, 12 December 2026)

- Live footage is shown on screen. It is never stored, except a rolling buffer kept only when an
  incident opens (to recreate the scene).
- The automatic call to emergency services is built in the lab and stays there until it is right. In
  production a person agrees before 112/108 is called.
- Fights are in scope as a cause of injury; other uses later.
- Strangers stay unknown unless enrolled. Height and build describe a person, never name one.
- Development compute: the owner's RunPod GPU, run only for work and stopped in between.
- Ruby and gesture control are joined to the medical layer for the owner's own use only after it works,
  and stay outside the product.

## Built by us (owner, 12 December 2026)

The whole product is our own: our code, our models, our weights. No ready-made detection, pose,
tracking or segmentation product is used in it. Public data (labelled photo sets, public footage) is
used only as examples to train our models, each set's terms recorded before it is downloaded.

Basic building blocks are allowed: PyTorch to write and train networks, OpenCV and numpy for images
and maths, ONNX to run trained models.

| Part | What we build |
|---|---|
| Person finder | Our own detection network, trained on our GPU, lying people a focus |
| Body points | Our own keypoint network, lying and far people included |
| Tracking | Our own tracker: identities kept, no flicker |
| The place | Our own floor and camera geometry; our own scene-labelling network (floor, wall, bed, road, car, tree...) |
| Events | Our own model and tested rules over body movement in time |
| Data platform, alerts, console | Our own |

The models already in the code (YOLOX, RTMO, RTMPose, ByteTrack, MediaPipe) stay only as the
baseline we must beat on the benchmark, and are removed from the product when ours pass.

## How every step is judged

One benchmark of **real clips**, gathered first and used for everything:

- 30-50 clips of real incidents (falls, collapses, people lying, injuries after a fight) and plenty of
  normal footage (homes, gyms, streets, wards, offices) for false alarms.
- Labelled by event, not box by box: "a person goes down at 0:09 here, lies until 0:14". Claude
  pre-labels; the owner confirms.
- Scored on what matters: **incidents caught**, **seconds to alert**, **false alarms per camera-hour**,
  each per place type, on clips and places held out from tuning.

A step is done when its pass test holds on the benchmark. Each step has a time limit; if it is reached,
the work stops and comes back to the owner with what was learned. Failures go in `FAILURES.md`.

## Steps

### B0. Benchmark and baseline (1 week)
Gather and label the clips; a scorer that runs the whole product on a clip and reports the three
numbers. Run today's system on it.
**Pass:** benchmark built and confirmed by the owner; today's numbers written down as the baseline.

### B1. People, reliably (2-3 weeks)
Our own person finder and body-point networks, designed and trained by us on the GPU: people from any
camera height, lying ones included; body points that hold on the floor; one box per person. First a
small training run to measure GPU hours and check the training code, before any long run.
**Pass:** on the benchmark, people lying found in at least 85% of frames and standing in at least 95%;
body points available for at least 80% of on-ground frames; at most one box per person.

### B2. The place (1-2 weeks)
Our own scene-labelling network and floor geometry: the floor known on day one (with a one-picture
setup a person confirms when needed); zones (bed, sofa, mat, road, stairs, equipment); things that are not people (mirrors, screens,
posters, billboards).
**Pass:** every benchmark camera has a floor and its zones; no alert caused by a reflection or a picture.

### B3. Tracking (1-2 weeks)
Identities kept through crossings and short misses; tracks carried between cameras at one site.
**Pass:** no identity swap on the people involved in any benchmark incident; on fixed cameras, steady
MOT score held at or above 70%.

### B4. Events (2 weeks)
Fall, down, not getting up, injury after a fight, from body movement over time, with the floor-free
reading as a fallback; stages shown as they build (falling, possibly down, down, incident). Waits per
place type set from the benchmark.
**Pass:** incidents caught, seconds to alert and false alarms per camera-hour beat the baseline by an
agreed margin on every place type, on held-out clips.

### B5. Data platform (2 weeks, can run beside B3-B4)
Every measurement, track, event, incident and alert stored with its camera, time, model version and
confidence, linked as the six records (Person, Measurement, Observation, Episode, Decision, Response)
plus Camera and Place. Confirmed and rejected incidents flow back as labelled training data. Retention
and deletion per site and per person.
**Pass:** any incident can be traced to its evidence; one confirmed incident becomes a training label
without hand work.

### B6. Alerts (1-2 weeks)
Words, the picture of the moment and a short clip, over the responder app, WhatsApp, SMS and voice;
acceptance and escalation; several incidents at once. The 112 call composed in full in the lab only.
**Pass:** the whole flow runs on benchmark incidents in the lab; no lab alert leaves the machine; no
message claims help is coming unless confirmed.

### B7. Console (1-2 weeks)
Real footage with boxes, labels and layers, the identity card (facts the system measured), incidents with
their timeline and ladder, replay with the incident buffer. Live cameras, not only recordings.
**Pass:** an operator follows a benchmark incident from first sign to closed report on the console.

### B8. Pilot
Real sites, with consent. **Pass:** the benchmark numbers hold on site, or the gap is known and written.

### Later: the simulated view
The 3D and wireframe layers (scan-style people, floor and surroundings, 3D replay), drawn from the same
data. A prototype of the look is kept from 12 December 2026.

## What the owner provides

- The benchmark clips (real incidents and normal footage), or approval for where to gather them.
- Confirmation of the pre-labels.
- Consent arrangements for any pilot site.
