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
