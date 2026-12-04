"""The lab runner (medical M4): replay labelled recordings through the medical engine.

    .venv/bin/python -m gesture_control.lab_runner            # every labelled recording
    .venv/bin/python -m gesture_control.lab_runner recordings/rw05-take1 recordings/normal-evening

Record a scenario with its catalogue ID as the label, for example in the lab:

    .venv/bin/python -m gesture_control --vertical lab --record rw05-take1 --label RW05

Each recording runs through the same pipeline and the same medical engine (medical.py) as the
live app, on the recorded clock, in the lab scene: alerts are simulated by a sender that cannot
reach the network. Nobody answers Ruby in a replay. The report gives each rule its own numbers
(scope §30): emergencies caught, false check-ins per hour of ordinary life, and the time to the
check-in. Nothing here promotes a rule: the owner reads the report and adds a rule to
PROMOTED_RULES in config.py.
"""

import argparse
import json
import tempfile
from dataclasses import dataclass
from pathlib import Path

from gesture_control.assist import SandboxAssist
from gesture_control.config import GATE_FALSE_CHECKINS_PER_HOUR, PROMOTED_RULES
from gesture_control.medical import MedicalWatch
from gesture_control.recording import Frame, Toggle, load
from gesture_control.replay import pipeline_for
from gesture_control.scenarios import CATALOGUE, CHECK, E_SIM, OBS, RULES
from gesture_control.sender import SimulatedSender
from gesture_control.signals import to_seconds
from gesture_control.skeleton import LabNarration

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "recordings" / "medical-lab-report.md"

# Which rule started a check-in, by the scene's drill. A manual check is a sign in a replay.
_DRILL_RULES = {"collapse": "collapse", "shaking": "shaking", "arms": "arms", "lean": "lean", "manual": "signs"}


@dataclass(frozen=True)
class Run:
    name: str
    scenario: str
    seconds: float
    outcome: str
    checkins: tuple  # (seconds from the start, rule)
    alert_at: float | None


def run(recording, name, scenario):
    """Replay one recording in the lab scene, with nobody answering."""
    pipeline = pipeline_for(recording)
    narration = LabNarration()
    medical = MedicalWatch()
    sender = SimulatedSender()
    with tempfile.TemporaryDirectory() as folder:
        contacts = Path(folder) / "contacts.json"
        contacts.write_text('{"name": "Rohan"}', encoding="utf-8")
        scene = SandboxAssist(sender, Path(folder) / "log", contacts, lab=True)
        scene.observations = medical.observations
        start, now, checkins, alert_at, phase = None, 0.0, [], None, "idle"
        for event in recording.events:
            if isinstance(event, Toggle):
                pipeline.toggle(event.name)
                continue
            if not isinstance(event, Frame):
                pipeline.stall(event.timestamp_ns)
                continue
            result = pipeline.step(event.raw, transform_ready=(event.recorded or {}).get("transform_ready", False))
            now = to_seconds(result.timestamp_ns)
            start = now if start is None else start
            if scene.phase == "idle":
                narration.update(now, event.raw.hands, result.derived, head_enabled=True)
            medical.frame(scene, now, event.raw, result.derived, armed=narration.watching)
            if scene.phase == "checkin" and phase != "checkin":
                checkins.append((round(now - start, 1), _DRILL_RULES.get(scene.drill, scene.drill)))
            if scene.phase in ("help", "sending", "opened") and phase not in ("help", "sending", "opened"):
                if scene.drill == "manual" and not checkins:
                    checkins.append((round(now - start, 1), "signs"))
            if sender.jobs and alert_at is None:
                alert_at = round(now - start, 1)
            phase = scene.phase
        pipeline.shutdown()
    outcome = E_SIM if sender.jobs else (CHECK if checkins else OBS)
    return Run(name, scenario, round(now - start, 1) if start is not None else 0.0, outcome, tuple(checkins), alert_at)


def labelled(folders):
    """(folder, scenario ID) for every recording whose label is in the catalogue."""
    for folder in folders:
        manifest = Path(folder) / "manifest.json"
        if not manifest.exists():
            continue
        label = (json.loads(manifest.read_text(encoding="utf-8")).get("experiment_label") or "").strip().upper()
        if label in CATALOGUE:
            yield Path(folder), label


def report(runs):
    """The lab report as Markdown: every run, then each rule's numbers and the gate."""
    lines = ["# Medical lab report", "", "Replays of labelled recordings. Nobody answers Ruby in a replay.", "",
             "| Recording | Scenario | Length | Expected | Result | Check-ins | Alert | Pass |",
             "|---|---|---|---|---|---|---|---|"]
    for item in runs:
        scenario = CATALOGUE[item.scenario]
        checks = ", ".join(f"{rule} at {t} s" for t, rule in item.checkins) or "none"
        alert = f"{item.alert_at} s" if item.alert_at is not None else "none"
        passed = "yes" if item.outcome in scenario.expected else "**no**"
        lines.append(f"| {item.name} | {item.scenario} {scenario.title} | {item.seconds} s | "
                     f"{' or '.join(sorted(scenario.expected))} | {item.outcome} | {checks} | {alert} | {passed} |")
    lines += ["", "## Rules", "",
              "| Rule | Emergencies caught | Ordinary life | False check-ins | Per hour | Bar | In production |",
              "|---|---|---|---|---|---|---|"]
    ordinary = [item for item in runs if CATALOGUE[item.scenario].kind in ("normal", "condition", "legacy")]
    hours = sum(item.seconds for item in ordinary) / 3600
    for rule in RULES:
        events = [item for item in runs if CATALOGUE[item.scenario].rule == rule
                  and CATALOGUE[item.scenario].kind in ("emergency", "sign")]
        caught = sum(item.outcome in CATALOGUE[item.scenario].expected for item in events)
        false = sum(1 for item in ordinary for _, by in item.checkins if by == rule)
        rate = f"{false / hours:.1f}" if hours else "no recordings"
        bar = "not set" if GATE_FALSE_CHECKINS_PER_HOUR is None else f"at most {GATE_FALSE_CHECKINS_PER_HOUR}"
        lines.append(f"| {rule} | {caught} of {len(events)} | {hours:.2f} h | {false} | {rate} | {bar} | "
                     f"{'yes' if rule in PROMOTED_RULES else 'no'} |")
    missing = sorted(id for id, scenario in CATALOGUE.items() if scenario.replay
                     and id not in {item.scenario for item in runs})
    lines += ["", f"Not recorded yet ({len(missing)}): {', '.join(missing)}.", "",
              "A rule reaches production only when the owner adds it to PROMOTED_RULES in config.py, after "
              "its emergencies are caught and its false check-ins are within the bar (PLAN.md decision 10)."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("recordings", nargs="*", help="recording folders (default: all in recordings/)")
    args = parser.parse_args(argv)
    folders = args.recordings or sorted(path for path in (ROOT / "recordings").iterdir() if path.is_dir())
    runs = []
    for folder, scenario in labelled(folders):
        print(f"Replaying {folder.name} as {scenario}...", flush=True)
        runs.append(run(load(folder), folder.name, scenario))
    text = report(runs)
    REPORT.write_text(text, encoding="utf-8")
    print(text)
    print(f"Saved {REPORT}")


if __name__ == "__main__":
    main()
