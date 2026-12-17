"""Compare raw track IDs and motion errors strictly within a single shot."""

from fractions import Fraction
from math import dist
from statistics import mean


def measure(person, detection):
    if detection is None:
        return dict(track=None, center_error_px=None)
    a, b = person["box"], detection["box"]
    error = [(b[k] + b[k+2] - a[k] - a[k+2]) / 2 for k in (0, 1)]
    return dict(track=detection["track"], center_error_px=error)


def transitions(rows, clips):
    """Annotate adjacent sampled person pairs, resetting across shots and visibility gaps."""
    previous = {}
    for row in rows:
        key = row["clip"], row["camera"]
        at = Fraction(row["time_base"]) * row["pts"]
        last_index, last_time, last = previous.get(key, (None, None, {}))
        consecutive = last_index is not None and row["index"] == last_index + 1
        row["continuous_s"] = float(at - last_time) if consecutive else 0
        events = clips[row["clip"]]["events"]
        for p in row["people"]:
            name = p["person"]
            old = last.get(name)
            p["in_event"] = any(e["person"] == name and e["onset_ms"] <= at * 1000 < e["until_ms"]
                                for e in events)
            p["previous_sample"] = old is not None
            p["id_changed"] = None
            p["center_jitter_px"] = None
            if old is not None and old["track"] is not None and p["track"] is not None:
                p["id_changed"] = old["track"] != p["track"]
                if consecutive and not p["id_changed"]:
                    p["center_jitter_px"] = dist(old["center_error_px"], p["center_error_px"])
        previous[key] = row["index"], at, {p["person"]: p for p in row["people"]}


def summarize(rows):
    people = [p for row in rows for p in row["people"]]
    seconds = sum(row["continuous_s"] for row in rows)
    # Each camera interval counts once even when several people can be compared.
    comparable_seconds = sum(row["continuous_s"] for row in rows
                             if any(p["id_changed"] is not None for p in row["people"]))
    comparable = [p for row in rows if row["continuous_s"] for p in row["people"]
                  if p["id_changed"] is not None]
    changes = sum(p["id_changed"] for p in comparable)
    jitter = [p["center_jitter_px"] for p in people if p["center_jitter_px"] is not None]
    return dict(untracked=sum(p["track"] is None for p in people),
                sample_pairs=sum(p["previous_sample"] for p in people),
                comparable_pairs=sum(p["id_changed"] is not None for p in people),
                sample_id_changes=sum(p["id_changed"] is True for p in people),
                event_id_changes=sum(p["in_event"] and p["id_changed"] is True for p in people),
                consecutive_seconds=seconds, consecutive_id_changes=changes,
                consecutive_comparable_pairs=len(comparable),
                changes_per_minute=60 * changes / seconds if comparable else None,
                comparable_seconds=comparable_seconds,
                changes_per_comparable_minute=60 * changes / comparable_seconds if comparable_seconds else None,
                peak_center_jitter_px=max(jitter, default=None),
                jitter_pairs=len(jitter), mean_center_jitter_px=mean(jitter) if jitter else None)
