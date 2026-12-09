"""The alert manager: who is reached for an incident, in what order, and what each delivery's state is.

The incident engine (incidents.py) says when an incident alerts. From then, per incident, the
ladder of SCOPE §6, each step waiting for someone to accept before the next:

1. site: the responders on duty who cover the incident's cameras, and the central monitor.
2. contacts: the person's own contacts, when the person is named and enrolled; the monitor is told
   that nobody has accepted.
3. 112: still nobody has accepted. Everyone reached is asked to call 112 (or 108), with the script
   ready. The system never calls on its own: `agree_112` records the human who agreed and gives
   them the script, and the call is theirs.

A step waits ALERT_ACK_S for someone to accept, ALERT_ACK_NO_ANSWER_S when the person did not
answer the check-in (each minute counts). A step with nobody to reach, or whose every delivery
failed, passes on at once. When someone accepts, the ladder stops and everyone reached is told who
accepted; the one who accepted gets the 112 script, for them to decide.

Every delivery keeps its own state, never merged: sending (handed to the channel), sent (the
channel took it), delivered (the channel confirmed it reached the device), failed, and the
incident's acknowledged (a person accepted). No message says help is coming, or that anyone was
reached, unless that state says so.

Lab: a lab manager takes only a lab channel, which records and reaches no one, and its messages
say LAB PRACTICE. The words are observations, never a diagnosis (scope §26).
"""

from dataclasses import dataclass

from gesture_control.config import ALERT_ACK_NO_ANSWER_S, ALERT_ACK_S

SITE, CONTACTS, EMERGENCY = "site", "contacts", "112"
SENDING, SENT, DELIVERED, FAILED = "sending", "sent", "delivered", "failed"


class ChannelError(Exception):
    """A channel could not take a message: the delivery is failed, with this detail."""


class LabChannel:
    """Records what would have been sent. It has no way to reach anyone."""

    lab = True

    def __init__(self):
        self.sent = []

    def send(self, kind, address, text):
        self.sent.append((kind, address, text))
        return f"lab-{len(self.sent)}"


@dataclass
class Delivery:
    incident: int
    step: str
    name: str
    kind: str
    address: str
    text: str
    at: float
    state: str = SENDING
    receipt: str = None
    detail: str = ""


@dataclass
class _Ladder:
    incident: object
    step: str
    step_at: float
    accepted_by: str = None
    called_112_by: str = None


def what_was_seen(incident):
    who = incident.person or "an unknown person"
    if incident.kind == "help":
        return f"{who} asked for help"
    said = {"no answer": "and did not answer the check-in", "asked": "and asked for help"}
    return f"{who} is on the floor outside a rest zone and has not got up, {said.get(incident.alerted_because, '')}".rstrip(", ")


def message(site, incident, now, *, lab, step):
    rooms = ", ".join(sorted({site.room(item.camera) for item in incident.evidence}))
    seconds = round(now - incident.start())
    text = f"{site.name}, {rooms}: {what_was_seen(incident)} ({seconds} s). Reply ACCEPT if you are taking it."
    if step == CONTACTS:
        text += " The site's staff have not accepted yet."
    return ("LAB PRACTICE, nobody is in danger. " + text) if lab else text


def emergency_script(site, incident, now, *, open_count, callback, with_them="unknown"):
    """What to tell 112 or 108, in observation words, for the human who agreed to call."""
    began = round(now - incident.start())
    return "\n".join([
        f"Address: {site.address or 'unavailable'}. Landmark: {site.landmark or 'unavailable'}.",
        f"Where: {', '.join(sorted({site.room(item.camera) for item in incident.evidence}))}.",
        f"What was seen: {what_was_seen(incident)}. Seen by camera; nothing is known about the cause.",
        f"How many people need help: {open_count} open at this site.",
        f"Who is with them: {with_them}.",
        f"Began about {began // 60} min {began % 60} s ago.",
        f"Callback number: {callback}.",
    ])


