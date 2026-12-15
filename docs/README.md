# Documents

Start with the [repository README](../README.md) for what this is, and the [user guide](GUIDE.md) for
how to run it.
The files in this folder are the design, the measurements, and the rules the code was
built under. A date on a note is the day that measurement was made.

## Gesture control

| Document | What it is |
|---|---|
| [V1 notes](V1_NOTES.md) | Behaviour changes since the feasibility prototype, each with the recording behind it |
| [V1 acceptance](V1_ACCEPTANCE.md) | The accepted one-hand run |
| [V2 notes](V2_NOTES.md) | What the second hand and the head context did and measured |
| [v1/](v1/START_HERE.md) | The V1 scope, contract, plan and tests |
| [v2/](v2/START_HERE.md) | The V2 scope, signal schema, plan and tests |
| [experiments/](experiments/) | One write-up per idea that was tried on recordings: hypothesis, numbers, decision |
| [cameras](cameras/PLAN.md) | How cameras are named, switched, and kept apart |

V1, tagged `v1-complete`, is the accepted cursor. V2 adds a second hand and head direction
as context. Head direction raises or lowers confidence. It does not create a click the hand
geometry does not show.

## Ruby

Ruby is the voice assistant on the same Mac. Speech is transcribed here. The text of a
conversation turn goes to OpenAI when a key is set. Exact commands, the wake word, and
medical alerts do not wait for that.

| Document | What it is |
|---|---|
| [Conversations](RUBY_CONVERSATION.md) | How a turn runs, and which phrases she still answers with no network |
| [Wake training](RUBY_WAKE_TRAINING.md) | The offline wake phrase |
| [Phase 1 commands](RUBY_PHASE1_COMMANDS.md) | The exact spoken commands |
| [Personality](ruby/PERSONALITY.md) | How she speaks |
| [Mac access](mac_access/SCOPE.md) | What she may read and change on the Mac, and what she refuses |
| [Mac access plan](mac_access/PLAN.md) | Level 1, which is built, and the later levels, which are not |
| [Languages](languages/SAFETY_WORDS.md) | Hindi and Telugu, and the safety words still to be filled in |
| [Voice](voice/PLAN.md) | Voice identity for people who asked to be learnt |
| [Identity](identity/PLAN.md) | Face identity, local and deletable |

`Ruby training/README.md` is the record of an earlier on-device model. Ruby's conversation
now uses OpenAI. The personality file in that folder is still what she is instructed with.

## Medical layer

Two bodies of work share this name. They are separate in code.

**The desk watcher** runs with Ruby, in `emergency/` and parts of `gesture_control/`.
The lab stays on the Mac. A production alert can message the contacts file after a request
for help. A pose starts nothing until that rule has passed the lab and been promoted.

| Document | What it is |
|---|---|
| [Desk scope](medical/SCOPE.md) | What the desk watcher may conclude, and the list of things it must not conclude |
| [Desk plan](medical/PLAN.md) | How a rule moves from the lab to the medical layer |
| [Scenarios](medical/SCENARIOS.md) | The lab scenes |
| [Record commands](medical/RECORD_COMMANDS.md) | How a posture or a proof take is recorded |
| [Rooms](rooms/PLAN.md) | A second camera watching another room, off unless asked |

**The product rebuild** is `medical_layer/`. Phase 0, foundations, is in progress.
The result notes are measurements. They are not a claim that a fall is detected or that
an alert is sent. Phases after 0 are written in the plan and are not built.

| Document | What it is |
|---|---|
| [Product scope](medical_layer/SCOPE.md) | What the rebuilt product is for, across places and cameras |
| [Build plan](medical_layer/BUILD_PLAN.md) | The phases, and the status of Phase 0 |
| [Lessons](medical_layer/LESSONS.md) | Failures of the first product, kept as checks |
| [Data](medical_layer/DATA.md) | Datasets, source and terms. The files themselves are not in git |
| [Results](medical_layer/results/README.md) | One note per measurement |
| [Use cases](medical_layer/USE_CASES.md) | The situations the product is being designed for |
| [Places](medical_layer/USE_CASE_PLACES.md) | How a place type changes what is normal |

The package README is [medical_layer/README.md](../medical_layer/README.md).

## Workshop

[Workshop plan](workshop/PLAN.md). The live program is `gesture_control/workshop.py`,
described in the [user guide](GUIDE.md#the-workshop). Hand depth, the first combined-camera measurement,
is in [experiments/2026-12-13-hand-depth.md](experiments/2026-12-13-hand-depth.md).
The cursor still follows one camera. A combined 3D point is used for live control only
after recordings show it beats that.
