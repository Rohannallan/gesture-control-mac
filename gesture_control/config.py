"""Every empirical value in one place.

These are the values that passed V0 feasibility testing on the development Mac. They are
starting points for one hand, one camera and one room, not universal constants. Change one
only with a measured reason: record landmarks, replay them, then test live.
"""

# --- Camera -----------------------------------------------------------------------------
# The cameras GestureLayer knows, by the word that chooses one (--camera): the start of the
# name macOS gives it (None: the Mac's own camera, whatever its name), what Ruby calls it, and
# (width, height, frames a second). Cameras are chosen by name, never by number: OpenCV
# numbered the Kreo 0 once it was plugged in (6 December 2026). Both run at 640x480, the 4:3
# size ACTIVE_REGION and every recording were tuned at; 16:9 would change how far the hand
# travels to cross the screen. The Kreo gives 60 a second there (59.8 measured; 1080p too).
CAMERAS = {
    "mac": (None, "the Mac's camera", (640, 480, 30)),
    "kreo": ("Kreo Owl", "the Kreo webcam", (640, 480, 60)),
}
DEFAULT_CAMERA = "mac"
# Opening waits for the first picture, as OpenCV did, so the loop does not count the wait as
# stalls: the Mac's camera took 0.9 s to send one, the Kreo 0.2 s. None by then: an error.
CAMERA_FIRST_FRAME_S = 5.0
# How often a session asks macOS which cameras are connected, to say when one is plugged in or
# unplugged: 3 ms each time, on its own thread.
CAMERA_POLL_S = 2.0
# Combined mode (docs/cameras/PLAN.md, C3): the camera without gesture control watches, at
# 1920x1080 for the face check and the surroundings, which gain from detail at a distance. 30
# frames a second, the rate the medical layer was tuned and its lab scenarios recorded at, and
# half the work of 60 beside the cursor. Hands, head and body are found in a copy shrunk to
# WATCH_MODEL_SIZE: their models shrink every picture to a few hundred pixels anyway, and the
# shrinking costs less on the full frame than converting it for each model.
WATCH_MODE = (1920, 1080, 30)
# "What do you see through the webcam?" with that camera closed: it is opened, read for this long
# so its exposure settles (the Mac's camera sends its first picture 0.9 s after opening, the Kreo
# 0.2 s), and the last picture is looked at.
LOOK_SETTLE_S = 1.5
WATCH_MODEL_SIZE = (960, 540)
# The camera delivers a frame every 33 ms. If none arrives for CAMERA_STALL_S the wait is
# treated as a frame with no hand, and again every CAMERA_STALL_S after that, so a held drag
# or scroll ends through its normal grace period and does not stay stuck. Long enough that a
# camera slowed to 5 FPS by poor light is not mistaken for a stalled one. After
# CAMERA_GIVE_UP_S without a frame the program stops.
CAMERA_STALL_S = 0.2
CAMERA_GIVE_UP_S = 1.0

# --- Hand model -------------------------------------------------------------------------
MAX_HANDS = 2  # 1 gives exactly the V1 hand model, for comparing speed
MIN_DETECTION_CONFIDENCE = 0.5
MIN_TRACKING_CONFIDENCE = 0.5

# --- Hand identity ----------------------------------------------------------------------
# A hand seen within TRACK_FRESH_S is still being followed, and stays with its track by
# position alone. Three frames at 30 FPS: long enough to ride out one or two skipped frames.
TRACK_FRESH_S = 0.1
# The fastest a palm can plausibly move, in frame heights per second. Across the sixteen V1
# recordings (30,000 consecutive frames) the fastest was 4.1 and 99.9% were under 2.6.
MAX_HAND_SPEED = 8.0
# How sure the hand model must be of left or right before that is used to tell tracks apart.
# A starting value: no two-hand recording exists yet to tune it on.
HANDEDNESS_CONFIDENT = 0.8

# --- Screen mapping ---------------------------------------------------------------------
# Part of the (mirrored) camera image that maps to the full primary display.
# Normalized (left, top, right, bottom). Smaller region = less arm travel,
# but more amplified jitter.
# It stops well short of the bottom and right of the image because the rest of the hand
# hangs below the index fingertip (by 0.28 of the image height, median) and reaches to its
# right (0.15 of the width, median; 0.18 for a tenth of frames). With the region reaching
# 0.925 at the bottom, the hand was partly out of view whenever the pointer was near the
# bottom of the screen, and the hand model lost it about 23 times a minute there; at 0.72,
# about once a minute. With it reaching 0.87 on the right, the far side of the hand was past
# the edge of the image at the right of the screen, and the hand model flipped between two
# readings of the index finger: the fingertip jumped over 30 px in a third of frames there,
# against 3 frames in 5,000 with the hand in view (docs/experiments/screen_reach.md). At
# 0.80 the far side of the hand is at 0.95-0.98.
ACTIVE_REGION = (0.075, 0.075, 0.80, 0.72)

# --- Pointer anchor ---------------------------------------------------------------------
# The cursor follows the index fingertip (8) while the hand is open. Pinching
# curls that fingertip ~100 px across the screen, so the cursor is really
# "index knuckle (5) + fingertip offset": the offset trails the fingertip by
# POINTER_FINGER_LAG and stops updating once either pinch ratio drops below
# POINTER_FREEZE, which leaves the knuckle (barely moved by a pinch) in charge.
POINTER_LANDMARK = 8
POINTER_BASE = 5
POINTER_FINGER_LAG = 0.15  # seconds
POINTER_FREEZE = 0.40

# --- Cursor smoothing -------------------------------------------------------------------
# One Euro filter, applied in normalized screen space (0..1).
# MIN_CUTOFF lower -> steadier when still but laggier. BETA higher -> less lag
# when moving fast. BETA = 0 makes it a plain EMA.
# Speed is measured in screen-widths per second, so these depend on the
# ACTIVE_REGION size: a bigger region means smaller speeds and less jitter.
SMOOTH_MIN_CUTOFF = 2.5  # Hz
SMOOTH_BETA = 20.0
SMOOTH_D_CUTOFF = 1.0  # Hz, smoothing of the speed estimate itself
# Unified V3 only. Dampen a fast reversal, preserving straight travel and fine adjustments.
POINTER_REVERSAL_STEP = 0.006  # fraction of the active region
POINTER_REVERSAL_COSINE = -0.4
POINTER_REVERSAL_BLEND = 0.55  # weight of the previous sample during a reversal

