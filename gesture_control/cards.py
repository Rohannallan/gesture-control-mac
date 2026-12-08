"""Emergency guidance cards and the reports that call them up (medical M3; scope §22, §23, §25).

A card is fixed text, never improvised by the conversation model. Each names its source and
revision. Every card is marked as awaiting medical review: the scope (§25) requires a medical
reviewer to approve the content, and none has yet. The first step of every card is to call 112
(India's single emergency number). Ruby never says help is on its way.

A report is something a person says that names an acute symptom, about themselves or about
someone else. Matching is local and exact, so it works without a connection and never waits
for OpenAI. A report is not a diagnosis: Ruby passes on what was said, not what it means (§26).
"""

import re
from dataclasses import dataclass

REVIEW = "Awaiting medical review."


@dataclass(frozen=True)
class Card:
    key: str
    title: str
    spoken: str  # what Ruby says at once: short, the most important step first
    steps: tuple  # shown on screen
    source: str
    revised: str
    ages: str = "Adults"
    said_self: str = ""  # what the alert says was reported, when the person spoke about themselves
    said_other: str = ""  # ... when someone reported it about another person


_CALL = "Call 112 now from your phone."

CARDS = {card.key: card for card in (
    Card("stroke", "Possible stroke signs reported",
         f"{_CALL} Note the time this started. Don't eat or drink anything.",
         (_CALL, "Note the time the symptoms started.", "Don't eat or drink anything.",
          "Sit or lie down somewhere safe until help arrives."),
         "NHS, Stroke symptoms (BE FAST / FAST); American Stroke Association", "2026-12-04",
         said_self="They said they have sudden weakness, numbness, a face, speech or sight problem, or a severe headache.",
         said_other="Someone told me another person has sudden stroke-like signs."),
    Card("chest", "Chest pain reported",
         f"{_CALL} Stop what you are doing and sit down. Stay on the line with them.",
         (_CALL, "Stop and sit down.", "Stay on the line and follow what the call taker says."),
         "NHS, Heart attack; American Heart Association, Warning signs", "2026-12-04",
         said_self="They said they have chest pain or pressure.",
         said_other="Someone told me another person has chest pain."),
    Card("breathing", "Breathing difficulty reported",
         f"{_CALL} Sit upright and loosen anything tight.",
         (_CALL, "Sit upright.", "Loosen tight clothing.", "Stay on the line with the call taker."),
         "NHS, Shortness of breath", "2026-12-04",
         said_self="They said they cannot breathe properly.",
         said_other="Someone told me another person cannot breathe properly."),
    Card("choking", "Choking reported",
         f"{_CALL} If they can cough, keep them coughing.",
         (_CALL, "If they can cough, encourage them to keep coughing.",
          "If they cannot cough, speak or breathe, follow the call taker's first-aid steps."),
         "NHS, Choking; Red Cross first aid", "2026-12-04", ages="Adults and older children",
         said_self="They said they are choking.",
         said_other="Someone told me another person is choking."),
    Card("seizure", "Seizure reported",
         f"{_CALL} Time it. Move hard things away and cushion their head. Don't hold them down "
         "or put anything in their mouth.",
         (_CALL, "Time how long it lasts.", "Move hard or sharp things away. Cushion the head.",
          "Do not hold them down. Do not put anything in their mouth.",
          "When it stops, turn them gently onto their side."),
         "CDC, Seizure first aid", "2026-12-04",
         said_self="They said they are having a seizure.",
         said_other="Someone told me another person is having a seizure."),
    Card("unresponsive", "Someone not responding",
         f"{_CALL} Check if they are breathing normally. The call taker will tell you what to do.",
         (_CALL, "Check whether they are breathing normally.",
          "If they are not, the call taker will guide you through CPR.",
          "Send someone to find an AED if there is one nearby."),
         "American Heart Association, CPR and ECC guidelines", "2026-12-04",
         said_other="Someone told me another person collapsed or is not responding."),
    Card("fall", "Fall or injury reported",
         f"{_CALL} If the head, neck or back may be hurt, don't move.",
         (_CALL, "If the head, neck or back may be hurt, do not move them.",
          "Keep them warm and still until help arrives."),
         "NHS, Falls; Red Cross first aid", "2026-12-04",
         said_self="They said they fell or hit their head.",
         said_other="Someone told me another person fell or is hurt."),
)}

