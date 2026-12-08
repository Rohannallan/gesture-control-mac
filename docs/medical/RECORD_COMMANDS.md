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
