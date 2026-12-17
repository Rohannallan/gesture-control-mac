"""Synthetic perception scorer checks. These are never model predictions or confirmed labels."""

from copy import deepcopy

from .frames import validate_frames
from .labels import digest, require
from .score_people import score


def _swap(frames):
    """Swap two tracks once, retaining that permutation within the same shot only."""
    previous = {}
    for i, frame in enumerate(frames):
        key = frame["clip"], frame["camera"]
        names = {d["track"] for d in frame["detections"]}
        shared = sorted(previous.get(key, set()) & names)
        previous[key] = names
        if len(shared) >= 2:
            a, b = shared[:2]
            swap = {a:b, b:a}
            for following in frames[i:]:
                if (following["clip"], following["camera"]) == key:
                    for d in following["detections"]:
                        d["track"] = swap.get(d["track"], d["track"])
            return True
    return False


def controls(windows, people):
    """Check matching, coverage, joint errors and track changes on supplied annotation geometry."""
    _, drafts = validate_frames(windows, people)
    frames = []
    joints = 0
    for frame in people["frames"]:
        detections = []
        for p in frame["people"]:
            detections.append(dict(box=p["box"], track=p["person"], points=p["points"]))
            joints += sum(xy is not None for xy in p["points"].values())
        frames.append(dict(clip=frame["clip"], camera=frame["camera"], pts=frame["pts"],
                           time_base=frame["time_base"], detections=detections))
    total = sum(len(f["detections"]) for f in frames)
    require(total and joints and people["canvas"][0] >= 2, "need people and located joints for controls")
    base = dict(format="observations-v1", model_version="synthetic-people-identity",
                canvas=people["canvas"], labels_sha256=digest(people), frames=frames)
    if drafts:
        try:
            score(windows, people, base)
        except ValueError as exc:
            if "unconfirmed frames or clips" not in str(exc):
                raise
        else:
            raise ValueError("default scorer accepted draft people annotations")

    checks = {}

    def check(name, output, *, found=total, false=0, supplied=joints, error=0, changes=0):
        run = dict(base, model_version="synthetic-people-"+name, frames=output)
        # Only these internally generated inputs may opt into draft scoring.
        report = score(windows, people, run, allow_drafts=True)
        row = next(s for s in report["scores"] if s["split"] == "all" and s["place"] is None)
        points, tracks = row["points"]["all"], row["tracking"]
        require((row["frames"], row["total"], row["found"], row["false"], row["ignored"]) ==
                (len(frames), total, found, false, 0), f"{name} box control failed")
        require((points["labelled"], points["supplied"], points["missing"], points["mean_error_px"]) ==
                (joints, supplied, joints-supplied, error), f"{name} joint control failed")
        require(tracks["sample_id_changes"] == changes, f"{name} track control failed")
        if name == "identity":
            require(all(p["iou"] == 1 and p["track"] == p["person"] for f in report["frames"]
                        for p in f["people"]), "identity control mismatched people")
        checks[name] = dict(run_sha256=report["run_sha256"], frames=row["frames"], total=total,
                            found=row["found"], false=row["false"], precision=row["precision"],
                            recall=row["recall"], lying=row["lying"], far=row["far"],
                            labelled=points["labelled"], supplied=points["supplied"],
                            missing=points["missing"], mean_error_px=points["mean_error_px"],
                            sample_id_changes=tracks["sample_id_changes"],
                            comparable_pairs=tracks["comparable_pairs"],
                            consecutive_comparable_pairs=tracks["consecutive_comparable_pairs"],
                            comparable_seconds=tracks["comparable_seconds"],
                            changes_per_comparable_minute=tracks["changes_per_comparable_minute"],
                            changes_per_minute=tracks["changes_per_minute"])

    check("identity", frames)
    check("misses", [dict(f, detections=[]) for f in frames], found=0, supplied=0, error=None)
    extra = deepcopy(frames)
    first = next(f["detections"] for f in extra if f["detections"])
    first.append(dict(first[0], track=None))
    check("false_positives", extra, false=1)

    altered = deepcopy(frames)
    width = people["canvas"][0]
    for frame in altered:
        for d in frame["detections"]:
            for xy in d["points"].values():
                if xy is not None:
                    xy[0] += 1 if xy[0]+1 < width else -1
    check("shifted_joints", altered, error=1)
    for frame in altered:
        for d in frame["detections"]:
            d["points"] = dict.fromkeys(d["points"])
    check("missing_joints", altered, supplied=0, error=None)
    swapped = deepcopy(frames)
    if _swap(swapped):
        check("id_swap", swapped, changes=2)
    else:
        checks["id_swap"] = None
    return dict(format="people-controls-01", synthetic=True, drafts=len(drafts),
                default_drafts_rejected=True if drafts else None, labels_sha256=base["labels_sha256"],
                windows_sha256=digest(windows), checks=checks)
