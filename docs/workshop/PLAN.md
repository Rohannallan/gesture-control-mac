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
2. **A natural grab**, by curling the fingers, beside the pinch. The guided take is built (`--grab`). Needs about 3 minutes of him taking,
   holding and letting go, with relaxed, resting and waving hands between, to set it on.
3. **Parts:** explode, take one out, put it back where it fits, undo. Built 16 December, before step 2
   (`assembly.py`). Tried live the same day: "it was working good".
4. **Practice:** built 16 December (`practice.py`, `--practice`), to be tried. Match a ghost engine. Measures time, slips, drops and unmeant holds, which then
   decide speeds and moves.
5. **Precision and voice:** built 16 December, to be tried. Lock an axis, turn by exact steps, fine movement; "Ruby, isolate this".

6. **Real order, cutaway, build challenge, other models, and Ruby:** built 16 December, below, to be tried.

Later, once holding is solid: each hand its own object, joints, bending, marks in the air. Cameras beyond two: docs/cameras/PLAN.md, C8.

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

### The Kreo really moved (the take `moved`, 117 s, 16 December)

He moved it about 18 s in, and said it was "way better". Replayed, though, the Kreo then served only 14% of his
pinches: it took over a minute to be found, as only one hand at a time counted and the Kreo had to have it high in
its picture, which from above it does not.

- Both cameras call a hand left or right alike in over 99% of 20,000 pairs, so now **both hands count**, each with
  its own, wherever it is in the Kreo's picture.
- A place only a little out goes on being used until a clearly better one is found.
- Replayed again, **99% of the pinches after the move** had the Kreo, and it was never without it.

| Take begun 30 cm and 30 degrees out | Without the Kreo: before, now | First place: before, now |
|---|---|---|
| `third` | 8 s, 11 s | 19 cm, 6 cm |
| `fourth` | 15 s, 8 s | 5 cm, 7 cm |
| `wrist` | 17 s, 10 s | 23 cm, 4 cm |
| `cup` | 11 s, 10 s | 2 cm, 3 cm |

### Pulling it apart (16 December)

- Thumb and middle finger with the index finger clear came up 5 times in 13 minutes of holding, so accidents are
  rare. Of his scrolling pinches it catches three in five: in the rest the index finger was nearly closed
  too, and reads as a hold. He has to keep the index finger up. **To be judged live.**

### Depth from one picture, by a learned model (looked at 16 December, not used)

He asked about Video Depth Anything, which gives every point in a picture a depth. Its makers' own speed, 7.5 ms,
is for an A100 graphics card; one picture at a time they call it experimental and less accurate. It sees one view,
so it estimates what two views measure. Only the small model is free for commercial use (Apache-2.0). It could
help while only one camera sees a hand, and for scanning real things into the workshop. Before it is used
it has to beat the hand's own size as a measure of depth, on a recording with pictures, with his consent.

### Parts, tried live (the take `parts`, 270 s, 16 December)

He pulled the engine apart and took out the flywheel, the crankshaft and connecting rods: "it was working good". The
Kreo served 99% of his pinches. Depth in layers from each camera, with its error: docs/experiments/2026-12-16-depth-layers.md.

### His head moves the view (16 December)

`viewpoint.py`: the face model's distance and the nose's direction place the head 15 times a second, and the model is
drawn as seen through the screen from there. Over 22 recordings the head's place trembled by 0.2 mm sideways and
0.7 mm in distance. Display only: the head never takes, moves or lets go of anything. A part is now chosen by
the line from his eye through his hand, and by how far the hand has reached among parts behind one another; replaying
`parts`, 31 of 32 pinches took the same part as before.

### Tried live (the take `depth2`, 227 s, 16 December), and the lid

- "`h` and `d` don't work": `d` had switched five times in the recording. Nothing on the screen said so, and the two ways
  differ little. Now a key says what it did, in large amber words, and takes keep whether the head view was on.
- "It says the Kreo is not used": without the Kreo 21 s, and both cameras for only 75% of the time both saw a hand.
  Not the Kreo: **the Mac's lid stood 11 degrees from where it ended.** His head jumps 11 cm in the Mac's picture at
  the moment the cameras start to agree.
