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

## Open for the owner

- Which of these happen in your real life, and which are missing? Add your own: your desk,
  your routine, the people at home.
- Who else might sit in front of Ruby (a parent, for example), and what is normal for them?
