# Rules for the medical layer vertical

These rules are mandatory for any coding agent working on the medical layer: the `medical_layer/`
package, `docs/medical_layer/`, `datasets/medical_layer/`, `models/medical_layer/`, `runs/medical_layer/`
and `tests/medical_layer/`. For the medical layer they replace the product sections of the root
`AGENTS.md` (owner, 12 December 2026). The plan is `docs/medical_layer/BUILD_PLAN.md`; what the
product is, `docs/medical_layer/SCOPE.md`; every failure of the first product,
`docs/medical_layer/LESSONS.md`.

## The product

A real-time medical-emergency layer for any place, any camera, any number of people: it finds people,
reads their bodies, understands the place, recognises when someone goes down or is hurt, and alerts
the right people with evidence. The lab is its sandbox; one engine runs in both.

It protects the people it watches over and never judges, identifies or targets anyone else (owner, 16 December 2026;
`docs/medical_layer/SCOPE.md` §14). "No sign of trouble" is never reported as "safe".

## Built by us

- Our code, our models, our weights, by default. An open model may ship only where we need one (owner, 18 December
  2026): its licence, for code and weights, allows commercial use; our own attempt was measured beside it on the same
  clips; the phase's note says why; and the owner said yes to the download.
- Building blocks allowed: PyTorch, OpenCV, numpy, ONNX and what they need. Any other package only
  when a phase shows it is needed, written into the phase's note; permissive licences preferred.
- Public data and footage only as training and test examples. Each set's source and terms go in
  `docs/medical_layer/DATA.md` before it is downloaded, and the owner says yes to each download.
- Large existing models may be used **offline, only to pre-label training data** that a person then
  confirms (owner, 12 December 2026).
- Weights meant to ship are trained only on pictures whose terms allow commercial use. COCO is filtered by photo licence.
- Training uses real photos and footage only: no rotated pictures, cutouts, rendered or AI-made people, zooms or crops
  (owner, 19 December 2026). The owner sees and approves the training recipe before each run.
- Where something is hard, write our own logic for it rather than download something to cover it.
- `gesture_control/`, `emergency/` and anything of Ruby's are never imported (tested).

## How work is done

- Follow `docs/medical_layer/BUILD_PLAN.md`, one milestone at a time: build, test, analyse, gate, commit. Nothing is
  built on a milestone that has not passed its gate.
- A small run before every long run. Each milestone has a time box.
- Every result is a note in `docs/medical_layer/results/` with numbers, the worst failures as pictures and a video.
- Every pass test is measured at the reference box's speed (phase 0.6), not only on the GPU.
- Every failure, big or small, goes in `docs/medical_layer/LESSONS.md` until it is fixed and the fix is measured.
- Thresholds live in one config file, each with the recordings it came from, reported per place type
  and on held-out places and people.
- Phase-sized commits with the numbers in the message, ending with the agreed co-author line. No
  force-push; push only when the owner asks.

## Code quality

- Every file has one clear job. No speculative abstraction, no plugin system, no event bus, no
  dependency-injection container.
- No dead code, no commented-out code, no broad exception swallowing, no duplicated thresholds.
- Tests come with every behaviour; prefer recorded real footage over invented geometry.
- Never weaken a test to make it pass without writing down why the expected behaviour changed.

## Data correctness

- Raw measurements are kept; smoothing is for display and never replaces them.
- Missing data is explicit (`None`, "unavailable"), never a made-up number.
- Timestamps are monotonic; replay uses recorded timestamps, never the wall clock.
- A certainty value has a written definition, or it is absent.
- Every measurement, observation and incident belongs to one person and one camera, with its time,
  model version and certainty. Evidence is never merged across people.

## Real time

- Newest frame wins; never build a camera backlog.
- Compute only when something happens (motion, then people, then bodies, then events).
- Priority: safety, alert latency, people and bodies, place, console, diagnostics, recording.
- A failure in any lower-priority part never stops alerting.

## What the product may conclude

- Observations are not diagnoses. Chin down is not unconsciousness; a hand on the chest is not a heart
  attack. Never in code, alert text or anything shown or said.
- Leaving the camera's view is a change in what can be seen, not a collapse. Silence after a check-in
  is not proof of incapacity.
- A normal camera reading never overrides a credible report of an acute symptom. An explicit request
  for help never needs a pose.
- Escalation is decided by deterministic, tested rules. A model may explain and suggest; it never
  authorises an alert or a call and never invents a measurement.
- 112/108 is called only after a person agrees, until a later phase validates an automatic call in the
  lab. The automatic call is built and tested only in the lab.
- Never claim that help is coming, or that a message was delivered or read, unless confirmed.

## Lab and production

- A lab alert never leaves the machine: the lab's sender cannot reach the network, and the real sender
  refuses lab incidents. Both are tested.
- A rule reaches production only after it passes the lab's scenarios.

## People and privacy

- Strangers are "unknown" and get no profile. Face or voice identity only for people who enrolled,
  stored encrypted and deletable. Uncertain identity is reported as uncertain, never guessed.
- Height and build describe a person; they never name one.
- Live footage is shown, never stored, except a rolling buffer kept only when an incident opens.
  Video for the dataset is recorded only with the consent of everyone in it.
- Video stays at the site in the box and customer-hardware deployments, except a few seconds around an
  incident sent to our cloud where the customer agrees; otherwise skeletons only.
- Body camera (owner, 14 December 2026; `SCOPE.md` §12): once an alert opens, picture, sound and location leave
  the device at once, because it may be taken or smashed. The wearer agrees to this at setup. A lab alert still
  never leaves the machine.
- The owner's own recordings never leave the owner's machines.

## Safety of this machine

- Downloaded model files are loaded only with safe loaders. Downloaded archives are unpacked in their
  own folder and their code is read before it is run.
- Local servers bind 127.0.0.1 only.
- Never commit `datasets/`, `models/`, `runs/`, keys or personal information.
- Never stage the other verticals' uncommitted work.
