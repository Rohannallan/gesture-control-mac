"""The delivery agent.

Ruby decides that a note goes out and writes the words. This agent reads that instruction,
understands it as a plan of skills, carries the plan out, and reports what happened. It does
not watch the camera, decide an emergency, or change the note.

One instruction at a time, and inside it one recipient at a time. For a person the skills
are WhatsApp, then email, then text message. The first skill that sends wins. A group is
the WhatsApp skill, looked up by chat name.

A new way of reaching someone is a skill on this agent. A voice call and a call to 112 are
skills already named here. They are disarmed, so the agent records them and does not place
them. Arming one later does not create a second agent.

The work runs off the camera thread. `submit` returns at once. `take_report` is how the lab
hears who received the note.
"""

import contextlib
import fcntl
import json
import queue
import smtplib
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path

WHATSAPP_SEND_WAIT_S = 2.5
# One WhatsApp window, typed into by two processes: the medical layer's alerts and Ruby's sends.
# Whoever holds this file types. An alert waits for it; Ruby does not wait, she says WhatsApp is busy.
WHATSAPP_LOCK = Path(tempfile.gettempdir()) / "gesture-control-whatsapp.lock"
MAIL_CONFIG = Path(__file__).resolve().parent / "sender_mail.json"

# Named so a job can carry them, and refused so the lab cannot place them by accident.
DISARMED_ROUTES = frozenset({"voice", "emergency_call"})
# Every lab incident id starts with this. The real agent refuses them, so a lab alert cannot
# leave the Mac even if one reaches it by mistake.
LAB_INCIDENT_PREFIX = "lab-"

_CHANNEL_LABEL = {
    "whatsapp": "WhatsApp",
    "whatsapp_group": "WhatsApp",
    "email": "email",
    "sms": "text message",
}


@dataclass(frozen=True)
class Route:
    """One way to reach one recipient. `search` is how a group chat is found in the list."""

    channel: str
    address: str
    search: str = ""


@dataclass(frozen=True)
class Recipient:
    name: str
    routes: tuple


@dataclass(frozen=True)
class SendJob:
    """The note and the people, already decided. `incident_id` stops the same alert going twice."""

    incident_id: str
    message: str
    recipients: tuple


@dataclass(frozen=True)
class Attempt:
    name: str
    channel: str
    status: str  # sent, failed, unavailable, cancelled, disarmed, simulated
    detail: str


@dataclass(frozen=True)
class Action:
    """One skill the agent understood from Ruby's instruction."""

    recipient: str
    skill: str
    address: str
    search: str = ""
    perform: bool = True


@dataclass(frozen=True)
class DeliveryReport:
    incident_id: str
    attempts: tuple
    recipient_count: int
    refused: str = ""
    plan: tuple = ()

    def spoken(self):
        """The line Ruby says. Names and routes only. No phone numbers."""
        if self.refused == "empty":
            return "Ruby did not provide a message. Nothing was sent."
        if self.refused == "lab":
            return "That was a lab alert. Nothing was sent."
        if self.refused:
            return "Nothing was sent."
        if self.recipient_count == 0:
            return "There are no contacts listed. Nothing was sent."
        if self.attempts and all(attempt.status == "simulated" for attempt in self.attempts):
            names = list(dict.fromkeys(attempt.name for attempt in self.attempts))
            return f"Lab alert: it would have gone to {_and(names)}. Nothing was sent."
        sent_labels = []
        sent_names = []
        missed = []
        stopped = []
        seen = set()
        for attempt in self.attempts:
            if attempt.name in seen:
                continue
            rows = [row for row in self.attempts if row.name == attempt.name]
            sent = next((row for row in rows if row.status == "sent"), None)
            seen.add(attempt.name)
            if sent is not None:
                label = _CHANNEL_LABEL.get(sent.channel, sent.channel or "a route")
                if label not in sent_labels:
                    sent_labels.append(label)
                    sent_names.append([])
                sent_names[sent_labels.index(label)].append(attempt.name)
            elif any(row.status == "cancelled" for row in rows):
                stopped.append(attempt.name)
            else:
                missed.append(attempt.name)
        parts = []
        if sent_labels:
            phrases = [_route_phrase(names, label) for label, names in zip(sent_labels, sent_names)]
            parts.append(f"I've sent the alert to {_and(phrases)}.")
        if missed:
            parts.append(f"I couldn't reach {_and(missed)}.")
        if stopped:
            parts.append(f"I stopped before reaching {_and(stopped)}.")
        if parts:
            return " ".join(parts)
        return "I couldn't send the alert."


