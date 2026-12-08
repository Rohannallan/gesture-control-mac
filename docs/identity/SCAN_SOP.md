# Body scan: standard operating procedure (draft, 8 December 2026)

The owner asked for a proper procedure (8 December 2026): "Lets focus on making this a full proof
process that Ruby cannot miss and doesn't do any mistakes", and "I should not require Ruby to
conduct a body scan." This replaces the step list in MEASURE_PLAN.md as the way a scan is run.
The measuring itself (whole-body scale, lines found on the outline, depths from the side) stays.

## 1. What "foolproof" means here

A camera cannot promise a perfect number. The procedure promises something checkable instead:

1. **Nothing wrong is saved silently.** Every size is either accepted, with the evidence that
   accepted it, or refused with the reason. A size that fails any rule is never written as a
   measurement.
2. **The same steps every time.** Fixed stations, fixed entry and exit rules, in a fixed order.
   Nothing depends on what Ruby, or anyone, decides to say.
3. **Every result can be traced.** Each scan is recorded (landmarks and outlines, never video) and
   can be replayed through the same code; the note says which frames each size came from.
4. **The procedure is proven before it is trusted.** Section 9.

## 2. Who runs it

The **scan engine** runs the procedure. It does not need Ruby, a microphone or a network.

- **Without Ruby:** `python -m gesture_control --body-scan NAME`. The Kreo's picture fills the
  screen with the current station, its instruction in large text, a checklist that ticks itself,
  and a bar for each size. Keys: Space to confirm, R to redo the station, Esc to stop and keep what
  was accepted. Short tones mark "accepted" and "problem", so the screen need not be watched.
- **With Ruby:** "Ruby, do a body scan" starts the same engine. She reads the same instruction
  lines aloud, word for word, and nothing else. "Ruby, stop" quiets her; the screen goes on.

Both read one list of stations and one list of messages, so they cannot drift apart.

- **From phone photos (owner, 8 December 2026):** photos from a phone's main back camera (not the
  0.5x lens), AirDropped to a folder on the Mac and read with
  `python -m gesture_control --body-scan NAME --photos FOLDER`. Three front and three side photos in
  the A-pose stand in for the camera's still frames; a second set is the second pass. The same
  engine, the same per-size checks, the same review. The photos get the same face check, are read
  on the Mac only, and are never sent anywhere. Photos are for the body profile; the medical
  layer's movement measures still need live video.

## 3. Before the scan: the set-up checklist

The engine checks every item it can measure and will not start the first station until each is
green. The items it cannot measure, the person confirms once with Space.