# --- Pinch recognition ------------------------------------------------------------------
# Pinch = thumb-tip to fingertip distance / hand size (wrist to middle knuckle),
# measured in the flat image. Thresholds below come from recorded samples:
# the MIDDLE finger is what tells the two gestures apart. In a click pinch it
# stays well clear of the thumb (0.65+); in a scroll pinch it sits at 0.13-0.30,
# while the index tip lands anywhere from 0.1 to 0.7.
PINCH_ENTER = 0.22  # index: below this -> click pinch...
MIDDLE_CLEAR = 0.55  # ...but only while the middle finger is at least this far away
# Kept just above the highest value seen during a held pinch (0.23), so a
# small opening between the two halves of a double pinch counts as a release.
PINCH_EXIT = 0.27  # index: above this -> released (hysteresis)
SCROLL_ENTER = 0.30  # middle: below this -> scroll pinch, whatever the index does
SCROLL_EXIT = 0.45  # middle: above this -> scroll released...
# ...but only after it has stayed that way this long. A moving hand blurs, so
# the pinch can read as open, or the hand vanish, for a few frames mid-scroll.
SCROLL_GRACE_S = 0.25
# Fingers this far apart are plainly open, so the scroll ends without waiting out the grace
# period. Above the highest reading the grace period ever had to bridge in the recorded
# samples (0.62), so a held scroll is not cut short.
SCROLL_OPEN = 0.75
GESTURE_FRAMES = 2  # consecutive frames a pinch must hold before it counts
# After a scroll that ended with the index reading at or below PINCH_EXIT, a click pinch cannot
# start until the index reading has been above PINCH_EXIT: a finger that rested on the thumb
# during the scroll is not a new click. No value of its own (docs/experiments/scroll_exit.md).

# A hand coming into view is half visible and moving fast, and for its first frames it can
# read as pinched: recorded entries show both ratios at 0.15-0.30, which started scrolls
# nobody made (one sent 586 px in 0.2 s). So after the hand has been away for HAND_GONE_S it
# cannot start a gesture until it has been in view for HAND_SETTLE_S. In the recordings the
# false starts came 0.02-0.40 s after an absence of 1.0 s or more; real gestures started
# 0.59 s or more after one, and tracking flickers mid-gesture lasted 0.40 s or less.
HAND_GONE_S = 0.5
HAND_SETTLE_S = 0.5

# A drag is a click pinch with the button held, and a fast-moving hand blurs: recorded drags
# show the index reading jump to 0.34-0.41 for up to three frames mid-drag, or the hand
# vanish. So while the button is held the pinch gets the same tolerance as a scroll: it ends
# after DRAG_GRACE_S of reading open or missing, or at once when the fingers are plainly
# apart (above PINCH_OPEN for GESTURE_FRAMES frames; recorded drag releases pass 0.50 quickly).
DRAG_GRACE_S = 0.25
PINCH_OPEN = 0.50
# That tolerance must not slow down a click or swallow the second half of a double pinch, so
# it only starts once the held pinch has become a drag: held this long, or moved this far
# (as a fraction of the screen). Recorded click and double-click pinches last 0.06-0.33 s and
# move under 10 px; recorded drags last over 3 s.
DRAG_START_S = 0.35
DRAG_START_DISTANCE = 0.03

# --- Click ------------------------------------------------------------------------------
# Pinching drags the index tip toward the thumb, so the cursor slips just
# before the click. Click where the cursor was this long ago instead.
CLICK_LOOKBACK_S = 0.12
CURSOR_HISTORY_S = 0.5  # how much cursor history is kept; must exceed CLICK_LOOKBACK_S

# Two thumb+index pinches this close in time and place = one double-click.
# In a recording of real double pinches the second pinch starts 0.19-0.40 s after the first,
# and the next-closest pinches are 0.60 s apart. A longer window pairs a double pinch's first
# half with whatever single pinch came before it.
DOUBLE_PINCH_S = 0.5  # max seconds between the two pinch starts
DOUBLE_PINCH_RADIUS = 0.12  # max distance apart, as a fraction of the screen

# --- Scroll -----------------------------------------------------------------------------
# Scroll = hold a thumb+middle-finger pinch and move the hand up/down. The page
# follows the hand. Pixels scrolled per full screen-height of hand travel;
# make it negative to reverse the direction. It was 3000 when the active region was 0.85 of
# the image high; 2280 keeps the same scroll per centimetre of hand travel now it is 0.645.
SCROLL_GAIN = 2280

# --- Recorder ---------------------------------------------------------------------------
# Recording must never slow the cursor, so records wait in a queue for a background writer.
# The queue holds about eight seconds of frames; past that, records are dropped and counted.
RECORDER_QUEUE_SIZE = 256
# The compressed file is flushed this often, so a run that is killed loses about a second.
RECORDER_FLUSH_EVERY = 30

