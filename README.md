# GestureLayer for macOS

Control the Mac's cursor with one hand in front of the built-in camera: point to move, pinch
to click, double pinch to open, pinch and hold to drag, and pinch with the middle finger to
scroll.

Everything runs on the Mac. No camera frame, hand position, recording or metric is uploaded.
The one exception is a conversation with Ruby: once an OpenAI key is set up, the text of what
you say to her in conversation is sent to OpenAI for her reply. Your voice is transcribed on
the Mac and never leaves it. Ruby sessions save motion measurements locally.
Standalone runs save measurements when you request recording.

This branch is V2, in progress. V1 (one hand, tagged `v1-complete`) is the accepted baseline
and its gestures are unchanged. V2 adds: a second hand, tracked and measured while one hand
drives the cursor; head tracking, as context only; a keyboard shortcut that works from any
app; and a recorder that saves what was measured, what was derived from it and what the
program made of it, so that any change can be tried on recordings first. `docs/V2_NOTES.md`
says what is done, what was measured and what still needs testing with a person in front of
the camera. The feasibility prototype (V0) is kept at the git tag `v0-feasibility-pass`.

### Two hands

The first hand in view drives the cursor and keeps it until it has been out of view for
half a second; then the other hand, if it is in view, takes over. To hand over, lower the
hand that has the cursor. The preview draws the driving hand in colour and the other in grey.

| | Hand with the cursor | Other hand |
|---|---|---|
| Move the cursor, click, double-click, drag | Yes | No |
| Scroll (thumb + middle pinch, move up or down) | Yes | Yes |

So one hand can point and click while the other scrolls. The scroll goes to whatever is
under the cursor. Scrolling never takes the cursor. Only one hand's scroll is used at a
time: the one that started keeps it until it lets go, and the two are never added together.
The other hand's click and drag pinches are recognized and recorded but do nothing.

## Gestures

| Gesture | What it does |
|---|---|
| Point with the index finger | Moves the cursor |
| Pinch thumb and index finger | Click |
| Two quick pinches (within half a second, same spot) | Double-click: opens files, folders and apps |
| Pinch and hold, with drag mode on | Drag; open the fingers to drop |
| Pinch thumb and middle finger, move the hand up or down | Scroll |

Keep the middle finger extended when clicking. It is what tells a click from a scroll.

## Requirements

