"""Validate single-shot benchmark windows in source presentation milliseconds."""

import hashlib
import json
import re
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def identifier(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


def milliseconds(value):
    return type(value) is int and value >= 0


def validate(labels):
    require(isinstance(labels, dict) and labels.get("format") == "windows-v1", "expected windows-v1")
    clips = labels.get("clips")
    require(isinstance(clips, list) and clips, "empty benchmark")
    ids, groups, sources, files = set(), {}, {}, {}
    for clip in clips:
        require(isinstance(clip, dict), "expected clip object")
        for key in ("id", "camera", "group", "file", "sha256", "source", "terms", "place", "lighting", "view"):
            require(identifier(clip.get(key)), f"invalid {key}")
        name = clip["id"]
        require(name not in ids, f"duplicate clip {name}")
        ids.add(name)
        sha = clip["sha256"]
        require(re.fullmatch("[0-9a-f]{64}", sha), f"{name}: invalid SHA-256")
        split = clip.get("split")
        require(split in ("development", "held_out"), f"{name}: unknown split")
        for key in (("group", clip["group"]), ("file", clip["file"]), ("hash", sha)):
            require(groups.setdefault(key, split) == split, f"{name}: split leakage")
        require(files.setdefault(clip["file"], sha) == sha, f"{name}: conflicting source hashes")
        require(clip.get("review") in ("draft", "confirmed"), f"{name}: missing review state")
        for key in ("begin_ms", "end_ms", "duration_ms"):
            require(milliseconds(clip.get(key)), f"{name}: invalid {key}")
        begin, end = clip["begin_ms"], clip["end_ms"]
        require(begin < end <= clip["duration_ms"], f"{name}: invalid window")
        sources.setdefault(sha, []).append((begin, end))
        require(isinstance(clip.get("events"), list), f"{name}: missing event labels")
        require(clip.get("kind") in ("normal", "event") and
                (clip["kind"] == "event") == bool(clip["events"]), f"{name}: inconsistent kind")
        previous = {}
        for event in clip["events"]:
            require(isinstance(event, dict) and identifier(event.get("person")), f"{name}: missing person")
            require(event.get("kind") in ("fall", "incident"), f"{name}: unknown event")
            times = [event.get(k) for k in ("onset_ms", "down_ms", "until_ms")]
            require(all(map(milliseconds, times)), f"{name}: invalid event times")
            onset, down, until = times
            person = event["person"]
            require(previous.get(person, begin) <= onset <= down < until <= end,
                    f"{name}: unordered, overlapping or out-of-window event for {person}")
            previous[person] = until
    for windows in sources.values():
        windows.sort()
        for left, right in zip(windows, windows[1:]):
            require(left[1] <= right[0], "overlapping coverage of one source")


def load_labels(path: Path, *, verify_media=False):
    labels = json.loads(path.read_text(encoding="utf-8"))
    validate(labels)
    if verify_media:
        checked = {}
        root = path.resolve().parent
        for clip in labels["clips"]:
            video = (root / clip["file"]).resolve()
            require(video.is_relative_to(root), "source outside benchmark")
            if video not in checked:
                with video.open("rb") as stream:
                    checked[video] = hashlib.file_digest(stream, "sha256").hexdigest()
            require(checked[video] == clip["sha256"], f"{clip['id']}: source changed")
    return labels


def digest(labels):
    return hashlib.sha256(json.dumps(labels, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()