# --- Head -------------------------------------------------------------------------------
# The face model is given a frame at most this often. The head moves slowly, and the hand
# model has first call on the processor. 0 means every frame.
HEAD_INTERVAL_S = 0.06
# A hand belongs to the body when its wrist is within this many of the body's shoulder-widths
# of one of the body's wrists in the picture (medical B2). From the owner's takes rw01, rw01-2 and
# rw01-3 (4754 hand frames, lite model at 8 a second, so the body lagged): the nearest body wrist
# was a median 0.09 widths away, 99% within 0.56; the other wrist a median 1.43. The nearer wrist
# names the side.
HAND_BODY_WIDTHS = 0.6
# A body point the pose model is sure of: drawn green in the detailed view, and the only kind a
# body profile learns from (both shoulders and both ears, medical B6).
SURE_VISIBILITY = 0.8
# A person's body profile (medical B6): the newest PROFILE_READINGS readings of a session
# (about a minute at 15 a second) are folded into the saved profile every PROFILE_SAVE_S and
# at quit. The saved count stops at PROFILE_MAX_COUNT, so the profile keeps following the person.
PROFILE_READINGS = 900
PROFILE_SAVE_S = 300.0
PROFILE_MAX_COUNT = 20000
# Named postures (medical B3), set from the owner's posture takes P01 to P11 on 5 December 2026
# (MacBook camera, at the desk) and checked on P12, the sequence they were not set from. Picture
# measurements, in shoulder-widths where they can be; the two in frame units depend on where
# the camera sits (phase C). A posture is named once it has held POSTURE_HOLD_S.
POSTURE_HOLD_S = 1.0
# The object detector (medical F3): people and things in view, on its own thread, about twice a
# second (20 ms a frame on the owner's Mac). A detection scoring below OBJECT_MIN_SCORE is not
# recorded: MediaPipe's own example level, not yet checked on recordings.
OBJECTS_INTERVAL_S = 0.5
# A body seen through one camera is named from the other camera's face check only while each
# camera's newest people count, no older than LINK_FRESH_S, is exactly one (owner, 8 December 2026).
# Three detector readings, so one missed reading does not drop the link.
LINK_FRESH_S = 3 * OBJECTS_INTERVAL_S
OBJECT_MIN_SCORE = 0.3
# Ruby says a thing plainly at OBJECT_SURE_SCORE or more, and "it might be" below it. Set from the
# owner's held-things check (5 December 2026): every wrong sighting scored 0.54 or less, his phone
# 0.85 (docs/experiments/2026-12-05-closer-look-at-hands.md).
OBJECT_SURE_SCORE = 0.7
# "What am I holding" waits at most this long for a look taken after the question.
OBJECT_ASK_WAIT_S = 2.5
# Held things (owner, 6 December 2026: "if I take something in hand or show something to Ruby").
# A square around each hand, HELD_ZOOM times the hand's size and at least HELD_MIN_PX, is cut from
# the camera's full picture (1920x1080 on the watching camera), at most every HELD_INTERVAL_S per
# camera, and fingerprinted by the image embedder (2 ms) to compare with the things he taught
# (things.py): THING_LOOKS looks each. A close-up is a taught thing at THING_MATCH similarity and
# THING_MARGIN above his empty hand through the same camera. First guesses: two empty-hand
# close-ups through one camera were already 0.69 to 0.77 alike (6 December 2026); to be set from
# gesture_control/held_check.py.
HELD_ZOOM = 2.0
HELD_MIN_PX = 160
HELD_INTERVAL_S = 0.5
THING_LOOKS = 8
THING_MATCH = 0.8
THING_MARGIN = 0.05
# A detailed look (vision.py): one close-up, faces blurred, at most VISION_PX a side, to OpenAI,
# only when asked and only for a thing not taught. Measured 6 December 2026: 120 tokens a look.
VISION_PX = 512
VISION_WAIT_S = 20.0
# The surroundings card shows a newly recognised held thing for THING_CARD_S; Ruby remembers what
# the cameras saw for ROOM_MEMORY_S, for "where is my phone?".
THING_CARD_S = 5.0
ROOM_MEMORY_S = 1800.0
# Breathing movement (medical F4). UNPROVEN: built on the owner's request and held back. Its
# levels are first guesses, to be set from the proof takes (B01 to B05 in RECORD_COMMANDS.md);
# until BREATHING_PROVEN is True it is shown in the lab marked unproven and nothing else reads it.
# The shoulders' height, in shoulder-widths, over the last BREATHING_WINDOW_S; a rate only when
# they moved less than BREATHING_STILL_WIDTHS (standard deviation, the slow drift taken out) and
# the strongest rhythm between 6 and 42 a minute stands BREATHING_MIN_STRENGTH times above the
# band's middle.
BREATHING_PROVEN = False
BREATHING_WINDOW_S = 30.0
BREATHING_STILL_WIDTHS = 0.05
BREATHING_MIN_STRENGTH = 4.0
# Activity (medical F5). UNPROVEN, held back like breathing: shown in the lab marked unproven,
# read by nothing else, until ACTIVITY_PROVEN. A second counts as moving when the middle of the
# shoulders got further than ACTIVITY_MOVING_WIDTHS_S rulers a second across it (activity.py): still
# takes read at most 0.09 from the front and 0.3 from the side (RW05, RW07), movement 0.2 to 1.0
# (docs/experiments/two_camera_takes.md). A second needs ACTIVITY_MIN_READINGS body readings, about
# half the 15 a second the body is read at, else it is unseen; a share needs ACTIVITY_SEEN_SHARE of
# its span seen. First values, to be set from the proof takes (A01 to A03).
ACTIVITY_PROVEN = False
ACTIVITY_MOVING_WIDTHS_S = 0.3
ACTIVITY_MIN_READINGS = 8
ACTIVITY_SEEN_SHARE = 0.5
ACTIVITY_HISTORY_S = 3600
# Keeping a name while the face is hidden (body continuity). The body seen with the face is
# followed until both shoulders have been out of view for more than CONTINUITY_GAP_S. In the
# owner's takes the pose model lost the shoulders for at most 0.1 s while sitting, up to 2.07 s
# while falling forward or bending to the floor (RW01, P09, P12); leaving the desk, 21.6 s.
CONTINUITY_GAP_S = 2.5
# The body is the face's when the pose model's nose is within this many shoulder-widths of the
# face model's nose.
CONTINUITY_NOSE_WIDTHS = 0.5
# Up from the chair: hips seen, shoulders narrower than this many frame heights (sitting, 5% of
# readings, 0.32; standing and bent, medians 0.21) and their middle above this height in the
# frame (sitting 0.66 to 0.85; standing 0.55, bent 0.19, standing in P12 0.34).
POSTURE_UP_SPAN = 0.33
POSTURE_UP_SHOULDERS_Y = 0.60
# Leaning sideways: the ears this many shoulder-widths to one side of the shoulders (sitting,
# 90% within 0.12; leaning left median 0.21, right 0.24).
POSTURE_SIDE_WIDTHS = 0.13
# Head low: the ears less than this many shoulder-widths above the shoulders (sitting 0.48 or
# more; leaning forward median 0.22, head on the desk 0.16).
POSTURE_HEAD_LOW_WIDTHS = 0.32
# Where each camera sits (views.py; owner, 6 December 2026). Every pose rule was set from front
# takes, so it reads only a camera he has said is in front of him. A side view: the shoulder line
# turned this many degrees or more from facing the camera, in the pose model's 3D points. The
# owner's front takes P01 to P11 read 4 to 10 degrees (90% under 11.5); the Kreo's side take
# side_rw01 42 (90% over 27.6). One side take so far: provisional.
VIEW_SIDE_YAW_DEG = 20.0
# How long a camera's view is looked at before Ruby says what it looks like, and how long he sits
# upright for "calibrate the cameras". A reading needs at least VIEW_MIN_READINGS body readings.
VIEW_CHECK_S = 10.0
CALIBRATE_S = 10.0
VIEW_MIN_READINGS = 30
# The upright the front thresholds above were set at: the owner's P01 (upright at the desk, 5
# December 2026), middle values. Calibration moves his upright on a camera onto this one, so
# the thresholds keep their evidence.
FRONT_UPRIGHT = {"shoulder_tilt_deg": 1.47, "head_offset_widths": -0.02, "head_rise_widths": 0.61}
# The pose model runs on its own thread, never on the cursor path. The heavy model takes about
# 12 ms on the owner's Mac (5 December 2026): every second camera frame, about 15 a second, costs
# about one fifth of one core. Just under two frame times, so camera jitter does not skip a third.
BODY_INTERVAL_S = 0.06
# How far the head must turn from facing the camera before it counts as fully turned away.
# facing_screen_confidence falls in a straight line from 1 (straight on) to 0 (at these
# angles). Starting values: no head recording exists yet to tune them on.
HEAD_YAW_AWAY_DEG = 45.0
HEAD_PITCH_AWAY_DEG = 35.0

