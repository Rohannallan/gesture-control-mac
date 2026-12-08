"""The medical scene: a check-in, a request for help, and the note to emergency contacts.

One class runs in two places. In the lab (the sandbox) a performed pose can open the scene,
and staying in the pose or leaving the picture hands Ruby's note to a sender that cannot reach
the network. In the medical layer (production) only rules that have passed the lab may act; in
M0 none has, so a pose is an observation and only an explicit request for help sends the note.
The sender delivers it. Nothing here decides the words or watches a second route.
"""

import json
from pathlib import Path

from gesture_control.cards import CARDS
from gesture_control.config import PROMOTED_RULES, RECOVER_S, URGENT_SEND_S, URGENT_SPEECH_MAX_S
from gesture_control.places import distance_text
from gesture_control.risk import USUAL, advice, reasons, timings
from gesture_control.sender import LAB_INCIDENT_PREFIX, job_from_contacts

# Lab performances, not medical thresholds. Pitch is degrees, negative toward the chest.
# Speed is in fractions of the camera picture per second.
COLLAPSE_HOLD_S = 6.0
SHAKE_HOLD_S = 3.0
ARMS_HOLD_S = 3.0
LEAN_HOLD_S = 3.0
DROP_HOLD_S = 3.0  # stayed down this long after a sudden drop (drop.py)

_CHECKIN = {
    "collapse": "Are you okay? Do you need help?",
    "shaking": "Your hands are shaking. Are you okay? Do you need help?",
    "arms": "Both arms are up. Are you okay? Do you need help?",
    "lean": "Your shoulders are tilted. Are you okay? Do you need help?",
    "drop": "You went down suddenly. Are you okay? Do you need help?",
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
    "drop": "I'm with you. Call 112 from your phone if you need an ambulance. "
            "I'm contacting your emergency contacts.",
    "manual": "I'm with you. Call 112 from your phone if you need an ambulance. "
              "I'm contacting your emergency contacts.",
    "report": "I'm contacting your emergency contacts now. Keep calling 112.",
}


_SIGN_WORDS = {
    "help_again": "I see the help signal. Do it once more to send.",
    "palm_warn": "I see your SOS. Keep your hand up to send, lower it to cancel.",
    "palm_cancel": "Okay. I won't send.",
}
_REASK = "Are you okay? Say I'm okay, or I need help."


def load_contacts(path):
    """(your name, people, groups, others). A missing file is empty.

    `others` holds the emergency contacts of other people Ruby knows by face, by lower-case name:
    {"amma": (people, groups)}, from the file's optional "people" list.
    """
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return "", [], [], {}
    if not isinstance(data, dict):
        return "", [], [], {}
    others = {}
    for row in data.get("people") or []:
        if isinstance(row, dict) and str(row.get("name") or "").strip():
            others[str(row["name"]).strip().lower()] = _contact_lists(row)
    return (str(data.get("name") or "").strip(), *_contact_lists(data), others)


def _contact_lists(data):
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
    return contacts, groups


def practice_message(name, noticed=None, *, position=None, pin=None, contacts=None,
                     hospital=None, hospital_map=None, lab=False, person=None, headline=None, health=()):
    """The note sent to emergency contacts. The baseline shape, with gaps left blank.

    `noticed` is what Ruby saw or heard, in ordinary words. The sender does not add it.
    The note claims nothing Ruby did not observe: not that the person cannot respond, not a cause.
    `name` is the owner, whose assistant Ruby is. `person` is who may need help when that is not
    the owner: a name face recognition confirmed, or "" for someone it could not name. `health` is
    the lines of their health profile they agreed to share (HealthProfile.lines), as they gave them.
    """
    owner = name or "Rohan"
    who = person or owner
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
        f"Hi, I am Ruby. {owner}'s assistant.",
        "",
        f"{headline or _headline(owner, person)} may need help.",
        f"What happened: {detected}",
        *(["", f"About {who} (as they told Ruby):", *health] if health else []),
        "",
        _location_line(who, position, pin),
        call,
        "",
        _department_line(hospital, hospital_map),
        "Ruby will message again if they respond." if person == "" else f"Ruby will message again if {who} responds.",
    ])


