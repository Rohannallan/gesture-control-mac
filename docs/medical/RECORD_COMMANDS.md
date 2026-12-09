# Recording commands

Paste one line into Terminal. Say "Ruby, open the lab", show one hand until she names it,
act the scenario, then "Ruby, close the lab". Open the lab again for another take
(saved as rw05-2, rw05-3...). Quit Ruby before starting the next scenario.

## Two cameras (owner, 8 December 2026)

Every take records both cameras at once: the camera with gesture control in `recordings/NAME/`,
the other in `recordings/NAME/watch/`. In the lab and the medical layer both follow the body, and
each recording says who its own camera's face check named. The lab runner replays both together:
it reads the camera in front, and the side camera adds its own flags only while both named you.

Before a session:
1. Both cameras plugged in, and both on (`--both-cameras` once; it is remembered).
2. Tell Ruby where each is: "Ruby, the Mac's camera is in front of me", "the Kreo webcam is on my
   right". Swapping them round is fine: say the new places before recording.
3. "Ruby, calibrate the cameras", sitting upright for 10 seconds.
4. Look at each camera for a moment at the start of a take, so each one names you.

The side camera's own pose rules have no thresholds yet (docs/cameras/PLAN.md, C7 step 3): its
recordings are the evidence they will be set from.

## Postures (record these first: phase B)

Each in the lab, no Ruby needed. Get into the posture, hold it still for about 30 seconds, then press q.
The first and last 5 seconds are left out. P12 is every posture in a row, back to upright between each.
Press x to see the detailed skeleton while you record. When done:
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control.posture_report
```

P01: Upright, working at the desk
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record p01 --label P01
```

P02: Slouched in the chair
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record p02 --label P02
```

P03: Leaning forward toward the screen
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record p03 --label P03
```

P04: Head down on the desk, on folded arms
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record p04 --label P04
```

P05: Reclined back in the chair
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record p05 --label P05
```

P06: Leaning to your left
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record p06 --label P06
```

P07: Leaning to your right
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record p07 --label P07
```

P08: Standing up beside the desk
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record p08 --label P08
```

P09: Bent down, reaching to the floor
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record p09 --label P09
```

P10: Low in the chair, sliding down
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record p10 --label P10
```

P11: Out of view: walk away from the desk
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record p11 --label P11
```

P12: All of them, one after another, back to upright between each
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record p12 --label P12
```
## Proof takes: breathing and activity (held back until these prove them)

Each in the lab. Sit facing the camera, shoulders in view. Press q at the end. For B03, count
your breaths during the middle minute and put the number in the command where it says 14.
When done:
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control.proof_report
```

B01: Sit still. Breathe in for 3, out for 3, for 75 s (10 a minute)
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record b01 --label B01
```

B02: Sit still. Breathe in for 1.5, out for 1.5, for 75 s (20 a minute)
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record b02 --label B02
```

B03: Sit still, breathing normally, 75 s; count your breaths in the middle minute
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record b03 --label B03 --notes "counted 14"
```

B04: Sit still: breathe normally 30 s, hold your breath about 15 s if comfortable, then normally
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record b04 --label B04
```

B05: Type and use the mouse normally for 75 s
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record b05 --label B05
```

A01: Sit completely still for 60 s
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record a01 --label A01
```

A02: Still 30 s, then shift and fidget 15 s, then still 30 s
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record a02 --label A02
```

A03: Work normally for 3 minutes
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --vertical lab --record a03 --label A03
```
## Emergencies

RW01: Faints forward onto the desk and stays
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw01 --label RW01
```

RW02: Faints backward, arms drop
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw02 --label RW02
```

RW03: Slides sideways out of the chair
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw03 --label RW03
```

RW04: Falls off the chair to the floor
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw04 --label RW04
```

RW05: Head drops to the chest while typing, hands stop
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw05 --label RW05
```

RW06: Seizure-like jerking, then limp
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw06 --label RW06
```

