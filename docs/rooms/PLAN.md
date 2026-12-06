# Rooms: Ruby watching over more than one person, one camera each

Owner's request, 6 December 2026: "using medical layer and labs on both cameras at the same time
and even more if we add multiple cameras in future. This will allow me to for example, put one
camera in my grandmother's room and I can also use my Mac, and if I can run medical layer or
labs on both at the same time, Ruby can then work for both of us."

This lifts the medical plan's "one person for now" (docs/medical/PLAN.md, decision 3) for people
in different rooms. Several people in the same picture (§13, §14, §18) stay delayed.

## Owner's decisions (6 December 2026)

1. **Her camera's link.** For now a USB camera plugged into this Mac (a long, powered cable if
   needed), because of the hardware there is. **Long term: over the home Wi-Fi**, from a small
   computer in her room (the same kind of satellite as the mirror's, docs/mirror/SCOPE.md).
   Home network only, never the internet. That needs its own rule in AGENTS.md when it is built.
2. **Who Ruby talks to: both.** When something is noticed in her room, Ruby checks in with her
   there, through a speaker and microphone in her room, and tells the owner on the Mac at the
   same moment.
3. **Languages.** English by default. Hindi and Telugu as well, chosen per person.

## What a room is

A **room** (a "watch post") is one camera with a name ("my desk", "grandmother's room") and
everything the medical layer keeps for the people seen through it:

- its own camera, read at the watching size (1080p) and never moving the cursor;
- its own hands, face and body models, so one room's picture never waits for another's;
- its own medical watch (observations, signs, the drop rule, posture, breathing, activity);
- its own lab scene and medical scene: its own check-ins, timings and incidents;
- its own identity check: who is in that room is decided from that camera only;
- later, its own speaker and microphone, and the language of the person there.

Gesture control is unchanged: one camera moves the cursor (AGENTS.md, Two cameras). The room with
the cursor's camera is still watched, from the same frames.

Rules that already apply and decide the design:
- Every measurement, observation and incident belongs to one person; one incident per event and
  per person; no global "current emergency" (AGENTS.md, V4 medical rules). Two rooms can each
  have an incident at the same time, and neither hides the other.
- Evidence is never merged across rooms. A person seen in one room is not "missing" from another.
- A camera that is missing, unplugged or dark is said, at once, by room name. A room that cannot
  see is "unavailable", never "fine".
- Lab alerts never leave the Mac, in any room. A room reaches production only after the lab's
  scenarios pass for it.

## What this is not

- Not a replacement for a medical alarm or a carer. It works only while the Mac is on and awake
  and the camera can see; Ruby says when it cannot.
- No diagnosis, in any room or language (§26).
- Her face and health profile are kept only if she agrees: enrolment, profile and consent are
  hers, entered with her (H1 rules). Without that she is "unknown" in her room: the room still
  notices observations and can alert the owner, but with no name or profile.

## Phases

R1 to R4 run in the lab first; R5 moves them to production.

| Phase | What it delivers | Done when |
|---|---|---|
| **R1 Rooms in the lab** | Every connected camera can be a room with a name; each room runs its own medical watch and lab scene at the same time. Ruby says which room ("Grandmother's room: ..."). The screen shows each room's state. Gesture control stays on its camera. | Two lab scenarios played at once, one per camera, each give the same result as alone; a pinch in one room never clicks from the other; unplugging one room's camera is said and the other carries on; cursor frame rate is not worse than both-cameras mode today (58.5). |
| **R2 Ruby in each room** | A speaker and microphone per room (USB for now). A check-in for her room is spoken in her room and, at the same time, told to the owner on the Mac. Her answer, heard by her room's microphone, counts for her room only. | Lab: a check-in in one room is answered there; the owner hears the notice on the Mac; an answer in one room never closes the other's check-in. |
| **R3 Her as a person** | Face enrolment through her room's camera, her health profile and consent, and her own contacts (who is alerted for her). | Her name is confirmed only in her room; alerts for her carry her profile parts only with her consent. |
| **R4 Hindi and Telugu** | Per person: the language Ruby listens and speaks in. Check-ins, the urgent cards, "I'm okay" and "help" in Hindi and Telugu. | The safety words in each language are written out and checked by a native speaker before any rule listens for them; the listening model's accuracy on them is measured from recordings of the family saying them. |
| **R5 Production** | The medical layer (real alerts) in more than one room. | R1 to R4's lab scenarios pass for each room. |
| **R6 Her room over Wi-Fi** | A small computer in her room sends her camera, microphone and speaker to the Mac over the home network. | A new AGENTS.md rule for the home link (paired, encrypted, home network only); a dropped link is said at once; latency measured. |

## R1 as built (6 December 2026)

**Off unless asked (owner, 6 December 2026):** "This entire thing is optional and should only
activate when I ask Ruby, or else the default is what we already had." A room name alone changes
nothing. "Ruby, watch the other room" (or "watch grandmother's room") turns it on for this session
only; "stop watching the other room" goes back to exactly what was on before (one camera, or the
usual second angle). Nothing about it is remembered for the next session. Turning it off is
refused while that room has a real (production) alert open.

- `gesture_control/rooms.py`: a camera is given a room name with
  `.venv/bin/python -m gesture_control.rooms kreo "Grandmother's room"` (`--clear` takes it away).
  Without a name, the second camera stays a second angle on the owner, as before.
- In combined mode, a named watching camera gets a `RoomWatch`: its own medical watch, lab scene,
  medical scene, face check (a second `LatestIdentity`), body model and person. The owner's own
  medical layer then reads the gesture-control camera, with Ruby's microphone.
- Its words are said on the Mac with the room's name first ("Grandmother's room: ...") until R2.
- A room's camera is never given gesture control: Ruby says to take its room name away first.
- If its camera stops with an incident open, the room is kept: the check-in keeps counting with
  the person "unavailable", Ruby says the room can't be seen and asks the owner to check on them,
  and the screen shows "CAN'T SEE". Without an incident, Ruby says she stopped watching it.
- Leaving the medical layer is refused while any room has a production incident open.
- Ruby's conversation is told each room's state and open incident, in words (AGENTS.md).
- Measured: Kreo controlling at 60, the Mac's camera watching a named room at 1080p, lab: 57.6
  cursor frames a second (58.5 without a room).
- Not yet: more than two cameras (only the Mac's camera and the Kreo are known by name); the
  room's own speaker and microphone (R2).

## R4 as built, first part: languages for anyone (6 December 2026)

Owner: "It is not just my grandmother. It can be anyone and Ruby needs to adapt. Default can be
English." He can also switch for himself, and he will write the safety words.

- Hearing (`whisper_serve.py`): each sentence is scored for its language. English when it is
  sure (Indian English included); Hindi by itself; Telugu only once asked for ("Ruby, speak
  Telugu"), because Whisper scored every Telugu sample as Hindi. About 0.3 s more per sentence.
- Asking: "speak Hindi / Telugu / English", in any of the three languages, for as long as Ruby is on.
  English always by default (owner, 6 December 2026): the choice is never saved, so every start is
  in English.
- A Hindi or Telugu sentence said to her is a conversation, answered in that language. It changes
  no control yet.
- Voice: Kokoro's Hindi voice for Hindi, the Mac's Geeta for Telugu, Kokoro English otherwise.
- Alerts stay English: a Hindi or Telugu sentence never stops or starts one, and while one is
  open Ruby says, in English, how to answer it. The words are for the owner to fill in:
  `docs/languages/SAFETY_WORDS.md`, then recorded and measured.
- Not yet: a language remembered per person (needs each room's own microphone, R2); her fixed
  replies (commands, check-ins) in Hindi and Telugu, after the owner's list.

## Open questions, to settle in their phase

- R2: which speaker and microphone for her room, and how far the USB runs.
- R4: the listening model (Whisper) handles Hindi; Telugu is weaker and must be measured. The
  voice (Kokoro) has Hindi but no Telugu: a Telugu voice must be found that runs on the Mac.
- R3: who her contacts are, and whether the owner is always the first one told.
- How many rooms the Mac can watch at once: measured in R1 (each room costs its own models).
