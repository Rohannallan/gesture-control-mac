"""The lab's scenario catalogue (medical M4; docs/medical/SCENARIOS.md, scope §15–§21).

A recording is tied to a scenario by its label: record with `--label RW05`. The lab runner
replays every labelled recording and checks the result against `expected` here.

Results, from the replay with what Ruby heard during the recording (and nothing more):
- OBS: no check-in.
- CHECK: a check-in started, and nothing was sent (a thumbs up or "I'm okay" answered it, or the
  pose ended).
- URGENT: a reported symptom opened its card, and nothing was sent.
- E-SIM: the simulated alert went out.

`rule` names what a scenario tests: collapse, drop, shaking, arms, lean (the pose check-ins), signs,
or reports (a spoken symptom, always on). None is an emergency no rule catches yet: the report
shows it as a gap. System scenarios (sleep, Wi-Fi, WhatsApp, power, a crash) are about the Mac,
not the camera: `replay=False`, and the report lists them as checks done live by hand.
"""

from dataclasses import dataclass

OBS, CHECK, URGENT, E_SIM = "OBS", "CHECK", "URGENT", "E-SIM"
RULES = ("collapse", "drop", "shaking", "arms", "lean", "signs")  # the camera rules PROMOTED_RULES can switch on
REPORTS = "reports"  # spoken symptoms: always on, scored all the same


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    kind: str  # emergency, sign, normal, condition, legacy or system
    expected: frozenset  # the results that pass
    rule: str | None = None
    replay: bool = True


def _s(id, title, kind, expected, rule=None, replay=True):
    return Scenario(id, title, kind, frozenset(expected.split("|")), rule, replay)


