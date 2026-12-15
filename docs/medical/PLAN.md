# Medical layer: plan

The owner's scope is `docs/medical/SCOPE.md` ("GestureLair V4 — Medical Intelligence Master
Scope", 4 December 2026). That document is the specification, including capabilities that still
need hardware or clinical review. This file records the order, the owner's decisions, and what
each phase delivers. Section numbers (§) refer to the scope.

**Status, 15 December 2026.** The desk watcher described here runs with Ruby. The lab and the
production sender are separate, and a lab alert stays on the Mac. A pose rule reaches production
only after the lab passes it and it is listed in `PROMOTED_RULES`. A spoken request for help
can message contacts. Ruby does not call 112 on her own. The rebuilt product for many people
and many places is `medical_layer/`, still in Phase 0, and it is a different body of code.

## Decisions (owner, 4 December 2026)

1. **Two places, one engine.** The **lab** is the sandbox: everything is built and tested there,
   with simulated alerts only. The **medical layer** is production. A rule reaches the medical
   layer only after it has passed the lab's scenarios. The lab is not copied into production;
   the same engine runs in both, and only the sender differs.
2. **Who may alert contacts without a yes, in production.**
   - An explicit request ("I need help", SOS) sends at once.
   - A pose followed by silence: check-in, re-ask, announcement, "I'm okay" window, then contacts.
     Only for event types that have passed the lab.
   - Ruby never calls 112 by herself until a later phase, when she can understand the situation
     and the automatic call has been validated. The owner wants that phase.
3. **One person for now, by name.** Ruby recognises the enrolled person in the frame so the
   system can adapt to them. Multi-person monitoring (§13, §14, §18) is delayed.
   Changed 6 December 2026: one person **per room**, a camera each (docs/rooms/PLAN.md). Several
   people in the same picture stay delayed.
4. **External sensors come later**, when the hardware exists. The architecture accepts them now:
   a sensor is a module that produces Measurements with a source and a quality grade (§3, §27).
5. **S0–S19.** The owner's earlier S0–S19 tests are not in the repository and the owner does not
   know where they are. They are rebuilt from the table in §21 as part of M4.
6. `AGENTS.md` gets a V4 medical section taken from the scope.
7. **The goal** (owner): when a person sits in front of Ruby with the medical layer or combined
   mode on, and an emergency happens, the system does its job.
8. **Escalation timings stay as approved:** re-ask at 20 s, announce at 35 s, a 10 s "I'm okay"
   window, contacts at 45 s.
9. **Silent SOS:** the owner first chose an open palm held longer than 3 s, then asked for
   real-world hand signs. **Both are kept** (owner, 4 December 2026):
   - the **Signal for Help** (palm out, thumb tucked, fingers fold over the thumb): once, Ruby
     asks for it again; twice sends. During a check-in, once is enough.
   - the **held open palm**: at face height, fingers spread, still for 5 s; Ruby says "I see your
     SOS. Keep your hand up to send, lower it to cancel"; 3 s more sends.
   - a **thumbs up** answers a check-in with "I'm okay".
   None may be confused with the cursor hand, Wispr Flow's fist or the click pinch. More signs
   can be added later. See `SCENARIOS.md`, Hand signs.
10. **The pass bar** (false check-ins allowed, events caught) is set from simulations in M4.
11. **The owner records** performed events and hours of normal life for M4.
12. **Real-world scenarios** are listed in `docs/medical/SCENARIOS.md`, to be extended by the owner.
13. **A contacts log for every person Ruby recognises** (owner, 4 December 2026), so each person's
    emergency alerts go to their own people. Later phase. Today the contacts file's `people` list
    does this by hand.

## Phases