# --- Derived signals --------------------------------------------------------------------
# Analysis only: nothing here moves the cursor or decides a gesture.
# How far back the movement signals look (directional persistence, approach, two-hand
# synchrony). Long enough to hold a deliberate movement, short enough to follow a change.
MOTION_WINDOW_S = 0.5
# How far back the micro-motion signals look. One second at 30 FPS gives the frequency
# estimate steps of 1 Hz, up to the 15 Hz the frame rate can show at all.
MICRO_WINDOW_S = 1.0
# A window must be at least this full before anything is computed from it; otherwise the
# signal is absent.
WINDOW_FILL = 0.8
# Apparent hand size growing faster than this (as a fraction per second) reads as approaching,
# shrinking faster as receding. In the V1 recordings ordinary use, with no deliberate movement
# toward the camera, stays under 0.39 for 95% of half-second windows: turning the hand
# changes its apparent size too, so this is a weak signal.
APPROACH_RATE = 0.4

# --- Intent -----------------------------------------------------------------------------
# These shape the confidences in the intent frame, which are shown and recorded and act on
# nothing. All are starting values: the head and approach experiments that would tune them
# have not been recorded.
# Head context older than this is ignored.
HEAD_MAX_AGE_S = 0.5
# A hand moving this fast (screen widths per second) or faster is not settling on a target.
SELECTION_SPEED = 0.5
# Directional persistence at or above this is deliberate travel, not wobble.
MOVING_PERSISTENCE = 0.8
# How long a gesture or a deliberate movement keeps the hand counted as active.
ACTIVE_S = 2.0

# --- Global shortcut --------------------------------------------------------------------
# The key that, with Control+Option+Command held, switches mouse control on or off from
# any app. 46 is the M key (by position on the keyboard, as macOS numbers them).
HOTKEY_KEYCODE = 46

# --- Wispr Flow gesture ---
DICTATION_HOLD_S = 0.65
DICTATION_NEUTRAL_S = 0.20
DICTATION_MIN_TRACK_CONFIDENCE = 0.5
# Require a sustained fist so closing a hand during ordinary navigation does not press Fn.
# Compare with the saved screen-reach and two-hand scroll sessions when tuning.
DICTATION_FIST_S = 0.65
DICTATION_PALM_S = 0.12
DICTATION_LOSS_S = 0.50
# Compare a finger's knuckle-to-tip chord with the length along its joints.
DICTATION_CURLED_RATIO = 0.74
DICTATION_STRAIGHT_RATIO = 0.90

# Report direction agreement when the cosine between the hands' movement directions
# is at least this close to 1 (same) or -1 (opposite).
ANALYSIS_DIRECTION_COSINE = 0.8

# Two-hand lab geometry is normalized to the square drawing area.
LAB_MIN_TRACK_CONFIDENCE = 0.5
LAB_MIN_SPAN = 0.06
LAB_OBJECT_SIDE = 0.40
LAB_MIN_SCALE = 0.35
LAB_MAX_SCALE = 2.0
LAB_TAP_PAIR_S = 0.35
LAB_STEADY_SPEED = 0.12

# Desktop transform shares V2 pinch geometry and gives a closing second hand
# a short window to join before either pinch is treated as a mouse action.
TRANSFORM_JOIN_S = 0.10
TRANSFORM_MIN_SPAN = 0.08  # in camera-frame heights
TRANSFORM_RATE_S = 0.075

# Face identity (medical M1). The match threshold is OpenCV's published cosine threshold for
# SFace (opencv_zoo, face_recognition_sface). The timings are not tuned yet: they are first
# settings, to be measured in the lab.
FACE_MATCH_COSINE = 0.363
IDENTITY_CONFIRM = 2  # matching checks in a row before a name is given or changed
IDENTITY_INTERVAL_S = 2.0  # between checks while nobody is named
# Owner, 4 December 2026: with 60 s and 3 s, swapping seats kept the first name until the next
# confirmation. 10 s and 1 s follow a swap; a check costs well under 0.1 s.
IDENTITY_RECHECK_S = 10.0  # between confirmations while someone is named
IDENTITY_LOST_S = 1.0  # with no face tracked this long, the name is let go
IDENTITY_ASK_WAIT_S = 3.0  # the longest "who do you see" waits for a fresh look
IDENTITY_ASK_TRIES = 3  # unclear checks before "who do you see" is answered with what is known
# Owner, 5 December 2026: "wake up Ruby" opens the camera to see who is there, then closes it.
# Measured that day: the camera opens in 1.45 s, a check takes about 55 ms, and the owner was
# matched 0.4 s after the first frame. Checks run back to back, so 4 s leaves room for a slow start.
WAKE_LOOK_S = 4.0  # the longest Ruby looks once the camera is open
ENROL_PRINTS = 8  # faceprints taken each time a face is remembered: one look
ENROL_LOOKS = 6  # looks kept per person (owner, 4 December 2026: remembering again adds,
                 # never replaces); past this the oldest look gives way to the newest