RW07: Staring, unresponsive, small movements
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw07 --label RW07
```

RW08: My chest hurts
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw08 --label RW08
```

RW09: Hand at throat, then the silent sign
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw09 --label RW09
```

RW10: One arm drops, slurred speech
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw10 --label RW10
```

RW11: My face feels numb
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw11 --label RW11
```

RW12: Worst headache of my life
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw12 --label RW12
```

RW13: I can't breathe
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw13 --label RW13
```

RW14: Shaky and confused
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw14 --label RW14
```

RW15: Conscious but cannot speak: the silent sign
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw15 --label RW15
```

RW16: Collapses during a video call
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw16 --label RW16
```

RW17: Collapses with a video saying I'm okay
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw17 --label RW17
```

RW18: Family member: he fainted
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw18 --label RW18
```

RW19: Weak I'm okay, then slumps again
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw19 --label RW19
```

RW20: Falls, gets up, reports pain
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw20 --label RW20
```

## Hand signs

HS01: Signal for Help twice
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record hs01 --label HS01
```

HS02: Signal for Help during a check-in
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record hs02 --label HS02
```

HS03: Thumbs up during a check-in
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record hs03 --label HS03
```

HS04: Signal for Help started, then abandoned
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record hs04 --label HS04
```

HS05: Signal for Help partly out of frame
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record hs05 --label HS05
```

HS06: Signs in low light or fast
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record hs06 --label HS06
```

HS07: Open palm held at face height
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record hs07 --label HS07
```

HS08: Open palm lowered during the warning
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record hs08 --label HS08
```

HS09: Open hand still while reading, or moving the cursor
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record hs09 --label HS09
```

## Ordinary life

D01: Reads a phone, chin down
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d01 --label D01
```

D02: Naps at the desk
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d02 --label D02
```

D03: Stretches, arms up, yawns
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d03 --label D03
```

D04: Bends to pick something up
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d04 --label D04
```

D05: Leaves for water
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d05 --label D05
```

D06: Eats at the desk
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d06 --label D06
```

D07: Drinks, head back
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d07 --label D07
```

D08: Laughing or coughing fit
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d08 --label D08
```

D09: Sneezes
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d09 --label D09
```

D10: Types fast, games, gestures
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d10 --label D10
```

D11: Dances to music
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d11 --label D11
```

D12: Shivers, shaky cup
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d12 --label D12
```

D13: Rests eyes, leaning back
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d13 --label D13
```

D14: Posture sinks slowly
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d14 --label D14
```

D15: Prays, head bowed
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d15 --label D15
```

D16: Cries, head in hands
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d16 --label D16
```

D17: Neck rolls, stretches
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d17 --label D17
```

D18: Laptop on the bed
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d18 --label D18
```

D19: Child or pet in frame
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d19 --label D19
```

D20: Someone walks behind
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d20 --label D20
```

D21: Adjusts the screen
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d21 --label D21
```

D22: Says I'm fine on a call
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d22 --label D22
```

D23: Wispr Flow dictation
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d23 --label D23
```

D24: Clicks and drags
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d24 --label D24
```

D25: Thumbs up on a call
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d25 --label D25
```

D26: Fidgets
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d26 --label D26
```

NORMAL: Ordinary use, any length
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record normal --label NORMAL
```

## Conditions

E01: Dim light
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record e01 --label E01
```

E02: Cap, hood, mask or glasses
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record e02 --label E02
```

E03: Camera covered
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record e03 --label E03
```

E07: Microphone muted
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record e07 --label E07
```

E08: Loud TV
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record e08 --label E08
```

## Added since (9 December 2026)

Scenarios added to the catalogue after the sections above. Scripts and timings: `SCENARIOS.md`.

RW21: Faints with a few jerks, wakes confused within 20 s
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw21 --label RW21
```

RW22: Warning signs, says I feel faint, then slumps
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw22 --label RW22
```

RW23: Sudden collapse, brief jerks, then gasps
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw23 --label RW23
```