class AlertManager:
    """The ladders of one site. One owner: the site's engine loop, beside the incident engine."""

    def __init__(self, site, channel, *, lab, clock):
        if lab and not getattr(channel, "lab", False):
            raise ValueError("a lab alert manager takes only a lab channel")
        if not lab and getattr(channel, "lab", False):
            raise ValueError("a production alert manager needs a real channel")
        self.site, self.channel, self.lab, self.clock = site, channel, lab, clock
        self.deliveries, self.ladders, self.log = [], {}, []

    def _wait(self, incident):
        return ALERT_ACK_NO_ANSWER_S if incident.alerted_because == "no answer" else ALERT_ACK_S

    def _send(self, incident, step, reachable, text, now):
        made = []
        for kind, address in reachable.channels:
            delivery = Delivery(incident.number, step, reachable.name, kind, address, text, now)
            try:
                delivery.receipt = self.channel.send(kind, address, text)
                delivery.state = SENT
            except ChannelError as error:
                delivery.state, delivery.detail = FAILED, str(error)
            self.deliveries.append(delivery)
            made.append(delivery)
        return made

    def _reached(self, number):
        """Everyone a delivery for this incident did not fail for, once each."""
        seen, people = set(), []
        for delivery in self.deliveries:
            if delivery.incident == number and delivery.state != FAILED and delivery.name not in seen:
                seen.add(delivery.name)
                people.append(delivery.name)
        return people

    def _tell_reached(self, number, text, now, but=None):
        ladder = self.ladders[number]
        for person in self._everyone():
            if person.name in self._reached(number) and person.name != but:
                self._send(ladder.incident, ladder.step, person, ("LAB PRACTICE. " + text) if self.lab else text, now)

    def _everyone(self):
        people = list(self.site.responders) + ([self.site.monitor] if self.site.monitor else [])
        for contacts in self.site.contacts.values():
            people += contacts
        return people

    def _step(self, ladder, step, now):
        ladder.step, ladder.step_at = step, now
        incident = ladder.incident
        self.log.append((now, incident.number, f"step {step}"))
        if step == SITE:
            cameras = {item.camera for item in incident.evidence}
            people = self.site.on_duty(cameras, self.clock()) + ([self.site.monitor] if self.site.monitor else [])
            text = message(self.site, incident, now, lab=self.lab, step=SITE)
        elif step == CONTACTS:
            people = self.site.contacts_of(incident.person)
            text = message(self.site, incident, now, lab=self.lab, step=CONTACTS)
            if people and self.site.monitor:  # without contacts, the 112 step that follows says it
                self._send(incident, step, self.site.monitor,
                           ("LAB PRACTICE. " if self.lab else "") + f"Nobody has accepted incident {incident.number} yet.", now)
        else:
            people = [person for person in self._everyone() if person.name in self._reached(incident.number)]
            text = (("LAB PRACTICE. " if self.lab else "") +
                    f"Nobody has accepted incident {incident.number}: {what_was_seen(incident)}, "
                    f"{self.site.name}. Call 112 (or 108) now if you can, and reply CALLED.")
        made = []
        for person in people:
            made += self._send(incident, step, person, text, now)
        if not made or all(delivery.state == FAILED for delivery in made):
            self.log.append((now, incident.number, f"nobody reachable at step {step}"))
            if step != EMERGENCY:
                return self._step(ladder, CONTACTS if step == SITE else EMERGENCY, now)

    def handle(self, actions, engine, now):
        """The engine's actions for this moment: an alert starts a ladder; other news goes to everyone reached."""
        for number, what in actions:
            incident = next(item for item in engine.incidents if item.number == number)
            if what == "alert" and number not in self.ladders:
                self.ladders[number] = _Ladder(incident, SITE, now)
                self._step(self.ladders[number], SITE, now)
            elif number in self.ladders and what in ("up again", "okay after alert"):
                news = {"up again": "The camera sees them up again.",
                        "okay after alert": "They said they are okay."}[what]
                self._tell_reached(number, f"Incident {number}: {news}", now)
            elif number in self.ladders and what == "closed":
                how = incident.closed[1] if incident.closed else "closed"
                self._tell_reached(number, f"Incident {number} is closed ({how}).", now)

    def tick(self, now):
        """Moves each unaccepted ladder on when its wait is over."""
        for ladder in self.ladders.values():
            if ladder.accepted_by is not None or ladder.incident.phase == "closed" or ladder.step == EMERGENCY:
                continue
            if now - ladder.step_at >= self._wait(ladder.incident) - 1e-6:
                self._step(ladder, CONTACTS if ladder.step == SITE else EMERGENCY, now)

    def delivered(self, receipt, now):
        """The channel confirmed a delivery reached the device."""
        for delivery in self.deliveries:
            if delivery.receipt == receipt and delivery.state == SENT:
                delivery.state = DELIVERED

    def failed(self, receipt, now, detail):
        """The channel reported, later, that a delivery failed. A step whose deliveries all failed passes on."""
        for delivery in self.deliveries:
            if delivery.receipt == receipt:
                delivery.state, delivery.detail = FAILED, detail
                ladder = self.ladders.get(delivery.incident)
                step = [item for item in self.deliveries if item.incident == delivery.incident and item.step == ladder.step]
                if (ladder.accepted_by is None and ladder.step != EMERGENCY
                        and all(item.state == FAILED for item in step)):
                    self._step(ladder, CONTACTS if ladder.step == SITE else EMERGENCY, now)

    def accept(self, number, who, now):
        """`who` accepted incident `number`: the ladder stops and the others reached are told."""
        ladder = self.ladders.get(number)
        if ladder is None or ladder.accepted_by is not None:
            return None
        ladder.accepted_by = who
        self.log.append((now, number, f"accepted by {who}"))
        self._tell_reached(number, f"Incident {number}: {who} has accepted it.", now, but=who)
        return "If they need an ambulance and you agree, call 112 (or 108). Reply CALL for the script."

    def agree_112(self, number, who, callback, now, open_count):
        """A human agreed to call 112: their agreement is recorded and they get the script. The
        system does not call."""
        ladder = self.ladders.get(number)
        if ladder is None:
            return None
        ladder.called_112_by = who
        self.log.append((now, number, f"112 to be called by {who}"))
        return emergency_script(self.site, ladder.incident, now, open_count=open_count, callback=callback)

    def states(self, number):
        """Each delivery's state for an incident, and whether anyone accepted: kept apart."""
        ladder = self.ladders.get(number)
        return {"accepted_by": None if ladder is None else ladder.accepted_by,
                "deliveries": [(d.step, d.name, d.kind, d.state) for d in self.deliveries if d.incident == number]}