ENROL_INTERVAL_S = 0.5  # between faceprints while enrolling
ENROL_TIMEOUT_S = 12.0

# Voice identity (owner, 7 December 2026; gesture_control/voice_id.py). First settings, not tuned:
# they are set from the owner's and other people's sentences on this Mac's microphone
# (docs/voice/PLAN.md). Until then a check is shown, and nothing depends on it.
VOICE_MATCH_COSINE = 0.5  # at or above, the enrolled person
VOICE_UNKNOWN_COSINE = 0.3  # below this for everyone enrolled, a voice Ruby does not know
VOICE_MIN_S = 1.0  # a sentence shorter than this is "not sure"
# A voice named by a sentence names the one person in view for this long after it, while every
# open camera sees exactly one person and no face says otherwise (owner, 8 December 2026: "use it now").
VOICE_LINK_S = 10.0
VOICE_ENROL_SENTENCES = 4  # sentences kept from one "learn my voice": one look, 2 KB in the Keychain
VOICE_ENROL_MIN_S = 1.5  # a sentence shorter than this is not kept while learning
VOICE_ENROL_TIMEOUT_S = 60.0
VOICE_LOOKS = 6  # "learn my voice" again adds a look; past this the oldest gives way

# Medical observations (M2). The enter values are the lab's first values, unchanged. The exit
# values give each sign a hysteresis band so a reading near a threshold does not flicker
# (scope §19, T13); they are first settings, to be checked against the owner's recordings (M4).
COLLAPSE_PITCH = -20.0  # head pitch at or below this: chin down
CHIN_UP_PITCH = -15.0  # above this, chin down ends
STILL_SPEED = 0.35  # every visible hand below this (frame widths per second): hands still
STILL_EXIT_SPEED = 0.45
SHAKE_SPEED = 0.9  # two hands at or above this: both hands moving fast
SHAKE_EXIT_SPEED = 0.7
LEAN_TILT_DEG = 12.0  # shoulder tilt at or beyond this: shoulders tilted
LEAN_EXIT_DEG = 9.0
OBSERVATION_HISTORY_S = 600.0  # how long ended observations are kept for an episode's evidence
EVIDENCE_WINDOW_S = 60.0  # what an incident's record keeps from before it started

# Escalation after a check-in or a reported symptom with no answer (owner, 4 December 2026).
# Seconds from the question: ask again, then say the alert is coming, then send. Silence is not
# taken as proof of anything (scope §31 rule 8): this is the tested policy for no answer.
# A check-in ends on an answer ("I'm okay", a thumbs up), or once the person has been back to
# normal for RECOVER_S: the face in view, a sitting or standing posture, and the sign that opened
# it gone. Moving is not an answer: someone in trouble may struggle or be still (owner, 8 December
# 2026; scope §16, recovery needs verified responsiveness). A first value, to be set from takes.
RECOVER_S = 5.0
CHECKIN_REASK_S = 20.0
CHECKIN_ANNOUNCE_S = 35.0
CHECKIN_SEND_S = 45.0
# A reported acute symptom ("I can't breathe", "my chest hurts", "my father collapsed") is sent on
# its own after URGENT_SEND_S unless they say "I'm okay". Asking someone who cannot breathe to
# speak a command is the wrong design (owner, 9 December 2026; scope §22: no prolonged
# confirmation). The wait is only room to cancel a misheard report. "I need help", "send the
# alert", the Signal for Help or a raised open palm send at once.
URGENT_SEND_S = 10.0
# The wait counts from when Ruby has finished saying that she will send: she cannot hear "I'm okay"
# over her own voice, and the card and the offer take up to 15 s to say. If she never says she has
# finished (Ruby stopped, or a recording made before she told), it counts from URGENT_SPEECH_MAX_S
# after the report.
URGENT_SPEECH_MAX_S = 20.0
# The same steps, sooner, for a person at higher risk (risk.py: 65 or over, or a condition they
# listed that matches what was noticed). Owner, 5 December 2026; awaiting a doctor's review.
# Higher risk only ever shortens the waits: it never lengthens them or stops a check.
CHECKIN_HIGHER_REASK_S = 10.0
CHECKIN_HIGHER_ANNOUNCE_S = 20.0
CHECKIN_HIGHER_SEND_S = 30.0
RISK_OLDER_AGE = 65

# Hand signs (medical M3c; docs/medical/SCENARIOS.md). Shape values are in hand sizes (wrist to
# middle knuckle). All are first settings, unvalidated: the signs stay in the lab until the
# owner's recordings pass them (M4).
SIGN_EXTENDED = 1.15  # a fingertip this many times farther from the wrist than its middle joint: straight
SIGN_CURLED = 1.0  # a fingertip no farther from the wrist than its middle joint: folded
SIGN_THUMB_IN = 0.55  # thumb tip within this of the middle or ring knuckle: tucked into the palm
SIGN_SPREAD = 0.8  # index tip to little-finger tip, for spread fingers
SIGN_SHAPE_S = 0.3  # each shape of the Signal for Help is held this long
SIGN_STEP_S = 2.0  # the fist must follow the tucked palm within this
SIGN_REPEAT_S = 30.0  # a second Signal for Help within this sends
SIGN_THUMBS_UP_S = 1.0
SOS_PALM_WARN_S = 5.0  # open palm held still at face height: Ruby warns
SOS_PALM_SEND_S = 3.0  # held this much longer: sends

