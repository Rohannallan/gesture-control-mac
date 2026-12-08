# What real emergencies look like, and what the scenarios missed

9 December 2026. A review of every scenario in `SCENARIOS.md` against how these events happen in
real life, done before the owner records the next takes. Medical facts here are from public
sources, listed at the end. Nothing here is a diagnosis or a detector: it is what the recordings
must look like, and what each part of the system must do, so the tests are realistic.

## 1. What the research says, in numbers to act by

| Event | How it really looks | Timing to act | Source |
|---|---|---|---|
| Faint (syncope) | Often warning signs first: yawning, sweating, feeling warm, blurred vision, nausea. Limp fall (loss of tone). About half of faints have a few jerks: usually under 10, uneven, in different limbs; eyes may roll up | Out for about 12 s on average, under 30 s; comes round quickly | Mount Sinai; Cleveland Clinic; video-EEG study (10/20 rule); videometric study of 56 faints |
| Seizure, tonic-clonic | Stiffening, then rhythmic jerking: usually more than 20 jerks, often 48. Then slow deep breathing and confusion for minutes | 1–2 minutes of jerking; 112 if over 5 minutes | Same study; Epilepsy Australia; CDC (cards.py) |
| Seizure, focal with impaired awareness | Staring, lip smacking, chewing, swallowing, fumbling or picking with the hands; no answer; confused after | 30 s to 2 min, sometimes up to 10 | StatPearls; HealthLinkBC |
| Cardiac arrest | Sudden collapse with no warning. About 1 in 8 have seizure-like movement at the start; about 1 in 5 have agonal gasps: irregular, gasp-like breaths that bystanders mistake for breathing | Gasps every few seconds, getting weaker | Resuscitation Plus 2021; AHA; EMD journal |
| Stroke | Sudden face, arm or speech change. Typing and texting can be the first or only sign: garbled typing the person does not notice | Sudden onset; the time it started matters | Case reports (dystypia, dystextia); Mayo Clinic |
| Asthma attack | Leans forward on the hands (tripod), cannot finish a sentence, fast shallow breathing | Minutes | Red Cross; UF Health |
| Severe allergy | Trouble breathing, swelling of the face or throat, hives, after food | Minutes | Red Cross; Better Health |
| Choking, complete | Cannot speak, cough or breathe: silent | Seconds | Red Cross |
| Low blood sugar | Sweating, shaking, then confusion, irritability, clumsiness, and in some people only confusion | Minutes | Mayo Clinic; HealthLinkBC |
| Fall and long lie | Many cannot get up after a fall; living alone makes it worse; an hour or more on the floor brings its own harm | Hours if nobody knows | BMJ cohort of people over 90; scoping review |
| Camera fall detection | Lab results are good; real homes have far more ordinary movement than any dataset, and sitting or lying down abruptly is the usual false alarm | | Fall-detection reviews |

## 2. What this changes in the recordings

The first takes were acted as a single clean pose held still. Real events are not:

1. **Warning first, then the event.** A faint usually has 10–30 s of warning (yawning, hand to the
   face, gripping the desk). Record it (RW22). Ruby should one day see the warning; for now the
   recording must at least contain it so the rules are not tuned on clean drops.
2. **A few jerks are a faint, not a seizure.** Under 10 uneven jerks then limp is a faint (RW21);
   rhythmic jerking for a minute or more is a seizure (RW24). RW06 acted neither length.
3. **Struggling and stillness both happen** (owner, 8 December). RW36 is RW05 struggling; RW23 is
   still with gasps. The gasps of RW23 are the most dangerous detail: a body that heaves every few
   seconds is not someone recovering, and must never end a check-in.
4. **Half answers.** "I'm o..." then silence is not an answer (RW37). A confused "I'm fine" from
   someone with low sugar is the one answer Ruby will wrongly accept today (RW30): known limit.