- A lid turns on its hinge, so that is one unknown, not six. It is now tried first, from two seconds of hand at any
  distance. Replayed: without the Kreo 0.1 s, both cameras 90%.
- In two seconds a tilted lid can also pass for a moved Kreo (seven in ten made-up moves), and nothing in so short a
  stretch tells them apart. So it is used at once but goes on being tested, and ten seconds later a full place goes
  before it if that misses by 0.6 as much.
- A tilted lid also moved the middle of the head view, 9 cm in that take. The middle is taken afresh when one is found.

### Precision, practice and voice (16 December)

- **Exact** steps are 15 degrees, as a still palm is read within 3.5 and at worst 10. **Fine** is a quarter.
- **Practice** gives the two ways of measuring depth six rounds each, in mirrored pairs, not saying which is on. That
  decides whether the new depth becomes the default. A lone practice of 12 rounds shows only a large difference.
- **Voice** uses Ruby's hearing on this Mac. 44 of 45 phrases spoken by three of the Mac's voices were understood, about
  0.7 s after the end of each ("exact turn" was once heard as "exact done"; "lock the axis" does the
  same). Not yet tried with his voice, the room's noise or while Ruby's Terminal is open.
- **Still to do:** set the grab on his take, and then measure by practice whether it beats the pinch.

### Said and shown by him (16 December)

- **Voice, his three:** an exploded view, zooming into a part, and turning by so many degrees either way. Built. "Right" is
  the side that faces him going right; 45 degrees when no number is said, 15 for "a little"; "keep rotating" until "stop".
  43 of 45 sentences in the Mac's voices were understood at first; the two misses were then allowed for.
- **His own free-hand gestures:** he records each (`--teach NAME`, 15 times in three ways), and ordinary movement
  (`--ordinary`). Then: how alike the repeats are, how far apart the gestures are, whether one runs into a sign that
  is taken (fist, open palm, thumbs up, Signal for Help, pinch, thumb and middle finger), and how often it turns up
  in ordinary movement. He says what each does after seeing that. First: the swipe, a quarter
  turn (docs/experiments/2026-12-16-swipe.md). To be tried live.

### A part in each hand (16 December)

His idea: push the flywheel back with one hand while the other pulls a piston forward. Built in `manipulate.py`.

- **When:** pulled apart, one hand already holds a part, and the other closes on a different part more than
  `WORKSHOP_BOTH_S` later. In his takes the hands closed within 0.1 s of one another most of the time when he meant the
  whole, so hands closing together still hold the whole. A late second hand on no part, or on the same one, resizes
  the part as before. Not during an exact hold.
- Each hand has its own hold: one lost from sight stops only its part, and either may let go first.
- Shown on the program's own engine with made-up hands only: flywheel 8 cm back and each piston 8 cm forward, at once.
  Over his takes it would have begun once (`depth3`, 128 s, two pistons). To be tried live.

### The swipe, second look (16 December)

`swipetest` and `swipe-down` are added to docs/experiments/2026-12-16-swipe.md. Down puts it together.

### The engine in his hands (16 December)

He tried a part in each hand live: "it works. Both hands work" (the take `twoparts`: pulley and flywheel, piston and rod,
piston and manifold). Then he asked for four things at once, all built, to be tried live:

- **Hold the whole and pull a part out.** One hand has the engine, the other takes a part more than `WORKSHOP_BOTH_S`
  later. Beside the engine the second hand still resizes it. Over his older takes, 27 minutes, a late second hand
  would now take a part or wheel 9 times where it used to resize.
- **Parts come off as real ones do** (`Part.off`): along one way until clear, then over `WORKSHOP_CLEAR_CM` more into
  the hand, with no jump. Only off the whole engine; pulled apart, parts are free as before. No part yet keeps
  another from coming out: a piston passes through the head.
- **Hold and ask:** what it is, aloud with `--voice`; show only it; hide it. The words are written in `engine_model.py`.
  45 of 45 sentences in the Mac's voices were understood. An answer begins about a second and a half after.
