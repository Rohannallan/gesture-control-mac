"""The medical scene: a check-in, a request for help, and the note to emergency contacts.

One class runs in two places. In the lab (the sandbox) a performed pose can open the scene,
and staying in the pose or leaving the picture hands Ruby's note to a sender that cannot reach
the network. In the medical layer (production) only rules that have passed the lab may act; in
M0 none has, so a pose is an observation and only an explicit request for help sends the note.
The sender delivers it. Nothing here decides the words or watches a second route.
"""

import json
from pathlib import Path

from gesture_control.config import PINCH_ENTER
from gesture_control.places import distance_text
from gesture_control.sender import LAB_INCIDENT_PREFIX, job_from_contacts

# Lab performances, not medical thresholds. Pitch is degrees, negative toward the chest.
# Speed is in fractions of the camera picture per second.
COLLAPSE_PITCH = -20.0
STILL_SPEED = 0.35
SHAKE_SPEED = 0.9
COLLAPSE_HOLD_S = 6.0
SHAKE_HOLD_S = 3.0
ARMS_HOLD_S = 3.0
LEAN_TILT_DEG = 12.0
LEAN_HOLD_S = 3.0
COLLAPSE_CONTINUE_S = 6.0
SHAKE_CONTINUE_S = 3.0
ARMS_CONTINUE_S = 3.0
LEAN_CONTINUE_S = 3.0
BREAK_S = 1.0
ABSENT_SEND_S = 15.0

_CHECKIN = {
    "collapse": "Are you okay? Do you need help?",
    "shaking": "Your hands are shaking. Are you okay? Do you need help?",
    "arms": "Both arms are up. Are you okay? Do you need help?",
    "lean": "Your shoulders are tilted. Are you okay? Do you need help?",
}
_HELP = {
    "collapse": "I'm with you. Call 112 from your phone if you need an ambulance. "
                "I'm contacting your emergency contacts.",
    "shaking": "I'm with you. Sit if you can. Call 112 from your phone if you need an ambulance. "
               "I'm contacting your emergency contacts.",
    "arms": "I'm with you. You can lower your arms. Call 112 from your phone if you need an ambulance. "
            "I'm contacting your emergency contacts.",
    "lean": "I'm with you. You can sit up straight. Call 112 from your phone if you need an ambulance. "
            "I'm contacting your emergency contacts.",
    "manual": "I'm with you. Call 112 from your phone if you need an ambulance. "
              "I'm contacting your emergency contacts.",
}


