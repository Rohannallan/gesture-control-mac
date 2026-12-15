"""Run the Batch 1 preview or full render using the local Blender installation."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic

from spec import PREVIEWS, SEQUENCES, settings

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent.parent
DATASET = ROOT / "datasets" / "blender"
DEFAULT_BLENDER = Path("/Applications/Blender.app/Contents/MacOS/Blender")
PREVIEW_SEEDS = {("BH02", 1): 72001, ("BH07", 3): 73003, ("BN01", 2): 81002}


def runs(preview):
    plan = PREVIEWS if preview else [(name, version) for name in SEQUENCES for version in range(1, 5)]
    for name, version in plan:
        number = list(SEQUENCES).index(name)
        seed = PREVIEW_SEEDS.get((name, version), 100000 + number * 100 + version)
        yield settings(name, version, seed)


def manifest_entry(dataset, data):
    destination = dataset / "scenes.json"
    rows = json.loads(destination.read_text(encoding="utf-8")) if destination.exists() else []
    rows = [row for row in rows if row["folder"] != data["folder"]]
    rows.append(data)
    temporary = destination.with_suffix(".json.new")
    temporary.write_text(json.dumps(sorted(rows, key=lambda row: row["folder"]), indent=2) + "\n",
                         encoding="utf-8")
    temporary.replace(destination)


def blender_process(command, environment, logfile):
    with logfile.open("w", encoding="utf-8") as log:
        subprocess.run(command, env=environment, cwd=ROOT, stdout=log,
                       stderr=subprocess.STDOUT, check=True)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("phase", choices=("plan", "build", "preview", "render"))
    parser.add_argument("--blender", type=Path, default=DEFAULT_BLENDER)
    parser.add_argument("--threads", type=int, default=6)
    parser.add_argument("--opencv-python", type=Path, default=ROOT / ".venv" / "bin" / "python")
    args = parser.parse_args()
    plan = list(runs(args.phase == "preview"))
    if args.phase == "plan":
        print(json.dumps(plan, indent=2))
        return
    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["BLENDER_USER_RESOURCES"] = str(DATASET / "assets" / "blender_config")
    command = [str(args.blender), "-b", "-t", str(args.threads), "--python-exit-code", "1"]
    started = monotonic()
    for run in plan:
        folder = DATASET / run["folder"]
        folder.mkdir(parents=True, exist_ok=True)
        start = monotonic()
        print(f"{args.phase} {run['folder']}", flush=True)
        blender_process(command + ["--factory-startup", "-P", str(SCRIPTS / "build_scene.py"),
                                   "--", run["id"], str(run["version"]), str(run["seed"]),
                                   "--dataset", str(DATASET)], environment, folder / "build.log")
        if args.phase == "build":
            continue
        preview = args.phase == "preview"
        conditions = []
        for index, preset in enumerate(run["lighting"]):
            log = f"{args.phase}_{preset}.log"
            export = [str(folder / "scene.blend"), "-P", str(SCRIPTS / "export_scene.py"),
                      "--", "--lighting", preset]
            if preview:
                export.append("--preview")
                output = folder / "label_check" / preset
            else:
                output = folder if index == 0 else folder / f"lighting_{preset}"
            blender_process(command + export, environment, folder / log)
            conditions.append({"lighting": preset, "folder": str(output.relative_to(DATASET))})
        manifest_entry(DATASET, {**run, "state": "label_check" if preview else "rendered",
                                 "exports": conditions, "elapsed_s": round(monotonic() - start, 2)})
    if args.phase == "preview":
        subprocess.run([str(args.opencv_python), "-B", str(SCRIPTS / "verify_labels.py"), str(DATASET)],
                       check=True, cwd=ROOT)
    print(f"{len(plan)} scenes in {monotonic() - started:.1f} s", flush=True)


if __name__ == "__main__":
    main()
