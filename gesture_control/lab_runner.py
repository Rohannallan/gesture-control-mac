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
check-in. A take with an onset mark (key `o` while recording) is also timed from the moment the
emergency began: onset to the first check-in or report, and onset to the alert. A take that ends before
its open check-in or report could have sent reads "too short", not a miss. Nothing here promotes a rule: the owner reads the report and adds a rule to
PROMOTED_RULES in config.py.
"""

import argparse
import heapq
import json
import tempfile
from dataclasses import dataclass
from pathlib import Path

from gesture_control.assist import SandboxAssist
from gesture_control.config import CHECKIN_SEND_S, GATE_FALSE_CHECKINS_PER_HOUR, PROMOTED_RULES
from gesture_control.medical import MedicalWatch
from gesture_control.recording import ONSET, WATCH, Frame, Heard, Placed, Seen, Toggle, load
from gesture_control.replay import pipeline_for
from gesture_control.scenarios import CATALOGUE, CHECK, E_SIM, OBS, REPORTS, RULES, URGENT
from gesture_control.sender import SimulatedSender
from gesture_control.signals import to_seconds
from gesture_control.skeleton import LabNarration
from gesture_control.views import FRONT, recorded_view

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
    cameras: int = 1  # 2 when the take's watch/ recording was replayed with it
    onset_at: float | None = None  # the take's onset mark, from the start; None when it has none
    opened_at: float | None = None  # the first check-in or report, from the start

    def too_short(self):
        """It ended before what it opened could have sent: neither a pass nor a miss."""
        return (self.alert_at is None and self.opened_at is not None
                and self.seconds < self.opened_at + CHECKIN_SEND_S)

    def from_onset(self):
        """Onset to the first check-in or report and to the alert, in words for the report."""
        if self.onset_at is None:
            return "no mark"
        parts = [f"{label} +{round(at - self.onset_at, 1)} s" for label, at in
                 (("opened", self.opened_at), ("alert", self.alert_at)) if at is not None]
        return ", ".join(parts) or "nothing"


class _Camera:
    """One camera's recording in a replay: its own pipeline, and what it was last told."""

    def __init__(self, recording):
        self.pipeline = pipeline_for(recording)
        self.placed, self.view, self.upright = False, None, None
        self.name = None  # who its own face check had confirmed (camera_person)
        self.body_seen = False  # its frames carry a body: its pose model ran


def _events(recordings):
    """(role, event) from each camera's recording, on their shared monotonic clock. Each
    recording's own order is kept."""
    def stamp(item):
        event = item[1]
        return event.raw.processed_timestamp_ns if isinstance(event, Frame) else event.timestamp_ns

    return heapq.merge(*([(role, event) for event in recording.events] for role, recording in recordings.items()),
                       key=stamp)


def _main(cameras):
    """The camera the medical layer reads, as the live app chooses it (app.body_camera): the watching
    one, unless it is not in front and the camera with gesture control is, with a body of its own."""
    watch, control = cameras.get("watch"), cameras["control"]
    if watch is None:
        return "control"
    if control.body_seen and control.view == FRONT and watch.view != FRONT:
        return "control"
    return "watch"


