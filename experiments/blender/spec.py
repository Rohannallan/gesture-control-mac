"""Batch 1 scene choices. Frame zero is the first delivered video frame."""
from dataclasses import dataclass
import random

FPS = 15
SIZE = (1280, 720)
CAMERAS = tuple(f"C{number}" for number in range(1, 7))
KEYPOINTS = (
    "nose", "left_eye", "right_eye", "left_ear", "right_ear",
    "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
    "left_wrist", "right_wrist", "left_hip", "right_hip", "left_knee",
    "right_knee", "left_ankle", "right_ankle",
)


@dataclass(frozen=True)
class Sequence:
    seconds: float
    timeline: tuple
    checks: tuple
    incident: str | None = None
    impact: float | None = None
    recovery: float | None = None


SEQUENCES = {
    "BH01": Sequence(26.5, ((0, "standing"), (5, "falling"), (6.5, "lying")),
                     (2, 5.8, 8), "faint", 6.5),
    "BH02": Sequence(25, ((0, "walking"), (4, "falling"), (5, "lying")),
                     (2, 4.5, 7), "trip", 5),
    "BH05": Sequence(20, ((0, "walking"), (4, "falling"), (5, "lying"),
                           (13, "kneeling"), (15, "crouching"), (17, "standing")),
                     (4.5, 10, 15, 18), "fall_with_recovery", 5, 17),
    "BH07": Sequence(20, ((0, "lying"),), (2, 14)),
    "BN01": Sequence(20, ((0, "sitting"), (4, "lying")), (2, 8, 16)),
    "BN02": Sequence(22, ((0, "kneeling"), (4, "lying"), (16, "kneeling")),
                     (2, 8, 18)),
    "BN03": Sequence(20, ((0, "sitting"),), (2, 12)),
    "BN05": Sequence(14, ((0, "standing"), (4, "bending"), (7, "standing")),
                     (2, 5, 10)),
}

PREVIEWS = (("BH02", 1), ("BH07", 3), ("BN01", 2))


def frame(seconds):
    return round(seconds * FPS)


def settings(scenario_id, version, seed):
    if scenario_id not in SEQUENCES or not 1 <= version <= 4:
        raise ValueError("Use a Batch 1 scenario and a version from 1 to 4.")
    order = list(SEQUENCES).index(scenario_id) * 4 + version - 1
    rng = random.Random(seed)
    # Across the canonical 32 scenes: 5 children, 17 adults and 10 older adults.
    ages = ["child"] * 5 + ["adult"] * 17 + ["older"] * 10
    random.Random(142).shuffle(ages)
    age = ages[order]
    limits = {"child": (1.20, 1.44), "adult": (1.54, 1.90), "older": (1.48, 1.80)}
    clothing = (
        "kurta_pyjama", "salwar_kameez_dupatta", "lungi", "western_casual",
        "saree", "dhoti", "abaya", "burqa",
    )
    person = {
        "id": 1,
        "age_group": age,
        "height_m": round(rng.uniform(*limits[age]), 3),
        "build": ("slim", "medium", "heavy")[order % 3],
        "clothing": "kurta_pyjama" if (scenario_id, version) == ("BH07", 3) or (scenario_id, version) == ("BH02", 1)
        else clothing[order % len(clothing)],
        "skin_tone": 1 + (order * 7) % 10,
    }
    return {
        "id": scenario_id, "version": version, "seed": seed,
        "folder": f"{scenario_id}_v{version:02d}",
        "person": person,
        "distance_m": (1, 2, 4, 6)[version - 1] if scenario_id == "BH07" else None,
        "corner": (0, 1, 2, 3)[version - 1],
        "lighting": ["daylight", "evening"] if version % 2 else ["evening", "dim_lamp"],
        "camera_artifacts": bool(version % 2 == 0),
    }