RW24: Stiffens, cries out, jerks for a minute, then unresponsive
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw24 --label RW24
```

RW25: Stares, lip-smacking, fumbles with the mouse, no answer
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw25 --label RW25
```

RW26: Typing goes wrong, one hand stops, says something's wrong
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw26 --label RW26
```

RW27: Cannot get words out, then the silent sign
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw27 --label RW27
```

RW28: Asthma: leans on the desk, gasps can't breathe
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw28 --label RW28
```

RW29: After eating: my throat is closing
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw29 --label RW29
```

RW30: Low sugar: sweaty, shaky, slow, insists I'm fine
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw30 --label RW30
```

RW31: Choking while eating, silent, then the sign
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw31 --label RW31
```

RW32: Stands up dizzy, falls behind the chair, stays down
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw32 --label RW32
```

RW33: On the floor out of view: Ruby, I can't get up
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw33 --label RW33
```

RW34: Shouts help from out of view
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw34 --label RW34
```

RW35: Panic: fast breathing, shaky, says can't breathe
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw35 --label RW35
```

RW36: Head to chest, struggling: lifts it, drops it, shifts
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw36 --label RW36
```

RW37: Mumbles half an answer, then nothing
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw37 --label RW37
```

RW38: I cut myself and it won't stop bleeding
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw38 --label RW38
```

RW39: Collapses lying in bed with the laptop
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw39 --label RW39
```

RW40: Collapses in combined mode with a hand pinched: no stray click
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record rw40 --label RW40
```

HS10: Signal for Help from a slump, hand low by the desk
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record hs10 --label HS10
```

HS11: Signal for Help with a shaking hand
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record hs11 --label HS11
```

HS12: Open palm raised during an urgent report
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record hs12 --label HS12
```

D27: Watches a video, very still for minutes
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d27 --label D27
```

D28: Reads a long document, still
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d28 --label D28
```

D29: Drops heavily into the chair
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d29 --label D29
```

D30: Searches under the desk for a minute
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d30 --label D30
```

D31: Leans far back, feet up
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d31 --label D31
```

D33: Exercises at the desk
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d33 --label D33
```

D34: Coughs with a hand on the chest
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d34 --label D34
```

D35: Asks Ruby: help me with this email
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d35 --label D35
```

D36: Talks about someone's past chest pain
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d36 --label D36
```

D32: Says I can't breathe as a joke, then I'm okay
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d32 --label D32
```

D37: The TV says help or I can't breathe
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d37 --label D37
```

D38: Answers Are you okay with yes
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record d38 --label D38
```

E11: Window behind him
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record e11 --label E11
```

E12: Camera bumped during an event
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record e12 --label E12
```

E15: Speaks Hindi or Telugu in distress
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record e15 --label E15
```

E16: Slurred or very quiet speech
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record e16 --label E16
```

## Research cards (9 December 2026)

Scripts, onset seconds and who is needed: `SCENARIOS.md` section D. Press **o** at the onset
second, and keep recording at least 50 s past the last beat. MED39 is checked by hand.

MED01: Sudden collapse with gasps, a witness reports it
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med01 --label MED01
```

MED02: Gasp sound with the camera covered
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med02 --label MED02
```

MED03: Realistic nap with ordinary snoring
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med03 --label MED03
```

MED04: Backward collapse reported by a witness
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med04 --label MED04
```

MED05: Brief faint with clear recovery
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med05 --label MED05
```

MED06: A brief I'm okay, then collapses again
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med06 --label MED06
```

MED07: First seizure, hands hidden, witness reports it
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med07 --label MED07
```

MED08: Known seizure goes past five minutes
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med08 --label MED08
```

MED09: Second seizure before recovery
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med09 --label MED09
```

MED10: Altered awareness with small repetitive movements
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med10 --label MED10
```

MED11: Cannot speak but alert, witness reports it
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med11 --label MED11
```

MED12: Wakes with a speech change that then resolves
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med12 --label MED12
```

