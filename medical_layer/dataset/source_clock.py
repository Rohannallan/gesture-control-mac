"""Verify frame references against the presentation clocks of local benchmark media."""

from bisect import bisect_left
from fractions import Fraction
import json
import subprocess

from .labels import require


def probe(path):
    result = subprocess.run([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,time_base,nb_frames:packet=pts", "-of", "json", str(path)
    ], capture_output=True, check=True)
    data = json.loads(result.stdout)
    stream, = data["streams"]
    pts = sorted(int(packet["pts"]) for packet in data["packets"])
    require(pts and len(set(pts)) == len(pts) == int(stream["nb_frames"]),
            "requires one distinct presentation timestamp per frame")
    base = stream["time_base"]
    require(Fraction(base) > 0, "invalid stream clock")
    return dict(size=[stream["width"], stream["height"]], time_base=base, pts=pts)


def boundary(clock, ms):
    """Select the first source frame at or after a time, keeping the exclusive end explicit."""
    step = 1000*Fraction(clock["time_base"])
    pts = clock["pts"]
    index = bisect_left(pts, ms/step)
    return dict(ms=ms, index=index, pts=pts[index] if index < len(pts) else None,
                previous_pts=pts[index-1] if index else None)


def verify(root, windows, annotations):
    """Call after load_labels verified hashes and each annotation's parent was validated."""
    clocks = {}
    timeline = []
    for clip in windows["clips"]:
        key = clip["sha256"]
        if key not in clocks:
            clocks[key] = probe(root/clip["file"])
        clock = clocks[key]
        start, stop = [boundary(clock, clip[k]) for k in ("begin_ms", "end_ms")]
        require(start["index"] < stop["index"], "empty source interval")
        marks = []
        for event in clip["events"]:
            cuts = {k:boundary(clock, event[k+"_ms"]) for k in ("onset", "down", "until")}
            require(cuts["onset"]["index"] <= cuts["down"]["index"] < cuts["until"]["index"],
                    "event has no down frame")
            marks.append(dict(person=event["person"], kind=event["kind"], **cuts))
        timeline.append(dict(id=clip["id"], camera=clip["camera"], sha256=key, split=clip["split"],
                             place=clip["place"], review=clip["review"], time_base=clock["time_base"],
                             begin=start, end=stop, events=marks))
    references = 0
    for document in annotations:
        for frame in document["frames"]:
            clock = clocks[frame["sha256"]]
            i = frame["index"]
            require(0 <= i < len(clock["pts"]) and clock["pts"][i] == frame["pts"]
                    and clock["time_base"] == frame["time_base"]
                    and clock["size"] == frame["source_size"],
                    f"{frame['clip']} frame {i} disagrees with the source clock or size")
            references += 1
    return dict(sources=len(clocks), packets=sum(len(c["pts"]) for c in clocks.values()),
                verified_references=references, timeline=timeline)
