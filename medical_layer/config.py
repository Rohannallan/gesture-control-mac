"""Offline evaluation conventions. No live decision thresholds."""

from typing import NamedTuple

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

# Offline controlled floor grid, 6 x 4 m, 640 x 360 views. See results/11-floor.md.
# The acceptance bounds are provisional and do not establish deployment accuracy.
FLOOR_CHECKS = 3
FLOOR_CHECK_SPREAD = 0.05       # check triangle area relative to fitted footprint
FLOOR_ERROR_M = 0.05
FLOOR_ERROR_PX = 4.0

# MOT17-controlled local brightness offsets in results/11-floor.md. These
# describe pixel patterns only and never clear a region awaiting review.
LIGHT_TILE_SUPPORT = 0.90
LIGHT_RESIDUAL = 6              # max deviation per BGR channel from a uniform step
LIGHT_TEXTURE = 12.0            # minimum grayscale standard deviation in both patches
# Lower contrast structural change on MOT17. Keep the coherent area test.
FAINT_CHANNEL = 10

# Offline setup shortlist on the paired living-room replay. See results/12-setup.md.
SETUP_WINDOW_NS = 1_000_000_000
SETUP_MIN_STABLE = 0.50          # fraction of unchanged tiles across the entire window
# Compare well-spread matches to the ORIGINAL setup, never to the previous frame.
SETUP_SUPPORT = 20
SETUP_FIXED_FRACTION = 0.70
# Sparse fixed floor patch verification at the original resolution, MOT17
# and controlled camera renewals. No metric scale is inferred from these values.
SETUP_RADIUS = 10
SETUP_SEARCH = 8
SETUP_MIN_CORRELATION = 0.90
SETUP_PEAK_MARGIN = 0.08
SETUP_PATCH_SHIFT = 1.5
SETUP_TEXTURE = 12.0          # minimum patch contrast, see real pavement failures

# A4 setup target, projective tests on MOT17 backgrounds. See results/13-guided.md.
TAG_MIN_EDGE = 18               # source pixels across a seven-module square
TAG_APPROX = 0.025              # quadrilateral simplification relative to perimeter
TAG_CONTRAST = 55               # min intensity range of sampled cells
TAG_STEP = 0.5                  # threshold between dark and light cells
TARGET_PRINT_ERROR_MM = 1.0     # verify both axes after printing


class SurfaceLimits(NamedTuple):
    seed: float
    edge: int
    chroma: int
    shade: int
    step: int = 5
    area: float = 0.025


# Bottom-connected appearance proposals at 320 x 180. Provisional on MOT17-02,
# MOT17-10 and the two gym drafts. See results/13-guided.md.
SURFACE_DEFAULT = SurfaceLimits(seed=0.78, edge=18, chroma=15, shade=24)
# Offline comparison only. Better on the original gym, failed in rain (results/14-surface.md).
SURFACE_TRIAL = SurfaceLimits(seed=0.70, edge=15, chroma=4, shade=32)
SURFACE_START = 0.35
SURFACE_MAX_AREA = 0.60
SURFACE_SIDE = 0.20             # withhold isolated side strips on letterboxed footage

# Repeated patches only. The overhead gym and rainy CCTV samples need smaller
# components. MOT17 controlled changes, including 7-level steps, in results/15-temporal.md.
SURFACE_REPEATED = SurfaceLimits(seed=SURFACE_DEFAULT.seed, edge=15, chroma=8,
                                 shade=32, step=3, area=0.01)
SURFACE_LUMA_CHANGE = 6       # veto coherent grayscale differences above this value
SURFACE_MARGIN = 2            # extra cells around a coherent change at 320 x 180

# Phase 0 collection targets from BUILD_PLAN.md sections 0.1 and 0.3.
# Counts alone never establish unique incidents, complete labels or deployment readiness.
FOUNDATION_TARGETS = {"events": 30, "falls": 100, "normal_ms": 20*60*60*1000, "people_frames": 2000}

# Offline two-view review, 14 Dec home development take. See results/18-room-scan.md.
ROOM_HZ = 10                 # compare appearance over roughly one review interval
ROOM_REFERENCE_TICK = 36     # same 3.6 s setup picture as result 17, not known empty

# Offline complementary patch test on development video only, see result 19.
# Keep default colour tolerances but use the smaller repeated-patch footprint.
SURFACE_COMPLEMENT = SURFACE_DEFAULT._replace(step=SURFACE_REPEATED.step, area=SURFACE_REPEATED.area)

# Offline auto-setup, 14 Dec paired home take and JPEG 93-95 repeats.
# See result 20. Tiny frame differences can also occur in a genuinely still scene.
REPEAT_GRID = (40, 24)
REPEAT_MEAN = 0.24
REPEAT_PEAK = 2
# JPEG repeats averaged at most 0.54 levels on the 320 x 180 samples.
# Check at both sizes so genuine low-amplitude texture changes survive.
REPEAT_DETAIL_MEAN = 0.75

# Diagnostic component screen, result 21. Selected from 14 Dec home drafts,
# before checking performance on public held-out clips. No physical scale.
SURFACE_MIN_ASPECT = 0.5       # width over height, discard narrow upright strips
# One bottom row can be contaminated by resampling (overhead plaza, result 21).
# Allow for the blur radius, gradient and erosion before testing edge contact.
SURFACE_BLUR_SIZE = 5
SURFACE_CONTACT_ROWS = 1 + SURFACE_BLUR_SIZE//2 + 2*(SURFACE_REPEATED.step//2)
SURFACE_CONTACT_CELLS = 5      # several contacts rather than a single pixel

# Offline boundary recovery on the 14 Dec fixed home recording, result 22.
# A full 3x3 patch anchors a short path over smooth, repeatedly clear cells.
BOUNDARY_STEPS = 5
BOUNDARY_CONTRAST = 6

# Local surface drafts from reviewed points, 14 Dec lower view, frame 2207.
# See result 23. Limits in 320 x 180 cells and 8-bit Lab units.
LOCAL_RADIUS = 16
LOCAL_SHADE = 10
LOCAL_CHROMA = 6
LOCAL_EDGE = 15
# Result 23. The 14 Dec cameras normally initialise in 3.8 to 4.3 seconds.
# Try regional setup only after one full reference interval without an anchor.
REGIONAL_WAIT_NS = MAX_REFERENCE_US * 1000
# Gym equipment crossed a marked floor edge at 10. Development-only comparison in result 23.
EQUIPMENT_SHADE = 6

# First people network, provisional. Checked only on COCO val2017 and eight draft
# frames. See results/27-first-people-network.md. No live decision uses these.
PERSON_SCORE = 0.30             # centre score needed to report a person
PERSON_NMS = 0.60               # overlap above which the weaker box is a duplicate
