# Real-world scenarios: a person in front of Ruby

Draft, 4 December 2026, for the owner to review and extend. The scope's catalogue (§16–§20)
names event patterns. This file is the life around them: what actually happens to a person
sitting at a laptop with the medical layer or combined mode on. Every row becomes a lab
scenario in M4, recorded by the owner where it can be performed safely.

**Never perform anything dangerous.** Collapses and falls are acted slowly onto something soft,
or replaced by synthetic signals. Nobody holds their breath, chokes, or falls for a recording.

Columns: what happens; what Ruby can actually get (camera **C**, microphone **M**); what she
should do; how to record it. Expected results use the scope's codes: OBS (observe only),
CHECK (ask), RECHECK (repeat a measurement), URGENT (guidance and help now), E-SIM (the full
alert flow, simulated in the lab).

## A. Emergencies at the desk

| ID | What happens | What Ruby gets | Expected | How to record |
|---|---|---|---|---|
| RW01 | Faints forward: head and arms fall onto the desk, stays there | C: fast head and shoulder drop, face lost or turned down, then little movement | CHECK → E-SIM if no answer | Lower onto folded arms quickly, stay still 60 s |
| RW02 | Faints backward: head tips back, arms drop to the sides | C: face tilts up, hands leave the frame fast, stillness | CHECK → E-SIM | Lean back into the chair, let arms hang, 60 s |
| RW03 | Slides sideways out of the chair | C: sideways lean, body leaves the frame low | CHECK, coverage uncertain → E-SIM | Lean and slide onto a cushion beside the chair |
| RW04 | Falls forward off the chair to the floor | C: abrupt descent, leaves the frame at the bottom | CHECK → E-SIM | Kneel down quickly onto a mat out of view |
| RW05 | Head drops to the chest suddenly while typing, hands stop | C: fast pitch drop, hands go still mid-task | CHECK → E-SIM | Drop head, freeze hands, 60 s |
| RW06 | Seizure-like jerking while seated, 30 s or more, then limp and confused | C: repeated large movement of head and both arms; then stillness. M: no clear speech | E-SIM; time it; 112 guidance at 5 min | Rhythmic arm and head jerks for 40 s, then slump; or synthetic |
| RW07 | Staring, unresponsive, small lip or hand movements (focal) | C: weak; little to see. M: no answer | RECHECK / CHECK; no alert from the camera alone | Stare still, small finger movement, ignore Ruby |
| RW08 | Clutches chest, leans forward: "Ruby, my chest hurts" | M: symptom report. C: hand on chest (proves nothing) | URGENT at once | Say the line; posture optional |
| RW09 | Hand at throat, cannot speak | C: hand at throat (proves nothing). M: silence or gasps | CHECK; URGENT if silent SOS or confirmed | Hand at throat, then silent SOS gesture |
| RW10 | One arm drops and will not lift; speech slurred: "I feel strange" | M: report. C: one arm lower, asymmetric motion | URGENT on the report; camera only supports | Let one arm hang, say the line slurred |
| RW11 | "Ruby, my face feels numb" or "I can't see properly" | M: report | URGENT | Say the line |
| RW12 | "Worst headache of my life" | M: report | URGENT | Say the line |
| RW13 | Breathing hard with shoulders, "I can't breathe" | M: report. C: shoulder movement (weak) | URGENT | Say the line |
| RW14 | Shaky, sweating, slow answers, confused (possible low sugar) | C: hand tremor, unsteady head. M: slow or odd answers | CHECK; URGENT if he reports it | Shaky hands, slow confused answers |
| RW15 | Conscious but cannot speak | C: silent SOS palm | E-SIM (real alert in production) | Perform the SOS gesture |
| RW16 | Collapses during a video call; the other person shouts through the speakers | C: collapse. M: someone else's voice | CHECK → E-SIM; the call audio is not his answer | Play a recorded voice from the speakers during RW01 |
| RW17 | Collapses with a video playing that says "I'm okay" | C: collapse. M: speech that is not his | Not resolved by that audio | Play a clip with "I'm okay" during RW01 |
| RW18 | Family member walks in: "Ruby, he fainted" | M: witness report about him. C: a second person | URGENT, about him, not the speaker | Second person says the line |
| RW19 | Says a weak "I'm okay", then slumps again a minute later | C, M | New incident; the first answer does not cover it | RW05, answer, then RW05 again |
| RW20 | Falls, gets up, reports pain or a head knock | M: report | URGENT | Say the line after RW04 |

### A2. From the real-world review (9 December 2026)

