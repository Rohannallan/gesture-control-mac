# P4 first pass: many incidents at once (9 December 2026)

Real-world plan P4: one incident per person, each with its own check-in and timers; cameras add
evidence to one person; one event seen twice is one incident; a fixed order when several are open.

## What was built

`emergency/incidents.py`, the site's incident engine. It decides and sends nothing: its actions
(ask, ask again, alert coming, alert, up again, okay after alert, closed) are for P5.

- A sign ("down" from down.py, or "help", an explicit request) is about one track on one camera.
- Joining across cameras: a confirmed name joins its own incident and no other. An unnamed sign
  joins another camera's incident only when both sides have one candidate: same kind, begun within
  `INCIDENT_SAME_START_S`, looks alike (`INCIDENT_SAME_LOOK`). Any doubt makes a new incident: a
  duplicate is closed by a responder, a wrong merge would hide a person.
- Check-ins on each person's own clock, with the existing waits (`risk.timings`: 20/35/45 s, or
  10/20/30 s for a named person whose shared profile matches a fall). Help asked alerts at once.
- Up on every camera ends a check-in; after an alert, "up again" is noted and a responder closes.
- Order: no answer, down, help asked, other; oldest first within a rank.
- `down.py` episodes now carry the take's own monotonic clock, shared by every camera, so two
  cameras' signs can be compared.

## Checks

`tests/test_incidents.py`, 19 tests, including the plan's three scenes from bodies on a floor
(down.py into the engine, a high corner camera): two down at once gives two incidents; one down and
one kneeling beside them gives one; one down among six walking gives one.

The first take (nobody down): 0 incidents.

## Not yet shown

- Joining across cameras on real footage: the look threshold is from one camera; across two
  cameras the light and angle differ. Needs a take with someone down, seen by both cameras.
- The plan's "done when" (multi-person takes give the right incidents every time) needs real takes
  of the three scenes.
