# Future work: hardware and parked features

Started 5 December 2026, so nothing planned gets lost. Nothing here is built unless it says so.
Prices were checked on 5 December 2026 from search results and seller pages; they move often,
so check the live page before buying. Each item says what starts it.

| # | Item | Status | Starts when |
|---|---|---|---|
| 1 | [External webcam](#1-external-webcam) | Kreo Owl connected 6 Dec; capture through AVFoundation, by name | 60-frame recordings |
| 2 | [Two cameras at once](#2-two-cameras-at-once) | Planned | After 1, with an owner decision |
| 3 | [Canon 200D as a camera](#3-canon-200d-as-a-camera) | Parked | The owner buys the parts |
| 4 | [Ruby's mirror display](#4-rubys-mirror-display) | Scope drafted | The owner's decisions in its scope |
| 5 | [Theme song: parked parts](#5-theme-song-parked-parts) | Parked | The owner asks |

---

## 1. External webcam

**Choice:** a 1080p webcam, connected with a USB-A to USB-C adapter. It is better for the cursor than
the Canon (less delay, one cable, runs all day).

| Option | Notes | Price (approx.) | Links |
|---|---|---|---|
| Kreo Owl Full HD | 1080p at up to 60 fps (advertised), autofocus, 78° view, two mics. Less proven on Macs: one user had autofocus hunting. Buy with easy returns. | Check kreo-tech.com (sometimes cheaper than marketplaces) | [Kreo Owl Full HD](https://kreo-tech.com/products/owl-white-full-hd-streaming-webcam), [Kreo Owl](https://kreo-tech.com/products/kreo-owl-ultra-hd-streaming-webcam), [Fakespot pros and cons](https://fakespot.com/product/kreo-owl-full-hd-1080p-60-fps-webcam-with-auto-focus-and-built-in-dual-digital-mic-plug-and-play-setup-for-video-call-streaming-youtube-and-more-built-in-privacy-shutter-with-360-rotation), [webcamtests review](https://webcamtests.com/reviews/146962) |
| Logitech Brio 100 | 1080p at 30 fps, fixed focus, about 70° view, USB-A. Reliable, no 60 fps. | ₹2,800–3,000 (Logitech lists ₹3,899) | [Logitech India](https://www.logitech.com/en-in/shop/p/brio-100-webcam.960-001587), [Flipkart](https://www.flipkart.com/logitech-brio-100-webcam/p/itmb434488334678), [MD Computers](https://mdcomputers.in/logitech-brio-100-960-001587.html), [Smartprix](https://www.smartprix.com/computer_webcams/logitech-brand) |
| USB-A to USB-C adapter | Must carry data ("OTG"), not only charge. | ₹300–500 | Amazon.in |

**Checked before buying (5 December 2026, no webcam yet):**

- The Mac (MacBook Air, M5, macOS 26.6) has two USB-C ports at 40 Gb/s, both free. No driver is
  needed: webcams use the standard USB video class. Camera permission belongs to Terminal, not to
  each camera, so nothing new to grant.
- The built-in camera gives at most 30 fps at any size (640×480 up to 1920×1080). Only an external
  camera can give 60.
- The hand model takes 5–8 ms a frame at any resolution, so 60 fps (16.7 ms a frame) is affordable.
- A simulated second camera (a 1080p stream running the heavy pose model and the face model on its
  own thread) left the cursor at 30 frames a second. The total was about 0.9 of one core, with no
  heat warnings.

**Arrived 6 December 2026: a Kreo Owl Camera (Sonix chip, USB 2.0 through the adapter).** Through
AVFoundation it gives 59.8 frames a second at 640x480, 1280x720 and 1920x1080. OpenCV numbered it
camera 0 and the Mac's camera 1 once it was plugged in, so the cursor and Ruby's wake look would
silently have used it. Done: GestureLayer reads cameras through AVFoundation, by name (`--camera
mac|kreo`); a missing camera stops the program and Ruby says it aloud. A full run on the Kreo
processed 59.5 frames a second with nothing skipped (hand model 5.3 ms).

**To do when it arrives, in this order:**

1. **Done (6 December 2026): choose cameras by name, not number.** The code opens `CAMERA_INDEX = 0` (`capture.py`), both for
   the cursor and for Ruby's wake look (`face_id.look`). The Mac already lists 0 = MacBook Air Camera
   and 1 = MacBook Air Desk View Camera, so a webcam can reorder them. Read the names from
   AVFoundation (pyobjc is installed). If the named camera is missing, say so; never fall back to
   another camera without saying so.
2. **A five-minute check script:** does OpenCV really get 60 fps (it may need the MJPG format), does
   the autofocus stay steady with a hand moving, what is the field of view, does the Mac camera stay
   number 0.
3. **60 fps for the cursor only with recorded evidence.** `GESTURE_FRAMES = 2` counts frames, so at
   60 fps a pinch would confirm in 33 ms instead of 67 ms. Record the usual gestures at 30 and 60 fps,
   replay both, and change thresholds only if the recordings say so (AGENTS.md). Other settings that
   assume 30 fps need checking too (comments in `config.py`). Keep the cursor at 640×480: the hand
   model shrinks every frame anyway.
4. Re-enrol faces with the webcam if it is used for face ID (medical plan, phase C).

## 2. Two cameras at once

The owner's idea: use the webcam and the Mac camera at the same time, from different positions.

- **Each camera has its own job; their pictures are never combined.** Mac camera in front for the
  cursor, unchanged. Webcam to the side or high in a corner for the body, posture and the medical
  layer, where a wide view matters more than 60 fps. If 60 fps for the cursor is wanted later, swap
  them.
- **Why:** the forward fall onto folded arms (RW01) hid the face from the front camera. A side view
  sees head and back go down. Slumping, leaning, bending down and getting up are also clearer from
  the side.
- **One camera fills gaps for the other.** When the front camera loses the face or body, the side
  camera may still see it. Build this on top of the split.
- **Not now:** combining both views into 3D (calibration, synchronised frames). V2 ruled out
  multi-camera fusion.
- **Rules:**
  - Each camera's evidence keeps its own source and timestamps.
  - Only a confirmed face links the two views to one person; evidence is never merged across people.
  - Faces are enrolled per camera.
- **Owner decision needed:** multi-camera is out of V2 scope, and phase C of `docs/medical/PLAN.md`
  covers one external camera. Write the decision into `AGENTS.md` and the plan before building.
- **First experiment:** re-record RW01, a nap (D02) and bending down (D04) from the side, and
  compare with the front-only takes.

## 3. Canon 200D as a camera

Parked in favour of the webcam. It is better for low light, distance and zoom (18–55 mm): a room
view, or recognising a face across the room. It adds more delay than a webcam because its HDMI
signal goes through a capture card, so it is not for the cursor.

**What to buy:**

| Item | Why | Price (approx.) | Links |
|---|---|---|---|
| USB 3.0 HDMI capture card, 1080p60, MS2130 chip (check the listing names it) | Turns HDMI into a webcam the Mac sees, with no drivers. Avoid USB 2.0 MS2109 cards: they compress and add delay. | ₹1,900–2,500 | [Price guide (India)](https://getpc.co.in/parts/capture-cards/generic-hdmi-capture-1080p), [Flipkart microware](https://www.flipkart.com/microware-4k-hdmi-usb-3-0-game-capture-card-adapter/p/itm82bbb99fc23df), [Flipkart Xonten](https://flipkart.com/xonten-usb-3-0-1080p-60fps-1-year-warranty-game-capture-card-audio-video-card-heat-cooling-vents-blue-indication-light-hdmi-live-streaming-dslr-recording-gaming-media-device/p/itm3cdf2b2a442c8), [MS2130 card](https://www.newegg.com/p/1DJ-01BF-00J84) |
| Mini-HDMI to HDMI cable, 1–2 m | The 200D has a mini-HDMI port (Type C). | ₹200–400 | Amazon.in |
| Dummy battery DR-E18 + AC adapter (ACK-E18 kit; replaces the LP-E17) | The battery lasts only an hour or two live. The adapter must take 230 V and have an Indian plug. | Third-party ₹1,200–2,000; Canon-branded about ₹3,800 | [Tanotis kit](https://tanotis.com/products/digitalfoto-solution-limited-canon-lp-e17-dr-e18-dummy-battery-with-ac-e6-power-adapter-us-standard), [Canon India (DR-E18, AC-E6N)](https://shop.in.canon/eos-200d-ii-ef-s-18-55mm-f-4-5-6-is-stm.html), [Kimaru ACK-E18](https://www.bestbuy.ca/en-ca/product/kimaru-ack-e18-dr-e18-dc-coupler-lp-e17-dummy-battery-ac-power-adapter-kit-for-canon-eos-rebel-sl2-sl3-t6i-t7i-t8i-r8/19613911) |
| Tripod or desk clamp with a ball head | Placement and angle | ₹500–1,500 | Amazon.in |
| USB-C adapter, if the card has a USB-A plug | The Mac has USB-C only | ₹300–500 | Amazon.in |

Total about ₹2,800–4,500 with a third-party power kit.

**Camera settings:**

- Auto power-off: off.
- Movie mode, continuous face autofocus (Dual Pixel AF).
- Press INFO until the overlays are hidden.
- Whether the 200D's HDMI output is fully clean is **not confirmed**. Check it on a TV first.

**Free test first:** Canon's EOS Webcam Utility may use the 200D over a plain USB cable, with no
capture card. Its 200D support and the free version's resolution are not confirmed.
[EOS Webcam Utility](https://cla.canon.com/cla/en/eos_webcam_utility),
[clean-HDMI instructions](https://www.cla.canon.com/en_US/app/pdf/misc-pages/Livestream/EOS-Webcam-Utility_Clean-HDMI-Instructions.pdf),
[Canon community: clean HDMI](https://community.usa.canon.com/t5/EOS-Rebel/Help-me-please-How-to-get-a-clean-HDMI-output-from-Canon-EOS/m-p/337621/highlight/true).

**When connected:**

1. Measure its delay against the built-in camera.
2. Choose it by name (see 1).
3. Use it for the body, the room or face ID at a distance, not for the cursor.

## 4. Ruby's mirror display

Full scope, parts, prices, links and the plan: **[docs/mirror/SCOPE.md](mirror/SCOPE.md)**.

**In short:**

- **What it is:** the owner's mirror is an ordinary one, so a screen behind it cannot be seen. Instead, a
  separate panel of about 10 inches: two-way mirror film or acrylic, with a screen behind it.
- **What runs it:** a Raspberry Pi Zero 2 W, with a microphone board, a speaker and a motion sensor.
  It is a thin satellite of Ruby, which stays on the Mac.
- **Connection and power:** home Wi-Fi only, with no cable to the Mac. It still needs a power socket.
  No camera at the mirror.
- **Cost:** about ₹5,500–8,000, plus a screen (₹0 if one is reused; about ₹6,400 new).
- **Where to buy:** the Pi and microphone board from Robu.in, Robocraze, ThinkRobotics or Evelta (Amazon.in
  marks Pis up a lot). Film, SD card, cables, motion sensor and speaker on Amazon.in. Acrylic or
  glass cut at a local shop.
- **Cheapest test (about ₹1,000):** an old Android phone or tablet behind mirror film in a frame.

**Owner decisions before buying** (section 6 of the scope):

- where the mirror is (bathroom safety);
- a screen to reuse;
- the Wi-Fi exception in AGENTS.md;
- keeping the Mac awake in the morning (`pmset`);
- weather and calendar (each a further exception);
- the budget cap.

## 5. Theme song: parked parts

The theme song is built (`gesture_control/theme.py`). Waiting on the owner:

- **Quiet hours (23:00–07:00):** removed on 5 December 2026 at the owner's request, until the owner
  asks for them back. The code is in commit 819688b.
- **YouTube Music:** to test later. The owner has Premium and the web app. It would need another
  network exception in AGENTS.md.
- **Genre folders** (`Theme songs/<genre>`): offered as the offline alternative; not chosen.
- **Posture hype:** Ruby plays the theme when the owner seems tired or unfocused. This is from posture,
  explicitly not the medical layer. It waits until the medical layer is complete. It must use observable
  signals with rules tuned on the owner's recordings, never a "tired" label, and needs a scope
  note in AGENTS.md.