# The promotion gate (medical M4). A pose check-in rule (collapse, drop, shaking, arms, lean) or the
# hand signs ("signs") act in the medical layer only when listed here. The owner adds a rule
# after the lab report shows its emergencies caught and its false check-ins within the bar
# (docs/medical/PLAN.md, decision 10). In the lab every rule runs.
PROMOTED_RULES = ()  # a tuple: recordings save the settings as JSON
GATE_FALSE_CHECKINS_PER_HOUR = None  # the bar; None until the owner sets it from simulations

# The owner's theme song (owner, 5 December 2026). Asking for it always plays it. On its own it
# plays only as Ruby wakes, only for the owner confirmed by face, and only under these limits.
# First settings, agreed in conversation; change them here.
THEME_AWAY_S = 3 * 3600.0  # the owner was last seen at least this long ago
THEME_DAILY_PLAYS = 2  # automatic plays a day
THEME_PLAY_S = 30  # the longest one play lasts
THEME_FADE_S = 5.0  # the end of a play fades out over this long
THEME_STOP_FADE_S = 0.3  # a stop (her speech, "stop the music") fades this fast
THEME_VOLUME = 0.5  # the music's level, from 0 to 1, so Ruby's microphone still hears a request

# A sudden drop with the face hidden (drop.py; scenario RW01). In the person's own shoulder-widths,
# so the same near or far from the camera. From the owner's takes of 5 December 2026: falls onto
# the desk dropped 0.45–0.73 widths as the face went, a slow nap 0.22. Provisional until more
# naps (D02) and bending down (D04) are recorded.
DROP_WIDTHS = 0.35  # how far the shoulders fall, within DROP_WINDOW_S of the face going
DROP_WINDOW_S = 1.5
DROP_STAY_WIDTHS = 0.15  # still this far down: still down

# Level 1 reads (mac_read.py), on Ruby's conversation thread, never the camera loop.
# Measured on this Mac, 6 December 2026: an empty Spotlight search 0.21 s, AppleScript
# starting 0.05 s, the front app's name 0.33 s, the latest WhatsApp messages 0.21 s.
# One source is cut at MAC_READ_S. The whole question is cut at MAC_READ_TOTAL_S.
MAC_READ_S = 4.0
MAC_READ_TOTAL_S = 8.0
MAC_READ_CHARS = 6000  # the most text from one question that may be sent on
MAC_READ_ITEMS = 8  # messages, events or notes in one source
MAC_READ_FILES = 5  # files named from one search
# A browser page. The page's own text is exact and costs nothing. A picture of the window is
# read on the Mac only when that text has fewer letters than this: the picture is the less
# exact reading, and taking it is the cost.
MAC_READ_PAGE_LETTERS = 80
# Level 2 (mac_act.py). She says the action and waits this long for a yes. The action itself
# is cut at MAC_ACT_S so opening an app cannot hold her. Nothing is deleted: a file goes to
# the Trash and can be put back.
MAC_ACT_CONFIRM_S = 15.0
MAC_ACT_S = 8.0
# Aevron, as context on a conversation turn only (aevron.py). The search is a few words.
# What comes back is cut to AEVRON_EXCERPT per note and AEVRON_CONTEXT_CHARS for the whole
# attachment, so a memory is not pasted in full. The thinker model is not attached.
# A search for "hello" took 3.2 s once the embedding was warm and was cut at 3.0 s when it
# was not (7 December 2026), so the wait is 8 s.
AEVRON_SEARCH_S = 8.0
AEVRON_EXCERPT = 240
AEVRON_CONTEXT_CHARS = 900
# Obsidian stays on the Mac (obsidian.py). A matching note is read whole up to
# OBSIDIAN_EXCERPT, and at most OBSIDIAN_NOTES notes are attached. A write is a yes,
# and a connection is a wikilink. The vault is the one Obsidian has open.
OBSIDIAN_EXCERPT = 4000
OBSIDIAN_CONTEXT_CHARS = 4000
OBSIDIAN_NOTES = 3
# The family tree is Family/family.json in that vault (family.py). A turn that names
# someone attaches that person, cut here so the whole tree is not pasted in.
FAMILY_CONTEXT_CHARS = 1500