def load_contacts(path):
    """(your name, people, groups). A missing file is empty."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return "", [], []
    if not isinstance(data, dict):
        return "", [], []
    contacts = []
    for row in data.get("contacts") or []:
        if not isinstance(row, dict):
            continue
        contacts.append({
            "name": str(row.get("name") or "").strip(),
            "whatsapp": _digits(row.get("whatsapp")),
            "email": str(row.get("email") or "").strip(),
            "sms": _digits(row.get("sms")),
        })
    groups = []
    for row in data.get("groups") or []:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name") or "").strip()
        if name:
            groups.append({"name": name, "search": str(row.get("search") or name).strip()})
    return str(data.get("name") or "").strip(), contacts, groups


def practice_message(name, noticed=None, *, position=None, pin=None, contacts=None,
                     hospital=None, hospital_map=None, lab=False, subject=None):
    """The note sent to emergency contacts. The baseline shape, with gaps left blank.

    `noticed` is what Ruby saw or heard, in ordinary words. The sender does not add it.
    The note claims nothing Ruby did not observe: not that he cannot respond, not a cause.
    `subject` is who may need help when that is not the owner `name`, or not known to be.
    """
    who = name or "Rohan"
    detected = noticed or "I could not describe what I saw."
    backup = _backup_contacts(contacts)
    if not backup:
        call = f"Please call {who} now. If no answer in 2 min, call 112."
    elif " or " in backup:
        call = f"Please call {who} now. If no answer in 2 min, call {backup}, or 112."
    else:
        call = f"Please call {who} now. If no answer in 2 min, call {backup} or 112."
    return "\n".join([
        *(["LAB TEST. This is not a real alert.", ""] if lab else []),
        f"Hi, I am Ruby. {who}'s assistant.",
        "",
        f"{subject or who} may need help.",
        f"What happened: {detected}",
        "",
        _location_line(who, position, pin),
        call,
        "",
        _department_line(hospital, hospital_map),
        f"Ruby will message again if {who} responds." if not subject or subject == who
        else "Ruby will message again if they respond.",
    ])


def follow_up_message(name, *, lab=False):
    """The note sent after he responds. His word that he is okay is passed on, not judged."""
    who = name or "Rohan"
    return "\n".join([
        *(["LAB TEST. This is not a real alert.", ""] if lab else []),
        f"Hi, I am Ruby. {who}'s assistant.",
        "",
        f"{who} has responded. He says he is okay.",
        "Please still check on him when you can.",
    ])


_POSE_NOTICED = {
    "collapse": "His chin stayed down and his hands stayed still.",
    "shaking": "Both of his hands kept moving fast.",
    "arms": "Both of his arms stayed up.",
    "lean": "His shoulders stayed tilted.",
}
# The phases of an incident, as Ruby's conversation is told them.
_PHASE_WORDS = {"checkin": "asking if he is okay", "help": "getting him help",
                "sending": "sending the alert", "opened": "alert delivered"}


def what_ruby_noticed(drill, reason):
    """The reason for the note, in ordinary words. No measurements."""
    pose = _POSE_NOTICED.get(drill)
    if reason == "asked" and pose is None:
        sentences = ["He asked me for help."]
    elif reason == "asked":
        sentences = ["He asked me for help.", pose]
    elif reason == "confirmed" and pose is None:
        sentences = ["He told me to send this."]
    elif reason == "confirmed":
        sentences = ["He told me to send this.", pose]
    elif reason == "absent":
        sentences = [pose or "I had started a check.", "He then left the camera and did not answer."]
    else:
        sentences = [pose or "I had started a check.", "He stayed like that and did not answer."]
    return " ".join(sentence for sentence in sentences if sentence)


_POSE_OBSERVED = (("collapse", "chin down, hands still"), ("shaking", "both hands moving fast"),
                  ("arms", "both arms up"), ("lean", "shoulders tilted"))


def observed_words(**flags):
    """The active poses as short words for the screen. All of them, none chosen over another."""
    return [words for name, words in _POSE_OBSERVED if flags.get(name)]


def pose_flags(derived):
    """(in frame, chin down, fast hands, both arms up, shoulders tilted) from one derived frame."""
    head = derived.head
    head_visible = head is not None and head.pitch_deg is not None
    pitch = head.pitch_deg if head_visible else None
    motions = []
    for hand in derived.hands:
        pinching = hand.index_pinch_ratio is not None and hand.index_pinch_ratio < PINCH_ENTER
        motions.append((hand.speed, pinching))
    body = getattr(derived, "body", None)
    present = head_visible or bool(motions) or body is not None
    still = [(speed is None or speed < STILL_SPEED) and not pinching for speed, pinching in motions]
    collapse = bool(head_visible and pitch is not None and pitch <= COLLAPSE_PITCH and all(still))
    shaking = bool(len(motions) >= 2 and all(
        speed is not None and speed >= SHAKE_SPEED and not pinching for speed, pinching in motions))
    arms = bool(body is not None and body.arms_raised)
    tilt = None if body is None else getattr(body, "shoulder_tilt_deg", None)
    lean = bool(tilt is not None and abs(tilt) >= LEAN_TILT_DEG)
    return present, collapse, shaking, arms, lean


class SandboxAssist:
    """The medical scene. `sender` takes one finished job and later reports who received it.

    `lab` is the sandbox: poses open check-ins and escalate, and every incident id carries the
    lab prefix that the real sender refuses. Production (`lab=False`) acts only on an explicit
    request until a pose rule has passed the lab.
    """

    def __init__(self, sender, log_dir, contacts_path, places=None, *, lab=True):
        self.lab = lab
        self.person = None  # who is in view (face_id.Person), or None when face recognition is off
        self._sender = sender
        self._log_dir = Path(log_dir)
        self._name, self._contacts, self._groups = load_contacts(contacts_path)
        self._places = places if places is not None else _QuietPlaces()
        self.phase = "idle"  # idle, checkin, help, sending, opened
        self.drill = None
        self.banner = None
        self._since = {}
        self._pose_since = None
        self._broken = None
        self._lost = False
        self._absent_since = None
        self._incident = None
        self._jobs = 0
        self._reason = None
        self._reached = ()
        self._followed = False
        self._wants_follow_up = False
        self._sending_follow_up = False

    def reset(self):
        if self.phase == "sending" and self._incident:
            self._sender.cancel(self._incident)
        self.phase = "idle"
        self.drill = None
        self.banner = None
        self._since.clear()
        self._pose_since = None
        self._broken = None
        self._lost = False
        self._absent_since = None
        self._incident = None
        self._reason = None
        self._reached = ()
        self._followed = False
        self._wants_follow_up = False
        self._sending_follow_up = False

    def summary(self):
        """The open incident, for Ruby's conversation: where it stands, what she noticed, who has it.

        None when nothing is open. Only the alert's own reports name who was reached.
        """
        if self.phase == "idle":
            return None
        if self.phase == "checkin":
            noticed = _POSE_NOTICED.get(self.drill, "")
        else:
            noticed = what_ruby_noticed(self.drill, self._reason)
        incident = {"phase": ("telling his contacts he is okay" if self._sending_follow_up
                              else _PHASE_WORDS[self.phase]),
                    "noticed": noticed, "person": self._subject()}
        if self._reached:
            incident["reached"] = list(self._reached)
        return incident

    def prepare(self):
        """Start the place lookup when the lab opens, so Location Services can ask before a pose."""
        self._places.start()

    def step(self, now, *, armed, present, collapse, shaking, arms=False, lean=False):
        """Advance the pose. Armed is false until the lab has finished naming a hand."""
        if self.phase == "sending":
            report = self._sender.take_report(self._incident)
            if report is None:
                return []
            if self._sending_follow_up:
                return self._accept_follow_up(report)
            return self._accept(report)
        if self.phase == "idle":
            if not armed or not self.lab:
                return []
            collapsed = self._held(now, "collapse", collapse, COLLAPSE_HOLD_S)
            shook = self._held(now, "shaking", shaking and not collapse, SHAKE_HOLD_S)
            raised = self._held(now, "arms", arms and not collapse and not shaking, ARMS_HOLD_S)
            tilted = self._held(now, "lean", lean and not collapse and not shaking and not arms, LEAN_HOLD_S)
            if collapsed:
                return self._begin("collapse", now)
            if shook:
                return self._begin("shaking", now)
            if raised:
                return self._begin("arms", now)
            if tilted:
                return self._begin("lean", now)
            return []
        if self.phase != "checkin":
            return []
        if not present:
            self._pose_since = None
            self._broken = None
            if self._absent_since is None:
                self._absent_since = now
            if now - self._absent_since >= ABSENT_SEND_S - 1e-6 and self.phase != "opened":
                return self._enter_help(now, send=True, reason="absent")
            if self._lost:
                return []
            self._lost = True
            return [self._say("I can't see you.")]
        self._lost = False
        self._absent_since = None
        performing = {"collapse": collapse, "shaking": shaking, "arms": arms, "lean": lean}.get(self.drill, False)
        if performing:
            self._broken = None
            if self._pose_since is None:
                self._pose_since = now
            hold = {"collapse": COLLAPSE_CONTINUE_S, "shaking": SHAKE_CONTINUE_S,
                    "arms": ARMS_CONTINUE_S, "lean": LEAN_CONTINUE_S}.get(self.drill, COLLAPSE_CONTINUE_S)
            if now - self._pose_since >= hold - 1e-6:
                return self._enter_help(now, send=True, reason="stayed")
            return []
        if self._broken is None:
            self._broken = now
            return []
        if now - self._broken >= BREAK_S - 1e-6:
            return self._end(now, "You moved. I'll keep watching.", "cancelled")
        return []

    def answer(self, kind, now):
        """`okay`, `help`, or `confirm` from Ruby."""
        if self.phase == "sending":
            if self._sending_follow_up:
                return [self._say("I'm telling your contacts that you are okay.")]
            if kind == "okay":
                self._sender.cancel(self._incident)
                self._wants_follow_up = True
                return [self._say("All right. I'll stop the contacts that have not been reached.")]
            return [self._say("The alert is still going out.")]
        if kind == "okay":
            if self.phase == "idle":
                return [self._say("I'm glad. I'm watching.")]
            if self.phase == "opened" and self._reached and not self._followed:
                return self._send_follow_up()
            return self._end(now, "All right. I'm here.", "okay")
        if kind == "help":
            if self.phase == "opened":
                return [self._say("The alert has already been sent.")]
            self.drill = self.drill or "manual"
            return self._enter_help(now, send=True, reason="asked")
        if kind == "confirm":
            if self.phase not in ("checkin", "help", "opened"):
                return [self._say("Tell me that you need help first.")]
            if self.phase == "opened":
                return [self._say("The alert has already been sent.")]
            if self.phase == "checkin":
                return self._enter_help(now, send=True, reason="confirmed")
            self._reason = "confirmed"
            return self._open(now)
        return []

    def _held(self, now, key, active, seconds):
        if not active:
            self._since.pop(key, None)
            return False
        started = self._since.setdefault(key, now)
        if now - started >= seconds - 1e-6:
            self._since.pop(key, None)
            return True
        return False

    def _begin(self, drill, now):
        self.phase = "checkin"
        self.drill = drill
        self._pose_since = now
        self._broken = None
        self._lost = False
        self._absent_since = None
        self._since.clear()
        self._places.start()
        self._record("checkin", drill=drill)
        return [self._say(_CHECKIN[drill])]

    def _enter_help(self, now, *, send, reason):
        self.phase = "help"
        self._reason = reason
        self._pose_since = None
        self._record("help", drill=self.drill)
        lines = [self._say(_HELP[self.drill or "manual"])]
        if send and self.phase != "opened":
            lines.extend(self._open(now))
        return lines

    def _open(self, now):
        if self.phase == "opened":
            return [self._say("The alert has already been sent.")]
        if self.phase == "sending":
            return [self._say("The alert is still going out.")]
        facts = self._places.wait_facts()
        self._jobs += 1
        incident = f"{self._prefix()}{self.drill or 'manual'}-{self._jobs}"
        noticed = what_ruby_noticed(self.drill, self._reason)
        job = job_from_contacts(
            incident,
            practice_message(self._name, noticed, position=facts.get("position"), pin=facts.get("pin"),
                             contacts=self._contacts, hospital=facts.get("hospital"),
                             hospital_map=facts.get("hospital_map"), lab=self.lab, subject=self._subject()),
            self._contacts, self._groups)
        state = self._sender.submit(job)
        if state == "duplicate":
            self.phase = "opened"
            return [self._say("The alert has already been sent.")]
        self._incident = incident
        self.phase = "sending"
        ready = self._sender.take_report(incident)
        if ready is not None:
            return self._accept(ready)
        self._record("sending", drill=self.drill, incident=incident, noticed=noticed, recipients=[
            {"name": person.name, "channels": [route.channel for route in person.routes]}
            for person in job.recipients
        ])
        return [self._say("I'm sending the alert.")]

    def _accept(self, report):
        self.phase = "opened"
        self._reached = tuple(dict.fromkeys(
            item.name for item in report.attempts if item.status in ("sent", "simulated")))
        self._record("opened", drill=self.drill, incident=report.incident_id, attempts=[
            {"name": item.name, "channel": item.channel, "status": item.status, "detail": item.detail}
            for item in report.attempts
        ])
        lines = [self._say(report.spoken())]
        if self._wants_follow_up and self._reached and not self._followed:
            lines.extend(self._send_follow_up())
        return lines

    def _send_follow_up(self):
        """Tell the people who received the alert that he has responded."""
        if self._followed:
            return [self._say("I've already told your contacts that you are okay.")]
        reached = set(self._reached)
        people = [person for person in self._contacts if person["name"] in reached]
        groups = [group for group in self._groups if group["name"] in reached]
        self._jobs += 1
        incident = f"{self._prefix()}okay-{self._jobs}"
        job = job_from_contacts(incident, follow_up_message(self._name, lab=self.lab), people, groups)
        state = self._sender.submit(job)
        if state == "duplicate":
            self._followed = True
            return [self._say("I've already told your contacts that you are okay.")]
        self._incident = incident
        self._sending_follow_up = True
        self.phase = "sending"
        ready = self._sender.take_report(incident)
        if ready is not None:
            return self._accept_follow_up(ready)
        self._record("followup", drill=self.drill, incident=incident)
        return [self._say("I'm telling your contacts that you are okay.")]

    def _accept_follow_up(self, report):
        sent = any(item.status in ("sent", "simulated") for item in report.attempts)
        self._record("followed", drill=self.drill, incident=report.incident_id, attempts=[
            {"name": item.name, "channel": item.channel, "status": item.status}
            for item in report.attempts
        ])
        self._sending_follow_up = False
        self.phase = "opened"
        self.reset()
        if sent and self.lab:
            return [self._say("Lab: I'd have told your contacts that you are okay. Nothing was sent.")]
        if sent:
            return [self._say("I've told your contacts that you are okay.")]
        return [self._say("I couldn't tell your contacts that you are okay.")]

    def _end(self, now, text, event):
        self._record(event, drill=self.drill)
        self.reset()
        return [self._say(text)]

    @property
    def owner(self):
        """The name in the contacts file: whose contacts these are."""
        return self._name

    def _subject(self):
        """Who may need help. A name only when face recognition has confirmed it."""
        owner = self._name or "Rohan"
        if self.person is None:  # face recognition is off: the owner, as before M1
            return owner
        if self.person.state == "named":
            return self.person.name
        return f"Someone at {owner}'s computer"

    def _prefix(self):
        return LAB_INCIDENT_PREFIX if self.lab else "medical-"

    def _say(self, text):
        self.banner = text
        return text

    def _record(self, event, **fields):
        try:
            self._log_dir.mkdir(parents=True, exist_ok=True)
            row = {"sandbox": self.lab, "event": event, "person": self._subject(), **fields}
            name = "sandbox.jsonl" if self.lab else "medical.jsonl"
            with (self._log_dir / name).open("a", encoding="utf-8") as log:
                log.write(json.dumps(row) + "\n")
        except OSError:
            return


class _QuietPlaces:
    """Used when a test does not want a live location lookup."""

    def start(self):
        return None

    def wait_facts(self, timeout=8):
        return {"position": "", "pin": "", "hospital": None, "hospital_map": ""}


def _location_line(who, position, pin):
    if position and pin:
        return f"{who}'s location: {position}\n{pin}"
    if position or pin:
        return f"{who}'s location: {position or pin}"
    return f"{who}'s location: not available."


def _department_line(hospital, hospital_map=None):
    if hospital and hospital.get("name"):
        parts = [hospital["name"]]
        phone = str(hospital.get("phone") or "").strip()
        if phone:
            parts.append(phone)
        meters = hospital.get("meters")
        if meters is not None:
            parts.append(distance_text(meters))
        return "Nearest emergency department: " + ", ".join(parts) + "."
    if hospital_map:
        return f"Nearest emergency department: {hospital_map}"
    return "Nearest emergency department: not available."


def _backup_contacts(contacts):
    """The people to call if Rohan does not answer. A missing number is left out."""
    parts = []
    for contact in contacts or []:
        name = str(contact.get("name") or "").strip()
        number = _phone_display(contact.get("whatsapp") or contact.get("sms"))
        if name and number:
            parts.append(f"{name}, {number}")
        elif name:
            parts.append(name)
        elif number:
            parts.append(number)
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]
    return ", or ".join(parts)


def _phone_display(digits):
    digits = "".join(character for character in str(digits or "") if character.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        local = digits[2:]
        return f"+91 {local[:5]} {local[5:]}"
    if digits:
        return f"+{digits}"
    return ""


def _digits(value):
    return "".join(character for character in str(value or "") if character.isdigit())
