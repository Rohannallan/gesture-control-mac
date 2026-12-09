"""Calls for help and "I'm okay", in English, Hindi and Telugu, in a written-down sentence (plan P6).

Whisper writes Hindi in Devanagari, Urdu script or Latin letters, and Telugu in Telugu script,
Devanagari or Latin letters, spelt a dozen ways ("Lakshin Chandi" for రక్షించండి). So a sentence is
matched twice. First exactly, on whole words, against every listed spelling. Then, for calls for
help only, by sound: both
are turned into Latin letters (anyascii, ISC licence), aspirates and look-alike sounds folded
together, and compared letter by letter where a vowel costs little to add, drop or change (the
Indian scripts drop the vowel "a" in Latin) and a consonant costs one. A phrase is heard when some
run of the sentence's words is within HELP_NEAR of it per consonant. Only phrases with at least
HELP_NEAR_CONSONANTS consonants are matched by sound: "bachao" is too near "bachche" (children),
"madad" too near "madam".

"Okay" and "not okay" are matched exactly, never by sound: in Hindi they differ by one sound
("theek hoon", "theek nahin"), and a wrongly heard okay would end a check-in. A missed okay only
lets the check-in go on.

- help: a call for help ("help", "bachao", "madad karo", "kapadandi", "sahayam"), or "not okay"
  ("theek nahi", "bagaledu").
- okay: "I'm okay", "theek hoon", "bagunnanu", and not negated.

A heard call for help is a sign from anyone in that room (incidents.py, `heard`); it needs no pose
and no name. "Okay" ends only a check-in it can be tied to. Silence is never an answer.
"""

import re

from anyascii import anyascii

from gesture_control.config import HELP_NEAR, HELP_NEAR_CONSONANTS

HELP_WORDS = {
    "en": ("help", "help me", "somebody help", "someone help", "i need help", "call an ambulance",
           "emergency", "please help"),
    "hi": ("bachao", "bachaao", "bachaon", "bacao", "bacau", "बच्चाओ", "बच्चाव", "madad", "madad karo", "koi madad karo", "ambulance bulao",
           "बचाओ", "बचाव", "मदद", "मदद करो", "कोई मदद करो", "एम्बुलेंस बुलाओ",
           "بچاؤ", "بچاو", "مدد", "مدد کرو"),
    "te": ("kapadandi", "kaapaadandi", "kapadu", "sahayam", "sahayam cheyandi", "rakshinchandi",
           "కాపాడండి", "కాపాడు", "సహాయం", "సహాయం చేయండి", "రక్షించండి"),
}
OKAY_WORDS = {
    "en": ("i'm okay", "i am okay", "i'm ok", "i am ok", "i'm fine", "i am fine", "i'm alright",
           "i am alright", "i'm all right"),
    "hi": ("theek hoon", "thik hoon", "main theek hoon", "मैं ठीक हूँ", "मैं ठीक हूं", "ठीक हूँ", "ठीक हूं",
           "ٹھیک ہوں", "میں ٹھیک ہوں"),
    "te": ("bagunnanu", "baagunnaanu", "nenu bagunnanu", "nenu bagun nanu", "bagun nanu", "బాగున్నాను", "నేను బాగున్నాను", "బాగానే ఉన్నాను"),
}
NOT_OKAY_WORDS = {
    "en": ("not okay", "not ok", "not fine", "not alright"),
    "hi": ("theek nahi", "thik nahi", "theek nahin", "ठीक नहीं", "ٹھیک نہیں"),
    "te": ("bagaledu", "baagaaledu", "బాగాలేదు", "బాగోలేదు"),
}
_NOT = ("not", "nahi", "nahin", "nai", "nhi", "nahee", "नहीं", "नही", "नई", "نہیں", "ledu", "లేదు", "kaadu", "కాదు")


def _words(text):
    return re.sub(r"[^\w\s']", " ", text.lower().replace("’", "'")).split()


def _has(words, phrase):
    wanted = _words(phrase)
    return any(words[index:index + len(wanted)] == wanted for index in range(len(words) - len(wanted) + 1))


_FOLD = (("ph", "p"), ("bh", "b"), ("th", "t"), ("dh", "d"), ("kh", "k"), ("gh", "g"), ("ch", "c"),
         ("sh", "s"), ("jh", "j"), ("h", ""), ("w", "v"), ("q", "k"), ("z", "j"), ("x", "ks"), ("l", "r"))
_VOWELS = set("aeiouy")
_VOWEL_COST = 0.3


def sound(text):
    """A spelling-free key for how `text` sounds, in Latin letters."""
    key = re.sub(r"[^a-z]", "", anyascii(text).lower())
    for old, new in _FOLD:
        key = key.replace(old, new)
    return re.sub(r"(.)\1+", r"\1", key)


def _apart(said, phrase):
    """Weighted letter distance: vowels cheap, consonants one."""
    def cost(letter):
        return _VOWEL_COST if letter in _VOWELS else 1.0

    previous = [0.0]
    for letter in phrase:
        previous.append(previous[-1] + cost(letter))
    for heard_letter in said:
        row = [previous[0] + cost(heard_letter)]
        for index, letter in enumerate(phrase):
            change = 0.0 if letter == heard_letter else (
                _VOWEL_COST if letter in _VOWELS and heard_letter in _VOWELS else max(cost(letter), cost(heard_letter)))
            row.append(min(previous[index] + change, previous[index + 1] + cost(heard_letter), row[-1] + cost(letter)))
        previous = row
    return previous[-1]


def _near(text, table):
    words = [sound(word) for word in text.split()]
    words = [word for word in words if word]
    best = None
    for language, phrases in table.items():
        for phrase in phrases:
            key = sound(phrase)
            consonants = sum(letter not in _VOWELS for letter in key)
            if consonants < HELP_NEAR_CONSONANTS:
                continue
            span = len(phrase.split()) + 1
            for start in range(len(words)):
                for end in range(start + 1, min(len(words), start + span) + 1):
                    score = _apart("".join(words[start:end]), key) / consonants
                    if score <= HELP_NEAR and (best is None or score < best[0]):
                        best = (score, language, phrase)
    return None if best is None else best[1:]


def _first(words, table, text=None):
    """The first phrase of `table` in the words; by sound too when `text` is given."""
    for language, phrases in table.items():
        for phrase in phrases:
            if _has(words, phrase):
                return language, phrase
    return None if text is None else _near(text, table)


def heard(text):
    """("help" | "okay", language, phrase) for a written-down sentence, or None. "Not okay" is
    looked for first, so "theek nahi hoon" is never read as okay."""
    words = _words(text)
    found = _first(words, NOT_OKAY_WORDS)
    if found:
        return ("help", *found)
    found = _first(words, OKAY_WORDS)
    if found:
        if any(word in _NOT for word in words):  # exact words only: by sound, "main" (I) is near "nahin" (not)
            return ("help", found[0], f"not {found[1]}")
        return ("okay", *found)
    found = _first(words, HELP_WORDS, text)
    return ("help", *found) if found else None
