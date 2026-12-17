"""Replay independent frame marks through the event scorer without changing source labels."""

from fractions import Fraction

from . import benchmark_review, source_clock
from .labels import digest, require
from .score import score

MARKS = ("onset", "down", "until")


def instant(clock, index, end):
    """Keep exact PTS. Choose the last integer ms that still selects this frame."""
    require(type(index) is int and 0 <= index <= end["index"], "invalid source frame")
    terminal = index == end["index"]
    pts = end["pts"] if terminal else clock["pts"][index]
    ms = end["ms"] if terminal else int(1000 * Fraction(clock["time_base"]) * pts)
    require(source_clock.boundary(clock, ms)["index"] == index,
            "frame cannot be represented by the millisecond scorer")
    return dict(index=index, pts=pts, ms=ms, exclusive_clip_end=terminal)


def replay(clip, at):
    """Run one synthetic alert on a one-event draft. This does not measure detection."""
    event, = clip["events"]
    labels = dict(format="windows-v1", clips=[dict(clip, review="draft")])
    window = {k:clip[k] for k in ("id", "camera", "begin_ms", "end_ms")}
    window["alerts"] = [dict(person=event["person"], at_ms=at)]
    run = dict(format="alerts-v1", labels_sha256=digest(labels),
               model_version="synthetic-frame-review-01", windows=[window])
    result, = score(labels, run, allow_drafts=True)["windows"]
    return dict(at_ms=at, caught=len(result["hits"]), missed=len(result["misses"]),
                false=len(result["false"]),
                latency_ms=result["hits"][0]["latency_ms"] if result["hits"] else None)


def check_marks(clip, clock, end, marks):
    times = {key:instant(clock, marks[key], end) for key in MARKS}
    # The review records one interval, not a person's identity or a diagnosis.
    event = dict(person="review-subject", kind="incident",
                 **{key+"_ms":times[key]["ms"] for key in MARKS})
    draft = dict(clip, kind="event", review="draft", events=[event])
    lo, down, hi = [event[k+"_ms"] for k in MARKS]
    trials = {}
    for name, at in (("before", lo-1), ("onset", lo), ("down", down),
                     ("last_included_ms", hi-1), ("until", hi)):
        if not clip["begin_ms"] <= at < clip["end_ms"]:
            continue
        result = replay(draft, at)
        hit = int(lo <= at < hi)
        require((result["caught"], result["missed"], result["false"], result["latency_ms"]) ==
                (hit, 1-hit, 1-hit, at-lo if hit else None), "review replay failed")
        trials[name] = result
    return dict(marks=times, scripted=trials)


def audit(root, windows, report, response):
    """Use a freshly verified benchmark report. Omit undecided windows from review scoring."""
    require(digest(windows) == report["inventory"]["windows_sha256"], "stale labels")
    comparison = benchmark_review.compare(report, response)
    sources = {clip["id"]:clip for clip in windows["clips"]}
    rows = benchmark_review.selection(report)
    for result, row in zip(comparison, rows, strict=True):
        clip = sources[row["id"]]
        result.update(camera=clip["camera"], time_base=row["time_base"], synthetic=None)
        if result["supplied"] is None:
            continue
        clock = source_clock.probe(root/clip["file"])
        require(clock["time_base"] == row["time_base"] and
                source_clock.boundary(clock, clip["end_ms"]) == row["end"], "changed source clock")
        data = check_marks(clip, clock, row["end"], result["supplied"])
        if result["expected"] is not None:
            # Identical input time, two independent reference timelines.
            data["original_at_review_down"] = replay(clip, data["marks"]["down"]["ms"])
            data["original_at_review_onset"] = replay(clip, data["marks"]["onset"]["ms"])
            data["offset_ticks"] = {k:data["marks"][k]["pts"] - row["events"][0][k]["pts"]
                                    if None not in (data["marks"][k]["pts"], row["events"][0][k]["pts"])
                                    else None for k in MARKS}
        result["synthetic"] = data
    return dict(format="frame-audit-01", response_sha256=digest(response), reference=response["reference"],
                all_agree=all(r["agrees"] is True for r in comparison),
                disputed=[r["id"] for r in comparison if r["agrees"] is False],
                unresolved=[r["id"] for r in comparison if r["agrees"] is None],
                comparisons=comparison)


def resolve_normal(windows, review, decision, clock):
    """Replace an unclear normal draft with a narrower, explicitly reviewed interval."""
    require(decision["decision"] == "no_incident" and
            decision["response_sha256"] == review["response_sha256"] and
            decision["windows_sha256"] == digest(windows), "stale or invalid normal review")
    key = decision["clip"]
    require(key in review["unresolved"], "expected an unresolved review")
    clip, = [c for c in windows["clips"] if c["id"] == key]
    require(clip["split"] == "development" and clip["kind"] == "normal"
            and clip["review"] == "draft" and not clip["events"]
            and clip["sha256"] == decision["sha256"] and clip["camera"] == decision["camera"]
            and clock["time_base"] == decision["time_base"], "wrong source or review state")
    a, b = decision["begin_ms"], decision["end_ms"]
    require(type(a) is int and type(b) is int and clip["begin_ms"] <= a < b <= clip["end_ms"],
            "outside original interval")
    first, stop = [source_clock.boundary(clock, t)["index"] for t in (a, b)]
    require(first < stop and (first, stop) == (decision["first"], decision["stop"])
            and digest(clock["pts"][first:stop]) == decision["pts_sha256"],
            "normal review frame mismatch")
    shown = decision["preview_frames"]
    require(isinstance(shown, list) and shown and all(type(i) is int for i in shown)
            and shown == sorted(set(shown)) and (shown[0], shown[-1]) == (first, stop-1),
            "review extends beyond displayed frames")
    confirmed = dict(clip, begin_ms=a, end_ms=b, review="confirmed", note=decision["note"])
    revised = dict(windows, clips=[confirmed if c["id"] == key else c for c in windows["clips"]])
    remaining = [k for k in review["unresolved"] if k != key]
    updated = dict(review, unresolved=remaining, normal_confirmation=decision,
                   all_agree=not remaining and not review["disputed"])
    return revised, updated