- A Mac with a built-in camera. Built and tested on a MacBook Air (Apple M5), macOS 26.6.2.
- Python 3.12 (3.12.8 was used). MediaPipe did not support newer versions when this was written.
- [uv](https://docs.astral.sh/uv/) to create the environment, or plain `venv` and `pip` (below).
- An internet connection once, for the packages and the hand model. None is needed to run.

## Setup (once)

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

The last two let Ruby recognise who is in front of the camera (YuNet, MIT licence; SFace,
Apache 2.0; both run in the OpenCV already installed). They are loaded for each check, about
every 2 s until someone is named and once a minute after, and released straight after it. Only
the faceprints of people who asked to be remembered are kept, in the login Keychain under
"GestureLayer Faces"; no image is saved. Without these files Ruby says face recognition is off.

The second model is for head tracking (which way the head is turned, never the eyes or the
expression). Without it the program runs as before and the preview says head tracking is off.
The third model marks shoulders, elbows, wrists, hips, knees and ankles when they are in the
picture. It does not read the eyes. Without it the hands and head still run.

Without uv, replace the first two lines with:

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

`requirements.txt` pins the packages used, among them MediaPipe (hand model), OpenCV (images
and the preview), NumPy, PyObjC's Quartz bindings (mouse and scroll events) and PyObjC's
AVFoundation and libdispatch bindings (the camera, read through macOS's own camera framework).

### Choosing the camera

Gesture control runs on one camera at a time: the Mac's own (`mac`, the default) or a Kreo Owl
USB webcam (`kreo`). Both run at 640x480, the size the cursor was tuned at: the Mac's camera at
30 frames a second, the Kreo at 60. The cameras are listed in `CAMERAS` in
`gesture_control/config.py`.

- **Choosing.** `--camera kreo` or `--camera mac`. The choice is remembered (in
  `~/Library/Application Support/GestureLayer/camera.json`), so the next run starts on it.
- **Switching while it runs.** Press `k` in the preview window, or ask Ruby: "Ruby, give the
  Kreo gesture control", "use the Mac camera", "swap the cameras", "which camera are you
  using?". With nothing running she keeps the choice for the next session. A switch lets go of
  anything held, and for half a second no picture is used, so on the new camera the hand comes
  into view and settles like any hand before it can click. It takes about 0.2 s to the Kreo and
  0.4 s to the Mac's camera.
- **Cameras by name.** A camera is found by its name, never by a number. One that is not
  connected is said, never replaced by another: a missing camera stops the program at start,
  and Ruby says so at wake-up. Plugging a camera in or out mid-session is said aloud; if the
  camera in use is unplugged, gesture control moves to the other one and Ruby says so.
- **Both cameras (combined mode).** `--both-cameras`, the `b` key, or "Ruby, use both cameras"
  ("use one camera" to stop). The camera with gesture control keeps it; the other watches your
  body, face and surroundings at 1080p, and the medical layer reads it. The preview shows both
  pictures side by side. Asking Ruby to give the other camera gesture control swaps their jobs.
  It costs the cursor about 1.5 ms a frame (measured on the Kreo at 60 frames a second).
- **Looking through one camera.** "Ruby, who do you see through the webcam?" or "what do you see
  from the Mac camera?". A camera not in use is opened for a moment and closed again, even with
  nothing running. With both cameras on, "who do you see?" answers for each camera.
- **Your face on each camera.** Ruby notes which camera each "remember my face" was learnt
  through. If yours was never learnt through the camera in use, she says so and asks you to face
  it and say "remember my face".
- **Body tracking on both cameras.** By default only the watching camera follows your body. "Ruby,
  track my body on both cameras" (or `--body-on-both` for one run) gives the camera with gesture
  control its own pose model, and "track my body on one camera" turns it off. The two views are
  never combined into one picture. The pose rules still read the camera you said is in front.
  With body tracking on both, the other camera adds to a check-in only when it has confirmed the
  same face; what it reads as normal never clears what the front camera's rule sees. From a side
  camera the lab shows the shoulder-to-hip line. That measurement is recorded, and it raises no
  check-in until side recordings have set its threshold.
- **Where each camera is.** "Ruby, the Kreo is on my right" (in front of me, on my left, on my
  right, high in the corner), "where are the cameras?", or
  `.venv/bin/python -m gesture_control.views kreo right` (`--clear` to forget). Kept in
  `camera_views.json` beside `camera.json`. The medical layer's pose rules (lean, collapse, chin up,
  arms raised, drop, posture, silent signs) were set from the front, so they read only a camera you have said is in
  front of you; through any other camera, or one whose place you have not said, they are
  "unavailable". Ruby asks once a session when she sees the camera you are in front of without
  knowing where it is, or when what she sees disagrees with what you told her.

### macOS permissions

macOS grants these to the app you start Python from, not to Python itself: Terminal, iTerm or
your editor. Under System Settings → Privacy & Security, give that app:

- **Camera**, to read the built-in camera. Without it the program stops with a message saying so.
- **Accessibility**, to move the cursor and click. Without it macOS silently ignores the
  events; the program prints a warning at start and the preview shows a red box when control is on.

Quit and reopen that app after granting either one.

## Run

```sh
.venv/bin/python -m gesture_control
```

A preview window opens showing the camera image, the tracked hands and status lines. Mouse
control starts **off**, so nothing moves until you switch it on.

**Control+Option+Command+M** switches mouse control on and off from any app, whatever window
is in front. Switching it off lets go of the mouse button first. It needs the Accessibility
permission the program already has; if macOS refuses, the program says so at start and the
preview keys still work.

The keys below work only while the preview window is focused (click it first).

| Key | Action |
|---|---|
| `m` | Mouse control on/off |
| `c` | Pinch click on/off (starts on) |
| `d` | Drag mode on/off: a held pinch drags instead of clicking at once |
| `r` | Reset the metrics |
| `1`–`9` | While recording: mark this moment (see `recordings/README.md`) |
| `q` / `Esc` | Quit and print a metrics summary |

Taking your hand out of view always gives the mouse back.
Quitting, Ctrl-C, closing the terminal window or the camera stopping all release the mouse
button first, so a drag in progress cannot be left stuck.

`.venv/bin/python gesture_v0.py`, the command used during feasibility testing, starts the same program.

### Reading the preview

The box at the bottom right says whether this program is moving the mouse: grey **MOUSE
CONTROL OFF**, green **MOUSE CONTROL ON**, or red if control is on but macOS is ignoring the
events because Accessibility permission is missing. The lines at the top follow a frame through
the program, so you can see where something goes wrong:

| Line | What it tells you |
|---|---|
| `camera … processed … skipped … stalls` | Frames per second from the camera and through the program; camera frames never processed; waits with no frame at all |
| `hand … dropouts … infer … frame->cursor` | Whether a hand was found, how often it was lost, and how long the hand model and the whole frame took |
| `index … middle …` | The two pinch readings, next to the values they must cross to click or scroll |
| `mode …` | What the program thinks you are doing: `point`, `PINCH`, `HOLD`, `DRAG`, `SCROLL`, `settling`, `no hand`, or a gesture being `kept` through a brief loss |
| `pointer raw … filtered … sent` | Screen position before smoothing, after smoothing, and as last sent to macOS |
| `tracks …` | How many hands are in view, which one has the cursor, how often it has changed hands, and each hand's left/right reading, identity confidence and mode |
| `head …` | Head yaw, pitch and roll in degrees, a 0–1 score for facing the screen, relative distance and the age of the reading; or why there is none |
| `intent …` | The program's confidence, 0–1, that you are engaged, selecting, clicking, scrolling or dragging. Shown and recorded; it acts on nothing |
| `[m] … [c] … [d] …` | The three toggles |
| `REC name: N frames` | Shown only while recording |

## Scope and limitations

It covers the built-in camera, the primary display and vertical scrolling. It does not cover
external cameras, more than one display, horizontal scrolling, custom gestures, two-handed
gestures, or anything read from the eyes, the face's expression or the voice.

Known limits:

- **Hand angle.** Clicks fail when the hand is turned steeply: edge-on to the camera, or with
  the fingers pointing at it. In one recording of pinches at many angles, 14 of 21 clicked.
  Facing the palm roughly toward the camera works best.
- **Tuned for one setup.** The thresholds in `gesture_control/config.py` come from one person's
  hand, one Mac and one room. Treat them as starting values.
- **Half-second wait on entry.** A hand that has just come into view cannot click or scroll
  for its first half second.
- **Hand leaving mid-drag.** After about a quarter of a second out of view the drag is dropped.
- **Response time.** A pinch is recognised 70–100 ms after it closes, at best: the Mac's camera runs
  at 30 frames per second and a pinch must be seen on two frames. On the Kreo at 60 frames a
  second the two frames take half as long; the gestures have not been re-tuned on 60-frame
  recordings yet.
- **A drag held with a loose pinch can be let go and picked up again.**
- **The preview window must stay open.** There is no background mode and no settings screen.
  Only the Control+Option+Command+M shortcut works without the preview focused.
- **Two hands and the head are new and lightly tested.** Their rules are tested on scripted
  data; `docs/V2_NOTES.md` lists what has not yet been tried live.
- **A force-quit cannot be caught.** If the program is killed outright (`kill -9`) during a
  drag, one real click on the trackpad clears the held button.

## How it works

```
camera → hand model → gesture recognition → pointer tracking → interaction → macOS events
```

- The blue rectangle in the preview is the active region. It maps to the whole primary display.
  It stops short of the bottom and right of the image so that the whole hand is still in view
  when the pointer is at those edges of the screen.
- The index fingertip drives the cursor, smoothed with a One Euro filter. While a pinch is closing
  the cursor follows the index knuckle instead, so curling the finger does not drag it off target.
- Pinch = thumb-tip to fingertip distance ÷ hand size, with separate enter and exit thresholds,
  and it must hold for two frames before it counts.
- Pinching pulls the fingertip toward the thumb, so the click lands where the cursor was
  120 ms earlier and the cursor holds still while pinched.
- A double pinch sends a real macOS double-click, with the second click placed exactly on the first.
- The middle finger tells the two gestures apart: near the thumb means scroll, well clear of
  it lets the index pinch click.
- A scroll or drag survives a quarter of a second of blur or lost tracking.
- Only the newest camera frame is processed. Frames the program is too slow for are dropped,
  never queued, so the cursor does not fall behind.

| File | Responsibility |
|---|---|
| `gesture_control/app.py` | The program: camera loop, preview window, keys, `--record` |
| `gesture_control/config.py` | Every tuning value, with the reason for each |
| `gesture_control/capture.py` | Opens the camera and keeps only the newest frame |
| `gesture_control/perception.py` | The hand model and the face model; the only code that uses MediaPipe |
| `gesture_control/head.py` | Runs the face model on its own thread, so it can never hold up the cursor |
| `gesture_control/gestures.py` | Decides whether a click pinch or a scroll pinch is active |
| `gesture_control/tracking.py` | Which part of the hand steers the cursor, and the smoothing |
| `gesture_control/mapping.py` | Camera image → active region → screen |
| `gesture_control/interaction.py` | Turns gestures into move, press, release, drag and scroll commands |
| `gesture_control/output.py` | Sends those commands to macOS; the only code that creates or posts events |
| `gesture_control/hotkey.py` | Listens for the Control+Option+Command+M shortcut from any app |
| `gesture_control/pipeline.py` | The per-frame path shared by the live program and replay, and which hand owns the cursor |
| `gesture_control/signals.py` | The raw, derived and intent frames passed between the layers |
| `gesture_control/identity.py` | Which detected hand is which, from frame to frame |
| `gesture_control/derive.py` | Signals computed from the raw frame alone |
| `gesture_control/intent.py` | What the hands are taken to be doing, from named rules |
| `gesture_control/recording.py`, `replay.py` | Recording signal sessions and replaying them |
| `gesture_control/diagnostics.py` | Metrics and the preview overlay |

## Tests

```sh
.venv/bin/python -m unittest discover -s tests
```

The tests run the real program loop on scripted and recorded hand positions, with the camera,
the hand model and macOS event posting replaced. They need no camera, no model file and no
permissions, and they do not move the mouse. Recorded sessions are compared event by event
with stored baselines, so a change in behaviour shows up as a failing test. See
`tests/fixtures/README.md`.

## Recording and replay

### GestureLayer and Ruby

Ruby is GestureLayer's offline voice listener. To wake Ruby by voice with Terminal closed,
install and start the local Ruby Wake helper from the checkout once.

```sh
.venv/bin/python -m gesture_control.ruby_wake install
```

Allow Microphone access for **Ruby Wake** if prompted. Say **“Ruby, wake up”** or
**“It's time to wake up, Ruby.”** The helper opens a dedicated Ruby Terminal and pauses its
microphone while Ruby runs. After Bella acknowledges you, say **“Ruby, start gesture control”**
to open the separate GestureLayer Terminal and turn on the camera. Close Ruby's Terminal
or press **Ctrl+C** there to return to wake listening. The helper operates offline and
saves no audio. Use `.venv/bin/python -m gesture_control.ruby_wake stop` to stop the helper.
Reopen **Ruby Wake** from your Applications folder to resume, or add the app to macOS Login
Items if you want it to start automatically after signing in. Its status log is at
`~/Library/Application Support/GestureLayer/ruby-wake/status.log`.

You can also start Ruby directly from the checkout, with the built-in camera still off.

```sh
.venv/bin/python -m gesture_control --ruby
```

Allow microphone access for your terminal when macOS asks. Once Ruby says it is listening,
say **Ruby** at the beginning or end of a command. Ruby uses the system's selected microphone
and keeps speech processing on the Mac. GestureLayer opens
a separate Terminal window for its session output. Allow Ruby to control Terminal if macOS
asks. **q** in the preview stops the session. **Ctrl+C** in Ruby’s Terminal quits Ruby.

| Action | Example commands |
|---|---|
| Start GestureLayer in V2 | “Ruby, start gesture control” or “Ruby, activate the gesture control” |
| Stop GestureLayer | “Ruby, kill off the gesture control” or “Ruby, deactivate gesture control”. In combined mode this stops only gesture control; the medical layer stays on. |
| Enable V3 | “Ruby, activate two-hand mode” or “Ruby, give me access to both hands” |
| Return to V2 | “Ruby, deactivate two-hand mode” or “Ruby, cut off two hands access” |
| Medical layer (production) | “Ruby, start the medical layer”. The camera comes on, the cursor stays still, and the preview marks wrists, knuckles, fingertips, nose, chin, and the shoulders, arms, hips and legs when the pose model is present. Ruby names each region and tells you if you should move closer, back, or toward the middle. The screen shows what it observes. “Ruby, I need help” sends the real alert. Until a pose rule has passed the lab, a pose alone does not start a check-in (`docs/medical/PLAN.md`). “Ruby, stop the medical layer” turns it off. |
| Lab (sandbox) | “Ruby, open the lab” or “Ruby, open the labs”. The same exoskeleton and the full scene below, with alerts that never leave the Mac: Ruby says who they would have gone to. “Ruby, close the lab” closes it. |
| Control and medical together | “Ruby, start combined mode” or “Ruby, watch me while I work”. “Ruby, stop the medical layer” leaves gesture control running. |
| Keep an eye on you | “Ruby, keep an eye on me” or “Ruby, watch over me”. With nothing running she opens the medical layer; during gesture control she adds the medical layer beside it (combined mode). In conversation she can offer the same when you sound tired or unwell. |
| Remember a face | “Ruby, remember my face, my name is Asha” (or “Ruby, remember my face” for the name in the contacts file). Look at the camera and turn your head slowly for a few seconds. Needs a camera session. Saying it again for the same name adds another look and keeps the earlier ones: do it in daylight and evening light, with and without glasses. Ruby keeps the newest six looks of each person. |
| Who is there | “Ruby, who do you see?” She names someone only when she is sure; otherwise she says she can't tell. The preview shows “Person:”. |
| Forget a face | “Ruby, forget my face” deletes the faceprints of the person she recognises now. |
| Look at wake-up | “Ruby, wake up” opens the camera for at most 4 s while her hearing loads, to see who is there, then closes it. Her Terminal prints what she saw. A name only when two checks in a row agree. |
| Theme song | Put MP3 files in `Theme songs/` in the checkout (git-ignored); Ruby picks one at random, not the last one played. “Ruby, I'm here”, “Let's get started, Ruby”, “Ruby, play my theme”, or your own words, always play it. “Stop the music” stops it. On its own it plays only as she wakes, only for the owner named in the contacts file and confirmed by face, at any hour, only after 3 hours away, and at most twice a day (`THEME_*` in `gesture_control/config.py`). It plays for up to 30 s at half volume, and its last 5 s fade out. Anything she says stops it, with a quick fade. |
| Report a symptom | “Ruby, my chest hurts”, “Ruby, I can't breathe”, “Ruby, my father collapsed”, “Ruby, he's having a seizure”, and similar. She says at once to call 112 and the first steps, with no internet needed. With the medical layer or combined mode on, the steps stay on screen with their source, and she offers to message your contacts: say “send the alert”. She never sends on a report alone, and never says help is coming. A denial (“my chest doesn't hurt”) or a what-if is not a report. The steps are from public first-aid sources and still await review by a doctor. |
| Kept awake | While the medical layer, combined mode or the lab runs, the Mac does not go to sleep on its own. Closing the lid still sleeps it, and then nothing is watched. If the camera stops, the session ends and Ruby says she is no longer watching over you. |
| Record a lab scenario | `.venv/bin/python -m gesture_control --vertical lab --record rw05-take1 --label RW05` with an ID from `docs/medical/SCENARIOS.md` (or `NORMAL` for ordinary use). Show one hand first, until Ruby has named it: the lab watches poses only after that. Then perform the scenario, never anything dangerous, and press q. What Ruby hears (a symptom, "I'm okay", "send the alert") is saved in the recording as words, never audio, and replayed with it. `.venv/bin/python -m gesture_control.lab_runner` replays every labelled recording and writes `recordings/medical-lab-report.md`. A pose rule or the hand signs reach the medical layer only when you add them to `PROMOTED_RULES` in `gesture_control/config.py`. |
| Record a posture (medical B) | `.venv/bin/python -m gesture_control --vertical lab --record p03 --label P03`, IDs P01 to P12 in `docs/medical/RECORD_COMMANDS.md`. Hold the posture about 30 s, then q. `.venv/bin/python -m gesture_control.posture_report` writes `recordings/medical-posture-report.md`: each measurement's middle value and range per posture. |
| Held things and the room (two cameras) | Teach Ruby your things: hold one up and say "Ruby, this is my remote" (and once, "this is my empty hand"). She then knows it in your hand through either camera, and the surroundings card shows it for 5 s. "What am I holding?" for anything you haven't taught: she says she is taking a detailed look and sends one close-up, faces blurred, to OpenAI. "What things do you know?", "forget my remote". Ruby remembers what each camera saw for 30 minutes ("where's my phone?"). A guided teach-and-test session: `.venv/bin/python -m gesture_control.held_check` (GestureLayer closed). |
| Calibrate the cameras | "Ruby, calibrate the cameras" in the lab or the medical layer, once Ruby knows who you are: sit upright, as you normally do, for 10 s. Ruby keeps your own upright for the camera you are in front of, and the pose rules read your posture from it, not from the upright they were set at. Kept in the Keychain, per person and per camera, and deleted with "forget my face". |
| Another room (optional, off unless asked) | Name the camera for a room once: `.venv/bin/python -m gesture_control.rooms kreo "Grandmother's room"`. Then, in the lab or the medical layer, "Ruby, watch the other room": that camera watches whoever is in that room with a medical layer of its own, and Ruby tells you on the Mac what happens there. "Stop watching the other room" goes back to what you had. Only for that session. See docs/rooms/PLAN.md. |
| Hindi and Telugu | English by default. Ruby understands Hindi by herself and answers in Hindi; say "Ruby, speak Telugu" for Telugu (Whisper cannot tell Telugu by itself), "speak English" to go back. Every time Ruby starts she is in English: the choice lasts only while she is on. Alerts are answered in English only until the safety words in docs/languages/SAFETY_WORDS.md are filled in and checked. |
| How warm the Mac is | "Ruby, is my Mac hot?", "check the heating status", "how busy is my Mac?": macOS's own heat level (cool, warm, hot, very hot), how many cores GestureLayer uses and whether both cameras are on, and power. Read on the Mac, never sent. When it is hot she says what would cool it. |
| Read something on the Mac | "Ruby, check my email", "any WhatsApp messages?", "what did Mom say?", "what's on my screen?", "where's my insurance pdf?". She reads it on the Mac. She says she is sending what she read before any of it goes to OpenAI. Where a file is, she says here and does not send it. A closed app stays closed until you ask her to open it. Passwords, the keychain and payments are never read, and nothing she reads can change a control. Her Terminal prints how long it took. See `docs/mac_access/PLAN.md`. |
| Do something on the Mac | "Open Safari", "make a note buy milk", "move the insurance pdf to Downloads", "delete the screenshot". She says what she will do and waits for a yes. Delete moves the file to the Trash. "Undo that" puts the last move back. "Send an email to name@example.com saying hello", "text +15551212 saying hello", "empty the Trash", "delete forever the old draft", "run echo hello": she prints the exact action in her Terminal, reads it aloud, and a yes does it. She says if Mail or Messages accepted it, not whether anyone received it. She does not buy, pay, use sudo, or change security or the medical alerts. |
| What is in your hand | "Ruby, what am I holding?" or "Ruby, what do you see?", in any mode. She answers from a fresh look, says "it might be" when unsure, and never names people from it. Phones are found well; small things like a mouse or a remote often are not. |
| Health profile | `.venv/bin/python -m gesture_control.health_profile edit Rohan` (or "Ruby, update my health profile"): age, conditions, medicines, allergies, doctor, notes, and what may go in an alert. Kept on this Mac only. A higher-risk person gets the check-in steps sooner, and the alert carries what they agreed to share. |
| More in the lab | The lab also shows the face (how open each eye and the mouth are, how level the mouth is), the light, the people and things in view (and what is in a hand), and, marked unproven, breathing movement and activity. Measurements only: nothing acts on them. Breathing and activity wait for the proof takes in `docs/medical/RECORD_COMMANDS.md` and `.venv/bin/python -m gesture_control.proof_report`. |
| Who is in the frame | Ruby names a person only from their face. Once named, she keeps the name while the face is hidden (head on the desk, bending down) as long as the same body stays in view; the overlay says "face hidden, followed by body". With no face but a body in view, the wake look and "who do you see" say someone is there whose face she can't see. |
| Postures | The lab and the detailed view (x) name the posture: sitting, head low, leaning left, leaning right, up (standing or bent down), out of view. Set from your posture takes; `docs/experiments/2026-12-05-named-postures.md`. No alert uses them yet. |
| Body profile | While Ruby recognises an enrolled face, she learns that person's body: sizes (shoulders, arms, torso) and shape (head, neck and chest width, from the body's outline). Kept in the Keychain, one per person, saved every 5 minutes and at quit, and shown in the lab. "Forget my face" deletes it too. Visitors get none. |
| Detailed skeleton | Press x in the lab or the medical layer: the body's outline, all 33 body points, green when sure, yellow when unsure, not drawn when not seen; elbow and knee angles; the head's height above the shoulders; each hand named by the body it belongs to. x again for the simple view. |
| Silent signs (lab) | When you cannot speak. **Signal for Help**: palm to the camera with the thumb tucked in, then fold your fingers down over it. Once, Ruby asks you to do it again; twice sends. During a check-in, once sends. **Held open palm**: fingers spread, level with your face, still for 5 s; Ruby says “Keep your hand up to send, lower it to cancel”, and 3 s more sends. **Thumbs up** answers a check-in with “I'm okay”. Wispr Flow's fist (thumb outside) and a click are never signs. In the lab only, until your recordings show they work (M4). |
| Hear session analysis | “Ruby, give me the analysis” or “How did my last session go, Ruby?” |
| Lab assist | In the lab, after Ruby has named your hand: hold your chin down with both hands still, shake both hands, raise both arms, or tilt your shoulders. She asks if you need help. Moving out of the pose cancels the question. With no answer she asks again at 20 s, says at 35 s that she will message your contacts in 10 seconds, and sends at 45 s; leaving the picture neither cancels nor hurries this. That, or “Ruby, I need help”, hands her note to the lab's sender, which sends nothing and says who would have received it. In the medical layer and in combined mode, “Ruby, I need help” hands the note to the sender agent. The agent delivers it on WhatsApp, then email, then text message, one contact at a time, and tells her who it was sent to. A voice call and a call to 112 are skills on that same agent, disarmed until a later phase. “Ruby, I am okay” before the note goes out stops the contacts who have not been reached. After it has gone out, she tells those contacts that you are okay. |

Emergency contacts live in `gesture_control/assist_contacts.json` (never committed): your
`name`, your `contacts` and `groups`, and optionally a `people` list for other people Ruby knows
by face, each with their own contacts:

```json
{"name": "Rohan", "contacts": [...], "groups": [...],
 "people": [{"name": "Amma", "contacts": [{"name": "Rohan", "whatsapp": "91..."}]}]}
```

Use the same name you gave Ruby when she remembered the face. An alert about Amma goes to her
own list; without one it goes to yours. Either way it never goes to Amma herself. An alert
names a person only when Ruby is sure who it is; otherwise it says “Someone at Rohan's
computer may need help”. Once an alert starts, it stays about that person even if their face
leaves the camera.

Phrases such as “Could you open GestureLayer, Ruby?”, “Turn both hands on, Ruby” and
“Ruby, go back to single-hand mode” map to the same actions as their equivalents above.
You can add “please” or “for me” to a request.

After Ruby replies, you have about 15 seconds to follow up without saying her name.
Try “Ruby, would one hand be easier for this edit?” while GestureLayer is active, then
say “Yes, do that” after Bella asks. Ruby checks the current controller state before
applying the proposal. Say “Never mind” to cancel. Press **Return in Ruby’s Terminal**
to interrupt Bella and speak again.

To add a shortcut, say **“Ruby, learn the phrase fire up hand tracking”** and then
**“Ruby, teach start gesture control.”** Ruby saves the confirmed phrase in
`models/ruby/learned-phrases.json`. Say **“Ruby, cancel lesson”** to clear it.
Say **“Ruby, call me Rohan”** or **“Ruby, keep routine replies short”** to save a local preference.
See [Ruby's local model and evaluation commands](docs/RUBY_CONVERSATION.md).

A voice stop releases held controls, closes the camera and closes the GestureLayer Terminal.
Ruby stays in its original Terminal and listens for the next start command. Ruby sessions
save their motion measurements, `terminal.log` and `analysis.md` under a timestamped folder
in `recordings/`. Use `--analyze NAME` for a named report or `--record NAME` to save signals
and the log. Named restarts use the next available name, such as `NAME-2`.

Ruby can summarize the latest finished recording while GestureLayer is active or off.
She speaks what happened and one moment to review, then prints the report path in her
Terminal. If that recording has signals only, asking for analysis generates its report.

Turning on both hands while the camera is off can also start GestureLayer directly in V3.
Ruby accepts equivalents such as “turn on both hands” and “disable two-hand mode.” It speaks
a confirmation through the Mac’s audio output. Bella (`af_bella`) is Ruby’s default Kokoro
voice. Replies are synthesized on this Mac as needed. Voice recognition pauses while Ruby
speaks or while the Wispr Flow gesture holds Fn.

```sh
.venv/bin/python -m gesture_control --list-ruby-voices
.venv/bin/python -m gesture_control --ruby --ruby-voice af_heart
```

The offline Kokoro pack contains all 54 voice profiles. From the [Kokoro ONNX release](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0),
place `kokoro-v1.0.int8.onnx` and `voices-v1.0.bin` in `models/kokoro/` when setting up a
fresh checkout. Ruby speaks its English replies using the selected voice.

For a fresh checkout, install the pinned requirements using the setup above.
Ruby hears with Whisper large-v3-turbo on the GPU, behind Silero VAD, which finds where each
sentence starts and ends and keeps silence and noise away from Whisper. Set it up once:

```sh
uv venv --python 3.12 .venv-ear
uv pip install --python .venv-ear/bin/python mlx-whisper
mkdir -p models/vad
curl -L -o models/vad/silero_vad.onnx \
  https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.onnx
HF_HUB_DISABLE_TELEMETRY=1 .venv-ear/bin/python -c "import mlx_whisper, numpy; mlx_whisper.transcribe(numpy.zeros(16000, 'float32'), path_or_hf_repo='mlx-community/whisper-large-v3-turbo')"
```

The last line downloads the model once; Ruby then runs it offline. Without `.venv-ear` or the
VAD model, her Terminal says so and closes.

Ruby's conversation uses OpenAI `gpt-6.2-sol`. Save your OpenAI API key in the macOS Keychain
once (it asks for the key and never echoes it):

```sh
security add-generic-password -s "GestureLayer Ruby OpenAI" -a ruby -w
```

`OPENAI_API_KEY` in the environment is used instead when it is set. Only the text of a
conversation turn is sent, with her personality, the controller state, your preferences and
the last ten turns; OpenAI is asked not to store it. During an alert the controller state
also says, in words, what she noticed and who was reached, so she can explain it to you. Exact
commands, the wake word, the medical layer and emergency alerts never wait for it. Without a key or a connection she keeps her
exact phrases.
While her Terminal is closed, openWakeWord listens for the wake phrase, and Whisper, loaded only
for that check, confirms the words. Train the wake model with
`.venv/bin/python -m gesture_control.train_wake`. It writes `models/wake/ruby.onnx`.

### V3 system-wide gesture control

`.venv/bin/python -m gesture_control --unified` starts GestureLayer immediately with keyboard
mode shortcuts. Both launch profiles damp rapid cursor reversals while pointing. The
gesture controls work the same in either profile.

GestureLayer starts in V2 single-hand mode with both hands tracked. The first tracked hand
owns the cursor, click, double-click and drag. Either hand can scroll with a thumb-to-middle
pinch. Press **d** in the preview to toggle V2 drag mode. To transfer the cursor, lower the
pointer hand for about half a second while the other stays visible and finishes any scroll.

Use **Control+Option+Command+U** to enable V3 and **Control+Option+Command+J** to return
to V2 from the keyboard. The preview and terminal show the selected mode.
In V3, hover over a target, then close both thumb-to-index pinches together. Separate your hands
to zoom in, bring them together to zoom out, or twist both hands to rotate. Open either pinch
to finish. macOS sends trackpad-style gestures to the foreground app. Zoom, content resizing
and rotation depend on the app and the view under the pointer. Edits uses the preview and
timeline actions below. Loss of tracking, an app switch, deactivation or pausing cancels the gesture.

In both modes, show an open palm then hold a fist to start Wispr Flow. Open that same hand to
stop. Use **Control+Option+Command+M** to pause or resume Mac control. Add **--analyze NAME** to
record motion signals and write a local analysis report when you quit.

### Edits preview and timeline

```sh
.venv/bin/python -m gesture_control --control-on --two-hand-transform --wispr-flow
```

This command starts the standalone Edits profile with two-hand transforms already enabled.

For a two-hand action, hover with the pointer hand until the preview displays the
action you want. Start with both pinches open, then close both thumb-to-index pinches
together. Open either hand to finish.

| Hover target in Edits | What both hands do |
|---|---|
| Video preview with a video clip selected | Spread or close to resize and turn to rotate, live. |
| Timeline tracks and clips in Select mode, or the ruler and zoom slider | Spread to zoom the timeline in, or bring your hands together to zoom out. |
| Start or end of a selected timeline clip in Slip, Trim, Roll mode | Bring your hands together to shorten that edge. Spread to extend it where source media permits. The edit applies on release. |

`--two-hand-transform` uses two pinches over the tracks to change the timeline view.
To move a clip on the timeline, enable V2 drag mode and drag it with the pointer hand.
If tracking is lost during a trim, the pending edit is cancelled.
`--analyze NAME` optionally saves the detected gesture events locally.

### V3 two-hand lab

```sh
.venv/bin/python -m gesture_control --two-hand-lab transform --analyze two_hand_transform
```

The camera preview opens beside the lab. Show both hands with the index pinches
open to arm the selected mode. Use thumb-to-index pinches to interact.

| Mode | Interaction |
|---|---|
| `transform` | Pinch two points inside the square. Move, spread or rotate both hands to translate, resize or rotate it. |
| `adjust` | Pinch inside the square to anchor it, and outside it with the other hand. Raise the outside pinch to grow the square and lower it to shrink it. |
| `frame` | Pinch opposite corners of the area. Open both hands to confirm the last rectangle. |
| `aim` | Start with `--control-on` to move the Mac pointer with its owner. Keep that hand open and pinch with the other hand to click. |
| `coordination` | Tap thumb to index together and in alternation, or keep one hand still while moving the other. The lab records timing and independent-motion events. |

Canvas actions stay inside the preview. A tracking interruption preserves completed
work, discards an unfinished selection and requires both hands to open before a fresh
grab. Each session has one mode. `--analyze` saves its events and summary locally.
Use `--events --verify` with the replay command below to list and verify lab events.
Tracking and timing use the built-in camera's image plane and frame cadence.

### V3 dictation and movement analysis

To enable the gesture and record a session for analysis, run:

```sh
.venv/bin/python -m gesture_control --control-on --wispr-flow --analyze fist_dictation_take
```

With Wispr Flow running and a text field focused, briefly show an **open palm**, then
hold a **closed fist** with either hand. After about two-thirds of a second the Mac holds
**Fn**, Wispr Flow's default push-to-talk shortcut. Wait for Wispr Flow to start, speak
while holding the fist, then open the same hand to release Fn and paste. Gesture Control
also releases Fn if it loses track of that hand or its pose for half a second, you pause system control with
Control+Option+Command+M, or you quit the app.

Gesture Control needs macOS Accessibility permission to post the shortcut. See
[Wispr Flow's dictation instructions](https://docs.wisprflow.ai/articles/6409258247-starting-your-first-dictation).

For a session with all system actions disabled, run:

```sh
.venv/bin/python -m gesture_control --observe --analyze motion_take
```

While recording, the focused preview accepts **v** for a voluntary movement marker and
**i** for an involuntary movement marker. Both are your own annotations. On exit,
`--analyze` saves `analysis.md` beside the session's signal files. The report explains
what was measured, how the hands and head readings relate, which commands were generated,
where movement occurred without a linked command, and which moments to review. An older
version-2 session folder can also be analyzed offline:

```sh
.venv/bin/python -m gesture_control.analysis recordings/two_hand_scroll
```

### Session files and replay commands

Record a run's measurements (never camera images) to the folder `recordings/NAME/`:

```sh
.venv/bin/python -m gesture_control --record NAME
```

Replay a recording through the same gesture code the live program uses, with no camera and
without touching the mouse:

```sh
.venv/bin/python -m gesture_control.replay recordings/NAME
.venv/bin/python -m gesture_control.replay recordings/NAME --events
.venv/bin/python -m gesture_control.replay recordings/NAME --verify
```

`--verify` checks that the replay reproduces exactly what the live run recorded.
`--intent` recomputes only the intent frames from the recorded derived signals. Recordings
made by V1 (`recordings/NAME.jsonl`) still replay.

Recordings stay on this Mac: everything in `recordings/` is git-ignored. See
`recordings/README.md` for the format, the marker keys, and how a recording becomes a
regression test.

Tune from recordings, not by guessing: record the gesture that misbehaves, replay it with a
candidate value, and count the outcomes. `docs/V1_NOTES.md` lists every change made that way,
with its evidence, and what was tried and rejected.

## Documents

| File | What it is |
|---|---|
| `docs/V1_NOTES.md` | Behaviour changes since V0, with the measurements behind each |
| `docs/V2_NOTES.md` | What each V2 phase did and measured, and where it departs from the V2 documents |
| `docs/v2/` | The V2 scope, technical contract, signal schema, plans and test plan |
| `docs/experiments/` | One write-up per signal experiment: hypothesis, recordings, numbers, decision |
| `experiments/` | The scripts that produced those numbers; they read recordings and change nothing |
| `docs/v1/` | The V1 scope, technical contract, implementation plan and test plan |
| `docs/V1_ACCEPTANCE.md` | The V1 acceptance run: what was tested and what the recordings show |
| `RESULTS.md` | The V0 feasibility result |
| `AGENTS.md` | Rules for coding agents working in this repository |