def run(recording, name, scenario, watching=None):
    """Replay one recording in the lab scene, with what Ruby heard and nothing more.

    `watching`: the second camera's recording of the same take (its `watch/` folder), or None. The
    medical layer reads one camera and the other adds its own flags only while both cameras' face
    checks had confirmed the same person, as live (medical.combine, owner, 8 December 2026).
    """
    recordings = {"control": recording, **({"watch": watching} if watching is not None else {})}
    cameras = {role: _Camera(item) for role, item in recordings.items()}
    narration = LabNarration()
    medical, other = MedicalWatch(), MedicalWatch()
    sender = SimulatedSender()
    with tempfile.TemporaryDirectory() as folder:
        contacts = Path(folder) / "contacts.json"
        contacts.write_text('{"name": "Rohan"}', encoding="utf-8")
        scene = SandboxAssist(sender, Path(folder) / "log", contacts, lab=True)
        scene.observations = medical.observations
        start, now, checkins, alert_at, phase, urgent, opened_at = None, 0.0, [], None, "idle", False, None
        reading = None  # the camera the medical layer last read
        for role, event in _events(recordings):
            camera = cameras[role]
            if isinstance(event, Toggle):
                camera.pipeline.toggle(event.name)
                continue
            if isinstance(event, Placed):
                camera.placed, camera.view, camera.upright = True, event.view, event.upright
                continue
            if isinstance(event, Seen):
                camera.name = event.name
                continue
            if isinstance(event, Heard):
                heard_at = to_seconds(event.timestamp_ns)
                if event.kind == "report":
                    card, about = event.argument.split(":", 1)
                    scene.report(card, about == "other", heard_at)
                elif event.kind == "quiet":
                    scene.quiet(event.argument, heard_at)
                else:
                    scene.answer(event.kind, heard_at)
                continue
            if not isinstance(event, Frame):
                camera.pipeline.stall(event.timestamp_ns)
                continue
            if not camera.placed:  # a recording made before places were recorded
                camera.placed, camera.view = True, recorded_view(event.raw.camera.source_name)
            camera.body_seen = camera.body_seen or event.raw.body is not None
            result = camera.pipeline.step(event.raw,
                                          transform_ready=(event.recorded or {}).get("transform_ready", False))
            main = _main(cameras)
            if main != reading:  # a name or a sign seen through one camera never carries over
                if reading is not None:
                    medical.reset()
                    other.reset()
                reading = main
            if role != main:
                other.reading(to_seconds(result.timestamp_ns), event.raw, result.derived, view=camera.view,
                              upright=camera.upright, person=camera.name)
                continue
            now = to_seconds(result.timestamp_ns)
            start = now if start is None else start
            seen = cameras.get("watch" if role == "control" else "control")
            also = (other.held(now) if seen is not None and camera.name is not None and seen.name == camera.name
                    else None)
            if scene.phase == "idle":
                narration.update(now, event.raw.hands, result.derived, head_enabled=True)
            medical.frame(scene, now, event.raw, result.derived, armed=narration.watching, view=camera.view,
                          upright=camera.upright, person=camera.name, also=also)
            if scene.phase == "checkin" and phase != "checkin":
                checkins.append((round(now - start, 1), _DRILL_RULES.get(scene.drill, scene.drill)))
            if scene.phase in ("help", "sending", "opened") and phase not in ("help", "sending", "opened"):
                if scene.drill == "manual" and not checkins:
                    checkins.append((round(now - start, 1), "signs"))
            urgent = urgent or scene.phase == "urgent"
            if opened_at is None and (checkins or urgent):
                opened_at = round(now - start, 1)
            if sender.jobs and alert_at is None:
                alert_at = round(now - start, 1)
            phase = scene.phase
        for camera in cameras.values():
            camera.pipeline.shutdown()
    outcome = E_SIM if sender.jobs else URGENT if urgent else CHECK if checkins else OBS
    marks = [to_seconds(note.timestamp_ns) for note in recording.annotations if note.label == ONSET]
    onset_at = round(marks[0] - start, 1) if marks and start is not None else None
    return Run(name, scenario, round(now - start, 1) if start is not None else 0.0, outcome, tuple(checkins), alert_at,
               urgent, len(cameras), onset_at, opened_at)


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
             "| Recording | Scenario | Length | Expected | Result | Check-ins | Alert | From onset | Pass |",
             "|---|---|---|---|---|---|---|---|---|"]
    for item in runs:
        scenario = CATALOGUE[item.scenario]
        checks = ", ".join(f"{rule} at {t} s" for t, rule in item.checkins) or "none"
        alert = f"{item.alert_at} s" if item.alert_at is not None else "none"
        passed = ("yes" if item.outcome in scenario.expected
                  else "too short" if E_SIM in scenario.expected and item.too_short() else "**no**")
        cameras = " (2 cameras)" if item.cameras == 2 else ""
        lines.append(f"| {item.name}{cameras} | {item.scenario} {scenario.title} | {item.seconds} s | "
                     f"{' or '.join(sorted(scenario.expected))} | {item.outcome} | {checks} | {alert} | "
                     f"{item.from_onset()} | {passed} |")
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
        watch = folder / WATCH
        runs.append(run(load(folder), folder.name, scenario, load(watch) if (watch / "manifest.json").exists() else None))
    text = report(runs)
    REPORT.write_text(text, encoding="utf-8")
    print(text)
    print(f"Saved {REPORT}")


if __name__ == "__main__":
    main()
