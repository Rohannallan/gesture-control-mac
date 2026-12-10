"""Find and track every person in a dataset take; write the tracks, and a video to check them by eye.

    .venv/bin/python -m emergency.track_take datasets/2026-12-09-living-down-01

For each camera of the take: `tracks-CAMERA.jsonl` (the recording format for people, below) and
`tracks-CAMERA.mp4`, the picture at half size with each tracked person's box and number. Then a
summary: how many numbers were given out, and for how long each was seen.

The format, one JSON object per line. The first line describes the file:
    {"format": "emergency-tracks/1", "camera": ..., "finder": ..., "body": ..., "looks": ...,
     "keypoints": [...], "every": N}
Then one line per frame read (every Nth frame of the video, so about 30 a second are read):
    {"frame": i, "timestamp_ns": t, "people": [{"track": n, "box": [x1, y1, x2, y2], "score": s,
     "points": [[x, y, score] x 17] or null}]}
Frame times are the take's own (monotonic, from when each frame arrived); points are raw camera
pixels. A frame with nobody tracked has "people": []. Real-world plan P2.

A take of a crowd place (PEOPLE_CROWD_PLACES) uses the crowd finder and tracker (people.py,
tracker.py), and reads each tracked person's body every PEOPLE_CROWD_POINTS_EVERY_S: between,
"points" is null (not read, never guessed). The header says "crowd": true and the finder's file.
The summary gives the frames read per second of work, the speed check of P7b.
"""

import argparse
import json
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2

from emergency.people import BODY, CROWD, FINDER, KEYPOINTS, Detection, PeopleFinder
from emergency.reid import MODEL as LOOKS_MODEL, Looks
from emergency.tracker import Tracker
from gesture_control.config import PEOPLE_CROWD_PLACES, PEOPLE_CROWD_POINTS_EVERY_S

FORMAT = "emergency-tracks/1"
READ_FPS = 30  # frames read per second of video; a 60 fps camera is read every second frame
_COLOURS = [(0, 0, 255), (0, 200, 0), (255, 0, 0), (0, 200, 255), (255, 0, 255), (255, 255, 0), (0, 128, 255)]


def person_line(number, detection):
    points = None
    if detection.points is not None:
        points = [[round(float(x), 1), round(float(y), 1), round(float(score), 3)]
                  for (x, y), score in zip(detection.points, detection.point_scores)]
    return {"track": number, "box": [round(value, 1) for value in detection.box],
            "score": round(detection.score, 3), "points": points}


def read_tracks(path):
    """(header, [frame lines]) of a tracks file."""
    lines = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line]
    if not lines or lines[0].get("format") != FORMAT:
        raise ValueError(f"{path} is not a {FORMAT} file")
    return lines[0], lines[1:]


def people_now(finder, tracker, frame, now, read_at, boxes=None):
    """{number: Detection} for one frame. A crowd finder's bodies are read only for tracks due a
    reading (`read_at`: number -> when last read, updated here); a room finder reads every body.
    `boxes`: the crowd finder's boxes for this frame, found beforehand by `ahead`."""
    if not finder.crowd:
        return tracker.step(finder.find(frame), now, frame)
    boxes = finder.boxes(frame) if boxes is None else boxes
    found = tracker.step([Detection(box, score) for box, score in boxes], now, frame)
    due = [number for number in found if now - read_at.get(number, -1e9) >= PEOPLE_CROWD_POINTS_EVERY_S]
    for number, detection in zip(due, finder.read_bodies(frame, [found[number] for number in due])):
        found[number] = detection
        read_at[number] = now
    return found


def ahead(finder, kept):
    """(item, boxes) for each item of `kept` ((index, stamp, frame)), the crowd finder already working
    on the next frame while the caller tracks this one: the finder runs on the Neural Engine while
    tracking and bodies use the CPU. The tracker is still stepped by the caller alone, in frame order,
    so the tracks are the same (P7b, 11 December 2026: a 22-person street, 7.0 to 9.9 frames a second,
    experiments/pipeline_bench.py)."""
    source = iter(kept)
    with ThreadPoolExecutor(max_workers=1) as worker:
        item = next(source, None)
        pending = worker.submit(finder.boxes, item[2]) if item is not None else None
        while pending is not None:
            boxes = pending.result()
            following = next(source, None)
            pending = worker.submit(finder.boxes, following[2]) if following is not None else None
            yield item, boxes
            item = following


