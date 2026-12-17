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


# --- The 3D workshop (workshop.py): a model held and turned with both hands ------------------
# Evidence: docs/experiments/2026-12-13-hand-depth.md, the take `side`. Distances are in cm.
# Picture heights a centimetre covers at 1 cm from the Mac's camera, per the hand model's own
# metre: 71.6 over the nine calibration holds of that take. It sets the scale of everything here,
# so an error in it makes the space a little larger or smaller, never bent.
MAC_FOCAL = 0.716
# The same for the Kreo at 640x480, in picture heights. Found with its place from one hand, it ran anywhere
# from 0.6 to 2.0 and took the place with it. It is the lens's own, so it is fixed: at 1.1 all five takes
# fitted as well as at their own best, and halves of one take put the Kreo within 5 cm of each other.
KREO_FOCAL = 1.1
# The Mac's pictures reach the program about this long after the Kreo's of the same moment.
# Moving hands in five takes fitted best at 30 ms four times and 20 ms once.
KREO_LEAD_S = 0.03
KREO_FRESH_S = 0.05  # no Kreo picture this near the wanted moment: the Mac's camera alone
# Calibrating with the printed board (calibrate.py): so many different views for each lens, and of both at
# once, with more held back to check them. A view counts when the board stood still between two looks, and is
# new when it is this far from the others. First values, to be set by his own calibrations.
BOARD_VIEWS = 15
BOARD_PAIRS = 10
BOARD_CHECKS = 4
BOARD_MIN_CORNERS = 8  # of 15
BOARD_STILL_PX = 1.0
BOARD_APART_PX = 35.0
BOARD_LENS_PX = 0.8
BOARD_OFF_MM = 5.0
# One hand in both pictures: how far apart the two lines of sight may pass (Kreo picture heights),
# and how far the pair may be from the Mac's own distance, which tilting moved by up to 10 cm.
RIG_MISS = 0.12
RIG_DISAGREE_CM = 18.0
RIG_REACH_CM = (12.0, 110.0)
# Setting up the Kreo: this long with one open hand, covering at least this much distance.
RIG_SETUP_S = 10.0
RIG_SETUP_RANGE_CM = 8.0
# A set-up is kept only if it fits. Over 39 stretches of ten seconds in the workshop's takes, the 34 good ones:
# four pictures in five within 0.010 Kreo picture heights, the palm's length within 12% (its middle half), and
# the palm facing within 39 degrees of what each camera reads alone. The 5 bad ones each broke one of these.
RIG_FIT = 0.012
RIG_PALM_VARIES = 0.2
RIG_FACING_DEG = 45.0
# While he works, the last RIG_WATCH pictures of one hand say whether the Kreo still stands where it did: four in
# five missed by 0.010 picture heights (0.019 at most in nine stretches of ten) with its place right, 0.052 with
# it 5 cm and 5 degrees out, 0.105 with 10 and 10. Past RIG_SLIPPED it is looked for again.
# One look in ten misses with nothing moved, so it takes RIG_SLIPPED_LOOKS in a row.
RIG_WATCH = 60
RIG_SLIPPED = 0.025
RIG_SLIPPED_LOOKS = 4
# The Mac's lid turns on its hinge, some LID_HINGE_CM below the camera, so a tilted lid is one unknown: two seconds
# of hand give it, where a moved Kreo takes ten and reaching in and out. In the take `depth2` the lid stood 11
# degrees from where it ended, and with that one angle the miss fell from 0.10 to 0.01.
LID_HINGE_CM = 21.0
LID_TILT_DEG = 30.0  # looked for this far either way
# Past this the old place is no use at all. Nearer, it still serves until a new one misses by half as much.
RIG_LOST = 0.05
RIG_BETTER = 0.6
# A place found from ten seconds was up to 20 cm out, and from a whole take 2 or 3: it is worked out again at
# twice the samples each time, until there are this many times as many.
RIG_SETTLED = 8
# The Kreo sees hands but fewer than RIG_MATCHED of them fit over RIG_CHECK_FRAMES: it has moved.
RIG_CHECK_FRAMES = 90
RIG_MATCHED = 0.3
# Between two pictures a hand's distance from both cameras jumped by up to 12 cm in the takes `first` and
# `second`, the Kreo's reading having gone wrong. More than this beyond the Mac's own change is faded in.
RIG_JUMP_CM = 3.0
# The palm's turn read from both pictures is used while its five points make the hand model's palm to within
# this (0.67 cm in the middle, 1.02 for nine in ten), and its leaps beyond the Mac's own turn are taken out.
RIG_PALM_CM = 1.2
RIG_TURN_JUMP_DEG = 15.0
# What a camera's own reading of a hand is out by (depth.py): across its lines of sight in picture heights, and along
# them in cm, what the whole hand shares and what is each point's own. Found by maximum likelihood over the takes
# `third`, `fourth` and `wrist`; over `cup`, `moved` and `parts` the layers then disagreed by 0.84, 1.26 and
# 0.67 times what these say (1 is right). The lenses are not measured yet, and that is in these numbers.
DEPTH_ERRORS = {"mac": (0.0152, 4.4, 1.0), "kreo": (0.0181, 8.8, 1.0)}
DEPTH_BLEND_S = 0.5  # a change between one camera and two is faded in over about this long
# A lowered hand sat 0.40 to 0.45 picture heights below the middle, raised hands at most 0.21.
WORKSHOP_LOWERED = 0.33
# The grip. It closes as a click pinch does (PINCH_ENTER), wherever the middle finger is. It opens when
# the fingers read plainly apart (PINCH_OPEN) for this many pictures, or slack for this long. With the
# cursor's rules the holds of `first` and `second` broke 58 times, 9 of them closing again within 0.35 s;
# with these 48 and 4, and a real release is one picture later (median).
WORKSHOP_OPEN_FRAMES = 3
WORKSHOP_SLACK = 0.40
WORKSHOP_SLACK_S = 0.4
# The whole hand closed is a grip too: every fingertip nearer the wrist than this many times its middle joint, for
# WORKSHOP_FIST_FRAMES, within WORKSHOP_FIST_S of the hand being open, which is the last three fingers past
# WORKSHOP_SPREAD on average; that opens it again. In 26 minutes of his takes, where he only pinched, a hand
# closed so outside a pinch twice.
WORKSHOP_FIST = 1.0
WORKSHOP_SPREAD = 1.15
WORKSHOP_FIST_FRAMES = 3
WORKSHOP_FIST_S = 0.6
# One Euro smoothing of a hand's point in cm: across and up its line of sight, which the pictures show well, and along
# it, which they do not. And of the way its palm faces in degrees. Chosen with WORKSHOP_LEAD on 26 minutes of his
# hands (docs/experiments/2026-12-16-workshop-feel.md).
WORKSHOP_CUTOFF = 1.0
WORKSHOP_BETA = 0.6
WORKSHOP_FAR_CUTOFF = 0.5
WORKSHOP_FAR_BETA = 0.2
# Between and ahead of the camera's pictures a hand goes on as over its last WORKSHOP_LEAD_BACK pictures, by this
# share of the time since the newest, which is at most WORKSHOP_LEAD_MOST_S.
WORKSHOP_LEAD = 0.6
WORKSHOP_LEAD_BACK = 3
WORKSHOP_LEAD_MOST_S = 0.1
WORKSHOP_TURN_MIN_CUTOFF = 0.5
WORKSHOP_TURN_BETA = 0.04
# The palm's reading made four fifths of the shake of a model held in one hand. It may tremble this far
# before the model turns, and turns the model no faster than this.
WORKSHOP_TURN_SLACK_DEG = 2.0
WORKSHOP_TURN_MAX_DEG_S = 240.0
# Where a hand is level with the middle of the scene (cm from the Mac's camera: across, down, out),
# the middle of where the owner held his in the take `first`, and cm in the scene for each cm of hand.
WORKSHOP_REST_CM = (0.0, 5.0, 46.0)
WORKSHOP_REACH = 0.8
WORKSHOP_EYE_CM = 62.0  # how far in front of the middle of the scene the viewer is
# The head moves the eye (viewpoint.py). The screen's half height, about 9.8 cm, shows 19 cm of scene, and the eye is
# nearer in the scene than he is in life (62 cm for some 106), so for things behind the glass to shift as real
# ones would it moves 19 / 9.8 * 62 / 106 = 1.1 cm for each cm of his. The first second says where the middle is.
WORKSHOP_HEAD_GAIN = 1.1
WORKSHOP_HEAD_SAMPLES = 12
WORKSHOP_HEAD_EASE_S = 0.07  # about one head reading: it comes 15 times a second and the picture 90
WORKSHOP_HEAD_HOME_S = 0.8
WORKSHOP_EYE_LIMITS_CM = ((-40.0, -25.0, 48.0), (40.0, 25.0, 100.0))
# Precision. Fine: so much of the hand's move and turn comes through. Exact: the model stays in place and turns
# about one axis of the screen, the first the hand turns WORKSHOP_LOCK_DEG about, in steps. A still palm reads
# within 3.5 degrees and at worst 10, so a step of 15 is the smallest a hand can aim at, and the next one
# starts WORKSHOP_STEP_PAST of a step on.
WORKSHOP_FINE = 0.25
WORKSHOP_STEP_DEG = 15.0
WORKSHOP_STEP_PAST = 0.65
WORKSHOP_LOCK_DEG = 10.0
# Said to it: turned at this speed, or slowly until told to stop, and by this much when no number was said. A part
# zoomed into fills this much of the scene's height, half of it.
WORKSHOP_TURN_DEG_S = 120.0
WORKSHOP_KEEP_DEG_S = 30.0
WORKSHOP_SAID_DEG = 45.0
WORKSHOP_ONE_BY_ONE_S = 0.35  # parts sent off or back by a word go this long after one another
WORKSHOP_POINTED_S = 30.0  # "it" is the part last spoken of for so long
SOUND_LEVEL = 0.35  # the workshop's clicks, of full loudness
# Samples the Mac asks for at a time, from all that plays. Unasked it takes 15, a third of a millisecond, and whenever it
# is busy it drops pieces of everything, Ruby's voice too (17 December 2026: 28 to 163 in 43 s with the workshop, then 0).
SOUND_SLICE = 256
SOUND_BUZZER = 0.03
SOUND_ENGINE = 0.3  # and each firing of its engine: Ruby's speech detector takes neither for speech
WORKSHOP_SAID_SIZE = 1.4  # "bigger": so many times as large
# A sentence that only sounds like a request (workshop_words.py): how alike, 0 to 1, said to Ruby or not, and how much
# more than to any other; and the same for a part's name.
HEARD_LIKE = 0.78
HEARD_LIKE_UNNAMED = 0.9
HEARD_APART = 0.04
HEARD_PART = 0.82
WORKSHOP_ECHO_S = 0.4  # after it has spoken it goes on not listening, for the sound to die away
WORKSHOP_ZOOM_CM = 9.0
# His swipe (swipe.py). Distances in picture heights. In his take the ten sideways ones went 0.57 to 0.98 across at 1.5
# to 5.8 a second, with no more than a fifth of that up or down; all ten are found with SWIPE_FAR from 0.4 to 0.55.
SWIPE_FAR = 0.45
SWIPE_FAST = 1.2
SWIPE_FASTEST = 7.0  # faster than this is two hands taken for one another
SWIPE_LEVEL = 0.5  # at most this much up or down for each bit across
SWIPE_S = 0.45  # within this long
SWIPE_GAP_S = 0.3  # a blurred hand is missed for this long at most
SWIPE_STRAIGHT = 1.15  # a finger is straight with its tip this much further from the wrist than its joint
SWIPE_OPEN = 2  # straight fingers, in the middle picture of the sweep: blurred ones read as closed
SWIPE_SAME = 0.1  # two hands this near each other are one hand found twice
SWIPE_REST_S = 1.0  # the next one counts this long after
SWIPE_TURN_DEG = 90.0
# Downwards (the take `swipe-down`): from the upper half of the picture to near its edge, where the hand is often lost.
SWIPE_DOWN_FAR = 0.4
SWIPE_DOWN_S = 0.5
SWIPE_DOWN_GAP_S = 0.45
SWIPE_DOWN_FROM = -0.05  # it begins no lower than this, from the middle of the picture
SWIPE_DOWN_LEVEL = 0.35  # at most this much across for each bit down
# Practice (practice.py): a round is done when it is let go this near the ghost: cm, degrees, share of size.
WORKSHOP_MATCH = (2.0, 10.0, 0.12)
WORKSHOP_ROUNDS = 12
WORKSHOP_DROPPED_S = 0.7  # taken again this soon after letting go: the hold broke
WORKSHOP_NOTICE_S = 2.5  # how long the words stay that say what a key did
WORKSHOP_READ_S = 0.05  # and so much longer for each letter
WORKSHOP_TOUCH_CM = 1.5  # a hand this close beside the model, as seen on the screen, is on it
# and a pinch this close takes it. In the take `second` 9 of 11 pinches beside the model were 2.5 to 8 cm
# off it, and most of them went on to tilt the hand by 45 to 110 degrees: they were meant to hold it.
WORKSHOP_NEAR_CM = 8.0
# One hand moves the model by a point this far from its palm's centre to its wrist, and turns it by its
# palm. Over the 242 wrist turns of `second`, `third` and `fourth` the fingertips moved 6.1 cm, the palm
# 4.2 and the wrist 2.9 (medians): the hand turns about its wrist. Further out the point shakes more.
WORKSHOP_ARM = 0.75
# Opening the fingers turned the palm's reading by 8 degrees (median of the 18 releases of `first`),
# over the four pictures before they read open for two. It takes three now, so a model let go is left as it
# was held this long before.
WORKSHOP_LET_GO_S = 0.17
WORKSHOP_SETTLE_S = 0.12
WORKSHOP_TURN_DEG = 6.0  # a pinch beside the model: degrees of turn for each cm moved
WORKSHOP_MIN_SPAN_CM = 5.0  # both hands closer than this in the scene do not resize or turn
WORKSHOP_SCALE = (0.3, 4.0)
# How far the model's middle may go from the scene's, where the screen shows 30 across and 19 up. A
# model grown larger may go further across and up by as much, so that any part of it can be looked at.
# At (18, 11) it was stopped for 15 of the 86 seconds of holding in `first` and `second`.
WORKSHOP_BOUNDS_CM = (24.0, 15.0, 40.0)
# Pulled apart: thumb and middle finger together with the index finger held clear of them, by this much and at least
# this far from the thumb. Over 13 minutes of holding in the takes it came up 5 times, never by a hand that then
# moved; of his scrolling pinches in `accept_scroll` it catches three in five, the index being nearly closed in
# the rest. One hand going up, or two going apart, by WORKSHOP_APART_CM in the scene opens the model fully.
WORKSHOP_PULL_INDEX = 0.25
WORKSHOP_PULL_CLEAR = 0.10
WORKSHOP_APART_CM = 12.0
WORKSHOP_APART_SHRINK = 0.32
WORKSHOP_APART_S = 0.8  # by itself, with the key
# Nearly together is together. Past WORKSHOP_PARTS_APART a hand takes the part it is on, not the whole.
WORKSHOP_TOGETHER = 0.06
WORKSHOP_PARTS_APART = 0.2
WORKSHOP_SEAT_CM = 3.0  # a part let go this near its place goes back into it
# A second pinch this soon after a part was taken: both hands were meant for the whole model.
WORKSHOP_BOTH_S = 0.4
# A part slides off the whole model along its own way, and over this much more it comes free into the hand.
WORKSHOP_CLEAR_CM = 2.0
# A hand on a wheel of the engine: the way it goes in its first bit says whether it slides the wheel off or turns it.
# Looked at from within about 45 degrees of its axle it is turned by going round, else by rolling its near side.
WORKSHOP_DECIDE_CM = 1.0
WORKSHOP_ROUND = 0.7
# The cut (cutaway.py) goes along another way of the model once the palm faces it this much more (a share of 1).
CUT_SWITCH = 0.15
# The build (challenge.py): how much of the model is in pieces, and how they lie: the model this large in the middle,
# and parts up to so far out, so far from each other, none within the last pair of the middle. A long part lies smaller.
BUILD_LEVELS = {"easy": 0.2, "medium": 0.5, "hard": 1.0}
BUILD_SCALE = 0.55
BUILD_TURN_DEG = (14.0, -24.0)
BUILD_SLOTS_CM = (25.0, 14.5), (7.1, 5.8), (9.5, 8.0)
BUILD_PIECE_SCALE = 5.5  # cm from its middle, at the model's own size
BUILD_APART_S = 0.06  # one after another
BUILD_FLY_S = 0.7
# The workshop tells Ruby that it is there this often (workshop_ruby.py); she takes 2 s of silence for gone.
WORKSHOP_TELL_S = 0.5
# A 3D file of his own (model_file.py): made this long at its longest. At most so many triangles, as it is read and its
# edges found while he waits, and so many parts, as each is drawn on its own.
MODEL_SIZE_CM = 24.0
MODEL_MOST_TRIANGLES = 600_000
MODEL_MOST_PARTS = 60
# Running by itself, in turns a minute: slow, as it is to be looked at. It speeds up and dies away over ENGINE_EASE_S.
ENGINE_RPM = 30.0
ENGINE_RPM_STEP = 1.6
ENGINE_RPM_LIMITS = (8.0, 130.0)
ENGINE_EASE_S = 0.9
ENGINE_GLOW = 3.0  # how much brighter a piston is as its mixture is lit, against one that is held
# A throw: let go while turning faster than this. The spin fades to a third in WORKSHOP_SPIN_S.
WORKSHOP_THROW_DEG_S = 60.0
WORKSHOP_SPIN_S = 2.0
WORKSHOP_MAX_SPIN_DEG_S = 540.0
# Two quick pinches in place put the model back.
WORKSHOP_TAP_S = 0.3
WORKSHOP_TAP_PAIR_S = 0.6
WORKSHOP_TAP_CM = 1.5
WORKSHOP_RESET_S = 0.5
# The electronics bench. Holes are 1.2 cm apart there. A pinch takes what is this near, in cm on the screen's plane: a
# hand
# is drawn to about 0.4 cm while it moves slowly (docs/experiments/2026-12-16-workshop-feel.md), and closing it moves
# it more.
CIRCUIT_TAKE_CM = 1.6
CIRCUIT_STICK = 0.2  # of the space between holes: a leg goes to another one when that is nearer by this much
CIRCUIT_QUARTER_DEG = 50.0  # a wrist turned this far turns the part in it a quarter
CIRCUIT_AIM_CM = 0.6  # a hand that has moved this far on the screen carries what it pinched
CIRCUIT_TWIST_DEG = 12.0  # a wrist turned this far, in place, turns the dial it has
CIRCUIT_TURN_DEG = 270.0  # of a dial, from one end to the other
CIRCUIT_HOLD_CM = 3.0  # an open hand this near a sensor, on the screen, shades or warms it
SONAR_HAND_CM = 30.0  # an open hand this near in front of a distance sensor, on the screen, is what it sees
CIRCUIT_PRESS_S = 1.0  # a button that Ruby presses
CIRCUIT_SLOW = 0.05  # slow motion, of the real speed
CIRCUIT_REWIND_S = 5.0
CIRCUIT_LIT_A = 0.0005  # an LED with more than this through it is seen to be lit, when its blinks are counted
# One hand reaches the whole bench (reach.py). In five takes a still or careful hand went at up to 5 cm/s, the middle
# of all holding, and one on its way at 10 to 30.
REACH_GAIN = 2.0  # the screen goes this many times as far as the hand
REACH_MIDDLE_CM = (0.0, -2.0)  # the hand that is at the middle of the screen; in the takes the two kept about this
REACH_SLOW_CM_S = 5.0  # up to this it goes as the hand does
REACH_FAST_CM_S = 16.0  # and from this the whole of REACH_GAIN
REACH_OFF_CM = 3.0  # the most that slow moves put it off its place
REACH_HOME_CM = 4.0  # a quick hand makes up for that over about this much of its way
REACH_SPEED_S = 0.08
REACH_KEEP_S = 1.5  # a hand not seen for this long begins anew, where it is
REACH_LIMITS_CM = ((-29.0, -18.0), (29.0, 18.0))  # the screen
REACH_SLACK_CM = 0.08  # a still hand trembles by 0.03, at times 0.1: it is followed from this far behind
# The view of the bench (table_view.py).
CIRCUIT_ZOOM_CM = 8.0  # thumb and middle finger together, and up by this much: 2.7 times as large
CIRCUIT_ZOOM_SLACK = 0.05  # of that, before it begins
CIRCUIT_ZOOM_MOST = 3.2  # times the whole table
CIRCUIT_ZOOM_SAID = 1.6  # "zoom in"
FLOOR_TAKE_CM = 2.0  # from a hand to the edge of what it takes in the robot's room, on the screen
FLOOR_FOLLOW_S = 0.35  # the view goes after the robot over about this long
CIRCUIT_VIEW_S = 0.07  # it goes after the hands over about this long
CIRCUIT_EASE_S = 0.05  # a part follows its hole, or falls into it, over about this long