# The body scan (body_scan.py; docs/identity/SCAN_SOP.md; owner, 7 and 8 December 2026). First
# settings, to be set from scans checked against his tape measure: the readings a size needs, how
# sure a joint must be to count as seen, and how still the shoulders must be (fraction of the frame
# a second). A size is settled when its newest SCAN_READINGS readings lie within SCAN_SETTLE of
# their middle, or within SCAN_SETTLE_CM for small sizes (10th to 90th percentile). A size that has
# not settled SCAN_STUCK_S after the rest of its station did is given up, with its reason, so one
# size cannot hold the scan for ever. A problem is said only after it has held SCAN_PROBLEM_S, so a
# flicker does not become an instruction.
SCAN_READINGS = 30
SCAN_VISIBLE = 0.5
SCAN_STILL = 0.05
SCAN_SETTLE = 0.02
SCAN_SETTLE_CM = 1.0
SCAN_STUCK_S = 45.0
SCAN_PROBLEM_S = 1.0
SCAN_SAY_S = 10.0
# The same advice is said again only after SCAN_REPEAT_S (owner, 8 December 2026: "it just keeps
# repeating itself again and again"); different advice may follow after SCAN_SAY_S, raised from 5 s
# the same day ("Ruby speaks nonstop"). "Ruby, stop" or "Ruby, wait" keeps all of it back for
# SCAN_HUSH_S while the scan goes on measuring.
SCAN_REPEAT_S = 30.0
SCAN_HUSH_S = 30.0
# A camera keeps the person's name while a body (a shoulder or a hip) is back in view within
# SCAN_GAP_S and no other face was named there. Longer than CONTINUITY_GAP_S, for the scan only.
SCAN_GAP_S = 20.0
# The scale (owner, 8 December 2026): the height the person told Ruby, against the top of the head
# and the soles in the same picture; or, for someone whose height is not known, a printed ArUco
# marker (scale.py; 4x4, id 0) whose black square is MARKER_SIDE_CM, held flat at the chest. It
# counts only when its sides agree to MARKER_FLAT (shortest over longest, diagonals too).
MARKER_SIDE_CM = 15.0
MARKER_FLAT = 0.9
# The pose (body_measure.py): the A-pose's arms between SCAN_ARMS_DEG from straight down, the
# ankles at least SCAN_FEET_APART hip-joint spans apart, an elbow or knee bent at most
# SCAN_BENT_DEG for its lengths, and the waist's and hips' rows at least SCAN_CLEAR clear of the
# arms. A body more than SCAN_UPRIGHT_DEG from upright is a picture on its side, never measured
# (8 December 2026: about 1,000 such frames passed as a side view).
SCAN_ARMS_DEG = (15.0, 60.0)
SCAN_FEET_APART = 0.7
SCAN_BENT_DEG = 20.0
SCAN_CLEAR = 0.9
SCAN_UPRIGHT_DEG = 30.0
# The scale: head and soles at least SCAN_MARGIN of the picture's height inside its edges (8 December
# 2026: about 3,000 frames flickered at the edge). A picture without them uses the scale of a whole
# one from at most SCAN_HOLD_S before, while the torso's length in pixels is within SCAN_HOLD of it.
SCAN_MARGIN = 0.05
SCAN_HOLD = 0.015
SCAN_HOLD_S = 2.0
# Lines found on the body: the chest SCAN_CHEST_BELOW_CM below the armpits, the thigh
# SCAN_THIGH_BELOW_CM below the crotch.
SCAN_CHEST_BELOW_CM = 4.0
SCAN_THIGH_BELOW_CM = 3.0
# Two passes (owner, 8 December 2026: "always two passes"), with a step out of view of at least
# SCAN_AWAY_S between them. A size is kept only if the passes agree: lengths within SCAN_PASS of
# each other, widths and depths within SCAN_PASS_CM, circumferences within SCAN_PASS_ROUND_CM. Left
# and right lengths within SCAN_SIDES_AGREE of each other.
SCAN_AWAY_S = 1.0
SCAN_PASS = 0.01
SCAN_PASS_CM = 1.0
SCAN_PASS_ROUND_CM = 2.0
SCAN_SIDES_AGREE = 0.05
# A watching camera that has shown no upright body for SCAN_TURN_S during a scan is tried turned a
# quarter each way: the owner turns the Kreo on its side for the scan.
SCAN_TURN_S = 3.0
# The tape measure (owner, 8 December 2026): a camera size is checked when it lands within these of
# his tape: a circumference within TAPE_ROUND_CM. Outside, it is doubtful.
TAPE_ROUND_CM = 2.0