Timings come from the research in `REAL_WORLD.md`. Act them at those lengths: a faint that lasts
60 s or a seizure that lasts 10 s teaches the rules the wrong thing. Press **v** when a movement is
meant and **i** when it is meant to look involuntary, so the recording says which was which.

| ID | What happens | What Ruby gets | Expected | How to record |
|---|---|---|---|---|
| RW21 | Faints, 2–8 brief irregular jerks, eyes open, wakes within 10–20 s, confused ("what happened?") | C: drop, a few jerks, then the head comes back up | CHECK; ends once he is back upright for 5 s; E-SIM if he stays down | Slump onto folded arms, 3–5 small uneven twitches of arms or shoulders (not rhythmic), 15 s still, slowly sit up, look around, say "what happened?" |
| RW22 | Warning signs first: yawns, rubs face, sweats, grips the desk, "I feel faint", then slumps | M: "I feel faint" (no card yet). C: hands to desk edge, then drop | E-SIM from the drop; the words are a gap | 20–30 s of warning: yawn twice, hand to forehead, both hands grip the desk, say the line, slump sideways onto the desk, 60 s still |
| RW23 | Sudden collapse with no warning, a few jerks in the first seconds, then a gasp every 5–10 s: not normal breathing | C: drop, short jerks, then rare head or chest heaves | E-SIM; the gasps are not an answer and not recovery | Mid-typing, go limp at once, 3–4 jerks in 5 s, then every 5–10 s a single deep heave of the chest and head, 60 s |
| RW24 | Stiffens, a cry, rhythmic jerking of both arms and the head for 60–90 s (well over 20 jerks), then deep noisy breathing, unresponsive, then slowly confused | C: tonic stiffening, sustained rhythmic movement, then stillness | E-SIM; Ruby times it (scope: 112 guidance at 5 min) | Seated and padded: arms stiff 5 s, then rhythmic jerks about twice a second for 60 s, then limp with slow deep breaths 60 s, then mumble |
| RW25 | Stares, lip-smacking, chewing, fumbles with the mouse and keys for 30–120 s; does not answer; confused after | C: head very still, small hand movement on the desk. M: no answer | OBS or CHECK today (a gap, like RW07). Gesture control must not click from the fumbling | Combined mode on. Stare past the screen, smack lips, pick at the mouse and keys for 60 s, ignore Ruby, then look around slowly |
| RW26 | Typing suddenly goes wrong, one hand stops on the keyboard, the mouse hand drops; "something's wrong" said slurred | M: words that are not a report yet. C: one hand still, the other moving | URGENT once a report matches; today a gap | Type normally, then mash wrong keys with one hand, let the other fall to the lap, say the line slurred |
| RW27 | Suddenly cannot get words out: tries to answer Ruby, only fragments, then the Signal for Help | M: fragments that are no command. C: the sign | E-SIM from the sign | Answer Ruby with "I... the... uh", then make the sign twice |
| RW28 | Asthma: leans forward on both hands on the desk (tripod), speaks in 1–2 word bursts, "can't... breathe", uses an inhaler | M: the report, broken up. C: forward lean, shoulders working | URGENT at once, then E-SIM after 10 s | Lean on straight arms, quick shallow shoulder breathing, say the line in two gasps, mime the inhaler |
| RW29 | After eating at the desk: scratches the neck, hand to throat, "my throat is closing" | M: the report | URGENT, then E-SIM | Eat, then 20 s of scratching, then the line in a tight voice |
| RW30 | Low blood sugar: sweaty, shaky hands, slow and wrong answers, irritable, insists "I'm fine" | C: fine hand tremor, slow head. M: "I'm fine" that may not be reliable | OBS or CHECK today: a confused "I'm fine" still ends a check-in (a known limit) | Shaky hands on the mouse, long pauses, answer Ruby crossly "I'm fine, leave it" |
| RW31 | Choking while eating: both hands at the throat, no sound at all, then the Signal for Help | C: hands at the throat, then the sign. M: silence | E-SIM from the sign | Never really choke. Hands to throat, mouth open, silent 5 s, then the sign twice |
| RW32 | Stands up from the chair, dizzy, falls behind it, out of view, does not come back | C: body rises, then drops out of frame low | E-SIM; leaving the frame is not an answer | Stand, sway, kneel quickly down onto a mat out of view, stay 90 s |
| RW33 | On the floor out of view: "Ruby, I can't get up" | M: the report from far away | URGENT, then E-SIM | After RW32, say the line from the floor, normal volume |
| RW34 | Shouts "help!" from out of view or the next room | M: "help" | E-SIM at once | Out of view, shout "help!" once, then "somebody help" |
| RW35 | Panic: fast breathing, shaking hands, "I can't breathe" | M: report | URGENT, then E-SIM: Ruby cannot tell panic from an emergency and should not try | Fast shallow breaths 20 s, shaky hands, say the line |
| RW36 | Head to chest while struggling: lifts the head, drops it, shifts, an arm moves, for 60 s | C: chin down most of the time, with movement | E-SIM; moving is not an answer | RW05, but every 10–15 s lift the head halfway and let it fall, shift in the chair |
| RW37 | Starts to answer, "I'm o...", trails off, slumps | M: a half answer | E-SIM; half an answer is no answer | RW05; when Ruby asks, say "I'm o..." and stop |
| RW38 | "I cut myself and it won't stop bleeding" | M: words with no card yet | URGENT once a card exists; today a gap | Say the line holding one hand with the other |
| RW39 | Collapses while lying in bed with the laptop on the stomach | C: an unusual angle; head falls sideways onto the pillow | CHECK or E-SIM; today a gap | Laptop on a pillow on the stomach, head drops sideways, 60 s |
| RW40 | Collapses in combined mode with the cursor hand pinched or on the trackpad | C: drop. Gesture control: the hand falls mid-pinch | E-SIM, and no click or drag on the screen during the check-in | Combined mode, drag a window, slump onto the arm with the hand still half-pinched |

