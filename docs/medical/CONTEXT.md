# Medical layer: the whole context, by job

9 December 2026. A map of what exists, what the owner's research folder
(`medical-emergency-research/`, git-ignored) adds, and what is still missing, for the three jobs the
owner set out. It changes no rule: `AGENTS.md`, `SCOPE.md` and `PLAN.md` still govern. Nothing here
is built unless it says so.

The three jobs:

1. **Teach and calibrate.** Record simulations, teach the system what an emergency looks and sounds
   like, and calibrate it against the recordings.
2. **Know what to do, and when.** Give the system and Ruby the right data, procedures, methods and
   knowledge so that she acts early and well, not just waits.
3. **Grow beyond the camera.** External hardware, medical scans and documents, and a trail of each
   person's medical history that Ruby can act around.

---

## 0. What every job must respect (from AGENTS.md and SCOPE.md)

- Observations are not diagnoses (SCOPE §26). A missing measurement is unavailable, never zero or safe.
- Every measurement, observation and incident belongs to one person. Never merge people.
- The conversation model may explain and suggest. It never authorises an alert, never invents a
  measurement. Escalation is deterministic, tested code.
- A credible report of an acute symptom always beats a normal camera reading. "Help" never needs a pose.
- Thresholds only from recordings. A rule reaches production only after passing the lab (`PROMOTED_RULES`).
- Local only. OpenAI sees health details only while an incident is open, only the parts the person
  agreed to share. Any new kind of data going out (a scan, a document) needs a new owner agreement
  written into AGENTS.md first.
- 112 is called by Ruby herself only in a later, validated phase. She never says help is coming
  unless that was confirmed.

---

## 1. Job 1: teach and calibrate (recording and lab)

### What exists

| Part | Where | State |
|---|---|---|
| Scenario catalogue | `gesture_control/scenarios.py`, `docs/medical/SCENARIOS.md` | 128 IDs: RW (emergencies), HS (signs), D (look-alikes), E (system), legacy |
| Recorder | `--record NAME --label ID`, both cameras, `v`/`i` keys | Working |
| Lab runner | `gesture_control/lab_runner.py` → `recordings/medical-lab-report.md` | Scores one final label per take |
| Owner's takes | `recordings/rw01`…`rw13`, 21 labelled takes | 16 pass, 5 fail (RW02 ×2, RW05, rw01, rw01-2) |
| Body rules | drop, lean, collapse, shaking, arms; activity readout | All lab only |
| Research on real emergencies | `docs/medical/REAL_WORLD.md` | 8 Dec |

### What the research folder adds

| Item | File | Use |
|---|---|---|
| 46 timed scenario cards MED01–MED46, each with beats in seconds, a witness role, a clinical reference action and one expected lab result | `SCENARIO_PACK.md`, `scenario-pack.json` | Acting scripts. 40 of 46 point at existing IDs (checked); MED21, 29, 30, 32, 33, 34 are new |
| Paired positives and look-alikes (MED01↔MED03, MED18↔MED19, …) | same | Recording order |
| Critique of the runner: times from recording start, not from onset; checks only the final label, not which evidence path fired | `RESEARCH.md` | Lab scoring upgrade |
| Take sidecar format (onset, last known well, patient vs witness, per-camera visibility) | `RESEARCH.md` "Example take annotation" | Lab scoring upgrade |
| Real-witness findings: 41% of real falls are bad weight shifts; seizure-like jerks at the start of 12.7% of witnessed arrests; stroke calls often have speech loss and unknown onset | `RESEARCH.md` | What to act |
| Incident-level metrics: false check-ins and false sends per monitored hour, onset→check-in and onset→alert p50/p90, wrong-person alerts | `RESEARCH.md` | The promotion bar (`GATE_FALSE_CHECKINS_PER_HOUR` is still unset) |
| Replay check of the owner's takes | `REPLAY_RESULTS.md` | `rw01` is labelled D02 (nap) and opened a check-in: a mislabel or a false check-in |
| Staged EMS timings (233 trials), fall video sources (Databrary, UP-Fall), audio (FSD50K, IndicVoices) | `clinical-data/` | Timing references; media need separate access |

### Gaps

- **Onset is not recorded**, so no latency from the emergency itself can be measured. Needs an onset key
  while recording, or a sidecar written after.
- **Long ordinary sessions** (hours of normal life) to measure false check-ins per hour. Without them
  nothing can be promoted.
- **Audio end to end**: replay uses words already heard; the mic, Whisper and a breathless or
  Hindi/Telugu speaker are not tested together.
- **Witness reports** ("he collapsed") are matched (`cards._OTHER`), but the incident is not yet
  attached to the person reported about rather than the speaker.