| Phase | Delivers | Scope |
|---|---|---|
| **M0 Safety and the split** | Lab and medical layer separated; lab alerts can never leave the Mac; stop commands that stop one part; combined mode really runs the medical layer; alert wording that claims nothing unobserved | §15, §20 SYS16, §24, §26, §31 rules 7, 8, 10 |
| **M1 Records, measurement, identity** | Person, Measurement, Observation, Episode, Decision, Response; quality grades Q0–Q4; measurements from raw landmarks; face enrolment and recognition of one person; consent | §1, §7, §27, §28, §29 |
| **M2 Observations over time** | Observation states (active, ended, last observed, missing, not evaluated); hysteresis; temporal relations | §4, §5, §19 |
| **M3 Safety controller** | States 0–4 per incident; SOS; symptom and witness reports; reviewed guidance cards; delivery lifecycle | §11, §22–§25 |
| **M4 Lab scenario runner** | The catalogue (F, N, SZ, R, C, E, FP, MP, T, SYS) as replayable tests; S0–S19 as a legacy policy; the promotion gate | §15–§21, §31 |
| **M5 Baselines and guided tests** | Per-person, per-task baselines with fixed reference periods; hold, tapping, arm-drift and face-symmetry tests | §6, §8, §10, §12 |
| **M7 Audio events** | Research only | §2 (voice and sound) |
| **Later** | Per-person contacts log (decision 13); M6 multi-person; external sensors; Android 112 handoff; automatic 112; images in alerts | §3, §13, §24 |

## M1 as built

- Face identity for one person (`gesture_control/face_id.py`): YuNet finds the face, SFace makes a
  128-number faceprint, compared by cosine with OpenCV's published threshold (0.363). A name needs
  two matching checks in a row and is kept while the face tracker still sees the face; it is let
  go 3 s after the face is gone. States: no face, checking, named, unknown, uncertain.
- The models are loaded per check (25–80 ms) and released, so they hold no memory between checks.
- Faceprints are kept in the login Keychain, passed to `security` on its input, never its command
  line. "Remember my face", "forget my face" and "who do you see" are exact commands.
- The Person record is built now because the medical scene uses it: incidents carry the person,
  and an alert names someone only when Ruby is sure ("Someone at Rohan's computer may need help"
  otherwise). Measurement, Observation, Episode, Decision and Response are built in M2 and M3,
  where they are first used (`AGENTS.md`: no speculative abstractions).
- Other people (owner, 4 December 2026: his mother may be enrolled). An incident is about the
  person in view when it starts and stays about them when their face is lost; only a later
  confirmed name replaces someone unnamed. Their alert goes to their own list in the contacts
  file's `people`, or else the owner's, never to themselves. Alert and status wording carries
  no "he" or "his".

## B: detailed body tracking, before the scenario recordings (owner, 5 December 2026)

The owner put this before recording the scenario catalogue: "a much more detailed posture
recognition, body parts tracking and a detailed exoskeleton", to avoid mistakes and raise
accuracy. Today: the lite pose model, 12 of 33 points, about 8 times a second, 2D only, three
body measurements, no named posture, five face points drawn.

Measured on the owner's Mac (5 December, 150 live frames, off the cursor thread): lite 4.6 ms,
full 5.4 ms, heavy 11.8 ms per frame; each found the body in 148 of 150.

- **B1 Perception.** The heavy pose model, all 33 points with each one's visibility, and the 3D
  skeleton in metres (world landmarks), at about 15 per second. All raw, all recorded; older
  recordings still load. Body tracking stays on its own thread: it never slows the cursor.
- **B2 Measurements.** Each with a quality grade, missing when not seen: trunk angle and
  forward/back lean, neck (head to shoulders), shoulder elevation, elbow and knee angles, body
  centre, apparent height and their speed, left/right symmetry, hands near face or chest, and
  each hand tied to the body's wrist (person attribution).
- **B3 Postures.** Deterministic, with hysteresis and a written definition each: upright,
  slouched, leaning forward, head on desk, reclined, leaning sideways, standing, bent down, low
  or out of the chair, out of view. Postures are descriptions, never conclusions (§26).
