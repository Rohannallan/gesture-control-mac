"""Any video as a take, so the product's whole chain reads it (real-world plan P7, parts 1 and 2).

    .venv/bin/python -m emergency.import_video "datasets/public/crowds/clip.mov" --place street
    .venv/bin/python -m emergency.import_video CLIP --place gym --start 3 --end 40 --width 1280

The video is re-encoded to H.264 at 30 frames a second (a screen recording's 60 is more than the
tracker reads), scaled to --width, optionally cut. Frame times are the video's own: frame i is at
i/30 s, a made-up monotonic clock that only keeps the video's pace. The take is written beside the
video's folder as datasets/public/takes/<name>/ with one camera, "video", and a manifest that says
where it came from. Nothing about who is in it is known: people_count is None.
"""

import argparse
import json
import re
import subprocess
from pathlib import Path

import cv2

FPS = 30
START_NS = 1_000_000_000_000  # an arbitrary first frame time; only differences are read


def slug(path):
    return re.sub(r"[^a-z0-9]+", "-", Path(path).stem.lower()).strip("-")


def import_video(source, takes, *, place, width=1280, start=None, end=None, name=None, fps=FPS, frames_from=None):
    """Writes the take folder and returns its path. `frames_from`: a printf pattern of numbered
    pictures (a marked benchmark's frames) read at `fps`, in place of a video."""
    source = Path(source)
    folder = Path(takes) / (name or slug(source))
    folder.mkdir(parents=True, exist_ok=True)
    video = folder / "video.mp4"
    cut = (["-ss", str(start)] if start is not None else []) + (["-to", str(end)] if end is not None else [])
    given = ["-framerate", str(fps), "-i", str(frames_from)] if frames_from else [*cut, "-i", str(source), "-an"]
    rate = f"scale={width}:-2" if frames_from else f"fps={fps},scale={width}:-2"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *given,
                    "-vf", rate, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-pix_fmt", "yuv420p", str(video)], check=True)
    capture = cv2.VideoCapture(str(video))
    frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    size = [int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))]
    capture.release()
    with open(folder / "video-frames.jsonl", "w", encoding="utf-8") as out:
        for index in range(frames):
            out.write(json.dumps({"frame": index, "timestamp_ns": START_NS + index * 1_000_000_000 // fps}) + "\n")
    manifest = {"take": folder.name, "place": place, "light": None, "note": f"imported from {source.name}",
                "source": str(source), "cut": [start, end], "people_count": None,
                "cameras": [{"label": "video", "position": "unknown", "name": source.name, "size": size,
                             "fps_asked": fps, "frames": frames, "fps_kept": float(fps), "video": "video.mp4",
                             "frame_times": "video-frames.jsonl"}]}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return folder


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video", type=Path)
    parser.add_argument("--place", required=True)
    parser.add_argument("--takes", type=Path, default=Path("datasets/public/takes"))
    parser.add_argument("--name")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--start", type=float)
    parser.add_argument("--end", type=float)
    args = parser.parse_args(argv)
    print(import_video(args.video, args.takes, place=args.place, width=args.width, start=args.start,
                       end=args.end, name=args.name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
