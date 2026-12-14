# Level 1 · Mapping a changing place

13 December 2026 · Design for owner review · [Build plan](BUILD_PLAN.md#phase-5-the-place-about-3-weeks)

**Agreed direction.** Map visible surroundings as they change, including in a busy hospital,
street, gym or office. Keep the first version efficient and accurate at category level.
Individual object identity, parts and physical relationships belong to later levels.

**Proposed first decision.** Use the same category meanings across places. Where a distinction
matters to the incident report, teach the category directly. A trolley can be distinguished from
a wheelchair without knowing which trolley it is. Keep the site name, room, corridor, lane and
rest zones in a separate, human-confirmed location map. A bed can move while the ward name stays
the same. A mat can move outside a designated exercise area.

## Proposed category library

Each row groups related labels for discussion. Only the first test set below goes into the first
annotation trial. A category describes what is visible. Whether a passage is blocked or a person
tripped is a separate question.

| Family | Candidate categories | Distinction to preserve |
|---|---|---|
| Surfaces and level changes | Indoor floor, pavement, road, grass, mat, steps, ramp, kerb | A mat has its own visible edge. Leave the surface beneath it unobserved. |
| Structure and access | Wall, door, window, column, railing, barrier, partition | A door opening can reveal a new area. An opening has no door pixels where the view is clear. |
| Furniture and support | Chair, bench, sofa, bed, table or desk, cabinet or shelf | A bench stays a bench in a park, gym or corridor. |
| Care and mobility | Wheelchair, walker, stretcher, trolley, IV stand | A seated person and a wheelchair can be visible together. Label their visible parts separately. |
| Equipment and loose items | Exercise equipment, other equipment, bag, box, cable | A weight rack is exercise equipment. Individual plates and handles need no separate IDs. |
| Vehicles and street features | Motor vehicle, motorcycle, bicycle, pole, street light, tree, sign | Road and pavement remain distinct even when vehicles temporarily cover them. |
| Potential false detections | Mirror, screen, poster or billboard, mannequin | Mark only verified reflective or display surfaces. A real person can stand in front of them. |

**First test set for discussion.** Start with floor, mat, exercise equipment, chair, bed, trolley,
mirror and screen. Include a separate person mask and an unknown value. Start outdoors with
pavement, road, kerb and motor vehicle when suitable labels are available. The unreviewed library
is a list of candidates. Add a class to evaluation only after reviewing examples and common
confusions with the owner. Keep the [original gym labels](results/06-categories.md) under their
original names and version.

### How to label a pixel

1. Label the frontmost visible surface. Mark a real person in front of a mirror as a person.
   Where the reflection is established, mark the mirror. Leave ambiguous regions unknown.
2. Distinguish an unreviewed training pixel from a reviewed region the camera cannot resolve.
   Exclude unreviewed pixels from accuracy scores. Measure how often the system abstains on
   reviewed, recognisable regions and how often it makes claims about unresolved ones.
3. Record the camera, view version, source time, category version and source of each update.
   A category can recur in many regions. Level 1 makes no claim that two regions are the same
   object. Keep boundaries, observed changes and uncertainty available for later analysis.

## Environmental conditions

**Owner decision, 13 December 2026.** Level 1 records changing conditions separately from
the category underneath. A floor can have a visible patch, scattered items and glare at once.
When a patch disappears behind people, the floor category can remain in the historical map.
Current knowledge of that patch expires until the relevant area is visible and checked again.

**Proposed observation rules.** A condition belongs to a region of one camera view over time.
Keep the supporting frame and time, extent, evidence source and version, last verified time
and the reason for uncertainty. Multiple conditions can overlap. Each can change independently.
Connect a condition to an incident only with its source time and location. A condition alone
never establishes why someone fell or triggers an external alert.

| Condition to investigate | Evidence to label | Common mistake to test |
|---|---|---|
| Reduced visibility | View blocked, glare, darkness or blur, with the affected region | Treating an obscured camera view as an obstructed walkway |
| Visible surface change | A patch or liquid-like appearance on a surface | Calling glare a spill, or inferring slipperiness from appearance |
| Scattered items or possible obstruction | Items visible in a confirmed walking or access zone | Concluding a route is impassable from image overlap |
| Open door or exposed edge | Visible door position, opening or boundary of a level change | Assuming what lies outside the view |
| Possible surface damage | Visible crack, gap or broken surface | Confusing a seam, shadow or painted line with damage |
| Smoke-like or flame-like appearance | Affected region and the visible change over time | Treating steam, glare or screen imagery as a confirmed fire |

These are separate evaluation candidates. Only camera visibility has an initial draft example.
Each candidate needs representative positives and lookalikes. Measure false indications,
misses, time to first observation and time to correct or withdraw a stale claim per condition.
No other condition has been validated.

**What happens during a gap?**

1. When visible evidence supports a condition, record it as observed with its timestamp.
2. If visibility becomes insufficient, make the current assessment unavailable immediately.
   Keep the prior observation dated. Never infer that the condition persisted or cleared.
3. When the region is visible again, check the condition independently. If it is no longer
   visible, record the first verified absence. The actual change time inside the gap is unknown.
4. If the person went down during the gap, preserve that gap in the incident report. A later
   observation cannot supply the missing evidence.

In the [first visibility review](results/07-visibility.md), a pedestrian and bag obscure a small
region of a cone. The test separates the camera's ability to see the area from whether a person
could walk through it. There is no path assessment in that footage.

## One site with simultaneous cameras

Keep a separate map per camera. Each view has its own reference image, exposure, coordinates,
region IDs and update history. At each check, use the latest available frame for that camera.
A disconnected or shifted camera must re-establish its reference independently. Never project
its old labels into the new view. A healthy camera in another room cannot fill a gap here.

For an incident, preserve what each camera could show at the requested time, including the
source timestamp, view version and any missing or stale observations. Later updates must leave
that snapshot intact. Share a timeline only where the clock relationship is known. The first
[paired replay](results/09-multicamera.md) uses one recorder's clock.

Later, calibrate overlapping views to the same floor and verify that observations refer to
the same subject before combining evidence or deduplicating incidents. Retain each source.
A changed region alone establishes neither involvement nor cause and cannot trigger an alert.

## Updating the live map

Keep three questions separate. What is visible now? What was last verified here, and when?
What could the camera see at the time of the incident?

| Change | Immediate action | When to trust the region again |
|---|---|---|
| People pass in front of the scene | Keep people visible in the people layer. Mark the surface behind them hidden. | Recheck the newly exposed area even if the previous surface was usually fixed. |
| A trolley, chair or mat moves | Invalidate both the newly covered area and the area it vacated. Include edges and nearby context. | Confirm current categories at both locations. Two visible trolley positions alone cannot establish identity. |
| Something changes behind a crowd | Keep its last confirmed location as historical evidence. Mark current contents unknown. | Use a new observation when the view clears. Never carry a previous claim of clear floor across the gap. |
| A camera shifts, zooms, cuts or reconnects | Stop using the old pixel alignment. Begin a new view version. | Refresh the whole view and verify location alignment before reusing zones. |
| Shadows, glare or exposure change | Check whether boundaries or visibility changed. Avoid reporting an object move from brightness alone. | Recheck uncertain areas, widening to the full view when alignment or visibility is unreliable. |
| The scene appears quiet | Reuse recently verified regions while checking for subtle or missed changes. | Revisit regions on a bounded schedule, including changes too slow for motion checks. |
| The camera freezes or compute falls behind | Expire stale claims and process the newest available frame. Preserve people, incident and alert processing. | Verify a fresh view. Never present a frozen map as live. |

**Efficiency proposal.** On each newest available frame, check camera alignment, visibility and
local change cheaply. Refresh affected regions first, including exposed background. Use overlapping
context so a boundary crossing a region edge stays coherent. When changes cover much of the view,
compare the measured cost of many small updates with one full pass. Bound the time any region can
go unchecked. Prioritise the area around an active incident without starving other regions.
If a refresh finishes late, reject updates from an obsolete view or an older observation of the
same region. Measure the refresh budget on the reference device before choosing intervals.

A refreshed region can be visible and verified, hidden, uncertain or stale. Only verified
current observations support a present-tense location claim. Reusing history in an isolated
view requires its original time and source. The live map can change while an incident snapshot
stays tied to its original evidence. Keep continuous video under the existing rolling-buffer policy.

## Worked example · Hospital corridor

Illustrative sequence for review, with no measured performance claim.

| Time | Visible evidence | Appropriate update |
|---|---|---|
| 12:00:00 | Trolley beside the lift, open floor by the doorway | Record each visible region against the confirmed corridor map. |
| 12:00:02 | Passing staff block the lift and doorway | Both regions become hidden. Keep the earlier observations dated. |
| 12:00:04 | A person starts going down near the doorway while the view is blocked | Preserve the visible portion of the event and the gap in evidence. Continue incident handling. |
| 12:00:06 | The crowd clears. A trolley is visible beside the doorway and floor is visible by the lift. | Update both regions. Keep the earlier incident state unchanged. |

**Example report.** A person went down near the corridor doorway. Staff blocked the view of the
doorway during the descent. A trolley was visible there two seconds later. The footage does not
establish when it arrived, whether it was the trolley seen by the lift or whether contact occurred.

## What would establish that Level 1 works?

Compare region updates against full-frame processing on the same recordings and hardware. Use
human-reviewed labels for accuracy. Report by place and separately on held-out cameras.

| Check | What to measure |
|---|---|
| Recognition | Per-category intersection over union, boundary errors, missed labels and confusion between people, floor and equipment |
| Change response | Time from a visible change to invalidating the old claim and to the first correct replacement, including median and 95th percentile |
| Reappearance | Time from the first visible frame after obstruction to the correct update. Report the hidden interval separately. |
| Stability | False changes on unchanged regions, missed slow moves, incorrect reuse after a camera shift and stale claims during outages |
| Live cost | End-to-end latency, memory per camera, full refresh frequency, longest unchecked interval and impact on people tracking and alerts |
| Evidence | Whether a later update changes an earlier report, and whether every reported observation can be traced to its camera and time |

**First experiments.** Replay the two gym views as a stale-map control. Add continuous examples
of a mat or chair moving, a trolley hidden and revealed, a crowd crossing a street, a camera
change and a quiet scene with lighting variation. An unchanged object behind a passer-by is the
control for a real move. Use the same test with an object removed. Discuss category boundaries,
misses and costs with the owner before expanding. No clock rates or accuracy thresholds are set yet.

## Evidence from the second paired replay

The [reliability check](results/10-reliability.md) separates three observations. A region
can differ from its reference now, differ repeatedly, or return to a similar appearance.
An exposed edge starts without history. A return makes no claim about what happened while
the view was covered. A persistent reflection can still mimic a moved object.

A proposed relationship between camera views needs its own checks over time. Retire it
when either view changes or supporting landmarks disappear. Keep independent maps available
where possible. Confirm common floor landmarks before using shared coordinates. The current
offline comparison only tests a possible visual match and cannot transfer any labels.

## Shared floor coverage in the offline lab

The [floor experiment](results/11-floor.md) samples a single level surface in metres.
Give a room one origin and two fixed axes. Register each current view against the same
axes, including views with little or no overlap. Separate rooms and different heights
need separate plans. Never infer a person's floor position from their head or torso.

The local example [plan](../../runs/medical_layer/phase0/floor/plan.json) has the source
take directory name, floor ID, grid width and height in cells, cell size in metres and a
list of views. Each view specifies camera, source image size, epoch, baseline time and
review state. Each fit or check row contains floor x and y in metres followed by image
u and v in pixels on the reference frame. Use at least four well-spread floor landmarks
for fitting and three independent ones inside their boundary for testing. These counts
are provisional for the experiment. Check view and floor errors in both directions.

Use only a reviewed convex patch. Its boundary is the convex hull of the fit points.
Set complete to true only when that boundary really covers the whole camera footprint
on the floor under study. Use partial coverage for irregular boundaries, steps,
obstructions or an incomplete survey. Leave unsupported areas unknown. The measured
grid represents sample centres, so a narrow blind spot between samples can be missed.

The output lists each camera's source frame, time, reference and contributing sample
indices. Floor indices are row-major from zero. The matching tiles list gives each
sample's reference-image tile in the same order. Single and overlap count stable
appearance checks. A changed tile needs review even if its brightness shift is uniform.
Stable appearance cannot prove floor visibility, a clear path or incident coverage.
A missing view cannot establish a blind spot. Calibrate again for a replacement
reference, including the current five-second lab refresh. Continuous deployment will
need independent validation of fixed floor landmarks across routine refreshes.

## Installation and camera changes

**Owner decision, 13 December 2026.** The system tries automatic setup first. A customer
should only need a short guided check when automatic checks cannot settle a question.

1. **Find a suitable view.** Associate each feed with its installation ID. Wait through
   movement, reconnects and obstructions. Select a quiet interval independently per camera.
   Prefer simultaneous observations when available. A busy camera cannot block its neighbours.
2. **Check what is already known.** Reuse a confirmed survey only for the same installation,
   source, resolution and valid reference. At a routine refresh, check the original floor
   landmarks and the wider view. Never treat two similar pictures as a measurement of scale.
3. **Ask only for the missing fact.** For a new room with unknown scale, the proposed
   check asks the installer to identify the shared area and, if needed, show a known-size reference
   lying flat there in both views. The system should find and check points itself. The seven
   points used by the lab are internal tests. Customers should not have to label them.
   A common reference only supports its verified patch. Separate spaces need their own
   spatial evidence. If the check fails, keep the per-camera observations and mark distances
   unknown. Avoid repeatedly prompting when a view is busy or offline.
4. **Preserve earlier evidence.** Give a newly added device its own key and join time.
   A disconnected device stays on the installation list. Removal has an explicit effective
   time. A replacement gets a new key. Revoke an unreliable placement independently and
   never backdate a later confirmation. Treat movement of a laptop lid as a possible view
   change even if its device ID remains unchanged.

The [first offline prototype](results/12-setup.md) selects setup frames, checks candidate
points inside a supplied boundary, tests renewal of an existing survey, and reports the
next action. Automatic floor segmentation, measuring an unknown room from a reference,
cross-computer clock alignment, live discovery and the guided customer interface are open.
The prototype does not infer object identity, incident cause or alert status.

The plan can contain membership intervals in nanoseconds from the recording origin, keyed
by camera. Each pair contains an inclusive join time and an exclusive removal time, or null
for an active camera. A view can carry valid_from_ns and valid_until_ns. A fresh observation
must follow confirmation. The [controlled plan](../../runs/medical_layer/phase0/setup/install.json)
and [timed replay](../../runs/medical_layer/phase0/setup/replay.json) illustrate this.

## Guided fallback and floor distances

The [offline guided check](results/13-guided.md) uses one optional
[A4 sheet](../../runs/medical_layer/phase0/guided/floor-a4.svg) when the automatic checks
cannot establish scale. A draft surface comes from the lower, connected, relatively
smooth part of the image. Changing regions can be excluded. Keep this outline separate
from the confirmed floor. Absence of a proposal means unknown.
The [cross-place comparison](results/14-surface.md) retained the original settings.
A second offline trial recovered more marked gym floor and lost the rainy street
patch. Always report results per place and split, including views with no proposal.

The optional [temporal check](results/15-temporal.md) requires three consecutive
visible proposals after the view settles. It discards prior evidence on translations,
loss of alignment, view changes, expiry and gaps. A current exclusion mask vetoes
covered pixels immediately. A missing result means the check was unavailable.
An empty mask means the check ran and found no supported patch. Neither establishes
that the camera saw no floor. Each view keeps its own evidence and source times.

For a physical trial, print the sheet at actual size on A4. Measure the horizontal
160 mm and vertical 180 mm lines between the centres of their end ticks. A difference
over 1 mm on either axis currently rejects scale. Keep the sheet flat and stationary
on a known level patch in view of both cameras. All seven marks must be clear. The
operator confirms flatness, the two measured lengths and a unique placement. A different
placement needs a different ID. No new recording is required for the simulation.

Four outer marks define the local plane. Three inner marks must agree. The sheet gives
a local measurement only within the rectangle of mark centres on the observed frame.
A marking on a screen or a tilted page could have internally consistent geometry.
The detector cannot verify physical placement. Removing the sheet cannot silently
turn the temporary plane into a room survey.

Use a separately confirmed survey for larger distances. The floor command accepts two
reviewed, stationary points on one plane, including endpoints in separate calibrated
views. A camera must have an active registration at the requested time. Changed,
unavailable, out-of-bounds and unverified endpoints cannot support a measurement.
This gives straight-line separation only. It cannot establish path length, height,
contact, identity or cause.
