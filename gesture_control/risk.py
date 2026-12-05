"""What a person's health profile changes in an incident (medical H1). Fixed rules, never the model.

The profile (health_profile.py) can only make Ruby more careful, never less:
- Sooner: a person at higher risk gets the check-in's steps sooner (CHECKIN_HIGHER_* in config).
  Higher risk is RISK_OLDER_AGE or over, or a listed condition that matches what was noticed
  (MATCHES): epilepsy and shaking, a heart history and chest pain, past falls and a sudden drop.
- Advice: the guidance card gains steps from what the person agreed to share: tell the call
  taker about a blood thinner, insulin or allergies; and for a child, that the card is for adults.
- The alert carries the parts the person agreed to share (HealthProfile.lines).

None of this is a diagnosis (scope §26): a condition in the profile is what the person said,
and a match only shortens the waits. No profile, or someone not named for sure, gets the usual
waits and the card as written: a profile is never guessed onto anyone.
"""

from gesture_control.config import (
    CHECKIN_ANNOUNCE_S, CHECKIN_HIGHER_ANNOUNCE_S, CHECKIN_HIGHER_REASK_S, CHECKIN_HIGHER_SEND_S,
    CHECKIN_REASK_S, CHECKIN_SEND_S, RISK_OLDER_AGE,
)

# What was noticed (a check-in's pose, or a reported symptom's card) -> the conditions that make it
# higher risk. Awaiting a doctor's review, like the cards.
MATCHES = {
    "collapse": {"heart", "stroke", "epilepsy", "diabetes_insulin", "falls", "blood_thinner"},
    "shaking": {"epilepsy", "diabetes_insulin"},
    "lean": {"stroke"},
    "drop": {"falls", "blood_thinner", "heart"},
    "arms": set(),
    "stroke": {"stroke", "heart", "blood_thinner"},
    "chest": {"heart", "diabetes_insulin", "diabetes"},
    "breathing": {"breathing", "heart"},
    "choking": set(),
    "seizure": {"epilepsy", "diabetes_insulin"},
    "fall": {"falls", "blood_thinner"},
    "unresponsive": {"heart", "stroke", "epilepsy", "diabetes_insulin"},
}
CHILD_AGE = 12
USUAL = (CHECKIN_REASK_S, CHECKIN_ANNOUNCE_S, CHECKIN_SEND_S)
SOONER = (CHECKIN_HIGHER_REASK_S, CHECKIN_HIGHER_ANNOUNCE_S, CHECKIN_HIGHER_SEND_S)


def reasons(profile, noticed, today=None):
    """Why this person is at higher risk for what was noticed, in words; empty when they are not."""
    if profile is None:
        return []
    found = []
    age = profile.age(today)
    if age is not None and age >= RISK_OLDER_AGE:
        found.append(f"{RISK_OLDER_AGE} or over")
    found += [key for key in profile.conditions if key in MATCHES.get(noticed, ())]
    return found


def timings(profile, noticed, today=None):
    """(ask again, say the alert is coming, send) in seconds from the question."""
    return SOONER if reasons(profile, noticed, today) else USUAL


def advice(profile, card, today=None):
    """Extra steps for a guidance card, from the parts the person agreed to share. Never fewer steps."""
    if profile is None or card is None:
        return []
    steps = []
    age = profile.age(today) if "age" in profile.share else None
    if age is not None and age < CHILD_AGE:
        steps.append("This guidance is written for adults: follow the call taker's steps for a child.")
    if "conditions" in profile.share:
        if "blood_thinner" in profile.conditions:
            steps.append("Tell the call taker they take a blood thinner.")
        if "diabetes_insulin" in profile.conditions:
            steps.append("Tell the call taker they use insulin.")
    if "allergies" in profile.share and profile.allergies:
        steps.append(f"Tell the call taker about their allergies: {profile.allergies}.")
    return steps