def _headline(owner, person):
    if person == "":
        return f"Someone at {owner}'s computer"
    return person or owner


def follow_up_message(name, *, lab=False, person=None):
    """The note sent after the person responds. Their word that they are okay is passed on, not judged."""
    owner = name or "Rohan"
    return "\n".join([
        *(["LAB TEST. This is not a real alert.", ""] if lab else []),
        f"Hi, I am Ruby. {owner}'s assistant.",
        "",
        f"{_headline(owner, person)} has responded and says they are okay.",
        "Please still check on them when you can.",
    ])


# Neutral words: the person in view may be anyone (M1 recognises more than the owner).
_POSE_NOTICED = {
    "collapse": "Their chin stayed down and their hands stayed still.",
    "shaking": "Both of their hands kept moving fast.",
    "arms": "Both of their arms stayed up.",
    "lean": "Their shoulders stayed tilted.",
    "drop": "They went down suddenly and stayed down, with their face out of view.",
}
# The phases of an incident, as Ruby's conversation is told them.
_PHASE_WORDS = {"checkin": "asking if they are okay", "help": "getting them help",
                "urgent": "showing urgent guidance and offering to alert contacts",
                "sending": "sending the alert", "opened": "alert sent; delivery not confirmed"}


# The incident on the profile card (hud.py): a title, and the status when no countdown applies.
_SCREEN = {"checkin": ("CHECKING IN", ""), "urgent": ("URGENT REPORT", ""),
           "help": ("GETTING HELP", "Getting help."), "sending": ("SENDING ALERT", "Sending the alert to contacts."),
           "opened": ("ALERT SENT", "Alert sent. Delivery not confirmed.")}


def what_ruby_noticed(drill, reason, *, hands_seen=True, said=None):
    """The reason for the note, in ordinary words. No measurements.

    `hands_seen` is false when a chin-down check started with no hand in view: then the note
    says so, instead of claiming the hands were still (missing data is not stillness).
    """
    pose = said or _POSE_NOTICED.get(drill)
    if drill == "collapse" and not hands_seen:
        pose = "Their chin stayed down. Their hands were not in view."
    if reason == "asked" and pose is None:
        sentences = ["They asked me for help."]
    elif reason == "asked":
        sentences = ["They asked me for help.", pose]
    elif reason == "confirmed" and pose is None:
        sentences = ["They told me to send this."]
    elif reason == "confirmed":
        sentences = ["They told me to send this.", pose]
    elif reason == "absent":
        sentences = [pose or "I had started a check.", "They then left the camera and did not answer."]
    elif reason == "signed":
        sentences = ["They made a silent help sign.", pose]
    elif reason == "reported":
        sentences = [pose, "They did not tell me they were okay."]
    else:
        sentences = [pose or "I had started a check.", "They stayed like that and did not answer."]
    return " ".join(sentence for sentence in sentences if sentence)


# The sign behind each check-in, for its evidence record.
_DRILL_SIGNS = {"collapse": "chin_down", "shaking": "hands_fast", "arms": "arms_up", "lean": "shoulders_tilted"}


