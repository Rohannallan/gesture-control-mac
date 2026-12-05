"""The surroundings in words (medical F3): how many people, what things, and what is in a hand.

From the object detector's newest reading and the hands' points. "In a hand" means one of the
hand's 21 points lies inside the thing's box: a phone or a cup being held, or a hand resting on
it. These are descriptions of the picture, never conclusions (scope §26), and no rule acts on
them yet. The detector's people count is not identity: it counts, it names nobody.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Surroundings:
    people: int  # "person" detections
    things: tuple[str, ...]  # everything else, each kind once, most sure first
    in_hand: tuple[str, ...]  # things with a hand point inside their box


def surroundings(raw):
    """The Surroundings of a frame, or None before the detector's first reading."""
    if raw.objects is None:
        return None
    seen = sorted(raw.objects.objects, key=lambda sighting: -sighting.score)
    things = [sighting for sighting in seen if sighting.name != "person"]
    points = [point for hand in raw.hands for point in hand.image_landmarks]
    held = [sighting.name for sighting in things
            if any(sighting.x <= point.x <= sighting.x + sighting.width
                   and sighting.y <= point.y <= sighting.y + sighting.height for point in points)]
    return Surroundings(sum(sighting.name == "person" for sighting in seen),
                        tuple(dict.fromkeys(sighting.name for sighting in things)), tuple(dict.fromkeys(held)))


def describe(found):
    """One line for the lab."""
    if found is None:
        return "Around: not looked yet"
    people = {0: "nobody", 1: "1 person"}.get(found.people, f"{found.people} people")
    parts = [people]
    if found.things:
        parts.append(", ".join(found.things))
    if found.in_hand:
        parts.append("in hand: " + ", ".join(found.in_hand))
    return "Around: " + "; ".join(parts)