# Who a witness may be talking about. A name Ruby does not know is not matched: "it is not
# responding" is about an app, not a person.
_OTHER = (r"(?:he|she|they|someone|somebody|this person|the person|"
          r"(?:my )?(?:father|dad|mother|mom|mum|amma|appa|nana|nani|wife|husband|son|daughter|brother|"
          r"sister|grandfather|grandmother|grandpa|grandma|friend|partner|son|child|baby))")
_IS = r"(?: is| s| has| just| has just)*"

# (card, about someone else, pattern). Patterns run on Ruby's normalised phrase: lower case,
# apostrophes as spaces ("can't" is "can t").
_REPORTS = (
    ("unresponsive", True, rf"{_OTHER}{_IS} (?:collapsed|fainted|passed out|blacked out|unconscious|"
                           r"not responding|not waking up|won t wake up|not breathing|stopped breathing|"
                           r"is unconscious|has collapsed|won t respond|is not responding)"),
    ("seizure", True, rf"{_OTHER}{_IS} (?:having a (?:seizure|fit)|fitting)"),
    ("fall", True, rf"{_OTHER}{_IS} (?:fallen|fell|fell down|hurt|injured|bleeding)"),
    ("choking", True, rf"{_OTHER}{_IS} choking"),
    ("breathing", True, rf"{_OTHER}{_IS} (?:can t|cannot) breathe"),
    ("chest", True, rf"{_OTHER}{_IS} (?:got |having |has )?chest pain"),
    ("stroke", True, rf"{_OTHER}{_IS} (?:having a stroke|can t (?:move|lift) (?:his|her|their) arm)"),
    ("choking", False, r"i m choking|i am choking"),
    ("breathing", False, r"(?:^|i )(?:can t|cannot) breathe|i m struggling to breathe|it s hard to breathe|"
                         r"i m short of breath|i am short of breath|i can t catch my breath|"
                         r"(?:i m having |having )?an asthma attack|my throat is (?:closing|swelling|closing up)|"
                         r"my tongue is swelling"),
    ("chest", False, r"my chest (?:hurts|is hurting|feels tight|is tight)|(?:i have |i ve got |i m having )?"
                     r"(?:chest pain|pain in my chest|pressure in my chest)|i m having a heart attack"),
    ("stroke", False, r"(?:sudden )?weakness in my (?:arm|leg|face)|my (?:face|arm|leg) (?:feels |is |went )?numb|"
                      r"my face is drooping|i can t (?:move|lift|feel) my (?:arm|leg|face)|"
                      r"i can t (?:see|speak) properly|my speech is slurred|worst headache of my life|"
                      r"i think i m having a stroke|i m having a stroke"),
    ("seizure", False, r"i m having a seizure"),
    ("fall", False, r"i (?:fell|fell down|have fallen|ve fallen|hit my head)|i can t get up"),
)
_COMPILED = tuple((card, other, re.compile(rf"\b(?:{pattern})\b")) for card, other, pattern in _REPORTS)
# A negation just before a report undoes it: "my chest doesn't hurt" never reaches a pattern,
# but "I don't think my father collapsed" or "no, he isn't choking" must not match either.
_DENIED = re.compile(r"\b(?:not|no|never|don t|doesn t|isn t|didn t|wasn t|without)\b(?:\s+\w+){0,3}\s*$")
_HYPOTHETICAL = re.compile(r"\b(?:what if|if|suppose|imagine|pretend|hypothetically|in a movie|in the film|"
                           r"this is a simulation|for example)\b")


@dataclass(frozen=True)
class Report:
    card: str
    about_other: bool


# Speech-to-text often drops the apostrophe: "cant", "im", "dont" read as "can t", "i m", "don t".
_UNSPLIT_WORDS = {"cant": "can t", "dont": "don t", "wont": "won t", "isnt": "isn t", "doesnt": "doesn t",
                  "didnt": "didn t", "wasnt": "wasn t", "im": "i m", "ive": "i ve", "its": "it s"}


def urgent_report(phrase):
    """The first acute report in a normalised phrase, or None. Denials and what-ifs are not reports."""
    phrase = " ".join(_UNSPLIT_WORDS.get(word, word) for word in phrase.split())
    for card, other, pattern in _COMPILED:
        match = pattern.search(phrase)
        before = phrase[:match.start()] if match else ""
        if match and not _DENIED.search(before) and not _HYPOTHETICAL.search(before):
            return Report(card, other)
    return None
