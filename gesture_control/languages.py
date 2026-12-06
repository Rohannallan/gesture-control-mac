"""Ruby's languages (owner, 6 December 2026): English by default, Hindi and Telugu as well.

"It can be anyone and Ruby needs to adapt. Default can be English." Each sentence is heard in the
language it was spoken in (whisper_serve.py): English and Hindi are told apart by themselves;
Telugu, which Whisper cannot tell from Hindi, is heard once someone asks for it ("Ruby, speak
Telugu"). English always by default: a choice lasts while Ruby is on and is never saved. Ruby answers a conversation in the language she was spoken to in,
or the one asked for. Her voice follows the script of what she says: Kokoro for English and Hindi,
the Mac's own Telugu voice (Geeta) for Telugu.

Safety words are not here. "I'm okay", "help" and the urgent reports act only in English until
the owner has written and checked them in Hindi and Telugu (docs/rooms/PLAN.md, R4): a Hindi or
Telugu sentence never closes or opens an alert, and while one is open Ruby says so in English.
"""

import re

NAMES = {"en": "English", "hi": "Hindi", "te": "Telugu"}
DEVANAGARI = re.compile(r"[ऀ-ॿ]")
TELUGU = re.compile(r"[ఀ-౿]")
# Her name as Whisper wrote it in Hindi and Telugu sentences (6 December 2026), and close spellings.
_HER_NAME = re.compile(r"\bruby\b|रूबी|रुबी|रूबि|रोबी|रुबि|రూబీ|రుబీ|రోబి|రుబి|రూబి", re.IGNORECASE)
# "Speak Hindi" said in each language: the language's name with a word for speaking.
_ASKED = (
    ("en", re.compile(r"अंग्रेज़ी|अंग्रेजी|इंग्लिश|ఇంగ్లీష్|ఇంగ్లీషు|ఆంగ్ల")),
    ("hi", re.compile(r"हिंदी|हिन्दी|హిందీ")),
    ("te", re.compile(r"तेलुगु|तेलगु|తెలుగు")),
)
_SPEAK = re.compile(r"बोल|बात|మాట్లాడ|చెప్ప")
_ENGLISH_ASK = re.compile(r"(?:speak|talk|reply|answer|switch)(?: to me)?(?: in| to)? (english|hindi|telugu)")
# Ruby's own lines in each language, short and plain: written 6 December 2026, to be read by the owner.
SWITCHED = {
    "en": "All right, I'll speak English.",
    "hi": "ठीक है, अब मैं हिंदी में बात करूँगी।",
    "te": "సరే, ఇప్పుడు నేను తెలుగులో మాట్లాడతాను.",
}
NOT_FOR_ALERTS = ("I can only stop or start an alert in English for now. Say: I'm okay, or: I need help. "
                  "Or call 112 from your phone.")


def script(text):
    """The language a text is written in, by its letters: "hi", "te" or "en"."""
    if TELUGU.search(text):
        return "te"
    if DEVANAGARI.search(text):
        return "hi"
    return "en"


def addressed(text):
    """Whether a Hindi or Telugu sentence has her name in it."""
    return bool(_HER_NAME.search(text))


def asked_language(text, language="en"):
    """The language asked for in "speak Hindi" (in any of the three languages), or None.
    `text` is the plain lower-case English phrase for English, the sentence as heard otherwise."""
    if language == "en":
        match = _ENGLISH_ASK.fullmatch(text)
        return {"english": "en", "hindi": "hi", "telugu": "te"}[match[1]] if match else None
    if not _SPEAK.search(text):
        return None
    for code, pattern in _ASKED:
        if pattern.search(text):
            return code
    return None


def instruction(language):
    """What the conversation model is told about the language of its answer, or ""."""
    if language == "hi":
        return "\nAnswer in Hindi, in Devanagari script, short and plain. Keep the DO line in English."
    if language == "te":
        return "\nAnswer in Telugu, in Telugu script, short and plain. Keep the DO line in English."
    return ""
