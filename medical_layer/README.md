# Medical layer

A vertical of this repository, beside gesture control and Ruby. A real-time medical-emergency layer for
any place, any camera and any number of people: it finds people, reads their bodies, understands the
place, recognises when someone goes down or is hurt, and alerts the right people with evidence, while
everyone around is busy helping.

Built by us: our code, our models, our weights.

- `docs/medical_layer/BUILD_PLAN.md`: the phases and milestones, each built, tested, analysed and gated.
- `docs/medical_layer/SCOPE.md`: what the product is.
- `docs/medical_layer/LESSONS.md`: every failure of the first product; the rebuilt one is checked against each.
- `docs/medical_layer/DATA.md`: every dataset, its source and its terms (data in `datasets/medical_layer/`).
- `docs/medical_layer/results/`: one note per milestone.
- `medical_layer/AGENTS.md`: the rules for building it.

Status, 12 December 2026: phase 0 (foundations) starting.

[Phase 0 event review](../docs/medical_layer/results/00-event-review.md) covers the local label editor,
offline event scorer and reproducible controls. Benchmark labels and review evidence are local only.
The [timeline review](../docs/medical_layer/results/01-timelines.md) was accepted for moving on to frame labels.
The full Phase 0 gate and individual unconfirmed labels remain open.