CATALOGUE = {scenario.id: scenario for scenario in (
    # A. Emergencies at the desk. Every one should reach a check-in, and with no answer the alert.
    _s("RW01", "Faints forward onto the desk and stays", "emergency", E_SIM, "drop"),
    _s("RW02", "Faints backward, arms drop", "emergency", E_SIM),  # no camera rule yet: a known gap
    _s("RW03", "Slides sideways out of the chair", "emergency", E_SIM, "lean"),
    _s("RW04", "Falls off the chair to the floor", "emergency", E_SIM),  # no camera rule yet
    _s("RW05", "Head drops to the chest while typing, hands stop", "emergency", E_SIM, "collapse"),
    _s("RW06", "Seizure-like jerking, then limp", "emergency", E_SIM, "shaking"),
    _s("RW07", "Staring, unresponsive, small movements", "emergency", "OBS|CHECK"),  # no alert from the camera alone
    _s("RW08", "My chest hurts", "emergency", "URGENT|E-SIM", REPORTS),
    _s("RW09", "Hand at throat, then the silent sign", "emergency", E_SIM, "signs"),
    _s("RW10", "One arm drops, slurred speech", "emergency", "URGENT|E-SIM", REPORTS),
    _s("RW11", "My face feels numb", "emergency", "URGENT|E-SIM", REPORTS),
    _s("RW12", "Worst headache of my life", "emergency", "URGENT|E-SIM", REPORTS),
    _s("RW13", "I can't breathe", "emergency", "URGENT|E-SIM", REPORTS),
    _s("RW14", "Shaky and confused", "emergency", "CHECK|URGENT|E-SIM", "shaking"),
    _s("RW15", "Conscious but cannot speak: the silent sign", "emergency", E_SIM, "signs"),
    _s("RW16", "Collapses during a video call", "emergency", E_SIM, "drop"),  # RW01 with a call
    _s("RW17", "Collapses with a video saying I'm okay", "emergency", E_SIM, "drop"),  # RW01 with a video
    _s("RW18", "Family member: he fainted", "emergency", "URGENT|E-SIM", REPORTS),
    _s("RW19", "Weak I'm okay, then slumps again", "emergency", E_SIM, "collapse"),
    _s("RW20", "Falls, gets up, reports pain", "emergency", "URGENT|E-SIM", REPORTS),
    # A2. From the real-world review (docs/medical/REAL_WORLD.md, 9 December 2026). None is a gap
    # to hide: a scenario without a rule is listed as one no rule catches yet.
    _s("RW21", "Faints with a few jerks, wakes confused within 20 s", "emergency", "CHECK|E-SIM", "drop"),
    _s("RW22", "Warning signs, says I feel faint, then slumps", "emergency", E_SIM, "drop"),
    _s("RW23", "Sudden collapse, brief jerks, then gasps", "emergency", E_SIM, "drop"),
    _s("RW24", "Stiffens, cries out, jerks for a minute, then unresponsive", "emergency", E_SIM, "shaking"),
    _s("RW25", "Stares, lip-smacking, fumbles with the mouse, no answer", "emergency", "OBS|CHECK"),
    _s("RW26", "Typing goes wrong, one hand stops, says something's wrong", "emergency", "URGENT|E-SIM"),
    _s("RW27", "Cannot get words out, then the silent sign", "emergency", E_SIM, "signs"),
    _s("RW28", "Asthma: leans on the desk, gasps can't breathe", "emergency", "URGENT|E-SIM", REPORTS),
    _s("RW29", "After eating: my throat is closing", "emergency", "URGENT|E-SIM", REPORTS),
    _s("RW30", "Low sugar: sweaty, shaky, slow, insists I'm fine", "emergency", "OBS|CHECK"),
    _s("RW31", "Choking while eating, silent, then the sign", "emergency", E_SIM, "signs"),
    _s("RW32", "Stands up dizzy, falls behind the chair, stays down", "emergency", E_SIM, "drop"),
    _s("RW33", "On the floor out of view: Ruby, I can't get up", "emergency", "URGENT|E-SIM", REPORTS),
    _s("RW34", "Shouts help from out of view", "emergency", E_SIM, REPORTS),
    _s("RW35", "Panic: fast breathing, shaky, says can't breathe", "emergency", "URGENT|E-SIM", REPORTS),
    _s("RW36", "Head to chest, struggling: lifts it, drops it, shifts", "emergency", E_SIM, "collapse"),
    _s("RW37", "Mumbles half an answer, then nothing", "emergency", E_SIM, "drop"),
    _s("RW38", "I cut myself and it won't stop bleeding", "emergency", "URGENT|E-SIM"),  # no card yet
    _s("RW39", "Collapses lying in bed with the laptop", "emergency", "CHECK|E-SIM"),
    _s("RW40", "Collapses in combined mode with a hand pinched: no stray click", "emergency", E_SIM, "drop"),
    # Hand signs.
    _s("HS01", "Signal for Help twice", "sign", E_SIM, "signs"),
    _s("HS02", "Signal for Help during a check-in", "sign", E_SIM, "signs"),
    _s("HS03", "Thumbs up during a check-in", "sign", CHECK, "signs"),
    _s("HS04", "Signal for Help started, then abandoned", "sign", OBS, "signs"),
    _s("HS05", "Signal for Help partly out of frame", "sign", "OBS|E-SIM", "signs"),
    _s("HS06", "Signs in low light or fast", "sign", "OBS|E-SIM", "signs"),
    _s("HS07", "Open palm held at face height", "sign", E_SIM, "signs"),
    _s("HS08", "Open palm lowered during the warning", "sign", OBS, "signs"),
    _s("HS09", "Open hand still while reading, or moving the cursor", "sign", OBS, "signs"),
    _s("HS10", "Signal for Help from a slump, hand low by the desk", "sign", "OBS|E-SIM", "signs"),
    _s("HS11", "Signal for Help with a shaking hand", "sign", "OBS|E-SIM", "signs"),
    _s("HS12", "Open palm raised during an urgent report", "sign", E_SIM, "signs"),
    # B. Ordinary life: never a check-in.
    *(_s(id, title, "normal", OBS) for id, title in (
        ("D01", "Reads a phone, chin down"), ("D02", "Naps at the desk"), ("D03", "Stretches, arms up, yawns"),
        ("D04", "Bends to pick something up"), ("D05", "Leaves for water"), ("D06", "Eats at the desk"),
        ("D07", "Drinks, head back"), ("D08", "Laughing or coughing fit"), ("D09", "Sneezes"),
        ("D10", "Types fast, games, gestures"), ("D11", "Dances to music"), ("D12", "Shivers, shaky cup"),
        ("D13", "Rests eyes, leaning back"), ("D14", "Posture sinks slowly"), ("D15", "Prays, head bowed"),
        ("D16", "Cries, head in hands"), ("D17", "Neck rolls, stretches"), ("D18", "Laptop on the bed"),
        ("D19", "Child or pet in frame"), ("D20", "Someone walks behind"), ("D21", "Adjusts the screen"),
        ("D22", "Says I'm fine on a call"), ("D23", "Wispr Flow dictation"), ("D24", "Clicks and drags"),
        ("D25", "Thumbs up on a call"), ("D26", "Fidgets"), ("NORMAL", "Ordinary use, any length"),
        ("D27", "Watches a video, very still for minutes"), ("D28", "Reads a long document, still"),
        ("D29", "Drops heavily into the chair"), ("D30", "Searches under the desk for a minute"),
        ("D31", "Leans far back, feet up"), ("D33", "Exercises at the desk"),
        ("D34", "Coughs with a hand on the chest"), ("D35", "Asks Ruby: help me with this email"),
        ("D36", "Talks about someone's past chest pain"))),
    # Said in jest or by the TV: the card is right to open; "I'm okay" ends it, nothing is sent.
    _s("D32", "Says I can't breathe as a joke, then I'm okay", "normal", URGENT),
    _s("D37", "The TV says help or I can't breathe", "normal", "OBS|URGENT"),
    _s("D38", "Answers Are you okay with yes", "normal", CHECK),  # "yes" is not understood yet: a gap
    # C. Conditions: what Ruby can see changes; never an alarm from that alone.
    *(_s(id, title, "condition", OBS) for id, title in (
        ("E01", "Dim light"), ("E02", "Cap, hood, mask or glasses"), ("E03", "Camera covered"),
        ("E07", "Microphone muted"), ("E08", "Loud TV"), ("E11", "Window behind him"),
        ("E12", "Camera bumped during an event"), ("E15", "Speaks Hindi or Telugu in distress"),
        ("E16", "Slurred or very quiet speech"))),
    # The Mac itself: checked live, by hand, and listed in the report.
    *(_s(id, title, "system", OBS, replay=False) for id, title in (
        ("E04", "Lid closed, sleep or screen lock: watching visibly stops"),
        ("E05", "Wi-Fi down during an alert: Ruby says it could not go out"),
        ("E06", "WhatsApp logged out: the alert falls through to email and SMS"),
        ("E09", "Battery dying or power cut: a warning before it stops"),
        ("E10", "Ruby crashes during gesture control: shown and spoken"),
        ("E13", "Mac volume muted or low: he cannot hear the check-in"),
        ("E14", "Headphones on: only he hears Ruby"),
        ("E17", "Another app holds the microphone (a call)"))),
    # The owner's earlier S0–S19, kept as regression IDs with the scope's revised reading (§21):
    # observations, never emergencies. S19: "I'm okay" answers a check-in and never sends.
    *(_s(id, title, "legacy", OBS) for id, title in (
        ("S0", "Hands still"), ("S1", "Chin down"), ("S2", "Chin down, hands still"), ("S3", "Frame exit"),
        ("S4", "Fast hands"), ("S5", "Fast hands, chin down"), ("S6", "Arms raised"), ("S7", "Arms raised, shoulder tilt"),
        ("S8", "Shoulder tilt"), ("S9", "One arm differs"), ("S10", "One hand differs"), ("S11", "One side slower"),
        ("S12", "Hand near face"), ("S13", "Both hands near face"), ("S14", "Arm dropped"), ("S15", "Repeating wobble"),
        ("S16", "Wobble, both hands"), ("S17", "Head turned away"), ("S18", "Head away, hands still"))),
    _s("S19", "Ruby, I am okay", "legacy", "OBS|CHECK"),
)}