- No rule yet for: faint backward, head to chest from the body, shaking with hands hidden,
  stillness. Each waits for recordings.

---

## 2. Job 2: know what to do, and when (procedures and knowledge)

### What exists

| Part | Where | What it does |
|---|---|---|
| 7 emergency cards | `gesture_control/cards.py` | stroke, chest, breathing, choking, seizure, unresponsive, fall. Steps "Awaiting medical review" |
| Report matching | `cards.urgent_report` | Words → card; rejects negations, hypotheticals, past talk |
| Escalation | `config.CHECKIN_*`, M3b | 20 / 35 / 45 s; urgent spoken report sends 10 s after Ruby finishes |
| Risk from the profile | `gesture_control/risk.py` `MATCHES` | Condition ↔ sign, can only make waits shorter |
| Health profile | `gesture_control/health_profile.py` | Age, conditions, medicines, allergies, doctor, blood group, hospital; per-part consent; Keychain |
| Ruby's medical behaviour | `Ruby training/personality.txt` | First responder, calm, one step at a time, 112 only for danger to life, never diagnoses |
| Alert sender | `gesture_control/sender.py` | WhatsApp → email → SMS, one contact at a time, follow-up on "I'm okay" |

Today Ruby's first-aid knowledge is whatever the OpenAI model knows, steered by the personality.
The cards' steps are written by us and await a doctor.

### What the research folder adds

| Item | File | Use |
|---|---|---|
| 6 draft SOPs with a template (scope, sources, first actionable evidence, conflicting evidence, expected action, decision clock, replay cases) | `medical-knowledge/SOP_DRAFTS.md` | The shape every card and rule should follow |
| ERC 2025 First Aid and Adult BLS, WHO–ICRC Basic Emergency Care | `publisher-files/guidelines/` | Source for card steps, each step cited to a section |
| India ERSS 2.0 (112), WHO prehospital form and emergency-care data dictionary | `publisher-files/operations/` | What an alert must carry; field names for incidents |
| MedlinePlus, 2,033 topics (offline XML) | `publisher-files/knowledge/` | Plain-language explanations Ruby can quote, locally, with the source |
| HealthBench, 5,000 conversations, 482 emergency-referral | `publisher-files/evaluation/` | Test that Ruby refers at the right time and does not diagnose (billed) |
| ED cohorts (NHAMCS 123,040 visits, MIMIC-ED demo) with complaint groups | `clinical-data/reference/` | Which presentations are common; how people describe them |
| CDC seizure triggers, stroke signs, choking, anaphylaxis, hypoglycaemia, CO | `RESEARCH.md` table | New cards and the questions Ruby should ask |

### Being proactive, safely

"Proactive" splits into three, each with a different rule:

| Kind | Example | Who decides |
|---|---|---|
| **Ask** | The camera saw a drop: "Are you okay?" | Deterministic rule (exists) |
| **Guide** | During an incident: one first-aid step at a time from a reviewed card; asking the right next question (breathing? can he speak? when was he last normal?) | Card text, reviewed; Ruby phrases it |
| **Anticipate** | Profile says insulin diabetes and he reports shaking: ask about sugar first; a medicine time from his profile; it has been hot all day and he is confused | Fixed rules in `risk.py`-style tables, reviewed; never the model |

### Gaps

- **Doctor review** of all cards, `MATCHES`, and higher-risk timings. Nothing has been reviewed yet.
- **Missing cards**: feeling faint, severe allergy, low sugar, heavy bleeding, sudden severe headache,
  speech loss, "something's wrong", head injury, heat, CO, pregnancy/postpartum. Decision 2 in the
  handoff (which auto-send).
- **Question trees**: what Ruby asks next per card (breathing, speech, last known well, injury), with
  the answers recorded as reports from a named speaker.
- **Knowledge with sources**: a local, versioned card library where each step carries its guideline
  and section, so Ruby says only reviewed steps during an incident.
- **Languages**: Hindi/Telugu safety words await a native speaker (`docs/languages/SAFETY_WORDS.md`).

---

## 3. Job 3: beyond the camera (hardware, documents, history)

The research folder barely covers this job. What exists is mostly in plans.

### What exists or is planned

| Part | Where | State |
|---|---|---|
| Sensor list: depth, IMU, smartwatch, pulse oximeter, ECG, bed/chair, room sensors | `SCOPE.md` §3 | Scope only |
| Rooms: grandmother's room camera, Wi-Fi satellite later | `docs/rooms/PLAN.md` | R1 built |
| Mirror satellite (Pi Zero 2 W) | `docs/mirror/SCOPE.md` | Draft |
| Canon 200D, more cameras | `docs/FUTURE.md` | Parked |
| Cross-platform (Windows) | `docs/ecosystem/PLAN.md` | Plan |
| Health profile per person | `health_profile.py` | Built (what the person said, not records) |
| Body measurements per person | Family notes in the local vault | Built (scan SOP) |
| Episode/incident logs | `observations.py`, incident logs | Built, per incident |
| Synthea synthetic records (CSV/FHIR) | `clinical-data/raw/synthea/` | Test data for a record format |