5. **The person may not be able to speak at all.** Choking (RW31), a stroke taking words away
   (RW27): only the signs work there. Ruby must never require speech.
6. **Out of view is common.** Standing up dizzy and falling behind the chair (RW32), calling from
   the floor (RW33), shouting from the next room (RW34).
7. **The look-alikes need minutes, not seconds.** A video watched still for minutes (D27) is the
   hardest false alarm for any stillness rule; record several minutes each.
8. **The two cameras are recording.** For each take, also note where the Kreo is. A slump seen from
   the side is mostly the tracker's guesses (two_camera_takes.md).

## 3. What each part had missed, and what is now fixed

### Ruby (speech)

| Missed detail | Real situation | Now |
|---|---|---|
| Her countdown started while she was still talking | The card plus her offer take about 8–15 s to say; "I'm okay" over her voice is not heard, so only about a second was left to cancel | **Fixed**: she tells the camera session when she has finished her offer, and the 10 s count from then (`URGENT_SPEECH_MAX_S` 20 s if she never says) |
| "Help!", "somebody help", "I'm not okay", "call 112", "emergency" did nothing | What people actually shout | **Fixed**: they ask for help |
| "I'm OK", "I'm alright", "I'm good", "I'm okay, thanks", "don't send it", "cancel the alert" did nothing | How people actually answer | **Fixed**: they answer "I'm okay" |
| "Can you help me with my email" during a session asked for help: in production a real alert | Ruby is his assistant; "help me with" is said every day | **Fixed**: an answer to a check-in must be the whole sentence (filler words aside) |
| "I cant breathe" without the apostrophe, "can't breathe" without "I" | Speech-to-text drops apostrophes; gasping drops words | **Fixed** |
| Asthma attack, throat closing, "I can't get up", "Dad is unconscious" (no "my") | Common wordings | **Fixed**: matched to the breathing, fall and not-responding cards |
| "Yes" and "no" to "Are you okay?" | The most natural answer | **Open (decision 1)**: "yes" also confirms Mac actions and "no" is ambiguous; today Ruby waits and sends |
| "I feel faint", "I'm going to pass out", "my sugar is low", "I'm bleeding", "something's wrong", "I feel strange" | Real warning words | **Open (decision 2)**: need new cards, and each would now send on its own after 10 s |
| Hindi and Telugu: "bachao", "madad karo" | In distress people use their first language | **Open**: with the language work (languages-hindi-telugu) |
| A joke or the TV saying "I can't breathe" | It will open the card and count down | Accepted: that is what the 10 s to cancel is for (D32, D37) |
| Muted Mac or headphones | He cannot hear the check-in and so cannot answer it | **Open (decision 3)**: Ruby could check the volume and the output device when watching starts (E13, E14) |

### Medical layer and the lab

| Missed detail | Now |
|---|---|
| A stare with small movements (RW07, RW25) gets nothing | Open: head stillness separates it clearly in RW07, but videos and reading look the same; needs D27 and D28 recorded for minutes |
| A faint that wakes in 20 s should end the check-in, not send | Done 8 December: recovery for 5 s ends it (RW21 checks it) |
| Agonal gasps must not count as recovery or as an answer | Today recovery needs the face in view and sitting or standing for 5 s, which gasps on the desk do not give. RW23 checks it |
| Falls behind the chair, out of view | Out of view is not an answer; RW32 checks whether a drop is seen first |
| Faint backward (RW02), off the chair (RW04), bed (RW39), bleeding (RW38), stroke typing (RW26) | Listed as emergencies no rule catches yet |
| The activity readout said "moving" for a still, slumped person | Fixed 9 December |

### Gesture control