class SandboxAssist:
    """The medical scene. `sender` takes one finished job and later reports who received it.

    `lab` is the sandbox: poses open check-ins and escalate, and every incident id carries the
    lab prefix that the real sender refuses. Production (`lab=False`) acts on explicit
    requests and reports, and on the pose rules and signs the owner promoted (PROMOTED_RULES).
    """

    def __init__(self, sender, log_dir, contacts_path, places=None, *, lab=True, health=None):
        """`health`: a name -> HealthProfile or None (health_profile.KeychainHealth().load)."""
        self.lab = lab
        self._health = health
        self._who = None  # who the incident is about (face_id.Person); None while face recognition is off
        self._sender = sender
        self._log_dir = Path(log_dir)
        self._name, self._contacts, self._groups, self._others = load_contacts(contacts_path)
        self._alerted = ([], [])  # the contacts and groups the open incident's alert went to
        self.observations = None  # the ObservationTracker of the person in view, when one runs
        self._places = places if places is not None else _QuietPlaces()
        self.phase = "idle"  # idle, checkin, urgent, help, sending, opened
        self._incident = None
        self._since = {}
        self._jobs = 0
        self.reset()

    def reset(self):
        if self.phase == "sending" and self._incident:
            self._sender.cancel(self._incident)
        self.phase = "idle"
        self.drill = None
        self.banner = None
        self._since.clear()
        self._recovered_since = None
        self._lost = False
        self._absent_since = None
        self._incident = None
        self._reason = None
        self._reached = ()
        self._followed = False
        self._wants_follow_up = False
        self._sending_follow_up = False
        self._hands_seen = True
        self._asked_at = None  # when Ruby asked; the escalation counts from here
        self._offer = None  # an urgent report's offer line, until Ruby says she has finished saying it
        self._stage = 0  # 0 asked, 1 asked again, 2 said the alert is coming
        self._card = None  # the guidance card of a reported symptom (cards.py), while it applies
        self._about_other = False  # the report was about someone other than the speaker
        self._profile = None  # the health profile of who the incident is about, read when it opens
        self._timings = USUAL  # (ask again, say the alert is coming, send): risk.timings

    @property
    def card(self):
        return CARDS.get(self._card)

    def report(self, card, about_other, now):
        """A reported acute symptom (scope §22 state 3): guidance first, then an offer to alert.

        Ruby has already spoken the card. A report needs no pose and no camera reading, and a
        normal reading never overrides it (§31 rule 6). The alert goes out on its own after
        URGENT_SEND_S unless they say "I'm okay", or at once on "I need help", "send the alert" or a
        help sign. The conversation model never sends it.
        """
        self._card, self._about_other = card, about_other
        if self.phase in ("sending", "opened"):
            self._record("urgent", card=card, about_other=about_other)
            return [self._say("Your contacts already have the alert. Keep calling 112.")]
        self.phase = "urgent"
        self.drill = "report"
        self._asked_at, self._stage = now, 0
        self._read_profile(card)
        self._places.start()
        self._record("urgent", card=card, about_other=about_other, **self._evidence(now))
        self._offer = (f"I'll message your emergency contacts in {round(URGENT_SEND_S)} seconds. "
                       "Say I'm okay to stop me.")
        return [self._say(self._offer)]

    @property
    def holds_cursor(self):
        """True while the cursor should be let go and paused in combined mode: the camera noticed
        something and Ruby has no answer. Someone who spoke (a report, "I need help") or signed is
        awake, and may need the Mac to call for help."""
        noticed = self.drill not in (None, "manual", "report")
        return self.phase == "checkin" or (noticed and self.phase in ("help", "sending", "opened"))

    @property
    def urgent_offer(self):
        """The offer line an urgent report is waiting for Ruby to finish, or None."""
        return self._offer if self.phase == "urgent" else None

    def quiet(self, line, now):
        """Ruby has finished saying `line`. An urgent report's wait starts when its offer is said."""
        if self.phase == "urgent" and self._offer is not None and line == self._offer:
            self._asked_at, self._offer = now, None

    def _urgent_left(self, now):
        """Seconds until an urgent report sends; the offer still being said counts in full."""
        if self._offer is not None:  # still being said, or Ruby never told: the longest it takes
            return URGENT_SPEECH_MAX_S + URGENT_SEND_S - (now - self._asked_at)
        return URGENT_SEND_S - (now - self._asked_at)

    def sign(self, sign, now):
        """A hand sign (hand_signs.py). In production only once "signs" is promoted (M4)."""
        if not self.lab and "signs" not in PROMOTED_RULES:
            return []
        alerted = self.phase in ("sending", "opened")
        if sign == "thumbs_up":
            if self.phase != "checkin":
                return []
            self._record("sign", sign=sign)
            return self._end(now, "All right. I'm here.", "okay")
        if sign == "palm_warn" and self.phase in ("checkin", "urgent"):  # already asked: no second wait
            self._record("sign", sign=sign)
            return self._enter_help(now, send=True, reason="signed")
        if sign in _SIGN_WORDS:
            if alerted:
                return []
            self._record("sign", sign=sign)
            return [self._say(_SIGN_WORDS[sign])]
        if alerted:  # help_signal or palm_send
            return [self._say("The alert has already been sent.")]
        self.drill = self.drill or "manual"
        return self._enter_help(now, send=True, reason="signed")

    def _said(self):
        card = self.card
        if card is None:
            return None
        return card.said_other if self._about_other else card.said_self

    def summary(self):
        """The open incident, for Ruby's conversation: where it stands, what she noticed, who has it.

        None when nothing is open. Only the alert's own reports name who was reached.
        """
        if self.phase == "idle":
            return None
        if self.phase == "checkin":
            noticed = _POSE_NOTICED.get(self.drill, "")
        elif self.phase == "urgent":
            noticed = self._said()
        else:
            noticed = what_ruby_noticed(self.drill, self._reason, hands_seen=self._hands_seen, said=self._said())
        incident = {"phase": ("telling their contacts they are okay" if self._sending_follow_up
                              else _PHASE_WORDS[self.phase]),
                    "noticed": noticed, "person": self._subject()}
        if self._reached:
            incident["reached"] = list(self._reached)
        if self._shared():  # the owner agreed, 5 December 2026: only while an incident is open
            incident["health"] = self._shared()
        if self._timings != USUAL:
            incident["waits"] = "shorter: higher risk"
        return incident

    def screen(self, now):
        """The open incident for the profile card: (whose profile or None, title, status, shared lines).

        None when nothing is open. The status says where the alert stands, never that help is coming."""
        if self.phase == "idle":
            return None
        title, status = _SCREEN[self.phase]
        if self._sending_follow_up:
            status = "Telling contacts they are okay."
        elif self.phase in ("checkin", "urgent") and self._asked_at is not None:
            waited = now - self._asked_at
            left = max(0, round(self._timings[2] - waited))
            if self.phase == "checkin":
                status = f"Asked {round(waited)} s ago. Alert in {left} s."
            else:
                left = max(0, round(self._urgent_left(now)))
                status = f"Alert in {left} s. Say I'm okay to stop it."
        whose = self._profile.name if self._profile is not None else None
        return whose, title, status, tuple(self._shared())

    @property
    def steps(self):
        """The card's steps, then any the person's profile adds (risk.advice). Empty without a card."""
        card = self.card
        return [*card.steps, *advice(self._profile, card)] if card is not None else []

    def _read_profile(self, noticed):
        """Read the health profile of who this is about, once it is sure, and set the waits from it.

        Only a name face recognition confirmed, and never after a report about someone else."""
        who = self._who
        named = who is not None and who.state == "named" and not self._about_other
        self._profile = self._health(who.name) if named and self._health is not None else None
        self._timings = timings(self._profile, noticed)
        if self._timings != USUAL:
            self._record("higher_risk", reasons=reasons(self._profile, noticed))

    def _shared(self):
        """The profile lines the person agreed to share; empty without a profile."""
        return self._profile.lines(self._profile.share) if self._profile is not None else []

    def prepare(self):
        """Start the place lookup when the lab opens, so Location Services can ask before a pose."""
        self._places.start()

    def step(self, now, *, armed, present, collapse, shaking, arms=False, lean=False, drop=False, recovered=False):
        """Advance the pose. Armed is false until the lab has finished naming a hand.

        `recovered`: the person looks back to normal (MedicalWatch.reading). Only that, held for
        RECOVER_S, or an answer ends a check-in: moving out of the pose does not."""
        if self.phase == "sending":
            report = self._sender.take_report(self._incident)
            if report is None:
                return []
            if self._sending_follow_up:
                return self._accept_follow_up(report)
            return self._accept(report)
        if self.phase == "idle":
            if not armed:
                return []
            if not self.lab:  # production: only the rules the owner promoted after the lab (M4)
                collapse, shaking = collapse and "collapse" in PROMOTED_RULES, shaking and "shaking" in PROMOTED_RULES
                arms, lean = arms and "arms" in PROMOTED_RULES, lean and "lean" in PROMOTED_RULES
                drop = drop and "drop" in PROMOTED_RULES
            collapsed = self._held(now, "collapse", collapse, COLLAPSE_HOLD_S)
            dropped = self._held(now, "drop", drop and not collapse, DROP_HOLD_S)
            shook = self._held(now, "shaking", shaking and not collapse, SHAKE_HOLD_S)
            raised = self._held(now, "arms", arms and not collapse and not shaking, ARMS_HOLD_S)
            tilted = self._held(now, "lean", lean and not collapse and not shaking and not arms and not drop,
                                LEAN_HOLD_S)
            if collapsed:
                return self._begin("collapse", now)
            if dropped:
                return self._begin("drop", now)
            if shook:
                return self._begin("shaking", now)
            if raised:
                return self._begin("arms", now)
            if tilted:
                return self._begin("lean", now)
            return []
        if self.phase == "urgent":
            if self._urgent_left(now) <= 1e-6:
                return self._enter_help(now, send=True, reason="reported")
            return []
        if self.phase != "checkin":
            return []
        lines = []
        if not present:  # out of view is not an answer, and not a reason to hurry (scope §31 rule 8)
            self._recovered_since = None
            if self._absent_since is None:
                self._absent_since = now
            if not self._lost:
                self._lost = True
                lines.append(self._say("I can't see you."))
            return lines + self._escalate(now)
        self._lost = False
        self._absent_since = None
        performing = {"collapse": collapse, "shaking": shaking, "arms": arms, "lean": lean,
                      "drop": drop}.get(self.drill, False)
        if performing or not recovered:
            self._recovered_since = None
        elif self._recovered_since is None:
            self._recovered_since = now
        elif now - self._recovered_since >= RECOVER_S - 1e-6:
            return self._end(now, "You're back upright. I'll keep watching.", "recovered")
        return self._escalate(now)

    def _escalate(self, now):
        """No answer yet: ask again, say the alert is coming, then send (CHECKIN_* in config)."""
        waited = now - self._asked_at
        reask, announce, send = self._timings
        if self._stage == 0 and waited >= reask - 1e-6:
            self._stage = 1
            self._record("reask", drill=self.drill)
            return [self._say(_REASK)]
        if self._stage == 1 and waited >= announce - 1e-6:
            self._stage = 2
            self._record("announce", drill=self.drill)
            seconds = round(send - announce)
            return [self._say(f"I haven't heard from you. I'll message your emergency contacts in "
                              f"{seconds} seconds. Say I'm okay to stop me.")]
        if self._stage == 2 and waited >= send - 1e-6:
            reason = "absent" if self._absent_since is not None else "stayed"
            return self._enter_help(now, send=True, reason=reason)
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
            if self.phase == "urgent":  # a reported symptom is not cleared by "okay"; it is not judged
                return self._end(now, "All right. If it comes back or gets worse, call 112.", "okay")
            return self._end(now, "All right. I'm here.", "okay")
        if kind == "help":
            if self.phase == "opened":
                return [self._say("The alert has already been sent.")]
            self.drill = self.drill or "manual"
            return self._enter_help(now, send=True, reason="asked")
        if kind == "confirm":
            if self.phase not in ("checkin", "help", "opened", "urgent"):
                return [self._say("Tell me that you need help first.")]
            if self.phase == "opened":
                return [self._say("The alert has already been sent.")]
            if self.phase in ("checkin", "urgent"):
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
        self._asked_at, self._stage = now, 0
        self._recovered_since = None
        self._lost = False
        self._absent_since = None
        self._since.clear()
        self._places.start()
        self._read_profile(drill)
        self._hands_seen = (self.observations is None
                            or self.observations.state("hands_still").state == "observed")
        self._record("checkin", drill=drill, **self._evidence(now))
        return [self._say(_CHECKIN[drill])]

    def _enter_help(self, now, *, send, reason):
        self.phase = "help"
        self._reason = reason
        self._record("help", drill=self.drill, **self._evidence(now))
        lines = [self._say(_HELP[self.drill or "manual"])]
        if send and self.phase != "opened":
            lines.extend(self._open(now))
        return lines

    def _open(self, now):
        if self.phase == "opened":
            return [self._say("The alert has already been sent.")]
        if self.phase == "sending":
            return [self._say("The alert is still going out.")]
        facts = self._places.facts_now()
        self._jobs += 1
        incident = f"{self._prefix()}{self.drill or 'manual'}-{self._jobs}"
        noticed = what_ruby_noticed(self.drill, self._reason, hands_seen=self._hands_seen, said=self._said())
        contacts, groups = self._alerted = self._recipients()
        job = job_from_contacts(
            incident,
            practice_message(self._name, noticed, position=facts.get("position"), pin=facts.get("pin"),
                             contacts=contacts, hospital=facts.get("hospital"),
                             hospital_map=facts.get("hospital_map"), lab=self.lab, person=self._alert_person(),
                             headline=self._subject() if self._about_other else None, health=self._shared()),
            contacts, groups)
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
        people = [person for person in self._alerted[0] if person["name"] in reached]
        groups = [group for group in self._alerted[1] if group["name"] in reached]
        self._jobs += 1
        incident = f"{self._prefix()}okay-{self._jobs}"
        job = job_from_contacts(incident, follow_up_message(self._name, lab=self.lab, person=self._alert_person()),
                                people, groups)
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

    def see(self, person):
        """Who is in view now (face_id.Person). Between incidents it follows the view. Once an
        incident starts, it stays about that person when their face is lost (a slump, a fall);
        only a name confirmed later replaces someone it could not name."""
        if self.phase == "idle" or (person.state == "named" and (self._who is None or self._who.state != "named")):
            self._who = person

    def _alert_person(self):
        """None for the owner (or with face recognition off), a confirmed name, or "" for someone unnamed.

        After a report about someone else this is the speaker, who is with them."""
        if self._who is None:
            return None
        if self._who.state == "named":
            return None if self._who.name.lower() == (self._name or "Rohan").lower() else self._who.name
        return ""

    def _subject(self):
        """Who may need help, in words. A name only when face recognition has confirmed it."""
        if self._about_other:
            return f"Someone near {self._name or 'Rohan'}'s computer"
        return _headline(self._name or "Rohan", self._alert_person())

    def _recipients(self):
        """(contacts, groups) for the person this incident is about. Their own list when the
        contacts file has one; otherwise the owner's. Never the person who needs help."""
        person = self._alert_person()
        if not person:
            return self._contacts, self._groups
        contacts, groups = self._others.get(person.lower(), (self._contacts, self._groups))
        return [contact for contact in contacts if contact["name"].lower() != person.lower()], groups

    def _evidence(self, now):
        """What the camera showed, for the incident's record (scope §27). Empty without a tracker."""
        if self.observations is None:
            return {}
        return {"evidence": self.observations.evidence(_DRILL_SIGNS.get(self.drill), now)}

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

    def facts_now(self):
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