### The questions job 3 has to answer before any code

**Hardware**

- Which devices first, and how they reach the Mac: Bluetooth LE pulse oximeters and heart-rate straps
  (standard profiles exist), a blood-pressure cuff, a glucose meter or CGM, a smartwatch, a
  mmWave radar (presence, breathing, fall without a picture), bed/chair pressure.
- Apple Watch data lives in HealthKit on the iPhone; the Mac has no HealthKit store, so it would need an
  iPhone companion or an export. To check.
- Each device becomes a sensor module producing Measurements with a source and quality grade (AGENTS
  "Architecture"). A device reading is a measurement, not a diagnosis; a missing one is unavailable.
- More sensors must raise evidence quality, not the number of alarms (SCOPE §3).

**Scans, X-rays and documents**

- Reading the **written report** of a doctor or lab (PDF, photo of a report) and keeping its findings
  with their source and date is a record task.
- Interpreting the **image itself** (an X-ray, CT, ECG strip) is diagnosis. That collides with the
  rule "never diagnose" and, in India, with CDSCO's software-as-medical-device guidance (SCOPE §29).
  The safe line to propose: Ruby reads and files what a clinician wrote, explains terms from a
  trusted source, and never gives her own reading of an image.
- Formats to support: PDF/photo reports, DICOM (scans), FHIR (structured records), and India's
  ABDM/ABHA health records. To research.
- Sending a document to OpenAI is a new kind of data leaving the Mac: needs an owner decision and an
  AGENTS.md line, like the held-thing photo. Local reading (OCR on the Mac) would avoid it.

**Medical history trail**

- One timeline per person: profile (what they said), documents (what a clinician wrote, with source),
  device readings, incidents and their outcomes, medicines.
- Where it lives: today the profile is in Keychain and family notes in the vault. A medical record
  needs encryption, consent per person, deletion, and must never reach GitHub or Aevron.
- What "proactive around the person" may do from history: remind, ask, shorten waits, add the right
  card steps, tell the contacts the right facts in an alert. Never conclude a condition.
- Consent: grandmother's records only with her agreement (rooms decision).

---

## 4. Where each part of the system gets its inputs

| System part | Job 1 | Job 2 | Job 3 |
|---|---|---|---|
| Lab | MED cards, sidecars, onset latency, per-hour false alarms | SOP replay cases | Device readings replayed like landmarks |
| Medical layer (production) | Promoted rules only | Cards, question trees, risk tables | Device sensors, history-based timings |
| Ruby | Says what was seen, in words | Reviewed steps, MedlinePlus, HealthBench-tested | Explains documents, reminders from history |
| Gesture control | Cursor let go during a check-in (built); RW40/MED41 | none | none |

---

## 5. Owner's answers (9 December 2026)

1. **`recordings/rw01` was not a nap.** Its label is back to RW01 (backup of the old manifest beside
   it). Under RW01 it opens a lean check-in at 39.3 s, but the take ends at 65.6 s, before the 45 s
   send: too short to score, not a missed faint. (5 December's note had called it a nap.)
2. **Doctors:** the owner knows a couple of doctors and will have them review the cards, `risk.py`
   matches and timings.
3. **Documents and images, later phase:** the medical layer or Ruby may read, analyse and explain what
   reports, X-rays and other medical documents are trying to tell. The reading and analysis must be
   very strong and up to date. When built, it needs its own AGENTS.md lines (what may leave the Mac,
   how analysis is worded so it explains without concluding a diagnosis on its own, how it is
   evaluated and kept current).
4. **No devices or sensors at home yet.**
5. **Job 3 research:** being done into `medical-emergency-research/` (devices, Indian health records
   and formats, AI for documents and images, regulation and privacy, history and proactive care).

6. **Nothing medical goes to OpenAI for analysis** (owner, 9 December 2026): reports, X-rays and
   other medical documents are read and analysed only by an open model running on the Mac, in a
   later phase, once one is strong enough (the research names MedGemma as the current candidate).
7. **Storage:** the owner worries local storage will make the Mac heavy; options are being explored
   (measured 9 December: all 137 recordings 983 MB, 469 GB free).

Still open: the four items from the 9 December handoff (yes/no answers, new cards, volume check,
confused "I'm fine").