# The product (emergency/, real-world plan P2, 9 December 2026). Every person a camera sees is found
# by a person finder (YOLOX-tiny) and read by a body model (RTMPose-s): the light two-step pair,
# which found 96% of people on the first take (docs/experiments/2026-12-09-perception-bench.md).
# A box scoring at least PEOPLE_MIN_SCORE is read for its body; a keypoint counts as seen above
# PEOPLE_KEYPOINT_SCORE.
PEOPLE_MIN_SCORE = 0.3
# A room's people and points: "rtmo" (RTMO-s, COCO-only weights, one look) or "yolox" (the YOLOX-m
# finder with four parts, then RTMPose body7 on each box). On URFD colour, rtmo: 13 of 30 falls caught,
# 8 of 70 clips read lying while not lying, 36 ms a frame; yolox: 13, 8, 80 ms (12 December 2026).
# Back to "yolox" the same day: on a real gym collapse filmed from high (incident-gym-floor, 9-13 s) RTMO
# boxes the man lying at 0.00-0.49, the YOLOX-m finder with four parts at 0.34-0.89 (F61).
PEOPLE_ROOM_FINDER = "yolox"
PEOPLE_KEYPOINT_SCORE = 0.3
# Tracks: each person keeps one number while in view (the ByteTrack idea: sure boxes first, then
# unsure ones to keep a track going). Sure: score at least TRACK_SURE_SCORE. A box joins a track when
# it overlaps where the track was going, or was last seen, by at least TRACK_MATCH_IOU, unless the
# two look unlike (reid.py): a look similarity under TRACK_LOOK_BLOCK never joins. A new track is
# counted after TRACK_CONFIRM_FRAMES frames in a row. A track out of sight is kept TRACK_KEEP_S, and
# taken up again by a box within TRACK_REFIND_HEIGHTS of its height from where it was, of a similar
# size (within TRACK_REFIND_SIZE), that looks like it: similarity at least TRACK_REFIND_LOOK. First
# take (9 December 2026): the same person 0.39 to 0.78, different people 0.07 to 0.41.
TRACK_SURE_SCORE = 0.5
TRACK_MATCH_IOU = 0.3
TRACK_CONFIRM_FRAMES = 3
TRACK_KEEP_S = 3.0
TRACK_REFIND_HEIGHTS = 1.5
TRACK_REFIND_SIZE = 1.5
TRACK_REFIND_LOOK = 0.5
TRACK_LOOK_BLOCK = 0.4
# One person, two boxes: the finder sometimes gives a whole person and a part of them (9 December
# 2026, first take: the father carried two numbers). Two read bodies whose points seen in both
# (at least PEOPLE_SAME_POINTS of them) lie on average within PEOPLE_SAME_BODY of the smaller box's
# height of each other are one person; the box with the higher score is kept.
PEOPLE_SAME_POINTS = 4
PEOPLE_SAME_BODY = 0.1
# The finder also looks at four overlapping parts of the picture, each PEOPLE_TILE of a side; boxes
# from different looks are one person at PEOPLE_MERGE_IOU overlap, or when PEOPLE_MERGE_INSIDE of the
# smaller lies inside the larger (a person cut by a part's edge). The values the judge used on the
# twelve public clips (10 December 2026, docs/experiments/2026-12-10-crowds.md).
PEOPLE_TILE = 0.6
PEOPLE_MERGE_IOU = 0.5
PEOPLE_MERGE_INSIDE = 0.8
# Crowd cameras (owner, 10 December 2026, P7b step 1): a place in PEOPLE_CROWD_PLACES is watched by
# a finder trained on crowds (ByteTrack's YOLOX-x, CrowdHuman and MOT20) at PEOPLE_CROWD_SIZE, and its
# tracks start from boxes of TRACK_CROWD_SURE_SCORE, are taken up again only at a look of
# TRACK_CROWD_REFIND_LOOK, and move by a Kalman filter. On MOT17 (5 clips, 2 held out) mean IDF1 68.6%
# against 49.2% (docs/experiments/2026-12-10-mot17-tracker.md). Rooms keep the finder above: on
# URFD's falls the crowd finder boxed people lying on the floor less often (44% against 57%, F50).
PEOPLE_CROWD_PLACES = ("street", "plaza", "station", "mall")
# A crowd camera reads each tracked person's body every PEOPLE_CROWD_POINTS_EVERY_S, not every frame: the
# body model costs 6 ms a person on this Mac (181 ms for 30); a down episode needs seconds of lying.
PEOPLE_CROWD_POINTS_EVERY_S = 0.33
PEOPLE_CROWD_SIZE = (608, 1088)
# A crowd camera can also run the ground finder (people lying) every this many reads (0: never), and a
# ground box overlapping a crowd box at PEOPLE_GROUND_SAME_IOU is that person. Every 3rd read: URFD lying
# people numbered 89% against 84% with the crowd tracker (URFD colour half; the ground finder saw URFD
# frames, so not shown), MOT17 unchanged, 7 to 15% slower on this Mac
# (under 10 frames a second); every read 90%, MOT17 -2 points, 20% slower (11 December 2026). Off until
# the owner decides, or a hub with more compute runs it.
PEOPLE_CROWD_GROUND_EVERY = 0
PEOPLE_GROUND_SAME_IOU = 0.3
TRACK_CROWD_SURE_SCORE = 0.6
TRACK_CROWD_REFIND_LOOK = 0.6
# A crowd tracker weighs the look this many times in a pair's cost (with the box matched only to where
# a track is going): MOT17 at every 3rd frame, IDF1 69.1% against 66.2%, held out 64.1% against 62.0%,
# 30% fewer swaps; 3 gave 69.3%, 4 gave 67.4% (docs/experiments/2026-12-10-mot17-tracker.md, 11 Dec 2026).
TRACK_CROWD_LOOK_WEIGHT = 2.0
# A crowd track not yet numbered survives this long unseen (a room's must be seen frame after frame),
# kept going by unsure boxes, still numbered only after TRACK_CONFIRM_FRAMES sure readings. MOT17 at every
# 3rd frame: IDF1 70.3% against 69.1% (0.7 s: 70.1%); URFD lying people numbered and seen within 0.5 s:
# 80% against 78%, 91% with the small finder on every 3rd read (11 December 2026).
TRACK_CROWD_TENTATIVE_S = 0.4
# The floor per camera (real-world plan P3, emergency/floor.py), fitted from people standing: a
# body counts as standing with its seen knees at least FLOOR_STRAIGHT_KNEE_DEG open and its trunk
# within FLOOR_UPRIGHT_LEAN_DEG of the picture's vertical. FLOOR_MIN_SAMPLES standing moments are
# needed. With little to fix the lens, the fit leans on a usual webcam's FLOOR_PRIOR_FOV_DEG across.
# First values (9 December 2026), from body proportions and webcam lenses, not yet from recordings.
FLOOR_STRAIGHT_KNEE_DEG = 160
FLOOR_UPRIGHT_LEAN_DEG = 20
FLOOR_MIN_SAMPLES = 20
FLOOR_PRIOR_FOV_DEG = 70
# Down (real-world plan P3, emergency/down.py), in floor terms: rise is the head's height above the
# floor at the feet, against the person's own standing height (their middle once DOWN_OWN_MOMENTS
# standing moments are seen). Upright at DOWN_UPRIGHT_RISE or more, lying under DOWN_LYING_RISE.
# A down episode opens after DOWN_HOLD_S lying outside a confirmed rest zone and ends after
# DOWN_UP_HOLD_S low or upright. Zones are proposed from things found with a score of at least
# ZONE_MIN_SCORE. First values (9 December 2026), from body proportions (sitting on a chair puts the
# head at about 0.7 of standing, lying on the side at about 0.2); no take with someone down yet.
DOWN_UPRIGHT_RISE = 0.8
DOWN_LYING_RISE = 0.4
DOWN_OWN_MOMENTS = 5
DOWN_HOLD_S = 10.0
DOWN_UP_HOLD_S = 3.0
ZONE_MIN_SCORE = 0.4
# One event seen by two cameras is one incident (real-world plan P4, emergency/incidents.py): an
# unnamed sign joins another camera's incident of the same kind begun within INCIDENT_SAME_START_S,
# by a person whose look is at least INCIDENT_SAME_LOOK alike, when it is the only candidate either
# way. First values (9 December 2026): the start window from down.py's hold, the look from the first
# take's same-person similarities (0.39 to 0.78, on one camera; across cameras is unmeasured).
INCIDENT_SAME_START_S = 5.0
INCIDENT_SAME_LOOK = 0.5
# The alert ladder (real-world plan P5, emergency/alerts.py): each step waits ALERT_ACK_S for someone
# to accept before the next; ALERT_ACK_NO_ANSWER_S when the person did not answer the check-in
# (SCOPE §6: each minute without help counts). First values (10 December 2026), to be set with the
# pilot sites from how fast their staff actually accept.
ALERT_ACK_S = 60.0
ALERT_ACK_NO_ANSWER_S = 30.0
# Help words by sound (real-world plan P6, emergency/help_words.py): a phrase of at least
# HELP_NEAR_CONSONANTS consonants is heard when a run of the sentence is within HELP_NEAR of it per
# consonant (a vowel costs 0.3, a consonant 1). First values (10 December 2026), from the bench on
# the Mac's Indian voices (docs/experiments/2026-12-10-help-words.md): at 0.34 "Mother Dairy" was
# heard as "madad karo"; at 0.3 no ordinary sentence of 290 was, one Telugu call fewer caught.
HELP_NEAR = 0.3
HELP_NEAR_CONSONANTS = 4
