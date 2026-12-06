"""The lab runner (medical M4): replay labelled recordings through the medical engine.

    .venv/bin/python -m gesture_control.lab_runner            # every labelled recording
    .venv/bin/python -m gesture_control.lab_runner recordings/rw05-take1 recordings/normal-evening

Record a scenario with its catalogue ID as the label, for example in the lab:

    .venv/bin/python -m gesture_control --vertical lab --record rw05-take1 --label RW05

Each recording runs through the same pipeline and the same medical engine (medical.py) as the
live app, on the recorded clock, in the lab scene: alerts are simulated by a sender that cannot
reach the network. What Ruby heard during the recording (a reported symptom, "I'm okay", "send
the alert") is handed to the scene at the moment she heard it; otherwise nobody answers. The report gives each rule its own numbers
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
from gesture_control.recording import Frame, Heard, Placed, Toggle, load
from gesture_control.replay import pipeline_for
from gesture_control.scenarios import CATALOGUE, CHECK, E_SIM, OBS, REPORTS, RULES, URGENT
from gesture_control.sender import SimulatedSender
from gesture_control.signals import to_seconds
from gesture_control.skeleton import LabNarration
from gesture_control.views import recorded_view

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "recordings" / "medical-lab-report.md"

# Which rule started a check-in, by the scene's drill. A manual check is a sign in a replay.
_DRILL_RULES = {"collapse": "collapse", "drop": "drop", "shaking": "shaking", "arms": "arms", "lean": "lean",
                "manual": "signs"}


@dataclass(frozen=True)
class Run:
    name: str
    scenario: str
    seconds: float
    outcome: str
    checkins: tuple  # (seconds from the start, rule)
    alert_at: float | None
    reported: bool = False  # a spoken symptom opened a card


def run(recording, name, scenario):
    """Replay one recording in the lab scene, with what Ruby heard and nothing more."""
    pipeline = pipeline_for(recording)
    narration = LabNarration()
    medical = MedicalWatch()
    sender = SimulatedSender()
    with tempfile.TemporaryDirectory() as folder:
        contacts = Path(folder) / "contacts.json"
        contacts.write_text('{"name": "Rohan"}', encoding="utf-8")
        scene = SandboxAssist(sender, Path(folder) / "log", contacts, lab=True)
        scene.observations = medical.observations
        start, now, checkins, alert_at, phase, urgent = None, 0.0, [], None, "idle", False
        placed, view, upright = False, None, None
        for event in recording.events:
            if isinstance(event, Toggle):
                pipeline.toggle(event.name)
                continue
            if isinstance(event, Placed):
                placed, view, upright = True, event.view, event.upright
                continue
            if isinstance(event, Heard):
                heard_at = to_seconds(event.timestamp_ns)
                if event.kind == "report":
                    card, about = event.argument.split(":", 1)
                    scene.report(card, about == "other", heard_at)
                else:
                    scene.answer(event.kind, heard_at)
                continue
            if not isinstance(event, Frame):
                pipeline.stall(event.timestamp_ns)
                continue
            if not placed:  # a recording made before places were recorded
                placed, view = True, recorded_view(event.raw.camera.source_name)
            result = pipeline.step(event.raw, transform_ready=(event.recorded or {}).get("transform_ready", False))
            now = to_seconds(result.timestamp_ns)
            start = now if start is None else start
            if scene.phase == "idle":
                narration.update(now, event.raw.hands, result.derived, head_enabled=True)
            medical.frame(scene, now, event.raw, result.derived, armed=narration.watching, view=view,
                          upright=upright)
            if scene.phase == "checkin" and phase != "checkin":
                checkins.append((round(now - start, 1), _DRILL_RULES.get(scene.drill, scene.drill)))
            if scene.phase in ("help", "sending", "opened") and phase not in ("help", "sending", "opened"):
                if scene.drill == "manual" and not checkins:
                    checkins.append((round(now - start, 1), "signs"))
            urgent = urgent or scene.phase == "urgent"
            if sender.jobs and alert_at is None:
                alert_at = round(now - start, 1)
            phase = scene.phase
        pipeline.shutdown()
    outcome = E_SIM if sender.jobs else URGENT if urgent else CHECK if checkins else OBS
    return Run(name, scenario, round(now - start, 1) if start is not None else 0.0, outcome, tuple(checkins), alert_at,
               urgent)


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
    lines = ["# Medical lab report", "", "Replays of labelled recordings, with what Ruby heard in each.", "",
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
    for rule in (*RULES, REPORTS):
        events = [item for item in runs if CATALOGUE[item.scenario].rule == rule
                  and CATALOGUE[item.scenario].kind in ("emergency", "sign")]
        caught = sum(item.outcome in CATALOGUE[item.scenario].expected for item in events)
        if rule == REPORTS:  # ordinary talk taken for a symptom
            false = sum(item.reported for item in ordinary)
        else:
            false = sum(1 for item in ordinary for _, by in item.checkins if by == rule)
        rate = f"{false / hours:.1f}" if hours else "no recordings"
        bar = "not set" if GATE_FALSE_CHECKINS_PER_HOUR is None else f"at most {GATE_FALSE_CHECKINS_PER_HOUR}"
        live = "always" if rule == REPORTS else "yes" if rule in PROMOTED_RULES else "no"
        lines.append(f"| {rule} | {caught} of {len(events)} | {hours:.2f} h | {false} | {rate} | {bar} | {live} |")
    gaps = sorted(id for id, scenario in CATALOGUE.items()
                  if scenario.kind == "emergency" and scenario.rule is None and E_SIM in scenario.expected)
    lines += ["", f"Emergencies no rule catches yet: {', '.join(gaps)}."]
    missing = sorted(id for id, scenario in CATALOGUE.items() if scenario.replay
                     and id not in {item.scenario for item in runs})
    by_hand = [f"- {id}: {scenario.title}" for id, scenario in CATALOGUE.items() if scenario.kind == "system"]
    lines += ["", f"Not recorded yet ({len(missing)}): {', '.join(missing)}.", "",
              "Checked live, by hand (about the Mac, not the camera):", *by_hand, "",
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