- **It runs** (`engine_motion.py`): one crank angle moves everything, firing 1, 3, 4, 2. Tests hold it to a real
  engine: rods stay joined at both ends, lobes push the valves as far as they open, no valve meets a piston. The cams'
  lobes were moved, and the valves divided by cylinder, to make that so. Turned by a hand on a wheel, or by itself.

Not shown yet: whether his own hands tell sliding a wheel off from turning it well enough (`WORKSHOP_DECIDE_CM`), and
whether a part comes free where he expects. A take with all four would settle both.

### One product: Ruby, real order, the cut, the build, other models (16 December)

"Let's turn this into an actual product ... integrate everything together, Ruby." Built; none of it tried live yet.

- **Ruby** opens and closes it as she does the lab. `bench.py` holds everything that can be asked for, so a key, the
  workshop's own ear and Ruby all do the same thing. While it is open, sentences that mean something to it go there
  first, worked out on the Mac; the rest are hers as always. A call for help is answered as when nothing is running.
  Opening it closes gesture control, never a medical watch.
- **Real order** (`Part.after`): what must be off before a part can be. The same list read backwards is what must be in
  before it goes back. The head takes its valves along, and an arm its motor and prop (`Part.on`). Tests take all three
  machines to pieces and put them together by it.
- **The cut** (`cutaway.py`): along one of the model's own three ways, chosen by where the palm faces, through the hand.
  What is cut through is hatched, as in a drawing. Nothing is computed on the shapes; the graphics card leaves out
  what is in front. So it needs closed shapes: a file with holes in its surface looks hollow where it is cut.
- **The build** (`challenge.py`): nothing but the hands can put it together meanwhile. A part let go at its place too
  early stays out and is counted.
- **Other models:** a two-shaft jet engine (14 parts) and a drone (19) in `machines.py`, and files in `model_file.py`.
  The shapes are simple. The order and the way they run are from general knowledge, checked by no engineer.

Measured on this Mac: 78 pictures a second over the take `twoparts` with Ruby's side sending commands; about 12 ms a picture,
cut or not. A file of 583,000 triangles opens in 1.3 s and draws in 19 ms. 47 of 48 new sentences in three of the Mac's
voices were understood; the one miss ("cart" for "cut") was then allowed for.

### After he tried it: feel and language (16 December)

"The way we maneuver things ... handle, hold, even the Ruby: she needs to understand my normal language." Built: the model keeps
nearer to the hand (a third less behind at middling and fast speeds), a whole hand grips as a pinch does, sentences said to
Ruby may be put in many ways, parts come off and go back by word, and what happens is heard. Numbers, and what was tried
and dropped: `docs/experiments/2026-12-16-workshop-feel.md`. Open: a `--record` take of him working, as his live session
left no hand points; the whole-hand grip with his hand; and how her conversation (`workshop_talk.py`) goes with his voice. He agreed that sentences no rule knows go to OpenAI.

### Next idea: electronics on the same bench (owner, 17 December 2026)

"It will be so fun learning electronics, robotics, and engineering using gesture control and voice": boards, a Raspberry Pi, an
Arduino, sensors, put together here before they are bought and built, for gesture control and the medical layer's own hardware.
Not started. What it would need beyond what is here:

- **Pins and wires that mean something.** A part has pins with a job and a voltage; a wire joins two. Rules on the Mac, not the
  conversation model, say what is wrong: 5 V into a 3.3 V pin, no common ground, SDA and SCL crossed.
- **Small things made takeable.** Pins are 2.54 mm apart and a still hand is drawn to about 1.3 mm, a slow one to 3.6: zoom, and
  a wire end that jumps to the nearest pin.
- **Real sizes and pinouts,** from the makers' own drawings and data sheets, with the source kept.
- **What it cannot teach:** soldering, noise, a loose contact, and how a sensor really reads. Code is run in a simulator
  made for it (Wokwi is one to look at) or on the real board.

First one proposed: a small controller and a motion sensor for the wrist, as gesture control could use it.

To find out live: whether an open hand steers the cut without getting in the way, whether small parts in a hard build
can be picked up where they lie, and whether a part that is stuck is told apart from the one in front of it.
