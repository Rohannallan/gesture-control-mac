# Knowing a person: face, voice and body

Owner, 7 December 2026: face recognition starts with "remember my face", voice with "remember my
voice". Ruby also needs a body scan that she starts and guides, recording a person's proportions
from every camera (the Mac's camera in front, the Kreo to the side). Each signal can recognise a
person alone; over time Ruby combines them to be sure. Requests are understood in any words, and
any of them can start mid-session.

## Decided (owner, 7 December 2026)

1. **Authority.** Only the owner (Rohan), by default. Someone else gets the same authority only when
   he grants it; until then actions stay his. Actions are recognised by face, body and, above all,
   voice.
2. **Registering.** Both ways: he asks Ruby to register someone, or the person says "remember me".
   Registering gives a person recognition, never authority.
3. **"Do a facial recognition"** means run it and remember the person. "Who is this?" only looks.
   The same for voice and for a body scan.
4. **Cameras.** The Mac's camera faces him; the Kreo stands to a side. Ruby guides the person, and
   tells him to raise or lower a camera when a part of the body is out of view.
5. **Family tree.** The Obsidian vault's `Family` tree has a note for each person. A body scan writes
   into that person's note (see the open question on syncing).
6. **Per person.** Medical baselines per person; gesture control follows only his hands; each person
   treated in their own way, English by default.
7. **Later.** The mirror and other devices are parked. Commercial use is not near.

## What the rules already require

- Face, voice and body templates stay on the Mac, in the Keychain, only for people who registered,
  and are deletable. They never go to Aevron or OpenAI.
- Combining is a written, deterministic rule, not a learned model, and an uncertain answer is said
  as uncertain.
- The two cameras are not fused into one 3D picture. Each camera's measurements keep their source.
- Body proportions alone never name a person: many people share them. They support face and voice,
  and keep a name while the face is hidden.

## Phases

**I1. Requests in any words.** One understanding of "remember me", "do a facial recognition",
"register Nani", "scan my body", "learn her voice", "turn on face recognition", for face, voice and
body, for him or another person, mid-session. The words decide, as for the Mac actions. Registering
is open to anyone for themselves; authority is checked before anything that acts for him.

**I2. The guided body scan.** Ruby checks which cameras are on and where they are placed, then
guides: stand where the front camera sees head to feet; arms out to the sides; turn to the Kreo;
raise or lower a camera when a part is missing. She says what each camera still needs, keeps only
steady, clearly seen readings, and finishes with what was measured and what was not. Each camera's
readings keep their own record; the person's profile is built from both.

**I3. One record per person.** Face, voice and body for each registered person, in the Keychain,
with a summary in that person's note in the `Family` tree.

**I4. Combining.** A written rule: face and voice name the same person, sure; one names them and the
others say nothing, likely; they disagree, uncertain. Body keeps a name while the face is hidden.
A profile learns more of a person only when two signals already agree it is them, so a wrong match
cannot slowly turn one person into another.

**I5. Using it.** The controller state says who is speaking and who is in view. Actions wait for the
owner, or someone he granted. Needs voice thresholds from recordings first (docs/voice/PLAN.md, V2).

## Answered (owner, 7 December 2026)

1. **Syncing.** Write everything into the person's note in the `Family` tree, sizes included, even
   though the vault may sync. The Keychain keeps its own copy for recognition.
2. **The cameras split the job by turns.** No camera names anyone from another camera's face. The scan
   is in steps: facing the Mac's camera, it confirms the face and measures the front while the Kreo
   measures the side; then facing the Kreo, the Kreo confirms the face itself and measures the front
   while the Mac's camera measures the other side. Between turns each camera keeps the name by
   following the body (`continuity.py`), and a reading counts only while that chain holds. So the rule
   "only a confirmed face links the two views" stays as it is.
3. **Granting authority** happens only by his voice, with no other way (not his face, not typing, not
   another person). After he asks, Ruby confirms with him before it takes effect, and he answers with
   his own words for it. Taking it back is the same.

## Built (8 December 2026)

- **I1** (`identity_ask.py`): face, voice and body requests in any words, for the speaker, a named
  person, or someone unnamed (Ruby asks the name). "Who is this" only looks. "Remember me" with no
  name now takes the name of the person in view, or the owner's only while his face is not yet
  known; a visitor is asked for their name instead of being learnt as him. A face being learnt
  never keeps a look that matches someone else already enrolled.
- **I2** (`body_scan.py`, `body_measure.py`, `scale.py`): the guided scan of the whole body. Owner,
  8 December 2026: no time limit, since moving the cameras may take several tries; one step at a
  time, from the head down; Ruby does not move on until the camera faced has steady readings for
  every size of the step (SCAN_READINGS readings within SCAN_SPREAD), then says what she got, in
  centimetres, and what comes next. He has two cameras and neither sees him from head to feet at
  once, so the scan starts at the head and he moves the camera down, keeping it level: head; neck
  and shoulders; arms with the arm span; chest, waist and hips; legs, to the soles; then side
  on, from the legs back up, the depths, so head, neck, chest, waist, hips and thigh also get a
  circumference (an ellipse around width and depth). Each picture measures in a unit it shows
  itself (shoulder spans, hip spans, torso or thigh lengths), and the pictures holding two units
  link them, so his height adds up from the head, the torso and the legs. The scale ("I am 5 feet
  10 so that should act as a reference"): once the legs are measured, the height he told Ruby ("my
  height is 178 centimetres", kept with his body profile) sets it; until then she says the sizes
  as the camera's own estimate, "about", and then says how far off it was. For someone whose height
  is not known, a printed ArUco marker (15 cm, held flat at the side; `python -m
  gesture_control.scale` writes the sheet) sets it first instead. With two cameras the person goes
  through it all facing the Mac's camera, then again facing the Kreo. Each camera counts a reading
  only while it has the name; within the scan a camera keeps it while being moved, if a shoulder or
  hip is back in view within SCAN_GAP_S and no other face was named there. Only "stop the scan"
  ends it early, keeping what was measured. Each step needs only what the camera sees from where
  it is, and the same advice is repeated only after SCAN_REPEAT_S. Every size goes into the Keychain profile as
  `<size>_cm` (the one record the 3D model, the lab and the medical layer read) and into the
  person's note in the `Family` tree, between `%% body-scan` markers, replacing the last scan. A
  person not in the tree gets no new note. The settings in `config.py` are first values.
- Not yet: forgetting a body scan by itself (forgetting the face forgets it), authority checks
  (I5), combining the three signals (I4).

  Replaced by docs/identity/MEASURE_PLAN.md (8 December 2026): whole body in each picture, front
  and side at once, checked against a tape measure.