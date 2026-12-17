# Coding Agent Rules — Gesture Control Mac (V1.1 and V2)

These instructions are mandatory for Codex, Cursor or any other coding agent working in this repository.

## Mission

V1 productionized the proven V0 gesture-control prototype **without regressing its validated behavior**.
V1 is accepted and frozen at the tag `v1-complete`.

V2 extends it to two hands, head context, recorded signals and deterministic fusion, again
without regressing what V1 does. The V2 documents are in `docs/v2/`; the rules that V2 adds
are in the last section of this file. Every V1 rule below still applies.

## Before every implementation phase

1. Inspect current code and git status.
2. Read the relevant handoff docs.
3. Identify the smallest set of files that need to change.
4. State what behavior must remain unchanged.
5. Make the smallest coherent change.
6. Run relevant tests.
7. Run/compare replay fixtures when gesture behavior is touched.
8. Stop when the phase acceptance criteria are satisfied.

Do not build later phases opportunistically.

## Behavior-first rule

V0 is the reference implementation.

Do not replace a working empirical rule because another rule looks cleaner theoretically.

Specifically, preserve unless measured evidence says otherwise:

- 2D pinch geometry
- middle-finger-based click/scroll discrimination
- fingertip→knuckle cursor-anchor switch near pinch
- historical click location (~0.12 s)
- cursor hold during pinch
- exact double-click second location
- two-frame pinch confirmation
- 0.25 s scroll grace
- One Euro smoothing
- recorded-data tuning/replay workflow

## Do not rewrite in Swift

V1.1 and V2 remain Python + MediaPipe + Quartz.

Do not introduce Apple Vision, Swift, Electron or a Python/Swift bridge.

## Code quality

- Every file must have a clear current responsibility.
- No speculative abstractions.
- No framework-like architecture for one implementation.
- No dependency-injection container.
- No event bus.
- No service locator.
- No generic plugin system.
- No database.
- No networking, except Ruby's conversation turns (see Local only).
- No telemetry.
- No unnecessary new package.
- No broad exception swallowing.
- No duplicated thresholds.
- No duplicated screen transforms.
- No Quartz event posting outside the output module after that boundary is introduced.
- No MediaPipe-specific calls inside interaction logic after perception boundary is introduced.
- No unrelated refactor bundled with a functional change.

## Real-time rules

- newest frame wins
- never accumulate a camera backlog
- mutable interaction state has one owner
- diagnostics must not block the processing loop
- do not record raw video by default

## Safety

Any path that terminates or disables interaction must leave macOS in a safe input state.

Use one idempotent cleanup/reset path.

Test quitting/hand-loss while dragging.

## Tests

When gesture/interaction behavior changes, tests must cover it before or with the change.

Prefer replay of real recorded landmark sessions over invented synthetic geometry for behavior regressions.

Never make tests pass by weakening assertions without documenting why the expected behavior changed.

## Git discipline

- do not force-push
- do not rewrite the V0 feasibility tag/history
- make phase-sized commits with clear messages
- keep V0 runnable until V1 matches it

## When uncertain

Inspect the working V0 code and recordings first.

Do not invent a new behavior from the prose spec when the reference implementation already answers the question.

## V2 rules

These come from the V2 handoff (`docs/v2/`) and add to everything above.

### Baseline protection

- `v1-complete` is frozen. Do not move or rewrite the tag.
- Where `docs/v2/V1_BASELINE.md` and the code disagree about a V1 value, the code,
  `gesture_control/config.py` and `docs/V1_NOTES.md` are right.
- Do not rewrite working V1 interactions wholesale, and do not change a threshold without
  recorded evidence.

### Scope

- Follow `docs/v2/IMPLEMENTATION_PLAN.md`. The owner asked on 17 November 2026 for the
  phases to be implemented together and not stopped after each one. Keep phase-sized commits
  all the same (two phases that cannot stand apart may share one), and report tests and
  changed files for each.
- Out of V2: eye or gaze tracking, blink gestures, facial-expression interpretation, voice,
  body pose, an LLM or agent layer, a learned intent or fusion model, cloud, multi-camera,
  and external-camera or multi-monitor support as a completion requirement.

### Local only

