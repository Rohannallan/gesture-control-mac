"""The crowd chain one step after another against a production line (P7b plan step 1).

    .venv/bin/python -I experiments/pipeline_bench.py datasets/public/takes/fixed-london-bondstreet --every 2

One after another (today): for each kept frame, find, read looks, track, read the due bodies.
Production line: a worker thread reads the video and runs the Neural Engine part (finder, then the sure
boxes' looks) for the next frame while the main thread tracks this one and reads its bodies on the CPU.
The tracker is still stepped by one thread, in frame order, so the numbers must come out the same; the
script checks that. Speed is frames handled a second of wall time, video reading included.
"""

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from emergency.people import Detection, PeopleFinder  # noqa: E402
from emergency.reid import Looks  # noqa: E402
from emergency.track_take import people_now  # noqa: E402
from emergency.tracker import Tracker  # noqa: E402
from gesture_control.config import PEOPLE_CROWD_POINTS_EVERY_S  # noqa: E402


def frames(video_path, every, limit):
    video = cv2.VideoCapture(str(video_path))
    index = kept = 0
    while kept < limit:
        ok, frame = video.read()
        if not ok:
            break
        if index % every == 0:
            yield index, frame
            kept += 1
        index += 1
    video.release()


def serial(finder, looks, video, every, limit, fps):
    tracker, read_at, out = Tracker(looks, crowd=True), {}, []
    started = time.perf_counter()
    for index, frame in frames(video, every, limit):
        people = people_now(finder, tracker, frame, index / fps, read_at)
        out.append({n: d.box for n, d in people.items()})
    return out, len(out) / (time.perf_counter() - started)


def line(finder, looks, video, every, limit, fps):
    tracker, read_at, out = Tracker(looks, crowd=True), {}, []

    def front(item):
        index, frame = item
        found = [Detection(box, score) for box, score in finder.boxes(frame)]
        return index, frame, found, looks.many(frame, [d.box for d in tracker.sure(found)])

    started = time.perf_counter()
    source = frames(video, every, limit)
    with ThreadPoolExecutor(max_workers=1) as worker:
        pending = worker.submit(front, next(source))
        while pending is not None:
            index, frame, found, sure_looks = pending.result()
            following = next(source, None)
            pending = worker.submit(front, following) if following is not None else None
            now = index / fps
            people = tracker.step(found, now, frame, looks=sure_looks)
            due = [n for n in people if now - read_at.get(n, -1e9) >= PEOPLE_CROWD_POINTS_EVERY_S]
            for number, detection in zip(due, finder.read_bodies(frame, [people[n] for n in due])):
                people[number] = detection
                read_at[number] = now
            out.append({n: d.box for n, d in people.items()})
    return out, len(out) / (time.perf_counter() - started)


def line2(finder, looks, video, every, limit, fps, spread=True):
    """Only the finder in front; looks, tracking and bodies behind it. With `spread`, bodies due are
    read oldest first, at most the share that keeps everyone within PEOPLE_CROWD_POINTS_EVERY_S."""
    tracker, read_at, out = Tracker(looks, crowd=True), {}, []

    def front(item):
        index, frame = item
        return index, frame, [Detection(box, score) for box, score in finder.boxes(frame)]

    started = time.perf_counter()
    source = frames(video, every, limit)
    with ThreadPoolExecutor(max_workers=1) as worker:
        pending = worker.submit(front, next(source))
        while pending is not None:
            index, frame, found = pending.result()
            following = next(source, None)
            pending = worker.submit(front, following) if following is not None else None
            now = index / fps
            people = tracker.step(found, now, frame)
            due = sorted((n for n in people if now - read_at.get(n, -1e9) >= PEOPLE_CROWD_POINTS_EVERY_S),
                         key=lambda n: read_at.get(n, -1e9))
            if spread:
                due = due[:max(1, -(-len(people) * every // round(fps * PEOPLE_CROWD_POINTS_EVERY_S)))]
            for number, detection in zip(due, finder.read_bodies(frame, [people[n] for n in due])):
                people[number] = detection
                read_at[number] = now
            out.append({n: d.box for n, d in people.items()})
    return out, len(out) / (time.perf_counter() - started)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("take", type=Path)
    parser.add_argument("--every", type=int, default=2)
    parser.add_argument("--frames", type=int, default=300)
    args = parser.parse_args()
    video = args.take / "video.mp4"
    finder, looks = PeopleFinder(ROOT / "models", crowd=True), Looks()
    one, one_speed = serial(finder, looks, video, args.every, args.frames, 30)
    two, two_speed = line(finder, looks, video, args.every, args.frames, 30)
    people = sum(len(frame) for frame in one) / len(one)
    three, three_speed = line2(finder, looks, video, args.every, args.frames, 30, spread=False)
    four, four_speed = line2(finder, looks, video, args.every, args.frames, 30)
    print(f"finder alone in front {three_speed:.1f}/s (same: {one == three}); "
          f"and bodies spread {four_speed:.1f}/s (same boxes: {one == four})")
    print(f"{len(one)} frames, every {args.every}, {people:.0f} people a frame: one after another "
          f"{one_speed:.1f}/s, production line {two_speed:.1f}/s; same numbers and boxes: {one == two}")


if __name__ == "__main__":
    main()
