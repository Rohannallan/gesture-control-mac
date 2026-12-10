"""MOT17 with a crowd camera's two finders merged (plan step 2): the crowd finder on every frame read,
the small finder on every `often`th frame read; boxes of one person (IoU 0.3) kept from the surer finder.
Writes cache-ground-<often>.pkl beside the crowd and small caches, for track_variants.

    PYTHONPATH=. .venv/bin/python experiments/ground_merge.py 3 1 2 3
(read every 3rd frame; small finder on every 1st, 2nd, 3rd of those)
"""

import pickle
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from emergency.people import _iou  # noqa: E402

TAKES = Path("datasets/public/takes/mot17")
SEQUENCES = ("MOT17-02-FRCNN", "MOT17-04-FRCNN", "MOT17-09-FRCNN", "MOT17-11-FRCNN", "MOT17-13-FRCNN")


def merge(crowd, small, apart=0.3):
    """The crowd finder's boxes, kept as they are; a small-finder person overlapping one (IoU `apart`)
    only raises its score, and one overlapping none is added."""
    kept = [list(person) for person in crowd]
    for person in small:
        same = [row for row in kept if _iou(person[0], row[0]) >= apart]
        if same:
            best = max(same, key=lambda row: _iou(person[0], row[0]))
            best[1] = max(best[1], person[1])
        else:
            kept.append(list(person))
    return [tuple(row) for row in kept]


def main(every, *often):
    for name in SEQUENCES:
        crowd = pickle.loads((TAKES / name / "cache-crowd-608.pkl").read_bytes())
        small = {index: people for index, _, people in
                 pickle.loads((TAKES / name / "cache-people-m2-epoch05.pkl").read_bytes())}
        for step in often:
            rows = [(index, stamp, merge(people, small[index]) if index % (every * step) == 0 else people)
                    for index, stamp, people in crowd]
            (TAKES / name / f"cache-ground-{step}.pkl").write_bytes(pickle.dumps(rows))


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
