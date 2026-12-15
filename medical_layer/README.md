# Medical layer

The rebuilt medical product, as its own package beside gesture control and Ruby.
`medical_layer/` does not import `gesture_control/`, `emergency/`, or Ruby. A test keeps
that boundary.

## Status, 15 December 2026

Phase 0, foundations, is in progress. The notes in
[`docs/medical_layer/results/`](../docs/medical_layer/results/) are the measurements so far:
labels and timelines, person boxes, occlusion, visibility, more than one camera, the floor,
setup, guided checks, and scene changes. Each note says what was counted and what was left
open.

This package does not yet find a person who has gone down, follow a person through a crowd,
or send an alert. Phases after 0 are written in the build plan. They are not built.

The first attempt at this product was removed from the tree. The tag
`product-baseline-2026-12-12` keeps it. Its failures are listed in
[`docs/medical_layer/LESSONS.md`](../docs/medical_layer/LESSONS.md) and are the checks the
rebuild has to pass.

## What runs today

The desk watcher that can run beside Ruby is a different part of the repository. It lives in
`emergency/` and in parts of `gesture_control/`. The [user guide](../docs/GUIDE.md#the-desk-watcher)
describes it: the lab stays on the Mac, a spoken request for help can message contacts, and
a pose starts a check-in only after that rule has passed the lab.

## What this product is for

A watch for any place, any camera, and any number of people. It is meant to find the people
a camera can see, read their bodies, understand the place, notice when someone may need help,
and tell the people who should know, with the evidence.

An observation is a measurement. A diagnosis is a clinician's conclusion, and this software
does not make one. A call to emergency services waits until a person agrees. The
[scope](../docs/medical_layer/SCOPE.md) is the intent. The
[build plan](../docs/medical_layer/BUILD_PLAN.md) is the order, and where the two differ the
plan wins.

## Where the work is

| | |
|---|---|
| Code | `medical_layer/` |
| Rules for building it | [`medical_layer/AGENTS.md`](AGENTS.md) |
| Plan, scope, lessons, data register | `docs/medical_layer/` |
| One note per measurement | `docs/medical_layer/results/` |
| Tests | `tests/medical_layer/` |
| Footage, trained weights, training runs | `datasets/medical_layer/`, `models/medical_layer/`, `runs/`. Git-ignored. They stay on this Mac. |

Datasets are listed, with source and terms, in
[`docs/medical_layer/DATA.md`](../docs/medical_layer/DATA.md) before they are downloaded.
Public footage is a training example. The models that ship, when they exist, are trained here.
