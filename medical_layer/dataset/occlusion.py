"""Audit the first visible frame after a fully labelled period out of sight."""

from fractions import Fraction

from .labels import identifier, require


def check_hidden(frame, visible):
    hidden = frame.get("hidden", [])
    require(isinstance(hidden, list) and all(identifier(name) for name in hidden),
            "hidden must list person IDs")
    require(len(set(hidden)) == len(hidden) and visible.isdisjoint(hidden),
            "duplicate or simultaneously visible hidden person")


def mark_returns(rows):
    """Only carry a reference ID across consecutive, explicitly hidden frames."""
    previous = {}
    for row in rows:
        key = row["clip"], row["camera"]
        last_index, visible, pending = previous.get(key, (None, {}, {}))
        at = Fraction(row["time_base"]) * row["pts"]
        next_pending = {}
        row["returns"] = []
        if last_index is not None and last_index + 1 == row["index"]:
            for name in row.get("hidden", []):
                if name in visible:
                    next_pending[name] = (visible[name], row["index"], at)
                elif name in pending:
                    next_pending[name] = pending[name]
            for person in row["people"]:
                name = person["person"]
                if name not in pending:
                    continue
                before, first, start = pending[name]
                after = person["track"]
                if before is None:
                    outcome = "no_prior_id"
                elif after is None:
                    outcome = "missing"
                elif before == after:
                    outcome = "retained"
                else:
                    outcome = "changed"
                row["returns"].append(dict(person=name, before=before, after=after, outcome=outcome,
                                           hidden_frames=row["index"] - first,
                                           hidden_seconds=float(at - start)))
        previous[key] = row["index"], {p["person"]: p["track"] for p in row["people"]}, next_pending


def summarize(rows):
    events = [r for row in rows for r in row.get("returns", [])]
    counts = {name: sum(r["outcome"] == name for r in events)
              for name in ("retained", "changed", "missing", "no_prior_id")}
    eligible = len(events) - counts["no_prior_id"]
    return dict(total=len(events), **counts, eligible=eligible,
                retention=counts["retained"] / eligible if eligible else None)
