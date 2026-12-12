"""The monitor's view of one camera: everyone tracked, how they are placed, the floor, the zones,
the open incidents and who has been reached. Watch Dogs 1 style, like the HUD: thin lines,
wide-spaced capitals, labels on leader lines, orange for the medical layer.

    .venv/bin/python -m emergency.monitor_view datasets/2026-12-09-living-down-01 kreo
    .venv/bin/python -m emergency.monitor_view datasets/... kreo --skeleton --lab-help 20

It plays a take through the whole product (tracks, floor, zones, down.py, incidents.py, alerts.py
with a lab channel) and writes monitor-CAMERA.mp4 beside it. Two looks:
- picture: the camera, darkened, under the overlay. For takes recorded with consent and the lab.
- skeleton (--skeleton): body points on black, no picture: what live monitoring keeps (SCOPE §8).
`--lab-help S` plays a LAB PRACTICE call for help at S seconds, and a responder accepting it 20 s
later, to show an incident and its ladder; it is marked as practice on screen.

This module only draws what the product measured and decided; a missing value is not drawn.
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from emergency import zones as zone_file
from emergency.alerts import AlertManager, LabChannel
from emergency.down import DownWatch, feet, take_start
from emergency.floor import Floor
from emergency.incidents import DOWN, Incidents
from emergency.site import Reachable, Site
from emergency.skeleton_replay import BONES
from emergency.track_take import read_tracks
from gesture_control.config import PEOPLE_KEYPOINT_SCORE

# Colours, BGR: the HUD's, in one place here too.
WHITE, SOFT, DIM, INK = (255, 255, 255), (205, 205, 205), (140, 140, 140), (18, 18, 18)
ORANGE, CYAN, RED = (40, 110, 255), (232, 214, 80), (60, 50, 235)
_FONTS = Path("/System/Library/Fonts")
SANS = cv2.FontFace(str(_FONTS / "SFNS.ttf") if (_FONTS / "SFNS.ttf").exists() else "sans")
_scratch = np.zeros((1, 1, 3), np.uint8)
_advances = {}


# --- drawing --------------------------------------------------------------------------
def _advance(char, size, weight):
    key = (char, size, weight)
    if key not in _advances:
        advance = cv2.putText(_scratch, char, (0, 0), WHITE, SANS, size, weight)[0][0]
        _advances[key] = max(advance, size * 0.3) if char in " :;.,'" else advance
    return _advances[key]


def width(words, size=13, weight=500, tracking=0.0):
    return int(sum(_advance(c, size, weight) for c in words) + tracking * max(len(words) - 1, 0))


def text(canvas, words, org, colour, size=13, weight=500, *, right=False, tracking=0.0, shadow=True):
    x, y = int(org[0]), int(org[1])
    if right:
        x -= width(words, size, weight, tracking)
    for char in words:
        if char != " ":
            if shadow:
                cv2.putText(canvas, char, (int(x) + 1, y + 1), INK, SANS, size, weight)
            cv2.putText(canvas, char, (int(x), y), colour, SANS, size, weight)
        x += _advance(char, size, weight) + tracking


def line(canvas, a, b, colour, thick=1):
    a, b = tuple(map(int, a)), tuple(map(int, b))
    cv2.line(canvas, a, b, INK, thick + 2, cv2.LINE_AA)
    cv2.line(canvas, a, b, colour, thick, cv2.LINE_AA)


def box(canvas, x, y, w, h, colour, opacity=1.0):
    x0, y0 = max(int(x), 0), max(int(y), 0)
    x1, y1 = min(int(x + w), canvas.shape[1]), min(int(y + h), canvas.shape[0])
    if x1 > x0 and y1 > y0:
        region = canvas[y0:y1, x0:x1]
        cv2.addWeighted(region, 1 - opacity, np.full_like(region, colour), opacity, 0, dst=region)


def brackets(canvas, b, colour):
    x1, y1, x2, y2 = map(int, b)
    for cx, cy, dx, dy in ((x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1)):
        line(canvas, (cx, cy), (cx + 14 * dx, cy), colour)
        line(canvas, (cx, cy), (cx, cy + 14 * dy), colour)


def callout(canvas, anchor, lines, colour):
    """A square on the point, a leader line up and out, the label on its shelf."""
    h, w = canvas.shape[:2]
    ax, ay = int(anchor[0]), int(anchor[1])
    span = max(width(words, 12, 600, 1.5) for words in lines) + 10
    side = 1 if ax + 46 + span < w - 330 else -1
    elbow = (ax + side * 36, max(ay - 34, 84 + 16 * len(lines)))
    end = elbow[0] + side * span
    cv2.rectangle(canvas, (ax - 3, ay - 3), (ax + 3, ay + 3), colour, 1)
    line(canvas, (ax, ay - 3), elbow, colour)
    line(canvas, elbow, (end, elbow[1]), colour)
    left = min(elbow[0], end) + 5
    for i, words in enumerate(reversed(lines)):
        text(canvas, words, (left, elbow[1] - 6 - 16 * i), colour if i == len(lines) - 1 else SOFT, 12, 600,
             tracking=1.5)


_FULL_LABELS = 8  # more people than this in a frame and each gets only their number


def tag(canvas, b, words, colour):
    x1, y1 = int(b[0]), int(b[1])
    w = width(words, 12, 700) + 10
    box(canvas, x1, y1 - 17, w, 17, INK, 0.75)
    text(canvas, words, (x1 + 5, y1 - 4), colour, 12, 700, shadow=False)


def skeleton(canvas, points, colour):
    for a, b in BONES:
        if points[a][2] > PEOPLE_KEYPOINT_SCORE and points[b][2] > PEOPLE_KEYPOINT_SCORE:
            line(canvas, points[a][:2], points[b][:2], colour)
    for x, y, score in points:
        if score > PEOPLE_KEYPOINT_SCORE:
            cv2.circle(canvas, (int(x), int(y)), 2, colour, -1, cv2.LINE_AA)


def grid_lines(floor, height):
    """[(a, b)] in the picture: lines on the floor every head height out, where the camera sees it."""
    lines = []
    for ahead in np.arange(1.0, 8.0, 1.0):
        a, b = floor.to_picture(-4, 0, ahead), floor.to_picture(4, 0, ahead)
        if 0 < a[1] < height:
            lines.append((a, b))
    for across in np.arange(-4.0, 4.5, 1.0):
        lines.append((floor.to_picture(across, 0, 1.0), floor.to_picture(across, 0, 8.0)))
    return lines


def floor_grid(canvas, floor):
    for a, b in grid_lines(floor, canvas.shape[0]):
        cv2.line(canvas, tuple(map(int, a)), tuple(map(int, b)), (70, 70, 70), 1, cv2.LINE_AA)


def zone_marks(canvas, zones):
    """Confirmed rest zones in cyan; ones the object finder proposed, not yet confirmed, in grey."""
    taken = []
    for zone in sorted(zones, key=lambda item: not item["confirmed"]):
        polygon = np.int32(zone["polygon"])
        colour = CYAN if zone["confirmed"] else DIM
        for start, end in zip(polygon, np.roll(polygon, -1, axis=0)):
            steps = max(int(np.linalg.norm(end - start) // 14), 1)
            for i in range(0, steps, 2):
                a = start + (end - start) * i / steps
                b = start + (end - start) * min(i + 1, steps) / steps
                cv2.line(canvas, tuple(map(int, a)), tuple(map(int, b)), colour, 1, cv2.LINE_AA)
        label = f"{zone['kind'].upper()} · {'REST ZONE' if zone['confirmed'] else 'PROPOSED'}"
        at = [polygon[:, 0].min() + 6, polygon[:, 1].min() + 16]
        while any(abs(at[0] - x) < 150 and abs(at[1] - y) < 14 for x, y in taken):
            at[1] += 15
        taken.append(tuple(at))
        text(canvas, label, at, colour, 11, 600, tracking=1.5)


# --- the view ---------------------------------------------------------------------------
_PHASE = {"checking": "CHECKING IN", "alerted": "ALERTED", "closed": "CLOSED"}
_STAGE = ("ASKED", "ASKED AGAIN", "ALERT COMING")


def cards(engine, alerts, now):
    """The open incidents, most urgent first, as the monitor shows them: [{number, what, rows, ladder}]."""
    out = []
    for incident in engine.open_incidents():
        phase = _PHASE[incident.phase]
        if incident.phase == "checking":
            phase += f" · {_STAGE[incident.stage]}"
        elif incident.alerted_because:
            phase += f" · {incident.alerted_because.upper()}"
        rows = [(incident.person or "UNKNOWN PERSON").upper(), phase,
                f"SINCE {int(now - incident.start())} S · SEEN BY {len(incident.evidence)} "
                f"{'CAMERA' if len(incident.evidence) == 1 else 'CAMERAS'}"]
        state, ladder = alerts.states(incident.number), alerts.ladders.get(incident.number)
        if ladder is not None:
            counts = {}
            for _, _, _, delivery in state["deliveries"]:
                counts[delivery] = counts.get(delivery, 0) + 1
            rows.append(f"LADDER · {ladder.step.upper()} · " + " ".join(f"{n} {k.upper()}" for k, n in counts.items()))
            rows.append(f"ACCEPTED BY {state['accepted_by'].upper()}" if state["accepted_by"] else "NOT ACCEPTED YET")
        out.append({"number": incident.number, "what": "DOWN" if incident.kind == DOWN else "CALLED FOR HELP",
                    "rows": rows, "tracks": sorted({item.track for item in incident.evidence}),
                    "start": incident.start()})
    return out


def incident_cards(canvas, open_cards):
    """The open incidents, most urgent first, down the right-hand side."""
    h, w = canvas.shape[:2]
    x, y, card_w = w - 318, 70, 296
    text(canvas, "INCIDENTS", (x, y), WHITE, 13, 600, tracking=3)
    text(canvas, f"{len(open_cards)} OPEN", (x + card_w, y), ORANGE if open_cards else DIM, 12, 600, right=True,
         tracking=2)
    y += 14
    if not open_cards:
        box(canvas, x, y, card_w, 30, INK, 0.6)
        text(canvas, "NO OPEN INCIDENTS", (x + 12, y + 20), DIM, 12, 600, tracking=2)
        return
    for card in open_cards[:4]:
        rows = card["rows"]
        card_h = 30 + 18 * len(rows) + 8
        box(canvas, x, y, card_w, 24, ORANGE)
        text(canvas, f"{card['number']:02d}  {card['what']}", (x + 10, y + 17), WHITE, 13, 700, tracking=2)
        box(canvas, x, y + 24, card_w, card_h - 24, INK, 0.75)
        cv2.rectangle(canvas, (x, y + 24), (x + 3, y + card_h), ORANGE, -1)
        for i, row in enumerate(rows):
            colour = WHITE if i == 0 else ORANGE if row.startswith(("ALERTED", "NOT ACCEPTED")) else SOFT
            text(canvas, row, (x + 14, y + 44 + 18 * i), colour, 11, 600, tracking=1.2)
        y += card_h + 10


def frame_text(canvas, title, place, mode, now_s, people, floor_note, lab, feed):
    h, w = canvas.shape[:2]
    cv2.rectangle(canvas, (22, 22), (34, 34), WHITE, -1)
    text(canvas, "GESTURELAYER", (46, 34), WHITE, 16, 500, tracking=3)
    text(canvas, "MEDICAL", (232, 34), ORANGE, 16, 500, tracking=3)
    text(canvas, f"{title.upper()} / {place.upper()}", (46, 54), SOFT, 11, 600, tracking=2)
    text(canvas, mode, (w - 22, 34), WHITE, 13, 500, right=True, tracking=2)
    if lab:
        text(canvas, "LAB PRACTICE · NOBODY IS IN DANGER", (w // 2, 34), ORANGE, 12, 700, tracking=2)
    text(canvas, f"{people} TRACKED · {floor_note}", (22, h - 22), SOFT, 11, 600, tracking=1.5)
    text(canvas, f"T+{now_s:5.1f} S", (w - 22, h - 22), WHITE, 12, 600, right=True, tracking=2)
    for i, words in enumerate(feed[-4:]):
        yy = h - 50 - 18 * (len(feed[-4:]) - 1 - i)
        box(canvas, 18, yy - 13, min(width(words, 12, 500) + 16, w // 2), 18, INK, 0.55)
        text(canvas, words, (26, yy), SOFT, 12, 500)


def setup(folder, label):
    """What a camera of a take holds: manifest, camera, floor or None, zones, frames, the lab site."""
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    camera = next(item for item in manifest["cameras"] if item["label"] == label)
    floor_path = folder / f"floor-{label}.json"
    floor = Floor.from_json(json.loads(floor_path.read_text())) if floor_path.exists() else None
    zones = zone_file.read(folder / f"zones-{label}.json")
    _, frames = read_tracks(folder / f"tracks-{label}.jsonl")
    lab_site = Site(manifest.get("take", "take"), manifest.get("place", "home"),
                    cameras={label: {"room": camera.get("position", label)}},
                    responders=[Reachable("Family at home", (("app", "lab-family"),))],
                    monitor=Reachable("Central monitor", (("app", "lab-monitor"),)))
    return manifest, camera, floor, zones, frames, lab_site


def play(folder, label, *, lab_help=None):
    """Plays one camera of a take through the product (down.py, incidents.py, alerts.py with a lab
    channel) and yields, for each tracked frame, what the monitor shows: {frame, now, t, people: [{track,
    box, points, state, rise, rest, down}], incidents: cards(), feed}. A missing value is None."""
    manifest, camera, floor, zones, frames, lab_site = setup(folder, label)
    watch = DownWatch(floor, zones) if floor else None
    engine, alerts = Incidents(), AlertManager(lab_site, LabChannel(), lab=True, clock=lambda: datetime.now().time())
    zero, feed, opened, ended = take_start(Path(folder)), [], set(), set()
    drill = {"help": None, "accept": None}

    def say(now, actions):
        for number, what in actions:
            feed.append(f"{now - zero:5.1f} S  INCIDENT {number:02d} · {what.upper()}")

    for frame in frames:
        now = frame["timestamp_ns"] / 1e9
        states = {}
        for person in frame["people"]:
            states[person["track"]] = watch.step(person["track"], person["points"], now) if watch else (None,) * 4
        if watch:
            for episode in watch.episodes:
                key = (episode["track"], episode["start"])
                if key not in opened:
                    opened.add(key)
                    say(now, engine.sign(now, label, episode["track"], DOWN, start=episode["start"]))
                if episode["end"] is not None and key not in ended:
                    ended.add(key)
                    say(now, engine.ended(now, label, episode["track"], DOWN))
        if lab_help is not None and drill["help"] is None and now - zero >= lab_help:
            drill["help"] = now
            feed.append(f"{now - zero:5.1f} S  LAB PRACTICE · CALL FOR HELP HEARD")
            heard = engine.heard(now, label, {label}, "help", people_in_view=len(frame["people"]))
            say(now, heard)
            alerts.handle(heard, engine, now)
        actions = engine.tick(now)
        say(now, actions)
        alerts.handle(actions, engine, now)
        alerts.tick(now)
        if drill["help"] is not None and drill["accept"] is None and now - drill["help"] >= 20 and alerts.ladders:
            drill["accept"] = now
            number = next(iter(alerts.ladders))
            alerts.accept(number, "Family at home", now)
            feed.append(f"{now - zero:5.1f} S  INCIDENT {number:02d} · ACCEPTED BY FAMILY AT HOME")
        down_tracks = {item.track for i in engine.open_incidents() for item in i.evidence if item.camera == label}
        people = []
        for person in frame["people"]:
            _, rise, state, rest = states[person["track"]]
            people.append({"track": person["track"], "box": person["box"], "points": person["points"],
                           "state": state, "rise": rise, "rest": rest, "down": person["track"] in down_tracks})
        yield {"frame": frame["frame"], "now": now, "t": now - zero, "people": people,
               "incidents": cards(engine, alerts, now), "feed": list(feed)}


def render(folder, label, *, skeleton_only=False, lab_help=None, out=None):
    """Plays one camera of a take through the product and writes the monitor's view. Returns the path."""
    folder = Path(folder)
    _, camera, floor, zones, _, lab_site = setup(folder, label)
    video = None if skeleton_only else cv2.VideoCapture(str(folder / camera["video"]))
    out = Path(out or folder / f"monitor-{label}{'-skeleton' if skeleton_only else ''}.mp4")
    size = tuple(camera["size"])
    writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"avc1"), camera.get("fps_kept") or 30, size)
    try:
        position = 0
        for shown in play(folder, label, lab_help=lab_help):
            if video is not None:
                while position <= shown["frame"]:
                    ok, picture = video.read()
                    position += 1
                canvas = (picture * 0.55).astype(np.uint8) if ok else np.zeros((size[1], size[0], 3), np.uint8)
            else:
                canvas = np.zeros((size[1], size[0], 3), np.uint8)
            if floor:
                floor_grid(canvas, floor)
            zone_marks(canvas, zones)
            for person in shown["people"]:
                state, rise, rest, down = person["state"], person["rise"], person["rest"], person["down"]
                colour = ORANGE if down else (WHITE if state else DIM)
                if person["points"] is not None:
                    skeleton(canvas, person["points"], colour)
                brackets(canvas, person["box"], colour)
                words = "UNAVAILABLE" if state is None else state.upper() + (f" · {rest.upper()}" if rest else "")
                lines = [f"#{person['track']}  UNKNOWN", f"{'DOWN' if down else words}"]
                if rise is not None:
                    lines.append(f"HEAD AT {rise * 100:.0f}% OF STANDING")
                if len(shown["people"]) > _FULL_LABELS:  # a crowd: the number only, on the box
                    tag(canvas, person["box"], f"{person['track']}", colour)
                else:
                    anchor = feet(person["points"]) or ((person["box"][0] + person["box"][2]) / 2, person["box"][1])
                    callout(canvas, (anchor[0], person["box"][1] + 10), lines, colour)
            incident_cards(canvas, shown["incidents"])
            floor_note = (f"FLOOR FITTED · CAMERA {floor.camera_height:.2f} HEAD HEIGHTS UP" if floor
                          else "NO FLOOR · DOWN UNAVAILABLE")
            frame_text(canvas, lab_site.name, lab_site.room(label), "SKELETON ONLY" if skeleton_only else "REPLAY",
                       shown["t"], len(shown["people"]), floor_note, lab_help is not None, shown["feed"])
            writer.write(canvas)
    finally:
        writer.release()
        if video is not None:
            video.release()
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("take", type=Path)
    parser.add_argument("camera")
    parser.add_argument("--skeleton", action="store_true", help="body points on black, no picture")
    parser.add_argument("--lab-help", type=float, help="seconds into the take for a LAB PRACTICE call for help")
    args = parser.parse_args(argv)
    print(render(args.take, args.camera, skeleton_only=args.skeleton, lab_help=args.lab_help))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
