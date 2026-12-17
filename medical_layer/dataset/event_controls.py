"""Scripted event scorer checks. No model, media access or human confirmation."""

from .labels import digest, require, validate
from .score import score

VERSION = "event-controls-01"


def _alerts(clip, case):
    """Generate alerts and independent expected hit delays, misses and false alerts."""
    alerts, delays = [], []
    false = 0
    events = clip["events"]
    if case == "false_normal" and not events:
        alerts.append(dict(person="control", at_ms=clip["begin_ms"]))
        false = 1
    outsider = "control"
    while any(e["person"] == outsider for e in events):
        outsider += "_"
    for event in events:
        person = event["person"]
        onset = event["onset_ms"]
        if case == "missing":
            continue
        if case == "wrong_person":
            alerts.append(dict(person=outsider, at_ms=onset))
            false += 1
            continue
        if case in ("early", "late"):
            t = onset-1 if case == "early" else event["until_ms"]
            # Neither an out-of-window timestamp nor a neighbouring episode is a false alert.
            if not clip["begin_ms"] <= t < clip["end_ms"] or any(
                    e["person"] == person and e["onset_ms"] <= t < e["until_ms"] for e in events):
                continue
            alerts.append(dict(person=person, at_ms=t))
            false += 1
            continue
        t = onset
        if case == "down":
            t = event["down_ms"]
        elif case == "last_valid":
            t = event["until_ms"]-1
        alerts.append(dict(person=person, at_ms=t))
        delays.append(t-onset)
        if case == "duplicate":
            alerts.append(dict(person=person, at_ms=t))
            false += 1
    alerts.sort(key=lambda a: a["at_ms"])
    return alerts, delays, len(events)-len(delays), false


def _group(clips, review):
    labels = dict(format="windows-v1", clips=clips)
    label_hash = digest(labels)
    normal = sum(c["kind"] == "normal" for c in clips)
    events = sum(len(c["events"]) for c in clips)
    cases, rejected = {}, {}
    run = dict(format="alerts-v1", labels_sha256=label_hash, model_version=VERSION)
    allow = review == "draft"
    for case in ("onset", "down", "missing", "false_normal", "duplicate", "wrong_person",
                 "last_valid", "early", "late"):
        if (case == "false_normal" and not normal) or (not events and case != "false_normal"):
            continue
        windows, expected = [], []
        for clip in clips:
            alerts, delays, missed, false = _alerts(clip, case)
            window = {k:clip[k] for k in ("id", "camera", "begin_ms", "end_ms")}
            windows.append(dict(window, alerts=alerts))
            expected.append((sorted(delays), missed, false))
        if case in ("early", "late") and not any(w["alerts"] for w in windows):
            continue
        response = score(labels, dict(run, windows=windows), allow_drafts=allow)
        for clip, row, (delays, missed, false) in zip(clips, response["windows"], expected, strict=True):
            require(row["id"] == clip["id"] and len(row["misses"]) == missed
                    and len(row["false"]) == false
                    and sorted(h["latency_ms"] for h in row["hits"]) == delays,
                    f"{review} {case}: incorrect matches in {clip['id']}")
        counts = dict(caught=sum(len(x[0]) for x in expected), missed=sum(x[1] for x in expected),
                      false_alerts=sum(x[2] for x in expected),
                      normal_false_alerts=normal if case == "false_normal" else 0)
        summary = [r for r in response["scores"] if r["split"] == "development"]
        total = next(r for r in summary if r["place"] is None)
        require(all(total[k] == v for k, v in counts.items()), f"{review} {case}: incorrect totals")
        cases[case] = dict(expected=counts, actual=total,
                           by_place=[r for r in summary if r["place"] is not None])

    clean = [dict(id=c["id"], camera=c["camera"], begin_ms=c["begin_ms"], end_ms=c["end_ms"],
                  alerts=[]) for c in clips]

    def reject(name, windows, reason, *, drafts=allow):
        try:
            score(labels, dict(run, windows=windows), allow_drafts=drafts)
        except ValueError as error:
            require(reason in str(error), f"{name}: unexpected rejection: {error}")
            rejected[name] = reason
        else:
            raise ValueError(f"{name}: scorer accepted invalid replay")

    reject("wrong_camera", [dict(clean[0], camera=clean[0]["camera"]+"-wrong"), *clean[1:]], "wrong camera")
    reject("missing_window", clean[1:], "missing coverage")
    if allow:
        reject("draft_guard", clean, "unconfirmed labels", drafts=False)
    for i, clip in enumerate(clips):
        for e in clip["events"]:
            if e["until_ms"] == clip["end_ms"]:
                alert = dict(person=e["person"], at_ms=e["until_ms"])
                bad = clean.copy()
                bad[i] = dict(clean[i], alerts=[alert])
                reject("late_at_end/"+clip["id"], bad, "out-of-window alert")
                break
    return dict(windows=len(clips), events=events, normal_windows=normal, labels_sha256=label_hash,
                ids=[c["id"] for c in clips], cases=cases, rejections=rejected)


def controls(windows):
    """Exercise the event scorer on development labels only, one review state at a time."""
    validate(windows)
    dev = [c for c in windows["clips"] if c["split"] == "development"]
    require(dev, "no development windows")
    groups = {}
    for review in ("confirmed", "draft"):
        clips = [c for c in dev if c["review"] == review]
        if clips:
            groups[review] = _group(clips, review)
    return dict(format=VERSION, synthetic=True, source_sha256=digest(windows), split="development",
                held_out_excluded=len(windows["clips"])-len(dev), groups=groups)