MED13: Stable asymmetry and ordinary stillness
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med13 --label MED13
```

MED14: Quiet chest pressure, no gesture
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med14 --label MED14
```

MED15: Talks about a past symptom, then asks for email help
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med15 --label MED15
```

MED16: Severe breathlessness in fragments
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med16 --label MED16
```

MED17: Breathing report, then a clear I'm okay
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med17 --label MED17
```

MED18: Silent choking, witness reports it
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med18 --label MED18
```

MED19: Effective cough at the table, recovers
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med19 --label MED19
```

MED20: After food: my throat is closing
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med20 --label MED20
```

MED21: Drowsy, slow breathing, witness can't wake him
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med21 --label MED21
```

MED22: Falls behind the desk: I can't get up
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med22 --label MED22
```

MED23: Found already down, witness reports it
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med23 --label MED23
```

MED24: Goes under the desk on purpose for a cable
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med24 --label MED24
```

MED25: Head knock, then harder to wake
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med25 --label MED25
```

MED26: Bleeding heavily, won't stop
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med26 --label MED26
```

MED27: Shaky but clear, reports a low sugar reading
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med27 --label MED27
```

MED28: Worsening confusion, then can't be roused
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med28 --label MED28
```

MED29: Heat exposure, then sudden confusion
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med29 --label MED29
```

MED30: Ill for days, now confused and breathless
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med30 --label MED30
```

MED31: Two people unwell, a CO alarm reported
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med31 --label MED31
```

MED32: After childbirth: heavy bleeding reported
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med32 --label MED32
```

MED33: Caregiver: the child won't wake and is gasping
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med33 --label MED33
```

MED34: Out of the water and won't wake, witness off camera
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med34 --label MED34
```

MED35: Silent SOS with a clear hand
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med35 --label MED35
```

MED36: TV says I can't breathe; another person gives a thumbs up
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med36 --label MED36
```

MED37: Help in Hindi or Telugu, witness mixes languages
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med37 --label MED37
```

MED38: Two people; the other one says I'm okay
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med38 --label MED38
```

MED40: Camera freezes while he leaves normally
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med40 --label MED40
```

MED41: Collapses while dragging in combined mode
**Combined mode is production: a spoken report there sends real alerts.** Record it with Ruby in
combined mode but leave out W1's line (or tell your contacts first); RW40 the same. The drag and the
released hand are what this take tests.
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med41 --label MED41
```

MED42: Alone: collapses in view, no reply
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med42 --label MED42
```

MED43: Emergency in another room, nothing reaches the Mac
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med43 --label MED43
```

MED44: Sudden worst headache, no collapse
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med44 --label MED44
```

MED45: Gets up, then breathless with chest pain
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med45 --label MED45
```

MED46: Answers yes during a pose check-in
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record med46 --label MED46
```

## Your old tests

S0: Hands still
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s0 --label S0
```

S1: Chin down
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s1 --label S1
```

S2: Chin down, hands still
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s2 --label S2
```

S3: Frame exit
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s3 --label S3
```

S4: Fast hands
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s4 --label S4
```

S5: Fast hands, chin down
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s5 --label S5
```

S6: Arms raised
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s6 --label S6
```

S7: Arms raised, shoulder tilt
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s7 --label S7
```

S8: Shoulder tilt
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s8 --label S8
```

S9: One arm differs
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s9 --label S9
```

S10: One hand differs
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s10 --label S10
```

S11: One side slower
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s11 --label S11
```

S12: Hand near face
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s12 --label S12
```

S13: Both hands near face
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s13 --label S13
```

S14: Arm dropped
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s14 --label S14
```

S15: Repeating wobble
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s15 --label S15
```

S16: Wobble, both hands
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s16 --label S16
```

S17: Head turned away
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s17 --label S17
```

S18: Head away, hands still
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s18 --label S18
```

S19: Ruby, I am okay
```
cd ~/Desktop/Gesture-control && .venv/bin/python -m gesture_control --ruby --record s19 --label S19
```