def job_from_contacts(incident_id, message, contacts, groups=None):
    """People first, then groups. At most five of each. A blank address is left out."""
    recipients = []
    for contact in list(contacts or [])[:5]:
        routes = []
        phone = _digits(contact.get("whatsapp"))
        if phone:
            routes.append(Route("whatsapp", phone))
        email = str(contact.get("email") or "").strip()
        if "@" in email and " " not in email:
            routes.append(Route("email", email))
        sms = _digits(contact.get("sms"))
        if sms:
            routes.append(Route("sms", sms))
        if routes:
            recipients.append(Recipient(str(contact.get("name") or "").strip() or "Contact", tuple(routes)))
    for group in list(groups or [])[:5]:
        name = str(group.get("name") or "").strip()
        if not name:
            continue
        search = str(group.get("search") or name).strip() or name
        recipients.append(Recipient(name, (Route("whatsapp_group", name, search),)))
    return SendJob(str(incident_id), message, tuple(recipients))


class SenderAgent:
    """Reads one instruction from Ruby, understands the skills it needs, and carries them out.

    Two instructions cannot type into WhatsApp at the same time. A skill is a way of
    reaching someone. Adding a skill here is how this agent grows.
    """

    def __init__(self, skills=None, *, inline=False):
        self._skills = default_skills() if skills is None else skills
        self._inline = inline
        self._queue = queue.Queue()
        self._cv = threading.Condition()
        self._reports = {}
        self._known = set()
        self._cancel = set()
        self._outstanding = 0
        self._closed = False
        self._thread = None
        if not inline:
            self._thread = threading.Thread(target=self._loop, name="sender-agent", daemon=True)
            self._thread.start()

    def understand(self, job):
        """The plan for Ruby's instruction, in the order it will be carried out.

        A disarmed skill stays on the plan and is not performed. An unknown skill stays on
        the plan and is reported as not connected.
        """
        actions = []
        for recipient in job.recipients:
            for route in recipient.routes:
                disarmed = route.channel in DISARMED_ROUTES
                actions.append(Action(
                    recipient.name, route.channel, route.address, route.search,
                    perform=route.channel in self._skills and not disarmed,
                ))
        return tuple(actions)

    def submit(self, job):
        """Queue the job. `duplicate` means this incident was already accepted."""
        with self._cv:
            incident = str(job.incident_id).strip()
            if not incident:
                raise ValueError("A send job needs an incident id.")
            if incident in self._known:
                return "duplicate"
            if self._closed:
                self._known.add(incident)
                self._reports[incident] = DeliveryReport(incident, (), len(job.recipients), refused="closed")
                return "closed"
            self._known.add(incident)
            if incident.startswith(LAB_INCIDENT_PREFIX):
                self._reports[incident] = DeliveryReport(incident, (), len(job.recipients), refused="lab")
                return "refused"
            if not str(job.message or "").strip():
                self._reports[incident] = DeliveryReport(
                    incident, (), len(job.recipients), refused="empty")
                return "refused"
            if not job.recipients:
                self._reports[incident] = DeliveryReport(incident, (), 0)
                return "empty"
            self._outstanding += 1
        if self._inline:
            self._execute(job)
            return "queued"
        self._queue.put(job)
        return "queued"

    def take_report(self, incident_id):
        """The finished report, once. None while the job is still going out."""
        with self._cv:
            return self._reports.pop(incident_id, None)

    def cancel(self, incident_id):
        """Stop before any recipient who has not been started. A note already handed over stays sent."""
        with self._cv:
            self._cancel.add(incident_id)

    def wait(self, timeout=5):
        """Block until the queued jobs have reports. Used by tests."""
        end = time.monotonic() + timeout
        with self._cv:
            while self._outstanding:
                remaining = end - time.monotonic()
                if remaining <= 0:
                    return False
                self._cv.wait(remaining)
            return True

    def close(self):
        """Finish the recipient already in progress, skip the rest, and stop the worker."""
        with self._cv:
            self._closed = True
            self._cancel.update(self._known)
        if self._thread is None:
            return
        self._queue.put(None)
        self._thread.join(timeout=8)

    def _loop(self):
        while True:
            job = self._queue.get()
            try:
                if job is None:
                    return
                self._execute(job)
            finally:
                self._queue.task_done()

    def _execute(self, job):
        plan = self.understand(job)
        attempts = []
        try:
            grouped = []
            for action in plan:
                if not grouped or grouped[-1][0] != action.recipient:
                    grouped.append((action.recipient, []))
                grouped[-1][1].append(action)
            for name, actions in grouped:
                if self._stopped(job.incident_id):
                    attempts.append(Attempt(
                        name, "", "cancelled", "Stopped before this contact."))
                    continue
                self._carry_out(actions, job.message, attempts)
        finally:
            self._finish(DeliveryReport(
                job.incident_id, tuple(attempts), len(job.recipients), plan=plan))

    def _carry_out(self, actions, message, attempts):
        for action in actions:
            if action.skill in DISARMED_ROUTES:
                attempts.append(Attempt(
                    action.recipient, action.skill, "disarmed", _disarmed_detail(action.skill)))
                continue
            skill = self._skills.get(action.skill)
            if skill is None:
                attempts.append(Attempt(
                    action.recipient, action.skill, "unavailable", "This skill is not connected."))
                continue
            route = Route(action.skill, action.address, action.search)
            try:
                status, detail = skill(route, message)
            except (OSError, subprocess.TimeoutExpired, RuntimeError, ValueError, TypeError):
                attempts.append(Attempt(
                    action.recipient, action.skill, "failed",
                    "The skill stopped before it finished."))
                continue
            if status not in ("sent", "failed", "unavailable"):
                status, detail = "failed", "The skill returned an unknown result."
            attempts.append(Attempt(action.recipient, action.skill, status, str(detail or "")))
            if status == "sent":
                return

    def _stopped(self, incident_id):
        with self._cv:
            return self._closed or incident_id in self._cancel

    def _finish(self, report):
        with self._cv:
            self._reports[report.incident_id] = report
            self._outstanding -= 1
            self._cv.notify_all()


