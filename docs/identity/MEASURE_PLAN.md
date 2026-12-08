# Measuring the body: one method from the best practices (owner, 8 December 2026)

The first scan (I2, `body_scan.py`) measured each part close up and added the height up across
three pictures. On 8 December its two cameras disagreed on his height by 11%, a thigh came out
48 cm wide, a foot 10 cm long. The research the owner asked for (summarised at the end) shows what
accurate systems do instead. This plan combines those practices for the cameras on one Mac.

## What the accurate systems have in common

1. **The whole body in each picture,** from 2-3 m, so the height sets the scale inside that one
   picture. No chain across pictures.
2. **A front view and a side view.** Widths come from the front, depths from the side.
3. **A set pose and tight clothes.** Arms away from the body, feet apart, so no outline merges with
   another; loose clothes inflate every width.
4. **A 3D body model fitted to the outlines.** Circumferences are read off the fitted body, not
   guessed from one width and one depth.
5. **Checked against a tape measure** on real people before anyone trusts the numbers.

## The combined method

### M1. One camera that sees the whole body

Revised by the owner on 8 December 2026: the Mac's camera sits on the desk and cannot see him from
head to toe; only the Kreo can. So the Kreo takes both views, the front and then, after he turns,
the side. The Mac's camera only checks his face, and names the Kreo's body through the one-person
link (docs/identity/PLAN.md) when the Kreo is too far away to see his face itself.

- **The Kreo turned on its side** (portrait), 1.5-2 m away at waist height: a tall picture holds
  him head to toe much closer than a wide one. The scan turns its frames upright in software;
  the cursor never uses a turned camera. While the Kreo has gesture control its picture is the
  small cursor one, so Ruby asks for gesture control to go to the Mac's camera first.
- With only the Mac's camera connected, it is used, and Ruby says it has to see his feet.
- Ruby guides him into place: "Kreo can't see your feet. Step back, or lower it, keeping it level."
- The front and side views must agree on the shoulders' and hips' heights above the soles within
  2%, or he or the camera moved between them and the side is taken again.

### M2. The scale inside each picture

- His told height, 178 cm, against the top of his head and his soles **in the same picture**.
  Each picture sets its own scale.
- The printed marker (`scale.py`) stays as a check for someone whose height is not known.
- A camera that is tilted is caught by his own body: a standing person's vertical line through
  head and ankles should be upright in the picture.

### M3. A set pose, said and checked

- **One pose for both views:** A-pose, arms about 30 degrees from the body, feet hip-width apart,
  looking ahead. He keeps it as he turns; from the side the arms lie in the plane of the body and
  cover no depth.
- Ruby checks the pose from the joints before counting a reading, as the arm step does now.
- He is asked for close-fitting clothes; what he wore is noted with the scan.

### M4. Many frames, still ones

- Readings only while he is still; the middle of at least 30 frames; the spread kept with each
  size. Unchanged from the first scan.

### M5. Two kinds of size

- **Read off the picture (now):** height, shoulder and hip widths, arm span, arm and leg lengths,
  hand and foot lengths, widths and depths at anatomical lines (the chest line at the armpits,
  the waist at its narrowest, the hips at their widest), each found on the outline itself rather
  than at a fixed fraction of the torso.
- **From a fitted 3D body (later, M8):** circumferences. Until then they are the ellipse estimate,
  marked as estimates.

### M6. The tape measure, once

Ruby asks for a tape measurement of each size once, said aloud ("waist 86 centimetres") and kept
with his profile. Every scan is then compared with it, size by size. A camera size is trusted
only where it lands within its target:

| Size | Target |
| --- | --- |
| Height, lengths | 1% |
| Widths, depths | 1 cm |
| Waist, hips, chest | 2 cm (the ISO 20685 range for scanners is 0.3-2.2 cm) |

A size outside its target is saved as "doubtful", not as a measurement, and never used by the
medical layer. This is the AGENTS.md evidence rule applied to the body.

