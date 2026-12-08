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

## Open for the owner

- Which of these happen in your real life, and which are missing? Add your own: your desk,
  your routine, the people at home.
- Who else might sit in front of Ruby (a parent, for example), and what is normal for them?