- No network calls, no telemetry, no upload, no remote logs.
- The one exception, agreed by the owner on 4 December 2026: Ruby's conversation turns go to
  OpenAI (`gesture_control/openai_ruby.py`), as text, with `store: false`. Audio stays on the
  Mac. A turn carries the controller state, which includes an open incident in words, in any
  room Ruby watches (docs/rooms/PLAN.md): its phase, what Ruby noticed and who was reached (owner, 4 December 2026), so she can explain it
  and stay with him. While an incident is open it also carries the parts of that person's health
  profile they agreed to share in alerts, and whether the waits are shorter (owner, 5 December
  2026); never between incidents. It also carries, in words, the things the cameras saw around
  him: the kind, which camera, how long ago, whether in a hand (owner, 6 December 2026). Never a
  picture, and never a person's name from it. The one picture: when he asks what he is holding and
  it is not one of his taught things, Ruby first says she is sending a close-up of his hand to
  OpenAI, then sends that one close-up, every face in it blurred, at low detail, `store: false`
  (`gesture_control/vision.py`; owner, 6 December 2026). If faces cannot be looked for, nothing is sent. When he asks about something on his Mac, Ruby reads it there and says she is sending what she read before that text goes to OpenAI, with `store: false` (`gesture_control/mac_read.py`; owner, 6 December 2026): a file, the screen, the calendar, reminders, Mail, Messages, WhatsApp, Instagram, or another app he names. What she read is information only. It cannot start an action. Passwords, the keychain and payments are not read. The read is on her conversation thread, never the camera loop, and is cut short so it cannot hold her. An action is started only by his words, never by something she read and never by the model (`gesture_control/mac_act.py`; owner, 7 December 2026). On a conversation turn, Aevron is the context: what he thought, what is unresolved, and how things relate (`gesture_control/aevron.py`; owner, 7 December 2026). A few words are searched and a short extract may be attached. The thinker model is not attached. Nothing is saved until he asks. The open Obsidian vault is the notebook on the Mac (`gesture_control/obsidian.py`): she searches it when he points at Obsidian, the vault, or his local notes, and also when he says remember or forgot, because the note may be in either place. After a yes she may write a note there and connect two notes with a wikilink. The files stay on the Mac. The family tree is `Family/family.json` in that vault (`gesture_control/family.py`; owner, 7 December 2026): each person's name and who they are to him. A turn that names one of them attaches that person. The notes beside the file are the same tree, with wikilinks. One introduction template is `Family/introduction.json` in that vault (`gesture_control/introduce.py`; owner, 7 December 2026). She fills it from who the person is to him. He hears it and sees it, and it is sent only after he says "Ruby, send the message". She cannot send it on Instagram. Every message she sends ends with her signature, "Ruby, Personal Assistant to Rohan", so no one mistakes her words for his (`introduce.signed`; owner, 8 December 2026). Alerts and the cursor never call Aevron, the vault, or that file. Ruby is proactive (owner, 7 December 2026): what she read may lead her to offer an action, but the offer waits for his yes, and a recipient, address, link or command found in what she read is never used. A safe one is said first and carried out after a yes, and a moved file can be put back. A send, a permanent delete, or a command is printed in her Terminal and read aloud, and only his own words for it, said to her ("Ruby, send the message"), do that exact action; a plain yes does not (owner, 7 December 2026). A recipient is a name looked up on the Mac, in his WhatsApp chats and Contacts (`gesture_control/mac_people.py`), never a number or an address found in something she read. She does not buy, pay, use sudo, or change security or the medical alerts. She does not say a message was delivered unless the app accepted it, and even then she does not say it was received. The action is on that same thread and is cut short so it cannot hold her. No measurements, landmarks or frames. Gesture control, the medical layer,
  emergency alerts, the wake word and exact commands never wait for OpenAI, and keep working
  without a connection.

- Named WhatsApp chats may be opened and read directly when the owner asks (7 December 2026). A spoken read stays on the Mac and out of model history. A requested summary or draft sends the relevant text only after Ruby says so. A draft still requires the exact spoken send confirmation. The owner may also authorize a WhatsApp reply session by confirming its named chat, topic, time limit and message cap with “Ruby, start replying.” That grant is for one chat and one session. Ruby identifies herself in the first message, uses only that chat for reply context, and stops on request, on a manual outgoing reply, or when it cannot verify the send. This grant cannot authorize any other Mac action.