| # | Item | Checked by | Rule |
| - | ---- | ---------- | ---- |
| C1 | Who is scanned | Face check (Kreo, or the Mac's camera with one person in each view) | Named, enrolled person. A visitor gets no scan. |
| C2 | Height on record | Body profile | Told height. Without one, the iris sets the scale (§4a) and the result says so. |
| C3 | Tape measurements on record | Body profile | Optional. Without them no size can be "verified" (§6). |
| C4 | Camera | Kreo found by name | Present, picture upright (turned if on its side), not the cursor camera. |
| C5 | Camera level | Picture of the room before he steps in | Floor-to-wall line or door frame within 2 degrees. (Rule to be set from a recording.) |
| C6 | Light | Brightness and contrast of the picture | Within the range where the outline holds (to be set from recordings). |
| C7 | One person | Object detector, Kreo and Mac | Exactly one person in every open camera's view. |
| C8 | Standing place | Outline height in the picture | The screen moves him nearer or further until head and soles sit inside the margin with the body filling at least 80% of the picture's height. No floor marks (owner). |
| C9 | Framing margin | Outline | Head and soles at least 5% inside the picture, for 2 s. |
| C10 | Clothing | Person confirms | Close-fitting, shoes off, hair flat or tied. |

C9 is the one that failed most on 8 December: of 8,095 Kreo frames, about 3,000 were refused because
the head or the feet sat within 2 pixels of the edge, flickering in and out. With a 5% margin and
the screen guiding him to the place where the margin holds, he is inside the picture or clearly
not.

## 4. The stations

Each station has an instruction, entry conditions, what it measures, and an exit rule. A station
ends when its exit rule holds, or the person skips (R redoes it, Esc stops the scan). So that one
size cannot hold the scan for ever, a size that has not settled SCAN_STUCK_S (45 s) after the last
one did is given up, with the reason it was refused most, and is reported as not measured.

**S1. Scale (A-pose, facing the Kreo).** Head to soles in view with the margin. The told height
over the outline's height gives centimetres per pixel at the marks. Exit: 30 still frames whose
scale agrees within 0.5%.
**S1b. Iris (every scan, a cross-check).** The scale from the irises (§4a) at the same moment as
S1. Once his own iris size is known, the two scales must agree within 2% or S1 is repeated.

**S2. Front (A-pose, facing the Kreo).** Every size is a standalone job (§5). The scale from S1
holds while the shoulders' pixel span stays within 1% of S1's: he has not moved nearer or further.
Exit: every front size accepted or refused.

**S3. Side (left side to the Kreo, same place, same pose).** Depths at the heights the front found,
and the head's and neck's depths. The views are not compared to accept or refuse anything: the pose
model puts the hip joints 4.5% and the shoulders up to 3.2% higher side on, and each picture has its
own scale, so the comparison protects no size (docs/experiments/2026-12-08-scan-view-agreement.md).
The shoulder gap is written in the note as information. Exit: every side size settled or given up.

**S4. Close-ups (optional, only for sizes still not accepted).** He stands nearer the camera so
the part fills the picture, his face still in view. Each close-up is scaled by his irises (§4a),
at the face's distance: a part well in front of or behind the face is refused, not guessed.

**S5. Second pass.** S1-S3 again after he steps out of view and back (owner: always two passes). A size is kept only if the
two passes agree (§6). This is how laser scanners meet ISO 20685: repeated measurements.

**S6. Review.** Every size on screen with its value, both passes, and its status. Nothing is saved
until the person presses Space (or says "Ruby, save the scan"). Esc discards.

### 4a. Scale without a marker

A single ordinary camera cannot tell size from distance: a big thing far away and a small thing
near look the same. Every scanning system gets the scale from something: a depth sensor (an
iPhone's Face ID camera or LiDAR, a Kinect), a size it knows, or a body model's guess from typical
proportions, which is enough for S, M or L but not for a centimetre. The Kreo and the Mac's camera
have no depth sensor, so the scan uses sizes it knows, all on his own body:

- **His height**, for pictures of the whole body (S1-S3).
- **His irises**, for pictures with his face (S1b, S4). The iris is about 11.7 mm across in
  adults, varying by a few per cent from person to person; MediaPipe's own iris model uses it to
  find distance, and the face model already gives the iris points. For the owner, his own iris is
  measured once against his height over many frames, then used instead of the average.
- **The printed marker** is never required. It stays for someone with no told height whose face
  the camera cannot see closely enough.

Each station shows one instruction at a time and changes it only when the problem changes. A
problem is shown only after it has held for 1 s, so a flicker does not become an instruction.

## 5. One size, one job

Each size has its own entry rule, the parts of the body it needs and nothing else:

| Size | Needs in view | Refused when |
| ---- | ------------- | ------------ |
| Shoulder width, hip joint width, torso | Shoulders and hips | Shoulders not level (camera or person tilted) |
| Arm lengths | Shoulder, elbow, wrist of each arm | Arm bent past 20 degrees |
| Leg lengths | Hip, knee, ankle | Knee bent |
| Head, neck width | Head to shoulders | Hand near the head |
| Chest, waist, hip widths | Torso outline clear of the arms | An arm touches the torso at that line |
| Thigh, calf widths | Each leg its own stretch of outline | Legs touch |
| Depths | Side outline at the front's line height | Arm in front of the body at that height |
| Foot | Side outline 0.5-2 cm above the soles | Feet cut off |

A size collects its own readings. It is **settled** when its newest 30 readings lie within 2% of
their middle (1 cm for widths under 50 cm). A head cut off does not stop the waist; legs together
do not stop the shoulders.

## 6. When a size is accepted

A size goes through every check below, in order. The first one it fails decides its status.

1. Settled in the pass (§5).
2. Inside the adult range for the told height (body_check.py).
3. In proportion: thigh narrower than hips, calf than thigh, both sides of the body within 5%.
4. Both passes agree: lengths within 1%, widths and depths within 1 cm, circumferences 2 cm.
5. Within its target of the tape, where a tape value exists (MEASURE_PLAN.md, M6).

| Status | Meaning | Saved as |
| ------ | ------- | -------- |
| Verified | Passed 1-5 | `<size>_cm` |
| Consistent | Passed 1-4, no tape value | `<size>_cm`, marked "not checked against the tape" |
| Doubtful | Failed 2, 3, 4 or 5 | `doubtful_<size>_cm`, never read by the medical layer |
| Not measured | Never settled | Nothing; the review says why |

## 7. Known failures and what the engine does

From the scans of 8 December 2026 (recordings/gesture-20261208-205915-261202, replayed):

| Failure | How it is detected | What happens |
| ------- | ------------------ | ------------ |
| Head or feet at the edge, flickering | Margin rule C9 | "Step back half a step" until clearly inside |
| Picture still on its side | Body axis more than 30 degrees off vertical | Turned; never measured sideways (about 1,000 sideways frames passed as a "side view" on 8 Dec) |
| Joints placed differently side on | Measured: hips 4.5%, shoulders up to 3.2% between views | The views are not compared (§4, S3) |
| Loose clothing (waist width equal to chest) | Proportion check 3, and the tape | Doubtful, and C10 asked again next time |
| Foot from the heel and toe points (19 cm) | Range check 2 | Foot from the side outline instead. On the Kreo it read 21-23 cm frame to frame, never within 1 cm: not measured rather than guessed |
| Hair in the head depth (26 cm) | Range check 2 | Doubtful; hair flat (C10) |
| A second person walks in | C7, every frame | Station pauses, says why, resumes |
| He moves between stations | Shoulder pixel span against S1 | Back to S1 |
| Camera knocked | Room picture against C5 | Back to the checklist |

## 8. Records

- Every scan is a recording: the Kreo's landmarks and outlines, the station and status of every
  frame. It can be replayed: `python -m gesture_control.body_scan --replay FOLDER`.
- **Scan pictures (owner, 8 December 2026):** while a scan runs, it keeps a few chosen still
  frames: the steadiest ones each size was settled from, in each pass and each station, and the
  phone photos in photo mode. They are for the per-size checks and for testing tools that need
  pictures (Sapiens, Depth Pro). They stay in one folder on the Mac, are never sent anywhere,
  and are never written into the recording or the Family note.
- **They are deleted when the scan is done:** once the sizes are saved to the profile and the
  measured figure (the 3D body the medical layer and the screen draw from the profile) has been
  redrawn from them. They are deleted too when the scan is discarded (Esc at the review) or
  stopped, and any left by a scan that crashed are deleted at the next start. The landmark
  recording stays, so a scan can still be replayed without the pictures.
- The Family note gets the review table: each size, both passes, status, and the reason for any
  doubtful or missing size.
- The profile keeps verified and consistent sizes, and doubtful ones apart, replacing the last scan.

## 9. Proving the procedure

Before the scan's sizes are used by anything else:

1. Five scans of the owner on different days, with his tape measurements.
2. Repeatability: the same size across the five scans. Target: inside the §6 pass-to-pass limits.
3. Accuracy: each size against the tape. Target: MEASURE_PLAN.md M6.
4. A size that misses either target stays "doubtful" for everyone until a change fixes it, and the
   change is shown on the same recordings (AGENTS.md: evidence before a rule is kept).
5. Each recorded failure in §7 becomes a replay test.

## 10. Building it

1. **P1 Engine.** Stations, per-size jobs, the acceptance chain, two passes, records, replay. Ruby
   and the screen are left out; tested on the 8 December recordings and the drawn body.
   **Built 8 December 2026** (body_measure.py, body_check.py, body_scan.py, scan_pictures.py). Until
   P2 and P3 the review (S6) is automatic: a finished scan is saved, a stopped one saves nothing and
   leaves the last scan as it was. Not yet: the iris (S1b, S4), the set-up checklist's camera-level,
   light and one-person items (C5-C7), and the per-frame station record (replay recomputes it).
   Replaying the 8 December scan: the front finished 16 s after he stood in place (it never did
   before), the side 74 s later; the foot was given up as unsteady.
2. **P2 Screen and photos.** `--body-scan NAME`: the full-screen guide, checklist, bars, keys,
   tones; `--photos FOLDER` for phone photos.
3. **P3 Ruby.** The same engine started by voice, its lines read aloud, "save the scan".
4. **P4 Proof.** Section 9, with the owner.

## Tools considered (8 December 2026)

Searched for anything better to build on. Local only (AGENTS.md), so no cloud measuring services.

| Tool | What it is | Reported accuracy | Verdict |
| ---- | ---------- | ----------------- | ------- |
| SHAPY (CVPR 2022, open) | Body model fitted from one photo | Chest 5.9, waist 8.5, hips 5.4 cm (HBW validation) | Worse than our target; not adopted |
| Focused body model (CVPR 2025) | SMPLer-X with a measurement head | Chest about 3.3 cm (secondary source) | Still above 2 cm; a possible second opinion later (S5) |
| SMPLify-X from one photo | Model fitting | 6.7-8.3% on six people (thesis) | Not adopted |
| Meta Sapiens / Sapiens2 | Human body-part segmentation (29 parts), depth, normals, high resolution | Segmentation, not measurement | **Candidate**: a sharper outline that knows arm from torso and leg from leg, our weakest step. Runs locally in PyTorch on chosen still frames, off the camera loop. Licence to check (non-commercial weights) |
| Apple Depth Pro | Metric depth from one picture | Not reported for people | **Candidate to test**: a third check of the scale, and of whether a close-up part is as far as the face |
| iPhone LiDAR / Face ID depth | Real depth hardware | One-volunteer study: excellent repeatability; no large tape validation | Needs Swift and Apple frameworks, which AGENTS.md rules out; not now |
| Smartphone body apps | Photogrammetry and models | Waist and hip differ from the tape on average | The tape stays the reference |

Every candidate is kept only if a recorded scan shows it beats the current method against the tape.
Testing Sapiens or Depth Pro needs still pictures: a scan keeps its chosen frames until it is
done (§8, owner, 8 December 2026). To compare a tool with the current method, the tool runs on
those frames during the scan, and both results go into the landmark recording.

## Owner's decisions (8 December 2026)

- Always two passes; a size is kept only if both agree.
- No floor marks; the screen guides him to the right distance each time.
- Without Ruby: the screen and tones.
- The close-up station is in, for sizes the full-body views could not settle.
- The marker is not required ("is marker really required?"): his height and his irises are the
  scale; the marker stays optional for others.
- Photo mode: phone photos read by the same engine.
- Scan pictures are kept only until the scan is done and the measured figure is updated, then
  deleted (§8).