def _kept(video, times, every):
    for index, stamp in enumerate(times):
        ok, frame = video.read()
        if not ok:
            return
        if index % every == 0:
            yield index, stamp, frame


def track_camera(folder, camera, finder, looks=None, *, review=True, progress=print):
    """Track one camera of a take. Returns ({track number: seconds seen}, frames read per second of work:
    wall time, video reading included, the review video and the tracks file left out)."""
    folder = Path(folder)
    times = [json.loads(line)["timestamp_ns"] for line in (folder / f"{camera['label']}-frames.jsonl").open()]
    video = cv2.VideoCapture(str(folder / camera["video"]))
    fps = camera.get("fps_kept") or camera.get("fps_asked") or READ_FPS
    every = max(1, round(fps / READ_FPS))
    tracker, seen_s, previous, read_at = Tracker(looks, crowd=finder.crowd), defaultdict(float), {}, {}
    other_s, read = 0.0, 0
    writer = None
    out = (folder / f"tracks-{camera['label']}.jsonl").open("w", encoding="utf-8")
    out.write(json.dumps({"format": FORMAT, "camera": camera["label"], "finder": CROWD if finder.crowd else FINDER,
                          "crowd": finder.crowd, "body": BODY,
                          "looks": LOOKS_MODEL.name if looks else None, "keypoints": list(KEYPOINTS),
                          "every": every}) + "\n")
    kept = _kept(video, times, every)
    frames = ahead(finder, kept) if finder.crowd else ((item, None) for item in kept)
    began = time.perf_counter()
    try:
        for (index, stamp, frame), boxes in frames:
            now = stamp / 1e9
            people = people_now(finder, tracker, frame, now, read_at, boxes)
            read += 1
            started = time.perf_counter()
            out.write(json.dumps({"frame": index, "timestamp_ns": stamp,
                                  "people": [person_line(n, d) for n, d in sorted(people.items())]}) + "\n")
            for number in people:
                if number in previous:
                    seen_s[number] += now - previous[number]
                previous[number] = now
            if review:
                small = cv2.resize(frame, (frame.shape[1] // 2, frame.shape[0] // 2))
                for number, detection in people.items():
                    x1, y1, x2, y2 = (int(value / 2) for value in detection.box)
                    colour = _COLOURS[number % len(_COLOURS)]
                    cv2.rectangle(small, (x1, y1), (x2, y2), colour, 2)
                    cv2.putText(small, str(number), (x1 + 4, y1 + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.8, colour, 2)
                cv2.putText(small, f"{(stamp - times[0]) / 1e9:5.1f} s", (8, small.shape[0] - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                if writer is None:
                    writer = cv2.VideoWriter(str(folder / f"tracks-{camera['label']}.mp4"),
                                             cv2.VideoWriter_fourcc(*"avc1"), fps / every,
                                             (small.shape[1], small.shape[0]))
                writer.write(small)
            if index % (every * 300) == 0:
                progress(f"  {camera['label']}: {(stamp - times[0]) / 1e9:.0f} s")
            other_s += time.perf_counter() - started
    finally:
        working_s = time.perf_counter() - began - other_s
        out.close()
        video.release()
        if writer is not None:
            writer.release()
    return dict(seen_s), (read / working_s if working_s else None)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("take", type=Path)
    parser.add_argument("--no-review", action="store_true", help="skip the review video")
    args = parser.parse_args(argv)
    manifest = json.loads((args.take / "manifest.json").read_text(encoding="utf-8"))
    finder, looks = PeopleFinder(crowd=manifest.get("place") in PEOPLE_CROWD_PLACES), Looks()
    for camera in manifest["cameras"]:
        seen, speed = track_camera(args.take, camera, finder, looks, review=not args.no_review)
        listed = ", ".join(f"{number}: {seconds:.1f} s" for number, seconds in sorted(seen.items()))
        print(f"{camera['label']}: {len(seen)} tracks ({listed or 'none'}); "
              f"{'crowd' if finder.crowd else 'room'} finder, {speed or 0:.1f} frames read per second of work")
    print(f"People in the take: {manifest['people_count']}. More tracks than people means a person was "
          "given a new number: check tracks-*.mp4.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
