"""Guided takes: the screen says what to do, and each picture is kept with what was asked.

GRAB teaches a natural grab: grabs and lettings go, between ordinary things hands do that must not be taken for
one. `gesture` is fifteen times one gesture of his own. ORDINARY is what hands do when nothing is meant: a gesture
that turns up in it would go off by accident.
"""

_REST = [("rest", "Rest both hands on the desk", 8), ("open", "One hand up, relaxed, moving slowly about", 8)]
_ORDINARY = [
    ("fist", "Make a tight fist and hold it", 4), ("open", "Open your hand", 3),
    ("point", "Point at things on the screen", 6), ("talk", "Talk with your hands, as you would to a friend", 12),
    ("face", "Touch your face or hair", 5), ("pinch", "Pinch with thumb and index finger, let go, a few times", 8),
    ("open", "Wave both hands, relaxed", 6), ("rest", "Rest both hands on the desk", 5),
]


def _grabs(how, times):
    return [step for _ in range(times) for step in (
        ("grab", f"GRAB it: {how}", 3.5), ("open", "Let go", 2.5))]


GRAB = [
    *_REST,
    *_grabs("the engine with your whole hand, and move it", 6),
    *_grabs("from the side, as a cup, and turn it", 5),
    *_grabs("from below, palm up", 3),
    *_grabs("with your other hand", 5),
    *_grabs("with both hands, and pull it larger", 4),
    *_ORDINARY,
]


ORDINARY = [
    ("ordinary", words, lasts) for words, lasts in (
        ("Rest your hands on the desk", 10), ("Type on the keyboard", 15), ("Use the trackpad", 10),
        ("Talk with your hands, as you would to a friend", 30), ("Touch your face, hair and glasses", 12),
        ("Drink, or pick something up and put it down", 15), ("Stretch, lean back, sit up", 12),
        ("Hold and turn an engine in the air, as you do in the workshop", 25), ("Reach across the desk", 10),
        ("Anything you like, but none of your gestures", 25))]


def gesture(name):
    """The script for one gesture: fifteen times, in the ways it will really be done."""
    steps = [("rest", f"Get ready for: {name}", 5)]
    for i in range(15):
        how = ("as you like it", "quicker and smaller", "with the other hand, or from another place")[i // 5]
        steps += [("do", f"NOW: {name}, {how}    {i + 1} of 15", 3), ("rest", "Back to rest", 2.5)]
    return steps


def seen(rows):
    """(times asked, times a hand was seen for most of it, times by both cameras) in a gesture's take."""
    times, before = [], None
    for row in rows:
        if row["camera"] == "mac":
            if row.get("asked") == "do" and before != "do":
                times.append({"mac": [], "kreo": []})
            before = row.get("asked")
        if before == "do":
            times[-1][row["camera"]].append(bool(row["hands"]))
    mac, kreo = ([sum(one[camera]) > len(one["mac"]) / 2 for one in times] for camera in ("mac", "kreo"))
    return len(times), sum(mac), sum(a and b for a, b in zip(mac, kreo))


def asked(script, seconds):
    """(label, words, seconds until the next) at this time into the take, or None when it is over."""
    for label, words, lasts in script:
        if seconds < lasts:
            return label, words, lasts - seconds
        seconds -= lasts
    return None