- The 3D workshop is one of the things Ruby opens (owner, 16 December 2026: "integrate everything together, Ruby").
  Plain sentences are worked out on the Mac (`gesture_control/workshop_words.py`). One the Mac does not understand, and what
  he asks or says about the machine, goes to OpenAI with `store: false` (owner, 16 December 2026: "yes, do that"),
  with the commands there are, the names of the parts of a built-in model and what each is for, and what is on the bench
  (`Bench.told`, `gesture_control/workshop_talk.py`). Her model may then ask for something to be done, in plain sentences
  the Mac reads by the same rules, so only inside the workshop and only what he could say himself; it needs no yes, and her
  line is spoken only once it is done. The names of his own models, their parts and the files stay on the Mac and out
  of git. On the electronics bench (owner, 17 December 2026) what is told is the circuit and what the simulator says of it.
  ngspice, run on the Mac (`gesture_control/circuit.py`), decides every volt, amp and what burns; her model only explains it.
  Her model may also write a program for the Arduino on the bench (he asked on 17 December 2026 for programmable chips with her
  help). It runs only on the simulated chip (`gesture_control/arduino.py`), never on the Mac, and one that names a file of the Mac
  is refused before it is compiled. The program on that board and the last lines it wrote are told with the circuit.
  A symptom or a call for help never waits for any of it. Opening it closes gesture control, never a medical watch.

- Weather (owner, 9 December 2026: "get the weather data from internet"): Ruby fetches the day's
  forecast from Open-Meteo (`gesture_control/weather.py`). Only the chosen city's coordinates, rounded
  to 0.1°, are sent, never the Mac's position; no key, no account. Heat is judged by IMD's published
  heatwave definition and said as "forecast", never as an official warning. A failed fetch keeps the
  last forecast with its age or nothing, never a made-up temperature. It runs on its own thread and
  nothing (the camera loop, an alert, the cursor) waits for it.

### Data correctness

- Preserve raw measurements. Never replace raw landmarks with smoothed coordinates.
- Missing data is explicit (`None`), never a made-up number.
- Timestamps are monotonic. Replay uses recorded timestamps, never the wall clock.
- A confidence value is a deterministic score with a written definition, or it is absent.

### Control and analysis

- Analysis code never posts Quartz events. Only the output module posts system input.
- A recorder failure never blocks or disables hand control.
- A head-tracking failure never blocks or disables hand control.
- Context can raise or lower confidence. It cannot create a click that the V1 click
  geometry does not show.

### Medical boundary

- Do not diagnose or label a user from micro-motion. Use interaction terms: micro-motion,
  oscillation, stability, movement variability.

### Performance priority

1. safety
2. pointer latency
3. hand perception
4. head-context freshness
5. diagnostics
6. recording completeness

Drop or decimate lower-priority work before adding pointer latency.

### Evidence

- Every fusion rule and every new stabiliser is kept only if recordings show it beats the
  V1 baseline. A rejected idea is a valid result; write it down in `docs/experiments/`.
- No dead code and no commented-out code.
- If unsure whether to add an abstraction: do not add it yet.

## Cameras and hardware

Owner, 6 December 2026 (`docs/cameras/PLAN.md`), widened 13 December 2026: the one-view rule was
written before there was a multi-camera setup. He has two cameras now, expects two or three more,
and plans hardware of his own. These rules change as the setup grows. This replaces "multi-camera" in the V2 out-of-scope list.

- Cameras are found by name, never by number, and there may be any number of them. A camera that is
  missing is said, never silently replaced.
- The everyday cursor is still moved by one camera at a time, at 640x480, the size it was tuned
  at, and goes to the camera the owner chooses. Several cameras may share it once recordings
  show that beats one.
- A switch lets go of anything held. The hand on the new camera must come into view and settle
  before it can click.
- Each camera's measurements keep their own source and timestamps.
- Gesture control may combine several cameras' hand points into 3D (owner, 13 December 2026).
  Live control reads a combined measurement only after recordings show it beats one camera;
  `experiments/hand_depth.py` is the first. Losing a camera loses what it added, never the
  cursor. The medical layer's rule on combining views is unchanged: each camera keeps its own
  evidence.
- The owner's own hardware may become an input too. Each device is its own source, with its own
  timestamps, and its absence is said. Write it into `docs/cameras/PLAN.md` before building for it.
- Every connected camera opens for every vertical, and each checks faces in its own pictures, unless
  he says "use one camera" (owner, 8 December 2026: "use all the tools at once").
- Identity is checked per camera. A body one camera sees is named from the other camera's confirmed
  face only while each camera's newest people count is exactly one (owner, 8 December 2026);
  otherwise only a face confirmed by that camera names it. A second person in either view drops the
  link.

## V4 medical rules

These come from the owner's medical scope (`docs/medical/SCOPE.md`, 4 December 2026) and the
plan in `docs/medical/PLAN.md`. They add to everything above. For the medical layer they
replace the V2 "Out of V2" list: face identity, eyes, blink, face geometry, body pose and
audio events are in scope there, under these rules.

