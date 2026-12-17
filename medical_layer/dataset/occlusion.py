"""Audit ID assignments during a fully labelled obstruction and on return."""

from fractions import Fraction

from .labels import identifier, require


def check_hidden(frame, visible):
    hidden = frame.get("hidden", [])
    require(isinstance(hidden, list) and all(identifier(name) for name in hidden),
            "hidden must list person IDs")
    require(len(set(hidden)) == len(hidden) and visible.isdisjoint(hidden),
            "duplicate or simultaneously visible hidden person")


def mark_returns(rows):
    """Keep only the current contiguous gap per reference person in each shot.

    Reuse means the scorer paired the hidden person's old track with another
    visible reference. An unmatched output might be an extrapolation or a
    bystander. It supplies no evidence of whom that track followed.
    """
    previous = {}
    for row in rows:
        key = row["clip"], row["camera"]
        last_index, visible, pending = previous.get(key, (None, {}, {}))
        at = Fraction(row["time_base"]) * row["pts"]
        next_pending = {}
        row["returns"] = []
        row["hidden_id_evidence"] = []
        if last_index is not None and last_index + 1 == row["index"]:
            assigned = {p["track"]: p["person"] for p in row["people"] if p["track"] is not None}
            unassigned = set(row.get("unassigned_tracks", ()))
            for name in row.get("hidden", []):
                if name in visible:
                    gap = dict(before=visible[name], first=row["index"], start=at,
                               first_reuse=None, first_unresolved=None)
                elif name in pending:
                    gap = pending[name]
                else:
                    continue
                next_pending[name] = gap
                track = gap["before"]
                if track is None or (track not in assigned and track not in unassigned):
                    continue
                kind = "reuse" if track in assigned else "unresolved"
                evidence = dict(person=name, track=track, assigned_to=assigned.get(track),
                                kind=kind, index=row["index"], pts=row["pts"])
                row["hidden_id_evidence"].append(evidence)
                if gap["first_"+kind] is None:
                    gap["first_"+kind] = evidence

            for person in row["people"]:
                name = person["person"]
                if name not in pending:
                    continue
                gap = pending[name]
                before, after = gap["before"], person["track"]
                if before is None:
                    outcome = "no_prior_id"
                elif after is None:
                    outcome = "missing"
                elif before != after:
                    outcome = "changed"
                elif gap["first_reuse"]:
                    outcome = "reused"
                elif gap["first_unresolved"]:
                    outcome = "unresolved"
                else:
                    outcome = "retained"
                row["returns"].append(dict(person=name, before=before, after=after, outcome=outcome,
                                           first_reuse=gap["first_reuse"],
                                           first_unresolved=gap["first_unresolved"],
                                           hidden_frames=row["index"] - gap["first"],
                                           hidden_seconds=float(at - gap["start"])))
        previous[key] = row["index"], {p["person"]: p["track"] for p in row["people"]}, next_pending


def summarize(rows):
    events = [r for row in rows for r in row.get("returns", [])]
    evidence = [e for row in rows for e in row.get("hidden_id_evidence", [])]
    counts = {name: sum(r["outcome"] == name for r in events)
              for name in ("retained", "changed", "missing", "no_prior_id", "reused", "unresolved")}
    eligible = len(events) - counts["no_prior_id"]
    same = counts["retained"] + counts["reused"] + counts["unresolved"]
    return dict(total=len(events), **counts, eligible=eligible,
                reuse_person_frames=sum(e["kind"] == "reuse" for e in evidence),
                unresolved_person_frames=sum(e["kind"] == "unresolved" for e in evidence),
                returns_with_reuse=sum(r["first_reuse"] is not None for r in events),
                returns_with_unresolved=sum(r["first_unresolved"] is not None for r in events),
                endpoint_retention=same / eligible if eligible else None,
                retention=counts["retained"] / eligible if eligible else None)
