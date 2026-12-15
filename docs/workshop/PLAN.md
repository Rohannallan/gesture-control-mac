# The 3D workshop: plan

Owner, 13 and 14 December 2026. He wants to work on digital objects as if he held them, the way
Tony Stark does, with his hands and later his voice, on an ordinary screen. He gave a long
specification on 14 December; this is what it asks for, cut into steps, and what has been found.

## What it must be

- **Holding, not commanding.** A taken object follows the hand: place, tilt, turn and, with two
  hands, size, all at once. Meaning comes from what is held, not from a list of gestures.
- **Either hand.** No main hand. One hand, two hands, and passing between them without a jump.
- **Lost is not let go.** A hand out of sight for a moment leaves the object waiting.
- **Local and deterministic.** No network and no language model in the loop. No input is posted to
  macOS from here.
- Parts, cameras and the picture are kept apart, so another model, a third camera or another
  renderer does not change how holding works.

## The hands' few moves, the same everywhere

| Move | Workshop | Mac |
|---|---|---|
| Pinch, later also a natural grab, on it | Hold it | Click, drag |
| Both hands | Hold it and resize | Zoom, rotate |
| Pinch beside it | Turn it about its middle, spin | |
| Thumb and middle finger, up and down | Explode and put together (step 3) | Scroll |
| Two quick pinches | Back to the start (he confirmed he meant it, 14 December) | Open |

Rare things are said, not gestured: undo, lock an axis, isolate, slice. A closed fist starts
dictation in GestureLayer, and an open palm, thumbs up and the Signal for Help are medical signs, so
none of them gets a meaning here without settling that first.

## Steps

1. **Holding with one or two hands.** Built 14 December with the pinch as the grip (`manipulate.py`).
   Tried live the same night: it worked, but shook and lost its hold. Both worked on since, below.
2. **A natural grab**, by curling the fingers, beside the pinch. Needs about 3 minutes of him taking,
   holding and letting go, with relaxed, resting and waving hands between, to set it on.
3. **Parts:** explode, take one out, put it back where it fits, undo.
4. **Practice:** match a ghost engine. Measures time, slips, drops and unmeant holds, which then
   decide speeds and moves.
5. **Precision and voice:** lock an axis, turn by exact steps, fine movement; "Ruby, isolate this".

Later, once holding is solid: each hand its own object, cutting planes, joints, bending, marks in
the air. Cameras beyond two: docs/cameras/PLAN.md, C8.

## Measured so far

From `recordings/hand_depth/side.json` and `recordings/workshop/first.json` (55 s, his first live use):

- **Use:** both hands 17 s, one hand 9 s. Two hands matter most.
- **Which way a palm faces,** from the Mac's camera: within 3.5 degrees for a still hand (median of 15
  holds, worst 10), no flips, and it follows a tilt. The Kreo's reading differs by 11 degrees and
  sometimes flips, so it is not used. Correcting for where the hand is in the picture helped sliding
  (22 to 18 degrees) and not the still holds, so it was left out.
- **Letting go** turned the palm's reading by 8 degrees as the fingers opened, over four pictures:
  the model goes back to how it was held just before (0.17 s now).
- **Replayed through step 1:** over 32 changes of hands the model moved 0 cm and 0 degrees.
- **The Kreo saw one hand of two in 61% of pictures,** as one hand hides the other from the side. Higher
  and looking down should show both.
- **Twisting both hands** about the line between them counts only as far as both did it. Not yet
  checked against a take.
- Distances are from one point in each palm, found by both cameras. They are not proven in
  centimetres, and lens distortion is not corrected.

### Shaking and losing hold (the take `second`, 119 s, 14 December)

Replayed over `first` and `second`. Screen shake is the change in speed of the model's corners from one
picture to the next, in pixels of a 1440 by 900 screen, over the same holds with the old and new smoothing.

| | Before | After |
|---|---|---|
| One hand, holding: median, worst tenth | 6.1, 20.5 | 3.7, 14.0 |
| One hand, held still | 3.1 | 1.3 |
| Both hands | 3.4, 13.4 | 2.1, 8.9 |

- **Four fifths of the one-hand shake was the palm's tilt reading.** Other ways to read it (all six palm
  points, or fitting the hand's shape to the picture) were no steadier where it mattered. So the model
  follows with 2 degrees of slack, and smoothing was made heavier. The cost is about 20 ms of lag.
- **Pinches that missed.** For 22 of 77 pinched seconds of `second` the model was not held: the pinch had
  closed beside it and only turned it. A pinch within 8 cm now takes it, which leaves 7 s.
- **Grips that broke.** A slight opening no longer lets go, and the middle finger no longer matters: the
  cursor's scroll rule was refusing whole-hand grips. The Kreo's own view of the fingers did not help
  to decide, and is not used for it.
- **The edge.** The model was stopped at an unseen edge for 15 s of the two takes. It can go further now:
  12 s, over longer holding. To be judged live.
- Not settled: 15 holds still close again within 0.7 s. No video was kept, so whether those were meant
  cannot be told from the points.

### The take `third` (142 s, 14 December, with the fixes above and the Kreo set up again)

- Both cameras agreed on a held hand in 94 to 99% of pictures (88 to 91% in `second`).
- **The model drifted away and was lost at the far limit, 40 cm back, for 18 s.** A hand takes it at any
  depth, but it turned about the hand, up to 40 cm in front of it, so every tilt swung it like a pole.
  It now turns about the place on it under the hand. Replayed, it never reaches the far limit, and its
  time at any edge falls from 27 s to 14 s.
