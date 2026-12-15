# Body camera: personal safety on the medical layer

14 December 2026. In scope (owner): [SCOPE.md](SCOPE.md) §12, and the body camera track in [BUILD_PLAN.md](BUILD_PLAN.md).
Built on the existing medical layer, not as a separate product.

## The scene

A woman walks alone at night with a small camera on her chest. The system watches as she walks. If someone approaches,
hits, grabs or forces her, it recognises **force, distress or her not being able to respond**, and sends for help with her
live location and evidence. It never labels a stranger as dangerous and never names the crime.

## The same engine, seen from the other side

A fixed camera sees the person who needs help. A body camera sees everyone **except** her. So her own state must come from
movement and sound, joined to the same incident.

| Plan phase | Reused as it is | What the body camera adds |
|---|---|---|
| 0 Benchmark | Labels, review page, scorers | Its own clips and its own scores, never mixed with fixed cameras |
| 2 People | The same finder | Training pictures from chest height: very close, cut off, dark, blurred |
| 3 Body points | The same network | Arms and upper bodies at close range |
| 4 Tracking | One number per person | Correction for her own walking. Open today: lesson F48 |
| 5 Place | Road, wall, vehicle, open or closed area | No fixed floor. Open today: lesson F29. Location comes from the phone |
| 6 Body | Posture and speed of others | Distance and closing speed towards her; who stays near |
| 7 Events | Fight, injury after a fight | New: struck, struggling, calling out, not answering, camera covered or lost |
| 8 Incidents | One incident per person, evidence, sources, deletion | The incident belongs to the wearer. Location trail |
| 9 Alerts | Acceptance and escalation | Her chosen people, a control room, silent mode, duress code |
| 10 Console | Incident view, timeline, replay | Live map |
| 11 Running | ONNX models, small fast versions | A phone as a fourth place to run |

## Stages

| Stage | Evidence | Action |
|---|---|---|
| Normal | Walking, people passing | Short loop on the device, overwritten |
| Watch | Someone closing fast, blocking, or staying near | Quiet vibration, keeps the loop. Nobody is told |
| Check | Shouting, secret phrase, running, sudden stop with someone beside her | Asks her by vibration. Shares location with her chosen people |
| Alert | Impact, struggle, fall, scream, or camera covered during Watch or Check | Alert after a very short chance to cancel |
| Follow | Alert open | Location and evidence keep flowing until a person closes it |

Losing the signal outside a threat is "unavailable", not an attack. During Watch or Check it raises an alert. The server must
decide this, because the phone may be gone.

## Rules

1. Sound and movement sensors are inputs.
2. Once an alert opens, evidence **must** leave the device at once (owner), because the device may be destroyed. The wearer agrees to this at setup.
3. Only the wearer chooses who sees her location. She can stop sharing at any time, and nobody can switch it on secretly.

Unchanged: no face recognition of strangers, a person makes the 112 call, no message claims help is coming, and lab alerts never
leave the machine.

## Build order inside the medical layer

1. **B1. Record (during phase 0).** A phone in a chest mount records picture, sound and movement on one clock. First normal
   walks, then staged scenes with trained adults. Consent from everyone taking part and a plan for passers-by.
2. **B2. Movement and sound first.** Impact, struggle, call for help, camera covered. This needs no person finder.
3. **B3. Lab alert.** B2 events open an incident and run the phase 8 and 9 flow. Nothing leaves the machine.
4. **B4. See who is around (after phases 2 to 4).** Approach, blocking and staying near, with walking motion corrected.
5. **B5. Phone version and a supervised trial,** only after the pass marks below.

## Assault scenes

Sexual assault, including rape, is in scope ([scope §12](SCOPE.md)). Only the approach and the use of force are staged: following,
blocking, a grabbed arm, being held, being pulled away, a hand over the mouth, and **freezing without a sound**. Everyone
stays clothed, nothing sexual is acted, a stop word ends the scene at once, and anyone can leave at any time.
Include harmless lookalikes: a hug, a friend taking an arm, a crowded bus.

## First aid scenes

Recorded with the staged scenes of B1 for the casualty track ([scope §13](SCOPE.md)). At least three people: one hurt, one
helping, one standing by. Where possible, a fixed camera and the chest camera record together.

- **Scenes**: tourniquet, bandage, chest compressions, and the helper moving between two casualties. Also scenes that
  look similar but are not care: tying a shoe, fitting a knee strap, kneeling beside a bag.
- **The helper says each step aloud** ("bandage on, right arm"). Their words help label the footage; a person checks every label.
- **Each person wears a number** in some takes and none in others, to measure how often they are mixed up.
- **Safety**: chest compressions only on a training mannequin, never on a person. A tourniquet is placed on a person but
  never tightened; tightening is filmed on a mannequin or a padded tube. Stop the scene whenever anyone asks.
- Some people and places are kept out of training from the start.

## Proposed pass marks

On scenes and people never used for training:
- at least 9 of 10 staged attacks raise an alert, by day and by night, reported separately;
- the alert leaves within 10 seconds of force beginning;
- at most one false alert in 100 hours of normal life for the prototype. This is far from good enough for a launch.

Staged scenes are not proof about real attacks. Passing allows a small supervised trial, nothing more.
