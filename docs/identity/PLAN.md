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
- **I2** (`body_scan.py`, `body_measure.py`, `body_check.py`, `scale.py`): the guided scan of the
  whole body, rebuilt on 8 December 2026 to the method in docs/identity/MEASURE_PLAN.md (S1-S3).
  The first version measured each part close up and added the height up across pictures; its two
  cameras disagreed by 11%. Now the Kreo sees him from head to soles (turned upright in software
  when it stands on its side), from the front and then side on, in one A-pose; the Mac's camera
  on the desk cannot see his feet and only checks his face. His told height sets the scale inside
  each picture. Widths are read at lines found on the outline (below the armpits, the narrowest waist, the widest hips, below the
  crotch, the widest calf), depths at the same heights from the side. Since 8 December the scan
  follows docs/identity/SCAN_SOP.md: each size its own job, two passes, the views not compared
  (docs/experiments/2026-12-08-scan-view-agreement.md). Every size is checked against adult
  ranges and against his tape measure ("my waist is 86 centimetres"); a doubtful one is kept apart
  and never read as a measurement. No time limit; Ruby moves on only with steady readings, and
  only "stop the scan" ends it early. Each camera counts a reading only while it has the name (its
  own face, or a link), kept while moved within SCAN_GAP_S. Sizes go into the Keychain profile as
  `<size>_cm`, replacing the last scan's, and into the person's note in the `Family` tree with each
  size's check. A person not in the tree gets no new note. The settings in `config.py` are first
  values, to be set from scans against the tape.
- Not yet: forgetting a body scan by itself (forgetting the face forgets it), authority checks
  (I5), combining the three signals (I4).