# User guide

How to set up and use everything that runs today. What the project is, and why, is in the
[repository README](../README.md). Run every command here from the repository root; file paths
are written from there too.

- [Gesture control](#gesture-control): gestures, setup, cameras, permissions, limits
- [Ruby](#ruby): what is sent, what she does, what she refuses, how to start her
- [Medical layer](#medical-layer): the desk watcher and the rebuild
- [Tests](#tests), and [recording and replay](#recording-and-replay)

## Gesture control

### Gestures

| Gesture | What it does |
|---|---|
| Point with the index finger | Moves the cursor |
| Pinch thumb and index finger | Click |
| Two quick pinches, within half a second, in the same spot | Double-click |
| Pinch and hold, with drag mode on | Drag. Open the fingers to drop |
| Pinch thumb and middle finger, and move the hand up or down | Scroll |

Keep the middle finger extended when clicking. That is what tells a click from a scroll.

### Two hands

The first hand in view drives the cursor and keeps it until it has been out of view for half
a second. The other hand then takes over, if it is in view. To hand over, lower the hand that
has the cursor. The preview draws the driving hand in colour and the other in grey.

| | Hand with the cursor | Other hand |
|---|---|---|
| Move, click, double-click, drag | Yes | No |
| Scroll | Yes | Yes |

One hand can point and click while the other scrolls. The scroll goes to whatever is under the
cursor. Only the hand that started a scroll is used, until it lets go. The two scrolls are
never added together. The other hand's click and drag are recognised and recorded, and they
do nothing.

### Requirements

- A Mac with a camera. Built and tested on a MacBook Air (Apple M5), macOS 26.6.2.
- Python 3.12. 3.12.8 was used. MediaPipe did not support newer versions when this was written.
- [uv](https://docs.astral.sh/uv/), or `venv` and `pip`.
- An internet connection once, for the packages and the hand model. The cursor needs none after that.

### Setup

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
mkdir -p models
curl -L -o models/hand_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task
curl -L -o models/face_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task
curl -L -o models/pose_landmarker_heavy.task \
  https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/latest/pose_landmarker_heavy.task
curl -L -o models/face_detection_yunet_2023mar.onnx \
  https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
curl -L -o models/face_recognition_sface_2021dec.onnx \
  https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx
curl -L -o models/efficientdet_lite2.tflite \
  https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite2/int8/1/efficientdet_lite2.tflite
curl -L -o models/mobilenet_v3_large_embedder.tflite \
  https://storage.googleapis.com/mediapipe-models/image_embedder/mobilenet_v3_large/float32/latest/mobilenet_v3_large.tflite
# Ruby's voice recognition (voice_id.py): WeSpeaker ResNet34-LM, CC BY 4.0. SHA-256 7bb2f06e...ec068
curl -L -o models/voice_wespeaker_resnet34_lm.onnx \
  https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM/resolve/main/voxceleb_resnet34_LM.onnx
```

Without uv:

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

`requirements.txt` pins the packages used, among them MediaPipe (the hand model), OpenCV,
NumPy, and PyObjC for Quartz events and the camera.

The hand model is required for the cursor. The face model is head direction: yaw, pitch and
roll, never the eyes and never the expression. Without it the cursor runs as before and the
preview says head tracking is off. The pose model marks shoulders, elbows, wrists, hips, knees
and ankles for the desk watcher. Without it the hands and the head still run.

YuNet (MIT) and SFace (Apache 2.0) let Ruby recognise a person who asked to be remembered.
Faceprints stay in the login Keychain under "GestureLayer Faces". No image is saved. Without
those two files she says face recognition is off. The object detector and the image embedder
are for things held in the hand. The voice model is for people who asked Ruby to learn their
voice. Model files are git-ignored.

### Cameras

The cursor uses one camera at a time, at 640×480, the size it was tuned at. Cameras are found
by name, in `CAMERAS` in `gesture_control/config.py`: the Mac's own camera (`mac`, the default,
30 frames a second) or a Kreo Owl (`kreo`, 60 frames a second). A camera that is missing is
named. It is never silently replaced.

- **Choose.** `--camera kreo` or `--camera mac`. The choice is kept in
  `~/Library/Application Support/GestureLayer/camera.json`.
- **Switch while it runs.** Press `k` in the preview, or ask Ruby. A switch lets go of anything
  held. For half a second no picture is used, so the hand on the new camera settles before it
  can click.
- **Both cameras.** `--both-cameras`, the `b` key, or “Ruby, use both cameras”. The camera with
  the cursor keeps it. The other watches the body, the face and the surroundings, and the desk
  watcher reads it. “Use one camera” stops that.
- **Where a camera is.** “Ruby, the Kreo is on my right”, or
  `.venv/bin/python -m gesture_control.views kreo right`. Pose rules were set from the front, so
  they read only a camera you have said is in front of you. Through any other camera they are
  unavailable.

Each camera keeps its own measurements and timestamps. Losing a camera loses what that camera
added. The cursor continues on the camera that remains.

### macOS permissions

macOS grants these to the app you start Python from (Terminal, iTerm, or your editor), under
System Settings → Privacy & Security:

- **Camera**, to read the camera. Without it the program stops and says so.
- **Accessibility**, to move the cursor and click. Without it macOS ignores the events. The
  program warns at start, and the preview shows a red box when control is on.
- **Microphone**, for Ruby.

Quit and reopen that app after granting a permission.

### Run

```sh
.venv/bin/python -m gesture_control
```

A preview opens. Mouse control starts off, so nothing moves until you turn it on.

**Control+Option+Command+M** switches mouse control on and off from any app. Switching it off
lets go of the mouse button first. The keys below work while the preview is focused.

| Key | Action |
|---|---|
| `m` | Mouse control on or off |
| `c` | Pinch click on or off (starts on) |
| `d` | Drag mode. A held pinch drags instead of clicking at once |
| `r` | Reset the metrics |
| `1`–`9` | While recording, mark this moment. See `recordings/README.md` |
| `q` / `Esc` | Quit and print a metrics summary |

Taking the hand out of view gives the mouse back. Quitting, Ctrl-C, closing the terminal, or
the camera stopping all release the mouse button first, so a drag cannot be left stuck.
`.venv/bin/python gesture_v0.py` starts the same program.

### Reading the preview

The box at the bottom right is grey **MOUSE CONTROL OFF**, green **MOUSE CONTROL ON**, or red
when control is on and macOS is ignoring the events.

| Line | What it tells you |
|---|---|
| `camera … processed … skipped … stalls` | Frames from the camera and through the program. Frames the program was too slow for are dropped, never queued |
| `hand … dropouts … infer … frame->cursor` | Whether a hand was found, how often it was lost, and how long the model and the frame took |
| `index … middle …` | The two pinch readings, next to the values they must cross |
| `mode …` | `point`, `PINCH`, `HOLD`, `DRAG`, `SCROLL`, `settling`, `no hand`, or a gesture `kept` through a brief loss |
| `pointer raw … filtered … sent` | Screen position before smoothing, after smoothing, and as last sent |
| `tracks …` | How many hands are in view, which one has the cursor, and each hand's mode |
| `head …` | Head yaw, pitch and roll, a score for facing the screen, and the age of the reading |
| `intent …` | A 0–1 score for engaged, selecting, clicking, scrolling or dragging. Shown and recorded. It acts on nothing |
| `REC name: N frames` | Shown only while recording |

### How it works

```
camera → hand model → gesture recognition → pointer tracking → interaction → macOS events
```

- The blue rectangle in the preview is the active region. It maps to the whole primary display.
  It stops short of the bottom and right of the image so the whole hand is still in view when
  the pointer is at those edges.
- The index fingertip drives the cursor, smoothed with a One Euro filter. While a pinch is
  closing, the cursor follows the index knuckle, so curling the finger does not drag it off target.
- A pinch is thumb-tip to fingertip distance divided by hand size, with separate enter and exit
  thresholds, and it must hold for two frames.
- The click lands where the cursor was 120 ms earlier, and the cursor holds still while pinched.
- A double pinch sends a real macOS double-click, with the second click on the first.
- The middle finger separates the gestures: near the thumb means scroll, clear of it lets the
  index pinch click.
- A scroll or drag survives about a quarter of a second of blur or lost tracking.
- Only the newest frame is processed. Raw landmarks are kept. Smoothing is for the pointer and
  never replaces the measurement. A missing value is absent, never a made-up number.

| File | Responsibility |
|---|---|
| `gesture_control/app.py` | Camera loop, preview, keys, `--record` |
| `gesture_control/config.py` | Every tuning value, with the reason for each |
| `gesture_control/capture.py` | Opens the camera and keeps only the newest frame |
| `gesture_control/perception.py` | The hand model and the face model. The only code that calls MediaPipe |
| `gesture_control/head.py` | Face model on its own thread, so it cannot hold up the cursor |
| `gesture_control/gestures.py` | Click pinch or scroll pinch |
| `gesture_control/tracking.py` | Which part of the hand steers the cursor, and the smoothing |
| `gesture_control/mapping.py` | Camera image, active region, screen |
| `gesture_control/interaction.py` | Gestures become move, press, release, drag and scroll |
| `gesture_control/output.py` | The only code that posts events to macOS |
| `gesture_control/hotkey.py` | Control+Option+Command+M from any app |
| `gesture_control/pipeline.py` | The per-frame path shared by the live program and replay |
| `gesture_control/recording.py`, `replay.py` | Record a session and replay it |

Analysis code never posts events. A failure of the recorder, or of head tracking, leaves the
cursor running.

### Limits

- **One person's tuning.** The thresholds in `gesture_control/config.py` come from one hand,
  one Mac and one room. Treat them as starting values.
- **Hand angle.** Clicks fail when the hand is steeply edge-on, or when the fingers point at
  the camera. In one recording of pinches at many angles, 14 of 21 clicked. A palm roughly
  toward the camera works best.
- **Half a second on entry.** A hand that has just come into view cannot click or scroll for
  its first half second.
- **A drag is dropped** about a quarter of a second after the hand leaves.
- **A loose pinch** during a drag can be let go and picked up again.
- **Response.** A pinch is recognised 70–100 ms after it closes on the Mac's camera: 30 frames
  a second, and two frames are required. On the Kreo at 60 frames a second those two frames
  take half as long. The gestures have not been re-tuned on 60-frame recordings yet.
- **The primary display, and vertical scrolling.** Horizontal scrolling and a second display
  are outside what was tuned.
- **The preview stays open.** Control+Option+Command+M is the shortcut that works without the
  preview focused. There is no settings screen.
- **Two hands and the head** are in the program and covered by tests on recorded and scripted
  sessions. `docs/V2_NOTES.md` lists what still needs a person in front of the camera.
- **A force-quit cannot be caught.** If the program is killed outright during a drag, one real
  click on the trackpad clears the held button.

### Two-hand editing, and dictation

`.venv/bin/python -m gesture_control --unified` starts with the keyboard shortcuts.
**Control+Option+Command+U** turns on two-hand transforms. **Control+Option+Command+J** returns
to one-hand cursor control. Hover, then close both thumb-to-index pinches. Separate the hands
to zoom in, bring them together to zoom out, or twist to rotate. Open either pinch to finish.
macOS sends trackpad-style gestures to the app in front. What the app does with them depends
on the app.

In both modes, an open palm and then a held fist holds the Fn key for Wispr Flow's dictation,
if Wispr Flow is running and a text field is focused. Opening the hand releases it. Gesture
control also releases Fn if it loses that hand.

```sh
.venv/bin/python -m gesture_control --control-on --two-hand-transform --wispr-flow
.venv/bin/python -m gesture_control --two-hand-lab transform --analyze two_hand_transform
```

The lab modes `transform`, `adjust`, `frame`, `aim` and `coordination` stay inside the preview.
`--observe --analyze NAME` records motion and writes a local report, and posts no events.

### The workshop

```sh
.venv/bin/python -m gesture_control.workshop                       # the engine
.venv/bin/python -m gesture_control.workshop --model "jet engine"  # or "drone", or a file of yours by its name
```

Or say "Ruby, open the workshop", and "Ruby, close the workshop" when you are done. She then hears for it and answers
for it, so none of the sentences below need `--voice`. If gesture control is running she closes it first. If the
medical layer is watching, she does not: stop that yourself.

A four-cylinder engine on the screen, turned and moved by hand. Started by yourself, close the cursor program first.
The Kreo supplies the hands' distance from the screen. Without it, distance is a rough reading
from the Mac's camera. Pinch on the model to hold it, or close your whole hand on it. A second pinch resizes it. Pinch beside
it and move to turn it. Two quick pinches, or `r`, returns it to the start. `u` undoes the last thing. `q` quits.

The screen is a window: lean left and you see the model's left side, lean in and it grows. Where your head is at the
start is the middle; `h` switches this off, and on again from where you are then. Where parts lie behind one another,
the hand takes the one it has reached to. `d` switches between the two ways of measuring depth: where the cameras'
lines of sight cross, and their two layers made into one ("new depth", top left). Each key says what it did. The head
is followed by the Mac's camera alone. “This hand: Mac's camera only” means the Kreo does not see that hand, or
not well enough. You may tilt the Mac's lid: it is worked out again from a few seconds of your hand.

An open hand swept fast across in front of you turns the model a quarter that way: the hand on your right sweeps left, and
the one on your left sweeps right. A fast sweep down, from high in the picture, puts a pulled-apart model together. Keep
the other hand out of the picture, and hold nothing.

For precision: `f` makes every move a quarter as large; `x` keeps the model in place and turns it about one axis, 15 degrees
at a time; pressing either again goes back to normal. `s` turns it square to you. `i` shows only the part your hand is
on, and again shows all. `z` zooms into it with the rest faint, and again goes back.

**Say it your way.** Start with "Ruby" and use your own words: "Ruby, take the head cover off and show me the pistons", "Ruby,
where's the crankshaft?", "Ruby, I want to see inside", "Ruby, make it a bit bigger", "Ruby, show me the back", "Ruby, put it
back on". "It" is the part in your hand, under it, or the one you last named. Two to four things fit in one sentence. In real order she
takes off whatever is in the way first. "Ruby, what can I say?" gives examples. Plain requests
are done on the Mac at once. Anything else, such as "get that lid thing off" or "why is it so heavy?", goes to OpenAI with what is
on the bench, never your own models' names, and she does it or explains it in her own words. You can go on for 15 seconds
without saying her name. Without a connection she understands about three new sentences in four. "Undo that" takes back a
wrong one.

**The electronics bench.** Once: `brew install libngspice`. Then "Ruby, open the electronics bench", or
`--model "electronics bench"`. It opens in **learner mode**: 18 lessons, one for each kind of part in the box, from "Light
your first LED" to the Arduino and the parts of a robot. Each says on a card what a part does, the science of it and what
happens when it is joined to others; you guess before you switch on, break things on purpose, and end each lesson building
it alone. Pinch "Next" or an answer, or say "Ruby, next", "two", "go back", "say that again", "do this one for me" or
"give me a hint". It goes on by itself when the circuit is right. Pinch "Lessons" or say "show the lessons" to choose one;
"lesson 3", "the transistor lesson" or "teach me about capacitors" opens it, and "next lesson" the first not done. Those
you finish are kept, in `projects/lessons.json`. **Expert mode** (key `l`, or say it) has no lesson: the parts box,
projects and storage, and Ruby builds with you as a partner. "Look inside the board" (key `v`) shows the
metal strips in it and, with the power on in expert mode, the volts on each.

Pinch a leg, a wire's end or a part and take it over a hole; the board comes nearer while you carry something over it.
The ring shows the hole it will go into, and the small rings the four others joined to it. Turn your wrist to turn the part.
A quick pinch on the battery or a switch throws it. Dots show the current, and a simulator works out every volt and amp:
give a part too much and it gets hot, smokes and burns out. You can also say "connect the battery's plus to the resistor",
"flip the LED", "swap the 470 for the 100 ohm", "what if I used the 10k?", "why did it burn?" or "give me a hint".

In expert mode there is a **parts box** on the table, with six drawers and 60 kinds of part, and a seventh for what you stored yourself: LEDs, resistors, capacitors, sensors,
an Arduino, transistors, a relay, a regulator, a motor, a 555 timer, logic chips, a number display and a meter.

| Do | Say | Key |
|---|---|---|
| Take a part out of the box: pinch it, carry it to the board. Drop it on the box to put it away | "Give me a 4.7k resistor", "put a 555 timer in", "put the motor away" | |
| Open a drawer: a quick pinch on its name | "Open the logic drawer" | |
| Join things, by hand or by name. The long rails take the supply along | "Connect pin 3 of the timer chip to the red LED", "connect the battery's plus to the plus rail" | |
| Press a button: pinch it and hold. Turn a dial: pinch it and turn your wrist | "Press the button", "hold the button down", "turn the dial to 30 percent" | |
| Shade a light sensor or warm a temperature sensor: an open hand over it | "Cover the light sensor", "warm the temperature sensor" | |
| Measure. It draws what it read over the last seconds. Set to amps and put across a battery, its fuse goes | "Measure the LED", "measure from pin 3 to ground", "switch the meter to amps" | |
| Slow motion, 20 times slower; stop time; go back 5 seconds, also from a burnt part | "Slow motion", "pause", "rewind", "normal speed" | `t` `p` `y` |
| Keep a project and open it again. What you build is also kept by itself, as "last build" | "Save this as night light", "show my projects", "open the project night light" | `k` |
| Write everything out | "Export it" | `x` |

**Build big things out of small ones.** What works can be stored and used again as one part, a *module*. The simulator still works
out every part inside it. Change a module, and it is changed in every project that has it.

| Do | Say |
|---|---|
| Bring a place in the circuit out as a pin. Battery plus and minus are pins by themselves | "Bring out timer chip pin 3 as signal" |
| Store what is on the board, or some of it | "Store this as blinker", "store the red LED and the resistor as lamp" |
| Use it: from the Storage drawer, or by name | "Open the storage", "give me a blinker", "connect the blinker's signal to the lamp's plus" |
| Change it | "Open the blinker", change it, "store it" |
| Begin a project, in a space if you like | "New project arm in robots" |
| See your projects, and open one: the Projects button, or | "Show my projects", "open project arm" |
| Put projects together | "Add the project lamp to this", "take the 47k resistor from the project clock", "which projects use the blinker" |

**The Arduino.** Once: `brew install arduino-cli node`, then `arduino-cli core install arduino:avr` and `arduino-cli lib install Servo`. "Put an Arduino in", battery
plus to its vin and minus to its ground. It runs real Arduino programs, made by the real compiler, and they read and switch
the circuit around it.

| Do | Say |
|---|---|
| Put a program on it: blink, button, fade, dial or night light | "Load fade on the Arduino" |
| See the program and what it writes: the Program button, or | "Show the program" |
| Write your own in your text editor; each save goes on the board | "Edit the program" |
| Let Ruby write or change it | "Ruby, program the Arduino to blink three times and then wait" |
| Start it again | "Restart the Arduino" |

**Robot parts.** The Robots drawer has a servo, a distance sensor, a motor driver, a pack of four AA cells and USB power. Feed
motors and servos from the AA pack, and join every minus together.

| Do | Say |
|---|---|
| Let Ruby build it | "Ruby, build me a barrier that lifts when something comes near" |
| Four more programs: sweep and barrier (servo on pin 9), distance (trig on 7, echo on 8), drive (motor driver on 5, 4, 3) | "Load sweep on the Arduino" |
| Put something before the distance sensor, or hold an open hand in front of it | "Put something 20 centimetres from the distance sensor", "take the hand away" |
| Hold a servo or a motor still, and see what it then takes: pinch it, or | "Hold the servo" |

**The robot.** Two wheels, in a room with walls, boxes and a ball. The circuit on the bench rides on it and drives it.

| Do | Say |
|---|---|
| Get a whole one, wired and with a program. It takes the place of what is on the bench, and undo brings that back | "Ruby, build me a robot", then "switch it on" |
| Put your own circuit on wheels: the first motor is the left wheel, the second the right one. Or pinch *Let it drive* | "Put it on wheels" |
| Take it back to the table, to see or change how it is made | "Back to the table" |
| Move the robot, the ball or a box, and turn it with your wrist | Pinch it |
| Take a box from the pile; let go of it beyond the wall and it goes back | Pinch the pile, or "put a box in front of it" |
| Set the room | "Make a maze", "clear the room", "put the robot back to the start" |
| Look from behind it, or from above | "Follow the robot", "show the whole room" |
| Three programs: avoid turns away from walls, keep away stays 25 cm from what is before it, square drives a square | "Load keep away on the Arduino" |

The first distance sensor looks ahead, a second one to the left, a third to the right.

A pin takes 5 volts and gives 40 milliamps at most. Nine volts on a pin destroys it, as on a real one.

Any resistor from 1 ohm to 10M and any capacitor from 1 nF to 10,000 uF can be asked for by its value. The second of a kind is "red LED 2".
You can also ask Ruby for a result: "Ruby, I want an LED that blinks once a second, design it with me." She picks the
values, says why, and wires it in steps.

**Export** writes a folder in `projects/` (git leaves it out): `build.md`, hole by hole, to build the real one from;
`parts.csv`, what to buy; `wiring.csv`; `circuit.net` for KiCad; the Arduino's program as an `.ino` file; `circuit.cir` for a SPICE simulator; `bench.glb`, the bench in
3D; and a picture. Check each part's own data sheet before you build: the simulator uses typical values.

`j`, or "sound off", silences the clicks and the engine.

With `--voice` you can also say these: “isolate this”, “isolate the flywheel”, “show me piston two”, “show everything”, “pull
it apart”, “put it back together”, “lock the axis”, “fine mode”,
“give me an exploded view”, “zoom into the flywheel”, “zoom out”, “rotate it 90 degrees to the left”, “keep rotating”, “normal mode”, “straighten it”, “undo that”, “start
over”, “run the engine”, “stop the engine”, “hide the engine block”, “hide everything else”. “Ruby, faster” and “Ruby, slow
down” change how fast it runs. “Ruby, what is this?” and “Ruby, what does the flywheel do?” are answered aloud, from what the
program knows of each part; no language model is asked. A single word needs “Ruby” before it: “Ruby, undo”. It is heard on this Mac, and nothing is kept or sent.

```sh
.venv/bin/python -m gesture_control.workshop --practice      # 12 rounds onto a ghost engine, measured
.venv/bin/python -m gesture_control.workshop --grab grab1    # 3 1/2 guided minutes, to teach it a natural grab
.venv/bin/python -m gesture_control.workshop --teach swipe   # a gesture of your own, 15 times; any short name
.venv/bin/python -m gesture_control.workshop --ordinary      # what hands do when nothing is meant
```



To pull the engine apart, put thumb and middle finger together with the index finger up, then raise that hand, or
do it with both hands and move them away from each other (or press `e`). The other way puts it together. Apart, a
pinch on a part holds that part alone; let go by its outline and it goes back in. Each hand can hold a part of its own:
take one, wait half a second, then take another. Both hands closing together hold the whole model.

Together, hold the engine with one hand, and half a second later take a part with the other. It comes off the way a real
one would: a piston slides up its cylinder, the flywheel off along the crank, and once clear it is free in your hand.
Let it go over its place and it goes back in. A second hand beside the engine still resizes it. The wheels (flywheel,
pulley, cam gears) also turn the engine: take one with the second hand and move round it, or roll its near side up or
down. Let go while moving and it runs on for a moment. `g` runs the engine, slowly, and again stops it; taking a
part out stops it too. The piston that glows is the one firing.

`w` says on the screen what the part in your hand, or under it, is for.

| Say | Key | What it does |
|---|---|---|
| "Real order", "any order" | `o` | Parts come off only when a real one could, and go back the same way. A hand on a part that is stuck is told what comes off first |
| "Give me a hint" | `n` | The part to take off, or put in, next. It glows |
| "Cut it open", "close the cut" | `k` | Your open hand is the blade: it cuts across the way your palm faces, where your hand is. Pinch, and the cut stays there; then hold and turn the model as always. "Cut it open" again moves it |
| "Start the build challenge", "start a hard build", "end the build" | `b` | It flies to pieces and the clock runs. Easy is a fifth of the parts, medium half, hard all but one. Always in real order. Your times are kept in `recordings/workshop/builds.jsonl` |
| "Open the electronics bench" | | Build circuits: see below |
| "Open the jet engine", "open the drone" | `m` (the next one) | Another model |

**Your own models.** Put an `.stl`, `.obj` or `.glb` file in `models/workshop/` (git leaves that folder out) and open it
by the name of the file. It is made to fit the screen. The parts are those the file keeps apart; a single solid is divided
where its surface is not joined. A file does not say how a thing runs or which part holds which, so its parts come off
in any order and it does not run. Up to 600,000 triangles, and 60 parts: the smallest beyond that stay together.

If the Kreo or the Mac's lid is moved, the workshop notices and finds the Kreo again from your hands moving nearer
and further, five to ten seconds for a first place, while it goes on working. `c` sets it up afresh.

To see the depth itself, layer by layer (blue: the Mac's own, orange: the Kreo's, white: both together, with its error):

```sh
.venv/bin/python -m gesture_control.depth_view
```

A printed board can calibrate the two cameras:

```sh
.venv/bin/python -m gesture_control.calibrate --page
.venv/bin/python -m gesture_control.calibrate
```

`--record NAME` saves hand points, never pictures, under `recordings/workshop/`.
Live cursor control still reads one camera. A combined 3D measurement is used for the cursor
only after recordings show it beats that. `experiments/hand_depth.py` is the first experiment,
written up in `docs/experiments/2026-12-13-hand-depth.md`.

## Ruby

Ruby listens for her name, speaks with a voice generated on the Mac, and keeps gesture control
and the medical alerts working when there is no network.

### What stays here, and what is sent

Speech is transcribed on the Mac with Whisper large-v3-turbo behind a Silero voice-activity
model. Audio is not uploaded. While her Terminal is closed, a small wake model listens for the
wake phrase, and Whisper confirms the words. Neither is kept.

A conversation turn sends text to OpenAI (`gpt-6.2-sol` in `gesture_control/openai_ruby.py`),
with `store: false`: her instructions, the controller state, your preferences, and the last
ten turns. During an open incident the state includes, in words, what she noticed and who was
reached. It can include the parts of a health profile that person agreed to share in alerts,
and a short description of things the cameras saw. It never includes a picture, a measurement,
or a person's name taken from a picture.

Two exceptions, and she says so before either one:

- “What am I holding?”, for an object she was not taught: one close-up of the hand, faces
  blurred, low detail. If faces cannot be looked for, nothing is sent.
- A question about something on the Mac: she reads it here and says she is sending what she
  read. The read is information. It cannot start an action.

The OpenAI key lives in the Keychain, or in `OPENAI_API_KEY`. It is never written into this
repository. Without a key or a connection she still answers her exact phrases.

Faceprints and voiceprints are kept only for people who asked, in the Keychain, and can be
deleted. A visitor is unknown. An uncertain identity is said as uncertain.

### What she will do

| You say | What happens |
|---|---|
| “Ruby, start gesture control” | Opens the cursor session |
| “Ruby, kill off the gesture control” | Stops the cursor. In combined mode the desk watcher stays on |
| “Ruby, activate two-hand mode” / “cut off two hands access” | The second hand's transforms, or back to the single cursor hand |
| “Ruby, start the medical layer” | Camera on, cursor still. The preview marks the body points it can see. She says if you should move closer, back, or toward the middle |
| “Ruby, open the lab” | The same view. Alerts stay on the Mac, and she says who they would have gone to |
| “Ruby, watch me while I work” | Cursor and desk watcher together. Stopping the medical layer leaves the cursor running |
| “Ruby, keep an eye on me” | Opens the medical layer, or adds it beside the cursor |
| “Ruby, remember my face, my name is Sam” | Enrols that person. Look at the camera and turn slowly. Up to six looks are kept. “Forget my face” deletes the person she recognises now, including the body profile and the camera calibration for that person |
| “Ruby, who do you see?” | A name only when she is sure |
| “Ruby, my chest hurts”, and similar | She says at once to call 112 and the first steps, with no internet. She offers to message contacts. “Send the alert” sends. A report alone does not. A denial or a what-if is not a report. The steps are from public first-aid sources and still await a doctor |
| “Ruby, I need help” | In the lab, the note stays on the Mac. In the medical layer, the sender tries WhatsApp, then email, then text, one contact at a time, and tells her who the app accepted. She does not say the message was received, and she does not say help is coming |
| “Ruby, check my email”, “any WhatsApp messages?”, “what's on my screen?” | She reads it on the Mac, says she is sending what she read, then asks the model. A closed app stays closed. Where a file is, she answers here and does not send the text |
| “Ruby, open the Saturday chat on WhatsApp and read the latest message” | Read on the Mac. A summary or a draft sends text only after she says so |
| “Ruby, talk to the Saturday chat about dinner for 15 minutes” | She offers one chat, one topic, and at most five outgoing messages. “Ruby, start replying” confirms it. “Ruby, stop replying” ends it. She names herself in the first message. A reply you send yourself ends the session |
| “Open Safari”, “move the notes pdf to Downloads”, “delete the screenshot” | She says what she will do and waits for a yes. Delete moves the file to the Trash. “Undo that” puts the last move back |
| “Send an email to name@example.com saying hello”, “text +15551212 saying hello”, “empty the Trash”, “run echo hello” | She prints the exact action, reads it aloud, and only your own words for that action do it. A plain yes does not send, permanently delete, or run a command |
| “Ruby, what am I holding?” | From a fresh look. She says “it might be” when unsure. Phones are found well. A mouse or a remote often is not |
| “Ruby, this is my remote” | Teaches that object, after one teaching of the empty hand. “Forget my remote” removes it |
| “Ruby, the Kreo is on my right” | Remembers where that camera sits: in front, on the left, on the right, or high in the corner. Pose rules read only a camera you have said is in front |
| “Ruby, watch the other room” | After `.venv/bin/python -m emergency.rooms kreo "the other room"`. That session only. “Stop watching the other room” returns |
| “Ruby, speak Telugu” / “speak English” | English at every start. Hindi is understood and answered. Telugu is a choice for the session. Alerts stay in English until `docs/languages/SAFETY_WORDS.md` is filled in and checked |
| “Ruby, give me the analysis” | She speaks the last session and prints the report path |

You can add “please”. After she replies you have about 15 seconds to follow up without her name.
“Yes, do that” accepts an offer. “Never mind” cancels. Return in her Terminal interrupts her.
“Ruby, learn the phrase fire up hand tracking”, then “Ruby, teach start gesture control”, saves
a shortcut on this Mac. “Ruby, call me Alex” saves a local preference.

Every message she sends ends with her signature, so it is not mistaken for yours:

```
Ruby
Personal Assistant to Rohan
```

### What she will not do

She does not buy, pay, use sudo, or change security settings or the medical alerts.
She does not read passwords, the keychain, or payments.
A recipient is a name looked up on the Mac, in WhatsApp chats and Contacts. A number or an
address found in something she read is never used.
Something she read cannot start an action. The model cannot start one either.
She does not call 112 on her own. A voice call and an emergency-services call are skills on
the sender, and they are disarmed.

### How an alert chooses people

Contacts live in `gesture_control/assist_contacts.json`. That file is git-ignored. It is never
committed. Create it on the Mac. The numbers below are placeholders.

```json
{"name": "Alex",
 "contacts": [{"name": "Sam", "whatsapp": "910000000000", "email": ""}],
 "groups": [{"name": "House circle", "search": "house"}],
 "people": [{"name": "Sam", "contacts": [{"name": "Alex", "whatsapp": "910000000000"}]}]}
```

Use the same name you gave when the face was enrolled. An alert about another enrolled person
goes to that person's own list. With no list of their own, it goes to yours. It does not go
to the person the alert is about. A name is used only when Ruby is sure who is there.
Otherwise the alert says “Someone at Alex's computer may need help”, using the name in the
file. Once an alert starts, it stays about that person.

In the lab, after she has named your hand: chin down with both hands still, both hands shaken,
both arms raised, or the shoulders tilted. She asks if you need help. Moving out of the pose
cancels the question. With no answer she asks again at 20 seconds, says at 35 seconds that she
will message contacts in 10 seconds, and hands the note over at 45 seconds. Leaving the picture
neither cancels nor hurries this. The lab sender delivers nothing. In the medical layer the
same timings apply to a pose only after that rule is listed in `PROMOTED_RULES` in
`gesture_control/config.py`. “Ruby, I am okay” before the note goes out stops the contacts who
have not been reached.

Silent signs, when you cannot speak, are in the lab until recordings show they work. The
Signal for Help is a palm with the thumb tucked, then the fingers folded over it. A held open
palm at face height is the other. Thumbs up answers a check-in with “I'm okay”.

A health profile (age, conditions, medicines, allergies, doctor, notes, and what may go in an
alert) stays on this Mac:

```sh
.venv/bin/python -m emergency.health_profile edit Alex
```

### Starting her

Wake her with the Terminal closed:

```sh
.venv/bin/python -m gesture_control.ruby_wake install
```

Allow Microphone access for Ruby Wake if macOS asks. Say “Ruby, wake up” or “It's time to wake
up, Ruby.” The helper opens her Terminal and pauses its own microphone while she runs. It
saves no audio. `.venv/bin/python -m gesture_control.ruby_wake stop` stops it.

Or start her from the checkout, with the camera still off:

```sh
.venv/bin/python -m gesture_control --ruby
```

Say “Ruby” at the beginning or end of a command. **q** in the preview stops the cursor session.
**Ctrl+C** in her Terminal quits Ruby. Bella (`af_bella`) is the default Kokoro voice.

```sh
.venv/bin/python -m gesture_control --list-ruby-voices
.venv/bin/python -m gesture_control --ruby --ruby-voice af_heart
```

Place `kokoro-v1.0.int8.onnx` and `voices-v1.0.bin` from the
[Kokoro ONNX release](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0)
in `models/kokoro/`. Her hearing, once:

```sh
uv venv --python 3.12 .venv-ear
uv pip install --python .venv-ear/bin/python mlx-whisper
mkdir -p models/vad
curl -L -o models/vad/silero_vad.onnx \
  https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.onnx
HF_HUB_DISABLE_TELEMETRY=1 .venv-ear/bin/python -c "import mlx_whisper, numpy; mlx_whisper.transcribe(numpy.zeros(16000, 'float32'), path_or_hf_repo='mlx-community/whisper-large-v3-turbo')"
```

The key, once. The command asks for it and does not echo it:

```sh
security add-generic-password -s "GestureLayer Ruby OpenAI" -a ruby -w
```

`OPENAI_API_KEY` is used when it is set. Train the wake model with
`.venv/bin/python -m gesture_control.train_wake`. It writes `models/wake/ruby.onnx`.

Theme songs are MP3 files in `Theme songs/`, git-ignored. She can play one when you ask, and
on her own only as she wakes, only for the person named in the contacts file and confirmed by
face, after three hours away, and at most twice a day.

The earlier on-device conversation model is retired. `Ruby training/README.md` keeps that
record. `Ruby training/personality.txt` is still her instructions.

## Medical layer

### The desk watcher

“Ruby, start the medical layer”, “Ruby, open the lab”, and “Ruby, watch me while I work” are
the three ways in. While any of them runs, the Mac does not sleep on its own. Closing the lid
still sleeps it, and then nothing is watched. If the camera stops, she says she is no longer
watching.

The lab shows the body, the face (how open each eye and the mouth are), the light, the people
and the things in view, and, marked unproven, breathing movement and activity. Those last two
wait for the proof takes in `docs/medical/RECORD_COMMANDS.md`. Press `x` for the detailed
skeleton: 33 body points, green when sure, yellow when unsure, omitted when not seen.

Record a scene, or a posture and its report. Perform nothing dangerous. The old scenario scorer
(`emergency.lab_runner`) was removed on 12 December 2026; the tag `product-baseline-2026-12-12` keeps it.

```sh
.venv/bin/python -m gesture_control --vertical lab --record rw05-take1 --label RW05
.venv/bin/python -m gesture_control --vertical lab --record p03 --label P03
.venv/bin/python -m gesture_control.posture_report
```

Scene ids are in `docs/medical/SCENARIOS.md`. Posture ids P01 to P12 are in
`docs/medical/RECORD_COMMANDS.md`. What she hears is saved as words, never as audio.
A pose rule or a hand sign reaches production only when it is added to `PROMOTED_RULES`.

Posture names in the lab (sitting, head low, leaning, standing or bent, out of view) come from
recorded takes. No alert uses them yet. Leaving the camera is a change in what can be seen.
It is not treated as a collapse. Silence after a check-in is not treated as proof that someone
cannot answer. A normal camera reading does not override a credible report of an acute symptom.
An explicit request for help does not need a pose.

The rules of what may be concluded are in `docs/medical/SCOPE.md`. The order they were built
in, and what is still a later phase, is in `docs/medical/PLAN.md`.

### The product rebuild

`medical_layer/` is the product for many people, many cameras and many kinds of place.
Phase 0 is in progress. Its result notes, `docs/medical_layer/results/`, record what was
measured. The [package README](../medical_layer/README.md) says the same status in short.
The scope of the product is `docs/medical_layer/SCOPE.md`. The phases are
`docs/medical_layer/BUILD_PLAN.md`. Where they differ, the plan wins.

The same boundaries hold for both medical parts. An observation is a measurement. The software
does not diagnose. Emergency services are called only after a person agrees. A message is
described as delivered only when the app accepted it, and it is never described as received
or as help on the way. One incident belongs to one person. Evidence from two people is not
merged. Footage for a dataset is recorded only with the consent of everyone in it, and it
stays on this Mac. It is not in git.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests
```

The gesture tests run the real program loop on scripted and recorded hand positions. The
camera, the hand model and macOS event posting are replaced. They need no camera, no model
file and no permissions, and they do not move the mouse. Recorded sessions are compared event
by event with stored baselines. See `tests/fixtures/README.md`.

When a gesture changes, the test changes with it. A rejected idea is written in
`docs/experiments/` and left out of the cursor.

## Recording and replay

```sh
.venv/bin/python -m gesture_control --record NAME
.venv/bin/python -m gesture_control.replay recordings/NAME --verify
```

`--verify` checks that the replay reproduces what the live run recorded. Recordings stay on
this Mac: `recordings/` is git-ignored, apart from this explanation and the small fixtures
under `tests/fixtures/recordings/`. The format, the marker keys, and how a recording becomes
a regression test are in `recordings/README.md`.

Tune from recordings. `docs/V1_NOTES.md` lists every cursor change made that way, with the
evidence, and what was tried and left out.