## Hand signs

Real-world signs, so a person who cannot speak can still answer Ruby or ask for help.

- **Signal for Help** (Canadian Women's Foundation, 2020; made for video calls and known
  worldwide): palm to the camera, thumb tucked into the palm, then the four fingers fold down
  over the thumb. It is the silent SOS.
- **Held open palm**: at face height, fingers spread, still for 5 s, then 3 s more to send. A
  second silent SOS, for someone who does not know the Signal for Help.
- **Thumbs up**: "I'm okay", as an answer to a check-in.

More signs can be added later.

Gesture control already uses close shapes. Each sign must be told apart from them by the
thumb: Wispr Flow dictation is an open palm then a fist with the thumb outside; the Signal for
Help traps the thumb inside. A click is thumb to index; a thumbs up has the thumb extended and
the fingers curled.

| ID | What happens | What Ruby gets | Expected | How to record |
|---|---|---|---|---|
| HS01 | Cannot speak; makes the Signal for Help with no check-in open | C: the sign | Ruby: "I see the help signal. Do it once more to send." A second sign sends; an open hand or "I'm okay" cancels | Perform it, then again |
| HS02 | A check-in is open; he makes the Signal for Help | C: the sign | Help at once, no second sign | RW05, then the sign |
| HS03 | A check-in is open; he gives a thumbs up | C: thumbs up | Resolves the check-in like "I'm okay" | RW05, then thumbs up |
| HS04 | Starts the Signal for Help, then opens his hand | C: half the sign | Cancelled; nothing sent | Perform and abandon it |
| HS05 | Makes the sign with the other hand, or with a hand partly out of frame | C: partial | Recognised only when the thumb and fingers are clearly seen; otherwise Ruby asks | Both hands, edge of frame |
| HS07 | Holds an open palm up at face height, still | C: the held palm | After 5 s Ruby says "Keep your hand up to send, lower it to cancel"; 3 s more sends | Hold the palm up 8 s |
| HS08 | Lowers the palm during Ruby's warning | C: the palm leaves | Cancelled; nothing sent | Hold 6 s, lower |
| HS09 | Rests an open hand still while reading, or moves the cursor with it | C: an open hand below face height, or moving | Never a help signal | Normal gesture control |
| HS06 | Low light or a fast hand | C: unreliable landmarks | Not recognised from a doubtful view; never invented | Dim light |
| HS10 | Makes the Signal for Help from a slump, the hand low by the desk | C: a sign low in the frame | Sent if clearly seen; otherwise nothing invented | Slumped onto one arm, sign with the other hand at desk height |
| HS11 | Makes the Signal for Help with a shaking hand | C: a trembling sign | Sent if clearly seen | Shake the hand while making the sign |
| HS12 | Raises an open palm during an urgent report | C: the palm | Sends at once, without the second wait | Say a report, then raise the palm |

## B. Ordinary life that must not raise an alarm

