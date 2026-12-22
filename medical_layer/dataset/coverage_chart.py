"""Count which real postures and people the public labels hold, before any photo is downloaded or any network trained."""

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

POSTURES = {"Lay": "lying", "Sit": "sitting", "Stand": "standing", "Walk": "walking", "Run": "running", "Jump": "jumping"}
PEOPLE = {"Person", "Man", "Woman", "Boy", "Girl"}
COMMERCIAL = "https://creativecommons.org/licenses/by/2.0/"
SAME_BOX = 0.5      # overlap from which two label files mean the same person


def rows(path):
    with open(path, newline="", encoding="utf-8", errors="replace") as file:
        yield from csv.DictReader(file)


def names(path):
    with open(path, newline="", encoding="utf-8") as file:
        return {r[0]: r[1] for r in csv.reader(file) if len(r) > 1}


def box(row, end=""):
    return tuple(float(row[k + end]) for k in ("XMin", "YMin", "XMax", "YMax"))


def overlap(a, b):
    wide, high = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if wide <= 0 or high <= 0:
        return 0.0
    area = sum((c[2] - c[0]) * (c[3] - c[1]) for c in (a, b))
    return wide * high / (area - wide * high)


def postures(labels):
    """One entry per person and posture. The same person may be boxed both as a person and as a woman."""
    kinds, what = names(labels / "oidv7-class-descriptions-boxable.csv"), names(labels / "oidv6-attributes-description.csv")
    found = defaultdict(list)
    for split in ("train", "validation", "test"):
        for row in rows(labels / f"oidv6-{split}-annotations-vrd.csv"):
            posture = POSTURES.get(what.get(row["LabelName2"]))
            if row["RelationshipLabel"] == "is" and posture and kinds.get(row["LabelName1"]) in PEOPLE:
                here = box(row, "1")
                if not any(p == posture and overlap(here, b) > SAME_BOX for p, b in found[row["ImageID"]]):
                    found[row["ImageID"]].append((posture, here))
    return found


def described(labels):
    """Photos with every person boxed, with the age and gender a viewer perceived."""
    people = defaultdict(list)
    for split in ("train", "val", "test"):
        for row in rows(labels / f"open_images_extended_miap_boxes_{split}.csv"):
            if row["IsGroupOf"] != "1" and row["IsDepictionOf"] != "1":
                people[row["ImageID"]].append((box(row), row["AgePresentation"], row["GenderPresentation"],
                                               row["IsOccluded"] == "1", row["IsTruncated"] == "1"))
    return people


def open_images(labels):
    found, people = postures(labels), described(labels)
    cleared = {row["ImageID"] for path in labels.glob("*-with-rotation.csv") for row in rows(path)
               if row["License"] == COMMERCIAL}
    count = {p: Counter() for p in POSTURES.values()}
    photos = defaultdict(set)
    for image, entries in found.items():
        for posture, here in entries:
            tally = count[posture]
            tally["people"] += 1
            if image not in cleared:
                tally["not_cleared"] += 1
                continue
            photos[posture].add(image)
            best = max(people.get(image, ()), key=lambda p: overlap(here, p[0]), default=None)
            if best is None or overlap(here, best[0]) <= SAME_BOX:
                continue
            tally["described"] += 1
            tally[f"age {best[1]}"] += 1
            tally[f"gender {best[2]}"] += 1
            tally["partly hidden"] += best[3]
            tally["cut off by the photo"] += best[4]
    everyone = [p for group in people.values() for p in group]
    return dict(postures={p: dict(c, cleared_photos=len(photos[p])) for p, c in count.items()},
                described_people=len(everyone), described_photos=len(people),
                ages=Counter(p[1] for p in everyone), genders=Counter(p[2] for p in everyone))


def rare(labels):
    """Photos a person checked and confirmed for a rarer word. These have no box and may not show a person."""
    words, count = names(labels / "oidv7-class-descriptions.csv"), defaultdict(set)
    for row in rows(labels / "rare-imagelabels.csv"):
        if float(row["Confidence"]) == 1 and row["Source"] != "machine":
            count[words[row["LabelName"]]].add(row["ImageID"])
    return {k: len(v) for k, v in sorted(count.items(), key=lambda kv: -len(kv[1]))}


def videos(root):
    """Seconds of each labelled activity in the GMDCSA24 clips. An entry without readable times is counted apart."""
    seconds, clips, light, unread, subjects = Counter(), Counter(), Counter(), 0, set()
    for path in sorted(root.glob("**/Subject */*.csv")):
        subjects.add(path.parent.name)
        for raw in rows(path):
            row = {k.strip(): (v or "").strip() for k, v in raw.items() if k and not isinstance(v, list)}
            if not row.get("File Name"):
                continue
            clips[path.stem] += 1
            light[row["Time of Recording"]] += 1
            for name, times in re.findall(r"([A-Za-z][A-Za-z ()&/-]*?)\s*\[([^\]]*)", row["Classes"]):
                spans = re.findall(r"([\d.]+)\s*to\s*([\d.]+)", times)
                unread += not spans
                seconds[name.strip()] += sum(max(0.0, float(b) - float(a)) for a, b in spans)
    return dict(subjects=len(subjects), clips=clips, light=light, unread=unread,
                seconds={k: round(v, 1) for k, v in seconds.most_common()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labels", type=Path, help="folder with the Open Images and MIAP label files")
    parser.add_argument("gmdcsa24", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    result = dict(format="coverage-01", open_images=open_images(args.labels), rare_photos=rare(args.labels),
                  gmdcsa24=videos(args.gmdcsa24))
    args.out.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