- **B4 Exoskeleton.** The full skeleton; face contours (brows, eyes outline, lips, jaw); joint
  angles; each part coloured by how sure Ruby is (sure, unsure, not seen); the posture named;
  a detail key to switch levels.
- **B5 Proof.** A short posture set the owner records (each posture held, plus the moves
  between them); a posture report like the lab report; the drop, lean and chin rules re-checked
  on the new measurements. Then back to the scenario catalogue.

**B as built (5 December 2026).**
- B1 (f899950): heavy model, 33 points, the 3D skeleton, 14.9 readings a second, the app still at
  29.7 fps. Recordings are about twice as large (about 3 MB a minute).
- B2 (1990acc): from the picture, in shoulder-widths, the head's height above the shoulders (0.65
  live on the owner, steady) and its offset, and the shoulder span; from the 3D skeleton, neck
  and trunk angles, elbow and knee angles, wrists to nose and chest. Each hand tied to the
  body's wrist within 0.6 shoulder-widths, from 4754 hand frames of the owner's takes. Not yet:
  a quality grade per measurement, symmetry, speeds beyond the shoulders'. At a desk with the
  hips out of view the model's 3D neck angles read 55 to 65 degrees sitting upright, so the
  picture measurements are likely the ones B3 uses; the posture set decides.
- B4 (7e7a707): the x key. Face contours were left out: the head reading keeps five face
  points, and drawing contours would mean recording about 130 more a frame for nothing a rule
  reads. The posture name is drawn once B3 exists.
- B5 started: `gesture_control/posture_report.py` and the posture commands P01 to P12. B3's
  definitions wait for the owner's posture takes, as every threshold waits for recordings.

**B6: the person's own body (owner, 5 December 2026).** "The body size, width, the shape, the
outlines, because I will be different than person B."
- The pose model's body mask, traced as an outline (about 37 points, never the mask or the
  picture), recorded with each body reading: 11.8 ms becomes 14 ms on the body thread, the app
  stays at 29.8 fps, recordings grow to about 3 KB a frame (about 5.5 MB a minute).
- Shape, in shoulder-widths: the silhouette's width at the ears, the neck and the chest, measured
  around the body's middle so a hand raised beside the head is not counted (the first live take
  showed it was); the top of the head above the shoulders. Size, from the 3D skeleton: shoulder,
  hip and ear widths, torso, upper arms, forearms, thighs and shins. Metres are the model's
  estimate; the proportions are more the person's own.
- A body profile per enrolled person (`body_profile.py`): learned only while the person is named
  and the shoulders and ears are sure; middle value and range of each size; in the Keychain,
  encrypted, one item per person; saved every 5 minutes and at quit; "forget my face" deletes
  it too. A visitor gets none. First live take on the owner: shoulders 0.33 m, upper arm 0.19 m,
  forearm 0.18 m, ears 0.16 m apart, head top 1.01 shoulder-widths above the shoulders.
- Not yet: using the profile. Telling one person from another by body, or reading a posture
  against the person's own upright, each waits for recordings (person B's included) that show
  it works.

**B3 as built (5 December 2026).** From the owner's posture takes P01 to P11, checked on P12:
sitting, head low, leaning left, leaning right, up, out of view, each with one written rule
(`emergency/posture.py`) and a 1 s hold. Slouched, reclined and low in the chair are not
yet told from sitting, standing not from bent down, leaning forward not from head on the desk:
`docs/experiments/2026-12-05-named-postures.md` says why. Postures are shown in the lab and the
detailed view; no rule acts on them yet, and the lab report is unchanged. The owner's body
profile learned from the set: 3183 readings, shoulders 0.32 m, upper arm 0.23, forearm 0.20,
torso 0.47.

