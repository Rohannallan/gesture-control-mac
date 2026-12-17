# Real-world scope: the medical layer and lab as a product

> Kept from the Gesture-control repository (12 December 2026): what the product is. Where it differs
> from `BUILD_PLAN.md` (how it is built, in what order), the plan wins.

> **Status, 15 December 2026.** This document is the intent. The code in `medical_layer/` is Phase 0:
> cameras, the floor and visibility are being measured. It does not yet recognise a fall or send an
> alert. The desk watcher that runs with Ruby today is separate, and the [user guide](../GUIDE.md#the-desk-watcher) describes it.

Agreed by the owner, 9 December 2026 (§10).

The owner, 9 December 2026: "Think of it like a real time surveillance system which keeps track of
people, surroundings, conditions and acts based on the medical emergencies and proactively alerts
required people and authorities." And: "Our job is to get as close as we can to a system which may
not be perfect but can work, detect and escalate right majority of times."

The evidence behind this scope is the research report
`medical-emergency-research/reports/Real world emergency monitoring.md` (local, not in git). The
medical master scope (`docs/medical/SCOPE.md`, 4 December 2026) still holds: its principles,
its §26 table of what is never concluded, and its six records. This document widens where it
applies: from one person at a desk to many people, many cameras and many kinds of place.

## 1. What the product is

A system that watches every person any of a site's cameras can see, notices when one of them may
need help, checks, and gets the right people there: someone on site, the person's own contacts,
and emergency services. It keeps going for each person separately, however many need help at once.

**It protects the people it watches over. It never judges, identifies or targets anyone else** (owner, 16 December 2026, §14).

It is three things, kept apart in code and in data:

| Part | What it is | In this scope |
|---|---|---|
| **The medical layer and lab** | Watching, deciding, alerting; the lab replays recordings through the same engine | **Yes. This is the product.** |
| Ruby | The owner's personal assistant (his Mac, WhatsApp, notes, family) | No. She may be one way the product speaks at his home, nothing more. Her private access never enters the product. |
| Gesture control | Cursor and clicks from the hands | No. It shares cameras at his desk, nothing else. |

## 2. What "works most of the time" means

The goal is measured, not felt. First targets, to be fixed from the first pilot's numbers:

| Measure | First target | Counted over |
|---|---|---|
| A tier-1 event (§4) reaches a human responder | 9 in 10 | held-out sites and people the system never trained on |
| Onset to the first person told | ≤ 60 s for a collapse with no answer; ≤ 90 s otherwise | each event, from the onset mark |
| False alerts that reach a responder | ≤ 1 per site per day at first, falling with each site's feedback | per site-day, per camera-hour, per place type |
| Emergency services called without a human agreeing | **never** | every call |
| A camera or device that stops working is noticed and said | within 60 s, every time | every outage |
| Concurrent incidents kept apart | every person their own incident; one event seen by two cameras is one incident | every multi-person take |

A result is reported per place type and per group of people (age, body, mobility aid), never as one
average that hides where it fails.

## 3. Places

A site is a set of cameras with a place type. The type sets what is normal, where people rest,
who answers first, and who confirms before emergency services.

| Place | Who is there | Looks like an emergency but is normal | Rest zones | First responder | Who confirms before 112/108 |
|---|---|---|---|---|---|
| Home | Family, elderly, visitors | Lying on a sofa or bed, sitting on the floor, playing with children, prayer | Beds, sofas, prayer area | Family at home, then contacts | A family member or contact |
| Care home / hospital ward | Patients, staff, visitors | Bed transfers, staff kneeling, patients in bed all day | Beds, chairs | Nurse / attendant on duty | Staff on duty |
| Gym | Members, trainers | Burpees, push-ups, sit-ups, yoga, stretching on the floor, dropping weights | Mats, benches, stretching area | Trainer / front desk | Trainer or manager |
| Classroom / college | Students, teachers | Heads on desks, sleeping, play, sport | Desks, benches | Teacher / staff | Teacher or campus security |
| Office | Staff, visitors | Sitting on the floor, napping in a break room | Sofas, break rooms | Floor warden / reception | Warden or security |
| Street / public area | Passers-by | Sitting on kerbs, sleeping on benches, crowds at events | Benches | Site security / control room | Control-room operator |
| A person wearing a body camera (§12) | The wearer, and whoever comes near | Running for a bus, hugs, crowded trains, sport, dropping the phone | None | Her chosen contacts and the control room, together | Control-room operator |

Rest zones are proposed by the system from the picture and confirmed by a person once (research:
open-vocabulary detectors find furniture but mislabel it in clutter). What counts as normal in each
place comes from recordings in that kind of place; no published data gives it.

## 4. What it notices: three tiers, by what a camera can actually see

**Tier 1, built first: what cameras and microphones can see well enough.**

- A person **down**: on the floor, outside a rest zone, and not getting up within the place's wait.
- A **sudden collapse** from sitting or standing (the speed of going down).
- **No answer** to a spoken check-in from a person who is down or collapsed.
- A **call for help**: spoken ("help", "bachao", "sahayam", a name), or a help sign, from anyone.
- **Convulsive movement** while down (rhythmic, whole-body). Small seizures are not seen.

**Tier 2, after tier 1 works: seen, with limits.**

- Stillness for too long in a place where people do not stay still (a corridor, a bathroom).
- Unsteadiness: stagger, grabbing for support, a slow slide down.
- Crowd density above about 5 people per m², only from calibrated cameras looking down on a known area.
- A person being helped by others (a group gathering around one person who is down).
- Screams, a fall's impact sound: cues that raise attention, never alerts on their own.

**Tier 3, not visible to a camera: asked, told, or unavailable.**

Breathing difficulty, choking, chest pain, bleeding, heat illness, low blood sugar, stroke, cardiac
arrest, and the cause of any collapse. The system does not guess these. It asks the person or the
people near them, takes a report from anyone present, and passes on what it was told in their
words. Where it cannot ask, it says "unavailable". A heat-day forecast may make it ask sooner.

Every observation keeps its source, its camera, its time and its quality. A missing measurement is
"unavailable", never "fine".

## 5. People

- **Everyone in view is watched**, whether or not the system knows them. One track per person per
  camera; tracks joined into one person across cameras where the evidence allows.
- **Known people** enrolled at a site with consent: face, voice, body, contacts, language, and the
  parts of a medical profile they chose to share. The profile changes **who is told and how soon**
  (shorter waits, which contacts), not what counts as a fall (research: no evidence that
  profile-adjusted thresholds help).
- **Unknown people** get the place's defaults and the site's responders. No profile, no name.
- **Identity is said with its confidence**: named, uncertain, unknown. At CCTV distance faces are
  often not enough; identity comes from face, voice, body and the track together, and is
  frequently "unknown". An alert never waits on identity.
- **Many at once**: each person their own incident and timers. When several are open, they are
  ordered by what can be seen (no answer > down > called for help > other), never given medical
  triage labels.

## 6. Response

The order, for each person, with every step waiting for an acknowledgement before the next:

1. **Check in**: spoken from the nearest speaker, in the person's language if known, else the
   site's languages. A clear "I'm fine" closes it; silence never does.
2. **Site responder**: the people on duty at that place, by app/phone, with where, who (or
   "unknown person"), what was seen, and a skeleton replay of the seconds before.
3. **The person's contacts**, if known: several channels at once (call, WhatsApp, SMS).
4. **Emergency services (112, 108)**: called by a human who agreed, with a script the system has
   ready: address and landmark, room, what was seen in observation words, how many people, who is
   with them, a callback number that belongs to a person, when it began. The system never calls on
   its own until a later phase validates it (research: no public 112 integration exists, automatic
   callers can be blocked, and automatic calls elsewhere are mostly false).

For a collapse with no answer, the waits are shorter: each minute without help costs survival.
"Sent", "delivered" and "acknowledged" are different states. Nothing claims help is coming until
someone acknowledged.

## 7. How it is built (in outline)

- **Cameras**: any position, including corners and ceilings. USB at first; IP (RTSP) cameras for sites.
- **Edge**: near the cameras, a small computer runs person detection, multi-person pose and
  tracking. It sends body points and events, not video.
- **Site hub**: joins each person across cameras, holds zones and the incident engine, and runs the
  alert manager. Keeps working without the internet; alerts that need the internet queue and retry.
- **Responders' side**: an app or messages for staff and contacts, showing the incident and its replay.
- **Lab**: the same engine replaying recordings, public datasets and synthetic people, with the
  measures of §2 per place and per group.
- **Health of the system**: every camera and device reports it is alive; an outage is said to the
  site at once.

## 8. Data and privacy (kept even with regulation set aside)

- Live processing on site. Body points and events are kept; video is not, except short clips of an
  incident for the responder, and recordings taken with consent for the dataset.
- Medical profiles stay per person, encrypted, and only enrolled people have one.
- Faces are blurred in anything that leaves the site.
- **Body camera exception (§12):** once an alert opens, picture, sound and location leave the device at once.

## 9. Not in this scope now

Diagnosis of any kind; automatic calls to 112/108; violence detection, except fights as a cause of injury
(`BUILD_PLAN.md`) and force against a body-camera wearer (§12); drowning; vehicles and road
accidents as such (a person down in a street is in scope); wearables other than the body camera (§12) and
medical devices (later,
`Devices records and medical AI` report); reading medical documents (later, a local model).

## 10. The owner's decisions (9 December 2026: "i agree with all the points")

1. **First places**: a home, a gym, and an office or classroom.
2. **The confirming human** in each place is the one in §3's table. A central monitoring person
   (ours) is part of the product, as in every deployed system with evidence.
3. **Video for the dataset**: yes, recorded with the consent of everyone in it, for the dataset only.
   Live monitoring still keeps body points and events, not video.
4. **New ground rules**: a product section in AGENTS.md, below.
5. **First targets**: §2 as written.

## 11. The owner's decisions (10 December 2026)

1. **Monitoring console: a web console**, opened in a browser and served by the product itself. On
   the owner's Mac it listens on this computer only (127.0.0.1): no other machine can reach it until
   a site hub is built, and that wider reach is written here first. It shows live tracking, the
   surroundings, profiles on click (names only for enrolled people, everyone else "unknown"), and
   in an emergency zooms to the person with their card and the incident's timeline and ladder.
   Live video is shown on screen and not stored (§8).
2. **Order**: the tracking fixes (`FAILURES.md`) first, then the console, then the HUD.
3. **Testing**: fixes are judged on new footage, never on the clips they were tuned on.
4. **Public videos**: no consent needed for videos already public; licence risk accepted for now,
   to measure and to train the prototype.

## 12. Body camera for personal safety (owner, 14 December 2026)

In scope, built on this same engine and not as a separate product. A person, first of all a woman walking alone at
night, wears a small camera that watches as they walk. If they are hit, grabbed, forced or cannot respond, the system
raises an alert with their live location and evidence. How each build phase is reused is in `BODY_CAMERA.md`.

- **What it recognises**: force, distress, a call for help, no answer while someone is close, and the camera covered,
  torn off or lost during a threat. A person approaching or staying near raises attention only. It never labels a
  stranger as dangerous and never names a crime.
- **Sexual assault, including rape, is in scope** (owner). The system raises the alert on what leads to it and surrounds
  it: being followed, blocked, grabbed, held, moved by force, calling out, or not answering with someone close. It must
  not depend on a scream or a struggle, because many people freeze. The alert says what was observed, not the crime.
- **This evidence is the most private the system holds.** The wearer decides who sees it. Chosen contacts get the alert
  and location; pictures and sound go to them only if the wearer agreed to that at setup. Every viewing is logged.
- **Inputs**: picture, sound, movement and location. The wearer is not in the picture, so their own state comes
  from movement and sound.
- **Evidence must leave the device** (owner). Once an alert opens, picture, sound and location are sent off the phone
  at once and continuously, because it may be taken or smashed. Before an alert, only a short loop is kept on
  the device and overwritten. The wearer agrees to this when setting it up.
- **If the device goes silent during a threat, the server raises the alert.** Losing signal at any other time is
  "unavailable", not an attack.
- **Who is told**: the wearer's chosen contacts and the control room together, then onwards until a person accepts.
- **The wearer is in control**: only they choose who sees their location, and they can stop at any time. No one can
  switch it on secretly. A duress code appears to cancel while sending the alert.
- **Unchanged**: no face recognition of strangers; a person agrees before 112; nothing claims help is coming until
  someone accepted; lab alerts never leave the machine; its results are scored apart from fixed cameras.
- **Still open**: where evidence is stored and for how long; who may see unblurred faces; who runs the control room.

## 13. Casualty care (owner, 14 December 2026: "try and build it properly")

The long-term goal of this engine, not a separate product. After an accident or attack, several people are hurt and a few
are helping. The system shows who is down, who is helping, what care it saw each person receive, and when each was last
seen. Steps are in the casualty track of `BUILD_PLAN.md`.

- **Every entry links to its evidence** and is marked seen, estimated or unknown. Someone out of view is "last seen" with a
  time, never "stable".
- **It records care; it does not judge it.** "Strap placed on left leg, 14:32" is an observation. Whether a tourniquet is
  tight enough, how serious an injury is and who is treated first stay with the person giving care, who can correct
  any entry.
- **Identity mix-ups are the worst error.** When two people could be confused, the record says so and keeps them apart.
- **First actions to recognise**: tourniquet, bandage, chest compressions. Others only after these pass.
- **Voice and numbered wristbands are helpers**: they label training footage, check the cameras and keep the record going
  when a camera loses someone. They do not replace seeing.
- **Not in this section**: weapons, targeting, advice on treatment, internal injury, deciding who has died.
- **Unchanged**: one incident per person, a person agrees before 112, lab alerts never leave the machine.

## 14. Protecting people (owner, 16 December 2026: "double down on protecting people")

The purpose that joins the medical layer, the body camera (§12) and casualty care (§13), in any place, defence included.

**One question everywhere:** is this person all right, and if not, who needs to know?

| Person's state | Meaning | What the system does |
|---|---|---|
| **No sign of trouble** | Seen recently, nothing of concern. Never "safe" | Keeps watching |
| **May need help** | Something seen or heard that could be trouble | Checks with them |
| **Needs help** | Strong evidence, a request, or no answer after trouble | Alerts until a person accepts |
| **Not accounted for** | Not seen or heard from when they should be | Says where and when they were last seen |

- **Protected people** agreed to be looked after: a guard, a worker, a soldier, a patient, a wearer. Only they can have a
  name, a last known place and check-ins.
- **Everyone else** stays unknown. If they are hurt they get the same help. Otherwise nothing is kept about who they are.
- **Being protected is not being supervised.** It is not used to measure work, breaks, attendance or discipline.
- **Directions, not yet planned work**: guards and sentries, accounting for people after an incident, heat and collapse in
  training, disaster relief, dangerous workplaces. Each needs a line in `BUILD_PLAN.md` before it is built.
- **Refused**: weapons and targeting, predicting who is dangerous, finding or following a named stranger, crowd control.

## 15. Drones and robots that respond (owner, 16 December 2026)

A later track, after the body camera (§12) works. When an alert opens for a protected person (§14), a drone or ground
robot from a nearby station goes to them, lights the area, speaks, records, and sends live pictures to the responders.

- **It goes to the protected person and stays with them** until a person takes over. It never chases, blocks or touches
  anyone, and carries nothing that could hurt someone.
- **The alert never waits for it.** Phone, contacts and control room come first. If it cannot launch or arrive, the
  system says so.
- **A person approves each launch** until false alarms are measured and the owner decides otherwise.
- **It speaks to two audiences**: to whoever is using force (you are being recorded, move away) and to people nearby
  (someone needs help, where, and what to do). **Every line must be true when it is spoken**: "the police have been
  alerted" or "streaming live" only once confirmed. The phone can say the same lines before it arrives.
- **Light**: floodlights and a flashing beacon. No lasers, which can injure eyes, the protected person's included.
- **We capture, the police identify** (owner agreed). Faces, approximate height and build, clothing, vehicle and
  direction are saved as sealed, time-stamped evidence. The system runs no face matching on strangers, and does not say
  who is the attacker: the person in the picture may be the one helping.
- **One incident, one timeline**: body camera and drone stay separate sources inside the same incident. If it is not
  sure which person is the protected one, it says so.
- **Legal**: flying at night, over people or beyond the pilot's sight needs the permissions in force at the time.