### M7. Sense checks before saving

- Human ranges: no thigh wider than the hips, no foot under 20 cm for an adult, arm span within
  5% of the height, and so on. A size outside them is doubtful.
- Two scans on the same day must agree with each other: the repeat error is reported, so a change
  later is only called a change when it is bigger than that.

### M8. A 3D body fitted to the two outlines (later)

The step that brings photo systems to 2-3 cm. A statistical body model is fitted on the Mac to
the front and side outlines and the height; circumferences are measured around the fitted body.
Pictures never leave the Mac. The common model (SMPL) is free for personal use only, so this
needs the owner's decision on licence before it is built.

## Owner's decisions (8 December 2026)

- The Kreo is turned on its side and placed 1.5-2 m away, at waist height, for a scan. It alone
  takes the pictures; the Mac's camera on the desk cannot see his feet (revised the same day).
- He takes one set of tape measurements and tells them to Ruby.
- SMPL is acceptable for personal use (S5), built only if S3 shows it is needed.

## Phases

1. **S1** Framing for the full body on each camera, the turned Kreo, the in-picture scale and the
   two-camera agreement check. Replaces the chain. (M1, M2)
2. **S2** The set poses and the anatomical lines. (M3, M5)
3. **S3** The tape measure by voice, the comparison, doubtful sizes, sense checks. (M6, M7)
4. **S4** Repeat scans and change over time.
5. **S5** The fitted 3D body, if S3 shows the ellipse misses its target. (M8)

Each phase is kept only if its scans, compared with the tape, beat the phase before.

### Built (8 December 2026)

S1-S3 are built and tested on a drawn body of known sizes (`tests/drawn_body.py`), where every
size comes out within 0.5 cm. They have not yet been compared with his tape on a real scan; that
comparison decides whether they are kept.

- `body_measure.py`: the scale from the told height inside each picture; the A-pose, feet apart
  and an upright body checked from the joints; widths at lines found on the outline; the side's
  depth at every centimetre of height; head, neck and foot from the side.
- `watch_camera.py` and `app.py`: a watching camera that shows no upright body for SCAN_TURN_S is
  tried turned a quarter each way, and set back when the scan ends.
- `body_scan.py`: the Kreo alone, the front then the side; the marker first for someone whose
  height is not known. (Replaced 8 December by docs/identity/SCAN_SOP.md: each size its own job, two
  passes, and the views no longer compared, docs/experiments/2026-12-08-scan-view-agreement.md.)
  "Ruby, stop" or "Ruby, wait" keeps her advice back for SCAN_HUSH_S while it goes on measuring,
  and new advice waits at least SCAN_SAY_S (10 s).
- `body_check.py`, `identity_ask.told_tape`, `body_profile.tell_tape`: the tape by voice, adult
  ranges, the tape comparison (TAPE_ROUND_CM), doubtful sizes kept as `doubtful_<size>_cm`. A scan
  replaces the last scan's sizes instead of averaging with them. The 1% and 1 cm targets for
  lengths and widths are not checked yet: he tapes circumferences.

## The research behind it (8 December 2026)

- Two-photo apps (3DLOOK, Bodygram) fit a body model to front and side outlines with the height;
  3DLOOK reports 1.5-2 cm, not independently validated. A published front-and-side method
  averages about 2.8-2.9 cm.
- Phone scans that build a 3D body (Prism, PolyCam): waist and hips comparable to an expert with
  a tape; circumferences within 1.5% of a commercial scanner.
- Depth cameras (Kinect): waist off by 2-7 cm in studies. Laser scanners agree with the tape;
  ISO 20685 allows 0.3-2.2 cm, which most scanners meet only with repeated scans.
- Single-camera pose pipelines like ours: 1-5% on the waist in small studies; loose clothes inflate
  it; joint angles are more reliable than sizes.
- A trained person with a tape is off by 1-3 cm.