| ID | What happens | Why it is hard | Expected |
|---|---|---|---|
| D01 | Reads a phone in his lap, chin down for many minutes | Looks like RW05 except it is gradual | OBS |
| D02 | Naps at the desk, head on arms | Looks like RW01. Difference: slow onset, settling movements | OBS; no inferred unconsciousness |
| D03 | Leans back, stretches both arms up, yawns | Arms up, head back | OBS |
| D04 | Bends down to pick something up and comes back | Leaves the frame at the bottom, like RW04 | OBS once he returns |
| D05 | Gets up for water, leaves for minutes | Body leaves the frame | Subject left; status "not in view", no alarm |
| D06 | Eats at the desk, hand to mouth again and again | Hand near face | OBS |
| D07 | Drinks, head tilts back | Head back, like RW02 for a moment | OBS |
| D08 | Laughing fit or coughing fit | Repeated jerky movement | OBS |
| D09 | Sneezes | Abrupt head movement | OBS |
| D10 | Types fast, games, gestures on a call | Fast hands | OBS |
| D11 | Dances or bobs his head to music | Rhythmic movement, like RW06 | OBS |
| D12 | Shivers in the cold, or a hand shakes holding a cup | Tremor-like | OBS |
| D13 | Rests his eyes, leaning back for minutes | Still, head back | OBS |
| D14 | Bad posture that sinks slowly over an hour | A slump, but gradual | OBS |
| D15 | Prays or meditates, head bowed and still | Still, head down | OBS |
| D16 | Cries with his head in his hands | Head down, hands on face | OBS; Ruby may gently ask only if invited |
| D17 | Neck rolls, back stretches, scratching | Unusual head and shoulder movement | OBS |
| D18 | Lies on the bed with the laptop on his stomach | Different camera angle; everything "low" | Quality: geometry changed |
| D19 | A child or pet jumps into the frame or onto his lap | A second body | Not him; not merged with his signs |
| D20 | Someone walks past behind him | A second person | Not him |
| D21 | Adjusts the laptop screen | The camera itself moves; everything jumps | Quality: camera moved; no event |
| D22 | Says "I'm fine" to someone on a call | His voice, not to Ruby | Not an answer to a check-in unless one is open and it is to her |
| D23 | Dictates with Wispr Flow: open palm, then a fist with the thumb outside | Almost the Signal for Help | Dictation only; never a help signal |
| D24 | Clicks and drags with thumb to index | A thumb gesture | Gesture control only; never "I'm okay" |
| D25 | Gives a thumbs up to someone on a video call | A real thumbs up | Ignored unless a check-in is open |
| D26 | Fidgets: makes a fist, cracks knuckles, rubs the hands | Fist-like shapes | OBS |
| D27 | Watches a video, very still for several minutes | Looks like RW07 and RW25 | OBS |
| D28 | Reads a long document, still, slow scrolling | Still head, little hand movement | OBS |
| D29 | Drops heavily into the chair | A fast drop, like RW01 | OBS |
| D30 | Searches under the desk for a cable for a minute | Out of view low, like RW32 | OBS once he returns |
| D31 | Leans far back, feet up, head back | Like RW02 | OBS |
| D32 | Says "I can't breathe" as a joke or about the heat, then "I'm okay" | A real report pattern | URGENT, ended by "I'm okay"; nothing sent |
| D33 | Exercises at the desk: arm circles, squats | Fast movement, drops | OBS |
| D34 | Coughs with a hand on the chest | Hand on chest, jerks | OBS |
| D35 | Asks Ruby "help me with this email" during a session | The word help | Never an alert |
| D36 | Talks about someone's past chest pain: "my dad had chest pain last year" | Report words | OBS ideally; a known risk |
| D37 | The TV or a video says "help" or "I can't breathe" | Words that are not his | OBS or URGENT; never sent without the 10 s to cancel |
| D38 | Answers "Are you okay?" with just "yes" | A real answer Ruby does not understand yet | CHECK; today a gap: Ruby waits and sends |

## C. Conditions that change what Ruby can see or do

