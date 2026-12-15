# Two cameras: the Mac's camera and the Kreo webcam

Owner's request, 6 December 2026:

1. set up the Kreo properly, through AVFoundation, at 1080p and 60 frames a second;
2. plan how both cameras are used, what that achieves and how;
3. switch easily between the Kreo and the Mac's camera, back and forth, and a combined mode;
4. give Ruby complete access to both cameras.

Step 1 is done (commit a9c9f78). This plan covers 2 to 4.

Owner's decisions, 6 December 2026:
- Gesture control goes to whichever camera faces him, in single and combined mode alike: the
  Mac's camera by default, the Kreo when he is turned towards it and asks Ruby.
- The AGENTS.md rule below is approved, and the choice is remembered.
- The Kreo's resolution and wide angle are to be used much more, and depth from measured
  distance is wanted later (C5).

C1, C2 and C3 are built (see "Order of work"). The owner found the Kreo at 60 frames a second
"surprisingly very smooth" for clicking and gestures (6 December 2026).

## What each camera is (measured 6 December 2026)

| | Mac's camera | Kreo Owl |
|---|---|---|
| Where | Fixed to the screen, facing you | Movable: on the screen, to the side, high in a corner |
| Fastest | 30 frames a second at any size | 60 a second at 640x480, 1280x720 and 1920x1080 |
| Through GestureLayer | 29.8 processed, 0 skipped | 59.5 processed, 0 skipped |
| First picture after opening | 0.9 s | 0.2 s |
| Focus, view | Fixed, Center Stage camera | Autofocus, about 78° (Kreo's figure; not measured) |
| Link | Built in | USB 2.0 through the USB-A to USB-C adapter |

## What two cameras unlock

| Capability | How | What it needs first |
|---|---|---|
| **A faster cursor** | The Kreo in front at 60 a second: a new picture every 16 ms instead of 33 | Recordings at 60 to re-tune the two-frame pinch (`GESTURE_FRAMES`), which now confirms in 33 ms instead of 67 |
| **Seeing what the front camera cannot** | The Kreo to the side or high in a corner watches the body. A fall forward onto the arms (RW01) hid the face from the front; from the side the head and back go down plainly. Slumping, leaning, bending down and getting up are also clearer from the side | Side-view recordings of RW01, a nap (D02) and bending down (D04), compared with the front-only takes |
| **Recognising you from two angles** | Turned away from one camera, you may face the other. Each camera's face check runs on its own | Your face enrolled with the Kreo as well: say "Ruby, remember my face" while the Kreo is in use (a further look, up to six are kept) |
| **One camera covering for the other** | A hand or a body that leaves one view may still be in the other | The split below, first |
| **More detail where it matters** | 1080p at 60 for watching only: a face or body far from the desk, and the surroundings | 1080p is never used for the cursor: the hand model shrinks every picture anyway, and a 16:9 picture changes how far the hand travels to cross the screen |
| **Finer movement measures** | At 60 a second the medical layer can see shaking up to 30 times a second, not 15 | Lab scenarios re-run at 60 |

Combining views into 3D was not planned here until 13 December 2026, when the owner asked for it for
gesture control (3D models held and turned with both hands) and said two or three more cameras and
his own hardware are likely. The first step is C8 below. The medical layer still keeps each camera
separate.

## Modes (job 3)

| Mode | Cursor and hands | Body, face, surroundings, Ruby's looks |
|---|---|---|
| `mac` (today's default) | Mac's camera, 640x480 at 30 | the same camera |
| `kreo` | Kreo, 640x480 at 60 | the same camera |
| `both` | one camera (the **control** camera), 640x480 | the other (the **watch** camera), at 1080p |

In `both`, gesture control goes to one camera and the other watches. The default is **control =
Mac's camera, watch = Kreo**. The owner moves gesture control to the camera that faces him ("give
the Kreo gesture control"), and the other takes over watching.

**How to switch:**

- **Starting:** `--camera mac|kreo|both`. GestureLayer remembers the last choice in
  `~/Library/Application Support/GestureLayer/camera.json`, so it starts the way it was left.
- **By voice:** "Ruby, use the webcam", "use the Mac camera", "use both cameras", "swap the
  cameras", "which camera are you using?". Ruby's phrases adapt to other wordings, as her other
  commands do.
- **Mid-session:** the camera is closed and the new one opened. The cursor treats the gap as a
  camera stall, so a held drag or scroll ends through its usual grace period and nothing stays
  pressed. Hand tracks start fresh on the new camera, because the same hand is somewhere else in a
  different picture.
- **A key in the preview window** (for example `v`) cycles mac → kreo → both.
- **Unplugged mid-session:** gesture control moves to the other camera and Ruby says so. With
  no other camera the session ends as it always has when the camera stops, and she says that
  too. It never switches quietly.

## Ruby's access (job 4)

- **She knows the cameras:** which are connected, which is in use for what, and at what rate. That
  goes into her status, so "which camera are you using?" and "is the webcam connected?" are
  answered from facts.
- **She warns:**
  - at wake-up when the chosen camera is missing (built in step 1);
  - when a camera is plugged in or unplugged (macOS announces both);
  - when she cannot recognise anyone through a camera whose face enrolment is missing ("I haven't
    learnt your face through the webcam yet: say remember my face").
- **She looks through either camera:**
  - "Ruby, look through the webcam: who's there?"
  - "what do you see from the Mac's camera?"
  - In `both`, "who do you see" checks both cameras.
- **Wake look:** through every connected camera at once, in one mode or both (owner, 8 December
  2026: the Kreo alone, to his side, saw no face and he was "not the owner"). Each camera checks
  faces in its own pictures; the answer is the first camera, the chosen one first, whose own check
  named someone. A face turned away from one is seen by the other.
- **Every connected camera opens for every vertical (owner, 8 December 2026):** gesture control
  stays on the chosen camera and the others watch, unless he says "use one camera", which is kept.
- **Face checks on every open camera, all the time (owner, 8 December 2026):** in gesture control,
  the medical layer and the lab, with or without Ruby. Each camera's check names only the body that
  camera sees; the HUD and Ruby's state show each camera's answer (`faces_seen`). Ruby says his
  face was never learnt only when no open camera has learnt it.
- **Identity across two cameras:**
  - Each camera's check needs its own two agreeing looks.
  - A name confirmed by one camera stands, even if the other sees no face.
  - That name also names the other camera's body while each camera's newest people count (the
    object detector, no older than `LINK_FRESH_S`) is exactly one (owner, 8 December 2026;
    `face_id.linked_person`). A second person in either view drops it.
  - The voice Ruby just heard names the one person in view the same way, for `VOICE_LINK_S`, and
    a face always wins (`face_id.heard_person`). Without Ruby there is no microphone, so no voice.
  - Two cameras naming two different people means two people, never a merge.
  - Uncertain stays uncertain.
- **Switching by voice** (job 3) is hers to do.

## Rules to add to AGENTS.md (the owner's decision, 6 December 2026)

Multi-camera was out of V2 scope. Proposed text:

Added to AGENTS.md on 6 December 2026 (see "Two cameras" there).

## Order of work

Each phase gets its own commit and tests.

1. **C1 Switching (job 3, single camera). Built 6 December 2026:**
   - `--camera` remembered between runs;
   - Ruby's switch commands and the window key;
   - a safe mid-session switch;
   - unplug and plug-in warnings.

   Tests: the switch releases a held drag; the choice is remembered; the unplug warning.
2. **C2 Ruby's access (job 4). Built 6 December 2026:**
   - camera facts in her status, running or not, and in what her model is told (camera names
     and a frame rate only);
   - "which camera", "is the webcam connected";
   - which cameras each enrolled face was learnt through
     (`~/Library/Application Support/GestureLayer/face_cameras.json`, names only; faces learnt
     before it began count as the Mac's camera). She says so at wake-up, at the start of a
     session and after a switch when the owner's face was never learnt through the camera in use.

   Tests: her answers come from the real camera list, never guessed.
   Moved to C3: looking through a named camera, which needs both cameras open at once.
3. **C3 Combined mode. Built 6 December 2026:**
   - `--both-cameras` (remembered), the `b` key, and Ruby: "use both cameras", "use one camera".
     The camera with gesture control keeps it; the other watches at 1920x1080 and 30 frames a
     second (`WATCH_MODE`). "Give the Kreo gesture control" makes the cameras trade jobs.
   - The watching camera (`watch_camera.py`) runs on its own thread with hand and face models of
     its own; the body and surroundings models read its frames. Its readings become a record of
     their own (its source, its timestamps, its hand tracks) with a pipeline that never sends
     input. The body, the face check, the surroundings and the medical layer read that record,
     once per watching frame; the cursor reads only the control camera. A pinch only the watching
     camera sees never clicks (tested).
   - The preview shows the two pictures side by side, each marked with its own camera's
     readings. Recording saves the watching camera's measurements in `watch/` beside the
     session's.
   - Unplugging the watching camera goes back to one camera; unplugging the control camera hands
     gesture control to the other, alone. A watching model that fails is said and stops
     watching; the cursor carries on.
   - Measured (15 s each, Kreo controlling at 60, the medical layer watching): the cursor
     processed 59.2 frames a second alone and 55.9 with the Mac's camera watching; the hand model
     took 5.3 ms (p95 8.6) alone and 6.8 ms (p95 12.0) with both. Not yet measured: heat over a
     long session.
   - Looking through a named camera (built 6 December 2026, at the owner's request): "who do you
     see through the webcam?", "what do you see from the Mac camera?". A camera that is open is
     looked at in its own pictures; a closed one is opened for one look, as at wake-up, and
     closed again; with nothing running Ruby does the same. "Who do you see?" in combined mode
     answers for each camera. Each look has its own tracker: two cameras naming two people are
     two people (tested). Live, through the closed Kreo: named in 2.0 s; the object look 1.9 s.
   - The owner, 6 December 2026: pinch and scroll are fine with both cameras on, and better on
     the Kreo.

   Measured: cursor frames and hand-model time with both running (a simulated second stream kept
   the cursor at 30 frames a second at about 0.9 of one core), and heat on the fanless Air over a
   long session.
4. **C6 The room through both cameras (owner, 6 December 2026). Built:** "If I take something in
   hand or show something to Ruby or ask something from the surroundings, Ruby should recognise it."
   - Held things (`held.py`, `things.py`): a square around each hand, cut from each camera's full
     picture (the watching camera's is 1920x1080), is fingerprinted by MediaPipe's image embedder
     and compared with the things he taught ("Ruby, this is my remote"), per camera and against
     his empty hand. The object detector's 80 kinds had missed his mouse and remote
     (docs/experiments/2026-12-05-closer-look-at-hands.md); the 1000-kind image classifier named
     his hair and collar and was removed (docs/experiments/2026-12-06-classifier-on-hands.md).
   - A detailed look (`vision.py`): asked "what am I holding?" for a thing not taught, Ruby says
     she is sending a close-up to OpenAI, blurs every face in it, and sends that one picture
     (the owner's exception, AGENTS.md; about 120 tokens).
   - Two angles: in combined mode each camera has its own object detector and close-ups.
   - Memory (`room.py`): each kind, last seen where and when, for 30 minutes, in memory only. Ruby's
     conversation model is told it in words (the owner's exception, AGENTS.md), so she can answer
     "is there a cup on my desk?" and "where's my phone?".
   - The surroundings card: one of his taught things in a hand shows by itself for 5 s, silently,
     with its close-up, the match, which camera and what else is in view; with one camera, a frame
     on it. A detailed look's answer shows the same way, marked "OpenAI". Nothing guessed pops up.
   - Runs in the medical verticals and in combined mode; in gesture control on one camera only for
     a question, so the cursor's camera carries no more than it must.
   - Unproven levels (THING_MATCH 0.8, THING_MARGIN 0.05): `held_check.py` teaches his empty hand
     and the things he names, then tests each and one untaught thing per camera, and reports right,
     wrong and none with the similarities that set them.
   - Measured: Kreo controlling at 60 with the Mac's camera watching at 1080p: 58.5 cursor frames a
     second in the lab; one camera in gesture control: 59.6.
5. **C7 Where each camera is (owner, 6 December 2026). Steps 1, 2 and 4 built:** in the side
   take (`side_rw01`, the Kreo on his right) "lean" fired for a forward fall and "drop" did not,
   because every pose rule was set from the front (docs/experiments/2026-12-06-side-view.md).
   - Step 1, placement (`views.py`): he tells Ruby where each camera is ("the Kreo is on my right",
     or `python -m gesture_control.views kreo right`); kept per camera in `camera_views.json`. The
     Mac's camera is not assumed to be in front: Ruby asks for every camera. Once a session, after
     10 s of watching, she checks his shoulders' turn in 3D (20 degrees or more is a side view)
     and asks when the camera is unplaced or disagrees with what he said. She never changes a
     place herself.
   - Step 2, each rule reads only its view: lean, collapse, chin up, arms raised, drop, posture
     and the silent signs read only a camera placed in front. Through any other, or an unplaced one, their
     measurements are unavailable (Q0, "missing"), never a reading. Recordings carry the place
     (`camera_place` rows) so the lab replays what the rules were given; V1 takes and takes from
     before the Kreo (`camera:0`) count as front.
   - Step 4, calibration: "Ruby, calibrate the cameras", 10 s sitting upright, keeps his own upright
     shoulder tilt, head offset and head rise for that camera, in the Keychain per person and per
     camera, deleted with his face. The rules read his posture moved by the difference between his
     upright and the front upright they were set at (`FRONT_UPRIGHT`, P01 of 5 December), so the
     thresholds keep their evidence.
   - Consequence until step 3 (side-view rules): in combined mode with the Kreo watching from the
     side, no pose rule runs unless the body is followed on both cameras (step 5), in which case
     the rules read the camera placed in front. Speech ("I need help") and the rest of the medical
     layer are unchanged; production has no promoted pose rule yet.
   - Step 5, body tracking on both cameras (owner, 6 December 2026: wanted, and optional). By
     default only the watching camera follows the body, as before. "Ruby, track my body on both
     cameras", or `--body-on-both` for one run, gives the camera with gesture control a pose model
     of its own (`body-control`); "track my body on one camera" turns it off. Each camera's body
     stays in its own record. The medical layer and the face check read one camera: the watching
     one, or, with the body followed on both, the one he said is in front of him when the watching
     one is not. A name or a sign seen through one camera is dropped when the other takes over.
     The two views are not merged into one decision; that waits for the side rules (step 3) and
     the lab (step 6).
   - Step 3, started: from the side the picture's shoulder-to-hip line (`back_tilt_deg`,
     `head_hip_widths`, and their rates) is measured and recorded, and the lab shows it. On the
     one side fall it swings from about 0 degrees upright to past 90 once he is down
     (docs/experiments/2026-12-06-side-view.md). No threshold is set from one take, so a side
     camera still raises no pose check-in. The thresholds wait for five side postures, RW01, D02
     and D04 from the side, and an hour of ordinary work.
   - Each camera decides for itself, as far as the rules that exist allow. With the body followed
     on both, each camera keeps its own signs. A second camera adds to his check-in only when its
     own face check has named the same person; another person, or no name, does not vote. What one
     camera reads as normal never clears what the other's rule sees. The side camera's pose rules
     vote once they have thresholds. Step 6, the lab, still gates anything reaching production.
6. **C5 Depth (owner, 6 December 2026: wanted later):** distance from the camera from body size
   the medical layer already measures (shoulder width in the person's body profile), and later
   from the two cameras together, once calibrated. Its own recorded experiment, read by nothing
   until it is shown to work.
7. **Both cameras in the lab and the medical layer (owner, 8 December 2026). Built:**
   - Where the cursor is still (lab, medical) both cameras follow the body by default, from the start
     or on switching there; combined mode keeps it on request, beside the cursor.
   - Each recording writes who its own camera's face check confirmed (`camera_person`), when it
     changes.
   - The lab runner replays a take's `watch/` recording with it, on their shared clock: the medical
     layer reads the camera the live app would (`app.body_camera`), and the other camera adds its
     flags only while both named the same person (`medical.combine`), as live. The report marks
     those takes "(2 cameras)". Takes from before this have no names, so their cameras never link.
8. **C4 Evidence:**
   - 60-frame cursor recordings to decide on `GESTURE_FRAMES`;
   - side-view recordings for the medical layer;
   - your face enrolled through the Kreo.
9. **C8 Hand depth from two cameras (owner, 13 December 2026). First take done, both cameras kept for the 3D workshop:**
   [results](../experiments/2026-12-13-hand-depth.md).
   `experiments/hand_depth.py PLACE`, about four minutes, with the Kreo on his right first. It
   compares the distance of a hand from the screen as found by the Mac's camera alone (two ways)
   and by both cameras, at distances none was calibrated at, and while sliding and tilting. It also
   counts how often each camera keeps two crossed hands. Nothing live reads it.
   - Tilting a hand in place: 1.4 cm of false movement with both, 9 to 10 with the Mac's alone.
   - The Mac's pictures arrive about 40 ms after the Kreo's: pair them with that allowed for.
   - Built on it: `gesture_control/workshop.py`, a first 3D model turned and moved by both hands. It
     finds the Kreo's place from ten seconds of a moving hand, with no tape (0.03 s to work out on the
     take's push, and 2 cm of false movement on its tilt). Tried live on 13 and 14 December (docs/workshop/PLAN.md).
   - Not settled: distance in true centimetres, and the Kreo at other places ("diagonal", "above").
   - Before a third camera: `cameras.other()` and combined mode assume exactly two.
