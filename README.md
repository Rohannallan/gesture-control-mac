# GestureLayer

**A Mac that sees your hands, talks with you, and is learning to notice when someone needs help.**

Three projects that start from the same question: what can a computer do once it understands the
people in front of it?

| | What it is | Where it stands |
|---|---|---|
| ✋ **[Gesture control](#gesture-control)** | Your hand in the air drives the Mac: point, click, drag, scroll. And [a workshop](#the-3d-workshop) where you hold machines in both hands | **Works.** V1 accepted and frozen; two hands and the workshop are being built on it |
| 💎 **[Ruby](#ruby)** | A personal assistant who listens, speaks and acts on the Mac, within strict limits on her authority | **Works**, on the one Mac she was built for |
| 🫀 **[Medical layer](#medical-layer)** | Cameras that notice when someone may need help and tell the right people, with evidence | **Research.** Being rebuilt from its foundations. Does not detect falls yet |

![Recorded hand landmarks on the left, and the cursor movement, clicks, drag and scroll the program made from them on the right](docs/media/gestures.gif)

*Real recorded hand landmarks, and what the program did with them. These are the same recordings
the regression tests replay.*

**Python · MediaPipe · OpenCV · Quartz / PyObjC · Whisper · ONNX · ModernGL.** More than 1,400
automated tests.

## The vision

Iron Man's workshop, on an ordinary desk. You reach out and hold a digital object as if it were in
your hands. An assistant who knows you is there to talk to, and does what you ask. Around you, a
system understands the room well enough to act when something goes wrong.

I am building it in that order, from the hand outward:

1. **Hands that hold, not command.** Click and drag came first. Now both hands take, turn and
   resize a 3D model, using more than one camera. Later come parts you can pull out, voice
   ("isolate this"), and hardware of my own.
2. **An assistant with judgement.** Ruby should know who is speaking, be honest about what she
   does not know, and never act on anyone's authority but mine.
3. **A layer that looks after people.** For homes, gyms, hospitals and streets: understand the
   place and the people, see when someone goes down, and reach those who can help. The long-term
   goals are a body camera for personal safety, and following several casualties at once.

## Gesture control

An ordinary webcam becomes a pointing device. The hand model finds 21 points on the hand, and
everything after that is this project's own work: telling a click from a scroll, keeping the cursor
still while the fingers close, and letting go safely when a hand disappears.

```mermaid
flowchart LR
    A[Camera<br/>newest frame only] --> B[Hand model<br/>21 points]
    B --> C[Gestures<br/>click or scroll pinch]
    B --> D[Pointer<br/>One Euro filter]
    C --> E[Interaction<br/>press, drag, release]
    D --> E
    E --> F[macOS events<br/>one module only]
    B -.-> R[(Recorder)]
    R -.-> T[Replay and<br/>regression tests]
```

The rules are tuned on recordings. Some of the problems, and what fixed them:

| Problem | Cause found | Result |
|---|---|---|
| Quick double pinches were missed | The 1.5 s pairing window also caught unrelated pinches | **18 of 18** paired with a 0.5 s window, from 5 of 18 |
| The cursor flickered at the bottom of the screen | The hand was partly outside the camera's view | **1.4** brief losses a minute there, from 22.7 |
| The cursor crawled in full-screen games | macOS took about 95 ms to service the preview window, and the cursor waited for it | **18–28** cursor updates a second on its own thread, from about 7 |
| Tilting a hand looked like pushing it | One camera cannot separate tilt from distance | **1.4 cm** of false movement with two cameras, from 8.9 cm or more (one take) |

In the V1 acceptance run, none of 54 clicks became a double-click or a scroll, and all 34 quick
pairs were sent as double-clicks. Those counts come from what the program did, so they cannot show
a pinch it missed. The thresholds were tuned on one person's hand.

### The 3D workshop

<img src="docs/media/workshop.gif" width="560" alt="A running four-cylinder engine cut open, then a jet engine cut open, then a drone flying to pieces">

*The workshop's own renderer, with a scripted hand. The cut, the build and the new machines are new and still to be tuned with real hands.*

Machines you hold in both hands. Say "Ruby, open the workshop", or run it yourself.

| | |
|---|---|
| **Hold it** | One hand turns and moves it, two resize it. Hold it with one and pull a part out with the other |
| **Run it** | A four-cylinder engine, a jet engine and a drone. Pistons, valves, shafts and blades move together, off one turning angle |
| **Cut it open** | An open hand is the blade. Cut it while it runs, and look inside |
| **Real order** | A piston comes out only once the cover, the head and the oil pan are off. It says what is in the way |
| **Build it** | The machine flies to pieces and you put it together against the clock |
| **Bring your own** | Any STL, OBJ or GLB file. It stays on your Mac |
| **Talk to it** | "Open the jet engine." "Cut it open." "Ruby, what is the crankshaft?" Understood on the Mac |

[How to use it](docs/GUIDE.md#the-workshop) and [the plan](docs/workshop/PLAN.md).

## Ruby

Ruby is a voice assistant in the spirit of JARVIS: quick, honest, and on your side. Say her name
and she can run gesture control, read a message or the screen, find a file, open an app, draft a
reply, or keep an eye on you while you work.

The interesting part is what she is **not** allowed to do:

- **Words start actions. Nothing else does.** A command hidden in an email or a web page she reads
  cannot start anything, and neither can the language model.
- **Serious actions need their own words.** To send, permanently delete or run a command, she shows
  the exact action and waits for "Ruby, send the message". A plain yes is not enough. The one
  standing permission is a WhatsApp reply session: one chat, one topic, a time limit, at most five
  messages, and she says who she is.
- **She does not overclaim.** "The app accepted it" is never reported as "they received it", and she
  never says that help is coming.
- **The important things work offline.** Waking, exact commands, gesture control and noticing a
  request for help never wait for a language model.

```mermaid
flowchart LR
    M[Microphone] --> V[Voice activity] --> W[Whisper<br/>on the Mac]
    W --> X{Exact command?}
    X -- yes --> L[Runs on the Mac]
    X -- no --> O[Language model<br/>text only]
    O --> S[Spoken reply<br/>voice made on the Mac]
    O -. can suggest .-> Y{Your confirmation}
    Y -- yes --> L
```

Audio never leaves the Mac. Conversation goes to OpenAI as text, with response storage turned off,
and she says so before sending anything she read on the Mac. In one case a picture goes too: asked
what you are holding, she tells you first, then sends one close-up of the hand with faces blurred. Her hearing was chosen by test: Whisper made 4 errors in 260 words
where the previous model made 53
([experiment, on synthetic voices](docs/experiments/ruby_speech_models.md)).

## Medical layer

> [!IMPORTANT]
> Research, not a medical device. It does not diagnose, and nobody should rely on it for safety.

The goal is a system for any place and any camera that sees when a person goes down, checks on
them, and reaches the right people with evidence. There are two separate pieces today:

- **The desk watcher** runs beside Ruby. Asking for help can message your contacts. Camera rules
  stay in the lab, where alerts never leave the Mac, until recordings show that they work. So far
  none has been promoted.
- **The rebuild**, [`medical_layer/`](medical_layer/README.md), is the real product, for many
  people and many cameras.

**Why a rebuild?** The first version was not usable on real footage: it missed people lying down and
swapped identities. I removed it, kept a list of
[its 62 failures](docs/medical_layer/LESSONS.md), and made each one a check the new system has to
pass.

```mermaid
flowchart LR
    P0[<b>Phase 0 · now</b><br/>Benchmark, cameras,<br/>floor, visibility] --> P1[People<br/>and bodies] --> P2[Tracking<br/>and place] --> P3[Events and<br/>incidents] --> P4[Alerts and<br/>console] --> P5[Pilot]
    style P0 fill:#ff8a2a,color:#000,stroke:#ff8a2a
```

Some lines it will not cross:

- An observation is not a diagnosis. "On the floor and not answering" is something a camera can
  report. "Heart attack" is not.
- Missing is "unavailable", never "fine". Silence is not proof that someone is all right.
- A person agrees before emergency services are called.
- Every incident belongs to one person, and keeps its evidence and where it came from.

Read the [scope](docs/medical_layer/SCOPE.md), the [build plan](docs/medical_layer/BUILD_PLAN.md)
or the [Phase 0 results](docs/medical_layer/results/README.md).

## How it is built

- **Recordings before opinions.** Sessions are saved as hand points, not video, and replayed through
  the real program. A gesture change that alters a past result fails a test.
- **Rejected ideas are kept.** [`docs/experiments/`](docs/experiments/) records what was tried, the
  numbers, and the decision, including the ideas that lost.
- **Fail safe.** Losing the hand, the camera or the program mid-drag releases the mouse. Only a
  forced kill cannot be caught.
- **Boundaries are tested.** Only one module can post mouse events, and the medical product cannot
  import Ruby or the cursor. Tests enforce both.
- **AI coding agents, under written rules.** I set the direction, the limits and the pass marks, and
  test it live. The agents work to [`AGENTS.md`](AGENTS.md).

## Setup

You need a Mac with a camera, Python 3.12 and [uv](https://docs.astral.sh/uv/). For the cursor alone:

```sh
git clone https://github.com/Rohannallan/gesture-control-mac.git
cd gesture-control-mac
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
mkdir -p models
curl -L -o models/hand_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task
.venv/bin/python -m gesture_control
```

Allow Camera and Accessibility for your terminal when macOS asks. Mouse control starts **off**;
**Control+Option+Command+M** turns it on and off from any app. Ruby, the other models, the cameras
and every command are in the **[user guide](docs/GUIDE.md)**.

Run the tests, with no camera and no permissions needed:

```sh
.venv/bin/python -m unittest discover -s tests
```

## Find your way around

| Path | What is there |
|---|---|
| [`gesture_control/`](gesture_control/) | The cursor, the workshop and Ruby |
| [`emergency/`](emergency/) | The desk watcher |
| [`medical_layer/`](medical_layer/) | The medical rebuild, on its own |
| [`tests/`](tests/) | Tests, and the recorded sessions they replay |
| [`docs/GUIDE.md`](docs/GUIDE.md) | How to set up and use it |
| [`docs/README.md`](docs/README.md) | Map of the designs, measurements and experiments |

## About

Built by **Rohan**, an engineer by background and an entrepreneur by ambition, in India · [GitHub](https://github.com/Rohannallan) ·
[aevron.co](https://www.aevron.co)

The code is here to be read. All rights are reserved, and reuse needs permission: see
[NOTICE.md](NOTICE.md).