def default_skills():
    """The skills this agent can perform today. Voice and 112 are named separately and disarmed."""
    return {
        "whatsapp": send_whatsapp,
        "whatsapp_group": send_whatsapp_group,
        "email": send_email,
        "sms": send_sms,
    }


def _disarmed_detail(skill):
    if skill == "voice":
        return "A voice call is a later phase. It was not placed."
    if skill == "emergency_call":
        return "Calling 112 is a later phase. It was not placed."
    return "This skill is a later phase. It was not used."


class SimulatedSender:
    """The lab's sender. Same answers as the agent, and no skills: nothing leaves the Mac.

    Each recipient gets one `simulated` attempt on their first route, so the lab can rehearse
    the whole scene, follow-up included.
    """

    def __init__(self):
        self._reports = {}
        self._known = set()
        self.jobs = []

    def understand(self, job):
        return tuple(Action(recipient.name, route.channel, route.address, route.search, perform=False)
                     for recipient in job.recipients for route in recipient.routes)

    def submit(self, job):
        incident = str(job.incident_id).strip()
        if not incident:
            raise ValueError("A send job needs an incident id.")
        if incident in self._known:
            return "duplicate"
        self._known.add(incident)
        self.jobs.append(job)
        if not str(job.message or "").strip():
            self._reports[incident] = DeliveryReport(incident, (), len(job.recipients), refused="empty")
            return "refused"
        if not job.recipients:
            self._reports[incident] = DeliveryReport(incident, (), 0)
            return "empty"
        attempts = tuple(Attempt(person.name, person.routes[0].channel if person.routes else "",
                                 "simulated", "Lab: not sent.") for person in job.recipients)
        self._reports[incident] = DeliveryReport(incident, attempts, len(job.recipients),
                                                 plan=self.understand(job))
        return "queued"

    def take_report(self, incident_id):
        return self._reports.pop(incident_id, None)

    def cancel(self, incident_id):
        return None

    def wait(self, timeout=5):
        return True

    def close(self):
        return None