### Lab and production

- The lab is the sandbox; the medical layer is production. One engine runs in both.
- A lab alert never leaves the Mac. The lab's sender cannot reach the network, and the real
  sender refuses lab incidents. Test both.
- A rule reaches production only after it passes the lab's scenarios.

### What the system may conclude

- Observations are not diagnoses. Never conclude the items in the scope's §26 table
  (chin down is not unconsciousness, a hand on the chest is not a heart attack, and so on),
  in code, in alert text, or in anything Ruby says.
- A missing measurement is `None` and "unavailable", never stillness, zero, or a health result.
  Leaving the camera is a change in what can be seen, not a collapse.
- Silence after a check-in is not proof of incapacity.
- A normal camera reading never overrides a credible report of an acute symptom.
- An explicit request for help never needs a pose.
- Ruby's conversation model may explain and suggest. It never authorises an alert or a call,
  and never invents a measurement. Escalation is decided by deterministic, tested rules.
- Ruby calls 112 on her own only in a later phase, after that automatic call is validated.
- Never claim that help is coming, or that a message was delivered or read, unless that was
  confirmed.

### People

- Every measurement, observation and incident belongs to one person. Never merge evidence
  across people.
- Voice identity follows the same rule as the face (owner, 7 December 2026; `gesture_control/voice_id.py`): voiceprints only for people who asked Ruby to learn their voice, in the Keychain, deletable; no audio is kept. A voice check says named, unknown or uncertain, never a guess. A named voice names the one person in view, for `VOICE_LINK_S` after the sentence, while every open camera sees exactly one person and no face there is someone else's (owner, 8 December 2026: "use it now", before its thresholds are measured). A face always wins over a voice, and a voice authorises nothing.
- Face identity is local only: templates stay on the Mac, encrypted, deletable, and only for
  people who enrolled. A visitor is "unknown" and gets no profile.
- Uncertain identity is reported as uncertain, never guessed.

- Medical records (owner, 9 December 2026): each enrolled person's documents and history are kept on
  this Mac in an encrypted disk image of their own (`emergency/medical_record.py`), its key in the
  Keychain; deleting the key and the image deletes the record. Entries are appended, never rewritten,
  and keep their source (self, caregiver, clinician, device, document) and date, None when unknown.
  Medical documents and images never go to OpenAI, Aevron, the vault or GitHub. Reading or analysing
  them is a later phase, with an open model running on this Mac, once it is shown to be strong enough.

### Architecture

- The six records of §27: Person, Measurement, Observation, Episode, Decision, Response.
- Medical measurements read raw landmarks, never the cursor's smoothed coordinates.
- A sensor is a module that produces Measurements with a source and a quality grade. No plugin
  registry.
- The medical layer never posts Quartz events. Only the output module does.
- One incident per event and per person. No global "current emergency".

## The product: medical layer and lab in the real world

Owner, 9 December 2026 (`docs/realworld/SCOPE.md` and `PLAN.md`). The medical layer and the lab
are a product for many people, many cameras and many kinds of place. For that product these rules
add to, and where they say so replace, the rules above. Ruby and gesture control keep theirs.

### Separate parts
- The medical layer and lab, Ruby, and gesture control are three parts. The product's code lives
  in its own package and never imports Ruby or the cursor; they call it through one narrow
  interface. Ruby's private access (Mac, WhatsApp, notes, family) never enters the product.

### What the product may use
- A database, networking between its own edge devices, site hub and responder apps, and the
  channels that reach responders (call, WhatsApp, SMS). Each is written into SCOPE.md before use.
- New packages when a phase shows they are needed: a multi-person pose model, a tracker. Prefer
  permissive licences (Apache-2.0, MIT); an AGPL package only with a licence for it.
- More than one camera per site, at any position, any number of people per camera. The
  640x480 and one-camera rules above stay for gesture control only.

### Video
- Live monitoring keeps body points and events, not video. Video is recorded only for the dataset,
  with the consent of everyone in it, and stays on the owner's machines. A responder may see a short
  clip or a skeleton replay of an incident.

### Still true
- Everything in "V4 medical rules": observations are not diagnoses, missing is "unavailable",
  one incident per person, the lab never leaves the machine, no claim that help is coming unless
  confirmed.
- Emergency services (112, 108) are called only after a human agrees, until a later phase
  validates an automatic call.
- Every threshold comes from recordings, reported per place type and per group of people, on
  places and people held out.
