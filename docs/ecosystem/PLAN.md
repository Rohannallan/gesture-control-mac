# Ecosystem plan: one system, on the Mac and on Windows

Owner, 8 December 2026: stop thinking of gesture control, the medical layer, Ruby and the lab
as separate programs started from Terminal. Build one system that installs like an app, starts
on its own, and runs on Windows as well as the Mac. This plan turns the stack audit (same day)
into concrete work. Nothing here is built yet.

## What does not change

- The gesture logic: `gestures.py`, `pipeline.py`, `intent.py`, the thresholds in `config.py`,
  the One Euro smoothing, the pinch geometry. It is already platform-free Python.
- The medical rules, the lab, the scenarios, the evidence rule (nothing changes without
  recordings), the people rules, the safety rules.
- Recordings and replay. **Replay is the acceptance test for every phase below, on both
  systems: `replay --verify` must give 0 differences from the Mac's live runs.**
- Python and MediaPipe. Python, MediaPipe, OpenCV, ONNX Runtime, Kokoro, openWakeWord and
  Silero all run on Windows already.

## Where the system is tied to the Mac today (measured 8 December 2026)

| Mac-only piece | Modules | On Windows |
|---|---|---|
| Camera by name, AVFoundation (PyObjC) | capture.py | Media Foundation through OpenCV (`CAP_MSMF`), names from `cv2-enumerate-cameras` |
| Mouse, keys, scroll: Quartz events | output.py (also imported by app.py, edits.py, hotkey.py, mac_read.py) | `SendInput` through ctypes; no new package |
| Trackpad pinch-zoom and rotate events | output.py (TrackpadOutput) | Ctrl + wheel for zoom; rotate has no equivalent, said as unavailable |
| Dictation key (fn) | hotkey.py, output.py | Win + H |
| Secrets: `/usr/bin/security` (Keychain) | face_id, voice_id, body_profile, health_profile, openai_ruby and 8 more | `keyring` (Windows Credential Manager; on the Mac it still uses the Keychain) |
| Data folder `~/Library/Application Support/GestureLayer` | cameras, rooms, things, theme, mac_people, obsidian, whatsapp_chat, ruby_wake | `platformdirs` (`%APPDATA%\...` on Windows) |
| Speech to text: Whisper on MLX, own `.venv-ear` | whisper_serve.py, whisper_ear.py | `faster-whisper`, the same large-v3-turbo model (GPU with CUDA, else CPU) |
| AppleScript (`osascript`): WhatsApp, Mail, Messages, Calendar, Reminders, Terminal | sender, mac_read, mac_act, whatsapp_chat, ruby_wake, terminal_session, health_profile | Per skill (below). Terminal use is removed on both |
| Heat and load: `pmset`, `ps` | heat.py | `psutil` on both, plus macOS's thermal state on the Mac |
| Keeping awake: `caffeinate` | app.py | `SetThreadExecutionState` |
| Sounds: `afplay`, `afconvert`, `say` | theme.py, others | `sounddevice` + `soundfile` on both; Kokoro for every spoken word |
| File locks: `fcntl` | sender.py, ruby_wake.py | `filelock` on both |
| Starting: Terminal windows, `.command` files, a launcher bundle | terminal_session.py, ruby_wake.py | The supervisor (E3), started at login on both |

Apple's own apps (Messages, Reminders, Apple Calendar) have no Windows twin. On Windows those
skills say "not on this computer" until a Windows route is agreed (Outlook, WhatsApp Desktop).

## The shape of the system

One **supervisor** starts at login, shows one tray / menu-bar icon, and runs the rest as
separate processes. It owns settings, secrets and the logs; it restarts a process that stops,
and says so. No Terminal.

| Process | Does | Why separate |
|---|---|---|
| **Pointer** (one per controlling camera) | camera, hands, gestures, the output module | the cursor never waits for anything else; nothing else runs here |
| **Perception** | the watching camera, face mesh, body, objects, face and voice identity | heavy models; today they slow the cursor (59.2 to 55.9 fps, and 25-30 in one session) |
| **Care** (the medical layer) | observations, incidents, check-ins | must keep running if perception or Ruby fails |
| **Voice** | wake word, speech detection, Whisper, Kokoro | audio timing; Whisper already runs apart today |
| **Assistant** (Ruby) | conversation, reading the computer, actions | the network and slow reads stay out of everything above |
| **Delivery** | alerts and messages | already its own agent in sender.py |

Frames go between processes through shared memory (`multiprocessing.shared_memory`, on both
systems), newest frame wins. Messages go through fixed, named queues between named processes:
a few typed connections, not a general event bus (AGENTS.md). Each process sends a heartbeat
every second; one silent for 5 s is restarted, and the supervisor calls the output module's
reset first, so no button is left held. Every measurement keeps its source and timestamps, as now.

The `platform/` folder holds `mac.py` and `windows.py`, picked once by `sys.platform`, each
with the same short list of functions: list and open cameras by name, post input, read and
write secrets, the data folder, keep awake, heat, notify. Nothing outside `platform/` imports
Quartz, PyObjC, AppleScript or Win32. Two files, not a plugin system.

The window (E4) is **PySide6** (Qt): one toolkit for the tray, the camera preview, settings,
the health profile form, the lab and diagnostics, the same on both systems. No browser, no
local web server, no Electron.

## Phases

Each phase ends with tests, replay verified, and its measured numbers in this file.