- Of the 12 holds that closed again within 0.7 s, 9 had read plainly open (0.8 to 1.1, where
  letting go takes 0.5), so the fingers did open in those.

### Turning it with the wrist (14 December)

He asked for the wrist to turn the model as if he held it. The turn itself already came through (97% of
it), but the model slid along as well as turning, because it was moved by the palm's centre.

| In 0.4 s of turning by 20 degrees or more, 242 times | Moved (median) |
|---|---|
| Fingertips | 6.1 cm |
| Palm's centre, used until now | 4.2 cm |
| Wrist | 2.9 cm |

- The first idea, to fix the model to the fingertips, was wrong and not built: they move the most.
- One hand now moves the model by a point three quarters of the way from the palm's centre to the wrist,
  and turns it by the palm, about the place taken. Further out shakes more and slides no less.
- Replayed through the workshop, the place held slid 4.0, 6.8 and 2.2 cm before (`second`, `third`,
  `fourth`) and 2.4, 4.8 and 1.3 cm after, with the shake about the same.
- What is left is the arm itself moving as the wrist turns. Next, if it still feels loose: let the model
  stay put while a hand mostly turns, and let quick turns count for more than slow ones.

### Turning about any axis, as with a cup (the take `wrist`, 222 s, 14 December)

He put it as holding a cup: it can be turned upright, on its side, diagonally, or held from below, and it
goes about whatever axis the hand does. The model was already turned that way. The axis was read wrongly.

- **One camera cannot tell the axis well.** Seen from the front, a nod and a door-knob turn look much the
  same. In turns of 20 degrees and more the Mac's axis and the Kreo's were 32 degrees apart (median), and
  61 with the palm facing the Mac.
- **So the turn is now read from both pictures at once** (`Rig.palm_turn`): each palm point lies where the
  two lines of sight meet. The palm found this way measures about 7 by 9 cm and keeps its shape to 3 to
  5 mm on good set-ups. It shakes no more than one camera's reading. Where the Kreo does not see the hand
  the Mac's reading goes on from there without a jump.
- **Setting up the Kreo had failed unseen.** It looked for the lens's focal length and its place together,
  which one hand cannot separate: in `wrist` it came out at the limit, 124 cm off, and the Kreo served
  about 4% of his pinches. The focal length is now fixed at 1.1, all five palm points and the way the palm
  faces are used, only one hand may be up, and a poor fit is refused. Set up again from ten
  seconds of each take's own pictures, the Kreo serves 95 to 100% of the rest.
- Not proven: 1.1 is the best fit over five takes, not a measurement of the lens. How right the axis is has
  been compared only between the cameras, not with a known turn. Holding from below, palm up, is not
  in any take that says so.

### One instrument out of two cameras (the take `cup`, 130 s, 14 December)

He asked that the cameras be calibrated and in step with each other before anything else.

- **In time they are.** A moving hand fits best with the Kreo's picture 30 ms before the Mac's in four
  takes and `cup`, and 20 ms in one. 40 was used, which cost 0.1 to 0.8 pixels; it is 30 now.
- **In space they are not exact.** With a good set-up by hand, the two lines of sight to a palm point still
  miss by 5.6 pixels (median), and not at random: by 4 one way at the top of the Mac's picture, 7 the
  other way at the bottom, and 5 for a near hand. That is the lenses and the Kreo's place, which a hand
  cannot give exactly.
- **So there is a printed board** (`calibrate.py`): each lens, with its bend, is measured once, then where
  the Kreo stands, and views held back from the measuring say what is left in millimetres. Readings are
  put right by `lens.py` before the workshop uses them; recordings keep them as they were read.
- Rehearsed with two made-up cameras and drawn pictures, it placed the Kreo within 3 mm and agreed to
  0.2 mm. **Not yet done with the real cameras.** The limits it accepts are first guesses.

### Calibrated once, then moved at will (14 December)

He asked that one calibration be enough, whatever he moves afterwards. A lens does not change when its camera
is moved; only where the Kreo stands does, and a hand both cameras see says that. `Follow` in `workshop.py`:

- **Noticing.** Two seconds of one hand are compared with where the Kreo is thought to be. Three looks in a
  row that do not fit mean that it moved. The Mac's camera goes on alone meanwhile.
- **Finding.** From ten seconds of one hand reaching in and out, in the background, taken up when nothing is
  held. Ten seconds alone were up to 20 cm out and a whole take 2 or 3, so it is worked out again at twice the
  pictures, and again, up to eighty seconds' worth.
- **Tried** on four takes, each begun with the Kreo's place wrong by 10 cm and 10 degrees, and by 30 and 30.
  Against the place the whole take gives:

| Take | Without the Kreo | First place | In the end |
|---|---|---|---|
| `third` | 8 s | 19 cm out | 3 cm |
| `fourth` | 15 s | 5 cm | 2 cm |
| `wrist` | 17 s | 23 cm | 7 cm |
| `cup` | 11 s | 2 cm | 2 cm |

- With nothing moved it was wrongly suspected once in ten minutes, for a second.
- A move of 5 cm and 5 degrees went unnoticed in two takes of four, where it made little difference to what the
  Kreo saw.
- The takes were made with the lenses only roughly known. How near it comes with them measured, and after a real
  move, is **still to be tried**.