| Missed detail | Now |
|---|---|
| In combined mode a slumped hand, a fumbling one (RW25) or a jerking one (RW24) could click or drag on whatever is open: send a message, close a window | **Fixed**: while Ruby checks on something the camera noticed, or sends because nobody answered, the cursor is let go and paused, and comes back when it ends. Someone who spoke or signed keeps the cursor: they may need the Mac to call for help (`SandboxAssist.holds_cursor`). It matters once pose rules are promoted; until then production check-ins come only from words |
| A drag held when the hand falls | Already let go when the hand is lost (V1 safety); RW40 records it |

## 4. Decisions for the owner

1. **"Yes" and "no".** Proposal: only while a check-in is open and Ruby has asked "Are you okay?",
   "yes" means "I'm okay" and "no" means "I need help"; at any other time they stay Mac answers.
2. **New spoken cards**: feeling faint, severe allergy, low blood sugar, heavy bleeding, and "something
   is wrong" or "I feel strange". Each needs reviewed guidance, and each would now send on its own
   after 10 s. Do you want all of them to send, or some only to show guidance and ask?
3. **Volume check.** Ruby says at the start of watching if the Mac is muted or too quiet for her
   check-in to be heard, and which device she will speak through.
4. **Confused "I'm fine".** Accept it as today, or, after a seizure-like or drop check-in, ask once
   more a minute later ("Just checking again, are you okay?").

## 5. Record next, in this order

1. Look-alikes, several minutes each: D27, D28, D01, D02, D13, D15, D16, D29, D31.
2. Faints done right: RW21, RW22, RW23, RW36, RW37.
3. Seizures done right: RW24 (over 20 rhythmic jerks), RW25.
4. Out of view: RW32, RW33, RW34.
5. Speech: RW28, RW29, RW35, D32, D35, D38.
6. Combined mode: RW40.

## Sources

- [Differentiating motor phenomena in tilt-induced syncope and convulsive seizures](https://pubmed.ncbi.nlm.nih.gov/29549227/)
- [Syncope: a videometric analysis of 56 episodes](https://pubmed.ncbi.nlm.nih.gov/8053660/)
- [Cleveland Clinic: convulsive syncope](https://my.clevelandclinic.org/health/diseases/convulsive-syncope)
- [Epilepsy Australia: convulsive syncope vs seizure](https://www.epilepsy.org.au/convulsive-syncope/)
- [Mount Sinai: syncope](https://mountsinai.org/health-library/condition/syncope)
- [StatPearls: focal impaired awareness seizures](https://www.ncbi.nlm.nih.gov/books/NBK519030/)
- [HealthLinkBC: focal impaired awareness seizures](https://www.healthlinkbc.ca/healthwise/epilepsy-focal-impaired-awareness-seizures)
- [Seizure-like activity at onset of cardiac arrest (Resuscitation Plus 2021)](https://doaj.org/article/c819f2e75aa24e8683ed0906689c1258)
- [AHA: what cardiac arrest looks like](https://www.heart.org/en/news/2023/02/09/this-is-)
- [Agonal respiration](https://Www.Wikipedia.org/wiki/Agonal_breathing)
- [Henry Ford: garbled texts may signal stroke](https://www.henryford.com/blog/2026/04/dystextia-garbled-texts-may-sign-stroke)
- [Mayo Clinic: aphasia can be the first sign of stroke](https://newsnetwork.mayoclinic.org/discussion/mayo-clinic-q-and-a-aphasia-can-be-the-first-sign-of-stroke)
- [Red Cross: asthma attack](https://www.redcross.org/take-a-class/resources/learn-first-aid/asthma-attack)
- [Red Cross: anaphylaxis](https://www.redcross.org/take-a-class/resources/articles/anaphylaxis-awareness-and-response)
- [Mayo Clinic: diabetic hypoglycemia](https://www.mayoclinic.org/health/diabetic-hypoglycemia/DS01166)
- [BMJ: inability to get up after falling, people over 90](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC2590903/)
- [Concept of the term long lie: a scoping review](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10463813/)
- [Camera fall detection and realistic datasets](https://pmc.ncbi.nlm.nih.gov/articles/PMC5751723)