**B7: who is in the frame, with the body (owner, 5 December 2026).** "I want Ruby to actually
start recognising whoever is in the frame in real time." Built ahead of M5/M6, within the
identity rules: nobody is named from a body.
- Keeping a name while the face is hidden (`continuity.py`). The body seen with the face (the
  pose nose within half a shoulder-width of the face nose) is followed until both shoulders are
  out of view for more than 2.5 s; while it holds, the confirmed name stays, marked "face hidden,
  followed by body". Before, a name went 1 s after the face. Replayed on the owner's takes, the
  name was kept while the face was hidden: P04 head on desk 7.7 of 7.8 s (3.4 before), P08
  standing 15.6 of 15.6 (1.0), P09 bent to the floor 32.4 of 35.9 (2.0), P12 27.7 of 27.7 (3.0);
  P11, walking away, let it go 2.5 s after the shoulders left. The RW01 takes predate the nose
  point and cannot be replayed for this: they are re-recorded with the catalogue. The incident,
  the medical layer and the body profile keep the person while the name holds.
- The wake look and "who do you see": with no face but a body, "someone whose face I can't see"
  and the posture, instead of nobody. The theme still needs the owner's face.
- Not yet: naming someone from the body alone (needs a second person's takes), and more than one
  person (M6).

**H1: a health profile per person (owner, 5 December 2026).** "An elder person will have a
greater risk than a younger person." Built:
- `health_profile.py`: a local form, question by question, in Terminal: date of birth,
  conditions (heart, stroke, epilepsy, diabetes with or without insulin, lungs, a recent fall,
  blood thinner) and others in words, medicines, allergies, doctor, blood group, hospital, needs,
  notes for responders, and which parts may go in an alert. Only for someone whose face Ruby
  knows, only with their agreement; kept in the Keychain, deleted with their face or on
  withdrawing agreement. "Ruby, update my health profile" opens it for whoever she recognises.
- `risk.py`, fixed rules: 65 or over, or a listed condition matching what was noticed, gives the
  same steps sooner (10 / 20 / 30 s instead of 20 / 35 / 45 s); the card gains steps (blood
  thinner, insulin, allergies, a child); the alert carries the shared parts. Only ever more
  careful. Nobody unnamed, and nobody reported about, gets a profile.
- Ruby's conversation model is told the shared parts only while an incident is open.
- The profile card (owner, 5 December 2026): every day it shows who, how sure (face or body),
  posture, "Health profile: on file / none" and "Watch: on", never the profile itself. During an
  incident it turns orange, shows where it stands ("Asked 12 s ago. Alert in 18 s."), even with
  every layer off, and shows the shared parts on that person's own card only. The "health details"
  layer (m in the layer menu, or "Ruby, hide health details") hides them; it is off in the demo,
  scan, hologram and model presets. The alert to contacts is complete either way.
- Awaiting a doctor's review: the shorter waits, which conditions match which signs, the steps.
  The pose holds (how long a sign must last) are unchanged: shortening them needs recordings.

**F: more of the person and the room (owner, 5 December 2026).** "Can we map out even more stuff
about the person and also the surroundings?" Built one by one; all measurements, none acted on.
- F1 the face in detail, medical layer only: the outlines of face, lips, eyes, brows and irises
  (136 of 478 points) and the 52 expression scores, at no cost; how open each eye and the mouth
  are, and how level the mouth is against the eyes (the face-symmetry groundwork for M5). The
  control path still may not read eyes or expressions (tests/test_head.py).
- F2 how light the picture is, on every frame: so "too dark to see" can be told from "nobody
  there" once a recording in the dark sets the level.
- F3 people and things: MediaPipe's object detector twice a second on its own thread; how many
  people, which things, which are in a hand. Low sightings happen ("spoon" at 0.3): a rule sets
  its own level from recordings.
- F4 breathing movement and F5 activity, built and held back (BREATHING_PROVEN, ACTIVITY_PROVEN):
  shown in the lab marked unproven, read by nothing else, until the proof takes B01 to B05 and
  A01 to A03 (`gesture_control/proof_report.py`) show they work. The posture takes could not:
  each was too short and full of moving into position. Breathing never says "not breathing";
  activity never counts an unseen second as still.
- Not built: heart rate from skin colour (unreliable with a webcam; later, if at all).

**C: camera setup and distance** (owner, 5 December 2026), when an external camera arrives:
measure how large the person is in the picture and say which features work from there; use a
higher-resolution camera by cutting out the person for the face and hand models; enrol faces
with that camera; record the key scenarios where it will sit.

## The drop rule (owner, 5 December 2026)

RW01 (falling forward onto folded arms) was invisible: the chin-down rule needs the face, and
the face vanishes. The owner's takes showed what stays visible: the shoulders fall sharply as
the face goes, then stay down. `emergency/drop.py` watches that from raw body landmarks,
in the person's own shoulder-widths so distance from the camera does not change it. Falls
dropped 0.45–0.73 widths, a slow nap 0.22; the trigger is 0.35 (DROP_WIDTHS). Held 3 s, it
opens a check-in: "You went down suddenly. Are you okay?" A visible face or shoulders back up
end it. Lab only until promoted. On the owner's takes: rw01-3 now alerts at 74.7 s; the nap
does not trigger it; rw01-2's three drops each opened a check-in that ended when he sat up
within 30 s. Provisional: more naps (D02) and bending down (D04) are needed.

## Rules read only their own view (owner, 6 December 2026)

Every pose rule above was set from the front; from the Kreo on his right, a forward fall raised
"lean" and no "drop" (docs/experiments/2026-12-06-side-view.md). Each camera's place is now his
to say, and lean, collapse, chin up, arms raised, drop, posture and the silent signs read only a
camera placed in front: through any other, or an unplaced one, they are unavailable, never a
reading. "Ruby, calibrate the cameras" reads his posture from his own upright on that camera.
Side-view rules wait for side recordings. "Ruby, track my body on both cameras" gives the camera
with gesture control its own pose model, off by default, and the rules then read the camera placed
in front. Details: docs/cameras/PLAN.md, C7.

## Faces: more than one look (owner, 4 December 2026)

Remembering a face again adds a look instead of replacing the first. A look is the 8
faceprints of one "remember"; each is its own Keychain item ("Amma", "Amma#2"...) because
`security -i` takes only about one look per item. Up to `ENROL_LOOKS` (6) are kept per person,
the oldest giving way to the newest. Faces saved before this load unchanged. "Forget" deletes
every look. Photos were considered and not built: the Mac's own camera, in different light,
matches what Ruby sees better than phone photos.

## M4 as built: the lab runner and the gate

- `emergency/scenarios.py`: the catalogue. Every RW, HS, D and E scenario of SCENARIOS.md,
  "NORMAL" for hours of ordinary use, and the owner's S0–S19 with the scope's revised reading
  (§21: observations, never emergencies). Each has its expected result with nobody answering:
  OBS (no check-in), CHECK (check-in, nothing sent) or E-SIM (simulated alert), and the rule
  that should catch it. Voice scenarios are tested in tests/, not replayed.
- `emergency/medical.py`: the medical engine for one frame, now shared by the live app and
  the runner, so the lab tests exactly what production runs.
- `emergency/lab_runner.py` (removed 12 December 2026, kept at the tag
  `product-baseline-2026-12-12`) replays every recording whose `--label` is a catalogue ID, in
  the lab scene with a sender that cannot reach the network, and writes
  `recordings/medical-lab-report.md`: each run against its expectation, then per rule the
  emergencies caught, hours of ordinary life, false check-ins and their rate per hour (§30).
- The gate: `PROMOTED_RULES` in config, empty. A pose rule or "signs" acts in the medical layer
  only once the owner lists it there after reading the report. The bar
  (`GATE_FALSE_CHECKINS_PER_HOUR`) is not set: the owner sets it from the first reports
  (decision 10).
- Known gaps the report will show: RW02 (faint backward) and RW04 (fall to the floor) have no
  camera rule yet; S1/S2 and D01 (chin down while reading) look like RW05 to today's collapse
  rule, which only measures how long a pose lasts, not how fast it began.
- Nothing is skipped (owner, 5 December 2026). A recording also saves what Ruby heard during a
  watching session, as words ("report chest:self", "okay", "help", "confirm"), never audio; the
  runner hands each to the scene at the moment it was heard. So the spoken scenarios (RW08,
  RW10–13, RW18–20, S19) and the ones about speech that is not his (RW16, RW17, D22, E08) are
  recorded and scored like the rest, with a URGENT result for a card opened and nothing sent,
  and "reports" scored as a rule of its own (always on). RW02 and RW04 are recorded too: the
  report lists them as emergencies no rule catches yet. E04–E06, E09 and E10 are about the Mac,
  not the camera: the report lists them as checks done live by hand.
- Checked on the owner's real sessions of 4 December: about 5 minutes of gesture control replay
  with no check-in.

## M3d as built: staying on, and saying when not

- While a watching vertical runs, `caffeinate -i -w <pid>` stops idle sleep (E04). It ends with the
  session, even after a crash. Closing the lid still sleeps the Mac; the README says so.
- When the camera stops, the session ends (`CAMERA_GIVE_UP_S`) and Ruby says "The camera stopped,
  so the medical layer has stopped. I'm not watching over you." (E03, E10).
- Ruby's conversation is told "alert sent; delivery not confirmed", never "delivered": WhatsApp
  automation cannot confirm delivery (§24).
- Not in M3: delivery receipts and acknowledgements need a channel that reports them; per-person
  incidents beyond one person wait for M6.

## M3c as built: silent signs

- `emergency/hand_signs.py` reads hand shapes from the raw 2D landmarks: open (spread),
  tucked palm, tucked fist, thumbs up, fist. The thumb tells the Signal for Help (thumb inside)
  from Wispr Flow's fist (thumb outside) and a click (thumb to index).
- Signal for Help: tucked palm then tucked fist, each 0.3 s, the fist within 2 s. Once asks again;
  a second within 30 s sends; during a check-in or urgent report, once sends.
- Held open palm: spread, level with the face (from the face tracker; no face, no sign), still,
  5 s warns, 3 s more sends; lowering it cancels. During a check-in or urgent report the warning
  sends at once: Ruby has already asked.
- Thumbs up held 1 s answers a pose check-in. It never dismisses a reported symptom.
- **Lab only.** The shapes and times are unvalidated first settings (`SIGN_*`, `SOS_PALM_*`).
  They reach production after the owner's recordings pass HS01–HS09 and D23–D26 (M4). Known
  risk to measure there: an open cursor hand held still at face height in combined mode.

## M3b as built: no answer

- With no answer, Ruby asks again at 20 s, says at 35 s that she will message contacts in 10 s
  ("Say I'm okay to stop me"), and sends at 45 s (decision 8; `CHECKIN_*` in config). This
  replaces the lab's old 6 s pose hold and 15 s out-of-view send.
- It runs for pose check-ins (the lab only, until they pass M4). A reported symptom has its own
  shorter wait (M3a).
- Leaving the camera neither cancels nor hurries it: out of view is not an answer (§31 rule 8).
  Moving is not an answer either (owner, 8 December 2026): a pose check-in ends only on an answer
  or once the person is back to normal for RECOVER_S (face in view, sitting or standing, the sign
  gone). Until then, leaving the pose for 1 s cancelled it (docs/experiments/two_camera_takes.md).
- The alert says what happened without concluding anything: "They stayed like that and did not
  answer", "They then left the camera and did not answer", or for a report "They did not answer
  when I asked again".

## M3a as built: reports and guidance

- `gesture_control/cards.py`: seven guidance cards (possible stroke signs, chest pain, breathing,
  choking, seizure, someone not responding, fall). Each starts with calling 112, names its public
  source and revision date, and is marked "Awaiting medical review" (§25). Nothing promises that
  help is coming.
- Reports are matched locally and exactly, about oneself ("my chest hurts") or someone else ("my
  father collapsed", only for pronouns and family words, so "the app is not responding" is not
  one). A denial or a what-if before the words cancels them (§23). Ruby speaks the card at once,
  with no model and no camera, whether or not a session runs.
- In the medical layer and combined mode a report opens an urgent incident (§22 state 3): the
  card stays on screen and Ruby says she will message the emergency contacts in URGENT_SEND_S
  (10 s) unless they say "I'm okay", and then does. Someone who just said they can't breathe is
  not asked to speak a command (owner, 9 December 2026). "I need help", "send the alert", the
  Signal for Help or a raised open palm send at once. Until then a report waited for "send the
  alert", asked again at 20 s and sent at 45 s. A camera reading never ends it; "I'm okay" ends it with
  "If it comes back or gets worse, call 112" (§31 rule 6).
- An alert about someone else says "Someone near Rohan's computer may need help".
- The alert never waits for the map: the position is used as soon as it is known and the hospital
  when its lookup has finished. The 8 s wait on the camera thread is gone (§24).

## M2 as built

- `emergency/observations.py`. A **Measurement** is one quantity from one frame with its
  unit and grade: Q0 unavailable, Q1 in view but unreadable, Q2 relative (camera landmarks). Q3
  and Q4 are never assigned; nothing is calibrated or validated (§7).
- An **Observation** follows one sign: chin down, hands still, both hands moving fast, both arms
  up, shoulders tilted. States: not evaluated, clear, observed, ended, missing; each keeps when
  it was last observed (§4). No hand in view is "missing", never "hands still" (§31 rule 3).
  Losing the view closes a sign as "unknown", not "still active" (T09, T12).
- Hysteresis: each sign has an enter and an exit threshold (T13). The enter values are the
  lab's, unchanged; the exit values are first settings, to be checked on recordings in M4.
- History: ten minutes of intervals; a different confirmed person starts a clean one (rule 2).
  Relations between intervals: simultaneous, precedes, follows (§5).
- Each check-in and help request is logged with its **evidence**: every sign of the last 60 s,
  how it stands to the sign that started the check, and which ended or became unmeasurable
  (§27). A chin-down alert with no hand in view now says "Their hands were not in view" instead
  of claiming they were still.
- The production overlay shows what is observed now, what ended in the last minute, and which
  regions cannot be measured.
- Not yet: *repeats*, *escalates*, *recovers* and *contradicts* (§5) need episodes (M3) and
  baselines (M5), and are built there. Nothing in production acts on these observations yet;
  the rules that will are M3, after the lab passes them (M4).

## M0 in detail

- `Vertical.LAB` ("open the lab", "open the labs") is its own session. The cursor stays still.
  It runs today's full scene: pose check-ins, escalation and the sent note, against a sender
  that cannot reach the network (`SimulatedSender`). The real sender also refuses any lab
  incident, so a lab alert cannot leave the Mac by either path.
- `Vertical.MEDICAL` is production. In M0 no pose rule has passed the lab, so poses are shown as
  observations and Ruby does not check in on them. "I need help" and "send the alert" work.
- Combined mode runs the production medical layer beside gesture control. Before M0 it watched
  nothing, and "I need help" there got the "I can't call anyone" line.
- Stopping one part leaves the other running: "stop gesture control" in combined mode keeps the
  medical layer; "stop the medical layer" in combined mode keeps gesture control. Alone, each
  closes the session. "Close the lab" closes the lab.
- A switch that would leave an open production incident is refused until he says he is okay.
- Alert wording: no claim that he "is not able to respond"; the follow-up no longer tells
  contacts there is no need to call 112 (§21, S19).