### E0. Baseline (measure before changing)
- Cursor: processed fps, frame-to-input time (median and p95), with one camera, both
  cameras, and both cameras with body tracking and objects.
- Ruby: one turn, end of speech to first spoken word, per stage (speech detect, Whisper,
  OpenAI, Kokoro).
- Idle CPU and memory of everything running; temperature over 30 minutes on the Air.
- What happens today when each part is killed: does anyone find out?

### E1. Tooling
- `pyproject.toml` with `uv` and a lock file; the `.venv-ear` folded in as an optional group.
- `ruff` and a pre-commit check.
- GitHub Actions running the unit tests and the replay fixtures on macOS and Windows. The
  Windows run fails at first: each failure is a Mac dependency still outside `platform/`.

### E2. Platform layer (Mac behaviour unchanged)
- Move every Mac call listed above into `platform/mac.py`.
- Paths through `platformdirs`, keeping the current Mac folder so nothing is lost.
- Secrets through `keyring`, with the existing Keychain items read under their current names
  (a one-time check that every faceprint, voiceprint and profile still loads).
- Acceptance: all tests pass, replay 0 differences, the Mac app behaves exactly as before.

### E3. Supervisor and processes
- The supervisor and the six processes; shared-memory frames; heartbeats and restarts.
- Start at login: a launchd agent on the Mac, a logon task on Windows (it runs in his
  session, which the camera and input need; not a Windows service).
- Keep awake while Care is watching. Rotating log files per process, kept locally.
- Remove terminal_session.py and the `.command` launchers.
- Acceptance: cursor at 58+ fps from the Kreo at 60 with both cameras, body and objects on;
  killing any process is noticed and recovered within 5 s, with no button left held (test it
  while dragging, AGENTS.md).

### E4. The app window
- Tray menu: pointer on/off, which camera, both cameras, Care on/off, Ruby listening, lab mode,
  open window, quit (quit runs the one safe cleanup).
- Window: preview, settings, people and enrolment, health profile, contacts, lab runs and
  reports, diagnostics (heartbeats, fps, temperature, last errors).
- The k and b keys and every Ruby command keep working.

### E5. Reliability
- **Load and heat ladder:** as heat or load rises, in this order, objects pause, body reads
  fewer frames, the watching camera drops to 15 fps, face identity checks less often. The
  pointer is never lowered. Ruby says when a step is taken.
- **Alerts that do not depend on one app on screen:** keep WhatsApp, add a route by API
  (decision 3), and a weekly test alert to the owner only.
- **Dead man's switch:** the computer checks in with the owner's phone; if check-ins stop, the
  phone tells him (decision 4). Covers a crashed, asleep or unplugged computer.
- **Encrypted backup and restore** of people, faceprints, voiceprints, profiles, contacts,
  taught things and settings, to a folder or drive he picks.
- Settings in one versioned file, with a migration when its shape changes.

### E6. Responsiveness
- Ruby streams her reply: Kokoro speaks the first sentence while the rest arrives.
- ONNX Runtime on the AI hardware: Core ML on the Mac, DirectML on Windows, for Kokoro,
  SFace, YuNet and WeSpeaker. Kept only where it measures faster.
- MediaPipe: compare pose `full` against `heavy`, and the GPU option where it is offered.
- Kept only if the numbers beat E0.

### E7. Windows
- `platform/windows.py`: cameras by name (MSMF), `SendInput`, per-monitor DPI awareness (without
  it the cursor lands in the wrong place on scaled screens), Win + H, `keyring`,
  `faster-whisper`, `SetThreadExecutionState`, the logon task.
- **ACTIVE_REGION and every threshold stay as they are**: the cursor was tuned on 640x480 4:3,
  and Windows cameras are opened at 640x480 too.
- Acceptance: replay 0 differences on Windows; live pinch, scroll, drag and double-click on a
  Windows PC, recorded; the lab runner gives the same results as on the Mac.

### E8. Installing
- Mac: a signed `.app` (PyInstaller), so camera, microphone and accessibility permissions belong
  to the app, not Terminal. Windows: an installer (PyInstaller + Inno Setup).
- First run: permissions, cameras, enrol his face and voice, contacts, health profile, a test
  alert to himself.
- Models download once at install, from their official sources, and are checked by hash.

## Rule changes this needs (AGENTS.md, owner's agreement)

1. "Python + MediaPipe + Quartz" becomes "Python + MediaPipe; Quartz on the Mac and SendInput on
   Windows, only inside the output module".
2. "No Quartz event posting outside the output module" becomes "no system input outside the
   output module"; the supervisor's reset calls that module.
3. Windows support becomes a goal (it was outside V1 and V2).
4. The local-only rule gains whatever alert route and phone check-in he agrees in decisions 3
   and 4, and nothing else.

## Decisions for the owner

1. The name of the whole system (GestureLayer today; Ruby is the assistant inside it).
2. PySide6 for the window (recommended), or something else.
3. The alert route that does not need an app on screen: an SMS gateway, a push service, or a
   messaging bot.
4. What receives the dead man's switch on his phone.
5. The Windows PC to test on, and whether it has an NVIDIA graphics card (Whisper's speed there).
6. Updates: install each new version by hand, or check GitHub releases.

## Order

E0, E1 and E2 first: they change nothing he sees and make everything after them safe. Then E3,
the biggest gain in reliability and smoothness, then E4, the end of Terminal, then E5 and E6.
E7 can start once E2 is done; E8 comes last.