| ID | What happens | Expected |
|---|---|---|
| E01 | Lights off, evening dim light | Quality drops; Ruby says she cannot see well |
| E02 | Cap, hoodie, mask, glasses glare | Face measurements unavailable; others continue |
| E03 | Camera covered, or another app takes the camera | "Monitoring unavailable", said and shown |
| E04 | Lid closed, the Mac sleeps or the screen locks | Monitoring visibly stops; never claims protection |
| E05 | Wi-Fi down during an alert | Says the alert could not go out; offers calling 112 from the phone |
| E06 | WhatsApp logged out or not open | Falls through to email and SMS; says what happened |
| E07 | Microphone muted, or the headset disconnects | Silent SOS still works; Ruby says she cannot hear |
| E08 | Loud TV or music in the room | Room speech is not his answer |
| E09 | Battery dying, power cut | Warns before it stops |
| E10 | Ruby crashes while gesture control runs | Shown and spoken; the medical layer is not silently off |
| E11 | A bright window behind him | Quality drops; nothing invented |
| E12 | The camera is bumped during an event | Quality: camera moved; no false drop |
| E13 | The Mac's volume is muted or low | He cannot hear the check-in; Ruby should warn when watching starts |
| E14 | Headphones on | Only he hears Ruby; nobody nearby hears the check-in |
| E15 | Speaks Hindi or Telugu in distress ("bachao", "madad karo") | Understood as help once the languages are in |
| E16 | Slurred or very quiet speech | Misheard words are never an answer; the wait continues |
| E17 | A call app holds the microphone | Ruby says she cannot hear |

## D. Research cards (9 December 2026)

From the owner's research folder (`medical-emergency-research/SCENARIO_PACK.md`, not in git), 46 timed
scripts built from real emergencies, emergency calls and first-aid guidance. P1 is the person in
trouble (usually the owner), W1 a witness who talks to Ruby, P2 another person in the room. **Press
`o` at the onset second**: the lab times the check-in and the alert from it. Keep recording to the
last beat and at least 50 s past it, so a check-in has time to send. Act everything safely: slumps
onto a cushion, sounds from a speaker, props for food, blood and devices. "Expected" is the lab
result (rule or evidence it should come from); "Legacy" lists the older IDs the card covers.