# The medical layer's sender is this agent. New capabilities are skills on it.
Sender = SenderAgent


@contextlib.contextmanager
def whatsapp_turn(wait, path=None):
    """True while this process may type into WhatsApp. With wait False, False at once when busy."""
    with open(path or WHATSAPP_LOCK, "a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def send_whatsapp(route, message, wait=True):
    """Open that person's chat with the note filled in, then send it.

    Return is pressed only after WhatsApp was asked to open this number. A failed open
    must not press Return into whichever chat is already on screen. ("busy", ...) only with
    wait False, when another process is typing into WhatsApp.
    """
    try:
        with whatsapp_turn(wait) as mine:
            if not mine:
                return "busy", "WhatsApp is busy with another send."
            return _send_whatsapp(route, message)
    except OSError:
        return "failed", "WhatsApp did not open."


def _send_whatsapp(route, message):
    # The phone link opens the chat only. Putting the note in the link as well filled the box,
    # and the script then wrote it again, so one send carried the note twice.
    url = f"whatsapp://send?phone={route.address}"
    try:
        opened = subprocess.run(["/usr/bin/open", "-a", "WhatsApp", url], check=False, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return "failed", "WhatsApp did not open."
    if opened.returncode != 0:
        return "failed", "WhatsApp did not open."
    time.sleep(WHATSAPP_SEND_WAIT_S)
    try:
        sent = subprocess.run(
            ["/usr/bin/osascript", "-e", _PERSON_SCRIPT, "--", message],
            check=False, timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "failed", "WhatsApp did not send."
    if sent.returncode != 0:
        return "failed", "WhatsApp did not send."
    return "sent", "WhatsApp accepted the send."


# Replace the draft, then send. Selecting all before the paste keeps one copy: a draft
# already in the box is overwritten, and setting the box's value had been appending.
_PERSON_SCRIPT = """
on run argv
    set noteText to item 1 of argv
    set previousClip to ""
    try
        set previousClip to the clipboard as text
    end try
    set the clipboard to noteText
    tell application "WhatsApp" to activate
    delay 0.4
    tell application "System Events"
        tell process "WhatsApp"
            set frontmost to true
            repeat with messageBox in text areas of window 1
                try
                    set focused of messageBox to true
                    exit repeat
                end try
            end repeat
            keystroke "a" using command down
            delay 0.15
            keystroke "v" using command down
            delay 0.3
            key code 36
        end tell
    end tell
    try
        set the clipboard to previousClip
    end try
end run
"""


# `chatButton` is the variable on purpose. `button` is an AppleScript class name and will not compile.
# The chat list is walked one level at a time: WhatsApp answers `entire contents` with
# nothing, so a search through it never finds the chat. Each level's roles and labels are
# read in one request, and only containers are opened, or the walk takes over 20 seconds.
# Labels can start with an invisible left-to-right mark, which is removed before comparing.
# `reopen` brings the window back when WhatsApp is running with its window closed.
_GROUP_SCRIPT = """
on withoutMarks(label)
    set previousDelimiters to AppleScript's text item delimiters
    set AppleScript's text item delimiters to {character id 8206, character id 8207}
    set pieces to text items of label
    set AppleScript's text item delimiters to ""
    set kept to pieces as text
    set AppleScript's text item delimiters to previousDelimiters
    return kept
end withoutMarks

on findChat(parentElement, chatName, query, depth)
    if depth > 20 then return missing value
    tell application "System Events"
        try
            set kids to UI elements of parentElement
            set kidRoles to role of UI elements of parentElement
            set kidLabels to description of UI elements of parentElement
        on error
            return missing value
        end try
        repeat with position from 1 to count of kids
            set kidRole to item position of kidRoles as text
            if kidRole is "AXButton" then
                set chatTitle to my withoutMarks(item position of kidLabels as text)
                if chatTitle is chatName or chatTitle starts with query then return item position of kids
            else if kidRole is in {"AXGroup", "AXScrollArea", "AXList", "AXOutline", "AXTable", "AXRow", "AXCell", "AXSplitGroup", "AXLayoutArea"} then
                set found to my findChat(item position of kids, chatName, query, depth + 1)
                if found is not missing value then return found
            end if
        end repeat
    end tell
    return missing value
end findChat

on run argv
    set chatName to item 1 of argv
    set query to item 2 of argv
    set noteText to item 3 of argv
    tell application "WhatsApp"
        reopen
        activate
    end tell
    delay 0.6
    tell application "System Events"
        tell process "WhatsApp"
            set frontmost to true
            repeat 20 times
                if (count of windows) > 0 then exit repeat
                delay 0.2
            end repeat
            if (count of windows) is 0 then error "WhatsApp has no window open."
            set chatButton to my findChat(window 1, chatName, query, 0)
            if chatButton is missing value then error "WhatsApp chat was not in the list: " & chatName
            click chatButton
            delay 0.8
        end tell
    end tell
    set previousClip to ""
    try
        set previousClip to the clipboard as text
    end try
    set the clipboard to noteText
    tell application "System Events"
        tell process "WhatsApp"
            keystroke "v" using command down
            delay 0.4
            key code 36
        end tell
    end tell
    try
        set the clipboard to previousClip
    end try
end run
"""


def send_whatsapp_group(route, message, wait=True):
    """Click the chat whose name is the group, paste the note, and send it.

    Command-F searches inside the open conversation, so the chat row itself is clicked.
    With wait False, a busy WhatsApp is "busy" and nothing is typed.
    """
    try:
        with whatsapp_turn(wait) as mine:
            if not mine:
                return "busy", "WhatsApp is busy with another send."
            sent = subprocess.run(
                ["/usr/bin/osascript", "-e", _GROUP_SCRIPT, "--", route.address, route.search or route.address,
                 message],
                check=False, timeout=25,
            )
    except (OSError, subprocess.TimeoutExpired):
        return "failed", "The group chat was not sent."
    if sent.returncode != 0:
        return "failed", "The group chat was not in the WhatsApp list."
    return "sent", "WhatsApp accepted the send."


def send_email(route, message, config_path=None):
    """Send through the mail account saved on this Mac. With no account, nothing is sent."""
    path = MAIL_CONFIG if config_path is None else Path(config_path)
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return "unavailable", "Email is not connected on this Mac."
    if not isinstance(config, dict):
        return "unavailable", "Email is not connected on this Mac."
    host = str(config.get("host") or "")
    user = str(config.get("user") or "")
    password = str(config.get("password") or "")
    sender = str(config.get("from") or user)
    try:
        port = int(config.get("port") or 587)
    except (TypeError, ValueError):
        return "unavailable", "Email is not connected on this Mac."
    if not host or not user or not password or not sender or not route.address:
        return "unavailable", "Email is not connected on this Mac."
    mail = EmailMessage()
    mail["From"] = sender
    mail["To"] = route.address
    mail["Subject"] = "Please contact him"
    mail.set_content(message)
    try:
        with smtplib.SMTP(host, port, timeout=20) as smtp:
            smtp.starttls()
            smtp.login(user, password)
            smtp.send_message(mail)
    except (OSError, smtplib.SMTPException):
        return "failed", "Email was not accepted."
    return "sent", "The email was accepted."


def send_sms(route, message):
    """Text message is part of the job. It is not connected, and this Mac does not send it."""
    return "unavailable", (
        "Text message is not connected. It sends from your Android phone once that route is armed."
    )


def _route_phrase(names, label):
    people = _and(names)
    if label == "WhatsApp":
        return f"{people} on WhatsApp"
    return f"{people} by {label}"


def _and(items):
    items = list(items)
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + ", and " + items[-1]


def _digits(value):
    return "".join(character for character in str(value or "") if character.isdigit())
