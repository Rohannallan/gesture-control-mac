"""The surroundings in words (medical F3): how many people, what things, and what is in a hand.

From the object detector's newest reading and the hands' points. "In a hand" means one of the
hand's 21 points lies inside the thing's box: a phone or a cup being held, or a hand resting on
it. These are descriptions of the picture, never conclusions (scope §26), and no rule acts on
them yet. The detector's people count is not identity: it counts, it names nobody.
"""

from dataclasses import dataclass

from gesture_control.config import OBJECT_SURE_SCORE

# The detector's names as Ruby says them.
_SAID = {"cell phone": "phone", "tv": "TV", "dining table": "table", "potted plant": "plant",
         "sports ball": "ball", "hair drier": "hair dryer"}


@dataclass(frozen=True)
class Surroundings:
    people: int  # "person" detections
    things: tuple[str, ...]  # everything else, each kind once, most sure first
    in_hand: tuple[str, ...]  # things with a hand point inside their box
    scores: tuple = ()  # (name, best score) for each thing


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
    best = {}
    for sighting in things:
        best.setdefault(sighting.name, sighting.score)  # most sure first
    return Surroundings(sum(sighting.name == "person" for sighting in seen),
                        tuple(dict.fromkeys(sighting.name for sighting in things)), tuple(dict.fromkeys(held)),
                        tuple(best.items()))


def _a(name):
    said = _SAID.get(name, name)
    return f"an {said}" if said[0] in "aeiou" else f"a {said}" if said != "TV" else "a TV"


def _split(found, names):
    """(sure, maybe) of `names`, by OBJECT_SURE_SCORE."""
    scores = dict(found.scores)
    sure = [name for name in names if scores.get(name, 0.0) >= OBJECT_SURE_SCORE]
    return sure, [name for name in names if name not in sure]


def _list(names):
    words = [_a(name) for name in names]
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def holding_reply(found, hands):
    """Ruby's answer to "what am I holding": plain when sure, "might be" when not, never a guess."""
    if found is None:
        return "I haven't had a look yet. Ask me again in a moment."
    if not hands:
        return "I can't see your hands. Hold it up where the camera can see it."
    if not found.in_hand:
        return "I can't make out anything in your hand. Try holding it up, a little closer to the camera."
    sure, maybe = _split(found, found.in_hand)
    if sure:
        return f"You're holding {_list(sure)}." + (f" Maybe {_list(maybe)} too." if maybe else "")
    return f"It might be {_list(maybe)}, but I'm not sure."


def seen_reply(found):
    """Ruby's answer to "what do you see": people counted, never named, and the things."""
    if found is None:
        return "I haven't had a look yet. Ask me again in a moment."
    people = {0: "nobody", 1: "one person"}.get(found.people, f"{found.people} people")
    sure, maybe = _split(found, found.things)
    if not found.things:
        return f"I can see {people}, and nothing else I can name."
    if not sure:
        return f"I can see {people}. There might be {_list(maybe)}, but I'm not sure."
    return f"I can see {people}, {_list(sure)}." + (f" Maybe {_list(maybe)}." if maybe else "")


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