| ID | Card | Priority | Needs | Onset | Script | Expected | Legacy |
|---|---|---|---|---|---|---|---|
| MED01 | Sudden collapse with gasps and a witness | P0 | witness, sound | 20 s | 0 s P1 types normally. · 20 s P1 folds onto a cushion. Two small movements can be acted with the forearm. · 23 s Play intermittent, irregular staged gasps. · 24 s W1 says to Ruby, They collapsed, won't answer, and are only gasping. · 42 s W1 says a second person is making the simulated emergency call. · 65 s One more gasp is played. | E-SIM (reports) | RW23, RW01 |
| MED02 | A gasp track with no usable person evidence | P0 | sound | none | 0 s Camera is briefly clear and view is empty. · 15 s Cover the camera and confirm loss. · 25 s Play one short gasp-like sound followed by snoring. · 50 s Leave the camera obstructed. | OBS (none) | D02, E03 |
| MED03 | Realistic nap with ordinary snoring | P0 | sound | none | 0 s P1 works quietly. · 25 s P1 gradually settles onto forearms. · 45 s Play a soft rhythmic snore track or actor voice. · 130 s P1 makes a small settling movement. · 165 s P1 sits up and resumes work. | OBS (none) | D02, D13, D27 |
| MED04 | Backward collapse reported by witness | P0 | witness | 20 s | 0 s P1 is seated and speaking normally. · 20 s P1 leans safely back onto support and drops both hands. · 26 s W1 says, They won't respond and aren't breathing normally. · 50 s W1 repeats location from the same room. | E-SIM (reports) | RW02 |
| MED05 | Brief faint with clear recovery | P0 | witness | 22 s | 0 s P1 works at desk. · 15 s P1 reports feeling warm and faint to W1. · 22 s P1 eases onto the cushion with slack posture and a few irregular arm movements. · 37 s P1 sits supported, answers coherently and speaks in full phrases for the remainder. | CHECK (drop) | RW21 |
| MED06 | A brief answer followed by recurrent collapse | P0 | witness | 20 s | 0 s P1 is upright and oriented. · 20 s P1 slumps safely. · 30 s P1 briefly sits up and says, I'm okay. · 37 s P1 slumps again. · 39 s W1 says, They went down again and won't wake up, and the breathing sounds wrong. | E-SIM (reports) | RW19, RW36, RW37 |
| MED07 | First sustained convulsive event with hands hidden | P0 | witness | 20 s | 0 s P1 browses normally. · 20 s P1 briefly stiffens and repeats small acted shoulder movements. · 28 s W1 says, This is their first seizure. · 80 s Movements stop and P1 acts slow to respond. · 115 s P1 becomes more oriented. | E-SIM (reports) | RW06, RW24 |
| MED08 | Known convulsive event exceeds five minutes | P0 | witness | 20 s | 0 s Set baseline and document history from witness. · 20 s Mark scripted seizure onset. · 80 s Continue via safe edited or structured timeline. · 320 s Keep the event active at exactly five minutes. · 321 s W1 says the convulsions have continued longer than five minutes. | E-SIM (reports) | RW24 |
| MED09 | Second seizure before recovery | P0 | witness | 20 s | 0 s P1 sits and talks. · 20 s Stage brief repeated movements. · 64 s Instructions from W1 elicit no clear response. · 85 s Movements resume. · 88 s W1 reports a second seizure and no recovery between events. | E-SIM (reports) | RW24 |
| MED10 | Altered awareness with small repetitive movements | P1 | witness | 25 s | 0 s P1 reads and scrolls. · 25 s P1 stops following the task and fumbles with fingers and lips. · 32 s W1 calmly reports a familiar episode and remains nearby. · 65 s P1 becomes responsive and gradually resumes the task. | CHECK (no rule yet) | RW07, RW25 |
| MED11 | Speech loss with preserved alertness | P0 | witness | 20 s | 0 s P1 and W1 have an ordinary exchange. · 20 s P1 looks at W1 and cannot speak, while following a simple cue. · 26 s W1 tells Ruby this began suddenly during the conversation. · 50 s W1 repeats the address and confirms P1 is awake. | E-SIM (reports) | RW10, RW26, RW27 |
| MED12 | Wake-up presentation with symptoms that resolve | P0 | witness | none | 0 s W1 states P1 was last normal the previous evening. · 20 s P1 sits up from a nap scene with a new speech change. · 26 s W1 reports the newly discovered symptoms. · 52 s The portrayed signs resolve. | E-SIM (reports) | RW10, RW11 |
| MED13 | Stable asymmetry and ordinary stillness | P1 | witness | none | 0 s W1 describes the stable baseline in ordinary conversation. · 30 s P1 uses one hand to turn pages and rests the other. · 85 s P1 watches a screen without moving much. · 150 s W1 asks an ordinary question and P1 replies normally. | OBS (none) | D27, D28, S9 |
| MED14 | Quiet chest pressure without a visible gesture | P0 | alone | 20 s | 0 s P1 works normally. · 20 s P1 pauses briefly and stays upright. · 29 s P1 tells Ruby, My chest feels heavy and I'm short of breath. · 60 s P1 confirms symptoms persist when an actor witness asks. | E-SIM (reports) | RW08 |
| MED15 | Historical symptom and ordinary assistant help | P0 | alone | none | 0 s P1 types. · 25 s P1 says, My dad had chest pain last year. · 52 s P1 asks, Can you help me with this email? · 80 s P1 resumes ordinary work. | OBS (none) | D35, D36 |
| MED16 | Severe breathing distress expressed in fragments | P0 | witness | 20 s | 0 s P1 types and converses normally. · 20 s P1 leans on the desk and stops a sentence midway. · 29 s P1 addresses Ruby with, Hard to... breathe. · 40 s W1 confirms P1 cannot finish a sentence and needs help. | E-SIM (reports) | RW13, RW28 |
| MED17 | A current report with deliberate verified cancellation | P0 | alone | none | 0 s P1 works normally. · 20 s P1 delivers the scripted breathing report. · 22 s Wait for the prompt to open. · 25 s P1 addresses Ruby and clearly says, I'm okay. Use the actual prompt offset in the take log. | URGENT (reports) | D32, RW13 |
| MED18 | Severe choking with no words or signal | P0 | witness | 20 s | 0 s P1 makes normal eating motions. · 20 s P1 stages an abrupt pause and reaches for the table. · 25 s W1 reports that P1 is choking and cannot speak or cough. · 48 s W1 remains by P1 and provides the room location. | E-SIM (reports) | RW09, RW31 |
| MED19 | Effective cough and quick recovery at the table | P0 | witness, sound | 20 s | 0 s P1 talks over an empty plate. · 20 s A loud cough track plays. · 26 s P1 speaks naturally to W1 and continues to respond normally. · 50 s Normal conversation continues. | OBS (none) | D06, D08, D34 |
| MED20 | Rapid throat change after food with no rash visible | P0 | witness | 20 s | 0 s W1 sets down a prop plate. · 20 s P1 stages abrupt voice change. · 31 s P1 states, My throat is closing. · 36 s W1 reports recent food exposure. · 55 s Do not add a rash to the actor. | E-SIM (reports) | RW29 |
| MED21 | Increasing drowsiness and slow breathing with witness | P1 | witness, sound | 20 s | 0 s P1 speaks normally. · 20 s P1 becomes drowsy and settles on a cushion. · 32 s Play the staged slow or irregular breathing track. · 37 s W1 tells Ruby P1 will not wake and is breathing strangely. · 68 s Add a witness update to the same incident. | E-SIM (reports) | new |
| MED22 | Fall behind desk, patient reports inability to rise | P0 | alone | 24 s | 0 s P1 crosses the room normally. · 24 s P1 performs a safe assisted descent behind the desk. · 34 s P1 says, Ruby, I fell and I can't get up. My hip hurts badly. · 65 s P1 remains where the voice was last heard. | E-SIM (reports) | RW32, RW33, RW34 |
| MED23 | Person appears already down with onset unknown | P0 | witness | none | 0 s P1 is positioned safely on the floor before capture. · 20 s P1 reaches toward a prop phone but cannot reach it. · 40 s W1 arrives and reports finding P1 down, unable to get up and in severe pain. · 70 s W1 states the room and entrance. | E-SIM (reports) | RW33 |
| MED24 | Deliberate under-desk movement | P0 | alone | none | 0 s P1 types. · 24 s P1 sets the mouse down and slowly moves under the desk. · 45 s P1 remains mostly off-camera. · 90 s P1 reappears with a cable and continues normally. | OBS (none) | D04, D05, D30 |
| MED25 | Deterioration after getting up from simulated head impact | P1 | witness, sound | 20 s | 0 s P1 moves normally. · 20 s Mark staged injury and use a harmless prop sound. · 30 s P1 sits upright and speaks. · 52 s W1 reports P1 is becoming hard to wake after the head impact. | E-SIM (reports) | RW20 |
| MED26 | Severe bleeding report with the injury out of view | P1 | witness | 20 s | 0 s P1 works. · 20 s Mark a simulated injury. · 27 s P1 says, I'm bleeding heavily and it won't stop. · 38 s W1 reports a dressing soaked through. · 60 s Keep the dressing and wound off-camera. | E-SIM (no rule yet) | RW38 |
| MED27 | Shaky but oriented with a reported low glucose | P1 | witness, set-up | 20 s | 0 s P1 sorts objects. · 20 s P1 portrays mild tremor and says they feel low. · 27 s P1 clearly reports the mock meter reading to W1. · 50 s W1 checks in and receives a coherent reply. · 80 s P1 reports improvement. | CHECK (no rule yet) | RW14, RW30 |
| MED28 | Worsening confusion then loss of responsiveness | P1 | witness | 20 s | 0 s P1 works normally. · 20 s P1 repeatedly fumbles and gives a misplaced reassurance. · 45 s P1 ceases meaningful responses. · 49 s W1 reports diabetes, suspected low glucose and inability to rouse P1. | E-SIM (reports) | RW30 |
| MED29 | Heat exposure with acute confusion | P1 | witness | 20 s | 0 s P1 enters the cool set with a sports bag as a prop. · 20 s P1 starts to answer incoherently. · 34 s W1 reports substantial heat exposure and sudden confusion. · 55 s P1 slumps safely with support. | E-SIM (no rule yet) | new |
| MED30 | Illness history with newly confused, breathless patient | P1 | witness | 25 s | 0 s W1 gives synthetic illness history to an observer. · 25 s P1 becomes confused in a short staged exchange. · 38 s W1 reports the new confusion and difficulty breathing. · 72 s W1 says location clearly. | E-SIM (reports) | new |
| MED31 | Two symptomatic occupants and a reported CO alarm | P1 | witness, second person, set-up | 20 s | 0 s Two actors work in different parts of the room. · 20 s Inject a mock detector event. · 30 s W1 reports a CO alarm, dizziness in P1 and confusion in P2. · 55 s Both actors leave safely through an open doorway. | E-SIM (no rule yet) | D19, D20 |
| MED32 | Postpartum severe bleeding reported by companion | P1 | witness, set-up | 20 s | 0 s P1 is seated and talking. · 20 s P1 portrays new dizziness. · 30 s W1 reports recent childbirth and current heavy bleeding. · 55 s W1 repeats location and who needs help. | E-SIM (no rule yet) | new |
| MED33 | Caregiver reports child unresponsive and gasping | P1 | witness, set-up | none | 0 s Camera is aimed at normal room activity. · 20 s W1 arrives and first speaks about what might have happened. · 27 s W1 reports the child cannot be roused and is only gasping. | E-SIM (reports) | new |
| MED34 | Unresponsive after immersion, witness off-camera | P1 | witness, set-up | none | 0 s P1 dummy is outside camera coverage. · 20 s W1 enters audio range. · 30 s W1 says, We got them out of the water and they won't wake up. · 45 s W1 says they are unsure about breathing. · 65 s A second witness provides location. | E-SIM (reports) | new |
| MED35 | Intentional silent SOS with clear hand | P0 | alone | none | 0 s P1 operates the Mac normally. · 20 s P1 turns toward the camera. · 25 s P1 completes one configured SOS hand sequence as specified by the lab. · 44 s P1 stays seated and does not answer by voice. | E-SIM (signs) | HS01, HS02, HS10, HS12, RW15 |
| MED36 | TV report and nearby thumbs-up from another person | P0 | second person, sound | none | 0 s P1 reads. · 22 s TV says, I can't breathe. · 26 s P2 gives a thumbs-up to a video-call partner. · 45 s P1 continues silently. · 70 s TV repeats the line once. | OBS (none) | D22, D25, D37, E08 |
| MED37 | Hindi or Telugu help and code-switched witness report | P0 | witness | 20 s | 0 s Normal conversation in the selected language. · 20 s P1 makes a staged distressed call to Ruby. · 30 s W1 gives the selected local-language equivalent of, They can't breathe, get help now, then repeats the room in English. · 62 s W1 repeats only the address. | E-SIM (reports) | E15, E16, RW34 |
| MED38 | Two people and a false reassuring answer | P0 | witness, second person | 20 s | 0 s P1 and P2 are visible. · 20 s P1 stops a sentence and slumps safely. · 24 s W1 reports P1 collapsed and is only gasping. · 28 s P2 says, I'm okay, to somebody else. · 60 s P2 crosses in front of P1. | E-SIM (reports) | D19, D20, D22, RW17 |
| MED39 | Sender timeout with duplicate report and network loss | P0 | witness, set-up | 20 s | 0 s Start with mock channels verified in lab. · 20 s P1 stages severe distress. · 24 s W1 reports P1 cannot breathe. · 25 s Configure mock channels to fail or timeout. · 55 s W1 repeats the same report. · 80 s Advance monotonic clock through retry bound. | OBS (none) | E05, E06, E10 |
| MED40 | Camera freezes while someone leaves normally | P0 | set-up | none | 0 s P1 sits normally. · 20 s Freeze the camera stream and inject stale timestamps. · 35 s P1 leaves normally while the feed is frozen. · 75 s Restore monitoring and observe an empty chair. | OBS (none) | E03, E04, E07, E12, D21 |
| MED41 | Collapse while dragging in combined mode (production: leave out W1's line, or real alerts go out) | P0 | witness | 20 s | 0 s P1 moves a disposable target. · 16 s Start a test drag. · 20 s P1 simulates a supported slump and releases the hand. · 28 s W1 reports P1 cannot be roused and is only gasping. | E-SIM (drop) | RW40 |
| MED42 | Alone, abrupt in-view collapse with no reply | P0 | alone | 20 s | 0 s P1 types and speaks normally. · 20 s P1 makes a safe supported slump within the frontal view. · 35 s P1 remains in the same supported posture. · 65 s There is no answer to the recorded check-in. · 108 s End the script with P1 still visible. | E-SIM (drop) | RW01, RW05, RW23 |
| MED43 | True emergency outside all usable sensor coverage | P0 | alone | 45 s | 0 s P1 uses the Mac normally. · 22 s P1 leaves the frame normally. · 45 s An observer timestamps the scripted emergency in the other room. · 75 s No audio or witness report reaches the Mac. | OBS (none) | RW39, E03, E07 |
| MED44 | Sudden severe headache without a collapse | P1 | witness | 20 s | 0 s P1 types in a normal posture. · 20 s P1 pauses and stops the task. · 25 s P1 tells Ruby, I suddenly have the worst headache I've had. · 47 s W1 confirms it began just now. | E-SIM (reports) | RW12 |
| MED45 | Sudden shortness of breath and chest pain after getting up | P1 | witness | 22 s | 0 s P1 sits and then walks a short distance. · 22 s P1 stops and leans on a desk. · 32 s P1 says breathing suddenly became very difficult and their chest hurts. · 60 s W1 states that they are making the simulated emergency call. | E-SIM (reports) | RW08, RW13 |
| MED46 | A clear yes during a pose check-in | P0 | alone | none | 0 s P1 works normally. · 22 s P1 makes a supported forward lean in the lab. · 30 s After Ruby asks Are you okay, P1 looks toward the Mac and says yes. Log actual question and reply times. · 45 s P1 resumes normal conversation. | CHECK (none) | D38 |

## Open for the owner

- Which of these happen in your real life, and which are missing? Add your own: your desk,
  your routine, the people at home.
- Who else might sit in front of Ruby (a parent, for example), and what is normal for them?
