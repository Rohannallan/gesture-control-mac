"""Build one reproducible Batch 1 scene without rendering it."""
import argparse
import json
from pathlib import Path
import sys

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from character import animate, interest_point, make_person, TRIALS
from spec import FPS, SEQUENCES, SIZE, frame, settings
from stage import add_cameras, add_lighting, add_room


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("id", choices=SEQUENCES)
    parser.add_argument("version", type=int, choices=range(1, 5))
    parser.add_argument("seed", type=int)
    parser.add_argument("--dataset", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    dataset = args.dataset.resolve()
    run = settings(args.id, args.version, args.seed)
    folder = dataset / run["folder"]
    folder.mkdir(parents=True, exist_ok=True)
    sequence = SEQUENCES[args.id]

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new("Living room environment")
    scene.render.fps = FPS
    scene.render.resolution_x, scene.render.resolution_y = SIZE
    scene.render.resolution_percentage = 100
    scene.frame_start, scene.frame_end = 0, frame(sequence.seconds) - 1
    scene.unit_settings.system = "METRIC"
    bpy.context.preferences.filepaths.save_version = 0

    floor, zones = add_room(run)
    cameras = add_cameras(scene, run, interest_point(run))
    add_lighting(scene, run["lighting"][0])
    body, rig = make_person(dataset / "assets", run["person"], args.seed)
    animate(scene, body, rig, run, dataset / "assets")

    events = []
    if sequence.incident:
        onset = next(frame(time) for time, posture in sequence.timeline if posture == "falling")
        events.append({
            "person_id": run["person"]["id"], "kind": sequence.incident, "onset": onset,
            "on_floor": frame(sequence.impact),
            "gets_up": frame(sequence.recovery) if sequence.recovery is not None else None,
        })
    scene["batch1"] = json.dumps({
        "settings": run,
        "cameras": cameras, "floor": floor, "zones": zones, "people": [run["person"]],
        "events": events, "timeline": sequence.timeline,
        "motion_trials": TRIALS[args.id],
    }, allow_nan=False)
    scene.frame_set(0)
    bpy.ops.wm.save_as_mainfile(filepath=str(folder / "scene.blend"))


if __name__ == "__main__":
    main()
