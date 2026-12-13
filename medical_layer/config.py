"""Offline evaluation conventions. No live decision thresholds."""

# Provisional box overlap rule checked on incident-gym-floor and
# incident-collapse-helpers in docs/medical_layer/results/03-box-scores.md.
BOX_IOU = 0.50

# Provisional offline refresh checks only. MOT17-04 (256–298, 421–456),
# incident-gym-floor and controlled shifts. See results/08-changes.md.
CHANGE_CHANNEL = 20               # 8-bit channel units after smoothing
REGION_CHANGED = 0.10             # fraction of region pixels beyond CHANGE_CHANNEL
VIEW_CHANGED = 0.40               # fraction of thumbnail pixels beyond CHANGE_CHANNEL
MAX_SHIFT = 0.50                  # displacement in the 320 x 180 alignment image
MIN_ALIGNMENT = 0.30              # phase correlation response, not a probability
MAX_BRIGHTNESS_OFFSET = 32        # maximum compensable global luminance change
MATCH_FRAMES = 3                  # consecutive looks before reporting a visual return
MAX_GAP_US = 250_000              # simulated dropout budget, not a deployment target
MAX_REFERENCE_US = 5_000_000      # force a fresh review even on a quiet scene
# A 6 x 14 simulated change on MOT17-04 was missed at 6.25% of the region.
# A solid 5 x 5 core survives the smoothing step, unlike isolated pixel noise.
CHANGE_CORE_PX = 5

# Multi-camera offline trial, 09 Dec paired take and injected shifts / gaps.
# See results/09-multicamera.md. Corrections are diagnostic, not spatial calibration.
MAX_REALIGN_PX = 4.0            # in the 320 x 180 reference image
ALIGNMENT_SUPPORT = 0.75       # fraction of the 48 tiles agreeing after translation
MAX_TILE_DIFFERENCE = 0.20     # fraction changed per tile for global alignment support
# Sparse alignment fallback after low phase response on the paired home recording.
ANCHORS = 300
ANCHOR_QUALITY = 0.002
ANCHOR_SPACING = 5
ANCHOR_ERROR = 12.0
ANCHOR_TOLERANCE = 0.55
ANCHOR_COUNT = 20
ANCHOR_QUADRANTS = 3

# See results/10-reliability.md. Paired living-room take and injected shifts,
# rotations and zooms. Confirm geometry even when phase reports no translation.
VERIFY_VIEW_FRACTION = 0.02
FLOW_WINDOW = 11
ANCHOR_TRIM = 2
ANCHOR_SPAN = 0.35            # fraction of each axis covered by stationary points

# Offline overlap screening on 1280x720 image pairs from 09 Dec and warped MOT17.
# See results/10-reliability.md. Never use this screen to project map labels.
PAIR_CONTRAST = 0.015
PAIR_RATIO = 0.80
PAIR_ERROR_PX = 4.0
PAIR_SUPPORT = 8
PAIR_AREA = 0.03                # minimum convex hull fraction in BOTH images
